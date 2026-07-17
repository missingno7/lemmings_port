"""cpuless_diag.py -- development instruments for the standalone CPUless
program.  These used to live in play_cpuless.py behind flags.

They were moved out for a structural reason, not a cosmetic one: the RELEASE
package (the Android APK) is derived from play_cpuless's own import closure --
whatever the runner can reach, the phone must carry (see
tests/test_android_release_payload.py).  A diagnostic branch inside the runner
therefore shipped its tooling to every device; ``--closure`` alone dragged
dos_re/tools/cpuless_closure.py along.  The runner now plays the game and
nothing else, and these keep working here, unchanged.

Everything below still obeys the CPUless wall: it reuses play_cpuless's own
boot/loader, so it imports no interpreter, no lifted graph, no CPU.  (This
module is NOT a lint root -- it is not part of the runtime -- but it cannot
reach a CPU anyway, because everything it touches is inside the wall.)

Usage:
    python scripts/cpuless_diag.py --closure     # runtime-closure report
    python scripts/cpuless_diag.py --run-root    # launch the root headless
    python scripts/cpuless_diag.py --call CS:IP  # run one promoted root, EXE-free
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dos_re"))

from scripts.play_cpuless import (  # noqa: E402
    CENSUS, CpuStandaloneWitness, DECLARED_ROOTS, IR, RECOVERED_DIR,
    _boot_runtime, _load_recovered, set_data_dirs)

_SUMMARY = (__doc__ or "cpuless_diag.py -- CPUless development instruments"
            ).splitlines()[0]


def closure_report() -> int:
    """Which functions the declared roots reach, and which of those are not
    promoted yet: the CPUless frontier."""
    from tools.cpuless_closure import walk_closure, _promoted_keys
    import json
    ir = json.loads(IR.read_text(encoding="utf-8"))
    promoted = _promoted_keys(RECOVERED_DIR)
    refusals = {}
    if CENSUS.is_file():
        for reason, keys in json.loads(
                CENSUS.read_text(encoding="utf-8")).get("refused", {}).items():
            for k in keys:
                refusals[k.upper()] = reason
    rep = walk_closure(ir, DECLARED_ROOTS, promoted, refusals)
    print(f"CPUless runtime closure from roots {DECLARED_ROOTS}:")
    print(f"  reachable: {rep['reached']}  promoted-reached: "
          f"{rep['promoted_reached']}  frontier: {len(rep['frontier'])}")
    from collections import Counter
    for reason, n in Counter(rep["frontier"].values()).most_common():
        print(f"    {reason:<34} {n}")
    print(f"  CLOSURE COMPLETE (standalone-runnable): {rep['closure_complete']}")
    if not rep["closure_complete"]:
        first = next(iter(rep["frontier"]))
        print(f"  first frontier witness: {first} ({rep['frontier'][first]})")
    return 0


def run_root(key: str) -> int:
    """Launch the standalone CPUless program at a declared root: boot the
    generated data-only image, take the register file from the boot state,
    and call the root's recovered function through the dispatch-aware
    runtime.  Stops at the FIRST unpromoted edge or unknown dynamic selector
    with a structured witness -- never a CPU/interpreter fallback."""
    import json
    from scripts.play_cpuless import BOOT_DIR
    runtime = _boot_runtime()
    meta = json.loads((BOOT_DIR / "state.json").read_text(encoding="utf-8"))
    boot_regs = meta.get("cpu", {})
    try:
        fn = _load_recovered(key)
        import inspect
        params = set(inspect.signature(fn).parameters)
        regs = {r: boot_regs.get(r, 0)
                for r in ("ax", "bx", "cx", "dx", "si", "di", "bp", "sp",
                          "ds", "es", "ss", "cs") if r in params}
        out, compat = runtime.call(fn, **regs)
    except CpuStandaloneWitness as w:
        print(f"CPUless standalone STOP (frontier witness): {w}")
        return 4
    except Exception as e:                              # noqa: BLE001
        if type(e).__name__ == "UnknownDispatchTarget":
            print(f"CPUless standalone STOP (dispatch witness): {e}")
            print(f"  selector: {getattr(e, 'key', '?')}  "
                  f"regs: {getattr(e, 'regs', {})}")
            return 4
        raise
    print(f"ran root {key} standalone to completion: outputs={out} "
          f"cost={compat['cost']} clock={runtime.clock}")
    return 0


def call_one(key: str) -> int:
    runtime = _boot_runtime()
    fn = _load_recovered(key)
    import inspect
    regs = {p: 0 for p in inspect.signature(fn).parameters
            if p not in ("mem", "plat", "_base", "_entry_ip", "_df")}
    out, compat = runtime.call(fn, **regs)
    print(f"ran {key} standalone: outputs={out} cost={compat['cost']} "
          f"clock={runtime.clock}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=_SUMMARY)
    ap.add_argument("--closure", action="store_true",
                    help="report the runtime closure from the declared roots")
    ap.add_argument("--run-root", action="store_true",
                    help="launch the program at the declared root with the "
                         "boot-image register file; stops at the first "
                         "unpromoted edge with a structured witness")
    ap.add_argument("--call", default=None,
                    help="run one promoted root function CS:IP through the "
                         "standalone CPUless runtime (EXE-free, VM-free)")
    ap.add_argument("--boot-dir", default=None)
    ap.add_argument("--game-root", default=None)
    args = ap.parse_args(argv)
    set_data_dirs(args.boot_dir, args.game_root)

    if args.closure:
        return closure_report()
    if args.run_root:
        return run_root(DECLARED_ROOTS[0])
    if args.call:
        return call_one(args.call)
    ap.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
