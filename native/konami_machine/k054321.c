/* See k054321.h for the source and the licence. */
#include "konami_internal.h"
#include "k054321.h"
#include "konami_volumes.h"

void k054321_reset(k054321 *chip) { memset(chip, 0, sizeof *chip); chip->muted = 1; }
void k054321_mute(k054321 *chip, uint8_t muted) { if (muted != chip->muted) { konami_sound_until_now(); chip->muted = muted; } }

void k054321_write(k054321 *chip, unsigned reg, uint8_t value)
{
    switch (reg) {
    case 0x0: konami_sound_until_now(); chip->speakers = value; break;
    case 0x2: konami_sound_until_now(); chip->volume = 0; break;
    case 0x3: konami_sound_until_now(); if (value && chip->volume < 64) chip->volume++; break;
    case 0x6: case 0x7: konami_catch_up_sound(); chip->latch[reg & 1] = value; break;
    default: break;
    }
}

void k054321_master(const k054321 *chip, int64_t mixed[2])
{
    const uint32_t gain = chip->muted ? 0 : k054321_volume[chip->volume];
    for (int side = 0; side < 2; side++) mixed[side] = chip->speakers & (2 >> side) ? (mixed[side] >> 8) * gain >> 8 : 0;
}

void k054321_walk(k054321 *chip, walk *w) { block(w, chip->latch, 3); FIELD(chip->volume, 1); FIELD(chip->speakers, 1); FIELD(chip->muted, 1); }
int k054321_plausible(const k054321 *chip) { return chip->volume <= 64 && chip->muted <= 1; }
