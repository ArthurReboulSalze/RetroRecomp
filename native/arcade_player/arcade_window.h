/* Between the arcade player's program (arcade_main.c) and its host-kit adapter (hostkit/adapters/rrhk_arcade.c). MIT, Retro-Recomp. */
#ifndef ARCADE_WINDOW_H
#define ARCADE_WINDOW_H
#include "arcade_core.h"
int arcade_window(void);                        /* the windowed game: the process' result */
void arcade_window_discontinuity(void);         /* a state was loaded: forget held buttons and queued sound */
void arcade_step(const ArcadeHeld *held);       /* one frame, with the traces and reports asked for on the command line */
#endif
