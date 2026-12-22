/* A screen, a sound device and a clock to run a windowed game against without any of them (tools/atarist_display_rate_check.py).
 * Linked into a check's own build of a player, never into a game, with the linker's --wrap: the kit's calls to SDL arrive here.
 *
 * The clock is made up: it moves by what the kit sleeps, by the waits for the screen, by WORK_US of work a frame and by a
 * microsecond each time it is read. So a run gives the same figures on any PC, however busy, and takes a fraction of the time it
 * plays. The screen: a present waits for the next refresh of RR_SCREEN_MILLIHERTZ while the kit has vsync on, and returns at once
 * while it is off. The sound device: a queue emptied in blocks of 512 at exactly the rate the game opened. Nothing is seen or heard.
 *
 * RR_SCREEN_LOG receives a line per event, times in microseconds of that clock:
 *   Q time waiting samples onset    a block queued: what waited before it, its length, where a tone starts in it (-1: nowhere)
 *   W time                          the centre of the picture turns white, at the present that shows it
 *   V time on                       vsync as the renderer was created, then each time the kit changed it
 */
#include <SDL.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>

#define FREQUENCY 10000000u      /* the clock's ticks a second */
#define WORK_US 3000u            /* what a guest frame costs here */
#define PERIOD 512u
#define EDGE 1500                /* between two samples: only a square wave does it, not the slow fall of a level */
#define SILENCE 4410u            /* samples without an edge before the next one starts a tone */

static FILE *output;
static SDL_SpinLock clock_lock;
static Uint64 ticks = FREQUENCY, origin, refresh, next_period;      /* one second in: 0 means « never » to the kit */
static unsigned rate = 44100, waiting, quiet = SILENCE;
static bool known, vsync, playing, white;
static int last_sample;

static Uint64 pass(Uint64 more) {
    Uint64 t;
    SDL_AtomicLock(&clock_lock);
    t = ticks += more;
    SDL_AtomicUnlock(&clock_lock);
    return t;
}
static Uint64 now(void) { return pass(0); }
static unsigned long long at(Uint64 t) { return (unsigned long long)((t - origin) / (FREQUENCY / 1000000u)); }

Uint64 __wrap_SDL_GetPerformanceFrequency(void) { return FREQUENCY; }
Uint64 __wrap_SDL_GetPerformanceCounter(void) { return pass(FREQUENCY / 1000000u); }
Uint64 __wrap_SDL_GetTicks64(void) { return pass(FREQUENCY / 1000000u) / (FREQUENCY / 1000u); }
Uint32 __wrap_SDL_GetTicks(void) { return (Uint32)__wrap_SDL_GetTicks64(); }
void __wrap_SDL_Delay(Uint32 ms) { pass((Uint64)ms * (FREQUENCY / 1000u)); }

static void start(void) {
    const char *path = getenv("RR_SCREEN_LOG"), *millihertz = getenv("RR_SCREEN_MILLIHERTZ");
    if (output) return;
    output = path ? fopen(path, "w") : NULL;
    if (!output || !millihertz || atoi(millihertz) <= 0) { fprintf(stderr, "RR_SCREEN_LOG and RR_SCREEN_MILLIHERTZ are needed\n"); exit(9); }
    origin = now();
    refresh = (Uint64)FREQUENCY * 1000u / (Uint64)atoi(millihertz);
}

static void drain(void) {
    const Uint64 t = now(), period = (Uint64)FREQUENCY * PERIOD / rate;
    while (playing && t >= next_period) { waiting -= waiting < PERIOD ? waiting : PERIOD; next_period += period; }
}

SDL_AudioDeviceID __real_SDL_OpenAudioDevice(const char *name, int capture, const SDL_AudioSpec *want, SDL_AudioSpec *have, int changes);
SDL_AudioDeviceID __wrap_SDL_OpenAudioDevice(const char *name, int capture, const SDL_AudioSpec *want, SDL_AudioSpec *have, int changes) {
    const SDL_AudioDeviceID id = __real_SDL_OpenAudioDevice(name, capture, want, have, changes);
    start();
    if (id && have) rate = (unsigned)have->freq;
    return id;
}

void __wrap_SDL_PauseAudioDevice(SDL_AudioDeviceID id, int pause) {
    (void)id;
    drain();
    if (!pause && !playing) next_period = now();
    playing = !pause;
}

void __wrap_SDL_ClearQueuedAudio(SDL_AudioDeviceID id) { (void)id; drain(); waiting = 0; }
Uint32 __wrap_SDL_GetQueuedAudioSize(SDL_AudioDeviceID id) { (void)id; drain(); return waiting * 4u; }

int __wrap_SDL_QueueAudio(SDL_AudioDeviceID id, const void *data, Uint32 bytes) {
    const Sint16 *pcm = data;
    const unsigned samples = bytes / 4u;
    int onset = -1;
    (void)id;
    start();
    for (unsigned i = 0; i < samples; ++i) {
        if (abs(pcm[2 * i] - last_sample) > EDGE) { if (quiet >= SILENCE && onset < 0) onset = (int)i; quiet = 0; }
        else ++quiet;
        last_sample = pcm[2 * i];
    }
    pass(WORK_US * (FREQUENCY / 1000000u));
    drain();
    fprintf(output, "Q %llu %u %u %d\n", at(now()), waiting, samples, onset);
    waiting += samples;
    return 0;
}

/* The vsync the renderer was created with; SDL's own (its software renderer sleeps) is turned off for good, the wait below is the only one. */
int __real_SDL_RenderSetVSync(SDL_Renderer *renderer, int on);
static void renderer_vsync(SDL_Renderer *renderer) {
    SDL_RendererInfo info;
    start();
    if (known) return;
    known = true;
    vsync = SDL_GetRendererInfo(renderer, &info) == 0 && (info.flags & SDL_RENDERER_PRESENTVSYNC) != 0;
    fprintf(output, "V %llu %d\n", at(now()), vsync);
    __real_SDL_RenderSetVSync(renderer, 0);
}

int __wrap_SDL_RenderSetVSync(SDL_Renderer *renderer, int on) {
    renderer_vsync(renderer);
    if (vsync != (on != 0)) fprintf(output, "V %llu %d\n", at(now()), on != 0);
    vsync = on != 0;
    return 0;
}

void __real_SDL_RenderPresent(SDL_Renderer *renderer);
void __wrap_SDL_RenderPresent(SDL_Renderer *renderer) {
    int w = 0, h = 0;
    Uint32 pixel = 0;
    bool lit;
    renderer_vsync(renderer);
    SDL_GetRendererOutputSize(renderer, &w, &h);
    const SDL_Rect centre = {w / 2, h / 2, 1, 1};
    lit = SDL_RenderReadPixels(renderer, &centre, SDL_PIXELFORMAT_ARGB8888, &pixel, 4) == 0 && (pixel & 0xffu) > 128u;
    __real_SDL_RenderPresent(renderer);
    if (vsync) {
        const Uint64 t = now();
        pass(refresh - (t - origin) % refresh);
    }
    if (lit && !white) fprintf(output, "W %llu\n", at(now()));
    white = lit;
    fflush(output);
}
