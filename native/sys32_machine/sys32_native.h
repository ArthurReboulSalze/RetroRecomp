/* What a native V60 step stands on (retrorecomp/sys32_codegen.py): the state of one instruction, in local variables the compiler dissolves,
 * the registers it shares with the reference core, and the one way to the bus. Original RetroRecomp code: MIT; the bodies that include this
 * are MAME's text. */
#pragma once

#include "emu.h"
#include "corefloat.h"
#include "sys32_v60.h"

#if defined(_MSC_VER) && !defined(__clang__)
#define RR_INLINE __forceinline
#else
#define RR_INLINE inline __attribute__((always_inline))
#endif

/* The registers and the flags are the core's own: a step that goes to the core finds them in place. */
#define m_reg sys32_v60_live.reg
#define m_flags sys32_v60_live.flags

/* Accesses go to the board's functions directly, split as emu.h splits them; compiled once. */
struct Sys32Memory {
    static uint8_t read_byte(uint32_t a);
    static uint16_t read_word_unaligned(uint32_t a);
    static uint32_t read_dword_unaligned(uint32_t a);
    static uint64_t read_qword_unaligned(uint32_t a);
    static RR_INLINE uint32_t read_dword(uint32_t a) { return read_dword_unaligned(a); }
    static void write_byte(uint32_t a, uint8_t d);
    static void write_word_unaligned(uint32_t a, uint16_t d);
    static void write_dword_unaligned(uint32_t a, uint32_t d);
    static void write_qword_unaligned(uint32_t a, uint64_t d);
};
static constexpr const Sys32Memory *m_program = nullptr, *m_io = nullptr;      /* only static functions are called through them */

template <class Form> struct Sys32Step {
    const uint8_t *code;                        /* the instruction's bytes in the player's program */
    uint32_t start, m_pc;                       /* the PC the handler sees and changes; the register is written when it has finished */
    uint32_t m_op1 = 0, m_op2 = 0, m_lenop1 = 0, m_lenop2 = 0, m_bamoffset1 = 0, m_bamoffset2 = 0, m_amout = 0, m_bamoffset = 0;
    uint32_t m_amlength1 = 0, m_amlength2 = 0, m_modadd = 0, m_modwritevalw = 0;
    uint16_t m_modwritevalh = 0;
    uint8_t m_flag1 = 0, m_flag2 = 0, m_instflags = 0, m_subop = 0, m_amflag = 0, m_modm = 0, m_modval = 0, m_modval2 = 0, m_modwritevalb = 0, m_moddim = 0;
    int m_stall_io = 0;

    /* The format bits of the second byte are part of the form. */
    RR_INLINE uint8_t OpRead8(uint32_t a) const {
        uint8_t value = code[a - start];
        return a - start == 1 ? uint8_t((value & ~Form::known) | Form::value) : value;
    }
    RR_INLINE uint16_t OpRead16(uint32_t a) const { const uint8_t *p = code + (a - start); return uint16_t(p[0] | p[1] << 8); }
    RR_INLINE uint32_t OpRead32(uint32_t a) const { const uint8_t *p = code + (a - start); return uint32_t(p[0]) | uint32_t(p[1]) << 8 | uint32_t(p[2]) << 16 | uint32_t(p[3]) << 24; }

    static RR_INLINE void execute(const uint8_t *code);
};

template <class Form> struct Step;

template <class Form> RR_INLINE void Sys32Step<Form>::execute(const uint8_t *code) {
    Step<Form> s;
    s.code = code;
    s.start = s.m_pc = m_reg[SYS32_V60_PC];
    s.m_instflags = s.m_subop = s.OpRead8(s.m_pc + 1);          /* the two-byte opcodes look at it here; the others read it again */
    uint32_t length = Form::run(s);
    m_reg[SYS32_V60_PC] = s.m_pc + length;
}
