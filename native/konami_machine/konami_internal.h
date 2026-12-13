/* What every Konami 68000 board is built on: the frame, the two processors' buses, the mix and the quick state (konami_board.c). It names no board and no chip of
 * the picture or of the samples: those are in the one file of the board's family, which a game is built with (docs/KONAMI.md, section 8), through `konami_family`.
 * So a new family is new files, and the games of the others are not built again. See konami_board.h for the source and the licence. */
#ifndef RR_KONAMI_INTERNAL_H
#define RR_KONAMI_INTERNAL_H
#include "konami_board.h"
#include "konami_walk.h"
#include "cps1_opm.h"
#include "m68000_board_instance.h"
#include "m68000_board_sched.h"
#include "z80_board_cpu.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

RR_BOARD_CPU(0)
RR_BOARD_Z80(0)

enum { LINES = 264, LINE_PIXELS = 384, VBLANK_LINE = 240, TOP_LINE = 16 };
enum { WORK_RAM = 0x4000, MAX_WORK_RAM = 0x20000, AUDIO_CAPACITY = 2048, PORTS = 24 };
enum { REGION_ROM = 1, REGION_RAM_A, REGION_RAM_B };
enum { YM_CLOCK = 3579545 };
#define KONAMI_NEVER UINT64_MAX

/* What every board has, in the table of its family. */
typedef struct {
    const char *name;
    uint32_t main_clock, sound_clock, ym_clock;
    uint32_t rom_bytes;
    uint32_t ram[2];                    /* work RAM blocks; 0: none */
    uint32_t ram_bytes;                 /* of each block; 0: 16 KiB */
    int left, width;                    /* visible columns */
    int palette_size;
    int ym_gain, pcm_gain;              /* 16.16, of each chip output; ym_gain 0: no YM2151 on the board */
    int mono, swapped, ym_swapped;      /* both sides on one speaker; the sides of the samples, of the YM2151, exchanged */
    uint32_t z80_ram_bytes;
    uint32_t z80_bank;                  /* the end of the 16 KiB bank that follows the ROM; 0: none */
    uint32_t z80_bank_base;             /* where bank 0 starts in the sound ROM */
    uint16_t z80_rom, z80_ram;          /* the Z80's map: the end of the ROM, then its RAM */
} board_type;

/* What a family of boards does its own way. */
typedef struct {
    const char *const *ports;           /* MAME's names of the input ports its sets have, numbered from 0 */
    int port_count;
    const board_type *(*find)(const char *board);                       /* NULL: none of the family's */
    int (*init)(void);                                                  /* its chips, from the ROMs; 0: refused */
    void (*shutdown)(void);
    void (*reset)(void);                                                /* after the trunk's own and before the processors start */
    uint16_t (*read)(uint32_t address, uint16_t mask);                  /* the 68000's map, its program and its work RAM aside */
    void (*write)(uint32_t address, uint16_t value, uint16_t mask);
    uint8_t (*z80_read)(uint16_t address, uint64_t now);                /* the Z80's, the same */
    void (*z80_write)(uint16_t address, uint8_t value, uint64_t now);
    void (*sound_event)(uint64_t at);                                   /* the Z80 reached M.nmi_at, a clock of its own; NULL: the family sets none */
    void (*sample)(int32_t pcm[2]);                                     /* the sample chip, one sample of the YM2151 */
    void (*master)(int64_t mixed[2]);                                   /* what the mixed sound goes through (16.16); NULL: nothing */
    void (*line)(int line);                                             /* a line starts; NULL: nothing */
    void (*vblank)(void);                                               /* the vertical blank starts: the picture in M.rgb, then the chips and the interrupt */
    uint8_t *(*eeprom)(void);                                           /* the 128 bytes the cabinet keeps; NULL: the board has none */
    /* its part of a quick state, then of the memories */
    size_t state_bytes, memory_bytes;
    void (*walk_state)(walk *w);
    void (*walk_memories)(walk *w);
    int (*plausible)(void);
} board_family;
extern const board_family konami_family;                                /* of the one family the game is built with */

typedef struct {
    konami_config config;
    konami_region rom[KONAMI_REGIONS];
    int regions;
    const uint8_t *maincpu, *audiocpu;
    size_t audiocpu_size;
    const board_type *type;
    cps1_opm *opm;
    RrBoardSched sched;
    /* state */
    uint8_t ram[2][MAX_WORK_RAM], palette[4096], sound_ram[0x2000];
    uint16_t port[PORTS];
    uint64_t lines_run;                 /* since the reset; line 0 of the count is the first of VBLANK */
    uint64_t ym_samples;                /* samples made since the reset */
    uint64_t frame;
    uint64_t nmi_at;                    /* in Z80 clocks: the next event of the sound board that comes from outside the Z80 (`sound_event`) */
    uint8_t last_irq, sound_bank;       /* the line of konami_sound_irq_edge; the bank of the sound ROM */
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

konami_region konami_rom(const char *name);             /* one of the game's regions; size 0: it has none of that name */
uint32_t konami_line_clocks(void);
uint64_t konami_now(void);                              /* the board's time, in 68000 clocks: the start of the instruction in progress */
uint64_t konami_sound_time(uint64_t main_clock);
uint64_t konami_ym_clock(uint64_t sound_clock);
uint64_t konami_video_ticks(uint64_t main_clock);       /* the 24 MHz clock the video chips count on */
uint64_t konami_vblank_ticks(void);                     /* the same clock, at the start of the line in progress */
int konami_line(void);                                  /* the screen line the 68000 is in */
void konami_catch_up_sound(void);
void konami_sound_until(uint64_t sound_clock);          /* the samples due at a clock of the Z80 */
void konami_sound_until_now(void);                      /* the sound made up to the 68000's instruction, before something of it changes from this side */
void konami_sound_irq(void);
void konami_sound_irq_edge(unsigned bit, int rising);   /* the 68000's output port; `rising` 0: the falling edge interrupts the Z80 */
uint32_t konami_work_bytes(void);                       /* of each block of work RAM */
void konami_levels(float contrast, uint32_t level[32]);  /* the eight bits of each five-bit level of the palette, as MAME adjusts them */

static inline uint16_t konami_big(const uint8_t *p) { return (uint16_t)(p[0] << 8 | p[1]); }
static inline void konami_store(uint8_t *p, uint16_t value, uint16_t mask)
{
    if (mask & 0xff00) p[0] = (uint8_t)(value >> 8);
    if (mask & 0x00ff) p[1] = (uint8_t)value;
}
#endif
