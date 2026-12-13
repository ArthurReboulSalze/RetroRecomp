/* Konami 053246 and 053247. See k053247.h for the source and the licence. */
#include "k053247.h"
#include <stdlib.h>
#include <string.h>

int k053247_init(k053247 *chip, const uint8_t *rom, size_t rom_size, int dx, int dy, k053247_wiring wiring, void *board)
{
    memset(chip, 0, sizeof *chip);
    if (!rom || rom_size < 128 || rom_size & (rom_size - 1)) return 0;
    chip->rom = rom; chip->rom_size = rom_size; chip->wiring = wiring; chip->board = board; chip->dx = dx; chip->dy = dy;
    chip->cell_mask = (uint32_t)(rom_size / 128 - 1);
    chip->pixels = malloc(rom_size * 2);
    if (!chip->pixels) return 0;
    for (size_t at = 0; at < rom_size; at++) {                  /* two pixels a byte, the bytes of a word exchanged */
        chip->pixels[2 * at] = rom[at ^ 1] >> 4;
        chip->pixels[2 * at + 1] = rom[at ^ 1] & 15;
    }
    return 1;
}

/* Run and Gun's layout (MAME's spritelayout2): a row of a cell is 8 bytes, the left half's four planes then the right half's, the highest plane in the last byte of each. */
int k055673_init(k053247 *chip, const uint8_t *rom, size_t rom_size, int dx, int dy, k053247_wiring wiring, void *board)
{
    if (!k053247_init(chip, rom, rom_size, dx, dy, wiring, board)) return 0;
    for (size_t cell = 0; cell < rom_size / 128; cell++)
        for (int y = 0; y < 16; y++)
            for (int x = 0; x < 16; x++) {
                const uint8_t *b = rom + cell * 128 + (size_t)(y * 8 + (x >= 8 ? 4 : 0));
                const int bit = 7 - (x & 7);
                chip->pixels[cell * 256 + (size_t)(y * 16 + x)] = (uint8_t)((b[3] >> bit & 1) << 3 | (b[2] >> bit & 1) << 2 | (b[1] >> bit & 1) << 1 | (b[0] >> bit & 1));
            }
    return 1;
}

/* Four bits a pixel: the address the 053246's registers hold, a group of four words, then the half the offset asks for. */
uint16_t k055673_rom_word(const k053247 *chip, unsigned offset)
{
    uint32_t word = ((uint32_t)chip->regs[6] << 16 | (uint32_t)chip->regs[7] << 8 | chip->regs[4]) >> 2 << 2;
    if (!(offset & 4)) word += 2;
    word += offset & 3;
    const size_t at = (size_t)word * 2 & (chip->rom_size - 1);
    return (uint16_t)(chip->rom[at] | chip->rom[at + 1] << 8);
}

void k053247_free(k053247 *chip) { free(chip->pixels); chip->pixels = NULL; }
void k053247_reset(k053247 *chip) { memset(chip->regs, 0, sizeof chip->regs); chip->rom_reading = 0; chip->ascending = 0; }

uint8_t k053246_read(const k053247 *chip, unsigned offset)
{
    if (!chip->rom_reading) return 0;
    const uint32_t address = (uint32_t)chip->regs[6] << 17 | (uint32_t)chip->regs[7] << 9 | (uint32_t)chip->regs[4] << 1 | ((offset & 1) ^ 1);
    return chip->rom[address & (chip->rom_size - 1)];
}

void k053247_draw(const k053247 *chip, const sprite_target *t)
{
    static const uint8_t column_code[8] = {0, 1, 4, 5, 16, 17, 20, 21}, row_code[8] = {0, 2, 8, 10, 32, 34, 40, 42};
    int list[256], count = 0;
    const int flip_screen_x = chip->regs[5] & 1, flip_screen_y = chip->regs[5] & 2;
    for (int at = 0; at < 0x800; at += 8) if (chip->ram[at] & 0x8000) list[count++] = at;
    /* The smallest depth is the closest, or the largest with `ascending`. The exchanges are MAME's, so that equal depths end in its order. */
    for (int y = 0; y < count - 1; y++) {
        int at = list[y], depth = chip->ram[at] & 0xff;
        for (int x = y + 1; x < count; x++) {
            const int other = list[x], other_depth = chip->ram[other] & 0xff;
            if (chip->ascending ? depth >= other_depth : depth <= other_depth) { depth = other_depth; list[x] = at; list[y] = at = other; }
        }
    }
    for (int n = count - 1; n >= 0; n--) {                      /* from the closest to the farthest */
        const uint16_t *s = chip->ram + list[n];
        k053247_sprite sprite = {s[6], 0};
        chip->wiring(chip->board, &sprite);
        const int first_x = (s[1] & 1) | (s[1] >> 1 & 2) | (s[1] >> 2 & 4), first_y = (s[1] >> 1 & 1) | (s[1] >> 2 & 2) | (s[1] >> 3 & 4);
        const unsigned code = s[1] & ~0x3fu;
        const int raw_y = s[4] & 0x3ff, raw_x = s[0] & 0x4000 ? raw_y : s[5] & 0x3ff;       /* 0x40: the normal size */
        const int zoom_y = raw_y ? (0x400000 + (raw_y >> 1)) / raw_y : 0x800000, zoom_x = raw_x ? (0x400000 + (raw_x >> 1)) / raw_x : 0x800000;
        const int whole = raw_x == 0x40 && raw_y == 0x40;
        int ox = s[3] & 0x3ff, oy = s[2] & 0x3ff;
        int flip_x = (s[0] & 0x1000) != 0, flip_y = (s[0] & 0x2000) != 0;
        const int mirror_x = (s[6] & 0x4000) != 0, mirror_y = (s[6] & 0x8000) != 0;
        if (mirror_x) flip_x = 0;
        if (flip_screen_x) { ox = -ox; if (!mirror_x) flip_x = !flip_x; }
        if (flip_screen_y) { oy = -oy; if (!mirror_y) flip_y = !flip_y; }
        ox = (ox - (int16_t)(chip->regs[0] << 8 | chip->regs[1])) & 1023;
        oy = (-oy - (int16_t)(chip->regs[2] << 8 | chip->regs[3])) & 1023;
        if (ox >= 1024 - 384) ox -= 1024;
        if (oy >= 1024 - 512) oy -= 1024;
        const int w = 1 << (s[0] >> 8 & 3), h = 1 << (s[0] >> 10 & 3);
        ox += chip->dx - ((zoom_x * w) >> 13);                  /* the coordinates are the centre's */
        oy -= chip->dy + ((zoom_y * h) >> 13);
        sprite_pen pen = sprite_pen_make(t, NULL, sprite.color, sprite.priority, s[6] & 0x0c00 ? SHADOW_PLAIN : SHADOW_NONE);
        for (int y = 0; y < h; y++) {
            const int sy = oy + ((zoom_y * y + (1 << 11)) >> 12), high = whole ? 16 : oy + ((zoom_y * (y + 1) + (1 << 11)) >> 12) - sy;
            for (int x = 0; x < w; x++) {
                const int sx = ox + ((zoom_x * x + (1 << 11)) >> 12), wide = whole ? 16 : ox + ((zoom_x * (x + 1) + (1 << 11)) >> 12) - sx;
                int fx = flip_x, fy = flip_y;
                if (mirror_x) fx = !flip_x ^ (2 * x < w);
                if (mirror_y) fy = !flip_y ^ (2 * y >= h);
                const unsigned cell = code + column_code[((fx ? w - 1 - x : x) + first_x) & 7] + row_code[((fy ? h - 1 - y : y) + first_y) & 7];
                pen.cell = chip->pixels + (size_t)(cell & chip->cell_mask) * 256;
                sprite_cell_draw(t, &pen, sx, sy, wide, high, fx, fy);
                if (mirror_y && h == 1) sprite_cell_draw(t, &pen, sx, sy, wide, high, fx, !fy);
            }
        }
    }
}

void k053247_walk(k053247 *chip, walk *w) { block(w, chip->regs, 8); FIELD(chip->rom_reading, 1); }
void k053247_walk_memories(k053247 *chip, walk *w) { for (int n = 0; n < 0x800; n++) FIELD(chip->ram[n], 2); }
