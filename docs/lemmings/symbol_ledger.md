# Lemmings (DOS, VGA) — symbol ledger

<!-- Load segment: PSP=0x1000, program image at CS 0x1010 (deterministic MZ
     layout after the PKLITE stub decompresses).  Menu/boot code lives in the
     0x1010 segment; addresses below are CS:IP unless noted. -->


<!-- Address → name → evidence. Every semantic name must be reversible to
     oracle evidence (methodology.md): a name here without an evidence entry
     is a GUESS and must say so. Address-level names (scan_4537, decode_81AE)
     are fine and often permanent — a kept address name is cheaper than an
     encoded false abstraction (pitfall #1). -->

## Code

| Address | Name | Status | Evidence |
|---|---|---|---|
| 1010:121B | text_puts_int21 | OBSERVED | `mov dl,[bx];inc bx;and dl,dl;jz;int 21h AH=02` — prints the NUL-terminated machine-type menu string in text mode 3 |
| 1010:009A | boot_media+video_probe | OBSERVED | after INT 21h AH=1Bh reads media byte, INT 10h AH=0Fh stores video mode/page; part of early machine detect |
| 1010:059F | int61_detect | OBSERVED | `mov ah,1;int 61h;and al,al;jz` — nonstandard probe; AL==0 (no TSR) is the taken/benign path |
| 1010:988B | blit_menu_glyph? | OBSERVED (candidate) | writes graphic bytes (e.g. 0x3F) across planes into mode-10h VRAM; draws menu foreground AND the disputed background pixels — needs oracle grounding before naming |
| 1010:98D5 | blit_menu_glyph_plane? | OBSERVED (candidate) | sibling of 988B; single-plane (map-mask 2) write of the same data |

## Data / state

<!-- DGROUP offsets, tables, buffers. Width matters: the same bytes read at
     two widths are TWO entries (pitfall #2). -->

| Address | Width | Name | Status | Evidence |
|---|---|---|---|---|
| DS:0x27D8 | byte | <name> | OBSERVED | <who reads/writes it, seen where> |

## Naming candidates (not yet earned)

<!-- Hypotheses awaiting a second independent evidence path. -->
| 1010:46D7 | frontend_delay_poll_head | OBSERVED | 3DAh scan-line delay/poll loop; 1.7k addr samples while parked at briefing; input-wait boundary (input_waits.py) |
| 1010:4566 | frontend_orchestrator? | OBSERVED (candidate) | 729 insts/190 blocks, called once (codemap); census region 00FB..4E37 |
| 1010:3944 | perframe_far_tail_fn | OBSERVED | called 262×/frame; 39 insts spanning 17KB (far tail) — drove the byte-budget fix |
| 2911:0000+ | sound_driver_segment | OBSERVED | runtime-materialized module (adlib.dat); dispatcher at 2911:01EA (jmp rm16); bytes final only post-init |
| — | gameplay page flip | OBSERVED | display start ping-pongs 02C2↔27E2, exactly 1 flip / 3 driver-frames (50/150) |
