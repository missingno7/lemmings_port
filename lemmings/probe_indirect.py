"""Dynamic-target evidence probe for the indirect-control-flow tier (M3 t9).

Replays the canonical demo on the INTERPRETED ORACLE with probe hooks at every
indirect-transfer site in the recovery IR (jmp/call rm16, jmp far [vector]) and
records, per site, the SET of runtime-computed targets with counts and the
boundary of first observation.  This is the evidence that gates promotion of
functions containing dynamic dispatch: a site's function may promote only when
every OBSERVED target is either a local block leader or a promoted recovered
entry in the generated dispatch registry (dos_re_2.0 section 4 -- explicit
recovered dispatch; never a CPU/interpreter fallback).

The probe reads registers/memory only (it interprets the original instruction
unmodified afterward), so the oracle path is byte-identical to an unprobed run.

Output: artifacts/lift/indirect_sites.json (evidence-backed; regenerate by
re-running this probe -- do not hand-edit).

Usage:
    pypy lemmings/probe_indirect.py [--demo DIR] [--boundaries N]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import os

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dos_re"))
os.environ.setdefault("DOSRE_OPL3_BACKEND", "fast")

from dos_re.input_demo import InputDemoPlayback                     # noqa: E402
from dos_re.hooks import interpret_current_instruction_without_hook  # noqa: E402

from lemmings.runtime import create_lemmings_runtime, load_lemmings_snapshot  # noqa: E402
from lemmings import tick_clock                                     # noqa: E402

EXE = ROOT / "assets" / "vgalemmi.exe"
GAME_ROOT = ROOT / "assets"
IR = ROOT / "artifacts" / "lift" / "recovery_ir.json"
OUT = ROOT / "artifacts" / "lift" / "indirect_sites.json"
DEFAULT_DEMO = sorted((ROOT / "artifacts" / "demos").glob("demo_l1_dig_nuke_cold2_*"))


def _collect_sites() -> dict[tuple[int, int], dict]:
    """Every indirect-transfer instruction in the recovery IR: near/far
    jmp/call through rm (FF /2 /3 /4 /5).  Direct far calls (9A) are static
    and need no probe."""
    ir = json.loads(IR.read_text(encoding="utf-8"))
    sites: dict[tuple[int, int], dict] = {}
    for key, rec in ir["functions"].items():
        cs = int(key.split(":")[0], 16)
        for blk in rec["blocks"]:
            for inst in blk["instructions"]:
                if inst.get("kind") not in ("jmp_ind", "call_ind"):
                    continue
                by = bytes.fromhex(inst["bytes"])
                if by[0] != 0xFF:
                    continue
                addr = (cs, int(inst["ip"], 16))
                op = (by[1] >> 3) & 7
                s = sites.setdefault(addr, {
                    "site": "%04X:%04X" % addr, "bytes": inst["bytes"],
                    "kind": {2: "call_near_ind", 3: "call_far_ind",
                             4: "jmp_near_ind", 5: "jmp_far_ind"}[op],
                    "modrm": by[1], "in_functions": []})
                if key not in s["in_functions"]:
                    s["in_functions"].append(key)
    return sites


def _target_reader(modrm: int, op_kind: str):
    """Return f(cpu) -> target key string, decoding the rm operand the same
    way the CPU will immediately after (registers/memory read only)."""
    mod, rm = modrm >> 6, modrm & 7

    def ea(s, mem, disp):
        if rm == 0: off = s.bx + s.si
        elif rm == 1: off = s.bx + s.di
        elif rm == 2: off = s.bp + s.si
        elif rm == 3: off = s.bp + s.di
        elif rm == 4: off = s.si
        elif rm == 5: off = s.di
        elif rm == 6: off = s.bp if mod else disp
        else: off = s.bx
        seg = s.ss if rm in (2, 3) or (rm == 6 and mod) else s.ds
        return seg, (off + (disp if not (mod == 0 and rm == 6) else 0)) & 0xFFFF

    def read(cpu):
        s, mem = cpu.s, cpu.mem
        if mod == 3:
            regs = (s.ax, s.cx, s.dx, s.bx, s.sp, s.bp, s.si, s.di)
            tgt = regs[rm] & 0xFFFF
            return "%04X:%04X" % (s.cs & 0xFFFF, tgt)
        # memory operand: displacement bytes follow the modrm in code
        dlen = {0: 0, 1: 1, 2: 2}[mod] if not (mod == 0 and rm == 6) else 2
        disp = 0
        if dlen:
            disp = mem.rb(s.cs, (s.ip + 2) & 0xFFFF)
            if dlen == 2:
                hi = mem.rb(s.cs, (s.ip + 3) & 0xFFFF)
                disp |= hi << 8
            elif disp & 0x80:
                disp -= 0x100
        seg, off = ea(s, mem, disp)
        if op_kind in ("call_far_ind", "jmp_far_ind"):
            toff = mem.rw(seg, off)
            tseg = mem.rw(seg, (off + 2) & 0xFFFF)
            return "%04X:%04X" % (tseg & 0xFFFF, toff & 0xFFFF)
        tgt = mem.rw(seg, off)
        return "%04X:%04X" % (s.cs & 0xFFFF, tgt & 0xFFFF)

    return read


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--demo", default=str(DEFAULT_DEMO[-1]) if DEFAULT_DEMO else None)
    ap.add_argument("--boundaries", type=int, default=None)
    args = ap.parse_args(argv)
    if not args.demo:
        raise SystemExit("no canonical demo found under artifacts/demos")

    playback = InputDemoPlayback.load(args.demo)
    end = int(playback.manifest.get("end_boundary") or 0)
    total = args.boundaries if args.boundaries is not None else end + 64

    if playback.is_cold_start:
        rt = create_lemmings_runtime(str(EXE), game_root=str(GAME_ROOT),
                                     install_replacements=False,
                                     feed_boot_menu=True)
    else:
        rt = load_lemmings_snapshot(str(EXE), playback.snapshot_path(),
                                    game_root=str(GAME_ROOT))

    sites = _collect_sites()
    observed: dict[str, dict] = {s["site"]: {} for s in sites.values()}
    boundary = [0]

    for addr, meta in sites.items():
        reader = _target_reader(meta["modrm"], meta["kind"])

        def probe(cpu, _reader=reader, _key=meta["site"]):
            tgt = _reader(cpu)
            rec = observed[_key].setdefault(
                tgt, {"count": 0, "first_boundary": boundary[0]})
            rec["count"] += 1
            interpret_current_instruction_without_hook(cpu)

        probe.owns_time = True
        rt.cpu.replacement_hooks[addr] = probe
        rt.cpu.hook_names.setdefault(addr, "probe_indirect_%04X" % addr[1])

    print(f"probing {len(sites)} indirect sites over {total} boundaries "
          f"(demo {Path(args.demo).name})", flush=True)
    for b in range(total):
        boundary[0] = b
        playback.apply_to_runtimes(b, (rt,))
        tick_clock.advance_boundary(rt)
        if b and b % 100 == 0:
            hits = sum(r["count"] for site in observed.values() for r in site.values())
            print(f"  b{b}: mode={rt.dos.video_mode & 0x7F:02X} hits={hits}", flush=True)

    report = []
    for addr in sorted(sites):
        meta = sites[addr]
        tgts = observed[meta["site"]]
        report.append({**meta,
                       "targets": {k: tgts[k] for k in sorted(tgts)},
                       "target_count": len(tgts)})
        print(f"{meta['site']} {meta['kind']:<14} -> "
              f"{sorted(tgts) if tgts else 'NEVER EXECUTED'}")
    OUT.write_text(json.dumps(
        {"_notice": "GENERATED by lemmings/probe_indirect.py -- per-site "
                    "dynamic-target evidence from the canonical demo on the "
                    "interpreted oracle.  Regenerate; do not hand-edit.",
         "demo": Path(args.demo).name, "boundaries": total,
         "sites": report}, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
