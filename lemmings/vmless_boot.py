"""Lemmings strict-VMless boot -- the port-side adapter over the framework's
EXE-independence machinery (``dos_re.independence``, dos_re_2.0 section 1a').

Everything ENFORCEMENT-shaped lives in the framework and is shared by every
port: :class:`VMlessViolation`, the file-access guard, the headless image boot,
the interpreter poison, and the derived independence banner.  This module adds
only the Lemmings knowledge: where the generated boot image and lifted corpus
live, and the recovery-facts gate (the keep-interpreted queue must be EMPTY for
a strict-VMless session).

The image itself is produced by ``scripts/build_vmless_boot_image.py`` (the
build-time step that consumes ``vgalemmi.exe`` -- the runtime never does).
"""
from __future__ import annotations

from pathlib import Path

from dos_re.independence import (  # noqa: F401  (re-exported port API)
    VMlessViolation,
    boot_vmless_image,
    exe_access_guard,
    exe_access_guard_from_manifest,
    independence_report,
    load_boot_manifest,
)

BOOT_DIR = Path(__file__).resolve().parents[1] / "generated" / "vmless_boot"
LIFT_DIR = Path(__file__).resolve().parent / "lifted" / "functions"


def load_manifest(boot_dir: Path | str = BOOT_DIR) -> dict:
    return load_boot_manifest(boot_dir)


def load_vmless_boot(
    boot_dir: Path | str = BOOT_DIR,
    *,
    game_root: Path | str,
    install_graph: bool = True,
    arm_wall: bool = True,
    lift_dir: Path | str = LIFT_DIR,
):
    """Boot the Lemmings strict-VMless runtime from the generated data-only
    image.  Returns ``(runtime, manifest)``.  Refuses to start while the
    recovery-facts keep-interpreted queue is non-empty (the hard wall gate);
    use scripts/play_hybrid.py for transitional sessions."""
    from lemmings.facts import vmless_skip_set

    return boot_vmless_image(
        boot_dir,
        game_root=game_root,
        lift_dir=lift_dir,
        skip=vmless_skip_set(Path(lift_dir)) if install_graph else frozenset(),
        install_graph=install_graph,
        arm_wall=arm_wall,
    )


def load_vmless_snapshot(
    snapshot_dir: Path | str,
    *,
    game_root: Path | str,
    install_graph: bool = True,
    arm_wall: bool = True,
    lift_dir: Path | str = LIFT_DIR,
):
    """Boot the strict-VMless runtime from a NATIVE SNAPSHOT (the ordinary
    ``memory_1mb.bin`` + ``state.json`` a viewer's F12 writes) -- EXE-free,
    the same way :func:`load_vmless_boot` handles the generated boot image,
    but WITHOUT the boot-image manifest/poison: a snapshot carries the real
    code bytes, so nothing is poisoned and the lifted entry guards check the
    live bytes as an integrity check.  Returns the runtime.

    The VMless graph is installed and the interpreter poison armed, so the
    session is strict-VMless from the snapshot's own CS:IP (which must be a
    hook/boundary-resume entry -- viewer snapshots park at the input-wait
    head, so this holds)."""
    from dos_re.snapshot_headless import load_snapshot_headless
    from dos_re.lift.install import install_vmless_graph
    from lemmings.facts import vmless_skip_set

    rt = load_snapshot_headless(snapshot_dir, game_root=str(game_root))
    if install_graph:
        skip = vmless_skip_set(Path(lift_dir))
        if skip:
            raise VMlessViolation(
                "the VMless wall is not satisfied -- "
                f"{len(skip)} routine(s) configured for interpreted execution "
                f"({', '.join(sorted(skip))})")
        install_vmless_graph(rt.cpu, Path(lift_dir))
        rt._vmless_boundary_observers = True
    if arm_wall:
        rt.cpu.interp_forbidden = True
    return rt
