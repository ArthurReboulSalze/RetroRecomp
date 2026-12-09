/* One 68000 of a board as the board and the scheduler see it (retrorecomp/m68000_boards.py). MIT, Retro-Recomp.
 *
 * An instance is the pinned Musashi, the native runner and the CPU's own translated steps, compiled once per CPU under names of its own
 * (rr_bd0_..., rr_bd1_...). The board writes RR_BOARD_CPU(0) for each CPU: it declares the instance's table and the functions the board
 * must supply for it. Every function of the board is called with the number of its CPU in its name: a nested call cannot mistake the CPU. */
#ifndef RR_M68000_BOARD_INSTANCE_H
#define RR_M68000_BOARD_INSTANCE_H
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif

/* Where the code at a PC is (code_location). `bytes`: the code as the CPU executes it, big-endian words, contiguous for `available` bytes; or NULL when
 * the board cannot show it so (a chip on 8 bits): the guards then ask live_word. */
typedef struct {
    uint32_t region,offset;                 /* the number of the region and the physical offset in it, whatever address it is seen at */
    unsigned available;                     /* bytes of the region from this offset */
    const uint8_t *bytes;
} RrBoardCode;

typedef struct {
    void (*init)(void);                     /* once, before anything else */
    /* The reset sequence: reads the stack pointer and the PC through the bus. At an instruction boundary only, never from a handler. */
    void (*reset)(void);
    /* Start instructions while fewer than `budget` clocks are used (budget > 0); the clocks used, more than 0. One of these ends it earlier:
     * an interrupt entered at its start (no instruction is then run), STOP, an interrupt the last instruction unmasked, give_back(). A CPU that sleeps
     * in a STOP uses the whole budget and does nothing; the scheduler never asks it. */
    int (*run)(int budget);
    /* From a handler the instance called: the clocks used when the instruction in progress started. The same on both paths. */
    int (*elapsed)(void);
    void (*wait)(int clocks);               /* from a handler: bus wait, charged when the instruction in progress ends (not during a reset sequence) */
    void (*give_back)(void);                /* from a handler: the run ends with the instruction in progress */
    void (*set_level)(unsigned level);      /* the highest asserted interrupt line, 0 to 7; kept until the next call. Boundary only. */
    int (*interrupt_pending)(void);         /* the next run would enter an interrupt */
    int (*stopped)(void);                   /* a STOP waits for an interrupt */
    /* What decides the next instructions, as fields in a fixed byte order: the same bytes on every system and on both paths. Valid at a boundary,
     * no allocation. The load checks the whole block first: 0, refused, and nothing changed. */
    unsigned (*state_bytes)(void);
    void (*state_get)(uint8_t *block);
    int (*state_set)(const uint8_t *block);
    uint32_t (*reg)(unsigned index);        /* 0-7 D0-D7, 8-15 A0-A7, 16 USP, 17 SSP, 18 SR, 19 PC */
    void (*set_reg)(unsigned index, uint32_t value);
    /* Instructions run as native steps and interpreted since the start of the process, never added to another CPU's. */
    uint64_t *native_instructions, *interpreted_instructions;
    int *force_reference;                   /* 1: every instruction is interpreted (the fresh reference) */
    /* From a read handler of an operand: the address after the words the instruction has read so far (24 bits), as Musashi's PC, the same on both paths.
     * NULL unless the CPU is declared with next_pc. Not for the writes and vector reads of an exception. */
    uint32_t (*next_pc)(void);
} RrBoardCpuOps;

#define RR_BOARD_CPU(n) \
    extern const RrBoardCpuOps rr_bd##n##_ops; \
    /* Data accesses, each passed whole: a word is never two bytes, a long is two words in the 68000's own order, MOVEP is bytes. The same accesses \
     * in the same order on both paths, the reads CLR, Scc and MOVEM make included. A handler may run other machines, never this instance. */ \
    uint8_t rr_bd##n##_bus_read8(uint32_t address); \
    uint16_t rr_bd##n##_bus_read16(uint32_t address); \
    void rr_bd##n##_bus_write8(uint32_t address, uint8_t value); \
    void rr_bd##n##_bus_write16(uint32_t address, uint16_t value); \
    /* Where the code at this PC is, asked at every instruction: nothing is remembered, so a bank, a mapper or a decryption state may change in any \
     * handler. 0 when it is nowhere the steps know. A swept region may only be answered while the CPU would execute exactly its image. */ \
    int rr_bd##n##_code_location(uint32_t address, RrBoardCode *code); \
    /* One word as the CPU would execute it, without a side effect; 0 when there is none. */ \
    int rr_bd##n##_live_word(uint32_t address, uint16_t *word); \
    /* The vector of an interrupt: RR_BOARD_AUTOVECTOR or a vector number. The line stays asserted until the board changes it. An interrupt is always \
     * entered in a run of its own, at a boundary: elapsed() is 0 here. wait() is allowed. */ \
    int rr_bd##n##_int_ack(int level); \
    void rr_bd##n##_reset_instruction(void);                /* the RESET pin: an empty function when nothing is wired to it */ \
    void rr_bd##n##_note_interpreted(uint32_t pc);

/* And for an encrypted CPU. */
#define RR_BOARD_CPU_ENCRYPTED(n) RR_BOARD_CPU(n) \
    uint16_t rr_bd##n##_fetch16(uint32_t address);          /* opcode, extension and immediate words, and the two vectors of a reset */ \
    uint8_t rr_bd##n##_fetch_relative8(uint32_t address);   /* PC-relative operands */ \
    uint16_t rr_bd##n##_fetch_relative16(uint32_t address); \
    void rr_bd##n##_state_compare(unsigned value, unsigned reg);     /* CMPI.L #value,D<reg>, before its flags */ \
    void rr_bd##n##_state_rte(void);                        /* RTE in supervisor mode, before its frame is read */ \
    void rr_bd##n##_state_reset(void);                      /* the reset sequence, before its vectors are read */

#define RR_BOARD_AUTOVECTOR (-1)            /* M68K_INT_ACK_AUTOVECTOR; a vector above 255 is taken as a spurious interrupt */
#ifdef __cplusplus
}
#endif
#endif
