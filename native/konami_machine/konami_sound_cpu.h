/* The sound Z80 as the board drives it, and what the board gives it. The board sees these names only; the piece shared by the arcade
 * boards (z80_boards) is bound to them in one place. Clocks are Z80 T-states since the reset. MIT, Retro-Recomp. */
#ifndef RR_KONAMI_SOUND_CPU_H
#define RR_KONAMI_SOUND_CPU_H
#include <stdint.h>
void konami_z80_init(void);
void konami_z80_reset(void);
/* Whole instructions while the clock is before `clock`. From a handler of the 68000 too; never from a handler of the Z80 itself. */
void konami_z80_run_until(uint64_t clock);
uint64_t konami_z80_now(void);                  /* from a handler: the start of the instruction in progress */
void konami_z80_pulse_irq(void);                /* stays pending until the CPU accepts it */
void konami_z80_pulse_nmi(void);                /* one rising edge */
uint32_t konami_z80_pc(void);

/* Given by the board. */
uint8_t konami_z80_read(uint16_t address);
void konami_z80_write(uint16_t address, uint8_t value);
#endif
