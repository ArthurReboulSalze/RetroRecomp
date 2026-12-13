/* Konami 053246 and 053247: up to 256 sprites of 1x1 to 8x8 cells of 16x16, with zoom on both axes, mirrors, shadows and a depth of their own, read from 4 KiB of RAM.
 * The 055673 of Run and Gun draws them the same way from cells laid out another way, and may sort them the other way round.
 *
 * Adapted from MAME's src/mame/konami/k053246_k053247_k055673.cpp and .h (BSD-3-Clause, copyright-holders: David Haywood) at the revision of the Konami catalogue; see
 * licenses/konami-machine.md. Without the parts of the System GX. */
#ifndef RR_KONAMI_K053247_H
#define RR_KONAMI_K053247_H
#include <stddef.h>
#include <stdint.h>
#include "sprite_cell.h"
#include "konami_walk.h"

typedef struct { unsigned color; uint32_t priority; } k053247_sprite;                   /* as k053245_sprite */
typedef void (*k053247_wiring)(void *board, k053247_sprite *sprite);

typedef struct {
    /* state */
    uint16_t ram[0x800];
    uint8_t regs[8], rom_reading;
    uint8_t ascending;                                          /* the 055673's OPSET PRI: the larger depth is the closer (the board sets it before drawing) */
    /* board */
    int dx, dy;
    const uint8_t *rom; size_t rom_size;
    uint8_t *pixels;                                            /* one byte a pixel, 256 a cell */
    uint32_t cell_mask;
    k053247_wiring wiring; void *board;
} k053247;

int k053247_init(k053247 *chip, const uint8_t *rom, size_t rom_size, int dx, int dy, k053247_wiring wiring, void *board);      /* 0: refused */
int k055673_init(k053247 *chip, const uint8_t *rom, size_t rom_size, int dx, int dy, k053247_wiring wiring, void *board);      /* Run and Gun's cells */
uint16_t k055673_rom_word(const k053247 *chip, unsigned offset);    /* the 055673's own window on its ROM, a word of eight */
void k053247_free(k053247 *chip);
void k053247_reset(k053247 *chip);
uint8_t k053246_read(const k053247 *chip, unsigned offset);     /* the sprite ROM, when the board asks for it */
void k053247_draw(const k053247 *chip, const sprite_target *target);

/* Its part of a quick state, and its RAM with the memories. */
enum { K053247_STATE_BYTES = 9, K053247_MEMORY_BYTES = 0x1000 };
void k053247_walk(k053247 *chip, walk *w);
void k053247_walk_memories(k053247 *chip, walk *w);
#endif
