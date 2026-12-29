/* What a program with no visible window hears of the pads, and which of SDL's ways to a real one its environment leaves open
 * (tests/test_hidden_runs.py). The press comes from SDL's virtual pad; no real pad is opened here.
 *   ways:           the ways left open, from the environment alone (nothing of SDL is started)
 *   shown, hidden:  the window as a game opens it, without and with a test frame count; is a press heard? */
#define SDL_MAIN_HANDLED
#include <SDL.h>
#include <stdio.h>
#include <string.h>

/* SDL's own question before it lists a pad (SDL_joystick_c.h), asked by its Linux driver; the static library has it. */
extern SDL_bool SDL_ShouldIgnoreJoystick(const char *name, SDL_JoystickGUID guid);

static int ways(void) {
    static const char *const name[] = {SDL_HINT_JOYSTICK_HIDAPI, SDL_HINT_JOYSTICK_RAWINPUT, SDL_HINT_XINPUT_ENABLED,
                                       SDL_HINT_JOYSTICK_WGI, SDL_HINT_DIRECTINPUT_ENABLED};
    printf("{\"open\":[");
    for (int i = 0, n = 0; i < (int)SDL_arraysize(name); ++i)
        if (SDL_GetHintBoolean(name[i], SDL_TRUE)) printf("%s\"%s\"", n++ ? "," : "", name[i]);
    printf("]}\n");
    return 0;
}

int main(int argc, char **argv) {
    const char *mode = argc > 1 ? argv[1] : "", *driver = SDL_getenv("SDL_VIDEODRIVER");
    if (!strcmp(mode, "ways")) return ways();
    if (!driver || (strcmp(driver, "dummy") && strcmp(driver, "offscreen"))) return 3;      /* never a real window */
    if (SDL_Init(SDL_INIT_VIDEO | SDL_INIT_GAMECONTROLLER)) { fprintf(stderr, "%s\n", SDL_GetError()); return 1; }
    SDL_Window *window = SDL_CreateWindow("", 0, 0, 320, 240, SDL_WINDOW_HIDDEN);
    if (!strcmp(mode, "shown")) SDL_ShowWindow(window);
    const int real = SDL_NumJoysticks();
    const int index = SDL_JoystickAttachVirtual(SDL_JOYSTICK_TYPE_GAMECONTROLLER, 6, SDL_CONTROLLER_BUTTON_MAX, 0);
    SDL_GameController *pad = index < 0 ? NULL : SDL_GameControllerOpen(index);
    if (!window || !pad) { fprintf(stderr, "%s\n", SDL_GetError()); return 1; }
    SDL_JoystickSetVirtualButton(SDL_GameControllerGetJoystick(pad), SDL_CONTROLLER_BUTTON_LEFTSTICK, 1);
    SDL_GameControllerUpdate();
    const int heard = SDL_GameControllerGetButton(pad, SDL_CONTROLLER_BUTTON_LEFTSTICK);
    /* a wired Xbox 360 pad (045e:028e) and a DualShock 4 (054c:09cc), USB */
    const char *const guid[] = {"030000005e0400008e02000000000000", "030000004c050000cc09000000000000"};
    int listed = 0;
    for (int i = 0; i < 2; ++i) if (!SDL_ShouldIgnoreJoystick("Controller", SDL_JoystickGetGUIDFromString(guid[i]))) ++listed;
    printf("{\"heard\":%d,\"real\":%d,\"listed\":%d}\n", heard, real, listed);
    SDL_Quit();
    return 0;
}
