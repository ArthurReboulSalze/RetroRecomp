/* license:BSD-3-Clause
 * copyright-holders:Juergen Buchmueller, Mike Balfour, Howie Cohen, Olivier Galibert, Aaron Giles
 * Adapted to C from MAME's src/devices/sound/upd7759.cpp at 61a222977fd29f22ce11fbea3f7c290fd7ced091; see upd7759.h. */
#include "upd7759.h"
#include <string.h>

enum { IDLE, DROP_DRQ, START, FIRST_REQ, LAST_SAMPLE, DUMMY1, ADDR_MSB, ADDR_LSB, DUMMY2, BLOCK_HEADER, NIBBLE_COUNT, NIBBLE_MSN, NIBBLE_LSN, STATES };
enum { SLAVE, STAND_ALONE };

static const int16_t steps[16][16] = {
    {0, 0, 1, 2, 3, 5, 7, 10, 0, 0, -1, -2, -3, -5, -7, -10},
    {0, 1, 2, 3, 4, 6, 8, 13, 0, -1, -2, -3, -4, -6, -8, -13},
    {0, 1, 2, 4, 5, 7, 10, 15, 0, -1, -2, -4, -5, -7, -10, -15},
    {0, 1, 3, 4, 6, 9, 13, 19, 0, -1, -3, -4, -6, -9, -13, -19},
    {0, 2, 3, 5, 8, 11, 15, 23, 0, -2, -3, -5, -8, -11, -15, -23},
    {0, 2, 4, 7, 10, 14, 19, 29, 0, -2, -4, -7, -10, -14, -19, -29},
    {0, 3, 5, 8, 12, 16, 22, 33, 0, -3, -5, -8, -12, -16, -22, -33},
    {1, 4, 7, 10, 15, 20, 29, 43, -1, -4, -7, -10, -15, -20, -29, -43},
    {1, 4, 8, 13, 18, 25, 35, 53, -1, -4, -8, -13, -18, -25, -35, -53},
    {1, 6, 10, 16, 22, 31, 43, 64, -1, -6, -10, -16, -22, -31, -43, -64},
    {2, 7, 12, 19, 27, 37, 51, 76, -2, -7, -12, -19, -27, -37, -51, -76},
    {2, 9, 16, 24, 34, 46, 64, 96, -2, -9, -16, -24, -34, -46, -64, -96},
    {3, 11, 19, 29, 41, 57, 79, 117, -3, -11, -19, -29, -41, -57, -79, -117},
    {4, 13, 24, 36, 50, 69, 96, 143, -4, -13, -24, -36, -50, -69, -96, -143},
    {4, 16, 29, 44, 62, 85, 118, 175, -4, -16, -29, -44, -62, -85, -118, -175},
    {6, 20, 36, 54, 76, 104, 144, 214, -6, -20, -36, -54, -76, -104, -144, -214}};
static const int8_t state_steps[16] = {-1, -1, 0, 0, 1, 2, 2, 3, -1, -1, 0, 0, 1, 2, 2, 3};

static uint8_t rom_byte(const upd7759 *chip, uint32_t offset)
{
    offset &= 0x1ffff;                                   /* seventeen address lines */
    return offset < chip->rom_bytes ? chip->rom[offset] : 0;
}
static uint8_t next_byte(upd7759 *chip) { return chip->mode == STAND_ALONE ? rom_byte(chip, chip->offset++) : chip->fifo; }

static void adpcm(upd7759 *chip, unsigned data)
{
    chip->sample = (int16_t)(chip->sample + steps[chip->adpcm_state][data]);
    const int next = chip->adpcm_state + state_steps[data];
    chip->adpcm_state = (uint8_t)(next < 0 ? 0 : next > 15 ? 15 : next);
}

static void power(upd7759 *chip)                         /* the chip's reset; the pins and the clock stay */
{
    chip->due = UPD7759_NEVER;
    chip->offset = chip->repeat_offset = 0;
    chip->clocks_left = chip->post_clocks = chip->position = 0;
    chip->nibbles_left = 0;
    chip->sample = chip->output = 0;
    chip->drq = chip->state = chip->post_state = 0;
    chip->mode = STAND_ALONE;
    chip->repeat_count = chip->requested = chip->last = chip->header = chip->rate = chip->valid_header = chip->adpcm_state = chip->adpcm_data = 0;
}

static void advance(upd7759 *chip)
{
    switch (chip->state) {
    case IDLE: chip->clocks_left = 4; break;
    case DROP_DRQ:
        chip->drq = 0;
        chip->clocks_left = chip->post_clocks;
        chip->state = chip->post_state;
        break;
    case START:
        chip->requested = chip->mode == STAND_ALONE ? chip->fifo : 0x10;
        chip->clocks_left = 70;
        chip->state = FIRST_REQ;
        break;
    case FIRST_REQ:                                      /* the answer: the number of the last sample */
        chip->drq = 1; chip->clocks_left = 44; chip->state = LAST_SAMPLE;
        break;
    case LAST_SAMPLE:
        chip->last = chip->mode == STAND_ALONE ? rom_byte(chip, 0) : chip->fifo;
        chip->drq = 1; chip->clocks_left = 28; chip->state = chip->requested > chip->last ? IDLE : DUMMY1;
        break;
    case DUMMY1: chip->drq = 1; chip->clocks_left = 32; chip->state = ADDR_MSB; break;
    case ADDR_MSB:
        chip->offset = (uint32_t)(chip->mode == STAND_ALONE ? rom_byte(chip, chip->requested * 2u + 5) : chip->fifo) << 9;
        chip->drq = 1; chip->clocks_left = 44; chip->state = ADDR_LSB;
        break;
    case ADDR_LSB:
        chip->offset |= (uint32_t)(chip->mode == STAND_ALONE ? rom_byte(chip, chip->requested * 2u + 6) : chip->fifo) << 1;
        chip->drq = 1; chip->clocks_left = 36; chip->state = DUMMY2;
        break;
    case DUMMY2:
        ++chip->offset; chip->valid_header = 0;
        chip->drq = 1; chip->clocks_left = 36; chip->state = BLOCK_HEADER;
        break;
    case BLOCK_HEADER:
        if (chip->repeat_count) { --chip->repeat_count; chip->offset = chip->repeat_offset; }
        chip->header = next_byte(chip);
        chip->drq = 1;
        switch (chip->header & 0xc0) {
        case 0x00:                                       /* silence; a zero after a real header ends the sample */
            chip->clocks_left = 1024 * ((chip->header & 0x3f) + 1);
            chip->state = !chip->header && chip->valid_header ? IDLE : BLOCK_HEADER;
            chip->sample = 0; chip->adpcm_state = 0;
            break;
        case 0x40:
            chip->rate = (uint8_t)((chip->header & 0x3f) + 1); chip->nibbles_left = 256; chip->clocks_left = 36; chip->state = NIBBLE_MSN;
            break;
        case 0x80:
            chip->rate = (uint8_t)((chip->header & 0x3f) + 1); chip->clocks_left = 36; chip->state = NIBBLE_COUNT;
            break;
        default:
            chip->repeat_count = (uint8_t)((chip->header & 7) + 1); chip->repeat_offset = chip->offset; chip->clocks_left = 36; chip->state = BLOCK_HEADER;
            break;
        }
        if (chip->header) chip->valid_header = 1;
        break;
    case NIBBLE_COUNT:
        chip->nibbles_left = (uint16_t)(next_byte(chip) + 1);
        chip->drq = 1; chip->clocks_left = 36; chip->state = NIBBLE_MSN;
        break;
    case NIBBLE_MSN:
        chip->adpcm_data = next_byte(chip);
        adpcm(chip, chip->adpcm_data >> 4);
        chip->drq = 1; chip->clocks_left = chip->rate * 4;
        chip->state = --chip->nibbles_left ? NIBBLE_LSN : BLOCK_HEADER;
        break;
    case NIBBLE_LSN:
        adpcm(chip, chip->adpcm_data & 15);
        chip->clocks_left = chip->rate * 4;
        chip->state = --chip->nibbles_left ? NIBBLE_MSN : BLOCK_HEADER;
        break;
    default: break;
    }
    if (chip->drq) {                                     /* /DRQ is dropped 21 clocks later */
        chip->post_state = chip->state;
        chip->post_clocks = chip->clocks_left - 21;      /* negative after a step under 21 clocks: the stand-alone mode gives the time back, as MAME does */
        chip->state = DROP_DRQ;
        chip->clocks_left = 21;
    }
}

/* One output sample of the stand-alone mode, as MAME's stream makes it. */
static void tick(upd7759 *chip)
{
    if (chip->state == IDLE) { chip->output = 0; return; }
    chip->output = chip->sample;
    chip->position += UPD7759_CLOCKS_PER_SAMPLE;
    while (chip->position > 0) {
        int32_t part = chip->position < chip->clocks_left ? chip->position : chip->clocks_left;
        chip->position -= part;
        chip->clocks_left -= part;
        if (chip->clocks_left) continue;
        advance(chip);
        if (chip->state == IDLE) { chip->clocks_left = 0; break; }
    }
}

void upd7759_init(upd7759 *chip, const uint8_t *rom, size_t rom_bytes)
{
    memset(chip, 0, sizeof *chip);
    chip->rom = rom; chip->rom_bytes = rom ? rom_bytes : 0;
    chip->reset = chip->start = chip->md = 1;
    power(chip);
}

void upd7759_run_until(upd7759 *chip, uint64_t clock)
{
    if (clock < chip->clock) return;                     /* the same clock: a change due now is made */
    if (chip->mode == SLAVE) {
        while (chip->due <= clock) {
            const uint64_t at = chip->due;
            const int was = chip->state;
            advance(chip);
            chip->due = chip->state != IDLE || was != IDLE ? at + (uint32_t)(chip->clocks_left > 0 ? chip->clocks_left : 0) : UPD7759_NEVER;
        }
    } else {
        for (uint64_t n = clock / UPD7759_CLOCKS_PER_SAMPLE - chip->clock / UPD7759_CLOCKS_PER_SAMPLE; n; --n) {
            if (chip->state == IDLE) { chip->output = 0; break; }
            tick(chip);
        }
    }
    chip->clock = clock;
}

void upd7759_port_w(upd7759 *chip, uint8_t data) { chip->fifo = data; }

void upd7759_start_w(upd7759 *chip, int level)
{
    const int old = chip->start;
    chip->start = level != 0;
    if (chip->state == IDLE && chip->mode == STAND_ALONE && old && !chip->start && chip->reset) chip->state = START;
}

void upd7759_reset_w(upd7759 *chip, int level)
{
    const int old = chip->reset;
    chip->reset = level != 0;
    if (old && !chip->reset) power(chip);
}

void upd7759_md_w(upd7759 *chip, int level)
{
    const int old = chip->md;
    chip->md = level != 0;
    if (chip->state != IDLE || !chip->reset) return;
    if (old && !chip->md) { chip->mode = SLAVE; chip->state = START; chip->due = chip->clock; }
    else if (!old && chip->md) { chip->mode = STAND_ALONE; chip->due = UPD7759_NEVER; chip->clocks_left = 0; }
}

int upd7759_busy(const upd7759 *chip) { return chip->state != IDLE; }
int upd7759_drq(const upd7759 *chip) { return chip->drq; }
uint64_t upd7759_next_event(const upd7759 *chip) { return chip->mode == SLAVE ? chip->due : UPD7759_NEVER; }
int32_t upd7759_sample(const upd7759 *chip) { return chip->mode == SLAVE ? chip->state == IDLE ? 0 : chip->sample : chip->output; }

#define STATE_MAGIC 0x31445055u                              /* "UPD1" */
static uint8_t *put(uint8_t *at, uint64_t value, unsigned bytes) { for (unsigned n = 0; n < bytes; ++n) *at++ = (uint8_t)(value >> (8 * n)); return at; }
static uint64_t take(const uint8_t **at, unsigned bytes) { uint64_t value = 0; for (unsigned n = 0; n < bytes; ++n) value |= (uint64_t)*(*at)++ << (8 * n); return value; }
#define BYTES(X) X(fifo) X(reset) X(start) X(md) X(drq) X(state) X(post_state) X(mode) X(repeat_count) X(requested) X(last) X(header) X(rate) X(valid_header) \
    X(adpcm_state) X(adpcm_data)

void upd7759_state_get(const upd7759 *chip, uint8_t *block)
{
    memset(block, 0, UPD7759_STATE_BYTES);
    uint8_t *p = put(block, STATE_MAGIC, 4);
    p = put(p, chip->clock, 8); p = put(p, chip->due, 8); p = put(p, chip->offset, 4); p = put(p, chip->repeat_offset, 4);
    p = put(p, (uint32_t)chip->clocks_left, 4); p = put(p, (uint32_t)chip->post_clocks, 4); p = put(p, (uint32_t)chip->position, 4);
    p = put(p, chip->nibbles_left, 2); p = put(p, (uint16_t)chip->sample, 2); p = put(p, (uint16_t)chip->output, 2);
#define X(field) *p++ = chip->field;
    BYTES(X)
#undef X
}

int upd7759_state_set(upd7759 *chip, const uint8_t *block)
{
    const uint8_t *p = block;
    if (take(&p, 4) != STATE_MAGIC) return 0;
    upd7759 next = *chip;
    next.clock = take(&p, 8); next.due = take(&p, 8); next.offset = (uint32_t)take(&p, 4); next.repeat_offset = (uint32_t)take(&p, 4);
    next.clocks_left = (int32_t)take(&p, 4); next.post_clocks = (int32_t)take(&p, 4); next.position = (int32_t)take(&p, 4);
    next.nibbles_left = (uint16_t)take(&p, 2); next.sample = (int16_t)take(&p, 2); next.output = (int16_t)take(&p, 2);
#define X(field) next.field = *p++;
    BYTES(X)
#undef X
    if (next.state >= STATES || next.post_state >= STATES || next.mode > STAND_ALONE || next.adpcm_state > 15 || next.reset > 1 || next.start > 1 ||
        next.md > 1 || next.drq > 1 || next.clocks_left < -21 || next.clocks_left > 1 << 20 || next.position < 0 || next.position > 1 << 10) return 0;
    *chip = next;
    return 1;
}
