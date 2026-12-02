/* Checks of the Konami tile, sprite and sample chips on authored data (tools/konami_chips_selftest.py). MIT, Retro-Recomp. */
#include "k007232.h"
#include "k051960.h"
#include "k052109.h"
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
    const k051960_target target = {picture, WIDTH, 0, WIDTH - 1, TOP, TOP + HEIGHT - 1, PALETTE};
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

int main(void)
{
    tiles(); sprites(); samples();
    printf("{\"passed\": %d, \"failed\": %d}\n", passed, failed);
    return failed != 0;
}
