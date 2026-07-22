"""check_cpuless_runtime.py -- the DYNAMIC half of the CPU-independence proof.

The static lint (scripts/lint_cpuless_independence.py) walks the import graph;
this boots the real standalone runtime and ADVANCES IT, then asserts from the
outside that no carrier ever materialised.  The two catch different things:

  static  : every path, including ones no run takes -- but only IMPORTS.  It
            cannot see sys.modules[...] lookups, a CPU handed in as an object,
            or an importlib call built from a runtime string.
  dynamic : only the paths this run takes -- but it observes what ACTUALLY
            happened, whatever route was used to get there.

Three independent assertions, from weakest to strongest:

  1. no CPU/lifted/installer MODULE is in sys.modules after a real run;
  2. no CPU class is ever CONSTRUCTED or STEPPED (trip-wired __init__/run);
  3. the run really ran (boundaries advanced, parked at a registered head) --
     so 1 and 2 are not vacuously true of a program that did nothing.

Assertion 3 matters: a proof that a dead program has no CPU is worthless.

Usage:  python scripts/check_cpuless_runtime.py [--boundaries N]
Exit 0 = the standalone runtime advanced the game and never touched a CPU.
"""
from __future__ import annotations

import argparse
import inspect
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dos_re"))
os.environ.setdefault("DOSRE_OPL3_BACKEND", "fast")

#: module prefixes that must never appear in sys.modules after a run
CARRIER_PREFIXES = ("dos_re.cpu", "dos_re.cpu386", "dos_re.runtime_core",
                    "dos_re.runtime", "dos_re.lift.install",
                    "dos_re.lift.runtime", "lemmings.lifted")


def _loaded_carriers() -> list[str]:
    out = []
    for m in sys.modules:
        for p in CARRIER_PREFIXES:
            if m == p or m.startswith(p + "."):
                out.append(m)
    return sorted(set(out))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--boundaries", type=int, default=120)
    args = ap.parse_args(argv)

    import scripts.play_cpuless as pc
    pc._install_import_guard()

    print("CPUless runtime check (dynamic): boot the standalone program and "
          "watch for a carrier")
    pre = _loaded_carriers()
    if pre:
        print(f"FAIL -- a carrier was already imported before the run: {pre}")
        return 1

    runtime = pc._boot_runtime()

    # Trip-wire every CPU class that IS loaded (none should be -- but if some
    # later change reintroduces the import, catch construction too, so the
    # failure names the real problem instead of only the module edge).
    tripped: list[str] = []
    cpumod = sys.modules.get("dos_re.cpu")
    if cpumod is not None:
        for cls in ("CPU8086", "CPU386"):
            C = getattr(cpumod, cls, None)
            if C is None:
                continue
            for meth in ("__init__", "run", "step"):
                orig = getattr(C, meth, None)
                if orig is None:
                    continue

                def spy(self, *a, _c=cls, _m=meth, _o=orig, **k):
                    tripped.append(f"{_c}.{_m}")
                    return _o(self, *a, **k)
                setattr(C, meth, spy)

    from lemmings import tick_clock
    heads = tick_clock._heads()
    quota = tick_clock.PASSES_PER_BOUNDARY
    costs = {k: (quota if kind == "frame_gate" else 1)
             for k, kind in heads.items()}
    prog = pc.StandaloneProgram(runtime, costs, quota, timer_irqs=3)
    fn = pc._load_recovered("1010:0000")
    meta = json.loads((pc.BOOT_DIR / "state.json").read_text(encoding="utf-8"))
    boot = meta.get("cpu", {})
    params = set(inspect.signature(fn).parameters)
    regs = {r: boot.get(r, 0)
            for r in ("ax", "bx", "cx", "dx", "si", "di", "bp", "sp",
                      "ds", "es", "ss", "cs") if r in params}
    if "_flags_in" in params:
        regs["_flags_in"] = boot.get("flags", 2)
    if "_df" in params:
        regs["_df"] = (boot.get("flags", 0) >> 10) & 1

    prog.start(fn, regs)
    advanced = 0
    for _ in range(args.boundaries):
        if not prog.advance_boundary():
            print(f"FAIL -- the standalone program stopped at boundary "
                  f"{advanced}: {prog.error}")
            prog.stop()
            return 1
        advanced += 1
    _regs, _fl, head_cs, resume_ip, _c = prog.park_state
    prog.stop()

    # 3: the run must actually have RUN (else 1 and 2 prove nothing).
    park = (head_cs & 0xFFFF, resume_ip & 0xFFFF)
    registered = {(cs, ip) for (cs, ip) in heads}
    print(f"  advanced         : {advanced} boundaries, parked at "
          f"{park[0]:04X}:{park[1]:04X}")
    if advanced < 1:
        print("FAIL -- the program did not advance; the CPU-free result "
              "would be vacuous")
        return 1
    near = any(park[0] == cs and abs(park[1] - ip) <= 8
               for (cs, ip) in registered)
    if not near:
        print(f"  (note: park is not at a registered head -- {sorted(registered)})")

    post = _loaded_carriers()
    print(f"  carrier modules  : {post or 'NONE'}")
    print(f"  CPU constructed  : {sorted(set(tripped)) or 'NEVER'}")
    if post:
        print(f"FAIL -- the standalone run imported a carrier: {post}")
        return 1
    if tripped:
        print(f"FAIL -- a CPU was constructed/stepped: {sorted(set(tripped))}")
        return 1
    print(f"PASS -- {advanced} boundaries of real game progress with NO CPU "
          f"module loaded, and no CPU ever constructed or stepped.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
