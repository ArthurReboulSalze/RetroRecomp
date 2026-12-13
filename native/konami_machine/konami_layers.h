/* The three layers of a 052109 in the order a 053251 gives them, and the palette with its shadows: what the boards of konami_board2.c and konami_board3.c share.
 *
 * The priority encoder follows src/mame/konami/k053251.cpp (BSD-3-Clause, Fabio Priuli, Acho A. Tang, R. Belmont), the shadows and the dimming src/emu/dipalette.cpp and
 * src/lib/util/palette.cpp (BSD-3-Clause, Aaron Giles), at the revision of the Konami catalogue; see licenses/konami-machine.md. */
#ifndef RR_KONAMI_LAYERS_H
#define RR_KONAMI_LAYERS_H
#include "konami_internal.h"
#include "k052109.h"

typedef struct { uint8_t layer[3], back, sprites; int back_pen, opaque; } mixer_wiring;        /* the 053251's input of each; the background's pen; the lowest layer hides it */
extern uint8_t konami_mixer[16];                        /* the 053251's registers: state, the board's */
extern int konami_layer_base[3], konami_sprite_base;    /* what the last drawing made of the 053251 */
uint32_t konami_sprite_mask(int priority);              /* the layers a sprite goes behind */
void konami_draw_layers(const k052109 *tiles, const mixer_wiring *wiring, int first, int last);        /* from the lowest layer to the highest */
void konami_color(const float dim[8]);                  /* the picture's colours, once a frame; `dim`: the brightness of each block of 256 entries */
#endif
