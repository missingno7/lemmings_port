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

---

## PROMOTED — all five gates green (dos_re 40e5798)

> **The gate read RED for a day (2026-07-18) and the cause was the harness,
> not M4.  Kept here because the diagnosis is the useful part.**
>
> `m4_verify.py` substitutes 136 **de-stacked** ABI cores and then compared
> byte-for-byte against the oracle **without `--dead-stack-window`**.  Those
> cores deliberately write no push/pop residue while the oracle's image still
> has it, so the run diverged on architecturally-dead bytes just below sp:
> `0x28FB8` and `0x28FC6`, against a stack top near `0x28FD2`.
> `verify_abi_cores.py` had always defaulted the window (`0x800`);
> `m4_verify.py`, written later, never did.  With the window, the gate
> passes.  The schema, codec, native state, lazy attach, poison and site
> promotion were correct throughout.
>
> Three things worth keeping:
>
> 1. **Reproducibility is not correctness.**  The failure reproduced at three
>    dos_re pointers, which felt like strong evidence the code was broken.
>    All three shared the same wrong invocation.
> 2. **The obligation travels with the technique.**  Anything that
>    substitutes de-stacked cores inherits the dead-stack masking obligation,
>    whichever script it lives in.
> 3. **Gates CI cannot run decay silently.**  This one needs game assets, so
>    nothing re-ran it, and a green claim sat in this document, a memory file
>    and a PR body while it was red.  Where the gate cannot run in CI, test
>    the wiring that can --
>    `tests/test_core_substituting_gates_mask_dead_stack.py` now asserts that
>    every core-substituting gate declares AND injects the window, and that
>    the gates agree on its value.
>
> The ownership closure was re-checked empirically at the same time: a
> segment-aware watch on offset `0xA949` shows the only toucher at `ds` =
> `0x19b9` is the promoted core.  `func_1010_1c87` and `func_1010_8822` touch
> that offset at segments `0x5df6` / `0x2e78` -- same offset, unrelated
> memory.  An offset-only watch would have "found" a violation that is not
> there.

| gate | result (re-verified 2026-07-18 with the dead-stack window) |
|---|---|
| codec law | generated test: round trip byte-identical, values detached |
| one-step | 964/964 boundaries byte-exact, export per boundary |
| continuation | same run; `attach_import` REFUSES a second import, so one
  native state provably served all 964 boundaries |
| access closure | **EMPIRICAL ONLY — see the closure note below.** The
  static lint reports closure `{1010:9967}`, but that number was blind to
  implicit-address instructions; the load-bearing evidence is the historical
  byte poisoned all run with zero divergence across 964 boundaries |
| detached artifact | native state starts BLANK; the image never supplies
  the value; 964/964 byte-exact — **the boot image byte at ds:[0xA949] is
  dead** |

`ds:[0xA949]` no longer lives in the flat memory image at runtime.  The
native value is the authority; the historical byte exists only as poison and
as regenerated comparison output at boundaries.

### Closure note (2026-07-18): the static sole-owner claim was overstated

The access-closure gate cited a static closure of `{1010:9967}`.  That number
came from `Census.closure()`, which is built only from addresses the census
can express -- and it could not express implicit-address string instructions
at all.  With those now named and attributed by segment, the real verdict is:

```
ds:[0xA949]  DEFINITE touchers: {1010:9967}
             POSSIBLE touchers: 84 functions
```

84 functions contain a **ds-side** string op (`lodsb`/`lodsw`/`movs`/`cmps`),
whose offset walks under si and cannot be attributed by this pass.  None of
them is *shown* to touch `0xA949`; none can be *ruled out* either.  So static
sole-ownership is **not proven**, and the honest basis for this promotion is
the empirical one: the byte was poisoned for the whole run and 964/964
boundaries stayed byte-exact.  A hidden reader would have consumed `0xA5` and
diverged.

That is real evidence, and it is demo-scoped evidence.  Worth being precise
about which kind of claim each gate supports, because "the closure is
`{9967}`" reads like a proof and was not one.

**What would make it a proof.**  Not a general si range analysis -- the
cheaper lever is segment provenance, which already exists (`seg_loads_of`,
section 9).  Most of those 84 are renderers and blitters that reload `ds` to
a sprite or level-data segment before the `lods`; if `ds` at the site is
provably not the globals segment, the function is excluded without reasoning
about si at all.  Only the residue after that filter needs range work.  The
same filter serves the 75 es-side functions against `es`-addressed regions.

Debugging record, for honesty: three failures en route, all in the
acceptance-harness wiring (boot-segment guess, poison-before-digest
ordering, a lost hook from a crashed patch script), each caught loudly by
the machinery's own guards with an address that identified the cause.  The
schema, codec, native state and promoted core never produced a wrong byte.

Note on the ledger: the PROMOTED core cannot pass the corpus differential --
it deliberately does not write ds:[0xA949] to mem, which the mechanical
reference does.  The ledgered corpus core stays authoritative for M3b; the
promoted core's proof is these five gates.  A schema-aware differential mode
is future work if promoted-core corpora grow.

## Next: es:[di] (committed)

The scalar loop is proven.  The next slice faces indexed structure -- 481
sites over 6 offsets -- which will force stride/element modelling the scalar
path never exercised.

---

## es:[di] scoping (measured, full demo, control-validated)

Adapter-wrap probe over 964 boundaries, with 1010:9967 as a known-hot
control (1,301 calls -- the probe can see):

| owner | calls | es as contract param? |
|---|---:|---|
| 1010:6170 (sprite drawer) | 435 | **no** |
| 1010:7A5A | 300 | **no** |
| 1010:6BDB | 3 | no |
| 7218 / 6CFC / 5C06 / 66D7 / 6817 | 0 | -- |

Two findings that reshape the slice:

1. **None of the demo-hot owners take `es` as a parameter.**  Their `es` is
   loaded INSIDE the function (from a global or an immediate) -- so its
   provenance is a STATIC fact recoverable from the IR, not a caller-supplied
   value.  The prerequisite for the es:[di] slice is therefore the §9
   pointer-provenance extension of the EA census: record where segment
   registers are loaded per function (mov es, r/m16; les/lds; push/pop seg)
   with the source address or constant.  Only that split can separate VGA
   (0xA000, deferred hardware) from promotable data structure.
2. Five of eight owners never execute in the canonical demo, so their
   promotion gates would be vacuous on this demo alone.

A first probe under-measured this: it counted only calls CARRYING an es
kwarg, so "never called" and "called without es" were indistinguishable --
the vacuous-measurement pattern again, caught by re-reading the probe when
the result looked implausible and fixed with a total count plus a known-hot
control.  Every measurement needs a way to prove it could have registered.

## Provenance verdict on es:[di] (seg_loads_of, new census capability)

`1010:6170` and `1010:6BDB` load `es` from **cx**; `7A5A` from **dx** -- the
sprite-bank segment, caller-supplied and re-allocated per load.  The hot
es:[di] sites therefore address a DYNAMIC allocation, not VGA and not a fixed
region: promoting them needs FarPointer/handle modelling (section 5), which
stays deferred.  The indexed-structure slice retargets to a fixed-`ds`
cluster instead; ds:[bx] owner verification status recorded above the next
selection.

## Slice 2 selection data (bx probe, full demo, 9967 control = 1,301 calls)

| candidate | calls | bx evidence |
|---|---:|---|
| 1010:7218 | 0 | out -- gates would be vacuous |
| 1010:389F | 1 | out -- bx internally derived AND effectively unexercised |
| **1010:6170** | **435** | **bx in 0x003C..0x004C, 9 distinct = stride 2** |

The sprite drawer's ds:[bx] sites walk a 9-word table at ds:[0x3C..0x4D] in
the FIXED data segment -- measured stride, bounded range, demo-hot, verified
owner.  This is the slice-2 candidate region, pending the closure check
against static touchers and the other indexed clusters before a schema is
declared.

**Closure verdict: REJECTED as slice 2.**  ds:[0x3C..0x4D] is statically
touched by ~21 OTHER functions (0000, 00D8, 1F19, 30A6, 3E6F, 43F2, 4566,
...) -- these are shared game globals that 6170 happens to index through bx,
not a private table.  A 22-function closure is not a second slice.  The
census killed the candidate before a schema was written -- fourth pre-code
redirect this session.  Slice 2 selection continues from the remaining
indexed clusters (ds:[si] subranges, ds:[di]) with closure computed FIRST,
range second.

## Slice 2 critical path (resolved by two queries)

The known array (lemming records, ds:0x00B0, stride 45) is the right indexed
target, but its updater 1010:1F19 is refused `computed-ss-address` and 8822
cascades behind it.  So the path is: (1) M3b work -- an index-range proof for
computed ss addresses (the ss:[bx] cluster hits offsets 0x0..0x342, all below
boot sp; prove the index bounded and the tier unlocks 37 functions per
abi_blockers), (2) verify 1F19, (3) THEN the array schema with a verified
owner.  M3b and M4 converge on the same blocker -- one piece of work, two
milestones served.

**(Step (1) above is superseded -- see the CORRECTION at the end of this
section.  `0x342` is above the 0x200 globals floor, so "all below boot sp"
was the wrong test, and 1F19 belongs to the ss-as-data-segment capability,
not to an index-range proof in this tier.)**

**1F19's computed-ss sites, characterized:** four identical `mov r8, ss:[bx]`
byte reads (ips 0x23A6, 0x24B1, 0x2A2C, 0x2C96; mod=0 rm=7, no disp).

> **CORRECTION (2026-07-18): "a def-use walk on bx is the whole proof" was
> wrong, and the plan above is retargeted accordingly.**  Reading the actual
> instruction stream falsifies it.  Three of the four sites share one shape:
>
> ```
> shr bx,1 ; shr bx,1          bx >>= 2
> push ax  ; push dx
> mov ax,bx ; mov dx,0x1A0
> mul dx                        dx:ax = (bx>>2) * 416
> pop dx   ; pop bx             bx = the saved AX
> add bx,ax ; add bx,0x12       bx = ax + (bx>>2)*416 + 18
> mov al, ss:[bx]               <<< the site
> and al,0x0F                   nibble-packed
> ```
>
> (0x2A2C is the same family with an extra `sub bx,0x340` and a `cbw`-extended
> byte index.)  So bx is not loaded from a bounded table: it is a computed
> **2-D index with a 416-byte row stride** into nibble-packed data.
>
> Two consequences, and the second is the important one:
>
> 1. **No intraprocedural walk can decide it.**  The bound depends on `ax` and
>    on the incoming `bx`, both caller-supplied.  Deciding it needs
>    interprocedural argument ranges, not a local def-use walk.
> 2. **`ss_globals_only` is structurally the WRONG TIER for 1F19, so no
>    index-range proof of any strength unlocks it there.**  That tier accepts
>    only offsets below the port's globals floor of `0x200` (512).  The row
>    stride alone is `0x1A0` (416), so the second row already lands at 832 --
>    past the floor -- and the `+ax` term is unbounded locally.  The evidence
>    was in this document all along: the recorded ss:[bx] cluster reaches
>    `0x342` (834), which is *above* the floor, not "all below boot sp".
>    Below boot sp and below the globals floor are different claims, and the
>    line above conflated them.
>
> 1F19 is **ss-as-DATA-SEGMENT with a large region**, which is the
> `abi-ss-stack-split` WIP branch's subject ("ss-carries-data + two-run sp
> stack/data discriminator"), not this tier.  The 37-function unlock figure
> from `abi_blockers` counts the refusal class, and should not be assumed to
> transfer to whatever narrower capability actually lands.
>
> What is still worth building from the original idea: a bounded index-range
> analysis is real work with a real customer -- the implicit-string-access
> Blocker (`movs/stos/lods/cmps/scas`, 814 instructions across 99 functions)
> needs exactly the same si/di range reasoning.  Build it for that, where the
> tier fits, rather than for 1F19, where it does not.
