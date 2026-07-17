# Native gameplay renderer — Phase 1 findings

Goal: replace the gameplay LEVEL VIEW with a custom renderer — free zoom,
vertical pan, widescreen — keeping the game's bottom bar (skill panel +
minimap), with the minimap reflecting the custom camera. Game logic (the
CPUless sim) is untouched; this is a pure presentation layer, exactly like
pre2_port's native front-end.

## Architecture confirmed

- The renderer is host-side (`lemmings/render.py` reads game memory -> RGB).
  The sim stays byte-exact; a mod only changes presentation. No gate to fight.
- **VRAM holds only the viewport.** Rendering all of EGA VRAM showed two ~352px
  viewport pages (double-buffer for the type-2 machine) + scratch. The full
  level is NOT in VRAM, so reading VRAM can never show more world than the
  game drew (~320px). Widescreen/zoom-out cannot come from VRAM.
- **No full-level bitmap buffer exists in main RAM either.** Correlation of
  on-screen terrain rows against main RAM (40-byte needles, then 12-byte
  needles across all 4 planes and 8 bit-shifts, pel_pan=0) found NO consistent
  stride. The terrain is genuinely COMPOSITED FROM PIECES each draw, not
  window-copied from a wide bitmap. => There is no shortcut; the native
  renderer must composite the level itself.

## What that requires (the real project)

Phase 1 (terrain):
  1a. terrain piece list  -- WHERE each piece goes  [LOCATED, ~90% decoded]
  1b. camera/scroll + bounds
  1c. ground graphics     -- WHAT each piece looks like (VGAGR/GROUND format)
      + level palette + compositing (draw modes) -> wide canvas + camera window
Phase 2: lemming entity table (pos/anim/dir/state) + sprite banks -> overlay
Phase 3: HUD/minimap overlay (camera rect on minimap), objects, zoom/pan UI

## Phase 1a status: the terrain piece list

The decompressed level lives in memory. Anchor: the 32-char level name
("Just dig!" for level 1). Two hits found -- both appear to be briefing/preview
buffers (one is followed by "Num..." = the briefing text), so the CANONICAL
gameplay terrain source is likely a third location still to be pinned.

Decoding a standard Lemmings terrain entry (4 bytes) at name-0x7E0+0x120:
  x  = ((b0 & 0x0F) << 8 | b1) - 16
  y  = (b2 << 1 | b3 >> 7), sign-extended (9-bit)
  id = b3 & 0x3F ;  flags = b0 >> 4  (do-not-overwrite / erase / upside-down)
gives 192 entries, mostly sane (median x=754, bulk 0..1400, small ids) but with
outliers (x up to 3824) -- so the block base / runtime layout is not exactly the
file's 2048-byte layout. FINALIZE by finding the clean terrain-list region
(a run of 4-byte entries with in-range coords, FFFFFFFF-terminated) rather than
assuming the file offset, and by finding the gameplay (not briefing) copy.

## Next step (Phase 1c gating item)

Decode the ground graphics: the ground?o.dat / vgagr?.dat piece bitmaps
(decompressed in memory), giving each terrain piece's bitmap + the level
palette. Then composite the piece list onto a wide canvas -- the first visible
widescreen milestone.

## Engineering note (revisit the milestone order)

Exploration revealed the first visible pixel of the full renderer is gated on
the ground-graphics decode + compositor -- several hours of RE away. A
cache-stitch first milestone (stitch the game's own rendered viewport into a
wide canvas as the camera pans, then zoom/pan over it) would show real
widescreen much sooner and would build/validate ALL the downstream UI (camera,
minimap overlay, HUD compositing, present pipeline) that the full renderer needs
anyway. Worth reconsidering as milestone 1 even though the end goal is the full
piece renderer.
