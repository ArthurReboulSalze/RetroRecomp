/* The window with no frame whose clear parts are clear. MIT, Retro-Recomp.
 *
 * Windows: SDL makes the window, and this file turns it into a layered one (UpdateLayeredWindow): every pixel has its own transparency, and the
 * mouse goes through where nothing is drawn.
 * Linux, on X11 and on XWayland: SDL makes the window with a 32-bit visual, whose pixels carry their transparency to the desktop's compositor, and the
 * window is cut to what is drawn (XShape). With no compositor, or no such visual, the same with a hard edge.
 * Elsewhere (a Wayland desktop with no XWayland): an ordinary window with no frame, on black (docs/GAME_AND_WATCH.md). */
#include <SDL.h>
#include <string.h>
#include "gw_player.h"

#ifdef _WIN32
#include <SDL_syswm.h>
#include <windows.h>
static HWND handle;
static HDC memory;
static HBITMAP bitmap;
static HGDIOBJ before;
static uint32_t *bits;
static int bits_w, bits_h, placed, placed_x, placed_y;          /* placed: where the last picture put the window */
static int no_screen;                       /* SDL was given a screen that is not there (`play --headless`): the pictures go nowhere, and that is right */

void gw_window_prepare(void) { SDL_SetHint(SDL_HINT_WINDOWS_DPI_AWARENESS, "permonitorv2"); }

int gw_window_adopt(SDL_Window *window) {
    SDL_SysWMinfo info;
    const char *driver = SDL_GetCurrentVideoDriver();
    SDL_VERSION(&info.version);
    no_screen = driver && strcmp(driver, "windows") != 0;
    if (!SDL_GetWindowWMInfo(window, &info) || info.subsystem != SDL_SYSWM_WINDOWS) return 0;
    handle = info.info.win.window;
    SetWindowLongPtrW(handle, GWL_EXSTYLE, GetWindowLongPtrW(handle, GWL_EXSTYLE) | WS_EX_LAYERED);
    return 1;
}

static void drop(void) {
    if (memory) { SelectObject(memory, before); DeleteObject(bitmap); DeleteDC(memory); }
    memory = NULL; bitmap = NULL; bits = NULL; bits_w = bits_h = 0;
}

int gw_window_show(SDL_Window *window, const uint32_t *pixels, int w, int h, int x, int y) {
    (void)window;
    if (!handle) return no_screen;
    if (w != bits_w || h != bits_h) {
        BITMAPINFO info;
        void *room = NULL;
        drop();
        memset(&info, 0, sizeof info);
        info.bmiHeader.biSize = sizeof info.bmiHeader;
        info.bmiHeader.biWidth = w; info.bmiHeader.biHeight = -h;
        info.bmiHeader.biPlanes = 1; info.bmiHeader.biBitCount = 32;
        if (!(memory = CreateCompatibleDC(NULL))) return 0;
        if (!(bitmap = CreateDIBSection(memory, &info, DIB_RGB_COLORS, &room, NULL, 0))) { DeleteDC(memory); memory = NULL; return 0; }
        before = SelectObject(memory, bitmap);
        bits = room; bits_w = w; bits_h = h;
    }
    GdiFlush();
    memcpy(bits, pixels, (size_t)w * h * 4);
    POINT at = {x, y}, from = {0, 0};
    SIZE size = {w, h};
    BLENDFUNCTION blend = {AC_SRC_OVER, 0, 255, AC_SRC_ALPHA};
    if (!UpdateLayeredWindow(handle, NULL, &at, &size, memory, &from, 0, &blend, ULW_ALPHA)) { drop(); return 0; }      /* made again at the next try */
    placed = 1; placed_x = x; placed_y = y;
    return 1;
}

void gw_window_close(void) { drop(); handle = NULL; placed = 0; }

int gw_window_moved(SDL_Window *window, int *x, int *y) {
    RECT now;
    (void)window;
    if (!placed || IsIconic(handle) || !GetWindowRect(handle, &now) || (now.left == placed_x && now.top == placed_y)) return 0;
    placed_x = *x = now.left; placed_y = *y = now.top;
    return 1;
}
#else
#include <SDL_syswm.h>
static int asked, asked_w, asked_h, asked_x, asked_y;          /* what was last asked of the desktop, which may answer otherwise or later */
static Uint32 asked_when;

#if defined(SDL_VIDEO_DRIVER_X11) && defined(SDL_VIDEO_DRIVER_X11_XSHAPE)
#include <X11/Xutil.h>
#include <X11/extensions/shape.h>
/* SDL opens these two libraries when the game starts, and so does this file: a game must start on a PC that has neither. */
#define X11_CALLS(CALL) CALL(xlib, XOpenDisplay) CALL(xlib, XCloseDisplay) CALL(xlib, XMatchVisualInfo) CALL(xlib, XGetWindowAttributes) \
    CALL(xlib, XInternAtom) CALL(xlib, XGetSelectionOwner) CALL(xext, XShapeQueryExtension) CALL(xext, XShapeCombineRectangles)
#define X11_POINTER(library, name) static __typeof__(name) *p_##name;
X11_CALLS(X11_POINTER)
static void *xlib, *xext;
static Display *display;                    /* SDL's; NULL when the window has no shape */
static Window shaped;
static Atom compositor;
static int alpha_visual;
static XRectangle *spans;
static int spans_room;
static uint64_t shape_now;
enum { MOST_SPANS = 30000 };                /* one request holds 32,764; the bodies in circulation take some hundreds */

static int x11_open(void) {
    if (!xlib) xlib = SDL_LoadObject("libX11.so.6");
    if (!xext) xext = SDL_LoadObject("libXext.so.6");
    if (!xlib || !xext) return 0;
#define X11_LOAD(library, name) if (!(p_##name = (__typeof__(name) *)SDL_LoadFunction(library, #name))) return 0;
    X11_CALLS(X11_LOAD)
    return 1;
}

static void x11_prepare(void) {
    XVisualInfo info;
    Display *own = x11_open() ? p_XOpenDisplay(NULL) : NULL;
    if (!own) return;
    if (p_XMatchVisualInfo(own, DefaultScreen(own), 32, TrueColor, &info) && info.red_mask == 0xFF0000 && info.green_mask == 0xFF00 && info.blue_mask == 0xFF) {
        char number[32];
        SDL_snprintf(number, sizeof number, "0x%lx", (unsigned long)info.visualid);
        SDL_SetHint(SDL_HINT_VIDEO_X11_WINDOW_VISUALID, number);
    }
    p_XCloseDisplay(own);
}

static int x11_adopt(const SDL_SysWMinfo *info) {
    int event, error;
    char name[32];
    XWindowAttributes now;
    if (!p_XShapeCombineRectangles || !p_XShapeQueryExtension(info->info.x11.display, &event, &error)) return 0;
    if (!p_XGetWindowAttributes(info->info.x11.display, info->info.x11.window, &now)) return 0;
    display = info->info.x11.display; shaped = info->info.x11.window;
    alpha_visual = now.depth == 32;
    SDL_snprintf(name, sizeof name, "_NET_WM_CM_S%d", DefaultScreen(display));
    compositor = p_XInternAtom(display, name, False);
    shape_now = 0;
    return 1;
}

/* The pixels whose alpha is `least` or more, as rectangles from top to bottom; rows alike are one. -1: no memory, or a speckled
 * picture that would take more than MOST_SPANS. */
static int find_spans(const uint32_t *pixels, int w, int h, uint32_t least) {
    int count = 0, above = 0, above_count = 0;          /* the rectangles of the row above */
    for (int y = 0; y < h; ++y) {
        const uint32_t *row = pixels + (size_t)y * w;
        const int first = count;
        for (int x = 0; x < w;) {
            while (x < w && row[x] >> 24 < least) ++x;
            const int start = x;
            while (x < w && row[x] >> 24 >= least) ++x;
            if (x == start) continue;
            if (count == MOST_SPANS) return -1;
            if (count == spans_room) {
                XRectangle *more = SDL_realloc(spans, (size_t)(spans_room + 1024) * sizeof *spans);
                if (!more) return -1;
                spans = more; spans_room += 1024;
            }
            spans[count++] = (XRectangle){(short)start, (short)y, (unsigned short)(x - start), 1};
        }
        int alike = count - first == above_count && (above_count == 0 || spans[above].y + spans[above].height == y);
        for (int i = 0; alike && i < above_count; ++i) alike = spans[above + i].x == spans[first + i].x && spans[above + i].width == spans[first + i].width;
        if (alike) { for (int i = 0; i < above_count; ++i) ++spans[above + i].height; count = first; }
        else { above = first; above_count = count - first; }
    }
    return count;
}

/* The window is cut to what is drawn, so that the mouse goes through the rest: the window's whole shape, for some window managers (Openbox) put a frame of
 * their own behind the window and do not follow a shape given for the mouse alone. With a compositor the faintest pixel is kept and mixed with what is
 * behind; without one the edge is hard. It is asked at each picture, for a desktop may start or stop its compositor. Returns 1 for a hard edge. */
static int x11_shape(const uint32_t *pixels, int w, int h) {
    const int cut = !alpha_visual || p_XGetSelectionOwner(display, compositor) == None;
    XRectangle all = {0, 0, (unsigned short)w, (unsigned short)h}, *list = &all;
    int count = find_spans(pixels, w, h, cut ? 128 : 1);
    uint64_t shape = 0xCBF29CE484222325ull ^ (uint64_t)(cut + 1);
    if (count < 0) count = 1; else list = spans;            /* the whole window: clear parts stop the mouse, nothing worse */
    for (int i = 0; i < count; ++i) {
        const uint64_t one = (uint64_t)(uint16_t)list[i].x << 48 | (uint64_t)(uint16_t)list[i].y << 32 | (uint64_t)list[i].width << 16 | list[i].height;
        shape = (shape ^ one) * 0x100000001B3ull;
        shape ^= shape >> 29;
    }
    if (shape == shape_now) return cut;
    shape_now = shape;
    p_XShapeCombineRectangles(display, shaped, ShapeBounding, 0, 0, list, count, ShapeSet, YXBanded);
    return cut;
}

static void x11_close(void) { display = NULL; SDL_free(spans); spans = NULL; spans_room = 0; }
#else
static void *display;
static void x11_prepare(void) {}
static int x11_shape(const uint32_t *pixels, int w, int h) { (void)pixels; (void)w; (void)h; return 0; }
static void x11_close(void) {}
#endif

void gw_window_prepare(void) {
    SDL_SetHint(SDL_HINT_VIDEO_X11_NET_WM_BYPASS_COMPOSITOR, "0");          /* SDL asks for no compositor by default, and the clear parts need it */
    x11_prepare();
}

int gw_window_adopt(SDL_Window *window) {
    SDL_SysWMinfo info;
    asked = 0;
    SDL_VERSION(&info.version);
    if (!SDL_GetWindowWMInfo(window, &info)) return 0;
#if defined(SDL_VIDEO_DRIVER_X11) && defined(SDL_VIDEO_DRIVER_X11_XSHAPE)
    if (info.subsystem == SDL_SYSWM_X11) {
        SDL_SetHint(SDL_HINT_FRAMEBUFFER_ACCELERATION, "0");    /* the pixels as they are, alpha included: no renderer in between (Wayland has no other way) */
        return x11_adopt(&info);
    }
#endif
    return 0;
}

int gw_window_show(SDL_Window *window, const uint32_t *pixels, int w, int h, int x, int y) {
    /* Asked once: a desktop that keeps windows at its own size and place (a tiling one, Wayland) is not asked again at every picture. */
    if (!asked || w != asked_w || h != asked_h) SDL_SetWindowSize(window, w, h);
    if (!asked || x != asked_x || y != asked_y) { SDL_SetWindowPosition(window, x, y); asked_when = SDL_GetTicks(); }
    asked = 1; asked_w = w; asked_h = h; asked_x = x; asked_y = y;
    SDL_Surface *surface = SDL_GetWindowSurface(window);
    if (!surface) return 0;
    const int cut = display ? x11_shape(pixels, w, h) : 0;
    const SDL_PixelFormat *format = surface->format;
    if (surface->w != w || surface->h != h) SDL_FillRect(surface, NULL, 0);             /* the desktop's size: the picture at its corner */
    if (format->BytesPerPixel == 4 && format->Rmask == 0xFF0000 && format->Gmask == 0xFF00 && format->Bmask == 0xFF) {
        const int columns = SDL_min(w, surface->w), rows = SDL_min(h, surface->h);
        for (int line = 0; line < rows; ++line) {
            const uint32_t *from = pixels + (size_t)line * w;
            uint32_t *to = (uint32_t *)((char *)surface->pixels + (size_t)line * surface->pitch);
            if (!cut) { memcpy(to, from, (size_t)columns * 4); continue; }
            for (int i = 0; i < columns; ++i) {             /* a hard edge: its pixels take their full colour, not a dark one */
                const uint32_t c = from[i], a = c >> 24;
                to[i] = a == 255 || a < 128 ? c | 0xFF000000u : 0xFF000000u | (c >> 16 & 255) * 255 / a << 16 | (c >> 8 & 255) * 255 / a << 8 | (c & 255) * 255 / a;
            }
        }
    } else {
        SDL_Surface *picture = SDL_CreateRGBSurfaceWithFormatFrom((void *)pixels, w, h, 32, w * 4, SDL_PIXELFORMAT_ARGB8888);
        if (!picture) return 0;
        SDL_SetSurfaceBlendMode(picture, SDL_BLENDMODE_NONE);      /* premultiplied: as it is, it is already over black */
        SDL_BlitSurface(picture, NULL, surface, NULL);
        SDL_FreeSurface(picture);
    }
    return SDL_UpdateWindowSurface(window) == 0;
}

int gw_window_moved(SDL_Window *window, int *x, int *y) {
    if (!display || !asked || !SDL_TICKS_PASSED(SDL_GetTicks(), asked_when + 300)) return 0;       /* an answer to our own move, maybe to an earlier one */
    int now_x, now_y;
    SDL_GetWindowPosition(window, &now_x, &now_y);
    if (now_x == asked_x && now_y == asked_y) return 0;
    asked_x = *x = now_x; asked_y = *y = now_y;
    return 1;
}

void gw_window_close(void) { x11_close(); asked = 0; }
#endif

/* Each pixel of the result covers a rectangle of the source, in 1/256 of a pixel, at least one source pixel wide: an average when the picture
 * gets smaller, the usual interpolation of the four nearest when it gets larger. Premultiplied, so that no clear pixel lends its colour. */
void gw_resize(const uint32_t *from, int stride, int w, int h, uint32_t *to, int to_stride, int to_w, int to_h) {
    if (to_w == w && to_h == h) { for (int y = 0; y < h; ++y) memcpy(to + (size_t)y * to_stride, from + (size_t)y * stride, (size_t)w * 4); return; }
    for (int y = 0; y < to_h; ++y) {
        long long top = (long long)y * h * 256 / to_h, bottom = (long long)(y + 1) * h * 256 / to_h;
        if (bottom - top < 256) { top = (top + bottom) / 2 - 128; bottom = top + 256; }
        for (int x = 0; x < to_w; ++x) {
            long long left = (long long)x * w * 256 / to_w, right = (long long)(x + 1) * w * 256 / to_w;
            if (right - left < 256) { left = (left + right) / 2 - 128; right = left + 256; }
            unsigned long long a = 0, r = 0, g = 0, b = 0, total = 0;
            for (long long sy = top; sy < bottom; sy = (sy & ~255LL) + 256) {
                const long long row_end = (sy & ~255LL) + 256 < bottom ? (sy & ~255LL) + 256 : bottom;
                const int row = (int)(sy >> 8) < 0 ? 0 : (int)(sy >> 8) >= h ? h - 1 : (int)(sy >> 8);
                for (long long sx = left; sx < right; sx = (sx & ~255LL) + 256) {
                    const long long end = (sx & ~255LL) + 256 < right ? (sx & ~255LL) + 256 : right;
                    const int column = (int)(sx >> 8) < 0 ? 0 : (int)(sx >> 8) >= w ? w - 1 : (int)(sx >> 8);
                    const unsigned long long part = (unsigned long long)((row_end - sy) * (end - sx));
                    const uint32_t c = from[(size_t)row * stride + column];
                    a += (c >> 24) * part; r += (c >> 16 & 255) * part; g += (c >> 8 & 255) * part; b += (c & 255) * part;
                    total += part;
                }
            }
            const unsigned long long half = total / 2;
            to[(size_t)y * to_stride + x] = (uint32_t)((a + half) / total << 24 | (r + half) / total << 16 | (g + half) / total << 8 | (b + half) / total);
        }
    }
}
