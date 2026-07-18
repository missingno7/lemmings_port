"""m4_generate.py -- declare this port's Memory Schema and generate codecs.

The schema DECLARATION lives here (the game owns its regions and offsets);
the mechanism lives in dos_re (dos_re owns no game fact).  Every generated
artifact embeds the schema digest, so a stale generation refuses at runtime.

First promotion region: ds:[0xA949], selected by census evidence -- see
docs/lemmings/m4_first_promotion.md for the record and the rejected
alternatives.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dos_re"))

from dos_re.lift.emit_codec import emit_codec, emit_codec_law_test  # noqa: E402
from dos_re.lift.memory_schema import (Comparison, Evidence, Field_,  # noqa: E402
                                       Ownership, Region, Schema)

OUT = ROOT / "lemmings" / "m4"
CENSUS = ROOT / "artifacts" / "m4" / "ea_census.json"


def build_schema() -> Schema:
    census_digest = ""
    if CENSUS.is_file():
        import hashlib
        census_digest = hashlib.sha256(CENSUS.read_bytes()).hexdigest()[:16]

    #: ds:[0xA949] -- one byte, owned entirely by 1010:9967 (write at 0x9968,
    #: reads at 0x99E2/0x9A06/0x9A0F).  The semantic MEANING is deliberately
    #: not asserted: M5 names things; M4 proves ownership.  The field name
    #: records provenance, nothing more.
    r = Region(
        name="g_a949",
        segment="ds",
        base=0xA949,
        extent=1,
        ownership=Ownership.NATIVE,
        comparison=Comparison.EXACT,
        observed_at="tick-boundary",
        fields=(Field_(
            name="value",
            offset=0,
            width=1,
            unsigned_uses=4,          # all four sites use it unsigned
            evidence=Evidence(
                sites=("1010:9968", "1010:99E2", "1010:9A06", "1010:9A0F"),
                closure=("1010:9967",),
                note="closure-1, alias-free, written then read within the "
                     "owning function; owner is VERIFIED and demo-hot"),
        ),),
        evidence=Evidence(
            sites=("1010:9968", "1010:99E2", "1010:9A06", "1010:9A0F"),
            closure=("1010:9967",),
            note="EA census artifacts/m4/ea_census.json; selection record "
                 "docs/lemmings/m4_first_promotion.md"),
    )
    return Schema(regions=(r,), input_digest=census_digest)


def main() -> int:
    schema = build_schema()
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "__init__.py").write_text("", encoding="ascii")

    (OUT / "schema.json").write_text(
        json.dumps(schema.as_json(), indent=1) + "\n", encoding="ascii")

    region = schema.regions[0]
    (OUT / f"codec_{region.name}.py").write_text(
        emit_codec(region, schema, seg_expr="ds") + "\n", encoding="ascii")
    (OUT / f"test_codec_law_{region.name}.py").write_text(
        emit_codec_law_test(region, schema, seg_expr="ds",
                            module=f"lemmings.m4.codec_{region.name}") + "\n",
        encoding="ascii")

    print(f"schema digest {schema.digest()} (census input "
          f"{schema.input_digest or 'ABSENT'})")
    print(f"wrote {OUT}/schema.json, codec_{region.name}.py, "
          f"test_codec_law_{region.name}.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
