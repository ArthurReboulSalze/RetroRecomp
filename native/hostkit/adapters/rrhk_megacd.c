/* Mega-CD adapter: the machine contract of the host kit over the Mega-CD game (megacd_main.c, megacd_machine.c). Two players with three-button pads,
 * or six-button ones when the disc's header names them, the picture of the Mega Drive's VDP, the mixed sound as 44.1 kHz stereo through the kit's ring, quick
 * states and the multiplayer hooks. A disc that reads a light gun has it on port 2 (guns16.py). The mouse is not there yet (docs/MEGACD.md). Retro-Recomp's own code, MIT; the engine keeps its own terms (licenses/segacdrecomp.md). */
#ifndef SDL_MAIN_HANDLED
#define SDL_MAIN_HANDLED
#endif
#include <SDL.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include "console16_state.h"
#include "retro_menu.h"
#include "megacd_backup.h"
#include "megacd_game.h"
#include "megacd_machine.h"
#include "retro_console16.h"
#include "megacd_sound.h"
#include "hostkit/hostkit.h"

int rr_megacd_host_frame(uint16_t pad1, uint16_t pad2);
size_t rr_megacd_take_audio(int16_t *out, size_t capacity);
unsigned rr_megacd_frame_index(void);
void rr_megacd_power_cycle(void);
/* Multiplayer (hostkit_session.h): the snapshot of megacd_state.c with the sound behind the host's frame counter, and what a frame may do outside the guest. */
size_t rr_megacd_snap_bound(void);
size_t rr_megacd_snap_save(void *buffer, size_t capacity);
bool rr_megacd_snap_load(const void *buffer, size_t size);
uint64_t rr_megacd_digest(void);
void rr_megacd_side_effects(bool allowed);

#define PADS(button) {button, button, button, button}
#if RR_MEGACD_SIX_BUTTONS
enum { A, B, C, X, Y, Z, MODE, START, UP, DOWN, LEFT, RIGHT, ACTIONS };
#else
enum { A, B, C, START, UP, DOWN, LEFT, RIGHT, ACTIONS };
#endif
static const RrhkAction actions[ACTIONS] = {
    {"A", L"A", 64, RRHK_FACE, 0, {SDL_SCANCODE_S, SDL_SCANCODE_KP_8}, PADS(SDL_CONTROLLER_BUTTON_A), NULL, SDLK_w},
    {"B", L"B", 16, RRHK_FACE, 0, {SDL_SCANCODE_D, SDL_SCANCODE_KP_9}, PADS(SDL_CONTROLLER_BUTTON_B), NULL, SDLK_x},
    {"C", L"C", 32, RRHK_FACE, 0, {SDL_SCANCODE_F, SDL_SCANCODE_KP_6}, PADS(SDL_CONTROLLER_BUTTON_X), NULL, SDLK_c},
#if RR_MEGACD_SIX_BUTTONS
    {"X", L"X", 256, RRHK_FACE, 0, {SDL_SCANCODE_E, SDL_SCANCODE_KP_0}, PADS(SDL_CONTROLLER_BUTTON_Y), NULL, SDLK_a},
    {"Y", L"Y", 512, RRHK_FACE, 0, {SDL_SCANCODE_R, SDL_SCANCODE_KP_PERIOD}, PADS(SDL_CONTROLLER_BUTTON_LEFTSHOULDER), NULL, SDLK_s},
    {"Z", L"Z", 1024, RRHK_FACE, 0, {SDL_SCANCODE_T, SDL_SCANCODE_KP_ENTER}, PADS(SDL_CONTROLLER_BUTTON_RIGHTSHOULDER), NULL, SDLK_d},
    {"Mode", L"Mode", 2048, RRHK_SYSTEM, 0, {SDL_SCANCODE_RSHIFT, SDL_SCANCODE_KP_4}, PADS(SDL_CONTROLLER_BUTTON_BACK)},
#endif
    {"Start", L"Start", 128, RRHK_SYSTEM, 0, {SDL_SCANCODE_RETURN, SDL_SCANCODE_KP_7}, PADS(SDL_CONTROLLER_BUTTON_START)},
    {"Up", L"Up", 1, RRHK_DIR, 0, {SDL_SCANCODE_UP, SDL_SCANCODE_KP_5}, PADS(SDL_CONTROLLER_BUTTON_DPAD_UP)},
    {"Down", L"Down", 2, RRHK_DIR, 0, {SDL_SCANCODE_DOWN, SDL_SCANCODE_KP_2}, PADS(SDL_CONTROLLER_BUTTON_DPAD_DOWN)},
    {"Left", L"Left", 4, RRHK_DIR, 0, {SDL_SCANCODE_LEFT, SDL_SCANCODE_KP_1}, PADS(SDL_CONTROLLER_BUTTON_DPAD_LEFT)},
    {"Right", L"Right", 8, RRHK_DIR, 0, {SDL_SCANCODE_RIGHT, SDL_SCANCODE_KP_3}, PADS(SDL_CONTROLLER_BUTTON_DPAD_RIGHT)}};

static int players(void) { return 2; }
static void pointer_input(int player, RrhkPointer p) {
    /* Player 1 is the second Konami Justifier: the shell reads it only in a game with two guns. */
    rr16_gun_input((Rr16GunInput){.x = p.x, .y = p.y, .fire = p.fire, .aux = p.aux, .secondary = p.secondary, .start = p.start, .turbo = p.turbo, .pause = p.pause,
                                  .offscreen = p.offscreen, .player = (unsigned char)player});
}
typedef char pointer_kinds_agree[(RRHK_POINTER_MENACER == RR_GUN_MENACER && RRHK_POINTER_JUSTIFIER == RR_GUN_JUSTIFIER) ? 1 : -1];
static void reset(void) { rr_megacd_power_cycle(); rrhk_autofire_reset(); }
static bool run_frame(uint16_t p1, uint16_t p2) { return rr_megacd_host_frame(p1, p2) != 0; }
static void pause_machine(bool paused) { (void)paused; }
static const uint32_t *pixels(void) { return &rr_megacd()->pixels[0][0]; }
static int visible_width(void) { return rr_megacd()->width ? (int)rr_megacd()->width : 320; }
static int visible_height(void) { return rr_megacd()->height ? (int)rr_megacd()->height : 224; }
static int display_width(void) { return 320; }             /* 256 and 320 dots fill the same lines of the set */
static size_t audio(int16_t *pcm, size_t capacity) { return rr_megacd_take_audio(pcm, capacity) / 2; }
static bool audio_enable(unsigned rate) { return rate == RR_MEGACD_AUDIO_RATE; }
static uint64_t interpreted(void) { RrMegaCdCounts n; rr_megacd_counts(&n); return n.interpreted[0] + n.interpreted[1]; }
static uint64_t audio_interpreted(void) { RrMegaCdCounts n; rr_megacd_counts(&n); return n.interpreted[2]; }
static uint64_t input_frame(void) { return rr_megacd_frame_index(); }
/* The host's backup memory travels to every seat for the match, in memory only (a guest never writes its own file); a match that ended cleanly writes the
 * host's back to its file once. */
static size_t session_save(void *out, size_t capacity) {
    if (!out) return RR_MEGACD_BACKUP;
    if (capacity < RR_MEGACD_BACKUP) return 0;
    memcpy(out, rr_megacd_backup(), RR_MEGACD_BACKUP);
    return RR_MEGACD_BACKUP;
}
static bool session_save_put(const void *in, size_t size) {
    if (!in || size != RR_MEGACD_BACKUP) return false;
    memcpy(rr_megacd()->devices.backup, in, RR_MEGACD_BACKUP);
    return true;
}
static bool session_save_commit(void) { return rr_megacd_backup_commit(); }
static void help_controls(RrhkUi *ui, const RrhkMenuCtx *ctx, int y) {
    (void)ui;
#if RR16_GUN
    rrhk_menu_line(ctx, y, rrhk_tr("Mouse: aim | Left: fire", "Souris : viser | Gauche : tirer"));
    rrhk_menu_line(ctx, y + RR_MENU_LINE, rrhk_tr("Right: B | Middle: C | Enter: Start", "Droit : B | Milieu : C | Entree : Start"));
#elif RR_MEGACD_SIX_BUTTONS
    rrhk_menu_line(ctx, y, rrhk_tr("Arrows; S/D/F: A/B/C; Enter: Start", "Fleches; S/D/F : A/B/C; Entree : Start"));
    rrhk_menu_line(ctx, y + RR_MENU_LINE, rrhk_tr("E/R/T: X/Y/Z; Right Shift: Mode", "E/R/T : X/Y/Z; Maj droite : Mode"));
#else
    rrhk_menu_line(ctx, y, rrhk_tr("Arrows + S/D/F; Enter Start", "Fleches + S/D/F; Entree Start"));
    rrhk_menu_line(ctx, y + RR_MENU_LINE, rrhk_tr("Two controllers supported", "Deux manettes disponibles"));
#endif
}

const RrhkMachine *rrhk_adapter(void) {
    static RrhkMachine machine;
    if (!machine.actions) {
        machine = (RrhkMachine){
            .ini_section = L"MegaCD", .console_name = "Mega-CD",
            .table_players = 2, .players = players,
            .actions = actions, .action_count = ACTIONS,
            .up = UP, .down = DOWN, .left = LEFT, .right = RIGHT, .start = START,
            .max_width = GVDP_MAX_WIDTH, .max_height = GVDP_MAX_HEIGHT,
#if RR_MEGACD_PAL
            .frame_seconds = 3420.0 * 313.0 / 53203424.0,
#else
            .frame_seconds = 3420.0 * 262.0 / 53693175.0,
#endif
            .audio_model = RRHK_AUDIO_RING, .audio_rate = RR_MEGACD_AUDIO_RATE, .audio_enable = audio_enable, .audio_channels = 2,
            .reset = reset, .run_frame = run_frame, .pause = pause_machine,
            .pixels = pixels, .visible_width = visible_width, .visible_height = visible_height, .raster_height = visible_height, .display_width = display_width,
            .audio = audio, .interpreted = interpreted, .audio_interpreted = audio_interpreted,
            .state_path = rr16_state_path, .state_ready = rr16_state_ready, .state_file = rr16_state_file, .resume = true,
            .input_frame = input_frame, .help_controls = help_controls,
            .pointer = RR16_GUN, .pointer_players = RR16_GUNS, .pointer_input = pointer_input, .page = RR16_GUN ? &rrhk_pointer_page : NULL,
            .pointer_trigger_only = RR16_GUN == RR_GUN_JUSTIFIER, .pointer_optional = RR16_GUN_OPTIONAL != 0,
            .snap_bound = rr_megacd_snap_bound, .snap_save = rr_megacd_snap_save, .snap_load = rr_megacd_snap_load, .digest = rr_megacd_digest,
            .side_effects = rr_megacd_side_effects,
            .session_save = session_save, .session_save_put = session_save_put, .session_save_commit = session_save_commit,
        };
    }
    return &machine;
}

int rr_megacd_sdl_main(const char *title, int scale) { return rrhk_main(rrhk_adapter(), title, scale); }
