/* The window with no frame whose clear parts are clear. MIT, Retro-Recomp.
 *
 * Windows: SDL makes the window, and this file turns it into a layered one (UpdateLayeredWindow): every pixel has its own transparency, and the
 * mouse goes through where nothing is drawn. Elsewhere the same picture is shown in an ordinary window with no frame, on black, until
 * that system has its own (docs/GAME_AND_WATCH.md). */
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
static int bits_w, bits_h;

void gw_window_prepare(void) { SDL_SetHint(SDL_HINT_WINDOWS_DPI_AWARENESS, "permonitorv2"); }

int gw_window_adopt(SDL_Window *window) {
    SDL_SysWMinfo info;
    SDL_VERSION(&info.version);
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
    if (!handle) return 0;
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
    return UpdateLayeredWindow(handle, NULL, &at, &size, memory, &from, 0, &blend, ULW_ALPHA) != 0;
}

void gw_window_close(void) { drop(); handle = NULL; }
#else
void gw_window_prepare(void) {}
int gw_window_adopt(SDL_Window *window) { (void)window; return 0; }
int gw_window_show(SDL_Window *window, const uint32_t *pixels, int w, int h, int x, int y) {
    int shown_w, shown_h, shown_x, shown_y;
    SDL_GetWindowSize(window, &shown_w, &shown_h);
    SDL_GetWindowPosition(window, &shown_x, &shown_y);
    if (shown_w != w || shown_h != h) SDL_SetWindowSize(window, w, h);
    if (shown_x != x || shown_y != y) SDL_SetWindowPosition(window, x, y);
    SDL_Surface *surface = SDL_GetWindowSurface(window);
    SDL_Surface *picture = SDL_CreateRGBSurfaceWithFormatFrom((void *)pixels, w, h, 32, w * 4, SDL_PIXELFORMAT_ARGB8888);
    if (!surface || !picture) { SDL_FreeSurface(picture); return 0; }
    SDL_SetSurfaceBlendMode(picture, SDL_BLENDMODE_NONE);      /* premultiplied: as it is, it is already over black */
    SDL_BlitSurface(picture, NULL, surface, NULL);
    SDL_FreeSurface(picture);
    return SDL_UpdateWindowSurface(window) == 0;
}
void gw_window_close(void) {}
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
