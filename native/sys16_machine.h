/* The Sega System 16A, 16B and System 18 boards as one program drives them: a 68000 at 10 MHz, a sound Z80, the tilemaps and the sprites, and each board's own map and
 * sound. Adapted from MAME's src/mame/sega/segas16a.cpp, segas16b.cpp and segas18.cpp (license:BSD-3-Clause, copyright-holders: Aaron Giles; licenses/sega-system16.md).
 * A program is built for one board: SYS16_MODEL is SYS16_A, SYS16_B or SYS16_18, and the board is sys16a_machine.c, sys16b_machine.c or sys18_machine.c over
 * sys16_core.inc.
 *
 * One machine in the process. The 68000 leads: the Z80 follows it and runs up to the instruction that writes to it, up to each vertical blank and to the end
 * of a frame. Nothing the Z80 does reaches the 68000 on this board, so the order is exact for the program. Time is counted in
 * 68000 clocks; the raster (6.2937 MHz, 400 x 262) and the sound clocks are exact fractions of it, never rounded twice.
 *
 * A set with an i8751 has a third actor: the microcontroller is wired to the mapper, which reads and writes the 68000's space for it, and asks for the 68000's
 * interrupts itself. It leads: the 68000 runs up to each access it makes. Nothing the 68000 does reaches it otherwise, so the order is exact.
 *
 * What is NOT modelled here: the dials and the converters of a few sets, and some trackballs (Laser Ghost's guns and the three baseball games' controls are). */
#ifndef SYS16_MACHINE_H
#define SYS16_MACHINE_H
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

#define SYS16_A 0
#define SYS16_B 1
#define SYS16_18 2
#ifndef SYS16_MODEL
#error "SYS16_MODEL names the board"
#endif

/* The 16B's ROM boards (MAME's names): where the program ROMs are, how the sample ROMs are selected and which sprite banks exist. */
enum { SYS16B_5358_SMALL, SYS16B_5358, SYS16B_5521, SYS16B_5704, SYS16B_5797 };

typedef struct {
    int rom_board, alternate_tiles, four_players;       /* four_players: Passing Shot's four ports at 3000 of the I/O space */
    int guns;                                           /* the System 18: Laser Ghost's three guns */
    int balls;                                          /* the 16A: Major League's trackballs, bats and stance buttons; the 16B: the counters of two trackballs at 3000 of the I/O space */
    uint32_t work_bytes;                                /* 16 KiB, or 256 KiB */
    const uint8_t *program, *sound, *tiles, *sprites;   /* big-endian 68000 words; the Z80's region, sample banks from 10000; planes; big-endian words */
    size_t program_bytes, sound_bytes, tile_bytes, sprite_bytes;
    /* An encrypted 68000: `images` images of the program as it executes it, one after the other, or 0. One image: an FD1089. More: an FD1094, whose image 0 is
     * the state of a reset and image 1 the interrupts'; `states` has two bytes an image, whether the program can ask for it and the state it asks for. */
    const uint8_t *opcodes, *states;
    unsigned images;
    const uint8_t *speech, *speech_data;                /* the 16A's uPD7751: its 1 KiB program and its samples, or NULL */
    size_t speech_data_bytes;
    const uint8_t *mcu;                                 /* the 4 KiB program of the i8751, or NULL */
    const uint8_t *sound_opcodes;                       /* an encrypted Z80: what its first 32 KiB execute, or NULL */
} sys16_config;

/* The ports as the board reads them: 0 is pressed. */
typedef struct {
    uint8_t service, p1, p2, dsw1, dsw2, p3, p4, p5, service2;      /* the System 18: COINAGE and DSW, P3, EXP3, EXP4, EXSERVICE; the 16B: p5 is the port MAME calls UNUSED */
    uint8_t gun[3][2];                                              /* what the guns' converter gives for X and for Y */
    uint8_t ball[2][2], bat[2];                                     /* with `balls`: the counters of the trackballs; the 16A's bats */
} sys16_inputs;

#define SYS16_WIDTH 320
#define SYS16_HEIGHT 224
#if SYS16_MODEL == SYS16_A
#define SYS16_FRAMES_NUMERATOR 60u                      /* MAME's figure, « to be verified » there */
#define SYS16_FRAMES_DENOMINATOR 1u
#elif SYS16_MODEL == SYS16_18
#define SYS16_FRAMES_NUMERATOR 5723u                    /* 57.23, « verified on pcb » in MAME */
#define SYS16_FRAMES_DENOMINATOR 100u
#else
#define SYS16_FRAMES_NUMERATOR 6293700u                 /* 25,174,800 / 4 Hz over 400 x 262 pixels: 60.05 frames a second */
#define SYS16_FRAMES_DENOMINATOR 104800u
#endif
#if SYS16_MODEL == SYS16_18
#define SYS16_SAMPLE_HZ 500000u                         /* one YM3438 sample: 144 clocks of its 8 MHz */
#define SYS16_SAMPLE_PART 9u
#else
#define SYS16_SAMPLE_HZ 62500u                          /* one YM2151 sample: 64 clocks of its 4 MHz */
#define SYS16_SAMPLE_PART 1u
#endif
#define SYS16_CHANNELS 1u
#define SYS16_MAX_SAMPLES 1200u                        /* more than a frame holds */

int sys16_init(const sys16_config *config);           /* 0 when a ROM or the map is wrong; ends with a power-on reset */
void sys16_reset(void);                                /* the reset line: the RAMs stay */
void sys16_power_on(void);                             /* the cabinet switched off and on: everything as after sys16_init */
void sys16_run_frame(const sys16_inputs *inputs);     /* to the next vertical blank, its interrupt requested */
const uint32_t *sys16_frame(void);                     /* 320 x 224, 0xRRGGBB */
/* The palette numbers behind it, and their colours with the palette RAM as it is now. */
const uint16_t *sys16_numbers(void);
void sys16_color(const uint16_t *numbers, uint32_t *pixels);
/* The samples of the last frame, at SYS16_SAMPLE_HZ / SYS16_SAMPLE_PART, SYS16_CHANNELS together. */
const int16_t *sys16_samples(unsigned *count);

size_t sys16_state_bytes(void);
void sys16_state_save(uint8_t *block);                 /* between two frames; nothing is allocated after the first one */
/* Where a saved block holds what: all the RAMs together, and the analogue filters. The rest is processors, chips and clocks. */
typedef struct { size_t ram, ram_bytes, filters, filter_bytes; } sys16_state_parts;
sys16_state_parts sys16_state_layout(void);
int sys16_state_load(const uint8_t *block, size_t size);                /* 0: refused */

typedef struct {
    uint64_t frames, native_68k, interpreted_68k, native_z80, interpreted_z80;
    uint64_t open_bus_reads;                            /* reads nothing answers */
    uint64_t mapper_writes, vdp_writes;
    uint64_t speech_instructions;                       /* the uPD7751, emulated too */
    uint64_t mcu_instructions;                          /* the i8751, emulated: it has no native step */
    uint64_t unknown_states;                            /* states an FD1094 program asked for that no image was made for: 0, or the game is lost */
    uint32_t pc, z80_pc, mcu_pc;
} sys16_counters;
void sys16_get_counters(sys16_counters *counters);
const uint8_t *sys16_work_ram(uint32_t *bytes);
void sys16_set_work_ram(const uint8_t *bytes);         /* all of it, between two frames */
/* For a check against another run: the CRC of the tile, text, sprite and palette RAMs, with the caller's CRC function. */
uint32_t sys16_video_crc(uint32_t (*crc)(uint32_t value, const void *data, size_t bytes));
/* What ran without a native step, for the next conversion pass: {"m68k":{...},"z80":{...}} */
void sys16_write_observed(FILE *file);
/* The same places, without those of the program ROM: it is translated whole. */
void sys16_each_observed(void (*ram)(void *context, uint32_t region, uint32_t offset, const uint8_t *bytes, unsigned length), void (*sound_rom)(uint32_t offset),
                         void (*sound_ram)(uint16_t address, const uint8_t bytes[4]));
void sys16_observe(int on);                            /* 0: interpreted instructions are counted and their places are not kept */
void sys16_force_reference(int on);                    /* both CPUs interpreted */
#endif
