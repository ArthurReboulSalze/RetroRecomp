/* The console's clock inside translated code, for the games of PSXRecomp. Given to the compiler before each file of translated code (the game's, its
 * overlays', the BIOS's: retrorecomp/psxr_conversion.py), never to the engine's own files. It follows the engine's psx_cyc.h, so it is under the
 * engine's terms (licenses/psxrecomp.md).
 *
 * The engine asks at every charge who is to have it: a scaled clock, a replay, a debugger that goes one cycle at a time, a device at work, a sum
 * local to one function, a sum held back until the end of the block. In a translated function the last is always the answer. It holds the sum
 * back from its first line to its last (`psx_cyc_bb_defer_begin`), and our games have none of the others. So the charge is an addition there.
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

RR_INLINE void rr_clock_base(CPUState *cpu) {
    const uint8_t which = cpu->read_absorb_which;
    if (cpu->read_absorb[which]) --cpu->read_absorb[which];
    else rr_clock_charge(1u);
}
RR_INLINE void rr_clock_step(CPUState *cpu, uint32_t registers) {
    rr_clock_base(cpu);
    psx_cyc_deps(cpu, registers);
    psx_cyc_lds(cpu);
}
/* The five cycles of a load from the main memory, in the engine's order. */
RR_INLINE void rr_clock_load(CPUState *cpu, uint32_t rt, uint32_t registers) {
    if (g_psx_load_delay < 0) (void)psx_load_delay_enabled();
    if (!g_psx_load_delay) return;
    rr_clock_base(cpu);
    psx_cyc_deps(cpu, registers);
    if (cpu->ld_which_t == rt) cpu->ld_which_t = 0u;
    psx_cyc_lds(cpu);
    cpu->read_absorb[cpu->read_absorb_which] = 0u;
    cpu->read_absorb_which = 0u;
    cpu->ld_absorb = 5u;
    rr_clock_charge(((cpu->read_fudge >> 4) & 2u) + 5u);
    cpu->ld_which_t = (uint8_t)rt;
}
/* One of each in a file: written out at every load, they make the game half as large again. */
static __attribute__((noinline, unused)) uint32_t rr_load_word(CPUState *cpu, uint32_t addr, uint32_t rt, uint32_t registers) {
    if (addr >= 0xC0000000u || g_ls_mode != 0 || g_ds_recording || !PSX_CYC_NOT_READ_WATCHED || (addr & 0x1F800003u))
        return psx_cyc_load_word_slow(cpu, addr, rt, registers);
    rr_clock_load(cpu, rt, registers);
    PSX_HR_RUNTIME_FAST_LOAD(2);
    uint32_t value;
    memcpy(&value, g_psx_ram + (addr & 0x1FFFFFFFu & g_psx_ram_mask), sizeof value);
    return value;
}
static __attribute__((noinline, unused)) uint16_t rr_load_half(CPUState *cpu, uint32_t addr, uint32_t rt, uint32_t registers) {
    if (addr >= 0xC0000000u || g_ls_mode != 0 || g_ds_recording || !PSX_CYC_NOT_READ_WATCHED || (addr & 0x1F800001u))
        return psx_cyc_load_half_slow(cpu, addr, rt, registers);
    rr_clock_load(cpu, rt, registers);
    PSX_HR_RUNTIME_FAST_LOAD(1);
    uint16_t value;
    memcpy(&value, g_psx_ram + (addr & 0x1FFFFFFFu & g_psx_ram_mask), sizeof value);
    return value;
}
#define psx_cyc_step(cpu, registers) (_psx_cyc_bb_guard ? rr_clock_step((cpu), (registers)) : psx_cyc_step((cpu), (registers)))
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
