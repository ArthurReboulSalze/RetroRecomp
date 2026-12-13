/* Konami 053245 and 053244. See k053245.h for the source and the licence. */
#include "k053245.h"
#include <stdlib.h>
#include <string.h>

int k053245_init(k053245 *chip, const uint8_t *rom, size_t rom_size, k053245_wiring wiring, void *board)
{
    memset(chip, 0, sizeof *chip);
    if (!rom || rom_size < 128 || rom_size & (rom_size - 1)) return 0;
    chip->rom = rom; chip->rom_size = rom_size; chip->wiring = wiring; chip->board = board;
    chip->cell_mask = (uint32_t)(rom_size / 128 - 1);
    chip->z_rejection = -1;
    chip->pixels = malloc(rom_size * 2);
    if (!chip->pixels) return 0;
    sprite_cells_decode(chip->pixels, rom, rom_size, 1);
    return 1;
}

void k053245_free(k053245 *chip) { free(chip->pixels); chip->pixels = NULL; }
void k053245_reset(k053245 *chip) { chip->rom_bank = 0; memset(chip->regs, 0, sizeof chip->regs); }

static void copy_buffer(k053245 *chip) { memcpy(chip->buffer, chip->ram, sizeof chip->buffer); }
static void empty_buffer(k053245 *chip) { for (int i = 0; i < 0x400; i += 8) chip->buffer[i] = 0; }

uint8_t k053244_read(k053245 *chip, unsigned offset)
{
    offset &= 15;
    if (offset == 6) copy_buffer(chip);
    else if (offset == 7) empty_buffer(chip);
    else if (offset >= 12) {                                    /* the sprite ROM */
        const uint32_t address = (uint32_t)chip->rom_bank << 19 | (chip->regs[11] & 7u) << 18 | (uint32_t)chip->regs[8] << 10 | (uint32_t)chip->regs[9] << 2 |
                                 ((offset & 3) ^ 1);
        return chip->rom[address & (chip->rom_size - 1)];
    }
    return 0;
}

void k053244_write(k053245 *chip, unsigned offset, uint8_t value)
{
    offset &= 15;
    chip->regs[offset] = value;
    if (offset == 6) copy_buffer(chip);
    else if (offset == 7) empty_buffer(chip);
}

void k053245_draw(const k053245 *chip, const sprite_target *t, int priority_shadows)
{
    int order[128];
    const int flip_screen_x = chip->regs[5] & 1, flip_screen_y = chip->regs[5] & 2;
    const int offset_x = chip->regs[0] << 8 | chip->regs[1], offset_y = chip->regs[2] << 8 | chip->regs[3];
    for (int i = 0; i < 128; i++) order[i] = -1;
    for (int at = 0; at < 0x400; at += 8) {                     /* the first of two equal codes wins */
        const int code = chip->buffer[at];
        if (!(code & 0x8000) || (at && (code & 0x7f) == chip->z_rejection)) continue;
        if (order[code & 0x7f] < 0) order[code & 0x7f] = at;
    }
    for (int n = 127; n >= 0; n--) {
        if (order[n] < 0) continue;
        const uint16_t *s = chip->buffer + order[n];
        /* the cells of a sprite follow each other line by line, not by quarters */
        const unsigned code = (s[1] & 0xffe1u) + ((s[1] & 0x10u) >> 2) + ((s[1] & 0x08u) << 1) + ((s[1] & 0x04u) >> 1) + ((s[1] & 0x02u) << 2);
        k053245_sprite sprite = {s[6] & 0xffu, 0};
        chip->wiring(chip->board, &sprite);
        const int w = 1 << (s[0] >> 8 & 3), h = 1 << (s[0] >> 10 & 3);
        int zoom_x, zoom_y = s[4];                              /* 0x40: the normal size; less enlarges */
        if (zoom_y > 0x2000) continue;
        zoom_y = zoom_y ? (0x400000 + zoom_y / 2) / zoom_y : 2 * 0x400000;
        if (s[0] & 0x4000) zoom_x = zoom_y;
        else {
            zoom_x = s[5];
            if (zoom_x > 0x2000) continue;
            zoom_x = zoom_x ? (0x400000 + zoom_x / 2) / zoom_x : 2 * 0x400000;
        }
        int ox = s[3] + offset_x - 96, oy = s[2];
        int flip_x = (s[0] & 0x1000) != 0, flip_y = (s[0] & 0x2000) != 0;
        const int mirror_x = (s[6] & 0x100) != 0, mirror_y = (s[6] & 0x200) != 0;
        if (mirror_x) flip_x = 0;
        if (flip_screen_x) { ox = 320 - ox; if (!mirror_x) flip_x = !flip_x; }
        if (flip_screen_y) { oy = -oy; if (!mirror_y) flip_y = !flip_y; }
        ox = (ox + 0x5d) & 0x3ff;
        if (ox >= 768) ox -= 1024;
        oy = -(oy + offset_y + 7) & 0x3ff;
        if (oy >= 640) oy -= 1024;
        sprite_pen pen = sprite_pen_make(t, NULL, sprite.color, sprite.priority, s[6] & 0x80 ? (priority_shadows ? SHADOW_PRIORITY : SHADOW_PLAIN) : SHADOW_NONE);
        if (pen.left < ox - 0x200) pen.left = ox - 0x200;       /* at most 1024 by 512 around the centre */
        if (pen.right > ox + 0x1ff) pen.right = ox + 0x1ff;
        if (pen.top < oy - 0x100) pen.top = oy - 0x100;
        if (pen.bottom > oy + 0xff) pen.bottom = oy + 0xff;
        ox -= (zoom_x * w) >> 13;                               /* the coordinates are the centre's */
        oy -= (zoom_y * h) >> 13;
        for (int y = 0; y < h; y++) {
            const int sy = oy + ((zoom_y * y + (1 << 11)) >> 12), high = oy + ((zoom_y * (y + 1) + (1 << 11)) >> 12) - sy;
            if (sy > pen.bottom || sy + high <= pen.top) continue;
            for (int x = 0; x < w; x++) {
                const int sx = ox + ((zoom_x * x + (1 << 11)) >> 12), wide = ox + ((zoom_x * (x + 1) + (1 << 11)) >> 12) - sx;
                unsigned cell = code;
                int fx = flip_x, fy = flip_y;
                if (mirror_x) {
                    fx = !flip_x ^ (2 * x < w);
                    cell += (unsigned)(fx ? w - x - 1 : x);
                } else cell += (unsigned)(flip_x ? w - 1 - x : x);
                if (mirror_y) {
                    fy = !flip_y ^ (2 * y >= h);
                    cell += 8u * (unsigned)(fy ? h - y - 1 : y);
                } else cell += 8u * (unsigned)(flip_y ? h - 1 - y : y);
                cell = (cell & 0x3f) | (code & ~0x3fu);         /* inside its window of 64 cells, wrapping */
                pen.cell = chip->pixels + (size_t)(cell & chip->cell_mask) * 256;
                sprite_cell_draw(t, &pen, sx, sy, wide, high, fx, fy);
            }
        }
    }
}

void k053245_walk(k053245 *chip, walk *w) { block(w, chip->regs, 16); FIELD(chip->rom_bank, 1); }
void k053245_walk_memories(k053245 *chip, walk *w) { for (int n = 0; n < 0x400; n++) { FIELD(chip->ram[n], 2); FIELD(chip->buffer[n], 2); } }
