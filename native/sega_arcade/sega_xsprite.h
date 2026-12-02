/* The zoomed sprites of the Sega X Board, adapted from MAME's src/mame/sega/sega16sp.cpp (license:BSD-3-Clause, copyright-holders: Aaron Giles;
 * licenses/sega-xboard.md).
 *
 * 256 sprites of eight words. The processor writes one RAM while the chip draws from the other: a write to the trigger exchanges them. Drawing WRITES the
 * last word of each sprite (its current address), which the processor can read after the next exchange: the ranges of lines the board draws, and their
 * order, are part of the result. */
#ifndef SEGA_XSPRITE_H
#define SEGA_XSPRITE_H
#include <stddef.h>
#include <stdint.h>

#define SEGA_XSPRITE_WORDS 0x800
#define SEGA_XSPRITE_WIDTH 320
#define SEGA_XSPRITE_NONE 0xffffu                             /* no sprite on this pixel */

typedef struct {
    const uint8_t *rom;                                       /* the board's: little-endian 32-bit words, eight pixels each */
    size_t rom_bytes;                                         /* banks of 40000h bytes */
    /* Saved by the board with its RAMs. */
    uint16_t ram[SEGA_XSPRITE_WORDS], shown[SEGA_XSPRITE_WORDS];
} sega_xsprite;

void sega_xsprite_init(sega_xsprite *sprites);                /* power-on; the board's fields are kept */
void sega_xsprite_exchange(sega_xsprite *sprites);            /* a write to the trigger */
/* Lines first to last included of a picture of SEGA_XSPRITE_WIDTH pixels a line; `out` is its first line, and the lines drawn were filled with
 * SEGA_XSPRITE_NONE before. A pixel: bit 14 shadow, bits 13-12 priority, bits 11-4 palette, bits 3-0 the pen. */
void sega_xsprite_draw(sega_xsprite *sprites, int first, int last, uint16_t *out);
#endif
