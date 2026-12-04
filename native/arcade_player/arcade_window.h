/* Between the arcade player's program (arcade_main.c) and its host-kit adapter (hostkit/adapters/rrhk_arcade.c). MIT, Retro-Recomp. */
#ifndef ARCADE_WINDOW_H
#define ARCADE_WINDOW_H
#include "arcade_core.h"
int arcade_window(void);                        /* the windowed game: the process' result */
void arcade_window_discontinuity(void);         /* a state was loaded: forget held buttons and queued sound */
void arcade_step(const ArcadeHeld *held);       /* one frame, with the traces and reports asked for on the command line */
/* D49: a gun set's own adjustment played unseen and unheard from frame 0 (rows: ArcadeGame.gun_setting), then `settle` frames; the board starts again from frame 0
 * keeping the saved memory the adjustment wrote. false: nothing was changed (no rows, a wrong row, a set that keeps nothing). */
bool arcade_set_guns(const char *rows, unsigned settle);
#define GUN_SETTING_SETTLE 240          /* frames after the adjustment's last row: the game has written what it keeps */
#endif
