/* How long an open menu takes to answer a press, on a made-up clock and screen (tools/hostkit_menu_pace_selftest.py).
 *
 * The kit's shell is compiled as an export compiles it, around a small fake machine of this file (no adapter, no ROM). The linker's
 * --wrap brings the kit's clock, its sleeps and its presents here: the clock moves by what the kit sleeps, by the waits for the
 * screen and by WORK_US of drawing, so a run gives the same figures on any PC, however busy. Two screens, as drivers have them:
 *   direct   a present returns when its picture is shown, at the next refresh;
 *   queued   a present returns at once while one picture may wait, and waits when one already does (Direct3D's flip, latency 1).
 * Each case plays a little, opens the options and presses Down many times, at as many moments of the refresh, on a key, a
 * gamepad's D-pad or its left stick. Checked, from the press to the refresh that shows the new row: a menu, its game locked to the screen
 * or not, answers in about one refresh on average (locked, it took one and a half or two and a half; on Linux two when it was not), and
 * a pad as a key. A menu closed adds nothing to the cadence of the locked frames.
 * No visible window, no sound. Original RetroRecomp code: MIT. */
#define SDL_MAIN_HANDLED
#include <SDL.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>
#include "platform_io.h"
#include "hostkit/hostkit_internal.h"

/* The fallback recording of an export is not part of the kit. */
int rr_feedback_toggle(void) { return 0; }
const char *rr_feedback_label(void) { return "F12 Record fallback hints: OFF"; }
int rr_feedback_pending(void) { return 0; }
void rr_feedback_finish(void) {}
#ifndef _WIN32
const void *rr_resource(unsigned id, size_t *size) { (void)id; *size = 0; return NULL; }
#endif

enum { KEY, PAD, STICK, INPUTS };
enum { DIRECT, QUEUED };
typedef struct { int hz, screen, mode, machine_hz; } Case;      /* the screen, « Sync to display », the machine */
static const Case cases[] = {{50, DIRECT, RRHK_SYNC_LOCKED, 50}, {50, QUEUED, RRHK_SYNC_LOCKED, 50}, {60, DIRECT, RRHK_SYNC_LOCKED, 60}, {60, QUEUED, RRHK_SYNC_LOCKED, 60},
                             {50, QUEUED, RRHK_SYNC_FREE, 50}, {60, DIRECT, RRHK_SYNC_AUTO, 50}};      /* the last: a PAL game on a 60 Hz screen, never locked */
#define CASES (int)(sizeof cases / sizeof cases[0])
#define PRESSES 24
#define PLAY 90                 /* the frames played before each menu */
#define AFTER 10                /* those just after one, on the same screen: their cadence is checked */
#define WORK_US 2500            /* what drawing a menu's picture takes here */
static const char *const input_name[INPUTS] = {"key", "pad", "stick"};

/* ---- the clock and the screen, in microseconds ---- */
static Uint64 clock_us = 1000000, waiting_until;
static bool vsync = true;                    /* as the kit's renderer opens; the kit then measures this screen like any other */
static int at_case, at_screen, input, presses, row_before;      /* at_screen: the case whose screen is there (at_case once AFTER is played) */
static bool in_menu, asked;
static Uint64 press_at, release_at;
static double total[CASES][INPUTS], worst[CASES][INPUTS];
static int answered[CASES][INPUTS];
static SDL_Joystick *stick;

Uint64 __wrap_SDL_GetPerformanceFrequency(void) { return 1000000; }
Uint64 __wrap_SDL_GetPerformanceCounter(void) { return ++clock_us; }
Uint64 __wrap_SDL_GetTicks64(void) { return ++clock_us / 1000; }
Uint32 __wrap_SDL_GetTicks(void) { return (Uint32)(++clock_us / 1000); }
void __wrap_SDL_Delay(Uint32 ms) { clock_us += (Uint64)ms * 1000; }
int __wrap_SDL_RenderSetVSync(SDL_Renderer *renderer, int on) { (void)renderer; vsync = on != 0; return 0; }

static Uint64 refresh_after(Uint64 t) { const Uint64 period = 1000000u / (Uint64)cases[at_screen].hz; return (t / period + 1) * period; }
void __real_SDL_RenderPresent(SDL_Renderer *renderer);
void __wrap_SDL_RenderPresent(SDL_Renderer *renderer) {
    __real_SDL_RenderPresent(renderer);
    if (vsync && waiting_until > clock_us) clock_us = waiting_until;      /* a picture already waits for its refresh */
    const Uint64 shown = refresh_after(clock_us);
    if (vsync && cases[at_screen].screen == QUEUED) waiting_until = shown;
    else if (vsync) clock_us = shown;
    if (in_menu && asked && rrhk_option_selected() != row_before) {
        const double ms = (double)(shown - press_at) / 1000.0;
        total[at_case][input] += ms;
        if (ms > worst[at_case][input]) worst[at_case][input] = ms;
        ++answered[at_case][input];
        asked = false;
    }
}

/* ---- the player: a press is given to SDL at the first reading that comes after its moment ---- */
static void act(bool down) {
    if (input == PAD) SDL_JoystickSetVirtualButton(stick, SDL_CONTROLLER_BUTTON_DPAD_DOWN, down);
    else if (input == STICK) SDL_JoystickSetVirtualAxis(stick, SDL_CONTROLLER_AXIS_LEFTY, down ? 32767 : 0);
    else {
        SDL_Event event;
        SDL_zero(event);
        event.type = down ? SDL_KEYDOWN : SDL_KEYUP;
        event.key.state = down ? SDL_PRESSED : SDL_RELEASED;
        event.key.keysym.scancode = SDL_SCANCODE_DOWN; event.key.keysym.sym = SDLK_DOWN;
        SDL_PushEvent(&event);
    }
}
static unsigned played;
static unsigned long long held_before, false_holds;
static bool after_lock;
static unsigned long long held_long(void) { return rrhk_sync.held[1] + rrhk_sync.held[2] + rrhk_sync.held[3]; }
static void next_press(void) {          /* at no fixed moment of the refresh, nor of the kit's own wait */
    press_at = clock_us + 150000 + (Uint64)presses * 7919 % 40000;
}
static int SDLCALL no_flood(void *data, SDL_Event *event) { (void)data; return event->type != SDL_MOUSEMOTION; }
int __real_SDL_PollEvent(SDL_Event *event);
int __wrap_SDL_PollEvent(SDL_Event *event) {
    if (in_menu) {
        if (press_at && !asked && !release_at && clock_us >= press_at) {
            row_before = rrhk_option_selected();
            asked = true; release_at = press_at + 60000;
            act(true);
        } else if (release_at && clock_us >= release_at && !asked) {
            act(false);
            release_at = 0;
            if (++presses < PRESSES) next_press();
            else {                              /* the next input, then the next case, after some play */
                in_menu = false; press_at = 0; played = 0; presses = 0;
                held_before = held_long(); after_lock = rrhk_sync.lock;
                rrhk_ui()->menu = 0;
                if (++input == INPUTS) { input = 0; ++at_case; }
                if (at_case == CASES) { at_case = CASES - 1; SDL_Event quit; SDL_zero(quit); quit.type = SDL_QUIT; SDL_PushEvent(&quit); played = PLAY + 1; }
            }
        }
    }
    return __real_SDL_PollEvent(event);
}

/* ---- the fake machine ---- */
enum { A_UP, A_DOWN, A_LEFT, A_RIGHT, A_FIRE, A_START, ACTIONS };
#define NO_PAD ((SDL_GameControllerButton)SDL_CONTROLLER_BUTTON_INVALID)
#define ROW(name, key, bit, group, k1, b1) {name, key, bit, group, 0, {k1, SDL_SCANCODE_UNKNOWN}, {b1, NO_PAD}}
static const RrhkAction actions[ACTIONS] = {
    ROW("Up", L"Up", 1, RRHK_DIR, SDL_SCANCODE_UP, SDL_CONTROLLER_BUTTON_DPAD_UP),
    ROW("Down", L"Down", 2, RRHK_DIR, SDL_SCANCODE_DOWN, SDL_CONTROLLER_BUTTON_DPAD_DOWN),
    ROW("Left", L"Left", 4, RRHK_DIR, SDL_SCANCODE_LEFT, SDL_CONTROLLER_BUTTON_DPAD_LEFT),
    ROW("Right", L"Right", 8, RRHK_DIR, SDL_SCANCODE_RIGHT, SDL_CONTROLLER_BUTTON_DPAD_RIGHT),
    ROW("Button A", L"Fire", 16, RRHK_FACE, SDL_SCANCODE_S, SDL_CONTROLLER_BUTTON_A),
    ROW("Start", L"Start", 32, RRHK_SYSTEM, SDL_SCANCODE_RETURN, SDL_CONTROLLER_BUTTON_START)};
#define W 160
#define H 144
static uint32_t picture[W * H];
static RrhkMachine machine;
static const uint32_t *pixels(void) { clock_us += WORK_US; return picture; }
static int players(void) { return 1; }
static void reset(void) {}
static void pause_machine(bool paused) { (void)paused; }
static size_t audio(int16_t *pcm, size_t capacity) { (void)pcm; (void)capacity; return 0; }
static uint64_t zero(void) { return 0; }
static bool run_frame(uint16_t p1, uint16_t p2) {
    (void)p1; (void)p2;
    if (++played == AFTER) {                   /* this case's screen, measured again as when the player changes it */
        if (after_lock) false_holds += held_long() - held_before;
        at_screen = at_case;
        machine.frame_seconds = 1.0 / cases[at_case].machine_hz;
        rrhk_sync.active = rrhk_sync.remeasure = true;
        rrhk_sync.mode = cases[at_case].mode;
    } else if (played == PLAY) {
        rrhk_ui()->menu = RRHK_MENU_OPTIONS;
        rrhk_option_select(0);
        in_menu = true;
        clock_us += (Uint64)at_case * 5300;    /* each menu runs, and closes, at another moment of the refresh */
        next_press();
    }
    return true;
}
static int width(void) { return W; }
static int height(void) { return H; }
static RrhkMachine machine = {
    .ini_section = L"TestMenuPace", .console_name = "Menu pace", .table_players = 1, .players = players,
    .actions = actions, .action_count = ACTIONS, .up = A_UP, .down = A_DOWN, .left = A_LEFT, .right = A_RIGHT, .start = A_START,
    .max_width = W, .max_height = H, .frame_seconds = 1.0 / 50.0,
    .reset = reset, .run_frame = run_frame, .pause = pause_machine, .pixels = pixels,
    .visible_width = width, .visible_height = height, .raster_height = height, .display_width = width,
    .audio = audio, .interpreted = zero, .audio_interpreted = zero};
const RrhkMachine *rrhk_adapter(void) { return &machine; }

static int checks, failures;
static void check(bool ok, const char *what) {
    ++checks;
    if (!ok) { ++failures; printf("FAIL %s\n", what); }
}

int main(void) {
    SDL_SetMainReady();
    for (int i = 0; i < W * H; ++i) picture[i] = 0xff000000u;
    if (SDL_Init(SDL_INIT_GAMECONTROLLER) != 0) { fprintf(stderr, "SDL: %s\n", SDL_GetError()); return 2; }
    SDL_SetEventFilter(no_flood, NULL);
    stick = SDL_JoystickOpen(SDL_JoystickAttachVirtual(SDL_JOYSTICK_TYPE_GAMECONTROLLER, SDL_CONTROLLER_AXIS_MAX, SDL_CONTROLLER_BUTTON_MAX, 0));
    check(stick != NULL, "the virtual pad is plugged in");
    SDL_JoystickSetVirtualAxis(stick, SDL_CONTROLLER_AXIS_TRIGGERLEFT, -32768);
    SDL_JoystickSetVirtualAxis(stick, SDL_CONTROLLER_AXIS_TRIGGERRIGHT, -32768);
    check(rrhk_main(&machine, "Menu pace", 1) == 0, "the run ends by itself");
    check(false_holds == 0, "a closed menu counts no picture held longer than it was");
    for (int c = 0; c < CASES; ++c) {
        const double refresh = 1000.0 / cases[c].hz;
        const bool locked = cases[c].mode == RRHK_SYNC_LOCKED;
        double mean[INPUTS];
        for (int i = 0; i < INPUTS; ++i) {
            mean[i] = answered[c][i] ? total[c][i] / answered[c][i] : 1e9;
            printf("%d Hz %s %s, %d Hz machine, %s: %d answers, mean %.1f ms, worst %.1f ms\n", cases[c].hz, cases[c].screen == QUEUED ? "queued" : "direct",
                   locked ? "locked" : "not locked", cases[c].machine_hz, input_name[i], answered[c][i], mean[i], worst[c][i]);
            check(answered[c][i] == PRESSES, "every press moves the row");
            check(mean[i] <= (locked ? 1.35 : 1.5) * refresh, "a menu answers within about one refresh");
            check(worst[c][i] <= 2.2 * refresh, "and never much later than the second one");
            check(SDL_fabs(mean[i] - mean[KEY]) <= 0.2 * refresh, "a pad is answered as a key is");
        }
    }
    printf("%d checks, %d failures\n", checks, failures);
    return failures ? 1 : 0;
}
