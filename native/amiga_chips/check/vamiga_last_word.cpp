// vAmiga alone: a fill of four words through its fast Blitter (levels 0, 1) and its exact one (level 2), by channels (MIT).
#include "vaconfig.h"
#include "Emulator.h"
#include "Amiga.h"
#include <cstdio>
#include <cstdlib>
#include <cstring>
namespace vamiga{struct RrBlitChecks{ Emulator emu;
 void go(){emu.initialize();emu.set(ConfigScheme::A500_ECS_1MB);auto&a=emu.rrMain();auto&g=a.agnus;auto&b=g.blitter;
 for(int use:{0xf,0xb,0xd,0x9,0x7})for(int level:{0,1,2}){
  for(int i=0;i<0x60000;i++)a.mem.chip[i]=0; for(int i=0;i<4;i++){a.mem.chip[0x10001+2*i]=0x10;a.mem.chip[0x10000+2*i]=0x01;}
  b.bltcon0=use<<8|(use&8?0xf0:0xcc);b.bltcon1=0x12;b.bltapt=b.bltbpt=0x10006;b.bltcpt=0x30006;b.bltdpt=0x40006;b.bltamod=b.bltbmod=b.bltcmod=b.bltdmod=0;b.bltafwm=b.bltalwm=0xffff;b.bltsizeH=4;b.bltsizeV=1;b.aold=b.bold=0;
  g.dmacon=DMAEN|BLTEN;b.prepareBlit();
  if(level==2){b.beginBlit();for(int s=0;b.running&&s<200;s++){g.pos.h=20;g.busOwner[20]=BusOwner::NONE;b.serviceEvent(g.id[SLOT_BLT]);}}
  else b.beginFastCopyBlit();
  printf("channels %x level %d D:",use,level);for(int i=0;i<4;i++)printf(" %02x%02x",a.mem.chip[0x40000+2*i],a.mem.chip[0x40001+2*i]);printf("\n");
 }}};}
int main(){static vamiga::RrBlitChecks c;c.go();fflush(stdout);std::_Exit(0);}
