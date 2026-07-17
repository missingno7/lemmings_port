# The gameplay render call tree — systematic refactor roadmap

Approach (owner's steer): understand the renderer by refactoring it **from the
leaves up**. The whole game is lifted to Python; the code that draws every pixel
is right there. Refactor each rendering function into a readable, byte-exact
override (`lemmings/native/overrides/`, installed by `loader.py`), smallest
leaves first. As leaves become named helpers, the big callers collapse into
legible form -- and the terrain/camera/sprite data structures reveal themselves
because we SEE the code that reads them.

**Safety net:** every override is gated byte-exact against the interpreted
oracle (`scripts/acceptance_cpuless.py`, 1778/1778). Aggressive rewriting is
safe -- a semantic slip fails at a boundary index. That is what makes this
tractable.

## The tree (dynamic trace of ONE gameplay tick, mode 0D)

41 recovered functions execute per gameplay tick; 17 write VRAM / drive EGA
ports. The rendering ones:

```
3ac8  (1437)  ORCHESTRATOR -- the play-area draw. calls the primitives below:
                762a  780d  789e  796f  7a5a
8822  (9025)  the big blitter (leaf, writes VRAM directly)
7218  (1580)  a large draw routine (leaf)
7a5a  ( 574)  leaf        7708  ( 572)  leaf
762a  ( 474)  leaf        80fd  ( 442)  leaf
796f  ( 309)  leaf        5473  ( 280)  leaf
715f  ( 222)  leaf        789e  ( 220)  leaf
780d  ( 178)  leaf        548c  ( 165)  leaf
7900  ( 145)  leaf        587f  (  71)  leaf
5d94  (  41)  leaf  <-- DONE (EGA draw-mode setup)
```

## BUILD STATUS

- **Phase 1c milestone 1 DONE:** `lemmings/native/render.py` -- enhanced native
  renderer with a free Camera (zoom + X/Y pan) over the level view, keeping the
  game's HUD/minimap bar. Renders at any host resolution from live game state;
  lemmings/objects come along free (they are in the game's viewport). Verified
  visually (960x600, 1x + 3x zoom on a lemming) and by tests
  (tests/test_native_render.py, 5 pass).
- **Known limit of milestone 1:** the level SOURCE is the game's current ~320px
  viewport, so zoom-IN and pan-within work, but zoom-OUT / widescreen need a
  WIDER source. `_level_source()` is the single pluggable seam: swap it for a
  stitched wide canvas (as the game's camera ds:0x10 pans) or a piece-composite.
- **Next:** (a) wire into the live viewer (play_cpuless display loop) with
  zoom/pan controls + FPS-invariant interpolation; (b) widen `_level_source`;
  (c) reflect OUR camera on the minimap; (d) the lemming record for interpolation.

## Renderer design principles (owner)

- **Presentation layer only** -- game logic (the CPUless sim) is untouched and
  byte-exact; the renderer reads game state and draws it.
- **FPS-invariant.** The sim runs at its fixed tick rate (~14.6 Hz); the
  renderer runs at the HOST refresh (60+ Hz) and INTERPOLATES entity positions
  between consecutive sim ticks for smooth motion. This is why the per-tick
  entity records (object/lemming positions) matter: we keep the last two ticks'
  positions and lerp. Decouple render rate from sim rate entirely.
- **Free camera beyond the original.** Original = horizontal-only, full 160px
  height. Ours synthesizes free X/Y pan + zoom over the level; read ds:0x10 for
  the game's horizontal intent + the minimap, drive our own camera for view.

## Widescreen source -- what's needed per level size

- **Small levels (fit ~320px): DONE.** Stitching this demo's viewports by
  ds:0x10 produced the level DUPLICATED at a 320px pitch -- i.e. ds:0x10 spans
  [8,328] but the level fits one viewport and never horizontally scrolls. So
  the current viewport IS the whole level: the enhanced renderer already shows
  it fully (zoom-out floored at height, pan for width).
- **Wide levels (that scroll): need a composited source.** Two routes:
  (a) CACHE-STITCH -- but our free camera decouples from the game's, so the
      game viewport does not pan while the user pans OURS; a stitch needs the
      GAME driven to sweep the level (feed scroll input / write ds:0x10 + redraw
      per column) at load, OR
  (b) PIECE-COMPOSITE -- render terrain from the piece list (decoded) + the
      ground graphics in seg 0x19B9 (the ground-graphics decode is the gating
      RE). Route (b) is level-width-agnostic and the cleaner "all you need"
      answer, but it is a real RE task. Develop either against a WIDE-level demo
      (this demo's level is small).

## Lemming draw location

The moving-sprite draw (7BB8 -> 8822) is called at line 703 of func_1010_4566,
inside **block 18 (1010:018F..01CF)** -- the gameplay draw phase. Block 18 calls
031e -> (03c1/03d7/1550/**553d**) and 4085, then 7bb8, and bumps the animation
counter ds:0x52. So the lemming loop is nested (031e/553d or 4085), using
register-based indexing that static greps do not surface, and this demo's small
level has few WALKING lemmings (mostly diggers) so dynamic diffs stay sparse.

**Lemming-array hunt log (what has been ruled OUT):**
- 553d (reached via block 18 -> 031e) is AUDIO/DMA -- reads a buffer at
  ds:0x2638 and OUTs it to port 0xC0 in a loop. NOT lemming drawing.
- Single-pass gameplay-only diff (pb-reuse bug fixed: reusing an
  InputDemoPlayback across passes silently applies no events the 2nd time and
  diverges -- always reload or single-pass) at the peak-change window (b1984)
  found the biggest change at ds:0x0EBE..0x0F41, but that is a BUFFER FILL
  (bytes uniformly 0->1, not smooth positions) -- a dirty/scan buffer, not the
  array. The object table ds:0x17CB..0x18AC also changes (objects updating).
- Net: in THIS small dig-level the lemming positions do not isolate from the
  render buffers / counters by a naive memory diff, and the draw call-tree is
  buried in 4566's register-indexed blocks.

- 59bb (loop count 0x40=64, stride 0x3C=60 -- structurally a perfect lemming
  array) calls 5bb0, but 5bb0 is a MEMCPY (mem.ww(es,di, mem.rw(ds,si))) -- so
  59bb is copying 64 buffers, not processing lemmings. Ruled out.

Three method classes tried and exhausted for this demo: draw call-tree (hits
audio), memory diff (hits render buffers / mode transitions / counters), loop-
count search (hits memcpy). The lemming array is genuinely hard to isolate here.

**ROOT CAUSE, visually confirmed:** this demo's HUD reads **OUT 2** the whole
run -- only TWO lemmings are ever out (40 available, but the entrance released
just 2), and they are BUILDING (stationary), not walking. A smooth-motion
filter over the longest gameplay run (b3749..3818) found only 2 moving words,
both camera-related (ds:0x12/0x1C). So there is NO walking crowd in this demo to
reveal the array by motion -- it is a data limitation, not a method failure.
To pin the lemming array, need a demo/state with MANY lemmings actually WALKING
(release a crowd, let them walk a level), OR read 4566's movement writer.

**Next approach (either):** (a) a POSITION-targeted data filter -- words in the
visible x/y range that change by +/-1..4 SMOOTHLY over many ticks, excluding
0->1 buffer fills and monotonic counters; (b) read 4566's MOVEMENT loop (the
per-tick lemming update, distinct from the draw) -- find the writer of the
position array the way ds:0x10 (camera) was found via its writer 418c; (c) a
level with a genuine walking CROWD (this dig-level has few moving lemmings).

**Status: the lemming record is NOT yet pinned.** It needs a focused pass with
the right inputs: a WIDE level with a WALKING CROWD (many moving positions ->
the array pops out of a memory diff by stride), plus reading 553d (the likely
"draw one lemming", counterpart to 7c67 for objects). Not blocking the current
renderer (lemmings come from the game's viewport for free); needed for
FPS-invariant interpolation and drawing lemmings on a composited wide view.

## The orchestration layer (top of the render tree)

```
43f2 (5746) / 4566 (6640)   the gameplay TICK handlers -- call ~everything
  (sim + draw per frame)      (7bb8, 394f, 3ac8, 5827, 03e7, ...)
   +-> 03e7 (699)            the DRAW PHASE: dispatches the on-screen draws
        +-> 36b6 -> 7c67 -> 8822     objects
        +-> 3944 / 39ce              likely the LEMMING loop (moving sprites)
        +-> 3ac8                     multi-region orchestrator
        +-> 7bb8 -> 8822             sprite draw (lemmings drawn here in steady
        +-> 7900 / 81cc                gameplay: 7bb8<-[dispatch]<-0000)
```

Steady-gameplay screen draws (the moving creatures) go through **7bb8** (a thin
register-param sprite wrapper, like 7c67 -- reads ds:0x0, calls only 8822). The
LEMMING TABLE walk is in 7bb8's caller, reached via dispatch.

**3944 is NOT the lemming loop** -- it walks the SAME 32-object tables as 394f
(si=0x17CB, di=0xFEB, cx=0x20, si+=0x1C) but calls nothing: the object UPDATE
loop (physics/state), counterpart to 394f's object DRAW loop. The lemming array
is a separate, larger table still to find.

**Lemming table hunt (memory diff, inconclusive -- too few active).** Diffing
ds:0..0x8000 over 6 gameplay snaps changed only 74 bytes (this demo loses with
~1-2 lemmings out). Changing regions: ds:0x263D..0x267F (66 B, candidate lemming
record(s)), ds:0x0052..0x0056, ds:0x1FCD..0x1FE3 (near the scroll globals). Need
a MANY-lemming state to resolve the table stride/count -- record a demo that
releases a crowd, or advance a deeper save.

**Camera note:** the empirical candidate ds:0x0052..0x0056 (= linear 0x19BE6)
DOES change during gameplay, while the code candidate ds:0x1FE0 stayed constant
(768). Both leads unresolved; only a real scroll (or many-lemming state)
separates camera-X from frame counters.

### CAMERA CONFIRMED (from the code, 418c)  ✓

The scroll updater **418c** (1311 lines; the ONLY function besides 03e7 that
writes ds:0x10) computes and clamps the camera:

    bx = [ds:0x10] + delta        new camera = old + scroll amount
    if bx <  8      -> bx = 8          clamp low
    if bx >= 0x148  -> bx = 0x148      clamp high (328)
    [ds:0x10] = bx                write camera-X

=> **ds:0x10 = the camera/scroll-X**, range **[8, 0x148]**, delta-updated. This
is exactly the value 5827 reads for its pel offset, and it tracked the view
shifts in the frame-correlation (observed 113..328, inside the clamp). ds:0x12
is written alongside, but it is NOT a vertical camera: the original scrolls
HORIZONTALLY ONLY and always shows the full level height (160 px). So ds:0x12
is a smooth-scroll target / second horizontal value, not a Y axis. 418c also
reads bounds at ds:0x16/0x18/0x1FC7 and a table at ds:0x25A0..0x25A6 (level
scroll extents / minimap params).

**Our renderer goes beyond the original here:** free vertical pan + zoom over
the 160px-tall level are features the original does not have (it is horizontal-
only, full-height). The enhanced camera SYNTHESIZES Y-pan and zoom on top of the
game's horizontal ds:0x10 -- we read ds:0x10 for the game's X intent (and to
reflect it on the minimap) but drive our own free camera for presentation.

The exact pixel UNIT (the [8,328] span vs the level width) still needs the
level-width relationship, but the VARIABLE is nailed from code -- this closes the
camera pin that memory forensics could not (periodic terrain confounded the
cross-correlation; ds:0x1FE0 was a red herring).

**Recording asset:** demo_lemmings_20260717_191541 (snapshot-anchored, 1832
events, 3819 boundaries, machine_type 2, scrolls + a crowd) -- the intensive
demo for this analysis. Local only (carries original-game memory; git-ignored).

## Refactor order (leaves first, small first)

- [x] **5d94** (41)  -- EGA draw-mode setup: Map Mask all-planes, GC read-mode-1
      colour-compare, ES=VRAM. First override; byte-exact.
- [ ] 587f (71), 7900 (145), 548c (165), 780d (178), 789e (220), 715f (222),
      5473 (280), 796f (309) -- the small/medium leaves. Read, name, verify.
- [ ] **3ac8** (1437) -- the orchestrator. Once its 5 primitive callees
      (762a/780d/789e/796f/7a5a) are named, this becomes the readable
      "draw the play area" routine -- the key to the terrain structure and the
      camera variable (it will reference both).
- [ ] 7218 (1580), 8822 (9025) -- the big blitters. Largest, do last; by then
      the surrounding vocabulary is established.

## What to extract as we go (the renderer payoff)

- the **camera-X** variable (which memory word 3ac8 / the blitters read for the
  scroll offset) -- unblocks the cache-stitch milestone definitively.
- the **terrain piece walk** (how the compositor reads the piece list) -- the
  format, confirmed from code not correlation.
- the **ground-graphics blit** (how a piece bitmap is decoded + drawn) -- the
  format for a from-scratch wide renderer.

## Semantic map (first pass — roles + consume/produce)

Built by reading the lifted code (much faster to orient in than ASM). Confidence
marked; "probably" = plausible from the consume/produce profile, not yet proven
by a full read. Two ends per function: **composes** (what it draws) and
**consumes** (the data structure it reads -- the renderer's semantic model).

| fn | lines | role (confidence) | consumes (reads) | composes (writes) |
|----|------:|-------------------|------------------|-------------------|
| **8822** | 9025 | **universal bitmap blitter** (high) -- ~14 call sites draw every sprite/bitmap through it | REGISTER args (caller sets src/dest/dims/mode); ds:0x66F8..0x6704 are its SCRATCH working vars, ds:0xA948 a mode byte | VRAM (es), via 9967/9a15 |
| **7218** | 1580 | a specific large draw routine (med) -- sole caller 5827 | ds src | VRAM (es) |
| **3ac8** | 1437 | multi-region draw orchestrator (med) -- calls 5 primitives in sequence | **9x3-byte record array ds:0x66..0x7E** + bytes ds:0x7F..0x84 | dispatches; no VRAM itself |
| 762a/780d/789e/7a5a/7708/80fd | 178-574 | draw-to-VRAM primitives (med) | ds/es/ss | VRAM (es) + ss shadow |
| 796f | 309 | pointer/segment setup (low) -- returns ds; reads a cs table; calls 7a25 | cs table, ds | ds/es/ss |
| 7900 | 145 | small VRAM writer (low) | ds (2) | VRAM |
| 715f/789e | 220 | VRAM primitive (low) | ds/ss | VRAM |
| 5473/548c | 165-280 | **compute/setup helpers, NO VRAM** (med) -- coordinate/param math | ds/ss | ss only |
| 587f | 71 | helper, no VRAM (low) | es/ss | ss |
| **5d94** | 41 | **EGA draw-mode setup** (high, DONE) | -- | EGA regs, ES=VRAM, ds:4 |

### The compose interface (what the renderer must drive/read)

- **8822's REGISTER arguments** are the compose interface: each caller sets
  source pointer / dest / dimensions / mode in registers, then calls 8822,
  which stashes them into scratch (ds:0x66F8..0x6704) for the blit loop.
  Reading what each caller passes = how terrain vs sprites vs HUD are drawn.
  THE key primitive -- decoding its register signature unlocks every draw.
- **ds:0x66..0x84** -- 3ac8's record array (9x 3-byte) + bytes; per-region draw
  state (skill panel? multiple viewports? TBD by reading 3ac8).
- **camera-X** -- still to pin from the code: find the terrain-draw caller and
  the ds field it reads for the scroll offset. (Empirical candidate last
  session: linear 0x19BE6; confirm as a ds-relative field here.)

### 8822 decoded (from entry-block read + live argument trace)

**Register signature** (the compose interface, confirmed by tracing live calls):

| reg | meaning |
|-----|---------|
| `dx` | X position in pixels (`dx>>3` = byte column, stashed at ds:0x66FA) |
| `cx` (cl) | a count; ch is cleared on entry; `(dx>>3)*cl` -> ds:0x66F8 |
| `bp` | mode flags. Observed 0x000F and 0x800E/0x800F. bits 2-3 pick a blit variant; bit15 (0x8000) a modifier |
| `ds:si` | SOURCE bitmap pointer |
| `es:di` | DEST pointer |
| `bx` | colour / mask parameter (varies per call) |
| ds:0x66F8/FA = scratch, ds:0x66FC/FE = accumulators (init 0), ds:0xA948 = mode byte | |

**Graphics live in segment 0x19B9** -- the work area holding sprites/tiles AND
composite buffers. Live trace of a level-load transition: 8822 called ~197
times, source ALWAYS ds=0x19B9; **dest 0x19B9 in 171 calls (compose in the work
area: masking, combining), dest 0xA000 in only 26 (final copy to VRAM).**

**Architecture fact (big):** in STEADY gameplay 8822 fires only ~3x per 2 ticks
(moving sprites). The **terrain is composited once at level LOAD, then persists
in the VRAM viewport pages** -- it is NOT re-blitted per frame. So the terrain
compose to capture/reimplement for the wide renderer happens at load (the 26
19B9->A000 blits), and per-frame only sprites redraw. This also explains why no
wide terrain buffer exists: the level is composed straight into the ~352px
viewport page(s), never a full-width bitmap.

### The draw chain, uncovered (top-down)

```
394f / 36b6  entity-draw orchestrator: walks entity RECORDS (fields at +8, +23;
  |          >=24 bytes each), uses tables ds:0x10EB & ds:0x17CB and global
  |          ds:0x1FF0. one 7c67 call per entity.
  +-> 7c67   "draw one object": forms the blit params from a descriptor in ax
       |     (ax>>7 & 0xC0 | 0x0F ...), then one 8822 call.
       +-> 8822  the universal blitter (signature above): ds:si -> es:di.
```

The load-time terrain/object draw to VRAM (26 blits) comes through 7c67 (20) and
7bb8 (6). 7bb8's callers are the boot/setup path (0000/00d8/03e7/43f2/4566).

**394f = the INTERACTIVE-OBJECTS draw loop (decoded).** 32 slots, two parallel
tables walked in lockstep (di += 8, si += 0x1C per iteration, cx=0x20 count):

- **instance table `ds:0xFEB`** -- 8-byte records (0xFEB..0x10EB = 32*8):
    +0 word  active/flags (if 0 -> slot skipped)
    +2 word  field A (bx)      +6 word  field B (dx -> bp, masked 0xFFFE)
- **type/graphics table `ds:0x17CB`** -- 28-byte records:
    +4,+5 byte dimensions   +8 word graphics offset   +23 word graphics base
    (8822 source = [type+8] + [type+23], in the 0x19B9 graphics segment)

394f draws each active object via one 8822 call. The instance record holds
SCREEN coords already (small near level start), so the world->screen camera
subtract updates these records elsewhere each tick -- still to pin. These are
the level OBJECTS (entrance/exit/traps), NOT the terrain and NOT the lemmings.

**Still to find:** (a) the camera subtract (updates the object/lemming screen
coords per tick); (b) the LEMMING table + its draw loop (the moving creatures --
separate from these 32 object slots); (c) the terrain compose (the cave itself,
drawn at load -- likely 7218 via 5827, not this object loop).

### The scroll/camera globals located (from 5827, the screen-redraw driver)

5827 (called during load via 17c7/43f2/4566) is the screen scroll + redraw
driver: it calls 715f (VRAM pointer setup) then reads

    bx = [ds:0x10]  +  [ds:0x1FE0]        then  bx & 7  =  sub-byte PEL offset

and drives 7218 (a low-level VRAM byte-fill primitive; no ds reads -- it just
writes es:di). So:

- **ds:0x1FE0** = the scroll offset (fine camera-X). **ds:0x10** = a base.
- with 394f's reads of **ds:0x1FF0 / ds:0x1FE4**, the render/scroll globals live
  in **ds:0x1FE0..0x1FF0**. This is the CAMERA region -- located from the code,
  not the empirical scroll-hunt that stalled two sessions ago.

Next: read ds:0x1FE0/0x1FF0 live during a scroll to confirm which word is the
coarse world-X vs the pel offset, and the data segment they sit in.

### Live check (partial) + a solid segment fact

Captured ds when 394f/5827 run: **ds = 0x19B9** -- the SAME segment holds the
game globals, the object tables (ds:0xFEB, ds:0x17CB) AND the graphics. One
unified data+graphics segment. Linear base 0x19B90; e.g. ds:0x1FE0 = 0x1BB70.

Live values (gameplay): ds:0x1FE0 = 768, ds:0x1FE4 = ds:0x1FF0 = 11896 (0x2E78;
394f copies 0x1FF0 -> 0x1FE4 at load). Over 8 frames they stayed CONSTANT
because the demo does not scroll -- so ds:0x1FE0 is a screen-setup global used
by 5827, NOT yet confirmed as the gameplay camera-X. The earlier empirical
candidate 0x19BE6 = ds:0x0056 (a DIFFERENT location) -- so the two do not agree;
neither is confirmed.

**Real blocker (honest):** confirming the camera needs the view to actually
SCROLL, and injected edge-scroll via set_mouse_norm has never reliably
triggered. Before more camera work, get a deterministic scroll: read the game's
scroll-input handler (cursor-X thresholds) from the recovered code, or record a
demo that deliberately scrolls. Until then, camera is LOCATED-ish but UNCONFIRMED
-- do not build on a specific offset yet.

### Pivot: uncover by READING (not blocked on input)

The camera thread is input-blocked; the LEMMING table and TERRAIN compose are
not -- they are pure code reads. Do those next (Phase 2 lemmings, then the
terrain-piece compositor), and return to the camera with a real scroll.

### Next reads to firm up the map

1. **8822's register signature**: which registers are src_seg/src_off/dst/w/h/
   mode. Read the entry block's reg usage + a couple of callers. Unlocks EVERY
   draw, and turns the 9025-line blitter into a readable fast override (big perf
   win -- it is the hottest render function).
2. **a terrain-draw caller** (one of 394f/4d78/4e37/4ea2/4eef/4f6e/4f96/5017/
   5019/7bb8/7c67/7cbc/7ce6/7e65): the one that draws terrain reveals the
   terrain source pointer + the camera/scroll offset (a ds field).
3. **3ac8**: what the ds:0x66 record array is (skill panel vs viewports).

## Method per function

1. Read the generated `lemmings/recovered/func_1010_XXXX.py`.
2. Write `lemmings/native/overrides/func_1010_XXXX.py`: same signature, same
   `(_outputs, _compat)` shape, readable body, named constants.
3. Fast equivalence check (mock mem/plat, compare writes + outputs + cost).
4. `scripts/acceptance_cpuless.py` -- the arbiter. Must stay 1778/1778.
5. Note what the function revealed (data structures, variables) here.
