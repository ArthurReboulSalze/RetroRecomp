/* The host kit's way out when the graphics card's renderer cannot be had (tools/hostkit_renderer_selftest.py).
 *
 * The kit's shell is compiled as an export compiles it, around a small fake machine of this file (no adapter, no ROM), and
 * started once per process under SDL's dummy or offscreen video driver (a hidden window, a few frames, no sound device). The
 * test hooks of a hidden-window run (rrhk_main.c, open_picture_any) refuse the accelerated renderer, or every renderer of the
 * first video driver, and name the driver tried next. One case per process, named by the first argument; this file prints one
 * JSON line (the exit code of the kit, the frames run, the video driver and renderer the game ran on, whether the software
 * notice was shown); the Python side reads it with the [host] lines of stderr. Original RetroRecomp code: MIT. */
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
static uint32_t picture[W * H];
static uint64_t frames;
static bool notice_seen;
static char driver[64] = "none", renderer[64] = "none";
static const uint32_t *pixels(void) { return picture; }
static int players(void) { return 1; }
static void reset(void) {}
static void pause_machine(bool paused) { (void)paused; }
static size_t audio(int16_t *pcm, size_t capacity) { (void)pcm; (void)capacity; return 0; }
static uint64_t zero(void) { return 0; }
static void help_controls(RrhkUi *ui, const RrhkMenuCtx *ctx, int y) { (void)ui; (void)ctx; (void)y; }
static bool run_frame(uint16_t p1, uint16_t p2) {
    (void)p1; (void)p2;
    for (int i = 0; i < W * H; ++i) picture[i] = 0xff000000u | (uint32_t)(i + frames) * 2654435761u >> 8;
    ++frames;
    return true;
}
static int width(void) { return W; }
static int height(void) { return H; }
static void frame_start(void *window, void *ren) {
    (void)window;
    const char *d = SDL_GetCurrentVideoDriver();
    snprintf(driver, sizeof driver, "%s", d ? d : "none");
    SDL_RendererInfo info;
    if (ren && SDL_GetRendererInfo((SDL_Renderer *)ren, &info) == 0) snprintf(renderer, sizeof renderer, "%s", info.name);
    if (!strcmp(rrhk_ui()->status, rr_tr("Software rendering: no graphics acceleration"))) notice_seen = true;
}
static RrhkMachine machine = {
    .ini_section = L"Rend", .console_name = "Renderer test", .table_players = 1, .players = players,
    .actions = actions, .action_count = ACTIONS, .up = A_UP, .down = A_DOWN, .left = A_LEFT, .right = A_RIGHT, .start = A_START,
    .max_width = W, .max_height = H, .frame_seconds = 1.0 / 60.0,
    .reset = reset, .run_frame = run_frame, .pause = pause_machine, .pixels = pixels,
    .visible_width = width, .visible_height = height, .raster_height = height, .display_width = width,
    .audio = audio, .interpreted = zero, .audio_interpreted = zero, .help_controls = help_controls,
    .frame_start = frame_start};
const RrhkMachine *rrhk_adapter(void) { return &machine; }

int main(int argc, char **argv) {
    SDL_SetMainReady();
    const char *name = argc > 1 ? argv[1] : "plain";
    const int code = rrhk_main(&machine, "Renderer game", 2);
    printf("{\"case\":\"%s\",\"exit\":%d,\"frames\":%llu,\"driver\":\"%s\",\"renderer\":\"%s\",\"notice\":%s}\n", name, code,
           (unsigned long long)frames, driver, renderer, notice_seen ? "true" : "false");
    return 0;
}
