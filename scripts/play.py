"""play.py — the human entry point of this game port.  ADAPT ME.

This is the standard play runner every port ships: run the (hybrid) game in a
live viewer, resume/save snapshots, record/replay input demos, take
screenshots — the artifacts the human owner hands to the AI during reverse
engineering.  The game-agnostic 90% lives in ``dos_re.player`` (the unified
CLI, the viewer loop + hotkeys, headless replay, crash snapshots); this file
holds ONLY the game-specific frontend.  Read ``dos_re/dos_re/player.py``'s
docstring for the full CLI contract before changing anything here.

Usage (the standard surface — identical across every port):
    python scripts/play.py                                # live viewer (hybrid runtime)
    python scripts/play.py --headless --steps 1000000 --save-snapshot   # snapshot for study
    python scripts/play.py --snapshot artifacts/snap_x    # resume a snapshot
    python scripts/play.py --record-demo NAME             # record from launch (F11 toggles)
    python scripts/play.py --play-demo artifacts/demos/demo_x            # watch a replay
    python scripts/play.py --play-demo artifacts/demos/demo_x --headless # fast deterministic replay
    python scripts/play.py --play-demo artifacts/demos/demo_x --demo-continue  # play on after it ends
    python scripts/play.py --no-replacements              # ORACLE mode: pure original ASM

Viewer hotkeys: F10 screenshot, F11 demo-record toggle, F12 snapshot.

DOS/4GW (MZ+LE, 32-bit) titles: do NOT adapt this file — wrap
``dos_re.pm_player.main`` instead (the PM runner; kegg_port/scripts/play.py
is the worked example) and keep the same flag surface.

Adapting to your game (every GAME-SPECIFIC block below):
 1. Point ``default_exe``/``default_game_root`` at your assets and set ``name``.
 2. Wire ``create_runtime``/``load_snapshot_runtime`` to YOUR adapter package's
    ``create_<game>_runtime``/``load_<game>_snapshot`` once it exists (that is
    what installs your hooks); until then the generic runtime is fine.
 3. Tune the pacing defaults.  Start with the simple deterministic model
    (fixed --steps-per-frame + --timer-irqs-per-frame; the frame index IS the
    demo clock).  Only replace ``advance_frame`` when your game's timing
    demands it — and then extend ``demo_metadata``/``apply_demo_metadata`` so
    replays restore your knobs (see the cookbook's play-runner entry).
 4. Override ``decode_frame`` only if your game uses video modes the default
    decoder lacks (CGA / Tandy / text — overkill_port is the worked example).
 5. As hook tiers appear, override ``apply_hook_mode`` to honour
    --safe-hooks / --verify-hooks / --trace-hooks instead of failing loud.
"""
from __future__ import annotations

import sys
from pathlib import Path

import os

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))              # your adapter package (mygame/)
sys.path.insert(0, str(ROOT / "dos_re"))   # the dos_re submodule's repo root

# Interactive play + demo recording: prefer the build-free, ~50x-real-time
# opl3_fast synth (bit-exactness only matters for golden verification, not
# play).  Respect an explicit override if the user set one.
os.environ.setdefault("DOSRE_OPL3_BACKEND", "fast")

from dos_re import player  # noqa: E402

from lemmings.runtime import create_lemmings_runtime, load_lemmings_snapshot  # noqa: E402
from lemmings import render as lemmings_render  # noqa: E402
from lemmings import tick_clock  # noqa: E402


class Frontend(player.GameFrontend):
    # GAME-SPECIFIC: identity + asset locations -------------------------------
    name = "lemmings"
    default_exe = str(ROOT / "assets" / "vgalemmi.exe")
    default_game_root = str(ROOT / "assets")
    default_dos_args = ""

    # GAME-SPECIFIC: pacing -- DERIVED from the shared facts, not copied.  The
    # invariant is IRQ0 Hz = timer_irqs_per_frame * present_hz = TIMER_HZ.
    #
    # This used to read `3 * 24 = 72 Hz`, on the stated fact that "the main loop
    # consumes ~3 timer ticks per frame (measured)".  The IRQ0 RATE was right,
    # but that tick count was wrong: the loop consumes FIVE (1010:0186 runs the
    # sim only when the tick counter exceeds 4).  Delivering 3 at a time made it
    # fire on the 6th, so the simulation ran at 72.8/6 = 12.1 Hz instead of
    # 14.56 -- 18% slow -- and no amount of tuning fixes that at 3/boundary,
    # because 5 is not a multiple of 3.  It also pinned presentation to 24 Hz,
    # which is why the cursor updated ~3x slower here than under DOSBox.
    # One tick per boundary restores the exact 5-tick cadence (measured 5.00)
    # and presents at the game's own 72.8 Hz.  See lemmings/tick_clock.py.
    default_steps_per_frame = 50_000
    default_timer_irqs_per_frame = tick_clock.TIMER_IRQS_PER_BOUNDARY
    default_present_hz = tick_clock.PRESENT_HZ
    # 640x350 is a tall pixel aspect on a 4:3 CRT; keep the window modest.
    default_scale = 2
    # The game detects Adlib and plays OPL sound in gameplay; the observer-only
    # OPL3 sink renders it (pure-Python dos_re.opl3, no C build needed).
    # Override with --audio off for silent runs.
    default_audio = "adlib"

    # GAME-SPECIFIC: boot through the adapter so the boot-menu selection is fed
    # and the proven lifted routines auto-install as hybrid replacements
    # (--no-replacements gives the pure interpreter path).
    @staticmethod
    def _report_lifts(installed) -> None:
        from lemmings.runtime import lifts_fingerprint
        if installed:
            print(f"lifted replacements: {len(installed)} oracle-proven hooks "
                  f"installed (fingerprint {lifts_fingerprint()}); "
                  f"--no-replacements for the pure interpreter")
        else:
            print("lifted replacements: none installed (pure interpreter)")

    def add_arguments(self, parser):
        from lemmings.runtime import MACHINE_TYPE
        super().add_arguments(parser)
        parser.add_argument(
            "--machine-type", type=int, default=MACHINE_TYPE, choices=(1, 2, 3, 4),
            help="the boot menu's machine type, which SELECTS THE GAME'S "
                 "RENDERING STRATEGY: 1=PC compatibles (main-loop page flip, "
                 "15 Hz display), 2=High Performance PC (ISR page flip, ~49 Hz "
                 f"-- what DOSBox/real players run; default {MACHINE_TYPE}). "
                 "Recorded into demos and restored on replay.")

    def create_runtime(self, args):
        # Default play = pure interpreter (FAST).  --safe-hooks opts into the
        # proven lifted routines (the VERIFICATION tier — slower, literal lifts;
        # see lemmings.runtime).  --no-replacements is the pure-ASM oracle too.
        pure = getattr(args, "no_replacements", False)
        want_lifts = getattr(args, "safe_hooks", False) and not pure
        from lemmings.runtime import MACHINE_TYPE
        rt = create_lemmings_runtime(args.exe, game_root=args.game_root,
                                     command_tail=args.dos_args,
                                     install_replacements=not pure,
                                     install_lifts=want_lifts,
                                     machine_type=getattr(args, "machine_type",
                                                          MACHINE_TYPE))
        self._report_lifts(getattr(rt, "_lemmings_lifts", {}))
        return rt

    def load_snapshot_runtime(self, args, snapshot_dir):
        rt = load_lemmings_snapshot(args.exe, snapshot_dir,
                                    game_root=args.game_root)
        installed = {}
        if getattr(args, "safe_hooks", False) and not getattr(args, "no_replacements", False):
            from lemmings.runtime import install_proven_lifts
            try:
                installed = install_proven_lifts(rt)
            except FileNotFoundError:
                pass
        self._report_lifts(installed)
        return rt

    def apply_hook_mode(self, rt, args):
        # --safe-hooks = "run the proven lifted routines" (handled in
        # create_runtime); it is a valid, supported mode here, so don't fail loud.
        if getattr(args, "safe_hooks", False):
            args.safe_hooks = True   # consumed above; mark handled
            return
        super().apply_hook_mode(rt, args)

    # THE ONE CLOCK: exact-park tick-v1 boundary (lemmings/tick_clock.py) --
    # the SAME call every other driver makes (play_vmless, play_cpuless, both
    # acceptance gates, the demo replayers).  Recording and replay must share
    # one clock definition or a demo's boundary indices mean different things
    # on each runtime (lemmings/input_waits.py, charter section 6: "one
    # definition, not per-driver copies").
    #
    # This runner USED to keep a private clock: a 4-head copy of the registry
    # polled with a flag every 2000 CPU steps, plus a video-mode-change break.
    # Both are exactly what dos_re/boundary_clock.py documents as wrong -- a
    # break at a run-chunk edge is step-count-based, and step counts are
    # HOST-ASYMMETRIC (one lifted call is one step), so it parked the oracle
    # and a lifted graph at different instructions and OVERSHOT the head by up
    # to 2000 steps.  Demos recorded here therefore snapshotted an arbitrary
    # mid-function address (e.g. 1010:988B on the F2 code screen), which
    # strict VMless cannot resume -- no lifted hook covers a mid-body address,
    # so --play-demo tripped the wall on frame 0 (reproduced + fixed
    # 2026-07-17).  The shared clock parks EXACTLY on the head and fails loud
    # on an unregistered wait instead of drifting.
    def advance_frame(self, rt, args, frame):
        tick_clock.advance_boundary(
            rt, timer_irqs_per_frame=args.timer_irqs_per_frame,
            steps_per_frame=args.steps_per_frame)

    def demo_metadata(self, args):
        from lemmings.runtime import lifts_fingerprint, MACHINE_TYPE
        meta = super().demo_metadata(args)
        meta["clock"] = "tick-v1"          # mode-invariant boundary clock
        # THE MACHINE TYPE is part of the clock: it selects the game's whole
        # rendering strategy (main-loop flip at 15 Hz vs ISR flip at ~49 Hz --
        # see lemmings.runtime.MACHINE_TYPE), so a demo only means what it meant
        # at record time.  Pinned like timer_irqs_per_frame and mouse_present.
        meta["machine_type"] = int(getattr(args, "machine_type", MACHINE_TYPE))
        meta["lift_fingerprint"] = "" if getattr(args, "no_replacements", False) \
            else lifts_fingerprint()
        return meta

    def apply_demo_metadata(self, args, meta):
        super().apply_demo_metadata(args, meta)
        # Demos predating the field were all recorded on machine type 1 (the
        # hardcoded "PC compatibles" this port shipped with), so that is the
        # honest fallback -- NOT today's default.
        args.machine_type = int(meta.get("machine_type", 1))
        if meta.get("clock") == "tick-v1":
            return          # mode-invariant clock: any hook set replays it
        # Legacy step-clock demos: mode-locked, fingerprint-guarded.
        from lemmings.runtime import lifts_fingerprint
        recorded = meta.get("lift_fingerprint", "")
        if not recorded:
            args.no_replacements = True          # demo recorded hook-free
        else:
            current = "" if getattr(args, "no_replacements", False) else lifts_fingerprint()
            if recorded != current:
                raise SystemExit(
                    f"lift-set mismatch: demo recorded under fingerprint "
                    f"{recorded!r} but this checkout would install {current!r}. "
                    f"Re-record the demo, or restore the matching lifted/ + "
                    f"manifests (installing a different proven set changes "
                    f"work-per-step and desyncs the demo).")

    # GAME-SPECIFIC: front-end (mode 10h, 640x350) + gameplay (mode 0Dh, 320x200
    # with a 44-byte logical line) rasterizers; falls back to the framework
    # default for any other mode.
    def decode_frame(self, rt):
        return lemmings_render.decode_frame(rt)


def main(argv: list[str] | None = None) -> int:
    return player.main(Frontend(ROOT), argv, description=__doc__)


if __name__ == "__main__":
    raise SystemExit(main())
