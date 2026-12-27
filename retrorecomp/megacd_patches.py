"""Our changes of the pinned Mega-CD engine: anchored text replacements of the staged copy, never a fork (docs/MEGACD.md, docs/UPSTREAMS.md).

Each patch is (file, text of the engine, our text, how often the text occurs, what showed it). A pinned engine whose text moved is refused, not patched
blindly (megacd_engine.stage). "ares" below is the Mega-CD of the ares emulator (ISC), read as the reference.

Three families: what a game of the gate showed, the 50 Hz machine (chosen by RR_MEGACD_PAL when the game is compiled, one zone per game), and what the
engine answered by stopping the game, which is now a behaviour, counted when the conversion must see it. What stays a stop: an unreadable disc, a
program that runs out of memory (nothing to run there), an instruction the interpreter does not know, a wait nobody can end, a second address error
while the first is taken (the 68000 halts there too).
"""
from __future__ import annotations

import re

from .m68000_state_rules import RULES

CD = 'runner/cd/'
OPS = CD + 'm68k_floor_ops.inc'
VDP = 'external/segagenesisrecomp/runner/video/genesis_vdp.c'
VDP_H = 'external/segagenesisrecomp/runner/video/genesis_vdp.h'
DECODER = 'external/segagenesisrecomp/external/m68k-recomp-core/common/m68k_decoder.c'
BUS = 'external/segagenesisrecomp/runner/video/genesis_bus.c'
STEP_H = 'external/segagenesisrecomp/external/m68k-recomp-core/runtime/m68k_step.h'
STEP_C = STEP_H[:-1] + 'c'

LUNAR = 'Lunar Eternal Blue: the main 68000 reads word RAM the CD unit holds, and the run stopped'
TABLES = 'Rolling Thunder 2 (Mega Drive): the status bar, in the window plane, read $800 too high'
BATMAN = 'Batman Returns: the interrupt handler of the CD controller ran again until it overwrote its stack'
SNATCHER = 'Snatcher: polls the blanking flag that its own interrupt handler always consumed first'
FINAL_FIGHT = 'Final Fight CD: a track jump took 2 s, and the old position was reported during it'
FINAL_FIGHT_EU = 'Final Fight CD (Europe, BIOS 1.00): the introduction stayed black, its script read a time from before a track jump of 1.1 s'
MADDOG = 'Mad Dog McCree: waits for a place in the line on the H counter, which only knew 0 and 128, before it writes its colours'
GUN = 'the light guns of port 2 (native/gun16.c): nothing in a game without one'
PAL = 'European BIOS 1.00: a 50 Hz machine (no European disc tried yet)'
FILL = ('Japanese BIOS 1.00 (first Mega-CD): its control panel clears the VRAM with a 64 KiB fill and waits on the busy flag before its first word in '
        'word RAM; the fill ended at once, the word landed before the CD unit switched to 1M mode, and the panel took no button')
DROPPED = 'the VDP stored a word sent under a read command; Knuckles\' Chaotix (32X, the same chip) showed a wrong cell'
FIFTH = 'the six-button pad gave its extra buttons and terminator past the fourth pulse: a game took that for no controller'
LATER = 'the review of the 68000 of 22 December 2026: the authored vectors of words that are no 68000 instruction (tools/megacd_m68000_vectors.py)'
TAS = ('Gargoyles and Ex-Mutants (Mega Drive): the console\'s bus does not complete the write of TAS; MAME 0.289 and ares both take it from the '
       'console\'s 68000 and leave it to the CD unit\'s')
COUNTER = ('The Terminator: starts at $FFFF0600 and clears its memory from an address taken from the program counter up to a sign-extended one; the '
           'counter was cut to 24 bits, the two never met and the loop erased the BIOS\'s interrupt table')
GRANT = ('The Terminator: asks for the sound Z80\'s bus while that Z80 is held in reset and waits for the « not granted » a console answers then '
         '(measured on MAME 0.289 with an authored cartridge); the engine granted it, and the game waited forever')
VECTORS = 'the independent 68000 vectors (tools/megacd_m68000_vectors.py)'
STOPS = 'stopped the game; no game of the gate needed it'
Z80 = 'the sound Z80 is the piece the arcade boards share (native/megacd_machine/megacd_z80.c), not the generated ABI of the engine'

WAIT_WORD = '            if(segacd_sub_runnable(s))return SEGACD_WAIT;\n'
BANKED = '            p=s->prg+(size_t)s->prg_bank*0x20000u+a-0x020000u;\n        }\n    } else {\n'
WORD8 = '    SegaCDResult result = word_address(s, cpu, a, &offset, &dot);\n'
WORD16 = '    SegaCDResult result=word_address(s,cpu,a,&offset,&dot);\n'
REFUSED = '    if(b->cpu==SEGACD_SUB || main_cd_port(a) || !c->host_main.'
ANSWERED = ('read8', '*v=0xFF;'), ('read16', '*v=0xFFFFu;'), ('write8', ''), ('write16', '')

SEEK = '''/* How far from the hub a sector lies, over the width of the data zone, in 1/65536 (a spiral from 24 mm to 58 mm that holds 344,250 sectors). Integers
 * only: the same on every PC. A seek takes 11 periods of 1/75 s to settle and up to 112.5 more for the distance (the constants of ares). */
static uint32_t seek_position(int32_t lba)
{
    uint64_t sector=(uint64_t)((int64_t)lba+7500),inner=576u,outer=3364u;            /* square millimetres */
    return (uint32_t)(isqrt64((inner<<32)+((outer-inner)*sector<<32)/344250u)/34u);
}
static uint64_t seek_clocks(int32_t from,int32_t to)
{
    uint32_t a=seek_position(from),b=seek_position(to),delta=a>b?a-b:b-a;
    uint64_t intervals=11u+((uint64_t)delta*225u/2u>>16);
    return intervals*CLOCK/75u;
}
'''



def _rule(text: str) -> str:
    """A rule of the shared 68000 module in the words of this engine's interpreter: the same code with a context and other names for the flags."""
    return re.sub(r'\bSR_(?=[A-Z]\b)', 'M68KF_SR_', text).replace('do_bcd(const', 'do_bcd(M68kStepContext *ctx, const').replace('flags_sub(', 'flags_sub(ctx, ')


# The 68000's bit instructions with the bit number in a register: 2 clocks less when a bit of the low word changes, and BTST on an immediate.
SCC = '    case MN_Scc:\n        if((ins.src_ea>>3)==0)ctx->charge=eval_cond(ctx,(ins.words[0]>>8)&15)?6u:4u;\n        break;\n'
BITS = ('''    case MN_BCHG:case MN_BCLR:case MN_BSET:
        if(ins.reg>=0 && (ins.src_ea>>3)==0 && (g_cpu.D[ins.reg]&31u)<16u)ctx->charge-=2u;
        break;
    case MN_BTST:
        if(ins.reg>=0 && ins.src_ea==0x3C)ctx->charge=10u;
        break;
''')

# The clocks of a multiplication or a division depend on its operands; the project's other 68000 share the two functions (native/md_prefetch.inc), and
# `megacd_engine.stage` puts their text where this line stands. CHK: the flags and the clocks MAME's chip gives.
CLOCKS = '/* the clocks of MULU, MULS, DIVU and DIVS: native/md_prefetch.inc */\n'
# The words that are an instruction of the 68000: `megacd_engine.stage` puts the text of native/md_exception_decode.h where this line stands.
WORDS = '/* the instruction set of the 68000: native/md_exception_decode.h */\n'
EXTRA = 'm68k_68000_operand_cycles((unsigned)ins->src_ea,0)'
MULU = '        uint32_t source = read_ea(ctx, ins, ins->src_ea, M68K_SIZE_W, &er) & 0xFFFFu;\n'
MULS = ('        int32_t source = (int32_t)(int16_t)(read_ea(ctx, ins, ins->src_ea,\n'
        '                                                   M68K_SIZE_W, &er) & 0xFFFFu);\n')
CHK = ('''        ctx->charge=10u+extra;
        if(value<0){g_cpu.SR|=8;m68k_step_exception(ctx,6,next,40u+extra);}
        else if(value>bound){g_cpu.SR&=0xFFF7u;m68k_step_exception(ctx,6,next,40u+extra);}
''', '''        ctx->charge=10u+extra;g_cpu.SR&=0xFFF0u;
        if(!value)g_cpu.SR|=4;
        if(value<0)g_cpu.SR|=8;
        if(value>bound || value<0)m68k_step_exception(ctx,6,next,(value>bound || (int32_t)value-bound<-32768?38u:40u)+extra);
''')

# The 68000's program counter has 32 bits, of which the bus shows 24. The engine finds its code by the 24; the top byte is kept beside them (in a byte the
# structure left empty: its size and every offset stay) and comes back wherever a program can see it: a pushed address, LEA, PEA, JMP and JSR from the
# counter. It changes when a full address is loaded (a jump, a return, an exception), and a branch or the next instruction keeps it.
REGISTERS = '    uint16_t SR;\n    uint32_t PC, USP;\n} M68kStepRegisters;\n'
WHOLE = '''    uint16_t SR;
    uint8_t PCH;                                         /* bits 24 to 31 of the program counter */
    uint32_t PC, USP;
} M68kStepRegisters;
static inline uint32_t rr_whole_pc(const M68kStepRegisters *r,uint32_t pc){return (uint32_t)r->PCH<<24|(pc&0xFFFFFFu);}
static inline void rr_load_pc(M68kStepRegisters *r,uint32_t pc){r->PCH=(uint8_t)(pc>>24);r->PC=pc&0xFFFFFFu;}
'''
RELATIVE = ('''                  return (uint32_t)((int32_t)pc + (int32_t)d16); }
''', '''                  return (uint32_t)(pc + xv + (int32_t)d8); }
''')

ADDRESS_ERROR = '''static M68kStepResult rr_address_error(SegaCDCoordinator *c,unsigned which)
{
    M68kStepContext *cpu=&c->cpu[which];M68kStepState *s=&cpu->state;
    uint16_t sr=s->regs.SR,status=(uint16_t)(0x10u|((sr&0x2000u)?5u:1u));
    uint32_t pc=s->regs.PC,address=s->fault_address;
    if(sr&0x2000u?(s->regs.A[7]&1u):(s->ssp&1u))return M68K_STEP_ADDRESS_ERROR;    /* the 68000 halts */
    s->fault=0;++c->address_errors[which];
    m68k_step_set_sr(cpu,(uint16_t)((sr|0x2000u)&0x7FFFu));
    s->regs.A[7]-=4;m68k_step_write32(cpu,s->regs.A[7],rr_whole_pc(&s->regs,pc));
    s->regs.A[7]-=2;m68k_step_write16(cpu,s->regs.A[7],sr);
    s->regs.A[7]-=2;m68k_step_write16(cpu,s->regs.A[7],s->fault_opcode);
    s->regs.A[7]-=4;m68k_step_write32(cpu,s->regs.A[7],address);
    s->regs.A[7]-=2;m68k_step_write16(cpu,s->regs.A[7],status);
    rr_load_pc(&s->regs,m68k_step_read32(cpu,12));s->stopped=0;s->exception_vector=3;s->cycles+=50;
    if(s->regs.PC&1u)s->fault=M68K_STEP_ADDRESS_ERROR;
    return (M68kStepResult)s->fault;
}
'''

IRQ_LEVEL = '''/* Level 5 follows the controller's line: raised once per event while the program enables it, lowered with the line. */
static void raise_level(SegaCD *s,unsigned level){s->irq_pending|=(uint8_t)(s->irq_mask&(1u<<level));}
static void cdc_line(SegaCD *s,int event)
{
    unsigned line=segacd_cdc_irq(&s->cdc);
    if(line&&(!s->cdc_line||event))raise_level(s,5);
    if(!line)s->irq_pending&=(uint8_t)~32u;
    s->cdc_line=(uint8_t)line;
}
unsigned segacd_irq_level(const SegaCD *s)
{
    cdc_line((SegaCD *)s,0);
    unsigned pending = s->irq_mask & s->irq_pending;
'''


MAIN_NTSC = 'enum { MAIN_DENOM=53693175,MAIN_NUMER=87500000 };'
Z80_NTSC = 'enum { Z80_NUMER=187500000, Z80_DENOM=53693175 };'


def _both(ntsc: str) -> str:
    return f'#if RR_MEGACD_PAL\n{ntsc.replace("53693175", "53203424")}\n#else\n{ntsc}\n#endif'


PATCHES = (
    # ------------------------------------------------------------------ memory the other processor holds
    (CD + 'segacd.c', '            if (segacd_sub_runnable(s)) return SEGACD_WAIT;\n            *v = s->prg[',
     '            if (segacd_sub_runnable(s)) { *v = 0xFF; return SEGACD_OK; }\n            *v = s->prg[', 1, LUNAR),
    (CD + 'segacd.c', WAIT_WORD + BANKED + '        if(a<SEGACD_PRG_BYTES)p=s->prg+a;',
     '            if(segacd_sub_runnable(s)){*v=0xFFFFu;return SEGACD_OK;}\n' + BANKED + '        if(a<SEGACD_PRG_BYTES)p=s->prg+a;', 1, LUNAR),
    (CD + 'segacd.c', '            if (segacd_sub_runnable(s)) return SEGACD_WAIT;\n            s->prg[',
     '            if (segacd_sub_runnable(s)) return SEGACD_OK;\n            s->prg[', 1, LUNAR),
    (CD + 'segacd.c', WAIT_WORD + BANKED + '        if(a<SEGACD_PRG_BYTES) {',
     '            if(segacd_sub_runnable(s))return SEGACD_OK;\n' + BANKED + '        if(a<SEGACD_PRG_BYTES) {', 1, LUNAR),
    (CD + 'segacd.c', WORD8 + '    if (result != SEGACD_OK) return result;\n    *v = dot',
     WORD8 + '    if (result == SEGACD_WAIT) { *v = 0xFF; return SEGACD_OK; }\n    if (result != SEGACD_OK) return result;\n    *v = dot', 1, LUNAR),
    (CD + 'segacd.c', WORD16 + '    if(result!=SEGACD_OK)return result;\n    if(dot) {\n        unsigned packed',
     WORD16 + '    if(result==SEGACD_WAIT){*v=0xFFFFu;return SEGACD_OK;}\n    if(result!=SEGACD_OK)return result;\n    if(dot) {\n        unsigned packed', 1, LUNAR),
    (CD + 'segacd.c', WORD8 + '    if (result != SEGACD_OK) return result;\n    /* Hardware p54',
     WORD8 + '    if (result == SEGACD_WAIT && cpu == SEGACD_MAIN) return SEGACD_OK;\n    if (result != SEGACD_OK) return result;\n    /* Hardware p54', 1, LUNAR),
    (CD + 'segacd.c', WORD16 + '    if(result!=SEGACD_OK)return result;\n    if(dot) {\n        unsigned mode',
     WORD16 + '    if(result==SEGACD_WAIT&&cpu==SEGACD_MAIN)return SEGACD_OK;\n    if(result!=SEGACD_OK)return result;\n    if(dot) {\n        unsigned mode', 1, LUNAR),

    # ------------------------------------------------------------------ interrupts of the CD unit: raised by an event, lowered by the acknowledge
    (CD + 'segacd.h', '    uint32_t sub_reset_generation;\n',
     "    uint32_t sub_reset_generation;\n    uint8_t cdc_line;                  /* Retro-Recomp: the CD controller's interrupt line as last seen */\n"
     '    uint32_t cdda_faults;              /* Retro-Recomp: CD audio sectors or samples that could not be played */\n', 1, BATMAN),
    (CD + 'segacd.c', 'unsigned segacd_irq_level(const SegaCD *s)\n{\n    unsigned pending = s->irq_mask & (s->irq_pending | (segacd_cdc_irq(&s->cdc)?32u:0u));\n',
     IRQ_LEVEL, 1, BATMAN),
    (CD + 'segacd.c', '            s->irq_pending|=1u<<1;\n', '            raise_level(s,1);\n', 1, BATMAN),
    (CD + 'segacd.c', 'deliver_sector,&delivery))s->irq_pending|=1u<<4;', 'deliver_sector,&delivery))raise_level(s,4);', 1, BATMAN),
    (CD + 'segacd.c', '            s->irq_pending |= 1u << 3;\n', '            raise_level(s,3);\n', 1, BATMAN),
    (CD + 'segacd.c', 'typedef struct {SegaCD *cd;const SegaCDIO *io;} SectorDelivery;\n',
     'static void cdc_line(SegaCD *,int);\nstatic void raise_level(SegaCD *,unsigned);\ntypedef struct {SegaCD *cd;const SegaCDIO *io;} SectorDelivery;\n', 1, BATMAN),
    (CD + 'segacd.c', '        segacd_cdc_sector(&s->cdc,raw,status==SEGACD_SECTOR_MODE1_OK);\n',
     '        segacd_cdc_sector(&s->cdc,raw,status==SEGACD_SECTOR_MODE1_OK||status==SEGACD_SECTOR_UNSUPPORTED_MODE);\n        cdc_line(s,1);\n', 1, BATMAN),

    # ------------------------------------------------------------------ the vertical interrupt, 588 master clocks (137 of the CD unit's) after its flag
    (CD + 'machine.h', '    unsigned width,height,irq4,irq6;\n',
     '    unsigned width,height,irq4,irq6;\n    uint64_t vint_due;                 /* Retro-Recomp: when the vertical interrupt follows its flag */\n'
     '    uint64_t z80_drop;                 /* Retro-Recomp: when the line of the Z80 falls again, one line later */\n    uint8_t vint_main;\n', 1, SNATCHER),
    (CD + 'machine.c', '    m->width=320;m->height=224;\n', '    m->width=320;m->height=224;m->vint_due=m->z80_drop=UINT64_MAX;\n', 1, SNATCHER),
    (CD + 'machine.c', 'static uint64_t next_host_event(void *u)\n{return line_deadline(((SegaCDMachine*)u)->line);}',
     'enum { RR_VINT_DELAY=137 };\nstatic uint64_t next_host_event(void *u)\n'
     '{SegaCDMachine*m=u;uint64_t next=line_deadline(m->line);if(m->vint_due<next)next=m->vint_due;return m->z80_drop<next?m->z80_drop:next;}', 1, SNATCHER),
    (CD + 'machine.c', '        if(irq&GVDP_IRQ_VBLANK){m->irq6=1;segacd_z80_irq(&m->z80);}\n',
     '        if((int)line==gvdp_screen_height(&m->vdp)){m->vint_due=line_deadline(m->line)+RR_VINT_DELAY;m->vint_main=(irq&GVDP_IRQ_VBLANK)!=0;}\n', 1, SNATCHER),
    (CD + 'machine.c', '    segacd_coordinator_main_irq(&m->coordinator,m->irq6?6u:m->irq4?4u:0u);\n',
     # the line of the Z80 rises at every blanking, whatever the VDP's register says, and falls one line later (ares: the same)
     '    if(m->vint_due<=clock){m->z80_drop=line_deadline(m->line);m->vint_due=UINT64_MAX;if(m->vint_main)m->irq6=1;segacd_z80_irq(&m->z80);}\n'
     '    if(m->z80_drop<=clock){m->z80_drop=UINT64_MAX;rr_megacd_z80_irq(0);}\n'
     '    segacd_coordinator_main_irq(&m->coordinator,m->irq6?6u:m->irq4?4u:rr16_md_gun_pending()?2u:0u);\n', 1, SNATCHER),

    # ------------------------------------------------------------------ the light guns: the sensor's interrupt (level 2) and the HV counter, which says the beam's place or the sensor's
    (CD + 'machine.c', '        if(irq&GVDP_IRQ_HBLANK)m->irq4=1;\n', '        if(irq&GVDP_IRQ_HBLANK)m->irq4=1;\n        rr16_md_gun_line((int)line);\n', 1, GUN),
    (CD + 'machine.c', 'if(level==4)m->irq4=0;return', 'if(level==4)m->irq4=0;if(level==2)rr16_md_gun_irq_begin();else rr16_md_gun_irq_end();return', 1, GUN),
    (VDP, 'return (uint16_t)(((v->scanline & 0xFF) << 8) | (v->in_hblank ? 0x00 : 0x80));',
     'return rr_megacd_hv((v->reg[1] & 8) != 0, MODE4_H40(v));', 1, MADDOG),
    (VDP, '#include "genesis_vdp.h"\n', '#include "genesis_vdp.h"\n#include "megacd_gun.h"\n', 1, GUN),

    # ------------------------------------------------------------------ the drive: the seek, and what it reports during one
    (CD + 'cdd.c', 'static void execute(SegaCDDrive*d)\n{', SEEK + 'static void execute(SegaCDDrive*d)\n{', 1, FINAL_FIGHT),
    (CD + 'cdd.c', '        unsigned distance=(unsigned)abs(target-d->lba);\n', '', 1, FINAL_FIGHT),
    (CD + 'cdd.c', '        d->seek_deadline=d->cycles+CLOCK/10+(uint64_t)distance*CLOCK/(75u*1000u);\n',
     '        d->seek_deadline=d->cycles+seek_clocks(d->lba,target);d->lba=target;\n', 1, FINAL_FIGHT),
    (CD + 'cdd.c', '        d->status=SEEK;d->scan=0;d->report=2;d->report_valid=1;reply(d,0);return;\n',
     '        d->status=SEEK;d->scan=0;d->report=2;d->report_valid=1;reply(d,0);\n'
     '        memset(d->rx+2,0,7);d->rx[1]=15;d->rx[9]=checksum(d->rx);return;\n', 1, FINAL_FIGHT),

    # The track jump (command 10) comes before a seek that counts the whole distance (the BIOS 1.00 sends both): it moves nothing and ends with the next
    # period of the drive. ares and Genesis Plus GX: the same; the engine moved the head turn by turn, then the seek counted the way again.
    (CD + 'cdd.c', '        cancel_track_skip(d);d->scan=0;d->seek_deadline=0;\n        d->track_skip_inward=',
     '        cancel_track_skip(d);d->scan=0;\n'
     '        if(count) {\n            d->seek_target=d->lba;d->after_seek=PAUSE;d->seek_deadline=d->cycles+CLOCK/75;d->status=TRACKING;reply(d,0);\n'
     '            memset(d->rx+2,0,7);d->rx[1]=15;d->rx[9]=checksum(d->rx);return;\n        }\n'
     '        d->seek_deadline=0;\n        d->track_skip_inward=', 1, FINAL_FIGHT_EU),

    # ------------------------------------------------------------------ 50 Hz: the clock and the lines of the Mega Drive side; the CD unit has its own crystal
    (CD + 'machine.c', '53693175u', '(uint64_t)RR_MASTER', 5, PAL),
    (CD + 'machine.c', '53693174u', '(uint64_t)(RR_MASTER-1)', 1, PAL),
    (CD + 'machine.c', '262u', '(unsigned)RR_LINES', 5, PAL),
    (CD + 'machine.c', '261u', '(unsigned)(RR_LINES-1)', 1, PAL),
    (CD + 'machine.c', '#include "machine.h"\n',
     '#include "machine.h"\n#include "megacd_z80.h"\n#include "gun16.h"\n#if RR_MEGACD_PAL\nenum { RR_MASTER=53203424, RR_LINES=313 };\n#else\nenum { RR_MASTER=53693175, RR_LINES=262 };\n#endif\n', 1, PAL),
    (CD + 'segacd_coordinator.c', MAIN_NTSC, _both(MAIN_NTSC), 1, PAL),
    # The YM2612's timers rebuild their time from the number of the frame: with 262 lines in a frame of 313 it went back at each frame and they ran 16 % slow.
    (BUS, '(262ull * 3420ull)', '((RR_MEGACD_PAL ? 313ull : 262ull) * 3420ull)', 1, PAL),
    (CD + 'z80_native.c', Z80_NTSC, _both(Z80_NTSC), 1, PAL),
    (VDP, '    uint16_t s = 0x3400;                 /* open-bus pattern in the high bits  */\n',
     '    uint16_t s = 0x3400;                 /* open-bus pattern in the high bits  */\n#if RR_MEGACD_PAL\n    s |= 1;                              /* PAL */\n#endif\n', 1, PAL),

    # ------------------------------------------------------------------ the VDP: the bits of the window's and the sprites' table each width ignores (MAME, Genesis Plus GX)
    (VDP, '(uint16_t)((REG_WINDOW_NT(v) & 0x3E) << 10)', '(uint16_t)((REG_WINDOW_NT(v) & 0x3C) << 10)', 1, TABLES),
    (VDP, '(uint16_t)((REG_WINDOW_NT(v) & 0x3F) << 10)', '(uint16_t)((REG_WINDOW_NT(v) & 0x3E) << 10)', 1, TABLES),
    (VDP, '(uint16_t)((REG_SPRITE_NT(v) & 0x7F) << 9)', '(uint16_t)((REG_SPRITE_NT(v) & (MODE4_H40(v) ? 0x7E : 0x7F)) << 9)', 1, TABLES),

    # A VRAM fill takes time: 17 bytes in a displayed line, 204 in the blanking or with the display off (H40), 15 and 166 (H32): the per-frame totals of
    # the MegaDrive wiki's VDP page (3808 / 7752 and 3360 / 6308 bytes at 60 Hz). The 68000 is not halted; the status says busy until the last byte.
    # The bytes still land at once (the picture of a fill under display is not modelled); the counter sits in the structure's padding, its size unchanged.
    # The fill that ends at once stays the reference: compile with RR_MEGACD_INSTANT_FILL=1 (the engine as pinned, byte for byte in its behaviour).
    (VDP_H, '    uint8_t  dma_fill_pending;\n',
     '    uint8_t  dma_fill_pending;\n    uint32_t rr_fill_left;                     /* Retro-Recomp: bytes a VRAM fill still writes (busy) */\n', 1, FILL),
    (VDP, '    uint32_t len = dma_length(v);\n    uint8_t fill = (uint8_t)(value >> 8);\n',
     '    uint32_t len = dma_length(v);\n    uint8_t fill = (uint8_t)(value >> 8);\n#if !RR_MEGACD_INSTANT_FILL\n    v->rr_fill_left = len;\n    v->dma_active = 1;\n#endif\n', 1, FILL),
    (VDP, '    v->dma_fill_pending = 0;\n    s_pending_68k_stall = 0;\n',
     '    v->dma_fill_pending = 0;\n    v->rr_fill_left = 0;\n    s_pending_68k_stall = 0;\n', 1, FILL),
    (VDP, '    v->scanline = (uint16_t)line;\n\n',
     '    v->scanline = (uint16_t)line;\n'
     '    if (v->rr_fill_left) {\n'
     '        unsigned blank = line >= active_h || !MODE2_DISPLAY_ON(v);\n'
     '        uint32_t step = MODE4_H40(v) ? (blank ? 204u : 17u) : (blank ? 166u : 15u);\n'
     '        v->rr_fill_left = v->rr_fill_left > step ? v->rr_fill_left - step : 0;\n'
     '        if (!v->rr_fill_left) v->dma_active = 0;\n'
     '    }\n\n', 1, FILL),

    # A data word sent under a read or undefined command changes no memory (ares and MAME drop it); the address still steps, as in ares.
    (VDP, '        default:              vram_write_word(v, v->address, value); break;\n', '        default:              break;\n', 1, DROPPED),
    (VDP, '        default:               vram_write_word(v, v->address, value); break;\n', '        default:               break;\n', 1, DROPPED),

    # The six-button pad's fifth pulse and later: ordinary, as on the Mega Drive (retrorecomp/megadrive_multitap.py). The counter restarts each frame here.
    (BUS, '            if (c >= 3)                        /* ?1CB MXYZ (extras)           */',
     '            if (c == 3)                        /* ?1CB MXYZ (extras)           */', 1, FIFTH),
    (BUS, '(b->z80_busreq ? 0x0000 : 0x0100)', '(b->z80_busreq && b->z80_reset_off ? 0x0000 : 0x0100)', 2, GRANT),
    (BUS, '        if (c >= 4)                            /* ?0SA1111 (terminator)        */',
     '        if (c == 4)                            /* ?0SA1111 (terminator)        */', 1, FIFTH),

    # ------------------------------------------------------------------ the 68000: LINK and UNLK on A7, NEGX, the decimal instructions, the bit instructions' clocks
    *((OPS, _rule(old), _rule(new), 1, VECTORS) for old, new in RULES.values()),
    # ------------------------------------------------------------------ the whole program counter
    (STEP_H, REGISTERS, WHOLE, 1, COUNTER),
    (STEP_C, '    c->state.regs.PC=m68k_step_read32(c,4)&0xFFFFFFu;\n', '    rr_load_pc(&c->state.regs,m68k_step_read32(c,4));\n', 1, COUNTER),
    (STEP_C, 'm68k_step_write32(c,c->state.regs.A[7],pc);', 'm68k_step_write32(c,c->state.regs.A[7],rr_whole_pc(&c->state.regs,pc));', 1, COUNTER),
    (STEP_C, '    c->state.regs.PC=m68k_step_read32(c,(vector&255)*4)&0xFFFFFFu;\n', '    rr_load_pc(&c->state.regs,m68k_step_read32(c,(vector&255)*4));\n', 1, COUNTER),
    (STEP_C, '    c->state.regs.PC=pc&0xFFFFFFu;\n', '    rr_load_pc(&c->state.regs,pc);\n', 1, COUNTER),
    (CD + 'm68k_floor.c', 'g_cpu.PC=m68k_read32(g_cpu.A[7])&0xFFFFFFu;', 'rr_load_pc(&g_cpu,m68k_read32(g_cpu.A[7]));', 1, COUNTER),
    (CD + 'm68k_floor.c', 'g_cpu.PC=pc&0xFFFFFFu;', 'rr_load_pc(&g_cpu,pc);', 1, COUNTER),
    (CD + 'm68k_floor.c', 'push32(ctx,next);', 'push32(ctx,rr_whole_pc(&g_cpu,next));', 2, COUNTER),
    (CD + 'm68k_floor.c', 'uint32_t target=addr_ea(ctx,ins,ins->src_ea,&er)&0xFFFFFFu;', 'uint32_t target=addr_ea(ctx,ins,ins->src_ea,&er);', 1, COUNTER),
    (CD + 'm68k_floor.c', 'g_cpu.PC=target;', 'rr_load_pc(&g_cpu,target);', 1, COUNTER),
    *((OPS, text, text.replace('pc +', 'rr_whole_pc(&g_cpu,pc) +'), 1, COUNTER) for text in RELATIVE),
    (CD + 'm68k_floor.c', SCC, SCC + BITS, 1, VECTORS),
    (CD + 'm68k_floor.c', '#include "m68k_floor_ops.inc"\n', CLOCKS + '#include "m68k_floor_ops.inc"\n', 1, VECTORS),
    (OPS, MULU, MULU + f'        ctx->charge = rr_multiply_clocks((uint16_t)source, 0) + {EXTRA};\n', 1, VECTORS),
    (OPS, MULS, MULS + f'        ctx->charge = rr_multiply_clocks((uint16_t)source, 1) + {EXTRA};\n', 1, VECTORS),
    (CD + 'm68k_floor.c', '    ctx->charge=(ins->mnemonic==MN_DIVU?140u:158u)+extra;\n',
     '    ctx->charge=rr_divide_clocks(g_cpu.D[ins->reg],source,ins->mnemonic==MN_DIVS)+extra;\n', 1, VECTORS),
    (CD + 'm68k_floor.c', *CHK, 1, VECTORS),

    # A word the decoder reads as an instruction of a later CPU, or of none, is the illegal instruction (vector 4), as on every 68000 of the project; a word it
    # does not name stays a miss.
    (DECODER, 'bool m68k_decode_68000(const GenesisRom *rom, uint32_t addr, M68KInstr *out) {\n', WORDS +
     'bool m68k_decode_68000(const GenesisRom *rom, uint32_t addr, M68KInstr *out) {\n', 1, LATER),
    (DECODER, '    return m68k_decode(rom,addr,out);\n}\n\nbool m68k_is_terminator(',
     '    if (!m68k_decode(rom,addr,out)) return false;\n'
     '    if (out->mnemonic != MN_OTHER && !rr_md_mc68000_word(word)) {\n'
     '        memset(out, 0, sizeof *out);\n'
     '        out->addr=addr;out->words[0]=word;out->word_count=1;out->byte_length=2;\n'
     '        out->size=M68K_SIZE_NONE;out->mnemonic=MN_ILLEGAL;out->reg=-1;\n'
     '    }\n    return true;\n}\n\nbool m68k_is_terminator(', 1, LATER),

    # TAS on memory: the console's 68000 loses the write, as on the Mega Drive (its clocks stay); the CD unit's 68000 has its own bus and keeps it.
    (STEP_H, '    unsigned block_stop;\n} M68kStepContext;\n',
     '    unsigned block_stop;\n    unsigned tas_write_lost;  /* Retro-Recomp: set for the console\'s 68000, whose bus does not complete the write of TAS */\n} M68kStepContext;\n', 1, TAS),
    (CD + 'segacd_coordinator.c', 'm68k_step_init(&c->cpu[n],&bus,&c->binding[n]);\n',
     'm68k_step_init(&c->cpu[n],&bus,&c->binding[n]);c->cpu[n].tas_write_lost=n==SEGACD_MAIN;\n', 1, TAS),
    (OPS, '        write_ea_ex(ctx, ins, ins->src_ea, M68K_SIZE_B, &er, v | 0x80u, 1);\n',
     '        if (!ctx->tas_write_lost || ((ins->src_ea >> 3) & 7) == 0) write_ea_ex(ctx, ins, ins->src_ea, M68K_SIZE_B, &er, v | 0x80u, 1);\n'
     '        else if (((ins->src_ea >> 3) & 7) == 3) g_cpu.A[ins->src_ea & 7] += (ins->src_ea & 7) == 7 ? 2u : 1u;\n', 1, TAS),
    # ------------------------------------------------------------------ what stopped the game
    # A register or an address nothing answers: open bus on a read, nothing on a write (ares: the same), counted per processor.
    (CD + 'segacd_coordinator.h', '    uint64_t native_steps[2],floor_steps[2];\n',
     '    uint64_t native_steps[2],floor_steps[2];\n    uint64_t open_bus[2],address_errors[2];  /* Retro-Recomp: counted behaviours */\n', 1, STOPS),
    *((CD + 'segacd_coordinator.c', f'{REFUSED}{access})return M68K_BUS_FAULT;\n',
       f'{REFUSED}{access}){{++c->open_bus[b->cpu];{answer}return M68K_BUS_OK;}}\n', 1, STOPS) for access, answer in ANSWERED),
    (CD + 'segacd_coordinator.c', '        if(main_cd_port(op->address))return M68K_STEP_BUS_ERROR;\n',
     '        if(main_cd_port(op->address)){++c->open_bus[0];if(!op->write)op->value=0xFF;return M68K_STEP_OK;}\n', 1, STOPS),
    # The priority mode the manual forbids: the write is ignored (ares: the same).
    (CD + 'segacd.c', '    if (mode == 3) return SEGACD_UNMAPPED; /* prohibited by hardware contract */\n', '    if (mode == 3) return SEGACD_OK;\n', 1, STOPS),
    (CD + 'segacd.c', '        if(mode==3)return SEGACD_UNMAPPED;\n', '        if(mode==3)return SEGACD_OK;\n', 1, STOPS),
    # A sector in mode 2 reaches the controller like any other (no Mega-CD disc is known to use one); its header says the mode.
    (CD + 'segacd.c', '        if(status==SEGACD_SECTOR_UNSUPPORTED_MODE) {\n            s->media_error=2;s->media_error_lba=lba;return;\n        }\n', '', 1, STOPS),
    # An odd byte count: the last word is whole, since the transfer moves words (ares: the same). A destination that is no memory: no transfer.
    (CD + 'dma.c', '    if(((cd->cdc.dbc+1u)&1u)!=0)return dma->last_result=SEGACD_DMA_ODD_BYTE_COUNT;\n', '    if(((cd->cdc.dbc+1u)&1u)!=0)++cd->cdc.dbc;\n', 1, STOPS),
    (CD + 'segacd.c', '            if(s->cdc.ar==6 && (s->cdc.ifctrl&2u) && s->cdc_destination>=4 && !s->cdc.transfer_active &&\n'
     '               segacd_dma_begin(s,&s->dma)!=SEGACD_DMA_OK)return SEGACD_UNMAPPED;\n',
     '            if(s->cdc.ar==6 && (s->cdc.ifctrl&2u) && !s->cdc.transfer_active &&\n'
     '               (s->cdc_destination==4||s->cdc_destination==5||s->cdc_destination==7))(void)segacd_dma_begin(s,&s->dma);\n', 1, STOPS),
    # A drive command it does not know is already answered with the drive's error code; CD audio that cannot be played is silence, counted.
    (CD + 'segacd_coordinator.c', '    return c->devices->drive.unsupported_command || c->devices->media_error || c->devices->cdda_error ||\n'
     '        c->devices->dma.last_result==SEGACD_DMA_BAD_DESTINATION ||\n        c->devices->dma.last_result==SEGACD_DMA_ODD_BYTE_COUNT ||\n'
     '        c->devices->dma.last_result==SEGACD_DMA_UNMAPPED;\n', '    return c->devices->media_error!=0;       /* a disc that cannot be read */\n', 1, STOPS),
    (CD + 'segacd.c', 'if(result!=SEGACD_CDDA_OK && !s->cdda_error)s->cdda_error=(uint8_t)result;', 'if(result!=SEGACD_CDDA_OK)++s->cdda_faults;', 2, STOPS),
    (CD + 'segacd.c', 'if(result!=SEGACD_CDDA_OK)s->cdda_error=(uint8_t)result;', 'if(result!=SEGACD_CDDA_OK)++s->cdda_faults;', 1, STOPS),
    # De-emphasis and double speed: played as plain CD audio (the engine went silent for good). ares filters the first; ours is not done.
    (CD + 'cdda.c', 'segacd_cdda_set_modes(s,(raw&0x000Cu)!=0,(raw&0x0002u)!=0)', 'segacd_cdda_set_modes(s,0,0)', 1, STOPS),
    # ------------------------------------------------------------------ the sound Z80: registers, interrupt and reset belong to our instance
    (CD + 'z80_native.c', '#include "z80_native.h"\n', '#include "z80_native.h"\n#include "megacd_z80.h"\n', 1, Z80),
    (CD + 'z80_native.c', 'static void accept_irq(void)\n{\n    if(g_z80.ei_block){g_z80.ei_block=0;return;}\n    if(!active->irq_pending || !g_z80.iff1)return;\n'
     '    active->irq_pending=0;g_z80.halted=false;g_z80.iff1=g_z80.iff2=false;\n    g_z80.r=(uint8_t)((g_z80.r&0x80u)|((g_z80.r+1u)&0x7fu));\n    uint16_t target;\n'
     '    if(g_z80.im<=1){g_z80.cyc+=13;target=0x38;}\n    else if(g_z80.im==2){\n'
     '        g_z80.cyc+=19;target=sms_read16((uint16_t)((g_z80.i<<8)|0xff));\n    }else{fail(SEGACD_Z80_BAD_MODULE,M68K_STEP_MISS);return;}\n'
     '    g_z80.sp=(uint16_t)(g_z80.sp-2u);sms_write16(g_z80.sp,g_z80.pc);\n    g_z80.pc=target;g_z80.wz=target;\n}\n', '', 1, Z80),
    (CD + 'z80_native.c', 'synchronize(0);accept_irq();synchronize(0);', 'synchronize(0);', 1, Z80),
    (CD + 'z80_native.c', 'void segacd_z80_irq(SegaCDZ80 *s){if(s)s->irq_pending=1;}', 'void segacd_z80_irq(SegaCDZ80 *s){if(s)rr_megacd_z80_irq(1);}', 1, Z80),
    (CD + 'z80_native.c', '    s->state.pc=0;s->state.iff1=s->state.iff2=false;s->state.halted=false;\n', '    rr_megacd_z80_reset();\n', 1, Z80),
    # The Z80 has no I/O space on this machine: reads are open bus, writes do nothing.
    (CD + 'z80_native.c', '    if(active) {\n        synchronize(1);\n        fail(SEGACD_Z80_BUS_ERROR,M68K_STEP_UNSUPPORTED);\n    }\n    return 0xff;\n',
     '    if(active)synchronize(1);\n    return 0xff;\n', 1, STOPS),
    (CD + 'z80_native.c', '    synchronize(1);\n    fail(SEGACD_Z80_BUS_ERROR,M68K_STEP_UNSUPPORTED);\n}\n', '    synchronize(1);\n}\n', 1, STOPS),
    # A word at an odd address: the 68000's own exception, vector 3, with its 14-byte frame (the read or write bit of the frame always says read, and the
    # address it pushes is that of the next instruction). Native code and the interpreter both pass here.
    (CD + 'segacd_coordinator.c', 'static M68kStepResult execute_cpu(SegaCDCoordinator *c,unsigned which)\n{',
     ADDRESS_ERROR + 'static M68kStepResult execute_cpu(SegaCDCoordinator *c,unsigned which)\n{', 1, STOPS),
    (CD + 'segacd_coordinator.c', '    } else if(result==M68K_STEP_OK)++c->native_steps[which];\n    c->busy[which]=0;\n',
     '    } else if(result==M68K_STEP_OK)++c->native_steps[which];\n    if(result==M68K_STEP_ADDRESS_ERROR)result=rr_address_error(c,which);\n    c->busy[which]=0;\n', 1, STOPS),
)
