# North Star assessment — dos_re as a verified binary→native recovery system

*Investigated 2026-07-15 against the actual repository (dos_re @ a8ddb0f).
This is an assessment of technical coherence, not an implementation plan.*

## Verdict, in short

The direction is technically coherent, and it is considerably less speculative
than it sounds — because **both ends of the proposed pipeline already exist in
this repository and have each been proven on a real game**. What does not
exist is the middle: whole-program orchestration, the pass that fuses verified
functions into a native call graph, the carrier-elimination transforms, and
the flip harness generalized from a one-port achievement into a tool. None of
those require a new *kind* of machinery; they are compositions and extensions
of machinery that is already landed, tested, and documented.

Two corrections keep the idea honest, and both are corrections the framework's
own doctrine already makes elsewhere:

1. **"Complete" must mean *measured* completeness.** Equivalence is provable
   only relative to the demo corpus plus sampled per-boundary checks; residue
   (unexercised branches, refused constructs) must ship as loud gaps
   (`HybridGap`), counted by the frontier — never assumed away. The charter
   already words "provably equivalent" exactly this way (§0).
2. **"Automatic" has one irreducible seam in the middle** — the tick contract
   (frame boundary, ownership mask, sidebands). Everything on either side of
   that seam can be mechanized; the seam itself is judgment ratified by
   verification. See "The true boundary" below.

## How much of the architecture already points there

More than the idea itself assumes. The proposal describes a future capability;
a large fraction of it is a *present* capability.

### The bottom-up end: automatic verified lifting is landed (M0–M3)

`docs/lifting_design.md` records a shipped pipeline, not a proposal:

- **Census (M0):** of **423 real function entries** across four ports, **351
  (83%) are v1-liftable**. Dominant refusal: indirect jumps (52 of 66 refusals
  on Overkill). Zero decoder-mismatch refusals anywhere — the static decoder
  agreed with the interpreter on every probeable instruction of every real
  function.
- **Emitter (M1):** over all 269 liftable Overkill functions: 0 syntax errors,
  10,253 instructions, **95.4% native lines**, 4.6% single-instruction
  interpreter fallbacks (mostly mul/div/flag ops/IO). Emitted code is
  byte-exact *by construction* because it reuses the interpreter's own
  helpers (`set_add_flags`, `string_op`, `mem.rb/wb`) — the target semantics
  are defined as "what cpu.py does", so the divergence surface is translation
  bugs, which the verifier exists to catch.
- **Verify pipeline (M2):** strict auto-continuation verification (no
  hand-written metadata), **full-memory diffs** (sole exclusion: 0x40 bytes of
  dead stack scratch below SP), per-call sampling with block-coverage honesty
  (`PARTIAL COVERAGE` flags; `NOT_REACHED` never silently mislabeled), a
  runaway guard that failed loud on a timer-wait loop while a sibling function
  verified byte-exact in the same run.
- **Full loop (M3):** skyroads' master timer ISR was auto-lifted, verified
  199 in-situ calls byte-exact, then refactored into pure-rule + thin-adapter
  form with the same oracle green — the complete
  lift → verify → refactor thesis, proven on a real game.

**Fresh evidence from this port:** running the census today on the seven
Lemmings routines identified during bring-up (blitters, text output, sound
probe, waits) from a real gameplay snapshot: **6/7 liftable (86%)**, one
indirect-jump refusal. The 119-instruction, 24-block menu blitter lifts.

### The top-down end: the VM-less flip is a proven shape with framework tools

Prehistorik 2 completed the full arc, and its endgame machinery was promoted
into the framework:

- **`dos_re.tick_demo`** — the native-vs-VM equivalence engine: seed image +
  per-tick consumed keys + per-tick masked digests + **sidebands**
  (record-and-inject channels for instruction-count-derived state the native
  core cannot reproduce). `verify_ticks` needs *no VM*; suffix repro
  reproduces a divergence at its own tick 0.
- **`dos_re.state_view`** — byte-backed named views (`U16`, `S8`,
  `StructArray(off, stride, len, cls)`), four backends, and the width-aliasing
  doctrine. This *is* the "detachable translation bridge" the idea describes —
  with the crucial design decision already made: the clean representation and
  the verifiable representation are **the same bytes**.
- **Boot constants** — pre2's `map_boot_reads.py` → `extract_boot_data.py`
  (trace read-before-write after bootstrap, extract into native data) is the
  worked example of cold-boot without EXE or snapshot.
- **`frontier.py` + `coverage.py`** — the blocker instrument (categorized
  triage of every last interpreted address) and the honest native-% metric
  (verified work measured exactly, estimates labeled, the unmeasured reported
  *outside* the percentage).
- **`runtime_code.py`** — self-modifying code as named, signature-guarded
  variants with a write tracer and a project-level staticization gate
  ("no self-modifying source").
- **`gaps.HybridGap`** — the fail-loud residue mechanism, deliberately
  importable by a VM-free native layer.

### The platform layer needs no "reconnection" — it is already native

A decisive simplification the idea underestimates: **`DOSMachine` and the
device models never step the CPU.** `dos.py` contains no `.step()`/`.run()`
call; it is pure Python operating on registers and memory *as data* — file
I/O, EGA planes, DAC, PIT, OPL, mouse state. The same is true of the renderers
and the OPL cores. So "original VGA interaction → native rendering operation"
is not a translation problem: the native runtime can simply *keep* these
objects and delete the interpreter. Canonicalization into prettier APIs is a
semantic-phase luxury, not a flip prerequisite.

### The development model is already the house culture

"Each game teaches the framework a general capability" is not aspirational —
it is how dos_re visibly grew (this port alone forced EGA Set/Reset + Bit
Mask, scanline status timing, soft-interrupt IVT dispatch, and the INT 33h
mouse driver into the framework, each with focused tests). Refusals are
already structured data; the census-before-emitter discipline is already the
repo's evidence-first style. The evolutionary loop the idea proposes is the
existing loop, pointed at a new tool.

## The anatomy of "erasing the CPU" — what it actually decomposes into

A lifted function's residual machine dependencies are exactly enumerable —
they are the three delegation primitives plus the hook dispatch:

1. **`emulate_call` / `emulate_far_call`** (callee runs through the
   interpreter) → replace with a direct native call *when the callee is
   itself lifted and verified*. This is charter Phase 2 ("collapse understood
   hook chains") turned into a mechanical, per-edge, re-verifiable transform.
   This is the missing "linker".
2. **`emulate_int`** → three distinct cases: a vector into DOS/BIOS services
   (call `dos.py` directly — already native); a vector into game code (a
   native call to that lifted handler; the IVT is known boot state); hardware
   IRQ *delivery* (becomes tick-driver policy — part of the seam, below).
3. **`interp_one` fallbacks** (4.6% of lines) → grow the native opcode set.
   Mechanical, incremental, already the designed path.
4. **The `cpu.s`/dispatch-loop carrier** → block-local register caching, flag
   liveness, a structurizer — all explicitly deferred M4+ items in the
   lifter's own design, each a source-to-source transform **re-verified by
   the same oracle**. The transforms do not need to be trusted, only checked.
5. **The outer scheduler** — something must call the top-level functions. The
   wait loops do not lift (the runaway guard proved this live) and per the
   heartbeat doctrine *must not* be ported. The fixed-step tick driver
   replaces them. This is where mechanization ends and the declared contract
   begins.

Note what is *not* on this list: registers, flags, and the flat memory image
are **data, not the VM**. A native program that keeps a register-file-shaped
local state and a byte-array memory image satisfies the charter's definition
of done ("zero interpreted 8086 instructions in the hot path") completely.
The memory image is the *last* thing to dissolve — and per the state-mirror
doctrine, it deliberately never fully dissolves: byte-backed views are the
end-state architecture, because they are what keeps the oracle connectable.

## The true boundary: deterministic recovery vs semantic inference

Four tiers, from proven to irreducible:

**A. Mechanical and already proven.** Literal lifting; per-call full-state
verification; SMC signature guards; coverage/frontier measurement; the
census. (Everything in M0–M3.)

**B. Mechanical, unbuilt, low technical risk — because every step is
oracle-checked.** The call-graph linker (1 above); opcode-set completion (3);
carrier elimination (4); indirect-jump coverage — jump-table recognition (the
planned v2 item; the 32-bit pipeline already lifts indirect jumps as tail
handoffs) plus *observed-target dispatch*: coverage telemetry records every
executed address, so dynamic evidence can enumerate a dispatch site's real
targets and emit a native switch with a fail-loud else branch. Boot-constant
extraction (read-before-write tracing is mechanical). IVT resolution at flip
time. The key property of this whole tier: an unsound transform produces a
*caught divergence*, not a wrong port — the oracle inverts the correctness
burden that makes classical decompilation hard.

**C. Mechanically assisted judgment — the irreducible seam.** The tick
contract: where the tick boundary is, what the ownership mask covers, which
state needs sidebands, where consumed input is captured. `profile_hotspots`
finds the wait loops mechanically and `verify_ticks` ratifies the choice
empirically, but the contract itself is design — and charter §6 exists
precisely because getting it subtly wrong silently voids proofs. Also in this
tier: terminal-transition signals (the `HybridGap` subclasses), demo-corpus
adequacy (blind spots are open risks, pitfall #22), and history-dependent
buffers (pitfall #11 — replay the real init, never rebuild statelessly).

**D. Irreducibly semantic — correctly deferred to AI.** Names and meaning.
Struct *semantics*: mining `base + i*32, fields at +0/+2/+9` patterns from
access traces is mechanical **as annotation** (emitting candidate
`StructArray`/field descriptors for state_view), but *replacing* the byte
image with detached object graphs is where verification leverage collapses —
aliasing, width-aliased fields (pitfall #2), raw block copies over regions,
and unions make a total, bijective bridge between object state and byte state
the hardest artifact in the system. The stable endpoint of mechanical
recovery is **native code over byte-backed named views** — which the
lifecycle doc already declares to be the final architecture even for a
finished, human-readable port. The idea's "detachable bridge" should be read
as "views over canonical bytes," not "objects with a projection"; the latter
is two parallel truths (pitfall #18).

## Strongest parts of the idea

1. **The oracle inverts the correctness burden.** The transformer pipeline
   never needs to be proven sound; its output is continuously checked against
   a live, whole-machine, deterministically replayable oracle with
   full-memory diffs and instruction-level divergence traces. This converts a
   research-grade static-analysis problem into an engineering ratchet — the
   same trick that made *manual* recovery tractable here. No mainstream
   binary-lifting ecosystem (Ghidra, RetDec, rev.ng…) has this asset; it is
   dos_re's genuinely unique position, and the lifter's design doc already
   articulates it ("ahead-of-time specialization of the interpreter").
2. **Dynamic evidence dissolves the classic static blockers.** The reachable
   code map falls out of coverage telemetry over demos; dispatch targets fall
   out of observed execution; SMC variants fall out of the write tracer. The
   83% / 86% census numbers say the mechanical core already covers most real
   functions before any of the planned extensions.
3. **The fail-loud gap doctrine makes partial completeness sound.** "Complete
   with measured, loud residue" is a shippable, honest artifact; the
   framework already knows how to say it (frontier categories, PARTIAL
   COVERAGE, unmeasured-outside-the-percentage).
4. **The platform layer is already on the native side of the line.** The flip
   deletes the interpreter, not the machine model.
5. **The evolutionary development model is proven, not proposed.** Games as
   adversarial integration tests is how this framework actually grew.

## Weakest parts, stated plainly

1. **"Complete native port" as an absolute gate would never fire.** Reframe as
   corpus-relative completeness with loud gaps (the framework's existing
   epistemics) or the milestone is unreachable on principle — there will
   always be unexercised branches and a refused residue.
2. **The seam sits *inside* the "automatic" span.** The pipeline is automatic
   *between* two judgment anchors: the tick contract at the far end, blocker
   triage along the way. Honest phrasing: the machinery removes the bodies
   mechanically; the skeleton (one tick driver per game) is a template
   instantiated with mechanical assistance and ratified by `verify_ticks`.
3. **Memory-model dissolution is the overreach risk.** Automated struct
   *replacement* (as opposed to annotation + views) is where the idea could
   quietly encode false models. The repo's own scar tissue (pitfalls #2, #11,
   #18) all lives here. The mechanical system should stop at byte-backed
   views; dissolution stays semantic work.
4. **The scaffolding mountain is real, and the idea inverts current doctrine
   knowingly.** `lifting_design.md` §9 names "the scaffolding trap" — lifted
   mass masquerading as progress — and the metrics rule (lifted ≠ recovered)
   exists to prevent exactly what the North Star now proposes to celebrate as
   a milestone. The resolution is clean but must be explicit: the ugly port
   is a *product milestone on the verification axis* (VM-less, playable,
   provable) while remaining *zero on the understanding axis*. Both numbers
   must stay on the dashboard, or the port lies to its owner. The semantic
   long pole does not shrink; it moves — with the real benefit that it then
   starts from a native, test-covered, refactorable artifact instead of a
   live VM session.
5. **Verification economics need engineering.** Per-call verification clones
   the runtime twice; whole-program continuous verification at scale needs
   the existing sampling/retirement budget machinery extended, and final
   performance needs the collapse + carrier-elimination passes (literal lifts
   are only ~2–5× interpretation; PyPy is already in use here). Neither is a
   conceptual risk.
6. **Audio remains the long pole** exactly as the charter predicts: ISR-driven
   sequencers are the code most entangled with interrupt timing — the
   heaviest seam/sideband work — and the OPL register-stream contract is the
   subtlest equivalence definition in the system.

## The honest restatement

    BINARY
      ↓  (exists: VM, loaders, devices, demos, snapshots)
    TRUSTED EXECUTABLE ORACLE
      ↓  (mostly exists: census → lift → in-situ verify, 83–86% today)
    AUTOMATIC VERIFIED LIFT OF THE OBSERVED PROGRAM
      ↓  (the missing middle: link calls, resolve INT/IVT, complete opcodes,
          de-carrier — every step oracle-rechecked; plus ONE declared tick
          contract per game)
    MEASURED-COMPLETE NATIVE PORT WITH LOUD GAPS
      ↓  (unchanged endgame: verify_ticks over the corpus, gaps burn down
          as the corpus and the framework grow)
    AI SEMANTIC RECOVERY OVER BYTE-BACKED VIEWS
      ↓
    CLEAN, HUMAN-READABLE, ORACLE-VERIFIABLE SOURCE PORT

## The load-bearing uncertainties (what evidence would settle them)

Not a plan — the four questions whose answers determine how far "automatic"
stretches, each answerable with existing tools:

1. **The indirect-jump residue at whole-program scale.** The census has only
   ever run over *known* entries (hooks, ledgers). Running it over a full
   observed code map (coverage telemetry from long demos) measures the true
   refusal mass on a real game — the number that decides how much manual/AI
   work tier B's dispatch handling actually removes.
2. **The linker transform's routine-ness.** One mechanized
   `emulate_call → direct native call` rewrite between two ORACLE_PASSING
   functions, re-verified — if that becomes routine, charter Phase 2 is a
   tool, not a campaign.
3. **Carrier elimination under the oracle.** One block-local register-caching
   or flag-liveness pass over a lifted corpus with zero new divergences —
   proves "erase the CPU as a runtime abstraction" is a transform chain, not
   a rewrite.
4. **How much of the tick contract is inferable.** On a game with known wait
   loops (this one), how close do `profile_hotspots` + telemetry get to
   proposing the seam/mask/sidebands before a human ratifies? That measures
   the residual judgment in tier C.

Lemmings, incidentally, is a near-ideal pilot: a 32 KB code segment, already
running deterministically, census-friendly (6/7), with double-buffered
rendering (every capture is a complete frame) and a small, well-understood
device surface.
