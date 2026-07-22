"""abi_build.py -- the ONE command for an M3b (ABI-recovered) slice.

Runs the whole loop in the required order, with this port's paths already
bound:

    contract census  ->  emit ABI cores  ->  static wall  ->  differential

Why it exists: the four steps have long, flag-heavy invocations and a real
ORDERING dependency -- the census must be regenerated after any change to
the contract analysis, and the cores after any change to the emitter.
Running them by hand cost real mistakes during the slice work (a census not
regenerated after editing contracts.py; cores emitted without pruning, which
left a REFUSED function's module on disk).  A single command removes that
whole class of error.

Verification is INCREMENTAL by default: a core is re-verified only when its
generated source, its IR record, its contract, the state count, or the
toolchain changed.  A typical slice touches a handful of cores, so the
differential drops from ~10 minutes to seconds -- while anything that
actually changed is still fully re-proven.

Usage:
    python scripts/abi_build.py                 # census + emit + gate + verify
    python scripts/abi_build.py --no-verify     # fast structural check only
    python scripts/abi_build.py --full          # ignore the cache, verify all
    python scripts/abi_build.py --only 1010:4B68
    python scripts/abi_build.py --states 128    # deeper differential
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "dos_re" / "tools"

IR = "artifacts/lift/recovery_ir.json"
CENSUS = "artifacts/abi/contract_census.json"
CACHE = "artifacts/abi/verified.json"
ABI_DIR = "lemmings/recovered_abi"
ABI_BASE = "lemmings.recovered_abi"
IMPORT_BASE = "lemmings.recovered"
HEADS = "@artifacts/lift/boundary_heads.txt"
DISPATCH = "@artifacts/lift/dispatch_entries.txt"
ROOTS = "1010:0000"


def _run(label: str, argv: list[str], *, py: str = sys.executable) -> int:
    print(f"\n=== {label} ===", flush=True)
    t0 = time.time()
    rc = subprocess.call([py] + argv, cwd=ROOT)
    print(f"--- {label}: rc={rc} in {time.time() - t0:.1f}s", flush=True)
    return rc


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--no-verify", action="store_true",
                    help="skip the differential (census + emit + wall only)")
    ap.add_argument("--no-integrate", action="store_true",
                    help="emit cores only -- no adapters, no core_loader.py "
                         "(the game keeps running on mechanical code)")
    ap.add_argument("--full", action="store_true",
                    help="ignore the incremental cache; re-verify everything")
    ap.add_argument("--only", default="",
                    help="verify only these CS:IP cores (bisection)")
    ap.add_argument("--states", type=int, default=64)
    ap.add_argument("--pypy", default="pypy",
                    help="interpreter for the differential (much faster)")
    args = ap.parse_args(argv)

    rc = _run("contract census", [
        str(TOOLS / "contract_census.py"), "--ir", IR, "--roots", ROOTS,
        "--dyn-evidence", "artifacts/lift/indirect_sites.json",
        "--vector-evidence", "artifacts/lift/vector_sites.json",
        "--boundary-heads", HEADS, "--dispatch-entries", DISPATCH,
        "--out", CENSUS])
    if rc:
        return rc

    # --integrate is ON by default: it additionally emits the mechanical-shaped
    # adapters and core_loader.py.  Without them the cores are inert artifacts
    # that nothing executes, which is precisely the isolation-only trap the
    # integration proof exists to close.  Adapter refusals never cost a core;
    # they land in the manifest's `not_integrated` class.
    emit = [str(TOOLS / "abi_promote.py"), "--census", CENSUS,
            "--import-base", IMPORT_BASE, "--abi-base", ABI_BASE,
            "--out-dir", ABI_DIR, "--cores", "--ir", IR,
            "--boundary-heads", HEADS, "--dispatch-entries", DISPATCH,
            "--apply"]
    if not args.no_integrate:
        emit.append("--integrate")
    rc = _run("emit ABI cores", emit)
    if rc:
        return rc

    # The static wall is CHEAP and catches structurally-visible defects
    # (unbound composed-call args, stale modules, register-shaped contracts)
    # before the expensive differential runs.
    rc = _run("static wall", [
        str(TOOLS / "abi_gate.py"), "--abi-dir", ABI_DIR, "--census", CENSUS])
    if rc:
        print("\nWall failed -- fix the counters before spending a "
              "differential run.")
        return rc

    if args.no_verify:
        print("\n(skipped the differential: --no-verify)")
        return 0

    if args.full:
        Path(ROOT / CACHE).unlink(missing_ok=True)
    verify = [str(TOOLS / "abi_core_verify.py"), "--ir", IR,
              "--abi-dir", ABI_DIR, "--abi-base", ABI_BASE,
              "--census", CENSUS, "--states", str(args.states),
              "--cache", CACHE]
    if args.only:
        verify += ["--only", args.only]
    return _run("differential", verify, py=args.pypy)


if __name__ == "__main__":
    raise SystemExit(main())
