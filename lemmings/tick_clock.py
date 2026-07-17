"""The Lemmings tick-v1 boundary clock -- port configuration over the generic
exact-park clock (``dos_re.boundary_clock``; mechanism extracted there at the
start of M3, behavior-identical and demo-gated).

Everything Lemmings-specific here is a FACT, not machinery:

  * the boundary heads and their kinds -- the shared input-wait registry
    (``lemmings.input_waits``, the ONE definition) plus the menu-scroller
    pass head 1010:7CE6;
  * the validated pacing knob (128 passes per boundary = the v1 chunk
    pacing);
  * the fail-loud hint pointing a coverage gap at the Lemmings head registry.

The clock semantics -- exact raise-unwound parks, pass-counted quotas with
frame_gate/pacing_spin costs, the sentinel/observer symmetry, IRQ delivery,
the budget backstop -- live in the framework and are shared by every port.
"""
from __future__ import annotations

from dos_re.boundary_clock import (  # noqa: F401  (re-exported: drivers catch it)
    BoundaryClock, BoundaryReached as _BoundaryReached,
    boundary_shadowed_entries as _generic_shadowed)


def _sentinel_keys() -> tuple[tuple[int, int], ...]:
    """The boundary heads: the shared input-wait registry (the ONE definition,
    charter section 6) plus the menu-scroller pass head.  Derived, not
    duplicated -- a head added to the registry (e.g. the level-load
    calibration wait 04AA) automatically becomes a clock sentinel."""
    from lemmings.input_waits import INPUT_WAIT_HEADS
    return ((0x1010, 0x7CE6),) + tuple(sorted(INPUT_WAIT_HEADS))


SENTINEL_KEYS: tuple[tuple[int, int], ...] = _sentinel_keys()

#: head passes per boundary: the pacing knob of the clock (a GAME event count,
#: identical on every runtime).  128 = the validated v1 chunk pacing.
PASSES_PER_BOUNDARY = 128

# ---------------------------------------------------------------------------
# THE PACING FACTS -- measured from the game, not chosen.  One definition, like
# the heads: every runner derives from these instead of keeping its own copy
# (play.py, play_hybrid.py, play_vmless.py and play_cpuless.py each carried a
# private `default_timer_irqs_per_frame = 3 / default_present_hz = 24`, and
# they drifted from the game's actual design -- see TICKS_PER_SIM_FRAME).

#: IRQ0 rate the game PROGRAMS: PIT channel 0 reload = 16384 (read straight out
#: of a gameplay snapshot's pit_channel0_reload).  Corroborated by the game's
#: own timer ISR, which keeps a mod-4 counter and chains every 4th tick to the
#: original BIOS handler (1010:1882..1899) -- i.e. it is deliberately running
#: the PIT at 4x the 18.2 Hz DOS tick.
TIMER_HZ = 1193182.0 / 16384.0          # = 72.8

#: Ticks the gameplay loop accumulates before it runs ONE simulation frame:
#: 1010:0186 `mov al,[1fcd] / mov cl,4 / cmp al,cl / jle 0164` -- the sim body
#: at 018F runs only when the tick counter EXCEEDS 4, i.e. on the 5th tick.
#: So Lemmings is deliberately TWO-RATE: simulation 14.6 Hz, main loop 72.8 Hz.
#: The ~15 fps lemming animation is the game's design, not a defect.
TICKS_PER_SIM_FRAME = 5
SIM_HZ = TIMER_HZ / TICKS_PER_SIM_FRAME  # = 14.56

#: ONE tick per boundary.  This is a CORRECTNESS constraint, not a preference:
#: the loop's threshold is "counter > 4", so ticks must arrive singly for it to
#: fire on the 5th.  Delivering them in lumps of 3 made the counter step
#: 3 -> 6 and fire on the SIXTH, running the simulation at 72.8/6 = 12.1 Hz --
#: 18% slow, and unfixable at 3/boundary because 5 is not a multiple of 3
#: (measured: 6.00 ticks/sim-frame at 3, exactly 5.00 at 1).
#: It also pinned presentation to 24 Hz, so the mouse was sampled once per 3
#: ticks; the game's own loop (and DOSBox) runs it at 72.8.
TIMER_IRQS_PER_BOUNDARY = 1

#: One boundary IS one timer tick, so the present rate is the tick rate:
#: TIMER_IRQS_PER_BOUNDARY * PRESENT_HZ must equal TIMER_HZ.
PRESENT_HZ = 73                          # 1 * 73 ~= 72.8


def _heads() -> dict[tuple[int, int], str]:
    from lemmings.input_waits import HEAD_KINDS
    return {k: HEAD_KINDS.get(k, "pacing_spin") for k in SENTINEL_KEYS}


_CLOCK = BoundaryClock(
    _heads(), passes_per_boundary=PASSES_PER_BOUNDARY,
    missing_head_hint="add the head to lemmings/input_waits.py with evidence, "
                      "and regenerate -- do not raise the budget.")


def ensure_boundary_sentinels(rt) -> None:
    _CLOCK.ensure_sentinels(rt)


def ensure_boundary_observer_hook(rt) -> None:
    _CLOCK.ensure_observer_hook(rt)


def advance_boundary(rt, *, timer_irqs_per_frame: int = TIMER_IRQS_PER_BOUNDARY,
                     steps_per_frame: int = 50_000,
                     passes_per_boundary: int = PASSES_PER_BOUNDARY) -> None:
    """Advance the runtime by exactly one tick-v1 boundary (the one clock)."""
    _CLOCK.advance_boundary(rt, timer_irqs_per_frame=timer_irqs_per_frame,
                            steps_per_frame=steps_per_frame,
                            passes_per_boundary=passes_per_boundary)


def boundary_shadowed_entries(lift_dir):
    """Entries whose lifted body would shadow a boundary head (hybrid-tier
    install exclusion; dissolved on the strict-VMless path by the emitted
    observers)."""
    return _generic_shadowed(lift_dir, SENTINEL_KEYS)
