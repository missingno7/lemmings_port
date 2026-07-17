# Buildozer / python-for-android config for the CPUless VGA Lemmings port (Android).
#
# The APK packages the RECOVERED PROGRAM ONLY (lemmings/recovered/** + the CPUless runtime) -- the
# proof-of-concept claim is exactly that: the standalone program is the game, and it runs on a phone.
#
# Run buildozer FROM THIS DIRECTORY: it reads ./buildozer.spec and writes ./.buildozer + ./bin, so
# the whole Android experiment (build config, work tree, APK, docs, tests) stays inside android/ and
# out of the game's way.  source.dir reaches up to the repo root because that is where the game is --
# and because p4a's entry point is always main.py at the source root, which is why exactly one
# Android file (main.py) lives up there.  See README.md.
#
#   Build:   pip install buildozer  &&  cd android && buildozer -v android debug   (Linux/WSL only)
#   Deploy:  cd android && buildozer android deploy run logcat
#
# NO GAME DATA IS EVER PACKAGED, by construction (include_exts has no .dat/.exe/.bin, and both assets/
# and generated/ are excluded): the .DAT files AND the generated boot image (memory_1mb.bin -- a memory
# image derived from the original binary) carry original-game bytes. The user provides their own copy on
# the phone; on first launch without it the app shows exactly where to put it. See README.md.

[app]
title = Lemmings (CPUless)
package.name = lemmings
package.domain = org.lemmingsport

# The game lives one level up; this directory (android/) is NOT part of the app -- the allowlist
# below never re-includes it, so the spec, the docs and these build outputs never reach the APK.
source.dir = ..
#
# RELEASE PAYLOAD = AN ALLOWLIST, NOT A DENYLIST.  The app ships the GAME and nothing else: no
# acceptance harness, no lint, no verify/probe/bisect tooling, no VM, no game data.  A denylist
# gets that wrong the moment someone adds a new diagnostic -- it would ship silently.  So:
# exclude EVERYTHING (`*`), then re-include exactly the payload below.  buildozer applies
# exclude_patterns first and lets include_patterns override, and it prunes whole DIRECTORIES on a
# pattern match -- which is why each directory level is re-included too.
#
# The payload is not hand-picked, it is DERIVED -- and pinned by tests/test_release_payload.py,
# which regenerates it and fails if this list drifts.  It is:
#
#   the runtime payload  `dos_re/tools/lint_cpuless.py --print-payload`: every repo module the
#                        standalone runtime can import, following function-local imports at every
#                        level (a lazy import executes) and pruning at the wall (a release ships no
#                        interpreter, and the paths that name one cannot run here).  Package
#                        __init__.py files are included: an import graph names modules, not the
#                        files that make their packages importable.
#   + the recovered      imported BY NAME at runtime, so no static walk sees them.  They ARE the game.
#     corpus
#
# If the test fails, do not hand-edit: re-run --print-payload and paste.
source.include_exts = py
source.exclude_patterns = *
source.include_patterns = main.py,
    scripts/,scripts/play_cpuless.py,
    lemmings/,lemmings/__init__.py,lemmings/input_waits.py,lemmings/render.py,
    lemmings/tick_clock.py,
    lemmings/recovered/,lemmings/recovered/*.py,
    lemmings/native/,lemmings/native/__init__.py,lemmings/native/loader.py,
    lemmings/native/overrides/,lemmings/native/overrides/*.py,
    dos_re/,dos_re/dos_re/,dos_re/dos_re/__init__.py,
    dos_re/dos_re/audio_sink.py,dos_re/dos_re/boundary_clock.py,dos_re/dos_re/display.py,
    dos_re/dos_re/dos.py,dos_re/dos_re/framebuffer.py,dos_re/dos_re/hooks.py,
    dos_re/dos_re/interrupts.py,dos_re/dos_re/memory.py,dos_re/dos_re/mz.py,
    dos_re/dos_re/opl3_fast.py,dos_re/dos_re/palette_effects.py,dos_re/dos_re/pic.py,
    dos_re/dos_re/runtime_core.py,dos_re/dos_re/sblaster.py,dos_re/dos_re/snapshot.py,
    dos_re/dos_re/snapshot_headless.py,dos_re/dos_re/textmode.py,dos_re/dos_re/x86.py,
    dos_re/dos_re/lift/,dos_re/dos_re/lift/__init__.py,dos_re/dos_re/lift/cfg.py,
    dos_re/dos_re/lift/decode.py,dos_re/dos_re/lift/platform.py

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
