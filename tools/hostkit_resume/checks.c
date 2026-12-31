/* « Resume last session » (docs/HOST_KIT.md D38) through the host kit's real loop, ROM-free: tools/hostkit_resume_selftest.py
 * compiles the kit's shell around the fake machines below and runs this file once, under SDL's dummy video and audio drivers.
 *
 * The machine's whole state is a frame counter; its state file is "RRSTATE1 <counter>". Each scenario calls rrhk_main, which
 * stops at the frame RETRORECOMP_HOST_RESUME_QUIT names, as a player's Esc then Yes does. Checked:
 *   1. the row is offered, off by default, and a stop with the row off writes nothing;
 *   2. the row turned on: a stop writes .last (through .last.tmp, never left behind), the F8 file untouched;
 *   3. the next start loads it after its first frames (the counter goes on from the saved one), and writes it again at its stop;
 *   4. a .last that does not load is set aside as .last.old, the game goes on from its own start, a new .last at its stop;
 *   5. a machine that refuses the resume (resume_allowed: the X68000's disk guard) is not loaded, its file set aside;
 *   6. never offered: a hidden-window test run, a test process (RETRO_RECOMP_TESTING), RETRORECOMP_NO_RESUME, a machine that
 *      does not opt in, an unattended run, a machine without a state path; none of them reads or writes .last;
 *   7. a build without states (RrhkMachine.no_states): F8 and F9 say its own notice, its state_file is never called; and a second
 *      close request while a session is being saved does not cut the save;
 *   8. a machine that never reaches a boundary when closing: the stop comes after the 2 s bound, nothing written, no hang;
 *   9. a Neo Geo mode restart (rrhk_resume_skip): no save;
 *  10. a last session is consumed by its load: a session that ends without its own save (a crash) leaves nothing to resume, so
 *      the saves it wrote are never rolled back; a start with the row off removes a waiting one (Fable's review B1);
 *  11. a restart starts fresh and saves nothing: the kit's own reopen (rrhk_stop, the Master System's reset) and a process that
 *      starts itself again (rrhk_resume_fresh_child, RETRORECOMP_RESUME_FRESH for that process only) (review B2);
 *  12. an F8 file a 1.12.1 game left aside when it was killed (rrhk_hold_recover): given back, or no file when there was none (never a
 *      phantom quick state), and a hold that cannot be given back stays;
 *  13. a rename that fails at the close (.last is a folder): nothing saved, nothing left, the game closes;
 *  14. a close before the machine reached a boundary to load the waiting session: no save, the session kept;
 *  15. a machine that names its state file only once its game runs (the Game Boy): F8 writes that file in a run that never resumes
 *      too; one that never names it is refused with the usual notice, and nothing is written in the current folder;
 *  16. a run that never resumes keeps a waiting last session, which loads at the next start; when the game wrote its save in such a
 *      run, that session is set aside and the newer save kept (the first such run's mark stands, whatever the number of runs);
 *      a mark that cannot be opened sets it aside too.
 *  17. a run whose save another program held at its start (rrhk_save_held) writes no last session: it has none of the player's saves, and the next
 *      start would put it over the file; after a run that resumed one, which brought them, the close writes it, unless the machine's states hold
 *      a part of the saves only or it gives no image of them;
 *  18. that session never replaces a save written meanwhile: it goes with the mark of the save it resumed, compared at the next start. Without a mark
 *      to give (the session resumed held no save), none is written; a held run that leaves a last session waiting marks it too,
 *      and that session is set aside whether or not the machine gives an image of its save;
 *  19. a close that comes before the first frame, where a machine says that its save is held, writes no last session,
 *  20. a machine that keeps one save file (RrhkMachine.save_notice) says what became of it, and the kit alone does the rest: the same rules, one notice,
 *      said after a last session's own, and none for a run whose save is free.
 *  21. a machine that says what its saves are in one number (RrhkMachine.resume_save): its session goes with that mark, a newer save written by anyone, with or
 *      without a run that never resumes in between, sets it aside with its date, the player is told, and none set aside before is replaced;
 *  22. a waiting session that another program has open can be neither moved nor removed: it is not loaded over the newer save, in this run nor in a later one,
 *      and it is set aside once it is free (Windows, where a file that is open can be locked so);
 *  23. a save that cannot be read at the start says nothing of a newer one: the session and its mark wait, nothing is loaded, and the next start compares;
 *  24. the five most recent sessions set aside stay, whatever else is in the folder;
 *  25. a session set aside only because nothing could be compared (the empty mark) is not said to be older than a save.
 * No ROM, no visible window, no sound device. Original RetroRecomp code: MIT. */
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
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#else
#include <glob.h>
#include <sys/stat.h>
#include <unistd.h>
#endif

static int failures, checks;
#define CHECK(condition) do { ++checks; if (!(condition)) { fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #condition); ++failures; } } while (0)

int rr_feedback_toggle(void) { return 0; }
const char *rr_feedback_label(void) { return "F12 Record fallback hints: OFF"; }
int rr_feedback_pending(void) { return 0; }
void rr_feedback_finish(void) {}
#ifndef _WIN32
const void *rr_resource(unsigned id, size_t *size) { (void)id; *size = 0; return NULL; }
#endif

/* ---- the fake machine ---- */
enum { A_UP, A_DOWN, A_LEFT, A_RIGHT, A_START, ACTIONS };
#define NO_PAD ((SDL_GameControllerButton)SDL_CONTROLLER_BUTTON_INVALID)
#define ROW(name, key, bit, group, k1, b1) {name, key, bit, group, 0, {k1, SDL_SCANCODE_UNKNOWN}, {b1, NO_PAD}}
static const RrhkAction actions[ACTIONS] = {
    ROW("Up", L"Up", 1, RRHK_DIR, SDL_SCANCODE_UP, SDL_CONTROLLER_BUTTON_DPAD_UP),
    ROW("Down", L"Down", 2, RRHK_DIR, SDL_SCANCODE_DOWN, SDL_CONTROLLER_BUTTON_DPAD_DOWN),
    ROW("Left", L"Left", 4, RRHK_DIR, SDL_SCANCODE_LEFT, SDL_CONTROLLER_BUTTON_DPAD_LEFT),
    ROW("Right", L"Right", 8, RRHK_DIR, SDL_SCANCODE_RIGHT, SDL_CONTROLLER_BUTTON_DPAD_RIGHT),
    ROW("Start", L"Start", 16, RRHK_SYSTEM, SDL_SCANCODE_RETURN, SDL_CONTROLLER_BUTTON_START)};

#define W 64
#define H 48
static uint32_t picture[W * H];
static uint64_t counter;            /* the machine's whole state */
static uint64_t loaded_from;        /* the counter a load restored (0: none this run) */
static int loads, saves, frames;
static bool ready_when_closing = true, unattended_now, allow_resume = true;
static int busy_frames;              /* closing asked, the machine reaches no boundary for that many frames, a second close pushed meanwhile */
static bool row_seen_offered, row_seen_on;
static bool toggle_at_frame_1, skip_at_frame_1;
static int held_save;                /* another program holds the save at the start: 1, the states hold all of it, 2, a part */
static int named_at, press_at;       /* the frame the state file has its name from (0: at once, -1: never); the key pressed at that one */
static SDL_Scancode press_key = SDL_SCANCODE_F8;
static uint8_t battery[16];           /* the cartridge's save, kept from a run to the next as its file is */
static unsigned save_now, save_file, save_in_state;   /* 18: a save in memory, in its file, in the state written last (0: none) */
static bool close_at_once;            /* 19: the window's close box before the first frame */
static char notice_seen[128];         /* the kit's notice three frames after that key */
static unsigned notice_now;           /* 20: what became of the save file at the start (hostkit.h, RRHK_SAVE_*) */
static char start_notice[128];        /* the kit's notice at the tenth frame */
static unsigned fails_from, fails_to, fails_again, fails_told;       /* 20: the frames in which the last save could not be written, then from which on again (0: no more); the frames that say so (cleared after each) */
static int fails_paused;              /* 20: the player pauses for longer than the kit waits, in the middle of the first failure */
static int stop_after;               /* a run the kit does not stop (nothing offered): the machine ends it */
static int crash_at, restart_at, fresh_child_at;   /* the machine stops by itself (a crash), resets (rrhk_stop), restarts its process */

#ifdef _WIN32
static HANDLE release_at_frame_5;             /* 22: another program lets the waiting session go */
#endif
static const wchar_t *folder_at_frame_5;       /* 13: a file in a folder that takes the session's place */
static uint64_t saves_mark, mark_at_frame_1;   /* 21: the saves in one number; what the game saves at its first frame (0: nothing) */
static const wchar_t *const STATE = L"resume-test.rrstate";
static const wchar_t *const LAST = L"resume-test.rrstate.last";
static const wchar_t *const ASIDE = L"resume-test.rrstate.last.old";
static const wchar_t *const TMP = L"resume-test.rrstate.last.tmp";

static int players(void) { return 1; }
static void reset(void) { counter = 0; }
static void pause_machine(bool paused) { (void)paused; }
static const uint32_t *pixels(void) { return picture; }
static int width(void) { return W; }
static int height(void) { return H; }
static size_t audio(int16_t *pcm, size_t capacity) { (void)pcm; (void)capacity; return 0; }
static uint64_t zero(void) { return 0; }
static uint64_t input_frame(void) { return counter; }
static uint64_t digest(void) { return counter * 0x9e3779b97f4a7c15ull; }

/* The sessions a newer save set aside: resume-test.rrstate.last.<date>.old. The value of the first one, their number; `clear` removes them. */
static uint64_t file_value(const wchar_t *path);
static int past_count(uint64_t *value, bool clear) {
    int n = 0;
#ifdef _WIN32
    WIN32_FIND_DATAW found;
    HANDLE h = FindFirstFileW(L"resume-test.rrstate.last.2*.old", &found);
    if (h == INVALID_HANDLE_VALUE) return 0;
    do { if (!n++ && value) *value = file_value(found.cFileName); if (clear) rr_remove(found.cFileName); } while (FindNextFileW(h, &found));
    FindClose(h);
#else
    glob_t g;
    if (glob("resume-test.rrstate.last.2*.old", 0, NULL, &g) == 0) {
        for (size_t i = 0; i < g.gl_pathc; ++i) {
            wchar_t name[256];
            rr_from_utf8(g.gl_pathv[i], name, 256);
            if (!n++ && value) *value = file_value(name);
            if (clear) rr_remove(name); }
        globfree(&g); }
#endif
    return n;
}
/* One session was set aside for a newer save, and it is `value`; it is taken away. */
static bool past_is(uint64_t value) { uint64_t found = 0; return past_count(&found, true) == 1 && found == value; }

static bool write_state(const wchar_t *path, uint64_t value) {
    FILE *f = rr_fopen(path, L"wb");
    if (!f) return false;
    const bool ok = fprintf(f, "RRSTATE1 %llu", (unsigned long long)value) > 0;
    return fclose(f) == 0 && ok;
}
/* 0 done, 1 no file, 2 not a state of this machine. */
static int read_state(const wchar_t *path, uint64_t *value) {
    FILE *f = rr_fopen(path, L"rb");
    if (!f) return 1;
    unsigned long long v = 0;
    const int n = fscanf(f, "RRSTATE1 %llu", &v);
    fclose(f);
    if (n != 1) return 2;
    *value = v;
    return 0;
}

static bool state_path(wchar_t *path, size_t capacity) {
    if (named_at < 0 || frames < named_at) return false;
    return rr_wide_copy(path, capacity, STATE) == 0;
}
static bool state_ready(void) { return ready_when_closing && !busy_frames; }
static bool state_file(const wchar_t *path, bool load) {
    if (!load) { ++saves; save_in_state = save_now; return write_state(path, counter); }
    uint64_t value = 0;
    if (read_state(path, &value) != 0) return false;
    counter = loaded_from = value; ++loads;
    save_now = save_in_state;
    return true;
}
/* A file that is there and that nobody can open, then as it was. false: this account reads every file (root). */
static bool mark_shut(const wchar_t *path, bool shut) {
#ifdef _WIN32
    static HANDLE held = INVALID_HANDLE_VALUE;
    if (!shut) return CloseHandle(held) != 0;
    held = CreateFileW(path, GENERIC_READ, 0, NULL, OPEN_EXISTING, 0, NULL);
    return held != INVALID_HANDLE_VALUE;
#else
    char name[512];
    if (geteuid() == 0 || !rr_to_utf8(path, name, sizeof name)) return false;
    if (shut) return chmod(name, 0) == 0;
    return chmod(name, 0600) == 0 || !rr_exists(path);     /* the kit may have removed it: its folder allows that */
#endif
}
static size_t battery_save(void *out, size_t capacity) {
    if (out && capacity >= sizeof battery) memcpy(out, battery, sizeof battery);
    return sizeof battery;
}
static size_t one_save(void *out, size_t capacity) {
    if (!save_now) return 0;
    if (out && capacity >= sizeof save_now) memcpy(out, &save_now, sizeof save_now);
    return sizeof save_now;
}
static void frame_start(void *win, void *ren) {
    (void)win; (void)ren;
    if (!close_at_once) return;
    close_at_once = false;
    SDL_Event quit; SDL_zero(quit); quit.type = SDL_QUIT; SDL_PushEvent(&quit);
}
static bool saves_unread;
static bool resume_save(uint64_t *saves) { *saves = saves_mark; return !saves_unread; }
static size_t no_image(void *data, size_t size) { (void)data; (void)size; return 0; }       /* the Amiga's outside a match */
static bool resume_allowed(const wchar_t *last) { (void)last; return allow_resume; }
static bool unattended(void) { return unattended_now; }
static bool failing(void) { return fails_to && ((unsigned)frames >= fails_from && ((unsigned)frames < fails_to || (fails_again && (unsigned)frames >= fails_again))); }
static unsigned save_notice(void) {
    if (fails_paused && frames == 7) {       /* turns of the loop without a frame */
        static Uint64 until;
        if (!until) { until = SDL_GetTicks64() + 2 * RRHK_SAVE_FAILED_MS; rrhk_ui()->paused = 1; }
        if (SDL_GetTicks64() >= until) { until = 0; fails_paused = 0; rrhk_ui()->paused = 0; }
    }
    return failing() ? RRHK_SAVE_FAILED : notice_now;
}

static bool run_frame(uint16_t p1, uint16_t p2) {
    (void)p1; (void)p2;
    ++counter; ++frames;
    if (stop_after && frames >= stop_after) return false;
    if (crash_at && frames >= crash_at) return false;                       /* the run ends with no save, as a crash does */
    if (restart_at && frames == restart_at) rrhk_stop();                     /* the Master System's reset: the kit reopens */
    if (fresh_child_at && frames == fresh_child_at) { rrhk_resume_fresh_child(); return false; }   /* the Amiga's restart */
    if (frames == 1 && toggle_at_frame_1) rrhk_toggle_resume();
    if (frames == 5 && folder_at_frame_5) { rr_mkdir(LAST); write_state(folder_at_frame_5, 1); }
    if (frames == 1 && mark_at_frame_1) saves_mark = mark_at_frame_1;
#ifdef _WIN32
    if (frames == 5 && release_at_frame_5) { CloseHandle(release_at_frame_5); release_at_frame_5 = NULL; }
#endif
    if (frames == 1 && skip_at_frame_1) rrhk_resume_skip();
    if (held_save) rrhk_save_held(held_save == 1);      /* at every frame, as the adapters do */
    if (press_at && frames == press_at) {
        SDL_Event key; SDL_zero(key);
        key.type = SDL_KEYDOWN; key.key.state = SDL_PRESSED; key.key.keysym.scancode = press_key; key.key.keysym.sym = SDL_GetKeyFromScancode(press_key);
        SDL_PushEvent(&key);
        key.type = SDL_KEYUP; key.key.state = SDL_RELEASED; SDL_PushEvent(&key);
    }
    if (press_at && frames == press_at + 3) snprintf(notice_seen, sizeof notice_seen, "%s", rrhk_ui()->status);
    if (fails_to) SDL_Delay(10);             /* the kit counts the time of play */
    if (fails_to && !strcmp(rrhk_ui()->status, "Save not updated")) { ++fails_told; rrhk_ui()->status[0] = 0; }
    if (frames == 10) snprintf(start_notice, sizeof start_notice, "%s", rrhk_ui()->status);
    if (rrhk_resume_offered()) row_seen_offered = true;
    if (rrhk_resume_on()) row_seen_on = true;
    if (busy_frames && !--busy_frames) {
        SDL_Event quit; SDL_zero(quit); quit.type = SDL_QUIT; SDL_PushEvent(&quit);   /* the close box again, while saving */
    }
    return true;
}

static RrhkMachine machine = {
    .ini_section = L"TestResume", .console_name = "Test resume", .table_players = 1, .players = players,
    .actions = actions, .action_count = ACTIONS, .up = A_UP, .down = A_DOWN, .left = A_LEFT, .right = A_RIGHT, .start = A_START,
    .max_width = W, .max_height = H, .frame_seconds = 1.0 / 60.0,
    .reset = reset, .run_frame = run_frame, .pause = pause_machine, .pixels = pixels,
    .visible_width = width, .visible_height = height, .raster_height = height, .display_width = width,
    .audio = audio, .interpreted = zero, .audio_interpreted = zero, .input_frame = input_frame, .digest = digest,
    .state_path = state_path, .state_ready = state_ready, .state_file = state_file, .resume = true};
static const RrhkMachine *current = &machine;
const RrhkMachine *rrhk_adapter(void) { return current; }

static void remove_folder(const wchar_t *path) {
#ifdef _WIN32
    RemoveDirectoryW(path);
#else
    char utf8[1024];
    if (rr_to_utf8(path, utf8, sizeof utf8)) rmdir(utf8);
#endif
}

static void set_env(const char *name, const char *value) {
#ifdef _WIN32
    _putenv_s(name, value);
#else
    if (value[0]) setenv(name, value, 1); else unsetenv(name);
#endif
}

static void fresh_run(void) {
    counter = 0; loaded_from = 0; loads = saves = frames = 0;
    row_seen_offered = row_seen_on = false; toggle_at_frame_1 = skip_at_frame_1 = false;
}
static int run(const RrhkMachine *m, const char *quit_at) {
    fresh_run();
    current = m;
    set_env("RETRORECOMP_HOST_RESUME_QUIT", quit_at);
    return rrhk_main(m, "Resume", 1);
}
/* 18: a run of a machine that reads its save at the start (nothing when it is held) and writes it at the end (never when it was held). */
static void run_with_save(bool held, const char *quit_at) {
    save_now = held ? 0 : save_file;
    held_save = held;
    CHECK(run(&machine, quit_at) == 0);
    if (!held) save_file = save_now;
    held_save = 0;
}
/* A state's value as the file holds it: the machine's own text, or that text packed by the kit (« RRZS », rrhk_pack.inc). */
static uint64_t file_value(const wchar_t *path) {
    uint8_t head[12];
    FILE *f = rr_fopen(path, L"rb");
    const bool packed = f && fread(head, 1, sizeof head, f) == sizeof head && !memcmp(head, "RRZS", 4);
    if (f) fclose(f);
    uint64_t v = 0;
    if (!packed) return read_state(path, &v) == 0 ? v : (uint64_t)-1;
    const size_t size = (size_t)head[8] | (size_t)head[9] << 8 | (size_t)head[10] << 16 | (size_t)head[11] << 24;
    char text[64] = {0};
    unsigned long long value = 0;
    if (size >= sizeof text || !rrhk_unpack_file(path, sizeof head, text, size) || sscanf(text, "RRSTATE1 %llu", &value) != 1) return (uint64_t)-1;
    return value;
}

int main(int argc, char **argv) {
    (void)argc; (void)argv;
    SDL_SetMainReady();
    rr_remove(STATE); rr_remove(LAST); rr_remove(ASIDE); rr_remove(TMP);

    fprintf(stderr, "== scenario 1\n"); fflush(stderr);
    /* 1. Offered, off by default: a stop writes nothing. */
    CHECK(run(&machine, "30") == 0);
    CHECK(row_seen_offered && !row_seen_on);
    CHECK(!rr_exists(LAST) && saves == 0 && frames >= 30);

    fprintf(stderr, "== scenario 2\n"); fflush(stderr);
    /* 2. Turned on (the F2 row): the stop writes .last at the counter it stopped at; nothing else is left. */
    CHECK(write_state(STATE, 777));                     /* the player's F8 file: never touched */
    toggle_at_frame_1 = false;
    fresh_run(); toggle_at_frame_1 = true; current = &machine;
    set_env("RETRORECOMP_HOST_RESUME_QUIT", "40");
    CHECK(rrhk_main(&machine, "Resume", 1) == 0);
    CHECK(row_seen_on);
    const uint64_t saved = file_value(LAST);
    CHECK(rr_exists(LAST) && !rr_exists(TMP) && saves == 1);
    CHECK(saved != (uint64_t)-1 && saved >= 40 && saved == counter);
    CHECK(file_value(STATE) == 777);

    fprintf(stderr, "== scenario 3\n"); fflush(stderr);
    /* 3. The next start loads it after its first frames, goes on, and writes it again when it stops. */
    CHECK(run(&machine, "50") == 0);
    CHECK(loads == 1 && loaded_from == saved);
    CHECK(file_value(LAST) == counter && counter >= saved + 40);
    CHECK(file_value(STATE) == 777);

    fprintf(stderr, "== scenario 4\n"); fflush(stderr);
    /* 4. A .last that does not load: set aside, the game from its start, a new .last at its stop. */
    {   FILE *f = rr_fopen(LAST, L"wb"); if (f) { fputs("another build's state", f); fclose(f); } }
    CHECK(run(&machine, "20") == 0);
    CHECK(loads == 0 && rr_exists(ASIDE));
    CHECK(file_value(LAST) == counter && counter >= 20 && counter < saved);

    fprintf(stderr, "== scenario 5\n"); fflush(stderr);
    /* 5. The machine refuses the resume (the X68000's disks changed): not loaded, set aside. */
    rr_remove(ASIDE);
    const uint64_t before = file_value(LAST);
    machine.resume_allowed = resume_allowed; allow_resume = false;
    CHECK(run(&machine, "25") == 0);
    CHECK(loads == 0 && file_value(ASIDE) == before);
    allow_resume = true;
    CHECK(run(&machine, "25") == 0);                    /* allowed again: the .last the last stop wrote loads */
    CHECK(loads == 1);
    machine.resume_allowed = NULL;

    fprintf(stderr, "== scenario 6\n"); fflush(stderr);
    /* 6. Never offered, never touching .last (the machine ends these runs). */
    const uint64_t kept = file_value(LAST);
    stop_after = 15;
    set_env("RETRORECOMP_HOST_TEST_FRAMES", "15");
    CHECK(run(&machine, "") == 0);
    CHECK(!row_seen_offered && loads == 0 && file_value(LAST) == kept);
    set_env("RETRORECOMP_HOST_TEST_FRAMES", "");
    set_env("RETRO_RECOMP_TESTING", "1");
    CHECK(run(&machine, "15") == 0);
    CHECK(!row_seen_offered && loads == 0 && file_value(LAST) == kept);
    set_env("RETRO_RECOMP_TESTING", "");
    set_env("RETRORECOMP_NO_RESUME", "1");
    CHECK(run(&machine, "15") == 0);
    CHECK(!row_seen_offered && loads == 0 && file_value(LAST) == kept);
    set_env("RETRORECOMP_NO_RESUME", "");
    machine.resume = false;
    CHECK(run(&machine, "15") == 0);
    CHECK(!row_seen_offered && loads == 0 && file_value(LAST) == kept);
    machine.resume = true;
    machine.unattended = unattended; unattended_now = true;
    CHECK(run(&machine, "15") == 0);
    CHECK(!row_seen_offered && loads == 0 && file_value(LAST) == kept);
    machine.unattended = NULL; unattended_now = false;
    {   RrhkMachine pathless = machine; pathless.state_path = NULL;
        CHECK(run(&pathless, "15") == 0);
        CHECK(!row_seen_offered && loads == 0 && file_value(LAST) == kept); }
    stop_after = 0;

    fprintf(stderr, "== scenario 7\n"); fflush(stderr);
    /* 7. A build without states: never asked, whatever the key, its own notice; then a second close while a session is saved. */
    {   RrhkMachine stateless = machine;
        stateless.no_states = true; stateless.resume = false;
        stateless.save_failed_en = "No states in this build"; stateless.save_failed_fr = "Pas d'etats";
        CHECK(file_value(STATE) == 777);
        stop_after = 15; press_at = 5;
        CHECK(run(&stateless, "") == 0 && saves == 0 && !strcmp(notice_seen, "No states in this build"));
        press_key = SDL_SCANCODE_F9; notice_seen[0] = 0;
        CHECK(run(&stateless, "") == 0 && loads == 0 && !strcmp(notice_seen, "No states in this build"));
        CHECK(file_value(STATE) == 777);
        press_key = SDL_SCANCODE_F8; stop_after = 0; press_at = 0;
        rr_remove(LAST);
        busy_frames = 35;                                 /* asked to stop at frame 30: five frames saving, the close box again */
        CHECK(run(&machine, "30") == 0 && saves == 1 && file_value(LAST) == counter && counter >= 35); }

    fprintf(stderr, "== scenario 8\n"); fflush(stderr);
    /* 8. No boundary while closing: the stop after the bound, nothing written, no hang. */
    {   rr_remove(LAST);                                 /* nothing waits: the stop asks for a save */
        ready_when_closing = false;
        const Uint64 started = SDL_GetTicks64();
        CHECK(run(&machine, "200") == 0);
        const Uint64 took = SDL_GetTicks64() - started;
        ready_when_closing = true;
        CHECK(loads == 0 && !rr_exists(LAST) && !rr_exists(TMP) && saves == 0);
        CHECK(took >= 2000 && took < 200 * 1000 / 60 + 2000 + 3000); }    /* the bound held, then the stop; room for a busy PC */
    CHECK(run(&machine, "30") == 0 && rr_exists(LAST));   /* a .last again for 9 */

    fprintf(stderr, "== scenario 9\n"); fflush(stderr);
    /* 9. A Neo Geo restarting itself in its other mode: no save (the .last it loaded stays as it was). */
    {   const uint64_t last_before = file_value(LAST);
        fresh_run(); skip_at_frame_1 = true; current = &machine;
        set_env("RETRORECOMP_HOST_RESUME_QUIT", "30");
        CHECK(rrhk_main(&machine, "Resume", 1) == 0);
        CHECK(loads == 1 && !rr_exists(LAST) && last_before != (uint64_t)-1); }   /* consumed by its load, none written */


    fprintf(stderr, "== scenario 10\n"); fflush(stderr);
    /* 10. Consumed by its load: a crash after a resume leaves nothing; the row off removes a waiting one. */
    CHECK(run(&machine, "40") == 0 && rr_exists(LAST));               /* a session ended with its save */
    {   const uint64_t saved_value = file_value(LAST);
        fresh_run(); crash_at = 30; current = &machine;
        set_env("RETRORECOMP_HOST_RESUME_QUIT", "");
        CHECK(rrhk_main(&machine, "Resume", 1) == 0);
        crash_at = 0;
        CHECK(loads == 1 && loaded_from == saved_value && !rr_exists(LAST) && !rr_exists(TMP));   /* resumed, then a crash */
        CHECK(run(&machine, "20") == 0);
        CHECK(loads == 0); }                                            /* the next start: from the saves as they are */
    CHECK(rr_exists(LAST));                                             /* that start ended with its own save */
    fresh_run(); toggle_at_frame_1 = true; current = &machine;          /* turn the row off... */
    set_env("RETRORECOMP_HOST_RESUME_QUIT", "20");
    CHECK(rrhk_main(&machine, "Resume", 1) == 0);
    CHECK(loads == 1 && !rr_exists(LAST));                              /* (this start had it on: loaded, consumed; off: no save) */
    CHECK(run(&machine, "20") == 0 && !rr_exists(LAST) && loads == 0);  /* off: nothing written */
    CHECK(write_state(LAST, 4242));                                     /* a session left by another profile, the row off here */
    CHECK(run(&machine, "20") == 0 && loads == 0 && !rr_exists(LAST));  /* removed at the start */
    fresh_run(); toggle_at_frame_1 = true; current = &machine;          /* the row on again for what follows */
    CHECK(rrhk_main(&machine, "Resume", 1) == 0 && rr_exists(LAST));

    fprintf(stderr, "== scenario 11\n"); fflush(stderr);
    /* 11. A restart starts fresh and saves nothing. */
    {   fresh_run(); restart_at = 30; current = &machine;               /* the kit's own reopen (rrhk_stop) */
        set_env("RETRORECOMP_HOST_RESUME_QUIT", "");
        CHECK(rrhk_main(&machine, "Resume", 1) == 0);
        restart_at = 0;
        CHECK(loads == 1 && !rr_exists(LAST));                          /* resumed, then reset: nothing saved */
        CHECK(write_state(LAST, 5151));                                 /* even a .last on the disk is not resumed by the reopen */
        CHECK(run(&machine, "20") == 0 && loads == 0 && file_value(LAST) == counter);   /* fresh, then its own close */
        fresh_run(); fresh_child_at = 25; current = &machine;           /* a process that starts itself again */
        set_env("RETRORECOMP_HOST_RESUME_QUIT", "");
        CHECK(rrhk_main(&machine, "Resume", 1) == 0);
        fresh_child_at = 0;
        const char *fresh = getenv("RETRORECOMP_RESUME_FRESH");
        CHECK(fresh && !strcmp(fresh, "1") && loads == 1 && !rr_exists(LAST));
        CHECK(write_state(LAST, 6161));
        CHECK(run(&machine, "20") == 0 && loads == 0);                  /* the started process: fresh */
        fresh = getenv("RETRORECOMP_RESUME_FRESH");
        CHECK(!fresh || !*fresh);                                       /* for that process only */
        CHECK(file_value(LAST) == counter);
        CHECK(run(&machine, "20") == 0 && loads == 1); }                /* the one after resumes again */

    fprintf(stderr, "== scenario 12\n"); fflush(stderr);
    /* 12. An F8 file left aside by a 1.12.1 game killed around its last-session request. */
    {   static const wchar_t *const HOLD_Q = L"hold-test.state", *const HOLD_H = L"hold-test.state.hold";
        rr_remove(HOLD_Q); rr_remove(HOLD_H);
        CHECK(rrhk_hold_recover(HOLD_Q, HOLD_H) && !rr_exists(HOLD_Q));      /* nothing held: nothing done */
        CHECK(write_state(HOLD_Q, 808) && rrhk_hold_recover(HOLD_Q, HOLD_H) && file_value(HOLD_Q) == 808);
        CHECK(write_state(HOLD_H, 808) && write_state(HOLD_Q, 909));         /* the F8 state held, the session in its place */
        CHECK(rrhk_hold_recover(HOLD_Q, HOLD_H) && file_value(HOLD_Q) == 808 && !rr_exists(HOLD_H));
        rr_remove(HOLD_Q);
        {   FILE *marker = rr_fopen(HOLD_H, L"wb"); CHECK(marker && fclose(marker) == 0); }       /* there was no F8 state */
        CHECK(write_state(HOLD_Q, 911));
        CHECK(rrhk_hold_recover(HOLD_Q, HOLD_H) && !rr_exists(HOLD_Q) && !rr_exists(HOLD_H));     /* never a phantom one */
        CHECK(write_state(HOLD_H, 808) && rr_mkdir(HOLD_Q));                 /* (a folder in the F8 file's place, never replaced) */
        {   wchar_t inner[64]; swprintf(inner, 64, L"%ls" RR_SLASH_W L"x", HOLD_Q); write_state(inner, 1);
            CHECK(!rrhk_hold_recover(HOLD_Q, HOLD_H) && file_value(HOLD_H) == 808);
            rr_remove(inner); }
        remove_folder(HOLD_Q);
        CHECK(rrhk_hold_recover(HOLD_Q, HOLD_H) && file_value(HOLD_Q) == 808);
        rr_remove(HOLD_Q); rr_remove(HOLD_H); }

    fprintf(stderr, "== scenario 13\n"); fflush(stderr);
    /* 13. A rename that fails at the close: nothing saved, nothing left, the game closes. */
    {   rr_remove(LAST);
        wchar_t inner[128]; swprintf(inner, 128, L"%ls" RR_SLASH_W L"x", LAST);
        set_env("RETRORECOMP_RESUME_FRESH", "1");
        folder_at_frame_5 = inner;                                        /* while the game plays: only the close's rename meets it */
        CHECK(run(&machine, "20") == 0 && !rr_exists(TMP) && saves == 1 && rr_exists(inner));
        folder_at_frame_5 = NULL; rr_remove(L"resume-test.rrstate.last.save");
        rr_remove(inner); remove_folder(LAST);
        CHECK(!rr_exists(LAST)); }

    fprintf(stderr, "== scenario 14\n"); fflush(stderr);
    /* 14. A close before the machine reached a boundary to load the waiting session: no save, the session kept. */
    {   CHECK(write_state(LAST, 7373));
        busy_frames = 60;
        CHECK(run(&machine, "3") == 0);
        CHECK(loads == 0 && saves == 0 && file_value(LAST) == 7373);
        busy_frames = 0; }

    fprintf(stderr, "== scenario 15\n"); fflush(stderr);
    /* 15. The state file named late or never, in a run that never resumes (a test process). */
    {   static const wchar_t *const STRAY[] = {L".raw", L".tmp", L".last", L".shot"};
        for (int i = 0; i < 4; ++i) rr_remove(STRAY[i]);
        rr_remove(STATE);
        set_env("RETRO_RECOMP_TESTING", "1");
        stop_after = 15; press_at = 8; named_at = 3;
        CHECK(run(&machine, "") == 0);
        CHECK(!row_seen_offered && saves == 1 && file_value(STATE) == 8);     /* served before frame 9 */
        rr_remove(STATE);
        named_at = -1;
        CHECK(run(&machine, "") == 0);
        CHECK(saves == 0 && !rr_exists(STATE) && !strcmp(notice_seen, "Cannot save game state"));
        set_env("RETRO_RECOMP_TESTING", "");
        CHECK(run(&machine, "") == 0 && saves == 0 && !row_seen_offered);     /* the same in a player's run */
        for (int i = 0; i < 4; ++i) { CHECK(!rr_exists(STRAY[i])); rr_remove(STRAY[i]); }
        /* a player's run resumes from a file named late, and the restart that asked a fresh start is not forgotten meanwhile */
        stop_after = 0; press_at = 0; named_at = 3;
        rr_remove(LAST);
        CHECK(run(&machine, "20") == 0 && rr_exists(LAST));
        CHECK(run(&machine, "20") == 0 && loads == 1);
        set_env("RETRORECOMP_RESUME_FRESH", "1");
        CHECK(run(&machine, "20") == 0 && loads == 0);
        named_at = 0; }

    fprintf(stderr, "== scenario 16\n"); fflush(stderr);
    /* 16. A last session waiting through runs that never resume, the game's save written in one of them or not. */
    {   static const wchar_t *const MARK = L"resume-test.rrstate.last.save";
        machine.session_save = battery_save;
        for (int late = 0; late < 2; ++late) {                            /* the state file named at open, then late (the Game Boy) */
            named_at = late ? 3 : 0;
            rr_remove(LAST); rr_remove(ASIDE);
            CHECK(run(&machine, "20") == 0 && rr_exists(LAST) && !rr_exists(MARK));
            const uint64_t waiting = file_value(LAST);
            stop_after = 15;
            set_env("RETRO_RECOMP_TESTING", "1");
            CHECK(run(&machine, "") == 0 && file_value(LAST) == waiting && rr_exists(MARK));
            set_env("RETRO_RECOMP_TESTING", "");
            stop_after = 0;
            CHECK(run(&machine, "20") == 0 && loads == 1 && loaded_from == waiting && !rr_exists(MARK));    /* the save as it was */
            const uint64_t older = file_value(LAST);
            stop_after = 15;
            set_env("RETRORECOMP_NO_RESUME", "1");
            CHECK(run(&machine, "") == 0);
            battery[3] ^= 0x55;                                          /* that run wrote the save */
            CHECK(run(&machine, "") == 0 && file_value(LAST) == older);     /* another one: the first mark stands */
            set_env("RETRORECOMP_NO_RESUME", "");
            stop_after = 0;
            CHECK(run(&machine, "20") == 0 && loads == 0 && past_is(older) && !rr_exists(MARK) && !strcmp(start_notice, "Saved since the last session: new start"));
            CHECK(file_value(LAST) == counter);                          /* this session's own, at its close */
            battery[3] ^= 0x55;                                          /* a player's own runs compare nothing: their saves move */
            CHECK(run(&machine, "20") == 0 && loads == 1);
            stop_after = 15;                                             /* a mark that is there and cannot be read: the safe way */
            set_env("RETRORECOMP_NO_RESUME", "1");
            CHECK(run(&machine, "") == 0 && rr_exists(MARK));
            set_env("RETRORECOMP_NO_RESUME", "");
            stop_after = 0;
            const uint64_t unread = file_value(LAST);
            if (mark_shut(MARK, true)) {
                CHECK(run(&machine, "20") == 0 && loads == 0 && past_is(unread));
                mark_shut(MARK, false); }
            else printf("  (root reads every file: the unreadable mark is not checked)\n");
            rr_remove(MARK); }
        machine.session_save = NULL; named_at = 0; rr_remove(MARK); }

    fprintf(stderr, "== scenario 17\n"); fflush(stderr);
    /* 17. The save held by another program when the run starts. */
    {   rr_remove(LAST); rr_remove(ASIDE);
        machine.session_save = battery_save;
        held_save = 1;
        CHECK(run(&machine, "20") == 0 && row_seen_on && loads == 0 && saves == 0 && !rr_exists(LAST) && !rr_exists(TMP));   /* nothing to put over it */
        held_save = 0;
        CHECK(run(&machine, "20") == 0 && loads == 0 && rr_exists(LAST));     /* the next start is a fresh one, on the file */
        held_save = 1;
        CHECK(run(&machine, "20") == 0 && loads == 1 && file_value(LAST) == counter);      /* resumed: the saves came with it */
        CHECK(run(&machine, "1") == 0 && loads == 0 && rr_exists(LAST));      /* closed before the load: the waiting one stays */
        CHECK(write_state(LAST, 1) && rr_exists(LAST));
        {   FILE *f = rr_fopen(LAST, L"wb"); if (f) { fputs("another build's state", f); fclose(f); } }
        CHECK(run(&machine, "20") == 0 && loads == 0 && past_count(NULL, true) == 1 && !rr_exists(LAST));     /* marked by the held run before: nothing was resumed */
        held_save = 0;
        CHECK(run(&machine, "20") == 0 && rr_exists(LAST));
        held_save = 2;
        CHECK(run(&machine, "20") == 0 && loads == 1 && saves == 0 && !rr_exists(LAST));   /* the other disks may be without theirs */
        held_save = 0;
        CHECK(run(&machine, "20") == 0 && rr_exists(LAST));
        machine.session_save = NULL; held_save = 1;
        CHECK(run(&machine, "20") == 0 && loads == 1 && saves == 0 && !rr_exists(LAST));   /* no image: nothing could tell a newer save */
        held_save = 0; }

    fprintf(stderr, "== scenario 18\n"); fflush(stderr);
    /* 18. The session of a run that resumed one while the save was held, and a save written before the next start. */
    {   static const wchar_t *const MARK = L"resume-test.rrstate.last.save";
        machine.session_save = one_save;
        for (int moved = 0; moved < 2; ++moved) {
            rr_remove(LAST); rr_remove(ASIDE); rr_remove(MARK);
            save_file = 1;
            run_with_save(false, "20");
            CHECK(rr_exists(LAST) && !rr_exists(MARK));
            run_with_save(true, "20");
            CHECK(loads == 1 && rr_exists(LAST) && rr_exists(MARK));
            const uint64_t waiting = file_value(LAST);
            if (moved) save_file = 2;                                    /* what the other program was bringing */
            run_with_save(false, "20");
            CHECK(save_file == (moved ? 2u : 1u) && !rr_exists(MARK));
            CHECK(moved ? loads == 0 && past_is(waiting) : loads == 1 && loaded_from == waiting && !past_count(NULL, false)); }
        run_with_save(true, "20");                                       /* two held runs in a row: the second cannot tell, its session goes aside */
        CHECK(loads == 1 && rr_exists(MARK));
        run_with_save(true, "20");
        CHECK(loads == 0 && past_count(NULL, true) == 1 && !rr_exists(LAST) && save_file == 2);
        rr_remove(LAST); rr_remove(ASIDE);                               /* closed before the game ever saved... */
        save_file = 0;
        run_with_save(false, "20");
        set_env("RETRORECOMP_NO_RESUME", "1");
        stop_after = 15;
        save_now = 0;
        CHECK(run(&machine, "") == 0 && rr_exists(MARK));
        save_file = 1;                                                   /* ... its first save, by a run that does not resume... */
        set_env("RETRORECOMP_NO_RESUME", "");
        stop_after = 0;
        run_with_save(true, "20");                                       /* ... then a held one, which reads « none » as the mark says */
        CHECK(loads == 1 && !rr_exists(LAST));
        run_with_save(false, "20");
        CHECK(save_file == 1 && loads == 0 && rr_exists(LAST));
        for (int closed = 0; closed < 2; ++closed) {                     /* a held run that leaves the session: no row, or closed before the load */
            if (!closed) { set_env("RETRORECOMP_NO_RESUME", "1"); stop_after = 15; }
            run_with_save(true, closed ? "1" : "");
            CHECK(loads == 0 && rr_exists(LAST) && rr_exists(MARK));
            set_env("RETRORECOMP_NO_RESUME", "");
            stop_after = 0;
            save_file = 5 + closed;
            run_with_save(false, "20");
            CHECK(save_file == 5u + closed && loads == 0 && past_count(NULL, true) == 1); }
        for (int kind = 0; kind < 5; ++kind) {                           /* the same where no image of the save tells anything: none is given, the */
            const bool closed = kind & 1;                                /* machine has none, or it names its state file late (and loads at once) */
            machine.session_save = kind < 2 ? no_image : kind < 4 ? NULL : one_save;
            rr_remove(LAST); rr_remove(ASIDE); rr_remove(MARK);
            save_file = 1;
            run_with_save(false, "20");
            CHECK(rr_exists(LAST) && !rr_exists(MARK));
            if (kind == 4) { machine.session_save = no_image; named_at = 3; }
            if (!closed) { set_env("RETRORECOMP_NO_RESUME", "1"); stop_after = 15; }
            run_with_save(true, closed ? "1" : "");
            CHECK(loads == 0 && rr_exists(LAST) && rr_exists(MARK));
            set_env("RETRORECOMP_NO_RESUME", "");
            stop_after = 0;
            save_file = 7;
            run_with_save(false, "20");
            CHECK(save_file == 7 && loads == 0 && past_count(NULL, true) == 1);
            named_at = 0; }
        machine.session_save = NULL; rr_remove(MARK); }

    fprintf(stderr, "== scenario 19\n"); fflush(stderr);
    /* 19. The close box before the first frame. */
    {   rr_remove(LAST);
        machine.frame_start = frame_start; close_at_once = true; held_save = 1;
        CHECK(run(&machine, "20") == 0 && frames <= 1 && saves == 0 && !rr_exists(LAST) && !rr_exists(TMP));
        machine.frame_start = NULL; held_save = 0; }

    fprintf(stderr, "== scenario 20\n"); fflush(stderr);
    /* 20. The same through the machine's table alone. */
    {   static const wchar_t *const MARK = L"resume-test.rrstate.last.save";
        rr_remove(LAST); rr_remove(ASIDE); rr_remove(MARK);
        machine.session_save = one_save; machine.save_notice = save_notice;
        save_file = save_now = 1;
        notice_now = RRHK_SAVE_IN_USE; save_now = 0;
        CHECK(run(&machine, "20") == 0 && row_seen_on && saves == 0 && !rr_exists(LAST) && !strcmp(start_notice, "Save file in use elsewhere: nothing is saved"));
        notice_now = 0;
        run_with_save(false, "20");
        CHECK(save_file == 1 && loads == 0 && rr_exists(LAST) && !rr_exists(MARK) && !strstr(start_notice, "Save "));
        notice_now = RRHK_SAVE_IN_USE; save_now = 0;                     /* resumed: the saves came with it, and the words follow « Last session resumed » */
        CHECK(run(&machine, "20") == 0 && loads == 1 && rr_exists(LAST) && rr_exists(MARK) && !strcmp(start_notice, "Save file in use elsewhere: nothing is saved"));
        notice_now = 0; save_file = 2;                                   /* ... and a save brought meanwhile wins */
        run_with_save(false, "20");
        CHECK(save_file == 2 && loads == 0 && past_count(NULL, true) == 1);
        rr_remove(LAST); rr_remove(ASIDE); rr_remove(MARK);
        notice_now = RRHK_SAVE_ASIDE;                                    /* set aside: told, the game started blank and saves, the session is kept as ever */
        run_with_save(false, "20");
        CHECK(rr_exists(LAST) && !strcmp(start_notice, "Save unreadable: set aside"));
        for (unsigned what = RRHK_SAVE_OFF; what <= RRHK_SAVE_LEFT; ++what) {
            if (what == RRHK_SAVE_IN_USE) continue;
            rr_remove(LAST); rr_remove(ASIDE); rr_remove(MARK);          /* left where it is: perhaps half of a newer save, still being copied, */
            notice_now = what; save_now = 0; save_file = 5;              /* which this run did not read and which is whole at the next start */
            CHECK(run(&machine, "20") == 0 && saves == 0 && !rr_exists(LAST));
            CHECK(what == RRHK_SAVE_OFF ? !strcmp(start_notice, "Save unreadable: saving is off") : !strstr(start_notice, "Save "));
            notice_now = 0;
            run_with_save(false, "20");
            CHECK(save_file == 5 && loads == 0); }
        rr_remove(LAST); rr_remove(ASIDE); rr_remove(MARK);              /* the same with a session that waits: played on, start after start, while the file stays as */
        notice_now = 0; save_file = 1;                                   /* it is (the machine gives the image of the file it left: the Game Boy) */
        run_with_save(false, "20");
        notice_now = RRHK_SAVE_OFF;
        for (int start = 0; start < 2; ++start) {
            run_with_save(false, "20");
            CHECK(loads == 1 && rr_exists(LAST) && rr_exists(MARK)); }
        notice_now = 0; save_file = 6;                                   /* ... and set aside once it has changed */
        run_with_save(false, "20");
        CHECK(save_file == 6 && loads == 0 && past_count(NULL, true) == 1);
        /* a save that could not be written for a moment, the next try writes it: not a word, a pause of the player's in the middle included; one that lasts is then
         * still said, once, and the last session, which has that save in it, is kept as ever */
        rr_remove(LAST); rr_remove(ASIDE); rr_remove(MARK);
        notice_now = 0; fails_from = 5; fails_to = 10; fails_told = 0; fails_paused = 1;
        run_with_save(false, "20");
        CHECK(!fails_told && !fails_paused && rr_exists(LAST));
        fails_again = 20;
        run_with_save(false, "150");
        CHECK(fails_told == 1 && rr_exists(LAST));
        fails_told = 0;                                                  /* in a run that resumes one too, after « Last session resumed » */
        fails_from = 1; fails_to = 1000000; fails_again = 0;
        run_with_save(false, "150");
        CHECK(fails_told == 1 && loads == 1 && rr_exists(LAST));
        fails_from = fails_to = 0;
        notice_now = 0; machine.session_save = NULL; machine.save_notice = NULL; rr_remove(MARK); }

    fprintf(stderr, "== scenario 21\n"); fflush(stderr);
    /* 21. The saves in one number, which other programs of ours write too. */
    {   static const wchar_t *const MARK = L"resume-test.rrstate.last.save";
        rr_remove(LAST); rr_remove(ASIDE); rr_remove(MARK);
        machine.resume_save = resume_save; machine.session_save = no_image;      /* the Amiga: no image of its save out of a match */
        saves_mark = 1;
        CHECK(run(&machine, "20") == 0 && rr_exists(LAST) && rr_exists(MARK));
        CHECK(run(&machine, "20") == 0 && loads == 1 && rr_exists(LAST) && rr_exists(MARK));             /* the saves as they were */
        mark_at_frame_1 = 2;                                             /* this run saves: its session goes with what it wrote */
        CHECK(run(&machine, "20") == 0 && loads == 1 && saves_mark == 2);
        mark_at_frame_1 = 0;
        CHECK(run(&machine, "20") == 0 && loads == 1);
        for (int kept = 1; kept <= 2; ++kept) {                          /* another program saved: no run in between to mark anything */
            const uint64_t waiting = file_value(LAST);
            uint64_t aside = 0;
            saves_mark = 10u + kept;
            CHECK(run(&machine, "20") == 0 && loads == 0 && !strcmp(start_notice, "Saved since the last session: new start"));
            CHECK(past_count(&aside, false) == kept && (kept == 2 || aside == waiting) && rr_exists(LAST) && !rr_exists(ASIDE)); }
        past_count(NULL, true);
        set_env("RETRORECOMP_NO_RESUME", "1"); stop_after = 15;          /* a run that never resumes: nothing saved, then a save */
        CHECK(run(&machine, "") == 0 && rr_exists(LAST) && rr_exists(MARK));
        set_env("RETRORECOMP_NO_RESUME", ""); stop_after = 0;
        CHECK(run(&machine, "20") == 0 && loads == 1);
        set_env("RETRORECOMP_NO_RESUME", "1"); stop_after = 15; mark_at_frame_1 = 20;
        CHECK(run(&machine, "") == 0 && saves_mark == 20);
        set_env("RETRORECOMP_NO_RESUME", ""); stop_after = 0; mark_at_frame_1 = 0;
        CHECK(run(&machine, "20") == 0 && loads == 0 && past_count(NULL, true) == 1);
        machine.resume_save = NULL; machine.session_save = NULL; rr_remove(MARK); }

#ifdef _WIN32
    fprintf(stderr, "== scenario 22\n"); fflush(stderr);
    /* 22. The waiting session held open, its deletion not shared, as an ordinary fopen does. A machine that gives its save's image, then its number. */
    for (int kind = 0; kind < 2; ++kind) {
        static const wchar_t *const MARK = L"resume-test.rrstate.last.save";
        rr_remove(LAST); rr_remove(MARK); past_count(NULL, true);
        machine.session_save = kind ? no_image : battery_save; machine.resume_save = kind ? resume_save : NULL;
        saves_mark = 1;
        CHECK(run(&machine, "20") == 0 && rr_exists(LAST));
        const uint64_t waiting = file_value(LAST);
        if (!kind) { set_env("RETRORECOMP_NO_RESUME", "1"); stop_after = 15; CHECK(run(&machine, "") == 0 && rr_exists(MARK)); set_env("RETRORECOMP_NO_RESUME", ""); stop_after = 0; }
        battery[3] ^= 0x55; saves_mark = 2;                              /* a newer save */
        HANDLE holder = CreateFileW(LAST, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
        CHECK(holder != INVALID_HANDLE_VALUE);
        for (int start = 0; start < 2; ++start)                          /* told, and never loaded, start after start */
            CHECK(run(&machine, "20") == 0 && loads == 0 && file_value(LAST) == waiting && rr_exists(MARK) &&
                  (start || !strcmp(start_notice, "Saved since the last session: new start")));
        CloseHandle(holder);
        CHECK(run(&machine, "20") == 0 && loads == 0 && past_is(waiting) && file_value(LAST) == counter);
        CHECK(run(&machine, "20") == 0 && loads == 1);
        holder = CreateFileW(LAST, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);      /* held while it loads: consumed all the same */
        CHECK(holder != INVALID_HANDLE_VALUE && run(&machine, "20") == 0 && loads == 1);
        CloseHandle(holder);
        CHECK(run(&machine, "20") == 0 && loads == 0);
        /* free again before the close: the waiting one keeps its place, and this run's own is written */
        const uint64_t again = file_value(LAST);
        past_count(NULL, true);
        if (kind) {
            saves_mark = 3;
            release_at_frame_5 = CreateFileW(LAST, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
            CHECK(run(&machine, "20") == 0 && loads == 0 && past_is(again) && file_value(LAST) == counter);
            CHECK(run(&machine, "20") == 0 && loads == 1); }
        rr_remove(LAST); rr_remove(MARK); past_count(NULL, true);
        machine.resume_save = NULL; machine.session_save = NULL; }
#endif

    fprintf(stderr, "== scenario 23\n"); fflush(stderr);
    /* 23. The Amiga: a save held at the start, by a program that lets it go later. */
    {   static const wchar_t *const MARK = L"resume-test.rrstate.last.save";
        machine.resume_save = resume_save; machine.session_save = no_image; saves_mark = 7;
        for (int newer = 0; newer < 2; ++newer) {
            rr_remove(LAST); rr_remove(MARK);
            CHECK(run(&machine, "20") == 0 && rr_exists(LAST));
            const uint64_t waiting = file_value(LAST);
            for (int way = 0; way < 3; ++way) {                          /* a player's run, one that never resumes, one closed at once */
                saves_unread = true; held_save = 2;
                if (way == 1) { set_env("RETRORECOMP_NO_RESUME", "1"); stop_after = 15; }
                CHECK(run(&machine, way == 1 ? "" : way ? "1" : "20") == 0 && loads == 0 && saves == 0 && file_value(LAST) == waiting && !past_count(NULL, false));
                set_env("RETRORECOMP_NO_RESUME", ""); stop_after = 0;
                saves_unread = false; held_save = 0; }
            if (newer) saves_mark = 8;                                   /* what the other program was bringing */
            CHECK(run(&machine, "20") == 0 && (newer ? loads == 0 && past_is(waiting) : loads == 1 && loaded_from == waiting && !past_count(NULL, false))); }
        rr_remove(LAST); rr_remove(MARK); }

    fprintf(stderr, "== scenario 24\n"); fflush(stderr);
    /* 24. Seven sessions set aside, the first ones long ago; files that only look like them stay. */
    {   static const wchar_t *const OTHERS[] = {L"resume-test.rrstate.last.20200101-000000 mine.old", L"resume-test.rrstate.last.old", L"resume-test.rrstate.last.2020.old",
                                                L"resume-test2.rrstate.last.20200101-000000.old"};
        static const wchar_t *const OLD[] = {L"resume-test.rrstate.last.20200101-000000.old", L"resume-test.rrstate.last.20200101-000000-2.old", L"resume-test.rrstate.last.20200101-000000-10.old"};
        CHECK(run(&machine, "20") == 0);
        for (int i = 0; i < 4; ++i) CHECK(write_state(OTHERS[i], 1));
        for (int i = 0; i < 3; ++i) CHECK(write_state(OLD[i], 100u + i));
        for (int newer = 0; newer < 4; ++newer) { ++saves_mark; CHECK(run(&machine, "20") == 0 && loads == 0); }      /* 3 + 4 */
        CHECK(!rr_exists(OLD[0]) && !rr_exists(OLD[1]) && rr_exists(OLD[2]));
        for (int newer = 0; newer < 4; ++newer) { ++saves_mark; CHECK(run(&machine, "20") == 0 && loads == 0); }
        CHECK(!rr_exists(OLD[2]));
        for (int i = 0; i < 4; ++i) { CHECK(rr_exists(OTHERS[i])); rr_remove(OTHERS[i]); }
        CHECK(past_count(NULL, true) == 5);
        /* a clock that went back: five sessions of days to come do not push out the one just set aside */
        for (int i = 0; i < 5; ++i) { wchar_t name[128]; swprintf(name, 128, L"resume-test.rrstate.last.2099010%d-000000.old", i + 1); CHECK(write_state(name, 200u + i)); }
        CHECK(run(&machine, "20") == 0);
        {   const uint64_t waiting = file_value(LAST);
            ++saves_mark;
            uint64_t first = 0;
            CHECK(run(&machine, "20") == 0 && loads == 0 && past_count(&first, true) == 5 && first == waiting); }
        machine.resume_save = NULL; machine.session_save = NULL; rr_remove(LAST); }

    fprintf(stderr, "== scenario 25\n"); fflush(stderr);
    /* 25. A run that never resumes met a held save and left the empty mark; nothing was saved since. */
    {   static const wchar_t *const MARK = L"resume-test.rrstate.last.save";
        rr_remove(MARK);
        machine.session_save = battery_save;
        CHECK(run(&machine, "20") == 0 && rr_exists(LAST));
        set_env("RETRORECOMP_NO_RESUME", "1"); stop_after = 15; held_save = 1;
        CHECK(run(&machine, "") == 0 && rr_exists(MARK));
        set_env("RETRORECOMP_NO_RESUME", ""); stop_after = 0; held_save = 0;
        CHECK(run(&machine, "20") == 0 && loads == 0 && past_count(NULL, true) == 1 && !strstr(start_notice, "Saved since"));
        machine.session_save = NULL; rr_remove(MARK); }
    set_env("RETRORECOMP_HOST_RESUME_QUIT", "");
    rr_remove(STATE); rr_remove(LAST); rr_remove(ASIDE); rr_remove(TMP);
    printf("%d checks, %d failures\n", checks, failures);
    return failures ? 1 : 0;
}
