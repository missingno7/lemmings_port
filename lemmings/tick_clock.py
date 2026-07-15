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
equivalent.  The sentinel instead executes its own instruction (delegating to
an installed lifted hook if one lives at that address, else interpreting the
original) and then raises ``_BoundaryReached``, which unwinds ``cpu.run`` at
exactly one instruction past the boundary — identical for every run speed.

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


#: boundary addresses: menu scroller pass + front-end park + gameplay park.
SENTINEL_KEYS: tuple[tuple[int, int], ...] = (
    (0x1010, 0x7CE6), (0x1010, 0x46D7), (0x1010, 0x0171))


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
    for key in SENTINEL_KEYS:
        def sentinel(cpu):
            interpret_current_instruction_without_hook(cpu)
            raise _BoundaryReached

        rt.cpu.replacement_hooks[key] = sentinel
        rt.cpu.hook_names.setdefault(key, "boundary_sentinel_%04X" % key[1])


def advance_boundary(rt, *, timer_irqs_per_frame: int = 3,
                     steps_per_frame: int = 50_000) -> None:
    """Advance the runtime by exactly one tick-v1 boundary.

    Delivers the frame's timer IRQs, then runs to the next registered boundary
    (parking exactly on it) or, in steady state, to a video-mode change.
    ``steps_per_frame`` is only the safety budget; a real boundary exits
    earlier.
    """
    from dos_re.interrupts import deliver_interrupt
    for _ in range(max(0, timer_irqs_per_frame)):
        deliver_interrupt(rt, 0x08)
    cpu = rt.cpu
    ensure_boundary_sentinels(rt)
    mode0 = rt.dos.video_mode
    booting = (mode0 & 0x7F) in (0x03, 0x07)
    ran = 0
    budget = steps_per_frame * 400
    try:
        while ran < budget:
            n = cpu.run(2000)
            if n == 0:
                break
            if not booting and rt.dos.video_mode != mode0:
                break
            ran += n
    except _BoundaryReached:
        pass
