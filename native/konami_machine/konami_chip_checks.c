/* Checks of the Konami tile, sprite and sample chips on authored data (tools/konami_chips_selftest.py). MIT, Retro-Recomp. */
#include "k007232.h"
#include "k051960.h"
#include "er5911.h"
#include "k052109.h"
#include "k053245.h"
#include "k053247.h"
#include "k053260.h"
#include "k054000.h"
#include "k054539.h"
#include <stdio.h>
#include <string.h>

static int passed, failed;
static void check(int ok, const char *what) { if (ok) passed++; else { failed++; printf("FAILED: %s\n", what); } }

/* ------------------------------------------------------------------ 052109 */

enum { COLOR = 2 * 16 };
static uint8_t tile_rom[1024 * 32];
static void plain_tile(void *board, int layer, unsigned bank, k052109_tile *tile)
{
    (void)board; (void)layer; (void)bank;
    tile->flip_x = tile->color & 1;
    tile->color = 2;
}

/* Tile 1: the pen of a pixel is its column plus 1 on rows 0 to 3, and 0 on rows 4 to 7. */
static void make_tiles(void)
{
    for (int y = 0; y < 4; y++)
        for (int x = 0; x < 8; x++)
            for (int plane = 0; plane < 4; plane++) tile_rom[32 + y * 4 + plane] |= (uint8_t)(((x + 1) >> plane & 1) << (7 - x));
}

static void tiles(void)
{
    static k052109 chip;
    uint16_t line[320];
    make_tiles();
    check(!k052109_init(&chip, tile_rom, 1000, plain_tile, NULL), "a tile ROM that is not a power of two is refused");
    check(k052109_init(&chip, tile_rom, sizeof tile_rom, plain_tile, NULL), "tile chip");
    k052109_reset(&chip);
    k052109_write(&chip, 0x2000 + 2 * 64 + 12, 1);                   /* fixed layer, row 2, column 12: screen column 0 */
    k052109_line(&chip, 0, 16, 0, 320, 320, line);
    check(line[0] == COLOR + 1 && line[7] == COLOR + 8, "a tile of the fixed layer");
    check(line[8] == (COLOR | K052109_CLEAR), "pen 0 is clear");
    k052109_line(&chip, 0, 20, 0, 320, 320, line);
    check((line[0] & K052109_CLEAR) != 0, "the second half of the tile is empty");

    k052109_write(&chip, 0x2800, 1);                                 /* layer A, row 0, column 0 of the map */
    k052109_vblank(&chip, 0);
    const int scroll = 512 - 90 - 10;                                /* brings it to screen column 10 */
    k052109_write(&chip, 0x1a00, (uint8_t)scroll); k052109_write(&chip, 0x1a01, (uint8_t)(scroll >> 8));
    k052109_line(&chip, 1, 0, 0, 320, 320, line);
    check((line[10] & K052109_CLEAR) != 0, "a scroll written now waits for the end of VBLANK");
    k052109_vblank(&chip, 0);
    k052109_line(&chip, 1, 0, 0, 320, 320, line);
    check(line[10] == COLOR + 1 && line[17] == COLOR + 8 && (line[9] & K052109_CLEAR), "a scrolled tile");
    k052109_line(&chip, 1, 3, 0, 320, 320, line);
    check(line[10] == COLOR + 1, "without line scroll every line takes the first one");
    k052109_write(&chip, 0x1c80, 3);                                 /* layer A scrolls line by line */
    k052109_vblank(&chip, 0);
    k052109_line(&chip, 1, 0, 0, 320, 320, line);
    check(line[10] == COLOR + 1, "line 0 with line scroll");
    k052109_line(&chip, 1, 3, 0, 320, 320, line);
    check((line[10] & K052109_CLEAR) != 0, "line 3 with its own scroll");
    k052109_write(&chip, 0x1c80, 0); k052109_write(&chip, 0x180c, 252);
    k052109_vblank(&chip, 0);
    k052109_line(&chip, 1, 4, 0, 320, 320, line);
    check(line[10] == COLOR + 1, "the vertical scroll");
    k052109_write(&chip, 0x180c, 0); k052109_vblank(&chip, 0);
    k052109_write(&chip, 0x0800, 1);                                 /* the wiring asks for a flip */
    k052109_line(&chip, 1, 0, 0, 320, 320, line);
    check(line[10] == COLOR + 1, "a flip the chip does not allow");
    k052109_write(&chip, 0x1e80, 2);
    k052109_line(&chip, 1, 0, 0, 320, 320, line);
    check(line[10] == COLOR + 8 && line[17] == COLOR + 1, "a flipped tile");
    k052109_write(&chip, 0x1e80, 1); k052109_write(&chip, 0x0800, 0);
    k052109_line(&chip, 0, 255 - 16, 0, 320, 320, line);
    check(line[319] == COLOR + 1 && line[312] == COLOR + 8, "the whole screen flipped");

    check(k052109_read(&chip, 0x2800) == 1, "the RAM reads back");
    k052109_set_rmrd(&chip, 1);
    check(k052109_read(&chip, 32) == tile_rom[32] && tile_rom[32] != 0, "the tile ROM through the chip");
    k052109_set_rmrd(&chip, 0);
    k052109_write(&chip, 0x1d00, 4); k052109_vblank(&chip, 1);
    check(chip.irq == 1, "the VBLANK interrupt");
    k052109_write(&chip, 0x1d00, 0);
    check(chip.irq == 0, "its acknowledge");
    k052109_free(&chip);
}

/* ------------------------------------------------------------------ 051960 */

enum { WIDTH = 320, HEIGHT = 224, TOP = 16, PALETTE = 1024, BACK = 7 };
static uint8_t sprite_rom[64 * 128];
static uint16_t picture[WIDTH * HEIGHT];
static void plain_sprite(void *board, k051960_sprite *sprite) { (void)board; sprite->color &= 15; }

static void fill_cell(int cell, int pen)                             /* one pen everywhere */
{
    for (int i = 0; i < 128; i++) sprite_rom[cell * 128 + i] = pen >> (i & 3) & 1 ? 0xff : 0;
}

static void sprite(k051960 *chip, int slot, int priority, int size, int code, int attribute, int x, int y, int zoom)
{
    const int oy = 256 - y;
    const uint8_t bytes[8] = {(uint8_t)(0x80 | priority), (uint8_t)(size << 5 | code >> 8), (uint8_t)code, (uint8_t)attribute,
                              (uint8_t)(zoom << 2 | (oy >> 8 & 1)), (uint8_t)oy, (uint8_t)(zoom << 2 | ((x + 96) >> 8 & 1)), (uint8_t)(x + 96)};
    for (int i = 0; i < 8; i++) k051960_ram_write(chip, (unsigned)(slot * 8 + i), bytes[i]);
}

static int count(uint16_t value) { int n = 0; for (int i = 0; i < WIDTH * HEIGHT; i++) n += picture[i] == value; return n; }
static uint16_t at(int x, int y) { return picture[(y - TOP) * WIDTH + x]; }

static void draw(k051960 *chip, uint64_t ticks)
{
    const sprite_target target = {picture, NULL, WIDTH, 0, WIDTH - 1, TOP, TOP + HEIGHT - 1, PALETTE, 1, TOP};
    k051960_vblank(chip, ticks);
    for (int i = 0; i < WIDTH * HEIGHT; i++) picture[i] = BACK;
    k051960_draw(chip, &target);
}

static void sprites(void)
{
    static k051960 chip;
    const uint16_t first = 3 * 16 + 5, second = 4 * 16 + 9;
    const uint64_t busy = 4 * (32 + 127 * 18);
    fill_cell(1, 5); fill_cell(2, 9); fill_cell(3, 15);
    for (int cell = 8; cell < 12; cell++) fill_cell(cell, cell - 7);
    check(k051960_init(&chip, sprite_rom, sizeof sprite_rom, 1, plain_sprite, NULL), "sprite chip");
    k051960_reset(&chip);
    sprite(&chip, 0, 10, 0, 1, 3, 40, 50, 0);
    draw(&chip, 1000);
    check(count(first) == 256, "a 16x16 sprite");
    check(at(40, 50) == first && at(39, 50) == BACK && at(40, 49) == BACK && at(55, 65) == first && at(55, 66) == BACK, "its place");
    check(k051937_read(&chip, 0, 1000 + busy - 1) == 1 && k051937_read(&chip, 0, 1000 + busy) == 0, "the busy time of one sprite");
    sprite(&chip, 1, 11, 0, 2, 4, 48, 50, 0);
    draw(&chip, 0);
    check(count(second) == 256 && count(first) == 128, "the higher code covers the lower one");
    sprite(&chip, 1, 9, 0, 2, 4, 48, 50, 0);
    draw(&chip, 0);
    check(count(second) == 128 && count(first) == 256, "and the other way round");
    sprite(&chip, 1, 11, 0, 3, 0x84, 48, 50, 0);
    draw(&chip, 0);
    check(count((uint16_t)(first + PALETTE)) == 128 && count(BACK + PALETTE) == 128, "a shadow darkens what it covers");
    k051937_write(&chip, 1, 4);
    draw(&chip, 0);
    check(count(4 * 16 + 15) == 256, "the shadows switched off");
    k051937_write(&chip, 1, 0);
    for (unsigned i = 8; i < 16; i++) k051960_ram_write(&chip, i, 0);
    sprite(&chip, 0, 10, 3, 8, 3, 40, 50, 0);
    draw(&chip, 0);
    check(at(40, 50) == 49 && at(56, 50) == 50 && at(40, 66) == 51 && at(56, 66) == 52, "the cells of a 32x32 sprite");
    k051960_ram_write(&chip, 6, (uint8_t)(chip.ram[6] | 2));
    draw(&chip, 0);
    check(at(40, 50) == 50 && at(56, 50) == 49, "the same one flipped");
    sprite(&chip, 0, 10, 0, 1, 3, 40, 50, 32);
    draw(&chip, 0);
    check(count(first) > 0 && count(first) < 256, "a reduced sprite");
    sprite(&chip, 0, 10, 0, 1, 3, 312, 50, 0);
    draw(&chip, 0);
    check(count(first) == 128, "the right edge cuts");
    k051937_write(&chip, 0, 0x10);
    sprite(&chip, 0, 10, 0, 1, 3, 0, 50, 0);
    draw(&chip, 0);
    check(at(319, 50) == first && at(0, 50) == BACK, "with the processing off the old copy stays");
    k051937_write(&chip, 0, 0x20);
    k051960_ram_read(&chip, 0x80);                                   /* row 0 of cell 1 */
    check(k051937_read(&chip, 4, 0) == sprite_rom[128] && sprite_rom[128] != 0, "the sprite ROM through the chip");
    k051960_free(&chip);
}

/* ------------------------------------------------------------------ 007232 */

static void samples(void)
{
    static uint8_t rom[0x20000];
    k007232 chip;
    int32_t a, b, loudest = 0, other = 0;
    int sounding = 0;
    memset(rom, 0x40, sizeof rom);
    memset(rom + 0x100, 0x7f, 16); rom[0x110] = 0xc0;                /* 16 loud samples, then the end mark */
    k007232_init(&chip, rom, sizeof rom);
    k007232_sample(&chip, &a, &b);
    check(a == 0 && b == 0, "silence before a key-on");
    check(k007232_write(&chip, 12, 0x5a) == 1 && k007232_write(&chip, 13, 0) == 0, "the external port belongs to the board");
    k007232_set_volume(&chip, 0, 100, 0);
    k007232_write(&chip, 0, 0); k007232_write(&chip, 1, 8);          /* step 0x800: one byte every 64 samples */
    k007232_write(&chip, 2, 0); k007232_write(&chip, 3, 1); k007232_write(&chip, 4, 0);
    k007232_write(&chip, 5, 0);
    for (int i = 0; i < 4000; i++) {
        k007232_sample(&chip, &a, &b);
        sounding += a != 0; other |= b;
        if (a > loudest) loudest = a;
    }
    check(loudest == 63 * 100 * 2 && other == 0, "the level and the volume of each output");
    check(sounding >= 15 * 64 && sounding <= 17 * 64, "the pitch");
    check(!chip.voice[0].playing, "a sample ends at its mark");
    k007232_write(&chip, 13, 1);
    k007232_read(&chip, 5);
    for (int i = 0; i < 4000; i++) k007232_sample(&chip, &a, &b);
    check(chip.voice[0].playing && a == loudest, "a looped one does not");
}

/* ------------------------------------------------------------------ the priority bitmap, 053245 */

static uint8_t order[WIDTH * HEIGHT];
static void wired(void *board, k053245_sprite *s) { (void)board; s->priority = s->color & 0x20 ? 0xf0 : 0; s->color &= 15; }
static void object(k053245 *chip, int slot, int code, int size, int cell, int color, int x, int y, int zoom)
{
    uint16_t *s = chip->ram + 8 * slot;
    s[0] = (uint16_t)(0x8000 | 0x4000 | size << 8 | code); s[1] = (uint16_t)cell; s[2] = (uint16_t)(-y - 7); s[3] = (uint16_t)(x + 96 - 0x5d);
    s[4] = s[5] = (uint16_t)zoom; s[6] = (uint16_t)color;
}
static void draw_objects(k053245 *chip, int layers, int group)
{
    const sprite_target target = {picture, order, WIDTH, 0, WIDTH - 1, TOP, TOP + HEIGHT - 1, PALETTE, group, TOP};
    for (int i = 0; i < WIDTH * HEIGHT; i++) { picture[i] = BACK; order[i] = (uint8_t)layers; }
    k053244_write(chip, 6, 0);
    k053245_draw(chip, &target, group == 2);
}
static void objects(void)
{
    static k053245 chip;
    const uint16_t first = 3 * 16 + 5, second = 4 * 16 + 9;
    check(k053245_init(&chip, sprite_rom, sizeof sprite_rom, wired, NULL), "object chip");
    k053245_reset(&chip);
    object(&chip, 0, 10, 0, 1, 3, 100, 100, 0x40);
    draw_objects(&chip, 1, 1);
    check(count(first) == 256 && at(92, 92) == first && at(91, 92) == BACK && at(107, 107) == first && at(108, 107) == BACK, "an object, placed by its centre");
    object(&chip, 1, 11, 0, 4, 4, 108, 100, 0x40);                  /* code 4 is cell 2: the chip orders its cells by quarters */
    draw_objects(&chip, 1, 1);
    check(count(second) == 256 && count(first) == 128, "the higher code is in front");
    object(&chip, 1, 11, 0, 4, 0x24, 108, 100, 0x40);
    draw_objects(&chip, 4, 1);
    check(count(second) == 0 && count(first) == 128, "behind a layer it hides, and still hides the objects after it");
    object(&chip, 1, 11, 0, 5, 0x84, 108, 100, 0x40);
    draw_objects(&chip, 1, 1);
    check(count(first) == 256 && count(BACK + PALETTE) == 128, "a shadow in front: what is drawn after it is not darkened");
    draw_objects(&chip, 1, 2);
    check(count((uint16_t)(first + 2 * PALETTE)) == 128 && count(first) == 128 && count(BACK + 2 * PALETTE) == 128, "the highlight mode colours it");
    chip.ram[8] = 0;
    object(&chip, 0, 10, 0, 1, 3, 100, 100, 0x20);
    draw_objects(&chip, 1, 1);
    check(count(first) == 1024, "twice the size");
    object(&chip, 0, 10, 5, 0, 3, 100, 100, 0x40);
    draw_objects(&chip, 1, 1);
    const uint16_t left = at(90, 90), right = at(110, 90);
    chip.ram[0] |= 0x1000;
    draw_objects(&chip, 1, 1);
    check(left != right && at(90, 90) == right && at(110, 90) == left, "a 32x32 object, flipped");
    k053244_read(&chip, 7);
    const sprite_target target = {picture, order, WIDTH, 0, WIDTH - 1, TOP, TOP + HEIGHT - 1, PALETTE, 1, TOP};
    for (int i = 0; i < WIDTH * HEIGHT; i++) picture[i] = BACK;
    k053245_draw(&chip, &target, 0);
    check(count(BACK) == WIDTH * HEIGHT, "a read of register 7 empties the buffer");
    k053245_free(&chip);
}

/* ------------------------------------------------------------------ 053260, 054000, ER5911 */

static void pcm(void)
{
    static uint8_t rom[0x10000];
    k053260 chip;
    int32_t out[2];
    memset(rom, 100, sizeof rom);
    k053260_init(&chip, rom, sizeof rom);
    k053260_main_write(&chip, 0, 0x12); k053260_write(&chip, 2, 0x34);
    check(k053260_read(&chip, 0) == 0x12 && k053260_main_read(&chip, 0) == 0x34, "a byte each way");
    k053260_write(&chip, 0x2f, 2); k053260_write(&chip, 0x08, 0); k053260_write(&chip, 0x09, 0x0f); k053260_write(&chip, 0x0a, 4); k053260_write(&chip, 0x0f, 127);
    k053260_write(&chip, 0x2c, 1); k053260_write(&chip, 0x28, 1);
    k053260_sample(&chip, out);
    check(out[0] == 100 * 127 * 127 >> 6 && out[1] == 0 && k053260_read(&chip, 0x29) == 1, "a voice, its volume and its pan");
    for (int i = 0; i < 200; i++) k053260_sample(&chip, out);
    check(out[0] == 0 && k053260_read(&chip, 0x29) == 0, "it ends with its length");
    k053260_write(&chip, 0x2a, 1); k053260_write(&chip, 0x28, 0); k053260_write(&chip, 0x28, 1);
    for (int i = 0; i < 200; i++) k053260_sample(&chip, out);
    check(k053260_read(&chip, 0x29) == 1, "a looped one does not");
    k053260_write(&chip, 0x2a, 0x10);                               /* four bits: 1 is +1, 15 is -1 */
    memset(rom, 0x11, sizeof rom);
    k053260_write(&chip, 0x28, 0); k053260_write(&chip, 0x28, 1);
    k053260_sample(&chip, out);
    check(out[0] == 1 * 127 * 127 >> 6, "a step of the four-bit form");
    k053260_write(&chip, 0x2f, 1);
    rom[0] = 0x55; k053260_write(&chip, 0x28, 0);
    check(k053260_read(&chip, 0x2e) == 0x55 && k053260_read(&chip, 0x2e) == 0x11, "the sample ROM read by the processor");
}

static void hits(void)
{
    k054000 chip;
    k054000_reset(&chip);
    check(k054000_read(&chip, 0x18) == 0 && k054000_read(&chip, 0x17) == 0, "two rectangles at the same place touch");
    k054000_write(&chip, 0x03, 2);
    check(k054000_read(&chip, 0x18) == 0, "and at the sum of their half sizes");
    k054000_write(&chip, 0x03, 3);
    check(k054000_read(&chip, 0x18) == 1, "not one further");
    k054000_write(&chip, 0x04, 0xff);
    check(k054000_read(&chip, 0x18) == 0, "the correction is signed");
    k054000_write(&chip, 0x0b, 9);
    check(k054000_read(&chip, 0x18) == 1, "the other axis counts too");
}

static uint64_t tick;
static void bit(er5911 *chip, int di) { er5911_write(chip, 2u | (unsigned)di, ++tick); er5911_write(chip, 6u | (unsigned)di, ++tick); er5911_write(chip, 2u | (unsigned)di, ++tick); }
static void command(er5911 *chip, unsigned value, int bits)
{
    er5911_write(chip, 0, ++tick); er5911_write(chip, 2, ++tick);
    bit(chip, 1);
    while (bits--) bit(chip, value >> bits & 1);
}
static unsigned byte_read(er5911 *chip, unsigned address)
{
    unsigned value = 0;
    command(chip, 2u << 9 | address, 11);
    if (er5911_read(chip, tick) & 1) return 0x100;                  /* the bit before the first one is 0 */
    for (int n = 0; n < 8; n++) { bit(chip, 0); value = value << 1 | (er5911_read(chip, tick) & 1); }
    return value;
}
static void byte_write(er5911 *chip, unsigned address, unsigned value) { command(chip, 1u << 9 | address, 11); for (int n = 8; n--;) bit(chip, value >> n & 1); }
static void eeprom(void)
{
    static er5911 chip;
    memset(chip.data, 0xff, sizeof chip.data);
    chip.data[5] = 0xa6;
    er5911_reset(&chip, 16000);
    check(byte_read(&chip, 5) == 0xa6 && byte_read(&chip, 6) == 0xff, "the EEPROM reads");
    byte_write(&chip, 5, 0x31);
    check(chip.data[5] == 0xa6, "a locked chip takes no write");
    command(&chip, 3u << 7, 11);
    byte_write(&chip, 5, 0x31);
    check(chip.data[5] == 0x31 && !(er5911_read(&chip, tick) & 2) && (er5911_read(&chip, tick + 28000) & 2), "an unlocked one does, and is busy for 1.75 ms");
    command(&chip, 0, 11);
    tick += 40000;
    check(byte_read(&chip, 5) == 0x31, "the new byte");
    command(&chip, 2u << 7, 11);
    check(chip.data[5] == 0xff && !(er5911_read(&chip, tick + 100000) & 2) && (er5911_read(&chip, tick + 128000) & 2), "an erase of everything, 8 ms");
    er5911_reset(&chip, 16000);
    check(chip.locked == 1, "a reset keeps the contents and locks");
}

/* ------------------------------------------------------------------ 053247, 054539 */

static void wired247(void *board, k053247_sprite *s) { (void)board; s->priority = s->color & 0x20 ? 0xf0 : 0; s->color &= 15; }
static void place247(k053247 *chip, int slot, int depth, int size, int cell, int color, int x, int y, int zoom)
{
    uint16_t *s = chip->ram + 8 * slot;
    s[0] = (uint16_t)(0x8000 | 0x4000 | size << 8 | depth); s[1] = (uint16_t)cell; s[2] = (uint16_t)(-y & 0x3ff); s[3] = (uint16_t)x; s[4] = (uint16_t)zoom; s[6] = (uint16_t)color;
}
static void draw247(k053247 *chip, int layers)
{
    const sprite_target target = {picture, order, WIDTH, 0, WIDTH - 1, TOP, TOP + HEIGHT - 1, PALETTE, 1, TOP};
    for (int i = 0; i < WIDTH * HEIGHT; i++) { picture[i] = BACK; order[i] = (uint8_t)layers; }
    k053247_draw(chip, &target);
}
static void sprites247(void)
{
    static k053247 chip;
    static uint8_t rom[64 * 128];
    const uint16_t first = 3 * 16 + 5, second = 4 * 16 + 9;
    for (int cell = 0; cell < 64; cell++) memset(rom + cell * 128, cell == 1 ? 0x99 : cell == 2 ? 0xff : 0x55, 128);      /* a pen everywhere: 5, 9 in cell 1, 15 in cell 2 */
    rom[3 * 128] = 0x12; rom[3 * 128 + 1] = 0x34;
    check(!k053247_init(&chip, rom, 1000, 0, 0, wired247, NULL), "a sprite ROM that is not a power of two is refused");
    check(k053247_init(&chip, rom, sizeof rom, 0, 0, wired247, NULL), "053247");
    check(chip.pixels[3 * 256] == 3 && chip.pixels[3 * 256 + 1] == 4 && chip.pixels[3 * 256 + 2] == 1 && chip.pixels[3 * 256 + 3] == 2, "the order of the pixels of a word");
    k053247_reset(&chip);
    place247(&chip, 0, 10, 0, 0, 3, 100, 100, 0x40);
    draw247(&chip, 1);
    check(count(first) == 256 && at(92, 92) == first && at(91, 92) == BACK && at(107, 107) == first && at(108, 107) == BACK, "a sprite, placed by its centre");
    place247(&chip, 1, 9, 0, 1, 4, 108, 100, 0x40);
    draw247(&chip, 1);
    check(count(second) == 256 && count(first) == 128, "the smaller depth is in front");
    place247(&chip, 1, 10, 0, 1, 4, 108, 100, 0x40);
    draw247(&chip, 1);
    check(count(second) == 128 && count(first) == 256, "the same depth: the first of the list is in front");
    place247(&chip, 1, 9, 0, 1, 0x24, 108, 100, 0x40);
    draw247(&chip, 4);
    check(count(second) == 0 && count(first) == 128, "behind a layer it hides, and still hides the sprites after it");
    place247(&chip, 1, 9, 0, 2, 0x404, 108, 100, 0x40);
    draw247(&chip, 1);
    check(count(first) == 256 && count(BACK + PALETTE) == 128, "a shadow in front: what is drawn after it is not darkened");
    chip.ram[8] = 0;
    place247(&chip, 0, 10, 0, 0, 3, 100, 100, 0x20);
    draw247(&chip, 1);
    check(count(first) == 1024, "twice the size");
    place247(&chip, 0, 10, 1, 0, 3, 100, 100, 0x40);
    draw247(&chip, 1);
    check(at(84, 92) == first && at(115, 92) == second - 16 * 1 && count(first) == 256, "two cells side by side");
    chip.ram[0] |= 0x1000;
    draw247(&chip, 1);
    check(at(115, 92) == first && at(84, 92) == second - 16 * 1, "flipped");
    chip.ram[0] &= 0x0fff;
    draw247(&chip, 1);
    check(count(BACK) == WIDTH * HEIGHT, "an inactive sprite");
    check(k053246_read(&chip, 0) == 0, "the ROM is read on demand only");
    chip.rom_reading = 1; chip.regs[4] = 3 * 128 / 2;
    check(k053246_read(&chip, 0) == 0x34 && k053246_read(&chip, 1) == 0x12, "the sprite ROM read by the processor");
    k053247_free(&chip);
}

static void pcm539(void)
{
    static uint8_t rom[0x20000];
    static k054539 chip;
    int32_t out[2], first[2], other[2];
    memset(rom, 0x20, sizeof rom);
    rom[100] = 0x80;                                                /* the end mark of the eight-bit form */
    rom[0x1000] = 0x21; rom[0x1001] = 0x88;
    k054539_init(&chip, rom, sizeof rom);
    k054539_write(&chip, 0x02, 1);                                  /* voice 0: a byte a sample, the loudest volume, the middle */
    k054539_write(&chip, 0x05, 0x18); k054539_write(&chip, 0x04, 0xff);
    k054539_write(&chip, 0x214, 1);
    k054539_sample(&chip, out);
    check(out[0] == 0 && out[1] == 0, "silence while the chip is off");
    k054539_write(&chip, 0x22f, 1);
    k054539_sample(&chip, first);
    check(first[0] == (int)(0x2000 * (0.25 * 0.70710678118)) && first[0] == first[1], "a voice in the middle, its level");
    for (int n = 0; n < 97; n++) k054539_sample(&chip, out);
    check(k054539_read(&chip, 0x22c) == 1 && chip.regs[0x0c] == 98, "it goes on, and its position reads back");
    for (int n = 0; n < 4; n++) k054539_sample(&chip, out);
    check(k054539_read(&chip, 0x22c) == 0, "it ends at its mark");
    k054539_write(&chip, 0x0c, 10);
    check(chip.regs[0x0c] != 10, "a position written while the chip plays waits");
    k054539_write(&chip, 0x05, 0x11); k054539_write(&chip, 0x214, 1);
    check(chip.regs[0x0c] == 10, "for the key-on");
    k054539_sample(&chip, other);
    check(other[0] == 0 && other[1] == (int)(0x2000 * 0.25), "the pan");
    k054539_write(&chip, 0x215, 1);
    check(k054539_read(&chip, 0x22c) == 0, "the key-off");
    k054539_write(&chip, 0x200, 0x08); k054539_write(&chip, 0x02, 1); k054539_write(&chip, 0x05, 0x11);
    k054539_write(&chip, 0x0c, 0xff); k054539_write(&chip, 0x0d, 0x0f); k054539_write(&chip, 0x0e, 0); k054539_write(&chip, 0x214, 1);
    k054539_sample(&chip, out);                                     /* the upper half of the byte before: 2, then 1 and 2 of the first one */
    k054539_sample(&chip, out);
    check(out[1] == (int)((0x200 + 0x100) * 0.25), "the four-bit form adds its steps");
    k054539_write(&chip, 0x22e, 0); k054539_write(&chip, 0x22f, 0x10);
    for (int n = 0; n < 100; n++) k054539_read(&chip, 0x22d);
    check(k054539_read(&chip, 0x22d) == 0x80, "the sample ROM read by the processor");
    k054539_write(&chip, 0x22e, 0x80); k054539_write(&chip, 0x22d, 0x5a); k054539_write(&chip, 0x22d, 0xa5); k054539_write(&chip, 0x22e, 0x80);
    check(k054539_read(&chip, 0x22d) == 0x5a && k054539_read(&chip, 0x22d) == 0xa5, "its RAM too");
}

int main(void)
{
    tiles(); sprites(); samples(); objects(); pcm(); hits(); eeprom(); sprites247(); pcm539();
    printf("{\"passed\": %d, \"failed\": %d}\n", passed, failed);
    return failed != 0;
}
