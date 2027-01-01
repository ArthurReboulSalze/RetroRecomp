/* The console's clock inside translated code, for the games of PSXRecomp. Given to the compiler before each file of translated code (the game's, its
 * overlays', the BIOS's: retrorecomp/psxr_conversion.py), never to the engine's own files. Original RetroRecomp code: MIT. The engine's clock itself is not
 * here: its psx_cyc.h is read from the engine when a game is built, once as it is and once more under other names, with one line of ours in the second.
 *
 * The engine asks at every charge who is to have it: a scaled clock, a replay, a debugger that goes one cycle at a time, a device at work, a sum
 * local to one function, a sum held back until the end of the block. In a translated function the last is always the answer. It holds the sum
 * back from its first line to its last (`psx_cyc_bb_defer_begin`), and our games have none of the others. So the charge is an addition there: that is the line.
 *
 * A function shows that it holds the sum back by the variable the engine's translator declares beside that call, `_psx_cyc_bb_guard`. Where there is
 * none, the constant below is found instead and the engine's own way is taken: nothing is assumed of a function.
 *
 * The builds of a conversion's checks ask every question again at every charge and stop at an answer that is not the one above. Built with
 * RR_REFERENCE, nothing of this is there. */
#ifndef PSXR_TRANSLATED_H
#define PSXR_TRANSLATED_H
#include "psx_runtime.h"
#include "psx_cyc.h"
#include "execution_counts.h"
#include <stdatomic.h>

/* A BREAK that is not the compiler's check of a division (psxr_conversion.keep_own_breaks puts this where the engine's translator writes a comment). The game's own
 * handler answers it (psxr_break.h) and the function goes on. Where it cannot: the builds of the checks stop there and say it, as the engine's interpreter does without a
 * handler, and the conversion refuses the game; a finished game counts it (psxr_main.c) and goes where the handler went, or on when there was none. */
int rr_answer_break(CPUState *cpu, uint32_t pc);        /* 1: answered */
#ifdef RR_CLOCK_CHECKED
void psx_break(CPUState *cpu, uint32_t code, uint32_t pc);
#define RR_OWN_BREAK(code, pc) do { if (rr_answer_break(cpu, pc) != 1) psx_break(cpu, code, pc); } while (0)
#else
int rr_own_break(CPUState *cpu, uint32_t code, uint32_t pc) __attribute__((noinline));
#define RR_OWN_BREAK(code, pc) do { if (rr_own_break(cpu, code, pc)) return; } while (0)
#endif

#if !defined(RR_REFERENCE) && defined(PSX_ENABLE_BLOCK_CYCLES) && !defined(PSX_OVERLAY_DLL_BUILD) && !defined(PSX_COSIM) && !(defined(PSX_NATIVE_CPU_SPANS) && PSX_NATIVE_CPU_SPANS)
#define RR_INLINE static inline __attribute__((always_inline, unused))
enum { _psx_cyc_bb_guard = 0 };

#ifdef RR_CLOCK_CHECKED
#include <stdio.h>
#include <stdlib.h>
RR_INLINE void rr_clock_charge(uint32_t cycles) {
    if (PSX_GCS_ACTIVE() || g_ls_replay_active || g_event_step_conservative || psx_in_device_service || g_psx_cyc_local_acc || g_psx_cyc_bb_defer <= 0) {
        fprintf(stderr, "Retro-Recomp: translated code charged a clock that is not held back (scale %u, replay %d, step %d, device %d, local %d, held %d)\n",
                g_psx_gcs_recip_q16, g_ls_replay_active, g_event_step_conservative, psx_in_device_service, g_psx_cyc_local_acc != NULL, g_psx_cyc_bb_defer);
        fflush(stderr);
        abort();
    }
    g_psx_cyc_batch += cycles;
}
#else
RR_INLINE void rr_clock_charge(uint32_t cycles) { g_psx_cyc_batch += cycles; }
#endif

/* The engine's file again (its guard is taken off): what counts there is given a name of its own, and its charge is the one above
 * (psxr_engine.FIXES puts `RR_HELD_CHARGE` in it). What a file of translated code has already been given keeps its name and its way. */
#define PSX_CYC_BATCH_SOFT rr_held_soft
#define psx_cyc_bb_defer_begin rr_held_defer_begin
#define psx_cyc_bb_defer_end rr_held_defer_end
#define psx_cyc_bb_defer_flush rr_held_defer_flush
#define psx_cyc_bb_defer_cleanup rr_held_defer_cleanup
#define psx_cyc_local_begin rr_held_local_begin
#define psx_cyc_local_end rr_held_local_end
#define psx_cyc_local_cleanup rr_held_local_cleanup
#define psx_cyc_charge rr_held_charge
#define psx_cyc_base rr_held_base
#define psx_cyc_deps rr_held_deps
#define psx_cyc_lds rr_held_lds
#define psx_cyc_step rr_held_step
#define psx_cyc_load_word rr_held_load_word
#define psx_cyc_load_half rr_held_load_half
#define RR_HELD_CHARGE rr_clock_charge
#define inline __inline__ __attribute__((always_inline, unused))
#undef PSX_CYC_H
#include "psx_cyc.h"
#ifndef RR_HELD_CHARGED
#error "psx_cyc.h is not the engine's with our line in it (psxr_engine.FIXES)"
#endif
#undef inline
#undef PSX_CYC_BATCH_SOFT
#undef psx_cyc_bb_defer_begin
#undef psx_cyc_bb_defer_end
#undef psx_cyc_bb_defer_flush
#undef psx_cyc_bb_defer_cleanup
#undef psx_cyc_local_begin
#undef psx_cyc_local_end
#undef psx_cyc_local_cleanup
#undef psx_cyc_charge
#undef psx_cyc_base
#undef psx_cyc_deps
#undef psx_cyc_lds
#undef psx_cyc_step
#undef psx_cyc_load_word
#undef psx_cyc_load_half
#undef RR_HELD_CHARGE
/* One of each in a file: written out at every load, they make the game half as large again. */
static __attribute__((noinline, unused)) uint32_t rr_load_word(CPUState *cpu, uint32_t addr, uint32_t rt, uint32_t registers) { return rr_held_load_word(cpu, addr, rt, registers); }
static __attribute__((noinline, unused)) uint16_t rr_load_half(CPUState *cpu, uint32_t addr, uint32_t rt, uint32_t registers) { return rr_held_load_half(cpu, addr, rt, registers); }
#define psx_cyc_step(cpu, registers) (_psx_cyc_bb_guard ? rr_held_step((cpu), (registers)) : psx_cyc_step((cpu), (registers)))
#define psx_cyc_load_word(cpu, addr, rt, registers) (_psx_cyc_bb_guard ? rr_load_word((cpu), (addr), (rt), (registers)) : psx_cyc_load_word((cpu), (addr), (rt), (registers)))
#define psx_cyc_load_half(cpu, addr, rt, registers) (_psx_cyc_bb_guard ? rr_load_half((cpu), (addr), (rt), (registers)) : psx_cyc_load_half((cpu), (addr), (rt), (registers)))

#if defined(PSX_PGXP) && PSX_PGXP
/* PGXP switched off is asked about before the call, not inside it: the engine's functions begin with that question and do nothing else then.
 * `psx_pgxp_plain_enabled` is the answer it shows to translated code, written with its own (pgxp.cpp, recompute_active). */
#include "psxr_precision.h"      /* and what is to be done is asked there too, before the engine's function */
#undef PGXP_LOAD
#undef PGXP_STORE
#undef PGXP_ALU
#undef PGXP_MULDIV
#undef PGXP_COP2
#define RR_PGXP(call) do { if (__builtin_expect(psx_pgxp_plain_enabled, 0)) call; } while (0)
#define PGXP_LOAD(instr, addr, val) RR_PGXP(rr_pgxp_load(cpu, (instr), (addr), (val)))
#define PGXP_STORE(instr, addr, val) RR_PGXP(rr_pgxp_store(cpu, (instr), (addr), (val)))
#define PGXP_ALU(instr, res, s1, s2) RR_PGXP(rr_pgxp_alu(cpu, (instr), (res), (s1), (s2)))
#define PGXP_MULDIV(instr, hi, lo, s1, s2) RR_PGXP(rr_pgxp_muldiv(cpu, (instr), (hi), (lo), (s1), (s2)))
#define PGXP_COP2(instr, val, addr) RR_PGXP(rr_pgxp_cop2(cpu, (instr), (val), (addr)))
#endif

/* The instruction cache: a fetch that finds its line costs nothing, and is asked about here; the rest is the engine's. */
#define psx_icache_fetch(cpu, addr) psx_icache_fetch_interp((cpu), (addr))

/* The count of the instructions that ran translated. The game's own thread alone adds to it, so it needs no locked addition; the engine adds it to its
 * own when it is asked (execution_counts.c, psxr_engine.FIXES). */
extern _Atomic(uint64_t) rr_native_instructions;
RR_INLINE void rr_native_count(uint32_t count) {
    atomic_store_explicit(&rr_native_instructions, atomic_load_explicit(&rr_native_instructions, memory_order_relaxed) + count, memory_order_relaxed);
}
#define psx_native_instruction_count_add rr_native_count
#endif
#endif
