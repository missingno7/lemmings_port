# Counterfactual VMless consolidation audit (2026-07-16)

Ownership cleanup between the accepted strict-VMless milestone (M2) and the
CPUless work (M3).  The test applied throughout: *if another DOS game could
use it unchanged, it belongs in `dos_re`; if the value, evidence, recording,
address, format, or behavior is unique to Lemmings, it belongs here.*

Milestone re-verified with fresh runs before consolidating (not status
messages): 247/247 modules, `interp_one` call sites = 0 (AST count);
keep-interpreted queue EMPTY; poison armed from step 0 never tripped;
932-boundary cold2 demo masked-clean to gameplay vs the interpreted oracle;
independence lint + boot-image audit + 4/4 clean-room tests PASS.

## Output 1 -- Minimal Lemmings inputs required by an already-complete DOS_RE 2.0

| # | Input | Path | Content | Why Lemmings-specific | Consumed by | Origin | Needed at |
|---|---|---|---|---|---|---|---|
| 1 | Original executable | `assets/vgalemmi.exe` (user-supplied; sha256 `5e176d21...` recorded in the boot manifest) | the PKLITE-packed VGA build | it IS the game | irgen/lift pipeline + oracle + boot-image builder | supplied | build + verification only (never runtime) |
| 2 | Original data files | `assets/*.dat`, `*.inf` etc. | levels, graphics, music | game content | DOS file services (both oracle and VMless runtime) | supplied | build + verification + runtime |
| 3 | Boot selection + quirks | `lemmings/runtime.py` (`_MENU_KEYS`, `console_input_fallback`, INT 10h AH=25h no-op, `EXE_NAME`) | the machine-type-menu keystrokes ("1","1",RETURN...) and two nonstandard INT behaviours | this game's text-boot menu and its private sound-driver INT usage | `create_lemmings_runtime` (adapter) | discovered (bring-up) | build + verification |
| 4 | Canonical entry definition | `lemmings/runtime.py` (`CODE_SEG=0x1010`, `_PKLITE_BOOT_SS=0x180F`) | "post-decompression = CS 1010 with a non-PKLITE stack" | concrete segment values of THIS binary's load layout | `run_to_canonical_entry` (loader cut-off), boot-image builder | discovered | build |
| 5 | Census entries + dynamic-dispatch entries | `artifacts/lift/entries.txt`, `dispatch_entries.txt` (regenerable via codemap + `close_corpus.py`) | 247 entry addresses + 19 interior dispatch entries | concrete addresses of this binary | irgen -> IR -> emit/link | discovered (mechanical census; closure loop) | build (regenerable) |
| 6 | Boundary heads + kinds | `lemmings/input_waits.py` (`INPUT_WAIT_HEADS`, `HEAD_KINDS`: 7CE6/0171 frame_gate; 46D7/04AA/04BA/4453/4660/47A9/47B1 pacing_spin) | the addresses of this game's frame gates and wait spins, and which kind each is | concrete wait-loop addresses + their pacing semantics | emitted observers (irgen/liftemit `--boundary-heads`) + the tick clock's park costs | discovered (budget fail-loud + disassembly evidence) | build + runtime clock |
| 7 | code_as_data fact | `lemmings/recovery_facts/recovery_facts.json` (1010:8343 checksum window, linear 0x1198F len 10) | the self-checksum reads 10 code bytes as data | this binary's integrity check | boot-image poison (preserve range) | discovered (masked differential divergence at CS:83B8/83BD) | build |
| 8 | Resolved-wait provenance | `recovery_facts.json` `resolved_facts` (1010:03E7 calibration) | why the speed-calibration wait needed the observer capability | this game's timer-calibration idiom | humans/agents (provenance); queue mechanics | discovered | documentation |
| 9 | Recorded input demo | `artifacts/demos/demo_l1_dig_nuke_cold2_*` (memory snapshot + 194 events, end_boundary 916) | a real human playthrough to gameplay | the authoritative differential input for THIS game | verify_demo / acceptance_vmless | recorded | verification |
| 10 | Render decode config | `lemmings/render.py` | mode 10h/0Dh page/stride choices (44-byte stride, double-buffer select) | this game's video usage | the viewer frontends | discovered | runtime (presentation only) |

Everything else in the pilot is either generic framework capability (Output 2)
or generated output (`lemmings/lifted/`, `generated/`, `artifacts/lift/*.json`).

## Output 2 -- Generic VMless capabilities extracted from the Lemmings pilot

Already generic, living in `dos_re` (framework), consumed by thin Lemmings adapters:

| Capability | dos_re home | Status |
|---|---|---|
| MZ/PKLITE-era loading, real-mode VM, DOS/BIOS/video/audio machine | `dos_re/{memory,cpu,dos,runtime}.py` | generic (pre-dated pilot) |
| EXE-free runtime shell + headless snapshot restore | `dos_re/runtime_core.py`, `dos_re/snapshot_headless.py` | extracted this milestone |
| Census / decoder / CFG / recovery IR | `dos_re/lift/{decode,cfg,ir}.py`, `tools/{codemap,irgen}.py` | generic |
| Literal VMless emitter + boundary observers + resume entries + dead-flag elision + dispatch re-entries | `dos_re/lift/{emit,analyze}.py`, `tools/liftemit.py` (`--boundary-heads --dispatch-entries --drop-dead-flags --require-vmless-wall`) | generic (heads/entries are port inputs) |
| Structural near/far linking | `tools/liftlink.py` | generic |
| Graph install + resume-hook registration | `dos_re/lift/install.py` | generic |
| Interpreter poison + frontier collect + poisoned-code signature bypass | `cpu.interp_forbidden` / `interp_frontier` / `code_poisoned` (`dos_re/cpu.py`, `hooks.py`) | generic |
| Demo record/replay + lockstep multi-runtime application | `dos_re/input_demo.py` | generic |
| Auto-bisection of divergences | `tools/hook_bisect.py` (+ port driver) | generic |
| Data-only boot image build core (instruction-range poison, manifest, region map, EXE-path scrub) | `dos_re/bootimage.py` | extracted this milestone |
| EXE-independence runtime enforcement (violation type, file-access guard w/ hash defence, EXE-free boot, derived HOLDS banner) | `dos_re/independence.py` | extracted this milestone |
| Independence import-graph lint | `tools/lint_independence.py` | extracted this milestone (parameterized: --root/--forbidden/--local-prefix) |
| Boot-image audit (no bundled EXE, poison completeness, provenance) | `tools/audit_boot_image.py` | extracted this milestone |
| ASCII-console-output regression lint | `dos_re/tests/test_console_output_ascii.py` (+ per-port twin) | extracted this milestone |
| 2.0 starter scaffold | `tools/new_project.py` | new this milestone |

Still accidentally Lemmings-shaped (deliberately deferred, tests required before extraction):

| Capability | Current path | Deferred because | Extraction plan |
|---|---|---|---|
| Exact-park boundary clock (pass-counted parks, per-head kind costs, IRQ bursts at boundaries, observer-hook mode) | `lemmings/tick_clock.py` (mechanism) + `lemmings/input_waits.py` (config) | the scheduler seam is the most behavior-sensitive piece in the pilot; moving it mid-consolidation risks silent cadence changes | extract mechanism to `dos_re/boundary_clock.py` parameterized by a head registry (addresses+kinds from port facts); gate on the 932-boundary demo differential being byte-identical before/after; do this at the START of M3 (the CPUless scheduler work touches it anyway) |
| Dynamic-target closure loop | `lemmings/close_corpus.py` (loop is generic; snapshot/demo lists + paths are Lemmings config) | same pipeline-driver shape as the port's build scripts; low urgency | split into `dos_re/tools/close_corpus.py` (loop) + port config when a second port needs it |
| EGA mode-10h/0Dh frame decode | `lemmings/render.py` | partially generic (planar decode) but entangled with game page/stride choices | fold into the M5 video-adapter stage |

## Output 3 -- Mixed files and their splits

| File | Mix | Split performed / planned |
|---|---|---|
| `lemmings/vmless_boot.py` | generic guards + boot path + Lemmings paths/facts gate | DONE: mechanism -> `dos_re/independence.py`; file is now a ~55-line adapter (paths + facts skip) |
| `scripts/build_vmless_boot_image.py` | generic poison/manifest + Lemmings loader/facts | DONE: mechanism -> `dos_re/bootimage.py`; script is the Lemmings driver |
| `scripts/lint_vmless_independence.py`, `scripts/audit_vmless_boot_image.py` | generic checkers + Lemmings roots/paths | DONE: mechanisms -> `dos_re/tools/{lint_independence,audit_boot_image}.py`; scripts are config wrappers |
| `lemmings/tick_clock.py` + `input_waits.py` | generic park machinery + Lemmings head addresses | PLANNED (M3 start, demo-gated); the config half is already separated in `input_waits.py`/facts |
| `lemmings/close_corpus.py` | generic closure loop + Lemmings snapshot/demo config | PLANNED (on second-port demand) |

## Output 4 -- Minimal final lemmings_port

Current tree after this consolidation (matches the target shape; names differ
only where the layout doc already standardizes them):

```
lemmings_port/
├── dos_re/                  pinned framework submodule
├── assets/                  original files (git-ignored)
├── artifacts/demos/         recorded demos (git-ignored)
├── generated/vmless_boot/   data-only boot image (git-ignored, regenerable)
├── lemmings/
│   ├── lifted/functions/    GENERATED corpus (247 modules, regenerable)
│   ├── recovery_facts/      authored facts (code_as_data, resolved waits)
│   ├── runtime.py tick_clock.py render.py input_waits.py facts.py vmless_boot.py
│   ├── close_corpus.py bisect_driver.py probes/   (pilot tooling)
│   └── recovered/ model?/ native/ bridge/ codecs/  (stage stubs)
├── scripts/                 runners + gates (thin over dos_re)
├── tests/                   guardrails (layers, clean-room, ASCII)
├── docs/lemmings/           pilot ledgers (+ this audit)
├── README.md START_HERE.md AGENTS.md   short 2.0 pointers
└── MIGRATION.md             historical provenance
```

Removed in this consolidation: the inherited 1.0 method docs
(charter/lifecycle/methodology/roadmap/porting_new_game), `prompts/`,
`examples/`, and the dead template stubs (`frame_verify.py`,
`verification.py`, `pilot_drive.py`).  Generic method references
(pitfalls/cookbook/enhancements/post_endgame) moved to `dos_re/docs/`.
`hooks.py` remains only because the legacy hybrid tier still imports it;
it is pruned when that tier retires.

## Output 5 -- Reproduction contract

From a clean checkout (all generated output deleted):

```bash
git clone <lemmings_port> && cd lemmings_port
git submodule update --init --recursive          # pinned dos_re
# supply your legally owned game files into assets/ (vgalemmi.exe + data)

# 1. regenerate the lifted corpus from the binary + facts
python -c "import sys; sys.path[:0]=['.','dos_re']; \
           from lemmings.close_corpus import regenerate; regenerate(link=True)"
#    (irgen -> recovery_ir.json -> liftemit --from-ir -> liftlink --from-ir;
#     --require-vmless-wall enforces zero interp_one sites at build)

# 2. build the data-only boot image (the only step that reads the EXE on the VMless path)
python scripts/build_vmless_boot_image.py

# 3. strict wall checks
python scripts/lint_vmless_independence.py
python scripts/audit_vmless_boot_image.py
python -m pytest tests/ -q

# 4. replay the recorded demo (oracle differential, poison armed)
python scripts/acceptance_vmless.py

# 5. play, EXE-free
python scripts/play_vmless.py
```

Disposability was PROVEN during this audit: the whole
`lemmings/lifted/functions/` corpus was deleted and rebuilt via step 1 --
247/247 modules byte-identical (modulo the intended ASCII-template fix in
generated banners), and the full acceptance (step 4) passed on the rebuilt
corpus.  No generic implementation is copied into this repo; every script is
a thin wrapper over `dos_re`.

## Output 6 -- Migration table (this consolidation)

| Current path | Responsibility | Ownership | Destination | Refactor | Validation |
|---|---|---|---|---|---|
| `lemmings/vmless_boot.py` (old) | guards + EXE-free boot | generic | `dos_re/independence.py` | parameterize paths/skip | lint+audit+cleanroom+acceptance PASS |
| `scripts/build_vmless_boot_image.py` (old) | image build | generic core | `dos_re/bootimage.py` | poison/manifest core extracted | rebuild -> identical poison stats; audit PASS |
| `scripts/lint_vmless_independence.py` (old) | static independence proof | generic | `dos_re/tools/lint_independence.py` | --root/--forbidden/--local-prefix | PASS (15 modules walked) |
| `scripts/audit_vmless_boot_image.py` (old) | artifact audit | generic | `dos_re/tools/audit_boot_image.py` | --boot-dir/--ir args | PASS |
| `dos_re/runtime.py` `load_mz` coupling | EXE-free shell | generic | `dos_re/runtime_core.py` + `snapshot_headless.py` | loader edge severed from VMless graph | 461 dos_re tests; lint PASS |
| `docs/{pitfalls,cookbook,enhancements,post_endgame}.md` | method reference | generic | `dos_re/docs/` (+2.0 preamble) | link fixes | check_doc_links PASS both repos |
| `docs/{charter,lifecycle,methodology,roadmap,porting_new_game}.md`, `prompts/`, `examples/` | 1.0 method | obsolete | deleted (archived in template repo + git history) | -- | doc links + tests PASS |
| `lemmings/{frame_verify,verification,pilot_drive}.py` | dead template stubs | obsolete | deleted | -- | grep: no references; tests PASS |
| `template_dos_port` | 1.0 starter | historical | RETIRED (README notice + banners; owner: archive on GitHub) | -- | audit: zero unique knowledge (byte-identical subset) |
| `pynuked_opl3` submodule (dos_re) | bit-exact OPL3 | optional external | removed; `opl3_fast` is the default; external package opt-in via `DOSRE_OPL3_BACKEND=nuked` | `load_opl3` reordered | 461 dos_re tests PASS |

## Manual-exceptions review

Every hook/override/exclusion/hardcoded address inspected:

- `recovery_facts.json` `keep_interpreted`: **EMPTY** (class 2 items all became capabilities: observers, resume entries, dispatch re-entries).
- `code_as_data` 1010:8343: class 1 (irreducible fact; evidence recorded).
- `input_waits.py` heads/kinds: class 1 facts consumed by class-2 machinery (observers/park costs are generic).
- `lemmings/hooks.py`: class 3 (legacy hybrid tier only; never on the VMless path — the independence lint proves it); prune with that tier.
- `_LIFT_SKIP ("1010:1BAF")` in `runtime.py`: class 3, hybrid-tier-only conservatism; not on the VMless path.
- `frame_verify/verification/pilot_drive`: class 4 -- REMOVED.
- No handwritten host implementation of any game algorithm exists anywhere: all 247 routines are generated projections.

## The definitive answer

**Had DOS_RE 2.0 already existed, reaching the current strict-VMless state
would have required exactly these Lemmings-specific inputs:**

1. the original files (`vgalemmi.exe` + data) -- supplied, build/verify-time only;
2. the boot-menu keystrokes + two no-op INT quirks (adapter, ~30 lines);
3. the canonical-entry definition (CS `0x1010`, PKLITE boot-stack SS `0x180F`);
4. the boundary-head facts: 2 frame gates + 7 pacing spins (addresses + kind each);
5. one `code_as_data` fact (the 10-byte self-checksum window at 0x1198F);
6. one recorded input demo to gameplay;
7. presentation config (mode 10h/0Dh page/stride decode).

Items 4-5 are discovered *by* the generic machinery's fail-loud gates
(budget exhaustion, masked differential) rather than guessed; the census,
dispatch entries, IR, lifted corpus, boot image, and manifests are all
regenerable mechanical output.  Everything else the pilot produced was either
promoted into `dos_re` as a reusable capability or deleted as scaffolding.
