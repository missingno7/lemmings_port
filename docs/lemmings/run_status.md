# Lemmings (DOS, VGA) — recovery status

> **Active campaign:** the native-recovery pilot — automatic extraction of a
> VM-less runtime — is COMPLETE at the strict-VMless stage: the runner is
> `scripts/play_vmless.py` (EXE-independent, named per the wall it satisfies;
> `play_native` stays reserved). Its ledger is
> [native_pilot.md](native_pilot.md). Headline so far: **100% of the observed
> program (163 functions, 14,027 instructions) is mechanically liftable**, and
> every lifted function that has been exercised verifies byte-exact against
> the original (36/36 in gameplay, 0 divergences).

<!-- The one ledger read at every session start. Two audiences, one file:
     the SUMMARY is for the human owner (no jargon, no addresses);
     everything below it is for the agent. -->

## Summary (for the human)

The original DOS Lemmings **boots, plays into an actual level, and renders
correctly** (menu, briefing, and gameplay all match real-hardware references),
with **mouse control and Adlib sound** now working. You can run it:

    python scripts/build_vmless_boot_image.py # once: EXE -> data-only boot image
    python scripts/play_vmless.py             # strict VMless, EXE-free (recommended)
    python scripts/play.py                    # legacy hybrid viewer (diagnostics)
    python scripts/play.py --audio off        # silent

Two real emulator bugs were found and fixed to get here, both in the framework's
VGA graphics support (Lemmings is the first game in this ecosystem to exercise
them): (1) the **EGA Set/Reset + Bit Mask registers** — the standard way DOS
games draw per-pixel 16-colour graphics — were not modelled, so every colour
write hit all planes identically and collapsed to black/white; (2) the
**mode-10h attribute palette mapping** (pixel indices 8–15 read DAC slots
0x38–0x3F, where the game loads its colours) was rendered as identity. The game
runs in **640×350 16-colour EGA planar mode with a full custom VGA DAC palette**
(the "16 colours but a VGA palette" trick you spotted). Next: find the frame
boundaries, stand up the frame verifier, record the first demo, and begin the
lifting loop.

## Where we are

- **Phase:** Bring-up (porting_new_game.md step 1–2: load & run / see output)
- **Native %:** not yet measured (no hooks yet — pure ASM under the VM)
- **Islands:** none yet
- **Demo corpus:** none yet
- **Open blockers:** 0 logged (see blockers.md)

## Recent findings (newest first)

- 2026-07-15 — **Fixed clicks being dropped in the viewer (GPU-window path).**
  The mouse *driver* was correct (holding the button advances briefing→gameplay
  in a headless test), but in the live viewer clicks did nothing: `player.py`'s
  `feed_mouse` read the window size via `pygame.display.get_surface()`, which is
  **None** under the `Display` class's GPU path (`pygame._sdl2.Window`, taken by
  default on pygame-ce), so it bailed and never forwarded position/buttons.
  Fixed to use `display.get_size()` (works for GPU window + software surface).
- 2026-07-15 — **Mouse works; Adlib sound confirmed.** Updated the `dos_re`
  submodule (fast-forward to `a0baa01`, adds the pure-Python Nuked-OPL3
  `dos_re/opl3.py`). **Mouse:** the game calls INT 33h AX=0000 once early; the
  old stub reported *no mouse* so it gave up. Implemented a real INT 33h driver
  in `dos.py` (reset→AX=FFFF/BX=2, get-pos AX=0003, set-pos/ranges 0004/0007/
  0008, `set_mouse_norm`) + mouse-state fields; the game now sets its coord box
  `[8,328,8,200]` and polls position (AX=0003) every frame. Wired live mouse
  into the real-mode viewer (`player.py`: MOUSEMOTION/BUTTON → set_mouse_norm).
  Tests: `test_int33_mouse_driver_...`. **Sound:** the game detects Adlib
  (timer probe reads 0xC0 — framework models it) and writes OPL registers for
  sound in gameplay (channel-8 operators + key-on); routed to `opl3.py` via
  `adlib_callback` → `AdlibSpeakerSink`. Set the adapter `default_audio=adlib`
  so `scripts/play.py` plays it (pure-Python OPL, no C build). No menu music
  observed (detection only) — gameplay has SFX/sound. (proven by: INT 33h +
  OPL port traces; full suite green)
- 2026-07-15 — **Gameplay palette fixed too — matches DOSBox.** The terrain
  rendered green/cyan instead of brown because the **level view uses indices
  8–15** (rock 8–11, grass 14–15) while the **panel uses 0–7**, and mode 0Dh's
  BIOS-default attribute map sends indices 8–15 → **DAC 0x10–0x17** (where the
  game loaded the orange/brown/green terrain colours), not 8–15. Identity gave
  the panel (0–7) right but the terrain wrong. Added `ATTR_MODE0DH` to
  `lemmings/render.py` (0–7 identity, 8–15 → 0x10–0x17). No per-frame palette
  reload and no attribute-register writes in gameplay, so it's a static map, not
  a raster split. Gameplay now matches the user's DOSBox reference exactly.
  (proven by: adapter decode of `gameplay_settled` vs DOSBox screenshot)
- 2026-07-15 — **GAMEPLAY RENDERS CORRECTLY — it was a stride bug, not a frame
  boundary.** The level garble was the renderer using a 40-byte line while the
  game composites the scrolling level at a **44-byte (352px) logical line width**
  (320 visible + a 32px horizontal-scroll margin), hardware-scrolled via the
  CRTC start address. The game never programs the CRTC Offset register (width is
  set through the BIOS at mode-set, unmodelled), so the stride is adapter
  knowledge. Verified by disassembling the compositor: `1010:818A`/`81C0` do
  `rep movsb` VRAM→VRAM row copies (write-mode-1 latch copies — unit-tested
  correct) at dest stride 44. The game **double-buffers** (page-flips between
  display starts 0x02C2/0x27E2), so the displayed page is always complete — the
  earlier "mid-draw / frame-boundary" theory was WRONG; any capture renders
  cleanly at stride 44. Implemented `lemmings/render.py::decode_gameplay_frame`
  (mode 0Dh, 320×200, 44-byte stride, identity DAC) + a mode dispatcher, wired
  into `scripts/play.py`. Menu (10h) + gameplay (0Dh) both render exact.
  (proven by: adapter decode of `at_flip2`, `gameplay_settled`, `cap_1`)
- 2026-07-15 — **Fixed the INT 60h crash on entering a level; the game now runs
  actual gameplay.** VGA Lemmings installs its **sound driver on the user
  vectors INT 60h and INT 61h** (via INT 21h AH=25 — IVT[60h]=1852:0182,
  IVT[61h]=2911:0000) and calls them with `mov ax,0; int 60h/61h` gated on a
  sound-enabled flag. `dos.interrupt` routed every soft interrupt through Python
  and failed loud on 60h. Fix (framework, game-agnostic): unhandled interrupts
  now **dispatch to an installed IVT handler** (push flags/cs/ip, clear IF, jump
  to the vector) and only fail loud on a null vector; removed the adapter's
  INT 61h no-op so the game's real sound-detect handler runs. Tests:
  `test_unhandled_int_dispatches_to_installed_ivt_handler`,
  `..._with_null_vector_still_fails_loud`. Continuing the user's
  `gap_snapshot_...234905` now runs past the crash into **mode 0Dh (320×200)
  scrolling gameplay** (INT 60h dispatched every frame; CPU cycling the game
  loop; display start scrolls). (proven by: gap-snapshot continue, no crash)
- 2026-07-15 — **Frame boundary FOUND, but the level view is still striped —
  points to the level-draw itself, not capture timing.** The gameplay loop
  double-buffers: it draws, waits vsync (`4112:5464`), then **page-flips by
  writing the CRTC start address** (idx 0Ch/0Dh) — ~152K instr/frame, display
  start alternating **0x02C2 / 0x27E2**. Capturing right after a flip: the
  **skill panel (bottom 40 rows) renders correctly at stride 40**, but the
  **level view (top 160 rows) is horizontal-stripe noise**. Ruled out: no
  line-compare split, no custom CRTC Offset (stride 40 is correct — the panel
  proves it), not simple mid-flip timing. A coherence scan finds no coherent
  level image at any stride/offset (only flat regions). ⇒ the scrambling is in
  the **level-compositing draw** (continuous single-buffered redraw with no
  clean boundary, OR an EGA-emulation subtlety in the level blit/scroll —
  e.g. write-mode-1 latch copies). NEXT: trace the level-draw routine
  (start from the vsync/flip site `4112:5464` and walk back to the compositor).
- 2026-07-15 — **Confirmed gameplay is unrenderable from arbitrary snapshots =
  no frame boundary yet.** The level DOES load (planes fill to ~20k bytes;
  display start scrolls to 0x27E2). But every capture lands mid-blit, and no
  line stride yields a coherent image (auto row-coherence search flat), so it is
  not a stride bug — it is mid-composite data. The game leaves the CRTC Offset
  at the mode-0Dh default (stride 40). **The proper fix is bring-up step 3–4:
  find the frame boundary and capture there.** The gameplay present/vsync loop
  is at **`4112:5464`** (0x3DA reads); snapshot right after it exits (frame
  drawn + page flipped) to get clean frames. This fixes gameplay AND the
  briefing flicker. NEXT PHASE.
- 2026-07-15 — **Gameplay render is garbled = mid-frame capture** (pitfall #9),
  not (yet) a stride bug: the snapshot was taken while the game was blitting the
  level (port log = continuous GC bit-mask draw writes). Clean gameplay frames
  need **frame-boundary capture** (snapshot at the vsync/idle point, after the
  blit + page flip). This is the next rendering task; also settles the briefing
  flicker. **Open:** frame-boundary capture for the viewer/renderer.
- 2026-07-15 — Side notes from the human's playtest: (1) the game likely isn't
  detecting the **mouse** yet (0 INT 33h calls seen; gameplay/briefing want a
  mouse — needs a mouse model or the game's own mouse path traced). (2) The
  text-mode machine-menu console output only appears **after** the process
  exits (DOS stdout is flushed late) — fine for Lemmings (we auto-skip the
  menu) but a **framework nicety** to fix for games where that menu matters.
- 2026-07-15 — **Briefing screen renders correctly with palette 2668** (blue
  text, brown marble, green icon — matches a real reference; Release Rate 50).
  It *blinks* in the viewer because the game loads TWO palettes per frame —
  `DS:2668` (the displayed one) and `DS:2638` — a **mid-frame palette split /
  transition** timed by the bit-0 scanline loop. Our single-palette-per-frame
  capture samples one at an arbitrary instant → flicker (pitfall #9/#10:
  capture palette at the frame boundary, not mid-vblank sequence). The bit-0
  timing fix (below) unblocked the hang but makes the split timing instant, so
  the "hold 2668 for the visible frame" window collapses. **Open (not a play
  blocker):** needs frame-boundary palette capture and/or scanline-paced
  present. The DAC-load routine is `1010:54C4`; its slot table at `CS:5507` is
  the mode-10h attribute map. (proven by: full-frame render with each palette;
  2668 alone matches the reference)
- 2026-07-14 — **Fixed an in-game hang (black screen after leaving the menu).**
  Leaving the menu into a level, the game spun forever at `1010:46DC` in a
  per-scan-line timing loop (`in al,3DA; test al,01; jz`) that waits on VGA
  input-status **bit 0 (Display Enable)** — it counts 60 scan lines before
  loading the level palette. `_vga_status` only ever toggled the vertical-retrace
  bit (0x08), never bit 0, so the loop never exited and the palette stayed black.
  Fixed `_vga_status` to toggle bit 0 on every read (framework, game-agnostic;
  test `test_vga_status_display_enable_bit0_toggles_so_scanline_loops_progress`,
  updated the promoted-scaffolding assertion). The game now reaches the **Level 1
  "Just dig!" briefing screen** (lemming count / save % / release rate / time /
  rating / "Press SPACE to continue"). (proven by: continuing the user's
  snapshot `snapshot_lemmings_20260714_233307` — palette loads, CPU advances)
- 2026-07-14 — **Menu renders correctly, matching a real reference screenshot.**
  Root-caused the earlier "background garbage" to two framework VGA gaps, both
  fixed (framework, game-agnostic, with focused tests; full suite green except
  2 pre-existing OPL3-vendor env failures):
  1. **EGA write-mode-0 Set/Reset + Bit Mask** (`memory.py`, `dos.py`): GC
     registers 0x00/0x01 (Set/Reset, Enable Set/Reset) and 0x08 (Bit Mask) were
     unmodelled — `_apply_gc_register` ignored them and `_ega_wb` wrote the CPU
     byte to every enabled plane identically. The game issues **28 891 bit-mask
     writes per menu frame** plus Set/Reset colour fills; without them planes
     became identical → only indices 0/15 → sparse black/white. Implemented the
     standard VGA algorithm (defaults enable=0/mask=0xFF reduce exactly to the
     old behaviour, so PRE2/Overkill are unaffected). Tests:
     `test_ega_set_reset_writes_per_plane_colour_through_bit_mask`,
     `test_ega_bit_mask_preserves_latched_bits_on_cpu_data_write`.
  2. **Mode-10h attribute palette mapping** (adapter `lemmings/render.py`):
     applied the BIOS-default table (indices 8–15 → DAC 0x38–0x3F). The game
     writes exactly 16 DAC slots — `0,1,2,3,4,5,0x14,7` + `0x38–0x3F` — i.e. the
     slots that default table references. (proven by: DAC-write trace + visual
     match to the reference)
- 2026-07-14 — **`scripts/play.py` is wired to the adapter**: boots via
  `create_lemmings_runtime` (feeds the machine-type-menu keys), and
  `decode_frame` uses the mode-10h rasterizer. Headless boot to the menu +
  render verified. (observed: `artifacts/snapshots/play_test` renders the menu)
- 2026-07-14 — **The game boots to its main menu** under the VM (Lemmings logo,
  1 PLAYER / NEW LEVEL / FX / FUN / EXIT DOS, "© MCMXCI Psygnosis Ltd"). The
  real gameplay/menu mode is **BIOS mode 10h (640×350, 16-colour EGA planar,
  double-buffered)** — set with the 0x80 "no-clear" bit. (observed: adapter
  boot + planar render of the VRAM snapshot; snapshots under
  `artifacts/snapshots/cap_*`, `drive_title`)
- 2026-07-14 — **Palette model = "16-colour planar + full VGA DAC palette"**
  (the Prehistorik-2 trick). The game loads a full 256-entry DAC palette and
  relies on the **mode-10h BIOS-default attribute mapping** (pixel indices 8–15
  → DAC slots 0x38–0x3F, not 8–15; DAC 0x38–0x3F hold real greens/grays/pink).
  The framework currently treats the attribute palette as identity for planar
  render (`dos.py` ~line 1312) and does not seed the mode-10h attribute default
  on mode-set — so a faithful Lemmings rasterizer must apply the standard
  mode-10h attribute table. (observed: `_attr_regs` empty; DAC dump of slots
  0x38–0x3F populated with distinct colours) — **candidate framework gap.**
- 2026-07-14 — Menu **foreground draws correctly**; the background carries
  scattered high-index pixels that trace to the game's own blit routine at
  `1010:988B` / `1010:98D5` (writes 0x3F across planes, write-mode 0). It is
  identical and stable on both double-buffer pages (`white_bg_ratio` 0.319 at
  10M and 25M), so it is deterministic game output, not a mid-frame capture or
  memory corruption. **Open question:** real dithered background vs an upstream
  asset-decode divergence — to be settled by the oracle loop / a real-hardware
  reference, NOT by eye. (traced via a VRAM write-watch)
- 2026-07-14 — `assets/vgalemmi.exe` is a **PKLITE-packed** real-mode MZ
  (32 749 bytes; entry `FFF0:0100`, 0 relocations, classic PKLITE stub). The
  VM runs the decompressor stub fine; no custom unpacker needed. (observed: MZ
  header + entry-byte disassembly + `create_runtime` executes it)
- 2026-07-14 — At startup the game sets **text mode 3** and prints an
  interactive **"PC Lemmings Machine Type Selection Screen"** (VGA/EGA, then a
  1–4 machine-performance list), reading keys via INT 21h AH=07h (blocking, no
  echo). The VM's default `console_input_fallback` returns ESC → game exited to
  DOS. Feeding `'1'` (VGA) + machine + RETURN through `dos.key_queue` advances
  it. (observed: interrupt trace + captured 708-char printed menu text)
- 2026-07-14 — After the menu the game reaches **video mode 0Dh** (320×200
  16-colour EGA planar) at ~1.5M instructions. This is correct for DOS
  Lemmings. (observed: BIOS video-mode byte transition in trace)
- 2026-07-14 — Missing VM services the boot path exercises:
  INT 21h **AH=1Bh** (get allocation info / media byte — game reads only the
  media descriptor byte at DS:BX), INT 21h **AH=43h** AL=00 (get file
  attributes — used to probe `adlib.dat` for Adlib sound; needs CF=file-exists),
  INT **61h** AH=01 (nonstandard; game branches on AL==0 → no-TSR path, so an
  IRET/no-op is faithful), INT 10h **AH=25h** (nonstandard; result immediately
  discarded → no-op faithful). (observed: caller disassembly of each)

## Risks / unknowns

- INT 61h and INT 10h AH=25h are nonstandard and currently modelled as no-ops
  from single-caller evidence. If a later path depends on them, revisit.
- The machine-type menu selection is fed via the DOS key queue for now; it must
  become a proper input-wait registry entry / demo before any proof is trusted.
- Title/intro rendering not yet visually confirmed (pending driver run with
  timer IRQs).
- Timer/pacing model not yet chosen; using deterministic INT 08h delivery.

## Next targets

1. Confirm the title/intro screen renders (drive with INT 08h timer IRQs) and
   capture a PNG.
2. Implement the four missing VM services cleanly in `dos_re` with focused
   tests (AH=1Bh, AH=43h first — well-defined DOS calls).
3. Wire `lemmings/runtime.py` (`create_lemmings_runtime`) with the boot-time
   menu-key feed + media-byte scratch, and adapt `scripts/play.py`.
4. Find the frame boundaries (PIT/retrace wait + present) with
   `profile_hotspots.py`; stand up the input-wait registry; record the first demo.
