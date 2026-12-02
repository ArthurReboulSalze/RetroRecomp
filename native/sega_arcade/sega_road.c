/* license:BSD-3-Clause
 * copyright-holders:Aaron Giles
 * Adapted to C from MAME's src/mame/sega/segaic16_road.cpp at 61a222977fd29f22ce11fbea3f7c290fd7ced091 (the Out Run and X Board road); see sega_road.h. */
#include "sega_road.h"
#include <string.h>

void sega_road_init(sega_road *road, const uint8_t *rom, size_t rom_bytes)
{
    memset(road->ram, 0, sizeof road->ram);
    memset(road->shown, 0, sizeof road->shown);
    road->control = 0;
    memset(road->pixels, 3, sizeof road->pixels);             /* the last row stays so: outside every road */
    if (!rom_bytes) return;
    for (unsigned y = 0; y < 512; ++y) {
        const size_t row = ((y & 0xff) * 0x40u + (y >> 8) * 0x8000u) % rom_bytes;
        uint8_t *out = road->pixels + y * 512u;
        for (unsigned x = 0; x < 512; ++x) {
            const unsigned bit = ~x & 7u;
            out[x] = (uint8_t)((rom[row + (x >> 3)] >> bit & 1) | (rom[(row + (x >> 3) + 0x4000u) % rom_bytes] >> bit & 1) << 1);
            if (x >= 256 - 8 && x < 256 && out[x] == 3) out[x] |= 4;         /* the stripe in the middle has a colour of its own */
        }
    }
}

uint16_t sega_road_control_read(sega_road *road)
{
    for (unsigned n = 0; n < SEGA_ROAD_WORDS; ++n) {
        const uint16_t word = road->ram[n];
        road->ram[n] = road->shown[n];
        road->shown[n] = word;
    }
    return 0xffff;
}
void sega_road_control_write(sega_road *road, uint8_t data) { road->control = (uint8_t)(data & road->control_mask); }

void sega_road_background(const sega_road *road, unsigned y, uint16_t *out)
{
    const uint16_t line0 = road->shown[y], line1 = road->shown[0x100 + y];
    const int solid0 = line0 & 0x800, solid1 = line1 & 0x800;
    uint16_t color;
    switch (road->control & 3) {
    case 0: if (!solid0) return; color = line0; break;
    case 1: if (!solid0 && !solid1) return; color = solid0 ? line0 : line1; break;
    case 2: if (!solid0 && !solid1) return; color = solid1 ? line1 : line0; break;
    default: if (!solid1) return; color = line1; break;
    }
    color = (uint16_t)((color & 0x7f) | road->color3);
    for (unsigned x = 0; x < SEGA_ROAD_WIDTH; ++x) out[x] = color;
}

/* Which road is in front, from the two pixels (bit: the pixel of road 1): the PAL of the Out Run board, taken as the X Board's too. */
static const uint8_t front[2][8] = {{0x80, 0x81, 0x81, 0x87, 0, 0, 0, 0x00}, {0x81, 0x81, 0x81, 0x8f, 0, 0, 0, 0x80}};

void sega_road_foreground(const sega_road *road, unsigned y, uint16_t *out)
{
    const uint16_t *ram = road->shown;
    const uint16_t line0 = ram[y], line1 = ram[0x100 + y];
    if ((line0 & 0x800) && (line1 & 0x800)) return;
    const unsigned control = road->control & 3u, direct = road->control & 4u;
    if ((control == 0 && (line0 & 0x800)) || (control == 3 && (line1 & 0x800))) return;
    const unsigned index0 = direct ? y : line0 & 0x1ffu, index1 = direct ? 0x100u + y : line1 & 0x1ffu;
    const uint8_t *outside = road->pixels + 512u * 512u;
    const uint8_t *row0 = line0 & 0x800 ? outside : road->pixels + (line0 >> 1 & 0xffu) * 512u;
    const uint8_t *row1 = line1 & 0x800 ? outside : road->pixels + (0x100u + (line1 >> 1 & 0xffu)) * 512u;
    const uint16_t colors0 = ram[0x600 + index0], colors1 = ram[0x600 + index1];
    const uint16_t base = road->color1;
    uint16_t table[2][8] = {{0}};
    for (unsigned pixel = 0; pixel < 3; ++pixel) {
        table[0][pixel] = (uint16_t)(base ^ (pixel << 1) ^ (colors0 >> pixel & 1));
        table[1][pixel] = (uint16_t)(base ^ (8u | pixel << 1) ^ (colors1 >> (4 + pixel) & 1));
    }
    table[0][3] = (uint16_t)(line0 & 0x200 ? table[0][0] : road->color2 ^ (colors0 >> 8 & 15));
    table[1][3] = (uint16_t)(line1 & 0x200 ? table[1][0] : road->color2 ^ 0x10 ^ (colors1 >> 8 & 15));
    table[0][7] = (uint16_t)(base ^ 0x06 ^ (colors0 >> 3 & 1));
    table[1][7] = (uint16_t)(base ^ 0x0e ^ (colors1 >> 7 & 1));

    unsigned at0 = (unsigned)((int)(ram[0x200 + index0] & 0xfff) - (0x5f8 + road->x_offset)) & 0xfffu;
    unsigned at1 = (unsigned)((int)(ram[0x400 + index1] & 0xfff) - (0x5f8 + road->x_offset)) & 0xfffu;
    for (unsigned x = 0; x < SEGA_ROAD_WIDTH; ++x) {
        const unsigned pixel0 = at0 < 0x200 ? row0[at0] : 3u, pixel1 = at1 < 0x200 ? row1[at1] : 3u;
        const int second = control == 3 || (control && (front[control - 1][pixel0] >> pixel1 & 1));
        out[x] = second ? table[1][pixel1] : table[0][pixel0];
        at0 = (at0 + 1u) & 0xfffu;
        at1 = (at1 + 1u) & 0xfffu;
    }
}
