/* What the four files of the Konami board model share. konami_board.c: the frame, the processors' buses, the sound, the state, and the boards of MAME's tmnt.cpp;
 * konami_board2.c: the boards of MAME's tmnt2.cpp; konami_board3.c: X-Men's; konami_board4.c: Run and Gun's. See konami_board.h for the source and the licence. */
#ifndef RR_KONAMI_INTERNAL_H
#define RR_KONAMI_INTERNAL_H
#include "konami_board.h"
#include "er5911.h"
#include "k007232.h"
#include "k051960.h"
#include "k052109.h"
#include "k053245.h"
#include "k053247.h"
#include "k053260.h"
#include "k054000.h"
#include "k054539.h"
#include "konami_walk.h"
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
enum { WORK_RAM = 0x4000, MAX_WORK_RAM = 0x20000, AUDIO_CAPACITY = 2048 };
enum { REGION_ROM = 1, REGION_RAM_A, REGION_RAM_B };
#define KONAMI_NEVER UINT64_MAX

/* What a board does its own way, apart from the boards of tmnt.cpp (family NULL), which konami_board.c has whole. */
typedef struct {
    int (*init)(void);
    void (*reset)(void);
    uint16_t (*read)(uint32_t address, uint16_t mask);                  /* the 68000's map, its program and its work RAM aside */
    void (*write)(uint32_t address, uint16_t value, uint16_t mask);
    uint8_t (*z80_read)(uint16_t address, uint64_t now);                /* the Z80's, the same */
    void (*z80_write)(uint16_t address, uint8_t value, uint64_t now);
    void (*sample)(int32_t pcm[2]);                                     /* the sample chip, one sample of the YM2151 */
    void (*master)(int64_t mixed[2]);                                   /* what the mixed sound goes through; NULL: nothing */
    void (*line)(int line);                                             /* a line starts; NULL: nothing */
    void (*draw_to)(int line);                                          /* the lines not drawn yet, up to this one included, as everything is now */
    void (*update_irq)(void);
    /* NULL on the boards before Run and Gun */
    void (*sound_event)(uint64_t at);                                   /* the Z80 reached M.nmi_at, a clock of its own; NULL: the 053260's NMI */
    void (*color)(void);                                                /* the picture's colours; NULL: konami_color */
    size_t state_bytes, memory_bytes;                                   /* the board's own parts of a state, after X-Men's and after the memories */
    void (*walk_state)(walk *w);
    void (*walk_memories)(walk *w);
    int (*plausible)(void);
} board_family;

typedef struct {
    const char *name;
    const board_family *family;
    uint32_t main_clock, sound_clock, ym_clock;
    uint32_t rom_bytes;
    uint32_t ram[2];                    /* work RAM blocks; 0: none */
    uint32_t ram_bytes;                 /* of each block; 0: 16 KiB */
    int left, width;                    /* visible columns */
    int palette_size;
    unsigned shadow_numerator, shadow_denominator;      /* tmnt.cpp's boards; the others use MAME's 0.6 */
    int ym_gain, pcm_gain;              /* 16.16, of each chip output; ym_gain 0: no YM2151 on the board */
    int mono, swapped, ym_swapped;      /* both sides on one speaker; the sides of the samples, of the YM2151, exchanged */
    int highlights;                     /* the shadows may be highlights, and the picture dimmed (konami_board2.c) */
    int irq_level;                      /* the 052109's interrupt on the 68000 */
    int z_rejection;                    /* k053245.h */
    uint32_t z80_ram_bytes;
    uint32_t z80_bank;                  /* the end of the 16 KiB bank that follows the ROM; 0: none */
    uint32_t z80_bank_base;             /* where bank 0 starts in the sound ROM (Run and Gun: 0x10000) */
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
    k053247 sprites247;
    k054539 pcm539;
    er5911 eeprom;
    cps1_opm *opm;
    upd7759 voice;
    RrBoardSched sched;
    /* state */
    uint8_t ram[2][MAX_WORK_RAM], palette[4096], sound_ram[0x2000];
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
    /* X-Men */
    uint8_t latch[3], volume, speakers; /* the 054321: to the Z80 twice, from it; 0 to 64; bit 1 the left side, bit 0 the right one */
    uint8_t muted, irq5_enabled, irq5, sound_bank;
    int32_t pcm_sides[2][2];            /* the two samples of the 054539 around the YM2151's, and how far it is between them, in 125ths */
    uint8_t pcm_phase;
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
uint32_t konami_work_bytes(void);                       /* of each block of work RAM */
void konami_walk_k054539(walk *w, k054539 *chip);

/* konami_board2.c */
extern const board_family konami2_family;
typedef struct { uint8_t layer[3], back, sprites; int back_pen, opaque; } mixer_wiring;        /* the 053251's input of each; the background's pen; the lowest layer hides it */
extern int konami_layer_base[3], konami_sprite_base;    /* what the last drawing made of the 053251 */
uint32_t konami_sprite_mask(int priority);              /* the layers a sprite goes behind */
void konami_draw_layers(const mixer_wiring *wiring, int first, int last);      /* from the lowest layer to the highest */
void konami_color(void);                                /* the picture's colours, once a frame */
uint16_t konami_big(const uint8_t *p);
void konami_levels(float contrast, uint32_t level[32]);  /* the eight bits of each five-bit level of the palette, as MAME adjusts them */
void konami_store(uint8_t *p, uint16_t value, uint16_t mask);
int konami_line(void);                                  /* the screen line the 68000 is in */
void konami_sound_irq_edge(unsigned bit, int rising);   /* the 68000's output port; `rising` 0: the falling edge interrupts the Z80 */

/* konami_board3.c */
extern const board_family konami3_family;
void konami_k054321_write(unsigned reg, uint8_t value);  /* the 054321's registers on the 68000's side */
void konami_k054321_master(int64_t mixed[2]);           /* its volume and the mute line, on the mixed sound */

/* konami_board4.c */
extern const board_family konami4_family;
#endif
