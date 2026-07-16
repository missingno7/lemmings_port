"""Lemmings driver for tools/hook_bisect.py — localize a VMless-graph divergence.

hook_bisect is game-agnostic; this supplies the game knowledge: how to boot a
runtime with a chosen subset of the VMless lifted corpus installed, how to advance one
tick-v1 boundary, and how to digest guest state.  When the assembled VMless lifted
graph diverges from the interpreted oracle, hook_bisect binary-searches the
installed set through this driver to name the smallest responsible subset.

Why the UNLINKED corpus: a linked caller runs its callee's lifted code directly
(``call_installed_hook_like_near_call`` uses the LINKS-bound function when the
callee is not registered), so a linked callee cannot be cleanly excluded — it
rides along with its caller and the bisection cannot subtract it.  Installing
the UNLINKED modules makes every hook independent: an excluded entry's callers
fall back to ``emulate_call`` into the interpreter, so removing a hook truly
removes its effect.  The responsible FUNCTION is the same whether linked or
not (a wrong lifted body is wrong either way), so the unlinked bisection finds
the real culprit; the fix (re-emit that function) then applies to the linked
build too.

The unlinked corpus is emitted on demand into the scratchpad via
``tools/liftemit`` so the driver is self-contained and reproducible.
"""
from __future__ import annotations

import hashlib
import importlib.util
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = ROOT / "artifacts" / "snapshots" / "gameplay_settled"
EXE = ROOT / "assets" / "vgalemmi.exe"
GAME_ROOT = ROOT / "assets"
ENTRIES = None  # resolved lazily (see _entries_file)


def _entries_file() -> Path:
    """The census entry list.  Prefer a committed one; fall back to deriving it
    from the on-disk lifted modules (their filenames ARE the entries)."""
    for cand in (ROOT / "artifacts" / "lift" / "entries.txt",
                 ROOT / "lemmings" / "lifted" / "functions" / "entries.txt"):
        if cand.is_file():
            return cand
    # derive from module filenames
    derived = ROOT / "lemmings" / "lifted" / "functions"
    out = Path(os.environ.get("TEMP", "/tmp")) / "lem_entries_derived.txt"
    keys = []
    for p in sorted(derived.glob("lifted_*.py")):
        _, cs, ip = p.stem.split("_")
        keys.append(f"{int(cs, 16):04X}:{int(ip, 16):04X}")
    out.write_text("\n".join(keys) + "\n")
    return out


class Driver:
    def __init__(self, repro_dir=None):
        self.repro_dir = repro_dir
        os.environ.setdefault("DOSRE_OPL3_BACKEND", "fast")
        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))
        if str(ROOT / "dos_re") not in sys.path:
            sys.path.insert(0, str(ROOT / "dos_re"))
        self.emit_dir = self._ensure_unlinked_corpus()
        self._keys = self._scan_keys()
        self._cache: dict[str, object] = {}

    # -- corpus ------------------------------------------------------------
    def _ensure_unlinked_corpus(self) -> Path:
        """Emit the UNLINKED corpus into the scratchpad (idempotent per run)."""
        scratch = Path(os.environ.get("DOSRE_BISECT_DIR",
                                      Path(os.environ.get("TEMP", "/tmp")) /
                                      "lem_bisect_unlinked"))
        scratch.mkdir(parents=True, exist_ok=True)
        # Re-emit only if empty (deterministic bytes, so reuse is safe).
        if not any(scratch.glob("lifted_*.py")):
            import subprocess
            from lemmings.facts import write_heads_file
            heads = write_heads_file(scratch / "_boundary_heads.txt")
            subprocess.run(
                [sys.executable, str(ROOT / "dos_re" / "tools" / "liftemit.py"),
                 "--exe", str(EXE), "--game-root", str(GAME_ROOT),
                 "--snapshot", str(SNAPSHOT), "--entries-file", str(_entries_file()),
                 "--boundary-heads", f"@{heads}",
                 "--drop-dead-flags",
                 "--emit-dir", str(scratch)],
                check=True)
        return scratch

    def _scan_keys(self):
        # Exclude the keep-interpreted set (computed boundary shadows +
        # declared recovery facts — lemmings.facts.vmless_skip_set): the
        # VMless shell never installs these, so the bisector must bisect the
        # SAME set the shell assembles.  A genuinely-new problem function is
        # not in this set, so it still appears and gets localized.
        from lemmings.facts import vmless_skip_set
        skip = vmless_skip_set(self.emit_dir)
        keys = []
        for p in sorted(self.emit_dir.glob("lifted_*.py")):
            _, cs, ip = p.stem.split("_")
            if "%04X:%04X" % (int(cs, 16), int(ip, 16)) in skip:
                continue
            keys.append((int(cs, 16), int(ip, 16)))
        return keys

    def all_keys(self):
        return list(self._keys)

    # -- runtime -----------------------------------------------------------
    def _load(self, cs, ip):
        name = f"lifted_{cs:04x}_{ip:04x}"
        if name not in self._cache:
            p = self.emit_dir / f"{name}.py"
            spec = importlib.util.spec_from_file_location(name, p)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            self._cache[name] = getattr(mod, name)
        return self._cache[name]

    def fresh(self, install):
        from lemmings.runtime import create_lemmings_runtime
        rt = create_lemmings_runtime(str(EXE), game_root=str(GAME_ROOT),
                                     install_replacements=False, feed_boot_menu=True)
        for (cs, ip) in install:
            fn = self._load(cs, ip)
            rt.cpu.replacement_hooks[(cs, ip)] = fn
            rt.cpu.hook_names[(cs, ip)] = f"lifted_{cs:04x}_{ip:04x}"
            mod = sys.modules.get(f"lifted_{cs:04x}_{ip:04x}")
            for entry_key, bb in getattr(mod, "RESUME_ENTRIES", {}).items() if mod else ():
                r_cs, r_ip = (int(x, 16) for x in entry_key.split(":"))

                def _resume(cpu2, _fn=fn, _bb=bb):
                    _fn(cpu2, bb=_bb)

                _resume.owns_time = getattr(fn, "owns_time", False)
                rt.cpu.replacement_hooks[(r_cs, r_ip)] = _resume
        if install:
            rt._vmless_boundary_observers = True
        return rt

    def advance(self, rt):
        from lemmings.tick_clock import advance_boundary
        advance_boundary(rt)

    def digest(self, rt):
        h = hashlib.sha1()
        h.update(repr(rt.cpu.s.snapshot()).encode())
        h.update(rt.cpu.mem.data)
        return h.digest()
