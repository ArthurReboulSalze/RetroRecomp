/* The picture of the GX400 family of boards. See gx400_video.h for the source and the licence. */
#include "gx400_video.h"
#include <string.h>

/* Bits: 1 and 2 as the tilemaps mark their pixels, 0x80 where a sprite has been, seen or not. A sprite goes behind a pixel marked 2. */
static uint8_t marks[GX400_WIDTH * GX400_HEIGHT];

static unsigned word(const uint8_t *ram, unsigned index) { return (unsigned)(ram[2 * index] << 8 | ram[2 * index + 1]); }
static unsigned pen(const uint8_t *shapes, unsigned pixel) { const uint8_t two = shapes[pixel >> 1 & 0xffff]; return pixel & 1 ? two & 15u : two >> 4; }

/* One tilemap on one line. `front`: the tiles of the second pass, over both maps of the first one. */
static void tile_line(const gx400_video *v, int map, int front, int y, uint16_t *out, uint8_t *mark)
{
    const unsigned line = (unsigned)(v->flip_x ? 255 - y : y);
    const unsigned scroll = (word(v->scroll_x[map], line) & 0xff) + ((word(v->scroll_x[map], 0x100 + line) & 1) << 8);
    for (int x = 0; x < GX400_WIDTH; x++) {
        const unsigned tx = (v->flip_x ? scroll - (unsigned)x - 8u : scroll + (unsigned)x) & 0x1ff;
        const unsigned down = word(v->scroll_y[map], (tx >> 3) + (v->flip_x ? 0x20u : 0u) & 0x3f);
        const unsigned ty = (v->flip_y ? down + 255u - (unsigned)y : down + (unsigned)y) & 0xff;
        const unsigned tile = ty >> 3 << 6 | tx >> 3, code = word(v->code[map], tile), color = word(v->color[map], tile);
        const unsigned above = code >> 12 & 1, layer = (code >> 14 & 1) | above;
        if ((int)layer != front || !(code & 0xf800)) continue;
        const unsigned px = color & 0x80 ? 7 - (tx & 7) : tx & 7, py = code & 0x800 ? 7 - (ty & 7) : ty & 7;
        const unsigned p = pen(v->shapes, (code & 0x7ff) * 64 + 8 * py + px);
        if (!p && code & 0x2000 && (code & 0xc000) != 0x4000) continue;         /* the others are opaque */
        out[x] = (uint16_t)((color & 0x7f) << 4 | p);
        mark[x] |= (uint8_t)(1 + above);
    }
}

static const struct { uint8_t width, height; } sizes[8] = {{32, 32}, {16, 32}, {32, 16}, {64, 64}, {8, 8}, {16, 8}, {8, 16}, {16, 16}};

static void sprite(const gx400_video *v, const uint8_t *s, uint16_t *picture)
{
    const unsigned size = word(s, 1), zoom_word = word(s, 2), code_word = word(s, 3), attributes = word(s, 4);
    unsigned zoom = zoom_word & 0xff;
    unsigned code = (!(zoom_word & 0xff00) && (code_word & 0xff00) != 0xff00 ? code_word : code_word & 0xff) + ((attributes & 0xc0) << 2);
    if (zoom == 0xff && !code) return;                                          /* an unused one */
    zoom += (size & 0xc0) << 2;
    if (!zoom) return;
    const int width = sizes[size >> 3 & 7].width, height = sizes[size >> 3 & 7].height, shape = width * height;
    int sx = (int)(word(s, 5) & 0xff) - (attributes & 1 ? 0x100 : 0), sy = (int)(word(s, 6) & 0xff);
    int flip_x = (int)(size & 1), flip_y = (int)(attributes >> 5 & 1);
    const int scale = (int)((1u << 16) * 0x80 / zoom) + 0x02ab;
    if (v->flip_x) {
        sx = 256 - (scale * width >> 16) - sx; sy = 256 - (scale * height >> 16) - sy;
        flip_x = !flip_x; flip_y = !flip_y;
    }
    const unsigned color = (attributes & 0x1e) << 3, first = code * 8 * 16 / (unsigned)shape % (0x20000u / (unsigned)shape) * (unsigned)shape;
    const int across = (scale * width + 0x8000) >> 16, down = (scale * height + 0x8000) >> 16;
    if (across < 1 || down < 1) return;
    const int step_x = (width << 16) / across, step_y = (height << 16) / down;
    for (int j = 0; j < down; j++) {
        const int y = sy + j - GX400_TOP;
        if (y < 0 || y >= GX400_HEIGHT) continue;
        const unsigned row = first + (unsigned)(((flip_y ? down - 1 - j : j) * step_y >> 16) * width);
        for (int i = 0; i < across; i++) {
            const int x = sx + i;
            if (x < 0 || x >= GX400_WIDTH) continue;
            const unsigned p = pen(v->shapes, row + (unsigned)((flip_x ? across - 1 - i : i) * step_x >> 16));
            uint8_t *mark = marks + y * GX400_WIDTH + x;
            if (!p || *mark & 0x80) continue;
            if (!(*mark & 2)) picture[y * GX400_WIDTH + x] = (uint16_t)(color | p);
            *mark = 0x80;                                                       /* a hidden pixel hides the sprites after it too */
        }
    }
}

void gx400_draw(const gx400_video *v, uint16_t *picture)
{
    memset(picture, 0, GX400_WIDTH * GX400_HEIGHT * sizeof *picture);
    memset(marks, 0, sizeof marks);
    for (int y = 0; y < GX400_HEIGHT; y++)
        for (int pass = 0; pass < 2; pass++)
            for (int map = 1; map >= 0; map--) tile_line(v, map, pass, GX400_TOP + y, picture + y * GX400_WIDTH, marks + y * GX400_WIDTH);
    for (int priority = 255; priority >= 0; priority--)                         /* the first one drawn is in front */
        for (int at = 0x1000 - 16; at >= 0; at -= 16) if (v->sprites[at + 1] == priority) sprite(v, v->sprites + at, picture);
}
