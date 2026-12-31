/* Neo Geo adapter: the machine contract of the host kit over the rr16_*
 * functions of the Neo Geo host, plus the machine's own options (enhanced
 * mode, F11's MVS/AES or Arcade/Home) and the test snapshot of its UI harness. Original RetroRecomp
 * code: MIT; the linked engine keeps its own terms. */
#ifndef SDL_MAIN_HANDLED
#define SDL_MAIN_HANDLED
#endif
#include <SDL.h>
#include <stdlib.h>
#include <string.h>
#include "retro_console16.h"
#include "console16_state.h"
#include "retro_menu.h"
#include "retro_keyboard.h"
#include "display_settings.h"
#include "neogeo_fixmask.h"
#include "hostkit/hostkit.h"
#include "hostkit/words/ng.inc"   /* its own game-menu words (rr_words_add) */

/* TEST is last, so that the keys a player saved for the first ten rows keep their place. */
enum { A, B, C, D, START, COIN, UP, DOWN, LEFT, RIGHT, TEST, ACTIONS };
static const RrhkAction actions[ACTIONS] = {
    {"A", L"A", 16, RRHK_FACE, 0, {SDL_SCANCODE_S, SDL_SCANCODE_KP_8}, {SDL_CONTROLLER_BUTTON_A, SDL_CONTROLLER_BUTTON_A}, NULL, SDLK_w},
    {"B", L"B", 32, RRHK_FACE, 0, {SDL_SCANCODE_D, SDL_SCANCODE_KP_9}, {SDL_CONTROLLER_BUTTON_B, SDL_CONTROLLER_BUTTON_B}, NULL, SDLK_x},
    {"C", L"C", 64, RRHK_FACE, 0, {SDL_SCANCODE_F, SDL_SCANCODE_KP_6}, {SDL_CONTROLLER_BUTTON_X, SDL_CONTROLLER_BUTTON_X}, NULL, SDLK_c},
    {"D", L"D", 128, RRHK_FACE, 0, {SDL_SCANCODE_E, SDL_SCANCODE_KP_4}, {SDL_CONTROLLER_BUTTON_Y, SDL_CONTROLLER_BUTTON_Y}, NULL, SDLK_v},
    {"Start", L"Start", 256, RRHK_SYSTEM, 0, {SDL_SCANCODE_RETURN, SDL_SCANCODE_KP_ENTER}, {SDL_CONTROLLER_BUTTON_START, SDL_CONTROLLER_BUTTON_START}},
    {"Coin", L"Coin", 512, RRHK_SYSTEM, 0, {SDL_SCANCODE_LSHIFT, SDL_SCANCODE_KP_0}, {SDL_CONTROLLER_BUTTON_BACK, SDL_CONTROLLER_BUTTON_BACK}},
    {"Up", L"Up", 1, RRHK_DIR, 0, {SDL_SCANCODE_UP, SDL_SCANCODE_KP_5}, {SDL_CONTROLLER_BUTTON_DPAD_UP, SDL_CONTROLLER_BUTTON_DPAD_UP}},
    {"Down", L"Down", 2, RRHK_DIR, 0, {SDL_SCANCODE_DOWN, SDL_SCANCODE_KP_2}, {SDL_CONTROLLER_BUTTON_DPAD_DOWN, SDL_CONTROLLER_BUTTON_DPAD_DOWN}},
    {"Left", L"Left", 4, RRHK_DIR, 0, {SDL_SCANCODE_LEFT, SDL_SCANCODE_KP_1}, {SDL_CONTROLLER_BUTTON_DPAD_LEFT, SDL_CONTROLLER_BUTTON_DPAD_LEFT}},
    {"Right", L"Right", 8, RRHK_DIR, 0, {SDL_SCANCODE_RIGHT, SDL_SCANCODE_KP_3}, {SDL_CONTROLLER_BUTTON_DPAD_RIGHT, SDL_CONTROLLER_BUTTON_DPAD_RIGHT}},
    /* The cabinet's Test button (REG_SYSTYPE bit 7: the BIOS system menu, the soft DIP switches), named as on the cabinet and in the BIOS
     * menu, not translated, as the Test row of the arcade boards: key 0 as there, no pad button until the player binds one. Console AES has none. */
    {"Test", L"Test", 1024, RRHK_SYSTEM, 0, {SDL_SCANCODE_0, 0}, {SDL_CONTROLLER_BUTTON_INVALID, SDL_CONTROLLER_BUTTON_INVALID}}};

/* Autofire counts guest frames; a reset or a load forgets held buttons. */
void rr16_host_discontinuity(void) { rrhk_autofire_reset(); }

/* Multiplayer (native/hostkit/hostkit_session.h): the snapshot of the whole machine (native/neogeo_state.c), its digest, what a frame
 * may do outside the guest, and the clock of the match. */
size_t rr_ng_snap_bound(void);
size_t rr_ng_snap_save(void *buffer, size_t capacity);
bool rr_ng_snap_load(const void *buffer, size_t size);
uint64_t rr_ng_digest(void);
void rr_ng_side_effects(bool allowed);
void rr_ng_session_clock(uint64_t clock);
size_t rr_ng_session_save(void *out, size_t capacity);
bool rr_ng_session_save_put(const void *in, size_t size);
bool rr_ng_session_save_commit(void);
bool rr_ng_persist_held(void);
bool rr_ng_persist_aside(void);
static unsigned save_notice(void) { return rr_ng_persist_held() ? RRHK_SAVE_IN_USE : rr_ng_persist_aside() ? RRHK_SAVE_ASIDE : 0; }

static void settings_loaded(RrhkUi *ui) {
    rr_ng_set_enhanced(rr_ini_int(L"NeoGeo.Runtime", L"enhanced", rr_ng_enhanced() ? 1 : 0, ui->ini_file) == 1);
}
/* The host's F11 in a session (session ABI 9): the machine it chose, saved for its next start; the match starts again for everyone
 * in it (a game cannot change machine in the middle of a run, nor relaunch its own process inside a match). -1: none. */
static int session_system = -1;

/* The game's machine, and the one F11 changes to. Home is the arcade board held in Home by the program (retrorecomp/neogeo_home.py):
 * where the BIOS supports it F11 has Arcade and Home, elsewhere Arcade and the console AES. Never three places. */
enum { MVS, AES, HOME };
static const char *const system_names[] = {"mvs", "aes", "home"};
static int running_system(void) { return rr_ng_home() ? HOME : rr_ng_aes() ? AES : MVS; }
static int chosen_system(void) { return session_system >= 0 ? session_system : running_system(); }
static int other_system(int system) { return system != MVS ? MVS : rr_ng_home_available() ? HOME : AES; }

/* The run-changing values of this PC (session ABI 6), which the host sends to every seat and locks for the match: the clock mode
 * ("clock=enhanced": the boost, 24 MHz and 381 sprites, or "clock=standard") and the machine ("system=mvs", "system=aes" or "system=home"). */
static size_t session_options(char *out, size_t capacity) {
    char text[48];
    const int n = snprintf(text, sizeof text, "clock=%s\nsystem=%s", rr_ng_enhanced() ? "enhanced" : "standard", system_names[chosen_system()]);
    if (n <= 0 || (size_t)n > capacity) return 0;
    memcpy(out, text, (size_t)n);
    return (size_t)n;
}
/* The host's values at SETUP, before frame 0. The clock mode is applied here. A machine is not: MVS and AES boot different
 * firmware, Home is held from the first instruction, and a game that started in the other one cannot change in the middle of a session, so the seat refuses the match naming
 * "system" (the player switches with F11 outside the match, which restarts the game). */
static bool session_option(const char *key, const char *value) {
    if (!strcmp(key, "clock") && (!strcmp(value, "enhanced") || !strcmp(value, "standard"))) {
        rr_ng_set_enhanced(value[0] == 'e');
        return true;
    }
    if (!strcmp(key, "system")) return !strcmp(value, system_names[running_system()]);
    return false;
}

static void option_rows(int slot, RrhkOptionRows *rows) {
    if (slot == 0)
        rrhk_option_row_run(rows, SDL_SCANCODE_F5, RR_ICON_ROW_SPRITE, "%s",
                             rr_tr(rr_ng_enhanced() ? "F5 Enhanced Neo Geo: ON" : "F5 Enhanced Neo Geo: OFF"));
    else
        rrhk_option_row_run(rows, SDL_SCANCODE_F11, RR_ICON_ROW_COIN, "%s", rr_ng_home_available() ?
            rr_tr(rr_ng_home() ? "F11 Home -> Arcade (restart)" : "F11 Arcade -> Home (restart)") : rr_ng_arcade_only() ? rr_tr("F11 Arcade Only") : !rr_ng_aes_available() ?
            rr_tr("F11 AES: BIOS neo-epo.bin required") : rr_ng_aes() ? rr_tr("F11 Console AES -> Arcade MVS (restart)") :
            rr_tr("F11 Arcade MVS -> Console AES (restart)"));
}

static void help_rows(RrhkHelp *help) {
    rrhk_help_fkey(help, 5, 0, "Enhanced", rr_ng_enhanced() ? "ON" : "OFF");
    if (rr_ng_home_available() || !rr_ng_arcade_only())      /* an arcade-only cartridge: the key only says so, it is dim */
        rrhk_help_fkey(help, 11, 0, rr_ng_home_available() ? rr_ng_home() ? "Home -> Arcade" : "Arcade -> Home" : !rr_ng_aes_available() ? "AES: no BIOS" : rr_ng_aes() ? "AES -> Arcade" : "Arcade -> AES", NULL);
}


static bool coin_slot(void) { return !rr_ng_aes(); }     /* the F1 page's « Coins: » line: an MVS only (G11) */

static bool key_event(RrhkUi *ui, SDL_Scancode key, bool *running) {
    if (key == SDL_SCANCODE_F11) {
        if (rr_ng_arcade_only() && !rr_ng_home_available()) {
            rrhk_notice(rr_tr("F11 Arcade Only"), 2500);
        } else if (rr_ng_home_available() || rr_ng_aes_available()) {
            const int next = other_system(chosen_system());
            /* base-only (docs/HOST_KIT.md D36): neogeo_main.c reads it from the base file before the kit starts. One key for the
             * folder's games, 1 = the console side, whatever each game has there (Home or AES). */
            if (rrhk_base_write_ready() && rr_display_save(rrhk_base_file(), ui->data_dir, L"NeoGeo.Runtime", L"aes", next != MVS)) {
                /* The host in a match: the session starts the match again in the other machine (a guest never gets here: the
                 * kit refuses the key). Alone: this game restarts itself in it. */
                if (rrhk_session_active()) session_system = next;
                else if (rr_ng_request_mode_restart()) *running = false;
                else rr_display_save(rrhk_base_file(), ui->data_dir, L"NeoGeo.Runtime", L"aes", next == MVS);      /* not started: this mode stays */
            } else rrhk_notice("Config unavailable", 2500);
        } else rrhk_notice("AES requires neo-epo.bin in your BIOS archive. Regenerate this game.", 5000);
        return true;
    }
    if (key == SDL_SCANCODE_F5) {
        rr_ng_set_enhanced(!rr_ng_enhanced());
        rrhk_notice(rr_ng_enhanced() ? rrhk_tr("Enhanced Neo Geo: ON", "Neo Geo amelioree : OUI") :
                                       rrhk_tr("Enhanced Neo Geo: OFF", "Neo Geo amelioree : NON"), 1800);
        if (!rrhk_write_ready() || !rr_display_save(ui->ini_file, ui->data_dir, L"NeoGeo.Runtime", L"enhanced", rr_ng_enhanced() ? 1 : 0))
            snprintf(ui->status, sizeof(ui->status), "%s", rrhk_tr("Config unavailable", "Config inaccessible"));
        return true;
    }
    return false;
}

static void before_frame(const RrhkAudioProbe *audio, uint64_t input_frame) {
    (void)input_frame;
    rr_ng_audio_queue_probe(audio->audio_playing, audio->audio_queued, audio->audio_rate, audio->audio_period);
}
static void before_present(SDL_Renderer *renderer) { rr_ng_ui_test_present(renderer); }
static int players(void) { return 2; }

/* The picture shown: the frame itself, but for the 8-pixel band of a fix-layer edge mask the detector has latched as a
 * coloured overscan band (neogeo_fixmask.h), painted black in a copy. rr16_pixels() - what the validation hashes, the
 * reference runs and the checks read - is never touched. */
static const uint32_t *view_pixels(void) {
    static uint32_t view[RR16_WIDTH * RR16_HEIGHT];
    return rr_ng_fixmask_view(&rr_ng_fix_mask, rr16_pixels(), view);
}

/* Only the explicit test event harness calls this read-only observation. */
void rr_ng_ui_snapshot(FILE *file, const char *label, void *window) {
    const RrhkUi *ui = rrhk_ui();
    SDL_Window *win = window; int width, height; SDL_GetWindowSize(win, &width, &height);
    fprintf(file, "{\"label\":"); rr_ng_test_json(file, label);
    fprintf(file, ",\"frame\":%u,\"menu\":%d,\"player\":%d,\"row\":%d,\"gamepad_page\":%d,\"capturing\":%d,"
        "\"filter\":%d,\"display_mode\":%d,\"fullscreen\":%s,\"french\":%d,\"autofire\":%d,\"width\":%d,\"height\":%d,\"title\":",
        rr_ng_frame_index(), ui->menu, ui->player, ui->row, ui->gamepad_page, ui->capturing,
        ui->filter, ui->fullscreen, (SDL_GetWindowFlags(win) & SDL_WINDOW_FULLSCREEN) ? "true" : "false", ui->language, ui->autofire, width, height);
    rr_ng_test_json(file, SDL_GetWindowTitle(win)); fprintf(file, ",\"version\":"); rr_ng_test_json(file, rr_menu_build_label());
    fprintf(file, ",\"enhanced_mode\":%s,\"machine_mode\":\"%s\",\"aes_available\":%s", rr_ng_enhanced() ? "true" : "false", system_names[running_system()], rr_ng_aes_available() ? "true" : "false");
    if (rr_ng_home_available()) fprintf(file, ",\"home_available\":true");
    fprintf(file, ",\"status\":"); rr_ng_test_json(file, ui->status);
    fprintf(file, ",\"pads\":[%u,%u],\"controllers\":[%s,%s],\"keyboard\":[",
        rrhk_pad_word(0, rr16_input_frame()), rrhk_pad_word(1, rr16_input_frame()), ui->pads[0] ? "true" : "false", ui->pads[1] ? "true" : "false");
    for (int p = 0; p < 2; ++p) { fprintf(file, "%s[", p ? "," : ""); for (int a = 0; a < ACTIONS; ++a) fprintf(file, "%s%d", a ? "," : "", ui->keys[p][a]); fprintf(file, "]"); }
    fprintf(file, "],\"key_labels\":[");
    for (int a = 0; a < 4; ++a) { if (a) fputc(',', file); rr_ng_test_json(file, rr_keyboard_name(ui->keys[0][a])); }
    fprintf(file, "],\"gamepad\":[");
    for (int p = 0; p < 2; ++p) { fprintf(file, "%s[", p ? "," : ""); for (int a = 0; a < ACTIONS; ++a) fprintf(file, "%s%d", a ? "," : "", ui->buttons[p][a]); fprintf(file, "]"); }
    fprintf(file, "]}\n"); fflush(file);
}

const RrhkMachine *rrhk_adapter(void) {
    static RrhkMachine machine;
    if (!machine.actions) {
        machine = (RrhkMachine){
            .ini_section = RR16_SECTION, .console_name = RR16_CONSOLE,
            .crt_style = RRHK_CRT_ARCADE, .arcade = true,          /* D35: an arcade monitor's look when the CRT is chosen */
            .table_players = 2, .players = players,
            .actions = actions, .action_count = ACTIONS,
            .up = UP, .down = DOWN, .left = LEFT, .right = RIGHT, .start = START,
            .max_width = RR16_WIDTH, .max_height = RR16_HEIGHT, .frame_seconds = RR16_FRAME_SECONDS,
            .reset = rr16_reset, .run_frame = rr16_frame, .pause = rr16_pause,
            .pixels = view_pixels, .visible_width = rr16_visible_width, .visible_height = rr16_visible_height,
            .raster_height = rr16_raster_height, .display_width = rr16_visible_width,
            .audio = rr16_audio, .interpreted = rr16_interpreted, .audio_interpreted = rr16_audio_interpreted,
            .state_path = rr16_state_path, .state_ready = rr16_state_ready, .state_file = rr16_state_file, .resume = true,
            .input_frame = rr16_input_frame,
            .settings_loaded = settings_loaded, .option_rows = option_rows, .help_rows = help_rows,
            .key_event = key_event, .coin_slot = coin_slot,
            .words = RR_WORDS_NG_ROWS, .word_count = RR_WORDS_NG_COUNT,
            .snap_bound = rr_ng_snap_bound, .snap_save = rr_ng_snap_save, .snap_load = rr_ng_snap_load,
            .digest = rr_ng_digest, .side_effects = rr_ng_side_effects, .session_begin = rr_ng_session_clock,
            .session_option = session_option, .session_options = session_options,
            .session_save = rr_ng_session_save, .session_save_put = rr_ng_session_save_put,
            .session_save_commit = rr_ng_session_save_commit, .save_notice = save_notice,
            .frame_limit = rr16_host_frame_limit, .frame_start = rr16_host_test_tick,
            .before_frame = before_frame, .cost_enabled = rr_ng_performance_enabled, .cost = rr_ng_host_cost,
            .before_present = before_present, .finished = rr_ng_host_timing,
        };
    }
    return &machine;
}

int rr16_sdl_main(const char *title, int scale) { return rrhk_main(rrhk_adapter(), title, scale); }
