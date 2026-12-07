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
    /* A seat's four analogue words, the ones a session carries. 0 left X, 1 left Y: -32767 to 32767, down and right positive. 2 and 3: the right stick's X and Y, or in a
     * set with pedals (arcade_has_pedals) the accelerator and the brake, 0 released to 32767 pressed, one word each so that both can be analogue at once.
     * 0 everywhere is at rest: a seat without a pad, in a menu or neutral in a session, presses nothing. */
    int16_t axis[ARCADE_SEATS][4];
} ArcadeHeld;
/* Where a control goes in a live frame, in integers, so that every PC of a session agrees. A held key or button wins over the stick, which moves the control only while
 * nothing digital does: a pad's stick never rests at exactly 0 (7 December 2026).
 * - Wheel, stick: the left stick gives the position; Left and Right (Up and Down) move it by `key_delta` a frame, and it comes back as fast when they are let go.
 * - Pedal: word 2 the accelerator, word 3 the brake, or a button the game does not use (ArcadeAnalog.more); a key adds `key_delta` a frame, and let go it falls.
 * - Throttle: the right stick's Y (in a set without pedals) or two buttons the game does not use (`more`, `less`) move it by up to `key_delta` a frame; it stays where it is put.
 * - Spring (a bat, a handle): the right stick's X (`accelerator` 1) or Y (0) says where it goes, or the buttons, and it comes back to its centre when they are let go. It moves by
 *   `key_delta` a frame at most, the stick's order too: a lever whose notches the game counts passes every one of them. Not in a set with pedals, which have those two words.
 * - Dial, trackball: the left stick or the directions turn it by up to `key_delta` a frame. `reversed` turns every one of them the other way. */

/* The host kit makes the words on the player's own PC before a session carries them (RrhkMachine.pedals, docs/HOST_KIT.md D40): in a set with pedals, the player's wheel and
 * pedals or a gamepad's triggers when they were set up, else the right stick pushed up and pulled down; everywhere else the two sticks are the words. */
bool arcade_has_pedals(void);

/* The regions stay the caller's, alive for the whole run. false: `error` says why. */
bool arcade_start(const ArcadeRegion *regions, int count, char *error, size_t error_bytes);
void arcade_stop(void);
void arcade_restart(void);              /* Shift+F1: frame 0 again, the positions at rest, the switches kept */
void arcade_frame(const ArcadeHeld *held);
uint32_t arcade_frame_index(void);
uint32_t arcade_toggles_kept(void);     /* the places of the controls that keep theirs: bit (ArcadeControl.toggle - 1) set when moved from its power-on place */
const ArcadeBoard *arcade_machine(void);
const char *arcade_stopped(void);        /* ArcadeBoard.stopped, NULL without the function */

/* A place of the shown picture (`width` x `height` in the window's units, turned by `rotation` degrees) as a gun's place in the board's. */
ArcadeGun arcade_gun_shown(int x, int y, int width, int height, int rotation);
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
