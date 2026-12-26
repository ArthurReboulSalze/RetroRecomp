/* A game that starts itself again (native/hostkit/shell/rrhk_restart.inc, docs/HOST_KIT.md D71) through the host kit's real loop, with no
 * game (tools/hostkit_restart_selftest.py).
 *
 * The kit's shell is compiled as an export compiles it, around a small fake machine, under SDL's dummy video and audio drivers (a hidden
 * window, no sound device). Each run of the program writes its lines to the file named by RESTART_LOG; the new run is told from the first by
 * the kit's own variable. RESTART_CASE:
 *   - `same`: the window is put at 200,150 and sized 768 x 576, the machine asks to start again; the kit takes the place; the machine writes
 *     its file (half a second later), then lets the new run go: the same arguments, the file whole, the same place and size, raised once, a
 *     lock the first run left open free again, no variable left for a third run;
 *   - `argument`: the new run has that argument alone (the Neo Geo's mode);
 *   - `full`: in full screen since the window above: full screen again, and the window comes back to its place;
 *   - `gone`: the screen of the first run is no longer there: the window opens in the middle of one that is;
 *   - `left`: the main never lets the new run go (a failure on the way): no line of it, no process left;
 *   - `match`: in a match nothing is asked;
 *   - `key`: a key held when the run ends: the new process is made once it is let go; held for good: after a second;
 *   - `maximized` (by hand, with a real video driver: the dummy one maximizes nothing): maximized again, on the same screen;
 *   - `inside`: a guest that opens the kit again in its process (the Master System): the same place, raised once.
 * Original Retro-Recomp code: MIT. */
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
#include "hostkit/hostkit_session.h"
#ifdef _WIN32
#include <shellapi.h>
#else
#include <fcntl.h>
#include <sys/file.h>
#endif

int rr_feedback_toggle(void) { return 0; }
const char *rr_feedback_label(void) { return "F12 Record fallback hints: OFF"; }
int rr_feedback_pending(void) { return 0; }
void rr_feedback_finish(void) {}
#ifndef _WIN32
const void *rr_resource(unsigned id, size_t *size) { (void)id; *size = 0; return NULL; }
#endif

#define NO_KEY SDL_SCANCODE_UNKNOWN
#define ROW(name, ini, bit, group, k1, b1) {name, ini, bit, group, 0, {k1, NO_KEY}, {b1, b1}}
static const RrhkAction actions[] = {
    ROW("Up", L"Up", 1, RRHK_DIR, SDL_SCANCODE_UP, SDL_CONTROLLER_BUTTON_DPAD_UP),
    ROW("Down", L"Down", 2, RRHK_DIR, SDL_SCANCODE_DOWN, SDL_CONTROLLER_BUTTON_DPAD_DOWN),
    ROW("Left", L"Left", 4, RRHK_DIR, SDL_SCANCODE_LEFT, SDL_CONTROLLER_BUTTON_DPAD_LEFT),
    ROW("Right", L"Right", 8, RRHK_DIR, SDL_SCANCODE_RIGHT, SDL_CONTROLLER_BUTTON_DPAD_RIGHT),
    ROW("Button A", L"Fire1", 16, RRHK_FACE, SDL_SCANCODE_D, SDL_CONTROLLER_BUTTON_A)};

#define PIC_W 256
#define PIC_H 192
#define BEFORE "before.txt"                /* what the first run writes once its window is closed */
static uint32_t picture[PIC_W * PIC_H];
static const char *which = "";
static bool again;                         /* this run follows another */
static bool asked_again, reopen;
static int frames, places;
static Uint64 held_from;                   /* `key`: when the run that restarts began to end */

static bool is(const char *name) { return !strcmp(which, name); }
static void say(const char *key, const char *value) {
    FILE *f = fopen(getenv("RESTART_LOG"), "ab");
    if (!f) exit(9);
    fprintf(f, "%s %s=%s\n", again ? "second" : "first", key, value);
    fclose(f);
}
static void say_number(const char *key, long long value) { char text[32]; snprintf(text, sizeof text, "%lld", value); say(key, text); }
static void say_window(const char *key) {
    SDL_Rect at;
    char text[96];
    SDL_GetWindowPosition(rrhk_window(), &at.x, &at.y);
    SDL_GetWindowSize(rrhk_window(), &at.w, &at.h);
    snprintf(text, sizeof text, "%d,%d %dx%d mode %d%s", at.x, at.y, at.w, at.h, rrhk_ui()->fullscreen,
             SDL_GetWindowFlags(rrhk_window()) & SDL_WINDOW_FULLSCREEN ? " full" : SDL_GetWindowFlags(rrhk_window()) & SDL_WINDOW_MAXIMIZED ? " maximized" : "");
    say(key, text);
}

static int players(void) { return 1; }
static void reset(void) {
    if (reopen) { rrhk_stop(); return; }
    asked_again = rrhk_start_again(is("argument") ? "--mvs" : NULL);
}
static void pause_machine(bool paused) { (void)paused; }
static size_t audio(int16_t *pcm, size_t capacity) { (void)pcm; (void)capacity; return 0; }
static uint64_t zero(void) { return 0; }
static int width(void) { return PIC_W; }
static int height(void) { return PIC_H; }
static const uint32_t *pixels(void) { return picture; }
/* The kit's keyboard state is SDL's own array: a key held as the player's would be. */
static void hold_return(bool down) { ((Uint8 *)SDL_GetKeyboardState(NULL))[SDL_SCANCODE_RETURN] = down; }
static Uint32 SDLCALL let_go(Uint32 interval, void *unused) { (void)interval; (void)unused; hold_return(false); return 0; }

static bool run_frame(uint16_t p1, uint16_t p2) {
    (void)p1; (void)p2;
    ++frames;
    if (again || places) {                                     /* the window that follows another */
        if (frames == 40) {
            say_window("window");
            if (is("full")) { rrhk_display_set(0); say_window("window again"); }
            return false;
        }
        return true;
    }
    if (frames == 2 && !is("gone")) {
        rrhk_window_kit_resize(false);
        const char *at = getenv("RESTART_AT");                  /* another screen, tried by hand */
        int x = 200, y = 150;
        if (at) sscanf(at, "%d,%d", &x, &y);
        SDL_SetWindowPosition(rrhk_window(), x, y);
        SDL_SetWindowSize(rrhk_window(), 768, 576);
    }
    if (frames == 4 && is("full")) rrhk_display_set(2);
    if (frames == 4 && is("maximized")) SDL_MaximizeWindow(rrhk_window());
    if (frames < 6) return true;
    say_window("window");
    if (is("match")) rrhk_session_on = true;
    held_from = SDL_GetTicks64();
    if (is("key") || is("key-held")) hold_return(true);
    if (is("key")) SDL_AddTimer(300, let_go, NULL);
    reset();
    if (is("match")) { say_number("asked", asked_again); rrhk_session_on = false; }
    return false;
}

static RrhkMachine machine = {
    .ini_section = L"TestRestart", .console_name = "Test restart", .table_players = 1, .players = players,
    .actions = actions, .action_count = 5, .up = 0, .down = 1, .left = 2, .right = 3, .start = 4,
    .max_width = PIC_W, .max_height = PIC_H, .frame_seconds = 1.0 / 60.0,
    .reset = reset, .run_frame = run_frame, .pause = pause_machine, .pixels = pixels,
    .visible_width = width, .visible_height = height, .raster_height = height, .display_width = width,
    .audio = audio, .interpreted = zero, .audio_interpreted = zero, .native_caption = RRHK_CORE_CAPTION};
const RrhkMachine *rrhk_adapter(void) { return &machine; }

int main(int argc, char **argv) {
    SDL_SetMainReady();
    which = getenv("RESTART_CASE") ? getenv("RESTART_CASE") : "";
    const char *place = getenv("RETRO_RECOMP_STARTED_AGAIN");
    again = place != NULL;
    char errors[4096];
    snprintf(errors, sizeof errors, "%s.%s", getenv("RESTART_LOG"), again ? "second" : "first");
    if (!freopen(errors, "wb", stderr)) return 9;
    say_number("pid", (long long)rr_process_id());
    say_number("arguments", argc - 1);
#ifdef _WIN32
    int count = 0;                          /* the narrow arguments lose what this PC's code page has not */
    wchar_t **wide = CommandLineToArgvW(GetCommandLineW(), &count);
    static char text[4096];
    for (int i = 1; wide && i < count; ++i) say("argument", rr_to_utf8(wide[i], text, sizeof text) ? text : "?");
#else
    for (int i = 1; i < argc; ++i) say("argument", argv[i]);
#endif
    if (again) {
        const char *fresh = getenv("RETRORECOMP_RESUME_FRESH");
        say("fresh", fresh ? fresh : "");
        FILE *f = fopen(BEFORE, "rb");
        char before[16] = "";
        if (f) { if (!fgets(before, sizeof before, f)) before[0] = 0; fclose(f); }
        say("before", before);
#ifndef _WIN32
        const int lock = open("held.lock", O_CREAT | O_RDWR, 0600);
        say_number("lock", flock(lock, LOCK_EX | LOCK_NB) == 0);
#endif
    } else {
        remove(BEFORE);
#ifndef _WIN32
        const int lock = open("held.lock", O_CREAT | O_RDWR, 0600);      /* never closed: a file a machine leaves open */
        if (flock(lock, LOCK_EX | LOCK_NB) != 0) return 9;
#endif
    }
    if (is("gone") && !again) {              /* what a run on a screen since unplugged would have said */
        rrhk_environment("RETRO_RECOMP_STARTED_AGAIN", "9000 9000 768 576 9384 9288 0 0");
        places = 1;
    }
    for (int i = 0; i < PIC_W * PIC_H; ++i) picture[i] = 0xff203040u;
    if (is("inside")) {                      /* the guest owns the loop: closed, opened again */
        reopen = true;
        for (int turn = 0; turn < 2; ++turn, ++places, frames = 0) {
            if (!rrhk_open(&machine, "Restart", 2)) return 8;
            while (rrhk_frame_done()) {}
            rrhk_close();
        }
    } else if (rrhk_main(&machine, "Restart", 2) != 0) return 8;
    say_number("closed after", (long long)(SDL_GetTicks64() - held_from));
    const char *left = getenv("RETRO_RECOMP_STARTED_AGAIN");
    say("variable", left ? left : "");
    if (!again) {
        SDL_Delay(500);                      /* the machine's files, written after the window closed */
        FILE *f = fopen(BEFORE, "wb");
        if (!f) return 9;
        fputs("whole", f);
        fclose(f);
        if (is("left")) { say("left", "yes"); fflush(stderr); _Exit(0); }
    }
    fflush(stderr);
    const bool sent = rrhk_start_again_now();
    say_number("sent", sent);
    say("end", "yes");
    fflush(stderr);
    return 0;
}
