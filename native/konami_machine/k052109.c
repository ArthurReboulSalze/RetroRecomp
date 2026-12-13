/* Konami 052109 and 051962. See k052109.h for the source and the licence. */
#include "k052109.h"
#include <stdlib.h>
#include <string.h>

int k052109_init(k052109 *chip, const uint8_t *rom, size_t rom_size, k052109_wiring wiring, void *board)
{
    memset(chip, 0, sizeof *chip);
    if (!rom || rom_size < 32 || rom_size & (rom_size - 1)) return 0;
    chip->rom = rom; chip->rom_size = rom_size; chip->wiring = wiring; chip->board = board;
    chip->tile_mask = (uint32_t)(rom_size / 32 - 1);
    chip->pixels = malloc(rom_size * 2);
    if (!chip->pixels) return 0;
    for (size_t row = 0; row < rom_size / 4; row++) {           /* four bytes a row, the last one holds the highest plane */
        const uint8_t *b = rom + row * 4;
        for (int x = 0; x < 8; x++) {
            const int bit = 7 - x;
            chip->pixels[row * 8 + (size_t)x] = (uint8_t)((b[3] >> bit & 1) << 3 | (b[2] >> bit & 1) << 2 | (b[1] >> bit & 1) << 1 | (b[0] >> bit & 1));
        }
    }
    return 1;
}

void k052109_free(k052109 *chip) { free(chip->pixels); chip->pixels = NULL; }

void k052109_reset(k052109 *chip)
{
    chip->rmrd = 0; chip->extra_ram = 0;
    for (unsigned offset = 0x1c00; offset <= 0x1f00; offset += 0x80) k052109_write(chip, offset, 0);
    memset(chip->rom_bank, 0, sizeof chip->rom_bank);
    memset(chip->rom_bank_test, 0, sizeof chip->rom_bank_test);
}

void k052109_set_rmrd(k052109 *chip, int asserted) { chip->rmrd = asserted != 0; }

uint8_t k052109_read(k052109 *chip, unsigned offset)
{
    if (!chip->rmrd) return offset < sizeof chip->ram ? chip->ram[offset] : 0;
    /* The tile ROM through the chip: the board's wiring forms the code as it does for a tile of the fixed layer. */
    const unsigned color = chip->rom_sub_bank;
    const unsigned bank = (unsigned)(chip->rom_bank[color >> 2 & 3] >> 2 | chip->rom_bank_test[color >> 2 & 3] >> 2);
    k052109_tile tile = {(offset & 0x1fff) >> 5, color, 0};
    if (chip->extra_ram) tile.code |= color << 8;
    else chip->wiring(chip->board, 0, bank, &tile);
    return chip->rom[((size_t)tile.code * 32 + (offset & 0x1f)) & (chip->rom_size - 1)];
}

void k052109_write(k052109 *chip, unsigned offset, uint8_t value)
{
    if (offset >= sizeof chip->ram) return;
    chip->ram[offset] = value;
    if ((offset & 0x1fff) < 0x1800) {
        if (offset >= 0x4000) chip->extra_ram = 1;
        return;
    }
    switch (offset) {
    case 0x1c00: chip->address_map = value; break;
    case 0x1c80: chip->scroll_control = value; break;
    case 0x1d00:                                    /* bit 2: the VBLANK interrupt; writing it 0 acknowledges */
        if (~value & chip->irq_control & 4) chip->irq = 0;
        chip->irq_control = value;
        break;
    case 0x1d80: chip->rom_bank[0] = value & 15; chip->rom_bank[1] = value >> 4; break;
    case 0x1e00: case 0x3e00: chip->rom_sub_bank = value; break;
    case 0x1e80: chip->tile_flip = value & 7; break;
    case 0x1f00: chip->rom_bank[2] = value & 15; chip->rom_bank[3] = value >> 4; break;
    case 0x3d80: chip->rom_bank_test[0] = value & 15; chip->rom_bank_test[1] = value >> 4; break;
    case 0x3f00: chip->rom_bank_test[2] = value & 15; chip->rom_bank_test[3] = value >> 4; break;
    default: break;
    }
}

void k052109_vblank(k052109 *chip, int started)
{
    if (started) {
        if (chip->irq_control & 4) chip->irq = 1;
        return;
    }
    chip->latched_control = chip->scroll_control;
    for (int layer = 0; layer < 2; layer++) {
        memcpy(chip->latched_y[layer], chip->ram + (layer ? 0x3800 : 0x1800), sizeof chip->latched_y[layer]);
        memcpy(chip->latched_x[layer], chip->ram + (layer ? 0x3a00 : 0x1a00), sizeof chip->latched_x[layer]);
    }
}

/* The tile at `index` of a layer, as the board's wiring sees it. */
static void fetch(const k052109 *chip, int layer, unsigned index, k052109_tile *tile, int *flip_y)
{
    const unsigned base = (unsigned)layer * 0x800 + index;
    unsigned color = chip->ram[base];
    unsigned bank = chip->rom_bank[color >> 2 & 3];
    if (!(chip->address_map & 0x40)) color = (color & 0xf3) | (bank & 3) << 2;
    bank >>= 2;
    const int wants_flip_y = (color & 2) && (chip->tile_flip & 4);
    tile->code = chip->ram[0x2000 + base] + 256u * chip->ram[0x4000 + base];
    tile->color = color; tile->flip_x = 0;
    chip->wiring(chip->board, layer, bank, tile);
    if (!(chip->tile_flip & 2)) tile->flip_x = 0;
    *flip_y = wants_flip_y;
}

void k052109_line(const k052109 *chip, int layer, int y, int x, int count, int x_extent, uint16_t *out)
{
    const int flip = chip->tile_flip & 1;
    const unsigned control = layer ? chip->latched_control >> ((layer - 1) * 3) & 7u : 0u;
    const uint8_t *ram_x = layer ? chip->latched_x[layer - 1] : NULL, *ram_y = layer ? chip->latched_y[layer - 1] : NULL;
    const unsigned row_mask = (control & 3) == 3 ? 0xffu : (control & 3) == 2 ? 0xf8u : 0u;
    const int columns = layer && (control & 4);
    const unsigned common_y = layer ? ram_y[12] : 0u;      /* the vertical scroll of a layer without column scroll */
    /* With one vertical scroll the row of the tilemap is known before the column; the chip indexes its line scroll by the screen line. */
    const unsigned line = (unsigned)(flip ? 255 - y : y) & 0xffu;
    unsigned scroll_x = 0;
    if (layer) {
        const unsigned row = line & row_mask;
        scroll_x = ram_x[2 * row] + 256u * ram_x[2 * row + 1];
    }
    const int shift = layer ? 90 : 96;
    const unsigned start_column = scroll_x >> 3;
    unsigned previous = 0xffffffffu;
    const uint8_t *pixels = NULL;
    int flip_x = 0;
    uint16_t color = 0;
    for (int i = 0; i < count; i++) {
        const int screen = flip ? x_extent - 1 - (x + i) : x + i;
        const unsigned tx = (unsigned)(screen + shift + (int)scroll_x) & 0x1ffu;
        const unsigned scroll_y = columns ? ram_y[((tx >> 3) - start_column) & 0x3fu] : common_y;
        const unsigned ty = (line + scroll_y) & 0xffu;
        const unsigned key = (tx >> 3) | ty << 8;
        if (key != previous) {
            k052109_tile tile;
            int flip_y;
            previous = key;
            fetch(chip, layer, (ty >> 3) * 64 + (tx >> 3), &tile, &flip_y);
            pixels = chip->pixels + (size_t)(tile.code & chip->tile_mask) * 64 + ((ty & 7) ^ (flip_y ? 7u : 0u)) * 8;
            flip_x = tile.flip_x ? 7 : 0;
            color = (uint16_t)(tile.color * 16);
        }
        const uint8_t pen = pixels[(tx & 7) ^ (unsigned)flip_x];
        out[i] = (uint16_t)((color + pen) | (pen ? 0u : K052109_CLEAR));
    }
}

void k052109_walk(k052109 *t, walk *w)
{
    block(w, t->rom_bank, 4); block(w, t->rom_bank_test, 4);
    FIELD(t->tile_flip, 1); FIELD(t->rmrd, 1); FIELD(t->irq_control, 1); FIELD(t->rom_sub_bank, 1); FIELD(t->scroll_control, 1); FIELD(t->address_map, 1);
    FIELD(t->extra_ram, 1); FIELD(t->latched_control, 1); FIELD(t->irq, 1);
    block(w, t->latched_x[0], sizeof t->latched_x); block(w, t->latched_y[0], sizeof t->latched_y);
}
