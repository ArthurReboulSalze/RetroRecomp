/* A PlayStation game on PSXRecomp (retrorecomp/psxr_conversion.py) in Retro-Recomp's own window: the host kit's picture, pads, sound and
 * menus, and one memory card file in the game's data folder. The engine's own front end never opens: its program runs in its hidden mode,
 * as the conversion's checks run it, and its frame hook ends each frame here. Original RetroRecomp code: MIT; the engine keeps its own
 * terms (licenses/psxrecomp.md).
 *
 * The engine starts exactly as it was checked, by its own main(), renamed SDL_main by SDL's header. psxr_window.cmake gives
 * seven names of its main.cpp to this file, and the engine's source stays as it is:
 *   gpu_set_vblank_callback             rr_psxr_vblank: what the console's vertical blank calls;
 *   spu_output_pop                      rr_psxr_sound: the samples it takes, and throws away in its hidden mode;
 *   memcard_init_slots                  rr_psxr_cards: where the memory cards are;
 *   debug_server_set_shutdown_callback  rr_psxr_stop: the engine's own clean stop;
 *   freeze_heartbeat_start              rr_psxr_watch: its watch over a stuck console, which writes 40 MB when a PC is slow or a menu is open.
 *   GetModuleFileNameW                  rr_psxr_module: the program's own place, from which it finds its files and searches the folders above.
 *   psx_frontend_on_savestate_loaded    rr_psxr_restored: what it does once a state is back; ours, under the real name, first looks at the console.
 * one name its boot_state.c calls:
 *   getenv                              rr_psxr_setting: « yes » to the one setting that puts the whole console in a state.
 * and one name its savestate.c calls:
 *   cdrom_accelerate_after_savestate    rr_psxr_drive_as_saved: nothing, where the engine makes the drive faster than a console's for 3 seconds.
 *
 * It is compiled twice. The checked build (RR_PSXR_CHECKED) has the engine's diagnostics, takes --headless only and never opens a window: the
 * engine keeps its frame, and the console alone is the same (two pads, a card in port 1, none in port 2). The played game is
 * built in the engine's release mode, without them (psxr_engine.check_player_build reads that in the build).
 * RR_PSXR_TRACE=FILE makes either write what its console did (trace_frame): the conversion compares the two.
 *
 * The disc's images and the BIOS are in the program itself (psxr_pack.hpp, write_bios), or, for the checks, in the folder RR_PSXR_FILES
 * names (files_folder): the program holds no path of the PC that made it.
 *
 * Port 2 has no card, as on the other core. A light gun: psxr_gun.inc. A match: psxr_match.inc. */
#include <SDL.h>
#include <SDL_syswm.h>
#include <direct.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <wchar.h>
#include "embedded_resources.h"
#include "platform_io.h"
#include "save_read.h"
#include "runtime_i18n.h"
#include "hostkit/hostkit.h"
#include "psxr_video.h"         /* the picture and the graphics page */
#include "retro_keyboard.h"
#include "psxr_game.h"          /* RR_PSXR_TITLE, _STATE_NAME, _DISC_SHA, _SHEETS, _DESCRIPTION: written by the conversion */
/* The engine's own headers, never a copy of what they declare. */
#include "boot_state.h"
#include "cdrom.h"
#include "cpu_state.h"
#include "execution_counts.h"
#include "fntrace.h"
#include "gpu.h"
#include "memcard.h"
#include "psx_video_timing.h"
#include "savestate.h"
#include "sio.h"
#include "spu.h"
#ifndef RR_PSXR_CHECKED
#error "RR_PSXR_CHECKED: 1 for the build of the checks, 0 for the game a player opens (psxr_window.cmake)"
#endif

int SDL_main(int argc, char *argv[]);
typedef void (*Stop)(void);
void debug_server_set_shutdown_callback(Stop);      /* main.cpp declares it itself: no header of the engine does */
void rr_psxr_vblank(gpu_vblank_cb callback);
uint32_t rr_psxr_sound(int16_t *out, uint32_t frames);
void rr_psxr_cards(const char *folder, const MemcardSlotConfig slots[2]);
void rr_psxr_stop(Stop callback);
void rr_psxr_watch(const char *name);
void freeze_heartbeat_start(const char *name);
DWORD WINAPI rr_psxr_module(HMODULE module, wchar_t *out, DWORD size);
void rr_psxr_restored(void);
void rr_psxr_drive_as_saved(void);
char *rr_psxr_setting(const char *name);
uint8_t *memory_get_ram_ptr(void);                  /* its C files declare these two themselves: 2 MB */
extern CPUState *debug_cpu_ptr;

enum { CLOCK = 33868800, RATE = 44100, SOUND = 16384, CARD_FRAMES = 300,
       RAM = 1 << 21, TRACE_FRAMES = 60, CARD_PATH = 512 };        /* CARD_PATH: the engine cuts a longer one (memcard.c, MemCard.filepath) */

static bool windowed, opened, ended;
static gpu_vblank_cb engine_frame;
static Stop engine_stop;
static uint64_t frame;          /* vertical blanks since the start, the one in hand included: the engine's own count */
static uint16_t held[2];
static unsigned card_notice;    /* 0 nothing to say; 1 an unusable card file was set aside; 2 it could not be, saving is off; 3 another program holds it: left alone */
static unsigned snapshots, states_loaded, states_refused;
static bool state_path(wchar_t *path, size_t capacity);
static char report_path[4096];
/* Our own words, in the game's five languages (rr_words_add), sorted by the English one. */
static const char *const words[][RR_LANGUAGE_COUNT] = {
    {"Change disc: once the game has started", "Changer de disque : une fois le jeu lance", "Cambia disco: a gioco avviato", "Cambiar disco: con el juego iniciado", "Disc wechseln: erst nach dem Spielstart"},
    {"Disc %d/%d cannot be read", "Disque %d/%d illisible", "Disco %d/%d illeggibile", "Disco %d/%d ilegible", "Disc %d/%d nicht lesbar"},
    VIDEO_WORDS};

/* ---- what the console did, for the checks: every TRACE_FRAMES blanks a line of the instructions run so far (translated, interpreted) and of
 * three running digests, of the RAM at every blank, of every sample of the sound and of every picture. The same input on the same console
 * gives the same lines, whatever the build. Beside them, whether the picture and the sound live (`live`, in the report). ---- */
static FILE *trace;
static struct { uint64_t picture, last_change, last_sound; unsigned changes, not_black, with_sound; bool heard; } live;
#define DIGEST 0xCBF29CE484222325u
static uint64_t seen[3] = {DIGEST, DIGEST, DIGEST};
static uint64_t digest(uint64_t sum, const void *data, size_t words) {
    const uint32_t *word = data;
    for (size_t i = 0; i < words; ++i) sum = (sum ^ word[i]) * 0x100000001B3u;
    return sum;
}
static void trace_frame(void) {
    if (!trace) return;
    seen[0] = digest(seen[0], memory_get_ram_ptr(), RAM / 4);
    const uint32_t *points = video_pixels();
    const size_t count = (size_t)video_width() * (size_t)video_height();
    const uint64_t picture = digest(DIGEST, points, count);
    seen[2] = digest(seen[2], &picture, 2);
    uint32_t lit = 0;
    for (size_t i = 0; i < count; ++i) lit |= points[i] & 0xFFFFFF;
    live.not_black += lit != 0;
    if (live.picture && live.picture != picture) ++live.changes, live.last_change = frame;
    live.picture = picture;
    if (live.heard) ++live.with_sound, live.last_sound = frame, live.heard = false;
    if (frame % TRACE_FRAMES) return;
    uint64_t native = 0, fallback = 0;
    psx_execution_counts(&native, &fallback, NULL);
    fprintf(trace, "%llu %llu %llu %016llx %016llx %016llx\n", (unsigned long long)frame, (unsigned long long)native, (unsigned long long)fallback,
            (unsigned long long)seen[0], (unsigned long long)seen[1], (unsigned long long)seen[2]);
    fflush(trace);
}

/* ---- the sound: what the engine took from its SPU since the last frame (the game's thread alone) ---- */
static int16_t taken[2 * SOUND];
static uint32_t taken_count, played;
uint32_t rr_psxr_sound(int16_t *out, uint32_t frames) {
    const uint32_t got = spu_output_pop(out, frames);
    if (trace) {
        seen[1] = digest(seen[1], out, got);
        for (uint32_t i = 0; i < 2 * got && !live.heard; ++i) live.heard = out[i] != 0;
    }
    if (!windowed) return got;
    if (played == taken_count) played = taken_count = 0;
    const uint32_t room = SOUND - taken_count, kept = got < room ? got : room;
    memcpy(taken + 2 * taken_count, out, kept * 2 * sizeof *out);
    taken_count += kept;
    return got;
}
static size_t audio(int16_t *pcm, size_t capacity) {
    size_t n = taken_count - played;
    if (n > capacity / 2) n = capacity / 2;
    memcpy(pcm, taken + 2 * played, n * 2 * sizeof *pcm);
    played += (uint32_t)n;
    return n;
}
static bool audio_enable(unsigned rate) { return rate == RATE; }

/* ---- the pads: a pad word is the console's own, 1 = pressed (the engine's is active low). The table is the other core's too
 * (psx_controls.h); Change disc, its last control, is for a game of several discs. ---- */
enum { RR_PSX_PAD_SELECT = 1 << 0, RR_PSX_PAD_L3 = 1 << 1, RR_PSX_PAD_R3 = 1 << 2, RR_PSX_PAD_START = 1 << 3, RR_PSX_PAD_UP = 1 << 4, RR_PSX_PAD_RIGHT = 1 << 5,
       RR_PSX_PAD_DOWN = 1 << 6, RR_PSX_PAD_LEFT = 1 << 7, RR_PSX_PAD_L2 = 1 << 8, RR_PSX_PAD_R2 = 1 << 9, RR_PSX_PAD_L = 1 << 10, RR_PSX_PAD_R = 1 << 11,
       RR_PSX_PAD_X = 1 << 12, RR_PSX_PAD_A = 1 << 13, RR_PSX_PAD_B = 1 << 14, RR_PSX_PAD_Y = 1 << 15 };     /* X, A, B, Y: Triangle, Circle, Cross, Square */
#include "psx_controls.h"
enum { CONTROLS = DISC };

static bool digital_pad(int player) { return !sio_get_pad_analog(player); }
/* The frames each control was down (controls_log), by what the player held, and in the word the engine then had. */
enum { BY_KEY, BY_BUTTON, BY_STICK, IN_ENGINE, SOURCES };
static uint32_t down_frames[2][CONTROLS][SOURCES];
static void count_controls(int p, const int16_t axes[4]) {
    RrhkUi *ui = rrhk_ui();
    const Uint8 *keyboard = rrhk_keyboard_state();
    const uint16_t engine = (uint16_t)~sio_get_pad_buttons_slot(p), stick = stick_directions(0, axes);
    for (int a = 0; a < CONTROLS; ++a) {
        const uint16_t bit = actions[a].bit;
        const bool key = rr_keyboard_held(keyboard, ui->keys[p][a], &ui->keys[0][0], (int)(sizeof ui->keys / sizeof ui->keys[0][0]));
        down_frames[p][a][BY_KEY] += key;
        down_frames[p][a][BY_BUTTON] += !key && (held[p] & bit);       /* the kit's word is the keyboard's or the gamepad's */
        down_frames[p][a][BY_STICK] += (stick & bit) != 0;
        down_frames[p][a][IN_ENGINE] += (engine & bit) != 0;
    }
}
/* The words of the frame to come, after the engine set its own (all released: it has no pad in its hidden mode). */
static void feed_pads(void) {
    for (int p = 0; p < 2; ++p) {
        int16_t axes[RRHK_AXES] = {0};
        uint16_t pad = held[p];
        rrhk_pad_axes(p, frame, axes);
        if (digital_pad(p)) pad = stick_directions(pad, axes);
        uint8_t stick[4];
        for (int a = 0; a < 4; ++a) stick[a] = (uint8_t)((axes[a] + 32768) >> 8);
        sio_set_pad_state_slot(p, (uint16_t)~pad);
        sio_set_pad_sticks(p, stick[0], stick[1], stick[2], stick[3]);
        count_controls(p, axes);
    }
}
static uint16_t rumbling[2][2];
static void rumble(bool stop) {
    for (int p = 0; p < 2; ++p) {
        uint8_t small = 0, large = 0;
        if (!stop) sio_get_pad_rumble(p, &small, &large);
        const uint16_t strong = (uint16_t)(large * 257u), weak = small ? 0xFFFF : 0;
        /* A motor the game keeps running is renewed every frame; a stop is sent once. */
        if (strong || weak || rumbling[p][0] || rumbling[p][1]) rrhk_rumble(p, strong, weak, strong || weak ? 100 : 0);
        rumbling[p][0] = strong;
        rumbling[p][1] = weak;
    }
}
/* Change disc: the next one of the game, through the engine's own tray (it opens, the disc changes, it closes). Not before the game has started:
 * a lid that opens under the BIOS's introduction stops it for good (psx_disc_tray.h); nor while a state is being loaded, which names its own. */
static bool several_discs(void) { return cdrom_disc_roster_count() > 1; }
static bool loading;                    /* a quick state was given to the engine */
static void change_disc(void) {
    const int count = cdrom_disc_roster_count(), next = cdrom_disc_selected() % count + 1;
    char plate[64];
    if (loading) return;
    if (!fntrace_is_game_started()) { rrhk_notice(rr_tr("Change disc: once the game has started"), 3000); return; }
    snprintf(plate, sizeof plate, rr_tr(cdrom_disc_select(next) ? "Disc %d/%d" : "Disc %d/%d cannot be read"), next, count);
    rrhk_notice(plate, 3000);
}
static unsigned keys_seen, focus_lost, analog_presses[2], analog_taken[2], mode_changes[2];
static bool refused_in_match(void);
static bool event(const SDL_Event *e, bool *running) {
    (void)running;
    const unsigned players = rrhk_action_pressed(e, ANALOG);
    /* Analog and Change disc are not in the words a match carries: pressed there, each would change this PC's console alone. */
    for (int p = 0; p < 2; ++p) if (players & (1u << p) && !refused_in_match()) { ++analog_presses[p]; analog_taken[p] += sio_toggle_pad_mode(p) != 0; }
    if (several_discs() && rrhk_action_pressed(e, DISC) && !refused_in_match()) change_disc();
    keys_seen += e->type == SDL_KEYDOWN && !e->key.repeat;
    focus_lost += e->type == SDL_WINDOWEVENT && e->window.event == SDL_WINDOWEVENT_FOCUS_LOST;
    return false;
}

/* A BREAK of the game's own, in the code that was translated (psxr_translated.h): a console gives it to the game's handler or stops there. The handler answers it here too
 * (psxr_break.h). One that it cannot is told here, once, and counted in controls.txt and in the report; the conversion refuses a game whose routes come to one. Not 0: the
 * translated function ends, the game goes on where its handler went. */
extern unsigned rr_breaks_answered;
int rr_answer_break(CPUState *cpu, uint32_t pc);
static unsigned own_breaks, own_break_code, own_break_pc;
int rr_own_break(CPUState *cpu, uint32_t code, uint32_t pc) {
    const int how = rr_answer_break(cpu, pc);           /* 0 no handler, 1 answered, 2 gone elsewhere */
    if (how == 1) return 0;
    if (own_breaks++) return how;
    own_break_code = code; own_break_pc = pc;
    fprintf(stderr, "The game came to a BREAK instruction of its own (at 0x%08X, code 0x%05X), which this core does not run: it may stop or go wrong from here. Beetle PSX runs it.\n", pc, code);
    return how;
}

/* ---- controls.txt, in the engine's folder: what this run's controls did. Written when the game starts, when its window comes to the front or
 * leaves it, every LOG_FRAMES and at the end, so a run that stopped short says so itself; the run before it is in controls-before.txt. It
 * holds no key's name. ---- */
enum { LOG_FRAMES = 1800 };
static ULONGLONG started, opened_at, front_at;      /* milliseconds of the PC; 0: not yet */
static uint64_t front_frames;
static bool in_front;
static double since(ULONGLONG at) { return (double)(at - started) / 1000; }
static void controls_log(bool ended) {
    static char day[32];
    if (!windowed || !started) return;
    if (!day[0]) {
        const time_t now = time(NULL);
        strftime(day, sizeof day, "%Y-%m-%d %H:%M:%S", localtime(&now));
        remove("controls-before.txt");
        rename("controls.txt", "controls-before.txt");
    }
    FILE *f = fopen("controls.txt", "w");
    if (!f) return;
    fprintf(f, "run of %s: %s after %.1f s, %llu frames\n", day, ended ? "ended by itself or by the player" : "NOT ENDED when this was written,",
            since(GetTickCount64()), (unsigned long long)frame);
    if (!opened) fprintf(f, "window: not open yet\n");
    else if (!front_at) fprintf(f, "window: opened at %.1f s, NEVER in front, and Windows gives the keyboard to the window in front only\n", since(opened_at));
    else fprintf(f, "window: opened at %.1f s, in front for the first time at %.1f s, for %llu frames of %llu, left the front %u times, %s now\n", since(opened_at),
                 since(front_at), (unsigned long long)front_frames, (unsigned long long)frame, focus_lost, in_front ? "in front" : "behind");
    if (rr_breaks_answered) fprintf(f, "BREAK instructions of the game's own, answered by its own handler: %u\n", rr_breaks_answered);
    if (own_breaks) fprintf(f, "BREAK instructions of the game's own, not run: %u, the first at 0x%08X, code 0x%05X\n", own_breaks, own_break_pc, own_break_code);
    fprintf(f, "keys pressed in the window, the menus' and F1 to F12 included: %u\n", keys_seen);
    for (int p = 0; opened && p < 2; ++p) {
        fprintf(f, "player %d: gamepad %s; Analog pressed %u times, taken by the engine %u, its mode changed %u times, %s now\n", p + 1,
                rrhk_ui()->pads[p] ? "connected" : "none", analog_presses[p], analog_taken[p], mode_changes[p], digital_pad(p) ? "digital" : "analog");
        for (int a = 0; a < CONTROLS; ++a) {
            const uint32_t *n = down_frames[p][a];
            if (n[BY_KEY] | n[BY_BUTTON] | n[BY_STICK] | n[IN_ENGINE])
                fprintf(f, "  %s: frames held by the keyboard %u, by the gamepad's button %u, by its stick %u; in the engine's pad %u\n", actions[a].name, n[BY_KEY],
                        n[BY_BUTTON], n[BY_STICK], n[IN_ENGINE]);
        }
    }
    fclose(f);
}
static void follow_controls(void) {
    static bool analog[2];
    for (int p = 0; p < 2; ++p) if (analog[p] != !digital_pad(p)) { analog[p] = !analog[p]; ++mode_changes[p]; }
    const bool front = (SDL_GetWindowFlags(rrhk_window()) & SDL_WINDOW_INPUT_FOCUS) != 0, moved = front != in_front;
    in_front = front;
    front_frames += front;
    if (front && !front_at) front_at = GetTickCount64();
    if (moved || !(frame % LOG_FRAMES)) controls_log(false);
}

/* --input-check FILE, a hidden run: each control's key, posted alone to the window as Windows posts a key, must reach its own button of the
 * pad the engine reads, and no other; Analog's must change the mode of that pad. The focus is not checked: a posted key needs none. One JSON
 * line per control, as the other core's check (rr_psx_input_check). */
static FILE *check;
static int check_at, check_bad;
/* The main keys by their places, from the place 2 of a PC keyboard (the 1) to 0x35 (the slash of a US one): the kit names a key by its place,
 * whatever is printed on it. */
static const SDL_Scancode places[] = {
    SDL_SCANCODE_1, SDL_SCANCODE_2, SDL_SCANCODE_3, SDL_SCANCODE_4, SDL_SCANCODE_5, SDL_SCANCODE_6, SDL_SCANCODE_7, SDL_SCANCODE_8, SDL_SCANCODE_9, SDL_SCANCODE_0,
    SDL_SCANCODE_MINUS, SDL_SCANCODE_EQUALS, SDL_SCANCODE_BACKSPACE, SDL_SCANCODE_TAB,
    SDL_SCANCODE_Q, SDL_SCANCODE_W, SDL_SCANCODE_E, SDL_SCANCODE_R, SDL_SCANCODE_T, SDL_SCANCODE_Y, SDL_SCANCODE_U, SDL_SCANCODE_I, SDL_SCANCODE_O, SDL_SCANCODE_P,
    SDL_SCANCODE_LEFTBRACKET, SDL_SCANCODE_RIGHTBRACKET, SDL_SCANCODE_RETURN, SDL_SCANCODE_LCTRL,
    SDL_SCANCODE_A, SDL_SCANCODE_S, SDL_SCANCODE_D, SDL_SCANCODE_F, SDL_SCANCODE_G, SDL_SCANCODE_H, SDL_SCANCODE_J, SDL_SCANCODE_K, SDL_SCANCODE_L,
    SDL_SCANCODE_SEMICOLON, SDL_SCANCODE_APOSTROPHE, SDL_SCANCODE_GRAVE, SDL_SCANCODE_LSHIFT, SDL_SCANCODE_BACKSLASH,
    SDL_SCANCODE_Z, SDL_SCANCODE_X, SDL_SCANCODE_C, SDL_SCANCODE_V, SDL_SCANCODE_B, SDL_SCANCODE_N, SDL_SCANCODE_M, SDL_SCANCODE_COMMA, SDL_SCANCODE_PERIOD, SDL_SCANCODE_SLASH};
_Static_assert(sizeof places / sizeof *places == 0x35 - 2 + 1, "one key for each place");
/* false: this check does not know the key's place (a keyboard of another shape), so it says nothing of it. */
static bool post_key(SDL_Scancode key, bool down) {
    static const struct { SDL_Scancode key; int code; } named[] = {      /* 0x100: an extended key */
        {SDL_SCANCODE_KP_ENTER, 0x100 | VK_RETURN}, {SDL_SCANCODE_UP, 0x100 | VK_UP}, {SDL_SCANCODE_DOWN, 0x100 | VK_DOWN}, {SDL_SCANCODE_LEFT, 0x100 | VK_LEFT},
        {SDL_SCANCODE_RIGHT, 0x100 | VK_RIGHT}, {SDL_SCANCODE_KP_0, VK_NUMPAD0}, {SDL_SCANCODE_KP_MULTIPLY, VK_MULTIPLY}, {SDL_SCANCODE_KP_MINUS, VK_SUBTRACT},
        {SDL_SCANCODE_KP_PERIOD, VK_DECIMAL}, {SDL_SCANCODE_F8, VK_F8}, {SDL_SCANCODE_F9, VK_F9}};
    int code = key >= SDL_SCANCODE_KP_1 && key <= SDL_SCANCODE_KP_9 ? VK_NUMPAD1 + key - SDL_SCANCODE_KP_1 : 0;
    for (size_t i = 0; i < sizeof named / sizeof *named; ++i) if (named[i].key == key) code = named[i].code;
    UINT place = code ? MapVirtualKeyW(code & 0xFF, MAPVK_VK_TO_VSC) : 0;
    for (size_t i = 0; !code && i < sizeof places / sizeof *places; ++i)
        if (places[i] == key) { place = (UINT)i + 2; code = (int)MapVirtualKeyW(place, MAPVK_VSC_TO_VK); }
    if (!code || !place) return false;
    BYTE keys[256];                                                     /* SDL asks Windows whether Shift is still down: this thread's own answer */
    if (GetKeyboardState(keys)) {
        keys[code & 0xFF] = down ? 0x80 : 0;
        if (key == SDL_SCANCODE_LSHIFT) keys[VK_LSHIFT] = keys[code & 0xFF];
        SetKeyboardState(keys);
    }
    SDL_SysWMinfo info;
    SDL_VERSION(&info.version);
    if (!SDL_GetWindowWMInfo(rrhk_window(), &info)) return false;
    const LPARAM where = 1 | (LPARAM)place << 16 | (code & 0x100 ? (LPARAM)KF_EXTENDED << 16 : 0);
    PostMessageW(info.info.win.window, down ? WM_KEYDOWN : WM_KEYUP, code & 0xFF, down ? where : where | (LPARAM)0xC0000000u);
    return true;
}
static bool port_of_pad(int player);     /* psxr_gun.inc: its port holds no gun */
static int pads_checked(void) { return (port_of_pad(0) + port_of_pad(1)) * CONTROLS; }
static void input_check(bool pressed) {
    enum { MODE_FRAMES = 3600 };         /* the engine changes a pad's mode when the game next reads its pads, which a start may take a while to do */
    static unsigned taken_before;
    static int mode_before, waited;
    static bool posted;
    if (!check || check_at >= pads_checked()) return;
    const int player = port_of_pad(0) ? check_at / CONTROLS : 1, a = check_at % CONTROLS;
    const SDL_Scancode key = rrhk_ui()->keys[player][a];
    if (!pressed) {
        if (waited) return;
        taken_before = analog_taken[player];
        mode_before = sio_get_pad_analog(player);
        posted = key != SDL_SCANCODE_UNKNOWN && post_key(key, true);
        return;
    }
    const unsigned got = (uint16_t)~sio_get_pad_buttons_slot(player), other = (uint16_t)~sio_get_pad_buttons_slot(!player), wanted = posted ? actions[a].bit : 0;
    const unsigned taken = analog_taken[player] - taken_before;
    const bool changed = sio_get_pad_analog(player) != mode_before, locked = sio_get_pad_mode_locked(player) != 0;      /* a game may lock the mode, as on the console */
    const bool analog = a == ANALOG && posted;
    if (analog && !changed && !locked && ++waited < MODE_FRAMES) return;
    const bool ok = got == wanted && !other && (analog ? changed || locked : !taken), skipped = key != SDL_SCANCODE_UNKNOWN && !posted;
    check_bad += !ok;
    if (skipped) fprintf(stderr, "The key of player %d's %s was not checked: its place on this keyboard is not known.\n", player + 1, actions[a].name);
    fprintf(check, "{\"player\":%d,\"action\":\"%s\",\"key\":\"%s\",\"skipped\":%s,\"console_bits\":%u,\"expected\":%u,\"other_pad\":%u,", player + 1, actions[a].name,
            SDL_GetScancodeName(key), skipped ? "true" : "false", got, wanted, other);
    fprintf(check, "\"analog_taken\":%u,\"mode_changed\":%s,\"mode_locked_by_the_game\":%s,\"ok\":%s}\n", taken, a == ANALOG && changed ? "true" : "false",
            locked ? "true" : "false", ok ? "true" : "false");
    if (posted) post_key(key, false);
    waited = 0;
    ++check_at;
}

/* --disc-check FILE DISC, a hidden run: Change disc's key posted as a player presses it, once for each disc on the way to that one, and DISC_WAIT
 * frames later the disc that is in the drive (one JSON line). Restart then starts a console on it: START_DISC, a run of its own in the conversion. */
enum { DISC_FROM = 300, DISC_WAIT = 120 };
static FILE *disc_log;
static int disc_wanted;
static void finish(int status);
static void disc_check(void) {
    static uint64_t from;
    static int presses;
    static bool posted, unknown;
    if (!disc_log || !fntrace_is_game_started()) return;
    if (!from) from = frame + DISC_FROM;
    if (frame < from) return;
    const SDL_Scancode key = rrhk_ui()->keys[0][DISC];
    const unsigned at = (unsigned)((frame - from) % DISC_WAIT);
    if (!at && cdrom_disc_selected() != disc_wanted) {
        posted = key != SDL_SCANCODE_UNKNOWN && post_key(key, true);
        if (!posted) { unknown = true; change_disc(); }         /* the key's place on this keyboard is not known: the change is checked without it */
        ++presses;
    } else if (at == 2 && posted) posted = !post_key(key, false);
    else if (at == DISC_WAIT - 1 && (cdrom_disc_selected() == disc_wanted || presses >= cdrom_disc_roster_count())) {
        fprintf(disc_log, "{\"disc\":%d,\"discs\":%d,\"presses\":%d,\"key_checked\":%s,\"frames\":%llu}\n", cdrom_disc_selected(), cdrom_disc_roster_count(), presses,
                unknown ? "false" : "true", (unsigned long long)frame);
        finish(0);
    }
}

/* --state-check FILE, a hidden run: F8 and F9 posted as a player presses them, and what the console did in the STATE_FRAMES frames after the save
 * and after each load, a line a frame (« run frame RAM picture », 0 for a picture when the display is off: run 0 follows the save, 1 and 2 a load).
 * Before them, the console itself, part by part, at the instant it was saved and the instant each load put it back (state_parts). A run that finds a state at its start only loads it: another process. The converter compares the runs (psxr_conversion.state_check). */
enum { STATE_FRAMES = 300, STATE_PATIENCE = 600 };
static FILE *states_log;
static uint64_t state_from;             /* the frame the first key is pressed at */
static uint64_t bytes_digest(uint64_t sum, const uint8_t *data, size_t size) {
    for (size_t i = 0; i < size; ++i) sum = (sum ^ data[i]) * 0x100000001B3u;
    return sum;
}
/* « saved RAM digest » and so on: the two memories read where the engine keeps them, then what its own snapshot holds of every other part, by
 * the number it gives each (boot_state.h, BS_SEC_*): the processor 1, its small memory 3, the sound's memory a, the disc drive b... */
static void state_parts(const char *when, const CPUState *cpu) {
    if (!states_log) return;
    fprintf(states_log, "%s RAM %016llx\n%s VRAM %016llx\n", when, (unsigned long long)digest(DIGEST, memory_get_ram_ptr(), RAM / 4), when,
            (unsigned long long)bytes_digest(DIGEST, (const uint8_t *)gpu_get_vram(), 1 << 20));
    uint8_t *data = NULL;
    size_t size = 0;
    uint32_t bios, entry, tag;
    uint64_t length;
    savestate_get_integrity(&bios, &entry);
    if (!boot_state_save_buffer_raw(cpu, bios, entry, &data, &size)) return;
    for (size_t at = BOOT_STATE_HEADER_WIRE_BYTES; at + 16 <= size; at += 16 + (size_t)length) {      /* each: its number, its flags, its length, its bytes */
        memcpy(&tag, data + at, 4);
        memcpy(&length, data + at + 8, 8);
        if (length > size - at - 16) break;
        if (tag != BS_SEC_RAM && tag != BS_SEC_VRAM) fprintf(states_log, "%s %x %016llx\n", when, tag, (unsigned long long)bytes_digest(DIGEST, data + at + 16, (size_t)length));
    }
    free(data);
}
static void state_check(void) {
    static int run = -1, step;          /* step: 0 to press, 1 waits for its effect, 2 records */
    static uint64_t since_frame;
    static unsigned before;
    if (!states_log || run > 2 || frame < state_from) return;
    if (run < 0) {
        wchar_t path[4096];
        run = state_path(path, 4096) && rr_exists(path) ? 2 : 0;
    }
    if (step == 0) {
        before = run ? states_loaded : snapshots;
        post_key(run ? SDL_SCANCODE_F9 : SDL_SCANCODE_F8, true);
        since_frame = frame;
        step = 1;
    } else if (step == 1) {
        if ((run ? states_loaded : snapshots) == before) {
            if (frame - since_frame > STATE_PATIENCE) { fprintf(states_log, "run %d: nothing in %d frames\n", run, STATE_PATIENCE); run = 3; }
            return;
        }
        post_key(run ? SDL_SCANCODE_F9 : SDL_SCANCODE_F8, false);
        since_frame = frame - 1;
        step = 2;
    }
    if (step == 2) {
        fprintf(states_log, "%d %llu %016llx %016llx\n", run, (unsigned long long)(frame - since_frame), (unsigned long long)digest(DIGEST, memory_get_ram_ptr(), RAM / 4),
                video_dark ? 0 : (unsigned long long)digest(DIGEST, video_pixels(), (size_t)video_width() * (size_t)video_height()));
        if (frame - since_frame == STATE_FRAMES) {
            if (!run) {             /* a player's start up to here, before any load: what its processor ran */
                uint64_t native = 0, fallback = 0;
                psx_execution_counts(&native, &fallback, NULL);
                fprintf(states_log, "played %llu %llu %llu\n", (unsigned long long)frame, (unsigned long long)native, (unsigned long long)fallback);
            }
            ++run;
            step = 0;
        }
    }
}

/* ---- the memory card of port 1: the raw 128 KiB, by the rules of the other core (psx_machine/psx_main.c), in a folder of this core's
 * own, datas/psxrecomp/saves beside the game. The other core's is datas/saves: a game of this core started beside an export of the same
 * disc never opens nor sets aside the card that export plays with. ---- */
static void make_folders(const wchar_t *file) {      /* datas, datas/psxrecomp, then the file's own there */
    wchar_t up[4096];
    for (int level = 3; level > 0; --level) {
        rr_wide_copy(up, 4096, file);
        for (int n = 0; n < level; ++n) { wchar_t *slash = wcsrchr(up, L'\\'); if (slash) *slash = 0; }
        rr_mkdir(up);
    }
}
#include "psxr_match.inc"
#include "psxr_gun.inc"
void rr_psxr_cards(const char *folder, const MemcardSlotConfig slots[2]) {
    static char path[8192];
    wchar_t *const file = card_file;
    MemcardSlotConfig ours[2] = {slots[0], {NULL, 0}};
    if (!windowed) { memcard_init_slots(folder, ours); return; }
    rr_card_held = match_asked();
    ours[0] = (MemcardSlotConfig){path, 1};
    bool usable = rr_game_data_file(file, 4096, "psxrecomp\\saves", RR_PSXR_STATE_NAME, RR_PSXR_DISC_SHA, ".mcr") &&
                  rr_to_utf8(file, path, sizeof path) && strlen(path) < CARD_PATH;
    if (!usable) file[0] = 0;
    if (usable) {
        if (!in_match()) make_folders(file);
        uint8_t *data;
        size_t size;
        unsigned tries = RR_SAVE_TRIES;
        const RrSaveFound found = rr_save_read(file, MEMCARD_SIZE, &tries, &data, &size);
        free(data);
        if (found == RR_SAVE_HELD) card_notice = 3;                      /* not read: nothing is known of the card it holds */
        else if (found == RR_SAVE_READ && size != MEMCARD_SIZE) card_notice = !in_match() && rr_save_set_aside(file) ? 1 : 3;
        usable = card_notice != 3;
    } else card_notice = 2;
    if (!usable) ours[0].enabled = 0;       /* no card in the port: the file stays untouched */
    if (!usable && in_match()) ours[0] = (MemcardSlotConfig){"match.mcr", 1};      /* a blank one, in memory: there is no such file, and none is made */
    memcard_init_slots(folder, ours);
    if (usable && !memcard_is_present(0)) { /* nor when the engine could not open or make the file */
        card_notice = 2;
        fprintf(stderr, "The memory card file cannot be used: nothing is saved.\n");
        if (in_match()) {                   /* a match is played on a card all the same: a blank one, as for a file in use */
            ours[0] = (MemcardSlotConfig){"match.mcr", 1};
            memcard_init_slots(folder, ours);
        }
    }
}

/* ---- quick states: the engine's own snapshot of its whole console, taken and put back at the next point of the game's code where it can be
 * (savestate.h), so never at the end of a frame itself. A request of the kit is therefore served one frame later: state_ready asks for the
 * snapshot and says « not yet ». A state goes back through the engine's own file, `states/` in its folder: that way alone takes one from an
 * earlier conversion of the same game, and the engine says what it refuses. It reads a damaged one only when it loads it, after our answer to the
 * kit: the file therefore ends with a digest of ours, checked first, and with the disc that was in the drive, which the engine's snapshot does not
 * name. The end also names the engine and the settings the game was built with (psxr_conversion.state_build): the engine takes a state of another
 * build without a word, even one that lacks parts of the console. The memory card is not in a state. ---- */
enum { STATE_BUILD = sizeof RR_PSXR_STATE_BUILD - 1, STATE_END = 8 + STATE_BUILD + 9 };      /* the mark, the build, the disc (from 1), the digest of what is before */
/* Raise the number of the mark by hand when a change alters what a snapshot holds or how it comes back and state_build cannot see it: the answer
 * of rr_psxr_setting, our functions the engine calls at a load (psx_frontend_on_savestate_loaded, rr_psxr_drive_as_saved, slot_of), the lines
 * [runtime] of the game's description (psxr_conversion.game_config). */
static const char STATE_MARK[] = "RRPSXRS2" RR_PSXR_STATE_BUILD;
static struct { uint8_t *data; size_t size; uint64_t frame; int disc; } snapshot;
static void take_snapshot(const CPUState *cpu, uint32_t bios, uint32_t entry) {
    free(snapshot.data);
    if (!boot_state_save_buffer(cpu, bios, entry, &snapshot.data, &snapshot.size)) snapshot.data = NULL;
    snapshot.frame = frame;
    snapshot.disc = cdrom_disc_selected();
    ++snapshots;
    state_parts("saved", cpu);
}
/* The engine calls it the instant its console is back, before one instruction runs: main.cpp's own is under the name psxr_window.HOOKS gives it. */
void psx_frontend_on_savestate_loaded(void) {
    state_parts("restored", debug_cpu_ptr);
    rr_psxr_restored();
}
/* The engine cuts every wait of the drive to 4,096 cycles for 180 pictures after a load, so that a load asked during a read shows its next picture
 * sooner. The game then goes another way than the console that was saved (Resident Evil: another RAM from the first picture, its loads shorter):
 * here the drive goes on as it was saved. */
void rr_psxr_drive_as_saved(void) {}
/* The engine's snapshot leaves three parts out: when the next interrupt may be taken, the memory control registers and the scheduler's return task.
 * It clears the first at a load, so a state taken in the moments after an interrupt went on otherwise (Metal Gear Solid, from the first picture). It writes and
 * reads all three when this setting is there, in a build with its diagnostics: boot_state.c alone is compiled as one, for that function only. */
char *rr_psxr_setting(const char *name) {
    static char yes[] = "1";
    return !strcmp(name, "PSX_TAS_SAVE_STATE_AT") ? yes : NULL;
}
static bool state_ready(void) {
    if (loading) return false;
    if (snapshot.data && snapshot.frame + 1 >= frame) return true;
    (void)savestate_request_checkpoint(take_snapshot);      /* refused while one is asked: it is on its way */
    return false;
}
/* The engine's quick slot, under the name of the disc the state was taken with: the engine then puts that disc in the drive itself, the instant it
 * puts the console back, and the former one again if it refuses the state. */
static char slot[600];
static bool slot_of(int disc) {
    const int mounted = savestate_disc_scope();
    if (several_discs()) savestate_set_disc_scope(disc);
    const bool named = savestate_slot_path(SAVESTATE_QUICK_SLOT, slot, sizeof slot);
    savestate_set_disc_scope(mounted);
    return named;
}
static void state_end(uint8_t end[STATE_END], const uint8_t *data, size_t size, int disc) {
    const uint64_t sum = bytes_digest(DIGEST ^ (uint64_t)disc, data, size);
    memcpy(end, STATE_MARK, 8 + STATE_BUILD);
    end[STATE_END - 9] = (uint8_t)disc;
    for (int i = 0; i < 8; ++i) end[STATE_END - 8 + i] = (uint8_t)(sum >> 8 * i);
}
static bool write_whole(FILE *f, const void *data, size_t size, const void *end, size_t end_size) {
    if (!f) return false;
    const bool ok = fwrite(data, 1, size, f) == size && fwrite(end, 1, end_size, f) == end_size;
    return !fclose(f) && ok;
}
static uint8_t *read_whole(const wchar_t *path, size_t *size) {
    *size = 0;
    FILE *f = _wfopen(path, L"rb");
    if (!f) return NULL;
    const long length = fseek(f, 0, SEEK_END) ? -1 : ftell(f);
    uint8_t *data = length > 0 && !fseek(f, 0, SEEK_SET) ? malloc((size_t)length) : NULL;
    if (data && fread(data, 1, (size_t)length, f) != (size_t)length) { free(data); data = NULL; }
    fclose(f);
    if (data) *size = (size_t)length;
    return data;
}
static bool state_file(const wchar_t *path, bool load) {
    char why[256] = "";
    uint8_t end[STATE_END];
    if (!load) {
        if (!snapshot.data || (several_discs() && !snapshot.disc)) return false;      /* no disc in the drive, after a change that failed: no load could put it back */
        state_end(end, snapshot.data, snapshot.size, snapshot.disc);
        return write_whole(_wfopen(path, L"wb"), snapshot.data, snapshot.size, end, STATE_END);
    }
    uint32_t bios, entry;
    size_t size;
    uint8_t *data = read_whole(path, &size);
    size = size > STATE_END ? size - STATE_END : 0;
    const int disc = size ? data[size + STATE_END - 9] : 0;
    if (size) state_end(end, data, size, disc);
    const bool whole = size && !memcmp(end, data + size, STATE_END);
    savestate_get_integrity(&bios, &entry);
    savestate_configure("states", bios, entry, NULL, 0);
    for (int other = 1; other <= cdrom_disc_roster_count(); ++other) if (slot_of(other)) remove(slot);      /* what a run that was cut left there */
    loading = whole && boot_state_check_buffer_any_build(data, size, bios, entry, why, sizeof why) &&
              (!several_discs() || (disc >= 1 && disc <= cdrom_disc_roster_count())) && slot_of(disc) && write_whole(fopen(slot, "wb"), data, size, NULL, 0) &&
              savestate_request_load(SAVESTATE_QUICK_SLOT);
    free(data);
    if (!loading) { ++states_refused; fprintf(stderr, "The quick state was not loaded: %s\n", why[0] ? why : "it is of another build of this game, or not a whole one"); }
    return loading;
}
/* What became of the state given to the engine: it is back before this frame's end, or the engine left the game as it was. */
static void follow_state(void) {
    if (!loading || savestate_pending()) return;
    loading = false;
    free(snapshot.data);
    snapshot.data = NULL;
    remove(slot);
    if (savestate_take_load_completed()) { ++states_loaded; return; }
    ++states_refused;
    rrhk_notice(rr_tr("No compatible quick state to load"), 1800);
}
static bool state_path(wchar_t *path, size_t capacity) {
    if (!rr_game_data_file(path, capacity, "psxrecomp\\states", RR_PSXR_STATE_NAME, RR_PSXR_DISC_SHA, ".state")) return false;
    make_folders(path);
    return true;
}

/* ---- the machine ---- */
static RrhkMachine machine;
static int players(void) { return 2; }
/* The engine starts a console once per process: Restart starts the game again, as on the Amiga and the Nintendo 64, with the disc that is in the
 * drive, as on the other core: a second disc that is a game of its own starts by « Change disc », then Restart. */
#define START_DISC "RR_PSXR_DISC"
static void reset(void) {
    char disc[8];
    snprintf(disc, sizeof disc, "%d", cdrom_disc_selected());
    rrhk_environment(START_DISC, disc);         /* the new program's, not this one's; the kit ends this one's loop (rrhk_restart.inc) */
    if (!rrhk_start_again(NULL)) rrhk_environment(START_DISC, "");
}
static bool run_frame(uint16_t p1, uint16_t p2) { held[0] = p1; held[1] = p2; return true; }
static void pause_machine(bool paused) { if (paused) rumble(true); }
static uint64_t interpreted(void) { uint64_t n = 0; psx_execution_counts(NULL, &n, NULL); return n; }
static uint64_t no_sound_cpu(void) { return 0; }
static uint64_t input_frame(void) { return frame; }
static void follow_frame_rate(void) { machine.frame_seconds = (double)g_psx_vblank_cycles / CLOCK; }     /* the console's own: NTSC 59.82, 59.93 interlaced; PAL 49.75 */
const RrhkMachine *rrhk_adapter(void) {
    if (!machine.actions) {
        machine = (RrhkMachine){
            .ini_section = L"PlayStation", .console_name = "PlayStation",
            .table_players = 2, .players = players, .actions = actions, .action_count = several_discs() ? ACTIONS : CONTROLS,
            .up = UP, .down = DOWN, .left = LEFT, .right = RIGHT, .start = START,
            .max_width = VIDEO_WIDTH, .max_height = VIDEO_HEIGHT, .driven = true,
            .audio_model = RRHK_AUDIO_RING, .audio_rate = RATE, .audio_enable = audio_enable, .audio_channels = 2,
            .reset = reset, .run_frame = run_frame, .pause = pause_machine,
            .pixels = video_pixels, .pixel_pitch = video_pitch, .visible_width = video_width, .visible_height = video_height,
            .raster_height = video_raster_height, .display_width = video_display_width,
            .gfx_options = video_options, .gfx_option_count = video_option_count, .gfx_apply = video_apply, .drawn_scale = video_scale,
            .audio = audio, .interpreted = interpreted, .audio_interpreted = no_sound_cpu,
            .input_frame = input_frame, .event = event, .state_path = state_path, .state_ready = state_ready, .state_file = state_file,
            .analog_sticks = 2, .digital_pad = digital_pad, .rumble = true, .combo_actions = 1u << ANALOG,
            .native_caption = RRHK_CORE_CAPTION,
        };
        match_machine(&machine);
        gun_machine(&machine);
        follow_frame_rate();
    }
    return &machine;
}

/* --report FILE: what a hidden-window check reads of the run. */
static void report(void) {
    uint64_t native = 0, fallback = 0, missed = 0;
    psx_execution_counts(&native, &fallback, &missed);
    FILE *f = report_path[0] ? fopen(report_path, "wb") : NULL;
    if (!f) return;
    fprintf(f, "{\"stage\":\"psxr\",");
    video_report(f);
    fprintf(f, "\"states_loaded\":%u,\"states_refused\":%u,\"disc\":%d,\"discs\":%d,\"frames\":%llu,\"native_entries\":%llu,\"interpreted_opcodes\":%llu,\"picture_changes\":%u,\"last_picture_change\":%llu,\"pictures_not_black\":%u,\"frames_with_sound\":%u,\"last_sound\":%llu,\"own_breaks\":%u,\"own_breaks_answered\":%u,\"width\":%d,\"height\":%d,\"shown_width\":%d,\"card_notice\":%u}\n",
            states_loaded, states_refused, cdrom_disc_selected(), cdrom_disc_roster_count(), (unsigned long long)frame, (unsigned long long)native, (unsigned long long)fallback,
            live.changes, (unsigned long long)live.last_change, live.not_black, live.with_sound, (unsigned long long)live.last_sound, own_breaks, rr_breaks_answered, video_width(), video_height(), video_display_width(), card_notice);
    fclose(f);
}

static void finish(int status) {
    ended = true;
    if (engine_stop) engine_stop();     /* the card to its file, the engine's threads joined */
    report();
    video_close();
    controls_log(true);
    if (check) fclose(check);
    if (states_log) fclose(states_log);
    if (disc_log) fclose(disc_log);
    rrhk_close();
    if (!rrhk_start_again_now()) status = 3;        /* a restart: every file is written */
    exit(status);
}

/* The end of a frame of the console: the engine's own work first, then the picture and the sound out, the window's events and menus, and
 * the pads of the next frame in. A menu is a loop inside rrhk_frame_done: the console waits meanwhile. */
static void end_frame(void) {
    sio_set_pad_connected(0, 1);
    sio_set_pad_connected(1, 1);
    guns_plugged();
    if (!windowed) {
        ++frame;                            /* before the engine's work: a run with an end ends inside it */
        engine_frame();
        /* The engine's scripted pad pushes its left stick along with the cross once a game has asked for an analog pad (main.cpp, apply_input_override_to_sio: « not hardware
         * behaviour »); a console's does not, nor does ours (feed_pads). Legend of Mana reads both, and would have been checked with a press the player never makes. */
        sio_set_pad_sticks(0, 0x80, 0x80, 0x80, 0x80);
        feed_guns();
        if (trace) video_frame();
        trace_frame();
        digests_log();
        return;
    }
    if (!opened) {
        if (getenv("RETRORECOMP_HOST_TEST_FRAMES")) video_checks(rrhk_adapter());
        if (!rrhk_open(rrhk_adapter(), RR_PSXR_TITLE, 3)) { fprintf(stderr, "The window could not be opened.\n"); finish(3); }
        opened = true;
        opened_at = GetTickCount64();
        if (card_notice == 3) rrhk_notice(rr_tr("Save file in use elsewhere: nothing is saved"), 12000);
        else if (card_notice) rrhk_notice(rr_tr(card_notice == 1 ? "Save unreadable: set aside" : "Save unreadable: saving is off"), 6000);
    }
    ++frame;                    /* the kit asks for the pads of this blank, as the engine's own input of a check is given at this blank */
    engine_frame();
    video_frame();
    trace_frame();
    digests_log();
    follow_frame_rate();
    follow_state();
    state_check();
    disc_check();
    input_check(false);
    if (!rrhk_frame_done()) finish(check && (check_bad || check_at < pads_checked()) ? 5 : 0);
    video_settle();
    feed_pads();
    feed_guns();
    follow_controls();
    input_check(true);
    if (check && check_at == pads_checked()) { check_bad += gun_check(check); finish(check_bad ? 5 : 0); }
    rumble(false);
    if (!(frame % CARD_FRAMES)) memcard_flush_all();     /* writes a card that changed, nothing else */
}

void rr_psxr_vblank(gpu_vblank_cb callback) {
    const wchar_t *file = _wgetenv(L"RR_PSXR_TRACE");
    if (!trace && file && *file) trace = _wfopen(file, L"wb");
    engine_frame = callback;
    if (windowed) video_start();
    gpu_set_vblank_callback(end_frame);
}
void rr_psxr_stop(Stop callback) {
    engine_stop = callback;
    debug_server_set_shutdown_callback(callback);
}

/* The engine keeps its files beside the program and looks for some in the folders above it: its settings, mods, notes of the code it saw, a
 * catalogue that starts another program (three folders up), a BIOS (up to the root of the drive). The played game answers with a place of its
 * own, datas/psxrecomp/<disc>/engine beside the game: all of it is written there, and three folders up is still the game's own datas. The BIOS
 * and the notes are given whole, so neither is searched for. */
static wchar_t home[4096];
static bool own_folder(void) {
    if (!rr_executable_directory(home, 4096)) return false;
    wchar_t disc[16];
    swprintf(disc, 16, L"\\%.12hs", RR_PSXR_DISC_SHA);
    const wchar_t *const parts[] = {L"\\datas", L"\\psxrecomp", disc, L"\\engine"};
    for (int n = 0; n < 4; ++n) {
        if (rr_wide_append(home, 4096, parts[n])) return false;
        rr_mkdir(home);
    }
    wchar_t notes[4200];
    if (swprintf(notes, 4200, L"PSX_OVERLAY_CAPTURES=%ls\\overlay_captures.json", home) < 0 || _wputenv(notes)) return false;
    return !_wchdir(home);              /* its run report and crash trace go to the current folder */
}
DWORD WINAPI rr_psxr_module(HMODULE module, wchar_t *out, DWORD size) {
    if (!windowed || module) return GetModuleFileNameW(module, out, size);
    const int length = swprintf(out, size, L"%ls\\game.exe", home);
    return length < 0 ? size : (DWORD)length;      /* as Windows says « too long » */
}
/* Windows declares that name as a DLL's, so main.cpp calls ours through a pointer the linker makes, and lld's --gc-sections (toolchain.py) does
 * not count that call: without another use it drops the function, and the game stopped before its first frame. main() is that use. */
static DWORD (WINAPI *const volatile module_kept)(HMODULE, wchar_t *, DWORD) = rr_psxr_module;
/* The BIOS travels in the program, as in the other core's games (psx_build.py): the engine reads it by its path, so it is put in the folder. */
enum { BIOS_RESOURCE = 104 };
static bool cannot_write;               /* why the game does not start: its folder, not its file */
static bool write_bios(const wchar_t *folder) {
    static wchar_t file[4200];
    size_t size;
    const void *data = rr_resource(BIOS_RESOURCE, &size);
    if (!data || swprintf(file, 4200, L"%ls\\bios.bin", folder) < 0) return false;
    size_t there = 0;
    uint8_t *old = read_whole(file, &there);
    const bool same = old && there == size && !memcmp(old, data, size);
    free(old);
    return same || write_whole(_wfopen(file, L"wb"), data, size, NULL, 0);
}
/* A game with no other BIOS than the free one: the engine takes no path for it and goes by a name of its own, bios/openbios.bin beside the program (main.cpp, resolve_bios_for_runtime),
 * which for it is `home` (rr_psxr_module). Until 30 December 2026 it was not there, and no game without a BIOS of the player's started. `given`: that BIOS, where the game has it. */
int psx_bios_has_selectable(void);      /* 0: the free BIOS is the only one in the program */
static bool free_bios(const wchar_t *given) {
    static wchar_t file[4200];
    if (psx_bios_has_selectable()) return true;
    if (swprintf(file, 4200, L"%ls\\bios", home) < 0) return false;
    rr_mkdir(file);
    if (rr_wide_append(file, 4200, L"\\openbios.bin")) return false;
    size_t size = 0, there = 0;
    uint8_t *data = read_whole(given, &size), *old = read_whole(file, &there);
    const bool same = data && old && there == size && !memcmp(old, data, size), done = same || (data && write_whole(_wfopen(file, L"wb"), data, size, NULL, 0));
    cannot_write = data && !done;
    free(data);
    free(old);
    return done;
}
/* Where the engine finds the sheets of the discs and the BIOS: engine/disc in the game's own place, written from the game itself. Its images are
 * read out of the game (psxr_pack.hpp). A check may name a folder that has them all as files instead, in RR_PSXR_FILES. */
int rr_pack_open(const char *program, const char *folder);
static bool files_folder(wchar_t *out, size_t capacity) {
    static wchar_t self[4096];
    static char program[8192], folder[8192];
    const wchar_t *given = _wgetenv(L"RR_PSXR_FILES");
    if (given && *given) return !rr_wide_copy(out, capacity, given);
    const DWORD length = GetModuleFileNameW(NULL, self, 4096);
    if (!length || length >= 4096 || rr_wide_copy(out, capacity, home) || rr_wide_append(out, capacity, L"\\disc") ||
        !rr_to_utf8(self, program, sizeof program) || !rr_to_utf8(out, folder, sizeof folder)) return false;
    const int opened = rr_pack_open(program, folder);
    cannot_write = opened < 0 || (opened && !write_bios(out));
    return opened > 0 && !cannot_write;
}
/* The BIOS and the engine's description of the game, written anew at each start with where the discs are now. False: a file is not there. */
static char bios_file[8192], description[8192], first_disc[8192];      /* the last: the sheet of the disc to start with, when it is not the first */
static bool describe_game(void) {
    static const char *const sheets[] = {RR_PSXR_SHEETS};
    static wchar_t folder[4096], file[4200];
    static char text[8192];
    const wchar_t *given = _wgetenv(L"RR_PSXR_BIOS");
    if (!files_folder(folder, 4096)) return false;
    if (swprintf(file, 4200, L"%ls\\bios.bin", folder) < 0) return false;
    if (given && *given && rr_wide_copy(file, 4200, given)) return false;
    if (!rr_exists(file) || !free_bios(file) || !rr_to_utf8(file, bios_file, sizeof bios_file)) return false;
    if (swprintf(file, 4200, L"%ls\\game.toml", home) < 0 || !rr_to_utf8(file, description, sizeof description)) return false;
    FILE *f = _wfopen(file, L"wb");
    if (!f) { cannot_write = true; return false; }
    /* A player's game starts as the console does: the BIOS's introduction, then its own code for its services. The routes of the conversion start
     * at the game, on the engine's services (`bios_hle`), as its checked build does: a run compared with that one says so here. */
    static const char described[] = RR_PSXR_DESCRIPTION, at_the_game[] = "bios_hle = true";
    const char *const setting = getenv("RR_PSXR_AT_THE_GAME") ? NULL : strstr(described, at_the_game);
    if (setting) fprintf(f, "%.*sbios_hle = false%s", (int)(setting - described), described, setting + sizeof at_the_game - 1);
    else fputs(described, f);
    bool found = true;
    const char *const asked = getenv(START_DISC);
    const size_t first = asked ? strtoul(asked, NULL, 10) : 0;
    fputs("discs = [", f);
    for (size_t i = 0; i < sizeof sheets / sizeof *sheets; ++i) {
        wchar_t name[256];
        found = found && rr_from_utf8(sheets[i], name, 256) && swprintf(file, 4200, L"%ls\\%ls", folder, name) >= 0 && rr_exists(file) &&
                rr_to_utf8(file, text, sizeof text);
        for (char *c = text; *c; ++c) if (*c == '\\') *c = '/';
        fprintf(f, "%s\"%s\"", i ? ", " : "", text);
        if (i && i + 1 == first) memcpy(first_disc, text, sizeof text);
    }
    fputs("]\n", f);
    const bool written = !ferror(f);
    return !fclose(f) && written && found;
}

void rr_psxr_watch(const char *name) { if (!windowed) freeze_heartbeat_start(name); }

/* A game that cannot start says why in a box: it has no window yet. */
static void refuse(const char *said) {
    fprintf(stderr, "%s\n", said);
    if (!getenv("RETRORECOMP_HOST_TEST_FRAMES")) SDL_ShowSimpleMessageBox(SDL_MESSAGEBOX_ERROR, RR_PSXR_TITLE, said, NULL);
}

/* The engine ends the program itself when the game goes where no code is (its fatal traps call exit): the window must not just vanish. */
static void stopped(void) {
    if (ended) return;
    if (opened) SDL_HideWindow(rrhk_window());
    refuse("The game has stopped: it met an error it cannot go on from.");
}

/* A hidden game of the conversion ends with the converter that started it, however that one ended. What the engine says reaches its log as
 * it is said (its stdout is fully buffered on Windows): the converter reads there which port the game holds. */
static DWORD WINAPI watch_converter(void *converter) {
    while (WaitForSingleObject(converter, 50) == WAIT_TIMEOUT) fflush(stdout);
    TerminateProcess(GetCurrentProcess(), 4);
    return 0;
}

int main(int argc, char *argv[]) {
    if (!module_kept) return 4;
    const char *converter = getenv("RR_PSXR_CONVERTER");
    if (converter && *converter) {
        const HANDLE process = OpenProcess(SYNCHRONIZE, FALSE, strtoul(converter, NULL, 10));
        if (!process || !CreateThread(NULL, 0, watch_converter, process, 0, NULL)) return 4;
    }
    bool hidden = false;
    for (int i = 1; i < argc; ++i) hidden = hidden || !strcmp(argv[i], "--headless");
    if (RR_PSXR_CHECKED) {
        if (hidden) return SDL_main(argc, argv);
        fprintf(stderr, "This build is for the conversion's checks: --headless.\n");
        return 2;
    }
    windowed = true;
    started = GetTickCount64();
    if (argc == 3 && !strcmp(argv[1], "--report")) { if (!_fullpath(report_path, argv[2], sizeof report_path)) return 2; }
    else if (argc == 3 && !strcmp(argv[1], "--input-check")) { if (!getenv("RETRORECOMP_HOST_TEST_FRAMES") || !(check = fopen(argv[2], "wb"))) return 2; }
    else if (argc == 4 && !strcmp(argv[1], "--state-check")) {
        state_from = strtoull(argv[3], NULL, 10);
        if (!getenv("RETRORECOMP_HOST_TEST_FRAMES") || !(states_log = fopen(argv[2], "wb"))) return 2;
    }
    else if (argc == 4 && !strcmp(argv[1], "--disc-check")) {
        disc_wanted = atoi(argv[3]);
        if (!getenv("RETRORECOMP_HOST_TEST_FRAMES") || !(disc_log = fopen(argv[2], "wb"))) return 2;
    }
    else if (argc != 1) { fprintf(stderr, "Usage: %s [--report FILE | --input-check FILE | --state-check FILE FRAME | --disc-check FILE DISC]\n", argv[0]); return 2; }
    if (!own_folder()) cannot_write = true;
    if (cannot_write || !describe_game()) {
        /* Windows stops at 260 letters, and the files of a game are in folders of its own beside it: at 237 for `home` they still fit */
        refuse(cannot_write && wcslen(home) > 237 ? "The path of this game is too long for Windows. Move the game to a folder with a shorter path."
             : cannot_write ? "The game cannot write in its folder, datas beside it: the folder or a file in it may be read-only, or the disk full."
                            : "The game cannot read its own disc: its file may be cut short or damaged.");
        return 3;
    }
    rr_words_add(&words[0][0], sizeof words / sizeof *words);
    controls_log(false);
    atexit(stopped);
    _putenv("PSX_INTERNAL_RESOLUTION=1x");      /* the console's; the player's is the graphics page's (psxr_video.c) */
    _putenv("PSX_GL_HIRES_WINDOW=0");           /* a card too small for 8x draws at 4x: the engine's way of keeping 8x is for its own window */
    char *arguments[] = {argv[0], "--no-launcher", "--headless", "--game", description, "--bios", bios_file, "--renderer", "software", first_disc[0] ? "--disc" : NULL, first_disc, NULL};
    const int status = SDL_main((int)(sizeof arguments / sizeof *arguments) - (first_disc[0] ? 1 : 3), arguments);
    ended = true;
    if (!opened) refuse("The game did not start: the disc or the BIOS in its file is damaged.");
    return status;
}
