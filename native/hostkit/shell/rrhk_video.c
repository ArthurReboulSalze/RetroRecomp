/* Picture presentation: texture, filters (sharp, xBR, Scale2x, strong and light scanlines),
 * the placement of the picture in the window and the reticle. */
#ifndef SDL_MAIN_HANDLED
#define SDL_MAIN_HANDLED
#endif
#include <SDL.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include "scale2x.h"
#include "console16_video.h"
#include "platform_io.h"
#include "runtime_i18n.h"
#include "display_settings.h"
#include "hostkit/hostkit_internal.h"
#define RRHK_KIT_SHADERS 1           /* SameBoy, Authentic GBC and Hyllian on the card too (rrhk_crt_shader.inc) */
#include "rrhk_crt_shader.inc"     /* D35 stage 2: the CRT looks on the graphics card */

/* Scale2x into a store of store_w x store_h source pixels (the target is twice that, store_w * 2 pixels a row). */
static void scale2x_store(const uint32_t *source, int pitch, int store_w, int store_h, int width, int height, uint32_t *target) {
    rr_scale2x(source, width, height, pitch, target, store_w * 2);
    /* Linear sampling at a partial viewport's edge must see the edge color,
     * never the unused part of the maximum-size texture (e.g. 256-wide MD). */
    int target_pitch = store_w * 2;
    if (width < store_w)
        for (int y = 0; y < height * 2; ++y)
            target[y * target_pitch + width * 2] = target[y * target_pitch + width * 2 - 1];
    if (height < store_h)
        memcpy(target + height * 2 * target_pitch, target + (height * 2 - 1) * target_pitch,
            (size_t)(width * 2 + (width < store_w)) * sizeof(*target));
}

void rrhk_scale2x(const uint32_t *source, uint32_t *target) {
    const RrhkMachine *m = rrhk.machine;
    scale2x_store(source, m->max_width, m->max_width, m->max_height, m->visible_width(), m->visible_height(), target);
}

/* 1.7.6: a game shown at 16:9 (its own anamorphic widescreen option, RrhkMachine.widescreen) is 16 wide for 9 high. D74: a console's picture as
 * wide as on a television, when the player chose it. The machine, the pointer and the guns never hear of either. */
int rrhk_shown_width(void) {
    const RrhkMachine *m = rrhk.machine;
    if (m->widescreen && rrhk.widescreen) return (m->raster_height() * 16 + 4) / 9;
    return m->tv_width && rrhk.tv_shape ? m->tv_width() : m->display_width();
}
/* The picture's rectangle in an output of w x h in display mode `mode` (0 window, 1 Pixel, 2 Fit, 3 stretched). */
static SDL_Rect placed_mode(int w, int h, int mode) {
    const RrhkMachine *m = rrhk.machine;
    SDL_Rect own;
    /* 1.7.4: the stretched mode fills the whole output, the aspect ignored, on every machine. It comes before the machine's own
     * placement (Master System and Game Gear crops, computers' aspect): what the machine shows of its picture is unchanged, the
     * rectangle it is drawn into is the screen. */
    if (mode == 3) return (SDL_Rect){0, 0, w, h};
    if (m->game_rect && m->game_rect(w, h, mode, &own)) return own;
    int density = m->visible_height() / m->raster_height();
    int horizontal = m->visible_width() / m->display_width();
    if (horizontal > density) density = horizontal;
    /* Scale2x doubles every pixel: from 2x up, whole pairs only. */
    if (m->even_scale2x && rrhk.filter == 2 && density < 2 && w >= 2 * m->display_width() && h >= 2 * m->raster_height()) density = 2;
    /* Divergence 9 (decided, D2): whole pixels, centred, in the window and in the first fullscreen mode; only the second
     * fullscreen mode (Fit) stretches to the largest size that keeps the aspect. */
    Rr16Rect r = rr16_video_rect(w, h, rrhk_shown_width(), m->raster_height(), density, mode != 2);
    SDL_Rect rect = {r.x, r.y, r.w, r.h};
    return rect;
}
/* In the window the picture keeps whole pixels, as in Pixel mode (D2); D63 sizes the window to a whole multiple of it. */
static SDL_Rect placed(int w, int h) { return placed_mode(w, h, rrhk.fullscreen); }

/* D63 (Arthur, 7 December 2026: « le jeu colle a la fenetre ... sur toutes les consoles », then: the nearest pixel-perfect size): the
 * window is sized to a whole multiple of the picture, so the picture, at whole pixels as Pixel mode places it (the same rule in the
 * window and in full screen, computers' non-square pixels included), fills it with no band.
 * - The sizes: the picture's rectangle at each whole scale, found by asking the placement itself (placed_mode, mode 0): the largest
 *   the screen's usable area holds, then each smaller one the output one pixel short of it gives; their step is the picture at 1x.
 *   The window for a scale is the smallest output that gives it (a Master System that keeps its scale from its full picture while a
 *   game blanks the left column: that column's width is counted).
 * - The player's resize is snapped once it is over: RESIZED only notes that one happened; the frame loop (rrhk_window_fit_tick)
 *   acts after FIT_QUIET_MS without another, on the window's real size (SDL_GetWindowSize: Windows queues a drag's events, each with
 *   the dragged side moved and the other at its start). The side that moved most, against the size the window had settled at before
 *   the drag (a corner: the larger change), chooses the nearest scale; never under 1x, never past the largest the area holds.
 * - The kit's own sizes (the opening's remembered size, back from full screen, a computer's player.cfg) are never reshaped:
 *   rrhk_window_kit_resize opens FIT_KIT_MS in which RESIZED only records the size; at the opening the window takes the nearest
 *   multiple at its first frames.
 * - A new picture shape (a game's own video mode, the Master System crop, the 16:9 option), once it has held FIT_SHAPE_MS: the
 *   multiple of the new picture nearest the window's height (the same multiple when the picture's height is the same).
 * - Moved back inside the usable area when it would pass its edge.
 * Nothing in full screen, maximised or minimised, or in a test run at a fixed size (RETRORECOMP_HOST_TEST_WINDOW). */
enum { FIT_QUIET_MS = 250, FIT_KIT_MS = 400, FIT_SHAPE_MS = 500, FIT_SCALES = 64 };
static struct { int w, h, scale, unit_w, unit_h; double shape; bool pending, display_moved; Uint64 quiet_at, kit_until, shape_since; } fit;

static bool fit_skipped(SDL_Window *win) {
    return !win || rrhk.fullscreen || getenv("RETRORECOMP_HOST_TEST_WINDOW") ||
           (SDL_GetWindowFlags(win) & (SDL_WINDOW_MAXIMIZED | SDL_WINDOW_FULLSCREEN | SDL_WINDOW_MINIMIZED));
}
/* The window sizes of the whole scales 1..n (sizes[k - 1]) whose window fits room_w x room_h; 0: none (a picture larger than the
 * room at 1x, or a placement that is not whole-pixel: no snap). The step is measured where every picture has several: the
 * rectangle in a very large output and the one an output one pixel short of it gives. */
/* The picture's step at whole pixels (its size at 1x, output pixels), measured where every picture has several: the rectangle in a
 * large output and the one an output one pixel short of it gives. Large enough for two steps of the widest picture (2048), small
 * enough that a Master System keeping its scale from its full 256 columns while 248 are shown still steps one at a time. */
static bool fit_step(int *unit_w, int *unit_h) {
    enum { LARGE = 4096 };
    const SDL_Rect big = placed_mode(LARGE, LARGE, 0);
    if (big.w <= 0 || big.h <= 0) return false;
    const SDL_Rect next = placed_mode(big.w - 1, big.h - 1, 0);
    *unit_w = big.w - next.w; *unit_h = big.h - next.h;
    return *unit_w > 0 && *unit_h > 0 && !(big.w % *unit_w) && !(big.h % *unit_h) && big.w / *unit_w == big.h / *unit_h;
}
/* The output sizes of the whole scales 1..n (sizes[k - 1]) that fit room_w x room_h (output pixels); 0: none (a picture larger
 * than the room at 1x, or a placement that is not whole-pixel: no snap). Each is the smallest output that gives its scale. */
static int fit_scales(int room_w, int room_h, SDL_Point *sizes) {
    int unit_w = 0, unit_h = 0, n = 0;
    if (!fit_step(&unit_w, &unit_h)) return 0;
    for (int k = 1; k <= FIT_SCALES; ++k) {
        const int pw = unit_w * k, ph = unit_h * k;
        if (pw > room_w || ph > room_h) break;
        int cw = pw, ch = ph;
        for (int grow = 0; grow < pw && placed_mode(cw, ch, 0).w < pw; ++grow) ++cw;
        for (int grow = 0; grow < ph && placed_mode(cw, ch, 0).h < ph; ++grow) ++ch;
        const SDL_Rect r = placed_mode(cw, ch, 0);
        if (r.w != pw || r.h != ph || cw > room_w || ch > room_h) break;
        sizes[n++] = (SDL_Point){cw, ch};
    }
    return n;
}
void rrhk_window_kit_resize(bool refit_shape) {
    fit.kit_until = SDL_GetTicks64() + FIT_KIT_MS;
    fit.pending = false;
    fit.w = fit.h = 0;                       /* the settled size is read again once the kit's resize is over */
    if (refit_shape) { fit.shape = 0.0; fit.scale = -1; }     /* the opening: the largest multiple its size holds, first frames */
}
void rrhk_window_display_changed(void) { fit.display_moved = true; }   /* another screen: its own usable area */
void rrhk_window_shape_changed(void) { const Uint64 now = SDL_GetTicks64(); fit.shape_since = now > FIT_SHAPE_MS ? now - FIT_SHAPE_MS : 1; }
void rrhk_window_resized(SDL_Window *win) {
    int w = 0, h = 0;
    if (!win) return;
    SDL_GetWindowSize(win, &w, &h);
    if (SDL_GetTicks64() < fit.kit_until || fit_skipped(win)) { fit.pending = false; return; }
    if (fit.w && fit.h && w == fit.w && h == fit.h) return;      /* our own snap coming back, or no change */
    fit.pending = true;
    fit.quiet_at = SDL_GetTicks64();
}
/* The window to the nearest whole multiple of the picture: `scale` 0, the nearest to w x h by the side kept; -1, the largest whose
 * height h holds, at least 1x (the opening); inside the usable area. */
static void snap_to(SDL_Window *win, int w, int h, bool keep_width, int scale) {
    SDL_Point sizes[FIT_SCALES];
    SDL_Rect usable = {0, 0, 1 << 15, 1 << 15};
    int top = 0, left = 0, bottom = 0, right = 0;
    const int display = SDL_GetWindowDisplayIndex(win);
    const bool bounded = display >= 0 && SDL_GetDisplayUsableBounds(display, &usable) == 0;
    if (bounded) SDL_GetWindowBordersSize(win, &top, &left, &bottom, &right);
    /* the picture is placed in output pixels, the window is sized in the window's own units (a scaled Wayland or macOS screen:
     * two output pixels to one): the room is turned into output pixels, each size back into window units */
    int ow = 0, oh = 0;
    SDL_Renderer *renderer = SDL_GetRenderer(win);
    const double px = renderer && SDL_GetRendererOutputSize(renderer, &ow, &oh) == 0 && ow > 0 && w > 0 ? (double)ow / w : 1.0;
    const int n = fit_scales((int)((usable.w - left - right) * px), (int)((usable.h - top - bottom) * px), sizes);
    for (int i = 0; i < n; ++i) sizes[i] = (SDL_Point){(int)(sizes[i].x / px + 0.5), (int)(sizes[i].y / px + 0.5)};
    fit.shape = rrhk_picture_shape();
    fit_step(&fit.unit_w, &fit.unit_h);
    if (!n) { fit.w = w; fit.h = h; return; }             /* no whole-pixel size: the window stays as it is */
    {   /* the window may go down to 1x (a computer's own minimum was larger: 1x could not be reached) */
        int min_w = 0, min_h = 0;
        SDL_GetWindowMinimumSize(win, &min_w, &min_h);
        if (min_w > sizes[0].x || min_h > sizes[0].y) SDL_SetWindowMinimumSize(win, sizes[0].x, sizes[0].y);
    }
    int k = scale;
    if (k < 0) {                                           /* the opening: never taller than the kit opened it */
        k = 1;
        while (k < n && sizes[k].y <= h) ++k;
    } else if (k == 0) {                                   /* the nearest by the side kept */
        k = 1;
        for (int i = 2; i <= n; ++i) {
            const int here = keep_width ? abs(sizes[i - 1].x - w) : abs(sizes[i - 1].y - h);
            const int best = keep_width ? abs(sizes[k - 1].x - w) : abs(sizes[k - 1].y - h);
            if (here < best) k = i;
        }
    }
    if (k > n) k = n;                                      /* the next multiple does not fit: the largest that does */
    const int tw = sizes[k - 1].x, th = sizes[k - 1].y;
    if (bounded) {
        int x = 0, y = 0;
        SDL_GetWindowPosition(win, &x, &y);
        int nx = x, ny = y;
        if (nx + tw + right > usable.x + usable.w) nx = usable.x + usable.w - tw - right;
        if (ny + th + bottom > usable.y + usable.h) ny = usable.y + usable.h - th - bottom;
        if (nx - left < usable.x) nx = usable.x + left;
        if (ny - top < usable.y) ny = usable.y + top;
        if (nx != x || ny != y) SDL_SetWindowPosition(win, nx, ny);
    }
    fit.w = tw; fit.h = th; fit.scale = k;
    if (tw != w || th != h) SDL_SetWindowSize(win, tw, th);
}
void rrhk_window_fit_tick(SDL_Window *win) {
    if (fit_skipped(win)) { fit.pending = false; fit.w = fit.h = 0; return; }
    const Uint64 now = SDL_GetTicks64();
    if (now < fit.kit_until) return;
    int w = 0, h = 0;
    SDL_GetWindowSize(win, &w, &h);
    if (w <= 0 || h <= 0) return;
    if (!fit.w || !fit.h) { fit.w = w; fit.h = h; }     /* the size it settled at: the opening, back from full screen */
    const double shape = rrhk_picture_shape();
    if (shape <= 0.0) return;
    if (fit.pending) {
        if (now - fit.quiet_at < FIT_QUIET_MS) return;
        /* a pause in a drag that is still going (Linux and others send its events live): the button is still held */
        if (SDL_GetGlobalMouseState(NULL, NULL) & SDL_BUTTON_LMASK) { fit.quiet_at = now; return; }
        fit.pending = false;
        snap_to(win, w, h, (long long)llabs((long long)w - fit.w) * fit.h >= (long long)llabs((long long)h - fit.h) * fit.w, 0);
        return;
    }
    if (fit.display_moved) {                     /* another screen: the multiple nearest the height that this one holds */
        fit.display_moved = false;
        snap_to(win, w, h, false, 0);
        return;
    }
    /* the picture's shape or its step at 1x (an interlaced mode: the same shape, twice the step) */
    int unit_w = 0, unit_h = 0;
    const bool step = fit_step(&unit_w, &unit_h);
    if (fit.shape > 0.0 && fabs(shape - fit.shape) <= fit.shape * 0.005 && (!step || (unit_w == fit.unit_w && unit_h == fit.unit_h))) {
        fit.shape_since = 0;
        return;
    }
    if (fit.shape > 0.0) {                       /* a new picture: once it holds (a game switching modes back and forth waits) */
        if (!fit.shape_since) fit.shape_since = now;
        if (now - fit.shape_since < FIT_SHAPE_MS) return;
    }
    fit.shape_since = 0;
    /* a new picture: the multiple nearest the window's height (the same one when the height of the picture is the same: a Mega Drive
     * at 256 or 320, a Master System's crop, 16:9; a picture twice as tall, a PlayStation's 640 x 480, half as many); the opening:
     * the largest its height holds */
    snap_to(win, w, h, false, fit.scale < 0 ? -1 : 0);
}
int rrhk_window_fit_state(int *w, int *h) { if (w) *w = fit.w; if (h) *h = fit.h; return fit.scale; }

/* The picture's shape as Fit shows it, width over height (the screenshots, D43). */
double rrhk_picture_shape(void) {
    const RrhkMachine *m = rrhk.machine;
    SDL_Rect own;
    if (m->game_rect && m->game_rect(4000, 4000, 2, &own) && own.w > 0 && own.h > 0) return (double)own.w / own.h;
    const int w = m->widescreen && rrhk.widescreen ? 16 : rrhk_shown_width(), h = m->widescreen && rrhk.widescreen ? 9 : m->raster_height();
    return w > 0 && h > 0 ? (double)w / h : 0.0;
}

/* The place the display mode gives the picture in an output of w x h, before the player's own size (D65): inside the border of a
 * camera gun when there is one (D41). */
static SDL_Rect mode_rect(int w, int h) {
    const int room = rrhk_border_room(h);
    if (room <= 0 || w <= 4 * room || h <= 4 * room) return placed(w, h);
    SDL_Rect rect = placed(w - 2 * room, h - 2 * room);
    rect.x += room; rect.y += room;
    return rect;
}
/* The picture as shown: that place at the player's width and height (D65), about its centre. A picture larger than the output is
 * clipped by the renderer; the mapping of the pointer and the guns into the picture stays linear over this rectangle. */
SDL_Rect rrhk_game_rect(SDL_Renderer *renderer) {
    int w, h; SDL_GetRendererOutputSize(renderer, &w, &h);
    SDL_Rect rect = mode_rect(w, h);
    int wide, tall;
    rrhk_fit_now(&wide, &tall);
    if (wide == 100 && tall == 100) return rect;
    const int fw = (int)(((int64_t)rect.w * wide + 50) / 100), fh = (int)(((int64_t)rect.h * tall + 50) / 100);
    return (SDL_Rect){rect.x + (rect.w - fw) / 2, rect.y + (rect.h - fh) / 2, fw, fh};
}

/* D65, « Frame on this screen »: the black borders of the picture the machine shows now. A pixel is lit when a channel is above
 * FIT_DARK; a row or a column with fewer than two lit pixels is black (a stray dot does not stop the framing). Of each axis the
 * smaller border is taken off both sides, so nothing lit is cut. The answer is the size, the same for width and height (no
 * distortion), that makes what is left as large on an output of out_w x out_h as the whole picture was, never past the output:
 * 100 (nothing to gain) to 150. 0: nothing to frame (a black screen, or what is lit is under half the picture: a title on black). */
int rrhk_fit_measure(int out_w, int out_h) {
    enum { FIT_DARK = 16 };
    const RrhkMachine *m = rrhk.machine;
    const uint32_t *pixels = m->pixels();
    const int w = m->visible_width(), h = m->visible_height(), pitch = m->pixel_pitch ? m->pixel_pitch() : m->max_width;
    if (!pixels || w <= 0 || h <= 0 || out_w <= 0 || out_h <= 0) return 0;
    uint8_t *columns = (uint8_t *)calloc((size_t)w, 1);
    if (!columns) return 0;
    int top = -1, bottom = -1, left = -1, right = -1;
    for (int y = 0; y < h; ++y) {
        const uint32_t *row = pixels + (size_t)y * pitch;
        int lit = 0;
        for (int x = 0; x < w; ++x) {
            const uint32_t p = row[x];
            if (((p >> 16) & 255) <= FIT_DARK && ((p >> 8) & 255) <= FIT_DARK && (p & 255) <= FIT_DARK) continue;
            ++lit;
            if (columns[x] < 2) ++columns[x];
        }
        if (lit >= 2) { if (top < 0) top = y; bottom = y; }
    }
    for (int x = 0; x < w; ++x) if (columns[x] >= 2) { if (left < 0) left = x; right = x; }
    free(columns);
    if (top < 0 || left < 0) return 0;
    const int cw = w - 2 * SDL_min(left, w - 1 - right), ch = h - 2 * SDL_min(top, h - 1 - bottom);
    if (cw * 2 < w || ch * 2 < h) return 0;
    const int room = rrhk_border_room(out_h);
    if (room > 0 && out_w > 4 * room && out_h > 4 * room) { out_w -= 2 * room; out_h -= 2 * room; }
    const SDL_Rect base = placed(out_w, out_h);
    if (base.w <= 0 || base.h <= 0) return 0;
    const double framed = SDL_min(out_w * (double)w / ((double)base.w * cw), out_h * (double)h / ((double)base.h * ch));
    const double whole = SDL_min(out_w / (double)base.w, out_h / (double)base.h);
    const int size = (int)(framed / whole * 100.0 + 0.001);
    return SDL_max(100, SDL_min(RRHK_FIT_MAX, size));
}

/* Scale2x doubles the store. A picture that grows (pixel_pitch) past half the renderer's largest texture is shown without it,
 * and so is one whose Scale2x buffer could not be made. */
static bool doubled_size(const RrhkRun *run) {
    if (rrhk.filter != 2) return false;
    if (!run->machine->pixel_pitch) return true;
    return (!run->limit_w || run->store_w * 2 <= run->limit_w) && (!run->limit_h || run->store_h * 2 <= run->limit_h);
}
static bool doubled(const RrhkRun *run) { return doubled_size(run) && !(run->machine->pixel_pitch && run->double_refused); }

/* Scale2x's buffer for the store (a growing picture only: the others keep the buffer made at open). */
static bool upscaled_room(RrhkRun *run) {
    const size_t need = (size_t)run->store_w * 2 * run->store_h * 2;
    if (need <= run->upscaled_pixels) return true;
    uint32_t *grown = (uint32_t *)realloc(run->upscaled, need * sizeof(uint32_t));
    if (!grown) return false;
    run->upscaled = grown; run->upscaled_pixels = need;
    return true;
}

/* The streaming texture of the current filter: twice the size for Scale2x. A growing picture makes Scale2x's buffer first: if it
 * cannot, the texture is the plain one and the picture is shown without Scale2x (never a doubled texture with no content). */
SDL_Texture *rrhk_texture_create(RrhkRun *run) {
    if (run->machine->pixel_pitch) run->double_refused = doubled_size(run) && !upscaled_room(run);
    const int k = doubled(run) ? 2 : 1;
    return SDL_CreateTexture(run->ren, SDL_PIXELFORMAT_ARGB8888, SDL_TEXTUREACCESS_STREAMING, run->store_w * k, run->store_h * k);
}

/* A machine whose picture grows (pixel_pitch, 1.7.0): a larger texture once the picture passes the store, never larger than the
 * renderer takes. The store never shrinks during a run. A store that cannot grow (no texture, or with Scale2x no buffer for it)
 * stays as it was, its texture and buffer untouched: the part that fits is shown, and that size is not tried again until the
 * picture's size changes. */
static void grow_store(RrhkRun *run) {
    const RrhkMachine *m = run->machine;
    int w = m->visible_width(), h = m->visible_height();
    if (run->limit_w && w > run->limit_w) w = run->limit_w;
    if (run->limit_h && h > run->limit_h) h = run->limit_h;
    if (w <= run->store_w && h <= run->store_h) return;
    if (w == run->refused_w && h == run->refused_h) return;
    const int old_w = run->store_w, old_h = run->store_h;
    const bool old_refused = run->double_refused;
    run->store_w = SDL_max(w, run->store_w); run->store_h = SDL_max(h, run->store_h);
    SDL_Texture *texture = rrhk_texture_create(run);
    if (!texture || (doubled_size(run) && run->double_refused && !old_refused)) {
        if (texture) SDL_DestroyTexture(texture);
        run->store_w = old_w; run->store_h = old_h; run->double_refused = old_refused;
        run->refused_w = w; run->refused_h = h;
        return;
    }
    run->refused_w = run->refused_h = 0;
    SDL_SetTextureScaleMode(texture, SDL_ScaleModeNearest);
    SDL_DestroyTexture(run->tex);
    run->tex = texture;
}

_Static_assert(RRHK_CRT_ARCADE == RR_CRT_ARCADE && RRHK_CRT_SHARP == RR_CRT_SHARP && RRHK_CRT_LIGHT == RR_CRT_LIGHT &&
               RRHK_PANEL_DMG == RR_PANEL_DMG && RRHK_PANEL_STN == RR_PANEL_STN && RRHK_PANEL_TFT == RR_PANEL_TFT, "hostkit.h and scanlines.h name the same looks");

/* D35: the LCD's real screen responds slowly: the picture shown is the machine's with `keep` (of 256) of the last one shown left
 * in it, made once per game frame (a menu's redraw shows the same). The machine's picture is only read. Its own copy if the
 * buffer cannot be had (the picture then shows without the response). */
static const uint32_t *lcd_response(RrhkRun *run, const uint32_t *pixels, int width, int height, int pitch, int keep) {
    const size_t need = (size_t)pitch * (size_t)height;
    if (need > run->ghost_size) {
        uint32_t *grown = (uint32_t *)SDL_realloc(run->ghost, need * sizeof *grown);
        if (!grown) { run->ghost_valid = false; return pixels; }
        run->ghost = grown; run->ghost_size = need;
    }
    const bool same = run->ghost_valid && run->ghost_w == width && run->ghost_h == height && run->ghost_pitch == pitch;
    if (same && run->ghost_frame == run->frame) return run->ghost;
    for (int y = 0; y < height; ++y) {
        const uint32_t *in = pixels + (size_t)y * pitch;
        uint32_t *out = run->ghost + (size_t)y * pitch;
        for (int x = 0; x < width; ++x) out[x] = rr_lcd_ghost_pixel(in[x], same ? out[x] : in[x], same ? keep : 0);
    }
    run->ghost_w = width; run->ghost_h = height; run->ghost_pitch = pitch; run->ghost_frame = run->frame; run->ghost_valid = true;
    return run->ghost;
}

/* A test run's capture (RETRORECOMP_HOST_TEST_CAPTURE=<file.bmp>): the output as presented (reticle, menus, notices and a camera gun's
 * border included: rrhk_main.c calls it just before the present), on the last 16 frames (the last one written wins), or every frame of
 * RETRORECOMP_HOST_TEST_CAPTURE_FRAMES=<first>-<last>, each in <file.bmp>.<frame>.bmp. For the before/after pictures of a change to what
 * the kit draws over the game; never in play. */
void rrhk_test_capture(RrhkRun *run, SDL_Renderer *ren) {
    const char *path = run->test_frames ? getenv("RETRORECOMP_HOST_TEST_CAPTURE") : NULL;    /* never read in play */
    if (!path) return;
    const char *range = getenv("RETRORECOMP_HOST_TEST_CAPTURE_FRAMES");
    unsigned long long first = 0, last = 0;
    char one[1024];
    if (range && sscanf(range, "%llu-%llu", &first, &last) == 2) {
        if (run->frame < first || run->frame > last) return;
        snprintf(one, sizeof one, "%s.%llu.bmp", path, (unsigned long long)run->frame);
        path = one;
    } else if (run->frame + 16 < run->test_frames) return;     /* a fast test run presents one frame in eight */
    int w, h;
    if (SDL_GetRendererOutputSize(ren, &w, &h) != 0) return;
    SDL_Surface *shot = SDL_CreateRGBSurfaceWithFormat(0, w, h, 32, SDL_PIXELFORMAT_ARGB8888);
    if (!shot) return;
    if (SDL_RenderReadPixels(ren, NULL, SDL_PIXELFORMAT_ARGB8888, shot->pixels, shot->pitch) == 0 && SDL_SaveBMP(shot, path) == 0)
        fprintf(stderr, "[host] test capture %dx%d: %s\n", w, h, path);
    SDL_FreeSurface(shot);
}

#include "rrhk_flash.inc"     /* D64: the flash of a light gun's shot, not shown */

/* « True colours » (26 December 2026; Arthur on a phone: the looks « dénaturent trop les couleurs »): a look's boost as one gain for the
 * three colours of a pixel, as far as its strongest one allows. Added after the fact it is clipped colour by colour, and an orange turns
 * yellow. On a phone only: a PC keeps the looks its players know. A picture that cannot be copied is drawn the usual way. */
static bool true_colours(void) {
    static int asked = -1;
    if (asked < 0) { const char *v = getenv("RETRORECOMP_TRUE_COLOURS"); asked = v ? v[0] == '1' : RRHK_NO_WINDOW; }
    return asked;
}
static const uint32_t *lit_picture(RrhkRun *run, const uint32_t *pixels, int width, int height, int pitch, int boost) {
    const size_t need = (size_t)pitch * height;
    if (need > run->lit_size) {
        uint32_t *grown = (uint32_t *)SDL_realloc(run->lit, need * sizeof *grown);
        if (!grown) return NULL;
        run->lit = grown; run->lit_size = need;
    }
    uint32_t gain[256];
    rr_lit_gains(gain, boost);
    for (int y = 0; y < height; ++y) {
        const uint32_t *in = pixels + (size_t)y * pitch;
        uint32_t *out = run->lit + (size_t)y * pitch;
        for (int x = 0; x < width; ++x) out[x] = rr_lit_pixel(in[x], gain);
    }
    return run->lit;
}
static volatile bool look_plain_lines;      /* the picture shown has lines too fine for dark ones (scanlines.h); read from the app's own thread */
int rrhk_look_light(void) {      /* measured on the pictures of six games, in linear light, with « true colours »; the black and white panel keeps its own */
    static const int crt[2][RR_CRT_STYLES] = {{[RR_CRT_SOFT] = 43, [RR_CRT_SHARP] = 44, [RR_CRT_ARCADE] = 28, [RR_CRT_LIGHT] = 80, [RR_CRT_HYLLIAN] = 34},
                                              {[RR_CRT_SOFT] = 76, [RR_CRT_SHARP] = 86, [RR_CRT_ARCADE] = 56, [RR_CRT_LIGHT] = 96, [RR_CRT_HYLLIAN] = 63}};      /* no dark lines */
    const int style = rrhk_look_style();
    switch (rrhk.filter) {
    case RR_FILTER_CRT_FLAT: case RR_FILTER_CRT_CURVED: return crt[look_plain_lines][style >= 0 && style < RR_CRT_STYLES ? style : RR_CRT_SOFT];
    case RR_FILTER_LCD: return style < 0 ? 70 : rr_lcd_kind(style) == RR_PANEL_DMG ? 100 : style >= RR_PANELS ? 93 : 78;
    case RR_FILTER_SCANLINES: return look_plain_lines ? 100 : 81;
    case RR_FILTER_SCANLINES_LIGHT: return look_plain_lines ? 100 : 93;
    default: return 100;
    }
}

/* Draw the last picture, with the filter and the reticle, into the back buffer. */
void rrhk_present_picture(RrhkRun *run) {
    const RrhkMachine *m = run->machine;
    SDL_Renderer *ren = run->ren;
    /* 1.7.7: a machine may have no picture yet (a session reopened by a graphics option, its first frame not run while a menu
     * holds it, or a Restart under a menu): a NULL or zero-size picture shows the game's area black and nothing is read. xBR
     * and Scale2x read the picture themselves and crashed on it (the PlayStation's renderer switch, F3). */
    const uint32_t *pixels = m->pixels();
    int width = m->visible_width(), height = m->visible_height(), pitch = m->max_width;
    if (!pixels || width <= 0 || height <= 0) {
        SDL_SetRenderDrawColor(ren, 0, 0, 0, 255); SDL_RenderClear(ren);
        return;
    }
    {
        const int own = m->raster_height();
        look_plain_lines = own > RR_CRT_FINE_LINES || rrhk_game_rect(ren).h < 2 * own;
    }
    pixels = flash_shown(run, pixels, width, height, m->pixel_pitch ? m->pixel_pitch() : m->max_width);
    /* D35: the style of the look (the CRT style; the LCD's panel, -1 for its grid), and the real screen's slow response */
    const int style = rrhk_look_style();
    const int keep = rrhk.filter == RR_FILTER_LCD && style >= 0 ? rr_lcd_panel(style)->ghost : 0;
    /* D35, the 3D machines: a picture drawn at an internal resolution (a graphics page, two rows a line or more) keeps it under
     * the CRT looks, or with « CRT picture: Console resolution » is reduced to the console's lines by halvings (mip levels);
     * a 2D machine's interlaced or high-resolution mode is drawn as before */
    const int lines = m->raster_height();
    const bool raised = m->gfx_option_count > 0 && lines > 0 && height >= 2 * lines;
    int halvings = 0;
    if (raised && rrhk.crt_picture == RRHK_CRT_PICTURE_CONSOLE)
        for (int ratio = height / lines; ratio >= 2 && halvings < 3; ratio /= 2) ++halvings;
    if (keep) pixels = lcd_response(run, pixels, width, height, m->pixel_pitch ? m->pixel_pitch() : m->max_width, keep);
    else run->ghost_valid = false;
    /* D35 stage 2: a CRT look on Direct3D 11 or OpenGL is drawn by the graphics card from the machine's own picture (its
     * pass uploads it); otherwise, or when the pass is unavailable, the stage-1 look below */
    if ((rrhk.filter == RR_FILTER_CRT_FLAT || rrhk.filter == RR_FILTER_CRT_CURVED) && !run->software && !run->crt_pass_off) {
        const SDL_Rect dst = rrhk_game_rect(ren);
        const int rows = m->pixel_pitch ? m->pixel_pitch() : m->max_width;     /* the picture's row pitch, in pixels */
        rrhk_crt_pass_mask(rrhk.crt_mask);
        rrhk_crt_pass_detail(!raised ? 0 : halvings ? -halvings : 1);
        if (rrhk_crt_pass_draw(ren, pixels, width, height, rows, &dst, m->raster_height(), rrhk.filter == RR_FILTER_CRT_CURVED, style)) {
            rrhk_shot_grab(run, ren, &dst);       /* G7: a screenshot is this, before the reticle */
            rrhk_pointer_draw(ren, &dst);
            return;
        }
    }
    /* D35, 16 December 2026: the LCD styles SameBoy and Authentic GBC are drawn by the graphics card, over the real screen's
     * response; where the card's pass cannot draw them, the real screen below (rrhk_look_style gives its panel) */
    if (rrhk.filter == RR_FILTER_LCD && rr_lcd_on_card(rrhk.lcd_style) && !run->software && !run->crt_pass_off && style >= 0) {
        const SDL_Rect dst = rrhk_game_rect(ren);
        if (rrhk_lcd_pass_draw(ren, pixels, width, height, m->pixel_pitch ? m->pixel_pitch() : m->max_width, &dst, rrhk.lcd_style,
                               rr_lcd_kind(style))) {
            rrhk_shot_grab(run, ren, &dst);
            rrhk_pointer_draw(ren, &dst);
            return;
        }
    }
    const int look = rrhk.filter == RR_FILTER_CRT_FLAT ? RR_LOOK_CRT_FLAT : rrhk.filter == RR_FILTER_CRT_CURVED ? RR_LOOK_CRT_CURVED :
                     rrhk.filter == RR_FILTER_LCD ? (style < 0 ? RR_LOOK_LCD : RR_LOOK_LCD_REAL) : -1;
    const int boost = look == RR_LOOK_CRT_FLAT || look == RR_LOOK_CRT_CURVED ? rr_crt_style(style)->boost : look == RR_LOOK_LCD_REAL ? rr_lcd_panel(style)->boost : 0;
    run->look.lit = false;
    if (boost && true_colours()) {
        const SDL_Rect area = rrhk_game_rect(ren);
        const uint32_t *lit = look == RR_LOOK_LCD_REAL && !rr_look_lcd_fits(&area, width, height) ? NULL :      /* drawn plain then */
                              lit_picture(run, pixels, width, height, m->pixel_pitch ? m->pixel_pitch() : m->max_width, boost);
        if (lit) { pixels = lit; run->look.lit = true; }
    }
    if (m->pixel_pitch) {
        /* The rows of the picture are pixel_pitch apart; only the visible part is uploaded (the buffer may be smaller than the store). */
        pitch = m->pixel_pitch();
        grow_store(run);
        width = SDL_min(width, run->store_w); height = SDL_min(height, run->store_h);
        if (doubled(run)) {
            /* the buffer is the store's size: rrhk_texture_create made it before the doubled texture */
            scale2x_store(pixels, pitch, run->store_w, run->store_h, width, height, run->upscaled);
            SDL_Rect area = {0, 0, width * 2 + (width < run->store_w), height * 2 + (height < run->store_h)};
            SDL_UpdateTexture(run->tex, &area, run->upscaled, run->store_w * 2 * 4);
        } else {
            SDL_Rect area = {0, 0, width, height};
            SDL_UpdateTexture(run->tex, &area, pixels, pitch * 4);
        }
    } else if (rrhk.filter == 2) { rrhk_scale2x(pixels, run->upscaled); SDL_UpdateTexture(run->tex, NULL, run->upscaled, m->max_width * 2 * 4); }
    else {
        /* 1.9.0: only the visible rectangle, the part the copy below draws (a smaller picture left the rest uploaded for nothing) */
        SDL_Rect area = {0, 0, width, height};
        SDL_UpdateTexture(run->tex, &area, pixels, m->max_width * 4);
    }
    SDL_Rect dst = rrhk_game_rect(ren);
    SDL_SetRenderDrawColor(ren, 0, 0, 0, 255); SDL_RenderClear(ren);
    int texture_scale = doubled(run) ? 2 : 1;
    SDL_Rect source = {0, 0, width * texture_scale, height * texture_scale};
    SDL_Texture *smooth = rrhk.filter == 1 ? rr_xbr_update(ren, &run->xbr, pixels, width, height, pitch) : NULL;
    /* D35: the CRT and LCD looks draw the picture themselves; one that cannot (a size the LCD grid does not fit, no texture)
     * leaves it to the plain copy */
    SDL_Texture *look_texture = run->tex;
    SDL_Rect look_source = source;
    if (halvings && (look == RR_LOOK_CRT_FLAT || look == RR_LOOK_CRT_CURVED)) {
        SDL_Rect reduced;
        SDL_Texture *half = rr_look_reduce(ren, &run->look, run->tex, &source, halvings, &reduced);
        if (half) { look_texture = half; look_source = reduced; }
    }
    run->look.mask_size = rrhk.crt_mask;
    run->look.moving = rrhk_fit_held();        /* D65: the overlays of the picture's size wait a little while the bar's slider moves */
    if (smooth) SDL_RenderCopy(ren, smooth, NULL, &dst);
    else if (look < 0 || !rr_look_draw(ren, &run->look, look_texture, &look_source, &dst, m->raster_height(), look, run->software, style))
        SDL_RenderCopy(ren, run->tex, &source, &dst);
    /* 1.7.6: one scanline per line of the console (raster_height), not per row of a raised internal resolution (visible_height):
     * a 240-line game drawn at 2x or 4x keeps its 240 dark lines, which show on any screen of 480 rows or more */
    if (rrhk.filter == RR_FILTER_SCANLINES || rrhk.filter == RR_FILTER_SCANLINES_LIGHT)
        rr_scanlines_draw_at(ren, &run->scanlines, &dst, m->raster_height(),
                             rrhk.filter == RR_FILTER_SCANLINES ? RR_SCANLINES_STRONG : RR_SCANLINES_LIGHT);
    rrhk_shot_grab(run, ren, &dst);               /* G7: a screenshot is this, before the reticle */
    rrhk_pointer_draw(ren, &dst);
}

/* ---- 1.7.7 (HOST_KIT D30): Sync to display. The row, its preference, the decision and the notices; the measurement of the
 * refresh and the pacing are rrhk_main.c's (end_frame). ---- */
RrhkSync rrhk_sync;

bool rrhk_sync_decide(int mode, double refresh_hz, double machine_hz) {
    if (refresh_hz <= 0.0 || machine_hz <= 0.0) return false;
    const double gap = SDL_fabs(machine_hz / refresh_hz - 1.0);
    if (mode == RRHK_SYNC_AUTO) return gap <= RRHK_SYNC_AUTO_GAP;
    if (mode == RRHK_SYNC_LOCKED) return gap <= RR_DRC_BASE_LIMIT;
    return false;
}

void rrhk_sync_load(bool test_run) {
    const int saved = rrhk.read_file[0] ? rr_ini_int(rrhk.video_section, L"sync", RRHK_SYNC_AUTO, rrhk.read_file) : RRHK_SYNC_AUTO;
    memset(&rrhk_sync, 0, sizeof rrhk_sync);
    rrhk_sync.mode = saved >= 0 && saved < RRHK_SYNC_MODES ? saved : RRHK_SYNC_AUTO;
    const char *diagnostic = getenv("SDL_RENDER_VSYNC");
    rrhk_sync.active = !test_run && !(diagnostic && *diagnostic);
    rrhk_sync.remeasure = rrhk_sync.active;
#ifdef _WIN32
    /* Variable refresh: Direct3D 12, whose swap chain allows tearing (SDL 2.32: DXGI_SWAP_CHAIN_FLAG_ALLOW_TEARING, presents
     * with DXGI_PRESENT_ALLOW_TEARING when vsync is off); Direct3D 11 otherwise, as before. An SDL_RENDER_DRIVER set by the
     * player still wins (its priority is higher). */
    SDL_SetHint(SDL_HINT_RENDER_DRIVER, rrhk_sync.active && rrhk_sync.mode == RRHK_SYNC_VARIABLE ? "direct3d12" : "direct3d11");
#endif
}

/* D36's F2 switch: the mode kept in the settings now in use, measured again when it changed; the renderer's driver (Variable refresh)
 * follows at the next start, as with the row. */
void rrhk_sync_reload(void) {
    const int saved = rrhk.read_file[0] ? rr_ini_int(rrhk.video_section, L"sync", RRHK_SYNC_AUTO, rrhk.read_file) : RRHK_SYNC_AUTO;
    const int mode = saved >= 0 && saved < RRHK_SYNC_MODES ? saved : RRHK_SYNC_AUTO;
    if (mode == rrhk_sync.mode) return;
    rrhk_sync.mode = mode;
    rrhk_sync.remeasure = rrhk_sync.active;
}

void rrhk_sync_next(void) {
    rrhk_sync.mode = (rrhk_sync.mode + 1) % RRHK_SYNC_MODES;
    rrhk_sync.remeasure = rrhk_sync.active;
    rrhk_sync.announce = true;
    wchar_t value[8];
    swprintf(value, 8, L"%d", rrhk_sync.mode);
    if (!rrhk_write_ready() || !rr_ini_set(rrhk.video_section, L"sync", value, rrhk.ini_file))
        snprintf(rrhk.status, sizeof rrhk.status, "%s", rr_tr("Config unavailable"));
}

void rrhk_sync_value(char *out, size_t size) {
    const char *value;
    switch (rrhk_sync.mode) {
    case RRHK_SYNC_AUTO: value = !rrhk_sync.active ? "Auto" : rrhk_sync.lock ? "Auto (locked)" : "Auto (free)"; break;
    case RRHK_SYNC_LOCKED: value = rrhk_sync.active && !rrhk_sync.lock ? "Locked (free)" : "Locked"; break;
    case RRHK_SYNC_FREE: value = "Free"; break;
    default: value = "Variable refresh"; break;
    }
    snprintf(out, size, "%s", rr_tr(value));
}

/* The outcome of the row or of a measurement, once: what the game now does, with the speed difference when locked. */
void rrhk_sync_notice(void) {
    char text[160], game[16], screen[16], gap[16];
    rrhk_sync.announce = false;
    RrhkNumeric numeric;
    rrhk_numeric_begin(&numeric);       /* the same figures on every machine, whatever locale its engine set */
    snprintf(game, sizeof game, "%.2f", rrhk_sync.machine_hz);
    snprintf(screen, sizeof screen, "%.2f", rrhk_sync.refresh_hz);
    snprintf(gap, sizeof gap, "%+.2f %%", rrhk_sync.machine_hz > 0.0 ? 100.0 * (rrhk_sync.refresh_hz / rrhk_sync.machine_hz - 1.0) : 0.0);
    rrhk_numeric_end(&numeric);
    if (rrhk_sync.mode == RRHK_SYNC_VARIABLE) {
#ifdef _WIN32
        snprintf(text, sizeof text, "%s", rr_tr(rrhk_sync.vrr_renderer ? "Variable refresh: screen follows game" :
                                                "Variable refresh: from the next start"));
#else
        snprintf(text, sizeof text, "%s", rr_tr("Variable refresh: screen follows game"));
#endif
    } else if (rrhk_sync.mode == RRHK_SYNC_FREE) {
        snprintf(text, sizeof text, rr_tr("Free: the game's own %s Hz"), game);
    } else if (rrhk_sync.lock) {
        snprintf(text, sizeof text, rr_tr("Locked: %s Hz, game %s Hz (%s)"), screen, game, gap);
    } else if (rrhk_sync.why && !strcmp(rrhk_sync.why, "far")) {
        snprintf(text, sizeof text, rr_tr("Free: screen %s Hz, game %s Hz"), screen, game);
    } else if (rrhk_sync.why) {
        snprintf(text, sizeof text, "%s", rr_tr(rrhk_sync.why));
    } else return;
    rrhk_notice(text, 3200);
}
