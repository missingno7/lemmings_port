# Migrating lemmings_port from dos_re 2.0 to 3.0

**Status: IN PROGRESS on branch `align-dos-re-3.0`.** This is the anchor
document for the migration. It records what 3.0 changed, exactly what breaks
in this port, and the staged plan. Every breakage claim below was verified
against the checked-out 3.0 submodule (`ff20409`), not assumed.

dos_re ships no 2.0→3.0 migration guide (its `docs/history/` is explicitly
non-normative, and its worked pilot is SkyRoads, not Lemmings). The 3.0
"Migration map" table in `dos_re/docs/progressive_replacement.md` is the
framework-level guidance; this file is its Lemmings-specific counterpart.

---

## 1. What 3.0 is, in one paragraph

3.0 reorganizes the framework "by concern rather than recovery stage." The
2.0 idea that a game advances through global levels (VMless → CPUless →
ABI-recovered → DOS-layout-less → native) is **retired**: those are now
*per-implementation properties*, never global player modes. A recovered
program is one identity with one coverage model, one **implementation
catalog** (interpreted / generated / authored candidates), one **execution
planner** that binds a catalog + configuration into an immutable
`ExecutionPlan`, one player launch path, and one closed-world exporter.
Behaviour is verified by **scoped finite evidence** — replay artifacts +
verification contracts — not by boolean acceptance gates.

## 2. Terminology: what our 2.0 words become

| lemmings_port 2.0 term | 3.0 status |
|---|---|
| VMless / CPUless / ABI-recovered / native | **properties of a candidate**, not stages |
| DOS-layout-less | **gone as a name**; nearest is the property *memoryless* and the detachment milestone *DOS-memory-detached* |
| oracle | unchanged — development verification reference |
| oracle differential / byte-exact boundary compare | demoted to `machine_projection`, one of four differential terms; default is now `checkpointed` semantic-point digests |
| hook | kept but demoted — a temporary interception that *collapses* when one implementation owns both endpoints |
| boundary | formalized as `ExecutionBoundary` / `BoundaryIdentity` |
| ABI core | subsumed into catalog **providers** + **ABI-recovered adapters** |
| adapter | split into **BackendAdapter** (contract→carrier) and **RegionAdapter** (carrier→region) |
| poison | kept, demoted to *optional evidence, never source of truth* |
| codec | kept, scoped to a region's memory schema |
| M1..M6 milestones | **gone as the spine**; replaced by six *independent* detachment milestones (EXE-, interpreter-, CPU-model-, DOS-memory-, DOS-services-, dos_re-runtime-detached) that need not become true together |
| demo | **gone**; subsumed by **ReplayArtifact** (`scripts/play.py --record-replay`) |

## 3. What breaks in this port (verified against `ff20409`)

Two dos_re modules the port imports were **removed** in 3.0:

- **`dos_re.lift.standalone`** (`install_overrides`, `install_cores`) — the
  entire CPUless/M4 install seam. 3.0 forbids "runtime installation side
  channel" and "import-time registration"; binding is the planner's job.
  Breaks: `scripts/m4_verify.py`, `lemmings/recovered_abi/core_loader.py`.
- **`dos_re.input_demo`** (`InputDemoPlayback`) — demo playback. Replaced by
  the replay system. Breaks: `scripts/acceptance_cpuless.py`,
  `scripts/acceptance_vmless.py`, `scripts/verify_demo.py`,
  `tests/test_native_overrides.py`, `tests/test_vmless_cleanroom.py`,
  `lemmings/close_corpus.py`, `lemmings/probe_indirect.py`,
  `lemmings/probe_vectors.py`.

The port suite does not even collect: the first import error is
`ModuleNotFoundError: No module named 'dos_re.input_demo'`.

The install seam that replaces `standalone` is `dos_re.lift.install`
(`activate_generated_graph`, `install_shadows`, `resolve_links`) — but note
this is a *different shape*: the 3.0 override/planner architecture, not a
drop-in `install_overrides(map)`.

**Also wiped by the user:** the entire `artifacts/` folder (recovery IR,
contract census, evidence, demos). It must be regenerated as 3.0-compliant
replays + Atlas, not migrated.

**Still importable (no change):** `dos_re.lift.platform` (180 refs),
`dos_re.hooks`, `dos_re.cpu`, `dos_re.memory`, `dos_re.lift.contracts`,
`dos_re.lift.emit_codec`, `dos_re.lift.memory_schema`, `dos_re.lift.ea_census`,
`dos_re.lift.decode`, and this session's `dos_re.lift.effects` /
`dos_re.lift.addrspace`.

### Retired (branch `align-dos-re-3.0`)

Moved to `graveyard/harness_2.0/` — the 2.0 harness and players, with a
README mapping each to its 3.0 replacement. Scripts: `acceptance_cpuless`,
`acceptance_vmless`, `verify_demo`, `m4_verify`, `verify_abi_cores`,
`verify_abi_contracts`, `verify_cpuless`, `abi_build`, `check_cpuless_runtime`,
`cpuless_diag`, `play`, `play_vmless`, `play_hybrid`. Port modules:
`lemmings/recovered_abi/core_loader.py`, `lemmings/close_corpus.py`,
`lemmings/probe_indirect.py`, `lemmings/probe_vectors.py`,
`lemmings/hooks.py`. Tests: `test_core_substituting_gates_mask_dead_stack`,
`test_dead_stack_mask`, `test_native_overrides`, `test_vmless_cleanroom`
(they exercised the retired harness). After retirement the suite collects
clean and passes **22, skips 8** (the skips are artifact-dependent and skip
because `artifacts/` is wiped).

### Latently broken, deferred to the runtime re-architecture

These import removed dos_re symbols but only **lazily** (inside functions),
so the green suite does not exercise them. They are 2.0 VMless/CPUless runtime
glue whose job the 3.0 planner/carrier/replay model subsumes; rebuilding them
is part of the deferred catalog+player phase, not foundation work.

- `lemmings/tick_clock.py` → `dos_re.boundary_clock` (gone). Lazy importers:
  `scripts/play_cpuless.py`, `lemmings/bisect_driver.py`, `lemmings/facts.py`.
- `lemmings/vmless_boot.py` → `dos_re.independence.VMlessViolation` (gone).
  Lazy importers: `scripts/audit_vmless_boot_image.py`,
  `build_vmless_boot_image.py`, `lint_vmless_independence.py`,
  `play_cpuless.py`, `lemmings/facts.py`, `tests/test_cpuless_standalone.py`.

They are left in place, not retired, because their consumers include core
port infrastructure (`facts.py`) rather than only harness — retiring them
would cascade beyond foundation scope.

## 4. What this port already has, and where it lands in 3.0

| port asset | 3.0 destination |
|---|---|
| `lemmings/recovered/` (281 mechanical CPUless funcs) | catalog candidates with the *generated-cpuless* carrier |
| `lemmings/recovered_abi/` (144 de-stacked ABI cores) | catalog candidates with the *ABI-recovered* adapter |
| `lemmings/m4/` (the `ds:[0xA949]` promotion) | an `ExecutionRegionContract` with a native-owned memory schema |
| `scripts/acceptance_cpuless.py` etc. (boolean gates) | retired → replay validation + `verify_export.py` |
| the canonical demo | a `ReplayArtifact` under `artifacts/replays/` |

3.0 ports are scaffolded by `dos_re/tools/new_project.py` (catalog +
BackendAdapter records + `ExecutionConfiguration` factory + release factory).
This port predates that and has a bespoke layout; part of the migration is
deciding how much to adopt the scaffold vs. adapt in place.

## 5. Staged plan

Ordered by dependency; each stage is independently verifiable.

1. **Importability.** Decide per broken script: retire (if 3.0 subsumes its
   job) or rebind to the 3.0 install/override API. Get the suite collecting
   again. *This is not find-and-replace* — `install_overrides` has no drop-in
   equal; `core_loader.py` must become a catalog+adapter declaration.
2. **Regenerate evidence.** Rebuild recovery IR + census from the EXE
   (`assets/vgalemmi.exe` is present), then record a new canonical replay
   with `scripts/play.py --record-replay` and build the Atlas.
3. **Express the recovered graph as a catalog.** The 281+144 generated
   functions and the M4 region become catalog candidates with backend
   adapters; verification moves to scoped replay claims.
4. **Docs.** Rewrite `docs/lemmings/*` to 3.0 vocabulary, archiving the 2.0
   harness docs the way dos_re archived its own under `history/`.

## 6. Open decisions (need an owner call)

- **Regenerate vs. adapt the 400+ generated files.** 3.0 may emit them
  differently; regenerating is clean but requires the 3.0 emit pipeline to
  run end-to-end against the EXE. Adapting in place is faster but risks
  shipping 2.0-shaped artifacts under a 3.0 label.
- **Retire vs. rebuild the harness scripts.** 3.0 explicitly retires
  standalone acceptance gates. The honest move is to delete
  `acceptance_cpuless.py` / `verify_abi_cores.py` / `m4_verify.py` and
  replace their function with replay validation — but that removes the gates
  this port has trusted all session.
- **Adopt `new_project.py` scaffold vs. adapt in place.** A clean re-scaffold
  matches 3.0 exactly; adapting keeps the port's history and generated code.
