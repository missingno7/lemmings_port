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


def advance_boundary(rt, *, timer_irqs_per_frame: int = 3,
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
