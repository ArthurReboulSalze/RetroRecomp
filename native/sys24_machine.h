/* The Sega System 24: two 68000 at 10 MHz, a floppy disk or a ROM board, tilemaps and sprites drawn from RAM (496 x 384), a YM2151 and an 8-bit DAC the processors
 * drive themselves. Adapted from MAME's src/mame/sega/segas24.cpp (license:BSD-3-Clause, copyright-holders: Olivier Galibert; licenses/sega-system24.md).
 *
 * One machine in the process. The two 68000 start their instructions in the order of their clock, the main one first on equal clocks (m68000_board_sched.h). A line is
 * exactly 410 of their clocks, a picture 424 lines. An access is placed at the start of its instruction.
 *
 * An encrypted second 68000 (FD1094) runs from RAM what the main one loaded from the disk. The conversion takes that program once, at the moment the second processor is
 * released, and decrypts it for every state it can reach: no key is here. An instruction is executed from those images only while the RAM holds the very words the images
 * were made from; a word that changed is counted and reads as the RAM holds it.
 *
 * NOT modelled: the sharing of the buses between the two processors but for the timer, the refresh of the RAM (MAME slows the second one for two seconds in Gain Ground
 * instead), the I/O daughterboard, the flip of the disk's other tracks: a game may write the first two only, which are its save, and other writes are counted and dropped. */
#ifndef SYS24_MACHINE_H
#define SYS24_MACHINE_H
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

enum { SYS24_HOTROD = 1, SYS24_DIALS = 2, SYS24_GOLF = 4, SYS24_MAHJONG = 8 };       /* what the cabinet adds to the board */
typedef struct {
    const uint8_t *program;                             /* 40000h bytes of big-endian words */
    const uint8_t *romboard; size_t romboard_bytes;     /* 400000h bytes, or none */
    const uint8_t *floppy; size_t floppy_bytes;         /* 160 tracks, or none */
    unsigned track_bytes, cabinet;
    int latch;                                          /* the protection of the ROM board: `latch_table` is the place each bit goes to */
    uint8_t latch_table[8];
    /* An encrypted second 68000: its RAM as loaded, its images of 40000h bytes and their table (sega_encrypted_68000.h); none: a plain one. `encrypted` without
     * images: the second one is never let go, which is how the conversion gets its program. */
    const uint8_t *loaded, *opcodes, *states;
    unsigned images; int encrypted;
} sys24_config;

/* The ports as the board reads them: 0 is pressed. Bytes, in this order. */
typedef struct {
    uint8_t p1, p2, p3, service, coinage, dsw, mahjong[8], dial[4][2], pedal[4], swing;                /* a dial: 12 bits, low byte first */
} sys24_inputs;

#define SYS24_WIDTH 496
#define SYS24_HEIGHT 384
#define SYS24_LINE_CLOCKS 410u
#define SYS24_LINES 424u
#define SYS24_CLOCK_HZ 10000000u
#define SYS24_SAMPLE_HZ 62500u                          /* one YM2151 sample: 160 clocks of the processors */
#define SYS24_MAX_SAMPLES 1200u

int sys24_init(const sys24_config *config);             /* 0 when something is wrong; ends with a power-on reset */
void sys24_power_on(void);                              /* everything as after sys24_init but the saved tracks, which stay */
/* The disk's first two tracks, which the games write: what MAME keeps too. NULL and 0 without a disk. */
const uint8_t *sys24_saved(size_t *bytes);
void sys24_put_saved(const uint8_t *bytes);
void sys24_run_frame(const sys24_inputs *inputs);       /* to the next line 0 */
const uint32_t *sys24_frame(void);                      /* 496 x 384, 0xRRGGBB */
const uint16_t *sys24_numbers(void);                    /* the palette numbers behind it */
void sys24_color(const uint16_t *numbers, uint32_t *pixels);           /* with the palette RAM as it is now */
const int16_t *sys24_samples(unsigned *count);          /* stereo pairs of the last frame, at SYS24_SAMPLE_HZ */

size_t sys24_state_bytes(void);
void sys24_state_save(uint8_t *block);                  /* between two frames */
int sys24_state_load(const uint8_t *block, size_t size);               /* 0: refused, nothing changed */
typedef struct { size_t ram, ram_bytes; } sys24_state_parts;            /* where a saved block holds every RAM together */
sys24_state_parts sys24_state_layout(void);

typedef struct {
    uint64_t frames, native_main, interpreted_main, native_sub, interpreted_sub;
    uint64_t unmapped_reads, disk_bytes_dropped;        /* written to a track that is not kept */
    uint64_t releases, unknown_words, unknown_states;   /* of an encrypted second processor: times it was let go; words fetched that the images do not hold; states without one */
    uint32_t pc_main, pc_sub;
} sys24_counters;
void sys24_get_counters(sys24_counters *counters);
const uint8_t *sys24_ram(unsigned which, uint32_t *bytes);              /* 0 the main one's, 1 the second one's: 256 KiB each, big-endian */
void sys24_write_observed(FILE *file);                  /* {"main":{...},"sub":{...}} */
/* The same places, without those of the program ROM, which is translated whole. `cpu` points to the number of the 68000. `place`: code in a RAM, with its bytes.
 * `offset`: code of the ROM board or of a decrypted image, as its region and its offset only: those bytes are in the player's romset, or come from it and its key. */
void sys24_each_observed(void (*place)(void *cpu, uint32_t region, uint32_t offset, const uint8_t *bytes, unsigned length),
                         void (*offset)(int cpu, uint32_t region, uint32_t offset));
void sys24_observe(int on);
void sys24_force_reference(int on);
#endif
