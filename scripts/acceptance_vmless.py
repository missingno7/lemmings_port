"""acceptance_vmless.py — M2 strict acceptance (dos_re_2.0.md §1a).

Replay the recorded cold-start demo through the interpreted oracle and the
STRICT VMless candidate, comparing full guest state at every tick boundary.
The wall holds FROM THE CANONICAL POST-DECOMPRESSION ENTRY: the PKLITE
self-extractor is the loader that materializes the game image (interpreted on
both sides, boundary 0); from boundary 1 the candidate's interpreter is
POISONED — any attempt to fetch/decode an original instruction raises with the
address.

Pass criteria (all must hold): the demo reaches gameplay; state is byte-exact
oracle-vs-candidate at every boundary; the poison never trips (interpreted
instructions = 0 from the post-decompression entry).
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

from dos_re.input_demo import InputDemoPlayback  # noqa: E402
from dos_re.lift.install import install_vmless_graph  # noqa: E402

from lemmings.runtime import create_lemmings_runtime, load_lemmings_snapshot  # noqa: E402
from lemmings.facts import vmless_skip_set  # noqa: E402
from lemmings import tick_clock  # noqa: E402

LIFT_DIR = ROOT / "lemmings" / "lifted" / "functions"
DEMO = ROOT / "artifacts" / "demos" / "demo_l1_dig_nuke_cold2_20260715_181148"


def _digest(rt) -> str:
    h = hashlib.sha1()
    h.update(repr(rt.cpu.s.snapshot()).encode())
    h.update(rt.cpu.mem.data)
    return h.hexdigest()


def _boot(pb, vmless):
    if pb.is_cold_start:
        rt = create_lemmings_runtime(str(ROOT / "assets" / "vgalemmi.exe"),
                                     game_root=str(ROOT / "assets"),
                                     install_replacements=False, feed_boot_menu=True)
    else:
        rt = load_lemmings_snapshot(str(ROOT / "assets" / "vgalemmi.exe"),
                                    pb.snapshot_path(), game_root=str(ROOT / "assets"))
    if vmless:
        skip = vmless_skip_set(LIFT_DIR)
        if skip:
            raise SystemExit(f"keep-interpreted queue not empty: {sorted(skip)}")
        install_vmless_graph(rt.cpu, LIFT_DIR)
        rt._vmless_boundary_observers = True
    return rt


def main() -> int:
    ref = _boot(InputDemoPlayback.load(DEMO), vmless=False)
    pb = InputDemoPlayback.load(DEMO)
    cand = _boot(pb, vmless=True)

    end = int(pb.manifest.get("end_boundary") or 0) + 64
    modes = set()
    armed = False
    print(f"acceptance: cold2 demo, {end} boundaries, strict poison from the "
          f"post-decompression entry")
    for b in range(end):
        pb.apply_to_runtimes(b, (ref, cand))
        tick_clock.advance_boundary(ref)
        tick_clock.advance_boundary(cand)
        if not armed and (cand.cpu.s.cs & 0xFFFF) == 0x1010 \
                and (cand.cpu.s.ss & 0xFFFF) != 0x180F:
            # Canonical post-decompression entry reached: arm the wall.
            cand.cpu.interp_forbidden = True
            armed = True
            print(f"  b{b}: post-decompression entry — WALL POISON ARMED")
        m = ref.dos.video_mode & 0x7F
        if m not in modes:
            modes.add(m)
            print(f"  b{b}: mode {m:02X}")
        if _digest(ref) != _digest(cand):
            print(f"FAIL: state divergence at boundary {b} "
                  f"(ref@{ref.cpu.s.cs:04X}:{ref.cpu.s.ip:04X} "
                  f"cand@{cand.cpu.s.cs:04X}:{cand.cpu.s.ip:04X})")
            return 2
    if 0x0D not in modes:
        print("FAIL: gameplay (mode 0Dh) not reached")
        return 3
    if not armed:
        print("FAIL: never reached the post-decompression entry")
        return 4
    print(f"\nM2 ACCEPTANCE PASS: cold2 demo completed to gameplay, "
          f"{end} boundaries oracle-clean, zero interpreted instructions from "
          f"the post-decompression entry (strict poison never tripped).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
