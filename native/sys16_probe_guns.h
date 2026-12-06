/* license:BSD-3-Clause
 * copyright-holders:Aaron Giles
 * Laser Ghost's three guns: from the place aimed at, 0 to 255 across and from the top, to the two values the cabinet's potentiometers would give. Adapted from
 * MAME's lghost_x1_r, lghost_y1_r, lghost_x2_r and lghost_y2_r (src/mame/sega/segas18.cpp at 61a222977fd29f22ce11fbea3f7c290fd7ced091): lines fitted by hand there,
 * which MAME calls « not perfect yet ». In hundredths; the last line of x3 is a hundredth lower than MAME's, whose doubles round its ties down. Checked
 * on every place against the originals. */
#ifndef SYS16_PROBE_GUNS_H
#define SYS16_PROBE_GUNS_H
#include <stdint.h>

typedef struct { uint8_t from, to; int16_t slope, offset; } sys18_gun_line;      /* hundredths */
static inline uint8_t sys18_gun_fit(const sys18_gun_line *lines, int count, int value)
{
    for (int n = 0; n < count; ++n)
        if (value >= lines[n].from && value <= lines[n].to) return (uint8_t)((value * lines[n].slope + lines[n].offset + 50) / 100);
    return (uint8_t)value;                          /* no correction there */
}
#define SYS18_GUN_FIT(lines, value) sys18_gun_fit(lines, (int)(sizeof (lines) / sizeof *(lines)), value)

static inline void sys18_gun(int player, int x, int y, uint8_t out[2])
{
    static const sys18_gun_line x1[] = {{26, 85, 113, 95}, {86, 140, 110, 400}, {141, 190, 102, 1120}, {191, 240, 76, 6260}};
    static const sys18_gun_line y1_left[] = {{130, 225, 94, 80}}, y1_middle[] = {{100, 225, 89, 600}},
                                y1_right[] = {{30, 55, 78, 1828}, {100, 205, 70, 2800}, {206, 225, 158, -15148}};
    static const sys18_gun_line x3[] = {{17, 34, 100, -1700}, {35, 110, 94, -1408}, {111, 225, 115, -3566}};
    static const sys18_gun_line y3_right[] = {{30, 125, 101, 1182}, {126, 235, 94, 2190}}, y3_left[] = {{40, 145, 82, 3180}, {200, 225, 83, 2995}};
    y = 255 - y;
    out[0] = (uint8_t)x; out[1] = (uint8_t)y;
    if (player == 0) {
        out[0] = SYS18_GUN_FIT(x1, x);
        if (x >= 50 && x <= 99) out[1] = SYS18_GUN_FIT(y1_left, y);
        else if (x >= 100 && x <= 199) out[1] = SYS18_GUN_FIT(y1_middle, y);
        else if (x >= 200 && x <= 249) out[1] = SYS18_GUN_FIT(y1_right, y);
    } else if (player == 2) {
        out[0] = SYS18_GUN_FIT(x3, x);
        if (x >= 128) out[1] = SYS18_GUN_FIT(y3_right, y);
        else if (x >= 17) out[1] = SYS18_GUN_FIT(y3_left, y);
    }
}
#endif
