"""play_vmless.py — run Lemmings on the FULL VMLESS LIFTED GRAPH (no
instruction interpretation on the lifted hot path), driven by the shared
tick-v1 clock.  DOS_RE 2.0 stage 1 (dos_re/docs/dos_re_2.0.md): the VM
detachment.  The CPU carrier and the historical DOS memory model are still
present.

SCOPE (precise): this runner is BOTH strict-VMless AND EXE-independent
(dos_re_2.0.md §1a, §1a′).  It boots from the GENERATED, data-only boot image
(``generated/vmless_boot``) — never ``vgalemmi.exe`` — at the canonical
post-decompression entry.  The PKLITE self-extractor + machine-type menu (the
LOADER) ran at BUILD time inside ``scripts/build_vmless_boot_image.py``; from
the moment this runner starts, the interpreter poison is armed and every recovered
routine executes as lifted host code.

THE RUNNER NAMING CONTRACT (dos_re_2.0.md §1a — hard execution walls):
this runner is named for the wall its artifacts satisfy.  play_cpuless.py
will be the output of the automated CPUless transformation and
play_native.py the output of the automated DOS-layout dissolution — those
files must not exist until their walls are enforced.  The VMless wall
(zero interp_one call sites in the corpus) is checked mechanically by
liftemit --require-vmless-wall.

The whole reachable corpus (``lemmings/lifted/``, structurally linked by
``liftlink``) is installed as replacement hooks via ``install_vmless_graph``;
the game's code then executes as lifted Python.  The interpreter is POISONED
(``cpu.interp_forbidden``): any uncovered address raises rather than falling
back — there is no silent interpretation.

Correctness is gated OUT OF BAND (this runner never touches the EXE, so it
cannot host the interpreted oracle): run ``scripts/acceptance_vmless.py`` for
the masked oracle-vs-image differential over the recorded demo.

Prerequisite: build the boot image once —
    python scripts/build_vmless_boot_image.py

Usage:
    python scripts/play_vmless.py                    # live viewer, EXE-free VMless graph
    python scripts/play_vmless.py --headless --frames 300
    python scripts/play_vmless.py --headless --save-snapshot ...
"""
from __future__ import annotations

import sys
from pathlib import Path

import os

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dos_re"))
os.environ.setdefault("DOSRE_OPL3_BACKEND", "fast")

from dos_re import player  # noqa: E402

from lemmings import render as lemmings_render  # noqa: E402
from lemmings import tick_clock  # noqa: E402
from lemmings.vmless_boot import (  # noqa: E402
    BOOT_DIR, LIFT_DIR, load_vmless_boot, load_vmless_snapshot, load_manifest,
    independence_report)


class VMlessFrontend(player.GameFrontend):
    name = "lemmings-vmless"
    default_exe = None  # THE POINT: this runner never loads the executable
    default_game_root = str(ROOT / "assets")
    default_dos_args = ""
    # pacing: DERIVED from the shared facts (lemmings/tick_clock.py), never a
    # private copy -- every runner must pace the game identically.
    default_steps_per_frame = 50_000
    default_timer_irqs_per_frame = tick_clock.TIMER_IRQS_PER_BOUNDARY
    default_present_hz = tick_clock.PRESENT_HZ
    default_scale = 2
    default_audio = "adlib"

    def create_runtime(self, args):
        if not BOOT_DIR.is_dir():
            raise SystemExit(
                f"no boot image at {BOOT_DIR} -- build it first:\n"
                f"    python scripts/build_vmless_boot_image.py")
        arm = not getattr(args, "no_replacements", False)
        rt, manifest = load_vmless_boot(BOOT_DIR, game_root=args.game_root,
                                        install_graph=arm, arm_wall=arm)
        if not arm:
            print("VMless lifted graph: DISABLED "
                  "(--no-replacements) -- data-only boot image, no interpreter "
                  "poison; use this only to inspect the raw image state.")
        else:
            n = len(getattr(rt.cpu, "replacement_hooks", {}))
            print(f"Full VMless lifted graph installed ({n} replacement hooks); "
                  f"interpreted routines: 0.")
            print(independence_report(manifest, exe_present_at_runtime=False))
        return rt

    def load_snapshot_runtime(self, args, snapshot_dir):
        # A NATIVE snapshot (memory_1mb.bin + state.json from a viewer F12) --
        # loaded EXE-free, then the VMless graph installed + wall armed.  This
        # is NOT a boot image (no manifest/poison): the snapshot carries the
        # real code bytes.
        arm = not getattr(args, "no_replacements", False)
        return load_vmless_snapshot(snapshot_dir, game_root=args.game_root,
                                    install_graph=arm, arm_wall=arm)

    # THE ONE CLOCK: exact-park tick-v1 boundary (lemmings/tick_clock.py).
    def advance_frame(self, rt, args, frame):
        tick_clock.advance_boundary(
            rt, timer_irqs_per_frame=args.timer_irqs_per_frame,
            steps_per_frame=args.steps_per_frame)

    def decode_frame(self, rt):
        return lemmings_render.decode_frame(rt)


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--verify" in argv:
        # The oracle comparison needs the ORIGINAL EXE and so cannot live in the
        # EXE-independent runner: it is the acceptance tool's job.
        raise SystemExit(
            "play_vmless is EXE-independent and cannot run the interpreted "
            "oracle.  For oracle-checked acceptance run:\n"
            "    python scripts/acceptance_vmless.py")
    manifest = load_manifest(BOOT_DIR) if BOOT_DIR.is_dir() else None
    if manifest is None:
        return player.main(VMlessFrontend(ROOT), argv, description=__doc__)
    # THE FILE-ACCESS GUARD: for the whole session, opening the original binary
    # (by name or by content hash) raises VMlessViolation.
    from lemmings.vmless_boot import exe_access_guard_from_manifest
    with exe_access_guard_from_manifest(manifest):
        return player.main(VMlessFrontend(ROOT), argv, description=__doc__)


if __name__ == "__main__":
    raise SystemExit(main())
