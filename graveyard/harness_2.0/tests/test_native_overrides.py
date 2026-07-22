"""Native overrides are byte-exact drop-ins for the recovered functions.

Two independent proofs, because a faster function that changes one byte is a
broken function:

  * INTEGRATION: run the standalone program with the overrides ON and OFF and
    assert identical memory + registers at every boundary of a real demo.
    (The acceptance gate separately proves the ON run matches the interpreted
    oracle -- the real asm -- to the byte; this is the fast regression guard.)
  * PROVENANCE: the generated override is the recovered source with only
    dead-flag lines removed from the hot blocks, so every OTHER line must be
    identical to the live recovered module.  Guards against the generator (or
    a hand-edit) touching anything load-bearing.
"""
from __future__ import annotations

import hashlib
import importlib
import json
import inspect
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dos_re"))
sys.path.insert(0, str(ROOT / "scripts"))

BOOT = ROOT / "generated" / "vmless_boot"
DEMO = ROOT / "artifacts" / "demos" / "demo_cold2_20260717_114151"

pytestmark = pytest.mark.skipif(
    not (BOOT / "state.json").is_file() or not DEMO.is_dir(),
    reason="boot image / demo not present")


def _run(native: bool, boundaries: int):
    """Fresh interpreter state each call: import play_cpuless clean, force the
    native flag, run the demo, and digest (regs + memory) at every boundary."""
    for m in list(sys.modules):
        if m.startswith(("lemmings", "play_cpuless", "dos_re")):
            del sys.modules[m]
    import play_cpuless as pc
    pc._NATIVE = native
    pc._native_done = False
    from dos_re.input_demo import InputDemoPlayback
    from lemmings import tick_clock
    from types import SimpleNamespace

    rt = pc._boot_runtime()
    pb = InputDemoPlayback.load(DEMO)
    rt.dos.mouse_present = pb.mouse_present_hint
    meta = json.loads((BOOT / "state.json").read_text(encoding="utf-8"))
    boot = meta.get("cpu", {})
    heads = tick_clock._heads()
    quota = tick_clock.PASSES_PER_BOUNDARY
    costs = {k: (quota if v == "frame_gate" else 1) for k, v in heads.items()}
    irqs = int(pb.manifest.get("metadata", {}).get(
        "timer_irqs_per_frame", tick_clock.TIMER_IRQS_PER_BOUNDARY))
    prog = pc.StandaloneProgram(rt, costs, quota, timer_irqs=irqs)
    fn = pc._load_recovered("1010:0000")
    params = set(inspect.signature(fn).parameters)
    regs = {r: boot.get(r, 0) for r in ("ax", "bx", "cx", "dx", "si", "di",
                                        "bp", "sp", "ds", "es", "ss", "cs")
            if r in params}
    if "_flags_in" in params:
        regs["_flags_in"] = boot.get("flags", 2)
    if "_df" in params:
        regs["_df"] = (boot.get("flags", 0) >> 10) & 1
    shim = SimpleNamespace(dos=rt.dos)
    pb.apply_to_runtimes(0, (shim,), deliver=lambda _r, sc: prog.queue_scancode(sc))
    prog.start(fn, regs)
    digs = []
    for b in range(1, boundaries):
        pb.apply_to_runtimes(b, (shim,), deliver=lambda _r, sc: prog.queue_scancode(sc))
        if not prog.advance_boundary():
            break
        h = hashlib.sha1()
        if prog.park_state is not None:
            h.update(repr(sorted((k, v) for k, v in prog.park_state[0].items()
                                 if isinstance(v, int))).encode())
        h.update(rt.mem.data)
        digs.append(h.hexdigest())
    prog.stop()
    return digs


def test_override_is_byte_identical_to_the_generated_corpus():
    off = _run(native=False, boundaries=420)
    on = _run(native=True, boundaries=420)
    assert len(on) == len(off) and len(on) > 300
    for b, (a, c) in enumerate(zip(off, on), start=1):
        assert a == c, f"native override diverges from the generated corpus at boundary {b}"


def test_the_override_was_actually_installed():
    for m in list(sys.modules):
        if m.startswith(("lemmings", "play_cpuless")):
            del sys.modules[m]
    import play_cpuless as pc
    pc._NATIVE = True
    pc._native_done = False
    pc._load_recovered("1010:0000")
    mod = sys.modules["lemmings.recovered.func_1010_7d0d"]
    assert "overrides" in Path(mod.__file__).as_posix(), \
        "the recovered name did not resolve to the override"


def _blocks(lines):
    """Map block number -> its source lines, for one recovered/override file."""
    import re
    starts = [(int(re.match(r"\s{8}if bb == (\d+):", ln).group(1)), i)
              for i, ln in enumerate(lines) if re.match(r"\s{8}if bb == \d+:", ln)]
    tail = next(i for i, ln in enumerate(lines)
                if "unreachable dispatch" in ln)
    out = {}
    for k, (n, s) in enumerate(starts):
        e = starts[k + 1][1] if k + 1 < len(starts) else tail
        out[n] = lines[s:e]
    return out


def test_the_contract_bearing_blocks_are_verbatim():
    """The fused override keeps the outer/middle scaffolding EXACTLY -- the
    stack push/pop of cx/di, the stride arithmetic, the final flags -- so those
    blocks must be byte-identical to the live recovered source.  Only the inner
    loop (12-15) and the head (docstring + _ROT4 + guard) may differ."""
    rec = _blocks((ROOT / "lemmings" / "recovered" / "func_1010_7d0d.py")
                  .read_text(encoding="utf-8").splitlines())
    ovr = _blocks((ROOT / "lemmings" / "native" / "overrides"
                   / "func_1010_7d0d.py").read_text(encoding="utf-8").splitlines())
    VERBATIM = (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 16, 17, 18)
    for n in VERBATIM:
        assert ovr[n] == rec[n], f"block {n} is not verbatim -- regenerate the override"
    for n in (12, 13, 14, 15):
        assert ovr[n] != rec[n], f"inner-loop block {n} should have been rewritten"


def test_rot4_table_matches_the_recovered_rotate():
    """_ROT4 must reproduce the recovered shl+rcl+rcl+rcl of 0x00YY exactly, for
    every byte -- it is the whole arithmetic content of the fused loop."""
    import importlib
    ovr = importlib.import_module(
        "lemmings.native.overrides.func_1010_7d0d")

    def recovered_rotate(yy):
        ax = yy & 0xFF                      # al = yy, ah = 0 (xor ah,ah)
        cf = (ax >> 15) & 1                 # shl ax,1
        ax = (ax << 1) & 0xFFFF
        for _ in range(3):                  # rcl ax,1  x3
            c = ((1 if cf else 0) << 16) | ax
            c = ((c << 1) | (c >> 16)) & 0x1FFFF
            ax = c & 0xFFFF
            cf = (c >> 16) & 1
        return ax & 0xFF, (ax >> 8) & 0xFF

    for yy in range(256):
        assert ovr._ROT4[yy] == recovered_rotate(yy), f"_ROT4 wrong for {yy:#04x}"


def test_mid_rotation_dynamic_entry_fails_loud():
    """The fused loop cannot serve a dynamic arrival inside one iteration; it
    must RAISE, never return a wrong answer.  (Never reached at runtime.)"""
    import importlib
    ovr = importlib.import_module("lemmings.native.overrides.func_1010_7d0d")
    from dos_re.memory import Memory
    with pytest.raises(NotImplementedError):
        ovr.func_1010_7d0d(Memory(), None, _entry_ip=0x7D69)
