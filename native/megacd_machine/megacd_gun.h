/* The Mega-CD's light gun (Retro-Recomp's own code, MIT): the Mega Drive's own model (native/gun16.c, unchanged) on this machine's port 2, and the input scripts.
 * RR16_GUN comes from the disc (retro_gun_game.h, guns16.py): 0 compiles every hook to nothing. */
#ifndef RR_MEGACD_GUN_H
#define RR_MEGACD_GUN_H
#include <stdint.h>
#include <stdio.h>

/* The HV counter: the place of the beam when the bus is read (native/md_timing.h), or what a gun's sensor latched, as the VDP keeps it or while the level 2
 * handler runs. */
uint16_t rr_megacd_hv(int v30, int h40);

/* One line of an input script: `frame pad1 pad2` (hexadecimal masks, megacd_machine.h), and in a gun game `x y buttons` when the first gun is aimed (the picture's
 * dots and lines; 1 trigger, 2 aux, 4 secondary, 8 start, 16 off the picture). 0 at the end of the file or on a line that is not one. */
typedef struct { unsigned frame, pad1, pad2; int x, y, gun; } RrMegaCdInput;
int rr_megacd_input_line(FILE *file, RrMegaCdInput *line);
/* Aims the first gun as the line says; nothing in a game without one, or on a line without an aim. */
void rr_megacd_aim(const RrMegaCdInput *line);
#endif
