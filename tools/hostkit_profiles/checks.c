/* Custom settings per game (docs/HOST_KIT.md, decision D36) through the host kit's real start and loop, with no game
 * (tools/hostkit_profiles_selftest.py).
 *
 * The kit's shell is compiled as an export compiles it, around a small fake machine of this file (no adapter, no ROM), and
 * started several times under SDL's dummy video and audio drivers (a hidden window, a few frames each). The preferences live
 * beside the executable, in datas/: each case writes its own base file (datas/Retro-Recomp.ini) and profile
 * (datas/profiles/<name>), starts the kit, makes changes from the machine's frame hook (the shell's own write functions, and
 * F7 pushed as a key for the language), then reads the files back. It checks that
 *   - without RETRO_RECOMP_SETTINGS the base file is read and written as before, and a profile beside it is never touched;
 *   - with it, every setting is read from the profile (bindings, start help, autofire, widescreen, rumble, the options of
 *     game_options.h) and written there, the base file staying byte-identical; the start says "Custom settings";
 *   - the base-only keys (the language, which gamepad is which player, the audio output device) are read from the base file
 *     and written there, never to the profile;
 *   - a named profile that is missing: the base file, the notice "Custom settings not found: default settings", that run's
 *     writes go to the base file;
 *   - a profile that cannot be written: "Config unavailable", the base file untouched; a profile deleted during play is not
 *     created again;
 *   - a name that is not a bare file name (..\x, a/b, C:x, "", "..", CON...) is refused, and the base file is used;
 *   - a multiplayer session (its pipe variable set) ignores the variable.
 * The F2 switch « Settings: Shared / This game » (D36, 3 December 2026), through the Options page and Enter:
 *   - switched on from nothing: the game's own profile (datas/profiles/<executable>.ini) is made from the base file without the
 *     base-only keys, `enabled=1`, every setting read from it; switched off: `enabled=0`, the base file's values back at once, the
 *     profile kept; on again: the profile as it was left;
 *   - a start without the variable follows the header (`enabled=1`: the profile, `enabled=0`: the base file);
 *   - a profile named by the variable is switched off in its own header, and the variable still names it at the next start;
 *   - no row in a session, and no own profile read there;
 *   - the copies are left in datas/ for the tool, which compares them with the converter's (retrorecomp/game_profiles.py).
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
#include "runtime_i18n.h"
#include "hostkit/hostkit_internal.h"
#include "hostkit/hostkit_session.h"
#ifndef _WIN32
#include <sys/stat.h>
#include <unistd.h>
#endif

static int failures, checks;
#define CHECK(condition) do { ++checks; if (!(condition)) { fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #condition); ++failures; } } while (0)

/* The fallback recording of an export is not part of the kit. */
int rr_feedback_toggle(void) { return 0; }
const char *rr_feedback_label(void) { return "F12 Record fallback hints: OFF"; }
int rr_feedback_pending(void) { return 0; }
void rr_feedback_finish(void) {}
#ifndef _WIN32
const void *rr_resource(unsigned id, size_t *size) { (void)id; *size = 0; return NULL; }
#endif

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
static uint64_t frames;
static const uint32_t *pixels(void) { return picture; }
static int players(void) { return 2; }
static void reset(void) {}
static void pause_machine(bool paused) { (void)paused; }
static size_t audio(int16_t *pcm, size_t capacity) { (void)pcm; (void)capacity; return 0; }
static uint64_t zero(void) { return 0; }
static void help_controls(RrhkUi *ui, const RrhkMenuCtx *ctx, int y) { (void)ui; (void)ctx; (void)y; }
static bool run_frame(uint16_t p1, uint16_t p2) { (void)p1; (void)p2; ++frames; return true; }
static int width(void) { return W; }
static int height(void) { return H; }
static void (*script)(int frame);
static int frame_no;
static void frame_start(void *window, void *renderer) { (void)window; (void)renderer; if (script) script(frame_no); ++frame_no; }
static RrhkMachine machine = {
    .ini_section = L"Prof", .console_name = "Profile test", .table_players = 2, .players = players,
    .actions = actions, .action_count = ACTIONS, .up = A_UP, .down = A_DOWN, .left = A_LEFT, .right = A_RIGHT, .start = A_START,
    .max_width = W, .max_height = H, .frame_seconds = 1.0 / 60.0,
    .reset = reset, .run_frame = run_frame, .pause = pause_machine, .pixels = pixels,
    .visible_width = width, .visible_height = height, .raster_height = height, .display_width = width,
    .audio = audio, .interpreted = zero, .audio_interpreted = zero, .help_controls = help_controls,
    .frame_start = frame_start, .rumble = true, .widescreen = true};
const RrhkMachine *rrhk_adapter(void) { return &machine; }

/* ---- files ---- */
static wchar_t datas[32768], base[32768], folder[32768], profile[32768];
static void set_env(const char *name, const char *value) {
#ifdef _WIN32
    _putenv_s(name, value);
#else
    if (value[0]) setenv(name, value, 1); else unsetenv(name);
#endif
}
/* The profile variable as the converter sets it: on Windows the wide environment (what _wgetenv reads). */
static void set_profile(const wchar_t *name) {
#ifdef _WIN32
    _wputenv_s(RRHK_PROFILE_ENV_W, name);
#else
    char text[1024];
    if (!rr_to_utf8(name, text, sizeof text)) text[0] = 0;
    set_env(RRHK_PROFILE_ENV, text);
#endif
}
static size_t bytes(const wchar_t *path, char *out, size_t cap) {
    FILE *f = rr_fopen(path, L"rb");
    if (!f) return (size_t)-1;
    const size_t n = fread(out, 1, cap, f);
    fclose(f);
    return n;
}
static int ini(const wchar_t *file, const wchar_t *section, const wchar_t *key) { return rr_ini_int(section, key, -1000, file); }
static void text(const wchar_t *file, const wchar_t *section, const wchar_t *key, wchar_t *out) { rr_ini_get(section, key, L"?", out, 300, file); }
static void set_read_only(const wchar_t *path, bool on) {
#ifdef _WIN32
    SetFileAttributesW(path, on ? FILE_ATTRIBUTE_READONLY : FILE_ATTRIBUTE_NORMAL);
#else
    /* POSIX writes by rename in the folder (platform_io.c): the folder is what refuses them */
    char name[32768];
    if (rr_to_utf8(folder, name, sizeof name)) chmod(name, on ? 0555 : 0755);
    (void)path;
#endif
}
static void fresh(bool with_profile) {
    set_read_only(profile, false);
    rr_remove(profile); rr_remove(base);
    rr_mkdir(datas); rr_mkdir(folder);
    /* the base file: the machine's settings, and the base-only keys */
    rr_ini_set(L"Interface", L"language", L"de", base);
    rr_ini_set(L"Interface", L"start_help", L"1", base);
    rr_ini_set(L"Prof.Keyboard.Player1", L"Fire", L"4", base);          /* A */
    rr_ini_set(L"Prof.Gamepad.Player1", L"device", L"auto", base);
    rr_ini_set(L"Prof.Options", L"audio_device", L"Base speakers", base);
    rr_ini_set(L"Prof.Options", L"audio_volume", L"90", base);
    rr_ini_set(L"Manettes", L"autofire", L"0", base);
    if (!with_profile) return;
    /* the profile: a copy of other values (the converter's copy has no base-only key; a stray one is ignored) */
    rr_ini_set(L"Retro-Recomp.Profile", L"schema", L"1", profile);
    rr_ini_set(L"Interface", L"language", L"it", profile);
    rr_ini_set(L"Interface", L"start_help", L"0", profile);
    rr_ini_set(L"Prof.Keyboard.Player1", L"Fire", L"7", profile);       /* D */
    rr_ini_set(L"Prof.Gamepad.Player1", L"device", L"none", profile);
    rr_ini_set(L"Prof.Options", L"audio_device", L"Profile speakers", profile);
    rr_ini_set(L"Prof.Options", L"audio_volume", L"40", profile);
    rr_ini_set(L"Manettes", L"autofire", L"1", profile);
    rr_ini_set(L"Later.Section", L"unknown", L"5", profile);
}
static void run(void (*next)(int)) {
    script = next; frame_no = 0;
    set_env("RETRORECOMP_HOST_TEST_FRAMES", "8");
    CHECK(rrhk_main(&machine, "Profile game", 2) == 0);
    set_env("RETRORECOMP_HOST_TEST_FRAMES", "");
    script = NULL;
}
static void key(SDL_Scancode code) {
    SDL_Event event;
    memset(&event, 0, sizeof event);
    event.type = SDL_KEYDOWN; event.key.state = SDL_PRESSED;
    event.key.keysym.scancode = code; event.key.keysym.sym = SDL_GetKeyFromScancode(code);
    SDL_PushEvent(&event);
    event.type = SDL_KEYUP; event.key.state = SDL_RELEASED;
    SDL_PushEvent(&event);
}

/* the changes a player makes in F2 and with the F keys, except the base-only ones */
static void game_changes(void) {
    rrhk_assign(0, A_FIRE, false, SDL_SCANCODE_Z);
    rrhk_toggle_start_help();
    rrhk_toggle_autofire();
    rrhk_toggle_rumble();
    rrhk_widescreen_toggle();
    rrhk_sound_toggle_mute();
}
static char status[128];
static bool status_is(const char *english) { return !strcmp(status, rr_tr(english)); }

/* 1. No variable: today's behaviour. */
static void plain_script(int frame) {
    RrhkUi *ui = rrhk_ui();
    if (frame == 0) {
        snprintf(status, sizeof status, "%s", ui->status);
        CHECK(rrhk_settings_profile() == RRHK_PROFILE_NONE);
        CHECK(!wcscmp(ui->ini_file, base) && !wcscmp(ui->read_file, base) && !wcscmp(rrhk_base_file(), base));
        CHECK(!wcscmp(ui->data_dir, datas));
        CHECK(ui->keys[0][A_FIRE] == SDL_SCANCODE_A && rrhk_start_help() && !ui->autofire && ui->audio_volume == 90);
        CHECK(ui->language == rr_language_from_wide(L"de"));
        game_changes();
        key(SDL_SCANCODE_F7);
    }
}
/* 2. A profile: read from it, the game's changes written to it, the base file's bytes unmoved. */
static void profile_script(int frame) {
    RrhkUi *ui = rrhk_ui();
    if (frame == 0) {
        snprintf(status, sizeof status, "%s", ui->status);
        CHECK(rrhk_settings_profile() == RRHK_PROFILE_ACTIVE);
        CHECK(!wcscmp(ui->ini_file, profile) && !wcscmp(ui->read_file, profile) && !wcscmp(rrhk_base_file(), base));
        CHECK(!wcscmp(ui->data_dir, datas));                       /* never repointed */
        CHECK(ui->keys[0][A_FIRE] == SDL_SCANCODE_D && !rrhk_start_help() && ui->autofire && ui->audio_volume == 40);
        /* base-only: the language and the output device come from the base file */
        CHECK(ui->language == rr_language_from_wide(L"de"));
        CHECK(!strcmp(ui->audio_device, "Base speakers"));
        game_changes();
    }
}
/* 2b. The base-only changes in a profile session: they reach the base file only. */
static void base_only_script(int frame) {
    if (frame == 0) {
        CHECK(rrhk_settings_profile() == RRHK_PROFILE_ACTIVE);
        rrhk_pad_next(0);      /* player 1: Automatic -> None (no pad here) */
        key(SDL_SCANCODE_F7);  /* the language, as a player changes it */
    }
}
/* 3. A named profile that is missing: the base file, the notice, writes to the base file. */
static void missing_script(int frame) {
    RrhkUi *ui = rrhk_ui();
    if (frame == 0) {
        snprintf(status, sizeof status, "%s", ui->status);
        CHECK(rrhk_settings_profile() == RRHK_PROFILE_MISSING);
        CHECK(!wcscmp(ui->ini_file, base) && !wcscmp(ui->read_file, base));
        CHECK(ui->keys[0][A_FIRE] == SDL_SCANCODE_A);
        rrhk_assign(0, A_FIRE, false, SDL_SCANCODE_Z);
    }
}
/* 4. A profile that cannot be written: "Config unavailable", nothing elsewhere. */
static void unwritable_script(int frame) {
    RrhkUi *ui = rrhk_ui();
    if (frame == 0) {
        CHECK(rrhk_settings_profile() == RRHK_PROFILE_ACTIVE);
        ui->status[0] = 0;
        rrhk_toggle_start_help();
        CHECK(ui->status[0] != 0);      /* "Config unavailable" */
        rrhk_assign(0, A_FIRE, false, SDL_SCANCODE_Z);
        rrhk_sound_toggle_mute();
    }
}
/* 5. The profile is deleted during play: the next writes are refused, the file is not created again. */
static void deleted_script(int frame) {
    RrhkUi *ui = rrhk_ui();
    if (frame == 0) {
        CHECK(rrhk_settings_profile() == RRHK_PROFILE_ACTIVE);
        rr_remove(profile);
        CHECK(!rrhk_write_ready());
        ui->status[0] = 0;
        rrhk_toggle_start_help();
        CHECK(ui->status[0] != 0);
        rrhk_assign(0, A_FIRE, false, SDL_SCANCODE_Z);
        rrhk_toggle_autofire();
        rrhk_toggle_rumble();
        rrhk_widescreen_toggle();
        rrhk_sound_toggle_mute();
        CHECK(!rr_exists(profile));
    }
}
/* ---- the F2 switch (D36, 3 December 2026) ---- */
static wchar_t own[32768];
static void own_path(void) {
    wchar_t name[4096];
#ifdef _WIN32
    wchar_t path[32768];
    GetModuleFileNameW(NULL, path, 32768);
    const wchar_t *slash = wcsrchr(path, L'\\');
    rr_wide_copy(name, 4096, slash ? slash + 1 : path);
    const size_t n = wcslen(name);
    if (n >= 4 && !_wcsicmp(name + n - 4, L".exe")) name[n - 4] = 0;
#else
    char link[4096];
    const ssize_t n = readlink("/proc/self/exe", link, sizeof link - 1);
    link[n > 0 ? n : 0] = 0;
    const char *slash = strrchr(link, '/');
    rr_from_utf8(slash ? slash + 1 : link, name, 4096);
#endif
    rr_wide_copy(own, 32768, folder); rr_wide_append(own, 32768, RR_SLASH_W); rr_wide_append(own, 32768, name);
    rr_wide_append(own, 32768, L".ini");
}
/* Enter on the Settings row of the Options list (D57: the first row of its Misc part), then Esc: the frames (and this script) stop
 * while a menu is open. */
static void enter_row(void) {
    rrhk_ui()->menu = RRHK_MENU_OPTIONS;
    for (int k = rrhk_option_selected(); k < rrhk_option_index(RRHK_KEY_PROFILE); ++k) key(SDL_SCANCODE_DOWN);
    key(SDL_SCANCODE_RETURN); key(SDL_SCANCODE_ESCAPE);
}
static void switch_script(int frame) {
    RrhkUi *ui = rrhk_ui();
    if (frame == 0) {
        CHECK(rrhk_settings_profile() == RRHK_PROFILE_NONE && rrhk_profile_switch_offered() && !rrhk_profile_switch_on());
        CHECK(rrhk_option_selected() == 0);
        CHECK(rrhk_option_index(RRHK_KEY_PROFILE) > 0 && rrhk_option_part(rrhk_option_index(RRHK_KEY_PROFILE)) == RRHK_PART_MISC &&
              rrhk_option_part(rrhk_option_index(RRHK_KEY_PROFILE) - 1) == RRHK_PART_GRAPHICS);     /* the first row of Misc (D57) */
        enter_row();
    } else if (frame == 2) {
        CHECK(rrhk_profile_switch_on() && rrhk_settings_profile() == RRHK_PROFILE_ACTIVE);
        CHECK(!wcscmp(ui->ini_file, own) && !wcscmp(ui->read_file, own) && !wcscmp(rrhk_base_file(), base));
        CHECK(ui->keys[0][A_FIRE] == SDL_SCANCODE_A && rrhk_start_help() && !ui->autofire && ui->audio_volume == 90);
        CHECK(ui->language == rr_language_from_wide(L"de") && !strcmp(ui->audio_device, "Base speakers"));
        CHECK(rrhk_option_selected() == rrhk_option_index(RRHK_KEY_PROFILE));     /* the list's row stays where it was */
        game_changes();
        enter_row();
    } else if (frame == 4) {
        CHECK(!rrhk_profile_switch_on() && rrhk_settings_profile() == RRHK_PROFILE_NONE);
        CHECK(!wcscmp(ui->ini_file, base) && !wcscmp(ui->read_file, base));
        CHECK(ui->keys[0][A_FIRE] == SDL_SCANCODE_A && rrhk_start_help() && !ui->autofire && !ui->widescreen);   /* the base file's, at once */
        CHECK(!rrhk_sound_muted());
        enter_row();
    } else if (frame == 6) {
        CHECK(rrhk_profile_switch_on() && !wcscmp(ui->ini_file, own));
        CHECK(ui->keys[0][A_FIRE] == SDL_SCANCODE_Z && !rrhk_start_help() && ui->autofire && ui->widescreen);   /* as it was left */
        CHECK(rrhk_sound_muted());
    }
}
/* D65: the picture's size, shared or this game's: set on the bar, switched on its own « Settings » row. */
static void fit_bar(int width, bool scope) {
    rrhk_fit_open(); rrhk_ui()->menu = RRHK_MENU_FIT;
    for (int k = 0; k < width; ++k) key(SDL_SCANCODE_RIGHT);
    if (scope) { key(SDL_SCANCODE_UP); key(SDL_SCANCODE_RETURN); }
    key(SDL_SCANCODE_F2);       /* closes the bar to the game */
}
static void fit_scope_script(int frame) {
    RrhkUi *ui = rrhk_ui();
    if (frame == 0) {
        CHECK(!rrhk_profile_switch_on() && ui->fit_w[0] == 100 && ui->fit_h[0] == 100);
        fit_bar(3, true);
    } else if (frame == 2) {
        CHECK(rrhk_profile_switch_on() && ui->fit_w[0] == 103 && ui->fit_h[0] == 100);       /* a copy of the shared ones */
        CHECK(ini(base, L"Prof.Video", L"fit_window_width") == 103 && ini(own, L"Prof.Video", L"fit_window_width") == 103);
        fit_bar(7, false);
    } else if (frame == 4) {
        CHECK(ui->fit_w[0] == 110 && ini(own, L"Prof.Video", L"fit_window_width") == 110 && ini(base, L"Prof.Video", L"fit_window_width") == 103);
        fit_bar(0, true);
    } else if (frame == 6) {
        CHECK(!rrhk_profile_switch_on() && ui->fit_w[0] == 103);          /* every other game's, at once */
        fit_bar(0, true);
    } else if (frame == 8) CHECK(rrhk_profile_switch_on() && ui->fit_w[0] == 110);
}
static void own_on_script(int frame) {
    RrhkUi *ui = rrhk_ui();
    if (frame == 0) {
        snprintf(status, sizeof status, "%s", ui->status);
        CHECK(rrhk_settings_profile() == RRHK_PROFILE_ACTIVE && !wcscmp(ui->ini_file, own) && rrhk_profile_switch_on());
        CHECK(ui->keys[0][A_FIRE] == SDL_SCANCODE_Z);
    }
}
static void own_off_script(int frame) {
    RrhkUi *ui = rrhk_ui();
    if (frame == 0) {
        CHECK(rrhk_settings_profile() == RRHK_PROFILE_NONE && !wcscmp(ui->ini_file, base) && !rrhk_profile_switch_on());
        CHECK(rrhk_profile_switch_offered() && ui->keys[0][A_FIRE] == SDL_SCANCODE_A);
    }
}
static void variable_off_script(int frame) {
    RrhkUi *ui = rrhk_ui();
    if (frame == 0) {
        CHECK(rrhk_settings_profile() == RRHK_PROFILE_ACTIVE && !wcscmp(ui->ini_file, profile) && rrhk_profile_switch_offered());
        enter_row();
    } else if (frame == 2) {
        CHECK(!rrhk_profile_switch_on() && !wcscmp(ui->ini_file, base) && ui->keys[0][A_FIRE] == SDL_SCANCODE_A);
    }
}
static void copy_script(int frame) { if (frame == 0) enter_row(); else if (frame == 2) CHECK(rrhk_profile_switch_on()); }
/* A base file as a player's may be, and the copy the switch makes of it, kept as datas/copy-base-N.ini and copy-made-N.ini. */
static void copy_case(int n, const char *data, size_t size) {
    rr_remove(own); rr_remove(base);
    FILE *f = rr_fopen(base, L"wb");
    CHECK(f && fwrite(data, 1, size, f) == size);
    if (f) fclose(f);
    run(copy_script);
    wchar_t kept[32768], made[32768], number[16];
    swprintf(number, 16, L"%d.ini", n);
    rr_wide_copy(kept, 32768, datas); rr_wide_append(kept, 32768, RR_SLASH_W L"copy-base-"); rr_wide_append(kept, 32768, number);
    rr_wide_copy(made, 32768, datas); rr_wide_append(made, 32768, RR_SLASH_W L"copy-made-"); rr_wide_append(made, 32768, number);
    rr_remove(kept); rr_remove(made);
    f = rr_fopen(kept, L"wb");
    if (f) { fwrite(data, 1, size, f); fclose(f); }
    CHECK(rr_copy_new(own, made));
}

/* 6. A refused name: the base file and the notice. */
static void refused_script(int frame) {
    RrhkUi *ui = rrhk_ui();
    if (frame == 0) {
        snprintf(status, sizeof status, "%s", ui->status);
        CHECK(rrhk_settings_profile() == RRHK_PROFILE_REFUSED);
        CHECK(!wcscmp(ui->ini_file, base) && !wcscmp(ui->read_file, base));
    }
}

static void names(void) {
    static const wchar_t *const refused[] = {
        L"", L".", L"..", L"..\\x", L"../x", L"a/b", L"a\\b", L"C:x", L"C:\\x.ini", L"/etc/x.ini", L"\\\\server\\x.ini",
        L"x.ini:stream", L"x.", L"x ", L"*.ini", L"a?b.ini", L"a\"b.ini", L"a<b", L"a>b", L"a|b", L"a\tb.ini",
        L"CON", L"con.ini", L"NUL.ini", L"Aux", L"prn.txt", L"COM1.ini", L"lpt9", L"CON .ini", L"conin$.ini"};
    static const wchar_t *const accepted[] = {
        L"Game.ini", L"Super Mario Bros. 3.ini", L"Super Mario Bros. 3", L"Pok\u00e9mon Rouge.ini", L"CONSOLE.ini",
        L"COM.ini", L"COM10.ini", L"Mr. Do!.ini", L"x..y.ini", L".hidden.ini", L"Street Fighter II' - Champion Edition.ini"};
    for (size_t i = 0; i < sizeof refused / sizeof *refused; ++i) {
        const bool ok = rrhk_profile_name_ok(refused[i]);
        if (ok) fprintf(stderr, "FAIL name accepted: %ls\n", refused[i]);
        CHECK(!ok);
    }
    for (size_t i = 0; i < sizeof accepted / sizeof *accepted; ++i) {
        const bool ok = rrhk_profile_name_ok(accepted[i]);
        if (!ok) fprintf(stderr, "FAIL name refused: %ls\n", accepted[i]);
        CHECK(ok);
    }
    CHECK(!rrhk_profile_name_ok(NULL));
    wchar_t out[32768];
    CHECK(rrhk_profile_resolve(datas, L"", false, out, 32768) == RRHK_PROFILE_NONE);
    CHECK(rrhk_profile_resolve(datas, NULL, false, out, 32768) == RRHK_PROFILE_NONE);
    CHECK(rrhk_profile_resolve(datas, L"..\\x", false, out, 32768) == RRHK_PROFILE_REFUSED && !out[0]);
    CHECK(rrhk_profile_resolve(datas, L"a/b", false, out, 32768) == RRHK_PROFILE_REFUSED && !out[0]);
    CHECK(rrhk_profile_resolve(datas, L"C:x", false, out, 32768) == RRHK_PROFILE_REFUSED && !out[0]);
    CHECK(rrhk_profile_resolve(datas, L"Nope.ini", false, out, 32768) == RRHK_PROFILE_MISSING && !out[0]);
    CHECK(rrhk_profile_resolve(datas, L"Game.ini", true, out, 32768) == RRHK_PROFILE_SESSION && !out[0]);
    CHECK(rrhk_profile_resolve(datas, L"Game.ini", false, out, 32768) == RRHK_PROFILE_ACTIVE && !wcscmp(out, profile));
    CHECK(rrhk_profile_resolve(datas, L"Game.ini", false, out, 8) == RRHK_PROFILE_REFUSED && !out[0]);   /* too long a path */
    /* a folder named like a profile is no profile: the base file, never a profile no write can reach */
    wchar_t dir[32768];
    rr_wide_copy(dir, 32768, folder); rr_wide_append(dir, 32768, RR_SLASH_W L"Folder.ini");
    CHECK(rr_mkdir(dir) && rr_exists(dir));
    CHECK(rrhk_profile_resolve(datas, L"Folder.ini", false, out, 32768) == RRHK_PROFILE_MISSING && !out[0]);
}

int main(void) {
    SDL_SetMainReady();
    if (!rr_executable_directory(datas, 32600)) { fprintf(stderr, "FAIL no executable folder\n"); return 1; }
    rr_wide_append(datas, 32768, RR_SLASH_W L"datas");
    rr_wide_copy(base, 32768, datas); rr_wide_append(base, 32768, RR_SLASH_W L"Retro-Recomp.ini");
    rr_wide_copy(folder, 32768, datas); rr_wide_append(folder, 32768, RR_SLASH_W L"profiles");
    rr_wide_copy(profile, 32768, folder); rr_wide_append(profile, 32768, RR_SLASH_W L"Game.ini");
    set_env(RRHK_SESSION_ENV, "");
    static char before[65536], after[65536], other[65536], other_after[65536];
    wchar_t value[300];
    fresh(true);
    names();

    /* 1. No variable: the base file read and written as before; the profile beside it untouched; no notice. */
    set_profile(L"");
    size_t profile_size = bytes(profile, other, sizeof other);
    run(plain_script);
    CHECK(!status_is("Custom settings") && !status_is("Custom settings not found: default settings"));
    CHECK(ini(base, L"Prof.Keyboard.Player1", L"Fire") == SDL_SCANCODE_Z);
    CHECK(ini(base, L"Interface", L"start_help") == 0 && ini(base, L"Manettes", L"autofire") == 1);
    CHECK(ini(base, L"Prof.Options", L"audio_muted") == 1);
    text(base, L"Interface", L"language", value); CHECK(wcscmp(value, L"de") != 0);     /* F7: the next language */
    CHECK(bytes(profile, other_after, sizeof other_after) == profile_size && !memcmp(other, other_after, profile_size));

    /* 2. A profile: read from it, the game's changes in it, the base file byte-identical. */
    fresh(true);
    set_profile(L"Game.ini");
    size_t base_size = bytes(base, before, sizeof before);
    run(profile_script);
    CHECK(status_is("Custom settings"));
    CHECK(bytes(base, after, sizeof after) == base_size && !memcmp(before, after, base_size));
    CHECK(ini(profile, L"Prof.Keyboard.Player1", L"Fire") == SDL_SCANCODE_Z);
    CHECK(ini(profile, L"Interface", L"start_help") == 1 && ini(profile, L"Manettes", L"autofire") == 0);
    CHECK(ini(profile, L"Manettes", L"rumble") == 0 && ini(profile, L"Prof.Widescreen", L"Profile_game") == 1);
    CHECK(ini(profile, L"Prof.Options", L"audio_muted") == 1);
    CHECK(ini(profile, L"Later.Section", L"unknown") == 5 && ini(profile, L"Retro-Recomp.Profile", L"schema") == 1);
    /* its next start reads the changes back from the profile */
    run(NULL);
    CHECK(rrhk_ui()->keys[0][A_FIRE] == SDL_SCANCODE_Z && rrhk_start_help() && rrhk_ui()->widescreen);
    CHECK(bytes(base, after, sizeof after) == base_size && !memcmp(before, after, base_size));

    /* 2b. Base-only changes in a profile session: the base file only; the profile's bytes unmoved. */
    profile_size = bytes(profile, other, sizeof other);
    run(base_only_script);
    text(base, L"Prof.Gamepad.Player1", L"device", value); CHECK(!wcscmp(value, L"none"));
    text(base, L"Interface", L"language", value); CHECK(wcscmp(value, L"de") != 0);
    CHECK(bytes(profile, other_after, sizeof other_after) == profile_size && !memcmp(other, other_after, profile_size));
    text(profile, L"Interface", L"language", value); CHECK(!wcscmp(value, L"it"));      /* the stray copy, ignored and kept */

    /* 3. A missing profile: the base file, the notice, writes to the base file. */
    fresh(false);
    set_profile(L"Nope.ini");
    run(missing_script);
    CHECK(status_is("Custom settings not found: default settings"));
    CHECK(ini(base, L"Prof.Keyboard.Player1", L"Fire") == SDL_SCANCODE_Z);
    CHECK(!rr_exists(profile));

    /* 4. An unwritable profile: "Config unavailable", the base file untouched, the profile unchanged. */
    fresh(true);
    set_profile(L"Game.ini");
    base_size = bytes(base, before, sizeof before);
    profile_size = bytes(profile, other, sizeof other);
    set_read_only(profile, true);
    run(unwritable_script);
    set_read_only(profile, false);
    CHECK(bytes(base, after, sizeof after) == base_size && !memcmp(before, after, base_size));
    CHECK(bytes(profile, other_after, sizeof other_after) == profile_size && !memcmp(other, other_after, profile_size));

    /* 5. The profile deleted during play: not created again; the base file untouched. */
    fresh(true);
    base_size = bytes(base, before, sizeof before);
    run(deleted_script);
    CHECK(!rr_exists(profile));
    CHECK(bytes(base, after, sizeof after) == base_size && !memcmp(before, after, base_size));

    /* 6. Refused names, through the variable: the base file, the notice. */
    fresh(true);
    static const wchar_t *const bad[] = {L"..\\Game.ini", L"profiles/Game.ini", L"C:Game.ini", L".."};
    for (size_t i = 0; i < sizeof bad / sizeof *bad; ++i) {
        set_profile(bad[i]);
        run(refused_script);
        CHECK(status_is("Custom settings not found: default settings"));
    }

    /* 7. A multiplayer session ignores the variable: the shell resolves the base file (the session itself is not opened here). */
    fresh(true);
    set_profile(L"Game.ini");
    set_env(RRHK_SESSION_ENV, "1|2");
    rrhk_bind(&machine);
    rrhk_settings_path();
    CHECK(rrhk_settings_profile() == RRHK_PROFILE_SESSION);
    CHECK(!wcscmp(rrhk_ui()->ini_file, base) && !wcscmp(rrhk_ui()->read_file, base));
    set_env(RRHK_SESSION_ENV, "");
    rrhk_settings_path();
    CHECK(rrhk_settings_profile() == RRHK_PROFILE_ACTIVE);

    /* 8. The F2 switch from nothing: made, off, on again (switch_script); the base file's settings never moved. */
    set_env(RRHK_SESSION_ENV, "");
    set_profile(L"");
    own_path();
    fresh(false);
    rr_remove(own);
    base_size = bytes(base, before, sizeof before);
    run(switch_script);
    CHECK(rr_exists(own) && ini(own, L"Retro-Recomp.Profile", L"enabled") == 1 && ini(own, L"Retro-Recomp.Profile", L"schema") == 1);
    CHECK(ini(own, L"Prof.Keyboard.Player1", L"Fire") == SDL_SCANCODE_Z && ini(own, L"Prof.Options", L"audio_volume") == 90);
    text(own, L"Interface", L"language", value); CHECK(!wcscmp(value, L"?"));            /* base-only keys never copied */
    text(own, L"Prof.Gamepad.Player1", L"device", value); CHECK(!wcscmp(value, L"?"));
    text(own, L"Prof.Options", L"audio_device", value); CHECK(!wcscmp(value, L"?"));
    CHECK(ini(base, L"Prof.Keyboard.Player1", L"Fire") == 4 && ini(base, L"Interface", L"start_help") == 1);
    CHECK(ini(base, L"Manettes", L"autofire") == 0);

    /* 9. A start without the variable follows the header: on, the profile and its notice; off, the base file. */
    run(own_on_script);
    CHECK(status_is("Custom settings"));
    rr_ini_set(L"Retro-Recomp.Profile", L"enabled", L"0", own);
    run(own_off_script);
    rr_ini_set(L"Retro-Recomp.Profile", L"enabled", L"1", own);
    /* 9b. A launch that asks for the console's settings (play --no-profile): the base file, whatever the header says. */
    set_env(RRHK_PROFILE_SHARED_ENV, "1");
    run(own_off_script);
    set_env(RRHK_PROFILE_SHARED_ENV, "");

    /* 10. The variable's profile switched off: its own header says 0; a restart in the same process keeps it off (the next
     * process follows the variable again, D36: the converter no longer sets it once the header says 0). */
    fresh(true);
    set_profile(L"Game.ini");
    run(variable_off_script);
    CHECK(rr_exists(profile) && ini(profile, L"Retro-Recomp.Profile", L"enabled") == 0);
    rrhk_bind(&machine);
    rrhk_settings_path();
    CHECK(rrhk_settings_profile() == RRHK_PROFILE_NONE && !wcscmp(rrhk_ui()->ini_file, base));
    set_profile(L"");

    /* 11. A session: no row, and the game's own profile (enabled) is not read. */
    CHECK(ini(own, L"Retro-Recomp.Profile", L"enabled") == 1);
    set_env(RRHK_SESSION_ENV, "1|2");
    rrhk_bind(&machine);
    rrhk_settings_path();
    CHECK(rrhk_settings_profile() == RRHK_PROFILE_NONE && !wcscmp(rrhk_ui()->ini_file, base) && !rrhk_profile_switch_offered());
    set_env(RRHK_SESSION_ENV, "");

    /* 12. The copy, for the tool to compare with the converter's: CRLF with comments, base-only keys and a section they empty;
     * LF; empty (no base file's bytes: the header alone). */
    static const char crlf[] = "; kept comment\r\n[Interface]\r\nlanguage=de\r\nstart_help=1\r\n\r\n[Prof.Gamepad.Player1]\r\ndevice=auto\r\n"
                               "name=Pad\r\n; this section goes whole\r\n\r\n[Prof.Options]\r\naudio_device=Base speakers\r\naudio_volume=70\r\n"
                               "[Mice]\r\nleft=1\r\n[Prof.Keyboard.Player1]\r\n  Fire = 4\r\n[NeoGeo.Runtime]\r\naes=1\r\nenhanced=0\r\n";
    static const char lf[] = "[Wheel.0300]\nsteer=1\n[Prof.Video]\nfilter=2\n[FallbackRecording]\non=1\n[LightGun]\nborder=1\n";
    copy_case(1, crlf, sizeof crlf - 1);
    copy_case(2, lf, sizeof lf - 1);
    copy_case(3, "", 0);
#ifdef _WIN32
    {   /* UTF-16 with its mark, as Windows may write a file */
        static const wchar_t wide[] = L"\xfeff[Interface]\r\nlanguage=fr\r\nstart_help=0\r\n[Prof.Options]\r\naudio_device=Casque \x00e9\r\n";
        char data[512]; size_t k = 0;
        for (const wchar_t *c = wide; *c; ++c) { data[k++] = (char)(*c & 0xff); data[k++] = (char)(*c >> 8); }
        copy_case(4, data, k);
        CHECK(ini(own, L"Interface", L"start_help") == 0);       /* Windows reads the UTF-16 copy */
    }
#endif
    rr_remove(own);

    /* D65: the picture's size, shared then this game's */
    set_profile(L"");
    fresh(false);
    run(fit_scope_script);
    rr_remove(own);

    set_profile(L"");
    rr_remove(profile); rr_remove(base);
    printf("%s: %d checks, %llu frames, %d failure(s)\n", failures ? "FAIL" : "PASS", checks, (unsigned long long)frames, failures);
    return failures ? 1 : 0;
}
