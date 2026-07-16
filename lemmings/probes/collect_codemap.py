"""Collect Lemmings' observed code map: executed addresses + call targets.

Native-recovery pilot, iteration 0 (docs/lemmings/native_pilot.md).  Drives
the game boot -> menu -> briefing -> gameplay under a step wrapper that
records:

  * every executed CS:IP (each step() start is an instruction boundary);
  * every dynamically observed CALL target (near E8, far 9A, indirect FF /2
    and FF /3 — indirect targets resolve at runtime, so dynamic observation
    catches what static analysis cannot);
  * ISR entries actually vectored into by INT instructions;
  * the final IVT (vectors pointing into game segments = installed ISRs).

Output: artifacts/codemap/observed.json + an end-of-run snapshot whose memory
image the census decodes from.  The step wrapper is the same proven pattern
as dos_re/tools/pm_census.py's counting_step, extended for real mode.

Usage (from the repo root):
    python lemmings/probes/collect_codemap.py [--gameplay-frames 800]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dos_re"))

from dos_re.cpu import HaltExecution  # noqa: E402
from dos_re.interrupts import deliver_interrupt, deliver_scancode  # noqa: E402
from dos_re.snapshot import write_snapshot  # noqa: E402

from lemmings.runtime import create_lemmings_runtime  # noqa: E402

_PREFIXES = {0x26, 0x2E, 0x36, 0x3E, 0xF0, 0xF2, 0xF3}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--gameplay-frames", type=int, default=800)
    ap.add_argument("--out-dir", default="artifacts/codemap")
    args = ap.parse_args(argv)

    rt = create_lemmings_runtime("assets/vgalemmi.exe", game_root="assets",
                                 install_replacements=False)
    cpu, dos, mem = rt.cpu, rt.dos, rt.cpu.mem
    data = mem.data

    executed: set[tuple[int, int]] = set()
    call_targets: Counter = Counter()
    int_entries: set[tuple[int, int]] = set()
    indirect_sites: set[tuple[int, int]] = set()

    base_step = cpu.step
    pending = [0, None]  # kind (0 none, 1 call, 2 int-expect), payload

    def collecting_step() -> None:
        s = cpu.s
        cs, ip = s.cs & 0xFFFF, s.ip & 0xFFFF
        executed.add((cs, ip))
        # Peek the opcode (skipping prefixes) to classify call/int sites.
        a = ((cs << 4) + ip) & 0xFFFFF
        op = data[a]
        n = 0
        while op in _PREFIXES and n < 4:
            a = (a + 1) & 0xFFFFF
            op = data[a]
            n += 1
        kind = 0
        payload = None
        if op == 0xE8 or op == 0x9A:
            kind = 1
        elif op == 0xFF:
            reg = (data[(a + 1) & 0xFFFFF] >> 3) & 7
            if reg in (2, 3):
                kind = 1
                indirect_sites.add((cs, ip))
        elif op == 0xCD:
            # Expected fall-through address if the INT is Python-serviced.
            kind = 2
            payload = (cs, (ip + n + 2) & 0xFFFF)
        base_step()
        if kind == 1:
            call_targets[(s.cs & 0xFFFF, s.ip & 0xFFFF)] += 1
        elif kind == 2:
            after = (s.cs & 0xFFFF, s.ip & 0xFFFF)
            if after != payload:
                int_entries.add(after)

    cpu.step = collecting_step

    t0 = time.time()

    def log(msg: str) -> None:
        print("[%6.1fs] instr=%d %s" % (time.time() - t0,
                                        cpu.instruction_count, msg))
        sys.stdout.flush()

    def frames(n: int, irqs: int = 2, steps: int = 50_000) -> None:
        for _ in range(n):
            for _ in range(irqs):
                deliver_interrupt(rt, 0x08)
            cpu.run(steps)

    def tap(scan: int) -> None:
        deliver_scancode(rt, scan)          # make
        frames(3)
        deliver_scancode(rt, scan | 0x80)   # break
        frames(3)

    try:
        # Boot: text menu (keys pre-queued by the adapter) -> graphics.
        for _ in range(20):
            cpu.run(250_000)
            if dos.video_mode not in (0x03, 0x07):
                break
        log("graphics mode %02X" % dos.video_mode)

        frames(250)                    # main menu draws, idles
        log("menu idle done; pressing F1 (1 PLAYER)")
        tap(0x3B)                      # F1
        frames(200)
        log("post-F1 mode=%02X; pressing SPACE + click for briefing" % dos.video_mode)
        tap(0x39)                      # SPACE
        dos.set_mouse_norm(0.5, 0.5, 0x01)   # hold left button
        frames(30)
        dos.set_mouse_norm(0.5, 0.5, 0x00)
        # Wait for gameplay (mode 0Dh); retry the click a few times if needed.
        for attempt in range(6):
            frames(60)
            if (dos.video_mode & 0x7F) == 0x0D:
                break
            dos.set_mouse_norm(0.5, 0.5, 0x01)
            frames(20)
            dos.set_mouse_norm(0.5, 0.5, 0x00)
        log("mode=%02X after briefing (attempts used: gameplay=%s)"
            % (dos.video_mode, (dos.video_mode & 0x7F) == 0x0D))

        # Gameplay: lemmings spawn, fall, walk.  Move the cursor around a bit
        # so cursor/scroll paths run; no skill assignments yet (ledger notes
        # the corpus blind spot).
        gp = args.gameplay_frames
        for i in range(gp):
            for _ in range(2):
                deliver_interrupt(rt, 0x08)
            if i % 100 == 0:
                u = 0.2 + 0.6 * ((i // 100) % 5) / 4.0
                dos.set_mouse_norm(u, 0.4, 0x00)
            cpu.run(50_000)
            if i % 200 == 0:
                log("gameplay frame %d mode=%02X" % (i, dos.video_mode))

        # Exit the level (ESC) to capture the level-exit transition.
        log("sending ESC to exit level")
        tap(0x01)
        frames(200)
        log("post-ESC mode=%02X" % dos.video_mode)
    except HaltExecution:
        log("HALT (game exited) -- keeping what we collected")
    except Exception as e:  # noqa: BLE001 — a collector must never lose its data
        log("DRIVE FAILED (%s: %s) -- dumping what we collected anyway"
            % (type(e).__name__, str(e)[:120]))
    finally:
        cpu.step = base_step

    # Final IVT: vectors pointing into segments we executed = installed ISRs.
    exec_segs = {cs for cs, _ in executed}
    ivt = {}
    for vec in range(256):
        off = mem.rw(0, vec * 4)
        seg = mem.rw(0, vec * 4 + 2)
        if seg in exec_segs and (seg, off) != (0, 0):
            ivt["%02X" % vec] = "%04X:%04X" % (seg, off)

    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    fmt = lambda t: "%04X:%04X" % t  # noqa: E731
    payload = {
        "instruction_count": cpu.instruction_count,
        "executed": sorted(fmt(t) for t in executed),
        "call_targets": {fmt(t): c for t, c in sorted(call_targets.items())},
        "int_entries": sorted(fmt(t) for t in int_entries),
        "indirect_call_sites": sorted(fmt(t) for t in indirect_sites),
        "ivt_game_vectors": ivt,
        "final_video_mode": dos.video_mode,
    }
    (out / "observed.json").write_text(json.dumps(payload, indent=1))
    write_snapshot(rt, str(out / "end_snapshot"), status="codemap_end",
                   steps=cpu.instruction_count)
    log("wrote %s: %d executed addrs, %d call targets, %d int entries, "
        "%d indirect sites, %d game vectors"
        % (out / "observed.json", len(executed), len(call_targets),
           len(int_entries), len(indirect_sites), len(ivt)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
