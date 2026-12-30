/* The guns' pad and two mice through the kit's real loop (tools/hostkit_guns_selftest.py).
 *
 * The kit's shell is compiled as an export compiles it, around a small fake machine of this file (no adapter, no ROM), started
 * under SDL's offscreen video driver (a hidden window, no sound device). SDL virtual game controllers stand for the players'
 * pads: this file plugs them and puts them in the kit's player slots (a real pad of the PC is left out of the run).
 *   - "phaser": a one-gun machine on the real Light Phaser module (native/lightphaser.c, as the Master System adapter feeds it).
 *     Pad 1's left stick moves the crosshair onto a target, A fires there: the Phaser holds the aim and the trigger, and its
 *     sensor latches the H counter of the target's column; the pad word carries neither the stick's directions nor A
 *     meanwhile; B is the shot off the screen; L1 held moves slower; the d-pad aims too; Off gives the stick back to the pad
 *     word.
 *   - "two": a two-gun machine (two Justifiers, pointer_players 2). Pad 2 aims gun 2 alone; then two mice are injected
 *     (rrhk_mice_event, as the Raw Input and XInput2 layers call it): the first click takes gun 1, the second gun 2, each
 *     mouse moves and fires its own gun only, the right button of a Justifier's mouse is the shot off the screen, a mouse
 *     pushed past the picture's edge aims off it; the names are kept in the base file; one mouse unplugged frees its gun.
 *     Player 2's Start comes from that player's key too, for a player without a pad.
 *     Half-pixel reports (XInput2's raw values are fractional) move the gun as much as whole ones (their sum is carried).
 *   - "reload": a one-gun machine whose second button is its own (a GunCon, pointer_trigger_only false) and whose gun is only an
 *     option (pointer_optional): it starts with pad aiming Off and the stick in the pad word; aiming on, B is the gun's own
 *     button and Y the shot off the screen. Then a match's reticle: drawn at this seat's own aim while the machine keeps the
 *     RUN's pointer (display only), at the gun's pointer again when told, and at its own once a frame is played alone.
 *   - "choice": a one-gun machine whose port 1 holds the gun or the pad (pointer_active): with the pad plugged the gun gets nothing, its
 *     page is not offered, the stick and A are the pad word's and port 2 is read; the gun plugged again, everything is back.
 *   - "gyro", "gyro2", "optional", "bluetooth", "pointer", "pictures": a pad's gyro and touchpad (D47, motion.inc beside this file).
 *   - "light": a pad's light (D61), below motion.inc.
 *   - "flash": a gun's flash hidden from the player, drawn by the machine all the same (D64).
 *   - "geometry": a gyro's degree and a touchpad's swipe the same on the screen across and down, and the reticle's size, on four machines.
 * Each case prints one JSON line; the Python side reads it with the [host] lines of stderr. Original RetroRecomp code: MIT. */
#define SDL_MAIN_HANDLED
#include <SDL.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>
#include "platform_io.h"
#include "runtime_i18n.h"
#include "lightphaser.h"
#include "hostkit/hostkit_internal.h"

int rr_feedback_toggle(void) { return 0; }
const char *rr_feedback_label(void) { return "F12 Record fallback hints: OFF"; }
int rr_feedback_pending(void) { return 0; }
void rr_feedback_finish(void) {}
#ifndef _WIN32
const void *rr_resource(unsigned id, size_t *size) { (void)id; *size = 0; return NULL; }
#endif

static int failures, checks;
static char failed[2048];
#define CHECK(condition) do { ++checks; if (!(condition)) { ++failures; \
    snprintf(failed + strlen(failed), sizeof failed - strlen(failed), "%s%d: %s", failed[0] ? "; " : "", __LINE__, #condition); } } while (0)

/* ---- the fake machine ---- */
enum { A_UP, A_DOWN, A_LEFT, A_RIGHT, A_FIRE, A_START, ACTIONS };
#define NO_PAD ((SDL_GameControllerButton)SDL_CONTROLLER_BUTTON_INVALID)
#define ROW(name, key, bit, group, k1, b1) {name, key, bit, group, 0, {k1, SDL_SCANCODE_UNKNOWN}, {b1, b1}}
static const RrhkAction actions[ACTIONS] = {
    ROW("Up", L"Up", 1, RRHK_DIR, SDL_SCANCODE_UP, SDL_CONTROLLER_BUTTON_DPAD_UP),
    ROW("Down", L"Down", 2, RRHK_DIR, SDL_SCANCODE_DOWN, SDL_CONTROLLER_BUTTON_DPAD_DOWN),
    ROW("Left", L"Left", 4, RRHK_DIR, SDL_SCANCODE_LEFT, SDL_CONTROLLER_BUTTON_DPAD_LEFT),
    ROW("Right", L"Right", 8, RRHK_DIR, SDL_SCANCODE_RIGHT, SDL_CONTROLLER_BUTTON_DPAD_RIGHT),
    ROW("Button 1", L"Fire", 16, RRHK_FACE, SDL_SCANCODE_S, SDL_CONTROLLER_BUTTON_A),
    {"Start", L"Start", 32, RRHK_SYSTEM, 0, {SDL_SCANCODE_RETURN, SDL_SCANCODE_KP_7}, {SDL_CONTROLLER_BUTTON_START, SDL_CONTROLLER_BUTTON_START}}};
#define W 256
#define H 192
#define PHASER_OFFSET 0x10
static uint32_t picture[W * H];
static uint64_t frames;
static bool two, reload, choice, three, gun_in = true;
static bool pointer_active(void) { return gun_in; }
static RrhkPointer seen[RRHK_GUNS];
static int calls[RRHK_GUNS];
static uint16_t last_p1;
static bool motion_case;             /* a case of motion.inc: no Light Phaser behind the gun */
static const uint32_t *pixels(void) { return picture; }
static int players(void) { return three ? 3 : 2; }
static void reset(void) {}
static void pause_machine(bool paused) { (void)paused; }
static size_t audio(int16_t *pcm, size_t capacity) { (void)pcm; (void)capacity; return 0; }
static uint64_t zero(void) { return 0; }
static uint64_t input_frame(void) { return frames; }
static int width(void) { return W; }
static int height(void) { return H; }

/* As the Master System adapter: the Phaser gets the aim and the trigger (the shot off the screen is the shell's). */
static void pointer_input(int player, RrhkPointer p) {
    if (player < RRHK_GUNS) { seen[player] = p; ++calls[player]; }
    if (two || reload || choice || three || player || motion_case) return;
    lightphaser_pointer(p.offscreen ? -1 : p.x, p.offscreen ? -1 : p.y, p.fire);
}

/* ---- the virtual pads ---- */
static SDL_Joystick *stick[3];
static SDL_GameController *pad[3];
static void plug(int k) {
    SDL_VirtualJoystickDesc desc;
    SDL_zero(desc);
    desc.version = SDL_VIRTUAL_JOYSTICK_DESC_VERSION;
    desc.type = SDL_JOYSTICK_TYPE_GAMECONTROLLER;
    desc.naxes = SDL_CONTROLLER_AXIS_MAX; desc.nbuttons = SDL_CONTROLLER_BUTTON_MAX;
    desc.vendor_id = (Uint16)(0x2222 + k); desc.product_id = (Uint16)(k + 1);
    desc.name = k == 2 ? "Gun pad 3" : k ? "Gun pad 2" : "Gun pad 1";
    const int index = SDL_JoystickAttachVirtualEx(&desc);
    CHECK(index >= 0);
    if (index < 0) return;
    pad[k] = SDL_GameControllerOpen(index);
    stick[k] = pad[k] ? SDL_GameControllerGetJoystick(pad[k]) : NULL;
    CHECK(pad[k] != NULL);
    if (!stick[k]) return;
    SDL_JoystickSetVirtualAxis(stick[k], SDL_CONTROLLER_AXIS_TRIGGERLEFT, -32768);
    SDL_JoystickSetVirtualAxis(stick[k], SDL_CONTROLLER_AXIS_TRIGGERRIGHT, -32768);
}
static void axes(int k, int x, int y) {
    if (!stick[k]) return;
    SDL_JoystickSetVirtualAxis(stick[k], SDL_CONTROLLER_AXIS_LEFTX, (Sint16)x);
    SDL_JoystickSetVirtualAxis(stick[k], SDL_CONTROLLER_AXIS_LEFTY, (Sint16)y);
}
static void button(int k, SDL_GameControllerButton b, bool down) { if (stick[k]) SDL_JoystickSetVirtualButton(stick[k], b, down ? 1 : 0); }

/* Push pad k's stick towards (tx, ty) from gun g's crosshair: full travel when far, less when near. True when there. */
static bool steer(int k, int g, int tx, int ty) {
    const RrhkPointer *at = &rrhk_ui()->gun[g];
    const int dx = tx - at->x, dy = ty - at->y;
    if (abs(dx) <= 1 && abs(dy) <= 1) { axes(k, 0, 0); return true; }
    const double length = SDL_sqrt((double)dx * dx + (double)dy * dy);
    const double travel = length > 20 ? 1.0 : length > 6 ? 0.45 : 0.15;
    const double amount = RRHK_STICK_THRESHOLD + travel * (32767 - RRHK_STICK_THRESHOLD);
    axes(k, (int)(dx / length * amount), (int)(dy / length * amount));
    return false;
}

/* ---- the scripts, one step a frame (the kit samples the guns before each frame) ---- */
static int step, wait_until;
static uint64_t reached_frame, start_frame;
static int dir_bits_while_aiming, fire_bit_while_firing, right_bit_when_off;
static int precise_moved, plain_moved, dpad_moved, hlatch = -1, offscreen_shot = -1;
static int gun2_x = -1, gun1_before = -1, mouse_moved = -1, other_moved = -1, mouse2_fire = -1, unplug_source = -1;
static int mouse_right_shot = -1, mouse_past_edge = -1, mouse_back = -1, back_frames, mouse_side_shot = -1;
static int optional_off = -1, stick_in_word = -1, aux_kept = -1, reload_shot = -1, reload_taken = -1, phaser_reload_free = -1;
static int gun1_mid = -1, fraction_moved = -1000, shown_mine = -1, shown_back = -1, shown_dropped = -1;

#define TARGET_X 200
#define TARGET_Y 50

static void phaser_script(uint16_t p1) {
    RrhkUi *ui = rrhk_ui();
    const RrhkPointer g = ui->gun[0];
    switch (step) {
    case 0:   /* put the virtual pads in the kit's slots; the crosshair starts in the middle */
        ui->pads[0] = pad[0]; ui->pads[1] = NULL; start_frame = frames; ++step; break;
    case 1:   /* aim at the target with the stick */
        if (p1 & 15) ++dir_bits_while_aiming;
        if (steer(0, 0, TARGET_X, TARGET_Y)) { reached_frame = frames - start_frame; ++step; }
        else if (frames - start_frame > 150) { CHECK(!"the crosshair reached the target"); ++step; }
        break;
    case 2: button(0, SDL_CONTROLLER_BUTTON_A, true); wait_until = (int)frames + 3; ++step; break;
    case 3:
        if (p1 & 16) ++fire_bit_while_firing;
        if ((int)frames < wait_until) break;
        {   /* the Phaser: the aim and the trigger; its sensor, TH an input, latches the target's column during a frame */
            int x, y; bool pressed;
            lightphaser_position(&x, &y, &pressed);
            CHECK(abs(x - TARGET_X) <= 1 && abs(y - TARGET_Y) <= 1);
            CHECK(pressed);
            lightphaser_control(0xFF, 0, 0);
            hlatch = lightphaser_hcounter(59736u);
            CHECK(hlatch == PHASER_OFFSET + x / 2);
        }
        button(0, SDL_CONTROLLER_BUTTON_A, false); ++step; break;
    case 4:
        phaser_reload_free = !rrhk_gun_button(0, SDL_CONTROLLER_BUTTON_Y) && !rrhk_gun_button(0, SDL_CONTROLLER_BUTTON_X);
        button(0, SDL_CONTROLLER_BUTTON_B, true); wait_until = (int)frames + 2; ++step; break;
    case 5:
        if ((int)frames < wait_until) break;
        { int x, y; bool pressed; lightphaser_position(&x, &y, &pressed); offscreen_shot = x == -1 && pressed; }
        button(0, SDL_CONTROLLER_BUTTON_B, false); ++step; break;
    case 6:   /* ten frames left at full travel, then ten with L1 held */
        gun1_before = g.x; axes(0, -32767, 0); wait_until = (int)frames + 10; ++step; break;
    case 7:
        if ((int)frames < wait_until) break;
        plain_moved = gun1_before - g.x; gun1_before = g.x;
        axes(0, 32767, 0); button(0, SDL_CONTROLLER_BUTTON_LEFTSHOULDER, true); wait_until = (int)frames + 10; ++step; break;
    case 8:
        if ((int)frames < wait_until) break;
        precise_moved = g.x - gun1_before;
        axes(0, 0, 0); button(0, SDL_CONTROLLER_BUTTON_LEFTSHOULDER, false); wait_until = (int)frames + 3; ++step; break;
    case 9:   /* the d-pad aims too */
        if ((int)frames < wait_until) break;
        gun1_before = g.y; button(0, SDL_CONTROLLER_BUTTON_DPAD_DOWN, true); wait_until = (int)frames + 10; ++step; break;
    case 10:
        if ((int)frames < wait_until) break;
        dpad_moved = g.y - gun1_before; button(0, SDL_CONTROLLER_BUTTON_DPAD_DOWN, false);
        ui->pointer_speed = 0; axes(0, 32767, 0); wait_until = (int)frames + 3; ++step; break;
    case 11:  /* Off: the stick is the pad word's directions again */
        if ((int)frames < wait_until) break;
        right_bit_when_off = (p1 & 8) != 0; axes(0, 0, 0); ++step; break;
    default: break;
    }
}

static void hold_key(SDL_Scancode key, bool down) { ((Uint8 *)SDL_GetKeyboardState(NULL))[key] = down; }
static void two_script(uint16_t p1, uint16_t p2) {
    RrhkUi *ui = rrhk_ui();
    switch (step) {
    case 0:   /* before anything aimed gun 2, no pad 2: player 2's key is its Start already, the gun aims at nothing */
        if (!wait_until) { ui->pads[1] = NULL; hold_key(SDL_SCANCODE_KP_7, true); wait_until = (int)frames + 2; }
        if ((int)frames < wait_until) break;
        CHECK(seen[1].start && seen[1].offscreen && !seen[1].fire && !seen[0].start);
        hold_key(SDL_SCANCODE_KP_7, false);
        ui->pads[0] = pad[0]; ui->pads[1] = pad[1]; start_frame = frames; ++step; break;
    case 1:   /* pad 2 aims gun 2 alone */
        if (steer(1, 1, 60, 150)) { gun2_x = ui->gun[1].x; ++step; }
        else if (frames - start_frame > 150) { CHECK(!"gun 2 reached its target"); ++step; }
        break;
    case 2:
        CHECK(calls[1] > 0 && seen[1].x == gun2_x && !seen[1].offscreen);
        /* two mice: the first click takes gun 1, the second gun 2 */
        rrhk_mice_event(101, "Mouse A", 0, 0, 1, 0);
        rrhk_mice_event(101, NULL, 0, 0, 0, 1);
        rrhk_mice_event(102, "Mouse B", 0, 0, 1, 0);
        rrhk_mice_event(102, NULL, 0, 0, 0, 1);
        ++step; break;
    case 3: gun1_before = ui->gun[0].x; gun2_x = ui->gun[1].x; rrhk_mice_event(101, NULL, 40, 0, 0, 0); ++step; break;
    case 4:
        mouse_moved = ui->gun[0].x - gun1_before; other_moved = ui->gun[1].x - gun2_x;
        /* the same 40 counts in half-pixel reports, as libinput gives a slow high-DPI mouse (G8 of the 28 Nov review) */
        gun1_mid = ui->gun[0].x;
        for (int i = 0; i < 80; ++i) rrhk_mice_event(101, NULL, 0.5, 0, 0, 0);
        rrhk_mice_event(102, NULL, 0, 0, 1, 0); ++step; break;
    case 5:
        fraction_moved = ui->gun[0].x - gun1_mid;
        mouse2_fire = ui->gun[1].fire && !ui->gun[0].fire;
        rrhk_mice_event(102, NULL, 0, 0, 0, 1);
        rrhk_mice_event(101, NULL, 0, 0, 2, 0); ++step; break;          /* the Justifier's right button: a shot off the screen */
    case 6:
        mouse_right_shot = seen[0].offscreen && seen[0].fire && !seen[0].aux && !ui->gun[1].offscreen;
        rrhk_mice_event(101, NULL, 0, 0, 0, 2);
        rrhk_mice_event(102, NULL, 4 * W, 0, 0, 0); ++step; break;      /* far past the right edge */
    case 7: mouse_past_edge = seen[1].offscreen; ++step; break;
    case 8:   /* back in by small moves: it comes in at the right edge (the margin is 1/8 of the width) */
        if (seen[1].offscreen && ++back_frames < 120) { rrhk_mice_event(102, NULL, -8, 0, 0, 0); break; }
        mouse_back = !seen[1].offscreen && seen[1].x > W * 3 / 4;
        ++step; break;
    case 9:   /* the side button of a gun's own mouse, as each platform gives it: a shot off the screen (2 December 2026: only the
               * left, right and middle buttons were read) */
        CHECK(rrhk_mice_raw_buttons(0x40, true) == 8 && rrhk_mice_raw_buttons(0x40, false) == 0 && rrhk_mice_raw_buttons(0x80, false) == 8);
        CHECK(rrhk_mice_raw_buttons(0x01 | 0x04 | 0x10, true) == 7 && rrhk_mice_raw_buttons(0x02 | 0x08 | 0x20, false) == 7);
        CHECK(rrhk_mice_raw_buttons(0x100 | 0x400, true) == 0);     /* the forward button and the wheel are nothing here */
        CHECK(rrhk_mice_x11_button(1) == 1 && rrhk_mice_x11_button(2) == 4 && rrhk_mice_x11_button(3) == 2 && rrhk_mice_x11_button(8) == 8 &&
              !rrhk_mice_x11_button(4) && !rrhk_mice_x11_button(9));
        rrhk_mice_event(102, NULL, 0, 0, rrhk_mice_raw_buttons(0x40, true), 0); ++step; break;
    case 10:
        mouse_side_shot = seen[1].offscreen && seen[1].fire && !seen[0].fire;
        rrhk_mice_event(102, NULL, 0, 0, 0, rrhk_mice_raw_buttons(0x80, false)); ++step; break;
    /* Start of a player 2 who has a mouse and no pad (30 December 2026: nothing gave it): that player's own key. Port 2's word stays unread. */
    case 11:
        CHECK(!seen[1].offscreen && !seen[1].fire && !seen[1].start);
        ui->pads[1] = NULL; hold_key(SDL_SCANCODE_KP_7, true); ++step; break;
    case 12:
        CHECK(seen[1].start && !seen[1].fire && !seen[1].offscreen && !seen[0].start && !p1 && !p2);
        CHECK(rrhk_pointer_local(1, 0, frames).start);
        rrhk_session_on = true;           /* a match: this PC reads its one player, player 1 here; player 2's key gives nothing, asked for either gun */
        CHECK(!rrhk_pointer_local(0, 0, frames).start && !rrhk_pointer_local(1, 0, frames).start);
        rrhk_session_on = false;
        rrhk_hide_key(SDL_SCANCODE_KP_7); ++step; break;                /* pressed for a menu: not the gun's until let go */
    case 13: CHECK(!seen[1].start); hold_key(SDL_SCANCODE_KP_7, false); hold_key(SDL_SCANCODE_RETURN, true); ++step; break;
    case 14:  /* each player's key is that player's */
        CHECK(seen[0].start && !seen[1].start && p1 == 32 && !p2);
        hold_key(SDL_SCANCODE_RETURN, false); ui->pads[1] = pad[1]; button(1, SDL_CONTROLLER_BUTTON_START, true); wait_until = (int)frames + 3; ++step; break;
    case 15:  /* the pad's Start as before */
        if ((int)frames < wait_until) break;
        CHECK(seen[1].start && !seen[0].start); button(1, SDL_CONTROLLER_BUTTON_START, false); rrhk_mice_removed(102); ++step; break;
    case 16:  /* gun 2's mouse unplugged: gun 1 back on the system mouse (offscreen in a hidden window), gun 2 waits for pad 2 */
        unplug_source = ui->gun[0].offscreen && ui->gun[1].offscreen;
        {   /* the system's pointer aims gun 1 now: a mouse has its crosshair, a finger (SDL gives it as that pointer) has none */
            const bool touched = rrhk_touched;
            rrhk_touched = false; CHECK(rrhk_reticle_shown(0));
            ui->pointer_shape = 2; CHECK(!rrhk_reticle_shown(0)); ui->pointer_shape = 0;
            rrhk_touched = true; CHECK(!rrhk_reticle_shown(0));
            const RrhkPointer mine = {.x = 7, .y = 9};       /* a match, this seat holds gun 2: its own crosshair goes, the other player's stays */
            rrhk_session_on = true; rrhk_pointer_show(1, &mine); CHECK(!rrhk_reticle_shown(1) && rrhk_reticle_shown(0));
            rrhk_pointer_show(1, NULL); CHECK(rrhk_reticle_shown(1)); rrhk_session_on = false;
            rrhk_touched = touched;
        }
        ++step; break;
    default: break;
    }
}

static void reload_script(uint16_t p1) {
    RrhkUi *ui = rrhk_ui();
    switch (step) {
    case 0:   /* the gun is an option: aiming starts Off, the stick is the pad word's */
        optional_off = ui->pointer_speed == 0 && !rrhk_gun_pad(0);
        ui->pads[0] = pad[0]; axes(0, 32767, 0); wait_until = (int)frames + 3; ++step; break;
    case 1:
        if ((int)frames < wait_until) break;
        stick_in_word = (p1 & 8) != 0;
        axes(0, 0, 0); ui->pointer_speed = 5; button(0, SDL_CONTROLLER_BUTTON_B, true); wait_until = (int)frames + 3; ++step; break;
    case 2:   /* B: the gun's own second button, on the picture */
        if ((int)frames < wait_until) break;
        aux_kept = seen[0].aux && !seen[0].offscreen && !seen[0].fire;
        button(0, SDL_CONTROLLER_BUTTON_B, false); button(0, SDL_CONTROLLER_BUTTON_Y, true); wait_until = (int)frames + 3; ++step; break;
    case 3:   /* Y: the shot off the screen, the trigger pulled off the picture; the gun holds Y */
        if ((int)frames < wait_until) break;
        reload_shot = seen[0].offscreen && seen[0].fire && seen[0].x == -1;
        reload_taken = rrhk_gun_button(0, SDL_CONTROLLER_BUTTON_Y);
        rrhk_touched = true; CHECK(rrhk_reticle_shown(0)); rrhk_touched = false;      /* a pad aims, the screen's own too: its crosshair is needed */
        button(0, SDL_CONTROLLER_BUTTON_Y, false); ++step; break;
    case 4: {   /* a match (G5 of the 28 Nov review): the reticle at this seat's own aim, the machine at the RUN's */
        const RrhkPointer run = {.x = 10, .y = 20}, mine = {.x = 7, .y = 9};
        rrhk_pointer_apply(0, run);
        rrhk_pointer_show(0, &mine);
        const RrhkPointer drawn = rrhk_pointer_reticle(0);
        shown_mine = drawn.x == 7 && drawn.y == 9 && seen[0].x == 10 && seen[0].y == 20 && ui->gun[0].x == 10;
        rrhk_pointer_show(0, NULL);
        shown_back = rrhk_pointer_reticle(0).x == 10 && rrhk_pointer_reticle(0).y == 20;
        rrhk_pointer_show(0, &mine); ++step; break;
    }
    case 5: {   /* the next frame is played alone: its sample shows the gun's own pointer again */
        const RrhkPointer drawn = rrhk_pointer_reticle(0);
        shown_dropped = drawn.x == ui->gun[0].x && drawn.y == ui->gun[0].y && drawn.offscreen == ui->gun[0].offscreen &&
                        !(drawn.x == 7 && drawn.y == 9);
        ++step; break;
    }
    default: break;
    }
}

static void choice_script(uint16_t p1, uint16_t p2) {
    static int called, until;
    RrhkUi *ui = rrhk_ui();
    if ((int)frames < until) return;
    until = (int)frames + 4;
    switch (step++) {
    case 0:   /* the gun in port 1: the stick aims, A is its trigger, port 2 is not read */
        ui->pads[0] = pad[0]; ui->pads[1] = pad[1];
        axes(0, 32767, 0); button(0, SDL_CONTROLLER_BUTTON_A, true); button(1, SDL_CONTROLLER_BUTTON_A, true); break;
    case 1:
        CHECK(rrhk_gun_plugged() && rrhk_gun_pad(0) && rrhk_machine_page(0) == &rrhk_pointer_page);
        CHECK(p1 == 0 && p2 == 0 && seen[0].fire && calls[0] > 0);
        gun_in = false; break;
    case 2: called = calls[0]; break;
    case 3:   /* the pad in port 1: no gun at all */
        CHECK(!rrhk_gun_plugged() && !rrhk_gun_pad(0) && !rrhk_gun_button(0, SDL_CONTROLLER_BUTTON_A) && !rrhk_machine_page(0));
        CHECK(p1 == (8 | 16) && p2 == 16 && calls[0] == called);
        ui->fullscreen = 1; ui->border = 2; CHECK(rrhk_border_room(1000) == 0);        /* nor the border of a camera gun */
        axes(0, 0, 0); button(0, SDL_CONTROLLER_BUTTON_A, false); gun_in = true; break;
    case 4:
        CHECK(rrhk_border_room(1000) > 0);                                             /* the gun is taken up again: the pad's aim before is forgotten */
        ui->fullscreen = 0; ui->border = 0;
        CHECK(p1 == 0 && p2 == 0 && calls[0] > called && rrhk_machine_page(0) == &rrhk_pointer_page); break;
    default: break;
    }
}

/* Three guns (Laser Ghost): pad 3's stick aims gun 3 alone and its A is its trigger, kept from its word; a mouse takes gun 1 or 2, never 3. */
static void three_script(void) {
    static int at[3], until;
    if ((int)frames < until) return;
    until = (int)frames + 6;
    switch (step++) {
    case 0: for (int g = 0; g < 3; ++g) { CHECK(rrhk_gun_pad(g)); button(g, SDL_CONTROLLER_BUTTON_X, true); } break;      /* each pad takes its gun up */
    case 1: for (int g = 0; g < 3; ++g) { button(g, SDL_CONTROLLER_BUTTON_X, false); CHECK(!seen[g].offscreen); at[g] = seen[g].x; } axes(2, 32767, 0); break;
    case 2: CHECK(seen[2].x > at[2] + 5 && seen[0].x == at[0] && seen[1].x == at[1] && rrhk_pad_word(2, frames) == 0);
        axes(2, 0, 0); button(2, SDL_CONTROLLER_BUTTON_A, true); break;
    case 3: CHECK(seen[2].fire && !seen[0].fire && !seen[1].fire && rrhk_pad_word(2, frames) == 0);
        button(2, SDL_CONTROLLER_BUTTON_A, false); button(2, SDL_CONTROLLER_BUTTON_START, true); break;
    case 4: CHECK(!seen[2].fire && seen[2].start && rrhk_pad_word(2, frames) == 32); button(2, SDL_CONTROLLER_BUTTON_START, false);
        for (int d = 401; d < 404; ++d) { rrhk_mice_event(d, "Mouse", 0, 0, 1, 0); rrhk_mice_event(d, NULL, 0, 0, 0, 1); }
        at[2] = seen[2].x; rrhk_mice_event(403, NULL, 40, 0, 0, 0); break;
    case 5: CHECK(seen[2].x == at[2] && calls[2] > 20); button(2, SDL_CONTROLLER_BUTTON_A, true); button(2, SDL_CONTROLLER_BUTTON_START, true); break;
    /* D54 (the fourth review's R2): the screen-mode question ends with the trigger and Start held (they answered it): neither is
     * the gun's until let go, then a fresh press is */
    case 6: CHECK(seen[2].fire && seen[2].start); rrhk_pad_hide_held(2); break;
    case 7: CHECK(!seen[2].fire && !seen[2].start); button(2, SDL_CONTROLLER_BUTTON_A, false); button(2, SDL_CONTROLLER_BUTTON_START, false); break;
    case 8: CHECK(!seen[2].fire && !seen[2].start); button(2, SDL_CONTROLLER_BUTTON_A, true); button(2, SDL_CONTROLLER_BUTTON_START, true); break;
    case 9: CHECK(seen[2].fire && seen[2].start); button(2, SDL_CONTROLLER_BUTTON_A, false); button(2, SDL_CONTROLLER_BUTTON_START, false);
        /* and the mouse's: a button down when the question ended is no one's until released */
        rrhk_mouse_hide(SDL_BUTTON_LMASK);
        CHECK(rrhk_mouse_shown(SDL_BUTTON_LMASK | SDL_BUTTON_RMASK) == SDL_BUTTON_RMASK);
        CHECK(rrhk_mouse_shown(0) == 0 && rrhk_mouse_shown(SDL_BUTTON_LMASK) == SDL_BUTTON_LMASK);
        break;
    default: break;
    }
}

/* Two real guns: devices that report where they point (2 December 2026). Each aims there at once, from any earlier place, with no
 * drift after hundreds of reports, on a screen of its own or over the whole desktop; off the picture is off the screen, the trigger
 * pulled; an ordinary mouse beside a gun keeps its motion. `desktop` is made around the window, as a screen of 1600 x 900 at the
 * right of a primary one. */
static bool absolute;
static int size_kept[3], size_at[2], size_part, size_wait;
static void absolute_script(void) {
    RrhkUi *ui = rrhk_ui();
    SDL_Window *window = rrhk_window();
    SDL_Renderer *renderer = SDL_GetRenderer(window);
    const SDL_Rect dst = rrhk_game_rect(renderer);
    int left = 0, top = 0;
    SDL_GetWindowPosition(window, &left, &top);
    /* the window's pixels are the renderer's under the offscreen driver: the centre of a picture pixel on the desktop */
    const int px = left + dst.x + (int)((40 + 0.5) * dst.w / W), py = top + dst.y + (int)((30 + 0.5) * dst.h / H);
    RrhkRawMouse r = {.flags = 1, .primary = {left - 100, top - 100, 1600, 900}, .desktop = {left - 1700, top - 300, 3200, 1400}};
    switch (step) {
    case 0:
        rrhk_mice_raw(201, "Gun A", &(RrhkRawMouse){.flags = 1, .buttons = 1, .x = 100, .y = 100, .primary = r.primary, .desktop = r.desktop});
        rrhk_mice_raw(201, NULL, &(RrhkRawMouse){.buttons = 2});        /* a release alone, without a position: the gun stays a gun */
        rrhk_mice_raw(202, "Gun B", &(RrhkRawMouse){.flags = 1, .buttons = 1, .x = 60000, .y = 60000, .primary = r.primary, .desktop = r.desktop});
        rrhk_mice_raw(202, NULL, &(RrhkRawMouse){.buttons = 2});
        ++step; break;
    case 1:   /* a thousand reports all over, then the target: no drift */
        for (int i = 0; i < 1000; ++i) {
            r.x = (long)(i * 7919 % 65536); r.y = (long)(i * 104729 % 65536);
            rrhk_mice_raw(201, NULL, &r);
        }
        r.x = (long)((px + 0.5 - r.primary.x) * 65535 / r.primary.w); r.y = (long)((py + 0.5 - r.primary.y) * 65535 / r.primary.h);
        rrhk_mice_raw(201, NULL, &r);
        r.flags = 3;                                                     /* the other one over the whole desktop, at the same place */
        r.x = (long)((px + 0.5 - r.desktop.x) * 65535 / r.desktop.w); r.y = (long)((py + 0.5 - r.desktop.y) * 65535 / r.desktop.h);
        rrhk_mice_raw(202, NULL, &r);
        ++step; break;
    case 2:
        for (int g = 0; g < 2; ++g) {
            CHECK(abs(ui->gun[g].x - 40) <= 1 && abs(ui->gun[g].y - 30) <= 1 && !ui->gun[g].offscreen && !ui->gun[g].fire);
            CHECK(abs(seen[g].x - 40) <= 1 && abs(seen[g].y - 30) <= 1);
        }
        r.x = 0; r.y = 0; r.buttons = 1;                                 /* outside the window, the trigger pulled */
        rrhk_mice_raw(201, NULL, &r); ++step; break;
    case 3:
        CHECK(seen[0].offscreen && seen[0].fire && seen[0].x == -1 && !seen[1].offscreen && !seen[1].fire);
        rrhk_mice_raw(201, NULL, &(RrhkRawMouse){.buttons = 2});
        rrhk_mice_removed(202);
        rrhk_mice_event(203, "Mouse C", 0, 0, 1, 0); rrhk_mice_event(203, NULL, 0, 0, 0, 1);      /* an ordinary mouse takes gun 2 */
        ++step; break;
    case 4: gun2_x = ui->gun[1].x; rrhk_mice_event(203, NULL, 20, 0, 0, 0); ++step; break;
    case 5: {   /* X11: positions between the axis's limits, over the desktop; an axis left out stays; motions stay motions */
        CHECK(ui->gun[1].x > gun2_x && ui->gun[0].offscreen);
        RrhkXiMotion x = {.absolute = true, .has = {true, true}, .min = {0, 0}, .max = {4096, 4096}, .desktop = r.desktop};
        x.value[0] = (px + 0.5 - r.desktop.x) * 4096 / r.desktop.w; x.value[1] = (py + 0.5 - r.desktop.y) * 4096 / r.desktop.h;
        rrhk_mice_x11_motion(201, NULL, &x);
        x.has[0] = false; x.value[0] = 0;
        rrhk_mice_x11_motion(201, NULL, &x);
        gun2_x = ui->gun[1].x;
        rrhk_mice_x11_motion(203, NULL, &(RrhkXiMotion){.has = {true, false}, .value = {-20, 0}});
        ++step; break;
    }
    case 6:
        CHECK(abs(ui->gun[0].x - 40) <= 1 && abs(ui->gun[0].y - 30) <= 1 && !ui->gun[0].offscreen);
        CHECK(ui->gun[1].x < gun2_x);
        gun2_x = ui->gun[1].x;
        /* X11 positions without limits: only their difference is known, so a motion; the first one moves nothing */
        rrhk_mice_x11_motion(203, NULL, &(RrhkXiMotion){.absolute = true, .has = {true, true}, .value = {5000, 5000}});
        ++step; break;
    case 7:
        CHECK(ui->gun[1].x == gun2_x);
        rrhk_mice_x11_motion(203, NULL, &(RrhkXiMotion){.absolute = true, .has = {true, false}, .value = {5040, 0}});
        ++step; break;
    case 8: CHECK(ui->gun[1].x > gun2_x && ui->gun[1].x < W); ++step; break;
    /* D65, D41: at another size of the picture, with the border of a camera gun. What the border and its black margin cover is off
     * the screen (the reload), what is inside them is aimed at as drawn, by a gun, a mouse and the pad. */
    case 9:
        size_kept[0] = ui->border; size_kept[1] = ui->fullscreen; size_kept[2] = ui->pointer_speed;
        ui->border = 3; ui->fullscreen = 2; ui->fit_w[1] = ui->fit_h[1] = 150; ++step; break;
    case 10: case 11: case 12: case 13: {     /* on the border, in its margin, just inside, then under 100 % beside the picture */
        int w, h;
        SDL_GetRendererOutputSize(renderer, &w, &h);
        const int room = rrhk_border_room(h), t = h * 30 / 1000, k = step - 10;
        CHECK(room > t + 2 && (k == 3 || (dst.x < 0 && dst.y < 0 && dst.x + dst.w > w && dst.y + dst.h > h)));
        size_at[0] = k == 0 ? 1 : k == 1 ? (t + room) / 2 : k == 2 ? room + 6 : dst.x - 4; size_at[1] = h / 2;
        CHECK(rrhk_picture_seen(renderer, size_at[0], size_at[1]) == (k == 2));                /* the system mouse */
        CHECK(rrhk_picture_seen(renderer, w - 1 - size_at[0], size_at[1]) == (k == 2));
        CHECK(rrhk_picture_seen(renderer, w / 2, k == 0 ? 1 : h / 2) == (k != 0));
        r.x = (long)((left + size_at[0] + 0.5 - r.primary.x) * 65535 / r.primary.w); r.y = (long)((top + size_at[1] + 0.5 - r.primary.y) * 65535 / r.primary.h);
        r.buttons = 1;
        rrhk_mice_raw(201, NULL, &r); size_part = k; step = 14; break;
    }
    case 14:
        CHECK(seen[0].fire && seen[0].offscreen == (size_part != 2));
        if (size_part == 2) CHECK(abs(seen[0].x - (size_at[0] - dst.x) * W / dst.w) <= 1 && abs(seen[0].y - H / 2) <= 1);
        rrhk_mice_raw(201, NULL, &(RrhkRawMouse){.buttons = 2});
        if (size_part == 2) ui->fit_w[1] = ui->fit_h[1] = 80;
        if (size_part < 3) { step = 11 + size_part; break; }
        ui->fit_w[1] = ui->fit_h[1] = 150;
        rrhk_mice_event(203, NULL, -20000, 0, 0, 0); ++step; break;             /* an ordinary mouse, far past the border */
    case 15: CHECK(seen[1].offscreen); rrhk_mice_event(203, NULL, dst.w / 6, dst.h / 4, 0, 0); ++step; break;
    case 16: CHECK(!seen[1].offscreen); size_wait = 0; axes(0, -32767, 0); ++step; break;    /* and back with a short move; then the pad */
    case 17:
        if (++size_wait < 90) break;
        {
            const int at = dst.x + (int)((seen[0].x + 0.5) * dst.w / W);
            CHECK(!seen[0].offscreen && rrhk_picture_seen(renderer, at + dst.w / W, size_at[1]) && !rrhk_picture_seen(renderer, at - 2 * dst.w / W, size_at[1]));
        }
        axes(0, 0, 0);
        ui->border = size_kept[0]; ui->fullscreen = size_kept[1]; ui->pointer_speed = size_kept[2]; ui->fit_w[1] = ui->fit_h[1] = 100; ++step; break;
    default: break;
    }
}

/* The border of a camera gun (D41): none in a window; in each fullscreen mode a closed frame of one colour at the output's edges, the
 * picture inside it with black between, the same over a menu; Off gives the former place back. Read from the presented frame. */
static bool border;
static int border_menu, border_wait;
static RrhkMachine machine;
#include "motion.inc"

/* "light" (D61, rrhk_light.inc): a pad's light, this run's choice forced to Dim orange. Pad 1 has a light (SDL's virtual SetLED, counted
 * here): the kit sets it once as it opens the pad, never again each frame; Off sends 0,0,0; « Leave as it is » sends nothing, neither to
 * the pads open nor to one plugged then (a DualShock 4 stand-in without a light: SDL refuses, the log says it waits for the full mode);
 * Dim orange again lights them; a pad of Steam Input (vendor 0x28DE) is never sent a colour. The Bluetooth hint follows the choice. */
static bool light_case;
typedef struct { int calls; Uint8 rgb[3]; } LightSeen;
static LightSeen light_seen[2];
static int SDLCALL record_light(void *userdata, Uint8 red, Uint8 green, Uint8 blue) {
    LightSeen *seen = userdata;
    ++seen->calls; seen->rgb[0] = red; seen->rgb[1] = green; seen->rgb[2] = blue;
    return 0;
}
static void plug_light(int k, Uint16 vendor, Uint16 product, LightSeen *seen) {
    SDL_VirtualJoystickDesc desc;
    SDL_zero(desc);
    desc.version = SDL_VIRTUAL_JOYSTICK_DESC_VERSION;
    desc.type = SDL_JOYSTICK_TYPE_GAMECONTROLLER;
    desc.naxes = SDL_CONTROLLER_AXIS_MAX; desc.nbuttons = SDL_CONTROLLER_BUTTON_MAX;
    desc.vendor_id = vendor; desc.product_id = product;
    desc.name = seen ? "Light pad" : "Unlit pad";
    desc.userdata = seen;
    if (seen) desc.SetLED = record_light;
    const int index = SDL_JoystickAttachVirtualEx(&desc);
    CHECK(index >= 0);
    if (index < 0) return;
    pad[k] = SDL_GameControllerOpen(index);
    stick[k] = pad[k] ? SDL_GameControllerGetJoystick(pad[k]) : NULL;
    CHECK(pad[k] != NULL);
}
static bool lit(const LightSeen *seen, int r, int g, int b) { return seen->rgb[0] == r && seen->rgb[1] == g && seen->rgb[2] == b; }
static bool hint_on(void) { const char *hint = SDL_GetHint(SDL_HINT_JOYSTICK_HIDAPI_PS4_RUMBLE); return hint && !strcmp(hint, "1"); }

static void light_script(void) {
    RrhkUi *ui = rrhk_ui();
    switch (step) {
    case 0:   /* opened by the kit at the start: lit once, the Bluetooth hint asked */
        if (!wait_frames(2)) break;
        CHECK(ui->pads[0] != NULL);
        CHECK(light_seen[0].calls == 1 && lit(&light_seen[0], 13, 4, 0));
        CHECK(hint_on() && rrhk_pad_light_full());
        CHECK(!strcmp(rrhk_pad_light_value(), "Dim orange"));
        ++step; break;
    case 1:   /* thirty frames on: never sent again; then Off */
        if (!wait_frames(30)) break;
        CHECK(light_seen[0].calls == 1);
        rrhk_pad_light_cycle();
        CHECK(light_seen[0].calls == 2 && lit(&light_seen[0], 0, 0, 0));
        CHECK(!strcmp(rrhk_pad_light_value(), "Off"));
        ++step; break;
    case 2:   /* Leave as it is: nothing sent; a DualShock 4 stand-in plugged now is opened and left alone */
        rrhk_pad_light_cycle();
        CHECK(light_seen[0].calls == 2 && !rrhk_pad_light_full());
        CHECK(!strcmp(rrhk_pad_light_value(), "Leave as it is"));
        plug_light(1, 0x054C, 0x09CC, NULL);
        ++step; break;
    case 3:
        if (!wait_frames(3)) break;
        CHECK(ui->pads[1] != NULL && SDL_GameControllerGetType(ui->pads[1]) == SDL_CONTROLLER_TYPE_PS4);
        CHECK(light_seen[0].calls == 2);
        CHECK(!hint_on());                                   /* the frame's sync no longer asks for the full mode */
        rrhk_pad_light_cycle();                              /* Dim orange again: the pads open now take it */
        CHECK(light_seen[0].calls == 3 && lit(&light_seen[0], 13, 4, 0));
        CHECK(hint_on());
        ++step; break;
    case 4:   /* the stand-in goes; a pad of Steam Input takes its place */
        if (!wait_frames(2)) break;
        detach(1);
        plug_light(1, 0x28DE, 0x11FF, &light_seen[1]);
        ++step; break;
    case 5:
        if (!wait_frames(3)) break;
        CHECK(ui->pads[1] != NULL);
        CHECK(light_seen[1].calls == 0 && light_seen[0].calls == 3);
        ++step; break;
    default: break;
    }
}
/* "geometry" (7 December 2026, the same rules on every gun machine): a degree of the gyro and a swipe of the touchpad move the same
 * distance on the screen across and down, and the reticle is the same size on the screen, for a 2D machine with square pixels (a
 * Master System, 256 x 192), one without (the NES, 256 x 240), a high-resolution one (640 x 480) and a 3D one (a PlayStation's 320 x 240
 * aim, its picture drawn at 4x), each on a 16:9 screen with bars, in a 4:3 window and stretched. */
static bool geometry_case;

/* "flash" (D64, rrhk_flash.inc): what the player is shown when the machine draws a gun's flash, the pixel read from each presented frame.
 * One white frame after the trigger, and black / black with a white box / black after its release (Duck Hunt), are not shown: the last normal
 * picture is, and the machine's own stays white. A white frame without a shot, a coloured one after a shot (« you are hit »), a white that
 * lasts (an explosion: from its ninth frame) and everything once the row says Shown are shown. */
enum { NORMAL = 0xFF305070, ORANGE = 0xFFFF6000, WHITE = 0xFFFFFFFF, BLACK = 0xFF000000, FLASH_FRAMES = 200 };
static bool flash_case, flash_read;
static uint32_t flash_made[FLASH_FRAMES], flash_seen[FLASH_FRAMES];
static void flash_script(void) {
    RrhkUi *ui = rrhk_ui();
    const int f = (int)frames;
    if (f >= FLASH_FRAMES) return;
    if (!f) { ui->pads[0] = pad[0]; CHECK(ui->hide_flash); }                 /* the default: hidden */
    if (f == 20 || f == 80 || f == 120 || f == 144 || f == 180) button(0, SDL_CONTROLLER_BUTTON_A, true);
    if (f == 24 || f == 84 || f == 124 || f == 148 || f == 184) button(0, SDL_CONTROLLER_BUTTON_A, false);
    if (f == 140) ui->hide_flash = 0;
    if (f == 160) ui->hide_flash = 1;
    uint32_t color = NORMAL + (uint32_t)(f & 7);                               /* the game moves: each normal frame is its own */
    const bool box = f == 28;
    if (f == 30) color = 0xFF60A0FF;                                           /* Duck Hunt's sky alone, then the whole picture */
    if (f == 22) color = 0xFFAAAAAA;                                           /* a Master System's grey flash (Space Gun) */
    if (f == 60 || (f >= 86 && f < 106) || f == 146) color = WHITE;
    if (f >= 27 && f <= 29) color = BLACK;
    if (f == 122) color = ORANGE;
    if (f >= 165) color = f == 182 ? WHITE : BLACK;                            /* a black scene of the game's own, and a flash on it */
    const bool own = color == NORMAL + (uint32_t)(f & 7);                    /* a game's picture has more than one colour */
    for (int i = 0; i < W * H; ++i) picture[i] = own && i % W >= W / 2 ? color ^ 0x00204000u : color;
    if (box) for (int y = 40; y < 60; ++y) for (int x = 200; x < 220; ++x) picture[y * W + x] = WHITE;
    flash_made[f] = color; flash_read = true;
}
static void flash_present(SDL_Renderer *renderer) {
    const int f = (int)frames - 1;                                           /* run_frame has counted it */
    if (!flash_read || f < 0 || f >= FLASH_FRAMES) return;
    flash_read = false;
    const SDL_Rect at = rrhk_game_rect(renderer), one = {at.x + at.w / 16, at.y + at.h / 16, 1, 1};
    CHECK(SDL_RenderReadPixels(renderer, &one, SDL_PIXELFORMAT_ARGB8888, &flash_seen[f], 4) == 0);
    flash_seen[f] |= 0xFF000000u;
    CHECK(picture[0] == flash_made[f]);                                    /* the machine's own picture is never written */
}
static void flash_checks(void) {
    for (int f = 10; f < 22; ++f) CHECK(flash_seen[f] == flash_made[f]);
    CHECK(flash_seen[22] == flash_made[21] && flash_seen[23] == flash_made[23]);     /* one white frame: the one before again */
    for (int f = 27; f <= 29; ++f) CHECK(flash_seen[f] == flash_made[26]);          /* black, its white box, black, after the release */
    CHECK(flash_seen[30] == flash_made[26] && flash_seen[31] == flash_made[26]);    /* the background alone, and the picture not yet whole */
    CHECK(flash_seen[32] == flash_made[32]);
    CHECK(flash_seen[60] == WHITE);                                         /* no shot: shown */
    for (int f = 86; f < 106; ++f) CHECK(flash_seen[f] == (f <= 93 ? flash_made[85] : WHITE));      /* a white that lasts: eight frames late */
    CHECK(flash_seen[122] == ORANGE);                                       /* a hit's colour */
    for (int f = 165; f < FLASH_FRAMES - 1; ++f) CHECK(flash_seen[f] == BLACK);
    CHECK(flash_seen[146] == WHITE);                                        /* the row on Shown */
}
static void geometry_checks(void) {
    static const int machines[][2] = {{256, 192}, {256, 240}, {640, 480}, {320, 240}};
    static const SDL_Rect shown[] = {{240, 0, 1440, 1080}, {0, 0, 1024, 768}, {0, 0, 1920, 1080}};
    for (size_t a = 0; a < sizeof machines / sizeof machines[0]; ++a)
        for (size_t s = 0; s < sizeof shown / sizeof shown[0]; ++s) {
            const int w = machines[a][0], h = machines[a][1];
            const SDL_Rect *rect = &shown[s];
            double dx, dy;
            rrhk_motion_to_picture(0.01, 0.01, 0, 0, w, h, rect, &dx, &dy);          /* a gyro's 0.57 degree both ways */
            const double across = dx * rect->w / w, down = dy * rect->h / h;     /* on the screen */
            CHECK(SDL_fabs(across - down) < 1e-9);
            CHECK(SDL_fabs(down - 0.01 / 0.262 * rect->h) < 1e-6);
            rrhk_motion_to_picture(0, 0, 0.1, 0.1, w, h, rect, &dx, &dy);            /* a tenth of the touchpad both ways */
            CHECK(SDL_fabs(dx * rect->w / w - dy * rect->h / h) < 1e-9);
        }
    int arm, width;
    rrhk_reticle_size(3, 1080, &arm, &width); CHECK(arm == 24 && width == 3);    /* the default: 2.2 % of the height */
    rrhk_reticle_size(3, 720, &arm, &width); CHECK(arm == 16 && width == 2);
    rrhk_reticle_size(1, 1080, &arm, &width); CHECK(arm == 8 && width == 2);
    rrhk_reticle_size(12, 1080, &arm, &width); CHECK(arm == 96 && width == 12);
    rrhk_reticle_size(1, 200, &arm, &width); CHECK(arm == 1 && width == 1);      /* below 3 pixels long: 1 wide */
    rrhk_reticle_size(1, 400, &arm, &width); CHECK(arm == 3 && width == 2);      /* from 3 pixels long: 2 wide (Arthur) */
}
static uint32_t drawn[2048 * 2048];
static bool frame_at(SDL_Renderer *renderer, int *w, int *h) {
    SDL_GetRendererOutputSize(renderer, w, h);
    return *w <= 2048 && *h <= 2048 && SDL_RenderReadPixels(renderer, NULL, SDL_PIXELFORMAT_ARGB8888, drawn, *w * 4) == 0;
}
static void border_tick(SDL_Renderer *renderer) {
    RrhkUi *ui = rrhk_ui();
    static SDL_Rect plain[4];
    static int mode;
    int w, h;
    if (flash_case) { flash_present(renderer); return; }
    if (pictures) { pictures_tick(renderer); return; }
    if (motion_case) { motion_present(); return; }
    if (!border) return;
    switch (step) {
    case 0:
        for (int i = 0; i < W * H; ++i) picture[i] = 0xFF8040C0u;
        ui->pointer_shape = 2;                                            /* the reticle hidden: the picture is one colour */
        CHECK(!ui->border);
        for (mode = 0; mode < 4; ++mode) { ui->fullscreen = mode; plain[mode] = rrhk_game_rect(renderer); }
        mode = 0; ui->fullscreen = 0; ui->border = 3; ++step; break;
    case 1:   /* in a window: as without it */
        if (!frame_at(renderer, &w, &h)) { CHECK(!"read"); step = 99; break; }
        { const SDL_Rect now = rrhk_game_rect(renderer); CHECK(SDL_RectEquals(&now, &plain[0]) && !rrhk_border_room(h)); }
        ui->fullscreen = ++mode; ++step; break;
    case 2: ++step; break;                                                /* a frame in the new mode */
    case 3: {
        if (!frame_at(renderer, &w, &h)) { CHECK(!"read"); step = 99; break; }
        const SDL_Rect now = rrhk_game_rect(renderer);
        const int room = rrhk_border_room(h), t = h * 30 / 1000;
        int edge = 0, inside = 0, gap = 0;         /* inside: the upper half, the start notices are drawn lower */
        CHECK(room > t && now.x >= room && now.y >= room && now.x + now.w <= w - room && now.y + now.h <= h - room && now.w > 0);
        for (int y = 0; y < h; ++y) for (int x = 0; x < w; ++x) {
            const uint32_t c = drawn[y * w + x] & 0xFFFFFFu;
            if (x < t || y < t || x >= w - t || y >= h - t) { if (c != 0xFFFFFFu) ++edge; }
            else if (x < room || y < room || x >= w - room || y >= h - room) { if (c) ++gap; }
            else if (!border_menu && x > now.x && y > now.y && x < now.x + now.w - 1 && y < now.y + now.h / 2 && c != 0x8040C0u) ++inside;
        }
        CHECK(edge == 0); CHECK(gap == 0 || border_menu); CHECK(inside == 0);
        if (!border_menu) { border_menu = 1; ui->menu = RRHK_MENU_QUIT; step = 2; break; }
        border_menu = 0; ui->menu = 0;
        if (mode < 3) { ui->fullscreen = ++mode; step = 2; break; }
        ui->border = 0; ++step; break;
    }
    case 4: { const SDL_Rect now = rrhk_game_rect(renderer); CHECK(SDL_RectEquals(&now, &plain[3])); ui->border = 3; border_wait = 0; axes(0, 32767, 0); ++step; break; }
    /* Set, it is drawn whatever aims (Arthur, 7 December 2026): while the pad aims, and in a game whose gun is an option while player 1
     * plays with the pad. Until then it went away in both. */
    case 5:
        if (++border_wait < 4) break;
        CHECK(rrhk_border_room(1000) > 0); axes(0, 0, 0);                              /* the pad aims: the border stays */
        machine.pointer_optional = true; ui->pointer_speed = 0; border_wait = 0; ++step; break;
    case 6: if (++border_wait < 4) break; CHECK(rrhk_border_room(1000) > 0); button(0, SDL_CONTROLLER_BUTTON_A, true); border_wait = 0; ++step; break;
    case 7:
        if (++border_wait < 4) break;
        CHECK(rrhk_border_room(1000) > 0); button(0, SDL_CONTROLLER_BUTTON_A, false);  /* the pad plays the game: it stays */
        border_wait = 0; ++step; break;
    case 8: ++step; break;
    case 9:
        machine.pointer_optional = false; ui->pointer_speed = 5;
        ui->border = 0; ui->fullscreen = 0; ++step; break;
    case 10:  /* the page: thirteen rows at most, all reached, the choice kept in the base file */
        ui->menu = RRHK_MENU_PAGE; ui->row = 0;
        rrhk_pointer_page.key(ui, SDL_SCANCODE_UP); rrhk_pointer_page.key(ui, SDL_SCANCODE_RETURN);       /* the last row: the border */
        CHECK(ui->border == 1);
        rrhk_pointer_page.key(ui, SDL_SCANCODE_DOWN); rrhk_pointer_page.key(ui, SDL_SCANCODE_RETURN);     /* its colour, the new last row */
        CHECK(ui->border_color == 1);
        ++step; break;
    case 11: ui->menu = 0; ++step; break;
    default: break;
    }
}

static bool run_frame(uint16_t p1, uint16_t p2) {
    last_p1 = p1;
    if (light_case) { light_script(); ++frames; return true; }
    if (flash_case) { flash_script(); ++frames; return true; }
    if (geometry_case) { if (!step) { geometry_checks(); step = 1; } ++frames; return true; }
    if (choice) { choice_script(p1, p2); ++frames; return true; }
    if (three) { three_script(); ++frames; return true; }
    if (motion_case) {
        if (lone) lone_script(); else if (mouse_case) mouse_script(); else if (bluetooth) bluetooth_script(); else if (motion_optional) optional_script();
        else if (motion_two) gyro2_script(); else if (!pictures) gyro_script();
        ++frames; return true;
    }
    if (border) { ++frames; return true; }
    if (absolute) { absolute_script(); ++frames; return true; }
    if (two) two_script(p1, p2); else if (reload) reload_script(p1); else phaser_script(p1);
    ++frames;
    return true;
}

static RrhkMachine machine = {
    .ini_section = L"Guns", .console_name = "Gun test", .table_players = 2, .players = players,
    .actions = actions, .action_count = ACTIONS, .up = A_UP, .down = A_DOWN, .left = A_LEFT, .right = A_RIGHT, .start = A_START,
    .max_width = W, .max_height = H, .frame_seconds = 1.0 / 60.0,
    .pointer = RRHK_POINTER_PHASER, .pointer_keeps_player2 = true, .pointer_trigger_only = true,
    .reset = reset, .run_frame = run_frame, .pause = pause_machine, .pixels = pixels,
    .visible_width = width, .visible_height = height, .raster_height = height, .display_width = width,
    .audio = audio, .interpreted = zero, .audio_interpreted = zero,
    .pointer_input = pointer_input, .input_frame = input_frame, .page = &rrhk_pointer_page, .before_present = border_tick};
const RrhkMachine *rrhk_adapter(void) { return &machine; }

int main(int argc, char **argv) {
    SDL_SetMainReady();
    two = argc > 1 && !strcmp(argv[1], "two");
    reload = argc > 1 && !strcmp(argv[1], "reload");
    absolute = argc > 1 && !strcmp(argv[1], "absolute");
    border = argc > 1 && !strcmp(argv[1], "border");
    if (absolute || border) { two = true; machine.pointer_trigger_only = false; }
    if (two) { machine.pointer = RRHK_POINTER_JUSTIFIER; machine.pointer_players = 2; machine.pointer_keeps_player2 = false; }
    if (reload) { machine.pointer = RRHK_POINTER_GUNCON; machine.pointer_trigger_only = false; machine.pointer_optional = true; }
    choice = argc > 1 && !strcmp(argv[1], "choice");
    if (choice) { machine.pointer = RRHK_POINTER_GUNCON; machine.pointer_trigger_only = machine.pointer_keeps_player2 = false; machine.pointer_active = pointer_active; }
    three = argc > 1 && !strcmp(argv[1], "three");
    if (three) { machine.pointer = RRHK_POINTER_GUNCON; machine.pointer_players = 3; machine.pointer_trigger_only = false; machine.table_players = 3; }
    const char *name = argc > 1 ? argv[1] : "";
    motion_two = !strcmp(name, "gyro2"); motion_optional = !strcmp(name, "optional"); bluetooth = !strcmp(name, "bluetooth");
    mouse_case = !strcmp(name, "pointer"); pictures = !strcmp(name, "pictures"); lone = !strcmp(name, "lone");
    motion_case = motion_two || motion_optional || bluetooth || mouse_case || pictures || lone || !strcmp(name, "gyro");
    light_case = !strcmp(name, "light");
    geometry_case = !strcmp(name, "geometry");
    flash_case = !strcmp(name, "flash");
    if (light_case) {   /* the choice of this run, as a player's (a test run leaves the pads alone otherwise) */
#ifdef _WIN32
        _putenv("RETRORECOMP_HOST_PAD_LIGHT=orange");
#else
        setenv("RETRORECOMP_HOST_PAD_LIGHT", "orange", 1);
#endif
    }
    if (motion_case) {   /* a GunCon (its second button its own), the gyro and touchpad of motion.inc's stand-in */
        machine.pointer = RRHK_POINTER_GUNCON; machine.pointer_trigger_only = false; machine.pointer_keeps_player2 = false;
        if (motion_two || lone) { machine.pointer = RRHK_POINTER_JUSTIFIER; machine.pointer_players = 2; }
        if (motion_optional) machine.pointer_optional = true;
        if (mouse_case) { machine.pointer = RRHK_POINTER_NONE; machine.page = NULL; machine.session_mouse = fake_session_mouse; }
        rrhk_motion_device = (RrhkMotionDevice){fake_has_gyro, fake_has_touchpad, fake_simple_mode, fake_enable, fake_gyro_on, fake_pressed, fake_focused};
    }
    lightphaser_reset(!two && !reload && !choice && !three && !motion_case, PHASER_OFFSET);
    SDL_SetHint(SDL_HINT_JOYSTICK_ALLOW_BACKGROUND_EVENTS, "1");     /* a hidden window has no focus */
    if (light_case) { if (SDL_InitSubSystem(SDL_INIT_JOYSTICK | SDL_INIT_GAMECONTROLLER) == 0) plug_light(0, 0x2222, 1, &light_seen[0]); }
    else if (SDL_InitSubSystem(SDL_INIT_JOYSTICK | SDL_INIT_GAMECONTROLLER) == 0) { plug(0); if (two || choice || three || motion_two) plug(1); if (three) plug(2); }
    const int code = rrhk_main(&machine, "Gun game", 2);
    if (light_case) CHECK(step == 6);
    else if (geometry_case) CHECK(step == 1);
    else if (flash_case) flash_checks();
    else if (motion_case) CHECK(step == (lone ? 4 : motion_two ? (CLOSES_SEEN ? 20 : 13) : motion_optional ? 4 : bluetooth ? 4 : mouse_case ? 10 : pictures ? 15 : 38));
    else if (choice) CHECK(step >= 5);
    else if (three) CHECK(step >= 10);
    else if (absolute) CHECK(step == 18);
    else if (border) CHECK(step == 12);
    else if (two) {
        CHECK(mouse_moved > 10);
        CHECK(fraction_moved > 10 && fraction_moved - mouse_moved <= 1 && mouse_moved - fraction_moved <= 1);
        CHECK(other_moved == 0);
        CHECK(mouse2_fire == 1);
        CHECK(unplug_source == 1);
        CHECK(mouse_right_shot == 1);
        CHECK(mouse_past_edge == 1);
        CHECK(mouse_back == 1);
        CHECK(mouse_side_shot == 1);
        CHECK(step >= 17);
    } else if (reload) {
        CHECK(optional_off == 1);
        CHECK(stick_in_word == 1);
        CHECK(aux_kept == 1);
        CHECK(reload_shot == 1);
        CHECK(reload_taken == 1);
        CHECK(shown_mine == 1);
        CHECK(shown_back == 1);
        CHECK(shown_dropped == 1);
        CHECK(step >= 6);
    } else {
        CHECK(reached_frame > 0 && reached_frame < 120);
        CHECK(dir_bits_while_aiming == 0);
        CHECK(fire_bit_while_firing == 0);
        CHECK(offscreen_shot == 1);
        CHECK(phaser_reload_free == 1);
        CHECK(plain_moved > 0 && precise_moved > 0 && precise_moved * 2 < plain_moved);
        CHECK(dpad_moved > 0);
        CHECK(right_bit_when_off == 1);
        CHECK(step >= 12);
    }
    printf("{\"case\":\"%s\",\"exit\":%d,\"frames\":%llu,\"checks\":%d,\"failures\":%d,\"failed\":\"%s\",\"reached\":%llu,"
           "\"hlatch\":%d,\"plain\":%d,\"precise\":%d,\"dpad\":%d,\"mouse_moved\":%d,\"fraction_moved\":%d,\"step\":%d}\n",
           motion_case || light_case || geometry_case || flash_case ? name : choice ? "choice" : three ? "three" : two ? "two" : reload ? "reload" : "phaser", code, (unsigned long long)frames, checks, failures, failed, (unsigned long long)reached_frame,
           hlatch, plain_moved, precise_moved, dpad_moved, mouse_moved, fraction_moved, step);
    return 0;
}
