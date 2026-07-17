"""The release package contains the GAME and nothing else.

The APK is a release build: it must carry the recovered program and the runtime
it needs to run, and NOT the machinery used to build and prove it -- no
acceptance harness, no lints, no verify/probe/bisect tooling, no VM, no data.

The payload is DERIVED, never hand-listed, from two facts:

  1. runtime_payload()      -- every repo module the standalone runtime can
                               import (dos_re/tools/lint_cpuless.py), following
                               function-local imports at EVERY level and
                               pruning at the wall, plus the package
                               __init__.py files those modules need.
  2. the recovered corpus   -- imported BY NAME at runtime, so no static walk
                               sees it.  It IS the game.

Both halves were learned the hard way, on a phone: an APK packaged from the
WALL closure (which stops following lazy imports below the roots) died with
`ModuleNotFoundError: lemmings.input_waits` -- imported inside
lemmings.tick_clock._heads() and called on the first frame.

These tests simulate buildozer's own file filter over buildozer.spec, so a
spec/closure drift fails HERE -- on a desktop, in seconds -- instead of as an
ImportError on a phone.  They also pin the two guarantees the package makes:
no game data (rights) and no interpreter (the CPUless claim).
"""
from __future__ import annotations

import configparser
import sys
from fnmatch import fnmatch
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dos_re" / "tools"))

SPEC = ROOT / "android" / "buildozer.spec"

pytestmark = pytest.mark.skipif(not SPEC.is_file(), reason="no buildozer.spec")


def _spec_lists():
    cp = configparser.ConfigParser()
    cp.read(SPEC, encoding="utf-8")

    def getlist(key):
        raw = cp.get("app", key, fallback="")
        return [v.strip().lower() for v in raw.replace("\n", ",").split(",")
                if v.strip()]

    return (getlist("source.include_exts"), getlist("source.exclude_exts"),
            getlist("source.exclude_dirs"), getlist("source.exclude_patterns"),
            getlist("source.include_patterns"))


def packaged_files():
    """The files buildozer would copy into the APK, by its own algorithm
    (buildozer/__init__.py::_copy_application_sources): hidden paths skipped,
    directories pruned on a pattern match, include_patterns overriding
    exclude_patterns, then the extension filter."""
    inc_exts, exc_exts, exc_dirs, exc_pats, inc_pats = _spec_lists()
    out = []
    for dirpath, dirnames, filenames in __import__("os").walk(ROOT):
        rel = Path(dirpath).relative_to(ROOT).as_posix()
        rel = "" if rel == "." else rel
        if rel and any(part.startswith(".") for part in rel.split("/")):
            dirnames[:] = []
            continue
        froot = (rel.lower() + "/") if rel else ""
        if froot:
            excluded = any(froot.startswith(d if d.endswith("/") else d + "/")
                           for d in exc_dirs)
            if not excluded:
                excluded = any(fnmatch(froot, p) for p in exc_pats)
            if any(fnmatch(froot, p) for p in inc_pats):
                excluded = False
            if excluded:
                dirnames[:] = []          # buildozer prunes the whole subtree
                continue
        for fn in filenames:
            if fn.startswith("."):
                continue
            dfn = (froot + fn).lower()
            excluded = any(fnmatch(dfn, p) for p in exc_pats)
            if any(fnmatch(dfn, p) for p in inc_pats):
                excluded = False
            if excluded:
                continue
            ext = fn.rsplit(".", 1)[-1].lower() if "." in fn else ""
            if ext:
                if inc_exts and ext not in inc_exts:
                    continue
                if exc_exts and ext in exc_exts:
                    continue
            out.append(dfn)
    return set(out)


def expected_payload():
    """runtime_payload() + the recovered corpus, from the port's own lint
    configuration -- so the release list and the proven runtime cannot drift."""
    from lint_cpuless import runtime_payload
    sys.path.insert(0, str(ROOT / "scripts"))
    import lint_cpuless_independence as port

    roots, prefixes, pkg_dirs, forbidden = [], [], {}, []
    args = port.PORT_ARGS
    for i, a in enumerate(args):
        if a == "--root":
            roots.append((ROOT / args[i + 1]).resolve())
        elif a == "--local-prefix":
            prefixes.append(args[i + 1])
        elif a == "--forbidden-module":
            forbidden.append(args[i + 1])
        elif a == "--package-dir":
            k, _, v = args[i + 1].partition("=")
            pkg_dirs[k] = (ROOT / v).resolve()

    payload = set(runtime_payload(roots, ROOT, tuple(forbidden),
                                  tuple(prefixes), pkg_dirs))
    # the recovered corpus AND the native overrides: both imported BY NAME
    # (importlib), so invisible to any static walk.
    for p in (ROOT / "lemmings" / "recovered").glob("*.py"):
        payload.add(p.relative_to(ROOT).as_posix())
    for p in (ROOT / "lemmings" / "native" / "overrides").glob("*.py"):
        payload.add(p.relative_to(ROOT).as_posix())
    return {p.lower() for p in payload}


def test_the_package_is_exactly_the_game():
    packaged, expected = packaged_files(), expected_payload()
    extra = packaged - expected
    missing = expected - packaged
    assert not extra, ("buildozer.spec would ship files the runtime does not "
                       "need (a release carries the game, not the toolshed): "
                       + ", ".join(sorted(extra)[:20]))
    assert not missing, ("buildozer.spec would OMIT files the runtime reaches "
                         "-- the APK would ImportError on device: "
                         + ", ".join(sorted(missing)[:20]))


def test_the_recovered_game_is_actually_in_there():
    packaged = packaged_files()
    funcs = [p for p in packaged if p.startswith("lemmings/recovered/func_")]
    assert len(funcs) > 250, f"only {len(funcs)} recovered modules packaged"
    for must in ("main.py", "scripts/play_cpuless.py",
                 "lemmings/recovered/dispatch.py",
                 "lemmings/recovered/_dyncall.py",
                 "dos_re/dos_re/lift/platform.py"):
        assert must in packaged, f"{must} missing from the package"


def test_no_package_init_is_left_behind():
    """A missing __init__.py is invisible to the import-graph walk and fatal on
    device -- pin every package the payload spans."""
    packaged = packaged_files()
    for pkg in ("lemmings", "lemmings/recovered", "dos_re/dos_re",
                "dos_re/dos_re/lift"):
        init = f"{pkg}/__init__.py"
        if (ROOT / init).is_file():
            assert init in packaged, f"{init} missing -- {pkg} is unimportable"


def test_no_game_data_and_no_interpreter_ship():
    packaged = packaged_files()
    assert not [p for p in packaged
                if p.endswith((".dat", ".exe", ".bin", ".inf"))]
    for forbidden in ("dos_re/dos_re/cpu.py", "dos_re/dos_re/cpu386.py"):
        assert forbidden not in packaged
    assert not [p for p in packaged if p.startswith("lemmings/lifted/")]
    assert not [p for p in packaged if p.startswith(("assets/", "generated/",
                                                     "artifacts/"))]


def test_the_renderer_never_reaches_the_viewer_or_the_vm():
    """The port's rasterizer falls back to the framework decoder for modes it
    does not implement.  That decoder used to live in dos_re.player, which
    imports the interpreter at MODULE level -- so the standalone runtime had a
    live import path to the VM through its own renderer: invisible to the wall
    lint (function-local, below the roots) and unloadable in a release, which
    ships no CPU.  It now comes from the leaf, dos_re.framebuffer."""
    import ast
    src = (ROOT / "lemmings" / "render.py").read_text(encoding="utf-8")
    mods = {n.module for n in ast.walk(ast.parse(src))
            if isinstance(n, ast.ImportFrom) and n.module}
    assert "dos_re.player" not in mods, \
        "render.py reaches the VM viewer -- use dos_re.framebuffer (a leaf)"
    assert "dos_re.framebuffer" in mods
    packaged = packaged_files()
    assert "dos_re/dos_re/framebuffer.py" in packaged
    assert "dos_re/dos_re/player.py" not in packaged      # the viewer stays home


def test_no_diagnostics_ship():
    """The point of the release build: the harness stays home."""
    packaged = packaged_files()
    for p in packaged:
        base = p.rsplit("/", 1)[-1]
        assert not base.startswith(("acceptance_", "verify_", "lint_",
                                    "check_", "audit_", "probe_", "build_")), \
            f"diagnostic shipped in the release package: {p}"
    assert not [p for p in packaged if p.startswith("tests/")]
    assert not [p for p in packaged if p.startswith("lemmings/probes/")]
