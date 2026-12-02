/* The maths chips of Sega's 68000 boards: 315-5248 multiplier, 315-5249 divider, 315-5250 compare timer. Adapted from MAME's src/mame/sega/segaic16_m.cpp
 * (license:BSD-3-Clause, copyright-holders: Aaron Giles; licenses/sega-arcade.md). Shared by the boards that have them (System 16B 171-5797, X Board, Y Board).
 *
 * Each chip is a plain structure; registers are numbered in words, and the mirrors are the board's. A read answers 1 and the word, or 0 when no register is there
 * (`value` is then untouched): the board gives its own open bus, FFFF on the X Board. A saved state is the same bytes on every system. */
#ifndef SEGA_MATH_H
#define SEGA_MATH_H
#include <stddef.h>
#include <stdint.h>

typedef struct { uint16_t reg[2]; } sega_multiplier;
void sega_multiplier_init(sega_multiplier *chip);
#define SEGA_MULTIPLIER_STATE_BYTES 4u
int sega_multiplier_read(const sega_multiplier *chip, unsigned reg, uint16_t *value);          /* 0 to 3: the two factors, the product */
void sega_multiplier_write(sega_multiplier *chip, unsigned reg, uint16_t data, uint16_t mask);
void sega_multiplier_state_get(const sega_multiplier *chip, uint8_t *block);
int sega_multiplier_state_set(sega_multiplier *chip, const uint8_t *block);                    /* 1 */

typedef struct { uint16_t reg[8]; } sega_divider;
void sega_divider_init(sega_divider *chip);
#define SEGA_DIVIDER_STATE_BYTES 16u
int sega_divider_read(const sega_divider *chip, unsigned reg, uint16_t *value);                /* 0 to 15, eight of them */
void sega_divider_write(sega_divider *chip, unsigned reg, uint16_t data, uint16_t mask);       /* from 8: divides, 12 to 15 unsigned */
void sega_divider_state_get(const sega_divider *chip, uint8_t *block);
int sega_divider_state_set(sega_divider *chip, const uint8_t *block);                          /* 1 */

/* Compares a value with two bounds, counts pulses of a pin, and is the sound latch. `interrupt` is the level of the line to the 68000. A byte for the sound
 * processor is given to `to_sound`: the board brings the sound processor up to the moment, then calls ..._sound_arrived, which is 1 when the line to the
 * sound processor rises. */
typedef struct {
    void (*interrupt)(void *context, int asserted);          /* may be NULL */
    void (*to_sound)(void *context, uint8_t data);           /* may be NULL */
    void *context;
    /* Saved. */
    uint16_t reg[16], counter;
    uint8_t bit, clock, sound_line;
} sega_compare_timer;
#define SEGA_COMPARE_TIMER_STATE_BYTES 38u
void sega_compare_timer_init(sega_compare_timer *chip, void (*interrupt)(void *, int), void (*to_sound)(void *, uint8_t), void *context);
void sega_compare_timer_clock(sega_compare_timer *chip, int level);                            /* counts on the rise */
int sega_compare_timer_read(sega_compare_timer *chip, unsigned reg, uint16_t *value);          /* 0 to 15; 9 and 13 acknowledge, and nothing answers */
void sega_compare_timer_write(sega_compare_timer *chip, unsigned reg, uint16_t data, uint16_t mask);
int sega_compare_timer_sound_arrived(sega_compare_timer *chip, uint8_t data);
uint8_t sega_compare_timer_sound_read(sega_compare_timer *chip);                               /* drops the line */
void sega_compare_timer_state_get(const sega_compare_timer *chip, uint8_t *block);
/* 0: refused, nothing changed. No callback is called: the line to the 68000 is the board's to keep. */
int sega_compare_timer_state_set(sega_compare_timer *chip, const uint8_t *block);
#endif
