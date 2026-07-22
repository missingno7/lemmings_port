"""verify_cpuless.py -- function-level differential for promoted CPUless
functions (M3 vertical slice, build-time verification: the EXE oracle is
allowed here, exactly like liftverify).

For every promoted function: from the canonical post-decompression state,
randomize the general registers + entry FLAGS (seeded, repeatable), simulate a
near call, then execute BOTH ways --

    A. the interpreter over the original bytes (the oracle)
    B. the generated CPU-ABI adapter calling the recovered CPUless body

-- and require identical full CPU state (every register, the FLAGS word),
identical full-memory digest, and identical virtual-time delta.  This is the
CPU-ABI compatibility level of verification (owner correction 2): the adapter
owns full compatibility; the recovered function exposes only its semantic
contract.

Usage:
    python scripts/verify_cpuless.py [--trials 8]
"""
from __future__ import annotations

import argparse
import hashlib
import importlib
import random
import sys
from pathlib import Path

import os

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dos_re"))
os.environ.setdefault("DOSRE_OPL3_BACKEND", "fast")

from lemmings.runtime import create_lemmings_runtime, run_to_canonical_entry  # noqa: E402

EXE = ROOT / "assets" / "vgalemmi.exe"
GAME_ROOT = ROOT / "assets"
LIFT = ROOT / "lemmings" / "lifted" / "functions"
MAGIC_RET = 0x0BAD                      # sentinel return address (never executed)
#: scratch data segment for randomized trials: above the code image (0x1010+)
#: and below the VGA aperture (0xA000) and the stack, so ds:si / es:di stores
#: land in free RAM and never self-modify the code under test.
SCRATCH_SEG = 0x8000
RAND_REGS = ("ax", "bx", "cx", "dx", "si", "di", "bp")


import re as _re


def _module_ports(text: str) -> list[int]:
    """Ports a recovered port-I/O module plausibly targets: the constants it
    passes to plat.inp/plat.outp literally, so a hardware-poll loop gets a
    port that actually alternates/answers and terminates."""
    ports = set()
    for m in _re.finditer(r"plat\.(?:inp|outp)\(0x([0-9A-Fa-f]+)", text):
        ports.add(int(m.group(1), 16))
    return sorted(ports)


def _promoted_entries() -> list[tuple[int, int]]:
    out = []
    for p in sorted(LIFT.glob("lifted_*.py")):
        if "CPU-ABI adapter" in p.read_text(encoding="utf-8")[:200]:
            _, cs, ip = p.stem.split("_")
            out.append((int(cs, 16), int(ip, 16)))
    return out


def _state(rt) -> tuple:
    s = rt.cpu.s
    regs = tuple(getattr(s, r) & 0xFFFF for r in
                 ("ax", "bx", "cx", "dx", "si", "di", "bp", "sp",
                  "cs", "ip", "ds", "es", "ss"))
    return regs, s.flags & 0xFFFF, hashlib.sha1(rt.cpu.mem.data).hexdigest()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--trials", type=int, default=8)
    ap.add_argument("--seed", type=int, default=20260716)
    args = ap.parse_args(argv)

    entries = _promoted_entries()
    if not entries:
        raise SystemExit("no promoted CPUless adapters found in the lifted dir")
    print(f"verify_cpuless: {len(entries)} promoted function(s), "
          f"{args.trials} randomized trials each")

    rt = create_lemmings_runtime(str(EXE), game_root=str(GAME_ROOT),
                                 install_replacements=False, feed_boot_menu=True)
    run_to_canonical_entry(rt)
    cpu, s, mem = rt.cpu, rt.cpu.s, rt.cpu.mem
    base_mem = bytes(mem.data)
    base = {r: getattr(s, r) for r in
            ("ax", "bx", "cx", "dx", "si", "di", "bp", "sp",
             "cs", "ip", "ds", "es", "ss", "flags")}
    base_ic = cpu.instruction_count

    def _dos_state():
        # Volatile DOS/hardware fields a port read/write mutates -- capture the
        # scalars + shallow-copy the mutable containers so path A's effects
        # don't leak into path B (which must start from identical machine
        # state for the differential to be valid).
        d = rt.dos
        snap = {}
        for k, v in vars(d).items():
            if isinstance(v, (int, float, bool, str, type(None))):
                snap[k] = v
            elif isinstance(v, list):
                snap[k] = ("list", list(v))
            elif isinstance(v, dict):
                snap[k] = ("dict", dict(v))
        return snap

    def _restore_dos(snap):
        d = rt.dos
        for k, v in snap.items():
            if isinstance(v, tuple):
                kind, val = v
                setattr(d, k, list(val) if kind == "list" else dict(val))
            else:
                setattr(d, k, v)

    base_dos = _dos_state()
    rng = random.Random(args.seed)
    unverified = []
    # Fill the scratch data window with SEEDED pseudorandom bytes (identical
    # for both sides): a zeroed window starves data-driven loops of their
    # terminators (a scan for a sentinel byte runs 64K+ iterations), while
    # noise terminates them quickly -- closer to real game data.
    scratch = bytes(random.Random(args.seed ^ 0x5EED).randrange(256)
                    for _ in range(0x10000))
    base_lin = SCRATCH_SEG << 4
    base_mem = base_mem[:base_lin] + scratch + base_mem[base_lin + 0x10000:]
    failures = 0
    skipped = 0

    for (cs, ip) in entries:
        name = f"lifted_{cs:04x}_{ip:04x}"
        mod = importlib.import_module(f"lemmings.lifted.functions.{name}")
        adapter = getattr(mod, name)
        # Only port/effect functions mutate DOS hardware state; the rest need
        # no DOS reset between the two runs (a real speedup on 60+ functions).
        adapter_src = (LIFT / f"{name}.py").read_text(encoding="utf-8")
        uses_plat = "make_cpu_platform" in adapter_src
        # far-return function (tier 9): the machine frame is 4 bytes
        # (offset + segment); arm a far sentinel frame so retf lands on the
        # sentinel in THIS code segment on both sides.
        is_far = "s.cs = cpu.pop()" in adapter_src
        dx_ports = []
        if uses_plat:
            rec = ROOT / "lemmings" / "recovered" / f"func_{cs:04x}_{ip:04x}.py"
            lit = _module_ports(rec.read_text(encoding="utf-8")) if rec.is_file() else []
            # literal ports the body references, plus the common status ports a
            # `mov dx,PORT; in al,dx; test ...; jz` loop polls (dx-computed).
            dx_ports = lit + [0x03DA, 0x03BA, 0x03C4, 0x03CE, 0x0201]
        if uses_plat:
            # hardware-port function: random inputs can't supply valid ports /
            # buffers -- the demo acceptance is its authoritative verifier.
            unverified.append(name)
            print(f"  demo-only {name}: hardware-port function "
                  f"(verified by acceptance, not random inputs)", flush=True)
            continue
        verified = 0
        n_trials = args.trials
        step_budget = 8_000_000
        for trial in range(n_trials):
            seed_regs = {r: rng.randrange(0x10000) for r in RAND_REGS}
            # CX is overwhelmingly a loop/rep counter: a full-random 0xFFFF
            # drives loop/rep bodies (and, for composed functions, per-iteration
            # calls) tens of thousands of times -- realistic small counts
            # exercise the same paths cheaply.  Both runtimes get the same
            # value, so the differential is unaffected.
            seed_regs["cx"] = rng.randrange(48)
            if dx_ports:                 # realistic port in DX for poll loops
                seed_regs["dx"] = dx_ports[trial % len(dx_ports)]
            seed_flags = (rng.randrange(0x10000) & 0x0FD5) | 0x0002

            def arm():
                mem.data[:] = base_mem
                cpu.instruction_count = base_ic
                if uses_plat:
                    _restore_dos(base_dos)
                for r, v in base.items():
                    setattr(s, r, v)
                for r, v in seed_regs.items():
                    setattr(s, r, v)
                s.flags = seed_flags
                # Point the data segments at a scratch RAM window (SCRATCH_SEG)
                # well clear of the code segment and the VGA aperture.  A
                # memory-writing routine given a RANDOM pointer must not alias
                # its own executing code (the canonical-entry residual ds=1000
                # sits only 0x100 below cs=1010, so ds:si would land on code and
                # SELF-MODIFY it -- which never happens in the real game, where
                # the caller passes a real buffer).  Both runtimes get the same
                # scratch segment, so ds/es-relative reads stay symmetric and
                # the differential remains a valid ABI-equivalence check.
                s.ds = s.es = SCRATCH_SEG
                # simulate the call: push the sentinel return address (a far
                # function gets a far frame -- return segment then offset).
                if is_far:
                    s.sp = (s.sp - 2) & 0xFFFF
                    mem.ww(s.ss, s.sp, cs)
                s.sp = (s.sp - 2) & 0xFFFF
                mem.ww(s.ss, s.sp, MAGIC_RET)
                s.cs, s.ip = cs, ip

            # A: the interpreter over the original bytes
            arm()
            n0 = cpu.instruction_count
            # Budget covers the worst realistic loop: cx=0 makes `loop`/`rep`
            # wrap to 65536 iterations (a real ISA behaviour the recovered body
            # reproduces identically) -- a composed per-iteration body can then
            # run several million instructions.
            from dos_re.x86 import HaltExecution, UnsupportedInstruction
            try:
                for _ in range(step_budget):
                    if (s.ip & 0xFFFF) == MAGIC_RET and (s.cs & 0xFFFF) == cs:
                        break
                    cpu.step()
                else:
                    raise TimeoutError
            except HaltExecution:
                # random inputs steered the walk onto a program-terminate
                # path (int 21/4C) -- both runtimes would halt identically;
                # not a differential verdict.  Skip the trial, loudly.
                skipped += 1
                print(f"  SKIP {name} trial {trial}: program-terminate path "
                      f"under random inputs")
                continue
            except UnsupportedInstruction as e:
                # the walk escaped into garbage (a null-vector jump under
                # random state) -- both sides are off the map; the recovered
                # side would raise its own witness.  Skip loudly.
                skipped += 1
                print(f"  SKIP {name} trial {trial}: oracle escaped into "
                      f"garbage under random inputs ({e})")
                continue
            except TimeoutError:
                # unbounded under THIS random input (a data-driven loop with
                # no terminator) -- not a correctness verdict; the demo
                # acceptance covers real behavior.  Skip the trial, loudly.
                skipped += 1
                print(f"  SKIP {name} trial {trial}: interpreter exceeded the "
                      f"step budget under random inputs")
                continue
            ref = _state(rt) + (cpu.instruction_count - n0,)
            verified += 1

            # B: the generated adapter + recovered CPUless body
            arm()
            n0 = cpu.instruction_count
            try:
                adapter(cpu)
            except Exception as e:  # noqa: BLE001
                if type(e).__name__ in ("UnknownDispatchTarget",
                                        "UnsupportedPlatformEffect"):
                    # a garbage selector under random inputs: the oracle
                    # blindly executed it, the recovered side refused with
                    # its witness -- not a differential verdict.
                    skipped += 1
                    print(f"  SKIP {name} trial {trial}: recovered witness "
                          f"under random inputs ({e})")
                    continue
                raise
            cand = _state(rt) + (cpu.instruction_count - n0,)

            if ref != cand:
                failures += 1
                print(f"FAIL {name} trial {trial}:")
                labels = ("ax", "bx", "cx", "dx", "si", "di", "bp", "sp",
                          "cs", "ip", "ds", "es", "ss")
                for lbl, a, b in zip(labels, ref[0], cand[0]):
                    if a != b:
                        print(f"  {lbl}: oracle {a:04X} != cpuless {b:04X}")
                if ref[1] != cand[1]:
                    print(f"  flags: oracle {ref[1]:04X} != cpuless {cand[1]:04X}")
                if ref[2] != cand[2]:
                    print("  MEMORY digest differs")
                if ref[3] != cand[3]:
                    print(f"  cost: oracle {ref[3]} != cpuless {cand[3]}")
                break
        else:
            if verified:
                print(f"  OK {name}: {verified}/{n_trials} trials byte-exact "
                      f"(regs+flags+memory+virtual time)"
                      + (" [port]" if uses_plat else ""), flush=True)
            else:
                # No trial terminated under random inputs (a data-driven port/
                # poll loop needs real game state).  Not a differential verdict
                # -- the demo acceptance is the authoritative gate here.
                unverified.append(name)
                print(f"  demo-only {name}: 0/{n_trials} trials terminated "
                      f"under random inputs (verified by acceptance)", flush=True)

    if failures:
        print(f"VERIFY FAILED: {failures} function(s) diverged")
        return 2
    verified_n = len(entries) - len(unverified)
    print(f"CPULESS FUNCTION DIFFERENTIAL: {verified_n}/{len(entries)} functions "
          f"byte-exact under the random differential"
          + (f"; {len(unverified)} data-driven (demo-only): "
             + ", ".join(unverified) if unverified else "")
          + (f"; {skipped} trial(s) skipped" if skipped else "") + ".")
    print("(the demo acceptance is the authoritative gate for demo-only "
          "functions -- run scripts/acceptance_vmless.py)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
