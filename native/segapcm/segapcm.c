/* license:BSD-3-Clause
 * copyright-holders:Hiromitsu Shioya,Olivier Galibert
 * Adapted to C from MAME's src/devices/sound/segapcm.cpp at 61a222977fd29f22ce11fbea3f7c290fd7ced091; see segapcm.h. */
#include "segapcm.h"
#include <string.h>

void segapcm_init(segapcm *chip, const uint8_t *rom, size_t rom_bytes, unsigned bank_shift, unsigned bank_mask)
{
    memset(chip, 0, sizeof *chip);
    chip->rom = rom;
    chip->rom_bytes = rom_bytes;
    chip->bank_shift = bank_shift;
    chip->bank_mask = bank_mask;
    for (unsigned n = 0; n < SEGAPCM_VOICES; ++n) chip->voice[n] = (segapcm_voice){0xffff00, 0xffff, 0xff, 0xff, 0xff, 0xff, 0xff};
    memset(chip->ram, 0xff, sizeof chip->ram);
}

/* Voice n has its registers at 8n+2 to 8n+7 and at 8n+84h to 8n+86h. */
uint8_t segapcm_read(const segapcm *chip, uint8_t reg)
{
    const segapcm_voice *v = &chip->voice[reg >> 3 & 15];
    switch (reg & 0x87) {
    case 0x02: return v->left;
    case 0x03: return v->right;
    case 0x04: return (uint8_t)v->loop;
    case 0x05: return (uint8_t)(v->loop >> 8);
    case 0x06: return v->end;
    case 0x07: return v->step;
    case 0x84: return (uint8_t)(v->address >> 8);
    case 0x85: return (uint8_t)(v->address >> 16);
    case 0x86: return v->control;
    default: return chip->ram[reg];
    }
}

void segapcm_write(segapcm *chip, uint8_t reg, uint8_t data)
{
    segapcm_voice *v = &chip->voice[reg >> 3 & 15];
    switch (reg & 0x87) {
    case 0x02: v->left = data; break;
    case 0x03: v->right = data; break;
    case 0x04: v->loop = (uint16_t)((v->loop & 0xff00) | data); break;
    case 0x05: v->loop = (uint16_t)((v->loop & 0x00ff) | data << 8); break;
    case 0x06: v->end = data; break;
    case 0x07: v->step = data; break;
    case 0x84: v->address = (v->address & 0xff00ff) | (uint32_t)data << 8; break;
    case 0x85: v->address = (v->address & 0x00ffff) | (uint32_t)data << 16; break;
    case 0x86: v->control = data; break;
    default: chip->ram[reg] = data; break;
    }
}

void segapcm_generate(segapcm *chip, int32_t *left, int32_t *right)
{
    int32_t l = 0, r = 0;
    for (unsigned n = 0; n < SEGAPCM_VOICES; ++n) {
        segapcm_voice *v = &chip->voice[n];
        if (v->control & 1) {                                /* off: the fraction is lost */
            v->address &= 0xffff00;
            continue;
        }
        /* Past the end page: stop, or go to the loop point. The page `end` itself is played: MAME 0.289 (2026-06) ends before it, a regression MAME corrected on
         * 6 August 2026 (f5149345d9), before the pinned revision. A comparison with that program differs there. */
        if (v->address >> 16 == ((v->end + 1u) & 0xff)) {
            if (v->control & 2) { v->control |= 1; continue; }
            v->address = (uint32_t)v->loop << 8;
        }
        const uint32_t at = ((uint32_t)(v->control & chip->bank_mask) << chip->bank_shift) + (v->address >> 8);
        const int32_t sample = (int32_t)chip->rom[at & (chip->rom_bytes - 1u)] - 0x80;
        l += sample * (v->left & 0x7f);
        r += sample * (v->right & 0x7f);
        v->address = (v->address + v->step) & 0xffffff;
    }
    *left = l;
    *right = r;
}

#define STATE_MAGIC 0x31435053u                              /* "SPC1" */
static uint8_t *put(uint8_t *at, uint32_t value, unsigned bytes) { for (unsigned n = 0; n < bytes; ++n) *at++ = (uint8_t)(value >> (8 * n)); return at; }
static uint32_t take(const uint8_t **at, unsigned bytes) { uint32_t value = 0; for (unsigned n = 0; n < bytes; ++n) value |= (uint32_t)*(*at)++ << (8 * n); return value; }

void segapcm_state_get(const segapcm *chip, uint8_t *block)
{
    uint8_t *p = put(block, STATE_MAGIC, 4);
    for (unsigned n = 0; n < SEGAPCM_VOICES; ++n) {
        const segapcm_voice *v = &chip->voice[n];
        p = put(p, v->address, 4); p = put(p, v->loop, 2); p = put(p, v->end, 1); p = put(p, v->step, 1);
        p = put(p, v->left, 1); p = put(p, v->right, 1); p = put(p, v->control, 1); p = put(p, 0, 1);
    }
    memcpy(p, chip->ram, sizeof chip->ram);
}

int segapcm_state_set(segapcm *chip, const uint8_t *block)
{
    const uint8_t *p = block;
    if (take(&p, 4) != STATE_MAGIC) return 0;
    for (unsigned n = 0; n < SEGAPCM_VOICES; ++n) if (block[4 + 12 * n + 3] || block[4 + 12 * n + 11]) return 0;
    for (unsigned n = 0; n < SEGAPCM_VOICES; ++n) {
        segapcm_voice *v = &chip->voice[n];
        v->address = take(&p, 4); v->loop = (uint16_t)take(&p, 2); v->end = (uint8_t)take(&p, 1); v->step = (uint8_t)take(&p, 1);
        v->left = (uint8_t)take(&p, 1); v->right = (uint8_t)take(&p, 1); v->control = (uint8_t)take(&p, 1); ++p;
    }
    memcpy(chip->ram, p, sizeof chip->ram);
    return 1;
}
