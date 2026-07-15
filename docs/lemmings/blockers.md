# <GAME> — blockers

<!-- A slice that can't be finished byte-exact is REVERTED FULLY and logged
     here — never worked around. A returning agent scans this file before
     picking targets: blockers often dissolve once a lower layer is recovered
     (pitfall #20). Move resolved entries to the bottom with the resolution. -->

## Open

### YYYY-MM-DD — <one-line symptom>

- **Where:** <CS:IP / routine / subsystem>
- **Evidence:** <trace/snapshot/divergence-artifact paths — enough to reproduce>
- **Attempts:** <what was tried (~2 focused attempts before logging), what each showed>
- **Hypothesis:** <best current theory, marked as theory>
- **Likely unblocks when:** <e.g. "the collision layer below is recovered">

## Resolved

### YYYY-MM-DD — <symptom> → resolved YYYY-MM-DD

- **Resolution:** <what actually unblocked it — often not the hypothesis>

> **Native-recovery pilot:** active blockers are tracked in
> [native_pilot.md](native_pilot.md) §"Blockers queue" (single source during
> the pilot). Current open items there: --lift-snapshot bytes authority
> (2911 driver), 1010:1BAF verify-timeout retry, in-level idle-park head for
> the tick clock.
