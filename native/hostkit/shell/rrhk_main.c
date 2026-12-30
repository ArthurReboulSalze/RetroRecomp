/* The windowed loop of every machine: window, picture, audio, controls, menus
 * and pacing around the machine's one-frame function. A machine whose guest owns
 * the loop (Master System, Game Gear) calls the same two halves of an iteration
 * from its frame callback (rrhk_open, rrhk_frame_done, rrhk_close). */
#ifndef SDL_MAIN_HANDLED
#define SDL_MAIN_HANDLED
#endif
#include <SDL.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>
#include "platform_io.h"
#include "display_settings.h"
#include "embedded_resources.h"
#include "retro_menu.h"
#include "runtime_i18n.h"
#include "runtime_feedback_sdl.h"
#include "hostkit/hostkit_internal.h"
#include "hostkit/hostkit_session.h"
#ifndef _WIN32
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>
#endif

static RrhkRun run;
static void close_run(RrhkRun *r);
/* Divergence 8 (decided, D3): the window keeps its position and size when it goes fullscreen and back, when the guest
 * is restarted and the window is made again, and when the program starts itself again (D71). Not claimed across other runs. */
static SDL_Rect saved_window;
static SDL_Point saved_centre;   /* the middle of the last window, full screen included: which screen it was on */
static bool saved_here;          /* a window of this game was open before: saved_centre is known */
static bool saved_maximized;     /* that last window was maximized (its size before is not known: the opening one) */
/* The plates of the first seconds (draw_notices), and the Quit combination's question. */
static Uint64 start_until;
static bool start_shown;
static bool start_help = true;   /* [Interface] start_help: the player may turn the opening plates off (the options page) */
static bool turn_badge = true;   /* [Interface] turn_badge: the plate naming who holds the controls in turns (multiplayer) */
static int screen_rate = 0;      /* [Interface] screen_rate (D54): desktop (0) or game (1), the screen's rate in full screen */
static int read_screen_rate(void) {
    wchar_t value[16];
    rr_ini_get(L"Interface", L"screen_rate", L"desktop", value, 16, rrhk_base_read_file());   /* this PC's, never a game's own */
    return !wcscmp(value, L"game");
}
static bool quit_asked;          /* the Quit combination asked its question and is still held */

static void remember_window(void) {
    SDL_Rect now;
    if (!run.win) return;
    SDL_GetWindowPosition(run.win, &now.x, &now.y);
    SDL_GetWindowSize(run.win, &now.w, &now.h);
    saved_centre = (SDL_Point){now.x + now.w / 2, now.y + now.h / 2};
    saved_here = true;
    if (!rrhk.fullscreen) saved_window = now;
    saved_maximized = !rrhk.fullscreen && (SDL_GetWindowFlags(run.win) & SDL_WINDOW_MAXIMIZED);
}
/* The window shows on a screen that is there: enough of it to be taken with the mouse, even when its middle is outside. */
static bool window_seen(const SDL_Rect *window) {
    SDL_Rect screen, shown;
    for (int i = 0; window->w && i < SDL_GetNumVideoDisplays(); ++i)
        if (SDL_GetDisplayBounds(i, &screen) == 0 && SDL_IntersectRect(window, &screen, &shown) && shown.w >= 64 && shown.h >= 32) return true;
    return false;
}
/* Where the window opens: in the middle of the first screen, or where the window before it was, made there at once (never seen
 * elsewhere first). Full screen goes to the screen the window is made on. */
static void opening_place(SDL_Rect *place) {
    SDL_Rect screen;
    place->x = place->y = SDL_WINDOWPOS_CENTERED;
    if (!saved_here) return;
    const int display = SDL_GetPointDisplayIndex(&saved_centre);       /* the nearest when that screen is gone */
    if (display < 0) return;
    if (SDL_GetDisplayBounds(display, &screen) != 0 || (!SDL_PointInRect(&saved_centre, &screen) && !window_seen(&saved_window))) { saved_window.w = 0; return; }
    if (saved_maximized) saved_window.w = 0;
    if (saved_window.w && !rrhk.fullscreen) *place = saved_window;
    else place->x = place->y = SDL_WINDOWPOS_CENTERED_DISPLAY(display);
}

static void restore_window(void) {
    if (!run.win || !saved_window.w) return;
    rrhk_window_kit_resize(false);          /* D63: the remembered size is the kit's, kept as it is */
    SDL_SetWindowPosition(run.win, saved_window.x, saved_window.y);
    SDL_SetWindowSize(run.win, saved_window.w, saved_window.h);
}

/* The window set of divergences 6 and 7 (decided, D3): the SDL hints of the Master System and Game Gear host for every
 * machine. Direct3D 11 caps queued frames at one on Windows (SDL's automatic fallback and an explicit SDL_RENDER_DRIVER
 * still win); elsewhere X11 may present without a compositor, so synchronized swaps are requested (SDL_RENDER_VSYNC=0
 * overrides). The guest clock uses its own deadline, vsync or not. */
static void set_hints(void) {
    SDL_SetHint(SDL_HINT_RENDER_SCALE_QUALITY, "0");
    SDL_SetHint(SDL_HINT_XINPUT_ENABLED, "1");
    SDL_SetHint(SDL_HINT_WINDOWS_DPI_AWARENESS, "permonitorv2");
#ifdef _WIN32
    SDL_SetHintWithPriority(SDL_HINT_RENDER_DRIVER, "direct3d11", SDL_HINT_DEFAULT);
    SDL_SetHintWithPriority(SDL_HINT_JOYSTICK_THREAD, "1", SDL_HINT_DEFAULT);
#else
    SDL_SetHintWithPriority(SDL_HINT_RENDER_VSYNC, "1", SDL_HINT_DEFAULT);
#endif
}

/* The size the window opens with (decision D2: whole pixels; the opening window is the largest integer multiple of the machine's
 * native picture that fits comfortably, 85% of the display's usable area, at least 1x). A machine whose picture is already an
 * exact multiple of the `scale` asked for (every other console, the Master System and Game Gear included) opens as it always did.
 * A remembered window position and size (D3) still wins, in open_run. */
static void opening_size(const RrhkMachine *m, int scale, int *width, int *height) {
    const int reported_w = m->display_width(), reported_h = m->raster_height();
    const int native_w = m->open_width ? m->open_width : reported_w, native_h = m->open_height ? m->open_height : reported_h;
    *width = reported_w * scale; *height = reported_h * scale;
    const int television = m->tv_width && rrhk.tv_shape ? m->tv_width() : 0;       /* D74: the same scale, as wide as the picture will be */
    int k = scale;
    if (!(native_w <= 0 || native_h <= 0 || (*width % native_w == 0 && *height % native_h == 0 && *width / native_w == *height / native_h))) {
        SDL_Rect usable;
        if (SDL_GetDisplayUsableBounds(0, &usable) == 0 && usable.w > 0 && usable.h > 0)
            k = SDL_min(usable.w * 85 / 100 / (television ? television : native_w), usable.h * 85 / 100 / native_h);
        if (k < 1) k = 1;
        *width = native_w * k; *height = native_h * k;
    } else if (native_h > 0) k = *height / native_h;
    if (television) *width = television * k;
}

/* ---- 1.7.6: a Linux game heals its own launcher after its folder moved (HOST_KIT D29). The launcher `<game>.desktop` beside
 * the game holds absolute paths (retrorecomp/linux_desktop.py: no relative Exec works on every desktop, GLib leaves %k empty).
 * Only a launcher carrying our marker (X-RetroRecomp-Identity=<the ROM's SHA-256>) is touched; its Exec, Path and Icon lines
 * are written again, escaped as linux_desktop.py escapes them, when Exec or Path no longer name this game. ---- */

/* Desktop Entry escaping (linux_desktop.py `_value`), appended at out[n]; returns the new length (past cap: too long). */
static size_t desktop_value(char *out, size_t cap, size_t n, const char *s) {
    for (; *s; ++s) {
        const char c = *s;
        const char escaped = c == '\\' ? '\\' : c == '\n' ? 'n' : c == '\r' ? 'r' : c == '\t' ? 't' : 0;
        if (escaped && n + 1 < cap) out[n] = '\\';
        if (escaped) ++n;
        if (n + 1 < cap) out[n] = escaped ? escaped : c;
        ++n;
    }
    if (n < cap) out[n] = 0;
    return n;
}

/* An Exec argument (linux_desktop.py `_argument`): % doubled, \ " $ ` escaped, quoted, then the Desktop Entry escaping. */
static size_t desktop_argument(char *out, size_t cap, size_t n, const char *s) {
    char quoted[8192];
    size_t q = 0;
    quoted[q++] = '"';
    for (; *s && q + 3 < sizeof quoted; ++s) {
        if (*s == '%') quoted[q++] = '%';
        else if (*s == '\\' || *s == '"' || *s == '$' || *s == '`') quoted[q++] = '\\';
        quoted[q++] = *s;
    }
    if (*s || q + 2 > sizeof quoted) return cap;   /* too long: never a truncated path */
    quoted[q++] = '"'; quoted[q] = 0;
    return desktop_value(out, cap, n, quoted);
}

static bool line_is(const char *line, size_t len, const char *text) { return strlen(text) == len && !memcmp(line, text, len); }

int rrhk_launcher_text(const char *text, size_t len, const char *exe, char **healed, size_t *healed_len) {
    static const char marker[] = "X-RetroRecomp-Identity=";
    const size_t marker_len = sizeof marker - 1;
    char identity[65] = "";
    *healed = NULL; *healed_len = 0;
    for (size_t at = 0; at < len;) {   /* our marker: the ROM's SHA-256, 64 lower-case hex digits, alone on its line */
        const char *end = memchr(text + at, '\n', len - at);
        const size_t n = end ? (size_t)(end - (text + at)) : len - at;
        if (n == marker_len + 64 && !memcmp(text + at, marker, marker_len)) {
            bool hex = true;
            for (size_t i = 0; i < 64; ++i) { const char c = text[at + marker_len + i]; hex = hex && ((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f')); }
            if (hex) { memcpy(identity, text + at + marker_len, 64); identity[64] = 0; }
        }
        at += n + 1;
    }
    const char *slash = strrchr(exe, '/');
    if (!identity[0] || !slash || slash == exe) return -1;
    char folder[4096], icon[4600], want[3][9000];
    const size_t folder_len = (size_t)(slash - exe);
    if (folder_len >= sizeof folder) return -1;
    memcpy(folder, exe, folder_len); folder[folder_len] = 0;
    snprintf(icon, sizeof icon, "%s/datas/launchers/%s.png", folder, identity);
    strcpy(want[0], "Exec="); strcpy(want[1], "Path="); strcpy(want[2], "Icon=");
    if (desktop_argument(want[0], sizeof want[0], 5, exe) >= sizeof want[0] ||
        desktop_value(want[1], sizeof want[1], 5, folder) >= sizeof want[1] ||
        desktop_value(want[2], sizeof want[2], 5, icon) >= sizeof want[2]) return 0;
    /* Stale: an Exec or Path line of the [Desktop Entry] group that does not name this game. */
    bool stale = false, entry = false;
    size_t size = 1;   /* the healed file's size, counted here */
    for (size_t at = 0; at < len;) {
        const char *line = text + at, *end = memchr(line, '\n', len - at);
        const size_t n = end ? (size_t)(end - line) : len - at;
        size_t put = n;
        if (n && line[0] == '[') entry = line_is(line, n, "[Desktop Entry]");
        else if (entry && n >= 5 && !memcmp(line, "Exec=", 5)) { stale = stale || !line_is(line, n, want[0]); put = strlen(want[0]); }
        else if (entry && n >= 5 && !memcmp(line, "Path=", 5)) { stale = stale || !line_is(line, n, want[1]); put = strlen(want[1]); }
        else if (entry && n >= 5 && !memcmp(line, "Icon=", 5)) put = strlen(want[2]);
        size += put + 1;
        at += n + 1;
    }
    if (!stale) return 0;
    char *out = (char *)malloc(size);
    if (!out) return 0;
    size_t o = 0;
    entry = false;
    for (size_t at = 0; at < len;) {   /* every other byte as it was */
        const char *line = text + at, *end = memchr(line, '\n', len - at);
        const size_t n = end ? (size_t)(end - line) : len - at;
        const char *put = NULL;
        if (n && line[0] == '[') entry = line_is(line, n, "[Desktop Entry]");
        else if (entry && n >= 5 && !memcmp(line, "Exec=", 5)) put = want[0];
        else if (entry && n >= 5 && !memcmp(line, "Path=", 5)) put = want[1];
        else if (entry && n >= 5 && !memcmp(line, "Icon=", 5)) put = want[2];
        if (put) { memcpy(out + o, put, strlen(put)); o += strlen(put); }
        else { memcpy(out + o, line, n); o += n; }
        if (end) out[o++] = '\n';
        at += n + 1;
    }
    *healed = out; *healed_len = o;
    return 1;
}

#ifndef _WIN32
/* A whole small file (at most `limit` bytes); NULL when absent, unreadable or larger. */
static char *read_small(const char *path, size_t limit, size_t *len, mode_t *mode) {
    struct stat st;
    if (stat(path, &st) != 0 || !S_ISREG(st.st_mode) || (size_t)st.st_size > limit) return NULL;
    FILE *f = fopen(path, "rb");
    if (!f) return NULL;
    char *data = (char *)malloc((size_t)st.st_size + 1);
    *len = data ? fread(data, 1, (size_t)st.st_size, f) : 0;
    const bool ok = data && !ferror(f) && *len == (size_t)st.st_size;
    fclose(f);
    if (!ok) { free(data); return NULL; }
    if (mode) *mode = st.st_mode & 07777;
    return data;
}

/* Written beside the file, synced, then renamed over it: a reader sees the old file or the new one, never half of one. */
static bool replace_file(const char *path, const char *data, size_t len, mode_t mode) {
    char temp[4600];
    const char *slash = strrchr(path, '/');
    if (!slash || snprintf(temp, sizeof temp, "%.*s/.%s.XXXXXX", (int)(slash - path), path, slash + 1) >= (int)sizeof temp) return false;
    const int fd = mkstemp(temp);
    if (fd < 0) return false;
    bool ok = true;
    for (size_t done = 0; ok && done < len;) {
        const ssize_t w = write(fd, data + done, len - done);
        if (w <= 0) ok = false; else done += (size_t)w;
    }
    ok = ok && fchmod(fd, mode) == 0 && fsync(fd) == 0;
    if (close(fd) != 0) ok = false;
    ok = ok && rename(temp, path) == 0;
    if (!ok) unlink(temp);
    return ok;
}

int rrhk_heal_launcher(const char *exe) {
    char path[4600];
    size_t len = 0, healed_len = 0;
    if (snprintf(path, sizeof path, "%s.desktop", exe) >= (int)sizeof path) return -1;
    char *text = read_small(path, 65536, &len, NULL), *healed = NULL;
    if (!text) return -1;
    const int result = rrhk_launcher_text(text, len, exe, &healed, &healed_len);
    free(text);
    if (result < 0) return -1;   /* not ours: never touched */
    if (result > 0 && !replace_file(path, healed, healed_len, 0755)) { free(healed); return -1; }
    free(healed);
    /* The game file stays visible (1.7.6): the line 1.7.5 wrote in the folder's .hidden goes; the player's lines stay, byte for
     * byte; a .hidden left empty is removed. */
    const char *slash = strrchr(exe, '/'), *name = slash + 1;
    mode_t mode = 0644;
    if (snprintf(path, sizeof path, "%.*s/.hidden", (int)(slash - exe), exe) >= (int)sizeof path) return result;
    char *hidden = read_small(path, 1 << 20, &len, &mode);
    if (!hidden) return result;
    char *kept = (char *)malloc(len + 1);
    size_t k = 0;
    bool found = false;
    for (size_t at = 0; kept && at < len;) {
        const char *line = hidden + at, *end = memchr(line, '\n', len - at);
        const size_t n = end ? (size_t)(end - line) : len - at;
        const size_t bare = n && line[n - 1] == '\r' ? n - 1 : n;
        if (line_is(line, bare, name)) found = true;
        else { memcpy(kept + k, line, end ? n + 1 : n); k += end ? n + 1 : n; }
        at += n + 1;
    }
    if (kept && found) {
        if (k) replace_file(path, kept, k, mode);
        else unlink(path);
    }
    free(kept); free(hidden);
    return result;
}
#endif

/* Everything before the first iteration. false: no window, and nothing is left open. */
/* ---- The window and its renderer, with a way out (Linux in a container without the graphics card's user space) ----
 * Every step says on stderr, which is the game's log (datas/logs/games/), the video driver SDL chose, the renderer asked for
 * and SDL_GetError() when the step gives nothing. The graphics card's renderer is asked first (ACCELERATED), SDL's software
 * renderer next, and again when the accelerated renderer gives no texture. When the first video driver gives no picture at all
 * and it was Wayland, with SDL_VIDEODRIVER not set by the player and an X display there, X11 (XWayland) is tried once. The game
 * then runs with the software notice instead of closing; the CRT pass is never asked of the software renderer (r->software).
 * Hidden-window test runs only: RETRORECOMP_HOST_TEST_RENDERER_FAIL=accelerated refuses the accelerated renderer, =all every
 * renderer of the first driver; RETRORECOMP_HOST_TEST_RETRY_DRIVER names the driver tried next (tools/hostkit_renderer_selftest.py). */
typedef struct { const char *fail, *retry; bool first; } RrhkOpenTry;

static const char *video_driver(void) { const char *d = SDL_GetCurrentVideoDriver(); return d ? d : "none"; }

static SDL_Renderer *make_renderer(SDL_Window *win, bool accelerated, const RrhkOpenTry *t) {
    const char *asked = accelerated ? "accelerated" : "software";
    SDL_Renderer *ren = NULL;
    if (t->fail && t->first && (!strcmp(t->fail, "all") || (accelerated && !strcmp(t->fail, "accelerated"))))
        SDL_SetError("refused by the test run (RETRORECOMP_HOST_TEST_RENDERER_FAIL=%s)", t->fail);
    else ren = SDL_CreateRenderer(win, -1, accelerated ? SDL_RENDERER_ACCELERATED : SDL_RENDERER_SOFTWARE);
    if (!ren) fprintf(stderr, "[host] video driver %s: no %s renderer (SDL: %s)\n", video_driver(), asked, SDL_GetError());
    return ren;
}

/* What the renderer can do, once it is made: the texture limits, the line of the log, the software notice, the sync. */
static void renderer_ready(RrhkRun *r) {
    SDL_RendererInfo info;
    r->limit_w = r->limit_h = 0;
    r->software_notice = r->software = false;
    if (SDL_GetRendererInfo(r->ren, &info) != 0) return;
    r->limit_w = info.max_texture_width; r->limit_h = info.max_texture_height;
    fprintf(stderr, "[host] renderer=%s, vsync=%s, video driver=%s; physical latency is unmeasured\n",
        info.name, info.flags & SDL_RENDERER_PRESENTVSYNC ? "on" : "off", video_driver());
    /* Every graphics card is asked first (ACCELERATED: Direct3D 11/12, OpenGL); SDL's software renderer is the last
     * resort, and the player is told once (draw_notices). */
    r->software_notice = rrhk_software_fallback(info.name, SDL_GetCurrentVideoDriver());
    r->software = info.name && !strcmp(info.name, "software");
    if (r->software_notice)
        fprintf(stderr, "[host] no graphics acceleration: SDL's software renderer scales the picture on the CPU (fallback)\n");
    rrhk_sync.vsync = (info.flags & SDL_RENDERER_PRESENTVSYNC) != 0;
    rrhk_sync.vrr_renderer = info.name && !strcmp(info.name, "direct3d12");
}

/* On Linux the window opens hidden and is shown once it is ready (open_run): for OpenGL SDL destroys the window it was given and makes
 * another, and the player saw the first one flash. Direct3D keeps the window. */
#ifdef __linux__
#define RRHK_OPENING_WINDOW SDL_WINDOW_HIDDEN
#else
#define RRHK_OPENING_WINDOW 0
#endif

/* The window, a renderer and the picture's texture on the current video driver; false (all destroyed) when one is missing. */
static bool open_picture(RrhkRun *r, const RrhkMachine *m, int open_w, int open_h, const RrhkOpenTry *t) {
    SDL_Rect place = {0, 0, open_w, open_h};
    opening_place(&place);
    r->win = SDL_CreateWindow(r->caption, place.x, place.y, place.w, place.h, SDL_WINDOW_RESIZABLE | SDL_WINDOW_ALLOW_HIGHDPI |
        (r->test_frames ? SDL_WINDOW_HIDDEN : RRHK_OPENING_WINDOW));
    if (!r->win) {
        fprintf(stderr, "[host] video driver %s: no window (SDL: %s)\n", video_driver(), SDL_GetError());
        return false;
    }
    {   /* a test run's capture at a given size (RETRORECOMP_HOST_TEST_WINDOW=<w>x<h>): the same output for every machine compared */
        const char *size = r->test_frames ? getenv("RETRORECOMP_HOST_TEST_WINDOW") : NULL;
        int w = 0, h = 0;
        if (size && sscanf(size, "%dx%d", &w, &h) == 2 && w > 0 && h > 0) SDL_SetWindowSize(r->win, w, h);
        rrhk_window_kit_resize(true);       /* D63: the opening; the window takes the picture's shape at its first frames */
    }
    if (m->window_icon) m->window_icon(r->win);
    if (m->minimum_window) SDL_SetWindowMinimumSize(r->win, rrhk_shown_width(), m->raster_height());
    if (!rrhk.fullscreen) restore_window();
    if (saved_maximized && !r->test_frames) SDL_MaximizeWindow(r->win);
    saved_maximized = false;
    if (rrhk.fullscreen && SDL_SetWindowFullscreen(r->win, SDL_WINDOW_FULLSCREEN_DESKTOP) != 0) rrhk.fullscreen = 0;
    r->store_w = m->max_width; r->store_h = m->max_height;
    for (int pass = 0; pass < 2 && !r->tex; ++pass) {
        r->ren = make_renderer(r->win, pass == 0, t);
        if (!r->ren) continue;
        renderer_ready(r);
        r->tex = rrhk_texture_create(r);
        if (r->tex) break;
        fprintf(stderr, "[host] video driver %s: no %dx%d picture texture on this renderer (SDL: %s)\n", video_driver(),
                r->store_w, r->store_h, SDL_GetError());
        const bool software = r->software;
        SDL_DestroyRenderer(r->ren); r->ren = NULL;
        if (software) break;        /* the accelerated request already gave the software renderer: nothing else to ask */
    }
    if (r->tex) return true;
    if (r->ren) SDL_DestroyRenderer(r->ren);
    SDL_DestroyWindow(r->win);
    r->ren = NULL; r->win = NULL;
    return false;
}

/* The driver tried once more when the first gives no picture: the test's, or X11 after Wayland when the player chose none. */
static const char *retry_driver(const char *first, const RrhkOpenTry *t) {
    if (t->retry) return strcmp(t->retry, first) ? t->retry : NULL;
    const char *chosen = getenv("SDL_VIDEODRIVER"), *display = getenv("DISPLAY");
    if (chosen && chosen[0]) return NULL;
    return !strcmp(first, "wayland") && display && display[0] ? "x11" : NULL;
}

/* SDL's search for the pads. On Linux it reads every input device through udev several times (about 0.1 s) and needs nothing of the
 * window, the graphics card or the sound device, nor they of it: it runs beside their opening, and is waited for before anything
 * asks for a pad. Elsewhere SDL_Init did it: on Windows SDL ties it to the thread that reads the events.
 *
 * What the two sides share in SDL 2.32 (read in its sources, and run under ThreadSanitizer with X11 and Wayland, OpenGL and software):
 * - the event queue, its watchers and the pads themselves have SDL's own locks; errors are each thread's own;
 * - the subsystem counts: video is started before the search and sound before or after it, so only the search changes the events' and pads'.
 *   When another video driver is tried (open_picture_any), the search is waited for first;
 * - the list of hints has no lock. Only the search adds entries while it runs (pads_begin makes the one a window would add). The window's
 *   and the sound's threads read the list meanwhile: SDL fills an entry before it puts it at the head, so a reader finds the old head or a
 *   whole entry. That holds where writes are seen in their order, as on x86-64; another processor searches in SDL_Init, as before.
 * A hint set, or a subsystem started, between pads_begin and pads_ready must keep to this. */
#if defined(__linux__) && defined(__x86_64__)
static SDL_Thread *pad_search;
static int pad_search_failed;
static int SDLCALL search_pads(void *unused) {
    (void)unused;
    if (SDL_InitSubSystem(SDL_INIT_GAMECONTROLLER) == 0) return 0;
    fprintf(stderr, "[host] SDL: %s\n", SDL_GetError());       /* the error is this thread's own */
    return -1;
}
static void SDLCALL hint_entry(void *data, const char *name, const char *before, const char *now) {
    (void)data; (void)name; (void)before; (void)now;
}
static bool pads_begin(void) {
    /* The one entry a (Wayland) window adds to the hints, made now: see above. */
    SDL_AddHintCallback(SDL_HINT_VIDEO_EGL_ALLOW_TRANSPARENCY, hint_entry, NULL);
    SDL_DelHintCallback(SDL_HINT_VIDEO_EGL_ALLOW_TRANSPARENCY, hint_entry, NULL);
    pad_search_failed = 0;
    pad_search = SDL_CreateThread(search_pads, "pads", NULL);
    return pad_search || search_pads(NULL) == 0;
}
static bool pads_ready(void) {
    if (pad_search) SDL_WaitThread(pad_search, &pad_search_failed);
    pad_search = NULL;
    return !pad_search_failed;
}
#define RRHK_INIT_PADS 0
#else
static bool pads_begin(void) { return true; }
static bool pads_ready(void) { return true; }
#define RRHK_INIT_PADS SDL_INIT_GAMECONTROLLER
#endif

/* Built small rather than fast by clang, as the menu is: none of it is in a frame's work. */
#ifdef __clang__
#pragma clang attribute push(__attribute__((minsize)), apply_to = function)
#endif
#include "rrhk_icon.inc"          /* the window's icon where the program carries it itself */
#ifdef __clang__
#pragma clang attribute pop
#endif

static bool open_picture_any(RrhkRun *r, const RrhkMachine *m, int open_w, int open_h) {
    RrhkOpenTry t = {r->test_frames ? getenv("RETRORECOMP_HOST_TEST_RENDERER_FAIL") : NULL,
                     r->test_frames ? getenv("RETRORECOMP_HOST_TEST_RETRY_DRIVER") : NULL, true};
    if (t.fail && !t.fail[0]) t.fail = NULL;
    if (t.retry && !t.retry[0]) t.retry = NULL;
    char first[64];
    snprintf(first, sizeof first, "%s", video_driver());
    r->tex = NULL; r->ren = NULL;
    if (open_picture(r, m, open_w, open_h, &t)) return true;
    const char *retry = retry_driver(first, &t);
    if (retry) {
        fprintf(stderr, "[host] no picture with the video driver %s: trying %s once\n", first, retry);
        t.first = false;
        pads_ready();       /* the driver changes with nothing else running; a failed search is said by its own line */
        SDL_QuitSubSystem(SDL_INIT_VIDEO);
        SDL_SetHintWithPriority(SDL_HINT_VIDEODRIVER, retry, SDL_HINT_OVERRIDE);
        if (SDL_InitSubSystem(SDL_INIT_VIDEO) != 0)
            fprintf(stderr, "[host] video driver %s: not started (SDL: %s)\n", retry, SDL_GetError());
        else if (open_picture(r, m, open_w, open_h, &t)) return true;
    }
    fprintf(stderr, "[host] cannot open the game's picture (video driver %s%s%s): see the lines above\n", first,
            retry ? ", then " : "", retry ? retry : "");
    return false;
}

#ifdef __clang__
#pragma clang attribute push(__attribute__((minsize)), apply_to = function)
#endif
#include "rrhk_script.inc"
#ifdef __clang__
#pragma clang attribute pop
#endif

static void resume_open(RrhkRun *r);      /* rrhk_resume.inc: « Resume last session » */
static void restart_read(void);           /* rrhk_restart.inc, below too */
static void restart_raise(RrhkRun *r);

/* The game's quick state file, asked until the machine names it: most do at open, the Game Boy once its game runs. false: no name
 * yet, so nothing may be written or read (an empty name would give « .raw » and « .tmp » in the current folder). */
static bool state_path_known(RrhkRun *r) {
    const RrhkMachine *m = r->machine;
    if (!r->state_path[0] && m->state_path && !m->state_path(r->state_path, 32768)) r->state_path[0] = 0;
    return r->state_path[0] != 0;
}

#ifdef __ANDROID__
/* A phone may end a game left in the background without a word: the game's own save is written when its player leaves it. SDL says it from
 * the pump, between two frames, then waits there for the return. In a match nobody's file is written before its end. */
extern bool rr_save_no_backup;           /* save_read.h */
static int SDLCALL left_screen(void *unused, SDL_Event *event) {
    (void)unused;
    if (event->type == SDL_APP_WILLENTERBACKGROUND && rrhk.machine && rrhk.machine->session_save_commit && !rrhk_session_active() && !rrhk_rewinding()) {
        rr_save_no_backup = true;            /* « .bak » is the save before a match (save_read.h): not this one's to replace */
        const bool ok = rrhk.machine->session_save_commit();
        rr_save_no_backup = false;
        fprintf(stderr, "[host] left for another app: the game's save %s\n", ok ? "is written" : "was not written now (the game keeps none, or writes it itself)");
    }
    return 0;
}
#endif

static bool open_run(const RrhkMachine *m, const char *title, int scale) {
    RrhkRun *r = &run;
    memset(r, 0, sizeof *r);
    r->machine = m;
    r->title = title;
    r->driven = m->driven;
    SDL_SetMainReady();
    set_hints();
#ifdef __linux__
    {   /* once per process, before anything else; any failure is silent (a read-only folder never stops the game) */
        static bool launcher_checked;
        char exe[4096];
        const ssize_t n = launcher_checked ? -1 : readlink("/proc/self/exe", exe, sizeof exe - 1);
        launcher_checked = true;
        if (n > 0 && (size_t)n < sizeof exe - 1) { exe[n] = 0; rrhk_heal_launcher(exe); }
    }
#endif
    /* A driven machine that opens its own sound device (Master System, Game Gear) starts no audio subsystem; one that plays
     * through the kit's ring (Game Boy) does, with the timer. */
    if (SDL_Init(SDL_INIT_VIDEO | RRHK_INIT_PADS |
                 (m->driven && m->own_audio ? SDL_INIT_TIMER : SDL_INIT_AUDIO | (m->driven ? SDL_INIT_TIMER : 0))) != 0) {
        fprintf(stderr, "[host] SDL: %s\n", SDL_GetError());
        return false;
    }
    /* A guest that is restarted opens the shell again: nothing of the previous menus survives. */
    rrhk.menu = rrhk.parent_menu = rrhk.player = rrhk.row = rrhk.gamepad_page = rrhk.capturing = rrhk.paused = 0;
    rrhk.status[0] = 0;
    rrhk_bind(m);
    rrhk_load_bindings();
    rrhk_widescreen_load(title);      /* 1.7.6: this game's screen format (RrhkMachine.widescreen) */
    rrhk_options_init(m->ini_section);
    rrhk_key_rows_settle();
    rrhk_pad_keys_load();             /* D48 */
    {   /* D36: a game started on its custom settings says so at start; a named profile that is missing, or a name that is
         * refused, says the default settings are used */
        const int profile = rrhk_settings_profile();
        if (profile == RRHK_PROFILE_ACTIVE) rrhk_notice(rr_tr("Custom settings"), 3000);
        else if (profile == RRHK_PROFILE_MISSING || profile == RRHK_PROFILE_REFUSED)
            rrhk_notice(rr_tr("Custom settings not found: default settings"), 4500);
        else if (m->pointer && m->pointer_optional && !rrhk.pointer_speed)
        {   char named[96];         /* the gun is an option: the pad plays the game */
            rrhk_notice(rrhk_gun_hint(named, sizeof named), 4500);
        }
    }
    r->speed = 100;
    r->device_serial = rrhk_audio_device_serial();
    rrhk_sound_hold(false);
    if (m->machine_fkeys) rrhk_options_keyboard(m->console_name, m->machine_fkeys);
    const char *test_limit = getenv("RETRORECOMP_HOST_TEST_FRAMES");
    r->test_frames = test_limit ? (unsigned)atoi(test_limit) : 0;
    if (!r->test_frames && m->frame_limit) r->test_frames = m->frame_limit();
    if (r->test_frames && !rrhk_script_open(m)) return false;
    const char *test_no_audio = getenv("RETRORECOMP_HOST_TEST_NO_AUDIO");
    r->video_clock_test = r->test_frames && test_no_audio && test_no_audio[0] == '1';
    /* A self-test's scripted run may ask for its frames back to back (every frame still run and presented): nothing it checks
     * is the 60 Hz wait, which made the host kit's self-tests most of the suite's time. Never read outside a test run. */
    const char *test_unpaced = r->test_frames ? getenv("RETRORECOMP_HOST_TEST_UNPACED") : NULL;
    r->unpaced_test = test_unpaced && test_unpaced[0] == '1';
    state_path_known(r);
    restart_read();
    if (scale < 1) scale = 3;
    rrhk_sync_load(r->test_frames != 0);     /* 1.7.7 (D30): before the renderer, whose driver Variable refresh chooses */
    snprintf(r->caption, sizeof(r->caption), "%s | %s", title, m->native_caption ? m->native_caption : "Native code");
    int open_w, open_h;
    opening_size(m, scale, &open_w, &open_h);
    if (!pads_begin()) return false;
    icon_begin();
    if (!open_picture_any(r, m, open_w, open_h)) { icon_give(NULL); pads_ready(); return false; }
    icon_give(r->win);
    r->upscaled = (uint32_t *)malloc(m->max_width * 2 * m->max_height * 2 * sizeof(uint32_t));
    r->upscaled_pixels = (size_t)m->max_width * 2 * m->max_height * 2;
    if (!r->upscaled) {
        fprintf(stderr, "[host] cannot open the game's picture: no memory for the scaled picture\n");
        pads_ready();
        SDL_DestroyTexture(r->tex); SDL_DestroyRenderer(r->ren); SDL_DestroyWindow(r->win);
        r->tex = NULL; r->ren = NULL; r->win = NULL;
        return false;
    }
    SDL_SetTextureScaleMode(r->tex, SDL_ScaleModeNearest);
    rr_menu_init(r->ren);
    rrhk_audio_open(r);
    /* A machine that opened its own sound device before the preferences were read (Mega Drive) opens it again on the output
     * the player chose; one that opens it later (Master System, Game Gear) asks rrhk_audio_device() itself. */
    if (m->sound_ready) m->sound_ready();
    if (m->own_audio && !m->driven && m->audio_reopen && rrhk_audio_device()) m->audio_reopen();
    const bool pads = pads_ready();
    rrhk_open_pads();
    if (!r->test_frames) SDL_ShowWindow(r->win);      /* does nothing to a window already shown */
    if (!r->test_frames) rrhk_bundle_raise(r->win);   /* a bundle's game switched to: its window to the front, once (D70) */
    restart_raise(r);
    r->frequency = SDL_GetPerformanceFrequency();
    r->next = SDL_GetPerformanceCounter();
    r->test_started = r->next;
    r->timing_path = getenv("RETRORECOMP_TIMING_REPORT");
    r->timing_enabled = r->timing_path && *r->timing_path;
    if (r->timing_enabled) rrhk_timing_open(&r->timing, r->test_frames != 0);
    r->title_state = -1;
    r->running = true;
    r->ran = true;      /* a guest that owns the loop has run its first frame when it first calls */
    const char *test_filter = r->test_frames ? getenv("RETRORECOMP_HOST_TEST_FILTER") : NULL;
    /* 3 scanlines; 4 to 6 the CRT and LCD looks (D35), the LCD grid on a machine with an LCD screen only; 7 light scanlines */
    const int asked = test_filter && test_filter[0] >= '3' && test_filter[0] <= '7' && !test_filter[1] ? test_filter[0] - '0' : 0;
    if (asked && (asked != RR_FILTER_LCD || m->lcd_screen)) rrhk.filter = asked;
    /* D35: the looks' styles of a test run, one digit each (CRT 0 soft, 1 sharp, 2 arcade, 3 light; LCD 0 real screen, 1 grid,
     * 2 soft screen, 3 SameBoy, 4 Authentic GBC; CRT 4 Hyllian) */
    const char *crt_style = r->test_frames ? getenv("RETRORECOMP_HOST_TEST_CRT_STYLE") : NULL;
    const char *lcd_style = r->test_frames ? getenv("RETRORECOMP_HOST_TEST_LCD_STYLE") : NULL;
    if (crt_style && crt_style[0] >= '0' && crt_style[0] < '0' + RR_CRT_STYLES && !crt_style[1]) rrhk.crt_style = crt_style[0] - '0';
    if (lcd_style && lcd_style[0] >= '0' && lcd_style[0] < '0' + RR_LCD_STYLES && !lcd_style[1]) rrhk.lcd_style = lcd_style[0] - '0';
    /* D35, a 3D machine's « CRT picture » of a test run: 0 the internal resolution, 1 the console's */
    const char *crt_picture = r->test_frames ? getenv("RETRORECOMP_HOST_TEST_CRT_PICTURE") : NULL;
    if (crt_picture && crt_picture[0] >= '0' && crt_picture[0] < '0' + RRHK_CRT_PICTURES && !crt_picture[1])
        rrhk.crt_picture = crt_picture[0] - '0';
    /* D35, « CRT mask » of a test run: 0 the screen's pixels, 1 the game's */
    const char *crt_mask = r->test_frames ? getenv("RETRORECOMP_HOST_TEST_CRT_MASK") : NULL;
    if (crt_mask && crt_mask[0] >= '0' && crt_mask[0] < '0' + RR_CRT_MASKS && !crt_mask[1]) rrhk.crt_mask = crt_mask[0] - '0';
    const char *crt_pass = r->test_frames ? getenv("RETRORECOMP_HOST_TEST_CRT_PASS") : NULL;   /* "0": stage 1 on the card too */
    r->crt_pass_off = crt_pass && !strcmp(crt_pass, "0");
    /* D35: a run opening on a CRT look or an LCD style on the card compiles the graphics card's pass now rather than in its first frame */
    const bool lcd_card = rrhk.filter == RR_FILTER_LCD && rr_lcd_on_card(rrhk.lcd_style);
    if ((rrhk.filter == RR_FILTER_CRT_FLAT || rrhk.filter == RR_FILTER_CRT_CURVED || lcd_card) && !r->software && !r->crt_pass_off)
        rrhk_crt_pass_prepare(r->ren, lcd_card ? rrhk.lcd_style : -1, lcd_card ? -1 : rrhk.crt_style, rrhk.filter == RR_FILTER_CRT_CURVED);
    /* The graphics options (D14): the saved values, or in a hidden-window test run the defaults; then --gfx; applied once each. */
    if (m->gfx_option_count > 0) rrhk_gfx_start(r->test_frames != 0);
    quit_asked = false;
    start_help = rr_ini_int(L"Interface", L"start_help", 1, rrhk.read_file) != 0;
    turn_badge = rr_ini_int(L"Interface", L"turn_badge", 1, rrhk.read_file) != 0;
    screen_rate = read_screen_rate();
    if (!r->test_frames && !start_shown) { start_shown = true; start_until = start_help ? SDL_GetTicks64() + 4500 : 0; }
    /* Multiplayer: only when the converter started this game in a session (hostkit_session.h); alone, nothing happens. */
    if (!pads || !rrhk_session_open(r)) { close_run(r); return false; }
    resume_open(r);           /* after the session: never in a match */
    rrhk_events_watch(true);
    rrhk_bundle_open_start(); /* a bundle's start: the screen of covers, on the last game played (D70) */
#ifdef __ANDROID__
    SDL_AddEventWatch(left_screen, NULL);
#endif
    return true;
}

static uint64_t now_ticks(void) { return SDL_GetPerformanceCounter(); }

/* D53 (rrhk_rewind.inc, below): a resumed session and the settings reload forget or read the rewind copies again. */
static void rewind_forget(void);
static void rewind_reload(void);
/* A state was loaded (F9, a resumed session, the save menu): the sound and the pacing start again
 * from now, and no rewind copy from before it is kept. */
#include "rrhk_heavy.inc"         /* D72: a resolution too heavy for this PC, said once */
static void state_loaded(RrhkRun *r) { rrhk_audio_pause_output(r); r->next = now_ticks(); rewind_forget(); load_restart(); }
#include "rrhk_pack.inc"          /* deflate for the screenshots, the quick states and the save menu's pictures */
#include "rrhk_resume.inc"
#include "rrhk_restart.inc"       /* D71: a game that starts itself again comes back in front, where it was */

/* D36's F2 switch: what the loop itself reads from the settings at start (the reminders, the turn badge, « Resume last session »),
 * read again from the file now in use. */
void rrhk_main_settings_reload(void) {
    start_help = rr_ini_int(L"Interface", L"start_help", 1, rrhk.read_file) != 0;
    turn_badge = rr_ini_int(L"Interface", L"turn_badge", 1, rrhk.read_file) != 0;
    screen_rate = read_screen_rate();
    if (resume.offered && resume.key[0]) resume.on = rr_ini_int(L"Resume", resume.key, 0, rrhk.read_file) == 1;
    rewind_reload();                   /* D53: this game's own settings or the shared ones (D36) */
}
#ifdef __clang__
#pragma clang attribute push(__attribute__((minsize)), apply_to = function)
#endif
#include "rrhk_shot.inc"          /* D43: screenshots */
#ifdef __clang__
#pragma clang attribute pop
#endif
#include "rrhk_rewind.inc"        /* D53: rewind */
#include "rrhk_refresh.inc"       /* D54: the screen's rate in full screen */
#ifdef __clang__
#pragma clang attribute push(__attribute__((minsize)), apply_to = function)
#endif
#include "rrhk_saves.inc"         /* the save menu: slots with their pictures, undo and redo (the first F2 tile) */
#ifdef __clang__
#pragma clang attribute pop
#endif

/* A computer's fast loading shows few pictures: a sign that moves tells it from a game that hangs. */
static void fast_sign(RrhkRun *r, int ox, int oy, int unit, int y, Uint64 now) {
    static const char *const sign[4] = {"o...", ".o..", "..o.", "...o"};      /* as wide at every step */
    char line[96];
    snprintf(line, sizeof line, "%s %s", rr_tr("Fast loading"), sign[now / 250 % 4]);
    rr_menu_plate(r->ren, ox, oy, unit, y, line, -1);
}

/* ---- Notices over the game (1.7.4) ----
 * A notice is a dark plate at the bottom of the menu grid, drawn on the window after the picture (never in the machine's
 * picture). For a few seconds after the game opens, two more plates say what a player needs before anything else: the help
 * key, the controls key and how to quit; then, on a computer, who has the keyboard (the game controls, or the computer alone:
 * then only a gamepad plays), and on a console the Quit and Restart combinations of player 1's gamepad when one is plugged in.
 * Shown once per run of the program (a guest that restarts opens the shell again), never in a hidden-window test run, and
 * gone as soon as a menu opens. */

bool rrhk_turn_badge(void) { return turn_badge; }
void rrhk_toggle_turn_badge(void) {
    turn_badge = !turn_badge;
    if (!rrhk_write_ready() || !rr_ini_set(L"Interface", L"turn_badge", turn_badge ? L"1" : L"0", rrhk.ini_file))
        snprintf(rrhk.status, sizeof(rrhk.status), "%s", rrhk_tr("Config unavailable", "Config inaccessible"));
}
bool rrhk_start_help(void) { return start_help; }
/* D70: a bundle's screen of covers at the start is a menu, which ends the opening plates: the game the player then plays shows them. */
void rrhk_start_plates_again(void) { if (!run.test_frames && start_help) start_until = SDL_GetTicks64() + 4500; }
void rrhk_toggle_start_help(void) {
    start_help = !start_help;
    if (!rrhk_write_ready() || !rr_ini_set(L"Interface", L"start_help", start_help ? L"1" : L"0", rrhk.ini_file))
        snprintf(rrhk.status, sizeof(rrhk.status), "%s", rrhk_tr("Config unavailable", "Config inaccessible"));
}

bool rrhk_software_fallback(const char *renderer, const char *video_driver) {
    return renderer && !strcmp(renderer, "software") && !(video_driver && !strcmp(video_driver, "dummy"));
}

static void draw_notices(RrhkRun *r) {
    const RrhkMachine *m = r->machine;
    if (r->software_notice && !(rrhk.status[0] && SDL_GetTicks64() < rrhk.status_until)) {
        r->software_notice = false;     /* once, when no other notice is showing */
        rrhk_notice(rr_tr("Software rendering: no graphics acceleration"), 6000);
    }
    if (!start_until && !rrhk.status[0] && !r->fast) return;      /* nothing to show: no clock read, no layout (every frame comes here) */
    const Uint64 now = SDL_GetTicks64();
    if (now >= start_until) start_until = 0;
    if (!start_until && !r->fast && !(rrhk.status[0] && now < rrhk.status_until)) return;
    int ox, oy, unit, y = rrhk_chat_notice_line();
    rr_menu_layout(r->ren, &ox, &oy, &unit);
    if (start_until && !rrhk.paused && !(RRHK_NO_WINDOW && rrhk_touched)) {      /* keys and buttons a player by finger does not have */
        char line[200], quit[48], restart[48];
        const bool computer = m->keyboard_pad != NULL, guest_keyboard = computer && !m->keyboard_pad();
        const bool own_f1 = guest_keyboard || !rrhk_options_host_fkey(SDL_SCANCODE_F1, KMOD_NONE, false);
        const char *escape = rr_tr("Esc  Close / Quit");
        int used = rrhk_start_keys(line, sizeof line, own_f1);
        if (!guest_keyboard && used > 0 && used < (int)sizeof line)
            snprintf(line + used, sizeof line - (size_t)used, " | %.*s: %s", (int)strcspn(escape, " "), escape, rr_tr("Quit"));
        rr_menu_plate(r->ren, ox, oy, unit, y, line, -1);
        y -= 16;
        line[0] = 0;
        if (computer) {
            if (guest_keyboard) snprintf(line, sizeof line, rr_tr("%s keyboard: only the gamepad plays"), m->console_name);
            else snprintf(line, sizeof line, "%s", rr_tr("Game controls on the keyboard"));
            rr_menu_plate(r->ren, ox, oy, unit, y, line, guest_keyboard ? RR_ICON_KEYBOARD_SMALL : RR_ICON_GAMEPAD_SMALL);
            y -= 16;
        } else if (rrhk.pads[0] && (rrhk_combo_set(0, true) || (rrhk_combo_set(1, true) && !rrhk_session_guest()))) {
            rrhk_combo_value(quit, sizeof quit, 0, true);
            rrhk_combo_value(restart, sizeof restart, 1, true);
            used = rrhk_combo_set(0, true) ? snprintf(line, sizeof line, "%s: %s", quit, rr_tr("Quit")) : 0;
            if (rrhk_combo_set(1, true) && !rrhk_session_guest() && used >= 0 && used < (int)sizeof line)   /* a guest cannot restart */
                snprintf(line + used, sizeof line - (size_t)used, "%s%s: %s", used ? " | " : "", restart, rr_tr("Reset"));
            rr_menu_plate(r->ren, ox, oy, unit, y, line, RR_ICON_GAMEPAD_SMALL);
            y -= 16;
        }
    }
    if (rrhk.status[0] && now < rrhk.status_until) rr_menu_plate(r->ren, ox, oy, unit, y, rrhk.status, -1);
    else if (r->fast) fast_sign(r, ox, oy, unit, y, now);      /* any other notice keeps the line */
}

/* 16 December 2026: the texts that name the menu's key, as the player set it (none when cleared). The start's first line: « F1: Help | F2: Menu »
 * (Ctrl+ before them where a computer's F keys are its own), its length; and the notice of a game whose gun is an option. */
int rrhk_start_keys(char *line, size_t size, bool own_f1) {
    char menu_key[64];
    if (!rrhk_hotkey_name(RRHK_COMBO_OPTIONS, menu_key, sizeof menu_key)) snprintf(menu_key, sizeof menu_key, "%s", own_f1 ? "Ctrl+F2" : "F2");
    return menu_key[0] ? snprintf(line, size, "%s: %s | %s: %s", own_f1 ? "Ctrl+F1" : "F1", rr_tr("Help"), menu_key, rr_tr("Menu"))
                       : snprintf(line, size, "%s: %s", own_f1 ? "Ctrl+F1" : "F1", rr_tr("Help"));
}
const char *rrhk_gun_hint(char *out, size_t size) {
    return rrhk_key_text(rr_tr("F2: aim the gun with the pad"), "F2", RRHK_COMBO_OPTIONS, out, size);
}
/* Whether a frame reads port 2's word: not in a pointer game that does not keep player 2 (its gun is plugged there). One
 * rule for a live frame and for a frame run again after a correction (rrhk_session.inc): a machine keeps that word in its
 * state even when the game never reads it, so two rules make two seats differ. */
static bool reads_port2(const RrhkMachine *m) { return m->pointer_keeps_player2 || !rrhk_gun_plugged(); }

/* The first half of an iteration: events, quit and restart, the state requests, the pads, and the machine's frame (or,
 * for a guest that owns the loop, the hand-over of the pad words: the guest runs when the caller returns). false: stop. */
static bool begin_frame(RrhkRun *r) {
    const RrhkMachine *m = r->machine;
    memset(r->ticks, 0, sizeof r->ticks);
    r->cpu_started = r->timing_enabled ? rrhk_thread_cpu() : 0;
    r->ran_frame = false;
    if (r->timing_enabled) r->ticks[0] = now_ticks();
    /* A session paces itself (the worker's time sync): the sound queue never holds a frame back there. */
    if (!rrhk_session_on) rrhk_audio_wait_room(r);
    if (m->frame_start) m->frame_start(r->win, r->ren);
    rrhk_poll_events(r);
    refresh_follow(r);        /* D54: after F4 or the row, before the frame */
    /* 1.7.4: the Quit combination asks "Quit?" like Esc, once per hold (a hidden-window test run stops as before). */
    /* both are read at every frame: a Restart met while Quit acts is lost, never kept for later */
    const bool quit_held = rrhk_options_quit(rrhk.menu), restart = rrhk_options_restart(rrhk.menu);
    if (quit_held && !quit_asked) {
        quit_asked = true;
        if (r->test_frames) r->running = false; else rrhk_quit_ask();
    } else if (!quit_held) {
        quit_asked = false;
        if ((restart || rrhk_hub_take_restart()) && !rrhk_bundle_start_open()) {     /* D70: not under a bundle's start screen */
            /* In multiplayer the host's restart goes to everyone at the same frame (a guest is told only the host can). The
             * F2 Restart tile (1.9.0) comes this way too. */
            if (!rrhk_session_on) { m->reset(); rrhk_audio_pause_output(r); rrhk.menu = 0; rewind_forget(); load_restart(); }
            else if (rrhk_session_restart()) rrhk.menu = 0;
        }
    }
    /* 1.7.5: Quick save and Quick load on player 1's pad, as F8 and F9 in play (the same request, the same notices). Both are
     * watched every frame, so that a hold begun in a menu is never taken for a new one; they act in play only. */
    rrhk_speed_combos();      /* 1.7.6: Fast forward and Max speed, player 1's pad combinations; in a match they only say they are refused */
    const bool quick_save = rrhk_options_quick_save(rrhk.menu), quick_load = rrhk_options_quick_load(rrhk.menu);
    if (!rrhk.menu && !rrhk_refresh_asking() && !r->pending_state && !resume.closing && (quick_save || quick_load))
        r->pending_state = quick_load ? 2 : 1;
    rrhk_options_let_go(!rrhk.menu && !rrhk.paused);
    if (rrhk_options_screenshot(rrhk.menu) && !rrhk.menu && !rrhk_refresh_asking() && !resume.closing) shot.wanted = true;
    if (rrhk_options_autofire(rrhk.menu) && !rrhk.menu && !rrhk_refresh_asking()) rrhk_toggle_autofire();      /* D44: as F6 */
    /* Arthur, 15 December 2026: F3's look (a press) and F4's display mode (held a quarter of a second) on the pad, in play */
    const bool look = rrhk_options_look(rrhk.menu), display = rrhk_options_display(rrhk.menu);
    if (look && !rrhk.menu && !rrhk_refresh_asking() && !rrhk_next_look(r)) r->running = false;     /* ended below, as F3 ends it */
    if (rrhk_options_look_back(rrhk.menu) && !rrhk.menu && !rrhk_refresh_asking() && !rrhk_previous_look(r)) r->running = false;     /* Shift+F3's */
    if (display && !rrhk.menu && !rrhk_refresh_asking()) rrhk_cycle_display();
    if (rrhk_options_frame(rrhk.menu) && !rrhk.menu && !rrhk_refresh_asking()) rrhk_fit_frame_press();     /* D68 */
    if (rrhk_options_swap(rrhk.menu)) rrhk_swap_press();
    /* « Resume last session »: a stop first writes this game's .last (the loop runs on until it is done, two seconds at most). */
    resume_save_notice(m);
    resume_test_quit(r);
    if (restart_asked()) r->running = false;      /* D71: at once, paused or not (the machine's own loop runs no frame while paused) */
    if (!r->running && !resume_hold_stop(r)) return false;
    /* Multiplayer: F8, F9 and their pad combinations are the host's, for every seat at the same frame, on the match's own
     * state in memory (rrhk_session_state; a guest is told only the host can); no fast loading, no speed key. */
    if (rrhk_session_on && r->pending_state) {
        const bool load = r->pending_state == 2;
        r->pending_state = 0;
        rrhk_session_state(load);
    }
    /* A computer's fast loading key: no pacing, no sound (rrhk_audio_frame), a few pictures a second (end_frame). The queue is
     * cleared at both ends, so the sound of play starts again clean. */
    bool fast = !rrhk_session_on && m->fast_forward && m->fast_forward();
    if (fast != r->fast) { r->fast = fast; r->fast_shown = 0; r->next = now_ticks(); rrhk_audio_pause_output(r); }
    if (r->pending_state && m->state_ready()) {
        bool load = r->pending_state == 2;
        bool ok = state_path_known(r) && rrhk_state_file_ex(m, r->state_path, load, !load);      /* a large F8 state packs behind the game (review S4) */
        r->pending_state = 0;
        /* A build without states has one answer for both keys: its own notice. */
        const char *message = ok ? (load ? rrhk_tr("Quick state loaded", "Partie chargee") : rrhk_tr("Quick state saved", "Partie sauvegardee")) :
            (load && !m->no_states ? rrhk_tr("No compatible quick state to load", "Aucune sauvegarde compatible") :
             m->save_failed_en ? rrhk_tr(m->save_failed_en, m->save_failed_fr) : rrhk_tr("Cannot save game state", "Impossible de sauvegarder"));
        rrhk_notice(message, 1800);
        if (ok) { rrhk.menu = rrhk.parent_menu = 0; rrhk.capturing = 0; }
        if (ok && load) state_loaded(r);
        if (ok && !load) saves_quick_saved();      /* the save menu shows the quick save with its picture */
        pack_behind_start();
    }
    saves_serve(r);                    /* the save menu's request, at the same safe boundary */
    pack_behind_poll();                /* F8's packing behind the game: a failure said as soon as it ends */
    resume_closing(r);
    if (!r->running) return false;
    resume_start(r);
    /* The speed (decision D12): Tab held 2.5x, max speed 5x, as the Game Boy host ran them. Only the pacing changes, and the
     * output stays silent meanwhile: the machine's sound is dropped by rrhk_audio_frame, the machine told to hold its own
     * output like a pause (its pause hook), the ring cleared at each change. */
    const int speed = rrhk.menu || rrhk.paused || rrhk_session_on ? 100 : rrhk.max_speed ? 500 : rrhk.fast_hold ? 250 : 100;
    if (speed != r->speed) {
        r->speed = speed; r->next = now_ticks();
        rrhk_sound_hold(speed != 100 || rw.active);     /* a rewind under way stays silent (D53) */
        rrhk_audio_pause_output(r);
    }
    /* The player chose another output device, or the one in use was unplugged. */
    if (rrhk_audio_device_serial() != r->device_serial || r->device_lost) {
        r->device_serial = rrhk_audio_device_serial(); r->device_lost = false;
        if (!rrhk_audio_reopen(r)) fprintf(stderr, "[host] no sound output could be opened; physical latency unmeasured\n");
        r->next = now_ticks();
    }
    /* A quick-state request waits for the machine's safe boundary, so a menu lets a machine that the kit drives frame by frame run
     * on until then. A machine whose guest owns the loop (Game Boy, Master System, Game Gear) never does: its guest would keep
     * running, and receive the pad, behind the menu; the request stays pending until the menu is closed and a boundary comes. */
    /* A menu just closed into the game: the key or button that closed it (Enter on a save, A, Esc) stays the menu's until let go. */
    static int menu_before;
    if (menu_before && !rrhk.menu) rrhk_keep_held_keys(); else rrhk_kept_update();
    menu_before = rrhk.menu;
    bool idle = (rrhk.menu != 0 || rrhk.paused) && (!r->pending_state || r->driven) && (!saves.ask || r->driven);   /* the save menu's too */
    /* D54: while « Keep 50 Hz? » is up the machine waits, as behind a menu: no press made for the question reaches the game */
    if (rrhk_refresh_asking() && !rrhk_session_on) idle = true;
    /* Multiplayer: the worker says when the live frame runs (a menu or the Pause key asks everyone to pause instead of
     * stopping this PC alone); silent frames run inside rrhk_session_frame, a driven machine's in its guest (2: the guest runs
     * one silent frame, then calls rrhk_frame_done, which ends it without a picture). */
    int session = 0;
    if (rrhk_session_on) {
        const Uint64 asked = now_ticks();
        session = rrhk_session_frame(r, m->input_frame ? m->input_frame() : r->frame);
        load.start += now_ticks() - asked;     /* D72: the other PC's time, not this one's */
        if (session < 0) { r->running = false; return false; }
        idle = session == 0;
    }
    const bool silent = session == 2;
    /* D53: held, Rewind loads a copy and runs this frame from it, silent (1), or runs no frame (2: the same picture again) */
    const int rewound = rrhk_session_on ? 0 : rewind_step(r);
    if (rewound == 2) idle = true;
    m->pause(idle || speed != 100);
    /* Explicit performance reports only; include CPU, audio preparation,
     * drawing and Present, but exclude intentional pacing/menu waits. */
    r->work_started = m->cost_enabled && m->cost_enabled() && !rrhk.menu && !rrhk.paused ? now_ticks() : 0;
    uint64_t input_frame = m->input_frame ? m->input_frame() : r->frame;
    /* No input reaches a frame run behind an open menu (a quick-state or save request waiting for a machine that cannot save at
     * this boundary, the Mega Drive's busy bus): the press that asked is the menu's (the save menu's review, S2). */
    const bool held = rewound || (!rrhk_session_on && (rrhk_refresh_asking() || rrhk.menu));
    uint16_t pad1 = held ? 0 : rrhk_pad_word(0, input_frame);
    rrhk_motion_sync();                                         /* D47: the gyros on or off, before the guns and the mice read them */
    if (!rrhk_gun_plugged()) rrhk_cursor_idle();                 /* a gun game: rrhk_pointer_cursor's rule, here or in the session */
    else if (!rrhk_session_on) rrhk_pointer_sample(r->win, r->ren, pad1, input_frame);
    r->ran = !idle;
    if (r->ran) {
        if (r->timing_enabled) r->ticks[1] = now_ticks();
        if (m->before_frame && !silent) {
            RrhkAudioProbe probe = {r->audio_playing, rrhk_audio_queued(r),
                                    (unsigned)r->have.freq, r->have.samples};
            m->before_frame(&probe, input_frame);
        }
        const Uint64 session_started = session ? now_ticks() : 0;
        if (!m->run_frame(pad1, reads_port2(m) && !held ? rrhk_pad_word(1, input_frame) : 0)) { r->running = false; return false; }
        if (session == 1) rrhk_session_frame_done(r, now_ticks() - session_started);
        if (!silent) {
            ++r->frame;
            r->ran_frame = true;
            if (!rewound && speed == 100 && !session) rewind_keep(r);     /* D53: a copy every few live frames */
        }
    }
    watch_load(r, r->ran && !silent);
    return true;
}

/* ---- 1.7.7 (HOST_KIT D30): Sync to display ----
 * The refresh is measured, not read (SDL2's display mode gives whole hertz: 60 for 59.94): 26 presents with vsync on, the median
 * of the last 20 intervals; a present that does not wait (a hidden window, the dummy driver, a driver that forces vsync off)
 * gives no refresh. RETRORECOMP_TEST_REFRESH_HZ stands for the measurement in the kit's own checks. The game does not run
 * meanwhile: at start (before its first picture), after the row changed (in the menu) or the window moved to another display. */
static double measure_refresh(RrhkRun *r) {
    const char *test = getenv("RETRORECOMP_TEST_REFRESH_HZ");
    if (test && *test) return atof(test);
#ifdef __ANDROID__
    /* The app read it from the system. Measured while the app opens it came out between 58.1 and 60.5 for one 60 Hz phone: more
     * often than not too far from the machine's rate to lock. */
    const char *told = getenv("RR_ANDROID_REFRESH_HZ");
    if (told && atof(told) > 0.0) return atof(told);
#endif
    enum { PRESENTS = 26, SKIP = 6 };
    Uint64 at[PRESENTS], gaps[PRESENTS - SKIP];
    if (!rrhk_sync.vsync) SDL_RenderSetVSync(r->ren, 1);
    for (int i = 0; i < PRESENTS; ++i) {
        if (r->frame) { rrhk_present_picture(r); rrhk_menu_draw(r->ren); }
        else { SDL_SetRenderDrawColor(r->ren, 0, 0, 0, 255); SDL_RenderClear(r->ren); }
        SDL_RenderPresent(r->ren);
        at[i] = now_ticks();
    }
    if (!rrhk_sync.vsync) SDL_RenderSetVSync(r->ren, 0);
    for (int i = SKIP; i < PRESENTS; ++i) gaps[i - SKIP] = at[i] - at[i - 1];
    for (int i = 1; i < PRESENTS - SKIP; ++i)
        for (int j = i; j > 0 && gaps[j] < gaps[j - 1]; --j) { const Uint64 t = gaps[j]; gaps[j] = gaps[j - 1]; gaps[j - 1] = t; }
    const double period = (double)gaps[(PRESENTS - SKIP) / 2] / (double)r->frequency;
    return period >= 1.0 / 400.0 && period <= 1.0 / 20.0 ? 1.0 / period : 0.0;
}

/* The decision for the machine's current rate (a machine may change it: PAL/NTSC, a computer's screen mode). */
static void sync_decide(RrhkRun *r) {
    const RrhkMachine *m = r->machine;
    rrhk_sync.machine_hz = m->frame_seconds > 0.0 ? 1.0 / m->frame_seconds : 0.0;
    rrhk_sync.lock = false;
    rrhk_sync.why = NULL;
    if (!rrhk_sync.active || rrhk_sync.mode == RRHK_SYNC_FREE || rrhk_sync.mode == RRHK_SYNC_VARIABLE) return;
    /* Multiplayer first: the session sets the pace (Variable refresh is already free and stays so). */
    if (rrhk_session_on) rrhk_sync.why = "Free: network play sets the pace";
    else if (m->own_audio && !m->audio_ratio) rrhk_sync.why = "Free: its sound cannot follow yet";
    else if (rrhk_sync.refresh_hz <= 0.0) rrhk_sync.why = "Free: the screen's refresh is unknown";
    else if (!rrhk_sync_decide(rrhk_sync.mode, rrhk_sync.refresh_hz, rrhk_sync.machine_hz)) rrhk_sync.why = "far";
    else rrhk_sync.lock = true;
}

/* A menu or the pause: the machine waits. In a session a menu does not stop the frames (everyone pauses only when the session says so). */
static bool waits(void) { return rrhk_session_on ? rrhk_session_paused() : rrhk.menu || rrhk.paused; }

bool rrhk_waits(void) { return waits(); }

/* Each iteration, before the picture: the measurement when one is due, the vsync the mode wants now, the sound's factor.
 * true: this iteration is paced by the present. */
static bool sync_frame(RrhkRun *r) {
    const RrhkMachine *m = r->machine;
    if (!rrhk_sync.active || !r->ren) return false;
    const bool wants_refresh = rrhk_sync.mode == RRHK_SYNC_AUTO || rrhk_sync.mode == RRHK_SYNC_LOCKED;
    if (rrhk_sync.remeasure) {
        rrhk_sync.remeasure = false;
        if (wants_refresh) {
            rrhk_audio_pause_output(r);
            rrhk_sync.refresh_hz = measure_refresh(r);
            r->next = now_ticks(); r->presented = 0;      /* the measurement is no frame held long, nor late */
        }
        rrhk_sync.machine_hz = -1.0;
    }
    if (rrhk_sync.machine_hz != (m->frame_seconds > 0.0 ? 1.0 / m->frame_seconds : 0.0)) {
        sync_decide(r);
        RrhkNumeric numeric;
        rrhk_numeric_begin(&numeric);
        fprintf(stderr, "[host] sync to display: %s, screen %.3f Hz (measured), machine %.3f Hz, %s; physical latency unmeasured\n",
                rrhk_sync.mode == RRHK_SYNC_AUTO ? "auto" : rrhk_sync.mode == RRHK_SYNC_LOCKED ? "locked" :
                rrhk_sync.mode == RRHK_SYNC_FREE ? "free" : "variable refresh", rrhk_sync.refresh_hz, rrhk_sync.machine_hz,
                rrhk_sync.lock ? "locked" : "free");
        rrhk_numeric_end(&numeric);
    }
    if (rrhk_sync.announce) rrhk_sync_notice();
    const bool other_speed = r->fast || r->speed != 100;
    const bool paced = rrhk_sync.lock && !other_speed && !rrhk.menu && !rrhk.paused;
#ifdef _WIN32
    const bool usual = false;          /* before 1.7.7: Windows presents without waiting */
#else
    const bool usual = true;           /* before 1.7.7: the vsync hint on Linux */
#endif
    /* A menu never waits for the screen (28 December 2026; since 1.7.7 a locked game's did, and on Linux every game's). A present that
     * waits returns as a refresh begins, on Direct3D with a picture still queued: the keys and the pads were read right after it, and the
     * picture that answers a press was shown one and a half to three refreshes later, up to 60 ms at 50 Hz (Arthur: the menu late on a
     * real 50 Hz full screen). end_frame's own wait paces the menu. */
    const bool vsync = rrhk_sync.mode == RRHK_SYNC_FREE || rrhk_sync.mode == RRHK_SYNC_VARIABLE ? false :
                       !waits() && (rrhk_sync.lock ? !other_speed : usual && !r->fast);
    if (vsync != rrhk_sync.vsync && SDL_RenderSetVSync(r->ren, vsync ? 1 : 0) == 0) rrhk_sync.vsync = vsync;
    /* In a session the sound follows the worker's time sync instead (rrhk_session_audio_base: 1.0 at ppm 0). */
    rrhk_audio_set_base(r, rrhk_session_on ? rrhk_session_audio_base() :
                        paced && rrhk_sync.machine_hz > 0.0 ? rrhk_sync.machine_hz / rrhk_sync.refresh_hz : 1.0);
    return paced;
}

/* A late frame of a locked game (28 December 2026; the Saturn's adapter had it alone since 14 December). The present paces the game: a
 * frame ready just after its refresh waited for the whole of the next one, and nothing won that refresh back. The picture looks even, the
 * game runs below its speed, and the sound, which the game makes, runs out: on a screen whose presents wait for their own refresh, one
 * frame of 25 ms in thirty cut it twenty times a minute whatever the reserve. So a picture that comes after its moment is given without
 * waiting: the next frame starts at once, and the frames shorter than a refresh win the time back. Its place on the screen is the next
 * refresh, as before; a picture given before that refresh takes it.
 * `behind` is how late the game was as the last present returned, counted on the screen's rate: 0 for a machine that is never late, whose
 * presents all wait as before; below 0, down to AHEAD_MOST refreshes, the pictures it has given in advance. Some screens keep two or three
 * waiting (OpenGL's drivers, Wayland gives one back at once): there a late frame takes one of these and loses nothing, and time won back
 * then would be a game too fast, one more frame of sound waiting at each (the independent read of 28 December 2026).
 * Time is not won back once the sound was silent for it (its reserve is made again by then: more would only be delay), nor beyond LATE_MOST
 * refreshes (a load). RETRORECOMP_LATE_FRAMES=wait keeps the plain wait.
 * True: the picture in hand is late, and its present will not wait. */
#define LATE_MOST 4
#define AHEAD_MOST 3
static bool late_frame(RrhkRun *r) {
    static int plain = -1;
    if (plain < 0) { const char *wait = getenv("RETRORECOMP_LATE_FRAMES"); plain = wait && !strcmp(wait, "wait"); }
    const unsigned gaps = rrhk_audio_gaps(r);
    const bool silent = gaps != r->gaps;
    r->gaps = gaps;
    if (!r->presented) return false;
    const Sint64 refresh = (Sint64)((double)r->frequency / rrhk_sync.refresh_hz), spent = (Sint64)(now_ticks() - r->presented);
    const Sint64 late = r->behind + spent - refresh;
    /* counted again from here: what this frame is late for is forgotten. A frame that is on time (the device alone hiccuped) stays so. */
    if (silent || late > LATE_MOST * refresh) r->behind = SDL_min(SDL_min(r->behind, refresh - spent), 0);
    if (plain || late <= (Sint64)r->frequency / 1000) return false;
    const Uint64 asked = now_ticks();
    const bool given = SDL_RenderSetVSync(r->ren, 0) == 0;
    /* A driver may first wait there for the pictures under way: the screen has held the game after all. Counted again from this present,
     * else every frame that follows is late by that wait, for good. */
    if (now_ticks() - asked > r->frequency / 1000) r->presented = 0;
    return given;
}

/* After the present of a locked iteration: the present waited for the refresh, so the next frame starts now. A present that
 * did not wait is held to 105 % of the machine's speed; thirty in a row (a minimized window, a driver forcing vsync off) end
 * the lock. The refreshes each frame was held are counted (the cadence, never a latency). `started`: when the present began;
 * `late`: it did not wait on purpose (late_frame). */
static void sync_paced(RrhkRun *r, Uint64 started, Uint64 now, bool late) {
    const Uint64 period = (Uint64)(r->machine->frame_seconds * (double)r->frequency);
    const Uint64 refresh = (Uint64)((double)r->frequency / rrhk_sync.refresh_hz);
    const Uint64 due = r->presented - (Uint64)SDL_max(r->behind, 0);      /* when the last picture was due (presented itself, when nothing is late) */
    const bool waited = !late && now - started > r->frequency / 1000;
    if (late) {
        SDL_RenderSetVSync(r->ren, 1);
        ++rrhk_sync.late;
        rrhk_sync.quick_presents = 0;      /* the next one may return at once for it: no sign that the screen is not waited for */
    } else if (r->presented && now - due < refresh / 2) {
        if (++rrhk_sync.quick_presents >= 30 && !getenv("RETRORECOMP_TEST_REFRESH_HZ")) {
            rrhk_sync.lock = false; rrhk_sync.why = "Free: the screen's refresh is unknown";
            fprintf(stderr, "[host] sync to display: the presents do not wait for the refresh, free from now on\n");
            rrhk_audio_set_base(r, 1.0);
        }
        const Uint64 floor = due + period * 95 / 100;
        while (now_ticks() < floor) { if (floor - now_ticks() > r->frequency / 500) SDL_Delay(1); }
        now = now_ticks();
    } else if (r->presented) {
        rrhk_sync.quick_presents = 0;
        const Uint64 held = (now - r->presented + refresh / 2) / (refresh ? refresh : 1);
        ++rrhk_sync.held[held < 1 ? 0 : held > 4 ? 3 : held - 1];
    }
    /* A present that waited ends on a refresh, a whole number of them after the last picture was due: no clock's or measure's small
     * error adds up. */
    const Sint64 one = (Sint64)refresh, most = AHEAD_MOST * one;
    Sint64 behind = r->presented ? r->behind + (Sint64)(now - r->presented) - one : 0;
    if (behind < -most) behind = -most;
    if (waited && one) behind = (behind + most + one / 2) / one * one - most;
    r->behind = behind;
    r->presented = now;
    r->next = now;
}

/* The second half: the sound of the frame just run, the picture, the title, the menus and notices, and the pacing. */
static void end_frame(RrhkRun *r) {
    const RrhkMachine *m = r->machine;
    if (r->ran) {
        if (r->timing_enabled) r->ticks[2] = now_ticks();
        rrhk_audio_frame(r);
        if (r->test_frames && r->frame >= r->test_frames) r->running = false;
    } else if (!rrhk_session_on || rrhk_session_paused()) rrhk_audio_idle(r);
    /* Multiplayer: an iteration whose frame has not come yet (the network) keeps the sound waiting, which plays on over the wait.
     * Before 1.9.0 it was thrown away and started again after a reserve of silence at every such wait: the crackle of a game
     * played together (Arthur, Tekken 3, 19 November 2026). */
    if (r->timing_enabled) r->ticks[3] = now_ticks();
    /* Fast loading presents ten pictures a second, whatever its speed: a present is work, and may wait for the screen. A test run's
     * capture window (rrhk_test_capture) and a screenshot keep their frames. */
    const bool shown = !r->fast || shot.wanted || (r->test_frames && r->frame + 16 >= r->test_frames) ||
                       now_ticks() - r->fast_shown >= r->frequency / 10;
    if (r->fast && shown) r->fast_shown = now_ticks();
    const bool paced = sync_frame(r);      /* 1.7.7 (D30) */
    if (shown) rrhk_present_picture(r);

    int current_title_state = (m->interpreted() || m->audio_interpreted() ? 1 : 0);
    /* A cartridge device (GSU, CX4, DSP-1) still running on its instruction
     * core is signalled apart from the CPUs; it is never hidden. */
    if (m->device_interpreted && !current_title_state && m->device_interpreted()) current_title_state = 2;
    if (current_title_state != r->title_state) {
        snprintf(r->caption, sizeof(r->caption), "%s | %s", r->title,
                 current_title_state == 2 ? "Cartridge chip interpreted" :
                 current_title_state ? "Interpreter fallback" : m->native_caption ? m->native_caption : "Native code");
        SDL_SetWindowTitle(r->win, r->caption);
        r->title_state = current_title_state;
    }
    rrhk_menu_draw(r->ren);
    rrhk_chat_draw(r->ren);          /* multiplayer: the chat's lines and entry; the notices stay readable over them */
    if (rrhk.menu) start_until = 0;
    else if (shown) draw_notices(r);
    rrhk_border_draw(r->ren);         /* a camera gun's border, over the menus too: the gun keeps finding the screen */
    /* D54: « Keep 50 Hz? » over the picture, the menus, the tiles and the notices (only the ColecoVision's keypad, in its corner,
     * comes after it); before before_present, which is also where the kit's checks read the frame that is presented */
    if (shown) rrhk_refresh_draw(r->ren);
    if (shown) rrhk_test_capture(r, r->ren);      /* a test run's before/after picture (D62), nothing in play */
    if (m->before_present) m->before_present(r->ren);
    const bool late = paced && shown && late_frame(r);
    Uint64 present_started = r->work_started || paced ? now_ticks() : 0;
    if (r->timing_enabled) r->ticks[4] = now_ticks();
    if (shown) {
        SDL_RenderPresent(r->ren);
        const Uint32 flags = SDL_GetWindowFlags(r->win);
        rrhk_refresh_presented(r->test_frames || (!(flags & (SDL_WINDOW_HIDDEN | SDL_WINDOW_MINIMIZED)) &&
                                                  (flags & SDL_WINDOW_INPUT_FOCUS)));
    }
    shot_step(r);
    Uint64 now = now_ticks();
    r->ticks[5] = now;
    if (r->timing_enabled) r->cpu_worked = rrhk_thread_cpu();
    if (r->work_started && m->cost) m->cost(1000.0 * (now - r->work_started) / r->frequency,
                                           1000.0 * (now - present_started) / r->frequency);
    /* presented 0, « unknown »: the first frame of play after a menu is held from no earlier picture (the cadence of sync_paced) */
    if (waits()) { rrhk_menu_wait(16); r->presented = 0; r->next = now; return; }
    if (paced && shown) {
        sync_paced(r, present_started, now, late);
        if (r->timing_enabled && r->ran_frame) {
            r->ticks[6] = now_ticks();
            rrhk_timing_frame(r);
        }
        return;
    }
    r->presented = now; r->behind = 0;
    if (r->fast || r->unpaced_test) { r->next = now; return; }
    Uint64 period = (Uint64)(m->frame_seconds * r->frequency);
    if (r->speed != 100) period = period * 100 / (Uint64)r->speed;
    if (rrhk_session_on) period = rrhk_session_period(period);
    r->next += period;
    if (!rrhk_session_on) rrhk_audio_pace(r, now);     /* a session's period is the worker's */
    if (r->next > now) {
        Uint32 ms = (Uint32)((r->next - now) * 1000 / r->frequency);
        if (ms > 1) SDL_Delay(ms - 1);
        while (SDL_GetPerformanceCounter() < r->next) {}
    } else if (now - r->next > r->frequency / 4) r->next = now;
    if (r->timing_enabled && r->ran_frame) {
        r->ticks[6] = now_ticks();
        rrhk_timing_frame(r);
    }
}

static void close_run(RrhkRun *r) {
    const RrhkMachine *m = r->machine;
    rrhk_session_close(r, r->running ? RRHK_EXIT_FAILED : RRHK_EXIT_CLOSED);
    rrhk_events_watch(false);
    rewind_close(r);                   /* D53: side effects back before the exit save; the ring goes; the next run decides again */
#ifdef __ANDROID__
    SDL_DelEventWatch(left_screen, NULL);
#endif
    double elapsed = (double)(SDL_GetPerformanceCounter() - r->test_started) / r->frequency;
    if (m->finished) m->finished(elapsed);
    if (r->test_frames) {
        RrhkNumeric numeric;
        rrhk_numeric_begin(&numeric);
        fprintf(stderr, "{\"host_frames\":%llu,\"wall_seconds\":%.6f,\"expected_seconds\":%.6f,"
                "\"measured_fps\":%.6f,\"target_fps\":%.6f,\"video_clock_only\":%s}\n",
                (unsigned long long)r->frame, elapsed, r->frame * m->frame_seconds, r->frame / elapsed, 1.0 / m->frame_seconds,
                r->video_clock_test ? "true" : "false");
        rrhk_numeric_end(&numeric);
    }
    rrhk_timing_write(m, r->timing_path, &r->timing, r->ren, r->frequency);
    free(r->timing.work_ms); r->timing.work_ms = NULL;
    if (r->test_frames) rrhk_script_close();
    if (rrhk_sync.held[0] + rrhk_sync.held[1] + rrhk_sync.held[2] + rrhk_sync.held[3])
        fprintf(stderr, "[host] sync to display: locked frames held 1 refresh %llu, 2 %llu, 3 %llu, 4+ %llu; late, not waited for %llu (the cadence, not a latency)\n",
                (unsigned long long)rrhk_sync.held[0], (unsigned long long)rrhk_sync.held[1],
                (unsigned long long)rrhk_sync.held[2], (unsigned long long)rrhk_sync.held[3], (unsigned long long)rrhk_sync.late);
    rrhk_audio_set_base(r, 1.0);
    rr_feedback_close_screen(r->ren);
    remember_window();
    shot_close();
    pack_wait();                     /* F8's packing behind the game, whole before the game ends */
    saves_close();
    rrhk_bundle_close();             /* D70: the covers' textures; a game left for another hands the foreground on */
    rrhk_audio_close(r);
    rrhk_rumble_stop();
    restart_let_go(r);        /* D71: the pads and the window still there */
    rrhk_close_pads();
    rr_menu_shutdown(); free(r->upscaled); if (r->tex) SDL_DestroyTexture(r->tex);
    rr_xbr_destroy(&r->xbr);
    rr_scanlines_destroy(&r->scanlines);
    rr_look_destroy(&r->look);
    SDL_free(r->ghost); r->ghost = NULL; r->ghost_size = 0; r->ghost_valid = false;
    SDL_free(r->lit); r->lit = NULL; r->lit_size = 0;
    rrhk_crt_pass_release();
    SDL_ShowCursor(SDL_ENABLE);
    refresh_close();          /* D54: SDL_DestroyWindow gives the desktop's mode back */
    restart_prepare();        /* D71: with the window still there */
    SDL_DestroyRenderer(r->ren); SDL_DestroyWindow(r->win);
    r->ren = NULL; r->win = NULL; r->tex = NULL; r->upscaled = NULL;
}

int rrhk_main(const RrhkMachine *m, const char *title, int scale) {
    if (!open_run(m, title, scale)) return 1;
    RrhkRun *r = &run;
    while (r->running) {
        if (!begin_frame(r)) break;
        end_frame(r);
    }
    close_run(r);
    return 0;
}

/* A guest that owns the loop: it ran a frame, and calls here with the picture ready. The end of that iteration, then as many
 * iterations as the menus need (the guest does not run meanwhile), then the beginning of the one the guest runs for. */
bool rrhk_open(const RrhkMachine *m, const char *title, int scale) { return open_run(m, title, scale); }

bool rrhk_frame_done(void) {
    RrhkRun *r = &run;
    if (!r->win) return false;
    /* A silent frame of a session (its guest ran it again after a correction) is neither shown nor paced. */
    if (!(rrhk_session_on && rrhk_session_silent_done(r))) end_frame(r);
    while (r->running) {
        if (!begin_frame(r)) return false;
        if (r->ran) return true;
        end_frame(r);
    }
    return false;
}

void rrhk_stop(void) { resume_restart_in_process(); run.running = false; }     /* a reset: no last session saved, a fresh reopen */

void rrhk_pointer_poll(uint16_t pad1) {
    /* In a session the frame's guns came with its RUN (rrhk_session.inc aim): a read in the middle of a frame changes nothing. */
    if (run.win && rrhk_gun_plugged() && !rrhk_session_on)
        rrhk_pointer_sample(run.win, run.ren, pad1, run.machine->input_frame ? run.machine->input_frame() : run.frame);
}

void rrhk_close(void) {
    if (run.win) close_run(&run);
}

SDL_Window *rrhk_window(void) { return run.win; }

/* The renderer's largest texture (0: SDL states none), once the window is open. */
bool rrhk_picture_limit(int *width, int *height) {
    if (!run.ren) return false;
    if (width) *width = run.limit_w;
    if (height) *height = run.limit_h;
    return true;
}

/* F4 and the computers' own display shortcut. Window, then integer-scale fullscreen, then fit fullscreen, then the window
 * again at the position and size it had (divergence 8). Going from one fullscreen mode to the other keeps the window as it is. */
static void display_mode(int wanted) {
    if (RRHK_NO_WINDOW && !wanted) wanted = RRHK_FIRST_DISPLAY;
    bool leaving_window = rrhk.fullscreen == 0, entering_window = wanted == 0;
    if (leaving_window) remember_window();
    if (leaving_window || entering_window) rrhk_window_kit_resize(false);     /* D63: the kit's own resize, never reshaped */
    if ((leaving_window || entering_window) &&
        SDL_SetWindowFullscreen(run.win, wanted ? SDL_WINDOW_FULLSCREEN_DESKTOP : 0) != 0) return;
    rrhk.fullscreen = wanted;
    if (wanted) rrhk.fullscreen_last = wanted;
    if (entering_window) restore_window();
    /* 1.7.4: the mode is named, as F3 names the filter. D54: after F4 or Alt+Enter refused the screen-mode question (the same
     * press, just before), both are said: the refusal first, then the mode. */
    const char *refused = rr_tr("Real full screen: OFF");
    if (SDL_GetTicks64() < rrhk.status_until && strcmp(rrhk.status, refused) == 0) {
        char both[sizeof rrhk.status];
        snprintf(both, sizeof both, "%s - %s", refused, rrhk_display_name(wanted));
        rrhk_notice(both, 3000);
    } else rrhk_notice(rrhk_display_name(wanted), 1800);
    if (!rrhk_write_ready() || !rr_display_save(rrhk.ini_file, rrhk.data_dir, rrhk.video_section, L"display_mode", wanted) ||
        (wanted && !rr_display_save(rrhk.ini_file, rrhk.data_dir, rrhk.video_section, L"fullscreen_mode", wanted)))
        snprintf(rrhk.status, sizeof(rrhk.status), "%s", rrhk_tr("Config unavailable", "Config inaccessible"));
}
/* D36's F2 switch: the mode the settings now in use give, applied as F4 applies it (the window or the full screen). */
void rrhk_display_set(int wanted) { if (wanted >= 0 && wanted < RR_DISPLAY_MODES && wanted != rrhk.fullscreen) display_mode(wanted); }
void rrhk_cycle_display(void) { display_mode(RRHK_NO_WINDOW ? 1 + rrhk.fullscreen % (RR_DISPLAY_MODES - 1) : (rrhk.fullscreen + 1) % RR_DISPLAY_MODES); }      /* window, pixel-perfect, fit, stretched (1.7.4) */
void rrhk_toggle_fullscreen(void) { display_mode(rrhk.fullscreen ? 0 : rrhk.fullscreen_last); }      /* Alt+Enter (D45) */

void rrhk_notice(const char *text, Uint64 milliseconds) {
    snprintf(rrhk.status, sizeof rrhk.status, "%s", text);
    rrhk.status_until = SDL_GetTicks64() + milliseconds;
}

/* Multiplayer (hostkit_session.h): included here so that no machine's build list changes. */
#include "rrhk_session.inc"
