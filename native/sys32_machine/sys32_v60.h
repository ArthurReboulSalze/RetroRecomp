/* The NEC V60 of the Sega System 32: MAME's core, staged from its pinned sources by retrorecomp/sys32_mame.py and compiled behind a
 * stand-in for emu.h. It is the reference of every conversion and the counted fallback of a game. Original RetroRecomp code: MIT; the
 * core keeps MAME's BSD-3-Clause terms. */
#ifndef SYS32_V60_H
#define SYS32_V60_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* The clocks of an instruction: MAME's average, the same for every instruction. There is no public table of the V60's. A change of it
 * moves every route and state: it is a revision of its own. */
enum { SYS32_V60_CLOCK_REVISION = 1, SYS32_V60_CLOCKS = 8 };

typedef struct Sys32V60Bus {
    void *context;
    /* 16-bit cycles at an even address; `mask` names the byte lanes. The address has 32 bits: the board masks it. */
    uint16_t (*read16)(void *context, uint32_t address, uint16_t mask);
    void (*write16)(void *context, uint32_t address, uint16_t data, uint16_t mask);
    uint16_t (*fetch16)(void *context, uint32_t address);
    uint16_t (*io_read16)(void *context, uint32_t address, uint16_t mask);
    void (*io_write16)(void *context, uint32_t address, uint16_t data, uint16_t mask);
    uint8_t (*irq_acknowledge)(void *context);
    /* Called before each instruction when not null (traces and the census of the development tools). */
    void (*before_instruction)(void *context, uint32_t pc);
} Sys32V60Bus;

/* The registers in the order of MAME's m_reg: R0-R28, AP, FP, SP, PC, PSW, then the privileged registers. */
enum { SYS32_V60_REGISTERS = 68, SYS32_V60_SP = 31, SYS32_V60_PC = 32, SYS32_V60_PSW = 33 };

typedef struct Sys32V60State {
    uint32_t reg[SYS32_V60_REGISTERS];      /* PSW holds the flags too */
    uint8_t irq_line, nmi_line;
} Sys32V60State;

typedef struct Sys32V60Flags { uint8_t CY, OV, S, Z; } Sys32V60Flags;
/* The registers as the core and the native steps work on them; the flags live apart from the PSW. */
typedef struct Sys32V60Live {
    uint32_t reg[SYS32_V60_REGISTERS];
    Sys32V60Flags flags;
} Sys32V60Live;
extern Sys32V60Live sys32_v60_live;

/* The native steps of a game (retrorecomp/sys32_codegen.py): a page of 64 KiB of the program ROM has a table of step numbers by byte
 * position, or none; number 0 is « no step ». */
typedef void (*Sys32V60Step)(const uint8_t *code);
typedef struct Sys32V60Native {
    const Sys32V60Step *steps;
    const uint16_t *const *pages;
    uint32_t rom_bytes;
} Sys32V60Native;
/* Gives the steps of the game and its program ROM, or null to run everything on the core. Every instruction is counted on one side. */
void sys32_v60_native(const Sys32V60Native *native, const uint8_t *rom);
typedef struct Sys32V60Counts { uint64_t native, interpreted; } Sys32V60Counts;
extern Sys32V60Counts sys32_v60_counts;
/* Called with the PC of each interpreted instruction when not null. */
extern void (*sys32_v60_note_interpreted)(uint32_t pc);

void sys32_v60_start(const Sys32V60Bus *bus);
void sys32_v60_reset(void);
/* Runs for `cycles`; the returned count can be a few clocks more, or fewer when the slice was ended early. */
int sys32_v60_run(int cycles);
/* Ends the running slice after the current instruction and gives back the clocks that were not used. */
void sys32_v60_end_slice(void);
/* The clocks left of the running slice (negative when the last instruction ran past its end). */
int sys32_v60_left(void);
void sys32_v60_set_irq(int asserted);
void sys32_v60_get(Sys32V60State *state);
void sys32_v60_set(const Sys32V60State *state);
uint32_t sys32_v60_register(int index);
uint32_t sys32_v60_psw(void);

/* The program's answer to what the core cannot run; it does not return. A program that goes on (a player) throws Sys32V60Stop: the processor is
 * held from then on, the board keeps its time, and sys32_v60_stop_reason says why. */
#ifdef __cplusplus
[[noreturn]]
#else
_Noreturn
#endif
void sys32_v60_stopped(const char *reason);
const char *sys32_v60_stop_reason(void);                   /* null while it runs */

#ifdef __cplusplus
}
struct Sys32V60Stop { const char *reason; };
#endif
#endif
