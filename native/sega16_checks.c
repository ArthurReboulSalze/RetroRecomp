/* Checks of native/sega_arcade/sega_315_5195 and sega16_video, built by tools/sega16_selftest.py. Not part of any game. MIT, Retro-Recomp.
 * The tiles and sprites are written here, and the expected values are worked out by hand from the registers' description. */
#include <stdio.h>
#include <string.h>
#include "sega_315_5195.h"
#include "sega16_video.h"

static int failures;
static void check(int right, const char *what) { if (!right) { printf("FAIL %s\n", what); ++failures; } }

/* --- the mapper ---------------------------------------------------------------------------------------------------------------- */
static struct { int held, resets, sound, level, sound_line, writes; uint32_t address; uint16_t data; } seen;
static void cpu_reset(void *c, int held) { (void)c; seen.held = held; seen.resets += held; }
static void to_sound(void *c, uint8_t data) { (void)c; seen.sound = data; }
static void irq(void *c, unsigned level) { (void)c; seen.level = (int)level; }
static uint16_t read_word(void *c, uint32_t address) { (void)c; seen.address = address; return 0xbeef; }
static void write_word(void *c, uint32_t address, uint16_t data) { (void)c; seen.address = address; seen.data = data; ++seen.writes; }
static void sound_line(void *c, int asserted) { (void)c; seen.sound_line = asserted; }

static void mapper(void)
{
    enum { ROM = SEGA_5195_FIRST_KIND, RAM, TILE, TEXT };
    static const sega_5195_board board = {NULL, cpu_reset, to_sound, irq, read_word, write_word, sound_line, NULL};
    static const sega_5195_window windows[] = {
        {0, ROM, SEGA_5195_BELOW, 0, 0x8000, 0xfe0000, 0x1000},          /* half of a 128 KiB window holds a ROM */
        {0, SEGA_5195_BELOW, SEGA_5195_NOTHING, 0, 0x20000, 0xfe0000, 0},
        {5, TILE, TILE, 0, 0x10000, 0xfe0000, 0}, {5, TEXT, TEXT, 0x10000, 0x1000, 0xfef000, 0},
        {3, RAM, RAM, 0, 0x4000, 0xffc000, 0}};
    static const sega_5195_window wrong[] = {{0, ROM, ROM, 0, 0x100, 0, 0}};
    static sega_315_5195 chip, copy;
    uint32_t at;
    int open;
    check(!sega_5195_init(&chip, &board, wrong, 1), "a window off the grid is refused");
    check(sega_5195_init(&chip, &board, windows, 5), "the map is accepted");
    sega_5195_reset(&chip);
    check(seen.resets == 1 && !seen.held, "a reset holds the 68000, then lets it go");
    /* After the reset every region is 64 KiB at address 0, and region 0 is in front: its ROM, then (reads only) what lies below. */
    check(sega_5195_read_kind(&chip, 0x001234, &at) == ROM && at == 0x2234, "the ROM and its base");
    check(sega_5195_read_kind(&chip, 0x009000, &at) == RAM && at == 0x1000, "past the ROM a read reaches the region below");
    check(sega_5195_write_kind(&chip, 0x001234, &at) == SEGA_5195_NOTHING, "a write to the ROM is lost");
    check(sega_5195_read_kind(&chip, 0x010000, &at) == SEGA_5195_MAPPER, "what no region covers is the mapper");
    const uint32_t generation = chip.generation;
    sega_5195_write(&chip, 0x10 + 2 * 3 + 1, 0xff);
    sega_5195_write(&chip, 0x10 + 2 * 3 + 1, 0xff);                       /* the same value again makes no new map */
    check(chip.generation == generation + 1, "one new map for a register that changes");
    check(sega_5195_write_kind(&chip, 0xffc123, &at) == RAM && at == 0x123, "the work RAM at the top of the space");
    check(sega_5195_write_kind(&chip, 0xff0123, &at) == RAM && at == 0x123, "and its mirrors inside the region");
    sega_5195_write(&chip, 0x20 + 0x10 + 2 * 5, 1); sega_5195_write(&chip, 0x10 + 2 * 5 + 1, 0x40);      /* the register number wraps at 32 */
    check(sega_5195_read_kind(&chip, 0x40ffff, &at) == TILE && at == 0xffff, "the tile RAM, 128 KiB region");
    check(sega_5195_read_kind(&chip, 0x413456, &at) == TEXT && at == 0x456, "the text RAM after it, mirrored");
    sega_5195_write(&chip, 4, 0x0b); check(seen.level == 4, "register 4 asks for interrupt 4");
    seen.level = -1; sega_5195_write(&chip, 4, 7); check(seen.level == -1, "7 asks for nothing");
    sega_5195_write(&chip, 0x0a, 0x12); sega_5195_write(&chip, 0x0b, 0x34); sega_5195_write(&chip, 0x0c, 0x56);
    sega_5195_write(&chip, 0, 0xca); sega_5195_write(&chip, 1, 0xfe); sega_5195_write(&chip, 5, 1);
    check(seen.writes == 1 && seen.address == ((0x12u << 17 | 0x34u << 9 | 0x56u << 1) & 0xffffff) && seen.data == 0xcafe, "a write on the 68000's bus");
    sega_5195_write(&chip, 5, 2); check(sega_5195_read(&chip, 0, &open) == 0xbe && sega_5195_read(&chip, 1, &open) == 0xef && !open, "a read on the 68000's bus");
    sega_5195_write(&chip, 2, 3); check(seen.held && !sega_5195_read(&chip, 2, &open), "register 2 holds the 68000");
    sega_5195_write(&chip, 2, 0); check(!seen.held && sega_5195_read(&chip, 2, &open) == 0x0f, "and lets it go");
    sega_5195_read(&chip, 9, &open); check(open, "a register that answers nothing says so");
    sega_5195_write(&chip, 3, 0x77); check(seen.sound == 0x77 && !seen.sound_line, "the byte for the sound CPU waits for the board");
    sega_5195_sound_arrived(&chip, 0x77); check(seen.sound_line, "its line rises when it arrives");
    uint8_t block[SEGA_5195_STATE_BYTES];
    sega_5195_state_get(&chip, block);
    check(sega_5195_sound_read(&chip) == 0x77 && !seen.sound_line, "the sound CPU takes it");
    sega_5195_init(&copy, &board, windows, 5);
    check(sega_5195_state_set(&copy, block) && !memcmp(copy.read, chip.read, sizeof chip.read) && copy.to_sound == 0x77, "a state brings the map back");
    block[0] ^= 1; check(!sega_5195_state_set(&copy, block), "a damaged state is refused");
}

/* --- the picture ---------------------------------------------------------------------------------------------------------------- */
static uint8_t tiles[3 * 0x2000], sprites[0x40000];
static uint16_t tile_ram[0x8000], text_ram[0x800], sprite_ram[0x400], palette[0x800];
static sega16_video video;

static void clear(void)
{
    memset(tile_ram, 0, sizeof tile_ram); memset(text_ram, 0, sizeof text_ram); memset(sprite_ram, 0, sizeof sprite_ram);
    sprite_ram[2] = 0x8000;                                              /* the list is empty */
    sega16_video_init(&video);
    video.enable = 1;
    for (unsigned n = 0; n < 4; ++n) text_ram[0xe98 / 2 + n] = 0xc0;       /* horizontal scroll C0: the pages' left edge at the picture's */
}
static void picture(void)
{
    /* Tile 1 is full of pixel 5 (planes 0 and 2), tile 2 has pixel 2 on its left column only. */
    memset(tiles + 8, 0xff, 8); memset(tiles + 0x4000 + 8, 0xff, 8);
    memset(tiles + 0x2000 + 16, 0x80, 8);
    video.tiles = tiles; video.tile_bytes = sizeof tiles; video.sprites = sprites; video.sprite_bytes = sizeof sprites;
    video.tile_ram = tile_ram; video.text_ram = text_ram; video.sprite_ram = sprite_ram; video.sprite_words = 0x400;
    video.banks = 2; video.sprite_colors = 0x400;
    clear();
    video.enable = 0; sega16_draw(&video, 0, 223); check(video.pixels[100][100] == 0xffff, "the display off is black");
    /* Background page 0, foreground page 1. The word: priority, colour from bit 6, code. */
    clear();
    text_ram[0xe80 / 2] = 0x1111;
    tile_ram[2 * 64 + 3] = 0x0041;                                       /* code 41h: wraps to tile 41h, empty; the colour bits are 1 */
    tile_ram[2 * 64 + 4] = 1; tile_ram[0x800 + 2 * 64 + 4] = 2;
    sega16_latch(&video); sega16_draw(&video, 0, 223);
    check(video.pixels[16][24] == 8, "the background shows its pixel 0 in its own colour");
    check(video.pixels[16][32] == 2 && video.pixels[16][33] == 5 && video.pixels[23][39] == 5 && video.pixels[24][33] == 0, "the foreground is in front, where it is not transparent");
    video.flip = 1; video.page[0] = 0x1111; sega16_draw(&video, 0, 223);
    check(video.pixels[207][287] == 2 && video.pixels[207][286] == 5, "the flipped screen is the same picture turned");
    /* A scroll taken at line 261 only. */
    clear(); text_ram[0xe80 / 2] = 0x1111; tile_ram[4] = 1; text_ram[0xe9a / 2] = 0xc0 - 8;
    sega16_draw(&video, 0, 7); const uint16_t before = video.pixels[0][24];
    sega16_latch(&video); sega16_draw(&video, 0, 7);
    check(before != 5 && video.pixels[0][24] == 5 && video.pixels[0][32] != 5, "a scroll counts from the next frame");
    /* A row scroll is read live. */
    text_ram[0xe9a / 2] = 0x8000; text_ram[0xf80 / 2 + 0x20] = 0xc0 - 16; sega16_latch(&video); sega16_draw(&video, 0, 7);
    check(video.pixels[0][16] == 5, "a row's own scroll");
    text_ram[0xf80 / 2 + 0x20] = 0xc0; sega16_draw(&video, 0, 7); check(video.pixels[0][32] == 5, "is read while drawing");
    /* The text layer: column 24 is the left edge. */
    clear(); text_ram[24] = 1 | 3 << 9; sega16_latch(&video); sega16_draw(&video, 0, 7); check(video.pixels[0][0] == (3 << 3 | 5), "the text layer");

    /* A sprite: one row of words 1234 567f; the last f ends the line and is not drawn. */
    clear();
    sprites[0x20] = 0x12; sprites[0x21] = 0x34; sprites[0x22] = 0x56; sprites[0x23] = 0x7f;
    uint16_t *s = sprite_ram;
    s[0] = 12 << 8 | 10; s[1] = 184 + 50; s[2] = 0; s[3] = 0x10; s[4] = 3 << 6 | 2; s[5] = 0; s[8 + 2] = 0x8000;
    sega16_latch(&video); sega16_draw(&video, 0, 223);
    check(video.pixels[10][50] == (0x400 | 2 << 4 | 1) && video.pixels[11][56] == (0x400 | 2 << 4 | 7) && video.pixels[10][57] < 0x400 && video.pixels[12][50] < 0x400, "a sprite's place and colours");
    check(s[7] == 0x11, "the sprite RAM keeps the last address read");
    s[2] = 0x100; s[3] = 0x11; s[7] = 0; sprites[0x1e] = 0xf0; sega16_draw(&video, 0, 223);
    check(video.pixels[10][50] < 0x400 && video.pixels[10][51] == (0x420 | 7) && video.pixels[10][57] == (0x420 | 1), "flipped, it is read backwards");
    s[2] = 0; s[3] = 0x10; s[5] = 0x10; sega16_draw(&video, 10, 10);
    /* Half width: the counter starts at 40h and gains 10h a pixel: one pixel of four is left out. */
    check((s[5] & 0x3ff) == 0x10 && video.pixels[10][50] == 0x421 && video.pixels[10][51] == 0x422 && video.pixels[10][52] == 0x423 && video.pixels[10][53] == 0x425, "the horizontal zoom drops pixels");
    s[5] = 0; s[4] = 3 << 6 | 0x3f; sega16_draw(&video, 10, 10); check(video.pixels[10][50] == SEGA16_COLORS, "the last colour is a shadow");
    s[4] = 2; tile_ram[10 / 8 * 64 + 6] = 0x8001; sega16_draw(&video, 10, 10);
    check(video.pixels[10][50] == 5 && video.pixels[10][51] == 5, "a low sprite goes behind a tile with its priority bit");
    video.sprite_bank[0] = 255; s[4] = 3 << 6; sega16_draw(&video, 10, 10); check(video.pixels[10][56] < 0x400, "an empty socket draws nothing");

    uint32_t colors[2 * SEGA16_COLORS];
    palette[1] = 0x7fff; palette[2] = 0x1000; palette[3] = 0x8000;
    sega16_palette(palette, SEGA16_COLORS, colors);
    /* 1/3900 over the five conductances: 0.0331 x 255 = 8.4. The shadow's sixth arm takes 1/470 of the sum: 255 x 7.7564 / 9.8841 = 200.1 */
    check(colors[0] == 0 && colors[1] == 0xffffff && colors[2] == 0x080000, "the resistors: all, none, the smallest");
    check(colors[SEGA16_COLORS + 1] == 0xc8c8c8 && colors[SEGA16_COLORS + 3] == 0x373737, "the shadow of white and the highlight of black");
    uint8_t block[SEGA16_VIDEO_STATE_BYTES];
    static sega16_video copy;
    sega16_video_state_get(&video, block); copy = video; sega16_video_init(&copy);
    check(sega16_video_state_set(&copy, block) && !memcmp(copy.bank, video.bank, sizeof video.bank) && !memcmp(copy.sprite_bank, video.sprite_bank, 16) && copy.enable, "a state comes back");
}

int main(void)
{
    mapper();
    picture();
    printf(failures ? "FAIL %d\n" : "PASS\n", failures);
    return failures ? 1 : 0;
}
