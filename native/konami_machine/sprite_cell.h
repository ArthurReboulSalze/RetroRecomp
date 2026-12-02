/* One 16x16 cell of a Konami sprite chip, drawn into the board's picture, with its priority against the tilemaps and its shadows.
 *
 * Adapted from MAME's src/emu/drawgfxt.ipp (the steps of a reduced cell) and src/emu/drawgfx.cpp, drawgfx's « transtable » operation with a priority bitmap (both
 * BSD-3-Clause, copyright-holders: Nicola Salmoria, Aaron Giles) at the revision of the Konami catalogue; see licenses/konami-machine.md. */
#ifndef RR_KONAMI_SPRITE_CELL_H
#define RR_KONAMI_SPRITE_CELL_H
#include <stddef.h>
#include <stdint.h>

enum { SHADOW_NONE, SHADOW_PLAIN, SHADOW_PRIORITY };            /* what pen 15 does; SHADOW_PRIORITY also colours what is drawn over it later */

/* The picture the sprites are drawn into: palette entries, `palette_size` entries further for a shadowed pixel and twice as far for a highlighted one.
 * `priority` NULL: the boards without a priority bitmap, where the last sprite drawn wins. Otherwise one byte a pixel, the layers drawn there (bits 0 to 2); a sprite
 * pixel leaves 31, a shadow 0x80 and up. */
typedef struct {
    uint16_t *pixels;
    uint8_t *priority;
    int pitch, left, right, top, bottom, palette_size;
    int shadow_group;                                           /* 1: shadows, 2: highlights */
    int origin;                                                 /* the line of the first row of `pixels` and `priority` */
} sprite_target;

typedef struct { const uint8_t *cell; unsigned color; uint32_t priority; int shadow; int left, right, top, bottom; } sprite_pen;

/* The cell's own limits are the target's unless the caller narrows them (the 053245 cuts a large sprite). */
static inline sprite_pen sprite_pen_make(const sprite_target *t, const uint8_t *cell, unsigned color, uint32_t priority, int shadow)
{
    return (sprite_pen){cell, color, priority, shadow, t->left, t->right, t->top, t->bottom};
}

static inline void sprite_put(const sprite_target *t, const sprite_pen *pen, uint16_t *destination, uint8_t *priority, unsigned source)
{
    if (!source) return;
    const int shadow = source == 15 ? pen->shadow : SHADOW_NONE;
    const uint16_t group = (uint16_t)(t->palette_size * t->shadow_group);
    if (!priority) {
        if (shadow) { if (*destination < t->palette_size) *destination = (uint16_t)(*destination + group); }
        else *destination = (uint16_t)(pen->color * 16 + source);
        return;
    }
    const uint8_t now = *priority;
    const int hidden = (1u << (now & 31) & (pen->priority | 0x80000000u)) != 0;
    if (!shadow) {
        if (!hidden) *destination = (uint16_t)(pen->color * 16 + source + ((now & 0xc0) == 0xc0 ? group : 0));
        *priority = 31;
    } else if (!(now & 0x80) && !hidden) {
        if (*destination < t->palette_size) *destination = (uint16_t)(*destination + group);
        *priority = (uint8_t)(now | (shadow == SHADOW_PRIORITY ? 0xc0 : 0x80));
    }
}

/* Drawn `width` by `height` pixels, with the 16.16 steps MAME's drawgfx uses. */
static inline void sprite_cell_draw(const sprite_target *t, const sprite_pen *pen, int sx, int sy, int width, int height, int flip_x, int flip_y)
{
    if (width < 1 || height < 1) return;
    int32_t dx = (16 << 16) / width, dy = (16 << 16) / height, source_x = 0, source_y = 0;
    int end_x = sx + width - 1, end_y = sy + height - 1;
    if (sx > pen->right || end_x < pen->left || sy > pen->bottom || end_y < pen->top) return;
    if (sx < pen->left) { source_x = (pen->left - sx) * dx; sx = pen->left; }
    if (sy < pen->top) { source_y = (pen->top - sy) * dy; sy = pen->top; }
    if (end_x > pen->right) end_x = pen->right;
    if (end_y > pen->bottom) end_y = pen->bottom;
    if (flip_x) { source_x = (width - 1) * dx - source_x; dx = -dx; }
    if (flip_y) { source_y = (height - 1) * dy - source_y; dy = -dy; }
    for (int y = sy; y <= end_y; y++, source_y += dy) {
        const uint8_t *row = pen->cell + (source_y >> 16) * 16;
        const ptrdiff_t at_row = (ptrdiff_t)(y - t->origin) * t->pitch + (sx - t->left);
        uint16_t *out = t->pixels + at_row;
        uint8_t *order = t->priority ? t->priority + at_row : NULL;
        int32_t at = source_x;
        for (int x = sx; x <= end_x; x++, at += dx) { sprite_put(t, pen, out++, order, row[at >> 16]); if (order) order++; }
    }
}

/* Four planes of a byte to one byte a pixel: 256 a cell, from 128 bytes. `reversed`: the byte that holds the highest plane is the last one. */
static inline void sprite_cells_decode(uint8_t *pixels, const uint8_t *rom, size_t rom_size, int reversed)
{
    for (size_t cell = 0; cell < rom_size / 128; cell++)
        for (int y = 0; y < 16; y++)
            for (int x = 0; x < 16; x++) {
                /* four 8x8 quarters of 32 bytes: the right half after the left one, the bottom after the top */
                const uint8_t *b = rom + cell * 128 + (size_t)((y & 7) * 4 + (x >= 8 ? 32 : 0) + (y >= 8 ? 64 : 0));
                const int bit = 7 - (x & 7);
                const unsigned p0 = b[0] >> bit & 1, p1 = b[1] >> bit & 1, p2 = b[2] >> bit & 1, p3 = b[3] >> bit & 1;
                pixels[cell * 256 + (size_t)(y * 16 + x)] = (uint8_t)(reversed ? p3 << 3 | p2 << 2 | p1 << 1 | p0 : p0 << 3 | p1 << 2 | p2 << 1 | p3);
            }
}
#endif
