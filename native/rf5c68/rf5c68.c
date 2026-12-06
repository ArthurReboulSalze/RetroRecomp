/* license:BSD-3-Clause
 * copyright-holders:Olivier Galibert,Aaron Giles
 * Adapted to C from MAME's src/devices/sound/rf5c68.cpp at 61a222977fd29f22ce11fbea3f7c290fd7ced091; see rf5c68.h. */
#include "rf5c68.h"
#include <string.h>

void rf5c68_init(rf5c68 *chip) { memset(chip, 0, sizeof *chip); }

void rf5c68_write(rf5c68 *chip, unsigned reg, uint8_t data)
{
    rf5c68_channel *channel = &chip->channel[chip->channel_bank];
    switch (reg) {
    case 0: channel->envelope = data; break;
    case 1: channel->pan = data; break;
    case 2: channel->step = (uint16_t)((channel->step & 0xff00) | data); break;
    case 3: channel->step = (uint16_t)((channel->step & 0x00ff) | data << 8); break;
    case 4: channel->loop = (uint16_t)((channel->loop & 0xff00) | data); break;
    case 5: channel->loop = (uint16_t)((channel->loop & 0x00ff) | data << 8); break;
    case 6:
        channel->start = data;
        if (!channel->enable) channel->address = (uint32_t)data << 19;
        break;
    case 7:
        chip->enable = data >> 7;
        if (data & 0x40) chip->channel_bank = data & 7;
        else chip->memory_bank = (uint16_t)((data & 15) << 12);
        break;
    case 8:                                              /* one bit per channel, 0: on */
        for (unsigned n = 0; n < 8; ++n) {
            chip->channel[n].enable = !(data >> n & 1);
            if (!chip->channel[n].enable) chip->channel[n].address = (uint32_t)chip->channel[n].start << 19;
        }
        break;
    default: break;
    }
}

uint8_t rf5c68_memory_read(const rf5c68 *chip, unsigned offset) { return chip->ram[chip->memory_bank | (offset & 0xfff)]; }
void rf5c68_memory_write(rf5c68 *chip, unsigned offset, uint8_t data) { chip->ram[chip->memory_bank | (offset & 0xfff)] = data; }

static int32_t output(int32_t mix)
{
    mix &= ~63;                                          /* ten bits of output */
    return mix < -32768 ? -32768 : mix > 32767 ? 32767 : mix;
}

void rf5c68_generate(rf5c68 *chip, int32_t *left, int32_t *right)
{
    int32_t mix[2] = {0, 0};
    if (chip->enable)
        for (unsigned n = 0; n < 8; ++n) {
            rf5c68_channel *channel = &chip->channel[n];
            if (!channel->enable) continue;
            int32_t sample = chip->ram[channel->address >> 11 & 0xffff];
            if (sample == 0xff) {                        /* the end mark: go to the loop point, and stay silent there if it is a mark too */
                channel->address = (uint32_t)channel->loop << 11;
                sample = chip->ram[channel->address >> 11 & 0xffff];
                if (sample == 0xff) continue;
            }
            channel->address += channel->step;
            const int32_t volume[2] = {(channel->pan & 15) * channel->envelope, (channel->pan >> 4) * channel->envelope};
            for (unsigned side = 0; side < 2; ++side) {
                const int32_t part = ((sample & 0x7f) * volume[side]) >> 5;
                mix[side] += sample & 0x80 ? part : -part;
            }
        }
    *left = output(mix[0]);
    *right = output(mix[1]);
}

#define STATE_MAGIC 0x31435052u                              /* "RPC1" */
static uint8_t *put(uint8_t *at, uint32_t value, unsigned bytes) { for (unsigned n = 0; n < bytes; ++n) *at++ = (uint8_t)(value >> (8 * n)); return at; }
static uint32_t take(const uint8_t **at, unsigned bytes) { uint32_t value = 0; for (unsigned n = 0; n < bytes; ++n) value |= (uint32_t)*(*at)++ << (8 * n); return value; }

void rf5c68_state_get(const rf5c68 *chip, uint8_t *block)
{
    uint8_t *p = put(block, STATE_MAGIC, 4);
    for (unsigned n = 0; n < 8; ++n) {
        const rf5c68_channel *c = &chip->channel[n];
        p = put(p, c->address, 4); p = put(p, c->step, 2); p = put(p, c->loop, 2);
        p = put(p, c->enable, 1); p = put(p, c->envelope, 1); p = put(p, c->pan, 1); p = put(p, c->start, 1); p = put(p, 0, 2);
    }
    p = put(p, chip->memory_bank, 2); p = put(p, chip->channel_bank, 1); p = put(p, chip->enable, 1);
    memcpy(p, chip->ram, sizeof chip->ram);
}

int rf5c68_state_set(rf5c68 *chip, const uint8_t *block)
{
    const uint8_t *p = block;
    if (take(&p, 4) != STATE_MAGIC) return 0;
    for (unsigned n = 0; n < 8; ++n) if (block[4 + 14 * n + 8] > 1) return 0;
    const uint8_t *tail = block + 4 + 8 * 14;
    if ((tail[0] & 0xff) || (tail[1] & 0x0f) || tail[2] > 7 || tail[3] > 1) return 0;
    for (unsigned n = 0; n < 8; ++n) {
        rf5c68_channel *c = &chip->channel[n];
        c->address = take(&p, 4); c->step = (uint16_t)take(&p, 2); c->loop = (uint16_t)take(&p, 2);
        c->enable = (uint8_t)take(&p, 1); c->envelope = (uint8_t)take(&p, 1); c->pan = (uint8_t)take(&p, 1); c->start = (uint8_t)take(&p, 1);
        p += 2;
    }
    chip->memory_bank = (uint16_t)take(&p, 2); chip->channel_bank = (uint8_t)take(&p, 1); chip->enable = (uint8_t)take(&p, 1);
    memcpy(chip->ram, p, sizeof chip->ram);
    return 1;
}
