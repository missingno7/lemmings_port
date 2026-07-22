# Retired 2.0 harness

These files are the lemmings_port 2.0 verification harness and players. They
are **retired, not deleted** — preserved for history and reference, kept out
of the active tree and out of `pytest` collection.

They were retired when the port moved to dos_re 3.0 (branch
`align-dos-re-3.0`). See `docs/lemmings/migration_2.0_to_3.0.md` for the full
rationale. Two reasons:

1. **Broken against 3.0.** Most import `dos_re.input_demo` or
   `dos_re.lift.standalone`, both removed in 3.0. The players additionally use
   `dos_re.boundary_clock` and `dos_re.lift.install.install_vmless_graph`,
   also gone.

2. **Doctrinally retired.** 3.0 replaces standalone boolean acceptance gates
   with scoped replay validation and verification contracts
   (`dos_re/docs/verification_contracts.md`,
   `dos_re/docs/replay_architecture.md`). The `acceptance_*` / `verify_*` /
   `m4_verify` scripts implemented exactly the pattern 3.0 retires.

## What replaces them under 3.0

| retired | 3.0 replacement |
|---|---|
| `acceptance_cpuless.py`, `acceptance_vmless.py` | replay validation (`play.py --record-replay` + verification contracts) |
| `verify_abi_cores.py`, `verify_abi_contracts.py`, `verify_cpuless.py`, `verify_demo.py` | scoped replay claims; `abi_core_verify.py` (framework) for per-implementation evidence |
| `m4_verify.py` | the M4 region becomes an `ExecutionRegionContract`; verified by region verification contracts |
| `abi_build.py` | the execution planner (`ImplementationCatalog → ExecutionPlan`) |
| `core_loader.py` (`install_overrides`) | catalog + `BackendAdapter` declarations; the planner binds, no runtime install |
| `play.py`, `play_vmless.py`, `play_hybrid.py` | one 3.0 player launch path with `--record-replay` |
| `probe_indirect.py`, `probe_vectors.py`, `close_corpus.py` | Atlas ingest of replay/fact sources |

Nothing here should be revived as-is. The verification *intent* is carried
forward onto the 3.0 architecture; the 2.0 *implementations* are not.
