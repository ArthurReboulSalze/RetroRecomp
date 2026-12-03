/* What native/gun16.c asks of its machine, given by the Mega-CD (Retro-Recomp's own code, MIT). It takes the place of native/retro_console16.h in this project. */
#ifndef RR_MEGACD_CONSOLE16_H
#define RR_MEGACD_CONSOLE16_H
#define RR16_MD 1
#include "retro_gun_game.h"
#include "gun16.h"
#include "megacd_machine.h"
#include "genesis_machine.h"
#define g_machine (*rr_megacd())
/* The Menacer's dots on this machine: 304 of 320 (Genesis Plus GX; 289 on the Mega Drive). */
static inline uint8_t rr_megacd_gun_hcounter(int x, int width, int offset, bool menacer)
{ return rr_md_gun_hcounter(menacer ? x * 304 / 320 : x, width, offset, false); }
#define rr_md_gun_hcounter rr_megacd_gun_hcounter
int rr16_visible_width(void);
int rr16_raster_height(void);
#endif
