"""verify_demo.py — THE authoritative differential test: replay a recorded
input demo on the interpreted oracle and the VMless lifted graph in lockstep,
comparing full guest state (and virtual time) at every tick boundary.

Doctrine (owner-ratified): the recorded demo IS the test.  It contains the
real press/release sequence and timing a human used to reach gameplay — never
approximate it with synthetic frame-number drives, periodic key spam, or
mouse-hold heuristics.  Both runtimes receive exactly the same semantic input
events at the same semantic boundaries via the framework's own
``InputDemoPlayback.apply_to_runtimes`` (the recorder's mirror image), so any
state difference is a real transformation defect, never an input artifact.

Compatibility gate: the demo's clock and the current clock must agree
semantically.  A demo recorded under a different boundary definition may
still traverse the same path (human timing has slack); the run itself is the
check — it must reach the recorded end state (for the l1_dig_nuke corpus:
gameplay mode 0Dh) or the demo is declared stale and must be migrated or
re-recorded once.  Only investigate input models if the SAME demo succeeds on
the oracle but diverges on the VMless side.

Usage:
    python scripts/verify_demo.py artifacts/demos/demo_l1_dig_nuke_cold2_*  [--boundaries N]
    python scripts/verify_demo.py <demo> --oracle-only     # staleness check only
"""
from __future__ import annotations

import argparse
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

EXE = ROOT / "assets" / "vgalemmi.exe"
GAME_ROOT = ROOT / "assets"
LIFT_DIR = ROOT / "lemmings" / "lifted" / "functions"


def _digest(rt) -> str:
    h = hashlib.sha1()
    h.update(repr(rt.cpu.s.snapshot()).encode())
    h.update(rt.cpu.mem.data)
    return h.hexdigest()


def _boot(playback: InputDemoPlayback, vmless: bool):
    if playback.is_cold_start:
        rt = create_lemmings_runtime(str(EXE), game_root=str(GAME_ROOT),
                                     install_replacements=False, feed_boot_menu=True)
    else:
        rt = load_lemmings_snapshot(str(EXE), playback.snapshot_path(),
                                    game_root=str(GAME_ROOT))
    if vmless:
        skip = vmless_skip_set(LIFT_DIR)
        if skip:
            raise SystemExit("verify_demo: keep-interpreted queue not empty: "
                             + ", ".join(sorted(skip)))
        install_vmless_graph(rt.cpu, LIFT_DIR)
        # Boundary observation via emitted observers — no interpreter
        # sentinels on the candidate (the VMless wall).
        rt._vmless_boundary_observers = True
    return rt


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("demo", help="demo directory (or its input_demo.json)")
    ap.add_argument("--boundaries", type=int, default=None,
                    help="stop after N boundaries (default: the demo's "
                         "recorded end + slack)")
    ap.add_argument("--oracle-only", action="store_true",
                    help="staleness check: replay on the interpreted oracle "
                         "only and report the modes/path reached")
    args = ap.parse_args(argv)

    playback = InputDemoPlayback.load(args.demo)
    end = int(playback.manifest.get("end_boundary") or 0)
    total = args.boundaries if args.boundaries is not None else end + 64
    meta = playback.manifest.get("metadata", {})
    print(f"demo: {Path(args.demo).name}  events={len(playback.events)}  "
          f"recorded end_boundary={end}  clock={meta.get('clock')!r}", flush=True)

    # ONE playback cursor drives every runtime (apply_to_runtimes) — the
    # lockstep contract: both sides receive identical events at identical
    # boundaries, so any state split is a transformation defect.
    ref = _boot(playback, vmless=False)
    runtimes = [ref]
    cand = None
    if not args.oracle_only:
        cand = _boot(playback, vmless=True)
        runtimes.append(cand)
    modes_seen = set()
    first_mode_at: dict[int, int] = {}
    for b in range(total):
        if b and b % 100 == 0:
            print(f"  b{b}: mode={ref.dos.video_mode & 0x7F:02X} "
                  f"events_applied={playback.next_event_index}", flush=True)
        playback.apply_to_runtimes(b, tuple(runtimes))
        for rt in runtimes:
            tick_clock.advance_boundary(rt)
        m = ref.dos.video_mode & 0x7F
        if m not in modes_seen:
            modes_seen.add(m)
            first_mode_at[m] = b
            print(f"  b{b}: oracle entered mode {m:02X}", flush=True)
        if cand is not None and _digest(ref) != _digest(cand):
            print(f"DIVERGENCE at boundary {b} "
                  f"(mode ref={m:02X} cand={cand.dos.video_mode & 0x7F:02X}, "
                  f"ref@{ref.cpu.s.cs:04X}:{ref.cpu.s.ip:04X} "
                  f"cand@{cand.cpu.s.cs:04X}:{cand.cpu.s.ip:04X}).")
            print("localize: python dos_re/tools/hook_bisect.py "
                  "--driver lemmings.bisect_driver:Driver "
                  f"--boundaries {b + 1}")
            return 2
    reached_gameplay = 0x0D in modes_seen
    tag = "DEMO REPLAY ORACLE-CLEAN" if cand is not None else "oracle replay"
    verdict = ("gameplay REACHED" if reached_gameplay else
               "gameplay NOT reached -- demo stale under this clock: "
               "migrate or re-record once")
    print(f"{tag}: {total} boundaries, modes "
          f"{sorted('%02X' % x for x in modes_seen)} ({verdict})")
    return 0 if (cand is None or reached_gameplay) else 3


if __name__ == "__main__":
    raise SystemExit(main())
