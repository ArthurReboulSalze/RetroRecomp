/* What the translated MC68000 steps of one instance are compiled against (retrorecomp/m68000_boards.py). Adapted from
 * native/cps1_native.h (Retro-Recomp, MIT): the same architectural ABI, under the instance's own names. */
#ifndef RR_M68000_BOARD_CPU_H
#define RR_M68000_BOARD_CPU_H
#include <stddef.h>
#include <stdint.h>
#include "m68k_decoder.h"
#include "m68000_state_helpers.h"
#include "m68000_board_instance.h"
int RR_BD(live_word)(uint32_t address,uint16_t *word);
typedef struct { uint32_t D[8], A[8]; uint16_t SR; uint32_t PC, USP; } M68KState;
extern M68KState g_cpu;
typedef enum { M68KI_OK, M68KI_HALT_UNIMPL, M68KI_HALT_GUARD, M68KI_HALT_BADADDR } M68kiStatus;
#define SR_C 1u
#define SR_V 2u
#define SR_Z 4u
#define SR_N 8u
#define SR_X 16u
#define SR_S 0x2000u
uint8_t m68k_read8(uint32_t);
uint16_t m68k_read16(uint32_t);
uint32_t m68k_read32(uint32_t);
void m68k_write8(uint32_t,uint8_t);
void m68k_write16(uint32_t,uint16_t);
void m68k_write32(uint32_t,uint32_t);
static inline uint32_t m68k_brief_index_value(uint16_t ext,uint32_t d,uint32_t a) {
    uint32_t v=ext&0x8000u?a:d;return ext&0x800u?v:(uint32_t)(int32_t)(int16_t)v;
}
extern uint32_t RR_BD(cpu_stopped),g_m68ki_bad_pc;
extern uint16_t g_m68ki_bad_op;
extern unsigned RR_BD(exception_cycles),RR_BD(trace_suppressed),RR_BD(arithmetic_cycles);
extern int RR_BD(illegal_ea),g_rte_pending;
void RR_BD(set_sr)(uint16_t);
M68kiStatus RR_BD(instruction_exception)(uint32_t*,unsigned,uint32_t,unsigned);
void RR_BD(reset_instruction)(void);
#if RR_BD_ENCRYPTED
void RR_BD(state_compare)(unsigned value,unsigned reg);
void RR_BD(state_rte)(void);
#endif
/* Instruction-boundary schedule with prefetch disabled, as the reference. */
static inline uint16_t RR_BD(operand_extension)(uint32_t pc,unsigned index,uint16_t original) {
    (void)pc;(void)index;return original;
}
/* next_pc(): Musashi reads the source of a MOVE before the extension words of its destination. Set while a native MOVE has not read its source. */
#if RR_BD_NEXT_PC
extern const M68KInstr *RR_BD(move_source);
static inline void RR_BD(move_source_done)(void) {RR_BD(move_source)=NULL;}
#else
static inline void RR_BD(move_source_done)(void) {}
#endif
static inline void RR_BD(prefetch_target)(uint32_t pc) {(void)pc;}
static inline int RR_BD(prefetch_active)(void) {return 0;}
static inline void RR_BD(cpu_idle)(unsigned clocks) {(void)clocks;}
unsigned RR_BD(multiply_clocks)(uint16_t,int);
unsigned RR_BD(divide_clocks)(uint32_t,uint16_t,int);
void RR_BD(arithmetic_phase)(unsigned,unsigned,int);
/* Branches follow the live PC, its high byte included (the rule of native/neogeo_native.h; code lookups mask to 24 bits). */
static inline void RR_BD(relocate_instruction)(M68KInstr *ins,uint32_t pc) {
    if(ins->mnemonic==MN_BRA || ins->mnemonic==MN_BSR ||
       ins->mnemonic==MN_Bcc || ins->mnemonic==MN_DBcc)
        ins->target_addr=(pc&0xff000000u)|((ins->target_addr+pc-ins->addr)&0xffffffu);
    ins->addr=pc;
}
typedef struct { M68KInstr instruction; M68kiStatus (*execute)(const M68KInstr*,uint32_t*); } RrBoardStep;
/* The step at an offset of a code region: a swept region needs no comparison, a RAM one has compared the live words. */
const RrBoardStep *RR_BD(step)(uint32_t region,uint32_t pc,uint32_t offset,unsigned available);
/* The live words the guards compare: from the bytes the board gave for this instruction, or word by word from the board. */
extern RrBoardCode RR_BD(code);
extern uint32_t RR_BD(code_pc);
static inline int RR_BD(code_word)(uint32_t pc,uint16_t *word) {
    if(RR_BD(code).bytes) {
        const uint32_t at=pc-RR_BD(code_pc);
        if(at+2u>RR_BD(code).available)return 0;
        *word=(uint16_t)(RR_BD(code).bytes[at]<<8|RR_BD(code).bytes[at+1u]);
        return 1;
    }
    return RR_BD(live_word)(pc&0xffffffu,word);
}
#endif
