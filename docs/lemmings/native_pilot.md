# Native-recovery pilot — Lemmings as the first automatic-extraction target

*Campaign ledger. Started 2026-07-15. Resume from here + git; see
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
