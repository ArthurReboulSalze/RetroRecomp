/* Konami 053936 (PSAC2): one rotated and zoomed layer, by whole pictures or line by line from its line RAM. MIT, Retro-Recomp, but what follows.
 *
 * After src/devices/video/k053936.cpp (BSD-3-Clause, copyright-holders: David Haywood) with the steps of src/emu/tilemap.cpp's draw_roz (BSD-3-Clause,
 * copyright-holders: Aaron Giles), at the revision of the Konami catalogue; see licenses/konami-machine.md.
 *
 * The board gives what is under a point of the layer (`plot`) and where its screen starts. All of it is in this header, so that a board's plot is drawn without a call. */
#ifndef RR_KONAMI_K053936_H
#define RR_KONAMI_K053936_H
#include "konami_walk.h"
#include <stddef.h>

typedef struct { uint16_t ctrl[16], line_ram[0x400]; } k053936;
/* `out`: the first pixel of the picture; its rows follow each other. `left`, `top`: the place of that pixel, counted from MAME's origin. `dx`, `dy`: the layer's offsets. */
typedef struct { uint16_t *out; int left, top, width, dx, dy; uint32_t span; } k053936_screen;
typedef void (*k053936_plot)(const void *layer, uint16_t *out, uint32_t x, uint32_t y);        /* a pixel of the layer; a clear one leaves `out` as it is */

/* One line of draw_roz without wrapping, in 16.16 steps (unsigned, as MAME's). `straight`: no rotation, MAME's quicker loop, which stops where the layer ends. */
static inline void k053936_row(const k053936_screen *s, k053936_plot plot, const void *layer, int y, uint32_t cx, uint32_t cy, uint32_t dx, uint32_t dy, int straight)
{
    const uint32_t span = s->span << 16;
    uint16_t *out = s->out + (size_t)(y - s->top) * (size_t)s->width;
    int x = s->left;
    const int end = s->left + s->width - 1;
    if (straight) {
        while (cx >= span && x <= end) { cx += dx; x++; }
        if (x > end || cy >= span) return;
        for (; x <= end && cx < span; x++, cx += dx) plot(layer, out + (x - s->left), cx >> 16, cy >> 16);
        return;
    }
    for (; x <= end; x++, cx += dx, cy += dy) if (cx < span && cy < span) plot(layer, out + (x - s->left), cx >> 16, cy >> 16);
}

static inline uint32_t k053936_scaled(uint16_t value) { return (uint32_t)(256 * (int32_t)(int16_t)value); }

/* The rows `top` to `bottom`: a start and two steps for every line from the line RAM, or one start and four steps for the whole picture. The screen's columns and rows
 * are counted from MAME's origin, as its draw_roz does. */
static inline void k053936_draw(const k053936 *chip, const k053936_screen *s, k053936_plot plot, const void *layer, int top, int bottom)
{
    const uint16_t *c = chip->ctrl;
    if (c[7] & 0x0040) {
        for (int y = top; y <= bottom; y++) {
            const uint16_t *l = chip->line_ram + 4 * ((y - s->dy) & 0x1ff);
            uint32_t startx = k053936_scaled((uint16_t)(l[0] + c[0])), starty = k053936_scaled((uint16_t)(l[1] + c[1]));
            int32_t incxx = (int16_t)l[2], incxy = (int16_t)l[3];
            if (c[6] & 0x8000) incxx *= 256;
            if (c[6] & 0x0080) incxy *= 256;
            startx -= (uint32_t)(s->dx * incxx);
            starty -= (uint32_t)(s->dx * incxy);
            const uint32_t dx = (uint32_t)(incxx * 32), dy = (uint32_t)(incxy * 32);
            k053936_row(s, plot, layer, y, (startx << 5) + s->left * dx, (starty << 5) + s->left * dy, dx, dy, incxy == 0);
        }
        return;
    }
    uint32_t startx = k053936_scaled(c[0]), starty = k053936_scaled(c[1]);
    int32_t incyx = (int16_t)c[2], incyy = (int16_t)c[3], incxx = (int16_t)c[4], incxy = (int16_t)c[5];
    if (c[6] & 0x4000) { incyx *= 256; incyy *= 256; }
    if (c[6] & 0x0040) { incxx *= 256; incxy *= 256; }
    startx -= (uint32_t)(s->dy * incyx); starty -= (uint32_t)(s->dy * incyy);
    startx -= (uint32_t)(s->dx * incxx); starty -= (uint32_t)(s->dx * incxy);
    const uint32_t dx = (uint32_t)(incxx * 32), dy = (uint32_t)(incxy * 32), ex = (uint32_t)(incyx * 32), ey = (uint32_t)(incyy * 32);
    for (int y = top; y <= bottom; y++)
        k053936_row(s, plot, layer, y, (startx << 5) + s->left * dx + (uint32_t)y * ex, (starty << 5) + s->left * dy + (uint32_t)y * ey, dx, dy, incxy == 0 && incyx == 0);
}

/* Its registers are a part of a quick state, its line RAM one of the memories. */
enum { K053936_STATE_BYTES = 32, K053936_MEMORY_BYTES = 0x800 };
static inline void k053936_walk(k053936 *chip, walk *w) { for (int n = 0; n < 16; n++) FIELD(chip->ctrl[n], 2); }
static inline void k053936_walk_memories(k053936 *chip, walk *w) { for (int n = 0; n < 0x400; n++) FIELD(chip->line_ram[n], 2); }
#endif
