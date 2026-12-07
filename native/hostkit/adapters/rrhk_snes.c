/* Super Nintendo adapter: the machine contract of the host kit over the rr16_*
 * functions of the Super Nintendo backend. Original RetroRecomp code: MIT; the
 * linked engine keeps its own terms. */
#ifndef SDL_MAIN_HANDLED
#define SDL_MAIN_HANDLED
#endif
#include <SDL.h>
#include "retro_console16.h"
#include "console16_state.h"
#include "retro_menu.h"
#include "hostkit/hostkit.h"
#include "display_settings.h"

enum { A, B, X, Y, L, R, SELECT, START, UP, DOWN, LEFT, RIGHT, ACTIONS };
static const RrhkAction actions[ACTIONS] = {
    {"A", L"A", 256, RRHK_FACE, 0, {SDL_SCANCODE_S, SDL_SCANCODE_KP_8}, {SDL_CONTROLLER_BUTTON_A, SDL_CONTROLLER_BUTTON_A}, NULL, SDLK_w},
    {"B", L"B", 1, RRHK_FACE, 0, {SDL_SCANCODE_D, SDL_SCANCODE_KP_9}, {SDL_CONTROLLER_BUTTON_B, SDL_CONTROLLER_BUTTON_B}, NULL, SDLK_x},
    {"X", L"X", 512, RRHK_FACE, 0, {SDL_SCANCODE_E, SDL_SCANCODE_KP_0}, {SDL_CONTROLLER_BUTTON_X, SDL_CONTROLLER_BUTTON_X}, NULL, SDLK_a},
    {"Y", L"Y", 2, RRHK_FACE, 0, {SDL_SCANCODE_R, SDL_SCANCODE_KP_PERIOD}, {SDL_CONTROLLER_BUTTON_Y, SDL_CONTROLLER_BUTTON_Y}, NULL, SDLK_s},
    {"L", L"L", 1024, RRHK_SYSTEM, 0, {SDL_SCANCODE_F, SDL_SCANCODE_KP_DIVIDE}, {SDL_CONTROLLER_BUTTON_LEFTSHOULDER, SDL_CONTROLLER_BUTTON_LEFTSHOULDER}, NULL, SDLK_q},
    {"R", L"R", 2048, RRHK_SYSTEM, 0, {SDL_SCANCODE_T, SDL_SCANCODE_KP_MULTIPLY}, {SDL_CONTROLLER_BUTTON_RIGHTSHOULDER, SDL_CONTROLLER_BUTTON_RIGHTSHOULDER}, NULL, SDLK_e},
    {"Select", L"Select", 4, RRHK_SYSTEM, 0, {SDL_SCANCODE_LSHIFT, SDL_SCANCODE_KP_4}, {SDL_CONTROLLER_BUTTON_BACK, SDL_CONTROLLER_BUTTON_BACK}},
    {"Start", L"Start", 8, RRHK_SYSTEM, 0, {SDL_SCANCODE_RETURN, SDL_SCANCODE_KP_7}, {SDL_CONTROLLER_BUTTON_START, SDL_CONTROLLER_BUTTON_START}},
    {"Up", L"Up", 16, RRHK_DIR, 0, {SDL_SCANCODE_UP, SDL_SCANCODE_KP_5}, {SDL_CONTROLLER_BUTTON_DPAD_UP, SDL_CONTROLLER_BUTTON_DPAD_UP}},
    {"Down", L"Down", 32, RRHK_DIR, 0, {SDL_SCANCODE_DOWN, SDL_SCANCODE_KP_2}, {SDL_CONTROLLER_BUTTON_DPAD_DOWN, SDL_CONTROLLER_BUTTON_DPAD_DOWN}},
    {"Left", L"Left", 64, RRHK_DIR, 0, {SDL_SCANCODE_LEFT, SDL_SCANCODE_KP_1}, {SDL_CONTROLLER_BUTTON_DPAD_LEFT, SDL_CONTROLLER_BUTTON_DPAD_LEFT}},
    {"Right", L"Right", 128, RRHK_DIR, 0, {SDL_SCANCODE_RIGHT, SDL_SCANCODE_KP_3}, {SDL_CONTROLLER_BUTTON_DPAD_RIGHT, SDL_CONTROLLER_BUTTON_DPAD_RIGHT}}};

static void help_controls(RrhkUi *ui, const RrhkMenuCtx *ctx, int y) {
    (void)ui;
    if (RR16_GUN) {
        rrhk_menu_line(ctx, y, rrhk_tr("Mouse: aim | Left: fire", "Souris : viser | Gauche : tirer"));
        rrhk_menu_line(ctx, y + RR_MENU_LINE, RR16_GUN == RR_GUN_SCOPE ? rrhk_tr("Right: cursor | Middle/Enter: gun pause", "Droit : curseur | Milieu/Entree : pause gun") :
            rrhk_tr("Enter Start; Shift Select", "Entree Start; Maj Select"));
    } else {
        rrhk_menu_line(ctx, y, rrhk_tr("Arrows + S/D/E/R; F/T shoulders", "Fleches + S/D/E/R; F/T gachettes"));
        rrhk_menu_line(ctx, y + RR_MENU_LINE, rrhk_tr("Enter Start; Shift Select", "Entree Start; Maj Select"));
    }
    rrhk_help_sound_line(ctx, y + 2 * RR_MENU_LINE);
}

/* Defined by the Super Nintendo backend (snes_backend.c), declared here: the shared 16-bit header is not this machine's. */
uint64_t rr16_compiled_unobserved(void);
uint64_t rr16_audio_compiled_unobserved(void);
unsigned rr16_save_notice(void);

/* RAM code compiled at a position no scan has seen executing (either CPU): said in the help beside the interpreter-fallback
 * lines, only when there is some. The window title belongs to the shell and is not changed here. */
static void help_lines(int slot, const char **lines, int *count) {
    if (slot == 1 && (rr16_compiled_unobserved() || rr16_audio_compiled_unobserved()))
        lines[(*count)++] = rrhk_tr("RAM code: compiled, not observed", "Code en RAM : compile, non observe");
}

/* A save file the game could not use never stops it: it is set aside and the game starts blank; the player is told once. */
static void before_frame(const RrhkAudioProbe *audio, uint64_t input_frame) {
    static bool said;
    (void)audio; (void)input_frame;
    if (said) return;
    said = true;
    unsigned state = rr16_save_notice();
    if (state == 1) rrhk_notice(rr_tr("Save unreadable: set aside"), 6000);
    else if (state == 2) rrhk_notice(rr_tr("Save unreadable: saving is off"), 6000);
}

/* A game on the converter's list of Super Multitap games reads the pads 3 and 4 in a session of three or four seats, through a tap in
 * console port 2 (snes_backend.c, RR_SN_MULTITAP); the others two pads. */
int rr16_snes_players(void);
bool rr16_snes_multitap(void);
void rr16_snes_plug_multitap(bool plug);
void rr16_snes_extra_pads(uint16_t third, uint16_t fourth);
uint64_t rr16_snes_frame(void);
static int players(void) { return rr16_snes_players(); }
void rr_msu1_leave_out(void);   /* snes_msu1.h, staged with the engine */
/* The tap is plugged when the session starts and again at every restart of it (after SETUP, before the boot digest and frame 0).
 * The MSU-1 is out of a match, on every seat and from the boot: what each player has beside the game cannot part the machines. */
static void session_begin(uint64_t clock) {
    (void)clock;
    rr16_snes_plug_multitap(rrhk_session_ports() >= 3);
    rr_msu1_leave_out();
}
/* Pads 3 and 4 are read here, in the frame itself, and not in before_frame: a frame run again after a correction in a multiplayer
 * session (a "silent" frame) calls run_frame with the session's words but never before_frame. In a session rrhk_pad_word answers
 * the session's word of that port. */
static bool run_frame(uint16_t p1, uint16_t p2) {
    if (rr16_snes_multitap()) {
        const uint64_t frame = rr16_snes_frame();
        rr16_snes_extra_pads(rrhk_pad_word(2, frame), rrhk_pad_word(3, frame));
    }
    return rr16_frame(p1, p2);
}
static int display_width(void) { return 256; }
/* Multiplayer (hostkit_session.h): the digest and the snapshot of snes_backend.c, over the engine's own serializers (the audio
 * output ring left out). Boards proven for rollback (17 November 2026): the ones without an enhancement chip, on LoROM and HiROM
 * with battery RAM (Super Mario World, Secret of Mana, Chrono Trigger); a board with a chip answers no snapshot and plays on the
 * delay tier. */
uint64_t rr16_snes_digest(void);
size_t rr16_snes_snap_bound(void);
size_t rr16_snes_snap_save(void *buffer, size_t capacity);
bool rr16_snes_snap_load(const void *buffer, size_t size);
void rr16_snes_side_effects(bool allowed);
/* The host's cartridge save (battery RAM) travels to every seat for the match, in memory only: a guest never writes its own file. */
size_t rr16_snes_session_save(void *out, size_t capacity);
bool rr16_snes_session_save_put(const void *in, size_t size);
/* At a clean end of the match the host writes that battery RAM back to its own file, atomically, keeping the previous file as .bak. */
bool rr16_snes_session_save_commit(void);
bool rr16_snes_battery_board(void);
static void pointer_input(int player, RrhkPointer p) {
    /* Player 1 is the Justifier chained to the first: the shell reads it only in a game with two guns (pointer_players). */
    rr16_gun_input((Rr16GunInput){.x = p.x, .y = p.y, .fire = p.fire, .aux = p.aux, .secondary = p.secondary,
                                  .start = p.start, .turbo = p.turbo, .pause = p.pause, .offscreen = p.offscreen,
                                  .player = (unsigned char)player});
}

/* Precision mode (G10, HOST_KIT D57): kept in [SNES] precision of the preferences, off by default. It changes no picture and no
 * sound, only how they are computed (snes_backend.c rr16_snes_precision), so a seat's choice cannot part a match. */
bool rr16_snes_precision(int set);
static RrhkUi *preferences;
static void settings_loaded(RrhkUi *ui) {
    preferences = ui;
    rr16_snes_precision(rr_ini_int(RR16_SECTION, L"precision", 0, ui->ini_file) == 1);
}
/* set: -1 reads; 0 / 1 sets and keeps it (the row's press); 2 / 3 sets 0 / 1 for this match only, never kept (the host's value,
 * applied by the kit in a session). */
static bool precision(int set) {
    if (set < 0) return rr16_snes_precision(-1);
    if (set >= 2) return rr16_snes_precision(set == 3);
    if ((set != 0) != rr16_snes_precision(-1) && preferences && rrhk_write_ready())
        rr_display_save(preferences->ini_file, preferences->data_dir, RR16_SECTION, L"precision", set != 0);   /* unwritten: still this run's */
    return rr16_snes_precision(set != 0);
}

#ifndef RR16_GUN_OPTIONAL
#define RR16_GUN_OPTIONAL 0   /* the catalogue's word that the gun is only an option (guns16.GunGame.optional) */
#endif
typedef char pointer_kinds_agree[(RRHK_POINTER_MENACER == RR_GUN_MENACER && RRHK_POINTER_JUSTIFIER == RR_GUN_JUSTIFIER &&
                                  RRHK_POINTER_SCOPE == RR_GUN_SCOPE) ? 1 : -1];

const RrhkMachine *rrhk_adapter(void) {
    static RrhkMachine machine;
    if (!machine.actions) {
        machine = (RrhkMachine){
            .ini_section = RR16_SECTION, .console_name = RR16_CONSOLE,
            .table_players = rr16_snes_players(), .players = players,
            .actions = actions, .action_count = ACTIONS,
            .up = UP, .down = DOWN, .left = LEFT, .right = RIGHT, .start = START,
            .max_width = RR16_WIDTH, .max_height = RR16_HEIGHT, .frame_seconds = RR16_FRAME_SECONDS,
            .pointer = RR16_GUN,
            .reset = rr16_reset, .run_frame = run_frame, .pause = rr16_pause,
            .pixels = rr16_pixels, .visible_width = rr16_visible_width, .visible_height = rr16_visible_height,
            .raster_height = rr16_raster_height, .display_width = display_width,
            .audio = rr16_audio, .interpreted = rr16_interpreted, .audio_interpreted = rr16_audio_interpreted,
            .device_interpreted = rr16_device_interpreted,
            .state_path = rr16_state_path, .state_ready = rr16_state_ready, .state_file = rr16_state_file, .resume = true,
            .pointer_players = RR16_GUNS, .pointer_input = pointer_input,
            .digest = rr16_snes_digest, .side_effects = rr16_snes_side_effects, .session_begin = session_begin,
            .session_save = rr16_snes_session_save, .session_save_put = rr16_snes_session_save_put,
            .session_save_commit = rr16_snes_battery_board() ? rr16_snes_session_save_commit : NULL,   /* no battery: the kit lets the machine exit as alone */
            /* D53: its rollback (multiplayer smooth mode) proves a copy loaded and run again gives the same digests; since
             * 79655b25 a load also rebases the raster journal (rr_sn_raster_rebase), so the first picture after it is the plain
             * run's too (A Link to the Past: 0 of 1,200 differ). */
            .rewind = true,
            .snap_bound = rr16_snes_snap_bound, .snap_save = rr16_snes_snap_save, .snap_load = rr16_snes_snap_load,
            .wheel = RRHK_WHEEL_PLUGGED, .page = RR16_GUN ? &rrhk_pointer_page : NULL,
            /* the Konami Justifier has a trigger and Start: its second control is the shot off the screen (the shell's) */
            .pointer_trigger_only = RR16_GUN == RR_GUN_JUSTIFIER, .pointer_optional = RR16_GUN_OPTIONAL != 0,
            .help_controls = help_controls, .help_lines = help_lines, .before_frame = before_frame,
            .settings_loaded = settings_loaded, .precision = precision,
        };
    }
    return &machine;
}

int rr16_sdl_main(const char *title, int scale) { return rrhk_main(rrhk_adapter(), title, scale); }
