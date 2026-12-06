/* Checks of native/rf5c68 and native/sega_arcade/sega_io_5296, built by tools/sega_chips_selftest.py. Not part of any game. MIT, Retro-Recomp.
 * Expected values are worked out by hand from the registers' description, not copied from a run. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "rf5c68.h"
#include "sega_io_5296.h"

static int failures;
static void check(int right, const char *what) { if (!right) { printf("FAIL %s\n", what); ++failures; } }
static uint32_t random_state = 2463534242u;
static uint32_t next_random(void) { random_state ^= random_state << 13; random_state ^= random_state >> 17; return random_state ^= random_state << 5; }

static void pcm(void)
{
    static rf5c68 chip, copy;
    static uint8_t block[RF5C68_STATE_BYTES], again[RF5C68_STATE_BYTES];
    int32_t l, r;
    rf5c68_init(&chip);
    rf5c68_write(&chip, 7, 0x83);                                        /* on, window on bank 3 */
    rf5c68_memory_write(&chip, 0x005, 0x77);
    check(chip.ram[0x3005] == 0x77 && rf5c68_memory_read(&chip, 0x1005) == 0x77, "the 4 KiB window follows its bank");
    rf5c68_write(&chip, 7, 0x80);
    static const uint8_t samples[] = {0x80 | 64, 64, 0x80 | 126, 0xff};  /* +64, -64, +126 (+127 is the end mark), the end */
    for (unsigned n = 0; n < 4; ++n) rf5c68_memory_write(&chip, 0x200 + n, samples[n]);
    rf5c68_memory_write(&chip, 0x300, 0x80 | 10);
    rf5c68_write(&chip, 7, 0xc2);                                        /* on, channel 2 */
    rf5c68_write(&chip, 0, 0x80); rf5c68_write(&chip, 1, 0x1f);          /* envelope 128, left 15, right 1 */
    rf5c68_write(&chip, 2, 0x00); rf5c68_write(&chip, 3, 0x08);          /* step 0x800: one byte a sample */
    rf5c68_write(&chip, 4, 0x00); rf5c68_write(&chip, 5, 0x03);          /* loop at 0x300 */
    rf5c68_write(&chip, 6, 0x02);                                        /* start at 0x200 */
    rf5c68_generate(&chip, &l, &r);
    check(!l && !r && chip.channel[2].address == 0x200u << 11, "a channel that is off is silent and stays at its start");
    rf5c68_write(&chip, 8, 0xfb);                                        /* channel 2 on */
    /* 64 x 15 x 128 / 32 = 3840 and 64 x 1 x 128 / 32 = 256: both are multiples of 64 */
    rf5c68_generate(&chip, &l, &r); check(l == 3840 && r == 256, "a positive sample");
    rf5c68_generate(&chip, &l, &r); check(l == -3840 && r == -256, "a negative sample");
    rf5c68_generate(&chip, &l, &r); check(l == 7552 && r == 448, "ten bits: 7560 and 504 lose their low six");
    rf5c68_generate(&chip, &l, &r); check(l == 576 && r == 0, "the end mark goes to the loop point (600 and 40)");
    rf5c68_write(&chip, 7, 0x80); rf5c68_memory_write(&chip, 0x301, 0xff); rf5c68_memory_write(&chip, 0x300, 0xff);
    rf5c68_generate(&chip, &l, &r); check(!l && !r, "a mark at the loop point is silence");
    rf5c68_write(&chip, 7, 0x00);
    const uint32_t address = chip.channel[2].address;
    rf5c68_memory_write(&chip, 0x300, 0x80 | 1);
    rf5c68_generate(&chip, &l, &r); check(!l && !r && chip.channel[2].address == address, "the chip off: silence, nothing moves");
    /* eight loud channels clamp */
    rf5c68_init(&chip); memset(chip.ram, 0xfe, sizeof chip.ram);
    for (unsigned n = 0; n < 8; ++n) { rf5c68_write(&chip, 7, (uint8_t)(0xc0 | n)); rf5c68_write(&chip, 0, 255); rf5c68_write(&chip, 1, 255); }
    rf5c68_write(&chip, 8, 0);
    rf5c68_generate(&chip, &l, &r); check(l == 32767 && r == 32767, "the sum clamps");

    long different = 0, audible = 0;
    rf5c68_init(&chip);
    for (unsigned n = 0; n < sizeof chip.ram; ++n) chip.ram[n] = (uint8_t)next_random();
    for (int round = 0; round < 400; ++round) {
        for (int n = 0; n < 60; ++n) { rf5c68_write(&chip, next_random() % 9, (uint8_t)next_random()); if (n % 7 == 0) rf5c68_write(&chip, 7, (uint8_t)(0x80 | next_random())); rf5c68_generate(&chip, &l, &r); }
        rf5c68_state_get(&chip, block);
        memset(&copy, 0x5a, sizeof copy);
        check(rf5c68_state_set(&copy, block) == 1, "a state is accepted");
        rf5c68_state_get(&copy, again);
        check(!memcmp(block, again, sizeof block), "a loaded state is the saved one");
        for (int n = 0; n < 60; ++n) {
            const unsigned reg = next_random() % 9; const uint8_t data = (uint8_t)next_random();
            int32_t l2, r2;
            rf5c68_write(&chip, reg, data); rf5c68_write(&copy, reg, data);
            rf5c68_generate(&chip, &l, &r); rf5c68_generate(&copy, &l2, &r2);
            different += l != l2 || r != r2; audible += l != 0;
        }
    }
    printf("rf5c68: %u state bytes, %ld different samples after a load, %ld audible\n", (unsigned)RF5C68_STATE_BYTES, different, audible);
    check(!different, "a loaded chip goes on like the saved one");
    check(audible > 1000, "the random writes make a sound (control)");
    block[0] ^= 1;
    check(!rf5c68_state_set(&copy, block), "a damaged state is refused");
}

static struct { int port, data; } log_out[64];
static int log_count, pins[3];
static uint8_t in(void *context, unsigned port) { return (uint8_t)(*(int *)context + (int)port); }
static void out(void *context, unsigned port, uint8_t data) { (void)context; log_out[log_count].port = (int)port; log_out[log_count++].data = data; }
static void cnt(void *context, unsigned pin, int level) { (void)context; pins[pin] = level; }

static void io(void)
{
    int base = 0x30;
    const sega_io_5296_board board = {&base, in, out, cnt};
    sega_io_5296 chip;
    sega_io_5296_init(&chip, &board);
    check(log_count == 0, "no callback before the reset");
    pins[0] = pins[1] = pins[2] = 1;
    sega_io_5296_reset(&chip);
    check(log_count == 8 && log_out[7].port == 7 && !log_out[7].data && !pins[0] && !pins[1] && !pins[2], "a reset writes 0 to every port and pin");
    log_count = 0;
    check(sega_io_5296_read(&chip, 2) == 0x32, "an input port reads its pins");
    sega_io_5296_write(&chip, 3, 0x99);
    check(log_count == 0 && sega_io_5296_read(&chip, 3) == 0x33, "a write to an input port stays in the latch");
    sega_io_5296_write(&chip, 0xf, 0x08);
    check(log_count == 1 && log_out[0].port == 3 && log_out[0].data == 0x99, "a port that becomes an output shows its latch");
    check(sega_io_5296_read(&chip, 3) == 0x99 && sega_io_5296_read(&chip, 0xd) == 8 && sega_io_5296_read(&chip, 0xf) == 8, "an output port reads its latch; the direction is mirrored");
    sega_io_5296_write(&chip, 3, 0x11);
    check(log_count == 2 && log_out[1].data == 0x11, "a write to an output port comes out");
    uint8_t block[SEGA_IO_5296_STATE_BYTES];
    sega_io_5296_state_get(&chip, block);
    sega_io_5296_write(&chip, 0xf, 0x00);
    check(log_count == 3 && log_out[2].data == 0, "a port that becomes an input is written 0");
    sega_io_5296_write(&chip, 0xe, 0x05);
    check(pins[0] == 1 && pins[1] == 0 && pins[2] == 1 && sega_io_5296_read(&chip, 0xc) == 5 && sega_io_5296_read(&chip, 0xe) == 5, "the CNT pins");
    check(sega_io_5296_read(&chip, 0x48) == 'S' && sega_io_5296_read(&chip, 9) == 'E' && sega_io_5296_read(&chip, 10) == 'G' && sega_io_5296_read(&chip, 11) == 'A', "the identification, every 64 addresses");
    check(sega_io_5296_read(&chip, 0x10) == 0xff && !sega_io_5296_used(0x10) && sega_io_5296_used(0x4f), "the unused addresses");
    const int before = log_count;
    sega_io_5296_state_set(&chip, block);
    check(log_count == before && sega_io_5296_read(&chip, 3) == 0x11 && sega_io_5296_read(&chip, 0xe) == 0, "a state comes back without a callback");
}

int main(void)
{
    pcm();
    io();
    printf(failures ? "FAIL %d\n" : "PASS\n", failures);
    return failures ? 1 : 0;
}
