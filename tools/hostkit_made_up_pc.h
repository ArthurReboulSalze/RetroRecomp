/* A made-up PC for the checks of the kit's pacing (tools/hostkit_menu_pace, tools/hostkit_late_frames): a clock, a screen, a sound device
 * and a small machine, in one thread, so that a run gives the same figures on any PC, however busy. The linker's --wrap brings the kit's
 * calls here (tools/hostkit_fast_selftest.py MADE_UP_PC). Nothing is seen or heard. Included once, by the check itself.
 *
 * The clock moves by what the kit sleeps, by the waits for the screen, by the work the check gives (`pass`) and by a microsecond each
 * time it is read. The screens, as drivers have them (`screen_is`):
 *   direct   a present returns when its picture is shown, at the next refresh;
 *   queued   a present returns at once while one picture may wait, and waits when one already does (Direct3D's flip, latency 1);
 *   two      the same with two pictures waiting (OpenGL's drivers, which may keep two or three);
 *   flushed  « two », but turning vsync off first waits until those are shown;
 *   wayland  a present waits for the refresh after the last one that waited: one given without waiting leaves it unused, and the next
 *            present returns at once (SDL's wait for a frame callback, SDL_waylandopengles.c).
 * The sound device takes a period of its samples at exactly its rate, from the callback or the queue the kit opened, and gives the
 * check what it plays (`played_period`). Original RetroRecomp code: MIT. */
#ifndef HOSTKIT_MADE_UP_PC_H
#define HOSTKIT_MADE_UP_PC_H
#define SDL_MAIN_HANDLED
#include <SDL.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>
#include "platform_io.h"
#include "hostkit/hostkit_internal.h"

/* The fallback recording of an export is not part of the kit. */
int rr_feedback_toggle(void) { return 0; }
const char *rr_feedback_label(void) { return "F12 Record fallback hints: OFF"; }
int rr_feedback_pending(void) { return 0; }
void rr_feedback_finish(void) {}
#ifndef _WIN32
const void *rr_resource(unsigned id, size_t *size) { (void)id; *size = 0; return NULL; }
#endif

/* ---- the clock, in microseconds, and the sound device that lives on it ---- */
static Uint64 clock_us = 1000000;
static struct {
    SDL_AudioSpec spec;
    bool open, playing;
    double next;                                /* when it takes its next period */
    int16_t queue[1 << 17];                     /* stereo frames of the queue model */
    unsigned read, waiting;                     /* in frames */
} sound;
static void played_period(const int16_t *pcm, unsigned frames, double at);       /* the check's: what is heard, stereo */
static void sound_period(void) {
    static int16_t out[4096 * 2];
    const unsigned frames = sound.spec.samples;
    memset(out, 0, sizeof out);
    if (sound.playing && sound.spec.callback) sound.spec.callback(sound.spec.userdata, (Uint8 *)out, (int)frames * 4);
    else if (sound.playing) {
        const unsigned take = SDL_min(frames, sound.waiting), room = sizeof sound.queue / sizeof sound.queue[0] / 2;
        for (unsigned i = 0; i < take; ++i) {
            out[2 * i] = sound.queue[2 * ((sound.read + i) % room)]; out[2 * i + 1] = sound.queue[2 * ((sound.read + i) % room) + 1];
        }
        sound.read = (sound.read + take) % room; sound.waiting -= take;
    }
    played_period(out, frames, sound.next);
}
static void pass(Uint64 us) {
    static bool inside;                         /* a callback reads the clock: no period inside a period */
    const Uint64 until = clock_us + us;
    if (sound.open && !inside) {
        inside = true;
        while (sound.next <= (double)until) {
            if (clock_us < (Uint64)sound.next) clock_us = (Uint64)sound.next;
            sound_period();
            sound.next += 1e6 * sound.spec.samples / sound.spec.freq;
        }
        inside = false;
    }
    if (clock_us < until) clock_us = until;
}
Uint64 __wrap_SDL_GetPerformanceFrequency(void) { return 1000000; }
Uint64 __wrap_SDL_GetPerformanceCounter(void) { pass(1); return clock_us; }
Uint64 __wrap_SDL_GetTicks64(void) { pass(1); return clock_us / 1000; }
Uint32 __wrap_SDL_GetTicks(void) { pass(1); return (Uint32)(clock_us / 1000); }
void __wrap_SDL_Delay(Uint32 ms) { pass((Uint64)ms * 1000); }

SDL_AudioDeviceID __wrap_SDL_OpenAudioDevice(const char *name, int capture, const SDL_AudioSpec *want, SDL_AudioSpec *have, int changes) {
    (void)name; (void)capture; (void)changes;
    memset(&sound, 0, sizeof sound);
    sound.spec = *want; sound.spec.size = want->samples * 4u;
    if (have) *have = sound.spec;
    sound.open = true; sound.next = (double)clock_us;
    return 2;
}
void __wrap_SDL_CloseAudioDevice(SDL_AudioDeviceID id) { (void)id; sound.open = false; }
void __wrap_SDL_PauseAudioDevice(SDL_AudioDeviceID id, int pause) { (void)id; sound.playing = !pause; }
void __wrap_SDL_LockAudioDevice(SDL_AudioDeviceID id) { (void)id; }
void __wrap_SDL_UnlockAudioDevice(SDL_AudioDeviceID id) { (void)id; }
void __wrap_SDL_ClearQueuedAudio(SDL_AudioDeviceID id) { (void)id; sound.waiting = 0; }
Uint32 __wrap_SDL_GetQueuedAudioSize(SDL_AudioDeviceID id) { (void)id; return sound.waiting * 4u; }
int __wrap_SDL_QueueAudio(SDL_AudioDeviceID id, const void *data, Uint32 bytes) {
    const int16_t *pcm = (const int16_t *)data;
    const unsigned room = sizeof sound.queue / sizeof sound.queue[0] / 2;
    (void)id;
    for (unsigned i = 0; i < bytes / 4u && sound.waiting < room; ++i, ++sound.waiting) {
        const unsigned at = (sound.read + sound.waiting) % room;
        sound.queue[2 * at] = pcm[2 * i]; sound.queue[2 * at + 1] = pcm[2 * i + 1];
    }
    return 0;
}

/* ---- the screen ---- */
static int screen_hz = 60;
static int screen_holds;                        /* the pictures that may wait; 0: a present returns with its picture shown */
static bool screen_flushes, screen_wayland, vsync = true;        /* vsync: as the kit's renderer opens; the kit then measures this screen like any other */
static Uint64 waiting_until, armed;             /* the refresh that shows the last picture given; Wayland's last present that waited */
static Uint64 refresh_after(Uint64 t) { return (t * (Uint64)screen_hz / 1000000u + 1) * 1000000u / (Uint64)screen_hz + 1; }
static void presented(Uint64 shown);            /* the check's: a picture was given, and the refresh that shows it */
static bool screen_is(const char *name) {
    screen_flushes = !strcmp(name, "flushed"); screen_wayland = !strcmp(name, "wayland");
    screen_holds = !strcmp(name, "queued") ? 1 : !strcmp(name, "two") || screen_flushes ? 2 : 0;
    return screen_holds || screen_wayland || !strcmp(name, "direct");
}
static unsigned vsync_switches;
int __wrap_SDL_RenderSetVSync(SDL_Renderer *renderer, int on) {
    (void)renderer;
    if (vsync && !on && screen_flushes && waiting_until > clock_us) pass(waiting_until - clock_us);
    vsync_switches += vsync != (on != 0); vsync = on != 0;
    return 0;
}
void __real_SDL_RenderPresent(SDL_Renderer *renderer);
void __wrap_SDL_RenderPresent(SDL_Renderer *renderer) {
    __real_SDL_RenderPresent(renderer);
    if (vsync && screen_wayland) {
        const Uint64 called = refresh_after(armed);
        if (called > clock_us) pass(called - clock_us);
        armed = clock_us;
    } else if (vsync && screen_holds) {                 /* as many as may wait already do: until one of them is shown */
        const Uint64 others = (Uint64)(screen_holds - 1) * 1000000u / (Uint64)screen_hz;
        if (waiting_until > clock_us + others) pass(waiting_until - others - clock_us);
    }
    Uint64 shown = refresh_after(clock_us);
    if (vsync && screen_holds && shown <= waiting_until) shown = refresh_after(waiting_until);
    if (vsync && !screen_holds && !screen_wayland) pass(shown - clock_us);
    waiting_until = shown;                              /* without vsync: in the place of those that waited */
    presented(shown);
}

/* ---- the machine: a black picture, the usual controls ---- */
enum { A_UP, A_DOWN, A_LEFT, A_RIGHT, A_FIRE, A_START, ACTIONS };
#define NO_PAD ((SDL_GameControllerButton)SDL_CONTROLLER_BUTTON_INVALID)
#define ROW(name, key, bit, group, k1, b1) {name, key, bit, group, 0, {k1, SDL_SCANCODE_UNKNOWN}, {b1, NO_PAD}}
static const RrhkAction actions[ACTIONS] = {
    ROW("Up", L"Up", 1, RRHK_DIR, SDL_SCANCODE_UP, SDL_CONTROLLER_BUTTON_DPAD_UP),
    ROW("Down", L"Down", 2, RRHK_DIR, SDL_SCANCODE_DOWN, SDL_CONTROLLER_BUTTON_DPAD_DOWN),
    ROW("Left", L"Left", 4, RRHK_DIR, SDL_SCANCODE_LEFT, SDL_CONTROLLER_BUTTON_DPAD_LEFT),
    ROW("Right", L"Right", 8, RRHK_DIR, SDL_SCANCODE_RIGHT, SDL_CONTROLLER_BUTTON_DPAD_RIGHT),
    ROW("Button A", L"Fire", 16, RRHK_FACE, SDL_SCANCODE_S, SDL_CONTROLLER_BUTTON_A),
    ROW("Start", L"Start", 32, RRHK_SYSTEM, SDL_SCANCODE_RETURN, SDL_CONTROLLER_BUTTON_START)};
#define W 160
#define H 144
static uint32_t picture[W * H];
static unsigned drawing_us;                     /* what drawing a picture takes */
static const uint32_t *pixels(void) { pass(drawing_us); return picture; }
static int players(void) { return 1; }
static void reset(void) {}
static void pause_machine(bool paused) { (void)paused; }
static uint64_t zero(void) { return 0; }
static int width(void) { return W; }
static int height(void) { return H; }
static size_t audio(int16_t *pcm, size_t capacity);           /* the check's, as the next one */
static bool run_frame(uint16_t p1, uint16_t p2);
static RrhkMachine machine = {
    .ini_section = L"TestMadeUpPc", .console_name = "Made-up PC", .table_players = 1, .players = players,
    .actions = actions, .action_count = ACTIONS, .up = A_UP, .down = A_DOWN, .left = A_LEFT, .right = A_RIGHT, .start = A_START,
    .max_width = W, .max_height = H, .frame_seconds = 1.0 / 60.0,
    .reset = reset, .run_frame = run_frame, .pause = pause_machine, .pixels = pixels,
    .visible_width = width, .visible_height = height, .raster_height = height, .display_width = width,
    .audio = audio, .interpreted = zero, .audio_interpreted = zero};
const RrhkMachine *rrhk_adapter(void) { return &machine; }

static void leave(void) { SDL_Event quit; SDL_zero(quit); quit.type = SDL_QUIT; SDL_PushEvent(&quit); }
static int checks, failures;
static void check(bool ok, const char *what) {
    ++checks;
    if (!ok) { ++failures; printf("FAIL %s\n", what); }
}
#endif
