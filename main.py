"""Android / python-for-android entry point -- the CPUless game on a phone.

THE ONLY Android file outside ``android/``, and it is here under protest:
python-for-android's entry point is always ``main.py`` at the source root and
there is no setting for it.  Everything else -- the build spec, the docs, the
tests -- lives in ``android/``.  See android/README.md.

It puts the repo root and ``scripts/`` on ``sys.path``, finds the user's data,
and hands off to the ordinary standalone runner (``scripts/play_cpuless.py``)
-- the SAME recovered program the desktop and the acceptance gates run.
Android is just another host: a framebuffer out, a pointer and a keystroke in.

Desktop users keep launching ``python scripts/play_cpuless.py`` directly; this
file exists only for the mobile package.

**No CPU here either.**  The mobile entry is inside the CPUless wall: it must
never import the interpreter, the VMless graph or the CPU-ABI adapters, and
``scripts/lint_cpuless_independence.py`` proves that statically from THIS file
as a root, exactly as it does from the desktop runner.  Everything below is
host glue (storage, SDL hints, a message screen) -- no game knowledge.

**The APK ships no game data.**  Neither the .DAT files nor the generated boot
image (memory + device state, derived from the original binary) are packaged --
both carry original-game bytes.  The user brings their own; see android/README.md
for the push recipe.  Expected layout under a data root:

    <root>/vmless_boot/{state.json,memory_1mb.bin}   generated boot image
    <root>/assets/*.dat                              the game's own data files

Controls: the game is mouse-driven, so touch IS the mouse (SDL delivers taps as
mouse events).  The phone's Back button is delivered as Esc -- the game's own
"leave this screen" key -- through the recovered INT 9 handler, HELD (see
BACK_HOLD_BOUNDARIES).
"""
import os
import sys
import traceback

_ROOT = os.path.dirname(os.path.abspath(__file__))
for _p in (_ROOT, os.path.join(_ROOT, "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# Deliver the system Back button as the K_AC_BACK key instead of letting the OS
# finish the activity; play_cpuless maps it to the Esc scancode.  Must be set
# before SDL initialises.
os.environ.setdefault("SDL_ANDROID_TRAP_BACK_BUTTON", "1")
# SDL's orientation hint (the SDL_HINT_ORIENTATIONS constant's value is
# iOS-named for historical reasons, but SDLActivity honors it on Android):
# without it SDLActivity requests FULL_SENSOR for fullscreen windows and
# overrides the manifest's landscape lock.
os.environ.setdefault("SDL_IOS_ORIENTATIONS", "LandscapeLeft LandscapeRight")

_PKG = "org.lemmingsport.lemmings"

#: How long the shell holds Esc down when the Back button is pressed, in tick
#: boundaries.
#:
#: Back is a stateless EVENT: Android reports a press, not a duration.  The
#: game never sees key events -- its INT 9 handler keeps a key-STATE table
#: which it samples once per sim frame (every 5 boundaries; see
#: lemmings/tick_clock.py).  Pressing and releasing inside one boundary is
#: invisible: the state goes down and back up between two samples.  That is
#: why Back appeared dead, and why an `adb shell input keyevent` Escape looked
#: dead too -- adb also injects an instantaneous down+up, so the "the game
#: ignores Esc" reading was an artifact of the test, not the game.
#:
#: 3 sim frames: long enough that no sampling phase can miss it, short enough
#: to still be one tap (~0.2 s on device, well under a key-repeat threshold).
BACK_HOLD_BOUNDARIES = 15


def is_android() -> bool:
    return "ANDROID_ARGUMENT" in os.environ or hasattr(sys, "getandroidapilevel")


def register_back_as_esc(play_cpuless, pygame) -> bool:
    """Map the phone's Back button to a HELD Esc, the game's own "leave this
    screen" key.  Returns False when the host has no Back button (desktop
    pygame still defines K_AC_BACK, but nothing sends it).

    This is the whole Android input adaptation: one entry in the runner's
    generic host-key registry.  The keystroke then travels the SAME path as
    every other key -- the game's recovered INT 9 handler -- with no host-side
    menu and no game knowledge anywhere in this file."""
    back = getattr(pygame, "K_AC_BACK", None)      # pygame 1.x has no such key
    if back is None:
        return False
    play_cpuless.HOST_KEYS[back] = (0x01, BACK_HOLD_BOUNDARIES)  # 0x01 = Esc
    return True


def _external_dir() -> str:
    """The app's external files dir -- the path shown on screen when data is
    missing.  Falls back to the conventional spelling when the platform API is
    unavailable (no jnius in the APK)."""
    try:
        from jnius import autoclass
        act = autoclass("org.kivy.android.PythonActivity").mActivity
        f = act.getExternalFilesDir(None)
        if f is not None:
            return f.getAbsolutePath()
    except Exception:                                        # noqa: BLE001
        pass
    return f"/sdcard/Android/data/{_PKG}/files"


def data_roots(env=None, external=None):
    """Ordered candidate data roots, de-duplicated, order-preserving.

    The app's own external files dir first (where a user would put things),
    then its explicit spellings -- ``getExternalFilesDir`` can hand back a path
    a plain ``exists()`` on another spelling would not match, and adb-pushed
    files land under whichever the shell used -- then the app-PRIVATE dir,
    which on Android 13+ is in practice the only root the app can reliably
    read (see android/README.md), and finally the checkout itself for desktop
    runs of this entry point."""
    env = os.environ if env is None else env
    ext = _external_dir() if external is None else external
    roots, seen = [], set()
    for r in (env.get("LEMMINGS_DATA_ROOT"),
              ext,
              f"/sdcard/Android/data/{_PKG}/files",
              f"/storage/emulated/0/Android/data/{_PKG}/files",
              env.get("ANDROID_PRIVATE"),
              _ROOT):
        if r and r not in seen:
            seen.add(r)
            roots.append(r)
    return roots


#: Where a data root keeps the boot image, newest-first: the phone layout
#: (what the push recipe creates) and the desktop checkout's own layout -- so
#: THIS entry point runs unchanged on a PC, which is how it gets smoke-tested
#: without a device.
_BOOT_SUBDIRS = ("vmless_boot", os.path.join("generated", "vmless_boot"))


def boot_subdir(root, isfile=None):
    """The boot-image dir inside ``root``, or None if it has none."""
    isfile = os.path.isfile if isfile is None else isfile
    for sub in _BOOT_SUBDIRS:
        if isfile(os.path.join(root, sub, "state.json")):
            return os.path.join(root, sub)
    return None


def _has_data(root) -> bool:
    return boot_subdir(root) is not None


def find_data_root(roots=None, exists=None):
    """The first candidate root holding a boot image, or None.  Each check is
    logged to stderr (logcat) -- a silent 'no data' is undiagnosable on a
    phone."""
    exists = _has_data if exists is None else exists
    for root in (data_roots() if roots is None else roots):
        try:
            ok = exists(root)
        except Exception as e:                               # noqa: BLE001
            sys.stderr.write(f"[lemmings] data root check failed {root}: {e}\n")
            continue
        sys.stderr.write("[lemmings] data root %s: boot image %s\n"
                         % (root, "FOUND" if ok else "missing"))
        if ok:
            return root
    return None


def _write_log(text) -> str | None:
    for base in (_external_dir(), os.environ.get("ANDROID_PRIVATE")):
        if not base:
            continue
        try:
            os.makedirs(base, exist_ok=True)
            path = os.path.join(base, "lemmings_crash.log")
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
            return path
        except Exception:                                    # noqa: BLE001
            continue
    return None


def _message_screen(lines) -> None:
    """Fullscreen text. Tap / key / Back quits.  The app must always launch to
    SOMETHING -- a silent close is undiagnosable without adb."""
    import pygame
    pygame.init()
    pygame.font.init()
    screen = pygame.display.set_mode((0, 0))
    _w, h = screen.get_size()
    fh = max(16, h // 30)
    font = pygame.font.Font(None, fh)
    clock = pygame.time.Clock()
    while True:
        for ev in pygame.event.get():
            if ev.type in (pygame.QUIT, pygame.KEYDOWN, pygame.FINGERDOWN,
                           pygame.MOUSEBUTTONDOWN):
                pygame.quit()
                return
        screen.fill((16, 18, 24))
        y = fh
        for text, color in lines:
            screen.blit(font.render(str(text)[:200], True, color), (fh // 2, y))
            y += int(fh * 1.25)
        pygame.display.flip()
        clock.tick(30)


def _no_data_screen() -> None:
    ext = _external_dir()
    _message_screen([
        ("Lemmings (CPUless) -- no game data", (245, 235, 235)),
        ("", (0, 0, 0)),
        ("This app ships no game data. Provide your own copy:", (210, 210, 220)),
        ("", (0, 0, 0)),
        ("  <root>/vmless_boot/  (state.json + memory_1mb.bin)", (150, 200, 255)),
        ("  <root>/assets/       (the game's *.dat files)", (150, 200, 255)),
        ("", (0, 0, 0)),
        ("root = " + ext, (190, 200, 215)),
        ("or the app's private dir (adb run-as; see android/README.md)",
         (150, 160, 175)),
        ("", (0, 0, 0)),
        ("Tap to quit.", (150, 160, 175)),
    ])


def _run() -> int:
    root = find_data_root()
    if root is None:
        _no_data_screen()
        return 0
    argv = ["--boot-dir", boot_subdir(root),
            "--game-root", os.path.join(root, "assets")]
    if is_android():
        # No windowed mode on a phone, and no F10 menu to toggle it from.
        argv.append("--fullscreen")
    import play_cpuless
    import pygame
    register_back_as_esc(play_cpuless, pygame)
    return play_cpuless.main(argv)


if __name__ == "__main__":
    try:
        rc = _run()
    except SystemExit as exc:
        code = exc.code
        if isinstance(code, str) and "play_cpuless:" in code:   # fail-loud data
            _message_screen([("Lemmings (CPUless) -- cannot start", (245, 220, 180)),
                             ("", (0, 0, 0))]
                            + [(part, (220, 220, 220))
                               for part in str(code).split(" -- ")]
                            + [("", (0, 0, 0)), ("Tap to quit.", (150, 160, 175))])
            raise SystemExit(0)
        raise
    except BaseException:                    # noqa: BLE001 -- surface ANY crash
        tb = traceback.format_exc()
        sys.stderr.write(tb)                                 # -> logcat
        path = _write_log(tb)
        last = [ln for ln in tb.strip().splitlines() if ln.strip()][-3:]
        lines = [("Lemmings (CPUless) crashed", (255, 180, 160)), ("", (0, 0, 0))]
        lines += [(ln, (225, 210, 200)) for ln in last]
        lines += [("", (0, 0, 0)), (f"full log: {path}", (150, 200, 255)),
                  ("Tap to quit.", (150, 160, 175))]
        try:
            _message_screen(lines)
        except Exception:                                    # noqa: BLE001
            pass
        raise SystemExit(1)
    raise SystemExit(rc)
