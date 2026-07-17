# Android — the CPUless program on a phone

**What this proves.** The recovered program is the whole game: no interpreter, no CPU, no lifted
graph, no original executable. Once that is true, the *host* stops mattering — a phone is just
another shell around it. This port is the demonstration: the APK contains the recovered corpus and
the CPUless runtime, and nothing else.

**Status:** proof of concept.

- ✅ Mobile entry point (`main.py`) — data discovery, SDL hints, crash surfacing; hands off to the
  ordinary `scripts/play_cpuless.py`. No game knowledge, no second engine.
- ✅ **Inside the CPUless wall** — `main.py` is a root of `scripts/lint_cpuless_independence.py`, so
  the mobile shell is *statically proven* to reach no CPU, exactly like the desktop runner. The APK
  additionally excludes `dos_re/dos_re/cpu*.py` and `lemmings/lifted/*` by construction: the
  interpreter is not merely unused on the phone, it is **not in the package**.
- ✅ Touch = mouse. VGA Lemmings is a pointer-driven game, so SDL's touch→mouse events already drive
  it; no control overlay exists or is needed.
- ✅ Back button = Esc — see below.
- ✅ **No game data in the APK** — neither the `.DAT` files *nor* the generated boot image. See
  "Game data" below; this is a rights constraint, not a packaging preference.
- ✅ **APK built** — `lemmings-0.1.0-arm64-v8a-debug.apk` (26 MB), built in WSL from the recipe below.
  A **release payload**: the bundle carries **281 recovered game modules + 33 runtime files**, and
  **zero** diagnostics, **zero** VM (no interpreter, no lifted graph, no viewer), **zero** game data.
  See "What ships" below — the list is derived, not hand-picked.
- ✅ **RUNS ON A DEVICE** (Galaxy S24 Ultra, Android 16, arm64-v8a, 2026-07-17). Boots to gameplay and
  is playable by touch; terrain and control-bar palettes render correctly (the raster-split recovery
  holds on device). The log line the phone prints says it all:
  `CPUless standalone shell: recovered root 1010:0000, 228 dispatch selectors, no CPU carrier, no
  interpreter, no lifted graph.`
- ⬜ Front-end screens run well below real time — see "Performance", the honest caveat.

> buildozer does **not** run on Windows. Build on Linux/WSL (recipe below).

## Controls

| Input | Goes to the game as | Why |
|---|---|---|
| **Touch** (tap / drag) | mouse motion + button 1 | the game is mouse-driven; SDL delivers taps as mouse events |
| **Back button** | **Esc** (XT scancode `0x01`) | Esc is the game's own "leave this screen" key |

Back is *one table entry* (`scripts/play_cpuless.py: _scancode_table`, `K_AC_BACK -> 0x01`). It is
delivered through the game's **own recovered INT 9 handler** like every other keystroke — there is no
host-side pause dialog and no game knowledge in the host. `main.py` sets
`SDL_ANDROID_TRAP_BACK_BUTTON=1` before SDL starts; without it Android finishes the activity instead
of delivering the key, and the app would just close.

Verified on device: pressing Back does **not** kill the app (same PID afterwards), which is exactly
what the trap buys — that is the Android-specific half. The other half (Back == the Esc scancode) is
unit-tested, and the queue path is the same one the acceptance gates prove byte-exact. **Not yet
confirmed:** an in-game *reaction* to Esc — Esc appears to do nothing mid-level in this version, and
a probe with P (as a possible pause key) left the clock running, so it proved nothing either way.
Worth re-checking on a screen where Esc has a known effect.

The pointer maps through the **letterbox** (`Display.window_to_frame_norm`), not the window. A phone
screen never has the frame's aspect ratio, so a window-relative mapping skews the cursor and offsets
it by the bar width.

This turned out to be a **framework-wide bug, not an Android one** — the owner independently hit it
in the desktop viewer. `run_view` sizes its window from the *first* frame, so any game whose video
mode later changes shape is letterboxed for the rest of the session: VGA Lemmings opens 320x200
(window 640x400), then its 640x350 menus get 25px bars. The old mapping put the top of the menu image
at row 22 of 350 instead of row 0 — the pointer could not reach either edge, while the centre stayed
correct (which is what made it easy to miss). Fixed in `dos_re.player` (all viewers) and
`play_cpuless`; `pm_player` is unaffected because it stretches the frame to fill the window.

## What ships (the release payload)

The APK contains the **game and the runtime it needs**, and nothing else — no acceptance harness, no
lints, no verify/probe/bisect tooling, no VM, no data. That list is **derived, not hand-maintained**:

```
dos_re/tools/lint_cpuless.py --print-payload     # every module the runtime can import
+ lemmings/recovered/*.py                        # imported BY NAME at runtime; no walk sees them
```

`buildozer.spec` encodes it as a true **allowlist** (`exclude_patterns = *` then re-include), because a
denylist ships the next diagnostic somebody adds. `tests/test_android_release_payload.py` regenerates
the payload and fails if the spec drifts — on a desktop, in milliseconds, instead of as an
ImportError on a phone.

Three things this got wrong first, each caught on the device and now pinned by a test:

| Symptom on device | Cause |
|---|---|
| `ModuleNotFoundError: lemmings.input_waits` | The *wall* closure stops following function-local imports below the roots — but `tick_clock._heads()` imports it inside the function and calls it on frame 1. Packaging needs a different walk than wall-proving: follow lazy imports everywhere, prune at the wall. |
| `ModuleNotFoundError: dos_re.lift.decode` | Package `__init__.py` files are edges, not just files: importing `dos_re.lift.platform` runs `dos_re/lift/__init__.py`, which imports `.decode`. Appending `__init__` paths without *walking* them misses their imports. |
| (latent) the renderer reached the VM | `render.decode_frame` fell back to `dos_re.player.decode_frame_default`, and the viewer imports the interpreter at module level — a live import path from the standalone runtime to the CPU, invisible to the wall lint and unloadable in a release. The decoder now lives in the leaf `dos_re.framebuffer`. |

Known wart: `dos_re/lift/{decode,cfg}.py` (the static lifter's decoder) ride along because
`dos_re/lift/__init__.py` eagerly re-exports them and `CPUlessPlatformRuntime` lives in that package.
Nothing at runtime decodes x86; they are ~2 small files. Moving the platform runtime out of the
`lift` package would drop them.

## Game data (the APK ships none)

Two kinds of original-game bytes are needed at runtime, and **neither is ever packaged** —
`buildozer.spec` bundles `py` files only and excludes `assets/` and `generated/`:

| What | Where it comes from | Why it can't ship |
|---|---|---|
| `assets/*.dat` | your own copy of the game | original game data |
| `generated/vmless_boot/` (`state.json`, `memory_1mb.bin`) | `scripts/build_vmless_boot_image.py`, run locally against your own copy | a memory image **derived from the original binary** |

The app looks for a data root holding `vmless_boot/` + `assets/`, in order: `$LEMMINGS_DATA_ROOT`,
the app's external files dir, its explicit `/sdcard/...` and `/storage/emulated/0/...` spellings, the
app-private dir, then the checkout itself. Every candidate is logged to logcat
(`[lemmings] data root <path>: boot image FOUND/missing`), and a first launch without data shows the
expected layout on screen rather than closing silently.

### Putting the data on the phone

Learned from `pre2_port`, verified on a Galaxy S24 (Android 14): a file `adb push`ed into
`Android/data/<pkg>/files` is **invisible to the app's own process** (it runs in a FUSE mount
namespace that doesn't show shell-placed files), and that folder is hidden from file managers since
Android 13. So on a debug build the practical route is the app-private dir via `run-as`:

```bash
adb shell rm -rf /data/local/tmp/lem && adb shell mkdir -p /data/local/tmp/lem/vmless_boot /data/local/tmp/lem/assets
adb push generated/vmless_boot/state.json generated/vmless_boot/memory_1mb.bin /data/local/tmp/lem/vmless_boot/
adb push assets/*.dat assets/*.inf /data/local/tmp/lem/assets/
adb shell chmod -R 777 /data/local/tmp/lem
adb shell run-as org.lemmingsport.lemmings sh -c 'cp -r /data/local/tmp/lem/* files/'
adb shell rm -rf /data/local/tmp/lem
```

`memory_1mb.bin` is 1.3 MB, so this is quick. (A first-run SAF folder picker is the obvious
convenience upgrade; `pre2_port` implemented one but hit a p4a packaging blocker where `pyjnius`
never lands in the bundle — worth checking before relying on jnius here.)

## Performance — the honest caveat

**On the device (Galaxy S24 Ultra, Android 16):** gameplay runs at roughly **half speed**. Measured
against the game's own clock, which is the ground truth for game speed — the status bar's TIME
counts down in game-seconds, so compare it to a wall clock: 11 game-seconds elapsed in 20.8 real
seconds (**53%**), and a second sample gave 5 in 8 (**62%**). That is ~3.6x slower than this desktop,
squarely in the predicted 2-4x band. Playable, visibly slow.

(Do not reach for `dumpsys SurfaceFlinger --latency` to measure this: it returns no frame data on
Android 16. The game's own clock needs no tooling and measures the thing that actually matters.)

Measured on the desktop (CPython 3.11), driving the type-2 demo through the standalone program and
timing per video mode:

| Screen | boundaries/sec | vs the 73 Hz the game expects |
|---|---|---|
| **Gameplay** (mode 0Dh) | **145.6** | **199%** — 2x headroom |
| Front-end / briefing (mode 10h) | 26.4 | 36% — about a third of real time |

Gameplay has room to spare; the **front-end screens are the bottleneck**, and they are ~5.5x slower
than gameplay. This is pre-existing (it is why the menus feel sluggish on desktop too), not caused by
the mobile shell. A phone's single-thread Python is typically 2-4x slower than this desktop, so
expect gameplay to land near or somewhat below real time and the menus to be slow. That is the PoC's
main open risk, and the front-end is where any optimization pass should start.

## Code map

| File | Role |
|---|---|
| [`main.py`](../main.py) | p4a entry: data-root discovery, SDL hints (Back trap, orientation), crash log + on-screen message, `--fullscreen` on device. Runs on desktop too (finds the checkout's `generated/vmless_boot`) — that is how it is smoke-tested without a device. |
| [`scripts/play_cpuless.py`](../scripts/play_cpuless.py) | unchanged engine shell; gained `--boot-dir` / `--game-root` (data is a host decision), `K_AC_BACK -> 0x01`, and letterbox-correct pointer mapping. |
| [`dos_re/dos_re/display.py`](../dos_re/dos_re/display.py) | `window_to_frame_norm` — the inverse of the letterbox math, owned where the letterbox is. |
| [`buildozer.spec`](../buildozer.spec) | APK config: numpy + pygame, arm64-v8a, minapi 26, landscape; no data, no interpreter. |
| [`tests/test_android_host.py`](../tests/test_android_host.py) | Back==Esc, data-root ordering/dedupe/fallbacks, `set_data_dirs` fail-loud. |
| [`dos_re/tests/test_display_pointer_mapping.py`](../dos_re/tests/test_display_pointer_mapping.py) | the letterbox mapping, including the bug it replaced. |

## Building the APK (Linux / WSL)

```bash
pip install buildozer
buildozer -v android debug        # APK -> bin/
buildozer android deploy run logcat
```

### Recipe / gotchas (Ubuntu 26.04 + NDK r28c)

`buildozer.spec` captures the reproducible parts (`python3==3.11.9`, `pygame==2.6.1`, `minapi 26`,
`arm64-v8a` — see the comments there for why each is pinned). Two fixes still live in the p4a
checkout and are **not** captured by the spec — the same reproducibility gap `pre2_port` documents:

1. `recipes/hostpython3/__init__.py`: `version = "3.11.9"` (must match the target `python3`).
2. `recipes/pygame/__init__.py`: install Cython in `build_arch`
   (`install_hostpython_prerequisites(["Cython<3.1"])`) and add `src_c/simd_blitters_sse2.c` +
   `src_c/simd_blitters_avx2.c` to the `surface` Setup line (the Android Setup omits them →
   undefined SSE2/AVX2 symbols on ARM; they self-gate to NEON via `sse2neon.h`).

This build reused `pre2_port`'s already-patched p4a clone:

```bash
cp -r ~/pre2_port/.buildozer/android/platform/python-for-android \
      ~/lemmings_port/.buildozer/android/platform/
```

**Do a clean rebuild after any version/arch change** — `rm -rf .buildozer/android/platform/build-*`
(keep `android-sdk`, `android-ndk-*` and the `python-for-android` clone). Every incremental shortcut
`pre2_port` tried caused a stale-artifact crash on device that only `adb logcat` revealed.
