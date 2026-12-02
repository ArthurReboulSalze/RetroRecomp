/* The arcade player's own core: controls and switches to ports, the frame, the states and the digest. No window, no file, no SDL. MIT, Retro-Recomp.
 * arcade_main.c (the command line) and the host-kit adapter (rrhk_arcade.c) are its two users; a machine includes arcade_board.h only. */
#ifndef ARCADE_CORE_H
#define ARCADE_CORE_H
#include "arcade_board.h"
#ifdef __cplusplus
extern "C" {
#endif

/* What the players do in one frame, the same for a pad, a script, a movie and a session: everything the next state depends on beside the state. */
typedef struct {
    uint16_t pad[ARCADE_SEATS];         /* ARCADE_B1... bits */
    uint16_t analog_given;              /* bit n: `analog[n]` is the position of slot n from this frame on */
    int32_t analog[ARCADE_ANALOGS];
    ArcadeGun gun[ARCADE_GUNS];
} ArcadeHeld;

/* The regions stay the caller's, alive for the whole run. false: `error` says why. */
bool arcade_start(const ArcadeRegion *regions, int count, char *error, size_t error_bytes);
void arcade_stop(void);
void arcade_restart(void);              /* Shift+F1: frame 0 again, the positions at rest, the switches kept */
void arcade_frame(const ArcadeHeld *held);
uint32_t arcade_frame_index(void);
const ArcadeBoard *arcade_machine(void);
const char *arcade_stopped(void);        /* ArcadeBoard.stopped, NULL without the function */

/* A state is the player's block (frame, positions), then the board's. Refused whole, nothing changed: false. */
size_t arcade_state_bytes(void);
void arcade_state_save(uint8_t *block);
bool arcade_state_load(const uint8_t *block, size_t size);
/* The same for a rollback, through the board's faster pair when it has one. */
size_t arcade_snap_bytes(void);
void arcade_snap_save(uint8_t *block);
bool arcade_snap_load(const uint8_t *block, size_t size);
uint64_t arcade_digest(void);           /* the frame number, the positions, the board's two hashes */

/* « PORT:VALUE,... » with port numbers and hexadecimal values: the switches of a run given on the command line or by a session. false: not that form, or a bit no switch has. */
bool arcade_dips_parse(const char *text);
size_t arcade_dips_text(char *out, size_t capacity);                     /* the same form, for a session or the preferences */
#ifdef __cplusplus
}
#endif
#endif
