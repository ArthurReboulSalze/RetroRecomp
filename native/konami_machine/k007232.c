/* Konami 007232. See k007232.h for the source and the licence. */
#include "k007232.h"
#include <string.h>

void k007232_init(k007232 *chip, const uint8_t *rom, size_t rom_size)
{
    memset(chip, 0, sizeof *chip);
    chip->rom = rom; chip->rom_size = rom_size;
    for (int i = 0; i < 2; i++) { chip->voice[i].counter = 0x1000; chip->voice[i].volume[i] = 255; }
}

static uint32_t limit(const k007232 *chip) { return chip->rom_size < 0x20000 ? (uint32_t)chip->rom_size : 0x20000u; }

static uint8_t sample_at(const k007232 *chip, const k007232_voice *voice, uint32_t address)
{
    const size_t at = (size_t)voice->bank + address;
    return at < chip->rom_size ? chip->rom[at] : 0;
}

static void start(k007232 *chip, int number)
{
    k007232_voice *voice = &chip->voice[number];
    if (voice->start >= limit(chip)) return;
    voice->playing = 1; voice->address = voice->start; voice->counter = 0x1000;
}

int k007232_write(k007232 *chip, unsigned offset, uint8_t value)
{
    offset &= 15;
    chip->registers[offset] = value;
    if (offset == 12) return 1;
    if (offset > 12) return 0;                          /* 13: the loop flags, read by the voices */
    const int number = offset >= 6;
    const uint8_t *r = chip->registers + (number ? 6 : 0);
    k007232_voice *voice = &chip->voice[number];
    switch (offset - (number ? 6u : 0u)) {
    case 0: case 1: voice->step = (r[1] & 15u) << 8 | r[0]; break;             /* bits 4 and 5 of the second, a divider, are not modelled */
    case 2: case 3: case 4: voice->start = (r[4] & 1u) << 16 | (uint32_t)r[3] << 8 | r[2]; break;
    default: start(chip, number); break;
    }
    return 0;
}

uint8_t k007232_read(k007232 *chip, unsigned offset)
{
    if (offset == 5 || offset == 11) start(chip, offset == 11);
    return 0;
}

void k007232_set_volume(k007232 *chip, int voice, int output_a, int output_b)
{
    chip->voice[voice].volume[0] = output_a; chip->voice[voice].volume[1] = output_b;
}

void k007232_set_bank(k007232 *chip, int bank_a, int bank_b)
{
    chip->voice[0].bank = (uint32_t)bank_a << 17; chip->voice[1].bank = (uint32_t)bank_b << 17;
}

void k007232_sample(k007232 *chip, int32_t *output_a, int32_t *output_b)
{
    *output_a = *output_b = 0;
    for (int i = 0; i < 2; i++) {
        k007232_voice *voice = &chip->voice[i];
        if (!voice->playing) continue;
        uint32_t address = voice->address & 0x1ffff;
        while (voice->counter <= (int32_t)voice->step) {
            if (address >= limit(chip) || sample_at(chip, voice, address++) & 0x80) {          /* bit 7 ends a sample */
                if (!(chip->registers[13] >> i & 1)) { voice->playing = 0; break; }
                address = voice->start;
            }
            voice->counter += 0x1000 - (int32_t)voice->step;
        }
        voice->address = address;
        if (!voice->playing) break;                     /* as MAME's loop: the second voice waits for the next sample */
        voice->counter -= 32;
        const int32_t level = (sample_at(chip, voice, address) & 0x7f) - 0x40;
        *output_a += level * voice->volume[0] * 2;
        *output_b += level * voice->volume[1] * 2;
    }
}
