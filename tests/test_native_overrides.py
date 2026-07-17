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


def test_override_untouched_lines_match_the_recovered_source():
    """Only dead-flag lines in the hot blocks may differ; everything else must
    be verbatim.  Compares the two files block by block."""
    rec = (ROOT / "lemmings" / "recovered" / "func_1010_7d0d.py").read_text(
        encoding="utf-8").splitlines()
    ovr = (ROOT / "lemmings" / "native" / "overrides"
           / "func_1010_7d0d.py").read_text(encoding="utf-8").splitlines()
    HOT = {"bb == 12", "bb == 13", "bb == 14", "bb == 15"}

    def strip_hot_and_doc(lines):
        out, i, in_hot = [], 0, False
        # drop the module docstring (it legitimately differs)
        assert lines[0].startswith('"""')
        i = 1
        while not lines[i - 1].rstrip().endswith('"""') or i == 1:
            i += 1
        for ln in lines[i:]:
            import re
            m = re.match(r"\s{8}if (bb == \d+):", ln)
            if m:
                in_hot = m.group(1) in HOT
            if not in_hot:
                out.append(ln)
        return out

    assert strip_hot_and_doc(ovr) == strip_hot_and_doc(rec), \
        "the override changed a line outside the hot blocks -- regenerate it"
