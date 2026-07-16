"""play_cpuless.py -- the STANDALONE CPUless runner (DOS_RE 2.0 stage 2).

Where play_vmless.py proves promotions incrementally inside the mixed VMless
graph, THIS runner proves the promoted graph has become an INDEPENDENT program:

    CPUless roots -> direct recovered calls -> historical mem
                  -> CPUlessPlatformRuntime -> CPUless scheduler

It imports NONE of: the lifted modules, the VMless graph installer, the CPU
implementation, the interpreter, or the CPU-ABI adapters -- enforced by
:func:`_install_import_guard` (any such import raises).  A call to an
UNPROMOTED function, or a reached platform effect with no CPUless
implementation, raises a structured :class:`CpuStandaloneWitness` and captures
the witness -- it NEVER falls back to the VM.

Completion is measured by the required runtime closure (tools/cpuless_closure.py
and ``--closure``), not by "all named functions promoted": every function
reachable from the declared roots must be CPUless, every reached effect must
have a CPUless implementation, with zero lifted calls / CPU accesses /
interpreter fallback.

Usage:
    python scripts/play_cpuless.py --closure     # runtime-closure report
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


def _install_import_guard() -> None:
    real_import = builtins.__import__

    def guarded(name, *a, **k):
        base = name.split(".")
        for forb in FORBIDDEN_IMPORTS:
            fparts = forb.split(".")
            if base[:len(fparts)] == fparts:
                raise CpuStandaloneWitness(
                    f"play_cpuless attempted to import {name!r} -- the "
                    f"standalone CPUless runtime must not depend on the "
                    f"interpreter, the VMless graph, or the CPU-ABI adapters "
                    f"(dos_re_2.0 section 6).")
        return real_import(name, *a, **k)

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

    meta = json.loads((BOOT_DIR / "state.json").read_text(encoding="utf-8"))
    mem = Memory()
    mem.data[:] = (BOOT_DIR / "memory_1mb.bin").read_bytes()
    dos = DOSMachine(str(GAME_ROOT))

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
    return CPUlessPlatformRuntime(mem, str(GAME_ROOT), dos=dos)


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


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--closure", action="store_true",
                    help="report the runtime closure from the declared roots")
    ap.add_argument("--call", default=None,
                    help="run one promoted root function CS:IP through the "
                         "standalone CPUless runtime (EXE-free, VM-free)")
    ap.add_argument("--run-root", action="store_true",
                    help="launch the program at the declared root with the "
                         "boot-image register file; stops at the first "
                         "unpromoted edge with a structured witness")
    args = ap.parse_args(argv)

    _install_import_guard()

    if args.run_root:
        return _run_root(DECLARED_ROOTS[0])

    if args.closure or not args.call:
        return _closure()

    runtime = _boot_runtime()
    fn = _load_recovered(args.call)
    import inspect
    regs = {p: 0 for p in inspect.signature(fn).parameters
            if p not in ("mem", "plat", "_base", "_entry_ip", "_df")}
    out, compat = runtime.call(fn, **regs)
    print(f"ran {args.call} standalone: outputs={out} cost={compat['cost']} "
          f"clock={runtime.clock}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
