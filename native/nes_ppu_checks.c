/* Authored bus activity only; compare hidden PPU state as well as video/audio. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "cyc_core.h"
#include "cyc_run.h"
#include "cyc_trace.h"
#include "cpu6502.h"
#include "hw_internal.h"
#include "retro_nes.h"
extern size_t rr_nes_apu_size(void);
extern void rr_nes_apu_save(uint8_t *);
extern void rr_nes_apu_load(const uint8_t *);
bool cyc_native_has(uint16_t pc){(void)pc;return false;}
void cyc_native_run(void){abort();}
static uint32_t seed;
static uint32_t next_value(void){seed^=seed<<13;seed^=seed>>17;seed^=seed<<5;return seed;}
static uint64_t hash_bytes(const void *data,size_t size){
    uint64_t h=14695981039346656037ULL;const unsigned char *p=data;
    while(size--)h=(h^*p++)*1099511628211ULL;return h;
}
#if RR_NES_FAST_PPU
void rr_nes_extra_sprites(bool enabled);
/* Twelve 8x8 objects on one line: the original units show the first eight;
 * the host option adds the others only on screen. Hidden PPU state, the
 * overflow flag and every bus fetch are the same with and without it. */
static int extra_sprites_check(void){
    uint64_t state[2];uint16_t line[2][256];
    for(int on=0;on<2;on++){
        cyc_power_on(0);cyc_run_power_on();rr_nes_extra_sprites(on!=0);
        if(!hw_cart.chr||hw_cart.chr_len<0x20)return 5;
        memset(hw_cart.chr,0,hw_cart.chr_len);memset(hw_cart.chr+0x10,0xff,8);
        memset(ppu.ciram,0,sizeof(ppu.ciram));memset(ppu.palette,0,sizeof(ppu.palette));
        ppu.palette[0]=0x0f;ppu.palette[0x11]=0x16;
        memset(ppu.oam,0xf8,sizeof(ppu.oam));
        for(unsigned n=0;n<12;n++){ppu.oam[n*4]=49;ppu.oam[n*4+1]=1;ppu.oam[n*4+2]=0;ppu.oam[n*4+3]=(uint8_t)(n*16);}
        for(unsigned k=0;k<2*29781;k++)(void)cpu_read(0,0); /* power-up register warm-up */
        cpu_write(0x2000,0,0);cpu_write(0x2001,0x1e,0);
        for(unsigned k=0;k<3*29781;k++)(void)cpu_read(0,0);
        state[on]=cyc_hw_state_hash()^hash_bytes(&ppu,sizeof(ppu));
        for(unsigned x=0;x<256;x++)line[on][x]=hw_frame_index[52*256+x];
    }
    rr_nes_extra_sprites(false);
    for(unsigned x=0;x<256;x++){
        bool object=(x&15)<8; /* eight-pixel objects every sixteen pixels */
        uint16_t original=object&&x<128?0x16:0x0f,extra=object&&x<192?0x16:0x0f;
        if(line[0][x]!=original||line[1][x]!=extra){
            fprintf(stderr,"x=%u off=%02x on=%02x\n",x,line[0][x],line[1][x]);return 6;
        }
    }
    if(state[0]!=state[1])return 7;
    puts("PASS: objects 9-12 shown only with the option; hidden PPU state, overflow and fetches unchanged.");
    return 0;
}
#endif
/* The APU alone, over long runs (the deferred cycles of nes_apu_batch.inc): channel and frame counter settings written at
 * random, runs of 1 to 40,000 cycles, the interrupt lines and the cycle count hashed on every cycle (a DMA stall or an IRQ
 * one cycle late shows at once), and the whole APU state, the sound and the machine hashed at the end of each run. */
static int apu_checks(unsigned mapper){
    static const uint16_t regs[]={
        0x4000,0x4001,0x4002,0x4003,0x4004,0x4005,0x4006,0x4007,0x4008,0x400a,0x400b,0x400c,0x400e,0x400f,
        0x4010,0x4011,0x4012,0x4013,0x4015,0x4017,0x4015,0x4017,0x4003,0x4007,0x400b,0x400f};
    uint8_t *state=malloc(rr_nes_apu_size());if(!state)return 4;
    for(unsigned scenario=0;scenario<28;scenario++){
        cyc_power_on((uint8_t)(scenario&3));cyc_run_power_on();
        if(scenario%3!=2)cyc_audio_enable(scenario&1?44100:48000);
        seed=0x9e3779b9u+scenario*7919u;cpu.i=0;
        for(unsigned segment=0;segment<14;segment++){
            unsigned changes=next_value()%7;
            if(segment==0)changes+=6;
            for(unsigned c=0;c<changes;c++){
                uint16_t reg=regs[next_value()%(sizeof(regs)/sizeof(regs[0]))];
                uint8_t value=(uint8_t)(next_value()>>8);
                if(reg==0x4015&&(next_value()&3))value|=0x0f;       /* mostly enabled */
                if(reg==0x4017&&(next_value()&1))value&=0xc0;
                if(reg==0x4010&&(next_value()&1))value&=0xcf;       /* no loop, a slow rate */
                cpu_write(reg,value,0);
            }
            unsigned kind=segment%4;
            unsigned length=1+next_value()%(kind==0?40000u:kind==1?3000u:kind==2?400u:40u);
            uint64_t trace=14695981039346656037ULL;
            cpu.do_irq=0;
            for(unsigned cycle=0;cycle<length;cycle++){
                uint32_t r=next_value();
                if((r&1023)==0){
                    switch((r>>10)%6){
                    case 0:(void)cpu_read(0x4015,0);break;
                    case 1:(void)cpu_read(0x4016,0);break;
                    case 2:(void)cpu_read(0x4017,0);break;
                    case 3:(void)cyc_hw_state_hash();break;
                    case 4:cpu_write(0x4014,(uint8_t)(r>>16),0);break;
                    default:cpu_write(0x4016,(uint8_t)((r>>16)&1),0);break;
                    }
                }else (void)cpu_read(0,(r&15)==0?CYC_POLL:0);
                if((r&0xfff)==7)cpu.do_irq=0;
                trace=(trace^(hw.irq_line|cpu.do_irq<<1|cpu.do_nmi<<2|(unsigned)(cyc_cycle_count()<<3)))*1099511628211ULL;
            }
            int16_t pcm[4096];size_t n;uint64_t sound=14695981039346656037ULL;
            while((n=cyc_audio_read(pcm,4096)))sound^=hash_bytes(pcm,n*sizeof(*pcm));
            rr_nes_apu_save(state);
            printf("A %u %u %u %llu %016llx %016llx %016llx %016llx %016llx\n",mapper,scenario,segment,
                (unsigned long long)cyc_cycle_count(),(unsigned long long)trace,(unsigned long long)hash_bytes(&cpu,sizeof(cpu)),
                (unsigned long long)sound,(unsigned long long)hash_bytes(state,rr_nes_apu_size()),
                (unsigned long long)cyc_hw_state_hash());
        }
    }
    free(state);return 0;
}
/* Sprites on every line, long uninterrupted runs: the random activity of main() rarely has a sprite in range (secondary OAM is
 * almost always the empty $FF), so this fills OAM with objects of every kind (clusters of nine on a line, 8 x 8 and 8 x 16, both
 * pattern tables, flips, priority, the left-column masks), fills the pattern memory with data and runs frames without a register
 * access, hashing the PPU, the picture and the machine every few hundred cycles. */
static int sprites_checks(void){
    for(unsigned align=0;align<4;align++)for(unsigned config=0;config<12;config++){
        cyc_power_on((uint8_t)align);cyc_run_power_on();
        seed=0x1234567u+align*977u+config*31337u;
        if(hw_cart.chr&&hw_cart.chr_len)for(size_t i=0;i<hw_cart.chr_len;i++)hw_cart.chr[i]=(uint8_t)(next_value()>>9);
        for(unsigned i=0;i<sizeof(ppu.ciram);i++)ppu.ciram[i]=(uint8_t)(next_value()>>5);
        for(unsigned i=0;i<32;i++)ppu.palette[i]=(uint8_t)(next_value()&0x3f);
        const unsigned cluster=config%3==0?9:config%3==1?3:1;   /* objects that share a line */
        for(unsigned n=0;n<64;n++){
            ppu.oam[n*4]=(uint8_t)(((n/cluster)*(config%4==3?5:11)+(next_value()&3))%232);
            ppu.oam[n*4+1]=(uint8_t)next_value();
            ppu.oam[n*4+2]=(uint8_t)(next_value()&0xe3);       /* palette, priority, both flips */
            ppu.oam[n*4+3]=(uint8_t)next_value();
        }
        static const uint8_t masks[4]={0x1e,0x1c,0x1a,0x18};
        cpu_write(0x2000,(uint8_t)(0x80*0|(config&1?0x20:0)|(config&2?0x08:0)|(config&4?0x10:0)),0);
        cpu_write(0x2005,(uint8_t)(next_value()),0);cpu_write(0x2005,(uint8_t)(next_value()&0xf7),0);
        cpu_write(0x2001,masks[(config>>2)&3],0);
        for(unsigned chunk=0;chunk<420;chunk++){
            for(unsigned k=0;k<331;k++)(void)cpu_read(0,0);
            rr_ppu_sync();
            printf("P %u %u %u %016llx %016llx %016llx %016llx\n",align,config,chunk,(unsigned long long)cyc_cycle_count(),
                (unsigned long long)hash_bytes(&ppu,sizeof(ppu)),(unsigned long long)hash_bytes(hw_frame_index,sizeof(hw_frame_index)),
                (unsigned long long)cyc_hw_state_hash());
        }
    }
    return 0;
}
/* ---- The MMC3's interrupt (mapper 4), `4 irq` ----
 * An authored 6502 program in the fixed bank, run by the interpreter. Its main loop draws actions from a table of pseudo-random
 * bytes: the PPU's pattern tables and 8x16 sprites, rendering off in the middle of a line, A12 toggled through $2006 and $2007,
 * latch 0 and small latches, $C001, $E000 and $E001 anywhere, OAM DMA, delays of every length. Its handler acknowledges and
 * re-arms. At the end of every CPU cycle the engine's own trace hook reads the cartridge's IRQ output and the line the CPU
 * sampled, without synchronizing anything: a deferred clock that caught up late shows the interrupt after the eager one. Printed:
 * the cycle of every rise of the output, then the CPU's bus and instruction trace and the per-cycle history of both signals. */
static uint8_t *irq_bank;static unsigned irq_at;
static void b1(unsigned v){irq_bank[irq_at-0xE000]=(uint8_t)v;irq_at++;}
static void b2(unsigned op,unsigned v){b1(op);b1(v);}
static void b3(unsigned op,unsigned a){b1(op);b1(a);b1(a>>8);}
static void back(unsigned op,unsigned to){b1(op);b1(to-(irq_at+1));}
static unsigned ahead(unsigned op){b1(op);b1(0);return irq_at-1;}
static void land(unsigned at){irq_bank[at-0xE000]=(uint8_t)(irq_at-(at+1));}
static void irq_program(uint8_t *bank){
    enum{NEXT=0xE700,LOW=0xE800,HIGH=0xE810};
    irq_bank=bank;irq_at=0xE000;
    b1(0x78);b1(0xD8);b2(0xA2,0xFF);b1(0x9A);                         /* SEI CLD LDX #$FF TXS */
    b2(0xA9,0);b3(0x8D,0x2000);b3(0x8D,0x2001);b3(0x8D,0x4015);b2(0xA9,0x40);b3(0x8D,0x4017);   /* the APU never interrupts */
    b2(0xA9,0);b2(0x85,0x10);b2(0xA9,0xF0);b2(0x85,0x11);              /* the action table's pointer */
    b3(0x2C,0x2002);
    for(unsigned i=0;i<2;i++){const unsigned wait=irq_at;b3(0x2C,0x2002);back(0x10,wait);}
    b2(0xA2,0);{const unsigned fill=irq_at;b3(0xBD,0xF000);b3(0x9D,0x0200);b1(0xE8);back(0xD0,fill);}
    b2(0xA9,2);b3(0x8D,0x4014);b2(0xA9,0x1E);b3(0x8D,0x2001);b1(0x58);   /* objects everywhere, rendering, CLI */
    const unsigned loop=irq_at;
    b3(0x20,NEXT);b2(0x29,0x0F);b1(0xAA);b3(0xBD,LOW);b2(0x85,0x12);b3(0xBD,HIGH);b2(0x85,0x13);b3(0x6C,0x0012);
    unsigned action[16];
#define RR_ACTION(n) action[n]=irq_at;
#define RR_END b3(0x4C,loop)
    RR_ACTION(0) b3(0x20,NEXT);b2(0x29,0x38);b3(0x8D,0x2000);RR_END;      /* pattern tables, 8x16 */
    RR_ACTION(1) b3(0x20,NEXT);b2(0x09,0x18);b3(0x8D,0x2001);RR_END;      /* rendering on */
    RR_ACTION(2) b3(0x20,NEXT);b2(0x29,0x18);b3(0x8D,0x2001);RR_END;      /* rendering off or half off, anywhere */
    RR_ACTION(3) b2(0xA9,0);b3(0x8D,0x2001);b2(0xA2,6);                   /* A12 through $2006, blanked */
    {const unsigned toggle=irq_at;b3(0x20,NEXT);b2(0x29,0x10);b3(0x8D,0x2006);b2(0xA9,0);b3(0x8D,0x2006);
     b3(0x20,NEXT);b2(0x29,0x07);b1(0xA8);{const unsigned wait=irq_at;b1(0x88);back(0x10,wait);}b1(0xCA);back(0xD0,toggle);}
    b2(0xA9,0x1E);b3(0x8D,0x2001);RR_END;
    RR_ACTION(4) b3(0x20,NEXT);b2(0x29,0x1F);b3(0x8D,0x2006);b3(0x20,NEXT);b3(0x8D,0x2006);b3(0xAD,0x2007);b3(0x8D,0x2007);RR_END;
    RR_ACTION(5) b3(0x20,NEXT);b2(0x29,0x07);b3(0x8D,0xC000);RR_END;      /* a small latch */
    RR_ACTION(6) b2(0xA9,0);b3(0x8D,0xC000);b3(0x8D,0xC001);RR_END;       /* latch 0 */
    RR_ACTION(7) b3(0x8D,0xC001);RR_END;
    RR_ACTION(8) b3(0x8D,0xE000);RR_END;
    RR_ACTION(9) b3(0x8D,0xE001);RR_END;
    RR_ACTION(10) b3(0x8D,0xE000);b3(0x8D,0xE001);b1(0x58);RR_END;
    RR_ACTION(11) b3(0x20,NEXT);b1(0xAA);b1(0xE8);{const unsigned wait=irq_at;b1(0xCA);back(0xD0,wait);}RR_END;
    RR_ACTION(12) b2(0xA2,0);b2(0xA0,4);{const unsigned wait=irq_at;b1(0xCA);back(0xD0,wait);b1(0x88);back(0xD0,wait);}RR_END;
    RR_ACTION(13) b3(0x2C,0x2002);b3(0x8D,0xE001);RR_END;
    RR_ACTION(14) b2(0xA9,2);b3(0x8D,0x4014);RR_END;                      /* DMA cycles */
    RR_ACTION(15) b1(0xEA);b2(0xA5,0);b3(0xBD,0x10FF);b2(0xE6,0x14);b1(0x48);b1(0x68);b1(0xEA);RR_END;   /* other lengths */
#undef RR_ACTION
#undef RR_END
    const unsigned irq=irq_at;
    b1(0x48);b1(0x8A);b1(0x48);b1(0x98);b1(0x48);b3(0x8D,0xE000);b2(0xE6,0x20);
    b3(0x20,NEXT);b2(0x29,0x07);
    {const unsigned leave=ahead(0xF0);b2(0xC9,0x04);const unsigned arm=ahead(0x90);
     b3(0x20,NEXT);b2(0x29,0x1F);b3(0x8D,0xC000);
     land(arm);b3(0x8D,0xE001);land(leave);}
    b1(0x68);b1(0xA8);b1(0x68);b1(0xAA);b1(0x68);b1(0x40);
    const unsigned nmi=irq_at;b1(0x40);
    irq_at=NEXT;                                                         /* A = the next byte of $F000-$F7FF, X kept */
    b2(0xA0,0);b2(0xB1,0x10);b1(0x48);b2(0xE6,0x10);
    {const unsigned done=ahead(0xD0);b2(0xE6,0x11);b2(0xA5,0x11);b2(0xC9,0xF8);const unsigned inside=ahead(0xD0);
     b2(0xA9,0xF0);b2(0x85,0x11);land(done);land(inside);}
    b1(0x68);b1(0x60);
    for(unsigned i=0;i<16;i++){bank[LOW-0xE000+i]=(uint8_t)action[i];bank[HIGH-0xE000+i]=(uint8_t)(action[i]>>8);}
    bank[0x1FFA]=(uint8_t)nmi;bank[0x1FFB]=(uint8_t)(nmi>>8);bank[0x1FFC]=0;bank[0x1FFD]=0xE0;
    bank[0x1FFE]=(uint8_t)irq;bank[0x1FFF]=(uint8_t)(irq>>8);
}
static uint64_t irq_history;static unsigned irq_rises[7];static uint32_t irq_2006_at,irq_e001_at;
static uint8_t irq_out_was,irq_w2000,irq_w2001,irq_wc000;
static void irq_hook(const CycTraceCycle *c){
    if(c->kind=='W'&&!c->dma){
        if(c->addr==0x2000)irq_w2000=c->value;else if(c->addr==0x2001)irq_w2001=c->value;
        else if(c->addr==0x2006)irq_2006_at=c->index;else if(c->addr==0xC000)irq_wc000=c->value;
        else if(c->addr==0xE001)irq_e001_at=c->index;
    }
    const unsigned out=hw_cart.m.irq_out!=0,line=hw_irq_line()?1u:0u;
    irq_history=(irq_history^(out|line<<1))*1099511628211ULL;
    if(out&&!irq_out_was){
        printf("R %u\n",(unsigned)c->index);
        irq_rises[0]++;irq_rises[1]+=(irq_w2000&0x20)!=0;irq_rises[2]+=(irq_w2000&0x10)!=0;
        irq_rises[3]+=(irq_w2001&0x18)==0;irq_rises[4]+=irq_wc000==0;
        irq_rises[5]+=c->index-irq_2006_at<40;irq_rises[6]+=c->index-irq_e001_at<40;
    }
    irq_out_was=(uint8_t)out;
}
static int irq_checks(void){
    const size_t size=16+65536;uint8_t *rom=calloc(1,size);if(!rom)return 2;
    memcpy(rom,"NES\032",4);rom[4]=4;rom[6]=0x40;memset(rom+16,0xea,65536);
    uint8_t *bank=rom+16+7*8192;irq_program(bank);
    cyc_trace_cycle_hook=irq_hook;
    for(unsigned run=0;run<4;run++){
        seed=0x51f0a3c5u+run*104729u;
        for(unsigned i=0;i<2048;i++)bank[0x1000+i]=(uint8_t)(next_value()>>13);
        cyc_trace_enabled=false;if(!cyc_load_ines(rom,size))return 3;
        for(unsigned align=0;align<4;align++){
            cyc_trace_enabled=false;cyc_power_on((uint8_t)align);cyc_run_power_on();
            for(size_t i=0;i<hw_cart.chr_len;i++)hw_cart.chr[i]=(uint8_t)(next_value()>>7);
            for(unsigned i=0;i<sizeof(ppu.ciram);i++)ppu.ciram[i]=(uint8_t)(next_value()>>5);
            cyc_trace_hash=0;cyc_trace_cycle=0;irq_history=0;irq_out_was=0;irq_w2000=irq_w2001=irq_wc000=0;
            irq_2006_at=irq_e001_at=0;cyc_trace_enabled=true;
            for(unsigned block=0;block<200;block++){
                for(unsigned k=0;k<1000;k++)cpu_interp_step();
                printf("T %u %u %u %llu %04x %016llx %016llx\n",run,align,block,(unsigned long long)cyc_cycle_count(),
                    (unsigned)cpu.pc,(unsigned long long)cyc_trace_hash,(unsigned long long)irq_history);
            }
        }
    }
    cyc_trace_enabled=false;free(rom);
    printf("C %u %u %u %u %u %u %u\n",irq_rises[0],irq_rises[1],irq_rises[2],irq_rises[3],irq_rises[4],irq_rises[5],irq_rises[6]);
    return 0;
}
/* ---- MC-ACC (mapper 4, submapper 3), `4 acc` ----
 * The counter is clocked by the falls of A12 alone, on the first of every eight; $C001 starts the eight again. The address
 * hook is fed directly, so the count of falls is exact. The deferred clock is not used for this board. */
static void acc_falls(unsigned n){while(n--){hw_cart_ppu_addr(0x1000);hw_cart_ppu_addr(0x0000);}}
static void acc_arm(unsigned latch){
    cpu_write(0xC000,(uint8_t)latch,0);cpu_write(0xC001,0,0);cpu_write(0xE000,0,0);cpu_write(0xE001,0,0);
}
static int acc_checks(void){
    cyc_power_on(0);cyc_run_power_on();
#if RR_NES_FAST_PPU
    {extern bool rr_ppu_lazy;for(unsigned k=0;k<2000;k++)(void)cpu_read(0,0);if(rr_ppu_lazy)return 10;}
#endif
    for(unsigned latch=0;latch<5;latch++){
        acc_arm(latch);
        for(unsigned k=0;k<64;k++)hw_cart_ppu_addr(0x1000);           /* a rise, or A12 high for long, is no clock */
        if(hw_cart.m.irq_out)return 11;
        acc_falls(8*latch);if(latch&&hw_cart.m.irq_out)return 12;      /* latch clocks so far, one short */
        acc_falls(1);if(!hw_cart.m.irq_out)return 13;                  /* fall 8*latch+1 */
    }
    acc_arm(1);acc_falls(3);acc_arm(1);                                 /* $C001 in the middle of the eight */
    acc_falls(1);if(hw_cart.m.irq_out)return 14;                       /* clocks at once: the reload */
    acc_falls(7);if(hw_cart.m.irq_out)return 15;
    acc_falls(1);if(!hw_cart.m.irq_out)return 16;
    puts("acc ok");return 0;
}
/* ---- Mapper 4 submappers 1 (MMC6) and 2 (mirroring wired on the board), `4 mmc6` and `4 wired` ----
 * The cartridge bus is read and written directly: $7000-$73FF is 1 KiB in two halves behind $8000 bit 5 and $A001. */
static bool bus_read(uint16_t addr,uint8_t *value){return hw_cart_cpu_read(addr,value);}
static int mmc6_checks(void){
    uint8_t v=0;
    cyc_power_on(0);cyc_run_power_on();
    hw_cart_cpu_write(0x7000,0x55);if(bus_read(0x7000,&v))return 20;           /* master enable off: open bus */
    hw_cart_cpu_write(0x8000,0x20);hw_cart_cpu_write(0xA001,0xF0);
    if(bus_read(0x6000,&v))return 21;                                          /* $6000-$6FFF has no RAM */
    hw_cart_cpu_write(0x7000,0x11);hw_cart_cpu_write(0x7200,0x22);
    if(!bus_read(0x7000,&v)||v!=0x11)return 22;
    if(!bus_read(0x7200,&v)||v!=0x22)return 23;
    if(!bus_read(0x7400,&v)||v!=0x11)return 24;                                 /* 1 KiB mirrored through $7FFF */
    if(!bus_read(0x7E00,&v)||v!=0x22)return 25;
    hw_cart_cpu_write(0xA001,0x30);                                            /* the first half only */
    if(!bus_read(0x7000,&v)||v!=0x11)return 26;
    if(!bus_read(0x7200,&v)||v!=0)return 27;                                    /* the other half reads zero */
    hw_cart_cpu_write(0x7200,0x99);hw_cart_cpu_write(0xA001,0xF0);
    if(!bus_read(0x7200,&v)||v!=0x22)return 28;                                 /* its write was refused */
    hw_cart_cpu_write(0xA001,0x20);                                            /* read only: a write is refused */
    hw_cart_cpu_write(0x7000,0x77);hw_cart_cpu_write(0xA001,0xF0);
    if(!bus_read(0x7000,&v)||v!=0x11)return 29;
    hw_cart_cpu_write(0xA001,0x10);                                            /* write without read: refused, bus open */
    hw_cart_cpu_write(0x7000,0x66);if(bus_read(0x7000,&v))return 30;
    hw_cart_cpu_write(0xA001,0xF0);if(!bus_read(0x7000,&v)||v!=0x11)return 31;
    hw_cart_cpu_write(0x8000,0x00);hw_cart_cpu_write(0x8000,0x20);             /* master off clears $A001 */
    if(bus_read(0x7000,&v))return 32;
    puts("mmc6 ok");return 0;
}
static int wired_checks(void){
    cyc_power_on(0);cyc_run_power_on();
    const unsigned first=hw_cart.mirroring;                                    /* the header's: vertical */
    if(first!=HW_MIRROR_VERTICAL)return 40;
    hw_cart_cpu_write(0xA000,1);if(hw_cart.mirroring!=first)return 41;         /* $A000 does not switch it */
    puts("wired ok");return 0;
}
int main(int argc,char **argv){
    unsigned mapper=argc>1?(unsigned)atoi(argv[1]):0;
    size_t prg=mapper==0?32768:mapper==153?524288:65536,size=16+prg;
    uint8_t *rom=calloc(1,size);if(!rom)return 2;memcpy(rom,"NES\032",4);
    rom[4]=(uint8_t)(prg/16384);rom[6]=(uint8_t)(mapper<<4);rom[7]=(uint8_t)(mapper&0xf0);
    if(mapper==153){rom[7]|=8;rom[10]=0x70;rom[11]=7;}
    memset(rom+16,0xea,prg);
    for(size_t pos=16;pos<size;pos+=4096){
        rom[pos+4090]=rom[pos+4092]=rom[pos+4094]=0;
        rom[pos+4091]=rom[pos+4093]=rom[pos+4095]=0x80;
    }
    if(argc>2&&!strcmp(argv[2],"acc")){rom[7]|=8;rom[8]=0x30;rom[10]=7;rom[11]=7;}   /* NES 2.0, submapper 3 */
    if(argc>2&&!strcmp(argv[2],"mmc6")){rom[7]|=8;rom[8]=0x10;rom[10]=0x40;rom[11]=7;}  /* NES 2.0, submapper 1, 1 KiB battery RAM */
    if(argc>2&&!strcmp(argv[2],"wired")){rom[6]|=1;rom[7]|=8;rom[8]=0x20;rom[11]=7;}    /* NES 2.0, submapper 2, vertical */
    if(!cyc_load_ines(rom,size))return 3;free(rom);cyc_run_native=false;
    if(getenv("RR_NES_CHECK_EXACT"))rr_nes_exact=true;   /* the run-time switch of the fast machine (retro_nes.h): compared with the original too */
    if(argc>2&&!strcmp(argv[2],"apu"))return apu_checks(mapper);
    if(argc>2&&!strcmp(argv[2],"sprites"))return sprites_checks();
    if(argc>2&&!strcmp(argv[2],"irq"))return irq_checks();
    if(argc>2&&!strcmp(argv[2],"acc"))return acc_checks();
    if(argc>2&&!strcmp(argv[2],"mmc6"))return mmc6_checks();
    if(argc>2&&!strcmp(argv[2],"wired"))return wired_checks();
#if RR_NES_FAST_PPU
    if(argc>2&&!strcmp(argv[2],"extra"))return extra_sprites_check();
    if(argc>2&&!strcmp(argv[2],"engaged")){ /* whether this board runs the deferred clock, and does defer edges */
        extern bool rr_ppu_lazy;extern unsigned rr_ppu_room;
        cyc_power_on(0);cyc_run_power_on();
        bool lazy=rr_ppu_lazy&&rr_ppu_room>1;
        for(unsigned k=0;k<2000;k++)(void)cpu_read(0,0);
        puts(lazy&&rr_ppu_lazy?"deferred":"eager");return 0;
    }
#endif
    uint8_t *audio_state=malloc(rr_nes_apu_size());if(!audio_state)return 4;
    static const uint16_t audio_regs[]={
        0x4000,0x4001,0x4002,0x4003,0x4004,0x4005,0x4006,0x4007,
        0x4008,0x400a,0x400b,0x400c,0x400e,0x400f,0x4010,0x4011,0x4012,0x4013,0x4015,0x4017};
    for(unsigned align=0;align<4;align++){
        cyc_power_on((uint8_t)align);cyc_run_power_on();cyc_audio_enable(48000);seed=1+align;
        for(unsigned i=0;i<256;i++)ppu.oam[i]=(uint8_t)(i*19);
        /* Pattern data that differs from byte to byte, so that tiles and sprites (flipped ones too) fetch something. */
        if(hw_cart.chr&&hw_cart.chr_len)for(size_t i=0;i<hw_cart.chr_len;i++)hw_cart.chr[i]=(uint8_t)(next_value()>>11);
        for(unsigned i=0;i<sizeof(ppu.ciram);i++)ppu.ciram[i]=(uint8_t)(i*23);
        for(unsigned i=0;i<32;i++)ppu.palette[i]=(uint8_t)(i*3);
        for(unsigned iteration=0;iteration<700;iteration++){
            uint32_t value=next_value();
            cpu_write(0x2000,(uint8_t)(value>>8),0);
            cpu_write(0x2001,(iteration%23)==0?0:(uint8_t)(value|0x18),0);
            if(iteration%2==0)cpu_write((uint16_t)(0x2000+(value&7)),(uint8_t)(value>>16),0);
            if(iteration%3==0)(void)cpu_read((uint16_t)(0x2000+((value>>4)&7)),0);
            if(iteration%17==0)cpu_write(0x4014,(uint8_t)(value&7),0);
            if(iteration%11==0)cpu_write((uint16_t)(0x8000+(value&0x7001)),(uint8_t)(value>>24),0);
            cpu_write(audio_regs[iteration%20],(uint8_t)(value>>16),0);
            if(iteration%19==0)cpu_write(0x4015,31,0);
            if(iteration%29==0)apu_debug_set_noise((uint16_t)(value&0x7fff),(uint16_t)(value&0xff));
            if(iteration%37==0){
                rr_nes_apu_save(audio_state);
                cpu_write(0x4011,(uint8_t)value,0);
                for(unsigned k=0;k<23;k++)(void)cpu_read(0,0);
                rr_nes_apu_load(audio_state);
            }
            if(iteration%103==0){apu_audio_enable(false,0);cyc_audio_enable((iteration&1)?44100:48000);}
            for(unsigned clock=0;clock<128+(value&63);clock++){
                (void)cpu_read(0,0);
                if((clock&31)==17)(void)cpu_read(0x2002,0);
            }
            int16_t pcm[4096];size_t n;uint64_t sound=14695981039346656037ULL;
            while((n=cyc_audio_read(pcm,4096)))sound^=hash_bytes(pcm,n*sizeof(*pcm));
            rr_nes_apu_save(audio_state);
            /* Observing the machine first runs any deferred PPU edges. */
            uint64_t hw_hash=cyc_hw_state_hash();
            if(getenv("RR_PPU_SPR")){   /* Diagnostic: the sprite units of every checkpoint, to see what the checks reach */
                fprintf(stderr,"S %u %u:",align,iteration);
                for(unsigned k=0;k<8;k++)fprintf(stderr," %02x/%02x/%02x/%02x",ppu.spr_lo[k],ppu.spr_hi[k],ppu.spr_attr[k],ppu.spr_x[k]);
                fprintf(stderr," sl=%u dot=%u\n",ppu.scanline,ppu.dot);
            }
            {   /* Diagnostic: RR_PPU_DUMP=align:iteration writes the whole PPU of that checkpoint to stderr, to compare two builds. */
                const char *dump=getenv("RR_PPU_DUMP");unsigned da,di;
                if(dump&&sscanf(dump,"%u:%u",&da,&di)==2&&da==align&&di==iteration){
                    const unsigned char *p=(const unsigned char *)&ppu;
                    for(size_t k=0;k<sizeof(ppu);k++)fprintf(stderr,"%02x%s",p[k],(k&31)==31?"\n":"");
                    fprintf(stderr,"\n");
                }
            }
            /* The CPU's interrupt inputs and edges show when /NMI and /IRQ were sampled. */
            printf("%u %u %u %llu %016llx %016llx %016llx %016llx %016llx %016llx %016llx\n",RR_NES_PAL,align,iteration,
                (unsigned long long)cyc_cycle_count(),(unsigned long long)hash_bytes(&cpu,sizeof(cpu)),
                (unsigned long long)hash_bytes(&ppu,sizeof(ppu)),
                (unsigned long long)hash_bytes(hw_frame_index,sizeof(hw_frame_index)),
                (unsigned long long)hw_hash,(unsigned long long)cyc_mem_state_hash(),(unsigned long long)sound,
                (unsigned long long)hash_bytes(audio_state,rr_nes_apu_size()));
        }
    }
    /* /NMI is sampled at one tick of each CPU cycle and the PPU sets vblank at one dot. Where that dot falls in the
     * cycle depends on the clock alignment and on the frame (the frame is not a whole number of CPU cycles), so
     * this follows four vblanks from each alignment and prints the CPU and PPU state of the cycles around each, to
     * hold a deferred clock to the tick by tick one where /NMI is sampled just before or just after the dot. */
    {
        const unsigned frame=(RR_PRERENDER+1u)*341u;
        for(unsigned align=0;align<4;align++){
            cyc_power_on((uint8_t)align);cyc_run_power_on();
            cpu_write(0x2001,0,0);cpu_write(0x2000,0x80,0);
            for(unsigned vblank=0;vblank<4;vblank++){
                rr_ppu_sync();
                unsigned position=ppu.scanline*341u+ppu.dot;
                unsigned dots=(241u*341u+1u+frame-position)%frame;
                unsigned cycles=(unsigned)((unsigned long long)dots*RR_PPU_DIV/RR_CPU_DIV);
                for(unsigned k=0;k+8<cycles;k++)(void)cpu_read(0,0);
                for(unsigned k=0;k<24;k++){
                    (void)cpu_read(0,0);rr_ppu_sync();
                    printf("N %u %u %u %016llx %016llx\n",align,vblank,k,(unsigned long long)hash_bytes(&cpu,sizeof(cpu)),
                        (unsigned long long)hash_bytes(&ppu,sizeof(ppu)));
                }
                cpu_read(0x2002,0); /* clear the flag: the next vblank is a new edge */
            }
        }
    }
    free(audio_state);return 0;
}
