"""Real sprites + objects for the current viewport, by DIFFERENCE -- a byte-exact
reuse of the game's own rendering with zero sprite-format decode.

We have two things that share the same pixels except for the moving layer:
  - the live viewport (lemmings.render.decode_gameplay_frame) = terrain + lemmings
    + interactive objects, drawn by the game at its scroll, and
  - the clean wide terrain (lemmings.native.terrain.wide_terrain) = terrain only,
    world-aligned.
Where the viewport differs from the terrain at the same world columns, that pixel
is a drawn sprite/object. So the difference IS the sprite+object layer, exactly as
the game rendered it (right palette, right mask, right animation frame) -- for the
region the game currently has scrolled into view.

This covers the game's ~320px viewport only (the game draws no further); lemmings
outside it fall back to the array markers. A full-level sprite atlas (decode the
8822 mask-blit + draw every lemming from the array) is the deeper follow-up; this
gives correct sprites in the active region now. See RENDER_MAP.md "Lemming
sprites".
"""
from __future__ import annotations

GAME_W = 320
GAME_LEVEL_H = 160


def visible_sprite_layer(rt):
    """(rgb, mask, world_x0): the viewport's level RGB, a bool mask where it
    differs from the clean terrain (the drawn sprites/objects), and the world
    column of its left edge (the game scroll). Reuse of decode_gameplay_frame +
    wide_terrain; no per-sprite format knowledge."""
    import numpy as np
    from lemmings import render as gr
    from lemmings.native import terrain as tr
    from lemmings.native.render import read_game_scroll_x
    vp = np.asarray(gr.decode_gameplay_frame(rt), np.uint8)[:GAME_LEVEL_H, :GAME_W]
    terr = tr.wide_terrain(rt)                       # cached, read-only
    x0 = read_game_scroll_x(rt)
    w = min(vp.shape[1], terr.shape[1] - x0)
    if w <= 0:
        return vp, np.zeros(vp.shape[:2], bool), x0
    mask = np.zeros(vp.shape[:2], bool)
    mask[:, :w] = np.any(vp[:, :w] != terr[:, x0:x0 + w], axis=2)
    return vp, mask, x0


def composite_onto(canvas, rt):
    """Overlay the visible sprites/objects onto a world-aligned `canvas`
    (level_w x H x 3) at the game scroll. Mutates and returns `canvas` -- pass a
    writable array (NOT the cached wide_terrain)."""
    vp, mask, x0 = visible_sprite_layer(rt)
    w = min(vp.shape[1], canvas.shape[1] - x0)
    if w <= 0:
        return canvas
    region = canvas[:, x0:x0 + w]
    m = mask[:, :w]
    region[m] = vp[:, :w][m]
    return canvas
