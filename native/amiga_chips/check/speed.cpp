// Time of one bus slot, the same blits on both (MIT).
#include "vaconfig.h"
#include "Emulator.h"
#include "Amiga.h"
#include "rr_amiga_chipset.h"
#include <chrono>
#include <cstdio>
#include <cstdlib>
namespace vamiga{struct RrBlitChecks{Emulator emu;
 void go(){emu.initialize();emu.set(ConfigScheme::A500_ECS_1MB);auto&a=emu.rrMain();auto&g=a.agnus;auto&b=g.blitter;auto*r=(RrBlitter*)calloc(1,rr_blitter_size());rr_blitter_init(r);
 struct{const char*n;u16 c0,c1;}k[]={{"copy A->D",0x9f0,0},{"object ABCD",0x4fca,0x4000},{"fill",0x9f0,0xa},{"line",0xb4a,0x51}};
 auto now=[]{return std::chrono::duration<double,std::nano>(std::chrono::steady_clock::now().time_since_epoch()).count();};
 for(int round=0;round<3;round++)for(auto&x:k){double t[2];uint64_t n[2]={0,0};
  for(int who=0;who<2;who++){double s=now();for(int i=0;i<1500;i++){
   RrBlitRegisters q{x.c0,x.c1,0xffff,0xffff,{0x20000,0x28000,0x30000,0x38000},{0,0,40,40},{0x8000,0xffff,0},(uint16_t)(x.c1&1?2:20),200};
   if(!who){b.bltcon0=q.con0;b.bltcon1=q.con1;b.bltapt=q.pointer[0];b.bltbpt=q.pointer[1];b.bltcpt=q.pointer[2];b.bltdpt=q.pointer[3];b.bltamod=b.bltbmod=0;b.bltcmod=b.bltdmod=40;b.bltafwm=b.bltalwm=0xffff;b.bltsizeH=q.width;b.bltsizeV=q.height;b.anew=0x8000;b.bnew=0xffff;g.dmacon=DMAEN|BLTEN;b.prepareBlit();b.beginBlit();g.pos.h=20;
    while(b.running){g.busOwner[20]=BusOwner::NONE;b.serviceEvent(g.id[SLOT_BLT]);n[0]++;}}
   else{rr_blitter_start(r,&q);RrBlitSlot o;while(rr_blitter_flags(r)&1){rr_blitter_slot(r,a.mem.chip,512*1024,1,&o);n[1]++;}}}
   t[who]=(now()-s)/n[who];}
  if(round)printf("%-12s vAmiga %.2f ns  ours %.2f ns per slot (%llu %llu)\n",x.n,t[0],t[1],(unsigned long long)n[0],(unsigned long long)n[1]);}
 }};}
int main(){static vamiga::RrBlitChecks c;c.go();fflush(stdout);std::_Exit(0);}
