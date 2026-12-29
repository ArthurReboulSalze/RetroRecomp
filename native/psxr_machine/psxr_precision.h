/* PGXP inside translated code, for the games of PSXRecomp. Included by psxr_translated.h, before each file of translated code, and by the engine's own
 * pgxp.cpp (retrorecomp/psxr_engine.py, FIXES), whose rules it follows case by case: it is under the engine's terms (PSXRecomp, Copyright (c) 2026 Matthew
 * Stanley), not under MIT, and is here with its author's permission (licenses/psxrecomp.md).
 *
 * The engine calls a function at every load, store and operation of the game, to move along with each value the precise place on the screen that it stands
 * for. Nearly always there is none, on either side, and the call only writes « a known value, no place » over a slot that said the same. Here that is seen
 * first: a slot with no place is left alone, or loses its place by one zero (`gen`), and the engine's function is called only where a place is at stake.
 *
 * In the engine's plain mode, a slot of an old generation and one with no flag are the same for every reader of pgxp.cpp: each asks for both before it believes a
 * slot, and the value of a slot is only compared for the halves its flags name. Its arithmetic mode (`cpu_mode`) does tell them apart, in a shift by 16: when that
 * mode comes on, every slot is forgotten. tools/psxr_speed/precision.c plays random instructions both ways and compares what the readers get.
 *
 * Only where the engine keeps to memory (no `cpu_mode`), follows no source and is in no render pass: `rr_pgxp.quick`, kept by pgxp.cpp. Built with
 * RR_REFERENCE, nothing of this is there. */
#ifndef PSXR_PRECISION_H
#define PSXR_PRECISION_H
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
/* The engine's PGXPValue, whose size and places pgxp.cpp checks against this one when it is compiled. */
typedef struct __attribute__((may_alias)) { int32_t x16, y16; uint16_t z, flags; uint32_t value, gen; float projection[4]; } RrPlace;
typedef struct { int quick; uint32_t gen; RrPlace *ram; } RrPgxp;
extern RrPgxp rr_pgxp;
extern RrPlace *const rr_places, *const rr_gte_places, *const rr_control_places, *const rr_scratch_places;       /* the registers' (32 HI, 33 LO), the GTE's two sets, the scratchpad's */
#ifdef __cplusplus
}
#else
#include "psx_memory.h"
enum { RR_PLACE_X = 1, RR_PLACE_Y = 2 };              /* PGXP_F_VX, PGXP_F_VY */
#define RR_PRECISE static inline __attribute__((always_inline, unused))
RR_PRECISE int rr_placed(const RrPlace *p) { return p->gen == rr_pgxp.gen && p->flags; }
RR_PRECISE void rr_unplace(RrPlace *p) { p->gen = 0; }
RR_PRECISE void rr_place(RrPlace *p, int32_t x, int32_t y, unsigned flags, uint32_t value) {
    p->x16 = x; p->y16 = y; p->z = 0; p->flags = (uint16_t)flags; p->value = value; p->gen = rr_pgxp.gen;
}
/* The slot of a word of the main memory or of the scratchpad; NULL: another place, the engine's function knows. */
RR_PRECISE RrPlace *rr_word_place(uint32_t addr) {
    const uint32_t m = addr & 0x1FFFFFFFu;
    if (m < PSX_MAIN_RAM_WINDOW_BYTES) return &rr_pgxp.ram[psx_ram_canonical_offset(m) >> 2];
    if ((m & 0xFFFFFC00u) == 0x1F800000u) return &rr_scratch_places[(m & 0x3FCu) >> 2];
    return 0;
}
/* The instruction is a constant of the translated code: of each of these, the compiler keeps the one case that it is. */
RR_PRECISE void rr_pgxp_load(CPUState *cpu, uint32_t instr, uint32_t addr, uint32_t value) {
    const uint32_t op = instr >> 26, rt = instr >> 16 & 31;
    if (rr_pgxp.quick && op != 0x22 && op != 0x26) {
        if (!rt) return;
        if (op != 0x23 && op != 0x21 && op != 0x25) { rr_unplace(&rr_places[rt]); return; }      /* a byte */
        const RrPlace *const from = rr_word_place(addr);
        if (from && !rr_placed(from)) {
            if (op == 0x23) rr_unplace(&rr_places[rt]);
            else rr_place(&rr_places[rt], 0, (int32_t)value >> 16 << 16, RR_PLACE_Y, value);     /* half a word: its other half is known */
            return;
        }
    }
    psx_pgxp_load(cpu, instr, addr, value);
}
RR_PRECISE void rr_pgxp_store(CPUState *cpu, uint32_t instr, uint32_t addr, uint32_t value) {
    const uint32_t op = instr >> 26, rt = instr >> 16 & 31;
    if (rr_pgxp.quick && op != 0x2A && op != 0x2E && !(op != 0x28 && rt && rr_placed(&rr_places[rt]))) {
        RrPlace *const to = rr_word_place(addr);
        if (to && !rr_placed(to)) return;
        if (to && op == 0x2B) { rr_unplace(to); return; }
    }
    psx_pgxp_store(cpu, instr, addr, value);
}
RR_PRECISE void rr_pgxp_alu(CPUState *cpu, uint32_t instr, uint32_t result, uint32_t s1, uint32_t s2) {
    if (!rr_pgxp.quick) { psx_pgxp_alu(cpu, instr, result, s1, s2); return; }
    const uint32_t op = instr >> 26, rs = instr >> 21 & 31, rt = instr >> 16 & 31, funct = instr & 63, to = op ? rt : instr >> 11 & 31;
    if (!op && (funct == 0x11 || funct == 0x13)) { rr_unplace(&rr_places[funct == 0x11 ? 32 : 33]); return; }      /* MTHI, MTLO */
    if (!to) return;
    RrPlace *const place = &rr_places[to];
    if (op == 0x0F) { rr_place(place, 0, (int32_t)result >> 16 << 16, RR_PLACE_X | RR_PLACE_Y, result); return; }      /* LUI: both halves known */
    const int add = !op && (funct == 0x20 || funct == 0x21), sub = !op && (funct == 0x22 || funct == 0x23), either = !op && funct == 0x25;
    const int bits = (!op && funct >= 0x24 && funct <= 0x27) || (op >= 0x0C && op <= 0x0E);
    const int moved = ((add || either) && (!rs || !rt)) || (sub && !rt) || ((op == 8 || op == 9) && !(instr & 0xFFFF));
    if (moved || bits) {
        const int one = rs && rr_placed(&rr_places[rs]), other = !op && rt && rr_placed(&rr_places[rt]);
        const int zero = !moved && (!(result & 0xFFFF) || !(result >> 16) || (op == 0x0D && !(s1 & 0xFFFF)));      /* a half that is nothing is known */
        if (one || other) { psx_pgxp_alu(cpu, instr, result, s1, s2); return; }
        if (zero) {
            const int low = !(result & 0xFFFF), high = !(result >> 16), put = op == 0x0D && !low && !(s1 & 0xFFFF);
            rr_place(place, put ? (int32_t)((uint32_t)(int16_t)instr << 16) : 0, 0, (low || put ? RR_PLACE_X : 0) | (high ? RR_PLACE_Y : 0), result);
            return;
        }
    }
    rr_unplace(place);
}
RR_PRECISE void rr_pgxp_muldiv(CPUState *cpu, uint32_t instr, uint32_t hi, uint32_t lo, uint32_t s1, uint32_t s2) {
    if (!rr_pgxp.quick) { psx_pgxp_muldiv(cpu, instr, hi, lo, s1, s2); return; }
    rr_unplace(&rr_places[32]);
    rr_unplace(&rr_places[33]);
}
/* To and from the GTE. Its registers 14 and 15 are one more step of a queue: always the engine's. */
RR_PRECISE void rr_pgxp_cop2(CPUState *cpu, uint32_t instr, uint32_t value, uint32_t addr) {
    const uint32_t op = instr >> 26, how = instr >> 21 & 31, rt = instr >> 16 & 31, rd = instr >> 11 & 31;
    if (rr_pgxp.quick) {
        if (op == 0x32 && rt != 14 && rt != 15) {
            const RrPlace *const from = rr_word_place(addr);
            if (from && !rr_placed(from)) { rr_unplace(&rr_gte_places[rt]); return; }
        } else if (op == 0x3A && !rr_placed(&rr_gte_places[rt])) {
            RrPlace *const to = rr_word_place(addr);
            if (to) { if (rr_placed(to)) rr_unplace(to); return; }
        } else if (op == 0x12 && how == 0 && !rr_placed(&rr_gte_places[rd])) {
            if (rt) rr_unplace(&rr_places[rt]);
            return;
        } else if (op == 0x12 && how == 4 && rd != 14 && rd != 15 && !(rt && rr_placed(&rr_places[rt]))) { rr_unplace(&rr_gte_places[rd]); return; }
        else if (op == 0x12 && how == 2) { if (rt) rr_unplace(&rr_places[rt]); return; }
        else if (op == 0x12 && how == 6) { rr_unplace(&rr_control_places[rd]); return; }
    }
    psx_pgxp_cop2(cpu, instr, value, addr);
}
#endif
#endif
