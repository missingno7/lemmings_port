"""NATIVE OVERRIDE for 1010:5D94 -- a readable form of an EGA draw-mode setup.

The FIRST rendering leaf refactored under the systematic "understand the
renderer from the leaves up" pass (see lemmings/native/RENDER_MAP.md). A
byte-exact drop-in for the generated lemmings.recovered.func_1010_5d94: same
outputs dict + _compat, proven by the acceptance gate. Hand-written, not
generated -- but every memory write, port write and the cost are identical, so
it IS the same function, just legible.

WHAT IT DOES.  Configure the EGA for the game's planar blit, and point ES at
video memory:

  Sequencer Map Mask (index 2) = 0x0F   -> a CPU write lands in all 4 planes
  Graphics Controller:
    Mode           (index 5) = 0x08     -> read mode 1 (read = colour compare)
    Colour Compare (index 2) = 0x08     -> compare against colour 8
    Don't-Care     (index 7) = 0x08     -> only plane 3 participates in compare
  ES = 0xA000                            -> subsequent stores go to VRAM
  [ds:0x4] = 208 (0xD0)                  -> a draw parameter the caller reads back

Each OUT is mirrored to the ss-relative shadow the game keeps (it reads these
back at [ss:0], [ss:4], [ss:6], [ss:8] rather than re-reading the port). The
per-OUT cost offsets (+3/+7/+10/+13) reproduce the original per-instruction
virtual-time accounting; the PIT phase depends on it, so it is part of
byte-exactness. Total cost 18.
"""


def func_1010_5d94(mem, plat, *, _base=0, ds=0, ss=0):
    # Sequencer, Map Mask (idx 2) <- 0x0F: writes go to every plane at once.
    mem.ww(ss, 0x8, 0x0F02)
    plat.outp(0x3C4, 0x0F02, 2, _base + 3)
    # Graphics Controller: Mode(5)=8, Don't-Care(7)=8, Colour-Compare(2)=8.
    mem.ww(ss, 0x0, 0x0805)
    plat.outp(0x3CE, 0x0805, 2, _base + 7)
    mem.ww(ss, 0x6, 0x0807)
    plat.outp(0x3CE, 0x0807, 2, _base + 10)
    mem.ww(ss, 0x4, 0x0802)
    plat.outp(0x3CE, 0x0802, 2, _base + 13)
    mem.ww(ds, 0x4, 0x00D0)                 # [ds:4] = 208, a draw parameter
    # ES = A000 (VRAM). ax also ends at 0xA000: the original loads it into ax
    # first (`ax=0A000h; mov es,ax`), and nothing overwrites ax after, so the
    # returned ax is 0xA000 -- NOT the last port value. dx is the last GC port.
    return ({'ax': 0xA000, 'dx': 0x3CE, 'es': 0xA000},
            {'flags': 0, 'fmask': 0, 'cost': 18})
