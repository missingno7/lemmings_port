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


# --- full-level sprite ATLAS (WIP -- not yet wired into the renderer) ---------
# Off-viewport lemmings have no game-drawn sprite, so we build an atlas keyed by
# (action, frame, facing) from the in-view sprites we CAN see (cropped from the
# diff layer around each isolated lemming), then stamp those sprites for off-view
# lemmings -- learn-as-you-play, exact game pixels, no 8822 format decode. Box
# from the foot anchor (measured): x-11..x+10, y-15..y+2 -> 24x18 with margin.
#
# KNOWN ISSUE (why it is not enabled): capture yields near-empty crops on some
# levels -- the diff mask around a lemming picks up terrain-edge noise instead of
# the body (e.g. builders/diggers embedded in terrain). Needs cleaner isolation /
# a body-presence check, OR the deeper route: decode the 8822 mask-blit and read
# the sprite bank (seg 0x2E78) directly. render() keeps markers for off-view
# lemmings until this is fixed.
SPR_L, SPR_R = 12, 12
SPR_UP, SPR_DN = 16, 3
SPR_W, SPR_H = SPR_L + SPR_R, SPR_UP + SPR_DN

#: (action, frame, facing) -> (rgb[H,W,3] uint8, mask[H,W] bool). Persists across
#: frames within a session so the atlas fills as lemmings walk through view.
_atlas: dict = {}


def atlas_reset():
    _atlas.clear()


def _key(lem):
    facing = 1 if lem.dx >= 0x8000 else 0          # 1 = facing left (dx < 0)
    return (lem.action, lem.frame, facing)


def _anchor_box(ax, ay):
    return ay - SPR_UP, ay + SPR_DN, ax - SPR_L, ax + SPR_R


def capture_atlas(rt, lemmings):
    """Crop each ISOLATED, fully in-view lemming's sprite from the diff layer and
    store it under (action, frame, facing) if new. Cheap; call each frame."""
    import numpy as np
    from lemmings.native.render import read_game_scroll_x
    lemmings = [l for l in lemmings if l.x > 0]
    if not lemmings:
        return
    vp, mask, x0 = visible_sprite_layer(rt)
    H, W = mask.shape
    for lem in lemmings:
        sx = lem.x - x0
        if not (SPR_L <= sx < W - SPR_R):
            continue                                # not fully in the viewport
        if any(o is not lem and abs(o.x - lem.x) < SPR_W and abs(o.y - lem.y) < SPR_H
               for o in lemmings):
            continue                                # not isolated -> would contaminate
        key = _key(lem)
        if key in _atlas:
            continue
        r0, r1, c0, c1 = _anchor_box(sx, lem.y)
        if r0 < 0 or r1 > H or c0 < 0 or c1 > W:
            continue
        m = mask[r0:r1, c0:c1]
        if m.sum() < 8:                             # nothing drawn (blank) -> skip
            continue
        _atlas[key] = (vp[r0:r1, c0:c1].copy(), m.copy())


def draw_atlas_lemmings(canvas, lemmings, rt):
    """Stamp atlas sprites for lemmings OUTSIDE the game viewport onto the world-
    aligned `canvas` (in-view ones are already real via composite_onto). Returns
    the lemmings still undrawn (their (action,frame,facing) not yet in the atlas)
    so the caller can mark them."""
    from lemmings.native.render import read_game_scroll_x
    scroll = read_game_scroll_x(rt)
    CH, CW = canvas.shape[:2]
    undrawn = []
    for lem in lemmings:
        if scroll <= lem.x < scroll + GAME_W:
            continue                                # in view -> real sprite already
        spr = _atlas.get(_key(lem))
        if spr is None:
            undrawn.append(lem)
            continue
        rgb, m = spr
        r0, _, c0, _ = _anchor_box(lem.x, lem.y)    # world coords on the canvas
        H, W = m.shape
        cr0, cr1 = max(0, r0), min(CH, r0 + H)
        cc0, cc1 = max(0, c0), min(CW, c0 + W)
        if cr1 <= cr0 or cc1 <= cc0:
            continue
        sr, sc = cr0 - r0, cc0 - c0
        mm = m[sr:sr + (cr1 - cr0), sc:sc + (cc1 - cc0)]
        pp = rgb[sr:sr + (cr1 - cr0), sc:sc + (cc1 - cc0)]
        canvas[cr0:cr1, cc0:cc1][mm] = pp[mm]
    return undrawn
