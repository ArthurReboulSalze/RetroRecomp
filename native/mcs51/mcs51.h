/* An Intel 8051 / 8751 for the boards that use one as a protection or service microcontroller. Adapted from MAME's src/devices/cpu/mcs51/i8051.cpp and
 * mcs51ops.cpp (license:BSD-3-Clause, copyright-holders:Steve Ellenoff, Manuel Abadia, Couriersud; licenses/sega-arcade.md), instruction by instruction.
 *
 * An instruction does everything at its first machine cycle, then its cycles pass in the timers, as in MAME. The board calls mcs51_step and converts the machine
 * cycles (12 clocks each) to its own clock: in a callback, `cycles` is the instruction's first one.
 * Left out: the serial port (its registers are plain memory: nothing is sent or received) and the power-down modes of the CMOS parts. The microcontroller's
 * program is a file of the player's own romset: none is here. */
#ifndef MCS51_H
#define MCS51_H
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
typedef struct {
    uint8_t (*read)(void *context, uint16_t address);           /* MOVX; the 8-bit forms have port 2 in the high byte */
    void (*write)(void *context, uint16_t address, uint8_t value);
    uint8_t (*port_in)(void *context, unsigned port);           /* the pins: ff when nothing drives them */
    void (*port_out)(void *context, unsigned port, uint8_t value);
    void *context;
    void (*taken)(void *context, unsigned line);                /* /INT0 or /INT1 was taken, for a line held until then; may be NULL */
} mcs51_board;

typedef struct {
    const mcs51_board *board;
    const uint8_t *rom;                         /* 4,096 bytes, repeated above */
    uint64_t cycles, instructions;              /* machine cycles and instructions since the reset */
    uint16_t pc, last_pc, dptr, delayed;
    uint8_t ram[128], a, b, psw, sp, port[4], pcon, tcon, tmod, tl[2], th[2], scon, sbuf, ie, ip, last_op, last_bit;
    uint8_t lines;                              /* bits 0 and 1: /INT0 and /INT1 asserted */
    uint8_t active;                             /* bits 0 and 1: an interrupt of low, of high priority is being served */
    uint8_t modify;                             /* a read-modify-write instruction reads the port's latch, not its pins */
} mcs51;

void mcs51_init(mcs51 *cpu, const mcs51_board *board, const uint8_t *rom);      /* a reset comes next */
void mcs51_reset(mcs51 *cpu);                   /* the RAM and the two counts stay; the ports go to ff through port_out */
void mcs51_set_int(mcs51 *cpu, unsigned line, int asserted);                    /* /INT0 or /INT1 */
void mcs51_step(mcs51 *cpu);                    /* one instruction, after the interrupt it may take */
#define MCS51_STATE_BYTES 192u
void mcs51_state_get(const mcs51 *cpu, uint8_t *block);
int mcs51_state_set(mcs51 *cpu, const uint8_t *block);          /* 0: refused, nothing changed */
#ifdef __cplusplus
}
#endif
#endif
