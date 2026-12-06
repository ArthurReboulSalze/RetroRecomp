/* Checks of the MSU-1 (snes_msu1.c) over an authored cartridge and an authored pack (tools/snes_msu1_selftest.py): the registers, the
 * music (loop, end, volume, missing track, kept place), the data channel by the processor and by DMA, the state in a quick state,
 * the chip left out of a match, and the music read ahead by the thread. No commercial content.
 * Usage: checks <pack folder, UTF-8> [big data position, its expected byte] */
#ifdef _WIN32
#include <windows.h>
#include <shellapi.h>
#endif
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <SDL.h>
#include "platform_io.h"
#include "retro_console16.h"
#include "console16_state.h"
#include "common_rtl.h"
#include "snes/msu1.h"
#include "snes/snes_msu1.h"
extern uint8_t g_ram[0x20000];
uint64_t rr16_snes_digest(void);
static unsigned checks;
#define CHECK(x) do { ++checks; if (!(x)) { fprintf(stderr, "line %u: %s\n", __LINE__, #x); exit(1); } } while (0)

/* The authored tracks (see the tool): frame n of track t is this pair. */
static int16_t left_of(unsigned track, unsigned n) { return (int16_t)((n * 7 + track * 1000) % 20000 - 10000); }
static int16_t right_of(unsigned track, unsigned n) { return (int16_t)-left_of(track, n); }
enum { FRAMES_1 = 20000, LOOP_1 = 3000, FRAMES_2 = 9000 };

static void select_track(unsigned track) { msu1_write(0x2004, (uint8_t)track); msu1_write(0x2005, (uint8_t)(track >> 8)); }
static void mix(int16_t *out, int frames) {
    memset(out, 0, (size_t)frames * 4);
    RtlApuLock(); msu1_mix(out, frames); RtlApuUnlock();
}

static void registers(void) {
    static const char name[] = "S-MSU1";
    for (unsigned i = 0; i < 6; ++i) CHECK(msu1_read((uint16_t)(0x2002 + i)) == (uint8_t)name[i]);
    CHECK(msu1_read(0x2000) == 2);
    msu1_write(0x2007, 3); CHECK(msu1_read(0x2000) == 2);               /* nothing chosen: nothing plays */
    select_track(99); CHECK(msu1_read(0x2000) == (8 | 2));              /* no such track */
    msu1_write(0x2007, 1); CHECK(msu1_read(0x2000) == (8 | 2));
    select_track(7); CHECK(msu1_read(0x2000) == (8 | 2));               /* a file that is not a track */
    select_track(1); CHECK(msu1_read(0x2000) == 2);
    msu1_write(0x2007, 3); CHECK(msu1_read(0x2000) == (0x20 | 0x10 | 2));
    msu1_write(0x2007, 0); CHECK(msu1_read(0x2000) == 2);
}
/* At the track's own rate a mixed frame is the track's frame. */
static void music(void) {
    static int16_t out[FRAMES_1 * 4];
    RtlSetAudioOutputRate(44100);
    msu1_write(0x2006, 255); select_track(1); msu1_write(0x2007, 3);
    unsigned at = 0;
    for (int block = 0; block < 40; ++block) {                          /* 735 frames a time, over the loop more than once */
        mix(out, 735);
        for (int i = 0; i < 735; ++i) {
            CHECK(out[i * 2] == left_of(1, at) && out[i * 2 + 1] == right_of(1, at));
            if (++at == FRAMES_1) at = LOOP_1;
        }
    }
    CHECK(at != 40 * 735);
    select_track(2); msu1_write(0x2007, 1);                             /* no repeat: it stops at its last frame and is silent */
    mix(out, FRAMES_2 + 100);
    for (int i = 0; i < FRAMES_2; ++i) CHECK(out[i * 2] == left_of(2, (unsigned)i));
    for (int i = FRAMES_2; i < FRAMES_2 + 100; ++i) CHECK(!out[i * 2] && !out[i * 2 + 1]);
    CHECK(msu1_read(0x2000) == 2);
    msu1_write(0x2007, 1); mix(out, 10); CHECK(out[0] == left_of(2, 0)); /* played again: from the start */
    msu1_write(0x2006, 128); mix(out, 10); CHECK(out[0] == left_of(2, 10) * 128 / 255);
    msu1_write(0x2006, 0); mix(out, 10); CHECK(!out[0]);
    msu1_write(0x2006, 255); mix(out, 1); CHECK(out[0] == left_of(2, 30)); /* the place moves on when it is not heard */
    msu1_write(0x2007, 4);                                              /* stopped, its place kept */
    select_track(1); msu1_write(0x2007, 1); mix(out, 5); CHECK(out[0] == left_of(1, 0));
    select_track(2); msu1_write(0x2007, 1); mix(out, 5); CHECK(out[0] == left_of(2, 31));
    select_track(2); msu1_write(0x2007, 1); mix(out, 5); CHECK(out[0] == left_of(2, 0));   /* kept once */
    /* Added to what is already there, held to 16 bits. */
    for (int i = 0; i < 20; ++i) out[i] = 32000;
    select_track(1); msu1_write(0x2007, 1);
    RtlApuLock(); msu1_mix(out, 10); RtlApuUnlock();
    CHECK(out[0] == 32000 + left_of(1, 0) && out[1] == 32767);
    /* 48 kHz: 480 frames out are 441 frames of the track, whatever the block sizes. */
    RtlSetAudioOutputRate(48000);
    static int16_t one[4800 * 2], many[4800 * 2];
    select_track(1); msu1_write(0x2007, 3); mix(one, 4800);
    select_track(1); msu1_write(0x2007, 3);
    for (int done = 0, n = 1; done < 4800; done += n, n = n * 3 % 700 + 1) { if (n > 4800 - done) n = 4800 - done; mix(many + done * 2, n); }
    CHECK(!memcmp(one, many, sizeof one));
    uint8_t state[RR_MSU1_STATE_BYTES]; rr_msu1_state_save(state);
    CHECK((state[32] | state[33] << 8) == 4410 && !state[20] && !state[21]);
}
static void data(void) {
    for (unsigned i = 0; i < 4; ++i) msu1_write((uint16_t)(0x2000 + i), (uint8_t)(0x1234 >> (i * 8)));
    for (unsigned i = 0; i < 600; ++i) CHECK(msu1_read(0x2001) == (uint8_t)((0x1234 + i) * 31 + ((0x1234 + i) >> 8)));
    msu1_write(0x2000, 0); CHECK(msu1_read(0x2001) == (uint8_t)((0x1234 + 600) * 31 + ((0x1234 + 600) >> 8)));  /* not before $2003 */
}
static void big(uint32_t position, unsigned expected) {
    for (unsigned i = 0; i < 4; ++i) msu1_write((uint16_t)(0x2000 + i), (uint8_t)(position >> (i * 8)));
    CHECK(msu1_read(0x2001) == expected);
    CHECK(msu1_read(0x2001) == 0);                                      /* past the end */
}
static void states(void) {
    static int16_t first[2000 * 2], second[2000 * 2], other[500 * 2];
    uint8_t state[RR_MSU1_STATE_BYTES], again[RR_MSU1_STATE_BYTES];
    select_track(1); msu1_write(0x2006, 200); msu1_write(0x2007, 3); mix(other, 333);
    for (unsigned i = 0; i < 4; ++i) msu1_write((uint16_t)(0x2000 + i), (uint8_t)(77 >> (i * 8)));
    msu1_read(0x2001); msu1_write(0x2000, 0x5a); msu1_write(0x2004, 9);
    rr_msu1_state_save(state); CHECK(rr_msu1_state_valid(state));
    mix(first, 2000); const uint8_t byte = msu1_read(0x2001);
    select_track(2); msu1_write(0x2006, 1); mix(other, 500);
    rr_msu1_state_load(state);
    rr_msu1_state_save(again); CHECK(!memcmp(state, again, sizeof state));
    CHECK(msu1_read(0x2000) == (0x20 | 0x10 | 2));
    mix(second, 2000); CHECK(!memcmp(first, second, sizeof first)); CHECK(msu1_read(0x2001) == byte);
    uint8_t bad[RR_MSU1_STATE_BYTES];
    memcpy(bad, state, sizeof bad); bad[0] ^= 1; CHECK(!rr_msu1_state_valid(bad));
    memcpy(bad, state, sizeof bad); bad[63] = 1; CHECK(!rr_msu1_state_valid(bad));
    memcpy(bad, state, sizeof bad); bad[4] = 2; CHECK(!rr_msu1_state_valid(bad));
}
/* The whole machine: the authored program finds the chip, streams 256 bytes by DMA and starts track 1; a quick state in the middle. */
static void machine(bool present) {
    rr16_reset();
    for (int n = 0; n < 30; ++n) CHECK(rr16_frame(0, 0));
    CHECK((memcmp(g_ram + 0x10, "S-MSU1", 6) == 0) == present);
    for (unsigned i = 0; present && i < 256; ++i) CHECK(g_ram[0x1000 + i] == (uint8_t)((0x100 + i) * 31 + ((0x100 + i) >> 8)));
    if (present) CHECK((g_ram[0x20] & 0x30) == 0x30);
    size_t size = 0;
    uint8_t *state = rr16_state_capture(&size);
    CHECK(state && size);
    uint64_t sound[40], guest[40];
    for (int n = 0; n < 40; ++n) { CHECK(rr16_frame(0, 0)); sound[n] = rr16_audio_frame_fingerprint(); guest[n] = rr16_snes_digest(); }
    CHECK(rr16_state_restore(state, size));
    unsigned sounds = 0;
    for (int n = 0; n < 40; ++n) { CHECK(rr16_frame(0, 0)); CHECK(guest[n] == rr16_snes_digest()); sounds += sound[n] == rr16_audio_frame_fingerprint(); }
    CHECK(sounds == 40);
    free(state);
}
static void streamed(const wchar_t *folder) {
    static int16_t expected[44100 * 2 * 2], heard[735 * 2];
    RtlSetAudioOutputRate(44100);
    CHECK(rr_msu1_open(folder, false)); select_track(1); msu1_write(0x2007, 3); mix(expected, 44100 * 2);
    CHECK(rr_msu1_open(folder, true)); select_track(1); msu1_write(0x2007, 3);
    unsigned wrong = 0;
    for (int n = 0; n < 120; ++n) { SDL_Delay(3); mix(heard, 735); wrong += memcmp(heard, expected + n * 735 * 2, sizeof heard) != 0; }
    const uint64_t late = rr_msu1_late_blocks();
    printf("streamed: %u blocks differ, %llu late\n", wrong, (unsigned long long)late);
    CHECK(wrong <= late * 2 && wrong < 12);                             /* a loaded PC may leave a hole; it never leaves wrong music */
    for (int n = 0; n < 200; ++n) { select_track(1 + (unsigned)n % 2); msu1_write(0x2007, 3); mix(heard, 100); CHECK(heard[0] == left_of(1 + (unsigned)n % 2, 0)); }
    RtlSetAudioOutputRate(48000);
}

int main(int argc, char **argv) {
    wchar_t folder[2048];
#ifdef _WIN32
    int count = 0; wchar_t **wide = CommandLineToArgvW(GetCommandLineW(), &count);   /* the folder has accents */
    CHECK(wide && count >= 2); rr_wide_copy(folder, 2048, wide[1]);
#else
    CHECK(argc >= 2 && rr_from_utf8(argv[1], folder, 2048));
#endif
    CHECK(rr16_init(true));
    CHECK(!msu1_enabled() && msu1_read(0x2002) == 0);
    msu1_write(0x2005, 1);
    machine(false);                                                     /* no pack: open bus, the program plays without the chip */
    wchar_t nowhere[2100]; rr_wide_copy(nowhere, 2100, folder); rr_wide_append(nowhere, 2100, L"-not-there");
    CHECK(!rr_msu1_open(nowhere, false) && !msu1_enabled());
    CHECK(rr_msu1_open(folder, false) && msu1_enabled());
    registers(); music(); data(); states();
    if (argc >= 4) big((uint32_t)strtoul(argv[2], NULL, 0), (unsigned)strtoul(argv[3], NULL, 0));
    machine(true);
    streamed(folder);
    CHECK(rr_msu1_open(folder, false));
    uint8_t playing[RR_MSU1_STATE_BYTES], gone[RR_MSU1_STATE_BYTES];
    select_track(1); msu1_write(0x2007, 3); rr_msu1_state_save(playing);
    rr_msu1_close(); CHECK(!msu1_enabled());
    rr_msu1_state_load(playing); CHECK(msu1_enabled() && msu1_read(0x2000) == (8 | 2));   /* the pack is gone: no such track, no crash */
    int16_t out[64]; mix(out, 32); CHECK(!out[0]);
    CHECK(rr_msu1_open(folder, false)); rr_msu1_leave_out(); CHECK(!msu1_enabled());
    rr_msu1_state_load(playing); CHECK(!msu1_enabled());                /* a match: absent whatever happens */
    rr_msu1_state_save(gone); CHECK(rr_msu1_state_valid(gone) && !gone[4]);
    machine(false);
    rr16_shutdown();
    printf("{\"checks\": %u, \"passed\": true}\n", checks);
    return 0;
}
