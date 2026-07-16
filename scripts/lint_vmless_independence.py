"""lint_vmless_independence.py -- Lemmings wrapper over the framework's
generic independence lint (``dos_re/tools/lint_independence.py``).

Supplies only the port configuration: the roots of the strict-VMless runtime
surface and the Lemmings adapter names that count as loader edges (they boot
from the EXE / run the PKLITE loader, so the EXE-independent runtime may never
import them at module level).

Exit code 0 = independent; nonzero = a forbidden edge was found.  Part of CI.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "dos_re" / "tools"))

from lint_independence import main as lint_main  # noqa: E402

PORT_ARGS = [
    "--repo-root", str(ROOT),
    "--root", "scripts/play_vmless.py",
    "--root", "lemmings/vmless_boot.py",
    "--local-prefix", "lemmings",
    # Lemmings adapter loader entry points (game knowledge, not framework):
    "--forbidden", "create_lemmings_runtime",
    "--forbidden", "load_lemmings_snapshot",
    "--forbidden", "run_to_canonical_entry",
]


def main() -> int:
    return lint_main(PORT_ARGS)


if __name__ == "__main__":
    raise SystemExit(main())
