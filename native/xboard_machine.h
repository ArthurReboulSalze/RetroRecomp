/* The Sega X Board: two 68000 at 12.5 MHz, a sound Z80 at 4 MHz, the road, the tilemaps of the System 16B, zoomed sprites, a YM2151 and a SegaPCM. Adapted
 * from MAME's src/mame/sega/segaxbd.cpp (license:BSD-3-Clause, copyright-holders: Aaron Giles; licenses/sega-xboard.md).
 *
 * One machine in the process. The two 68000 start their instructions in the order of their clock, the main one first on equal clocks
 * (m68000_board_sched.h); MAME lets each run up to 2,083 clocks in turn, 4 clocks around an interrupt. The Z80 follows them: it runs up to the instruction that
 * writes to it, and to each line of the screen. Nothing the Z80 does reaches the 68000. Time is counted in 68000 clocks: 800 a line, 262 lines.
 *
 * An encrypted main 68000 (FD1094) executes the images the conversion made, one a state (sega_encrypted_68000.h): no key is here. What it executes outside its ROM is not
 * decrypted, as in MAME, and no game was seen to execute RAM. Built with XBOARD_SOUND2, the board has Super Monaco GP's second sound board: a Z80 and a SegaPCM whose
 * rear speakers are added to the front ones.
 *
 * NOT modelled here yet: the multiplexed sticks of Last Survivor, the network and motor boards. The MB3773 watchdog never fires in MAME's model, since every vertical blank feeds it: left out. */
#ifndef XBOARD_MACHINE_H
#define XBOARD_MACHINE_H
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

typedef struct {
    /* Big-endian 68000 words (80000h bytes each), the Z80's 64 KiB, three planes of tiles, little-endian 32-bit sprite words, the road's planes, PCM samples. */
    const uint8_t *program, *sub_program, *sound, *tiles, *sprites, *road, *pcm;
    size_t tile_bytes, sprite_bytes, road_bytes, pcm_bytes;
    const uint8_t *opcodes, *states;                    /* an encrypted main one: its images of 80000h bytes and their table; none: a plain one */
    unsigned images;
    const uint8_t *sound2, *pcm2;                       /* the second sound board's, with XBOARD_SOUND2 */
    size_t pcm2_bytes;
    int road_behind;                                    /* After Burner: the road is behind the tilemaps */
    int level_6_is_4;                                   /* GP Rider: MAME's « hack » (the level of the two interrupts together) */
    int motor_port;                                     /* the six motor bits of port A: 0 as given, 1 read as 1 (After Burner), 2 read as 0 (Super Monaco GP) */
    uint8_t adc_reverse;                                /* one bit a channel */
} xboard_config;

/* The ports as the board reads them: 0 is pressed. The analogue channels are what the converter sees, already in the cabinet's range. */
typedef struct { uint8_t port_0a, port_0b, port_1a, port_1b, dsw_a, dsw_b, analogue[8]; } xboard_inputs;

#define XBOARD_WIDTH 320
#define XBOARD_HEIGHT 224
#define XBOARD_LINE_CLOCKS 800u
#define XBOARD_LINES 262u
#define XBOARD_CLOCK_HZ 12500000u
#define XBOARD_SAMPLE_HZ 62500u                         /* one YM2151 sample: 64 clocks of the Z80 */
#define XBOARD_MAX_SAMPLES 1200u                        /* more than a frame holds */

int xboard_init(const xboard_config *config);           /* 0 when a ROM is wrong; ends with a power-on reset, the battery RAMs blank */
void xboard_power_on(void);                             /* the cabinet switched off and on: everything as after xboard_init but the battery RAMs, which stay */
void xboard_put_backup(unsigned which, const uint8_t *bytes);           /* 0 or 1, 16 KiB: before the next frame */
void xboard_run_frame(const xboard_inputs *inputs);     /* to the next line 224 */
const uint32_t *xboard_frame(void);                     /* 320 x 224, 0xRRGGBB */
const uint16_t *xboard_numbers(void);                   /* the palette numbers behind it */
void xboard_color(const uint16_t *numbers, uint32_t *pixels);          /* with the palette RAM as it is now */
const int16_t *xboard_samples(unsigned *count);         /* stereo pairs of the last frame, at XBOARD_SAMPLE_HZ */
unsigned xboard_lamps(void);                            /* bit 0 lock on, 1 danger, 2 altitude, 3 start (After Burner II's names) */

size_t xboard_state_bytes(void);
void xboard_state_save(uint8_t *block);                 /* between two frames */
int xboard_state_load(const uint8_t *block, size_t size);              /* 0: refused, nothing changed */
/* Where a saved block holds every RAM together; the rest is processors, chips and clocks. */
typedef struct { size_t ram, ram_bytes; } xboard_state_parts;
xboard_state_parts xboard_state_layout(void);

typedef struct {
    uint64_t frames, native_main, interpreted_main, native_sub, interpreted_sub, native_z80, interpreted_z80, native_z80_2, interpreted_z80_2;
    uint64_t unmapped_reads, unknown_states;            /* states asked for that have no image: 0, or the game is lost */
    uint32_t pc_main, pc_sub, pc_z80, pc_z80_2;
} xboard_counters;
void xboard_get_counters(xboard_counters *counters);
/* The memories a check compares: 0 and 1 the battery RAMs, 2 and 3 the sub's RAMs (16 KiB each, big-endian). */
const uint8_t *xboard_ram(unsigned which, uint32_t *bytes);
void xboard_write_observed(FILE *file);                 /* {"main":{...},"sub":{...},"z80":{...}}, and "z80_2" */
/* The same places, without those of the program ROMs and of their decrypted images, which are translated whole. `cpu` points to the number of the 68000, the two
 * functions of a Z80 have the number of the board's (the second one's are not called without it). */
void xboard_each_observed(void (*place)(void *cpu, uint32_t region, uint32_t offset, const uint8_t *bytes, unsigned length),
                          void (*const sound_rom[2])(uint32_t offset), void (*const sound_ram[2])(uint16_t address, const uint8_t bytes[4]));
void xboard_observe(int on);                            /* 0: interpreted instructions are counted and their places are not kept */
void xboard_force_reference(int on);                    /* every CPU interpreted */
#endif
