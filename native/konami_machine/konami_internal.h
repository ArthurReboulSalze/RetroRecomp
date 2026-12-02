/* What the two files of the Konami board model share. konami_board.c: the frame, the processors' buses, the sound, the state, and the boards of MAME's tmnt.cpp;
 * konami_board2.c: the boards of MAME's tmnt2.cpp. See konami_board.h for the source and the licence. */
#ifndef RR_KONAMI_INTERNAL_H
#define RR_KONAMI_INTERNAL_H
#include "konami_board.h"
#include "er5911.h"
#include "k007232.h"
#include "k051960.h"
#include "k052109.h"
#include "k053245.h"
#include "k053260.h"
#include "k054000.h"
#include "cps1_opm.h"
#include "m68000_board_instance.h"
#include "m68000_board_sched.h"
#include "upd7759.h"
#include "z80_board_cpu.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

RR_BOARD_CPU(0)
RR_BOARD_Z80(0)

enum { LINES = 264, LINE_PIXELS = 384, VBLANK_LINE = 240, TOP_LINE = 16 };
enum { WORK_RAM = 0x4000, AUDIO_CAPACITY = 2048 };
enum { REGION_ROM = 1, REGION_RAM_A, REGION_RAM_B };
#define KONAMI_NEVER UINT64_MAX

typedef struct {
    const char *name;
    int second;                         /* a board of tmnt2.cpp */
    uint32_t main_clock, sound_clock;
    uint32_t rom_bytes;
    uint32_t ram[2];                    /* work RAM blocks of 16 KiB; 0: none */
    int left, width;                    /* visible columns */
    int palette_size;
    unsigned shadow_numerator, shadow_denominator;      /* tmnt.cpp's boards; the others use MAME's 0.6 */
    int ym_gain, pcm_gain;              /* 16.16, of each chip output */
    int mono, swapped;                  /* both sides on one speaker; the 053260's sides exchanged */
    int irq_level;                      /* the 052109's interrupt on the 68000 */
    int z_rejection;                    /* k053245.h */
    uint16_t z80_rom, z80_ram, z80_ym, z80_arm, z80_pcm;               /* the Z80's map: the end of the ROM, then the chips (0: not wired) */
} board_type;

typedef struct {
    konami_config config;
    konami_regions rom;
    const board_type *type;
    k052109 tiles;
    k051960 sprites;
    k053245 objects;
    k007232 samples;
    k053260 pcm;
    k054000 hits;
    er5911 eeprom;
    cps1_opm *opm;
    upd7759 voice;
    RrBoardSched sched;
    /* state */
    uint8_t ram[2][WORK_RAM], palette[4096], sound_ram[0x800];
    uint16_t port[KONAMI_PORTS];
    uint64_t lines_run;                 /* since the reset; line 0 of the count is the first of VBLANK */
    uint64_t ym_samples;                /* samples made since the reset */
    uint8_t control, sound_latch, sound_reset_port, title_playing;
    uint64_t title_start;               /* the YM2151 sample the title music started at */
    uint8_t priority;                   /* tmnt: the two priority bits */
    int32_t k007232_out;                /* the sample held between two YM2151 samples */
    uint64_t frame;
    /* the boards of tmnt2.cpp */
    uint8_t sprite_ram[0x4000];         /* as the 68000 sees it: the 053245 has one word in eight */
    uint8_t mixer[16];                  /* the 053251 */
    uint8_t protection[32], extra[128];
    uint8_t last_irq, dim_c, dim_v, tile_bank;
    uint8_t nmi_line;                   /* the Z80's /NMI, as the board's flip-flop holds it */
    uint64_t nmi_at, nmi_blocked;       /* in Z80 clocks: the SH1 rise that will interrupt; before this one none does */
    uint32_t random;
    int drawn;                          /* the first line not drawn yet */
    /* not state */
    size_t opm_bytes;
    uint8_t *undo;                      /* one state, for a load that is refused half way and for the hashes */
    uint16_t indexed[KONAMI_MAX_WIDTH * KONAMI_HEIGHT];
    uint8_t order[KONAMI_MAX_WIDTH * KONAMI_HEIGHT];    /* the priority bitmap */
    uint32_t rgb[KONAMI_MAX_WIDTH * KONAMI_HEIGHT];
    int16_t audio[2 * AUDIO_CAPACITY];
    size_t audio_count;
} konami_machine;
extern konami_machine konami_m;
#define M konami_m

/* konami_board.c */
uint32_t konami_line_clocks(void);
uint64_t konami_now(void);                              /* the board's time, in 68000 clocks: the start of the instruction in progress */
uint64_t konami_sound_time(uint64_t main_clock);
uint64_t konami_ym_clock(uint64_t sound_clock);
uint64_t konami_video_ticks(uint64_t main_clock);       /* the 24 MHz clock the video chips count on */
void konami_catch_up_sound(void);
void konami_sound_until(uint64_t sound_clock);          /* the samples due at a clock of the Z80 */
uint32_t konami_tile_offset(uint32_t address);          /* A12 is not connected */

/* konami_board2.c */
int konami2_init(void);
void konami2_reset(void);
uint16_t konami2_read(uint32_t address, uint16_t mask);
void konami2_write(uint32_t address, uint16_t value, uint16_t mask);
uint8_t konami2_z80_read(uint16_t address, uint64_t now);
void konami2_z80_write(uint16_t address, uint8_t value, uint64_t now);
void konami2_draw_to(int line);                         /* the lines not drawn yet, up to this one included, as everything is now */
void konami2_color(void);
void konami2_update_irq(void);
#endif
