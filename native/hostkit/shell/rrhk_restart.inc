/* A game that starts itself again (docs/HOST_KIT.md D71, Arthur, 26 December 2026: after a restart the window did not always come back in
 * front). Included in rrhk_main.c after rrhk_resume.inc, so that no machine's build list changes.
 *
 * Most machines restart inside their process and keep their window. Two others open a new one:
 *   - a machine whose session is one per process (the Amiga, the Atari ST, the Nintendo 64, a Neo Geo changing mode) asks with
 *     rrhk_start_again and ends its loop as on Quit; its main calls rrhk_start_again_now once every file is written;
 *   - a guest that owns the loop (the Master System, the Game Gear) closes the kit and opens it again (rrhk_stop).
 * Both come back in front, on the same screen, at the same place and size, in the same display mode.
 *
 * Windows lets a program come to the front only when the one in front gives it leave, refuses to give any to a process that has not run
 * yet (error 87), and takes it back at the player's next input elsewhere. So the new process is made as soon as the restart is asked, the
 * game still on; it stops at a gate before its main (restart_gate), a program of Windows by then, and waits there. A program that cannot
 * be started is known at once, and this game goes on. Then the loop ends, the key or button that chose Restart is let go, while our window
 * still has it (one second at most), the new process is given leave, our window closes, the machine writes its files, and the gate opens:
 * no second window or sound, and it reads what was written. A game that stops on the way opens nothing: the new process sees it end, and
 * ends too.
 * On Linux the program is replaced in place (exec) after the files are written: the same process, so whoever started the game (a bundle,
 * Steam, a terminal) still follows it. Its window is raised as a bundle's is; a desktop that prevents focus stealing may keep it behind,
 * and under Wayland the desktop alone chooses its place.
 *
 * What is still held after that second is no press of the new window's (restart_event): not the key that repeats, nor the combination of
 * the pad that would restart again.
 *
 * A keyboard that repeats a held key as a release and a press (rrhk_events.c, the MasterKeys L) still holds it: a key counts as let go once it
 * stayed up for RESTART_UP_MS.
 *
 * On Android a program cannot start itself: the app opens the game again once this process has ended (RR_ANDROID_AGAIN, arm64/android).
 *
 * Never in a match: the session is this process's own. */
#ifdef __ANDROID__
#define RESTART_BY_APP 1
#else
#define RESTART_BY_APP 0
#endif
#if defined(__linux__) && !RESTART_BY_APP
#include <dirent.h>
#include <errno.h>
#endif

#define RESTART_ENV "RETRO_RECOMP_STARTED_AGAIN"
#ifndef _WIN32
#define RESTART_HELD_ENV "RETRO_RECOMP_STARTED_HELD"
#endif
#define RESTART_LET_GO_MS 1000
#define RESTART_UP_MS 60             /* longer than such a keyboard's release (24 ms at most, UP_MS), shorter than a finger's */
#define RESTART_HELD_MAX 8           /* keys told to the new run */
#define RESTART_START_MS 4000        /* the new process at its gate: some tens of milliseconds, more when an antivirus reads it first */

static struct {
    bool asked;                /* this run ends to start again */
    bool raise;                /* this window follows one of the same game: to the front, once */
    bool quiet;                /* a hidden run: no message box */
    char argument[24];         /* the only argument of the new run; empty: the same command line */
    SDL_Scancode keys[RESTART_HELD_MAX];     /* held when the run before ended: not pressed for this one, until let go */
    unsigned pads[RRHK_MAX_PLAYERS];         /* and each player's pad: its buttons and triggers, as one word */
    Uint64 up[RESTART_HELD_MAX], free;       /* since when each of those keys is up, and since when nothing is down; 0: it is */
    Uint64 opened;             /* when this window opened after another; 0: nothing is held back any more */
#ifdef _WIN32
    HANDLE process, ready, go; /* the new process; it is at its gate; it may run */
    HANDLE map;
    char *held;                /* read by the new process once the gate is open */
    DWORD id;
#endif
} restart;

void rrhk_environment(const char *name, const char *value) {
#ifdef _WIN32
    _putenv_s(name, value);                /* "" removes it, there and in what a new process gets */
#else
    if (value[0]) setenv(name, value, 1); else unsetenv(name);
#endif
}

#ifdef _WIN32
static char restart_told[96];           /* what the run before this one said when it opened the gate: what was still held */
/* The gate: in a program started by itself, before its main reads anything. */
#define RESTART_BY_ENV "RETRO_RECOMP_STARTED_BY"
static HANDLE restart_event_named(DWORD by, const wchar_t *what, bool make) {
    wchar_t name[80];
    swprintf(name, 80, L"Local\\RetroRecomp-again-%lu-%ls", (unsigned long)by, what);
    return make ? CreateEventW(NULL, TRUE, FALSE, name) : OpenEventW(EVENT_MODIFY_STATE | SYNCHRONIZE, FALSE, name);
}
static char *restart_shared(DWORD by, bool make, HANDLE *map) {       /* a page of text both can read; NULL without */
    wchar_t name[80];
    swprintf(name, 80, L"Local\\RetroRecomp-again-%lu-held", (unsigned long)by);
    *map = make ? CreateFileMappingW(INVALID_HANDLE_VALUE, NULL, PAGE_READWRITE, 0, sizeof restart_told, name) : OpenFileMappingW(FILE_MAP_READ, FALSE, name);
    return *map ? (char *)MapViewOfFile(*map, make ? FILE_MAP_WRITE : FILE_MAP_READ, 0, 0, sizeof restart_told) : NULL;
}
static void restart_gate(void) {
    char said[16] = "";
    const DWORD length = GetEnvironmentVariableA(RESTART_BY_ENV, said, sizeof said);
    const DWORD by = length && length < sizeof said ? strtoul(said, NULL, 10) : 0;
    if (!by) return;
    rrhk_environment(RESTART_BY_ENV, "");
    HANDLE wait[2] = {restart_event_named(by, L"go", false), OpenProcess(SYNCHRONIZE, FALSE, by)}, ready = restart_event_named(by, L"ready", false);
    if (!wait[0] || !wait[1] || !ready) ExitProcess(1);       /* the first run is gone, or stopped on the way */
    HANDLE map = NULL;
    char *held = restart_shared(by, false, &map);
    IsGUIThread(TRUE);                     /* what Windows wants before it lets anyone give this process leave */
    SetEvent(ready);
    if (WaitForMultipleObjects(2, wait, FALSE, INFINITE) != WAIT_OBJECT_0) ExitProcess(1);
    if (held) { snprintf(restart_told, sizeof restart_told, "%.95s", held); UnmapViewOfFile(held); }
    if (map) CloseHandle(map);
    CloseHandle(wait[0]); CloseHandle(wait[1]); CloseHandle(ready);
}
#if defined(_MSC_VER) && !defined(__clang__)
#pragma section(".CRT$XCU", read)
__declspec(allocate(".CRT$XCU")) void (*const restart_gate_first)(void) = restart_gate;
#else
__attribute__((constructor)) static void restart_gate_first(void) { restart_gate(); }
#endif

static void restart_forget_process(bool end) {
    if (end && restart.process) TerminateProcess(restart.process, 1);        /* at its gate: it has read and opened nothing */
    if (restart.process) CloseHandle(restart.process);
    if (restart.ready) CloseHandle(restart.ready);
    if (restart.go) CloseHandle(restart.go);
    if (restart.held) UnmapViewOfFile(restart.held);
    if (restart.map) CloseHandle(restart.map);
    restart.process = restart.ready = restart.go = restart.map = NULL; restart.held = NULL;
}
/* The new process is at its gate; false: it ended before, or `ms` went by. */
static bool restart_at_gate(DWORD ms, bool *ended) {
    HANDLE wait[2] = {restart.ready, restart.process};
    const DWORD what = WaitForMultipleObjects(2, wait, FALSE, ms);
    *ended = what == WAIT_OBJECT_0 + 1;
    return what == WAIT_OBJECT_0;
}
/* The new process, up to its gate. */
static bool restart_create(void) {
    static wchar_t self[32768], line[32768];           /* not on the stack (a game's thread may have a small one) */
    wchar_t argument[24];
    char by[16];
    const DWORD length = GetModuleFileNameW(NULL, self, 32768);
    bool ready = length && length < 32768, ended = false;
    if (ready && restart.argument[0])
        ready = rr_from_utf8(restart.argument, argument, 24) && !rr_wide_copy(line, 32768, L"\"") && !rr_wide_append(line, 32768, self) &&
                !rr_wide_append(line, 32768, L"\" ") && !rr_wide_append(line, 32768, argument);
    else if (ready) ready = !rr_wide_copy(line, 32768, GetCommandLineW());
    STARTUPINFOW si = {.cb = sizeof si};
    PROCESS_INFORMATION pi;
    restart.ready = restart_event_named(GetCurrentProcessId(), L"ready", true);
    restart.go = restart_event_named(GetCurrentProcessId(), L"go", true);
    restart.held = restart_shared(GetCurrentProcessId(), true, &restart.map);
    snprintf(by, sizeof by, "%lu", (unsigned long)GetCurrentProcessId());
    rrhk_environment(RESTART_BY_ENV, by);
    ready = ready && restart.ready && restart.go && CreateProcessW(self, line, NULL, NULL, FALSE, 0, NULL, NULL, &si, &pi);
    if (!ready) fprintf(stderr, "[host] the game cannot start again (error %lu)\n", (unsigned long)GetLastError());
    rrhk_environment(RESTART_BY_ENV, "");
    if (ready) {
        CloseHandle(pi.hThread);
        restart.process = pi.hProcess; restart.id = pi.dwProcessId;
        restart_at_gate(RESTART_START_MS, &ended);      /* late: waited for again before this process ends */
        if (ended) fprintf(stderr, "[host] the game cannot start again: the new run ended at once\n");
    }
    if (ready && !ended) return true;
    restart_forget_process(false);
    return false;
}
#endif

/* For the new run: where this window is. */
static void restart_place(void) {
    char place[160];
    snprintf(place, sizeof place, "%d %d %d %d %d %d %d %d", saved_window.x, saved_window.y, saved_window.w, saved_window.h,
             saved_centre.x, saved_centre.y, rrhk.fullscreen, saved_maximized);
    rrhk_environment(RESTART_ENV, place);
}

static bool restart_asked(void) { return restart.asked; }

bool rrhk_start_again(const char *argument) {
    if (rrhk_session_active()) return false;
    if (restart.asked) return true;
    const bool skipped = resume.skip;
    const char *driver = SDL_GetCurrentVideoDriver();
    snprintf(restart.argument, sizeof restart.argument, "%s", argument ? argument : "");
    restart.quiet = run.test_frames || (driver && !strcmp(driver, "dummy"));
    remember_window();
    restart_place();
    rrhk_resume_fresh_child();             /* D38: the new run begins fresh, and this stop saves no last session */
    restart.asked = true;
#ifdef _WIN32
    if (!restart_create()) {               /* this game goes on, as if nothing had been asked */
        restart.asked = false;
        resume.skip = skipped;
        rrhk_environment(RESUME_FRESH_ENV, "");
        rrhk_environment(RESTART_ENV, "");
        rrhk_notice(rr_tr("The game could not restart"), 5000);
    }
#else
    (void)skipped;
#endif
    return restart.asked;
}

/* What the run before this one said was still held: the pads' buttons, then the keys. */
static void restart_read_held(void) {
#ifdef _WIN32
    const char *at = restart_told;
#else
    const char *at = getenv(RESTART_HELD_ENV);
#endif
    char *end = NULL;
    if (!at || !at[0]) return;
    for (int p = 0; p < RRHK_MAX_PLAYERS; ++p, at = end) restart.pads[p] = (unsigned)strtoul(at, &end, 10);
    for (int i = 0; i < RESTART_HELD_MAX && end && *end == ' '; ++i) {
        const unsigned long key = strtoul(end + 1, &end, 10);
        restart.keys[i] = key < SDL_NUM_SCANCODES ? (SDL_Scancode)key : SDL_SCANCODE_UNKNOWN;
    }
#ifdef _WIN32
    restart_told[0] = 0;
#else
    rrhk_environment(RESTART_HELD_ENV, "");
#endif
}

/* At the opening, once the settings are read: where the run before this one left its window, and its display mode. For this run only. */
static void restart_read(void) {
    const char *said = getenv(RESTART_ENV);
    SDL_Rect window;
    SDL_Point centre;
    int mode = 0, maximized = 0;
    restart.raise = saved_here;            /* the kit opens again in this process */
    restart_read_held();
    if (!said || !said[0]) return;
    const bool whole = sscanf(said, "%d %d %d %d %d %d %d %d", &window.x, &window.y, &window.w, &window.h, &centre.x, &centre.y, &mode,
                              &maximized) == 8;
    rrhk_environment(RESTART_ENV, "");
    if (!whole || window.w < 0 || window.h < 0 || mode < 0 || mode >= RR_DISPLAY_MODES) return;
    saved_window = window; saved_centre = centre; saved_here = restart.raise = true; saved_maximized = maximized != 0;
    rrhk.fullscreen = mode;
    if (mode) rrhk.fullscreen_last = mode;
}

static bool restart_holds(void) {
    for (int i = 0; i < RESTART_HELD_MAX; ++i) if (restart.keys[i]) return true;
    for (int p = 0; p < RRHK_MAX_PLAYERS; ++p) if (restart.pads[p]) return true;
    return false;
}
static void restart_forget_held(void) { memset(restart.keys, 0, sizeof restart.keys); memset(restart.up, 0, sizeof restart.up); restart.free = 0; memset(restart.pads, 0, sizeof restart.pads); }
/* Those keys and buttons alone are kept from the game, each until it is let go; what the player presses meanwhile is the game's. */
static void restart_hide(void) {
    for (int i = 0; i < RESTART_HELD_MAX; ++i) rrhk_hide_key(restart.keys[i]);
    for (int p = 0; p < RRHK_MAX_PLAYERS; ++p) rrhk_pad_hide_buttons(p, restart.pads[p]);
}

/* The window is shown: to the front, once. A hidden-window test run never asks, nor a match, whose seats are not at their Restart key. */
static void restart_raise(RrhkRun *r) {
    restart.opened = 0;
    if (restart_holds()) {
        restart.opened = SDL_GetTicks64();
        SDL_FlushEvents(SDL_KEYDOWN, SDL_KEYUP);       /* the window before, closed in this process, said its keys up: they are not */
    }
    if (!restart.raise || r->test_frames || rrhk_session_on) return;
    restart.raise = false;
#ifndef _WIN32
    /* X11: a window manager puts the frame, not the picture, where the window was made: moved up by the title bar once it is known */
    SDL_PumpEvents();
    if (saved_window.w && !rrhk.fullscreen) SDL_SetWindowPosition(r->win, saved_window.x, saved_window.y);
#endif
    SDL_RaiseWindow(r->win);
#ifdef _WIN32
    DWORD front = 0;
    GetWindowThreadProcessId(GetForegroundWindow(), &front);
    fprintf(stderr, "[host] started again: the window is raised, %s\n", front == GetCurrentProcessId() ? "in front" : "not in front");
#else
    fprintf(stderr, "[host] started again: the window is raised\n");
#endif
}

/* Still down, as the PC itself says: a key let go between the two windows is told to neither. */
static bool restart_still_held(void) {
    const Uint8 *state = SDL_GetKeyboardState(NULL);
    bool keys = false;
    for (int i = 0; i < RESTART_HELD_MAX; ++i) {
        if (!restart.keys[i]) continue;
        keys = true;
        if (state[restart.keys[i]]) return true;
    }
#ifdef _WIN32
    for (int key = VK_BACK; keys && key < 255; ++key) if (GetAsyncKeyState(key) & 0x8000) return true;      /* any key: SDL keeps which is which */
#else
    (void)keys;
#endif
    for (int p = 0; p < RRHK_MAX_PLAYERS; ++p) if (restart.pads[p] & rrhk_pad_down(p, true)) return true;
    return false;
}
/* Every event of the window that follows another, before anything reads it: true for a press begun in the one before (dropped), until
 * that key or button was let go. `player`: whose pad says it, or -1. NULL: once a frame. */
bool rrhk_restart_event(const SDL_Event *event, int player) {
    bool ours = false;
    if (!restart.opened) return false;
    if (!event) {
        const Uint64 now = SDL_GetTicks64();
        for (int i = 0; i < RESTART_HELD_MAX; ++i)
            if (restart.keys[i] && restart.up[i] && now - restart.up[i] >= RESTART_UP_MS) restart.keys[i] = SDL_SCANCODE_UNKNOWN;
        if (now - restart.opened <= RESTART_LET_GO_MS || restart_still_held()) restart.free = 0;
        else if (!restart.free) restart.free = now;
        else if (now - restart.free >= RESTART_UP_MS) restart_forget_held();
        if (!restart_holds()) restart.opened = 0;
        restart_hide();
        return false;
    }
    if (event->type == SDL_KEYDOWN || event->type == SDL_KEYUP) {
        for (int i = 0; i < RESTART_HELD_MAX; ++i) {
            if (!restart.keys[i] || restart.keys[i] != event->key.keysym.scancode) continue;
            const Uint64 now = SDL_GetTicks64();
            if (event->type == SDL_KEYDOWN && restart.up[i] && now - restart.up[i] >= RESTART_UP_MS) { restart.keys[i] = SDL_SCANCODE_UNKNOWN; continue; }   /* a new press */
            ours = true;
            restart.up[i] = event->type == SDL_KEYUP ? now : 0;
        }
    } else if (player >= 0 && (event->type == SDL_CONTROLLERBUTTONDOWN || event->type == SDL_CONTROLLERBUTTONUP)) {
        const unsigned bit = 1u << event->cbutton.button;
        ours = (restart.pads[player] & bit) != 0;
        if (event->type == SDL_CONTROLLERBUTTONUP) restart.pads[player] &= ~bit;
    } else if (player >= 0 && event->type == SDL_CONTROLLERAXISMOTION) {
        const unsigned bit = rrhk_trigger_bit(event->caxis.axis);
        ours = (restart.pads[player] & bit) != 0;
        if (ours && !rrhk_trigger_step(true, event->caxis.value)) restart.pads[player] &= ~bit;
    }
    if (ours) restart_hide();
    if (!restart_holds()) restart.opened = 0;
    return ours;
}

/* The run ends, its window and its pads still there: the last keys and buttons are let go here, one second at most; what is held longer is
 * told to the new run. The window closed meanwhile: the player leaves, nothing starts again. */
static void restart_let_go(RrhkRun *r) {
    if (rrhk_session_on || !(restart.asked || resume_restart_pending)) return;
    restart_forget_held();
    if (r->test_frames) return;
    const Uint64 until = SDL_GetTicks64() + RESTART_LET_GO_MS;
    int count = 0, n = 0;
    Uint64 up = 0;
    const Uint8 *keys = SDL_GetKeyboardState(&count);
    for (;;) {
        SDL_PumpEvents();
        if (restart.asked && SDL_HasEvent(SDL_QUIT)) {
            fprintf(stderr, "[host] closed while it was starting again: it does not\n");
            restart.asked = false;
#ifdef _WIN32
            restart_forget_process(true);
#endif
            return;
        }
        bool down = SDL_GetGlobalMouseState(NULL, NULL) != 0;
        /* a trigger as the game takes it, past its press step: one that rests a little open is not held */
        for (int p = 0; p < RRHK_MAX_PLAYERS && !down; ++p) down = rrhk_pad_down(p, false) != 0;
        for (int i = 0; i < count && !down; ++i) down = keys[i] != 0;
        const Uint64 now = SDL_GetTicks64();
        if (down) up = 0;
        else if (!up) up = now;
        if (up && now - up >= RESTART_UP_MS) return;
        if (now >= until) break;
        SDL_Delay(4);
    }
    for (int p = 0; p < RRHK_MAX_PLAYERS; ++p) restart.pads[p] = rrhk_pad_down(p, false);
    for (int i = 0; i < count && n < RESTART_HELD_MAX; ++i) if (keys[i]) restart.keys[n++] = (SDL_Scancode)i;
}

/* Then, the window still there: what the new run must know, and on Windows its leave to come to the front. */
static void restart_prepare(void) {
    if (!restart.asked) return;
    char held[96];
    size_t n = 0;
    for (int p = 0; p < RRHK_MAX_PLAYERS; ++p) n += (size_t)snprintf(held + n, sizeof held - n, p ? " %u" : "%u", restart.pads[p]);
    for (int i = 0; i < RESTART_HELD_MAX && restart.keys[i] && n < sizeof held; ++i)
        n += (size_t)snprintf(held + n, sizeof held - n, " %d", (int)restart.keys[i]);
    if (!restart_holds()) held[0] = 0;
#ifdef _WIN32
    if (restart.held) memcpy(restart.held, held, sizeof held);
    if (!AllowSetForegroundWindow(restart.id))
        fprintf(stderr, "[host] the foreground was not handed to the new run (error %lu)\n", (unsigned long)GetLastError());
#else
    restart_place();
    rrhk_environment(RESTART_HELD_ENV, held);
#endif
}

#if defined(__linux__) && !RESTART_BY_APP
/* The files this process still holds open, their locks with them, are closed by the exec. */
static void restart_close_on_exec(void) {
    DIR *open_files = opendir("/proc/self/fd");
    for (struct dirent *entry; open_files && (entry = readdir(open_files)) != NULL;) {
        const int fd = atoi(entry->d_name);
        if (fd > 2) fcntl(fd, F_SETFD, FD_CLOEXEC);
    }
    if (open_files) closedir(open_files);
}
/* The command line of this process, its strings one after the other; NULL when it cannot be read. `*size`: its bytes. */
static char *restart_command_line(size_t *size) {
    FILE *f = fopen("/proc/self/cmdline", "rb");
    size_t room = 4096, n = 0, got;
    char *text = f ? (char *)malloc(room + 1) : NULL;
    while (text && (got = fread(text + n, 1, room - n, f)) > 0) {
        n += got;
        if (n < room) continue;
        char *more = (char *)realloc(text, (room *= 2) + 1);
        if (!more) free(text);
        text = more;
    }
    if (f) fclose(f);
    if (text) text[n] = 0;
    *size = n;
    return text;
}
static void restart_exec(void) {
    size_t size = 0, count = 0;
    char *text = restart_command_line(&size);
    if (!text || !size) { free(text); return; }
    for (size_t i = 0; i < size; ++i) count += !text[i];
    char **arguments = (char **)calloc(count + 3, sizeof *arguments);
    if (!arguments) { free(text); return; }
    size_t n = 0;
    for (size_t at = 0; at < size && n <= count; at += strlen(text + at) + 1) arguments[n++] = text + at;
    if (restart.argument[0]) { arguments[1] = restart.argument; arguments[2] = NULL; }
    restart_close_on_exec();
    fflush(NULL);
    execv("/proc/self/exe", arguments);    /* this very program, even when another was put in its place since */
    free(arguments); free(text);
}
#endif

bool rrhk_start_again_now(void) {
    if (!restart.asked) return true;
    restart.asked = false;
#if RESTART_BY_APP
    rrhk_environment("RR_ANDROID_AGAIN", restart.argument[0] ? restart.argument : "=");       /* "=": as it was started */
    return true;
#elif defined(_WIN32)
    bool ended = false;
    const bool runs = restart.process && restart_at_gate(3 * RESTART_START_MS, &ended) && SetEvent(restart.go);
    restart_forget_process(!runs);
    if (runs) return true;
    fprintf(stderr, "[host] the game cannot start again: the new run did not begin\n");
#elif defined(__linux__)
    restart_exec();
    fprintf(stderr, "[host] the game cannot start again: %s\n", strerror(errno));
#endif
#if !RESTART_BY_APP
    if (!restart.quiet) SDL_ShowSimpleMessageBox(SDL_MESSAGEBOX_ERROR, run.caption, rr_tr("The game could not restart"), NULL);
    return false;
#endif
}
