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
    /* A window's frame: the core moves the analogue controls by the rules below. false: a script, whose positions are given and stay where they were put. */
    bool live;
    int16_t axis[ARCADE_SEATS][4];      /* left X, left Y, right X, right Y: -32767 to 32767, down and right positive, 0 at rest or without a stick */
} ArcadeHeld;
/* Where a control goes in a live frame, in integers, so that every PC of a session agrees. The stick wins over the keys while it is moved.
 * - Wheel, stick: the left stick gives the position; Left and Right (Up and Down) move it by `key_delta` a frame, and it comes back as fast when they are let go.
 * - Pedal: the accelerator is the right stick pushed up, the brake the right stick pulled down, or a button the game does not use (ArcadeAnalog.more); a key adds `key_delta` a frame, and let go it falls.
 * - Throttle: the right stick's Y or two buttons the game does not use (`more`, `less`) move it by up to `key_delta` a frame; it stays where it is put.
 * - Dial, trackball: the left stick or the directions turn it by up to `key_delta` a frame. `reversed` turns every one of them the other way. */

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
