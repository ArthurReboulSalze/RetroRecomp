/* Amiga CD32 adapter: the machine contract of the host kit over the CD32 game (native/amiga_cd32/cd32_game.cpp). A console: two pads of
 * seven buttons, no keyboard and no mouse. The sound is 48 kHz stereo, already mixed with the disc's. Original Retro-Recomp code, MIT. */
#ifndef SDL_MAIN_HANDLED
#define SDL_MAIN_HANDLED
#endif
#include <SDL.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include <wchar.h>
#include "platform_io.h"
#include "console16_state.h"
#include "retro_menu.h"
#include "amiga_machine/amiga_session.h"
#include "amiga_cd32/cd32_host.h"
#include "hostkit/hostkit.h"
#include "runtime_i18n.h"
#include "hostkit/words/cd32.inc"   /* its own game-menu words (rr_words_add) */

/* The bits are the machine's (RR_AMIGA_JOY_*); keys and buttons those of the CD32 pad on the Amiga 1200 (rrhk_amiga.inc). */
#define PADS(button) {button, button}
#define KEY(scancode) {scancode, SDL_SCANCODE_UNKNOWN}
enum { UP, DOWN, LEFT, RIGHT, RED, BLUE, YELLOW, GREEN, FORWARD, REVERSE, PLAY, ACTIONS };
static const RrhkAction actions[ACTIONS] = {
    {"Up", L"Up", RR_AMIGA_JOY_UP, RRHK_DIR, 0, KEY(SDL_SCANCODE_UP), PADS(SDL_CONTROLLER_BUTTON_DPAD_UP)},
    {"Down", L"Down", RR_AMIGA_JOY_DOWN, RRHK_DIR, 0, KEY(SDL_SCANCODE_DOWN), PADS(SDL_CONTROLLER_BUTTON_DPAD_DOWN)},
    {"Left", L"Left", RR_AMIGA_JOY_LEFT, RRHK_DIR, 0, KEY(SDL_SCANCODE_LEFT), PADS(SDL_CONTROLLER_BUTTON_DPAD_LEFT)},
    {"Right", L"Right", RR_AMIGA_JOY_RIGHT, RRHK_DIR, 0, KEY(SDL_SCANCODE_RIGHT), PADS(SDL_CONTROLLER_BUTTON_DPAD_RIGHT)},
    {"Red", L"Red", RR_AMIGA_JOY_FIRE, RRHK_FACE, 0, KEY(SDL_SCANCODE_S), PADS(SDL_CONTROLLER_BUTTON_A)},
    {"Blue", L"Blue", RR_AMIGA_JOY_FIRE2, RRHK_FACE, 0, KEY(SDL_SCANCODE_D), PADS(SDL_CONTROLLER_BUTTON_B)},
    {"Yellow", L"Yellow", RR_AMIGA_JOY_YELLOW, RRHK_FACE, 0, KEY(SDL_SCANCODE_A), PADS(SDL_CONTROLLER_BUTTON_X)},
    {"Green", L"Green", RR_AMIGA_JOY_GREEN, RRHK_FACE, 0, KEY(SDL_SCANCODE_W), PADS(SDL_CONTROLLER_BUTTON_Y)},
    {"Forward", L"Forward", RR_AMIGA_JOY_FORWARD, RRHK_SYSTEM, 0, KEY(SDL_SCANCODE_E), PADS(SDL_CONTROLLER_BUTTON_RIGHTSHOULDER)},
    {"Reverse", L"Reverse", RR_AMIGA_JOY_REVERSE, RRHK_SYSTEM, 0, KEY(SDL_SCANCODE_Q), PADS(SDL_CONTROLLER_BUTTON_LEFTSHOULDER)},
    {"Play", L"Play", RR_AMIGA_JOY_PLAY, RRHK_SYSTEM, 0, KEY(SDL_SCANCODE_RETURN), PADS(SDL_CONTROLLER_BUTTON_START)}};

static int players(void) { return 2; }
static bool run_frame(uint16_t p1, uint16_t p2) { return rr_cd32_frame(p1, p2); }
static void reset(void) { rr_cd32_restart(); rrhk_autofire_reset(); }
static void pause_machine(bool paused) { (void)paused; }
/* The console's screen on a 4:3 set: a lores pixel is 16/15 as wide as a line is tall in PAL (320 x 256 fills it), 5/6 in NTSC (320 x 200). */
static int display_width(void) { return rr_cd32_ntsc() ? rr_cd32_width() * 5 / 12 : rr_cd32_width() * 8 / 15; }
static size_t audio(int16_t *pcm, size_t capacity) { return rr_cd32_take_audio(pcm, capacity) / 2; }
static bool audio_enable(unsigned rate) { return rate == RR_AMIGA_AUDIO_RATE; }
static uint64_t audio_interpreted(void) { return 0; }       /* no processor makes the sound */
static uint64_t input_frame(void) { return rr_cd32_frame_index(); }

const RrhkMachine *rrhk_adapter(void) {
    static RrhkMachine machine;
    if (!machine.actions) {
        machine = (RrhkMachine){
            .ini_section = L"AmigaCD32", .console_name = "Amiga CD32",
            .words = RR_WORDS_CD32_ROWS, .word_count = RR_WORDS_CD32_COUNT,
            .table_players = 2, .players = players,
            .actions = actions, .action_count = ACTIONS,
            .up = UP, .down = DOWN, .left = LEFT, .right = RIGHT, .start = PLAY,
            .max_width = rr_cd32_width(), .max_height = 2 * rr_cd32_lines(),
            .frame_seconds = rr_cd32_ntsc() ? 1.0 / 59.94 : 1.0 / 49.92,
            .audio_model = RRHK_AUDIO_RING, .audio_rate = RR_AMIGA_AUDIO_RATE, .audio_enable = audio_enable, .audio_channels = 2,
            .reset = reset, .run_frame = run_frame, .pause = pause_machine,
            .pixels = rr_cd32_picture, .visible_width = rr_cd32_width, .visible_height = rr_cd32_rows,
            .raster_height = rr_cd32_lines, .display_width = display_width,
            .audio = audio, .interpreted = rr_cd32_interpreted, .audio_interpreted = audio_interpreted,
            .native_caption = RRHK_CORE_CAPTION,
            .state_path = rr16_state_path, .state_ready = rr16_state_ready, .state_file = rr16_state_file, .resume = true,
            .input_frame = input_frame,
        };
    }
    return &machine;
}

int rr_cd32_window(const char *title) { return rrhk_main(rrhk_adapter(), title, 3); }
