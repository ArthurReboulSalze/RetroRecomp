/* How long an open menu takes to answer a press, on a made-up clock and screen (tools/hostkit_menu_pace_selftest.py).
 *
 * The kit's shell is compiled as an export compiles it, on the made-up PC of tools/hostkit_made_up_pc.h (its clock, its two screens, its
 * machine: no adapter, no ROM).
 * Each case plays a little, opens the options and presses Down many times, at as many moments of the refresh, on a key, a
 * gamepad's D-pad or its left stick. Checked, from the press to the refresh that shows the new row: a menu, its game locked to the screen
 * or not, reads it within a millisecond or two and shows it at the first refresh its picture can reach (it waited for the screen, then for
 * the end of a sleep: up to 60 ms at 50 Hz), and a pad as a key. A menu closed adds nothing to the cadence of the locked frames.
 * No visible window, no sound. Original RetroRecomp code: MIT. */
#include "../hostkit_made_up_pc.h"

enum { KEY, PAD, STICK, INPUTS };
enum { DIRECT, QUEUED };
typedef struct { int hz, screen, mode, machine_hz; } Case;      /* the screen, « Sync to display », the machine */
static const Case cases[] = {{50, DIRECT, RRHK_SYNC_LOCKED, 50}, {50, QUEUED, RRHK_SYNC_LOCKED, 50}, {60, DIRECT, RRHK_SYNC_LOCKED, 60}, {60, QUEUED, RRHK_SYNC_LOCKED, 60},
                             {144, QUEUED, RRHK_SYNC_FREE, 60}, {50, QUEUED, RRHK_SYNC_FREE, 50}, {60, DIRECT, RRHK_SYNC_AUTO, 50}};      /* the last: a PAL game on a 60 Hz screen, never locked */
#define CASES (int)(sizeof cases / sizeof cases[0])
#define PRESSES 24
#define PLAY 90                 /* the frames played before each menu */
#define AFTER 10                /* those just after one, on the same screen: their cadence is checked */
#define WORK_US 2500            /* what drawing a menu's picture takes here */
static const char *const input_name[INPUTS] = {"key", "pad", "stick"};

static int at_case, at_screen, input, presses, row_before;      /* at_screen: the case whose screen is there (at_case once AFTER is played) */
static bool in_menu, asked;
static Uint64 press_at, release_at;
static double total[CASES][INPUTS], worst[CASES][INPUTS], read_ms[CASES][INPUTS];
static bool counted;
static int answered[CASES][INPUTS];
static SDL_Joystick *stick;

static void presented(Uint64 shown) {
    if (!in_menu || !asked || rrhk_option_selected() == row_before) return;
    const double ms = (double)(shown - press_at) / 1000.0;
    total[at_case][input] += ms;
    if (ms > worst[at_case][input]) worst[at_case][input] = ms;
    ++answered[at_case][input];
    asked = false;
}
static void played_period(const int16_t *pcm, unsigned frames, double at) { (void)pcm; (void)frames; (void)at; }      /* no sound in this check */
static size_t audio(int16_t *pcm, size_t capacity) { (void)pcm; (void)capacity; return 0; }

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
/* The player acts whenever SDL looks, in the loop as in the menu's wait. */
static void player(void) {
    if (in_menu && asked && !counted && rrhk_option_selected() != row_before) { read_ms[at_case][input] += (double)(clock_us - press_at) / 1000.0; counted = true; }
    if (in_menu) {
        if (press_at && !asked && !release_at && clock_us >= press_at) {
            row_before = rrhk_option_selected();
            asked = true; counted = false; release_at = press_at + 60000;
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
                if (at_case == CASES) { at_case = CASES - 1; leave(); played = PLAY + 1; }
            }
        }
    }
}
int __real_SDL_PollEvent(SDL_Event *event);
int __wrap_SDL_PollEvent(SDL_Event *event) { player(); return __real_SDL_PollEvent(event); }
void __real_SDL_PumpEvents(void);
void __wrap_SDL_PumpEvents(void) { player(); __real_SDL_PumpEvents(); }

static bool run_frame(uint16_t p1, uint16_t p2) {
    (void)p1; (void)p2;
    if (++played == AFTER) {                   /* this case's screen, measured again as when the player changes it */
        if (after_lock) false_holds += held_long() - held_before;
        at_screen = at_case;
        screen_hz = cases[at_case].hz; screen_holds = cases[at_case].screen == QUEUED;
        machine.frame_seconds = 1.0 / cases[at_case].machine_hz;
        rrhk_sync.active = rrhk_sync.remeasure = true;
        rrhk_sync.mode = cases[at_case].mode;
    } else if (played == PLAY) {
        rrhk_ui()->menu = RRHK_MENU_OPTIONS;
        rrhk_option_select(0);
        in_menu = true;
        pass((Uint64)at_case * 5300);         /* each menu runs, and closes, at another moment of the refresh */
        next_press();
    }
    return true;
}
int main(void) {
    SDL_SetMainReady();
    drawing_us = WORK_US;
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
        const double soonest = WORK_US / 1000.0 + refresh / 2;      /* the picture drawn, then half a refresh on average */
        double mean[INPUTS];
        for (int i = 0; i < INPUTS; ++i) {
            mean[i] = answered[c][i] ? total[c][i] / answered[c][i] : 1e9;
            printf("%d Hz %s %s, %d Hz machine, %s: %d answers, read %.1f ms, shown mean %.1f ms, worst %.1f ms\n", cases[c].hz, cases[c].screen == QUEUED ? "queued" : "direct",
                   locked ? "locked" : "not locked", cases[c].machine_hz, input_name[i], answered[c][i], answered[c][i] ? read_ms[c][i] / answered[c][i] : -1.0, mean[i], worst[c][i]);
            check(answered[c][i] == PRESSES, "every press moves the row");
            check(read_ms[c][i] <= 2.5 * PRESSES, "a press ends the menu's wait");
            check(mean[i] <= soonest + 3.0, "and is shown at the first refresh its picture can reach");
            check(worst[c][i] <= refresh + 2 * WORK_US / 1000.0 + 3.0, "or never much later");
            check(SDL_fabs(mean[i] - mean[KEY]) <= 0.2 * refresh, "a pad is answered as a key is");
        }
    }
    printf("%d checks, %d failures\n", checks, failures);
    return failures ? 1 : 0;
}
