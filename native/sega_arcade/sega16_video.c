/* license:BSD-3-Clause
 * copyright-holders:Aaron Giles
 * Adapted to C from MAME's src/mame/sega/segaic16.cpp, sega16sp.cpp and segas16b_v.cpp at 61a222977fd29f22ce11fbea3f7c290fd7ced091; see sega16_video.h. */
#include "sega16_video.h"
#include <string.h>

void sega16_video_init(sega16_video *video)
{
    for (unsigned n = 0; n < 8; ++n) video->bank[n] = (uint16_t)n;
    memset(video->page, 0, sizeof video->page); memset(video->yscroll, 0, sizeof video->yscroll); memset(video->xscroll, 0, sizeof video->xscroll);
    for (unsigned n = 0; n < 16; ++n) video->sprite_bank[n] = (uint8_t)n;
    video->flip = video->enable = video->row_scroll = video->column_scroll = 0;
    memset(video->pixels, 0, sizeof video->pixels);
}

void sega16_latch(sega16_video *video)
{
    for (unsigned n = 0; n < 4; ++n) {
        video->page[n] = video->text_ram[0xe80 / 2 + n];
        video->yscroll[n] = video->text_ram[0xe90 / 2 + n];
        video->xscroll[n] = video->text_ram[0xe98 / 2 + n];
    }
}

/* --- tiles ------------------------------------------------------------------------------------------------------------------- */
/* The three planes of one line of a tile. The numbers of a ROM set smaller than the bank registers can name repeat. */
typedef struct { uint8_t plane[3]; } tile_line;
static tile_line tile_fetch(const sega16_video *video, uint32_t code, unsigned line)
{
    const size_t third = video->tile_bytes / 3;
    tile_line result = {{0, 0, 0}};
    if (third < 8) return result;
    const size_t at = (size_t)(code % (third / 8)) * 8 + line;
    for (unsigned n = 0; n < 3; ++n) result.plane[n] = video->tiles[third * n + at];
    return result;
}
static unsigned tile_pixel(tile_line line, unsigned x)
{
    const unsigned shift = 7 - x;
    return (line.plane[0] >> shift & 1u) | (line.plane[1] >> shift & 1u) << 1 | (line.plane[2] >> shift & 1u) << 2;
}

/* The same for the System 16A: eight pages, the scrolls of the moment, a flipped screen with page numbers of its own. */
static void layer_line_a(const sega16_video *video, int layer, int y, uint16_t *pixels, uint8_t *marks, uint8_t mark0, uint8_t mark1, int opaque)
{
    const uint16_t *text = video->text_ram, select = text[(video->flip ? 0xe8e : 0xe9e) / 2 - layer];
    const unsigned pages = (select >> 4 & 0x0707u) | ((unsigned)select << 4 & 0x7070u);
    const int row = video->flip ? 27 - (y >> 3) : y >> 3, sy = video->flip ? SEGA16_HEIGHT - 1 - y : y;
    const unsigned across = (text[(video->row_scroll ? 0xf80 / 2 + 2 * row : 0xff8 / 2) + layer] & 0x1ffu) + (video->flip ? 17 : 0), xscroll = (0xc8u - across) & 0x3ff;
    for (int x = 0; x < SEGA16_WIDTH; ++x) {
        const unsigned vx = ((unsigned)(video->flip ? SEGA16_WIDTH - 1 - x : x) + xscroll) & 0x3ff;
        const unsigned vy = (unsigned)sy + (text[(video->column_scroll ? 0xf30 / 2 + (x >> 4) * 2 : 0xf24 / 2) + layer] & 0xffu);
        unsigned quarter = vx >> 9 | (vy >> 8 & 1) << 1;
        if (video->flip) quarter = 3 - quarter;
        const uint16_t data = video->tile_ram[(pages >> (4 * quarter) & 7) << 11 | (vy & 0xff) >> 3 << 6 | (vx & 0x1ff) >> 3];
        const unsigned pixel = tile_pixel(tile_fetch(video, (data >> 1 & 0x1000u) | (data & 0xfffu), vy & 7), vx & 7);
        if (pixel || opaque) pixels[x] = (uint16_t)((data >> 5 & 0x7f) << 3 | pixel);
        if (pixel) marks[x] |= data & 0x1000 ? mark1 : mark0;
    }
}

/* One scrolling layer (0 foreground, 1 background) on one line. `opaque`: the background also shows its pixels 0. The marks are the bits the sprites are compared with.
 * A layer is four pages of 64 x 32 tiles. A flipped screen reads everything from the opposite corner, and the four page numbers in the opposite order. */
void sega16_layer_line(const sega16_video *video, int layer, int y, uint16_t *pixels, uint8_t *marks, uint8_t mark0, uint8_t mark1, int opaque)
{
    if (video->system_a) { layer_line_a(video, layer, y, pixels, marks, mark0, mark1, opaque); return; }
    const int row = video->flip ? 27 - (y >> 3) : y >> 3, by_column = video->yscroll[layer] >> 15;
    const uint16_t rowscroll = video->text_ram[0xf80 / 2 + 0x20 * layer + row];
    const unsigned source = layer + (rowscroll & 0x8000 ? 2 : 0);
    const uint16_t pages = video->page[source], yplain = video->yscroll[source];
    const uint16_t xplain = rowscroll & 0x8000 ? video->xscroll[source] : video->xscroll[layer] & 0x8000 ? rowscroll : video->xscroll[layer];
    const unsigned xscroll = (0xc0u - xplain) & 0x3ff, bank_tiles = 0x2000 / video->banks;
    const int sy = video->flip ? SEGA16_HEIGHT - 1 - y : y;
    uint32_t held = UINT32_MAX;                         /* the tile line in hand */
    tile_line line = {{0, 0, 0}};
    unsigned color = 0;
    uint8_t mark = 0;
    for (int x = 0; x < SEGA16_WIDTH; ++x) {
        const int sx = video->flip ? SEGA16_WIDTH - 1 - x : x;
        const unsigned yscroll = by_column && !(rowscroll & 0x8000) ? video->text_ram[0xf16 / 2 + 0x20 * layer + ((x + 8) >> 4)] : yplain;
        const unsigned vx = ((unsigned)sx + xscroll) & 0x3ff, vy = ((unsigned)sy + (yscroll & 0x1ff)) & 0x1ff;
        unsigned quarter = vx >> 9 | vy >> 8 << 1;
        if (video->flip) quarter = 3 - quarter;
        const unsigned page = pages >> (4 * quarter) & 15;
        const uint32_t at = page << 11 | (vy & 0xff) >> 3 << 6 | (vx & 0x1ff) >> 3;
        if ((at << 3 | (vy & 7)) != held) {
            const uint16_t data = video->tile_ram[at];
            const unsigned code = data & 0x1fff;
            held = at << 3 | (vy & 7);
            line = tile_fetch(video, video->bank[code / bank_tiles] * bank_tiles + code % bank_tiles, vy & 7);
            color = (video->alternate ? data >> 5 & 0x7f : data >> 6 & 0x7f) << 3;
            mark = data & 0x8000 ? mark1 : mark0;
        }
        const unsigned pixel = tile_pixel(line, vx & 7);
        if (pixel || opaque) pixels[x] = (uint16_t)(color | pixel);
        if (pixel) marks[x] |= mark;
    }
}

void sega16_text_line(const sega16_video *video, int y, uint16_t *pixels, uint8_t *marks)
{
    const int sy = video->flip ? SEGA16_HEIGHT - 1 - y : y;
    const int older = video->alternate || video->system_a;
    const uint16_t front = video->system_a ? 0x0800 : 0x8000;
    const uint32_t first = video->system_a ? 0 : video->bank[0] * (0x2000 / video->banks);
    for (int x = 0; x < SEGA16_WIDTH;) {
        const int sx = video->flip ? SEGA16_WIDTH - 1 - x : x;
        const uint16_t data = video->text_ram[(unsigned)(sy >> 3) << 6 | (unsigned)(sx + 192) >> 3];
        const tile_line line = tile_fetch(video, first + (older ? data & 0xff : data & 0x1ff), (unsigned)sy & 7);
        const unsigned color = (older ? data >> 8 & 7 : data >> 9 & 7) << 3;
        for (unsigned n = 0; n < 8 && x < SEGA16_WIDTH; ++n, ++x) {      /* 192 and the width are multiples of 8: a tile is never cut */
            const unsigned pixel = tile_pixel(line, video->flip ? 7 - n : n);
            if (pixel) { pixels[x] = (uint16_t)(color | pixel); marks[x] |= data & front ? 8 : 4; }
        }
    }
}

/* --- sprites ----------------------------------------------------------------------------------------------------------------- */
/* ROMs smaller than a bank are bank 0's beginning (tetris1 has half a bank). What is read past the ROMs ends the line. */
#define ORIGIN 184                                      /* the horizontal position of the picture's left edge */
void sega16_sprites(sega16_video *video, int first, int last)
{
    for (int y = first; y <= last; ++y) memset(video->sprite_pixels[y], 0xff, sizeof video->sprite_pixels[y]);
    const unsigned rom_banks = (unsigned)(video->sprite_bytes / 0x20000);
    const int origin = video->flip ? -ORIGIN : ORIGIN, step = video->flip ? -1 : 1;
    for (uint16_t *data = video->sprite_ram; data < video->sprite_ram + video->sprite_words; data += 8) {
        if (data[2] & 0x8000) break;
        int bottom = data[0] >> 8, top = data[0] & 0xff, position = data[1] & 0x1ff;
        const int flipped = data[2] & 0x100, pitch = (int8_t)(data[2] & 0xff);
        uint16_t address = data[3];
        unsigned bank = video->sprite_bank[data[4] >> 8 & 15];
        const uint16_t attributes = (uint16_t)((data[4] & 0xff) << 4 | (data[1] >> 9 & 15) << 12);
        const unsigned vzoom = data[5] >> 5 & 0x1f, hzoom = data[5] & 0x1f;
        data[7] = address;
        if (data[2] & 0x4000 || top >= bottom || bank == 255) continue;
        if (rom_banks) bank %= rom_banks;
        const size_t rom = (size_t)bank * 0x20000;
        data[5] &= 0x03ff;
        if (video->flip) {
            const int other = top;
            top = SEGA16_HEIGHT - bottom; bottom = SEGA16_HEIGHT - other; position = 320 - position;
        }
        for (int y = top; y < bottom; ++y) {
            address = (uint16_t)(address + pitch);
            data[5] = (uint16_t)(data[5] + (vzoom << 10));
            if (data[5] & 0x8000) { address = (uint16_t)(address + pitch); data[5] &= 0x7fff; }
            if (y < first || y > last) continue;
            uint16_t *line = video->sprite_pixels[y];
            unsigned zoom = 4 * hzoom;
            data[7] = (uint16_t)(flipped ? address + 1 : address - 1);
            for (int x = position; ((position - x) & 0x1ff) != 1;) {
                data[7] = (uint16_t)(flipped ? data[7] - 1 : data[7] + 1);
                const size_t at = rom + (size_t)data[7] * 2;
                const unsigned word = at + 1 < video->sprite_bytes ? (unsigned)video->sprites[at] << 8 | video->sprites[at + 1] : 0xffff;
                unsigned pixel = 0;
                for (unsigned n = 0; n < 4; ++n) {
                    pixel = word >> (flipped ? 4 * n : 12 - 4 * n) & 15;
                    zoom = (zoom & 0x3f) + hzoom;
                    if (zoom >= 0x40) continue;
                    const int sx = x - origin;
                    if (sx >= 0 && sx < SEGA16_WIDTH && pixel && pixel != 15) line[sx] = (uint16_t)(attributes | pixel);
                    x += step;
                }
                if (pixel == 15) break;                  /* the last pixel of a group ends the line */
            }
        }
    }
}

/* The System 16A's: the address carries into the bit that reads backwards, and the games count on it. The picture's first line is the sprites' line -1. */
static void sprites_a(sega16_video *video, int first, int last)
{
    for (int y = first; y <= last; ++y) memset(video->sprite_pixels[y], 0xff, sizeof video->sprite_pixels[y]);
    const unsigned rom_banks = (unsigned)(video->sprite_bytes / 0x10000);
    const int origin = video->flip ? -189 : 189, step = video->flip ? -1 : 1;
    for (uint16_t *data = video->sprite_ram; data < video->sprite_ram + video->sprite_words; data += 8) {
        int bottom = data[0] >> 8, top = data[0] & 0xff, position = data[1] & 0x1ff;
        if (bottom > 0xf0) break;
        const uint16_t attributes = (uint16_t)((data[4] >> 8 & 0x3f) << 4 | (data[4] & 3) << 10);
        uint16_t address = data[3];
        unsigned bank = video->sprite_bank[data[4] >> 4 & 7];
        data[7] = address;
        if (top >= bottom || bank == 255) continue;
        if (rom_banks) bank %= rom_banks;
        const size_t rom = (size_t)bank * 0x10000;
        if (video->flip) {
            const int other = top;
            top = SEGA16_HEIGHT - bottom; bottom = SEGA16_HEIGHT - other; position = 320 - position;
        }
        for (int y = top; y < bottom; ++y) {
            address = (uint16_t)(address + data[2]);
            if (y + 1 < first || y + 1 > last) continue;
            uint16_t *line = video->sprite_pixels[y + 1];
            const int backwards = address & 0x8000;
            data[7] = (uint16_t)(backwards ? address + 1 : address - 1);
            for (int x = position; ((position - x) & 0x1ff) != 1;) {
                data[7] = (uint16_t)(backwards ? data[7] - 1 : data[7] + 1);
                const size_t at = rom + (size_t)(data[7] & 0x7fff) * 2;
                const unsigned word = at + 1 < video->sprite_bytes ? (unsigned)video->sprites[at] << 8 | video->sprites[at + 1] : 0xffff;
                unsigned pixel = 0;
                for (unsigned n = 0; n < 4; ++n, x += step) {
                    pixel = word >> (backwards ? 4 * n : 12 - 4 * n) & 15;
                    const int sx = x - origin;
                    if (sx >= 0 && sx < SEGA16_WIDTH && pixel && pixel != 15) line[sx] = (uint16_t)(attributes | pixel);
                }
                if (pixel == 15) break;
            }
        }
    }
}

void sega16_draw(sega16_video *video, int first, int last)
{
    if (first < 0) first = 0;
    if (last >= SEGA16_HEIGHT) last = SEGA16_HEIGHT - 1;
    if (first > last) return;
    if (!video->enable) {                               /* black, and the sprite RAM is left alone */
        for (int y = first; y <= last; ++y) memset(video->pixels[y], 0xff, sizeof video->pixels[y]);
        return;
    }
    if (video->system_a) sprites_a(video, first, last); else sega16_sprites(video, first, last);
    for (int y = first; y <= last; ++y) {
        uint8_t marks[SEGA16_WIDTH] = {0};
        uint16_t *pixels = video->pixels[y];
        sega16_layer_line(video, 1, y, pixels, marks, 1, 2, 1);
        if (video->mix) { video->mix(video->mix_context, 0, y, pixels, marks); video->mix(video->mix_context, 1, y, pixels, marks); }
        sega16_layer_line(video, 0, y, pixels, marks, 2, 4, 0);
        if (video->mix) video->mix(video->mix_context, 2, y, pixels, marks);
        sega16_text_line(video, y, pixels, marks);
        if (video->mix) video->mix(video->mix_context, 3, y, pixels, marks);
        const uint16_t *sprite = video->sprite_pixels[y];
        for (int x = 0; x < SEGA16_WIDTH; ++x) {
            if (sprite[x] == 0xffff || 1u << (sprite[x] >> 10 & 3) <= marks[x]) continue;
            if ((sprite[x] & 0x3f0) == 0x3f0) pixels[x] = (uint16_t)(pixels[x] + SEGA16_COLORS);      /* the last colour is a shadow */
            else pixels[x] = (uint16_t)(video->sprite_colors | (sprite[x] & 0x3ff));
        }
    }
}

/* --- colours ----------------------------------------------------------------------------------------------------------------- */
/* Five bits a component through 3900, 2000, 1000, 500 and 250 ohms; a sixth through 470 ohms pulls down (shadow) or up (highlight). Nothing else loads
 * the output, so each bit's part is its conductance over the sum: MAME's weights, rounded the same. */
static uint8_t level(unsigned value, int effect, int up)
{
    static const double ohms[6] = {3900, 2000, 1000, 500, 250, 470};
    double total = 0, part = 0;
    for (unsigned n = 0; n < (effect ? 6u : 5u); ++n) {
        total += 1.0 / ohms[n];
        if (n < 5 ? value >> n & 1 : up) part += 1.0 / ohms[n];
    }
    return (uint8_t)(255.0 * part / total + 0.5);
}

void sega16_palette(const uint16_t *palette_ram, unsigned entries, uint32_t *colors)
{
    uint8_t table[3][32];
    for (unsigned n = 0; n < 32; ++n) { table[0][n] = level(n, 0, 0); table[1][n] = level(n, 1, 0); table[2][n] = level(n, 1, 1); }
    for (unsigned n = 0; n < entries; ++n) {
        const unsigned word = palette_ram[n];
        const unsigned r = (word >> 12 & 1) | (word << 1 & 0x1e), g = (word >> 13 & 1) | (word >> 3 & 0x1e), b = (word >> 14 & 1) | (word >> 7 & 0x1e);
        const uint8_t *effect = table[word & 0x8000 ? 2 : 1];
        colors[n] = (uint32_t)table[0][r] << 16 | (uint32_t)table[0][g] << 8 | table[0][b];
        colors[entries + n] = (uint32_t)effect[r] << 16 | (uint32_t)effect[g] << 8 | effect[b];
    }
}

/* --- state ------------------------------------------------------------------------------------------------------------------- */
#define STATE_MAGIC "S16V"
void sega16_video_state_get(const sega16_video *video, uint8_t *block)
{
    memset(block, 0, SEGA16_VIDEO_STATE_BYTES);
    memcpy(block, STATE_MAGIC, 4);
    uint8_t *p = block + 4;
    for (unsigned n = 0; n < 8; ++n) *p++ = (uint8_t)video->bank[n];
    const uint16_t *const groups[3] = {video->page, video->yscroll, video->xscroll};
    for (unsigned g = 0; g < 3; ++g) for (unsigned n = 0; n < 4; ++n) { *p++ = (uint8_t)groups[g][n]; *p++ = (uint8_t)(groups[g][n] >> 8); }
    memcpy(p, video->sprite_bank, 16); p += 16;
    *p++ = video->flip; *p++ = video->enable; *p++ = video->row_scroll; *p++ = video->column_scroll;
}
int sega16_video_state_set(sega16_video *video, const uint8_t *block)
{
    if (memcmp(block, STATE_MAGIC, 4) || block[52] > 1 || block[53] > 1 || block[54] > 1 || block[55] > 1) return 0;
    const uint8_t *p = block + 4;
    for (unsigned n = 0; n < 8; ++n) video->bank[n] = *p++;
    uint16_t *const groups[3] = {video->page, video->yscroll, video->xscroll};
    for (unsigned g = 0; g < 3; ++g) for (unsigned n = 0; n < 4; ++n) { groups[g][n] = (uint16_t)(p[0] | p[1] << 8); p += 2; }
    memcpy(video->sprite_bank, p, 16); p += 16;
    video->flip = *p++; video->enable = *p++; video->row_scroll = *p++; video->column_scroll = *p++;
    return 1;
}
