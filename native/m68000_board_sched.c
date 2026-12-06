/* See m68000_board_sched.h. MIT, Retro-Recomp. */
#include "m68000_board_sched.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define MAX_BUDGET 0x10000000

static int awake(const RrBoardSched *s,int i) {
    return !s->halted[i] && !s->held[i] && (!s->cpu[i]->stopped() || s->cpu[i]->interrupt_pending());
}
uint64_t rr_sched_now(const RrBoardSched *s) {
    return s->running<0?s->now:s->clock[s->running]+(uint64_t)s->cpu[s->running]->elapsed();
}
/* Apply to a CPU that is at a boundary. `was_reset`: its reset line was asserted since the last boundary; `event`: the change comes from outside a run. */
static void apply(RrBoardSched *s,int i,unsigned level,int halted,int held,int was_reset,int event) {
    const int slept=!awake(s,i);
    const uint64_t now=rr_sched_now(s);
    const unsigned before=s->level[i];
    s->halted[i]=(uint8_t)(halted!=0);
    s->held[i]=(uint8_t)(held!=0);
    s->level[i]=(uint8_t)level;
    if(was_reset && !held) {
        s->cpu[i]->reset();                 /* also clears the stopped state and the CPU's copy of the level */
        s->late[i]=0;
        s->cpu[i]->set_level(s->level[i]);      /* what a handler the reset called may have changed */
    } else {
        if(event && !slept && level>before && s->clock[i]-now<s->sample_lead)s->late[i]=1;
        if(!s->late[i])s->cpu[i]->set_level(level);
    }
    if(slept && awake(s,i) && s->clock[i]<now)s->clock[i]=now;
}
static void change(RrBoardSched *s,int i,unsigned level,int halted,int held,int was_reset) {
    if(i==s->running) {
        s->own_change=1;s->own_level=(uint8_t)level;s->own_halt=(uint8_t)(halted!=0);s->own_held=(uint8_t)(held!=0);
        if(was_reset)s->own_reset=1;
    } else apply(s,i,level,halted,held,was_reset,s->running<0);
    if(s->running>=0)s->cpu[s->running]->give_back();
}
/* The lines as the board last set them: those of the running CPU may still wait for its boundary. */
static unsigned want_level(const RrBoardSched *s,int i) {return i==s->running && s->own_change?s->own_level:s->level[i];}
static int want_halt(const RrBoardSched *s,int i) {return i==s->running && s->own_change?s->own_halt:s->halted[i];}
static int want_held(const RrBoardSched *s,int i) {return i==s->running && s->own_change?s->own_held:s->held[i];}

void rr_sched_set_level(RrBoardSched *s,int i,unsigned level) {
    if(level!=want_level(s,i))change(s,i,level,want_halt(s,i),want_held(s,i),0);
}
void rr_sched_set_halt(RrBoardSched *s,int i,int halted) {
    if((halted!=0)!=want_halt(s,i))change(s,i,want_level(s,i),halted,want_held(s,i),0);
}
void rr_sched_set_reset(RrBoardSched *s,int i,int held) {
    if((held!=0)!=want_held(s,i))change(s,i,want_level(s,i),want_halt(s,i),held,1);
}
void rr_sched_pulse_reset(RrBoardSched *s,int i) {rr_sched_set_reset(s,i,1);rr_sched_set_reset(s,i,0);}
void rr_sched_hold_until(RrBoardSched *s,int i,uint64_t clock) {if(i!=s->running && s->clock[i]<clock)s->clock[i]=clock;}

void rr_sched_autovector_wait(RrBoardSched *s,int i) {
    const uint64_t now=rr_sched_now(s);
    const unsigned phase=(unsigned)(now%10u);
    s->cpu[i]->wait((int)((phase<7u?10u:20u)-phase+1u));
}

void rr_sched_init(RrBoardSched *s,const RrBoardCpuOps *const *cpus,int count,const int *order) {
    memset(s,0,sizeof *s);
    s->count=count;s->running=-1;
    for(int i=0;i<count;++i) {
        s->cpu[i]=cpus[i];s->held[i]=1;
        s->cpu[i]->init();
    }
    for(int place=0;place<count;++place)s->rank[order?order[place]:place]=(uint8_t)place;
}

void rr_sched_run_until(RrBoardSched *s,uint64_t target) {
    if(s->running>=0) {fputs("rr_sched_run_until called from a handler of its own CPUs\n",stderr);abort();}
    for(;;) {
        int next=-1;
        for(int i=0;i<s->count;++i) {
            if(s->clock[i]>=target || !awake(s,i))continue;
            if(next<0 || s->clock[i]<s->clock[next] || (s->clock[i]==s->clock[next] && s->rank[i]<s->rank[next]))next=i;
        }
        if(next<0)break;
        uint64_t limit=target;
        for(int i=0;i<s->count;++i) {
            if(i==next || !awake(s,i))continue;
            const uint64_t last=s->clock[i]+(s->rank[next]<s->rank[i]?1u:0u);
            if(last<limit)limit=last;
        }
        const uint64_t budget=s->late[next]?1u:limit-s->clock[next];
        s->running=next;s->own_change=s->own_reset=0;
        const int used=s->cpu[next]->run(budget>MAX_BUDGET?MAX_BUDGET:(int)budget);
        s->running=-1;
        s->clock[next]+=(uint64_t)used;
        s->now=s->clock[next];
        if(s->late[next]) {s->late[next]=0;if(!s->own_change)s->cpu[next]->set_level(s->level[next]);}
        if(s->own_change) {
            s->own_change=0;
            apply(s,next,s->own_level,s->own_halt,s->own_held,s->own_reset,0);
        }
    }
    for(int i=0;i<s->count;++i)if(s->clock[i]<target)s->clock[i]=target;     /* asleep: only the time passed */
    s->now=target;
}

/* ---------------------------------------------------------------- states */
static void put64(uint8_t *out,uint64_t v) {for(int i=0;i<8;++i)out[i]=(uint8_t)(v>>(8*i));}
static uint64_t get64(const uint8_t *in) {uint64_t v=0;for(int i=0;i<8;++i)v|=(uint64_t)in[i]<<(8*i);return v;}
size_t rr_sched_state_bytes(const RrBoardSched *s) {
    size_t size=1+8;
    for(int i=0;i<s->count;++i)size+=8+4+s->cpu[i]->state_bytes();
    return size;
}
void rr_sched_state_save(const RrBoardSched *s,uint8_t *out) {
    if(s->running>=0) {fputs("rr_sched_state_save called from a handler of its own CPUs\n",stderr);abort();}
    *out++=(uint8_t)s->count;put64(out,s->now);out+=8;
    for(int i=0;i<s->count;++i) {
        put64(out,s->clock[i]);out+=8;
        *out++=s->level[i];*out++=s->halted[i];*out++=s->held[i];*out++=s->late[i];
        s->cpu[i]->state_get(out);out+=s->cpu[i]->state_bytes();
    }
}
int rr_sched_state_load(RrBoardSched *s,const uint8_t *in,size_t size) {
    uint8_t kept[RR_SCHED_CPUS][256];
    if(size!=rr_sched_state_bytes(s) || in[0]!=s->count || s->running>=0)return 0;
    const uint8_t *at=in+9;
    for(int i=0;i<s->count;++i) {
        if(at[8]>7 || at[9]>1 || at[10]>1 || at[11]>1 || s->cpu[i]->state_bytes()>sizeof kept[i])return 0;
        at+=12+s->cpu[i]->state_bytes();
    }
    at=in+9;
    for(int i=0;i<s->count;++i) {
        s->cpu[i]->state_get(kept[i]);
        if(!s->cpu[i]->state_set(at+12)) {
            while(i-->0)s->cpu[i]->state_set(kept[i]);
            return 0;
        }
        at+=12+s->cpu[i]->state_bytes();
    }
    s->now=get64(in+1);at=in+9;
    for(int i=0;i<s->count;++i) {
        s->clock[i]=get64(at);s->level[i]=at[8];s->halted[i]=at[9];s->held[i]=at[10];s->late[i]=at[11];
        at+=12+s->cpu[i]->state_bytes();
    }
    s->own_change=s->own_reset=0;
    return 1;
}
