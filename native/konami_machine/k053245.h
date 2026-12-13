/* Konami 053245 and 053244: up to 128 sprites of 1x1 to 8x8 cells of 16x16, with zoom on both axes, mirrors and shadows, from 2 KiB of RAM copied when the game asks.
 *
 * Adapted from MAME's src/mame/konami/k053244_k053245.cpp (BSD-3-Clause, copyright-holders: David Haywood) at the revision of the Konami catalogue; see
 * licenses/konami-machine.md. */
#ifndef RR_KONAMI_K053245_H
#define RR_KONAMI_K053245_H
#include <stddef.h>
#include <stdint.h>
#include "sprite_cell.h"
#include "konami_walk.h"

/* What the board's wiring makes of the « color » byte of a sprite: its palette bank of 16 and its priority mask. */
typedef struct { unsigned color; uint32_t priority; } k053245_sprite;
typedef void (*k053245_wiring)(void *board, k053245_sprite *sprite);

typedef struct {
    /* state */
    uint16_t ram[0x400], buffer[0x400];
    uint8_t regs[16], rom_bank;
    /* board */
    int z_rejection;                                            /* a priority code that only the first sprite may have; -1: none */
    const uint8_t *rom; size_t rom_size;
    uint8_t *pixels;                                            /* one byte a pixel, 256 a cell */
    uint32_t cell_mask;
    k053245_wiring wiring; void *board;
} k053245;

int k053245_init(k053245 *chip, const uint8_t *rom, size_t rom_size, k053245_wiring wiring, void *board);      /* 0: refused */
void k053245_free(k053245 *chip);
void k053245_reset(k053245 *chip);
uint8_t k053244_read(k053245 *chip, unsigned offset);           /* the registers: some reads copy or empty the buffer */
void k053244_write(k053245 *chip, unsigned offset, uint8_t value);
/* `priority_shadows`: the board's palette is in its highlight mode. The target's lines only. */
void k053245_draw(const k053245 *chip, const sprite_target *target, int priority_shadows);

/* Its part of a quick state, and its two RAMs with the memories. */
enum { K053245_STATE_BYTES = 17, K053245_MEMORY_BYTES = 2 * 0x800 };
void k053245_walk(k053245 *chip, walk *w);
void k053245_walk_memories(k053245 *chip, walk *w);
#endif
