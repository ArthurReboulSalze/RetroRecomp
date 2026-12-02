/* Two mice, one gun each (28 November 2026), included by rrhk_pointer.c: in a game that reads two guns (pointer_players 2), each
 * mouse the platform tells apart aims its own gun. SDL 2.32 merges every mouse into one, so the mice are read from the platform:
 * Windows Raw Input through SDL's Windows message hook (SDL itself reads raw mice only in relative mode, which a gun game never
 * turns on), X11 XInput2 raw events, which SDL already selects on the root window and hands out as SDL_SYSWMEVENT (XWayland
 * has one virtual pointer and native Wayland none per device: one mouse there). Study: .build/next-version/two-mice.md.
 *
 * The rules: the first mouse to click takes gun 1, the next one gun 2; until a second mouse has a gun, gun 1 keeps the system
 * mouse's absolute aim exactly as with one mouse. With two, each crosshair moves by its own mouse's motion (one count, one
 * window pixel), the system cursor is hidden and kept in the window. A mouse unplugged frees its gun (the pad's stick still
 * aims it). The names of the two mice are kept in the base file ([Mice] gun1, gun2: this PC's devices, D36 base-only), and a
 * remembered mouse takes its gun again at its first event. Every platform layer calls rrhk_mice_event / rrhk_mice_removed,
 * and so does the self-test. */

#define MICE_MAX 8
#define MICE_NAME 160

typedef struct {
    uintptr_t id;                    /* the platform's device (HANDLE, XI source id); 0: a free slot */
    char name[MICE_NAME];            /* its identity: Raw Input device name, XI device name; "" unknown */
    int dx, dy;                      /* motion since the last sample, window pixels */
    double rest_x, rest_y;           /* the fraction of a pixel not given yet (XInput2's raw values are fractional) */
    unsigned buttons;                /* 1 left, 2 right, 4 middle, 8 side (back) */
    int gun;                         /* the gun it aims, -1 none */
} Mouse;

static Mouse mice[MICE_MAX];
static char remembered[RRHK_GUNS][MICE_NAME];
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
    for (int g = 0; g < RRHK_GUNS; ++g) {
        wchar_t key[8], wide[MICE_NAME];
        swprintf(key, 8, L"gun%d", g + 1);
        rr_ini_get(L"Mice", key, L"", wide, MICE_NAME, rrhk_base_read_file());     /* base-only (D36): this PC's mice */
        remembered[g][0] = 0;
        if (wide[0] && !rr_to_utf8(wide, remembered[g], MICE_NAME)) remembered[g][0] = 0;
    }
}

static void mice_save(void) {
    if (!rrhk_base_write_ready()) return;
    for (int g = 0; g < RRHK_GUNS; ++g) {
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
        for (int g = 0; g < RRHK_GUNS; ++g) if (g != gun && !strcmp(remembered[g], mouse->name)) remembered[g][0] = 0;
        mice_save();
    }
    fprintf(stderr, "[host] gun %d: mouse %s\n", gun + 1, mouse->name[0] ? mouse->name : "(no name)");
}

/* One report of one mouse: its motion (window pixels; a fraction is carried to the next report, G8 of the 28 Nov 2026 review:
 * a slow high-DPI mouse under libinput reports less than a pixel per event), the buttons pressed and released (1 left, 2 right,
 * 4 middle, 8 side). */
void rrhk_mice_event(uintptr_t device, const char *name, double dx, double dy, unsigned down, unsigned up) {
    if (!device || !mice_guns()) return;
    mice_load();
    Mouse *mouse = NULL, *free_slot = NULL;
    for (int i = 0; i < MICE_MAX; ++i) {
        if (mice[i].id == device) mouse = &mice[i];
        else if (!mice[i].id && !free_slot) free_slot = &mice[i];
    }
    if (!mouse) {
        if (!free_slot) return;
        mouse = free_slot;
        *mouse = (Mouse){.id = device, .gun = -1};
        snprintf(mouse->name, MICE_NAME, "%s", name ? name : "");
        /* a remembered mouse takes its gun at its first report */
        for (int g = 0; g < mice_guns(); ++g)
            if (mouse->name[0] && !strcmp(remembered[g], mouse->name) && !mouse_of_gun(g)) { take_gun(mouse, g); break; }
    }
    if (mouse->gun < 0 && (down & 1) && !rrhk.menu) {
        for (int g = 0; g < mice_guns(); ++g) if (!mouse_of_gun(g)) { take_gun(mouse, g); break; }
    }
    mouse->rest_x += dx; mouse->rest_y += dy;
    const int whole_x = (int)mouse->rest_x, whole_y = (int)mouse->rest_y;     /* toward zero: the rest keeps its sign */
    mouse->dx += whole_x; mouse->dy += whole_y;
    mouse->rest_x -= whole_x; mouse->rest_y -= whole_y;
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

/* The motion of the mouse of a gun since the last sample, taken. */
static bool mouse_motion(int gun, int *dx, int *dy, unsigned *buttons) {
    Mouse *mouse = mouse_of_gun(gun);
    if (!mouse) return false;
    *dx = mouse->dx; *dy = mouse->dy; *buttons = mouse->buttons;
    mouse->dx = mouse->dy = 0;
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
    static struct { HANDLE device; LONG x, y; } absolute[MICE_MAX];
    int dx = m->lLastX, dy = m->lLastY;
    if (m->usFlags & MOUSE_MOVE_ABSOLUTE) {      /* a tablet or Remote Desktop: the difference of two reports, 0..65535 */
        int at = -1;
        for (int i = 0; i < MICE_MAX; ++i) if (absolute[i].device == input.header.hDevice) at = i;
        if (at < 0) for (int i = 0; i < MICE_MAX && at < 0; ++i) if (!absolute[i].device) { at = i; absolute[i].device = input.header.hDevice; absolute[i].x = m->lLastX; absolute[i].y = m->lLastY; }
        if (at < 0) return;
        dx = (int)((int64_t)(m->lLastX - absolute[at].x) * GetSystemMetrics(SM_CXVIRTUALSCREEN) / 65536);
        dy = (int)((int64_t)(m->lLastY - absolute[at].y) * GetSystemMetrics(SM_CYVIRTUALSCREEN) / 65536);
        absolute[at].x = m->lLastX; absolute[at].y = m->lLastY;
    }
    const unsigned down = rrhk_mice_raw_buttons(m->usButtonFlags, true), up = rrhk_mice_raw_buttons(m->usButtonFlags, false);
    char name[MICE_NAME] = "";
    bool known = false;
    for (int i = 0; i < MICE_MAX; ++i) if (mice[i].id == (uintptr_t)input.header.hDevice) known = true;
    if (!known) {
        wchar_t wide[MICE_NAME];
        UINT chars = MICE_NAME;
        if (GetRawInputDeviceInfoW(input.header.hDevice, RIDI_DEVICENAME, wide, &chars) != (UINT)-1 &&
            !WideCharToMultiByte(CP_UTF8, 0, wide, -1, name, MICE_NAME, NULL, NULL)) name[0] = 0;
    }
    rrhk_mice_event((uintptr_t)input.header.hDevice, name, dx, dy, down, up);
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
        double value[2] = {0, 0};
        const double *values = raw->raw_values;      /* one value per valuator set in the mask, in order */
        for (int axis = 0; axis < 2 && axis < raw->valuators.mask_len * 8; ++axis)
            if (XIMaskIsSet(raw->valuators.mask, axis)) value[axis] = *values++;
        rrhk_mice_event((uintptr_t)raw->sourceid, name, value[0], value[1], 0, 0);   /* fractions carried per mouse */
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
