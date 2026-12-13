/* The macro layer a generated run expands the core's operation list with (the core's own adapters, our memory, restart and cost rules). */
#pragma once
#include "sh2_runtime.h"
#define regs (*state)
#include "sh2_recomp/function_operations.h"

#define CTX (&c->core)
/* Leave at an instruction that did not finish: PC, slot state and the word it was fetched with are kept. */
#define SAVE(at) do { state->pc = (at); state->cycles = cyc; c->native += n; } while (0)
typedef struct { uint32_t pc; uint16_t word; uint8_t slot; } Sh2Site;
#define STOP(why) do { xr = (why); xi = OP_INDEX; goto x_stop; } while (0)
#define MISS(at, slot, got) do { xr = (Sh2StepResult)(got); dest = (slot) ? dest : 0; xpc = (at) | (slot); goto x_miss; } while (0)
#define LEAVE(at) do { xpc = (at); goto x_leave; } while (0)
/* The exits of a run, once: an instruction that did not finish, a fetch that is not the run's words, a plain leave, a jump out. */
#define EXITS(sites) \
    x_stop: { const Sh2Site *x = &(sites)[xi]; SAVE(x->pc); state->delay_pending = x->slot; state->delay_target = x->slot ? dest : 0; c->started = xr == SH2_STEP_WAIT; c->word = x->word; return xr; } \
    x_miss: SAVE(xpc & ~1u); cyc += (unsigned)c->mcost; state->cycles = cyc; state->delay_pending = xpc & 1; state->delay_target = dest; if ((int)xr == -2) return SH2_STEP_BUS_FAULT; c->started = 3; return SH2_STEP_OK; \
    x_leave: SAVE(xpc); state->delay_pending = false; state->delay_target = 0; c->started = 0; return SH2_STEP_OK; \
    x_jump: SAVE(xpc); state->delay_pending = false; state->delay_target = 0; c->started = 0; \
    if (cyc < c->deadline) { const Sh2Run next_ = sh2c_lookup(c, xpc); if (next_) __attribute__((musttail)) return next_(c); } return SH2_STEP_OK;
#define JUMP(to) do { xpc = (to); goto x_jump; } while (0)
#define HEAD(at) do { if (__builtin_expect(cyc >= c->deadline, 0)) LEAVE(at); } while (0)
/* A taken branch back to `at`, the head of a small loop that writes nothing: its turns may be jumped (sh2c_idle). */
#define IDLE(at) do { if (cyc < c->deadline) { state->cycles = cyc; const uint64_t k_ = sh2c_idle(c, (at), c->native + c->interpreted + n); if (k_) { cyc = state->cycles; n += (uint32_t)k_; } } } while (0)
/* The same for a loop that only counts Rn down to 0, one a turn, in `clocks` clocks when its code is in the cache: the turn just made says so. */
#define COUNT(head, rn, count, clocks) do { Sh2Idle *const w_ = &c->idle; if (w_->pc == (head) && cyc - w_->at == (clocks) && c->jump && cyc + 1 < c->deadline && state->r[rn] > 1) { \
    uint64_t k_ = (c->deadline - 1 - cyc) / (clocks); if (k_ >= state->r[rn]) k_ = state->r[rn] - 1; state->r[rn] -= (uint32_t)k_; cyc += k_ * (clocks); n += (uint32_t)(k_ * (count)); c->jumped += k_ * (count); } \
    w_->pc = (head); w_->at = cyc; w_->odd = ~0ull; } while (0)
#define FETCH(at, g, slot) do { const int got_ = sh2c_fetch_line(c, (g), (at)); if (__builtin_expect(got_ < 0, 0)) { if (unc) { xpc = (at) | (slot); goto x_enter; } MISS(at, slot, got_); } cyc += (unsigned)got_; } while (0)
/* Same line as the instruction before, which touched the data bus: the line may be gone (the run's one entry fetches again); its turn in
   the LRU order is taken again. A CPU that runs uncached never has a line: it goes through the entry for every word. */
#define REFETCH(at, g, slot) do { if (__builtin_expect(c->fl_addr != (g)->line, 0)) { xpc = (at) | (slot); goto x_enter; } \
    *c->fl_lru = (uint8_t)((*c->fl_lru & c->fl_mask) | c->fl_val); } while (0)
/* In the same line after an instruction that did not touch the bus nothing is left to do, except for a slot of an uncached CPU (a plain
   instruction of an uncached CPU is entered one by one: its deadline is 0). */
#define SAMESLOT(at) do { if (__builtin_expect(unc, 0)) { xpc = (at) | 1; goto x_enter; } } while (0)

#define SH2_READ(a, size, out) do { const uint32_t a_ = (a); if (a_ & ((size) - 1)) STOP(SH2_STEP_ADDRESS_ERROR); \
    if (!sh2c_fast_read(c, a_, (size), &(out))) { state->cycles = cyc; const Sh2StepResult r_ = sh2c_read(c, a_, (size), &(out)); cyc = state->cycles; if (r_) STOP(r_); } } while (0)
#define SH2_WRITE(a, size, v) do { const uint32_t a_ = (a); uint32_t v_ = (v); if (a_ & ((size) - 1)) STOP(SH2_STEP_ADDRESS_ERROR); if ((size) < 4) v_ &= (1u << (8 * ((size) & 3))) - 1; \
    state->cycles = cyc; const Sh2StepResult r_ = sh2c_write(c, a_, (size), v_); cyc = state->cycles; if (r_) STOP(r_); } while (0)

#define sh2_retire(x, k) ((void)0)
#define sh2_op_register(x, i, v) (state->r[i] = (v))
#define sh2_op_t(x, v) (state->sr = (state->sr & ~1u) | ((v) ? 1u : 0u))
#define sh2_op_dt(x, i) sh2_op_t(x, --state->r[i] == 0)
#define sh2_op_control(x, d, v) (*(d) = (v))
#define sh2_op_addv(x, i, j) sh2_op_t(x, sh2_add_overflow(&state->r[i], state->r[j]))
#define sh2_op_subv(x, i, j) sh2_op_t(x, sh2_subtract_overflow(&state->r[i], state->r[j]))
#define sh2_op_negc(x, i, j) sh2_op_t(x, sh2_negate_with_borrow(&state->r[i], state->r[j], state->sr & 1))
#define sh2_literal_pc(s) (OP_LITERAL)
#define sh2_op_load(x, i, a, k) do { uint32_t value; SH2_READ(a, k, value); state->r[i] = sh2_extend_signed(value, (k)); } while (0)
#define sh2_op_store(x, a, v, k) SH2_WRITE(a, k, v)
#define sh2_op_mov_l_pc(x, i, d) sh2_op_load(x, i, (OP_LITERAL & ~3u) + (d), 4)
#define sh2_op_mov_w_pc(x, i, d) sh2_op_load(x, i, OP_LITERAL + (d), 2)
#define sh2_op_load_postinc(x, i, j, k) do { uint32_t value; SH2_READ(state->r[j], k, value); if ((i) != (j)) state->r[j] += (k); state->r[i] = sh2_extend_signed(value, (k)); } while (0)
#define sh2_op_mov_l_postinc(x, i, j) sh2_op_load_postinc(x, i, j, 4)
#define SH2_PUSH(i, v, k) do { const uint32_t to = state->r[i] - (k); SH2_WRITE(to, k, v); state->r[i] = to; } while (0)
#define sh2_op_store_predec(x, i, j, k) SH2_PUSH(i, state->r[j], k)
#define sh2_op_sts_l(x, i, v) SH2_PUSH(i, v, 4)
#define sh2_op_sts_l_pr(x, i) SH2_PUSH(i, state->pr, 4)
#define sh2_op_stc_l(x, i, v) do { SH2_PUSH(i, v, 4); ++cost; } while (0)
#define sh2_op_ldc_l(x, i, d, mask) do { uint32_t raw; SH2_READ(state->r[i], 4, raw); state->r[i] += 4; *(d) = raw & (mask); cost += 2; } while (0)
#define sh2_op_lds_l(x, i, d) do { uint32_t raw; SH2_READ(state->r[i], 4, raw); state->r[i] += 4; *(d) = raw; } while (0)
#define sh2_op_lds_l_pr(x, i) sh2_op_lds_l(x, i, &state->pr)

/* Two accesses: the half already done is kept by the core's own latches, so a retry does only the missing one. */
#undef sh2_op_mac
#define sh2_op_mac(x, i, j, k) do { uint32_t left, right; \
    if (CTX->mac_opcode == OP_WORD && CTX->mac_pc == OP_PC) left = CTX->mac_first_operand; else SH2_READ(state->r[i], k, left); \
    { const uint32_t at_ = state->r[j] + ((i) == (j) ? (k) : 0); if (at_ & ((k) - 1)) STOP(SH2_STEP_ADDRESS_ERROR); \
      if (!sh2c_fast_read(c, at_, k, &right)) { state->cycles = cyc; const Sh2StepResult r_ = sh2c_read(c, at_, k, &right); cyc = state->cycles; \
        if (r_) { if (r_ == SH2_STEP_WAIT) { CTX->mac_opcode = OP_WORD; CTX->mac_pc = OP_PC; CTX->mac_first_operand = left; } STOP(r_); } } } \
    CTX->mac_opcode = 0; state->r[i] += (k); state->r[j] += (k); sh2_accumulate_product(&state->mach, &state->macl, state->sr, left, right, (k)); cost += 2; } while (0)
#undef SH2_MODIFY_BYTE
#define SH2_MODIFY_BYTE(x, addr, keep, toggle, set_flag) do { uint32_t to = (addr), byte; \
    if (CTX->byte_write_opcode == OP_WORD && CTX->byte_write_pc == OP_PC) { to = CTX->byte_write_address; byte = CTX->byte_write_value; } \
    else { if ((set_flag) && to >> 30) STOP(SH2_STEP_ADDRESS_ERROR); SH2_READ((set_flag) ? to | 0x20000000u : to, 1, byte); }        /* TAS.B reads around the cache */ \
    state->cycles = cyc; c->locked = (set_flag); const Sh2StepResult w_ = sh2c_write(c, to, 1, ((byte & (keep)) ^ (toggle)) & 0xff); c->locked = 0; cyc = state->cycles; \
    if (w_) { if (w_ == SH2_STEP_WAIT) { CTX->byte_write_opcode = OP_WORD; CTX->byte_write_pc = OP_PC; CTX->byte_write_address = to; CTX->byte_write_value = (uint8_t)byte; } STOP(w_); } \
    CTX->byte_write_opcode = 0; if (set_flag) sh2_op_t(x, (byte & 0xff) == 0); cost += (set_flag) ? 3 : 2; } while (0)

#define RTE_PAIR(to, sr) do { if (CTX->mac_opcode == 0x002b && CTX->mac_pc == OP_PC) to = CTX->mac_first_operand; else SH2_READ(state->r[15], 4, to); \
    { const uint32_t at_ = state->r[15] + 4; if (!sh2c_fast_read(c, at_, 4, &sr)) { state->cycles = cyc; const Sh2StepResult r_ = sh2c_read(c, at_, 4, &sr); cyc = state->cycles; \
    if (r_) { if (r_ == SH2_STEP_WAIT) { CTX->mac_opcode = 0x002b; CTX->mac_pc = OP_PC; CTX->mac_first_operand = to; } STOP(r_); } } } CTX->mac_opcode = 0; } while (0)
