/* Picture presentation: texture, filters (sharp, xBR, Scale2x, strong and light scanlines),
 * the placement of the picture in the window and the reticle. */
#ifndef SDL_MAIN_HANDLED
#define SDL_MAIN_HANDLED
#endif
#include <SDL.h>
#include <stdlib.h>
#include <string.h>
#include "scale2x.h"
#include "console16_video.h"
#include "platform_io.h"
#include "runtime_i18n.h"
#include "display_settings.h"
#include "hostkit/hostkit_internal.h"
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

static SDL_Rect placed(int w, int h) {
    const RrhkMachine *m = rrhk.machine;
    SDL_Rect own;
    /* D63 (Arthur, 7 December 2026: « le jeu colle a la fenetre ... sur toutes les consoles »): in a window the picture fills it,
     * its shape kept, as Fit does in full screen (mode 2); the window takes the picture's shape when the player resizes it
     * (rrhk_window_fit), so no band is left. It opens at a whole multiple, so at its first size the pixels are whole. */
    const int mode = rrhk.fullscreen ? rrhk.fullscreen : 2;
    /* 1.7.4: the stretched mode fills the whole output, the aspect ignored, on every machine. It comes before the machine's own
     * placement (Master System and Game Gear crops, computers' aspect): what the machine shows of its picture is unchanged, the
     * rectangle it is drawn into is the screen. */
    if (rrhk.fullscreen == 3) return (SDL_Rect){0, 0, w, h};
    if (m->game_rect && m->game_rect(w, h, mode, &own)) return own;
    int density = m->visible_height() / m->raster_height();
    int horizontal = m->visible_width() / m->display_width();
    if (horizontal > density) density = horizontal;
    /* Scale2x doubles every pixel: from 2x up, whole pairs only. */
    if (m->even_scale2x && rrhk.filter == 2 && density < 2 && w >= 2 * m->display_width() && h >= 2 * m->raster_height()) density = 2;
    /* Divergence 9 (decided, D2): whole pixels, centred, in the window and in the first fullscreen mode; only the second
     * fullscreen mode (Fit) stretches to the largest size that keeps the aspect. */
    /* 1.7.6: a game shown at 16:9 (its own anamorphic widescreen option, RrhkMachine.widescreen) is 16 wide for 9 high */
    const int display_width = m->widescreen && rrhk.widescreen ? (m->raster_height() * 16 + 4) / 9 : m->display_width();
    Rr16Rect r = rr16_video_rect(w, h, display_width, m->raster_height(), density, mode != 2);
    SDL_Rect rect = {r.x, r.y, r.w, r.h};
    return rect;
}

/* D63: the window resized by the player takes the picture's shape, so the picture fills it with no band. The side the player
 * moved most keeps its size, the other follows (the border, D49, included); a shape that would not fit the screen's usable room
 * shrinks the window to the picture instead. Nothing in full screen, maximised, or in a test run at a fixed size
 * (RETRORECOMP_HOST_TEST_WINDOW). Our own resize brings the same size back: no loop. */
static int fit_w, fit_h;          /* the size the window had after the last fit */
void rrhk_window_fit(SDL_Window *win, SDL_Renderer *renderer, int w, int h) {
    if (!win || !renderer || w <= 0 || h <= 0 || rrhk.fullscreen || getenv("RETRORECOMP_HOST_TEST_WINDOW") ||
        (SDL_GetWindowFlags(win) & (SDL_WINDOW_MAXIMIZED | SDL_WINDOW_FULLSCREEN | SDL_WINDOW_MINIMIZED))) {
        fit_w = w; fit_h = h;
        return;
    }
    const double shape = rrhk_picture_shape();
    int ow = 0, oh = 0;
    if (shape <= 0.0 || SDL_GetRendererOutputSize(renderer, &ow, &oh) != 0 || ow <= 0 || oh <= 0) return;
    const double scale = (double)ow / w;                               /* output pixels per window pixel (a high-DPI window) */
    const int room = (int)(rrhk_border_room(oh) / scale + 0.5);
    /* the side that changed most, relative to its size; the width when nothing is known yet */
    const bool keep_width = !fit_w || !fit_h || (long long)abs(w - fit_w) * fit_h >= (long long)abs(h - fit_h) * fit_w;
    int tw = w, th = h;
    if (keep_width) th = (int)((w - 2 * room) / shape + 0.5) + 2 * room;
    else tw = (int)((h - 2 * room) * shape + 0.5) + 2 * room;
    SDL_Rect usable;
    const int display = SDL_GetWindowDisplayIndex(win);
    int top = 0, left = 0, bottom = 0, right = 0;
    SDL_GetWindowBordersSize(win, &top, &left, &bottom, &right);
    if (display >= 0 && SDL_GetDisplayUsableBounds(display, &usable) == 0 &&
        (tw + left + right > usable.w || th + top + bottom > usable.h)) {
        const SDL_Rect picture = rrhk_game_rect(renderer);              /* too big for the screen: the window shrinks to the picture */
        tw = (int)(picture.w / scale + 0.5) + 2 * room;
        th = (int)(picture.h / scale + 0.5) + 2 * room;
    }
    fit_w = tw; fit_h = th;
    if (tw != w || th != h) SDL_SetWindowSize(win, tw, th);
}

/* The picture's shape as Fit shows it, width over height (the screenshots, D43). */
double rrhk_picture_shape(void) {
    const RrhkMachine *m = rrhk.machine;
    SDL_Rect own;
    if (m->game_rect && m->game_rect(4000, 4000, 2, &own) && own.w > 0 && own.h > 0) return (double)own.w / own.h;
    const int w = m->display_width(), h = m->raster_height();
    return w > 0 && h > 0 ? (m->widescreen && rrhk.widescreen ? 16.0 / 9.0 : (double)w / h) : 0.0;
}

/* The picture's place in the output; inside the border of a camera gun when there is one (D41), else the whole output as always. */
SDL_Rect rrhk_game_rect(SDL_Renderer *renderer) {
    int w, h; SDL_GetRendererOutputSize(renderer, &w, &h);
    const int room = rrhk_border_room(h);
    if (room <= 0 || w <= 4 * room || h <= 4 * room) return placed(w, h);
    SDL_Rect rect = placed(w - 2 * room, h - 2 * room);
    rect.x += room; rect.y += room;
    return rect;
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
 * border included: rrhk_main.c calls it just before the present), on the last 16 frames (the last one written wins). For the before/after pictures of a change to what the kit draws over the game; never in play. */
void rrhk_test_capture(RrhkRun *run, SDL_Renderer *ren) {
    const char *path = run->test_frames ? getenv("RETRORECOMP_HOST_TEST_CAPTURE") : NULL;    /* never read in play */
    if (!path || run->frame + 16 < run->test_frames) return;     /* a fast test run presents one frame in eight */
    int w, h;
    if (SDL_GetRendererOutputSize(ren, &w, &h) != 0) return;
    SDL_Surface *shot = SDL_CreateRGBSurfaceWithFormat(0, w, h, 32, SDL_PIXELFORMAT_ARGB8888);
    if (!shot) return;
    if (SDL_RenderReadPixels(ren, NULL, SDL_PIXELFORMAT_ARGB8888, shot->pixels, shot->pitch) == 0 && SDL_SaveBMP(shot, path) == 0)
        fprintf(stderr, "[host] test capture %dx%d: %s\n", w, h, path);
    SDL_FreeSurface(shot);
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
        rrhk_crt_pass_detail(!raised ? 0 : halvings ? -halvings : 1);
        if (rrhk_crt_pass_draw(ren, pixels, width, height, rows, &dst, m->raster_height(), rrhk.filter == RR_FILTER_CRT_CURVED, style)) {
            rrhk_shot_grab(run, ren, &dst);       /* G7: a screenshot is this, before the reticle */
            rrhk_pointer_draw(ren, &dst);
            return;
        }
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
    const int look = rrhk.filter == RR_FILTER_CRT_FLAT ? RR_LOOK_CRT_FLAT : rrhk.filter == RR_FILTER_CRT_CURVED ? RR_LOOK_CRT_CURVED :
                     rrhk.filter == RR_FILTER_LCD ? (style < 0 ? RR_LOOK_LCD : RR_LOOK_LCD_REAL) : -1;
    SDL_Texture *look_texture = run->tex;
    SDL_Rect look_source = source;
    if (halvings && (look == RR_LOOK_CRT_FLAT || look == RR_LOOK_CRT_CURVED)) {
        SDL_Rect reduced;
        SDL_Texture *half = rr_look_reduce(ren, &run->look, run->tex, &source, halvings, &reduced);
        if (half) { look_texture = half; look_source = reduced; }
    }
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
