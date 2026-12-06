/* license:BSD-3-Clause
 * copyright-holders:hap
 * thanks-to:Charles MacDonald
 * Adapted to C from MAME's src/mame/sega/315_5296.cpp at 61a222977fd29f22ce11fbea3f7c290fd7ced091; see sega_io_5296.h. */
#include "sega_io_5296.h"
#include <string.h>

static void out(sega_io_5296 *chip, unsigned port, uint8_t data) { if (chip->board.port_out) chip->board.port_out(chip->board.context, port, data); }
static void pin(sega_io_5296 *chip, unsigned number, int level) { if (chip->board.cnt) chip->board.cnt(chip->board.context, number, level); }

void sega_io_5296_init(sega_io_5296 *chip, const sega_io_5296_board *board)
{
    memset(chip, 0, sizeof *chip);
    chip->board = *board;
    chip->read_direction = 0xff;
}

void sega_io_5296_reset(sega_io_5296 *chip)
{
    chip->direction = chip->control = 0;
    memset(chip->latch, 0, sizeof chip->latch);
    for (unsigned port = 0; port < 8; ++port) out(chip, port, 0);
    for (unsigned number = 0; number < 3; ++number) pin(chip, number, 0);
}

int sega_io_5296_used(unsigned offset) { return (offset & 0x3f) < 0x10; }

uint8_t sega_io_5296_read(sega_io_5296 *chip, unsigned offset)
{
    offset &= 0x3f;
    if (offset < 8) {
        if (chip->direction & chip->read_direction & 1u << offset) return chip->latch[offset];
        return chip->board.port_in ? chip->board.port_in(chip->board.context, offset) : 0xff;
    }
    switch (offset) {
    case 0x8: return 'S';
    case 0x9: return 'E';
    case 0xa: return 'G';
    case 0xb: return 'A';
    case 0xc: case 0xe: return chip->control;
    case 0xd: case 0xf: return chip->direction;
    default: return 0xff;
    }
}

void sega_io_5296_write(sega_io_5296 *chip, unsigned offset, uint8_t data)
{
    offset &= 0x3f;
    if (offset < 8) {
        if (chip->direction & 1u << offset) out(chip, offset, data);
        chip->latch[offset] = data;
    } else if (offset == 0xe) {
        for (unsigned number = 0; number < 3; ++number) pin(chip, number, data >> number & 1);
        chip->control = data;
    } else if (offset == 0xf) {
        for (unsigned port = 0; port < 8; ++port)        /* a changed direction shows the latch, or 0 when the port becomes an input */
            if ((chip->direction ^ data) & 1u << port) out(chip, port, data & 1u << port ? chip->latch[port] : 0);
        chip->direction = data;
    }
}

void sega_io_5296_state_get(const sega_io_5296 *chip, uint8_t *block)
{
    memcpy(block, chip->latch, 8);
    block[8] = chip->direction; block[9] = chip->control; block[10] = chip->read_direction;
}

void sega_io_5296_state_set(sega_io_5296 *chip, const uint8_t *block)
{
    memcpy(chip->latch, block, 8);
    chip->direction = block[8]; chip->control = block[9]; chip->read_direction = block[10];
}
