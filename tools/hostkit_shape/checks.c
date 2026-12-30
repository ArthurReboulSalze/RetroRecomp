/* « Picture shape: Square pixels / TV » (docs/HOST_KIT.md D74) through the host kit's real loop, with no game (tools/hostkit_shape_selftest.py).
 *
 * A fake console for each machine that offers the row, as its adapter describes it, at 60 and at 50 Hz: the NES and its Zapper, the Super Nintendo
 * and its Super Scope, the Mega Drive at 256 and 320 columns and its Menacer, the Mega-CD whose 256 columns are told as 320, the Master System
 * and its Light Phaser with the placement cut from its own adapter (shape_sms.h), its left column shown and blanked. Each point of the picture
 * has its own colour. In both shapes, in each display mode, at the player's own size, inside a camera gun's border, on two sizes of
 * screen:
 *   - the place given is as wide as the shape says, and centred;
 *   - what is drawn at a point of the screen is what the gun is told there: by the system's mouse (a finger comes as one) and by a real gun or
 *     a second mouse, that say where they are;
 *   - each look of F3 fills the same place;
 *   - a pad's crosshair stays on the same point of the picture when the shape changes.
 * Then the window: a game that takes another shape in its first moments, after a quick or a slow opening, ends in one of a whole scale.
 * Then the row: where it is, its words, what it writes, that the window follows at once and keeps its height, that the next start opens so, that
 * 16:9 comes first, that a match lets each player choose, and that a machine without it has no row and reads nothing.
 * Last, a screenshot whose frame cannot be read back: the same file in both shapes, 512 columns with their rows doubled.
 * SDL's dummy drivers, a hidden window, no sound; the mouse is made up by the linker's --wrap. Original Retro-Recomp code: MIT. */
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
#include "display_settings.h"
#include "runtime_i18n.h"
#include "hostkit/hostkit_internal.h"
#include "hostkit/hostkit_session.h"

int rr_feedback_toggle(void) { return 0; }
const char *rr_feedback_label(void) { return "F12 Record fallback hints: OFF"; }
int rr_feedback_pending(void) { return 0; }
void rr_feedback_finish(void) {}
#ifndef _WIN32
const void *rr_resource(unsigned id, size_t *size) { (void)id; *size = 0; return NULL; }
#endif

static int failures, checks;
static const char *where = "";
#define CHECK(condition) do { ++checks; if (!(condition) && failures++ < 40) fprintf(stderr, "FAIL %s:%d: %s (%s)\n", __FILE__, __LINE__, #condition, where); } while (0)

/* ---- the mouse, made up ---- */
static int mouse_x = -1, mouse_y = -1;
Uint32 __real_SDL_GetWindowFlags(SDL_Window *window);
Uint32 __wrap_SDL_GetWindowFlags(SDL_Window *window) { return __real_SDL_GetWindowFlags(window) | (mouse_x >= 0 ? SDL_WINDOW_INPUT_FOCUS | SDL_WINDOW_MOUSE_FOCUS : 0); }
static bool unreadable;                              /* a card that gives no picture back: the screenshot is then the machine's own */
int __real_SDL_RenderReadPixels(SDL_Renderer *renderer, const SDL_Rect *rect, Uint32 format, void *pixels, int pitch);
int __wrap_SDL_RenderReadPixels(SDL_Renderer *renderer, const SDL_Rect *rect, Uint32 format, void *pixels, int pitch) {
    return unreadable ? -1 : __real_SDL_RenderReadPixels(renderer, rect, format, pixels, pitch);
}
Uint32 __wrap_SDL_GetMouseState(int *x, int *y) { if (x) *x = mouse_x; if (y) *y = mouse_y; return mouse_x >= 0 ? SDL_BUTTON_LMASK : 0; }

/* ---- the consoles ---- */
enum { NES, SNES, MD256, MD320, MCD256, SMS, SMS_BLANKED, CONSOLES };
static const struct { const char *name; int pointer, columns, told, rows; } consoles[CONSOLES] = {
    {"NES, Zapper", RRHK_POINTER_ZAPPER, 256, 256, 240}, {"Super Nintendo, Super Scope", RRHK_POINTER_SCOPE, 256, 256, 224},
    {"Mega Drive 256, Menacer", RRHK_POINTER_MENACER, 256, 256, 224}, {"Mega Drive 320, Menacer", RRHK_POINTER_MENACER, 320, 320, 224},
    {"Mega-CD 256, Menacer", RRHK_POINTER_MENACER, 256, 320, 224}, {"Master System, Light Phaser", RRHK_POINTER_PHASER, 256, 256, 192},
    {"Master System, left column blanked", RRHK_POINTER_PHASER, 248, 248, 192}};
static int console;
static bool pal;
static uint32_t picture[512 * 240];
static uint64_t frames, all_frames;
static bool stop;
static RrhkPointer seen;
static SDL_Rect crop, full_crop;                    /* the Master System adapter's */
#define SMS_SCREEN_W 256
#define SMS_CYC_PER_FRAME (228 * (pal ? 313 : 262))
#include "shape_sms.h"                              /* its tv_width and game_rect, cut from rrhk_sms.c: sms_tv_width, sms_game_rect */

static int columns_now;                              /* a Super Nintendo's 512 columns; 0: the console's */
static int width(void) { return columns_now ? columns_now : consoles[console].columns; }
static int rows_now;                                 /* a game that changed its number of lines; 0: the console's */
static int height(void) { return rows_now ? rows_now : consoles[console].rows; }
static int told(void) { return consoles[console].told; }
static bool sms(void) { return console >= SMS; }
static int console_tv(void) { return sms() ? sms_tv_width() : console <= SNES ? rrhk_tv_width(256, 256, pal) : rrhk_tv_width(1, 1, pal); }
static const uint32_t *pixels(void) { return picture; }
static int players(void) { return 1; }
static void reset(void) {}
static void pause_machine(bool paused) { (void)paused; }
static size_t audio(int16_t *pcm, size_t capacity) { (void)pcm; (void)capacity; return 0; }
static uint64_t zero(void) { return 0; }
static uint64_t input_frame(void) { return all_frames; }
static void pointer_input(int player, RrhkPointer p) { if (!player) seen = p; }
static bool run_frame(uint16_t p1, uint16_t p2) { (void)p1; (void)p2; ++frames; ++all_frames; return !stop; }
#define ROW(name, ini, bit, group, k1, b1) {name, ini, bit, group, 0, {k1, SDL_SCANCODE_UNKNOWN}, {b1, b1}}
static const RrhkAction actions[] = {
    ROW("Up", L"Up", 1, RRHK_DIR, SDL_SCANCODE_UP, SDL_CONTROLLER_BUTTON_DPAD_UP), ROW("Down", L"Down", 2, RRHK_DIR, SDL_SCANCODE_DOWN, SDL_CONTROLLER_BUTTON_DPAD_DOWN),
    ROW("Left", L"Left", 4, RRHK_DIR, SDL_SCANCODE_LEFT, SDL_CONTROLLER_BUTTON_DPAD_LEFT), ROW("Right", L"Right", 8, RRHK_DIR, SDL_SCANCODE_RIGHT, SDL_CONTROLLER_BUTTON_DPAD_RIGHT),
    ROW("Button 1", L"Fire", 16, RRHK_FACE, SDL_SCANCODE_S, SDL_CONTROLLER_BUTTON_A), ROW("Start", L"Start", 32, RRHK_SYSTEM, SDL_SCANCODE_RETURN, SDL_CONTROLLER_BUTTON_START)};
static void (*script)(void);
static void frame_start(void *window, void *renderer) { (void)window; (void)renderer; if (script) script(); }
static RrhkMachine machine = {
    .ini_section = L"TestShape", .console_name = "Test shape", .table_players = 1, .players = players,
    .actions = actions, .action_count = 6, .up = 0, .down = 1, .left = 2, .right = 3, .start = 5,
    .max_width = 320, .max_height = 240, .frame_seconds = 1.0 / 60.0, .pointer_section = L"TestShape.Pointer", .pointer_max = 8,
    .reset = reset, .run_frame = run_frame, .pause = pause_machine, .pixels = pixels,
    .visible_width = width, .visible_height = height, .raster_height = height, .display_width = told, .tv_width = console_tv,
    .audio = audio, .interpreted = zero, .audio_interpreted = zero, .native_caption = RRHK_CORE_CAPTION, .frame_start = frame_start, .pointer_input = pointer_input, .pointer_players = 2, .input_frame = input_frame};
const RrhkMachine *rrhk_adapter(void) { return &machine; }

static void be_rows(int which, bool fifty, int rows) {
    static char named[80];
    console = which; pal = fifty; rows_now = rows;
    snprintf(named, sizeof named, "%s, %s", consoles[which].name, fifty ? "50 Hz" : "60 Hz"); where = named;
    machine.pointer = consoles[which].pointer;
    machine.game_rect = sms() ? sms_game_rect : NULL;
    full_crop = (SDL_Rect){0, 0, 256, height()}; crop = (SDL_Rect){256 - width(), 0, width(), height()};
    for (int y = 0; y < height(); ++y) for (int x = 0; x < width(); ++x) picture[y * machine.max_width + x] = 0xff000000u | (uint32_t)(x << 8) | (uint32_t)y;
}
static void be(int which, bool fifty) { be_rows(which, fifty, 0); }
static void run(void (*next)(void)) { script = next; stop = false; frames = 0; mouse_x = -1; rrhk_main(&machine, "Shape", 2); }

/* ---- the places ---- */
static const struct { int w, h; } screens[] = {{1366, 768}, {1280, 1024}};
static const struct { double x, y; } points[] = {{0.02, 0.03}, {0.5, 0.5}, {0.31, 0.72}, {0.97, 0.96}};
enum { SCREENS = 2, PLACES = 4, PLAYER_SIZES = 2, BORDERS = 2, DEVICES = 2 };
static int at, part, aim_x, aim_y, screen_x, screen_y;
/* Every place, one after the other: true while there is one. */
static bool place(int *tv, int *mode, int *screen, int *size, int *border, int *device, int *point) {
    int n = at;
    *point = n % PLACES; n /= PLACES; *device = n % DEVICES; n /= DEVICES; *tv = n % 2; n /= 2; *mode = n % 4; n /= 4;
    *size = n % PLAYER_SIZES; n /= PLAYER_SIZES; *border = n % BORDERS; n /= BORDERS; *screen = n;
    return n < SCREENS;
}
static void places_script(void) {
    RrhkUi *ui = rrhk_ui();
    SDL_Window *window = rrhk_window();
    SDL_Renderer *renderer = SDL_GetRenderer(window);
    static char named[200];
    int tv, mode, screen, size, border, device, point;
    if (!frames) { at = part = 0; ui->pointer_shape = 2; ui->filter = 0; }
    while (place(&tv, &mode, &screen, &size, &border, &device, &point) && ((border && !mode) || (device && point > 1))) ++at;      /* no border in a window */
    if (!place(&tv, &mode, &screen, &size, &border, &device, &point)) { stop = true; return; }
    snprintf(named, sizeof named, "%s, %s, %s, mode %d, %dx%d, size %d, border %d, device %d, point %d", consoles[console].name, pal ? "50 Hz" : "60 Hz", tv ? "TV" : "square", mode,
             screens[screen].w, screens[screen].h, size, border, device, point);
    where = named;
    if (part == 0) {
        ui->tv_shape = tv; ui->fullscreen = mode; ui->border = border ? 2 : 0;
        for (int k = 0; k < 2; ++k) { ui->fit_w[k] = size ? 130 : 100; ui->fit_h[k] = size ? 90 : 100; }
        rrhk_window_kit_resize(false);
        SDL_SetWindowSize(window, screens[screen].w, screens[screen].h);
        ++part; return;
    }
    const SDL_Rect dst = rrhk_game_rect(renderer);
    if (part == 1) {
        int ow, oh;
        SDL_GetRendererOutputSize(renderer, &ow, &oh);
        CHECK(ow == screens[screen].w && oh == screens[screen].h);
        const int shown = tv ? console_tv() : told();
        if (mode != 3 && !size) {                                          /* as wide as the shape says, whatever the scale */
            CHECK(abs(dst.w * height() - shown * dst.h) <= shown + height());
            CHECK(mode == 2 || dst.h % height() == 0);
            CHECK(abs(2 * dst.x + dst.w - ow) <= 1 && abs(2 * dst.y + dst.h - oh) <= 1 && dst.w <= ow && dst.h <= oh);
        }
        if (mode == 3 && !size && !border) CHECK(dst.w == ow && dst.h == oh);
        if (mode == 2) { ui->fit_w[0] = ui->fit_w[1] = ui->fit_h[0] = ui->fit_h[1] = 100; const SDL_Rect plain = rrhk_game_rect(renderer);
            CHECK(SDL_fabs(rrhk_picture_shape() - (double)plain.w / plain.h) < 0.02); ui->fit_w[0] = ui->fit_w[1] = size ? 130 : 100; ui->fit_h[0] = ui->fit_h[1] = size ? 90 : 100; }
        aim_x = (int)(points[point].x * told()); aim_y = (int)(points[point].y * height());
        screen_x = dst.x + (int)((aim_x + 0.5) * dst.w / told()); screen_y = dst.y + (int)((aim_y + 0.5) * dst.h / height());
        if (!rrhk_picture_seen(renderer, screen_x, screen_y)) { part = 0; ++at; return; }     /* under the border, past the screen */
        if (device) {
            int left = 0, top = 0;
            mouse_x = -1;
            SDL_GetWindowPosition(window, &left, &top);
            const RrhkRawMouse r = {.flags = 1, .buttons = 1, .primary = {left, top, ow, oh}, .desktop = {left, top, ow, oh}, .x = (long)((screen_x + 0.5) * 65535 / ow), .y = (long)((screen_y + 0.5) * 65535 / oh)};
            /* two of them, or the system's mouse stays the gun's */
            rrhk_mice_raw(301, "Gun", &r); rrhk_mice_raw(302, "Gun 2", &(RrhkRawMouse){.flags = 1, .buttons = 1, .primary = r.primary, .desktop = r.desktop});
        } else { mouse_x = screen_x; mouse_y = screen_y; }
        ++part; return;
    }
    if (part == 2) { ++part; return; }                                      /* sampled, drawn */
    const int off = dst.w < 2 * told() || device, off_y = dst.h < 2 * height() || device;      /* the middle of so small a pixel is no point of the screen */
    CHECK(!seen.offscreen && seen.fire && abs(seen.x - aim_x) <= off && abs(seen.y - aim_y) <= off_y);
    Uint32 drawn = 0;
    CHECK(SDL_RenderReadPixels(renderer, &(SDL_Rect){screen_x, screen_y, 1, 1}, SDL_PIXELFORMAT_ARGB8888, &drawn, 4) == 0);
    CHECK(abs((int)(drawn >> 8 & 0xffff) - aim_x * width() / told()) <= 1 && abs((int)(drawn & 0xff) - aim_y) <= 1);
    if (device) for (int id = 301; id < 303; ++id) { rrhk_mice_raw(id, NULL, &(RrhkRawMouse){.buttons = 2}); rrhk_mice_removed(id); }
    mouse_x = -1; part = 0; ++at;
}

static void key(SDL_Scancode code);
/* ---- a pad's crosshair, and every look of F3 ---- */
static SDL_Joystick *stick;
static void crosshair_script(void) {
    RrhkUi *ui = rrhk_ui();
    static int start_x, kept_x, kept_y;
    if (frames == 0) { ui->pads[0] = SDL_GameControllerOpen(0); CHECK(ui->pads[0] != NULL); ui->pointer_speed = 5; ui->tv_shape = 0; ui->fullscreen = 2; }
    if (frames == 2) start_x = ui->gun[0].x;
    if (frames == 2) SDL_JoystickSetVirtualAxis(stick, SDL_CONTROLLER_AXIS_LEFTX, (Sint16)(start_x > told() / 2 ? -32767 : 32767));
    if (frames == 12) SDL_JoystickSetVirtualAxis(stick, SDL_CONTROLLER_AXIS_LEFTX, 0);
    if (frames == 15) { kept_x = ui->gun[0].x; kept_y = ui->gun[0].y; CHECK(abs(kept_x - start_x) > 5); ui->tv_shape = 1; }
    if (frames == 18) { CHECK(ui->gun[0].x == kept_x && ui->gun[0].y == kept_y && !ui->gun[0].offscreen); }
    if (frames == 20) stop = true;
}
/* F3's looks, all of them, one after the other: each fills the television's place, and nothing beside it. */
static void looks_script(void) {
    RrhkUi *ui = rrhk_ui();
    static int seen_looks;
    SDL_Renderer *renderer = SDL_GetRenderer(rrhk_window());
    if (frames == 0) { seen_looks = 0; ui->pointer_shape = 2; ui->tv_shape = 1; ui->fullscreen = 2; ui->border = 0; rrhk_window_kit_resize(false); SDL_SetWindowSize(rrhk_window(), 1280, 720); }
    if (frames < 4 || frames % 4) return;
    const SDL_Rect dst = rrhk_game_rect(renderer);
    Uint32 left = 0, inside = 0, right = 0;
    CHECK(dst.h == 720 && abs(dst.w * height() - console_tv() * dst.h) <= console_tv() + height() && dst.x > 8);
    SDL_RenderReadPixels(renderer, &(SDL_Rect){dst.x - 4, 500, 1, 1}, SDL_PIXELFORMAT_ARGB8888, &left, 4);
    SDL_RenderReadPixels(renderer, &(SDL_Rect){dst.x + dst.w + 3, 500, 1, 1}, SDL_PIXELFORMAT_ARGB8888, &right, 4);
    for (int k = 0; k < 8 && !(inside & 0xffffff); ++k) SDL_RenderReadPixels(renderer, &(SDL_Rect){dst.x + dst.w * 9 / 10, 500 + k, 1, 1}, SDL_PIXELFORMAT_ARGB8888, &inside, 4);
    CHECK(!(left & 0xffffff) && !(right & 0xffffff) && (inside & 0xffffff));
    seen_looks |= 1 << ui->filter;
    if (frames == 4 * 16) { CHECK(seen_looks >= 0x1f); stop = true; return; }
    key(SDL_SCANCODE_F3);
}

/* ---- the row ---- */
static int ini(const wchar_t *name) { return rr_ini_int(L"TestShape.Video", name, -1, rrhk_ui()->ini_file); }
static void key(SDL_Scancode code) {
    SDL_Event event;
    SDL_zero(event);
    event.type = SDL_KEYDOWN; event.key.state = SDL_PRESSED; event.key.keysym.scancode = code; event.key.keysym.sym = SDL_GetKeyFromScancode(code);
    SDL_PushEvent(&event);
    event.type = SDL_KEYUP; event.key.state = SDL_RELEASED;
    SDL_PushEvent(&event);
}
static int kept_w, kept_h, row_at;
/* the window of a Master System counts its left column, blanked or not: the picture keeps its scale when a game blanks it */
static int window_width(bool tv) { return !tv ? sms() ? 256 : told() : sms() ? rrhk_tv_width(256, 256, pal) : console_tv(); }
/* A window of a whole scale of the picture. At 1x there is no smaller scale to fall to: the window is the picture shown, its column blanked. */
static bool window_whole(bool tv, int w, int h) {
    const int k = h / height();
    return k >= 1 && h % height() == 0 && w == (k > 1 ? window_width(tv) : tv ? console_tv() : told()) * k;
}
/* The window has taken the picture's size, at a whole scale, and keeps it for longer than a new shape waits (FIT_SHAPE_MS). It waits for that
 * state, never for a time: on a busy PC the opening alone can last seconds, and the kit sizes the window from the first frame on. True too
 * after WAIT_MS without it: the checks that follow then say what is wrong. */
enum { HELD_MS = 700, WAIT_MS = 20000 };
static Uint64 waited_from, held_from;
static bool window_there(bool tv) {
    int w = 0, h = 0;
    const Uint64 now = SDL_GetTicks64();
    if (!waited_from) waited_from = now;
    SDL_GetWindowSize(rrhk_window(), &w, &h);
    if (rrhk_window_fit_state(NULL, NULL) < 1 || !window_whole(tv, w, h)) held_from = 0;
    else if (!held_from) held_from = now;
    if (!(held_from && now - held_from >= HELD_MS) && now - waited_from < WAIT_MS) return false;
    waited_from = held_from = 0;
    return true;
}
static void row_script(void) {
    RrhkUi *ui = rrhk_ui();
    SDL_Window *window = rrhk_window();
    int w = 0, h = 0;
    SDL_GetWindowSize(window, &w, &h);
    switch (row_at) {
    case 0:
        if (!window_there(false)) return;                                           /* the opening's own sizing is over */
        CHECK(!ui->tv_shape && ini(L"picture_shape") <= 0);
        CHECK(w == window_width(false) * (h / height()) && h % height() == 0);                       /* square, by default: the window as it always was */
        kept_w = w; kept_h = h;
        rrhk_open_graphics();
        CHECK(rrhk_option_index(RRHK_KEY_TV_SHAPE) == rrhk_option_index(RRHK_KEY_FIT) + 1 && rrhk_option_part(rrhk_option_index(RRHK_KEY_TV_SHAPE)) == RRHK_PART_GRAPHICS);
        CHECK(rrhk_option_note(rrhk_option_index(RRHK_KEY_TV_SHAPE)) && !strcmp(rrhk_option_note(rrhk_option_index(RRHK_KEY_TV_SHAPE)), "Wider or narrower, as on an old TV set."));
        CHECK(!rrhk_option_key_run(RRHK_KEY_TV_SHAPE));                    /* a match lets each player choose */
        rrhk_option_select(rrhk_option_index(RRHK_KEY_TV_SHAPE)); key(SDL_SCANCODE_RETURN); ++row_at; break;
    case 1: ++row_at; break;
    case 2:                                                                /* two turns later: the window is there already */
        CHECK(ui->tv_shape == 1 && ini(L"picture_shape") == 1 && !strcmp(ui->status, "TV"));
        CHECK(h == kept_h && w == window_width(true) * (kept_h / height()));
        rr_language_set(1); ui->language = 1; key(SDL_SCANCODE_RETURN); ++row_at; break;
    case 3: ++row_at; break;
    case 4:
        CHECK(!ui->tv_shape && ini(L"picture_shape") == 0 && !strcmp(ui->status, "Pixels carres") && w == kept_w && h == kept_h);
        rr_language_set(0); ui->language = 0; key(SDL_SCANCODE_RETURN); ++row_at; break;
    case 5: CHECK(ui->tv_shape == 1); stop = true; ui->menu = 0; ++row_at; break;
    default: break;
    }
}
/* A game that takes another shape in its first moments, after an opening as slow as a busy PC's (first turn) or a quick one: the window ends
 * at a whole scale of the last picture. Each starts from the window of the one before, of another shape. */
static const struct { int from, from_rows, to, to_rows; bool fifty; } early[] = {
    {SMS, 0, SMS_BLANKED, 0, true}, {SMS_BLANKED, 0, SMS, 0, true}, {SMS, 0, SMS, 224, true}, {SMS, 224, SMS, 0, false}, {MD256, 0, MD320, 0, false}, {MD320, 0, MD256, 0, true}, {SMS, 0, SMS, 0, true}};
static int early_at, early_tv, early_slow;
static void early_script(void) {
    int w = 0, h = 0;
    if (!frames) { rrhk_ui()->tv_shape = early_tv; rrhk_ui()->fullscreen = 0; rrhk_ui()->filter = 0; waited_from = held_from = 0; if (early_slow) SDL_Delay(1300); }
    if (frames == 3) be_rows(early[early_at].to, early[early_at].fifty, early[early_at].to_rows);
    if (frames <= 3 || !window_there(early_tv != 0)) return;
    SDL_GetWindowSize(rrhk_window(), &w, &h);
    CHECK(window_whole(early_tv != 0, w, h));
    stop = true;
}
static void again_script(void) {                                           /* the next start: the window opens so, from its first frame */
    int w = 0, h = 0;
    if (frames) return;
    SDL_GetWindowSize(rrhk_window(), &w, &h);
    CHECK(rrhk_ui()->tv_shape == 1 && h >= height() && h % height() == 0 && w == window_width(true) * (h / height()));
    machine.widescreen = true; rrhk_ui()->widescreen = 1;                  /* 16:9 comes first */
    CHECK(rrhk_shown_width() == (height() * 16 + 4) / 9);
    rrhk_ui()->widescreen = 0; machine.widescreen = false;
    CHECK(rrhk_shown_width() == console_tv());
    stop = true;
}
static void without_script(void) {                                         /* the file says TV; this machine has no such shape */
    if (frames) return;
    CHECK(!rrhk_ui()->tv_shape && rrhk_option_index(RRHK_KEY_TV_SHAPE) < 0 && rrhk_shown_width() == told());
    stop = true;
}

/* A screenshot whose frame cannot be read back (always so in a build with RRHK_SHOT_RAW): the self-test's Python half reads the files' sizes. */
static void shot_script(void) {
    if (!frames) { rrhk_ui()->filter = 0; unreadable = true; }
    if (frames != 2 && frames != 5) { if (frames == 60) { unreadable = false; stop = true; } return; }     /* the run's end waits for the file */
    SDL_Event press;                                                       /* held for a few turns, as a real press is */
    SDL_zero(press);
    press.type = frames == 2 ? SDL_KEYDOWN : SDL_KEYUP; press.key.state = frames == 2 ? SDL_PRESSED : SDL_RELEASED;
    press.key.keysym.scancode = SDL_SCANCODE_F10; press.key.keysym.sym = SDLK_F10;
    SDL_PushEvent(&press);
}
static void shots(void) {
    static const struct { int columns; bool tv; const char *title; } taken[] = {{512, true, "512 TV"}, {512, false, "512 square"}, {256, true, "256 TV"}, {256, false, "256 square"}};
    machine.max_width = 512;
    for (int n = 0; n < (int)SDL_arraysize(taken); ++n) {
        rr_ini_set(L"TestShape.Video", L"picture_shape", taken[n].tv ? L"1" : L"0", rrhk_ui()->ini_file);
        columns_now = taken[n].columns; be(SNES, true); script = shot_script; stop = false; frames = 0; mouse_x = -1;
        rrhk_main(&machine, taken[n].title, 2);
        CHECK(!unreadable && rrhk_ui()->tv_shape == taken[n].tv);
    }
    machine.max_width = 320; columns_now = 0;
}

int main(int argc, char **argv) {
    SDL_SetMainReady();
    if (argc > 1) {                          /* another start of the program, on what the first one kept: no window before it */
        if (argv[1][0] == 'p') be(MD320, true); else be(SNES, false);
        run(again_script);
        printf("%d checks, %d failure(s), the next start\n", checks, failures);
        return failures ? 1 : 0;
    }
    wchar_t kept_shape[8];
    CHECK(rrhk_tv_width(256, 256, false) == 293 && rrhk_tv_width(256, 256, true) == 355 && rrhk_tv_width(248, 256, false) == 283 && rrhk_tv_width(1, 1, false) == 293);
    for (int which = 0; which < CONSOLES; ++which) for (int fifty = 0; fifty < 2; ++fifty) { be(which, fifty != 0); run(places_script); }
    if (SDL_InitSubSystem(SDL_INIT_GAMECONTROLLER) == 0) {
        const int index = SDL_JoystickAttachVirtual(SDL_JOYSTICK_TYPE_GAMECONTROLLER, SDL_CONTROLLER_AXIS_MAX, SDL_CONTROLLER_BUTTON_MAX, 0);
        stick = index >= 0 ? SDL_JoystickOpen(index) : NULL;
        CHECK(stick != NULL);
        if (stick) { SDL_JoystickSetVirtualAxis(stick, SDL_CONTROLLER_AXIS_TRIGGERLEFT, -32768); SDL_JoystickSetVirtualAxis(stick, SDL_CONTROLLER_AXIS_TRIGGERRIGHT, -32768); }
        for (int which = 0; stick && which < CONSOLES; ++which) { be(which, false); run(crosshair_script); }
    }
    be(SNES, false); run(looks_script); be(SMS, false); run(looks_script);
    for (int which = 0; which < CONSOLES; ++which) {
        be(which, which & 1); row_at = 0;
        rr_ini_set(L"TestShape.Video", L"picture_shape", L"0", rrhk_ui()->ini_file); rr_ini_set(L"TestShape.Video", L"display_mode", L"0", rrhk_ui()->ini_file);
        run(row_script); CHECK(row_at == 6);
        run(again_script);
        machine.tv_width = NULL; run(without_script); machine.tv_width = console_tv;
    }
    for (int n = 0; n < 2 * (int)SDL_arraysize(early) + 3; ++n) {             /* all of them in both shapes, then the first three after a slow opening */
        early_at = n % (int)SDL_arraysize(early); early_tv = n / (int)SDL_arraysize(early) & 1; early_slow = n >= 2 * (int)SDL_arraysize(early);
        be_rows(early[early_at].from, early[early_at].fifty, early[early_at].from_rows); run(early_script);
    }
    rr_ini_get(L"TestShape.Video", L"picture_shape", L"0", kept_shape, 8, rrhk_ui()->ini_file);
    shots();
    rr_ini_set(L"TestShape.Video", L"picture_shape", kept_shape, rrhk_ui()->ini_file);              /* the next starts read what the row left */
    printf("%d checks, %d failure(s)\n", checks, failures);
    return failures ? 1 : 0;
}
