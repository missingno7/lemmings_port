"""The shipped-shape probe must REFUSE a spinning function, not hang.

`shipped_shape` harvests a mechanical function's output keys by calling it on
throwaway memory.  Every probe read answers 0, so any wait-for-flag loop
(`while [mem] == 0`, a retrace poll, a port poll) never terminates.  An
unbounded probe hangs the entire emission with no output at all -- which is
how this first appeared: a 30-minute run that printed nothing.

A hang is the worst failure mode available here: it is indistinguishable from
slow progress, so it burns wall-clock AND tells you nothing.  These lock the
budget that turns it into a named refusal.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dos_re"))

import tools.abi_promote as ap  # noqa: E402


def test_probe_memory_is_bounded():
    mem = ap._ProbeMem()
    with pytest.raises(ap._ProbeSpin):
        for _ in range(ap._ProbeMem.MAX_ACCESS + 2):
            mem.rb(0, 0)


def test_probe_plat_is_bounded():
    """A poll loop on an I/O port touches no memory at all, so the platform
    stub needs its own budget."""
    plat = ap._ProbePlat()
    with pytest.raises(ap._ProbeSpin):
        for _ in range(ap._ProbePlat.MAX_CALLS + 2):
            plat.inp(0x3DA)


def test_a_normal_probe_is_not_disturbed():
    """The budget must be far above any real function's access count, or it
    would turn working adapters into spurious refusals."""
    mem = ap._ProbeMem()
    for _ in range(10_000):
        mem.rw(0, 0)
        mem.ww(0, 0, 1)
    assert mem.n == 20_000


def test_probe_reads_are_varied_and_deterministic():
    """An all-zero memory makes `while [flag] == 0` unsatisfiable, which is
    why 90 of 113 cores could not be probed at all.  Reads must vary -- and
    must repeat exactly across runs, or the emitted corpus stops being
    reproducible."""
    a, b = ap._ProbeMem(), ap._ProbeMem()
    vals = {a.rb(0x1000, off) for off in range(0, 512)}
    assert len(vals) > 1, "constant memory cannot satisfy a wait-for-flag loop"
    assert [a._b(x) for x in range(64)] == [b._b(x) for x in range(64)]


def test_probe_writes_overlay_reads():
    """A function must observe its own stores, or a `mov [x],1 / cmp [x],1`
    round-trip would fail in the probe but succeed in the real run."""
    mem = ap._ProbeMem()
    mem.ww(0x2000, 0x10, 0xBEEF)
    assert mem.rw(0x2000, 0x10) == 0xBEEF
    mem.wb(0x2000, 0x20, 0x5A)
    assert mem.rb(0x2000, 0x20) == 0x5A


def test_spin_becomes_a_refusal_not_an_exception():
    """`shipped_shape` must translate the budget breach into the project's
    refusal type, so the caller records a classified exception rather than
    crashing the emission."""

    def func_1010_0000(mem, *, ax=0):
        while True:                      # the wait-for-flag shape
            mem.rb(0, 0)

    fn = func_1010_0000
    mod = type(sys)("fake_mod")
    setattr(mod, "func_1010_0000", fn)
    sys.modules["fake_base.func_1010_0000"] = mod
    sys.modules.setdefault("fake_base", type(sys)("fake_base"))
    try:
        with pytest.raises(ap.Refusal, match="did not terminate"):
            ap.shipped_shape("fake_base", "1010:0000")
    finally:
        sys.modules.pop("fake_base.func_1010_0000", None)
        sys.modules.pop("fake_base", None)
