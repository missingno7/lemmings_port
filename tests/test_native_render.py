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
