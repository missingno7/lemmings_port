"""The Lemmings tick-v1 boundary clock — ONE definition, shared by every driver.

The charter's boundary-clock invariant (docs/demos_and_snapshots.md) says the
frame boundary must be defined in exactly one place and consumed by every
driver (viewer, headless replay, verifiers, the bisector, and later
play_native), so record-time and replay-time agree at the identical
instruction.  This module is that one place.

THE CLOCK (contract v1, validated cross-mode — docs/lemmings/native_pilot.md):
per frame, deliver the tick IRQs, then run to park at a registered boundary
(gameplay tick-wait 1010:0171 or the front-end poll head 1010:46D7 / the menu
scroller pass 1010:7CE6).  Park is a GAME event, so the frame index counts game
progress — demos replay identically with lifts on/off and against play_native.

EXACT PARK (why a sentinel raises rather than sets a flag): a replacement-hook
sentinel that only set a flag would not stop ``cpu.run`` immediately — the run
finishes its step budget and overshoots the boundary by an arbitrary,
run-speed-dependent amount, so a faster hybrid and the slower interpreter park
at DIFFERENT instructions and their state digests differ even when the two are
equivalent.  The sentinel instead executes its own instruction and raises
``_BoundaryReached``, which unwinds ``cpu.run`` at exactly one instruction
past the boundary — identical for every run speed.

PASS-COUNTED PARK (why not every head pass, and why not a step threshold):
the 46D7 head is BOTH the idle input-poll AND the pacing loop of every
front-end delay/fade (the registry documents this dual role).  Parking on
EVERY pass makes each fade iteration its own boundary — the briefing fade-in
becomes thousands of boundaries, so interactive play crawls at one
delay-iteration per presented frame and input appears dead (the 2026-07-16
live-session crawl).  And arming the park on an INSTRUCTION-COUNT threshold
is wrong the other way: ``cpu.instruction_count`` is HOST-asymmetric (the
interpreter counts one per instruction, a lifted graph counts one per hook
call), so the two runtimes park at different passes of the loop — a false
divergence at the very first boundary.  The boundary is therefore defined by
a GAME event only: the clock parks exactly at the ``passes_per_boundary``-th
registered-head pass since the boundary's IRQs were delivered (default 128 ≈
the validated v1 chunk pacing: ~2000 steps at ~15 instructions per delay
iteration).  Head passes are identical on every runtime — the sentinel is an
interpreter-dispatched hook on both sides — so the park lands on the same
pass of the same instruction everywhere; one definition, exact park,
original pacing.

TEXT BOOT is one boundary that ends at the first front-end park.  It must not
end on a mode change: the game sets a transient graphics mode (0Dh) mid-boot
before the menu (10h), and a faster hybrid blows through that transient inside
a single run chunk while the slower interpreter stops on it — so "first mode
change" would park the two runs in different places.  Running to the first
sentinel converges both.  In steady state a mode change IS a boundary (menu ->
gameplay), so that is only suppressed during boot.
"""
from __future__ import annotations


class _BoundaryReached(Exception):
    """Raised by a boundary sentinel to unwind ``cpu.run`` at an exact park."""


def _sentinel_keys() -> tuple[tuple[int, int], ...]:
    """The boundary heads: the shared input-wait registry (the ONE definition,
    charter §6) plus the menu-scroller pass head.  Derived, not duplicated —
    a head added to the registry (e.g. the level-load calibration wait 04AA)
    automatically becomes a clock sentinel."""
    from lemmings.input_waits import INPUT_WAIT_HEADS
    return ((0x1010, 0x7CE6),) + tuple(sorted(INPUT_WAIT_HEADS))


SENTINEL_KEYS: tuple[tuple[int, int], ...] = _sentinel_keys()


def _park_costs(quota: int) -> dict[tuple[int, int], int]:
    """Per-head quota cost (input_waits.HEAD_KINDS): a frame_gate head
    consumes the WHOLE quota (the boundary parks on its first pass — one
    menu frame / one game tick per boundary, the original pacing); a
    pacing_spin head costs one unit (128 delay iterations per boundary)."""
    from lemmings.input_waits import HEAD_KINDS
    return {k: (quota if HEAD_KINDS.get(k) == "frame_gate" else 1)
            for k in SENTINEL_KEYS}


def boundary_shadowed_entries(lift_dir):
    """Entries whose lifted body would SHADOW a boundary — must not be installed
    as lifted replacements (any VMless/CPUless candidate).

    A tick boundary is observed by a sentinel replacement hook at a fixed
    address.  If that address is an INTERIOR instruction of some lifted
    function, then running that function as a lifted hook executes straight
    through the boundary in Python without ever re-entering the interpreter's
    per-step hook check — so the boundary is silently skipped, and a lifted-graph run
    parks one whole function-execution away from where the oracle parks
    (an off-by-one-boundary divergence, e.g. boot function 1010:7CBC contains
    the menu-scroller boundary 1010:7CE6).  Excluding such functions keeps the
    boundary interpreter-observed and the clock identical between the
    interpreted oracle and any lifted candidate.

    A sentinel address that is a function's own ENTRY is fine (the sentinel hook
    takes precedence at that address), so only INTERIOR occurrences shadow.
    Returns a set of "CS:IP" strings for install ``skip=``.  Parses the emitted
    ``# CCCC:IIII`` instruction comments (the same address ledger liftlink /
    liftverify rely on)."""
    import re
    from pathlib import Path
    lift_dir = Path(lift_dir)
    sentinels = {(cs, ip) for cs, ip in SENTINEL_KEYS}
    addr_re = re.compile(r"#\s+([0-9A-Fa-f]{4}):([0-9A-Fa-f]{4})\b")
    shadowed: set[str] = set()
    for path in lift_dir.glob("lifted_*.py"):
        _, ecs, eip = path.stem.split("_")
        entry = (int(ecs, 16), int(eip, 16))
        for m in addr_re.finditer(path.read_text(encoding="utf-8")):
            addr = (int(m.group(1), 16), int(m.group(2), 16))
            if addr in sentinels and addr != entry:
                shadowed.add("%04X:%04X" % entry)
                break
    return shadowed


def ensure_boundary_sentinels(rt) -> None:
    """Install the boundary sentinels once (idempotent).

    A sentinel interprets EXACTLY ONE original instruction (never the installed
    lifted hook that may live at the same address) and then raises
    ``_BoundaryReached``.  Interpreting one instruction — rather than
    delegating to a whole lifted routine — is what keeps the park SYMMETRIC
    between the interpreted oracle (no hook at the address) and the VMless graph (a
    hook there): both advance by the same single instruction and park at the
    same cs:ip, so a state digest compares like-for-like.  The one bypassed
    instruction is identical on both sides, so it costs no correctness — only
    that the sentinel address itself is never the lifted hook's entry moment
    (immaterial: these are boundary markers, not game logic)."""
    if getattr(rt, "_lem_sentinels_installed", False):
        return
    from dos_re.hooks import interpret_current_instruction_without_hook
    rt._lem_sentinels_installed = True
    # [passes_remaining]: decremented on every registered-head pass; the pass
    # that takes it to zero parks exactly there.  Reset by advance_boundary.
    rt._lem_passes_left = [1]
    passes_left = rt._lem_passes_left
    costs = _park_costs(PASSES_PER_BOUNDARY)
    for key in SENTINEL_KEYS:
        def sentinel(cpu, _cost=costs[key]):
            interpret_current_instruction_without_hook(cpu)
            passes_left[0] -= _cost
            if passes_left[0] <= 0:
                raise _BoundaryReached

        # owns_time: the inner step() already counted the head instruction;
        # step()'s dispatch +1 would make an oracle pass cost 2 while a
        # VMless emitted-observer pass costs 1 — a virtual-time asymmetry.
        sentinel.owns_time = True
        rt.cpu.replacement_hooks[key] = sentinel
        rt.cpu.hook_names.setdefault(key, "boundary_sentinel_%04X" % key[1])


#: head passes per boundary: the pacing knob of the clock (a GAME event count,
#: identical on every runtime).  128 ≈ the validated v1 chunk pacing.
PASSES_PER_BOUNDARY = 128


def ensure_boundary_observer_hook(rt) -> None:
    """Arm the VMless boundary observer (idempotent).

    Lifted functions emitted with ``boundary_heads`` call
    ``cpu.boundary_hook(cpu, cs, next_ip)`` after each observed head
    instruction (dos_re.lift.emit).  This hook shares the SAME pass counter
    as the interpreter sentinels — one clock definition — and parks exactly:
    on quota it re-points CS:IP at the RESUME entry (the address after the
    head, where the installer registered a lifted re-entry hook) and raises,
    so the park AND the resume both execute as host code.  On the oracle
    runtime no lifted code runs, so the hook is inert there."""
    if getattr(rt, "_lem_observer_armed", False):
        return
    rt._lem_observer_armed = True
    if not hasattr(rt, "_lem_passes_left"):
        rt._lem_passes_left = [1]
    passes_left = rt._lem_passes_left

    costs = _park_costs(PASSES_PER_BOUNDARY)

    def boundary_hook(cpu, head_cs, head_ip, resume_ip):
        passes_left[0] -= costs.get((head_cs, head_ip), 1)
        if passes_left[0] <= 0:
            cpu.s.cs = head_cs & 0xFFFF
            cpu.s.ip = resume_ip & 0xFFFF
            raise _BoundaryReached

    rt.cpu.boundary_hook = boundary_hook


def advance_boundary(rt, *, timer_irqs_per_frame: int = 3,
                     steps_per_frame: int = 50_000,
                     passes_per_boundary: int = PASSES_PER_BOUNDARY) -> None:
    """Advance the runtime by exactly one tick-v1 boundary.

    Delivers the frame's timer IRQs, then runs until the
    ``passes_per_boundary``-th registered-head pass and parks exactly there
    (or, in steady state, stops on a video-mode change).  ``steps_per_frame``
    is only the safety budget; a real boundary exits earlier.
    """
    cpu = rt.cpu
    # A runtime carrying the VMless graph observes boundaries through the
    # EMITTED observers (host code); interpreter sentinels would require the
    # head-owning routines to stay interpreted — the exact wall violation.
    # The oracle (no lifted graph) keeps the interpreter sentinels.
    if getattr(rt, "_vmless_boundary_observers", False):
        ensure_boundary_observer_hook(rt)
        if not hasattr(rt, "_lem_passes_left"):
            rt._lem_passes_left = [1]
    else:
        ensure_boundary_sentinels(rt)
        ensure_boundary_observer_hook(rt)
    # Reset the pass quota BEFORE delivering IRQs: the counter still holds
    # the previous boundary's exhausted value, and an ISR that passed a head
    # would otherwise park during delivery — outside the park handler.
    rt._lem_passes_left[0] = max(1, passes_per_boundary)
    from dos_re.interrupts import deliver_interrupt
    for _ in range(max(0, timer_irqs_per_frame)):
        deliver_interrupt(rt, 0x08)
    # EVERY boundary ends at an exact pass-counted park — there is no
    # mode-change break: a break at a run-chunk edge is step-count-based and
    # step counts are HOST-ASYMMETRIC (a lifted call is one step), so it
    # parked the oracle and the VMless graph at different instructions (the
    # b94 level-load divergence).  Mode transitions simply run through to the
    # next head park (the level-load calibration head 04AA / the gameplay
    # tick head 0171).  The budget is a last-resort safety net only.
    ran = 0
    budget = steps_per_frame * 400
    try:
        while ran < budget:
            n = cpu.run(2000)
            if n == 0:
                break
            ran += n
        else:
            # BUDGET EXHAUSTED without a head park: the game is spinning in a
            # wait loop that is NOT in the input-wait registry — a missing
            # boundary head (coverage gap), not a normal frame.  Fail loud
            # with the evidence needed to register the head as a recovery
            # fact.  (Every legitimate long stretch — loads, decompression —
            # finishes well inside the budget; only unregistered idle/pacing
            # waits can exhaust it.)
            raise RuntimeError(
                f"tick_clock: boundary exhausted its {budget:,}-step budget "
                f"without reaching a registered head; the game is parked in "
                f"an UNREGISTERED wait loop near "
                f"{cpu.s.cs & 0xFFFF:04X}:{cpu.s.ip & 0xFFFF:04X} "
                f"(mode {rt.dos.video_mode & 0x7F:02X}).  Sample the spin, "
                f"add the head to lemmings/input_waits.py with evidence, and "
                f"regenerate -- do not raise the budget.")
    except _BoundaryReached:
        pass
