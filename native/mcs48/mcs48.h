/* An Intel 8048 (1 KiB of program, 64 bytes of RAM), as the NEC uPD7751 speech part is one, with the 8243 port expander beside it. Adapted from MAME's
 * src/devices/cpu/mcs48/mcs48.cpp (license:BSD-3-Clause, copyright-holders:Dan Boris, Mirko Buffoni, Aaron Giles, Couriersud) and src/devices/machine/i8243.cpp (license:BSD-3-Clause,
 * copyright-holders:Aaron Giles); licenses/sega-arcade.md.
 *
 * An instruction charges its machine cycles (15 clocks each) first, then acts. The board calls mcs48_step and converts. Left out: the external data space, the T0 clock
 * output and the external program. The controller's program is a file of the player's own romset: none is here. */
#ifndef MCS48_H
#define MCS48_H
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
typedef struct {
    uint8_t (*bus)(void *context);                              /* INS A,BUS */
    uint8_t (*test1)(void *context);                            /* the T1 pin */
    uint8_t (*port2)(void *context);                            /* the pins of port 2; their low four bits come from the expander and are added here */
    void (*port1_out)(void *context, uint8_t value);
    void (*expander_out)(void *context, unsigned port, uint8_t value);          /* port 0 to 3: the 8243's P4 to P7, four bits */
    void *context;
} mcs48_board;

typedef struct {
    const mcs48_board *board;
    const uint8_t *rom;                         /* 1,024 bytes, repeated above */
    uint64_t cycles, instructions;
    uint16_t pc, last_pc, bank;
    uint8_t ram[64], a, psw, f1, p1, p2, timer, prescaler, history;
    uint8_t irq, polled, serving, overflow, timer_flag, timer_irq, external_irq, counting;       /* counting: 1 timer, 2 counter */
    uint8_t latch, expander[4], expander_operation, expander_answer;
    uint8_t held;                               /* /RESET asserted: nothing runs, and the cycles pass */
} mcs48;

void mcs48_init(mcs48 *cpu, const mcs48_board *board, const uint8_t *rom);      /* and a reset */
void mcs48_set_reset(mcs48 *cpu, int held);     /* the reset happens when it is asserted */
void mcs48_set_irq(mcs48 *cpu, int asserted);
void mcs48_step(mcs48 *cpu);                    /* one instruction; nothing while held */
#define MCS48_STATE_BYTES 128u
void mcs48_state_get(const mcs48 *cpu, uint8_t *block);
int mcs48_state_set(mcs48 *cpu, const uint8_t *block);          /* 0: refused, nothing changed */
#ifdef __cplusplus
}
#endif
#endif
