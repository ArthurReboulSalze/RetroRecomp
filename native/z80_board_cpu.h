/* One Z80 of an arcade board as the board sees it (retrorecomp/z80_boards.py). MIT, Retro-Recomp.
 *
 * An instance is the pinned Z80 core (superzazu, MIT, licenses/superzazu-z80.md), the runner and the CPU's own translated steps in one
 * compilation unit, so nothing of it but its table has an external name. The board writes RR_BOARD_Z80(0) for each Z80: it declares the
 * instance's table and the functions the board must supply for it, each with the number of its CPU in its name.
 *
 * Rules, the same on the native and the interpreted path:
 * - The unit of time is the T-state of this Z80. A step is one instruction, or the acceptance of one interrupt; a request given between two
 *   steps is seen before the next instruction, as in MAME.
 * - run_until(a) then run_until(b) is run_until(b), for every a < b: registers, clock, lines and counters included. So is a run cut by
 *   end_slice when the board changes nothing in between.
 * - A board function may run other CPUs and devices. It must not re-enter the same instance (the process stops if it does). */
#ifndef RR_Z80_BOARD_CPU_H
#define RR_Z80_BOARD_CPU_H
#include <stdint.h>
#include <stdio.h>

#define RR_BOARD_Z80_STATE_BYTES 56u

typedef struct {
    void (*init)(void);                     /* once, before anything else; clock 0 */
    void (*reset)(void);                    /* registers as at power-on reset; the clock, the level of /INT and the hold stay. Boundary only. */
    unsigned (*step)(void);                 /* one step whatever the hold; the T-states used */
    uint64_t (*run_until)(uint64_t clock);  /* whole steps while now() < clock; the new now(). At or past `clock` it only compares. */
    uint64_t (*now)(void);                  /* from a board function: the clock at the START of the step in progress */
    void (*end_slice)(void);                /* from a board function: run_until returns at the end of the step; elsewhere: nothing */
    void (*wait)(unsigned t_states);        /* from a board function: added when the step ends */
    void (*set_irq)(int asserted);          /* the level of /INT; the board drops it itself */
    void (*pulse_irq)(void);                /* one request, pending until the CPU accepts it (MAME's HOLD_LINE); a second one before that is the same */
    void (*pulse_nmi)(void);                /* the edge of /NMI, pending until accepted */
    void (*hold)(int held);                 /* held in reset or off the bus: run_until only moves the clock */
    int (*halted)(void);
    /* RR_BOARD_Z80_STATE_BYTES bytes in a fixed order, the same on every system; nothing is allocated; boundary only. */
    void (*state_get)(uint8_t *block);
    int (*state_set)(const uint8_t *block); /* 0 when the block is not one of ours; nothing is changed then */
    uint16_t (*reg)(unsigned index);        /* 0 AF, 1 BC, 2 DE, 3 HL, 4 IX, 5 IY, 6 SP, 7 PC, 8 AF', 9 BC', 10 DE', 11 HL', 12 IR, 13 WZ */
    /* Instructions run as native steps and interpreted since the start of the process (an interrupt mode 0 opcode is interpreted). */
    uint64_t *native_instructions, *interpreted_instructions;
    int *force_reference;                   /* 1: every instruction is interpreted (the fresh reference) */
    int *observe;                           /* 1 (default): keep where interpreted instructions ran, for the next conversion pass */
    /* The places seen, as the members of a JSON object: "rom":[offset...],"ram":[{"address":n,"bytes":"hex"}...],"truncated":n */
    void (*report_seen)(FILE *file);
    /* The same rows: a ROM offset with no bytes, a RAM address with its four. */
    void (*each_seen)(void (*rom)(uint32_t offset), void (*ram)(uint16_t address, const uint8_t bytes[4]));
} RrBoardZ80Ops;

#define RR_BOARD_Z80(n) \
    extern const RrBoardZ80Ops rr_bz##n##_ops; \
    uint8_t rr_bz##n##_read(uint16_t address); \
    void rr_bz##n##_write(uint16_t address, uint8_t value); \
    uint8_t rr_bz##n##_port_in(uint16_t port);              /* the whole 16-bit port */ \
    void rr_bz##n##_port_out(uint16_t port, uint8_t value); \
    /* 1 and the ROM offset when the code at this address is ROM; asked at every instruction, so a bank switch needs no notice. */ \
    int rr_bz##n##_code_location(uint16_t address, uint32_t *offset); \
    /* One live byte without a side effect; `m1`: as an instruction fetch sees it. 0 when there is none. */ \
    int rr_bz##n##_code_byte(uint16_t address, int m1, uint8_t *byte); \
    uint8_t rr_bz##n##_irq_acknowledge(void);               /* the byte on the bus at the acceptance of /INT */

/* And for a CPU whose instruction fetches see another view of the ROM. */
#define RR_BOARD_Z80_OPCODES(n) RR_BOARD_Z80(n) \
    uint8_t rr_bz##n##_fetch(uint16_t address);             /* the M1 fetch of the interpreter */
#endif
