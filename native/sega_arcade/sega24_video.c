/* license:BSD-3-Clause
 * copyright-holders:Olivier Galibert
 * Adapted to C from MAME's src/mame/sega/segaic24.cpp and segas24.cpp at 61a222977fd29f22ce11fbea3f7c290fd7ced091; see sega24_video.h. */
#include "sega24_video.h"
#include <string.h>

void sega24_video_init(sega24_video *video) { memset(video, 0, sizeof *video); }

/* --- the tilemaps ------------------------------------------------------------------------------------------------------------------- */
typedef struct { unsigned number, color, category; } tile_pixel;
static tile_pixel pixel_at(const sega24_video *video, unsigned map, unsigned x, unsigned y)
{
    const unsigned word = video->tiles[map << 12 | (y >> 3) << 6 | x >> 3], row = video->chars[(word & 0xfff) << 4 | (y & 7) << 1 | (x >> 2 & 1)];
    return (tile_pixel){row >> (12 - 4 * (x & 3)) & 15, word >> 7 & 0xff, word >> 15};
}
/* Pixels from `from` to `to` (excluded) of a line. `every`: pixels of both categories, as MAME's rectangles draw an opaque layer. */
static void span(const sega24_video *video, unsigned map, unsigned category, uint8_t level, int opaque, int every, const uint16_t *mask, int windowed,
                 int y, int from, int to, unsigned shift_x, unsigned shift_y, uint16_t *out, uint8_t *levels)
{
    for (int x = from; x < to; ++x) {
        if (mask) {                                           /* 128 pixels a word, 8 a bit, the first in the highest one */
            const unsigned bit = mask[x >> 7] >> (15 - (x >> 3 & 15)) & 1;
            if (bit != (windowed ? 1u : 0u)) continue;
        }
        const tile_pixel pixel = pixel_at(video, map, (unsigned)(x + (int)shift_x) & 0x1ff, ((unsigned)y + shift_y) & 0x1ff);
        if (!(opaque && every) && pixel.category != category) continue;
        if (!opaque && !pixel.number) continue;
        out[x] = (uint16_t)(pixel.color << 4 | pixel.number);
        levels[x] |= level;
    }
}
/* One line of one of the eight layers: two categories of four maps. */
static void layer_line(const sega24_video *video, unsigned layer, int y, unsigned level, int opaque, uint16_t *out, uint8_t *levels)
{
    const unsigned category = layer & 1, map = layer >> 1;
    unsigned across = video->tiles[0x5000 + map];
    const unsigned down = video->tiles[0x5004 + map], mode = video->tiles[0x5004 + (map & 2)] >> 13 & 3;
    const uint8_t mark = (uint8_t)(1u << level);
    const int by_line = across >> 15;
    if (down & 0x8000) return;
    if (by_line) across = video->tiles[0x4000 + 0x200 * map + (unsigned)y];
    const unsigned shift = (0u - across) & 0x1ff;
    if (!mode) {
        const uint16_t *mask = video->tiles + (layer & 4 ? 0x6800 : 0x6000) + 4 * y;
        span(video, map, category, mark, opaque, 1, mask, map & 1, y, 0, SEGA24_WIDTH, shift, down & 0x1ff, out, levels);
        return;
    }
    if (map & 1) return;                                      /* the two maps of a pair are one picture, cut across or down */
    if (mode == 1) {
        const unsigned cut = (0u - down) & 0x1ff;
        unsigned one = (0u - down) & 0x200 ? map : map ^ 1;
        if ((unsigned)y >= cut) one ^= 1;
        span(video, one, category, mark, opaque, 0, NULL, 0, y, 0, SEGA24_WIDTH, shift, down & 0x1ff, out, levels);
    } else {
        const int cut = (int)(across & 0x1ff), left = cut < SEGA24_WIDTH ? cut : SEGA24_WIDTH;
        const unsigned one = across & 0x200 ? map : map ^ 1;
        span(video, one, category, mark, opaque, 0, NULL, 0, y, 0, left, shift, down & 0x1ff, out, levels);
        span(video, one ^ 1, category, mark, opaque, 0, NULL, 0, y, left, SEGA24_WIDTH, shift, down & 0x1ff, out, levels);
    }
}

/* --- the sprites ---------------------------------------------------------------------------------------------------------------------- */
static int most(int a, int b) { return a > b ? a : b; }
static int least(int a, int b) { return a < b ? a : b; }
static int signed12(unsigned value) { return (int)(value & 0x7ff) - (int)(value & 0x800); }

/* A list of links. The last sprite is drawn first, and a pixel drawn keeps the later ones out: the last of the list is in front. */
static void draw_sprites(sega24_video *video, int first, int last, uint8_t levels[][SEGA24_WIDTH], const int *order)
{
    static uint16_t list[0x2000], clips[0x2000];             /* sprite numbers; the clipping entry before each, 2000h for none */
    uint8_t masks[4];
    unsigned current = 0, clip = 0x2000;
    int count = 0;
    for (int n = 0; n < 4; ++n) masks[n] = (uint8_t)(0xff << (1 + order[3 - n]));
    for (unsigned seen = 0; seen < 0x2000; ++seen) {
        const unsigned here = current, word = video->sprites[8 * here];
        if (!here && !word) break;
        current = word & 0x1fff;
        if (word >> 14 == 3) break;
        if (word >> 14 == 2) continue;
        if (word >> 14 == 1) { clip = here; continue; }
        list[count] = (uint16_t)here; clips[count++] = (uint16_t)clip;
        if (!current) break;
    }
    while (--count >= 0) {
        const uint16_t *source = video->sprites + 8 * list[count];
        int min_x = 0, max_x = SEGA24_WIDTH - 1, min_y = first, max_y = last, until = last, again = first;
        if (clips[count] < 0x2000) {
            const uint16_t *box = video->sprites + 8 * clips[count];
            min_x = most(min_x, (box[3] & 511) - 8); max_x = least(max_x, (box[5] & 511) - 8);
            if (box[1] & 0x2000) { until = (box[2] & 511) - 1; again = (box[4] & 511) + 1; }                 /* inside out, up and down */
            else { min_y = most(min_y, box[2] & 511); max_y = least(max_y, box[4] & 511); until = max_y; again = min_y; }
        }
        int zoom_x = source[0] & 0x2000 ? source[1] >> 8 : source[1] & 0xff, zoom_y = source[1] & 0xff;
        zoom_x = (zoom_x ? zoom_x : 0x3f) + 1; zoom_y = (zoom_y ? zoom_y : 0x3f) + 1;
        const int flip_x = source[5] >> 15, flip_y = source[4] >> 15, columns = 1 << (source[5] >> 12 & 7), rows = 1 << (source[4] >> 12 & 7);
        const int left = signed12(source[5]) - 8;
        int top = signed12(source[4]), rest_y = 0x20;
        uint16_t colors[16]; uint8_t blocked[16];
        for (unsigned n = 0; n < 16; ++n) {
            const unsigned word = video->sprites[((source[3] & 0x3fffu) * 8 + n / 2) & 0x1ffff], color = n & 1 ? word & 0xff : word >> 8;
            blocked[n] = masks[color >> 6];
            colors[n] = (uint16_t)(color > 1 ? color | 0x1000 : color);
        }
        for (int row = 0; row < rows; ++row) {
            int column_x = left, column_rest = 0x20, y = top, rest = rest_y;
            for (int column = 0; column < columns; ++column) {
                uint32_t pixels = (source[2] & 0x7fffu) * 0x10u + 0x10u * (uint32_t)(flip_x ? columns - column - 1 : column) +
                                  0x10u * (uint32_t)columns * (uint32_t)(flip_y ? rows - row - 1 : row) + (flip_y ? 14u : 0u);
                int end_x = column_x, end_rest = column_rest;
                y = top; rest = rest_y;
                for (int line = 0; line < 8; ++line) {
                    for (rest += zoom_y; rest >= 0x40; rest -= 0x40, ++y) {
                        if (y < min_y || y > max_y || (y > until && y < again)) continue;
                        end_x = column_x; end_rest = column_rest;
                        for (int n = 0; n < 8; ++n)
                            for (end_rest += zoom_x; end_rest >= 0x40; end_rest -= 0x40, ++end_x) {
                                if (end_x < min_x || end_x > max_x) continue;
                                const int place = flip_x ? 7 - n : n;
                                const unsigned pen = video->sprites[(pixels + (unsigned)(place >> 2)) & 0x1ffff] >> (4 * (3 - (place & 3))) & 15;
                                uint8_t *seen = &levels[y][end_x];
                                if (*seen & blocked[pen] || !colors[pen]) continue;
                                video->pixels[y][end_x] = colors[pen] == 1 ? video->pixels[y][end_x] | 0x2000 : colors[pen];
                                *seen = 0xff;
                            }
                    }
                    pixels = flip_y ? pixels - 2 : pixels + 2;
                }
                column_x = end_x; column_rest = end_rest;
            }
            top = y; rest_y = rest;
        }
    }
}

/* --- the mixer --------------------------------------------------------------------------------------------------------------------------- */
void sega24_draw(sega24_video *video, int first, int last)
{
    static uint8_t levels[SEGA24_HEIGHT][SEGA24_WIDTH];
    static const int ties[12] = {0, 1, 2, 3, 4, 5, 6, 7, -4, -3, -2, -1};
    int order[12], sprite_levels[4] = {0}, level = 0;
    if (first < 0) first = 0;
    if (last >= SEGA24_HEIGHT) last = SEGA24_HEIGHT - 1;
    if (first > last) return;
    if (video->mixer[13] & 1) { memset(video->pixels[first], 0xff, (size_t)(last - first + 1) * sizeof video->pixels[0]); return; }
    memset(video->pixels[first], 0, (size_t)(last - first + 1) * sizeof video->pixels[0]);
    memset(levels[first], 0, (size_t)(last - first + 1) * sizeof levels[0]);
    for (int n = 0; n < 12; ++n) {                            /* from the back: the level of each, and between equals the one with the highest place */
        int at = n;
        for (; at > 0; --at) {
            const int a = video->mixer[n] & 7, b = video->mixer[order[at - 1]] & 7;
            if (a > b || (a == b && ties[n] < ties[order[at - 1]])) break;
            order[at] = order[at - 1];
        }
        order[at] = n;
    }
    for (int y = first; y <= last; ++y) {
        uint16_t *out = video->pixels[y];
        int above = 0;
        for (int n = 11; n >= 0; --n) if (order[n] < 8 && !(order[n] & 1)) layer_line(video, (unsigned)order[n], y, 0, 1, out, levels[y]);      /* the rearmost shows its pixels 0 too */
        for (int n = 0; n < 12; ++n) { if (order[n] < 8) layer_line(video, (unsigned)order[n], y, (unsigned)above, 0, out, levels[y]); else ++above; }
    }
    for (int n = 0; n < 12; ++n) if (order[n] >= 8) sprite_levels[order[n] - 8] = level++;
    draw_sprites(video, first, last, levels, sprite_levels);
}

void sega24_palette(const uint16_t *palette_ram, uint32_t *colors)
{
    for (unsigned n = 0; n < SEGA24_COLORS; ++n) {
        const unsigned word = palette_ram[n];
        int part[3] = {(int)(word & 15) << 4 | (word >> 12 & 1) << 3, (int)(word & 0xf0) | (word >> 13 & 1) << 3, (int)(word >> 4 & 0xf0) | (word >> 14 & 1) << 3};
        uint32_t plain = 0, changed = 0;
        for (int c = 0; c < 3; ++c) {
            part[c] |= part[c] >> 5;
            plain = plain << 8 | (uint32_t)part[c];
            changed = changed << 8 | (uint32_t)(int)(word & 0x8000 ? 255 - 0.6 * (255 - part[c]) : 0.6 * part[c]);
        }
        colors[n] = plain; colors[SEGA24_COLORS + n] = changed;
    }
}
