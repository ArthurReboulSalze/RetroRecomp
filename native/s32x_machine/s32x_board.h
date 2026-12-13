/* The Sega 32X adapter: its registers, video chip, PWM and the order between the 68000 and the two SH-2 (docs/SEGA_32X.md).

   Written for this project; what each register does follows ares (ISC), MAME's mega32x.cpp (BSD-3-Clause) and ChaotixRecompiled (MIT): the notices
   are in licenses/s32x-machine.md. Where they disagree the choice is said beside the code and listed on the page.

   Time is the SH-2's clock (3/7 of the Mega Drive's master clock). The 68000 leads: each of its accesses first runs the two SH-2 up to it. Events of the
   picture are posted ahead of time, a line at a time, so that a SH-2 that reads the status sees its own moment. */
#pragma once
#include "sh2_runtime.h"

/* 0: each access of a SH-2 to what the two share is made in the order of its own clock. 16: the rule until 13 December 2026, kept as the way back until the release: the two take turns
   of 16 clocks, so that memory in SDRAM is ordered to 16 clocks only (RETRO_RECOMP_S32X_TURNS=16 when a game is built). */
#ifndef RR_S32X_TURNS
#define RR_S32X_TURNS 0
#endif

enum { S32X_HBLANK_ON, S32X_HBLANK_OFF, S32X_VBLANK_ON, S32X_VBLANK_OFF };
enum { S32X_EVENTS = 16, S32X_SAMPLES = 4096, S32X_WIDTH = 320 };

typedef struct { uint64_t time; uint32_t kind; } S32xEvent;
typedef struct { uint16_t value[3], last, latch; uint8_t count; } S32xFifo;

typedef struct {
    Sh7604 cpu[2];                      /* master, slave */
    uint8_t sdram[0x40000], fb[2][0x20000], boot[2][0x4000], vectors[0x100];
    uint16_t palette[256], comm[8];
    const uint8_t *rom;
    uint32_t rom_size;                  /* a power of two from 256 KiB: the loader pads */
    bool pal, native;
    bool jump;                          /* waits are jumped and a SH-2 runs the other on the spot; false: the plain path, the same results */
    bool nested;                        /* a SH-2 runs inside an access of the other */
    uint64_t stop;                      /* where the slice under way ends */

    /* the adapter */
    bool aden, running, fm;             /* running: RES is 1 and the two SH-2 work */
    uint8_t bank, tv, hint[4];
    uint8_t enable[2], active[2];       /* interrupts of each SH-2: bit 0 PWM, 1 CMD, 2 H, 3 V, 4 VRES */
    bool hen;
    uint8_t h_period, h_count;

    /* 68000 to SH-2 */
    bool rv, dreq_dma, dreq_on;
    uint32_t dreq_source, dreq_target;
    uint16_t dreq_length, dreq_word[2][4];
    uint8_t dreq_count[2], dreq_write, dreq_read;

    /* the picture */
    uint8_t mode, mode_now;             /* bits of the bitmap mode register; the one in use since the last line */
    uint8_t shift, shift_now;
    uint8_t fs, fs_asked;               /* the buffer the CPUs see; the display shows the other */
    bool hblank, vblank;
    uint8_t fill_length;
    uint16_t fill_address, fill_data;
    uint64_t busy_until;                /* the frame buffer: a fill, or its refresh at the start of a blanking */
    S32xEvent event[S32X_EVENTS];
    uint8_t events;

    /* PWM */
    uint16_t pwm_control, pwm_cycle;
    uint8_t pwm_periods;
    uint64_t pwm_next;                  /* UINT64_MAX: stopped */
    S32xFifo pwm[2];
    int16_t sample[S32X_SAMPLES][2];    /* one pair a PWM period, ready to be resampled */
    uint32_t samples, samples_lost;

    uint64_t now;                       /* the SH-2 were run up to here */
    uint64_t fb_refused, fifo_lost;     /* accesses made when the hardware gives no answer we know: counted */
    uint64_t fifo_surplus;              /* words the 68000 wrote to the data port after the length it had declared: nobody asked for them */
    uint64_t stopped;                   /* times a SH-2 was held because it could not even enter an exception */
} S32xBoard;

/* `rom` stays the caller's. Boot images: 2048, 1024 and 256 bytes (retrorecomp/s32x_board.py writes ours). */
void s32x_init(S32xBoard *b, const uint8_t *rom, uint32_t rom_size, bool pal, const uint8_t *master, const uint8_t *slave, const uint8_t *vectors);
void s32x_post(S32xBoard *b, uint64_t time, unsigned kind);
/* The SH-2 and the adapter's events up to `until`; nothing asked of them afterwards is earlier. */
void s32x_run(S32xBoard *b, uint64_t until);
/* An access of the 68000 at `time`, 1 or 2 bytes: false when the adapter does not answer there (the Mega Drive's). `wait`: SH-2 clocks it is held. */
bool s32x_m68k(S32xBoard *b, uint64_t time, bool write, uint32_t address, unsigned size, uint32_t *value, uint32_t *wait);
/* The 32X pixels of a line, in the chip's own words; false when it shows nothing there. */
bool s32x_line(const S32xBoard *b, unsigned y, uint16_t out[S32X_WIDTH]);
/* The whole board in a block of `sizeof(S32xBoard)` bytes, without an address of this process: the same board gives the same bytes. The cartridge, the native
   runs and the hooks stay the live board's. `valid`: a board of this cartridge could have written it. */
void s32x_save(const S32xBoard *b, void *out);
bool s32x_valid(const S32xBoard *b, const void *in);
void s32x_load(S32xBoard *b, const void *in);
/* Which picture a point shows: the 32X pixel goes over when its through bit differs from the priority bit, or over the Mega Drive's backdrop. */
static inline bool s32x_over(const S32xBoard *b, uint16_t pixel, bool backdrop) { return backdrop || (pixel >> 15) != (b->mode_now >> 7 & 1); }
/* A Mega Drive line of 256 or 320 points and which of them are backdrop, mixed with ours. Writes 1280 or 320 points of 0xRRGGBB; returns how many. */
unsigned s32x_mix(const S32xBoard *b, unsigned y, const uint32_t *md, const uint8_t *backdrop, unsigned width, uint32_t *out);
