/* The CPS-1 spinner's fire on the mouse (tools/hostkit_players_selftest.py): the CPS-1 adapter is included here, around the same
 * stub machine as checks.c, with SDL's mouse state replaced by the check's own buttons, so its dial readers are called directly.
 * It checks that the mouse button down when the screen-mode question ended (D54, rrhk_mouse_hide) is not the spinner's fire,
 * neither alone (dial_action, the pad word's button 1) nor in a multiplayer session (session_mouse, the LOCAL's fire), until
 * let go; a fresh click is. No window, no ROM, no game loop. Original RetroRecomp code: MIT. */
#define SDL_MAIN_HANDLED
#include <SDL.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include "hostkit/hostkit_internal.h"

static int failures;
#define CHECK(condition) do { if (!(condition)) { fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #condition); ++failures; } } while (0)

/* The buttons the adapter reads: the check's, not the desktop's. */
static Uint32 harness_buttons;
static Uint32 harness_mouse(int *x, int *y) { if (x) *x = 0; if (y) *y = 0; return harness_buttons; }
#define SDL_GetMouseState harness_mouse
#include "hostkit/adapters/rrhk_cps1.c"
#undef SDL_GetMouseState

#include "cps1_stub.h"
bool rr16_frame(uint16_t p1, uint16_t p2) { (void)p1; (void)p2; ++frames; return true; }

static bool fire_alone(void) { return dial_action(0, A); }
static bool fire_in_session(void) {
    RrhkPointer pointer = {0};
    return session_mouse(&pointer) && pointer.fire;
}

int main(int argc, char **argv) {
    (void)argc; (void)argv;
    SDL_SetMainReady();
    stub_dial_kind = 1;             /* a spinner board (Forgotten Worlds), the mouse captured and the game's */
    mouse_relative = true;          /* what frame_start sets once the mouse is the game's (no video here) */
    CHECK(mouse_playing());

    harness_buttons = SDL_BUTTON_LMASK;
    CHECK(fire_alone() && fire_in_session());                   /* the left button is the fire */
    harness_buttons = 0;
    CHECK(!fire_alone() && !fire_in_session());

    /* The question ends with the left button down: that click is no one's until released. */
    harness_buttons = SDL_BUTTON_LMASK;
    rrhk_mouse_hide(SDL_BUTTON_LMASK);
    CHECK(!fire_alone());
    CHECK(!fire_in_session());
    harness_buttons = 0;
    CHECK(!fire_alone() && !fire_in_session());
    harness_buttons = SDL_BUTTON_LMASK;                         /* a fresh click is the fire again */
    CHECK(fire_alone());
    CHECK(fire_in_session());

    /* Hidden from both readers, whichever reads first in the frame. */
    rrhk_mouse_hide(SDL_BUTTON_LMASK);
    CHECK(!fire_in_session() && !fire_alone());
    harness_buttons = 0;
    CHECK(!fire_in_session());
    harness_buttons = SDL_BUTTON_LMASK;
    CHECK(fire_in_session() && fire_alone());

    /* Another button held through the question hides nothing of the left one. */
    harness_buttons = SDL_BUTTON_LMASK | SDL_BUTTON_RMASK;
    rrhk_mouse_hide(SDL_BUTTON_RMASK);
    CHECK(fire_alone() && fire_in_session());
    harness_buttons = 0;
    rrhk_mouse_shown(0);

    printf("%s: CPS-1 spinner fire, %d failure(s)\n", failures ? "FAIL" : "PASS", failures);
    return failures ? 1 : 0;
}
