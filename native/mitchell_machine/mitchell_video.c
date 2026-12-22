/* The picture of Mitchell's Kabuki board; see mitchell_video.h for provenance. */
#include "mitchell_video.h"
#include <string.h>

enum { LEFT = 64, TOP = 8, FULL_WIDTH = 512, FULL_HEIGHT = 256, CHARS = 0x8000, SPRITES = 0x800, TRANSPARENT = 15 };

static uint8_t tiles[CHARS][64], shapes[SPRITES][256];

/* Four pixels of a byte of each half of a ROM: the halves hold two bit planes each. */
static inline uint8_t pixel(uint8_t low, uint8_t high, unsigned x)
{
    const unsigned a = 3 - x, b = 7 - x;
    return (uint8_t)((high >> a & 1) << 3 | (high >> b & 1) << 2 | (low >> a & 1) << 1 | (low >> b & 1));
}

void mitchell_video_init(const uint8_t *chars, const uint8_t *sprites)
{
    for (unsigned n = 0; n < CHARS; n++) for (unsigned y = 0; y < 8; y++) for (unsigned x = 0; x < 8; x++) {
        const size_t at = 16u * n + 2 * y + (x >> 2);
        tiles[n][8 * y + x] = pixel(chars[at], chars[at + MITCHELL_CHARS_BYTES / 2], x & 3);
    }
    for (unsigned n = 0; n < SPRITES; n++) for (unsigned y = 0; y < 16; y++) for (unsigned x = 0; x < 16; x++) {
        const size_t at = 64u * n + (x >> 3) * 32 + 2 * y + (x >> 2 & 1);
        shapes[n][16 * y + x] = pixel(sprites[at], sprites[at + MITCHELL_SPRITES_BYTES / 2], x & 3);
    }
}

/* A square of `size` pixels at a place of the full 512 by 256 picture. */
static void square(uint16_t *pens, const uint8_t *shape, int size, unsigned color, int sx, int sy, int mirror_x, int mirror_y)
{
    sx -= LEFT; sy -= TOP;
    const int x0 = sx < 0 ? -sx : 0, x1 = sx + size > MITCHELL_WIDTH ? MITCHELL_WIDTH - sx : size;
    const int y0 = sy < 0 ? -sy : 0, y1 = sy + size > MITCHELL_HEIGHT ? MITCHELL_HEIGHT - sy : size;
    for (int y = y0; y < y1; y++) {
        const uint8_t *from = shape + size * (mirror_y ? size - 1 - y : y);
        uint16_t *to = pens + (size_t)(sy + y) * MITCHELL_WIDTH + sx;
        for (int x = x0; x < x1; x++) {
            const uint8_t dot = from[mirror_x ? size - 1 - x : x];
            if (dot != TRANSPARENT) to[x] = (uint16_t)(color << 4 | dot);
        }
    }
}

void mitchell_draw(const mitchell_picture *video, uint16_t *pens)
{
    memset(pens, 0, sizeof *pens * MITCHELL_WIDTH * MITCHELL_HEIGHT);
    for (int n = 0; n < 64 * 32; n++) {
        const int x = 8 * (n & 63), y = 8 * (n >> 6), code = video->codes[2 * n] | video->codes[2 * n + 1] << 8, attribute = video->colors[n];
        square(pens, tiles[code % CHARS], 8, attribute & 0x7f, video->flip ? FULL_WIDTH - 8 - x : x, video->flip ? FULL_HEIGHT - 8 - y : y,
               !(attribute & 0x80) != !video->flip, video->flip);
    }
    /* From the last one to the first, which ends on top. The very last entry is not a sprite. */
    for (int at = 0x1000 - 0x40; at >= 0; at -= 0x20) {
        const uint8_t *object = video->objects + at;
        const int code = object[0] + ((object[1] & 0xe0) << 3);
        const int sx = object[3] + ((object[1] & 0x10) << 4), sy = ((object[2] + 8) & 0xff) - 8;
        square(pens, shapes[code], 16, object[1] & 15, video->flip ? 496 - sx : sx, video->flip ? 240 - sy : sy, video->flip, video->flip);
    }
}
