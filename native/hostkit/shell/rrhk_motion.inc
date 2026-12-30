/* A pad's gyro and touchpad as a gun's aim or a game's mouse (D47, 3 December 2026), included by rrhk_pointer.c. One path for every
 * machine: a gun's crosshair (pad_aim adds them to the stick's movement: the gyro for the fine aim, the stick for the long way) and
 * the mouse of a game that has one (RrhkMachine.session_mouse: the Amiga, the Atari ST, the X68000, the CD-i, the CPS-2 dial
 * boards), which adds rrhk_motion_mouse's counts to its own. Both become this PC's aim or mouse counts before a match's LOCAL, so
 * every seat gets the same values and the session carries nothing new.
 *
 * The gyro: SDL's sensor events (radians a second, on the pad's own microsecond clock where it gives one) integrated between two
 * reads; turning the pad left and right (its yaw) or tilting it to a side (its roll) moves x, tilting it up and down (its pitch) moves y. The average while the pad
 * has been still for half a second is taken off the next readings: every gyro drifts a little. A gun's recentre button puts its
 * crosshair back in the middle. Turned on the first time its row is on, the game has a gun this pad aims or a mouse, the window has
 * the focus and no menu or pause is up; then on until its row is off or nothing of the game reads it (SDL turns it off when the pad is
 * closed, at the end). A menu, a pause or another window in front only leaves its readings unused: turning it on again makes SDL ask the
 * pad for its calibration and wait for the answer, on the thread of the game, over Bluetooth too (28 December 2026).
 * The touchpad (DualShock 4, DualSense): a finger's movement moves the pointer, as a laptop's does; a finger put down moves nothing.
 * Pressing the pad clicks: with one finger the left button (a gun's trigger), with two the right one (a gun's second button). A
 * touchpad button bound to one of the game's controls stays that control.
 * Over Bluetooth a DualShock 4 or a DualSense shows neither until it is in its full mode, which SDL leaves to a hint: set only once
 * the player turned a row on (full_mode), reset when both rows are off. SDL cannot put a pad back: it stays in its full mode, and
 * lost to the programs that read it through DirectInput, until it reconnects; the page says so. docs/HOST_KIT.md D47. */

#define MOTION_REST_BOUND 0.035      /* rad/s on every axis: the pad is still (2 degrees a second) */
#define MOTION_REST_SPREAD 0.02      /* rad/s between the lowest and the highest reading of an axis while it is still */
#define MOTION_REST_US 500000        /* still for half a second: the average becomes the rest */
#define MOTION_GAP_US 100000         /* a pause in the readings longer than this is not integrated */
#define MOTION_DEFAULT_US 4000       /* a reading without the pad's clock: SDL's DualShock 4 rate (250 Hz) */
#define MOTION_USED_RAD 0.002        /* turned this much since the last read: the gyro was used (not its noise) */
#define GYRO_HEIGHT_RAD 0.262        /* speed 5: 15 degrees cross the shown picture's height, and as many screen pixels a degree across
                                      * (20 degrees the width of a 4:3 picture, as before 7 December 2026) */
#define GYRO_COUNTS_RAD 573.0        /* speed 5: 10 mouse counts a degree */
#define TOUCH_HEIGHTS (5.0 / 3.0)    /* speed 5: a swipe across the touchpad moves 5/3 of the shown picture's height: four fifths of it
                                      * cross a 4:3 picture's width (Arthur, 7 December 2026, Shooting Gallery: half the width a swipe, as
                                      * before, made him swipe twice) */
#define TOUCH_COUNTS 320.0           /* speed 5: a swipe across is 320 mouse counts */
#define TOUCH_ASPECT 0.45            /* a DualShock 4's touchpad: its height over its width (SDL gives both from 0 to 1) */

static bool sdl_has_gyro(SDL_GameController *pad) { return SDL_GameControllerHasSensor(pad, SDL_SENSOR_GYRO) == SDL_TRUE; }
static bool sdl_has_touchpad(SDL_GameController *pad) { return SDL_GameControllerGetNumTouchpads(pad) > 0; }
/* A Sony pad that shows no gyro and no touchpad: SDL keeps it in Bluetooth's simple mode until the hint. */
static bool sdl_simple_mode(SDL_GameController *pad) {
    const SDL_GameControllerType type = SDL_GameControllerGetType(pad);
    return (type == SDL_CONTROLLER_TYPE_PS4 || type == SDL_CONTROLLER_TYPE_PS5) && !sdl_has_gyro(pad) && !sdl_has_touchpad(pad);
}
static int sdl_gyro_enable(SDL_GameController *pad, bool on) {
    return SDL_GameControllerSetSensorEnabled(pad, SDL_SENSOR_GYRO, on ? SDL_TRUE : SDL_FALSE);
}
static bool sdl_gyro_on(SDL_GameController *pad) { return SDL_GameControllerIsSensorEnabled(pad, SDL_SENSOR_GYRO) == SDL_TRUE; }
static bool sdl_pressed(SDL_GameController *pad) { return SDL_GameControllerGetButton(pad, SDL_CONTROLLER_BUTTON_TOUCHPAD) != 0; }
static bool sdl_focused(void) { SDL_Window *window = rrhk_window(); return window && (SDL_GetWindowFlags(window) & SDL_WINDOW_INPUT_FOCUS); }
RrhkMotionDevice rrhk_motion_device = {sdl_has_gyro, sdl_has_touchpad, sdl_simple_mode, sdl_gyro_enable, sdl_gyro_on, sdl_pressed, sdl_focused};

typedef struct {
    bool known;                      /* the slot has looked at its player's pad once */
    SDL_JoystickID id;               /* the pad this slot follows, -1 none */
    bool active;                     /* a gun or the game's mouse reads it now (rrhk_motion_sync) */
    bool sensor, refused;            /* its gyro turned on by the kit; SDL refused to (not asked again until it is not wanted) */
    Uint64 last_us;                  /* the last gyro reading on the pad's clock, 0 none yet */
    double yaw, pitch, roll;         /* radians turned since the last read, the rest taken off */
    double bias[3];                  /* the rest */
    bool calibrated;
    double rest_sum[3], rest_low[3], rest_high[3];
    Uint64 rest_us;                  /* how long it has been still */
    int rest_count;
    bool down[2];                    /* the two fingers a touchpad reports */
    float fx[2], fy[2];
    double touch_x, touch_y;         /* their movement since the last frame, in widths of the touchpad */
    double touch_prev_x, touch_prev_y;   /* the frame before's (the two frames' average is given: see rrhk_motion_sync) */
    double touch_ready_x, touch_ready_y; /* given, not read yet */
    int click;                       /* the click going on: 0 none, 1 with one finger, 2 with two */
    double rest_x, rest_y;           /* mouse counts not given yet */
    bool recentre_held;
} Motion;
static Motion motion[RRHK_MAX_PLAYERS];
static bool motion_hint;

static int motion_player(SDL_JoystickID which) {
    for (int p = 0; p < RRHK_MAX_PLAYERS; ++p)
        if (rrhk.pads[p] && SDL_JoystickInstanceID(SDL_GameControllerGetJoystick(rrhk.pads[p])) == which) return p;
    return -1;
}
static bool button_down(SDL_GameController *pad, int button) {
    return pad && button >= 0 && button < SDL_CONTROLLER_BUTTON_MAX && SDL_GameControllerGetButton(pad, (SDL_GameControllerButton)button);
}

/* Whose pad a gun or the game's mouse reads: a gun's pad while the pad aims, player 1's pad in a game with a mouse. */
static bool motion_reader(int p) {
    const RrhkMachine *m = rrhk.machine;
    if (!m || p < 0 || p >= RRHK_MAX_PLAYERS || !rrhk.pads[p]) return false;
    if (rrhk_gun_plugged()) return rrhk_gun_pad(p);
    return m->session_mouse && !m->pointer && p == 0;
}
/* What the pads of this page have: a gyro, a touchpad, a Sony pad still in Bluetooth's simple mode (it will have both once in its full
 * mode). A gun's page looks at its guns' pads, a mouse game's at player 1's. */
static void motion_pads(bool gun, bool *gyro, bool *touchpad, bool *simple) {
    *gyro = *touchpad = *simple = false;
    const int count = gun ? guns() : 1;
    for (int p = 0; p < count && p < RRHK_MAX_PLAYERS; ++p) {
        SDL_GameController *pad = rrhk.pads[p];
        if (!pad) continue;
        const bool waiting = rrhk_motion_device.simple_mode(pad);
        *gyro = *gyro || waiting || rrhk_motion_device.has_gyro(pad);
        *touchpad = *touchpad || waiting || rrhk_motion_device.has_touchpad(pad);
        *simple = *simple || waiting;
    }
}

/* ---- the readings ---- */
static void gyro_reading(int p, Motion *s, const float *w, Uint64 us) {
    double seconds = MOTION_DEFAULT_US / 1e6;
    if (us && s->last_us && us > s->last_us) seconds = us - s->last_us > MOTION_GAP_US ? 0 : (double)(us - s->last_us) / 1e6;
    if (us) s->last_us = us;
    /* the rest: still on every axis, and steadily so, for half a second */
    bool still = true;
    for (int a = 0; a < 3; ++a) if (SDL_fabs(w[a]) > MOTION_REST_BOUND) still = false;
    if (still && s->rest_count) for (int a = 0; a < 3; ++a)
        if (SDL_max(s->rest_high[a], w[a]) - SDL_min(s->rest_low[a], w[a]) > MOTION_REST_SPREAD) still = false;
    if (!still) s->rest_count = 0;
    else {
        if (!s->rest_count) { s->rest_us = 0; for (int a = 0; a < 3; ++a) { s->rest_sum[a] = 0; s->rest_low[a] = s->rest_high[a] = w[a]; } }
        for (int a = 0; a < 3; ++a) { s->rest_sum[a] += w[a]; s->rest_low[a] = SDL_min(s->rest_low[a], w[a]); s->rest_high[a] = SDL_max(s->rest_high[a], w[a]); }
        ++s->rest_count;
        s->rest_us += (Uint64)(seconds > 0 ? seconds * 1e6 : MOTION_DEFAULT_US);
        if (s->rest_us >= MOTION_REST_US) {
            for (int a = 0; a < 3; ++a) s->bias[a] = s->rest_sum[a] / s->rest_count;
            if (!s->calibrated) fprintf(stderr, "[host] pad %d: gyro calibrated\n", p + 1);
            s->calibrated = true;
            s->rest_count = 0;
        }
    }
    if (!s->active || !s->sensor) return;
    s->pitch += (w[0] - s->bias[0]) * seconds;
    s->yaw += (w[1] - s->bias[1]) * seconds;
    s->roll += (w[2] - s->bias[2]) * seconds;
}

bool rrhk_motion_event(const SDL_Event *event) {
    if (event->type == SDL_CONTROLLERSENSORUPDATE) {
        const int p = motion_player(event->csensor.which);
        if (p < 0 || event->csensor.sensor != SDL_SENSOR_GYRO) return false;
        gyro_reading(p, &motion[p], event->csensor.data, event->csensor.timestamp_us);
        return true;
    }
    if (event->type != SDL_CONTROLLERTOUCHPADDOWN && event->type != SDL_CONTROLLERTOUCHPADMOTION && event->type != SDL_CONTROLLERTOUCHPADUP) return false;
    const int p = motion_player(event->ctouchpad.which), finger = event->ctouchpad.finger;
    if (p < 0 || event->ctouchpad.touchpad != 0 || finger < 0 || finger > 1) return false;
    Motion *s = &motion[p];
    const float x = event->ctouchpad.x, y = event->ctouchpad.y;
    if (event->type == SDL_CONTROLLERTOUCHPADUP) { s->down[finger] = false; return true; }
    /* only the first finger on the pad moves the pointer; one put down moves nothing */
    if (event->type == SDL_CONTROLLERTOUCHPADMOTION && s->down[finger] && s->active && (finger == 0 || !s->down[0])) {
        s->touch_x += x - s->fx[finger];
        s->touch_y += (y - s->fy[finger]) * TOUCH_ASPECT;
    }
    s->down[finger] = true; s->fx[finger] = x; s->fy[finger] = y;
    return true;
}

/* ---- once a frame: which pads are read, their gyros on or off, the Bluetooth hint ---- */
void rrhk_motion_sync(void) {
    if (!rrhk.machine) return;
    /* D61: the pad light asks for the same mode (a DualShock 4 on Bluetooth takes a colour only there) */
    const bool hint = (rrhk.full_mode && (rrhk.gyro > 0 || rrhk.touchpad > 0)) || rrhk_pad_light_full();
    if (hint != motion_hint) {
        motion_hint = hint;
        if (hint) {
            SDL_SetHint(SDL_HINT_JOYSTICK_HIDAPI_PS4_RUMBLE, "1");
            SDL_SetHint(SDL_HINT_JOYSTICK_HIDAPI_PS5_RUMBLE, "1");
        } else {
            SDL_ResetHint(SDL_HINT_JOYSTICK_HIDAPI_PS4_RUMBLE);
            SDL_ResetHint(SDL_HINT_JOYSTICK_HIDAPI_PS5_RUMBLE);
        }
        fprintf(stderr, "[host] Bluetooth full mode %s\n", hint ? "asked" : "no longer asked");
    }
    const bool live = rrhk_motion_device.focused() && !rrhk.menu && !rrhk.paused;
    for (int p = 0; p < RRHK_MAX_PLAYERS; ++p) {
        Motion *s = &motion[p];
        SDL_GameController *pad = rrhk.pads[p];
        const SDL_JoystickID id = pad ? SDL_JoystickInstanceID(SDL_GameControllerGetJoystick(pad)) : -1;
        if (!s->known || id != s->id) {          /* another pad, or none: everything starts again, its gyro calibrates again */
            /* given to another player from the menu, a pad may still have its gyro on: to turn off with the row, or to use without asking it again */
            *s = (Motion){.known = true, .id = id, .sensor = pad && rrhk_motion_device.gyro_on(pad)};
            if (pad) fprintf(stderr, "[host] pad %d: gyro %s, touchpad %s\n", p + 1, rrhk_motion_device.has_gyro(pad) ? "yes" : "no",
                             rrhk_motion_device.has_touchpad(pad) ? "yes" : "no");
        }
        /* the same number, closed and opened again (rrhk_pad_next): SDL has turned its gyro off */
        if (pad && s->sensor && !rrhk_motion_device.gyro_on(pad)) s->sensor = false;
        const bool reader = motion_reader(p);
        s->active = live && reader;
        /* once on, it stays on at a menu: see the head of this file */
        const bool gyro = pad && reader && (s->active || s->sensor) && rrhk.gyro > 0 && rrhk_motion_device.has_gyro(pad);
        if (!gyro) s->refused = false;
        if (pad && gyro != s->sensor && !s->refused) {
            if (rrhk_motion_device.gyro_enable(pad, gyro) == 0 || !gyro) {
                s->sensor = gyro; s->last_us = 0; s->rest_count = 0;
                fprintf(stderr, "[host] pad %d: gyro %s\n", p + 1, gyro ? "on" : "off");
            } else {
                s->refused = true;
                fprintf(stderr, "[host] pad %d: gyro refused (%s)\n", p + 1, SDL_GetError());
            }
        }
        if (!s->active) { s->yaw = s->pitch = s->roll = s->touch_x = s->touch_y = 0; s->rest_x = s->rest_y = 0; }
        /* The touchpad scans at its own rate, not the frames': one frame gets two of its readings, the next none, and the crosshair
         * moved by jerks (Arthur, 7 December 2026). Each frame gives the average of this frame's movement and the last one's: the same
         * distance in all, half a frame later (about 8 ms at 60 frames a second), evenly. The gyro, read 250 times a second, is not. */
        s->touch_ready_x += (s->touch_x + s->touch_prev_x) / 2; s->touch_ready_y += (s->touch_y + s->touch_prev_y) / 2;
        s->touch_prev_x = s->touch_x; s->touch_prev_y = s->touch_y;
        s->touch_x = s->touch_y = 0;
        if (!s->active) s->touch_prev_x = s->touch_prev_y = s->touch_ready_x = s->touch_ready_y = 0;
    }
}

/* ---- what the readers take ---- */
/* The touchpad's click: 0 none, 1 the left button, 2 the right one; none when its button is one of the game's controls. */
static int motion_click(int p) {
    if (p < 0 || p >= RRHK_MAX_PLAYERS) return 0;
    Motion *s = &motion[p];
    SDL_GameController *pad = rrhk.pads[p];
    if (rrhk.touchpad <= 0 || !s->active || !pad || !rrhk_motion_device.pressed(pad)) { s->click = 0; return 0; }
    for (int a = 0; a < rrhk.machine->action_count; ++a) if (rrhk.buttons[p][a] == SDL_CONTROLLER_BUTTON_TOUCHPAD) return 0;
    if (!s->click) s->click = s->down[0] && s->down[1] ? 2 : 1;
    return s->click;
}
/* The gyro counts while its row is on, and while its button is held when it has one. */
static bool gyro_counts(int p) { return rrhk.gyro > 0 && (rrhk.gyro_hold < 0 || button_down(rrhk.pads[p], rrhk.gyro_hold)); }
/* Moved since the last read (the gyro more than its noise, a finger, a click): the pad was used. */
static bool motion_used(int p) {
    if (p < 0 || p >= RRHK_MAX_PLAYERS || !motion[p].active) return false;
    const Motion *s = &motion[p];
    return (gyro_counts(p) && (SDL_fabs(s->yaw + s->roll) > MOTION_USED_RAD || SDL_fabs(s->pitch) > MOTION_USED_RAD)) ||
           (rrhk.touchpad > 0 && (s->touch_ready_x || s->touch_ready_y || s->touch_x || s->touch_y)) || motion_click(p);
}
/* The movement since the last read, then forgotten: turned (radians, x to the right and y down on the screen) and slid (touchpad
 * widths), each by its row's speed (5 is 1). */
static void motion_take(int p, double *turn_x, double *turn_y, double *slide_x, double *slide_y) {
    *turn_x = *turn_y = *slide_x = *slide_y = 0;
    if (p < 0 || p >= RRHK_MAX_PLAYERS) return;
    Motion *s = &motion[p];
    if (s->active && gyro_counts(p)) {
        /* SDL: counter-clockwise around each axis seen from its positive end (y up, z toward the player): a turn to the left is a
         * positive yaw, a tilt to the left a positive roll. Across is both (Arthur, 7 December 2026: tilting the pad to a side moved the
         * crosshair hardly at all, the yaw alone being read) */
        *turn_x = -(s->yaw + s->roll) * rrhk.gyro / 5.0;
        *turn_y = (rrhk.gyro_invert ? s->pitch : -s->pitch) * rrhk.gyro / 5.0;
    }
    if (s->active && rrhk.touchpad > 0) { *slide_x = s->touch_ready_x * rrhk.touchpad / 5.0; *slide_y = s->touch_ready_y * rrhk.touchpad / 5.0; }
    s->yaw = s->pitch = s->roll = s->touch_ready_x = s->touch_ready_y = 0;
}
static void motion_drop(int p) { double a, b, c, d; motion_take(p, &a, &b, &c, &d); }
/* A gun's crosshair: the movement in the machine's pixels (a picture `width` by `height`), reckoned on the screen (Arthur, 7 December 2026:
 * « up-down is right, left-right too slow »). A degree, or a width of the touchpad, is so many pixels of the screen, the same across and
 * down: a share of the height the picture is shown at (`shown`, rrhk_game_rect), then turned into the machine's pixels on each axis by its
 * own scale. So a machine whose pixels are not square (the NES's 256 x 240 at 4:3), a 16:9 or 4:3 screen, a window, a stretched picture or
 * bars at its sides give the same movement on the screen for the same hand. Before, both axes were a share of the picture's width in the
 * machine's pixels: square on a Master System, a fifth slower down than across on the NES. */
void rrhk_motion_to_picture(double turn_x, double turn_y, double slide_x, double slide_y, int width, int height, const SDL_Rect *shown,
                            double *dx, double *dy) {
    const double screen_x = (turn_x / GYRO_HEIGHT_RAD + slide_x * TOUCH_HEIGHTS) * shown->h;
    const double screen_y = (turn_y / GYRO_HEIGHT_RAD + slide_y * TOUCH_HEIGHTS) * shown->h;
    *dx = shown->w > 0 ? screen_x * width / shown->w : 0;
    *dy = shown->h > 0 ? screen_y * height / shown->h : 0;
}
static void motion_aim(int p, int width, int height, const SDL_Rect *shown, double *dx, double *dy) {
    double turn_x, turn_y, slide_x, slide_y;
    motion_take(p, &turn_x, &turn_y, &slide_x, &slide_y);
    rrhk_motion_to_picture(turn_x, turn_y, slide_x, slide_y, width, height, shown, dx, dy);
}
/* The recentre button was pressed (once a press). */
static bool motion_recentre(int p) {
    if (p < 0 || p >= RRHK_MAX_PLAYERS) return false;
    const bool down = rrhk.gyro > 0 && motion[p].active && button_down(rrhk.pads[p], rrhk.gyro_recentre);
    const bool pressed = down && !motion[p].recentre_held;
    motion[p].recentre_held = down;
    return pressed;
}
/* A button the gyro or the touchpad takes from the pad of a gun (rrhk_gun_button). */
static bool motion_button(int button) {
    return button >= 0 && ((rrhk.gyro > 0 && (button == rrhk.gyro_hold || button == rrhk.gyro_recentre)) ||
                           (rrhk.touchpad > 0 && button == SDL_CONTROLLER_BUTTON_TOUCHPAD));
}

bool rrhk_motion_mouse(int player, int *dx, int *dy, unsigned *buttons) {
    *dx = *dy = 0; *buttons = 0;
    if (player < 0 || player >= RRHK_MAX_PLAYERS || !motion[player].active) return false;
    Motion *s = &motion[player];
    double turn_x, turn_y, slide_x, slide_y;
    motion_take(player, &turn_x, &turn_y, &slide_x, &slide_y);
    s->rest_x += turn_x * GYRO_COUNTS_RAD + slide_x * TOUCH_COUNTS;
    s->rest_y += turn_y * GYRO_COUNTS_RAD + slide_y * TOUCH_COUNTS;
    *dx = (int)s->rest_x; *dy = (int)s->rest_y;         /* toward zero: the rest keeps its sign */
    s->rest_x -= *dx; s->rest_y -= *dy;
    const int click = motion_click(player);
    *buttons = click == 1 ? 1u : click == 2 ? 2u : 0u;
    return *dx || *dy || *buttons;
}

/* ---- the stick as a pointer reads it (hostkit.h; first written for the CD-i, 3 December 2026) ---- */
static uint32_t stick_root(uint64_t n) {
    uint64_t r = 0;
    for (uint64_t bit = (uint64_t)1 << 32; bit; bit >>= 2) {
        if (n >= r + bit) { n -= r + bit; r = (r >> 1) + bit; } else r >>= 1;
    }
    return (uint32_t)r;
}
void rrhk_stick_travel(int x, int y, int *out_x, int *out_y) {
    const int64_t length = stick_root((uint64_t)((int64_t)x * x + (int64_t)y * y));
    *out_x = *out_y = 0;
    if (length <= RRHK_STICK_THRESHOLD) return;
    int64_t travel = (length - RRHK_STICK_THRESHOLD) * 32767 / (32767 - RRHK_STICK_THRESHOLD);
    if (travel > 32767) travel = 32767;
    *out_x = (int)(x * travel / length);
    *out_y = (int)(y * travel / length);
}

/* ---- the rows (the end of a gun's page, a mouse game's « Pointer » page), kept in the pointer section ---- */
enum { MOTION_GYRO, MOTION_HOLD, MOTION_INVERT, MOTION_RECENTRE, MOTION_TOUCHPAD, MOTION_ROWS };
static const int hold_choices[] = {-1, SDL_CONTROLLER_BUTTON_LEFTSHOULDER, SDL_CONTROLLER_BUTTON_RIGHTSHOULDER,
                                   SDL_CONTROLLER_BUTTON_LEFTSTICK, SDL_CONTROLLER_BUTTON_RIGHTSTICK};
static const int recentre_choices[] = {-1, SDL_CONTROLLER_BUTTON_RIGHTSTICK, SDL_CONTROLLER_BUTTON_LEFTSTICK,
                                       SDL_CONTROLLER_BUTTON_RIGHTSHOULDER, SDL_CONTROLLER_BUTTON_LEFTSHOULDER};
enum { MOTION_CHOICES = (int)(sizeof hold_choices / sizeof hold_choices[0]) };

/* The rows: the gyro's where a pad has one, its details once it is on, the recentre row on a gun's page, the touchpad's where a pad
 * has one. A Sony pad still in Bluetooth's simple mode shows both. */
static int motion_rows(bool gun, int kinds[MOTION_ROWS]) {
    bool gyro, touchpad, simple;
    motion_pads(gun, &gyro, &touchpad, &simple);
    int n = 0;
    if (gyro) {
        kinds[n++] = MOTION_GYRO;
        if (rrhk.gyro > 0) { kinds[n++] = MOTION_HOLD; kinds[n++] = MOTION_INVERT; if (gun) kinds[n++] = MOTION_RECENTRE; }
    }
    if (touchpad) kinds[n++] = MOTION_TOUCHPAD;
    return n;
}
/* The touchpad as the page shows it: Off on a Sony pad still in its simple mode until the player turns the row on. */
static int touchpad_shown(bool gun) {
    bool gyro, touchpad, simple;
    motion_pads(gun, &gyro, &touchpad, &simple);
    return simple && !rrhk.full_mode ? 0 : rrhk.touchpad;
}
static const char *motion_button_name(int button) {
    const char *name = button >= 0 ? rrhk_pad_binding_name(button) : NULL;
    return name ? rr_tr(name) : rr_tr("None");
}
static void motion_line(bool gun, int kind, char *line, size_t size) {
    char value[48];
    switch (kind) {
    case MOTION_GYRO:
        if (rrhk.gyro > 0) snprintf(value, sizeof value, "%d", rrhk.gyro); else snprintf(value, sizeof value, "%s", rr_tr("Off"));
        snprintf(line, size, rr_tr("Gyro sensitivity: %s"), value); break;
    case MOTION_HOLD:
        if (rrhk.gyro_hold < 0) snprintf(value, sizeof value, "%s", rr_tr("Always"));
        else snprintf(value, sizeof value, rr_tr("%s held"), motion_button_name(rrhk.gyro_hold));
        snprintf(line, size, rr_tr("Gyro while: %s"), value); break;
    case MOTION_INVERT: snprintf(line, size, rr_tr("Gyro vertical: %s"), rr_tr(rrhk.gyro_invert ? "Inverted" : "Not inverted")); break;
    case MOTION_RECENTRE: snprintf(line, size, rr_tr("Recentre: %s"), motion_button_name(rrhk.gyro_recentre)); break;
    default: {
        const int shown = touchpad_shown(gun);
        if (shown > 0) snprintf(value, sizeof value, "%d", shown); else snprintf(value, sizeof value, "%s", rr_tr("Off"));
        snprintf(line, size, rr_tr("Touchpad sensitivity: %s"), value); break;
    }
    }
}
/* The page's help line for a motion row. */
static const char *motion_hint_text(bool gun, int kind) {
    bool gyro, touchpad, simple;
    motion_pads(gun, &gyro, &touchpad, &simple);
    if ((kind == MOTION_GYRO || kind == MOTION_TOUCHPAD) && simple)
        return rrhk.full_mode ? rr_tr("DirectInput loses the pad until reconnect") : rr_tr("Bluetooth: turns on full mode");
    /* Arthur, 7 December 2026: « the numbers 1 to 9 mean nothing » next to a row named Gyro: what a higher one does */
    if (kind == MOTION_TOUCHPAD) return rr_tr("Higher: shorter swipe. 2 fingers: right");
    if (kind == MOTION_GYRO) return rr_tr("Higher: less tilt needed");
    return rr_tr("Set the pad down a second to calibrate it");
}

static void motion_keep(const wchar_t *key, int value) {
    wchar_t text[16];
    swprintf(text, 16, L"%d", value);
    if (rrhk_write_ready()) rr_ini_set(rrhk.pointer_section, key, text, rrhk.ini_file);
}
/* The next choice of a button row, one no gun button and no other motion row holds. */
static int motion_next(const int *choices, int current, int other, int direction) {
    int at = 0;
    for (int i = 0; i < MOTION_CHOICES; ++i) if (choices[i] == current) at = i;
    for (int step = 1; step <= MOTION_CHOICES; ++step) {
        const int value = choices[(at + direction * step + 2 * MOTION_CHOICES) % MOTION_CHOICES];
        bool taken = value >= 0 && value == other;
        for (int r = 0; r < RRHK_GUN_PAD_ROLES && rrhk_gun_plugged(); ++r) if (value >= 0 && role_button(0, r) == value) taken = true;
        if (!taken) return value;
    }
    return current;
}
/* full_mode follows the rows: on once the player turns one on while a Sony pad waits in its simple mode, off with both rows. */
static void motion_full_mode(bool gun, bool turned_on) {
    bool gyro, touchpad, simple;
    motion_pads(gun, &gyro, &touchpad, &simple);
    const int was = rrhk.full_mode;
    if (rrhk.gyro <= 0 && rrhk.touchpad <= 0) rrhk.full_mode = 0;
    else if (turned_on && simple) rrhk.full_mode = 1;
    if (rrhk.full_mode != was) motion_keep(L"full_mode", rrhk.full_mode);
}
static void motion_option(bool gun, int kind, int direction) {
    switch (kind) {
    case MOTION_GYRO: {
        const int was = rrhk.gyro;
        rrhk.gyro = (rrhk.gyro + direction + RRHK_GUN_SPEED_MAX + 1) % (RRHK_GUN_SPEED_MAX + 1);
        motion_keep(L"gyro", rrhk.gyro);
        /* a gun: the gyro needs the pad's aim; turned on from Off it turns it on at its usual speed, and gives Off back after */
        if (gun && was == 0 && rrhk.gyro > 0 && rrhk.pointer_speed == 0) {
            rrhk.gyro_speed_before = 0; rrhk.pointer_speed = 5;
            motion_keep(L"pad_speed", rrhk.pointer_speed); motion_keep(L"gyro_speed_before", 0);
        } else if (gun && rrhk.gyro == 0 && rrhk.gyro_speed_before >= 0) {
            rrhk.pointer_speed = rrhk.gyro_speed_before; rrhk.gyro_speed_before = -1;
            motion_keep(L"pad_speed", rrhk.pointer_speed); motion_keep(L"gyro_speed_before", -1);
        }
        motion_full_mode(gun, was == 0 && rrhk.gyro > 0);
        break;
    }
    case MOTION_HOLD: rrhk.gyro_hold = motion_next(hold_choices, rrhk.gyro_hold, rrhk.gyro_recentre, direction); motion_keep(L"gyro_hold", rrhk.gyro_hold); break;
    case MOTION_INVERT: rrhk.gyro_invert = !rrhk.gyro_invert; motion_keep(L"gyro_invert", rrhk.gyro_invert); break;
    case MOTION_RECENTRE:
        rrhk.gyro_recentre = motion_next(recentre_choices, rrhk.gyro_recentre, rrhk.gyro_hold, direction);
        motion_keep(L"gyro_recentre", rrhk.gyro_recentre); break;
    default:
        if (touchpad_shown(gun) == 0 && rrhk.touchpad > 0) { motion_full_mode(gun, true); break; }   /* the first press only wakes it */
        {
            const int was = rrhk.touchpad;
            rrhk.touchpad = (rrhk.touchpad + direction + RRHK_GUN_SPEED_MAX + 1) % (RRHK_GUN_SPEED_MAX + 1);
            motion_keep(L"touchpad", rrhk.touchpad);
            motion_full_mode(gun, was == 0 && rrhk.touchpad > 0);
        }
        break;
    }
}

void rrhk_motion_load(void) {
    const wchar_t *section = rrhk.pointer_section, *file = rrhk.read_file;
    const int gyro = rr_ini_int(section, L"gyro", rrhk.gyro, file), touchpad = rr_ini_int(section, L"touchpad", rrhk.touchpad, file);
    if (gyro >= 0 && gyro <= RRHK_GUN_SPEED_MAX) rrhk.gyro = gyro;
    if (touchpad >= 0 && touchpad <= RRHK_GUN_SPEED_MAX) rrhk.touchpad = touchpad;
    const int hold = rr_ini_int(section, L"gyro_hold", rrhk.gyro_hold, file), recentre = rr_ini_int(section, L"gyro_recentre", rrhk.gyro_recentre, file);
    if (hold >= -1 && hold < SDL_CONTROLLER_BUTTON_MAX) rrhk.gyro_hold = hold;
    if (recentre >= -1 && recentre < SDL_CONTROLLER_BUTTON_MAX) rrhk.gyro_recentre = recentre;
    rrhk.gyro_invert = rr_ini_int(section, L"gyro_invert", rrhk.gyro_invert, file) != 0;
    rrhk.full_mode = rr_ini_int(section, L"full_mode", rrhk.full_mode, file) != 0;
    const int before = rr_ini_int(section, L"gyro_speed_before", rrhk.gyro_speed_before, file);
    if (before >= -1 && before <= RRHK_GUN_SPEED_MAX) rrhk.gyro_speed_before = before;
}

/* ---- the « Pointer » page of a game with a mouse (a gun's page has the same rows at its end) ---- */
static bool motion_page_available(void) {
    const RrhkMachine *m = rrhk.machine;
    int kinds[MOTION_ROWS];
    return m && m->session_mouse && !m->pointer && motion_rows(false, kinds) > 0;
}
static void motion_page_draw(RrhkUi *ui, const RrhkMenuCtx *ctx) {
    SDL_Renderer *ren = ctx->renderer;
    const int ox = ctx->ox, oy = ctx->oy, unit = ctx->unit;
    int kinds[MOTION_ROWS];
    const int rows = motion_rows(false, kinds);
    if (ui->row >= rows) ui->row = rows > 0 ? rows - 1 : 0;
    rr_menu_text(ren, ox, oy, unit, 14, 26, rr_tr("Pointer"), RR_MENU_ACCENT);
    for (int i = 0; i < rows; ++i) {
        char line[100];
        const int y = 38 + 12 * i;
        if (ui->row == i) rr_menu_box(ren, ox, oy, unit, 12, y, 232, 11, RR_MENU_SELECT, 255);
        rr_menu_hot(ox, oy, unit, 12, y, 232, 12, &ui->row, i, SDL_SCANCODE_RETURN);
        motion_line(false, kinds[i], line, sizeof line);
        rr_menu_text(ren, ox, oy, unit, 14, y + 1, line, RR_MENU_GOLD);
    }
    if (rows > 0) rr_menu_hints(ren, ox, oy, unit, 14, RR_MENU_HINT_LINE - 12, 228, motion_hint_text(false, kinds[ui->row]), RR_MENU_HINT);
    rr_menu_hints(ren, ox, oy, unit, 14, RR_MENU_HINT_LINE, 228, rr_tr("Enter / A / +: next | -: previous"), RR_MENU_HINT);
    if (!rrhk.status[0]) rr_menu_hints(ren, ox, oy, unit, 14, rr_menu_last_line(), 228, rr_tr("Left/Right: page | Esc: close"), RR_MENU_HINT);
}
static void motion_page_key(RrhkUi *ui, SDL_Scancode key) {
    int kinds[MOTION_ROWS];
    const int rows = motion_rows(false, kinds);
    if (rows <= 0) return;
    if (ui->row >= rows) ui->row = rows - 1;
    if (key == SDL_SCANCODE_UP) ui->row = (ui->row + rows - 1) % rows;
    else if (key == SDL_SCANCODE_DOWN) ui->row = (ui->row + 1) % rows;
    else if (key == SDL_SCANCODE_MINUS || key == SDL_SCANCODE_KP_MINUS) motion_option(false, kinds[ui->row], -1);
    else if (key == SDL_SCANCODE_RETURN || key == SDL_SCANCODE_KP_ENTER || key == SDL_SCANCODE_EQUALS || key == SDL_SCANCODE_KP_PLUS)
        motion_option(false, kinds[ui->row], 1);
}
const RrhkPage rrhk_motion_page = {"Retro-Recomp - Pointer", motion_page_available, motion_page_draw, motion_page_key};
