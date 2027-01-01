/* The BREAK of a game that handles it itself, in translated code. The engine's interpreter gives such a BREAK to the game's own handler (its psx_break_vector.h);
 * its translator writes nothing but a comment. F1 2000 lives on the difference: its handler turns the instruction's code into a number, the next instruction
 * compares it, and a wrong one sends the program into nowhere. Here the handler runs inside the translated function, one instruction at a time, by the engine's
 * interpreter, which counts each of them and its cycles. At its end the function goes on, as the console does at EPC+4. Original Retro-Recomp code: MIT.
 *
 * ONE case is answered: a vector that the game pointed at its own code (the engine's own question, `psx_break_enter_guest_vector`), a BREAK that is not in the slot
 * of a branch, and a handler that comes back to EPC+4 with the stack as it was and the status register as RFE gives it back, in RR_BREAK_STEPS instructions, without
 * calling the system, without a BREAK or an error of its own (in the slot of a branch neither), without opening the interrupts (an RFE that opens them one instruction
 * before the jump does), without leaving the game's RAM, and without a load that lands on the instruction after the BREAK. Anything else is not for a function to go on
 * from: the processor is left where the handler has brought it (RR_BREAK_LEFT), and the conversion refuses the game.
 *
 * Not seen here: a BREAK with the code of a compiler's check of a division (psxr_conversion.DIVISION_CHECKS). Every division has one, so translated code passes over it, as before.
 *
 * Given to the engine at the end of its dirty_ram_interp.c (psxr_engine.FIXES: one line, and this file in `OURS`). To be taken out the day the engine's own
 * translator does it: that line, this file, and RR_OWN_BREAK in psxr_translated.h. */
enum { RR_BREAK_NONE, RR_BREAK_ANSWERED, RR_BREAK_LEFT };      /* no handler of the game's, nothing was changed; answered: go on; elsewhere: cpu->pc says where */
enum { RR_BREAK_STEPS = 4096, RR_BREAK_VECTOR = 0x80000080u };
unsigned rr_breaks_answered;            /* in translated code, for the report */

static int rr_has_a_slot(uint32_t word) {
    const uint32_t op = word >> 26, fn = word & 63u;
    return (op >= 1u && op <= 7u) || (op == 0u && (fn == 8u || fn == 9u)) || (op >= 0x10u && op <= 0x13u && ((word >> 21) & 31u) == 8u);      /* BCzF, BCzT */
}

static int rr_calls_the_system(uint32_t word) { return word >> 26 == 0u && ((word & 63u) == 12u || (word & 63u) == 13u); }       /* SYSCALL, BREAK */

int rr_answer_break(CPUState *cpu, uint32_t pc) {
    extern int psx_break_enter_guest_vector(CPUState *cpu, uint32_t pc);
    const uint32_t stack = cpu->gpr[29], before = cpu->cop0[12];
    const uint32_t status = (before & ~0x30u) | (before & 0x0Cu) << 2;      /* the exception pushes three pairs of bits, RFE takes two back: the oldest is what the middle one was */
    if (rr_has_a_slot(fetch_word((pc - 4u) & 0x1FFFFFFFu))) return RR_BREAK_NONE;
    dirty_ram_ld_delay_flush(cpu);
    if (!psx_break_enter_guest_vector(cpu, pc)) return RR_BREAK_NONE;
    const int inside = g_precise_mode, pending = g_rfe_escape_pending;
    uint32_t at = cpu->pc, steps = 0;
    g_precise_mode = 1;                 /* a call of the handler's is followed here, not handed to translated code */
    g_unsupported_seen = 0;
    g_rfe_escape_pending = 0;           /* raised by the handler's RFE: the jump that follows it, or holds it in its slot, is the end of the handler */
    while (at != pc + 4u && steps < RR_BREAK_STEPS && (at != RR_BREAK_VECTOR || !steps)) {
        const uint32_t place = at & 0x1FFFFFFFu;
        if ((at & 3u) || place >= psx_ram_live_bytes() || (place < 0x10000u && at - RR_BREAK_VECTOR >= 16u)) break;
        const uint32_t word = fetch_word(place);
        if (rr_calls_the_system(word) || (rr_has_a_slot(word) && rr_calls_the_system(fetch_word((place + 4u) & 0x1FFFFFFFu)))) break;
        uint32_t next = 0;
        cpu->pc = 0;
        const int moved = exec_one_fetched(cpu, at, word, &next);
        if (g_unsupported_seen) break;
        ++g_dirty_ram_insns_run;
        ++steps;
        at = moved ? cpu->pc : next;
        if (moved && g_rfe_escape_pending) break;
        if ((cpu->cop0[12] & 1u) && at != pc + 4u) break;      /* an interrupt could come in here: the engine's loop looks for one, this one does not */
    }
    g_precise_mode = inside;
    const int lands = s_ld_pend_armed && dirty_ram_same_pc(s_ld_pend_next, pc + 4u);
    dirty_ram_ld_delay_flush(cpu);
    if (at == pc + 4u && cpu->gpr[29] == stack && cpu->cop0[12] == status && !lands) {
        cpu->pc = 0;
        g_rfe_escape_pending = pending;         /* the engine looks at the jump after an RFE: that was the handler's own, seen here */
        ++rr_breaks_answered;
        return RR_BREAK_ANSWERED;
    }
    g_rfe_escape_pending |= pending;
    cpu->pc = at;
    return RR_BREAK_LEFT;
}
