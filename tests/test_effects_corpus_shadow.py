"""The effects layer, shadowed against the census over the REAL program.

Synthetic encodings prove the layer understands the ISA.  This proves it
understands *this binary* -- 22,739 decoded instructions from the Lemmings
recovery IR, which is where a table gap actually costs something.

The disagreement counts are PINNED, deliberately.  Every one of them is a
census defect verified against the ISA (see the docstrings below), and the
migration that fixes the census must drive them to zero.  Pinning means:

  * a count going DOWN is the migration working -- update the number here in
    the same commit that fixes the census, and say which defect closed;
  * a count going UP, or a NEW class appearing, is a regression in either
    description and must be explained before it is re-pinned.

A test that merely asserted "some disagreements exist" would have let today's
findings rot back into ambiguity, which is the failure this whole exercise is
about.
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
for _p in (ROOT, ROOT / "dos_re"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

IR_PATH = ROOT / "artifacts" / "lift" / "recovery_ir.json"

pytestmark = pytest.mark.skipif(
    not IR_PATH.is_file(),
    reason="needs artifacts/lift/recovery_ir.json (game-derived; absent in CI)")


def _survey():
    from dos_re.lift import effects as fx
    from dos_re.lift.contracts import scan_for
    from dos_re.lift.ea_census import sites_of, AddressExpr, Blocker

    ir = json.loads(IR_PATH.read_text(encoding="utf-8"))
    agree, coverage, disagree = Counter(), Counter(), Counter()
    n = 0
    for key, fn in ir["functions"].items():
        scan, _why = scan_for(fn)
        if scan is None:
            continue
        census = {}
        for s in sites_of(scan, key):
            census.setdefault(s.ip, []).append(s)
        for ip, inst in scan.insts.items():
            n += 1
            eff = fx.effects_of(inst)
            old = census.get(ip, [])
            old_mem = [s for s in old if isinstance(s, AddressExpr)]
            old_blk = [s for s in old if isinstance(s, Blocker)]
            if eff.refusal is not None:
                agree["refused"] += 1
                continue
            if old_blk and any("string" in b.reason for b in old_blk):
                coverage["string"] += 1
                continue
            explicit = [m for m in eff.mem if not m.implicit]
            implicit = [m for m in eff.mem if m.implicit]
            if implicit and not explicit and not old_mem:
                coverage["implicit"] += 1
                continue
            if bool(old_mem) != bool(explicit):
                disagree[f"visibility:{inst.op:#04x}"] += 1
                continue
            if not explicit:
                agree["no-memory"] += 1
                continue
            if max(m.width for m in explicit) != old_mem[0].width:
                disagree[f"width:{inst.op:#04x}"] += 1
                continue
            if old_mem[0].segment != explicit[0].segment:
                disagree[f"segment:{inst.op:#04x}"] += 1
                continue
            if old_mem[0].writes != any(m.writes for m in explicit):
                disagree[f"writes:{inst.op:#04x}/{inst.reg}"] += 1
                continue
            if (old_mem[0].base, old_mem[0].index, old_mem[0].disp) != \
                    (explicit[0].base, explicit[0].index, explicit[0].disp):
                disagree[f"ea:{inst.op:#04x}"] += 1
                continue
            agree["full-match"] += 1
    return n, agree, coverage, disagree


@pytest.fixture(scope="module")
def survey():
    return _survey()


def test_the_two_descriptions_agree_on_the_bulk_of_the_program(survey):
    n, agree, _cov, _dis = survey
    assert n == 22739, "the corpus changed; re-baseline deliberately"
    assert agree["full-match"] == 4213, (
        "explicit accesses where visibility, width, segment, write-ness and "
        "the effective address all match")


def test_the_effects_layer_sees_what_the_census_cannot_express(survey):
    """The gap that started this: accesses with no modrm to key off."""
    _n, _agree, cov, _dis = survey
    assert cov["string"] == 814, "string ops, invisible to a modrm-driven scan"
    assert cov["implicit"] == 4073, "machine-stack and xlat traffic"


def test_no_segment_or_effective_address_disagreements(survey):
    """Segment selection and EA decomposition must be identical -- these are
    the parts the census gets right, and a difference here would mean the new
    layer is the broken one."""
    _n, _agree, _cov, dis = survey
    bad = {k: v for k, v in dis.items()
           if k.startswith(("segment:", "ea:"))}
    assert bad == {}, f"the shared address rule diverged: {bad}"


def test_write_classification_false_positives_are_pinned(survey):
    """The census calls these memory WRITES; the ISA says they only read.

    Write-ness depends on the modrm REG field, which a per-opcode table
    cannot see.  Overstating writers is the conservative direction -- it
    inflates a region's writer set rather than hiding one -- but it is wrong,
    and it would block ever proving a region read-only.
    """
    _n, _agree, _cov, dis = survey
    writes = {k: v for k, v in dis.items() if k.startswith("writes:")}
    assert writes == {
        "writes:0x80/7": 301,     # cmp byte [m], imm8
        "writes:0xf6/0": 59,      # test byte [m], imm8
        "writes:0xf7/0": 30,      # test word [m], imm16
        "writes:0x83/7": 22,      # cmp word [m], imm8sx
        "writes:0x81/7": 18,      # cmp word [m], imm16
        "writes:0x38/4": 12,      # cmp byte [m], r8
        "writes:0xff/6": 8,       # push word [m]
        "writes:0xff/4": 7,       # jmp near [m]
        "writes:0x38/0": 6,
        "writes:0x38/3": 1,
        "writes:0xf7/4": 1,       # mul word [m]
    }, "write-classification defects changed"
    assert sum(writes.values()) == 465


def test_lea_phantom_reads_are_pinned(survey):
    """0x8D is in the census width table, so every `lea bx,[X]` was recorded
    as a memory READ of X -- inventing a toucher for any region so addressed.
    LEA computes an address and accesses nothing."""
    _n, _agree, _cov, dis = survey
    assert dis["visibility:0x8d"] == 299


def test_far_pointer_undersizing_is_pinned(survey):
    """The one finding in the UNSAFE direction.

    `jmp far [m16:16]` and `call far [m16:16]` read a 4-byte seg:off pair;
    the census sizes them 2.  Undersizing HIDES the segment half of the
    pointer, so a region containing those bytes can be declared untouched --
    the opposite of the conservative errors above, and the reason this one is
    called out separately.
    """
    _n, _agree, _cov, dis = survey
    assert dis["width:0xff"] == 9


def test_no_unexplained_disagreement_classes(survey):
    """Every disagreement must be one of the classes analysed above.  A new
    class is either a census defect nobody has looked at yet or a bug in the
    effects layer; both need a human before the baseline moves."""
    _n, _agree, _cov, dis = survey
    known = {"visibility:0x8d", "width:0xff"} | {
        k for k in dis if k.startswith("writes:")}
    unexplained = {k: v for k, v in dis.items() if k not in known}
    assert unexplained == {}, f"unexplained disagreement classes: {unexplained}"
    assert sum(dis.values()) == 773
