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

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))              # your adapter package (mygame/)
sys.path.insert(0, str(ROOT / "dos_re"))   # the dos_re submodule's repo root

from dos_re import player  # noqa: E402

from lemmings.runtime import create_lemmings_runtime, load_lemmings_snapshot  # noqa: E402
from lemmings import render as lemmings_render  # noqa: E402


class Frontend(player.GameFrontend):
    # GAME-SPECIFIC: identity + asset locations -------------------------------
    name = "lemmings"
    default_exe = str(ROOT / "assets" / "vgalemmi.exe")
    default_game_root = str(ROOT / "assets")
    default_dos_args = ""

    # GAME-SPECIFIC: pacing (the simple deterministic model's knobs) ----------
    # Lemmings idles on its INT 08h timer ISR, so at least one tick per frame is
    # required or the main loop never advances (the title just sits in a wait).
    default_steps_per_frame = 50_000
    default_timer_irqs_per_frame = 2
    default_present_hz = 60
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

    def create_runtime(self, args):
        pure = getattr(args, "no_replacements", False)
        rt = create_lemmings_runtime(args.exe, game_root=args.game_root,
                                     command_tail=args.dos_args,
                                     install_replacements=not pure,
                                     install_lifts=not pure)
        self._report_lifts(getattr(rt, "_lemmings_lifts", {}))
        return rt

    def load_snapshot_runtime(self, args, snapshot_dir):
        rt = load_lemmings_snapshot(args.exe, snapshot_dir,
                                    game_root=args.game_root)
        installed = {}
        if not getattr(args, "no_replacements", False):
            from lemmings.runtime import install_proven_lifts
            try:
                installed = install_proven_lifts(rt)
            except FileNotFoundError:
                pass
        self._report_lifts(installed)
        return rt

    # Record the auto-installed lift set into the demo, and on replay force the
    # SAME set (installing hooks changes work-per-step; a hookless demo replayed
    # under hooks would silently desync — the charter's one-clock rule).
    # THE TICK CLOCK (contract v1, validated 60/60 cross-mode — see
    # docs/lemmings/native_pilot.md): per frame, deliver the tick IRQs, then
    # run to park at a registered boundary (gameplay tick-wait 1010:0171 or
    # the front-end poll head 1010:46D7). Park is a GAME event, so the frame
    # index counts game progress — demos replay identically with lifts
    # on/off and, later, against play_native. Step cap = fallback for the
    # text-mode boot phase only.
    def advance_frame(self, rt, args, frame):
        from dos_re.interrupts import deliver_interrupt
        from lemmings.input_waits import INPUT_WAIT_HEADS
        for _ in range(max(0, args.timer_irqs_per_frame)):
            deliver_interrupt(rt, 0x08)
        cpu = rt.cpu
        budget = args.steps_per_frame   # cap = legacy budget; boundaries exit early
        mode = rt.dos.video_mode & 0x7F
        if mode in (0x03, 0x07):
            # TEXT BOOT: state self-syncs at the mode switch but the step-capped
            # frame COUNT is mode-dependent (hybrid boots 2x faster) — so the
            # whole boot is ONE boundary: run to the video-mode change (hard
            # safety cap only; the switch is the game event both modes share).
            for _ in range(400):                     # <= 20M steps safety
                n = cpu.run(50_000)
                if n == 0 or (rt.dos.video_mode & 0x7F) not in (0x03, 0x07):
                    break
            return
        if mode == 0x10:
            # Front-end: the menu scroller FREE-RUNS (no wait head — proven by
            # IRQ starvation), so its frame is one scroller pass = one crossing
            # of 1010:7CE6 (0.72/driver-frame, lockstep-pinned). The briefing
            # parks at 46D7 instead. Crossings are transient -> per-step watch.
            hit = [False]
            base_step = cpu.step
            mode0 = rt.dos.video_mode
            def watching_step():
                a = cpu.addr()
                if a == (0x1010, 0x7CE6) or a in INPUT_WAIT_HEADS                         or rt.dos.video_mode != mode0:
                    hit[0] = True          # scroller pass, park, OR mode change
                base_step()
            cpu.step = watching_step
            try:
                ran = 0
                # No cap-exit: draw/load stretches run UNTIL their event
                # (mode-dependent step counts must never mint boundaries).
                while ran < budget * 40 and not hit[0]:
                    n = cpu.run(500)
                    if n == 0:
                        break
                    ran += n
            finally:
                cpu.step = base_step
            return
        ran = 0
        mode0 = rt.dos.video_mode
        while ran < budget * 40:      # park is the boundary; cap = safety only
            n = cpu.run(500)
            if n == 0:            # halted/blocked: never spin here
                break
            ran += n
            if cpu.addr() in INPUT_WAIT_HEADS or rt.dos.video_mode != mode0:
                break             # park OR mode change = boundary

    def demo_metadata(self, args):
        from lemmings.runtime import lifts_fingerprint
        meta = super().demo_metadata(args)
        meta["clock"] = "tick-v1"          # mode-invariant boundary clock
        meta["lift_fingerprint"] = "" if getattr(args, "no_replacements", False) \
            else lifts_fingerprint()
        return meta

    def apply_demo_metadata(self, args, meta):
        super().apply_demo_metadata(args, meta)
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
