/* What some sets add to the System 32 board: the converter of the wheels, pedals and guns (MSM6253), the counters of the trackballs
 * (uPD4701A), and what the FD1149 protection modules do. Adapted from MAME's src/mame/sega/segas32.cpp and segas32_m.cpp, msm6253.cpp and
 * upd4701.cpp (licenses/sys32-mame.md).
 *
 * The program inside an FD1149 was never read out: MAME gives the effects each game needs, and so does this file. « Simulated after MAME »,
 * never a model of the module. */
#ifndef SYS32_EXTRA_H
#define SYS32_EXTRA_H

#include <stdbool.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* The modules, by the sets that have them (retrorecomp/sys32_board.py, MODULES: the same numbers). */
enum {
    SYS32_NO_MODULE, SYS32_SONIC, SYS32_BURNING_RIVAL, SYS32_DARK_EDGE, SYS32_DRAGON_BALL, SYS32_F1_SUPER_LAP, SYS32_J_LEAGUE
};

typedef struct Sys32Extra {
    int module;
    /* A module watches a few bytes of the work RAM, at their own address only (not at its mirrors). */
    uint32_t watched, watched_bytes;
    uint8_t adc_shift;
    uint16_t counter[6], counter_start[6];          /* x and y of three trackballs, 12 bits, as they were at the last frame */
} Sys32Extra;

void sys32_extra_start(void);
/* The module's part of a vertical blanking, after the interrupt; and the trackballs' motion of the frame. */
void sys32_extra_vblank(void);
void sys32_extra_frame(void);

/* Addresses C00000-CFFFFF above the I/O chip, and A00000-AFFFFF: false where nothing answers. */
bool sys32_extra_read(uint32_t address, uint16_t mask, uint16_t *value);
bool sys32_extra_write(uint32_t address, uint16_t data, uint16_t mask);
/* The watched words of the work RAM. */
uint16_t sys32_extra_ram_read(uint32_t address, uint16_t mask);
void sys32_extra_ram_write(uint32_t address, uint16_t data, uint16_t mask);

#ifdef __cplusplus
}
#endif
#endif
