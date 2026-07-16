"""Lemmings (DOS, VGA) adapter runtime wiring.

Boot a fresh runtime for the original ``vgalemmi.exe`` and load snapshots back.
Everything here is game knowledge: the EXE identity, the boot-time selections
the game reads from its text "Machine Type Selection" menu, and the handful of
game-specific interrupt quirks that must NOT live in the game-agnostic
framework (``dos_re``).

Bring-up findings (docs/lemmings/run_status.md):
  * ``vgalemmi.exe`` is PKLITE-packed; the VM runs the decompressor stub fine.
  * On startup the game shows a text-mode menu and reads the selection through
    INT 21h AH=07h (blocking, no echo).  We pre-load the DOS key queue with the
    VGA-game selection so an unattended boot advances into graphics mode 10h
    (640x350 16-colour EGA planar, double-buffered).
  * Two nonstandard interrupt calls on the boot path — INT 61h AH=01h and
    INT 10h AH=25h — have no installed handler and their results are discarded
    / drive a "no special hardware" branch, so a no-op IRET is faithful.  These
    are game-specific and handled here, not in ``dos_re``.
"""
from __future__ import annotations

from pathlib import Path

from dos_re.runtime import Runtime, create_runtime
from dos_re.snapshot import load_snapshot

EXE_NAME = "vgalemmi.exe"

# The keystrokes the boot menu consumes to launch the VGA game on a PC.  BIOS
# key words: (scancode << 8) | ASCII.  '1' = VGA game, '1' = PC compatible,
# then RETURN to confirm; a few spare RETURNs cover any extra prompt read.
_MENU_KEYS = [
    (0x02 << 8) | ord("1"),   # 1 -> VGA game
    (0x02 << 8) | ord("1"),   # 1 -> PC compatibles
    (0x1C << 8) | 0x0D,       # RETURN -> confirm
    (0x1C << 8) | 0x0D,
    (0x1C << 8) | 0x0D,
    (0x1C << 8) | 0x0D,
]


def _install_boot_menu_input(rt: Runtime) -> None:
    """Queue the machine-type-menu selection and wrap the interrupt handler so
    the game-specific nonstandard INTs return the faithful "nothing installed"
    result instead of failing loud."""
    dos = rt.dos
    dos.key_queue = list(_MENU_KEYS) + list(getattr(dos, "key_queue", []))
    # After the queue drains the menu still issues one more blocking read before
    # switching modes; RETURN keeps it moving rather than the default ESC (exit).
    dos.console_input_fallback = 0x0D

    inner = rt.cpu.interrupt_handler

    def handler(cpu, num):
        ah = (cpu.s.ax >> 8) & 0xFF
        # INT 10h AH=25h: nonstandard BIOS function this game issues; the caller
        # discards the result, so a no-op is faithful.  (INT 60h/61h — the game's
        # own sound driver — are dispatched to the installed IVT handler by the
        # framework, so they are NOT intercepted here.)
        if num == 0x10 and ah == 0x25:
            return
        return inner(cpu, num)

    rt.cpu.interrupt_handler = handler


# Game code segment (deterministic MZ layout: program image at CS 0x1010).
CODE_SEG = 0x1010
# The proof passes whose ORACLE_PASSING routines are auto-installed as hybrid
# replacements (native-recovery pilot — every one verified byte-exact vs the
# oracle).  Emitted modules live in lemmings/lifted/.
_LIFT_DIR = Path(__file__).resolve().parent / "lifted" / "functions"
_LIFT_MANIFESTS = tuple(
    Path(__file__).resolve().parents[1] / "artifacts" / "lift" / m
    for m in ("manifest_fulldrive.json", "manifest_gameplay.json",
              "manifest_briefing.json"))
#: 1010:1BAF is timeout-class in one pass (unproven there) — never install it
#: until it verifies clean; conservative by construction.
_LIFT_SKIP = ("1010:1BAF",)


def install_proven_lifts(rt: Runtime) -> dict:
    """Install every ORACLE_PASSING lifted routine as a live replacement and
    return the installed set (for the demo fingerprint).  Safe by construction:
    only oracle-verified routines, and 1BAF (timeout-class) excluded."""
    from dos_re.lift.install import install_passing_lifts
    return install_passing_lifts(rt.cpu, CODE_SEG, _LIFT_DIR, _LIFT_MANIFESTS,
                                 skip=_LIFT_SKIP)


def lifts_fingerprint() -> str:
    """Fingerprint of the auto-installed lift set (deterministic from the
    on-disk manifests) — recorded into demos and enforced on replay so a demo
    never desyncs against a different hook set."""
    from dos_re.lift.install import planned_lifts, lift_fingerprint
    try:
        return lift_fingerprint(planned_lifts(CODE_SEG, _LIFT_MANIFESTS,
                                              skip=_LIFT_SKIP))
    except FileNotFoundError:
        return ""


def create_lemmings_runtime(
    exe_path: str | Path,
    *,
    game_root: str | Path | None = None,
    command_tail: bytes | str = b"",
    install_replacements: bool = True,
    install_lifts: bool = False,
    feed_boot_menu: bool = True,
) -> Runtime:
    """Boot a fresh runtime.  ``install_replacements=False`` is the pure-ASM
    oracle.  ``install_lifts`` (opt-in) auto-installs the proven ORACLE_PASSING
    lifted routines as replacements.

    NOTE — lifts are OFF by default and are a VERIFICATION tier, not a speed
    tier: literal lifts are ~2-5x SLOWER than interpretation on CPython (the
    lifter's own design goal is recovery throughput, not speed), so installing
    them makes hot loops — e.g. the front-end fade/transition, which hammers a
    couple of leaf routines 100k+ times — many times slower (a multi-second
    stall the player reads as a freeze; measured 3.3s vs 0.2s on the F1->level
    transition).  The interpreter is fast; the FAST hybrid tier arrives only
    once the de-carrier/refactor pass produces efficient native Python.
    ``feed_boot_menu=False`` leaves the text menu interactive."""
    if install_replacements:
        from . import hooks  # noqa: F401  (registers @registry.replace handlers)
    rt = create_runtime(exe_path, game_root=game_root, command_tail=command_tail)
    if feed_boot_menu:
        _install_boot_menu_input(rt)
    rt._lemmings_lifts = {}
    if install_replacements and install_lifts:
        try:
            rt._lemmings_lifts = install_proven_lifts(rt)
        except FileNotFoundError:
            pass  # no lift artifacts yet (fresh checkout) — run pure interpreted
    return rt


def load_lemmings_snapshot(
    exe_path: str | Path,
    snapshot_dir: str | Path,
    *,
    game_root: str | Path | None = None,
) -> Runtime:
    return load_snapshot(exe_path, snapshot_dir, game_root=game_root)


#: PKLITE boot-time stack segment — the loader/self-extraction phase.  The
#: VMless wall holds only FROM the canonical post-decompression entry (the
#: game code segment reached with the game's own stack); the PKLITE
#: self-extractor is the loader that materializes the original game image, not
#: part of the recovered runtime (docs/lemmings/native_pilot.md).
_PKLITE_BOOT_SS = 0x180F


def run_to_canonical_entry(rt: Runtime, *, max_steps: int = 80_000_000) -> int:
    """Advance the interpreter (the loader/oracle) from a PKLITE-stage state to
    the canonical post-decompression entry — the game code segment (CS=0x1010)
    reached with the game's own stack — and return the instruction count spent.

    A no-op when the runtime is already past decompression (e.g. a mid-game
    snapshot).  This is where a strict VMless candidate arms its wall: the
    loader phase interprets the self-extractor; everything after is the
    recovered corpus."""
    cpu = rt.cpu
    start = cpu.instruction_count
    for _ in range(max_steps):
        if (cpu.s.cs & 0xFFFF) == CODE_SEG and (cpu.s.ss & 0xFFFF) != _PKLITE_BOOT_SS:
            return cpu.instruction_count - start
        cpu.step()
    raise RuntimeError("never reached the canonical post-decompression entry")
