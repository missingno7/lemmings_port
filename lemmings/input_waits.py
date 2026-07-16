"""Lemmings input-wait registry — the shared boundary definition (charter §6).



Boundary-less poll loops promoted to demo-clock boundaries at their canonical

head, consumed by EVERY driver (viewer, headless replay, verifiers) so the

clock is one definition, not per-driver copies (docs/demos_and_snapshots.md,

"the boundary-clock invariant").



Evidence (2026-07-15, native-recovery pilot — docs/lemmings/native_pilot.md):

the front-end's static screens (main-menu idle, "press mouse button" briefing)

perform ZERO page flips for 150+ frames while polling input, so the

present-event clock stalls there — the doctrine's boundary-less-wait failure

mode, observed empirically. Address sampling while parked (briefing snapshot,

~1.7k samples per address) pins the spin to one shared delay/poll loop:



    1010:46D7..46E1   VGA status (port 3DAh) scan-line delay loop, spun by

                      the front-end between input polls (the same routine

                      paces in-level delays; census entry 1010:46DA is

                      lifted + oracle-verified).



The canonical head is the loop's first instruction: a driver observing

CS:IP == a registered head while the flip clock is stalled counts a boundary,

so record-time and replay-time agree at the identical instruction.

"""

from __future__ import annotations



INPUT_WAIT_HEADS: dict[tuple[int, int], str] = {

    (0x1010, 0x46D7): "front-end 3DAh delay/poll loop head "

                      "(menu idle + 'press mouse' briefing; evidence-sampled)",

    (0x1010, 0x0171): "GAMEPLAY main-loop tick-wait head (0171..017E): with no "

                      "timer IRQs the game parks here exclusively (1.1k/1.1k "

                      "samples) - the game's own heartbeat gate; THE tick seam",
    (0x1010, 0x04AA): "LEVEL-LOAD calibration tick-wait head (04AA: cmp "
                      "[1FCF],FF / jnz in 1010:03E7): spins for timer-ISR tick "
                      "edges (the ISR stores FF to DS:1FCF); without this head "
                      "the level-load boundary could only end at an inexact "
                      "budget/mode-change break, which is run-speed-dependent "
                      "and parked the oracle and the VMless graph at different "
                      "instructions (b94 divergence, 2026-07-17)",
    (0x1010, 0x04BA): "LEVEL-LOAD calibration SECOND tick-wait head (04BA: cmp "
                      "[1FCF],FF / jnz back to 04B6 dec cx): after the first "
                      "edge exits the 04AA wait, the routine counts CX/DX down "
                      "while spinning here for the NEXT tick edge. All of a "
                      "boundary's IRQs are delivered up front, so the second "
                      "wait can begin with no edges left and only ends at a "
                      "head park; without this head it exhausts the step "
                      "budget whenever level-load phase lands badly (demo "
                      "replay fail-loud at 1010:04B6, 2026-07-17 -- the drive "
                      "run had merely been phase-lucky)",
    (0x1010, 0x47B1): "DEBRIEF/results-screen press-wait cycle head (47B1: mov "
                      "ax,[0014] / test 1 / test 2 / test [1FC7] flags / jz "
                      "back to 47B1): polls the button/key mirrors for the "
                      "click that leaves the post-level screen; demo-replay "
                      "fail-loud parked here (1010:47C4, mode 10, 2026-07-17)",
    (0x1010, 0x47A9): "DEBRIEF release-debounce self-loop (47A9: mov ax,[0014] "
                      "/ test 7 / jnz self): spins while a button is still "
                      "held before the 47B1 press-wait arms; corpus env-wait "
                      "scan block 142 of 1010:4566",
    (0x1010, 0x4453): "front-end press/release wait self-loop (4453: mov "
                      "ax,[0014] / test 7 / jnz self) -- twin of 47A9 on "
                      "another front-end screen; corpus env-wait scan block "
                      "72 of 1010:4566",
    (0x1010, 0x4660): "front-end press/release wait self-loop (4660) -- twin "
                      "of 47A9; corpus env-wait scan block 119 of 1010:4566",
    (0x1010, 0x4CA0): "PASSWORD / level-code entry loop frame head (function "
                      "1010:4C7E): the per-frame body top, reached exactly once "
                      "per iteration via BOTH the no-key back-edge (4CD8 je "
                      "4CA0) and the post-key path (jmp 4C9A -> falls through to "
                      "4CA0).  Each iteration paces itself with call 1550 (a "
                      "port-3DAh vertical-retrace wait = one display frame) and "
                      "reads ONE debounced key via call 4D1A.  4D1A's key-repeat "
                      "counter (0x14 initial-delay / 0x86 repeat, in the ISR key "
                      "table at 19B9:0F78) is measured in CALLS = frames, so it "
                      "presumes one call per frame; without this head the loop "
                      "is an UNREGISTERED wait and free-runs, calling 4D1A "
                      "thousands of times per key-hold -- one keypress auto-"
                      "repeats and fills the whole 10-char buffer at 19B9:4DF2 "
                      "(F2 code screen, reproduced + fixed 2026-07-17)",
}





def is_input_wait(addr: tuple[int, int]) -> bool:

    return addr in INPUT_WAIT_HEADS

#: Head KINDS — how the clock paces each head (owner-reported menu-pacing
#: defect, 2026-07-16: uniform pass costs let the menu loop iterate ~128x per
#: presented frame, so one arrow tap stepped the episode selector dozens of
#: times and menu animation ran fast):
#:   frame_gate   one pass IS one frame/tick (menu scroller pass, gameplay
#:                tick gate): the boundary parks on the FIRST pass.
#:   pacing_spin  a delay/poll iteration; many passes make up one frame: each
#:                pass costs one quota unit (the v1-calibrated 128/boundary).
HEAD_KINDS: dict[tuple[int, int], str] = {
    (0x1010, 0x7CE6): "frame_gate",     # menu scroller pass (one per menu frame)
    (0x1010, 0x0171): "frame_gate",     # gameplay tick gate (one per tick)
    (0x1010, 0x46D7): "pacing_spin",
    (0x1010, 0x04AA): "pacing_spin",
    (0x1010, 0x04BA): "pacing_spin",
    (0x1010, 0x4453): "pacing_spin",
    (0x1010, 0x4660): "pacing_spin",
    (0x1010, 0x47A9): "pacing_spin",
    (0x1010, 0x47B1): "pacing_spin",
    (0x1010, 0x4CA0): "frame_gate",     # password entry loop (one pass per frame)
}
