/* Authored case for the start of an ADPCM voice on the X68000 machine base: the adapted x68k/dmac.c and x68k/adpcm.c
 * (tools/x68000_base74.py) with authored bytes. A game arms DMA channel 3, then starts the chip: every byte must reach a
 * chip that is already playing. No ROM, disk or firmware. tests/test_x68000_adpcm.py reads the printed line. */
#include <stdio.h>

#include "common.h"
#include "prop.h"
#include "pia.h"
#include "adpcm.h"
#include "dmac.h"
#include "memory.h"

DWORD BusErrFlag = 0;
BYTE Mcry_LRTiming = 0;
Win68Conf Config;
static BYTE bus[0x100];
static unsigned received, dropped, first = 0x100;

static void device(BYTE data)
{
   /* The status read tells whether the chip is playing at the moment the byte arrives. */
   int playing = ADPCM_Read(0xe92001) == 0xc0;
   if (!playing) ++dropped;
   else if (!received++) first = data;
   ADPCM_Write(0xe92003, data);
}

BYTE FASTCALL dma_readmem24(DWORD adr) { return bus[adr & 0xff]; }
WORD FASTCALL dma_readmem24_word(DWORD adr) { return (WORD)(bus[adr & 0xff] << 8 | bus[(adr + 1) & 0xff]); }
DWORD FASTCALL dma_readmem24_dword(DWORD adr) { return (DWORD)dma_readmem24_word(adr) << 16 | dma_readmem24_word(adr + 2); }
void FASTCALL dma_writemem24(DWORD adr, BYTE data) { if ((adr & 0xffffff) == 0xe92003) device(data); else bus[adr & 0xff] = data; }
void FASTCALL dma_writemem24_word(DWORD adr, WORD data) { (void)adr; (void)data; }
void FASTCALL dma_writemem24_dword(DWORD adr, DWORD data) { (void)adr; (void)data; }
void IRQH_IRQCallBack(BYTE irq) { (void)irq; }
void IRQH_Int(BYTE irq, void *handler) { (void)irq; (void)handler; }
int FDC_IsDataReady(void) { return 0; }
int SASI_IsReady(void) { return 0; }

static void reg(unsigned offset, unsigned value) { DMA_Write(0xe840c0 + offset, (BYTE)value); }

int main(void)
{
   unsigned i;
   for (i = 0; i < 8; i++) bus[0x10 + i] = (BYTE)(0x21 + i);
   ADPCM_Init(44100);
   DMA_Init();
   DMA_SetReadyCB(3, ADPCM_IsReady);
   reg(0x04, 0x80);
   reg(0x05, 0x32);
   reg(0x06, 0x04);
   reg(0x0a, 0), reg(0x0b, 4);                                  /* four bytes */
   reg(0x0c, 0), reg(0x0d, 0), reg(0x0e, 0), reg(0x0f, 0x10);
   reg(0x14, 0), reg(0x15, 0xe9), reg(0x16, 0x20), reg(0x17, 0x03);
   reg(0x07, 0x80);                                             /* the channel starts before the chip */
   ADPCM_Write(0xe92001, 0x02);                                 /* the chip starts */
   for (i = 0; i < 4000 && (DMA[3].CSR & 0x80) == 0; i++) ADPCM_PreUpdate(2000);
   printf("voice received=%u dropped=%u first=%02x mtc=%u\n", received, dropped, first, DMA[3].MTC);
   return 0;
}
