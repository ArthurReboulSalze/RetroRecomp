/* A game that starts itself again (docs/HOST_KIT.md D71, Arthur, 26 December 2026: after a restart the window did not always come back in
 * front). Included in rrhk_main.c after rrhk_resume.inc, so that no machine's build list changes.
 *
 * Most machines restart inside their process and keep their window. Two others open a new one:
 *   - a machine whose session is one per process (the Amiga, the Atari ST, the Nintendo 64, a Neo Geo changing mode) asks with
 *     rrhk_start_again and ends its loop as on Quit; its main calls rrhk_start_again_now once every file is written;
 *   - a guest that owns the loop (the Master System, the Game Gear) closes the kit and opens it again (rrhk_stop).
 * Both come back in front, on the same screen, at the same place and size, in the same display mode.
 *
 * Windows lets a program come to the front only when the one in front started it or gives it leave, and takes that leave back at the
 * player's next input elsewhere. So the key or button that chose Restart is let go first, while our window still has it (one second at
 * most); the new process is then made while that window is still there, suspended, and given leave; our window closes, the machine writes
 * its files, and only then does the new process run: no second window or sound, and it reads what was written. Until it runs it belongs
 * to a job that ends it with this process: a game that stops on the way leaves nothing behind.
 * On Linux the program is replaced in place (exec) after the files are written: the same process, so whoever started the game (a bundle,
 * Steam, a terminal) still follows it. Its window is raised as a bundle's is; a desktop that prevents focus stealing may keep it behind,
 * and under Wayland the desktop alone chooses its place.
 *
 * Never in a match: the session is this process's own. */
#ifdef __linux__
#include <dirent.h>
#include <errno.h>
#endif

#define RESTART_ENV "RETRO_RECOMP_STARTED_AGAIN"
#define RESTART_LET_GO_MS 1000

static struct {
    bool asked;                /* this run ends to start again */
    bool raise;                /* this window follows one of the same game: to the front, once */
    char argument[24];         /* the only argument of the new run; empty: the same command line */
#ifdef _WIN32
    HANDLE thread, job;        /* the new process, made and not running yet */
#endif
} restart;

void rrhk_environment(const char *name, const char *value) {
#ifdef _WIN32
    _putenv_s(name, value);                /* "" removes it, there and in what a new process gets */
#else
    if (value[0]) setenv(name, value, 1); else unsetenv(name);
#endif
}

bool rrhk_start_again(const char *argument) {
    if (rrhk_session_active()) return false;
    restart.asked = true;
    snprintf(restart.argument, sizeof restart.argument, "%s", argument ? argument : "");
    rrhk_resume_fresh_child();             /* D38: the new run begins fresh, and this stop saves no last session */
    return true;
}

/* At the opening, once the settings are read: where the run before this one left its window, and its display mode. For this run only. */
static void restart_read(void) {
    const char *said = getenv(RESTART_ENV);
    SDL_Rect window;
    SDL_Point centre;
    int mode = 0, maximized = 0;
    restart.raise = saved_here;            /* the kit opens again in this process */
    if (!said || !said[0]) return;
    const bool whole = sscanf(said, "%d %d %d %d %d %d %d %d", &window.x, &window.y, &window.w, &window.h, &centre.x, &centre.y, &mode,
                              &maximized) == 8;
    rrhk_environment(RESTART_ENV, "");
    if (!whole || window.w < 0 || window.h < 0 || mode < 0 || mode >= RR_DISPLAY_MODES) return;
    saved_window = window; saved_centre = centre; saved_here = restart.raise = true; saved_maximized = maximized != 0;
    rrhk.fullscreen = mode;
    if (mode) rrhk.fullscreen_last = mode;
}

/* The window is shown: to the front, once. A hidden-window test run never asks, nor a match, whose seats are not at their Restart key. */
static void restart_raise(RrhkRun *r) {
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

/* The run ends, its window still there: the last keys and buttons go to it, then the new process is made. */
static void restart_prepare(RrhkRun *r) {
    if (rrhk_session_on || !(restart.asked || resume_restart_pending)) return;
    if (!r->test_frames) {
        const Uint64 until = SDL_GetTicks64() + RESTART_LET_GO_MS;
        for (bool down = true; down && SDL_GetTicks64() < until;) {
            int count = 0;
            SDL_PumpEvents();
            const Uint8 *keys = SDL_GetKeyboardState(&count);
            down = SDL_GetGlobalMouseState(NULL, NULL) != 0;
            for (int i = 0; i < count && !down; ++i) down = keys[i] != 0;
            if (down) SDL_Delay(4);
        }
    }
    if (!restart.asked) return;
    char place[128];
    snprintf(place, sizeof place, "%d %d %d %d %d %d %d %d", saved_window.x, saved_window.y, saved_window.w, saved_window.h,
             saved_centre.x, saved_centre.y, rrhk.fullscreen, saved_maximized);
    rrhk_environment(RESTART_ENV, place);
#ifdef _WIN32
    static wchar_t self[32768], line[32768];           /* not on the stack (a game's thread may have a small one) */
    wchar_t argument[24];
    const DWORD length = GetModuleFileNameW(NULL, self, 32768);
    bool ready = length && length < 32768;
    if (ready && restart.argument[0])
        ready = rr_from_utf8(restart.argument, argument, 24) && !rr_wide_copy(line, 32768, L"\"") && !rr_wide_append(line, 32768, self) &&
                !rr_wide_append(line, 32768, L"\" ") && !rr_wide_append(line, 32768, argument);
    else if (ready) ready = !rr_wide_copy(line, 32768, GetCommandLineW());
    STARTUPINFOW si = {.cb = sizeof si};
    PROCESS_INFORMATION pi;
    if (!ready || !CreateProcessW(self, line, NULL, NULL, FALSE, CREATE_SUSPENDED, NULL, NULL, &si, &pi)) {
        fprintf(stderr, "[host] the game cannot start again (error %lu)\n", (unsigned long)GetLastError());
        return;
    }
    JOBOBJECT_EXTENDED_LIMIT_INFORMATION limit = {.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE};
    restart.job = CreateJobObjectW(NULL, NULL);
    if (restart.job) {
        SetInformationJobObject(restart.job, JobObjectExtendedLimitInformation, &limit, sizeof limit);
        AssignProcessToJobObject(restart.job, pi.hProcess);
    }
    if (!r->test_frames && !AllowSetForegroundWindow(pi.dwProcessId))
        fprintf(stderr, "[host] the foreground was not handed to the new run (error %lu)\n", (unsigned long)GetLastError());
    restart.thread = pi.hThread;
    CloseHandle(pi.hProcess);
#endif
}

#ifdef __linux__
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
#ifdef _WIN32
    if (!restart.thread) return false;
    JOBOBJECT_EXTENDED_LIMIT_INFORMATION none = {0};
    const bool kept = !restart.job || SetInformationJobObject(restart.job, JobObjectExtendedLimitInformation, &none, sizeof none);
    const bool runs = kept && ResumeThread(restart.thread) != (DWORD)-1;
    CloseHandle(restart.thread); restart.thread = NULL;
    if (runs && restart.job) { CloseHandle(restart.job); restart.job = NULL; }
    return runs;
#else
#ifdef __linux__
    restart_exec();
    fprintf(stderr, "[host] the game cannot start again: %s\n", strerror(errno));
#endif
    return false;
#endif
}
