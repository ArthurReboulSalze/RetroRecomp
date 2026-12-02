/* The order in which the processors and the timers of the System 32 board run: MAME's scheduler (src/emu/schedule.cpp and diexec.cpp,
 * BSD-3-Clause, copyright-holders: Aaron Giles; licenses/sys32-mame.md), cut down to a fixed list of timers and processors. A frame that
 * is compared with MAME needs its rules, not an approximation: the processors run one after the other up to the next timer, each keeps the
 * clocks it ran past the end, and a timer that becomes the next one ends the running slice after the current instruction. */
#ifndef SYS32_SCHED_H
#define SYS32_SCHED_H

#include <stdbool.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define SYS32_ATTO 1000000000000000000LL

typedef struct Sys32Time {
    int64_t seconds;
    int64_t atto;
} Sys32Time;

enum { SYS32_TIMERS = 32, SYS32_CPUS = 3 };

typedef struct Sys32Cpu {
    int (*run)(int cycles);         /* returns the clocks that ran */
    void (*end_slice)(void);
    int (*left)(void);              /* clocks left of the running slice */
    int64_t atto_per_clock;
    uint32_t divisor, shift;        /* MAME's quick division of a time by atto_per_clock */
    Sys32Time local;
    int running;                    /* the clocks asked of the current slice */
    bool suspended, next_suspended; /* held in reset */
    uint64_t total;
} Sys32Cpu;

typedef struct Sys32Timer {
    void (*fire)(int parameter);
    int parameter;
    bool enabled;
    Sys32Time expire, period;
    uint64_t order;                 /* equal times fire in the order they were set */
} Sys32Timer;

typedef struct Sys32Sched {
    Sys32Time base;
    Sys32Cpu cpu[SYS32_CPUS];
    int cpus;
    int executing;                  /* the running processor, or -1 */
    Sys32Timer timer[SYS32_TIMERS];
    int firing;                     /* the timer whose callback runs, or -1 */
    Sys32Time firing_time;
    uint64_t order;
} Sys32Sched;

extern Sys32Sched sys32_sched;

void sys32_sched_reset(void);
void sys32_sched_cpu(int index, uint32_t hertz, int (*run)(int), void (*end_slice)(void), int (*left)(void));
void sys32_sched_timer(int index, void (*fire)(int));
/* Time now: of the timer that fires, of the running processor, or of the board. */
Sys32Time sys32_sched_time(void);
/* (Re)arms a timer `delay` from now. A period makes it repeat. */
void sys32_sched_arm(int index, Sys32Time delay, int parameter, Sys32Time period);
void sys32_sched_stop(int index);
void sys32_sched_suspend(int cpu, bool suspended);
/* Runs the processors to the next timer, then every timer that is due. */
void sys32_sched_slice(void);

Sys32Time sys32_time_add(Sys32Time a, Sys32Time b);
Sys32Time sys32_time_sub(Sys32Time a, Sys32Time b);
bool sys32_time_less(Sys32Time a, Sys32Time b);
Sys32Time sys32_time_ticks(uint64_t ticks, uint32_t hertz);
Sys32Time sys32_time_atto(int64_t atto);

#ifdef __cplusplus
}
#endif
#endif
