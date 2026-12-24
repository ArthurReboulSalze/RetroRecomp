/* Philips CD-i adapter: the machine contract of the host kit over the CD-i game (native/cdi_machine/cdi_game.c). The player's only controller is a pointing
 * device with two buttons: the mouse (captured while the game plays), a pad's directions or its left stick all move the same pointer. The sound is
 * 44.1 kHz stereo through the kit's ring. Original RetroRecomp code: MIT; the machine keeps its own MIT terms (licenses/cdipc.md). */
#ifndef SDL_MAIN_HANDLED
#define SDL_MAIN_HANDLED
#endif
#include <SDL.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include <wchar.h>
#include "platform_io.h"
#include "console16_state.h"
#include "retro_menu.h"
#include "cdi.h"
#include "cdi_game.h"
#include "cdi_host.h"
#include "hostkit/hostkit.h"
#include "runtime_i18n.h"
#include "hostkit/words/cdi.inc"   /* its own game-menu words (rr_words_add) */

#define PADS(button) {button, button, button, button}
#define NO_PAD ((SDL_GameControllerButton)SDL_CONTROLLER_BUTTON_INVALID)
enum { ONE, TWO, UP, DOWN, LEFT, RIGHT, DISC, ACTIONS };
static const RrhkAction actions[ACTIONS] = {
    {"Button 1", L"Button1", RR_CDI_BUTTON_1, RRHK_FACE, 0, {SDL_SCANCODE_S, SDL_SCANCODE_KP_8}, PADS(SDL_CONTROLLER_BUTTON_A)},
    {"Button 2", L"Button2", RR_CDI_BUTTON_2, RRHK_FACE, 0, {SDL_SCANCODE_D, SDL_SCANCODE_KP_9}, PADS(SDL_CONTROLLER_BUTTON_B)},
    {"Up", L"Up", RR_CDI_UP, RRHK_DIR, 0, {SDL_SCANCODE_UP, SDL_SCANCODE_KP_5}, PADS(SDL_CONTROLLER_BUTTON_DPAD_UP)},
    {"Down", L"Down", RR_CDI_DOWN, RRHK_DIR, 0, {SDL_SCANCODE_DOWN, SDL_SCANCODE_KP_2}, PADS(SDL_CONTROLLER_BUTTON_DPAD_DOWN)},
    {"Left", L"Left", RR_CDI_LEFT, RRHK_DIR, 0, {SDL_SCANCODE_LEFT, SDL_SCANCODE_KP_1}, PADS(SDL_CONTROLLER_BUTTON_DPAD_LEFT)},
    {"Right", L"Right", RR_CDI_RIGHT, RRHK_DIR, 0, {SDL_SCANCODE_RIGHT, SDL_SCANCODE_KP_3}, PADS(SDL_CONTROLLER_BUTTON_DPAD_RIGHT)},
    /* A host-side action (bit 0), shown only by a game on several discs. */
    {"Change disc", L"ChangeDisc", 0, RRHK_SYSTEM, SDLK_n, {SDL_SCANCODE_N, SDL_SCANCODE_UNKNOWN}, PADS(NO_PAD)}};

/* ---- the mouse: captured while the game plays in a focused window; the middle button releases it, a click takes it back ---- */

static bool grab = true, focus = true, relative_mode;
static bool mouse_playing(void) { return grab && focus && !rrhk_ui()->menu && !rrhk_ui()->paused; }
static void frame_start(void *window, void *renderer) {
    (void)window; (void)renderer;
    const bool wanted = mouse_playing();
    if (wanted == relative_mode) return;
    relative_mode = wanted;
    SDL_SetRelativeMouseMode(wanted ? SDL_TRUE : SDL_FALSE);
    SDL_GetRelativeMouseState(NULL, NULL);          /* a movement made outside the game is not the pointer's */
    if (wanted) rrhk_notice(rrhk_tr("Mouse captured (middle click releases it)", "Souris capturee (clic du milieu pour la liberer)"), 3000);
}
static bool pointer_event(const SDL_Event *e, bool *running) {
    (void)running;
    if (e->type == SDL_WINDOWEVENT && e->window.event == SDL_WINDOWEVENT_FOCUS_LOST) focus = false;
    if (e->type == SDL_WINDOWEVENT && e->window.event == SDL_WINDOWEVENT_FOCUS_GAINED) focus = true;
    if (e->type != SDL_MOUSEBUTTONDOWN || rrhk_ui()->menu || rrhk_ui()->capturing) return false;
    if (e->button.button == SDL_BUTTON_MIDDLE && grab) {
        grab = false;
        rrhk_notice(rrhk_tr("Mouse released (click to take it back)", "Souris liberee (clic pour la reprendre)"), 2000);
        return true;
    }
    if (e->button.button == SDL_BUTTON_LEFT && !grab) { grab = true; return true; }
    return false;
}
/* The movement since the last call and the two buttons, with the pad's gyro and touchpad (D47, rrhk_motion_mouse); false while
 * neither the mouse nor the pad moves the pointer. */
static bool session_mouse(RrhkPointer *mouse) {
    int pad_x = 0, pad_y = 0;
    unsigned clicked = 0;
    const bool pad = rrhk_motion_mouse(0, &pad_x, &pad_y, &clicked);
    const bool held = relative_mode && mouse_playing();
    if (!held && !pad) return false;
    int x = 0, y = 0;
    const Uint32 buttons = held ? rrhk_mouse_shown(SDL_GetRelativeMouseState(&x, &y)) : 0;   /* D54: not the click that answered the screen-mode question */
    *mouse = (RrhkPointer){.x = x + pad_x, .y = y + pad_y, .fire = (buttons & SDL_BUTTON_LMASK) != 0 || (clicked & 1),
                           .aux = (buttons & SDL_BUTTON_RMASK) != 0 || (clicked & 2)};
    return true;
}

/* A player's own check of the controls: RETRORECOMP_INPUT_LOG=<file> writes there, for 90 seconds from the first field (long enough to reach a title menu), what player 1's pad gives SDL
 * (its raw axes, buttons and hats, then the GameController's view), the keys' and mouse's share, what reaches the pointer and where the pointer went.
 * Nothing is written without the variable; a match is not logged (its frames are run again). */
static FILE *input_log;
static unsigned input_log_left;
static const char *pad_path(SDL_Joystick *j) {
    SDL_JoystickGUID guid = SDL_JoystickGetGUID(j);
    switch (guid.data[14]) {
    case 'h': return "HIDAPI";
    case 'x': return "XInput";
    case 'r': return "RawInput";
    case 'v': return "virtual";
    case 's': return "Steam";
    default: return "DirectInput or another";
    }
}
static void input_log_start(void) {
    const char *path = SDL_getenv("RETRORECOMP_INPUT_LOG");
    if (!path || !*path || input_log || input_log_left == ~0u) return;
    input_log_left = ~0u;
    wchar_t wide[1024];
    if (!rr_from_utf8(path, wide, 1024) || !(input_log = rr_fopen(wide, L"w"))) return;
    input_log_left = (unsigned)(90.0 / rrhk_adapter()->frame_seconds);
    SDL_GameController *pad = rrhk_ui()->pads[0];
    SDL_Joystick *j = pad ? SDL_GameControllerGetJoystick(pad) : NULL;
    fprintf(input_log, "Retro-Recomp CD-i input log, %s %s, SDL %d.%d.%d, %d joystick(s) seen\n", RR_CDI_TITLE, RR_CDI_VERSION, SDL_MAJOR_VERSION, SDL_MINOR_VERSION,
            SDL_PATCHLEVEL, SDL_NumJoysticks());
    if (j) {
        char guid[64], *mapping = SDL_GameControllerMapping(pad);
        SDL_JoystickGetGUIDString(SDL_JoystickGetGUID(j), guid, sizeof guid);
        fprintf(input_log, "player 1 pad: %s | path %s | guid %s | type %d | %d axes, %d buttons, %d hats\nmapping: %s\n", SDL_GameControllerName(pad), pad_path(j), guid,
                (int)SDL_GameControllerGetType(pad), SDL_JoystickNumAxes(j), SDL_JoystickNumButtons(j), SDL_JoystickNumHats(j), mapping ? mapping : "(none)");
        SDL_free(mapping);
    } else fprintf(input_log, "player 1 pad: none\n");
    fprintf(input_log, "field,raw axes,raw buttons,raw hats,lx,ly,dpad udlr,word,stick to pointer x y,mouse x y,pointer from x y,to x y\n");
}
static void input_log_field(uint16_t word, const RrCdiInput *in) {
    if (!input_log) return;
    SDL_GameController *pad = rrhk_ui()->pads[0];
    SDL_Joystick *j = pad ? SDL_GameControllerGetJoystick(pad) : NULL;
    int moved[4];
    rr_cdi_pointed(moved);
    fprintf(input_log, "%u,", rr_cdi_frame_index());
    for (int a = 0; j && a < SDL_JoystickNumAxes(j); a++) fprintf(input_log, "%s%d", a ? " " : "", SDL_JoystickGetAxis(j, a));
    fputc(',', input_log);
    for (int b = 0; j && b < SDL_JoystickNumButtons(j); b++) fputc(SDL_JoystickGetButton(j, b) ? '1' : '0', input_log);
    fputc(',', input_log);
    for (int h = 0; j && h < SDL_JoystickNumHats(j); h++) fprintf(input_log, "%s%d", h ? " " : "", SDL_JoystickGetHat(j, h));
    fprintf(input_log, ",%d,%d,%d%d%d%d,0x%02x,%d %d,%d %d,%d %d,%d %d\n",
            pad ? SDL_GameControllerGetAxis(pad, SDL_CONTROLLER_AXIS_LEFTX) : 0, pad ? SDL_GameControllerGetAxis(pad, SDL_CONTROLLER_AXIS_LEFTY) : 0,
            pad ? SDL_GameControllerGetButton(pad, SDL_CONTROLLER_BUTTON_DPAD_UP) : 0, pad ? SDL_GameControllerGetButton(pad, SDL_CONTROLLER_BUTTON_DPAD_DOWN) : 0,
            pad ? SDL_GameControllerGetButton(pad, SDL_CONTROLLER_BUTTON_DPAD_LEFT) : 0, pad ? SDL_GameControllerGetButton(pad, SDL_CONTROLLER_BUTTON_DPAD_RIGHT) : 0,
            word, in->stick_x, in->stick_y, in->mouse_x, in->mouse_y, moved[0], moved[1], moved[2], moved[3]);
    if (!--input_log_left) { fclose(input_log); input_log = NULL; }
}

/* One field with the hands of player 1. The sticks and the mouse are read here, in the frame itself: in a match a frame run again gets what the RUN gave,
 * never this PC's mouse. */
static bool run_frame(uint16_t p1, uint16_t p2) {
    (void)p2;
    RrCdiInput in = {.pad = p1};
    int16_t axes[RRHK_AXES] = {0};
    RrhkPointer mouse = {0};
    if (rrhk_pad_axes(0, rr_cdi_frame_index(), axes)) rrhk_stick_travel(axes[RRHK_AXIS_LX], axes[RRHK_AXIS_LY], &in.stick_x, &in.stick_y);   /* the kit's: every pointer's stick */
    const bool moved = rrhk_session_active() ? rrhk_session_pointer(0, &mouse) && !mouse.offscreen : session_mouse(&mouse);
    if (moved) {
        in.mouse_x = mouse.x;
        in.mouse_y = mouse.y;
        in.pad |= (uint16_t)((mouse.fire ? RR_CDI_BUTTON_1 : 0) | (mouse.aux ? RR_CDI_BUTTON_2 : 0));
    }
    const bool alive = rr_cdi_host_frame(&in) != 0;
    if (!rrhk_session_active()) { input_log_start(); input_log_field(p1, &in); }
    return alive;
}

static int players(void) { return 1; }
/* A game on one disc has no change to offer: no help line, and the key does nothing. */
static int media_count(void) { const int count = rr_cdi_media_count(); return count > 1 ? count : 0; }
/* A match keeps the disc it has: a change is one seat's own action, never part of the input every seat replays. */
static bool media_select(int index) { return !rrhk_session_active() && rr_cdi_media_select(index); }
static void reset(void) { rr_cdi_restart(); rrhk_autofire_reset(); }
static void pause_machine(bool paused) { (void)paused; }
static const uint32_t *pixels(void) { int w, h; return rr_cdi_pixels(&w, &h); }
static int visible_width(void) { int w, h; rr_cdi_pixels(&w, &h); return w; }
static int visible_height(void) { int w, h; rr_cdi_pixels(&w, &h); return h; }
/* The machine's picture has two pixels per line of a field and per normal-resolution pixel. On a PAL set those pixels are square within 2 % (7.5 MHz against
 * 7.375): shown one for one. On an NTSC set they are 13/16 as wide as tall. */
static int raster_height(void) { return visible_height() / 2; }
static int display_width(void) { return RR_CDI_PAL ? visible_width() / 2 : visible_width() * 13 / 32; }
static size_t audio(int16_t *pcm, size_t capacity) { return rr_cdi_take_audio(pcm, capacity) / 2; }
static bool audio_enable(unsigned rate) { return rate == CDI_AUDIO_RATE; }
static uint64_t audio_interpreted(void) { return 0; }       /* the sound is the CD interface's: there is no sound CPU */
static uint64_t input_frame(void) { return rr_cdi_frame_index(); }

static void help_rows(RrhkHelp *help) {
    rrhk_help_input(help, RRHK_HELP_GAME, "Mouse", "Pointer");
    rrhk_help_input(help, RRHK_HELP_GAME, "Middle click", "Free the mouse");
    /* A disc whose controls a player cannot guess has two lines of its own (cdi_build.HELP) */
#ifdef RR_CDI_HELP_HOTEL_MARIO
    rrhk_help_note(help, RRHK_HELP_GAME, "Hotel Mario: 1 jumps, 2 shuts a door");
    rrhk_help_note(help, RRHK_HELP_GAME, "Up: lift. Shut every door to clear a floor");
#endif
}

const RrhkMachine *rrhk_adapter(void) {
    static RrhkMachine machine;
    if (!machine.actions) {
        machine = (RrhkMachine){
            .ini_section = L"CDi", .console_name = "Philips CD-i",
            .words = RR_WORDS_CDI_ROWS, .word_count = RR_WORDS_CDI_COUNT,
            .table_players = 4, .players = players,
            .actions = actions, .action_count = ACTIONS,
            .up = UP, .down = DOWN, .left = LEFT, .right = RIGHT, .start = ONE,
            .max_width = CDI_SCREEN_W, .max_height = CDI_SCREEN_H,
            .frame_seconds = (RR_CDI_PAL ? 312.0 : 262.0) * 960.0 / CDI_CLOCK,
            .audio_model = RRHK_AUDIO_RING, .audio_rate = CDI_AUDIO_RATE, .audio_enable = audio_enable, .audio_channels = 2,
            .reset = reset, .run_frame = run_frame, .pause = pause_machine,
            .pixels = pixels, .visible_width = visible_width, .visible_height = visible_height,
            .raster_height = raster_height, .display_width = display_width,
            .audio = audio, .interpreted = rr_cdi_interpreted, .audio_interpreted = audio_interpreted,
            .state_path = rr16_state_path, .state_ready = rr16_state_ready, .state_file = rr16_state_file, .resume = true,
            .input_frame = input_frame, .help_rows = help_rows,
            .analog_sticks = 1, .frame_start = frame_start, .event = pointer_event,
            .host_media = 1 + DISC, .media_count = media_count, .media_current = rr_cdi_media_current, .media_select = media_select,
            .snap_bound = rr_cdi_snap_bound, .snap_save = rr_cdi_snap_save, .snap_load = rr_cdi_snap_load, .digest = rr_cdi_session_digest,
            .side_effects = rr_cdi_side_effects, .session_begin = rr_cdi_session_begin, .session_mouse = session_mouse,
            .session_save = rr_cdi_session_save, .session_save_put = rr_cdi_session_save_put, .session_save_commit = rr_cdi_session_save_commit,
            .save_notice = rr_cdi_save_notice,
        };
    }
    return &machine;
}

int rr_cdi_sdl_main(const char *title, int scale) { return rrhk_main(rrhk_adapter(), title, scale); }
