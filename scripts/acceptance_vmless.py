"""acceptance_vmless.py — the M2 gate: strict-VMless AND EXE-independent.

Replays the recorded cold2 demo two ways and requires them to agree:

  * ORACLE   — the interpreted original, booted from vgalemmi.exe (build-time
               truth; this side is allowed the EXE, it IS the oracle);
  * CANDIDATE — the strict-VMless runtime booted from the GENERATED data-only
               boot image (``generated/vmless_boot``): no EXE, the full lifted
               corpus, the interpreter poison armed from instruction zero, and
               the file-access guard active for the whole run.

Because the candidate's recovered code is ZEROED in the image (poison), the two
memory images differ exactly on the poisoned ranges by construction; the
comparison masks those ranges and requires byte-exact agreement everywhere else
(CPU state + all non-code memory), at every tick boundary, all the way to
gameplay (mode 0Dh).

Pass criteria (all): the demo reaches gameplay; masked state is byte-exact at
every boundary; the poison never trips (zero interpreted instructions from the
post-decompression entry); no VMlessViolation (the guard never had to fire).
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
from lemmings.vmless_boot import (  # noqa: E402
    BOOT_DIR, load_vmless_boot, load_manifest, exe_access_guard_from_manifest,
    independence_report)
from lemmings import tick_clock  # noqa: E402

DEMOS = ROOT / "artifacts" / "demos"
DEFAULT_DEMO = "demo_l1_dig_nuke_cold2_20260715_181148"
GAME_ROOT = ROOT / "assets"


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


def _poison_mask(manifest: dict) -> bytes:
    mask = bytearray(b"\xff" * 0x100000)
    for start, length in manifest["poison"]["ranges"]:
        for i in range(start, start + length):
            mask[i] = 0
    return bytes(mask)


def _digest(rt, mask: bytes) -> str:
    h = hashlib.sha1()
    h.update(repr(rt.cpu.s.snapshot()).encode())
    h.update(bytes(a & m for a, m in zip(rt.cpu.mem.data, mask)))
    return h.hexdigest()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--demo", default=None,
                    help=f"demo dir or glob under artifacts/demos "
                         f"(default {DEFAULT_DEMO})")
    ap.add_argument("--require-mode", default="0D",
                    help="hex video mode the demo must reach, or 'none' "
                         "(default 0D = gameplay; use 'none' for demos that "
                         "exercise a menu//code screen instead)")
    args = ap.parse_args(argv)
    demo = resolve_demo(args.demo)
    need_mode = (None if args.require_mode.lower() in ("none", "any")
                 else int(args.require_mode, 16))

    if not BOOT_DIR.is_dir():
        raise SystemExit(f"no boot image at {BOOT_DIR} -- build it first:\n"
                         f"    python scripts/build_vmless_boot_image.py")
    manifest = load_manifest(BOOT_DIR)
    mask = _poison_mask(manifest)

    print("M2 acceptance: strict-VMless + EXE-independent")
    print(independence_report(manifest, exe_present_at_runtime=False))
    print()

    # Oracle side (interpreted, from the EXE — the build-time truth).
    ref = create_lemmings_runtime(str(GAME_ROOT / "vgalemmi.exe"),
                                  game_root=str(GAME_ROOT),
                                  install_replacements=False, feed_boot_menu=True)
    pb = InputDemoPlayback.load(demo)
    # Pace the gate as the demo was RECORDED: timer_irqs_per_frame is part of
    # the clock, so a demo's boundary indices only mean what they meant at
    # record time (old 3-per-boundary demos keep replaying exactly as
    # recorded; new 1-per-boundary demos gate at 1).
    irqs = int(pb.manifest.get("metadata", {})
               .get("timer_irqs_per_frame", tick_clock.TIMER_IRQS_PER_BOUNDARY))
    # MOUSE PRESENCE is part of the clock too: detecting a mouse changes the
    # game's startup control flow, so the gate must reproduce whatever the
    # RECORDING was made under (dos_re.input_demo.mouse_present_hint) on BOTH
    # sides.  It defaults OFF in dos_re -- a deliberate opt-in, so an ambient
    # mouse cannot silently diverge a recording -- and this runner does not go
    # through player.main, so nothing else would turn it on.
    mouse = pb.mouse_present_hint
    ref.dos.mouse_present = mouse

    # Candidate side (EXE-free boot image, wall armed, guard on) — the whole
    # candidate run happens inside the file-access guard.
    with exe_access_guard_from_manifest(manifest):
        cand, _ = load_vmless_boot(BOOT_DIR, game_root=str(GAME_ROOT),
                                   install_graph=True, arm_wall=True)
        cand.dos.mouse_present = mouse
        end = int(pb.manifest.get("end_boundary") or 0) + 16
        modes: set[int] = set()
        print(f"replaying demo {demo.name}, {end} boundaries, "
              f"timer_irqs_per_frame={irqs}, mouse_present={mouse} "
              f"(as recorded), poison armed from step 0")
        for b in range(end):
            pb.apply_to_runtimes(b, (ref, cand))
            try:
                tick_clock.advance_boundary(ref, timer_irqs_per_frame=irqs)
                tick_clock.advance_boundary(cand, timer_irqs_per_frame=irqs)
            except RuntimeError as e:
                if "VMLESS WALL" in str(e):
                    print(f"FAIL: poison tripped at boundary {b} -- the corpus "
                          f"does not cover an address:\n  {e}")
                    return 5
                raise
            m = ref.dos.video_mode & 0x7F
            if m not in modes:
                modes.add(m)
                print(f"  b{b}: mode {m:02X}")
            if _digest(ref, mask) != _digest(cand, mask):
                print(f"FAIL: masked state divergence at boundary {b} "
                      f"(ref@{ref.cpu.s.cs:04X}:{ref.cpu.s.ip:04X} "
                      f"cand@{cand.cpu.s.cs:04X}:{cand.cpu.s.ip:04X})")
                return 2

    if need_mode is not None and need_mode not in modes:
        print(f"FAIL: required video mode {need_mode:02X}h not reached "
              f"(saw {sorted('%02X' % m for m in modes)})")
        return 3
    print(f"\nM2 ACCEPTANCE PASS: demo {demo.name}, {end} boundaries "
          f"masked-clean vs the interpreted oracle; EXE-free boot image; "
          f"interpreter poison never tripped; file-access guard never fired.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
