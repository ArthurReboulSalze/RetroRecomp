/* Checks of native/sega_arcade/sega_ysprite, built by tools/yboard_chips_selftest.py. Not part of any game. MIT, Retro-Recomp.
 * Expected values are worked out by hand from the description of the sprite list and of the rotation, not copied from a run. */
#include <stdio.h>
#include <string.h>
#include "sega_ysprite.h"

static int failures;
static void check(int right, const char *what) { if (!right) { printf("FAIL %s\n", what); ++failures; } }
static uint8_t rom[2 * 0x80000];
static sega_ysprite chip;

/* One sprite of the list: table 100h, at (x, y) of the plane, bank 1, address 10h. */
static void sprite(unsigned n, unsigned next, int x, int y, unsigned height, unsigned flags, unsigned zoom, unsigned attributes, unsigned address)
{
    uint16_t *data = chip.ram + 8 * n;
    data[0] = 0x100; data[1] = (uint16_t)((0x600 + x) & 0xfff); data[2] = (uint16_t)(0x1000 | ((0x600 + y) & 0xfff)); data[3] = (uint16_t)address;
    data[4] = (uint16_t)height; data[5] = (uint16_t)(flags | zoom); data[6] = (uint16_t)(attributes | 1); data[7] = (uint16_t)next;
}
static void limits(int first, int last, unsigned minimum, unsigned maximum)
{
    for (int y = first; y <= last; y += 2) { chip.shown[y] = (uint16_t)minimum; chip.shown[y | 1] = (uint16_t)maximum; }
}
static void start(void)
{
    chip.rom = rom; chip.rom_bytes = sizeof rom;
    sega_ysprite_init(&chip);
    chip.ram[8 * 0] = 0x8000;
    for (unsigned pen = 0; pen < 16; ++pen) chip.ram[0x1000 + pen] = (uint16_t)(0x20 + pen);      /* the table: pen n is colour 20h + n */
    chip.ram[0x1000] = 0x1fe;                                     /* pen 0 shows nothing */
    limits(0, 511, 0x600, 0x7ff);
}
enum { DOWN = 0x4000, NORMAL = 0x2000, RIGHT = 0x1000 };

int main(void)
{
    /* Bank 1, address 10h: pens 0 1 2 ... 15; 11h: sixteen 3; the pitch of 1 makes it the next line. */
    for (int n = 0; n < 8; ++n) { rom[0x80000 + 8 * 0x10 + n] = (uint8_t)(((2 * n) << 4) | (2 * n + 1)); rom[0x80000 + 8 * 0x11 + n] = 0x33; rom[0x80000 + 8 * 0x12 + n] = 0xff; }

    start();
    sprite(0, 1, 100, 50, 1, DOWN | NORMAL | RIGHT, 0x200, 0x5800, 0x10);
    chip.ram[8] = 0x8000;
    sega_ysprite_draw(&chip);
    check(chip.plane[50][100] == SEGA_YSPRITE_NONE, "a colour from 1FE up is not drawn");
    check(chip.plane[50][101] == (0xb000 | 0x21) && chip.plane[50][115] == (0xb000 | 0x2f), "a line of sixteen pens, its colour and priority");
    check(chip.plane[50][116] == SEGA_YSPRITE_NONE && chip.plane[51][101] == SEGA_YSPRITE_NONE, "pen 15 at the end of a group ends the line; one line high");

    start();
    sprite(0, 1, 100, 50, 1, DOWN | NORMAL, 0x200, 0, 0x10);      /* to the left */
    chip.ram[8] = 0x8000;
    sega_ysprite_draw(&chip);
    check(chip.plane[50][99] == 0x21 && chip.plane[50][85] == 0x2f, "drawn to the left");

    start();
    limits(0, 511, 0x600, 0x600 + 120);                           /* the line of 3 and F never ends in pen 15 at 11h: the limit does */
    sprite(0, 1, 100, 50, 2, DOWN | RIGHT, 0x200, 0, 0x10);       /* read backwards: pen 15 first, pen 0 last, then address 0Fh, all 0 */
    chip.ram[8] = 0x8000;
    sega_ysprite_draw(&chip);
    check(chip.plane[50][100] == 0x2f && chip.plane[50][114] == 0x21 && chip.plane[50][115] == SEGA_YSPRITE_NONE, "read backwards");
    check(chip.plane[51][100] == 0x23 && chip.plane[51][115] == 0x23 && chip.plane[51][116] == 0x2f && chip.plane[51][120] == 0x20 + 11, "the second line, then the groups before it");
    check(chip.plane[51][121] == SEGA_YSPRITE_NONE, "cut at the right limit");

    start();
    sprite(0, 1, 100, 50, 4, DOWN | NORMAL | RIGHT, 0x100, 0, 0x10);      /* twice as large */
    chip.ram[8] = 0x8000;
    sega_ysprite_draw(&chip);
    check(chip.plane[50][102] == 0x21 && chip.plane[50][103] == 0x21 && chip.plane[50][104] == 0x22, "zoom 100: each pen twice");
    check(chip.plane[51][102] == 0x21 && chip.plane[52][100] == 0x23, "and each line twice");

    start();
    sprite(0, 1, 100, 50, 2, NORMAL | RIGHT, 0x400, 0, 0x11);             /* upwards, half the size, pitch 1: the second line skips one */
    chip.ram[8] = 0x8000;
    sega_ysprite_draw(&chip);
    check(chip.plane[50][100] == 0x23 && chip.plane[49][100] == SEGA_YSPRITE_NONE && chip.plane[51][100] == SEGA_YSPRITE_NONE, "upwards; address 13h is empty");

    start();
    limits(50, 51, 0x8000, 0x7ff);
    sprite(0, 1, 100, 52, 4, NORMAL | RIGHT, 0x200, 0, 0x11);
    chip.ram[8] = 0x8000;
    sega_ysprite_draw(&chip);
    check(chip.plane[52][100] == 0x23 && chip.plane[51][100] == SEGA_YSPRITE_NONE && chip.plane[49][100] == SEGA_YSPRITE_NONE, "a line marked as above the screen ends a sprite that goes up");

    start();
    sprite(0, 5, 10, 10, 1, DOWN | NORMAL | RIGHT, 0x200, 0, 0x11); sprite(5, 0, 10, 12, 1, DOWN | NORMAL | RIGHT, 0x200, 0, 0x11);
    sega_ysprite_draw(&chip);
    check(chip.plane[10][10] == 0x23 && chip.plane[12][10] == 0x23, "the list follows its links and stops where it was");
    chip.ram[0] |= 0x4000;
    sega_ysprite_draw(&chip);
    check(chip.plane[10][10] == SEGA_YSPRITE_NONE && chip.plane[12][10] == 0x23, "a hidden sprite is passed over");

    /* The rotation: the identity (one pixel is 4000h), moved so that the screen's (0, 0) is the plane's (30, 40): 27 pixels are added by the chip. */
    uint16_t numbers[320]; uint8_t priority[320];
    start();
    memset(chip.plane, 0xff, sizeof chip.plane);
    chip.plane[43][35] = 0xa000 | 5 << 9 | 0x123;
    uint16_t *control = chip.rotate + 0x3f0;
    const uint32_t values[6] = {3u << 14, 40u << 14, 1u << 14, 1u << 14, 0, 0};
    for (int n = 0; n < 6; ++n) { control[2 * n] = (uint16_t)(values[n] >> 16); control[2 * n + 1] = (uint16_t)values[n]; }
    sega_ysprite_exchange(&chip);
    sega_ysprite_rotated_line(&chip, 3, 320, numbers, priority);
    check(numbers[5] == (0x1000 | 0x123 | (0xaa00 >> 6 & 0x200) | (0xaa00 >> 3 & 0xc00)) && priority[5] == (0xaa | 1), "a pixel of the plane: its number and its priority");
    check(numbers[4] == 43 && priority[4] == 0xff, "elsewhere, the line of the plane");
    sega_ysprite_exchange(&chip);
    check(chip.rotate[0x3f0 + 3] == (uint16_t)(40u << 14), "a second exchange gives the first RAM back");

    puts(failures ? "FAILED" : "PASS");
    return failures != 0;
}
