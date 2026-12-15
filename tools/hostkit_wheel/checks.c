/* Wheels and pedals through the host kit's real loop (native/hostkit/shell/rrhk_wheel.inc, docs/HOST_KIT.md D40), ROM-free: a fake
 * machine and SDL virtual joysticks. tools/hostkit_wheel_selftest.py builds it, runs each case and reads its JSON line.
 *   digital   a machine without sticks: a wheel SDL has no mapping for is no pad and changes nothing; the page learns it (the wheel
 *             to a lock of half its travel, an accelerator resting at +32767, a brake resting at -32768), it becomes the player's
 *             pad; its buttons play; pulses in proportion, held past the lock, the threshold, the pedals as buttons, an unplug.
 *   combined  both pedals on one axis, and pedals on a device of their own, unplugged and plugged again.
 *   sticks    a machine that reads two sticks: the wheel is the left X in proportion, all or nothing while the pad is digital; the
 *             pedals on the right stick; then a cabinet with pedals: a word each, both at once, and the right stick without any,
 *             with the free trigger in proportion and no speed key (D52), a trigger bound to a control staying that control.
 *   trigger   a gamepad's triggers as pedals: the stick stays, the trigger leaves its binding and its speed shortcut.
 *   again     a second start after « digital »: the wheel is known, nothing is learned again; which buttons it has.
 *   damaged   the same, its file naming an axis the wheel does not have.
 *   script    a test run's script on a cabinet with pedals.
 * Original RetroRecomp code: MIT. */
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
#include "hostkit/hostkit_internal.h"

int rr_feedback_toggle(void) { return 0; }
const char *rr_feedback_label(void) { return "F12 Record fallback hints: OFF"; }
int rr_feedback_pending(void) { return 0; }
void rr_feedback_finish(void) {}
#ifndef _WIN32
const void *rr_resource(unsigned id, size_t *size) { (void)id; *size = 0; return NULL; }
#endif

static int failures, checks;
static char failed[4096];
#define CHECK(condition) do { ++checks; if (!(condition)) { ++failures; \
    snprintf(failed + strlen(failed), sizeof failed - strlen(failed), "%s%d: %s", failed[0] ? "; " : "", __LINE__, #condition); } } while (0)

enum { A_UP, A_DOWN, A_LEFT, A_RIGHT, A_ONE, A_TWO, A_THREE, A_START, ACTIONS };
#define ROW(name, key, bit, group, k1, b1) {name, key, bit, group, 0, {k1, SDL_SCANCODE_UNKNOWN}, {b1, b1}}
static const RrhkAction actions[ACTIONS] = {
    ROW("Up", L"Up", 1, RRHK_DIR, SDL_SCANCODE_UP, SDL_CONTROLLER_BUTTON_DPAD_UP),
    ROW("Down", L"Down", 2, RRHK_DIR, SDL_SCANCODE_DOWN, SDL_CONTROLLER_BUTTON_DPAD_DOWN),
    ROW("Left", L"Left", 4, RRHK_DIR, SDL_SCANCODE_LEFT, SDL_CONTROLLER_BUTTON_DPAD_LEFT),
    ROW("Right", L"Right", 8, RRHK_DIR, SDL_SCANCODE_RIGHT, SDL_CONTROLLER_BUTTON_DPAD_RIGHT),
    ROW("Button 1", L"One", 16, RRHK_FACE, SDL_SCANCODE_S, SDL_CONTROLLER_BUTTON_A),
    ROW("Button 2", L"Two", 32, RRHK_FACE, SDL_SCANCODE_D, SDL_CONTROLLER_BUTTON_B),
    ROW("Button 3", L"Three", 64, RRHK_FACE, SDL_SCANCODE_F, RRHK_PAD_RIGHT_TRIGGER),
    ROW("Start", L"Start", 128, RRHK_SYSTEM, SDL_SCANCODE_RETURN, SDL_CONTROLLER_BUTTON_START)};
enum { B_LEFT = 4, B_RIGHT = 8, B_ONE = 16, B_TWO = 32, B_THREE = 64 };
#define W 256
#define H 192
static uint32_t picture[W * H];
static uint64_t frames;
static uint16_t word;
static int16_t axes[RRHK_AXES];
static const uint32_t *pixels(void) { return picture; }
static int players(void) { return 2; }
static void reset(void) {}
static void pause_machine(bool paused) { (void)paused; }
static size_t audio(int16_t *pcm, size_t capacity) { (void)pcm; (void)capacity; return 0; }
static uint64_t zero(void) { return 0; }
static uint64_t input_frame(void) { return frames; }
static int width(void) { return W; }
static int height(void) { return H; }

/* ---- the virtual devices: a pad, a wheel without a mapping, pedals of their own ---- */
enum { PAD, WHEEL, PEDALS, DEVICES };
static SDL_Joystick *stick[DEVICES];
static SDL_JoystickID id[DEVICES];
static int index_of(int d) {
    for (int i = 0; i < SDL_NumJoysticks(); ++i) if (SDL_JoystickGetDeviceInstanceID(i) == id[d]) return i;
    return -1;
}
static void axis(int d, int a, int value) { if (stick[d]) SDL_JoystickSetVirtualAxis(stick[d], a, (Sint16)value); }
static void button(int d, int b, bool down) { if (stick[d]) SDL_JoystickSetVirtualButton(stick[d], b, down ? 1 : 0); }
static void plug(int d) {
    static const char *const names[DEVICES] = {"Test pad", "Test, wheel", "Test pedals"};
    SDL_VirtualJoystickDesc desc;
    SDL_zero(desc);
    desc.version = SDL_VIRTUAL_JOYSTICK_DESC_VERSION;
    desc.type = d == PAD ? SDL_JOYSTICK_TYPE_GAMECONTROLLER : d == WHEEL ? SDL_JOYSTICK_TYPE_WHEEL : SDL_JOYSTICK_TYPE_UNKNOWN;
    desc.naxes = d == PAD ? SDL_CONTROLLER_AXIS_MAX : 4;
    desc.nbuttons = d == PAD ? SDL_CONTROLLER_BUTTON_MAX : d == WHEEL ? 20 : 0;
    desc.nhats = d == WHEEL ? 1 : 0;
    desc.vendor_id = (Uint16)(0x3333 + d); desc.product_id = (Uint16)(d + 1);
    desc.name = names[d];
    const int index = SDL_JoystickAttachVirtualEx(&desc);
    CHECK(index >= 0);
    if (index < 0) return;
    id[d] = SDL_JoystickGetDeviceInstanceID(index);
    stick[d] = SDL_JoystickOpen(index);
    CHECK(stick[d] != NULL);
    if (d == PAD) { axis(d, SDL_CONTROLLER_AXIS_TRIGGERLEFT, -32768); axis(d, SDL_CONTROLLER_AXIS_TRIGGERRIGHT, -32768); }
    if (d == WHEEL) { axis(d, 1, 32767); axis(d, 2, -32768); }
    if (d == PEDALS) { axis(d, 0, -32768); axis(d, 1, -32768); }
}
static void unplug(int d) {
    const int index = index_of(d);
    if (stick[d]) SDL_JoystickClose(stick[d]);
    stick[d] = NULL;
    if (index >= 0) SDL_JoystickDetachVirtual(index);
}

/* ---- the script: a step a picture, menus included ---- */
static const char *kind;
static int step, pause_steps, counted, left, right;
static int learning;
static bool digital_now;
static bool digital_pad(int player) { (void)player; return digital_now; }
static RrhkMachine machine;

/* The learning of `lock` (the wheel's axis 0), then the two pedals by their own callers; one call a picture, true when over. */
typedef struct { int device, axis, rest, end; } Move;
static bool learn(const Move moves[3], int press_device) {
    /* each control: moved, a button a little later, back to its rest */
    const int at = learning++, slot = 24;          /* 24 pictures: past the 0.3 s a button is ignored after a step */
    if (at == 0) { rrhk_wheel_open(); rrhk_wheel_key(SDL_SCANCODE_DOWN); rrhk_wheel_key(SDL_SCANCODE_RETURN); return false; }
    const int phase = (at - 1) / slot, inside = (at - 1) % slot;
    if (phase >= 4) {
        for (int i = 0; i < 3; ++i) if (moves[i].device >= 0) axis(moves[i].device, moves[i].axis, moves[i].rest);
        if (inside < 4) return false;
        learning = 0; rrhk.menu = 0;
        return true;
    }
    if (phase > 0 && inside == 0) {
        if (phase > 1 && moves[phase - 2].device >= 0) axis(moves[phase - 2].device, moves[phase - 2].axis, moves[phase - 2].rest);
        if (moves[phase - 1].device >= 0) axis(moves[phase - 1].device, moves[phase - 1].axis, moves[phase - 1].end);
    }
    if (inside == slot - 3) button(press_device, 0, true);
    if (inside == slot - 1) button(press_device, 0, false);
    return false;
}
/* G11: player 1's wheel and pedals as the F1 page sees them. */
static bool in_use(bool wheel, bool pedals) {
    RrhkSpecialNow now;
    rrhk_special_now(&now);
    return now.wheel_in_use == wheel && now.pedals_in_use == pedals;
}
static bool held_for(int pictures) { if (++pause_steps < pictures) return false; pause_steps = 0; return true; }
/* Pictures run one machine frame each while no menu is open: `run_frame` counts the directions. */
static void count_from_here(void) { counted = left = right = 0; }

static void digital_script(void) {
    const Move moves[3] = {{WHEEL, 0, 0, 16384}, {WHEEL, 1, 32767, -32768}, {WHEEL, 2, -32768, 32767}};
    RrhkUi *ui = rrhk_ui();
    switch (step) {
    case 0:
        if (!held_for(5)) break;
        /* not set up: the pad is player 1's, the wheel is nobody's and moves nothing */
        CHECK(ui->pads[0] && SDL_JoystickInstanceID(SDL_GameControllerGetJoystick(ui->pads[0])) == id[PAD]);
        CHECK(!ui->pads[1] && index_of(WHEEL) >= 0 && !SDL_IsGameController(index_of(WHEEL)) && !rrhk_wheel_plugged(index_of(WHEEL)));
        axis(WHEEL, 0, 32767); ++step; break;
    case 1: if (held_for(4)) { CHECK(word == 0); axis(WHEEL, 0, 0); axis(PAD, 0, -32767); ++step; } break;
    case 2: if (held_for(4)) { CHECK(word == B_LEFT); axis(PAD, 0, 0); ++step; } break;
    case 3: if (learn(moves, WHEEL)) ++step; break;
    case 4:
        if (!held_for(4)) break;
        CHECK(ui->pads[0] && SDL_JoystickInstanceID(SDL_GameControllerGetJoystick(ui->pads[0])) == id[WHEEL]);     /* it is player 1's */
        CHECK(word == 0);
        button(WHEEL, 1, true); ++step; break;
    case 5: if (held_for(3)) { CHECK(word == B_TWO); button(WHEEL, 1, false); ++step; } break;      /* the second button: B, as bound */
    case 6:   /* an eighth of the lock to the left: a pulse at once, then a share */
        if (!held_for(3)) break;
        CHECK(word == 0); axis(WHEEL, 0, -16384 / 4); count_from_here(); ++step; break;
    case 7:
        if (counted < 102) break;
        CHECK(right == 0); CHECK(left >= 24 && left <= 36);      /* a quarter of the lock, dead zone out, over 80 %: about 29 of 100 */
        axis(WHEEL, 0, 16384 / 2); ++step; break;
    case 8: if (held_for(3)) { count_from_here(); ++step; } break;
    case 9:
        if (counted < 100) break;
        CHECK(left == 0); CHECK(right >= 54 && right <= 68);     /* half the lock: about 61 */
        axis(WHEEL, 0, 15500); ++step; break;
    case 10: if (held_for(3)) { count_from_here(); ++step; } break;
    case 11:
        if (counted < 60) break;
        CHECK(right == counted);                                  /* past 80 % of the lock: held, and it is far from the wheel's own end */
        axis(WHEEL, 0, 100); ++step; break;                       /* inside the dead zone */
    case 12: if (held_for(4)) { CHECK(word == 0); axis(WHEEL, 1, 0); ++step; } break;
    case 13: if (held_for(4)) { CHECK(word == B_ONE); axis(WHEEL, 2, 32767); ++step; } break;          /* half an inverted accelerator */
    case 14: if (held_for(4)) { CHECK(word == (B_ONE | B_TWO)); axis(WHEEL, 1, 32767); axis(WHEEL, 2, -32768); ++step; } break;
    case 15:
        if (!held_for(4)) break;
        CHECK(word == 0);
        rrhk_wheel_open();                    /* the rows: player, set up, centre, sensitivity, dead zone, digital pad... */
        for (int i = 0; i < 5; ++i) rrhk_wheel_key(SDL_SCANCODE_DOWN);
        rrhk_wheel_key(SDL_SCANCODE_RETURN); rrhk.menu = 0;
        axis(WHEEL, 0, 16384 / 4); ++step; break;
    case 16: if (held_for(4)) { count_from_here(); ++step; } break;
    case 17:
        if (counted < 30) break;
        CHECK(right == counted);              /* threshold: held at a quarter of the lock */
        axis(WHEEL, 0, 1000); ++step; break;
    case 18: if (held_for(4)) { CHECK(word == 0); unplug(WHEEL); ++step; } break;
    case 19:
        if (!held_for(8)) break;
        /* the kit's rule of the pads (D11): the one player 2 holds since the wheel took player 1 stays there, the keyboard plays */
        CHECK(!ui->pads[0] && ui->pads[1] && SDL_JoystickInstanceID(SDL_GameControllerGetJoystick(ui->pads[1])) == id[PAD]);
        CHECK(word == 0);
        ++step; break;
    case 20: if (held_for(4)) { plug(WHEEL); ++step; } break;
    case 21:
        if (!held_for(8)) break;
        CHECK(ui->pads[0] && SDL_JoystickInstanceID(SDL_GameControllerGetJoystick(ui->pads[0])) == id[WHEEL]);
        axis(WHEEL, 0, -16000); ++step; break;
    case 22: if (held_for(4)) { CHECK(word == B_LEFT); ++step; } break;
    default: break;
    }
}

static void again_script(void) {
    RrhkUi *ui = rrhk_ui();
    switch (step) {
    case 0:
        if (!held_for(5)) break;
        CHECK(ui->pads[0] && SDL_JoystickInstanceID(SDL_GameControllerGetJoystick(ui->pads[0])) == id[WHEEL]);
        {   /* no button of the wheel is one of those the Quit, Restart and Options combinations hold */
            static const SDL_GameControllerButton none[5] = {SDL_CONTROLLER_BUTTON_BACK, SDL_CONTROLLER_BUTTON_START, SDL_CONTROLLER_BUTTON_GUIDE,
                                                             SDL_CONTROLLER_BUTTON_LEFTSTICK, SDL_CONTROLLER_BUTTON_RIGHTSTICK};
            for (int i = 0; i < 5 && ui->pads[0]; ++i) CHECK(SDL_GameControllerGetBindForButton(ui->pads[0], none[i]).bindType == SDL_CONTROLLER_BINDTYPE_NONE);
            CHECK(ui->pads[0] && SDL_GameControllerGetBindForButton(ui->pads[0], SDL_CONTROLLER_BUTTON_PADDLE1).value.button == 6);
        }
        axis(WHEEL, 0, 16000); ++step; break;
    case 1: if (held_for(4)) { CHECK(word == B_RIGHT); axis(WHEEL, 0, 0); axis(WHEEL, 1, -32768); ++step; } break;
    case 2:
        if (!held_for(4)) break;
        CHECK(word == B_ONE); axis(WHEEL, 1, 32767);
        rrhk_wheel_open(); rrhk_wheel_key(SDL_SCANCODE_UP); rrhk_wheel_key(SDL_SCANCODE_RETURN); rrhk.menu = 0;      /* the last row: forget it */
        ++step; break;
    case 3: if (held_for(4)) { axis(WHEEL, 1, -32768); ++step; } break;
    case 4: if (held_for(4)) { CHECK(word == 0); ++step; } break;
    default: break;
    }
}

static void combined_script(void) {
    /* both pedals on axis 3 of the wheel, then pedals of their own */
    const Move one[3] = {{WHEEL, 0, 0, 30000}, {WHEEL, 3, 0, 32767}, {WHEEL, 3, 0, -32768}};
    const Move own[3] = {{WHEEL, 0, 0, 30000}, {PEDALS, 0, -32768, 32767}, {PEDALS, 1, -32768, 32767}};
    switch (step) {
    case 0: if (held_for(5) ) ++step; break;
    case 1: if (learn(one, WHEEL)) ++step; break;
    case 2: if (held_for(4)) { CHECK(word == 0); axis(WHEEL, 3, 20000); ++step; } break;
    case 3: if (held_for(4)) { CHECK(word == B_ONE); axis(WHEEL, 3, -20000); ++step; } break;
    case 4: if (held_for(4)) { CHECK(word == B_TWO); axis(WHEEL, 3, 0); ++step; } break;
    case 5: if (learn(own, WHEEL)) ++step; break;
    case 6: if (held_for(4)) { CHECK(word == 0); CHECK(in_use(true, true)); axis(PEDALS, 0, 32767); ++step; } break;   /* G11 */
    case 7: if (held_for(4)) { CHECK(word == B_ONE); axis(PEDALS, 1, 32767); ++step; } break;
    case 8: if (held_for(4)) { CHECK(word == (B_ONE | B_TWO)); axis(WHEEL, 3, 32767); ++step; } break;
    case 9: if (held_for(4)) { CHECK(word == (B_ONE | B_TWO)); axis(PEDALS, 0, -32768); axis(PEDALS, 1, -32768); ++step; } break;
    case 10: if (held_for(4)) { CHECK(word == 0); unplug(PEDALS); ++step; } break;
    case 11: if (held_for(4)) { CHECK(word == 0); CHECK(in_use(true, false)); plug(PEDALS); ++step; } break;   /* G11 before; pedals of their own, plugged in again: found again */
    case 12: if (held_for(4)) { CHECK(word == 0); axis(PEDALS, 0, 32767); ++step; } break;
    case 13: if (held_for(4)) { CHECK(word == B_ONE); axis(PEDALS, 0, -32768); ++step; } break;
    case 14: if (held_for(4)) { CHECK(word == 0); ++step; } break;
    default: break;
    }
}

/* A damaged file names an axis the wheel does not have, with a rest that is not 0: nothing steers (hostkit_wheel_selftest.py writes it). */
static void damaged_script(void) {
    switch (step) {
    case 0: if (held_for(10)) { CHECK(word == 0 && rrhk_ui()->pads[0]); axis(WHEEL, 1, -32768); ++step; } break;
    case 1: if (held_for(4)) { CHECK(word == B_ONE); ++step; } break;      /* the accelerator beside it is good */
    default: break;
    }
}

/* A test run's script on a cabinet with pedals: its right stick is the accelerator and the brake, as a player's. */
static void pedals_script(void) {
    if (step == 0 && counted == 20) { CHECK(axes[0] == 100 && axes[1] == 0 && axes[2] == 20000 && axes[3] == 0); ++step; }
    else if (step == 1 && counted == 50) { CHECK(axes[0] == 0 && axes[2] == 0 && axes[3] == 10000); ++step; }
}

static void sticks_script(void) {
    const Move moves[3] = {{WHEEL, 0, 0, 16384}, {WHEEL, 1, 32767, -32768}, {WHEEL, 2, -32768, 32767}};
    switch (step) {
    case 0:   /* no set-up: the pad's sticks, as they are */
        if (!held_for(4)) break;
        axis(PAD, 0, 12345); axis(PAD, 2, -2222); axis(PAD, 3, -20000); ++step; break;
    case 1: if (held_for(4)) { CHECK(axes[0] == 12345 && axes[1] == 0 && axes[2] == -2222 && axes[3] == -20000 && word == 0);
                               machine.pedals = true; ++step; } break;
    case 2:   /* a cabinet with pedals and no learned ones: the right stick up is the accelerator */
        if (!held_for(4)) break;
        CHECK(axes[0] == 12345 && axes[2] == 20000 && axes[3] == 0); axis(PAD, 3, 10000); ++step; break;
    case 3: if (held_for(4)) { CHECK(axes[2] == 0 && axes[3] == 10000);
                               /* D52: the free trigger (L2) is the brake, in proportion, and no speed key; R2 is bound to Button 3 and stays it */
                               axis(PAD, 3, 0); axis(PAD, SDL_CONTROLLER_AXIS_TRIGGERLEFT, 0); axis(PAD, SDL_CONTROLLER_AXIS_TRIGGERRIGHT, 32767);
                               step = 40; } break;
    case 40: if (held_for(4)) { CHECK(axes[3] > 15000 && axes[3] < 18000 && axes[2] == 0 && word == B_THREE);
                                CHECK(rrhk_trigger_bound(1) && rrhk_trigger_bound(0) && !rrhk_ui()->max_speed && !rrhk_ui()->fast_hold);
                                axis(PAD, SDL_CONTROLLER_AXIS_TRIGGERLEFT, 32767); axis(PAD, 3, 20000); step = 41; } break;
    case 41: if (held_for(4)) { CHECK(axes[3] == 32767);   /* the stronger of the trigger and the stick */
                                axis(PAD, SDL_CONTROLLER_AXIS_TRIGGERLEFT, -32768); machine.pedals = false; step = 42; } break;
    case 42: if (held_for(4)) { CHECK(axes[3] == 20000 && !rrhk_trigger_bound(1));   /* no pedals: the stick as it is, L2 a speed key again */
                                axis(PAD, SDL_CONTROLLER_AXIS_TRIGGERRIGHT, -32768); axis(PAD, 0, 0); axis(PAD, 2, 0); axis(PAD, 3, 0); step = 4; } break;
    case 4: if (learn(moves, WHEEL)) ++step; break;
    case 5: if (held_for(4)) { CHECK(!axes[0] && !axes[1] && !axes[2] && !axes[3] && word == 0); axis(WHEEL, 0, 8192); ++step; } break;
    case 6: if (held_for(4)) { CHECK(axes[0] > 15500 && axes[0] < 16500 && word == 0); axis(WHEEL, 0, -32768); ++step; } break;
    case 7: if (held_for(4)) { CHECK(axes[0] == -32767); axis(WHEEL, 0, 8192); digital_now = true; ++step; } break;
    case 8: if (held_for(3)) { count_from_here(); ++step; } break;
    case 9:   /* a digital pad: all or nothing, in pulses */
        if (counted < 100) break;
        CHECK(right >= 54 && right <= 68 && left == 0); digital_now = false; axis(WHEEL, 0, 0); axis(WHEEL, 1, -32768); ++step; break;
    case 10:  /* the pedals are buttons, until the row says the right stick */
        if (!held_for(4)) break;
        CHECK(word == B_ONE && axes[3] == 0);
        rrhk_wheel_open();                    /* player, set up, centre, sensitivity, dead zone, digital pad, pedals */
        for (int i = 0; i < 6; ++i) rrhk_wheel_key(SDL_SCANCODE_DOWN);
        rrhk_wheel_key(SDL_SCANCODE_RETURN); rrhk.menu = 0; ++step; break;
    case 11: if (held_for(4)) { CHECK(word == 0 && axes[3] == -32767); machine.pedals = true; axis(WHEEL, 1, 0); axis(WHEEL, 2, 32767); ++step; } break;
    case 12:  /* a cabinet's pedals: a word each, both at once */
        if (!held_for(4)) break;
        CHECK(word == 0 && axes[2] > 15000 && axes[2] < 17500 && axes[3] == 32767);
        axis(WHEEL, 1, 32767); axis(WHEEL, 2, -32768); ++step; break;
    case 13: if (held_for(4)) { CHECK(!axes[2] && !axes[3]); ++step; } break;
    default: break;
    }
}

static void trigger_script(void) {
    const Move moves[3] = {{-1, 0, 0, 0}, {PAD, SDL_CONTROLLER_AXIS_TRIGGERRIGHT, -32768, 32767}, {PAD, SDL_CONTROLLER_AXIS_TRIGGERLEFT, -32768, 32767}};
    switch (step) {
    case 0: if (held_for(4)) { axis(PAD, SDL_CONTROLLER_AXIS_TRIGGERRIGHT, 32767); ++step; } break;
    case 1:   /* bound to Button 3, so no speed shortcut; the left one is free: it is */
        if (!held_for(4)) break;
        CHECK(word == B_THREE && rrhk_trigger_bound(0) && !rrhk_trigger_bound(1));
        axis(PAD, SDL_CONTROLLER_AXIS_TRIGGERRIGHT, -32768); ++step; break;
    case 2: if (learn(moves, PAD)) ++step; break;
    case 3: if (held_for(4)) { CHECK(word == 0); axis(PAD, SDL_CONTROLLER_AXIS_TRIGGERRIGHT, 32767); ++step; } break;
    case 4:   /* the accelerator: Button 1, no longer Button 3 */
        if (!held_for(4)) break;
        CHECK(word == B_ONE && rrhk_trigger_bound(0) && rrhk_trigger_bound(1));
        axis(PAD, SDL_CONTROLLER_AXIS_TRIGGERLEFT, 32767); axis(PAD, 0, 32767); ++step; break;
    case 5: if (held_for(4)) { CHECK(word == (B_ONE | B_TWO | B_RIGHT) && !rrhk_ui()->max_speed && !rrhk_ui()->fast_hold); ++step; } break;
    /* third review of 15 December 2026, 1: « Fit the picture » left with the learned accelerator (R2) still pulled: no Button 1 until it is
     * let go; pulled again in play, Button 1 (the positive control) */
    case 6: if (held_for(4)) { axis(PAD, SDL_CONTROLLER_AXIS_TRIGGERLEFT, -32768); axis(PAD, 0, 0); rrhk.menu = RRHK_MENU_FIT; ++step; } break;
    case 7: if (held_for(4)) { rrhk.menu = 0; ++step; } break;
    case 8: if (held_for(4)) { CHECK(rrhk_fit_kept(0) && !(word & B_ONE)); axis(PAD, SDL_CONTROLLER_AXIS_TRIGGERRIGHT, -32768); ++step; } break;
    case 9: if (held_for(4)) { CHECK(!rrhk_fit_kept(0) && !(word & B_ONE)); axis(PAD, SDL_CONTROLLER_AXIS_TRIGGERRIGHT, 32767); ++step; } break;
    case 10: if (held_for(4)) { CHECK(word & B_ONE); axis(PAD, SDL_CONTROLLER_AXIS_TRIGGERRIGHT, -32768); ++step; } break;
    default: break;
    }
}

/* HOSTKIT_WHEEL_SHOTS=<folder>: a picture of the page each time what it shows changes (its step or its menu), to look at it. */
static void shot(SDL_Renderer *renderer) {
    static int last = -1, count;
    const char *folder = getenv("HOSTKIT_WHEEL_SHOTS");
    const int now = rrhk.menu * 1000 + (learning ? (learning - 2) / 24 : 100 + step);
    if (!folder || !rrhk.menu || now == last) return;
    last = now;
    int w, h;
    char path[512];
    SDL_GetRendererOutputSize(renderer, &w, &h);
    SDL_Surface *surface = SDL_CreateRGBSurfaceWithFormat(0, w, h, 32, SDL_PIXELFORMAT_ARGB8888);
    if (surface && SDL_RenderReadPixels(renderer, NULL, SDL_PIXELFORMAT_ARGB8888, surface->pixels, surface->pitch) == 0) {
        snprintf(path, sizeof path, "%s/%s-%02d.bmp", folder, kind, count++);
        SDL_SaveBMP(surface, path);
    }
    SDL_FreeSurface(surface);
}

static void tick(SDL_Renderer *renderer) {
    shot(renderer);
    if (!strcmp(kind, "digital")) digital_script();
    else if (!strcmp(kind, "again")) again_script();
    else if (!strcmp(kind, "combined")) combined_script();
    else if (!strcmp(kind, "damaged")) damaged_script();
    else if (!strcmp(kind, "script")) pedals_script();
    else if (!strcmp(kind, "sticks")) sticks_script();
    else trigger_script();
}

static bool run_frame(uint16_t p1, uint16_t p2) {
    (void)p2;
    word = p1;
    if (machine.analog_sticks) {
        rrhk_pad_axes(0, frames, axes);
        if (axes[0] == 32767) ++right; else if (axes[0] == -32767) ++left;
    } else { if (p1 & B_LEFT) ++left; if (p1 & B_RIGHT) ++right; }
    /* the word asked again in the same frame is the same (a guest that polls its ports) */
    if (rrhk_pad_word(0, frames) != p1) ++failures;
    ++counted; ++frames;
    return true;
}

static RrhkMachine machine = {
    .ini_section = L"Wheels", .console_name = "Wheel test", .table_players = 2, .players = players,
    .actions = actions, .action_count = ACTIONS, .up = A_UP, .down = A_DOWN, .left = A_LEFT, .right = A_RIGHT, .start = A_START,
    .max_width = W, .max_height = H, .frame_seconds = 1.0 / 60.0,
    .reset = reset, .run_frame = run_frame, .pause = pause_machine, .pixels = pixels,
    .visible_width = width, .visible_height = height, .raster_height = height, .display_width = width,
    .audio = audio, .interpreted = zero, .audio_interpreted = zero,
    .input_frame = input_frame, .before_present = tick};
const RrhkMachine *rrhk_adapter(void) { return &machine; }

int main(int argc, char **argv) {
    SDL_SetMainReady();
    kind = argc > 1 ? argv[1] : "digital";
    const int steps = !strcmp(kind, "digital") ? 23 : !strcmp(kind, "again") ? 5 : !strcmp(kind, "combined") ? 15 : !strcmp(kind, "damaged") || !strcmp(kind, "script") ? 2 : !strcmp(kind, "sticks") ? 14 : 11;
    if (!strcmp(kind, "script")) { machine.analog_sticks = 2; machine.pedals = true; }
    if (!strcmp(kind, "sticks")) { machine.analog_sticks = 2; machine.digital_pad = digital_pad; }
    SDL_SetHint(SDL_HINT_JOYSTICK_ALLOW_BACKGROUND_EVENTS, "1");     /* a hidden window has no focus */
    if (SDL_InitSubSystem(SDL_INIT_JOYSTICK | SDL_INIT_GAMECONTROLLER) == 0) {
        plug(PAD);
        if (strcmp(kind, "trigger")) plug(WHEEL);
        if (!strcmp(kind, "combined")) plug(PEDALS);
    }
    const int code = rrhk_main(&machine, "Wheel game", 2);
    CHECK(step == steps);
    printf("{\"case\":\"%s\",\"exit\":%d,\"checks\":%d,\"failures\":%d,\"failed\":\"%s\",\"step\":%d,\"left\":%d,\"right\":%d,\"counted\":%d,"
           "\"word\":%d,\"axes\":[%d,%d,%d,%d]}\n", kind, code, checks, failures, failed, step, left, right, counted, word, axes[0], axes[1], axes[2], axes[3]);
    return code || failures ? 1 : 0;
}
