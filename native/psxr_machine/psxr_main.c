/* A PlayStation game on PSXRecomp (retrorecomp/psxr_conversion.py) in Retro-Recomp's own window: the host kit's picture, pads, sound and
 * menus, and one memory card file in the game's data folder. The engine's own front end never opens: its program runs in its hidden mode,
 * as the conversion's checks run it, and its frame hook ends each frame here. Original RetroRecomp code: MIT; the engine keeps its own
 * terms (licenses/psxrecomp.md).
 *
 * The engine starts exactly as it was checked, by its own main(), renamed SDL_main by SDL's header. psxr_window.cmake gives
 * six names of its main.cpp to this file, and the engine's source stays as it is:
 *   gpu_set_vblank_callback             rr_psxr_vblank: what the console's vertical blank calls;
 *   spu_output_pop                      rr_psxr_sound: the samples it takes, and throws away in its hidden mode;
 *   memcard_init_slots                  rr_psxr_cards: where the memory cards are;
 *   debug_server_set_shutdown_callback  rr_psxr_stop: the engine's own clean stop;
 *   freeze_heartbeat_start              rr_psxr_watch: its watch over a stuck console, which writes 40 MB when a PC is slow or a menu is open.
 *   GetModuleFileNameW                  rr_psxr_module: the program's own place, from which it finds its files and searches the folders above.
 *
 * It is compiled twice. The checked build (RR_PSXR_CHECKED) has the engine's diagnostics, takes --headless only and never opens a window: the
 * engine keeps its frame, and the console alone is the same (two pads, a card in port 1, none in port 2). The played game is
 * built in the engine's release mode, without them (psxr_engine.check_player_build reads that in the build).
 * RR_PSXR_TRACE=FILE makes either write what its console did (trace_frame): the conversion compares the two.
 *
 * What it does not do yet, and does not show: quick states, multiplayer, several discs, light guns, graphics options, port 2's card. */
#include <SDL.h>
#include <direct.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>
#include "platform_io.h"
#include "save_set_aside.h"
#include "runtime_i18n.h"
#include "hostkit/hostkit.h"
#include "psxr_game.h"          /* RR_PSXR_TITLE, _STATE_NAME, _DISC_SHA, _CONFIG, _BIOS: written by the conversion */
/* The engine's own headers, never a copy of what they declare. */
#include "execution_counts.h"
#include "gpu.h"
#include "memcard.h"
#include "psx_video_timing.h"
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
uint8_t *memory_get_ram_ptr(void);                  /* its C files declare it themselves: 2 MB */

enum { MAX_WIDTH = 640, MAX_HEIGHT = 576, CLOCK = 33868800, RATE = 44100, SOUND = 16384, CARD_FRAMES = 300, STICK_THRESHOLD = 16000,
       RAM = 1 << 21, TRACE_FRAMES = 60, CARD_PATH = 512 };        /* CARD_PATH: the engine cuts a longer one (memcard.c, MemCard.filepath) */

static bool windowed, opened, restarting;
static gpu_vblank_cb engine_frame;
static Stop engine_stop;
static uint64_t frame;          /* vertical blanks since the start, the one in hand included: the engine's own count */
static uint16_t held[2];
static unsigned card_notice;    /* 0 nothing to say; 1 an unusable card file was set aside; 2 it could not be, saving is off */
static char report_path[4096];

/* ---- the picture: the console's own rows, 1x ---- */
static uint32_t canvas[MAX_WIDTH * MAX_HEIGHT];
static int width = 320, height = 240;
static void picture(void) {
    GpuDisplayInfo d;
    gpu_get_display_info(&d);
    if (d.disabled || !d.width || !d.height) {      /* the display is off: black, in the last picture's shape */
        for (int i = 0; i < width * height; ++i) canvas[i] = 0xFF000000u;
        return;
    }
    const uint32_t rows = d.depth24 && d.screen_height ? d.screen_height : d.height;
    if (d.width > MAX_WIDTH || rows > MAX_HEIGHT) return;
    width = (int)d.width;
    height = (int)rows;
    if (d.depth24) { gpu_depth24_stage_scanout(&d, canvas, d.width, 0); return; }
    for (uint32_t y = 0; y < rows; ++y)
        for (uint32_t x = 0; x < d.width; ++x) canvas[y * d.width + x] = gpu_display_pixel_argb(&d, x, y) | 0xFF000000u;
}
static const uint32_t *pixels(void) { return canvas; }
static int pixel_pitch(void) { return width; }
static int visible_width(void) { return width; }
static int visible_height(void) { return height; }
/* 4:3 for the rows shown, whatever their number and the dot clock, as the other core (hostkit/adapters/rrhk_psx.c); a picture of more than
 * 288 rows is two fields of the same screen. */
static int display_width(void) { return (int)(4.0 / 3.0 * (height > 288 ? height / 2 : height) + 0.5) * (height > 288 ? 2 : 1); }

/* ---- what the console did, for the checks: every TRACE_FRAMES blanks a line of the instructions run so far (translated, interpreted) and of
 * three running digests, of the RAM at every blank, of every sample of the sound and of every picture. The same input on the same console
 * gives the same lines, whatever the build. ---- */
static FILE *trace;
static uint64_t seen[3] = {0xCBF29CE484222325u, 0xCBF29CE484222325u, 0xCBF29CE484222325u};
static void digest(int which, const void *data, size_t words) {
    const uint32_t *word = data;
    uint64_t sum = seen[which];
    for (size_t i = 0; i < words; ++i) sum = (sum ^ word[i]) * 0x100000001B3u;
    seen[which] = sum;
}
static void trace_frame(void) {
    if (!trace) return;
    digest(0, memory_get_ram_ptr(), RAM / 4);
    digest(2, canvas, (size_t)width * (size_t)height);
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
    if (trace) digest(1, out, got);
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

/* ---- the pads: a pad word is the console's own, 1 = pressed (the engine's is active low) ---- */
#define PADS(button) {button, button, button, button}
enum { CROSS, CIRCLE, SQUARE, TRIANGLE, L1, R1, L2, R2, L3, R3, START, SELECT, UP, DOWN, LEFT, RIGHT, ANALOG, ACTIONS };
enum { P_SELECT = 1, P_L3 = 2, P_R3 = 4, P_START = 8, P_UP = 16, P_RIGHT = 32, P_DOWN = 64, P_LEFT = 128, P_L2 = 256, P_R2 = 512, P_L1 = 1024,
       P_R1 = 2048, P_TRIANGLE = 4096, P_CIRCLE = 8192, P_CROSS = 16384, P_SQUARE = 32768 };
/* Names, keys and buttons are the PlayStation adapter's (hostkit/adapters/rrhk_psx.c), so a player's saved controls serve on both cores. */
static const RrhkAction actions[ACTIONS] = {
    {"Cross", L"Cross", P_CROSS, RRHK_FACE, SDLK_x, {SDL_SCANCODE_X, SDL_SCANCODE_KP_2}, PADS(SDL_CONTROLLER_BUTTON_A)},
    {"Circle", L"Circle", P_CIRCLE, RRHK_FACE, SDLK_c, {SDL_SCANCODE_C, SDL_SCANCODE_KP_6}, PADS(SDL_CONTROLLER_BUTTON_B)},
    {"Square", L"Square", P_SQUARE, RRHK_FACE, SDLK_w, {SDL_SCANCODE_W, SDL_SCANCODE_KP_4}, PADS(SDL_CONTROLLER_BUTTON_X)},
    {"Triangle", L"Triangle", P_TRIANGLE, RRHK_FACE, SDLK_a, {SDL_SCANCODE_A, SDL_SCANCODE_KP_8}, PADS(SDL_CONTROLLER_BUTTON_Y)},
    {"L1", L"L1", P_L1, RRHK_SYSTEM, SDLK_s, {SDL_SCANCODE_S, SDL_SCANCODE_KP_7}, PADS(SDL_CONTROLLER_BUTTON_LEFTSHOULDER)},
    {"R1", L"R1", P_R1, RRHK_SYSTEM, SDLK_d, {SDL_SCANCODE_D, SDL_SCANCODE_KP_9}, PADS(SDL_CONTROLLER_BUTTON_RIGHTSHOULDER)},
    {"L2", L"L2", P_L2, RRHK_SYSTEM, SDLK_q, {SDL_SCANCODE_Q, SDL_SCANCODE_KP_MULTIPLY}, PADS(RRHK_PAD_LEFT_TRIGGER)},
    {"R2", L"R2", P_R2, RRHK_SYSTEM, SDLK_e, {SDL_SCANCODE_E, SDL_SCANCODE_KP_MINUS}, PADS(RRHK_PAD_RIGHT_TRIGGER)},
    {"L3", L"L3", P_L3, RRHK_SYSTEM, SDLK_z, {SDL_SCANCODE_Z, SDL_SCANCODE_UNKNOWN}, PADS(SDL_CONTROLLER_BUTTON_LEFTSTICK)},
    {"R3", L"R3", P_R3, RRHK_SYSTEM, SDLK_v, {SDL_SCANCODE_V, SDL_SCANCODE_UNKNOWN}, PADS(SDL_CONTROLLER_BUTTON_RIGHTSTICK)},
    {"Start", L"Start", P_START, RRHK_SYSTEM, 0, {SDL_SCANCODE_RETURN, SDL_SCANCODE_KP_ENTER}, PADS(SDL_CONTROLLER_BUTTON_START)},
    {"Select", L"Select", P_SELECT, RRHK_SYSTEM, 0, {SDL_SCANCODE_LSHIFT, SDL_SCANCODE_KP_0}, PADS(SDL_CONTROLLER_BUTTON_BACK)},
    {"Up", L"Up", P_UP, RRHK_DIR, 0, {SDL_SCANCODE_UP, SDL_SCANCODE_KP_5}, PADS(SDL_CONTROLLER_BUTTON_DPAD_UP)},
    {"Down", L"Down", P_DOWN, RRHK_DIR, 0, {SDL_SCANCODE_DOWN, SDL_SCANCODE_KP_1}, PADS(SDL_CONTROLLER_BUTTON_DPAD_DOWN)},
    {"Left", L"Left", P_LEFT, RRHK_DIR, 0, {SDL_SCANCODE_LEFT, SDL_SCANCODE_KP_3}, PADS(SDL_CONTROLLER_BUTTON_DPAD_LEFT)},
    {"Right", L"Right", P_RIGHT, RRHK_DIR, 0, {SDL_SCANCODE_RIGHT, SDL_SCANCODE_KP_PERIOD}, PADS(SDL_CONTROLLER_BUTTON_DPAD_RIGHT)},
    {"Analog", L"Analog", 0, RRHK_SYSTEM, SDLK_f, {SDL_SCANCODE_F, SDL_SCANCODE_UNKNOWN}, PADS(SDL_CONTROLLER_BUTTON_MISC1)}};

static bool digital_pad(int player) { return !sio_get_pad_analog(player); }
/* The words of the frame to come, after the engine set its own (all released: it has no pad in its hidden mode). */
static void feed_pads(void) {
    for (int p = 0; p < 2; ++p) {
        int16_t axes[RRHK_AXES] = {0};
        uint16_t pad = held[p];
        rrhk_pad_axes(p, frame, axes);
        if (digital_pad(p)) {          /* a pad in digital mode does not read its sticks: the left one is the d-pad */
            if (axes[0] < -STICK_THRESHOLD) pad |= P_LEFT; else if (axes[0] > STICK_THRESHOLD) pad |= P_RIGHT;
            if (axes[1] < -STICK_THRESHOLD) pad |= P_UP; else if (axes[1] > STICK_THRESHOLD) pad |= P_DOWN;
            if ((pad & (P_LEFT | P_RIGHT)) == (P_LEFT | P_RIGHT)) pad &= (uint16_t)~(P_LEFT | P_RIGHT);
            if ((pad & (P_UP | P_DOWN)) == (P_UP | P_DOWN)) pad &= (uint16_t)~(P_UP | P_DOWN);
        }
        uint8_t stick[4];
        for (int a = 0; a < 4; ++a) stick[a] = (uint8_t)((axes[a] + 32768) >> 8);
        sio_set_pad_state_slot(p, (uint16_t)~pad);
        sio_set_pad_sticks(p, stick[0], stick[1], stick[2], stick[3]);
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
static bool event(const SDL_Event *e, bool *running) {
    (void)running;
    const unsigned players = rrhk_action_pressed(e, ANALOG);
    for (int p = 0; p < 2; ++p) if (players & (1u << p)) sio_toggle_pad_mode(p);
    return false;
}

/* ---- the memory card of port 1: the raw 128 KiB, by the rules of the other core (psx_machine/psx_main.c), in a folder of this core's
 * own, datas/psxrecomp/saves beside the game. The other core's is datas/saves: a game of this core started beside an export of the same
 * disc never opens nor sets aside the card that export plays with. ---- */
void rr_psxr_cards(const char *folder, const MemcardSlotConfig slots[2]) {
    static char path[8192];
    wchar_t file[4096], up[4096];
    MemcardSlotConfig ours[2] = {slots[0], {NULL, 0}};
    if (!windowed) { memcard_init_slots(folder, ours); return; }
    ours[0] = (MemcardSlotConfig){path, 1};
    bool usable = rr_game_data_file(file, 4096, "psxrecomp\\saves", RR_PSXR_STATE_NAME, RR_PSXR_DISC_SHA, ".mcr") &&
                  rr_to_utf8(file, path, sizeof path) && strlen(path) < CARD_PATH;
    if (usable) {
        for (int level = 3; level > 0; --level) {           /* datas, datas/psxrecomp, then its saves */
            rr_wide_copy(up, 4096, file);
            for (int n = 0; n < level; ++n) { wchar_t *slash = wcsrchr(up, L'\\'); if (slash) *slash = 0; }
            rr_mkdir(up);
        }
        FILE *f = rr_fopen(file, L"rb");
        if (f) {
            fseek(f, 0, SEEK_END);
            const bool whole = ftell(f) == MEMCARD_SIZE;
            fclose(f);
            if (!whole) usable = (card_notice = rr_save_set_aside(file) ? 1 : 2) == 1;
        } else if (rr_exists(file)) usable = (card_notice = rr_save_set_aside(file) ? 1 : 2) == 1;     /* a folder, or unreadable */
    } else card_notice = 2;
    if (!usable) ours[0].enabled = 0;       /* no card in the port: the file stays untouched */
    memcard_init_slots(folder, ours);
    if (!memcard_is_present(0)) {           /* nor when the engine could not open or make the file */
        card_notice = 2;
        fprintf(stderr, "The memory card file cannot be used: nothing is saved.\n");
    }
}

/* ---- the machine ---- */
static RrhkMachine machine;
static int players(void) { return 2; }
/* The engine starts a console once per process: Restart starts the game again, as on the Amiga and the Nintendo 64. */
static void reset(void) { restarting = true; rrhk_resume_fresh_child(); rrhk_stop(); }
static bool run_frame(uint16_t p1, uint16_t p2) { held[0] = p1; held[1] = p2; return true; }
static void pause_machine(bool paused) { if (paused) rumble(true); }
static uint64_t interpreted(void) { uint64_t n = 0; psx_execution_counts(NULL, &n, NULL); return n; }
static uint64_t no_sound_cpu(void) { return 0; }
static uint64_t input_frame(void) { return frame; }
static void follow_frame_rate(void) { machine.frame_seconds = (double)g_psx_vblank_cycles / CLOCK; }     /* 735 samples of sound a frame, or PAL's */
const RrhkMachine *rrhk_adapter(void) {
    if (!machine.actions) {
        machine = (RrhkMachine){
            .ini_section = L"PlayStation", .console_name = "PlayStation",
            .table_players = 2, .players = players, .actions = actions, .action_count = ACTIONS,
            .up = UP, .down = DOWN, .left = LEFT, .right = RIGHT, .start = START,
            .max_width = MAX_WIDTH, .max_height = MAX_HEIGHT, .driven = true,
            .audio_model = RRHK_AUDIO_RING, .audio_rate = RATE, .audio_enable = audio_enable, .audio_channels = 2,
            .reset = reset, .run_frame = run_frame, .pause = pause_machine,
            .pixels = pixels, .pixel_pitch = pixel_pitch, .visible_width = visible_width, .visible_height = visible_height,
            .raster_height = visible_height, .display_width = display_width,
            .audio = audio, .interpreted = interpreted, .audio_interpreted = no_sound_cpu,
            .input_frame = input_frame, .event = event, .no_states = true,
            .analog_sticks = 2, .digital_pad = digital_pad, .rumble = true, .combo_actions = 1u << ANALOG,
            .native_caption = RRHK_CORE_CAPTION,
        };
        follow_frame_rate();
    }
    return &machine;
}

static void restart_self(void) {
    STARTUPINFOW si = {.cb = sizeof si};
    PROCESS_INFORMATION pi;
    wchar_t *line = _wcsdup(GetCommandLineW()), self[4096];
    const DWORD length = GetModuleFileNameW(NULL, self, 4096);
    if (line && length && length < 4096 && CreateProcessW(self, line, NULL, NULL, FALSE, 0, NULL, NULL, &si, &pi)) { CloseHandle(pi.hThread); CloseHandle(pi.hProcess); }
    free(line);
}

/* --report FILE: what a hidden-window check reads of the run. */
static void report(void) {
    uint64_t native = 0, fallback = 0, missed = 0;
    psx_execution_counts(&native, &fallback, &missed);
    FILE *f = report_path[0] ? fopen(report_path, "wb") : NULL;
    if (!f) return;
    fprintf(f, "{\"stage\":\"psxr\",\"frames\":%llu,\"native_entries\":%llu,\"interpreted_opcodes\":%llu,\"width\":%d,\"height\":%d,\"shown_width\":%d,\"card_notice\":%u}\n",
            (unsigned long long)frame, (unsigned long long)native, (unsigned long long)fallback, width, height, display_width(), card_notice);
    fclose(f);
}

static void finish(int status) {
    if (engine_stop) engine_stop();     /* the card to its file, the engine's threads joined */
    report();
    rrhk_close();
    if (restarting) restart_self();
    exit(status);
}

/* The end of a frame of the console: the engine's own work first, then the picture and the sound out, the window's events and menus, and
 * the pads of the next frame in. A menu is a loop inside rrhk_frame_done: the console waits meanwhile. */
static void end_frame(void) {
    sio_set_pad_connected(0, 1);
    sio_set_pad_connected(1, 1);
    if (!windowed) {
        ++frame;                            /* before the engine's work: a run with an end ends inside it */
        engine_frame();
        if (trace) picture();
        trace_frame();
        return;
    }
    if (!opened) {
        if (!rrhk_open(rrhk_adapter(), RR_PSXR_TITLE, 3)) { fprintf(stderr, "The window could not be opened.\n"); finish(3); }
        opened = true;
        if (card_notice) rrhk_notice(rr_tr(card_notice == 1 ? "Save unreadable: set aside" : "Save unreadable: saving is off"), 6000);
    }
    ++frame;                    /* the kit asks for the pads of this blank, as the engine's own input of a check is given at this blank */
    engine_frame();
    picture();
    trace_frame();
    follow_frame_rate();
    if (!rrhk_frame_done()) finish(0);
    feed_pads();
    rumble(false);
    if (!(frame % CARD_FRAMES)) memcard_flush_all();     /* writes a card that changed, nothing else */
}

void rr_psxr_vblank(gpu_vblank_cb callback) {
    const wchar_t *file = _wgetenv(L"RR_PSXR_TRACE");
    if (!trace && file && *file) trace = _wfopen(file, L"wb");
    engine_frame = callback;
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
static bool there(const char *file) { wchar_t wide[4096]; return rr_from_utf8(file, wide, 4096) && rr_exists(wide); }

void rr_psxr_watch(const char *name) { if (!windowed) freeze_heartbeat_start(name); }

/* A hidden game of the conversion ends with the converter that started it, however that one ended. What the engine says reaches its log as
 * it is said (its stdout is fully buffered on Windows): the converter reads there which port the game holds. */
static DWORD WINAPI watch_converter(void *converter) {
    while (WaitForSingleObject(converter, 50) == WAIT_TIMEOUT) fflush(stdout);
    TerminateProcess(GetCurrentProcess(), 4);
    return 0;
}

int main(int argc, char *argv[]) {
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
    if (argc == 3 && !strcmp(argv[1], "--report")) { if (!_fullpath(report_path, argv[2], sizeof report_path)) return 2; }
    else if (argc != 1) { fprintf(stderr, "Usage: %s [--report FILE]\n", argv[0]); return 2; }
    if (!own_folder() || !there(RR_PSXR_CONFIG) || !there(RR_PSXR_BIOS)) {
        fprintf(stderr, "The game's data folder, its description or the BIOS cannot be used.\n");
        return 3;
    }
    _putenv("PSX_INTERNAL_RESOLUTION=1x");
    char *arguments[] = {argv[0], "--no-launcher", "--headless", "--game", RR_PSXR_CONFIG, "--bios", RR_PSXR_BIOS, "--renderer", "software", NULL};
    const int status = SDL_main((int)(sizeof arguments / sizeof *arguments) - 1, arguments);
    if (!opened) fprintf(stderr, "The game did not start (%d).\n", status);
    return status;
}
