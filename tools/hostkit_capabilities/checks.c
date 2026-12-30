/* The host kit's 1.7.0 capabilities through its real loop, with no game (tools/hostkit_capabilities_selftest.py).
 *
 * The kit's shell is compiled as an export compiles it, around a small fake machine of this file (no adapter, no ROM): a
 * "3D" machine that declares two analog sticks, two graphics options, a picture that grows with its internal resolution,
 * rumble and three discs, then the same machine with every one of those fields left out. One virtual game controller (with a
 * rumble callback) is attached before the window opens (dummy video and audio drivers, a hidden window); keys are pushed as
 * SDL events, as a player's keys arrive. It checks that
 *   - sticks: the left stick no longer drives the directions (the d-pad still does), rrhk_pad_axes gives the raw axes at 0 % (SDL's -32768 as -32767, 1.7.6),
 *     the dead zone row of F2 (Enter, Delete) and its preference, the round dead zone and its rescaling, a player without a
 *     pad, a script's axes;
 *   - a pad of seventeen controls (a PlayStation's, eighteen rows with Change disc, past the old limit of twelve): the F2 page
 *     scrolls fourteen rows at a time, the triggers are L2 and R2 (held past the threshold, captured by F2,
 *     read back, no longer the speed controls of player 1), and on a pad that binds neither they are the speed controls again;
 *   - the graphics page: F3 opens and closes it, the machine does not run meanwhile, Left/Right change and apply an option at
 *     once, the kit's Filter row, Restore defaults, the preferences ([Test3D.Video]), an out-of-range saved value, a
 *     hidden-window test run on the defaults, --gfx, the timing report;
 *   - picture size: the texture grows with the picture (1x, 2x, 4x, with and without Scale2x): the bottom-right pixels of the
 *     picture reach the window;
 *   - rumble: rrhk_rumble reaches the pad, the Vibration row of the options page turns it off (and stops it) and on, kept;
 *   - discs: the Change disc key and pad button select the next disc with a "Disc 2/3" notice, a refused change, nothing in a
 *     menu;
 *   - with the fields left out: F3 cycles the filter, the left stick is the directions, no dead zone row, no rumble, no disc.
 *   - Sync to display (1.7.7): the decision for given rates, the sound's factor and its closed loop, the row, the pacing;
 *   - no picture (1.7.7): a machine whose pixels() is NULL, or 0 x 0, shows a black game area under each filter, no crash;
 *   - F4 (1.7.4): window, pixel-perfect, fit, stretched (the whole output), kept and read back, even by a machine that clamps
 *     its former value to three modes;
 *   - the F2 tiles (1.7.4): F2 opens them, Enter opens a page, Esc comes back to them and then to the game; "Quit?": Esc in play
 *     asks, the machine waits, Enter on No and Esc cancel, Yes ends the loop.
 * No ROM, no visible window, no sound device. Original RetroRecomp code: MIT. */
#define SDL_MAIN_HANDLED
#include <SDL.h>
#include <locale.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>
#include "platform_io.h"
#include "retro_menu.h"
#include "retro_keyboard.h"
#include "display_settings.h"
#include "hostkit/hostkit_internal.h"
#include "hostkit/hostkit_session.h"
#ifndef _WIN32
#include <sys/stat.h>
#include <unistd.h>
#endif

static int failures, checks;
#define CHECK(condition) do { ++checks; if (!(condition)) { fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #condition); ++failures; } } while (0)

/* The fallback recording of an export is not part of the kit. */
static int feedback_toggles;
int rr_feedback_toggle(void) { static int on; ++feedback_toggles; return on = !on; }
const char *rr_feedback_label(void) { return "F12 Record fallback hints: OFF"; }
int rr_feedback_pending(void) { return 0; }
void rr_feedback_finish(void) {}
#ifndef _WIN32
const void *rr_resource(unsigned id, size_t *size) { (void)id; *size = 0; return NULL; }
#endif

/* ---- the fake machine ---- */
/* A pad of seventeen controls (a PlayStation's: the sixteen bits of the pad word and the Analog button, a host-side action),
 * and the Change disc action: eighteen rows, more than an F2 page shows at once. */
enum { A_UP, A_DOWN, A_LEFT, A_RIGHT, A_CROSS, A_CIRCLE, A_SQUARE, A_TRIANGLE, A_L1, A_R1, A_L2, A_R2, A_L3, A_R3,
       A_START, A_SELECT, A_ANALOG, A_DISC, ACTIONS };
enum { UP_BIT = 1, DOWN_BIT = 2, LEFT_BIT = 4, RIGHT_BIT = 8, CROSS_BIT = 16, L2_BIT = 0x400, R2_BIT = 0x800 };
#define NO_PAD ((SDL_GameControllerButton)SDL_CONTROLLER_BUTTON_INVALID)
#define ROW(name, key, bit, group, k1, k2, b1) {name, key, bit, group, 0, {k1, k2}, {b1, NO_PAD}}
static const RrhkAction actions[ACTIONS] = {
    ROW("Up", L"Up", UP_BIT, RRHK_DIR, SDL_SCANCODE_UP, SDL_SCANCODE_KP_8, SDL_CONTROLLER_BUTTON_DPAD_UP),
    ROW("Down", L"Down", DOWN_BIT, RRHK_DIR, SDL_SCANCODE_DOWN, SDL_SCANCODE_KP_2, SDL_CONTROLLER_BUTTON_DPAD_DOWN),
    ROW("Left", L"Left", LEFT_BIT, RRHK_DIR, SDL_SCANCODE_LEFT, SDL_SCANCODE_KP_4, SDL_CONTROLLER_BUTTON_DPAD_LEFT),
    ROW("Right", L"Right", RIGHT_BIT, RRHK_DIR, SDL_SCANCODE_RIGHT, SDL_SCANCODE_KP_6, SDL_CONTROLLER_BUTTON_DPAD_RIGHT),
    ROW("Button A", L"Cross", CROSS_BIT, RRHK_FACE, SDL_SCANCODE_W, SDL_SCANCODE_KP_0, SDL_CONTROLLER_BUTTON_A),
    ROW("Button B", L"Circle", 0x20, RRHK_FACE, SDL_SCANCODE_X, SDL_SCANCODE_UNKNOWN, SDL_CONTROLLER_BUTTON_B),
    ROW("Button 3", L"Square", 0x40, RRHK_FACE, SDL_SCANCODE_A, SDL_SCANCODE_UNKNOWN, SDL_CONTROLLER_BUTTON_X),
    ROW("Button 4", L"Triangle", 0x80, RRHK_FACE, SDL_SCANCODE_S, SDL_SCANCODE_UNKNOWN, SDL_CONTROLLER_BUTTON_Y),
    ROW("L1", L"L1", 0x100, RRHK_SYSTEM, SDL_SCANCODE_Q, SDL_SCANCODE_UNKNOWN, SDL_CONTROLLER_BUTTON_LEFTSHOULDER),
    ROW("R1", L"R1", 0x200, RRHK_SYSTEM, SDL_SCANCODE_E, SDL_SCANCODE_UNKNOWN, SDL_CONTROLLER_BUTTON_RIGHTSHOULDER),
    ROW("L2", L"L2", L2_BIT, RRHK_SYSTEM, SDL_SCANCODE_1, SDL_SCANCODE_UNKNOWN, RRHK_PAD_LEFT_TRIGGER),
    ROW("R2", L"R2", R2_BIT, RRHK_SYSTEM, SDL_SCANCODE_3, SDL_SCANCODE_UNKNOWN, RRHK_PAD_RIGHT_TRIGGER),
    ROW("L3", L"L3", 0x1000, RRHK_SYSTEM, SDL_SCANCODE_Z, SDL_SCANCODE_UNKNOWN, SDL_CONTROLLER_BUTTON_LEFTSTICK),
    ROW("R3", L"R3", 0x2000, RRHK_SYSTEM, SDL_SCANCODE_V, SDL_SCANCODE_UNKNOWN, SDL_CONTROLLER_BUTTON_RIGHTSTICK),
    ROW("Start", L"Start", 0x4000, RRHK_SYSTEM, SDL_SCANCODE_RETURN, SDL_SCANCODE_KP_ENTER, SDL_CONTROLLER_BUTTON_START),
    ROW("Select", L"Select", 0x8000, RRHK_SYSTEM, SDL_SCANCODE_LSHIFT, SDL_SCANCODE_UNKNOWN, SDL_CONTROLLER_BUTTON_BACK),
    /* Host-side actions (bit 0), like the Pause/Menu row of the Master System. */
    ROW("Analog", L"Analog", 0, RRHK_SYSTEM, SDL_SCANCODE_F, SDL_SCANCODE_UNKNOWN, SDL_CONTROLLER_BUTTON_MISC1),
    ROW("Change disc", L"ChangeDisc", 0, RRHK_SYSTEM, SDL_SCANCODE_C, SDL_SCANCODE_UNKNOWN, SDL_CONTROLLER_BUTTON_PADDLE1)};

static const char *const resolutions[] = {"1x (native)", "2x", "4x"};
static const char *const dithering[] = {"Native", "Off"};
static const RrhkGfxOption options[] = {{"Internal resolution", L"resolution", resolutions, 3, 0},
                                        {"Dithering", L"dither", dithering, 2, 0}};

#define BASE_W 320
#define BASE_H 240
#define RED 0xff0000u
#define GREEN 0x00ff00u
static uint32_t *picture;          /* BASE x 4 at most, `scale` x BASE in use, rows `width` apart */
static int scale = 1;
static bool no_picture, zero_size; /* 1.7.7: the machine hands no picture (NULL) or a 0 x 0 one, as a session just reopened may */
/* 1.9.0: the plain path with a visible picture smaller than the store (only that rectangle is uploaded); what lies past it is
 * blue, never shown */
static bool smaller;
#define SMALL_W (BASE_W - 64)
#define SMALL_H (BASE_H - 16)
#define BLUE 0x0000ffu
static uint64_t frames;
static uint16_t last_pad[2];
static int16_t last_axes[2][RRHK_AXES];
static bool last_has[2];
static bool scripted;
static struct { int option, value; } applied[64];
static int apply_count;
static int disc, disc_calls, last_select;
static bool refuse_disc;
static bool stop;
#define EXTRA_KEY (SDL_NUM_SCANCODES + 40)     /* the machine's own option rows (option_rows_hook) */
static bool extra_rows;
static int option_rows_total, machine_key;

static void draw_picture(void) {
    const int w = BASE_W * scale, h = BASE_H * scale;
    if (smaller) {      /* rows BASE_W apart (the store's pitch); the visible SMALL_W x SMALL_H with its red corner, the rest blue */
        for (int y = 0; y < BASE_H; ++y) for (int x = 0; x < BASE_W; ++x)
            picture[(size_t)y * BASE_W + x] = 0xff000000u | (x >= SMALL_W || y >= SMALL_H ? BLUE :
                                                             x >= SMALL_W - 8 && y >= SMALL_H - 8 ? RED : GREEN);
        return;
    }
    for (int y = 0; y < h; ++y) for (int x = 0; x < w; ++x)
        picture[(size_t)y * w + x] = 0xff000000u | (x >= w - 8 && y >= h - 8 ? RED : GREEN);
}
static void gfx_apply(int option, int value) {
    if (apply_count < 64) { applied[apply_count].option = option; applied[apply_count].value = value; }
    ++apply_count;
    if (option == 0) { scale = 1 << value; draw_picture(); }
}
static int width(void) { return zero_size ? 0 : smaller ? SMALL_W : BASE_W * scale; }
static int height(void) { return zero_size ? 0 : smaller ? SMALL_H : BASE_H * scale; }
static int base_width(void) { return BASE_W; }
static int base_height(void) { return BASE_H; }
static const uint32_t *pixels(void) { return no_picture ? NULL : picture; }
static int players(void) { return 2; }
static int resets;
static void reset(void) { ++resets; }
static void pause_machine(bool paused) { (void)paused; }
static size_t audio(int16_t *pcm, size_t capacity) { (void)pcm; (void)capacity; return 0; }
static uint64_t zero(void) { return 0; }
/* D66: the machine's rows of the F1 page: one, or a section longer than a screen when asked. */
static int help_extra, help_end;
static void help_rows(RrhkHelp *help) {
    rrhk_help_note(help, RRHK_HELP_GAME, "Sound CPU: native code");
    for (int i = 0; i < help_extra; ++i) rrhk_help_key(help, RRHK_HELP_MACHINE, SDL_SCANCODE_A + i, RRHK_HELP_CTRL | RRHK_HELP_ALT, "Fast forward");
}
/* The row of a section whose text, or whose key when `text` is NULL, is this one; NULL: none. */
static const RrhkHelpRow *help_row(int section, const char *cap, const char *text) {
    static RrhkHelpRow rows[160];
    const int count = rrhk_help_list(rows, 160);
    for (int i = 0; i < count; ++i)
        if (rows[i].section == section && (!text || !strncmp(rows[i].text, text, strlen(text))) && (!cap || !strcmp(rows[i].cap, cap))) return &rows[i];
    return NULL;
}
static bool script_axes(int player, uint64_t frame, int16_t axes[RRHK_AXES]) {
    (void)frame;
    if (!scripted || player) return false;
    for (int i = 0; i < RRHK_AXES; ++i) axes[i] = (int16_t)(1000 * (i + 1));
    axes[RRHK_AXIS_RY] = -32768;   /* 1.7.6: a recording is given as recorded, its -32768 too */
    return true;
}
static int media_count(void) { return 3; }
static int media_current(void) { return disc; }
static bool media_select(int index) {
    ++disc_calls; last_select = index;
    if (refuse_disc) return false;
    disc = index;
    return true;
}

static int busy_frames;              /* D60, review S2: frames in which the machine cannot save (the Mega Drive's busy bus) */
static bool measured;
static bool run_frame(uint16_t p1, uint16_t p2) {
    ++frames;
    if (busy_frames > 0) --busy_frames;
    last_pad[0] = p1; last_pad[1] = p2;
    for (int p = 0; p < 2; ++p) last_has[p] = rrhk_pad_axes(p, frames, last_axes[p]);
    if (measured) {          /* the timing report's own run: 4 ms of work, then 8 ms of wait */
        const Uint64 begun = SDL_GetPerformanceCounter();
        if (frames & 1) while (SDL_GetPerformanceCounter() - begun < SDL_GetPerformanceFrequency() / 250) {}
        else SDL_Delay(8);
    }
    return !stop;
}

/* The picture as it reached the window: read back before each present while a check asks for it. */
static bool want_question;           /* D54: count the question's gold in the next presented frame (refresh_confirm_script) */
static bool want_saves_line;         /* D60: count the gold of the save menu's last line in the next presented frame */
static int saves_line_gold[2], saves_line_at, saves_loads_before;
static RrhkMachine *saves_machine;   /* the run's machine, for a build without states */
static int question_pixels = -1;
static int count_question(SDL_Renderer *renderer);
static int picture_checks, picture_scale_seen;
static bool picture_ok, want_picture;
static Uint32 read_pixel(SDL_Renderer *renderer, int x, int y) {
    Uint32 value = 0;
    SDL_Rect area = {x, y, 1, 1};
    SDL_RenderReadPixels(renderer, &area, SDL_PIXELFORMAT_ARGB8888, &value, 4);
    return value & 0xffffffu;
}
static int black_seen[RR_FILTERS], black_wrong;
/* the whole presented frame, FNV-1a: the same with the full upload and with the visible rectangle only (an A/B across builds) */
static bool want_digest;
static Uint32 frame_digest;
static int blue_seen;
static bool want_arrows;             /* the scroll arrows of the list drawn, counted in the next picture */
static void save_window(const char *name) {      /* the window as presented last (RR_HELP_SHOTS only) */
    SDL_Renderer *renderer = SDL_GetRenderer(rrhk_window());
    int w = 0, h = 0;
    SDL_GetRendererOutputSize(renderer, &w, &h);
    SDL_Surface *shot = SDL_CreateRGBSurfaceWithFormat(0, w, h, 32, SDL_PIXELFORMAT_ARGB8888);
    if (shot && SDL_RenderReadPixels(renderer, NULL, SDL_PIXELFORMAT_ARGB8888, shot->pixels, shot->pitch) == 0) SDL_SaveBMP(shot, name);
    if (shot) SDL_FreeSurface(shot);
}
static bool want_help_bands;         /* D66: the F1 page's text below the panel, its « below » line, how far its bar is from the top */
static int band_below, band_up, band_down;
static int arrows_up, arrows_down, arrows_all;
static Uint32 digest_frame(SDL_Renderer *renderer) {
    int w = 0, h = 0;
    SDL_GetRendererOutputSize(renderer, &w, &h);
    Uint32 *all = w > 0 && h > 0 ? (Uint32 *)malloc((size_t)w * h * 4) : NULL;
    Uint32 hash = 2166136261u;
    if (!all) return 0;
    SDL_Rect area = {0, 0, w, h};
    if (SDL_RenderReadPixels(renderer, &area, SDL_PIXELFORMAT_ARGB8888, all, w * 4) == 0)
        for (size_t i = 0; i < (size_t)w * h; ++i) {
            const Uint32 value = all[i] & 0xffffffu;
            blue_seen += value == BLUE;
            for (int b = 0; b < 3; ++b) { hash ^= (value >> (8 * b)) & 0xffu; hash *= 16777619u; }
        }
    free(all);
    return hash;
}
static void before_present(SDL_Renderer *renderer) {
    if (want_question) { question_pixels = count_question(renderer); want_question = false; }
    if (want_saves_line && rrhk_ui()->menu == RRHK_MENU_SAVES) {      /* the page's notice is gold, its key hints are not */
        int ox, oy, unit, gold = 0;
        rr_menu_panel_layout(renderer, RRHK_PANEL_PERCENT, &ox, &oy, &unit);
        for (int y = RR_MENU_LAST_LINE * unit; y < (RR_MENU_LAST_LINE + RR_MENU_LINE) * unit; ++y)
            for (int x = 14 * unit; x < 242 * unit; ++x) gold += read_pixel(renderer, ox + x, oy + y) == 0xefc64fu;
        saves_line_gold[saves_line_at] = gold;
        want_saves_line = false;
    }
    if (want_digest && !rrhk_ui()->menu) {
        frame_digest = digest_frame(renderer);
        fprintf(stderr, "[check] smaller picture, presented frame digest %08x\n", (unsigned)frame_digest);
        want_digest = false;
    }
    if ((no_picture || zero_size) && !rrhk_ui()->menu) {    /* 1.7.7: no picture, whatever the filter: black (the last one was green) */
        int w = 0, h = 0;
        SDL_GetRendererOutputSize(renderer, &w, &h);
        const int filter = rrhk_ui()->filter;
        if (w > 0 && read_pixel(renderer, w / 2, h / 2) == 0 && read_pixel(renderer, w / 4, h / 4) == 0 &&
            read_pixel(renderer, w * 3 / 4, h * 3 / 4) == 0 && filter >= 0 && filter < RR_FILTERS) ++black_seen[filter];
        else ++black_wrong;
    }
    if (want_arrows && rrhk_ui()->menu) {      /* the scroll arrows: gold pixels in the right edge's column (x 244 to 249) */
        int ox, oy, unit;
        rr_menu_panel_layout(renderer, RRHK_PANEL_PERCENT, &ox, &oy, &unit);
        arrows_up = arrows_down = arrows_all = 0;
        for (int y = RR_MENU_FIRST_LINE * unit; y < RR_MENU_HINT_LINE * unit; ++y)
            for (int x = 244 * unit; x < 250 * unit; ++x) {
                if (read_pixel(renderer, ox + x, oy + y) != 0xefc64fu) continue;
                ++arrows_all;
                if (y >= 31 * unit && y < 41 * unit) ++arrows_up;
                if (y >= 151 * unit && y < 161 * unit) ++arrows_down;
            }
        want_arrows = false;
    }
    if (want_help_bands && rrhk_ui()->menu == RRHK_MENU_HELP) {
        int ox, oy, unit;
        rr_menu_panel_layout(renderer, RRHK_PANEL_PERCENT, &ox, &oy, &unit);
        band_below = band_down = 0; band_up = -1;
        for (int y = 0; y < 192 * unit; ++y)
            for (int x = 6 * unit; x < 250 * unit; ++x) {
                const Uint32 v = read_pixel(renderer, ox + x, oy + y);
                if (v != 0xefc64fu && v != 0xffde80u && v != 0xc4a048u) continue;      /* gold, accent, hint */
                if (y >= 186 * unit) ++band_below;
                if (x < 20 * unit && y >= 164 * unit && y < 174 * unit) ++band_down;       /* the « v » */
                if (band_up < 0 && x >= 246 * unit && x < 248 * unit && y >= 43 * unit && y < 163 * unit) band_up = y / unit - 43;
            }
        want_help_bands = false;
    }
    if (!want_picture || rrhk_ui()->menu) return;
    const SDL_Rect dst = rrhk_game_rect(renderer);
    picture_ok = dst.w > 0 && read_pixel(renderer, dst.x + dst.w - 1, dst.y + dst.h - 1) == RED &&
        read_pixel(renderer, dst.x, dst.y) == GREEN && read_pixel(renderer, dst.x + dst.w / 2, dst.y + dst.h / 2) == GREEN;
    picture_scale_seen = scale;
    ++picture_checks;
    want_picture = false;
}

/* ---- the controller: one virtual pad with a rumble callback ---- */
static SDL_Joystick *stick;
static int rumble_calls;
static Uint16 rumble_low, rumble_high;
static int SDLCALL rumble(void *userdata, Uint16 low, Uint16 high) {
    (void)userdata; ++rumble_calls; rumble_low = low; rumble_high = high;
    return 0;
}
static void axis(SDL_GameControllerAxis which, int value) { if (stick) CHECK(SDL_JoystickSetVirtualAxis(stick, which, (Sint16)value) == 0); }
static void button(SDL_GameControllerButton which, bool down) { if (stick) CHECK(SDL_JoystickSetVirtualButton(stick, which, down ? 1 : 0) == 0); }

static void key(SDL_Scancode code) {
    SDL_Event event;
    memset(&event, 0, sizeof event);
    event.type = SDL_KEYDOWN; event.key.state = SDL_PRESSED;
    event.key.keysym.scancode = code; event.key.keysym.sym = SDL_GetKeyFromScancode(code);
    SDL_PushEvent(&event);
    event.type = SDL_KEYUP; event.key.state = SDL_RELEASED;
    SDL_PushEvent(&event);
}
/* F3's stops: the CRT looks count once, in the form « Curved screen » says; no LCD look, and with a graphics page no xBR nor Scale2x. */
enum { LOOKS_2D = RR_MENU_LOOKS - 2 - RR_CRT_STYLES, LOOKS_3D = LOOKS_2D - 2 };
/* D57: Up or Down from the selected row of the options list to the row whose key is `which` (the parts move rows, not keys). */
static void option_to(int which) {
    const int target = rrhk_option_index(which);
    CHECK(target >= 0);
    CHECK(!rrhk_option_idle(target));          /* the greyed rows are passed over: no press stops on them, and none goes there */
    for (int k = rrhk_option_selected(); k > target; --k) if (!rrhk_option_idle(k)) key(SDL_SCANCODE_UP);
    for (int k = rrhk_option_selected(); k < target; ++k) if (!rrhk_option_idle(k)) key(SDL_SCANCODE_DOWN);
}
/* D60: the save menu's tile comes first on F2's main page where the machine keeps quick states (rrhk_saves_offered), and F2
 * selects it; Controls is the tile after it. home_tile: Controls' place. */
static int home_tile(void) { return 0; }
/* F2 opens on the first tile (the save menu's where it is offered); then Right to Controls. */
static void to_controls(void) { key(SDL_SCANCODE_F2); }       /* F2 opens on Controls (Arthur, 7 December 2026) */
/* F2, then Left until the n-th tile from the end (1: Quit), wrapping from the first tile. */
static void hub_from_end(int n) { key(SDL_SCANCODE_F2); for (int i = n; i > 0; --i) key(SDL_SCANCODE_LEFT); }
/* F2 and the save menu's tile (Controls, Display, Options, ..., Saves: Arthur's order of 7 December 2026). */
/* Arthur's F2 menu (7 December 2026), on any machine: Controls, Display, Options first, Saves after the machine's pages, Restart
 * then Quit last; the lines balanced (one up to three tiles, else two or more lines differing by one at most, never 5 + 1). */
static void hub_order_and_lines(const char *machine) {
    const int quit = rrhk_hub_tile_of("quit"), restart = rrhk_hub_tile_of("restart"), saves = rrhk_hub_tile_of("saves");
    const int machine_tile = rrhk_hub_tile_of("machine");
    int lines[4];
    const int n = rrhk_hub_lines(lines, 4), tiles = quit + 1;
    fprintf(stderr, "[check] F2 tiles, %s: %d in %d line(s):", machine, tiles, n);
    for (int i = 0; i < n; ++i) fprintf(stderr, " %d", lines[i]);
    fprintf(stderr, "\n");
    CHECK(rrhk_hub_tile_of("controls") == 0 && rrhk_hub_tile_of("display") == 1 && rrhk_hub_tile_of("options") == 2);
    CHECK(machine_tile < 0 || (machine_tile > 2 && (saves < 0 || machine_tile < saves)));
    CHECK(rrhk_hub_tile_of("help") == quit - 1 && (restart < 0 || restart == quit - 2));
    CHECK(tiles <= 3 ? n == 1 : n >= 2);
    for (int i = 1; i < n; ++i) CHECK(lines[i] <= lines[0] && lines[0] - lines[i] <= 1);
}
static void hub_to(const char *name) { key(SDL_SCANCODE_F2); for (int i = rrhk_hub_tile_of(name); i > 0; --i) key(SDL_SCANCODE_RIGHT); }
static void open_saves(void) { hub_to("saves"); key(SDL_SCANCODE_RETURN); }
static void hold_key(SDL_Scancode code, bool down) {      /* a real press lasts more than one iteration */
    SDL_Event event;
    memset(&event, 0, sizeof event);
    event.type = down ? SDL_KEYDOWN : SDL_KEYUP; event.key.state = down ? SDL_PRESSED : SDL_RELEASED;
    event.key.keysym.scancode = code; event.key.keysym.sym = SDL_GetKeyFromScancode(code);
    SDL_PushEvent(&event);
}
static RrhkMachine full;           /* the 3D machine, defined below */
static int f3_round;               /* the 3D machine's F3 round (D67), in steps of its own */
static int ini(const wchar_t *section, const wchar_t *name) { return rr_ini_int(section, name, -1000, rrhk_ui()->ini_file); }

/* ---- the scripts, one step per loop iteration (frame_start runs even while a menu is open) ---- */
static int step;
static uint64_t frames_mark;

static void full_script(void) {
    RrhkUi *ui = rrhk_ui();
    switch (step++) {
    case 0:     /* the window opened: each option applied once, at its default; the renderer's limit is known */
        CHECK(apply_count == 2);
        CHECK(applied[0].option == 0 && applied[0].value == 0 && applied[1].option == 1 && applied[1].value == 0);
        { int w = -1, h = -1; CHECK(rrhk_picture_limit(&w, &h)); CHECK(w >= 0 && h >= 0); }
        CHECK(ui->pads[0] != NULL && ui->pads[1] == NULL);
        CHECK(ui->rumble == 1 && ui->deadzone[0] == 0);
        {   /* an action the machine handles itself: who pressed it, in play only; the binding is put back */
            const SDL_Scancode bound_key = ui->keys[0][A_ANALOG];
            const SDL_GameControllerButton bound_button = ui->buttons[0][A_ANALOG];
            SDL_Event e;
            ui->keys[0][A_ANALOG] = SDL_SCANCODE_F9;
            ui->buttons[0][A_ANALOG] = SDL_CONTROLLER_BUTTON_MISC1;
            memset(&e, 0, sizeof e);
            e.type = SDL_KEYDOWN; e.key.keysym.scancode = SDL_SCANCODE_F9;
            CHECK(rrhk_action_pressed(&e, A_ANALOG) == 1u);
            e.key.repeat = 1;
            CHECK(rrhk_action_pressed(&e, A_ANALOG) == 0);
            e.key.repeat = 0;
            e.key.keysym.scancode = SDL_SCANCODE_F10;
            CHECK(rrhk_action_pressed(&e, A_ANALOG) == 0);
            e.key.keysym.scancode = SDL_SCANCODE_F9;
            ui->menu = RRHK_MENU_OPTIONS;
            CHECK(rrhk_action_pressed(&e, A_ANALOG) == 0);
            ui->menu = 0;
            memset(&e, 0, sizeof e);
            e.type = SDL_CONTROLLERBUTTONDOWN; e.cbutton.button = SDL_CONTROLLER_BUTTON_MISC1;
            e.cbutton.which = SDL_JoystickInstanceID(SDL_GameControllerGetJoystick(ui->pads[0]));
            CHECK(rrhk_action_pressed(&e, A_ANALOG) == 1u);
            e.cbutton.which = -1;      /* a gamepad no player holds */
            CHECK(rrhk_action_pressed(&e, A_ANALOG) == 0);
            ui->keys[0][A_ANALOG] = bound_key;
            ui->buttons[0][A_ANALOG] = bound_button;
        }
        CHECK(!rrhk_action_held(0, A_LEFT));
        CHECK(strstr(SDL_GetWindowTitle(rrhk_window()), "| " RRHK_CORE_CAPTION) != NULL);
        axis(SDL_CONTROLLER_AXIS_LEFTX, 20000); axis(SDL_CONTROLLER_AXIS_LEFTY, -30000);
        axis(SDL_CONTROLLER_AXIS_RIGHTX, -12345); axis(SDL_CONTROLLER_AXIS_RIGHTY, 32767);
        break;
    case 3:     /* past D1's threshold, the left stick is no direction on a machine that reads the sticks; the raw axes at 0 % */
        CHECK((last_pad[0] & (UP_BIT | DOWN_BIT | LEFT_BIT | RIGHT_BIT)) == 0);
        CHECK(last_has[0]);
        CHECK(last_axes[0][RRHK_AXIS_LX] == 20000 && last_axes[0][RRHK_AXIS_LY] == -30000);
        CHECK(last_axes[0][RRHK_AXIS_RX] == -12345 && last_axes[0][RRHK_AXIS_RY] == 32767);
        CHECK(!last_has[1]);       /* player 2 has no pad: centred */
        for (int i = 0; i < RRHK_AXES; ++i) CHECK(last_axes[1][i] == 0);
        {   /* 1.7.6: SDL's -32768 (left or top edge) is given as -32767, the sticks symmetric for the cores; 32767 stays */
            int16_t a[RRHK_AXES];
            axis(SDL_CONTROLLER_AXIS_LEFTX, -32768); axis(SDL_CONTROLLER_AXIS_LEFTY, -32768);
            axis(SDL_CONTROLLER_AXIS_RIGHTX, -32768); axis(SDL_CONTROLLER_AXIS_RIGHTY, 32767);
            SDL_GameControllerUpdate();
            CHECK(SDL_GameControllerGetAxis(ui->pads[0], SDL_CONTROLLER_AXIS_LEFTX) == -32768);   /* the pad really gives it */
            CHECK(rrhk_pad_axes(0, frames, a));
            CHECK(a[RRHK_AXIS_LX] == -32767 && a[RRHK_AXIS_LY] == -32767);
            CHECK(a[RRHK_AXIS_RX] == -32767 && a[RRHK_AXIS_RY] == 32767);
            for (int i = 0; i < RRHK_AXES; ++i) axis((SDL_GameControllerAxis)(SDL_CONTROLLER_AXIS_LEFTX + i), 0);
        }
        button(SDL_CONTROLLER_BUTTON_DPAD_LEFT, true);
        break;
    case 6:     /* the d-pad keeps the directions */
        CHECK(last_pad[0] == LEFT_BIT);
        CHECK(rrhk_action_held(0, A_LEFT));
        button(SDL_CONTROLLER_BUTTON_DPAD_LEFT, false);
        rrhk_deadzone_step(0, false); rrhk_deadzone_step(0, false);
        CHECK(ui->deadzone[0] == 10);
        CHECK(ini(L"Test3D.Gamepad.Player1", L"deadzone") == 10);
        axis(SDL_CONTROLLER_AXIS_LEFTX, 2000); axis(SDL_CONTROLLER_AXIS_LEFTY, 0);
        axis(SDL_CONTROLLER_AXIS_RIGHTX, 0); axis(SDL_CONTROLLER_AXIS_RIGHTY, 0);
        break;
    case 9:     /* inside a 10 % dead zone: centred */
        CHECK(last_axes[0][RRHK_AXIS_LX] == 0 && last_axes[0][RRHK_AXIS_LY] == 0);
        axis(SDL_CONTROLLER_AXIS_LEFTX, 32767);
        break;
    case 12:    /* the edge still gives full scale */
        CHECK(last_axes[0][RRHK_AXIS_LX] == 32767 && last_axes[0][RRHK_AXIS_LY] == 0);
        {   /* a square-range pad: its corners still reach full scale on both axes; on the circle, the values stay */
            static const int corners[][4] = {{32767, 32767, 32767, 32767}, {-32768, 32767, -32768, 32767},
                                             {-32768, -32768, -32768, -32768}, {23170, 23170, 23170, 23170}};
            for (size_t c = 0; c < sizeof corners / sizeof corners[0]; ++c) {
                int16_t a[RRHK_AXES];
                axis(SDL_CONTROLLER_AXIS_LEFTX, corners[c][0]); axis(SDL_CONTROLLER_AXIS_LEFTY, corners[c][1]);
                SDL_GameControllerUpdate();
                CHECK(rrhk_pad_axes(0, frames, a));
                CHECK(a[RRHK_AXIS_LX] >= corners[c][2] - 2 && a[RRHK_AXIS_LX] <= corners[c][2] + 2);
                CHECK(a[RRHK_AXIS_LY] >= corners[c][3] - 2 && a[RRHK_AXIS_LY] <= corners[c][3] + 2);
                CHECK(a[RRHK_AXIS_LX] >= -32767 && a[RRHK_AXIS_LY] >= -32767);   /* the dead zone keeps the sticks symmetric */
            }
            axis(SDL_CONTROLLER_AXIS_LEFTY, 0);
        }
        axis(SDL_CONTROLLER_AXIS_LEFTX, 18022);       /* 55 %: (55 - 10) / 90 = half the range */
        break;
    case 15:
        CHECK(last_axes[0][RRHK_AXIS_LX] >= 16380 && last_axes[0][RRHK_AXIS_LX] <= 16387);
        scripted = true;
        break;
    case 18:    /* a replay's axes, as recorded */
        CHECK(last_has[0] && last_axes[0][0] == 1000 && last_axes[0][1] == 2000 && last_axes[0][2] == 3000 && last_axes[0][3] == -32768);
        scripted = false;
        axis(SDL_CONTROLLER_AXIS_LEFTX, 0);
        /* F2 opens the tiles (1.7.4; 1.9.0: Enter on Controls, then Right is player 1's gamepad), Enter opens its page; Up wraps
         * to the last row (1.7.6: Restore
         * defaults), Up again: the Stick dead zone row; Enter steps it */
        to_controls(); key(SDL_SCANCODE_RETURN); key(SDL_SCANCODE_RIGHT); key(SDL_SCANCODE_RETURN); key(SDL_SCANCODE_UP); key(SDL_SCANCODE_UP);
        key(SDL_SCANCODE_RETURN);
        break;
    case 19:
        CHECK(ui->menu == RRHK_MENU_CONTROLS && ui->gamepad_page == 1 && ui->player == 0);
        CHECK(rrhk_page_rows() == ACTIONS + RRHK_COMBO_ROWS + 7);
        CHECK(rrhk_deadzone_row() && !rrhk_device_row() && !rrhk_restore_row());
        CHECK(ui->deadzone[0] == 15);
        /* 1.7.6: the combinations (one more with Previous look, 16 Dec 2026) and Restore defaults: the page shows fourteen, the selected row (Up twice in one frame) the last */
        CHECK(rrhk_page_scroll() == ACTIONS + RRHK_COMBO_ROWS + 7 - 15);
        key(SDL_SCANCODE_UP);      /* the Gamepad row is just above it */
        break;
    case 20:
        CHECK(rrhk_device_row() && !rrhk_deadzone_row());
        key(SDL_SCANCODE_DOWN); key(SDL_SCANCODE_DELETE);
        break;
    case 21:
        CHECK(ui->deadzone[0] == 0 && ini(L"Test3D.Gamepad.Player1", L"deadzone") == 0);
        /* D51: a machine's own default (an arcade cabinet's 15 %) is what Delete and Restore defaults give back; out of range, 0 */
        full.stick_deadzone = 15; rrhk_deadzone_step(0, true); CHECK(ui->deadzone[0] == 15 && ini(L"Test3D.Gamepad.Player1", L"deadzone") == 15);
        full.stick_deadzone = 99; rrhk_deadzone_step(0, true); CHECK(ui->deadzone[0] == 0);
        full.stick_deadzone = 0; rrhk_deadzone_step(0, true); CHECK(ui->deadzone[0] == 0 && ini(L"Test3D.Gamepad.Player1", L"deadzone") == 0);
        /* the window moves only when the selected row would leave it */
        ui->row = ACTIONS + RRHK_COMBO_ROWS + 7 - 14; CHECK(rrhk_page_scroll() == ACTIONS + RRHK_COMBO_ROWS + 7 - 15);
        ui->row = 0; CHECK(rrhk_page_scroll() == 0);
        ui->row = 13; CHECK(rrhk_page_scroll() == 0);
        ui->row = 16; CHECK(rrhk_page_scroll() == 3);
        ui->row = 0; CHECK(rrhk_page_scroll() == 0);
        key(SDL_SCANCODE_F2);          /* F2 closes its page and its tiles at once */
        break;
    case 22:    /* 15 December 2026 (D67): F3 walks the looks here too, without xBR and Scale2x: sharp -> light scanlines, and eight
                 * presses go round (the five CRT styles in one form, the two scanlines, sharp) */
        CHECK(ui->menu == 0 && ui->filter == 0);
        key(SDL_SCANCODE_F3);
        break;
    case 23:
        if (!f3_round) {
            CHECK(ui->menu == 0 && ui->filter == RR_FILTER_SCANLINES_LIGHT && ini(L"Test3D.Video", L"filter") == RR_FILTER_SCANLINES_LIGHT);
            for (int turn = 1; turn < LOOKS_3D; ++turn) key(SDL_SCANCODE_F3);
            f3_round = 1; --step; break;
        }
        if (f3_round == 1) {
            CHECK(ui->menu == 0 && ui->filter == 0);
            ui->crt_style = 0;             /* the round left the last CRT look's style: soft again, as the rows below expect */
            rrhk_open_graphics();          /* the graphics rows (D57: the first part of the options list); the machine waits */
            f3_round = 2; --step; break;
        }
        CHECK(ui->menu == RRHK_MENU_OPTIONS && rrhk_option_selected() == 0 && rrhk_option_index(RRHK_KEY_GFX_ROW) == 0);
        CHECK(rrhk_graphics_rows() == 6);      /* two options, Filter, CRT style and CRT picture (D35), Restore defaults */
        /* « Curved screen » (30 December 2026) comes right under Filter, CRT mask after CRT picture; with sharp pixels the four are greyed */
        for (int r = 0; r < 5; ++r) CHECK(rrhk_option_index(RRHK_KEY_GFX_ROW + r) == r + (r > 2) && rrhk_option_part(r) == RRHK_PART_GRAPHICS);
        CHECK(rrhk_option_index(RRHK_KEY_CRT_CURVED) == 3 && rrhk_option_index(RRHK_KEY_CRT_MASK) == 6);
        for (int r = 0; r < 8; ++r) CHECK(rrhk_option_idle(r) == (r >= 3 && r <= 6));
        /* Restore defaults closes the Graphics part, after F4 Display, Real full screen (D54) and Sync to display */
        CHECK(rrhk_option_index(RRHK_KEY_GFX_ROW + 5) == rrhk_option_index(RRHK_KEY_SYNC) + 1);
        CHECK(rrhk_option_part(rrhk_option_index(RRHK_KEY_GFX_ROW + 5) + 1) == RRHK_PART_MISC);
        CHECK(rrhk_option_index(SDL_SCANCODE_F3) < 0);       /* no « F3 Graphics » row: the rows are here */
        frames_mark = frames;
        key(SDL_SCANCODE_RETURN);
        break;
    case 24:    /* applied at once, kept */
        CHECK(apply_count == 3 && applied[2].option == 0 && applied[2].value == 1);
        CHECK(ui->gfx[0] == 1 && rrhk_gfx_value(0) == 1 && ini(L"Test3D.Video", L"resolution") == 1);
        key(SDL_SCANCODE_DOWN); key(SDL_SCANCODE_MINUS);    /* backwards wraps: Dithering 0 -> 1 */
        break;
    case 25:
        CHECK(apply_count == 4 && applied[3].option == 1 && applied[3].value == 1 && ini(L"Test3D.Video", L"dither") == 1);
        /* the kit's Filter row, F3's looks without the pixel-art filters (a 3D machine, 30 Nov 2026; G9): sharp -> light scanlines */
        key(SDL_SCANCODE_DOWN); key(SDL_SCANCODE_RETURN);
        break;
    case 26:
        CHECK(ui->filter == RR_FILTER_SCANLINES_LIGHT && ini(L"Test3D.Video", L"filter") == RR_FILTER_SCANLINES_LIGHT);
        key(SDL_SCANCODE_MINUS);
        break;
    case 27:
        CHECK(ui->filter == 0 && ini(L"Test3D.Video", L"filter") == 0);
        /* past the two scanlines to the first CRT look, light and flat; Curved screen ON; the CRT style row: light, soft, sharp (F3's
         * order, Arthur 7 Dec 2026); the CRT picture row: Console resolution (D35, 30 Nov 2026) */
        for (int k = 0; k < 3; ++k) key(SDL_SCANCODE_RETURN);
        key(SDL_SCANCODE_DOWN); key(SDL_SCANCODE_RETURN);
        key(SDL_SCANCODE_DOWN); key(SDL_SCANCODE_RETURN); key(SDL_SCANCODE_RETURN);
        key(SDL_SCANCODE_DOWN); key(SDL_SCANCODE_RETURN);
        break;
    case 28:
        CHECK(ui->filter == RR_FILTER_CRT_CURVED && ini(L"Test3D.Video", L"filter") == RR_FILTER_CRT_CURVED && ini(L"Test3D.Video", L"crt_curved") == 1);
        CHECK(ui->crt_style == 1 && ini(L"Test3D.Video", L"crt_style") == 1);
        CHECK(!strcmp(rrhk_crt_style_name(ui->crt_style), "Sharp"));
        CHECK(ui->crt_picture == 1 && ini(L"Test3D.Video", L"crt_picture") == 1);
        option_to(RRHK_KEY_GFX_ROW + 5); key(SDL_SCANCODE_RETURN);     /* Restore defaults: the machine's style, the internal resolution */
        break;
    case 29:
        CHECK(ui->gfx[0] == 0 && ui->gfx[1] == 0 && ui->filter == 0);
        CHECK(!rrhk_crt_curved() && ini(L"Test3D.Video", L"crt_curved") == 0);    /* flat again, as a first start */
        CHECK(ui->crt_style == 0 && ini(L"Test3D.Video", L"crt_style") == 0);   /* changed, then put back and kept */
        CHECK(ui->crt_picture == 0 && ini(L"Test3D.Video", L"crt_picture") == 0);
        CHECK(ini(L"Test3D.Video", L"resolution") == 0 && ini(L"Test3D.Video", L"dither") == 0 && ini(L"Test3D.Video", L"filter") == 0);
        CHECK(apply_count == 6 && applied[4].option == 0 && applied[4].value == 0 && applied[5].option == 1 && applied[5].value == 0);
        CHECK(frames == frames_mark);      /* the machine did not run while the list was open */
        option_to(RRHK_KEY_GFX_ROW);
        key(SDL_SCANCODE_RETURN);          /* back to row 0: 2x */
        key(SDL_SCANCODE_ESCAPE);          /* Esc closes it */
        break;
    case 30:
        CHECK(ui->menu == 0 && ui->gfx[0] == 1 && scale == 2);
        want_picture = true;
        break;
    case 32:    /* the 640 x 480 picture reached the window whole: the texture grew */
        CHECK(picture_checks == 1 && picture_ok && picture_scale_seen == 2);
        CHECK(frames > frames_mark);
        rrhk_open_graphics(); key(SDL_SCANCODE_DOWN); key(SDL_SCANCODE_DOWN); key(SDL_SCANCODE_RETURN); key(SDL_SCANCODE_ESCAPE);
        break;
    case 33:    /* 30 Nov 2026: a 3D machine is offered no Scale2x nor xBR: the row went from sharp pixels to the light scanlines
                 * (G9); back to sharp */
        CHECK(ui->menu == 0 && ui->filter == RR_FILTER_SCANLINES_LIGHT);
        rrhk_open_graphics(); key(SDL_SCANCODE_DOWN); key(SDL_SCANCODE_DOWN); key(SDL_SCANCODE_MINUS); key(SDL_SCANCODE_ESCAPE);
        break;
    case 34:
        CHECK(ui->menu == 0 && ui->filter == 0);
        want_picture = true;
        break;
    case 36:    /* the grown store again, sharp pixels */
        CHECK(picture_checks == 2 && picture_ok && picture_scale_seen == 2);
        rrhk_open_graphics(); key(SDL_SCANCODE_RETURN); key(SDL_SCANCODE_ESCAPE);    /* 4x */
        break;
    case 37:
        CHECK(ui->gfx[0] == 2 && scale == 4);
        want_picture = true;
        break;
    case 40:
        CHECK(picture_checks == 3 && picture_ok && picture_scale_seen == 4);
        /* backwards, eight steps make the whole cycle (G9: the five CRT styles, the two scanlines, sharp; no xBR, no Scale2x) */
        rrhk_open_graphics(); key(SDL_SCANCODE_DOWN); key(SDL_SCANCODE_DOWN);
        for (int turn = 0; turn < LOOKS_3D; ++turn) key(SDL_SCANCODE_MINUS);
        key(SDL_SCANCODE_ESCAPE);
        break;
    case 41:    /* 4x, sharp pixels */
        CHECK(ui->filter == 0);
        want_picture = true;
        break;
    case 44:
        CHECK(picture_checks == 4 && picture_ok && picture_scale_seen == 4);
        /* rumble reaches the pad; player 2 has none */
        rrhk_rumble(0, 1000, 2000, 10000);
        CHECK(rumble_calls == 1 && rumble_low == 1000 && rumble_high == 2000);
        rrhk_rumble(1, 3000, 4000, 10000);
        CHECK(rumble_calls == 1);
        /* the Vibration row of the options list (Misc, D57) */
        ui->menu = RRHK_MENU_OPTIONS;
        CHECK(rrhk_option_part(rrhk_option_index(RRHK_KEY_RUMBLE)) == RRHK_PART_MISC);
        option_to(RRHK_KEY_RUMBLE);
        key(SDL_SCANCODE_RETURN);
        break;
    case 45:    /* off: the vibration stops, none starts, kept */
        CHECK(ui->menu == RRHK_MENU_OPTIONS && ui->rumble == 0);
        CHECK(rumble_calls == 2 && rumble_low == 0 && rumble_high == 0);
        CHECK(ini(L"Manettes", L"rumble") == 0);
        rrhk_rumble(0, 5000, 6000, 10000);
        CHECK(rumble_calls == 2);
        key(SDL_SCANCODE_RETURN);
        break;
    case 46:
        CHECK(ui->rumble == 1 && ini(L"Manettes", L"rumble") == 1);
        rrhk_rumble(0, 7000, 8000, 10000);
        CHECK(rumble_calls == 3 && rumble_low == 7000 && rumble_high == 8000);
        key(SDL_SCANCODE_ESCAPE);
        break;
    case 47:    /* Change disc: the key */
        CHECK(ui->menu == 0);
        key(SDL_SCANCODE_C);
        break;
    case 48:
        CHECK(disc == 1 && disc_calls == 1 && !strcmp(ui->status, "Disc 2/3"));
        button(SDL_CONTROLLER_BUTTON_PADDLE1, true);
        break;
    case 49:    /* the pad button */
        CHECK(disc == 2 && disc_calls == 2 && !strcmp(ui->status, "Disc 3/3"));
        CHECK(last_pad[0] == 0);   /* a host action is no bit of the pad word */
        button(SDL_CONTROLLER_BUTTON_PADDLE1, false);
        refuse_disc = true;
        key(SDL_SCANCODE_C);
        break;
    case 50:    /* refused: the disc in place */
        CHECK(disc == 2 && disc_calls == 3 && last_select == 0 && !strcmp(ui->status, "Disc 3/3"));
        refuse_disc = false;
        key(SDL_SCANCODE_C);
        break;
    case 51:    /* after the last, the first; in French too */
        CHECK(disc == 0 && disc_calls == 4 && !strcmp(ui->status, "Disc 1/3"));
        rr_language_set(1); ui->language = 1;
        key(SDL_SCANCODE_C);
        break;
    case 52:
        CHECK(disc == 1 && !strcmp(ui->status, "Disque 2/3"));
        CHECK(!strcmp(rr_tr("Stick dead zone: %s"), "Zone morte du stick : %s"));
        CHECK(!strcmp(rr_tr("Retro-Recomp - Graphics"), "Retro-Recomp - Graphismes"));
        rr_language_set(0); ui->language = 0;
        key(SDL_SCANCODE_F1); key(SDL_SCANCODE_C);    /* nothing in a menu */
        break;
    case 53:
        CHECK(ui->menu == RRHK_MENU_HELP && disc == 1 && disc_calls == 5);
        key(SDL_SCANCODE_ESCAPE);
        break;
    case 54:    /* 4x stays saved; a damaged value for the next start */
        CHECK(ui->menu == 0 && ui->gfx[0] == 2 && ini(L"Test3D.Video", L"resolution") == 2);
        CHECK(rr_ini_set(L"Test3D.Video", L"dither", L"7", ui->ini_file));
        CHECK(rr_ini_set(L"Test3D.Video", L"crt_style", L"5", ui->ini_file));   /* a style this build does not know (D35) */
        /* the triggers are L2 and R2 here: buttons of the pad, no longer the speed controls of player 1 */
        axis(SDL_CONTROLLER_AXIS_TRIGGERRIGHT, 32767);
        break;
    case 57:
        CHECK(last_pad[0] == R2_BIT && ui->fast_hold == 0 && ui->max_speed == 0);
        axis(SDL_CONTROLLER_AXIS_TRIGGERRIGHT, -32768); axis(SDL_CONTROLLER_AXIS_TRIGGERLEFT, 32767);
        break;
    case 60:
        CHECK(last_pad[0] == L2_BIT && ui->fast_hold == 0 && ui->max_speed == 0);
        axis(SDL_CONTROLLER_AXIS_TRIGGERLEFT, -32768);
        /* F2 captures a trigger: the first gamepad page, the L1 row, Enter, then the left trigger */
        to_controls(); key(SDL_SCANCODE_RETURN); key(SDL_SCANCODE_RIGHT); key(SDL_SCANCODE_RETURN);
        for (int row = 0; row < A_L1; ++row) key(SDL_SCANCODE_DOWN);
        key(SDL_SCANCODE_RETURN);
        break;
    case 61:
        CHECK(ui->menu == RRHK_MENU_CONTROLS && ui->gamepad_page == 1 && ui->row == A_L1 && ui->capturing);
        axis(SDL_CONTROLLER_AXIS_TRIGGERLEFT, 32767);
        break;
    case 62:    /* bound, swapped with L2 (which had it), kept */
        CHECK(!ui->capturing && ui->buttons[0][A_L1] == RRHK_PAD_LEFT_TRIGGER && ui->buttons[0][A_L2] == SDL_CONTROLLER_BUTTON_LEFTSHOULDER);
        CHECK(ini(L"Test3D.Gamepad.Player1", L"L1") == (int)RRHK_PAD_LEFT_TRIGGER);
        CHECK(ini(L"Test3D.Gamepad.Player1", L"L2") == (int)SDL_CONTROLLER_BUTTON_LEFTSHOULDER);
        axis(SDL_CONTROLLER_AXIS_TRIGGERLEFT, -32768);
        key(SDL_SCANCODE_F2);          /* F2 closes its page and its tiles at once; L1 stays on the left trigger for the next start */
        break;
    case 63:    /* D44: a trigger on a host-side row (Change disc) is a combination like another; R2 is Fast forward's: the page asks, Esc keeps */
        CHECK(ui->menu == 0);
        to_controls(); key(SDL_SCANCODE_RETURN); key(SDL_SCANCODE_RIGHT); key(SDL_SCANCODE_RETURN);
        for (int row = 0; row < A_DISC; ++row) key(SDL_SCANCODE_DOWN);
        key(SDL_SCANCODE_RETURN);
        break;
    case 64:
        CHECK(ui->menu == RRHK_MENU_CONTROLS && ui->row == A_DISC && rrhk_action_combo_here(A_DISC) && !ui->capturing);
        axis(SDL_CONTROLLER_AXIS_TRIGGERRIGHT, 32767);
        break;
    case 65:
        if (rrhk_action_combo_here(A_DISC)) { axis(SDL_CONTROLLER_AXIS_TRIGGERRIGHT, -32768); --step; break; }
        CHECK(rrhk_combo_moving() && ui->buttons[0][A_DISC] == SDL_CONTROLLER_BUTTON_PADDLE1 && ui->buttons[0][A_R2] == RRHK_PAD_RIGHT_TRIGGER);
        CHECK(!strcmp(ui->status, "Fast forward uses it: move it here?"));
        key(SDL_SCANCODE_ESCAPE); key(SDL_SCANCODE_F2);     /* cancel the binding, close F2 */
        break;
    case 66:    /* the options list with more lines than it shows at once: the machine adds six rows */
        CHECK(ui->menu == 0 && !ui->capturing);
        extra_rows = true;
        ui->menu = RRHK_MENU_OPTIONS;
        option_rows_total = rrhk_option_count();
        /* D57: Graphics (the two options, Filter, Curved screen, CRT style, CRT picture, CRT mask, F4, Real full screen, Fit, Sync, Restore), Misc (Settings, F7, F6,
         * the machine's four plain rows, Vibration, M Sound, Volume, Audio filter, Output device, Pad light (D61), Start-up
         * reminders), Optimisations (the machine's two CPU-speed rows, ` Max speed, F12): 30 rows and three titles, 33 lines:
         * no row has a note here (Arthur, 7 December 2026).
         * Pad light near the end of Misc, after the sound's rows (Arthur, 7 December 2026) */
        CHECK(option_rows_total == 30);
        CHECK(rrhk_option_index(RRHK_KEY_PAD_LIGHT) == rrhk_option_index(RRHK_KEY_START_HELP) - 1);
        CHECK(rrhk_option_index(RRHK_KEY_PAD_LIGHT) > rrhk_option_index(SDL_SCANCODE_M) + 3);
        CHECK(rrhk_option_part(rrhk_option_index(EXTRA_KEY)) == RRHK_PART_OPTIMISATIONS && rrhk_option_part(rrhk_option_index(EXTRA_KEY + 3)) == RRHK_PART_OPTIMISATIONS);
        CHECK(rrhk_option_part(rrhk_option_index(EXTRA_KEY + 1)) == RRHK_PART_MISC && rrhk_option_part(rrhk_option_index(EXTRA_KEY + 5)) == RRHK_PART_MISC);
        CHECK(rrhk_option_index(SDL_SCANCODE_F12) == option_rows_total - 1 && rrhk_option_index(SDL_SCANCODE_GRAVE) == option_rows_total - 2);
        CHECK(rrhk_option_index(RRHK_KEY_PRECISION) < 0);      /* G10: no exact paths to select on this machine: no row */
        option_to(SDL_SCANCODE_F12);
        break;
    case 67:    /* the last row (F12) is reached, the list scrolled to its end; ` Max speed, just above, runs with Enter */
        CHECK(rrhk_option_selected() == option_rows_total - 1 && rrhk_option_scroll() == 33 - 13);
        key(SDL_SCANCODE_UP); key(SDL_SCANCODE_RETURN);
        break;
    case 68:
        CHECK(ui->max_speed == 1);
        key(SDL_SCANCODE_RETURN);
        option_to(RRHK_KEY_GFX_ROW);                         /* back to the first row */
        break;
    case 69:    /* the first row with its part's title above it: the list from its top */
        CHECK(ui->max_speed == 0 && rrhk_option_selected() == 0 && rrhk_option_scroll() == 0);
        option_to(EXTRA_KEY + 5);                  /* the machine's third row of slot 1, a plain one: Misc */
        key(SDL_SCANCODE_RETURN);
        break;
    case 70:    /* row 18, line 20: the list moved down by eight lines */
        CHECK(machine_key == EXTRA_KEY + 5 && rrhk_option_selected() == 18 && rrhk_option_scroll() == 8);
        for (int k = 0; k < 6; ++k) key(SDL_SCANCODE_DOWN);
        break;
    case 71:    /* Pad light, row 24, line 26, at the window's foot */
        CHECK(rrhk_option_selected() == 24 && rrhk_option_selected_key() == RRHK_KEY_PAD_LIGHT && rrhk_option_scroll() == 14);
        CHECK(rrhk_option_footer_one());               /* English: the three hints on one line */
        key(SDL_SCANCODE_UP);       /* Output device: still inside the window, which does not move */
        break;
    case 72:    /* 1.7.4: the Start-up reminders row, two rows down, is kept in [Interface] start_help */
        CHECK(rrhk_option_selected() == 23 && rrhk_option_scroll() == 14);
        CHECK(ini(L"Interface", L"start_help") == -1000);
        option_to(RRHK_KEY_START_HELP); key(SDL_SCANCODE_RETURN);
        break;
    case 73:
        CHECK(rrhk_option_selected() == 25 && ini(L"Interface", L"start_help") == 0);
        key(SDL_SCANCODE_RETURN);
        break;
    case 74:
        CHECK(ini(L"Interface", L"start_help") == 1);
        /* Up from Settings, the first row of Misc: its title comes into the window with it */
        option_to(RRHK_KEY_PROFILE);
        break;
    case 75:
        CHECK(rrhk_option_selected() == 12 && rrhk_option_scroll() == 13);     /* MISC's title, line 13, at the top */
        key(SDL_SCANCODE_ESCAPE);
        break;
    case 76:
        CHECK(ui->menu == 0);
        extra_rows = false;
        stop = true;
        break;
    default:
        break;
    }
}

/* The next start reads the saved values; an out-of-range one keeps the default. */
static void reload_script(void) {
    switch (step++) {
    case 0:
        CHECK(apply_count == 2 && applied[0].option == 0 && applied[0].value == 2 && applied[1].option == 1 && applied[1].value == 0);
        CHECK(scale == 4);
        CHECK(rrhk_ui()->crt_style == 0);      /* 5 is no style: the machine's own (soft) */
        /* a trigger binding is read back on a machine whose triggers are buttons */
        CHECK(rrhk_ui()->buttons[0][A_L1] == RRHK_PAD_LEFT_TRIGGER && rrhk_ui()->buttons[0][A_L2] == SDL_CONTROLLER_BUTTON_LEFTSHOULDER);
        stop = true;
        break;
    default: break;
    }
}

/* A hidden-window test run (RETRORECOMP_HOST_TEST_FRAMES): the defaults, whatever is saved, then --gfx. */
static void test_run_script(void) {
    if (step++ == 0) {
        CHECK(apply_count == 2 && applied[0].option == 0 && applied[0].value == 0 && applied[1].option == 1 && applied[1].value == 1);
        CHECK(rrhk_ui()->gfx[0] == 0 && rrhk_ui()->gfx[1] == 1);
    }
}

static int swap_calls;
static void swap_press(void) { ++swap_calls; }
static const RrhkSwap test_swap = {"Test swap", "Press: test", swap_press};
static const char *help_cap(const char *text);
/* Every new field left out: the machine of every console today. */
static int plain_filter;
static void plain_script(void) {
    RrhkUi *ui = rrhk_ui();
    switch (step++) {
    case 0:
        CHECK(apply_count == 0);
        CHECK(strstr(SDL_GetWindowTitle(rrhk_window()), "| Native code") != NULL);
        axis(SDL_CONTROLLER_AXIS_LEFTX, 20000);
        break;
    case 3:     /* the left stick is the four directions (D1) */
        CHECK(last_pad[0] == RIGHT_BIT);
        axis(SDL_CONTROLLER_AXIS_LEFTX, 0);
        plain_filter = ui->filter;
        key(SDL_SCANCODE_F3);
        break;
    case 4:     /* F3 walks the looks (G9), no page */
        CHECK(ui->menu == 0 && ui->filter == rr_menu_look_filter(rr_menu_look_step(rr_menu_look_at(plain_filter, ui->crt_style, ui->lcd_style), 1, 0, rrhk_crt_curved())));
        {   /* 16 December 2026: Shift+F3 walks them back (checked at the next step); the page shows Previous look under the next one */
            const int base = RRHK_COMBO_ROWS + (rrhk_rewind_offered() ? 1 : 0);
            CHECK(rrhk_combo_at(base) == RRHK_COMBO_LOOK && rrhk_combo_at(base + 1) == RRHK_COMBO_BACK &&
                  rrhk_combo_at(base + 2) == RRHK_COMBO_MODE && rrhk_combo_at(base + 3) == RRHK_COMBO_FRAME && rrhk_combo_at(base + 4) == -1);
            SDL_Event event;
            memset(&event, 0, sizeof event);
            event.type = SDL_KEYDOWN; event.key.state = SDL_PRESSED;
            event.key.keysym.scancode = SDL_SCANCODE_F3; event.key.keysym.sym = SDLK_F3; event.key.keysym.mod = KMOD_LSHIFT;
            SDL_PushEvent(&event);
            event.type = SDL_KEYUP; event.key.state = SDL_RELEASED;
            SDL_PushEvent(&event);
        }
        key(SDL_SCANCODE_C);
        rrhk_rumble(0, 9000, 9001, 10000);
        break;
    case 5:     /* no disc, no rumble */
        CHECK(disc_calls == 0 && rumble_calls == 0);
        CHECK(ui->filter == plain_filter);       /* Shift+F3: the previous look, back where F3 started */
        to_controls(); key(SDL_SCANCODE_RETURN); key(SDL_SCANCODE_RIGHT); key(SDL_SCANCODE_RETURN);
        break;
    case 6:     /* no Stick dead zone row */
        CHECK(ui->menu == RRHK_MENU_CONTROLS && ui->gamepad_page == 1);
        CHECK(rrhk_page_rows() == ACTIONS + RRHK_COMBO_ROWS + 6);
        key(SDL_SCANCODE_UP); key(SDL_SCANCODE_UP);     /* 1.7.6: Restore defaults, then the Gamepad row */
        break;
    case 7:
        CHECK(rrhk_device_row() && !rrhk_deadzone_row());
        key(SDL_SCANCODE_F2);
        /* 1.7.5: a saved trigger binding is read on every machine (L1 on the left trigger, from the first run); a trigger no
         * control has is still a speed control: the right one fast-forwards (this machine's R2 row has no trigger) */
        CHECK(ui->buttons[0][A_L1] == RRHK_PAD_LEFT_TRIGGER && ui->buttons[0][A_R2] != RRHK_PAD_RIGHT_TRIGGER);
        axis(SDL_CONTROLLER_AXIS_TRIGGERRIGHT, 32767);
        break;
    case 10:
        CHECK(ui->fast_hold != 0 && (last_pad[0] & R2_BIT) == 0);
        axis(SDL_CONTROLLER_AXIS_TRIGGERRIGHT, -32768);
        break;
    case 11:    /* 30 December 2026, RrhkMachine.swap: no row and no key without it; with it the last row, Ctrl+Alt+J, and the button of the pad the player gave it */
        CHECK(!rrhk_swap_key(SDL_SCANCODE_J, (Uint16)(KMOD_LCTRL | KMOD_LALT)) && !help_cap("Test swap"));
        ((RrhkMachine *)rrhk_adapter())->swap = &test_swap;
        CHECK(rr_ini_set(L"Test3D.Options", L"swap_pad", L"524288", ui->ini_file));       /* a paddle no other combination holds */
        rrhk_options_reload(rrhk_adapter()->ini_section);
        CHECK(rrhk_combo_at(rrhk_combo_rows() - 1) == RRHK_COMBO_SWAP && !strcmp(rrhk_combo_label(RRHK_COMBO_SWAP), "Test swap"));
        CHECK(help_cap("Test swap") && !strcmp(help_cap("Test swap"), "Ctrl+Alt+J"));
        {
            SDL_Event event;
            memset(&event, 0, sizeof event);
            event.type = SDL_KEYDOWN; event.key.state = SDL_PRESSED;
            event.key.keysym.scancode = SDL_SCANCODE_J; event.key.keysym.sym = SDLK_j; event.key.keysym.mod = KMOD_LCTRL | KMOD_LALT;
            SDL_PushEvent(&event);
            event.type = SDL_KEYUP; event.key.state = SDL_RELEASED;
            SDL_PushEvent(&event);
        }
        break;
    case 12:
        CHECK(swap_calls == 1);
        button(SDL_CONTROLLER_BUTTON_PADDLE4, true);
        break;
    case 13:
        CHECK(swap_calls == 2);
        button(SDL_CONTROLLER_BUTTON_PADDLE4, false);
        CHECK(rr_ini_set(L"Test3D.Options", L"swap_pad", L"0", ui->ini_file));
        ((RrhkMachine *)rrhk_adapter())->swap = NULL;
        rrhk_options_reload(rrhk_adapter()->ini_section);
        CHECK(rrhk_combo_at(rrhk_combo_rows() - 1) == RRHK_COMBO_FRAME);
        CHECK(ui->fast_hold == 0);
        key(SDL_SCANCODE_F2);
        break;
    case 14:    /* 1.7.4: F2 opens the tiles; 1.9.0: Enter on Controls, Right then Enter open player 1's gamepad page */
        CHECK(ui->menu == RRHK_MENU_HUB);
        key(SDL_SCANCODE_RETURN); key(SDL_SCANCODE_RIGHT); key(SDL_SCANCODE_RETURN);
        break;
    case 15:    /* Esc comes back to the players' tiles, Esc again to the main page, Esc again to the game */
        CHECK(ui->menu == RRHK_MENU_CONTROLS && ui->gamepad_page == 1 && ui->player == 0);
        key(SDL_SCANCODE_ESCAPE);
        break;
    case 16:
        CHECK(ui->menu == RRHK_MENU_HUB && rrhk_hub_in_controls());
        key(SDL_SCANCODE_ESCAPE); key(SDL_SCANCODE_ESCAPE);
        break;
    case 17:    /* Esc in play asks "Quit?": the machine waits, No is selected */
        CHECK(ui->menu == 0);
        CHECK(ui->fullscreen == 0);
        key(SDL_SCANCODE_ESCAPE);
        break;
    case 18:
        CHECK(ui->menu == RRHK_MENU_QUIT);
        frames_mark = frames;
        key(SDL_SCANCODE_RETURN);
        break;
    case 19:    /* Enter on No: back to the game, which did not run meanwhile */
        CHECK(ui->menu == 0 && frames <= frames_mark + 1);
        key(SDL_SCANCODE_ESCAPE); key(SDL_SCANCODE_ESCAPE);
        break;
    case 20:    /* Esc on the question cancels it; F4: pixel-perfect */
        CHECK(ui->menu == 0);
        key(SDL_SCANCODE_F4);
        break;
    case 21:
        CHECK(ui->fullscreen == 1 && ini(L"Test3D.Video", L"display_mode") == 1);
        key(SDL_SCANCODE_F4);
        break;
    case 22:    /* fit */
        CHECK(ui->fullscreen == 2 && ini(L"Test3D.Video", L"display_mode") == 2);
        key(SDL_SCANCODE_F4);
        break;
    case 23: {  /* 1.7.4: stretched, named by the notice, the picture over the whole output, kept */
        CHECK(ui->fullscreen == 3 && ini(L"Test3D.Video", L"display_mode") == 3);
        CHECK(!strcmp(ui->status, "Stretched"));
        int w = 0, h = 0;
        SDL_GetRendererOutputSize(SDL_GetRenderer(rrhk_window()), &w, &h);
        const SDL_Rect dst = rrhk_game_rect(SDL_GetRenderer(rrhk_window()));
        CHECK(dst.x == 0 && dst.y == 0 && dst.w == w && dst.h == h && w > 0);
        key(SDL_SCANCODE_ESCAPE); key(SDL_SCANCODE_RIGHT); key(SDL_SCANCODE_RETURN);     /* Yes: the loop ends */
        break;
    }
    default: break;
    }
}

/* A machine that reads its former display mode in settings_loaded and knows three of them. */
static void three_modes(RrhkUi *ui) { if (ui->fullscreen < 0 || ui->fullscreen > 2) ui->fullscreen = 0; }
static void stretched_script(void) {
    RrhkUi *ui = rrhk_ui();
    switch (step++) {
    case 0:
        CHECK(ui->fullscreen == 3);
        key(SDL_SCANCODE_F4);
        break;
    case 1:
        CHECK(ui->fullscreen == 0 && ini(L"Test3D.Video", L"display_mode") == 0 && !strcmp(ui->status, "Windowed"));
        break;
    case 2:
        stop = true;
        break;
    default: break;
    }
}

/* D63 (Arthur, 7 December 2026: « le jeu colle a la fenetre »): the window takes the picture's shape once the player's resize is
 * over. A drag is played as Windows reports it (review of spec/window-fit): the window at the dragged size, then a burst of
 * RESIZED events, each with the dragged side moved and the other at its start; the fit comes once they stop, on the window's real
 * size: the right edge (the height follows), the bottom edge (the width follows), a corner (the larger change wins), a drag past
 * the screen (the largest window of that shape it holds, inside its usable area); a size the kit sets itself is kept as it is. */
static Uint64 fit_wait_until;
static bool fit_waiting(Uint64 ms) {         /* true while waiting: the script's step stays */
    const Uint64 now = SDL_GetTicks64();
    if (!fit_wait_until) fit_wait_until = now + ms;
    if (now < fit_wait_until) { --step; return true; }
    fit_wait_until = 0;
    return false;
}
static void drag(int from_w, int from_h, int to_w, int to_h) {
    SDL_Window *win = rrhk_window();
    SDL_SetWindowSize(win, to_w, to_h);          /* where the player let go */
    for (int i = 1; i <= 3; ++i) {               /* the queued events: each side reported as Windows does, the other at its start */
        SDL_Event event;
        memset(&event, 0, sizeof event);
        event.type = SDL_WINDOWEVENT; event.window.event = SDL_WINDOWEVENT_RESIZED; event.window.windowID = SDL_GetWindowID(win);
        event.window.data1 = to_w != from_w ? from_w + (to_w - from_w) * i / 3 : from_w;
        event.window.data2 = to_h != from_h ? from_h + (to_h - from_h) * i / 3 : from_h;
        SDL_PushEvent(&event);
    }
}
static void window_is(const char *when, int want_w, int want_h) {
    SDL_Window *win = rrhk_window();
    SDL_Renderer *renderer = SDL_GetRenderer(win);
    int w = 0, h = 0, ow = 0, oh = 0;
    SDL_GetWindowSize(win, &w, &h);
    SDL_GetRendererOutputSize(renderer, &ow, &oh);
    const SDL_Rect r = rrhk_game_rect(renderer);
    fprintf(stderr, "[check] window fit, %s: window %dx%d (wanted %dx%d), picture %dx%d at %d,%d\n", when, w, h, want_w, want_h,
            r.w, r.h, r.x, r.y);
    CHECK(abs(w - want_w) <= 1 && abs(h - want_h) <= 1);
    CHECK(abs(r.w - ow) <= 1 && abs(r.h - oh) <= 1 && r.x <= 1 && r.y <= 1);         /* the picture fills it: no band */
}
static void window_fit_script(void) {
    RrhkUi *ui = rrhk_ui();
    SDL_Window *win = rrhk_window();
    static int k0, uw, uh, w, h;
    switch (step++) {
    case 0: if (fit_waiting(700)) break; {                                 /* the opening's own snap is over */
        CHECK(ui->fullscreen == 0);
        SDL_GetWindowSize(win, &w, &h);
        const int opened = rrhk_window_fit_state(NULL, NULL);
        CHECK(opened >= 1 && w % opened == 0 && h % opened == 0);
        uw = w / opened; uh = h / opened;                                   /* the picture at 1x */
        window_is("opened", opened * uw, opened * uh);
        k0 = 2;                                                             /* from 2x, so that 3x fits a small test screen */
        rrhk_window_kit_resize(false);
        SDL_SetWindowSize(win, k0 * uw, k0 * uh);
        break; }
    case 1: if (fit_waiting(600)) break;
        SDL_GetWindowSize(win, &w, &h);
        drag(w, h, w + uw * 6 / 10, h);                                     /* the right edge, past half a step: one more */
        break;
    case 2: if (fit_waiting(500)) break;
        window_is("right edge", (k0 + 1) * uw, (k0 + 1) * uh);
        CHECK(rrhk_window_fit_state(NULL, NULL) == k0 + 1);
        SDL_GetWindowSize(win, &w, &h);
        drag(w, h, w, h - uh * 7 / 10);                                     /* the bottom edge, past half a step: one fewer */
        break;
    case 3: if (fit_waiting(500)) break;
        window_is("bottom edge", k0 * uw, k0 * uh);
        SDL_GetWindowSize(win, &w, &h);
        drag(w, h, w + uw * 6 / 10, h + uh / 10);                           /* a corner: the width moved most */
        break;
    case 4: if (fit_waiting(500)) break;
        window_is("corner", (k0 + 1) * uw, (k0 + 1) * uh);
        SDL_GetWindowSize(win, &w, &h);
        drag(w, h, w * 4, h);                                               /* past the screen: the largest multiple it holds */
        break;
    case 5: if (fit_waiting(500)) break; {
        SDL_Rect usable;
        int x, y, top = 0, left = 0, bottom = 0, right = 0;
        SDL_GetWindowPosition(win, &x, &y); SDL_GetWindowBordersSize(win, &top, &left, &bottom, &right);
        CHECK(SDL_GetDisplayUsableBounds(SDL_GetWindowDisplayIndex(win), &usable) == 0);
        int most = 1;
        while ((most + 1) * uw + left + right <= usable.w && (most + 1) * uh + top + bottom <= usable.h) ++most;
        window_is("past the screen", most * uw, most * uh);
        CHECK(x - left >= usable.x && y - top >= usable.y && x + most * uw + right <= usable.x + usable.w &&
              y + most * uh + bottom <= usable.y + usable.h);
        SDL_GetWindowSize(win, &w, &h);
        drag(w, h, uw / 3, h);                                              /* never under 1x */
        break; }
    case 6: if (fit_waiting(500)) break;
        window_is("never under 1x", uw, uh);
        rrhk_window_kit_resize(false);                                      /* a size the kit sets itself is kept as it is */
        SDL_SetWindowSize(win, k0 * uw + 50, k0 * uh);
        drag(k0 * uw + 50, k0 * uh, k0 * uw + 50, k0 * uh);
        break;
    case 7: if (fit_waiting(900)) break;
        SDL_GetWindowSize(win, &w, &h);
        fprintf(stderr, "[check] window fit, the kit's own size: window %dx%d\n", w, h);
        CHECK(w == k0 * uw + 50 && h == k0 * uh);
        {   /* another screen (review F4): the window snaps again, to the multiple nearest its height */
            SDL_Event event;
            memset(&event, 0, sizeof event);
            event.type = SDL_WINDOWEVENT; event.window.event = SDL_WINDOWEVENT_DISPLAY_CHANGED; event.window.windowID = SDL_GetWindowID(win);
            SDL_PushEvent(&event);
        }
        break;
    case 8: if (fit_waiting(500)) break;
        window_is("another screen", k0 * uw, k0 * uh);
        /* a computer's own minimum above 1x (review F2): 1x is still reached */
        SDL_SetWindowMinimumSize(win, uw + 80, uh + 100);
        SDL_GetWindowSize(win, &w, &h);
        drag(w, h, uw / 3, h);
        break;
    case 9: if (fit_waiting(500)) break;
        window_is("1x under a larger minimum", uw, uh);
        /* the same shape, twice the step (review F1: an interlaced mode): the window snaps again, nearest its height */
        rrhk_window_kit_resize(false);
        SDL_SetWindowSize(win, 3 * uw, 3 * uh);
        break;
    case 10: if (fit_waiting(600)) break;
        scale = 2; draw_picture();
        break;
    case 11: if (fit_waiting(1200)) break;
        window_is("twice the step", 2 * uw, 2 * uh);
        CHECK(rrhk_window_fit_state(NULL, NULL) == 1);              /* 1x of the doubled picture */
        scale = 1; draw_picture();
        rrhk_window_kit_resize(false);
        SDL_SetWindowSize(win, k0 * uw, k0 * uh);                           /* the next runs open at the size they always had */
        break;
    case 12: if (fit_waiting(500)) break;
        stop = true; break;
    default: break;
    }
}
/* D63: a new picture shape of the same height keeps the multiple: a machine opened at 16:9 (its option read back) gets the largest
 * multiple of that picture its opening height holds, then the same multiple of its 4:3 picture when the option goes back. */
static void window_shape_script(void) {
    RrhkUi *ui = rrhk_ui();
    SDL_Window *win = rrhk_window();
    static int k;
    int w = 0, h = 0;
    switch (step++) {
    case 0: if (fit_waiting(900)) break;
        CHECK(ui->widescreen == 1);
        k = rrhk_window_fit_state(NULL, NULL);
        SDL_GetWindowSize(win, &w, &h);
        CHECK(k >= 1 && w % k == 0 && h % k == 0);
        window_is("opened at 16:9", w, h);
        CHECK(abs(w * 9 - h * 16) <= 16 * k);
        ui->widescreen = 0;
        break;
    case 1: if (fit_waiting(1200)) break;
        SDL_GetWindowSize(win, &w, &h);
        window_is("back to 4:3, the same multiple", w, h);
        CHECK(rrhk_window_fit_state(NULL, NULL) == k && w * 3 == h * 4);
        stop = true;
        break;
    default: break;
    }
}

/* D45: Alt+Enter: the last fullscreen mode the player used, the window from any of them; nothing in a menu or the chat reads its Enter, and a
 * computer with the whole keyboard keeps it. */
static void alt_enter(void) {
    SDL_Event event;
    memset(&event, 0, sizeof event);
    event.type = SDL_KEYDOWN; event.key.state = SDL_PRESSED;
    event.key.keysym.scancode = SDL_SCANCODE_RETURN; event.key.keysym.sym = SDLK_RETURN; event.key.keysym.mod = KMOD_LALT;
    SDL_PushEvent(&event);
    event.type = SDL_KEYUP; event.key.state = SDL_RELEASED;
    SDL_PushEvent(&event);
}
static bool whole_keyboard;
static bool keyboard_pad(void) { return !whole_keyboard; }
static void alt_enter_script(void) {
    RrhkUi *ui = rrhk_ui();
    switch (step++) {
    case 0: CHECK(ui->fullscreen == 0 && ui->fullscreen_last == 1); alt_enter(); break;
    case 1: CHECK(ui->fullscreen == 1 && ini(L"Test3D.Video", L"display_mode") == 1 && !strcmp(ui->status, "Pixel perfect")); alt_enter(); break;
    case 2: CHECK(ui->fullscreen == 0 && ini(L"Test3D.Video", L"fullscreen_mode") == 1); key(SDL_SCANCODE_F4); key(SDL_SCANCODE_F4); break;
    case 3: CHECK(ui->fullscreen == 2); alt_enter(); break;
    case 4: CHECK(ui->fullscreen == 0 && ui->menu == 0); key(SDL_SCANCODE_F2); break;
    case 5: CHECK(ui->menu == RRHK_MENU_HUB); alt_enter(); break;
    case 6: CHECK(ui->menu == RRHK_MENU_HUB && ui->fullscreen == 2); alt_enter(); key(SDL_SCANCODE_F2); break;      /* Fit again, no tile opened */
    case 7: CHECK(ui->menu == 0 && ui->fullscreen == 0); whole_keyboard = true; alt_enter(); break;
    case 8: {   /* Alt+F4 closes the window and does nothing else: never a display mode cycled and saved on the way out */
        CHECK(ui->fullscreen == 0); whole_keyboard = false;
        SDL_Event event;
        memset(&event, 0, sizeof event);
        event.type = SDL_KEYDOWN; event.key.state = SDL_PRESSED; event.key.keysym.scancode = SDL_SCANCODE_F4;
        event.key.keysym.sym = SDLK_F4; event.key.keysym.mod = KMOD_LALT;
        SDL_PushEvent(&event);
        break;
    }
    case 9: CHECK(ui->fullscreen == 0 && ini(L"Test3D.Video", L"fullscreen_mode") == 2); stop = true; break;
    default: break;
    }
}
static void alt_enter_again(void) {       /* the next start remembers it from the window */
    if (step++) return;
    CHECK(rrhk_ui()->fullscreen == 0 && rrhk_ui()->fullscreen_last == 2);
    CHECK(rr_ini_set(L"Test3D.Video", L"fullscreen_mode", L"9", rrhk_ui()->ini_file));
    stop = true;
}

/* 1.7.5: Quick save and Quick load on player 1's pad. The machine counts the requests it receives (F8 and F9's own). */
static int quick_saves, quick_loads;
static Uint64 quick_t0;
static bool quick_path(wchar_t *path, size_t capacity) { swprintf(path, capacity, L"capabilities.state"); return true; }
static bool quick_ready(void) { return busy_frames == 0; }
static bool quick_file(const wchar_t *path, bool load) { (void)path; if (load) ++quick_loads; else ++quick_saves; return true; }
#define QUICK_ROW (ACTIONS + 2)      /* player 1's rows: the controls, Quit, Restart, Quick save, Quick load, Gamepad */
static void pad_hold(SDL_GameControllerButton a, SDL_GameControllerButton b, bool down) { button(a, down); button(b, down); }
static void quick_script(void) {
    RrhkUi *ui = rrhk_ui();
    const Uint64 now = SDL_GetTicks64();
    switch (step++) {
    case 0:     /* player 1's gamepad page: the four combinations, the quick ones unassigned */
        to_controls(); key(SDL_SCANCODE_RETURN); key(SDL_SCANCODE_RIGHT); key(SDL_SCANCODE_RETURN);
        break;
    case 1:
        CHECK(ui->menu == RRHK_MENU_CONTROLS && ui->gamepad_page == 1 && ui->player == 0);
        CHECK(rrhk_page_rows() == ACTIONS + RRHK_COMBO_ROWS + 6);
        CHECK(!rrhk_combo_set(2, true) && !rrhk_combo_set(3, true) && rrhk_combo_set(2, false) && rrhk_combo_set(3, false));
        ui->row = QUICK_ROW; key(SDL_SCANCODE_RETURN);
        break;
    case 2:
        CHECK(rrhk_combo_capturing(2, true) && rrhk_combo_capturing_pad());
        pad_hold(SDL_CONTROLLER_BUTTON_BACK, SDL_CONTROLLER_BUTTON_LEFTSHOULDER, true);
        break;
    case 3: pad_hold(SDL_CONTROLLER_BUTTON_BACK, SDL_CONTROLLER_BUTTON_LEFTSHOULDER, false); break;
    case 4:
        CHECK(!rrhk_combo_capturing_pad() && rrhk_combo_set(2, true));
        CHECK(ini(L"Test3D.Options", L"quick_save_pad") ==
              ((1 << SDL_CONTROLLER_BUTTON_BACK) | (1 << SDL_CONTROLLER_BUTTON_LEFTSHOULDER)));
        ui->row = QUICK_ROW + 1; key(SDL_SCANCODE_RETURN);
        break;
    case 5: pad_hold(SDL_CONTROLLER_BUTTON_BACK, SDL_CONTROLLER_BUTTON_LEFTSHOULDER, true); break;   /* Quick save's: « move it here? » */
    case 6: pad_hold(SDL_CONTROLLER_BUTTON_BACK, SDL_CONTROLLER_BUTTON_LEFTSHOULDER, false); break;
    case 7:
        CHECK(rrhk_combo_moving() && !rrhk_combo_set(3, true) && !strcmp(ui->status, "Quick save uses it: move it here?"));
        key(SDL_SCANCODE_ESCAPE);                         /* kept: the page stays open */
        break;
    case 8:
        CHECK(!rrhk_combo_moving() && !rrhk_combo_set(3, true) && rrhk_combo_set(2, true) && !strcmp(ui->status, "Nothing changed"));
        CHECK(ui->menu == RRHK_MENU_CONTROLS && ui->row == QUICK_ROW + 1);
        /* 1.7.6: L2 is Max speed's by default: L2 alone for Quick load asks to take it from there */
        CHECK(rrhk_combo_set(RRHK_COMBO_MAX, true) && rrhk_combo_triggers(RRHK_COMBO_MAX) == 2u);
        key(SDL_SCANCODE_RETURN);
        break;
    case 9: axis(SDL_CONTROLLER_AXIS_TRIGGERLEFT, 32767); break;      /* L2 alone (an axis in SDL) */
    case 10: axis(SDL_CONTROLLER_AXIS_TRIGGERLEFT, -32768); break;
    case 11:
        CHECK(rrhk_combo_moving() && !strcmp(ui->status, "Max speed uses it: move it here?"));
        button(SDL_CONTROLLER_BUTTON_A, true);            /* the pad's A says yes, and binds nothing else */
        break;
    case 12: button(SDL_CONTROLLER_BUTTON_A, false); break;
    case 13: {
        char value[80];
        CHECK(!rrhk_combo_moving() && !rrhk_combo_capturing_pad() && ui->row == QUICK_ROW + 1);
        CHECK(!rrhk_combo_set(RRHK_COMBO_MAX, true) && ini(L"Test3D.Options", L"max_speed_pad") == 0);
        rrhk_combo_value(value, sizeof value, 3, true);
        CHECK(rrhk_combo_set(3, true) && ini(L"Test3D.Options", L"quick_load_pad") == (1 << 24) && !strcmp(value, "L2"));
        key(SDL_SCANCODE_F2);       /* back to the game */
        break;
    }
    case 14:    /* in play: Back+LB held a quarter of a second saves, once */
        CHECK(ui->menu == 0 && !quick_saves && !quick_loads);
        pad_hold(SDL_CONTROLLER_BUTTON_BACK, SDL_CONTROLLER_BUTTON_LEFTSHOULDER, true);
        quick_t0 = now;
        break;
    case 15:
        if (!quick_saves && now - quick_t0 < 3000) { --step; break; }
        CHECK(quick_saves == 1 && !quick_loads && now - quick_t0 >= 200);
        CHECK(!strcmp(ui->status, "Quick state saved"));
        quick_t0 = now;
        break;
    case 16:    /* still held: no second save */
        if (now - quick_t0 < 700) { --step; break; }
        CHECK(quick_saves == 1);
        pad_hold(SDL_CONTROLLER_BUTTON_BACK, SDL_CONTROLLER_BUTTON_LEFTSHOULDER, false);
        break;
    case 17: CHECK(strcmp(ui->status, "Hold 0.25 s: quick save") != 0); axis(SDL_CONTROLLER_AXIS_TRIGGERLEFT, 32767); quick_t0 = now; break;
    case 18:   /* issue 8: let go too soon, one short notice says to hold longer */
        if (now - quick_t0 < 250) { --step; break; }
        axis(SDL_CONTROLLER_AXIS_TRIGGERLEFT, -32768); quick_t0 = now;
        break;
    case 19:
        if (now - quick_t0 < 250) { --step; break; }
        CHECK(strcmp(ui->status, "Hold 0.5 s: quick load") != 0);      /* L2 is the game's here: a short pull is the game's, nothing is said */
        for (int a = 0; a < ACTIONS; ++a) if (ui->buttons[0][a] == RRHK_PAD_LEFT_TRIGGER) ui->buttons[0][a] = SDL_CONTROLLER_BUTTON_INVALID;
        axis(SDL_CONTROLLER_AXIS_TRIGGERLEFT, 32767); quick_t0 = now;
        break;
    case 20:
        if (now - quick_t0 < 250) { --step; break; }
        axis(SDL_CONTROLLER_AXIS_TRIGGERLEFT, -32768); quick_t0 = now;
        break;
    case 21:
        if (strcmp(ui->status, "Hold 0.5 s: quick load") && now - quick_t0 < 1000) { --step; break; }
        CHECK(!strcmp(ui->status, "Hold 0.5 s: quick load") && !quick_loads && !ui->max_speed);
        break;
    case 22:    /* L2 held half a second loads; bound to a combination, it no longer toggles the maximum speed */
        axis(SDL_CONTROLLER_AXIS_TRIGGERLEFT, 32767);
        quick_t0 = now;
        break;
    case 23:
        if (!quick_loads && now - quick_t0 < 3000) { --step; break; }
        CHECK(quick_loads == 1 && quick_saves == 1 && now - quick_t0 >= 450);
        CHECK(!strcmp(ui->status, "Quick state loaded") && !ui->max_speed);
        axis(SDL_CONTROLLER_AXIS_TRIGGERLEFT, -32768);
        break;
    case 24:    /* in a menu the combination does nothing */
        key(SDL_SCANCODE_F1);
        break;
    case 25:
        CHECK(ui->menu == RRHK_MENU_HELP);
        pad_hold(SDL_CONTROLLER_BUTTON_BACK, SDL_CONTROLLER_BUTTON_LEFTSHOULDER, true);
        quick_t0 = now;
        break;
    case 26:
        if (now - quick_t0 < 800) { --step; break; }
        CHECK(quick_saves == 1 && ui->menu != 0);     /* G5: L1 turns the ring from the F1 page too; nothing is saved */
        pad_hold(SDL_CONTROLLER_BUTTON_BACK, SDL_CONTROLLER_BUTTON_LEFTSHOULDER, false);
        key(SDL_SCANCODE_ESCAPE);
        break;
    case 27:
        stop = true;
        break;
    default: break;
    }
}

/* 1.8.2: the Pause on the pad's Start (Master System) against the restart combination Start+Select: Start alone still pauses at
 * once on release (or after 200 ms held), but a Start that is part of Start+Select, in whichever order, never opens the Pause menu,
 * and the held combination restarts. The machine counts its resets. */
static int pc_resets;
static Uint64 pc_t0;
#define PC_START SDL_CONTROLLER_BUTTON_START
#define PC_BACK SDL_CONTROLLER_BUTTON_BACK
static void pause_combo_script(void) {
    RrhkUi *ui = rrhk_ui();
    const Uint64 now = SDL_GetTicks64();
    switch (step++) {
    case 0:     /* Start alone, held: the Pause menu opens after the window, not at the press */
        ui->buttons[0][A_ANALOG] = PC_START;
        CHECK(ui->menu == 0 && rrhk_combo_set(1, true));
        button(PC_START, true); pc_t0 = now;
        break;
    case 1:
        if (ui->menu != RRHK_MENU_PAUSE && now - pc_t0 < 2000) { --step; break; }
        CHECK(ui->menu == RRHK_MENU_PAUSE && now - pc_t0 >= 150 && now - pc_t0 < 1000);
        button(PC_START, false);
        break;
    case 2: button(PC_START, true); break;       /* a tap closes it, at once on release */
    case 3: button(PC_START, false); break;
    case 4: CHECK(ui->menu == 0); button(PC_START, true); break;
    case 5: button(PC_START, false); break;      /* and a tap opens it at the release */
    case 6: CHECK(ui->menu == RRHK_MENU_PAUSE); button(PC_START, true); break;
    case 7: button(PC_START, false); break;
    case 8:
        CHECK(ui->menu == 0);
        pc_resets = resets;
        button(PC_START, true);                  /* Start first, Select a frame later: held, it restarts and never pauses */
        break;
    case 9: button(PC_BACK, true); pc_t0 = now; break;
    case 10:
        if (now - pc_t0 < 450) { CHECK(ui->menu == 0); --step; break; }
        break;
    case 11:
        if (resets == pc_resets && now - pc_t0 < 4000) { CHECK(ui->menu == 0); --step; break; }
        CHECK(resets == pc_resets + 1 && ui->menu == 0 && now - pc_t0 >= 450);       /* half a second (D67) */
        button(PC_START, false); button(PC_BACK, false); pc_t0 = now;
        break;
    case 12:
        if (now - pc_t0 < 300) { CHECK(ui->menu == 0); --step; break; }
        button(PC_BACK, true);                   /* Select first, then Start: the press of Start belongs to the combination */
        break;
    case 13: button(PC_START, true); pc_t0 = now; pc_resets = resets; break;
    case 14:
        if (now - pc_t0 < 450) { CHECK(ui->menu == 0); --step; break; }
        button(PC_START, false); button(PC_BACK, false); pc_t0 = now;   /* released before the second: no restart, no pause */
        break;
    case 15:
        if (now - pc_t0 < 300) { CHECK(ui->menu == 0 && resets == pc_resets); --step; break; }
        button(PC_START, true); button(PC_BACK, true); pc_t0 = now;      /* both in the same frame */
        break;
    case 16:
        if (now - pc_t0 < 450) { CHECK(ui->menu == 0); --step; break; }
        button(PC_START, false); button(PC_BACK, false); pc_t0 = now;
        break;
    case 17:
        if (now - pc_t0 < 300) { CHECK(ui->menu == 0 && resets == pc_resets); --step; break; }
        button(PC_START, true);                  /* Select alone does nothing to the Pause; Start alone pauses again */
        break;
    case 18: button(PC_START, false); break;
    case 19: CHECK(ui->menu == RRHK_MENU_PAUSE); key(SDL_SCANCODE_ESCAPE); break;
    case 20: CHECK(ui->menu == 0); ui->buttons[0][A_ANALOG] = SDL_CONTROLLER_BUTTON_MISC1; stop = true; break;
    default: break;
    }
}

/* D44: the host-side rows (Pause, Change disc) on combinations: captured on the F2 page like the combinations below them, kept, shown; in
 * play the longest combination wins, the shorter press waits for its release, and the buttons of one that acted are no longer the game's
 * until they are up. Player 1's Pause is on the Analog row here, as in the script above. */
#define HC_SEL SDL_CONTROLLER_BUTTON_BACK
#define HC_R1 SDL_CONTROLLER_BUTTON_RIGHTSHOULDER
#define HC_L1 SDL_CONTROLLER_BUTTON_LEFTSHOULDER
static Uint64 hc_t0;
static int hc_discs;
static void hc_row(int row) {      /* F2, player 1's gamepad page, a row of it, Enter */
    to_controls(); key(SDL_SCANCODE_RETURN); key(SDL_SCANCODE_RIGHT); key(SDL_SCANCODE_RETURN);
    for (int r = 0; r < row; ++r) key(SDL_SCANCODE_DOWN);
    key(SDL_SCANCODE_RETURN);
}
static void hc_focus(Uint8 what) {
    SDL_Event e;
    SDL_zero(e);
    e.type = SDL_WINDOWEVENT; e.window.event = what; e.window.windowID = SDL_GetWindowID(rrhk_window());
    SDL_PushEvent(&e);
}
static void host_combo_script(void) {
    RrhkUi *ui = rrhk_ui();
    const Uint64 now = SDL_GetTicks64();
    char value[80];
    switch (step++) {
    case 0: CHECK(ui->menu == 0 && disc == 0); hc_discs = disc_calls; hc_row(A_DISC); break;
    case 1:     /* Change disc waits for a combination: the kit's plain capture is not the one that runs */
        CHECK(ui->menu == RRHK_MENU_CONTROLS && ui->gamepad_page == 1 && ui->row == A_DISC && !ui->capturing);
        CHECK(rrhk_action_combo_here(A_DISC) && rrhk_combo_capturing_pad() && !rrhk_action_combo_here(A_ANALOG));
        button(HC_SEL, true);
        break;
    case 2: button(HC_R1, true); break;
    case 3: button(HC_R1, false); button(HC_SEL, false); break;
    case 4:
        CHECK(!rrhk_combo_busy() && rrhk_action_pad(0, A_DISC) == ((1u << HC_SEL) | (1u << HC_R1)));
        CHECK(ini(L"Test3D.Gamepad.Player1", L"ChangeDisc") == (RRHK_PAD_COMBO | (1 << HC_SEL) | (1 << HC_R1)));
        CHECK(ui->buttons[0][A_R1] == HC_R1 && ui->buttons[0][A_SELECT] == HC_SEL);       /* the game's own rows keep theirs */
        rrhk_pad_names(value, sizeof value, rrhk_action_pad(0, A_DISC)); CHECK(!strcmp(value, "Select + R1"));
        key(SDL_SCANCODE_UP); key(SDL_SCANCODE_RETURN);      /* the Analog row: the Pause here */
        break;
    case 5: CHECK(rrhk_action_combo_here(A_ANALOG)); axis(SDL_CONTROLLER_AXIS_TRIGGERRIGHT, 32767); break;
    case 6: axis(SDL_CONTROLLER_AXIS_TRIGGERRIGHT, -32768); break;
    case 7:     /* R2 alone is Fast forward's: the page asks, B keeps both as they were */
        CHECK(rrhk_combo_moving() && !strcmp(ui->status, "Fast forward uses it: move it here?") && rrhk_combo_set(RRHK_COMBO_FAST, true));
        button(SDL_CONTROLLER_BUTTON_B, true); break;
    case 8: button(SDL_CONTROLLER_BUTTON_B, false); break;
    case 9: CHECK(!rrhk_combo_moving() && ui->menu == RRHK_MENU_CONTROLS && rrhk_action_pad(0, A_ANALOG) == (1u << SDL_CONTROLLER_BUTTON_MISC1));
        key(SDL_SCANCODE_RETURN); break;
    case 10: CHECK(rrhk_action_combo_here(A_ANALOG)); button(HC_SEL, true); button(HC_L1, true); button(HC_R1, true); break;
    case 11: button(HC_SEL, false); button(HC_L1, false); button(HC_R1, false); break;
    case 12:
        CHECK(rrhk_action_pad(0, A_ANALOG) == ((1u << HC_SEL) | (1u << HC_L1) | (1u << HC_R1)));
        key(SDL_SCANCODE_F2);
        break;
    /* in play: Select + R1 is inside Select + L1 + R1, so the disc changes when it is let go; the game had every button meanwhile */
    case 13: CHECK(ui->menu == 0 && last_pad[0] == 0); button(HC_SEL, true); break;
    case 14: button(HC_R1, true); break;
    case 15: hc_t0 = now; break;
    case 16:
        if (now - hc_t0 < 300) { CHECK(disc_calls == hc_discs && last_pad[0] == (0x8000 | 0x200)); --step; break; }
        button(HC_R1, false);
        break;
    case 17: break;
    case 18: CHECK(disc_calls == hc_discs + 1 && ui->menu == 0); button(HC_SEL, false); break;
    /* the three buttons: the Pause at once, never the disc, whichever is let go first */
    case 19: CHECK(last_pad[0] == 0); button(HC_SEL, true); button(HC_R1, true); break;
    case 20: button(HC_L1, true); break;
    case 21: CHECK(ui->menu == RRHK_MENU_PAUSE); button(HC_L1, false); break;
    case 22: button(HC_R1, false); button(HC_SEL, false); break;
    case 23: CHECK(ui->menu == RRHK_MENU_PAUSE && disc_calls == hc_discs + 1); key(SDL_SCANCODE_ESCAPE); break;
    /* nothing longer any more: the disc changes at the press, and from then the game has neither button until both are up */
    case 24: CHECK(ui->menu == 0); CHECK(rrhk_action_set_pad(0, A_ANALOG, 1u << SDL_CONTROLLER_BUTTON_MISC1)); button(HC_SEL, true); break;
    case 25: CHECK(last_pad[0] == 0x8000); button(HC_R1, true); break;
    case 26: break;
    case 27: CHECK(disc_calls == hc_discs + 2 && last_pad[0] == 0); button(HC_SEL, false); break;
    case 28: button(SDL_CONTROLLER_BUTTON_A, true); break;
    case 29: CHECK(last_pad[0] == CROSS_BIT); button(HC_SEL, true); break;       /* R1 still held: both stay kept back, the rest plays */
    case 30: break;
    case 31: CHECK(last_pad[0] == CROSS_BIT && disc_calls == hc_discs + 3); button(HC_R1, false); button(HC_SEL, false); button(SDL_CONTROLLER_BUTTON_A, false); break;
    case 32: button(HC_R1, true); break;
    case 33: break;
    case 34: CHECK(last_pad[0] == 0x200); button(HC_R1, false); break;         /* all up: the game's again */
    /* a game row that takes MISC1 swaps as ever; a combination is never given to a game row */
    case 35:
        ui->player = 0;
        rrhk_assign(0, A_L3, true, SDL_CONTROLLER_BUTTON_MISC1);
        CHECK(ui->buttons[0][A_L3] == SDL_CONTROLLER_BUTTON_MISC1 && rrhk_action_pad(0, A_ANALOG) == (1u << SDL_CONTROLLER_BUTTON_LEFTSTICK));
        rrhk_assign(0, A_DISC, true, SDL_CONTROLLER_BUTTON_MISC1);
        CHECK(rrhk_action_pad(0, A_DISC) == (1u << SDL_CONTROLLER_BUTTON_MISC1) && (int)ui->buttons[0][A_L3] == -1);
        rrhk_assign(0, A_L3, true, SDL_CONTROLLER_BUTTON_LEFTSTICK);       /* from the Analog row: each back to its own */
        rrhk_assign(0, A_ANALOG, true, SDL_CONTROLLER_BUTTON_MISC1);
        CHECK(rrhk_action_set_pad(0, A_DISC, (1u << HC_SEL) | (1u << HC_R1)));
        break;
    /* Autofire on player 1's pad (D44) */
    case 36: hc_row(ACTIONS + RRHK_COMBO_ROWS - 1); break;
    case 37: CHECK(rrhk_combo_capturing(RRHK_COMBO_ROWS - 1, true) && !strcmp(rrhk_combo_label(RRHK_COMBO_ROWS - 1), "Autofire"));
        button(HC_SEL, true); button(SDL_CONTROLLER_BUTTON_LEFTSTICK, true); break;
    case 38: button(HC_SEL, false); button(SDL_CONTROLLER_BUTTON_LEFTSTICK, false); break;
    case 39: CHECK(ini(L"Test3D.Options", L"autofire_pad") == ((1 << HC_SEL) | (1 << SDL_CONTROLLER_BUTTON_LEFTSTICK))); key(SDL_SCANCODE_F2); break;
    case 40: CHECK(ui->menu == 0 && !ui->autofire); button(HC_SEL, true); button(SDL_CONTROLLER_BUTTON_LEFTSTICK, true); break;
    case 41: CHECK(ui->autofire == 1); break;
    case 42: CHECK(ui->autofire == 1); button(HC_SEL, false); button(SDL_CONTROLLER_BUTTON_LEFTSTICK, false); break;
    case 43: key(SDL_SCANCODE_F6); break;
    case 44: CHECK(ui->autofire == 0); button(HC_SEL, true); button(HC_R1, true); break;
    /* kept back through a focus lost and found again, the buttons still held: the game does not get them back */
    case 45: break;
    case 46: CHECK(disc_calls == hc_discs + 4 && last_pad[0] == 0); hc_focus(SDL_WINDOWEVENT_FOCUS_LOST); hc_focus(SDL_WINDOWEVENT_FOCUS_GAINED); break;
    case 47: break;
    case 48: CHECK(last_pad[0] == 0); button(HC_SEL, false); button(HC_R1, false); break;
    case 49: button(HC_R1, true); break;
    case 50: break;
    case 51: CHECK(last_pad[0] == 0x200); button(HC_R1, false);
        /* the Pause on L1, inside Select + L1 (Autofire), so at its release: never from the F2 tiles, « Quit? » or the wheel's page */
        CHECK(rrhk_action_set_pad(0, A_ANALOG, 1u << HC_L1)); key(SDL_SCANCODE_F2); break;
    case 52: CHECK(ui->menu == RRHK_MENU_HUB); button(HC_L1, true); break;
    case 53: break;
    case 54: button(HC_L1, false); break;
    case 55: break;
    case 56: CHECK(ui->menu == RRHK_MENU_HUB); ui->menu = RRHK_MENU_QUIT; button(HC_L1, true); break;
    case 57: hc_t0 = now; break;
    case 58: if (now - hc_t0 < 300) { --step; break; } CHECK(ui->menu == RRHK_MENU_QUIT); button(HC_L1, false); break;
    case 59: CHECK(ui->menu == RRHK_MENU_QUIT); ui->menu = RRHK_MENU_WHEEL; button(HC_L1, true); break;
    case 60: button(HC_L1, false); break;
    case 61: break;
    case 62: CHECK(ui->menu == RRHK_MENU_WHEEL); ui->menu = 0; button(HC_L1, true); break;
    case 63: button(HC_L1, false); break;
    case 64: break;
    case 65: CHECK(ui->menu == RRHK_MENU_PAUSE); key(SDL_SCANCODE_ESCAPE); break;       /* in play it is there */
    case 66: CHECK(rrhk_action_set_pad(0, A_ANALOG, 1u << SDL_CONTROLLER_BUTTON_MISC1)); stop = true; break;
    default: break;
    }
}
/* The next start: the combination is read back; a value with no button this kit knows is the default again, a game row never takes one. */
static void host_combo_reload(void) {
    if (step++) { stop = true; return; }
    RrhkUi *ui = rrhk_ui();
    CHECK(rrhk_action_pad(0, A_DISC) == ((1u << HC_SEL) | (1u << HC_R1)) && rrhk_action_pad(0, A_ANALOG) == (1u << SDL_CONTROLLER_BUTTON_MISC1));
    CHECK(ui->buttons[0][A_CROSS] == SDL_CONTROLLER_BUTTON_A);
    CHECK(rr_ini_set(L"Test3D.Gamepad.Player1", L"ChangeDisc", L"-1", ui->ini_file) && rr_ini_set(L"Test3D.Gamepad.Player1", L"Cross", L"0", ui->ini_file));
    CHECK(rr_ini_set(L"Test3D.Options", L"autofire_pad", L"0", ui->ini_file));
    stop = true;
}

/* 1.7.5: on a console profile (its triggers bound to nothing), a game row bound to R2 by F2, then held in play: the row's bit, no speed. */
static void r2_script(void) {
    RrhkUi *ui = rrhk_ui();
    switch (step++) {
    case 0: to_controls(); key(SDL_SCANCODE_RETURN); key(SDL_SCANCODE_RIGHT); key(SDL_SCANCODE_RETURN); break;
    case 1:
        CHECK(ui->menu == RRHK_MENU_CONTROLS && ui->gamepad_page == 1 && ui->player == 0);
        ui->row = A_CROSS; key(SDL_SCANCODE_RETURN);
        break;
    case 2: CHECK(ui->capturing); axis(SDL_CONTROLLER_AXIS_TRIGGERRIGHT, -10000); break;   /* about 11400 for SDL: under the threshold */
    case 3: CHECK(ui->capturing); axis(SDL_CONTROLLER_AXIS_TRIGGERRIGHT, 32767); break;
    case 4:
        CHECK(!ui->capturing && ui->buttons[0][A_CROSS] == RRHK_PAD_RIGHT_TRIGGER);
        CHECK(ini(L"Test3D.Gamepad.Player1", L"Cross") == (int)RRHK_PAD_RIGHT_TRIGGER);
        axis(SDL_CONTROLLER_AXIS_TRIGGERRIGHT, -32768);
        key(SDL_SCANCODE_F2);
        break;
    case 5: CHECK(ui->menu == 0); axis(SDL_CONTROLLER_AXIS_TRIGGERRIGHT, 32767); break;
    case 8: CHECK((last_pad[0] & CROSS_BIT) && !ui->fast_hold); axis(SDL_CONTROLLER_AXIS_TRIGGERRIGHT, -32768); break;
    case 11: CHECK(!(last_pad[0] & CROSS_BIT)); break;
    case 12: stop = true; break;
    default: break;
    }
}

/* 1.7.5: a machine's own row on player 2's gamepad page (RrhkMachine.pad_rows, the Amiga's mouse port). */
static int port_mode, port_sets;
static int port_get(void) { return port_mode; }
static void port_set(int value) { port_mode = value; ++port_sets; }
static int port_icon(void) { return port_mode == 2 ? RR_ICON_ROW_PORT_JOYSTICK : RR_ICON_ROW_PORT_MOUSE; }
static const char *const port_values[] = {"Auto (last used)", "Mouse", "Pad 2"};
static const RrhkPadRow port_row = {2, "Mouse port", 3, port_values, port_get, port_set, port_icon};
static void pad_row_script(void) {
    RrhkUi *ui = rrhk_ui();
    switch (step++) {
    case 0:     /* the tiles: player 1 keyboard, gamepad, player 2 keyboard, gamepad */
        to_controls(); key(SDL_SCANCODE_RETURN); key(SDL_SCANCODE_RIGHT); key(SDL_SCANCODE_RETURN);
        break;
    case 1:     /* player 1's gamepad page has no machine row */
        CHECK(ui->menu == RRHK_MENU_CONTROLS && ui->gamepad_page == 1 && ui->player == 0);
        CHECK(rrhk_pad_rows_here() == 0 && rrhk_page_rows() == ACTIONS + RRHK_COMBO_ROWS + 6 && rrhk_action_row() == ui->row);
        key(SDL_SCANCODE_RIGHT); key(SDL_SCANCODE_RIGHT);      /* player 2's keyboard page, then its gamepad page */
        break;
    case 2:
        CHECK(ui->menu == RRHK_MENU_CONTROLS && ui->gamepad_page == 1 && ui->player == 1);
        CHECK(rrhk_pad_rows_here() == 1 && rrhk_page_rows() == 1 + ACTIONS + 2 && ui->row == 0);
        CHECK(rrhk_pad_row_at(0) == &port_row && !rrhk_pad_row_at(1) && rrhk_action_row() == -1);
        key(SDL_SCANCODE_RETURN);                              /* Enter: the next value */
        break;
    case 3:
        CHECK(port_mode == 1 && port_sets == 1 && !ui->capturing);
        key(SDL_SCANCODE_RETURN); key(SDL_SCANCODE_RETURN);    /* 2, then back to 0 */
        break;
    case 4:
        CHECK(port_mode == 0 && port_sets == 3);
        key(SDL_SCANCODE_MINUS);                               /* -: the previous value, wrapping */
        break;
    case 5:
        CHECK(port_mode == 2 && port_icon() == RR_ICON_ROW_PORT_JOYSTICK);
        key(SDL_SCANCODE_DOWN); key(SDL_SCANCODE_RETURN);      /* the next row is player 2's first control */
        break;
    case 6:
        CHECK(ui->row == 1 && rrhk_action_row() == 0 && ui->capturing);
        key(SDL_SCANCODE_ESCAPE);
        break;
    case 7:
        CHECK(!ui->capturing);
        key(SDL_SCANCODE_LEFT);                                /* player 2's keyboard page: no machine row */
        break;
    case 8:
        CHECK(ui->gamepad_page == 0 && ui->player == 1 && rrhk_pad_rows_here() == 0);
        key(SDL_SCANCODE_F2);
        break;
    case 9: stop = true; break;
    default: break;
    }
}

/* 1.9.0 (Arthur, 20 Nov 2026): the F2 main page (MENU) opens on the Controls tile; Enter opens the players' sub-page (CONTROLS:
 * player 1's keyboard and pad, player 2's, a line of four); Esc and the pad's B come back to the main page with Controls selected;
 * a page opened from the sub-page comes back to the sub-page. The Display mode tile (after Options) is F4: each Enter the next
 * mode, saved, the menu staying open; four presses come back to the window. */
static void controls_tile_script(void) {
    RrhkUi *ui = rrhk_ui();
    switch (step++) {
    case 0: CHECK(ui->fullscreen == 0); key(SDL_SCANCODE_F2); break;
    case 1: {   /* F2 opens on Controls; Arthur's order (7 December 2026): Controls, Display, Options, Saves, Restart, Quit */
        CHECK(ui->menu == RRHK_MENU_HUB && !rrhk_hub_in_controls() && rrhk_hub_selected() == 0);
        CHECK(!strcmp(rrhk_hub_title(), rr_tr("Menu")));
        hub_order_and_lines("the console");
        CHECK(rrhk_hub_tile_of("controls") == 0 && rrhk_hub_tile_of("display") == 1 && rrhk_hub_tile_of("options") == 2);
        const int saves = rrhk_hub_tile_of("saves"), restart = rrhk_hub_tile_of("restart"), quit = rrhk_hub_tile_of("quit");
        CHECK(!rrhk_saves_offered() ? saves < 0 : saves > 2 && saves < restart);
        CHECK(restart == quit - 2 && rrhk_hub_tile_of("help") == quit - 1);
        int lines[4];
        const int n = rrhk_hub_lines(lines, 4);
        fprintf(stderr, "[check] F2 tiles: %d in %d line(s): %d%s%d\n", quit + 1, n, lines[0], n > 1 ? " + " : "", n > 1 ? lines[1] : 0);
        CHECK(n == (quit + 1 <= 3 ? 1 : 2) && (n == 1 || (lines[0] - lines[1] >= 0 && lines[0] - lines[1] <= 1)));
        key(SDL_SCANCODE_RETURN);
        break; }
    case 2:
        CHECK(ui->menu == RRHK_MENU_HUB && rrhk_hub_in_controls() && rrhk_hub_selected() == 0);
        CHECK(!strcmp(rrhk_hub_title(), rr_tr("Controls")));
        key(SDL_SCANCODE_DOWN); key(SDL_SCANCODE_UP);   /* two players: a line of four, the wheel's tile (D40) under it, and back */
        key(SDL_SCANCODE_RIGHT); key(SDL_SCANCODE_RIGHT); key(SDL_SCANCODE_RIGHT); key(SDL_SCANCODE_RETURN);   /* player 2's pad */
        break;
    case 3:
        CHECK(ui->menu == RRHK_MENU_CONTROLS && ui->player == 1 && ui->gamepad_page == 1);
        key(SDL_SCANCODE_ESCAPE);
        break;
    case 4:     /* back on the sub-page, the same tile selected; Esc: the main page, Controls selected */
        CHECK(ui->menu == RRHK_MENU_HUB && rrhk_hub_in_controls() && rrhk_hub_selected() == 3);
        key(SDL_SCANCODE_RIGHT); key(SDL_SCANCODE_RETURN);
        break;
    case 5: CHECK(ui->menu == RRHK_MENU_WHEEL); key(SDL_SCANCODE_ESCAPE); break;      /* « Wheel and pedals » */
    case 6:
        CHECK(ui->menu == RRHK_MENU_HUB && rrhk_hub_in_controls() && rrhk_hub_selected() == 4);
        key(SDL_SCANCODE_ESCAPE);
        break;
    case 7:
        CHECK(ui->menu == RRHK_MENU_HUB && !rrhk_hub_in_controls() && rrhk_hub_selected() == home_tile());
        key(SDL_SCANCODE_RETURN);
        break;
    case 8: CHECK(rrhk_hub_in_controls()); button(SDL_CONTROLLER_BUTTON_B, true); break;     /* the pad's B: back */
    case 9: break;                                                                         /* the pad's event arrives */
    case 10:
        button(SDL_CONTROLLER_BUTTON_B, false);
        CHECK(ui->menu == RRHK_MENU_HUB && !rrhk_hub_in_controls() && rrhk_hub_selected() == home_tile());
        key(SDL_SCANCODE_RIGHT);                                      /* Controls, then Display mode */
        break;
    case 11: CHECK(rrhk_hub_selected() == rrhk_hub_tile_of("display")); key(SDL_SCANCODE_RETURN); break;
    case 12:
        CHECK(ui->menu == RRHK_MENU_HUB && ui->fullscreen == 1 && ini(L"Test3D.Video", L"display_mode") == 1);
        key(SDL_SCANCODE_RETURN);
        break;
    case 13: CHECK(ui->menu == RRHK_MENU_HUB && ui->fullscreen == 2); key(SDL_SCANCODE_RETURN); break;
    case 14: CHECK(ui->menu == RRHK_MENU_HUB && ui->fullscreen == 3); key(SDL_SCANCODE_RETURN); break;
    case 15:
        CHECK(ui->menu == RRHK_MENU_HUB && ui->fullscreen == 0 && ini(L"Test3D.Video", L"display_mode") == 0);
        key(SDL_SCANCODE_ESCAPE);
        break;
    case 16: CHECK(ui->menu == 0); stop = true; break;
    default: break;
    }
}

/* D46: a machine whose game is not driven with a wheel has no wheel tile (with a wheel plugged neither: RRHK_WHEEL_NONE); a machine with two
 * pages of its own has a tile for each, in their order, and each keeps its own keys. */
static int page_drawn, page_pressed;
static void first_draw(RrhkUi *ui, const RrhkMenuCtx *ctx) { (void)ui; (void)ctx; page_drawn = 1; }
static void second_draw(RrhkUi *ui, const RrhkMenuCtx *ctx) { (void)ui; (void)ctx; page_drawn = 2; }
static void first_key(RrhkUi *ui, SDL_Scancode code) { (void)ui; if (code == SDL_SCANCODE_RETURN) page_pressed = 1; }
static void second_key(RrhkUi *ui, SDL_Scancode code) { (void)ui; if (code == SDL_SCANCODE_RETURN) page_pressed = 2; }
static const RrhkPage first_page = {"Retro-Recomp - Gun", NULL, first_draw, first_key, false}, second_page = {"DIP switches", NULL, second_draw, second_key, false};
static void two_pages_script(void) {
    RrhkUi *ui = rrhk_ui();
    switch (step++) {
    case 0: CHECK(!rrhk_wheel_offered() && rrhk_machine_page(0) == &first_page && rrhk_machine_page(1) == &second_page && !rrhk_machine_page(2));
        hub_order_and_lines("two pages of its own");
        to_controls(); key(SDL_SCANCODE_RETURN); break;
    case 1: CHECK(rrhk_hub_in_controls()); key(SDL_SCANCODE_LEFT); break;      /* from the first tile: the last one, player 2's gamepad */
    case 2: {   /* the main page: Controls, Display, Options, then the machine's two pages (Arthur's order, 7 December 2026) */
        CHECK(rrhk_hub_selected() == 3);
        key(SDL_SCANCODE_ESCAPE);
        for (int i = rrhk_hub_tile_of("machine"); i > 0; --i) key(SDL_SCANCODE_RIGHT);
        key(SDL_SCANCODE_RETURN);
        break; }
    case 3: CHECK(ui->menu == RRHK_MENU_PAGE && rrhk_page_at == 0); key(SDL_SCANCODE_RETURN); break;
    case 4: CHECK(page_drawn == 1 && page_pressed == 1); key(SDL_SCANCODE_RIGHT); break;
    case 5: CHECK(ui->menu == RRHK_MENU_PAGE && rrhk_page_at == 1); key(SDL_SCANCODE_RETURN); break;
    case 6: CHECK(page_drawn == 2 && page_pressed == 2); key(SDL_SCANCODE_RIGHT); break;
    case 7: CHECK(ui->menu == RRHK_MENU_OPTIONS); key(SDL_SCANCODE_LEFT); break;
    case 8: CHECK(ui->menu == RRHK_MENU_PAGE && rrhk_page_at == 1); key(SDL_SCANCODE_ESCAPE); key(SDL_SCANCODE_RIGHT); key(SDL_SCANCODE_RETURN); break;
    case 9: CHECK(ui->menu == RRHK_MENU_PAGE && rrhk_page_at == 1 && page_drawn == 2); key(SDL_SCANCODE_F2); break;      /* its tile */
    case 10: CHECK(ui->menu == 0); stop = true; break;
    default: break;
    }
}

/* 1.9.0: the F2 menu's last tile, Quit: the same "Quit? No / Yes" as Esc (No selected); No and Esc come back to the tiles, a
 * second Esc to the game. (1.7.6 to 1.8.0 had it as the options page's last row.) */
static void quit_row_script(void) {
    RrhkUi *ui = rrhk_ui();
    switch (step++) {
    case 0: hub_from_end(1); break;      /* from the first tile, Left: the last one, Quit */
    case 1: CHECK(ui->menu == RRHK_MENU_HUB); key(SDL_SCANCODE_RETURN); break;
    case 2:
        CHECK(ui->menu == RRHK_MENU_QUIT && ui->parent_menu == RRHK_MENU_HUB);
        frames_mark = frames;
        key(SDL_SCANCODE_RETURN);                       /* No is selected */
        break;
    case 3:
        CHECK(ui->menu == RRHK_MENU_HUB && frames == frames_mark);   /* back on the tiles; the game did not run */
        key(SDL_SCANCODE_RETURN);                       /* the Quit tile is still selected */
        break;
    case 4: CHECK(ui->menu == RRHK_MENU_QUIT); key(SDL_SCANCODE_ESCAPE); break;
    case 5: CHECK(ui->menu == RRHK_MENU_HUB); key(SDL_SCANCODE_ESCAPE); break;
    case 6: CHECK(ui->menu == 0); hub_from_end(1); key(SDL_SCANCODE_RETURN); break;
    case 7:     /* Quit, Yes: the loop ends */
        CHECK(ui->menu == RRHK_MENU_QUIT);
        key(SDL_SCANCODE_RIGHT); key(SDL_SCANCODE_RETURN);
        break;
    case 8: break;
    default: break;
    }
}

/* R26 (Arthur, 6 December 2026): on a computer (machine_fkeys, F1-F10 the machine's) F12 also opens the F2 tiles and closes them, Ctrl+F2 is the
 * F2 of the other machines, and Ctrl+F12 is not the menu (it stays the fallback hints); on a console (no machine_fkeys) F2 opens the tiles and
 * F12 does not. */
static void key_with(SDL_Scancode code, Uint16 mod) {
    SDL_Event event;
    memset(&event, 0, sizeof event);
    event.type = SDL_KEYDOWN; event.key.state = SDL_PRESSED;
    event.key.keysym.scancode = code; event.key.keysym.sym = SDL_GetKeyFromScancode(code); event.key.keysym.mod = mod;
    SDL_PushEvent(&event);
    event.type = SDL_KEYUP; event.key.state = SDL_RELEASED;
    SDL_PushEvent(&event);
}
static void computer_fkeys_script(void) {
    RrhkUi *ui = rrhk_ui();
    switch (step++) {
    case 0: CHECK(rrhk_fkeys_guest() && ui->menu == 0); key(SDL_SCANCODE_F12); break;
    case 1: CHECK(ui->menu == RRHK_MENU_HUB); key(SDL_SCANCODE_F12); break;            /* F12 closes them again */
    case 2: CHECK(ui->menu == 0); key_with(SDL_SCANCODE_F12, KMOD_LCTRL); break;      /* Ctrl+F12 is not the menu */
    case 3: CHECK(ui->menu == 0); key_with(SDL_SCANCODE_F2, KMOD_LCTRL); break;       /* Ctrl+F2 is */
    case 4: CHECK(ui->menu == RRHK_MENU_HUB); key_with(SDL_SCANCODE_F2, KMOD_LCTRL); break;
    case 5: CHECK(ui->menu == 0); key(SDL_SCANCODE_F2); break;                         /* the kit alone has no machine adapter to keep F2 from it */
    case 6: CHECK(ui->menu == RRHK_MENU_HUB); key(SDL_SCANCODE_ESCAPE); break;
    case 7: CHECK(ui->menu == 0); stop = true; break;
    default: break;
    }
}
/* B1 of the review: on a computer the options row « F12 Record fallback hints » toggles (Enter, pad A) and never closes the menu. */
static void feedback_row_script(void) {
    RrhkUi *ui = rrhk_ui();
    static int mark;
    switch (step++) {
    case 0: CHECK(rrhk_fkeys_guest() && rrhk_hints_kept()); mark = feedback_toggles; ui->menu = RRHK_MENU_OPTIONS; break;
    case 1: case 2: case 3: case 4: case 5: case 6: case 7: case 8: case 9: case 10: case 11: case 12: case 13: case 14: case 15: case 16: case 17: case 18:
        if (rrhk_option_selected_key() == SDL_SCANCODE_F12) { key(SDL_SCANCODE_RETURN); step = 20; }
        else key(SDL_SCANCODE_DOWN);
        break;
    case 19: CHECK(0); stop = true; break;                          /* the row was never reached */
    case 20: break;
    case 21: CHECK(ui->menu == RRHK_MENU_OPTIONS && feedback_toggles == mark + 1); button(SDL_CONTROLLER_BUTTON_A, true); break;
    case 22: button(SDL_CONTROLLER_BUTTON_A, false); break;
    case 23: break;
    case 24: CHECK(ui->menu == RRHK_MENU_OPTIONS && feedback_toggles == mark + 2); ui->menu = 0; stop = true; break;     /* the game runs again, and the run ends */
    default: break;
    }
}
static void console_fkeys_script(void) {
    RrhkUi *ui = rrhk_ui();
    switch (step++) {
    case 0: CHECK(!rrhk_fkeys_guest() && ui->menu == 0); key(SDL_SCANCODE_F12); break;
    case 1: CHECK(ui->menu == 0); key(SDL_SCANCODE_F2); break;                         /* F12 is no menu key on a console */
    case 2: CHECK(ui->menu == RRHK_MENU_HUB); key(SDL_SCANCODE_F2); break;
    case 3: CHECK(ui->menu == 0); stop = true; break;
    default: break;
    }
}
/* The save menu, the first F2 tile: S saves in the selected slot with the machine's own picture beside it (its size, its pixels);
 * Undo and Redo give a save's former file back and take it away again; Enter loads, and Undo then loads the game as it was before
 * the load, Redo the slot's again; the quick save is never written from the menu, and an empty one has nothing to load. The
 * machine's state is one number, written and read by its state_file. */
static int slot_value, slot_loads;
static int slot_wait;              /* frames waited for the pad's event */
static bool slot_fail_writes;       /* D60, review S5: the machine cannot write its state */
static int slot_rewinding;          /* D60, review S5: states written or read while a rewind had the side effects off */
static bool rewind_effects = true;
static bool slot_big;               /* D60, review S4: a 2 MiB state, which F8 packs behind the game */
static bool slot_file(const wchar_t *path, bool load) {
    if (!rewind_effects) ++slot_rewinding;
    if (!load && slot_fail_writes) return false;
    FILE *file = rr_fopen(path, load ? L"rb" : L"wb");
    if (!file) return false;
    bool ok = load ? fread(&slot_value, sizeof slot_value, 1, file) == 1 : fwrite(&slot_value, sizeof slot_value, 1, file) == 1;
    for (uint32_t i = 0; ok && !load && slot_big && i < (2u << 20) / 4 - 1; ++i) {      /* the rest: sparse, as a machine's memory */
        const uint32_t word = i % 7 ? 0 : i * 2654435761u;
        ok = fwrite(&word, sizeof word, 1, file) == 1;
    }
    ok = fclose(file) == 0 && ok;
    if (ok && load) ++slot_loads;
    return ok;
}
/* A slot's state as the kit packed it (« RRZS », version, size, the zlib stream): the machine's number; -1 missing, -2 not packed. */
static int slot_read(const wchar_t *path) {
    uint8_t head[12];
    FILE *file = rr_fopen(path, L"rb");
    if (!file) return -1;
    const bool ours = fread(head, 1, sizeof head, file) == sizeof head && !memcmp(head, "RRZS", 4);
    fclose(file);
    int value = -2;
    if (!ours || head[8] != sizeof value || !rrhk_unpack_file(path, sizeof head, &value, sizeof value)) return -2;
    return value;
}
/* A state as a machine wrote it before the kit packed its states: still loaded. */
static void slot_write_raw(const wchar_t *path, int value) {
    FILE *file = rr_fopen(path, L"wb");
    if (file) { fwrite(&value, sizeof value, 1, file); fclose(file); }
}
/* One byte of a file turned over: a damaged state. */
static void slot_damage(const wchar_t *path) {
    FILE *file = rr_fopen(path, L"r+b");
    int c;
    if (!file) return;
    if (fseek(file, -1, SEEK_END) == 0 && (c = fgetc(file)) != EOF && fseek(file, -1, SEEK_END) == 0) fputc(c ^ 0x5A, file);
    fclose(file);
}
static uint32_t slot_word(const uint8_t *at) { return (uint32_t)at[0] | (uint32_t)at[1] << 8 | (uint32_t)at[2] << 16 | (uint32_t)at[3] << 24; }
/* A slot's picture: true when its header is ours and gives the machine's visible size, and its first and last pixels are those of
 * the machine's picture (green, the red corner), stored as they are, not scaled. */
static bool slot_picture(const wchar_t *path) {
    FILE *file = rr_fopen(path, L"rb");
    uint8_t head[36];                                /* version 3: its state's tag after the 28 bytes of version 2 */
    if (!file) return false;
    bool ok = fread(head, 1, sizeof head, file) == sizeof head && !memcmp(head, "RRSS", 4) && slot_word(head + 4) == 3 &&
              (int)slot_word(head + 8) == width() && (int)slot_word(head + 12) == height() && slot_word(head + 20) != 0;
    const long packed = ok && fseek(file, 0, SEEK_END) == 0 ? ftell(file) - (long)sizeof head : 0;
    fclose(file);
    const size_t count = (size_t)width() * height();
    uint8_t *pixels = ok ? (uint8_t *)malloc(count * 4) : NULL;
    ok = pixels && packed > 0 && (size_t)packed < count && rrhk_unpack_file(path, sizeof head, pixels, count * 4) &&   /* packed: smaller */
         slot_word(pixels) == (0xff000000u | GREEN) && slot_word(pixels + (count - 1) * 4) == (0xff000000u | RED);
    free(pixels);
    return ok;
}
/* D60, the save menu's review S1: RR_SAVES_KILL_AT=<stage> saves slot 1 (7), then saves it again (9) and ends the process at that
 * stage of the second save, as a crash or a kill would; RR_SAVES_AFTER_KILL=<stage>, the next run, finds the slot whole (7 before
 * the rename, 9 after it) and, at its first step, every leftover sorted: the same bytes as a slot removed, the others kept aside
 * (capabilities.state.kept0), the spare copies gone. tools/hostkit_capabilities_selftest.py runs both, once per stage. */
static int kill_stage;
static void saves_shots_clean(void);
static void kill_here(int stage) { if (stage == kill_stage) { fflush(NULL); _Exit(3); } }
static void kill_script(void) {
    RrhkUi *ui = rrhk_ui();
    switch (step++) {
    case 0: saves_shots_clean(); rr_remove(L"capabilities.state.kept0"); slot_value = 7; open_saves(); key(SDL_SCANCODE_S); break;
    case 3: CHECK(ui->menu == RRHK_MENU_SAVES && slot_read(L"capabilities.state.slot1") == 7);
        slot_value = 9; rrhk_saves_test_stage = kill_here; key(SDL_SCANCODE_S); break;
    case 30: CHECK(0); stop = true; break;          /* the process should have ended */
    default: break;
    }
}
static bool exists_any(const wchar_t *format, int count) {
    wchar_t name[64];
    for (int i = 0; i < count; ++i) { swprintf(name, 64, format, i); if (rr_exists(name)) return true; }
    return false;
}
static void after_kill_script(void) {
    RrhkUi *ui = rrhk_ui();
    const int whole = kill_stage < 5 ? 7 : 9;
    switch (step++) {
    case 0:
        CHECK(slot_read(L"capabilities.state.slot1") == whole);          /* never neither */
        slot_value = 5; open_saves(); key(SDL_SCANCODE_RIGHT); key(SDL_SCANCODE_S);     /* a first step: the leftovers are sorted */
        break;
    case 3: {
        CHECK(ui->menu == RRHK_MENU_SAVES && slot_read(L"capabilities.state.slot2") == 5 && slot_read(L"capabilities.state.slot1") == whole);
        /* the other state of the killed save, unless a slot holds it: before the rename the new one (9), after it the former (7) */
        CHECK(slot_read(L"capabilities.state.kept0") == (whole == 7 ? 9 : 7));
        CHECK(!rr_exists(L"capabilities.state.kept1"));
        CHECK(!rr_exists(L"capabilities.state.slot1.new") && !rr_exists(L"capabilities.state.slot1.shot.new"));
        CHECK(!exists_any(L"capabilities.state.undo%d.copy", 33) && !exists_any(L"capabilities.state.undo%d.swap", 33));
        CHECK(!rr_exists(L"capabilities.state.undo1"));                  /* this run's step is undo0; the killed run's undo1 sorted */
        key(SDL_SCANCODE_ESCAPE); key(SDL_SCANCODE_ESCAPE);
        break;
    }
    case 5: saves_shots_clean(); rr_remove(L"capabilities.state.kept0"); rr_remove(L"capabilities.state.kept0.shot"); stop = true; break;
    default: break;
    }
}
/* D60, the review's S2: a save asked while the machine cannot save yet runs frames behind the menu until it can, and none of them
 * gets the press that asked (pad X, the game's Square). */
static uint64_t busy_from;
static int busy_leaked;
static void busy_save_script(void) {
    RrhkUi *ui = rrhk_ui();
    if (step > 2 && step < 30 && frames > busy_from && last_pad[0]) ++busy_leaked;
    switch (step++) {
    case 0: saves_shots_clean(); slot_value = 6; open_saves(); key(SDL_SCANCODE_HOME); key(SDL_SCANCODE_RIGHT); break;
    case 2: CHECK(ui->menu == RRHK_MENU_SAVES); busy_frames = 12; busy_from = frames; button(SDL_CONTROLLER_BUTTON_X, true); break;
    case 30:
        CHECK(slot_read(L"capabilities.state.slot1") == 6 && frames >= busy_from + 10);   /* ran behind the menu, then saved */
        CHECK(busy_leaked == 0);
        button(SDL_CONTROLLER_BUTTON_X, false); key(SDL_SCANCODE_ESCAPE); key(SDL_SCANCODE_ESCAPE);
        break;
    case 33: saves_shots_clean(); stop = true; break;
    default: break;
    }
}
/* D60: F8 packs the quick state; the same file under a build that keeps no states (the Master System's « functions » engine) is
 * refused before the machine is asked anything, and read as before by the build that has them. */
static int refused_loads;
static void no_states_script(void) {
    RrhkUi *ui = rrhk_ui();
    switch (step++) {
    case 0: saves_shots_clean(); slot_value = 3; key(SDL_SCANCODE_F8); break;
    case 3:
        CHECK(slot_read(L"capabilities.state") == 3);                       /* packed by the kit */
        saves_machine->no_states = true; refused_loads = slot_loads; slot_value = 8;
        key(SDL_SCANCODE_F9);
        break;
    case 6:
        CHECK(slot_loads == refused_loads && slot_value == 8 && ui->menu == 0);     /* refused: the machine never read it */
        CHECK(!rr_exists(L"capabilities.state.raw"));
        saves_machine->no_states = false;
        key(SDL_SCANCODE_F9);
        break;
    case 9: CHECK(slot_loads == refused_loads + 1 && slot_value == 3); saves_shots_clean(); stop = true; break;     /* read as before */
    default: break;
    }
}
/* D60, the review's S5: no save menu in a session; a save the machine fails leaves the slot as it was, and nothing beside it; a
 * packed state and a picture asking for more than their file could give are refused by that bound (rrhk_pack_refused), before the
 * 512 MB and 16384-pixel caps. */
static void s5_script(void) {
    RrhkUi *ui = rrhk_ui();
    static int refused;
    switch (step++) {
    case 0: {
        rrhk_session_on = true; CHECK(!rrhk_saves_offered()); rrhk_session_on = false;
        CHECK(rrhk_saves_offered());
        saves_shots_clean();
        /* slot 2: a packed state claiming 1 MB from 100 bytes; slot 3: a picture claiming 4096 x 4096 from 60 bytes (both read
         * as the page opens or loads, so written before it first opens) */
        static uint8_t bomb[12 + 100], picture[28 + 60];
        memset(bomb, 0, sizeof bomb); memcpy(bomb, "RRZS", 4); bomb[4] = 1; bomb[10] = 0x10;      /* 0x100000 bytes */
        FILE *file = rr_fopen(L"capabilities.state.slot2", L"wb");
        if (file) { fwrite(bomb, 1, sizeof bomb, file); fclose(file); }
        memset(picture, 0, sizeof picture); memcpy(picture, "RRSS", 4); picture[4] = 2; picture[9] = 0x10; picture[13] = 0x10;
        file = rr_fopen(L"capabilities.state.slot3", L"wb");
        if (file) { fwrite(&slot_value, sizeof slot_value, 1, file); fclose(file); }
        file = rr_fopen(L"capabilities.state.slot3.shot", L"wb");
        if (file) { fwrite(picture, 1, sizeof picture, file); fclose(file); }
        refused = rrhk_pack_refused;
        slot_value = 7; open_saves(); key(SDL_SCANCODE_HOME); key(SDL_SCANCODE_RIGHT); key(SDL_SCANCODE_S);
        break;
    }
    case 3: CHECK(slot_read(L"capabilities.state.slot1") == 7); slot_fail_writes = true; slot_value = 9; key(SDL_SCANCODE_S); break;
    case 6:
        slot_fail_writes = false;
        CHECK(ui->menu == RRHK_MENU_SAVES && slot_read(L"capabilities.state.slot1") == 7);       /* the slot as it was */
        CHECK(!strcmp(ui->status, rr_tr("Cannot save game state")));
        CHECK(!rr_exists(L"capabilities.state.slot1.new") && !rr_exists(L"capabilities.state.slot1.new.raw"));
        slot_wait = slot_loads;
        key(SDL_SCANCODE_RIGHT); key(SDL_SCANCODE_RETURN);                       /* slot 2 */
        break;
    case 9:
        CHECK(ui->menu == RRHK_MENU_SAVES && slot_loads == slot_wait);          /* slot 2 refused, the game untouched */
        CHECK(rrhk_pack_refused == refused + 2);                                  /* by the bound: slot 3's picture and slot 2 */
        key(SDL_SCANCODE_ESCAPE); key(SDL_SCANCODE_ESCAPE);
        break;
    case 11: saves_shots_clean(); stop = true; break;
    default: break;
    }
}
/* D60, the review's S5 and contract 4: a save asked as the menu opens over a held rewind is served only once the rewind has
 * stopped (the side effects back on), never in a rewound frame. */
static void rewind_save_script(void) {
    RrhkUi *ui = rrhk_ui();
    const int s = step++;
    if (s == 1) { if (!rrhk_rewind_on()) rrhk_rewind_cycle(); CHECK(rrhk_rewind_on()); saves_shots_clean(); }
    else if (s == 60) ui->rewind_hold = 1;                                           /* Backspace held: rewinding */
    else if (s == 70) {
        CHECK(!rewind_effects);
        slot_rewinding = 0; slot_value = 4;
        open_saves(); key(SDL_SCANCODE_HOME); key(SDL_SCANCODE_RIGHT); key(SDL_SCANCODE_S);
    } else if (s == 80) {
        CHECK(slot_read(L"capabilities.state.slot1") == 4 && slot_rewinding == 0);
        ui->rewind_hold = 0; key(SDL_SCANCODE_ESCAPE); key(SDL_SCANCODE_ESCAPE);
    } else if (s == 84) { saves_shots_clean(); stop = true; }
}
/* D60, the review's S4: F8 packs a large state behind the game; F9 at the next frame waits for it and loads it; F8 then the game's
 * end at once still leaves the packed state whole (the next run loads it). */
static void big_state_script(void) {
    switch (step++) {
    case 0: saves_shots_clean(); slot_big = true; slot_value = 11; key(SDL_SCANCODE_F8); break;
    case 2: slot_value = 22; key(SDL_SCANCODE_F9); break;
    case 5: CHECK(slot_value == 11); slot_value = 33; key(SDL_SCANCODE_F8); break;
    case 7: stop = true; break;                      /* the game ends while the state may still be packing */
    default: break;
    }
}
static void big_state_after(void) {
    switch (step++) {
    case 0: slot_value = 44; key(SDL_SCANCODE_F9); break;
    case 3: CHECK(slot_value == 33); slot_big = false; saves_shots_clean(); stop = true; break;
    default: break;
    }
}
/* ---- the save-follow review's checks (A1, A2, A4, A5 and S5's three) ---- */
static void push_key(SDL_Scancode code, bool repeat);
static Uint8 *key_state(void);
static void put_file(const wchar_t *path, const void *data, size_t size) {
    FILE *file = rr_fopen(path, L"wb");
    if (file) { fwrite(data, 1, size, file); fclose(file); }
}
static size_t get_file(const wchar_t *path, uint8_t *data, size_t capacity) {
    FILE *file = rr_fopen(path, L"rb");
    if (!file) return 0;
    const size_t got = fread(data, 1, capacity, file);
    fclose(file);
    return got;
}
static void copy_file(const wchar_t *from, const wchar_t *to) {
    static uint8_t data[1 << 16];
    put_file(to, data, get_file(from, data, sizeof data));
}
#ifdef _WIN32
/* A file held open for `hold_ms` by another thread, as an antivirus or an indexer does for a moment: a rename over it fails. */
static FILE *held_file;
static int hold_ms;
static int SDLCALL let_go(void *unused) { (void)unused; SDL_Delay((Uint32)hold_ms); if (held_file) fclose(held_file); held_file = NULL; return 0; }
static void hold_file(const wchar_t *path, int ms) {
    held_file = rr_fopen(path, L"rb");
    hold_ms = ms;
    SDL_Thread *thread = held_file ? SDL_CreateThread(let_go, "holder", NULL) : NULL;
    if (thread) SDL_DetachThread(thread);
}
#endif

/* A1: an Undo stopped after the step's state went over the slot (the last rename refused): the slot holds the former save, the new
 * one only in the step's copy, the step itself gone. The next Undo finishes it (the copy becomes the step), never erases the copy;
 * a Redo then brings the new save back. And a slot held open for 40 ms is still saved: the rename is tried again. */
static void broken_swap_script(void) {
    RrhkUi *ui = rrhk_ui();
    switch (step++) {
    case 0: saves_shots_clean(); slot_value = 7; open_saves(); key(SDL_SCANCODE_HOME); key(SDL_SCANCODE_RIGHT); key(SDL_SCANCODE_S); break;
    case 3: slot_value = 9; key(SDL_SCANCODE_S); break;
    case 6:
        CHECK(slot_read(L"capabilities.state.slot1") == 9 && slot_read(L"capabilities.state.undo1") == 7);
        copy_file(L"capabilities.state.slot1", L"capabilities.state.undo1.swap");     /* the copy of the new save (9) */
        copy_file(L"capabilities.state.undo1", L"capabilities.state.slot1");          /* the step went over the slot (7) */
        rr_remove(L"capabilities.state.undo1");                                       /* and the copy's rename never came */
        key(SDL_SCANCODE_UP); key(SDL_SCANCODE_RETURN);                               /* Undo again */
        break;
    case 9:
        CHECK(slot_read(L"capabilities.state.slot1") == 7 && slot_read(L"capabilities.state.undo1") == 9);
        CHECK(!rr_exists(L"capabilities.state.undo1.swap"));
        key(SDL_SCANCODE_RIGHT); key(SDL_SCANCODE_RETURN);                            /* Redo */
        break;
    case 12:
        CHECK(slot_read(L"capabilities.state.slot1") == 9);
        key(SDL_SCANCODE_DOWN);
#ifdef _WIN32
        hold_file(L"capabilities.state.slot1", 40);      /* held for a moment: Windows refuses the rename, the retries wait it out */
#endif
        slot_value = 4; key(SDL_SCANCODE_S);
        break;
    case 15:
        CHECK(slot_read(L"capabilities.state.slot1") == 4 && strcmp(ui->status, rr_tr("Cannot save game state")) != 0);
        key(SDL_SCANCODE_ESCAPE); key(SDL_SCANCODE_ESCAPE);
        break;
    case 18: saves_shots_clean(); stop = true; break;
    default: break;
    }
}
/* A2: a picture whose state was replaced by another save's (a crash between the two renames) is not shown; the slot's own is. */
static void picture_tag_script(void) {
    switch (step++) {
    case 0: saves_shots_clean(); slot_value = 3; open_saves(); key(SDL_SCANCODE_HOME); key(SDL_SCANCODE_RIGHT); key(SDL_SCANCODE_S); break;
    case 3: slot_value = 5; key(SDL_SCANCODE_RIGHT); key(SDL_SCANCODE_S); break;
    case 6:
        CHECK(rrhk_saves_slot_shown(1) && rrhk_saves_slot_shown(2));
        key(SDL_SCANCODE_ESCAPE); key(SDL_SCANCODE_ESCAPE);
        copy_file(L"capabilities.state.slot2", L"capabilities.state.slot1");      /* slot 1: slot 2's state beside slot 1's picture */
        break;
    case 8: stop = true; break;                      /* the next run reads the files as they are */
    default: break;
    }
}
static void picture_tag_after(void) {
    switch (step++) {
    case 0: open_saves(); break;
    case 3: CHECK(!rrhk_saves_slot_shown(1) && rrhk_saves_slot_shown(2)); key(SDL_SCANCODE_ESCAPE); key(SDL_SCANCODE_ESCAPE); break;
    case 5: saves_shots_clean(); stop = true; break;
    default: break;
    }
}
/* A4: eight saves already kept aside (kept0 the oldest) and one more left by a run that ended early: the oldest goes, the others
 * move down, the new one is kept7, and the page says so once. */
static void kept_script(void) {
    RrhkUi *ui = rrhk_ui();
    wchar_t name[64];
    switch (step++) {
    case 0:
        saves_shots_clean();
        for (int n = 0; n < 1000; ++n) {               /* what an earlier failed run may have left */
            swprintf(name, 64, L"capabilities.state.kept%d", n); rr_remove(name);
            swprintf(name, 64, L"capabilities.state.kept%d.shot", n); rr_remove(name);
        }
        for (int n = 0; n < 8; ++n) {
            slot_value = 100 + n; swprintf(name, 64, L"capabilities.state.kept%d", n);
            slot_write_raw(name, 100 + n);
        }
        slot_write_raw(L"capabilities.state.undo3", 42);                          /* a step left by a run that ended early */
        slot_value = 1; open_saves(); key(SDL_SCANCODE_HOME); key(SDL_SCANCODE_RIGHT); key(SDL_SCANCODE_S);
        break;
    case 3: {
        uint8_t bytes[4] = {0};
        int value = 0;
        get_file(L"capabilities.state.kept0", bytes, 4); memcpy(&value, bytes, 4);
        CHECK(value == 101);                                                      /* the oldest went, the others moved down */
        get_file(L"capabilities.state.kept7", bytes, 4); memcpy(&value, bytes, 4);
        CHECK(value == 42 && !rr_exists(L"capabilities.state.kept8") && !rr_exists(L"capabilities.state.undo3"));
        char said[160];
        snprintf(said, sizeof said, rr_tr("Kept a save from an interrupted session: kept%d"), 7);
        CHECK(!strncmp(ui->status, said, strlen(said)));                         /* first, whole (N2) */
        key(SDL_SCANCODE_ESCAPE); key(SDL_SCANCODE_ESCAPE);
        break;
    }
    case 5:
        for (int n = 0; n < 8; ++n) { swprintf(name, 64, L"capabilities.state.kept%d", n); rr_remove(name); }
        saves_shots_clean(); stop = true;
        break;
    default: break;
    }
}
#ifdef _WIN32
/* A5: F8 of a large state whose file is held open: the packing behind the game cannot write it; « Cannot save game state » is said
 * as soon as the worker ends, and the former quick save is whole. */
static void behind_fail_script(void) {
    RrhkUi *ui = rrhk_ui();
    switch (step++) {
    case 0: saves_shots_clean(); slot_big = false; slot_value = 2; key(SDL_SCANCODE_F8); break;
    case 3:
        rrhk_pack_wait(); CHECK(slot_read(L"capabilities.state") == 2);
        hold_file(L"capabilities.state", 1500);                                     /* past the retries */
        slot_big = true; slot_value = 8; key(SDL_SCANCODE_F8);
        break;
    case 4: case 5: case 6: case 7: case 8: case 9: case 10: case 11: case 12: case 13: case 14: case 15: case 16: case 17: case 18:
        if (strcmp(ui->status, rr_tr("Cannot save game state"))) SDL_Delay(20); else step = 30;
        break;
    case 19: CHECK(0); stop = true; break;                                           /* never said */
    case 31: SDL_Delay(1600); slot_big = false; rrhk_pack_wait(); CHECK(slot_read(L"capabilities.state") == 2); saves_shots_clean(); stop = true; break;
    default: break;
    }
}
#endif
/* S5: hostile streams (a cut stream, a match before any byte, a stored block, a picture of version 1), the held Enter as the machine
 * receives it, the sixteen steps, and a restart in the same process keeping the history. */
static const uint8_t far_match[21] = {0x52, 0x52, 0x5a, 0x53, 0x01, 0x00, 0x00, 0x00, 0x04, 0x00, 0x00, 0x00, 0x78, 0x01, 0x03,
                                      0x02, 0x00, 0x00, 0x04, 0x00, 0x01};
static const uint8_t stored_six[27] = {0x52, 0x52, 0x5a, 0x53, 0x01, 0x00, 0x00, 0x00, 0x04, 0x00, 0x00, 0x00, 0x78, 0x01, 0x01,
                                       0x04, 0x00, 0xfb, 0xff, 0x06, 0x00, 0x00, 0x00, 0x00, 0x1c, 0x00, 0x07};
static void to_slot(int slot) { key(SDL_SCANCODE_HOME); for (int i = 0; i < slot; ++i) key(SDL_SCANCODE_RIGHT); }
static void streams_script(void) {
    RrhkUi *ui = rrhk_ui();
    static int loads;
    switch (step++) {
    case 0: saves_shots_clean(); slot_value = 3; open_saves(); to_slot(1); key(SDL_SCANCODE_S); break;
    case 3: {
        uint8_t bytes[256];
        const size_t got = get_file(L"capabilities.state.slot1", bytes, sizeof bytes);
        CHECK(got > 16);
        put_file(L"capabilities.state.slot2", bytes, got - 3);                     /* a cut stream */
        put_file(L"capabilities.state.slot3", far_match, sizeof far_match);         /* a match before any byte was written */
        put_file(L"capabilities.state.slot4", stored_six, sizeof stored_six);       /* a stored block: 6 */
        static const uint8_t picture[28 + 16] = {'R', 'R', 'S', 'S', 1, 0, 0, 0, 2, 0, 0, 0, 2, 0, 0, 0, 0x15, 0x34, 0, 0};
        copy_file(L"capabilities.state.slot1", L"capabilities.state.slot5");
        put_file(L"capabilities.state.slot5.shot", picture, sizeof picture);        /* version 1: unpacked, no tag */
        key(SDL_SCANCODE_ESCAPE); key(SDL_SCANCODE_ESCAPE);
        loads = slot_loads;
        break;
    }
    case 5: stop = true; break;                      /* the next run reads the files as they are */
    default: break;
    }
    (void)ui;
}
static void streams_after(void) {
    RrhkUi *ui = rrhk_ui();
    static int loads;
    switch (step++) {
    case 0: loads = slot_loads; open_saves(); to_slot(2); key(SDL_SCANCODE_RETURN); break;
    case 3: CHECK(ui->menu == RRHK_MENU_SAVES && slot_loads == loads); to_slot(3); key(SDL_SCANCODE_RETURN); break;     /* cut: refused */
    case 6: CHECK(ui->menu == RRHK_MENU_SAVES && slot_loads == loads); to_slot(5); break;                               /* far match: refused */
    case 9: CHECK(rrhk_saves_slot_shown(5)); slot_value = 0; to_slot(4); key(SDL_SCANCODE_RETURN); break;               /* version 1 shown */
    case 12: CHECK(ui->menu == 0 && slot_loads == loads + 1 && slot_value == 6); break;                                  /* stored: loaded */
    /* the held Enter: a slot loaded with Enter still held; the machine's next frames get no Start until it is let go */
    case 13: open_saves(); to_slot(1); break;
    case 15: key_state()[SDL_SCANCODE_RETURN] = 1; push_key(SDL_SCANCODE_RETURN, false); break;
    case 19: CHECK(ui->menu == 0 && slot_value == 3 && !(last_pad[0] & 0x4000)); break;
    case 21: CHECK(!(last_pad[0] & 0x4000)); key_state()[SDL_SCANCODE_RETURN] = 0; break;
    case 23: key_state()[SDL_SCANCODE_RETURN] = 1; break;
    case 25: CHECK((last_pad[0] & 0x4000) != 0); key_state()[SDL_SCANCODE_RETURN] = 0; break;
    case 27: saves_shots_clean(); stop = true; break;
    default: break;
    }
}
static void steps_script(void) {
    RrhkUi *ui = rrhk_ui();
    const int s = step++;
    if (s == 0) { saves_shots_clean(); open_saves(); key(SDL_SCANCODE_HOME); key(SDL_SCANCODE_RIGHT); }
    else if (s >= 2 && s < 2 + 17 * 3 && (s - 2) % 3 == 0) { slot_value = (s - 2) / 3 + 1; key(SDL_SCANCODE_S); }    /* 17 saves: 1..17 */
    else if (s == 2 + 17 * 3) { CHECK(slot_read(L"capabilities.state.slot1") == 17); key(SDL_SCANCODE_UP); }
    else if (s > 2 + 17 * 3 && s <= 2 + 17 * 3 + 16 * 3 && (s - 2 - 17 * 3) % 3 == 0) key(SDL_SCANCODE_RETURN);   /* 16 Undos */
    else if (s == 2 + 17 * 3 + 16 * 3 + 3) {
        CHECK(slot_read(L"capabilities.state.slot1") == 1);                        /* sixteen back: the first save's value */
        key(SDL_SCANCODE_RETURN);                                                  /* a seventeenth */
    } else if (s == 2 + 17 * 3 + 16 * 3 + 6) {
        CHECK(slot_read(L"capabilities.state.slot1") == 1 && !strcmp(ui->status, rr_tr("Nothing to undo")));
        key(SDL_SCANCODE_ESCAPE); key(SDL_SCANCODE_ESCAPE);
    } else if (s == 2 + 17 * 3 + 16 * 3 + 8) { saves_shots_clean(); stop = true; }
}
static void restart_script(void) {
    switch (step++) {
    case 0: saves_shots_clean(); slot_value = 5; open_saves(); key(SDL_SCANCODE_HOME); key(SDL_SCANCODE_RIGHT); key(SDL_SCANCODE_S); break;
    case 3: slot_value = 6; key(SDL_SCANCODE_S); break;
    case 6: CHECK(slot_read(L"capabilities.state.slot1") == 6); key(SDL_SCANCODE_ESCAPE); key(SDL_SCANCODE_ESCAPE); break;
    case 8: rrhk_stop(); break;                       /* a reset: the machine reopens in the same process */
    default: break;
    }
}
static void after_restart_script(void) {
    switch (step++) {
    case 0: open_saves(); key(SDL_SCANCODE_UP); key(SDL_SCANCODE_RETURN); break;    /* Undo, in the reopened machine */
    case 3: CHECK(slot_read(L"capabilities.state.slot1") == 5); key(SDL_SCANCODE_ESCAPE); key(SDL_SCANCODE_ESCAPE); break;
    case 5: stop = true; break;
    default: break;
    }
}
/* The save-safety review's N1: from the second large F8 of a run, the poll still waits for that packing to end (it joined at once
 * on a flag the first one left set, holding the game's frame). The worker is slowed by a test-only delay. */
static void behind_again_script(void) {
    switch (step++) {
    case 0: saves_shots_clean(); slot_big = true; slot_value = 21; key(SDL_SCANCODE_F8); break;
    case 3: rrhk_pack_wait(); rrhk_pack_test_delay_ms = 400; slot_value = 22; key(SDL_SCANCODE_F8); break;
    case 6: CHECK(rrhk_pack_pending()); break;                                   /* still behind the game, two frames later */
    case 8: rrhk_pack_wait(); rrhk_pack_test_delay_ms = 0; CHECK(!rrhk_pack_pending()); slot_value = 0; key(SDL_SCANCODE_F9); break;
    case 11: CHECK(slot_value == 22); slot_big = false; saves_shots_clean(); stop = true; break;
    default: break;
    }
}
#ifdef _WIN32
/* N5: kept1, kept2, kept3 (no kept0) and a leftover; kept1 held open, so its move to kept0 is refused: nothing else moves (before,
 * kept3 went over kept2, which was still there), and the leftover is kept after the highest, kept4. */
static void kept_refused_script(void) {
    wchar_t name[64];
    switch (step++) {
    case 0:
        saves_shots_clean();
        for (int n = 0; n < 1000; ++n) { swprintf(name, 64, L"capabilities.state.kept%d", n); rr_remove(name); }
        for (int n = 1; n <= 3; ++n) { swprintf(name, 64, L"capabilities.state.kept%d", n); slot_write_raw(name, 200 + n); }
        slot_write_raw(L"capabilities.state.undo2", 77);
        hold_file(L"capabilities.state.kept1", 2500);
        slot_value = 1; open_saves(); key(SDL_SCANCODE_HOME); key(SDL_SCANCODE_RIGHT); key(SDL_SCANCODE_S);
        break;
    case 3: {
        int seen[5] = {0};
        for (int n = 0; n <= 4; ++n) {
            uint8_t bytes[4] = {0};
            swprintf(name, 64, L"capabilities.state.kept%d", n);
            if (get_file(name, bytes, 4) == 4) memcpy(&seen[n], bytes, 4);
        }
        CHECK(seen[0] == 0 && seen[1] == 201 && seen[2] == 202 && seen[3] == 203 && seen[4] == 77);
        key(SDL_SCANCODE_ESCAPE); key(SDL_SCANCODE_ESCAPE);
        break;
    }
    case 5:
        SDL_Delay(2600);
        for (int n = 0; n <= 4; ++n) { swprintf(name, 64, L"capabilities.state.kept%d", n); rr_remove(name); }
        saves_shots_clean(); stop = true;
        break;
    default: break;
    }
}
#endif
static void saves_script(void) {
    RrhkUi *ui = rrhk_ui();
    static const wchar_t *const slot1 = L"capabilities.state.slot1", *const quick = L"capabilities.state";
    switch (step++) {
    case 0:
        rr_remove(slot1); rr_remove(L"capabilities.state.slot1.shot"); rr_remove(quick);
        slot_write_raw(L"capabilities.state.slot2", 5);      /* slot 2: a state written before the kit packed them (step 12) */
        slot_value = 7; slot_loads = 0;
        CHECK(rrhk_saves_offered());
        open_saves();      /* F2 opens on the save menu's tile */
        saves_line_at = 0; want_saves_line = true;          /* the page as it opens: its key hints on the last line */
        break;
    case 1: CHECK(ui->menu == RRHK_MENU_SAVES); key(SDL_SCANCODE_S); break;          /* slot 1 is selected */
    case 2:
        CHECK(ui->menu == RRHK_MENU_SAVES && slot_read(slot1) == 7 && slot_picture(L"capabilities.state.slot1.shot"));
        saves_line_at = 1; want_saves_line = true;                                  /* « Saved in slot 1 », drawn on the page (A3) */
        break;
    case 3:
        fprintf(stderr, "[check] saves line gold %d then %d, want %d, status [%s]\n", saves_line_gold[0], saves_line_gold[1], want_saves_line, ui->status);
        CHECK(!want_saves_line && saves_line_gold[1] > saves_line_gold[0] + 40);
        slot_value = 9; key(SDL_SCANCODE_S);                                         /* the same slot again */
        break;
    case 4: CHECK(slot_read(slot1) == 9 && (rr_exists(L"capabilities.state.undo0") || rr_exists(L"capabilities.state.undo1")));   /* the former slot 1, for Undo */ key(SDL_SCANCODE_UP); key(SDL_SCANCODE_RETURN); break;    /* Undo */
    case 5: CHECK(slot_read(slot1) == 7 && slot_value == 9); key(SDL_SCANCODE_RIGHT); key(SDL_SCANCODE_RETURN); break;   /* Redo */
    case 6: CHECK(slot_read(slot1) == 9); key(SDL_SCANCODE_DOWN); slot_value = 3; button(SDL_CONTROLLER_BUTTON_A, true); break;   /* load, with A */
    case 7:
        if (ui->menu == RRHK_MENU_SAVES && ++slot_wait < 30) { --step; break; }    /* the pad's event arrives, the load is served */
        CHECK(ui->menu == 0 && slot_value == 9 && slot_loads == 1);
        /* the A that loaded, still held, is the menu's: the game does not see it until it is let go */
        CHECK(ui->pads[0] && SDL_GameControllerGetButton(ui->pads[0], SDL_CONTROLLER_BUTTON_A) && rrhk_options_hidden(0, SDL_CONTROLLER_BUTTON_A));
        button(SDL_CONTROLLER_BUTTON_A, false);
        open_saves(); key(SDL_SCANCODE_UP); key(SDL_SCANCODE_RETURN);   /* Undo the load */
        break;
    case 8:
        CHECK(ui->menu == 0 && slot_value == 3 && slot_loads == 2);
        open_saves(); key(SDL_SCANCODE_UP); key(SDL_SCANCODE_RIGHT);
        key(SDL_SCANCODE_RETURN);                                                    /* Redo it */
        break;
    case 9:
        CHECK(ui->menu == 0 && slot_value == 9 && slot_loads == 3 && slot_read(slot1) == 9);
        open_saves(); key(SDL_SCANCODE_LEFT);   /* the quick save */
        key(SDL_SCANCODE_S);
        break;
    case 10: CHECK(ui->menu == RRHK_MENU_SAVES && slot_read(quick) == -1); key(SDL_SCANCODE_RETURN); break;   /* never written */
    case 11: CHECK(ui->menu == RRHK_MENU_SAVES && slot_loads == 3); key(SDL_SCANCODE_ESCAPE); break;       /* empty: no load */
    case 12: CHECK(ui->menu == RRHK_MENU_HUB && rrhk_hub_selected() == rrhk_hub_tile_of("saves")); key(SDL_SCANCODE_ESCAPE); break;
    case 13:    /* a state written before the kit packed them still loads */
        CHECK(ui->menu == 0);
        open_saves(); key(SDL_SCANCODE_RIGHT); key(SDL_SCANCODE_RIGHT); key(SDL_SCANCODE_RETURN);    /* from the quick save to slot 2 */
        break;
    case 14:    /* a damaged packed state is refused: nothing loaded, the menu stays */
        CHECK(ui->menu == 0 && slot_value == 5 && slot_loads == 4);
        slot_damage(slot1);
        open_saves(); key(SDL_SCANCODE_LEFT); key(SDL_SCANCODE_RETURN);
        break;
    case 15: CHECK(ui->menu == RRHK_MENU_SAVES && slot_value == 5 && slot_loads == 4); key(SDL_SCANCODE_ESCAPE); key(SDL_SCANCODE_ESCAPE); break;
    case 16:    /* Delete: the selected slot's files go; Undo gives them back */
        CHECK(ui->menu == 0 && rr_exists(L"capabilities.state.slot2"));
        open_saves(); key(SDL_SCANCODE_RIGHT); key(SDL_SCANCODE_DELETE);     /* from slot 1 to slot 2 */
        break;
    case 17: CHECK(ui->menu == RRHK_MENU_SAVES && !rr_exists(L"capabilities.state.slot2")); key(SDL_SCANCODE_UP); key(SDL_SCANCODE_RETURN); break;
    case 18: CHECK(ui->menu == RRHK_MENU_SAVES && rr_exists(L"capabilities.state.slot2")); key(SDL_SCANCODE_ESCAPE); key(SDL_SCANCODE_ESCAPE); break;
    case 19: {  /* a build without states has no save menu (D60); a packed state whose size its file could not give
                 * is refused (A8), the game untouched */
        CHECK(ui->menu == 0);
        rr_remove(L"capabilities.state.slot2");
        saves_machine->no_states = true;
        CHECK(!rrhk_saves_offered());
        saves_machine->no_states = false;
        CHECK(rrhk_saves_offered());
        static const uint8_t absurd[18] = {'R', 'R', 'Z', 'S', 1, 0, 0, 0, 0, 0, 0, 0x1f, 3, 0, 0, 0, 0, 1};
        FILE *file = rr_fopen(slot1, L"wb");
        if (file) { fwrite(absurd, 1, sizeof absurd, file); fclose(file); }
        saves_loads_before = slot_loads;
        open_saves(); key(SDL_SCANCODE_HOME); key(SDL_SCANCODE_RIGHT); key(SDL_SCANCODE_RETURN);     /* slot 1 */
        break;
    }
    case 20: CHECK(ui->menu == RRHK_MENU_SAVES && slot_loads == saves_loads_before && slot_value == 5); key(SDL_SCANCODE_F1); break;
    case 21: CHECK(ui->menu == RRHK_MENU_HELP); key(SDL_SCANCODE_ESCAPE); break;    /* F1 over the page, as over any page (D58) */
    case 22: CHECK(ui->menu == RRHK_MENU_HUB); key(SDL_SCANCODE_ESCAPE); break;
    case 23: CHECK(ui->menu == 0); rr_remove(slot1); stop = true; break;
    default: break;
    }
}

/* 1.9.0: the F2 tile before Quit restarts the game (Arthur, 19 Nov 2026): back to the game, and the machine's reset runs once, through
 * the loop's restart path (the one of the pad's Restart combination; in a session, the host's restart for every seat). */
static int resets_mark;
static void restart_tile_script(void) {
    RrhkUi *ui = rrhk_ui();
    switch (step++) {
    case 0: resets_mark = resets; hub_from_end(3); break;
    case 1: CHECK(ui->menu == RRHK_MENU_HUB && resets == resets_mark); key(SDL_SCANCODE_RETURN); break;
    case 2: break;
    case 3: CHECK(ui->menu == 0 && resets == resets_mark + 1); break;
    case 4:     /* once, not at every frame; then the Help tile (14 December 2026), just before Quit: the F1 page, as F1 opens it */
        CHECK(resets == resets_mark + 1);
        hub_from_end(2); key(SDL_SCANCODE_RETURN);
        break;
    case 5: CHECK(ui->menu == RRHK_MENU_HELP && rrhk_help_section() == 0); key(SDL_SCANCODE_DOWN); frames_mark = frames; break;
    case 6: CHECK(ui->menu == RRHK_MENU_HELP && frames == frames_mark); key(SDL_SCANCODE_ESCAPE); break;
    case 7:     /* back on the tiles, Help still chosen; the pad's B comes back as Esc does, and the page opens at its top */
        CHECK(ui->menu == RRHK_MENU_HUB && rrhk_hub_selected() == rrhk_hub_tile_of("help"));
        key(SDL_SCANCODE_RETURN);
        break;
    case 8: CHECK(ui->menu == RRHK_MENU_HELP && rrhk_help_section() == 0); button(SDL_CONTROLLER_BUTTON_B, true); break;
    case 9: break;
    case 10: button(SDL_CONTROLLER_BUTTON_B, false); CHECK(ui->menu == RRHK_MENU_HUB); key(SDL_SCANCODE_RETURN); break;
    case 11: CHECK(ui->menu == RRHK_MENU_HELP); key(SDL_SCANCODE_F2); break;       /* F2 closes it all, as from any page of the tiles */
    case 12: CHECK(ui->menu == 0); key(SDL_SCANCODE_F1); break;
    case 13: CHECK(ui->menu == RRHK_MENU_HELP); key(SDL_SCANCODE_ESCAPE); break;
    case 14: CHECK(ui->menu == 0); stop = true; break;                   /* opened by F1 in play, it goes back to the game */
    default: break;
    }
}

/* 1.9.0 (session ABI 9): the host's « Change this option? » before a key that relaunches the match. Asked here directly (the
 * loop asks it in a session only): Esc and No drop the key, Yes gives it back once to the machine; the question sits where the
 * kit's « Quit? » does and leaves the menu it was asked from as it was. */
static void relaunch_confirm_script(void) {
    RrhkUi *ui = rrhk_ui();
    const SDL_Scancode row = (SDL_Scancode)EXTRA_KEY;
    switch (step++) {
    case 0:
        machine_key = 0;
        CHECK(rrhk_relaunch_ask(row) && ui->menu == RRHK_MENU_QUIT && rrhk_relaunch_asking());
        key(SDL_SCANCODE_ESCAPE);
        break;
    case 1:
        CHECK(ui->menu == 0 && !rrhk_relaunch_asking() && machine_key == 0);       /* Esc: dropped */
        CHECK(rrhk_relaunch_ask(row));
        key(SDL_SCANCODE_RETURN);                                                   /* No is selected */
        break;
    case 2:
        CHECK(ui->menu == 0 && !rrhk_relaunch_asking() && machine_key == 0);       /* No: dropped */
        CHECK(rrhk_relaunch_ask(row));
        key(SDL_SCANCODE_RIGHT); key(SDL_SCANCODE_RETURN);                          /* Yes */
        break;
    case 3: break;
    case 4:
        CHECK(ui->menu == 0 && !rrhk_relaunch_asking() && machine_key == (int)row);  /* Yes: the key went on, once */
        machine_key = 0;
        stop = true;
        break;
    default: break;
    }
}

/* D57 (6 December 2026): on a machine with graphics options, F3 and the Options tile open the one options list, whose first part
 * holds the graphics rows (1.7.6 to 1.14: a page of their own, a tile and a place in the ring). */
/* 4 December 2026 (Arthur): a page whose Left and Right change a value (the wheel's), reached by turning the ring, opens on
 * its title: Left/Right go on turning, Down / Enter / A enter its rows, where Tab and LB/RB turn. Through the
 * whole ring of a gun machine with a wheel game and a page of DIP switches: the players' pages, the wheel, the gun page, the DIP
 * switches, the options, both ways, by the keyboard and the pad. The gun page has its tile in Controls only. */
static int ring_value;
static void ring_pointer_input(int player, RrhkPointer in) { (void)player; (void)in; }
static void ring_title_script(void) {
    RrhkUi *ui = rrhk_ui();
    switch (step++) {
    case 0:
        CHECK(rrhk_machine_page(0) == &rrhk_pointer_page && rrhk_machine_page(1) == &second_page && rrhk_wheel_offered());
        ring_value = ui->gfx[0];
        hub_order_and_lines("a pointer page and DIP switches");
        /* « Touch pad » in a gun game: no cross at first, the finger that aims has the whole screen; its own choice, not the stick's */
        rrhk_drawn_pad = true;
        CHECK(rrhk_touch_ways() == RRHK_WAYS_NONE && rrhk_option_index(RRHK_KEY_TOUCH_STICK) >= 0);
        rrhk_touch_ways_next(); CHECK(rrhk_touch_ways() == RRHK_WAYS_CROSS && ui->touch_gun == 1 && !ui->touch_stick);
        rrhk_touch_ways_next(); CHECK(rrhk_touch_ways() == RRHK_WAYS_NONE);
        rrhk_drawn_pad = RRHK_NO_WINDOW;
        hub_to("machine"); key(SDL_SCANCODE_RETURN);    /* the main page's machine tile (after Controls, Display, Options) */
        break;
    case 1:     /* the DIP switches: the gun page has no tile here */
        CHECK(ui->menu == RRHK_MENU_PAGE && rrhk_page_at == 1);
        key(SDL_SCANCODE_ESCAPE);
        for (int i = rrhk_hub_tile_of("machine"); i > 0; --i) key(SDL_SCANCODE_LEFT);
        key(SDL_SCANCODE_RETURN); key(SDL_SCANCODE_LEFT);   /* Controls, its last tile */
        break;
    case 2: CHECK(rrhk_hub_in_controls() && rrhk_hub_selected() == 5); key(SDL_SCANCODE_RETURN); break;   /* four, the wheel, the gun */
    case 3: CHECK(ui->menu == RRHK_MENU_PAGE && rrhk_page_at == 0); key(SDL_SCANCODE_LEFT); break;        /* the gun page */
    case 4: CHECK(ui->menu == RRHK_MENU_WHEEL && ui->on_title); key(SDL_SCANCODE_LEFT); break;            /* the wheel's title */
    case 5: CHECK(ui->menu == RRHK_MENU_CONTROLS && rrhk_pages_index() == 3); key(SDL_SCANCODE_RIGHT); key(SDL_SCANCODE_RIGHT); break;
    case 6: CHECK(ui->menu == RRHK_MENU_PAGE && rrhk_page_at == 0); key(SDL_SCANCODE_RIGHT); key(SDL_SCANCODE_RIGHT); break;
    /* D57: no graphics page in the ring: its rows are the options list's first part; Left/Right turn the ring there */
    case 7: CHECK(ui->menu == RRHK_MENU_OPTIONS && ui->gfx[0] == ring_value); key(SDL_SCANCODE_LEFT); break;
    case 8: CHECK(ui->menu == RRHK_MENU_PAGE && rrhk_page_at == 1); key(SDL_SCANCODE_RIGHT); key(SDL_SCANCODE_RETURN); break;
    case 9: CHECK(ui->menu == RRHK_MENU_OPTIONS && ui->gfx[0] != ring_value); button(HC_L1, true); break;   /* a row: a value; L1 turns */
    case 10: break;                                                                                     /* the pad's event arrives */
    case 11: button(HC_L1, false); CHECK(ui->menu == RRHK_MENU_PAGE && rrhk_page_at == 1); key(SDL_SCANCODE_LEFT); key(SDL_SCANCODE_LEFT); break;
    case 12: CHECK(ui->menu == RRHK_MENU_WHEEL && ui->on_title); button(SDL_CONTROLLER_BUTTON_DPAD_RIGHT, true); break;   /* the D-pad */
    case 13: break;
    case 14: button(SDL_CONTROLLER_BUTTON_DPAD_RIGHT, false); CHECK(ui->menu == RRHK_MENU_PAGE && rrhk_page_at == 0); key(SDL_SCANCODE_LEFT); break;
    case 15: CHECK(ui->menu == RRHK_MENU_WHEEL && ui->on_title); button(SDL_CONTROLLER_BUTTON_A, true); break;     /* the pad's A */
    case 16: break;
    case 17: button(SDL_CONTROLLER_BUTTON_A, false); CHECK(ui->menu == RRHK_MENU_WHEEL && !ui->on_title); button(HC_R1, true); break;
    case 18: break;
    case 19: button(HC_R1, false); CHECK(ui->menu == RRHK_MENU_PAGE && rrhk_page_at == 0); key(SDL_SCANCODE_ESCAPE); break;   /* R1 turns from a row */
    case 20: CHECK(ui->menu == RRHK_MENU_HUB && rrhk_hub_in_controls() && rrhk_hub_selected() == 5); key(SDL_SCANCODE_ESCAPE); key(SDL_SCANCODE_ESCAPE); break;
    case 21: CHECK(ui->menu == 0); stop = true; break;
    default: break;
    }
}

/* D66: the F1 page on a gun machine with a wheel game and a Coin control, then with pedals: what each section holds, that it names the
 * keys as they are bound, and every way to go through it. */
static RrhkMachine ring_machine;
static RrhkAction coin_actions[ACTIONS];
static bool always(void) { return true; }
static bool never(void) { return false; }

/* 16 December 2026: every row of the table on keys the player chooses. The look moved to K: K walks the looks, F3 does nothing more; a key
 * the kit keeps is refused, a game control's asks « move it here? »; a computer's keys stay fixed (Arthur, 16 December 2026); Restore
 * defaults gives F3 back. */
static int hot_start_filter;
static SDL_Scancode hot_key;          /* a letter no control of the game has */
static char hot_name[80];
static SDL_Scancode free_letter(void) {
    const RrhkUi *ui = rrhk_ui();
    for (int k = SDL_SCANCODE_B; k <= SDL_SCANCODE_Z; ++k) {
        bool used = false;
        for (int p = 0; p < ui->machine->table_players; ++p) for (int a = 0; a < ui->machine->action_count; ++a) used |= (int)ui->keys[p][a] == k;
        if (!used && k != SDL_SCANCODE_M && k != SDL_SCANCODE_J && k != SDL_SCANCODE_L && k != SDL_SCANCODE_N && k != SDL_SCANCODE_S && k != SDL_SCANCODE_H && k != SDL_SCANCODE_P) return (SDL_Scancode)k;
    }
    return SDL_SCANCODE_UNKNOWN;
}
/* A capture of the look's keyboard keys and its keys pressed, in one step (a hidden window's focus may come and go between two) */
static void capture_look(SDL_Scancode first, SDL_Scancode second) {
    rrhk_combo_start(RRHK_COMBO_LOOK, false);
    hold_key(SDL_SCANCODE_A, false);                       /* nothing held: armed */
    hold_key(first, true);
    if (second) hold_key(second, true);
    if (second) hold_key(second, false);
    hold_key(first, false);
}
static int hot_wait;
/* A row's keyboard entries written as a save would hold them (0: cleared). */
static void hot_keys(const wchar_t *row, int a, int b, int c) {
    const int keys[3] = {a, b, c};
    for (int i = 0; i < 3; ++i) {
        wchar_t entry[48], value[16];
        swprintf(entry, 48, L"%ls_key%d", row, i); swprintf(value, 16, L"%d", keys[i]);
        CHECK(rr_ini_set(L"Test3D.Options", entry, value, rrhk_ui()->ini_file));
    }
}
/* The F1 page's row with this text and a cap, in the machine's section (where a moved key has its own line), or in any (-1); NULL: none. */
static const char *help_cap_in(int section, const char *text) {
    static RrhkHelpRow rows[160];
    const int count = rrhk_help_list(rows, 160);
    for (int i = 0; i < count; ++i)
        if (!strcmp(rows[i].text, text) && rows[i].cap[0] && (section < 0 || rows[i].section == section)) return rows[i].cap;
    return NULL;
}
static const char *help_cap(const char *text) { return help_cap_in(RRHK_HELP_MACHINE, text); }
static const char *option_text(int key) { const int at = rrhk_option_index(key); return at < 0 ? "" : rrhk_option_text(at); }
static void hot_texts_moved(void) {
    char text[200], letter[16];
    snprintf(letter, sizeof letter, "%s", SDL_GetScancodeName(hot_key));
    /* the options rows */
    snprintf(text, sizeof text, "%s Filter: ", letter);
    CHECK(!strncmp(option_text(SDL_SCANCODE_F3), text, strlen(text)));
    CHECK(!strncmp(option_text(SDL_SCANCODE_F4), "Ctrl+D Display: ", 16));
    CHECK(!strncmp(option_text(SDL_SCANCODE_F6), "Autofire: ", 10));               /* cleared: no key at all */
    CHECK(!strncmp(option_text(SDL_SCANCODE_GRAVE), "` Max speed: ", 13));          /* not moved: as before */
    /* the F1 page: each moved row on its own line with the player's keys, the cleared one nowhere, the default ones as before */
    rrhk_ui()->menu = RRHK_MENU_HELP; rrhk_help_top();
    CHECK(help_cap("Picture") && !strcmp(help_cap("Picture"), letter));
    CHECK(help_cap("Display") && !strcmp(help_cap("Display"), "Ctrl+D"));
    CHECK(help_cap("Menu") && !strcmp(help_cap("Menu"), "Ctrl+O"));
    CHECK(help_cap("Save state") && !strcmp(help_cap("Save state"), "Ctrl+S"));
    CHECK(help_cap("Frame the picture") && !strcmp(help_cap("Frame the picture"), "Ctrl+Shift+F"));
    CHECK(!help_cap("Autofire"));
    CHECK(help_cap_in(-1, "Load state") && !strcmp(help_cap_in(-1, "Load state"), "F9"));
    rrhk_ui()->menu = 0;
    /* the F2 tiles' Display line and its Frame line, the quick save's name, the start's line and the gun's notice */
    rrhk_hub_display_title(text, sizeof text); CHECK(!strncmp(text, "Ctrl+D Display: ", 16));
    rrhk_hub_frame_note(text, sizeof text); CHECK(!strncmp(text, "Ctrl+Shift+F", 12) && !strstr(text, "F4"));
    rrhk_saves_slot_label(text, sizeof text, 0); CHECK(!strcmp(text, "Quick save (Ctrl+S)"));
    rrhk_start_keys(text, sizeof text, false); CHECK(strstr(text, "Ctrl+O: Menu") != NULL);
    {   char named[120]; CHECK(!strcmp(rrhk_gun_hint(named, sizeof named), "Ctrl+O: aim the gun with the pad")); }
}
static void hot_texts_default(void) {
    char text[200];
    CHECK(!strncmp(option_text(SDL_SCANCODE_F3), "F3 Filter: ", 11) && !strncmp(option_text(SDL_SCANCODE_F6), "F6 Autofire: ", 13));
    rrhk_hub_display_title(text, sizeof text); CHECK(!strncmp(text, "F4 Display: ", 12));
    rrhk_saves_slot_label(text, sizeof text, 0); CHECK(!strcmp(text, "Quick save (F8)"));
    rrhk_start_keys(text, sizeof text, false); CHECK(strstr(text, "F2: Menu") != NULL);
    {   char named[120]; CHECK(!strcmp(rrhk_gun_hint(named, sizeof named), "F2: aim the gun with the pad")); }
    rrhk_ui()->menu = RRHK_MENU_HELP; rrhk_help_top();
    CHECK(!help_cap("Display") && !help_cap("Save state"));      /* back in the F-key grid, on no line of their own */
    rrhk_ui()->menu = 0;
}
static bool hot_ready;
/* A capture of any row's keyboard keys, pressed in one step. */
static void capture_row(int row, SDL_Scancode a, SDL_Scancode b, SDL_Scancode c) {
    rrhk_combo_start(row, false);
    hold_key(SDL_SCANCODE_A, false);
    hold_key(a, true); if (b) hold_key(b, true); if (c) hold_key(c, true);
    if (c) hold_key(c, false); if (b) hold_key(b, false); hold_key(a, false);
}
/* A computer's own answer as its adapter gives it: « full typing » while Ctrl and Alt are held (x_keyboard_pad). */
static bool ctrl_alt_typing(void) { const SDL_Keymod mod = SDL_GetModState(); return !((mod & KMOD_CTRL) && (mod & KMOD_ALT)); }
static int review_wait;
static bool review_ready;
static int kept_shift = -1;           /* the control on Left Shift, moved away for the fourth review's steps */
/* The reviews of 16 December 2026 of D69: B2 (the Spectrum's Ctrl+Alt keys act), a computer's and an arcade board's keys fixed (Arthur),
 * M2 (a moved chord acts in a menu, its old key does not), M5 (old default keys give way), M6 (a key name with « % »), M9 (Frame's key as it
 * acts), M10 (Ctrl + a game control's key asked on a console), M11 (a control takes a hotkey's key, said), the per-row default. */
static void hotkeys_review_script(void) {
    RrhkUi *ui = rrhk_ui();
    RrhkMachine *m = (RrhkMachine *)ui->machine;
    char text[200];
    const int next_look = rr_menu_look_filter(rr_menu_look_step(rr_menu_look_at(hot_start_filter, ui->crt_style, ui->lcd_style), 1, 0, rrhk_crt_curved()));
    if (review_wait && --review_wait) return;
    if (!review_ready) { review_ready = true; review_wait = 6; return; }
    switch (step++) {
    case 0: {   /* B2: the Spectrum's way, Ctrl+Alt, its adapter saying « full typing » while they are held: its own Ctrl+Alt+S acts */
        m->kit_keys_alt = true; m->keyboard_pad = ctrl_alt_typing;
        hot_start_filter = rrhk_sound_muted();
        SDL_SetModState(KMOD_LCTRL | KMOD_LALT);
        key_with(SDL_SCANCODE_S, KMOD_LCTRL | KMOD_LALT); review_wait = 2;
        break;
    }
    case 1:
        CHECK(rrhk_sound_muted() != (bool)hot_start_filter);
        key_with(SDL_SCANCODE_S, KMOD_LCTRL | KMOD_LALT); review_wait = 2;     /* back */
        break;
    case 2:
        CHECK(rrhk_sound_muted() == (bool)hot_start_filter);
        SDL_SetModState(KMOD_NONE);
        /* Arthur, 16 December 2026: a computer's hotkeys keep their keys. A save's Picture on Ctrl+J is not read; the row is fixed (no capture,
         * no default to give back), named as it acts; Quit stays the player's */
        hot_keys(L"look", SDL_SCANCODE_LCTRL, SDL_SCANCODE_J, 0); rrhk_options_reload(m->ini_section);
        CHECK(!rrhk_hotkey_moved(RRHK_COMBO_LOOK) && rrhk_combo_fixed(RRHK_COMBO_LOOK, false) && !rrhk_combo_fixed(RRHK_COMBO_LOOK, true));
        CHECK(!rrhk_combo_fixed(0 /* Quit */, false) && !rrhk_combo_fixed(RRHK_COMBO_SHOT, false));
        rrhk_combo_start(RRHK_COMBO_LOOK, false);
        CHECK(!rrhk_combo_busy() && !strcmp(ui->status, "Fixed key"));
        rrhk_combo_default(RRHK_COMBO_LOOK, false);
        CHECK(ini(L"Test3D.Options", L"look_key1") == SDL_SCANCODE_J);           /* nothing written */
        key(SDL_SCANCODE_LSHIFT); review_wait = 2;                               /* an event without Ctrl+Alt: not « full typing » */
        break;
    case 3:     /* named as they act there (third review M3: Ctrl+Alt+T and R, never Tab nor Backspace) */
        rrhk_combo_value(text, sizeof text, RRHK_COMBO_FAST, false); CHECK(!strcmp(text, "Ctrl+Alt+T"));
        rrhk_combo_value(text, sizeof text, RRHK_COMBO_REWIND, false); CHECK(!strcmp(text, "Ctrl+Alt+R"));
        rrhk_combo_value(text, sizeof text, RRHK_COMBO_MAX, false); CHECK(!strcmp(text, "Ctrl+Alt+`"));
        rrhk_combo_value(text, sizeof text, RRHK_COMBO_FRAME, false); CHECK(!strcmp(text, "Ctrl+Alt+C"));
        m->kit_keys_alt = false; m->keyboard_pad = never;                        /* another computer, its whole keyboard the game's */
        key(SDL_SCANCODE_LSHIFT); review_wait = 2;
        break;
    case 4:
        rrhk_combo_value(text, sizeof text, RRHK_COMBO_FAST, false); CHECK(!strcmp(text, "-"));   /* the kit's chords do nothing then */
        m->keyboard_pad = always;                                                /* its controls on the keys: Ctrl alone */
        key(SDL_SCANCODE_LSHIFT); review_wait = 2;
        break;
    case 5: {
        const bool guest = rrhk_fkeys_guest();
        rrhk_combo_value(text, sizeof text, RRHK_COMBO_FAST, false); CHECK(!strcmp(text, "Ctrl+Tab"));
        rrhk_combo_value(text, sizeof text, RRHK_COMBO_SAVE, false); CHECK(!strcmp(text, guest ? "Ctrl+F8" : "F8"));
        rrhk_combo_value(text, sizeof text, RRHK_COMBO_BACK, false); CHECK(!strcmp(text, guest ? "Ctrl+Shift+F3" : "Shift+F3"));
        m->keyboard_pad = NULL; m->arcade = true;                               /* an arcade board: the same, its keys plain */
        key(SDL_SCANCODE_LSHIFT); review_wait = 2;
        break;
    }
    case 6:
        CHECK(rrhk_combo_fixed(RRHK_COMBO_LOOK, false) && !rrhk_hotkey_moved(RRHK_COMBO_LOOK));
        rrhk_combo_value(text, sizeof text, RRHK_COMBO_FAST, false); CHECK(!strcmp(text, "Tab"));
        rrhk_combo_value(text, sizeof text, RRHK_COMBO_FRAME, false); CHECK(!strcmp(text, "Ctrl+F4"));
        m->arcade = false; rrhk_options_reload(m->ini_section);                  /* a console reads the save */
        CHECK(rrhk_hotkey_moved(RRHK_COMBO_LOOK) && !rrhk_combo_fixed(RRHK_COMBO_LOOK, false));
        key(SDL_SCANCODE_LSHIFT); review_wait = 2;
        break;
    case 7:
        rrhk_combo_restore(false);
        CHECK(!rrhk_hotkey_moved(RRHK_COMBO_LOOK));
        capture_row(RRHK_COMBO_BACK, SDL_SCANCODE_LCTRL, SDL_SCANCODE_L, 0); review_wait = 4;                   /* Previous look moved */
        break;
    case 8:
        CHECK(ini(L"Test3D.Options", L"look_back_key0") == SDL_SCANCODE_LCTRL && ini(L"Test3D.Options", L"look_back_key1") == SDL_SCANCODE_L);
        hot_start_filter = ui->filter;
        key_with(SDL_SCANCODE_F3, KMOD_LSHIFT); review_wait = 2;               /* M5: its old Shift+F3 is nobody's (not the next look) */
        break;
    case 9:
        CHECK(ui->filter == hot_start_filter);
        rrhk_combo_clear(RRHK_COMBO_FRAME, false);
        hot_start_filter = ui->fullscreen;
        key_with(SDL_SCANCODE_F4, KMOD_LCTRL); review_wait = 2;                /* M5: Frame cleared, Ctrl+F4 is no display mode either */
        break;
    case 10:
        CHECK(ui->fullscreen == hot_start_filter);
        ui->menu = RRHK_MENU_PAUSE;                                              /* M2: in a menu, the moved chord acts, the old key does not */
        hot_start_filter = ui->filter;
        capture_row(RRHK_COMBO_LOOK, SDL_SCANCODE_LCTRL, SDL_SCANCODE_N, 0); review_wait = 4;
        break;
    case 11:
        CHECK(ini(L"Test3D.Options", L"look_key1") == SDL_SCANCODE_N);
        ui->menu = RRHK_MENU_PAUSE;
        key(SDL_SCANCODE_F3); review_wait = 2;
        break;
    case 12:
        CHECK(ui->filter == hot_start_filter);
        ui->menu = RRHK_MENU_PAUSE;
        key_with(SDL_SCANCODE_N, KMOD_LCTRL); review_wait = 2;
        break;
    case 13:
        CHECK(ui->filter == next_look);
        ui->menu = 0;
        /* M10: on a console, Ctrl + a game control's key is asked */
        capture_row(RRHK_COMBO_FIRE, SDL_SCANCODE_LCTRL, ui->keys[0][0], 0); review_wait = 4;
        break;
    case 14: {
        char want[120];
        snprintf(want, sizeof want, "%s uses it: move it here?", ui->machine->actions[0].name);
        CHECK(rrhk_combo_moving() && !strcmp(ui->status, want));
        key(SDL_SCANCODE_ESCAPE); review_wait = 2;
        break;
    }
    case 15:
        /* M6: a key whose name holds « % »: written as it is, never read as a format */
        hot_key = free_letter();
        CHECK(!rrhk_combo_moving());
        capture_row(RRHK_COMBO_MODE, SDL_SCANCODE_LCTRL, SDL_SCANCODE_KP_PERCENT, 0); review_wait = 4;
        break;
    case 16:
        CHECK(ini(L"Test3D.Options", L"display_key1") == SDL_SCANCODE_KP_PERCENT);
        rrhk_hub_display_title(text, sizeof text);
        snprintf(hot_name, sizeof hot_name, "Ctrl+%s Display: ", rr_tr(rr_keyboard_name(SDL_SCANCODE_KP_PERCENT)));
        CHECK(!strncmp(text, hot_name, strlen(hot_name)) && strstr(text, rrhk_display_name(ui->fullscreen)));
        CHECK(!strncmp(option_text(SDL_SCANCODE_F4), hot_name, strlen(hot_name)));
        /* M11: a control captured on a row's key alone takes it, and says from which */
        CHECK(rrhk_hotkey_give(SDL_SCANCODE_KP_PERCENT) < 0);                    /* not alone: nothing */
        capture_row(RRHK_COMBO_FIRE, hot_key, 0, 0); review_wait = 4;
        break;
    case 17:
        CHECK(ini(L"Test3D.Options", L"autofire_key0") == hot_key);
        CHECK(rrhk_hotkey_give(hot_key) == RRHK_COMBO_FIRE && ini(L"Test3D.Options", L"autofire_key0") == 0);
        CHECK(!strcmp(ui->status, "Moved from Autofire"));
        /* M9: Frame's default is the key that acts: a computer with F keys of its own whose F keys the player gave back to Retro-Recomp
         * frames with Ctrl+F4, and its row says so */
        CHECK(ini(L"Test3D.Options", L"frame_key0") == 0);       /* cleared at step 8 */
        rrhk_combo_restore(false);
        CHECK(ini(L"Test3D.Options", L"frame_key0") == -1000);   /* N4: Restore leaves Frame's default to the host, no entry */
        m->machine_fkeys = 10; m->keyboard_pad = always;
        rrhk_options_reload(m->ini_section);
        key(SDL_SCANCODE_LSHIFT); review_wait = 2;                               /* any event: the default is looked at again */
        break;
    case 18: {
        const bool guest = rrhk_fkeys_guest();
        CHECK(rrhk_frame_key(SDL_SCANCODE_F4, guest ? KMOD_LCTRL | KMOD_LSHIFT : KMOD_LCTRL));
        CHECK(!strcmp(rrhk_frame_key_name(), guest ? "Ctrl+Shift+F4" : "Ctrl+F4") && !rrhk_hotkey_moved(RRHK_COMBO_FRAME));
        rrhk_combo_value(text, sizeof text, RRHK_COMBO_FRAME, false);
        CHECK(!strcmp(text, rrhk_frame_key_name()));                            /* the computer's fixed row says it */
        m->machine_fkeys = 0; m->keyboard_pad = NULL;
        rrhk_options_reload(m->ini_section);
        key(SDL_SCANCODE_LSHIFT); review_wait = 2;
        break;
    }
    case 19:
        /* Arthur, 16 December 2026: one row back to its own default, from the keyboard page: Picture moved, Home on its row */
        CHECK(ui->menu == 0);
        capture_row(RRHK_COMBO_LOOK, hot_key, 0, 0); review_wait = 4;
        break;
    case 20:
        CHECK(ini(L"Test3D.Options", L"look_key0") == hot_key);
        to_controls(); key(SDL_SCANCODE_RETURN); key(SDL_SCANCODE_RETURN); review_wait = 3;      /* player 1's keyboard page */
        break;
    case 21:
        CHECK(ui->menu == RRHK_MENU_CONTROLS && !ui->gamepad_page && ui->player == 0);
        ui->row = rrhk_pad_rows_here() + ui->machine->action_count + RRHK_COMBO_ROWS + (rrhk_rewind_offered() ? 1 : 0);   /* Picture's row */
        CHECK(rrhk_combo_row_selected() && rrhk_combo_at(rrhk_action_row() - ui->machine->action_count) == RRHK_COMBO_LOOK);
        key(SDL_SCANCODE_HOME); review_wait = 2;
        break;
    case 22:
        CHECK(ini(L"Test3D.Options", L"look_key0") == SDL_SCANCODE_F3 && !rrhk_hotkey_moved(RRHK_COMBO_LOOK));
        CHECK(!rrhk_hotkey_moved(RRHK_COMBO_FIRE) || ini(L"Test3D.Options", L"autofire_key0") == 0);   /* the others as they were */
        /* on those keys already: asked, as a capture is */
        capture_row(RRHK_COMBO_BACK, SDL_SCANCODE_F3, 0, 0); review_wait = 4;                    /* « Picture uses it » */
        break;
    case 23:
        CHECK(rrhk_combo_moving());
        key(SDL_SCANCODE_RETURN); review_wait = 2;                                                 /* moved: Previous look on F3 */
        break;
    case 24:
        CHECK(ini(L"Test3D.Options", L"look_back_key0") == SDL_SCANCODE_F3 && ini(L"Test3D.Options", L"look_key0") == 0);
        key(SDL_SCANCODE_HOME); review_wait = 2;                                                   /* Picture's own default: F3, Previous look's */
        break;
    case 25:
        CHECK(rrhk_combo_moving() && !strcmp(ui->status, "Previous look uses it: move it here?"));
        key(SDL_SCANCODE_ESCAPE); review_wait = 2;
        break;
    case 26:
        CHECK(!rrhk_combo_moving() && ini(L"Test3D.Options", L"look_key0") == 0);
        /* the pad's Y does the same on a combination's row; Frame's entries go, its default being the host's */
        ui->row = rrhk_pad_rows_here() + ui->machine->action_count + RRHK_COMBO_ROWS + (rrhk_rewind_offered() ? 1 : 0) + 1;   /* Previous look's row */
        CHECK(rrhk_combo_at(rrhk_action_row() - ui->machine->action_count) == RRHK_COMBO_BACK);
        button(SDL_CONTROLLER_BUTTON_Y, true); review_wait = 2;
        break;
    case 27:
        button(SDL_CONTROLLER_BUTTON_Y, false);
        CHECK(!stick || (ini(L"Test3D.Options", L"look_back_key0") == SDL_SCANCODE_LSHIFT && ini(L"Test3D.Options", L"look_back_key1") == SDL_SCANCODE_F3));
        hot_keys(L"frame", SDL_SCANCODE_LCTRL, SDL_SCANCODE_J, 0); rrhk_options_reload(m->ini_section);
        CHECK(rrhk_hotkey_moved(RRHK_COMBO_FRAME));
        rrhk_combo_default(RRHK_COMBO_FRAME, false);
        CHECK(ini(L"Test3D.Options", L"frame_key0") == -1000 && !rrhk_hotkey_moved(RRHK_COMBO_FRAME));
        key(SDL_SCANCODE_ESCAPE); key(SDL_SCANCODE_ESCAPE); review_wait = 3;
        break;
    case 28:
        /* third review B1: a moved Frame or Max speed is its row alone. Frame on Ctrl+F3 frames, the look stays; Max speed on Ctrl+F9
         * toggles, nothing loads */
        ui->menu = 0;
        capture_row(RRHK_COMBO_FRAME, SDL_SCANCODE_LCTRL, SDL_SCANCODE_F3, 0); review_wait = 4;
        break;
    case 29:
        CHECK(ini(L"Test3D.Options", L"frame_key1") == SDL_SCANCODE_F3);
        hot_start_filter = ui->filter;
        key_with(SDL_SCANCODE_F3, KMOD_LCTRL); review_wait = 2;
        break;
    case 30:
        CHECK(ui->filter == hot_start_filter && rrhk_fit_said() != NULL);       /* it framed (its notice: « Framed », or why not) */
        ui->menu = 0;                                                             /* Frame's bar, if it opened one */
        review_wait = 2;
        break;
    case 31:
        capture_row(RRHK_COMBO_MAX, SDL_SCANCODE_LCTRL, SDL_SCANCODE_F9, 0); review_wait = 4;
        break;
    case 32:
        CHECK(ini(L"Test3D.Options", L"max_speed_key1") == SDL_SCANCODE_F9 || ini(L"Test3D.Options", L"max_speed_key0") == SDL_SCANCODE_F9);
        hot_start_filter = ui->max_speed;
        key_with(SDL_SCANCODE_F9, KMOD_LCTRL); review_wait = 2;
        break;
    case 33:
        CHECK((ui->max_speed != 0) != (hot_start_filter != 0));
        key_with(SDL_SCANCODE_F9, KMOD_LCTRL); review_wait = 2;                  /* back */
        break;
    case 34:
        CHECK((ui->max_speed != 0) == (hot_start_filter != 0));
        /* third review M1: one press, one action: Quit on Ctrl + a letter, Picture on Ctrl+Alt + it; the longer one alone acts */
        capture_row(0 /* Quit */, SDL_SCANCODE_LCTRL, hot_key, 0); review_wait = 4;
        break;
    case 35:
        CHECK(ini(L"Test3D.Options", L"quit_key1") == hot_key || ini(L"Test3D.Options", L"quit_key0") == hot_key);
        capture_row(RRHK_COMBO_LOOK, SDL_SCANCODE_LCTRL, SDL_SCANCODE_LALT, hot_key); review_wait = 4;
        break;
    case 36:
        CHECK(ini(L"Test3D.Options", L"look_key2") == hot_key);
        hot_start_filter = ui->filter;
        hold_key(SDL_SCANCODE_LCTRL, true); hold_key(SDL_SCANCODE_LALT, true);       /* held, as game_options reads them */
        key_with(hot_key, KMOD_LCTRL | KMOD_LALT); review_wait = 3;
        break;
    case 37:
        hold_key(SDL_SCANCODE_LALT, false); hold_key(SDL_SCANCODE_LCTRL, false);
        CHECK(ui->menu != RRHK_MENU_QUIT);
        CHECK(ui->filter == rr_menu_look_filter(rr_menu_look_step(rr_menu_look_at(hot_start_filter, ui->crt_style, ui->lcd_style), 1, 0, rrhk_crt_curved())));
        if (ui->menu) key(SDL_SCANCODE_ESCAPE);
        rrhk_combo_clear(0, false); review_wait = 2;
        break;
    case 38: {
        /* fourth review: the third's steps that had none. Fast forward on Shift+F8 holds and saves nothing (Select, on Left Shift here,
         * moved away for these steps) */
        for (int a = 0; a < ui->machine->action_count; ++a) if (ui->keys[0][a] == SDL_SCANCODE_LSHIFT) { kept_shift = a; ui->keys[0][a] = SDL_SCANCODE_KP_8; }
        capture_row(RRHK_COMBO_FAST, SDL_SCANCODE_LSHIFT, SDL_SCANCODE_F8, 0); review_wait = 4;
        break;
    }
    case 39:
        CHECK(ini(L"Test3D.Options", L"fast_forward_key1") == SDL_SCANCODE_F8);
        hot_start_filter = quick_saves;
        key_with(SDL_SCANCODE_F8, KMOD_LSHIFT); review_wait = 6;
        break;
    case 40:
        CHECK(quick_saves == hot_start_filter);
        /* Max speed on Ctrl+M toggles, and mutes nothing */
        capture_row(RRHK_COMBO_MAX, SDL_SCANCODE_LCTRL, SDL_SCANCODE_M, 0); review_wait = 4;
        break;
    case 41:
        CHECK(ini(L"Test3D.Options", L"max_speed_key1") == SDL_SCANCODE_M);
        hot_start_filter = (ui->max_speed != 0) | (rrhk_sound_muted() ? 2 : 0);
        key_with(SDL_SCANCODE_M, KMOD_LCTRL); review_wait = 2;
        break;
    case 42:
        CHECK((ui->max_speed != 0) != ((hot_start_filter & 1) != 0) && rrhk_sound_muted() == ((hot_start_filter & 2) != 0));
        key_with(SDL_SCANCODE_M, KMOD_LCTRL); review_wait = 2;                    /* back */
        break;
    case 43:
        /* Screenshot on Ctrl+F6 (Autofire's F6 at its default, held with Ctrl): the press is Screenshot's alone, Autofire stays */
        capture_row(RRHK_COMBO_SHOT, SDL_SCANCODE_LCTRL, SDL_SCANCODE_F6, 0); review_wait = 4;
        break;
    case 44:
        CHECK(ini(L"Test3D.Options", L"screenshot_key1") == SDL_SCANCODE_F6);
        hot_start_filter = ui->autofire;
        key_with(SDL_SCANCODE_F6, KMOD_LCTRL); review_wait = 2;
        break;
    case 45:
        CHECK((ui->autofire != 0) == (hot_start_filter != 0));
        if (kept_shift >= 0) ui->keys[0][kept_shift] = SDL_SCANCODE_LSHIFT;
        review_wait = 2;
        break;
    case 46:
        CHECK(!rrhk_hotkey_moved(RRHK_COMBO_FRAME) || ini(L"Test3D.Options", L"frame_key1") == SDL_SCANCODE_F3);
        rrhk_combo_restore(false);
        CHECK(rrhk_frame_key(SDL_SCANCODE_F4, KMOD_LCTRL) && !rrhk_hotkey_moved(RRHK_COMBO_FRAME));
        ui->menu = 0;                                      /* the frames run again: the run sees `stop` (a menu holds them) */
        rrhk_combo_restore(false);                         /* the scripts after this one find the keys as a first start gives them */
        for (int row = 0; row < RRHK_COMBO_ALL; ++row) CHECK(!rrhk_hotkey_moved(row));
        stop = true;
        break;
    default: break;
    }
}
static void hotkeys_script(void) {
    RrhkUi *ui = rrhk_ui();
    RrhkMachine *m = (RrhkMachine *)ui->machine;
    char value[80];
    const int look_after = rr_menu_look_filter(rr_menu_look_step(rr_menu_look_at(hot_start_filter, ui->crt_style, ui->lcd_style), 1, 0, rrhk_crt_curved()));
    if (hot_wait && --hot_wait) return;                    /* a few frames for what was pushed */
    if (!hot_ready) { hot_ready = true; hot_wait = 6; return; }     /* the window's first events (its focus) come first */
    switch (step++) {
    case 0:
        hot_key = free_letter();
        CHECK(hot_key != SDL_SCANCODE_UNKNOWN && ui->menu == 0 && !rrhk_hotkey_moved(RRHK_COMBO_LOOK));
        hot_start_filter = ui->filter;
        capture_look(hot_key, 0); hot_wait = 4;
        break;
    case 1:
        CHECK(!rrhk_combo_busy() && ini(L"Test3D.Options", L"look_key0") == hot_key);
        rrhk_combo_value(value, sizeof value, RRHK_COMBO_LOOK, false);
        CHECK(!strcmp(value, SDL_GetScancodeName(hot_key)) && rrhk_hotkey_moved(RRHK_COMBO_LOOK));
        key(hot_key); hot_wait = 2;
        break;
    case 2: CHECK(ui->filter == look_after); hot_start_filter = ui->filter; key(SDL_SCANCODE_F3); hot_wait = 2; break;   /* the key is the look's */
    case 3: CHECK(ui->filter == hot_start_filter); capture_look(SDL_SCANCODE_F1, 0); hot_wait = 4; break;             /* F3 is nobody's now */
    case 4:
        CHECK(!rrhk_combo_busy() && !strcmp(ui->status, "Reserved key or config unavailable") && ini(L"Test3D.Options", L"look_key0") == hot_key);
        CHECK(ui->keys[0][0] != SDL_SCANCODE_UNKNOWN);
        capture_look(ui->keys[0][0], 0); hot_wait = 4;     /* the game's first control */
        break;
    case 5: {
        char want[120];
        snprintf(want, sizeof want, "%s uses it: move it here?", ui->machine->actions[0].name);
        CHECK(rrhk_combo_moving() && !strcmp(ui->status, want));
        key(SDL_SCANCODE_ESCAPE); hot_wait = 2;            /* kept as it was */
        break;
    }
    case 6:
        CHECK(!rrhk_combo_moving() && ini(L"Test3D.Options", L"look_key0") == hot_key && ui->keys[0][0] != SDL_SCANCODE_UNKNOWN);
        m->keyboard_pad = always;                          /* a computer, its controls on the keys: its hotkeys' keys are fixed */
        key(SDL_SCANCODE_LSHIFT); hot_wait = 2;
        break;
    case 7:
        CHECK(!rrhk_hotkey_moved(RRHK_COMBO_LOOK) && rrhk_combo_fixed(RRHK_COMBO_LOOK, false));
        capture_look(SDL_SCANCODE_LCTRL, SDL_SCANCODE_J); hot_wait = 4;
        break;
    case 8:
        CHECK(!rrhk_combo_busy() && ini(L"Test3D.Options", L"look_key0") == hot_key);   /* no capture, nothing written */
        m->keyboard_pad = NULL; rrhk_options_reload(ui->machine->ini_section);
        CHECK(rrhk_hotkey_moved(RRHK_COMBO_LOOK));
        hot_start_filter = ui->filter;
        key(hot_key); hot_wait = 2;
        break;
    case 9:
        CHECK(ui->filter == look_after);
        rrhk_combo_restore(false);                         /* Restore defaults on player 1's keyboard page */
        CHECK(ini(L"Test3D.Options", L"look_key0") == SDL_SCANCODE_F3 && !rrhk_hotkey_moved(RRHK_COMBO_LOOK));
        CHECK(ini(L"Test3D.Options", L"look_back_key0") == SDL_SCANCODE_LSHIFT && ini(L"Test3D.Options", L"look_back_key1") == SDL_SCANCODE_F3);
        hot_start_filter = ui->filter;
        key(SDL_SCANCODE_F3); hot_wait = 2;
        break;
    case 10:
        CHECK(ui->filter == look_after);
        /* every text that names a hotkey's key names the player's (16 December 2026): five rows moved, Autofire cleared */
        hot_keys(L"look", hot_key, 0, 0); hot_keys(L"display", SDL_SCANCODE_LCTRL, SDL_SCANCODE_D, 0);
        hot_keys(L"options", SDL_SCANCODE_LCTRL, SDL_SCANCODE_O, 0); hot_keys(L"quick_save", SDL_SCANCODE_LCTRL, SDL_SCANCODE_S, 0);
        hot_keys(L"frame", SDL_SCANCODE_LCTRL, SDL_SCANCODE_LSHIFT, SDL_SCANCODE_F); hot_keys(L"autofire", 0, 0, 0);
        rrhk_options_reload(ui->machine->ini_section);
        hot_texts_moved();
        hot_keys(L"options", 0, 0, 0);                    /* the menu's keys cleared: the texts go without them */
        rrhk_options_reload(ui->machine->ini_section);
        {   char line[200], named[120];
            rrhk_start_keys(line, sizeof line, false);
            CHECK(!strstr(line, "Menu") && !strcmp(rrhk_gun_hint(named, sizeof named), "aim the gun with the pad"));
        }
        rrhk_combo_restore(false);                         /* and back: every text as before */
        hot_texts_default();
        stop = true;
        break;
    default: break;
    }
}
static void help_at(int *height, int *first, int *room) { rrhk_help_layout(height, first, room); }
static void help_page_script(void) {
    RrhkUi *ui = rrhk_ui();
    int height, first, room;
    switch (step++) {
    case 0: ui->filter = 0; key(SDL_SCANCODE_F1); break;
    case 1: {
        CHECK(ui->menu == RRHK_MENU_HELP && rrhk_help_section() == 0);
        /* F1 to F12, always the twelve; a key with a state says it, one that does nothing here has no text */
        static RrhkHelpRow rows[160];
        int keys = 0;
        const int count = rrhk_help_list(rows, 160);
        for (int i = 0; i < count; ++i) keys += rows[i].section == 0 && rows[i].key >= SDL_SCANCODE_F1 && rows[i].key <= SDL_SCANCODE_F12 && !(rows[i].how & RRHK_HELP_SHIFT);
        CHECK(keys == 12);
        CHECK(help_row(0, "F1", "Help") && help_row(0, "F2", "Menu") && help_row(0, "F6", "Autofire: OFF") && help_row(0, "Shift+F1", "Restart"));
        CHECK(help_row(0, "F5", NULL) && !help_row(0, "F5", NULL)->text[0] && help_row(0, "F11", NULL) && !help_row(0, "F11", NULL)->text[0]);
        /* the machine, the gamepad as it is bound, the game's own lines */
        CHECK(help_row(RRHK_HELP_MACHINE, "Alt+Enter", "Fullscreen") && help_row(RRHK_HELP_MACHINE, "Escape", "Close / Quit"));
        CHECK(help_row(RRHK_HELP_PAD, NULL, "Quit (hold)") && help_row(RRHK_HELP_PAD, "Guide", "Menu"));
        CHECK(help_row(RRHK_HELP_GAME, NULL, "Gun active: player 1 (") && help_row(RRHK_HELP_GAME, NULL, "Wheel game: the gamepad's stick"));
        CHECK(help_row(RRHK_HELP_GAME, "Left Shift", "Coin") && help_row(RRHK_HELP_GAME, NULL, "Sound CPU: native code"));
        ring_machine.pedals = true;
        rrhk_menu_draw(SDL_GetRenderer(rrhk_window()));
        CHECK(help_row(RRHK_HELP_GAME, NULL, "Wheel game: the gamepad's stick and triggers"));
        ring_machine.pedals = false;
        /* where the machine's coins count nothing (the Neo Geo as an AES), no Coin row */
        ring_machine.coin_slot = never;
        rrhk_menu_draw(SDL_GetRenderer(rrhk_window()));
        CHECK(!help_row(RRHK_HELP_GAME, NULL, "Coin"));
        ring_machine.coin_slot = NULL;
        /* a key the player moved is the one named */
        {   const SDL_Scancode was = ui->keys[0][A_SELECT];
            ui->keys[0][A_SELECT] = SDL_SCANCODE_KP_8;
            rrhk_menu_draw(SDL_GetRenderer(rrhk_window()));
            CHECK(help_row(RRHK_HELP_GAME, "Keypad 8", "Coin"));
            rr_language_set(1);
            rrhk_menu_draw(SDL_GetRenderer(rrhk_window()));
            CHECK(help_row(RRHK_HELP_GAME, "Pave 8", NULL) && help_row(0, "Maj+F1", "Redemarrer"));
            rr_language_set(0);
            ui->keys[0][A_SELECT] = was; }
        /* a kit's key a control of the game took is the control's; a keyboard combination the player set is named; R2 that the game has is not the pace's */
        {   const SDL_Scancode was = ui->keys[0][A_SELECT];
            CHECK(help_row(0, "M", "Sound") && help_row(0, "Tab", "Fast forward"));
            ui->keys[0][A_SELECT] = SDL_SCANCODE_M;
            rrhk_menu_draw(SDL_GetRenderer(rrhk_window()));
            CHECK(!help_row(0, "M", NULL) && help_row(RRHK_HELP_GAME, "M", "Coin") && help_row(0, "Tab", "Fast forward"));
            ui->keys[0][A_SELECT] = was; }
        /* a computer: its keys of the kit under Ctrl while the game's controls are on the keyboard, not with the whole keyboard its own; Ctrl
         * and Alt held, when its adapter answers no, change nothing */
        {   int height, first, room;
            ring_machine.keyboard_pad = always;
            ui->buttons[0][A_L2] = SDL_CONTROLLER_BUTTON_PADDLE2; ui->buttons[0][A_R2] = SDL_CONTROLLER_BUTTON_PADDLE3;      /* the triggers are the pace's: no control has them */
            rrhk_menu_draw(SDL_GetRenderer(rrhk_window()));
            CHECK(help_row(0, "Ctrl+M", "Sound") && help_row(0, "Ctrl+Tab", "Fast forward") && help_row(RRHK_HELP_PAD, "R2", NULL));
            rrhk_help_scroll(4);
            rrhk_menu_draw(SDL_GetRenderer(rrhk_window()));
            help_at(&height, &first, &room);
            CHECK(first > 0);
            ring_machine.keyboard_pad = never; SDL_SetModState(KMOD_LCTRL | KMOD_LALT);
            rrhk_menu_draw(SDL_GetRenderer(rrhk_window()));
            help_at(&height, &first, &room);
            CHECK(first > 0 && help_row(0, "Ctrl+M", "Sound"));
            SDL_SetModState(KMOD_NONE);
            rrhk_menu_draw(SDL_GetRenderer(rrhk_window()));
            CHECK(!help_row(0, "Ctrl+M", NULL) && !help_row(0, "Ctrl+Tab", NULL) && !help_row(0, "Ctrl+`", NULL) && !help_row(RRHK_HELP_PAD, "R2", NULL));
            CHECK(help_row(0, "Ctrl+Shift+F1", "Restart") || help_row(0, "Shift+F1", "Restart"));
            ring_machine.keyboard_pad = NULL; }
        /* a machine without a row of its own, and no hook at all: the kit's page */
        ring_machine.help_rows = NULL;
        rrhk_menu_draw(SDL_GetRenderer(rrhk_window()));
        CHECK(help_row(0, "F1", "Help") && !help_row(RRHK_HELP_GAME, NULL, "Sound CPU: native code"));
        ring_machine.help_rows = help_rows;
        {   /* the options list's key caps: one size, RRHK_HELP_CAP_MAX + 1, the longest (« Ctrl+Umschalt+F1 », 16) a cap, a longer key plain text */
            char cap[RRHK_HELP_CAP_MAX + 1];
            CHECK(!strcmp(rrhk_row_key("Ctrl+F3 Filter: Sharp pixels", cap), "Filter: Sharp pixels") && !strcmp(cap, "Ctrl+F3"));
            CHECK(!strcmp(rrhk_row_key("Ctrl+Umschalt+F1 Neustart", cap), "Neustart") && !strcmp(cap, "Ctrl+Umschalt+F1"));
            CHECK(!strcmp(rrhk_row_key("Ctrl+Umschalt+F12 Neustart", cap), "Ctrl+Umschalt+F12 Neustart") && !cap[0]);
            CHECK(!strcmp(rrhk_row_key("M Sound: ON", cap), "Sound: ON") && !strcmp(cap, "M"));
            CHECK(!strcmp(rrhk_row_key("F1-F12 keys: Retro-Recomp", cap), "F1-F12 keys: Retro-Recomp") && !cap[0]);
        }
        help_extra = 14;       /* a machine's section longer than a screen */
        break; }
    case 3: want_help_bands = true; break;
    case 5:
        help_at(&height, &first, &room);
        CHECK(height > room && first == 0);      /* opened at its top: nothing below the panel, the « below » line, the bar at its top */
        CHECK(!want_help_bands && band_below == 0 && band_up == 0 && band_down > 0);
        /* D67: no jump to a section; the tabs light up as the page scrolls, in order */
        for (int k = 0; k < 200 && rrhk_help_section() < RRHK_HELP_MACHINE; ++k) rrhk_help_scroll(1);
        break;
    case 6: CHECK(rrhk_help_section() == RRHK_HELP_MACHINE); for (int k = 0; k < 200 && rrhk_help_section() < RRHK_HELP_PAD; ++k) rrhk_help_scroll(1); break;
    case 7: CHECK(rrhk_help_section() == RRHK_HELP_PAD); for (int k = 0; k < 200 && rrhk_help_section() < RRHK_HELP_GAME; ++k) rrhk_help_scroll(1); break;
    case 8: CHECK(ui->menu == RRHK_MENU_HELP && rrhk_help_section() == RRHK_HELP_GAME); key(SDL_SCANCODE_RIGHT); break;        /* Right turns the ring */
    case 9: CHECK(ui->menu == RRHK_MENU_CONTROLS && rrhk_pages_index() == 0); key(SDL_SCANCODE_LEFT); break;       /* and Left comes back, at the top */
    case 10: help_at(&height, &first, &room); CHECK(first == 0 && rrhk_help_section() == 0); key(SDL_SCANCODE_PAGEDOWN); break;
    case 11: help_at(&height, &first, &room); CHECK(first > room / 2 && first <= room); key(SDL_SCANCODE_PAGEUP); break;
    case 12: help_at(&height, &first, &room); CHECK(first == 0); button(SDL_CONTROLLER_BUTTON_DPAD_DOWN, true); break;        /* the pad the same */
    case 13: break;
    case 14: button(SDL_CONTROLLER_BUTTON_DPAD_DOWN, false); help_at(&height, &first, &room); CHECK(first > 0); button(SDL_CONTROLLER_BUTTON_DPAD_RIGHT, true); break;
    case 15: break;
    case 16: button(SDL_CONTROLLER_BUTTON_DPAD_RIGHT, false); CHECK(ui->menu == RRHK_MENU_CONTROLS); button(SDL_CONTROLLER_BUTTON_DPAD_LEFT, true); break;   /* the D-pad too */
    case 17: {
        SDL_Event wheel;
        button(SDL_CONTROLLER_BUTTON_DPAD_LEFT, false); CHECK(ui->menu == RRHK_MENU_HELP);
        key(SDL_SCANCODE_HOME);
        memset(&wheel, 0, sizeof wheel); wheel.type = SDL_MOUSEWHEEL; wheel.wheel.y = -1; SDL_PushEvent(&wheel);
        break; }
    case 18: help_at(&height, &first, &room); CHECK(first > 0); for (int k = 0; k < 90; ++k) key(SDL_SCANCODE_DOWN); break;       /* to its end, and past it */
    case 19:
        help_at(&height, &first, &room);
        CHECK(ui->menu == RRHK_MENU_HELP && first > 0 && height - first <= room && height - first > room - 3 * RR_MENU_LINE);
        help_end = first;
        want_help_bands = true;
        break;
    case 21:
        CHECK(!want_help_bands && band_below == 0 && band_up > 0 && band_down == 0);
        key(SDL_SCANCODE_UP);
        break;
    case 22:
        help_at(&height, &first, &room);
        CHECK(first < help_end && first >= help_end - 2 * RR_MENU_LINE);     /* a line back */
        key(SDL_SCANCODE_ESCAPE); key(SDL_SCANCODE_F1);       /* opened again: from its top */
        break;
    case 24: help_at(&height, &first, &room); CHECK(ui->menu == RRHK_MENU_HELP && first == 0); key(SDL_SCANCODE_END); break;
    case 25: help_at(&height, &first, &room); CHECK(first > 0); key(SDL_SCANCODE_F7); break;      /* NEW-B: another language, from its top */
    case 27:
        help_at(&height, &first, &room);
        CHECK(ui->menu == RRHK_MENU_HELP && ui->language == 1 && first == 0);
        rr_language_set(0); ui->language = 0;
        help_extra = 0;
        key(SDL_SCANCODE_ESCAPE);
        break;
    case 28: CHECK(ui->menu == 0); stop = true; break;
    default: break;
    }
}

/* The menus by finger and with the mouse (26 December 2026, rrhk_touch.inc): a tile, a row, a hint; the list pulled, the page turned; a
 * press beside the panel; a control waited for takes no press as its key; the key caps gone while a finger is used, back with a key. */
static void finger(Uint32 type, int x, int y) {
    int w, h;
    SDL_Event event;
    SDL_GetRendererOutputSize(SDL_GetRenderer(rrhk_window()), &w, &h);
    memset(&event, 0, sizeof event);
    event.type = type; event.tfinger.fingerId = 7; event.tfinger.x = ((float)x + 0.5f) / (float)w; event.tfinger.y = ((float)y + 0.5f) / (float)h;
    SDL_PushEvent(&event);
}
static void tap_now(int x, int y) { finger(SDL_FINGERDOWN, x, y); finger(SDL_FINGERUP, x, y); }
static void tap(int x, int y) { SDL_Delay(420); tap_now(x, y); }      /* a page takes no press of the moment a press opened it */
static void click(int x, int y) {
    int w, h, ww, wh;
    SDL_Delay(420);
    SDL_Event event;
    SDL_GetRendererOutputSize(SDL_GetRenderer(rrhk_window()), &w, &h); SDL_GetWindowSize(rrhk_window(), &ww, &wh);
    memset(&event, 0, sizeof event);
    event.type = SDL_MOUSEBUTTONDOWN; event.button.button = SDL_BUTTON_LEFT; event.button.x = x * ww / w; event.button.y = y * wh / h;
    SDL_PushEvent(&event); event.type = SDL_MOUSEBUTTONUP; SDL_PushEvent(&event);
}
/* where a press is that chooses `value` in a list (row) or sends `key` (no row); false: the menu shows none */
static bool hot_place(bool row, int value, int *x, int *y) {
    int w, h;
    SDL_GetRendererOutputSize(SDL_GetRenderer(rrhk_window()), &w, &h);
    for (*y = 0; *y < h; *y += 3) for (*x = 0; *x < w; *x += 3) {
        const RrMenuHot *hot = rr_menu_hot_at(*x, *y);
        if (hot && (row ? hot->row && hot->value == value : !hot->row && hot->key == value)) return true;
    }
    return false;
}
static void pull(int dx, int dy) {      /* in the menu's units, from the middle of the picture */
    int w, h, ox, oy, unit;
    SDL_GetRendererOutputSize(SDL_GetRenderer(rrhk_window()), &w, &h);
    rr_menu_panel_layout(SDL_GetRenderer(rrhk_window()), RRHK_PANEL_PERCENT, &ox, &oy, &unit);
    SDL_Delay(420);
    finger(SDL_FINGERDOWN, w / 2, h / 2);
    for (int i = 1; i <= 8; ++i) finger(SDL_FINGERMOTION, w / 2 + dx * unit * i / 8, h / 2 + dy * unit * i / 8);
    finger(SDL_FINGERUP, w / 2 + dx * unit, h / 2 + dy * unit);
}
static int x_of_no(int *y) { int x; hot_place(false, SDL_SCANCODE_RETURN, &x, y); return x; }
static void touch_script(void) {
    static int press_x, press_y;
    RrhkUi *ui = rrhk_ui();
    static int was, scroll;
    static SDL_Scancode bound;
    int x, y, height, first, room;
    switch (step++) {
    case 0: tap(5, 5); key(SDL_SCANCODE_F2); break;                      /* in play a finger is the game's */
    case 2:
        CHECK(ui->menu == RRHK_MENU_HUB && !rrhk_touched);
        CHECK(hot_place(true, rrhk_hub_tile_of("help"), &x, &y)); tap(x, y);
        break;
    case 4: CHECK(ui->menu == RRHK_MENU_HELP && rrhk_touched); help_extra = 14; break;
    case 6: pull(0, -45); break;
    case 8: help_at(&height, &first, &room); CHECK(first > 0 && ui->menu == RRHK_MENU_HELP); pull(-60, 4); break;      /* pulled up, then sideways: one page */
    case 10: CHECK(ui->menu == RRHK_MENU_CONTROLS && rrhk_pages_index() == 0); pull(60, 0); break;
    case 12: CHECK(ui->menu == RRHK_MENU_HELP); help_extra = 0; pull(-60, 0); break;
    case 14: bound = ui->keys[0][0]; CHECK(ui->menu == RRHK_MENU_CONTROLS && hot_place(true, 1, &x, &y)); tap(x, y); break;
    case 16: CHECK(ui->capturing && ui->row == 1); CHECK(hot_place(true, 3, &x, &y)); bound = ui->keys[0][1]; tap(x, y); break;
    case 18: CHECK(ui->capturing && ui->row == 1 && ui->keys[0][1] == bound); CHECK(hot_place(false, SDL_SCANCODE_ESCAPE, &x, &y)); tap(x, y); break;
    case 20: CHECK(!ui->capturing && ui->keys[0][1] == bound && ui->menu == RRHK_MENU_CONTROLS); tap(2, 2); break;      /* beside the panel: back */
    case 22: CHECK(ui->menu == RRHK_MENU_HUB); key(SDL_SCANCODE_ESCAPE); break;
    case 24: CHECK(!ui->menu && rrhk_touched); key(SDL_SCANCODE_F3); key(SDL_SCANCODE_F2); break;      /* Escape is a phone's Back; another key is a keyboard */
    case 26: CHECK(!rrhk_touched && ui->menu == RRHK_MENU_HUB && hot_place(true, rrhk_hub_tile_of("options"), &x, &y)); click(2, 2); click(x, y); break;
    case 28: CHECK(ui->menu == RRHK_MENU_OPTIONS && !rrhk_touched); scroll = rrhk_option_scroll(); pull(0, -40); break;
    case 30: pull(0, -40); break;
    case 32:
        CHECK(rrhk_option_scroll() > scroll && ui->menu == RRHK_MENU_OPTIONS);
        CHECK(hot_place(true, rrhk_option_selected() - 1, &x, &y)); was = rrhk_option_selected(); tap(x, y);
        break;
    case 34: CHECK(rrhk_option_selected() == was - 1); key(SDL_SCANCODE_F1); key(SDL_SCANCODE_ESCAPE); key(SDL_SCANCODE_ESCAPE); break;
    case 36: while (ui->menu) rrhk_close_menu(); rrhk_quit_ask(); break;
    case 38: {      /* beside the question, over the veil */
        int ox, oy, unit;
        CHECK(ui->menu == RRHK_MENU_QUIT);
        rr_menu_panel_layout(SDL_GetRenderer(rrhk_window()), RRHK_PANEL_PERCENT, &ox, &oy, &unit);
        tap(ox + 20 * unit, oy + 20 * unit);
        break; }
    case 40: CHECK(!ui->menu); rrhk_toggle_menu(RRHK_MENU_PAUSE); break;
    case 42: click(20, 20); break;
    case 44: CHECK(ui->menu == RRHK_MENU_PAUSE); tap(20, 20); break;
    case 46: CHECK(!ui->menu); rrhk_touched = false; key(SDL_SCANCODE_F2); break;
    /* a finger takes over from the keys: the panel is larger before it is let go, the tile is the one it was put on */
    case 48: CHECK(hot_place(true, rrhk_hub_tile_of("help"), &x, &y)); press_x = x; press_y = y; finger(SDL_FINGERDOWN, x, y); break;
    case 51: CHECK(rrhk_touched && ui->menu == RRHK_MENU_HUB); finger(SDL_FINGERUP, press_x, press_y); break;
    case 53: CHECK(ui->menu == RRHK_MENU_HELP); key(SDL_SCANCODE_ESCAPE); break;
    /* the Quit tile pressed twice: the second press answers nothing; one that comes later does */
    case 55: CHECK(ui->menu == RRHK_MENU_HUB && hot_place(true, rrhk_hub_tile_of("quit"), &x, &y)); tap(x, y); break;
    case 57: CHECK(ui->menu == RRHK_MENU_QUIT && hot_place(false, SDL_SCANCODE_RETURN, &x, &y)); tap_now(x, y); break;      /* No is the first of the two */
    case 59: CHECK(ui->menu == RRHK_MENU_QUIT); tap(x_of_no(&y), y); break;
    /* the Options tile the same: the second press changes no option */
    case 61: CHECK(ui->menu == RRHK_MENU_HUB && hot_place(true, rrhk_hub_tile_of("options"), &x, &y)); press_x = x; press_y = y; tap(x, y); break;
    case 63: CHECK(ui->menu == RRHK_MENU_OPTIONS); was = rrhk_option_selected(); tap_now(press_x, press_y); break;
    case 65: CHECK(ui->menu == RRHK_MENU_OPTIONS && rrhk_option_selected() == was); while (ui->menu) rrhk_close_menu(); break;
    /* Restore defaults chosen by the list pulled to its end: a tap chooses it, the next one does it */
    case 66: ui->player = 0; ui->gamepad_page = 0; rrhk_toggle_menu(RRHK_MENU_CONTROLS); ui->row = rrhk_page_rows() - 3; break;
    case 68: case 69: case 71: case 73: case 75: case 77: case 79: if (!rrhk_restore_row()) pull(0, -60); break;
    case 81:
        CHECK(ui->menu == RRHK_MENU_CONTROLS && rrhk_restore_row());
        bound = ui->keys[0][1]; ui->keys[0][1] = SDL_SCANCODE_KP_9;
        CHECK(hot_place(true, ui->row, &x, &y)); tap(x, y);
        break;
    case 83: CHECK(rrhk_restore_row() && ui->keys[0][1] == SDL_SCANCODE_KP_9 && hot_place(true, ui->row, &x, &y)); tap(x, y); break;
    case 85: CHECK(ui->keys[0][1] == bound); while (ui->menu) rrhk_close_menu(); break;
    /* « move it here? » answered by its button: Back + LB for Quick save, then the same for Quick load */
    case 87: rrhk_toggle_menu(RRHK_MENU_CONTROLS); ui->gamepad_page = 1; break;
    case 88: rrhk_combo_start(2, true); hold_key(SDL_SCANCODE_A, false); break;
    case 90: case 95: pad_hold(SDL_CONTROLLER_BUTTON_BACK, SDL_CONTROLLER_BUTTON_LEFTSHOULDER, true); break;
    case 91: case 96: pad_hold(SDL_CONTROLLER_BUTTON_BACK, SDL_CONTROLLER_BUTTON_LEFTSHOULDER, false); break;
    case 93: CHECK(rrhk_combo_set(2, true)); rrhk_combo_start(3, true); hold_key(SDL_SCANCODE_A, false); break;
    case 98: CHECK(rrhk_combo_moving() && rrhk_combo_set(2, true)); rrhk_touched = true; break;
    case 100: CHECK(rrhk_combo_moving() && hot_place(false, SDL_SCANCODE_RETURN, &x, &y)); tap(x, y); break;
    case 102: CHECK(!rrhk_combo_moving() && rrhk_combo_set(3, true) && !rrhk_combo_set(2, true)); rrhk_restore_page(); while (ui->menu) rrhk_close_menu(); break;
    case 103: rrhk_touched = false; stop = true; break;
    default: break;
    }
}

/* Short texts (Arthur, 7 December 2026). In each of the five game languages: every text of the F1 page fits the room it is drawn
 * in, never squeezed (rrhk_help_overflow; every real adapter's page: tools/hostkit_f1_selftest.py); the options
 * list's footer stands on one line, its fallback is taken by a text too wide, and a computer's footer, longer, takes two lines
 * (review a and b of spec/options-footer). Run on three machines: a console with a gun, a wheel and a coin, an arcade board, a
 * computer. */
static const char *fit_machine;
static void short_texts_script(void) {
    static const char *const names[5] = {"en", "fr", "it", "es", "de"};
    RrhkUi *ui = rrhk_ui();
    const int lang = (step - 1) / 2;
    switch (step++) {
    case 0: rr_language_set(0); ui->language = 0; ui->menu = RRHK_MENU_HELP; break;
    case 2: case 4: case 6: case 8: case 10: {         /* the page drawn in this language: what did not fit */
        char first[160];
        const int squeezed = rrhk_help_overflow(first, sizeof first);
        if (squeezed) fprintf(stderr, "[check] F1 %s %s: %d text(s) squeezed, first: %s\n", fit_machine, names[lang], squeezed, first);
        CHECK(squeezed == 0);
        if (lang < 4) { rr_language_set(lang + 1); ui->language = lang + 1; }
        else { rr_language_set(0); ui->language = 0; ui->menu = RRHK_MENU_OPTIONS; }
        break; }
    case 12: case 14: case 16: case 18: case 20: {     /* the options list drawn in this language */
        const int l = (step - 13) / 2;
        char text[200];
        rrhk_option_footer_text(false, text, sizeof text);
        CHECK(rrhk_option_footer_one() && rrhk_option_footer_fits(text));
        if (!rrhk_option_footer_one()) fprintf(stderr, "[check] options footer %s: two lines (%s)\n", names[l], text);
        rrhk_option_footer_text(true, text, sizeof text);
        CHECK(!rrhk_option_footer_fits(text));             /* a computer's: two lines in every language */
        if (l < 4) { rr_language_set(l + 1); ui->language = l + 1; }
        break; }
    case 21: {
        char wide[260];
        memset(wide, 'W', sizeof wide - 1); wide[sizeof wide - 1] = 0;
        CHECK(!rrhk_option_footer_fits(wide) && rrhk_option_footer_fits("Enter / A: change"));
        rr_language_set(0); ui->language = 0; ui->menu = 0;
        break; }
    case 22: stop = true; break;
    default: break;
    }
}

/* D67's pictures (only with RR_MENU_SHOTS=<folder>: menu-<name>.bmp there, nothing checked by them): at 1280 x 720 with the virtual pad, the
 * Display tile selected with its note, « Fit the picture » on its Scale row, in English and French, then the F1 page at its top and at
 * its gamepad section, « CRT mask », and the tiles and the options clicked with the mouse. */
static const char *menu_shots_dir;
static void menu_shot(const char *name) {
    char path[600];
    snprintf(path, sizeof path, "%s/menu-%s.bmp", menu_shots_dir, name);
    save_window(path);
}
static void menu_shot_script(void) {
    RrhkUi *ui = rrhk_ui();
    switch (step++) {
    case 0: SDL_SetWindowSize(rrhk_window(), 1280, 720); rr_language_set(0); ui->language = 0; ui->menu = 0; break;
    case 2: hub_to("display"); break;
    case 5: menu_shot("tiles-display-en"); key(SDL_SCANCODE_SPACE); break;
    case 7: rrhk_fit_key(SDL_SCANCODE_DOWN); rrhk_fit_key(SDL_SCANCODE_DOWN); rrhk_fit_set(112, 104); break;
    case 10: menu_shot("fit-scale-en"); rr_language_set(1); ui->language = 1; break;
    case 13: menu_shot("fit-scale-fr"); key(SDL_SCANCODE_ESCAPE); break;
    case 16: menu_shot("tiles-display-fr"); rr_language_set(0); ui->language = 0; rrhk_fit_set(100, 100); key(SDL_SCANCODE_ESCAPE); break;
    case 18: ui->menu = RRHK_MENU_HELP; rrhk_help_top(); break;
    case 21: menu_shot("help-top-en"); break;
    case 22: for (int i = 0; i < 200 && rrhk_help_section() < RRHK_HELP_PAD; ++i) rrhk_help_scroll(1); break;
    case 25: menu_shot("help-pad-en"); rr_language_set(1); ui->language = 1; break;
    case 26: for (int i = 0; i < 200 && rrhk_help_section() < RRHK_HELP_PAD; ++i) rrhk_help_scroll(1); break;
    case 29: menu_shot("help-pad-fr"); rr_language_set(0); ui->language = 0; ui->menu = 0; break;
    /* « CRT mask », its row chosen; then the menu by the mouse: a click on the Options tile, then on a row, whose place is said */
    case 31: ui->filter = RR_FILTER_CRT_FLAT; ui->menu = RRHK_MENU_OPTIONS; option_to(RRHK_KEY_CRT_MASK); break;
    case 34: menu_shot("crt-mask-en"); ui->filter = 0; ui->menu = 0; key(SDL_SCANCODE_F2); break;
    case 37: { int x, y; if (hot_place(true, rrhk_hub_tile_of("options"), &x, &y)) { fprintf(stderr, "[shot] mouse-tiles %d %d\n", x, y); menu_shot("mouse-tiles-en"); click(x, y); } break; }
    case 41: { int x, y; if (hot_place(true, rrhk_option_index(SDL_SCANCODE_F4), &x, &y)) { fprintf(stderr, "[shot] mouse-options %d %d\n", x, y); click(x, y); } break; }
    case 44: menu_shot("mouse-options-en"); ui->menu = 0; break;
    case 46: stop = true; break;
    default: break;
    }
}

/* Review B1's pictures (only with RR_HELP_SHOTS set: help-<name>.bmp beside the executable, nothing checked by them): the F1
 * page of machines with the same lines as an arcade board (a Coin control, three lines of its own: CPS-1, the Sega boards) and a
 * computer (F5 and F11 lines of its own, two control lines, its keyboard, F1-F10 its own so every key under Ctrl: the Amiga), in
 * English and in German, at 1920 x 1080. */
static const char *shot_name;
static void computer_rows(RrhkHelp *help) {
    rrhk_help_fkey(help, 5, RRHK_HELP_HELD, "Fast loading", NULL);
    rrhk_help_fkey(help, 11, 0, "Pause", NULL);
    rrhk_help_key(help, RRHK_HELP_MACHINE, SDLK_k, RRHK_HELP_CTRL | RRHK_HELP_ALT | RRHK_HELP_LETTER, "Whole keyboard to the game");
    rrhk_help_note(help, RRHK_HELP_MACHINE, "F1 to F10 alone: the computer's");
}
static void nes_rows(RrhkHelp *help) { rrhk_help_fkey(help, 5, 0, "Less flicker", "OFF"); }
static int shot_second_language = 4;     /* German; French for the NES's page */
static void help_shot_script(void) {
    RrhkUi *ui = rrhk_ui();
    char name[96];
    switch (step++) {
    case 0: SDL_SetWindowSize(rrhk_window(), 1920, 1080); ui->menu = RRHK_MENU_HELP; break;      /* F1, or a computer's Ctrl+F1 */
    case 4: case 9:
        snprintf(name, sizeof name, "help-%s-%s.bmp", shot_name, step == 5 ? "en" : shot_second_language == 1 ? "fr" : "de");
        save_window(name);
        if (step == 5) { rr_language_set(shot_second_language); ui->language = shot_second_language; }
        break;
    case 10: rr_language_set(0); ui->language = 0; key(SDL_SCANCODE_DOWN); key(SDL_SCANCODE_DOWN); key(SDL_SCANCODE_DOWN); break;
    case 13: snprintf(name, sizeof name, "help-%s-en-end.bmp", shot_name); save_window(name); key(SDL_SCANCODE_ESCAPE); break;
    case 15: stop = true; break;
    default: break;
    }
}

/* D60's pictures (only with RR_SAVES_SHOTS=<folder>: saves-<name>.bmp there, nothing checked by them): the page at 1920 x 1080 with
 * the quick save and three slots filled, one slot without a picture, Undo focused with its line, the notice after a save, English
 * and German, then at 1280 x 720, the tiles with Saves first; on a computer, the quick save's « Ctrl+F8 »; and D54's « Real full screen » row selected in the options list, English and French. */
static const char *saves_shots_dir, *saves_shots_kind;
static void saves_shot(const char *name) {
    char path[600];
    snprintf(path, sizeof path, "%s/saves-%s-%s.bmp", saves_shots_dir, saves_shots_kind, name);
    save_window(path);
}
static void saves_shots_clean(void) {
    wchar_t name[64];
    rr_remove(L"capabilities.state"); rr_remove(L"capabilities.state.shot");
    for (int slot = 1; slot <= 10; ++slot) {
        swprintf(name, 64, L"capabilities.state.slot%d", slot); rr_remove(name);
        swprintf(name, 64, L"capabilities.state.slot%d.shot", slot); rr_remove(name);
    }
}
static void saves_shot_script(void) {
    RrhkUi *ui = rrhk_ui();
    const bool computer = rrhk_fkeys_guest();
    switch (step++) {
    case 0:
        SDL_SetWindowSize(rrhk_window(), 1920, 1080);
        rr_language_set(0); ui->language = 0;                                                /* English first */
        saves_shots_clean();
        slot_value = 1;
        if (computer) key_with(SDL_SCANCODE_F8, KMOD_LCTRL); else key(SDL_SCANCODE_F8);      /* the quick save, with its picture */
        break;
    case 3:
        if (computer) { open_saves(); key(SDL_SCANCODE_HOME); step = 40; break; }
        slot_value = 2; open_saves(); key(SDL_SCANCODE_S); break;                           /* slot 1 */
    case 6: slot_value = 3; key(SDL_SCANCODE_RIGHT); key(SDL_SCANCODE_S); break;              /* slot 2 */
    case 9: slot_value = 4; key(SDL_SCANCODE_RIGHT); key(SDL_SCANCODE_S); break;              /* slot 3 */
    case 11: saves_shot("notice-en"); break;
    case 12: slot_write_raw(L"capabilities.state.slot5", 5); key(SDL_SCANCODE_RIGHT); key(SDL_SCANCODE_RIGHT); break;
    case 13: if (SDL_GetTicks64() < ui->status_until) --step; break;                          /* the notice gone: the key hints */
    case 15: saves_shot("no-picture-en"); key(SDL_SCANCODE_LEFT); key(SDL_SCANCODE_LEFT); key(SDL_SCANCODE_UP); break;
    case 17: saves_shot("undo-en"); key(SDL_SCANCODE_DOWN); break;
    case 19: saves_shot("slot3-en"); rr_language_set(4); ui->language = 4; break;
    case 21: saves_shot("slot3-de"); rr_language_set(0); ui->language = 0; SDL_SetWindowSize(rrhk_window(), 1280, 720); break;
    case 24: saves_shot("slot3-en-720"); key(SDL_SCANCODE_HOME); break;
    case 26: saves_shot("quick-en"); key(SDL_SCANCODE_ESCAPE); break;
    case 28: saves_shot("tiles-en"); key(SDL_SCANCODE_ESCAPE); break;
    case 30:     /* D54's row, « Real full screen: ON / OFF » (7 December 2026) and its two notes, in Graphics, selected */
        SDL_SetWindowSize(rrhk_window(), 1920, 1080);
        ui->menu = RRHK_MENU_OPTIONS; rrhk_option_select(rrhk_option_index(RRHK_KEY_SCREEN_RATE));
        break;
    case 33: saves_shot("options-full-screen-en"); rr_language_set(1); ui->language = 1; break;
    case 35: saves_shot("options-full-screen-fr"); rr_language_set(0); ui->language = 0;
        rrhk_option_select(rrhk_option_index(RRHK_KEY_PAD_LIGHT)); break;      /* Misc's end: Pad light and its note (D61) */
    case 37: saves_shot("options-pad-light-en"); rr_language_set(1); ui->language = 1; break;
    case 39: saves_shot("options-pad-light-fr"); rr_language_set(0); ui->language = 0; step = 50; break;
    /* the footer on one line or two in each game language, as drawn at 1080p: a language set, a frame drawn, then read */
    case 50: case 52: case 54: case 56: case 58: rr_language_set((step - 50) / 2); ui->language = (step - 50) / 2; break;
    case 51: case 53: case 55: case 57: case 59: {
        static const char *const names[5] = {"en", "fr", "it", "es", "de"};
        char both[200];
        snprintf(both, sizeof both, "%s", rr_tr("Enter / A: change | </>: page | Esc: close"));
        fprintf(stderr, "[check] options footer %s: %s (%d of 228: %s)\n", names[(step - 51) / 2],
                rrhk_option_footer_one() ? "one line" : "two lines", rr_menu_hints_width(both), both);
        break;
    }
    /* F2's tiles in Arthur's order and lines (7 December 2026), English then French */
    case 60: rr_language_set(0); ui->language = 0; ui->menu = 0; key(SDL_SCANCODE_F2); break;
    case 62: saves_shot("menu-tiles-en"); rr_language_set(1); ui->language = 1; break;
    case 64: saves_shot("menu-tiles-fr"); rr_language_set(0); ui->language = 0; ui->menu = 0; saves_shots_clean(); stop = true; break;
    case 42: saves_shot("quick-en"); key(SDL_SCANCODE_ESCAPE); break;                        /* a computer: « Ctrl+F8 » */
    case 44: saves_shot("tiles-en"); key(SDL_SCANCODE_ESCAPE); break;
    case 46: saves_shots_clean(); stop = true; break;
    default: break;
    }
}

/* NEW-A (6 December 2026): the options list opened as a computer opens it (Ctrl+Alt+O sets the menu, nothing else) over a notice of
 * the game (« Mouse captured ») shows its own hint; an expired notice is not drawn; a fresh one is, while it lasts. */
static void stale_status_script(void) {
    RrhkUi *ui = rrhk_ui();
    switch (step++) {
    case 0:     /* as rrhk_computer.inc's Ctrl+Alt+O opens it */
        rrhk_notice("Mouse captured", 60000); rrhk_option_list_opened(); ui->menu = RRHK_MENU_OPTIONS; rrhk_option_select(0);
        break;
    case 1:
        CHECK(!strcmp(rrhk_option_hint_shown(), "Enter / A: change") && !ui->status[0]);
        snprintf(ui->status, sizeof ui->status, "%s", "An old notice"); ui->status_until = SDL_GetTicks64() - 1;    /* expired */
        break;
    case 2:
        CHECK(!strcmp(rrhk_option_hint_shown(), "Enter / A: change"));
        rrhk_notice("A fresh notice", 60000);
        break;
    case 3: CHECK(!strcmp(rrhk_option_hint_shown(), "A fresh notice")); key(SDL_SCANCODE_ESCAPE); break;
    case 4: CHECK(ui->menu == 0); stop = true; break;
    default: break;
    }
}

static int entry_filter;
static void graphics_entry_script(void) {
    RrhkUi *ui = rrhk_ui();
    switch (step++) {
    case 0: hub_to("options"); key(SDL_SCANCODE_RETURN); break;   /* Controls, Display, then Options */
    case 1:     /* D57: the graphics rows open the list; no Graphics tile, no graphics page in the ring (four control pages, Options) */
        CHECK(ui->menu == RRHK_MENU_OPTIONS && rrhk_option_selected() == 0 && rrhk_option_part(0) == RRHK_PART_GRAPHICS);
        CHECK(rrhk_pages_count() == 6 && rrhk_pages_index() == 4);     /* G5: the F1 page after the options */
        key(SDL_SCANCODE_LEFT);
        break;
    case 2: CHECK(ui->menu == RRHK_MENU_CONTROLS && rrhk_pages_index() == 3); key(SDL_SCANCODE_RIGHT); break;
    case 3: CHECK(ui->menu == RRHK_MENU_OPTIONS); key(SDL_SCANCODE_ESCAPE); key(SDL_SCANCODE_ESCAPE); break;
    case 4: CHECK(ui->menu == 0); entry_filter = ui->filter; key(SDL_SCANCODE_F3); break;
    case 5:     /* D67: F3 walks the looks on this machine too, from the game; no list opens */
        CHECK(ui->menu == 0 && ui->filter != entry_filter);
        entry_filter = ui->filter;
        hub_to("options"); key(SDL_SCANCODE_RETURN); key(SDL_SCANCODE_F3);
        break;
    case 6:     /* in the list as well, which stays open; Esc comes back to the tiles */
        CHECK(ui->menu == RRHK_MENU_OPTIONS && ui->filter != entry_filter);
        key(SDL_SCANCODE_ESCAPE);
        break;
    case 7: CHECK(ui->menu == RRHK_MENU_HUB); key(SDL_SCANCODE_ESCAPE); break;
    case 8: CHECK(ui->menu == 0); stop = true; break;
    default: break;
    }
}

/* G10 and G1 (Arthur, 6 December 2026): the Precision row of a machine whose exact paths are selectable, first of Optimisations, its
 * note under it, never undoing an unlock; the panel at 66 % of a large window (rr_menu_panel_layout), the game visible around. */
static int precise;
static bool precision(int set) { if (set >= 0) precise = set; return precise != 0; }
static Uint32 surface_pixel(SDL_Surface *surface, int x, int y) {
    return ((const Uint32 *)((const Uint8 *)surface->pixels + (size_t)y * surface->pitch))[x] & 0xffffffu;
}
static void precision_script(void) {
    RrhkUi *ui = rrhk_ui();
    switch (step++) {
    case 0: {
        ui->menu = RRHK_MENU_OPTIONS;
        const int row = rrhk_option_index(RRHK_KEY_PRECISION);
        CHECK(row > 0 && rrhk_option_part(row) == RRHK_PART_OPTIMISATIONS && rrhk_option_part(row - 1) == RRHK_PART_MISC);
        CHECK(rrhk_option_index(SDL_SCANCODE_GRAVE) > row);       /* Max speed, an unlock: a row of its own after it */
        /* the note under it: the machine's own (the 32X: its Mega Drive side), else the shell's; never « everything exact » where it is not */
        CHECK(rrhk_option_note(row) && !strcmp(rrhk_option_note(row), rrhk.machine->precision_note ? rrhk.machine->precision_note : "Everything exact, without the shortcuts."));
        option_to(RRHK_KEY_PRECISION);
        key(SDL_SCANCODE_RETURN);
        break; }
    case 1:
        CHECK(precise == 1 && !strcmp(ui->status, "Precision mode ON") && ui->max_speed == 0);
        CHECK(rrhk_option_key_run(RRHK_KEY_PRECISION));           /* it changes the run: the host's in a match */
        key(SDL_SCANCODE_MINUS);
        break;
    case 2: {
        CHECK(precise == 0 && !strcmp(ui->status, "Precision mode OFF"));
        {   /* in a match the host's press is kept as alone (the session's option check then relaunches the match for everyone,
             * tools/hostkit_session_selftest.py « precision »); a guest's is refused there, with the session's own state */
            rrhk_session_on = true;
            rrhk_option_select(rrhk_option_index(RRHK_KEY_PRECISION));
            SDL_Event enter; SDL_zero(enter);
            enter.type = SDL_KEYDOWN; enter.key.state = SDL_PRESSED; enter.key.keysym.scancode = SDL_SCANCODE_RETURN;
            CHECK(rrhk_option_page_event(NULL, &enter) == -1);
            rrhk_session_on = false;
            CHECK(precise == 1 && !strcmp(ui->status, "Precision mode ON"));
            precision(0);
        }
        /* review S1: 60 to 75 % of the window where a whole unit lands there (1080p 71 %, 1440p 67 %, 2160p 62 %, 1366 x 768
         * 75 %); 1280 x 720 has none (2 is 53 %, 3 is 80 %): the nearest, 2; a window of 2 or less keeps its own */
        CHECK(rr_menu_panel_unit(1920, 1080, 66) == 4 && rr_menu_panel_unit(2560, 1440, 66) == 5 && rr_menu_panel_unit(3840, 2160, 66) == 7);
        CHECK(rr_menu_panel_unit(1366, 768, 66) == 3 && rr_menu_panel_unit(1536, 1152, 66) == 4 && rr_menu_panel_unit(768, 672, 66) == 2);
        CHECK(rr_menu_panel_unit(1280, 720, 66) == 2 && rr_menu_panel_unit(640, 480, 66) == 2 && rr_menu_panel_unit(300, 200, 66) == 1);
        {   const int sizes[][2] = {{1920, 1080}, {2560, 1440}, {3840, 2160}, {1366, 768}, {1680, 1050}, {1536, 1152}};
            for (size_t i = 0; i < sizeof sizes / sizeof sizes[0]; ++i) {
                const double fit = SDL_min(sizes[i][0] / 256.0, sizes[i][1] / 192.0), share = rr_menu_panel_unit(sizes[i][0], sizes[i][1], 66) / fit;
                CHECK(share >= 0.60 - 1e-9 && share <= 0.75 + 1e-9);
            } }
        /* G1: 66 % of a 1536 x 1152 window is a unit of 4 (100 %: 6); a window of 640 x 480 keeps its unit of 2 */
        SDL_Surface *big = SDL_CreateRGBSurfaceWithFormat(0, 1536, 1152, 32, SDL_PIXELFORMAT_ARGB8888);
        SDL_Renderer *soft = big ? SDL_CreateSoftwareRenderer(big) : NULL;
        CHECK(soft != NULL);
        if (soft) {
            int x, y, unit;
            rr_menu_layout(soft, &x, &y, &unit); CHECK(unit == 6);
            rr_menu_panel_layout(soft, RRHK_PANEL_PERCENT, &x, &y, &unit);
            CHECK(unit == 4 && x == (1536 - 1024) / 2 && y == (1152 - 768) / 2);
            rr_menu_panel_layout(soft, 100, &x, &y, &unit); CHECK(unit == 6);
            /* the options list drawn there: the panel inside the 66 % canvas, the white « game » untouched around it */
            SDL_SetRenderDrawColor(soft, 255, 255, 255, 255); SDL_RenderClear(soft);
            rrhk_menu_draw(soft);
            SDL_RenderFlush(soft);
            rr_menu_panel_layout(soft, RRHK_PANEL_PERCENT, &x, &y, &unit);
            CHECK(surface_pixel(big, x + 8 * unit, y + 100 * unit) == 0x121212u);       /* the panel's colour (18, 18, 18) */
            CHECK(surface_pixel(big, x + 249 * unit, y + 185 * unit) == 0x121212u);
            CHECK(surface_pixel(big, x - 1, 576) == 0xffffffu && surface_pixel(big, x + 1024, 576) == 0xffffffu);   /* the game */
            CHECK(surface_pixel(big, 20, 20) == 0xffffffu && surface_pixel(big, 1515, 1131) == 0xffffffu);
            CHECK(surface_pixel(big, x + 2 * unit, y + 100 * unit) != 0xffffffu);      /* the canvas's dark edge, as before */
            SDL_DestroyRenderer(soft);
        }
        if (big) SDL_FreeSurface(big);
        SDL_Renderer *window = SDL_GetRenderer(rrhk_window());
        int x, y, unit, w = 0, h = 0;
        SDL_GetRendererOutputSize(window, &w, &h);
        rr_menu_panel_layout(window, RRHK_PANEL_PERCENT, &x, &y, &unit);
        CHECK(w < 768 || h < 576 || unit < 3);          /* this window is small: its unit stays rr_menu_layout's */
        { int fx, fy, fu; rr_menu_layout(window, &fx, &fy, &fu); CHECK(fu > 2 || (fu == unit && fx == x && fy == y)); }
        key(SDL_SCANCODE_ESCAPE);
        break; }
    case 3: CHECK(ui->menu == 0); stop = true; break;
    default: break;
    }
}

/* G5 (Arthur, 6 December 2026): the ring goes through the F1 page, last after the options, both ways, from F1 in play and from the F2
 * tiles. Left and Right are the page's sections since D66: there Tab and Shift+Tab turn the ring, and the pad's L1 and R1; Esc comes back
 * where the page was opened from. */
static void shift_tab(void) {
    SDL_Event event;
    memset(&event, 0, sizeof event);
    event.type = SDL_KEYDOWN; event.key.state = SDL_PRESSED;
    event.key.keysym.scancode = SDL_SCANCODE_TAB; event.key.keysym.sym = SDLK_TAB; event.key.keysym.mod = KMOD_LSHIFT;
    SDL_PushEvent(&event);
    event.type = SDL_KEYUP; event.key.state = SDL_RELEASED; SDL_PushEvent(&event);
}
static void ring_help_script(void) {
    RrhkUi *ui = rrhk_ui();
    switch (step++) {
    case 0: key(SDL_SCANCODE_F1); break;
    case 1: CHECK(ui->menu == RRHK_MENU_HELP && rrhk_pages_index() == rrhk_pages_count() - 1); key(SDL_SCANCODE_TAB); break;
    case 2: CHECK(ui->menu == RRHK_MENU_CONTROLS && rrhk_pages_index() == 0 && ui->player == 0 && !ui->gamepad_page); key(SDL_SCANCODE_LEFT); break;
    case 3: CHECK(ui->menu == RRHK_MENU_HELP); shift_tab(); break;
    case 4: CHECK(ui->menu == RRHK_MENU_OPTIONS && rrhk_pages_index() == rrhk_pages_count() - 2); key(SDL_SCANCODE_RIGHT); break;
    case 5: key(SDL_SCANCODE_RIGHT); break;
    case 6: CHECK(ui->menu == RRHK_MENU_CONTROLS && rrhk_pages_index() == 0); button(HC_L1, true); break;       /* D67: Right turns the ring from F1 too */
    case 7: break;
    case 8: button(HC_L1, false); CHECK(ui->menu == RRHK_MENU_HELP); key(SDL_SCANCODE_ESCAPE); break;
    case 9: CHECK(ui->menu == 0); hub_to("options"); key(SDL_SCANCODE_RETURN); key(SDL_SCANCODE_RIGHT); break;
    case 10: CHECK(ui->menu == RRHK_MENU_HELP); key(SDL_SCANCODE_ESCAPE); break;                           /* back to the tiles */
    case 11: CHECK(ui->menu == RRHK_MENU_HUB); key(SDL_SCANCODE_RETURN); key(SDL_SCANCODE_RIGHT); break;      /* Options, then F1 */
    case 12: CHECK(ui->menu == RRHK_MENU_HELP); key(SDL_SCANCODE_F2); break;                              /* F2 closes it and the tiles */
    case 13: CHECK(ui->menu == 0); stop = true; break;
    default: break;
    }
}

/* Arthur, 6 December 2026: « une petite flèche en bas à droite » while a list has more rows below, one at the top right while rows
 * lie above, none when everything fits: the options list at its top and at its end, then the F2 tiles of one line. */
static void arrows_script(void) {
    RrhkUi *ui = rrhk_ui();
    switch (step++) {
    case 0: ui->menu = RRHK_MENU_OPTIONS; rrhk_option_select(0); want_arrows = true; break;
    case 1: CHECK(!want_arrows && arrows_down > 0 && arrows_up == 0 && arrows_all == arrows_down);
        rrhk_option_select(rrhk_option_count() - 1); want_arrows = true; break;
    case 2: CHECK(!want_arrows && arrows_up > 0 && arrows_down == 0 && arrows_all == arrows_up);
        rrhk_option_select(0); ui->menu = 0; key(SDL_SCANCODE_F2); break;
    case 3: CHECK(ui->menu == RRHK_MENU_HUB); want_arrows = true; break;
    case 4: CHECK(!want_arrows && arrows_all == 0); key(SDL_SCANCODE_ESCAPE); break;     /* five tiles, one line: no arrow */
    case 5: CHECK(ui->menu == 0); stop = true; break;
    default: break;
    }
}

/* 1.7.6: a stick direction bound to a game row on a console profile: captured by F2 (a host-side row refuses it), kept, held in
 * play with the hysteresis of the triggers; the machine's own reading of the sticks is untouched. */
static void stick_script(void) {
    RrhkUi *ui = rrhk_ui();
    switch (step++) {
    case 0: to_controls(); key(SDL_SCANCODE_RETURN); key(SDL_SCANCODE_RIGHT); key(SDL_SCANCODE_RETURN); break;
    case 1: ui->row = A_ANALOG; key(SDL_SCANCODE_RETURN); break;              /* a host-side row */
    case 2: CHECK(ui->capturing); axis(SDL_CONTROLLER_AXIS_RIGHTX, 30000); break;
    case 3:
        CHECK(ui->capturing && !strcmp(ui->status, "Reserved button or config unavailable"));
        axis(SDL_CONTROLLER_AXIS_RIGHTX, 0); key(SDL_SCANCODE_ESCAPE);
        break;
    case 4: ui->row = A_CROSS; key(SDL_SCANCODE_RETURN); break;
    case 5: CHECK(ui->capturing); axis(SDL_CONTROLLER_AXIS_RIGHTX, 12000); break;    /* under the threshold: still waiting */
    case 6: CHECK(ui->capturing); axis(SDL_CONTROLLER_AXIS_RIGHTX, 30000); break;
    case 7:
        CHECK(!ui->capturing && ui->buttons[0][A_CROSS] == RRHK_PAD_RSTICK_RIGHT);
        CHECK(ini(L"Test3D.Gamepad.Player1", L"Cross") == (int)RRHK_PAD_RSTICK_RIGHT);
        CHECK(!strcmp(rrhk_pad_binding_name(RRHK_PAD_RSTICK_RIGHT), "R stick right"));
        axis(SDL_CONTROLLER_AXIS_RIGHTX, 0);
        key(SDL_SCANCODE_F2);
        break;
    case 8: CHECK(ui->menu == 0); axis(SDL_CONTROLLER_AXIS_RIGHTX, 20000); break;
    case 11: CHECK(last_pad[0] & CROSS_BIT); axis(SDL_CONTROLLER_AXIS_RIGHTX, 10000); break;   /* under the threshold, above half */
    case 14: CHECK(last_pad[0] & CROSS_BIT); axis(SDL_CONTROLLER_AXIS_RIGHTX, 5000); break;     /* under half: released */
    case 17: CHECK(!(last_pad[0] & CROSS_BIT)); axis(SDL_CONTROLLER_AXIS_RIGHTX, -30000); break; /* the other way: nothing */
    case 20: CHECK(!(last_pad[0] & CROSS_BIT)); axis(SDL_CONTROLLER_AXIS_RIGHTX, 0); break;
    case 21: stop = true; break;
    default: break;
    }
}

/* 1.7.6: any binding row of any machine is cleared without a capture: Delete and Backspace on
 * a keyboard page, the pad's X on a gamepad page, a combination too; each is written as cleared and the next start keeps it so
 * (clear_again). There, Restore defaults (the last row) gives the page's defaults back, swapping a default another action holds;
 * the other player's keys are untouched. */
static SDL_Scancode player2_key;
static void clear_script(void) {
    RrhkUi *ui = rrhk_ui();
    switch (step++) {
    case 0: to_controls(); key(SDL_SCANCODE_RETURN); key(SDL_SCANCODE_RETURN); break;   /* Controls, player 1's keyboard page */
    case 1:
        CHECK(ui->menu == RRHK_MENU_CONTROLS && ui->gamepad_page == 0 && ui->player == 0);
        ui->row = A_CROSS; key(SDL_SCANCODE_DELETE);
        break;
    case 2:
        CHECK(!ui->capturing && ui->keys[0][A_CROSS] == SDL_SCANCODE_UNKNOWN);
        CHECK(ini(L"Test3D.Keyboard.Player1", L"Cross") == 0);
        ui->row = A_CIRCLE; key(SDL_SCANCODE_BACKSPACE);
        break;
    case 3:
        CHECK(!ui->capturing && ui->keys[0][A_CIRCLE] == SDL_SCANCODE_UNKNOWN && ini(L"Test3D.Keyboard.Player1", L"Circle") == 0);
        rrhk_assign(0, A_CIRCLE, false, SDL_SCANCODE_W);       /* as F2 would: Circle on Cross's default key */
        CHECK(ui->keys[0][A_CROSS] == SDL_SCANCODE_UNKNOWN);   /* assigning takes nothing from a row without a key */
        key(SDL_SCANCODE_RIGHT);                               /* player 1's gamepad page */
        break;
    case 4:
        CHECK(ui->gamepad_page == 1 && ui->player == 0);
        ui->row = A_SQUARE; button(SDL_CONTROLLER_BUTTON_X, true);
        break;
    case 5:
        button(SDL_CONTROLLER_BUTTON_X, false);
        CHECK(!ui->capturing && (int)ui->buttons[0][A_SQUARE] == -1 && ini(L"Test3D.Gamepad.Player1", L"Square") == -1);
        ui->row = ACTIONS + RRHK_COMBO_FAST; key(SDL_SCANCODE_DELETE);     /* Fast forward, R2 by default */
        break;
    case 6:
        CHECK(!rrhk_combo_set(RRHK_COMBO_FAST, true));
        player2_key = ui->keys[1][A_CROSS];
        key(SDL_SCANCODE_ESCAPE); key(SDL_SCANCODE_ESCAPE); key(SDL_SCANCODE_ESCAPE);   /* the page, Controls, the main page */
        break;
    case 7: stop = true; break;
    default: break;
    }
}
static void clear_again(void) {
    RrhkUi *ui = rrhk_ui();
    switch (step++) {
    case 0:     /* read back as cleared, not as the defaults */
        CHECK(ui->keys[0][A_CROSS] == SDL_SCANCODE_UNKNOWN && ui->keys[0][A_CIRCLE] == SDL_SCANCODE_W);
        CHECK((int)ui->buttons[0][A_SQUARE] == -1 && !rrhk_combo_set(RRHK_COMBO_FAST, true));
        to_controls(); key(SDL_SCANCODE_RETURN); key(SDL_SCANCODE_RETURN); key(SDL_SCANCODE_UP);
        break;
    case 1:
        CHECK(ui->menu == RRHK_MENU_CONTROLS && ui->gamepad_page == 0 && rrhk_restore_row());
        key(SDL_SCANCODE_RETURN);
        break;
    case 2:
        CHECK(ui->keys[0][A_CROSS] == SDL_SCANCODE_W && ui->keys[0][A_CIRCLE] == SDL_SCANCODE_X);
        CHECK(ini(L"Test3D.Keyboard.Player1", L"Cross") == SDL_SCANCODE_W && ini(L"Test3D.Keyboard.Player1", L"Circle") == SDL_SCANCODE_X);
        CHECK(ui->keys[1][A_CROSS] == player2_key && !strcmp(ui->status, "Default bindings restored"));
        CHECK((int)ui->buttons[0][A_SQUARE] == -1);             /* the keyboard page restores keys only */
        key(SDL_SCANCODE_RIGHT);
        break;
    case 3: ui->row = 0; key(SDL_SCANCODE_UP); break;          /* the gamepad page's last row */
    case 4:
        CHECK(ui->gamepad_page == 1 && rrhk_restore_row());
        button(SDL_CONTROLLER_BUTTON_A, true);                  /* A: Enter */
        break;
    case 5:
        button(SDL_CONTROLLER_BUTTON_A, false);
        CHECK(ui->buttons[0][A_SQUARE] == SDL_CONTROLLER_BUTTON_X && ui->buttons[0][A_CROSS] == SDL_CONTROLLER_BUTTON_A);
        CHECK(ini(L"Test3D.Gamepad.Player1", L"Square") == -1000000 /* « the default » (D73) */ && rrhk_combo_set(RRHK_COMBO_FAST, true));
        key(SDL_SCANCODE_ESCAPE); key(SDL_SCANCODE_ESCAPE); key(SDL_SCANCODE_ESCAPE);   /* the page, Controls, the main page */
        break;
    case 6: stop = true; break;
    default: break;
    }
}

/* 1.7.6: a machine whose games may draw a widescreen picture: the options page's "Screen format" row, kept for this game, and
 * the picture shown 16 wide for 9 high; the next start reads it back. */
static void widescreen_script(void) {
    RrhkUi *ui = rrhk_ui();
    switch (step++) {
    case 0: {
        CHECK(ui->widescreen == 0);
        int w = 0, h = 0;
        SDL_GetRendererOutputSize(SDL_GetRenderer(rrhk_window()), &w, &h);
        const SDL_Rect dst = rrhk_game_rect(SDL_GetRenderer(rrhk_window()));
        CHECK(dst.w * 3 == dst.h * 4 || dst.w * 3 == dst.h * 4 + 1 || dst.w * 3 + 1 == dst.h * 4);   /* the machine's 4:3 */
        hub_to("options");
        key(SDL_SCANCODE_RETURN);   /* the options tile: before Display mode (1.9.0), Restart and Quit */
        break;
    }
    case 1:     /* Graphics (D57): F3 Filter, Curved screen, CRT style, CRT mask (D35: this machine has no graphics options), F4 Display,
                 * Real full screen (D54), Fit the picture (D65), then Screen format */
        CHECK(ui->menu == RRHK_MENU_OPTIONS && rrhk_option_index(RRHK_KEY_WIDESCREEN) == 7);
        option_to(RRHK_KEY_WIDESCREEN);
        key(SDL_SCANCODE_RETURN);
        break;
    case 2: {
        CHECK(ui->widescreen == 1 && !strcmp(ui->status, "16:9"));
        CHECK(ini(L"Test3D.Widescreen", L"Capabilities") == 1);
        const SDL_Rect dst = rrhk_game_rect(SDL_GetRenderer(rrhk_window()));
        CHECK(dst.h > 0 && dst.w * 9 >= dst.h * 16 - 16 && dst.w * 9 <= dst.h * 16 + 16);    /* 16:9 */
        key(SDL_SCANCODE_ESCAPE); key(SDL_SCANCODE_ESCAPE);
        break;
    }
    case 3: stop = true; break;
    default: break;
    }
}
static void widescreen_again(void) {
    RrhkUi *ui = rrhk_ui();
    switch (step++) {
    case 0: CHECK(ui->widescreen == 1); break;         /* read back at the next start */
    case 1: stop = true; break;
    default: break;
    }
}

/* The machine's own option rows (slots 0 and 1, three each, while extra_rows is set) and the key hook that receives them. */
static void option_rows_hook(int slot, RrhkOptionRows *rows) {
    if (!extra_rows) return;
    for (int i = 0; i < 3; ++i) {
        /* 1.7.5: the first row of each slot names its own icon; the others get the generic one from the kit */
        if (i == 0) rrhk_option_row_icon(rows, EXTRA_KEY + slot * 3, RR_ICON_ROW_SPEED, "Machine row: %s", slot ? "B" : "A");
        else rrhk_option_row(rows, EXTRA_KEY + slot * 3 + i, "Machine row: %s", slot ? "B" : "A");
    }
}
static bool key_event(RrhkUi *ui, SDL_Scancode key, bool *running) {
    (void)ui; (void)running;
    if ((int)key < EXTRA_KEY || (int)key >= EXTRA_KEY + 6) return false;
    machine_key = (int)key;
    return true;
}

/* 1.7.7: a machine with no picture (pixels() NULL), then a 0 x 0 one, under each filter (D35: the CRT looks too; this machine has no
 * LCD screen, so six): no crash (xBR and Scale2x
 * read the picture), a black game area, then the picture again once the machine has one. `graphics_page`: the filter changed on the F3 page (a
 * machine with graphics options and a growing picture: no xBR nor Scale2x since 30 Nov 2026; it starts with a saved
 * xBR, which reads as sharp pixels and stays in the file), otherwise F3 cycles it. */
static bool graphics_page;
static int null_filter, null_checks;
static void next_filter(void) {
    /* the Filter row of the options' Graphics part (F3 walks the same looks there since D67; the row is the path checked here) */
    if (graphics_page) { rrhk_open_graphics(); key(SDL_SCANCODE_DOWN); key(SDL_SCANCODE_DOWN); key(SDL_SCANCODE_RETURN); key(SDL_SCANCODE_ESCAPE); }
    else key(SDL_SCANCODE_F3);
}
static void null_picture_script(void) {
    RrhkUi *ui = rrhk_ui();
    const int s = step++;
    if (s == 0) {
        memset(black_seen, 0, sizeof black_seen); black_wrong = 0;
        null_filter = ui->filter; no_picture = true;
        if (graphics_page) CHECK(ui->filter == 0 && ini(L"Test3D.Video", L"filter") == 1);
        return;
    }
    /* every look of F3 (G9: no LCD look here; on the F3 page no xBR nor Scale2x either), three presents or more each: NULL with the flat
     * screen, then 0 x 0 with the curved one */
    const int CYCLE = graphics_page ? LOOKS_3D : LOOKS_2D, FIRST = 4 * CYCLE + 1, SECOND = 8 * CYCLE + 2;
    if ((s >= 1 && s < FIRST) || (s > FIRST && s < SECOND)) { if ((s - (s > FIRST)) % 4 == 0) next_filter(); return; }
    if (s == FIRST || s == SECOND) {
        CHECK(ui->filter == null_filter);                       /* back to the first one */
        for (int f = 0; f < RR_FILTERS; ++f)
            if (f != RR_FILTER_LCD && f != (s == FIRST ? RR_FILTER_CRT_CURVED : RR_FILTER_CRT_FLAT)) CHECK(graphics_page && (f == 1 || f == 2) ? black_seen[f] == 0 : black_seen[f] > 0);
        CHECK(black_wrong == 0);
        rrhk_crt_curved_set(s == FIRST);
        memset(black_seen, 0, sizeof black_seen); black_wrong = 0;
        no_picture = false; zero_size = s == FIRST;
        if (s == SECOND) { null_checks = picture_checks; want_picture = true; }
        return;
    }
    if (s == SECOND + 3) { CHECK(picture_checks == null_checks + 1 && picture_ok); stop = true; }   /* the picture again */
}

/* 1.7.7 (HOST_KIT D30): Sync to display, without a display. The decision Auto and Locked make for given rates; the sound's
 * factor held within its bounds; a locked game's sound buffer neither grows nor runs dry over ten simulated minutes, also when
 * the refresh was measured 0.1 % off; then through the real loop with a stand-in refresh (RETRORECOMP_TEST_REFRESH_HZ): the
 * row cycles Auto, Locked, Free, Variable refresh and is kept, the game is paced by the present in play only (free in the menus,
 * under Tab and at max speed), its sound factor is machine / refresh while locked and exactly 1 otherwise. */
static void sync_pure_checks(void) {
    CHECK(rrhk_sync_decide(RRHK_SYNC_AUTO, 60.0, 59.9228));          /* Mega Drive, Master System on a 60 Hz screen */
    CHECK(rrhk_sync_decide(RRHK_SYNC_AUTO, 60.0, 60.0988));          /* NES, Super Nintendo */
    CHECK(rrhk_sync_decide(RRHK_SYNC_AUTO, 59.94, 59.7275));         /* Game Boy on a 59.94 Hz screen */
    CHECK(!rrhk_sync_decide(RRHK_SYNC_AUTO, 60.0, 59.1856));         /* Neo Geo: 1.4 %, beyond Auto */
    CHECK(rrhk_sync_decide(RRHK_SYNC_LOCKED, 60.0, 59.1856));        /* ... but within Locked's 3 % */
    CHECK(!rrhk_sync_decide(RRHK_SYNC_AUTO, 60.0, 50.0) && !rrhk_sync_decide(RRHK_SYNC_LOCKED, 60.0, 50.0));   /* PAL on 60 Hz */
    CHECK(!rrhk_sync_decide(RRHK_SYNC_AUTO, 144.0, 59.9228) && !rrhk_sync_decide(RRHK_SYNC_LOCKED, 144.0, 59.9228));
    CHECK(rrhk_sync_decide(RRHK_SYNC_AUTO, 50.0, 49.92));            /* an Amiga PAL game on a 50 Hz screen */
    CHECK(!rrhk_sync_decide(RRHK_SYNC_FREE, 60.0, 60.0) && !rrhk_sync_decide(RRHK_SYNC_VARIABLE, 60.0, 60.0));
    CHECK(!rrhk_sync_decide(RRHK_SYNC_AUTO, 0.0, 60.0) && !rrhk_sync_decide(RRHK_SYNC_AUTO, 60.0, 0.0));
    /* the factor: base clamped to 3 %, the fill's correction to 0.5 % */
    const double base = 59.9228 / 60.0;
    CHECK(SDL_fabs(rr_drc_ratio(base, 1000.0, 1000.0) - base) < 1e-12);
    CHECK(SDL_fabs(rr_drc_ratio(base, 0.0, 1000.0) - base * 1.005) < 1e-12);
    CHECK(SDL_fabs(rr_drc_ratio(base, 1e9, 1000.0) - base * 0.995) < 1e-12);
    CHECK(SDL_fabs(rr_drc_ratio(0.5, 1000.0, 1000.0) - 0.97) < 1e-12 && SDL_fabs(rr_drc_ratio(2.0, 1000.0, 1000.0) - 1.03) < 1e-12);
    for (int i = 0; i <= 100; ++i) {
        const double r = rr_drc_ratio(0.9 + i * 0.002, i * 50.0, 2500.0);
        CHECK(r >= 0.97 * 0.995 - 1e-12 && r <= 1.03 * 1.005 + 1e-12);
    }
    /* the resampler: continuous, its length follows the ratio */
    static int16_t in[48000 * 2], out[50000 * 2];
    for (int i = 0; i < 48000; ++i) in[2 * i] = in[2 * i + 1] = (int16_t)(10000.0 * SDL_sin(i * 0.01));
    RrDrcResampler r; memset(&r, 0, sizeof r);
    size_t total = 0;
    for (int block = 0; block < 60; ++block) total += rr_drc_resample(&r, in + block * 800 * 2, 800, 2, base, out, 50000 - total);
    CHECK(total >= 47937 && total <= 47939);                  /* 48000 x 0.99871 */
    memset(&r, 0, sizeof r);
    CHECK(rr_drc_resample(&r, in, 800, 2, 1.0, out, 50000) == 800 && out[2] == in[0] && out[4] == in[2]);   /* 1.0: a sample late, no change */
    /* closed loop: a locked game (one frame per refresh) makes 48000 / machine_hz frames of sound a frame, the device plays
     * 48000 / true_refresh; the factor is computed from the measured refresh. The buffer before each push stays near its target. */
    for (int trial = 0; trial < 2; ++trial) {
        const double machine = 59.9228, measured = 60.0, real = trial ? 59.94 : 60.0;   /* 2nd: the refresh measured 0.1 % off */
        const double target = 2000.0;
        double fill = target, made = 0.0, lowest = 1e9, highest = 0.0;
        RrDrcResampler loop; memset(&loop, 0, sizeof loop);
        for (int frame = 0; frame < 60 * 600; ++frame) {
            made += 48000.0 / machine;
            const size_t frames = (size_t)made; made -= (double)frames;
            static int16_t block[1000 * 2], stretched[1100 * 2];
            for (size_t i = 0; i < frames; ++i) block[2 * i] = block[2 * i + 1] = (int16_t)(frame + (int)i);
            fill += (double)rr_drc_resample(&loop, block, frames, 2, rr_drc_ratio(machine / measured, fill, target), stretched, 1100);
            fill -= 48000.0 / real;
            if (frame > 600) { if (fill < lowest) lowest = fill; if (fill > highest) highest = fill; }
        }
        CHECK(lowest > target * 0.5 && highest < target * 1.5);
        if (failures) fprintf(stderr, "  sync loop %d: fill %.1f .. %.1f\n", trial, lowest, highest);
    }
}

/* D54 (6 December 2026): « Real full screen: ON / OFF » (7 December 2026, OFF: borderless). The mode chosen for a game's rate among made-up lists of a
 * screen's modes (no display changes here); then the row, through the real loop: it cycles, is kept in [Interface] screen_rate for
 * every game of this PC, names its value, and in a hidden-window test run the window keeps its mode. */
static SDL_DisplayMode mode_of(int w, int h, int hz) { SDL_DisplayMode m; memset(&m, 0, sizeof m); m.w = w; m.h = h; m.refresh_rate = hz; m.format = SDL_PIXELFORMAT_RGB888; return m; }
static void refresh_pure_checks(void) {
    const SDL_DisplayMode desk60 = mode_of(1920, 1080, 60), desk144 = mode_of(1920, 1080, 144), desk120 = mode_of(1920, 1080, 120);
    const SDL_DisplayMode tv[] = { mode_of(1920, 1080, 60), mode_of(1920, 1080, 50), mode_of(1920, 1080, 24), mode_of(1280, 720, 50),
                                   mode_of(1280, 720, 60) };
    const SDL_DisplayMode pc[] = { mode_of(1920, 1080, 144), mode_of(1920, 1080, 120), mode_of(1920, 1080, 100), mode_of(1920, 1080, 60),
                                   mode_of(2560, 1440, 50) };
    const SDL_DisplayMode none[] = { mode_of(1920, 1080, 60), mode_of(1920, 1080, 75), mode_of(1280, 720, 50) };
    SDL_DisplayMode out;
    /* the desktop already fits: nothing changes (59.94 and 60 are one mode for SDL 2) */
    CHECK(rrhk_refresh_pick(tv, 5, &desk60, 60.0988, &out) == 0);          /* NES, Super Nintendo */
    CHECK(rrhk_refresh_pick(tv, 5, &desk60, 59.9228, &out) == 0);          /* Mega Drive, Master System */
    /* never twice the rate (Sync to display locks one frame per refresh): a 120 Hz desktop gets the game's 60 */
    out = mode_of(0, 0, 0);
    CHECK(rrhk_refresh_pick(pc, 5, &desk120, 59.9228, &out) == 1 && out.refresh_rate == 60);
    /* a PAL game on a 60 Hz television: its 50 Hz mode at the desktop's resolution, never the 720p one */
    out = mode_of(0, 0, 0);
    CHECK(rrhk_refresh_pick(tv, 5, &desk60, 50.0070, &out) == 1 && out.w == 1920 && out.h == 1080 && out.refresh_rate == 50);
    out = mode_of(0, 0, 0);
    CHECK(rrhk_refresh_pick(tv, 5, &desk60, 49.7015, &out) == 1 && out.refresh_rate == 50);     /* Mega Drive PAL: 0.6 % */
    /* a 144 Hz monitor: a 60 Hz game gets 60; a PAL game finds no 50 Hz at 1920x1080 (100 is not offered: twice its rate) */
    out = mode_of(0, 0, 0);
    CHECK(rrhk_refresh_pick(pc, 5, &desk144, 60.0988, &out) == 1 && out.refresh_rate == 60);
    CHECK(rrhk_refresh_pick(pc, 5, &desk144, 50.0070, &out) == -1);
    /* no such mode at the desktop's resolution: -1, the desktop's kept (the 50 Hz mode is 720p only) */
    CHECK(rrhk_refresh_pick(none, 3, &desk60, 50.0070, &out) == -1);
    CHECK(rrhk_refresh_pick(none, 3, &desk60, 59.7275, &out) == 0);        /* Game Boy: 0.5 % from 60, within Auto's gap */
    CHECK(rrhk_refresh_pick(none, 3, &desk60, 59.1856, &out) == -1);       /* Neo Geo: 1.4 %, beyond Auto: no 59 Hz mode here */
    CHECK(rrhk_refresh_pick(none, 3, &desk60, 57.5, &out) == -1);          /* 4 %: no mode */
    /* Windows reports a 59.94 Hz desktop as 59: it fits an NTSC game, never switched to 60 */
    const SDL_DisplayMode desk59 = mode_of(1920, 1080, 59);
    CHECK(rrhk_refresh_pick(tv, 5, &desk59, 59.9228, &out) == 0 && rrhk_refresh_pick(tv, 5, &desk59, 60.0988, &out) == 0);
    /* nothing to decide: no rate, no list */
    CHECK(rrhk_refresh_pick(tv, 5, &desk60, 0.0, &out) == 0 && rrhk_refresh_pick(NULL, 0, &desk60, 50.0, &out) == -1);
}
static void refresh_row_script(void) {
    RrhkUi *ui = rrhk_ui();
    switch (step++) {
    case 0:
        CHECK(!rrhk_refresh_game() && !strcmp(rrhk_refresh_value(), rr_tr("OFF")));
        ui->menu = RRHK_MENU_OPTIONS;
        option_to(RRHK_KEY_SCREEN_RATE);
        /* no note under the row, nor under Pad light (Arthur, 7 December 2026: a row that says what it does has none) */
        CHECK(rrhk_option_note(rrhk_option_index(RRHK_KEY_SCREEN_RATE)) == NULL);
        CHECK(rrhk_option_note(rrhk_option_index(RRHK_KEY_PAD_LIGHT)) == NULL);
        key(SDL_SCANCODE_RETURN);
        break;
    case 1: {   /* the game's, kept for every game of this PC; a hidden-window run keeps the desktop's mode */
        wchar_t value[16];
        rr_ini_get(L"Interface", L"screen_rate", L"", value, 16, rrhk_base_file());     /* this PC's base file */
        CHECK(rrhk_refresh_game() && !wcscmp(value, L"game") && !strcmp(rrhk_refresh_value(), rr_tr("ON")));
        CHECK(!(SDL_GetWindowFlags(rrhk_window()) & SDL_WINDOW_FULLSCREEN) || (SDL_GetWindowFlags(rrhk_window()) & SDL_WINDOW_FULLSCREEN_DESKTOP) == SDL_WINDOW_FULLSCREEN_DESKTOP);
        key(SDL_SCANCODE_RETURN);
        break;
    }
    case 2: {
        wchar_t value[16];
        rr_ini_get(L"Interface", L"screen_rate", L"", value, 16, rrhk_base_file());
        CHECK(!rrhk_refresh_game() && !wcscmp(value, L"desktop"));
        key(SDL_SCANCODE_RETURN);                       /* the game's again, read back by the next run */
        break;
    }
    case 3: ui->menu = 0; break;
    case 4: stop = true; break;
    default: break;
    }
}
static void refresh_row_again(void) {
    switch (step++) {
    case 0: CHECK(rrhk_refresh_game()); stop = true; break;
    default: break;
    }
}
/* D54, 7 December 2026 (Arthur saw « Keep 50 Hz? » stay past its 10 s): the question runs on the clock alone. The countdown first,
 * pure; then through the real loop: a question asked for 1.5 s says 2 s at once and goes back to the desktop's by itself (the row,
 * the base file, the notice) whatever else the loop does, a flood of events never holds an iteration back (the next one comes
 * with events still queued), and only a press made after the question answers it (not a repeat, not an event queued before). */
static void refresh_countdown_checks(void) {
    int shown = 0;
    CHECK(rrhk_refresh_countdown(5000, 0, &shown) == 0 && shown == 0);       /* nothing asked */
    CHECK(rrhk_refresh_countdown(0, 10000, &shown) == 10 && shown == 10);   /* said at once: 10 s */
    CHECK(rrhk_refresh_countdown(1, 10000, &shown) == 0);                   /* nothing new to say */
    CHECK(rrhk_refresh_countdown(999, 10000, &shown) == 0);
    CHECK(rrhk_refresh_countdown(1000, 10000, &shown) == 9 && shown == 9);
    CHECK(rrhk_refresh_countdown(9001, 10000, &shown) == 1);
    CHECK(rrhk_refresh_countdown(9999, 10000, &shown) == 0 && shown == 1);
    CHECK(rrhk_refresh_countdown(10000, 10000, &shown) == -1);              /* the time is up, to the millisecond */
    CHECK(rrhk_refresh_countdown(UINT64_C(1) << 40, 10000, &shown) == -1);  /* an iteration very late: up all the same */
    shown = 0;
    CHECK(rrhk_refresh_countdown(20000, 10000, &shown) == -1 && shown == 0); /* first seen after its end: back at once, never a count */
}
static Uint64 asked_at;
/* The gold of the question's plates (their top lines and text), in the band of the screen they take, in a frame being presented. */
static int count_question(SDL_Renderer *renderer) {
    int ox, oy, unit, count = 0;
    rr_menu_layout(renderer, &ox, &oy, &unit);
    for (int y = 70 * unit; y < 112 * unit; ++y)
        for (int x = 0; x < 256 * unit; x += 1) count += read_pixel(renderer, ox + x, oy + y) == 0xefc64fu;
    return count;
}
static void push_key(SDL_Scancode code, bool repeat) {     /* a real press, through SDL's queue and the next pump */
    SDL_Event event;
    memset(&event, 0, sizeof event);
    event.type = SDL_KEYDOWN; event.key.state = SDL_PRESSED; event.key.repeat = repeat ? 1 : 0;
    event.key.keysym.scancode = code; event.key.keysym.sym = SDL_GetKeyFromScancode(code);
    SDL_PushEvent(&event);
}
/* D54 after the review of 7 December 2026 (Arthur never saw « Keep 50 Hz? »): the question has its own plates in every presented
 * frame while it waits, its pixels are counted in the frame being presented; a press that comes through the pump before the question
 * was presented long enough is dropped (not an answer), a repeat is no answer, a fresh press keeps the mode and goes no further;
 * without one it goes back to the desktop's by itself, its time counted from the first frame that showed it. */
static int question_baseline;
static uint64_t question_frames;
static int question_display;
static Uint8 *key_state(void) { return (Uint8 *)SDL_GetKeyboardState(NULL); }
static void alt_key(SDL_Scancode code) {           /* a press with Alt held (Alt+F4, Alt+Enter) */
    SDL_Event event;
    memset(&event, 0, sizeof event);
    event.type = SDL_KEYDOWN; event.key.state = SDL_PRESSED; event.key.keysym.mod = KMOD_LALT;
    event.key.keysym.scancode = code; event.key.keysym.sym = SDL_GetKeyFromScancode(code);
    SDL_PushEvent(&event);
}
/* D54: a refusal by F4 or Alt+Enter is said with the display mode that key then gives: « Real full screen: OFF - <mode> ». */
static bool refusal_and_mode(const char *status) {
    const char *refused = rr_tr("Real full screen: OFF");
    const size_t length = strlen(refused);
    return !strncmp(status, refused, length) && !strncmp(status + length, " - ", 3) && status[length + 3] != 0;
}
static void refresh_confirm_script(void) {
    RrhkUi *ui = rrhk_ui();
    SDL_DisplayMode fifty;
    memset(&fifty, 0, sizeof fifty);
    fifty.w = 1920; fifty.h = 1080; fifty.refresh_rate = 50; fifty.format = SDL_PIXELFORMAT_RGB888;
    const SDL_Scancode held = ui->keys[0][A_CROSS];                     /* a key of the game's controls */
    const SDL_GameControllerButton cross = (SDL_GameControllerButton)ui->buttons[0][A_CROSS];      /* and its pad button */
    const uint16_t bit = (uint16_t)ui->machine->actions[A_CROSS].bit;
    switch (step++) {
    case 0:     /* the player chose « the game's » (the run before); the band without the question first */
        CHECK(rrhk_refresh_game() && !rrhk_refresh_asking() && held != SDL_SCANCODE_UNKNOWN && bit);
        want_question = true;
        break;
    case 1:     /* the mode set, the question asked; a key pressed during the black screen reaches the pump after it, and a game key
                 * is held down meanwhile */
        question_baseline = question_pixels;
        CHECK(question_baseline >= 0);
        rrhk_refresh_ask(&fifty, 6000);          /* longer than the 1.5 s gate */
        asked_at = SDL_GetTicks64();
        push_key(SDL_SCANCODE_RETURN, false);
        key_state()[held] = 1;
        question_frames = frames;
        want_question = true;
        break;
    case 2:     /* drawn in the frame that was presented, the early press dropped; the machine waits (no input reaches it) */
        CHECK(question_pixels > question_baseline + 200);
        CHECK(rrhk_refresh_asking() && !rrhk_refresh_answerable());
        CHECK(frames == question_frames);
        break;
    case 3:     /* seen long enough: answerable (three presented frames and 1.5 s); a modifier alone and a repeat are no answer */
        if (!rrhk_refresh_answerable()) {
            if (SDL_GetTicks64() - asked_at > 5000) { CHECK(0); stop = true; } else step = 3;
            break;
        }
        CHECK(SDL_GetTicks64() - asked_at >= 1500 && frames == question_frames);
        push_key(SDL_SCANCODE_LSHIFT, false);
        push_key(SDL_SCANCODE_RETURN, true);
        break;
    case 4:
        CHECK(rrhk_refresh_asking() && frames == question_frames);
        push_key(SDL_SCANCODE_RETURN, false);    /* a fresh press: kept */
        break;
    case 5: {   /* kept under the new key; the machine runs again, but the key held through the question is not the game's */
        wchar_t value[16];
        rr_ini_get(L"Interface", L"screen_rate_seen", L"", value, 16, rrhk_base_file());
        CHECK(!rrhk_refresh_asking() && !wcscmp(value, L"1920x1080@50") && !strcmp(ui->status, rr_tr("Real full screen: ON, kept")));
        CHECK(rrhk_refresh_game());
        break;
    }
    case 6:
        CHECK(frames > question_frames && !(last_pad[0] & bit));
        key_state()[held] = 0;                    /* let go */
        break;
    case 7:
        key_state()[held] = 1;                    /* pressed again: the game's */
        break;
    case 8:     /* the key is the game's again; next, a pad button answers and is held through the end of the question */
        CHECK((last_pad[0] & bit) != 0);
        key_state()[held] = 0;
        rrhk_refresh_ask(&fifty, 6000);
        asked_at = SDL_GetTicks64();
        break;
    case 9:
        if (!rrhk_refresh_answerable()) {
            if (SDL_GetTicks64() - asked_at > 5000) { CHECK(0); stop = true; } else step = 9;
            break;
        }
        button(cross, true);                      /* a fresh press of the pad: kept */
        break;
    case 10: CHECK(!rrhk_refresh_asking() && rrhk_refresh_game()); break;
    case 11:                                       /* the machine runs, but the button held through the answer is not the game's */
        CHECK(!rrhk_action_held(0, A_CROSS));         /* nor the readers of a held button (rrhk_action_held) */
        CHECK(frames > question_frames && !(last_pad[0] & bit));
        button(cross, false);
        break;
    case 12: CHECK(!rrhk_action_held(0, A_CROSS)); button(cross, true); break;   /* let go; pressed again: the game's */
    case 13:
        CHECK(rrhk_action_held(0, A_CROSS));          /* the readers of a held button (N64 sticks, sessions) see it again */
        CHECK((last_pad[0] & bit) != 0);
        button(cross, false);
        rrhk_refresh_ask(&fifty, 1500);           /* asked again, never answered */
        asked_at = SDL_GetTicks64();
        break;
    case 14: {  /* back to the desktop's by itself, 1.5 s after the first frame that showed it */
        const Uint64 now = SDL_GetTicks64();
        if (rrhk_refresh_asking()) {
            if (now - asked_at > 8000) { CHECK(0); stop = true; } else step = 14;
            break;
        }
        wchar_t value[16];
        rr_ini_get(L"Interface", L"screen_rate", L"", value, 16, rrhk_base_file());
        CHECK(now - asked_at >= 1500 && !rrhk_refresh_game() && !wcscmp(value, L"desktop"));
        CHECK(!strcmp(ui->status, rr_tr("No key pressed: back to borderless")));
        want_question = true;
        break;
    }
    case 15:    /* the plates are gone with the question; asked once more, Escape means « the desktop's, now », says so, goes on */
        CHECK(question_pixels <= question_baseline + 20);
        rrhk_refresh_cycle();
        CHECK(rrhk_refresh_game());
        rrhk_refresh_ask(&fifty, 10000);
        push_key(SDL_SCANCODE_ESCAPE, false);
        break;
    case 16:
        CHECK(!rrhk_refresh_asking() && !rrhk_refresh_game());
        CHECK(!strcmp(ui->status, rr_tr("Real full screen: OFF")));
        CHECK(ui->menu == RRHK_MENU_QUIT);       /* and Escape did what it always does */
        ui->menu = 0;
        rrhk_refresh_cycle();                     /* Alt+F4: refused, and nothing else on the way out (no display mode cycled) */
        rrhk_refresh_ask(&fifty, 10000);
        question_display = ui->fullscreen;
        alt_key(SDL_SCANCODE_F4);
        break;
    case 17:
        CHECK(!rrhk_refresh_asking() && !rrhk_refresh_game() && ui->fullscreen == question_display);
        rrhk_refresh_cycle();                     /* F4: refused, then the display mode as always */
        rrhk_refresh_ask(&fifty, 10000);
        push_key(SDL_SCANCODE_F4, false);
        break;
    case 18:
        CHECK(!rrhk_refresh_asking() && !rrhk_refresh_game() && ui->fullscreen != question_display);
        CHECK(refusal_and_mode(ui->status));      /* the refusal said, then the mode F4 gave (the fourth review's R1) */
        rrhk_refresh_cycle();                     /* Alt+Enter: refused, then back to the window as always */
        rrhk_refresh_ask(&fifty, 10000);
        alt_key(SDL_SCANCODE_RETURN);
        break;
    case 19: {
        CHECK(!rrhk_refresh_asking() && !rrhk_refresh_game() && ui->fullscreen == 0);
        CHECK(refusal_and_mode(ui->status));      /* and after Alt+Enter */
        /* a frame the player cannot see (hidden, minimised, without the keyboard) is not counted as showing the question */
        SDL_Renderer *renderer = SDL_GetRenderer(rrhk_window());
        rrhk_refresh_ask(&fifty, 10000);
        for (int i = 0; i < 5; ++i) { rrhk_refresh_draw(renderer); rrhk_refresh_presented(false); }
        CHECK(rrhk_refresh_seen_frames() == 0 && !rrhk_refresh_answerable());
        rrhk_refresh_draw(renderer); rrhk_refresh_presented(true);
        CHECK(rrhk_refresh_seen_frames() == 1);
        stop = true;
        break;
    }
    default: break;
    }
}

/* D55 (the lead's decision of 7 December 2026, after Arthur's X68000 Pinball where M muted the sound): in play on a computer whose
 * keyboard holds the game's controls, the bare M, ` and Tab are the computer's (every key no control takes reaches it) and the kit's
 * are Ctrl+M, Ctrl+` and Ctrl+Tab held; in a menu, where the guest reads no key, the bare M mutes as before; a console keeps the bare
 * keys. */
static bool bare_computer;
static void hold_key_with(SDL_Scancode code, Uint16 mod, bool down) {
    SDL_Event event;
    memset(&event, 0, sizeof event);
    event.type = down ? SDL_KEYDOWN : SDL_KEYUP; event.key.state = down ? SDL_PRESSED : SDL_RELEASED;
    event.key.keysym.scancode = code; event.key.keysym.sym = SDL_GetKeyFromScancode(code); event.key.keysym.mod = mod;
    SDL_PushEvent(&event);
}
static void bare_keys_script(void) {
    RrhkUi *ui = rrhk_ui();
    switch (step++) {
    case 0:
        CHECK(!rrhk_sound_muted() && !ui->max_speed && !ui->fast_hold && ui->menu == 0);
        key(SDL_SCANCODE_M); key(SDL_SCANCODE_GRAVE); hold_key(SDL_SCANCODE_TAB, true);
        break;
    case 1:
        CHECK(rrhk_sound_muted() == !bare_computer && (ui->max_speed != 0) == !bare_computer && (ui->fast_hold != 0) == !bare_computer);
        hold_key(SDL_SCANCODE_TAB, false);
        if (!bare_computer) { key(SDL_SCANCODE_M); key(SDL_SCANCODE_GRAVE); }      /* as they were */
        break;
    case 2:     /* with Ctrl: the kit's on a computer and on a console alike */
        CHECK(!rrhk_sound_muted() && !ui->max_speed && !ui->fast_hold);
        key_with(SDL_SCANCODE_M, KMOD_LCTRL); key_with(SDL_SCANCODE_GRAVE, KMOD_LCTRL); hold_key_with(SDL_SCANCODE_TAB, KMOD_LCTRL, true);
        break;
    case 3:
        CHECK(rrhk_sound_muted() && ui->max_speed != 0 && ui->fast_hold != 0);
        hold_key_with(SDL_SCANCODE_TAB, KMOD_LCTRL, false);
        key_with(SDL_SCANCODE_M, KMOD_LCTRL); key_with(SDL_SCANCODE_GRAVE, KMOD_LCTRL);      /* as they were */
        break;
    case 4: CHECK(!rrhk_sound_muted() && !ui->max_speed && !ui->fast_hold); ui->menu = RRHK_MENU_OPTIONS; key(SDL_SCANCODE_M); break;
    case 5: CHECK(rrhk_sound_muted()); key(SDL_SCANCODE_M); break;
    case 6: CHECK(!rrhk_sound_muted()); ui->menu = 0; stop = true; break;
    default: break;
    }
}

static void set_env(const char *name, const char *value);
static void refresh(const char *hz) { set_env("RETRORECOMP_TEST_REFRESH_HZ", hz); rrhk_sync.remeasure = true; }
static bool quick_seen;
static int quick_waits;
static void sync_script(void) {
    RrhkUi *ui = rrhk_ui();
    if (rrhk_sync.quick_presents > 0) quick_seen = true;
    switch (step++) {
    case 0:     /* Auto, the stand-in screen at 60.06 Hz, a 60 Hz machine: locked, its sound by 60 / 60.06 in play */
        CHECK(rrhk_sync.active && rrhk_sync.mode == RRHK_SYNC_AUTO);
        break;
    case 3:
        CHECK(rrhk_sync.lock && SDL_fabs(rrhk_sync.refresh_hz - 60.06) < 1e-9 && SDL_fabs(rrhk_audio_base() - 60.0 / 60.06) < 1e-12);
        ui->menu = RRHK_MENU_OPTIONS;          /* a menu: free, the factor 1, and no present waits (hostkit_menu_pace) */
        break;
    case 5:
        CHECK(rrhk_sync.lock && rrhk_audio_base() == 1.0 && !rrhk_sync.vsync);
        ui->menu = 0;
        break;
    case 7:
        CHECK(rrhk_audio_base() != 1.0 && rrhk_sync.vsync);
        ui->max_speed = 1;                     /* max speed: free */
        break;
    case 9:
        CHECK(rrhk_audio_base() == 1.0);
        ui->max_speed = 0;
        quick_seen = false; quick_waits = 0;
        break;
    case 11:
        /* A present that does not wait is held to 105 %. SDL's software renderer sleeps 16 ms once the kit has asked for vsync again (the
         * menu and max speed above turned it off): its own wait is turned off here behind the kit's back. A frame drawn slower than half a refresh (a loaded PC: suite 34 on
         * 4 December 2026 ran beside other jobs) counts as a present that waited, so the script waits up to two seconds for one
         * present that did not, since the lock came back. */
        SDL_RenderSetVSync(SDL_GetRenderer(rrhk_window()), 0);
        if (!quick_seen && ++quick_waits < 120) { --step; break; }
        CHECK(rrhk_audio_base() != 1.0 && quick_seen);
        refresh("144");                        /* another display, 144 Hz: Auto is free, and says why */
        break;
    case 13: {
        CHECK(!rrhk_sync.lock && rrhk_audio_base() == 1.0 && rrhk_sync.why && !strcmp(rrhk_sync.why, "far"));
        char value[48]; rrhk_sync_value(value, sizeof value);
        CHECK(!strcmp(value, "Auto (free)"));
        refresh("61.5");                       /* 2.5 %: Auto free, Locked locks */
        break;
    }
    case 15:
        CHECK(!rrhk_sync.lock);
        ui->menu = RRHK_MENU_OPTIONS;
        option_to(RRHK_KEY_SYNC);
        key(SDL_SCANCODE_RETURN);
        break;
    case 18: {  /* Locked, kept; named once measured */
        CHECK(rrhk_sync.mode == RRHK_SYNC_LOCKED && ini(L"Test3D.Video", L"sync") == RRHK_SYNC_LOCKED && rrhk_sync.lock);
        CHECK(strstr(ui->status, "61.50 Hz") && strstr(ui->status, "60.00 Hz") && strstr(ui->status, "+2.50 %"));
        char value[48]; rrhk_sync_value(value, sizeof value);
        CHECK(!strcmp(value, "Locked"));
        key(SDL_SCANCODE_RETURN);
        break;
    }
    case 21:    /* Free: the game's own clock, vsync off */
        CHECK(rrhk_sync.mode == RRHK_SYNC_FREE && !rrhk_sync.lock && !rrhk_sync.vsync && rrhk_audio_base() == 1.0);
        CHECK(strstr(ui->status, "60.00 Hz") != NULL);
        key(SDL_SCANCODE_RETURN);
        break;
    case 24:    /* Variable refresh: free, vsync off; on Windows the next start opens Direct3D 12 */
        CHECK(rrhk_sync.mode == RRHK_SYNC_VARIABLE && !rrhk_sync.lock && !rrhk_sync.vsync && ini(L"Test3D.Video", L"sync") == 3);
        ui->menu = 0; stop = true;          /* the machine runs again and ends the run */
        break;
    default: break;
    }
}
static void sync_again(void) {
    switch (step++) {
    case 0:
        CHECK(rrhk_sync.mode == RRHK_SYNC_VARIABLE && !rrhk_sync.lock);
#ifdef _WIN32
        CHECK(SDL_GetHint(SDL_HINT_RENDER_DRIVER) && !strcmp(SDL_GetHint(SDL_HINT_RENDER_DRIVER), "direct3d12"));
#endif
        rrhk_sync_next();                      /* back to Auto for the runs after this one */
        CHECK(rrhk_sync.mode == RRHK_SYNC_AUTO && ini(L"Test3D.Video", L"sync") == 0);
        break;
    case 2: stop = true; break;
    default: break;
    }
}

static void smaller_script(void) {
    if (step < RR_MENU_LOOKS) {        /* F3 to the plain upload (no Scale2x, no xBR, no scanlines, no look): up to a whole cycle (G9) */
        ++step;
        if (rrhk_ui()->filter != 0) key(SDL_SCANCODE_F3);
        return;
    }
    switch (step++ - RR_MENU_LOOKS + 6) {
    case 6: CHECK(rrhk_ui()->filter == 0); want_picture = true; want_digest = true; break;
    case 9:
        CHECK(picture_ok);                            /* the visible corners: green at the top left, red at the bottom right */
        CHECK(frame_digest != 0 && blue_seen == 0);   /* nothing past the visible rectangle reached the window */
        stop = true;
        break;
    }
}


/* D53 (6 December 2026): Rewind. The machine's state is its frame counter, its save image a counter the script changes (the game
 * « writes its save »). Off by default (no ring); turned on, a copy every 6 frames; held, the counter goes back; let go, it goes on
 * from there, with the side effects back on; a save write is a wall the rewind does not cross; no row on a machine without the
 * flag (the other scripts' machines). */
static uint32_t rewind_save_image;
static uint64_t rewind_mark, rewind_low;
static int rewind_bound_calls;
static size_t rewind_bound(void) { ++rewind_bound_calls; return sizeof(uint64_t); }
static size_t rewind_snap_save(void *buffer, size_t capacity) {
    if (capacity < sizeof(uint64_t)) return 0;
    memcpy(buffer, &frames, sizeof(uint64_t));
    return sizeof(uint64_t);
}
static bool rewind_snap_load(const void *buffer, size_t size) {
    if (size != sizeof(uint64_t)) return false;
    memcpy(&frames, buffer, sizeof(uint64_t));
    return true;
}
static size_t rewind_session_save(void *out, size_t capacity) {
    if (out && capacity >= sizeof rewind_save_image) memcpy(out, &rewind_save_image, sizeof rewind_save_image);
    return sizeof rewind_save_image;
}
static void rewind_side_effects(bool allowed) { rewind_effects = allowed; }
static void rewind_script(void) {
    RrhkUi *ui = rrhk_ui();
    const int s = step++;
    if (s == 1) {
        CHECK(rrhk_rewind_offered() && !rrhk_rewind_on());              /* offered, off by default */
        CHECK(rewind_bound_calls == 0);                                  /* off, nothing runs: no copy's size asked */
        rrhk_rewind_cycle();
        CHECK(rrhk_rewind_on() && !strcmp(rrhk_rewind_value(), "30 s") && ini(L"Test3D.Options", L"rewind") == 30);
    } else if (s == 80) {
        rewind_mark = frames; ui->rewind_hold = 1;                       /* Backspace held */
    } else if (s > 81 && s < 100) {
        CHECK(!rewind_effects);                                          /* silent, no side effects while it goes back */
    } else if (s == 100) {
        CHECK(frames + 6 < rewind_mark);                                 /* it went back */
        ui->rewind_hold = 0; rewind_mark = frames;
    } else if (s == 103) {
        CHECK(rewind_effects && frames > rewind_mark);                   /* let go: on from there, side effects back */
    } else if (s == 120) {
        ++rewind_save_image; rewind_mark = frames;                       /* the game writes its save */
    } else if (s == 160) {
        ui->rewind_hold = 1; rewind_low = frames;
    } else if (s > 160 && s < 230) {
        if (frames < rewind_low) rewind_low = frames;
    } else if (s == 230) {
        CHECK(rewind_low + 12 < rewind_mark + 40 && rewind_low >= rewind_mark);   /* back, but never before the save */
        ui->rewind_hold = 0;
        rrhk_rewind_cycle(); CHECK(!strcmp(rrhk_rewind_value(), "1 min"));
    } else if (s == 240) {
        ui->max_speed = 1;                                               /* no copy is taken at 500 % */
    } else if (s == 250) {
        ++rewind_save_image; rewind_mark = frames;                       /* the game saves during max speed */
    } else if (s == 260) {
        ui->max_speed = 0; ui->rewind_hold = 1; rewind_low = frames;    /* and the hold begins before the next copy */
    } else if (s > 260 && s < 300) {
        if (frames < rewind_low) rewind_low = frames;
        CHECK(!rewind_effects || s == 261);
    } else if (s == 300) {
        CHECK(rewind_low >= rewind_mark);                                /* the wall holds: read when the hold began */
        ui->rewind_hold = 0;
    } else if (s == 310) {
        rrhk_rewind_cycle(); CHECK(!rrhk_rewind_on() && ini(L"Test3D.Options", L"rewind") == 0);
        rrhk_rewind_cycle(); CHECK(rrhk_rewind_on());
    } else if (s == 360) {
        ui->rewind_hold = 1;                                             /* held, then the window closes */
    } else if (s == 366) {
        CHECK(!rewind_effects);
        stop = true;
    }
}
/* M1: a game whose save memory changes at every copy (battery RAM as work memory): rewind goes off by itself, never crossing a wall
 * (one burst of REWIND_LONG copies). */
static void rewind_work_memory_script(void) {
    const int s = step++;
    if (s == 1) { rrhk_rewind_cycle(); CHECK(rrhk_rewind_on()); }
    else if (s > 1 && s < 260) ++rewind_save_image;
    else if (s == 260) {
        CHECK(!rrhk_rewind_on() && !strcmp(rrhk_rewind_value(), "Not with this game"));
        rrhk_rewind_cycle(); CHECK(!rrhk_rewind_on());               /* the row cannot turn it back on in this run */
        rrhk_ui()->status[0] = 0; rrhk_rewind_refused();
        CHECK(!strcmp(rrhk_ui()->status, "This game writes its save all the time: no rewind"));
        stop = true;
    }
}
/* The second review's point 4: a save written over a second (a serial EEPROM: the image changes at ten copies in a row) is one
 * save, rewind stays on and stops at it; saves that keep beginning (every fourth copy) turn it off. */
static void rewind_burst_script(void) {
    RrhkUi *ui = rrhk_ui();
    const int s = step++;
    if (s == 1) { rrhk_rewind_cycle(); CHECK(rrhk_rewind_on()); }
    else if (s >= 60 && s < 120) { ++rewind_save_image; rewind_mark = frames; }   /* one second of EEPROM writes */
    else if (s == 200) { CHECK(rrhk_rewind_on()); ui->rewind_hold = 1; rewind_low = frames; }
    else if (s > 200 && s < 300) { if (frames < rewind_low) rewind_low = frames; }
    else if (s == 300) {
        CHECK(rewind_low >= rewind_mark && rewind_low < rewind_mark + 40);   /* back to the end of that save, not before it */
        if (failures) fprintf(stderr, "  burst: low %llu, save ended %llu\n", (unsigned long long)rewind_low, (unsigned long long)rewind_mark);
        ui->rewind_hold = 0;
    } else if (s > 310 && s < 700 && s % 24 == 0) ++rewind_save_image;   /* a save every 24 frames */
    else if (s == 700) {
        CHECK(!rrhk_rewind_on() && !strcmp(rrhk_rewind_value(), "Not with this game"));
        stop = true;
    }
}
static size_t rewind_no_bound(void) { return 0; }
/* GitHub issue 48: Rewind given a key and a button while it is off. Each press says so once, with the way as the pages name it; nothing is
 * turned on, nothing rewinds, no copy is asked for. */
static const char *refused_way;             /* the notice expected of this run */
static void rewind_refused_script(void) {
    RrhkUi *ui = rrhk_ui();
    const int s = step++;
    SDL_Event event;
    if (s == 1) { CHECK(rrhk_rewind_offered() && !rrhk_rewind_on()); ui->status[0] = 0; key(SDL_SCANCODE_BACKSPACE); }
    else if (s == 2) {
        CHECK(!strcmp(ui->status, refused_way) && !ui->rewind_hold);
        if (strcmp(ui->status, refused_way)) fprintf(stderr, "  said \"%s\", not \"%s\"\n", ui->status, refused_way);
        ui->status[0] = 0;
        SDL_zero(event);                     /* the key held: its repeats say nothing more */
        event.type = SDL_KEYDOWN; event.key.state = SDL_PRESSED; event.key.repeat = 1; event.key.keysym.scancode = SDL_SCANCODE_BACKSPACE;
        SDL_PushEvent(&event);
    } else if (s == 3) { CHECK(!ui->status[0]); axis(SDL_CONTROLLER_AXIS_TRIGGERLEFT, 32767); }
    else if (s == 6) { CHECK(!strcmp(ui->status, refused_way) && !ui->rewind_hold && !ui->max_speed); ui->status[0] = 0; }
    else if (s == 12) { CHECK(!ui->status[0]); axis(SDL_CONTROLLER_AXIS_TRIGGERLEFT, -32768); }      /* held: said once */
    else if (s == 14) axis(SDL_CONTROLLER_AXIS_TRIGGERLEFT, 32767);
    else if (s == 17) { CHECK(!strcmp(ui->status, refused_way)); ui->status[0] = 0; axis(SDL_CONTROLLER_AXIS_TRIGGERLEFT, -32768); }
    else if (s == 19) { key(SDL_SCANCODE_F1); axis(SDL_CONTROLLER_AXIS_TRIGGERLEFT, 32767); }
    else if (s == 22) { CHECK(ui->menu == RRHK_MENU_HELP && !ui->status[0]); key(SDL_SCANCODE_ESCAPE); }            /* pulled in a menu */
    else if (s == 25) { CHECK(!ui->menu && !ui->status[0]); axis(SDL_CONTROLLER_AXIS_TRIGGERLEFT, -32768); }       /* no press in play */
    else if (s == 27) {
        /* in a match: Rewind and Fast forward are not there, Max speed is the host's; nothing begins and no button is hidden */
        rrhk_session_on = true;
        rrhk_speed_combos();
        axis(SDL_CONTROLLER_AXIS_TRIGGERLEFT, 32767); SDL_PumpEvents();
        rrhk_session_on = false;
    } else if (s == 30) {
        ui->status[0] = 0; rrhk_session_on = true; rrhk_rewind_refused(); rrhk_session_on = false;
        CHECK(!strcmp(ui->status, rr_tr("Not during a multiplayer game")));
        axis(SDL_CONTROLLER_AXIS_TRIGGERLEFT, -32768);
        CHECK(rewind_bound_calls == 0 && ini(L"Test3D.Options", L"rewind") <= 0 && !rrhk_rewind_on());
        /* on: the press rewinds, and says nothing of the sort */
        rrhk_rewind_cycle(); CHECK(rrhk_rewind_on()); ui->status[0] = 0; rrhk_rewind_refused(); CHECK(!ui->status[0]);
        rrhk_rewind_cycle(); rrhk_rewind_cycle(); CHECK(!rrhk_rewind_on());
        stop = true;
    }
}
/* The same with Rewind on L1, which the game has: a press is the game's and says nothing. Select + L1 is no press of the game: it says so.
 * In a match the pace combinations ask the same question (rrhk_combo_may_speak). */
static bool own_speaks;
static void rewind_own_button_script(void) {
    RrhkUi *ui = rrhk_ui();
    const int s = step++;
    if (s == 1) {
        CHECK(ui->buttons[0][A_L1] == SDL_CONTROLLER_BUTTON_LEFTSHOULDER && !rrhk_rewind_on());
        CHECK(rrhk_combo_may_speak(RRHK_COMBO_REWIND) == own_speaks);
        CHECK(rrhk_combo_may_speak(RRHK_COMBO_FAST));      /* R2: this machine has nothing on it */
        ui->status[0] = 0;
        if (own_speaks) button(SDL_CONTROLLER_BUTTON_BACK, true);
        button(SDL_CONTROLLER_BUTTON_LEFTSHOULDER, true);
    } else if (s == 5) {
        CHECK(!strcmp(ui->status, own_speaks ? refused_way : "") && !ui->rewind_hold);
        if (strcmp(ui->status, own_speaks ? refused_way : "")) fprintf(stderr, "  said \"%s\"\n", ui->status);
        pad_hold(SDL_CONTROLLER_BUTTON_BACK, SDL_CONTROLLER_BUTTON_LEFTSHOULDER, false);
    } else if (s == 8) stop = true;
}
static void rewind_nothing_script(void) {      /* a build without a copy (a bound of 0): turned on, it says « Not with this game » */
    const int s = step++;
    if (s == 1) {
        CHECK(rrhk_rewind_offered() && !rrhk_rewind_on());
        rrhk_rewind_cycle();
        CHECK(!rrhk_rewind_on() && !strcmp(rrhk_rewind_value(), "Not with this game") && ini(L"Test3D.Options", L"rewind") == 0);
        rrhk_rewind_refused(); CHECK(!strcmp(rrhk_ui()->status, "Rewind: Not with this game"));
    } else if (s == 3) stop = true;
}
static void (*script)(void);
static void frame_start(void *window, void *renderer) { (void)window; (void)renderer; if (script) script(); }

static RrhkMachine full = {
    .ini_section = L"Test3D", .console_name = "Test 3D", .table_players = 2, .players = players,
    .actions = actions, .action_count = ACTIONS, .up = A_UP, .down = A_DOWN, .left = A_LEFT, .right = A_RIGHT, .start = A_START,
    .max_width = BASE_W, .max_height = BASE_H, .frame_seconds = 1.0 / 60.0,
    .reset = reset, .run_frame = run_frame, .pause = pause_machine, .pixels = pixels,
    .visible_width = width, .visible_height = height, .raster_height = base_height, .display_width = base_width,
    .audio = audio, .interpreted = zero, .audio_interpreted = zero, .help_rows = help_rows,
    .frame_start = frame_start, .before_present = before_present, .option_rows = option_rows_hook, .key_event = key_event,
    .analog_sticks = 2, .script_axes = script_axes,
    .gfx_options = options, .gfx_option_count = 2, .gfx_apply = gfx_apply,
    .pixel_pitch = width, .rumble = true, .native_caption = RRHK_CORE_CAPTION,
    .host_media = 1 + A_DISC, .media_count = media_count, .media_current = media_current, .media_select = media_select};
static const RrhkMachine *current = &full;
const RrhkMachine *rrhk_adapter(void) { return current; }

static void set_env(const char *name, const char *value) {
#ifdef _WIN32
    _putenv_s(name, value);
#else
    if (value[0]) setenv(name, value, 1); else unsetenv(name);
#endif
}

static void begin(void (*next)(void)) { script = next; step = 0; stop = false; apply_count = 0; }

/* Arthur, 7 December 2026: every way through the looks follows F3's one table (retro_menu.h), in both directions where it has
 * two: F3 itself, the options' Filter row (F3 Filter, or the graphics page's Filter), the « CRT style » row, whose styles come in
 * the order F3 meets them (light, soft, sharp, Hyllian, arcade), and on a handheld the « LCD style » row (the soft screen, the real one,
 * then the grid). On a 2D machine, a handheld with an LCD screen and a 3D machine with a graphics page (F3 opens it there). The
 * walk expected is worked out here from the table and the machine; each run ends where it began. */
static const RrhkMachine *order_machine;
typedef struct { int kind, row, dir, moves; } OrderPhase;     /* kind 0: the F3 key, 1: a Filter row, 2: the CRT style row, 3: that
                                                               * row again, to the style the run began with (F3 changed it), 4: the
                                                               * LCD style row */
static OrderPhase order_phases[8];
static int order_count, order_at, order_move, order_look, order_style, order_lcd, order_looks_seen, order_styles_seen;
static int order_start_filter, order_start_style, order_start_lcd;
static bool order_curved;             /* « Curved screen » for the whole run: F3 meets that form alone (30 December 2026) */
static bool order_offered(int filter) {
    if (filter == RR_FILTER_CRT_FLAT || filter == RR_FILTER_CRT_CURVED) return (filter == RR_FILTER_CRT_CURVED) == order_curved;
    if (filter == RR_FILTER_LCD) return order_machine->lcd_screen;
    return !(order_machine->gfx_option_count > 0 && (filter == 1 || filter == 2));   /* no xBR nor Scale2x with a graphics page */
}
static int order_next_look(int look, int dir) {
    do look = (look + (dir < 0 ? RR_MENU_LOOKS - 1 : 1)) % RR_MENU_LOOKS; while (!order_offered(rr_menu_look_filter(look)));
    return look;
}
static int order_next_in(const int *order, int count, int style, int dir) {
    int at = 0;
    while (at < count - 1 && order[at] != style) ++at;
    return order[(at + (dir < 0 ? count - 1 : 1)) % count];
}
static int order_next_style(int style, int dir) {
    static const int order[RR_CRT_STYLES] = {RR_CRT_LIGHT, RR_CRT_SOFT, RR_CRT_SHARP, RR_CRT_HYLLIAN, RR_CRT_ARCADE};   /* 16 December 2026 */
    return order_next_in(order, RR_CRT_STYLES, style, dir);
}
static int order_next_lcd(int style, int dir) {
    static const int order[RR_LCD_STYLES] = {RR_LCD_SOFT, RR_LCD_REAL, RR_LCD_GRID, RR_LCD_SAMEBOY, RR_LCD_GBC};
    return order_next_in(order, RR_LCD_STYLES, style, dir);
}
static void look_order_script(void) {
    RrhkUi *ui = rrhk_ui();
    const int s = step++;
    if (s == 0) {
        int offered = 0;
        for (int look = 0; look < RR_MENU_LOOKS; ++look) offered += order_offered(rr_menu_look_filter(look));
        const bool page = order_machine->gfx_option_count > 0;
        const int filter_row = page ? RRHK_KEY_GFX_ROW + rrhk_graphics_rows() - 4 : SDL_SCANCODE_F3;
        const int style_row = page ? filter_row + 1 : RRHK_KEY_CRT_STYLE;
        CHECK(ui->filter == 0);
        rrhk_crt_curved_set(order_curved);
        order_count = 0;
        if (!page) order_phases[order_count++] = (OrderPhase){0, 0, 1, offered};
        order_phases[order_count++] = (OrderPhase){1, filter_row, 1, offered};
        if (page) order_phases[order_count++] = (OrderPhase){1, filter_row, -1, offered};   /* a 2D row only goes on */
        order_phases[order_count++] = (OrderPhase){2, style_row, 1, RR_CRT_STYLES};
        if (page) order_phases[order_count++] = (OrderPhase){2, style_row, -1, RR_CRT_STYLES};
        order_phases[order_count++] = (OrderPhase){3, style_row, 1, 0};
        if (order_machine->lcd_screen) order_phases[order_count++] = (OrderPhase){4, RRHK_KEY_LCD_STYLE, 1, RR_LCD_STYLES};
        order_at = 0; order_move = -1; order_looks_seen = order_styles_seen = 0;
        order_start_filter = ui->filter; order_start_style = ui->crt_style; order_start_lcd = ui->lcd_style;
        if (ui->menu) key(SDL_SCANCODE_ESCAPE);
        return;
    }
    if (order_at >= order_count) {
        int moves = 0;
        for (int i = 0; i < order_count; ++i) moves += order_phases[i].moves;
        CHECK(ui->menu == 0 && order_looks_seen + order_styles_seen == moves);     /* every move was checked */
        CHECK(rrhk_crt_curved() == order_curved && ini(L"Test3D.Video", L"crt_curved") == order_curved);     /* F3 never changed it */
        rrhk_crt_curved_set(false);
        CHECK(ui->filter == order_start_filter && ui->crt_style == order_start_style && ui->lcd_style == order_start_lcd);
        stop = true;
        return;
    }
    OrderPhase *phase = &order_phases[order_at];
    if (order_move > 0) {           /* what the last move gave */
        const int filter = rr_menu_look_filter(order_look), style = rr_menu_look_style(order_look);
        bool ok;
        if (phase->kind == 4) ok = ui->lcd_style == order_lcd && ini(L"Test3D.Video", L"lcd_style") == order_lcd;
        else if (phase->kind >= 2) ok = ui->crt_style == order_style && ini(L"Test3D.Video", L"crt_style") == order_style;
        else ok = ui->filter == filter && (style < 0 || (filter == RR_FILTER_LCD ? ui->lcd_style : ui->crt_style) == style);
        CHECK(ok);
        if (!ok) fprintf(stderr, "look order: phase %d move %d: filter %d crt %d lcd %d, expected look %d (filter %d style %d) crt %d lcd %d\n",
                         order_at, order_move, ui->filter, ui->crt_style, ui->lcd_style, order_look, filter, style, order_style, order_lcd);
        if (phase->kind >= 2) ++order_styles_seen; else ++order_looks_seen;
    }
    if (order_move < 0) {           /* the phase's start: the F3 key in play, or the options list on the row */
        order_look = rr_menu_look_at(ui->filter, ui->crt_style, ui->lcd_style); order_style = ui->crt_style; order_lcd = ui->lcd_style;
        if (phase->kind == 3)
            for (int style = order_style; style != order_start_style && phase->moves < RR_CRT_STYLES; style = order_next_style(style, 1)) ++phase->moves;
        if (phase->kind == 0) { if (ui->menu) key(SDL_SCANCODE_ESCAPE); }
        else {
            /* a style row acts on its own kind of look only */
            if (phase->kind >= 2) ui->filter = phase->kind == 4 ? RR_FILTER_LCD : order_curved ? RR_FILTER_CRT_CURVED : RR_FILTER_CRT_FLAT;
            ui->menu = RRHK_MENU_OPTIONS; option_to(phase->row);
        }
        order_move = 0;
        return;
    }
    if (order_move == phase->moves) {   /* a whole cycle, back where it began (the runs after this one keep their looks) */
        if (ui->menu) key(SDL_SCANCODE_ESCAPE);
        if (phase->kind >= 2) ui->filter = order_start_filter;
        ++order_at; order_move = -1;
        return;
    }
    if (phase->kind == 4) order_lcd = order_next_lcd(order_lcd, phase->dir);
    else if (phase->kind >= 2) order_style = order_next_style(order_style, phase->dir);
    else {
        order_look = order_next_look(order_look, phase->dir);
        const int style = rr_menu_look_style(order_look);
        if (style >= 0 && rr_menu_look_filter(order_look) == RR_FILTER_LCD) order_lcd = style;
        else if (style >= 0) order_style = style;
    }
    if (phase->kind == 0) { CHECK(ui->menu == 0); key(SDL_SCANCODE_F3); }
    else key(phase->dir < 0 ? SDL_SCANCODE_MINUS : SDL_SCANCODE_RETURN);
    ++order_move;
}

/* Arthur, 30 December 2026: a row that sets a look the filter does not show is greyed. It keeps its place (the list never changes its length),
 * Up and Down pass over it, and nothing acts on it: a key, the pad, a click, a finger. F3 pressed on such a row takes the selection to Filter.
 * And « Curved screen »: the other form of the look shown, at once; F3 keeps it, and it is kept while no CRT look is shown. Run on a 2D
 * machine, a handheld and the 3D machine (order_machine). */
static int rows_total, rows_wait, rows_at, rows_look;
static int rows_state[6];
static const int rows_looks[4] = {0, RR_FILTER_CRT_FLAT, RR_FILTER_CRT_CURVED, RR_FILTER_LCD};
static void rows_keep(void) {
    RrhkUi *ui = rrhk_ui();
    rows_state[0] = ui->filter; rows_state[1] = ui->crt_style; rows_state[2] = ui->crt_picture; rows_state[3] = ui->crt_mask;
    rows_state[4] = ui->lcd_style; rows_state[5] = rrhk_crt_curved();
}
static bool rows_kept(void) { int was[6]; memcpy(was, rows_state, sizeof was); rows_keep(); return !memcmp(was, rows_state, sizeof was); }
static bool row_greyed_when(int row_key, int filter) {
    const bool crt = filter == RR_FILTER_CRT_FLAT || filter == RR_FILTER_CRT_CURVED;
    const int gfx = order_machine->gfx_option_count > 0 ? RRHK_KEY_GFX_ROW + rrhk_graphics_rows() - 4 : -1000;
    if (row_key == RRHK_KEY_CRT_CURVED || row_key == RRHK_KEY_CRT_STYLE || row_key == RRHK_KEY_CRT_MASK || row_key == gfx + 1 || row_key == gfx + 2) return !crt;
    return row_key == RRHK_KEY_LCD_STYLE && filter != RR_FILTER_LCD;
}
static void look_rows_script(void) {
    RrhkUi *ui = rrhk_ui();
    const bool page = order_machine->gfx_option_count > 0;
    const int filter_row = page ? RRHK_KEY_GFX_ROW + rrhk_graphics_rows() - 4 : SDL_SCANCODE_F3, style_row = page ? filter_row + 1 : RRHK_KEY_CRT_STYLE;
    const int looks = order_machine->lcd_screen ? 4 : 3;
    if (rows_wait && --rows_wait) return;
    rows_wait = 2;
    switch (step++) {
    case 0:
        CHECK(ui->filter == 0 && !rrhk_crt_curved());
        ui->crt_style = 0; ui->menu = RRHK_MENU_OPTIONS; rrhk_option_select(0);
        rows_total = rrhk_option_count(); rows_look = 0; rows_at = 0;
        CHECK(rrhk_option_index(RRHK_KEY_CRT_CURVED) == rrhk_option_index(filter_row) + 1);
        CHECK((rrhk_option_index(RRHK_KEY_LCD_STYLE) >= 0) == order_machine->lcd_screen);
        break;
    case 1: {   /* each kind of look: the same rows, those of the other kinds greyed */
        int greyed = 0;
        ui->filter = rows_looks[rows_look];
        CHECK(rrhk_option_count() == rows_total);
        for (int r = 0; r < rows_total; ++r) { CHECK(rrhk_option_idle(r) == row_greyed_when(rrhk_option_key(r), ui->filter)); greyed += rrhk_option_idle(r); }
        CHECK(greyed == (rows_look == 0 ? 3 + page + order_machine->lcd_screen : rows_look == 3 ? 3 : (int)order_machine->lcd_screen));
        rrhk_option_select(0); rows_at = 0;
        key(SDL_SCANCODE_DOWN);
        break;
    }
    case 2: case 3: {   /* one press, one row that acts, down the whole list and back up */
        const int way = step == 3 ? 1 : -1;
        rows_wait = 1;
        do rows_at = (rows_at + rows_total + way) % rows_total; while (row_greyed_when(rrhk_option_key(rows_at), ui->filter));
        CHECK(rrhk_option_selected() == rows_at);
        if (rows_at) { --step; key(way > 0 ? SDL_SCANCODE_DOWN : SDL_SCANCODE_UP); }
        else if (way > 0) key(SDL_SCANCODE_UP);
        else if (++rows_look < looks) step = 1;
        break;
    }
    case 4:     /* nothing acts on a greyed row: chosen by force, then Enter, minus, plus and A; the selection is Filter's, whose value stays too */
        ui->filter = 0; rows_keep(); rows_at = 0;
        rrhk_option_select(rrhk_option_index(style_row)); key(SDL_SCANCODE_RETURN); break;
    case 5: case 6: case 7: case 8: {
        static const SDL_Scancode presses[4] = {SDL_SCANCODE_MINUS, SDL_SCANCODE_EQUALS, SDL_SCANCODE_RETURN, SDL_SCANCODE_RETURN};
        static const int rows[4] = {RRHK_KEY_CRT_CURVED, RRHK_KEY_CRT_MASK, 0, RRHK_KEY_LCD_STYLE};
        const int at = step - 6, on = rrhk_option_index(rows[at] ? rows[at] : style_row);
        CHECK(rows_kept() && rrhk_option_selected_key() == filter_row);
        rrhk_option_select(on >= 0 ? on : rrhk_option_index(style_row));
        if (at == 2) button(SDL_CONTROLLER_BUTTON_A, true); else key(presses[at]);
        break;
    }
    case 9: button(SDL_CONTROLLER_BUTTON_A, false); CHECK(rows_kept() && rrhk_option_selected_key() == filter_row); rows_wait = 4; break;
    case 10: case 11: {      /* a click, then a finger, on the greyed row right under Filter: it is no place, and the menu stays */
        int x, y, below, ox, oy, unit;
        CHECK(rows_kept() && ui->menu == RRHK_MENU_OPTIONS && rrhk_option_selected_key() == filter_row);
        CHECK(!hot_place(true, rrhk_option_index(RRHK_KEY_CRT_CURVED), &x, &below) && hot_place(true, rrhk_option_index(filter_row), &x, &y));
        rr_menu_shown_layout(&ox, &oy, &unit);
        below = y + RR_MENU_LINE * unit;
        CHECK(rr_menu_hot_at(x, below) == NULL);
        if (step == 11) click(x + 40 * unit, below + unit); else tap(x + 40 * unit, below + unit);
        rows_wait = 4;
        break;
    }
    case 12:    /* F3 on the CRT style row, from the last CRT look to a look of another kind: the selection goes to Filter */
        CHECK(rows_kept() && ui->menu == RRHK_MENU_OPTIONS && rrhk_option_selected_key() == filter_row);
        ui->filter = RR_FILTER_CRT_FLAT; ui->crt_style = RR_CRT_ARCADE;
        rrhk_option_select(rrhk_option_index(style_row)); key(SDL_SCANCODE_F3); break;
    case 13:
        CHECK(ui->filter == (order_machine->lcd_screen ? RR_FILTER_LCD : 0) && rrhk_option_selected_key() == filter_row);
        /* Curved screen, on the CRT look Sharp: the other form of the same style, at once, both kept */
        ui->filter = RR_FILTER_CRT_FLAT; ui->crt_style = RR_CRT_SHARP;
        CHECK(!strcmp(option_text(RRHK_KEY_CRT_CURVED), "Curved screen: OFF"));
        option_to(RRHK_KEY_CRT_CURVED); key(SDL_SCANCODE_RETURN); break;
    case 14:
        CHECK(ui->filter == RR_FILTER_CRT_CURVED && ui->crt_style == RR_CRT_SHARP && !strcmp(ui->status, "Curved screen: ON"));
        CHECK(ini(L"Test3D.Video", L"filter") == RR_FILTER_CRT_CURVED && ini(L"Test3D.Video", L"crt_curved") == 1);
        CHECK(rrhk_option_selected_key() == RRHK_KEY_CRT_CURVED && !strcmp(option_text(RRHK_KEY_CRT_CURVED), "Curved screen: ON"));
        CHECK(strstr(option_text(filter_row), "Filter: CRT") && !strstr(option_text(filter_row), "Filter: CRT "));
        key(SDL_SCANCODE_ESCAPE); break;
    case 15: key(SDL_SCANCODE_F3); break;
    case 16: CHECK(ui->filter == RR_FILTER_CRT_CURVED && ui->crt_style == RR_CRT_HYLLIAN && !strcmp(ui->status, "CRT - Hyllian")); rows_at = 0; key(SDL_SCANCODE_F3); break;
    case 17:    /* round to the first CRT look again: never flat, and the form kept in between */
        CHECK(ui->filter != RR_FILTER_CRT_FLAT && rrhk_crt_curved() && ini(L"Test3D.Video", L"crt_curved") == 1);
        if (ui->filter == 0) ++rows_at;
        if (!(rows_at && ui->filter == RR_FILTER_CRT_CURVED) && step < 100) { --step; key(SDL_SCANCODE_F3); break; }
        CHECK(rows_at == 1 && ui->crt_style == RR_CRT_LIGHT);
        ui->menu = RRHK_MENU_OPTIONS; option_to(RRHK_KEY_CRT_CURVED); key(SDL_SCANCODE_RETURN); break;
    case 18:
        CHECK(ui->filter == RR_FILTER_CRT_FLAT && ui->crt_style == RR_CRT_LIGHT && ini(L"Test3D.Video", L"filter") == RR_FILTER_CRT_FLAT && ini(L"Test3D.Video", L"crt_curved") == 0);
        CHECK(!strcmp(ui->status, "Curved screen: OFF"));
        rrhk_option_select(0); key(SDL_SCANCODE_ESCAPE);
        ui->filter = 0; ui->crt_style = 0; ui->lcd_style = 0;
        break;
    case 19: stop = true; break;
    default: break;
    }
}
/* What the file says when a game starts, 1.15.6's with no crt_curved: its curved look stays curved, its flat one flat, another look starts
 * flat. The filter's own number wins over crt_curved (an older game may have changed it since). saved_*: the file, -1 no such key. */
static int saved_filter, saved_curved, saved_wait;
static bool saved_form;
static void saved_curve_script(void) {
    RrhkUi *ui = rrhk_ui();
    if (saved_wait && --saved_wait) return;
    saved_wait = 2;
    switch (step++) {
    case 0:
        CHECK(ui->filter == saved_filter && rrhk_crt_curved() == saved_form);
        CHECK(ini(L"Test3D.Video", L"filter") == saved_filter && ini(L"Test3D.Video", L"crt_curved") == (saved_curved < 0 ? -1000 : saved_curved));     /* read, not written */
        key(SDL_SCANCODE_F3); saved_wait = 3;
        break;
    case 1:     /* F3 to the next CRT look, past the others where there are some: the same form; an older game reads it in filter */
        if (!rrhk_crt_shown()) { --step; key(SDL_SCANCODE_F3); break; }
        CHECK(ui->filter == (saved_form ? RR_FILTER_CRT_CURVED : RR_FILTER_CRT_FLAT) && ini(L"Test3D.Video", L"filter") == ui->filter);
        CHECK((ini(L"Test3D.Video", L"crt_curved") == 1) == saved_form);
        stop = true;
        break;
    default: break;
    }
}
static bool saved_none(const wchar_t *file) {      /* as rr_ini_erase (game_options.h), which only the kit's options.c may include */
#ifdef _WIN32
    return rr_ini_set(L"Test3D.Video", L"crt_curved", NULL, file) != 0;
#else
    return rr_ini_set(L"Test3D.Video", L"crt_curved", L"", file) != 0;
#endif
}
static void saved_curve_run(const RrhkMachine *m, int filter, int curved, bool form) {
    wchar_t text[8];
    const wchar_t *file = rrhk_ui()->ini_file;
    swprintf(text, 8, L"%d", filter); CHECK(rr_ini_set(L"Test3D.Video", L"filter", text, file));
    swprintf(text, 8, L"%d", curved);
    CHECK(curved < 0 ? saved_none(file) : rr_ini_set(L"Test3D.Video", L"crt_curved", text, file));
    CHECK(rr_ini_set(L"Test3D.Video", L"crt_style", L"2", file));       /* arcade: the next look leaves the CRT looks */
    saved_filter = filter; saved_curved = curved; saved_form = form; saved_wait = 3;
    begin(saved_curve_script);
    CHECK(rrhk_main(m, "Capabilities", 2) == 0 && stop);
}

/* 13 December 2026 (Arthur): a direction held in a menu moves once, then again after a short delay at a comfortable pace: an arrow
 * key, the D-pad and the left stick. Nothing else repeats: not A, not Left/Right on a page whose Left and Right turn the F2 ring,
 * not while a binding is being captured, and a stick at rest (or drifting) presses nothing. Times are waited for real. */
static int held_part, held_wait, held_row, held_style, held_menu;
static Uint64 held_from;
/* the rows moved by a press held since held_from: one at once, one after 350 ms, then every 100 ms, and every 50 ms after the eighth (never
 * for a value), read every 25 ms. The script drives the repeat's clock (rrhk_test_clock), so the PC's speed is nowhere in it. */
static int held_moves(long long ms, bool value) {
    if (ms < 350) return 1;
    return ms <= 1050 || value ? 2 + (int)((ms - 350) / 100) : 9 + (int)((ms - 1050) / 50);
}
static bool held_paced_as(int rows, bool value) {
    const long long ms = (long long)(rrhk_test_clock - held_from);
    return rows >= held_moves(ms - 75, value) && rows <= held_moves(ms + 25, value);
}
static bool held_paced(int rows) { return held_paced_as(rows, false); }
static int held_shake;
/* D65: the size where the script is (the window's pair, or the full screen's) */
#define FIT_W (ui->fit_w[ui->fullscreen != 0])
#define FIT_H (ui->fit_h[ui->fullscreen != 0])
#define FIT_KEY_W (ui->fullscreen ? L"fit_width" : L"fit_window_width")
#define FIT_KEY_H (ui->fullscreen ? L"fit_height" : L"fit_window_height")
static void held_script(void) {
    RrhkUi *ui = rrhk_ui();
    const int s = step++;
    if (s == 0) { rrhk_test_clock = 100000; held_part = 0; held_wait = 0; ui->menu = RRHK_MENU_OPTIONS; rrhk_option_select(0); ui->filter = RR_FILTER_CRT_FLAT; return; }      /* a CRT look: no row is greyed, one move is one row */
    rrhk_test_clock += 25;                     /* each turn of the loop is 25 ms of the repeat's own clock, however busy the PC is */
    if (held_wait > 0) { --held_wait; return; }
    switch (held_part++) {
    case 0:     /* the arrow key, held: one move at once */
        CHECK(rrhk_option_selected() == 0);
        hold_key(SDL_SCANCODE_DOWN, true); held_from = rrhk_test_clock; held_wait = 4; return;
    case 1:     /* ~100 ms: still one */
        CHECK(rrhk_option_selected() == 1); held_wait = 4; return;
    case 2:     /* ~200 ms: still one, the delay holds */
        CHECK(rrhk_option_selected() == 1); held_wait = 40; return;
    case 3:     /* ~1.2 s more: several, at a comfortable pace (not one a frame) */
        held_row = rrhk_option_selected();
        CHECK(held_paced(held_row) && held_row >= 5);
        hold_key(SDL_SCANCODE_DOWN, false); held_wait = 2; return;
    case 4:     /* let go: it stays */
        held_row = rrhk_option_selected(); held_wait = 24; return;
    case 5:
        CHECK(rrhk_option_selected() == held_row);
        rrhk_option_select(0);
        button(SDL_CONTROLLER_BUTTON_DPAD_DOWN, true); held_from = rrhk_test_clock; held_wait = 4; return;
    case 6:     /* the D-pad: the same */
        CHECK(rrhk_option_selected() == 1); held_wait = 40; return;
    case 7:
        CHECK(held_paced(rrhk_option_selected()) && rrhk_option_selected() >= 5);
        button(SDL_CONTROLLER_BUTTON_DPAD_DOWN, false); held_wait = 2; return;
    case 8: held_row = rrhk_option_selected(); held_wait = 24; return;
    case 9:
        CHECK(rrhk_option_selected() == held_row);
        rrhk_option_select(0);
        axis(SDL_CONTROLLER_AXIS_LEFTY, 8000); held_wait = 24; return;      /* a drifting stick */
    case 10:
        CHECK(rrhk_option_selected() == 0);
        axis(SDL_CONTROLLER_AXIS_LEFTY, 30000); held_from = rrhk_test_clock; held_wait = 4; return;
    case 11:    /* the stick pushed: one move, as a D-pad press */
        CHECK(rrhk_option_selected() == 1); held_wait = 40; return;
    case 12:
        CHECK(held_paced(rrhk_option_selected()) && rrhk_option_selected() >= 5);
        axis(SDL_CONTROLLER_AXIS_LEFTY, 0); held_wait = 2; return;
    case 13: held_row = rrhk_option_selected(); held_wait = 24; return;
    case 14:
        CHECK(rrhk_option_selected() == held_row);
        /* A held: the row changes once, never again */
        ui->menu = RRHK_MENU_OPTIONS; option_to(RRHK_KEY_CRT_STYLE); held_wait = 2; return;
    case 15:
        held_style = ui->crt_style;
        button(SDL_CONTROLLER_BUTTON_A, true); held_wait = 48; return;
    case 16:
        CHECK(ui->crt_style == rr_menu_style_step(held_style, 1, 0, RR_CRT_STYLES));
        button(SDL_CONTROLLER_BUTTON_A, false);
        /* « CRT mask » (26 December 2026): its row acts with a CRT look only, greyed otherwise; Enter takes the next size, kept */
        ui->filter = 0;
        CHECK(ui->crt_mask == RRHK_CRT_MASK_FIRST && rrhk_option_index(RRHK_KEY_CRT_MASK) > 0 && rrhk_option_idle(rrhk_option_index(RRHK_KEY_CRT_MASK)));
        ui->filter = RR_FILTER_CRT_FLAT;
        option_to(RRHK_KEY_CRT_MASK); key(SDL_SCANCODE_RETURN); held_wait = 2; return;
    case 17:
        CHECK(ui->crt_mask == RR_CRT_MASK_GAME && ini(L"Test3D.Video", L"crt_mask") == RR_CRT_MASK_GAME);
        CHECK(!strcmp(rrhk_crt_mask_name(ui->crt_mask), "Game pixels"));
        rrhk_crt_mask_next(1);
        CHECK(ui->crt_mask == RR_CRT_MASK_SCREEN && ini(L"Test3D.Video", L"crt_mask") == RR_CRT_MASK_SCREEN);
        /* « Touch pad » (27 December 2026): its row is there where the pad is drawn on the screen only; Enter takes the stick, kept */
        CHECK(rrhk_drawn_pad == RRHK_NO_WINDOW && rrhk_option_index(RRHK_KEY_TOUCH_STICK) < 0);
        rrhk_drawn_pad = true;
        CHECK(rrhk_touch_ways() == RRHK_WAYS_CROSS && rrhk_option_index(RRHK_KEY_TOUCH_STICK) >= 0);
        option_to(RRHK_KEY_TOUCH_STICK); key(SDL_SCANCODE_RETURN); held_wait = 2; return;
    case 18:    /* Right held on the options list: it turns the F2 ring once */
        CHECK(rrhk_touch_ways() == RRHK_WAYS_STICK && ini(L"Test3D.Video", L"touch_stick") == 1);
        rrhk_touch_ways_next(); CHECK(rrhk_touch_ways() == RRHK_WAYS_CROSS && ini(L"Test3D.Video", L"touch_stick") == 0);
        rrhk_drawn_pad = RRHK_NO_WINDOW; rrhk_option_select(0);
        held_menu = ui->menu;
        button(SDL_CONTROLLER_BUTTON_DPAD_RIGHT, true); held_wait = 4; return;
    case 19:
        CHECK(ui->menu != held_menu);
        held_menu = ui->menu; held_wait = 40; return;
    case 20:
        CHECK(ui->menu == held_menu);
        button(SDL_CONTROLLER_BUTTON_DPAD_RIGHT, false); held_wait = 2; return;
    case 21:    /* a binding capture: the stick held presses nothing, and nothing repeats */
        ui->menu = RRHK_MENU_CONTROLS; ui->gamepad_page = 0; ui->row = 1; ui->capturing = 1; held_row = ui->row;
        axis(SDL_CONTROLLER_AXIS_LEFTY, 30000); held_wait = 40; return;
    case 22:
        CHECK(ui->row == held_row && ui->capturing == 1);
        ui->capturing = 0; held_wait = 24; return;       /* still held when the capture ends: nothing either */
    case 23:
        CHECK(ui->row == held_row);
        axis(SDL_CONTROLLER_AXIS_LEFTY, 0); held_wait = 2; return;
    case 24:    /* the stick's presses are the menus' alone: no button of the pad is seen held, during nor after */
        ui->menu = RRHK_MENU_OPTIONS; rrhk_option_select(0);
        axis(SDL_CONTROLLER_AXIS_LEFTY, 30000); held_wait = 30; return;
    case 25: {
        unsigned mask = 0;
        CHECK(rrhk_option_selected() >= 2);
        CHECK(rrhk_pad_mask(0, &mask) ? mask == 0 : true);
        axis(SDL_CONTROLLER_AXIS_LEFTY, 0); held_wait = 4; return;
    }
    case 26: {
        unsigned mask = 0;
        CHECK(rrhk_pad_mask(0, &mask) ? mask == 0 : true);
        button(SDL_CONTROLLER_BUTTON_DPAD_DOWN, true); held_wait = 30; return;      /* the D-pad itself is */
    }
    case 27: {
        unsigned mask = 0;
        CHECK(rrhk_pad_mask(0, &mask) && mask == 1u << SDL_CONTROLLER_BUTTON_DPAD_DOWN);
        hc_focus(SDL_WINDOWEVENT_FOCUS_LOST); held_wait = 2; return;
    }
    case 28:    /* the focus lost with the D-pad held: nothing moves, nor when it comes back, until it is let go */
        held_row = rrhk_option_selected(); held_wait = 24; return;
    case 29:
        CHECK(rrhk_option_selected() == held_row);
        hc_focus(SDL_WINDOWEVENT_FOCUS_GAINED); held_wait = 24; return;
    case 30:
        CHECK(rrhk_option_selected() == held_row);
        button(SDL_CONTROLLER_BUTTON_DPAD_DOWN, false);
        rrhk_option_select(0); axis(SDL_CONTROLLER_AXIS_LEFTY, 30000); held_wait = 24; return;
    case 31:    /* the same with the stick, and pushed another way while another window has the focus */
        CHECK(rrhk_option_selected() >= 1);
        hc_focus(SDL_WINDOWEVENT_FOCUS_LOST); held_wait = 2; return;
    case 32: held_row = rrhk_option_selected(); held_wait = 24; return;
    case 33:
        CHECK(rrhk_option_selected() == held_row);
        axis(SDL_CONTROLLER_AXIS_LEFTY, -30000); held_wait = 24; return;
    case 34:
        CHECK(rrhk_option_selected() == held_row);
        hc_focus(SDL_WINDOWEVENT_FOCUS_GAINED); held_wait = 24; return;
    case 35:
        CHECK(rrhk_option_selected() == held_row);
        axis(SDL_CONTROLLER_AXIS_LEFTY, 0); held_wait = 4; return;
    case 36:    /* a diagonal that shakes around 45 degrees stays the direction first taken */
        ui->menu = RRHK_MENU_OPTIONS; rrhk_option_select(0); held_menu = ui->menu; held_shake = 0;
        axis(SDL_CONTROLLER_AXIS_LEFTY, 26000); held_from = rrhk_test_clock; held_wait = 2; return;
    case 37:
        axis(SDL_CONTROLLER_AXIS_LEFTX, held_shake % 2 ? 24500 : 27500);
        if (++held_shake < 8) { --held_part; held_wait = 1; return; }
        held_wait = 1; return;
    case 38:
        CHECK(ui->menu == held_menu);
        CHECK(held_paced(rrhk_option_selected()));      /* one press and its repeats, no more: the time is read, a busy PC is slower */
        axis(SDL_CONTROLLER_AXIS_LEFTY, 4000); axis(SDL_CONTROLLER_AXIS_LEFTX, 30000); held_wait = 4; return;
    case 39:    /* pushed frankly to the side: the other direction, at once */
        CHECK(ui->menu != held_menu);
        axis(SDL_CONTROLLER_AXIS_LEFTX, 0); axis(SDL_CONTROLLER_AXIS_LEFTY, 0); held_wait = 4; return;
    case 40:    /* « Keep this mode? » asked over a held direction: only a fresh press answers it */
        ui->menu = RRHK_MENU_OPTIONS; rrhk_option_select(0);
        button(SDL_CONTROLLER_BUTTON_DPAD_DOWN, true); held_wait = 4; return;
    case 41: {
        SDL_DisplayMode mode;
        CHECK(SDL_GetDesktopDisplayMode(0, &mode) == 0);
        rrhk_refresh_ask(&mode, 60000); held_wait = 60; return;
    }
    case 42:    /* (answerable after a while on the screen, in real time: the repeats go on meanwhile and after) */
        if (!rrhk_refresh_answerable()) { --held_part; SDL_Delay(5); return; }
        if (held_shake != -1) { held_shake = -1; held_wait = 60; --held_part; return; }
        CHECK(rrhk_refresh_asking());
        button(SDL_CONTROLLER_BUTTON_DPAD_DOWN, false); held_wait = 2; return;
    case 43:
        button(SDL_CONTROLLER_BUTTON_A, true); held_wait = 2; return;
    case 44:
        CHECK(!rrhk_refresh_asking());
        button(SDL_CONTROLLER_BUTTON_A, false); held_wait = 2; return;
    case 45:    /* D65's bar: Right held grows the width, as each press does */
        rrhk_fit_open(); ui->menu = RRHK_MENU_FIT; held_row = FIT_W; held_from = rrhk_test_clock;
        held_style = ini(L"Test3D.Video", FIT_KEY_W);
        button(SDL_CONTROLLER_BUTTON_DPAD_RIGHT, true); held_wait = 40; return;
    case 46:    /* ... and is written once, let go */
        CHECK(held_paced_as(FIT_W - held_row, true) && FIT_W - held_row >= 5 && rrhk_fit_held());
        CHECK(ini(L"Test3D.Video", FIT_KEY_W) == held_style);
        button(SDL_CONTROLLER_BUTTON_DPAD_RIGHT, false); held_wait = 2; return;
    case 47:
        CHECK(!rrhk_fit_held() && ini(L"Test3D.Video", FIT_KEY_W) == FIT_W);
        button(SDL_CONTROLLER_BUTTON_DPAD_RIGHT, true); held_wait = 2; return;
    case 48:    /* the bar left with the direction still held: written too */
        key(SDL_SCANCODE_ESCAPE); held_wait = 3; return;
    case 49:
        CHECK(ui->menu == RRHK_MENU_OPTIONS && ini(L"Test3D.Video", FIT_KEY_W) == FIT_W);
        button(SDL_CONTROLLER_BUTTON_DPAD_RIGHT, false);
        rrhk_fit_open(); rrhk_fit_key(SDL_SCANCODE_DOWN); rrhk_fit_key(SDL_SCANCODE_DOWN); rrhk_fit_key(SDL_SCANCODE_DOWN); held_wait = 2; return;
    case 50:    /* held on the two buttons: the second one, and it stays there */
        CHECK(rrhk_fit_selected() == 4); held_shake = 0;
        button(SDL_CONTROLLER_BUTTON_DPAD_RIGHT, true); held_wait = 2; return;
    case 51:
        CHECK(rrhk_fit_selected() == 5);
        if (++held_shake < 30) { --held_part; held_wait = 1; return; }
        button(SDL_CONTROLLER_BUTTON_DPAD_RIGHT, false); rrhk_fit_key(SDL_SCANCODE_RETURN); held_wait = 2; return;
    case 52:    /* held on « Settings »: this game's own, once, never back and forth */
        CHECK(FIT_W == 100 && FIT_H == 100);
        CHECK(rrhk_profile_switch_offered() && !rrhk_profile_switch_on()); held_shake = 0;
        for (int i = 0; i < 5 && rrhk_fit_selected(); ++i) rrhk_fit_key(SDL_SCANCODE_UP);
        CHECK(rrhk_fit_selected() == 0);
        button(SDL_CONTROLLER_BUTTON_DPAD_RIGHT, true); held_wait = 2; return;
    case 53:
        CHECK(rrhk_profile_switch_on() && ui->menu == RRHK_MENU_FIT);
        if (++held_shake < 30) { --held_part; held_wait = 1; return; }
        button(SDL_CONTROLLER_BUTTON_DPAD_RIGHT, false); held_wait = 2; return;
    case 54: button(SDL_CONTROLLER_BUTTON_DPAD_RIGHT, true); held_wait = 2; return;
    case 55:
        CHECK(!rrhk_profile_switch_on());
        button(SDL_CONTROLLER_BUTTON_DPAD_RIGHT, false); held_wait = 2; return;
    default:
        rrhk_test_clock = 0; ui->menu = 0; stop = true; return;
    }
}

/* D65 (Arthur, 13 December 2026): « Fit the picture ». Its row of the options opens the bar; width and height apart, held at their limits, saved; the
 * one rectangle follows, about the same centre; « Frame on this screen » takes a letterbox off at once, both values alike, nothing lit
 * cut, and nothing moves when the picture changes afterwards; a black screen, a title alone on black and a picture with nothing to
 * gain change nothing; Normal size puts both back; the bar closes to its row. A wide output (16:9) is asked of the measure itself. */
static SDL_Rect fit_base;
static void lit_box(int left, int top, int right, int bottom) {     /* the plain machine's picture: black, lit inside the box */
    const int w = width(), h = height(), pitch = w;
    for (int y = 0; y < h; ++y) for (int x = 0; x < w; ++x)
        picture[y * pitch + x] = x >= left && x < w - right && y >= top && y < h - bottom ? 0xff4080c0u : 0xff000000u;
}
static void fit_to(int selected) { for (int i = 0; i < 7 && rrhk_fit_selected() != selected && rrhk_fit_selected() != 4 && rrhk_fit_selected() != 5; ++i) rrhk_fit_key(SDL_SCANCODE_DOWN); }
static int fit_frames;
/* D68: [Test3D.Frame] g<hash of « capabilities »> in the base file is « w h ww wh », 0 0 for a pair never framed (-1: no key) */
static int shared_w, shared_h, framed_w;
static Uint64 said_at;
static wchar_t frame_text[64];
static wchar_t frame_key[64];
static const wchar_t *game_frame_key(void) { if (!frame_key[0]) CHECK(rrhk_game_key(frame_key, 64)); return frame_key; }
static bool frame_entry_is(int fw, int fh, int ww, int wh) {
    wchar_t value[64];
    rr_ini_get(L"Test3D.Frame", game_frame_key(), L"", value, 64, rrhk_base_read_file());
    if (fw < 0) return !value[0] || !wcscmp(value, L"0 0 0 0");      /* no framing: no entry, or « 0 0 0 0 » once cleared */
    swprintf(frame_text, 64, L"%d %d %d %d", fw, fh, ww, wh);
    return !wcscmp(value, frame_text);
}
/* the pair the player is in framed at its size now, the other not */
static bool frame_entry_now(void) {
    const RrhkUi *ui = rrhk_ui();
    return ui->fullscreen ? frame_entry_is(ui->fit_w[1], ui->fit_h[1], 0, 0) : frame_entry_is(0, 0, ui->fit_w[0], ui->fit_h[0]);
}
static SDL_Scancode kept_key;
static void fit_script(void) {
    RrhkUi *ui = rrhk_ui();
    SDL_Renderer *renderer = SDL_GetRenderer(rrhk_window());
    const SDL_Rect now = rrhk_game_rect(renderer);
    const int w = width(), h = height();
    switch (step++) {
    case 0: CHECK(FIT_W == 100 && FIT_H == 100); fit_base = now; hub_to("options"); key(SDL_SCANCODE_RETURN); break;
    case 1:       /* the row: Graphics, after the display rows; Enter opens the bar, the size is set there */
        CHECK(ui->menu == RRHK_MENU_OPTIONS && rrhk_option_index(RRHK_KEY_FIT) == rrhk_option_index(RRHK_KEY_SCREEN_RATE) + 1);
        CHECK(rrhk_option_part(rrhk_option_index(RRHK_KEY_FIT)) == RRHK_PART_GRAPHICS);
        option_to(RRHK_KEY_FIT); key(SDL_SCANCODE_RETURN); break;
    case 2: CHECK(ui->menu == RRHK_MENU_FIT && rrhk_fit_selected() == 1); key(SDL_SCANCODE_RIGHT); key(SDL_SCANCODE_RIGHT); break;
    case 3:     /* the width alone, two more: wider about the same centre, saved */
        CHECK(FIT_W == 102 && FIT_H == 100 && ini(L"Test3D.Video", FIT_KEY_W) == 102 && ini(L"Test3D.Video", FIT_KEY_H) == -1000);
        CHECK(now.w == (fit_base.w * 102 + 50) / 100 && now.h == fit_base.h && now.y == fit_base.y);
        CHECK(abs((2 * now.x + now.w) - (2 * fit_base.x + fit_base.w)) <= 1);
        key(SDL_SCANCODE_DOWN); button(SDL_CONTROLLER_BUTTON_DPAD_LEFT, true); break;
    case 4: break;
    case 5:     /* the height alone, with the pad */
        button(SDL_CONTROLLER_BUTTON_DPAD_LEFT, false);
        CHECK(ini(L"Test3D.Video", FIT_KEY_H) == -1000 && rrhk_fit_save());           /* held: not written yet */
        CHECK(FIT_W == 102 && FIT_H == 99 && ini(L"Test3D.Video", FIT_KEY_H) == 99);
        for (int i = 0; i < 80; ++i) rrhk_fit_key(SDL_SCANCODE_LEFT);
        CHECK(rrhk_fit_save());
        CHECK(FIT_H == RRHK_FIT_MIN && ini(L"Test3D.Video", FIT_KEY_H) == RRHK_FIT_MIN);
        for (int i = 0; i < 140; ++i) rrhk_fit_key(SDL_SCANCODE_RIGHT);
        CHECK(FIT_H == RRHK_FIT_MAX && FIT_W == 102);
        break;
    case 6:     /* past the output: drawn all the same, under every filter */
        CHECK(now.h == (fit_base.h * RRHK_FIT_MAX + 50) / 100);
        fit_to(4); rrhk_fit_key(SDL_SCANCODE_RIGHT); CHECK(rrhk_fit_selected() == 5);
        rrhk_fit_key(SDL_SCANCODE_RETURN); CHECK(rrhk_fit_save());
        CHECK(FIT_W == 100 && FIT_H == 100 && ini(L"Test3D.Video", FIT_KEY_W) == 100 && ini(L"Test3D.Video", FIT_KEY_H) == 100);
        rrhk_fit_key(SDL_SCANCODE_LEFT); CHECK(rrhk_fit_selected() == 4);
        break;
    case 7: {   /* the measure, in Fit mode, on an output twice as wide as the picture: a letterbox of a quarter (an eighth above and below) */
        CHECK(SDL_RectEquals(&now, &fit_base));
        const int mode = ui->fullscreen;
        ui->fullscreen = 2;
        const SDL_Point out = {1600, 800};
        lit_box(0, 0, 0, 0); CHECK(rrhk_fit_measure(out.x, out.y) == 100);                   /* full: nothing to gain */
        lit_box(0, h / 8, 0, h / 8);
        const int framed = rrhk_fit_measure(out.x, out.y);
        CHECK(framed == 100 * h / (h - 2 * (h / 8)));                                        /* the bands gone, no further */
        lit_box(0, h / 8, 0, h / 4); CHECK(rrhk_fit_measure(out.x, out.y) == framed);         /* uneven: the smaller border rules */
        lit_box(w / 8, 0, w / 8, 0); CHECK(rrhk_fit_measure(out.x, out.y) == 100);           /* bands at the sides: the height is full already */
        lit_box(0, h / 8, 0, h / 8); picture[0] = 0xffffffffu;
        CHECK(rrhk_fit_measure(out.x, out.y) == framed);                                     /* a stray dot */
        lit_box(w, 0, 0, 0); CHECK(rrhk_fit_measure(out.x, out.y) == 0);                     /* a black screen */
        lit_box(w * 3 / 8, h * 3 / 8, w * 3 / 8, h * 3 / 8); CHECK(rrhk_fit_measure(out.x, out.y) == 0);   /* a title on black */
        lit_box(0, h * 23 / 100, 0, h * 23 / 100); CHECK(rrhk_fit_measure(out.x, out.y) >= RRHK_FIT_MAX - 1);   /* the width stops it: 1600 over 1067 */
        no_picture = true; CHECK(rrhk_fit_measure(out.x, out.y) == 0); no_picture = false;
        ui->fullscreen = mode;
        /* the bar's own button, in this window: borders on every side */
        lit_box(w / 8, h / 8, w / 8, h / 8);
        key(SDL_SCANCODE_RETURN);
        break; }
    case 8:     /* both alike; the picture as large as before, its border outside */
        CHECK(FIT_W == FIT_H && FIT_W > 100 && FIT_W <= 100 * w / (w - 2 * (w / 8)));
        /* D68: this game's own, [Test3D.Frame] capabilities; the shared sizes stay as they were */
        CHECK(rrhk_fit_game() && frame_entry_now());
        CHECK(ini(L"Test3D.Video", FIT_KEY_W) == 100 && ini(L"Test3D.Video", FIT_KEY_H) == 100);
        fprintf(stderr, "[check] framed at %d %%\n", FIT_W);
        fit_base = now; draw_picture();
        break;
    case 9: case 10: break;
    case 11:    /* the game fills its picture again: nothing moves by itself */
        CHECK(SDL_RectEquals(&now, &fit_base) && ui->menu == RRHK_MENU_FIT);
        key(SDL_SCANCODE_ESCAPE); break;
    case 12:    /* back on its row, then the options page closes to the tiles as ever */
        CHECK(ui->menu == RRHK_MENU_OPTIONS && rrhk_option_selected_key() == RRHK_KEY_FIT);
        button(SDL_CONTROLLER_BUTTON_A, true); break;
    case 13: CHECK(ui->menu == RRHK_MENU_FIT); button(SDL_CONTROLLER_BUTTON_A, false); button(SDL_CONTROLLER_BUTTON_B, true); break;     /* the same with the pad */
    case 14: CHECK(ui->menu == RRHK_MENU_OPTIONS && rrhk_option_selected_key() == RRHK_KEY_FIT); button(SDL_CONTROLLER_BUTTON_B, false); key(SDL_SCANCODE_ESCAPE); break;
    case 15: CHECK(ui->menu == RRHK_MENU_HUB && rrhk_hub_selected() == rrhk_hub_tile_of("options")); key(SDL_SCANCODE_RETURN); break;
    case 16: CHECK(ui->menu == RRHK_MENU_OPTIONS); option_to(RRHK_KEY_FIT); key(SDL_SCANCODE_RETURN); break;
    case 17: CHECK(ui->menu == RRHK_MENU_FIT); key(SDL_SCANCODE_F2); break;       /* F2 closes everything at once */
    case 18: CHECK(ui->menu == 0 && SDL_RectEquals(&now, &fit_base)); ui->menu = RRHK_MENU_OPTIONS; break;
    case 19: option_to(RRHK_KEY_FIT); key(SDL_SCANCODE_RETURN); key(SDL_SCANCODE_ESCAPE); key(SDL_SCANCODE_ESCAPE); break;       /* a page opened by itself */
    case 20: {  /* 15 December 2026: the Scale row moves both, their ratio kept; it stops where one meets its limit, and comes back exact */
        CHECK(ui->menu == 0);
        CHECK(rrhk_fit_game() && rrhk_fit_game_clear() && !rrhk_fit_game() && frame_entry_is(-1, -1, -1, -1));    /* D68: the shared sizes again */
        rrhk_fit_set(140, 70); rrhk_fit_open(); fit_to(3);
        CHECK(ui->menu == RRHK_MENU_FIT && rrhk_fit_selected() == 3);
        for (int i = 0; i < 40; ++i) rrhk_fit_key(SDL_SCANCODE_RIGHT);
        CHECK(FIT_W == RRHK_FIT_MAX && FIT_H == RRHK_FIT_MAX / 2);                        /* the width's limit stops both */
        for (int i = 0; i < 200; ++i) rrhk_fit_key(SDL_SCANCODE_LEFT);
        CHECK(FIT_W == 2 * RRHK_FIT_MIN && FIT_H == RRHK_FIT_MIN);                        /* the height's limit */
        for (int i = 0; i < 6; ++i) rrhk_fit_key(SDL_SCANCODE_RIGHT);
        const int w7 = FIT_W, h7 = FIT_H;
        CHECK(w7 == 106 && h7 == 53);
        for (int turn = 0; turn < 20; ++turn) {                                           /* no drift, however long it is played with */
            for (int i = 0; i < 13; ++i) rrhk_fit_key(SDL_SCANCODE_RIGHT);
            for (int i = 0; i < 13; ++i) rrhk_fit_key(SDL_SCANCODE_LEFT);
        }
        CHECK(FIT_W == w7 && FIT_H == h7);
        /* another way of setting them is the next ratio */
        rrhk_fit_set(90, 120); rrhk_fit_key(SDL_SCANCODE_RIGHT); rrhk_fit_key(SDL_SCANCODE_RIGHT); rrhk_fit_key(SDL_SCANCODE_RIGHT);
        rrhk_fit_key(SDL_SCANCODE_RIGHT);
        CHECK(FIT_H == 124 && FIT_W == 93);
        rrhk_fit_set(120, 80); fit_frames = 0; rrhk_test_clock = 1000000;
        CHECK(rrhk_fit_save());
        axis(SDL_CONTROLLER_AXIS_TRIGGERRIGHT, 32767); break; }
    case 21:    /* R2 pulled: the scale grows, the ratio kept; the trigger is no fast forward behind the bar, nothing is written meanwhile */
        rrhk_test_clock += 50;
        if (++fit_frames < 12) { --step; break; }
        CHECK(FIT_W > 130 && abs(FIT_W * 2 - FIT_H * 3) <= 2 && rrhk_fit_analog() && rrhk_fit_held() && !ui->fast_hold);
        CHECK(ini(L"Test3D.Video", FIT_KEY_W) == 120);
        axis(SDL_CONTROLLER_AXIS_TRIGGERRIGHT, -32768); axis(SDL_CONTROLLER_AXIS_TRIGGERLEFT, 32767); fit_frames = 0; break;
    case 22:    /* L2 all the way: down to the height's limit, the ratio still kept; no maximum speed either */
        rrhk_test_clock += 100;
        if (++fit_frames < 40) { --step; break; }
        CHECK(FIT_H == RRHK_FIT_MIN && FIT_W == 75 && !ui->max_speed);
        axis(SDL_CONTROLLER_AXIS_TRIGGERLEFT, -32768); fit_frames = 0; break;      /* a trigger at rest is -32768 (0 is half way) */
    case 23:    /* let go: written once */
        rrhk_test_clock += 50;
        if (++fit_frames < 3) { --step; break; }
        CHECK(!rrhk_fit_analog() && ini(L"Test3D.Video", FIT_KEY_W) == 75 && ini(L"Test3D.Video", FIT_KEY_H) == RRHK_FIT_MIN);
        rrhk_fit_set(100, 100); fit_frames = 0;
        axis(SDL_CONTROLLER_AXIS_RIGHTX, 32767); break;
    case 24:    /* the right stick: the width alone, then the height alone (up is taller); a light push moves slower than a full one */
        rrhk_test_clock += 50;
        if (++fit_frames < 10) { --step; break; }
        CHECK(FIT_W >= 125 && FIT_W <= 135 && FIT_H == 100);
        fit_base.w = FIT_W;
        axis(SDL_CONTROLLER_AXIS_RIGHTX, 0); axis(SDL_CONTROLLER_AXIS_RIGHTY, -16000); fit_frames = 0; break;
    case 25:
        rrhk_test_clock += 50;
        if (++fit_frames < 10) { --step; break; }
        CHECK(FIT_W == fit_base.w && FIT_H > 100 && FIT_H < 110);                       /* half a push: about a quarter of the speed */
        axis(SDL_CONTROLLER_AXIS_RIGHTY, 0); fit_frames = 0; break;
    case 26:
        rrhk_test_clock += 50;
        if (++fit_frames < 3) { --step; break; }
        CHECK(!rrhk_fit_analog() && ini(L"Test3D.Video", FIT_KEY_W) == FIT_W);
        rrhk_test_clock = 0;
        rrhk_fit_set(100, 100); CHECK(rrhk_fit_save());
        ui->menu = 0; break;
    case 27: {  /* the Display tile: its note names Space (and the pad's X); Space opens the bar, Esc comes back to the tile */
        CHECK(ui->menu == 0);
        char note[96];
        rrhk_hub_display_note(note, sizeof note);
        CHECK(strstr(note, "Space") && strstr(note, "fit the picture") && (!ui->pads[0] || strstr(note, " / X")));
        fit_frames = ui->fullscreen; hub_to("display"); key(SDL_SCANCODE_SPACE); break; }
    case 28: CHECK(ui->menu == RRHK_MENU_FIT && ui->fullscreen == fit_frames); key(SDL_SCANCODE_ESCAPE); break;      /* Space is not F4 */
    case 29: CHECK(ui->menu == RRHK_MENU_HUB && rrhk_hub_selected() == rrhk_hub_tile_of("display")); button(SDL_CONTROLLER_BUTTON_X, true); break;
    case 30: CHECK(ui->menu == RRHK_MENU_FIT); button(SDL_CONTROLLER_BUTTON_X, false); button(SDL_CONTROLLER_BUTTON_B, true); break;
    case 31: CHECK(ui->menu == RRHK_MENU_HUB && rrhk_hub_selected() == rrhk_hub_tile_of("display")); button(SDL_CONTROLLER_BUTTON_B, false);
        key(SDL_SCANCODE_SPACE); break;
    case 32: CHECK(ui->menu == RRHK_MENU_FIT); key(SDL_SCANCODE_F2); break;                                 /* F2 closes everything at once */
    case 33: CHECK(ui->menu == 0); hub_to("options"); key(SDL_SCANCODE_SPACE); break;
    case 34: CHECK(ui->menu == RRHK_MENU_HUB); key(SDL_SCANCODE_ESCAPE); break;                            /* another tile: Space does nothing */
    case 35:    /* review of 15 December 2026, 4: the bar left with R2 and the right stick still pushed: neither reaches play until let go */
        CHECK(ui->menu == 0);
        ui->buttons[0][A_R2] = RRHK_PAD_RIGHT_TRIGGER;
        rrhk_fit_open(); axis(SDL_CONTROLLER_AXIS_TRIGGERRIGHT, 32767); axis(SDL_CONTROLLER_AXIS_RIGHTX, 32767); fit_frames = 0; break;
    case 36:
        if (++fit_frames < 3) { --step; break; }
        CHECK(ui->menu == RRHK_MENU_FIT && rrhk_fit_analog());
        rrhk_fit_set(100, 100); key(SDL_SCANCODE_ESCAPE); key(SDL_SCANCODE_ESCAPE); fit_frames = 0; break;      /* to its row, then to the game */
    case 37: {
        if (++fit_frames < 3) { --step; break; }
        int16_t axes[RRHK_AXES];
        CHECK(ui->menu == 0 && rrhk_fit_kept(0) && !ui->fast_hold);
        CHECK(rrhk_local_pad_axes(0, frames, axes) && axes[RRHK_AXIS_RX] == 0 && !(rrhk_local_pad_word(0, frames) & R2_BIT));
        axis(SDL_CONTROLLER_AXIS_TRIGGERRIGHT, -32768); axis(SDL_CONTROLLER_AXIS_RIGHTX, 0); fit_frames = 0; break; }
    case 38:    /* let go: the game's again */
        if (++fit_frames < 3) { --step; break; }
        CHECK(!rrhk_fit_kept(0));
        axis(SDL_CONTROLLER_AXIS_TRIGGERRIGHT, 32767); axis(SDL_CONTROLLER_AXIS_RIGHTX, 32767); fit_frames = 0; break;
    case 39: {  /* the positive control: pushed again in play, the game has them */
        if (++fit_frames < 3) { --step; break; }
        int16_t axes[RRHK_AXES];
        CHECK(!rrhk_fit_kept(0) && rrhk_local_pad_axes(0, frames, axes) && axes[RRHK_AXIS_RX] > 0 && (rrhk_local_pad_word(0, frames) & R2_BIT));
        axis(SDL_CONTROLLER_AXIS_TRIGGERRIGHT, -32768); axis(SDL_CONTROLLER_AXIS_RIGHTX, 0); break; }
    case 40:    /* second review, 3: a pedal machine (D52: R2 the accelerator, as the right stick): the bar left with R2 pulled sends no pedal */
        for (int a = 0; a < ACTIONS; ++a) if (ui->buttons[0][a] == RRHK_PAD_RIGHT_TRIGGER || ui->buttons[0][a] == RRHK_PAD_LEFT_TRIGGER)
            ui->buttons[0][a] = SDL_CONTROLLER_BUTTON_INVALID;
        ((RrhkMachine *)ui->machine)->pedals = true;          /* the machine of this script (main's `plain`) */
        rrhk_fit_open(); axis(SDL_CONTROLLER_AXIS_TRIGGERRIGHT, 32767); fit_frames = 0; break;
    case 41:
        if (++fit_frames < 3) { --step; break; }
        key(SDL_SCANCODE_ESCAPE); key(SDL_SCANCODE_ESCAPE); fit_frames = 0; break;
    case 42: {
        if (++fit_frames < 3) { --step; break; }
        int16_t axes[RRHK_AXES];
        CHECK(ui->menu == 0 && rrhk_fit_kept(0) && rrhk_local_pad_axes(0, frames, axes) && axes[RRHK_AXIS_RX] == 0 && axes[RRHK_AXIS_RY] == 0);
        axis(SDL_CONTROLLER_AXIS_TRIGGERRIGHT, -32768); fit_frames = 0; break; }
    case 43: {  /* let go, then pulled again in play: the accelerator (the positive control) */
        if (++fit_frames == 3) axis(SDL_CONTROLLER_AXIS_TRIGGERRIGHT, 32767);
        if (fit_frames < 6) { --step; break; }
        int16_t axes[RRHK_AXES];
        CHECK(!rrhk_fit_kept(0) && rrhk_local_pad_axes(0, frames, axes) && axes[RRHK_AXIS_RX] > 0);
        axis(SDL_CONTROLLER_AXIS_TRIGGERRIGHT, -32768); ((RrhkMachine *)ui->machine)->pedals = false; ui->buttons[0][A_R2] = RRHK_PAD_RIGHT_TRIGGER; ui->buttons[0][A_L2] = RRHK_PAD_LEFT_TRIGGER;
        /* second review, 4: a keyboard Quit on Ctrl + Q, in the settings as F2's keyboard page writes it, read again as a settings switch does */
        CHECK(rr_ini_set(L"Test3D.Options", L"quit_key0", L"224", ui->ini_file) && rr_ini_set(L"Test3D.Options", L"quit_key1", L"20", ui->ini_file));
        rrhk_options_reload(ui->machine->ini_section);
        fit_frames = 0; break; }
    case 44:    /* a computer with the whole keyboard (full typing): Ctrl + Q is the guest's, no « Quit? » */
        if (++fit_frames < 3) { --step; break; }
        CHECK(rrhk_combo_set(0, false) && !rrhk_combo_busy());
        fit_frames = 0;
        ((RrhkMachine *)ui->machine)->keyboard_pad = never; hold_key(SDL_SCANCODE_LCTRL, true); hold_key(SDL_SCANCODE_Q, true); break;
    case 45:
        if (++fit_frames < 3) { --step; break; }
        CHECK(ui->menu == 0);
        hold_key(SDL_SCANCODE_Q, false); hold_key(SDL_SCANCODE_LCTRL, false); ((RrhkMachine *)ui->machine)->keyboard_pad = NULL; fit_frames = 0; break;
    case 46:    /* the keyboard the game's controls again: Ctrl + Q asks (the positive control); Esc answers */
        if (++fit_frames == 2) { hold_key(SDL_SCANCODE_LCTRL, true); hold_key(SDL_SCANCODE_Q, true); }
        if (fit_frames < 5) { --step; break; }
        CHECK(ui->menu == RRHK_MENU_QUIT);
        hold_key(SDL_SCANCODE_Q, false); hold_key(SDL_SCANCODE_LCTRL, false); key(SDL_SCANCODE_ESCAPE); rrhk_combo_clear(0, false); fit_frames = 0; break;
    case 47:    /* third review, 2: Quit on Ctrl + Shift + Q, Restart on Ctrl + Q: the longer one asks, and no restart waits behind it */
        if (++fit_frames < 8) { --step; break; }
        CHECK(ui->menu == 0);
        CHECK(rr_ini_set(L"Test3D.Options", L"quit_key0", L"224", ui->ini_file) && rr_ini_set(L"Test3D.Options", L"quit_key1", L"225", ui->ini_file) &&
              rr_ini_set(L"Test3D.Options", L"quit_key2", L"20", ui->ini_file) && rr_ini_set(L"Test3D.Options", L"restart_key0", L"224", ui->ini_file) &&
              rr_ini_set(L"Test3D.Options", L"restart_key1", L"20", ui->ini_file));
        rrhk_options_reload(ui->machine->ini_section);
        resets_mark = resets;
        hold_key(SDL_SCANCODE_LCTRL, true); hold_key(SDL_SCANCODE_LSHIFT, true); hold_key(SDL_SCANCODE_Q, true); fit_frames = 0; break;
    case 48:
        if (++fit_frames < 5) { --step; break; }
        CHECK(ui->menu == RRHK_MENU_QUIT && resets == resets_mark);
        hold_key(SDL_SCANCODE_Q, false); hold_key(SDL_SCANCODE_LSHIFT, false); hold_key(SDL_SCANCODE_LCTRL, false); key(SDL_SCANCODE_ESCAPE); fit_frames = 0; break;
    case 49:
        if (++fit_frames < 5) { --step; break; }
        CHECK(ui->menu == 0 && resets == resets_mark);
        hold_key(SDL_SCANCODE_LCTRL, true); hold_key(SDL_SCANCODE_Q, true); fit_frames = 0; break;
    case 50:    /* Ctrl + Q alone restarts, once (the positive control); then, 4, Quit on Ctrl + F12 while a computer has the whole keyboard */
        if (++fit_frames < 5) { --step; break; }
        CHECK(ui->menu == 0 && resets == resets_mark + 1);
        hold_key(SDL_SCANCODE_Q, false); hold_key(SDL_SCANCODE_LCTRL, false);
        rrhk_combo_clear(1, false);
        CHECK(rr_ini_set(L"Test3D.Options", L"quit_key1", L"69", ui->ini_file) && rr_ini_set(L"Test3D.Options", L"quit_key2", L"0", ui->ini_file));
        rrhk_options_reload(ui->machine->ini_section);
        ((RrhkMachine *)ui->machine)->keyboard_pad = never; fit_frames = 0; break;
    case 51:
        if (++fit_frames == 2) { hold_key(SDL_SCANCODE_LCTRL, true); hold_key(SDL_SCANCODE_F12, true); }
        if (fit_frames < 6) { --step; break; }
        CHECK(ui->menu == RRHK_MENU_QUIT);
        hold_key(SDL_SCANCODE_F12, false); hold_key(SDL_SCANCODE_LCTRL, false); key(SDL_SCANCODE_ESCAPE);
        ((RrhkMachine *)ui->machine)->keyboard_pad = NULL; rrhk_combo_clear(0, false); fit_frames = 0; break;
    case 52:    /* a Ctrl that plays the game (the Spectrum's Fire is Right Ctrl) is refused at the capture */
        if (++fit_frames < 5) { --step; break; }
        CHECK(ui->menu == 0);
        kept_key = ui->keys[0][A_CROSS]; ui->keys[0][A_CROSS] = SDL_SCANCODE_LCTRL;
        rrhk_combo_start(0, false);
        hold_key(SDL_SCANCODE_Q, false); hold_key(SDL_SCANCODE_LCTRL, true); hold_key(SDL_SCANCODE_Q, true); hold_key(SDL_SCANCODE_Q, false);
        hold_key(SDL_SCANCODE_LCTRL, false); fit_frames = 0; break;
    case 53:
        if (++fit_frames < 4) { --step; break; }
        CHECK(!rrhk_combo_set(0, false) && !rrhk_combo_busy() && !strcmp(ui->status, "Reserved key or config unavailable"));
        ui->keys[0][A_CROSS] = kept_key;       /* given back: the same keys are taken (the positive control) */
        rrhk_combo_start(0, false);
        hold_key(SDL_SCANCODE_Q, false); hold_key(SDL_SCANCODE_LCTRL, true); hold_key(SDL_SCANCODE_Q, true); hold_key(SDL_SCANCODE_Q, false);
        hold_key(SDL_SCANCODE_LCTRL, false); fit_frames = 0; break;
    case 54:
        if (++fit_frames < 4) { --step; break; }
        CHECK(rrhk_combo_set(0, false) && !rrhk_combo_busy() && ui->menu == 0);
        rrhk_combo_clear(0, false); break;
    case 55:    /* D68: Ctrl+F4 in play frames at once, for this game alone, and says it */
        CHECK(ui->menu == 0 && !rrhk_fit_game());
        shared_w = ini(L"Test3D.Video", FIT_KEY_W); shared_h = ini(L"Test3D.Video", FIT_KEY_H);
        lit_box(w / 8, h / 8, w / 8, h / 8); fit_frames = 0; break;
    case 56:
        if (++fit_frames == 3) key_with(SDL_SCANCODE_F4, KMOD_LCTRL);
        if (fit_frames < 6) { --step; break; }
        CHECK(ui->menu == 0 && FIT_W == FIT_H && FIT_W > 100 && rrhk_fit_game() && !strncmp(ui->status, "Framed: ", 8));
        CHECK(frame_entry_now());
        CHECK(ini(L"Test3D.Video", FIT_KEY_W) == shared_w && ini(L"Test3D.Video", FIT_KEY_H) == shared_h);
        framed_w = FIT_W;
        /* the next start: the framing over the shared sizes; another game (another name) would read none */
        rrhk_fit_set(100, 100); rrhk_fit_game_clear(); CHECK(!rrhk_fit_game() && FIT_W == shared_w);
        CHECK(rr_ini_set(L"Test3D.Frame", game_frame_key(), frame_text, rrhk_base_file()));
        rrhk_load_bindings();
        CHECK(rrhk_fit_game() && FIT_W == framed_w && FIT_H == framed_w);
        CHECK(rr_ini_set(L"Test3D.Frame", game_frame_key(), L"999 1 0 0", rrhk_base_file()));     /* damaged: the shared sizes */
        rrhk_load_bindings(); CHECK(!rrhk_fit_game() && FIT_W == shared_w);
        CHECK(rr_ini_set(L"Test3D.Frame", game_frame_key(), frame_text, rrhk_base_file())); rrhk_load_bindings();
        /* in a multiplayer match too (Arthur, 15 December 2026), on each PC for itself: read and applied there, the bar edits it and
         * writes this PC's base file, the shared sizes untouched */
        set_env(RRHK_SESSION_ENV, "capabilities");
        rrhk_load_bindings();
        CHECK(rrhk_settings_profile() == RRHK_PROFILE_SESSION || rrhk_settings_profile() == RRHK_PROFILE_NONE);
        CHECK(rrhk_fit_game() && FIT_W == framed_w && FIT_H == framed_w);
        rrhk_fit_set(framed_w - 2, framed_w - 2);
        CHECK(rrhk_fit_save() && frame_entry_now() && ini(L"Test3D.Video", FIT_KEY_W) == shared_w);
        rrhk_fit_set(framed_w, framed_w); CHECK(rrhk_fit_save() && frame_entry_now());
        set_env(RRHK_SESSION_ENV, "");
        rrhk_load_bindings(); CHECK(rrhk_fit_game() && FIT_W == framed_w);
        /* review of D68: the key is short and ASCII (a hash of the name); only the framed pair is this game's, the other mode keeps the
         * settings in use */
        CHECK(wcslen(game_frame_key()) == 17 && game_frame_key()[0] == L'g');
        {   const int mode = ui->fullscreen, other_w = ini(L"Test3D.Video", mode ? L"fit_window_width" : L"fit_width");
            CHECK(rrhk_fit_game());
            ui->fullscreen = mode ? 0 : 2;
            CHECK(!rrhk_fit_game() && FIT_W == (other_w == -1000 ? 100 : other_w));
            ui->fullscreen = mode; CHECK(rrhk_fit_game() && FIT_W == framed_w); }
        /* the Spectrum: Ctrl is its SYMBOL SHIFT (and Right Ctrl its Fire): Ctrl+Alt+C there, never Ctrl+F4 */
        {   RrhkMachine *m = (RrhkMachine *)ui->machine;
            CHECK(!strcmp(rrhk_frame_key_name(), "Ctrl+F4"));
            m->kit_keys_alt = true;
            CHECK(rrhk_frame_key(SDL_SCANCODE_C, KMOD_LCTRL | KMOD_LALT) && !rrhk_frame_key(SDL_SCANCODE_F4, KMOD_LCTRL) &&
                  !rrhk_frame_key(SDL_SCANCODE_C, KMOD_LCTRL) && !strcmp(rrhk_frame_key_name(), "Ctrl+Alt+C"));
            m->kit_keys_alt = false; }
        /* the key: Ctrl+F4, never with Alt; Ctrl+Shift+F4 where a computer has F1 to F10 (Ctrl+F4 is its F4 there) */
        CHECK(rrhk_frame_key(SDL_SCANCODE_F4, KMOD_LCTRL) && !rrhk_frame_key(SDL_SCANCODE_F4, KMOD_LCTRL | KMOD_LALT) &&
              !rrhk_frame_key(SDL_SCANCODE_F4, KMOD_LCTRL | KMOD_LSHIFT) && !rrhk_frame_key(SDL_SCANCODE_F4, 0) && !rrhk_frame_key(SDL_SCANCODE_F3, KMOD_LCTRL));
        {   RrhkMachine *m = (RrhkMachine *)ui->machine;
            const int fkeys = m->machine_fkeys; m->machine_fkeys = 10; m->keyboard_pad = never;
            CHECK(!rrhk_frame_key(SDL_SCANCODE_F4, KMOD_LCTRL) && rrhk_frame_key(SDL_SCANCODE_F4, KMOD_LCTRL | KMOD_LSHIFT) &&
                  !strcmp(rrhk_frame_key_name(), "Ctrl+Shift+F4"));
            m->machine_fkeys = fkeys; m->keyboard_pad = NULL; }
        /* the Display tile: its second line names the key and the pad's Y; Y frames there, the tiles stay */
        lit_box(0, 0, 0, 0); fit_frames = 0; said_at = SDL_GetTicks64(); break;
    case 57: {      /* once what Ctrl+F4 said is over (2.2 s) */
        if (++fit_frames == 3) hub_to("display");
        if (fit_frames < 6 || SDL_GetTicks64() - said_at < 2400) { --step; break; }
        char note[96];
        rrhk_hub_frame_note(note, sizeof note);
        CHECK(ui->menu == RRHK_MENU_HUB && strstr(note, "Ctrl+F4") && strstr(note, "frame the picture") && (!ui->pads[0] || strstr(note, " / Y")));
        button(SDL_CONTROLLER_BUTTON_Y, true); fit_frames = 0; break; }
    case 58: {
        if (++fit_frames < 4) { --step; break; }
        char note[96];
        rrhk_hub_frame_note(note, sizeof note);
        /* a full picture with the framed size: « Frame » puts 100 % back, this game's still, and the line says it */
        CHECK(ui->menu == RRHK_MENU_HUB && FIT_W == 100 && FIT_H == 100 && rrhk_fit_game() && frame_entry_now());
        CHECK(!strcmp(note, "Framed: 100 %"));
        button(SDL_CONTROLLER_BUTTON_Y, false); key(SDL_SCANCODE_SPACE); fit_frames = 0; break; }
    case 59:    /* « Normal size » on the bar: the framing goes, the shared sizes come back, the base file says none */
        if (++fit_frames < 3) { --step; break; }
        CHECK(ui->menu == RRHK_MENU_FIT);
        rrhk_fit_set(120, 120); CHECK(rrhk_fit_save() && FIT_W == 120 && frame_entry_now() &&
                                      ini(L"Test3D.Video", FIT_KEY_W) == shared_w);        /* the bar edits this game's framing */
        fit_to(4); rrhk_fit_key(SDL_SCANCODE_RIGHT); CHECK(rrhk_fit_selected() == 5); rrhk_fit_key(SDL_SCANCODE_RETURN);
        CHECK(!rrhk_fit_game() && frame_entry_is(-1, -1, -1, -1) && FIT_W == shared_w && FIT_H == shared_h);
        key(SDL_SCANCODE_ESCAPE); key(SDL_SCANCODE_ESCAPE); fit_frames = 0; break;
    case 60:
        if (++fit_frames < 4) { --step; break; }
        CHECK(ui->menu == 0); break;
    case 61: {  /* a size that cuts a full picture: « Frame » puts 100 % back; a black screen still changes nothing */
        CHECK(ui->menu == 0);
        rrhk_fit_set(133, 120); lit_box(0, 0, 0, 0); rrhk_fit_open();
        fit_to(4); rrhk_fit_key(SDL_SCANCODE_RETURN);
        CHECK(FIT_W == 100 && FIT_H == 100);
        rrhk_fit_set(133, 120); lit_box(w, 0, 0, 0); rrhk_fit_key(SDL_SCANCODE_RETURN);
        CHECK(FIT_W == 133 && FIT_H == 120);
        draw_picture();
        CHECK(rrhk_fit_game() && rrhk_fit_game_clear());          /* D68: the frame was this game's; the shared sizes below */
        /* the window and the full screen keep a size each, set where the player is */
        const int mode = ui->fullscreen;
        ui->fullscreen = 0; rrhk_fit_set(110, 90);
        ui->fullscreen = 2; rrhk_fit_set(130, 130);
        CHECK(rrhk_fit_save() && rrhk_fit_save());
        CHECK(ui->fit_w[0] == 110 && ui->fit_h[0] == 90 && ui->fit_w[1] == 130 && ui->fit_h[1] == 130);
        CHECK(ini(L"Test3D.Video", L"fit_window_width") == 110 && ini(L"Test3D.Video", L"fit_window_height") == 90);
        CHECK(ini(L"Test3D.Video", L"fit_width") == 130 && ini(L"Test3D.Video", L"fit_height") == 130);
        const SDL_Rect full = rrhk_game_rect(renderer);
        ui->fullscreen = 0;
        const SDL_Rect small = rrhk_game_rect(renderer);
        CHECK(full.w > small.w && full.h > small.h);
        rrhk_fit_set(100, 100); ui->fullscreen = 2; rrhk_fit_set(100, 100); CHECK(rrhk_fit_save());
        ui->fullscreen = mode; ui->menu = 0; stop = true; break;
    }
    default: ui->menu = 0; stop = true; break;
    }
}
/* the next start reads the size back; an unknown value is the normal size */
static void fit_read_script(void) {
    if (step++) return;
    /* a file with one pair is the full screen's; the window keeps 100 % */
    CHECK(rrhk_ui()->fit_w[1] == 150 && rrhk_ui()->fit_h[1] == 100 && rrhk_ui()->fit_w[0] == 100 && rrhk_ui()->fit_h[0] == 100);
    stop = true;
}

static void stop_at_once(void) { stop = true; }

/* 3 December 2026: a test run that plays a script of the controls (RETRORECOMP_HOST_TEST_INPUT), and its timing report. */
static void played_script(void) {
    ++step;
    if (frames == 3) CHECK(last_pad[0] == 0 && last_pad[1] == 0);
    if (frames == 7) {
        CHECK(last_pad[0] == (UP_BIT | CROSS_BIT) && last_pad[1] == DOWN_BIT);
        CHECK(last_axes[0][0] == 1000 && last_axes[0][1] == -2000 && last_axes[0][2] == 3000 && last_axes[0][3] == -32767);
        CHECK(last_axes[1][0] == 0 && last_axes[1][3] == 0);
    }
    if (frames == 13) CHECK(last_pad[0] == 0 && last_pad[1] == DOWN_BIT && last_axes[0][0] == 0);
}

static double number_after(const char *text, const char *key) {
    const char *at = strstr(text, key);
    return at ? atof(at + strlen(key)) : -1;
}

static void check_test_input(void) {
    const char *path = "capabilities-input.txt", *report = "capabilities-played.json";
    const char *wrong[] = {"0 1 Upp\n", "0 1 Up+\n", "0 9 Up\n", "0 1 Up 1 2 3\n", "0 1 Up 1 2 3 40000\n", "0 1 Up 1 2 3 4 5\n",
                           "5 1 Up\n4 1 -\n", "0 1 0x\n", "0 1 0x1g\n", "0 1 0x10000\n", "zero 1 Up\n",
                           "0 1 Analog\n"};       /* Analog: the host's own row, no bit of the machine */
    set_env("RETRORECOMP_HOST_TEST_INPUT", path);
    set_env("RETRORECOMP_HOST_TEST_FRAMES", "20");
    for (size_t i = 0; i <= sizeof wrong / sizeof *wrong; ++i) {
        FILE *file = i < sizeof wrong / sizeof *wrong ? fopen(path, "w") : NULL;
        if (file) { fputs(wrong[i], file); fclose(file); } else remove(path);        /* the last: a file that is not there */
        begin(played_script);
        CHECK(rrhk_main(&full, "Capabilities", 2) != 0);
        CHECK(step == 0);
    }
    FILE *file = fopen(path, "w");
    CHECK(file != NULL);
    if (!file) return;
    fprintf(file, "# frame player controls sticks\n0 1 -\n\n5 1 Up+Cross 1000 -2000 3000 -32767   # a note\n5 2 0x%x\n10 1 -\n", (unsigned)DOWN_BIT);
    fclose(file);
    remove(report);
    set_env("RETRORECOMP_TIMING_REPORT", report);
    /* This report measures the loop as a player runs it: paced, even when the self-test runs the others unpaced. */
    char unpaced[8];
    snprintf(unpaced, sizeof unpaced, "%s", getenv("RETRORECOMP_HOST_TEST_UNPACED") ? getenv("RETRORECOMP_HOST_TEST_UNPACED") : "");
    set_env("RETRORECOMP_HOST_TEST_UNPACED", "");
    const bool was_scripted = scripted;
    const uint64_t before = frames;
    frames = 0; scripted = false; measured = true;
    begin(played_script);
    CHECK(rrhk_main(&full, "Capabilities", 2) == 0);
    CHECK(step >= 20 && frames == 20);
    frames = before; scripted = was_scripted; measured = false;
    set_env("RETRORECOMP_HOST_TEST_UNPACED", unpaced);
    set_env("RETRORECOMP_TIMING_REPORT", "");
    file = fopen(report, "rb");
    CHECK(file != NULL);
    if (file) {
        char text[8192]; size_t n = fread(text, 1, sizeof text - 1, file); text[n] = 0; fclose(file);
        const double cpu = number_after(text, "\"main_thread_cpu_seconds\":");
        CHECK(cpu > 0.010 && cpu < 0.110);              /* 40 ms worked; the 80 ms waited are not work (nor is the pacing) */
        CHECK(number_after(text, "\"work_ms\":{\"frames\":") == 20);
        const double median = number_after(text, "\"median\":"), p95 = number_after(text, "\"p95\":"),
                     p99 = number_after(text, "\"p99\":"), longest = number_after(text, "\"max\":");
        CHECK(median >= 4 && median <= p95 && p95 >= 7.5 && p95 <= p99 && p99 <= longest && longest < 1000);
        const char *list = strstr(text, "\"work_frames_ms\":[");
        int commas = 0;
        for (const char *c = list ? list + strlen("\"work_frames_ms\":[") : ""; *c && *c != ']'; ++c) commas += *c == ',';
        CHECK(list && commas == 19);
        const char *end = strrchr(text, '}');
        CHECK(end && end > list && strspn(end + 1, "\r\n") == strlen(end + 1));
        fprintf(stderr, "[check] thread CPU %.1f ms over 20 frames: 10 x 4 ms worked, 10 x 8 ms waited\n", cpu * 1000);
    }
    remove(report);
    /* A run that is not a test run never reads it: the script names a control that does not exist, and the game starts. */
    set_env("RETRORECOMP_HOST_TEST_FRAMES", "");
    file = fopen(path, "w");
    if (file) { fputs("0 1 Nothing\n", file); fclose(file); }
    begin(stop_at_once);
    CHECK(rrhk_main(&full, "Capabilities", 2) == 0);
    remove(path);
    set_env("RETRORECOMP_HOST_TEST_INPUT", "");
}

/* 1.7.6 (HOST_KIT D29): a Linux game's launcher healed after its folder moved. The expected lines are retrorecomp/linux_desktop.py's
 * own `_argument` / `_value` for this path (a space, $, ", `, % and a backslash). */
#define LAUNCHER_ID "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
static const char moved_exe[] = "/home/arthur/Mes Jeux/Sonic $2 \"x\" `y` 100%\\b.elf";
static const char want_exec[] = "Exec=\"/home/arthur/Mes Jeux/Sonic \\\\$2 \\\\\"x\\\\\" \\\\`y\\\\` 100%%\\\\\\\\b.elf\"";
static const char want_path[] = "Path=/home/arthur/Mes Jeux";
static const char want_icon[] = "Icon=/home/arthur/Mes Jeux/datas/launchers/" LAUNCHER_ID ".png";
#define OLD_LAUNCHER(exec, path, icon, marker) "[Desktop Entry]\nType=Application\nVersion=1.0\nName=Sonic.elf\n" exec "\n" path "\n" \
    icon "\nTerminal=false\nCategories=Game;\nStartupNotify=false\nX-Custom=kept\n" marker "\n\n[Desktop Action Other]\nExec=other\n"
static void launcher_checks(void) {
    static const char stale[] = OLD_LAUNCHER("Exec=\"/media/old/Sonic.elf\"", "Path=/media/old", "Icon=/media/old/datas/launchers/"
                                             LAUNCHER_ID ".png", "X-RetroRecomp-Identity=" LAUNCHER_ID);
    char *healed = NULL, expected[2048];
    size_t len = 0;
    snprintf(expected, sizeof expected, OLD_LAUNCHER("%s", "%s", "%s", "X-RetroRecomp-Identity=" LAUNCHER_ID), want_exec, want_path, want_icon);
    CHECK(rrhk_launcher_text(stale, strlen(stale), moved_exe, &healed, &len) == 1);
    CHECK(healed && len == strlen(expected) && !memcmp(healed, expected, len));   /* the three lines, every other byte kept */
    {   /* healed once: current, untouched */
        char *again = NULL; size_t again_len = 0;
        CHECK(healed && rrhk_launcher_text(healed, len, moved_exe, &again, &again_len) == 0 && !again);
    }
    free(healed);
    /* not ours: no marker, or a marker that is not 64 lower-case hex digits */
    static const char foreign[] = OLD_LAUNCHER("Exec=/media/old/Sonic.elf", "Path=/media/old", "Icon=x", "X-Other=1");
    static const char upper[] = OLD_LAUNCHER("Exec=/media/old/Sonic.elf", "Path=/media/old", "Icon=x",
                                             "X-RetroRecomp-Identity=0123456789ABCDEF0123456789abcdef0123456789abcdef0123456789abcdef");
    healed = NULL;
    CHECK(rrhk_launcher_text(foreign, strlen(foreign), moved_exe, &healed, &len) == -1 && !healed);
    CHECK(rrhk_launcher_text(upper, strlen(upper), moved_exe, &healed, &len) == -1 && !healed);
    /* only Exec moved (the game renamed with its launcher): healed too; a path too long is left alone */
    char only_exec[2048];
    snprintf(only_exec, sizeof only_exec, OLD_LAUNCHER("Exec=\"/old.elf\"", "%s", "%s", "X-RetroRecomp-Identity=" LAUNCHER_ID), want_path, want_icon);
    CHECK(rrhk_launcher_text(only_exec, strlen(only_exec), moved_exe, &healed, &len) == 1 && healed);
    free(healed); healed = NULL;
    static char long_exe[9500];   /* past the 8 KiB of an Exec line: never a truncated path */
    memset(long_exe, 'a', sizeof long_exe - 1); long_exe[0] = '/'; long_exe[100] = '/';
    CHECK(rrhk_launcher_text(stale, strlen(stale), long_exe, &healed, &len) <= 0 && !healed);
#ifndef _WIN32
    {   /* the files: a moved folder's launcher rewritten (0755), our .hidden line gone, the player's kept byte for byte */
        char folder[] = "/tmp/rrhk-launcher-XXXXXX", exe[512], path[600], data[2048];
        CHECK(mkdtemp(folder) != NULL);
        snprintf(exe, sizeof exe, "%s/Sonic.elf", folder);
        snprintf(path, sizeof path, "%s.desktop", exe);
        FILE *f = fopen(path, "wb"); CHECK(f != NULL); if (f) { fputs(stale, f); fclose(f); }
        snprintf(path, sizeof path, "%s/.hidden", folder);
        f = fopen(path, "wb"); CHECK(f != NULL); if (f) { fputs("mine\xe9\r\nSonic.elf\nother\n", f); fclose(f); }
        CHECK(rrhk_heal_launcher(exe) == 1);
        snprintf(path, sizeof path, "%s.desktop", exe);
        struct stat st;
        CHECK(stat(path, &st) == 0 && (st.st_mode & 0777) == 0755);
        f = fopen(path, "rb"); size_t n = f ? fread(data, 1, sizeof data - 1, f) : 0; if (f) fclose(f); data[n] = 0;
        CHECK(strstr(data, "Path=") && !strncmp(strstr(data, "Path=") + 5, folder, strlen(folder)) && !strstr(data, "/media/old"));
        CHECK(strstr(data, "X-Custom=kept\n") && strstr(data, "\nExec=other\n"));
        snprintf(path, sizeof path, "%s/.hidden", folder);
        f = fopen(path, "rb"); n = f ? fread(data, 1, sizeof data - 1, f) : 0; if (f) fclose(f); data[n] = 0;
        CHECK(!strcmp(data, "mine\xe9\r\nother\n"));
        CHECK(rrhk_heal_launcher(exe) == 0);    /* current now */
        f = fopen(path, "wb"); if (f) { fputs("Sonic.elf\n", f); fclose(f); }
        CHECK(rrhk_heal_launcher(exe) == 0 && stat(path, &st) != 0);   /* a .hidden left empty is removed */
        snprintf(path, sizeof path, "%s.desktop", exe);
        f = fopen(path, "wb"); if (f) { fputs(foreign, f); fclose(f); }
        CHECK(rrhk_heal_launcher(exe) == -1);   /* not ours: untouched */
        f = fopen(path, "rb"); n = f ? fread(data, 1, sizeof data - 1, f) : 0; if (f) fclose(f); data[n] = 0;
        CHECK(!strcmp(data, foreign));
        unlink(path);
        CHECK(rrhk_heal_launcher(exe) == -1);   /* no launcher */
        rmdir(folder);
    }
#endif
}

/* D43 (issue 7): a screenshot of a patterned picture. F10 in play writes one, nothing in a menu; then, with a pixel twice as tall as wide, the pad's
 * button writes another. G7: each is the game's area as shown, under sharp pixels; the area's size is printed, and
 * hostkit_capabilities_selftest.py decodes both PNG files and compares the colour at every source pixel's centre. */
static int shots_saved;
static bool shot_pad;
static Uint64 shot_t0;
static int half_width(void) { return BASE_W / 2; }
static void pattern(void) {
    for (int y = 0; y < BASE_H; ++y) for (int x = 0; x < BASE_W; ++x)
        picture[(size_t)y * BASE_W + x] = 0xff000000u | (y < 40 ? 0x203040u : ((Uint32)(x * x + y * 3) & 255u) << 16 | ((Uint32)(x ^ y) & 255u) << 8 | ((Uint32)(x * y) >> 3 & 255u));
}
static void shot_script(void) {
    RrhkUi *ui = rrhk_ui();
    switch (step++) {
    case 0:
        if (ui->filter != 0) { key(SDL_SCANCODE_F3); --step; break; }     /* sharp pixels: F3 walks back to it (G9) */
        pattern(); key(SDL_SCANCODE_F2);
        break;
    case 1: CHECK(ui->menu != 0); hold_key(SDL_SCANCODE_F10, true); shot_t0 = SDL_GetTicks64(); break;
    case 2:
        if (SDL_GetTicks64() - shot_t0 < 200) { --step; break; }
        CHECK(strcmp(ui->status, "Screenshot saved in Pictures") != 0);             /* nothing under a menu */
        hold_key(SDL_SCANCODE_F10, false); key(SDL_SCANCODE_F2);
        break;
    case 3: CHECK(ui->menu == 0); break;
    case 4:
        if (shot_pad) button(SDL_CONTROLLER_BUTTON_LEFTSTICK, true); else hold_key(SDL_SCANCODE_F10, true);
        shot_t0 = SDL_GetTicks64();
        break;
    case 5:
        /* D44: L3 is inside Quit's L3 + R3, so this press acts when it is let go */
        if (shot_pad && SDL_GetTicks64() - shot_t0 < 100) { CHECK(strcmp(ui->status, "Screenshot saved in Pictures") != 0); --step; break; }
        if (shot_pad) button(SDL_CONTROLLER_BUTTON_LEFTSTICK, false);
        if (strcmp(ui->status, "Screenshot saved in Pictures") && SDL_GetTicks64() - shot_t0 < 5000) { --step; break; }
        CHECK(!strcmp(ui->status, "Screenshot saved in Pictures"));
        shots_saved += !strcmp(ui->status, "Screenshot saved in Pictures");
        {
            const SDL_Rect area = rrhk_game_rect(SDL_GetRenderer(rrhk_window()));
            printf("[check] screenshot area %d %d\n", area.w, area.h);
        }
        if (!shot_pad) hold_key(SDL_SCANCODE_F10, false);
        stop = true;
        break;
    default: break;
    }
}

int main(int argc, char **argv) {
    (void)argc; (void)argv;
    launcher_checks();
    SDL_SetMainReady();
    if (SDL_Init(SDL_INIT_GAMECONTROLLER) != 0) { fprintf(stderr, "SDL: %s\n", SDL_GetError()); return 2; }
    picture = (uint32_t *)calloc((size_t)BASE_W * 4 * BASE_H * 4, sizeof(uint32_t));
    if (!picture) return 2;
    draw_picture();
    CHECK(ACTIONS == 18 && ACTIONS <= RRHK_MAX_ACTIONS);
    CHECK((int)RRHK_PAD_LEFT_TRIGGER == 64 && (int)RRHK_PAD_RIGHT_TRIGGER == 65);   /* fixed, whatever SDL's button count */
    SDL_VirtualJoystickDesc desc;
    SDL_zero(desc);
    desc.version = SDL_VIRTUAL_JOYSTICK_DESC_VERSION;
    desc.type = SDL_JOYSTICK_TYPE_GAMECONTROLLER;
    desc.naxes = SDL_CONTROLLER_AXIS_MAX; desc.nbuttons = SDL_CONTROLLER_BUTTON_MAX;
    desc.name = "Virtual rumble pad";
    desc.Rumble = rumble;
    const int index = SDL_JoystickAttachVirtualEx(&desc);
    CHECK(index >= 0);
    stick = index >= 0 ? SDL_JoystickOpen(index) : NULL;
    CHECK(stick != NULL);
    axis(SDL_CONTROLLER_AXIS_TRIGGERLEFT, -32768); axis(SDL_CONTROLLER_AXIS_TRIGGERRIGHT, -32768);

    /* D60's kill runs (the review's S1), one process each: the selftest runs them after this one. */
    if (getenv("RR_SAVES_KILL_AT") || getenv("RR_SAVES_AFTER_KILL")) {
        RrhkMachine saver = full;
        saver.state_path = quick_path; saver.state_ready = quick_ready; saver.state_file = slot_file;
        saves_machine = &saver;
        const bool killing = getenv("RR_SAVES_KILL_AT") != NULL;
        kill_stage = atoi(getenv(killing ? "RR_SAVES_KILL_AT" : "RR_SAVES_AFTER_KILL"));
        begin(killing ? kill_script : after_kill_script);
        CHECK(rrhk_main(&saver, "Capabilities", 2) == 0);
        if (!killing) CHECK(step >= 6);
        printf("%s: %d checks, %d failure(s)\n", failures ? "FAIL" : "PASS", checks, failures);
        return failures ? 1 : 0;
    }

    /* 1. The 3D machine, from fresh preferences. */
    begin(full_script);
    CHECK(rrhk_main(&full, "Capabilities", 2) == 0);
    CHECK(step >= 77);
    /* 2. Its next start. */
    begin(reload_script);
    CHECK(rrhk_main(&full, "Capabilities", 2) == 0);
    CHECK(step >= 1);
    /* 3. A hidden-window test run with --gfx and a timing report. */
    CHECK(!rrhk_gfx_override(&full, "nope=1") && !rrhk_gfx_override(&full, "resolution=9") && !rrhk_gfx_override(&full, "resolution="));
    CHECK(!rrhk_gfx_override(&full, "=1") && !rrhk_gfx_override(&full, "resolution=1x") && !rrhk_gfx_override(&full, "resolutio=1"));
    CHECK(rrhk_gfx_override(&full, "dither=1"));
    char report[1024];
    snprintf(report, sizeof report, "%s", "capabilities-timing.json");
    remove(report);
    set_env("RETRORECOMP_HOST_TEST_FRAMES", "20");
    set_env("RETRORECOMP_TIMING_REPORT", report);
    /* An engine may set the player's locale (the Atari ST core does): with a decimal comma in force, the report still writes
     * its numbers with a point, and the engine's locale is given back afterwards (20 Nov 2026). */
    const char *comma_locales[] = {"French_France.1252", "fr-FR", "fr_FR.UTF-8", "German_Germany.1252", "de_DE.UTF-8"};
    const char *comma = NULL;
    for (size_t i = 0; i < sizeof comma_locales / sizeof *comma_locales && !comma; ++i) {
        char probe[16];
        if (!setlocale(LC_NUMERIC, comma_locales[i])) continue;
        snprintf(probe, sizeof probe, "%.1f", 0.5);
        if (strchr(probe, ',')) comma = comma_locales[i];
    }
    if (!comma) { setlocale(LC_NUMERIC, "C"); fprintf(stderr, "note: no decimal-comma locale here; the numeric locale check is skipped\n"); }
    begin(test_run_script);
    CHECK(rrhk_main(&full, "Capabilities", 2) == 0);
    set_env("RETRORECOMP_HOST_TEST_FRAMES", "");
    set_env("RETRORECOMP_TIMING_REPORT", "");
    CHECK(step >= 1);
    if (comma) {
        const char *after = setlocale(LC_NUMERIC, NULL);
        CHECK(after && strcmp(after, "C") != 0);            /* the comma locale is back: only the write was in "C" */
        char probe[16];
        snprintf(probe, sizeof probe, "%.1f", 0.5);
        CHECK(strchr(probe, ',') != NULL);
        setlocale(LC_NUMERIC, "C");
    }
    FILE *file = fopen(report, "rb");
    CHECK(file != NULL);
    if (file) {
        char text[8192]; size_t n = fread(text, 1, sizeof text - 1, file); text[n] = 0; fclose(file);
        CHECK(strstr(text, "\"gfx\":{\"resolution\":0,\"dither\":1}") != NULL);
        /* every decimal number with its point: "guest_seconds":0.333..., "max_ms":1.234..., never "0,333" */
        const char *seconds = strstr(text, "\"guest_seconds\":");
        CHECK(seconds != NULL);
        if (seconds) {
            seconds += strlen("\"guest_seconds\":");
            while (*seconds >= '0' && *seconds <= '9') ++seconds;
            CHECK(*seconds == '.');
        }
        const char *refresh = strstr(text, "\"refresh_hz\":");
        CHECK(refresh != NULL);
        if (refresh) {
            refresh += strlen("\"refresh_hz\":");
            if (*refresh == '-') ++refresh;
            while (*refresh >= '0' && *refresh <= '9') ++refresh;
            CHECK(*refresh == '.');
        }
    }
    remove(report);
    check_test_input();
    /* 4. The same machine with every new field left out. */
    RrhkMachine plain = full;
    /* a console's pad: its L2 and R2 rows on shoulder buttons, not on the triggers */
    static RrhkAction plain_actions[ACTIONS];
    memcpy(plain_actions, actions, sizeof actions);
    plain_actions[A_L2].pad[0] = SDL_CONTROLLER_BUTTON_PADDLE2; plain_actions[A_R2].pad[0] = SDL_CONTROLLER_BUTTON_PADDLE3;
    plain.actions = plain_actions;
    plain.analog_sticks = 0; plain.script_axes = NULL;
    plain.gfx_options = NULL; plain.gfx_option_count = 0; plain.gfx_apply = NULL;
    plain.pixel_pitch = NULL; plain.rumble = false;
    plain.host_media = 0; plain.media_count = NULL; plain.media_current = NULL; plain.media_select = NULL;
    plain.native_caption = NULL;
    current = &plain;
    scale = 1; draw_picture(); disc_calls = 0; rumble_calls = 0;
    begin(plain_script);
    CHECK(rrhk_main(&plain, "Capabilities", 2) == 0);
    CHECK(step >= 24);       /* the last step answered Yes to "Quit?" */
    /* 1.9.0: the plain path with a smaller visible picture: only its rectangle is uploaded, the presented frame is the same */
    smaller = true; draw_picture(); picture_ok = false; blue_seen = 0;
    begin(smaller_script);
    CHECK(rrhk_main(&plain, "Capabilities", 2) == 0);
    CHECK(step >= RR_MENU_LOOKS + 2);
    smaller = false; draw_picture();
    /* 4b. Arthur, 7 December 2026: F3, the Filter rows and the CRT style row walk one order, on a 2D machine, a handheld with an
     * LCD screen and the 3D machine */
    for (int kind = 0; kind < 3; ++kind) {
        current = order_machine = kind == 2 ? &full : &plain;
        plain.lcd_screen = kind == 1;
        for (int form = 0; form < 2; ++form) {                       /* with the flat screen, then the curved one (30 December 2026) */
            order_curved = form;
            begin(look_order_script);
            CHECK(rrhk_main(order_machine, "Capabilities", 2) == 0);
            CHECK(step > 2 * LOOKS_3D);
        }
        rows_wait = 3;
        begin(look_rows_script);                                     /* the greyed rows and « Curved screen » */
        CHECK(rrhk_main(order_machine, "Capabilities", 2) == 0 && step == 20);
        saved_curve_run(order_machine, RR_FILTER_CRT_CURVED, -1, true);          /* the three files of 1.15.6 */
        saved_curve_run(order_machine, RR_FILTER_CRT_FLAT, -1, false);
        saved_curve_run(order_machine, 0, -1, false);
        saved_curve_run(order_machine, 0, 1, true);                              /* a curve kept under another look */
        saved_curve_run(order_machine, RR_FILTER_CRT_FLAT, 1, false);            /* the filter changed since by an older game */
        saved_curve_run(order_machine, RR_FILTER_CRT_CURVED, 0, true);
        CHECK(rr_ini_set(L"Test3D.Video", L"filter", L"0", rrhk_ui()->ini_file) && rr_ini_set(L"Test3D.Video", L"crt_curved", L"0", rrhk_ui()->ini_file) &&
              rr_ini_set(L"Test3D.Video", L"crt_style", L"0", rrhk_ui()->ini_file) && rr_ini_set(L"Test3D.Video", L"lcd_style", L"0", rrhk_ui()->ini_file));
    }
    plain.lcd_screen = false;
    current = &plain; scale = 1; draw_picture();     /* the 3D machine's start applied its resolution */
    begin(held_script);              /* 13 December 2026: a held direction repeats */
    CHECK(rrhk_main(&plain, "Capabilities", 2) == 0);
    CHECK(step > 100);
    begin(fit_script);               /* D65: « Fit the picture » */
    CHECK(rrhk_main(&plain, "Capabilities", 2) == 0);
    CHECK(step > 20);
    draw_picture();
    CHECK(rr_ini_set(L"Test3D.Video", L"fit_width", L"150", rrhk_ui()->ini_file) && rr_ini_set(L"Test3D.Video", L"fit_height", L"9999", rrhk_ui()->ini_file));
    begin(fit_read_script);
    CHECK(rrhk_main(&plain, "Capabilities", 2) == 0);
    CHECK(step == 1 && rr_ini_set(L"Test3D.Video", L"fit_width", L"100", rrhk_ui()->ini_file) && rr_ini_set(L"Test3D.Video", L"fit_height", L"100", rrhk_ui()->ini_file));
    /* the software fallback is said on a real screen, never under the diagnostics' dummy driver */
    CHECK(rrhk_software_fallback("software", "windows") && rrhk_software_fallback("software", "x11"));
    CHECK(!rrhk_software_fallback("software", "dummy") && !rrhk_software_fallback("direct3d11", "windows"));
    CHECK(!rrhk_software_fallback("opengl", "x11") && !rrhk_software_fallback(NULL, "windows"));
    /* 5. 1.7.4: the stretched mode is read back at the next start, even by a machine that reads its former preferences and knows
     * three modes (Master System, Game Gear, Game Boy clamp what they read); F4 then goes back to the window. */
    plain.settings_loaded = three_modes;
    begin(stretched_script);
    CHECK(rrhk_main(&plain, "Capabilities", 2) == 0);
    CHECK(step >= 3);
    /* 5a bis. D63: the picture fills the window, the window takes its shape when resized */
    begin(window_fit_script);
    CHECK(rrhk_main(&plain, "Capabilities", 2) == 0);
    CHECK(step >= 13);
    /* 5b. D45: Alt+Enter. */
    plain.settings_loaded = NULL; plain.keyboard_pad = keyboard_pad;
    CHECK(rr_ini_set(L"Test3D.Video", L"fullscreen_mode", L"0", rrhk_ui()->ini_file));      /* (the runs before used F4); no mode: the pixel-perfect one */
    begin(alt_enter_script);
    CHECK(rrhk_main(&plain, "Capabilities", 2) == 0);
    CHECK(step >= 10);
    begin(alt_enter_again);
    CHECK(rrhk_main(&plain, "Capabilities", 2) == 0);
    rrhk_bind(&plain); rrhk_load_bindings();
    CHECK(rrhk_ui()->fullscreen_last == 1);                /* an unknown value is the pixel-perfect one */
    plain.keyboard_pad = NULL;
    /* 6. 1.7.5: Quick save and Quick load bound on player 1's pad, then held in play. */
    plain.settings_loaded = NULL;
    plain.state_path = quick_path; plain.state_ready = quick_ready; plain.state_file = quick_file;
    begin(quick_script);
    CHECK(rrhk_main(&plain, "Capabilities", 2) == 0);
    CHECK(step >= 20);
    /* 6a. 16 December 2026: the table's keyboard keys moved, used, refused, restored */
    begin(hotkeys_script);
    CHECK(rrhk_main(&plain, "Capabilities", 2) == 0);
    CHECK(step >= 10);
    /* 6b. the review of D69 */
    begin(hotkeys_review_script);
    CHECK(rrhk_main(&plain, "Capabilities", 2) == 0);
    CHECK(step >= 46);
    plain.kit_keys_alt = false; plain.keyboard_pad = NULL; plain.machine_fkeys = 0;
    /* 6b. 1.8.2: the Pause on Start against the restart combination Start+Select. */
    plain.host_pause = 1 + A_ANALOG;
    begin(pause_combo_script);
    CHECK(rrhk_main(&plain, "Capabilities", 2) == 0);
    CHECK(step >= 20);
    /* 6b2. D44: the host-side rows on combinations. */
    plain.host_media = 1 + A_DISC; plain.media_count = full.media_count; plain.media_current = full.media_current; plain.media_select = full.media_select;
    disc = 0; refuse_disc = false;
    begin(host_combo_script);
    CHECK(rrhk_main(&plain, "Capabilities", 2) == 0);
    CHECK(step >= 67);
    {
        char text[32]; wchar_t wide[32];
        snprintf(text, sizeof text, "%d", RRHK_PAD_COMBO | 3); CHECK(rr_from_utf8(text, wide, 32));
        CHECK(rr_ini_set(L"Test3D.Gamepad.Player1", L"Cross", wide, rrhk_ui()->ini_file));
    }
    begin(host_combo_reload);
    CHECK(rrhk_main(&plain, "Capabilities", 2) == 0);
    plain.host_media = 0; plain.media_count = NULL; plain.media_current = NULL; plain.media_select = NULL; disc = 0;
    plain.host_pause = 0;
    /* 6c. D43: the screenshots. */
    if (getenv("RETRORECOMP_HOST_PICTURES")) {
        begin(shot_script);
        CHECK(rrhk_main(&plain, "Capabilities", 2) == 0);
        CHECK(step >= 6);
        CHECK(rr_ini_set(L"Test3D.Options", L"screenshot_pad", L"128", rrhk_ui()->ini_file));      /* L3 */
        plain.display_width = half_width; shot_pad = true;
        begin(shot_script);
        CHECK(rrhk_main(&plain, "Capabilities: \"A/B\"", 2) == 0);
        CHECK(step >= 6 && shots_saved == 2);
        CHECK(rr_ini_set(L"Test3D.Options", L"screenshot_pad", L"0", rrhk_ui()->ini_file));
        plain.display_width = base_width; shot_pad = false;
        draw_picture();
    }
    /* 7. 1.7.5: a game row on R2 on a console profile. */
    begin(r2_script);
    CHECK(rrhk_main(&plain, "Capabilities", 2) == 0);
    CHECK(step >= 13);
    /* 8. 1.7.5: a machine row on player 2's gamepad page. */
    plain.pad_rows = &port_row; plain.pad_row_count = 1;
    begin(pad_row_script);
    CHECK(rrhk_main(&plain, "Capabilities", 2) == 0);
    CHECK(step >= 10);
    /* 8b. 1.9.0: the F2 main page, its Controls sub-page and its Display mode tile. */
    plain.wheel = RRHK_WHEEL_GAME;
    begin(controls_tile_script);
    CHECK(rrhk_main(&plain, "Capabilities", 2) == 0);
    CHECK(step >= 15);
    plain.wheel = RRHK_WHEEL_PLUGGED; CHECK(!rrhk_wheel_offered());      /* the virtual pad is no wheel, and nothing was set up */
    plain.wheel = RRHK_WHEEL_NONE;
    {   const RrhkPage *const kept = plain.page;
        plain.page = &first_page; plain.page2 = &second_page;
        begin(two_pages_script);
        CHECK(rrhk_main(&plain, "Capabilities", 2) == 0);
        CHECK(step >= 11);
        plain.page = kept; plain.page2 = NULL; }
    /* 9. 1.9.0: the F2 menu's Quit tile (1.7.6: the options page's Quit row). */
    plain.pad_rows = NULL; plain.pad_row_count = 0;
    begin(quit_row_script);
    CHECK(rrhk_main(&plain, "Capabilities", 2) == 0);
    CHECK(step >= 8);
    /* 9c. 1.9.0: the host's « Change this option? » (session ABI 9). */
    begin(relaunch_confirm_script);
    CHECK(rrhk_main(&plain, "Capabilities", 2) == 0);
    CHECK(step >= 5);
    /* 9b. 1.9.0: the F2 menu's Restart tile, before Quit. */
    begin(restart_tile_script);
    CHECK(rrhk_main(&plain, "Capabilities", 2) == 0);
    CHECK(step >= 5);
    /* 9d. R26: a computer's F12 and Ctrl+F2 (machine_fkeys), and a console's F2 alone. */
    plain.machine_fkeys = 10;
    begin(computer_fkeys_script);
    CHECK(rrhk_main(&plain, "Capabilities", 2) == 0);
    CHECK(step >= 7);
    begin(feedback_row_script);
    CHECK(rrhk_main(&plain, "Capabilities", 2) == 0);
    CHECK(step >= 24);
    plain.machine_fkeys = 0;
    begin(console_fkeys_script);
    CHECK(rrhk_main(&plain, "Capabilities", 2) == 0);
    CHECK(step >= 3);
    /* 9e. R26 (7 December 2026): a computer's M, ` and Tab in play are its own; a console's are the kit's. */
    plain.keyboard_pad = keyboard_pad; bare_computer = true;
    begin(bare_keys_script);
    CHECK(rrhk_main(&plain, "Capabilities", 2) == 0);
    CHECK(step >= 7);
    plain.keyboard_pad = NULL; bare_computer = false;
    begin(bare_keys_script);
    CHECK(rrhk_main(&plain, "Capabilities", 2) == 0);
    CHECK(step >= 7);
    /* 9f. The save menu: slots with their pictures, undo and redo. */
    plain.state_file = slot_file;
    saves_machine = &plain;
    begin(saves_script);
    CHECK(rrhk_main(&plain, "Capabilities", 2) == 0);
    CHECK(step >= 24);
    {   /* the game ended: Undo's files went with its history */
        wchar_t name[64];
        for (int id = 0; id < 33; ++id) {
            swprintf(name, 64, L"capabilities.state.undo%d", id); CHECK(!rr_exists(name));
            swprintf(name, 64, L"capabilities.state.undo%d.shot", id); CHECK(!rr_exists(name));
        }
    }
    begin(busy_save_script);
    CHECK(rrhk_main(&plain, "Capabilities", 2) == 0);
    CHECK(step >= 34);
    begin(no_states_script);
    CHECK(rrhk_main(&plain, "Capabilities", 2) == 0);
    CHECK(step >= 10);
    begin(s5_script);
    CHECK(rrhk_main(&plain, "Capabilities", 2) == 0);
    CHECK(step >= 12);
    begin(big_state_script);
    CHECK(rrhk_main(&plain, "Capabilities", 2) == 0);
    CHECK(step >= 8);
    begin(big_state_after);
    CHECK(rrhk_main(&plain, "Capabilities", 2) == 0);
    CHECK(step >= 4);
    /* the save-follow review's checks */
    begin(broken_swap_script); CHECK(rrhk_main(&plain, "Capabilities", 2) == 0); CHECK(step >= 19);
    begin(picture_tag_script); CHECK(rrhk_main(&plain, "Capabilities", 2) == 0); CHECK(step >= 9);
    begin(picture_tag_after); CHECK(rrhk_main(&plain, "Capabilities", 2) == 0); CHECK(step >= 6);
    begin(kept_script); CHECK(rrhk_main(&plain, "Capabilities", 2) == 0); CHECK(step >= 6);
#ifdef _WIN32       /* a file held open refuses a rename on Windows only: the failures these two make */
    begin(behind_fail_script); CHECK(rrhk_main(&plain, "Capabilities", 2) == 0); CHECK(step >= 32);
    begin(kept_refused_script); CHECK(rrhk_main(&plain, "Capabilities", 2) == 0); CHECK(step >= 6);
#endif
    begin(behind_again_script); CHECK(rrhk_main(&plain, "Capabilities", 2) == 0); CHECK(step >= 12);
    begin(streams_script); CHECK(rrhk_main(&plain, "Capabilities", 2) == 0); CHECK(step >= 6);
    begin(streams_after); CHECK(rrhk_main(&plain, "Capabilities", 2) == 0); CHECK(step >= 28);
    begin(steps_script); CHECK(rrhk_main(&plain, "Capabilities", 2) == 0); CHECK(step >= 2 + 17 * 3 + 16 * 3 + 9);
    begin(restart_script); CHECK(rrhk_main(&plain, "Capabilities", 2) == 0); CHECK(step >= 9);
    begin(after_restart_script); CHECK(rrhk_main(&plain, "Capabilities", 2) == 0); CHECK(step >= 6);
    CHECK(!rr_exists(L"capabilities.state.undo0") && !rr_exists(L"capabilities.state.undo1"));   /* the game ended: its history went */
    saves_shots_clean();
    plain.state_file = quick_file;

    /* 11. 1.7.6: a stick direction bound to a game row. */
    begin(stick_script);
    CHECK(rrhk_main(&plain, "Capabilities", 2) == 0);
    CHECK(step >= 22);
    /* 12. 1.7.6: the screen format of a machine whose games may draw a widescreen picture. */
    plain.widescreen = true;
    begin(widescreen_script);
    CHECK(rrhk_main(&plain, "Capabilities", 2) == 0);
    CHECK(step >= 4);
    begin(widescreen_again);
    CHECK(rrhk_main(&plain, "Capabilities", 2) == 0);
    CHECK(step >= 2);
    /* D63: the window takes the picture's shape when that shape changes (16:9 read back at the opening, then 4:3) */
    begin(window_shape_script);
    CHECK(rrhk_main(&plain, "Capabilities", 2) == 0);
    CHECK(step >= 2);
    plain.widescreen = false;
    /* 13. 1.7.6: clearing any binding, Restore defaults. */
    begin(clear_script);
    CHECK(rrhk_main(&plain, "Capabilities", 2) == 0);
    CHECK(step >= 8);
    begin(clear_again);
    CHECK(rrhk_main(&plain, "Capabilities", 2) == 0);
    CHECK(step >= 7);
    /* 14. 1.7.7: no picture under each filter, on a console (F3 cycles) and on the machine whose picture grows (the F3 page). */
    begin(null_picture_script);
    CHECK(rrhk_main(&plain, "Capabilities", 2) == 0);
    CHECK(step >= 38);
    current = &full;
    graphics_page = true;
    CHECK(rr_ini_set(L"Test3D.Video", L"filter", L"1", rrhk_ui()->ini_file));   /* a saved xBR: sharp pixels on a 3D machine */
    begin(null_picture_script);
    CHECK(rrhk_main(&full, "Capabilities", 2) == 0);
    CHECK(step >= 8 * 4 + 2 + 3);      /* the four filters of the F3 page twice, then the picture again */
    graphics_page = false;
    /* 14 bis. D54: Real full screen, ON / OFF (OFF: borderless) */
    refresh_pure_checks();
    CHECK(rr_ini_set(L"Interface", L"screen_rate", L"desktop", rrhk_base_file()));   /* whatever an earlier run left */
    begin(refresh_row_script);
    CHECK(rrhk_main(&full, "Capabilities", 2) == 0);
    CHECK(step >= 5);
    begin(refresh_row_again);
    CHECK(rrhk_main(&full, "Capabilities", 2) == 0);
    CHECK(step >= 1);
    refresh_countdown_checks();
    CHECK(rr_ini_set(L"Interface", L"screen_rate_seen", L"", rrhk_base_file()));
    begin(refresh_confirm_script);                  /* the row still says the game's: the question, then back by itself */
    CHECK(rrhk_main(&full, "Capabilities", 2) == 0);
    CHECK(step >= 20);
    CHECK(rr_ini_set(L"Interface", L"screen_rate_seen", L"", rrhk_base_file()));
    CHECK(rr_ini_set(L"Interface", L"screen_rate", L"desktop", rrhk_base_file()));
    /* 15. 1.7.7 (HOST_KIT D30): Sync to display (the checks set SDL_RENDER_VSYNC=0, which keeps the kit's vsync as the
     * conversion's runs have it; this run lifts it and stands in for the measured refresh). */
    sync_pure_checks();
    set_env("SDL_RENDER_VSYNC", "");
    set_env("RETRORECOMP_TEST_REFRESH_HZ", "60.06");
    begin(sync_script);
    CHECK(rrhk_main(&full, "Capabilities", 2) == 0);
    CHECK(step >= 25);
    begin(sync_again);
    CHECK(rrhk_main(&full, "Capabilities", 2) == 0);
    CHECK(step >= 3);
    set_env("RETRORECOMP_TEST_REFRESH_HZ", "");
    set_env("SDL_RENDER_VSYNC", "0");
    /* 10c. D53: Rewind on a machine that offers it (its snap hooks, a save image). */
    CHECK(!rrhk_rewind_offered());          /* the machine before it has no flag: no row, no control */
    set_env("RETRORECOMP_TEST_REWIND", "1");
    {   RrhkMachine back = full;
        back.rewind = true; back.snap_bound = rewind_bound; back.snap_save = rewind_snap_save; back.snap_load = rewind_snap_load;
        back.session_save = rewind_session_save; back.side_effects = rewind_side_effects;
        {   /* issue 48, before any copy was asked for: the key's name as the player has it, and the languages of the games */
            RrhkMachine off = back;
            static RrhkAction own[ACTIONS]; memcpy(own, actions, sizeof actions);
            own[A_L2].pad[0] = SDL_CONTROLLER_BUTTON_PADDLE2; own[A_R2].pad[0] = SDL_CONTROLLER_BUTTON_PADDLE3;
            off.actions = own; off.analog_sticks = 0; off.script_axes = NULL;
            const wchar_t *ini_file = rrhk_ui()->ini_file;
            CHECK(rr_ini_set(L"Test3D.Options", L"rewind_pad", L"16777216", ini_file) && rr_ini_set(L"Test3D.Options", L"max_speed_pad", L"0", ini_file));
            refused_way = "Rewind is off: F2 > Options > Rewind";
            begin(rewind_refused_script);
            CHECK(rrhk_main(&off, "Capabilities", 2) == 0);
            CHECK(step >= 31);
            rewind_bound_calls = 0;
            CHECK(rr_ini_set(L"Interface", L"language", L"fr", rrhk_base_file()) && rr_ini_set(L"Test3D.Options", L"options_key0", L"67", ini_file));
            refused_way = "Rembobiner est coupe : F10 > Options > Rembobiner";
            begin(rewind_refused_script);
            CHECK(rrhk_main(&off, "Capabilities", 2) == 0);
            CHECK(step >= 31);
            rewind_bound_calls = 0;
            CHECK(rr_ini_set(L"Interface", L"language", L"en", rrhk_base_file()) && rr_ini_set(L"Test3D.Options", L"options_key0", L"0", ini_file));
            refused_way = "Rewind is off: Options > Rewind";
            begin(rewind_refused_script);
            CHECK(rrhk_main(&off, "Capabilities", 2) == 0);
            CHECK(step >= 31);
            rewind_bound_calls = 0;
            CHECK(rr_ini_set(L"Test3D.Options", L"options_key0", L"59", ini_file));
            for (int both = 0; both < 2; ++both) {
                own_speaks = both != 0;
                refused_way = "Rewind is off: F2 > Options > Rewind";
                CHECK(rr_ini_set(L"Test3D.Options", L"rewind_pad", both ? L"528" : L"512", ini_file));      /* L1, then Select + L1 */
                begin(rewind_own_button_script);
                CHECK(rrhk_main(&off, "Capabilities", 2) == 0);
                CHECK(step >= 9);
                rewind_bound_calls = 0;
            }
            CHECK(rr_ini_set(L"Test3D.Options", L"rewind_pad", L"0", ini_file) &&
                  rr_ini_set(L"Test3D.Options", L"max_speed_pad", L"16777216", ini_file));      /* the defaults */
        }
        begin(rewind_script);
        CHECK(rrhk_main(&back, "Capabilities", 2) == 0);
        CHECK(step >= 367);
        CHECK(rewind_effects);                  /* closed while held: the side effects came back for the exit save */
        CHECK(rr_ini_set(L"Test3D.Options", L"rewind", L"0", rrhk_ui()->ini_file));
        {   RrhkMachine saving = back;          /* D60: the save menu over a held rewind (review S5) */
            saving.state_path = quick_path; saving.state_ready = quick_ready; saving.state_file = slot_file;
            saves_machine = &saving;
            begin(rewind_save_script);
            CHECK(rrhk_main(&saving, "Capabilities", 2) == 0);
            CHECK(step >= 85);
            CHECK(rr_ini_set(L"Test3D.Options", L"rewind", L"0", rrhk_ui()->ini_file));
        }
        begin(rewind_work_memory_script);
        CHECK(rrhk_main(&back, "Capabilities", 2) == 0);
        CHECK(step >= 261);
        CHECK(rr_ini_set(L"Test3D.Options", L"rewind", L"0", rrhk_ui()->ini_file));
        begin(rewind_burst_script);
        CHECK(rrhk_main(&back, "Capabilities", 2) == 0);
        CHECK(step >= 701);
        CHECK(rr_ini_set(L"Test3D.Options", L"rewind", L"0", rrhk_ui()->ini_file));
        back.snap_bound = rewind_no_bound;
        begin(rewind_nothing_script);
        CHECK(rrhk_main(&back, "Capabilities", 2) == 0);
        CHECK(step >= 4); }
    set_env("RETRORECOMP_TEST_REWIND", "");
    /* 10g. the scroll arrows of a long list, none on a short one. */
    begin(arrows_script);
    CHECK(rrhk_main(&full, "Capabilities", 2) == 0);
    CHECK(step >= 6);
    /* 10i. NEW-A: no stale notice on the options list's hint line. */
    begin(stale_status_script);
    CHECK(rrhk_main(&full, "Capabilities", 2) == 0);
    CHECK(step >= 5);
    /* 10f. G5: the ring through the F1 page. */
    begin(ring_help_script);
    CHECK(rrhk_main(&full, "Capabilities", 2) == 0);
    CHECK(step >= 14);
    /* 10e. G10 and G1: the Precision row, the panel at 66 %. */
    {   RrhkMachine exact = full;
        exact.precision = precision;
        begin(precision_script);
        CHECK(rrhk_main(&exact, "Capabilities", 2) == 0);
        CHECK(step >= 4);
        /* a machine whose row covers part of it (the 32X, retrorecomp/s32x_patch.py) shows its own note */
        exact.precision_note = "Exact on the Mega Drive side only."; precise = 0;
        begin(precision_script);
        CHECK(rrhk_main(&exact, "Capabilities", 2) == 0);
        CHECK(step >= 4); }
    /* 10. 1.7.6: the graphics page from F2 and from the options page, on the machine that has one. */
    begin(graphics_entry_script);
    CHECK(rrhk_main(&full, "Capabilities", 2) == 0);
    CHECK(step >= 9);
    /* 10b. 4 December 2026: the ring of a gun machine with a wheel game and DIP switches, each page that changes values
     * opened on its title. */
    {   RrhkMachine *ring = &ring_machine;
        *ring = full;
        ring->pointer = RRHK_POINTER_GUNCON; ring->pointer_input = ring_pointer_input; ring->page = &rrhk_pointer_page;
        ring->page2 = &second_page; ring->wheel = RRHK_WHEEL_GAME;
        begin(ring_title_script);
        CHECK(rrhk_main(ring, "Capabilities", 2) == 0);
        CHECK(step >= 22);
        /* 10d. D66: the F1 page, its sections, its keys and its scrolling; the Select row named Coin, as an arcade set's */
        memcpy(coin_actions, actions, sizeof coin_actions);
        coin_actions[A_SELECT].name = "Coin";
        ring->actions = coin_actions;
        begin(help_page_script);
        CHECK(rrhk_main(ring, "Capabilities", 2) == 0);
        CHECK(step >= 29);
        begin(touch_script);
        CHECK(rrhk_main(ring, "Capabilities", 2) == 0);
        CHECK(step >= 104);
        /* 10e. Short texts: the F1 page in every language with a gun, a wheel and a coin; the options footer */
        fit_machine = "console"; begin(short_texts_script);
        CHECK(rrhk_main(ring, "Capabilities", 2) == 0);
        CHECK(step >= 22); }
    {   /* 10f. The same F1 page as an arcade board's (a Coin row, its own control lines) and a computer's (F5 and F11 lines, two
         * control lines, F1-F10 its own so every key under Ctrl) */
        RrhkMachine arcade = full, computer = full;
        memcpy(coin_actions, actions, sizeof coin_actions);
        coin_actions[A_SELECT].name = "Coin";
        arcade.actions = coin_actions; arcade.help_rows = help_rows;
        fit_machine = "arcade"; begin(short_texts_script);
        CHECK(rrhk_main(&arcade, "Capabilities", 2) == 0);
        CHECK(step >= 22);
        computer.keyboard_pad = always; computer.help_rows = computer_rows;
        computer.machine_fkeys = 10;
        fit_machine = "computer"; begin(short_texts_script);
        CHECK(rrhk_main(&computer, "Capabilities", 2) == 0);
        CHECK(step >= 22); }
    {   /* 10g. A machine that adds nothing to the page: the kit's own, whole (14 December 2026: the Saturn's F1 crashed) */
        RrhkMachine silent = full;
        silent.help_rows = NULL;
        fit_machine = "without lines"; begin(short_texts_script);
        CHECK(rrhk_main(&silent, "Capabilities", 2) == 0);
        CHECK(step >= 22); }

    /* last: D60's and review B1's pictures, on request only (the window grows: nothing after them) */
    if ((saves_shots_dir = getenv("RR_SAVES_SHOTS")) != NULL) {
        RrhkMachine console = full, computer = full;     /* with quick states, as the saves run's machine */
        console.state_path = computer.state_path = quick_path; console.state_ready = computer.state_ready = quick_ready;
        console.state_file = computer.state_file = slot_file;
        saves_shots_kind = "console"; begin(saves_shot_script); CHECK(rrhk_main(&console, "Capabilities", 2) == 0);
        computer.keyboard_pad = always; computer.machine_fkeys = 10;
        saves_shots_kind = "computer"; begin(saves_shot_script); CHECK(rrhk_main(&computer, "Capabilities", 2) == 0);
    }
    if ((menu_shots_dir = getenv("RR_MENU_SHOTS")) != NULL) {
        begin(menu_shot_script); CHECK(rrhk_main(&full, "Capabilities", 2) == 0);
    }
    if (getenv("RR_HELP_SHOTS")) {
        RrhkMachine arcade = full, computer = full;
        memcpy(coin_actions, actions, sizeof coin_actions);
        coin_actions[A_SELECT].name = "Coin";
        arcade.actions = coin_actions; arcade.help_rows = help_rows; arcade.gfx_options = NULL; arcade.gfx_option_count = 0;
        shot_name = "arcade"; begin(help_shot_script); CHECK(rrhk_main(&arcade, "Capabilities", 2) == 0);
        computer.keyboard_pad = always; computer.help_rows = computer_rows;
        computer.machine_fkeys = 10;                /* R26: F1-F10 the computer's, Retro-Recomp's keys under Ctrl (an Amiga) */
        computer.gfx_options = NULL; computer.gfx_option_count = 0;
        shot_name = "computer"; begin(help_shot_script); CHECK(rrhk_main(&computer, "Capabilities", 2) == 0);
        RrhkMachine nes = full;      /* the kit's page with the NES's own lines, English and French */
        nes.help_rows = nes_rows; nes.gfx_options = NULL; nes.gfx_option_count = 0;
        shot_name = "nes"; shot_second_language = 1; begin(help_shot_script); CHECK(rrhk_main(&nes, "Capabilities", 2) == 0);
        shot_second_language = 4;
    }
    if (stick) SDL_JoystickClose(stick);
    SDL_Quit();
    free(picture);
    printf("%s: %d checks, %llu frames, %d failure(s)\n", failures ? "FAIL" : "PASS", checks, (unsigned long long)frames, failures);
    return failures ? 1 : 0;
}
