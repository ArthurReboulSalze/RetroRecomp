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
 *     mouse moves and fires its own gun only, the names are kept in the base file; one mouse unplugged frees its gun.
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
    ROW("Start", L"Start", 32, RRHK_SYSTEM, SDL_SCANCODE_RETURN, SDL_CONTROLLER_BUTTON_START)};
#define W 256
#define H 192
#define PHASER_OFFSET 0x10
static uint32_t picture[W * H];
static uint64_t frames;
static bool two;
static RrhkPointer seen[RRHK_GUNS];
static int calls[RRHK_GUNS];
static uint16_t last_p1;
static const uint32_t *pixels(void) { return picture; }
static int players(void) { return 2; }
static void reset(void) {}
static void pause_machine(bool paused) { (void)paused; }
static size_t audio(int16_t *pcm, size_t capacity) { (void)pcm; (void)capacity; return 0; }
static uint64_t zero(void) { return 0; }
static uint64_t input_frame(void) { return frames; }
static void help_controls(RrhkUi *ui, const RrhkMenuCtx *ctx, int y) { (void)ui; (void)ctx; (void)y; }
static int width(void) { return W; }
static int height(void) { return H; }

/* As the Master System adapter: the Phaser gets the aim, the trigger on either button, the right one off the screen. */
static void pointer_input(int player, RrhkPointer p) {
    if (player < RRHK_GUNS) { seen[player] = p; ++calls[player]; }
    if (two || player) return;
    const bool offscreen = p.offscreen || p.aux;
    lightphaser_pointer(offscreen ? -1 : p.x, offscreen ? -1 : p.y, p.fire || p.aux);
}

/* ---- the virtual pads ---- */
static SDL_Joystick *stick[2];
static SDL_GameController *pad[2];
static void plug(int k) {
    SDL_VirtualJoystickDesc desc;
    SDL_zero(desc);
    desc.version = SDL_VIRTUAL_JOYSTICK_DESC_VERSION;
    desc.type = SDL_JOYSTICK_TYPE_GAMECONTROLLER;
    desc.naxes = SDL_CONTROLLER_AXIS_MAX; desc.nbuttons = SDL_CONTROLLER_BUTTON_MAX;
    desc.vendor_id = (Uint16)(0x2222 + k); desc.product_id = (Uint16)(k + 1);
    desc.name = k ? "Gun pad 2" : "Gun pad 1";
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
    case 4: button(0, SDL_CONTROLLER_BUTTON_B, true); wait_until = (int)frames + 2; ++step; break;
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

static void two_script(void) {
    RrhkUi *ui = rrhk_ui();
    switch (step) {
    case 0: ui->pads[0] = pad[0]; ui->pads[1] = pad[1]; start_frame = frames; ++step; break;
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
        rrhk_mice_event(102, NULL, 0, 0, 1, 0); ++step; break;
    case 5:
        mouse2_fire = ui->gun[1].fire && !ui->gun[0].fire;
        rrhk_mice_event(102, NULL, 0, 0, 0, 1);
        rrhk_mice_removed(102); ++step; break;
    case 6:   /* gun 2's mouse unplugged: gun 1 back on the system mouse (offscreen in a hidden window), gun 2 waits for pad 2 */
        unplug_source = ui->gun[0].offscreen && ui->gun[1].offscreen;
        ++step; break;
    default: break;
    }
}

static bool run_frame(uint16_t p1, uint16_t p2) {
    (void)p2;
    last_p1 = p1;
    if (two) two_script(); else phaser_script(p1);
    ++frames;
    return true;
}

static RrhkMachine machine = {
    .ini_section = L"Guns", .console_name = "Gun test", .table_players = 2, .players = players,
    .actions = actions, .action_count = ACTIONS, .up = A_UP, .down = A_DOWN, .left = A_LEFT, .right = A_RIGHT, .start = A_START,
    .max_width = W, .max_height = H, .frame_seconds = 1.0 / 60.0,
    .pointer = RRHK_POINTER_PHASER, .pointer_keeps_player2 = true,
    .reset = reset, .run_frame = run_frame, .pause = pause_machine, .pixels = pixels,
    .visible_width = width, .visible_height = height, .raster_height = height, .display_width = width,
    .audio = audio, .interpreted = zero, .audio_interpreted = zero, .help_controls = help_controls,
    .pointer_input = pointer_input, .input_frame = input_frame, .page = &rrhk_pointer_page};
const RrhkMachine *rrhk_adapter(void) { return &machine; }

int main(int argc, char **argv) {
    SDL_SetMainReady();
    two = argc > 1 && !strcmp(argv[1], "two");
    if (two) { machine.pointer = RRHK_POINTER_JUSTIFIER; machine.pointer_players = 2; machine.pointer_keeps_player2 = false; }
    lightphaser_reset(!two, PHASER_OFFSET);
    SDL_SetHint(SDL_HINT_JOYSTICK_ALLOW_BACKGROUND_EVENTS, "1");     /* a hidden window has no focus */
    if (SDL_InitSubSystem(SDL_INIT_JOYSTICK | SDL_INIT_GAMECONTROLLER) == 0) { plug(0); if (two) plug(1); }
    const int code = rrhk_main(&machine, "Gun game", 2);
    if (two) {
        CHECK(mouse_moved > 10);
        CHECK(other_moved == 0);
        CHECK(mouse2_fire == 1);
        CHECK(unplug_source == 1);
        CHECK(step >= 7);
    } else {
        CHECK(reached_frame > 0 && reached_frame < 120);
        CHECK(dir_bits_while_aiming == 0);
        CHECK(fire_bit_while_firing == 0);
        CHECK(offscreen_shot == 1);
        CHECK(plain_moved > 0 && precise_moved > 0 && precise_moved * 2 < plain_moved);
        CHECK(dpad_moved > 0);
        CHECK(right_bit_when_off == 1);
        CHECK(step >= 12);
    }
    printf("{\"case\":\"%s\",\"exit\":%d,\"frames\":%llu,\"checks\":%d,\"failures\":%d,\"failed\":\"%s\",\"reached\":%llu,"
           "\"hlatch\":%d,\"plain\":%d,\"precise\":%d,\"dpad\":%d,\"mouse_moved\":%d,\"step\":%d}\n",
           two ? "two" : "phaser", code, (unsigned long long)frames, checks, failures, failed, (unsigned long long)reached_frame,
           hlatch, plain_moved, precise_moved, dpad_moved, mouse_moved, step);
    return 0;
}
