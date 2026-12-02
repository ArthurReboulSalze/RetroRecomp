/* license:BSD-3-Clause
 * copyright-holders:Aaron Giles
 * Adapted to C from MAME's src/mame/sega/sega16sp.cpp at 61a222977fd29f22ce11fbea3f7c290fd7ced091 (the X Board sprites); see sega_xsprite.h. */
#include "sega_xsprite.h"
#include <string.h>

#define X_ORIGIN 190                                          /* the sprite position of the first column */

void sega_xsprite_init(sega_xsprite *sprites)
{
    memset(sprites->ram, 0, sizeof sprites->ram);
    memset(sprites->shown, 0, sizeof sprites->shown);
}

void sega_xsprite_exchange(sega_xsprite *sprites)
{
    for (unsigned n = 0; n < SEGA_XSPRITE_WORDS; ++n) {
        const uint16_t word = sprites->ram[n];
        sprites->ram[n] = sprites->shown[n];
        sprites->shown[n] = word;
    }
    sprites->ram[0] = 0xffff;                                 /* MAME's « hack for thunderblade »: the list the processor gets back is empty */
}

/* Eight pixels, the first one on the right in bits 3-0 when `forward`. */
static uint32_t eight(const uint8_t *word, int forward)
{
    const uint32_t value = word[0] | (uint32_t)word[1] << 8 | (uint32_t)word[2] << 16 | (uint32_t)word[3] << 24;
    if (!forward) return value;
    const uint32_t bytes = value << 24 | (value & 0xff00) << 8 | (value >> 8 & 0xff00) | value >> 24;
    return (bytes & 0x0f0f0f0f) << 4 | (bytes >> 4 & 0x0f0f0f0f);
}

void sega_xsprite_draw(sega_xsprite *sprites, int first, int last, uint16_t *out)
{
    const unsigned banks = (unsigned)(sprites->rom_bytes / 0x40000u);
    const int left = X_ORIGIN, right = X_ORIGIN + SEGA_XSPRITE_WIDTH - 1;
    if (!banks) return;
    for (uint16_t *data = sprites->shown; data < sprites->shown + SEGA_XSPRITE_WORDS; data += 8) {
        if (data[0] & 0x8000) break;                          /* the end of the list */
        const int hidden = data[0] & 0x5000, top = (data[0] & 0x1ff) - 0x100;
        const unsigned bank = (unsigned)(data[0] >> 9 & 7) % banks;
        uint16_t address = data[1];
        const int pitch = (int16_t)(uint16_t)(data[2] >> 1 | (data[4] & 0x1000) << 3) >> 8;
        int xpos = data[2] & 0x1ff;
        int vzoom = data[3] & 0x7ff, hzoom = data[4] & 0x7ff;
        const int ydelta = data[4] & 0x8000 ? 1 : -1, xdelta = data[4] & 0x2000 ? 1 : -1, forward = data[4] >> 14 & 1;
        const int height = (data[5] & 0xfff) + 1;
        const uint16_t color = (uint16_t)((data[6] & 0xff) << 4 | (data[3] >> 12 & 7) << 12);
        if (xpos < 0x80 && xdelta < 0) xpos += 0x200;         /* MAME: the threshold is a guess between two games */
        data[7] = address;
        if (hidden) continue;
        const uint8_t *rom = sprites->rom + bank * 0x40000u;
        if (vzoom < 0x40) vzoom = 0x40;                       /* eight times at most */
        if (hzoom < 0x40) hzoom = 0x40;
        int yacc = 0;
        for (int y = top, end = top + ydelta * height; y != end; y += ydelta) {
            if (y >= first && y <= last) {
                uint16_t *line = out + (size_t)y * SEGA_XSPRITE_WIDTH;
                int xacc = 0;
                data[7] = address;
                for (int x = xpos; xdelta > 0 ? x <= right : x >= left; ) {
                    uint32_t pixels = eight(rom + (size_t)data[7] * 4u, forward);
                    data[7] = (uint16_t)(forward ? data[7] + 1 : data[7] - 1);
                    const int done = (pixels & 0x0f000000) == 0x0f000000;        /* the last pixel but one of the group */
                    for (unsigned n = 0; n < 8; ++n, pixels >>= 4) {
                        const unsigned pen = pixels & 15u;
                        for (; xacc < 0x200; xacc += hzoom, x += xdelta)
                            if (pen && pen != 15 && x >= left && x <= right) line[x - left] = (uint16_t)(color | pen);
                        xacc -= 0x200;
                    }
                    if (done) break;
                }
            }
            yacc += vzoom;
            address = (uint16_t)(address + pitch * (yacc >> 9));
            yacc &= 0x1ff;
        }
    }
}
