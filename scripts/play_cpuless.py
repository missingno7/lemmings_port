"""play_cpuless.py -- the STANDALONE CPUless runner (DOS_RE 2.0 stage 2).

Where play_vmless.py proves promotions incrementally inside the mixed VMless
graph, THIS runner proves the promoted graph has become an INDEPENDENT program:

    CPUless roots -> direct recovered calls -> historical mem
                  -> CPUlessPlatformRuntime -> CPUless scheduler

It imports NONE of: the lifted modules, the VMless graph installer, the CPU
implementation, the interpreter, or the CPU-ABI adapters.  A call to an
UNPROMOTED function, or a reached platform effect with no CPUless
implementation, raises a structured :class:`CpuStandaloneWitness` and captures
the witness -- it NEVER falls back to the VM.

That claim is CHECKED, three ways, because the guard alone was not enough to
support it (it silently permitted dos_re.cpu on every boot until 2026-07-17 --
relative imports arrive at __import__ as 'cpu', which never matched
'dos_re.cpu'):

  * :func:`_install_import_guard` -- dynamic, resolves relative imports to
    their absolute name before matching.  Fires only on an EXECUTED path, and
    only if this module's main() armed it.
  * scripts/lint_cpuless_independence.py -- STATIC: walks the import graph
    (this runner's lazy imports included -- they are lazy only so the guard can
    arm first) and the recovered corpus.  Covers paths no run takes.
  * scripts/check_cpuless_runtime.py -- DYNAMIC: boots, advances real
    boundaries, then asserts no carrier module is in sys.modules and no CPU was
    ever constructed or stepped.  Covers routes an import graph cannot see.

Completion is measured by the required runtime closure (tools/cpuless_closure.py
and ``--closure``), not by "all named functions promoted": every function
reachable from the declared roots must be CPUless, every reached effect must
have a CPUless implementation, with zero lifted calls / CPU accesses /
interpreter fallback.

Usage:
    python scripts/play_cpuless.py               # PLAY (live pygame window)
    python scripts/play_cpuless.py --closure     # runtime-closure report
    python scripts/play_cpuless.py --run-root    # launch the root headless
    python scripts/play_cpuless.py --call CS:IP  # run one promoted root, EXE-free
"""
from __future__ import annotations

import argparse
import builtins
import importlib
import sys
from pathlib import Path

import os

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dos_re"))
os.environ.setdefault("DOSRE_OPL3_BACKEND", "fast")

RECOVERED_PKG = "lemmings.recovered"
#: Where the runtime's DATA lives.  Defaults are the desktop checkout's; a
#: host that keeps the data elsewhere (the Android app's private storage --
#: the APK ships no game data) overrides both via --boot-dir / --game-root
#: before anything reads them (see set_data_dirs / main.py).
BOOT_DIR = ROOT / "generated" / "vmless_boot"
GAME_ROOT = ROOT / "assets"
IR = ROOT / "artifacts" / "lift" / "recovery_ir.json"
RECOVERED_DIR = ROOT / "lemmings" / "recovered"
CENSUS = ROOT / "artifacts" / "m3" / "promotion_census.json"

#: The declared startup/gameplay roots the runtime closure is measured from.
#: 1010:0000 is the post-decompression game entry (its transitive call graph is
#: the whole reachable corpus).
DECLARED_ROOTS = ["1010:0000"]

#: Modules the standalone CPUless runner must NEVER import (the mixed-VM machine
#: and the CPU carrier).  A recovered program that reaches for any of these has
#: not actually detached from the VM.
FORBIDDEN_IMPORTS = (
    "dos_re.cpu",                 # the interpreter / CPU8086 carrier
    "dos_re.cpu386",
    "dos_re.lift.install",        # the VMless graph installer
    "dos_re.lift.runtime",        # the VMless lifted-call support (emulate_*)
    "lemmings.lifted",            # the lifted modules + CPU-ABI adapters
    "dos_re.runtime",             # the EXE loader / VM runtime builder
)


class CpuStandaloneWitness(RuntimeError):
    """A reached function/effect the standalone CPUless program cannot serve.
    Carries the witness (the frontier item); the runner NEVER falls back."""


def set_data_dirs(boot_dir=None, game_root=None) -> None:
    """Point the runtime at a DIFFERENT data location than the checkout's.

    The program is EXE-free but not data-free: it boots from the generated
    image (memory + device state) and its file services read the game's .DAT
    files.  Both carry original-game bytes, so they are never packaged (see
    .gitignore / buildozer.spec) -- a host that keeps them elsewhere (the
    Android app's private storage) says so here before booting."""
    global BOOT_DIR, GAME_ROOT
    if boot_dir:
        BOOT_DIR = Path(boot_dir)
    if game_root:
        GAME_ROOT = Path(game_root)


#: There is deliberately NO escape hatch here.  This used to hold the real
#: __import__ so a host-side debug action (the F12 snapshot save) could
#: momentarily un-arm the wall to reach CPUState.  That need is gone: CPUState
#: is a register RECORD and now lives in the ISA leaf (dos_re.x86), and
#: dos_re.snapshot takes its exceptions from there too -- so saving a snapshot
#: needs no CPU.  A wall with a documented hole is a wall you cannot lint.


def _resolve_import(name: str, globals_, level: int) -> str:
    """The ABSOLUTE dotted name of an import request.

    A RELATIVE import (``from .cpu import CPU8086``, level=1) reaches
    __import__ as name='cpu' with level=1 -- it does NOT carry the package.
    Matching that raw name against 'dos_re.cpu' can never hit, so a guard that
    skips this step has a blind spot exactly where the framework's own
    intra-package imports live.  That is not hypothetical: it is how
    dos_re.cpu was reaching this runner (snapshot_headless -> runtime_core ->
    .cpu), silently, on every boot.
    """
    if not level:
        return name
    pkg = (globals_ or {}).get("__package__")
    if pkg is None:
        modname = (globals_ or {}).get("__name__", "")
        spec = (globals_ or {}).get("__spec__", None)
        pkg = getattr(spec, "parent", None)
        if pkg is None:
            pkg = modname.rpartition(".")[0] if modname else ""
    parts = [p for p in str(pkg).split(".") if p]
    if level > 1:
        parts = parts[:-(level - 1)] or []
    if name:
        parts = parts + name.split(".")
    return ".".join(parts)


def _forbidden_hit(dotted: str) -> str | None:
    base = dotted.split(".")
    for forb in FORBIDDEN_IMPORTS:
        fparts = forb.split(".")
        if base[:len(fparts)] == fparts:
            return forb
    return None


def _install_import_guard() -> None:
    real_import = builtins.__import__

    def guarded(name, globals=None, locals=None, fromlist=(), level=0):
        dotted = _resolve_import(name, globals, level)
        hit = _forbidden_hit(dotted)
        if hit is not None:
            via = f"{name!r} (relative, level={level})" if level else f"{name!r}"
            raise CpuStandaloneWitness(
                f"play_cpuless attempted to import {via} -> {dotted!r} "
                f"[forbidden: {hit}] -- the standalone CPUless runtime must "
                f"not depend on the interpreter, the VMless graph, or the "
                f"CPU-ABI adapters (dos_re_2.0 section 6).")
        return real_import(name, globals, locals, fromlist, level)

    builtins.__import__ = guarded


def _load_recovered(key: str):
    """Import a promoted recovered function by CS:IP -- these modules import no
    dos_re and receive no CPU object."""
    cs, ip = key.split(":")
    modname = f"{RECOVERED_PKG}.func_{int(cs, 16):04x}_{int(ip, 16):04x}"
    try:
        mod = importlib.import_module(modname)
    except ModuleNotFoundError:
        raise CpuStandaloneWitness(
            f"function {key} is not promoted (no recovered module) -- it is on "
            f"the CPUless frontier; promote it or record why it cannot be.")
    return getattr(mod, f"func_{int(cs, 16):04x}_{int(ip, 16):04x}")


def _boot_runtime():
    """Build the CPUless runtime from the GENERATED data-only boot image
    (historical mem + device state) -- EXE-free, VM-free."""
    import json
    from dos_re.snapshot_headless import _restore_dos_state
    from dos_re.memory import Memory
    from dos_re.dos import DOSMachine
    from dos_re.lift.platform import CPUlessPlatformRuntime

    # Fail loud and ACTIONABLE when the data is not where we were told: the
    # program is EXE-free but not data-free, and neither the boot image nor
    # the .DAT files are ever packaged (both carry original-game bytes).  A
    # host (main.py on Android) turns this into an on-screen message.
    missing = [str(p) for p in (BOOT_DIR / "state.json",
                                BOOT_DIR / "memory_1mb.bin") if not p.is_file()]
    if missing:
        raise SystemExit(
            "play_cpuless: no boot image at %s (missing: %s) -- generate it "
            "with scripts/build_vmless_boot_image.py from your own copy of "
            "the game, or pass --boot-dir." % (BOOT_DIR, ", ".join(missing)))
    if not GAME_ROOT.is_dir():
        raise SystemExit(
            "play_cpuless: no game data directory at %s -- the game reads its "
            ".DAT files from there; pass --game-root." % GAME_ROOT)

    meta = json.loads((BOOT_DIR / "state.json").read_text(encoding="utf-8"))
    mem = Memory()
    mem.data[:] = (BOOT_DIR / "memory_1mb.bin").read_bytes()
    dos = DOSMachine(GAME_ROOT)          # root is a Path (file services join it)

    # restore device/DOS state onto a minimal carrier (no CPU): reuse the
    # headless DOS-state restore, which touches only dos + memory.
    class _Shell:
        pass
    shell = _Shell()
    shell.dos = dos

    class _Prog:
        pass
    prog = _Prog()
    prog.memory = mem
    shell.program = prog
    shell.cpu = type("c", (), {"mem": mem})()
    _restore_dos_state(shell, meta.get("dos", {}))
    rt = CPUlessPlatformRuntime(mem, str(GAME_ROOT), dos=dos)
    # VIRTUAL TIME IS MACHINE STATE: seed the standalone clock with the boot
    # image's recorded step count, exactly as the VMless loader restores
    # cpu.instruction_count.  The PIT phase derives from it, and the High
    # Performance PC timer calibration (1010:15AD/1602) MEASURES it -- a clock
    # restarted at 0 measured a reload 19488 ticks off the oracle (2026-07-17).
    rt.clock = int(meta.get("steps") or 0)
    return rt


def _closure() -> int:
    from tools.cpuless_closure import walk_closure, _promoted_keys
    import json
    ir = json.loads(IR.read_text(encoding="utf-8"))
    promoted = _promoted_keys(RECOVERED_DIR)
    refusals = {}
    if CENSUS.is_file():
        for reason, keys in json.loads(CENSUS.read_text(encoding="utf-8")).get("refused", {}).items():
            for k in keys:
                refusals[k.upper()] = reason
    rep = walk_closure(ir, DECLARED_ROOTS, promoted, refusals)
    print(f"CPUless runtime closure from roots {DECLARED_ROOTS}:")
    print(f"  reachable: {rep['reached']}  promoted-reached: "
          f"{rep['promoted_reached']}  frontier: {len(rep['frontier'])}")
    from collections import Counter
    for reason, n in Counter(rep["frontier"].values()).most_common():
        print(f"    {reason:<34} {n}")
    print(f"  CLOSURE COMPLETE (standalone-runnable): {rep['closure_complete']}")
    if not rep["closure_complete"]:
        first = next(iter(rep["frontier"]))
        print(f"  first frontier witness: {first} ({rep['frontier'][first]})")
    return 0


class _StopProgram(Exception):
    """Shell-requested stop: unwinds the recovered program at a park."""


class StandaloneProgram:
    """The recovered program on a WORKER THREAD, scheduled by the shell.

    ``plat.boundary`` (the emitted observers inside recovered bodies) calls
    :meth:`_on_head` on every boundary-head pass; when the pass quota is
    exhausted the worker PARKS (blocks) and the shell thread owns the world
    -- it renders from the shared memory, feeds host input, then releases
    exactly one more boundary.  At the release point, queued scancodes are
    delivered through the game's own recovered INT 9 handler and the frame's
    timer IRQs through its recovered INT 8 handler -- via the HANDLERS
    registry, never a VM.  The handoff is strictly serialized (exactly one
    thread runs at a time), so execution stays deterministic."""

    DYN = ("ax", "cx", "dx", "bx", "sp", "bp", "si", "di", "ds", "es", "ss")

    def __init__(self, runtime, head_costs, quota, *, timer_irqs=None):
        import threading
        from lemmings.recovered._dyncall import ivec_exec
        self._ivec = ivec_exec
        self.runtime = runtime
        self.head_costs = head_costs
        self.quota = quota
        if timer_irqs is None:
            # the shared pacing fact -- one tick per boundary (tick_clock is a
            # FACTS module: no CPU, no lifted graph, so the wall permits it).
            from lemmings import tick_clock
            timer_irqs = tick_clock.TIMER_IRQS_PER_BOUNDARY
        self.timer_irqs = timer_irqs
        self._left = quota
        self._scancodes: list[int] = []
        self._parked = threading.Event()
        self._resume = threading.Event()
        self._stopping = False
        self.done = False
        self.error = None
        self.boundaries = 0
        #: state at the CURRENT park: (regs, flags_word, head_cs, resume_ip,
        #: abs_cost) -- the lockstep differential digests it, and the crash
        #: dump preserves it.
        self.park_state = None
        runtime.boundary_cb = self._on_head
        self._thread = None

    # -- worker side -------------------------------------------------------

    def start(self, fn, regs) -> None:
        import threading

        # BOOT-POINT PRIMING (oracle alignment): the oracle's boundary
        # sequence is IRQs FIRST, then run to the park.  Deliver any queued
        # boundary-0 scancodes and the first frame's timer IRQs against the
        # BOOT register bundle -- the ISR frames land on the boot stack
        # exactly where deliver_interrupt puts them -- then launch the root
        # with the (possibly ISR-modified) state and the ISR cost already
        # on the clock.
        fl = regs.get("_flags_in", 2)
        bundle = {r: regs.get(r, 0) for r in self.DYN}
        boot_cs = regs.get("cs", 0)
        boot_ip = 0
        base = 0
        pending, self._scancodes = self._scancodes, []
        for sc in pending:
            self.runtime.dos.current_scancode = sc & 0xFF
            self.runtime.dos.kbd_output_buffer_full = True
            self.runtime.dos.note_bios_keystroke(sc & 0xFF)
            bundle, fl, c = self._deliver(9, bundle, fl, boot_cs, boot_ip,
                                          base)
            base += c
        for _ in range(self.timer_irqs):
            bundle, fl, c = self._deliver(8, bundle, fl, boot_cs, boot_ip,
                                          base)
            base += c
        self.runtime.clock += base
        for r in self.DYN:
            if r in regs:
                regs[r] = bundle[r]
        if "_flags_in" in regs:
            regs["_flags_in"] = fl

        def run():
            from dos_re.x86 import HaltExecution
            try:
                self.runtime.call(fn, **regs)
            except (_StopProgram, HaltExecution):
                pass
            except BaseException as e:  # noqa: BLE001 -- surfaced to the shell
                self.error = e
            self.done = True
            self._parked.set()

        self._thread = threading.Thread(target=run, daemon=True)
        self._thread.start()
        self._parked.wait()             # run to the FIRST park (boundary 0)
        self._parked.clear()

    def _on_head(self, head_cs, head_ip, resume_ip, regs, abs_cost):
        self._left -= self.head_costs.get((head_cs, head_ip), 1)
        fl = regs.get("_flags_in", 2)
        extra = 0
        if self._left <= 0:
            self.boundaries += 1
            self.park_state = (dict(regs), fl, head_cs, resume_ip, abs_cost)
            self._parked.set()          # hand the world to the shell
            self._resume.wait()
            self._resume.clear()
            if self._stopping:
                raise _StopProgram()
            self._left = self.quota
            # inputs first, then the frame's timer IRQs (the oracle order)
            pending, self._scancodes = self._scancodes, []
            for sc in pending:
                self.runtime.dos.current_scancode = sc & 0xFF
                self.runtime.dos.kbd_output_buffer_full = True
                # a game-installed INT 9 may or may not chain to the BIOS:
                # mirror deliver_scancode and fill the type-ahead buffer too
                self.runtime.dos.note_bios_keystroke(sc & 0xFF)
                regs, fl, c = self._deliver(9, regs, fl, head_cs, resume_ip,
                                            abs_cost + extra)
                extra += c
            for _ in range(self.timer_irqs):
                regs, fl, c = self._deliver(8, regs, fl, head_cs, resume_ip,
                                            abs_cost + extra)
                extra += c
        return regs, fl, extra

    def _deliver(self, num, regs, fl, cs_at, ip_at, base):
        """Deliver hardware interrupt ``num`` exactly as the VM's dispatch
        loop would -- the RE-DISPATCH that a recovered ISR relies on.

        Push the interrupt frame (return = ``cs_at:ip_at``), then loop:
        run the recovered handler at the current CS:IP, pop the iret frame
        it leaves (its own ``iret`` is the caller's ABI, not the body's),
        and if that returns to a GAME address -- a resume/alternate entry
        such as a ``pushf; push cs; push resume; jmp far [saved]`` chain's
        continuation (4C70), or a chained handler -- DISPATCH there too.
        Stop when control returns to the interrupted ``cs_at:ip_at``.  This
        is what the VM does implicitly via its fetch/dispatch loop and the
        installed RESUME hooks; the standalone must do it explicitly."""
        from lemmings.recovered.dispatch import DISPATCH, HANDLERS
        from lemmings.recovered._dyncall import dyn_exec, ivec_exec
        mem = self.runtime.mem
        vo = mem.rw(0, num * 4)
        vs = mem.rw(0, num * 4 + 2)
        if vs == 0 and vo == 0:
            return regs, fl, 0          # unset vector: a hardware no-op
        ss = regs["ss"]
        sp = (regs["sp"] - 2) & 0xFFFF
        mem.ww(ss, sp, fl & 0xFFFF)
        sp = (sp - 2) & 0xFFFF
        mem.ww(ss, sp, cs_at & 0xFFFF)
        sp = (sp - 2) & 0xFFFF
        mem.ww(ss, sp, ip_at & 0xFFFF)
        bundle = {r: regs[r] for r in self.DYN}
        bundle["sp"] = sp
        bundle["_df"] = (fl >> 10) & 1
        bundle["_flags_in"] = fl & ~0x0300      # IF/TF cleared for the ISR
        cs, ip = vs, vo
        cost = 0
        for _ in range(256):                     # re-dispatch depth guard
            key = "%04X:%04X" % (cs & 0xFFFF, ip & 0xFFFF)
            bundle["cs"] = cs & 0xFFFF
            if key in HANDLERS:
                out, compat = ivec_exec(key, mem, self.runtime, base + cost,
                                        bundle)
            elif key in DISPATCH:
                out, compat = dyn_exec(key, mem, self.runtime, base + cost,
                                       bundle)
            else:
                from scripts.play_cpuless import CpuStandaloneWitness
                raise CpuStandaloneWitness(
                    "ISR re-dispatch reached %s: no recovered handler / "
                    "resume entry (register it as a dispatch/resume fact)"
                    % key)
            bundle = out
            cost += compat["cost"]
            # the recovered handler ended at its iret frame; pop it here
            nsp = bundle["sp"]
            rip = mem.rw(ss, nsp)
            rcs = mem.rw(ss, (nsp + 2) & 0xFFFF)
            fl = mem.rw(ss, (nsp + 4) & 0xFFFF) | 0x0002
            bundle["sp"] = (nsp + 6) & 0xFFFF
            bundle["_flags_in"] = fl
            bundle["_df"] = (fl >> 10) & 1
            if (rcs & 0xFFFF, rip & 0xFFFF) == (cs_at & 0xFFFF, ip_at & 0xFFFF):
                break                            # returned to the interrupt
            cs, ip = rcs, rip                    # resume / chained handler
        merged = dict(regs)
        for r in self.DYN:
            merged[r] = bundle[r]
        merged["_flags_in"] = fl
        return merged, fl, cost

    # -- shell side ----------------------------------------------------------

    def queue_scancode(self, sc: int) -> None:
        self._scancodes.append(sc & 0xFF)

    def advance_boundary(self) -> bool:
        if self.done:
            return False
        self._resume.set()
        self._parked.wait()
        self._parked.clear()
        return not self.done

    def stop(self) -> None:
        self._stopping = True
        self._resume.set()
        if self._thread is not None:
            self._thread.join(timeout=5)


#: pygame key -> XT make scan code (Lemmings: mouse + Esc/F-keys/digits/Enter;
#: letters included for name entry).  Release = make | 0x80.
def _scancode_table():
    import pygame as pg
    # NOTE: Tab is the shell's TURBO key and Alt+Enter toggles fullscreen --
    # neither is forwarded to the game.
    # ANDROID BACK -> Esc: the phone's system Back button is delivered as
    # K_AC_BACK (SDL_ANDROID_TRAP_BACK_BUTTON=1, set by main.py -- without it
    # SDL finishes the activity instead).  Esc is the game's own "go back /
    # leave" key, so Back is just another way to press it: it goes through the
    # SAME recovered INT 9 handler as every other key, with no host-side menu
    # and no game knowledge.  getattr: pygame 1.x has no K_AC_BACK.
    t = {pg.K_ESCAPE: 0x01, pg.K_RETURN: 0x1C, pg.K_SPACE: 0x39,
         pg.K_BACKSPACE: 0x0E, pg.K_MINUS: 0x0C,
         pg.K_EQUALS: 0x0D, pg.K_UP: 0x48, pg.K_DOWN: 0x50,
         pg.K_LEFT: 0x4B, pg.K_RIGHT: 0x4D,
         pg.K_LSHIFT: 0x2A, pg.K_RSHIFT: 0x36, pg.K_LCTRL: 0x1D,
         pg.K_p: 0x19}
    for i, k in enumerate((pg.K_1, pg.K_2, pg.K_3, pg.K_4, pg.K_5, pg.K_6,
                           pg.K_7, pg.K_8, pg.K_9, pg.K_0)):
        t[k] = 0x02 + i
    for i in range(10):                       # F1..F10
        t[getattr(pg, f"K_F{i + 1}")] = 0x3B + i
    row = {"q": 0x10, "w": 0x11, "e": 0x12, "r": 0x13, "t": 0x14, "y": 0x15,
           "u": 0x16, "i": 0x17, "o": 0x18, "a": 0x1E, "s": 0x1F, "d": 0x20,
           "f": 0x21, "g": 0x22, "h": 0x23, "j": 0x24, "k": 0x25, "l": 0x26,
           "z": 0x2C, "x": 0x2D, "c": 0x2E, "v": 0x2F, "b": 0x30, "n": 0x31,
           "m": 0x32}
    for ch, sc in row.items():
        t[getattr(pg, "K_" + ch)] = sc
    back = getattr(pg, "K_AC_BACK", None)
    if back is not None:
        t[back] = 0x01                        # Android Back == Esc
    return t


def _play(args) -> int:
    """The LIVE standalone shell: the recovered program on a worker thread,
    a pygame window on this one -- render from the shared memory at each
    park, host keys through the recovered INT 9, mouse through the INT 33
    device state.  No CPU, no interpreter, no lifted graph."""
    import json
    import pygame

    from types import SimpleNamespace
    from dos_re.display import Display
    from lemmings import render as lemmings_render
    from lemmings import tick_clock

    runtime = _boot_runtime()
    # VGA Lemmings IS a mouse-driven game, and dos_re reports NO mouse unless a
    # front-end opts in -- deliberately, so an ambient mouse cannot silently
    # diverge a recording made without one (detecting one changes the game's
    # startup control flow).  player.main does this for the viewer runners;
    # this runner owns its own shell, so it must say so itself.
    runtime.dos.mouse_present = True
    meta = json.loads((BOOT_DIR / "state.json").read_text(encoding="utf-8"))
    boot = meta.get("cpu", {})

    heads = tick_clock._heads()
    quota = tick_clock.PASSES_PER_BOUNDARY
    costs = {k: (quota if kind == "frame_gate" else 1)
             for k, kind in heads.items()}
    # pacing from the shared facts: one tick per boundary, presented at the
    # game's own tick rate (see lemmings/tick_clock.py).
    if args.fps is None:
        args.fps = tick_clock.PRESENT_HZ
    prog = StandaloneProgram(runtime, costs, quota,
                             timer_irqs=tick_clock.TIMER_IRQS_PER_BOUNDARY)

    key = DECLARED_ROOTS[0]
    fn = _load_recovered(key)
    import inspect
    params = set(inspect.signature(fn).parameters)
    regs = {r: boot.get(r, 0)
            for r in ("ax", "bx", "cx", "dx", "si", "di", "bp", "sp",
                      "ds", "es", "ss", "cs") if r in params}
    if "_flags_in" in params:
        regs["_flags_in"] = boot.get("flags", 2)
    if "_df" in params:
        regs["_df"] = (boot.get("flags", 0) >> 10) & 1

    n = len(__import__("lemmings.recovered.dispatch",
                       fromlist=["DISPATCH"]).DISPATCH)
    print(f"CPUless standalone shell: recovered root {key}, "
          f"{n} dispatch selectors, no CPU carrier, no interpreter, "
          f"no lifted graph.", flush=True)

    prog.start(fn, regs)

    rt_shim = SimpleNamespace(cpu=SimpleNamespace(mem=runtime.mem),
                              dos=runtime.dos)
    win_size = (640 * args.scale // 2, 400 * args.scale // 2)
    display = Display(win_size, title="Lemmings -- CPUless standalone")
    if args.fullscreen:
        display.set_fullscreen(True, windowed_size=win_size)

    # observer-only AdLib + PC-speaker audio: reads the device model's
    # register stream through dos callbacks -- no CPU, no game state writes.
    sink = None
    if args.audio == "adlib":
        from dos_re.audio_sink import AdlibSpeakerSink
        sink = AdlibSpeakerSink(pygame, rt_shim, args.fps)
        if sink.available:
            print(f"[audio] adlib on ({sink.opl_label})", flush=True)
        else:
            sink = None

    scancodes = _scancode_table()
    clock = pygame.time.Clock()
    mouse_btn = 0
    fullscreen = bool(args.fullscreen)
    turbo = False

    def mouse_norm(pos):
        # Map through the LETTERBOX (the rect the frame was actually drawn
        # into), not the raw window: whenever the window aspect differs from
        # the frame's -- any fullscreen window, and every phone screen -- the
        # frame does not fill the window, and a window-relative mapping skews
        # the cursor and offsets it by the bar size.  Before the first frame
        # is drawn there is no rect yet; fall back to the window.
        uv = display.window_to_frame_norm(pos)
        if uv is not None:
            return uv
        w, h = display.get_size()
        u = min(1.0, max(0.0, pos[0] / max(1, w - 1)))
        v = min(1.0, max(0.0, pos[1] / max(1, h - 1)))
        return round(u, 4), round(v, 4)

    running = True
    frames = 0
    try:
        while running:
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    running = False
                elif ev.type == pygame.KEYDOWN and ev.key == pygame.K_TAB:
                    turbo = True                       # hold Tab: fast-forward
                elif ev.type == pygame.KEYUP and ev.key == pygame.K_TAB:
                    turbo = False
                elif (ev.type == pygame.KEYDOWN and ev.key == pygame.K_RETURN
                      and (ev.mod & pygame.KMOD_ALT)):
                    fullscreen = not fullscreen        # Alt+Enter
                    display.set_fullscreen(fullscreen, windowed_size=win_size)
                elif ev.type == pygame.KEYDOWN and ev.key == pygame.K_F12:
                    if prog.park_state is not None:     # F12: native snapshot
                        p = _save_cpuless_snapshot(runtime, prog.park_state)
                        print(f"snapshot saved: {p}", flush=True)
                elif ev.type == pygame.KEYDOWN and ev.key in scancodes:
                    prog.queue_scancode(scancodes[ev.key])
                elif ev.type == pygame.KEYUP and ev.key in scancodes:
                    prog.queue_scancode(scancodes[ev.key] | 0x80)
                elif ev.type == pygame.MOUSEMOTION:
                    u, v = mouse_norm(ev.pos)
                    runtime.dos.set_mouse_norm(u, v, mouse_btn)
                elif ev.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
                    bit = {1: 1, 3: 2, 2: 4}.get(ev.button, 0)
                    if ev.type == pygame.MOUSEBUTTONDOWN:
                        mouse_btn |= bit
                    else:
                        mouse_btn &= ~bit
                    u, v = mouse_norm(ev.pos)
                    runtime.dos.set_mouse_norm(u, v, mouse_btn)
            for _ in range(4 if turbo else 1):
                if not prog.advance_boundary():
                    running = False
                    break
            if not running:
                break
            # graphics modes only: the text-mode decode path lives in the
            # (guarded) VM frontend and never occurs past boot here.
            frame = (lemmings_render.decode_frame(rt_shim)
                     if (runtime.dos.video_mode & 0x7F) != 0x03 else None)
            if frame is not None:
                display.draw_game(frame)
                display.flip()
            if sink is not None:
                sink.pump()
            frames += 1
            if frames % 32 == 0:
                pygame.display.set_caption(
                    f"Lemmings -- CPUless standalone  "
                    f"[b{prog.boundaries}  mode "
                    f"{runtime.dos.video_mode & 0x7F:02X}"
                    f"{'  TURBO' if turbo else ''}]")
            if not turbo:
                clock.tick(args.fps)
    finally:
        prog.stop()
        pygame.quit()
    if prog.error is not None:
        print(f"CPUless standalone STOP: {type(prog.error).__name__}: "
              f"{prog.error}")
        path = _write_crash_snapshot(runtime, prog)
        print(f"crash snapshot written: {path}")
        print("  (memory image + last-park state + error; feed the selector/"
              "state to the closure loop or diff against the oracle)")
        return 4
    print(f"CPUless standalone session ended after {prog.boundaries} "
          f"boundaries (clock {runtime.clock}).")
    return 0


def _write_crash_snapshot(runtime, prog) -> str:
    """Persist everything needed to debug a standalone stop: the full memory
    image, the last-park bundle, the boundary count, and the error (with the
    witness selector/regs when it is an UnknownDispatchTarget)."""
    import json
    import time as _time
    out = ROOT / "generated" / ("cpuless_crash_%s" %
                                _time.strftime("%Y%m%d_%H%M%S"))
    out.mkdir(parents=True, exist_ok=True)
    (out / "memory_1mb.bin").write_bytes(bytes(runtime.mem.data))
    err = prog.error
    info = {
        "error_type": type(err).__name__ if err else None,
        "error": str(err) if err else None,
        "boundaries": prog.boundaries,
        "clock": runtime.clock,
        "video_mode": runtime.dos.video_mode & 0xFF,
    }
    if prog.park_state is not None:
        regs, fl, head_cs, resume_ip, abs_cost = prog.park_state
        info["last_park"] = {
            "regs": {k: v for k, v in regs.items() if isinstance(v, int)},
            "flags": fl, "head": "%04X" % head_cs,
            "resume_ip": "%04X" % resume_ip, "abs_cost": abs_cost}
    for attr in ("key", "regs", "base"):        # UnknownDispatchTarget payload
        if hasattr(err, attr):
            v = getattr(err, attr)
            info.setdefault("witness", {})[attr] = (
                {k: x for k, x in v.items() if isinstance(x, int)}
                if isinstance(v, dict) else v)
    (out / "crash.json").write_text(json.dumps(info, indent=1),
                                    encoding="utf-8")
    return str(out)


def _save_cpuless_snapshot(runtime, park_state) -> str:
    """Write a NATIVE snapshot (memory_1mb.bin + state.json, the same format
    play_vmless / the interpreted oracle load) from the standalone runtime's
    current park.  The CPUless runtime has no CPU carrier, so the register
    file comes from the boundary park_state; memory + device state come from
    the runtime.  Lets a CPUless screen be captured and re-loaded elsewhere
    for debugging."""
    import time as _time
    from types import SimpleNamespace
    # No guard lift: CPUState is a register RECORD and lives in the ISA leaf
    # (dos_re.x86), and dos_re.snapshot takes its exceptions from there too.
    # Saving a snapshot therefore needs no CPU at all.  This used to restore
    # the real __import__ around `from dos_re.cpu import CPUState`, which
    # loaded the interpreter into a runtime whose entire contract is that it
    # never does (dos_re.x86: "a register record is a VALUE").
    from dos_re.x86 import CPUState
    from dos_re.snapshot import write_snapshot
    regs, fl, head_cs, resume_ip, _cost = park_state
    s = CPUState(ax=regs["ax"], bx=regs["bx"], cx=regs["cx"], dx=regs["dx"],
                 sp=regs["sp"], bp=regs["bp"], si=regs["si"], di=regs["di"],
                 cs=head_cs & 0xFFFF, ds=regs["ds"], es=regs["es"],
                 ss=regs["ss"], ip=resume_ip & 0xFFFF, flags=fl & 0xFFFF)
    prog = SimpleNamespace(memory=runtime.mem, exe=None, psp_segment=0,
                           load_segment=0, entry_cs=head_cs & 0xFFFF,
                           entry_ip=resume_ip & 0xFFFF,
                           initial_ss=regs["ss"], initial_sp=regs["sp"],
                           overlay=b"")
    shim = SimpleNamespace(cpu=SimpleNamespace(s=s, hook_names={}),
                           program=prog, dos=runtime.dos)
    out = ROOT / "artifacts" / ("snapshot_cpuless_%s"
                                % _time.strftime("%Y%m%d_%H%M%S"))
    # steps = the ABSOLUTE virtual time at the park (clock seed + the root's
    # accumulated cost): a resumed runtime must keep the PIT phase, not
    # restart it at 0.  park_state[4] is the park's absolute cost since the
    # root started; runtime.clock is the boot image's step seed.
    write_snapshot(shim, out, status="cpuless-live",
                   steps=int(getattr(runtime, "clock", 0)) + int(_cost))
    return str(out)


def _run_root(key: str) -> int:
    """Launch the standalone CPUless program at a declared root: boot the
    generated data-only image, take the register file from the boot state,
    and call the root's recovered function through the dispatch-aware
    runtime.  Stops at the FIRST unpromoted edge or unknown dynamic selector
    with a structured witness -- never a CPU/interpreter fallback."""
    import json
    runtime = _boot_runtime()
    meta = json.loads((BOOT_DIR / "state.json").read_text(encoding="utf-8"))
    boot_regs = meta.get("cpu", {})
    try:
        fn = _load_recovered(key)
        import inspect
        params = set(inspect.signature(fn).parameters)
        regs = {r: boot_regs.get(r, 0)
                for r in ("ax", "bx", "cx", "dx", "si", "di", "bp", "sp",
                          "ds", "es", "ss", "cs") if r in params}
        out, compat = runtime.call(fn, **regs)
    except CpuStandaloneWitness as w:
        print(f"CPUless standalone STOP (frontier witness): {w}")
        return 4
    except Exception as e:                              # noqa: BLE001
        if type(e).__name__ == "UnknownDispatchTarget":
            print(f"CPUless standalone STOP (dispatch witness): {e}")
            print(f"  selector: {getattr(e, 'key', '?')}  "
                  f"regs: {getattr(e, 'regs', {})}")
            return 4
        raise
    print(f"ran root {key} standalone to completion: outputs={out} "
          f"cost={compat['cost']} clock={runtime.clock}")
    return 0


#: This runner's one-line summary, for --help.
#:
#: NOT ``__doc__.splitlines()[0]``: Python STRIPS docstrings when it compiles
#: with -OO, and that is exactly how python-for-android bundles the .pyc files
#: into the APK -- ``__doc__`` is None on the phone, so indexing it raised
#: AttributeError before the shell could open a window.  Invisible on the
#: desktop, fatal on device (verified on a Galaxy S24, 2026-07-17).  Any module
#: shipped in the APK must treat its own docstring as optional.
_SUMMARY = (__doc__ or "play_cpuless.py -- the STANDALONE CPUless runner"
            ).splitlines()[0]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=_SUMMARY)
    ap.add_argument("--closure", action="store_true",
                    help="report the runtime closure from the declared roots")
    ap.add_argument("--call", default=None,
                    help="run one promoted root function CS:IP through the "
                         "standalone CPUless runtime (EXE-free, VM-free)")
    ap.add_argument("--run-root", action="store_true",
                    help="launch the program at the declared root with the "
                         "boot-image register file; stops at the first "
                         "unpromoted edge with a structured witness")
    ap.add_argument("--scale", type=int, default=2)
    ap.add_argument("--fps", type=int, default=None,
                    help="boundaries presented per second (default: the game's "
                         "own tick rate, lemmings/tick_clock.PRESENT_HZ)")
    ap.add_argument("--audio", default="adlib", choices=("adlib", "off"),
                    help="observer-only OPL3 + PC-speaker audio (default on)")
    ap.add_argument("--fullscreen", action="store_true",
                    help="start in borderless fullscreen (Alt+Enter toggles)")
    ap.add_argument("--boot-dir", default=None,
                    help="the generated data-only boot image directory "
                         "(default: generated/vmless_boot)")
    ap.add_argument("--game-root", default=None,
                    help="the directory the game's .DAT files are read from "
                         "(default: assets/)")
    args = ap.parse_args(argv)

    # data location first -- everything below reads BOOT_DIR / GAME_ROOT.
    set_data_dirs(args.boot_dir, args.game_root)

    _install_import_guard()

    # The DEFAULT is to play the game -- a live pygame window driving the
    # recovered program (no CPU, no interpreter, no lifted graph).  The other
    # modes are diagnostics, each behind an explicit flag.
    if args.closure:
        return _closure()

    if args.run_root:
        return _run_root(DECLARED_ROOTS[0])

    if args.call:
        runtime = _boot_runtime()
        fn = _load_recovered(args.call)
        import inspect
        regs = {p: 0 for p in inspect.signature(fn).parameters
                if p not in ("mem", "plat", "_base", "_entry_ip", "_df")}
        out, compat = runtime.call(fn, **regs)
        print(f"ran {args.call} standalone: outputs={out} "
              f"cost={compat['cost']} clock={runtime.clock}")
        return 0

    # default: play the game
    return _play(args)


if __name__ == "__main__":
    raise SystemExit(main())
