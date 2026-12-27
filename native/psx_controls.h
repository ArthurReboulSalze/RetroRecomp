/* The controls of a PlayStation game, one table for both cores: Beetle PSX (hostkit/adapters/rrhk_psx.c) and PSXRecomp
 * (psxr_machine/psxr_main.c). Names, default keys and buttons are the same because they are written here alone, so a player's saved
 * controls serve on both. The file that includes this one gives, before it, the RR_PSX_PAD_* bits of its own machine's pad word, and
 * hostkit/hostkit.h. Original Retro-Recomp code: MIT. */
#ifndef RR_PSX_CONTROLS_H
#define RR_PSX_CONTROLS_H

/* The Analog button and Change disc are host-side actions (bit 0): the Analog button is a button of the DualShock, given to the
 * machine apart; Change disc is the kit's, and last: a core that has one disc leaves it out of its count. */
#define PADS(button) {button, button, button, button}
#define NO_PAD ((SDL_GameControllerButton)SDL_CONTROLLER_BUTTON_INVALID)
enum { CROSS, CIRCLE, SQUARE, TRIANGLE, L1, R1, L2, R2, L3, R3, START, SELECT, UP, DOWN, LEFT, RIGHT, ANALOG, DISC, ACTIONS };
static const RrhkAction actions[ACTIONS] = {
    {"Cross", L"Cross", RR_PSX_PAD_B, RRHK_FACE, SDLK_x, {SDL_SCANCODE_X, SDL_SCANCODE_KP_2}, PADS(SDL_CONTROLLER_BUTTON_A)},
    {"Circle", L"Circle", RR_PSX_PAD_A, RRHK_FACE, SDLK_c, {SDL_SCANCODE_C, SDL_SCANCODE_KP_6}, PADS(SDL_CONTROLLER_BUTTON_B)},
    {"Square", L"Square", RR_PSX_PAD_Y, RRHK_FACE, SDLK_w, {SDL_SCANCODE_W, SDL_SCANCODE_KP_4}, PADS(SDL_CONTROLLER_BUTTON_X)},
    {"Triangle", L"Triangle", RR_PSX_PAD_X, RRHK_FACE, SDLK_a, {SDL_SCANCODE_A, SDL_SCANCODE_KP_8}, PADS(SDL_CONTROLLER_BUTTON_Y)},
    {"L1", L"L1", RR_PSX_PAD_L, RRHK_SYSTEM, SDLK_s, {SDL_SCANCODE_S, SDL_SCANCODE_KP_7}, PADS(SDL_CONTROLLER_BUTTON_LEFTSHOULDER)},
    {"R1", L"R1", RR_PSX_PAD_R, RRHK_SYSTEM, SDLK_d, {SDL_SCANCODE_D, SDL_SCANCODE_KP_9}, PADS(SDL_CONTROLLER_BUTTON_RIGHTSHOULDER)},
    {"L2", L"L2", RR_PSX_PAD_L2, RRHK_SYSTEM, SDLK_q, {SDL_SCANCODE_Q, SDL_SCANCODE_KP_MULTIPLY}, PADS(RRHK_PAD_LEFT_TRIGGER)},
    {"R2", L"R2", RR_PSX_PAD_R2, RRHK_SYSTEM, SDLK_e, {SDL_SCANCODE_E, SDL_SCANCODE_KP_MINUS}, PADS(RRHK_PAD_RIGHT_TRIGGER)},
    {"L3", L"L3", RR_PSX_PAD_L3, RRHK_SYSTEM, SDLK_z, {SDL_SCANCODE_Z, SDL_SCANCODE_UNKNOWN}, PADS(SDL_CONTROLLER_BUTTON_LEFTSTICK)},
    {"R3", L"R3", RR_PSX_PAD_R3, RRHK_SYSTEM, SDLK_v, {SDL_SCANCODE_V, SDL_SCANCODE_UNKNOWN}, PADS(SDL_CONTROLLER_BUTTON_RIGHTSTICK)},
    {"Start", L"Start", RR_PSX_PAD_START, RRHK_SYSTEM, 0, {SDL_SCANCODE_RETURN, SDL_SCANCODE_KP_ENTER}, PADS(SDL_CONTROLLER_BUTTON_START)},
    {"Select", L"Select", RR_PSX_PAD_SELECT, RRHK_SYSTEM, 0, {SDL_SCANCODE_LSHIFT, SDL_SCANCODE_KP_0}, PADS(SDL_CONTROLLER_BUTTON_BACK)},
    {"Up", L"Up", RR_PSX_PAD_UP, RRHK_DIR, 0, {SDL_SCANCODE_UP, SDL_SCANCODE_KP_5}, PADS(SDL_CONTROLLER_BUTTON_DPAD_UP)},
    {"Down", L"Down", RR_PSX_PAD_DOWN, RRHK_DIR, 0, {SDL_SCANCODE_DOWN, SDL_SCANCODE_KP_1}, PADS(SDL_CONTROLLER_BUTTON_DPAD_DOWN)},
    {"Left", L"Left", RR_PSX_PAD_LEFT, RRHK_DIR, 0, {SDL_SCANCODE_LEFT, SDL_SCANCODE_KP_3}, PADS(SDL_CONTROLLER_BUTTON_DPAD_LEFT)},
    {"Right", L"Right", RR_PSX_PAD_RIGHT, RRHK_DIR, 0, {SDL_SCANCODE_RIGHT, SDL_SCANCODE_KP_PERIOD}, PADS(SDL_CONTROLLER_BUTTON_DPAD_RIGHT)},
    /* Not on the Guide button: it opens F2. */
    {"Analog", L"Analog", 0, RRHK_SYSTEM, SDLK_f, {SDL_SCANCODE_F, SDL_SCANCODE_UNKNOWN}, PADS(SDL_CONTROLLER_BUTTON_MISC1)},
    {"Change disc", L"ChangeDisc", 0, RRHK_SYSTEM, SDLK_n, {SDL_SCANCODE_N, SDL_SCANCODE_UNKNOWN}, PADS(NO_PAD)}};

/* A DualShock in digital mode does not read its sticks, as on the console; a gamepad's left stick then drives the d-pad (the kit's
 * threshold, D1), so that a game played with the stick moves either way. For a pad in analog mode, the caller leaves its word as it is. */
static uint16_t stick_directions(uint16_t pad, const int16_t axes[4]) {
    if (axes[0] < -RRHK_STICK_THRESHOLD) pad |= RR_PSX_PAD_LEFT; else if (axes[0] > RRHK_STICK_THRESHOLD) pad |= RR_PSX_PAD_RIGHT;
    if (axes[1] < -RRHK_STICK_THRESHOLD) pad |= RR_PSX_PAD_UP; else if (axes[1] > RRHK_STICK_THRESHOLD) pad |= RR_PSX_PAD_DOWN;
    if ((pad & (RR_PSX_PAD_LEFT | RR_PSX_PAD_RIGHT)) == (RR_PSX_PAD_LEFT | RR_PSX_PAD_RIGHT)) pad &= (uint16_t)~(RR_PSX_PAD_LEFT | RR_PSX_PAD_RIGHT);
    if ((pad & (RR_PSX_PAD_UP | RR_PSX_PAD_DOWN)) == (RR_PSX_PAD_UP | RR_PSX_PAD_DOWN)) pad &= (uint16_t)~(RR_PSX_PAD_UP | RR_PSX_PAD_DOWN);
    return pad;
}
#endif
