"""Mechanical VMless reachable-graph closure (dos_re_2.0.md §1a; owner-ratified
2026-07-17): replay the declared demos with the interpreter-frontier collector
armed from the canonical post-decompression entry, record every dynamic
interior arrival, census it, regenerate from the recovery IR, and repeat until
DRY — zero interpreted arrivals.

This is reusable tooling, NOT manual edits to generated modules.  Discovered
targets persist to ``artifacts/lift/dynamic_targets.json`` with evidence:
address, transition kind, source site, containing function, and the demos in
which it was observed.  The census additions feed the standard pipeline
(irgen -> liftemit --from-ir -> liftlink), so the closure is fully
regeneratable.

The VMless wall holds FROM THE CANONICAL POST-DECOMPRESSION ENTRY: the PKLITE
self-extractor is the loader that materializes the original game image, not
part of the recovered runtime (a native port loads recovered data through a
host loader instead).  The candidate interprets ONLY the loader phase; the
collector/poison arm the instant execution first reaches the game code
segment with the game's own stack.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dos_re"))

EXE = ROOT / "assets" / "vgalemmi.exe"
GAME_ROOT = ROOT / "assets"
LIFT = ROOT / "lemmings" / "lifted" / "functions"
ENTRIES = ROOT / "artifacts" / "lift" / "entries.txt"
IR = ROOT / "artifacts" / "lift" / "recovery_ir.json"
HEADS = ROOT / "artifacts" / "lift" / "boundary_heads.txt"
DYN = ROOT / "artifacts" / "lift" / "dynamic_targets.json"
SNAP = ROOT / "artifacts" / "snapshots"
DEMOS = ROOT / "artifacts" / "demos"

GAME_SEGS = (0x1010, 0x2911, 0xF000)
BOOT_SS = 0x180F   # PKLITE boot stack — the loader phase

#: durable log of code entries discovered by LIVE PLAY (crash-snapshot
#: UnknownDispatchTarget witnesses): dynamic-dispatch / jump-table targets a
#: human reached that the recorded demo corpus never exercises.  Committed so
#: the coverage survives a from-scratch regeneration; new witnesses append via
#: ``ingest_witnesses`` below.  Each is verified to DECODE at lift time (irgen
#: refuses garbage), so a genuine divergence cannot silently add a bad entry.
LIVE_PLAY_ENTRIES = ROOT / "artifacts" / "lift" / "live_play_entries.txt"
CRASH_DIR = ROOT / "generated"


def _census() -> set[str]:
    return {l.strip().upper() for l in ENTRIES.read_text().splitlines()
            if l.strip() and not l.startswith("#")}


def _arm_at_canonical(rt) -> None:
    """Run the loader (interpreter) to the canonical post-decompression entry,
    then the collector/poison take over — the point the strict VMless
    candidate starts (lemmings.runtime.run_to_canonical_entry, the one
    definition of that seam)."""
    from lemmings.runtime import run_to_canonical_entry
    run_to_canonical_entry(rt)


def _install(rt, frontier):
    from dos_re.lift.install import install_vmless_graph
    install_vmless_graph(rt.cpu, str(LIFT))
    rt._vmless_boundary_observers = True
    rt.cpu.interp_forbidden = True
    rt.cpu.interp_frontier = frontier


def _collect_snapshot(name: str, n: int, frontier: set) -> None:
    from lemmings.runtime import load_lemmings_snapshot
    from lemmings.tick_clock import advance_boundary
    rt = load_lemmings_snapshot(str(EXE), str(SNAP / name), game_root=str(GAME_ROOT))
    _install(rt, frontier)
    _arm_at_canonical(rt)
    for _ in range(n):
        advance_boundary(rt)


def _collect_demo(demo_dir: Path, frontier: set) -> None:
    from dos_re.input_demo import InputDemoPlayback
    from lemmings.runtime import create_lemmings_runtime, load_lemmings_snapshot
    from lemmings.tick_clock import advance_boundary
    pb = InputDemoPlayback.load(demo_dir)
    if pb.is_cold_start:
        rt = create_lemmings_runtime(str(EXE), game_root=str(GAME_ROOT),
                                     install_replacements=False, feed_boot_menu=True)
    else:
        rt = load_lemmings_snapshot(str(EXE), pb.snapshot_path(), game_root=str(GAME_ROOT))
    _install(rt, frontier)
    _arm_at_canonical(rt)
    end = int(pb.manifest.get("end_boundary") or 0) + 64
    for b in range(end):
        pb.apply_to_runtimes(b, (rt,))
        advance_boundary(rt)


#: DISCOVERY corpus — a broad, SHORT sweep of post-decompression snapshots
#: (dynamic targets surface within a few boundaries; the full demo is the
#: acceptance, not the discovery driver).  DEMOS drive the final verification.
DECL_SNAPSHOTS = [("gameplay_settled", 30), ("gameplay_start", 30),
                  ("drive_title", 20), ("cap_1", 20), ("cap_2", 20),
                  ("cap_3", 20), ("at_flip", 20), ("continue_test", 20),
                  ("play_test", 20), ("probe_gfx", 20)]
DECL_DEMOS = ["demo_l1_dig_nuke_cold2_20260715_181148"]


def _reduce_to_leaders(frontier: set[tuple[int, int]]) -> set[tuple[int, int]]:
    """Keep only CONTROL-FLOW ENTRY points: an interpreted address that some
    OTHER interpreted address falls through to sequentially is an interior of
    the same stretch — once the leader is censused and lifted, its body covers
    the interior.  Censusing only leaders (jump-table / computed-call landing
    points, IRET/return continuations) avoids bloating the corpus with one
    module per interpreted instruction."""
    from dos_re.lift.decode import decode_one
    from lemmings.runtime import load_lemmings_snapshot
    rt = load_lemmings_snapshot(str(EXE), str(SNAP / "gameplay_settled"),
                                game_root=str(GAME_ROOT))
    mem = rt.cpu.mem
    fallen_into: set[tuple[int, int]] = set()
    for cs, ip in frontier:
        try:
            inst = decode_one(lambda off: mem.rb(cs, off & 0xFFFF), ip)
        except Exception:  # noqa: BLE001
            continue
        # a sequential (non-transfer) instruction falls through to next_ip
        if inst.kind in ("seq", "call", "call_far", "call_ind", "int"):
            fallen_into.add((cs, inst.next_ip))
    return {a for a in frontier if a not in fallen_into}


#: gap snapshots -- saved automatically by the player on a live-play
#: VMLESS WALL VIOLATION.  Every one of them IS discovery corpus: the closure
#: replays it and covers whatever live play reached beyond the declared demos.
#: Only WALL-VIOLATION snapshots qualify: the player also saves gap snapshots
#: for ordinary exits ("program halted") and unrelated historical crashes --
#: replaying those is meaningless (an exit snapshot exits immediately).
def _wall_violation_gaps() -> list[Path]:
    out = []
    for d in sorted(ROOT.glob("artifacts/gap_snapshot_lemmings-vmless_*")):
        try:
            status = json.loads((d / "state.json").read_text(
                encoding="utf-8")).get("status", "")
        except Exception:  # noqa: BLE001 -- unreadable snapshot: not corpus
            continue
        if "VMLESS WALL VIOLATION" in status:
            out.append(d)
    return out


GAPS = _wall_violation_gaps()
GAP_BOUNDARIES = 60


def _collect_gap_snapshot(snap_dir: Path, n: int,
                          frontier: set[tuple[int, int]]) -> None:
    """Collect frontier from a gap snapshot under STRICT poison.

    A gap snapshot was saved by the POISONED runtime, so its recovered code
    ranges are zeroed -- the diagnostic collect-and-interpret mode must never
    run there (interpreting zeroed bytes executes garbage and pollutes the
    frontier with junk arrivals).  Instead the run keeps ``interp_forbidden``
    STRICT and harvests exactly one sound address per pass from the wall
    violation itself; the loop converges one regeneration round per arrival,
    every recorded address evidence-backed by a real execution."""
    import re
    from dos_re.cpu import HaltExecution
    from dos_re.lift.install import install_vmless_graph
    from lemmings.runtime import load_lemmings_snapshot
    from lemmings.tick_clock import advance_boundary
    rt = load_lemmings_snapshot(str(EXE), str(snap_dir), game_root=str(GAME_ROOT))
    install_vmless_graph(rt.cpu, str(LIFT))
    rt._vmless_boundary_observers = True
    rt.cpu.code_poisoned = True          # snapshot carries poisoned code ranges
    rt.cpu.interp_forbidden = True       # STRICT: no diagnostic interpretation
    try:
        for _ in range(n):
            advance_boundary(rt)
    except HaltExecution:
        pass    # the game exited to DOS during the idle replay -- end of run
    except RuntimeError as e:
        m = re.search(r"instruction at ([0-9A-Fa-f]{4}):([0-9A-Fa-f]{4})", str(e))
        if not m or "VMLESS WALL" not in str(e):
            raise
        frontier.add((int(m.group(1), 16), int(m.group(2), 16)))


def collect_frontier() -> set[tuple[int, int]]:
    frontier: set[tuple[int, int]] = set()
    for name, n in DECL_SNAPSHOTS:
        if (SNAP / name).is_dir():
            _collect_snapshot(name, n, frontier)
    for d in DECL_DEMOS:
        p = DEMOS / d
        if p.is_dir():
            _collect_demo(p, frontier)
    for g in GAPS:
        _collect_gap_snapshot(g, GAP_BOUNDARIES, frontier)
    game = {(cs, ip) for cs, ip in frontier if cs in GAME_SEGS}
    return _reduce_to_leaders(game)


DISPATCH = ROOT / "artifacts" / "lift" / "dispatch_entries.txt"


def _containing(addr: tuple[int, int]) -> str | None:
    """The installed function whose scanned body already contains ``addr`` as
    an INTERIOR instruction (so ``addr`` shares its blocks) — or None if
    ``addr`` is genuinely uncovered code (a fresh entry)."""
    import re
    addr_re = re.compile(r"# ([0-9A-F]{4}):([0-9A-F]{4})  ")
    cs, ip = addr
    for path in LIFT.glob("lifted_*.py"):
        _, mcs, mip = path.stem.split("_")
        if (int(mcs, 16), int(mip, 16)) == addr:
            return None                 # it's already an entry
        addrs = {(int(a, 16), int(b, 16))
                 for a, b in addr_re.findall(path.read_text(encoding="utf-8"))}
        if addr in addrs:
            return f"{int(mcs,16):04X}:{int(mip,16):04X}"
    return None


def _write_lines(path: Path, keys) -> None:
    path.write_text("# generated by lemmings/close_corpus.py -- do not hand-edit\n"
                    + "\n".join(sorted(keys)) + "\n", encoding="utf-8")


def regenerate(link: bool = False) -> None:
    subprocess.run([sys.executable, str(ROOT / "dos_re/tools/irgen.py"),
                    "--exe", str(EXE), "--game-root", str(GAME_ROOT),
                    "--snapshot", str(SNAP / "gameplay_settled"),
                    "--entries-file", str(ENTRIES), "--boundary-heads", f"@{HEADS}",
                    "--dispatch-entries", f"@{DISPATCH}",
                    "--out", str(IR)], check=True, capture_output=True)
    subprocess.run([sys.executable, str(ROOT / "dos_re/tools/liftemit.py"),
                    "--from-ir", str(IR), "--emit-dir", str(LIFT),
                    "--boundary-heads", f"@{HEADS}",
                    "--dispatch-entries", f"@{DISPATCH}",
                    "--drop-dead-flags", "--require-vmless-wall"],
                   check=True, capture_output=True)
    if link:
        subprocess.run([sys.executable, str(ROOT / "dos_re/tools/liftlink.py"),
                        "--from-ir", str(IR), "--emit-dir", str(LIFT),
                        "--out-dir", str(LIFT), "--boundary-heads", f"@{HEADS}",
                        "--dispatch-entries", f"@{DISPATCH}", "--drop-dead-flags",
                        "--exclude-callees", f"@{ROOT/'artifacts/lift/keep_interpreted.txt'}",
                        "--json", str(ROOT / "artifacts/lift/link_report.json")],
                       check=True, capture_output=True)


def classify(addr: tuple[int, int]) -> dict:
    """Static provenance for a discovered dynamic target: which lifted
    function's scanned range contains it, and the indirect-transfer sites that
    could reach it (the transition kind)."""
    import re
    cs, ip = addr
    key = f"{cs:04X}:{ip:04X}"
    containing = None
    kinds: set[str] = set()
    sites: list[str] = []
    ind_call = re.compile(r"# ([0-9A-F]{4}):([0-9A-F]{4})  [0-9a-f]+ +call r/m")
    ind_jmp = re.compile(r"# ([0-9A-F]{4}):([0-9A-F]{4})  [0-9a-f]+ +jmp r/m")
    iret_re = re.compile(r"# ([0-9A-F]{4}):([0-9A-F]{4})  [0-9a-f]+ +iret")
    addr_re = re.compile(r"# ([0-9A-F]{4}):([0-9A-F]{4})  ")
    for path in LIFT.glob("lifted_*.py"):
        _, mcs, mip = path.stem.split("_")
        src = path.read_text(encoding="utf-8")
        addrs = [(int(a, 16), int(b, 16)) for a, b in addr_re.findall(src)]
        if addr in addrs and (int(mcs, 16), int(mip, 16)) != addr:
            containing = f"{int(mcs,16):04X}:{int(mip,16):04X}"
        if ind_call.search(src):
            kinds.add("computed_call_target")
        if ind_jmp.search(src):
            kinds.add("jump_table_target")
    return {"address": key,
            "containing_function": containing,
            "transition_kinds": sorted(kinds) or ["indirect_transfer"]}


INDIRECT_EVIDENCE = ROOT / "artifacts" / "lift" / "indirect_sites.json"


def merge_probe_evidence(dyn: dict, dispatch_keys: set[str]) -> list[str]:
    """Fold the per-site dynamic-target evidence (lemmings/probe_indirect.py)
    into the same dispatch/census facts the VMless arrival discovery feeds:
    an observed jump-table/callback target interior to an existing function
    becomes a DISPATCH ENTRY (shares that function's recovered blocks); one
    outside every scan would be a fresh census entry (none expected -- the
    VMless closure already proved arrival coverage).  Targets outside the
    game segments (e.g. the BIOS dummy-IRET vector F000:FF53) are platform
    vectors, not game code -- the interrupt-frame tier's business."""
    if not INDIRECT_EVIDENCE.is_file():
        return []
    have = _census()
    added: list[str] = []
    doc = json.loads(INDIRECT_EVIDENCE.read_text(encoding="utf-8"))
    for site in doc.get("sites", []):
        for key in site.get("targets", {}):
            cs, ip = (int(x, 16) for x in key.split(":"))
            if cs not in GAME_SEGS:
                continue
            if key in have or key in dispatch_keys:
                continue
            container = _containing((cs, ip))
            rec = classify((cs, ip))
            rec.update(observed_in=f"indirect-site probe {site['site']} "
                                   f"({doc.get('demo', 'canonical demo')})",
                       round=-1)
            if container:
                rec["kind"] = "dynamic_dispatch_entry"
                rec["dispatch_into"] = container
                dispatch_keys.add(key)
                dyn[key] = rec
                added.append(key)
            # a non-interior target would already be a census entry; the
            # VMless arrival closure guarantees coverage, so nothing else.
    return added


#: Skill-render callbacks dispatched through the computed ``call ax`` at
#: 706F:715B (ax = skill index -> a per-skill VGA-plane render routine, all
#: sharing the ``push ds; ... mov dx,03C4; mov ax,0F02`` prologue).  The
#: l1_dig_nuke demo only exercises dig + nuke, so the demo-driven arrival
#: discovery finds 4 of the 9 (6170/65D8/6957/6BDB); the other 5 surface only
#: under LIVE PLAY with the remaining skills (crash witnesses 6817 & 6CFC,
#: plus the family scan of the 6000-6E00 code region).  These are real,
#: verified game-code entries (byte-identical prologues), so they are
#: DECLARED here -- a full regeneration always covers the whole family and
#: live play never trips the UnknownDispatchTarget witness on a valid skill.
SKILL_CALLBACK_ENTRIES = ("1010:64D9", "1010:66D7", "1010:6817",
                          "1010:6A97", "1010:6CFC")

#: DECLARED live-play coverage: code entries first surfaced by an actual play
#: session as an UnknownDispatchTarget witness, then confirmed as real game
#: code (a valid jump-table trampoline / dynamic target the demo corpus never
#: reaches).  ingest_witnesses() auto-discovers these into the local
#: artifacts/lift/live_play_entries.txt for iteration, but that tree is
#: git-ignored (rights-conservative) -- so a CONFIRMED witness is promoted to
#: this tracked tuple, the durable source of truth that survives a clean
#: checkout.  1010:503B: `lea si,[4DEF]; jmp 4D49` trampoline between 5028/5042.
LIVE_PLAY_WITNESS_ENTRIES = ("1010:503B",)


def ingest_witnesses() -> list[str]:
    """Fold live-play crash-snapshot witnesses (generated/cpuless_crash_*/)
    into the durable live_play_entries.txt.  Returns the NEW game-segment
    code targets added this run.  A crash's witness key looks like
    'dyn 1010:503B' / 'ivec 2911:0000' -- we take the CS:IP and keep only
    game-code segments (a platform/BIOS target is not game code)."""
    import re
    have = set()
    if LIVE_PLAY_ENTRIES.is_file():
        have = {l.strip().upper() for l in LIVE_PLAY_ENTRIES.read_text().splitlines()
                if l.strip() and not l.startswith("#")}
    found = set()
    for cj in sorted(CRASH_DIR.glob("cpuless_crash_*/crash.json")):
        try:
            info = json.loads(cj.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001 -- a half-written crash file is skipped
            continue
        key = (info.get("witness") or {}).get("key") or ""
        m = re.search(r"([0-9A-Fa-f]{4}):([0-9A-Fa-f]{4})", key)
        if not m:
            continue
        cs, ip = int(m.group(1), 16), int(m.group(2), 16)
        if cs in GAME_SEGS and cs != 0xF000:      # F000 = BIOS, not game code
            found.add("%04X:%04X" % (cs, ip))
    new = sorted(found - have)
    if new or (found and not LIVE_PLAY_ENTRIES.is_file()):
        LIVE_PLAY_ENTRIES.parent.mkdir(parents=True, exist_ok=True)
        LIVE_PLAY_ENTRIES.write_text(
            "# GENERATED by lemmings/close_corpus.ingest_witnesses -- code\n"
            "# entries discovered by LIVE PLAY (crash-snapshot witnesses).\n"
            + "\n".join(sorted(have | found)) + "\n", encoding="utf-8")
    return new


def main() -> int:
    new_w = ingest_witnesses()
    if new_w:
        print(f"live-play witnesses ingested: +{len(new_w)} {new_w}", flush=True)
    dyn: dict[str, dict] = {}
    if DYN.is_file():
        dyn = {r["address"]: r for r in json.loads(DYN.read_text()).get("targets", [])}
    dispatch_keys: set[str] = set()
    if DISPATCH.is_file():
        dispatch_keys = {l.strip().upper() for l in DISPATCH.read_text().splitlines()
                         if l.strip() and not l.startswith("#")}
    else:
        _write_lines(DISPATCH, dispatch_keys)

    # DECLARED coverage the demo corpus doesn't reach: the skill-callback
    # family + confirmed live-play witnesses (both tracked-source constants,
    # durable across a clean checkout) plus any not-yet-promoted entries in the
    # local witness log.  Merge into the census so a full regeneration lifts +
    # promotes them.
    have = _census()
    declared = set(SKILL_CALLBACK_ENTRIES) | set(LIVE_PLAY_WITNESS_ENTRIES)
    if LIVE_PLAY_ENTRIES.is_file():
        declared |= {l.strip().upper() for l in LIVE_PLAY_ENTRIES.read_text().splitlines()
                     if l.strip() and not l.startswith("#")}
    decl = sorted(declared - have)
    if decl:
        print(f"declared coverage entries: +{len(decl)} {decl}", flush=True)
        ENTRIES.write_text("\n".join(sorted(have | declared)) + "\n")
        regenerate()

    probe_added = merge_probe_evidence(dyn, dispatch_keys)
    if probe_added:
        print(f"probe evidence: +{len(probe_added)} dispatch entries "
              f"{probe_added}", flush=True)
        _write_lines(DISPATCH, dispatch_keys)
        regenerate()

    # STATIC CALL CLOSURE: every direct near-call target in the IR must be a
    # census entry (a gap here is a function the arrival discovery never saw
    # because its only caller was itself outside the graph -- e.g. an ISR's
    # subroutine).  Purely static, no evidence needed.
    if IR.is_file():
        irdoc = json.loads(IR.read_text(encoding="utf-8"))
        have = _census()
        missing = sorted({
            "%s:%04X" % (key.split(":")[0], int(i["target"], 16))
            for key, rec in irdoc["functions"].items()
            for b in rec["blocks"] for i in b["instructions"]
            if i.get("kind") == "call" and "target" in i
        } - have)
        if missing:
            print(f"static call closure: +{len(missing)} census entries "
                  f"{missing}", flush=True)
            ENTRIES.write_text("\n".join(sorted(have | set(missing))) + "\n")
            regenerate()

    for rnd in range(24):
        frontier = collect_frontier()
        have = _census()
        known = have | dispatch_keys
        new = sorted(f"{cs:04X}:{ip:04X}" for cs, ip in frontier
                     if f"{cs:04X}:{ip:04X}" not in known)
        print(f"round {rnd}: census={len(have)} dispatch={len(dispatch_keys)}  "
              f"new dynamic arrivals={len(new)}", flush=True)
        if not new:
            print("DRY: zero uncovered dynamic arrivals across the discovery corpus")
            break
        # Classify each: interior of an existing function -> DISPATCH ENTRY
        # (shares that function's recovered blocks); else -> fresh CENSUS entry.
        as_dispatch, as_census = [], []
        for key in new:
            cs, ip = (int(x, 16) for x in key.split(":"))
            container = _containing((cs, ip))
            rec = classify((cs, ip))
            rec.update(observed_in="declared demos (discovery snapshots)", round=rnd)
            if container:
                rec["kind"] = "dynamic_dispatch_entry"
                rec["dispatch_into"] = container
                as_dispatch.append(key)
            else:
                rec["kind"] = "fresh_reachable_entry"
                as_census.append(key)
            dyn[key] = rec
        print(f"  dispatch entries (shared blocks): {len(as_dispatch)}; "
              f"fresh census entries: {len(as_census)}", flush=True)
        if as_dispatch:
            print("   dispatch:", as_dispatch[:12], flush=True)
        if as_census:
            print("   census:", as_census[:12], flush=True)
        dispatch_keys |= set(as_dispatch)
        _write_lines(DISPATCH, dispatch_keys)
        if as_census:
            ENTRIES.write_text("\n".join(sorted(have | set(as_census))) + "\n")
        regenerate()

    print("final link pass...", flush=True)
    regenerate(link=True)
    DYN.write_text(json.dumps(
        {"note": "AUTOGENERATED by lemmings/close_corpus.py -- dynamic-target "
                 "recovery data (evidence-backed).  Each target is a dynamic "
                 "dispatch entry (shares an existing function's blocks) or a "
                 "fresh reachable entry.  Regenerate; do not hand-edit.",
         "targets": [dyn[k] for k in sorted(dyn)]}, indent=1) + "\n")
    print(f"persisted {len(dyn)} dynamic targets -> {DYN}")
    print(f"final: census={len(_census())} entries, "
          f"dispatch={len(dispatch_keys)} shared-block entries")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
