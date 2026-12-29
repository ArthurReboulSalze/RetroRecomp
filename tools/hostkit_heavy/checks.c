/* « This resolution is too heavy for this PC » (HOST_KIT D72, rrhk_heavy.inc), through the kit's real loop on the made-up PC of tools/hostkit_made_up_pc.h
 * (tools/hostkit_heavy_selftest.py).
 *
 *   heavy <case> <scale>
 *
 * Twenty seconds of a machine that draws at `scale` times the console's resolution; the case says what each frame takes and what happens meanwhile. The kit
 * says its notice on stderr, which the self-test counts. No visible window, no sound. Original RetroRecomp code: MIT. */
#include "../hostkit_made_up_pc.h"

static const char *what;
static int scale;
static unsigned frames, turns, halts, pause;
static bool is(const char *name) { return !strcmp(what, name); }
static int drawn_scale(void) { return scale; }

static void press(SDL_Scancode key, Uint16 mod) {
    SDL_Event event; SDL_zero(event);
    event.type = SDL_KEYDOWN; event.key.state = SDL_PRESSED; event.key.keysym.scancode = key; event.key.keysym.mod = mod;
    SDL_PushEvent(&event);
    event.type = SDL_KEYUP; event.key.state = SDL_RELEASED;
    SDL_PushEvent(&event);
}
static bool run_frame(uint16_t p1, uint16_t p2) {
    (void)p1; (void)p2;
    ++frames;
    const bool slow = is("slow") || is("slow match") || is("unseen");
    pass(slow ? 22000 : 8000);
    if (is("rate") || rrhk_session_on) vsync = false;     /* a rate the screen does not have, or a match on Windows: the kit's own wait paces it */
    if (is("restarts") && frames % 100 == 0) press(SDL_SCANCODE_F1, KMOD_LSHIFT);
    if (is("menus") && frames % 100 == 0) { rrhk.paused = 1; pause = 12; ++halts; }
    if (is("rate") && frames == 420) machine.frame_seconds = 1.0 / 59.8261;       /* a PAL game that goes to 60 Hz: 420, not a multiple of the 300 counted */
    if (clock_us > 21000000) leave();
    return true;
}
static void restarted(void) { if (frames > 1) { ++halts; pass(210000); } }
static size_t audio(int16_t *pcm, size_t capacity) {          /* a frame's sound, at the rate of the moment: the kit's pace follows it */
    const size_t values = SDL_min(capacity, 2 * (size_t)(48000.0 * machine.frame_seconds + 0.5));
    memset(pcm, 0, values * sizeof *pcm);
    return values;
}
static void presented(Uint64 shown) {
    (void)shown;
    if (is("menus") && rrhk.paused && !--pause) rrhk.paused = 0;                  /* a pause of 200 ms, under the quarter of a second */
}
static void played_period(const int16_t *pcm, unsigned count, double at) { (void)pcm; (void)count; (void)at; }

/* A match, of which this check is the other side. « match »: one turn in eleven the frame is not there yet (0), as when the network is late. « late match »: it
 * comes within the turn, 12 ms after it was asked for, as when the other PC is a little slower than this one: the wait is not this PC's work.
 * The kit's loop calls these three in the self-test's copy of rrhk_main.c (hostkit_heavy_selftest.main_with_our_match). */
int made_up_session_frame(RrhkRun *run, uint64_t input_frame) {
    (void)run; (void)input_frame;
    ++turns;
    if (is("late match")) pass(12000);
    if (turns % 11 || !is("match")) return 1;
    pass(12000);
    return 0;
}
void made_up_session_frame_done(RrhkRun *run, Uint64 ticks) { (void)run; (void)ticks; }
bool made_up_session_paused(void) { return false; }
/* « unseen »: a window behind another one, whose presents the desktop slows. The run is then not a test run for the kit, which would count it as seen. */
Uint32 __wrap_SDL_GetWindowFlags(SDL_Window *window) { (void)window; return SDL_WINDOW_SHOWN | (is("unseen") ? 0 : SDL_WINDOW_INPUT_FOCUS); }

int main(int argc, char **argv) {
    if (argc < 3) return 2;
    SDL_SetMainReady();
    what = argv[1]; scale = atoi(argv[2]);
    machine.drawn_scale = drawn_scale; machine.reset = restarted;
    machine.audio_model = RRHK_AUDIO_QUEUE; machine.audio_rate = 48000; machine.audio_channels = 2;
    machine.frame_seconds = 1.0 / (is("rate") ? 49.7459 : 60.0);
    screen_is("direct");
    rrhk_session_on = strstr(what, "match") != NULL;
    const int code = rrhk_main(&machine, "Heavy", 1);
    printf("{\"code\":%d,\"frames\":%u,\"turns\":%u,\"halts\":%u,\"seconds\":%.1f}\n", code, frames, turns, halts, (double)clock_us / 1e6);
    return code;
}
