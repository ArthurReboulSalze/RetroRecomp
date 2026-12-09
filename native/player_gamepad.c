/* Converter-only SDL controller polling, called on Tk's owning thread.
 * No window, audio device, keyboard hook, game injection or input forwarding. */
#define SDL_MAIN_HANDLED
#include <SDL.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include "hostkit/shell/rrhk_light.inc"   /* D61: the games' pad light, the same file */
#ifdef _WIN32
#define RR_PAD_API __declspec(dllexport)
#else
#define RR_PAD_API __attribute__((visibility("default")))
#endif
/* light: the converter's « Pad light » (D61), RR_PAD_LIGHT_LEAVE until rr_player_pads_light gives it: nothing is touched before. */
typedef struct { SDL_GameController *pad[4]; int light; } RrPlayerPads;
/* L2 and R2 are axes in SDL; past half travel they are reported as two more bits of the button mask, above
 * every SDL button (SDL_CONTROLLER_BUTTON_MAX is 21), so the 12 values of a poll keep their layout. */
#define RR_PAD_LEFT_TRIGGER (1u << 29)
#define RR_PAD_RIGHT_TRIGGER (1u << 30)
#define RR_PAD_TRIGGER_PRESSED 16000
static void refresh(RrPlayerPads *p) {
    for (int i = 0; i < 4; ++i) if (p->pad[i] && !SDL_GameControllerGetAttached(p->pad[i])) {
        SDL_GameControllerClose(p->pad[i]); p->pad[i] = NULL;
    }
    for (int i = 0; i < SDL_NumJoysticks(); ++i) if (SDL_IsGameController(i)) {
        SDL_JoystickID id = SDL_JoystickGetDeviceInstanceID(i);
        int known = 0;
        for (int j = 0; j < 4; ++j) if (p->pad[j] &&
            SDL_JoystickInstanceID(SDL_GameControllerGetJoystick(p->pad[j])) == id) known = 1;
        if (!known) for (int j = 0; j < 4; ++j) if (!p->pad[j]) {
            p->pad[j] = SDL_GameControllerOpen(i);
            rr_pad_light_apply(p->pad[j], p->light);     /* once, as it opens */
            break;
        }
    }
}
RR_PAD_API RrPlayerPads *rr_player_pads_open(void) {
    SDL_SetMainReady();
    SDL_SetHint(SDL_HINT_JOYSTICK_ALLOW_BACKGROUND_EVENTS, "1");
    if (SDL_InitSubSystem(SDL_INIT_GAMECONTROLLER) != 0) return NULL;
    RrPlayerPads *p = (RrPlayerPads *)calloc(1, sizeof(*p));
    if (!p) {SDL_QuitSubSystem(SDL_INIT_GAMECONTROLLER); return NULL;}
    p->light = RR_PAD_LIGHT_LEAVE;
    refresh(p); return p;
}
RR_PAD_API int rr_player_pads_poll(RrPlayerPads *p, int32_t *values) {
    if (!p || !values) return -1;
    SDL_PumpEvents();
    SDL_FlushEvents(SDL_FIRSTEVENT, SDL_LASTEVENT);
    refresh(p);
    int count = 0;
    for (int i = 0; i < 4; ++i) {
        Uint32 mask = 0;
        if (p->pad[i]) {
            ++count;
            for (int b = 0; b < SDL_CONTROLLER_BUTTON_MAX; ++b)
                if (SDL_GameControllerGetButton(p->pad[i], (SDL_GameControllerButton)b)) mask |= 1u << b;
            if (SDL_GameControllerGetAxis(p->pad[i], SDL_CONTROLLER_AXIS_TRIGGERLEFT) > RR_PAD_TRIGGER_PRESSED)
                mask |= RR_PAD_LEFT_TRIGGER;
            if (SDL_GameControllerGetAxis(p->pad[i], SDL_CONTROLLER_AXIS_TRIGGERRIGHT) > RR_PAD_TRIGGER_PRESSED)
                mask |= RR_PAD_RIGHT_TRIGGER;
        }
        values[i * 3] = (int32_t)mask;
        values[i * 3 + 1] = p->pad[i] ? SDL_GameControllerGetAxis(p->pad[i], SDL_CONTROLLER_AXIS_LEFTX) : 0;
        values[i * 3 + 2] = p->pad[i] ? SDL_GameControllerGetAxis(p->pad[i], SDL_CONTROLLER_AXIS_LEFTY) : 0;
    }
    return count;
}
/* D61: the converter's choice, 0 Dim orange, 1 Off, 2 Leave as it is: given to the pads open now and to every pad opened after.
 * Returns how many of the open pads took it. */
RR_PAD_API int rr_player_pads_light(RrPlayerPads *p, int mode) {
    if (!p || mode < 0 || mode >= RR_PAD_LIGHT_MODES) return -1;
    p->light = mode;
    rr_pad_light_hint(mode);
    if (mode == RR_PAD_LIGHT_LEAVE) {     /* asked no more (a pad already in its full mode stays there until it reconnects) */
        SDL_ResetHint(SDL_HINT_JOYSTICK_HIDAPI_PS4_RUMBLE);
        SDL_ResetHint(SDL_HINT_JOYSTICK_HIDAPI_PS5_RUMBLE);
    }
    int set = 0;
    for (int i = 0; i < 4; ++i) {
        const int outcome = rr_pad_light_apply(p->pad[i], mode);
        set += outcome == RR_LIGHT_SET || outcome == RR_LIGHT_WAITING;
    }
    return set;
}
RR_PAD_API void rr_player_pads_close(RrPlayerPads *p) {
    if (!p) return;
    for (int i = 0; i < 4; ++i) if (p->pad[i]) SDL_GameControllerClose(p->pad[i]);
    free(p); SDL_QuitSubSystem(SDL_INIT_GAMECONTROLLER);
}
