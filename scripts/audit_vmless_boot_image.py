"""audit_vmless_boot_image.py -- Lemmings wrapper over the framework's generic
boot-image audit (``dos_re/tools/audit_boot_image.py``).

Supplies only the port defaults: the generated image location and the shared
recovery IR the poison is judged against.  Part of CI: a boot image that
carries any recovered code byte not declared ``code_as_data`` fails.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "dos_re" / "tools"))

from audit_boot_image import main as audit_main  # noqa: E402


def main(argv=None) -> int:
    args = list(argv) if argv is not None else sys.argv[1:]
    if not any(a.startswith("--boot-dir") for a in args):
        args += ["--boot-dir", str(ROOT / "generated" / "vmless_boot")]
    if not any(a.startswith("--ir") for a in args):
        args += ["--ir", str(ROOT / "artifacts" / "lift" / "recovery_ir.json")]
    return audit_main(args)


if __name__ == "__main__":
    raise SystemExit(main())
