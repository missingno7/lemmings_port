"""The lemming-array reader (lemmings/native/lemming_state.py). The array layout
(ds:0x00B0, 45x45) is asserted against real gameplay: the count of active slots
must equal the HUD's 'OUT n', and positions must be plausible world coords."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dos_re"))

from lemmings.native import lemming_state as ls  # noqa: E402


def test_layout_constants_are_the_confirmed_values():
    assert ls.ARRAY_BASE == 0x00B0
    assert ls.RECORD_SIZE == 45
    assert ls.SLOT_COUNT == 45


DEMO = ROOT / "artifacts" / "demos" / "demo_lemmings_20260717_191541"


@pytest.mark.skipif(not DEMO.is_dir(), reason="intensive demo not present")
def test_active_count_matches_out_16_at_the_crowd():
    pytest.importorskip("numpy")
    from dos_re.input_demo import InputDemoPlayback
    from lemmings.runtime import load_lemmings_snapshot
    from lemmings import tick_clock
    EXE = ROOT / "assets" / "vgalemmi.exe"
    if not EXE.is_file():
        pytest.skip("game assets not present")
    pb = InputDemoPlayback.load(str(DEMO))
    rt = load_lemmings_snapshot(str(EXE), pb.snapshot_path(),
                                game_root=str(ROOT / "assets"))
    rt.dos.mouse_present = pb.mouse_present_hint
    end = int(pb.manifest.get("end_boundary") or 0)
    for b in range(end):
        pb.apply_to_runtimes(b, (rt,))
        tick_clock.advance_boundary(rt, timer_irqs_per_frame=1)
    assert (rt.dos.video_mode & 0x7F) == 0x0D            # gameplay

    lems = ls.read_lemmings(rt)
    assert ls.out_count(rt) == len(lems)
    # the demo ends at OUT 16
    assert len(lems) == 16
    # every lemming sits inside the level vertically and has a sane X
    for lem in lems:
        assert 0 <= lem.y <= 200
        assert 0 <= lem.x <= 2048
    # at least some are walkers, and X actually spans a crowd (> one screen)
    xs = [lem.x for lem in lems]
    assert max(xs) - min(xs) > 320
    assert any(lem.action == ls.ACT_WALKER for lem in lems)
