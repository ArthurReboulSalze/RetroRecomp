/* The Sega System 16B board: one 68000 at 10 MHz, a Z80 at 5 MHz, the 315-5195 mapper, the tilemaps and the sprites, a YM2151 and a uPD7759. Adapted
 * from MAME's src/mame/sega/segas16b.cpp (license:BSD-3-Clause, copyright-holders: Aaron Giles; licenses/sega-system16.md).
 *
 * One machine in the process. The 68000 leads: the Z80 follows it and runs up to the instruction that writes to it, up to each vertical blank and to the end
 * of a frame. Nothing the Z80 does reaches the 68000 on this board, so the order is exact for the program. Time is counted in
 * 68000 clocks; the raster (6.2937 MHz, 400 x 262) and the sound clocks are exact fractions of it, never rounded twice.
 *
 * A set with an i8751 has a third actor: the microcontroller is wired to the mapper, which reads and writes the 68000's space for it, and asks for the 68000's
 * interrupts itself. It leads: the 68000 runs up to each access it makes. Nothing the 68000 does reaches it otherwise, so the order is exact.
 *
 * What is NOT modelled here: the trackballs, dials and converters of a few sets. */
#ifndef SYS16B_MACHINE_H
#define SYS16B_MACHINE_H
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

/* The ROM boards (MAME's names): where the program ROMs are, how the sample ROMs are selected and which sprite banks exist. */
enum { SYS16B_5358_SMALL, SYS16B_5358, SYS16B_5521, SYS16B_5704, SYS16B_5797 };

typedef struct {
    int rom_board, alternate_tiles, four_players;       /* four_players: Passing Shot's four ports at 3000 of the I/O space */
    uint32_t work_bytes;                                /* 16 KiB, or 256 KiB */
    const uint8_t *program, *sound, *tiles, *sprites;   /* big-endian 68000 words; the Z80's region, sample banks from 10000; planes; big-endian words */
    size_t program_bytes, sound_bytes, tile_bytes, sprite_bytes;
    /* An encrypted 68000: `images` images of the program as it executes it, one after the other, or 0. One image: an FD1089. More: an FD1094, whose image 0 is
     * the state of a reset and image 1 the interrupts'; `states` has two bytes an image, whether the program can ask for it and the state it asks for. */
    const uint8_t *opcodes, *states;
    unsigned images;
    const uint8_t *mcu;                                 /* the 4 KiB program of the i8751, or NULL */
    const uint8_t *sound_opcodes;                       /* an encrypted Z80: what its first 32 KiB execute, or NULL */
} sys16b_config;

/* The ports as the board reads them: 0 is pressed. */
typedef struct { uint8_t service, p1, p2, dsw1, dsw2, p3, p4; } sys16b_inputs;

#define SYS16B_WIDTH 320
#define SYS16B_HEIGHT 224
#define SYS16B_FRAME_PIXELS 104800u                     /* 400 x 262 at 25,174,800 / 4 Hz: 60.05 frames a second */
#define SYS16B_PIXEL_HZ 6293700u
#define SYS16B_SAMPLE_HZ 62500u                         /* one YM2151 sample: 80 clocks of the Z80 */
#define SYS16B_MAX_SAMPLES 1200u                        /* more than a frame holds */

int sys16b_init(const sys16b_config *config);           /* 0 when a ROM or the map is wrong; ends with a power-on reset */
void sys16b_reset(void);                                /* the reset line: the RAMs stay */
void sys16b_power_on(void);                             /* the cabinet switched off and on: everything as after sys16b_init */
void sys16b_run_frame(const sys16b_inputs *inputs);     /* to the next vertical blank, its interrupt requested */
const uint32_t *sys16b_frame(void);                     /* 320 x 224, 0xRRGGBB */
/* The palette numbers behind it, and their colours with the palette RAM as it is now. */
const uint16_t *sys16b_numbers(void);
void sys16b_color(const uint16_t *numbers, uint32_t *pixels);
/* The mono samples of the last frame, at SYS16B_SAMPLE_HZ. */
const int16_t *sys16b_samples(unsigned *count);

size_t sys16b_state_bytes(void);
void sys16b_state_save(uint8_t *block);                 /* between two frames; nothing is allocated after the first one */
/* Where a saved block holds what: all the RAMs together, and the analogue filters. The rest is processors, chips and clocks. */
typedef struct { size_t ram, ram_bytes, filters, filter_bytes; } sys16b_state_parts;
sys16b_state_parts sys16b_state_layout(void);
int sys16b_state_load(const uint8_t *block, size_t size);                /* 0: refused */

typedef struct {
    uint64_t frames, native_68k, interpreted_68k, native_z80, interpreted_z80;
    uint64_t open_bus_reads;                            /* reads nothing answers */
    uint64_t mapper_writes;
    uint64_t mcu_instructions;                          /* the i8751, emulated: it has no native step */
    uint64_t unknown_states;                            /* states an FD1094 program asked for that no image was made for: 0, or the game is lost */
    uint32_t pc, z80_pc, mcu_pc;
} sys16b_counters;
void sys16b_get_counters(sys16b_counters *counters);
const uint8_t *sys16b_work_ram(uint32_t *bytes);
void sys16b_set_work_ram(const uint8_t *bytes);         /* all of it, between two frames */
/* For a check against another run: the CRC of the tile, text, sprite and palette RAMs, with the caller's CRC function. */
uint32_t sys16b_video_crc(uint32_t (*crc)(uint32_t value, const void *data, size_t bytes));
/* What ran without a native step, for the next conversion pass: {"m68k":{...},"z80":{...}} */
void sys16b_write_observed(FILE *file);
void sys16b_observe(int on);                            /* 0: interpreted instructions are counted and their places are not kept */
void sys16b_force_reference(int on);                    /* both CPUs interpreted */
#endif
