/* A fake machine for the host kit's multiplayer session (tools/hostkit_session_selftest.py). Its whole state is a 64-bit
 * accumulator that folds every port's word of every frame (players 3 and 4 read through rrhk_pad_word, as CPS-1 and the PC
 * Engine do), so a wrong word, a frame run twice or a snapshot that does not restore changes its digest. The scripted worker
 * computes the same fold in Python. A restart folds a constant into the accumulator (the frame count goes on), so a restart
 * missing, doubled or at another frame changes the digest too. At the end it prints one line: frames, live and silent runs,
 * quick-state calls, restarts, digest.
 *
 * Original Retro-Recomp code, MIT. No ROM. */
#define SDL_MAIN_HANDLED
#include <SDL.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>
#include "display_settings.h"
#include "hostkit/hostkit.h"
#include "retro_menu.h"
#include "hostkit/hostkit_internal.h"         /* the options page, pressed as a player would (SESSION_FAKE_PRECISION_AT) */

/* What a game links beside the kit and this fake does not need (as tools/hostkit_capabilities/checks.c). */
int rr_feedback_toggle(void) { return 0; }
const char *rr_feedback_label(void) { return "F12 Record fallback hints: OFF"; }
int rr_feedback_pending(void) { return 0; }
void rr_feedback_finish(void) {}
const void *rr_resource(unsigned id, size_t *size) { (void)id; *size = 0; return NULL; }

enum { A, B, SELECT, START, UP, DOWN, LEFT, RIGHT, ACTIONS };
static const RrhkAction actions[ACTIONS] = {
    {"A", L"A", 128, RRHK_FACE}, {"B", L"B", 64, RRHK_FACE}, {"Select", L"Select", 32, RRHK_SYSTEM},
    {"Start", L"Start", 16, RRHK_SYSTEM}, {"Up", L"Up", 8, RRHK_DIR}, {"Down", L"Down", 4, RRHK_DIR},
    {"Left", L"Left", 2, RRHK_DIR}, {"Right", L"Right", 1, RRHK_DIR}};

typedef struct { uint64_t acc; uint32_t frames; } State;
static State state = {0x9e3779b97f4a7c15ull, 0};
static uint32_t picture[16 * 16];
static unsigned live_runs, silent_runs, quick_calls, effects_off_runs, option_calls, resets;
static bool effects_allowed = true;
static unsigned effects_on_in_session = 0;     /* frames run with side effects on (never, in a session) */
/* SESSION_FAKE_DRIVEN=1: the fake is a driven machine (RrhkMachine.driven, as the Master System, the Game Boy and the MSX):
 * it calls rrhk_open, runs its own frame each time rrhk_frame_done returns true (run_frame only hands the words over), and
 * restarts by unwinding (rrhk_stop, then the shell closes and opens again). */
static bool driven, reopen;
/* SESSION_FAKE_SAVE_NOTICE=n: what became of this PC's own save (hostkit.h RRHK_SAVE_*); `save_said`: the player read of it. */
static unsigned save_answer;
static bool save_said;
static unsigned save_notice(void) { return save_answer; }
static void save_words(void) { if (strstr(rrhk_ui()->status, "nothing is saved")) save_said = true; }
/* SESSION_FAKE_STICKS=1: a machine with sticks (RrhkMachine.analog_sticks): every port's sticks fold into the state too. */
static bool sticks;
/* SESSION_FAKE_GUNS=1 or 2: a light-gun game (RrhkMachine.pointer), two guns at 2 (pointer_players): every gun's pointer of
 * the frame folds into the state (session ABI 10). */
static int gun_count;
static RrhkPointer guns[2] = {{.x = -1, .y = -1, .offscreen = true}, {.x = -1, .y = -1, .offscreen = true}};
/* As the Light Phaser's and the Zapper's adapters: nothing is aimed while this PC's menu is open, alone only; in a session the
 * frame's pointer always counts (the menu is this PC's, the frame every seat's). SESSION_FAKE_GUN_MENU=1 is the positive control:
 * the adapters' rule before session ABI 10 (the menu always wins), which a menu opened during a correction must catch. */
static bool gun_menu_always;
static void gun_input(int player, RrhkPointer p) {
    if (rrhk_ui()->menu && (gun_menu_always || !rrhk_session_active())) return;
    if (player >= 0 && player < 2) guns[player] = p;
}
/* SESSION_FAKE_SAVE=n: a 64-byte battery whose bytes come from n (each copy its own save); it folds into the state at
* power-on, and the host's bytes replace it in a session (session ABI 8). */
static uint8_t battery[64];
static bool has_battery;
static uint16_t held1, held2;
/* SESSION_FAKE_MENU_AT=n: the player opens Help (F1) during frame n - 1 and closes it (Esc) thirty iterations later, while
 * the session may be paused and no frame runs: the menu's pause request and its end must both reach the worker. */
static unsigned menu_at, menu_countdown;
static char f1_keys[400] = "-";
static void f1_keep(void);
/* SESSION_FAKE_RESTART_AT=n: the player presses Shift+F1 during frame n - 1 (alone: the game restarts before frame n; in a
 * session: the host's request goes to the worker, a guest is told only the host can). */
static unsigned restart_at;
/* SESSION_FAKE_LOAD_AT=n: the player presses F9 once, during frame n - 1 (F8 is pressed during frame 9 in every run). In a
 * session the host's F8 / F9 are requests for everyone (session ABI 4); a guest is told only the host can. */
static unsigned load_at;
static bool load_pressed;
/* SESSION_FAKE_CHAT_AT=n: during frame n - 1 the player opens the chat (Y: its own text event is not typed) and types "Hello
 * there"; Enter sends it twenty iterations later, while the frames go on (the chat asks no pause). */
static unsigned chat_at, chat_countdown;
/* SESSION_FAKE_PASS_TILE=1: the pass goes through F2's tile with the keys (F2, Left three times, Enter: a guest holder's row ends
 * with Chat, Pass, Help, Quit), one key per iteration, instead of the call. */
static bool pass_tile;
static unsigned tile_step;
/* SESSION_FAKE_HUB_AT=n (15 December 2026): during frame n - 1 the player opens F2, the tiles of a match at their fullest (the host, controls in
 * turns, a machine with two pages of its own: SESSION_FAKE_HUB_PAGES=1), then goes to the last tile (Left from the first) and closes them. The
 * tiles' lines go in the RESULT (hub=4+4+4); with SESSION_FAKE_HUB_SHOT=<folder> the window is saved there at 1280 x 960 on the first tile
 * and on the last (hub-first.bmp, hub-last.bmp), the pictures of D67. */
static unsigned hub_at, hub_step;
static bool fast_refused;
static char hub_lines[40] = "-", hub_shot[600], frame_note[8] = "-", frame_said[96] = "-";      /* D68: offered in a match, on each PC for itself */
static void hub_save(SDL_Renderer *renderer, const char *name) {
    char path[700];
    int w = 0, h = 0;
    if (!hub_shot[0] || !renderer || SDL_GetRendererOutputSize(renderer, &w, &h) != 0) return;
    snprintf(path, sizeof path, "%s/%s", hub_shot, name);
    SDL_Surface *shot = SDL_CreateRGBSurfaceWithFormat(0, w, h, 32, SDL_PIXELFORMAT_ARGB8888);
    if (shot && SDL_RenderReadPixels(renderer, NULL, SDL_PIXELFORMAT_ARGB8888, shot->pixels, shot->pitch) == 0) SDL_SaveBMP(shot, path);
    if (shot) SDL_FreeSurface(shot);
}
static void page_body(RrhkUi *ui, const RrhkMenuCtx *ctx) { (void)ui; rrhk_menu_line(ctx, 40, "Switch A: ON"); }
static const RrhkPage dip_page = {"Retro-Recomp - DIP switches", NULL, page_body, NULL, true};
static const RrhkPage test_page = {"Retro-Recomp - Test menu", NULL, page_body, NULL, false};
static void text(const char *t) {
    SDL_Event event; SDL_zero(event);
    event.type = SDL_TEXTINPUT;
    SDL_strlcpy(event.text.text, t, sizeof event.text.text);
    SDL_PushEvent(&event);
}
static void key_with(SDL_Scancode code, SDL_Keycode sym, Uint16 mod) {
    SDL_Event event; SDL_zero(event);
    event.type = SDL_KEYDOWN; event.key.keysym.scancode = code; event.key.keysym.sym = sym; event.key.keysym.mod = mod;
    SDL_PushEvent(&event);
    event.type = SDL_KEYUP; SDL_PushEvent(&event);
}
static void key(SDL_Scancode code, SDL_Keycode sym) { key_with(code, sym, KMOD_NONE); }
static void frame_start(void *window, void *renderer) {
    save_words();
    (void)window; (void)renderer;
    if (menu_countdown == 5) f1_keep();
    if (menu_countdown && !--menu_countdown) key(SDL_SCANCODE_ESCAPE, SDLK_ESCAPE);
    if (chat_countdown && !--chat_countdown) key(SDL_SCANCODE_RETURN, SDLK_RETURN);
    if (tile_step) {
        static const SDL_Scancode steps[5] = {SDL_SCANCODE_F2, SDL_SCANCODE_LEFT, SDL_SCANCODE_LEFT, SDL_SCANCODE_LEFT, SDL_SCANCODE_RETURN};
        static const SDL_Keycode syms[5] = {SDLK_F2, SDLK_LEFT, SDLK_LEFT, SDLK_LEFT, SDLK_RETURN};
        key(steps[tile_step - 1], syms[tile_step - 1]);
        tile_step = tile_step < 5 ? tile_step + 1 : 0;
    }
    if (hub_step) {
        ++hub_step;
        if (hub_step == 2 && hub_shot[0]) SDL_SetWindowSize((SDL_Window *)window, 1280, 960);
        if (hub_step == 8) {
            hub_save((SDL_Renderer *)renderer, "hub-first.bmp");
            int counts[8];
            const int lines = rrhk_hub_lines(counts, 8);
            size_t used = 0;
            for (int i = 0; i < lines && used + 4 < sizeof hub_lines; ++i) used += (size_t)snprintf(hub_lines + used, sizeof hub_lines - used, "%s%d", i ? "+" : "", counts[i]);
            key(SDL_SCANCODE_LEFT, SDLK_LEFT);
            char note[96];
            rrhk_hub_frame_note(note, sizeof note);          /* the Display tile's second line: none in a match */
            snprintf(frame_note, sizeof frame_note, "%d", note[0] != 0);
        }
        if (hub_step == 12) hub_save((SDL_Renderer *)renderer, "hub-last.bmp");
        /* then Ctrl+F4 in play; what it said is read when the game ends (within its 2.2 s) */
        if (hub_step == 13) { key(SDL_SCANCODE_ESCAPE, SDLK_ESCAPE); key_with(SDL_SCANCODE_F4, SDLK_F4, KMOD_LCTRL); }
        /* issue 48: Fast forward's key in a match says it is refused */
        if (hub_step == 16) key(SDL_SCANCODE_TAB, SDLK_TAB);
        if (hub_step == 17) { fast_refused = !strcmp(rrhk_ui()->status, "Not during a multiplayer game") && !rrhk_ui()->fast_hold; hub_step = 0; }
    }
}

/* The fold the worker repeats: splitmix64 of the accumulator mixed with the four words and the frame. */
static uint64_t mix(uint64_t x) {
    x += 0x9e3779b97f4a7c15ull;
    x = (x ^ (x >> 30)) * 0xbf58476d1ce4e5b9ull;
    x = (x ^ (x >> 27)) * 0x94d049bb133111ebull;
    return x ^ (x >> 31);
}

static int players(void) { return 4; }
static int size16(void) { return 16; }
static const uint32_t *pixels(void) { return picture; }
/* The fold's restart: "RESET" mixed into the accumulator, the frame count kept (tools/hostkit_session_selftest.py digest_of). */
static uint64_t mix(uint64_t x);
static void reset(void) {
    state.acc = mix(state.acc ^ 0x5245534554ull); ++resets;
    if (driven) { reopen = true; rrhk_stop(); }      /* the guest unwinds after this frame, as Shift+F1 on a driven machine */
}
static void pause_machine(bool paused) { (void)paused; }
static size_t audio(int16_t *pcm, size_t capacity) { (void)pcm; (void)capacity; return 0; }
static uint64_t zero(void) { return 0; }

/* SESSION_FAKE_SLOW_MS=n: every frame (live or silent) costs n ms more, a stand-in for a heavy machine on a slow PC (the
 * rollback tier's safety floor). A sleep, never a busy loop. */
static unsigned slow_ms;
/* SESSION_FAKE_OPTION_AT=n: at frame n the fake's run-changing option changes from speed=1 to speed=2, as the host's F5 on a
 * sprite or clock option does (session ABI 9: the host's game sends RELAUNCH and runs no more frame). */
static unsigned option_at, speed = 1;
/* SESSION_FAKE_PRECISION=v: a machine with a Precision row (G10) whose saved choice is v (0 or 1). precision() keeps what a
 * player sets (0, 1: `precision_saves` counts it, as a machine writes its config) and applies the kit's match value without
 * keeping it (RRHK_PRECISION_MATCH + v). SESSION_FAKE_PRECISION_AT=n: at frame n this seat presses the row on the kit's options
 * page, as a player would: the host's press is kept and asks for the relaunch, a guest's is refused. */
static int precision_saved = -1, precision_now, precision_saves, precision_refused;
static unsigned precision_at;
static bool precision(int set) {
    if (set == 0 || set == 1) { precision_now = precision_saved = set; ++precision_saves; }
    else if (set == RRHK_PRECISION_MATCH || set == RRHK_PRECISION_MATCH + 1) precision_now = set - RRHK_PRECISION_MATCH;
    return precision_now != 0;
}
static void press_precision(void) {
    rrhk_option_select(rrhk_option_index(RRHK_KEY_PRECISION));
    SDL_Event enter;
    SDL_zero(enter);
    enter.type = SDL_KEYDOWN; enter.key.state = SDL_PRESSED; enter.key.keysym.scancode = SDL_SCANCODE_RETURN;
    rrhk_option_page_event(NULL, &enter);
    precision_refused += !strcmp(rrhk_ui()->status, "Set by the host in multiplayer");
}
/* SESSION_FAKE_KEYS=1: a computer whose keyboard the host types on (session ABI 9): its LOCAL carries this PC's keys (the
 * letter key of frame % 26 while it types), and the keys of every RUN fold into the state. */
static bool typing_keys;
/* SESSION_FAKE_PASS_AT=n: at frame n the player passes the shared controls (rrhk_session_pass(-1): F2's tile or the pad's
 * combination; session ABI 9); the RESULT says who holds them at the end, as the worker's TURNS said. */
static unsigned pass_at;
static bool session_keys(uint8_t *bits) {
    uint8_t state_keys[SDL_NUM_SCANCODES];
    memset(state_keys, 0, sizeof state_keys);
    state_keys[SDL_SCANCODE_A + state.frames % 26] = 1;
    rrhk_keys_pack(state_keys, bits);
    return true;
}
size_t rrhk_pad_keys_options(char *out, size_t capacity);      /* hostkit_internal.h */
static uint64_t pad_keys_frame(uint16_t p1, uint16_t p2);
static wchar_t pad_keys_file[1024];
static int last_holder = -9, last_link = -1, last_seat = -9;
static bool step(uint16_t p1, uint16_t p2) {
    save_words();
    last_holder = rrhk_session_holder();
    last_link = rrhk_session_link() ? rrhk_session_ports() : 0;      /* SESSION_FAKE_LINK: the consoles of a link session */
    last_seat = rrhk_session_seat();
    if (slow_ms) SDL_Delay(slow_ms);
    const uint16_t p3 = rrhk_pad_word(2, state.frames), p4 = rrhk_pad_word(3, state.frames);
    const uint64_t words = (uint64_t)p1 | (uint64_t)p2 << 16 | (uint64_t)p3 << 32 | (uint64_t)p4 << 48;
    state.acc = mix(state.acc ^ words ^ ((uint64_t)state.frames << 7));
    if (sticks) for (int p = 0; p < 4; ++p) {
        int16_t axes[RRHK_AXES];
        rrhk_pad_axes(p, state.frames, axes);
        state.acc = mix(state.acc ^ ((uint64_t)(uint16_t)axes[0] | (uint64_t)(uint16_t)axes[1] << 16 |
                                     (uint64_t)(uint16_t)axes[2] << 32 | (uint64_t)(uint16_t)axes[3] << 48));
    }
    for (int g = 0; g < gun_count; ++g) {
        const RrhkPointer p = guns[g];
        const uint64_t bits = (uint64_t)((p.fire ? 1 : 0) | (p.aux ? 2 : 0) | (p.secondary ? 4 : 0) | (p.start ? 8 : 0) |
                                         (p.pause ? 16 : 0) | (p.turbo ? 32 : 0) | (p.offscreen ? 64 : 0));
        state.acc = mix(state.acc ^ ((uint64_t)(uint16_t)p.x | (uint64_t)(uint16_t)p.y << 16 | bits << 32 |
                                     (uint64_t)(g + 1) << 40));
    }
    if (typing_keys) {
        uint8_t typed[SDL_NUM_SCANCODES], bits[RRHK_SESSION_KEY_BYTES];
        const bool on = rrhk_session_keys(typed);
        rrhk_keys_pack(typed, bits);
        uint64_t low = 0, high = 0;
        for (int b = 0; b < 8; ++b) { low |= (uint64_t)bits[b] << (8 * b); high |= (uint64_t)bits[8 + b] << (8 * b); }
        state.acc = mix(state.acc ^ low ^ (on ? 1u : 0u));
        state.acc = mix(state.acc ^ high);
    }
    if (pad_keys_file[0]) state.acc = mix(state.acc ^ pad_keys_frame(p1, p2));
    if (option_at && state.frames + 1 == option_at && !rrhk_session_silent()) speed = 2;
    if (precision_at && state.frames + 1 == precision_at && !rrhk_session_silent()) press_precision();
    if (pass_at && state.frames + 1 == pass_at && !rrhk_session_silent()) {
        if (pass_tile) tile_step = 1;
        else rrhk_session_pass(-1);
    }
    ++state.frames;
    if (rrhk_session_silent()) ++silent_runs; else ++live_runs;
    if (!effects_allowed) ++effects_off_runs;
    else ++effects_on_in_session;                 /* every frame of these scenarios is a session frame */
    picture[state.frames % 256] = (uint32_t)state.acc;
    /* frame 10 of the run: the player presses F8 (alone: the quick-state file; in a session: the host's request for everyone,
     * refused for a guest) */
    if (menu_at && state.frames == menu_at && !rrhk_session_silent()) { key(SDL_SCANCODE_F1, SDLK_F1); menu_countdown = 30; }
    if (hub_at && state.frames == hub_at && !rrhk_session_silent()) { key(SDL_SCANCODE_F2, SDLK_F2); hub_step = 1; }
    if (restart_at && state.frames == restart_at && !rrhk_session_silent()) key_with(SDL_SCANCODE_F1, SDLK_F1, KMOD_LSHIFT);
    if (load_at && !load_pressed && state.frames == load_at && !rrhk_session_silent()) {
        load_pressed = true;
        key(SDL_SCANCODE_F9, SDLK_F9);
    }
    if (chat_at && state.frames == chat_at && !rrhk_session_silent()) {
        key(SDL_SCANCODE_Y, SDLK_y); text("y"); text("Hello there");
        chat_countdown = 20;
    }
    if (state.frames == 10 && !rrhk_session_silent()) {
        SDL_Event event; SDL_zero(event);
        event.type = SDL_KEYDOWN; event.key.keysym.scancode = SDL_SCANCODE_F8; event.key.keysym.sym = SDLK_F8;
        SDL_PushEvent(&event);
        event.type = SDL_KEYUP; SDL_PushEvent(&event);
    }
    return true;
}

static bool run_frame(uint16_t p1, uint16_t p2) {
    if (!driven) return step(p1, p2);
    held1 = p1; held2 = p2;                  /* the guest runs the frame after rrhk_frame_done returns */
    return true;
}

static bool late_path;               /* the state file has its name from the third frame (the Game Boy) */
static bool quick_path(wchar_t *path, size_t capacity) {
    if (late_path && state.frames < 3) return false;
    swprintf(path, capacity, L"session-fake.state");
    return true;
}
static bool quick_ready(void) { return true; }
static bool quick_file(const wchar_t *path, bool load) { (void)path; (void)load; ++quick_calls; return true; }

static void battery_fold(void) {
    for (size_t i = 0; i < sizeof battery; i += 8) {
        uint64_t word = 0;
        for (int b = 0; b < 8; ++b) word |= (uint64_t)battery[i + b] << (8 * b);
        state.acc = mix(state.acc ^ word);
    }
}
static size_t session_save(void *out, size_t capacity) {
    if (!has_battery) return 0;
    if (out && capacity >= sizeof battery) memcpy(out, battery, sizeof battery);
    return sizeof battery;
}
/* The host's save written back at a clean end of the match: the fake says it, with its battery's first word and whether a
 * frame of the match ever had its side effects on (never, in a session). */
static bool session_save_commit(void) {
    uint64_t word = 0;
    for (int b = 0; b < 8; ++b) word |= (uint64_t)battery[b] << (8 * b);
    fprintf(stderr, "[fake] commit %016llx effects-on-frames %u\n", (unsigned long long)word, effects_on_in_session);
    return true;
}
static bool session_save_put(const void *in, size_t size) {
    if (!has_battery || size != sizeof battery) return false;
    memcpy(battery, in, sizeof battery);
    state.acc = 0x9e3779b97f4a7c15ull; state.frames = 0;      /* power-on again with the host's battery */
    battery_fold();
    return true;
}

static size_t snap_bound(void) { return sizeof state; }
static size_t snap_save(void *buffer, size_t capacity) {
    if (capacity < sizeof state) return 0;
    memcpy(buffer, &state, sizeof state);
    return sizeof state;
}
static bool snap_load(const void *buffer, size_t size) {
    if (size != sizeof state) return false;
    memcpy(&state, buffer, sizeof state);
    return true;
}
/* SESSION_FAKE_IMAGE=1: a machine whose late-join state is not its snapshot (session ABI 11, image_*): the image is its own
 * format ("IMG1" and the state), which snap_load refuses, so a join that loads through snap_load instead of image_load fails. */
static size_t image_bound(void) { return 4 + sizeof state; }
static size_t image_save(void *buffer, size_t capacity) {
    if (capacity < 4 + sizeof state) return 0;
    memcpy(buffer, "IMG1", 4);
    memcpy((uint8_t *)buffer + 4, &state, sizeof state);
    return 4 + sizeof state;
}
static bool image_load(const void *buffer, size_t size) {
    if (size != 4 + sizeof state || memcmp(buffer, "IMG1", 4)) return false;
    memcpy(&state, (const uint8_t *)buffer + 4, sizeof state);
    return true;
}
static uint64_t digest(void) { return state.acc ^ state.frames; }
static void side_effects(bool allowed) { effects_allowed = allowed; }
static bool session_option(const char *key, const char *value) {
    ++option_calls;
    if (strcmp(key, "speed") || (strcmp(value, "1") && strcmp(value, "2"))) return false;
    speed = (unsigned)(value[0] - '0');
    return true;
}

/* The fake's run-changing option, as a machine says its own in HELLO (session ABI 6). */
static size_t session_options(char *out, size_t capacity) {
    const int n = snprintf(out, capacity, "speed=%u", speed);
    return n > 0 && (size_t)n < capacity ? (size_t)n : 0;
}

/* SESSION_FAKE_PADKEYS=<file>: a computer whose pad keys (HOST_KIT D48) are that file's, without any option of its own, as the ST, the MSX, the Spectrum, the
 * CPC and the X68000. The keys a frame holds are in its state, so in the digest; the map in force is in the RESULT. */
static const RrhkGuestKey guest_keys[] = {{"A", NULL, 4}, {"B", NULL, 5}, {"SYM", "SYMBOL SHIFT", 224}};
static char pad_keys_map[256] = "-";
static bool pad_keys_path(wchar_t *path, size_t capacity) { return swprintf(path, capacity, L"%ls", pad_keys_file) > 0; }
static uint64_t pad_keys_frame(uint16_t p1, uint16_t p2) {
    static Uint8 held[SDL_NUM_SCANCODES];
    if (!pad_keys_file[0]) return 0;
    memset(held, 0, sizeof held);
    const uint64_t rest = rrhk_pad_keys(0, p1, held) | (uint64_t)rrhk_pad_keys(1, p2, held) << 16;
    const size_t n = rrhk_pad_keys_options(pad_keys_map, sizeof pad_keys_map - 1);
    pad_keys_map[n < sizeof pad_keys_map ? n : 0] = 0;
    for (char *c = pad_keys_map; *c; ++c) if (*c == '\n' || *c == '=') *c = *c == '=' ? ':' : ',';
    return rest | (uint64_t)held[4] << 40 | (uint64_t)held[5] << 41 | (uint64_t)held[224] << 42;
}

/* With SESSION_FAKE_MENU_AT, a key that sets an option of the run (F5, as the Neo Geo's and the NES's): the F1 page names it for who may
 * press it. The page's first-screen keys that have a text are in the RESULT (f1=F1,F2,...). */
static void help_rows(RrhkHelp *help) { rrhk_help_fkey(help, 5, 0, "Enhanced", "OFF"); }
static void run_rows(int slot, RrhkOptionRows *rows) { if (slot == 0) rrhk_option_row_run(rows, SDL_SCANCODE_F5, RR_ICON_ROW_SPRITE, "F5 Enhanced: %s", "OFF"); }
static void f1_keep(void) {
    char *const out = f1_keys;
    static RrhkHelpRow rows[160];
    const int count = rrhk_help_list(rows, 160);
    for (int i = 0, used = 0; i < count; ++i)
        if (rows[i].section != RRHK_HELP_GAME && rows[i].text[0] && used < (int)sizeof f1_keys)
            used += snprintf(out + used, sizeof f1_keys - used, "%s%s", used ? "," : "", rows[i].cap);
    for (char *c = out; *c; ++c) if (*c == ' ') *c = '_';
}
static RrhkMachine machine = {
    .ini_section = L"SessionFake", .console_name = "Session fake", .table_players = 4, .players = players,
    .actions = actions, .action_count = ACTIONS, .up = UP, .down = DOWN, .left = LEFT, .right = RIGHT, .start = START,
    .max_width = 16, .max_height = 16, .frame_seconds = 1.0 / 500.0,
    .reset = reset, .run_frame = run_frame, .pause = pause_machine, .pixels = pixels,
    .visible_width = size16, .visible_height = size16, .raster_height = size16, .display_width = size16,
    .audio = audio, .interpreted = zero, .audio_interpreted = zero,
    .state_path = quick_path, .state_ready = quick_ready, .state_file = quick_file,
    .snap_bound = snap_bound, .snap_save = snap_save, .snap_load = snap_load, .digest = digest,
    .side_effects = side_effects, .session_option = session_option, .session_options = session_options, .frame_start = frame_start};
const RrhkMachine *rrhk_adapter(void) { return &machine; }

/* SESSION_FAKE_FILTER=n: this copy shows its picture with filter n (HOST_KIT D35: 5 is the curved CRT look), in the CRT style
 * SESSION_FAKE_CRT_STYLE (0 soft, 1 sharp, 2 arcade, 3 light). Presentation only: the digests of a match must not change with it, nor
 * differ between two seats that chose different filters. */
static int look_filter, look_style;
static void look_settings(RrhkUi *ui) { ui->filter = look_filter; ui->crt_style = look_style; }

int main(int argc, char **argv) {
    (void)argc; (void)argv;
    SDL_SetMainReady();
    const char *menu = getenv("SESSION_FAKE_MENU_AT");
    menu_at = menu ? (unsigned)atoi(menu) : 0;
    if (menu_at) { machine.help_rows = help_rows; machine.option_rows = run_rows; }
    const char *slow = getenv("SESSION_FAKE_SLOW_MS");
    slow_ms = slow ? (unsigned)atoi(slow) : 0;
    if (slow_ms > 40) slow_ms = 40;
    const char *restart = getenv("SESSION_FAKE_RESTART_AT");
    restart_at = restart ? (unsigned)atoi(restart) : 0;
    const char *load = getenv("SESSION_FAKE_LOAD_AT");
    load_at = load ? (unsigned)atoi(load) : 0;
    const char *chat = getenv("SESSION_FAKE_CHAT_AT");
    chat_at = chat ? (unsigned)atoi(chat) : 0;
    /* SESSION_FAKE_BOOT_SALT=n: this copy starts from another state (a stand-in for another battery, an option the seal
     * missed, a damaged export): its digest before frame 0 differs, which the boot-digest check of the worker must refuse. */
    const char *salt = getenv("SESSION_FAKE_BOOT_SALT");
    if (salt) state.acc ^= strtoull(salt, NULL, 0);
    /* SESSION_FAKE_HZ=n: the machine's frame rate (500 by default, so the checks are short; 60 for the checks of a slow link,
     * where the input delay is counted in frames of a real machine). */
    /* SESSION_FAKE_NO_SNAPSHOT=1: a machine that keeps no snapshot (as the Mega Drive and the Master System today): its HELLO
     * reports none, and a worker asked for rollback must keep it on the delay tier. */
    const char *portable = getenv("SESSION_FAKE_IMAGE");
    if (portable && *portable == '1') {
        machine.image_bound = image_bound; machine.image_save = image_save; machine.image_load = image_load;
    }
    const char *plain = getenv("SESSION_FAKE_NO_SNAPSHOT");
    if (plain && *plain == '1') machine.snap_bound = NULL;
    const char *hz = getenv("SESSION_FAKE_HZ");
    if (hz && atoi(hz) >= 20 && atoi(hz) <= 1000) machine.frame_seconds = 1.0 / atoi(hz);
    const char *seed = getenv("SESSION_FAKE_SAVE");
    if (seed) {
        has_battery = true;
        for (size_t i = 0; i < sizeof battery; ++i) battery[i] = (uint8_t)(atoi(seed) * 31 + i * 7);
        battery_fold();
        machine.session_save = session_save;
        machine.session_save_put = session_save_put;
        machine.session_save_commit = session_save_commit;
    }
    const char *became = getenv("SESSION_FAKE_SAVE_NOTICE");
    if (became) { save_answer = (unsigned)atoi(became); machine.save_notice = save_notice; }
    const char *precise = getenv("SESSION_FAKE_PRECISION");
    if (precise && (*precise == '0' || *precise == '1')) {
        precision_saved = precision_now = *precise - '0';
        machine.precision = precision;
    }
    const char *precise_at = getenv("SESSION_FAKE_PRECISION_AT");
    precision_at = precise_at ? (unsigned)atoi(precise_at) : 0;
    const char *option = getenv("SESSION_FAKE_OPTION_AT");
    option_at = option ? (unsigned)atoi(option) : 0;
    const char *linked = getenv("SESSION_FAKE_LINK");          /* a handheld whose link cable plays (two consoles) */
    if (linked && *linked == '1') machine.link_consoles = 2;
    const char *pass = getenv("SESSION_FAKE_PASS_AT");
    pass_at = pass ? (unsigned)atoi(pass) : 0;
    const char *tile = getenv("SESSION_FAKE_PASS_TILE");
    pass_tile = tile && *tile == '1';
    const char *typing = getenv("SESSION_FAKE_KEYS");
    typing_keys = typing && *typing == '1';
    if (typing_keys) machine.session_keys = session_keys;
    const char *stick = getenv("SESSION_FAKE_STICKS");
    sticks = stick && *stick == '1';
    if (sticks) machine.analog_sticks = 2;
    const char *gun = getenv("SESSION_FAKE_GUNS");
    gun_count = gun && *gun >= '1' && *gun <= '3' ? *gun - '0' : 0;
    if (gun_count) { machine.pointer = RRHK_POINTER_MENACER; machine.pointer_input = gun_input; machine.pointer_players = gun_count; }
    /* SESSION_FAKE_GUN_PAD=1: the gun game still reads port 2's pad (pointer_keeps_player2, as the Zapper): HELLO's
     * RRHK_CAP_GUN_PAD (with one gun: the shell never says it for two). */
    const char *gun_pad = getenv("SESSION_FAKE_GUN_PAD");
    if (gun_count && gun_pad && *gun_pad == '1') machine.pointer_keeps_player2 = true;
    /* SESSION_FAKE_PAD_HELD=1: this PC's gamepad, a virtual one, holds A and its stick to the right: a gun's, or its own pad's when the seat has none. */
    const char *pad_held = getenv("SESSION_FAKE_PAD_HELD");
    if (pad_held && *pad_held == '1') {
        SDL_SetHint(SDL_HINT_JOYSTICK_ALLOW_BACKGROUND_EVENTS, "1");
        SDL_InitSubSystem(SDL_INIT_JOYSTICK | SDL_INIT_GAMECONTROLLER);
        const int index = SDL_JoystickAttachVirtual(SDL_JOYSTICK_TYPE_GAMECONTROLLER, SDL_CONTROLLER_AXIS_MAX, SDL_CONTROLLER_BUTTON_MAX, 0);
        SDL_Joystick *held_pad = index < 0 ? NULL : SDL_JoystickOpen(index);
        if (!held_pad) return 3;
        SDL_JoystickSetVirtualAxis(held_pad, SDL_CONTROLLER_AXIS_TRIGGERLEFT, -32768); SDL_JoystickSetVirtualAxis(held_pad, SDL_CONTROLLER_AXIS_TRIGGERRIGHT, -32768);
        SDL_JoystickSetVirtualAxis(held_pad, SDL_CONTROLLER_AXIS_LEFTX, 32767); SDL_JoystickSetVirtualButton(held_pad, SDL_CONTROLLER_BUTTON_A, 1);
    }
    const char *gun_menu = getenv("SESSION_FAKE_GUN_MENU");
    gun_menu_always = gun_menu && *gun_menu == '1';
    const char *look = getenv("SESSION_FAKE_FILTER");
    if (look && atoi(look) > 0 && atoi(look) < RR_FILTERS) { look_filter = atoi(look); machine.settings_loaded = look_settings; }
    const char *style = getenv("SESSION_FAKE_CRT_STYLE");
    if (style && atoi(style) >= 0 && atoi(style) <= RRHK_CRT_ARCADE) look_style = atoi(style);
    const char *pad_keys = getenv("SESSION_FAKE_PADKEYS");
    if (pad_keys && *pad_keys && rr_from_utf8(pad_keys, pad_keys_file, 1024)) {
        machine.guest_keys = guest_keys; machine.guest_key_count = 3; machine.guest_key_columns = 3; machine.pad_keys_path = pad_keys_path;
        const char *both = getenv("SESSION_FAKE_PADKEYS_OPTION");      /* an option of its own too, as the Amiga's */
        if (!both || *both != '1') { machine.session_option = NULL; machine.session_options = NULL; }
    }
    const char *hub = getenv("SESSION_FAKE_HUB_AT");
    hub_at = hub ? (unsigned)atoi(hub) : 0;
    const char *hub_pages = getenv("SESSION_FAKE_HUB_PAGES");
    if (hub_pages && *hub_pages == '1') { machine.page = &dip_page; machine.page2 = &test_page; }
    const char *shots = getenv("SESSION_FAKE_HUB_SHOT");
    if (shots) snprintf(hub_shot, sizeof hub_shot, "%s", shots);
    const char *late = getenv("SESSION_FAKE_LATE_PATH");
    late_path = late && *late == '1';
    const char *own_loop = getenv("SESSION_FAKE_DRIVEN");
    driven = own_loop && *own_loop == '1';
    int status = 0;
    if (driven) {
        machine.driven = true;
        do {
            reopen = false;
            if (!rrhk_open(&machine, "Session fake", 1)) { status = 1; break; }
            while (rrhk_frame_done()) step(held1, held2);
            rrhk_close();
        } while (reopen);
    } else status = rrhk_main(&machine, "Session fake", 1);
    if (hub_at) {
        const char *said = rrhk_fit_said();
        snprintf(frame_said, sizeof frame_said, "%s", said ? said : "-");
        for (char *c = frame_said; *c; ++c) if (*c == ' ') *c = '_';
    }
    printf("RESULT frames=%u live=%u silent=%u quick=%u effects_off=%u options=%u resets=%u digest=%016llx holder=%d link=%d seat=%d keys=%s"
           " precision=%d saved=%d saves=%d refused=%d f1=%s hub=%s frame_note=%s frame_said=%s save_said=%d fast_refused=%d\n",
           state.frames, live_runs, silent_runs, quick_calls, effects_off_runs, option_calls, resets,
           (unsigned long long)digest(), last_holder, last_link, last_seat, pad_keys_map, precision_now, precision_saved, precision_saves,
           precision_refused, f1_keys, hub_lines, frame_note, frame_said, save_said, fast_refused);
    fflush(stdout);
    SDL_Quit();
    return status;
}
