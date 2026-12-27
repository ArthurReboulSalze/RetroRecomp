/* Sega Saturn adapter of the host kit: the digital pad of two players, the picture, the sound and quick states of the
 * whole machine. The machine is the engine's, driven through saturn_host.c. */
#include <SDL.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <wchar.h>

#include "platform_io.h"
#include "saturn_host.h"
#include "hostkit/hostkit.h"
#include "hostkit/words/saturn.inc"   /* its own game-menu words (rr_words_add) */

/* One gamepad button for every player's table. */
#define PADS(button) {button, button, button, button}

/* The Saturn's digital pad: thirteen controls on the engine's own pad bits. */
enum { A, B, C, X, Y, Z, L, R, START, UP, DOWN, LEFT, RIGHT, ACTIONS };
static const RrhkAction actions[ACTIONS] = {
    {"A", L"A", SATURN_PAD_A, RRHK_FACE, 0, {SDL_SCANCODE_S, SDL_SCANCODE_KP_8}, PADS(SDL_CONTROLLER_BUTTON_A)},
    {"B", L"B", SATURN_PAD_B, RRHK_FACE, 0, {SDL_SCANCODE_D, SDL_SCANCODE_KP_9}, PADS(SDL_CONTROLLER_BUTTON_B)},
    {"C", L"C", SATURN_PAD_C, RRHK_FACE, 0, {SDL_SCANCODE_F, SDL_SCANCODE_KP_6}, PADS(SDL_CONTROLLER_BUTTON_RIGHTSHOULDER)},
    {"X", L"X", SATURN_PAD_X, RRHK_FACE, 0, {SDL_SCANCODE_E, SDL_SCANCODE_KP_0}, PADS(SDL_CONTROLLER_BUTTON_X)},
    {"Y", L"Y", SATURN_PAD_Y, RRHK_FACE, 0, {SDL_SCANCODE_R, SDL_SCANCODE_KP_PERIOD}, PADS(SDL_CONTROLLER_BUTTON_Y)},
    {"Z", L"Z", SATURN_PAD_Z, RRHK_FACE, 0, {SDL_SCANCODE_T, SDL_SCANCODE_KP_ENTER}, PADS(SDL_CONTROLLER_BUTTON_LEFTSHOULDER)},
    {"L", L"L", SATURN_PAD_L, RRHK_FACE, 0, {SDL_SCANCODE_Q, SDL_SCANCODE_KP_4}, PADS(RRHK_PAD_LEFT_TRIGGER)},
    {"R", L"R", SATURN_PAD_R, RRHK_FACE, 0, {SDL_SCANCODE_W, SDL_SCANCODE_KP_7}, PADS(RRHK_PAD_RIGHT_TRIGGER)},
    {"Start", L"Start", SATURN_PAD_START, RRHK_SYSTEM, 0, {SDL_SCANCODE_RETURN, SDL_SCANCODE_KP_MINUS}, PADS(SDL_CONTROLLER_BUTTON_START)},
    {"Up", L"Up", SATURN_PAD_UP, RRHK_DIR, 0, {SDL_SCANCODE_UP, SDL_SCANCODE_KP_5}, PADS(SDL_CONTROLLER_BUTTON_DPAD_UP)},
    {"Down", L"Down", SATURN_PAD_DOWN, RRHK_DIR, 0, {SDL_SCANCODE_DOWN, SDL_SCANCODE_KP_2}, PADS(SDL_CONTROLLER_BUTTON_DPAD_DOWN)},
    {"Left", L"Left", SATURN_PAD_LEFT, RRHK_DIR, 0, {SDL_SCANCODE_LEFT, SDL_SCANCODE_KP_1}, PADS(SDL_CONTROLLER_BUTTON_DPAD_LEFT)},
    {"Right", L"Right", SATURN_PAD_RIGHT, RRHK_DIR, 0, {SDL_SCANCODE_RIGHT, SDL_SCANCODE_KP_3}, PADS(SDL_CONTROLLER_BUTTON_DPAD_RIGHT)}};

static int players(void) { return 2; }
static void reset(void) { rr_saturn_restart(); rrhk_autofire_reset(); }
static void pause_machine(bool paused) { (void)paused; }

/* A late picture does not wait for the screen. On a 60 Hz screen the host kit locks the game to the display: a frame that takes 21 ms
 * (a Saturn game's work often falls in one field out of two) is held two refreshes, the short frame after it one, and the time
 * lost never comes back: the picture still looks smooth, the sound runs out. `owed` is the time the game is behind its own rate; while it owes
 * more than LATE, its pictures are presented without waiting, so the short frames win the time back. On time, nothing changes.
 * RR_SATURN_LATE=0 in the environment keeps the plain wait; a hidden test run has no screen to wait for, so RR_SATURN_TEST_VSYNC=1 waits as
 * one of 60 Hz would. */
#define FRAME_SECONDS (1.0 / 59.8261)              /* NTSC fields (the first BIOS supported is North America's) */
#define LATE 0.004
#define ON_TIME 0.0005
#define OWED_MAX 0.25                              /* a longer stop (a load, a menu) is not won back */
static struct {
    SDL_Renderer *unwaited;                        /* its wait is off for the present under way */
    double presented, started, owed;               /* the last present, the start of the frame under way */
    int plain, test_vsync;
} late = {.plain = -1};

static double seconds_now(void) { return (double)SDL_GetPerformanceCounter() / (double)SDL_GetPerformanceFrequency(); }

static bool waits_for_screen(SDL_Renderer *renderer) {
    SDL_RendererInfo info;
    return SDL_GetRendererInfo(renderer, &info) == 0 && (info.flags & SDL_RENDERER_PRESENTVSYNC);
}

/* The host kit finds its own choice again before it decides for the next picture. */
static void wait_again(void) {
    if (late.unwaited) SDL_RenderSetVSync(late.unwaited, 1);
    late.unwaited = NULL;
}

static void before_present(SDL_Renderer *renderer) {
    if (late.plain < 0) {
        const char *plain = getenv("RR_SATURN_LATE"), *test = getenv("RR_SATURN_TEST_VSYNC");
        late.plain = plain && plain[0] == '0';
        late.test_vsync = test && test[0] == '1' && getenv("RETRORECOMP_HOST_TEST_FRAMES");
    }
    double now = seconds_now();
    const double spent = now - late.presented;
    /* A frame held one refresh is on time: the kit's sound already follows the small difference between the two rates. Time won is kept
     * too (below zero), or winning a late frame back would run ahead and the sound would be thrown away. */
    if (SDL_fabs(spent - FRAME_SECONDS) > ON_TIME) late.owed += spent - FRAME_SECONDS;
    if (late.owed < -FRAME_SECONDS) late.owed = -FRAME_SECONDS;
    /* No frame run since the last present: a menu or a pause. */
    if (late.owed > OWED_MAX || late.started < late.presented) late.owed = 0;
    bool waits = waits_for_screen(renderer);
    if (waits && !late.plain && late.owed > LATE) {
        /* The kit takes a present less than half a refresh after the last one for a screen that does not wait, and slows down. */
        while (seconds_now() - late.started < FRAME_SECONDS * 0.52) SDL_Delay(0);
        if (SDL_RenderSetVSync(renderer, 0) == 0) { late.unwaited = renderer; waits = false; }
    }
    if (waits && late.test_vsync) {
        const double refresh = 1.0 / 60.0, next = ((uint64_t)(seconds_now() / refresh) + 1) * refresh;
        while (seconds_now() < next) SDL_Delay(next - seconds_now() > 0.002 ? 1 : 0);
    }
    late.presented = now;
}

static bool run_frame(uint16_t p1, uint16_t p2) {
    static bool said;
    wait_again();
    late.started = seconds_now();
    bool ran = rr_saturn_frame(p1, p2);
    if (!said && rr_saturn_media_fault()) {
        said = true;
        rrhk_notice(rrhk_tr("The disc in this game file is damaged: convert it again.",
                            "Le disque de ce fichier de jeu est abime : reconvertissez-le."), 12000);
    }
    return ran;
}
static const uint32_t *pixels(void) { int w, h; return rr_saturn_pixels(&w, &h); }
/* Before the first frame is drawn the machine has no picture yet (0 x 0): the window opens at the Saturn's usual 320 x 224, blank,
   and the host kit follows the game's own size from its first frame on. */
static void picture_size(int *w, int *h) {
    rr_saturn_pixels(w, h);
    if (*w <= 0 || *h <= 0) { *w = 320; *h = 224; }
}
static int visible_width(void) { int w, h; picture_size(&w, &h); return w; }
static int visible_height(void) { int w, h; picture_size(&w, &h); return h; }
static int raster_height(void) { return visible_height(); }
/* Shown at 4:3 whatever the resolution (320 to 704 pixels across, 224 to 512 lines). */
static int display_width(void) { return visible_height() * 4 / 3; }
static size_t audio(int16_t *pcm, size_t capacity) { return rr_saturn_take_audio(pcm, capacity) / 2; }
static bool audio_enable(unsigned rate) { return rate == 44100; }
static bool state_ready(void) { return true; }       /* a frame ends between two instructions of every processor */

const RrhkMachine *rrhk_adapter(void) {
    static RrhkMachine machine;
    if (!machine.actions) {
        machine = (RrhkMachine){
            .ini_section = L"Saturn", .console_name = "Sega Saturn",
            .table_players = 4, .players = players,
            .actions = actions, .action_count = ACTIONS,
            .up = UP, .down = DOWN, .left = LEFT, .right = RIGHT, .start = START,
            .max_width = RR_SATURN_MAX_WIDTH, .max_height = RR_SATURN_MAX_HEIGHT,
            .frame_seconds = FRAME_SECONDS,
            .audio_model = RRHK_AUDIO_RING, .audio_rate = 44100, .audio_enable = audio_enable, .audio_channels = 2,
            .reset = reset, .run_frame = run_frame, .pause = pause_machine, .before_present = before_present,
            .pixels = pixels, .visible_width = visible_width, .visible_height = visible_height,
            .raster_height = raster_height, .display_width = display_width,
            .audio = audio, .interpreted = rr_saturn_interpreted, .audio_interpreted = rr_saturn_audio_interpreted,
            .state_path = rr_saturn_state_path, .state_ready = state_ready, .state_file = rr_saturn_state_file,
            .native_caption = RRHK_CORE_CAPTION,
            .words = RR_WORDS_SATURN_ROWS, .word_count = RR_WORDS_SATURN_COUNT,
        };
    }
    return &machine;
}

int rr_saturn_sdl_main(const char *title) { return rrhk_main(rrhk_adapter(), title, 1); }
