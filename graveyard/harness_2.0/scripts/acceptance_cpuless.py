"""acceptance_cpuless.py -- the M3 clean-room gate: the STANDALONE CPUless
program vs the interpreted oracle, in lockstep over the recorded demo.

  * ORACLE     -- the interpreted original, booted from vgalemmi.exe (this
                  side IS allowed the EXE and the interpreter: it is the
                  acceptance tool, not the standalone runner);
  * CANDIDATE  -- the recovered program (StandaloneProgram) booted from the
                  GENERATED data-only image: no EXE, no CPU carrier, no
                  interpreter, no lifted graph; demo inputs at parks, timer
                  IRQs through the game's own recovered ISRs (HANDLERS).

At every tick boundary both sides digest (register file + poison-masked
memory) and must agree byte-exactly.  On the first divergence the tool
reports the register diffs, the first differing memory ranges, and writes
both frames + both memory images to artifacts/cpuless_divergence/.

Usage:
    pypy scripts/acceptance_cpuless.py [--boundaries N] [--demo PATH|GLOB]

Any recorded demo can serve as the gate: --demo takes a demo directory (or a
glob under artifacts/demos, newest match wins).  A demo that reaches a screen
the default corpus never visits is exactly how a coverage gap gets caught.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import os

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dos_re"))
os.environ.setdefault("DOSRE_OPL3_BACKEND", "fast")

from dos_re.input_demo import InputDemoPlayback  # noqa: E402

from lemmings.runtime import create_lemmings_runtime  # noqa: E402
from lemmings.vmless_boot import BOOT_DIR, load_manifest  # noqa: E402
from lemmings import tick_clock  # noqa: E402

# the standalone engine -- imported WITHOUT arming the import guard (this
# tool hosts the oracle, so it may not restrict itself; the guard belongs to
# the standalone runner, not the acceptance harness).
import scripts.play_cpuless as pc  # noqa: E402

DEMOS = ROOT / "artifacts" / "demos"
DEFAULT_DEMO = "demo_l1_dig_nuke_cold2_*"
GAME_ROOT = ROOT / "assets"
EXE = GAME_ROOT / "vgalemmi.exe"
OUT = ROOT / "artifacts" / "cpuless_divergence"

REGS = ("ax", "bx", "cx", "dx", "si", "di", "bp", "sp", "ds", "es", "ss",
        "cs", "ip")


def resolve_demo(spec: str | None) -> Path:
    """A demo directory, an artifacts/demos name, or a glob (newest wins)."""
    spec = spec or DEFAULT_DEMO
    p = Path(spec)
    if p.is_dir():
        return p
    if (DEMOS / spec).is_dir():
        return DEMOS / spec
    hits = sorted(DEMOS.glob(spec))
    if not hits:
        raise SystemExit(f"no demo matches {spec!r} (looked in {DEMOS})")
    return hits[-1]


def _poison_mask(manifest: dict) -> bytearray:
    mask = bytearray(b"\xff" * 0x100000)
    for start, length in manifest["poison"]["ranges"]:
        for i in range(start, start + length):
            mask[i] = 0
    return mask


#: Offsets in the STACK SEGMENT that hold real program DATA and must never
#: be masked.  This game addresses globals through `ss:` overrides (the
#: small-model SS == DS idiom -- `mov ss:[0x0006], ax`), and those offsets
#: coincide with known globals (ds:0x00 / ds:0x02 are the render scroll).
#: The dead-stack mask asserts it never reaches them.
STACK_DATA_FLOOR = 0x0200


def _dead_stack_mask(base_mask, ss: int, sp: int, window: int) -> bytearray:
    """Mask the DEAD region of the machine stack: bytes BELOW sp.

    A de-stacked ABI core deliberately does not write push/pop residue, but
    the oracle's memory image contains it, so a byte-exact comparison would
    diverge the moment such a core runs.  Bytes below sp are architecturally
    dead -- any interrupt may clobber them -- so masking exactly that region
    compares the program's STATE while ignoring the calling convention's
    footprint.

    The window is BOUNDED and asserted, not open-ended: masking everything
    below sp would swallow the ss:[0x00..] globals this game really uses.
    ``window`` must be small enough that ``sp - window`` stays above
    STACK_DATA_FLOOR, or this raises rather than quietly hiding data."""
    lo_off = sp - window
    if lo_off < STACK_DATA_FLOOR:
        raise SystemExit(
            f"dead-stack window {window:#x} reaches offset {lo_off:#x}, below "
            f"the stack-segment data floor {STACK_DATA_FLOOR:#x} -- it would "
            f"mask real globals.  Lower --dead-stack-window.")
    mask = bytearray(base_mask)
    base = (ss << 4) & 0xFFFFF
    for i in range(base + lo_off, base + sp):
        mask[i & 0xFFFFF] = 0
    return mask


def _masked(mem_bytes, mask):
    return bytes(a & m for a, m in zip(mem_bytes, mask))


def _digest(reg_tuple, flags, mem_bytes, mask) -> str:
    h = hashlib.sha1()
    h.update(repr(reg_tuple).encode())
    h.update(("%04X" % (flags & 0x0FFF)).encode())
    h.update(_masked(mem_bytes, mask))
    return h.hexdigest()


def _dev_state(dos):
    """VGA DEVICE state the rendered frame depends on but the 1MB memory
    image does NOT hold: the DAC palette (256 RGB), the EGA/attribute
    controller map, and the display-mode fields.  A divergence here is
    invisible to a memory+register digest yet shows up as a wrong on-screen
    palette."""
    return (
        tuple(tuple(int(c) for c in rgb) for rgb in dos.vga_palette),
        dos.video_mode & 0xFF,
        tuple(getattr(dos, "_attr_regs", {}).items()) if hasattr(dos, "_attr_regs") else (),
        tuple(getattr(dos, "ega_palette", ()) or ()),
    )


def _oracle_state(rt):
    s = rt.cpu.s
    return tuple(getattr(s, r) & 0xFFFF for r in REGS), s.flags & 0xFFFF


def _cand_state(prog):
    regs, fl, head_cs, resume_ip, _cost = prog.park_state
    vals = []
    for r in REGS:
        if r == "cs":
            vals.append(head_cs & 0xFFFF)
        elif r == "ip":
            vals.append(resume_ip & 0xFFFF)
        else:
            vals.append(regs[r] & 0xFFFF)
    return tuple(vals), fl & 0xFFFF


def _mem_diff_ranges(a, b, mask, limit=20):
    out = []
    i, n = 0, min(len(a), len(b), len(mask))
    while i < n and len(out) < limit:
        if mask[i] and a[i] != b[i]:
            j = i
            while j < n and (not mask[j] or a[j] != b[j]) and j - i < 4096:
                j += 1
            out.append((i, j - i))
            i = j
        else:
            i += 1
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--boundaries", type=int, default=None)
    ap.add_argument("--demo", default=None,
                    help="demo dir or glob under artifacts/demos "
                         f"(default {DEFAULT_DEMO})")
    ap.add_argument("--m4-bridge", default=None,
                    help="dotted module for an M4 promoted-region bridge "
                         "(on_start(mem)/on_boundary(mem)).  Attaches "
                         "detached native state on the CANDIDATE side, "
                         "poisons the historical bytes, and exports them per "
                         "boundary for the byte-exact comparison.")
    ap.add_argument("--dead-stack-window", type=lambda v: int(v, 0), default=0,
                    help="mask this many bytes BELOW sp in the stack segment "
                         "at every boundary (0 = off, the default).  Required "
                         "only when DE-STACKED ABI cores are substituted: "
                         "they deliberately write no push/pop residue, while "
                         "the oracle's image has it.  Bytes below sp are "
                         "architecturally dead, so this compares program "
                         "STATE while ignoring the calling convention's "
                         "footprint.  Bounded and asserted -- it refuses to "
                         f"reach the ss:[0x00..] globals (floor "
                         f"{STACK_DATA_FLOOR:#x}).")
    args = ap.parse_args(argv)

    DEMO = resolve_demo(args.demo)

    manifest = load_manifest(BOOT_DIR)
    mask = _poison_mask(manifest)

    pb_ref = InputDemoPlayback.load(DEMO)
    pb_cand = InputDemoPlayback.load(DEMO)
    end = int(pb_ref.manifest.get("end_boundary") or 0)
    total = args.boundaries if args.boundaries is not None else end + 48

    # PACE THE GATE AS THE DEMO WAS RECORDED.  timer_irqs_per_frame is part of
    # the clock: a demo's boundary indices only mean what they meant at record
    # time.  Reading it from the demo (instead of hardcoding 3) keeps demos
    # recorded under the old 3-per-boundary pacing replaying exactly as
    # recorded, while demos recorded under the corrected 1-per-boundary pacing
    # gate at 1 -- the same reason the runner restores it via
    # apply_demo_metadata.
    irqs = int(pb_ref.manifest.get("metadata", {})
               .get("timer_irqs_per_frame", tick_clock.TIMER_IRQS_PER_BOUNDARY))
    # MOUSE PRESENCE is part of the clock too: detecting a mouse changes the
    # game's startup control flow, so the gate must reproduce whatever the
    # RECORDING was made under, on BOTH sides.  dos_re defaults it OFF (a
    # deliberate opt-in, so an ambient mouse cannot silently diverge a
    # recording) and this runner does not go through player.main.
    mouse = pb_ref.mouse_present_hint

    print(f"M3 clean-room acceptance: standalone CPUless vs interpreted "
          f"oracle, {total} boundaries, demo {DEMO.name} "
          f"(timer_irqs_per_frame={irqs}, mouse_present={mouse}, as recorded)")

    # ORACLE side.
    ref = create_lemmings_runtime(str(EXE), game_root=str(GAME_ROOT),
                                  install_replacements=False,
                                  feed_boot_menu=True)
    ref.dos.mouse_present = mouse

    # CANDIDATE side: the standalone engine, demo-driven.
    runtime = pc._boot_runtime()
    runtime.dos.mouse_present = mouse
    meta = json.loads((BOOT_DIR / "state.json").read_text(encoding="utf-8"))
    boot = meta.get("cpu", {})
    m4_bridge = None
    if args.m4_bridge:
        import importlib
        m4_bridge = importlib.import_module(args.m4_bridge)
        # attach BEFORE the program runs: authority transfers exactly once,
        # bound to the boot data segment the runtime itself will use
        m4_bridge.on_start(runtime.mem, boot["ds"])
        print(f"M4 bridge active: {args.m4_bridge} "
              f"({getattr(m4_bridge, 'MODE', 'import')} mode, "
              f"ds={boot['ds']:#06x})")
    heads = tick_clock._heads()
    quota = tick_clock.PASSES_PER_BOUNDARY
    costs = {k: (quota if kind == "frame_gate" else 1)
             for k, kind in heads.items()}
    prog = pc.StandaloneProgram(runtime, costs, quota, timer_irqs=irqs)
    fn = pc._load_recovered("1010:0000")
    import inspect
    params = set(inspect.signature(fn).parameters)
    regs = {r: boot.get(r, 0)
            for r in ("ax", "bx", "cx", "dx", "si", "di", "bp", "sp",
                      "ds", "es", "ss", "cs") if r in params}
    if "_flags_in" in params:
        regs["_flags_in"] = boot.get("flags", 2)
    if "_df" in params:
        regs["_df"] = (boot.get("flags", 0) >> 10) & 1

    from types import SimpleNamespace
    cand_shim = SimpleNamespace(dos=runtime.dos)

    def cand_deliver(_rt, sc):
        prog.queue_scancode(sc)

    # boundary 0: inputs before launch; start() primes the boot-point IRQ
    # batch (oracle order: IRQs first, then run) and parks at boundary 0.
    pb_cand.apply_to_runtimes(0, (cand_shim,), deliver=cand_deliver)
    prog.start(fn, regs)

    clean = 0
    for b in range(total):
        pb_ref.apply_to_runtimes(b, (ref,))
        tick_clock.advance_boundary(ref, timer_irqs_per_frame=irqs)

        if b > 0:
            pb_cand.apply_to_runtimes(b, (cand_shim,), deliver=cand_deliver)
            if not prog.advance_boundary():
                print(f"CANDIDATE STOPPED at boundary {b}: {prog.error}")
                path = pc._write_crash_snapshot(runtime, prog)
                print(f"crash snapshot: {path}")
                return 3

        r_regs, r_fl = _oracle_state(ref)
        c_regs, c_fl = _cand_state(prog)
        # The dead-stack mask is rebuilt per boundary from the ORACLE's
        # (ss, sp).  Using one side's sp is safe because the register file
        # is compared independently -- a differing sp is caught there, not
        # hidden here.
        b_mask = mask
        if args.dead_stack_window:
            _ss = r_regs[REGS.index("ss")]
            _sp = r_regs[REGS.index("sp")]
            b_mask = _dead_stack_mask(mask, _ss, _sp,
                                      args.dead_stack_window)
        if m4_bridge is not None:
            # PRE-digest: regenerate the historical bytes from native state
            # so the byte-exact comparison sees the authoritative value
            m4_bridge.on_boundary(runtime.mem)
        d_ref = _digest(r_regs, r_fl, ref.cpu.mem.data, b_mask)
        d_cand = _digest(c_regs, c_fl, runtime.mem.data, b_mask)
        if m4_bridge is not None:
            # re-poison AFTER the digest: the comparison must see the
            # exported bytes, the NEXT tick must see poison.  Export-then-
            # poison-then-digest compared poison against the oracle's real
            # value and failed on the promoted byte itself.
            m4_bridge.on_after_digest(runtime.mem)
        r_dev = _dev_state(ref.dos)
        c_dev = _dev_state(runtime.dos)
        if d_ref == d_cand and r_dev == c_dev:
            clean += 1
            if b and b % 100 == 0:
                print(f"  b{b}: clean (mode "
                      f"{ref.dos.video_mode & 0x7F:02X})", flush=True)
            continue

        if d_ref == d_cand and r_dev != c_dev:
            # memory + registers agree; the VGA DEVICE state (palette /
            # attribute map) diverged -- exactly the invisible-to-memory
            # class of bug.  Report which palette entries differ.
            print(f"DEVICE-STATE DIVERGENCE at boundary {b} "
                  f"(oracle mode {ref.dos.video_mode & 0x7F:02X}) -- memory "
                  f"and registers agree:")
            rp, cp = r_dev[0], c_dev[0]
            diffs = [(i, rp[i], cp[i]) for i in range(min(len(rp), len(cp)))
                     if rp[i] != cp[i]]
            print(f"  DAC palette: {len(diffs)} of 256 entries differ")
            for i, rv, cv in diffs[:16]:
                print(f"    idx {i:3d}: oracle {rv} != cpuless {cv}")
            if r_dev[2] != c_dev[2]:
                print(f"  attribute regs differ: oracle {r_dev[2]} "
                      f"!= cpuless {c_dev[2]}")
            if r_dev[3] != c_dev[3]:
                print(f"  ega_palette differs")
            OUT.mkdir(parents=True, exist_ok=True)
            (OUT / "palette_report.json").write_text(json.dumps({
                "boundary": b, "mode": ref.dos.video_mode & 0xFF,
                "dac_diffs": [{"idx": i, "oracle": rv, "cpuless": cv}
                              for i, rv, cv in diffs]}, indent=1),
                encoding="utf-8")
            print(f"  wrote {OUT / 'palette_report.json'}")
            prog.stop()
            return 2

        print(f"DIVERGENCE at boundary {b} "
              f"(oracle mode {ref.dos.video_mode & 0x7F:02X}):")
        cregs, _cfl, chc, crip, _cc = prog.park_state
        print(f"  candidate park: cs={chc:04X} ip={crip:04X} "
              f"ds={cregs['ds']:04X} es={cregs['es']:04X} "
              f"ss={cregs['ss']:04X} sp={cregs['sp']:04X}")
        print(f"  oracle   park: cs={ref.cpu.s.cs:04X} ip={ref.cpu.s.ip:04X} "
              f"ds={ref.cpu.s.ds:04X} es={ref.cpu.s.es:04X} "
              f"ss={ref.cpu.s.ss:04X} sp={ref.cpu.s.sp:04X}")
        for name, rv, cv in zip(REGS, r_regs, c_regs):
            if rv != cv:
                print(f"  {name}: oracle {rv:04X} != cpuless {cv:04X}")
        if r_fl != c_fl:
            print(f"  flags: oracle {r_fl:04X} != cpuless {c_fl:04X}")
        ranges = _mem_diff_ranges(ref.cpu.mem.data, runtime.mem.data, mask)
        for start, length in ranges:
            print(f"  mem diff @ {start:06X} ({start >> 4:04X}0-ish seg), "
                  f"{length} bytes")
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / "oracle_mem.bin").write_bytes(bytes(ref.cpu.mem.data))
        (OUT / "cpuless_mem.bin").write_bytes(bytes(runtime.mem.data))
        (OUT / "report.json").write_text(json.dumps({
            "boundary": b,
            "reg_diffs": {n: {"oracle": rv, "cpuless": cv}
                          for n, rv, cv in zip(REGS, r_regs, c_regs)
                          if rv != cv},
            "flags": {"oracle": r_fl, "cpuless": c_fl},
            "mem_ranges": ranges}, indent=1), encoding="utf-8")
        print(f"  wrote {OUT} (both memory images + report.json)")
        prog.stop()
        return 2

    prog.stop()
    print(f"M3 CLEAN-ROOM ACCEPTANCE PASS: {clean}/{total} boundaries "
          f"byte-exact (regs+flags+masked memory) -- the standalone "
          f"recovered program IS the game for this demo.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
