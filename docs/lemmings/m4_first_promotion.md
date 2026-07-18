# M4 first promotion: `ds:[0xA949]` — selected by census, not by appeal

Status: selection record + slice plan. The purpose of this slice is to prove
the entire machinery — schema → codec → detached native state → rewrite →
poison → oracle — at minimum debugging cost. Semantic value is explicitly NOT
the criterion; the first end-to-end run will find machinery defects whatever
the region is, so the region is chosen to make those defects cheap.

## Selection (owner's criteria, applied to the EA census)

Required: ownership closure = 1 function; alias-free; both written and read;
exercised by the cold demo.

From `artifacts/m4/ea_census.json` (4,986 sites, 0 blockers), 13 static
scalars satisfy closure-1 + alias-free + read-and-written. Of those,
**`ds:[0xA949]`** is the one whose owning function is both a VERIFIED core
and hot in the canonical demo:

| property | value | evidence |
|---|---|---|
| owner | `1010:9967` (sole toucher) | census closure |
| sites | 4 — write at `0x9968`, reads at `0x99E2/0x9A06/0x9A0F` | census |
| width | 1 byte, consistent across all sites | census |
| aliasing | none (not among the 11 aliased offsets) | census |
| verified | yes — in the 137-core VERIFIED ledger | `artifacts/abi/ledger.json` |
| demo-exercised | `1010:9967` entered 210× in 40 boundaries | integration entry census |

The write-before-read pattern inside one function means the demo exercises
the full detach/rewrite/re-attach cycle, not just one direction.

Rejected alternatives, for the record:
- `ds:[0xA948]` (owner `1010:8822`, 22 sites): more sites would be a better
  workout, but `1010:8822` is not a verified core, and §14.1 says M4 consumes
  only VERIFIED contracts in the selected closure.
- the `ds:[0x1f8a..0x1f90]` cluster (owner `1010:1D2E`): `1010:1D2E` is not
  in the demo-entered set, so the poison/oracle gates would be vacuous —
  a green run that never executes the rewritten sites proves nothing, and
  we have shipped that mistake before.
- low-offset globals (`0x00..0x10`) and the lemming array: excluded by the
  corrected §6 (alias entanglement; closure too large for a first slice).

## Slice plan (all four gates + the wall trio required before "promoted")

1. schema declaration (this port) with census-site evidence — done below
2. generated codec + generated codec-law test — `emit_codec`
3. native state + access rewrite for the 4 sites in the `1010:9967` core;
   authority transfers ONCE
4. wall trio in the same change: static lint (no historical access to
   `ds:[0xA949]` outside the codec), runtime poison of the historical byte,
   import guard
5. gates: codec law; one-step equivalence; continuation equivalence (import
   once, run multiple boundaries, no re-import); detached-artifact run
6. only after all of that: the region is "promoted" — and the next slice is
   the `es:[di]` cluster so the design immediately faces real structure

## Next slice (committed intention, not drift)

`es:[di]` — 481 sites, 6 offsets — so the schema/codec/rewrite design is
tested against indexed structure before it can ossify into scalar-only
assumptions.
