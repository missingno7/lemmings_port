"""play_vmless.py — run Lemmings on the FULL VMLESS LIFTED GRAPH (no
instruction interpretation on the lifted hot path), driven by the shared
tick-v1 clock.  DOS_RE 2.0 stage 1 (dos_re/docs/dos_re_2.0.md): the VM
detachment.  The CPU carrier and the historical DOS memory model are still
present.

SCOPE (precise): the VMless wall holds FROM THE CANONICAL POST-DECOMPRESSION
ENTRY.  The original executable is PKLITE-packed; that self-extractor is the
LOADER that materializes the game image (a native port loads recovered data
through a host loader instead) and is interpreted, not part of the recovered
runtime.  This runner is NOT VMless from process start; it is VMless from the
moment the game code segment is first entered with the game's own stack
(lemmings.runtime.run_to_canonical_entry).

THE RUNNER NAMING CONTRACT (dos_re_2.0.md §1a — hard execution walls):
this runner is named for the wall its artifacts satisfy.  play_cpuless.py
will be the output of the automated CPUless transformation and
play_native.py the output of the automated DOS-layout dissolution — those
files must not exist until their walls are enforced.  The VMless wall
(zero interp_one call sites in the corpus) is checked mechanically by
liftemit --require-vmless-wall.

The whole reachable corpus (``lemmings/lifted/``, structurally linked by
``liftlink``) is installed as replacement hooks via ``install_vmless_graph``;
the game's code then executes as lifted Python and the interpreter remains
only as the fail-loud backstop for what the corpus does not yet cover (INT
dispatch, the text-boot phase, un-censused call targets reached through
``emulate_call``).

Two independent correctness mechanisms (oracle-guided convergence —
dos_re/docs/dos_re_2.0.md §2):

  * FAIL-LOUD (known-unsupported): an unknown opcode or an unresolved link
    raises rather than running silently wrong — the emitter emits no
    ``interp_one`` fallback for this corpus, so any gap is loud.
  * ``--verify`` (unknown silent mistakes): an inline end-to-end oracle boots a
    shadow interpreted-oracle runtime and compares full guest state at every
    tick boundary, halting on the FIRST divergence.  ``tools/hook_bisect.py``
    (driver: ``lemmings.bisect_driver``) then localizes the responsible
    function.  This is the AUTHORITATIVE gate — per-function proof is not a
    precondition for assembly.

Usage:
    python scripts/play_vmless.py                    # live viewer, VMless lifted graph
    python scripts/play_vmless.py --headless --frames 300
    python scripts/play_vmless.py --verify --frames 120   # oracle-checked boot
    python scripts/play_vmless.py --headless --save-snapshot ...
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import os

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dos_re"))
os.environ.setdefault("DOSRE_OPL3_BACKEND", "fast")

from dos_re import player  # noqa: E402

from lemmings.runtime import create_lemmings_runtime, load_lemmings_snapshot  # noqa: E402
from lemmings import render as lemmings_render  # noqa: E402
from lemmings import tick_clock  # noqa: E402

LIFT_DIR = ROOT / "lemmings" / "lifted" / "functions"


def _install_vmless(rt) -> dict:
    from dos_re.lift.install import install_vmless_graph
    from lemmings.facts import vmless_skip_set
    # THE HARD WALL GATE (dos_re_2.0.md §1a): VMless means interpretation is
    # IMPOSSIBLE on the declared corpus, not merely uncommon.  Any declared
    # keep-interpreted exception disqualifies this runner — use
    # play_hybrid.py for transitional/diagnostic runs.
    skip = vmless_skip_set(LIFT_DIR)
    if skip:
        raise SystemExit(
            "play_vmless: the VMless wall is not satisfied — "
            f"{len(skip)} routine(s) are configured for interpreted "
            f"execution ({', '.join(sorted(skip))}).  Dissolve them "
            "(capability or recovery fact) and regenerate, or run "
            "scripts/play_hybrid.py for a transitional session.")
    installed = install_vmless_graph(rt.cpu, LIFT_DIR)
    rt._vmless_skip = set()
    # Boundary observation runs INSIDE lifted bodies (emitted observers +
    # resume entries); the clock must not install interpreter sentinels.
    rt._vmless_boundary_observers = True
    return installed


class VMlessFrontend(player.GameFrontend):
    name = "lemmings-vmless"
    default_exe = str(ROOT / "assets" / "vgalemmi.exe")
    default_game_root = str(ROOT / "assets")
    default_dos_args = ""
    default_steps_per_frame = 50_000
    default_timer_irqs_per_frame = 3
    default_present_hz = 24
    default_scale = 2
    default_audio = "adlib"

    def create_runtime(self, args):
        # The VMless lifted graph is the point of this runner;
        # --no-replacements still gives the interpreted oracle for comparison.
        pure = getattr(args, "no_replacements", False)
        rt = create_lemmings_runtime(args.exe, game_root=args.game_root,
                                     command_tail=args.dos_args,
                                     install_replacements=False,
                                     feed_boot_menu=True)
        if pure:
            print("VMless lifted graph: DISABLED "
                  "(--no-replacements, interpreted oracle)")
        else:
            installed = _install_vmless(rt)
            print(f"Full VMless lifted graph: all {len(installed)} reachable "
                  f"corpus routines execute as host code.")
            print("Interpreted routines: 0.")
            print("Interpreter fallback: forbidden "
                  "(0 interp_one sites — wall-checked at build; boundary "
                  "parks resume in host code via emitted observers).")
        return rt

    def load_snapshot_runtime(self, args, snapshot_dir):
        rt = load_lemmings_snapshot(args.exe, snapshot_dir, game_root=args.game_root)
        if not getattr(args, "no_replacements", False):
            _install_vmless(rt)
        return rt

    # THE ONE CLOCK: exact-park tick-v1 boundary (lemmings/tick_clock.py).
    def advance_frame(self, rt, args, frame):
        tick_clock.advance_boundary(
            rt, timer_irqs_per_frame=args.timer_irqs_per_frame,
            steps_per_frame=args.steps_per_frame)

    def decode_frame(self, rt):
        return lemmings_render.decode_frame(rt)


def _digest(rt):
    h = hashlib.sha1()
    h.update(repr(rt.cpu.s.snapshot()).encode())
    h.update(rt.cpu.mem.data)
    return h.hexdigest()


def _run_verify(argv) -> int:
    """Inline end-to-end oracle: the VMless lifted candidate vs the interpreted
    oracle, per tick boundary, halt on first divergence."""
    import argparse
    ap = argparse.ArgumentParser(description="oracle-checked VMless boot")
    ap.add_argument("--frames", type=int, default=120)
    ap.add_argument("--exe", default=str(ROOT / "assets" / "vgalemmi.exe"))
    ap.add_argument("--game-root", default=str(ROOT / "assets"))
    args = ap.parse_args(argv)

    def boot(vmless):
        rt = create_lemmings_runtime(args.exe, game_root=args.game_root,
                                     install_replacements=False, feed_boot_menu=True)
        if vmless:
            _install_vmless(rt)
        return rt

    ref, cand = boot(False), boot(True)
    print(f"verify: VMless lifted candidate vs interpreted oracle over "
          f"{args.frames} tick boundaries")
    for i in range(args.frames):
        tick_clock.advance_boundary(ref)
        tick_clock.advance_boundary(cand)
        if _digest(ref) != _digest(cand):
            print(f"DIVERGENCE at boundary {i} "
                  f"(mode ref={ref.dos.video_mode & 0x7F:02X} "
                  f"cand={cand.dos.video_mode & 0x7F:02X}, "
                  f"cs:ip ref={ref.cpu.s.cs:04X}:{ref.cpu.s.ip:04X} "
                  f"cand={cand.cpu.s.cs:04X}:{cand.cpu.s.ip:04X}).")
            print("localize with:  python dos_re/tools/hook_bisect.py "
                  "--driver lemmings.bisect_driver:Driver "
                  f"--boundaries {i + 1}")
            return 2
    print(f"FULL VMLESS LIFTED GRAPH ORACLE-CLEAN over {args.frames} "
          f"tick boundaries.")
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--verify" in argv:
        argv.remove("--verify")
        return _run_verify(argv)
    return player.main(VMlessFrontend(ROOT), argv, description=__doc__)


if __name__ == "__main__":
    raise SystemExit(main())
