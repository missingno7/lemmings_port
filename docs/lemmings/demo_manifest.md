# <GAME> — demo manifest

<!-- Every PROMOTED demo (artifacts/test_oracles/) gets a row. The corpus is a
     measured artifact: track what it covers AND what it doesn't — blind spots
     are open risks in every status report (pitfall #22). Record deaths,
     game-overs, and full playthroughs early; happy-path demos flatter the
     code. Who recorded it matters for provenance: scripted (agent) vs played
     (human, via scripts/play.py --record-demo). -->

| Demo | Frames | Source | Covers | Recorded over |
|---|---|---|---|---|
| test_oracles/<name> | ~N | agent-scripted / human-played | <levels, transitions, behaviours reached> | <hook tier / --safe-hooks / oracle-only> |

## Corpus blind spots (open risks)

<!-- Levels/behaviours/RNG paths NO demo reaches. Each is a standing request:
     either script it or ask the human to play it. -->

- <e.g. "no demo reaches the level-3 boss's second phase">

## Promoted demos (native-recovery pilot)

| Demo | Recorded | Covers | Replay proof |
|---|---|---|---|
| `test_oracles/demo_l1_dig_nuke_cold_20260715_164617` | owner, cold start | boot → machine menu → main menu → briefing → L1 gameplay → digger assignments → nuke → level end | 474/474 events, 82.0M steps, complete (2026-07-15) |
| `test_oracles/demo_l1_dig_nuke_20260715_163353` | owner, warm | L1 gameplay → diggers → nuke → level end | 352/352 events, 52.0M steps, complete (2026-07-15) |

Blind spots still open: level completion by SAVING lemmings (exit reached), builders/bashers/blockers/floaters/climbers, game-over, level 2+, FX/music toggles.
