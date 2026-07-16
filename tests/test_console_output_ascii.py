"""Console/log output must be ASCII-clean (parent-repo half).

Same rule as dos_re/tests/test_console_output_ascii.py, applied to the port's
scripts and the lemmings package: NON-DOCSTRING string literals contain only
ASCII, so runtime messages never turn into mojibake (``ÔÇö``) on a Windows
console decoding a legacy codepage.  Generated modules under lifted/functions
are exempt here — their templates live in dos_re.lift.emit, which the dos_re
half of this test covers.
"""
from __future__ import annotations

import ast
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCAN_DIRS = [REPO / "scripts", REPO / "lemmings"]
SKIP_PARTS = {"__pycache__", "functions"}   # lifted/functions = generated


def _docstring_ids(tree: ast.Module) -> set[int]:
    ds: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef,
                             ast.ClassDef)):
            if (node.body and isinstance(node.body[0], ast.Expr)
                    and isinstance(node.body[0].value, ast.Constant)
                    and isinstance(node.body[0].value.value, str)):
                ds.add(id(node.body[0].value))
    return ds


def test_non_docstring_string_literals_are_ascii():
    offenders = []
    for d in SCAN_DIRS:
        for p in d.rglob("*.py"):
            if any(s in p.parts for s in SKIP_PARTS):
                continue
            tree = ast.parse(p.read_text(encoding="utf-8"), filename=str(p))
            ds = _docstring_ids(tree)
            for node in ast.walk(tree):
                if (isinstance(node, ast.Constant) and isinstance(node.value, str)
                        and id(node) not in ds
                        and any(ord(c) > 127 for c in node.value)):
                    bad = sorted({c for c in node.value if ord(c) > 127})
                    offenders.append(
                        f"{p.relative_to(REPO)}:{node.lineno} contains "
                        f"{[hex(ord(c)) for c in bad]}")
    assert not offenders, (
        "non-ASCII in printable string literals (mojibake on Windows consoles); "
        "use ASCII equivalents (-- ... section):\n  " + "\n  ".join(offenders))
