"""The Android host: the same standalone program, a different shell.

The mobile entry point (``main.py``) is pure host glue -- storage discovery,
SDL hints, a message screen -- and the proof-of-concept claim rests on it
adding NO game knowledge and NO CPU:

* the phone's Back button is the game's own Esc key, delivered through the
  recovered INT 9 handler like any other keystroke -- not a host-side menu;
* the data location is a host decision (the APK ships no game data), so the
  runner takes it as configuration rather than hardcoding the checkout;
* the pointer maps through the LETTERBOX, because a phone screen never has
  the frame's aspect (a window-relative mapping skews the cursor -- the same
  bug desktop fullscreen had).

The CPU-freedom of ``main.py`` itself is proven statically by
scripts/lint_cpuless_independence.py (main.py is one of its roots), not here.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dos_re"))
sys.path.insert(0, str(ROOT / "scripts"))

import main as android_main  # noqa: E402


# ---- Back button == Esc ---------------------------------------------------

def test_back_button_is_the_games_own_esc_key():
    pg = pytest.importorskip("pygame")
    import play_cpuless
    table = play_cpuless._scancode_table()
    assert table[pg.K_AC_BACK] == 0x01              # XT make code for Esc
    assert table[pg.K_ESCAPE] == 0x01              # ... the very same key
    # and the play loop queues make/break from the one table, so Back needs
    # no special case anywhere in the runner.


def test_back_trap_hint_is_set_before_sdl_starts():
    # Without this, Android finishes the activity instead of delivering the
    # key -- the app would just close.
    import os
    assert os.environ.get("SDL_ANDROID_TRAP_BACK_BUTTON") == "1"


# ---- data roots (the APK ships no game data) ------------------------------

def test_data_roots_are_ordered_and_deduplicated():
    env = {"LEMMINGS_DATA_ROOT": "/pick/me", "ANDROID_PRIVATE": "/priv"}
    roots = android_main.data_roots(env=env, external="/ext")
    assert roots[0] == "/pick/me"                  # explicit override wins
    assert roots[1] == "/ext"
    assert "/priv" in roots
    assert len(roots) == len(set(roots))


def test_data_roots_dedupe_identical_external_spellings():
    ext = f"/sdcard/Android/data/{android_main._PKG}/files"
    roots = android_main.data_roots(env={}, external=ext)
    assert roots.count(ext) == 1


def test_find_data_root_picks_the_first_root_that_has_a_boot_image():
    seen = []

    def exists(root):
        seen.append(root)
        return root == "/b"

    assert android_main.find_data_root(["/a", "/b", "/c"], exists) == "/b"
    assert seen == ["/a", "/b"]                    # stops at the first hit


def test_find_data_root_returns_none_when_nothing_has_data():
    assert android_main.find_data_root(["/a"], lambda r: False) is None


def test_find_data_root_survives_an_unreadable_root():
    def exists(root):
        if root == "/boom":
            raise OSError("permission denied")
            return False
        return root == "/ok"

    assert android_main.find_data_root(["/boom", "/ok"], exists) == "/ok"


def test_boot_image_detection_wants_the_generated_image(tmp_path):
    assert not android_main._has_data(str(tmp_path))
    (tmp_path / "vmless_boot").mkdir()
    (tmp_path / "vmless_boot" / "state.json").write_text("{}", encoding="utf-8")
    assert android_main._has_data(str(tmp_path))


def test_the_mobile_entry_also_reads_the_desktop_checkout_layout(tmp_path):
    # main.py runs unchanged on a PC -- that is how it is smoke-tested without
    # a device, so the checkout's generated/vmless_boot must be found too.
    boot = tmp_path / "generated" / "vmless_boot"
    boot.mkdir(parents=True)
    (boot / "state.json").write_text("{}", encoding="utf-8")
    assert android_main.boot_subdir(str(tmp_path)) == str(boot)


def test_phone_layout_wins_over_the_checkout_layout(tmp_path):
    for sub in ("vmless_boot", "generated/vmless_boot"):
        d = tmp_path / sub
        d.mkdir(parents=True)
        (d / "state.json").write_text("{}", encoding="utf-8")
    assert android_main.boot_subdir(str(tmp_path)) == str(tmp_path / "vmless_boot")


# ---- the runner takes its data location as configuration ------------------

def test_set_data_dirs_redirects_the_runtime(tmp_path):
    import play_cpuless
    old_boot, old_game = play_cpuless.BOOT_DIR, play_cpuless.GAME_ROOT
    try:
        play_cpuless.set_data_dirs(tmp_path / "boot", tmp_path / "data")
        assert play_cpuless.BOOT_DIR == tmp_path / "boot"
        assert play_cpuless.GAME_ROOT == tmp_path / "data"
        # missing data fails LOUD and actionable (main.py turns this into an
        # on-screen message) rather than a FileNotFoundError traceback
        with pytest.raises(SystemExit) as e:
            play_cpuless._boot_runtime()
        assert "no boot image" in str(e.value)
    finally:
        play_cpuless.set_data_dirs(old_boot, old_game)


def test_set_data_dirs_ignores_none(tmp_path):
    import play_cpuless
    old_boot, old_game = play_cpuless.BOOT_DIR, play_cpuless.GAME_ROOT
    try:
        play_cpuless.set_data_dirs(tmp_path / "boot", None)
        assert play_cpuless.GAME_ROOT == old_game        # untouched
    finally:
        play_cpuless.set_data_dirs(old_boot, old_game)


# ---- the APK strips docstrings (-OO) --------------------------------------

def test_runtime_path_survives_docstring_stripping():
    """python-for-android bundles the APK's .pyc compiled with -OO, which
    REMOVES docstrings -- so __doc__ is None on the phone.  play_cpuless used
    __doc__.splitlines()[0] for its --help text and died with AttributeError
    before it could open a window: invisible on desktop, fatal on device.

    Compile the modules the phone actually RUNS the way the APK does and
    execute them, so the next occurrence fails here instead of on a phone.
    (The other scripts/ modules are desktop diagnostics: packaged, never run.)
    """
    import subprocess

    # Run the runner's OWN argument parsing under -OO, in a fresh interpreter:
    # --help builds the description (the line that crashed) and exits before
    # any data is touched.  This reproduces the device failure exactly -- and
    # fails if anyone reintroduces an unguarded __doc__ on the runtime path.
    probe = (
        "import sys\n"
        "sys.path[:0] = [%r, %r]\n"
        "assert sys.flags.optimize == 2\n"
        "import play_cpuless\n"
        "assert play_cpuless.__doc__ is None, 'docstring survived -OO?'\n"
        "try:\n"
        "    play_cpuless.main(['--help'])\n"
        "except SystemExit as e:\n"
        "    assert e.code == 0, e.code\n"
        "import main as android_entry\n"
        "assert android_entry.data_roots(env={}, external='/x')\n"
        "print('OK')\n"
    ) % (str(ROOT), str(ROOT / "scripts"))
    r = subprocess.run([sys.executable, "-OO", "-c", probe],
                       capture_output=True, text=True, cwd=str(ROOT),
                       timeout=180)
    assert r.returncode == 0 and "OK" in r.stdout, \
        f"the runtime path breaks under -OO (as it did on device):\n{r.stderr[-600:]}"


def test_play_cpuless_help_text_needs_no_docstring():
    import play_cpuless
    assert isinstance(play_cpuless._SUMMARY, str) and play_cpuless._SUMMARY
    # the fallback must stand alone -- it is what the phone actually shows
    assert "play_cpuless" in _fallback_summary()


def _fallback_summary():
    import inspect
    import play_cpuless
    src = inspect.getsource(play_cpuless)
    line = [ln for ln in src.splitlines() if "_SUMMARY = (__doc__ or" in ln]
    assert line, "the -OO-safe _SUMMARY idiom is gone"
    return line[0]
