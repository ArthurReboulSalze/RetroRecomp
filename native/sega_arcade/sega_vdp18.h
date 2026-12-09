/* The Sega 315-5313 (the Mega Drive's video chip) as the System 18 uses it: a second picture between the tilemaps, not the machine's clock. Adapted from MAME's
 * src/devices/video/315_5313.cpp (license:BSD-3-Clause, copyright-holders:David Haywood; licenses/sega-arcade.md), in the way its System 18 driver runs it.
 *
 * The board gives the time: sega_vdp18_line at the start of each of the 262 lines, sega_vdp18_render a microsecond later, as MAME does. A line is palette numbers: the board
 * shows the pixels whose low four bits are not 0, with the chip's 64 plain colours; shadow and highlight only matter here by what they hide, as in MAME.
 * Left out, as nothing of the board uses it there: the interrupts, the sound, the interlaced pictures (counted in `unsupported`). A DMA is done at once and the 68000 waits. */
#ifndef SEGA_VDP18_H
#define SEGA_VDP18_H
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
#define SEGA_VDP18_WIDTH 320
#define SEGA_VDP18_STATE_BYTES (0x10000u + 0x400u + 0x80u + 0x80u + 0x20u + 40u)

typedef struct {
    uint16_t (*read_word)(void *context, uint32_t address);     /* the 68000's space, for a DMA */
    void (*wait)(void *context, unsigned nanoseconds);          /* the 68000 stands still */
    void *context;
} sega_vdp18_board;

typedef struct {
    const sega_vdp18_board *board;
    uint16_t vram[0x8000], sprites[0x200], cram[0x40], vsram[0x40];             /* `sprites`: the chip's own copy of the sprite table */
    uint8_t regs[0x20];
    uint16_t part1, part2, address, fill_length;
    uint8_t code, pending, fill, collision, interrupt, vblank, mode, odd;       /* mode: interlace, taken at line 0 */
    uint16_t line[SEGA_VDP18_WIDTH];                            /* 100h: not the backdrop, then the colour. Derived, not saved: the board renders again */
    uint64_t unsupported, dma_words, data_reads, status_reads;  /* counts for the report */
} sega_vdp18;

void sega_vdp18_init(sega_vdp18 *vdp, const sega_vdp18_board *board);
/* The offset is in bytes, 0 to 15. `line` and `across` (0 to 479) say where the beam is. */
uint16_t sega_vdp18_read(sega_vdp18 *vdp, unsigned offset, unsigned line, unsigned across);
void sega_vdp18_write(sega_vdp18 *vdp, unsigned offset, uint16_t data);
void sega_vdp18_line(sega_vdp18 *vdp, unsigned line);
void sega_vdp18_render(sega_vdp18 *vdp, unsigned line);         /* 0 to 223 */
uint32_t sega_vdp18_color(const sega_vdp18 *vdp, unsigned number);              /* 0xRRGGBB of one of the 64 */
void sega_vdp18_state_get(const sega_vdp18 *vdp, uint8_t *block);
int sega_vdp18_state_check(const uint8_t *block);
void sega_vdp18_state_set(sega_vdp18 *vdp, const uint8_t *block);               /* a block that was checked; the counts stay */
#ifdef __cplusplus
}
#endif
#endif
