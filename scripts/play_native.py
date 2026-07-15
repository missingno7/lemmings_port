"""play_native.py — run Lemmings on the NATIVE ASSEMBLY (no interpreter on the
hot path), driven by the shared tick-v1 clock.  The North Star's first landing.

The whole reachable corpus (``lemmings/lifted/``, linked by
``liftlink --structural-edges``) is installed as replacement hooks via
``install_native_set``; the game's code then runs as recovered Python and the
interpreter remains only as the fail-loud backstop for what the corpus does not
yet cover (INT dispatch, the text-boot phase, un-censused call targets reached
through ``emulate_call``).

Two independent correctness mechanisms (oracle-guided convergence —
docs/lemmings/native_pilot.md):

  * FAIL-LOUD (known-unsupported): an unknown opcode or an unresolved link
    raises rather than running silently wrong — the emitter emits no
    ``interp_one`` fallback for this corpus, so any gap is loud.
  * ``--verify`` (unknown silent mistakes): an inline end-to-end oracle boots a
    shadow pure-interpreter runtime and compares full guest state at every tick
    boundary, halting on the FIRST divergence.  ``tools/hook_bisect.py``
    (driver: ``lemmings.bisect_driver``) then localizes the responsible
    function.  This is the AUTHORITATIVE gate — per-function proof is not a
    precondition for assembly.

Usage:
    python scripts/play_native.py                    # live viewer, native assembly
    python scripts/play_native.py --headless --frames 300
    python scripts/play_native.py --verify --frames 120   # oracle-checked boot
    python scripts/play_native.py --headless --save-snapshot ...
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

LIFT_DIR = ROOT / "lemmings" / "lifted"


def _install_native(rt) -> dict:
    from dos_re.lift.install import install_native_set
    # Functions whose body interior contains a tick-boundary address must stay
    # interpreted, or running them natively would skip the boundary (see
    # tick_clock.boundary_shadowed_entries).  This is the ONLY reason a
    # reachable, liftable routine is left out of the native set.
    skip = tick_clock.boundary_shadowed_entries(LIFT_DIR)
    installed = install_native_set(rt.cpu, LIFT_DIR, skip=skip)
    rt._native_skip = skip
    return installed


class NativeFrontend(player.GameFrontend):
    name = "lemmings-native"
    default_exe = str(ROOT / "assets" / "vgalemmi.exe")
    default_game_root = str(ROOT / "assets")
    default_dos_args = ""
    default_steps_per_frame = 50_000
    default_timer_irqs_per_frame = 3
    default_present_hz = 24
    default_scale = 2
    default_audio = "adlib"

    def create_runtime(self, args):
        # The native assembly is the point of this runner; --no-replacements
        # still gives the pure oracle for comparison.
        pure = getattr(args, "no_replacements", False)
        rt = create_lemmings_runtime(args.exe, game_root=args.game_root,
                                     command_tail=args.dos_args,
                                     install_replacements=False,
                                     feed_boot_menu=True)
        if pure:
            print("native assembly: DISABLED (--no-replacements, pure interpreter oracle)")
        else:
            installed = _install_native(rt)
            skip = getattr(rt, "_native_skip", set())
            print(f"native assembly: {len(installed)} recovered routines installed "
                  f"(whole reachable corpus); interpreter is the fail-loud backstop")
            if skip:
                print(f"  ({len(skip)} boundary-shadowing routines kept interpreted: "
                      f"{', '.join(sorted(skip))})")
        return rt

    def load_snapshot_runtime(self, args, snapshot_dir):
        rt = load_lemmings_snapshot(args.exe, snapshot_dir, game_root=args.game_root)
        if not getattr(args, "no_replacements", False):
            _install_native(rt)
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
    """Inline end-to-end oracle: native assembly vs pure interpreter, per tick
    boundary, halt on first divergence."""
    import argparse
    ap = argparse.ArgumentParser(description="oracle-checked native boot")
    ap.add_argument("--frames", type=int, default=120)
    ap.add_argument("--exe", default=str(ROOT / "assets" / "vgalemmi.exe"))
    ap.add_argument("--game-root", default=str(ROOT / "assets"))
    args = ap.parse_args(argv)

    def boot(native):
        rt = create_lemmings_runtime(args.exe, game_root=args.game_root,
                                     install_replacements=False, feed_boot_menu=True)
        if native:
            _install_native(rt)
        return rt

    ref, cand = boot(False), boot(True)
    print(f"verify: native vs pure over {args.frames} tick boundaries")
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
    print(f"NATIVE ASSEMBLY ORACLE-CLEAN over {args.frames} tick boundaries.")
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--verify" in argv:
        argv.remove("--verify")
        return _run_verify(argv)
    return player.main(NativeFrontend(ROOT), argv, description=__doc__)


if __name__ == "__main__":
    raise SystemExit(main())
