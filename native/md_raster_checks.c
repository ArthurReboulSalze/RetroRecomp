/* Authored row patterns. No cartridge, external image or guest-memory patch. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "video/genesis_vdp.h"
extern int gvdp_render_scanline_latched(GVDP *,int,uint8_t *,uint16_t,uint16_t);
unsigned machine_vdp_phase(void) { return 0; }
static unsigned checks;
#define CHECK(ok) do { ++checks; if(!(ok)){fprintf(stderr,"FAIL %d: %s\n",__LINE__,#ok);exit(1);} }while(0)
static uint8_t out[GVDP_MAX_WIDTH];
/* The table bits each width ignores: the same picture whatever they hold, and a bit in use moves the table (the control). */
static void tables(int h40) {
 const unsigned window_unused=h40?0x3:0x1,window_used=h40?0x4:0x2,sprite_unused=h40?1:0,sprite_used=h40?2:1;
 for(unsigned ignored=0;ignored<=window_unused;++ignored)for(unsigned used=0;used<2;++used) {
  GVDP v;gvdp_init(&v);
  v.reg[1]=0x40;v.reg[12]=h40?0x81:0;v.reg[2]=0x30;v.reg[4]=7;v.reg[13]=0x3f;v.reg[16]=1;
  v.reg[3]=(uint8_t)(0x20|ignored|(used?window_used:0));v.reg[18]=0x80|25;v.reg[5]=0x68;
  for(unsigned x=0;x<32;++x)v.vram[32+x]=0x55;
  for(unsigned x=0;x<64;++x)v.vram[0x8000+25*(h40?128:64)+x*2+1]=1;
  CHECK(gvdp_render_scanline_latched(&v,199,out,0,0)==(h40?320:256) && out[16]==0);
  CHECK(gvdp_render_scanline_latched(&v,200,out,0,0)>0 && out[16]==(used?0:5));
 }
 for(unsigned ignored=0;ignored<=sprite_unused;++ignored)for(unsigned used=0;used<2;++used) {
  GVDP v;gvdp_init(&v);
  v.reg[1]=0x40;v.reg[12]=h40?0x81:0;v.reg[2]=0x30;v.reg[3]=0x20;v.reg[4]=7;v.reg[13]=0x3f;v.reg[16]=1;
  v.reg[5]=(uint8_t)(0x60|(ignored&sprite_unused)|(used?sprite_used:0));
  for(unsigned x=0;x<32;++x)v.vram[32+x]=0x66;
  v.vram[0xc001]=128+8;v.vram[0xc005]=1;v.vram[0xc007]=128+16;
  CHECK(gvdp_render_scanline_latched(&v,8,out,0,0)>0 && out[16]==(used?0:6));
 }
}
int main(void) {
 tables(0);tables(1);
 for(unsigned h40=0;h40<2;++h40) for(unsigned im2=0;im2<2;++im2) for(unsigned plane=0;plane<2;++plane) {
  GVDP v;gvdp_init(&v);unsigned density=im2?2:1,rows=8*density,width=h40?320:256;
  v.reg[1]=0x40;v.reg[12]=(h40?0x81:0)|(im2?6:0);
  v.reg[2]=0x38;v.reg[4]=6;v.reg[5]=0x68;v.reg[16]=1;
  unsigned base=plane?0xc000:0xe000;
  for(unsigned i=0;i<64*32;++i)v.vram[base+i*2+1]=1;
  for(unsigned y=0;y<rows;++y)for(unsigned x=0;x<4;++x)v.vram[32*density+y*4+x]=(uint8_t)(((y%15+1)<<4)|(y%15+1));
  for(unsigned y=0;y<224*density;++y) {
   uint16_t latched[2]={0,0};
   /* A late horizontal IRQ changes the live words. This row still consumes
    * the values fetched before that IRQ; the following row can use the new
    * words. Framebuffer filtering cannot satisfy these index expectations. */
   v.vsram[0]=v.vsram[1]=3;
   CHECK(gvdp_render_scanline_latched(&v,y,out,latched[0],latched[1])==(int)width);
   for(unsigned x=0;x<width;++x)CHECK(out[x]==(uint8_t)(y%rows%15+1));
   CHECK(v.vsram[0]==3 && v.vsram[1]==3);
   CHECK(gvdp_render_scanline(&v,y,out)==(int)width);
   CHECK(out[0]==(uint8_t)((y+3)%rows%15+1));
   CHECK(gvdp_render_scanline_latched(&v,y+1,out,3,3)==(int)width);
   CHECK(out[0]==(uint8_t)((y+4)%rows%15+1));
  }
  v.reg[11]=4;v.vsram[0]=v.vsram[1]=5;
  CHECK(gvdp_render_scanline_latched(&v,0,out,0,0)==(int)width);
  CHECK(out[0]==6); /* two-cell mode uses its live column words */
 }
 printf("{\"checks\":%u,\"full_plane_scroll_latched_before_irq\":true,\"live_vsram_preserved\":true,\"table_bases\":true,\"two_cell_scroll_preserved\":true,\"passed\":true}\n",checks);
 return 0;
}
