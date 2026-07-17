"""Enhanced native gameplay renderer -- the presentation layer.

The game logic (the CPUless sim) is untouched and byte-exact; this reads game
state and draws it with capabilities the original never had: free X/Y pan,
zoom, and FPS-invariant smoothness (render at host refresh, interpolate between
the sim's ~14.6 Hz ticks). See lemmings/native/RENDER_MAP.md for the reverse-
engineered model this consumes.

Layering (the level VIEW is ours; the bottom BAR stays the game's):

    +-------------------------------------------+
    |   LEVEL VIEW  (custom: free camera, zoom) |   <- top ~160 game rows
    +-------------------------------------------+
    |   SKILL PANEL + MINIMAP (the game's)      |   <- bottom ~40 game rows,
    +-------------------------------------------+      minimap reflects OUR camera

WIDESCREEN (live): the level SOURCE is now the WHOLE level -- the full terrain,
world-aligned, read straight from the game's off-screen VGA store (see
lemmings/native/terrain.py). The free camera roams the entire level and zooms;
lemmings overlay at their raw world (x, y) with world_origin=(0, 0); the game's
HUD bar (skill panel + minimap) is kept as a second source. present() drives a
dos_re.display.Display GPU path (wide level texture + HUD texture + marker
rects, ~constant cost with window size); render() is the equivalent CPU compose
(headless / tests).

Pure numpy for render(); present() only issues display primitives -- both stay
testable and host-agnostic (no pygame here; the host loop owns the window).
"""
from __future__ import annotations

from dataclasses import dataclass

# The game's gameplay frame is 320x200: the level viewport is the top
# GAME_LEVEL_H rows, the skill panel + minimap the rest (see render.py's
# GAME_RASTER_SPLIT_Y -- the same split line, reused).
GAME_W, GAME_H = 320, 200
GAME_LEVEL_H = 160          # rows 0..159 = level view; 160..199 = the bar
# The game's HORIZONTAL RENDER SCROLL: screen_x = world_x - [ds:0x00], proven
# byte-exact (residual 0 over 1300+ lemming samples; see RENDER_MAP.md). NOTE:
# ds:0x10 (clamped [8,0x148]) is NOT the render scroll -- it is a separate
# logical/minimap value; do not use it to project world coords.
SCROLL_X_ADDR = 0x00
DATA_SEG = 0x19B9           # the unified data+graphics segment (RENDER_MAP)


@dataclass
class Camera:
    """The enhanced free camera over the level view. In LEVEL-SOURCE pixels.

    zoom > 1 magnifies. (cx, cy) is the level-source point shown at the centre
    of the view. Clamped by the renderer to the available source so panning
    never runs off the drawn content."""
    cx: float = GAME_W / 2
    cy: float = GAME_LEVEL_H / 2
    zoom: float = 1.0

    def clamp(self, src_w: int, src_h: int, view_w: int, view_h: int) -> "Camera":
        # half the view, measured back in source pixels
        hw = (view_w / self.zoom) / 2
        hh = (view_h / self.zoom) / 2
        cx = min(max(self.cx, hw), max(hw, src_w - hw))
        cy = min(max(self.cy, hh), max(hh, src_h - hh))
        return Camera(cx, cy, self.zoom)


#: hard zoom-IN ceiling (pixels get big past this; taste, not a constraint).
MAX_ZOOM = 12.0


def min_zoom(view_h: int, src_h: int = GAME_LEVEL_H) -> float:
    """The zoom-OUT floor: the level height exactly fills the view height, so
    you never see black bands above/below the level (owner's constraint). Below
    this the level would be smaller than the view vertically."""
    return view_h / src_h


class CameraController:
    """Modern-game camera controls over the level view: scroll-wheel zoom
    toward the cursor, drag to pan, clamped to the source and the zoom floor.

    Pure math (no pygame): the host loop feeds it cursor positions / wheel /
    drag deltas in LEVEL-VIEW pixels (the top region of the window, above the
    HUD bar) and reads back a Camera to render with."""

    def __init__(self, view_w: int, view_h: int,
                 src_w: int = GAME_W, src_h: int = GAME_LEVEL_H):
        self.view_w, self.view_h = view_w, view_h
        self.src_w, self.src_h = src_w, src_h
        # start fully zoomed out (level fills the view), centred
        self.cam = Camera(src_w / 2, src_h / 2, min_zoom(view_h, src_h))
        self._settle()

    def resize(self, view_w: int, view_h: int) -> None:
        self.view_w, self.view_h = view_w, view_h
        self.cam = Camera(self.cam.cx, self.cam.cy,
                          max(self.cam.zoom, min_zoom(view_h, self.src_h)))
        self._settle()

    def set_source(self, src_w: int, src_h: int) -> None:
        """Point the controller at a new level source (e.g. a wider stitched
        canvas). Keeps the current world centre; re-applies the floor/clamp."""
        self.src_w, self.src_h = src_w, src_h
        self._settle()

    def source_at(self, sx: float, sy: float) -> tuple[float, float]:
        """The level-source coordinate under level-view pixel (sx, sy)."""
        return (self.cam.cx + (sx - self.view_w / 2) / self.cam.zoom,
                self.cam.cy + (sy - self.view_h / 2) / self.cam.zoom)

    def zoom_at(self, sx: float, sy: float, factor: float) -> None:
        """Multiply zoom by `factor`, keeping the source point under the cursor
        fixed (zoom toward the cursor, like a map app)."""
        wx, wy = self.source_at(sx, sy)
        lo = min_zoom(self.view_h, self.src_h)
        z = min(max(self.cam.zoom * factor, lo), MAX_ZOOM)
        self.cam = Camera(wx - (sx - self.view_w / 2) / z,
                          wy - (sy - self.view_h / 2) / z, z)
        self._settle()

    def pan_pixels(self, screen_dx: float, screen_dy: float) -> None:
        """Drag by (screen_dx, screen_dy) view pixels -- the content follows the
        drag (grab-and-move), so the camera moves the opposite way."""
        self.cam = Camera(self.cam.cx - screen_dx / self.cam.zoom,
                          self.cam.cy - screen_dy / self.cam.zoom, self.cam.zoom)
        self._settle()

    def _settle(self) -> None:
        self.cam = self.cam.clamp(self.src_w, self.src_h, self.view_w, self.view_h)

    def camera(self) -> Camera:
        return self.cam


def read_game_scroll_x(rt) -> int:
    """The game's horizontal render scroll (ds:0x00): the world X drawn at screen
    column 0. screen_x = world_x - this (proven byte-exact). Used to place world-
    space entities (lemmings) on the game's viewport source."""
    lin = DATA_SEG * 16 + SCROLL_X_ADDR
    return int.from_bytes(rt.cpu.mem.data[lin:lin + 2], "little")


# back-compat alias (the old name read the wrong global; keep callers working)
read_game_camera_x = read_game_scroll_x


def _level_source(rt):
    """The level-view RGB (H x W x 3), WORLD-ALIGNED: column x == world x. Reads
    the full level's terrain from the game's off-screen VGA store (lemmings/
    native/terrain.py -- see RENDER_MAP.md "Terrain store"). Because the source
    is world-aligned, lemmings overlay at their raw (x, y) with world_origin=0
    and the free camera roams the whole level -- true widescreen."""
    from lemmings.native import terrain
    return terrain.wide_terrain(rt)


def _hud_source(rt):
    """The game's skill panel + minimap (bottom rows), drawn by the game."""
    import numpy as np
    from lemmings import render as game_render
    frame = np.asarray(game_render.decode_gameplay_frame(rt), dtype=np.uint8)
    return frame[GAME_LEVEL_H:, :GAME_W]


def _sample(src, camera: Camera, view_w: int, view_h: int):
    """Nearest-neighbour resample of `src` for `camera` into a view_w x view_h
    RGB array. Nearest keeps the crisp pixel-art look when zoomed in."""
    import numpy as np
    src_h, src_w = src.shape[:2]
    cam = camera.clamp(src_w, src_h, view_w, view_h)
    # source coordinate for each view pixel
    xs = cam.cx + (np.arange(view_w) - view_w / 2) / cam.zoom
    ys = cam.cy + (np.arange(view_h) - view_h / 2) / cam.zoom
    xi = np.clip(xs.astype(np.int32), 0, src_w - 1)
    yi = np.clip(ys.astype(np.int32), 0, src_h - 1)
    return src[yi][:, xi]


def world_to_view(camera: Camera, wx: float, wy: float,
                  view_w: int, view_h: int) -> tuple[float, float]:
    """Map a level-source (world) point to level-VIEW pixels under `camera` --
    the inverse of _sample's per-pixel mapping. Used to place entity overlays
    (lemmings) on the free-camera view."""
    return ((wx - camera.cx) * camera.zoom + view_w / 2,
            (wy - camera.cy) * camera.zoom + view_h / 2)


# action -> marker colour (RGB); dim default for unknown actions
_ACT_COLOR = {9: (0, 255, 0), 4: (255, 220, 0)}   # walker green, faller amber


def draw_lemmings(view, camera: Camera, lemmings, *, radius: int = 0,
                  world_origin: tuple[int, int] = (0, 0)):
    """Stamp a marker per lemming onto an already-rendered level VIEW (in place).

    `lemmings` is any iterable of objects with .x/.y (world pixels) and .action
    (from lemming_state.read_lemmings). Markers are placed through the same
    camera as the level, so they track pan/zoom exactly. This is the entity
    layer the game's baked-in viewport can't give us on a wide/composited source.

    world_origin: the level-source's world origin. For the Milestone-1 viewport
    source it is (game_camera_x, 0) -- the source only covers the 320px the game
    scrolled to, so lemmings are placed at (x - origin_x, y - origin_y). For a
    world-aligned wide source it stays (0, 0).

    radius 0 => auto (scale a little with zoom, min 1px). Returns `view`."""
    import numpy as np
    vh, vw = view.shape[:2]
    ox, oy = world_origin
    if radius <= 0:
        radius = max(1, int(round(camera.zoom / 2)))
    for lem in lemmings:
        sx, sy = world_to_view(camera, lem.x - ox, lem.y - oy, vw, vh)
        xi, yi = int(round(sx)), int(round(sy))
        if xi < -radius or xi > vw + radius or yi < -radius or yi > vh + radius:
            continue
        color = _ACT_COLOR.get(getattr(lem, "action", None), (255, 0, 0))
        x0, x1 = max(0, xi - radius), min(vw, xi + radius + 1)
        y0, y1 = max(0, yi - radius), min(vh, yi + radius + 1)
        if x1 > x0 and y1 > y0:
            view[y0:y1, x0:x1] = color
    return view


def view_split(out_h: int, hud: bool = True) -> tuple[int, int]:
    """(level_view_height, hud_bar_height) for an out_h-tall window. The bar
    keeps the game's proportion of the frame (rows 160..199 of 200). Shared by
    render() and the host's mouse mapping so they always agree on the boundary."""
    if not hud:
        return out_h, 0
    bar_h = max(1, round(out_h * (GAME_H - GAME_LEVEL_H) / GAME_H))
    return out_h - bar_h, bar_h


@dataclass
class Quad:
    """A GPU-scaled draw: sample `src` (native source pixels x,y,w,h) and scale
    it to `dst` (window pixels x,y,w,h). The GPU does the scaling."""
    src: tuple
    dst: tuple


def scene_plan(camera: Camera, out_w: int, out_h: int, *, hud: bool = True,
               lemmings=None, world_origin: tuple[int, int] = (0, 0),
               src_w: int = GAME_W, src_h: int = GAME_LEVEL_H):
    """Pure geometry for the GPU present: given the camera and window size, return
    (quads, markers, view_h) with NO pixel work.

    quads: the level view (a sub-rect of the source scaled to the top region) and
    the HUD bar (source rows 160..199 scaled to the bottom bar). markers: filled
    window-space rects (dst_rect, rgb) for lemmings, clipped to the level view.
    The GPU consumes these; the CPU never touches a window-sized buffer."""
    view_h, bar_h = view_split(out_h, hud)
    cam = camera.clamp(src_w, src_h, out_w, view_h)
    # the source region the level view samples (camera window, in source pixels)
    ww = out_w / cam.zoom
    hh = view_h / cam.zoom
    sx0 = cam.cx - ww / 2
    sy0 = cam.cy - hh / 2
    quads = [Quad((int(round(sx0)), int(round(sy0)),
                   max(1, int(round(ww))), max(1, int(round(hh)))),
                  (0, 0, out_w, view_h))]
    if hud:
        quads.append(Quad((0, GAME_LEVEL_H, src_w, GAME_H - GAME_LEVEL_H),
                          (0, view_h, out_w, bar_h)))
    markers = []
    if lemmings:
        ox, oy = world_origin
        r = max(1, int(round(cam.zoom / 2)))
        for lem in lemmings:
            vx, vy = world_to_view(cam, lem.x - ox, lem.y - oy, out_w, view_h)
            xi, yi = int(round(vx)), int(round(vy))
            if -r <= xi <= out_w + r and -r <= yi <= view_h + r:
                color = _ACT_COLOR.get(getattr(lem, "action", None), (255, 0, 0))
                x0 = max(0, xi - r)
                y0 = max(0, yi - r)
                w = min(out_w, xi + r + 1) - x0
                h = min(view_h, yi + r + 1) - y0
                if w > 0 and h > 0:
                    markers.append(((x0, y0, w, h), color))
    return quads, markers, view_h


def _level_and_markers(rt, lemmings, sprites: bool):
    """The level source to draw + which lemmings still need markers. With
    `sprites`, the game's real sprites/objects are composited onto a copy of the
    wide terrain for the viewport region, and only lemmings OUTSIDE that region
    keep a marker (in-view ones are now real sprites)."""
    level = _level_source(rt)                       # cached wide terrain (read-only)
    if not sprites:
        return level, lemmings
    from lemmings.native import sprites as _sprites
    level = level.copy()
    _sprites.composite_onto(level, rt)              # real sprites/objects in view
    if lemmings:
        # In-view lemmings are now real sprites; keep markers only for off-view
        # ones. (A full-level sprite atlas for off-view lemmings is WIP -- see
        # sprites.py capture_atlas/draw_atlas_lemmings and RENDER_MAP.md; the
        # capture needs cleaner isolation before it can be enabled here.)
        scroll = read_game_scroll_x(rt)
        lemmings = [lem for lem in lemmings
                    if not (scroll <= lem.x < scroll + GAME_W)]
    return level, lemmings


def present(display, rt, camera: Camera, out_w: int, out_h: int, *,
            hud: bool = True, lemmings=None, sprites: bool = True) -> None:
    """GPU present of the WIDESCREEN enhanced frame: the whole level's terrain
    (world-aligned, from the off-screen VGA store) with the game's REAL sprites +
    objects composited into the viewport region, as one texture the GPU scales to
    the free-camera view; the game's HUD bar as a second texture; and markers for
    any lemmings outside the game's viewport. Present cost is ~constant with
    window size (no CPU window-resample). `display` is a dos_re.display.Display
    (or any object exposing upload_frame/clear/draw_textured/fill_rect)."""
    import numpy as np
    from lemmings import render as game_render
    level, lemmings = _level_and_markers(rt, lemmings, sprites)
    src_h, src_w = level.shape[:2]
    display.upload_frame(level, key="level")
    display.clear()
    quads, markers, _ = scene_plan(camera, out_w, out_h, hud=hud,
                                   lemmings=lemmings, world_origin=(0, 0),
                                   src_w=src_w, src_h=src_h)
    display.draw_textured(quads[0].src, quads[0].dst, key="level")
    if hud:
        frame = np.asarray(game_render.decode_gameplay_frame(rt), dtype=np.uint8)
        display.upload_frame(frame[GAME_LEVEL_H:GAME_H, :GAME_W], key="hud")
        display.draw_textured((0, 0, GAME_W, GAME_H - GAME_LEVEL_H),
                              quads[1].dst, key="hud")
    for rect, color in markers:
        display.fill_rect(rect, color)


def render(rt, camera: Camera, out_w: int, out_h: int, *, hud: bool = True,
           lemmings=None, sprites: bool = True):
    """CPU equivalent of present(): the wide world-aligned level (with the game's
    real sprites/objects composited in for the viewport region when `sprites`) on
    top, the game's HUD bar on the bottom. Returns an out_h x out_w x 3 array.

    lemmings: optional iterable from lemming_state.read_lemmings; those outside
    the game's viewport are drawn as markers (in-view ones are real sprites)."""
    import numpy as np
    out = np.zeros((out_h, out_w, 3), dtype=np.uint8)
    view_h, bar_h = view_split(out_h, hud)
    if hud:
        hud_src = _hud_source(rt)
        # scale the bar to full width, nearest-neighbour
        bh, bw = hud_src.shape[:2]
        by = np.clip((np.arange(bar_h) * bh / bar_h).astype(np.int32), 0, bh - 1)
        bx = np.clip((np.arange(out_w) * bw / out_w).astype(np.int32), 0, bw - 1)
        out[view_h:] = hud_src[by][:, bx]
    level_src, markers = _level_and_markers(rt, lemmings, sprites)
    src_h, src_w = level_src.shape[:2]
    cam = camera.clamp(src_w, src_h, out_w, view_h)
    level = _sample(level_src, cam, out_w, view_h)
    if markers is not None:
        # World-aligned source: lemmings sit at their raw (x, y), no scroll term.
        draw_lemmings(level, cam, markers, world_origin=(0, 0))
    out[:view_h] = level
    return out
