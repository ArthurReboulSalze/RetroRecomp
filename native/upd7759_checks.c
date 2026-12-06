/* Checks of native/upd7759, built by tools/upd7759_selftest.py. Not part of any game. MIT, Retro-Recomp.
 * The sample ROM is written here: no game. Expected clocks are added up by hand from the states' lengths. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "upd7759.h"

static int failures;
static void check(int right, const char *what) { if (!right) { printf("FAIL %s\n", what); ++failures; } }
static uint32_t random_state = 2463534242u;
static uint32_t next_random(void) { random_state ^= random_state << 13; random_state ^= random_state >> 17; return random_state ^= random_state << 5; }
static uint8_t rom[0x20000];

static void sample(unsigned number, uint32_t at)                       /* the directory entry: the chip adds one to twice the stored address */
{
    rom[number * 2 + 5] = (uint8_t)(at >> 9); rom[number * 2 + 6] = (uint8_t)(at >> 1);
}

static void stand_alone(void)
{
    upd7759 chip;
    memset(rom, 0, sizeof rom);
    rom[0] = 1;                                                          /* samples 0 and 1 */
    sample(0, 0x100);
    uint8_t *p = rom + 0x101;
    *p++ = 0x80 | 4; *p++ = 3;                                          /* rate 5, four nibbles */
    *p++ = 0x77; *p++ = 0x7f;
    *p++ = 0x00;                                                        /* the end */
    upd7759_init(&chip, rom, sizeof rom);
    check(!upd7759_busy(&chip) && upd7759_next_event(&chip) == UPD7759_NEVER, "idle after the power-on");
    upd7759_run_until(&chip, 1000);
    upd7759_port_w(&chip, 0);
    upd7759_start_w(&chip, 0);
    check(upd7759_busy(&chip), "the falling edge of /START starts");
    /* 70 + 44 + 28 + 32 + 44 + 36 + 36 to the header, 36 + 36 to the first nibble */
    const uint64_t first = 1000 + 70 + 44 + 28 + 32 + 44 + 36 + 36 + 36 + 36;
    /* nibbles 7 7 7 f from state 0: +10, state 3; +19, state 6; +33, state 9; -64 */
    const int32_t expected[4] = {10, 29, 62, -2};
    for (unsigned n = 0; n < 4; ++n) {
        upd7759_run_until(&chip, first + 20 * n + 8);
        check(upd7759_sample(&chip) == expected[n], "the nibbles give the values worked out by hand");
    }
    /* the end header comes 20 clocks after the last nibble; its request drops 21 clocks later and the chip is idle */
    const uint64_t end = first + 80 + 21;
    upd7759_run_until(&chip, end - 8); check(upd7759_busy(&chip), "busy before the end");
    upd7759_run_until(&chip, end + 8); check(!upd7759_busy(&chip) && !upd7759_sample(&chip), "idle after the end");
    upd7759_start_w(&chip, 1);
    upd7759_port_w(&chip, 5); upd7759_start_w(&chip, 0);
    upd7759_run_until(&chip, end + 400); check(!upd7759_busy(&chip), "a sample past the last one ends at once");
    upd7759_start_w(&chip, 1); upd7759_port_w(&chip, 0); upd7759_start_w(&chip, 0);
    upd7759_run_until(&chip, end + 600); check(upd7759_busy(&chip), "playing again");
    upd7759_reset_w(&chip, 0); check(!upd7759_busy(&chip), "the reset stops it");
    upd7759_start_w(&chip, 1); upd7759_start_w(&chip, 0); check(!upd7759_busy(&chip), "nothing starts in reset");
    /* a repeat block: header c1 gives a count of two, so the two nibbles after it play twice: four changes */
    memset(rom, 0, sizeof rom); rom[0] = 0; sample(0, 0x200);
    p = rom + 0x201; *p++ = 0xc1; *p++ = 0x80 | 0; *p++ = 1; *p++ = 0x44; *p++ = 0x00;
    upd7759_init(&chip, rom, sizeof rom);
    upd7759_start_w(&chip, 0);
    int changes = 0; int32_t last = 0;
    for (uint64_t at = 4; at < 20000 && (upd7759_busy(&chip) || at < 8); at += 4) { upd7759_run_until(&chip, at); if (upd7759_sample(&chip) != last) ++changes; last = upd7759_sample(&chip); }
    check(!upd7759_busy(&chip) && changes == 4, "a repeat block plays its nibbles twice, then ends");
}

static void slave(void)
{
    /* rising edges of /DRQ after /MD falls: 70, then 44, 28, 32, 44, 36, 36 later, then 36 to the first data byte */
    static const unsigned edges[] = {70, 114, 142, 174, 218, 254, 290, 326};
    static const uint8_t bytes[] = {0xff, 0, 0, 0, 0, 0x40 | 9, 0x77, 0x77};
    upd7759 chip;
    upd7759_init(&chip, NULL, 0);
    upd7759_run_until(&chip, 5000);
    upd7759_md_w(&chip, 0);
    check(upd7759_next_event(&chip) == 5000 && upd7759_busy(&chip), "the slave mode starts at once");
    unsigned seen = 0, level = 0, high = 0;
    uint64_t rose = 0;
    while (seen < 8 || level) {
        const uint64_t at = upd7759_next_event(&chip);
        if (at == UPD7759_NEVER || at > 100000) { check(0, "the chip went quiet"); return; }
        upd7759_run_until(&chip, at);
        if (upd7759_drq(&chip) && !level) {
            if (seen < 8) { check(at == 5000 + edges[seen], "/DRQ rises at the clocks of the states"); upd7759_port_w(&chip, bytes[seen]); }
            ++seen; rose = at;
        }
        if (!upd7759_drq(&chip) && level) { high = (unsigned)(at - rose); check(high == 21, "/DRQ stays high for 21 clocks"); }
        level = (unsigned)upd7759_drq(&chip);
    }
    check(upd7759_sample(&chip) == 10, "the first nibble of the byte written: +10");
    upd7759_reset_w(&chip, 0);
    check(!upd7759_drq(&chip) && !upd7759_busy(&chip) && upd7759_next_event(&chip) == UPD7759_NEVER, "the reset stops the slave mode");
}

/* A random life, cut in random slices or not, through saved states or not: the same outputs at the same clocks. */
static uint64_t life(uint32_t seed, int cut, int states, long *busy)
{
    upd7759 chip, other;
    uint8_t block[UPD7759_STATE_BYTES];
    uint32_t events = seed * 2654435761u | 1u, cuts = 77777;
    uint64_t hash = 1469598103934665603ull, at = 0;
#define NEXT(s) (s ^= s << 13, s ^= s >> 17, s ^= s << 5)
    upd7759_init(&chip, rom, sizeof rom);
    for (int n = 0; n < 4000; ++n) {
        NEXT(events); at += 1 + events % 700;
        while (cut && chip.clock < at) { NEXT(cuts); const uint64_t to = chip.clock + 1 + cuts % 37; upd7759_run_until(&chip, to < at ? to : at); }
        upd7759_run_until(&chip, at);
        NEXT(events);
        switch (events % 16) {
        case 0: upd7759_reset_w(&chip, 0); break;
        case 1: case 2: case 3: upd7759_reset_w(&chip, 1); break;
        case 4: case 5: upd7759_md_w(&chip, events >> 8 & 1); break;
        case 6: case 7: case 8: upd7759_start_w(&chip, events >> 8 & 1); break;
        default: upd7759_port_w(&chip, (uint8_t)(events >> 8)); break;
        }
        *busy += upd7759_busy(&chip);
        const uint64_t words[4] = {(uint64_t)upd7759_busy(&chip), (uint64_t)upd7759_drq(&chip), (uint64_t)(int64_t)upd7759_sample(&chip), upd7759_next_event(&chip)};
        for (unsigned k = 0; k < 4; ++k) { hash ^= words[k]; hash *= 1099511628211ull; }
        if (states) {
            upd7759_state_get(&chip, block);
            upd7759_init(&other, rom, sizeof rom); upd7759_start_w(&other, 0); upd7759_run_until(&other, 91);
            if (!upd7759_state_set(&other, block)) { check(0, "a state is accepted"); return 0; }
            chip = other;
        }
    }
    return hash;
}

int main(void)
{
    stand_alone();
    slave();
    for (unsigned n = 0; n < sizeof rom; ++n) rom[n] = (uint8_t)next_random();
    rom[0] = 0xff;
    long busy = 0;
    for (uint32_t seed = 1; seed <= 20; ++seed) {
        const uint64_t whole = life(seed, 0, 0, &busy);
        check(life(seed, 1, 0, &busy) == whole, "a run cut in slices is the whole run");
        check(life(seed, 0, 1, &busy) == whole && life(seed, 1, 1, &busy) == whole, "a run through saved states is the whole run");
        check(life(seed + 1000, 0, 0, &busy) != whole, "another run differs (control)");
    }
    printf("random lives: 20 seeds, %ld busy moments\n", busy);
    check(busy > 10000, "the chip worked (control)");
    upd7759 chip; uint8_t block[UPD7759_STATE_BYTES];
    upd7759_init(&chip, rom, sizeof rom); upd7759_state_get(&chip, block); block[0] ^= 1;
    check(!upd7759_state_set(&chip, block), "a damaged state is refused");
    printf(failures ? "FAIL %d\n" : "PASS\n", failures);
    return failures ? 1 : 0;
}
