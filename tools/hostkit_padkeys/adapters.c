/* The inputs of each computer's host kit adapter, with no game and no machine (tools/hostkit_padkeys_selftest.py): the adapter itself is included, the
 * machine's functions are stubs that keep what they are given. Compiled once per machine, with -DPADKEYS_<MACHINE>.
 *
 *   (no argument)   every key of the pad's table presses what the same key typed on the PC keyboard presses (docs/HOST_KIT.md D48), from
 *                   either player, alone and in a session, whatever the full typing; a control with a key leaves the joystick and its aliases;
 *   trace           pseudo-random pad words, keys, modifiers, full typing, focus and sessions: one hash of all the machine was given. Nothing here
 *                   is D48's, so that the same source also compiles around an older adapter: equal hashes, equal inputs without a map.
 * Original Retro-Recomp code: MIT. */
#ifdef PADKEYS_UNUSED      /* compiled apart, without the machines' headers: functions an adapter names and these checks never call */
#include <stdlib.h>
#include <stdio.h>
#define UNUSED(name) void name(void) { fprintf(stderr, "FAIL the adapter called " #name "\n"); abort(); }
#ifdef PADKEYS_AMIGA
UNUSED(rr_amiga_snap_load) UNUSED(rr_amiga_frame) UNUSED(rr_amiga_error) UNUSED(rr_amiga_viewport) UNUSED(rr_amiga_picture) UNUSED(rr_amiga_audio)
UNUSED(rr_amiga_interpreted_count) UNUSED(rr_amiga_state_load) UNUSED(rr_amiga_state_save) UNUSED(rr_amiga_snap_bound)
UNUSED(rr_amiga_snap_save) UNUSED(rr_amiga_digest) UNUSED(rr_amiga_side_effects) UNUSED(rr_amiga_session_save) UNUSED(rr_amiga_session_save_put)
UNUSED(rr_amiga_session_save_commit) UNUSED(rr_amiga_insert_disk) UNUSED(rr_amiga_disk_index)
UNUSED(rr_amiga_disk_count) UNUSED(rr_amiga_disk_changing) UNUSED(rr_amiga_disk_auto_change) UNUSED(rr_amiga_loading) UNUSED(rr_amiga_saves_refused) UNUSED(rr_amiga_saves_late) UNUSED(rr_amiga_saves_mark)
#endif
#if defined(PADKEYS_CDTV) || defined(PADKEYS_CD32PLAYER)
UNUSED(rr16_state_file) UNUSED(rr16_state_path) UNUSED(rr16_state_ready) UNUSED(rr_cd32_picture) UNUSED(rr_cd32_width) UNUSED(rr_cd32_rows)
UNUSED(rr_cd32_lines) UNUSED(rr_cd32_take_audio) UNUSED(rr_cd32_interpreted) UNUSED(rr_cd32_restart) UNUSED(rr_cd32_frame_index) UNUSED(rr_cd32_session_save) UNUSED(rr_cd32_resume_save) UNUSED(rr_cd32_state_path) UNUSED(rr_cd32_save_notice)
#endif
#ifdef PADKEYS_ATARIST
UNUSED(rr_snap_size) UNUSED(rr_st_disk_count) UNUSED(rr_st_disk_index) UNUSED(rr_st_insert_disk) UNUSED(rr_st_frame) UNUSED(rr_st_error)
UNUSED(rr_st_refresh_rate) UNUSED(rr_st_picture) UNUSED(rr_st_audio) UNUSED(rr_st_interpreted_count) UNUSED(rr_snap_digest) UNUSED(rr_st_writes_count)
UNUSED(rr_st_mouse_pending) UNUSED(rr_st_writes_serialize) UNUSED(rr_st_writes_restore) UNUSED(rr_st_writes_refused) UNUSED(rr_rtc_session_clock) UNUSED(rr_st_mouse_set_pending)
UNUSED(rr_mouse_rest_reset) UNUSED(rr_snap_save) UNUSED(rr_snap_load) UNUSED(rr_st_moved)
#endif
#ifdef PADKEYS_C64
UNUSED(rr_c64_insert_disk) UNUSED(rr_c64_picture) UNUSED(rr_c64_picture_height)
UNUSED(rr_c64_error) UNUSED(rr_c64_interpreted) UNUSED(rr_c64_state_bound) UNUSED(rr_c64_state_save)
UNUSED(rr_c64_state_load) UNUSED(rr_c64_frame_info) UNUSED(rr_c64_aspect) UNUSED(rr_c64_refresh_rate)
#endif
#ifdef PADKEYS_MSX
UNUSED(tms9918_set_all_sprites) UNUSED(msx_v9938_set_all_sprites)
#endif
#else
#define SDL_MAIN_HANDLED
#include <SDL.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
/* The session and the mouse are the harness's: the kit's own are not asked. */
#define rrhk_session_active harness_session_active
#define rrhk_session_keys harness_session_keys
#define rrhk_session_pointer harness_session_pointer
#define rrhk_session_guest harness_session_guest
#define rrhk_session_waiting harness_session_waiting
#define rrhk_session_ports harness_session_ports
#define rrhk_save_held harness_save_held
#define SDL_GetRelativeMouseState harness_mouse
#include "hostkit/hostkit.h"
#include "platform_io.h"
static bool in_session, host_types, is_guest, no_setup;
static int ports = 2;
static RrhkPointer run_pointer = {.x = -1, .y = -1, .offscreen = true};      /* port 0's of the RUN */
static Uint8 host_keys[SDL_NUM_SCANCODES];
static Uint32 harness_buttons;
static Uint32 harness_mouse(int *x, int *y) { if (x) *x = 0; if (y) *y = 0; return harness_buttons; }
#define SDL_GetMouseState harness_mouse
void rrhk_mouse_hide(Uint32 buttons);       /* the kit's (rrhk_pointer.c): the buttons down when the screen-mode question ended */
bool harness_session_active(void) { return in_session; }
bool harness_session_keys(uint8_t *state) { memcpy(state, host_keys, SDL_NUM_SCANCODES); return host_types; }
bool harness_session_pointer(int port, RrhkPointer *pointer) { *pointer = run_pointer; return in_session && !port && !run_pointer.offscreen; }
bool harness_session_guest(void) { return in_session && is_guest; }
bool harness_session_waiting(void) { return in_session && no_setup; }
static int save_held_told;
void harness_save_held(bool whole) { (void)whole; ++save_held_told; }
int harness_session_ports(void) { return in_session ? ports : 0; }

/* ---- what the frontend of a game gives its adapter ---- */
static bool guest_keyboard, mouse_grab, mouse_game, input_focus = true, fast_forward, want_swap, want_eject;
static int loading_holdoff, swap_drive, swap_direction;
static const Uint8 *keys;
static int mouse_dx, mouse_dy;
static Uint32 mouse_buttons;
static unsigned width, height;
static double aspect_ratio = 4.0 / 3.0;
static char player_config[1024] = "player.cfg";
static uint64_t banked_fallback_steps;
static uint8_t given[1024];        /* what the machine was given this frame */

#define STUB_STATES(name) \
    static bool name##_game_state_file(const wchar_t *p, bool l) { (void)p; (void)l; return false; } \
    static bool name##_game_state_path(wchar_t *p, size_t c) { (void)p; (void)c; return false; } \
    static size_t name##_snap_bound(void) { return 0; } \
    static size_t name##_snap_save(void *b, size_t c) { (void)b; (void)c; return 0; } \
    static bool name##_snap_load(const void *b, size_t s) { (void)b; (void)s; return false; } \
    static uint64_t name##_snap_digest(void) { return 0; } \
    static void name##_side_effects(bool a) { (void)a; } \
    static void name##_session_begin(uint64_t c) { (void)c; }
#define STUB_SAVES(name) \
    static size_t name##_session_save(void *o, size_t c) { (void)o; (void)c; return 0; } \
    static bool name##_session_save_put(const void *i, size_t s) { (void)i; (void)s; return false; } \
    static bool name##_session_save_commit(void) { return false; }

#if defined(PADKEYS_ZXS)
#include "zxs_machine.h"
STUB_STATES(zxs)
unsigned zxs_audio_take(ZxsMachine *m, int16_t *o, unsigned c) { (void)m; (void)o; (void)c; return 0; }
#include "hostkit/adapters/rrhk_zxs.inc"
static ZxsMachine machine_state;
static void inputs(void) { z_inputs(&machine_state); memcpy(given, machine_state.keys, 8); given[8] = machine_state.kempston; }
static void variant(int n) { z_pads_from_image((uint8_t)(n & 3)); }
static const int old_controls = Z_PAUSE, up = Z_UP;
#elif defined(PADKEYS_MSX)
#include "msx_machine.h"
STUB_STATES(msx)
STUB_SAVES(msx)
static unsigned msx_save_notice(void) { return 0; }
static uint8_t joy[2];
void msx_joystick(MsxMachine *m, int port, uint8_t bits) { (void)m; joy[port] = bits; }
unsigned msx_audio_take(MsxMachine *m, int16_t *o, unsigned c) { (void)m; (void)o; (void)c; return 0; }
#include "hostkit/adapters/rrhk_msx.inc"
static MsxMachine machine_state;
static void inputs(void) { m_inputs(&machine_state); memcpy(given, machine_state.keys, MSX_KEY_ROWS); given[16] = joy[0]; given[17] = joy[1]; }
static void variant(int n) { (void)n; }
static const int old_controls = M_PAUSE, up = M_UP;
#elif defined(PADKEYS_CPC)
#include "cpc_machine.h"
#include "rrhk_boot_keys.h"
static const RrhkBootKey boot_list[2] = {{4, 0}, {40, 1}};
static const RrhkBootKeys rr_boot_keys = {10, 2, 1, 2, boot_list};
STUB_STATES(cpc)
STUB_SAVES(cpc)
static unsigned cpc_save_notice(void) { return 0; }
#include "hostkit/adapters/rrhk_cpc.inc"
static CpcMachine machine_state;
static void inputs(void) { c_inputs(&machine_state); memcpy(given, machine_state.ppi.keys, CPC_KEY_ROWS); given[16] = machine_state.ppi.joystick[0]; given[17] = machine_state.ppi.joystick[1]; }
static void variant(int n) { machine_state.frames = (n & 7) ? 1000 : (n >> 3) % 20; }      /* one frame in eight is inside the boot key sequence */
static const int old_controls = C_PAUSE, up = C_UP;
#elif defined(PADKEYS_AMIGA)
#include "amiga_session.h"
enum { PATH_CAP = 1024 };
static RrAmigaSession *session;
static char port1_config[PATH_CAP], cpu_config[PATH_CAP], state_slot[PATH_CAP];
static int port1_option = -1, cpu_option = -1, cpu_default = 1, cpu_mhz = 7;
#define RR_AMIGA_STATE_ABI ""
#define RR_AMIGA_SOURCE_IDENTITY ""
static bool cpu_stock_only, quit_requested, interpreter_only;
static uint64_t frame_number, frame_limit;
static void fail(const char *text) { (void)text; }
/* A CD32 install (-DPADKEYS_CD32): the CD32 table; its buttons past the eighth bit kept at 205 and 206. */
#ifdef PADKEYS_CD32
static bool cd32_pad = true;
#else
static bool cd32_pad;
#endif
void rr_amiga_joystick(RrAmigaSession *s, unsigned bits) { (void)s; given[200] = (uint8_t)bits; given[205] = (uint8_t)(bits >> 8); }
void rr_amiga_cpu_factor(RrAmigaSession *s, int factor) { (void)s; (void)factor; }
/* Port 1 as amiga_session.cpp keeps it (rr_amiga_mouse, rr_amiga_joystick2, rr_amiga_port1_mode): the device used last holds it, a mode keeps
 * the other device out, and what is kept out never reaches the guest. */
static struct { int mode, joystick; unsigned bits; int dx, dy, left, right, sent_left, sent_right; } port1;
void rr_amiga_joystick2(RrAmigaSession *s, unsigned bits) {
    (void)s; given[201] = (uint8_t)bits; given[206] = (uint8_t)(bits >> 8);
    if (port1.mode != RR_AMIGA_PORT1_MOUSE && (((bits ^ port1.bits) & 0x3Fu) || (bits & ~port1.bits))) port1.joystick = 1;
    port1.bits = bits;
}
void rr_amiga_mouse(RrAmigaSession *s, int dx, int dy, int left, int right) {
    (void)s; given[202] = (uint8_t)dx; given[203] = (uint8_t)dy; given[204] = (uint8_t)(left | right << 1);
    if (port1.mode != RR_AMIGA_PORT1_JOYSTICK) {
        if (dx || dy || left != port1.sent_left || right != port1.sent_right) port1.joystick = 0;
        port1.dx = dx; port1.dy = dy; port1.left = left; port1.right = right;
    }
    port1.sent_left = left; port1.sent_right = right;
}
void rr_amiga_port1_mode(RrAmigaSession *s, int mode) {
    const int joystick = port1.joystick;
    rr_amiga_mouse(s, 0, 0, 0, 0); rr_amiga_joystick2(s, 0);      /* what is held is let go before the mode changes */
    port1.mode = mode; port1.joystick = joystick;
    if (mode != RR_AMIGA_PORT1_FOLLOW) port1.joystick = mode == RR_AMIGA_PORT1_JOYSTICK;
}
int rr_amiga_port1_device(RrAmigaSession *s) { (void)s; return port1.joystick; }
void rr_amiga_keys(RrAmigaSession *s, const uint8_t held[128]) { (void)s; memcpy(given, held, 128); }
#include "hostkit/adapters/rrhk_amiga.inc"
static void inputs(void) { a_inputs(); }
static void variant(int n) { (void)n; }
static const int old_controls = A_PAUSE, up = A_UP;
#ifdef PADKEYS_CD32
#define KEY_FIRST A_CD32_KEY1
#define KEY_COUNT 4
#endif
#elif defined(PADKEYS_CDTV) || defined(PADKEYS_CD32PLAYER)
/* The disc consoles' windows (rrhk_amiga_cd.inc): the raw keys at 0 to 127, the two joysticks at 200 and 205, 201 and 206, the mouse after 202. */
#include "amiga_cd32/cd32_host.h"
#define RR_CD_HARNESS
#define RR16_STATE_ROM ""
bool rr_cd32_frame(unsigned pad, unsigned second) {
    given[200] = (uint8_t)pad; given[205] = (uint8_t)(pad >> 8); given[201] = (uint8_t)second; given[206] = (uint8_t)(second >> 8);
    return true;
}
void rr_cd32_mouse(int dx, int dy, unsigned buttons) { given[202] = (uint8_t)dx; given[203] = (uint8_t)dy; given[204] = (uint8_t)buttons; }
void rr_cd32_key(unsigned code, bool down) { given[code] = down; }
static int cd_port1_holder, cd_first_mode;          /* which device has the mouse's port; what the conversion says of the pad */
int rr_cd32_port1_device(void) { return cd_port1_holder; }
int rr_cd32_pad_mode(void) { return cd_first_mode; }
void rr_cd32_port1(int mode) { (void)mode; }
int rr_cd32_full_width(void) { return 720; }
int rr_cd32_full_rows(void) { return 568; }
double rr_cd32_frame_seconds(void) { return 1.0 / 49.92; }
bool rr_cd32_ntsc(void) { return false; }
#ifdef PADKEYS_CDTV
#include "hostkit/adapters/rrhk_cdtv.c"
#else
#include "hostkit/adapters/rrhk_cd32.c"
#define KEY_FIRST KEY1
#define KEY_COUNT 4
#endif
static void inputs(void) {}                 /* its run_frame gave them */
static void variant(int n) { (void)n; }
static const int old_controls = PAUSE, up = UP;
#elif defined(PADKEYS_ATARIST)
#include <libretro.h>
#include "atarist_session.h"
#include "platform_io.h"
#include "save_read.h"
static RrSaveHold writes_hold;
enum { PATH_CAP = 1024 };
static RrStSession *session;
static char state_slot[PATH_CAP], writes_path[PATH_CAP];
static bool quit_requested, interpreter_only;
static uint64_t frame_number, frame_limit;
static void fail(const char *text) { (void)text; }
void rr_st_joystick(RrStSession *s, unsigned port, unsigned bits) { (void)s; given[900 + port] = (uint8_t)bits; }
void rr_st_mouse(RrStSession *s, int dx, int dy, int left, int right) { (void)s; given[902] = (uint8_t)dx; given[903] = (uint8_t)dy; given[904] = (uint8_t)(left | right << 1); }
static int game_loads;
int rr_st_loading(const RrStSession *s) { (void)s; return game_loads; }
void rr_st_key(RrStSession *s, unsigned key, int down) { (void)s; given[key] = (uint8_t)down; }
static void live_test_tick(unsigned frame) { (void)frame; }
static void writes_tick(bool now) { (void)now; }
static int state_load(const char *slot) { (void)slot; return 1; }
static int state_save(const char *slot, bool probe) { (void)slot; (void)probe; return 1; }
static uint8_t *read_file(const char *path, uint32_t *size) { (void)path; (void)size; return NULL; }
static FILE *open_utf8(const char *path, const wchar_t *mode) { (void)path; (void)mode; return NULL; }
#include "hostkit/adapters/rrhk_atarist.inc"
static void inputs(void) { s_inputs(); }
static void variant(int n) { (void)n; }
static const int old_controls = S_PAUSE, up = S_UP;
#elif defined(PADKEYS_C64)
#include "c64_session.h"
#include "platform_io.h"
#include "save_read.h"
static RrSaveHold writes_hold;
enum { PATH_CAP = 1024 };
static RrC64Session *session;
static char state_slot[PATH_CAP], game_dir[PATH_CAP], writes_path[PATH_CAP];
static bool quit_requested;
static unsigned frame_number, frame_limit;
static void fail(const char *text) { (void)text; }
void rr_c64_joystick(RrC64Session *s, unsigned port, unsigned bits) { (void)s; given[100 + port] = (uint8_t)bits; }
void rr_c64_keys(RrC64Session *s, const uint8_t held[RR_C64_KEYS]) { (void)s; memcpy(given, held, RR_C64_KEYS); }
/* A machine that loads its first program, or not, and makes the sound of each frame it runs. */
static int c64_starting, c64_turning, game_loads;
int rr_c64_loading(const RrC64Session *s) { (void)s; return game_loads; }
static size_t c64_sound;
int rr_c64_starting(const RrC64Session *s) { (void)s; return c64_starting; }
int rr_c64_drive_turning(const RrC64Session *s) { (void)s; return c64_turning; }
unsigned rr_c64_disk_count(const RrC64Session *s) { (void)s; return 1; }
unsigned rr_c64_disk_index(const RrC64Session *s) { (void)s; return 0; }
int rr_c64_frame(RrC64Session *s) { (void)s; c64_sound = 880; return 0; }
unsigned rr_c64_writes_count(const RrC64Session *s) { (void)s; return 0; }
size_t rr_c64_writes_serialize(const RrC64Session *s, uint8_t **data) { (void)s; *data = NULL; return 0; }
int rr_c64_writes_restore(RrC64Session *s, const uint8_t *data, size_t size) { (void)s; (void)data; (void)size; return 1; }
int rr_c64_writes_refused(RrC64Session *s, const uint8_t *data, size_t size) { (void)s; (void)data; (void)size; return 1; }
size_t rr_c64_audio(RrC64Session *s, int16_t *pcm, size_t frames) {
    (void)s;
    if (frames > c64_sound) frames = c64_sound;
    memset(pcm, 0x11, frames * 4);
    c64_sound -= frames;
    return frames;
}
static void writes_tick(bool now) { (void)now; }
static int state_load(const char *slot) { (void)slot; return 1; }
static int state_save(const char *slot) { (void)slot; return 1; }
static bool machine_restart(void) { return false; }
static bool machine_forget_writes(void) { return false; }
static uint8_t *read_file(const char *path, uint32_t *size) { (void)path; (void)size; return NULL; }
static bool write_file(const char *path, const void *head, size_t head_size, const void *data, size_t size) {
    (void)path; (void)head; (void)head_size; (void)data; (void)size; return false;
}
static FILE *open_utf8(const char *path, const wchar_t *mode) { (void)path; (void)mode; return NULL; }
#include "hostkit/adapters/rrhk_c64.inc"
static void inputs(void) { c_inputs(); }
static void variant(int n) { (void)n; }
static const int old_controls = C_PAUSE, up = C_UP;
#endif

#if defined(PADKEYS_MSX) || defined(PADKEYS_CPC) || defined(PADKEYS_ZXS)
int rr_feedback_toggle(void) { return 0; }          /* these games never start the recorder (docs/RUNTIME_FEEDBACK.md) */
#else
int rr_feedback_toggle(void) { static int on; return on = !on; }
#endif
const char *rr_feedback_label(void) { return "F12 Record fallback hints: OFF"; }
int rr_feedback_pending(void) { return 0; }
void rr_feedback_finish(void) {}
#ifndef _WIN32
const void *rr_resource(unsigned id, size_t *size) { (void)id; *size = 0; return NULL; }
#endif
void rrhk_bind(const RrhkMachine *machine);
void rrhk_options_init(const wchar_t *console);
void rrhk_menu_draw(SDL_Renderer *renderer);
bool rr_menu_init(SDL_Renderer *renderer);
void rrhk_options_keyboard(const char *machine, int count);
bool rrhk_hotkey_moved(int row);      /* the kit's (rrhk_options.c): a computer's hotkeys stay fixed (16 December 2026) */
bool rrhk_combo_fixed(int index, bool gamepad);

static void frame(uint16_t p1, uint16_t p2) {
#if defined(PADKEYS_AMIGA) || defined(PADKEYS_ATARIST) || defined(PADKEYS_C64)
    ca.pad[0] = p1; ca.pad[1] = p2;        /* their run_frame runs the machine: the words alone here */
#ifdef RRHK_KEY_ROWS
    rrc_pads(p1, p2);
#endif
#else
    rrhk_adapter()->run_frame(p1, p2);
#endif
    inputs();
}

static uint32_t seed = 20261203;
static uint32_t next(void) { seed ^= seed << 13; seed ^= seed >> 17; seed ^= seed << 5; return seed; }
static int trace(Uint8 *held) {
    uint64_t hash = 14695981039346656037ull;
    for (int n = 0; n < 200000; ++n) {
        memset(held, 0, SDL_NUM_SCANCODES); memset(host_keys, 0, sizeof host_keys);
        for (int k = (int)(next() % 4); k > 0; --k) held[4 + next() % 228] = 1;
        if (next() % 4 == 0) held[rrhk_ui()->keys[0][next() % (unsigned)old_controls]] = 1;
        held[0] = 0;
        SDL_SetModState((SDL_Keymod)(next() % 8 ? 0 : next() % 2 ? KMOD_LCTRL | KMOD_LALT : KMOD_LCTRL));
        guest_keyboard = next() % 4 == 0; input_focus = next() % 8 != 0;
        in_session = next() % 4 == 0; host_types = next() % 2;
        if (in_session && host_types) for (int k = 0; k < 3; ++k) host_keys[4 + next() % 97] = 1;
        if (next() % 16 == 0) rrhk_ui()->menu = RRHK_MENU_OPTIONS; else rrhk_ui()->menu = 0;
        variant(n);
        const uint16_t mask = (uint16_t)((1u << old_controls) - 1);
        frame((uint16_t)(next() & next() & mask), (uint16_t)(next() & next() & mask));
        for (size_t i = 0; i < sizeof given; ++i) hash = (hash ^ given[i]) * 1099511628211ull;
    }
    printf("%016llx\n", (unsigned long long)hash);
    return 0;
}

#ifdef RRHK_KEY_ROWS
#ifndef KEY_FIRST
#define KEY_FIRST (old_controls + 1)
#define KEY_COUNT RRHK_KEY_ROWS
#endif
void rrhk_pad_keys_load(void);
static int failures;
static bool map_one(int player, int action, int scan) {
    FILE *f = fopen("pad-keys.cfg", "wb");
    if (!f) return false;
    fprintf(f, "Retro-Recomp pad keys 1\n");
    if (scan) fprintf(f, "p%d_%d=%d\n", player + 1, action, scan);
    fclose(f);
    rrhk_pad_keys_load();
    return rrhk_pad_key(player, action) == scan;
}
#ifdef PADKEYS_C64
/* Player 1's keys on two controls. */
static void map_two(int first, int scan, int second, int other) {
    FILE *f = fopen("pad-keys.cfg", "wb");
    if (!f) return;
    fprintf(f, "Retro-Recomp pad keys 1\n");
    if (scan) fprintf(f, "p1_%d=%d\n", first, scan);
    if (other) fprintf(f, "p1_%d=%d\n", second, other);
    fclose(f);
    rrhk_pad_keys_load();
}
#endif
/* R26 (Arthur, 6 December 2026), and the review of it: a function key goes to the guest when the machine has it and to the host when it does not,
 * never to both and never to neither; an F key the host took at its press stays the host's after Ctrl is let go first; the Ctrl of a host
 * shortcut is not the guest's while it is held. */
static bool key_event(SDL_EventType type, SDL_Scancode scan, SDL_Keymod mod) {
    SDL_Event e;
    bool running = true;
    memset(&e, 0, sizeof e);
    e.type = type; e.key.state = type == SDL_KEYDOWN ? SDL_PRESSED : SDL_RELEASED;
    e.key.keysym.scancode = scan; e.key.keysym.sym = SDL_GetKeyFromScancode(scan); e.key.keysym.mod = (Uint16)mod;
    return rrhk_adapter()->event(&e, &running);
}
#if defined(PADKEYS_ZXS)
#define GUEST_FKEYS 0
#elif defined(PADKEYS_C64)
#define GUEST_FKEYS 8      /* f1 to f8, the even ones with SHIFT */
#else
#define GUEST_FKEYS 10
#endif
static void fkeys(Uint8 *held, const uint8_t *unused) {
    static uint8_t base[sizeof given];
    int guest = 0;
    (void)unused;
    map_one(0, up, 0);
    rrhk_ui()->menu = 0; input_focus = true; guest_keyboard = false;
    memset(held, 0, SDL_NUM_SCANCODES); SDL_SetModState(KMOD_NONE);
    rrhk_options_init(L"Padkeys"); if (rrhk_adapter()->machine_fkeys) rrhk_options_keyboard(rrhk_adapter()->console_name, rrhk_adapter()->machine_fkeys);
    frame(0, 0); memcpy(base, given, sizeof given);
    for (int f = 0; f < 10; ++f) {
        const SDL_Scancode scan = (SDL_Scancode)(SDL_SCANCODE_F1 + f);
        const bool host = player_host_fkey(scan, KMOD_NONE);
        held[scan] = 1; frame(0, 0);
        const bool got = memcmp(given, base, sizeof given) != 0;
        held[scan] = 0;
        if (got == host) { fprintf(stderr, "FAIL F%d: the guest %s it and the host %s it\n", f + 1, got ? "has" : "lacks", host ? "has" : "lacks"); ++failures; }
        guest += got;
    }
    if (guest != GUEST_FKEYS) { fprintf(stderr, "FAIL the guest has %d of F1-F10, expected %d\n", guest, GUEST_FKEYS); ++failures; }
#if defined(PADKEYS_ZXS)
    /* the Spectrum's F keys are the host's with or without Ctrl: SYMBOL SHIFT (Left Ctrl) held while F8 is tapped stays held in the guest */
    {   static uint8_t with_ctrl[sizeof given];
        held[SDL_SCANCODE_LCTRL] = 1; SDL_SetModState(KMOD_LCTRL); frame(0, 0); memcpy(with_ctrl, given, sizeof given);
        if (!memcmp(with_ctrl, base, sizeof given)) { fprintf(stderr, "FAIL Left Ctrl is not SYMBOL SHIFT in the guest\n"); ++failures; }
        key_event(SDL_KEYDOWN, SDL_SCANCODE_F8, KMOD_LCTRL); held[SDL_SCANCODE_F8] = 1; frame(0, 0);
        if (memcmp(given, with_ctrl, sizeof given)) { fprintf(stderr, "FAIL tapping F8 releases SYMBOL SHIFT in the guest\n"); ++failures; }
        held[SDL_SCANCODE_F8] = 0; key_event(SDL_KEYUP, SDL_SCANCODE_F8, KMOD_LCTRL); frame(0, 0);
        if (memcmp(given, with_ctrl, sizeof given)) { fprintf(stderr, "FAIL SYMBOL SHIFT lost after F8\n"); ++failures; }
        held[SDL_SCANCODE_LCTRL] = 0; SDL_SetModState(KMOD_NONE); frame(0, 0);
    }
#endif
    /* D55 (the lead's decision of 7 December 2026): the bare M is the guest's; Ctrl+M is the kit's (Mute) and neither the M nor that Ctrl
     * reaches the guest, even when Ctrl is let go first; the same latch serves the backquote, Tab and Backspace (rrhk_kit_chord) */
    held[SDL_SCANCODE_M] = 1;
    if (key_event(SDL_KEYDOWN, SDL_SCANCODE_M, KMOD_NONE)) { fprintf(stderr, "FAIL the bare M stops before the kit\n"); ++failures; }
    frame(0, 0);
    if (!memcmp(given, base, sizeof given)) { fprintf(stderr, "FAIL the bare M does not reach the guest\n"); ++failures; }
    held[SDL_SCANCODE_M] = 0; key_event(SDL_KEYUP, SDL_SCANCODE_M, KMOD_NONE); frame(0, 0);
    /* the kit's chord: Ctrl+M, or Ctrl+Alt+M where Ctrl is the machine's own key (kit_keys_alt: the Spectrum) */
    const SDL_Keymod chord = rrhk_adapter()->kit_keys_alt ? (SDL_Keymod)(KMOD_LCTRL | KMOD_LALT) : KMOD_LCTRL;
    held[SDL_SCANCODE_LCTRL] = 1; if (chord & KMOD_LALT) held[SDL_SCANCODE_LALT] = 1;
    SDL_SetModState(chord); frame(0, 0);
    const SDL_Scancode mute = rrhk_adapter()->kit_keys_alt ? SDL_SCANCODE_S : SDL_SCANCODE_M;
    key_event(SDL_KEYDOWN, mute, chord); held[mute] = 1; frame(0, 0);
    if (memcmp(given, base, sizeof given)) { fprintf(stderr, "FAIL the kit's Mute chord presses the guest's key or Ctrl\n"); ++failures; }
    held[SDL_SCANCODE_LCTRL] = held[SDL_SCANCODE_LALT] = 0; SDL_SetModState(KMOD_NONE); frame(0, 0);
    if (memcmp(given, base, sizeof given)) { fprintf(stderr, "FAIL Ctrl let go first hands the key to the guest\n"); ++failures; }
    held[mute] = 0; key_event(SDL_KEYUP, mute, KMOD_NONE); frame(0, 0);
    /* D68: « Frame on this screen » is the kit's: Ctrl+Alt+C on the Spectrum (its Ctrl is SYMBOL SHIFT, Right Ctrl its Fire), Ctrl+Shift+F4
     * where F1 to F10 are the computer's, else Ctrl+F4; neither the key nor that Ctrl reaches the guest, even when Ctrl is let go first */
    {   const bool alt = rrhk_adapter()->kit_keys_alt;
        const SDL_Scancode frame_key = alt ? SDL_SCANCODE_C : SDL_SCANCODE_F4;
        SDL_Keymod with = alt ? (SDL_Keymod)(KMOD_LCTRL | KMOD_LALT) : KMOD_LCTRL;
        if (!alt && !rrhk_frame_key(frame_key, with)) with = (SDL_Keymod)(KMOD_LCTRL | KMOD_LSHIFT);
        if (!rrhk_frame_key(frame_key, with)) { fprintf(stderr, "FAIL no Frame key on this machine\n"); ++failures; }
        if (alt && rrhk_frame_key(SDL_SCANCODE_F4, KMOD_LCTRL)) { fprintf(stderr, "FAIL Ctrl+F4 frames on the Spectrum (SYMBOL SHIFT + F4)\n"); ++failures; }
        held[SDL_SCANCODE_LCTRL] = 1; held[SDL_SCANCODE_LALT] = (with & KMOD_LALT) != 0; held[SDL_SCANCODE_LSHIFT] = (with & KMOD_LSHIFT) != 0;
        SDL_SetModState(with); frame(0, 0);
        if (key_event(SDL_KEYDOWN, frame_key, with)) { fprintf(stderr, "FAIL the Frame key stops before the kit\n"); ++failures; }
        held[frame_key] = 1; frame(0, 0);
        static uint8_t shifted[sizeof given];
        memcpy(shifted, base, sizeof given);
        if (with & KMOD_LSHIFT) {           /* Shift stays the guest's own key: compare with Shift alone held */
            const uint8_t kept_c = held[SDL_SCANCODE_LCTRL], kept_k = held[frame_key];
            static uint8_t now[sizeof given];
            memcpy(now, given, sizeof given);
            held[SDL_SCANCODE_LCTRL] = held[frame_key] = 0; SDL_SetModState(KMOD_LSHIFT); frame(0, 0); memcpy(shifted, given, sizeof given);
            held[SDL_SCANCODE_LCTRL] = kept_c; held[frame_key] = kept_k; SDL_SetModState(with); memcpy(given, now, sizeof given);
        }
        if (memcmp(given, shifted, sizeof given)) { fprintf(stderr, "FAIL the Frame key presses the guest's key or Ctrl\n"); ++failures; }
        held[SDL_SCANCODE_LCTRL] = held[SDL_SCANCODE_LALT] = 0; SDL_SetModState((SDL_Keymod)(with & KMOD_LSHIFT)); frame(0, 0);
        if (memcmp(given, shifted, sizeof given)) { fprintf(stderr, "FAIL Ctrl let go first hands the Frame key to the guest\n"); ++failures; }
        held[frame_key] = 0; key_event(SDL_KEYUP, frame_key, KMOD_NONE); held[SDL_SCANCODE_LSHIFT] = 0; SDL_SetModState(KMOD_NONE); frame(0, 0);
    }
    /* Previous look (D69): Ctrl+Shift+F3 reaches the kit on every computer, as Ctrl+Shift+F4 does (third review) */
    held[SDL_SCANCODE_LCTRL] = held[SDL_SCANCODE_LSHIFT] = 1; SDL_SetModState((SDL_Keymod)(KMOD_LCTRL | KMOD_LSHIFT)); frame(0, 0);
    if (key_event(SDL_KEYDOWN, SDL_SCANCODE_F3, (SDL_Keymod)(KMOD_LCTRL | KMOD_LSHIFT))) { fprintf(stderr, "FAIL Ctrl+Shift+F3 stops before the kit\n"); ++failures; }
    key_event(SDL_KEYUP, SDL_SCANCODE_F3, KMOD_NONE);
    held[SDL_SCANCODE_LCTRL] = held[SDL_SCANCODE_LSHIFT] = 0; SDL_SetModState(KMOD_NONE); frame(0, 0);
    /* Arthur, 16 December 2026: a computer's hotkeys keep their keyboard keys. A save holding Quick save on Ctrl+K (as a console's capture
     * writes it) is not read here: the row stays on its default and fixed on the keyboard page; Quit, Restart and Screenshot are still the
     * player's, as before. */
    {   static wchar_t file[4096], kept_file[sizeof rrhk_ui()->ini_file / sizeof(wchar_t)];
        if (rr_executable_directory(file, 4000)) {
            wcscat(file, RR_SLASH_W L"padkeys-hotkeys.ini");
            memcpy(kept_file, rrhk_ui()->ini_file, sizeof kept_file);
            wcscpy(rrhk_ui()->ini_file, file);
            rr_ini_set(L"Padkeys.Options", L"quick_save_key0", L"224", file);    /* Left Ctrl */
            rr_ini_set(L"Padkeys.Options", L"quick_save_key1", L"14", file);     /* K */
            rr_ini_set(L"Padkeys.Options", L"quick_save_key2", L"0", file);
            rrhk_options_init(L"Padkeys"); if (rrhk_adapter()->machine_fkeys) rrhk_options_keyboard(rrhk_adapter()->console_name, rrhk_adapter()->machine_fkeys);
            if (rrhk_hotkey_moved(2)) { fprintf(stderr, "FAIL a computer reads a saved Quick save key\n"); ++failures; }
            if (!rrhk_combo_fixed(2, false) || !rrhk_combo_fixed(4, false) || rrhk_combo_fixed(2, true)) { fprintf(stderr, "FAIL a computer's hotkey keys are not fixed\n"); ++failures; }
            if (rrhk_combo_fixed(0, false) || rrhk_combo_fixed(1, false)) { fprintf(stderr, "FAIL a computer's keyboard Quit or Restart is fixed\n"); ++failures; }
            for (int i = 0; i < 3; ++i) rr_ini_set(L"Padkeys.Options", i == 0 ? L"quick_save_key0" : i == 1 ? L"quick_save_key1" : L"quick_save_key2", L"", file);   /* empty: as missing (no NULL on Linux) */
            memcpy(rrhk_ui()->ini_file, kept_file, sizeof kept_file);
            rrhk_options_init(L"Padkeys"); if (rrhk_adapter()->machine_fkeys) rrhk_options_keyboard(rrhk_adapter()->console_name, rrhk_adapter()->machine_fkeys);
        }
    }
    /* no chord of the kit is one the computers already use (the third review's B2): their Ctrl+Alt chords (x_event), the chat's,
     * nor a Ctrl+F key (the kit's own shortcuts, R26) */
    {   static const SDL_Scancode taken[] = {SDL_SCANCODE_H, SDL_SCANCODE_O, SDL_SCANCODE_RETURN, SDL_SCANCODE_Q, SDL_SCANCODE_K,
                                             SDL_SCANCODE_F, SDL_SCANCODE_M, SDL_SCANCODE_PAGEUP, SDL_SCANCODE_PAGEDOWN,
                                             SDL_SCANCODE_BACKSPACE, SDL_SCANCODE_Y};
        for (size_t i = 0; i < sizeof taken / sizeof taken[0]; ++i)
            if (rrhk_kit_chord(rrhk_adapter(), taken[i], KMOD_LCTRL | KMOD_LALT)) {
                fprintf(stderr, "FAIL Ctrl+Alt+%s is a chord of the kit and of the computer\n", SDL_GetScancodeName(taken[i])); ++failures;
            }
        for (int f = SDL_SCANCODE_F1; f <= SDL_SCANCODE_F12; ++f)
            if (rrhk_kit_chord(rrhk_adapter(), f, KMOD_LCTRL) || rrhk_kit_chord(rrhk_adapter(), f, KMOD_LCTRL | KMOD_LALT)) {
                fprintf(stderr, "FAIL a kit chord takes Ctrl+%s\n", SDL_GetScancodeName((SDL_Scancode)f)); ++failures;
            }
    }
    /* D55 in a session (the x68 specialist's finding): every seat reads the host's packed keys, so no seat's own latch may hide one,
     * and the host leaves its latched keys out of what it sends */
    held[SDL_SCANCODE_LCTRL] = 1; if (chord & KMOD_LALT) held[SDL_SCANCODE_LALT] = 1;
    SDL_SetModState(chord); key_event(SDL_KEYDOWN, mute, chord); held[mute] = 1;      /* a latch on this seat */
    in_session = host_types = true; memset(host_keys, 0, sizeof host_keys); host_keys[mute] = 1; frame(0, 0);
    if (!memcmp(given, base, sizeof given)) { fprintf(stderr, "FAIL a seat's own latch hides the host's M in a session\n"); ++failures; }
    {   uint8_t bits[RRHK_SESSION_KEY_BYTES];
        session_typing = true;
        x_session_keys(bits);
        if (bits[(mute - 4) >> 3] & (1u << ((mute - 4) & 7))) { fprintf(stderr, "FAIL the host sends a latched M\n"); ++failures; }
        session_typing = false;
    }
    in_session = host_types = false; memset(host_keys, 0, sizeof host_keys);
    held[SDL_SCANCODE_LCTRL] = held[SDL_SCANCODE_LALT] = held[mute] = 0; SDL_SetModState(KMOD_NONE);
    key_event(SDL_KEYUP, mute, KMOD_NONE); frame(0, 0);
    /* no chord of the kit, so the guest's: Ctrl+M on the Spectrum (SYMBOL SHIFT and M), Ctrl+Backspace where Rewind is not offered */
    {   const SDL_Scancode plain = rrhk_adapter()->kit_keys_alt ? SDL_SCANCODE_M : SDL_SCANCODE_BACKSPACE;
        held[SDL_SCANCODE_LCTRL] = 1; SDL_SetModState(KMOD_LCTRL); frame(0, 0);
        key_event(SDL_KEYDOWN, plain, KMOD_LCTRL); held[plain] = 1; frame(0, 0);
        if (!memcmp(given, base, sizeof given) || rrhk_adapter()->rewind) {
            fprintf(stderr, "FAIL Ctrl+%s does not reach the guest\n", SDL_GetScancodeName(plain)); ++failures;
        }
        held[plain] = held[SDL_SCANCODE_LCTRL] = 0; SDL_SetModState(KMOD_NONE); key_event(SDL_KEYUP, plain, KMOD_NONE); frame(0, 0);
    }
    if (!GUEST_FKEYS) return;
    /* F12 is never the guest's; Ctrl with F3 is the host's; Ctrl let go first, F3 still down: still the host's; the guest's Ctrl is not pressed */
    held[SDL_SCANCODE_LCTRL] = 1; SDL_SetModState(KMOD_LCTRL); frame(0, 0);
    if (key_event(SDL_KEYDOWN, SDL_SCANCODE_F3, KMOD_LCTRL)) { fprintf(stderr, "FAIL Ctrl+F3 does not reach the host\n"); ++failures; }
    held[SDL_SCANCODE_F3] = 1; frame(0, 0);
    if (memcmp(given, base, sizeof given)) { fprintf(stderr, "FAIL a host shortcut presses the guest's Ctrl or F3\n"); ++failures; }
    held[SDL_SCANCODE_LCTRL] = 0; SDL_SetModState(KMOD_NONE); frame(0, 0);
    if (memcmp(given, base, sizeof given)) { fprintf(stderr, "FAIL Ctrl let go first hands F3 to the guest\n"); ++failures; }
    held[SDL_SCANCODE_F3] = 0; key_event(SDL_KEYUP, SDL_SCANCODE_F3, KMOD_NONE); frame(0, 0);
    held[SDL_SCANCODE_F3] = 1; if (!key_event(SDL_KEYDOWN, SDL_SCANCODE_F3, KMOD_NONE)) { fprintf(stderr, "FAIL plain F3 is the guest's again\n"); ++failures; }
    frame(0, 0);
    if (!memcmp(given, base, sizeof given)) { fprintf(stderr, "FAIL F3 pressed again does not reach the guest\n"); ++failures; }
    held[SDL_SCANCODE_F3] = 0; key_event(SDL_KEYUP, SDL_SCANCODE_F3, KMOD_NONE); frame(0, 0);
}
#ifdef PADKEYS_ATARIST
#define s_pad_mouse x_pad_mouse            /* the names its checks were written with, before the Amiga shared the code (rrhk_pad_mouse.inc) */
#define s_pad_mode_load x_pad_mode_load
#include "atarist_pad_mouse.inc"
#endif
#ifdef PADKEYS_AMIGA
#include "amiga_match_mouse.inc"
#include "amiga_pad_mouse.inc"
#endif
#ifdef RR_CD_HARNESS
#include "cd_pad_mouse.inc"
#include "cd_keys.inc"
#endif
#include "mouse_held.inc"
static int check(Uint8 *held) {
    const RrhkMachine *m = rrhk_adapter();
    static uint8_t typed[sizeof given], rest[sizeof given];
    int count = 0;
    variant(1);
    map_one(0, up, 0);
    if (m->guest_key_columns > 13 || (m->guest_key_count + m->guest_key_columns - 1) / m->guest_key_columns > 9) { fprintf(stderr, "FAIL the grid is too large\n"); ++failures; }
    if (m->key_rows != KEY_FIRST + 1 || m->action_count != KEY_FIRST + KEY_COUNT) { fprintf(stderr, "FAIL the « Key » rows\n"); ++failures; }
    if (m->action_count > 16) { fprintf(stderr, "FAIL a match carries sixteen controls\n"); ++failures; }
    for (int a = 0; a < m->action_count; ++a) if (m->actions[a].bit != 1u << a) { fprintf(stderr, "FAIL action %d: its bit\n", a); ++failures; }
    frame(0, 0); memcpy(rest, given, sizeof given);
    for (int i = 0; i < m->guest_key_count; ++i) {
        const RrhkGuestKey *key = &m->guest_keys[i];
        if (!key->label) continue;
        ++count;
        if (strlen(key->label) > 3) { fprintf(stderr, "FAIL %s: a label has at most three characters\n", key->label); ++failures; }
        for (int j = 0; j < i; ++j) if (m->guest_keys[j].label && m->guest_keys[j].scan == key->scan) { fprintf(stderr, "FAIL %s: its key twice\n", key->label); ++failures; }
        map_one(0, up, 0);
        memset(held, 0, SDL_NUM_SCANCODES); held[key->scan] = 1; guest_keyboard = true;
        in_session = true; host_types = true; memset(host_keys, 0, sizeof host_keys); host_keys[key->scan] = 1;      /* no function key is kept there */
        frame(0, 0); memcpy(typed, given, sizeof given);
        in_session = host_types = guest_keyboard = false; memset(held, 0, SDL_NUM_SCANCODES); memset(host_keys, 0, sizeof host_keys);
        if (!memcmp(typed, rest, sizeof given)) { fprintf(stderr, "FAIL %s: the machine has no such key\n", key->label); ++failures; continue; }
        for (int way = 0; way < 6; ++way) {
            const int player = way & 1;
            in_session = way / 2 == 2; guest_keyboard = way / 2 == 1;
            if (!map_one(player, up, key->scan)) { fprintf(stderr, "FAIL %s: not read back\n", key->label); ++failures; break; }
            frame(player ? 0 : 1u << up, player ? 1u << up : 0);
            if (memcmp(given, typed, sizeof given)) { fprintf(stderr, "FAIL %s: player %d, way %d\n", key->label, player + 1, way / 2); ++failures; }
            in_session = guest_keyboard = false;
            frame(0, 0);
            if (memcmp(given, rest, sizeof given)) { fprintf(stderr, "FAIL %s: still held\n", key->label); ++failures; }
        }
    }
    /* D54 (the fourth review's R2): the captured mouse's button that answered the screen-mode question is not the guest's until
     * released; a fresh click is */
    mouse_game = mouse_grab = true;
    map_one(0, RRC_BUTTON_A, 0);                    /* Button A without a key: the left click is it */
    harness_buttons = SDL_BUTTON_LMASK;
    rrhk_mouse_hide(SDL_BUTTON_LMASK);
    player_poll();
    if (mouse_buttons) { fprintf(stderr, "FAIL the click that answered the question reached the guest\n"); ++failures; }
    /* a mouse game reads its buttons as Button A and B too (x_action_held, the pad word): not that click either */
    if (x_action_held(0, RRC_BUTTON_A)) { fprintf(stderr, "FAIL the click that answered the question is Button A\n"); ++failures; }
    harness_buttons = 0;
    player_poll();
    harness_buttons = SDL_BUTTON_LMASK;
    player_poll();
    if (mouse_buttons != SDL_BUTTON_LMASK) { fprintf(stderr, "FAIL a fresh click is lost\n"); ++failures; }
    if (!x_action_held(0, RRC_BUTTON_A)) { fprintf(stderr, "FAIL a fresh click is not Button A\n"); ++failures; }
    harness_buttons = 0; mouse_game = mouse_grab = false;
    player_poll();
    /* the same in a session, where the LOCAL reads the captured mouse itself (x_session_mouse) */
    {
        RrhkPointer local;
        in_session = mouse_grab = true;
        harness_buttons = SDL_BUTTON_LMASK;
        rrhk_mouse_hide(SDL_BUTTON_LMASK);
        if (!x_session_mouse(&local) || local.fire) { fprintf(stderr, "FAIL a session's click that answered the question is the guest's\n"); ++failures; }
        harness_buttons = 0;
        x_session_mouse(&local);
        harness_buttons = SDL_BUTTON_LMASK;
        if (!x_session_mouse(&local) || !local.fire) { fprintf(stderr, "FAIL a session's fresh click is lost\n"); ++failures; }
        harness_buttons = 0; in_session = mouse_grab = false;
    }
#if defined(PADKEYS_AMIGA)
    /* a mouse game, its mouse captured: the left click stays the mouse's while Button A holds a key, and the click types nothing */
    x_pad_mouse = mouse_game = mouse_grab = true;
    map_one(0, RRC_BUTTON_A, SDL_SCANCODE_A);
    harness_buttons = SDL_BUTTON_LMASK;
    if (x_action_held(0, RRC_BUTTON_A)) { fprintf(stderr, "FAIL the click is Button A, which holds a key\n"); ++failures; }
    frame(0, 0);
    if (given[204] != 1) { fprintf(stderr, "FAIL the click is lost\n"); ++failures; }
    for (int k = 0; k < 128; ++k) if (given[k]) { fprintf(stderr, "FAIL the click types\n"); ++failures; }
    map_one(0, RRC_BUTTON_A, 0);
    if (!x_action_held(0, RRC_BUTTON_A)) { fprintf(stderr, "FAIL without a key the click is Button A\n"); ++failures; }
    harness_buttons = 0; x_pad_mouse = mouse_game = mouse_grab = false;
    frame(0, 0);
#endif
#if defined(PADKEYS_CD32)
    /* a CD32 install: each of its buttons reaches the pad of its player, and play (Start) types no Return */
    {
        static const struct { int action; unsigned bit; } cd32[] = {{A_FIRE, RR_AMIGA_JOY_FIRE}, {A_FIRE2, RR_AMIGA_JOY_FIRE2},
            {A_YELLOW, RR_AMIGA_JOY_YELLOW}, {A_GREEN, RR_AMIGA_JOY_GREEN}, {A_FORWARD, RR_AMIGA_JOY_FORWARD},
            {A_REVERSE, RR_AMIGA_JOY_REVERSE}, {A_START, RR_AMIGA_JOY_PLAY}};
        map_one(0, up, 0);
        for (size_t i = 0; i < sizeof cd32 / sizeof cd32[0]; ++i) for (int player = 0; player < 2; ++player) {
            frame(player ? 0 : (uint16_t)(1u << cd32[i].action), player ? (uint16_t)(1u << cd32[i].action) : 0);
            const unsigned got = player ? (unsigned)(given[201] | given[206] << 8) : (unsigned)(given[200] | given[205] << 8);
            if (got != cd32[i].bit) { fprintf(stderr, "FAIL CD32 action %d of player %d gives %#x\n", cd32[i].action, player + 1, got); ++failures; }
            if (given[0x44]) { fprintf(stderr, "FAIL CD32 action %d types Return\n", cd32[i].action); ++failures; }
        }
        frame(0, 0);
    }
#endif
#if defined(PADKEYS_C64) || defined(PADKEYS_ATARIST)
    {   /* a load of the game behind a still picture is sped up by itself, whatever the player holds; not in a match, nor behind a menu */
        const RrhkMachine *m = rrhk_adapter();
        const bool normal = !m->fast_forward();
        game_loads = 1;
        const bool sped = m->fast_forward();
        in_session = true;
        const bool match = !m->fast_forward();
        in_session = false;
        rrhk_ui()->menu = 1;
        const bool menu = !m->fast_forward();
        rrhk_ui()->menu = 0;
        game_loads = 0;
        if (!normal || !sped || !match || !menu) { fprintf(stderr, "FAIL the fast loading by itself: %d %d %d %d\n", normal, sped, match, menu); ++failures; }
    }
#endif
#if defined(PADKEYS_C64)
    /* The first program's load (Arthur, 13 December 2026: it ran at the speed of a real 1541, over a minute): sped up whatever the mouse, a
       stick that drifts or a key does. Sped up, it hands the kit no sound: the kit waits for the sound it was given to be played, which is the
       machine's own speed. And nothing of the player reaches the machine: RUN/STOP would break the load, a letter would spoil the RUN. */
    {
        const RrhkMachine *m = rrhk_adapter();
        static int16_t pcm[4096];
        bool running = true;
        SDL_Event e;
        want_swap = want_eject = false;             /* the disk keys tried above */
        map_one(0, up, 0);
        for (int n = 0; n < 4; ++n) {
            c64_starting = 1;
            SDL_zero(e);
            if (n == 1) { e.type = SDL_MOUSEMOTION; e.motion.xrel = 1; }
            if (n == 2) { e.type = SDL_CONTROLLERAXISMOTION; e.caxis.value = 13000; }
            if (n == 3) { e.type = SDL_KEYDOWN; e.key.keysym.scancode = SDL_SCANCODE_A; e.key.keysym.sym = SDLK_a; }
            if (n) m->event(&e, &running);
            if (!m->fast_forward()) { fprintf(stderr, "FAIL C64 load at normal speed after event %d\n", n); ++failures; }
            m->run_frame((uint16_t)(1u << C_FIRE | 1u << C_SECOND), (uint16_t)(1u << C_FIRE));
            if (memcmp(given, rest, sizeof given)) { fprintf(stderr, "FAIL C64 load: the player's pad reaches the machine\n"); ++failures; }
            if (m->audio(pcm, 4096) || c64_sound) { fprintf(stderr, "FAIL C64 load: its sound is handed to the kit, which waits for it\n"); ++failures; }
            if (!strstr(rrhk_ui()->status, "Loading")) { fprintf(stderr, "FAIL C64 load: nothing tells the player\n"); ++failures; }
        }
        in_session = true;                          /* a match loads at the machine's speed, with its sound */
        if (m->fast_forward()) { fprintf(stderr, "FAIL C64 load sped up in a match\n"); ++failures; }
        in_session = false;
        c64_starting = 0;
        rrhk_notice("", 0);
        sa.port1 = true;                            /* a swap kept from an earlier play: said at the start */
        m->run_frame(0, 0);
        if (!strstr(rrhk_ui()->status, "port 1")) { fprintf(stderr, "FAIL C64: nothing says the joystick is in port 1\n"); ++failures; }
        sa.port1 = false;
        if (m->fast_forward() || m->audio(pcm, 4096) != 1760) { fprintf(stderr, "FAIL C64 sound once loaded\n"); ++failures; }
        m->run_frame(1u << C_FIRE, 0);
        if (!memcmp(given, rest, sizeof given)) { fprintf(stderr, "FAIL C64 fire once loaded\n"); ++failures; }
        frame(0, 0);
        rrhk_notice("", 0);
    }
    /* what the pad's other controls press without a key is pressed, for both players, with full typing too (a real pad still plays) */
    {
        static const struct { int action, key; } own[] = {{C_SECOND, RR_C64_KEY(7, 4)}, {C_START, RR_C64_KEY(0, 1)}, {C_SELECT, RR_C64_KEY(0, 4)}};
        map_one(0, up, 0);
        for (size_t i = 0; i < sizeof own / sizeof own[0]; ++i) for (int player = 0; player < 2; ++player) for (int typing = 0; typing < 2; ++typing) {
            guest_keyboard = typing != 0;
            frame(player ? 0 : (uint16_t)(1u << own[i].action), player ? (uint16_t)(1u << own[i].action) : 0);
            if (!given[own[i].key]) { fprintf(stderr, "FAIL C64 action %d of player %d, full typing %d\n", own[i].action, player + 1, typing); ++failures; }
        }
        guest_keyboard = false;
        frame(0, 0);
        /* RUN/STOP, which a PC has not, is on the pad's X until the player chooses: the docs pages of many disks wait for it */
        const uint8_t *usual = rrhk_adapter()->pad_key_defaults;
        for (int player = 0; player < 2; ++player)
            if (!usual || usual[player * C_ACTIONS + C_KEY1] != SDL_SCANCODE_ESCAPE) { fprintf(stderr, "FAIL C64 RUN/STOP on player %d's pad\n", player + 1); ++failures; }
        /* the two ports change on Ctrl+Alt+J, the row the Amiga and the Atari ST use for their pad (RrhkMachine.swap) */
        const bool port = sa.port1;
        const RrhkSwap *swap = rrhk_adapter()->swap;
        rrhk_options_init(L"Padkeys");
        if (!swap || !rrhk_swap_key(SDL_SCANCODE_J, (Uint16)(KMOD_LCTRL | KMOD_LALT)) || key_event(SDL_KEYDOWN, SDL_SCANCODE_J, (SDL_Keymod)(KMOD_LCTRL | KMOD_LALT))) {
            fprintf(stderr, "FAIL C64 Ctrl+Alt+J is not the kit's\n"); ++failures;
        }
        key_event(SDL_KEYUP, SDL_SCANCODE_J, KMOD_NONE);
        if (swap) { swap->press(); if (sa.port1 == port) { fprintf(stderr, "FAIL C64 the ports did not change\n"); ++failures; } swap->press(); }
        /* the first hint names the buttons of the pad in hand (HOST_KIT D73): an Xbox pad's, a Nintendo pad's letters at the same places, a PlayStation pad's signs,
         * what the player bound, a control that holds the key; and nothing that no button does */
        {
            RrhkUi *ui = rrhk_ui();
            SDL_GameControllerButton stop = ui->buttons[0][C_KEY1], space = ui->buttons[0][C_SECOND];
            char signed_hint[96];
            rr_menu_pad_signs(true);
            snprintf(signed_hint, sizeof signed_hint, "Esc / pad %s  RUN/STOP | pad %s  SPACE", rr_menu_pad_name(SDL_CONTROLLER_BUTTON_X), rr_menu_pad_name(SDL_CONTROLLER_BUTTON_B));
            rr_menu_pad_signs(false);
            const struct { int stop, space, key1, second, signs; const char *want; } hints[] = {
                {SDL_CONTROLLER_BUTTON_X, SDL_CONTROLLER_BUTTON_B, SDL_SCANCODE_ESCAPE, 0, 0, "Esc / pad X  RUN/STOP | pad B  SPACE"},
                {SDL_CONTROLLER_BUTTON_Y, SDL_CONTROLLER_BUTTON_A, SDL_SCANCODE_ESCAPE, 0, 0, "Esc / pad Y  RUN/STOP | pad A  SPACE"},
                {SDL_CONTROLLER_BUTTON_X, SDL_CONTROLLER_BUTTON_B, SDL_SCANCODE_ESCAPE, 0, 1, signed_hint},
                {(int)RRHK_PAD_RIGHT_TRIGGER, SDL_CONTROLLER_BUTTON_LEFTSHOULDER, SDL_SCANCODE_ESCAPE, 0, 0, "Esc / pad R2  RUN/STOP | pad L1  SPACE"},
                {SDL_CONTROLLER_BUTTON_X, SDL_CONTROLLER_BUTTON_B, SDL_SCANCODE_SPACE, SDL_SCANCODE_ESCAPE, 0, "Esc / pad B  RUN/STOP | pad X  SPACE"},
                {SDL_CONTROLLER_BUTTON_X, SDL_CONTROLLER_BUTTON_B, SDL_SCANCODE_A, 0, 0, "Esc  RUN/STOP | pad B  SPACE"},
                {SDL_CONTROLLER_BUTTON_INVALID, SDL_CONTROLLER_BUTTON_INVALID, SDL_SCANCODE_ESCAPE, 0, 0, "Esc  RUN/STOP"}};
            for (size_t n = 0; n < sizeof hints / sizeof hints[0]; ++n) {
                map_two(C_KEY1, hints[n].key1, C_SECOND, hints[n].second);
                ui->buttons[0][C_KEY1] = (SDL_GameControllerButton)hints[n].stop; ui->buttons[0][C_SECOND] = (SDL_GameControllerButton)hints[n].space;
                rr_menu_pad_signs(hints[n].signs != 0);
                rrhk_notice("", 0);
                rrc_start_told = false;
                rrhk_adapter()->run_frame(0, 0);
                if (strcmp(ui->status, hints[n].want)) { fprintf(stderr, "FAIL C64 hint %d: « %s », not « %s »\n", (int)n, ui->status, hints[n].want); ++failures; }
            }
            rr_menu_pad_signs(false);
            ui->buttons[0][C_KEY1] = stop; ui->buttons[0][C_SECOND] = space;
            map_one(0, up, 0);
            rrhk_notice("", 0);
        }
        if (c_actions[C_KEY1].pad[0] != SDL_CONTROLLER_BUTTON_X) { fprintf(stderr, "FAIL C64 RUN/STOP is not on X\n"); ++failures; }
    }
#endif
#ifdef PADKEYS_ATARIST
    pad_mouse_checks();
#endif
#ifdef PADKEYS_AMIGA
    match_mouse_checks();
    pad_mouse_checks();
#endif
#ifdef RR_CD_HARNESS
    pad_mouse_checks();
#endif
#if !defined(PADKEYS_ZXS) && !defined(RR_CD_HARNESS)      /* those keep no disk: their save is cart_save.c's, with its own notice */
    /* a save another program holds (rrhk_save_held.inc): told once for each refusal, the kit knows; a match's guest is told nothing */
    rrhk_ui()->status[0] = 0;
    in_session = is_guest = true;
    if (rrc_save_held_notice(1, true) || save_held_told || rrhk_ui()->status[0]) { fprintf(stderr, "FAIL a guest is told of its own save\n"); ++failures; }
    is_guest = false; no_setup = true;      /* nor is a seat that may turn out to be one */
    if (rrc_save_held_notice(1, true) || save_held_told || rrhk_ui()->status[0]) { fprintf(stderr, "FAIL a seat is told before the match says who it is\n"); ++failures; }
    in_session = no_setup = false;
    if (rrc_save_held_notice(0, true) || save_held_told) { fprintf(stderr, "FAIL a held save without one\n"); ++failures; }
    if (!rrc_save_held_notice(1, true) || !save_held_told || !rrhk_ui()->status[0]) { fprintf(stderr, "FAIL a held save is not told\n"); ++failures; }
    if (rrc_save_held_notice(1, true)) { fprintf(stderr, "FAIL a held save is told twice\n"); ++failures; }
    rrhk_ui()->status[0] = 0;
#endif
#ifdef RR_CD_HARNESS
    cd_keys_checks(held);           /* a console's keys, a computer's only while the player types */
    (void)fkeys;
#else
    fkeys(held, rest);
#endif
    mouse_held_checks(held);
    /* not with the focus elsewhere nor in a menu */
    map_one(0, up, SDL_SCANCODE_A);
    input_focus = false; frame(1u << up, 0);
    if (memcmp(given, rest, sizeof given)) { fprintf(stderr, "FAIL held without the focus\n"); ++failures; }
    input_focus = true; rrhk_ui()->menu = RRHK_MENU_OPTIONS; frame(1u << up, 0);
    if (memcmp(given, rest, sizeof given)) { fprintf(stderr, "FAIL held in a menu\n"); ++failures; }
    remove("pad-keys.cfg");
    if (failures) return 1;
    printf("PASS: %d keys\n", count);
    return 0;
}
#endif

/* `shot <file>`: the F1 page of the machine, drawn by the real kit on a software renderer (dummy video, nothing shown), saved as a BMP. */
static int shot(const char *file) {
    SDL_Window *window = SDL_CreateWindow("help", 0, 0, 768, 576, SDL_WINDOW_HIDDEN);
    SDL_Renderer *renderer = window ? SDL_CreateRenderer(window, -1, SDL_RENDERER_SOFTWARE) : NULL;
    if (!renderer || !rr_menu_init(renderer)) return 2;
    rrhk_options_init(L"Padkeys"); if (rrhk_adapter()->machine_fkeys) rrhk_options_keyboard(rrhk_adapter()->console_name, rrhk_adapter()->machine_fkeys);
    rrhk_ui()->menu = RRHK_MENU_HELP;
    SDL_SetRenderDrawColor(renderer, 0, 0, 0, 255); SDL_RenderClear(renderer);
    rrhk_menu_draw(renderer);
    int w, h; SDL_GetRendererOutputSize(renderer, &w, &h);
    SDL_Surface *picture = SDL_CreateRGBSurfaceWithFormat(0, w, h, 32, SDL_PIXELFORMAT_ARGB8888);
    const int ok = picture && SDL_RenderReadPixels(renderer, NULL, picture->format->format, picture->pixels, picture->pitch) == 0 && SDL_SaveBMP(picture, file) == 0;
    return ok ? 0 : 3;
}
/* `player-cfg`: the window state each computer keeps in its game's player.cfg, written and read back in a folder whose name is not
 * ASCII (rrhk_computer.inc: its narrow fopen of the UTF-8 name found no file there on Windows, 24 December 2026). */
static int player_cfg(void) {
    static const char folder[] = "player-\xc3\xa9", file[] = "player-\xc3\xa9/player.cfg";
    wchar_t wide[64];
    if (!rr_from_utf8(folder, wide, 64)) return 1;
    rr_mkdir(wide);
    snprintf(player_config, sizeof player_config, "%s", file);
    SDL_Window *window = SDL_CreateWindow("player.cfg", 0, 0, 800, 600, SDL_WINDOW_HIDDEN);
    if (!window) { fprintf(stderr, "FAIL no window: %s\n", SDL_GetError()); return 1; }
    guest_keyboard = true;                 /* written as the keyboard's owner, then read back into a cleared one */
    player_write(window);
    guest_keyboard = false;
    player_load(NULL);
    SDL_DestroyWindow(window);
    FILE *f = rr_from_utf8(file, wide, 64) ? rr_fopen(wide, L"rb") : NULL;
    const bool written = f != NULL;
    if (f) fclose(f);
    if (!written || !guest_keyboard) {
        fprintf(stderr, "FAIL player.cfg in a folder with an accent: %s\n", written ? "not read back" : "not written");
        return 1;
    }
    printf("PASS player.cfg in a folder with an accent\n");
    return 0;
}

int main(int argc, char **argv) {
    SDL_SetMainReady();
    if (SDL_Init(SDL_INIT_VIDEO) != 0) { fprintf(stderr, "SDL: %s\n", SDL_GetError()); return 2; }
    rrhk_bind(rrhk_adapter());
    ca.windowed = true;
    Uint8 *held = (Uint8 *)SDL_GetKeyboardState(NULL);
    int result = 3;
    if (argc > 2 && !strcmp(argv[1], "shot")) result = shot(argv[2]);
    else if (argc > 1 && !strcmp(argv[1], "player-cfg")) result = player_cfg();
#if defined PADKEYS_ATARIST || defined PADKEYS_AMIGA
    else if (argc > 4 && !strcmp(argv[1], "pad-page")) result = pad_page(argv[2], atoi(argv[3]), atoi(argv[4]));
#endif
    else if (argc > 1 && !strcmp(argv[1], "trace")) result = trace(held);
#ifdef RRHK_KEY_ROWS
    else result = check(held);
#endif
    SDL_Quit();
    return result;
}
#endif
