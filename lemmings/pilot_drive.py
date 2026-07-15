"""Per-frame drive callback for liftverify --drive (native-recovery pilot).

Drives the game menu -> briefing -> gameplay -> ESC along a verification run,
so batch in-situ verification exercises the whole session instead of idling
at one snapshot.  State-aware (keyed on the video mode), not fixed-frame, so
it tolerates pacing differences between runs/snapshots.

Usage (from the repo root, starting at a menu snapshot):
    python dos_re/tools/liftverify.py --exe assets/vgalemmi.exe \
        --game-root assets --snapshot artifacts/snapshots/cap_1 \
        --entries-file <entries> --steps 40000000 --samples 8 \
        --timer-irqs 2 --frame-steps 50000 \
        --drive lemmings.pilot_drive:drive ...
"""
from __future__ import annotations

from dos_re.interrupts import deliver_scancode

_state: dict[int, dict] = {}


def drive(rt, frame: int) -> None:
    st = _state.setdefault(id(rt), {
        "f1_sent": False, "clicks": 0, "gameplay_at": None, "esc_sent": False,
    })
    dos = rt.dos
    mode = dos.video_mode & 0x7F

    if mode == 0x10 and st["gameplay_at"] is None:
        # Front-end (menu or briefing — same mode).  F1 once to start the
        # game; then periodic SPACE + click cycles push through the briefing.
        if not st["f1_sent"] and frame >= 20:
            deliver_scancode(rt, 0x3B)              # F1 make
            st["f1_sent"] = True
        elif st["f1_sent"] and frame == 24:
            deliver_scancode(rt, 0x3B | 0x80)       # F1 break
        elif st["f1_sent"] and frame >= 80 and frame % 40 == 0:
            deliver_scancode(rt, 0x39)              # SPACE make
            dos.set_mouse_norm(0.5, 0.5, 0x01)      # hold left button
            st["clicks"] += 1
        elif st["f1_sent"] and frame % 40 == 20:
            deliver_scancode(rt, 0x39 | 0x80)       # SPACE break
            dos.set_mouse_norm(0.5, 0.5, 0x00)      # release
    elif mode == 0x0D:
        # Gameplay: note when we arrived; wiggle the cursor; ESC after ~400
        # frames to exercise the level-exit path.
        if st["gameplay_at"] is None:
            st["gameplay_at"] = frame
            dos.set_mouse_norm(0.5, 0.5, 0x00)
        dwell = frame - st["gameplay_at"]
        if dwell % 100 == 0:
            dos.set_mouse_norm(0.2 + 0.6 * ((dwell // 100) % 5) / 4.0, 0.4, 0x00)
        if dwell == 400 and not st["esc_sent"]:
            deliver_scancode(rt, 0x01)              # ESC make
            st["esc_sent"] = True
        elif dwell == 403 and st["esc_sent"]:
            deliver_scancode(rt, 0x01 | 0x80)       # ESC break
