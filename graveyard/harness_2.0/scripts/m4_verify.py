"""m4_verify.py -- run the M4 gates for the ds:[0xA949] promotion.

Three demo runs, each against the interpreted oracle at every boundary:

  one-step      import once at start, export + RE-IMPORT... no: export for
                comparison + re-poison each boundary.  (Import happens once;
                per-boundary export regenerates bytes for the digest.)
  continuation  identical flow, asserted explicitly: attach_import REFUSES a
                second import, so the run itself proves no re-import occurred.
  detached      the region-level detached-artifact gate: native state starts
                BLANK (schema defaults), the historical byte is poisoned from
                boot, and the image never supplies the value.  Sound only if
                the owning function writes before every read -- the oracle
                differential falsifies it otherwise.

The promoted core is installed through the SAME proven seam as the corpus
cores (standalone.install_overrides).  The runtime wall is in the native
accessor itself: unattached access, segment mismatch, undeclared offset all
raise.  The poison is the runtime proof that no historical reader remains.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dos_re"))

from lemmings.recovered_abi.core_loader import install_cores  # noqa: E402


def _install_promoted():
    from dos_re.lift.standalone import install_overrides
    import lemmings.m4.m4_core_1010_9967 as m4mod
    install_overrides("lemmings.recovered",
                      {"1010:9967": m4mod.func_1010_9967})


#: This script substitutes DE-STACKED ABI cores, exactly as
#: verify_abi_cores.py does, so it inherits the same comparison obligation:
#: those cores deliberately write no push/pop residue while the oracle's
#: image still has it.  Without this window the run diverges on
#: architecturally-dead bytes below sp -- which is what made this gate look
#: red while the M4 machinery was doing its job perfectly.  Keep it equal to
#: verify_abi_cores.DEFAULT_WINDOW; the mask is bounded and asserted not to
#: reach the ss:[0x00..] globals.
DEFAULT_WINDOW = "0x800"


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    mode = "import"
    if "--detached" in argv:
        argv.remove("--detached")
        mode = "detached"
    os.environ["M4_MODE"] = mode
    if not any(a.startswith("--dead-stack-window") for a in argv):
        argv += ["--dead-stack-window", DEFAULT_WINDOW]

    n, _ = install_cores()
    _install_promoted()
    print(f"M4 verify: {n} verified cores + promoted 1010:9967 "
          f"(mode={mode})", flush=True)

    import scripts.acceptance_cpuless as acc
    rc = acc.main(argv + ["--m4-bridge", "lemmings.m4.bridge_g_a949"])
    if rc == 0:
        from lemmings.m4.native_g_a949 import NATIVE
        if NATIVE.values is None:
            print("M4 GATE VACUOUS: native state was never attached")
            return 1
        print(f"M4 GATE PASSED ({mode}): oracle-clean with ds:[0xA949] "
              f"DETACHED -- native value {NATIVE.values!r}, historical byte "
              f"poisoned all run, authority transferred once.", flush=True)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
