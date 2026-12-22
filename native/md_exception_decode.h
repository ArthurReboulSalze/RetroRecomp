/* Decoding rules of the original MC68000 that the pinned decoder does not apply.
 * It is written for the 68010 and 68020 as well and stays permissive; the
 * Mega Drive, Neo Geo, CPS-1 and X68000 all hold a 68000. Each rule below
 * comes from the Motorola M68000 Programmer's
 * Reference Manual (instruction set summary, the addressing-mode tables of
 * JMP, JSR, LEA and PEA, the Bcc displacement field), not from any other
 * implementation. A decoder miss or a later-CPU instruction is never turned
 * into a supported operation: a word the 68000 does not know is the illegal
 * instruction exception (vector 4), the same as $4AFC.
 *
 *  - $4AFA and $4AFB are reserved words, one word each.
 *  - MOVEC ($4E7A, $4E7B), BKPT ($4848 to $484F), RTD and MOVE from CCR belong
 *    to the 68010; the bit fields, CHK.L, MULx.L, PACK, UNPK, CAS and TST,
 *    CMPI on the modes the 68000 lacks to the 68020.
 *  - An instruction takes the addressing modes the manual gives it: JMP, JSR,
 *    LEA and PEA a control mode, a byte operation no address register, a
 *    destination an alterable mode, and so on (rr_md_mc68000_word).
 *  - A word the decoder itself does not name (MN_OTHER) stays a decoder miss.
 *  - The Bcc, BRA and BSR displacement is the 8 bits of the opcode word, or
 *    the following word when they are zero. $FF is the displacement -1 of a
 *    one-word instruction (a 32-bit displacement exists from the 68020). */
#pragma once
#include <string.h>
#include "m68k_decoder.h"

/* The effective addresses by the six-bit EA field (mode in bits 5-3, register in bits 2-0), as the manual groups them. */
static inline int rr_md_ea(unsigned ea) { return ea <= 0x3cu; }                                /* every mode of the MC68000 */
static inline int rr_md_data_ea(unsigned ea) { return rr_md_ea(ea) && (ea >> 3) != 1u; }       /* all but An */
static inline int rr_md_alterable_ea(unsigned ea) { return ea <= 0x39u; }                      /* all but PC relative and #imm */
static inline int rr_md_data_alterable_ea(unsigned ea) { return ea <= 0x39u && (ea >> 3) != 1u; }
static inline int rr_md_memory_alterable_ea(unsigned ea) { return ea <= 0x39u && ea >= 0x10u; }
/* Control addressing: modes 2 (An), 5, 6, and mode 7 with registers 0 to 3. */
static inline int rr_md_control_ea(unsigned ea) { return (ea >> 3) == 2u || (ea >= 0x28u && ea <= 0x3bu); }

/* 1 when the opcode word is an instruction of the MC68000, by the instruction formats of the manual: the operation field of each line,
 * the size field and the addressing modes the instruction takes. Lines A and F are the two emulator exceptions, not instructions, and
 * count as known words: the decoder already gives them their vectors. */
static inline int rr_md_mc68000_word(unsigned w) {
    const unsigned ea = w & 0x3fu, mode = ea >> 3, size = (w >> 6) & 3u, opmode = (w >> 6) & 7u, field = (w >> 9) & 7u;
    switch (w >> 12) {
    case 0x0:
        if (w & 0x100u) return mode == 1u || (size ? rr_md_data_alterable_ea(ea) : rr_md_data_ea(ea));   /* MOVEP, BTST/BCHG/BCLR/BSET Dn */
        if (field == 4u) return size ? rr_md_data_alterable_ea(ea) : rr_md_data_ea(ea) && ea != 0x3cu;   /* the same, #bit */
        if (field == 7u || size == 3u) return 0;
        if (ea == 0x3cu) return size < 2u && (field == 0u || field == 1u || field == 5u);                /* ORI, ANDI, EORI to CCR, SR */
        return rr_md_data_alterable_ea(ea);                                          /* ORI, ANDI, SUBI, ADDI, EORI, CMPI */
    case 0x1: case 0x2: case 0x3: {                                                  /* MOVE, MOVEA */
        const unsigned to = (opmode << 3) | field;
        const int byte = (w >> 12) == 1u;
        return rr_md_ea(ea) && rr_md_alterable_ea(to) && !(byte && (mode == 1u || opmode == 1u)); }
    case 0x4:
        if (w & 0x100u) return opmode == 7u ? rr_md_control_ea(ea) : opmode == 6u && rr_md_data_ea(ea);  /* LEA, CHK.W */
        switch (field) {
        case 0: return rr_md_data_alterable_ea(ea);                                  /* NEGX, MOVE from SR */
        case 1: return size != 3u && rr_md_data_alterable_ea(ea);                    /* CLR; MOVE from CCR is the 68010's */
        case 2: case 3: return size == 3u ? rr_md_data_ea(ea) : rr_md_data_alterable_ea(ea);             /* NEG, NOT, MOVE to CCR, SR */
        case 4:
            if (size == 0u) return rr_md_data_alterable_ea(ea);                      /* NBCD */
            if (size == 1u) return mode == 0u || rr_md_control_ea(ea);               /* SWAP, PEA */
            return mode == 0u || mode == 4u || (rr_md_control_ea(ea) && ea <= 0x39u);                    /* EXT, MOVEM to memory */
        case 5: return w == 0x4afcu || rr_md_data_alterable_ea(ea);                  /* ILLEGAL, TST, TAS */
        case 6: return size >= 2u && (mode == 3u || rr_md_control_ea(ea));           /* MOVEM to registers */
        default:
            if (size >= 2u) return rr_md_control_ea(ea);                             /* JSR, JMP */
            if (size == 0u) return 0;
            return ea < 0x38u && ea != 0x34u;    /* TRAP, LINK, UNLK, MOVE USP, RESET NOP STOP RTE RTS TRAPV RTR; RTD, MOVEC later */
        }
    case 0x5:
        if (size == 3u) return mode == 1u || rr_md_data_alterable_ea(ea);            /* DBcc, Scc */
        return rr_md_alterable_ea(ea) && !(size == 0u && mode == 1u);                /* ADDQ, SUBQ */
    case 0x6: return 1;                                                              /* Bcc, BRA, BSR */
    case 0x7: return !(w & 0x100u);                                                  /* MOVEQ */
    case 0x8:
        if (size == 3u) return rr_md_data_ea(ea);                                    /* DIVU, DIVS */
        if (opmode < 4u) return rr_md_data_ea(ea);                                   /* OR to Dn */
        return (opmode == 4u && mode < 2u) || rr_md_memory_alterable_ea(ea);         /* SBCD, OR to memory */
    case 0x9: case 0xd:
        if (size == 3u) return rr_md_ea(ea);                                         /* SUBA, ADDA */
        if (opmode < 4u) return rr_md_ea(ea) && !(opmode == 0u && mode == 1u);       /* SUB, ADD to Dn */
        return rr_md_alterable_ea(ea);                                               /* SUBX, ADDX (modes 0, 1), SUB, ADD to memory */
    case 0xb:
        if (size == 3u) return rr_md_ea(ea);                                         /* CMPA */
        if (opmode < 4u) return rr_md_ea(ea) && !(opmode == 0u && mode == 1u);       /* CMP */
        return rr_md_alterable_ea(ea);                                               /* CMPM (mode 1), EOR */
    case 0xc:
        if (size == 3u || opmode < 4u) return rr_md_data_ea(ea);                     /* MULU, MULS, AND to Dn */
        if (mode < 2u) return opmode != 6u || mode == 1u;                            /* ABCD, EXG */
        return rr_md_memory_alterable_ea(ea);                                        /* AND to memory */
    case 0xe:
        if (size != 3u) return 1;                                                    /* shifts and rotates of a register */
        return !(w & 0x800u) && rr_md_memory_alterable_ea(ea);                       /* of a word in memory; bit fields are the 68020's */
    default: return 1;                                                               /* lines A and F */
    }
}

/* 1 when the opcode word is not an instruction of the MC68000. */
static inline int rr_md_not_mc68000(uint16_t word) { return !rr_md_mc68000_word(word); }

static inline void rr_md_normalize_exception(M68KInstr *ins) {
    if (ins->words[0] == 0x4afau || ins->words[0] == 0x4afbu) {
        ins->mnemonic = MN_ILLEGAL;
        ins->size = M68K_SIZE_NONE;
        ins->word_count = 1;
        ins->byte_length = 2;
        ins->has_target = 0;
        for (unsigned i = 1; i < 8; ++i) ins->words[i] = 0;
    } else if (ins->mnemonic != MN_OTHER && rr_md_not_mc68000((uint16_t)ins->words[0])) {
        /* The instruction the decoder built (and its extension words) does not
         * exist: keep the first word and the address, as the decoder does for $4AFC. */
        uint32_t address = ins->addr;
        uint16_t word = ins->words[0];
        memset(ins, 0, sizeof *ins);
        ins->addr = address;
        ins->mnemonic = MN_ILLEGAL;
        ins->size = M68K_SIZE_NONE;
        ins->words[0] = word;
        ins->word_count = 1;
        ins->byte_length = 2;
        ins->reg = -1;
    } else if ((ins->words[0] & 0xf0ffu) == 0x60ffu) {
        /* The decoder read the 32-bit displacement form of the 68020. */
        ins->word_count = 1;
        ins->byte_length = 2;
        ins->target_addr = ins->addr + 2u - 1u;
        ins->has_target = 1;
        for (unsigned i = 1; i < 8; ++i) ins->words[i] = 0;
    }
}

#ifdef RR_MD_DISCOVERY    /* the offline decoders define it, after m68k_validator.h */
/* The decoder's own reading of a word that is no 68000 instruction, for the discovery alone: the CPU stops there (its step is the illegal instruction), but
 * a table behind real code often holds such words, and the discovery goes on after them, as it always did, so that the code before the table is kept
 * and code nothing else names is found behind it. What it reaches is a candidate only, guarded like any other. The forms of LEA, PEA, JMP and JSR
 * without a control mode, BKPT and MOVEC have ended the discovery since 1.6.6. */
static inline const M68KInstr *rr_md_flow_view(const M68KInstr *named, const M68KInstr *ins) {
    static const M68KValidatorOptions options;
    if (ins->mnemonic != MN_ILLEGAL) return ins;
    switch (named->mnemonic) {
    case MN_ILLEGAL: case MN_LEA: case MN_PEA: case MN_JMP: case MN_JSR: case MN_MOVEC: return ins;
    default: return m68k_validate(named, &options) == M68K_LEGAL ? named : ins;
    }
}
#endif
