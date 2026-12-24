/* A bundle's screen of covers (native/hostkit/shell/rrhk_bundle.inc, docs/BUNDLES.md) through the host kit's real loop, with no
 * game (tools/hostkit_bundle_selftest.py).
 *
 * The kit's shell is compiled as an export compiles it, around a small fake machine, under SDL's dummy video and audio drivers
 * (a hidden window, no sound device). `checks bundle <menu file> <running id> <case> [<third id>]` plays a game of a bundle:
 * the launcher's variables name the menu file and the running game (the second of three; the first and the second have a cover
 * beside the menu file, the third none). Case `offered` (from F2):
 *   - the F2 tiles have « Switch game » just before Restart and Quit, and it opens the screen on the running game, its cover
 *     drawn at full light;
 *   - Esc and Enter on the running game come back to the tiles and write no choice;
 *   - Left, Right, Up and Down stop at the first and the last game; Home, End and Page Down move as written; on the third game (no
 *     cover) the label is drawn and the running game's cover, now a neighbour, is dimmed;
 *   - Enter acts when it is let go (the key-up of the tile's own Enter does nothing on the screen);
 *   - Enter writes the third game's id to "<menu file>.choice" and ends the game as Quit's Yes does (the loop stops, the machine
 *     is not reset);
 *   - the words follow the game language (five languages, the runtime catalogue), and every row of keys fits as key caps;
 *   - with RETRO_RECOMP_HOME the kit's settings file is in that folder's datas (the single game's own).
 * The cases `start-switch`, `start-play`, `start-quit`, `start-keys` and `start-fail` are a bundle's start
 * (RETRO_RECOMP_BUNDLE_START): the screen is open when the window opens, on the running game, and the game behind has not run a
 * frame; Right then Enter switches to the third game without a frame run; Enter on the running game plays it (and F2's tile then
 * opens the screen as from F2: Esc back to the tiles); Esc asks « Quit? », whose No comes back to the covers; F1, F2, F8, F9, F12,
 * a game key and the pad's Guide and Start do nothing there (no frame, no quick state written: review B1), nor the system's key
 * repeats (N2); the pad's B asks « Quit? », A answers No, A plays; the D-pad and A choose; a choice that cannot be written stays on
 * the screen and says so (review S3). Keys, buttons and a trigger let go on the screen are not left held for the kit (N1). Case
 * `quit-keys`: under « Quit? » asked from the start screen, F8, F9, F2, F1, F12, a game key, Guide, Start and Back do nothing either
 * (no frame, no state, no reset: B1b); its No comes back to the covers.
 * `checks home <folder>` checks where a game keeps its files (native/hostkit/hostkit_home.h): the folder named when it is an
 * absolute path to an existing folder, its own folder otherwise and always in a hidden-window test run.
 * `checks plain` plays a single executable (no menu file): no tile and no screen at the start, even with the launcher's one-time
 * variables. `checks bundle <file> <id not listed> refused` and a damaged file: no tile either. Every case takes the one-time
 * variables (RETRO_RECOMP_BUNDLE_START, RETRO_RECOMP_BUNDLE_RAISE) out of its environment once read. Captures are written in the
 * working folder (bundle-tiles.bmp, bundle-list.bmp, bundle-label.bmp, bundle-start.bmp, bundle-play.bmp, bundle-failed.bmp).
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
#include "retro_menu.h"
#include "hostkit/hostkit_internal.h"
#include "hostkit/hostkit_home.h"

static int failures, checks, step;
#define CHECK(condition) do { ++checks; if (!(condition)) { fprintf(stderr, "FAIL %s:%d (step %d): %s\n", __FILE__, __LINE__, step, #condition); ++failures; } } while (0)

int rr_feedback_toggle(void) { return 0; }
const char *rr_feedback_label(void) { return "F12 Record fallback hints: OFF"; }
int rr_feedback_pending(void) { return 0; }
void rr_feedback_finish(void) {}
#ifndef _WIN32
const void *rr_resource(unsigned id, size_t *size) { (void)id; *size = 0; return NULL; }
#endif

enum { A_UP, A_DOWN, A_LEFT, A_RIGHT, A_FIRE, ACTIONS };
#define NO_PAD ((SDL_GameControllerButton)SDL_CONTROLLER_BUTTON_INVALID)
#define NO_KEY SDL_SCANCODE_UNKNOWN
#define ROW(name, ini, bit, group, k1, b1) {name, ini, bit, group, 0, {k1, NO_KEY}, {b1, b1}}
static const RrhkAction actions[ACTIONS] = {
    ROW("Up", L"Up", 1, RRHK_DIR, SDL_SCANCODE_UP, SDL_CONTROLLER_BUTTON_DPAD_UP),
    ROW("Down", L"Down", 2, RRHK_DIR, SDL_SCANCODE_DOWN, SDL_CONTROLLER_BUTTON_DPAD_DOWN),
    ROW("Left", L"Left", 4, RRHK_DIR, SDL_SCANCODE_LEFT, SDL_CONTROLLER_BUTTON_DPAD_LEFT),
    ROW("Right", L"Right", 8, RRHK_DIR, SDL_SCANCODE_RIGHT, SDL_CONTROLLER_BUTTON_DPAD_RIGHT),
    ROW("Button A", L"Fire1", 16, RRHK_FACE, SDL_SCANCODE_D, SDL_CONTROLLER_BUTTON_A)};

#define PIC_W 256
#define PIC_H 192
static uint32_t picture[PIC_W * PIC_H];
enum { CASE_PLAIN, CASE_OFFERED, CASE_START_SWITCH, CASE_START_PLAY, CASE_START_QUIT, CASE_START_KEYS, CASE_START_FAIL, CASE_QUIT_KEYS };
static int mode;
static bool stop;
static int resets, frames, states_written;
static long list_cover = -1, label_cover = -1, start_cover = -1;     /* pixels of the running game's cover, per capture */
static char choice_path[4096], third_id[65];
static const char *capture_name;
#define COVER_PIXEL 0xffc929a1u                                       /* the running game's cover (tools/hostkit_bundle_selftest.py) */

static int players(void) { return 1; }
static void reset(void) { ++resets; }
static void pause_machine(bool paused) { (void)paused; }
static size_t audio(int16_t *pcm, size_t capacity) { (void)pcm; (void)capacity; return 0; }
static uint64_t zero(void) { return 0; }
static int width(void) { return PIC_W; }
static int height(void) { return PIC_H; }
static const uint32_t *pixels(void) { return picture; }
static bool run_frame(uint16_t p1, uint16_t p2) { (void)p1; (void)p2; ++frames; return !stop; }
/* A quick state of the fake machine (F8 / F9): what the start screen must never let through (review B1). */
static bool state_path(wchar_t *path, size_t capacity) { wcsncpy(path, L"fake-quick.state", capacity); return true; }
static bool state_ready(void) { return true; }
static bool state_file(const wchar_t *path, bool load) {
    if (load) return false;
    ++states_written;
    FILE *f = rr_fopen(path, L"wb");
    if (!f) return false;
    fputs("state", f);
    return fclose(f) == 0;
}

static void capture(SDL_Renderer *renderer, const char *name) {
    int w = 0, h = 0;
    SDL_GetRendererOutputSize(renderer, &w, &h);
    SDL_Surface *surface = SDL_CreateRGBSurfaceWithFormat(0, w, h, 32, SDL_PIXELFORMAT_ARGB8888);
    CHECK(surface != NULL);
    if (!surface) return;
    CHECK(SDL_RenderReadPixels(renderer, NULL, SDL_PIXELFORMAT_ARGB8888, surface->pixels, surface->pitch) == 0);
    long cover = 0;
    for (int y = 0; y < h; ++y) {
        const uint32_t *row = (const uint32_t *)((const uint8_t *)surface->pixels + (size_t)y * surface->pitch);
        for (int x = 0; x < w; ++x) cover += row[x] == COVER_PIXEL;
    }
    if (!strcmp(name, "bundle-list.bmp")) list_cover = cover;
    else if (!strcmp(name, "bundle-label.bmp")) label_cover = cover;
    else if (!strcmp(name, "bundle-start.bmp")) start_cover = cover;
    CHECK(SDL_SaveBMP(surface, name) == 0);
    SDL_FreeSurface(surface);
}
static void before_present(SDL_Renderer *renderer) { if (capture_name) { capture(renderer, capture_name); capture_name = NULL; } }

static void key_half(SDL_Scancode code, bool down) {         /* only the press, or only the release */
    SDL_Event event;
    memset(&event, 0, sizeof event);
    event.type = down ? SDL_KEYDOWN : SDL_KEYUP; event.key.state = down ? SDL_PRESSED : SDL_RELEASED;
    event.key.keysym.scancode = code; event.key.keysym.sym = SDL_GetKeyFromScancode(code);
    SDL_PushEvent(&event);
}
static void key_repeat(SDL_Scancode code) {                 /* a key-down the system repeats while the key is held */
    SDL_Event event;
    memset(&event, 0, sizeof event);
    event.type = SDL_KEYDOWN; event.key.state = SDL_PRESSED; event.key.repeat = 1;
    event.key.keysym.scancode = code; event.key.keysym.sym = SDL_GetKeyFromScancode(code);
    SDL_PushEvent(&event);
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
static void button(SDL_GameControllerButton which) {        /* a pad's button, pressed and let go (no real pad: the screen reads the event) */
    SDL_Event event;
    memset(&event, 0, sizeof event);
    event.type = SDL_CONTROLLERBUTTONDOWN; event.cbutton.button = (Uint8)which; event.cbutton.state = SDL_PRESSED;
    SDL_PushEvent(&event);
    event.type = SDL_CONTROLLERBUTTONUP; event.cbutton.state = SDL_RELEASED;
    SDL_PushEvent(&event);
}
static void trigger(int value) {                             /* R2, pulled or let go (the combinations hold it like a button) */
    SDL_Event event;
    memset(&event, 0, sizeof event);
    event.type = SDL_CONTROLLERAXISMOTION; event.caxis.axis = SDL_CONTROLLER_AXIS_TRIGGERRIGHT; event.caxis.value = (Sint16)value;
    SDL_PushEvent(&event);
}
/* A menu pauses the machine: the script closes them before it stops the run (run_frame is not called while one is open). */
static void close_menus(void) { for (int i = 0; i < 6 && rrhk_ui()->menu; ++i) rrhk_close_menu(); }
static bool choice_written(void) { FILE *f = fopen(choice_path, "rb"); if (f) fclose(f); return f != NULL; }

/* One step per loop iteration (frame_start runs before the events of that iteration). */
static void script(void) {
    RrhkUi *ui = rrhk_ui();
    if (step > 60) {         /* a script whose checks failed may leave a menu open, where its stop is never seen: it ends here */
        if (step++ == 61) CHECK(!"the script ran past its end");
        close_menus(); stop = true;
        return;
    }
    if (mode == CASE_PLAIN) {    /* a single executable, or a file the kit refuses: no screen at the start, no « Switch game » */
        switch (step++) {
        case 0: CHECK(!rrhk_bundle_offered() && ui->menu == 0); key(SDL_SCANCODE_F2); break;
        case 1: break;
        case 2: CHECK(ui->menu == RRHK_MENU_HUB); key(SDL_SCANCODE_LEFT); break;     /* the last tile: Quit */
        case 3: key(SDL_SCANCODE_LEFT); key(SDL_SCANCODE_LEFT); break;               /* Help, Restart */
        case 4: key(SDL_SCANCODE_LEFT); break;                                       /* before Restart: not the switch */
        case 5: key(SDL_SCANCODE_RETURN); break;
        case 6: break;
        case 7: CHECK(ui->menu != RRHK_MENU_BUNDLE); close_menus(); stop = true; break;   /* the machine runs again: it stops */
        default: break;
        }
        return;
    }
    if (mode == CASE_START_SWITCH) {     /* the bundle's start: Right then Enter, the game behind never ran */
        switch (step++) {
        case 0: CHECK(ui->menu == RRHK_MENU_BUNDLE && frames == 0); capture_name = "bundle-start.bmp"; break;
        case 1: CHECK(ui->menu == RRHK_MENU_BUNDLE && frames == 0); key(SDL_SCANCODE_RIGHT); key_half(SDL_SCANCODE_RETURN, true); break;
        case 2: CHECK(ui->menu == RRHK_MENU_BUNDLE && !choice_written());   /* Enter pressed and held: nothing yet (review S1) */
                key_half(SDL_SCANCODE_RETURN, false); break;                /* let go: the choice, the loop stops */
        default: CHECK(!"the game should have ended"); close_menus(); stop = true; break;
        }
        return;
    }
    if (mode == CASE_START_PLAY) {       /* Enter on the running game plays it; from F2 afterwards, Esc goes back to the tiles */
        switch (step++) {
        case 0: CHECK(ui->menu == RRHK_MENU_BUNDLE); key(SDL_SCANCODE_RETURN); break;
        case 1: break;
        case 2: CHECK(ui->menu == 0 && !choice_written()); break;
        case 3: break;
        case 4: capture_name = "bundle-play.bmp"; break;     /* the game, with the opening plates shown again */
        case 5: CHECK(frames > 0); key(SDL_SCANCODE_F2); break;
        case 6: break;
        case 7: CHECK(ui->menu == RRHK_MENU_HUB);      /* Quit, Help, Restart, Switch game */
                key(SDL_SCANCODE_LEFT); key(SDL_SCANCODE_LEFT); key(SDL_SCANCODE_LEFT); key(SDL_SCANCODE_LEFT); break;
        case 8: break;
        case 9: key(SDL_SCANCODE_RETURN); break;
        case 10: break;
        case 11: CHECK(ui->menu == RRHK_MENU_BUNDLE); key(SDL_SCANCODE_ESCAPE); break;
        case 12: break;
        case 13: CHECK(ui->menu == RRHK_MENU_HUB && !choice_written()); close_menus(); stop = true; break;
        default: break;
        }
        return;
    }
    if (mode == CASE_START_QUIT) {       /* Esc asks « Quit? »; its No (selected) comes back to the covers; Enter there plays */
        switch (step++) {
        case 0: CHECK(ui->menu == RRHK_MENU_BUNDLE); key(SDL_SCANCODE_ESCAPE); break;
        case 1: break;
        case 2: CHECK(ui->menu == RRHK_MENU_QUIT && frames == 0); key(SDL_SCANCODE_RETURN); break;
        case 3: break;
        case 4: CHECK(ui->menu == RRHK_MENU_BUNDLE && frames == 0 && !choice_written()); key(SDL_SCANCODE_RETURN); break;
        case 5: break;
        case 6: CHECK(ui->menu == 0 && !choice_written()); break;
        case 7: case 8: break;
        case 9: CHECK(frames > 0); stop = true; break;
        default: break;
        }
        return;
    }
    if (mode == CASE_START_KEYS) {       /* nothing else of the kit acts under the start screen; the pad's B and A do */
        switch (step++) {
        case 0: CHECK(ui->menu == RRHK_MENU_BUNDLE);
                key_repeat(SDL_SCANCODE_RIGHT); key_repeat(SDL_SCANCODE_RIGHT);    /* the system's repeats: dropped (review N2) */
                key_half(SDL_SCANCODE_RIGHT, false);                               /* and the key let go */
                key(SDL_SCANCODE_F1); key(SDL_SCANCODE_F2); key(SDL_SCANCODE_F8); key(SDL_SCANCODE_F9); key(SDL_SCANCODE_F12);
                key(SDL_SCANCODE_D); button(SDL_CONTROLLER_BUTTON_GUIDE); button(SDL_CONTROLLER_BUTTON_START); break;
        case 1: case 2: break;
        case 3: CHECK(ui->menu == RRHK_MENU_BUNDLE && frames == 0 && states_written == 0);   /* still the covers, no frame, no state */
                CHECK(!rrhk_options_held());                                          /* every key and button let go is seen let go */
                button(SDL_CONTROLLER_BUTTON_B); break;
        case 4: break;
        case 5: CHECK(ui->menu == RRHK_MENU_QUIT); button(SDL_CONTROLLER_BUTTON_A); break;   /* « Quit? »: No */
        case 6: break;
        case 7: CHECK(ui->menu == RRHK_MENU_BUNDLE && frames == 0);                          /* back on the covers */
                button(SDL_CONTROLLER_BUTTON_A); break;     /* still the running game (the repeats moved nothing): it plays */
        case 8: break;
        case 9: CHECK(ui->menu == 0 && !choice_written()); break;
        case 10: case 11: break;
        case 12: CHECK(frames > 0 && states_written == 0); stop = true; break;
        default: break;
        }
        return;
    }
    if (mode == CASE_QUIT_KEYS) {        /* « Quit? » asked from the start screen holds the kit too (review B1b) */
        switch (step++) {
        case 0: CHECK(ui->menu == RRHK_MENU_BUNDLE); key(SDL_SCANCODE_ESCAPE); break;
        case 1: break;
        case 2: CHECK(ui->menu == RRHK_MENU_QUIT);
                key(SDL_SCANCODE_F8); key(SDL_SCANCODE_F9); key(SDL_SCANCODE_F2); key(SDL_SCANCODE_F1); key(SDL_SCANCODE_F12);
                key(SDL_SCANCODE_D); button(SDL_CONTROLLER_BUTTON_GUIDE); button(SDL_CONTROLLER_BUTTON_START);
                button(SDL_CONTROLLER_BUTTON_BACK); break;
        case 3: case 4: break;
        case 5: CHECK(ui->menu == RRHK_MENU_QUIT && frames == 0 && states_written == 0 && resets == 0 && !rrhk_options_held());
                key(SDL_SCANCODE_RETURN); break;                                   /* No (selected): back to the covers */
        case 6: break;
        case 7: CHECK(ui->menu == RRHK_MENU_BUNDLE && frames == 0 && !choice_written()); key(SDL_SCANCODE_RETURN); break;   /* play */
        case 8: break;
        case 9: CHECK(ui->menu == 0 && !choice_written()); break;
        case 10: case 11: break;
        case 12: CHECK(frames > 0 && states_written == 0 && resets == 0); stop = true; break;
        default: break;
        }
        return;
    }
    if (mode == CASE_START_FAIL) {       /* a choice that cannot be written: said on the screen, which stays; nothing runs */
        switch (step++) {
        case 0: CHECK(ui->menu == RRHK_MENU_BUNDLE); button(SDL_CONTROLLER_BUTTON_DPAD_RIGHT); button(SDL_CONTROLLER_BUTTON_A); break;
        case 1: break;
        case 2: CHECK(ui->menu == RRHK_MENU_BUNDLE && frames == 0 && !choice_written()); capture_name = "bundle-failed.bmp"; break;
        case 3: button(SDL_CONTROLLER_BUTTON_DPAD_LEFT); button(SDL_CONTROLLER_BUTTON_A); break;   /* the game shown: it plays */
        case 4: break;
        case 5: CHECK(ui->menu == 0); break;
        case 6: case 7: break;
        case 8: CHECK(frames > 0); stop = true; break;
        default: break;
        }
        return;
    }
    switch (step++) {
    case 0: {
        CHECK(rrhk_bundle_offered() && ui->menu == 0);      /* no start screen without RETRO_RECOMP_BUNDLE_START */
        /* the kit's settings live in the folder the launcher named (RETRO_RECOMP_HOME): the single game's own (review S2) */
        const char *home = getenv("RETRO_RECOMP_HOME");
        static wchar_t want[32768];
        CHECK(home && rr_from_utf8(home, want, 32768));
        CHECK(rrhk_base_file() && !wcsncmp(rrhk_base_file(), want, wcslen(want)));
        trigger(32000);                                   /* R2 pulled in play: held for the combinations */
        key(SDL_SCANCODE_F2);
        break;
    }
    case 1: break;
    case 2: CHECK(ui->menu == RRHK_MENU_HUB); key(SDL_SCANCODE_LEFT); break;         /* Quit, the last tile */
    case 3: key(SDL_SCANCODE_LEFT); key(SDL_SCANCODE_LEFT); break;                   /* Help, Restart */
    case 4: key(SDL_SCANCODE_LEFT); break;                                           /* Switch game, just before Restart */
    case 5: capture_name = "bundle-tiles.bmp"; break;
    case 6: key(SDL_SCANCODE_RETURN); break;
    case 7: break;
    case 8: CHECK(ui->menu == RRHK_MENU_BUNDLE); capture_name = "bundle-list.bmp";
            trigger(0); break;                            /* R2 let go on the covers (review N1) */
    case 9: CHECK(ui->menu == RRHK_MENU_BUNDLE && !rrhk_options_held());   /* the tile's Enter let go here, R2 too: nothing held */
            key(SDL_SCANCODE_ESCAPE); break;                                 /* Esc: back to the tiles */
    case 10: break;
    case 11: CHECK(ui->menu == RRHK_MENU_HUB && !choice_written()); key(SDL_SCANCODE_RETURN); break;   /* the same tile again */
    case 12: break;
    case 13: CHECK(ui->menu == RRHK_MENU_BUNDLE); key(SDL_SCANCODE_RETURN); break;   /* Enter on the running game */
    case 14: break;
    case 15: CHECK(ui->menu == RRHK_MENU_HUB && !choice_written()); key(SDL_SCANCODE_RETURN); break;
    case 16: break;
    case 17: CHECK(ui->menu == RRHK_MENU_BUNDLE);         /* the second of three: Left 1, 1 (the first stops), Right 2, 3, 3, Up 2 */
             key(SDL_SCANCODE_LEFT); key(SDL_SCANCODE_LEFT); key(SDL_SCANCODE_RIGHT); key(SDL_SCANCODE_RIGHT);
             key(SDL_SCANCODE_DOWN); key(SDL_SCANCODE_UP); break;
    case 18: break;
    case 19: CHECK(ui->menu == RRHK_MENU_BUNDLE);         /* Home 1, Page Down 3 (the last), Left 2, End 3: the third, no cover */
             key(SDL_SCANCODE_HOME); key(SDL_SCANCODE_PAGEDOWN); key(SDL_SCANCODE_LEFT); key(SDL_SCANCODE_END);
             capture_name = "bundle-label.bmp"; break;
    case 20: break;
    case 21: {
        static const char *const keys[] = {"D-pad: choose | A: play | B: quit", "Left/Right: choose | Enter: play | Esc: quit",
                                           "D-pad: choose | A: switch | B: back", "Left/Right: choose | Enter: switch | Esc: back"};
        static const char *const languages[] = {"en", "fr", "it", "es", "de"};
        const int english = rr_language_get();
        rr_language_set(rr_language_from_code("fr")); CHECK(!strcmp(rr_tr("Switch game"), "Changer de jeu"));
        CHECK(!strcmp(rr_tr("Last played"), "Derniere partie") && !strcmp(rr_tr("%d games"), "%d jeux"));
        rr_language_set(rr_language_from_code("de")); CHECK(!strcmp(rr_tr("Switch game"), "Spiel wechseln"));
        CHECK(!strcmp(rr_tr("(playing)"), "(laeuft)"));
        rr_language_set(rr_language_from_code("it")); CHECK(!strcmp(rr_tr("Switch game"), "Cambia gioco"));
        rr_language_set(rr_language_from_code("es")); CHECK(!strcmp(rr_tr("Switch game"), "Cambiar de juego"));
        for (int l = 0; l < 5; ++l) {          /* one row of keys, drawn as key caps (wider, the kit would narrow it into plain text) */
            rr_language_set(rr_language_from_code(languages[l]));
            for (int k = 0; k < 4; ++k) {
                CHECK(rr_menu_hints_width(keys[k]) <= 228);
                if (l) CHECK(strcmp(rr_tr(keys[k]), keys[k]) != 0);
            }
        }
        rr_language_set(english);
        key(SDL_SCANCODE_RETURN);                                                    /* the loop stops in this iteration */
        break;
    }
    case 22: case 23: case 24: case 25: CHECK(!"the game should have ended"); close_menus(); stop = true; break;
    default: break;
    }
}
static void frame_start(void *window, void *renderer) { (void)window; (void)renderer; script(); }

static RrhkMachine machine = {
    .ini_section = L"TestBundle", .console_name = "Test bundle", .table_players = 1, .players = players,
    .actions = actions, .action_count = ACTIONS, .up = A_UP, .down = A_DOWN, .left = A_LEFT, .right = A_RIGHT, .start = A_FIRE,
    .max_width = PIC_W, .max_height = PIC_H, .frame_seconds = 1.0 / 60.0,
    .reset = reset, .run_frame = run_frame, .pause = pause_machine, .pixels = pixels,
    .visible_width = width, .visible_height = height, .raster_height = height, .display_width = width,
    .audio = audio, .interpreted = zero, .audio_interpreted = zero,
    .state_path = state_path, .state_ready = state_ready, .state_file = state_file,
    .frame_start = frame_start, .before_present = before_present, .native_caption = RRHK_CORE_CAPTION};
const RrhkMachine *rrhk_adapter(void) { return &machine; }

/* ---- `checks home <folder>`: where a game keeps its files (native/hostkit/hostkit_home.h; bundle review S2) ---- */
static void put(const char *name, const char *value) {
#ifdef _WIN32
    _putenv_s(name, value ? value : "");
#else
    if (value) setenv(name, value, 1); else unsetenv(name);
#endif
}
static bool home_is(const wchar_t *want) {
    static wchar_t got[32768];
    return rr_home_directory(got, 32768) && !wcscmp(got, want);
}
static int home_checks(const char *folder) {
    static wchar_t exe[32768], wide[32768];
    char text[4200], base[4200];
    CHECK(rr_executable_directory(exe, 32768));
    CHECK(rr_from_utf8(folder, wide, 32768));
    put("RETRORECOMP_HOST_TEST_FRAMES", NULL);
    put("RETRO_RECOMP_HOME", NULL);
    CHECK(home_is(exe));                                            /* no variable: the executable's folder, as always */
    put("RETRO_RECOMP_HOME", folder);
    CHECK(home_is(wide));                                           /* the bundle's folder */
    snprintf(text, sizeof text, "%s%s%s", folder, RR_SLASH, RR_SLASH);
    put("RETRO_RECOMP_HOME", text);
    CHECK(home_is(wide));                                           /* its separators at the end are dropped */
    put("RETRO_RECOMP_HOME", "datas");
    CHECK(home_is(exe));                                            /* a relative path is ignored */
    snprintf(text, sizeof text, "%s%smissing", folder, RR_SLASH);
    put("RETRO_RECOMP_HOME", text);
    CHECK(home_is(exe));                                            /* a folder that does not exist is ignored */
    put("RETRO_RECOMP_HOME", folder);
    put("RETRORECOMP_HOST_TEST_FRAMES", "5");
    CHECK(home_is(exe));                                            /* a test run never reads a player's datas */
    put("RETRORECOMP_HOST_TEST_FRAMES", NULL);
    snprintf(text, sizeof text, "%s%s", folder, RR_SLASH);
    CHECK(rr_home_base_utf8(base, sizeof base) && !strcmp(base, text));   /* the players' UTF-8 form ends with a separator */
#ifdef _WIN32
    put("RETRO_RECOMP_HOME", "C:\\");
    CHECK(home_is(L"C:\\"));                                        /* a drive's root keeps its separator */
#else
    put("RETRO_RECOMP_HOME", "/");
    CHECK(home_is(L"/"));
#endif
    put("RETRO_RECOMP_HOME", NULL);
    if (failures) { fprintf(stderr, "%d of %d checks failed\n", failures, checks); return 1; }
    printf("PASS: %d checks\n", checks);
    return 0;
}

int main(int argc, char **argv) {
    SDL_SetMainReady();
    if (argc >= 3 && !strcmp(argv[1], "home")) return home_checks(argv[2]);
    static const char *const cases[] = {"refused", "offered", "start-switch", "start-play", "start-quit", "start-keys", "start-fail",
                                        "quit-keys"};
    const bool bundled = argc >= 2 && !strcmp(argv[1], "bundle");
    if (bundled) {
        if (argc < 5) return 2;
        mode = -1;
        for (int i = 0; i < 8; ++i) if (!strcmp(argv[4], cases[i])) mode = i;     /* refused: the plain script, no tile */
        if (mode < 0) return 2;
        snprintf(choice_path, sizeof choice_path, "%s.choice", argv[2]);
        remove(choice_path);
        remove("fake-quick.state");
        snprintf(third_id, sizeof third_id, "%s", argc >= 6 ? argv[5] : "");
        put("RETRO_RECOMP_BUNDLE", argv[2]); put("RETRO_RECOMP_BUNDLE_GAME", argv[3]);
    }
    const bool started = getenv("RETRO_RECOMP_BUNDLE_START") != NULL, raised = getenv("RETRO_RECOMP_BUNDLE_RAISE") != NULL;
    for (int i = 0; i < PIC_W * PIC_H; ++i) picture[i] = 0xff203040u;
    CHECK(rrhk_main(&machine, "Bundle", 2) == 0);
    /* the launcher's one-time variables are taken out once read: a game that starts itself again does not see them */
    if (started) { const char *v = getenv("RETRO_RECOMP_BUNDLE_START"); CHECK(!v || !v[0]); }
    if (raised) { const char *v = getenv("RETRO_RECOMP_BUNDLE_RAISE"); CHECK(!v || !v[0]); }
    remove("fake-quick.state");
    if (mode == CASE_OFFERED || mode == CASE_START_SWITCH) {
        CHECK(step == (mode == CASE_OFFERED ? 22 : 3));     /* the loop ended at the choice, not by the script's stop */
        char text[128] = "";
        FILE *f = fopen(choice_path, "rb");
        CHECK(f != NULL);
        if (f) { size_t n = fread(text, 1, sizeof text - 1, f); text[n] = 0; fclose(f); }
        CHECK(!strncmp(text, third_id, 64) && text[64] == '\n');
        CHECK(resets == 0);
        if (mode == CASE_OFFERED) CHECK(list_cover > 100 && label_cover == 0);     /* its cover at full light, then dimmed */
        else CHECK(start_cover > 100 && frames == 0);
    } else {
        CHECK(step >= (mode == CASE_START_PLAY ? 14 : mode == CASE_START_QUIT ? 10 : mode == CASE_START_KEYS || mode == CASE_QUIT_KEYS ? 13 : 8));
        CHECK(states_written == 0);
        CHECK(!choice_written());
    }
    SDL_Quit();
    if (failures) { fprintf(stderr, "%d of %d checks failed\n", failures, checks); return 1; }
    printf("PASS: %d checks\n", checks);
    return 0;
}
