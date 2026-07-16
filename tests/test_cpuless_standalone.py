"""The standalone CPUless runtime: two backends, one contract, no VM at runtime.

Proves the platform-effect architecture the owner mandated (dos_re_2.0 section
4/6): recovered functions depend only on the abstract ``plat`` contract; the
VMless adapter is a verification-only binding; the ``CPUlessPlatformRuntime``
owns its clock + device model and needs no CPU/interpreter; and play_cpuless
runs promoted functions with the lifted graph + interpreter physically walled
off.

Skipped if the boot image / recovered corpus is absent (fresh checkout).
"""
from __future__ import annotations

import importlib
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dos_re"))

BOOT_DIR = ROOT / "generated" / "vmless_boot"
RECOVERED = ROOT / "lemmings" / "recovered"

pytestmark = pytest.mark.skipif(
    not (RECOVERED / "func_2911_0559.py").is_file(),
    reason="no promoted recovered corpus (run cpuless_promote.py)")


def _recovered(key):
    cs, ip = key.split(":")
    m = importlib.import_module(f"lemmings.recovered.func_{int(cs,16):04x}_{int(ip,16):04x}")
    return getattr(m, f"func_{int(cs,16):04x}_{int(ip,16):04x}")


def test_recovered_modules_import_no_cpu_or_dos_re():
    # A recovered module names only the abstract plat contract + mem.
    import ast
    offenders = []
    for p in RECOVERED.glob("func_*.py"):
        tree = ast.parse(p.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    if a.name.split(".")[0] in ("dos_re", "lemmings"):
                        offenders.append(f"{p.name}: import {a.name}")
            elif isinstance(node, ast.ImportFrom) and node.module:
                root = node.module.split(".")[0]
                if root == "dos_re" or node.module.startswith("lemmings.lifted"):
                    offenders.append(f"{p.name}: from {node.module}")
    assert not offenders, offenders


@pytest.mark.skipif(not BOOT_DIR.is_dir(), reason="no boot image")
def test_cpuless_runtime_matches_vmless_adapter():
    # Same recovered function, same device state, two backends -> identical
    # outputs + device effects.  The CPUless backend uses no CPU object.
    from lemmings.runtime import create_lemmings_runtime, run_to_canonical_entry
    from dos_re.lift.platform import VMlessPlatformAdapter, CPUlessPlatformRuntime
    from dos_re.dos import DOSMachine

    rt = create_lemmings_runtime(str(ROOT / "assets" / "vgalemmi.exe"),
                                 game_root=str(ROOT / "assets"),
                                 install_replacements=False, feed_boot_menu=True)
    run_to_canonical_entry(rt)
    cpu, mem, dos = rt.cpu, rt.cpu.mem, rt.dos
    fn = _recovered("2911:0559")
    import inspect
    regs = {p: 0x0010 for p in inspect.signature(fn).parameters
            if p not in ("mem", "plat", "_base")}
    regs.update({k: getattr(cpu.s, k) for k in ("ss", "sp", "ds") if k in regs})
    regs["dx"] = 0x03C8

    def vol(d):
        return {k: (list(v) if isinstance(v, list) else dict(v) if isinstance(v, dict) else v)
                for k, v in vars(d).items()
                if isinstance(v, (int, float, bool, str, type(None), list, dict))}

    def restore(d, s):
        for k, v in s.items():
            setattr(d, k, list(v) if isinstance(v, list) else dict(v) if isinstance(v, dict) else v)

    snap = vol(dos)
    outA, compA = fn(mem, VMlessPlatformAdapter(cpu, cpu.instruction_count), **regs)
    dosA = vol(dos)

    restore(dos, snap)
    dos2 = DOSMachine(str(ROOT / "assets"))
    restore(dos2, snap)
    runtime = CPUlessPlatformRuntime(mem, str(ROOT / "assets"), dos=dos2)
    assert not hasattr(runtime, "cpu")
    outB, compB = runtime.call(fn, **regs)

    assert outA == outB
    assert compA == compB
    for f in ("vga_palette", "_dac_write_index", "_dac_read_index"):
        assert dosA.get(f) == vol(dos2).get(f)


def test_play_cpuless_import_guard_blocks_interpreter():
    # The guard wraps builtins.__import__ (the `import` statement any dependency
    # uses), so exercise it that way, not via importlib.import_module.
    import builtins
    import scripts.play_cpuless as pc
    real = builtins.__import__
    pc._install_import_guard()
    try:
        with pytest.raises(pc.CpuStandaloneWitness):
            builtins.__import__("dos_re.cpu")
        with pytest.raises(pc.CpuStandaloneWitness):
            builtins.__import__("lemmings.lifted.functions.lifted_1010_123f")
        # a recovered/device import is allowed
        builtins.__import__("dos_re.dos")
    finally:
        builtins.__import__ = real


def test_play_cpuless_runs_promoted_function_standalone():
    import scripts.play_cpuless as pc
    from dos_re.memory import Memory
    fn = pc._load_recovered("1010:123F")
    # a pure-compute recovered function runs with no runtime at all
    out, compat = fn(Memory(), bx=0)
    assert "cost" in compat and isinstance(out, dict)


def test_play_cpuless_root_is_promoted():
    # M3 tier 13: the game ROOT itself is a recovered CPUless function (the
    # runtime closure from 1010:0000 is COMPLETE); loading it must succeed
    # and its contract must speak the boundary-observer protocol (plat).
    import inspect
    import scripts.play_cpuless as pc
    fn = pc._load_recovered("1010:0000")
    params = set(inspect.signature(fn).parameters)
    assert "plat" in params and "mem" in params

    # an address that is genuinely NOT a function stays a loud witness
    with pytest.raises(pc.CpuStandaloneWitness):
        pc._load_recovered("1010:FFFF")
