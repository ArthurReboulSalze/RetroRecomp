/* See sys32_video.h. Adapted from MAME's src/mame/sega/segas32_v.cpp. license: BSD-3-Clause, copyright-holders: Aaron Giles
 * (licenses/sys32-mame.md). The arithmetic is MAME's; the tile pages are read straight from the video RAM instead of through a cache.
 * Beyond the pinned revision: MAME commits 2ff302b (opaque tile pens, the bitmap's colour mask) and 3fbae46 (sprites blending with a layer
 * below, pen priority). */
#include "sys32_video.h"

#include <stdbool.h>
#include <string.h>

#include "sys32_board.h"

enum { TEXT, NBG0, NBG1, NBG2, NBG3, BITMAP, SPRITES, BACKGROUND, LAYERS };
enum { ROW = 512 };                             /* a layer's row: clip windows may reach past the 416 pixels */
enum { OPAQUE_PEN0 = 0x8000 };                  /* on a tile plane's pixel: an opaque pen 0 ($31FF8E bits 8-11), not transparent */

#define VRAM(address) (sys32_board.videoram[(address) / 2])
#define BIT(value, bit) ((int)((value) >> (bit) & 1))

Sys32Graphics sys32_graphics;
uint16_t sys32_sprite_frame[2][SYS32_HEIGHT][SYS32_WIDTH];
uint8_t sys32_sprite_blend[2][SYS32_HEIGHT][SYS32_WIDTH];

static uint16_t layers[LAYERS][SYS32_HEIGHT][ROW];
static bool clear[LAYERS][SYS32_HEIGHT];        /* the row holds nothing: its pixels count as 0 */
static const uint16_t zero_row[ROW];

static int sign(int value, int bits) {
    value &= (1 << bits) - 1;
    return value >> (bits - 1) ? value - (1 << bits) : value;
}

/* --- clip windows: for each line, the x where drawing starts and stops --- */

typedef struct Rect { int left, right, top, bottom; } Rect;
typedef struct Extents { uint16_t extent[32 + 256][12]; uint16_t line[256]; } Extents;

static Extents extents;

static Rect intersect(Rect a, Rect b) {
    if (b.left > a.left) a.left = b.left;
    if (b.right < a.right) a.right = b.right;
    if (b.top > a.top) a.top = b.top;
    if (b.bottom < a.bottom) a.bottom = b.bottom;
    return a;
}

static void sort_windows(int *order, const Rect *window) {
    for (int i = 0; i < 5; ++i) order[i] = i;
    for (int i = 1; i < 5; ++i) {
        int j = i - 1, key = order[i];
        for (; j >= 0 && window[order[j]].left > window[key].left; --j) order[j + 1] = order[j];
        order[j + 1] = key;
    }
}

static void build_extent(uint16_t *list, int windows, const int *order, const Rect *window, int width) {
    uint16_t *at = list;
    *at++ = 0;
    for (int j = 0; j < 5; ++j) {
        if (!BIT(windows, order[j])) continue;
        const Rect *cur = &window[order[j]];
        if (at != list + 1 && cur->left <= at[-1]) {
            if (cur->right > at[-1]) at[-1] = (uint16_t)cur->right;
        } else {
            *at++ = (uint16_t)cur->left;
            *at++ = (uint16_t)cur->right;
        }
    }
    *at = (uint16_t)width;
}

/* Returns whether a line begins drawn. */
static bool find_extents(bool enable, bool clipout, int mask, int width) {
    extents.extent[0][0] = 0;
    extents.extent[0][1] = (uint16_t)width;
    if (!enable) {
        memset(extents.line, 0, sizeof(extents.line));
        return true;
    }
    bool flip = BIT(VRAM(0x1ff00), 9);
    const Rect all = {0, width, 0, SYS32_HEIGHT};               /* right and bottom not included */
    Rect window[5];
    for (int i = 0; i < 5; ++i) {
        const uint16_t *v = &VRAM(0x1ff60 + i * 8);
        int left = v[0] & 0x1ff, top = v[1] & 0xff, right = (v[2] & 0x1ff) + 1, bottom = (v[3] & 0xff) + 1;
        Rect r = {left, right, top, bottom};
        if (flip) r = (Rect){width - right, width - left, SYS32_HEIGHT - bottom, SYS32_HEIGHT - top};
        window[i] = intersect(r, all);
    }
    int order[5];
    sort_windows(order, window);
    for (int i = 1; i < 32; ++i)
        if (i & mask) build_extent(extents.extent[i], i, order, window, width);

    bool line_windows[2] = {BIT(VRAM(0x1ff04), 4), BIT(VRAM(0x1ff04), 5)};      /* windows 2 and 3 from a table, line by line */
    const uint16_t *table = &sys32_board.videoram[(VRAM(0x1ff04) >> 10) * 0x400];
    for (int y = 0; y < SYS32_HEIGHT; ++y) {
        int here = 0;
        for (int i = 0; i < 5; ++i)
            if (BIT(mask, i) && y >= window[i].top && y < window[i].bottom) here |= 1 << i;
        if (!line_windows[0] && !line_windows[1]) {
            extents.line[y] = (uint16_t)here;
            continue;
        }
        Rect at_line[5];
        memcpy(at_line, window, sizeof(window));
        int line = flip ? SYS32_HEIGHT - 1 - y : y;
        for (int k = 0; k < 2; ++k) {
            int i = 2 + k;
            if (!line_windows[k] || !BIT(mask, i)) continue;
            uint16_t left = table[0x100 * k + line], right = table[0x200 + 0x100 * k + line];
            if (left == 0xffff || right == 0xffff) here &= ~(1 << i);
            else if (!flip) at_line[i].left = left & 0x1ff, at_line[i].right = (right & 0x1ff) + 1;
            else at_line[i].left = width - ((right & 0x1ff) + 1), at_line[i].right = width - (left & 0x1ff);
            at_line[i] = intersect(at_line[i], all);
            if (at_line[i].left >= at_line[i].right) here &= ~(1 << i);
        }
        sort_windows(order, at_line);
        build_extent(extents.extent[32 + y], here, order, at_line, width);
        extents.line[y] = (uint16_t)(32 + y);
    }
    return clipout;
}

/* Walks the drawn and the cleared spans of a line. DRAW sees `x` and sets `pix` (0 counts as nothing), SKIP sees `count`. */
#define SPANS(layer, y, drawn_first, width, DRAW, SKIP)                                                                      \
    do {                                                                                                                     \
        const uint16_t *span = extents.extent[extents.line[y]];                                                              \
        bool drawn = (drawn_first);                                                                                          \
        uint16_t *dst = layers[layer][y];                                                                                    \
        clear[layer][y] = true;                                                                                              \
        if (!drawn && span[1] >= (width)) break;                                                                             \
        int empty = 0;                                                                                                       \
        for (;; drawn = !drawn, ++span) {                                                                                    \
            int first = span[0], last = span[1] < ROW ? span[1] : ROW, count = span[1] - first;                              \
            if (drawn) {                                                                                                     \
                for (int x = first; x < last; ++x) {                                                                         \
                    uint16_t pix;                                                                                            \
                    DRAW;                                                                                                    \
                    empty += !pix;                                                                                           \
                    dst[x] = pix;                                                                                            \
                }                                                                                                            \
            } else {                                                                                                         \
                for (int x = first; x < last; ++x) dst[x] = 0;                                                               \
                SKIP;                                                                                                        \
                empty += count;                                                                                              \
            }                                                                                                                \
            if (span[1] >= (width)) break;                                                                                   \
        }                                                                                                                    \
        clear[layer][y] = empty == (width);                                                                                  \
    } while (0)

/* --- tile planes --- */

/* One line of a plane: two pages side by side, 1024 pixels. */
typedef struct TileLine {
    const uint16_t *map[2];
    const uint8_t *row;
    uint32_t bank;
    int line;                                   /* 0-15 within the tiles */
    int tile;                                   /* the tile that row, color, zero and flip describe, -1 for none */
    uint16_t color, zero;                       /* zero: the pixel of pen 0, 0 unless the tile's pen 0 is opaque */
    uint32_t flip;
    bool opaque;                                /* the plane's pen 0 is opaque in tiles with name bit 13 ($31FF8E bits 8-11) */
} TileLine;

static void find_pages(int bg, int pages[4], uint32_t *bank) {
    uint16_t a = VRAM(0x1ff40 + 4 * bg), b = VRAM(0x1ff42 + 4 * bg);
    *bank = (uint32_t)((sys32_board.tilebank_external & 1) << 1 | BIT(VRAM(0x1ff00), 10));
    pages[0] = a & 0x7f; pages[1] = a >> 8 & 0x7f; pages[2] = b & 0x7f; pages[3] = b >> 8 & 0x7f;
}

static void start_line(TileLine *t, int bg, const int pages[4], uint32_t bank, uint32_t y) {      /* y in 0-511 */
    const int *pair = &pages[y >> 7 & 2];
    for (int i = 0; i < 2; ++i) t->map[i] = &sys32_board.videoram[(uint32_t)pair[i] << 9 | (y >> 4 & 15) << 5];
    t->bank = bank;
    t->line = (int)(y & 15);
    t->tile = -1;
    t->opaque = BIT(VRAM(0x1ff8e), 8 + bg);
}

static inline uint16_t tile_pixel(TileLine *t, uint32_t x) {                              /* x in 0-1023 */
    static const uint8_t byte_of[16] = {0, 0, 2, 2, 1, 1, 3, 3, 4, 4, 6, 6, 5, 5, 7, 7};
    int tile = (int)(x >> 4);
    if (tile != t->tile) {
        uint16_t data = t->map[tile >> 5][tile & 31];
        uint32_t code = (t->bank << 13 | (data & 0x1fff)) % (sys32_graphics.tiles_bytes / 128);
        t->tile = tile;
        t->color = (uint16_t)((data >> 4 & 0x1ff) << 4);
        t->zero = t->opaque && BIT(data, 13) ? (uint16_t)(t->color | OPAQUE_PEN0) : 0;
        t->flip = BIT(data, 14) ? 15 : 0;
        t->row = sys32_graphics.tiles + code * 128 + (BIT(data, 15) ? 15 - t->line : t->line) * 8;
    }
    uint32_t column = (x & 15) ^ t->flip;
    int pen = t->row[byte_of[column]] >> (column & 1 ? 0 : 4) & 15;
    return pen ? (uint16_t)(t->color | pen) : t->zero;
}

static void plane_flips(int bg, bool *flipx, bool *flipy) {
    uint16_t v = VRAM(0x1ff00);
    bool global = BIT(v, 9), own = BIT(v, bg), no_y = BIT(v, 8);
    *flipx = own ? !global : global;
    *flipy = own && !no_y ? !global : global;
}

static bool plane_extents(int bg, int width) {
    uint16_t v = VRAM(0x1ff02);
    return find_extents(BIT(v, 11 + bg), BIT(v, 6 + bg), VRAM(0x1ff06) >> (4 * bg) & 15, width);
}

static void draw_zoomed(int bg, int width) {
    int pages[4];
    uint32_t bank;
    bool flipx, flipy;
    find_pages(bg, pages, &bank);
    plane_flips(bg, &flipx, &flipy);
    bool drawn_first = plane_extents(bg, width);

    int xzoom = VRAM(0x1ff50 + 4 * bg) & 0xfff, yzoom = BIT(VRAM(0x1ff00), 14) ? VRAM(0x1ff52 + 4 * bg) & 0xfff : xzoom;
    if (xzoom < 0x80) xzoom = 0x80;
    if (yzoom < 0x80) yzoom = 0x80;
    uint32_t xstep = (0x200u << 20) / (uint32_t)xzoom, ystep = (0x200u << 20) / (uint32_t)yzoom;
    uint32_t xstart = (uint32_t)(VRAM(0x1ff12 + 8 * bg) & 0x3ff) << 20;
    xstart += (uint32_t)(VRAM(0x1ff10 + 8 * bg) & 0xff00) << 4;
    uint32_t srcy = (uint32_t)(VRAM(0x1ff16 + 8 * bg) & 0x1ff) << 20;
    srcy += (uint32_t)(VRAM(0x1ff14 + 8 * bg) & 0xfe00) << 4;
    xstart -= (uint32_t)sign(VRAM(0x1ff30 + 4 * bg), xzoom != 0x200 ? 10 : 9) * xstep;
    srcy -= (uint32_t)sign(VRAM(0x1ff32 + 4 * bg), yzoom != 0x200 ? 10 : 9) * ystep;
    if (flipy) {
        srcy += (uint32_t)(SYS32_HEIGHT - 1) * ystep;
        ystep = 0u - ystep;
    }
    if (flipx) {
        xstart += (uint32_t)(width - 1) * xstep;
        xstep = 0u - xstep;
    }
    for (int y = 0; y < SYS32_HEIGHT; ++y, srcy += ystep) {
        TileLine tiles;
        start_line(&tiles, bg, pages, bank, srcy >> 20 & 0x1ff);
        uint32_t srcx = xstart;
        SPANS(NBG0 + bg, y, drawn_first, width, pix = tile_pixel(&tiles, srcx >> 20 & 0x3ff); srcx += xstep, srcx += xstep * (uint32_t)count);
    }
}

static void draw_row_scrolled(int bg, int width) {
    int pages[4];
    uint32_t bank;
    bool flipx, flipy;
    find_pages(bg, pages, &bank);
    plane_flips(bg, &flipx, &flipy);
    bool drawn_first = plane_extents(bg, width);

    uint16_t control = VRAM(0x1ff04);
    bool off = BIT(control, bg + 2), rowscroll = BIT(control, bg - 2) && !off, rowselect = BIT(control, bg) && !off;
    const uint16_t *table = &sys32_board.videoram[(control >> 10) * 0x400 + 0x100 * (bg - 2)];
    int xscroll = (VRAM(0x1ff12 + 8 * bg) & 0x3ff) - (VRAM(0x1ff30 + 4 * bg) & 0x1ff), yscroll = VRAM(0x1ff16 + 8 * bg) & 0x1ff;
    for (int y = 0; y < SYS32_HEIGHT; ++y) {
        int srcx = flipx ? width - 1 + xscroll : xscroll, step = flipx ? -1 : 1;
        int line = flipy ? SYS32_HEIGHT - 1 - y : y, srcy = yscroll + line;
        if (rowscroll) srcx += table[line] & 0x3ff;
        if (rowselect) srcy = yscroll + table[0x200 + line];
        TileLine tiles;
        start_line(&tiles, bg, pages, bank, (uint32_t)srcy & 0x1ff);
        SPANS(NBG0 + bg, y, drawn_first, width, pix = tile_pixel(&tiles, (uint32_t)srcx & 0x3ff); srcx += step, srcx += step * count);
    }
}

/* --- text, bitmap, background --- */

static void draw_text(int width) {
    uint16_t control = VRAM(0x1ff5c);
    const uint16_t *map = &sys32_board.videoram[(control >> 4 & 0x1f) << 11];
    bool flip = BIT(VRAM(0x1ff00), 9);
    for (int y = 0; y < SYS32_HEIGHT; ++y) {
        int line = flip ? SYS32_HEIGHT - 1 - y : y;
        uint16_t *dst = layers[TEXT][y];
        for (int column = 0; column < width / 8; ++column) {
            uint16_t data = map[(line >> 3) << 6 | column];
            const uint16_t *glyph = &sys32_board.videoram[(((control & 7) << 9 | (data & 0x1ff)) << 4) + (line & 7) * 2];
            uint32_t pens = (uint32_t)(glyph[0] & 0xff) << 24 | (uint32_t)(glyph[0] >> 8) << 16 | (uint32_t)(glyph[1] & 0xff) << 8 | glyph[1] >> 8;
            uint16_t color = (uint16_t)((data >> 9 & 0x7f) << 4);
            for (int i = 0; i < 8; ++i, pens <<= 4) {
                int x = column * 8 + i, pen = (int)(pens >> 28);
                dst[flip ? width - 1 - x : x] = pen ? (uint16_t)(color | pen) : 0;
            }
        }
        clear[TEXT][y] = false;
    }
}

static void draw_bitmap(int width) {
    bool deep = BIT(VRAM(0x1ff00), 11);
    bool drawn_first = find_extents(BIT(VRAM(0x1ff02), 15), BIT(VRAM(0x1ff02), 10), 0x10, width);
    int xscroll = VRAM(0x1ff88) & 0x1ff, yscroll = VRAM(0x1ff8a) & 0x1ff;
    int pens = deep ? 0xff : 0x0f, color = (VRAM(0x1ff8c) << 4) & 0x1ff0 & ~pens;      /* never bit 15, the opaque pen's mark */
    for (int y = 0; y < SYS32_HEIGHT; ++y) {
        const uint16_t *row = &sys32_board.videoram[deep ? 256 * ((y + yscroll) & 0xff) : 128 * ((y + yscroll) & 0x1ff)];
        SPANS(BITMAP, y, drawn_first, width, {
            int at = (x + xscroll) & 0x1ff;
            int pen = deep ? row[at >> 1] >> (at & 1) * 8 & 0xff : row[at >> 2] >> (at & 3) * 4 & 0x0f;
            pix = pen ? (uint16_t)(pen + color) : 0;
        }, (void)0);
    }
}

static void draw_background(int width) {
    uint16_t control = VRAM(0x1ff5e);
    bool flip = BIT(VRAM(0x1ff00), 9);
    for (int y = 0; y < SYS32_HEIGHT; ++y) {
        int line = flip ? SYS32_HEIGHT - 1 - y : y;
        uint16_t color = control & 0x1e00;
        if (BIT(control, 15)) color = (uint16_t)(color + ((control + y) & 0x1ff));       /* a colour a line; the bank wraps at 511 */
        for (int x = 0; x < width; ++x) layers[BACKGROUND][line][x] = color;
        clear[BACKGROUND][line] = false;
    }
}

/* --- sprites --- */

typedef struct Sprite {
    uint16_t *dest;
    uint8_t *blend;                             /* the line of the blend plane */
    const uint16_t *indirect;                   /* the sprite's own table of sixteen colours, or null */
    Rect in, out;                               /* windows with their last pixels included */
    int color, opaque_bits;
    uint8_t blend_below;                        /* 1: may blend with a layer below that asks for it (see mix) */
    bool shadow, deep, cut;                     /* cut: the outer window crosses this line */
} Sprite;

static inline void sprite_pixel(const Sprite *s, int x, int pix, int transparent) {
    if (x < s->in.left || x > s->in.right || (s->cut && x >= s->out.left && x <= s->out.right) || pix == transparent) return;
    if (s->indirect) {
        pix = s->deep ? s->indirect[pix >> 4] | (pix & 15) : s->indirect[pix];
        if ((pix & s->opaque_bits) == s->opaque_bits) return;
    } else {
        if (!pix) return;
        pix |= s->color;
    }
    if (s->shadow) {
        s->dest[x] &= 0x7fff;
    } else {
        s->dest[x] = (uint16_t)pix;
        s->blend[x] = s->blend_below;
    }
}

static inline uint32_t sprite_word(const uint8_t *base, uint32_t bytes, uint32_t index) {
    uint32_t at = index * 4;
    if (at + 4 > bytes) return 0;
    return (uint32_t)base[at] << 24 | (uint32_t)base[at + 1] << 16 | (uint32_t)base[at + 2] << 8 | base[at + 3];
}

static int aligned(int mode, int size) { return mode == 1 ? size - 1 : mode == 2 ? 0 : (size - 1) / 2; }

/* Returns how many entries the sprite's own palette takes after it in the list. */
static int draw_sprite(uint32_t entry, int xoffset, int yoffset, Rect in, Rect out) {
    static const int opaque_bits[4][4] = {{0x7fff, 0x3fff, 0x1fff, 0x0fff}, {0x3fff, 0x1fff, 0x0fff, 0x07ff},
                                          {0x3fff, 0x1fff, 0x0fff, 0x07ff}, {0x1fff, 0x0fff, 0x07ff, 0x03ff}};
    const uint8_t *control = sys32_board.sprite_latched;
    const uint16_t *ram = sys32_board.spriteram, *data = &ram[entry * 8];
    bool indirect = BIT(data[0], 13), inline_palette = BIT(data[0], 12), from_ram = BIT(data[0], 10), deep = BIT(data[0], 9);
    bool flipy = BIT(data[0], 7), flipx = BIT(data[0], 6);
    int skipped = indirect && inline_palette ? 2 : 0;
    int end_code = deep ? 0xff : 0x0f, transparent = BIT(data[0], 8) ? 0 : end_code;
    int srch = data[1] >> 8, srcw = deep ? data[1] & 0x3f : data[1] >> 1 & 0x3f;
    int dsth = data[2] & 0x3ff, dstw = data[3] & 0x3ff;
    int ypos = sign(data[4], 12), xpos = sign(data[5], 12);
    uint32_t address = data[6] | (uint32_t)(data[2] & 0xf000) << 4;
    uint32_t bank = (uint32_t)((data[3] & 0x0800) >> 11 | (data[3] & 0x4000) >> 13);
    if (!srcw || !srch || !dstw || !dsth) return skipped;

    Sprite s = {.in = in, .out = out, .deep = deep, .shadow = BIT(data[0], 11) && (control[5] & 1)};
    /* The sprite group modes 0 to 3 take the top group bit from bit 15 of the palette, the others use that bit of a pixel for shadows. */
    s.color = (data[7] & (deep ? 0x7f00 : 0x7ff0)) | (sys32_board.mixer[0x4c / 2] & 0x0c ? 0x8000 : data[7] & 0x8000);
    s.opaque_bits = opaque_bits[control[4] & 3][control[5] & 3] & (deep ? 0xfff0 : 0xffff);
    /* The palette bits above the sprite group clear (bit 15, and bit 14 in the group modes C-F): may blend with a layer below. */
    s.blend_below = !(data[7] & ((sys32_board.mixer[0x4c / 2] & 0x0c) == 0x0c ? 0xc000 : 0x8000));
    uint16_t palette[16];
    if (indirect) {
        uint32_t from = inline_palette ? entry * 8 + 8 : (uint32_t)(data[7] & 0x1fff) * 8;
        for (uint32_t i = 0; i < 16; ++i)
            palette[i] = (uint16_t)((ram[(from + i) & 0xffff] & (deep ? 0xfff0 : 0xffff)) | (control[5] & 1 ? 0x8000 : 0));
        s.indirect = palette;
    }
    const uint8_t *source = (const uint8_t *)ram;               /* a little-endian host holds the bytes in the board's order */
    uint32_t source_bytes = sizeof(sys32_board.spriteram), mask = 0x7fff;
    if (!from_ram) {
        uint32_t banks = sys32_graphics.sprites_bytes >> 22;
        if (banks) bank %= banks;
        if (bank << 22 >= sys32_graphics.sprites_bytes) return skipped;
        source = sys32_graphics.sprites + (bank << 22);
        source_bytes = sys32_graphics.sprites_bytes - (bank << 22);
        mask = 0xfffff;
    }

    int hzoom = ((deep ? 4 : 8) * srcw << 16) / dstw, vzoom = (srch << 16) / dsth;
    int xdelta = flipx ? -1 : 1, ydelta = flipy ? -1 : 1;
    xpos += (BIT(data[0], 4) ? xoffset : 0) - aligned(data[0] & 3, dstw) + (flipx ? dstw - 1 : 0);
    ypos += (BIT(data[0], 5) ? yoffset : 0) - aligned(data[0] >> 2 & 3, dsth) + (flipy ? dsth - 1 : 0);
    int xtarget = xpos + xdelta * dstw, ytarget = ypos + ydelta * dsth;
    if (xdelta > 0 && xtarget > in.right) {
        xtarget = in.right + 1;
        if (xpos >= xtarget) return skipped;
    }
    if (xdelta < 0 && xtarget < in.left) {
        xtarget = in.left - 1;
        if (xpos <= xtarget) return skipped;
    }

    uint16_t (*frame)[SYS32_WIDTH] = sys32_sprite_frame[sys32_board.sprite_buffer ^ 1];
    uint8_t (*blend)[SYS32_WIDTH] = sys32_sprite_blend[sys32_board.sprite_buffer ^ 1];
    int yacc = 0, bits = deep ? 8 : 4;
    for (int y = ypos; y != ytarget; y += ydelta) {
        if (y >= in.top && y <= in.bottom) {
            uint32_t at = address;
            int xacc = 0, pix = 0;
            s.cut = y >= out.top && y <= out.bottom;
            s.dest = frame[y];
            s.blend = blend[y];
            for (int x = xpos; x != xtarget;) {
                uint32_t pixels = sprite_word(source, source_bytes, at++ & mask);
                for (int shift = 32 - bits; shift >= 0; shift -= bits) {
                    pix = (int)(pixels >> shift) & end_code;
                    int none = shift == 32 - bits || !shift ? transparent : 0;
                    for (; xacc < 0x10000 && x != xtarget; x += xdelta, xacc += hzoom) sprite_pixel(&s, x, pix, none);
                    xacc -= 0x10000;
                }
                if (transparent && pix == end_code) break;
            }
        }
        yacc += vzoom;
        address += (uint32_t)(srcw * (yacc >> 16));
        yacc &= 0xffff;
    }
    return skipped;
}

void sys32_video_erase_sprites(void) {
    memset(sys32_sprite_frame[sys32_board.sprite_buffer], 0xff, sizeof(sys32_sprite_frame[0]));
    memset(sys32_sprite_blend[sys32_board.sprite_buffer], 0, sizeof(sys32_sprite_blend[0]));
}

void sys32_video_draw_sprites(void) {
    const Rect all = {0, sys32_board.sprite_latched[6] & 1 ? 415 : 319, 0, 223};
    Rect in = all, out = {0, -1, 0, -1};
    int xoffset = 0, yoffset = 0;
    uint32_t entry = 0;
    for (int count = 0; count < 0x20000 / 16; ++count) {
        const uint16_t *sprite = &sys32_board.spriteram[8 * (entry & 0x1fff)];
        switch (sprite[0] >> 14) {
        case 0:
            entry += 1 + (uint32_t)draw_sprite(entry & 0x1fff, xoffset, yoffset, in, out);
            break;
        case 1:
            if (BIT(sprite[0], 12))
                in = intersect((Rect){sign(sprite[2], 12), sign(sprite[3], 12), sign(sprite[0], 12), sign(sprite[1], 12)}, all);
            if (BIT(sprite[0], 13)) out = (Rect){sign(sprite[6], 12), sign(sprite[7], 12), sign(sprite[4], 12), sign(sprite[5], 12)};
            ++entry;
            break;
        case 2:
            if (BIT(sprite[0], 13)) {
                yoffset = sign(sprite[1], 12);
                xoffset = sign(sprite[2], 12);
            }
            entry = sprite[0] & 0x1fff;
            break;
        default:
            return;
        }
    }
}

/* --- the mixer --- */

typedef struct Mixed {
    uint16_t palette, sprite_blend;             /* base in the palette; the sprite groups this layer blends with */
    uint8_t blend, index, priority, shift, offsets;
    uint8_t sprite_above;                       /* layers: 1 = blends with the sprites above whose priority is in sprite_blend; sprites: priority */
} Mixed;

static uint8_t color_offsets(int layer_bit, int layer_flag) {
    switch ((sys32_board.mixer[0x3e / 2] & 0x8000) >> 14 | (layer_bit & 1)) {
    case 1: return 2;                           /* MAME's « fix me »: these are grey-scale modes */
    case 2: return layer_flag ? 0 : 2;
    default: return !layer_flag;
    }
}

static uint16_t sprite_blend(int encoding) {
    int value = encoding & 15;
    switch (encoding >> 4 & 3) {
    case 0: return (uint16_t)(1 << value);
    case 1: return (uint16_t)(1 << value | ((1 << value) - 1));
    case 2: return (uint16_t)~((1 << value) - 1);
    default: return 0xffff;
    }
}

static inline uint32_t limited(int value) { return value > 31 ? 31 : value > 0 ? (uint32_t)value : 0; }

static void mix(uint32_t *pixels, int width, int enabled) {
    static const uint8_t group_shift[16] = {15, 14, 13, 12, 14, 13, 12, 11, 14, 13, 12, 11, 13, 12, 11, 10};
    static const uint8_t group_mask[4] = {1, 3, 7, 15};
    const uint16_t *m = sys32_board.mixer, *palette = sys32_board.paletteram;
    bool blending = BIT(m[0x4e / 2], 11), pen_priority = BIT(m[0x4e / 2], 12);
    int blend_factor = m[0x4e / 2] >> 8 & 7, modes = m[0x4c / 2];
    int offsets[3][3] = {{0}};
    for (int i = 0; i < 6; ++i) offsets[i / 3][i % 3] = sign(m[0x40 / 2 + i], 6);
    int shift = group_shift[modes & 15], mask = group_mask[modes & 3];
    int shadow_bit = modes & 4 ? 0x8000 : 0, sprite_pixels = ((1 << shift) - 1) & 0x3fff, shadow_pixel = 0x7ffe & sprite_pixels;

    Mixed sorted[8], order[16][8];
    int count = 0;
    for (int layer = TEXT; layer <= BITMAP; ++layer) {
        uint16_t a = m[0x20 / 2 + layer], b = m[0x30 / 2 + layer];
        if (!BIT(enabled, layer) || !(a & 15)) continue;
        sorted[count++] = (Mixed){.index = (uint8_t)layer, .priority = (uint8_t)((a & 15) << 3 | (6 - layer)), .palette = (uint16_t)((a & 0xf0) << 6),
                                  .shift = a >> 8 & 3, .blend = blending ? (uint8_t)(b >> 6) : 0, .sprite_blend = sprite_blend(b & 0x3f),
                                  .offsets = color_offsets(BIT(m[0x3e / 2], layer), BIT(b, 14)),
                                  /* blends with the sprites (bit 12) by a comparison (==, <= or >=; never "always"): also with those above */
                                  .sprite_above = blending && BIT(b, 12) && (b >> 4 & 3) != 3};
    }
    sorted[count++] = (Mixed){.index = BACKGROUND, .priority = 1 << 3, .palette = (uint16_t)((m[0x2c / 2] & 0xf0) << 6), .shift = m[0x2c / 2] >> 8 & 3,
                              .offsets = color_offsets(BIT(m[0x3e / 2], 8), BIT(m[0x3e / 2], 14))};
    for (int a = 0; a < count; ++a)
        for (int b = a + 1; b < count; ++b)
            if (sorted[b].priority > sorted[a].priority) {
                Mixed t = sorted[b];
                sorted[b] = sorted[a];
                sorted[a] = t;
            }
    for (int group = 0; group <= mask; ++group) {
        uint16_t own = m[group];
        int priority = (own & 15) << 3 | 7, place = count, to = 0;
        for (int layer = 0; layer < count; ++layer) {
            if (priority > sorted[layer].priority && place == count) place = to++;
            order[group][to++] = sorted[layer];
        }
        order[group][place] = (Mixed){.index = SPRITES, .priority = (uint8_t)priority, .palette = (uint16_t)(((modes & 3) != 3 ? own & 0xf0 : modes & 0xf0) << 6),
                                      .shift = own >> 8 & 3, .offsets = color_offsets(BIT(m[0x3e / 2], 6), BIT(modes, 15)),
                                      .sprite_above = (uint8_t)(own & 15)};
    }

    bool mirrored = sys32_board.sprite_latched[2] & 1, upside_down = sys32_board.sprite_latched[2] & 2;
    for (int y = 0; y < SYS32_HEIGHT; ++y) {
        int sprite_line = upside_down ? SYS32_HEIGHT - 1 - y : y;
        const uint16_t *row[LAYERS], *sprites = sys32_sprite_frame[sys32_board.sprite_buffer][sprite_line];
        const uint8_t *sprite_blends = sys32_sprite_blend[sys32_board.sprite_buffer][sprite_line];
        uint32_t *dest = pixels + y * SYS32_WIDTH;
        for (int layer = 0; layer < LAYERS; ++layer) row[layer] = clear[layer][y] ? zero_row : layers[layer][y];
/* The topmost layer from `at` on whose pixel is not transparent (an opaque pen 0 is not); a sprite's shadow pixel only darkens what is
 * below it. */
#define FIND(at, pix)                                                                                                        \
            for (;; ++at) {                                                                                                  \
                if (at->index != SPRITES) {                                                                                  \
                    pix = row[at->index][x] & 0x1fff;                                                                        \
                    if (pix || at->index == BACKGROUND || row[at->index][x] & OPAQUE_PEN0) break;                            \
                } else {                                                                                                     \
                    shadow = ~sprite & shadow_bit;                                                                           \
                    if ((sprite & 0x7fff) != 0x7fff) {                                                                       \
                        pix = sprite & sprite_pixels;                                                                        \
                        if ((pix & 0x7ffe) != shadow_pixel) break;                                                           \
                        shadow = 1;                                                                                          \
                    }                                                                                                        \
                }                                                                                                            \
            }
#define COLOR(at, pix) palette[(at->palette + (pix >> at->shift & 0xfff0) + (pix & 15)) & 0x3fff]
        for (int x = 0; x < width; ++x) {
            int sprite_x = mirrored ? width - 1 - x : x, sprite = sprites[sprite_x], group = sprite >> shift & mask, shadow = 0, pix;
            const Mixed *first = order[group];
            FIND(first, pix)
            /* Pen priority (mixer $4E bit 12): pens 8-F of the next drawn layer, at the sprite's own priority, beat the sprite. */
            if (pen_priority && first->index == SPRITES)
                for (const Mixed *l = first + 1; l->index != BACKGROUND; ++l) {
                    int under = row[l->index][x];
                    if (!(under & 0x1fff) && !(under & OPAQUE_PEN0)) continue;
                    if (l->priority >> 3 == first->priority >> 3 && under & 8) first = l, pix = under & 0x1fff;
                    break;
                }
            pix = COLOR(first, pix);
            const int *delta = offsets[first->offsets];
            int r = (pix & 31) + delta[0], g = (pix >> 5 & 31) + delta[1], b = (pix >> 10 & 31) + delta[2];
            /* A sprite whose palette bits above its group are clear blends with a layer below that asks for it (sprite_above). */
            if (first->blend || (first->index == SPRITES && sprite_blends[sprite_x])) {
                const Mixed *second = first + 1;
                int below;
                FIND(second, below)
                if ((BIT(first->blend, second->index) && (second->index != SPRITES || BIT(first->sprite_blend, group))) ||
                    (first->index == SPRITES && second->sprite_above && BIT(second->sprite_blend, first->sprite_above))) {
                    below = COLOR(second, below);
                    delta = offsets[second->offsets];
                    r = (r * (7 - blend_factor) + ((below & 31) + delta[0]) * (blend_factor + 1)) >> 3;
                    g = (g * (7 - blend_factor) + ((below >> 5 & 31) + delta[1]) * (blend_factor + 1)) >> 3;
                    b = (b * (7 - blend_factor) + ((below >> 10 & 31) + delta[2]) * (blend_factor + 1)) >> 3;
                }
            }
            if (shadow) r >>= 1, g >>= 1, b >>= 1;
            dest[x] = limited(r) << 19 | limited(g) << 11 | limited(b) << 3;
        }
#undef FIND
#undef COLOR
    }
}

int sys32_video_draw(uint32_t *pixels) {
    uint16_t control = VRAM(0x1ff00), off = VRAM(0x1ff02), off2 = VRAM(0x1ff8e);
    int width = control & 0x8000 ? 416 : 320, enabled = 0;
    if (!sys32_board.display_enable) {
        memset(pixels, 0, SYS32_WIDTH * SYS32_HEIGHT * sizeof(*pixels));
        return width;
    }
    for (int bg = 0; bg < 4; ++bg) {
        if (BIT(off, bg) || BIT(off2, bg + 1) || (bg >= 2 && BIT(control, 10 + bg))) continue;
        if (bg < 2) draw_zoomed(bg, width);
        else draw_row_scrolled(bg, width);
        enabled |= 1 << (NBG0 + bg);
    }
    if (!BIT(off, 4) && !BIT(off2, 0)) draw_text(width), enabled |= 1 << TEXT;
    if (!BIT(off, 5) && !BIT(off2, 5)) draw_bitmap(width), enabled |= 1 << BITMAP;
    draw_background(width);
    mix(pixels, width, enabled);
    return width;
}
