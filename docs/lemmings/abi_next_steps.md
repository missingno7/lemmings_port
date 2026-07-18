# Lemmings: next steps toward M3b completion and M4

Written 2026-07-18 after a review of what the ABI-recovered work has and
has not actually proven.  Ordered by risk retired per unit of effort.

## The finding that reorders everything

**Nothing executes the ABI cores.**  `grep` for `recovered_abi.core` across
`scripts/` and `lemmings/` returns nothing.  The 113 generated
`core_*.py` files have never run the game.

* `scripts/verify_abi_contracts.py`'s 964/964 green run substituted the
  slice-1 `abi_*` **shadows**, which wrap the MECHANICAL core.  It proved
  the *narrowed contracts*, not the *de-stacked cores*.
* Every "113/113 verified" claim means **proven in isolation** against a
  synthetic seeded harness — not proven in the game.
* This is not a corner of the program: **81 of 113 cores (71%) are
  functions the canonical demo actually executes.**

What the seeded differential structurally cannot reach: cores composed with
the MECHANICAL graph (they have only ever called each other), `_base` /
virtual-time threading against the real PIT rather than a stub, and real
call sequences and state distributions instead of pseudo-random seeds.

M3b's wall is a claim about **the program**, not about a directory of
files.  Today `play_cpuless.py` runs entirely on mechanical cores; the ABI
cores are shelf-ware.  Until they execute, we have not changed the program.

## The obstacle integration will hit (measured, not predicted)

A de-stacked core deliberately does NOT write push/pop residue to memory.
The oracle's memory image HAS that residue.  The acceptance gate digests
`registers + poison-masked memory`, and the poison mask covers recovered
CODE only:

    boot ss:sp = 0x244E:0x4AF4  ->  stack top ~ linear 0x28FD4
    poison ranges near it (0x29110, 0x29125, 0x291B3) are ABOVE the stack
    => the live stack region is NOT masked

So substituting de-stacked cores diverges at the first boundary after one
runs.  This is expected and design-relevant, not a bug.

**Resolution: a semantic mask, narrowly scoped.**  At a boundary, bytes
*below* the current `sp` in the stack segment are architecturally dead —
any interrupt may clobber them.  Masking exactly that region is principled
and is the M4 design's own rule ("define semantic masks rather than
weakening the comparison broadly").  It must come with a test proving the
mask cannot hide a NON-stack divergence, or it becomes a way to make red
runs green.

**Note the stage question this raises.**  Stage 2b says the historical
memory image stays authoritative, yet de-stacking removes bytes from it.
The justification is that the machine stack is CPU *carrier*, not program
data, and we have proven no semantic reader observes it — but it does mean
M3b cannot claim a byte-identical memory image, only a
semantically-identical one.  That should be stated in the milestone rather
than discovered at acceptance time.

## Plan

### Phase 1 — INTEGRATION (do this before promoting any further tier)

1. **Generate an integration adapter** per core: mechanical signature in,
   ABI core called positionally, mechanical `(dict, compat)` shape out.
   This is the inverse of the public entry and reuses the *proven*
   `sys.modules` substitution seam the poison shadows already use.
2. **Define the dead-stack semantic mask** for the acceptance gate, plus
   the test that it cannot mask a non-stack difference.
3. **Run the canonical demo** with cores substituted.  Green means the game
   genuinely runs on de-stacked, register-free contracts — the first real
   evidence for the M3b claim.
4. Re-layer the **poison shadows** on top, so contract narrowing is
   re-proven for the de-stacked form rather than only the mechanical one.

Why first: it is the only step that can invalidate work already done, and
the cost of learning it grows with every tier added.  113 cores is a much
better place to discover a systemic virtual-time or composition problem
than 281.

### Phase 2 — finish the tiers, integration-gated

Each tier re-runs Phase 1's demo, now cheap via `scripts/abi_build.py`:

    transitive ss (14)        touches-return-address (25)
    alt-entry (11)            observer (9)
    flags-word-stack (7)      game-vectored int (5)
    call_ind (3)              iret (3)

Land or drop `dos_re/abi-ss-stack-split` (slice 9) once it has a tractable
verifier — decide `sp`-dependence STATICALLY from the depth map instead of
re-executing with two `sp` values.

### Phase 3 — M3b acceptance

* every exception class owes a **generated representation** or an explicit
  deferral; `abi_gate` should FAIL when a class has neither (today the
  obligation is aspirational);
* full-corpus poison proof + green oracle demo;
* the milestone text updated with the memory-image caveat above.

### Phase 4 — M4 slice 1 (`docs/memory_schema.md`)

Fixed-base scalar DS globals first (e.g. the render-scroll scalars), then
the lemming array as the first array-of-structs.  The address-expression
extraction pass is the prerequisite and runs on the IR, not on emitted
Python.

## Supporting process work (parallel, cheap)

* **Cold-path cost.**  The cache invalidates on any toolchain edit — i.e.
  every emitter slice — so ~5 min is the realistic cost.  Cost is
  concentrated (top 7 = 273s of 295s): classify the two 20M-iteration
  spin-waits ONCE instead of re-executing 40M iterations to relearn the
  same answer, and add per-state iteration budgets that REPORT rather than
  silently skip.
* **Regression visibility.**  Commit a census/manifest baseline so each
  slice shows a reviewable delta — more important now that several agents
  push to this branch.
* **Coordination.**  `abi-recovered` is shared; another agent pushed 10
  commits mid-session.  It fast-forwarded only because the files were
  disjoint.  `contracts.py` / `emit_abi.py` overlap is plausible.

---

## Slice 8 — INTEGRATION: the game runs on the de-stacked cores

Before this slice every "verified" claim was **isolation-only**: the seeded
differential compared each core against its mechanical reference over
synthetic states, and `grep recovered_abi.core` over the runtime returned
nothing.  Nothing executed the cores.

Result: `scripts/verify_abi_cores.py` installs 108 cores via the generated
`core_loader.py` and the canonical demo is **oracle-clean, 40/40 boundaries
byte-exact**, with 42 cores entered over 38,711 calls.

| metric | before | after |
| --- | --- | --- |
| cores emitted | 87 | 113 |
| drop-in installable | 89 | 108 |
| wall counters failing | 3 | 0 |
| integration | none | oracle-clean |

### Four defects, each now guarded

1. **Adapter refusals deleted cores.**  `--integrate` treated an adapter
   refusal as a reason to drop the CORE, silently shrinking a verified
   113-core corpus to 87.  Cores and adapters are different artifacts:
   unadaptable cores now land in the manifest's `not_integrated` class.
2. **The probe could not succeed.**  `_ProbeMem` answered 0 to every read,
   so any `while [flag] == 0` was unsatisfiable BY CONSTRUCTION -- 90 of 113
   cores were unprobeable.  Now deterministic pseudo-random with write
   overlay (as `abi_diff.TraceMem` already did), bounded as a backstop.
   90 spins -> 5.
3. **`_flags_in=_flags_in` against a signature that never declared it.**  A
   NameError on every call, swallowed by the runner's `except BaseException`,
   surfacing only as `park_state is None`.  Cores may be `flags_livein` when
   the shipped entry is not; the mechanical body opens all-flags-clear, so
   the adapter passes the all-clear encoding (`_flags_in=2`, `_df=0`).
4. **`shipped_shape` had no memoisation**, re-importing and re-probing the
   whole corpus once per fixpoint round.

### The lesson worth keeping

Defect 3 cost 8+ demo runs and a bisection that went red on both halves.  An
AST pass (`abi_gate._unbound_names`) finds it instantly -- and finds **16**
occurrences where the demo finds **8**, because the other 8 are never called
by this demo.  A demo is a sample of one execution path; generated code is a
corpus.  The regex checks only inspected `_abi_core` and left the generated
ADAPTER unexamined: the wall had a hole exactly where the new code was.

**When adding a new kind of generated artifact, extend the wall to cover it
in the same change.**

### Still open

* **66 of 108 installed cores never execute** in this demo -- structurally
  walled, but runtime-unproven.  More demos, not more assertions.
* 5 cores still refuse the probe (genuine spins) and stay mechanical.
* The exception tiers are unchanged and still owe a generated representation:
  leaf-only:call 52, stack-addressed-memory 50, touches-return-address 15,
  alt-entry-in-function 11, leaf-only:call_far 11, observer-in-function 9,
  flags-word-stack 7, game-vectored-int 5, leaf-only:call_ind 3,
  iret-contract 3, ss-value-as-data 1, callee-needs-ss-segment 1.
