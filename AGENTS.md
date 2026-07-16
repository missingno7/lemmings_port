# AGENTS.md — operating card (DOS_RE 2.0 Lemmings pilot)

Boot sequence: read [`START_HERE.md`](START_HERE.md).
Canonical architecture: [`dos_re/docs/dos_re_2.0.md`](dos_re/docs/dos_re_2.0.md)
— it wins over anything else you read, including this card.

**The doctrine**: do not port the game; build the machine that ports the game.
Deterministic tooling does the transformation.  You unblock it: classify the
blocker, record an evidence-backed recovery fact
(`lemmings/recovery_facts/recovery_facts.json`) or add a generic capability to
the `dos_re` framework, then REGENERATE.  Never hand-edit generated output
(`lemmings/lifted/functions/`, `generated/`), never hand-port a routine as the
method, never let anything fall back silently.

**Milestones** (dos_re_2.0.md section 6): M1 interpreted oracle → M2 strict
VMless (**ACCEPTED** — both walls hold) → M3 CPUless → M4 DOS-layout-less →
M5 native release → M6 semantic port.  Runners are named for the wall their
artifacts satisfy; `play_cpuless.py` / `native/play.py` must not exist until
their walls are enforced.

**Verification**: the recorded demo is the test (`scripts/verify_demo.py`);
the M2 gate is `scripts/acceptance_vmless.py`; the walls are enforced by
`scripts/lint_vmless_independence.py`, `scripts/audit_vmless_boot_image.py`,
and `tests/`.  Ledger: `docs/lemmings/native_pilot.md` (append-only; latest
entry wins).

**The human** supplies original game files in `assets/` and, when asked,
recorded demos and playtest feedback.  Original bytes never get committed:
`assets/`, `artifacts/`, `generated/` are git-ignored.
