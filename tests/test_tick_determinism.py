"""THE CORNERSTONE TEST: cross-mode tick determinism (native-recovery pilot).

Tick contract v1 (docs/lemmings/native_pilot.md): seam 1010:0171 (gameplay
main-loop tick-wait), 2 timer IRQs per tick delivered per-boundary, ownership
digest = DS game data below the stack base (dead stack scratch is convention-
owned, per the hook verifier's own exclusion rule).

Replaying the same ticks with the proven lifted hooks installed vs pure
interpretation must produce byte-identical game state at every boundary —
this is what makes demos universal proof artifacts across hook modes and,
later, against play_native. Skips without game assets / the gameplay snapshot
(CI has neither).
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
EXE = ROOT / "assets" / "vgalemmi.exe"
SNAP = ROOT / "artifacts" / "snapshots" / "gameplay_start"

pytestmark = pytest.mark.skipif(
    not (EXE.is_file() and SNAP.is_dir()),
    reason="needs game assets + gameplay snapshot (local evidence, not in CI)")

SEAM = (0x1010, 0x0171)
DS_LO, DS_HI = 0x19B90, 0x244E0     # DS game data, bounded at SS base
TICKS = 20


def _run_ticks(install_lifts: bool) -> list[str]:
    from dos_re.interrupts import deliver_interrupt
    from lemmings.runtime import load_lemmings_snapshot, install_proven_lifts
    rt = load_lemmings_snapshot(str(EXE), str(SNAP), game_root=str(ROOT / "assets"))
    if install_lifts:
        install_proven_lifts(rt)
    cpu, mem = rt.cpu, rt.cpu.mem
    digs = []
    for _ in range(TICKS):
        for _ in range(2):
            deliver_interrupt(rt, 0x08)
        for _ in range(2000):
            cpu.run(500)
            if cpu.addr() == SEAM:
                break
        else:
            pytest.fail("never parked at the tick seam")
        digs.append(hashlib.sha1(bytes(mem.data[DS_LO:DS_HI])).hexdigest())
    return digs


def test_tick_determinism_lifts_on_vs_off():
    pure = _run_ticks(False)
    hybrid = _run_ticks(True)
    assert pure == hybrid, (
        "cross-mode divergence at tick %d" % next(
            i for i, (a, b) in enumerate(zip(pure, hybrid)) if a != b))
