"""lint_cpuless_independence.py -- Lemmings wrapper over the framework's
generic CPU-independence lint (``dos_re/tools/lint_cpuless.py``).

Supplies only the port configuration: the standalone runner, the recovered
corpus, and which modules count as a CPU carrier for this port.

The question it answers: can play_cpuless -- or any recovered function --
reach a CPU, silently fall back to the VMless lifted graph, or import a
CPU-ABI adapter?  The runner's runtime import guard already raises if one is
*executed*; this proves it statically, for every path, including the ones the
demo corpus never takes.

Exit code 0 = CPU-free; nonzero = a forbidden edge was found.  Part of CI.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "dos_re" / "tools"))

from lint_cpuless import main as lint_main  # noqa: E402

PORT_ARGS = [
    "--repo-root", str(ROOT),
    # the standalone runner (its function-local imports are followed: they
    # are lazy only so the import guard can arm first)
    "--root", "scripts/play_cpuless.py",
    # the Android entry point: another HOST for the same standalone program,
    # so it stands inside the same wall -- a mobile shell that dragged in the
    # interpreter would break the claim just as loudly as the desktop one.
    "--root", "main.py",
    # the recovered corpus: pure computation, imports nothing but siblings
    "--recovered-root", "lemmings/recovered",
    "--recovered-prefix", "lemmings.recovered",
    # the CPU carriers, for this port (must mirror play_cpuless's
    # FORBIDDEN_IMPORTS -- test_cpuless_independence.py pins them together)
    "--forbidden-module", "dos_re.cpu",
    "--forbidden-module", "dos_re.cpu386",
    "--forbidden-module", "dos_re.lift.install",
    "--forbidden-module", "dos_re.lift.runtime",
    "--forbidden-module", "dos_re.runtime",
    "--forbidden-module", "lemmings.lifted",
    "--local-prefix", "dos_re",
    "--local-prefix", "lemmings",
    "--local-prefix", "tools",
    "--package-dir", "tools=tools",
]


def main(argv=None) -> int:
    return lint_main(PORT_ARGS + list(argv or []))


if __name__ == "__main__":
    raise SystemExit(main())
