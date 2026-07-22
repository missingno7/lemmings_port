"""The dead-stack mask must hide ONLY the calling convention's footprint.

A mask that makes a red run green is worse than no mask at all, so these
lock the two properties that make it legitimate:

  * a difference INSIDE the dead stack region (below sp) is ignored -- that
    is the point: a de-stacked ABI core writes no push/pop residue while the
    oracle's image has it;
  * a difference ANYWHERE ELSE is still caught -- including in the stack
    SEGMENT at the ss:[0x00..] globals this game really uses, and at/above
    sp where the live stack lives.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dos_re"))

import scripts.acceptance_cpuless as acc  # noqa: E402

SS = 0x244E          # the game's real boot stack segment
SP = 0x4AF4          # ... and its boot sp
WINDOW = 0x1000
BASE = SS << 4


def _clean_mask():
    return bytearray(b"\xff" * 0x100000)


def _digest_with(mask, mem):
    return acc._digest((0,), 0, mem, mask)


def _mem():
    return bytearray(b"\x00" * 0x100000)


def test_masks_only_below_sp_and_never_reaches_the_globals():
    m = acc._dead_stack_mask(_clean_mask(), SS, SP, WINDOW)
    # dead: below sp, inside the window -> masked
    assert m[BASE + SP - 1] == 0
    assert m[BASE + SP - WINDOW] == 0
    # live: at and above sp -> NOT masked
    assert m[BASE + SP] == 0xFF
    assert m[BASE + SP + 16] == 0xFF
    # the ss:[0x00..] globals this game addresses via `ss:` overrides
    for off in (0x00, 0x02, 0x06, 0x10):
        assert m[BASE + off] == 0xFF, f"masked a real global at ss:{off:#x}"


def test_difference_in_dead_stack_is_ignored():
    m = acc._dead_stack_mask(_clean_mask(), SS, SP, WINDOW)
    a, b = _mem(), _mem()
    b[BASE + SP - 4] = 0xAA          # residue a de-stacked core would not write
    assert _digest_with(m, a) == _digest_with(m, b)


@pytest.mark.parametrize("off,label", [
    (SP, "at sp (live stack top)"),
    (SP + 32, "above sp (live stack)"),
    (0x0002, "ss:[0x02] -- a real global"),
    (0x0006, "ss:[0x06] -- a real global"),
    (SP - WINDOW - 1, "below the window (outside the dead region)"),
])
def test_difference_outside_the_dead_region_is_still_caught(off, label):
    m = acc._dead_stack_mask(_clean_mask(), SS, SP, WINDOW)
    a, b = _mem(), _mem()
    b[BASE + off] = 0xAA
    assert _digest_with(m, a) != _digest_with(m, b), \
        f"mask HID a divergence {label}"


def test_difference_in_another_segment_is_still_caught():
    m = acc._dead_stack_mask(_clean_mask(), SS, SP, WINDOW)
    a, b = _mem(), _mem()
    b[0xA0000 + 100] = 0xAA          # the VGA window
    assert _digest_with(m, a) != _digest_with(m, b)


def test_window_that_would_swallow_the_globals_refuses():
    """Refusal-first: an over-wide window must FAIL rather than quietly
    mask the program's own data."""
    with pytest.raises(SystemExit, match="data floor"):
        acc._dead_stack_mask(_clean_mask(), SS, SP, SP)      # down to offset 0


def test_mask_is_off_by_default_elsewhere():
    """The poison mask alone leaves the whole stack comparable -- the
    property that makes the MECHANICAL run byte-exact."""
    m = _clean_mask()
    a, b = _mem(), _mem()
    b[BASE + SP - 4] = 0xAA
    assert _digest_with(m, a) != _digest_with(m, b)
