# AGENTS.md — operating card (dos_re 3.0 migration)

Boot sequence: read [`START_HERE.md`](START_HERE.md).
**Migration status (authoritative):**
[`docs/lemmings/migration_2.0_to_3.0.md`](docs/lemmings/migration_2.0_to_3.0.md).
Canonical architecture (3.0): [`dos_re/docs/README.md`](dos_re/docs/README.md)
and `dos_re/docs/glossary.md` — they win over anything else, including this
card. The archived 2.0 doctrine is `dos_re/docs/history/dos_re_2.0.md`
(non-normative).

**The doctrine** (survives the version change): do not port the game; build the
machine that ports the game.  Deterministic tooling does the transformation.
You unblock it: classify the blocker, record an evidence-backed recovery fact or
add a generic capability to the `dos_re` framework, then REGENERATE.  Never
hand-edit generated output, never hand-port a routine as the method, never let
anything fall back silently.

**3.0 model, not 2.0 stages.** VMless / CPUless / ABI-recovered / native are
*properties of candidates* in one `ImplementationCatalog`; the planner binds a
catalog + configuration into one `ExecutionPlan`. Detachment is measured by six
*independent* milestones (EXE-, interpreter-, CPU-model-, DOS-memory-,
DOS-services-, dos_re-runtime-detached), not the old M1–M6 ladder.

**Verification (3.0)**: scoped finite evidence — a ReplayArtifact validated
against the oracle under a verification contract. The 2.0 boolean gates
(`acceptance_*`, `verify_*`, `m4_verify`) and the demo differential are
**retired** to `graveyard/harness_2.0/`. Current guardrail: `pytest tests/`
(green: 22 passed, 8 skipped).

**The human** supplies original game files in `assets/` and, when asked,
recorded demos and playtest feedback.  Original bytes never get committed:
`assets/`, `artifacts/`, `generated/` are git-ignored.
