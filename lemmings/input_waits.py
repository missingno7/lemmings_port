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
}





def is_input_wait(addr: tuple[int, int]) -> bool:

    return addr in INPUT_WAIT_HEADS

