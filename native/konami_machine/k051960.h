/* Konami 051960 and 051937: up to 128 sprites of 1x1 to 8x8 cells of 16x16, with zoom and shadows, from 1 KiB of RAM copied at VBLANK.
 *
 * Adapted from MAME's src/mame/konami/k051960.cpp (BSD-3-Clause, copyright-holders: Fabio Priuli, Acho A. Tang, R. Belmont) and, for the
 * drawing of a cell, from src/emu/drawgfxt.ipp (BSD-3-Clause, copyright-holders: Nicola Salmoria, Aaron Giles), at the revision of the
 * Konami catalogue; see licenses/konami-machine.md. */
#ifndef RR_KONAMI_K051960_H
#define RR_KONAMI_K051960_H
#include <stddef.h>
#include <stdint.h>

/* What the board's wiring makes of a sprite: its ROM code, its colour and its place against the tilemaps (a mask for the boards that use
 * the priority bitmap, 0 for the others). `shadow` comes preloaded by the chip. */
typedef struct { uint32_t code; unsigned color; uint32_t priority; int shadow; } k051960_sprite;
typedef void (*k051960_wiring)(void *board, k051960_sprite *sprite);

typedef struct {
    /* state */
    uint8_t ram[0x400], buffer[0x400];
    uint8_t rom_select[3], control, shadow_config;
    uint32_t rom_offset;
    uint64_t busy_until;               /* on the clock the board gives, 24 MHz ticks */
    uint8_t irq;                       /* the interrupt line, for the boards that wire it */
    /* board */
    const uint8_t *rom; size_t rom_size;
    uint8_t *pixels;                   /* one byte a pixel, 256 a cell */
    uint32_t cell_mask;
    k051960_wiring wiring; void *board;
} k051960;

/* `reversed`: the boards that take the four plane lines in the other order (M.I.A., Teenage Mutant Ninja Turtles). */
int k051960_init(k051960 *chip, const uint8_t *rom, size_t rom_size, int reversed, k051960_wiring wiring, void *board);
void k051960_free(k051960 *chip);
void k051960_reset(k051960 *chip);
uint8_t k051960_ram_read(k051960 *chip, unsigned offset);
void k051960_ram_write(k051960 *chip, unsigned offset, uint8_t value);
uint8_t k051937_read(k051960 *chip, unsigned offset, uint64_t ticks);
void k051937_write(k051960 *chip, unsigned offset, uint8_t value);
void k051960_vblank(k051960 *chip, uint64_t ticks);       /* the start of VBLANK: interrupt, and the copy of the sprite RAM */

/* The picture the sprites are drawn into: palette entries, with `palette_size` added once for a shadowed pixel. */
typedef struct { uint16_t *pixels; int pitch, left, right, top, bottom, palette_size; } k051960_target;
/* Every sprite, the highest priority code last (the boards without a priority bitmap). */
void k051960_draw(k051960 *chip, const k051960_target *target);
#endif
