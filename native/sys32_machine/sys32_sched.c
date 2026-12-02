/* See sys32_sched.h. Adapted from MAME's src/emu/schedule.cpp, diexec.cpp and attotime.h.
 * license: BSD-3-Clause, copyright-holders: Aaron Giles (licenses/sys32-mame.md). */
#include "sys32_sched.h"

#include "sys32_state.h"

#include <string.h>

Sys32Sched sys32_sched;
#define S sys32_sched

static const int64_t QUANTUM = SYS32_ATTO / 60;     /* MAME's longest slice without a timer */

Sys32Time sys32_time_atto(int64_t atto) { return (Sys32Time){atto / SYS32_ATTO, atto % SYS32_ATTO}; }

Sys32Time sys32_time_add(Sys32Time a, Sys32Time b) {
    a.seconds += b.seconds;
    a.atto += b.atto;
    if (a.atto >= SYS32_ATTO) { a.atto -= SYS32_ATTO; ++a.seconds; }
    return a;
}

Sys32Time sys32_time_sub(Sys32Time a, Sys32Time b) {
    a.seconds -= b.seconds;
    a.atto -= b.atto;
    if (a.atto < 0) { a.atto += SYS32_ATTO; --a.seconds; }
    return a;
}

bool sys32_time_less(Sys32Time a, Sys32Time b) { return a.seconds != b.seconds ? a.seconds < b.seconds : a.atto < b.atto; }

Sys32Time sys32_time_ticks(uint64_t ticks, uint32_t hertz) {
    int64_t each = SYS32_ATTO / hertz;
    return (Sys32Time){(int64_t)(ticks / hertz), (int64_t)(ticks % hertz) * each};
}

void sys32_sched_reset(void) {
    memset(&S, 0, sizeof(S));
    S.executing = S.firing = -1;
}

void sys32_sched_cpu(int index, uint32_t hertz, int (*run)(int), void (*end_slice)(void), int (*left)(void)) {
    Sys32Cpu *cpu = &S.cpu[index];
    int64_t atto = SYS32_ATTO / hertz;
    cpu->run = run;
    cpu->end_slice = end_slice;
    cpu->left = left;
    cpu->atto_per_clock = atto;
    cpu->shift = 0;
    while (atto >= (1LL << 31)) { ++cpu->shift; atto >>= 1; }
    cpu->divisor = (uint32_t)atto;
    if (index >= S.cpus) S.cpus = index + 1;
}

void sys32_sched_timer(int index, void (*fire)(int)) { S.timer[index].fire = fire; }

Sys32Time sys32_sched_time(void) {
    if (S.firing >= 0) return S.firing_time;
    if (S.executing >= 0) {
        Sys32Cpu *cpu = &S.cpu[S.executing];
        int64_t ran = cpu->running - cpu->left();
        return sys32_time_add(cpu->local, sys32_time_atto(ran * cpu->atto_per_clock));
    }
    return S.base;
}

static int first_timer(void) {
    int first = -1;
    for (int i = 0; i < SYS32_TIMERS; ++i) {
        const Sys32Timer *t = &S.timer[i];
        if (!t->enabled) continue;
        if (first < 0 || sys32_time_less(t->expire, S.timer[first].expire) ||
            (!sys32_time_less(S.timer[first].expire, t->expire) && t->order < S.timer[first].order)) first = i;
    }
    return first;
}

static void end_slice(void) {
    if (S.executing < 0) return;
    Sys32Cpu *cpu = &S.cpu[S.executing];
    int left = cpu->left();
    if (left > 0) {
        cpu->running -= left;       /* the time now does not move: what is left of the slice is given back */
        cpu->end_slice();
    }
}

void sys32_sched_arm(int index, Sys32Time delay, int parameter, Sys32Time period) {
    Sys32Timer *t = &S.timer[index];
    t->parameter = parameter;
    t->enabled = true;
    t->expire = sys32_time_add(sys32_sched_time(), delay);
    t->period = period;
    t->order = ++S.order;
    if (first_timer() == index) end_slice();
}

void sys32_sched_stop(int index) { S.timer[index].enabled = false; }

void sys32_sched_suspend(int cpu, bool suspended) {
    S.cpu[cpu].next_suspended = suspended;
    end_slice();
}

static void run_timers(void) {
    int first;
    while ((first = first_timer()) >= 0 && !sys32_time_less(S.base, S.timer[first].expire)) {
        Sys32Timer *t = &S.timer[first];
        uint64_t order = t->order;
        bool repeats = t->period.seconds || t->period.atto;
        S.firing = first;
        S.firing_time = t->expire;
        if (!repeats) t->enabled = false;
        t->fire(t->parameter);
        if (repeats && t->order == order) {       /* not changed by its own callback */
            t->expire = sys32_time_add(t->expire, t->period);
            t->order = ++S.order;
        }
        S.firing = -1;
    }
}

void sys32_sched_slice(void) {
    int first = first_timer();
    while (first >= 0 && sys32_time_less(S.base, S.timer[first].expire)) {
        Sys32Time target = sys32_time_add(S.base, sys32_time_atto(QUANTUM));
        if (sys32_time_less(S.timer[first].expire, target)) target = S.timer[first].expire;
        for (int i = 0; i < S.cpus; ++i) S.cpu[i].suspended = S.cpu[i].next_suspended;
        for (int i = 0; i < S.cpus; ++i) {
            Sys32Cpu *cpu = &S.cpu[i];
            if (!sys32_time_less(cpu->local, target)) continue;
            Sys32Time span = sys32_time_sub(target, cpu->local);
            int64_t delta = span.seconds * SYS32_ATTO + span.atto;
            if (delta < cpu->atto_per_clock) continue;
            int ran = cpu->running = (int)(((uint64_t)delta >> cpu->shift) / cpu->divisor);
            if (!cpu->suspended) {
                S.executing = i;
                ran = cpu->run(ran);
                S.executing = -1;
            }
            cpu->total += (uint64_t)ran;
            cpu->local = sys32_time_add(cpu->local, sys32_time_atto(ran * cpu->atto_per_clock));
            if (sys32_time_less(cpu->local, target)) target = sys32_time_less(cpu->local, S.base) ? S.base : cpu->local;
        }
        S.base = target;
        first = first_timer();
    }
    run_timers();
}

/* The functions and the clock rates are the board's: a load keeps them (the V25's rate is its own core's to give back). */
void sys32_sched_walk(Sys32StateWalk *w) {
    SYS32_STATE(w, S.base.seconds);
    SYS32_STATE(w, S.base.atto);
    SYS32_STATE(w, S.order);
    for (int i = 0; i < SYS32_CPUS; ++i) {
        Sys32Cpu *cpu = &S.cpu[i];
        int suspended = cpu->suspended, next = cpu->next_suspended;
        SYS32_STATE(w, cpu->local.seconds);
        SYS32_STATE(w, cpu->local.atto);
        SYS32_STATE(w, cpu->total);
        sys32_state_small(w, &suspended, 1);
        sys32_state_small(w, &next, 1);
        cpu->suspended = suspended;
        cpu->next_suspended = next;
    }
    for (int i = 0; i < SYS32_TIMERS; ++i) {
        Sys32Timer *t = &S.timer[i];
        int enabled = t->enabled;
        uint32_t parameter = (uint32_t)t->parameter;
        sys32_state_small(w, &enabled, 1);
        SYS32_STATE(w, parameter);
        SYS32_STATE(w, t->expire.seconds);
        SYS32_STATE(w, t->expire.atto);
        SYS32_STATE(w, t->period.seconds);
        SYS32_STATE(w, t->period.atto);
        SYS32_STATE(w, t->order);
        if (enabled && !t->fire) w->good = false;
        t->enabled = enabled;
        t->parameter = (int)parameter;
    }
}
