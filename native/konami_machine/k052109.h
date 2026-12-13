/* Konami 052109 and 051962: three 64x32 tilemaps of 8x8 tiles (a fixed one, A and B), their scroll and the tile ROM.
 *
 * Adapted from MAME's src/mame/konami/k052109.cpp (BSD-3-Clause, copyright-holders: Fabio Priuli, Acho A. Tang, R. Belmont) at the
 * revision of the Konami catalogue; see licenses/konami-machine.md. The chip does not mix its layers: a board asks for one line of one
 * layer at a time and orders them itself. */
#ifndef RR_KONAMI_K052109_H
#define RR_KONAMI_K052109_H
#include <stddef.h>
#include <stdint.h>
#include "konami_walk.h"

/* What the board's wiring makes of a tile: the ROM code, the colour (palette bank of 16) and the horizontal flip it asks for. */
typedef struct { uint32_t code; unsigned color; int flip_x; } k052109_tile;
typedef void (*k052109_wiring)(void *board, int layer, unsigned bank, k052109_tile *tile);

typedef struct {
    /* state */
    uint8_t ram[0x6000];
    uint8_t rom_bank[4], rom_bank_test[4];
    uint8_t tile_flip, rmrd, irq_control, rom_sub_bank, scroll_control, address_map, extra_ram;
    uint8_t latched_control, latched_x[2][0x200], latched_y[2][0x40];     /* the scroll the picture uses, taken at the end of VBLANK */
    uint8_t irq;                                                          /* the interrupt line, for the boards that wire it */
    /* board */
    const uint8_t *rom; size_t rom_size;       /* a power of two */
    uint8_t *pixels;                           /* one byte a pixel, 64 a tile */
    uint32_t tile_mask;
    k052109_wiring wiring; void *board;
} k052109;

int k052109_init(k052109 *chip, const uint8_t *rom, size_t rom_size, k052109_wiring wiring, void *board);    /* 0: refused */
void k052109_free(k052109 *chip);
void k052109_reset(k052109 *chip);
uint8_t k052109_read(k052109 *chip, unsigned offset);
void k052109_write(k052109 *chip, unsigned offset, uint8_t value);
void k052109_set_rmrd(k052109 *chip, int asserted);       /* the CPU reads the tile ROM instead of the RAM */
void k052109_vblank(k052109 *chip, int started);
/* One line of one layer (0 fixed, 1 A, 2 B): for `count` pixels from screen column `x`, the palette entry, or with bit 15 set
 * (K052109_CLEAR) for a pixel of pen 0. `x_extent` is the sum of the first and last visible columns plus one: the centre of the flip. */
#define K052109_CLEAR 0x8000u
void k052109_line(const k052109 *chip, int layer, int y, int x, int count, int x_extent, uint16_t *out);

/* Its part of a quick state, and its RAM with the memories. */
enum { K052109_STATE_BYTES = 8 + 9 + 2 * 0x200 + 2 * 0x40, K052109_MEMORY_BYTES = 0x6000 };
void k052109_walk(k052109 *chip, walk *w);

/* A12 of the 68000 is not connected on the boards that give it an address space of 32 KiB: the chip spans twice its range. */
static inline uint32_t k052109_offset(uint32_t address)
{
    const uint32_t offset = (address & 0x7fff) >> 1;
    return (offset & 0x3000) >> 1 | (offset & 0x07ff);
}
#endif
