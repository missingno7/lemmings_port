# START_HERE — lemmings_port boot sequence (dos_re 3.0 migration)

You are an AI agent working on a **dos_re** Lemmings port. The framework has
advanced to **dos_re 3.0** and this port is mid-migration. This file is the
boot sequence; everything else is reachable from here.

## Read this first

**[`docs/lemmings/migration_2.0_to_3.0.md`](docs/lemmings/migration_2.0_to_3.0.md)**
— the single source of truth for the migration: what 3.0 changed, the 2.0→3.0
vocabulary map, exactly what broke, what is retired, and what is done vs.
pending. Nothing below overrides it.

## Authority order

1. [`dos_re/docs/README.md`](dos_re/docs/README.md) — **CANONICAL (3.0).** The
   framework docs, organized by concern: Execution Atlas, execution regions,
   the planner, override architecture, replay artifacts, verification
   contracts. `dos_re/docs/glossary.md` is the authoritative 3.0 vocabulary.
2. [`docs/lemmings/migration_2.0_to_3.0.md`](docs/lemmings/migration_2.0_to_3.0.md)
   — this port's migration status and plan.
3. The 2.0 docs are archived and **non-normative**:
   `dos_re/docs/history/dos_re_2.0.md` (framework) and the 2.0-era
   `docs/lemmings/*` ledgers (`native_pilot.md`, etc.) record how the pilot
   was done under 2.0. They use retired stage names (VMless/CPUless/DOS-layout-less,
   M1–M6) and are history, not instructions.

The enduring principle survives the version change: the job is **never** to
recover the game one hand-written routine at a time — deterministic tooling
transforms the whole corpus; you unblock the tooling and record recovery facts.
Under 3.0, VMless / CPUless / ABI-recovered / native are *properties of
candidates in one implementation catalog*, not global stages.

## State of the port

Foundation of the 3.0 migration is landed on branch `align-dos-re-3.0`:
submodule bumped to 3.0, the 2.0 harness retired to `graveyard/harness_2.0/`,
the port imports and `pytest tests/` is green (22 passed, 8 skipped —
artifact-tests skipping because `artifacts/` was wiped for regeneration).

Pending (the deferred re-port): a 3.0 player, replay recording to regenerate
evidence, and expressing the 281 mechanical + 144 ABI cores + the M4 region as
an `ImplementationCatalog` bound by the planner. See the migration doc.

## The loop (unchanged in spirit, retargeted to 3.0)

1. **Regenerate, never hand-edit.** Generated code under `lemmings/recovered*`
   and `lemmings/m4/` is produced by the framework pipeline. A wrong output
   means a missing tool capability or a missing recovery fact — fix THAT.
2. **Verification is scoped finite evidence.** Under 3.0 the judge is a
   ReplayArtifact validated against the oracle under a verification contract,
   not a boolean acceptance gate. (The 2.0 demo differential is retired.)
3. **Blockers become facts or capabilities.** Game-specific truths go into the
   port's recovery facts (with evidence); generic fixes go into the `dos_re`
   framework, never project-local patches.

## Commands (current)

```bash
python -m pytest tests/ -q      # port guardrails (green on 3.0)
```

The 2.0 build/play/verify commands are retired; see
[`graveyard/harness_2.0/README.md`](graveyard/harness_2.0/README.md) for each
one's 3.0 replacement. The 3.0 record/play path for this port is pending.

Method references (framework-owned, 3.0): [`dos_re/docs/`](dos_re/docs/README.md).
