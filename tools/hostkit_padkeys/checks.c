/* A key of the machine on a control of the pad (native/hostkit/shell/rrhk_padkeys.inc, docs/HOST_KIT.md D48) through the host kit's real
 * loop, with no game (tools/hostkit_padkeys_selftest.py, which prepares the files of each run).
 *
 * A small fake computer: the Spectrum's forty keys, a joystick, Start, Pause and the six « Key » rows. Two virtual game controllers, dummy
 * video and audio drivers, a hidden window. The runs, by their argument:
 *   old      a preferences file of 1.12.1, where the player moved Fire to Y and put the quick save on LB: every binding is where it was, and the
 *            « Key » rows whose default those are have none. Then, with the pad alone and with the keyboard (an AZERTY letter, Enter, a key
 *            the computer has not, Escape), keys are given to controls; in play the word is without them and the keys are held, autofire included;
 *   again    a new process reads the keys back; Restore defaults takes this player's away and leaves the other's;
 *   damaged  a file with one line that is wrong is ignored whole;
 *   console  a machine without a keyboard has neither the column nor the chooser, and its words pass untouched.
 * Captures beside the executable: padkeys-page.bmp and padkeys-grid.bmp. Original Retro-Recomp code: MIT. */
#define SDL_MAIN_HANDLED
#include <SDL.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>
#include "platform_io.h"
#include "retro_menu.h"
#include "hostkit/hostkit_internal.h"

static int failures, checks;
#define CHECK(condition) do { ++checks; if (!(condition)) { fprintf(stderr, "FAIL %s:%d (step %d): %s\n", __FILE__, __LINE__, step, #condition); ++failures; } } while (0)

/* The fallback recording of an export is not part of the kit. */
int rr_feedback_toggle(void) { return 0; }
const char *rr_feedback_label(void) { return "F12 Record fallback hints: OFF"; }
int rr_feedback_pending(void) { return 0; }
void rr_feedback_finish(void) {}
#ifndef _WIN32
const void *rr_resource(unsigned id, size_t *size) { (void)id; *size = 0; return NULL; }
#endif

static int step;

/* ---- the fake machine ---- */
enum { A_UP, A_DOWN, A_LEFT, A_RIGHT, A_FIRE, A_START, A_PAUSE, A_KEY1, ACTIONS = A_KEY1 + RRHK_KEY_ROWS };
#define NO_PAD ((SDL_GameControllerButton)SDL_CONTROLLER_BUTTON_INVALID)
#define ROW(name, ini, index, group, key1, button1) {name, ini, 1u << (index), group, 0, {key1, SDL_SCANCODE_UNKNOWN}, {button1, button1}}
static const RrhkAction actions[ACTIONS] = {
    ROW("Up", L"Up", A_UP, RRHK_DIR, SDL_SCANCODE_UP, SDL_CONTROLLER_BUTTON_DPAD_UP),
    ROW("Down", L"Down", A_DOWN, RRHK_DIR, SDL_SCANCODE_DOWN, SDL_CONTROLLER_BUTTON_DPAD_DOWN),
    ROW("Left", L"Left", A_LEFT, RRHK_DIR, SDL_SCANCODE_LEFT, SDL_CONTROLLER_BUTTON_DPAD_LEFT),
    ROW("Right", L"Right", A_RIGHT, RRHK_DIR, SDL_SCANCODE_RIGHT, SDL_CONTROLLER_BUTTON_DPAD_RIGHT),
    ROW("Fire", L"Fire", A_FIRE, RRHK_FACE, SDL_SCANCODE_RCTRL, SDL_CONTROLLER_BUTTON_A),
    ROW("Start (ENTER)", L"Start", A_START, RRHK_SYSTEM, SDL_SCANCODE_RETURN, SDL_CONTROLLER_BUTTON_START),
    ROW("Pause", L"Pause", A_PAUSE, RRHK_SYSTEM, SDL_SCANCODE_UNKNOWN, NO_PAD), RRHK_KEY_ACTIONS(A_KEY1)};
#define K(letter) {#letter, NULL, SDL_SCANCODE_##letter}
static const RrhkGuestKey keys[] = {
    K(1), K(2), K(3), K(4), K(5), K(6), K(7), K(8), K(9), K(0), K(Q), K(W), K(E), K(R), K(T), K(Y), K(U), K(I), K(O), K(P),
    K(A), K(S), K(D), K(F), K(G), K(H), K(J), K(K), K(L), {"ENT", "ENTER", SDL_SCANCODE_RETURN},
    {"CAP", "CAPS SHIFT", SDL_SCANCODE_LSHIFT}, K(Z), {0}, K(C), K(V), K(B), K(N), K(M), {"SYM", "SYMBOL SHIFT", SDL_SCANCODE_LCTRL}, {"SPC", "SPACE", SDL_SCANCODE_SPACE}};
enum { COLUMNS = 10 };

#define PIC_W 256
#define PIC_H 192
static uint32_t picture[PIC_W * PIC_H];
static uint64_t frames;
static uint16_t word[2], rest[2];                /* player 1's and 2's words as the kit gave them, and without the controls that hold a key */
static Uint8 held[SDL_NUM_SCANCODES];
static int space_frames, space_changes;          /* autofire on a key: the frames it was held, the times it changed */
static bool stop;
static int players(void) { return 2; }
static void reset(void) {}
static void pause_machine(bool paused) { (void)paused; }
static size_t audio(int16_t *pcm, size_t capacity) { (void)pcm; (void)capacity; return 0; }
static uint64_t zero(void) { return 0; }
static int width(void) { return PIC_W; }
static int height(void) { return PIC_H; }
static const uint32_t *pixels(void) { return picture; }
static bool run_frame(uint16_t p1, uint16_t p2) {
    const Uint8 before = held[SDL_SCANCODE_SPACE];
    ++frames;
    word[0] = p1; word[1] = p2;
    memset(held, 0, sizeof held);
    rest[0] = rrhk_pad_keys(0, p1, held); rest[1] = rrhk_pad_keys(1, p2, held);
    space_frames += held[SDL_SCANCODE_SPACE]; space_changes += before != held[SDL_SCANCODE_SPACE];
    return !stop;
}
static const char *usual(int player, int action) { (void)player; return action == A_START ? "ENTER" : NULL; }
static bool keys_path(wchar_t *path, size_t capacity) { return swprintf(path, capacity, L"%ls", L"pad-keys.cfg") > 0; }
static const char *capture_name;
static void capture(SDL_Renderer *renderer, const char *name) {
    int w = 0, h = 0;
    SDL_GetRendererOutputSize(renderer, &w, &h);
    SDL_Surface *surface = SDL_CreateRGBSurfaceWithFormat(0, w, h, 32, SDL_PIXELFORMAT_ARGB8888);
    CHECK(surface != NULL);
    if (!surface) return;
    CHECK(SDL_RenderReadPixels(renderer, NULL, SDL_PIXELFORMAT_ARGB8888, surface->pixels, surface->pitch) == 0);
    CHECK(SDL_SaveBMP(surface, name) == 0);
    SDL_FreeSurface(surface);
}
static void before_present(SDL_Renderer *renderer) { if (capture_name) { capture(renderer, capture_name); capture_name = NULL; } }

/* ---- the two controllers ---- */
static SDL_Joystick *stick[2];
static void button(int pad, SDL_GameControllerButton which, bool down) {
    if (stick[pad]) CHECK(SDL_JoystickSetVirtualButton(stick[pad], which, down ? 1 : 0) == 0);
}
/* a key as SDL tells it: its place, and the letter printed there on the player's keyboard */
static void typed(SDL_Scancode code, SDL_Keycode printed) {
    SDL_Event event;
    memset(&event, 0, sizeof event);
    event.type = SDL_KEYDOWN; event.key.state = SDL_PRESSED;
    event.key.keysym.scancode = code; event.key.keysym.sym = printed;
    SDL_PushEvent(&event);
    event.type = SDL_KEYUP; event.key.state = SDL_RELEASED;
    SDL_PushEvent(&event);
}
static void key(SDL_Scancode code) { typed(code, SDL_GetKeyFromScancode(code)); }
static void page(int player, int row) { RrhkUi *ui = rrhk_ui(); ui->menu = RRHK_MENU_CONTROLS; ui->player = player; ui->gamepad_page = 1; ui->row = row; }
static bool choosing(void) {      /* only the chooser takes the release-less B of the pad: ask its event function with nothing it uses */
    SDL_Event probe;
    memset(&probe, 0, sizeof probe);
    probe.type = SDL_KEYDOWN; probe.key.repeat = 1;
    return rrhk_pad_key_event(&probe, false);
}
static void swipe(void) {      /* a finger that crosses the picture sideways: the page would turn */
    SDL_Event event;
    memset(&event, 0, sizeof event);
    event.type = SDL_FINGERDOWN; event.tfinger.fingerId = 7; event.tfinger.x = 0.8f; event.tfinger.y = 0.5f; SDL_PushEvent(&event);
    event.type = SDL_FINGERMOTION; event.tfinger.x = 0.2f; SDL_PushEvent(&event);
    event.type = SDL_FINGERUP; SDL_PushEvent(&event);
}
#define PRESS(b) button(0, SDL_CONTROLLER_BUTTON_##b, true)
#define LET_GO(b) button(0, SDL_CONTROLLER_BUTTON_##b, false)

/* ---- the scripts, one step per loop iteration ---- */
static void script_old(void) {
    RrhkUi *ui = rrhk_ui();
    switch (step++) {
    case 0:
        CHECK(ui->buttons[0][A_FIRE] == SDL_CONTROLLER_BUTTON_Y);                         /* the player's own, at its place */
        CHECK(ui->buttons[0][A_UP] == SDL_CONTROLLER_BUTTON_DPAD_UP && ui->buttons[0][A_START] == SDL_CONTROLLER_BUTTON_START);
        CHECK(ui->keys[0][A_FIRE] == SDL_SCANCODE_F && ui->keys[0][A_LEFT] == SDL_SCANCODE_LEFT);
        CHECK(ui->buttons[0][A_KEY1] == SDL_CONTROLLER_BUTTON_X);                         /* free: its default */
        CHECK((int)ui->buttons[0][A_KEY1 + 1] == -1);                                     /* Y is Fire's */
        CHECK((int)ui->buttons[0][A_KEY1 + 2] == -1);                                     /* LB is the quick save's */
        CHECK(ui->buttons[0][A_KEY1 + 3] == SDL_CONTROLLER_BUTTON_RIGHTSHOULDER);
        CHECK(ui->buttons[1][A_KEY1 + 1] == SDL_CONTROLLER_BUTTON_Y && ui->buttons[1][A_KEY1 + 2] == SDL_CONTROLLER_BUTTON_LEFTSHOULDER);   /* player 2's are free */
        for (int p = 0; p < 2; ++p) for (int a = 0; a < ACTIONS; ++a) CHECK(!rrhk_pad_key(p, a));
        PRESS(X); break;
    case 1: break;
    case 2: CHECK(word[0] == 1u << A_KEY1 && rest[0] == word[0] && !held[SDL_SCANCODE_P]); LET_GO(X); break;        /* a « Key » row without a key: nothing pressed */
    /* with the pad alone: Left -> O (third row of the grid's letters) */
    case 3: page(0, A_LEFT); PRESS(Y); break;
    case 4: LET_GO(Y); break;
    case 5: CHECK(choosing()); PRESS(DPAD_DOWN); break;                                   /* from « Joystick » to the first row */
    case 6: LET_GO(DPAD_DOWN); break;
    case 7: PRESS(DPAD_DOWN); break;
    case 8: LET_GO(DPAD_DOWN); break;
    case 9: PRESS(DPAD_LEFT); break;                                                      /* Q wraps to P */
    case 10: LET_GO(DPAD_LEFT); break;
    case 11: PRESS(DPAD_LEFT); break;
    case 12: LET_GO(DPAD_LEFT); capture_name = "padkeys-grid.bmp"; break;
    case 13: PRESS(A); break;
    case 14: LET_GO(A); break;
    case 15: CHECK(!choosing() && rrhk_pad_key(0, A_LEFT) == SDL_SCANCODE_O && ui->menu == RRHK_MENU_CONTROLS && ui->row == A_LEFT); break;
    /* with the keyboard: the letter printed on the key on every layout, the others by their place */
    case 16: page(0, A_UP); key(SDL_SCANCODE_K); break;
    case 17: CHECK(choosing()); typed(SDL_SCANCODE_Q, SDLK_a); break;                     /* AZERTY: the key printed A */
    case 18: CHECK(!choosing() && rrhk_pad_key(0, A_UP) == SDL_SCANCODE_A); page(0, A_FIRE); key(SDL_SCANCODE_K); break;
    case 19: typed(SDL_SCANCODE_F13, SDLK_F13); break;
    case 20: CHECK(choosing() && ui->status[0] && !rrhk_pad_key(0, A_FIRE)); key(SDL_SCANCODE_SPACE); break;
    case 21: CHECK(rrhk_pad_key(0, A_FIRE) == SDL_SCANCODE_SPACE && !ui->status[0]); page(0, A_KEY1); key(SDL_SCANCODE_K); break;
    case 22: CHECK(choosing()); swipe(); key(SDL_SCANCODE_ESCAPE); break;               /* the chooser open, no page turns */
    case 23: CHECK(!choosing() && ui->menu == RRHK_MENU_CONTROLS && ui->player == 0 && ui->row == A_KEY1 && !rrhk_pad_key(0, A_KEY1)); key(SDL_SCANCODE_K); break;
    case 24: typed(SDL_SCANCODE_KP_ENTER, SDLK_KP_ENTER); break;                          /* the machine has one ENTER */
    case 25: CHECK(rrhk_pad_key(0, A_KEY1) == SDL_SCANCODE_RETURN); page(0, A_START); key(SDL_SCANCODE_K); break;
    case 26: typed(SDL_SCANCODE_RCTRL, SDLK_RCTRL); break;
    case 27: CHECK(rrhk_pad_key(0, A_START) == SDL_SCANCODE_LCTRL); page(0, A_PAUSE); key(SDL_SCANCODE_K); break;
    case 28: CHECK(!choosing()); page(1, A_DOWN); key(SDL_SCANCODE_K); break;             /* Pause is Retro-Recomp's: no key there */
    case 29: key(SDL_SCANCODE_M); break;
    case 30: CHECK(rrhk_pad_key(1, A_DOWN) == SDL_SCANCODE_M && !rrhk_pad_key(0, A_DOWN)); page(0, A_UP); capture_name = "padkeys-page.bmp"; break;
    /* in play */
    case 31: CHECK(rrhk_menu_state() == 1); ui->menu = 0; break;      /* what is held as a menu closes stays the menu's: the presses come after */
    case 32: PRESS(DPAD_LEFT); button(1, SDL_CONTROLLER_BUTTON_DPAD_DOWN, true); break;
    case 33: break;
    case 34: rrhk_screen_key(SDL_SCANCODE_Q, true); rrhk_screen_key(SDL_SCANCODE_F1, true);      /* a keyboard drawn on the screen; the computer has no F1 */
             CHECK(rrhk_menu_state() == 0 && !held[SDL_SCANCODE_Q]);
             CHECK(word[0] == 1u << A_LEFT && rest[0] == 0 && held[SDL_SCANCODE_O]);      /* the key, not the joystick */
             CHECK(word[1] == 1u << A_DOWN && rest[1] == 0 && held[SDL_SCANCODE_M]);
             LET_GO(DPAD_LEFT); button(1, SDL_CONTROLLER_BUTTON_DPAD_DOWN, false); PRESS(DPAD_DOWN); break;
    case 35: CHECK(held[SDL_SCANCODE_Q] && !held[SDL_SCANCODE_F1]); rrhk_screen_key(SDL_SCANCODE_Q, false); rrhk_screen_key(SDL_SCANCODE_F1, false); break;
    case 36: CHECK(!held[SDL_SCANCODE_Q]);
             CHECK(word[0] == 1u << A_DOWN && rest[0] == word[0] && !held[SDL_SCANCODE_O] && !held[SDL_SCANCODE_M]);     /* a control without a key */
             LET_GO(DPAD_DOWN); key(SDL_SCANCODE_F6); break;
    case 37: CHECK(ui->autofire); PRESS(Y); space_frames = space_changes = 0; break;      /* Fire, with autofire, on SPACE */
    case 50: CHECK(space_frames > 2 && space_changes > 3 && rest[0] == 0); LET_GO(Y); key(SDL_SCANCODE_F6); break;
    case 52: stop = true; break;
    default: break;
    }
}
static void script_again(void) {
    switch (step++) {
    case 0:
        CHECK(rrhk_pad_key(0, A_LEFT) == SDL_SCANCODE_O && rrhk_pad_key(0, A_UP) == SDL_SCANCODE_A && rrhk_pad_key(0, A_FIRE) == SDL_SCANCODE_SPACE);
        CHECK(rrhk_pad_key(0, A_KEY1) == SDL_SCANCODE_RETURN && rrhk_pad_key(0, A_START) == SDL_SCANCODE_LCTRL && rrhk_pad_key(1, A_DOWN) == SDL_SCANCODE_M);
        page(0, A_LEFT); PRESS(Y); break;                                                 /* back to the joystick: the cell above the grid */
    case 1: LET_GO(Y); break;
    case 2: PRESS(DPAD_UP); break;
    case 3: LET_GO(DPAD_UP); break;
    case 4: PRESS(DPAD_UP); break;
    case 5: LET_GO(DPAD_UP); break;
    case 6: PRESS(A); break;
    case 7: LET_GO(A); break;
    case 8: CHECK(!rrhk_pad_key(0, A_LEFT) && rrhk_pad_key(0, A_UP) == SDL_SCANCODE_A); page(0, rrhk_page_rows() - 1); key(SDL_SCANCODE_RETURN); break;
    case 9: for (int a = 0; a < ACTIONS; ++a) CHECK(!rrhk_pad_key(0, a));
            CHECK(rrhk_pad_key(1, A_DOWN) == SDL_SCANCODE_M);
            CHECK(rrhk_ui()->buttons[0][A_FIRE] == SDL_CONTROLLER_BUTTON_A);
            stop = true; break;
    default: break;
    }
}
static void script_damaged(void) {
    if (!step++) for (int p = 0; p < 2; ++p) for (int a = 0; a < ACTIONS; ++a) CHECK(!rrhk_pad_key(p, a));
    stop = true;
}
static void script_console(void) {
    switch (step++) {
    case 0: page(0, A_LEFT); key(SDL_SCANCODE_K); break;
    case 1: CHECK(!choosing()); PRESS(Y); break;
    case 2: CHECK(!choosing()); LET_GO(Y); rrhk_ui()->menu = 0; break;
    case 3: PRESS(DPAD_LEFT); break;   /* after the menu closed: held as it closed, it would stay the menu's */
    case 4: break;
    case 5: CHECK(word[0] == 1u << A_LEFT && rest[0] == word[0]); LET_GO(DPAD_LEFT); stop = true; break;
    default: break;
    }
}
static void (*script)(void);
static void frame_start(void *window, void *renderer) { (void)window; (void)renderer; if (!stop) script(); if (stop) rrhk_ui()->menu = 0; }

static RrhkMachine machine = {
    .ini_section = L"TestKeys", .console_name = "Test computer", .table_players = 2, .players = players,
    .actions = actions, .action_count = ACTIONS, .up = A_UP, .down = A_DOWN, .left = A_LEFT, .right = A_RIGHT, .start = A_START,
    .max_width = PIC_W, .max_height = PIC_H, .frame_seconds = 1.0 / 60.0, .indexed_bindings = true, .combo_actions = 1u << A_PAUSE,
    .guest_keys = keys, .guest_key_count = sizeof keys / sizeof keys[0], .guest_key_columns = COLUMNS, .key_rows = A_KEY1 + 1,
    .pad_default = usual, .pad_keys_path = keys_path,
    .reset = reset, .run_frame = run_frame, .pause = pause_machine, .pixels = pixels,
    .visible_width = width, .visible_height = height, .raster_height = height, .display_width = width,
    .audio = audio, .interpreted = zero, .audio_interpreted = zero,
    .frame_start = frame_start, .before_present = before_present, .native_caption = RRHK_CORE_CAPTION};
const RrhkMachine *rrhk_adapter(void) { return &machine; }

int main(int argc, char **argv) {
    const char *run = argc > 1 ? argv[1] : "";
    SDL_SetMainReady();
    if (SDL_Init(SDL_INIT_GAMECONTROLLER) != 0) { fprintf(stderr, "SDL: %s\n", SDL_GetError()); return 2; }
    for (int i = 0; i < PIC_W * PIC_H; ++i) picture[i] = 0xff204060u;
    script = !strcmp(run, "old") ? script_old : !strcmp(run, "again") ? script_again : !strcmp(run, "damaged") ? script_damaged : script_console;
    if (script == script_console) { machine.guest_keys = NULL; machine.guest_key_count = machine.guest_key_columns = machine.key_rows = 0; machine.action_count = A_KEY1; }
    for (int p = 0; p < 2; ++p) {
        SDL_VirtualJoystickDesc desc;
        SDL_zero(desc);
        desc.version = SDL_VIRTUAL_JOYSTICK_DESC_VERSION;
        desc.type = SDL_JOYSTICK_TYPE_GAMECONTROLLER;
        desc.naxes = SDL_CONTROLLER_AXIS_MAX; desc.nbuttons = SDL_CONTROLLER_BUTTON_MAX;
        desc.name = p ? "Virtual pad 2" : "Virtual pad 1";
        const int index = SDL_JoystickAttachVirtualEx(&desc);
        CHECK(index >= 0);
        stick[p] = index >= 0 ? SDL_JoystickOpen(index) : NULL;
        CHECK(stick[p] != NULL);
        if (stick[p]) {
            SDL_JoystickSetVirtualAxis(stick[p], SDL_CONTROLLER_AXIS_TRIGGERLEFT, -32768);
            SDL_JoystickSetVirtualAxis(stick[p], SDL_CONTROLLER_AXIS_TRIGGERRIGHT, -32768);
        }
    }
    CHECK(rrhk_main(&machine, "Pad keys", 2) == 0);
    CHECK(stop);
    for (int p = 0; p < 2; ++p) if (stick[p]) SDL_JoystickClose(stick[p]);
    SDL_Quit();
    if (failures) { fprintf(stderr, "%s: %d of %d checks failed\n", run, failures, checks); return 1; }
    printf("PASS %s: %d checks\n", run, checks);
    return 0;
}
