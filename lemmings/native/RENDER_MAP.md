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

## Method per function

1. Read the generated `lemmings/recovered/func_1010_XXXX.py`.
2. Write `lemmings/native/overrides/func_1010_XXXX.py`: same signature, same
   `(_outputs, _compat)` shape, readable body, named constants.
3. Fast equivalence check (mock mem/plat, compare writes + outputs + cost).
4. `scripts/acceptance_cpuless.py` -- the arbiter. Must stay 1778/1778.
5. Note what the function revealed (data structures, variables) here.
