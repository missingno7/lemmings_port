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

Milestone 1 (this file): the level SOURCE is the game's current viewport (the
~320px the game drew at its camera ds:0x10). We present it at host resolution
with a free camera (zoom + pan) and keep the game's HUD. This establishes the
pipeline; widescreen (a wider level source -- stitched or piece-composited) and
the lemming overlay slot in behind the same Camera without changing callers.

Pure numpy in; an RGB array out. No pygame here (the host loop presents it), so
this stays testable and host-agnostic.
"""
from __future__ import annotations

from dataclasses import dataclass

# The game's gameplay frame is 320x200: the level viewport is the top
# GAME_LEVEL_H rows, the skill panel + minimap the rest (see render.py's
# GAME_RASTER_SPLIT_Y -- the same split line, reused).
GAME_W, GAME_H = 320, 200
GAME_LEVEL_H = 160          # rows 0..159 = level view; 160..199 = the bar
CAMERA_X_ADDR = 0x10        # ds:0x10, the game's horizontal camera (RENDER_MAP)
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


def read_game_camera_x(rt) -> int:
    """The game's own horizontal camera (ds:0x10), for reflecting the game's
    scroll intent on the minimap. Ours is separate; this is advisory."""
    lin = DATA_SEG * 16 + CAMERA_X_ADDR
    return int.from_bytes(rt.cpu.mem.data[lin:lin + 2], "little")


def _level_source(rt):
    """The current level-view RGB (H x W x 3). Milestone 1: the game's own
    viewport (top GAME_LEVEL_H rows of the gameplay frame). Pluggable: a wider
    source (stitched canvas / piece composite) drops in here later."""
    import numpy as np
    from lemmings import render as game_render
    frame = np.asarray(game_render.decode_gameplay_frame(rt), dtype=np.uint8)
    return frame[:GAME_LEVEL_H, :GAME_W]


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


def view_split(out_h: int, hud: bool = True) -> tuple[int, int]:
    """(level_view_height, hud_bar_height) for an out_h-tall window. The bar
    keeps the game's proportion of the frame (rows 160..199 of 200). Shared by
    render() and the host's mouse mapping so they always agree on the boundary."""
    if not hud:
        return out_h, 0
    bar_h = max(1, round(out_h * (GAME_H - GAME_LEVEL_H) / GAME_H))
    return out_h - bar_h, bar_h


def render(rt, camera: Camera, out_w: int, out_h: int, *, hud: bool = True):
    """Compose the enhanced frame: the free-camera level view on top, the
    game's HUD bar (unscaled, aspect-preserved) on the bottom. Returns an
    out_h x out_w x 3 uint8 array."""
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
    out[:view_h] = _sample(_level_source(rt), camera, out_w, view_h)
    return out
