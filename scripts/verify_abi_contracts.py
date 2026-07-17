"""verify_abi_contracts.py -- the M3b end-to-end contract proof (slice 1).

Installs the generated contract-proof shadows (lemmings/recovered_abi):
every register output the ABI-contract census (dos_re.lift.contracts)
proved caller-unobserved is XOR-perturbed at the mechanical boundary of its
function.  Then the standard CPUless acceptance gate replays the recorded
demo against the interpreted oracle in lockstep.

ORACLE-CLEAN means the narrowed contracts HOLD end to end: no caller, no
boundary register digest, no dispatch path observes any dropped output --
so the ABI-recovered public contracts may drop them for real.  A divergence
names the first observing boundary: the contract census is wrong there
(fix the inference; the shadows and this gate are the arbiter, never the
other way around).

Usage:
    pypy scripts/verify_abi_contracts.py [--boundaries N] [--demo PATH|GLOB]
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dos_re"))

# Shadows FIRST: the acceptance harness imports the recovered graph, and
# every import (plus the loader's retro-patch of its own transitive pulls)
# must resolve the shadowed functions to their poisoned entries.
from lemmings.recovered_abi.shadow_loader import install_shadows  # noqa: E402


def main(argv=None) -> int:
    n, patched = install_shadows()
    print(f"contract-proof shadows installed: {n} functions "
          f"(XOR-poisoned dropped outputs), {patched} stale bindings "
          f"rebound", flush=True)
    import scripts.acceptance_cpuless as acc
    rc = acc.main(argv)
    if rc == 0:
        print("ABI-CONTRACT PROOF PASSED: the acceptance gate is "
              "oracle-clean with every census-dropped output poisoned -- "
              "the narrowed contracts hold end to end.", flush=True)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
