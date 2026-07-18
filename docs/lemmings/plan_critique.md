# Challenging the plan: what is missing, circular, ungated, or will force undo

Written 2026-07-18 at the owner's request, AFTER the north star was stated
(dos_re_2.0.md, "The overarching goal").  This is deliberately adversarial
about our own plan.  Conclusion up front: **the path is coherent for
CORRECTNESS but incomplete for the actual goal.**  It reliably produces a
program that runs without an emulator; it does not yet produce a
representation AI can read and modify.  Four stages are missing, one gate
is absent, and two assumptions will force rework if left unstated.

## 0. The measurement that frames everything

Machine bookkeeping in the CURRENT generated ABI cores (26,991 non-blank
lines over 113 functions):

    flag assignments      6781   25%
    _fmask bookkeeping    1373    5%
    _cost bookkeeping      944    3%
    bb dispatch plumbing  3080   11%
    everything else      14813   54%   <- and much of this is _a/_b/_t temps

**46% of the emitted form is machinery, before counting the temp-variable
scaffolding inside "everything else".**  The mechanical corpus is 135,818
lines; the ABI corpus is 27,895 lines for 113 of 281 functions — so a
complete ABI corpus lands around 60-70k lines.

No stage in the current plan reduces this.  Every stage so far *moves*
machinery (CPU → contracts → stack → memory) and each adds a little
(compat channel, slot locals).  "Small enough and explicit enough for AI"
is a stated success criterion with **nothing in the plan that delivers
it**.

## 1. Missing stages

### 1a. Body simplification / expression reconstruction — the biggest gap

The emitter renders one machine instruction as a fixed pattern:

```python
_a = mem.rw(ds, si)          # ~5-8 lines per instruction
_b = bx
_t = _a + _b
zf = (_t & 0xFFFF) == 0
sf = (_t & 0x8000) != 0
pf = _PARITY[_t & 0xFF]
...
dst = _t & 0xFFFF
```

when the recoverable content is `dst = (mem.rw(ds, si) + bx) & 0xFFFF`.
This is deterministic, IR-driven, and independent of every other stage:
fold single-use temporaries, drop flag writes nothing reads, collapse the
`_a/_b/_t` triple into one expression.  Combined with flag elision it
plausibly removes 40-60% of the emitted lines **without changing
behaviour**, and it is verifiable by the differential we already have.

It is absent from the plan.  It should be its own stage, and it is
arguably higher value per unit effort than any remaining promotion tier.

### 1b. Deterministic subsystem / layer attribution

The north star explicitly asks for "well-separated gameplay, rendering,
input, audio, and platform layers".  The plan bundles this into "M5 AI
semantic refactoring" — but most of it is **mechanical**, and we already
hold the evidence:

* rendering — writes into the VGA window / the terrain store at
  `0xA000:0x4A40`, calls the compositor;
* input — INT 16h/33h, the keyboard state table, the mouse ports;
* audio — INT 61h, the OPL/SB ports;
* platform — every `plat.*` effect site;
* gameplay — the remainder.

Attribution from platform-effect sites plus (after M4) memory-region
ownership is deterministic tooling, not AI guesswork.  Leaving it to the
AI stage means asking AI to infer something the tooling can prove.

### 1c. A generated regression suite — the oracle has an expiry date

Every gate we have compares against the original binary.  **The moment
anyone modifies gameplay — which is the entire point — the oracle becomes
invalid by construction.**  Nothing in the plan creates what replaces it.

The suite must be generated from the oracle *while it is still valid*:
recorded demos → golden state/frame checkpoints → a test suite that
survives refactoring and modification.  If we reach M5 without it, the
first person to add widescreen has no safety net, and the north star's
"quick and **safe**" fails on the second word.

This should be generated no later than M4, while the bridge still ties
native state to historical state.

### 1d. An operational test for the programme's own goal

M3b has a gate.  M4 has a design.  The **north star has no test at all** —
"an ideal working representation for AI" is currently a judgement call to
be made at the end, which is how programmes drift.

Proposal: define an **acceptance modification task** now, and treat it as
the end gate.  For this port the natural one already exists in its
history: *re-implement the widescreen renderer by reading the recovered
code only* — no VGA-write hooks, no screenshot inference, no
disassembly.  That attempt was abandoned earlier precisely because the
logic was not recovered; succeeding at it is a direct, falsifiable measure
that the goal was met.  Secondary candidates: add a lemming skill; retarget
input to gamepad.

## 2. Hidden circularity and ordering hazards

* **Contract roles vs the memory schema — two descriptions of one fact.**
  M3b's `_CONTRACT` says *"arg_5 is a pointer into segment arg_3"*; M4's
  schema will say *"region R is at ds:0x8300, stride 24"*.  These overlap
  and can DISAGREE.  Nothing says which is authoritative.  Decide now:
  the schema is authoritative for layout, the contract for the calling
  interface, and M4 must reconcile (and fail loudly on conflict) rather
  than silently produce two truths.
* **Structuring is order-free but not audience-free.**  Structured control
  flow is IR-driven, so it can run before or after M4 without circularity.
  But it must run **before** M5, because AI reads the final form.  Doing it
  after M4 is cheaper (fewer forms to re-verify); doing it before makes
  M4's own output inspectable while M4 is being debugged.  Weakly prefer
  after M4, but state it rather than leaving it floating.
* **No true cycle found** between integration, readability, and M4.  The
  IR-first rule is what prevents one: because every analysis reads the IR
  rather than emitted Python, emitted form and analysis never become
  mutually dependent.  That rule is load-bearing and should not be relaxed
  for convenience.

## 3. Postponed work with no completion gate

* **The integration adapters (Phase 1) have no removal gate.**  They
  reintroduce exactly the register-dict surface we removed, at every
  boundary between the mechanical graph and a core.  That is fine as a
  migration state and NOT fine as an end state.  Gate: adapter count is a
  tracked metric that must reach zero when the runtime closure is 100%
  cores; the adapter layer is deleted, not left as a compatibility shim.
* **M3b's "exception classes owe a generated representation" is undefined.**
  Some classes — park-frame functions, alt-entry, iret handlers — may
  NEVER become de-stacked cores because their frames are externally
  observable.  So what *is* their representation?  Until that is answered
  concretely (a typed frame contract? an explicit "mechanical by design"
  declaration with evidence?), M3b cannot close, and the milestone will
  stall on an unanswerable criterion.
* **Transitive `ss` (14 functions)** is refused by name with no plan
  attached.  Small, but it is the exact shape of thing that quietly
  becomes permanent.
* **Slice 9** does have a gate ("a tractable verifier, preferably static
  from the depth map") — that one is fine.

## 4. Assumptions that will force later undo

* **Address is identity.**  Everything — provenance, the differential, the
  manifest, the census — is keyed one-recovered-function-per-original-
  function at `CS:IP`.  That is exactly right for verification and it will
  **fight M5**, where a clean port merges trivial helpers and splits large
  functions.  The provenance model needs to allow many-to-many
  (`this function derives from 1010:4B68 + 1010:4C07`) before restructuring
  starts, or restructuring will either be blocked or silently break
  traceability.
* **Naming is unverifiable and the plan does not say so.**  Every other
  stage is proven by differential; a rename is behaviour-preserving by
  construction, so **no test can catch a WRONG name.**  Calling a field
  `enemy_x` when it is `sprite_y` stays byte-exact forever.  Naming
  therefore needs different safety properties, stated explicitly: it must
  be last, mechanically reversible, provenance-tracked (every name cites
  the evidence that motivated it), and ideally cross-checked for
  consistency against usage sites.  Otherwise M5 is the one stage that can
  silently degrade the artifact while every gate stays green.

## 5. What I would change now

1. Add **body simplification** as a first-class stage, scheduled right
   after integration — it is the largest single lever on the actual goal
   and is verifiable with the harness we already have.
2. Define the **acceptance modification task** (re-implement widescreen
   from recovered code alone) as the programme's end gate, now, so every
   stage can be judged against it.
3. Commit to generating the **regression suite** by M4, while the oracle
   is still valid.
4. Add **subsystem attribution** as deterministic tooling, not an AI task.
5. Give the integration adapters a **removal gate**, and define what a
   "generated representation" means for each permanent exception class.
6. State the **naming safety rules** and extend provenance to
   **many-to-many** before M5 restructuring begins.

None of this invalidates the work done.  It says the current path ends at
a correct program, and the goal is a *comprehensible* one — and that the
distance between those two is mostly unbudgeted.
