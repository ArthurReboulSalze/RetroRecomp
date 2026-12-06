/* Differential check of one 68000 instance (tools/m68000_boards_selftest.py, `forms`), no ROM: instructions of every form of Musashi's 68000
 * table run once natively and once interpreted from equal random states. Registers, clocks, the stopped state, the pending interrupt and every bus
 * access, with the clock the board saw, must agree. CPU 0 is plain, CPU 1 encrypted (three views: data, fetch, and PC-relative XOR 0xa5a5, so that a
 * wrong view shows). Written by the independent review of 2 December 2026; a chain of instructions is the order check's business. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "m68000_board_instance.h"
#include "forms_tests.h"

RR_BOARD_CPU(0)
RR_BOARD_CPU_ENCRYPTED(1)
static const RrBoardCpuOps *const ops[2]={&rr_bd0_ops,&rr_bd1_ops};
static uint8_t *mem;
typedef struct {uint32_t a;uint8_t old;} Undo;
static Undo undo[1024];static unsigned undo_n;
typedef struct {int at;uint8_t kind;uint32_t a,v,pc;} Access;
#define LOG 96
static Access logs[2][LOG];static unsigned logn[2];
static int path,cur;static uint32_t code_start;

static void note(uint8_t kind,uint32_t a,uint32_t v) {
    if(logn[path]<LOG)logs[path][logn[path]]=(Access){ops[cur]->elapsed(),kind,a,v,kind=='r' || kind=='b' || kind=='p' || kind=='P'?ops[cur]->next_pc():0};
    ++logn[path];
}
static int slow(uint32_t a) {return a>=0x808000u && a<0x810000u;}
/* The RAM of the tests is seen at a second address, far from the one its steps were decoded at; two banks of 64 bytes share a window the program moves
 * (bit 0 of $D00000: the place, a write to $D00002: the other bank). */
#define MIRROR 0xa00000u
static unsigned bank_place,bank_shown;
static uint32_t phys(uint32_t a) {a&=0xffffffu;return a>=MIRROR && a<MIRROR+RAM_BYTES?a-MIRROR+RAM_BASE:a;}
static const uint8_t *bank_byte(uint32_t a) {
    const uint32_t at=a-(bank_place?0xb10000u:0xb00000u);
    return at<BANK_BYTES?bank_images[bank_shown]+at:NULL;
}
static uint8_t byte_at(uint32_t a) {const uint8_t *bank=bank_byte(a&0xffffffu);return bank?*bank:mem[phys(a)];}
static uint16_t word_at(uint32_t a) {return (uint16_t)(byte_at(a)<<8|byte_at(a+1u));}
static uint8_t rd8(uint32_t a) {if(slow(a))ops[cur]->wait(2);uint8_t v=byte_at(a);note('b',a,v);return v;}
static uint16_t rd16(uint32_t a) {
    uint16_t v=word_at(a);
    /* The plain CPU's interpreter fetches its instruction through the data bus: those reads are left out on both paths. */
    if(cur==0 && a>=code_start && a<code_start+10u)return v;
    if(slow(a))ops[cur]->wait(2);
    note('r',a,v);return v;
}
static void store(uint32_t a,uint8_t v) {
    a=phys(a);
    if(undo_n<1024)undo[undo_n++]=(Undo){a,mem[a]};
    mem[a]=v;
}
static void wr8(uint32_t a,uint8_t v) {if(slow(a))ops[cur]->wait(2);note('B',a,v);store(a,v);}
static void wr16(uint32_t a,uint16_t v) {
    if(a==0xd00000u)bank_place=v&1u;
    if(a==0xd00002u)bank_shown^=1u;
    if(slow(a))ops[cur]->wait(2);note('W',a,v);store(a,(uint8_t)(v>>8));store(a+1u,(uint8_t)v);
}
static int location(uint32_t a,RrBoardCode *c) {
    if(a<ROM_BYTES) {*c=(RrBoardCode){1,a,ROM_BYTES-a,mem+a};return 1;}
    if(a>=RAM_BASE && a<RAM_BASE+RAM_BYTES) {*c=(RrBoardCode){2,a-RAM_BASE,RAM_BASE+RAM_BYTES-a,cur?NULL:mem+a};return 1;}
    if(a>=MIRROR && a<MIRROR+RAM_BYTES) {*c=(RrBoardCode){2,a-MIRROR,MIRROR+RAM_BYTES-a,cur?NULL:mem+phys(a)};return 1;}
    const uint8_t *bank=cur?NULL:bank_byte(a);
    if(bank) {const uint32_t at=(uint32_t)(bank-bank_images[bank_shown]);*c=(RrBoardCode){3u+bank_shown,at,BANK_BYTES-at,bank};return 1;}
    return 0;
}
static unsigned high_pc_words;
static int codeword(uint32_t a,uint16_t *w) {if(a>0xffffffu)++high_pc_words;if(a&1u)return 0;*w=word_at(a);return 1;}
#define BUS(n) \
    uint8_t rr_bd##n##_bus_read8(uint32_t a) {return rd8(a);} \
    uint16_t rr_bd##n##_bus_read16(uint32_t a) {return rd16(a);} \
    void rr_bd##n##_bus_write8(uint32_t a,uint8_t v) {wr8(a,v);} \
    void rr_bd##n##_bus_write16(uint32_t a,uint16_t v) {wr16(a,v);} \
    int rr_bd##n##_code_location(uint32_t a,RrBoardCode *c) {return location(a,c);} \
    int rr_bd##n##_live_word(uint32_t a,uint16_t *w) {return codeword(a,w);} \
    int rr_bd##n##_int_ack(int level) {note('A',(uint32_t)level,0);return RR_BOARD_AUTOVECTOR;} \
    void rr_bd##n##_reset_instruction(void) {note('X',0,0);} \
    void rr_bd##n##_note_interpreted(uint32_t pc) {(void)pc;}
BUS(0) BUS(1)
uint16_t rr_bd1_fetch16(uint32_t a) {return word_at(a);}
uint8_t rr_bd1_fetch_relative8(uint32_t a) {uint8_t v=(uint8_t)(byte_at(a)^0xa5u);note('p',a,v);return v;}
uint16_t rr_bd1_fetch_relative16(uint32_t a) {uint16_t v=(uint16_t)(word_at(a)^0xa5a5u);note('P',a,v);return v;}
void rr_bd1_state_compare(unsigned value,unsigned reg) {note('C',value,reg);}
void rr_bd1_state_rte(void) {note('E',0,0);}
void rr_bd1_state_reset(void) {}

static uint64_t rng_state;
static uint32_t rnd(void) {rng_state=rng_state*UINT64_C(6364136223846793005)+UINT64_C(1442695040888963407);return (uint32_t)(rng_state>>33);}
typedef struct {uint32_t reg[20];int clocks,stopped,pending;unsigned native;} Result;
static uint8_t pristine[2][4096];static uint32_t initial[20];static const char *only;

static void setup(unsigned test,unsigned round) {
    while(undo_n) {--undo_n;mem[undo[undo_n].a]=undo[undo_n].old;}
    ops[cur]->state_set(pristine[cur]);
    rng_state=(uint64_t)test<<20|round;rnd();rnd();
    uint32_t sr=rnd()&0xa71fu;
    if(rnd()%4u)sr|=0x2000u;
    if(rnd()%20u)sr&=0x7fffu;
    if(rnd()%3u==0)sr|=0x0700u;
    ops[cur]->set_reg(18,sr);
    static const uint32_t special[]={0,1,0xffffu,0x8000u,0x80000000u,0xffffffffu,0x7fffu,2,0x10000u,0xffu,0x80u};
    for(unsigned r=0;r<8;++r)ops[cur]->set_reg(r,rnd()%3u?rnd()<<1^rnd():special[rnd()%11u]);
    for(unsigned r=8;r<15;++r)ops[cur]->set_reg(r,(0x800000u+(rnd()&0xfffeu))|(rnd()%12u==0));
    ops[cur]->set_reg(16,0x804000u+(rnd()&0x7ffeu));
    ops[cur]->set_reg(17,0x804000u+(rnd()&0x7ffeu));
    code_start=(rnd()&1u?MIRROR:RAM_BASE)+test*SLOT;
    ops[cur]->set_reg(19,code_start|(rnd()%10u==0?0xff000000u:0u));
    const uint32_t level=rnd()%5u<2u?rnd()%8u:0u;
    ops[cur]->set_level(level);
    for(unsigned r=0;r<20;++r)initial[r]=ops[cur]->reg(r);
}
static void one(unsigned test,unsigned round,int reference,Result *out) {
    path=reference;logn[path]=0;
    setup(test,round);
    *ops[cur]->force_reference=reference;
    const uint64_t before=*ops[cur]->native_instructions;
    out->clocks=ops[cur]->run(1);
    out->native=(unsigned)(*ops[cur]->native_instructions-before);
    out->stopped=ops[cur]->stopped();out->pending=ops[cur]->interrupt_pending();
    for(unsigned r=0;r<20;++r)out->reg[r]=ops[cur]->reg(r);
}
typedef struct {const char *name;unsigned runs,native,differ,shown,pc_shown;} Group;
static unsigned reached[128];
static Group groups[4096];static unsigned group_n;
static Group *group_of(const char *name) {
    for(unsigned i=0;i<group_n;++i)if(!strcmp(groups[i].name,name))return &groups[i];
    groups[group_n].name=name;return &groups[group_n++];
}
/* A program that calls one routine through a window, moves the window, calls it at the other place, and has the routine change the bank under its own
 * PC. The result of the interpreter, and no instruction interpreted. */
static int banks(void) {
    uint32_t reg[2][20];uint64_t clocks[2]={0,0};
    cur=0;code_start=0xff0000u;
    for(int reference=0;reference<2;++reference) {
        path=reference;logn[path]=0;
        while(undo_n) {--undo_n;mem[undo[undo_n].a]=undo[undo_n].old;}
        ops[0]->state_set(pristine[0]);bank_place=bank_shown=0;
        for(unsigned r=0;r<15;++r)ops[0]->set_reg(r,0);
        ops[0]->set_reg(18,0x2700);ops[0]->set_reg(17,0x806000);ops[0]->set_reg(19,BANK_PROGRAM);
        *ops[0]->force_reference=reference;
        const uint64_t before=*ops[0]->interpreted_instructions;
        for(unsigned n=0;n<100000u && !ops[0]->stopped();++n)clocks[reference]+=(uint64_t)ops[0]->run(100);
        if(!reference && *ops[0]->interpreted_instructions!=before) {printf("banks: interpreted instructions in the native run\n");return 0;}
        for(unsigned r=0;r<20;++r)reg[reference][r]=ops[0]->reg(r);
    }
    *ops[0]->force_reference=0;bank_place=bank_shown=0;
    printf("banks: stopped %d, D3-D6 %x %x %x %x, clocks %llu\n",ops[0]->stopped(),reg[0][3],reg[0][4],reg[0][5],reg[0][6],(unsigned long long)clocks[0]);
    /* 60 calls: 30 from each bank, each call ends in the other one: bank 1 rotates D6, bank 0 adds 1, in this order. */
    uint16_t d6=0;
    for(unsigned n=0;n<30u;++n)d6=(uint16_t)((uint16_t)(d6<<1|d6>>15)+1u);
    return ops[0]->stopped() && !memcmp(reg[0],reg[1],sizeof reg[0]) && clocks[0]==clocks[1] && reg[0][4]==90u && reg[0][6]==d6;
}
int main(int argc,char **argv) {
    const unsigned rounds=argc>1?(unsigned)atoi(argv[1]):6u;
    const int verbose=argc>2?atoi(argv[2]):3;
    only=argc>3?argv[3]:NULL;
    mem=malloc(0x1000000);
    rng_state=12345;
    for(uint32_t a=0;a<0x1000000u;++a)mem[a]=(uint8_t)(rnd()>>8);
    memcpy(mem,rom_image,ROM_BYTES);memcpy(mem+RAM_BASE,ram_image,RAM_BYTES);
    unsigned total=0,differ=0,native=0,entries=0,moved=0,pc_differ=0;
    for(cur=0;cur<2;++cur) {
        ops[cur]->init();ops[cur]->reset();ops[cur]->run(1);ops[cur]->set_level(0);
        if(ops[cur]->state_bytes()>sizeof pristine[cur])return 3;
        ops[cur]->state_get(pristine[cur]);
        if(!cur && !banks()) {printf("banks: DIFFERENT\n");++differ;}
        group_n=0;memset(groups,0,sizeof groups);
        for(unsigned test=0;test<TESTS;++test) {
            if(only && !strstr(tests[test].name,only))continue;
            Group *g=group_of(tests[test].name);
            for(unsigned round=0;round<rounds*tests[test].weight;++round) {
                Result a,b;
                one(test,round,0,&a);one(test,round,1,&b);
                ++total;++g->runs;
                if(a.reg[19]==b.reg[19] && logn[0] && logs[0][0].kind=='A' && !a.native)++entries;
                if(a.native && code_start>=MIRROR)++moved;
                if(a.native)++native,++g->native;
                if(a.native) {unsigned seen[128]={0};for(unsigned i=0;i<logn[0] && i<LOG;++i)if(!seen[logs[0][i].kind]++)++reached[logs[0][i].kind];if(a.stopped)++reached['S'];if(logn[0] && logs[0][0].kind!='A' && seen['A'])++reached['a'];}
                int same=!memcmp(a.reg,b.reg,sizeof a.reg) && a.clocks==b.clocks && a.stopped==b.stopped && a.pending==b.pending && logn[0]==logn[1];
                for(unsigned i=0;same && i<logn[0] && i<LOG;++i)
                    same=logs[0][i].at==logs[1][i].at && logs[0][i].kind==logs[1][i].kind && logs[0][i].a==logs[1][i].a && logs[0][i].v==logs[1][i].v;
                /* The two words of an exception's vector are left out: Musashi's PC is then the vector's own address. */
                for(unsigned i=0;same && i<logn[0] && i<LOG;++i)if(logs[0][i].pc!=logs[1][i].pc && (logs[0][i].a>=0x400u || logs[1][i].pc!=(logs[0][i].a&~3u))) {
                    if(g->pc_shown++<(unsigned)verbose)printf("NEXT PC cpu %d %s op %04x: access %u %c %06x, native %06x, interpreted %06x (start %06x)\n",cur,tests[test].name,tests[test].op,
                        i,logs[0][i].kind,logs[0][i].a,logs[0][i].pc,logs[1][i].pc,code_start);
                    ++pc_differ;break;
                }
                if(same)continue;
                ++differ;++g->differ;
                if((int)g->shown++<verbose) {
                    printf("DIFF cpu %d %s op %04x %04x %04x round %u native %u clocks %d/%d stop %d/%d",cur,tests[test].name,tests[test].op,
                        word_at(RAM_BASE+test*SLOT+2),word_at(RAM_BASE+test*SLOT+4),round,a.native,a.clocks,b.clocks,a.stopped,b.stopped);
                    for(unsigned r=0;r<20;++r)if(a.reg[r]!=b.reg[r])printf(" r%u %08x/%08x",r,a.reg[r],b.reg[r]);
                    if(only){printf("\n   before:");for(unsigned r=0;r<20;++r)printf(" %08x",initial[r]);}
                    printf("\n   N:");for(unsigned i=0;i<logn[0] && i<14;++i)printf(" %d%c%06x=%x",logs[0][i].at,logs[0][i].kind,logs[0][i].a,logs[0][i].v);
                    printf("\n   I:");for(unsigned i=0;i<logn[1] && i<14;++i)printf(" %d%c%06x=%x",logs[1][i].at,logs[1][i].kind,logs[1][i].a,logs[1][i].v);
                    printf("\n");
                }
            }
        }
        unsigned never=0;
        for(unsigned i=0;i<group_n;++i) {
            if(groups[i].differ)printf("GROUP cpu %d %-24s runs %u native %u differ %u\n",cur,groups[i].name,groups[i].runs,groups[i].native,groups[i].differ);
            if(!groups[i].native) {++never;if(verbose>1)printf("NEVER NATIVE cpu %d %s\n",cur,groups[i].name);}
        }
        printf("CPU %d: groups %u, never native %u\n",cur,group_n,never);
    }
    printf("native runs with: int ack %u (after another access %u), reset hook %u, state compare %u, state rte %u, PC-relative view %u/%u, stopped %u\n",reached['A'],reached['a'],reached['X'],reached['C'],reached['E'],reached['P'],reached['p'],reached['S']);
    printf("TOTAL runs %u native %u interrupt entries alone %u differ %u; code_word asked above 24 bits %u times\n",total,native,entries,differ,high_pc_words);
    printf("next_pc differs in %u runs; native runs away from the decoded address: %u\n",pc_differ,moved);
    return differ || pc_differ || !moved?1:0;
}
