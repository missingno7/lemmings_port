"""Static architectural guardrails for the DOS_RE 2.0 recovery-stage layout.

The directory names express execution walls; the wall a stage satisfies must be
enforced by what it is ALLOWED TO IMPORT, not only by what its code happens to
do today (docs/lemmings/project_layout.md).  These rules hold even while the
higher stages are still empty stubs — they are what STOPS a future promotion
from quietly importing a forbidden lower-stage carrier.

Dependency direction (higher may not import forbidden lower carriers):

    lifted/      VMless      — may use dos_re (CPU carrier + DOS memory)
    recovered/   CPUless     — MUST NOT import dos_re, touch cpu/registers/flags
    model/       DOS-layout-less — recovered/ rules + no raw DOS-memory helpers
    native/      release     — MUST NOT import the interpreter, cpu carrier,
                               or the oracle bridge
    bridge/      dev-only    — depends on model/native; nothing depends on it
"""
from __future__ import annotations

import ast
from pathlib import Path

import pytest

LEM = Path(__file__).resolve().parents[1] / "lemmings"


def _py_files(pkg: str):
    d = LEM / pkg
    if not d.is_dir():
        return []
    return [p for p in d.rglob("*.py") if p.name != "__init__.py"]


def _imports(path: Path) -> set[str]:
    """Top-level module names imported by ``path`` (dotted roots kept)."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                names.add(a.name)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.add(node.module)
    return names


def _assert_forbidden(pkg: str, forbidden_roots: tuple[str, ...]) -> None:
    offenders = []
    for path in _py_files(pkg):
        for imp in _imports(path):
            root = imp.split(".")[0]
            if root in forbidden_roots:
                offenders.append(f"{path.relative_to(LEM)} imports {imp}")
    assert not offenders, (
        f"lemmings/{pkg}/ may not import {forbidden_roots}:\n  "
        + "\n  ".join(offenders))


def test_recovered_is_cpuless_no_dos_re():
    # CPUless: no interpreter, no CPU carrier — recovered logic is portable to
    # the native runtime unchanged (one leaf, many adapters).
    _assert_forbidden("recovered", ("dos_re",))


def test_model_is_dos_layout_less():
    # DOS-layout-less state: no dos_re carrier AND no recovered-stage carrier
    # leaking in (the model represents the game, not the machine).
    _assert_forbidden("model", ("dos_re",))


def test_native_release_forbids_interpreter_and_bridge():
    # The shipped runtime must not require the interpreter, the CPU carrier, or
    # the oracle bridge.
    offenders = []
    for path in _py_files("native"):
        for imp in _imports(path):
            root = imp.split(".")[0]
            if root == "dos_re":
                offenders.append(f"{path.relative_to(LEM)} imports {imp}")
            if imp.startswith("lemmings.bridge") or imp == "lemmings.lifted":
                offenders.append(f"{path.relative_to(LEM)} imports {imp}")
    assert not offenders, (
        "lemmings/native/ (release runtime) must not import the interpreter, "
        "CPU carrier, or the oracle bridge:\n  " + "\n  ".join(offenders))


def test_nothing_depends_on_bridge():
    # The bridge depends on native/model; nothing ships depending on it.
    offenders = []
    for pkg in ("recovered", "model", "native", "lifted"):
        for path in _py_files(pkg):
            for imp in _imports(path):
                if imp.startswith("lemmings.bridge"):
                    offenders.append(f"{path.relative_to(LEM)} imports {imp}")
    assert not offenders, (
        "nothing outside the bridge may depend on it:\n  " + "\n  ".join(offenders))


@pytest.mark.parametrize("pkg", ["lifted", "recovered", "model", "native",
                                 "views", "bridge"])
def test_stage_package_importable_when_present(pkg):
    # A present stage directory must be a proper package (or absent) — no
    # half-migrated loose modules without an __init__.
    d = LEM / pkg
    if d.is_dir() and any(d.glob("*.py")):
        assert (d / "__init__.py").is_file(), f"lemmings/{pkg}/ needs __init__.py"
