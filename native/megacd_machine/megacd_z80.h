/* The sound Z80 of a Mega-CD, between the engine (z80_native.c, whose patches call the first four) and the machine (Retro-Recomp's own code, MIT). */
#ifndef RR_MEGACD_Z80_H
#define RR_MEGACD_Z80_H
#include <stdint.h>
#include <stdio.h>

enum { RR_MEGACD_Z80_STATE = 56 };

void rr_megacd_z80_start(void);
void rr_megacd_z80_step(void);          /* one instruction, or the acceptance of the interrupt */
void rr_megacd_z80_irq(int raised);     /* the line of the vertical interrupt: up for one line of the screen */
void rr_megacd_z80_reset(void);
/* Since the start of the process. */
void rr_megacd_z80_counts(uint64_t *native, uint64_t *interpreted);
void rr_megacd_z80_observe(int on);
void rr_megacd_z80_each(void (*ram)(uint16_t address, const uint8_t bytes[4]));
void rr_megacd_z80_seen(FILE *file);    /* the members of a JSON object (z80_board_cpu.h) */
void rr_megacd_z80_state(uint8_t block[RR_MEGACD_Z80_STATE]);
int rr_megacd_z80_state_set(const uint8_t block[RR_MEGACD_Z80_STATE]);      /* 0: not such a block, nothing changed */
uint16_t rr_megacd_z80_pc(void);
#endif
