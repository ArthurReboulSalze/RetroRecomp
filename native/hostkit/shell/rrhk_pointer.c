/* Light guns and scopes: the aim of each gun in picture coordinates, from the mouse or from a pad's left stick and d-pad
 * (28 November 2026), the reticles, and the gun page of F2. The sensor and port emulation stay in the machine.
 *
 * Player 1's gun follows whichever was used last: the mouse (its position in the picture, as before) or pad 1 (the stick moves
 * a crosshair). Player 2's gun, in a game that reads two (pointer_players 2), is pad 2's; player 3's is pad 3's. While a pad aims a gun its
 * directions, its stick and its gun buttons belong to the gun, not to the pad word (rrhk_gun_pad, rrhk_gun_button); a pad
 * aiming speed of 0 (Off) gives the pad back to the game, and a game where the gun is only an option starts so
 * (RrhkMachine.pointer_optional). With two mice the platform tells apart, each aims its own gun (rrhk_mice.inc). Every source
 * can shoot off the screen (off_screen_shot): the reload of the gun games. docs/HOST_KIT.md D37. A pad's gyro and touchpad aim
 * with its stick, and move the mouse of a game that has one (rrhk_motion.inc, D47). */
#ifndef SDL_MAIN_HANDLED
#define SDL_MAIN_HANDLED
#endif
#include <SDL.h>
#include <SDL_syswm.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <wchar.h>
#include "platform_io.h"
#include "retro_menu.h"
#include "hostkit/hostkit_internal.h"

/* How a pad moves its crosshair, in guest frames: speed proportional to the stick's travel past the threshold (D1), a gentle
 * acceleration while it stays pushed, a slower precision while the precision button is held. */
#define GUN_DPAD_TRAVEL 0.6          /* the d-pad: as the stick pushed to 60 % of its travel past the threshold */
#define GUN_ACCEL_FRAMES 30          /* frames pushed until the full acceleration */
#define GUN_ACCEL_MAX 0.75           /* the full acceleration: 1.75 times the speed */
#define GUN_PRECISE 0.3              /* the precision button held */
#define GUN_SPEED_DIVISOR 320.0      /* speed s: s * picture width / 320 pixels a frame at full travel (5: a 256 picture in 64 frames) */
#define GUN_STEPS_MAX 4              /* frames counted at most between two samples (a stall does not throw the crosshair) */
#define GUN_MOUSE_MARGIN 8           /* two mice: a crosshair may go past the picture's edge by 1/8 of its width or height (off it) */
#define GUN_PAGE_ROWS 10             /* rows the gun page shows at once; past them it scrolls */
#define MOUSE_SIDE 8u                /* a gun's own mouse: its side (back) button, beside 1 left, 2 right, 4 middle */
#define WHEEL_SHOT_SAMPLES 6         /* D49: a turn of the mouse's wheel is a shot off the screen, held this many samples */

enum { SOURCE_NONE, SOURCE_MOUSE, SOURCE_PAD, SOURCE_DEVICE };   /* the system mouse, the pad, a mouse of its own (two mice) */
static const char *const source_names[] = {"nothing", "the mouse", "the pad", "its own mouse"};
static struct {
    int source;                      /* what aimed it last */
    bool placed;                     /* x, y hold a crosshair */
    double x, y;                     /* the pad's crosshair, picture coordinates */
    int held;                        /* frames the stick or d-pad has stayed pushed */
    uint64_t frame;                  /* the guest frame of the last move */
    int logged;                      /* the source last logged */
} aim[RRHK_GUNS];
/* The pad's crosshair as the reticle draws it: between the machine's pixels (Arthur, 7 December 2026: the gyro's crosshair hopped; a
 * Master System pixel is about 5.6 screen pixels at 1080 lines, so a slow turn of a third of a pixel a frame showed a jump every third
 * frame). Display only: the machine is given whole pixels as before (rrhk_pointer_apply), the shot lands where it did. */
static struct { bool on; double x, y; } fine[RRHK_GUNS];
static bool focused, grabbed;
static bool mouse_off = true;        /* this PC's system mouse is outside the picture (the cursor rule) */
static int mouse_x = -1, mouse_y = -1;
static Uint32 mouse_buttons;

bool rrhk_gun_plugged(void) {
    const RrhkMachine *m = rrhk.machine;
    return m && m->pointer && (!m->pointer_active || m->pointer_active());
}
static int guns(void) {
    const int most = rrhk_session_on ? RRHK_MATCH_GUNS : RRHK_GUNS;
    return !rrhk_gun_plugged() ? 0 : SDL_clamp(rrhk.machine->pointer_players, 1, most);
}

static bool trigger_only(void) { return rrhk.machine && rrhk.machine->pointer_trigger_only; }

/* The pad button of a gun role, -1 when this gun has no use for it: a trigger-only gun has no middle button, and its aux role is
 * already its shot off the screen. */
static int role_button(int p, int role) {
    if (trigger_only() && (role == RRHK_GUN_PAD_SECONDARY || role == RRHK_GUN_PAD_RELOAD)) return -1;
    return rrhk_gun_role_button(p, role);
}

/* The shot off the screen (28 November 2026 review, G2): the aim leaves the picture while the trigger is pulled, as a real gun
 * pointed away (the reload of Lethal Enforcers). A trigger-only gun takes it on its second control, which then reaches the
 * machine as nothing else; another gun on a control of its own (the pad's reload button, the mouse's side button). Made here,
 * on the PC that aims, so a session carries it to every seat in the pointer like any aim. */
static RrhkPointer off_screen_shot(RrhkPointer in, bool reload) {
    if (trigger_only()) { reload = reload || in.aux; in.aux = false; }
    if (reload) { in.offscreen = true; in.x = in.y = -1; in.fire = true; }
    return in;
}

#include "rrhk_mice.inc"
#include "rrhk_motion.inc"

bool rrhk_gun_pad(int p) { return p >= 0 && p < guns() && rrhk.pointer_speed > 0 && !rrhk_session_no_gun(); }

/* A pad button (or a left stick direction bound as one) the gun takes from player p's pad. */
bool rrhk_gun_button(int p, int button) {
    if (!rrhk_gun_pad(p)) return false;
    if (button == SDL_CONTROLLER_BUTTON_DPAD_UP || button == SDL_CONTROLLER_BUTTON_DPAD_DOWN ||
        button == SDL_CONTROLLER_BUTTON_DPAD_LEFT || button == SDL_CONTROLLER_BUTTON_DPAD_RIGHT) return true;
    if (button >= (int)RRHK_PAD_LSTICK_UP && button < (int)RRHK_PAD_LSTICK_UP + 4) return true;
    for (int r = 0; r < RRHK_GUN_PAD_ROLES; ++r)
        if (role_button(p, r) >= 0 && role_button(p, r) == button) return true;
    return motion_button(button);       /* the gyro's hold and recentre buttons, the touchpad's click */
}

/* D54: a button that answered the screen-mode question (or opened the menu) is not the gun's until let go (rrhk_options_hidden). */
static bool held(int player, SDL_GameController *pad, int role) {
    const int button = role_button(player, role);
    return pad && button >= 0 && button < SDL_CONTROLLER_BUTTON_MAX && !rrhk_options_hidden(player, button) &&
           SDL_GameControllerGetButton(pad, (SDL_GameControllerButton)button);
}

static void log_source(int player, int source) {
    if (aim[player].logged == source) return;
    aim[player].logged = source;
    fprintf(stderr, "[host] gun %d: aimed with %s\n", player + 1, source_names[source]);
}

/* The pad's travel this sample: the stick past the threshold (round, rrhk_stick_travel), else the d-pad; 0 when neither is pushed. */
static double pad_travel(SDL_GameController *pad, double *dx, double *dy) {
    *dx = *dy = 0;
    int x, y;
    rrhk_stick_travel(SDL_GameControllerGetAxis(pad, SDL_CONTROLLER_AXIS_LEFTX), SDL_GameControllerGetAxis(pad, SDL_CONTROLLER_AXIS_LEFTY), &x, &y);
    if (x || y) {
        const double length = SDL_sqrt((double)x * x + (double)y * y);
        *dx = x / length; *dy = y / length;
        return length / 32767.0;
    }
    const int h = SDL_GameControllerGetButton(pad, SDL_CONTROLLER_BUTTON_DPAD_RIGHT) - SDL_GameControllerGetButton(pad, SDL_CONTROLLER_BUTTON_DPAD_LEFT);
    const int v = SDL_GameControllerGetButton(pad, SDL_CONTROLLER_BUTTON_DPAD_DOWN) - SDL_GameControllerGetButton(pad, SDL_CONTROLLER_BUTTON_DPAD_UP);
    if (!h && !v) return 0;
    const double d = SDL_sqrt((double)(h * h + v * v));
    *dx = h / d; *dy = v / d;
    return GUN_DPAD_TRAVEL;
}

/* D65: the part of the picture the player sees, in output pixels (inside the gun border and its black margin, mode_rect's rule) and in
 * the machine's. The whole picture at 100 %; a larger one goes past the screen or under the border: what is there is off the screen. */
typedef struct { SDL_Rect dst; int left, top, right, bottom; double x0, y0, x1, y1; } Seen;
static Seen seen_part(SDL_Renderer *renderer, int pw, int ph) {
    Seen s = {{0, 0, pw, ph}, 0, 0, pw, ph, 0, 0, pw - 1, ph - 1};
    int w = 0, h = 0;
    if (!renderer || SDL_GetRendererOutputSize(renderer, &w, &h) != 0) return s;
    s.dst = rrhk_game_rect(renderer);
    int room = rrhk_border_room(h);
    if (w <= 4 * room || h <= 4 * room) room = 0;
    s.left = SDL_max(s.dst.x, room); s.right = SDL_min(s.dst.x + s.dst.w, w - room);
    s.top = SDL_max(s.dst.y, room); s.bottom = SDL_min(s.dst.y + s.dst.h, h - room);
    if (s.dst.w > 0 && s.dst.h > 0 && s.right > s.left && s.bottom > s.top) {
        s.x0 = (double)(s.left - s.dst.x) * pw / s.dst.w; s.x1 = (double)(s.right - s.dst.x) * pw / s.dst.w - 1;
        s.y0 = (double)(s.top - s.dst.y) * ph / s.dst.h; s.y1 = (double)(s.bottom - s.dst.y) * ph / s.dst.h - 1;
    }
    return s;
}

/* An output pixel that shows the picture: the system mouse's rule (and the checks', which cannot drive that mouse). */
bool rrhk_picture_seen(SDL_Renderer *renderer, int x, int y) {
    const Seen seen = seen_part(renderer, rrhk.machine->display_width(), rrhk.machine->raster_height());
    return x >= seen.left && y >= seen.top && x < seen.right && y < seen.bottom;
}

/* The pad's crosshair: moved once per guest frame, kept inside what is seen of the picture. */
static RrhkPointer pad_aim(int player, SDL_GameController *pad, uint16_t word, uint64_t frame) {
    const RrhkMachine *m = rrhk.machine;
    const int w = m->display_width(), h = m->raster_height();
    if (!aim[player].placed) { aim[player].x = w / 2.0; aim[player].y = h / 2.0; aim[player].placed = true; aim[player].frame = frame; }
    double dx, dy;
    const double travel = pad_travel(pad, &dx, &dy);
    int steps = frame > aim[player].frame ? (int)SDL_min(frame - aim[player].frame, (uint64_t)GUN_STEPS_MAX) : 0;
    aim[player].frame = frame > aim[player].frame ? frame : aim[player].frame;
    for (; steps > 0; --steps) {
        if (travel <= 0) { aim[player].held = 0; break; }
        if (aim[player].held < GUN_ACCEL_FRAMES) ++aim[player].held;
        double speed = rrhk.pointer_speed * w / GUN_SPEED_DIVISOR * travel * (1 + GUN_ACCEL_MAX * aim[player].held / GUN_ACCEL_FRAMES);
        if (held(player, pad, RRHK_GUN_PAD_PRECISE)) speed *= GUN_PRECISE;
        aim[player].x += dx * speed; aim[player].y += dy * speed;
    }
    /* D47: the gyro and the touchpad add their movement since the last sample, slower too while the precision button is held */
    double turned_x, turned_y;
    SDL_Window *window = rrhk_window();
    SDL_Renderer *renderer = window ? SDL_GetRenderer(window) : NULL;
    const Seen seen = seen_part(renderer, w, h);
    motion_aim(player, w, h, &seen.dst, &turned_x, &turned_y);
    if (held(player, pad, RRHK_GUN_PAD_PRECISE)) { turned_x *= GUN_PRECISE; turned_y *= GUN_PRECISE; }
    aim[player].x += turned_x; aim[player].y += turned_y;
    if (motion_recentre(player)) { aim[player].x = w / 2.0; aim[player].y = h / 2.0; }
    if (aim[player].x < seen.x0) aim[player].x = seen.x0; if (aim[player].x > seen.x1) aim[player].x = seen.x1;
    if (aim[player].y < seen.y0) aim[player].y = seen.y0; if (aim[player].y > seen.y1) aim[player].y = seen.y1;
    RrhkPointer in = {.x = (int)(aim[player].x + 0.5), .y = (int)(aim[player].y + 0.5)};
    if (player < RRHK_GUNS) { fine[player].on = true; fine[player].x = aim[player].x; fine[player].y = aim[player].y; }
    const int click = motion_click(player);           /* the touchpad: one finger the trigger, two the second button */
    in.fire = held(player, pad, RRHK_GUN_PAD_FIRE) || click == 1;
    in.aux = held(player, pad, RRHK_GUN_PAD_AUX) || click == 2;
    in.secondary = held(player, pad, RRHK_GUN_PAD_SECONDARY);
    in.start = (word & m->actions[m->start].bit) != 0;
    in.pause = in.secondary || in.start;
    in.turbo = rrhk.pointer_turbo != 0;
    return off_screen_shot(in, held(player, pad, RRHK_GUN_PAD_RELOAD));
}

/* The pad was used this sample: its stick or d-pad pushed, a gun button pressed, its gyro turned or its touchpad touched (D47). */
static bool pad_used(int player, SDL_GameController *pad) {
    double dx, dy;
    if (!pad || !SDL_GameControllerGetAttached(pad)) return false;
    if (pad_travel(pad, &dx, &dy) > 0) return true;
    for (int r = 0; r < RRHK_GUN_PAD_ROLES; ++r) if (held(player, pad, r)) return true;
    return motion_used(player);
}

/* D49 (Arthur, 4 December 2026): a mouse is always a gun, on every machine. Left is the trigger, right the gun's second button, and a turn of
 * the wheel (either way) is the shot off the screen: the reload of the gun games (Maximum Force's clip is refilled only so), which a plain
 * mouse could not give in a window or a stretched picture, where nothing lies off the picture to click on. The side button still does it. */
static int wheel_shot;               /* samples of the wheel's shot still to give */
void rrhk_pointer_event(const SDL_Event *event) {
    if (event->type == SDL_MOUSEWHEEL && (event->wheel.x || event->wheel.y) && rrhk_gun_plugged() && !rrhk.menu) wheel_shot = WHEEL_SHOT_SAMPLES;
}
int rrhk_pointer_wheel_shot(void) { return wheel_shot; }

/* G11: the F1 page's words on the special controls (hostkit_internal.h). */
void rrhk_special_now(RrhkSpecialNow *out) {
    static const int aims[] = {[SOURCE_NONE] = RRHK_AIM_NONE, [SOURCE_MOUSE] = RRHK_AIM_MOUSE, [SOURCE_PAD] = RRHK_AIM_PAD, [SOURCE_DEVICE] = RRHK_AIM_DEVICE};
    *out = (RrhkSpecialNow){0};
    out->guns = guns();
    for (int g = 0; g < out->guns; ++g) {
        out->gun_aim[g] = aims[aim[g].source];
        SDL_GameController *pad = aim[g].source == SOURCE_PAD ? rrhk.pads[g] : NULL;
        out->gun_gyro[g] = pad && rrhk.gyro > 0 && rrhk_motion_device.has_gyro(pad);
        out->gun_touchpad[g] = pad && rrhk.touchpad > 0 && rrhk_motion_device.has_touchpad(pad);
    }
    out->wheel_game = rrhk.machine && rrhk.machine->wheel == RRHK_WHEEL_GAME;
    rrhk_wheel_now(0, &out->wheel_in_use, &out->pedals_in_use);
}

/* D54: the mouse buttons down when the screen-mode question ended: never the game's, until let go. */
static Uint32 mouse_hidden;
void rrhk_mouse_hide(Uint32 buttons) { mouse_hidden = buttons; }
void rrhk_pointer_hide_buttons(void) { rrhk_mouse_hide(SDL_GetMouseState(NULL, NULL)); }
Uint32 rrhk_mouse_shown(Uint32 buttons) {
    mouse_hidden &= buttons;
    return buttons & ~mouse_hidden;
}

/* The mouse, as before the pad (1.6.x): its position in the picture, the buttons, Start from the pad word. */
static RrhkPointer mouse_aim(SDL_Window *window, SDL_Renderer *renderer, uint16_t pad, bool *used) {
    const RrhkMachine *m = rrhk.machine;
    RrhkPointer in = {.x = -1, .y = -1, .offscreen = true};
    int x, y, w, h, rw, rh;
    Uint32 buttons = rrhk_mouse_shown(SDL_GetMouseState(&x, &y));
    *used = false;
    if (!window || !renderer) return in;
    SDL_GetWindowSize(window, &w, &h);
    SDL_GetRendererOutputSize(renderer, &rw, &rh);
    const SDL_Rect dst = rrhk_game_rect(renderer);
    if (!rrhk.menu && w > 0 && h > 0 &&
        (SDL_GetWindowFlags(window) & SDL_WINDOW_INPUT_FOCUS) &&
        (SDL_GetWindowFlags(window) & SDL_WINDOW_MOUSE_FOCUS)) {
        const bool wheel = wheel_shot > 0;
        if (wheel_shot > 0) --wheel_shot;
        *used = x != mouse_x || y != mouse_y || (buttons & ~mouse_buttons) != 0 || wheel;
        mouse_x = x; mouse_y = y; mouse_buttons = buttons;
        x = (int)((int64_t)x * rw / w); y = (int)((int64_t)y * rh / h);
        in.offscreen = !rrhk_picture_seen(renderer, x, y);
        if (!in.offscreen && dst.w > 0 && dst.h > 0) {
            in.x = (int)((int64_t)(x - dst.x) * m->display_width() / dst.w);
            in.y = (int)((int64_t)(y - dst.y) * m->raster_height() / dst.h);
        }
        in.fire = (buttons & SDL_BUTTON_LMASK) != 0;
        in.aux = (buttons & SDL_BUTTON_RMASK) != 0;
        in.secondary = (buttons & SDL_BUTTON_MMASK) != 0;
        in.start = (pad & m->actions[m->start].bit) != 0;
        in.pause = in.secondary || in.start;
        in.turbo = rrhk.pointer_turbo != 0;
        in = off_screen_shot(in, (buttons & SDL_BUTTON_X1MASK) != 0 || wheel);
    } else wheel_shot = 0;                /* a menu, another window: a turn made there is no shot */
    return in;
}

/* Player 2's or 3's Start, read on its own pad and on its own key of F2's keyboard page (that player's pad word is not sampled here: autofire
 * keeps its own state there). The key is for a player who holds a second mouse or a second gun and no pad: a game with two guns does not read
 * port 2's word (reads_port2). Playing alone only: in a match each PC reads its one player, player 1 here, and no key is another's. */
static uint16_t start_word(int player) {
    const RrhkMachine *m = rrhk.machine;
    if (!rrhk_session_on && !rrhk_script_on && (!m->keyboard_pad || m->keyboard_pad()) && rrhk_control_key(rrhk_keyboard_state(), player, m->start)) return m->actions[m->start].bit;
    SDL_GameController *pad = rrhk.pads[player];
    const int button = rrhk.buttons[player][m->start];
    return pad && button >= 0 && button < SDL_CONTROLLER_BUTTON_MAX && !rrhk_options_hidden(player, button) &&
           SDL_GameControllerGetButton(pad, (SDL_GameControllerButton)button) ? m->actions[m->start].bit : 0;
}

/* A gun's own mouse (two mice): its motion moves the crosshair, one count a window pixel; its buttons are the mouse's. The
 * crosshair may go a little past the picture's edge, off the picture, as the system mouse leaves it: a shot there is off the
 * screen, with any mouse (the side button and, on a trigger-only gun, the right one do it without moving). A device that reports
 * positions points there, inside the window or out of it. */
static RrhkPointer device_aim(SDL_Window *window, SDL_Renderer *renderer, int player, const Mouse *mouse, uint16_t word) {
    const int dx = mouse->dx, dy = mouse->dy;
    const unsigned buttons = mouse->buttons;
    const RrhkMachine *m = rrhk.machine;
    const int pw = m->display_width(), ph = m->raster_height();
    int w = 0, h = 0, rw = 0, rh = 0;
    if (window) SDL_GetWindowSize(window, &w, &h);
    if (renderer) SDL_GetRendererOutputSize(renderer, &rw, &rh);
    const Seen seen = seen_part(renderer, pw, ph);
    const SDL_Rect dst = seen.dst;
    if (!aim[player].placed) { aim[player].x = pw / 2.0; aim[player].y = ph / 2.0; aim[player].placed = true; }
    if (mouse->absolute) {
        int left = 0, top = 0;
        if (window) SDL_GetWindowPosition(window, &left, &top);
        if (w > 0 && h > 0 && dst.w > 0 && dst.h > 0) {
            aim[player].x = ((mouse->x - left) * rw / w - dst.x) * pw / dst.w - 0.5;
            aim[player].y = ((mouse->y - top) * rh / h - dst.y) * ph / dst.h - 0.5;
        }
    } else if (w > 0 && h > 0 && dst.w > 0 && dst.h > 0) {
        aim[player].x += (double)dx * rw / w * pw / dst.w;
        aim[player].y += (double)dy * rh / h * ph / dst.h;
    } else { aim[player].x += dx; aim[player].y += dy; }
    const double mx = pw / (double)GUN_MOUSE_MARGIN, my = ph / (double)GUN_MOUSE_MARGIN;
    if (aim[player].x < seen.x0 - mx) aim[player].x = seen.x0 - mx; if (aim[player].x > seen.x1 + mx) aim[player].x = seen.x1 + mx;
    if (aim[player].y < seen.y0 - my) aim[player].y = seen.y0 - my; if (aim[player].y > seen.y1 + my) aim[player].y = seen.y1 + my;
    RrhkPointer in = {.x = (int)SDL_floor(aim[player].x + 0.5), .y = (int)SDL_floor(aim[player].y + 0.5)};
    if (aim[player].x < seen.x0 - 0.5 || aim[player].y < seen.y0 - 0.5 || aim[player].x >= seen.x1 + 0.5 || aim[player].y >= seen.y1 + 0.5) { in.offscreen = true; in.x = in.y = -1; }
    in.fire = (buttons & 1) != 0;
    in.aux = (buttons & 2) != 0;
    in.secondary = (buttons & 4) != 0;
    in.start = (word & m->actions[m->start].bit) != 0;
    in.pause = in.secondary || in.start;
    in.turbo = rrhk.pointer_turbo != 0;
    return off_screen_shot(in, (buttons & MOUSE_SIDE) != 0);
}

static RrhkPointer local(SDL_Window *window, SDL_Renderer *renderer, int player, uint16_t pad, uint64_t frame) {
    RrhkPointer off = {.x = -1, .y = -1, .offscreen = true};
    if (player == 0) mouse_off = true;
    if (player < 0 || player >= guns() || rrhk.menu) return off;
    RrhkPointer scripted;
    if (rrhk_script_on && rrhk_script_gun(player, frame, &scripted)) return scripted;       /* a test run's shots */
    SDL_GameController *controller = rrhk_gun_pad(player) ? rrhk.pads[player] : NULL;
    const bool pad_now = pad_used(player, controller);
    const uint16_t word = player == 0 ? pad : start_word(player);
    const int was = aim[player].source;
    /* two mice: each gun's own mouse; else player 1's is the system mouse, as with one mouse */
    Mouse device = {0};
    const bool own = two_mice() && mouse_taken(player, &device);
    bool mouse_now = false;
    RrhkPointer mouse = off;
    if (own) mouse_now = device.dx || device.dy || device.moved || device.buttons;
    else if (player == 0) { mouse = mouse_aim(window, renderer, pad, &mouse_now); mouse_off = mouse.offscreen; }
    if (aim[player].source == SOURCE_PAD && !controller) aim[player].source = player == 0 ? SOURCE_MOUSE : SOURCE_NONE;   /* aiming turned off */
    if (pad_now) aim[player].source = SOURCE_PAD;
    /* two mice: the gun is its own mouse's unless its pad was used last (the system mouse no longer aims) */
    else if (own && (mouse_now || aim[player].source != SOURCE_PAD)) aim[player].source = SOURCE_DEVICE;
    else if (mouse_now) aim[player].source = SOURCE_MOUSE;
    else if (aim[player].source == SOURCE_DEVICE && !own) aim[player].source = player == 0 ? SOURCE_MOUSE : SOURCE_NONE;
    else if (aim[player].source == SOURCE_NONE && player == 0) aim[player].source = SOURCE_MOUSE;
    if (aim[player].source == SOURCE_PAD && was != SOURCE_PAD) {
        /* the pad takes over where the mouse pointed */
        if (was == SOURCE_MOUSE && !mouse.offscreen) { aim[player].x = mouse.x; aim[player].y = mouse.y; aim[player].placed = true; }
        aim[player].frame = frame; aim[player].held = 0;
    }
    if (aim[player].source != SOURCE_NONE) log_source(player, aim[player].source);
    if (aim[player].source != SOURCE_PAD) { motion_drop(player); fine[player].on = false; }   /* the gyro's and the touchpad's are the pad's only */
    switch (aim[player].source) {
    case SOURCE_PAD: return pad_aim(player, controller, word, frame);
    case SOURCE_DEVICE: return device_aim(window, renderer, player, &device, word);
    case SOURCE_MOUSE: return mouse;
    default: off.start = (word & rrhk.machine->actions[rrhk.machine->start].bit) != 0; return off;      /* not aimed yet: Start is there, as on the console */
    }
}

RrhkPointer rrhk_pointer_local(int player, uint16_t pad, uint64_t frame) {
    SDL_Window *window = rrhk_window();
    return local(window, window ? SDL_GetRenderer(window) : NULL, player, pad, frame);
}

void rrhk_pointer_apply(int player, RrhkPointer in) {
    const RrhkMachine *m = rrhk.machine;
    if (player < 0 || player >= RRHK_GUNS || !rrhk_gun_plugged()) return;
    rrhk.gun[player] = in;
    rrhk_flash_trigger(player, in.fire);
    if (player < guns()) m->pointer_input(player, in);
}

/* What a reticle shows when it is not its gun's pointer: in a match, the gun this seat holds at this PC's own aim (G5 of the
 * 28 Nov 2026 review), the other guns at the RUN's. Display only: the machine keeps the RUN's pointer (rrhk_pointer_apply),
 * the shot lands where the RUN says, and nothing of it enters a state or a digest. It follows the hand without the input
 * delay; no latency figure is drawn from it. A game that draws its own cursor keeps it where the machine has it. */
static RrhkPointer shown[RRHK_GUNS];
static bool shown_local[RRHK_GUNS];

void rrhk_pointer_show(int player, const RrhkPointer *pointer) {
    if (player < 0 || player >= RRHK_GUNS) return;
    shown_local[player] = pointer != NULL;
    if (pointer) shown[player] = *pointer;
}

RrhkPointer rrhk_pointer_reticle(int player) {
    if (player < 0 || player >= RRHK_GUNS) return (RrhkPointer){.x = -1, .y = -1, .offscreen = true};
    return shown_local[player] ? shown[player] : rrhk.gun[player];
}

/* After this PC's guns were read: the platform's mice (again after each focus gain, for Raw Input) and the system cursor. Two
 * mice: hidden and kept in the window while the game has focus. One mouse: shown over the menus, and outside the picture while
 * the mouse aims. A session calls it too, after rrhk_pointer_local. */
void rrhk_pointer_cursor(SDL_Window *window) {
    const bool focus = window && (SDL_GetWindowFlags(window) & SDL_WINDOW_INPUT_FOCUS);
    if (mice_guns() && focus && !focused) mice_platform_start(window);
    focused = focus;
    const bool grab = two_mice() && focus && !rrhk.menu;
    if (window && grab != grabbed) { SDL_SetWindowMouseGrab(window, grab ? SDL_TRUE : SDL_FALSE); grabbed = grab; }
    if (two_mice()) SDL_ShowCursor(rrhk.menu ? SDL_ENABLE : SDL_DISABLE);
    else SDL_ShowCursor((mouse_off && aim[0].source != SOURCE_PAD) || rrhk.menu ? SDL_ENABLE : SDL_DISABLE);
}

/* A game without a gun (players' feedback, 1 December 2026): the system cursor hides after RRHK_CURSOR_IDLE_MS without a movement
 * over the game, in a window and in every fullscreen, shows again at the first movement and stays shown while a menu of the kit or
 * the chat is open. A gun game keeps rrhk_pointer_cursor's rule; a computer's captured mouse (relative mode) is hidden by SDL as
 * before. Called every iteration, menus included, on the kit's clock (the A/B harness's virtual one). */
#define RRHK_CURSOR_IDLE_MS 2000
void rrhk_cursor_idle(void) {
    static int last_x = -1, last_y = -1;
    static Uint64 moved;
    static bool seen;
    int x = 0, y = 0;
    if (grabbed) { SDL_SetWindowMouseGrab(rrhk_window(), SDL_FALSE); grabbed = false; }      /* a gun just unplugged (pointer_active) */
    focused = false;                                                                        /* and its mice start again with it */
    if (aim[0].source == SOURCE_PAD) aim[0].source = SOURCE_NONE;                           /* plugged again, it is what aims until a pad does */
    SDL_GetMouseState(&x, &y);
    const Uint64 now = SDL_GetTicks64();
    if (!seen || x != last_x || y != last_y) { last_x = x; last_y = y; moved = now; seen = true; }
    const bool show = rrhk.menu || rrhk_chat_open() || now - moved < RRHK_CURSOR_IDLE_MS;
    SDL_ShowCursor(show ? SDL_ENABLE : SDL_DISABLE);
}

void rrhk_pointer_sample(SDL_Window *window, SDL_Renderer *renderer, uint16_t pad, uint64_t frame) {
    for (int p = 0; p < RRHK_GUNS; ++p) shown_local[p] = false;        /* alone, each reticle is its gun's own pointer */
    for (int p = 0; p < guns(); ++p) rrhk_pointer_apply(p, local(window, renderer, p, pad, frame));
    rrhk_pointer_cursor(window);
}

/* The reticle's size on the screen (Arthur, 7 December 2026: « tiny » in Shooting Gallery; « the same size on screen on every machine
 * that has a gun, whatever its resolution »). Sized from the shown picture's height, never the machine's pixels: the size row's
 * default 3 gives arms of RETICLE_UNIT_PERMILLE * 3 thousandths of it (24 screen pixels on a 1080-line picture), each step a third
 * more or less. The arms' width follows their length: 1 pixel below 3, then 2, then one more every 8 (a 24-pixel arm is 3 wide). */
#define RETICLE_UNIT_PERMILLE 7.4          /* thousandths of the picture's height a size step adds to an arm */
void rrhk_reticle_size(int size, int picture_height, int *arm, int *width) {
    int a = (int)(size * picture_height * RETICLE_UNIT_PERMILLE / 1000.0 + 0.5);
    if (a < 1) a = 1;
    *arm = a;
    *width = a < 3 ? 1 : SDL_max(2, (a + 4) / 8);
}

/* A test run's capture (RETRORECOMP_HOST_TEST_AIM=x,y in the machine's pixels, or « centre », the picture's middle): gun 1's reticle
 * drawn there, whatever aims it. */
static bool test_aim(RrhkPointer *at) {
    const char *text = getenv("RETRORECOMP_HOST_TEST_FRAMES") ? getenv("RETRORECOMP_HOST_TEST_AIM") : NULL;
    int x, y;
    if (!text) return false;
    if (!strcmp(text, "centre")) { x = rrhk.machine->display_width() / 2; y = rrhk.machine->raster_height() / 2; }
    else if (sscanf(text, "%d,%d", &x, &y) != 2) return false;
    *at = (RrhkPointer){.x = x, .y = y};
    return true;
}

/* A finger aims where it touches: it needs no crosshair, and one left where it last touched only hides the game (Arthur, 30 December 2026: Duck
 * Hunt on his phone). The crosshair is there again as soon as a pad aims, on the screen's own pad too. The choice in F2 is not changed. In a
 * match this PC's hand is the first one whatever gun it holds, and no finger here aims the other players' guns. */
bool rrhk_reticle_shown(int player) {
    const int hand = shown_local[player] ? 0 : rrhk_session_on ? -1 : player;
    return rrhk.pointer_shape != 2 && !(rrhk_touched && hand >= 0 && aim[hand].source == SOURCE_MOUSE);
}
/* The reticle of each gun in the picture: player 1's in the colour chosen, player 2's in the next one. */
void rrhk_pointer_draw(SDL_Renderer *renderer, const SDL_Rect *dst) {
    const RrhkMachine *m = rrhk.machine;
    if (!rrhk_gun_plugged() || rrhk.menu || rrhk.pointer_shape == 2) return;
    int arm, width;
    rrhk_reticle_size(rrhk.pointer_size, dst->h, &arm, &width);
    for (int p = 0; p < guns(); ++p) {
        RrhkPointer reticle = rrhk_pointer_reticle(p);
        const bool tested = p == 0 && test_aim(&reticle);
        const RrhkPointer *g = &reticle;
        if (g->offscreen || (!tested && !rrhk_reticle_shown(p))) continue;
        const int color = (rrhk.pointer_color + p) % 3;
        /* the pad's own aim between pixels, when the reticle shows it (not a match's other seat, not a test's place) */
        const bool between = !tested && fine[p].on && (int)(fine[p].x + 0.5) == g->x && (int)(fine[p].y + 0.5) == g->y;
        const double at_x = between ? fine[p].x : g->x, at_y = between ? fine[p].y : g->y;
        int x = dst->x + (int)((at_x + 0.5) * dst->w / m->display_width());
        int y = dst->y + (int)((at_y + 0.5) * dst->h / m->raster_height());
        SDL_RenderSetClipRect(renderer, dst);
        SDL_SetRenderDrawColor(renderer, color == 2 ? 0 : 255, color ? 255 : 0, color == 1 ? 255 : 0, 255);
        if (rrhk.pointer_shape == 1) {
            const int side = SDL_max(2, arm * 2 / 3);         /* the dot: two thirds of a cross's arm across */
            SDL_Rect dot = {x - side / 2, y - side / 2, side, side}; SDL_RenderFillRect(renderer, &dot);
        } else {
            SDL_Rect horizontal = {x - arm, y - width / 2, arm * 2 + 1, width};
            SDL_Rect vertical = {x - width / 2, y - arm, width, arm * 2 + 1};
            SDL_RenderFillRect(renderer, &horizontal);
            SDL_RenderFillRect(renderer, &vertical);
        }
        SDL_RenderSetClipRect(renderer, NULL);
    }
}

/* ---- the border (D41): a gun with a camera (Sinden) finds the screen by a closed border at its edges ----
 * The sizes and the colours are data: thousandths of the output's height for the border, then for the black between it and the
 * picture. Starting values, to be settled with players who have such a gun. Only in fullscreen: in a window the gun's software
 * would spread the window's border over the whole screen. The picture is placed in what remains (rrhk_game_rect), so the aim, the
 * reticle, the looks and the display modes follow; what the machine draws is unchanged.
 * Only while a gun is what aims. Player 1's counts until a pad is seen to aim, or to play a game whose gun is an option: a camera gun sees
 * nothing before the border is there, so the border cannot wait for it. */
static const struct { const char *name; int border, gap; } border_sizes[] = {{"Off", 0, 0}, {"Thin", 10, 6}, {"Medium", 20, 8}, {"Wide", 30, 10}};
static const struct { const char *name; Uint8 r, g, b; } border_colors[] = {{"White", 255, 255, 255}, {"Red", 255, 0, 0}, {"Green", 0, 255, 0}, {"Blue", 0, 0, 255}};
enum { BORDER_SIZES = (int)(sizeof border_sizes / sizeof border_sizes[0]), BORDER_COLORS = (int)(sizeof border_colors / sizeof border_colors[0]) };
static int border_part(int thousandths, int height) { const int pixels = height * thousandths / 1000; return thousandths > 0 && pixels < 1 ? 1 : pixels; }

void rrhk_border_load(void) {
    const int size = rr_ini_int(L"LightGun", L"border", 0, rrhk_base_read_file()), color = rr_ini_int(L"LightGun", L"border_color", 0, rrhk_base_read_file());
    rrhk.border = size >= 0 && size < BORDER_SIZES ? size : 0;
    rrhk.border_color = color >= 0 && color < BORDER_COLORS ? color : 0;
    rrhk.hide_flash = rr_ini_int(L"LightGun", L"hide_flash", 1, rrhk_base_read_file()) != 0;       /* D64: hidden unless the player says otherwise */
}
/* Set, it is drawn whatever aims: a camera gun, a mouse or the pad (Arthur, 7 December 2026: « set to ON, the border must show whatever
 * is plugged in »; from the review of 3 December 2026 to then it went away while the pad aimed, and the row said « while a gun aims »).
 * Only in fullscreen, and only in a game whose gun is plugged (a pad in the gun's port: no gun, no border). */
static bool border_on(void) {
    return rrhk_gun_plugged() && rrhk.fullscreen && rrhk.border > 0 && rrhk.border < BORDER_SIZES;
}
int rrhk_border_room(int height) {
    return border_on() ? border_part(border_sizes[rrhk.border].border, height) + border_part(border_sizes[rrhk.border].gap, height) : 0;
}
void rrhk_border_draw(SDL_Renderer *renderer) {
    int w, h;
    if (!border_on() || SDL_GetRendererOutputSize(renderer, &w, &h) != 0) return;
    const int t = border_part(border_sizes[rrhk.border].border, h), c = rrhk.border_color;
    const SDL_Rect sides[4] = {{0, 0, w, t}, {0, h - t, w, t}, {0, t, t, h - 2 * t}, {w - t, t, t, h - 2 * t}};
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_NONE);
    int wide, tall;
    rrhk_fit_now(&wide, &tall);
    if (wide > 100 || tall > 100) {       /* D65: a picture made larger leaves the black between it and the border */
        const int room = rrhk_border_room(h);
        const SDL_Rect gaps[4] = {{0, 0, w, room}, {0, h - room, w, room}, {0, room, room, h - 2 * room}, {w - room, room, room, h - 2 * room}};
        SDL_SetRenderDrawColor(renderer, 0, 0, 0, 255);
        SDL_RenderFillRects(renderer, gaps, 4);
    }
    SDL_SetRenderDrawColor(renderer, border_colors[c].r, border_colors[c].g, border_colors[c].b, 255);
    SDL_RenderFillRects(renderer, sides, 4);
}

/* ---- the gun page of F2 ---- */
enum { ROW_SHAPE, ROW_SIZE, ROW_COLOR, ROW_TURBO, ROW_SPEED, ROW_FIRE, ROW_AUX, ROW_SECONDARY, ROW_RELOAD, ROW_PRECISE, ROW_MICE, ROW_BORDER,
       ROW_BORDER_COLOR, ROW_FLASH, ROW_MOTION, ROW_KINDS = ROW_MOTION + MOTION_ROWS };     /* ROW_MOTION + MOTION_*: the gyro's and the touchpad's (D47) */
static const int role_of[ROW_MOTION] = {-1, -1, -1, -1, -1, RRHK_GUN_PAD_FIRE, RRHK_GUN_PAD_AUX, RRHK_GUN_PAD_SECONDARY, RRHK_GUN_PAD_RELOAD,
                                        RRHK_GUN_PAD_PRECISE, -1, -1, -1, -1};
static const wchar_t *const pad_keys[RRHK_GUN_PAD_ROLES] = {L"pad_fire", L"pad_aux", L"pad_secondary", L"pad_precise", L"pad_reload"};
/* The buttons a gun button cycles through; -1: none (never for the trigger). */
static const int pad_choices[] = {SDL_CONTROLLER_BUTTON_A, SDL_CONTROLLER_BUTTON_B, SDL_CONTROLLER_BUTTON_X, SDL_CONTROLLER_BUTTON_Y,
                                  SDL_CONTROLLER_BUTTON_LEFTSHOULDER, SDL_CONTROLLER_BUTTON_RIGHTSHOULDER, -1};
enum { PAD_CHOICES = (int)(sizeof pad_choices / sizeof pad_choices[0]) };

/* The rows of this machine's page, in order. A trigger-only gun has no middle button, and its aux row is the shot off the screen. */
static int page_rows(const RrhkUi *ui, int kinds[ROW_KINDS]) {
    int n = 0;
    kinds[n++] = ROW_SHAPE;
    if (ui->pointer_shape != 2) { kinds[n++] = ROW_SIZE; kinds[n++] = ROW_COLOR; }       /* a hidden crosshair has neither */
    kinds[n++] = ROW_FLASH;
    if (ui->machine->pointer == RRHK_POINTER_SCOPE) kinds[n++] = ROW_TURBO;
    kinds[n++] = ROW_SPEED;
    if (ui->pointer_speed > 0) {
        kinds[n++] = ROW_FIRE; kinds[n++] = ROW_AUX;
        if (!trigger_only()) { kinds[n++] = ROW_SECONDARY; kinds[n++] = ROW_RELOAD; }
        kinds[n++] = ROW_PRECISE;
    }
    if (mice_guns()) kinds[n++] = ROW_MICE;
    kinds[n++] = ROW_BORDER;
    if (ui->border > 0) kinds[n++] = ROW_BORDER_COLOR;
    int motion_kinds[MOTION_ROWS];
    const int motions = motion_rows(true, motion_kinds);
    for (int i = 0; i < motions; ++i) kinds[n++] = ROW_MOTION + motion_kinds[i];
    return n;
}

/* The next button of a gun row: one no other gun row holds. */
static int next_button(const RrhkUi *ui, int role, int direction) {
    int at = 0;
    for (int i = 0; i < PAD_CHOICES; ++i) if (pad_choices[i] == rrhk_gun_role_button(0, role)) at = i;
    for (int step = 1; step <= PAD_CHOICES; ++step) {
        const int value = pad_choices[(at + direction * step + PAD_CHOICES * 2) % PAD_CHOICES];
        if (value < 0 && role == RRHK_GUN_PAD_FIRE) continue;
        bool taken = false;
        for (int r = 0; r < RRHK_GUN_PAD_ROLES; ++r) if (r != role && value >= 0 && role_button(0, r) == value) taken = true;
        if (!taken) return value;
    }
    return rrhk_gun_role_button(0, role);
}

static void pointer_option(RrhkUi *ui, int direction) {
    int kinds[ROW_KINDS];
    const int rows = page_rows(ui, kinds);
    if (ui->row >= rows) ui->row = rows - 1;
    const int kind = kinds[ui->row];
    const int largest = ui->machine->pointer_max ? ui->machine->pointer_max : 12;
    if (kind >= ROW_MOTION) { motion_option(true, kind - ROW_MOTION, direction); return; }
    const wchar_t *key = NULL;
    int value = 0;
    if (kind == ROW_FLASH) {                                   /* D64: this PC's, as the border */
        ui->hide_flash = !ui->hide_flash;
        if (rrhk_base_write_ready()) rr_ini_set(L"LightGun", L"hide_flash", ui->hide_flash ? L"1" : L"0", rrhk_base_file());
        return;
    }
    if (kind == ROW_BORDER || kind == ROW_BORDER_COLOR) {      /* this PC's, in the base file (D36) */
        int *value_of = kind == ROW_BORDER ? &ui->border : &ui->border_color;
        const int count = kind == ROW_BORDER ? BORDER_SIZES : BORDER_COLORS;
        wchar_t text[16];
        *value_of = (*value_of + direction + count) % count;
        swprintf(text, 16, L"%d", *value_of);
        if (rrhk_base_write_ready()) rr_ini_set(L"LightGun", kind == ROW_BORDER ? L"border" : L"border_color", text, rrhk_base_file());
        return;
    }
    if (kind == ROW_SHAPE) { ui->pointer_shape = (ui->pointer_shape + direction + 3) % 3; key = L"shape"; value = ui->pointer_shape; }
    else if (kind == ROW_SIZE) { ui->pointer_size = (ui->pointer_size - 1 + direction + largest) % largest + 1; key = L"size"; value = ui->pointer_size; }
    else if (kind == ROW_COLOR) { ui->pointer_color = (ui->pointer_color + direction + 3) % 3; key = L"color"; value = ui->pointer_color; }
    else if (kind == ROW_MICE) { mice_swap(); return; }
    else if (kind == ROW_TURBO) { ui->pointer_turbo = !ui->pointer_turbo; key = L"turbo"; value = ui->pointer_turbo; }
    else if (kind == ROW_SPEED) {
        ui->pointer_speed = (ui->pointer_speed + direction + RRHK_GUN_SPEED_MAX + 1) % (RRHK_GUN_SPEED_MAX + 1);
        key = L"pad_speed"; value = ui->pointer_speed;
    } else {
        const int role = role_of[kind], next = next_button(ui, role, direction);
        const unsigned kept = rrhk_gun_buttons_theirs();       /* D73: the others stay where they are on this pad */
        for (int r = 0; r < RRHK_GUN_PAD_ROLES; ++r) if ((kept >> r & 1u) && r != role && rrhk_write_ready()) {
            wchar_t held_at[16]; swprintf(held_at, 16, L"%d", ui->pointer_pad[r]);
            rr_ini_set(ui->pointer_section, pad_keys[r], held_at, ui->ini_file);
        }
        ui->pointer_pad[role] = next;
        key = pad_keys[role]; value = ui->pointer_pad[role];
    }
    wchar_t text[16]; swprintf(text, 16, L"%d", value);
    if (!rrhk_write_ready()) return;
    rr_ini_set(ui->pointer_section, key, text, ui->ini_file);
}

/* Left/Right turn pages: Enter / + choose the next value, - the previous. */
static void pointer_key(RrhkUi *ui, SDL_Scancode key) {
    int kinds[ROW_KINDS];
    const int rows = page_rows(ui, kinds);
    if (ui->row >= rows) ui->row = rows - 1;
    if (key == SDL_SCANCODE_UP) ui->row = (ui->row + rows - 1) % rows;
    else if (key == SDL_SCANCODE_DOWN) ui->row = (ui->row + 1) % rows;
    else if ((key == SDL_SCANCODE_DELETE || key == SDL_SCANCODE_BACKSPACE) && kinds[ui->row] == ROW_MICE) mice_reset();
    else if (key == SDL_SCANCODE_MINUS || key == SDL_SCANCODE_KP_MINUS) pointer_option(ui, -1);
    else if (key == SDL_SCANCODE_RETURN || key == SDL_SCANCODE_KP_ENTER || key == SDL_SCANCODE_EQUALS ||
             key == SDL_SCANCODE_KP_PLUS) pointer_option(ui, 1);
}

static const char *button_name(int button) {
    const char *name = button >= 0 ? rrhk_pad_binding_name(button) : NULL;
    return name ? rr_tr(name) : rr_tr("None");
}

static void pointer_draw(RrhkUi *ui, const RrhkMenuCtx *ctx) {
    SDL_Renderer *ren = ctx->renderer;
    const int ox = ctx->ox, oy = ctx->oy, unit = ctx->unit;
    const RrhkMachine *m = ui->machine;
    char line[100], value[24];
    const char *colors[] = {rr_tr("Red"), rr_tr("White"), rr_tr("Green")};
    int kinds[ROW_KINDS];
    const int rows = page_rows(ui, kinds);
    if (ui->row >= rows) ui->row = rows - 1;
    rr_menu_text(ren, ox, oy, unit, 14, 26, m->pointer_name ? rr_tr(m->pointer_name) : m->pointer == RRHK_POINTER_SCOPE ? "Super Scope" :
        m->pointer == RRHK_POINTER_JUSTIFIER ? "Justifier" :
        m->pointer == RRHK_POINTER_ZAPPER ? "Zapper" :
        m->pointer == RRHK_POINTER_PHASER ? "Light Phaser" : m->pointer == RRHK_POINTER_GUNCON ? "GunCon" : "Menacer", RR_MENU_ACCENT);
    const int shown = rows < GUN_PAGE_ROWS ? rows : GUN_PAGE_ROWS, pitch = rows > 9 ? 11 : 12;      /* ten rows still end above the hints */
    static int kept;
    const int first = rr_menu_window(&kept, ui->row, rows, shown);
    rr_menu_scroll_marks(ren, ox, oy, unit, 39, 39 + pitch * (shown - 1), first > 0, first + shown < rows);
    for (int i = first; i < first + shown; ++i) {
        const int y = 38 + pitch * (i - first);
        if (ui->row == i) rr_menu_box(ren, ox, oy, unit, 12, y, 232, 11, RR_MENU_SELECT, 255);
        rr_menu_hot(ox, oy, unit, 12, y, 232, pitch, &ui->row, i, SDL_SCANCODE_RETURN);
        if (kinds[i] >= ROW_MOTION) {
            motion_line(true, kinds[i] - ROW_MOTION, line, sizeof line);
            rr_menu_text(ren, ox, oy, unit, 14, y + 1, line, RR_MENU_GOLD);
            continue;
        }
        switch (kinds[i]) {
        case ROW_SHAPE: snprintf(line, sizeof line, rr_tr("Crosshair: %s"), rr_tr(ui->pointer_shape == 2 ? "Hidden" : ui->pointer_shape ? "Dot" : "Cross")); break;
        case ROW_FLASH: snprintf(line, sizeof line, rr_tr("Shot flash: %s"), rr_tr(ui->hide_flash ? "Hidden" : "Shown")); break;
        case ROW_BORDER: {
            char size[48];
            snprintf(size, sizeof size, !ui->border ? "%s" : !ui->fullscreen ? rr_tr("%s (in fullscreen)") : "%s",
                     rr_tr(border_sizes[ui->border].name));
            snprintf(line, sizeof line, rr_tr("Border: %s"), size); break;
        }
        case ROW_BORDER_COLOR: snprintf(line, sizeof line, rr_tr("Border color: %s"), rr_tr(border_colors[ui->border_color].name)); break;
        case ROW_SIZE: snprintf(line, sizeof line, "%s: %d", rrhk_tr("Size", "Taille"), ui->pointer_size); break;
        case ROW_COLOR: snprintf(line, sizeof line, "%s: %s", rrhk_tr("Color", "Couleur"), colors[ui->pointer_color]); break;
        case ROW_TURBO: snprintf(line, sizeof line, rr_tr("Scope turbo: %s"), rr_tr(ui->pointer_turbo ? "On" : "Off")); break;
        case ROW_SPEED:
            if (ui->pointer_speed > 0) snprintf(value, sizeof value, "%d", ui->pointer_speed);
            else snprintf(value, sizeof value, "%s", rr_tr("Off"));
            snprintf(line, sizeof line, rr_tr("Pad aim speed: %s"), value); break;
        case ROW_FIRE: snprintf(line, sizeof line, rr_tr("Pad fire: %s"), button_name(rrhk_gun_role_button(0, RRHK_GUN_PAD_FIRE))); break;
        case ROW_AUX: snprintf(line, sizeof line, trigger_only() ? rr_tr("Pad off-screen shot: %s") : rr_tr("Pad right button: %s"),
                               button_name(rrhk_gun_role_button(0, RRHK_GUN_PAD_AUX))); break;
        case ROW_SECONDARY: snprintf(line, sizeof line, rr_tr("Pad middle button: %s"), button_name(rrhk_gun_role_button(0, RRHK_GUN_PAD_SECONDARY))); break;
        case ROW_RELOAD: snprintf(line, sizeof line, rr_tr("Pad off-screen shot: %s"), button_name(rrhk_gun_role_button(0, RRHK_GUN_PAD_RELOAD))); break;
        case ROW_MICE: {
            char one[24], two[24];
            mouse_label(mouse_of_gun(0), one, sizeof one); mouse_label(mouse_of_gun(1), two, sizeof two);
            if (!mice_platform && !mouse_of_gun(0) && !mouse_of_gun(1)) snprintf(line, sizeof line, "%s", rr_tr("Two mice: Windows or X11 only"));
            else snprintf(line, sizeof line, rr_tr("Mice: gun 1 %s, gun 2 %s"), one, two);
            break;
        }
        default: snprintf(line, sizeof line, rr_tr("Pad precision (held): %s"), button_name(rrhk_gun_role_button(0, RRHK_GUN_PAD_PRECISE))); break;
        }
        rr_menu_text(ren, ox, oy, unit, 14, y + 1, line, RR_MENU_GOLD);
    }
    rr_menu_hints(ren, ox, oy, unit, 14, RR_MENU_HINT_LINE - 12, 228, kinds[ui->row] >= ROW_MOTION ? motion_hint_text(true, kinds[ui->row] - ROW_MOTION) :
                  kinds[ui->row] == ROW_FLASH ? rr_tr(ui->hide_flash ? "Hidden from you: the game still sees it" : "For a real gun on a CRT") :
                  m->pointer_players > RRHK_MATCH_GUNS && rrhk_session_on ? rr_tr("Player 3 shoots here, but cannot aim") :
                  ui->pointer_speed > 0 ? (guns() > 2 ? rr_tr("Guns: mouse/pad 1, pads 2 and 3") : guns() > 1 ? rr_tr("Mouse or left stick: gun 1; pad 2: gun 2") : rr_tr("Mouse or pad: left stick / d-pad aims"))
                                        : rr_tr("Pad aiming off: the pad plays the game"), RR_MENU_HINT);
    rr_menu_hints(ren, ox, oy, unit, 14, RR_MENU_HINT_LINE, 228, kinds[ui->row] == ROW_MICE ? rr_tr("Enter: swap the mice | Delete: forget them") :
                  rr_tr("Enter / A / +: next | -: previous"), RR_MENU_HINT);
    if (!ui->status[0]) rr_menu_hints(ren, ox, oy, unit, 14, rr_menu_last_line(), 228, rr_tr("Left/Right: page | Esc: close"), RR_MENU_HINT);
}

const RrhkPage rrhk_pointer_page = {"Retro-Recomp - Gun", rrhk_gun_plugged, pointer_draw, pointer_key};
