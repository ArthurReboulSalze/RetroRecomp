/* Authored checks of the 68000 boards piece (tools/m68000_boards_selftest.py): three CPUs on a small invented board, no ROM.
 *
 * Random authored programs share a RAM, read the clock and registers whose reads have an effect, raise interrupts on each other and on
 * themselves, stop, halt and reset. CPU 2 runs through a toy cipher with two states and an interrupt state, whose changes come from CMPI.L and
 * RTE as on an FD1094. Each case is run five ways and every one must leave the same registers, clocks, memory and log of accesses:
 *   the scheduler with the native steps, the scheduler interpreted, and the same with the target cut in pieces (random ones too, counts included),
 *   a model written apart (below), which runs one instruction at a time, and the native steps after a state saved and loaded half way.
 * The model is the rule in its plainest form; it shares the instances with the scheduler, not a line of its code. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "m68000_board_sched.h"
#include "m68000_board_observe.h"
#include "checks_programs.h"     /* PROGRAM_BYTES, CASES, CPUS, case_pc[][], rom[CPUS][], RAM_ROUTINE */

RR_BOARD_CPU(0)
RR_BOARD_CPU(1)
RR_BOARD_CPU_ENCRYPTED(2)
static const RrBoardCpuOps *const cpus[CPUS]={&rr_bd0_ops,&rr_bd1_ops,&rr_bd2_ops};

/* ---------------------------------------------------------------- the invented board */
static uint8_t shared[0x10000],priv[CPUS][0x10000];
static unsigned current_case,effect_reads;
static uint8_t cipher_state,cipher_irq;
static uint64_t log_hash;static unsigned log_count,ram_native_miss;
static struct {unsigned acknowledges,halts,resets,holds,compares,rtes,level4,level7,vectors,waits;} reached;
static int bad_vector;
static RrObserved seen[CPUS];static RrObservedRow seen_rows[CPUS][1024];

static RrBoardSched sched;
typedef struct {uint64_t clock[CPUS],now;uint8_t level[CPUS],halted[CPUS],held[CPUS],late[CPUS];int running;uint8_t own,own_level,own_halt,own_held,own_reset;} Model;
static Model model;
static int use_model;
static unsigned lead;

static uint64_t now(void) {return use_model?(model.running<0?model.now:model.clock[model.running]+(uint64_t)cpus[model.running]->elapsed()):rr_sched_now(&sched);}
static void record(int cpu,unsigned kind,uint32_t address,uint32_t value) {
    const uint64_t word[4]={now(),(uint64_t)(unsigned)cpu<<8|kind,address,value};
    for(int i=0;i<4;++i)for(int b=0;b<8;++b)log_hash=(log_hash^((word[i]>>(8*b))&255u))*UINT64_C(0x100000001b3);
    ++log_count;
}

/* The model: the lines of a CPU that is not running change at once, those of the running one after its instruction. */
static int model_awake(int i) {return !model.halted[i] && !model.held[i] && (!cpus[i]->stopped() || cpus[i]->interrupt_pending());}
static void model_wake(int i,int slept,uint64_t at) {if(slept && model_awake(i) && model.clock[i]<at)model.clock[i]=at;}
static void model_own(int i) {if(!model.own) {model.own=1;model.own_level=model.level[i];model.own_halt=model.halted[i];model.own_held=model.held[i];}}
static void model_level(int i,unsigned level) {
    if(i==model.running) {model_own(i);model.own_level=(uint8_t)level;return;}
    if(level==model.level[i])return;
    const int slept=!model_awake(i),raised=level>model.level[i];const uint64_t at=now();
    model.level[i]=(uint8_t)level;
    /* Between two runs, too near the CPU's boundary: it looks at its lines one instruction later. */
    if(model.running<0 && !slept && raised && model.clock[i]<at+lead)model.late[i]=1;
    if(model.late[i])return;
    cpus[i]->set_level(level);model_wake(i,slept,at);
}
static void model_halt(int i,int halted) {
    if(i==model.running) {model_own(i);model.own_halt=(uint8_t)halted;return;}
    const int slept=!model_awake(i);const uint64_t at=now();
    model.halted[i]=(uint8_t)halted;model_wake(i,slept,at);
}
static void model_reset(int i,int held) {
    if(i==model.running) {model_own(i);model.own_reset|=held!=model.own_held;model.own_held=(uint8_t)held;return;}
    if(held==model.held[i])return;
    const uint64_t at=now();
    model.held[i]=(uint8_t)held;
    if(held)return;
    model.late[i]=0;cpus[i]->reset();cpus[i]->set_level(model.level[i]);
    if(model.clock[i]<at)model.clock[i]=at;
}
/* CPU 2 has a single interrupt level: the interrupt state of its cipher is a flag, as on an FD1094, and a nested interrupt would leave it early. */
static void set_level(int i,unsigned level) {if(i==2 && level)level=4;if(use_model)model_level(i,level);else rr_sched_set_level(&sched,i,level);}
static void set_halt(int i,int halted) {if(use_model)model_halt(i,halted);else rr_sched_set_halt(&sched,i,halted);}
static void set_reset(int i,int held) {if(use_model)model_reset(i,held);else rr_sched_set_reset(&sched,i,held);}
static void pulse_reset(int i) {if(use_model) {model_reset(i,1);model_reset(i,0);}else rr_sched_pulse_reset(&sched,i);}

static const int tie_order[CPUS]={1,2,0};        /* not the identity on purpose */
static int goes_first(int a,int b) {
    int at=0,bt=0;for(int i=0;i<CPUS;++i) {if(tie_order[i]==a)at=i;if(tie_order[i]==b)bt=i;}
    return at<bt;
}
static void model_run_until(uint64_t target) {
    for(;;) {
        int next=-1;
        for(int i=0;i<CPUS;++i)
            if(model_awake(i) && model.clock[i]<target &&
               (next<0 || model.clock[i]<model.clock[next] || (model.clock[i]==model.clock[next] && goes_first(i,next))))next=i;
        if(next<0)break;
        model.running=next;model.own=model.own_reset=0;
        const int used=cpus[next]->run(1);
        model.running=-1;model.clock[next]+=(uint64_t)used;model.now=model.clock[next];
        if(model.late[next]) {model.late[next]=0;if(!model.own)cpus[next]->set_level(model.level[next]);}
        if(model.own) {
            model.halted[next]=model.own_halt;model.level[next]=model.own_level;model.held[next]=model.own_held;
            if(model.own_reset && !model.own_held)cpus[next]->reset();
            cpus[next]->set_level(model.own_level);
        }
    }
    for(int i=0;i<CPUS;++i)if(model.clock[i]<target)model.clock[i]=target;
    model.now=target;
}

/* ---------------------------------------------------------------- toy cipher of CPU 2 */
static uint16_t vector_word(int cpu,uint32_t a) {return (uint16_t)(a==2?0x8000:a==0?0x0003:a==6?case_pc[current_case][cpu]:0);}
static uint16_t cipher_key(unsigned state) {return (uint16_t)(state==2?0x5a3cu:state==1?0x1357u:0x0000u);}
static unsigned effective_state(void) {return cipher_irq?2u:cipher_state;}
static uint16_t plain(int cpu,uint32_t a) {return (uint16_t)(rom[cpu][a]<<8|rom[cpu][a+1]);}
static uint16_t fetch(uint32_t a) {       /* what CPU 2 executes: the program stores each word under the key of the state it is meant for */
    if(a>=PROGRAM_BYTES)return 0x4e71;
    if(a<8) {                                  /* the reset vectors of an encrypted CPU are fetches, in state 0 */
        if(cipher_state || cipher_irq) {fprintf(stderr,"a reset did not tell the cipher\n");exit(2);}
        return vector_word(2,a);
    }
    return (uint16_t)(plain(2,a)^cipher_key(effective_state()));
}

/* ---------------------------------------------------------------- bus */
static uint8_t read8(int cpu,uint32_t a);
static uint16_t read16(int cpu,uint32_t a) {
    if(a<PROGRAM_BYTES) {
        if(a<8)return vector_word(cpu,a);
        return plain(cpu,a);
    }
    uint16_t v=0xffff;
    if(a>=0x40000u) {
        if(a==0x40030u)v=(uint16_t)now();
        else if(a==0x40032u)v=(uint16_t)++effect_reads;
        else if(a==0x40034u) {cpus[cpu]->wait(6);v=0x1234;++reached.waits;}
        record(cpu,1,a,v);
        return v;
    }
    v=(uint16_t)(read8(cpu,a)<<8|read8(cpu,a+1));
    if(a>=0x20000u && a<0x30000u)record(cpu,1,a,v);
    return v;
}
static uint8_t read8(int cpu,uint32_t a) {
    if(a<PROGRAM_BYTES)return rom[cpu][a];
    if(a>=0x20000u && a<0x30000u)return shared[a&0xffffu];
    if(a>=0x30000u && a<0x40000u)return priv[cpu][a&0xffffu];
    return 0xff;
}
static uint8_t data8(int cpu,uint32_t a) {uint8_t v=read8(cpu,a);if(a>=0x20000u && a<0x30000u)record(cpu,2,a,v);return v;}
static void store8(int cpu,uint32_t a,uint8_t v) {
    if(a>=0x20000u && a<0x30000u)shared[a&0xffffu]=v;
    else if(a>=0x30000u && a<0x40000u)priv[cpu][a&0xffffu]=v;
}
/* Some words of the stacks are slow: an interrupt entry meets their waits too. */
static void slow(int cpu,uint32_t a) {if(current_case<CASES && a>=0x37000u && a<0x38000u && (a&0x0eu)==0x0eu) {cpus[cpu]->wait(2);++reached.waits;}}
static void write8(int cpu,uint32_t a,uint8_t v) {if(a>=0x20000u && a<0x30000u)record(cpu,4,a,v);store8(cpu,a,v);}
static void write16(int cpu,uint32_t a,uint16_t v) {
    if((a>=0x20000u && a<0x30000u) || a>=0x40000u)record(cpu,3,a,v);
    slow(cpu,a);
    if(a<0x40000u) {store8(cpu,a,(uint8_t)(v>>8));store8(cpu,a+1,(uint8_t)v);return;}
    if(a<0x40006u)set_level((int)(a-0x40000u)/2,v&7u);
    else if(a>=0x40010u && a<0x40016u) {++reached.halts;set_halt((int)(a-0x40010u)/2,v&1);}
    else if(a>=0x40020u && a<0x40026u) {++reached.resets;pulse_reset((int)(a-0x40020u)/2);}
    else if(a==0x40040u)set_level(cpu,0);
    else if(a>=0x40050u && a<0x40056u) {++reached.holds;set_reset((int)(a-0x40050u)/2,v&1);}
}
static int location(int cpu,uint32_t a,RrBoardCode *code) {
    if(a<PROGRAM_BYTES) {
        *code=(RrBoardCode){cpu==2?1u+effective_state():1u,a,PROGRAM_BYTES-a,cpu==2?NULL:rom[cpu]+a};return 1;
    }
    if(a>=0x38000u && a<0x39000u) {      /* CPU 1's code is asked word by word, the others' is shown */
        *code=(RrBoardCode){9,a-0x38000u,0x39000u-a,cpu==1?NULL:priv[cpu]+(a&0xffffu)};return 1;
    }
    return 0;
}
static int word(int cpu,uint32_t a,uint16_t *out) {
    if(a&1u)return 0;
    *out=cpu==2 && a<PROGRAM_BYTES?fetch(a):(uint16_t)(read8(cpu,a)<<8|read8(cpu,a+1));
    return 1;
}
static int use_e_clock;
static uint64_t entry_clock;
static int acknowledge(int cpu,int level) {
    if(!use_model)entry_clock=now();
    if(use_e_clock)rr_sched_autovector_wait(&sched,cpu);
    record(cpu,5,(uint32_t)level,0);
    ++reached.acknowledges;reached.level4+=level==4;reached.level7+=level==7;
    if(cpus[cpu]->elapsed()) {fprintf(stderr,"an acknowledge inside an instruction\n");exit(2);}
    if(cpu==2)cipher_irq=1;
    if(level==4)set_level(cpu,0);          /* level 4 is cleared by its acknowledge, the others by the handler */
    if(bad_vector)return 1000;
    if(level==6) {++reached.vectors;return 64;}     /* a device that answers its own vector */
    return RR_BOARD_AUTOVECTOR;
}
#define BUS(n) \
    uint8_t rr_bd##n##_bus_read8(uint32_t a) {return data8(n,a);} \
    uint16_t rr_bd##n##_bus_read16(uint32_t a) {return read16(n,a);} \
    void rr_bd##n##_bus_write8(uint32_t a,uint8_t v) {write8(n,a,v);} \
    void rr_bd##n##_bus_write16(uint32_t a,uint16_t v) {write16(n,a,v);} \
    int rr_bd##n##_code_location(uint32_t a,RrBoardCode *c) {return location(n,a,c);} \
    int rr_bd##n##_live_word(uint32_t a,uint16_t *w) {return word(n,a,w);} \
    int rr_bd##n##_int_ack(int level) {return acknowledge(n,level);} \
    void rr_bd##n##_reset_instruction(void) {record(n,6,0,0);pulse_reset((n+1)%CPUS);} \
    void rr_bd##n##_note_interpreted(uint32_t pc) {if(*cpus[n]->force_reference)return; \
        ram_native_miss+=pc>=0x38000u;rr_board_observe(&seen[n],pc,rr_bd##n##_code_location,rr_bd##n##_live_word);}
BUS(0) BUS(1) BUS(2)
uint16_t rr_bd2_fetch16(uint32_t a) {return a<PROGRAM_BYTES?fetch(a):(uint16_t)(read8(2,a)<<8|read8(2,a+1));}
uint8_t rr_bd2_fetch_relative8(uint32_t a) {uint16_t v=rr_bd2_fetch16(a&~1u);return (uint8_t)(a&1u?v:v>>8);}
uint16_t rr_bd2_fetch_relative16(uint32_t a) {return rr_bd2_fetch16(a);}
void rr_bd2_state_compare(unsigned value,unsigned reg) {++reached.compares;if(reg==0 && (value&0xffffu)==0xffffu)cipher_state=(uint8_t)(value>>16&1u);}
void rr_bd2_state_reset(void) {cipher_state=cipher_irq=0;}
void rr_bd2_state_rte(void) {++reached.rtes;cipher_irq=0;}

/* ---------------------------------------------------------------- one run */
#define FRAME 3000u
#define FRAMES 24u
typedef struct {uint32_t reg[CPUS][20];uint64_t clock[CPUS],log;unsigned count,effects;uint64_t memory;uint64_t native[CPUS],interpreted[CPUS];} Outcome;

static uint64_t hash_bytes(const void *data,size_t size,uint64_t h) {const uint8_t *p=data;for(size_t i=0;i<size;++i)h=(h^p[i])*UINT64_C(0x100000001b3);return h;}
static void advance(uint64_t target,unsigned cut) {
    static uint32_t seed=1;
    if(cut==~0u) {                                  /* random pieces */
        for(;;) {
            seed=seed*1103515245u+12345u;
            const uint64_t at=sched.now+1u+(seed>>16)%(seed&0x8000u?13u:900u);
            if(at>=target)break;
            rr_sched_run_until(&sched,at);
        }
        rr_sched_run_until(&sched,target);return;
    }
    if(!cut) {if(use_model)model_run_until(target);else rr_sched_run_until(&sched,target);return;}
    for(uint64_t at=sched.now+cut;at<target;at+=cut)rr_sched_run_until(&sched,at);
    rr_sched_run_until(&sched,target);
}
static void run_case(unsigned n,int reference,int with_model,unsigned cut,int reload,Outcome *out) {
    static uint8_t state[16384];
    current_case=n;use_model=with_model;effect_reads=log_count=0;log_hash=UINT64_C(0xcbf29ce484222325);cipher_state=cipher_irq=0;
    memset(shared,0,sizeof shared);memset(priv,0,sizeof priv);
    for(int i=0;i<CPUS;++i) {
        memcpy(priv[i]+0x8000,RAM_ROUTINE,sizeof RAM_ROUTINE);
        if(n%4==3 && i==0)priv[i][0x8001]=0x42;      /* a changed word: the guard must refuse the step, the interpreter run it */
        *cpus[i]->force_reference=reference;
        out->native[i]=*cpus[i]->native_instructions;out->interpreted[i]=*cpus[i]->interpreted_instructions;
    }
    if(with_model) {
        memset(&model,0,sizeof model);model.running=-1;
        for(int i=0;i<CPUS;++i) {cpus[i]->init();cpus[i]->reset();cpus[i]->set_level(0);}
    } else {
        rr_sched_init(&sched,cpus,CPUS,tie_order);sched.sample_lead=lead;
        for(int i=0;i<CPUS;++i)rr_sched_set_reset(&sched,i,0);
    }
    for(unsigned frame=1;frame<=FRAMES;++frame) {
        advance((uint64_t)frame*FRAME,cut);
        /* The board's event: nobody stays halted for ever, and everybody gets an interrupt. */
        for(int i=0;i<CPUS;++i) {set_halt(i,0);set_reset(i,0);if(frame&1u)set_level(i,frame%3u?4u:2u);}
        if(reload && frame==FRAMES/2u+1u) {        /* after an odd frame's event: a late level is in the state */
            const size_t size=rr_sched_state_bytes(&sched);
            if(size>sizeof state) {fprintf(stderr,"state too large\n");exit(2);}
            rr_sched_state_save(&sched,state);
            for(int i=0;i<CPUS;++i) {cpus[i]->init();for(unsigned r=0;r<15;++r)cpus[i]->set_reg(r,0xdeadbeefu);}
            sched.clock[0]+=77;sched.now+=5;sched.level[1]^=1u;sched.halted[2]^=1u;sched.held[0]^=1u;for(int i=0;i<CPUS;++i)sched.late[i]^=1u;
            if(rr_sched_state_load(&sched,state,size-1) || !rr_sched_state_load(&sched,state,size)) {fprintf(stderr,"state refused\n");exit(2);}
        }
    }
    for(int i=0;i<CPUS;++i) {
        for(unsigned r=0;r<20;++r)out->reg[i][r]=cpus[i]->reg(r);
        out->clock[i]=with_model?model.clock[i]:sched.clock[i];
        out->native[i]=*cpus[i]->native_instructions-out->native[i];
        out->interpreted[i]=*cpus[i]->interpreted_instructions-out->interpreted[i];
    }
    out->log=log_hash;out->count=log_count;out->effects=effect_reads;
    out->memory=hash_bytes(priv,sizeof priv,hash_bytes(shared,sizeof shared,UINT64_C(0xcbf29ce484222325)));
}
static int same(const Outcome *a,const Outcome *b) {
    /* The instructions run, whatever path ran them: the counts are part of slicing invariance. */
    for(int i=0;i<CPUS;++i)if(a->native[i]+a->interpreted[i]!=b->native[i]+b->interpreted[i])return 0;
    return !memcmp(a->reg,b->reg,sizeof a->reg) && !memcmp(a->clock,b->clock,sizeof a->clock) && a->log==b->log && a->count==b->count &&
           a->effects==b->effects && a->memory==b->memory;
}

/* ---------------------------------------------------------------- small exact cases */
static unsigned failures;
static void expect(const char *what,uint64_t got,uint64_t wanted) {
    if(got!=wanted) {++failures;fprintf(stderr,"FAIL %s: %llu, expected %llu\n",what,(unsigned long long)got,(unsigned long long)wanted);}
}
static void start_small(int reference) {
    use_model=0;current_case=CASES;cipher_state=cipher_irq=0;
    memset(shared,0,sizeof shared);memset(priv,0,sizeof priv);
    for(int i=0;i<CPUS;++i)*cpus[i]->force_reference=reference;
    rr_sched_init(&sched,cpus,CPUS,tie_order);
    rr_sched_set_reset(&sched,0,0);                  /* CPU 0 alone: the STOP program */
}
static void small_cases(int reference) {
    /* MOVE #$2000,SR (12 clocks) ; STOP #$2000 ; ADDQ.W #1,D0 ; BRA back to STOP. The reset takes its own clocks first. */
    start_small(reference);
    const int reset_clocks=cpus[0]->run(1);
    sched.clock[0]=0;
    rr_sched_run_until(&sched,1000);
    expect("STOP: nothing after it ran",cpus[0]->reg(0),0);
    expect("STOP: the CPU waits",(uint64_t)cpus[0]->stopped(),1);
    expect("the reset sequence has clocks",reset_clocks>0,1);
    rr_sched_set_level(&sched,0,4);
    /* Wakes at 1000: 44 clocks of interrupt entry in a run of its own, then the handler. */
    rr_sched_run_until(&sched,1001);
    expect("interrupt: entry alone, 44 clocks",sched.clock[0],1044);
    rr_sched_run_until(&sched,3000);
    expect("STOP: one turn after the interrupt",cpus[0]->reg(0),1);
    expect("STOP: waits again",(uint64_t)cpus[0]->stopped(),1);
    /* Held in reset: time passes, nothing runs; the release starts at the release. */
    rr_sched_set_reset(&sched,0,1);
    rr_sched_run_until(&sched,5000);
    expect("reset held: the clock follows",sched.clock[0],5000);
    rr_sched_set_reset(&sched,0,0);
    rr_sched_run_until(&sched,5001);
    expect("reset released: its clocks from the release",sched.clock[0],5000u+(unsigned)reset_clocks);
    /* Held off its bus: nothing starts before, and the reset then takes its clocks. A clock already past changes nothing. */
    rr_sched_run_until(&sched,6000);
    rr_sched_pulse_reset(&sched,0);rr_sched_hold_until(&sched,0,6500);rr_sched_hold_until(&sched,0,10);
    rr_sched_run_until(&sched,6400);
    expect("held until a clock: nothing ran",sched.clock[0],6500);
    rr_sched_run_until(&sched,6501);
    expect("held until a clock: then the reset",sched.clock[0],6500u+(unsigned)reset_clocks);
    if(rr_sched_state_load(&sched,(const uint8_t*)"x",1)) {++failures;fprintf(stderr,"FAIL a short state was loaded\n");}
    /* The two stack pointers are both in the state. */
    static uint8_t stacks[1024];
    cpus[0]->set_reg(16,0x11223344u);cpus[0]->set_reg(17,0x55667788u);
    rr_sched_state_save(&sched,stacks);
    cpus[0]->set_reg(16,0);cpus[0]->set_reg(17,0);
    const uint64_t saved_now=sched.now;sched.now+=5000;
    expect("the state loads",(uint64_t)rr_sched_state_load(&sched,stacks,rr_sched_state_bytes(&sched)),1);
    expect("the user stack pointer comes back",cpus[0]->reg(16),0x11223344u);
    expect("the supervisor stack pointer comes back",cpus[0]->reg(17),0x55667788u);
    expect("the clock of the last event comes back",sched.now,saved_now);
    /* A branch to itself (10 clocks) takes its turns one by one: a target on a multiple of 10 is not passed. */
    start_small(reference);current_case=CASES+2;
    rr_sched_set_reset(&sched,0,1);rr_sched_set_reset(&sched,0,0);
    rr_sched_run_until(&sched,1);
    sched.clock[0]=sched.now=2000;
    rr_sched_run_until(&sched,3000);
    expect("BRA to itself: not one turn too many",sched.clock[0],3000);
    /* Level 7 is taken on its rise, whatever the mask, once; a reset forgets a rise not taken yet. */
    unsigned taken=reached.acknowledges;
    cpus[0]->set_reg(18,0x2700);
    rr_sched_set_level(&sched,0,7);rr_sched_run_until(&sched,3001);
    expect("level 7 passes a mask of 7",reached.acknowledges,taken+1u);
    rr_sched_set_level(&sched,0,0);rr_sched_run_until(&sched,5000);
    expect("level 7 is taken once",reached.acknowledges,taken+1u);
    taken=reached.acknowledges;
    rr_sched_set_level(&sched,0,7);rr_sched_set_level(&sched,0,0);rr_sched_pulse_reset(&sched,0);
    rr_sched_run_until(&sched,7000);
    expect("a reset forgets a rise to level 7",reached.acknowledges,taken);
    /* An acknowledge that answers no vector is the spurious interrupt (vector 24), never an endless run. */
    start_small(reference);
    rr_sched_run_until(&sched,1000);
    bad_vector=1;rr_sched_set_level(&sched,0,4);rr_sched_run_until(&sched,1100);bad_vector=0;
    expect("a wrong vector is the spurious interrupt",cpus[0]->reg(19),HANDLER_OTHER);
    /* A damaged state is refused whole: the SR of CPU 1 has an impossible bit, CPU 0 (before it) keeps its registers. */
    static uint8_t state[1024];
    rr_sched_state_save(&sched,state);
    state[9+12+1]^=0x55;                            /* D0 of CPU 0 */
    state[9+(12+cpus[0]->state_bytes())+12+17*4]|=0x20;
    const uint32_t d0=cpus[0]->reg(0);
    expect("a damaged state is refused",(uint64_t)rr_sched_state_load(&sched,state,rr_sched_state_bytes(&sched)),0);
    expect("and changes nothing",cpus[0]->reg(0),d0);
}
/* CPU 0 in a loop of NOPs (4 clocks each) and a branch, level 4 raised by an event at T: the entry's clock, with and without the lead. */
static void lead_cases(int reference) {
    for(unsigned with=0;with<=4;with+=4)for(unsigned after=1;after<=4;++after) {
        start_small(reference);current_case=CASES+1;sched.sample_lead=with;
        rr_sched_set_reset(&sched,0,1);rr_sched_set_reset(&sched,0,0);
        rr_sched_run_until(&sched,1000);
        const uint64_t boundary=sched.clock[0];      /* the end of the instruction in progress at 1000 */
        rr_sched_run_until(&sched,boundary+after);   /* after: 1 to 4 clocks into the next NOP, which ends at boundary+4 */
        entry_clock=0;
        rr_sched_set_level(&sched,0,4);
        rr_sched_run_until(&sched,boundary+100);
        /* E - T = 4 - after. Without the lead: entered at boundary+4 (the NOP's end). With 4: one more NOP first. */
        expect("sampling lead: the entry's clock",entry_clock-boundary,with && 4u-after<with?8u:4u);
        /* A level raised and dropped before the late boundary is never taken; an unchanged level is free. */
        const unsigned acknowledges=reached.acknowledges;
        rr_sched_run_until(&sched,boundary+2001);
        rr_sched_set_level(&sched,0,0);rr_sched_set_level(&sched,0,0);
        rr_sched_run_until(&sched,boundary+3000);
        expect("no interrupt without a line",reached.acknowledges,acknowledges);
    }
    /* The E clock: an autovector entry at clock c ends its acknowledge on the next multiple of 10 (the one after when fewer than 4 clocks are left), plus 1. */
    for(unsigned c=0;c<10;++c) {
        start_small(reference);current_case=CASES+1;
        rr_sched_set_reset(&sched,0,1);rr_sched_set_reset(&sched,0,0);
        rr_sched_run_until(&sched,1000);
        sched.clock[0]=sched.now=2000+c;
        use_e_clock=1;rr_sched_set_level(&sched,0,4);
        rr_sched_run_until(&sched,2000+c+1);
        use_e_clock=0;
        expect("E clock: the entry's length",sched.clock[0]-(2000+c),44u+(c<7?10u:20u)-c+1u);
    }
}

int main(void) {
    static Outcome base,other;
    uint64_t native=0,interpreted=0,accesses=0;unsigned interrupts=0;
    (void)interrupts;
    for(int i=0;i<CPUS;++i)rr_observed_init(&seen[i],seen_rows[i],1024);
    for(int reference=0;reference<2;++reference) {small_cases(reference);lead_cases(reference);}
    for(unsigned n=0;n<CASES;++n) {
        static const struct {const char *name;int reference,model;unsigned cut;int reload;} ways[]={
            {"interpreted",1,0,0,0},{"cut in pieces of 1 clock",0,0,1,0},{"cut in random pieces",0,0,~0u,0},{"cut in random pieces, interpreted",1,0,~0u,0},{"cut in pieces of 37 clocks, interpreted",1,0,37,0},
            {"the model, native",0,1,0,0},{"the model, interpreted",1,1,0,0},{"state saved and loaded",0,0,0,1}};
        run_case(n,0,0,0,0,&base);
        for(int i=0;i<CPUS;++i) {native+=base.native[i];interpreted+=base.interpreted[i];}
        accesses+=base.count;
        for(unsigned w=0;w<sizeof ways/sizeof *ways;++w) {
            run_case(n,ways[w].reference,ways[w].model,ways[w].cut,ways[w].reload,&other);
            if(!same(&base,&other)) {
                ++failures;
                if(failures<20) {
                    fprintf(stderr,"FAIL case %u: %s differs: accesses %u/%u%s%s%s\n",n,ways[w].name,base.count,other.count,
                        base.log==other.log?"":", the log",base.effects==other.effects?"":", the counting reads",
                        base.memory==other.memory?"":", the memory");
                    for(int i=0;i<CPUS;++i) {
                        if(base.clock[i]!=other.clock[i])
                            fprintf(stderr,"  CPU %d clock %llu/%llu\n",i,(unsigned long long)base.clock[i],(unsigned long long)other.clock[i]);
                        for(unsigned r=0;r<20;++r)
                            if(base.reg[i][r]!=other.reg[i][r])fprintf(stderr,"  CPU %d register %u %08x/%08x\n",i,r,base.reg[i][r],other.reg[i][r]);
                    }
                }
            }
        }
    }
    lead=4;                                         /* the same with a sampling lead */
    for(unsigned n=0;n<CASES;++n) {
        static const struct {int reference,model;unsigned cut;int reload;} ways[]={{1,0,0,0},{0,0,~0u,0},{1,0,~0u,0},{0,0,0,1},{0,1,0,0},{1,1,0,0}};
        run_case(n,0,0,0,0,&base);
        for(unsigned w=0;w<sizeof ways/sizeof *ways;++w) {
            run_case(n,ways[w].reference,ways[w].model,ways[w].cut,ways[w].reload,&other);
            if(!same(&base,&other)) {++failures;if(failures<20)fprintf(stderr,"FAIL case %u with a sampling lead: way %u differs\n",n,w);}
        }
    }
    printf("{\"reached\":{\"acknowledges\":%u,\"level4\":%u,\"level7\":%u,\"vectors\":%u,\"halts\":%u,\"resets\":%u,\"holds\":%u,\"compares\":%u,\"rtes\":%u,\"waits\":%u},\"observed\":[",
           reached.acknowledges,reached.level4,reached.level7,reached.vectors,reached.halts,reached.resets,reached.holds,reached.compares,reached.rtes,reached.waits);
    for(int i=0;i<CPUS;++i) {if(i)fputs(",",stdout);rr_observed_write(&seen[i],stdout);}
    printf("],\"cases\":%u,\"failures\":%u,\"native\":%llu,\"interpreted\":%llu,\"accesses\":%llu,\"changed_ram_words_interpreted\":%u}\n",
           (unsigned)CASES,failures,(unsigned long long)native,(unsigned long long)interpreted,(unsigned long long)accesses,ram_native_miss);
    return failures?1:0;
}
