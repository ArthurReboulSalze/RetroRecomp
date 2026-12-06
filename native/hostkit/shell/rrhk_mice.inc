/* Two mice, one gun each (28 November 2026), included by rrhk_pointer.c: in a game that reads two guns (pointer_players 2), each
 * mouse the platform tells apart aims its own gun. SDL 2.32 merges every mouse into one, so the mice are read from the platform:
 * Windows Raw Input through SDL's Windows message hook (SDL itself reads raw mice only in relative mode, which a gun game never
 * turns on), X11 XInput2 raw events, which SDL already selects on the root window and hands out as SDL_SYSWMEVENT (XWayland
 * has one virtual pointer and native Wayland none per device: one mouse there). Study: .build/next-version/two-mice.md.
 *
 * The rules: the first mouse to click takes gun 1, the next one gun 2; until a second mouse has a gun, gun 1 keeps the system
 * mouse's absolute aim exactly as with one mouse. With two, each crosshair moves by its own mouse's motion (one count, one
 * window pixel), the system cursor is hidden and kept in the window. A device that reports where it points (a real light gun as an
 * absolute mouse, 2 December 2026) aims there, with two of them or beside an ordinary mouse: before, its positions were turned into
 * motions (Windows, with a drift) or read as motions (X11). A mouse unplugged frees its gun (the pad's stick still
 * aims it). The names of the two mice are kept in the base file ([Mice] gun1, gun2: this PC's devices, D36 base-only), and a
 * remembered mouse takes its gun again at its first event. Every platform layer calls rrhk_mice_event / rrhk_mice_removed,
 * and so does the self-test. */

#define MICE_MAX 8
#define MICE_GUNS 2                  /* a third gun is its player's pad alone */
#define MICE_NAME 160

typedef struct {
    uintptr_t id;                    /* the platform's device (HANDLE, XI source id); 0: a free slot */
    char name[MICE_NAME];            /* its identity: Raw Input device name, XI device name; "" unknown */
    int dx, dy;                      /* motion since the last sample, window pixels */
    double rest_x, rest_y;           /* the fraction of a pixel not given yet (XInput2's raw values are fractional) */
    unsigned buttons;                /* 1 left, 2 right, 4 middle, 8 side (back) */
    int gun;                         /* the gun it aims, -1 none */
    bool absolute, moved;            /* it reports positions: the last one, on the desktop, and whether it changed since the last sample */
    double x, y;
    double raw[2];                   /* a device that says positions without their limits (X11): its last ones, whose difference is a motion */
    bool raw_known[2];
} Mouse;

static Mouse mice[MICE_MAX];
static char remembered[MICE_GUNS][MICE_NAME];
static bool mice_loaded, mice_platform;

static int mice_guns(void) { return guns() >= 2 ? 2 : 0; }

static Mouse *mouse_of_gun(int gun) {
    for (int i = 0; i < MICE_MAX; ++i) if (mice[i].id && mice[i].gun == gun) return &mice[i];
    return NULL;
}

/* Two mice aim the two guns: per-device aiming replaces the system mouse. */
static bool two_mice(void) { return mice_guns() && mouse_of_gun(0) && mouse_of_gun(1); }

static void mice_load(void) {
    if (mice_loaded) return;
    mice_loaded = true;
    for (int g = 0; g < MICE_GUNS; ++g) {
        wchar_t key[8], wide[MICE_NAME];
        swprintf(key, 8, L"gun%d", g + 1);
        rr_ini_get(L"Mice", key, L"", wide, MICE_NAME, rrhk_base_read_file());     /* base-only (D36): this PC's mice */
        remembered[g][0] = 0;
        if (wide[0] && !rr_to_utf8(wide, remembered[g], MICE_NAME)) remembered[g][0] = 0;
    }
}

static void mice_save(void) {
    if (!rrhk_base_write_ready()) return;
    for (int g = 0; g < MICE_GUNS; ++g) {
        wchar_t key[8], wide[MICE_NAME];
        swprintf(key, 8, L"gun%d", g + 1);
        if (!rr_from_utf8(remembered[g], wide, MICE_NAME)) wide[0] = 0;
        rr_ini_set(L"Mice", key, wide, rrhk_base_file());
    }
}

static void take_gun(Mouse *mouse, int gun) {
    mouse->gun = gun;
    mouse->dx = mouse->dy = 0;
    mouse->rest_x = mouse->rest_y = 0;
    if (mouse->name[0] && strcmp(remembered[gun], mouse->name)) {
        snprintf(remembered[gun], MICE_NAME, "%s", mouse->name);
        for (int g = 0; g < MICE_GUNS; ++g) if (g != gun && !strcmp(remembered[g], mouse->name)) remembered[g][0] = 0;
        mice_save();
    }
    fprintf(stderr, "[host] gun %d: mouse %s\n", gun + 1, mouse->name[0] ? mouse->name : "(no name)");
}

/* The mouse of a report: known, or new in a free slot (NULL: no gun game, or no slot); a click may take a gun. */
static Mouse *reporting(uintptr_t device, const char *name, unsigned down) {
    if (!device || !mice_guns()) return NULL;
    mice_load();
    Mouse *mouse = NULL, *free_slot = NULL;
    for (int i = 0; i < MICE_MAX; ++i) {
        if (mice[i].id == device) mouse = &mice[i];
        else if (!mice[i].id && !free_slot) free_slot = &mice[i];
    }
    if (!mouse) {
        if (!free_slot) return NULL;
        mouse = free_slot;
        *mouse = (Mouse){.id = device, .gun = -1};
        snprintf(mouse->name, MICE_NAME, "%s", name ? name : "");
        /* a remembered mouse takes its gun at its first report; but a mouse never waits on a later gun while an earlier one has no mouse and
         * nobody's name (D49: a mouse is always a gun; Arthur's one mouse was remembered on gun 2 of Alien3 and aimed player 2) */
        for (int g = 0; g < mice_guns(); ++g)
            if (mouse->name[0] && !strcmp(remembered[g], mouse->name) && !mouse_of_gun(g)) {
                int gun = g;
                for (int earlier = 0; earlier < g; ++earlier) if (!mouse_of_gun(earlier) && !remembered[earlier][0]) { gun = earlier; break; }
                take_gun(mouse, gun);
                break;
            }
    }
    /* A device without a name (a virtual one: a remote desktop, a program that moves the cursor) takes no gun by its click (D49): it would put a
     * player's real mouse on another gun without the player seeing why. */
    if (mouse->gun < 0 && mouse->name[0] && (down & 1) && !rrhk.menu) {
        for (int g = 0; g < mice_guns(); ++g) if (!mouse_of_gun(g)) { take_gun(mouse, g); break; }
    }
    return mouse;
}

/* One report of one mouse: its motion (window pixels; a fraction is carried to the next report, G8 of the 28 Nov 2026 review:
 * a slow high-DPI mouse under libinput reports less than a pixel per event), the buttons pressed and released (1 left, 2 right,
 * 4 middle, 8 side). A gun that reports positions may give its buttons alone, without a motion: it stays where it points. */
void rrhk_mice_event(uintptr_t device, const char *name, double dx, double dy, unsigned down, unsigned up) {
    Mouse *mouse = reporting(device, name, down);
    if (!mouse) return;
    if (dx || dy) mouse->absolute = false;
    mouse->rest_x += dx; mouse->rest_y += dy;
    const int whole_x = (int)mouse->rest_x, whole_y = (int)mouse->rest_y;     /* toward zero: the rest keeps its sign */
    mouse->dx += whole_x; mouse->dy += whole_y;
    mouse->rest_x -= whole_x; mouse->rest_y -= whole_y;
    mouse->buttons = (mouse->buttons | down) & ~up;
}

void rrhk_mice_position(uintptr_t device, const char *name, double x, double y, unsigned down, unsigned up) {
    Mouse *mouse = reporting(device, name, down);
    if (!mouse) return;
    if (!mouse->absolute || mouse->x != x || mouse->y != y) mouse->moved = true;
    mouse->absolute = true; mouse->x = x; mouse->y = y;
    mouse->buttons = (mouse->buttons | down) & ~up;
}

void rrhk_mice_removed(uintptr_t device) {
    for (int i = 0; i < MICE_MAX; ++i) if (device && mice[i].id == device) {
        if (mice[i].gun >= 0) fprintf(stderr, "[host] gun %d: mouse unplugged\n", mice[i].gun + 1);
        mice[i] = (Mouse){.gun = -1};
    }
}

/* The F2 row: Enter swaps the two guns' mice, Delete forgets them (the next clicks assign again). */
static void mice_swap(void) {
    Mouse *a = mouse_of_gun(0), *b = mouse_of_gun(1);
    if (a) a->gun = 1;
    if (b) b->gun = 0;
    char keep[MICE_NAME];
    snprintf(keep, MICE_NAME, "%s", remembered[0]);
    snprintf(remembered[0], MICE_NAME, "%s", remembered[1]);
    snprintf(remembered[1], MICE_NAME, "%s", keep);
    mice_save();
}

static void mice_reset(void) {
    for (int i = 0; i < MICE_MAX; ++i) mice[i].gun = -1;
    remembered[0][0] = remembered[1][0] = 0;
    mice_save();
}

/* A short label of a mouse for the page: its name's model part. */
static void mouse_label(const Mouse *mouse, char *out, size_t size) {
    if (!mouse) { snprintf(out, size, "-"); return; }
    const char *name = mouse->name, *vid = strstr(name, "VID_");
    if (vid) snprintf(out, size, "%.17s", vid);          /* Windows: VID_046D&PID_C077 */
    else snprintf(out, size, "%.14s", name[0] ? name : "?");
}

/* What the mouse of a gun did since the last sample, taken: a copy with its motion, or its position when it reports positions. */
static bool mouse_taken(int gun, Mouse *taken) {
    Mouse *mouse = mouse_of_gun(gun);
    if (!mouse) return false;
    *taken = *mouse;
    mouse->dx = mouse->dy = 0;
    mouse->moved = false;
    return true;
}

/* What the platforms say of the buttons, in plain numbers so that the self-test reads every case on both systems. Raw Input's
 * usButtonFlags: RI_MOUSE_*_DOWN is 1, 4, 16 and 64 (left, right, middle, side) and each UP the bit after it. X11's button
 * numbers: 1 left, 2 middle, 3 right, 8 side (4 to 7 are the wheels). */
unsigned rrhk_mice_raw_buttons(unsigned flags, bool down) {
    if (!down) flags >>= 1;
    return (flags & 1u ? 1u : 0) | (flags & 4u ? 2u : 0) | (flags & 16u ? 4u : 0) | (flags & 64u ? MOUSE_SIDE : 0);
}
unsigned rrhk_mice_x11_button(int number) {
    return number == 1 ? 1u : number == 3 ? 2u : number == 2 ? 4u : number == 8 ? MOUSE_SIDE : 0;
}

/* A Windows report. Absolute positions are 0..65535 over the primary screen, or over the whole desktop with the second flag (RAWMOUSE's
 * documentation). */
void rrhk_mice_raw(uintptr_t device, const char *name, const RrhkRawMouse *report) {
    const unsigned down = rrhk_mice_raw_buttons(report->buttons, true), up = rrhk_mice_raw_buttons(report->buttons, false);
    if (report->flags & 1u) {
        const SDL_Rect *screen = report->flags & 2u ? &report->desktop : &report->primary;
        rrhk_mice_position(device, name, screen->x + report->x * (double)screen->w / 65535.0, screen->y + report->y * (double)screen->h / 65535.0, down, up);
    } else rrhk_mice_event(device, name, report->x, report->y, down, up);
}
/* An XInput2 raw motion: an axis in absolute mode is a position between its limits, which the server spreads over the whole desktop
 * (a device mapped to one screen by hand is not followed: raw values are from before that). An axis the event leaves out stays. */
void rrhk_mice_x11_motion(uintptr_t device, const char *name, const RrhkXiMotion *m) {
    if (!m->absolute) { rrhk_mice_event(device, name, m->has[0] ? m->value[0] : 0, m->has[1] ? m->value[1] : 0, 0, 0); return; }
    if (m->max[0] <= m->min[0] || m->max[1] <= m->min[1]) {      /* positions without limits: where they are on the desktop is not known, their motion is */
        Mouse *mouse = reporting(device, name, 0);
        double moved[2] = {0, 0};
        for (int a = 0; mouse && a < 2; ++a) if (m->has[a]) {
            if (mouse->raw_known[a]) moved[a] = m->value[a] - mouse->raw[a];
            mouse->raw[a] = m->value[a]; mouse->raw_known[a] = true;
        }
        rrhk_mice_event(device, name, moved[0], moved[1], 0, 0);
        return;
    }
    double at[2] = {m->desktop.x + m->desktop.w / 2.0, m->desktop.y + m->desktop.h / 2.0};
    for (int i = 0; i < MICE_MAX; ++i) if (mice[i].id == device && mice[i].absolute) { at[0] = mice[i].x; at[1] = mice[i].y; }
    for (int a = 0; a < 2; ++a) if (m->has[a])
        at[a] = (a ? m->desktop.y : m->desktop.x) + (m->value[a] - m->min[a]) * (a ? m->desktop.h : m->desktop.w) / (m->max[a] - m->min[a]);
    rrhk_mice_position(device, name, at[0], at[1], 0, 0);
}

/* ---- the platforms ---- */
#if defined(_WIN32)
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>

static void SDLCALL raw_hook(void *userdata, void *window, unsigned int message, Uint64 wparam, Sint64 lparam) {
    (void)userdata; (void)window;
    if (message == WM_INPUT_DEVICE_CHANGE) {
        if (wparam == GIDC_REMOVAL) rrhk_mice_removed((uintptr_t)lparam);
        return;
    }
    if (message != WM_INPUT) return;
    RAWINPUT input;
    UINT size = sizeof input;
    if (GetRawInputData((HRAWINPUT)(intptr_t)lparam, RID_INPUT, &input, &size, sizeof(RAWINPUTHEADER)) == (UINT)-1 ||
        input.header.dwType != RIM_TYPEMOUSE || !input.header.hDevice) return;
    const RAWMOUSE *m = &input.data.mouse;
    RrhkRawMouse report = {.flags = m->usFlags, .buttons = m->usButtonFlags, .x = m->lLastX, .y = m->lLastY};
    if (report.flags & 1u) {         /* a position: over which screen; an ordinary mouse asks nothing */
        report.primary = (SDL_Rect){0, 0, GetSystemMetrics(SM_CXSCREEN), GetSystemMetrics(SM_CYSCREEN)};
        report.desktop = (SDL_Rect){GetSystemMetrics(SM_XVIRTUALSCREEN), GetSystemMetrics(SM_YVIRTUALSCREEN), GetSystemMetrics(SM_CXVIRTUALSCREEN), GetSystemMetrics(SM_CYVIRTUALSCREEN)};
    }
    char name[MICE_NAME] = "";
    bool known = false;
    for (int i = 0; i < MICE_MAX; ++i) if (mice[i].id == (uintptr_t)input.header.hDevice) known = true;
    if (!known) {
        wchar_t wide[MICE_NAME];
        UINT chars = MICE_NAME;
        if (GetRawInputDeviceInfoW(input.header.hDevice, RIDI_DEVICENAME, wide, &chars) != (UINT)-1 &&
            !WideCharToMultiByte(CP_UTF8, 0, wide, -1, name, MICE_NAME, NULL, NULL)) name[0] = 0;
    }
    rrhk_mice_raw((uintptr_t)input.header.hDevice, name, &report);
}

/* Raw mice for the game window (no RIDEV_NOLEGACY: SDL keeps its own mouse messages). Again after each focus gain. */
static void mice_platform_start(SDL_Window *window) {
    SDL_SysWMinfo info;
    SDL_VERSION(&info.version);
    if (!window || !SDL_GetWindowWMInfo(window, &info) || info.subsystem != SDL_SYSWM_WINDOWS) return;
    RAWINPUTDEVICE device = {0x01, 0x02, RIDEV_DEVNOTIFY, info.info.win.window};
    if (!RegisterRawInputDevices(&device, 1, sizeof device)) {
        if (!mice_platform) fprintf(stderr, "[host] two mice: Raw Input refused (%lu): one mouse\n", (unsigned long)GetLastError());
        return;
    }
    if (!mice_platform) {
        SDL_SetWindowsMessageHook(raw_hook, NULL);
        fprintf(stderr, "[host] two mice: Raw Input on\n");
    }
    mice_platform = true;
}

#elif defined(SDL_VIDEO_DRIVER_X11) && defined(SDL_VIDEO_DRIVER_X11_XINPUT2)
#include <dlfcn.h>
#include <X11/Xlib.h>
#include <X11/extensions/XInput2.h>

static int xi_opcode = -1;
static Display *xi_display;
static XIDeviceInfo *(*xi_query)(Display *, int, int *);
static void (*xi_free)(XIDeviceInfo *);

static void xi_name(int device, char *out, size_t size) {
    int count = 0;
    out[0] = 0;
    XIDeviceInfo *info = xi_query ? xi_query(xi_display, device, &count) : NULL;
    if (info && count > 0 && info[0].name) snprintf(out, size, "%s", info[0].name);
    if (info && xi_free) xi_free(info);
}

/* Whether a device's first two axes are positions, and their limits; asked once per device. */
static const RrhkXiMotion *xi_axes(int device) {
    static struct { int id; RrhkXiMotion axes; } known[MICE_MAX];
    static int next;
    for (int i = 0; i < MICE_MAX; ++i) if (known[i].id == device && device) return &known[i].axes;
    const int slot = next++ % MICE_MAX;
    int count = 0;
    memset(&known[slot], 0, sizeof known[slot]);
    known[slot].id = device;
    XIDeviceInfo *info = xi_query ? xi_query(xi_display, device, &count) : NULL;
    int absolute = 0;
    for (int c = 0; info && count > 0 && c < info[0].num_classes; ++c) {
        const XIValuatorClassInfo *v = (const XIValuatorClassInfo *)info[0].classes[c];
        if (v->type != XIValuatorClass || v->number < 0 || v->number > 1) continue;
        if (v->mode == XIModeAbsolute) ++absolute;
        known[slot].axes.min[v->number] = v->min; known[slot].axes.max[v->number] = v->max;
    }
    known[slot].axes.absolute = absolute == 2;
    if (info && xi_free) xi_free(info);
    return &known[slot].axes;
}

/* Called by SDL while the X event's data is valid (SDL_x11events.c, X11_HandleGenericEvent). */
static int SDLCALL xi_watch(void *userdata, SDL_Event *event) {
    (void)userdata;
    if (event->type != SDL_SYSWMEVENT || event->syswm.msg->subsystem != SDL_SYSWM_X11) return 0;
    XGenericEventCookie *cookie = &event->syswm.msg->msg.x11.event.xcookie;
    if (cookie->type != GenericEvent || cookie->extension != xi_opcode || !cookie->data) return 0;
    SDL_Window *window = rrhk_window();
    if (!window || SDL_GetKeyboardFocus() != window) return 0;     /* raw events are global: only while the game has focus */
    const XIRawEvent *raw = cookie->data;
    char name[MICE_NAME] = "";
    bool known = false;
    for (int i = 0; i < MICE_MAX; ++i) if (mice[i].id == (uintptr_t)raw->sourceid) known = true;
    if (!known) xi_name(raw->sourceid, name, sizeof name);
    if (cookie->evtype == XI_RawMotion) {
        RrhkXiMotion motion = *xi_axes(raw->sourceid);
        const double *values = raw->raw_values;      /* one value per valuator set in the mask, in order */
        for (int axis = 0; axis < 2 && axis < raw->valuators.mask_len * 8; ++axis)
            if (XIMaskIsSet(raw->valuators.mask, axis)) { motion.value[axis] = *values++; motion.has[axis] = true; }
        for (int i = 0; motion.absolute && i < SDL_GetNumVideoDisplays(); ++i) {
            SDL_Rect screen;
            if (SDL_GetDisplayBounds(i, &screen) == 0) { if (motion.desktop.w) SDL_UnionRect(&motion.desktop, &screen, &motion.desktop); else motion.desktop = screen; }
        }
        rrhk_mice_x11_motion((uintptr_t)raw->sourceid, name, &motion);     /* fractions of a motion carried per mouse */
    } else if (cookie->evtype == XI_RawButtonPress || cookie->evtype == XI_RawButtonRelease) {
        const unsigned bit = rrhk_mice_x11_button(raw->detail);
        if (bit) rrhk_mice_event((uintptr_t)raw->sourceid, name, 0, 0, cookie->evtype == XI_RawButtonPress ? bit : 0,
                                 cookie->evtype == XI_RawButtonRelease ? bit : 0);
    }
    return 0;
}

static void mice_platform_start(SDL_Window *window) {
    if (mice_platform) return;
    SDL_SysWMinfo info;
    SDL_VERSION(&info.version);
    if (!window || !SDL_GetWindowWMInfo(window, &info) || info.subsystem != SDL_SYSWM_X11) return;
    void *x11 = dlopen("libX11.so.6", RTLD_NOW | RTLD_NOLOAD);
    void *xi = dlopen("libXi.so.6", RTLD_NOW);
    Bool (*query)(Display *, const char *, int *, int *, int *) = x11 ? (Bool (*)(Display *, const char *, int *, int *, int *))dlsym(x11, "XQueryExtension") : NULL;
    int event, error;
    xi_display = info.info.x11.display;
    if (!query || !query(xi_display, "XInputExtension", &xi_opcode, &event, &error)) {
        fprintf(stderr, "[host] two mice: no XInput2: one mouse\n");
        return;
    }
    if (xi) {
        xi_query = (XIDeviceInfo *(*)(Display *, int, int *))dlsym(xi, "XIQueryDevice");
        xi_free = (void (*)(XIDeviceInfo *))dlsym(xi, "XIFreeDeviceInfo");
    }
    SDL_EventState(SDL_SYSWMEVENT, SDL_ENABLE);
    SDL_AddEventWatch(xi_watch, NULL);
    mice_platform = true;
    fprintf(stderr, "[host] two mice: XInput2 raw events on (XWayland gives one mouse)\n");
}

#else
static void mice_platform_start(SDL_Window *window) { (void)window; }
#endif
