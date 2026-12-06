/* license:BSD-3-Clause
 * copyright-holders:Aaron Giles
 * Adapted to C from MAME's src/mame/sega/315_5195.cpp at 61a222977fd29f22ce11fbea3f7c290fd7ced091; see sega_315_5195.h. */
#include "sega_315_5195.h"
#include <string.h>

#define PAGE (1u << SEGA_5195_PAGE_BITS)

/* A window covers each page whose address, without the mirrored bits, lies in it. Region 7 first: each later one covers it. */
static void remap(sega_315_5195 *chip)
{
    static const uint32_t size_masks[4] = {0x00ffff, 0x01ffff, 0x07ffff, 0x1fffff};
    for (unsigned n = 0; n < SEGA_5195_PAGES; ++n) {
        chip->read[n].kind = chip->write[n].kind = SEGA_5195_MAPPER;
        chip->read[n].base = chip->write[n].base = n << SEGA_5195_PAGE_BITS;
    }
    for (int region = 7; region >= 0; --region) {
        const uint32_t mask = size_masks[chip->regs[0x10 + 2 * region] & 3];
        const uint32_t origin = ((uint32_t)chip->regs[0x11 + 2 * region] << 16) & ~mask;
        for (unsigned w = 0; w < chip->window_count; ++w) {
            const sega_5195_window *window = &chip->windows[w];
            if (window->region != region) continue;
            const uint32_t mirror = window->mirror & mask, start = origin + (window->offset & mask);
            const uint32_t last = start + (window->length - 1 < mask ? window->length - 1 : mask);
            /* The region's own range is enough: no mirror leaves it. */
            for (uint32_t at = origin & 0xffffff; at <= ((origin + mask) & 0xffffff); at += PAGE) {
                const uint32_t plain = at & ~mirror;
                if (plain < start || plain > last) continue;
                const unsigned n = at >> SEGA_5195_PAGE_BITS;
                if (window->read != SEGA_5195_BELOW) { chip->read[n].kind = window->read; chip->read[n].base = window->base + plain - start; }
                if (window->write != SEGA_5195_BELOW) { chip->write[n].kind = window->write; chip->write[n].base = window->base + plain - start; }
            }
        }
    }
    ++chip->generation;
}

int sega_5195_init(sega_315_5195 *chip, const sega_5195_board *board, const sega_5195_window *windows, unsigned count)
{
    memset(chip, 0, sizeof *chip);
    chip->board = board; chip->windows = windows; chip->window_count = count;
    for (unsigned n = 0; n < count; ++n)
        if (windows[n].region > 7 || !windows[n].length || (windows[n].length | windows[n].offset) & (PAGE - 1)) return 0;
    remap(chip);
    return 1;
}

void sega_5195_reset(sega_315_5195 *chip)
{
    const sega_5195_board *b = chip->board;
    b->cpu_reset(b->context, 1);
    memset(chip->regs, 0, sizeof chip->regs);
    remap(chip);
    b->cpu_reset(b->context, 0);
    chip->to_sound = chip->from_sound = 0;
    b->sound_line(b->context, 0);
    if (b->mcu_line) b->mcu_line(b->context, 0);
}

void sega_5195_configure(sega_315_5195 *chip, const uint8_t map[16]) { memcpy(chip->regs + 0x10, map, 16); remap(chip); }

uint8_t sega_5195_read(sega_315_5195 *chip, unsigned reg, int *open)
{
    *open = 0;
    switch (reg & 0x1f) {
    case 0x00: case 0x01: return chip->regs[reg & 1];
    case 0x02: return (chip->regs[2] & 3) == 3 ? 0x00 : 0x0f;
    case 0x03:
        if (chip->board->mcu_line) chip->board->mcu_line(chip->board->context, 0);
        return chip->from_sound;
    default: *open = 1; return 0xff;
    }
}

static uint32_t latched_address(const sega_315_5195 *chip, unsigned reg)
{
    return ((uint32_t)chip->regs[reg] << 17 | (uint32_t)chip->regs[reg + 1] << 9 | (uint32_t)chip->regs[reg + 2] << 1) & 0xffffff;
}

void sega_5195_write(sega_315_5195 *chip, unsigned reg, uint8_t data)
{
    const sega_5195_board *b = chip->board;
    reg &= 0x1f;
    const uint8_t old = chip->regs[reg];
    chip->regs[reg] = data;
    switch (reg) {
    case 0x02: if ((old ^ data) & 3) b->cpu_reset(b->context, (data & 3) == 3); break;
    case 0x03: b->to_sound(b->context, data); break;
    case 0x04: if ((data & 7) != 7) b->irq(b->context, ~data & 7u); break;
    case 0x05:
        if (data == 0x01) b->write_word(b->context, latched_address(chip, 0x0a), (uint16_t)(chip->regs[0] << 8 | chip->regs[1]));
        else if (data == 0x02) {
            const uint16_t word = b->read_word(b->context, latched_address(chip, 0x07));
            chip->regs[0] = (uint8_t)(word >> 8); chip->regs[1] = (uint8_t)word;
        }
        break;
    default: if (reg >= 0x10 && old != data) remap(chip); break;
    }
}

void sega_5195_sound_arrived(sega_315_5195 *chip, uint8_t data) { chip->to_sound = data; chip->board->sound_line(chip->board->context, 1); }
uint8_t sega_5195_sound_read(sega_315_5195 *chip) { chip->board->sound_line(chip->board->context, 0); return chip->to_sound; }
void sega_5195_sound_written(sega_315_5195 *chip, uint8_t data)
{
    chip->from_sound = data;
    if (chip->board->mcu_line) chip->board->mcu_line(chip->board->context, 1);
}

#define STATE_MAGIC "5195"
void sega_5195_state_get(const sega_315_5195 *chip, uint8_t *block)
{
    memcpy(block, STATE_MAGIC, 4); memcpy(block + 4, chip->regs, 32);
    block[36] = chip->to_sound; block[37] = chip->from_sound;
}
int sega_5195_state_set(sega_315_5195 *chip, const uint8_t *block)
{
    if (memcmp(block, STATE_MAGIC, 4)) return 0;
    memcpy(chip->regs, block + 4, 32);
    chip->to_sound = block[36]; chip->from_sound = block[37];
    remap(chip);
    return 1;
}
