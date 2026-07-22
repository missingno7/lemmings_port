# Native-recovery pilot — Lemmings as the first automatic-extraction target

> **HISTORICAL (dos_re 2.0), non-normative.** This ledger records the pilot as it was done under dos_re 2.0. It uses retired stage names (VMless/CPUless/DOS-layout-less, M1–M6). The port is migrating to 3.0; the live status is [`docs/lemmings/migration_2.0_to_3.0.md`](migration_2.0_to_3.0.md).


*Campaign ledger — APPEND-ONLY and CHRONOLOGICAL: the LATEST entry is the
truth; earlier entries (e.g. the "native shell"/`play_native.py` naming and the
"VM-on-the-backstop" tier) describe superseded states and were re-baselined by
the DOS_RE 2.0 vocabulary (dos_re/docs/dos_re_2.0.md). Started 2026-07-15.
Resume from here + git; see
[north_star_assessment.md](../north_star_assessment.md) for the full analysis
this pilot tests.*

## Goal (the success criterion, verbatim)

> The complete game runs as native Python without requiring the original CPU
> interpreter or VM for normal gameplay.

Playable `play_native.py`, ugly-but-correct, continuously verifiable against
the oracle (tick demos / state compare / frame compare). Performance and code
quality explicitly secondary. Hotspots may remain mechanically-lifted
reference implementations.

## Operating principles (agreed with the owner)

1. **The machinery does the mechanical work.** Discovery, lifting, conversion
   to native execution, linking, VM-dependence removal, platform-service
   reconnection, and continuous verification are the recovery system's job —
   not hand-ported by AI.
2. **AI is the engineer of the recovery machine.** When the pipeline blocks:
   investigate, then either (a) add a missing *generic* capability to
   `dos_re`, or (b) record a small, explicit, justified *game-specific fact*
   in the adapter. Then **rerun the whole pipeline**.
3. Every blocker is treated as evidence of a missing general capability
   first; game-specific facts are the fallback, always written down with the
   justification.
4. Reuse the proven endgame patterns from pre2_port (native loop, boot
   constants, tick demos, verification switch), skyroads_port, overkill_port.
   The oracle remains available for verification forever; the native port
   never depends on it to run.
5. Framework rules stay in force: `dos_re` never learns Lemmings
   (`lint.py`); statuses follow the ladder; lifted ≠ recovered in metrics —
   the pilot's "native %" (verification axis) and "understood %" (semantic
   axis) are reported separately.

## The target division of labor (owner-ratified, 2026-07-15)

| AUTOMATIC SYSTEM | status |
|---|---|
| discover code + entrypoints | ✅ codemap probe/tool (dynamic call targets, IVT, executed set) |
| lift | ✅ 163/163 census-liftable, emitter proven |
| verify | ✅ liftverify + `--drive`; 63 ORACLE_PASSING, 0 byte-divergences |
| install hooks | ✅ auto-install of proven set (56, fingerprinted, banner) |
| link calls | ◐ emit-time `link_map` proven; batch tool `liftlink.py` next |
| remove interpreter fallbacks | ▢ grow native opcode forms (mul/div/flag/IO ≈ 4.6% of lines) |
| resolve known INT/platform services | ▢ `emulate_int` → direct `dos.py` call / linked ISR via final IVT |
| build native execution graph | ▢ linked call graph + tick driver replacing hook dispatch |
| generate play_native skeleton | ▢ pre2-pattern runner over the linked graph |
| prove equivalence | ◐ per-call now; tick demos (`dos_re.tick_demo`) at the flip |

| AI (judgment only) | status |
|---|---|
| declare tick seams | ● in progress — tick+run-to-park clock; in-level park head needs one sampling probe |
| resolve true ambiguities | as they surface (e.g. 1BAF timeout-class) |
| supply rare game-specific facts | 3 so far (boot keys, palettes/stride, INT10/25 no-op) |
| design missing generic capability | 9 shipped this pilot, all with tests |
| later recover semantic meaning | deliberately deferred until after play_native |

## Pipeline state (what exists → what's missing)

Working today (proven M0–M3 + this repo's bring-up):
- Oracle: Lemmings boots, menus, briefing, gameplay all run in the VM;
  adapter feeds boot menu; mouse/keyboard/audio work; snapshots + rendering.
- `liftgen` census / `liftverify` in-situ proof over explicit entry lists
  (Lemmings spot-census: 6/7 liftable, one indirect-jump refusal).
- `tick_demo`, `state_view`, `frontier`, `coverage`, `HybridGap`,
  `runtime_code` — the endgame kit.

Missing middle (the pilot builds these, generically, in `dos_re`):
- **[M-A] Whole-observed-program discovery**: executed-address set + dynamic
  call targets from a driven run → function-entry list → census at scale.
- **[M-B] Batch lift + in-situ verify at scale** (liftverify over the whole
  map, sampling budgets).
- **[M-C] The linker pass**: `emulate_call` → direct native call between
  lifted functions; `emulate_int` → native service / native ISR call;
  re-verified per edge.
- **[M-D] Carrier reduction** (dispatch-loop → structured control flow,
  block-local register locals, flag liveness) — oracle-rechecked transforms.
- **[M-E] The flip harness**: tick contract for Lemmings, native shell
  (`play_native.py`), boot constants, verification switch.

## Iteration log (newest first)

### Iteration 1 (2026-07-15, in progress) — batch in-situ verify + refusal burn-down

**Census after this iteration's framework work: 163/163 (100%) liftable —
14,027 instructions. The refusal frontier is EMPTY.**

Two generic lifter capabilities landed (both mirroring the 32-bit pipeline's
proven design; docs updated, `dos_re` suite 411 green):
1. **Indirect jump = tail exit** (`cfg.py` EXIT_KINDS + `emit.py` terminator):
   the hook computes the runtime target, sets CS:IP, hands back to the VM.
   Cleared: the sound-driver dispatcher (`2911:0177`/`051C`, shared `jmp rm16`
   at `01EA`) and the vector-chaining ISR (`1010:4C47`, `jmp far [old_vec]`).
   Tests: register, table, and far-pointer tail transfers, differential vs
   the interpreter.
2. **Region budget on decoded bytes, not lo..hi span** (`cfg.py`):
   discontiguous far-tail functions are real (`1010:3944` — 39 insts across a
   17KB span, called 262×/frame). Cleared both region-budget refusals,
   including the 729-inst front-end orchestrator `1010:4566`.

Batch in-situ verification (strict auto-continuation, full-memory diffs,
8 samples/hook), three snapshots:
- **Gameplay pass: 36 ORACLE_PASSING, 0 DIVERGED** (rest NOT_REACHED from
  that snapshot).
- **Briefing pass: 5 ORACLE_PASSING, 0 DIVERGED** (a tight poll loop reaches
  few functions — snapshot-idling is the wrong coverage strategy).
- **New generic capability: `liftverify --drive MOD:FUNC`** — a per-frame
  drive callback (the `pm_census --install` dotted-callable pattern) so batch
  verification runs along a REAL session. Game side:
  `lemmings/pilot_drive.py` (state-aware on video mode: F1 → SPACE+click
  retries → 400 gameplay frames with cursor sweep → ESC).
- Full-drive pass (all 163 entries, cap_1 → menu → briefing → gameplay →
  ESC): running.
- **Proof board after all passes** (`artifacts/lift/proof_board.json`):
  **63 ORACLE_PASSING / 97 NOT_REACHED / 1 timeout-class "DIVERGED"**.
  The one DIVERGED (`1010:1BAF`) is an ASM-oracle **wall-timeout** (3s cap on
  the full-drive pass; continuation inside its own loop region) — a
  verification-economics item, not a proven wrongness; retry with a larger
  `--verify-timeout`. **Zero byte-divergences across all passes.** The 97
  NOT_REACHED are functions the drive corpus doesn't exercise (skills, deaths,
  nuke, level transitions beyond ESC — the ledger's corpus blind spots) plus
  init-phase code below the snapshots; they burn down as the corpus grows.

### Iteration 2b (2026-07-15) — hybrid auto-install (the acceleration rung)

The ladder's `INSTALLED` rung, put to work early: **56 ORACLE_PASSING lifted
routines now auto-install as live replacement hooks by default** in
`play.py`/`create_lemmings_runtime` (fingerprint `5601b727…`). As more routines
pass, more of the game runs as Python before `play_native.py` exists — the
recovery process speeds the game up as it progresses.

- **Generic capability `dos_re/dos_re/lift/install.py`** (`planned_lifts` /
  `install_passing_lifts` / `lift_fingerprint`, 4 tests): install only
  ORACLE_PASSING/INSTALLED entries for a segment, from the proof manifests.
- **The determinism contract** — CORRECTED after the owner's audit (2026-07-15):
  the fingerprint mechanism below is the **legacy stopgap** for step-clock
  demos, NOT the cornerstone. The framework doctrine
  (`demos_and_snapshots.md`) is explicit: a step-budget demo clock is
  mode-DEPENDENT (a hook is one `step()` however much ASM it replaces); the
  mode-INDEPENDENT clocks are (a) a **game-progress boundary clock** for input
  demos (pm/kegg key frames to a boundary-address crossing) and (b) **tick
  demos** at the endgame (replayable vs pure-ASM, hybrid, AND play_native).
  Plan of record: switch the Lemmings demo clock to the game's **present
  event** (CRTC display-start write — the page flip, observed in menu 0000↔6D60
  and gameplay 02C2↔27E2), making new demos replayable across hooks/no-hooks/
  audio and against the native runner. Fingerprint stays only to protect the
  two legacy step-clock demos (empty fingerprint → forced hook-free replay;
  verified: warm demo 352/352 clean under the hybrid default).
- `--no-replacements` = pure interpreter (empty fingerprint). Skip-list
  excludes `1010:1BAF` (timeout-class, unproven) — conservative by construction.
- Suite 423 green, lint clean, `recovered/` layer audit clean.

### Iteration 2 (2026-07-15, started) — the linker seam, proven in miniature

- **`emit_function(..., link_map=, link_imports=)` landed**: a near CALL to a
  mapped lifted callee emits `call_installed_hook_like_near_call(cpu, key,
  callee, ret_ip)` instead of `emulate_call` — original CALL/RET stack
  semantics, the child stays a verifier-visible boundary in the hybrid
  (pitfall #5 honoured), and in a VM-less runtime the same helper degrades to
  a plain direct call. Incompatible with `count_instructions` by design (tick
  demos re-record at the flip). Proof:
  `test_linked_direct_call_replaces_emulate_call_and_stays_exact` — linked
  caller+callee byte-exact vs the interpreter, `emulate_call` absent from the
  generated body. **The de-VM transform is now routine machinery.**
- Link precondition (enforced by the coming link tool, not the emitter): every
  callee exit is a near `ret` — tail-exit / `retf` / `iret` callees stay
  `emulate_call`.
- **New blocker discovered by pass D (queued, generic):** code identity is
  snapshot-dependent — 9 sound-driver (`2911`) entries decode as garbage from
  the menu snapshot (`cap_1`) because the driver's bytes aren't final until
  later init. Fix: `liftverify --lift-snapshot` (bytes authority separate from
  the run snapshot); the SMC entry guards already protect the runtime side.

**Link plan computed** (`artifacts/lift/link_plan.json`): **83 edges linkable
now** (38 callers gain native calls); all 120 blocked edges are blocked ONLY
by `not-passing` callees (corpus coverage) — **zero exit-shape blockers** in
the whole call graph. Edge rule: callee ORACLE_PASSING + exits == {ret} +
same segment.

**Next:** the link TOOL (`dos_re/tools/liftlink.py`): consume the census call
graph + proof manifests, compute the linkable edge set (ORACLE_PASSING callees,
all-near-ret exits), re-emit with `link_map`, re-verify the linked set along
the drive. Then: interp_one burn-down (native forms for mul/div/flag ops/IO),
`emulate_int` resolution against the final IVT, and the tick-seam declaration
(the AI-judgment step) → native shell `play_native.py` following pre2_port's
runner shape.

### Iteration 0 — catches so far (the loop working as designed)

1. **Emitter bug (generic, fixed + regression test):** `emit.py`/`emit32.py`
   hardcoded `bb = 0` as the dispatch start, but `block_leaders()` is
   address-sorted and a region can contain branch targets *below* the entry —
   such lifts executed the wrong block first (guaranteed-DIVERGED class).
   Fixed to dispatch `bb_of[scan.entry]`;
   `test_entry_block_dispatches_first_even_when_not_the_lowest_leader`.
2. **Missing DOS service (generic, implemented + test):** INT 1Ah **AH=01h**
   (set BIOS time-of-day counter) — Lemmings *writes* the tick counter when
   leaving a level (ESC); the VM only had AH=00h (read). Implemented so
   subsequent reads continue from the written value;
   `test_int1a_set_ticks_rebases_subsequent_reads`.
3. **Probe hygiene:** the collector now dumps its data in `finally` — a
   70M-instruction collection was lost to the INT 1Ah crash at the ESC step.

### Iteration 0 (2026-07-15, COMPLETE) — observed code map + full census

**Result: 158/163 observed functions (97%) mechanically liftable —
12,803 instructions; median fn 40 insts, max 2,303.**

- Probe `lemmings/probes/collect_codemap.py` drove boot → menu (F1) →
  briefing (SPACE+click) → 800 frames gameplay → ESC, fully unattended and
  **deterministic** (identical instruction counts at every checkpoint across
  two runs — 24,349,092 at F1; 29,162,854 at gameplay entry). 80.1M
  instructions total. Collected: 9,234 executed CS:IP, 159 dynamic call
  targets, 1 INT-vectored entry, 1 indirect call site, 19 installed game IVT
  vectors. Artifacts: `artifacts/codemap/observed.json` + `end_snapshot`.
- `dos_re/tools/codemap.py` (new, generic, 4 tests) derived 163 entries;
  `liftgen --entries-file` censused all of them from the end snapshot.
- Two code segments observed: `1010` (main program) and `2911` (second
  module — likely the resident sound/driver area; to be named on evidence),
  plus the BIOS IRET stub (`F000:FF53`).
- **The refusal frontier (the whole of it):**
  | entry | insts | reason |
  |---|---|---|
  | `1010:3944` | 39 | region-budget (region escapes sanity window) |
  | `1010:4566` | 729 | region-budget (large fn/dispatcher) |
  | `1010:4C47` | 33 | indirect-jump |
  | `2911:0177` | 208 | indirect-jump |
  | `2911:051C` | 215 | indirect-jump |
- Emitter smoke: all liftable spot-check entries emit syntax-clean Python
  (incl. the 119-instruction menu blitter).

**Next (iteration 1):** batch `liftverify` over all 158 liftable entries
in-situ along the same deterministic drive (M-B); triage the 5 refusals —
jump-table recognition (the lifter's own designated v2 item) likely clears
the three indirect-jumps; investigate the two region-budget scans.

## The mode-invariant demo clock (evidence, 2026-07-15)

Measured display-start (page-flip) cadence, pure-interpreter drive:
- **Gameplay: 1 flip per 3 driver-frames exactly** (50/150), values ping-pong
  `0x02C2↔0x27E2` — a regular, state-deterministic present boundary. ✔ clock.
- **Front-end: event-driven only** (menu 0.18/frame while redrawing; **0 flips
  across 150+ frames** when static at "press mouse"/post-F1) — the doctrine's
  boundary-less-wait failure mode, confirmed empirically. INT 10h set-page is
  never used.

Design pinned: new-format demos are keyed to **present events + registered
input-wait boundaries** (`lemmings/input_waits.py`, to be populated with the
poll-loop heads — findable mechanically as the addresses the VM sits at while
flips stall). Cross-mode determinism test to land with it: same demo, lifts
on/off, byte-identical digest per boundary. Legacy step-clock demos remain
fingerprint-guarded. `play.py` now prints the installed-lift banner at boot.

## Design principle (owner-ratified, 2026-07-15): CPU-less conversion never
## breaks hookability

When the de-carrier pass converts `foo(cpu)` into a CPU-less function, the
converter ALSO emits a thin generated adapter mapping VM state → inputs and
outputs → VM state:

    VM / hybrid mode → generated adapter → CPU-less function
    play_native      → CPU-less function directly

This is the framework's proven "one recovered leaf, many adapters" doctrine
(lifecycle Stage 3; pitfall #4 — the hook is read → pure leaf → write-back,
never a second implementation), with the pilot's twist that the adapter is
**generated, not hand-written**: the same liveness analysis that determines
the function's true inputs/outputs (registers, flags, memory ranges) emits
the marshal/unmarshal shim mechanically. Consequences the pipeline commits to:
- Every CPU-less function stays **perpetually re-verifiable in-situ** against
  the oracle (installed via its adapter + `call_installed_hook_like_near_call`,
  full-state diffs) — the verification switch works at every rung, not just
  before conversion.
- The de-carrier pass's output contract is a triple: **(pure function,
  generated adapter, I/O signature manifest)** — the signature (regs in/out,
  flags used/defined, memory ranges touched) is itself an evidence artifact.
- Memory-heavy functions (blitters) marshal by **byte-backed views/backends**
  (`dos_re.state_view` seam), never copies — the clean and the verifiable
  representation stay the same bytes (state-mirror doctrine).

**Performance corollary (owner, 2026-07-15):** the generated adapters are also
the hybrid's SPEED tier. Literal lifts are CPU-shaped (~2-5× interpretation at
best); CPU-less conversions injected back through their adapters make
interactive `play.py` fast — which directly improves evidence-gathering
(comfortable human play → more/better demos). The two execution profiles are:

    interactive recording → fast hybrid (CPU-less hooks via adapters)
    proof / verification  → slow strict oracle runs, unattended

Same split the mature ports ship as `--safe-hooks` (smooth play) vs
`--verify-hooks`/oracle mode; here both tiers are GENERATED artifacts of the
one implementation, so speed never forks from proof (pitfall #4 held by
construction). Demos recorded on the tick-v1 clock stay valid across all of
it — the clock is mode-invariant by test.

## The Lemmings tick contract (v1 draft — the AI-judgment deliverable)

**Seam:** `1010:0171` — the gameplay main-loop tick-wait head. Proven the
heartbeat gate by construction: with zero timer IRQs delivered, the game parks
there exclusively (1.1k/1.1k idle samples; the owner's old crash snapshot also
stopped at `1010:017E`, inside the same loop).
**Clock:** 2 timer IRQs per tick, delivered per-boundary (never per
step-chunk), then run to exact park at the seam.
**Ownership (digest):** DS game data `0x19B90..0x244E0` — bounded at the SS
base; dead stack scratch is convention-owned, excluded exactly as the hook
verifier's dead-stack rule already does.

Leak-elimination trail (each divergence identified, designed out, retested):
1. Flip-clock attempt: 0/25 — IRQ delivery was step-gated → hooked run got
   fewer ticks per flip. Fix: tick-gated IRQs (the pre2 model).
2. Tick+park-range attempt: 17/60, diverged tick 3 — digest window included
   the stack segment (SS=244E inside DS 64K) + park was range-loose. Fix:
   exact-instruction park + stack-excluded digest.
3. **VERDICT (2026-07-15): 60/60 ticks byte-identical, lifts on vs off —
   CROSS-MODE DETERMINISM HOLDS. Tick contract v1 is VALIDATED.** Next: land
   it as a suite test, wire advance_frame + demo metadata to the tick clock,
   then resume the automatic column (liftlink → fallbacks → INT/IVT → native
   graph → play_native, verified by tick demos on this same seam).

Front-end boundary: `1010:46D7` (3DAh poll head) — registered; front-end
clocking integrates after the gameplay contract holds.

## RESOLVED 2026-07-15: the memory blow-up (pagefile exhaustion)

**Verdict: PyPy's runtime grows unboundedly on the dos_re core interpreter
loop itself — WITH OR WITHOUT lifted hooks** (both runaway processes were the
pure-interpreter variant; 5-13+GB within hundreds of frames). CPython runs
identical workloads flat at a few hundred MB all day. Our Python-level state
is bounded (port_log capped 4096; stdout trivial; no artifact exceeds MBs).

**POLICY: CPython ONLY for every dos_re/lemmings workload** until PyPy is
profiled upstream with a proper OS job-object memory cap. Speed comes from
the sentinel clock (landed), seed snapshots + demo splitting (queued), and
the de-carrier/link passes — not from the interpreter swap.

Guard lessons (both failed once, both permanent rules now):
- in-process ctypes RSS under PyPy silently returned 0 → a guard must verify
  its own sensor (reading 0 twice = abort, "cannot measure ⇒ do not run");
- MSYS bash $! is not a Windows PID → watchdogs on Windows must resolve the
  real PID (or use job objects); long-run harnesses get a memory ceiling
  requirement in the overnight brief.

## Blockers queue (next loop turns)

0. **OPEN — front-end tick-clock leak (found by cold2 cross-mode pair):**
   gameplay determinism holds (60/60), but the cold2 human demo ends on
   different screens hybrid vs pure (194/194 events applied in both). Cause:
   the BOOT/TEXT phase and non-parking front-end stretches fall back to
   step-capped frames, which are mode-dependent (hooks compress steps), so
   events recorded there land at shifted game states. Fix directions, in
   order: (a) park on the text-phase DOS console read (the runtime's
   "waiting for DOS key" state is already detected by the player — promote it
   to a boundary); (b) verify menu stretches actually park at 46D7 every
   frame (sample); (c) if a residue remains, sample the non-parking front-end
   addresses and register them. Then re-record a short cold demo and rerun
   the cross-mode pair. NOTE: warm gameplay demos are unaffected — the leak
   is exclusively pre-gameplay.
   PROBE VERDICT (2026-07-15): boot TEXT phase is SELF-SYNCHRONIZING — DS
   digests IDENTICAL at gfx entry across modes (1a907cbc1cb9, despite 1.50M
   vs 0.75M instructions — hybrid boots 2x faster). Fix (a) unnecessary;
   the leak is in the GRAPHICS front-end (menu redraw frames that miss the
   46D7 park within the step cap) → execute fix (b): per-frame park audit
   of the menu phase, register the non-parking addresses.
   AUDIT RESULTS: 0/300 menu frames park at 46D7; cap-ends cluster in
   1010:7D66..7D7B = the menu SCROLLER BLIT (disassembled: load/shift x4/or/
   store/loop, CX=0x45). Zero-IRQ starvation: menu KEEPS blitting — the
   scroller FREE-RUNS (no wait head exists). JUDGMENT (evidence-based): the
   menu frame = one scroller pass; boundary = crossing of the scroller-update
   entry (candidates from census call graph: 7CBC/7CE6/7D0D — pin by tracing
   which is called once per pass). Then advance_frame counts that crossing in
   menu phase; briefing keeps 46D7; gameplay keeps 0171.

1. ~~DONE 2026-07-15~~ **Real-mode demos now record/replay mouse** (format
   v2, back-compat; quantized-sample + per-frame re-application semantics
   absorbed from the kegg/PM pipeline; 5 new tests, suite 417 green). Was: (found 2026-07-15 by
   the owner's Level-1 playthrough recording saving "0 events" — Lemmings is
   mouse-driven; `player.py` records scancodes only). Generic fix: extend
   `dos_re.input_demo` + the viewer's `feed_mouse` to record/replay mouse
   motion+buttons keyed to the same boundary counter, mirroring
   `pm_input_demo`'s proven format. Then re-record the skills/nuke corpus.
2. `liftverify --lift-snapshot` (bytes authority vs run snapshot; 2911 driver).
3. Retry `1010:1BAF` with a larger `--verify-timeout` (timeout-class entry).
4. Owner-provided Level-1 snapshot `artifacts/snapshot_lemmings_20260715_162048`
   — use as an additional verify start (skills/nuke phase reachable from it).

## Game-specific facts registry

Facts the pipeline consumes that are genuinely game knowledge (kept small,
each justified):
- Boot-menu key feed (VGA + PC + RETURN) — interactive text menu, not
  inferable. (`lemmings/runtime.py`)
- Mode-10h / mode-0Dh attribute-palette maps + 44-byte gameplay stride —
  BIOS-default state the VM doesn't model; verified against DOSBox reference.
  (`lemmings/render.py`)
- Nonstandard INT 10h AH=25h no-op (caller discards result). (`lemmings/runtime.py`)

## Corpus blind spots (tracked, per pitfall #22)

- No skill assignments exercised yet (dig/build/bash…); no level completion;
  no death/nuke; no game-over. Iteration 0's drive is walk/fall/spawn only.

## Known cosmetic issue (DEFERRED — Stage 6, not a blocker)

The level-briefing screen (mode 10h) renders as colour speckle and flickers in
the viewer. Investigated 2026-07-15: the game runs a **DAC raster gradient** —
it rewrites ~8 DAC slots (indices 0-20) ~1147 times/frame, one per scanline,
synced to the 3DA display-enable poll (~8880 reads/frame, evenly across the
raster). A single-palette capture renders one arbitrary raster phase → flat +
flicker. A per-scanline palette renderer was prototyped (record the DAC-write
timeline vs vga_status_reads in advance_frame, apply each row's palette in
decode_menu_frame) and REVERTED: it applied correctly but the briefing still
showed speckle, so the base palette/index values at this screen are wrong in a
deeper way than raster timing (the MAIN MENU renders as correct brown marble
with the same decoder, so it's briefing-specific — possibly mid-fade state or a
different colour scheme). Per the framework doctrine, front-end presentation
fidelity is Stage-6 enhanced-presentation work, deferred until the faithful
VM-less game is complete. Snapshot: artifacts/snapshot_lemmings_20260715_234637.
Gameplay itself renders correctly and plays fine.

## REFRAMED MILESTONE (owner-ratified, 2026-07-16): shortest path to play_native

Per-function ORACLE_PASSING is NOT a gate for the native shell (it remains
valuable for diagnosis/regression/safe-hybrid/refactoring). The first
milestone's hard requirement is narrower — every function reached by the
SELECTED CORPUS must be: mechanically liftable · free of unresolved
interp_one fallback · linked or explicitly resolved · fail-loud outside the
graph · validated END-TO-END against the oracle.

Order of work: 1) liftlink the reachable graph → 2) burn down interp_one
fallbacks REQUIRED BY THAT GRAPH → 3) resolve INT/IVT for that graph →
4) generate native shell + tick driver → 5) BOOT play_native immediately →
6) strict tick/demo verification vs oracle → 7) on divergence: bisect +
targeted local proofs only where needed → 8) THEN expand corpus/proof board.

Proof hierarchy: emitter primitives → differential unit tests; selected
routines/transformations → targeted local oracle proofs; assembled native
graph → AUTHORITATIVE end-to-end tick/demo verification. Deterministic
lifting is NOT assumed bug-free — end-to-end catches silent translator/linker
mistakes. Lifter stays conservative: unsupported → refuse loudly; unknown
target → fail loudly; uncovered path → HybridGap + snapshot + repro command.
Do not spend sessions proving unreachable functions before the shell exists.

## RISK MODEL: oracle-guided convergence (owner-ratified, 2026-07-16)

Two INDEPENDENT safety mechanisms, not one conservative gate:
- **Fail-loud** protects against KNOWN-unsupported constructs (refuse at lift;
  unknown call target = loud; uncovered path = HybridGap + snapshot + repro).
- **End-to-end oracle comparison** protects against UNKNOWN silent mistakes
  (translator/linker/scheduler/platform). This is the authoritative gate.

Per-function ORACLE_PASSING is NOT a precondition for native assembly. It stays
useful for hybrid auto-install, regression, promotion, refactoring — but the
pipeline integrates OPTIMISTICALLY within its declared supported subset and lets
the oracle find the first incorrect piece.

Operating loop (replaces "prove every piece before integration"):
  lift everything the tooling supports (refuse loudly on the rest)
  -> link the reachable graph (structural rule, NOT proof-gated)
  -> generate the native shell -> run the declared corpus vs the oracle
  -> STOP at first divergent semantic boundary
  -> AUTO-BISECT to the smallest responsible region
  -> AI repairs that concrete capability -> rerun.

Consequence for liftlink: relax the edge rule from "callee ORACLE_PASSING" to
"callee is a mechanically-liftable entry with all-ret exits" — link more, let
the tick oracle catch a bad lift and bisect to it. Deterministic lifting is NOT
assumed bug-free; end-to-end is what proves the assembly.

Proof hierarchy: emitter primitives -> differential unit tests; selected
routines/transforms -> targeted local oracle proofs (only AFTER a divergence
points at them); assembled native graph -> AUTHORITATIVE end-to-end tick/demo.

## MILESTONE: first play_native boots oracle-clean (2026-07-16)

The oracle-guided-convergence loop ran end to end and produced a working
VM-on-the-backstop native shell. `scripts/play_native.py` installs the WHOLE
reachable corpus as recovered Python and drives it on the shared tick clock;
the interpreter remains only as the fail-loud backstop (INT dispatch, text
boot, un-censused `emulate_call` targets).

What was built (all generic capability in dos_re, thin game glue in lemmings):
- `lift/emit.py`: native `les`/`lds` (0xC4/0xC5) — the LAST interp_one fallback
  for the Lemmings corpus is gone (963 -> 0 fallback call-sites over 163 funcs).
- `tools/liftemit.py`: batch-emit the whole census in one pass (byte-identical
  to liftverify's emit recipe) — the bulk-emission step of the pipeline.
- `tools/liftlink.py --structural-edges`: link on the STRUCTURAL rule (liftable
  entry + all-near-ret exits), dropping the ORACLE_PASSING precondition. Result
  on Lemmings: 201 edges into 64 callers (was 83/38), emulate_call 477 -> 67.
- `lift/install.py install_native_set`: install EVERY emitted module (not just
  ORACLE_PASSING) — the native-assembly installer.
- `tools/hook_bisect.py` + `lemmings/bisect_driver.py`: the auto-bisector. Given
  a native-vs-oracle divergence, binary-searches the (unlinked, for clean
  exclusion) corpus to the smallest responsible function.
- `lemmings/tick_clock.py`: the ONE clock, now with EXACT-park boundaries (a
  sentinel raises to unwind cpu.run at the identical instruction for any run
  speed) and `boundary_shadowed_entries`.
- `scripts/play_native.py`: the native shell + `--verify` inline oracle.

The divergence the oracle caught, and the repair (the whole point):
  Cold-boot native diverged from pure at boundary 0. Auto-bisect -> 1010:7CBC.
  Differential proved 7CBC's lifted body is BYTE-EXACT in isolation, so the
  bug was NOT a bad lift: the tick boundary 1010:7CE6 is an INTERIOR instruction
  of function 7CBC, so running 7CBC natively executes through the boundary in
  Python and never parks there, while the interpreter parks — an off-by-one-
  boundary desync visible only on the one cold-boot call of 7CBC (steady-state
  reaches 7CE6 by a different path, so menu/gameplay snapshots were already
  clean). General fix: the native shell excludes functions whose body INTERIOR
  contains a boundary address (`boundary_shadowed_entries`) — for Lemmings that
  is exactly {7CBC(7CE6), 46B9(46D7), 4566(0171)}. Those 3 stay interpreted;
  they run rarely, so the nativeness cost is nil.

Verification after the repair (all byte-exact, full guest state per tick):
- cold boot -> front-end menu: CLEAN 80 boundaries (`play_native --verify`).
- cold boot + scripted input, menu/briefing: CLEAN 150 boundaries.
- gameplay (mode 0D) from gameplay_settled and gameplay_start: CLEAN 60 each.
- hook_bisect over the assembled corpus: ORACLE-CLEAN, 160 installed functions.
- dos_re suite 448 passed; lint clean.

Native surface: 160 of 163 census functions installed (3 boundary-shadowed);
67 residual emulate_call sites (un-censused / non-ret targets) + INT dispatch +
text boot remain interpreter-served — the next corpus-expansion targets.

Open follow-ups: (1) expand census to close the 67 emulate_call / not-an-entry
targets actually reached in play; (2) reconcile play.py's inline clock onto
tick_clock (exact-park) after a demo re-record; (3) de-carrier/refactor pass for
the FAST hybrid tier; (4) Stage-6 raster palette rendering (deferred).

## DOS_RE 2.0 RATIFIED — this pilot is the architecture reset (2026-07-17)

The owner ratified DOS_RE 2.0 (`dos_re/docs/dos_re_2.0.md` on the `dos-re-2.0`
branch — THE canonical architecture; read it before this ledger).  This pilot
is no longer "improving the hook workflow": Lemmings is training and
validating the recovery machine.  Anything above this line that reads as
proof-before-integration conservatism is superseded — per-function
ORACLE_PASSING is hybrid-tier metadata, never a gate on graph assembly.

CANONICAL VOCABULARY (bare "native" is banned; earlier entries in this ledger
predate it):

    interpreted oracle → VMless lifted runtime → CPUless lifted runtime
    → DOS-layout-less native runtime → semantic clean source port

  * What the 2026-07-16 milestone shipped is, correctly named, the **full
    VMless lifted graph**: lifted functions execute without instruction
    interpretation, but they still run on the CPU-shaped carrier (cpu.s,
    flags, emulated stack, seg:off) over the historical DOS memory image.
  * "First remove the interpreter.  Then remove the CPU model.  Then remove
    the DOS memory model.  What remains is the game itself."

MILESTONE STATUS (2.0 scale, M1–M6 per dos_re_2.0.md §6):

  * M1 (oracle execution): DONE.
  * M2 (full VMless graph): reached for the declared 163-function corpus —
    zero interp_one fallbacks, structurally linked, oracle-clean end-to-end
    (boot 80 / menu 150 / gameplay 60+60 tick boundaries, byte-exact).
    Residual interpreter surface, enumerated: 3 boundary-shadowing functions
    (7CBC/46B9/4566, by design of the clock), 67 emulate_call sites to
    un-censused / non-near-ret targets, INT dispatch, text-boot phase.
    M2 closure = census expansion + INT/effect binding, all mechanical.
  * M3 (CPUless graph): NEXT MAJOR STAGE — machine IR + liveness/stack-effect/
    call-signature analyses + CPUless emitter.  Deterministic passes over the
    canonical IR; never manual refactoring of generated Python.
  * M4 (DOS-layout dissolution): after M3 — memory-access collection,
    base/stride + field clustering, generated object model + the
    native↔historical-state verification bridge (bridge depends on native,
    never vice versa; not shipped).

PLATFORM ADAPTERS (dos_re_2.0.md §4): the recovered graph must bind recognized
machine effects to reusable generic adapters in dos_re (video / input / audio /
files / clock), never to a monolithic DOS machine.  For Lemmings the effect
inventory to recognize: INT 21h file I/O, INT 16h/33h + port 60h input, mode
10h/0Dh planar video + palette + CRTC start (page flip), OPL writes (adapter
synth: opl3_fast as-is), PIT/IRQ0 + 3DAh waits (scheduler).  Mine the
play_native shells of pre2_port / skyroads_port / overkill_port for
adapter-shaped code to generalize INTO dos_re.

AUTOMATION PRINCIPLE (non-negotiable, dos_re_2.0.md §3): the scripts perform
the transformations; AI only unblocks (generic capability gap → fix dos_re
with tests; game-specific → smallest explicit recovery fact, versioned in
structured inputs).  Generated output is disposable; regeneration is the
normal loop.  The current pipeline, one command each:

    codemap → liftemit → liftlink (structural default) →
    install_vmless_graph (scripts/play_native.py) →
    play_native --verify (end-to-end tick oracle) →
    hook_bisect (auto-localize any divergence)

Terminology renames landed with this entry: install_native_set →
install_vmless_graph; play_native messages now say "full VMless lifted graph";
liftlink links structurally by DEFAULT (--proven-edges is the 1.x opt-in).
This file keeps its historical name (native_pilot.md) — the TARGET is native;
the current artifact is the VMless stage of it.

## Ten Principles + hard execution walls + IR-centric strategy (2026-07-17)

Owner sharpened 2.0 (all landed in dos_re/docs/dos_re_2.0.md on dos-re-2.0):

  * §0 Ten Principles — "Do not port the game.  Build the machine that ports
    the game.  Every blocker must improve the toolchain, not create another
    manual patch."
  * §1a Hard execution walls + runner naming contract.  Consequence applied
    HERE: **scripts/play_native.py renamed scripts/play_vmless.py** — it is
    the output of the automated VMless pipeline and must be named for the
    wall its artifacts satisfy.  play_cpuless.py and play_native.py are
    RESERVED and must not exist until their walls (no CPU-carrier access; no
    DOS-layout access) are enforced by tooling.
  * The VMless wall is now mechanically enforced: liftemit reports interp_one
    call sites every run and `--require-vmless-wall` fails the build on any
    regression.  Current corpus: "VMless wall: HOLDS (0 call sites)".
  * §1b The staged pipeline is a STRATEGY, not the final architecture: build
    around one shared recovery IR + analyses + selected emitters (stage
    artifacts are projections; intermediate stages are verification
    checkpoints, combinable when safe).  Ultimate goal: original binary +
    recovery facts → automated recovery tool → TRUE NATIVE (no interpreter,
    no CPU carrier, no DOS layout) with the oracle kept reachable via the
    generated bridge.  Design consequence for M3: the CPUless transformation
    consumes the recovery IR — never parses the emitted VMless Python.
  * docs/README.md here now carries the AUTHORITY WARNING: template-inherited
    docs in this repo are stale where they conflict with 2.0; authority order
    is dos_re_2.0.md → this ledger → everything else.

## CONVERGENCE CAMPAIGN: live-session blockers -> 4 generic capabilities + 2 facts (2026-07-17)

The owner's first live play of the VMless graph produced three blockers
(crash at lifted 1010:03E7 MAX_ITERATIONS on level load; fade crawl at ~1
frame/several seconds; the known deferred mid-frame-palette garbage on the
briefing).  Running the 2.0 loop on them — classify, fix the TOOLCHAIN or
record a FACT, regenerate, re-verify — surfaced and closed a chain of real
capability gaps.  Every one is now a permanent dos_re capability or an
explicit recovery fact; zero hand-edits to generated code.

1. RECOVERY FACT — 1010:03E7 is the speed-calibration routine; blocks 3-7
   spin on DS:1FCF for timer-ISR tick edges.  An ISR-fed wait cannot progress
   inside a lifted body (no IRQ mid-function).  -> lemmings/recovery_facts.json
   (keep_interpreted, evidence attached); lemmings/facts.py loads it;
   vmless_skip_set = computed boundary shadows ∪ facts ∪ sentinel entries.
2. GENERIC — liftlink --exclude-callees: a linked edge binds the callee's
   lifted body DIRECTLY (LINKS default), bypassing install-time skips; edges
   into keep-interpreted entries are now blocked ("excluded-callee").  The
   fade crawl was exactly this: the fade's linked call into excluded 46B9 ran
   its lifted body where the 46D7 sentinel could never fire, so whole
   wall-paced fades ran inside ONE boundary with zero frame presents.
3. GENERIC — the clock, twice:
   a) pass-counted parks (PASSES_PER_BOUNDARY=128): parking on EVERY head
      pass made each delay iteration its own boundary (the crawl's other
      half); an instruction-count threshold was wrong too (step counts are
      host-asymmetric).  A boundary is now the Nth registered-head pass — a
      pure GAME event, identical on every runtime, v1 pacing.
   b) no mode-change break: breaks at run-chunk edges are host-asymmetric
      (the b94 level-load divergence).  Every boundary now ends at an exact
      park; the calibration wait head 1010:04AA joined the input-wait
      registry (SENTINEL_KEYS now DERIVES from that registry).
4. GENERIC — VIRTUAL-TIME PRESERVATION (the big one): the PIT counter model
   derives from cpu.instruction_count, and lifted hooks advanced it 1/call
   vs the oracle's 1/instruction — every time-derived observable (the game
   reads port 40h in 1010:1602!) silently diverged.  emit.py
   count_instructions now: composes with link_map, marks functions
   owns_time=True (step() skips its dispatch +1 for them), and FLUSHES the
   pending count BEFORE every call-family line so a mid-block boundary park
   never loses executed instructions.  liftemit/liftlink emit counting by
   default; the differential test harness now asserts instruction_count
   equality on every lift.
5. GENERIC — sentinel entries excluded from linking (b0 divergence): 7CE6 is
   both a census entry and a sentinel address; a linked call binds the
   installed hook = the SENTINEL, whose contract is "interpret ONE
   instruction" — a non-parking pass returned to the lifted caller with the
   callee half-entered.  Sentinel addresses now join vmless_skip_set.
6. Census expansion (mechanical): seam inventory (artifacts/lift/
   seam_inventory.json) classified all interpreter seams; 39 near-call
   targets joined the census -> 202/202 entries lift clean, 270 edges into
   77 callers, emulate_call sites in re-emitted callers 525 -> 32.  Residue:
   10 second-generation targets (next sweep), 24 far-call sites (liftlink
   far-link capability TODO), INT vectors 21h/33h/10h/1Ah/60h/61h = the
   platform-effect map for adapter binding.

VERDICT (all byte-exact, full guest state + virtual time, per boundary):
  * 300 driven boundaries END-TO-END: boot -> menu -> F1 -> fade -> briefing
    -> click -> LEVEL LOAD (03E7 calibration) -> GAMEPLAY (mode 0D) — the
    exact path that crashed and crawled live.  CLEAN.
  * gameplay_settled / gameplay_start snapshots: CLEAN 60 boundaries each.
  * VMless wall: HOLDS (0 interp_one sites, 202 modules).
  * dos_re suite 449 passed; lint clean.
  * Wall clock over the driven 300: oracle 282s vs VMless graph 147s — the
    lifted graph is now ~1.9x FASTER than interpretation headless (coverage
    instrumentation off in the production corpus; verification-tier only).
  * Briefing garbage screen: the KNOWN deferred mid-frame raster-palette
    artifact (display-only; state byte-exact) — properly solved at the video
    adapter stage.

Clock/demo note: the boundary definition changed (pass-counted, no
mode-break) — old demos are void as expected; re-record after play.py is
reconciled onto tick_clock.

## DOCTRINE RATIFIED: automate-the-99% + the-demo-is-the-test (2026-07-17)

Owner ratified two sharpenings (landed in dos_re_2.0.md §3a/§3b and §2):

  * AUTOMATE THE 99%, ISOLATE THE 1%.  The keep-interpreted set is a QUEUE OF
    AUTOMATION GAPS, never a resting state: a completed VMless stage may not
    leave functions interpreted.  Current frontier accounting for this pilot:
    202 functions auto-promoted VMless; queue = 4 functions (03E7 env-wait +
    3 boundary-shadowed), each mapped in recovery_facts.json to the generic
    capability that dissolves it (scheduler-effect recognition / boundary
    heads as explicit yield effects inside lifted bodies).  Zero hand-edited
    generated implementations.  Promotion VMless -> CPUless -> native is
    AUTOMATIC for ordinary functions; the agent never maintains parallel
    hand-made stage versions.
  * THE DEMO IS THE TEST.  The recorded l1_dig_nuke demo corpus replaces the
    synthetic pilot_drive as the authoritative differential input:
    scripts/verify_demo.py replays the SAME semantic events on the
    interpreted oracle and the VMless graph in lockstep (the framework's own
    InputDemoPlayback) and diffs full state per boundary.  Staleness gate
    first (clock semantics changed since recording); a stale demo is migrated
    or re-recorded ONCE, never approximated with frame-number heuristics.
    Input models are investigated only if the same demo passes the oracle and
    diverges on the VMless side.

## THE DEMO CORPUS IS GREEN: full recorded session byte-exact on the VMless graph (2026-07-17)

scripts/verify_demo.py replayed the owner's recorded demo
(demo_l1_dig_nuke_cold2: 194 real events — menu -> F1 -> briefing -> click ->
level load -> dig -> nuke -> debrief) on the interpreted oracle and the full
VMless lifted graph IN LOCKSTEP (one InputDemoPlayback cursor,
apply_to_runtimes), diffing full guest state + virtual time at every
boundary:

    DEMO REPLAY ORACLE-CLEAN: 980 boundaries, modes ['0D','10'], gameplay
    REACHED — zero divergences, zero interpreter fallbacks on the corpus.

The staleness gate passed WITHOUT migration: the recorded demo traverses the
same semantic path under the pass-counted clock (gameplay at b65; original
recording end b916).  Getting there surfaced the remaining boundary-head
frontier via the NEW budget fail-loud in tick_clock (a boundary that exhausts
its step budget without a head park now raises with the spin's cs:ip and
instructions to register the head — never grinds silently):

  * 1010:04BA — the calibration's SECOND tick-edge wait (04B6..04BF count
    loop).  The earlier drive run had merely been IRQ-phase-lucky; the demo's
    different load phase exposed it deterministically.
  * 1010:47B1 + 47A9 — the debrief/results screen press-wait cycle and its
    release debounce (inside 1010:4566); twins 4453/4660 registered on the
    corpus env-wait scan evidence.

All heads live in input_waits.py with evidence; SENTINEL_KEYS derives from
the registry; no corpus regeneration was needed (all are interior to the
already-interpreted 4566/03E7).  Frontier accounting unchanged: 202 functions
auto-promoted, 4-function keep-interpreted queue, zero hand-edited generated
code.  The synthetic pilot_drive is retired from verification duty
(demo corpus + hook_bisect are the loop); it remains only as a liftverify
exercise driver.

## M2 RESIDUE CLOSED MECHANICALLY + RECOVERY IR v0 LANDED (2026-07-17)

Continuing the ordered plan, all judged by the demo corpus:

  * CENSUS ROUND 2: the 10 second-generation near-call targets joined the
    census -> 212/212 entries lift clean, VMless wall HOLDS.
  * FAR-CALL LINKING (new generic dos_re capability): hooks.
    call_installed_hook_like_far_call (far return frame; all-retf-exit
    callees, mirroring the near rule), emit far_link_map, liftlink far edges
    with the same structural + exclusion semantics.  Result: 281 near + 19
    far edges into 97 callers; ZERO emulate_far_call sites remain; residual
    interpreter seams in the whole corpus: 27 emulate_call sites (excluded
    keep-interpreted callees + non-linkable exit shapes) + INT dispatch.
    Differential far-link e2e test incl. virtual-time equality.
  * RECOVERY IR v0 (docs/recovery_ir.md + tools/irgen.py + liftemit
    --from-ir): binary+snapshot+entries+facts -> one deterministic
    recovery_ir.json (CFG, machine ops, calls, effect tags — int21_dos/
    port_pit/env_wait/... — provenance, fail-loud unsupported ledger).  The
    VMless emitter now CONSUMES THE IR: fetch/probe reconstructed from the
    document, ONE decoder re-elaborates (no second decode path).
    EQUIVALENCE GATE PASSED: IR-path corpus byte-identical to the scan-path
    corpus, 212/212 modules; synthetic round-trip test in the suite.
  * VERDICT: DEMO REPLAY ORACLE-CLEAN, 980 boundaries, on the far-linked
    212-function graph (full recorded session, state + virtual time).
    dos_re suite 451 passed; lint + doc links clean.

Artifacts: artifacts/lift/recovery_ir.json (regeneratable), link_report.json
(near+far edges), entries.txt (212).  Next: liftlink edges FROM the IR
(v0 success criterion, drops its private rescans), then the CPUless analyses
begin on the IR (M3) — and scheduler-effect recognition to dissolve the
keep-interpreted queue.

## RECOVERY IR v0 COMPLETE — the pipeline is IR-centric end to end (2026-07-17)

The last v0 criterion landed: liftlink takes code identity FROM THE IR
(dos_re.lift.ir — the shared re-elaborator both tools consume; no snapshot
rescans).  Equivalence gates on this pilot: the IR-path corpus is
byte-identical to the snapshot path BOTH unlinked (212/212) and LINKED
(near+far edges + exclusions).  The canonical pipeline is now:

    irgen (binary + snapshot + entries + facts) -> recovery_ir.json
    -> liftemit --from-ir   (VMless modules, wall-checked)
    -> liftlink --from-ir   (structural near+far links, fact exclusions)
    -> install_vmless_graph (scripts/play_vmless.py)
    -> verify_demo          (the recorded corpus, lockstep, per-boundary)
    -> hook_bisect          (auto-localization on divergence)

Owner's steps 2-5 are DONE: M2 residue closed mechanically, IR v0 defined,
the VMless emitter (and linker) consume it, and the regenerated runtime is
proven oracle-identical (byte-identity + demo ORACLE-CLEAN).  Step 6 begins:
the CPUless analyses operate on the IR — register/flag liveness, stack
effects, call-signature inference — alongside scheduler-effect recognition
to dissolve the 4-function keep-interpreted queue.

## MENU PACING FIX + per-head park costs (owner report, 2026-07-16)

Owner testing play_vmless: menu animation paced wrong and holding an arrow to
change the rating "jumped from first to last instantly."  Root cause: the
tick clock charged EVERY boundary head a uniform 1-pass cost, so the menu's
per-frame scroller pass (1010:7CE6) and its input-poll spin (1010:46D7) were
paced identically — the boundary spanned ~128 scroller frames, and one held
arrow was sampled dozens of times per presented frame.

Fix (generic clock capability): input_waits.HEAD_KINDS classifies each head —
`frame_gate` (one pass IS one frame/tick: 7CE6 menu scroller, 0171 gameplay
tick) vs `pacing_spin` (a delay/poll iteration; 46D7 and the calibration /
debrief waits).  tick_clock._park_costs charges a frame_gate head the WHOLE
per-boundary quota (parks on its FIRST pass — one menu frame / one game tick
per boundary, the original cadence) and a pacing_spin head 1 unit.  The
emitted boundary observer now passes the head identity (4-arg ABI:
cpu.boundary_hook(cpu, head_cs, head_ip, resume_ip)) so the clock applies the
right cost per head.

Validated on the oracle (this demo, demo_lemmings_20260716_122445): the main
menu renders correctly and the rating selector steps Fun -> TRICKY under the
recorded arrow taps (NOT jumped to last); the demo reaches a Tricky gameplay
level.  70 menu boundaries now replay in ~11s (frame-gated) vs a prior
timeout.

Palette note (owner): the level-entry / "TRICKY" briefing shows a wrong
palette on half the screen — the KNOWN deferred mid-frame palette-switch
artifact (display-only; guest state stays byte-exact, both demo differentials
pass through it).  Proper fix is per-scanline palette at the VIDEO ADAPTER
stage, not the reverted raster prototype.

## EXE-INDEPENDENCE WALL — M2 accepted, EXE-free strict VMless (2026-07-16)

The strict-VMless runner is now PHYSICALLY independent of `vgalemmi.exe`: the
executable goes into the recovery pipeline at build time and the runtime never
sees it again (dos_re/docs/dos_re_2.0.md §1a′).

Pipeline / artifacts:
- `scripts/build_vmless_boot_image.py` runs the loader (PKLITE self-extractor +
  machine-type menu, interpreted) from the EXE to the canonical
  post-decompression entry (CS 1010:0000, game stack; 408558 loader
  instructions), captures memory + machine state, and POISONS the recovered
  code — every IR-decoded instruction byte is zeroed (34,711 bytes over 121
  runs; 0 recovered code bytes remain).  Output: `generated/vmless_boot/`
  (`memory_1mb.bin`, `state.json`, `manifest.json`).  `generated/` is
  git-ignored (carries original-game memory).
- One `code_as_data` range preserves the self-checksum at CS:188F (10 bytes):
  1010:8343 XORs those bytes and stores the checksum at CS:83B8/83BD; zeroing
  them made the checksum 00 vs the original 3F.  Declared in
  `recovery_facts.json` (`code_as_data`), consumed by the builder — not a
  hand-edit.

EXE-free runtime:
- `dos_re.runtime_core.create_runtime_from_image` + `dos_re.snapshot_headless.
  load_snapshot_headless` build the runtime from the image alone
  (`program.exe is None`).  The EXE loader (`create_runtime`/`load_mz_program`)
  was split into modules the VMless graph never imports (runtime.py,
  snapshot.py); `player.py` imports the loader lazily so an override keeps it
  off the graph.
- `lemmings/vmless_boot.py`: `load_vmless_boot` arms the interpreter poison
  (`cpu.interp_forbidden`) from step 0 and disables the entry-signature guard
  for the poisoned image (`cpu.code_poisoned`); `exe_access_guard` refuses the
  EXE by name AND content hash.
- `scripts/play_vmless.py` now consumes ONLY the boot image (no `--exe`), runs
  the whole session inside the file-access guard, and prints the derived
  `EXE-independence wall: HOLDS` banner.

Guards / acceptance (all green):
- `scripts/lint_vmless_independence.py` — static import-graph proof (14 modules,
  no loader edge; lazy/deferred loader imports reported but off the load-time
  graph).
- `scripts/audit_vmless_boot_image.py` — no bundled executable; every recovered
  code byte poisoned or declared `code_as_data`.
- `scripts/acceptance_vmless.py` — M2 gate: interpreted EXE oracle vs the EXE-free
  poisoned candidate, MASKED on the poison ranges, replaying the cold2 demo:
  **932 boundaries masked-clean to gameplay (mode 0Dh); poison armed from step 0
  never tripped; guard never fired.**
- `tests/test_vmless_cleanroom.py` — boots + runs to gameplay in a temp dir with
  the EXE physically absent; guard blocks the EXE by name and by hash; lint +
  audit pass.  460 dos_re + 14 parent tests still green.

BOTH VMless-stage walls now hold (execution + EXE-independence); M2 is accepted.
Next: CPUless (M3) de-carrier passes on the shared recovery IR.

## DOS_RE 2.0 CONSOLIDATION -- ownership cleanup between M2 and M3 (2026-07-16)

Milestone re-verified with fresh runs, then consolidated (full detail:
docs/lemmings/vmless_consolidation_audit.md):

- Promoted to dos_re: EXE-independence runtime enforcement (dos_re/independence.py),
  boot-image build core (dos_re/bootimage.py), generic independence lint +
  boot-image audit (dos_re/tools/), EXE-free runtime core split
  (runtime_core.py / snapshot_headless.py), ASCII-console-output lint,
  2.0 starter scaffold (tools/new_project.py), getting_started + migration docs.
- lemmings_port slimmed to game-specific material: inherited 1.0 method docs /
  prompts/ / examples/ removed; pitfalls/cookbook/enhancements/post_endgame
  promoted to dos_re/docs; dead template stubs (frame_verify, verification,
  pilot_drive) deleted; README/START_HERE/AGENTS rewritten as 2.0 pointers.
- template_dos_port RETIRED (README notice + banners; zero unique knowledge --
  it is a byte-identical older subset of this repo).
- pynuked_opl3 submodule removed from dos_re: opl3_fast is the default backend;
  the external package is an opt-in accuracy upgrade (DOSRE_OPL3_BACKEND=nuked).
- Mojibake fix: all runtime-printed strings ASCII-ified (em-dash rendered as
  "ÔÇö" under legacy console codepages); regression lints in both repos.
- DISPOSABILITY PROVEN: lifted corpus deleted and regenerated from the IR --
  247/247 byte-identical (modulo the intended ASCII banner fix); acceptance
  re-PASSED on the regenerated corpus (932 boundaries to gameplay).
- Deferred extractions (demo-gated, at M3 start): the exact-park boundary
  clock mechanism (tick_clock) and the closure-loop driver (close_corpus).

## M3 CPULESS -- kickoff on m3-cpuless (2026-07-16)

Phase 1 -- boundary-clock extraction (the deferred consolidation item):
the exact-park mechanism (raise-unwound parks, pass-counted quotas,
frame_gate/pacing_spin costs, sentinel/observer symmetry, budget backstop)
moved to dos_re/boundary_clock.py (generic BoundaryClock); lemmings/
tick_clock.py is now pure port configuration (heads from input_waits, the
128-pass knob, the fail-loud hint).  DEMO-GATED: acceptance re-run on the
extracted clock -- 932 boundaries masked-clean to gameplay, PASS.

Phase 2 -- the de-carrier analysis foundation (dos_re/lift/cpuless.py):
per-instruction register read/write + memory + stack effects for the 16-bit
subset (fail-loud refusal taxonomy for the rest), per-function CPU-ABI
inference (register INPUTS by backward may-liveness over the CFG; OUTPUTS =
all written registers, since the boundary differential observes the full
register file; stack-depth walk), and the corpus-wide promotion census
(tools/cpuless_census.py -> artifacts/m3/abi_census.json).

First census over the 247-function corpus:
  leaf (fully analyzable, emitter-ready today)   53
  calls-only (need near-call ABI composition)    46
  blocked (named missing capabilities)          148
  capability ranking: call-abi-composition 1014 sites,
  port-io-platform-effect 770, int-platform-effect 187,
  indirect-or-far-transfer 46.

Next: the pilot CPUless emitter over the leaf tier -- recovered/ projections
(no cpu.s, flags-as-values only where live, virtual-time count returned as a
platform effect) with generated CPU-ABI adapters in the lifted slots, judged
by the same demo differential.  Locked by dos_re/tests/test_cpuless_abi.py.

## M3 VERTICAL SLICE COMPLETE -- first automatic CPUless promotions (2026-07-16)

Owner corrections applied to the foundation before emitting:
(1) instruction counts are NOT part of the recovered API -- exact timing and
exit-flag reproduction ride a hidden _compat channel consumed only by the
generated adapter; (2) the full-CPU-snapshot comparison is the ADAPTER's
compatibility burden during promotion, not the recovered contract -- dead
registers/flags are omitted from the semantic API, and uncertain contracts
REFUSE loudly (never silently expose CPU state).

The repeatable slice (all generated from the shared recovery IR):
  recovery IR -> ABI/stack analyses -> strict promotion gate ->
  dos_re/lift/emit_cpuless.py -> recovered function (pure Python, no imports,
  no CPU object; semantic outputs only) + generated CPU-ABI adapter occupying
  the lifted slot (reads only inferred live-ins, writes inferred outputs,
  reproduces exit FLAGS from the touched-mask, applies RET ABI + exact
  per-path virtual time, owns_time) -> existing VMless graph -> verification.

Driver: dos_re/tools/cpuless_promote.py (census + --apply).  First strict
subset census over 247 functions: PROMOTABLE 7 (1010:123F, 1C82, 1ED1, 4B68,
4BBE, 4BC2, 570C); refusals: contains-call 83, port-io 66, stack-traffic 33,
contains-interrupt 27, indirect-control-flow 18, loop/jcxz+shift ops 9,
segment-register-mutation 3, boundary-or-dispatch-address 1.

Verification (scripts/verify_cpuless.py -- function-level differential, EXE
oracle at build time): interpreter vs adapter+recovered from the canonical
entry state with seeded-random registers/flags, comparing EVERY register, the
FLAGS word, the full-memory digest, and the virtual-time delta.  The gate
caught two real emitter defects before any demo ran: (a) logic ops must
PRESERVE AF (the interpreter's set_logic_flags leaves it; the emitter had
cleared+masked it), (b) moffs addresses decode into imm, not disp (writes
went to 0000).  Also fixed by inspection: 0x83 imm8 sign-extension, and the
ABI model now treats an 8-bit register write as a word-granularity READ of
the preserved half (entry-value leak refused otherwise).

RESULT: 7/7 functions x 16 randomized trials byte-exact; layer wall holds
(recovered/ imports no dos_re -- now exercised with real content);
re-promotion is byte-identical (deterministic); independence lint PASS;
suites 469 + 16.  Full-demo acceptance run recorded below.

Next M3 increments, by unblocked-corpus size: stack-traffic support (locals
+ balanced push/pop; +33), call-ABI composition (+83 with the promoted-callee
graph), loop/jcxz + shift/rotate semantics, then INT/port-io platform-effect
adapters.

## LIVE-PLAY GAP 1010:65D8 CLOSED -- gap snapshots become discovery corpus (2026-07-16)

Owner live session (pypy play_vmless) hit the wall exactly as designed:
VMLESS WALL VIOLATION at 1010:65D8 -- a computed dispatch (call ax in
1010:706F; the pointer is planted by 1010:0FB2) reached fresh code the
demo-and-snapshot discovery corpus had never exercised.  Fail-loud + gap
snapshot, zero silent wrongness.

Capability gained (close_corpus): live-play gap snapshots are now AUTOMATIC
discovery corpus.  Because a gap snapshot is saved by the POISONED runtime
(its recovered code ranges are zeroed), the collect-and-interpret diagnostic
mode must never run there; the new _collect_gap_snapshot replays it under
STRICT poison and harvests exactly one sound, evidence-backed address per
wall violation (one regeneration round per arrival).  Two collection
hygiene rules were learned the hard way: only snapshots whose recorded
status is a WALL VIOLATION qualify (the player also saves "program halted"
exit snapshots -- replaying those exits immediately), and a legitimate
in-replay game exit (HaltExecution) ends the run, it is not an error.

Closure: round 0 censused 1010:65D8 (fresh reachable entry, evidence in
dynamic_targets.json); round 1 DRY across snapshots + demo + the gap run.
Census 247 -> 248; boot image rebuilt (poison 34,966 bytes / 122 runs / 0
present; audit PASS); 7 CPUless promotions re-applied (same set; census
unchanged for the strict subset).  Gates: function differential 7x8
byte-exact; independence lint PASS; RESUME FROM THE OWNER'S CRASH STATE:
120 boundaries to gameplay (mode 0D), poison never tripped; full cold2
acceptance re-run recorded below; suites green.

## M3 TIER 2 -- stack traffic, segments-as-data, loop family (2026-07-16)

CPUless promotions 7 -> 11 (added 1010:04F9, 389F, 482F, 4FF8).  Emitter
capabilities, all judged by the function differential + the demo:

- STACK TRAFFIC: static per-address depth verification (consistent at joins,
  balanced at RET, never below the entry depth -- a pop into the caller frame
  would read the return address, machine-ABI data); push/pop r16, push
  seg/imm/rm, pop rm emitted as LITERAL SS:SP memory ops, because the pushed
  bytes are observable state (the boundary differential hashes full memory
  and stack residue persists below SP).  ``sp`` joins the recovered inputs
  only as an address base for these ops; balance keeps it out of the outputs
  and the adapter's RET ABI unchanged.  Still refused: pushf/popf (flags as
  stack data), ret n (stack args = tier 3), sp-as-data.
- SEGMENTS AS DATA: inside a leaf (no calls, no INTs, no mid-function IRQ
  delivery) ds/es are plain data -- pop ds/es and mov ds/es, r/m emitted as
  locals, ds/es join the semantic outputs.  Only cs/ss writes refuse.
- LOOP FAMILY: loop/loopz/loopnz (cx decrement, NO flag writes) + jcxz;
  test r/m,imm.
- One more half-register hole found BY THE GATE: mov al, moffs (A0) writes
  AL but must read AX's preserved high half (UnboundLocalError in the
  generated body, caught before any demo ran).

Gates: 11 x 16 randomized trials byte-exact (regs, FLAGS, full memory incl.
stack residue, virtual time); re-promotion deterministic; suites 469 + 16;
full cold2 acceptance recorded below.  Remaining refusal tail: sp-as-data 17
(bp-frames -> tier 3 stack args), shifts/rotates ~12 sites, string ops,
mul/div, then the big structural tiers (call-ABI composition 83, port-io 67,
INT effects 27, indirect 18).

## M3 TIER 3a -- pop-seg stack family + far-return taxonomy; 12 promoted (2026-07-16)

The "sp-as-data 17" tail dissolved on inspection: 23 of its 25 offending
sites were pop ds/pop es -- already emitter-supported but missing from the
stack-family exemption (their sp read tripped the refusal).  Fixed; the
remaining two functions exit via retf/iret and now refuse with the honest
name "far-or-interrupt-return (needs adapter variant)".

Promotions 11 -> 12: 1010:8343 joined -- the self-integrity checksum whose
code_as_data window (CS:188F) the boot image preserves; its recovered body
reads that window through mem exactly like the original.  Differential 12 x
16 byte-exact; suites 469 + 16; acceptance recorded below.  Next op-coverage
tail: string ops (lods/stos/movs +- rep; DF/IF as maskable compat flags with
a df-defined-before-use gate), shifts/rotates, mul/div, cmps/scas; then the
structural tiers (call-ABI composition 83, port-io 67, INT 27, indirect 18).

## M3 TIER 4 -- call-ABI composition (2026-07-16)

The first INTERPROCEDURAL de-carrier: recovered bodies call recovered
callees DIRECTLY (composition at the recovered level), promoted bottom-up
through the call DAG.  Promotions 12 -> 15 (+3CDE, 4B5C, 56E2; 56E2 composes
three calls to 570C in a cx-counted loop).

Mechanism:
- abi_scan gains callee_effects: a composed CALL contributes the callee's
  reads/writes (+ the machine call's own sp/ss) to the caller's dataflow, so
  the inferred contract is interprocedurally exact.
- Gate: CalleeContract (inputs/outputs/exit_flags) per promoted callee; a
  CALL composes when its target is already promoted, else still refuses
  "contains-call".  Flag must-defined analysis treats a composed CALL as
  defining the callee's must-defined exit flags -- what makes the ubiquitous
  "call G; jnz ..." idiom promotable; it also returns each function's own
  exit-defined flag set (its contribution to a caller's contract).
- Emitter: the recovered body writes the return-address bytes literally
  (observable stack residue), imports and calls the recovered callee, merges
  its exit flags through the compat mask, and accumulates its virtual-time
  cost.  ds/es/sp/ss ride the contract as needed.
- Driver: FIXPOINT over the DAG (3 rounds here) -- each round promotes every
  candidate whose direct callees are all already promoted.

Emitter correctness fix found by the differential: exit-seeded liveness -- a
register written on only SOME paths passes its entry value through on the
others, so every may-written register is read at the function's exits,
making the partially-written register a contract INPUT (else the emitted
passthrough references an unbound local).

Verification-harness realism (NOT emitter bugs; both surfaced only because
adding earlier-sorting functions shifted the shared RNG): (a) point ds/es at
a scratch segment (0x8000) so a memory-writing routine given a RANDOM pointer
cannot self-modify its own code -- the canonical-entry residual ds=1000 sits
0x100 below cs=1010, so ds:si aliased code and the interpreter self-modified
while the recovered body (logic from immutable IR) could not; (b) cx=0 wraps
`loop` to 65536 iterations (a real ISA behaviour both sides reproduce) -- kept
in the input space, budget raised to cover it.

Gates: 15 x 24+ randomized trials byte-exact (regs, FLAGS, full memory,
virtual time); re-promotion deterministic; layer wall holds (recovered/
functions import each other, never dos_re); independence lint PASS; suites
475 + 16; full cold2 acceptance recorded below.  Refusal tail now: port-io
67, contains-interrupt 28, contains-call 78 (further DAG depth needs the
op-coverage tail: shifts, string ops, mul/div), indirect 18.

## M3 TIER 5 -- shifts, string ops, mul/div: promotions 15 -> 42 (2026-07-16)

Op-coverage tier, every semantic mirrored from the INTERPRETER (the oracle):
- SHIFTS/ROTATES (shl/shr/sar/rol/ror; by 1, imm, or CL): closed-form with
  count &= 0x1F; count==0 touches NO flags (flag writes and the fmask update
  are emitted INSIDE the nonzero guard -- the dynamic mask earns its keep);
  shl/shr/sar set CF+ZF/SF/PF (AF untouched), rotates CF only; OF only
  defined at count==1.  The must-defined analysis knows the static cases
  (imm/1 counts define flags; CL counts define nothing).  rcl/rcr still
  refuse (CF-through chains).
- FLAG-CONTROL: clc/stc/cld/std/cli/sti as locals; DF (0x400) and IF (0x200)
  join the compat mask; composed-call merges propagate them.
- STRING OPS (lods/stos/movs +- rep): direction from the df local; the gate
  refuses "df-live-in" unless cld/std defines DF in-body before use.  A REP
  instruction counts as ONE instruction in the oracle's virtual time (per
  cpu.step), so the static per-block cost stays exact regardless of CX.
- MUL/IMUL (CF=OF=carry only, other flags untouched -- as the interpreter),
  DIV (no flags; fail-loud ZeroDivision/Overflow like the interpreter), NOP.

Composition cascaded: fixpoint now runs 6 rounds; promotions 15 -> 33
(shifts+strings) -> 42 (+mul/div/nop).  Refusal tail is now structural:
contains-call 68 (blocked by port-io/INT callees), port-io 67, interrupt 28,
indirect 18, df-live-in 12 (DF as a contract input -- small future tier),
stack-underflow 4, far-return 2, pushf/popf 1.

verify_cpuless hardening: the scratch data window is filled with SEEDED
pseudorandom bytes (a zeroed window starves data-driven scans of their
terminators); budget-exhaustion under a random input SKIPs the trial loudly
instead of failing (unbounded-under-random is not a correctness verdict --
the demo acceptance covers real behavior).  RESULT: 42 functions x 12 trials
byte-exact (13 skips); re-promotion deterministic; suites 475 + 16; full
cold2 acceptance recorded below.

## M3 TIER 6 -- port I/O as a PLATFORM EFFECT: promotions 42 -> 62 (2026-07-16)

The first platform-effect tier (dos_re_2.0.md section 4: DOS services and
hardware become reusable adapters, not CPU state).  A recovered function that
must reach the machine now computes over (mem, plat, *regs) and calls the
abstract `plat` interface -- it imports NOTHING, receives no CPU object, stays
CPU-carrier-free.

- dos_re/lift/platform.py: CpuPlatform binds `plat` to the interpreter's own
  port_reader/port_writer.  Virtual time is threaded EXACTLY: the recovered
  body passes each effect's instruction offset (block-static: _cost + the
  count of prior in-block instructions), and the platform sets
  cpu.instruction_count so a time-dependent read (PIT, VGA retrace latch)
  returns the interpreter's value.
- emit_cpuless: IN/OUT emit plat.inp/plat.outp; port from dx or the imm8; the
  adapter builds make_cpu_platform(cpu) and settles instruction_count at the
  absolute total.  CalleeContract.needs_plat threads plat through composition.
- cpuless.register_effects: IN/OUT become real dataflow (in writes ax + reads
  dx; out reads ax/dx) with a port_io flag; no longer a refusal.

Promotions 42 -> 62 (the fixpoint's 6 rounds now clear port leaves and the
calls above them).  Refusal tail is now the remaining structural work:
contains-call 50, df-live-in 47, contains-interrupt 29, indirect 27,
stack-underflow 19, far-return 4.

VERIFICATION BOUNDARY (important): a hardware-port function reads its port
address and buffer pointers FROM GAME STATE; random inputs give garbage ports
whose interpreter side effects (a stray OUT can corrupt the stack, redirecting
RET into hundreds of unrelated instructions) the static recovery cannot and
must not model.  So the function-level random differential verifies the 41
pure-compute promotions byte-exact and marks the 21 port/effect functions
DEMO-ONLY: their authoritative gate is the demo acceptance, which exercises
real port values and full-machine state.  RESULT: full cold2 acceptance PASS
(932 boundaries masked-clean, poison silent, all 62 live); 41/62 differential
byte-exact; re-promotion deterministic; suites 476 + 16; layer wall holds
(recovered/ imports no dos_re; only the adapter binds the platform).

## M3 TIER 7 -- two-backend platform + play_cpuless scaffold (owner directive, 2026-07-16)

Owner correction: platform effects must NOT become a dependency on the VMless
machine.  The VM binding is a transitional VERIFICATION backend; the same
recovered-facing contract must be implementable by a STANDALONE CPUless
runtime that owns its own clock and devices.

- dos_re/lift/platform.py, now TWO backends of one duck-typed contract
  (plat.inp/outp(port, width, cost)):
    VMlessPlatformAdapter    -- verification-only; binds effects to the live VM
                                (cpu port hooks + instruction_count).
    CPUlessPlatformRuntime   -- standalone; owns the historical mem + a
                                DOSMachine device model (pure hardware) + its
                                OWN virtual clock.  No CPU8086, no interpreter,
                                no lifted function.  Proven byte-identical to
                                the VM adapter on a promoted port function
                                (outputs, timing, palette/DAC device state).
- TIMING is now generated CPUless-compatible metadata, backend-independent:
  the recovered body threads a GLOBAL absolute instruction offset
  (_base + _cost + in-block offset) to each effect; a composed call passes the
  caller's absolute cost as the callee's _base.  PIT/VGA reads no longer
  depend on a VM owning the instruction counter.
- Broke the dos -> cpu import edge (new dos_re/x86.py holds the FLAGS bits +
  HaltExecution/UnsupportedInstruction), so importing the device model does
  NOT import the interpreter -- the play_cpuless import guard can be strict.
- scripts/play_cpuless.py (SCAFFOLD): CPUless roots -> direct recovered calls
  -> historical mem (data-only boot image) -> CPUlessPlatformRuntime.  An
  import guard physically blocks the interpreter / VMless installer / lifted
  modules / CPU-ABI adapters; an unpromoted function or unknown effect raises
  a structured CpuStandaloneWitness (never falls back).  Runs a promoted leaf
  AND a promoted port function fully standalone (EXE-free, VM-free, CPU-free).
- tools/cpuless_closure.py: runtime-closure metric from declared roots (walks
  the near-call graph; partitions promoted vs frontier with refusal reasons).
  Completion = every function reachable from roots is CPUless.

CURRENT CLOSURE from root 1010:0000: frontier = {1010:0000: contains-interrupt}
-- the whole game sits behind the INT tier (the next big unlock), which the
directive says to build on the same two-backend pattern (an explicit
request/response INT effect bundle, no CPU object).  play_cpuless proves the
ARCHITECTURE now; the clean-room demo replay becomes possible once the INT
tier closes the root's reachable graph.

Gates: 62 promotions unchanged; VMless demo acceptance re-run (below) confirms
the _base + x86 refactor is behavior-neutral; standalone tests +5; determinism
holds; independence lint + layer wall PASS; dos_re suite 477.

## M3 TIER 8 -- INT as a platform effect: promotions 62 -> 76 (2026-07-16)

INT on the same two-backend pattern (owner directive): an explicit
request/response REGISTER BUNDLE, no CPU object.

- plat.intr(num, regs, cost) -> regs contract on BOTH backends
  (dos_re/lift/platform.py).  The recovered body packages its live registers +
  flags, calls plat.intr, and unpacks the response (all flags marked defined).
  Native DOS/BIOS services (INT 21/10/16/1A/33/2F/15/11/12/67) run through the
  device model's own handler on an _IntCarrier register+memory shim (executes
  NOTHING -- not a CPU carrier); memory effects hit the shared historical mem.
  VMlessPlatformAdapter.intr is the verification binding (runs the interpreted
  oracle's service, saves/restores the VM regs); CPUlessPlatformRuntime.intr is
  the standalone owner.
- register_effects: a platform INT is an effect (reads+writes the reg bundle,
  touches memory, sets flags); INT 60/61 (the game's installed sound-driver
  vectors) refuse "vectored-int-call"; INT 20 refuses "program-terminate".
- The dos->cpu edge stays broken (dos_re/x86.py), so the INT carrier path pulls
  in no interpreter.

RUNTIME CLOSURE (cpuless_closure now walks the FULL static near-call graph):
from root 1010:0000 -- 190 functions reachable, 65 promoted, 125 frontier.
The root's own blocker moved INT -> contains-call (a call to an un-promoted
callee).  Frontier by reason: contains-call 45 (the bottom-up cascade, clears
as callees promote), indirect-control-flow 18 (the NEXT structural tier),
df-live-in, stack-underflow, vectored-int-call 5 (INT 60/61), op-coverage tail.

Verification: compute differential 41/76 byte-exact; INT/port functions
demo-only (random inputs can't supply valid DOS state); full cold2 acceptance
PASS (932 boundaries masked-clean, poison silent, all 76 live) -- the
authoritative gate for the 14 INT functions.  Re-promotion deterministic;
standalone + layer + ABI tests pass; dos_re suite 477.

## M3 TIER 9 -- indirect control flow becomes recovered dispatch: 76 -> 127 (2026-07-16)

The indirect-control-flow census bucket (29 fns) decomposed under EVIDENCE
(lemmings/probe_indirect.py: oracle demo replay with probes at every
FF-indirect site -> artifacts/lift/indirect_sites.json):

- 14 fns: DIRECT FAR CALLS 9A to static 1010:8808/8822 -- no dynamism.
  t9a: CALL FAR composes like a near call (4-byte far frame written
  literally, static CS), retf = legal exit (uniform ret-kind; adapter far
  variant pops IP then CS; verify_cpuless arms a far sentinel frame).
- jmp far [1FBE] (3 fns) -> F000:FF53, the BIOS dummy-IRET: an ISR chaining
  to the saved vector.  Honestly refused as far-vector-chain (isr tail) --
  the interrupt-frame tier's business.
- call ax @715B -> {6170, 6957, 6BDB} (real callbacks); jmp [si] @2911:01EA
  -> 7 in-segment jump-table targets; 4 sites never execute in the demo.

t9b: the dispatch pipeline (owner-directed shape): recovered caller ->
generated DISPATCH registry -> direct recovered target.
- recovered/_dyncall.py + dispatch.py (generated; no dos_re import, lazy
  importlib resolution): dyn_exec resolves a runtime CS:IP selector; an
  intra-function jump-table landing is a direct block transfer (_LOCAL);
  an UNKNOWN selector raises UnknownDispatchTarget (structured witness) --
  NEVER a CPU/lifted/interpreter fallback.
- Dispatch entries (recovery facts; probe evidence folded 2911:01B3 in via
  close_corpus, corpus regenerated DRY) become generated ALTERNATE ENTRIES:
  forced block leaders, _entry_ip compat channel, RESUME_ENTRIES on the
  adapter (installer-compatible), conservative full-bundle contract,
  dynamic-arrival seeding (no flags defined, stack depth 0).
- Promote driver: EVIDENCE GATE (a dyn-containing fn promotes only when
  every observed target is dispatchable) + ATOMIC promotion of mutually
  recursive dispatch clusters -- the seven-function 2911 sound-driver
  threaded interpreter promoted as one unit.
- DF-LIVE-IN DISSOLVED (49-fn bucket): DF undefined at a string op / dyn
  site / df-livein callee makes DF a hidden _df compat input; the adapter
  passes machine DF, composed callers pass their live df local --
  machine-correct along every chain (owner corrections respected: flags
  ride compat channels, never the semantic API).
- Demo acceptance caught a real dropped contract input: lodsb writes AL
  only, so the word-granularity write READS entry ax.  Fixed in
  register_effects; the failing acceptance is exactly the gate working.

Gates: dos_re 477 + port 21; differential 52/127 byte-exact, 0 fail; FULL
cold2 acceptance PASS with all 127 live (sound driver through recovered
dispatch); deterministic; play_cpuless --run-root stops at the root with a
structured witness; closure (follows far + dyn edges): 197 reachable, 107
promoted, 90 frontier.

## M3 TIER 10 -- op-coverage tail: 127 -> 179 (2026-07-16)

Exact interpreter-mirrored semantics for the last frequent-op refusals:
xchg (86/87 rm form incl. aliased halves, 91-97 ax forms), rcl/rcr
(the interpreter's (bits+1)-wide rotation through CF; CF-only flags, OF at
count 1; READING caller CF refuses as flag-live-in), xlat (D7), les/lds
(C4/C5), cmps/scas (A6/A7/AE/AF: per-iteration sub flags via a runtime
_fmask -- a repe/repne with cx=0 touches nothing; termination on ZF; a REP
instruction stays ONE instruction of virtual time).

## M3 TIER 11 -- stack-args ABI: 179 -> 214 (2026-07-16)

The tier-2 balance rule generalizes into a real stack-argument contract:

- NEGATIVE depth is legal: pops below the entry depth read the caller's
  frame -- literal, byte-exact memory (the composed model wrote the
  return-address bytes there literally, so even ret-addr-as-data idioms
  reproduce exactly).
- An unbalanced or varying exit makes sp a REAL CONTRACT OUTPUT: the body
  returns its runtime sp; the adapter pops the return address exactly
  where it now is, then applies a uniform ret N.
- Depth is a SET per address (conditional pops before a join fork the
  tracker); correlated caller/callee branches that would explode the set
  WIDEN TO UNKNOWN instead of refusing -- the runtime sp local is exact on
  every executed path, only the static exit-delta contract degrades.
- Composition forks on the callee's sp_deltas; unknown-delta callees make
  downstream depths unknown; the dispatch registry stays restricted to
  BALANCED near-return functions.

The 19 stack-underflow functions (VGA palette/DAC helpers popping
caller-pushed values around 53CA/5425/69AA) and their loop-calling parents
(531E/536C) promoted; callee-sp-escape, unbounded-depth and the
inconsistent-join buckets all dissolved.  verify_cpuless: a random walk
onto the int 21/4C program-terminate path now SKIPs loudly.

Remaining refusals (34 of 248): contains-call 14 (cascade), vectored-int 8,
boundary-or-dispatch 4, far/interrupt-return 3, isr far-vector-chain 3,
pushf/popf 2 -- the whole frontier is the INTERRUPT-FRAME family plus
BOUNDARY-YIELD.  Root blockers enumerated: 031E/3150 (vectored INT),
7CBC (boundary heads), plus their contains-call shadow.

## M3 TIER 12 -- the interrupt frame: 214 -> 224 (2026-07-16)

Game-installed vectors are CALLS INTO GAME CODE (standing owner rule).
Evidence first (lemmings/probe_vectors.py on the oracle demo): every
executed INT 61 dispatches to 2911:0000 -- the sound-driver AH-service
handler; INT 60 never fires; the INT 08 timer vector is 1010:4C47 (menu)
then 1010:17C7 (gameplay) -- the boundary/IRQ tier's facts.

- An INT 60/61 site composes the literal interrupt frame: the full FLAGS
  word (_flags_in compat input merged over runtime-defined bits by the
  live fmask), static CS, return offset -- then reads the RUNTIME IVT,
  dispatches through the generated HANDLERS registry (ivec_exec) to the
  recovered IRET-contract handler, and pops the frame with flags reloaded
  from the possibly-handler-modified stacked word.  Unknown vector =
  UnknownDispatchTarget witness.
- IRET is a legal exit kind: uniform, depth-0 gated, adapter variant pops
  IP/CS/FLAGS|0x0002 (interpreter-exact).  2911:0000, 16D4 (timer ISR)
  and F000:FF53 (the one-instruction BIOS dummy-IRET stub) promoted.
- _flags_in propagates transitively like _df; flags_livein functions are
  excluded from the near-dyn registry.

Remaining refusals (24 of 248): far-vector-chain 9 (ISR-tail family),
contains-call 8, boundary-or-dispatch 4, pushf/popf 2, other-vector 1.

t12b addendum: pushf/popf became literal flags-stack data (pushf composes
the exact word over _flags_in by the live fmask; popf reloads all tracked
bits | 0x0002 and must-defines the whole set); int3 rides the vector
dispatch (its runtime vector is the promoted BIOS dummy-IRET stub).
Promotions 224 -> 225 (91%).  Gates re-run green (477 + differential 0
failures + acceptance PASS all 225 live).  ROOT CLOSURE: 197 reachable,
187 promoted, 10 frontier -- contains-call 5, boundary-or-dispatch 4
(03E7/46B9/7CBC/7CE6 + the root's shadow), ret-kind-mismatch 1.  The
standalone demo now hangs on exactly one wall: BOUNDARY-YIELD (plus the
ISR far-vector family for IRQ delivery in the CPUless scheduler).

## M3 TIER 13 -- the last wall falls: 244 -> 268/268, ROOT CLOSURE COMPLETE (2026-07-16)

Every remaining structural construct dissolved in one tier:

- BOUNDARY OBSERVERS: a boundary head inside a recovered body emits a
  plat.boundary call AFTER the head instruction -- full live bundle +
  composed flags word + absolute virtual time in; possibly parked-and-
  resumed bundle, flags, and delivered-ISR cost out.  The standalone
  backend parks IN-LINE through a pluggable scheduler callback (composed
  callers keep their Python frames -- no unwind).  Parking functions (the
  10 root-chain functions) are STANDALONE-ONLY: recovered modules emitted,
  original lifted modules kept in the demo graph; the clean-room replay is
  their gate -- which is the milestone's own definition.
- ISR CHAINS: jmp far [saved-vector] dispatches the vector's recovered
  handler (HANDLERS) on the invoker's frame; the chained iret ends the
  interrupt.  IRET/chain exits accept any static depth (frame pops happen
  at the merged RUNTIME sp; alt-entry seeds make mid-ISR depths artifacts).
- MSC push-cs idiom: near CALL into a retf callee pops 4 (offset + the
  explicitly pushed CS); depth shifts by -2.  (Same idiom the Win16 batch
  taught liftlink.)
- adc/sbb: carry-inclusive results through the existing interpreter-exact
  formulas; FLAG LIVE-INS generally dissolved -- any flag read while
  undefined makes the full word the _flags_in input and every flag local
  initializes machine-correct from it.
- DIRECT SELF-RECURSION (root-region 4566): conservative full-bundle self
  contract, module-level self-call, no self-import.
- close_corpus STATIC CALL CLOSURE: every near-call target in the IR must
  be a census entry (found 1010:5473, the gameplay timer ISR's subroutine).

CENSUS: 268 functions, 268 promotable, ZERO refusals.
RUNTIME CLOSURE from root 1010:0000: 197 reachable, 197 promoted,
frontier 0 -- COMPLETE.  Registry: 207 selectors, 20 alternate entries.
Remaining for the clean-room milestone: the standalone demo scheduler in
play_cpuless (boundary callback: inputs + timer-IRQ delivery through
HANDLERS + per-boundary digest) and the oracle-digest acceptance script.

## M3 -- FIRST STANDALONE BOOT: play_cpuless --play (2026-07-16)

The live shell exists.  StandaloneProgram runs the recovered root
(func_1010_0000) on a worker thread; the emitted plat.boundary observers
park it at each quota-exhausted boundary head; the shell (dos_re.display,
numpy+pygame only -- the import guard armed the whole session) renders
from the shared memory at each park and releases one boundary per frame.
Host keys are delivered through the game's OWN recovered INT 9 handler
(16D4), timer IRQs through its recovered INT 8 (4C47 menu / 17C7
gameplay), the sound driver through recovered INT 61 (2911:0000) -- all
via HANDLERS with literal frames, popped at the merged runtime sp.

Headless smoke: 201 boundaries from the data-only boot image, title
screen in mode 10, 640x350 frame decoded, zero witnesses, error None.
No CPU8086, no interpreter, no lifted graph, no EXE.

    python scripts/play_cpuless.py --play

Remaining for the formal milestone close: the demo-replay scheduler
(playback events instead of host input) + per-boundary oracle-digest
acceptance (acceptance_cpuless.py).

## M3 -- CLEAN-ROOM MILESTONE COMPLETE: standalone byte-exact (2026-07-16)

play_cpuless replays the canonical cold2 demo BYTE-EXACT against the
interpreted oracle over all 964 boundaries (boot -> gameplay -> nuke ->
menu) with no CPU carrier, no interpreter, no lifted graph, no VM.  The
standalone recovered program IS the game.

The last bug was a STANDALONE-SCHEDULER bug (not a lifter bug -- the VMless
demo stayed byte-exact throughout, which is exactly how it was diagnosed):
a recovered ISR using the "pushf; push cs; push resume; jmp far [saved]"
call-old-handler idiom (menu timer 4C47 -> mouse poll 418C) relies on its
caller to RE-DISPATCH at the resume address after the chained handler's
iret.  The VM does this via its fetch/dispatch loop + RESUME hooks; the
standalone _deliver ran the handler once and stopped, so the mouse never
updated (glitches -> corrupted selector -> the 6CFC witness).  Fix
(play_cpuless._deliver): a re-dispatch loop mirroring the VM -- run the
handler, pop its iret frame, follow the resume (via the DISPATCH registry's
alternate entries) until control returns to the interrupted point.

Also landed: crash snapshots (generated/cpuless_crash_<ts>/: memory image +
last-park bundle + witness selector/regs); acceptance_cpuless.py (the
clean-room lockstep gate that localized the bug); and a generic
dispatch-loop iteration cap in the CPUless emitter (an unbounded spin fails
loud with the function + block instead of freezing).

Next: broaden the closure demos (other levels/inputs) through
acceptance_cpuless; then M4 (DOS-layout-less) -- replace the 1MB byte-image
with native data structures.

## M3b -- ABI-recovered CPUless (Stage 2b), slice 1: contracts PROVEN

The next milestone after M3 (owner spec; canon in dos_re docs/dos_re_2.0.md
Stage 2b + M3b): remove the historical CPU CALLING CONVENTION from public
recovered contracts while the memory image stays authoritative.

Slice 1 (was branch `abi-recovered`, merged to `main` 2026-07-18) = contract INFERENCE + end-to-end PROOF:

- `dos_re.lift.contracts` infers, per function over the recovery IR +
  composed call graph: semantic register parameters, caller-OBSERVED
  returns (interprocedural exit-liveness narrowing, decreasing fixpoint),
  stack-arg evidence, pointer-pair evidence, machine-private classification
  (sp/ss, cs-as-constant).  Observer-aware: boundary heads digest the full
  register file at parks, so park sites read/write everything and
  head/alt-entry functions widen (mirroring check_promotable); dispatch
  arrivals and dyn/vector targets stay conservative.
- Census (`dos_re/tools/contract_census.py` -> artifacts/abi/
  contract_census.json): 281/281 contract-promotable, 0 refusals; 204
  returns narrowed; 328 register outputs leave the public contracts; 122
  functions with pointer-pair evidence; 0 framed (register conventions
  throughout -- the stack-arg machinery is for compiled corpora).
- `dos_re.lift.emit_abi` + `dos_re/tools/abi_promote.py` generate
  `lemmings/recovered_abi/`: per function a PUBLIC ABI-recovered entry
  (semantic params; cs bound statically; ss:sp as one typed `stack` view
  until slice 2 de-stacks the cores) + a CONTRACT-PROOF SHADOW preserving
  the mechanical ABI with every census-dropped output XOR-perturbed.
- PROOF (`scripts/verify_abi_contracts.py`): the shadow loader substitutes
  all 121 poisoned shadows (sys.modules alias + retro-patch of ~95 stale
  module-level bindings), then the M3 clean-room acceptance gate replays
  the canonical demo.  Oracle-clean with poison active ==> nothing in the
  program or the boundary digests observes any dropped output: the
  narrowed contracts hold end to end.

Next (slice 2): re-emit the algorithmic cores against the recovered
contracts -- semantic signatures, push/pop as locals, recovered-to-
recovered calls without return-address mechanics -- keeping the mechanical
graph as the generated differential reference.

## M3b slice 2: DE-STACKED cores -- the leaf tier is memoryless-ready

The first real memory-dependency reduction (the M4 prerequisite): for the
destackable leaf tier, the machine stack leaves both the CONTRACT and the
MEMORY IMAGE.

- `emit_abi.check_destackable` proves a function's stack use is purely
  local (leaf-only, no ss-addressed memory incl. moffs/string overrides,
  no ss-value-as-data `push ss` idiom, no sp-as-data/frames, balanced
  virtual-stack depth on every path, no ret-addr touch, no parks/arrivals).
- `emit_abi.emit_abi_core` then emits the TRUE ABI core: semantic
  signature (no sp/ss, cs bound statically), push/pop as a Python virtual
  stack, observed-only returns + a compat channel (exit flags, virtual
  time) bit-identical to the mechanical emitter (same shared translator).
- Lemmings: **42 de-stacked cores emitted**; kept-mechanical census =
  the slice-3 work list: call composition 96 (near 81 / far 13 / ind 2),
  platform port-io 74, INT 26, alt-entry 11, observer 9, ret-addr-touch 8,
  stack-addressed-memory 6, flags-word-stack 5, iret 2, ss-value-as-data 1.
- VERIFIED (`dos_re/tools/abi_core_verify.py`, seeded differential
  `dos_re.lift.abi_diff`): **42/42 cores IDENTICAL to a fresh-emitted
  mechanical reference over 64 deterministic states each** -- observed
  returns, exit flags, virtual-time cost, and every semantic memory write;
  2 spin-wait functions raise the iteration cap identically on both sides.
  Harness lessons baked in: same-emitter-generation references (the
  shipped corpus predates the cs-constant-local), and a shadow-stack
  overlay on the mechanical side so seeded pointers cannot manufacture
  stack aliasing the real program never exhibits (its stack region is
  dedicated -- the same no-alias precondition the virtual stack assumes).

Next (slice 3): call composition on recovered contracts (ABI cores calling
ABI cores, no return-address mechanics), then platform effects (port-io /
INT tiers) and the ss-value/stack-addressed shapes as typed views.

## M3b slice 3: NEAR-CALL COMPOSITION -- ABI cores calling ABI cores

The recovered graph's interior starts to dissolve: a de-stacked core now
calls another de-stacked core DIRECTLY (its `_abi_core`), with NO
return-address mechanics -- the machine call convention leaves the
call edge, not just the leaf.

- `emit_abi.check_composable` extends the destack gate: a NEAR call to a
  target with a known `CoreContract` is delta-0 (balanced), everything else
  still refuses.  `_emit_composed_call` invokes the callee core, unpacks its
  observed returns, merges its exit flags through the compat mask, and
  accumulates its virtual-time cost -- the SAME two-tuple the mechanical
  composition consumes, so cost/flags stay bit-identical; no sp, no ret-addr
  bytes.  Flag-liveness runs with the composed callees' exit flags (the
  `call G; jnz` idiom analysed exactly as mechanical).
- `abi_promote --cores` promotes BOTTOM-UP to a fixpoint (mirrors
  cpuless_promote): a function emits once every near-callee is already an
  ABI core; a callee that never becomes a core leaves its callers refused
  (reported, never silently degraded).
- Lemmings: **42 -> 59 cores** (17 true compositions importing callee
  cores).  The refusal census redistributed as calls stopped masking deeper
  reasons: stack-addressed-memory 55 (was 6), leaf-only:call 64, INT 26,
  port-io 26, far-call 13, alt-entry 11, observer 9, ret-addr-touch 8,
  flags-word-stack 5, call_ind 2, iret 2, ss-value 1.
- VERIFIED: **59/59 cores IDENTICAL to a fresh-emitted mechanical CLOSURE**
  (abi_core_verify now emits the whole near-call subgraph fresh, same
  emitter generation, under a temp package) over 64 seeded states each.

Next (slice 4): platform effects (port-io 26 / INT 26) -- thread plat/_base
through the ABI core; then stack-addressed-memory and ss-value as typed
views (the shapes that still read the stack AS memory).

## M3b slice 4: PLATFORM PORT I/O in ABI cores

Platform effects reach the recovered ABI graph: a de-stacked core can do
port I/O directly, threading the platform interface and the absolute
virtual clock through its OWN semantic signature.

- `emit_abi._abi_needs_plat`: a core needs plat if it does port I/O or
  composes a needs_plat callee.  `_emit_portio` emits `plat.inp/outp` at
  the same absolute virtual time (`_base + _cost + offset-in-block`) the
  mechanical emitter uses.  The core signature becomes `_abi_core(mem,
  plat, *, _base=0, ...)`; a composed call threads `plat` and the call-site
  virtual time to a needs_plat callee (and omits them for a leaf callee --
  mixed composition in one body, verified live in core_1010_14a0).
- The public entry exposes `(mem, plat)` and hides `_base` (the clock
  starts at 0 for the graph's caller).
- Verifier (`abi_diff.PlatStub`): a deterministic `inp` keyed by (port,
  width, cost) -- identical on both sides only when the virtual clock
  agrees, so a cost/`_base` drift changes the value read and fails loudly;
  every port call is logged and the sequences compared.
- Lemmings: **59 -> 85 cores** (26 now thread plat).  Refusal census:
  stack-addressed-memory 56, leaf-only:call 52, INT 27, ret-addr-touch 15,
  far-call 13, alt-entry 11, observer 9, flags-word-stack 7, iret 3,
  call_ind 2, ss-value 1.
- VERIFIED: **85/85 IDENTICAL to fresh mechanical closures** over 64 seeded
  states each -- observed returns, exit flags, virtual-time cost, semantic
  memory writes, AND the port-call sequence.

Next: platform INT tier (27 -- DOS/BIOS services via plat.intr; the
game-vectored subset needs the recovered-handler dispatch), then
stack-addressed-memory (56) as a typed stack view.

## M3b slice 6a: the representation tightening (stack + contract surface)

Two debts the M4 phase would otherwise have inherited, removed:

- **The virtual stack is gone.** `check_composable` already proved a UNIQUE
  virtual-stack depth per ip, so push/pop resolve statically to numbered
  slot locals (`_slot_0 = bx & 0xFFFF` ... `bx = _slot_0`).  No stack
  object survives in a generated body.
- **The contract surface is register-free.** Anonymous positional
  parameters, positional tuple results; historical roles preserved as
  DOCUMENTATION on the public entry, not as API.  Register-named locals
  remain inside bodies (pure alpha-rename; classified as emission detail).

Greppable wall counters over the 101 cores, all zero: register-named public
params 0, register-keyed results 0, stack objects 0, mem-via-ss 0.
101/101 still IDENTICAL to fresh mechanical closures (64 seeded states).

**A latent gate gap surfaced and was fixed:** INT was never added to the
depth walk's successor set when the INT tier landed, so the walk stopped at
the first interrupt and the rest of each body went un-depthed -- which also
meant the stack-balance check silently skipped everything after an INT (no
function actually had a post-INT imbalance, but the check was weaker than
it claimed).  Depth coverage is now complete corpus-wide.

**Flag-liveness measurement (informs slice 6b).**  The cores contain 6437
flag-assignment lines, but `analyze.dead_flag_sites` proves only **355 of
3961 instruction sites (~9%)** are flag-dead -- because it is
SEAM-CONSERVATIVE (flags are observable at every call, INT, and exit) and
these composed cores are seam-dense.  So most flag computation is NOT
removable without weakening seam soundness, and the apparent "flag noise"
is mostly load-bearing.  Deferred as low-yield relative to touching the
shared translator; revisit if a cheaper-to-prove liveness appears.

## M3b slices 6c-7: contract roles, and ss-as-data-segment

**6c -- generated contract metadata.**  Each core emits a `_CONTRACT` block
(metadata, not API) giving every anonymous parameter its proven role:
`segment`, `pointer` (address-only, tagged with the segment parameter it
addresses through), `value`, or `mixed` (both address and value -- NOT
claimed as a pointer).  Corpus roles: 307 value, 119 segment, 56 mixed, 16
near-pointer.  FarPointer was investigated and REJECTED for this corpus:
only 13 cores have an unambiguous (segment, offset) pair, and cases like
1010:14A0 share ONE ds across TWO offsets -- a segment binding with near
pointers, which is what M4's ArrayRegion wants; wrapping each would
duplicate the segment and destroy the relationship.  The classifier is
conservative (it demands address-only use, and hand assembly does
arithmetic on pointer registers), so it is a HINT LAYER for M4's
address-expression pass, not a complete pointer recovery.

**7 -- ss as a data segment.**  The stack-addressed-memory tier was not the
bp-frame pattern at all: 49 of 56 use an explicit `ss:` override on a fixed
direct address with zero push/pop -- the small-model SS == DS idiom (and
those offsets coincide with globals already known at ds:0x00/0x02).  Such
an `ss` is a segment selector, not the stack carrier, so it is now an
ordinary semantic segment input.  Disqualifiers, refusal-first: a bp-based
EA that only DEFAULTS to SS (the frame idiom), any push/pop, and any CALL
(the mechanical composition writes the return address through ss:sp, so
frame and data share the segment indistinguishably).

101 -> 110 cores, 110/110 IDENTICAL to fresh mechanical closures.  Two
defects the differential rejected first: the shadow-stack overlay was
hiding genuine semantic ss writes, and the initial rule omitted the CALL
disqualifier.

## M3b slice 8: far-call composition + the static wall

**Far calls compose like near calls.**  In the ABI form the only machine
difference -- the 4-byte CS:IP frame -- does not exist, so the same
CoreContract composes, keyed by the static (segment, offset) target.  The
corpus has just 2 distinct far targets across 15 blocked callers.

**A real bug the differential caught (slice 7 regression): ss-as-data is
TRANSITIVE.**  1010:4DF8 takes ss as a semantic segment; 1010:368E composes
it but has stack traffic of its own, so its ss is stripped as
machine-private -- and the emitted call named a local that body never
binds.  The census decides ss per-function; the NEED flows through the call
graph, like df_livein/flags_livein/needs_plat.  Refused by name
(`callee-needs-ss-segment`); the real fix is transitive ss propagation.

**A quieter hazard:** `--apply` did not prune, so a core whose function had
just been REFUSED survived on disk (114 files vs a 113-entry manifest).  A
stale core can be imported by a sibling and silently shadow the refusal.
The output directory is now pruned to the emitted set.

**The static wall (`dos_re/tools/abi_gate.py`).**  10 counters that must all
be zero, plus a classified exception report (abi_promote records per-function
refusal reasons in the manifest).  Current state over 113 cores: **all
counters zero**; exceptions = leaf-only:call 52, stack-addressed-memory 50,
touches-return-address 15, alt-entry 11, call_far 11, observer 9,
flags-word-stack 7, game-vectored-int 5, call_ind 3, iret 3, ss-value 1,
callee-needs-ss-segment 1.

113/113 cores IDENTICAL to fresh mechanical closures (64 seeded states).

## Process: one command per slice, and incremental verification

The M3b slice loop is `census -> emit -> wall -> differential`, and running
it by hand cost real mistakes: a census not regenerated after editing
contracts.py, cores emitted without pruning (which left a REFUSED
function's module on disk).  `scripts/abi_build.py` runs all four in the
required order with this port's paths bound:

    python scripts/abi_build.py            # the whole loop, incremental
    python scripts/abi_build.py --no-verify  # structural check only (seconds)
    python scripts/abi_build.py --full       # ignore the cache, verify all
    python scripts/abi_build.py --only 1010:4B68

The cheap STATIC WALL runs before the expensive differential, so a
structurally-visible defect fails in seconds instead of after a 5-minute
run.

**Verification is incremental** (`--cache artifacts/abi/verified.json`): a
core is re-verified only when its generated source, IR record, contract,
the state count, or the TOOLCHAIN changed.  Invalidation is content-based
and proven both directions.  Only a fully green run publishes a cache.

**Where the time actually goes** (`--slow-ms`, corpus run = 295s):

    1010:1B42  103.0s      2911:03AA  47.7s     2911:0457  43.1s
    1010:5CDD   32.7s      1010:5B11  22.2s     1010:5D66  16.3s
    1010:59BB    8.5s

The cost is CONCENTRATED -- the top 7 are ~273s of 295s.  So the useful
lever is those functions (loop-heavy bodies and the two 20M-iteration
spin-waits), not the corpus size.

**Measured effect of the whole change:** a full slice loop with nothing
changed went from **4m49 to 2.0s** (census 0.7s + emit 0.3s + wall 0.7s +
differential 0.2s, 113/113 from cache).  That is not verification being
skipped -- it is the tool RECOGNISING that nothing feeding the proof
changed; touching the emitter, the contract analysis, or any core's source
re-runs the affected work in full.  The cache is gitignored (regeneratable,
like every other artifact).
