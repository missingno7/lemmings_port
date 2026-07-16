"""acceptance_vmless.py — the M2 gate: strict-VMless AND EXE-independent.

Replays the recorded cold2 demo two ways and requires them to agree:

  * ORACLE   — the interpreted original, booted from vgalemmi.exe (build-time
               truth; this side is allowed the EXE, it IS the oracle);
  * CANDIDATE — the strict-VMless runtime booted from the GENERATED data-only
               boot image (``generated/vmless_boot``): no EXE, the full lifted
               corpus, the interpreter poison armed from instruction zero, and
               the file-access guard active for the whole run.

Because the candidate's recovered code is ZEROED in the image (poison), the two
memory images differ exactly on the poisoned ranges by construction; the
comparison masks those ranges and requires byte-exact agreement everywhere else
(CPU state + all non-code memory), at every tick boundary, all the way to
gameplay (mode 0Dh).

Pass criteria (all): the demo reaches gameplay; masked state is byte-exact at
every boundary; the poison never trips (zero interpreted instructions from the
post-decompression entry); no VMlessViolation (the guard never had to fire).
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import os

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dos_re"))
os.environ.setdefault("DOSRE_OPL3_BACKEND", "fast")

from dos_re.input_demo import InputDemoPlayback  # noqa: E402
from lemmings.runtime import create_lemmings_runtime  # noqa: E402
from lemmings.vmless_boot import (  # noqa: E402
    BOOT_DIR, load_vmless_boot, load_manifest, exe_access_guard_from_manifest,
    independence_report)
from lemmings import tick_clock  # noqa: E402

DEMO = ROOT / "artifacts" / "demos" / "demo_l1_dig_nuke_cold2_20260715_181148"
GAME_ROOT = ROOT / "assets"


def _poison_mask(manifest: dict) -> bytes:
    mask = bytearray(b"\xff" * 0x100000)
    for start, length in manifest["poison"]["ranges"]:
        for i in range(start, start + length):
            mask[i] = 0
    return bytes(mask)


def _digest(rt, mask: bytes) -> str:
    h = hashlib.sha1()
    h.update(repr(rt.cpu.s.snapshot()).encode())
    h.update(bytes(a & m for a, m in zip(rt.cpu.mem.data, mask)))
    return h.hexdigest()


def main() -> int:
    if not BOOT_DIR.is_dir():
        raise SystemExit(f"no boot image at {BOOT_DIR} -- build it first:\n"
                         f"    python scripts/build_vmless_boot_image.py")
    manifest = load_manifest(BOOT_DIR)
    mask = _poison_mask(manifest)

    print("M2 acceptance: strict-VMless + EXE-independent")
    print(independence_report(manifest, exe_present_at_runtime=False))
    print()

    # Oracle side (interpreted, from the EXE — the build-time truth).
    ref = create_lemmings_runtime(str(GAME_ROOT / "vgalemmi.exe"),
                                  game_root=str(GAME_ROOT),
                                  install_replacements=False, feed_boot_menu=True)
    pb = InputDemoPlayback.load(DEMO)

    # Candidate side (EXE-free boot image, wall armed, guard on) — the whole
    # candidate run happens inside the file-access guard.
    with exe_access_guard_from_manifest(manifest):
        cand, _ = load_vmless_boot(BOOT_DIR, game_root=str(GAME_ROOT),
                                   install_graph=True, arm_wall=True)
        end = int(pb.manifest.get("end_boundary") or 0) + 16
        modes: set[int] = set()
        print(f"replaying cold2 demo, {end} boundaries, poison armed from step 0")
        for b in range(end):
            pb.apply_to_runtimes(b, (ref, cand))
            try:
                tick_clock.advance_boundary(ref)
                tick_clock.advance_boundary(cand)
            except RuntimeError as e:
                if "VMLESS WALL" in str(e):
                    print(f"FAIL: poison tripped at boundary {b} -- the corpus "
                          f"does not cover an address:\n  {e}")
                    return 5
                raise
            m = ref.dos.video_mode & 0x7F
            if m not in modes:
                modes.add(m)
                print(f"  b{b}: mode {m:02X}")
            if _digest(ref, mask) != _digest(cand, mask):
                print(f"FAIL: masked state divergence at boundary {b} "
                      f"(ref@{ref.cpu.s.cs:04X}:{ref.cpu.s.ip:04X} "
                      f"cand@{cand.cpu.s.cs:04X}:{cand.cpu.s.ip:04X})")
                return 2

    if 0x0D not in modes:
        print("FAIL: gameplay (mode 0Dh) not reached")
        return 3
    print(f"\nM2 ACCEPTANCE PASS: cold2 demo to gameplay, {end} boundaries "
          f"masked-clean vs the interpreted oracle; EXE-free boot image; "
          f"interpreter poison never tripped; file-access guard never fired.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
