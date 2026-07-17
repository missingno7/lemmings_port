"""play_hybrid.py — the TRANSITIONAL runner: lifted graph + declared
interpreted exceptions.

Naming contract (dos_re/docs/dos_re_2.0.md §1a): ``play_vmless.py`` REFUSES to
start while any reachable routine is configured for interpreted execution —
the VMless wall means interpretation is impossible, not merely uncommon.
This runner is the permitted escape hatch for transitional and diagnostic
sessions: it installs the lifted graph MINUS the declared keep-interpreted
set (lemmings/recovery_facts/recovery_facts.json — the automation-gap queue) and observes
boundaries with interpreter sentinels.  Every session it runs is a reminder
that the queue is not empty; the goal state is that this file is never
needed.

Usage mirrors play_vmless.py (viewer / --headless / snapshots / demos).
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
from dos_re.lift.install import install_vmless_graph  # noqa: E402

from lemmings.runtime import create_lemmings_runtime, load_lemmings_snapshot  # noqa: E402
from lemmings.facts import vmless_skip_set  # noqa: E402
from lemmings import render as lemmings_render  # noqa: E402
from lemmings import tick_clock  # noqa: E402

LIFT_DIR = ROOT / "lemmings" / "lifted" / "functions"


def _install_hybrid(rt) -> tuple[dict, set]:
    skip = vmless_skip_set(LIFT_DIR)
    installed = install_vmless_graph(rt.cpu, LIFT_DIR, skip=skip)
    # Interpreter sentinels observe boundaries (tick_clock default path);
    # the observer hook is armed too and coexists.
    return installed, skip


class HybridFrontend(player.GameFrontend):
    name = "lemmings-hybrid"
    default_exe = str(ROOT / "assets" / "vgalemmi.exe")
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
        pure = getattr(args, "no_replacements", False)
        rt = create_lemmings_runtime(args.exe, game_root=args.game_root,
                                     command_tail=args.dos_args,
                                     install_replacements=False,
                                     feed_boot_menu=True)
        if pure:
            print("hybrid graph: DISABLED (--no-replacements, interpreted oracle)")
        else:
            installed, skip = _install_hybrid(rt)
            print(f"TRANSITIONAL HYBRID runtime: {len(installed)} lifted "
                  f"routines + {len(skip)} interpreted exception(s)"
                  f"{': ' + ', '.join(sorted(skip)) if skip else ''}.")
            print("This is NOT a VMless runtime (dos_re_2.0.md section 1a); the "
                  "wall-gated runner is scripts/play_vmless.py.")
        return rt

    def load_snapshot_runtime(self, args, snapshot_dir):
        rt = load_lemmings_snapshot(args.exe, snapshot_dir, game_root=args.game_root)
        if not getattr(args, "no_replacements", False):
            _install_hybrid(rt)
        return rt

    def advance_frame(self, rt, args, frame):
        tick_clock.advance_boundary(
            rt, timer_irqs_per_frame=args.timer_irqs_per_frame,
            steps_per_frame=args.steps_per_frame)

    def decode_frame(self, rt):
        return lemmings_render.decode_frame(rt)


def main(argv: list[str] | None = None) -> int:
    return player.main(HybridFrontend(ROOT), argv, description=__doc__)


if __name__ == "__main__":
    raise SystemExit(main())
