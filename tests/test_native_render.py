"""The enhanced native renderer (lemmings/native/render.py): pure camera/compose
math, tested without a game runtime via a stub that yields a known frame."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dos_re"))

np = pytest.importorskip("numpy")

from lemmings.native import render as nr  # noqa: E402


def _sample(camera, view_w, view_h, src_w=320, src_h=160):
    # a source where each pixel encodes its (x, y) so we can check mapping
    src = np.zeros((src_h, src_w, 3), np.uint8)
    src[:, :, 0] = np.arange(src_w)[None, :] % 256
    src[:, :, 1] = np.arange(src_h)[:, None] % 256
    return nr._sample(src, camera, view_w, view_h), src


def test_native_1x_maps_source_center_to_view_center():
    view, src = _sample(nr.Camera(cx=160, cy=80, zoom=1.0), 320, 160)
    assert view.shape == (160, 320, 3)
    # centre view pixel samples near source (160, 80)
    r, g, _ = view[80, 160]
    assert abs(int(r) - 160) <= 1 and abs(int(g) - 80) <= 1


def test_zoom_magnifies_fewer_source_pixels_span_the_view():
    v1, _ = _sample(nr.Camera(cx=160, cy=80, zoom=1.0), 320, 160)
    v2, _ = _sample(nr.Camera(cx=160, cy=80, zoom=2.0), 320, 160)
    # at 2x, the left edge samples a source x closer to the centre than at 1x
    assert v2[80, 0, 0] > v1[80, 0, 0]         # 80 vs 0 source-x
    assert v2[80, 0, 0] == pytest.approx(80, abs=2)


def test_camera_clamps_so_panning_never_leaves_the_source():
    # pan far left at 1x: the view cannot show negative source x
    cam = nr.Camera(cx=-500, cy=80, zoom=1.0).clamp(320, 160, 320, 160)
    assert cam.cx == 160                        # clamped to keep the 320 view in-bounds
    cam = nr.Camera(cx=99999, cy=80, zoom=1.0).clamp(320, 160, 320, 160)
    assert cam.cx == 160


def test_zoomed_in_camera_can_pan_within_bounds():
    cam = nr.Camera(cx=40, cy=80, zoom=4.0).clamp(320, 160, 320, 160)
    # at 4x the view spans 80 source px; centre can be as low as 40
    assert cam.cx == pytest.approx(40, abs=1)


# ---- the modern-game camera controls (scroll-zoom, drag, floor) ------------

def test_zoom_at_keeps_the_cursor_world_point_fixed():
    c = nr.CameraController(960, 600)          # level view region
    cursor = (700, 180)
    before = c.source_at(*cursor)
    c.zoom_at(*cursor, 1.5)                     # scroll-zoom in toward cursor
    after = c.source_at(*cursor)
    assert after[0] == pytest.approx(before[0], abs=0.5)
    assert after[1] == pytest.approx(before[1], abs=0.5)


def test_zoom_out_floor_is_the_level_height():
    c = nr.CameraController(960, 600)
    floor = nr.min_zoom(600)                    # 600/160 = 3.75
    for _ in range(20):
        c.zoom_at(480, 300, 0.5)               # keep zooming out
    assert c.camera().zoom == pytest.approx(floor, abs=1e-6)
    # at the floor the whole level height is visible, no black bands
    assert c.camera().zoom * nr.GAME_LEVEL_H >= 600 - 1


def test_zoom_in_ceiling():
    c = nr.CameraController(960, 600)
    for _ in range(40):
        c.zoom_at(480, 300, 1.5)
    assert c.camera().zoom == pytest.approx(nr.MAX_ZOOM, abs=1e-6)


def test_drag_pan_moves_content_and_clamps():
    c = nr.CameraController(960, 600)
    c.zoom_at(480, 300, 3.0)                    # zoom in so there is room to pan
    x0 = c.camera().cx
    c.pan_pixels(-200, 0)                       # drag left -> camera moves right
    assert c.camera().cx > x0
    # pan far right: cannot leave the source
    for _ in range(50):
        c.pan_pixels(-500, 0)
    hw = (960 / c.camera().zoom) / 2
    assert c.camera().cx <= nr.GAME_W - hw + 1


# ---- the GPU present plan (pure geometry, no pixels) -----------------------

def test_scene_plan_1x_level_quad_covers_the_source_and_view():
    quads, markers, view_h = nr.scene_plan(nr.Camera(160, 80, 1.0), 320, 200)
    level = quads[0]
    # level dst is the top region (full width, view height)
    assert level.dst == (0, 0, 320, view_h)
    # at 1x the sampled source region is ~the whole 320-wide source
    assert level.src[2] == pytest.approx(320, abs=1)
    # a HUD quad exists and samples the bottom source rows (160..199)
    assert len(quads) == 2
    assert quads[1].src[1] == nr.GAME_LEVEL_H
    assert quads[1].dst[1] == view_h


def test_scene_plan_zoom_halves_the_sampled_source_width():
    q1, _, _ = nr.scene_plan(nr.Camera(160, 80, 1.0), 320, 200)
    q2, _, _ = nr.scene_plan(nr.Camera(160, 80, 2.0), 320, 200)
    assert q2[0].src[2] == pytest.approx(q1[0].src[2] / 2, abs=1)
    # dst is unchanged (still fills the level view)
    assert q2[0].dst == q1[0].dst


def test_scene_plan_hud_can_be_disabled():
    quads, _, view_h = nr.scene_plan(nr.Camera(160, 80, 1.0), 320, 200, hud=False)
    assert len(quads) == 1
    assert view_h == 200


def test_scene_plan_markers_clip_to_the_level_view():
    class L:
        def __init__(self, x, y, action=9):
            self.x, self.y, self.action = x, y, action
    lems = [L(160, 80), L(160, 80, 4), L(-999, 80), L(160, 999)]
    _, markers, view_h = nr.scene_plan(nr.Camera(160, 80, 4.0), 320, 200,
                                       lemmings=lems)
    # the two on-screen lemmings produce markers, off-screen ones are dropped
    assert 1 <= len(markers) <= 2
    for (x, y, w, h), color in markers:
        assert 0 <= x and 0 <= y and y + h <= view_h        # inside the level view
        assert w > 0 and h > 0


def test_present_uses_gpu_primitives_not_a_window_array(monkeypatch):
    # a stub display records the primitive calls; present() must upload the small
    # sources (wide level + HUD) under keys and issue scaled draws -- never hand
    # it a window-sized array.
    class StubDisplay:
        def __init__(self):
            self.uploads = {}
            self.textured = 0
            self.fills = 0
            self.cleared = 0
        def upload_frame(self, rgb, key="main"):
            self.uploads[key] = np.asarray(rgb).shape
            return self.uploads[key][1], self.uploads[key][0]
        def clear(self):
            self.cleared += 1
        def draw_textured(self, s, d, key="main"):
            self.textured += 1
        def fill_rect(self, r, c):
            self.fills += 1

    class L:
        x, y, action = 800, 80, 9

    # world-aligned wide level source + a small HUD frame, both stubbed (no rt)
    monkeypatch.setattr(nr, "_level_source", lambda rt: np.zeros((160, 1664, 3), np.uint8))
    import lemmings.render as gr
    monkeypatch.setattr(gr, "decode_gameplay_frame",
                        lambda rt: np.zeros((200, 320, 3), np.uint8), raising=False)

    d = StubDisplay()
    nr.present(d, object(), nr.Camera(832, 80, 2.0), 1920, 1080,
               lemmings=[L(), L()], sprites=False)
    assert d.uploads.get("level") == (160, 1664, 3)   # the WHOLE level, not a window
    assert d.uploads.get("hud") == (40, 320, 3)        # just the HUD strip
    assert d.cleared == 1
    assert d.textured == 2                              # level + HUD, GPU-scaled
    assert d.fills >= 1                                 # lemming markers at world x,y


# ---- integration: renders from a real gameplay state if the demo is present -

DEMO = ROOT / "artifacts" / "demos" / "demo_lemmings_20260717_191541"


@pytest.mark.skipif(not DEMO.is_dir(), reason="intensive demo not present")
def test_renders_enhanced_frame_with_hud_from_gameplay():
    from dos_re.input_demo import InputDemoPlayback
    from lemmings.runtime import load_lemmings_snapshot
    from lemmings import tick_clock
    EXE = ROOT / "assets" / "vgalemmi.exe"
    if not EXE.is_file():
        pytest.skip("game assets not present")
    pb = InputDemoPlayback.load(str(DEMO))
    rt = load_lemmings_snapshot(str(EXE), pb.snapshot_path(),
                                game_root=str(ROOT / "assets"))
    rt.dos.mouse_present = pb.mouse_present_hint
    for b in range(700):
        pb.apply_to_runtimes(b, (rt,))
        tick_clock.advance_boundary(rt, timer_irqs_per_frame=1)
    assert (rt.dos.video_mode & 0x7F) == 0x0D          # gameplay
    img = nr.render(rt, nr.Camera(cx=160, cy=80, zoom=2.0), 640, 400, hud=True)
    assert img.shape == (400, 640, 3)
    assert img.any()                                   # not all black
    # the HUD band (bottom) and the level view (top) are both non-empty
    assert img[:360].any() and img[360:].any()
    # the game's camera is readable (advisory, for the minimap)
    assert 0 <= nr.read_game_camera_x(rt) <= 0xFFFF
