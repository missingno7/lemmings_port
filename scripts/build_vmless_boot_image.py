"""build_vmless_boot_image.py -- the Lemmings recovery-pipeline build step that
turns the original binary into a GENERATED, DATA-ONLY boot image the strict-
VMless runtime loads *instead of* the executable.

    the EXE goes into the recovery pipeline;
    generated host code and data come out;
    the VMless runtime never sees the EXE again.

This is the ONLY tool in the tree that is allowed to read ``vgalemmi.exe`` on
the VMless path, and it runs at BUILD time, never at play time (dos_re/docs/
dos_re_2.0.md section 1a').  The generic machinery -- poisoning the recovered
code ranges, scrubbing the EXE path, writing the provenance manifest -- lives
in :mod:`dos_re.bootimage`; this script contributes only the Lemmings
knowledge:

  * boot the interpreted runtime for ``vgalemmi.exe`` and run the LOADER
    (PKLITE self-extractor + machine-type menu) to the canonical
    post-decompression entry (``lemmings.runtime.run_to_canonical_entry``);
  * the ``code_as_data`` recovery facts (ranges the game reads as data --
    e.g. the 1010:8343 self-checksum window) that the poison must PRESERVE.

Output: generated/vmless_boot/{memory_1mb.bin, state.json, manifest.json}.

Usage:
    python scripts/build_vmless_boot_image.py             # build generated/vmless_boot
    python scripts/build_vmless_boot_image.py --no-poison # staging only; fails the audit
    python scripts/build_vmless_boot_image.py --keep-code-as-data LINEAR:LEN,...
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import os

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dos_re"))
os.environ.setdefault("DOSRE_OPL3_BACKEND", "fast")

CODE_SEG = 0x1010                      # deterministic game code segment


def build(exe: Path, out_dir: Path, ir_path: Path, *, poison: bool,
          keep_code_as_data: list[tuple[int, int]]) -> dict:
    from dos_re.snapshot import write_snapshot
    from dos_re.bootimage import poison_snapshot_to_boot_image
    from lemmings.runtime import create_lemmings_runtime, run_to_canonical_entry
    from lemmings.facts import load_facts, code_as_data_ranges

    # Declared code_as_data recovery facts are always preserved; extra CLI ranges
    # add to them (the facts are the durable, evidence-backed source of truth).
    keep_code_as_data = list(code_as_data_ranges()) + list(keep_code_as_data)

    game_root = exe.parent
    print(f"[build] loading {exe.name} and running the loader "
          f"(PKLITE self-extractor + machine-type menu) to canonical entry...",
          flush=True)
    rt = create_lemmings_runtime(str(exe), game_root=str(game_root),
                                 install_replacements=False, feed_boot_menu=True)
    loader_instrs = run_to_canonical_entry(rt)
    s = rt.cpu.s
    if (s.cs & 0xFFFF) != CODE_SEG:
        raise SystemExit(f"loader did not reach the canonical entry (cs={s.cs:04X})")
    print(f"[build] canonical entry cs={s.cs:04X}:{s.ip:04X} ss={s.ss:04X} "
          f"after {loader_instrs} interpreted loader instructions.", flush=True)

    out_dir.mkdir(parents=True, exist_ok=True)
    write_snapshot(rt, out_dir, status="vmless-boot-canonical-entry",
                   steps=rt.cpu.instruction_count)

    return poison_snapshot_to_boot_image(
        out_dir, ir_path,
        source_exe=exe,
        code_seg=CODE_SEG,
        canonical_entry={
            "cs": s.cs, "ip": s.ip, "ss": s.ss, "sp": s.sp,
            "loader_instructions": loader_instrs,
            "note": "post-decompression game entry; PKLITE is the loader",
        },
        keep_code_as_data=keep_code_as_data,
        poison=poison,
        extra_manifest={
            "facts_fingerprint": hashlib.sha256(
                json.dumps(load_facts(), sort_keys=True).encode()).hexdigest()[:16],
        },
    )


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--exe", default=str(ROOT / "assets" / "vgalemmi.exe"))
    ap.add_argument("--out", default=str(ROOT / "generated" / "vmless_boot"))
    ap.add_argument("--ir", default=str(ROOT / "artifacts" / "lift" / "recovery_ir.json"))
    ap.add_argument("--no-poison", action="store_true",
                    help="capture the image WITHOUT zeroing code ranges "
                         "(staging/diagnosis only -- fails the artifact audit)")
    ap.add_argument("--keep-code-as-data", default="",
                    help="comma-separated LINEAR:LEN (hex) instruction ranges to "
                         "preserve as code_as_data instead of poisoning")
    args = ap.parse_args(argv)

    keep: list[tuple[int, int]] = []
    for tok in filter(None, (t.strip() for t in args.keep_code_as_data.split(","))):
        lin, length = tok.split(":", 1)
        keep.append((int(lin, 16), int(length, 16)))

    exe = Path(args.exe)
    if not exe.is_file():
        raise SystemExit(f"source EXE not found: {exe}")
    manifest = build(exe, Path(args.out), Path(args.ir),
                     poison=not args.no_poison, keep_code_as_data=keep)
    p = manifest["poison"]
    print(f"[build] wrote {args.out}")
    print(f"[build] poison={'ON' if p['enabled'] else 'OFF'}  "
          f"functions={p['censused_functions']}  "
          f"poisoned_bytes={p['poisoned_bytes']} in {p['poisoned_runs']} runs")
    print(f"[build] recovered code bytes still present in image: "
          f"{p['code_bytes_present_after']} "
          f"(was {p['code_bytes_present_before']} before poisoning)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
