/* Musashi configuration of one 68000 instance of a board (staged as m68kconf.h by retrorecomp/m68000_boards.py): a plain MC68000, the
 * interrupt acknowledge, RESET and the fetches of an encrypted CPU through the board, everything else off. Adapted from
 * native/cps1_m68kconf.h. */
#ifndef M68KCONF__HEADER
#define M68KCONF__HEADER

#define OPT_OFF             0
#define OPT_ON              1
#define OPT_SPECIFY_HANDLER 2

#define M68K_COMPILE_FOR_MAME      OPT_OFF
#define M68K_EMULATE_010            OPT_OFF
#define M68K_EMULATE_EC020          OPT_OFF
#define M68K_EMULATE_020            OPT_OFF
#define M68K_EMULATE_030            OPT_OFF
#define M68K_EMULATE_040            OPT_OFF
/* An encrypted CPU fetches its instruction stream (opcodes, extension words, PC-relative operands) through views of its own. */
#if RR_BD_ENCRYPTED
#define M68K_SEPARATE_READS         OPT_ON
void RR_BD(state_compare)(unsigned value,unsigned reg);
void RR_BD(state_rte)(void);
#define M68K_CMPILD_HAS_CALLBACK    OPT_SPECIFY_HANDLER
#define M68K_CMPILD_CALLBACK(v,r)   RR_BD(state_compare)(v,r)
#define M68K_RTE_HAS_CALLBACK       OPT_SPECIFY_HANDLER
#define M68K_RTE_CALLBACK()         RR_BD(state_rte)()
#else
#define M68K_SEPARATE_READS         OPT_OFF
#define M68K_CMPILD_HAS_CALLBACK    OPT_OFF
#define M68K_CMPILD_CALLBACK(v,r)
#define M68K_RTE_HAS_CALLBACK       OPT_OFF
#define M68K_RTE_CALLBACK()
#endif
#define M68K_SIMULATE_PD_WRITES     OPT_OFF

/* The board answers the vector; an asserted line stays asserted until the board changes it. */
int RR_BD(interrupt_vector)(int level);          /* m68000_board_cpu.c: the board's answer, checked */
#define M68K_EMULATE_INT_ACK        OPT_SPECIFY_HANDLER
#define M68K_INT_ACK_CALLBACK(A)    RR_BD(interrupt_vector)(A)

#define M68K_EMULATE_BKPT_ACK       OPT_OFF
#define M68K_BKPT_ACK_CALLBACK()    0
#define M68K_EMULATE_TRACE          OPT_OFF
void RR_BD(reset_instruction)(void);
#define M68K_EMULATE_RESET          OPT_SPECIFY_HANDLER
#define M68K_RESET_CALLBACK()       RR_BD(reset_instruction)()
#define M68K_TAS_HAS_CALLBACK       OPT_OFF
#define M68K_TAS_CALLBACK()         1
#define M68K_ILLG_HAS_CALLBACK      OPT_OFF
#define M68K_ILLG_CALLBACK(opcode)  0
#define M68K_EMULATE_FC             OPT_OFF
#define M68K_SET_FC_CALLBACK(A)
#define M68K_MONITOR_PC             OPT_OFF
#define M68K_SET_PC_CALLBACK(A)
#define M68K_INSTRUCTION_HOOK       OPT_OFF
#define M68K_INSTRUCTION_CALLBACK(pc)
#define M68K_EMULATE_PREFETCH       OPT_OFF
#define M68K_EMULATE_ADDRESS_ERROR  OPT_OFF
#define M68K_LOG_ENABLE             OPT_OFF
#define M68K_LOG_1010_1111          OPT_OFF
#define M68K_LOG_FILEHANDLE         stderr
#define M68K_EMULATE_PMMU           OPT_OFF

#if defined(__x86_64__) || defined(_M_X64) || __SIZEOF_LONG__+0 == 8
#define M68K_USE_64_BIT  OPT_ON
#else
#define M68K_USE_64_BIT  OPT_OFF
#endif

#endif /* M68KCONF__HEADER */
