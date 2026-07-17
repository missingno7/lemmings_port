"""Read the live lemming array from game memory -- the renderer's entity feed.

Reverse-engineered (see RENDER_MAP.md, "Lemming array"): during gameplay the
sim keeps up to 45 lemmings in a flat array of 45-byte records. The per-frame
update loop (func 1f19, cx=0x2D=45) walks every slot; active slots have a
non-zero record. Fields we rely on (little-endian, offsets within a record):

    +0  byte   animation frame counter (cycles within the current action)
    +1  word   action id (9 = walker, 4 = faller/just-spawned; more TBD)
    +5  word   world X (level pixels; independent of the game's camera)
    +7  word   world Y (level pixels, 0..~160 -- the level height)
    +9  word   dx / sub-pixel step (signed; e.g. 0xFFF8 = -8)

These are WORLD coordinates (confirmed: X ran 494..588 while the camera sat at
its 0x148 clamp), so the enhanced renderer places sprites in level space and
lets the free camera map them -- no dependence on where the game scrolled.

Pure reads; no game mutation. Host- and pygame-agnostic.
"""
from __future__ import annotations

from dataclasses import dataclass

DATA_SEG = 0x19B9          # unified data+graphics segment during gameplay
ARRAY_BASE = 0x00B0        # ds:0x00B0 -- first lemming record
RECORD_SIZE = 45           # 0x2D bytes per slot
SLOT_COUNT = 45            # 0x2D slots (the update loop's cx)

# record field offsets
F_FRAME = 0x0
F_ACTION = 0x1
F_X = 0x5
F_Y = 0x7
F_DX = 0x9

# action ids seen so far (extend as decoded)
ACT_FALLER = 4             # also the initial state of a just-released lemming
ACT_WALKER = 9


@dataclass
class Lemming:
    slot: int
    x: int                 # world pixels
    y: int                 # world pixels (0..~160)
    action: int
    frame: int             # animation frame counter
    dx: int                # signed sub-pixel step (facing: <0 left, >0 right)

    @property
    def facing_left(self) -> bool:
        # dx is a signed 16-bit; treat the sign as facing
        return self.dx >= 0x8000


def _mem(rt):
    return rt.cpu.mem.data


def _rw(mem, lin: int) -> int:
    return mem[lin] | (mem[lin + 1] << 8)


def read_lemmings(rt) -> list[Lemming]:
    """Every currently-active lemming (non-zero record), in slot order.

    A record is considered active if its first 12 bytes are not all zero --
    freed/never-used slots stay zeroed. Cheap: 45 short reads."""
    mem = _mem(rt)
    base_lin = DATA_SEG * 16 + ARRAY_BASE
    out: list[Lemming] = []
    for slot in range(SLOT_COUNT):
        rec = base_lin + slot * RECORD_SIZE
        if not any(mem[rec:rec + 12]):
            continue
        out.append(Lemming(
            slot=slot,
            x=_rw(mem, rec + F_X),
            y=_rw(mem, rec + F_Y),
            action=_rw(mem, rec + F_ACTION),
            frame=mem[rec + F_FRAME],
            dx=_rw(mem, rec + F_DX),
        ))
    return out


def out_count(rt) -> int:
    """Number of lemmings currently out (active records). Matches the HUD's
    'OUT n' -- a quick sanity hook for the array base/stride."""
    mem = _mem(rt)
    base_lin = DATA_SEG * 16 + ARRAY_BASE
    return sum(1 for slot in range(SLOT_COUNT)
               if any(mem[base_lin + slot * RECORD_SIZE:
                          base_lin + slot * RECORD_SIZE + 12]))
