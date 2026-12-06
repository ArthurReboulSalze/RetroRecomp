/* One MC68000 instance of a board: the native runner and the run function. Adapted from native/cps1_native.c (Retro-Recomp, MIT): the
 * same chained run, cycle table and SR/interrupt boundaries. Compiled once per CPU under the names of m68000_board_names.h.
 *
 * What is different from the CPS-1, on both paths alike:
 *  - run() replaces m68k_execute: an interrupt is entered at the start of a run and nothing else runs in it, also when the last instruction
 *    unmasked it; STOP ends the run; a handler can end it with the instruction in progress; no setjmp;
 *  - a bus wait is charged when its instruction ends, so that elapsed() is the instruction's start for every access it makes;
 *  - the interrupt lines are the board's: nothing here clears one. */
#ifndef RR_BD
#error "compile with -include m68000_board_names.h (retrorecomp/m68000_boards.py, cmake): GCC or Clang"
#endif
#include <stdio.h>
#include <stdlib.h>
#include <stddef.h>
#include <string.h>
#include "m68k.h"
#include "m68kcpu.h"
#include "m68kops.h"
#include "m68000_board_instance.h"
#if RR_BD_NATIVE
#include "board_step_semantics.h"
#else
uint8_t m68k_read8(uint32_t);uint16_t m68k_read16(uint32_t);uint32_t m68k_read32(uint32_t);
void m68k_write8(uint32_t,uint8_t);void m68k_write16(uint32_t,uint16_t);void m68k_write32(uint32_t,uint32_t);
#endif

#define RR_BD_DECLARE(index) RR_BOARD_CPU_ENCRYPTED(index)
RR_BD_DECLARE(RR_BD_INDEX)

static int force_reference;
static uint64_t native_instructions,interpreted_instructions;
static int budget_given,slice_ended,wait_clocks;

/* ---------------------------------------------------------------- bus */
uint8_t m68k_read8(uint32_t a) {return RR_BD(bus_read8)(a&0xffffffu);}
uint16_t m68k_read16(uint32_t a) {return RR_BD(bus_read16)(a&0xffffffu);}
uint32_t m68k_read32(uint32_t a) {uint32_t high=m68k_read16(a);return high<<16|m68k_read16(a+2);}
void m68k_write8(uint32_t a,uint8_t v) {RR_BD(bus_write8)(a&0xffffffu,v);}
void m68k_write16(uint32_t a,uint16_t v) {RR_BD(bus_write16)(a&0xffffffu,v);}
void m68k_write32(uint32_t a,uint32_t v) {m68k_write16(a,(uint16_t)(v>>16));m68k_write16(a+2,(uint16_t)v);}
unsigned m68k_read_memory_8(unsigned a) {return m68k_read8(a);}
unsigned m68k_read_memory_16(unsigned a) {return m68k_read16(a);}
unsigned m68k_read_memory_32(unsigned a) {return m68k_read32(a);}
void m68k_write_memory_8(unsigned a,unsigned v) {m68k_write8(a,(uint8_t)v);}
void m68k_write_memory_16(unsigned a,unsigned v) {m68k_write16(a,(uint16_t)v);}
void m68k_write_memory_32(unsigned a,unsigned v) {m68k_write32(a,v);}
#if RR_BD_ENCRYPTED
unsigned m68k_read_immediate_16(unsigned a) {return RR_BD(fetch16)(a&0xffffffu);}
unsigned m68k_read_immediate_32(unsigned a) {
    unsigned high=RR_BD(fetch16)(a&0xffffffu);return high<<16|RR_BD(fetch16)((a+2u)&0xffffffu);
}
unsigned m68k_read_pcrelative_8(unsigned a) {return RR_BD(fetch_relative8)(a&0xffffffu);}
unsigned m68k_read_pcrelative_16(unsigned a) {return RR_BD(fetch_relative16)(a&0xffffffu);}
unsigned m68k_read_pcrelative_32(unsigned a) {
    unsigned high=RR_BD(fetch_relative16)(a&0xffffffu);return high<<16|RR_BD(fetch_relative16)((a+2u)&0xffffffu);
}
#endif

/* The end of an instruction, or of an interrupt entry: its clocks, then the bus waits its accesses met. */
static void charge(unsigned clocks) {
    USE_CYCLES((int)clocks);
    if(wait_clocks) {USE_CYCLES(wait_clocks);wait_clocks=0;}
}

/* An answer that is no vector would enter nothing and charge nothing: it is the spurious interrupt, like a bus error in the acknowledge. */
int RR_BD(interrupt_vector)(int level) {
    const int vector=RR_BD(int_ack)(level);
    return vector==RR_BOARD_AUTOVECTOR?(int)M68K_INT_ACK_AUTOVECTOR:vector<0 || vector>255?(int)M68K_INT_ACK_SPURIOUS:vector;
}
/* Diagnostic builds: the board is told of every instruction before it runs, on both paths (a trace to compare with another emulator). */
#ifdef RR_BD_TRACE
void RR_BD(trace)(uint32_t pc);
#define TRACE(pc) RR_BD(trace)((pc)&0xffffffu)
#else
#define TRACE(pc) ((void)0)
#endif

/* ---------------------------------------------------------------- native steps */
#if RR_BD_NATIVE
M68KState g_cpu;
uint32_t RR_BD(cpu_stopped),g_m68ki_bad_pc;
uint16_t g_m68ki_bad_op;
unsigned RR_BD(exception_cycles),RR_BD(trace_suppressed),RR_BD(arithmetic_cycles);
int RR_BD(illegal_ea),g_rte_pending;
RrBoardCode RR_BD(code);
uint32_t RR_BD(code_pc);
/* D/A registers are Musashi's own; g_cpu keeps SR, PC and the inactive stack pointer while native instructions run. */
void RR_BD(set_sr)(uint16_t value) {rr_m68000_select_sr(&g_cpu.SR,&REG_A[7],&g_cpu.USP,value);}
M68kiStatus RR_BD(instruction_exception)(uint32_t *next_pc,unsigned vector,uint32_t saved_pc,unsigned cycles) {
    uint16_t sr=g_cpu.SR;RR_BD(exception_cycles)=cycles;RR_BD(cpu_stopped)=0;
    RR_BD(set_sr)((uint16_t)((sr&~0x8000u)|SR_S));
    rr_m68000_push_normal_frame(&REG_A[7],sr,saved_pc,m68k_write16);
    *next_pc=m68k_read32(vector*4u);
    RR_BD(trace_suppressed)=vector==4 || vector==8 || vector==10 || vector==11;
    return M68KI_OK;
}
/* Musashi's clock table and its data-dependent forms, never a decoder. */
static unsigned dynamic_cycles(const M68KInstr *ins) {
    unsigned op=ins->words[0],base=CYC_INSTRUCTION[op];
    switch(ins->mnemonic) {
    case MN_Bcc:return eval_cond((op>>8)&15)?10:ins->word_count==1?8:12;
    case MN_DBcc:return eval_cond((op>>8)&15)?12:(uint16_t)REG_D[op&7]==0?14:10;
    case MN_Scc:if(((ins->src_ea>>3)&7)==0)return eval_cond((op>>8)&15)?6:4;break;
    case MN_MOVEM:return base+(ins->size==M68K_SIZE_L?8u:4u)*(unsigned)interp_popcount16(ins->words[1]);
    case MN_BSET:case MN_BCLR:case MN_BCHG:
        if(((ins->src_ea>>3)&7)==0) {
            unsigned bit=ins->reg<0?ins->imm32:REG_D[ins->reg];
            if((bit&31u)<16u)return base-2u;
        }
        break;
    case MN_ASL:case MN_ASR:case MN_LSL:case MN_LSR:case MN_ROL:case MN_ROR:case MN_ROXL:case MN_ROXR:
        if(!ins->mem_shift) {
            unsigned count=op&0x20u?REG_D[(op>>9)&7]&63u:(op>>9)&7u;
            if(!(op&0x20u) && !count)count=8;
            return (ins->size==M68K_SIZE_L?8:6)+2*count;
        }
        break;
    default:break;
    }
    return base;
}
/* The board is asked where the code is at every instruction: a bank, a RAM write or an encrypted CPU's state change made by the last
 * instruction is seen here. */
static const RrBoardStep *step_at(uint32_t pc) {
    if((pc&1u) || !RR_BD(code_location)(pc&0xffffffu,&RR_BD(code)))return NULL;
    RR_BD(code_pc)=pc;
    const unsigned available=RR_BD(code).available;
    const RrBoardStep *op=RR_BD(step)(RR_BD(code).region,pc,RR_BD(code).offset,available);
    if(!op || op->instruction.byte_length>available)return NULL;
#ifdef RR_BD_VERIFY_GUARDS
    /* Debug build (never shipped): a swept step is compared with the live words too, and a difference stops the game. */
    for(unsigned n=0;n<(unsigned)op->instruction.word_count;++n) {
        uint16_t actual;
        if(!RR_BD(live_word)((pc+2*n)&0xffffffu,&actual) || actual!=op->instruction.words[n]) {
            fprintf(stderr,"[68000 %d] a native step at %06x does not match the live words\n",RR_BD_INDEX,pc&0xffffffu);
            fflush(stderr);abort();
        }
    }
#endif
    return op;
}
/* One or more native instructions from REG_PC; 0 when the first one has no step. */
#if RR_BD_NEXT_PC
const M68KInstr *RR_BD(move_source);
#endif
static int native_run(void) {
    if(force_reference)return 0;
    uint32_t pc=REG_PC;
    const RrBoardStep *op=step_at(pc);
    if(!op)return 0;
    const int chain=!FLAG_T1;
    const uint16_t mask=(uint16_t)CPU_SR_MASK;
    g_cpu.SR=(uint16_t)m68ki_get_sr();
    const uint16_t system=g_cpu.SR&0xff00u;
    uint32_t *other=FLAG_S?&REG_USP:&REG_ISP;
    g_cpu.USP=*other;
    for(;;) {
        TRACE(pc);
        g_cpu.PC=pc;
        RR_BD(cpu_stopped)=0;RR_BD(exception_cycles)=RR_BD(trace_suppressed)=RR_BD(arithmetic_cycles)=0;
        RR_BD(illegal_ea)=g_rte_pending=0;
        unsigned cost=dynamic_cycles(&op->instruction);
        REG_PC=pc+op->instruction.byte_length;REG_IR=op->instruction.words[0];
        uint32_t next_pc=pc+op->instruction.byte_length;
#if RR_BD_NEXT_PC
        RR_BD(move_source)=op->instruction.mnemonic==MN_MOVE?&op->instruction:NULL;
#endif
        M68kiStatus status=op->execute(&op->instruction,&next_pc);
        if(status!=M68KI_OK || RR_BD(illegal_ea)) {
            fprintf(stderr,"Native MC68000 %d failed at %06x / %04x: %u\n",RR_BD_INDEX,pc,REG_IR,(unsigned)status);exit(4);
        }
        ++native_instructions;
        const int mn=op->instruction.mnemonic;
        if(RR_BD(exception_cycles) || RR_BD(cpu_stopped) || RR_BD(trace_suppressed) ||
           (g_cpu.SR&0xff00u)!=system || mn==MN_MOVE_SR || mn==MN_RTE || mn==MN_STOP ||
           mn==MN_ORI_TO_SR || mn==MN_ANDI_TO_SR || mn==MN_EORI_TO_SR) {
            m68ki_set_sr_noint_nosp(g_cpu.SR);
            if(FLAG_S)REG_USP=g_cpu.USP;else REG_ISP=g_cpu.USP;
            REG_PC=next_pc;
            if(RR_BD(cpu_stopped))CPU_STOPPED|=STOP_LEVEL_STOP;
            if(RR_BD(trace_suppressed))m68ki_clear_trace();
            unsigned clocks=RR_BD(exception_cycles)?RR_BD(exception_cycles):RR_BD(arithmetic_cycles)?RR_BD(arithmetic_cycles):cost;
            charge(clocks);
            break;
        }
        g_cpu.SR&=mask;
        *other=g_cpu.USP;
        REG_PC=next_pc;
        charge(RR_BD(arithmetic_cycles)?RR_BD(arithmetic_cycles):cost);
        if(!chain || slice_ended || GET_CYCLES()<=0) {m68ki_set_sr_noint_nosp(g_cpu.SR);break;}
        pc=next_pc;
        op=step_at(pc);
        if(!op) {m68ki_set_sr_noint_nosp(g_cpu.SR);break;}
        REG_PPC=pc;
    }
    return 1;
}
#else
static int native_run(void) {return 0;}
#endif

/* ---------------------------------------------------------------- instance */
static int interrupt_pending(void) {return m68ki_cpu.nmi_pending || CPU_INT_LEVEL>FLAG_INT_MASK;}
static void init(void) {
    memset(&m68ki_cpu,0,sizeof m68ki_cpu);      /* a power-on: every run of a process starts alike */
    m68k_init();
    m68k_set_cpu_type(M68K_CPU_TYPE_68000);
    budget_given=slice_ended=wait_clocks=0;SET_CYCLES(0);
}
static void reset(void) {
#if RR_BD_ENCRYPTED
    RR_BD(state_reset)();
#endif
    m68k_pulse_reset();m68ki_cpu.nmi_pending=0;
}
static int run(int budget) {
    if(RESET_CYCLES) {int clocks=(int)RESET_CYCLES;RESET_CYCLES=0;return clocks;}
    if(CPU_STOPPED && !interrupt_pending())return budget;
    budget_given=budget;SET_CYCLES(budget);
    slice_ended=wait_clocks=0;
    if(interrupt_pending()) {m68ki_check_interrupts();charge(0);}
    else do {
        if(!native_run()) {
            ++interpreted_instructions;RR_BD(note_interpreted)(REG_PC&0xffffffu);
            TRACE(REG_PC);
            REG_PPC=REG_PC;
            REG_IR=m68ki_read_imm_16();
            m68ki_instruction_jump_table[REG_IR]();
            charge(CYC_INSTRUCTION[REG_IR]);
        }
    } while(GET_CYCLES()>0 && !slice_ended && !CPU_STOPPED && !interrupt_pending());
    const int used=budget_given-GET_CYCLES();
    SET_CYCLES(0);budget_given=0;
    return used;
}
static int elapsed(void) {return budget_given-GET_CYCLES();}
static void wait(int clocks) {wait_clocks+=clocks;}
static void give_back(void) {slice_ended=1;}
#if RR_BD_NEXT_PC
static uint32_t next_pc(void) {
#if RR_BD_NATIVE
    const M68KInstr *ins=RR_BD(move_source);
    if(ins) {
        const unsigned mode=(unsigned)ins->src_ea>>3&7u,reg=(unsigned)ins->src_ea&7u;
        return (REG_PC-ins->byte_length+(mode<5u?2u:mode==7u && reg==1u?6u:4u))&0xffffffu;
    }
#endif
    return REG_PC&0xffffffu;
}
#else
#define next_pc NULL
#endif
static void set_level(unsigned level) {m68k_set_irq(level);}
static int stopped(void) {return CPU_STOPPED!=0;}
static const m68k_register_t special[]={M68K_REG_USP,M68K_REG_ISP,M68K_REG_SR,M68K_REG_PC};
static uint32_t reg(unsigned index) {
    if(index<15u)return REG_DA[index];
    if(index==15u)return m68k_get_reg(NULL,M68K_REG_SP);
    return index<20u?m68k_get_reg(NULL,special[index-16u]):0;
}
static void set_reg(unsigned index,uint32_t value) {
    if(index<16u)REG_DA[index]=value;else if(index<20u)m68k_set_reg(special[index-16u],value);
}
/* D0-D7, A0-A6, USP, SSP, SR, PC, then stopped, the interrupt level, a pending level 7 and the clocks of a reset not yet spent. The flags go through SR:
 * the two paths keep them in different forms. */
enum { STATE_WORDS=23 };
static unsigned state_bytes(void) {return STATE_WORDS*4u;}
static void put32(uint8_t *out,uint32_t v) {for(int i=0;i<4;++i)out[i]=(uint8_t)(v>>(8*i));}
static uint32_t get32(const uint8_t *in) {return in[0]|(uint32_t)in[1]<<8|(uint32_t)in[2]<<16|(uint32_t)in[3]<<24;}
static void state_get(uint8_t *block) {
    uint32_t v[STATE_WORDS];
    for(unsigned i=0;i<15;++i)v[i]=REG_DA[i];
    for(unsigned i=0;i<4;++i)v[15+i]=m68k_get_reg(NULL,special[i]);
    v[19]=CPU_STOPPED;v[20]=CPU_INT_LEVEL;v[21]=m68ki_cpu.nmi_pending!=0;v[22]=RESET_CYCLES;
    for(unsigned i=0;i<STATE_WORDS;++i)put32(block+4*i,v[i]);
}
static int state_set(const uint8_t *block) {
    uint32_t v[STATE_WORDS];
    for(unsigned i=0;i<STATE_WORDS;++i)v[i]=get32(block+4*i);
    if((v[17]&~0xa71fu) || v[19]>STOP_LEVEL_STOP || (v[20]&~0x700u) || v[21]>1u || v[22]>1000u)return 0;
    m68ki_set_sr_noint_nosp(v[17]);
    for(unsigned i=0;i<15;++i)REG_DA[i]=v[i];
    REG_A[7]=v[17]&0x2000u?v[16]:v[15];
    if(v[17]&0x2000u)REG_USP=v[15];else REG_ISP=v[16];
    REG_PC=v[18];REG_PPC=v[18];
    CPU_STOPPED=v[19];CPU_INT_LEVEL=v[20];m68ki_cpu.nmi_pending=v[21];RESET_CYCLES=v[22];
    return 1;
}
const RrBoardCpuOps RR_BD(ops)={
    init,reset,run,elapsed,wait,give_back,set_level,interrupt_pending,stopped,state_bytes,state_get,state_set,reg,set_reg,
    &native_instructions,&interpreted_instructions,&force_reference,next_pc
};
