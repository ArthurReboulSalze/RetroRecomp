/* The picture of a game on PSXRecomp and the rows of its graphics page (F3): psxr_video.c. Original RetroRecomp code: MIT. */
#pragma once
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include "hostkit/hostkit.h"

enum { VIDEO_WIDTH = 700, VIDEO_HEIGHT = 576 };         /* the console's largest picture, at 1x, with a television's edges around it */
/* Our own words, in the game's five languages; the rest is the kit's catalogue. */
#define VIDEO_WORDS {"Graphics card (OpenGL)", "Carte graphique (OpenGL)", "Scheda grafica (OpenGL)", "Tarjeta grafica (OpenGL)", "Grafikkarte (OpenGL)"}

void video_start(void);         /* the console's picture chip is up, nothing has run: the played game's, never the checked build's */
void video_checks(const RrhkMachine *machine);          /* before the window of a check opens: what the conversion's checks draw with */
void video_apply(int option, int value);                /* RrhkMachine.gfx_apply */
void video_settle(void);        /* between two frames: what the rows ask, done; the card given back to the engine after the kit drew */
void video_frame(void);         /* the picture of the frame that ends */
void video_close(void);
void video_report(FILE *f);     /* a part of the report's line */
extern const RrhkGfxOption video_options[];
extern const int video_option_count;
extern bool video_dark;         /* the display is off: the picture is black in the last one's shape, which is no state of the console */
const uint32_t *video_pixels(void);
int video_scale(void);                                                 /* the internal resolution in force */
int video_pitch(void), video_width(void), video_height(void);           /* the picture drawn, at the internal resolution */
int video_raster_height(void), video_display_width(void);               /* the console's rows; the width they are shown at */
bool video_aim(int x, int y, double *across, double *down);             /* a place in the picture shown, as a part of the console's own; false out of it */
