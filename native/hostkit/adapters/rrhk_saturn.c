/* Sega Saturn adapter of the host kit: the digital pad of two players, the picture, the sound and quick states of the
 * whole machine. The machine is the engine's, driven through saturn_host.c. */
#include <SDL.h>
#include <stdbool.h>
#include <stdint.h>
#include <wchar.h>

#include "platform_io.h"
#include "runtime_i18n.h"
#include "saturn_host.h"
#include "hostkit/hostkit.h"
#include "hostkit/words/saturn.inc"   /* its own game-menu words (rr_words_add) */

/* One gamepad button for every player's table. */
#define PADS(button) {button, button, button, button}

/* The Saturn's digital pad: thirteen controls on the engine's own pad bits. By place (D73): A left, B bottom, C right; X, Y and Z above, on L1, the top
 * button and R1, as our Mega Drive; L and R are the triggers. */
enum { A, B, C, X, Y, Z, L, R, START, UP, DOWN, LEFT, RIGHT, ACTIONS };
static const RrhkAction actions[ACTIONS] = {
    {"A", L"A", SATURN_PAD_A, RRHK_FACE, 0, {SDL_SCANCODE_S, SDL_SCANCODE_KP_8}, PADS(SDL_CONTROLLER_BUTTON_X), NULL, 0, RRHK_FORMER_PAD(SDL_CONTROLLER_BUTTON_A)},
    {"B", L"B", SATURN_PAD_B, RRHK_FACE, 0, {SDL_SCANCODE_D, SDL_SCANCODE_KP_9}, PADS(SDL_CONTROLLER_BUTTON_A), NULL, 0, RRHK_FORMER_PAD(SDL_CONTROLLER_BUTTON_B)},
    {"C", L"C", SATURN_PAD_C, RRHK_FACE, 0, {SDL_SCANCODE_F, SDL_SCANCODE_KP_6}, PADS(SDL_CONTROLLER_BUTTON_B), NULL, 0, RRHK_FORMER_PAD(SDL_CONTROLLER_BUTTON_RIGHTSHOULDER)},
    {"X", L"X", SATURN_PAD_X, RRHK_FACE, 0, {SDL_SCANCODE_E, SDL_SCANCODE_KP_0}, PADS(SDL_CONTROLLER_BUTTON_LEFTSHOULDER), NULL, 0, RRHK_FORMER_PAD(SDL_CONTROLLER_BUTTON_X)},
    {"Y", L"Y", SATURN_PAD_Y, RRHK_FACE, 0, {SDL_SCANCODE_R, SDL_SCANCODE_KP_PERIOD}, PADS(SDL_CONTROLLER_BUTTON_Y)},
    {"Z", L"Z", SATURN_PAD_Z, RRHK_FACE, 0, {SDL_SCANCODE_T, SDL_SCANCODE_KP_ENTER}, PADS(SDL_CONTROLLER_BUTTON_RIGHTSHOULDER), NULL, 0, RRHK_FORMER_PAD(SDL_CONTROLLER_BUTTON_LEFTSHOULDER)},
    {"L", L"L", SATURN_PAD_L, RRHK_FACE, 0, {SDL_SCANCODE_Q, SDL_SCANCODE_KP_4}, PADS(RRHK_PAD_LEFT_TRIGGER)},
    {"R", L"R", SATURN_PAD_R, RRHK_FACE, 0, {SDL_SCANCODE_W, SDL_SCANCODE_KP_7}, PADS(RRHK_PAD_RIGHT_TRIGGER)},
    {"Start", L"Start", SATURN_PAD_START, RRHK_SYSTEM, 0, {SDL_SCANCODE_RETURN, SDL_SCANCODE_KP_MINUS}, PADS(SDL_CONTROLLER_BUTTON_START)},
    {"Up", L"Up", SATURN_PAD_UP, RRHK_DIR, 0, {SDL_SCANCODE_UP, SDL_SCANCODE_KP_5}, PADS(SDL_CONTROLLER_BUTTON_DPAD_UP)},
    {"Down", L"Down", SATURN_PAD_DOWN, RRHK_DIR, 0, {SDL_SCANCODE_DOWN, SDL_SCANCODE_KP_2}, PADS(SDL_CONTROLLER_BUTTON_DPAD_DOWN)},
    {"Left", L"Left", SATURN_PAD_LEFT, RRHK_DIR, 0, {SDL_SCANCODE_LEFT, SDL_SCANCODE_KP_1}, PADS(SDL_CONTROLLER_BUTTON_DPAD_LEFT)},
    {"Right", L"Right", SATURN_PAD_RIGHT, RRHK_DIR, 0, {SDL_SCANCODE_RIGHT, SDL_SCANCODE_KP_3}, PADS(SDL_CONTROLLER_BUTTON_DPAD_RIGHT)}};

/* ---- the graphics page (D14): what the player sees only, the console's picture by default ----
 * The machine draws its own picture whatever is chosen, with its own timing, and the game reads that one: speed of the game, sound and quick
 * states do not change (saturn_machine_set_fine_picture). Supersampling, as on the Nintendo 64 and the PlayStation, draws at twice the
 * resolution of the first row and gives the mean of each four points: the picture keeps that size. Texture filtering smooths the textures and
 * planes that are stretched or turned; a sprite or a plane shown dot for dot stays as it is. A picture the finer drawing does not cover (high
 * resolution, interlace) is the console's. */
static const char *const resolutions[] = {"1x (native)", "2x"};
static const char *const off_on[] = {"Off", "On"};
static const char *const texture_filters[] = {"Off", "Bilinear", "3-point"};
enum { GFX_RESOLUTION, GFX_SUPERSAMPLING, GFX_TEXTURE_FILTER, GFX_COUNT };
static const RrhkGfxOption gfx_options[GFX_COUNT] = {
    {"Internal resolution", L"resolution", resolutions, 2, 0},
    {"Supersampling", L"supersampling", off_on, 2, 0},
    {"Texture filtering", L"texture_filter", texture_filters, 3, 0}};
static int chosen[GFX_COUNT];

static void gfx_apply(int option, int value) {
    if (option < 0 || option >= GFX_COUNT || value < 0 || value >= gfx_options[option].count) return;
    const bool changes = chosen[option] != value;
    chosen[option] = value;
    if (changes)
        rr_saturn_fine_picture((SaturnFinePicture){.points = 1u << (chosen[GFX_RESOLUTION] + chosen[GFX_SUPERSAMPLING]),
                                                   .halve = chosen[GFX_SUPERSAMPLING] != 0, .filter = (SaturnTextureFilter)chosen[GFX_TEXTURE_FILTER]});
}

static int players(void) { return 2; }
static void reset(void) { rr_saturn_restart(); rrhk_autofire_reset(); }
/* A start that the save stopped (saturn_game.c): its words are this adapter's, also when the kit never started. */
const char *rr_saturn_save_sentence(void) {
    rr_words_add(RR_WORDS_SATURN_ROWS, RR_WORDS_SATURN_COUNT);
    return rr_tr("This game's save is damaged or in use by another program. Move it away to start without it:");
}

static void pause_machine(bool paused) { (void)paused; }

#define FRAME_SECONDS (1.0 / 59.8261)              /* NTSC fields (the first BIOS supported is North America's) */

static bool run_frame(uint16_t p1, uint16_t p2) {
    static bool said;
    bool ran = rr_saturn_frame(p1, p2);
    if (!said && rr_saturn_media_fault()) {
        said = true;
        rrhk_notice(rrhk_tr("The disc in this game file is damaged: convert it again.",
                            "Le disque de ce fichier de jeu est abime : reconvertissez-le."), 12000);
    }
    return ran;
}
static const uint32_t *pixels(void) { int w, h; return rr_saturn_pixels(&w, &h); }
/* Before the first frame is drawn the machine has no picture yet (0 x 0): the window opens at the Saturn's usual 320 x 224, blank,
   and the host kit follows the game's own size from its first frame on. */
static void picture_size(int *w, int *h) {
    rr_saturn_pixels(w, h);
    if (*w <= 0 || *h <= 0) { *w = 320; *h = 224; }
}
static int visible_width(void) { int w, h; picture_size(&w, &h); return w; }
static int visible_height(void) { int w, h; picture_size(&w, &h); return h; }
static int raster_height(void) { return visible_height() / rr_saturn_picture_scale(); }
static int pixel_pitch(void) { return RR_SATURN_PITCH; }
/* Shown at 4:3 whatever the resolution (320 to 704 pixels across, 224 to 512 lines). */
static int display_width(void) { return raster_height() * 4 / 3; }
static size_t audio(int16_t *pcm, size_t capacity) { return rr_saturn_take_audio(pcm, capacity) / 2; }
static bool audio_enable(unsigned rate) { return rate == 44100; }
static bool state_ready(void) { return true; }       /* a frame ends between two instructions of every processor */

const RrhkMachine *rrhk_adapter(void) {
    static RrhkMachine machine;
    if (!machine.actions) {
        machine = (RrhkMachine){
            .ini_section = L"Saturn", .console_name = "Sega Saturn",
            .table_players = 4, .players = players,
            .actions = actions, .action_count = ACTIONS,
            .up = UP, .down = DOWN, .left = LEFT, .right = RIGHT, .start = START,
            .max_width = RR_SATURN_MAX_WIDTH, .max_height = RR_SATURN_MAX_HEIGHT,
            .frame_seconds = FRAME_SECONDS,
            .audio_model = RRHK_AUDIO_RING, .audio_rate = 44100, .audio_enable = audio_enable, .audio_channels = 2,
            .reset = reset, .run_frame = run_frame, .pause = pause_machine,
            .pixels = pixels, .visible_width = visible_width, .visible_height = visible_height,
            .raster_height = raster_height, .display_width = display_width, .pixel_pitch = pixel_pitch,
            .gfx_options = gfx_options, .gfx_option_count = GFX_COUNT, .gfx_apply = gfx_apply,
            .audio = audio, .interpreted = rr_saturn_interpreted, .audio_interpreted = rr_saturn_audio_interpreted,
            .state_path = rr_saturn_state_path, .state_ready = state_ready, .state_file = rr_saturn_state_file,
            .digest = rr_saturn_digest, .side_effects = rr_saturn_saves_allowed,       /* the delay tier: no snapshot in memory */
            .session_save = rr_saturn_battery_image, .session_save_put = rr_saturn_battery_put, .session_save_commit = rr_saturn_battery_commit,
            .native_caption = RRHK_CORE_CAPTION,
            .words = RR_WORDS_SATURN_ROWS, .word_count = RR_WORDS_SATURN_COUNT,
        };
    }
    return &machine;
}

/* `--gfx resolution=1`: a row's value for a capture, kept out of the player's settings. */
bool rr_saturn_gfx_assign(const char *assignment) { return rrhk_gfx_override(rrhk_adapter(), assignment); }

int rr_saturn_sdl_main(const char *title) { return rrhk_main(rrhk_adapter(), title, 1); }
