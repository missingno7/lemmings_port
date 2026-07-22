"""Clean-room acceptance for the EXE-independence wall (dos_re_2.0 §"The
EXE-independence wall").

NOT a mock: this stands the strict-VMless runtime up in a temporary directory
that holds only the declared artifacts — the generated data-only boot image and
the game DATA files — with the original executable PHYSICALLY ABSENT from the
game root, then boots and runs the recorded demo to gameplay.  It asserts:

  * the runtime boots and reaches gameplay (mode 0Dh) with the EXE absent;
  * the interpreter poison never trips (zero interpreted instructions);
  * the file-access guard raises VMlessViolation on the original binary — both
    by name and by content hash (a rename does not launder it) — while leaving
    game data files readable.

Requires the boot image to have been built (scripts/build_vmless_boot_image.py);
skipped if it is absent so a fresh checkout's test run stays green.
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dos_re"))

BOOT_DIR = ROOT / "generated" / "vmless_boot"
ASSETS = ROOT / "assets"
EXE = ASSETS / "vgalemmi.exe"
#: A demo recorded under the CURRENT clock.  A demo's boundary indices only
#: mean what they meant at record time: this fixture used to point at
#: demo_l1_dig_nuke_cold2_20260715_181148, recorded at 2 timer IRQs per
#: boundary and (implicitly) machine type 1.  Retargeting the port at the High
#: Performance PC (type 2, 1 IRQ per boundary) retired that clock, so its
#: inputs no longer land where they did and the run never left the menu --
#: staleness, not a wall regression.  Keep this pointing at a demo whose
#: metadata says machine_type=2 / timer_irqs_per_frame=1.
DEMO = ROOT / "artifacts" / "demos" / "demo_cold2_20260717_114151"

pytestmark = pytest.mark.skipif(
    not BOOT_DIR.is_dir() or not EXE.is_file() or not DEMO.is_dir(),
    reason="boot image / EXE / demo not present (run build_vmless_boot_image.py)")


@pytest.fixture(scope="module")
def cleanroom(tmp_path_factory):
    """A temp game root with the game DATA files but NO executable, plus a copy
    of the generated boot image."""
    room = tmp_path_factory.mktemp("vmless_cleanroom")
    game_root = room / "game"
    game_root.mkdir()
    for f in ASSETS.iterdir():
        if f.is_file() and f.suffix.lower() != ".exe":
            shutil.copy2(f, game_root / f.name)
    boot = room / "vmless_boot"
    shutil.copytree(BOOT_DIR, boot)
    assert not any(p.suffix.lower() == ".exe" for p in room.rglob("*")), \
        "clean room must not contain any executable"
    return {"room": room, "game_root": game_root, "boot": boot}


def test_boots_to_gameplay_without_exe(cleanroom):
    from dos_re.input_demo import InputDemoPlayback
    from lemmings.vmless_boot import load_vmless_boot, exe_access_guard_from_manifest, load_manifest
    from lemmings import tick_clock

    manifest = load_manifest(cleanroom["boot"])
    pb = InputDemoPlayback.load(DEMO)
    modes: set[int] = set()
    with exe_access_guard_from_manifest(manifest):
        rt, _ = load_vmless_boot(cleanroom["boot"],
                                 game_root=str(cleanroom["game_root"]),
                                 install_graph=True, arm_wall=True)
        assert rt.program.exe is None
        assert rt.cpu.interp_forbidden is True
        # REPLAY AS RECORDED.  Mouse presence is part of the clock: dos_re
        # reports no mouse unless a front-end opts in (deliberately -- an
        # ambient mouse must not silently diverge a recording), and detecting
        # one changes the game's startup control flow.  Replaying a mouse demo
        # without it leaves the pointer dead and the run never leaves the menu.
        # The acceptance gates take this from the demo the same way.
        rt.dos.mouse_present = pb.mouse_present_hint
        # Bounded run: this demo enters gameplay (mode 0Dh) at ~b193.
        for b in range(256):
            pb.apply_to_runtimes(b, (rt,))
            tick_clock.advance_boundary(rt)   # raises if the poison ever trips
            modes.add(rt.dos.video_mode & 0x7F)
            if 0x0D in modes:
                break
    assert 0x0D in modes, f"gameplay not reached; saw modes {sorted(modes)}"


def test_file_guard_blocks_exe_by_name_and_hash(cleanroom, tmp_path):
    from lemmings.vmless_boot import (
        exe_access_guard_from_manifest, load_manifest, VMlessViolation)

    manifest = load_manifest(cleanroom["boot"])
    # A renamed copy of the real EXE (content identical, different name).
    renamed = tmp_path / "totally_not_the_game.bin"
    shutil.copy2(EXE, renamed)
    data_file = cleanroom["game_root"] / "adlib.dat"

    with exe_access_guard_from_manifest(manifest):
        # By name:
        with pytest.raises(VMlessViolation):
            open(str(EXE), "rb")
        # By content hash (rename defence):
        with pytest.raises(VMlessViolation):
            open(str(renamed), "rb")
        # Game data stays readable:
        with open(str(data_file), "rb") as fh:
            assert fh.read(4)  # no exception


def test_independence_lint_passes():
    import subprocess
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "lint_vmless_independence.py")],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_artifact_audit_passes():
    import subprocess
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "audit_vmless_boot_image.py")],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
