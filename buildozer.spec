# Buildozer / python-for-android config for the CPUless VGA Lemmings port (Android).
#
# The APK packages the RECOVERED PROGRAM ONLY (lemmings/recovered/** + the CPUless runtime) -- the
# proof-of-concept claim is exactly that: the standalone program is the game, and it runs on a phone.
#
#   Build:   pip install buildozer  &&  buildozer -v android debug     (Linux/WSL only -- not Windows)
#   Deploy:  buildozer android deploy run logcat
#
# NO GAME DATA IS EVER PACKAGED, by construction (include_exts has no .dat/.exe/.bin, and both assets/
# and generated/ are excluded): the .DAT files AND the generated boot image (memory_1mb.bin -- a memory
# image derived from the original binary) carry original-game bytes. The user provides their own copy on
# the phone; on first launch without it the app shows exactly where to put it. See docs/android.md.

[app]
title = Lemmings (CPUless)
package.name = lemmings
package.domain = org.lemmingsport

source.dir = .
# p4a's entry point is always main.py at the source root -- there is no spec key for it.
# Python sources only. Deliberately NO dat/exe/bin extensions, and assets/ + generated/ excluded, so a
# built APK can never ship game data even though a local checkout has both for desktop play.
source.include_exts = py
source.exclude_dirs = assets,generated,artifacts,tests,docs,dist,bin,.git,.github,.idea,.pytest_cache,venv,.venv,dos_re/tests,dos_re/docs,dos_re/tools
# The recovered corpus is thousands of small modules -- keep every one (it IS the game).
source.exclude_patterns = dos_re/dos_re/cpu.py,dos_re/dos_re/cpu386.py,lemmings/lifted/*

version = 0.1.0

# numpy + pygame are the only runtime deps of the CPUless shell (render + present).
# Pin the target Python + pygame: p4a's defaults (Python 3.14 + pygame 2.1.0) fail to compile
# (pygame 2.1.0's _sdl2/sdl2.c needs longintrepr.h, gone after Python 3.11). 3.11.9 + pygame 2.6.1 is
# the proven-good combo (same as pre2_port's working build).
requirements = python3==3.11.9,numpy,pygame==2.6.1

orientation = landscape
fullscreen = 1

# arm64-v8a only: every phone from the last ~8 years is 64-bit (armeabi-v7a's numpy cross-build needs
# extra care).
android.archs = arm64-v8a
android.api = 34
# minapi 26 (Android 8.0): Bionic only declares setgrent/getgrent/endgrent at API >= 26, and NDK r28c's
# clang makes implicit declarations a hard error -- CPython's grpmodule.c fails to compile below 26.
android.minapi = 26
android.allow_backup = 1

# No permissions: the game data lives in the app's own storage (app-specific dirs need none).
android.permissions =

[buildozer]
log_level = 2
warn_on_root = 1
