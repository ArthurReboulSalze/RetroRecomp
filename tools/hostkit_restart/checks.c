/* A game that starts itself again (native/hostkit/shell/rrhk_restart.inc, docs/HOST_KIT.md D71) through the host kit's real loop, with no
 * game (tools/hostkit_restart_selftest.py).
 *
 * The kit's shell is compiled as an export compiles it, around a small fake machine, under SDL's dummy video and audio drivers (a hidden
 * window, no sound device). Each run of the program writes its lines to its own file, named by RESTART_LOG (on Windows both are there for a moment); the new run is told from the first by
 * the kit's own variable. RESTART_CASE:
 *   - `same`: the window is put at 200,150 and sized 768 x 576, the machine asks to start again; the kit takes the place; the machine writes
 *     its file (half a second later), then lets the new run go: the same arguments, the file whole, the same place and size, raised once, a
 *     lock the first run left open free again, no variable left for a third run;
 *   - `argument`: the new run has that argument alone (the Neo Geo's mode);
 *   - `full`: in full screen since the window above: full screen again, and the window comes back to its place;
 *   - `gone`: the screen of the first run is no longer there: the window opens in the middle of one that is;
 *   - `left`: the main never lets the new run go (a failure on the way): no line of it, no process left;
 *   - `match`: in a match nothing is asked;
 *   - `key`: a key held when the run ends: the window closes once it is let go; `key-held`: held for good, after a second, and the new run
 *     takes neither its repeats nor its press until it was let go, then its next one; `pairs-held`: the same on a keyboard that repeats a held
 *     key as a release and a press (rrhk_events.c): it is still held in both runs;
 *   - `pad-held`: Start+Back restarts and stays held: the new run does not restart again; let go and held again, it does;
 *   - `trigger-held`: a trigger held through the restart, never still: the new run hides it until it is let go, and nothing else: the
 *     button pressed meanwhile reaches the game at every frame; `trigger-rest`: one that rests a little open is not held: no wait;
 *   - `closed`: the window is closed while the key is still held: the player leaves, no new run;
 *   - `refused` (Windows): the program cannot be started: nothing is asked, this run goes on;
 *   - `paused`: Shift+F1 while the machine is paused restarts at once;
 *   - `edge`: a window whose middle is outside the screen comes back on that screen, moved inside it (D63), not in its middle;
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
#include <tlhelp32.h>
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
static int restarts;                       /* how many times the kit asked for one */
static SDL_Joystick *stick;
static int frames, places;
static Uint64 held_from;                   /* `key`: when the run that restarts began to end */

static bool is(const char *name) { return !strcmp(which, name); }
static void say(const char *key, const char *value) {
    char path[96];
    snprintf(path, sizeof path, "%s.%s.txt", getenv("RESTART_LOG"), again ? "second" : "first");
    FILE *f = fopen(path, "ab");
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
#ifdef _WIN32
/* Windows gives no leave to a process that has made no call to the window system yet (error 87), and says so only to a program that has a
 * leave to give, which a hidden run has not. So the state itself is read: a thread of the new process takes a message, or it does not. */
static int new_run_ready(void) {
    HANDLE all = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS | TH32CS_SNAPTHREAD, 0);
    PROCESSENTRY32W process = {.dwSize = sizeof process};
    THREADENTRY32 thread = {.dwSize = sizeof thread};
    DWORD id = 0;
    int ready = 0;
    for (BOOL on = Process32FirstW(all, &process); on; on = Process32NextW(all, &process))
        if (process.th32ParentProcessID == GetCurrentProcessId() && process.th32ProcessID > 4 && wcsstr(process.szExeFile, L"restart")) id = process.th32ProcessID;
    for (BOOL on = Thread32First(all, &thread); id && on; on = Thread32Next(all, &thread))
        if (thread.th32OwnerProcessID == id && PostThreadMessageW(thread.th32ThreadID, WM_NULL, 0, 0)) ready = 1;
    CloseHandle(all);
    return ready;
}
#endif
static void reset(void) {
    if (reopen) { rrhk_stop(); return; }
    ++restarts;
    if (again && is("pad-held")) return;       /* counted only */
    asked_again = rrhk_start_again(is("argument") ? "--mvs" : NULL);
#ifdef _WIN32
    if (asked_again && !again) say_number("ready", new_run_ready());
#endif
}
static void pause_machine(bool paused) { (void)paused; }
static size_t audio(int16_t *pcm, size_t capacity) { (void)pcm; (void)capacity; return 0; }
static uint64_t zero(void) { return 0; }
static int width(void) { return PIC_W; }
static int height(void) { return PIC_H; }
static const uint32_t *pixels(void) { return picture; }
/* The kit's keyboard state is SDL's own array: a key held as the player's would be. */
static void hold_key(bool down) { ((Uint8 *)SDL_GetKeyboardState(NULL))[SDL_SCANCODE_F11] = down; }
/* Such a keyboard: every 33 ms the key is up for a moment. */
static Uint32 SDLCALL pairs(Uint32 interval, void *unused) { (void)unused; hold_key(false); SDL_Delay(3); hold_key(true); return interval; }
static Uint32 SDLCALL let_go(Uint32 interval, void *unused) { (void)interval; (void)unused; hold_key(false); return 0; }
static void press(Uint32 type, SDL_Scancode key, Uint16 mod) {
    SDL_Event event;
    SDL_zero(event);
    event.type = type; event.key.state = type == SDL_KEYDOWN ? SDL_PRESSED : SDL_RELEASED;
    event.key.keysym.scancode = key; event.key.keysym.mod = mod;
    SDL_PushEvent(&event);
}
static Uint32 SDLCALL close_window(Uint32 interval, void *unused) { SDL_Event quit = {.type = SDL_QUIT}; (void)interval; (void)unused; SDL_PushEvent(&quit); return 0; }
static void hold_buttons(bool down) {
    SDL_JoystickSetVirtualButton(stick, SDL_CONTROLLER_BUTTON_BACK, down);
    SDL_JoystickSetVirtualButton(stick, SDL_CONTROLLER_BUTTON_START, down);
}
static bool plug_pad(void) {
    if (SDL_InitSubSystem(SDL_INIT_GAMECONTROLLER) != 0) return false;
    const int index = SDL_JoystickAttachVirtual(SDL_JOYSTICK_TYPE_GAMECONTROLLER, SDL_CONTROLLER_AXIS_MAX, SDL_CONTROLLER_BUTTON_MAX, 0);
    stick = index >= 0 ? SDL_JoystickOpen(index) : NULL;
    if (stick) { SDL_JoystickSetVirtualAxis(stick, SDL_CONTROLLER_AXIS_TRIGGERLEFT, -32768); SDL_JoystickSetVirtualAxis(stick, SDL_CONTROLLER_AXIS_TRIGGERRIGHT, -32768); }
    return stick != NULL;
}
static bool on_trigger(void) { return is("trigger-held") || is("trigger-rest"); }
/* A trigger of the pad, in the units the game reads (0 to 32767). */
static void pull(int value) { SDL_JoystickSetVirtualAxis(stick, SDL_CONTROLLER_AXIS_TRIGGERLEFT, (Sint16)(value * 2 - 32768)); }
static int presses;
static bool key_event(RrhkUi *ui, SDL_Scancode key, bool *running) { (void)ui; (void)running; presses += key == SDL_SCANCODE_F11; return key == SDL_SCANCODE_F11; }
#ifdef _WIN32
static bool set_aside(bool away) {               /* this program's file: gone from its name, and back */
    static wchar_t self[32768], other[32768];
    if (away) { GetModuleFileNameW(NULL, self, 32768); wcscpy(other, self); wcscat(other, L".away"); }
    return MoveFileW(away ? self : other, away ? other : self) != 0;
}
#endif

static bool run_frame(uint16_t p1, uint16_t p2) {
    (void)p2;
    ++frames;
    if (on_trigger() && frames == 1) rrhk.buttons[0][4] = RRHK_PAD_LEFT_TRIGGER;
    if (again && on_trigger()) {                               /* Button A on the trigger, Up on its own */
        static int up, start, start_after;
        if (frames > 22 && frames <= 50) up += (p1 & actions[0].bit) != 0;
        if (p1 & actions[4].bit) ++*(frames <= 60 ? &start : &start_after);
        if (frames < 60) pull((is("trigger-held") ? 30000 : 10000) + (frames & 1 ? 300 : -300));
        if (frames == 20 || frames == 52) SDL_JoystickSetVirtualButton(stick, SDL_CONTROLLER_BUTTON_DPAD_UP, frames == 20);
        if (frames == 60) pull(0);
        if (frames == 70) pull(30000);
        if (frames < 90) return true;
        say_number("up", up); say_number("trigger held", start); say_number("trigger after", start_after > 10);
        return false;
    }
    if (again && is("key-held")) {
        if (frames == 3 || frames == 4) press(SDL_KEYDOWN, SDL_SCANCODE_F11, 0);     /* the key repeats, new for this window */
        if (frames == 6) { say_number("presses held", presses); press(SDL_KEYUP, SDL_SCANCODE_F11, 0); }
        if (frames == 14) press(SDL_KEYDOWN, SDL_SCANCODE_F11, 0);
        if (frames == 18) say_number("presses", presses);
    }
    if (again && is("pairs-held")) {
        if (frames >= 2 && frames < 14 && !(frames & 1)) { press(SDL_KEYUP, SDL_SCANCODE_F11, 0); press(SDL_KEYDOWN, SDL_SCANCODE_F11, 0); }
        if (frames == 14) { say_number("presses held", presses); press(SDL_KEYUP, SDL_SCANCODE_F11, 0); }
        if (frames == 24) press(SDL_KEYDOWN, SDL_SCANCODE_F11, 0);
        if (frames == 28) say_number("presses", presses);
    }
    if (again && is("pad-held")) {
        if (frames == 2) hold_buttons(true);                   /* the first report of a pad just opened: its buttons go down */
        if (frames == 90) { say_number("restarts held", restarts); hold_buttons(false); }
        if (frames == 100) hold_buttons(true);
        if (frames < 180 && !(frames > 100 && restarts)) return true;
        say_number("restarts", restarts);
        return false;
    }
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
        int x = is("edge") ? -500 : 200, y = 150;
        if (at) sscanf(at, "%d,%d", &x, &y);
        SDL_SetWindowPosition(rrhk_window(), x, y);
        SDL_SetWindowSize(rrhk_window(), 768, 576);
    }
    if (frames == 4 && is("full")) rrhk_display_set(2);
    if (frames == 4 && is("maximized")) SDL_MaximizeWindow(rrhk_window());
    if (is("pad-held")) {                                      /* the pad's own combination asks (half a second) */
        if (frames == 6) hold_buttons(true);
        if (asked_again) return false;
        return frames < 600;
    }
    if (frames > 6 && is("refused")) {
        if (frames < 26) return true;
        say_number("went on", frames);
        say_number("skipped", (long long)getenv("RETRORECOMP_RESUME_FRESH") != 0 && getenv("RETRORECOMP_RESUME_FRESH")[0]);
        return false;
    }
    if (frames < 6) return true;
    if (frames > 6) return false;                               /* `paused`: the kit ends the loop, no frame runs */
    say_window("window");
    if (on_trigger()) { pull(is("trigger-held") ? 30000 : 10000); SDL_PumpEvents(); }
    if (is("paused")) { rrhk_ui()->paused = 1; press(SDL_KEYDOWN, SDL_SCANCODE_F1, KMOD_LSHIFT); return true; }
#ifdef _WIN32
    if (is("refused")) {
        if (!set_aside(true)) exit(9);
        reset();
        say_number("asked", asked_again);
        if (!set_aside(false)) exit(9);
        return true;
    }
#endif
    if (is("match")) rrhk_session_on = true;
    held_from = SDL_GetTicks64();
    if (is("key") || is("key-held") || is("pairs-held") || is("closed")) hold_key(true);
    if (is("pairs-held")) SDL_AddTimer(30, pairs, NULL);
    if (is("key")) SDL_AddTimer(300, let_go, NULL);
    if (is("closed")) SDL_AddTimer(200, close_window, NULL);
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
    .key_event = key_event, .audio = audio, .interpreted = zero, .audio_interpreted = zero, .native_caption = RRHK_CORE_CAPTION};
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
    if ((is("pad-held") || on_trigger()) && !plug_pad()) return 7;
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
