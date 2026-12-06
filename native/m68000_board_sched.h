/* The scheduler of a board's MC68000 instances: one to four CPUs on one clock. MIT, Retro-Recomp.
 *
 * The order rule: a CPU starts an instruction at clock c only if c is before the target and, for every other awake CPU, c is before that
 * CPU's clock, or equal to it and the CPU goes first in the tie order. An instruction is atomic. The result does not depend on how the
 * runs are cut.
 *
 * Lines: the board changes the interrupt level, the reset and the halt of a CPU from a handler of any CPU or between two calls. The change
 * reaches a CPU at an instruction boundary: at once when it is not the one running, at the end of its instruction when it is. A CPU that is
 * halted, held in reset, or stopped with no interrupt to take sleeps: it runs nothing and wakes at the clock of the change, never earlier.
 * A line set to the value it has is free. A board with another processor on another clock converts outside, and may call rr_sched_run_until as often
 * as it needs: the result, the instruction counts included, is the one of a single call to the last target (slicing invariance). */
#ifndef RR_M68000_BOARD_SCHED_H
#define RR_M68000_BOARD_SCHED_H
#include <stddef.h>
#include "m68000_board_instance.h"
#define RR_SCHED_CPUS 4
#ifdef __cplusplus
extern "C" {
#endif
typedef struct {
    const RrBoardCpuOps *cpu[RR_SCHED_CPUS];
    int count,running;                      /* running: the CPU whose instruction is in progress, -1 between runs */
    uint8_t rank[RR_SCHED_CPUS];            /* the lowest goes first at the same clock */
    uint64_t clock[RR_SCHED_CPUS],now;
    uint8_t level[RR_SCHED_CPUS],halted[RR_SCHED_CPUS],held[RR_SCHED_CPUS];
    /* Board parameter, 0 by default. MAME's microcoded 68000 samples its lines some clocks before the end of an instruction: a
     * level raised between two runs, less than this before the CPU's boundary, is seen one instruction later (`late`). 4 is what the CPS-1 uses; on the
     * Konami boards 3 fits MAME's traces better (measured by that machine, odd distances included). A constant is an approximation: an 8-clock Bcc not
     * taken or a SUBQ to an address register samples earlier than most instructions. */
    unsigned sample_lead;
    uint8_t late[RR_SCHED_CPUS];
    /* Changes a CPU made to itself, applied at its boundary: the wanted level, halt and reset line, and whether the reset was asserted. */
    uint8_t own_change,own_level,own_halt,own_held,own_reset;
} RrBoardSched;

/* `order`: the CPUs from the one that goes first; NULL for 0, 1, 2... Every CPU is initialised and held in reset. */
void rr_sched_init(RrBoardSched *s,const RrBoardCpuOps *const *cpus,int count,const int *order);
/* Run until no awake CPU can start an instruction before `target`. The clocks of the CPUs end at or past it, each by its own overshoot. */
/* Never from a handler (the process stops with a message). */
void rr_sched_run_until(RrBoardSched *s,uint64_t target);
/* The clock of what is happening: the start of the instruction in progress, or the last target. */
uint64_t rr_sched_now(const RrBoardSched *s);
void rr_sched_set_level(RrBoardSched *s,int cpu,unsigned level);
void rr_sched_set_halt(RrBoardSched *s,int cpu,int halted);
/* The reset sequence runs when the line is released. Its first instruction starts 40 clocks later; MAME's starts after 34, so a board that compares itself
 * with MAME on the E clock moves the release. */
void rr_sched_set_reset(RrBoardSched *s,int cpu,int held);
void rr_sched_pulse_reset(RrBoardSched *s,int cpu);
/* A CPU that is not the one running starts nothing before `clock`, whatever wakes it: another device has its bus or its reset line until then. Never earlier than its own clock. */
void rr_sched_hold_until(RrBoardSched *s,int cpu,uint64_t clock);
/* From int_ack, for a board whose autovectors end on the E clock (the 68000 clock divided by 10 from power-on, as MAME's 68000 and the CPS-1 model it):
 * charges the wait to the interrupt entry. */
void rr_sched_autovector_wait(RrBoardSched *s,int cpu);
/* Quick states, snapshots and digests: fields in a fixed byte order, no allocation. Between two runs only: from a handler the save stops the process with a
 * message and the load is refused. */
size_t rr_sched_state_bytes(const RrBoardSched *s);
void rr_sched_state_save(const RrBoardSched *s,uint8_t *out);
int rr_sched_state_load(RrBoardSched *s,const uint8_t *in,size_t size);     /* 0: refused, nothing changed */
#ifdef __cplusplus
}
#endif
#endif
