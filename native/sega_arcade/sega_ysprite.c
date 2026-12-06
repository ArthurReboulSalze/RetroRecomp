/* license:BSD-3-Clause
 * copyright-holders:Aaron Giles
 * Adapted to C from MAME's src/mame/sega/sega16sp.cpp and segaic16.cpp at 61a222977fd29f22ce11fbea3f7c290fd7ced091; see sega_ysprite.h. */
#include "sega_ysprite.h"
#include <string.h>

#define ORIGIN 0x600                                          /* the position of the plane's first pixel and line */
#define BANK_BYTES 0x80000u

void sega_ysprite_init(sega_ysprite *sprites)
{
    memset(sprites->ram, 0, sizeof sprites->ram);
    memset(sprites->rotate, 0, sizeof sprites->rotate);
    memset(sprites->shown, 0, sizeof sprites->shown);
    memset(sprites->plane, 0xff, sizeof sprites->plane);
}

void sega_ysprite_exchange(sega_ysprite *sprites)
{
    uint16_t kept[SEGA_ROTATE_WORDS];
    memcpy(kept, sprites->rotate, sizeof kept);
    memcpy(sprites->rotate, sprites->shown, sizeof kept);
    memcpy(sprites->shown, kept, sizeof kept);
}

/* One line of a sprite. `x` goes from `from` by `step` while it is inside the limit on the side it goes to; a group of sixteen pixels is finished once it
 * is begun, and one whose last pixel is 15 is the last. */
static void sprite_line(uint16_t *line, const uint8_t *bank, uint16_t address, int flipped, const uint16_t *table, int from, int step, int minimum, int maximum,
                        unsigned zoom, uint16_t attributes)
{
    unsigned total = 0;
    for (int x = from; step > 0 ? x <= maximum : x >= minimum;) {
        const uint8_t *group = bank + 8u * (size_t)address;
        unsigned pen = 0;
        address = (uint16_t)(flipped ? address - 1 : address + 1);
        for (unsigned n = 0; n < 16; ++n) {
            const unsigned place = flipped ? 15 - n : n;
            pen = place & 1 ? group[place >> 1] & 15u : group[place >> 1] >> 4;
            const uint16_t color = table[pen];
            for (; total < 0x200; total += zoom, x += step)
                if (color < 0x1fe && x >= minimum && x <= maximum) line[x - ORIGIN] = attributes | color;
            total -= 0x200;
        }
        if (pen == 15) return;
    }
}

void sega_ysprite_draw(sega_ysprite *sprites)
{
    uint8_t visited[SEGA_YSPRITE_WORDS / 8] = {0};
    const unsigned banks = (unsigned)(sprites->rom_bytes / BANK_BYTES);
    unsigned next = 0;
    memset(sprites->plane, 0xff, sizeof sprites->plane);
    if (!banks) return;
    for (;;) {
        const uint16_t *data = sprites->ram + 8u * next;
        if (data[0] & 0x8000 || visited[next]) return;
        const uint16_t *table = sprites->ram + ((data[0] & 0x7ffu) << 4);
        const uint8_t *bank = sprites->rom + (size_t)(((data[1] >> 8 & 0x10u) | data[2] >> 12) % banks) * BANK_BYTES;
        const int position = data[1] & 0xfff, top = data[2] & 0xfff, height = data[4];
        const int down = data[5] & 0x4000 ? 1 : -1, right = data[5] & 0x1000 ? 1 : -1, flipped = !(data[5] & 0x2000);
        const unsigned zoom = data[5] & 0x7ff ? data[5] & 0x7ffu : 1;                 /* MAME's limit, not confirmed */
        const uint16_t attributes = (uint16_t)((data[6] << 1) & 0xfe00);
        const int pitch = (int8_t)(data[6] & 0xff);
        uint16_t address = data[3];
        unsigned total = 0;
        visited[next] = 1;
        next = data[7] & 0xfffu;
        if (data[0] & 0x5000 || !height) continue;
        for (int n = 0, y = top; n < height; ++n, y += down) {
            if (y >= ORIGIN && y < ORIGIN + SEGA_YSPRITE_PLANE) {
                const unsigned line = (unsigned)(y - ORIGIN);
                int minimum = sprites->shown[line & ~1u], maximum = sprites->shown[line | 1u];
                if (minimum & 0x8000 && down < 0) break;      /* above the top of the screen, or below its bottom: the rest is too */
                if (minimum & 0x4000 && down > 0) break;
                if (!(minimum & 0xc000)) {
                    if (minimum < ORIGIN) minimum = ORIGIN;
                    if (maximum > ORIGIN + SEGA_YSPRITE_PLANE - 1) maximum = ORIGIN + SEGA_YSPRITE_PLANE - 1;
                    sprite_line(sprites->plane[line], bank, address, flipped, table, position, right, minimum, maximum, zoom, attributes);
                }
            }
            total += zoom;                                    /* a carry skips a line of the sprite */
            address = (uint16_t)(address + pitch * (int)(total >> 9));
            total &= 0x1ff;
        }
    }
}

static uint32_t pair(const uint16_t *words) { return (uint32_t)words[0] << 16 | words[1]; }

/* Every sum is modulo 2^32, as in the chip. */
void sega_ysprite_rotated_line(const sega_ysprite *sprites, int y, int width, uint16_t *numbers, uint8_t *priority)
{
    const uint16_t *control = sprites->shown + 0x3f0;
    const uint32_t dyy = pair(control + 4), dxx = pair(control + 6), dxy = pair(control + 8), dyx = pair(control + 10);
    uint32_t tx = pair(control) + dxx * 27u + dxy * (uint32_t)y, ty = pair(control + 2) + dyx * 27u + dyy * (uint32_t)y;
    for (int x = 0; x < width; ++x) {
        const unsigned line = ty >> 14 & 0x1ffu, pixel = sprites->plane[line][tx >> 14 & 0x1ffu];
        if (pixel != SEGA_YSPRITE_NONE) {
            numbers[x] = (uint16_t)((pixel & 0x1ff) | (pixel >> 6 & 0x200) | (pixel >> 3 & 0xc00) | 0x1000);
            priority[x] = (uint8_t)(pixel >> 8 | 1);
        } else {
            numbers[x] = (uint16_t)line;
            priority[x] = 0xff;
        }
        tx += dxx;
        ty += dyx;
    }
}
