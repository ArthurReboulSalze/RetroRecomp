/* The Sega Y Board: three 68000 at 12.5 MHz (the main one, X and Y), a sound Z80, zoomed sprites in a plane that turns, the sprites of the System 16B over
 * them, a YM2151 and a SegaPCM. Adapted from MAME's src/mame/sega/segaybd.cpp (license:BSD-3-Clause, copyright-holders: Aaron Giles;
 * licenses/sega-yboard.md).
 *
 * One machine in the process. The three 68000 start their instructions in the order of their clock, main then X then Y on equal clocks
 * (m68000_board_sched.h); MAME lets each run ahead of the others. The Z80 follows them: it runs up to the instruction that writes to it, and to each line of
 * the screen. Nothing the Z80 does reaches the 68000.
 *
 * Time: 60 pictures a second of 262 lines, MAME's figures (« to be verified » in its source); a line is not a whole number of clocks. The place of the timer
 * interrupt, line 170, is MAME's too, found by trial there.
 *
 * NOT modelled: the link board of one Power Drift, the drive boards, the MB3773 watchdog (the games feed it). */
#ifndef YBOARD_MACHINE_H
#define YBOARD_MACHINE_H
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

typedef struct {
    /* Big-endian 68000 words (80000h bytes, then twice 40000h), the Z80's 64 KiB, big-endian 16-bit and 64-bit sprite words, PCM samples. */
    const uint8_t *program, *program_x, *program_y, *sound, *sprites, *ysprites, *pcm;
    size_t sprite_bytes, ysprite_bytes, pcm_bytes;
} yboard_config;

/* The ports as the board reads them. The analogue channels: 0 to 2 are the converter's own, 3 to 6 what its fourth input sees as the program chooses. */
typedef struct { uint8_t port_a, port_b, port_c, dsw, coinage, analogue[7]; } yboard_inputs;

#define YBOARD_WIDTH 320
#define YBOARD_HEIGHT 224
#define YBOARD_LINES 262u
#define YBOARD_CLOCK_HZ 12500000u
#define YBOARD_FRAME_HZ 60u
#define YBOARD_SAMPLE_NUMERATOR 32215900u               /* one YM2151 sample: 64 clocks of the Z80, at 32.2159 MHz / 8 */
#define YBOARD_SAMPLE_DENOMINATOR 512u
#define YBOARD_MAX_SAMPLES 1200u                        /* more than a frame holds */
#define YBOARD_BACKUP_BYTES 0x4000u

int yboard_init(const yboard_config *config);           /* 0 when a ROM is wrong; ends with a power-on reset, the battery RAM blank */
void yboard_power_on(void);                             /* the cabinet switched off and on: everything as after yboard_init but the battery RAM, which stays */
void yboard_put_backup(const uint8_t *bytes);           /* 16 KiB: before the next frame */
const uint8_t *yboard_backup(void);
void yboard_run_frame(const yboard_inputs *inputs);     /* to the next line 224 */
const uint32_t *yboard_frame(void);                     /* 320 x 224, 0xRRGGBB */
const uint16_t *yboard_numbers(void);                   /* the palette numbers behind it */
void yboard_color(const uint16_t *numbers, uint32_t *pixels);          /* with the palette RAM as it is now */
const int16_t *yboard_samples(unsigned *count);         /* stereo pairs of the last frame, at the YM2151's rate */

size_t yboard_state_bytes(void);
void yboard_state_save(uint8_t *block);                 /* between two frames */
int yboard_state_load(const uint8_t *block, size_t size);              /* 0: refused, nothing changed */
/* Where a saved block holds every RAM together; the rest is processors, chips and clocks. */
typedef struct { size_t ram, ram_bytes; } yboard_state_parts;
yboard_state_parts yboard_state_layout(void);

typedef struct {
    uint64_t frames, native[3], interpreted[3], native_z80, interpreted_z80;
    uint64_t unmapped_reads;
    uint32_t pc[3], pc_z80;
} yboard_counters;
void yboard_get_counters(yboard_counters *counters);
/* The memories a check compares, big-endian: 0 shared, 1 the main one's, 2 X's with the battery RAM behind, 3 Y's. */
const uint8_t *yboard_ram(unsigned which, uint32_t *bytes);
void yboard_write_observed(FILE *file);                 /* {"main":{...},"sub":{...},"sub2":{...},"z80":{...}} */
/* The same places, without those of the program ROMs, which are translated whole. `cpu` points to the number of the 68000. */
void yboard_each_observed(void (*place)(void *cpu, uint32_t region, uint32_t offset, const uint8_t *bytes, unsigned length),
                          void (*sound_rom)(uint32_t offset), void (*sound_ram)(uint16_t address, const uint8_t bytes[4]));
void yboard_observe(int on);                            /* 0: interpreted instructions are counted and their places are not kept */
void yboard_force_reference(int on);                    /* every CPU interpreted */
#endif
