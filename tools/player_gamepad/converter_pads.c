/* The converter's gamepad library: native/player_gamepad.c and what the converter alone needs of it. That file counts in the
 * host stamp of every machine although no game links it, and so does retrorecomp/player_gamepad.py: a change in either makes
 * every game converted so far out of date. What belongs to the converter goes here, in no stamp. */
#define rr_player_pads_open rr_player_pads_open_plain   /* the file's own opening; the one below is what Python calls */
#include "../../native/player_gamepad.c"
#undef rr_player_pads_open

/* The opening, with the messages of the pads read. On Windows SDL gets an Xbox pad's buttons, d-pad and sticks, and the
 * news of a pad plugged or unplugged, as messages to a window of its own. SDL_PumpEvents reads them only through the video device,
 * and there is none here: without SDL's joystick thread nobody does, and an Xbox pad has its triggers alone (they are polled
 * through XInput; Arthur, 20 December 2026). The games ask for the same thread (rrhk_main.c). */
RR_PAD_API RrPlayerPads *rr_player_pads_open(void) {
#ifdef _WIN32
    SDL_SetHintWithPriority(SDL_HINT_JOYSTICK_THREAD, "1", SDL_HINT_DEFAULT);
#endif
    return rr_player_pads_open_plain();
}

/* The part of SDL that reads a pad, from its GUID (the 15th byte: SDL_CreateJoystickGUID). */
static const char *pad_driver(SDL_GameController *pad) {
    switch (SDL_JoystickGetGUID(SDL_GameControllerGetJoystick(pad)).data[14]) {
    case 'h': return "HIDAPI";
    case 'r': return "Raw Input";
    case 'x': return "XInput";
    case 'w': return "Windows.Gaming.Input";
    case 'v': return "virtual";
    default:
#ifdef _WIN32
        return "DirectInput";
#else
        return "system";
#endif
    }
}

/* The pad in place `i`, for the log: « name<tab>driver<tab>vendor:product ». 0: no pad there. */
RR_PAD_API int rr_converter_pads_describe(RrPlayerPads *p, int i, char *out, int size) {
    if (!p || !out || size <= 0 || i < 0 || i >= 4 || !p->pad[i]) return 0;
    const char *name = SDL_GameControllerName(p->pad[i]);
    SDL_snprintf(out, (size_t)size, "%s\t%s\t%04x:%04x", name ? name : "Gamepad", pad_driver(p->pad[i]),
                 SDL_GameControllerGetVendor(p->pad[i]), SDL_GameControllerGetProduct(p->pad[i]));
    return 1;
}
