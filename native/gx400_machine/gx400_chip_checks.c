/* Checks of the VLM5030, of the older sound (two AY-3-8910, the K005289) and of the picture of the GX400 boards on authored data: no ROM. tools/gx400_chips_selftest.py builds and runs it. MIT, Retro-Recomp. */
#include "gx400_psg.h"
#include "gx400_video.h"
#include "k051649/k051649.h"
#include "vlm5030.h"
#include <stdio.h>
#include <string.h>

static int passed, failed;
static void check(int ok, const char *what) { if (ok) passed++; else { failed++; printf("FAILED: %s\n", what); } }

/* ------------------------------------------------------------------ VLM5030 */

static void speech(void)
{
    static uint8_t rom[0x400];
    static uint8_t state[VLM5030_STATE_BYTES], again[VLM5030_STATE_BYTES];
    static vlm5030 chip, other;
    /* phrase 1 at 0x100: a voiced frame (energy 31, pitch 1, every K at its first value), another, two silent ones, the end. Then noise at 0x200. */
    rom[2] = 0x01; rom[3] = 0x00; rom[4] = 0x02; rom[5] = 0x00;
    const uint8_t voiced[6] = {0xc2, 0x07, 0, 0, 0, 0x80};          /* P = 1, E = 31, K1 = entry 32 */
    memcpy(rom + 0x100, voiced, 6); memcpy(rom + 0x106, voiced, 6); rom[0x10c] = 0x01; rom[0x10d] = 0x03;
    memcpy(rom + 0x200, voiced, 6); rom[0x200] = 0xc0; memcpy(rom + 0x206, rom + 0x200, 6); rom[0x20c] = 0x03;
    vlm5030_init(&chip, rom, sizeof rom);
    check(vlm5030_sample(&chip) == 0 && !vlm5030_busy(&chip), "silent and free after the start");
    vlm5030_data_write(&chip, 2);
    vlm5030_set_st(&chip, 1);
    check(vlm5030_busy(&chip), "busy from the rise of ST");
    vlm5030_set_st(&chip, 0);
    int peak = 0, pulses = 0, first = -1, count = 0;
    for (; vlm5030_busy(&chip) && count < 10000; count++) {
        const int32_t value = vlm5030_sample(&chip);
        if (value && first < 0) first = count;
        if (value > peak) peak = value;
        pulses += value != 0;
        if (count == 250) { vlm5030_state_get(&chip, state); other = chip; check(vlm5030_state_set(&other, state), "its own state is taken"); }
    }
    check(first == 360, "nine steps of 40 samples before the first sound: a frame is heard from the next one on");
    check(peak > 60 && pulses > 10, "it sounds");
    check(count > 600 && count < 1400, "and it ends");
    check(!vlm5030_busy(&chip) && vlm5030_sample(&chip) == 0, "free again");
    int same = 1;
    vlm5030_init(&chip, rom, sizeof rom);
    check(vlm5030_state_set(&chip, state), "a state in a fresh chip");
    for (int n = 0; n < 300; n++) same &= vlm5030_sample(&chip) == vlm5030_sample(&other);
    vlm5030_state_get(&chip, state); vlm5030_state_get(&other, again);
    check(same && !memcmp(state, again, sizeof state), "goes on the same way");
    memset(again, 0, sizeof again);
    check(!vlm5030_state_set(&chip, again), "a block that is not one of its own is refused");
    vlm5030_state_get(&chip, again);
    check(!memcmp(state, again, sizeof state), "and nothing changed");
    vlm5030_init(&chip, rom, sizeof rom);
    vlm5030_data_write(&chip, 4);
    vlm5030_set_st(&chip, 1); vlm5030_set_st(&chip, 0);
    int plus = 0, minus = 0;
    for (int n = 0; n < 560; n++) { const int32_t value = vlm5030_sample(&chip); plus += value > 0; minus += value < 0; }
    check(plus > 20 && minus > 20, "a frame without a pitch is noise of both signs");
    vlm5030_set_rst(&chip, 1);
    check(!vlm5030_busy(&chip) && vlm5030_sample(&chip) == 0, "RST stops a speech");
    vlm5030_data_write(&chip, 0x10);
    vlm5030_set_rst(&chip, 0);
    check(chip.parameter == 0x10, "its fall takes the parameters");
}

/* ------------------------------------------------------------------ two AY-3-8910, K005289 */

static void ay(gx400_psg *psg, int chip, int reg, int value) { gx400_ay_address(psg, chip, (uint8_t)reg); gx400_ay_write(psg, chip, (uint8_t)value); }

static void older_sound(void)
{
    static uint8_t prom[512], state[GX400_PSG_STATE_BYTES], again[GX400_PSG_STATE_BYTES];
    static gx400_psg psg, other;
    for (int n = 0; n < 512; n++) prom[n] = 0xf8;                       /* the middle of the four bits: silence */
    for (int n = 0; n < 16; n++) prom[n] = 0x0f;                        /* waveform 0 of the first voice: half at 15, half at 8 */
    gx400_psg_init(&psg, prom, 22938);
    check(psg.voice[0].volume == 15 && psg.voice[0].waveform >> 5 == 7, "the ports of a chip just started let their lines rise");
    check(gx400_psg_sample(&psg) == -12288, "silent: three channels at their resting level");
    ay(&psg, 1, 7, 0xff); ay(&psg, 1, 14, 0x0f); ay(&psg, 1, 15, 0x00);
    check(psg.voice[0].volume == 15 && psg.voice[0].waveform >> 5 == 0 && psg.voice[1].volume == 0, "the output ports hold the volumes and the waveforms");
    k005289_latch(&psg, 0, 0xfff - 1023);
    check(psg.voice[0].frequency == 0, "a period waits in its latch");
    k005289_trigger(&psg, 0);
    int low = 1 << 30, high = -(1 << 30), swings = 0, previous = 0;
    for (int n = 0; n < 2048; n++) {                                    /* 1,024 clocks a step, 32 steps a wave: 512 samples */
        const int value = gx400_psg_sample(&psg);
        if (value < low) low = value;
        if (value > high) high = value;
        if (n && (value > -11000) != (previous > -11000)) swings++;
        previous = value;
    }
    check(low == -12288 && high == -12288 + 2352, "its level: 7 of 8 steps, the volume 15 of 16, the gain 0.35");
    check(swings == 8, "its period");
    ay(&psg, 1, 14, 0x00);
    ay(&psg, 0, 7, 0x3f); ay(&psg, 0, 8, 15);                           /* no tone, no noise: the level itself */
    const int one = gx400_psg_sample(&psg) + 12288;
    ay(&psg, 0, 9, 15); ay(&psg, 0, 10, 15);
    const int three = gx400_psg_sample(&psg) + 12288;
    check(three == 19660 && one > three / 3 && one < three, "three tied channels add less than their sum, 0.6 at most");
    ay(&psg, 0, 8, 0); ay(&psg, 0, 9, 0); ay(&psg, 0, 10, 0);
    ay(&psg, 1, 7, 0xff); ay(&psg, 1, 8, 15);
    check(gx400_psg_sample(&psg) == -12288 + 16384, "a channel alone, at its top");
    ay(&psg, 1, 8, 0);
    gx400_psg_set_filter(&psg, 1);
    ay(&psg, 1, 8, 15);
    for (int n = 0; n < 100; n++) gx400_psg_sample(&psg);
    const int settled = gx400_psg_sample(&psg);
    ay(&psg, 1, 8, 0);
    const int after = gx400_psg_sample(&psg), later = gx400_psg_sample(&psg);
    check(settled > 4090 && after < settled && later < after && after > -12288 + 8192, "the filter rounds a fall");
    check((gx400_ay_address(&psg, 0, 14), gx400_ay_read(&psg, 0, 0xd5)) == 0xd5, "the first one's input port");
    check((gx400_ay_address(&psg, 0, 0x1e), gx400_ay_read(&psg, 0, 0)) == 0xff, "an address that is not its own");
    gx400_psg_state_get(&psg, state);
    gx400_psg_init(&other, prom, 22938);
    check(gx400_psg_state_set(&other, state), "a state in a fresh chip");
    int same = 1;
    for (int n = 0; n < 500; n++) same &= gx400_psg_sample(&psg) == gx400_psg_sample(&other);
    gx400_psg_state_get(&psg, state); gx400_psg_state_get(&other, again);
    check(same && !memcmp(state, again, sizeof state), "goes on the same way");
    memset(again, 0xff, sizeof again);
    check(!gx400_psg_state_set(&psg, again), "a block that is not one of its own is refused");
}

/* ------------------------------------------------------------------ K051649 */

static void waves(void)
{
    static k051649 chip, other, slow;
    static uint8_t state[K051649_STATE_BYTES], again[K051649_STATE_BYTES];
    k051649_reset(&chip);
    for (int n = 0; n < 32; n++) { k051649_write(&chip, (uint8_t)n, n < 16 ? 0x40 : 0xc0); k051649_write(&chip, (uint8_t)(0x60 + n), (uint8_t)n); }
    check(k051649_read(&chip, 3) == 0x40 && k051649_read(&chip, 0x65) == 5 && chip.voice[4].wave[5] == 5, "the waveforms, the last two voices share theirs");
    k051649_write(&chip, 0x80, 99);                                     /* 100 clocks a step, 3,200 a wave */
    k051649_write(&chip, 0x8f, 1);
    check(k051649_run(&chip, 1) == 0x40 * 15 / 16, "a period written takes a sample at once, its level");
    k051649_run(&chip, 1599);
    check(k051649_run(&chip, 100) < 0, "the other half of the wave");
    k051649_write(&chip, 0x8a, 0);
    k051649_run(&chip, 100);
    check(k051649_run(&chip, 100) == 0, "no volume");
    k051649_write(&chip, 0x8a, 15); k051649_write(&chip, 0x82, 7); k051649_write(&chip, 0x83, 0);
    check(chip.voice[1].frequency == 7, "a period under 9 stands still");
    k051649_write(&chip, 0x84, 33); k051649_write(&chip, 0x8f, 0x1f); k051649_write(&chip, 0x88, 45);
    slow = other = chip;
    int32_t whole = k051649_run(&other, 5000), parts = 0;
    for (int n = 0; n < 5000; n++) parts += k051649_run(&slow, 1);
    check(whole == parts && !memcmp(&slow, &other, sizeof slow), "the same whatever the pieces");
    k051649_state_get(&chip, state);
    k051649_reset(&other);
    check(k051649_state_set(&other, state) && k051649_run(&other, 5000) == whole, "a state goes on the same way");
    memset(again, 0xff, sizeof again);
    check(!k051649_state_set(&chip, again), "a block that is not one of its own is refused");
}

/* ------------------------------------------------------------------ picture */

static uint8_t code[2][0x1000], color[2][0x1000], scroll_x[2][0x400], scroll_y[2][0x80], shapes[0x10000], sprites[0x1000];
static uint16_t picture[GX400_WIDTH * GX400_HEIGHT];
static gx400_video video = {{code[0], code[1]}, {color[0], color[1]}, {scroll_x[0], scroll_x[1]}, {scroll_y[0], scroll_y[1]}, shapes, sprites, 0, 0};

static void put(uint8_t *ram, unsigned index, unsigned value) { ram[2 * index] = (uint8_t)(value >> 8); ram[2 * index + 1] = (uint8_t)value; }
static int at(int x, int y) { return picture[(y - GX400_TOP) * GX400_WIDTH + x]; }
static int count(int value) { int n = 0; for (int i = 0; i < GX400_WIDTH * GX400_HEIGHT; i++) n += picture[i] == value; return n; }
static void place(int slot, int priority, int size, int zoom, int shape, int attributes, int x, int y)
{
    uint8_t *s = sprites + 16 * slot;
    put(s, 0, (unsigned)priority); put(s, 1, (unsigned)size << 3); put(s, 2, (unsigned)zoom); put(s, 3, (unsigned)shape); put(s, 4, (unsigned)attributes); put(s, 5, (unsigned)x); put(s, 6, (unsigned)y);
}

static void drawing(void)
{
    memset(shapes + 0x800, 0x55, 32);                                   /* tile 40h, shape 20h: pen 5 */
    memset(shapes + 0x820, 0x50, 32);                                   /* tile 41h: pens 5 and 0 */
    shapes[0x820] = 0x12;
    memset(shapes + 0x2000, 0x77, 512);                                 /* shape 80h of 64 bytes: pen 7, 32 x 32 */
    for (int n = 0; n < 0x100; n++) put(sprites + 16 * n, 2, 0xff);     /* unused ones */
    gx400_draw(&video, picture);
    check(count(0) == GX400_WIDTH * GX400_HEIGHT, "nothing: colour 0");
    put(code[0], 64 * 4 + 3, 0x2840 & 0x7fff); put(color[0], 64 * 4 + 3, 2);       /* bit 11 flips the tile and makes the word one that is drawn */
    gx400_draw(&video, picture);
    check(count(0x25) == 64 && at(24, 32) == 0x25 && at(23, 32) == 0 && at(31, 39) == 0x25, "a tile at its place");
    put(code[1], 64 * 4 + 3, 0x2841); put(color[1], 64 * 4 + 3, 3);
    gx400_draw(&video, picture);
    check(count(0x25) == 64, "map 0 is over map 1");
    put(code[0], 64 * 4 + 3, 0);
    gx400_draw(&video, picture);
    check(at(24, 32) == 0x35 && at(25, 32) == 0 && at(24, 39) == 0x31 && at(25, 39) == 0x32, "transparent pens, the flip over the lines");
    put(color[1], 64 * 4 + 3, 0x83);
    gx400_draw(&video, picture);
    check(at(31, 39) == 0x31 && at(30, 39) == 0x32, "the flip over the columns");
    put(code[1], 64 * 4 + 3, 0x0841); put(color[1], 64 * 4 + 3, 3);
    gx400_draw(&video, picture);
    check(at(25, 32) == 0x30, "an opaque tile");
    put(scroll_x[1], 32, 8); put(scroll_x[1], 0x100 + 33, 1);
    gx400_draw(&video, picture);
    check(at(16, 32) == 0x35 && at(24, 33) == 0 && at(24, 34) == 0x35, "each line has its scroll, and its ninth bit");
    memset(scroll_x, 0, sizeof scroll_x);
    put(scroll_y[1], 3, 0xf8);
    gx400_draw(&video, picture);
    check(at(24, 32) == 0 && at(24, 40) == 0x35, "each column has its own");
    memset(scroll_y, 0, sizeof scroll_y); memset(code, 0, sizeof code);

    place(5, 10, 0, 0x80, 0x80, 0x06, 100, 100);                        /* 32 x 32 at its size: 1.01 */
    gx400_draw(&video, picture);
    check(count(0x37) == 32 * 32 && at(100, 100) == 0x37 && at(131, 131) == 0x37 && at(99, 100) == 0, "a sprite");
    place(5, 10, 0, 0x40, 0x80, 0x06, 100, 100);
    gx400_draw(&video, picture);
    check(count(0x37) == 64 * 64, "twice its size");
    place(5, 10, 0, 0x80, 0x80, 0x07, 250, 100);
    gx400_draw(&video, picture);
    check(count(0x37) == 26 * 32 && at(0, 100) == 0x37, "cut on the left by its ninth bit");
    place(5, 10, 0, 0x80, 0x80, 0x06, 100, 100); place(6, 11, 0, 0x80, 0x80, 0x08, 116, 100);
    gx400_draw(&video, picture);
    check(count(0x47) == 32 * 32 && count(0x37) == 16 * 32, "the larger number is in front");
    place(6, 10, 0, 0x80, 0x80, 0x08, 116, 100);
    gx400_draw(&video, picture);
    check(count(0x47) == 32 * 32, "the same number: the last of the list");
    for (unsigned t = 0; t < 4; t++) { put(code[0], 64 * 13 + 13 + t, 0x1040 | 0x2000); put(color[0], 64 * 13 + 13 + t, 1); }
    gx400_draw(&video, picture);
    check(count(0x15) == 4 * 64, "a tile over the sprites");
    place(6, 11, 0, 0x80, 0x80, 0x08, 100, 100);
    gx400_draw(&video, picture);
    check(count(0x37) == 0, "a sprite it hides still hides the ones behind");
    memset(code, 0, sizeof code);
    place(5, 10, 0, 0x80, 0x80, 0x06, 100, 100); put(sprites + 16 * 6, 2, 0xff); put(sprites + 16 * 6, 3, 0); put(sprites + 16 * 6, 4, 0);
    video.flip_x = 1;
    gx400_draw(&video, picture);
    check(count(0x37) == 32 * 32 && at(124, 124) == 0x37 && at(123, 124) == 0, "the picture turned over moves the sprites");
    video.flip_x = 0;
}

/* ------------------------------------------------------------------ YM3812 (built where the pinned ymfm is there) */
#ifdef WITH_YM_OPL
#include "ym_opl/ym_opl.h"
enum { POLL = 37, BEATS = 400, TIMER_A = 200, PERIOD = 4 * (256 - TIMER_A) * 72 };
/* The program waits on timer A's flag, looking every 37 clocks, and starts the timer again at each beat: the clock of the last beat. */
static uint64_t beats(ym_opl *chip, uint64_t now, uint64_t *samples, unsigned count)
{
    while (count) {
        now += POLL;
        while (*samples < now / YM_OPL_CLOCKS_PER_SAMPLE) { ym_opl_generate(chip); ++*samples; }
        if (!(ym_opl_read(chip, 0, now) & 0x40)) continue;
        ym_opl_write(chip, 0, 4, now);
        ym_opl_write(chip, 1, 0x80, now); ym_opl_write(chip, 1, 0x00, now); ym_opl_write(chip, 1, 0x01, now);
        count--;
    }
    return now;
}
static void tempo(void)
{
    static uint8_t state[4096], again[4096];
    ym_opl *chip = ym_opl_create(), *other = ym_opl_create();
    const size_t size = chip ? ym_opl_state_bytes(chip) : 0;
    check(chip && other && size <= sizeof state, "two YM3812");
    if (!chip || !other || size > sizeof state) return;
    ym_opl_write(chip, 0, 2, 0); ym_opl_write(chip, 1, TIMER_A, 0); ym_opl_write(chip, 0, 4, 0); ym_opl_write(chip, 1, 0x01, 0);
    uint64_t samples = 0, same;
    const uint64_t beat = (PERIOD + POLL - 1) / POLL * POLL, half = beats(chip, 0, &samples, BEATS / 2);
    ym_opl_state_get(chip, state); same = samples;
    const uint64_t end = beats(chip, half, &samples, BEATS / 2);
    check(half == BEATS / 2 * beat && end == BEATS * beat, "a timer started again at every beat keeps the tempo");
    check(ym_opl_state_set(other, state, size) && beats(other, half, &same, BEATS / 2) == end, "and from a saved state");
    ym_opl_state_get(chip, state); ym_opl_state_get(other, again);
    check(!memcmp(state, again, size), "to the same state");
    state[16] = 2;
    check(!ym_opl_state_set(other, state, size) && !ym_opl_state_set(other, again, size - 1), "a damaged state is refused");
    ym_opl_destroy(chip); ym_opl_destroy(other);
}
#else
static void tempo(void) {}
#endif

int main(void)
{
    speech(); older_sound(); waves(); drawing(); tempo();
    printf("{\"passed\": %d, \"failed\": %d}\n", passed, failed);
    return 0;
}
