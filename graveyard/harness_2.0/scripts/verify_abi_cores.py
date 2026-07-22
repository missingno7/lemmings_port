"""verify_abi_cores.py -- run the GAME on the de-stacked ABI cores.

Until this passes, the ABI cores are proven only in isolation: the seeded
differential (dos_re/tools/abi_core_verify.py) compares one core against
one mechanical reference over synthetic states, and NOTHING executes them.
This installs them into the standalone runtime and replays the canonical
demo against the interpreted oracle.

What it proves that the differential cannot:

  * the cores composed with the still-MECHANICAL rest of the graph (in
    isolation they only ever call each other);
  * virtual-time threading against the REAL PIT rather than a stub;
  * real call sequences, interleaving and state distributions instead of
    pseudo-random seeds.

THE DEAD-STACK MASK IS REQUIRED HERE.  A de-stacked core deliberately
writes no push/pop residue while the oracle's memory image has it, so the
byte-exact comparison would diverge at the first boundary after a core
runs.  `--dead-stack-window` masks exactly the architecturally-dead region
below sp; it is bounded and refuses to reach this game's ss:[0x00..]
globals (see tests/test_dead_stack_mask.py, which proves a divergence
anywhere else is still caught).

Usage:
    pypy scripts/verify_abi_cores.py [--boundaries N] [--demo GLOB]
                                     [--dead-stack-window 0x800]
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dos_re"))

# Cores FIRST: the acceptance harness imports the recovered graph, and every
# import (plus the loader's retro-patch of its own transitive pulls) must
# resolve a substituted function to its core-backed adapter.
from lemmings.recovered_abi.core_loader import install_cores  # noqa: E402

DEFAULT_WINDOW = "0x800"


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not any(a.startswith("--dead-stack-window") for a in argv):
        argv += ["--dead-stack-window", DEFAULT_WINDOW]

    n, patched = install_cores()
    print(f"de-stacked ABI cores installed: {n} functions "
          f"({patched} stale bindings rebound) -- the game now RUNS on "
          f"register-free, de-stacked contracts", flush=True)

    entered = _count_entries()

    import scripts.acceptance_cpuless as acc
    rc = acc.main(argv)
    if rc:
        return rc

    # ANTI-VACUITY.  "Installed" is not "executed": if the substitution had
    # silently failed -- a stale binding, an import ordering change, a
    # sys.modules key that no longer matches -- the demo would run entirely
    # on mechanical code and still print PASS.  A pass that cannot fail is
    # not evidence, so the run must show the cores were actually entered.
    live = sum(1 for v in entered.values() if v)
    calls = sum(entered.values())
    if not calls:
        print("ABI-CORE INTEGRATION VACUOUS: the demo was oracle-clean but "
              "entered ZERO installed cores -- the substitution did not take "
              "effect and this run proves nothing.", flush=True)
        return 1
    print(f"ABI-CORE INTEGRATION PASSED: the canonical demo is oracle-clean "
          f"with the de-stacked cores executing the game "
          f"({live}/{n} cores entered, {calls} calls). "
          f"The cores are no longer proven only in isolation.", flush=True)
    return 0


def _count_entries():
    """Wrap every installed core so the run can prove it was entered.

    Counting is the cheap half of the negative control: poisoning a hot core
    (which makes the demo diverge) proves the cores are load-bearing, but it
    needs a separate red run.  This rides along on every green run.
    """
    from lemmings.recovered_abi.core_loader import STEMS
    counts = {}
    for stem in STEMS:
        mod = sys.modules.get("lemmings.recovered.func_" + stem)
        name = "func_" + stem
        orig = getattr(mod, name, None) if mod is not None else None
        if orig is None:
            continue
        counts[stem] = 0

        def _wrap(orig=orig, stem=stem):
            def w(*a, **k):
                counts[stem] += 1
                return orig(*a, **k)
            return w

        w = _wrap()
        setattr(mod, name, w)
        # rebind in any module that already imported the function by value
        for nm, m in list(sys.modules.items()):
            if m is not None and nm.startswith("lemmings.recovered."):
                if getattr(m, name, None) is orig:
                    setattr(m, name, w)
    return counts


if __name__ == "__main__":
    raise SystemExit(main())
