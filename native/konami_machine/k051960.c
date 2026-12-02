/* Konami 051960 and 051937. See k051960.h for the source and the licence. */
#include "k051960.h"
#include <stdlib.h>
#include <string.h>

int k051960_init(k051960 *chip, const uint8_t *rom, size_t rom_size, int reversed, k051960_wiring wiring, void *board)
{
    memset(chip, 0, sizeof *chip);
    if (!rom || rom_size < 128 || rom_size & (rom_size - 1)) return 0;
    chip->rom = rom; chip->rom_size = rom_size; chip->wiring = wiring; chip->board = board;
    chip->cell_mask = (uint32_t)(rom_size / 128 - 1);
    chip->pixels = malloc(rom_size * 2);
    if (!chip->pixels) return 0;
    for (size_t cell = 0; cell < rom_size / 128; cell++)
        for (int y = 0; y < 16; y++)
            for (int x = 0; x < 16; x++) {
                /* four 8x8 quarters of 32 bytes: the right half after the left one, the bottom after the top */
                const uint8_t *b = rom + cell * 128 + (size_t)((y & 7) * 4 + (x >= 8 ? 32 : 0) + (y >= 8 ? 64 : 0));
                const int bit = 7 - (x & 7);
                const unsigned p0 = b[0] >> bit & 1, p1 = b[1] >> bit & 1, p2 = b[2] >> bit & 1, p3 = b[3] >> bit & 1;
                chip->pixels[cell * 256 + (size_t)(y * 16 + x)] = (uint8_t)(reversed ? p3 << 3 | p2 << 2 | p1 << 1 | p0 : p0 << 3 | p1 << 2 | p2 << 1 | p3);
            }
    return 1;
}

void k051960_free(k051960 *chip) { free(chip->pixels); chip->pixels = NULL; }

void k051960_reset(k051960 *chip)
{
    for (unsigned offset = 0; offset < 5; offset++) k051937_write(chip, offset, 0);
    chip->rom_offset = 0;
}

/* The sprite ROM as the CPU reads it: the registers and the last address read in the sprite RAM choose the byte. */
static uint8_t rom_byte(k051960 *chip, unsigned offset)
{
    const uint32_t address = chip->rom_offset + ((uint32_t)chip->rom_select[0] << 8) + ((uint32_t)(chip->rom_select[1] & 3) << 16);
    k051960_sprite sprite = {(address & 0x3ffe0) >> 5, ((chip->rom_select[1] & 0xfcu) >> 2) + ((chip->rom_select[2] & 3u) << 6), 0, 0};
    chip->wiring(chip->board, &sprite);
    return chip->rom[((size_t)sprite.code << 7 | (address & 0x1f) << 2 | offset) & (chip->rom_size - 1)];
}

uint8_t k051960_ram_read(k051960 *chip, unsigned offset)
{
    offset &= 0x3ff;
    if (!(chip->control & 0x20)) return chip->ram[offset];
    chip->rom_offset = (offset & 0x3fc) >> 2;
    return rom_byte(chip, offset & 3);
}

void k051960_ram_write(k051960 *chip, unsigned offset, uint8_t value) { chip->ram[offset & 0x3ff] = value; }

uint8_t k051937_read(k051960 *chip, unsigned offset, uint64_t ticks)
{
    offset &= 7;
    if ((chip->control & 0x20) && (offset & 4)) return rom_byte(chip, offset & 3);
    return offset == 0 && ticks < chip->busy_until;
}

void k051937_write(k051960 *chip, unsigned offset, uint8_t value)
{
    offset &= 7;
    if (offset == 0) {
        if (~value & chip->control & 1) chip->irq = 0;
        chip->control = value;
    } else if (offset == 1) chip->shadow_config = value & 7;
    else if (offset < 5) chip->rom_select[offset - 2] = value;
}

void k051960_vblank(k051960 *chip, uint64_t ticks)
{
    if (chip->control & 1) chip->irq = 1;
    if (chip->control & 0x10) return;                  /* sprite processing off: the old copy stays */
    memcpy(chip->buffer, chip->ram, sizeof chip->buffer);
    unsigned active = 0;
    for (unsigned i = 0; i < sizeof chip->buffer; i += 8) active += chip->buffer[i] >> 7;
    chip->busy_until = ticks + 4u * (active * 32 + (128 - active) * 18);
}

typedef struct { const k051960_target *target; const uint8_t *cell; unsigned color; int shadow; } cell_pen;

static void put(const cell_pen *pen, uint16_t *destination, unsigned source)
{
    if (!source) return;
    if (source == 15 && pen->shadow) {
        if (*destination < pen->target->palette_size) *destination = (uint16_t)(*destination + pen->target->palette_size);
    } else *destination = (uint16_t)(pen->color * 16 + source);
}

/* One 16x16 cell drawn `width` by `height` pixels, with the 16.16 steps MAME's drawgfx uses. */
static void draw_cell(const cell_pen *pen, int sx, int sy, int width, int height, int flip_x, int flip_y)
{
    const k051960_target *t = pen->target;
    if (width < 1 || height < 1) return;
    int32_t dx = (16 << 16) / width, dy = (16 << 16) / height, source_x = 0, source_y = 0;
    int end_x = sx + width - 1, end_y = sy + height - 1;
    if (sx > t->right || end_x < t->left || sy > t->bottom || end_y < t->top) return;
    if (sx < t->left) { source_x = (t->left - sx) * dx; sx = t->left; }
    if (sy < t->top) { source_y = (t->top - sy) * dy; sy = t->top; }
    if (end_x > t->right) end_x = t->right;
    if (end_y > t->bottom) end_y = t->bottom;
    if (flip_x) { source_x = (width - 1) * dx - source_x; dx = -dx; }
    if (flip_y) { source_y = (height - 1) * dy - source_y; dy = -dy; }
    for (int y = sy; y <= end_y; y++, source_y += dy) {
        const uint8_t *row = pen->cell + (source_y >> 16) * 16;
        uint16_t *out = t->pixels + (y - t->top) * t->pitch + (sx - t->left);
        int32_t at = source_x;
        for (int x = sx; x <= end_x; x++, at += dx) put(pen, out++, row[at >> 16]);
    }
}

void k051960_draw(k051960 *chip, const k051960_target *target)
{
    static const uint8_t column_code[8] = {0, 1, 4, 5, 16, 17, 20, 21}, row_code[8] = {0, 2, 8, 10, 32, 34, 40, 42};
    static const uint8_t cells_wide[8] = {1, 2, 1, 2, 4, 2, 4, 8}, cells_high[8] = {1, 1, 2, 2, 2, 4, 4, 8};
    /* the vertical zoom is not linear; MAME's values, read from a screen (Devastators) */
    static const uint8_t zoom_table[64] = {
        0x00, 0x01, 0x03, 0x05, 0x07, 0x09, 0x0a, 0x0c, 0x0e, 0x0f, 0x11, 0x12, 0x14, 0x15, 0x16, 0x18,
        0x19, 0x1a, 0x1c, 0x1d, 0x1e, 0x1f, 0x20, 0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x29,
        0x2a, 0x2b, 0x2c, 0x2d, 0x2e, 0x2e, 0x2f, 0x30, 0x31, 0x31, 0x32, 0x33, 0x34, 0x34, 0x35, 0x36,
        0x36, 0x37, 0x38, 0x38, 0x39, 0x39, 0x3a, 0x3b, 0x3b, 0x3c, 0x3c, 0x3d, 0x3d, 0x3e, 0x3e, 0x3f};
    const uint8_t *order[128] = {0};
    for (unsigned i = 0; i < sizeof chip->buffer; i += 8)
        if (chip->buffer[i] & 0x80) order[chip->buffer[i] & 0x7f] = chip->buffer + i;       /* the last of two equal codes wins */
    for (int n = 0; n < 128; n++) {
        const uint8_t *s = order[n];
        if (!s) continue;
        const int config = chip->shadow_config;
        k051960_sprite sprite = {s[2] + ((s[1] & 0x1fu) << 8), s[3], 0, !(config & 4) && ((config & 2) || (s[3] & 0x80))};
        chip->wiring(chip->board, &sprite);
        const int size = s[1] >> 5, w = cells_wide[size], h = cells_high[size];
        if (w >= 2) sprite.code &= ~0x01u;
        if (h >= 2) sprite.code &= ~0x02u;
        if (w >= 4) sprite.code &= ~0x04u;
        if (h >= 4) sprite.code &= ~0x08u;
        if (w >= 8) sprite.code &= ~0x10u;
        if (h >= 8) sprite.code &= ~0x20u;
        int ox = (256 * s[6] + s[7]) & 0x1ff, oy = 256 - ((256 * s[4] + s[5]) & 0x1ff);
        int flip_x = (s[6] & 2) != 0, flip_y = (s[4] & 2) != 0;
        const int zoom_x = 512 * (128 - (s[6] >> 2));
        int zoom_y = 128 - zoom_table[s[4] >> 2];
        for (int i = 0; i < 3; i++) if (h <= 1 << i) zoom_y = (zoom_y + 1) / 2;       /* rounding up for each sprite height */
        zoom_y *= 8 / h;
        zoom_y *= 512;
        if (chip->control & 8) {
            ox = 512 - (zoom_x * w >> 12) - ox;
            oy = 256 - (zoom_y * h >> 12) - oy;
            flip_x = !flip_x; flip_y = !flip_y;
        }
        for (int y = 0; y < h; y++) {
            int sy = oy + 16 * y, high = 16;
            if (zoom_x != 0x10000 || zoom_y != 0x10000) {
                sy = oy + ((zoom_y * y + (1 << 11)) >> 12);
                high = oy + ((zoom_y * (y + 1) + (1 << 11)) >> 12) - sy;
            }
            for (int x = 0; x < w; x++) {
                int sx = ox + 16 * x, wide = 16;
                if (zoom_x != 0x10000 || zoom_y != 0x10000) {
                    sx = ox + ((zoom_x * x + (1 << 11)) >> 12);
                    wide = ox + ((zoom_x * (x + 1) + (1 << 11)) >> 12) - sx;
                }
                const uint32_t code = sprite.code + column_code[flip_x ? w - 1 - x : x] + row_code[flip_y ? h - 1 - y : y];
                const cell_pen pen = {target, chip->pixels + (size_t)(code & chip->cell_mask) * 256, sprite.color, sprite.shadow};
                draw_cell(&pen, (sx & 0x1ff) - 96, sy, wide, high, flip_x, flip_y);
            }
        }
    }
}
