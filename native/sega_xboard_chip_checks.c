/* Checks of native/segapcm, native/sega_arcade/sega_road and native/sega_arcade/sega_xsprite, built by tools/xboard_chips_selftest.py. Not part of any game.
 * MIT, Retro-Recomp. Expected values are worked out by hand from the registers' description, not copied from a run. */
#include <stdio.h>
#include <string.h>
#include "segapcm.h"
#include "sega_road.h"
#include "sega_xsprite.h"

static int failures;
static void check(int right, const char *what) { if (!right) { printf("FAIL %s\n", what); ++failures; } }
static uint32_t random_state = 2463534242u;
static uint32_t next_random(void) { random_state ^= random_state << 13; random_state ^= random_state >> 17; return random_state ^= random_state << 5; }

static void pcm(void)
{
    static uint8_t rom[0x80000], block[SEGAPCM_STATE_BYTES], again[SEGAPCM_STATE_BYTES];
    static segapcm chip, copy;
    int32_t l, r;
    memset(rom, 0x80, sizeof rom);
    rom[0x31234] = 0x80 + 100; rom[0x31235] = 0x80 - 50;                 /* bank 3 of 64 KiB */
    segapcm_init(&chip, rom, sizeof rom, SEGAPCM_BANK_512, SEGAPCM_MASK_7);
    check(segapcm_read(&chip, 0x86) == 0xff && segapcm_read(&chip, 0x00) == 0xff, "every register is FF at power-on");
    segapcm_generate(&chip, &l, &r); check(!l && !r, "every voice is off at power-on");
    segapcm_write(&chip, 0x2a, 0x7f); segapcm_write(&chip, 0x2b, 0x81);  /* voice 5: left 127, right 1 (bit 7 ignored) */
    segapcm_write(&chip, 0x2e, 0x12); segapcm_write(&chip, 0x2f, 0x80);  /* ends after page 12; half a byte a sample */
    segapcm_write(&chip, 0x2c, 0x34); segapcm_write(&chip, 0x2d, 0x12);  /* loop at 1234 */
    segapcm_write(&chip, 0xac, 0x34); segapcm_write(&chip, 0xad, 0x12);
    segapcm_write(&chip, 0xae, 0x30);                                    /* on, loops, bank 3 */
    segapcm_generate(&chip, &l, &r); check(l == 12700 && r == 100, "a positive sample");
    segapcm_generate(&chip, &l, &r); check(l == 12700 && r == 100, "half a byte later: the same one");
    segapcm_generate(&chip, &l, &r); check(l == -6350 && r == -50, "a negative sample");
    check(segapcm_read(&chip, 0xac) == 0x35 && segapcm_read(&chip, 0xad) == 0x12, "the current address is read back");
    segapcm_write(&chip, 0xac, 0x00); segapcm_write(&chip, 0xad, 0x13);  /* page 13 is past the end */
    segapcm_generate(&chip, &l, &r); check(l == 12700, "past the end: the loop point");
    segapcm_write(&chip, 0xad, 0x13); segapcm_write(&chip, 0xae, 0x32);  /* no loop */
    segapcm_generate(&chip, &l, &r); check(!l && segapcm_read(&chip, 0xae) == 0x33, "past the end without a loop: off");
    segapcm_write(&chip, 0x2a, 0x55); segapcm_write(&chip, 0x28, 0x66); segapcm_write(&chip, 0x87, 0x77);
    check(segapcm_read(&chip, 0x2a) == 0x55 && segapcm_read(&chip, 0x28) == 0x66 && segapcm_read(&chip, 0x87) == 0x77 && segapcm_read(&chip, 0x07) == 0xff, "unused registers keep their byte");

    long different = 0, audible = 0;
    for (unsigned n = 0; n < sizeof rom; ++n) rom[n] = (uint8_t)next_random();
    for (int round = 0; round < 300; ++round) {
        for (int n = 0; n < 60; ++n) { segapcm_write(&chip, (uint8_t)next_random(), (uint8_t)(next_random() & 0xfe)); segapcm_generate(&chip, &l, &r); }
        segapcm_state_get(&chip, block);
        segapcm_init(&copy, rom, sizeof rom, SEGAPCM_BANK_512, SEGAPCM_MASK_7);
        check(segapcm_state_set(&copy, block), "a state is accepted");
        segapcm_state_get(&copy, again); check(!memcmp(block, again, sizeof block), "a loaded state is the saved one");
        for (int n = 0; n < 60; ++n) {
            const uint8_t reg = (uint8_t)next_random(), data = (uint8_t)next_random();
            int32_t l2, r2;
            segapcm_write(&chip, reg, data); segapcm_write(&copy, reg, data);
            segapcm_generate(&chip, &l, &r); segapcm_generate(&copy, &l2, &r2);
            different += l != l2 || r != r2 || segapcm_read(&chip, reg) != segapcm_read(&copy, reg); audible += l != 0;
        }
    }
    check(!different && audible > 1000, "a loaded chip goes on like the saved one");
    block[0] ^= 1; check(!segapcm_state_set(&copy, block), "a damaged state is refused");
}

static void road(void)
{
    static uint8_t rom[0x10000];
    static sega_road chip;
    static uint16_t line[SEGA_ROAD_WIDTH];
    rom[0x05 * 0x40 + 0] = 0x80; rom[0x4000 + 0x05 * 0x40 + 0] = 0x40;       /* row 5 of road 0: pixels 1, 2, 0, 0... */
    rom[0x05 * 0x40 + 31] = 0xff; rom[0x4000 + 0x05 * 0x40 + 31] = 0xff;     /* the stripe: pixels 248 to 255 are 3 */
    chip.color1 = 0x1700; chip.color2 = 0x1720; chip.color3 = 0x1780; chip.x_offset = -166; chip.control_mask = 7;
    sega_road_init(&chip, rom, sizeof rom);
    check(chip.pixels[5 * 512] == 1 && chip.pixels[5 * 512 + 1] == 2 && chip.pixels[5 * 512 + 250] == 7 && chip.pixels[512 * 512 + 9] == 3, "the ROM is unpacked, the stripe marked");
    chip.ram[20] = 5 << 1;                                                   /* line 20: row 5, tables at 10 */
    chip.ram[0x200 + 10] = 0x5f8 - 166 + 0;                                  /* pixel 0 of the row on column 0 */
    chip.ram[0x600 + 10] = 0x0302;                                           /* sides 3, pixel 1 has the other colour */
    chip.ram[0x100 + 20] = 0x0800 | 0x45;                                    /* road 1: a solid line */
    chip.ram[21] = 0x0800 | 0x12; chip.ram[0x100 + 21] = 0x0800 | 0x45;
    memset(line, 0xee, sizeof line);
    sega_road_background(&chip, 20, line); check(line[0] == 0xeeee, "nothing is shown before the exchange");
    check(sega_road_control_read(&chip) == 0xffff && chip.shown[20] == 10 && !chip.ram[20], "a read exchanges the RAMs");
    sega_road_control_write(&chip, 0xf8); check(!chip.control, "three control bits");
    sega_road_background(&chip, 21, line); check(line[0] == 0x1792 && line[319] == 0x1792, "a solid line of road 0");
    sega_road_control_write(&chip, 3); sega_road_background(&chip, 21, line); check(line[7] == 0x17c5, "a solid line of road 1");
    memset(line, 0xee, sizeof line);
    sega_road_foreground(&chip, 21, line); check(line[0] == 0xeeee, "two solid lines: no road");
    sega_road_control_write(&chip, 0); sega_road_foreground(&chip, 20, line);
    check(line[0] == 0x1703 && line[1] == 0x1704 && line[2] == 0x1700 && line[250] == 0x1706, "pixels 1, 2, 0 and the stripe");
    sega_road_control_write(&chip, 4);                                       /* direct: the tables are read at the line's own number */
    sega_road_foreground(&chip, 20, line); check(line[0] == 0x1720, "direct mode: scroll 0 is outside the road, and the sides have colour 0");
    check(line[300] == 0x1720, "the sides are everywhere outside");
}

static uint32_t pixels_of(const char *text) { uint32_t value = 0; for (int n = 0; n < 8; ++n) value = value << 4 | (uint32_t)(text[n] >= 'a' ? text[n] - 'a' + 10 : text[n] - '0'); return value; }
static void sprites(void)
{
    static uint8_t rom[0x40000];
    static sega_xsprite chip;
    static uint16_t out[224 * SEGA_XSPRITE_WIDTH];
    const uint32_t word = pixels_of("123456f7");                             /* the last pixel but one is 15: the row ends with this group */
    for (int n = 0; n < 4; ++n) rom[0x100 * 4 + n] = (uint8_t)(word >> (8 * n));
    chip.rom = rom; chip.rom_bytes = sizeof rom;
    sega_xsprite_init(&chip);
    uint16_t *s = chip.ram;
    s[0] = 0x100 + 50;                                                       /* top line 50 */
    s[1] = 0x100; s[2] = 190 + 10;                                           /* pitch 0, column 10 */
    s[3] = 0x2000 | 0x200;                                                   /* priority 2, full size */
    s[4] = 0x8000 | 0x4000 | 0x2000 | 0x200;                                 /* downwards, forward, left to right, full size */
    s[5] = 1; s[6] = 0x34;                                                   /* two lines, palette 34 */
    s[8] = 0x8000;
    memset(out, 0xff, sizeof out);
    sega_xsprite_exchange(&chip);
    check(chip.ram[0] == 0xffff && chip.shown[1] == 0x100, "a write to the trigger exchanges the lists");
    sega_xsprite_draw(&chip, 0, 223, out);
    const uint16_t *row = out + 50 * SEGA_XSPRITE_WIDTH;
    check(row[9] == 0xffff && row[10] == 0x2341 && row[11] == 0x2342 && row[15] == 0x2346 && row[16] == 0xffff && row[17] == 0x2347 && row[18] == 0xffff, "eight pixels, 15 transparent");
    check(row[SEGA_XSPRITE_WIDTH + 10] == 0x2341 && row[2 * SEGA_XSPRITE_WIDTH + 10] == 0xffff && row[10 - SEGA_XSPRITE_WIDTH] == 0xffff, "two lines");
    check(chip.shown[7] == 0x101, "the current address is left in the list");
    chip.shown[4] = 0x8000 | 0x2000 | 0x100;                                 /* read backwards, twice as wide */
    memset(out, 0xff, sizeof out);
    sega_xsprite_draw(&chip, 50, 50, out);
    /* backwards the group is 7 f 6 5 4 3 2 1: its last pixel but one is 2, so the next group (zeros) follows down the ROM until the edge */
    check(row[10] == 0x2347 && row[11] == 0x2347 && row[12] == 0xffff && row[14] == 0x2346 && row[25] == 0x2341 && row[26] == 0xffff, "backwards and doubled");
    check(row[SEGA_XSPRITE_WIDTH + 10] == 0xffff, "only the lines asked for");
    chip.shown[0] |= 0x1000; chip.shown[7] = 0; memset(out, 0xff, sizeof out);
    sega_xsprite_draw(&chip, 0, 223, out);
    check(row[10] == 0xffff && chip.shown[7] == 0x100, "a hidden sprite draws nothing and gets its address");
}

int main(void)
{
    pcm(); road(); sprites();
    puts(failures ? "FAIL" : "PASS");
    return failures ? 1 : 0;
}
