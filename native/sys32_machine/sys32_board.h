/* The Sega System 32 board: memory maps, interrupt controller, timers, I/O, the shared RAM and the order of the processors. Adapted from
 * MAME's src/mame/sega/segas32.cpp and segas32_v.cpp (BSD-3-Clause, copyright-holders: Aaron Giles; licenses/sys32-mame.md). */
#ifndef SYS32_BOARD_H
#define SYS32_BOARD_H

#include <stdbool.h>
#include <stdint.h>

#include "sega_io_5296.h"
#include "sys32_extra.h"
#include "sys32_v60.h"

#ifdef __cplusplus
extern "C" {
#endif

/* The kinds of single boards (assets/sys32-catalogue.json, `board`). */
enum { SYS32_PLAIN, SYS32_4P, SYS32_ANALOG, SYS32_TRACKBALL, SYS32_V25 };

/* The timers of the board in the scheduler's list. */
enum {
    SYS32_T_VBLANK, SYS32_T_VBLANK_SCREEN_END, SYS32_T_LINE0, SYS32_T_VBLANK_STOP, SYS32_T_SPRITES, SYS32_T_IRQ0, SYS32_T_IRQ1,
    SYS32_T_V60_LINE, SYS32_T_Z80_LINE, SYS32_T_Z80_RESET, SYS32_T_STREAMS,
    SYS32_T_YM1_A, SYS32_T_YM1_B, SYS32_T_YM2_A, SYS32_T_YM2_B,
    SYS32_T_YM1_MODE, SYS32_T_YM2_MODE, SYS32_T_YM1_CHECK, SYS32_T_YM2_CHECK,
    SYS32_T_V25                                     /* and the seven after it */
};

enum { SYS32_V60_CPU, SYS32_Z80_CPU, SYS32_V25_CPU };
enum { SYS32_V60_HERTZ = 16107950, SYS32_Z80_HERTZ = 8053975, SYS32_YM_HERTZ = 8053975 };

typedef struct Sys32Inputs {
    uint8_t p1, p2, portc, service12, service34;    /* service34 without the EEPROM's output bit */
    uint8_t extra1, extra2, extra3;                 /* the 8255 of the four-player boards */
    uint8_t analog[4];                              /* the converter: wheels, pedals, guns */
    uint16_t track[6];                              /* x and y of three trackballs: positions of 12 bits, read once a frame */
} Sys32Inputs;

typedef struct Sys32Board {
    int kind;
    /* Player's own ROMs (assembled by the converter). */
    const uint8_t *maincpu, *soundcpu;
    uint32_t maincpu_bytes, soundcpu_bytes;
    const uint8_t *mcu;                             /* 64 KB, the boards with a V25 */
    int mcu_table;
    int link;                           /* the program of the cabinet link board: 0 none, 1 F1 Super Lap's, 2 Rad Rally's (sys32_board.LINKS) */

    uint16_t workram[0x8000];
    uint16_t videoram[0x10000];
    uint16_t spriteram[0x10000];
    uint16_t paletteram[0x4000];
    uint16_t mixer[0x40];
    uint8_t shared[0x2000];

    uint8_t irq_control[16];
    uint8_t sound_irq_control[4], sound_irq_input, sound_irq_vector, sound_dummy;
    uint16_t sound_bank;
    uint8_t sprite_control[8], sprite_latched[8];
    int sprite_render_count, sprite_buffer;         /* which of the two frame buffers is shown */
    uint8_t tilebank_external, display_enable;
    sega_io_5296 io;
    uint8_t comm_shared[0x800], comm_cn, comm_fg;
    uint8_t comm_linked;                /* the ring is closed */
    uint16_t comm_timer;                /* blankings before the master closes it */
    uint32_t random_seed;

    uint8_t v60_line, z80_line;                     /* the lines as the board drives them, on their way to the processors */
    uint8_t z80_reset;
    Sys32Inputs inputs;
    Sys32Extra extra;
    uint64_t frame;
    bool frame_done;

    /* Development tools: each data access of the V60 to what is not memory, when not null. */
    void (*unmapped)(uint32_t address, uint16_t data, int write);
    /* Called at the start of the blanking, before its interrupt. */
    void (*at_vblank)(void);
} Sys32Board;

extern Sys32Board sys32_board;

/* As at power-on: every memory cleared but the EEPROM. Also the second time (the cabinet switched off and on). */
void sys32_board_start(void);
void sys32_board_reset(void);
/* A function called before each V60 instruction (development tools), or null. */
void sys32_board_trace(void (*before)(void *context, uint32_t pc));
/* Runs to the start of the next vertical blanking. */
void sys32_board_frame(void);

/* The V60's memory, for the core and the native code alike. */
uint16_t sys32_read16(void *context, uint32_t address, uint16_t mask);
void sys32_write16(void *context, uint32_t address, uint16_t data, uint16_t mask);
uint16_t sys32_fetch16(void *context, uint32_t address);

/* The sound board's side (sys32_sound.c). */
void sys32_signal_v60_irq(int which);
void sys32_signal_sound_irq(int which);
void sys32_clear_sound_irq(int which);
void sys32_sound_start(void);
void sys32_sound_reset(void);
void sys32_sound_reset_line(bool asserted);

/* The 93C46, 16-bit organisation, behind the I/O chip. */
void sys32_eeprom_write(uint8_t port_d);
uint8_t sys32_eeprom_output(void);
void sys32_eeprom_get(uint8_t *out);                /* 128 bytes */
void sys32_eeprom_put(const uint8_t *in);
void sys32_eeprom_power_on(void);
void sys32_eeprom_set_empty_guns(uint8_t *image);       /* 128 bytes: Alien3's empty gun limits get set (sys32_gun_save.c) */

/* The sprite chip's work after the blanking (sys32_video.c): erase the shown frame buffer, draw the list into the hidden one. */
void sys32_video_erase_sprites(void);
void sys32_video_draw_sprites(void);

#ifdef __cplusplus
}
#endif
#endif
