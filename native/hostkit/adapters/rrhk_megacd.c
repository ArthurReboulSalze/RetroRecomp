/* Mega-CD adapter: the machine contract of the host kit over the Mega-CD game (megacd_main.c, megacd_machine.c). Two players with three-button pads, the
 * picture of the Mega Drive's VDP, the mixed sound as 44.1 kHz stereo through the kit's ring. Quick states, multiplayer, the six-button pad and the light guns are
 * not there yet (docs/MEGACD.md). Retro-Recomp's own code, MIT; the engine keeps its own terms (licenses/segacdrecomp.md). */
#ifndef SDL_MAIN_HANDLED
#define SDL_MAIN_HANDLED
#endif
#include <SDL.h>
#include <stdbool.h>
#include <stdint.h>
#include "console16_state.h"
#include "retro_menu.h"
#include "megacd_game.h"
#include "megacd_machine.h"
#include "megacd_sound.h"
#include "hostkit/hostkit.h"

int rr_megacd_host_frame(uint16_t pad1, uint16_t pad2);
size_t rr_megacd_take_audio(int16_t *out, size_t capacity);
unsigned rr_megacd_frame_index(void);
void rr_megacd_power_cycle(void);

#define PADS(button) {button, button, button, button}
enum { A, B, C, START, UP, DOWN, LEFT, RIGHT, ACTIONS };
static const RrhkAction actions[ACTIONS] = {
    {"A", L"A", 64, RRHK_FACE, 0, {SDL_SCANCODE_S, SDL_SCANCODE_KP_8}, PADS(SDL_CONTROLLER_BUTTON_A), NULL, SDLK_w},
    {"B", L"B", 16, RRHK_FACE, 0, {SDL_SCANCODE_D, SDL_SCANCODE_KP_9}, PADS(SDL_CONTROLLER_BUTTON_B), NULL, SDLK_x},
    {"C", L"C", 32, RRHK_FACE, 0, {SDL_SCANCODE_F, SDL_SCANCODE_KP_6}, PADS(SDL_CONTROLLER_BUTTON_X), NULL, SDLK_c},
    {"Start", L"Start", 128, RRHK_SYSTEM, 0, {SDL_SCANCODE_RETURN, SDL_SCANCODE_KP_7}, PADS(SDL_CONTROLLER_BUTTON_START)},
    {"Up", L"Up", 1, RRHK_DIR, 0, {SDL_SCANCODE_UP, SDL_SCANCODE_KP_5}, PADS(SDL_CONTROLLER_BUTTON_DPAD_UP)},
    {"Down", L"Down", 2, RRHK_DIR, 0, {SDL_SCANCODE_DOWN, SDL_SCANCODE_KP_2}, PADS(SDL_CONTROLLER_BUTTON_DPAD_DOWN)},
    {"Left", L"Left", 4, RRHK_DIR, 0, {SDL_SCANCODE_LEFT, SDL_SCANCODE_KP_1}, PADS(SDL_CONTROLLER_BUTTON_DPAD_LEFT)},
    {"Right", L"Right", 8, RRHK_DIR, 0, {SDL_SCANCODE_RIGHT, SDL_SCANCODE_KP_3}, PADS(SDL_CONTROLLER_BUTTON_DPAD_RIGHT)}};

static int players(void) { return 2; }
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
static void help_controls(RrhkUi *ui, const RrhkMenuCtx *ctx, int y) {
    (void)ui;
    rrhk_menu_line(ctx, y, rrhk_tr("Arrows; S: A, D: B, F: C; Enter Start", "Fleches; S : A, D : B, F : C; Entree Start"));
    rrhk_menu_line(ctx, y + RR_MENU_LINE, rrhk_tr("Two players", "Deux joueurs"));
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
            .state_path = rr16_state_path, .state_ready = rr16_state_ready, .state_file = rr16_state_file,
            .input_frame = input_frame, .help_controls = help_controls,
        };
    }
    return &machine;
}

int rr_megacd_sdl_main(const char *title, int scale) { return rrhk_main(rrhk_adapter(), title, scale); }
