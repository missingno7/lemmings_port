"""Lemmings frame decoders — the game-specific rasterizers for its video modes.

The framework's default decoder covers VGA mode 13h and a *fixed 320-wide*
320x200 EGA/VGA planar path.  VGA Lemmings uses two different planar layouts:

* **Front-end (menu / level briefing): BIOS mode 10h, 640x350, 16 colours.**
  It relies on the mode-10h BIOS-default attribute-controller palette — the
  4-bit planar pixel maps through the attribute registers to a DAC slot, and
  for mode 10h indices 8..15 map to DAC 0x38..0x3F (not 8..15).  The game loads
  its colours into exactly those slots, so a faithful render must apply the
  mapping (see ``ATTR_MODE10H``).

* **Gameplay: BIOS mode 0Dh, 320x200, 16 colours, but a 44-byte (352px)
  logical line width.**  The game composites the scrolling level into a buffer
  32px wider than the screen (320 visible + a 32px horizontal-scroll margin)
  and hardware-scrolls it via the CRTC start address.  It never programs the
  CRTC Offset register over ports (the width is established through the BIOS at
  mode-set, which the emulator does not model), so the stride is game knowledge
  here.  Rendering at the framework's default 40-byte stride drifts every row
  and shreds the picture; at 44 bytes the level, panel and status bar are exact.
  Gameplay uses the DAC palette directly (identity attribute map).

(The per-plane pixel data itself is only correct once the EGA Set/Reset +
Bit Mask + write-mode-1 latch copies are modelled — see dos_re/memory.py.)
"""
from __future__ import annotations

# --- front-end: mode 10h, 640x350 -------------------------------------------
MENU_WIDTH, MENU_HEIGHT = 640, 350
MENU_ROW_BYTES = MENU_WIDTH // 8  # 80
ATTR_MODE10H = (0x00, 0x01, 0x02, 0x03, 0x04, 0x05, 0x14, 0x07,
                0x38, 0x39, 0x3A, 0x3B, 0x3C, 0x3D, 0x3E, 0x3F)

# --- gameplay: mode 0Dh, 320x200 visible, 44-byte (352px) logical line -------
GAME_WIDTH, GAME_HEIGHT = 320, 200
GAME_VISIBLE_BYTES = GAME_WIDTH // 8   # 40 bytes shown per row
GAME_ROW_STRIDE = 44                   # observed logical line width (352px)
# Mode-0Dh BIOS-default attribute-controller palette: indices 0..7 are identity
# (the skill panel), 8..15 map to DAC slots 0x10..0x17 (the level terrain — rock
# in 8..11, grass in 14..15).  The game loads its terrain colours into 0x10..0x17
# and never touches the attribute registers, so this default is what selects them.
ATTR_MODE0DH = (0x00, 0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07,
                0x10, 0x11, 0x12, 0x13, 0x14, 0x15, 0x16, 0x17)

#: RASTER SPLIT, gameplay (evidence, 2026-07-17, machine-type-2 demo): each
#: tick the game loads DAC 16..23 with the CONTROL-BAR palette purely by code
#: timing (no raster wait precedes the write), then syncs to the retrace and
#: reloads 0..7 + 16..23 with the LEVEL palette -- attributes 8..15 mean
#: different colors in the level area vs the panel.  The device journal +
#: classifier (dos_re.palette_effects) recover the two palette states and
#: the ORDER generically, but a code-timed write carries no scan line
#: (band line None), so the split row is a PORT FACT: the level viewport is
#: 160 rows, the skill panel starts at y=160.
#:
#: The briefing screen's split needs NO port fact: the game positions its
#: dark text palette by counting 60 display-enable cycles (cx=3Ch at
#: 1010:46D4), which the journal captures as a ~120-read run -> line 60.
GAME_RASTER_SPLIT_Y = 160

#: Rows per counted scan line: mode 10h displays 350 distinct lines (1:1);
#: mode 0Dh is double-scanned on VGA (400 scan lines for 200 rows), so a
#: counted line maps to half a row.
_LINES_PER_ROW = {0x10: 1.0, 0x0D: 2.0}
_warned_unresolved = set()


def _band_rows(rt, height):
    """The classified palette plan as render bands: [(start_row, {dac updates})].

    Always starts with (0, base updates).  A band the evidence cannot place
    (line None) is resolved by port fact where one exists; otherwise it is
    dropped VISIBLY (one ASCII notice per video mode) rather than guessed."""
    plan_fn = getattr(rt.dos, "palette_plan", None)
    if plan_fn is None:
        return [(0, {})]
    plan = plan_fn()
    mode = rt.dos.video_mode & 0x7F
    if plan["kind"] == "static":
        return [(0, plan["base"])]
    if plan["kind"] == "unresolved":
        if ("unresolved", mode) not in _warned_unresolved:
            _warned_unresolved.add(("unresolved", mode))
            print("render: palette effect UNRESOLVED in mode %02X -- rendering "
                  "frame-top palette only; evidence: %s" % (mode, plan["evidence"]))
        return [(0, plan["base"])]
    rows = [(0, plan["base"])]
    for band in plan["bands"]:
        line = band["line"]
        if line is None:
            if mode == 0x0D:
                row = GAME_RASTER_SPLIT_Y      # the port fact
            else:
                if mode not in _warned_unresolved:
                    _warned_unresolved.add(mode)
                    print("render: unplaceable palette band in mode %02X "
                          "(no port fact) -- dropped; evidence: %s"
                          % (mode, plan["evidence"]))
                continue
        else:
            row = int(line / _LINES_PER_ROW.get(mode, 1.0))
        if 0 < row < height:
            rows.append((row, band["values"]))
    return rows


def _planes(mem):
    from dos_re.memory import EGA_APERTURE, EGA_PLANE_STRIDE
    import numpy as np
    return [np.frombuffer(mem.data, np.uint8, count=0x10000,
                          offset=EGA_APERTURE + p * EGA_PLANE_STRIDE) for p in range(4)]


def _palette(dos):
    import numpy as np
    dac = list(getattr(dos, "vga_palette", ()) or ())
    while len(dac) < 256:
        i = len(dac); dac.append((i, i, i))
    return np.asarray(dac[:256], dtype=np.uint8)


def _decode_indices(mem, planes, width, height, visible_bytes, stride, start):
    """The frame as ATTRIBUTE INDICES (H, W) -- the expensive half: four plane
    gathers and a bit unpack.  Kept separate from the palette lookup because a
    banded frame needs these ONCE and the palettes many times."""
    import numpy as np
    offs = (start + np.arange(height)[:, None] * stride
            + np.arange(visible_bytes)[None, :]) & 0xFFFF          # (H, visible_bytes)
    idx = np.zeros((height, visible_bytes, 8), dtype=np.uint8)
    for p in range(4):
        bits = np.unpackbits(planes[p][offs].reshape(height, visible_bytes, 1), axis=2)
        idx |= bits << p
    return idx.reshape(height, width)


def _decode(mem, planes, palette16, width, height, visible_bytes, stride, start):
    return palette16[_decode_indices(mem, planes, width, height, visible_bytes,
                                     stride, start)]


def _decode_banded(rt, attr_map, width, height, visible_bytes, stride):
    """Decode a planar frame, composing the classified palette bands: the
    original hardware technique (mid-frame DAC rewrites) becomes a native
    per-band RGB composition.  Band palettes overlay CUMULATIVELY in raster
    order -- exactly as the DAC state evolved while the frame displayed.

    The pixels are decoded ONCE and each row painted ONCE.  Bands differ only
    in their palette, and the planar decode does not depend on the palette at
    all -- so the first cut of this re-decoded the whole frame per band and
    threw away everything above the split, doing the expensive half twice on
    every split screen (measured 2x the render cost of a plain frame)."""
    import numpy as np
    mem = rt.cpu.mem
    dac = _palette(rt.dos)
    start = mem.ega_display_start & 0xFFFF
    idx = _decode_indices(mem, _planes(mem), width, height, visible_bytes,
                          stride, start)
    bands = []                       # [(first_row, effective 16-entry palette)]
    cur = dac.copy()
    for row, updates in _band_rows(rt, height):
        for i, rgb in updates.items():
            if i < 256:
                cur[i] = rgb
        eff = np.asarray([cur[attr_map[i]] for i in range(16)], dtype=np.uint8)
        if bands and bands[-1][0] == row:
            bands[-1] = (row, eff)   # same row twice: the later state wins
        else:
            bands.append((row, eff))
    if not bands:                    # no plan at all (a resumed snapshot)
        eff = np.asarray([dac[attr_map[i]] for i in range(16)], dtype=np.uint8)
        return eff[idx]
    frame = np.empty((height, width, 3), dtype=np.uint8)
    if bands[0][0] > 0:              # rows above the first band: the live palette
        eff0 = np.asarray([dac[attr_map[i]] for i in range(16)], dtype=np.uint8)
        frame[:bands[0][0]] = eff0[idx[:bands[0][0]]]
    for n, (row, eff) in enumerate(bands):
        end = bands[n + 1][0] if n + 1 < len(bands) else height
        if end > row:
            frame[row:end] = eff[idx[row:end]]
    return frame


def decode_menu_frame(rt):
    """Mode 10h (640x350) front-end screen, VGA palette via the attribute map.

    The level-briefing screen renders as a two-band raster split (bright logo
    palette rows 0..59, dark text palette from row 60), recovered entirely
    from journal evidence -- see _band_rows."""
    return _decode_banded(rt, ATTR_MODE10H, MENU_WIDTH, MENU_HEIGHT,
                          MENU_ROW_BYTES, MENU_ROW_BYTES)


def decode_gameplay_frame(rt):
    """Mode 0Dh (320x200) gameplay: 44-byte logical line, mode-0Dh attribute map.

    Composes the mid-frame palette split: the level area (rows < 160) uses the
    frame-top (level) palette, the skill panel (rows >= 160) the code-timed
    control-bar palette (band line None -> port fact GAME_RASTER_SPLIT_Y).
    With no journal yet (a resumed snapshot's first frame, or a screen without
    the discipline) this is the plain single-palette render."""
    return _decode_banded(rt, ATTR_MODE0DH, GAME_WIDTH, GAME_HEIGHT,
                          GAME_VISIBLE_BYTES, GAME_ROW_STRIDE)


def decode_frame(rt):
    """Dispatch to the right rasterizer for the current video mode."""
    mode = rt.dos.video_mode & 0x7F
    if mode == 0x10:
        return decode_menu_frame(rt)
    if mode == 0x0D:
        return decode_gameplay_frame(rt)
    # Fall back to the framework default for anything else — that includes the
    # boot "Machine Type Selection" screen (BIOS text mode 3), which the
    # framework renders via dos_re.textmode, and plain mode 13h.
    #
    # From the LEAF (dos_re.framebuffer), never from dos_re.player: the viewer
    # imports the interpreter at module level, so reaching the decoder through
    # it gave the standalone CPUless runtime a live import path to the VM --
    # through its own renderer, invisible to the wall lint (a function-local
    # import below the roots) and unloadable in a release (which ships no CPU).
    from dos_re.framebuffer import decode_frame_default
    return decode_frame_default(rt)
