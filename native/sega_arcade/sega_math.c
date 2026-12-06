/* license:BSD-3-Clause
 * copyright-holders:Aaron Giles
 * Adapted to C from MAME's src/mame/sega/segaic16_m.cpp at 61a222977fd29f22ce11fbea3f7c290fd7ced091; see sega_math.h. */
#include "sega_math.h"
#include <string.h>

static void put(uint16_t *reg, uint16_t data, uint16_t mask) { *reg = (uint16_t)((*reg & ~mask) | (data & mask)); }

void sega_multiplier_init(sega_multiplier *chip) { memset(chip, 0, sizeof *chip); }
static uint8_t *put_words(uint8_t *at, const uint16_t *words, unsigned count) { for (unsigned n = 0; n < count; ++n) { *at++ = (uint8_t)words[n]; *at++ = (uint8_t)(words[n] >> 8); } return at; }
static const uint8_t *take_words(const uint8_t *at, uint16_t *words, unsigned count) { for (unsigned n = 0; n < count; ++n, at += 2) words[n] = (uint16_t)(at[0] | at[1] << 8); return at; }

int sega_multiplier_read(const sega_multiplier *chip, unsigned reg, uint16_t *value)
{
    const uint32_t product = (uint32_t)((int32_t)(int16_t)chip->reg[0] * (int16_t)chip->reg[1]);
    switch (reg & 3) { case 0: *value = chip->reg[0]; break; case 1: *value = chip->reg[1]; break; case 2: *value = (uint16_t)(product >> 16); break; default: *value = (uint16_t)product; break; }
    return 1;
}
void sega_multiplier_write(sega_multiplier *chip, unsigned reg, uint16_t data, uint16_t mask) { put(&chip->reg[reg & 1], data, mask); }
void sega_multiplier_state_get(const sega_multiplier *chip, uint8_t *block) { put_words(block, chip->reg, 2); }
int sega_multiplier_state_set(sega_multiplier *chip, const uint8_t *block) { take_words(block, chip->reg, 2); return 1; }

void sega_divider_init(sega_divider *chip) { memset(chip, 0, sizeof *chip); }
int sega_divider_read(const sega_divider *chip, unsigned reg, uint16_t *value)
{
    reg &= 7;
    if (reg == 3 || reg == 7) return 0;
    *value = chip->reg[reg];
    return 1;
}
void sega_divider_state_get(const sega_divider *chip, uint8_t *block) { put_words(block, chip->reg, 8); }
int sega_divider_state_set(sega_divider *chip, const uint8_t *block) { take_words(block, chip->reg, 8); return 1; }
static void divide(sega_divider *chip, int is_unsigned)
{
    const uint32_t dividend = (uint32_t)chip->reg[0] << 16 | chip->reg[1];
    chip->reg[6] = chip->reg[2] ? 0 : 0x4000;
    if (is_unsigned) {
        const uint32_t quotient = chip->reg[2] ? dividend / chip->reg[2] : dividend;
        chip->reg[4] = (uint16_t)(quotient >> 16);
        chip->reg[5] = (uint16_t)quotient;
        return;
    }
    const int32_t divisor = (int16_t)chip->reg[2];
    int64_t quotient = divisor ? (int64_t)(int32_t)dividend / divisor : (int32_t)dividend;
    if (quotient < -32768) { quotient = -32768; chip->reg[6] |= 0x8000; }
    else if (quotient > 32767) { quotient = 32767; chip->reg[6] |= 0x8000; }
    chip->reg[4] = (uint16_t)quotient;
    chip->reg[5] = (uint16_t)((int64_t)(int32_t)dividend - quotient * divisor);
}
void sega_divider_write(sega_divider *chip, unsigned reg, uint16_t data, uint16_t mask)
{
    if ((reg & 3) != 3) put(&chip->reg[reg & 3], data, mask);
    if (reg & 8) divide(chip, reg >> 2 & 1);
}

void sega_compare_timer_init(sega_compare_timer *chip, void (*interrupt)(void *, int), void (*to_sound)(void *, uint8_t), void *context)
{
    memset(chip, 0, sizeof *chip);
    chip->interrupt = interrupt;
    chip->to_sound = to_sound;
    chip->context = context;
}
static void line(sega_compare_timer *chip, int asserted) { if (chip->interrupt) chip->interrupt(chip->context, asserted); }
void sega_compare_timer_clock(sega_compare_timer *chip, int level)
{
    if (chip->clock == (level != 0)) return;
    chip->clock = level != 0;
    if (!chip->clock) return;
    const unsigned before = chip->counter;
    if (chip->reg[10] & 1) chip->counter = (uint16_t)((chip->counter + 1) & 0xfff);
    if (before == 0xfff) { line(chip, 1); chip->counter = chip->reg[8] & 0xfff; }      /* whether it counts or not */
}
static void compare(sega_compare_timer *chip, int history)
{
    const int16_t a = (int16_t)chip->reg[0], b = (int16_t)chip->reg[1], value = (int16_t)chip->reg[2];
    const int16_t low = a < b ? a : b, high = a > b ? a : b;
    chip->reg[7] = (uint16_t)(value < low ? low : value > high ? high : value);
    chip->reg[3] = value < low ? 0x8000 : value > high ? 0x4000 : 0;
    if (history) {
        if (!chip->reg[3] && chip->bit < 16) chip->reg[4] |= (uint16_t)(1u << chip->bit);
        ++chip->bit;
    }
}
int sega_compare_timer_read(sega_compare_timer *chip, unsigned reg, uint16_t *value)
{
    switch (reg & 15) {
    case 0: case 1: case 2: case 3: case 4: case 7: *value = chip->reg[reg & 15]; return 1;
    case 5: *value = chip->reg[1]; return 1;
    case 6: *value = chip->reg[2]; return 1;
    case 9: case 13: line(chip, 0); return 0;
    default: return 0;
    }
}
void sega_compare_timer_write(sega_compare_timer *chip, unsigned reg, uint16_t data, uint16_t mask)
{
    switch (reg & 15) {
    case 0: case 1: put(&chip->reg[reg & 15], data, mask); compare(chip, 0); break;
    case 2: put(&chip->reg[2], data, mask); compare(chip, 1); break;
    case 4: chip->reg[4] = 0; chip->bit = 0; break;
    case 6: put(&chip->reg[2], data, mask); compare(chip, 0); break;
    case 8: case 12: put(&chip->reg[8], data, mask); break;
    case 9: case 13: line(chip, 0); break;
    case 10: case 14: put(&chip->reg[10], data, mask); break;
    case 11: case 15: if (chip->to_sound) chip->to_sound(chip->context, (uint8_t)data); break;
    default: break;
    }
}
int sega_compare_timer_sound_arrived(sega_compare_timer *chip, uint8_t data)
{
    const int rises = !chip->sound_line;
    chip->reg[11] = data;
    chip->sound_line = 1;
    return rises;
}
uint8_t sega_compare_timer_sound_read(sega_compare_timer *chip)
{
    chip->sound_line = 0;
    return (uint8_t)chip->reg[11];
}
void sega_compare_timer_state_get(const sega_compare_timer *chip, uint8_t *block)
{
    uint8_t *p = put_words(put_words(block, chip->reg, 16), &chip->counter, 1);
    *p++ = chip->bit; *p++ = chip->clock; *p++ = chip->sound_line; *p = 0;
}
int sega_compare_timer_state_set(sega_compare_timer *chip, const uint8_t *block)
{
    if (block[35] > 1 || block[36] > 1 || block[37]) return 0;
    const uint8_t *p = take_words(take_words(block, chip->reg, 16), &chip->counter, 1);
    chip->bit = p[0]; chip->clock = p[1]; chip->sound_line = p[2];
    return 1;
}
