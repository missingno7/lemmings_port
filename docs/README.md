# lemmings_port documentation

This repo is the **DOS_RE 2.0 reference implementation** (the Lemmings pilot).
The method and architecture live in the FRAMEWORK, not here:

- **Canonical architecture**: [`../dos_re/docs/history/dos_re_2.0.md`](../dos_re/docs/history/dos_re_2.0.md)
- Framework doc index (getting started, migration from 1.0, recovery IR,
  pitfalls, cookbook, performance): [`../dos_re/docs/README.md`](../dos_re/docs/README.md)

What lives HERE is Lemmings-specific:

| Doc | Role |
|---|---|
| [`lemmings/project_layout.md`](lemmings/project_layout.md) | staged layout of this repo + runner naming contract |
| [`lemmings/native_pilot.md`](lemmings/native_pilot.md) | the append-only pilot ledger (latest entry wins) |
| [`lemmings/run_status.md`](lemmings/run_status.md) | plain-language progress report for the human |
| [`lemmings/blockers.md`](lemmings/blockers.md), [`lemmings/symbol_ledger.md`](lemmings/symbol_ledger.md), [`lemmings/demo_manifest.md`](lemmings/demo_manifest.md) | pilot ledgers |
| [`lemmings/vmless_consolidation_audit.md`](lemmings/vmless_consolidation_audit.md) | the M2->M3 ownership audit: minimal Lemmings inputs, promoted capabilities, reproduction contract |
| [`north_star_assessment.md`](north_star_assessment.md) | HISTORICAL — the pre-2.0 analysis this pilot was built to test |

The DOS_RE 1.0 method docs this repo inherited from the retired
`template_dos_port` starter were removed in the 2.0 consolidation; the
surviving generic references (pitfalls, cookbook, enhancements, post-endgame)
were promoted to `../dos_re/docs/`.  The retired originals remain in the
archived `template_dos_port` repository and in git history.
