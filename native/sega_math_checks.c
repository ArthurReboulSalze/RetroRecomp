/* Checks of native/sega_arcade/sega_math, built by tools/sega_math_selftest.py. Not part of any game. MIT, Retro-Recomp.
 * Expected values are worked out by hand from the registers' description, not copied from a run. */
#include <stdio.h>
#include <string.h>
#include "sega_math.h"

static int failures, line, line_changes, sound = -1;
static void check(int right, const char *what) { if (!right) { printf("FAIL %s\n", what); ++failures; } }
static void interrupt(void *context, int asserted) { *(int *)context += 1; line = asserted; ++line_changes; }
static void to_sound(void *context, uint8_t data) { (void)context; sound = data; }
static uint32_t random_state = 2463534242u;
static uint32_t next_random(void) { random_state ^= random_state << 13; random_state ^= random_state >> 17; return random_state ^= random_state << 5; }

static unsigned mul(const sega_multiplier *chip, unsigned reg) { uint16_t v = 0xeeee; return sega_multiplier_read(chip, reg, &v) ? v : 0x10000u | v; }
static unsigned quo(const sega_divider *chip, unsigned reg) { uint16_t v = 0xeeee; return sega_divider_read(chip, reg, &v) ? v : 0x10000u | v; }
static unsigned cmp(sega_compare_timer *chip, unsigned reg) { uint16_t v = 0xeeee; return sega_compare_timer_read(chip, reg, &v) ? v : 0x10000u | v; }
static void divide(sega_divider *chip, uint32_t dividend, uint16_t divisor, unsigned from)
{
    sega_divider_write(chip, 0, (uint16_t)(dividend >> 16), 0xffff);
    sega_divider_write(chip, 1, (uint16_t)dividend, 0xffff);
    sega_divider_write(chip, from + 2, divisor, 0xffff);
}

int main(void)
{
    sega_multiplier m; sega_divider d; sega_compare_timer t, u;
    uint8_t block[64], again[64];
    int calls = 0;

    sega_multiplier_init(&m);
    sega_multiplier_write(&m, 0, 0xfffe, 0xffff);                        /* -2 x 3: the product is signed, high word first */
    sega_multiplier_write(&m, 3, 3, 0xffff);                             /* only the lowest address line counts on a write */
    check(mul(&m, 0) == 0xfffe && mul(&m, 1) == 3 && mul(&m, 2) == 0xffff && mul(&m, 3) == 0xfffa, "the product of -2 and 3");
    sega_multiplier_write(&m, 1, 0x1200, 0xff00);
    check(mul(&m, 1) == 0x1203, "a byte write keeps the other byte");
    sega_multiplier_write(&m, 0, 0x8000, 0xffff); sega_multiplier_write(&m, 1, 0x8000, 0xffff);
    check(mul(&m, 2) == 0x4000 && mul(&m, 3) == 0, "the largest product");

    sega_divider_init(&d);
    divide(&d, 100, 7, 8);
    check(quo(&d, 4) == 14 && quo(&d, 5) == 2 && quo(&d, 6) == 0, "100 / 7");
    divide(&d, (uint32_t)-100, 7, 8);
    check(quo(&d, 4) == 0xfff2 && quo(&d, 5) == 0xfffe && quo(&d, 6) == 0, "-100 / 7: towards zero, the remainder has the dividend's sign");
    divide(&d, 0x100000, 2, 8);                                          /* 524288: too large for 16 bits; the remainder is that of the clamped quotient */
    check(quo(&d, 4) == 0x7fff && quo(&d, 6) == 0x8000 && quo(&d, 5) == ((0x100000u - 2u * 32767u) & 0xffff), "an overflow clamps and is flagged");
    divide(&d, 5, 0, 8);
    check(quo(&d, 4) == 5 && quo(&d, 5) == 5 && quo(&d, 6) == 0x4000, "a divide by zero is flagged and gives the dividend");
    divide(&d, 0x80000000u, 0xffff, 8);
    check(quo(&d, 4) == 0x7fff && quo(&d, 6) == 0x8000, "the most negative number by -1");
    divide(&d, 0xfffffff0u, 0x10, 12);
    check(quo(&d, 4) == 0x0fff && quo(&d, 5) == 0xffff && quo(&d, 6) == 0, "unsigned: a 32-bit quotient");
    const unsigned before = quo(&d, 4);
    divide(&d, 4, 2, 0);
    check(quo(&d, 4) == before && quo(&d, 2) == 2, "under 8 nothing is divided");
    check(quo(&d, 3) == 0x1eeee && quo(&d, 7) == 0x1eeee && quo(&d, 8) == 0, "two registers answer nothing, and 8 is 0 again");

    sega_compare_timer_init(&t, interrupt, to_sound, &calls);
    sega_compare_timer_write(&t, 0, 100, 0xffff); sega_compare_timer_write(&t, 1, 0xfff6, 0xffff);       /* bounds 100 and -10, in either order */
    sega_compare_timer_write(&t, 2, 50, 0xffff);
    check(cmp(&t, 7) == 50 && cmp(&t, 3) == 0 && cmp(&t, 4) == 1, "inside the bounds: kept, and noted in the history");
    sega_compare_timer_write(&t, 2, 101, 0xffff);
    check(cmp(&t, 7) == 100 && cmp(&t, 3) == 0x4000 && cmp(&t, 4) == 1, "above");
    sega_compare_timer_write(&t, 2, 0xfff0, 0xffff);
    check(cmp(&t, 7) == 0xfff6 && cmp(&t, 3) == 0x8000, "below");
    sega_compare_timer_write(&t, 2, 0xfff6, 0xffff);
    check(cmp(&t, 4) == 9, "the fourth comparison is bit 3 of the history");
    sega_compare_timer_write(&t, 6, 0, 0xffff); check(cmp(&t, 4) == 9 && cmp(&t, 6) == 0 && cmp(&t, 5) == 0xfff6, "register 6 compares without the history; 5 and 6 read the second bound and the value");
    sega_compare_timer_write(&t, 4, 0xffff, 0xffff); check(cmp(&t, 4) == 0, "a write clears the history");
    check(cmp(&t, 8) == 0x1eeee && cmp(&t, 11) == 0x1eeee, "registers that answer nothing");
    sega_compare_timer_write(&t, 8, 0xffd, 0xffff); t.counter = 0xffd;
    for (int n = 0; n < 3; ++n) { sega_compare_timer_clock(&t, 1); sega_compare_timer_clock(&t, 1); sega_compare_timer_clock(&t, 0); }
    check(t.counter == 0xffd && !line_changes, "stopped: the pulses count nothing");
    sega_compare_timer_write(&t, 10, 1, 0xffff);
    for (int n = 0; n < 2; ++n) { sega_compare_timer_clock(&t, 1); sega_compare_timer_clock(&t, 0); }
    check(t.counter == 0xfff && !line, "two rises");
    sega_compare_timer_clock(&t, 1); check(t.counter == 0xffd && line == 1 && calls == 1, "the next one interrupts and reloads");
    check(cmp(&t, 13) == 0x1eeee && !line, "a read of 13 acknowledges");
    sega_compare_timer_write(&t, 15, 0x1234, 0xffff); check(sound == 0x34, "a byte for the sound processor goes to the board");
    check(sega_compare_timer_sound_arrived(&t, 0x34) == 1 && sega_compare_timer_sound_arrived(&t, 0x35) == 0, "its line rises once");
    check(sega_compare_timer_sound_read(&t) == 0x35 && sega_compare_timer_sound_arrived(&t, 1) == 1, "a read drops it");

    for (int n = 0; n < 3000; ++n) {
        sega_compare_timer_write(&t, next_random() & 15, (uint16_t)next_random(), next_random() & 1 ? 0xffff : 0x00ff);
        sega_compare_timer_clock(&t, next_random() & 1);
        if (next_random() & 1) sega_compare_timer_sound_arrived(&t, (uint8_t)next_random());
    }
    sega_compare_timer_state_get(&t, block);
    sega_compare_timer_init(&u, interrupt, to_sound, &calls);
    check(sega_compare_timer_state_set(&u, block), "a state is accepted");
    sega_compare_timer_state_get(&u, again);
    check(!memcmp(block, again, SEGA_COMPARE_TIMER_STATE_BYTES) && u.counter == t.counter && u.bit == t.bit, "a loaded timer is the saved one");
    block[35] = 2; check(!sega_compare_timer_state_set(&u, block), "a damaged state is refused");
    sega_divider_state_get(&d, block); sega_divider e; sega_divider_init(&e); sega_divider_state_set(&e, block); check(!memcmp(&d, &e, sizeof d), "the divider's state");
    sega_multiplier_state_get(&m, block); sega_multiplier k; sega_multiplier_init(&k); sega_multiplier_state_set(&k, block); check(!memcmp(&m, &k, sizeof m), "the multiplier's state");
    puts(failures ? "FAIL" : "PASS");
    return failures ? 1 : 0;
}
