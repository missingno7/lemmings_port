"""Wide full-level terrain source, read from the game's off-screen VGA store.

The game keeps the ENTIRE level's terrain planar in off-screen VGA memory at
0xA000:0x4A40 (1664x160, four bit-planes). Its compositor (func_1010_80fd) uses
a VGA write-mode-1 latch copy to blit scroll-indexed slices of that store into
the visible area every frame. Instead of re-implementing any of that, we REUSE
the game's own planar decoder (lemmings.render) pointed at the store, and read
the whole level at once -- the foundation for a widescreen free-camera view.

The store is the LIVE terrain, so destruction (dig / bash / mine / build) shows
up automatically -- no need to model the edits. Coordinates are WORLD-aligned:
column x in the returned image == world x, so lemmings (lemming_state) overlay at
their raw (x, y) with no scroll term.

See lemmings/native/RENDER_MAP.md "Terrain store" for the reverse-engineering
(compositor 80fd -> off-screen store -> stride 208 nailed by zero-shear).
"""
from __future__ import annotations

TERRAIN_START = 0x4A40      # off-screen VGA offset of the full-level terrain
TERRAIN_STRIDE = 208        # bytes per row -> 1664 px wide (the store's width)
TERRAIN_H = 160             # level playfield height (never scrolls vertically)
TERRAIN_W = TERRAIN_STRIDE * 8


#: single-slot decode cache. The terrain store only changes when terrain is
#: destroyed/built (digging etc.) -- every other frame it is identical -- so we
#: fingerprint the decoded plane region + the 16-colour palette and reuse the RGB
#: when nothing changed. The returned array is READ-ONLY to callers (present
#: uploads it, render samples it); do not mutate it in place.
_cache = {"fp": None, "rgb": None}

#: bytes of each plane actually consumed by the decode (rows*stride)
_DECODED = TERRAIN_H * TERRAIN_STRIDE


def _fingerprint(planes, pal16):
    """Cheap, change-sensitive fingerprint of the terrain store + palette."""
    import numpy as np
    fp = int(pal16.sum()) & 0xFFFFFFFFFFFFFFFF
    n = (_DECODED // 8) * 8
    for p in planes:
        seg = p[TERRAIN_START:TERRAIN_START + n]
        fp ^= int(np.bitwise_xor.reduce(seg.view(np.uint64)))
        fp = (fp * 1000003) & 0xFFFFFFFFFFFFFFFF
    return fp


def wide_terrain(rt):
    """The whole level's terrain as an (H, W, 3) uint8 RGB array, world-aligned
    (column x == world x). Pure read of the live off-screen VGA terrain store,
    decoded with the game's own mode-0Dh planar decoder + palette. Cached: an
    unchanged store (no digging this frame) returns the previous decode."""
    import numpy as np
    from lemmings import render as gr
    mem = rt.cpu.mem
    planes = gr._planes(mem)
    pal = gr._palette(rt.dos)
    pal16 = np.asarray([pal[gr.ATTR_MODE0DH[i]] for i in range(16)], dtype=np.uint8)
    fp = _fingerprint(planes, pal16)
    if _cache["fp"] == fp and _cache["rgb"] is not None:
        return _cache["rgb"]
    idx = gr._decode_indices(mem, planes, TERRAIN_W, TERRAIN_H,
                             TERRAIN_STRIDE, TERRAIN_STRIDE, TERRAIN_START)
    rgb = pal16[idx]
    _cache["fp"], _cache["rgb"] = fp, rgb
    return rgb
