"""Every gate that SUBSTITUTES de-stacked ABI cores must mask the dead stack.

This is the asset-free half of a lesson that cost a milestone's credibility.

`m4_verify.py` installs 136 de-stacked ABI cores and then compared the result
against the interpreted oracle byte-for-byte -- without `--dead-stack-window`.
De-stacked cores deliberately write no push/pop residue while the oracle's
image still has it, so the run diverged on architecturally-dead bytes just
below sp (0x28FB8 and 0x28FC6, against a stack top near 0x28FD2).  The M4
machinery was working perfectly the whole time; the harness was asking the
wrong question, and the gate read as red for a day.

The gate itself needs game assets and cannot run in CI, which is exactly why
it decayed unnoticed.  This test needs none: it checks the ARGUMENT WIRING
that made the gate wrong, and it runs everywhere.

`verify_abi_cores.py` already had the window and is included so the two stay
in agreement -- if someone changes one default, this fails rather than
letting the pair drift apart.
"""
from __future__ import annotations

import importlib
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "dos_re") not in sys.path:
    sys.path.insert(0, str(ROOT / "dos_re"))

#: every script that substitutes de-stacked cores before comparing to the
#: oracle.  A new one belongs here the day it is written.
CORE_SUBSTITUTING_GATES = ["scripts.verify_abi_cores", "scripts.m4_verify"]


@pytest.mark.parametrize("modname", CORE_SUBSTITUTING_GATES)
def test_gate_declares_a_dead_stack_window(modname):
    mod = importlib.import_module(modname)
    assert hasattr(mod, "DEFAULT_WINDOW"), (
        f"{modname} substitutes de-stacked cores but declares no "
        f"DEFAULT_WINDOW -- it will compare push/pop residue that the cores "
        f"deliberately do not write")
    assert int(mod.DEFAULT_WINDOW, 16) > 0


def test_the_gates_agree_on_the_window():
    """Two gates masking different amounts would prove different things."""
    windows = {m: int(importlib.import_module(m).DEFAULT_WINDOW, 16)
               for m in CORE_SUBSTITUTING_GATES}
    assert len(set(windows.values())) == 1, (
        f"core-substituting gates disagree on the dead-stack window: "
        f"{windows}")


@pytest.mark.parametrize("modname", CORE_SUBSTITUTING_GATES)
def test_the_window_is_injected_when_the_caller_omits_it(modname, monkeypatch):
    """The defaulting must happen in ARGV, before the acceptance runs.

    Declaring the constant is not enough -- the bug was that m4_verify had
    the obligation and never applied it.  So drive main() with a stubbed
    acceptance and assert the flag actually arrives.
    """
    mod = importlib.import_module(modname)
    seen = {}

    import scripts.acceptance_cpuless as acc

    def fake_main(argv):
        seen["argv"] = list(argv)
        return 0

    monkeypatch.setattr(acc, "main", fake_main)
    monkeypatch.setattr(mod, "install_cores", lambda: (0, 0), raising=False)
    if hasattr(mod, "_install_promoted"):
        monkeypatch.setattr(mod, "_install_promoted", lambda: None)

    try:
        mod.main(["--boundaries", "1"])
    except Exception:                      # noqa: BLE001
        # a gate may still fail downstream (no assets); the argv is the point
        pass

    assert "argv" in seen, f"{modname}.main never reached the acceptance"
    argv = seen["argv"]
    assert "--dead-stack-window" in argv, (
        f"{modname} ran the oracle comparison WITHOUT a dead-stack window: "
        f"{argv}")
    val = argv[argv.index("--dead-stack-window") + 1]
    assert int(val, 16) == int(mod.DEFAULT_WINDOW, 16)


@pytest.mark.parametrize("modname", CORE_SUBSTITUTING_GATES)
def test_an_explicit_window_is_not_overridden(modname, monkeypatch):
    """A caller tightening the mask must win -- the default is a floor for
    convenience, not a policy that silently loosens a stricter request."""
    mod = importlib.import_module(modname)
    seen = {}

    import scripts.acceptance_cpuless as acc
    monkeypatch.setattr(acc, "main", lambda argv: (seen.__setitem__(
        "argv", list(argv)), 0)[1])
    monkeypatch.setattr(mod, "install_cores", lambda: (0, 0), raising=False)
    if hasattr(mod, "_install_promoted"):
        monkeypatch.setattr(mod, "_install_promoted", lambda: None)

    try:
        mod.main(["--dead-stack-window", "0x100"])
    except Exception:                      # noqa: BLE001
        pass

    argv = seen.get("argv", [])
    assert argv.count("--dead-stack-window") == 1, (
        f"{modname} appended a second window instead of honouring the "
        f"caller's: {argv}")
    assert argv[argv.index("--dead-stack-window") + 1] == "0x100"
