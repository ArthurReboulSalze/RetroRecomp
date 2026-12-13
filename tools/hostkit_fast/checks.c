/* A computer's fast loading (RrhkMachine.fast_forward) through the host kit's real loop (tools/hostkit_fast_selftest.py).
 *
 * The kit's shell is compiled as an export compiles it, around a small fake machine of this file (no adapter, no ROM): a 50 Hz
 * machine with a black picture that makes a frame of sound every frame, loads fast from its frame 50 for 600 frames of 2 ms of
 * work each, then plays for 100 frames. SDL's dummy drivers: a hidden window and a sound device that plays at its real rate.
 * Checked: the load runs faster than the sound it makes (handed to the device, that sound held the loop at 50 frames a second),
 * nothing is queued meanwhile, about ten pictures a second are presented, a notice moves over them and leaves afterwards, and
 * the sound of play comes back at the machine's speed with a short queue. Original RetroRecomp code: MIT. */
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

/* The fallback recording of an export is not part of the kit. */
int rr_feedback_toggle(void) { return 0; }
const char *rr_feedback_label(void) { return "F12 Record fallback hints: OFF"; }
int rr_feedback_pending(void) { return 0; }
void rr_feedback_finish(void) {}
#ifndef _WIN32
const void *rr_resource(unsigned id, size_t *size) { (void)id; *size = 0; return NULL; }
#endif

/* ---- the fake machine ---- */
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
#define BEFORE 50
#define LOAD 600
#define AFTER 100
#define SIGNS 8
static uint32_t picture[W * H];
static unsigned frames, rate, pairs, presented, queued_in_load, queued_before, queued_after, sign_count, left_over;
static uint64_t signs[SIGNS];
static bool fresh_picture, playing_after;
static Uint64 load_started, load_ended, last_frame;

static bool loading(void) { return frames >= BEFORE && frames < BEFORE + LOAD; }
static const uint32_t *pixels(void) {
    fresh_picture = true;
    if (loading()) ++presented;
    return picture;
}
static int players(void) { return 1; }
static void reset(void) {}
static void pause_machine(bool paused) { (void)paused; }
static size_t audio(int16_t *pcm, size_t capacity) {
    size_t n = (size_t)pairs * 2;
    if (n > capacity) n = capacity;
    memset(pcm, 0, n * sizeof *pcm);
    pairs -= (unsigned)(n / 2);
    return n;
}
static uint64_t zero(void) { return 0; }
static void help_controls(RrhkUi *ui, const RrhkMenuCtx *ctx, int y) { (void)ui; (void)ctx; (void)y; }
static bool run_frame(uint16_t p1, uint16_t p2) {
    (void)p1; (void)p2;
    last_frame = SDL_GetTicks64();
    if (frames == BEFORE) { load_started = last_frame; rrhk_ui()->status[0] = 0; }   /* the software renderer's notice gone */
    if (frames == BEFORE + LOAD) load_ended = last_frame;
    if (loading()) SDL_Delay(2);            /* the machine's own work: at most 500 frames a second */
    pairs = rate / 50;
    ++frames;
    return true;
}
static bool fast_forward(void) { return loading(); }
static void before_frame(const RrhkAudioProbe *a, uint64_t input_frame) {
    (void)input_frame;
    rate = a->audio_rate;
    if (frames > BEFORE && frames < BEFORE + LOAD) { if (a->audio_queued || a->audio_playing) ++queued_in_load; }
    else if (frames <= BEFORE) { if (a->audio_queued > queued_before) queued_before = a->audio_queued; }
    else {
        if (a->audio_queued > queued_after) queued_after = a->audio_queued;
        playing_after = a->audio_playing;
    }
}
/* The picture is black: what else is on a presented picture was drawn by the kit. */
static void before_present(SDL_Renderer *ren) {
    static uint32_t output[1024 * 1024];
    int w, h;
    if (!fresh_picture) return;
    fresh_picture = false;
    if (SDL_GetRendererOutputSize(ren, &w, &h) != 0 || w <= 0 || h <= 0 || w * h > 1024 * 1024) return;
    if (SDL_RenderReadPixels(ren, NULL, SDL_PIXELFORMAT_ARGB8888, output, w * 4) != 0) return;
    uint64_t hash = 0xcbf29ce484222325ull;
    bool drawn = false;
    for (int i = 0; i < w * h; ++i) {
        const bool lit = (output[i] & 0xffffffu) != 0;
        drawn |= lit;
        hash = (hash ^ (lit ? output[i] : 0u)) * 0x100000001b3ull;
    }
    if (!drawn) return;
    if (!loading()) { if (frames > BEFORE + LOAD + 2) ++left_over; return; }
    for (unsigned k = 0; k < sign_count; ++k) if (signs[k] == hash) return;
    if (sign_count < SIGNS) signs[sign_count++] = hash;
}
static void frame_start(void *window, void *ren) { (void)window; (void)ren; }
static int width(void) { return W; }
static int height(void) { return H; }
static RrhkMachine machine = {
    .ini_section = L"TestFast", .console_name = "Fast test", .table_players = 1, .players = players,
    .actions = actions, .action_count = ACTIONS, .up = A_UP, .down = A_DOWN, .left = A_LEFT, .right = A_RIGHT, .start = A_START,
    .max_width = W, .max_height = H, .frame_seconds = 1.0 / 50.0,
    .reset = reset, .run_frame = run_frame, .pause = pause_machine, .pixels = pixels,
    .visible_width = width, .visible_height = height, .raster_height = height, .display_width = width,
    .audio = audio, .interpreted = zero, .audio_interpreted = zero, .help_controls = help_controls,
    .frame_start = frame_start, .before_frame = before_frame, .before_present = before_present, .fast_forward = fast_forward};
const RrhkMachine *rrhk_adapter(void) { return &machine; }

static int checks, failures;
static void check(bool ok, const char *what) {
    ++checks;
    if (!ok) { ++failures; printf("FAIL %s\n", what); }
}

int main(void) {
    SDL_SetMainReady();
    for (int i = 0; i < W * H; ++i) picture[i] = 0xff000000u;
    const int code = rrhk_main(&machine, "Fast game", 2);
    const unsigned load_ms = (unsigned)(load_ended - load_started), after_ms = (unsigned)(last_frame - load_ended);
    printf("load %u ms, %u pictures, %u signs, %u frames with sound queued; after %u ms, queue %u bytes (before %u), rate %u\n",
           load_ms, presented, sign_count, queued_in_load, after_ms, queued_after, queued_before, rate);
    check(code == 0 && frames == BEFORE + LOAD + AFTER, "the run ends after its frames");
    check(rate > 0 && queued_before > 0, "the machine's sound plays before the load");
    check(load_ms < 6000, "the load runs faster than the machine: 600 frames take 12 s at its speed");
    check(queued_in_load == 0, "no sound is queued or played during the load");
    check(presented >= 5 && presented <= load_ms / 100 + 3, "about ten pictures a second are presented");
    check(sign_count >= 2, "a notice is over the pictures of the load, and it moves");
    check(left_over == 0, "the notice leaves with the load");
    check(after_ms >= 1500 && after_ms <= 4000, "play goes on at the machine's speed: 100 frames take 2 s");
    check(playing_after, "the sound plays again");
    check(queued_after < rate, "with a short queue: less than a quarter of a second");
    printf("%d checks, %d failures\n", checks, failures);
    return failures ? 1 : 0;
}
