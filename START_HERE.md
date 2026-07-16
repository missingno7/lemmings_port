# START_HERE — the DOS_RE 2.0 Lemmings pilot boot sequence

You are an AI agent working on the **DOS_RE 2.0 reference implementation**
(VGA Lemmings).  This file is the boot sequence; everything else is reachable
from here.

## Authority order

1. [`dos_re/docs/dos_re_2.0.md`](dos_re/docs/dos_re_2.0.md) — **CANONICAL.**
   The architecture: the five recovery stages, the hard execution walls
   (VMless / CPUless / DOS-layout-less + the EXE-independence wall), the
   automation principle (automate the 99%, isolate the 1%), recovery facts,
   oracle-guided convergence, milestones M1–M6.
2. [`docs/lemmings/project_layout.md`](docs/lemmings/project_layout.md) — the
   staged layout of this repo and the runner naming contract.
3. [`docs/lemmings/native_pilot.md`](docs/lemmings/native_pilot.md) — the
   append-only pilot ledger.  Chronological: the LATEST entry is the truth;
   earlier entries may describe superseded states.

If anything you read here or elsewhere conflicts with `dos_re_2.0.md`, the
canonical document wins.  In particular: the job is **never** to recover the
game one hand-written routine at a time — deterministic tooling transforms the
whole corpus; you unblock the tooling and record recovery facts.

## The state of the pilot

M2 (strict VMless + EXE-independent) is ACCEPTED; see the top-level
[`README.md`](README.md) for the wall status and the acceptance evidence.
Next milestone: M3 CPUless — de-carrier passes on the shared recovery IR
(`dos_re/docs/recovery_ir.md`).

## The loop

1. **Regenerate, never hand-edit**: `lemmings/lifted/functions/` is generated
   (irgen → liftemit → liftlink, all `--from-ir`).  A wrong output means a
   missing tool capability or a missing recovery fact — fix THAT.
2. **The recorded demo is the test**: `scripts/verify_demo.py` replays the
   recorded cold-start demo in lockstep against the interpreted oracle.  Never
   invent synthetic input drives.
3. **Walls are enforced, not asserted**: `scripts/acceptance_vmless.py` (M2
   gate), `scripts/lint_vmless_independence.py`, `scripts/audit_vmless_boot_image.py`,
   `tests/` (layer guardrails, clean-room, ASCII output).
4. **Blockers become facts or capabilities**: game-specific truths go into
   `lemmings/recovery_facts/recovery_facts.json` (with evidence); generic
   fixes go into the `dos_re` framework, never project-local patches.

## Commands

```bash
python scripts/build_vmless_boot_image.py     # EXE -> data-only boot image
python scripts/play_vmless.py                 # strict VMless, EXE-free
python scripts/verify_demo.py artifacts/demos/demo_l1_dig_nuke_cold2_*
python scripts/acceptance_vmless.py           # the M2 gate
python -m pytest tests/ -q && python -m pytest dos_re/tests -q
```

Method references (generic, framework-owned): [`dos_re/docs/`](dos_re/docs/README.md)
— getting started, pitfalls, cookbook, recovery IR, performance.
