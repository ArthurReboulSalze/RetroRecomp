/* The protection board of Golden Axe: The Revenge of Death Adder and Arabian Fight: a NEC V25 at 10 MHz that runs an encrypted program of its
 * own, and the dual-port RAM between it and the V60. The V25 is MAME's core, staged from its pinned sources (retrorecomp/sys32_mame.py): a
 * device that is EMULATED, counted apart from the V60 and the Z80, never called native. Original RetroRecomp code: MIT. */
#ifndef SYS32_V25_H
#define SYS32_V25_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

enum { SYS32_V25_HERTZ = 10000000, SYS32_V25_TIMERS = 8 };
enum { SYS32_V25_GOLDEN_AXE, SYS32_V25_ARABIAN_FIGHT };     /* the two opcode tables */

/* `rom`: the 64 KB of the player's own chip in the order the V25 reads them (sys32_board.v25_program). At each power-on. */
void sys32_v25_start(const uint8_t *rom, int table);
void sys32_v25_reset(void);
int sys32_v25_run(int cycles);
void sys32_v25_end_slice(void);
int sys32_v25_left(void);
void sys32_v25_fire(int timer, int parameter);
/* The V60's side of the 2 KB dual-port RAM. */
uint8_t sys32_v25_shared_read(uint32_t offset);
void sys32_v25_shared_write(uint32_t offset, uint8_t data);

extern uint64_t sys32_v25_instructions;

/* What the core asks of the board (mame_v25/emu.h). */
uint8_t sys32_v25_read(uint32_t address);
void sys32_v25_write(uint32_t address, uint8_t data);
uint64_t sys32_v25_now(void);                                                       /* clocks of 10 MHz since the start */
void sys32_v25_arm(int timer, int64_t clocks, int64_t period, int parameter);       /* negative: stopped; period 0: once */
void sys32_v25_clock_changed(int clocks_per_cycle);

#ifdef __cplusplus
}
#endif
#endif
