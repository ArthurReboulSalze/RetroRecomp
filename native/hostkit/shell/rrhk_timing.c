/* Explicit diagnostic only. Accumulate in memory; write once after the user
 * closes the game. No per-frame logging or default sidecar file. */
#ifndef SDL_MAIN_HANDLED
#define SDL_MAIN_HANDLED
#endif
#include <SDL.h>
#include <locale.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#if defined(_M_X64) || defined(__x86_64__)
#include <intrin.h>
#define RRHK_THREAD_CYCLES 1
#endif
#else
#include <time.h>
#endif
#include "hostkit/hostkit_internal.h"

/* The CPU time of the calling thread: what it worked, without its waits (a driver, a lock, the pacing's sleep). Seconds, except
 * on Windows x64. There GetThreadTimes moves by whole scheduler ticks (about 15.6 ms), longer than a frame, so the thread's
 * cycles are read; they are counted with the processor's time stamp counter, whose rate the report measures over its own run
 * (timing_thread_seconds). A spin wait is work for both. */
double rrhk_thread_cpu(void) {
#ifdef RRHK_THREAD_CYCLES
    ULONG64 cycles = 0;
    return QueryThreadCycleTime(GetCurrentThread(), &cycles) ? (double)cycles : 0;
#elif defined(_WIN32)
    FILETIME created, ended, kernel, user;
    if (!GetThreadTimes(GetCurrentThread(), &created, &ended, &kernel, &user)) return 0;
    return (((uint64_t)kernel.dwHighDateTime << 32 | kernel.dwLowDateTime) + ((uint64_t)user.dwHighDateTime << 32 | user.dwLowDateTime)) / 1e7;
#else
    struct timespec t;
    return clock_gettime(CLOCK_THREAD_CPUTIME_ID, &t) == 0 ? t.tv_sec + t.tv_nsec / 1000000000.0 : 0;
#endif
}

void rrhk_timing_open(RrhkTiming *timing, bool list) {
    free(timing->work_ms);
    memset(timing, 0, sizeof *timing);
    timing->work_ms = (float *)malloc(RRHK_TIMING_KEPT * sizeof *timing->work_ms);      /* without it: no percentiles, the rest as before */
    timing->list = list;
#ifdef RRHK_THREAD_CYCLES
    timing->clock_started = __rdtsc();
    timing->counter_started = SDL_GetPerformanceCounter();
#endif
}

static double timing_thread_seconds(const RrhkTiming *timing, Uint64 frequency) {
#ifdef RRHK_THREAD_CYCLES
    const double cycles = (double)(__rdtsc() - timing->clock_started);
    const double seconds = (double)(SDL_GetPerformanceCounter() - timing->counter_started) / (double)frequency;
    return cycles > 0 ? timing->thread_cpu * seconds / cycles : 0;
#else
    (void)frequency;
    return timing->thread_cpu;
#endif
}

void rrhk_timing_frame(RrhkRun *r) {
    RrhkTiming *timing = &r->timing;
    ++timing->frames;
    timing->thread_cpu += r->cpu_worked - r->cpu_started;      /* the pacing after the picture spins: not work */
    double work = 0;
    for (unsigned n = 0; n < 6; ++n) {
        const double seconds = (double)(r->ticks[n + 1] - r->ticks[n]) / r->frequency;
        timing->total[n] += seconds;
        if (seconds > timing->maximum[n]) timing->maximum[n] = seconds;
        if (n >= 1 && n <= 3) work += seconds;
    }
    if (work > r->machine->frame_seconds) ++timing->over;
    if (timing->work_ms && timing->kept < RRHK_TIMING_KEPT) timing->work_ms[timing->kept++] = (float)(work * 1000);
}

static int compare_ms(const void *a, const void *b) {
    const float x = *(const float *)a, y = *(const float *)b;
    return (x > y) - (x < y);
}

/* "work_ms": the whole frame's work, its spread: a game whose median is low and whose 99th percentile is not is not smooth. */
static void timing_work(FILE *file, const RrhkTiming *timing) {
    float *sorted = timing->kept ? (float *)malloc(timing->kept * sizeof *sorted) : NULL;
    if (!sorted) return;
    memcpy(sorted, timing->work_ms, timing->kept * sizeof *sorted);
    qsort(sorted, timing->kept, sizeof *sorted, compare_ms);
    const size_t last = timing->kept - 1;
    fprintf(file, ",\"work_ms\":{\"frames\":%llu,\"median\":%.4f,\"p95\":%.4f,\"p99\":%.4f,\"max\":%.4f,\"over_the_frame\":%llu}",
            (unsigned long long)timing->kept, sorted[last / 2], sorted[last * 95 / 100], sorted[last * 99 / 100], sorted[last],
            (unsigned long long)timing->over);
    free(sorted);
    if (!timing->list) return;
    fprintf(file, ",\"work_frames_ms\":[");
    for (size_t i = 0; i < timing->kept; ++i) fprintf(file, "%s%.4f", i ? "," : "", timing->work_ms[i]);
    fprintf(file, "]");
}

void rrhk_numeric_begin(RrhkNumeric *saved) {
    const char *now = setlocale(LC_NUMERIC, NULL);
    saved->changed = 0;
    saved->name[0] = 0;
    if (!now || strcmp(now, "C") == 0 || strlen(now) >= sizeof saved->name) return;
    memcpy(saved->name, now, strlen(now) + 1);
    if (setlocale(LC_NUMERIC, "C")) saved->changed = 1;
}

void rrhk_numeric_end(const RrhkNumeric *saved) {
    if (saved->changed) setlocale(LC_NUMERIC, saved->name);
}

static void timing_write(const RrhkMachine *machine, FILE *file, const RrhkTiming *timing, SDL_Renderer *renderer,
                         Uint64 frequency);

void rrhk_timing_write(const RrhkMachine *machine, const char *path, const RrhkTiming *timing,
                       SDL_Renderer *renderer, Uint64 frequency) {
    if (!path || !*path) return;
    FILE *file = fopen(path, "w"); if (!file) return;
    RrhkNumeric numeric;
    rrhk_numeric_begin(&numeric);          /* the machine's own part (timing_report) is written inside, in the C locale too */
    timing_write(machine, file, timing, renderer, frequency);
    rrhk_numeric_end(&numeric);
    fclose(file);
}

static void timing_write(const RrhkMachine *machine, FILE *file, const RrhkTiming *timing, SDL_Renderer *renderer,
                         Uint64 frequency) {
    SDL_RendererInfo info = {0}; SDL_GetRendererInfo(renderer, &info);
    const char *names[] = {"events_and_audio_room", "engine_and_delivery", "audio_queue", "drawing", "present", "pacing"};
    /* "vsync": the renderer as the game closed, so false when it was left from a menu; "sync" below says whether play was locked */
    fprintf(file, "{\"frames\":%llu,\"guest_seconds\":%.9f,\"main_thread_cpu_seconds\":%.9f,\"renderer\":\"%s\",\"vsync\":%s,\"sections\":{",
        (unsigned long long)timing->frames, timing->frames * machine->frame_seconds, timing_thread_seconds(timing, frequency),
        info.name ? info.name : "unknown", info.flags & SDL_RENDERER_PRESENTVSYNC ? "true" : "false");
    for (unsigned n = 0; n < 6; ++n) fprintf(file, "%s\"%s\":{\"seconds\":%.9f,\"max_ms\":%.6f}",
        n ? "," : "", names[n], timing->total[n], timing->maximum[n] * 1000);
    fprintf(file, "}");
    /* The graphics options in force (D14): a timing taken at another internal resolution says so. */
    if (machine->gfx_option_count > 0) {
        fprintf(file, ",\"gfx\":{");
        for (int i = 0; i < machine->gfx_option_count && i < RRHK_MAX_GFX_OPTIONS; ++i)
            fprintf(file, "%s\"%ls\":%d", i ? "," : "", machine->gfx_options[i].ini_key, rrhk.gfx[i]);
        fprintf(file, "}");
    }
    /* 1.7.7 (D30): Sync to display: the mode, the measured refresh, the decision and the cadence of the locked frames (how many
     * refreshes each was held: evenness of the picture, never a latency) */
    fprintf(file, ",\"sync\":{\"mode\":%d,\"active\":%s,\"refresh_hz\":%.6f,\"machine_hz\":%.6f,\"locked\":%s,\"held\":[%llu,%llu,%llu,%llu],\"late\":%llu}",
        rrhk_sync.mode, rrhk_sync.active ? "true" : "false", rrhk_sync.refresh_hz, rrhk_sync.machine_hz, rrhk_sync.lock ? "true" : "false",
        (unsigned long long)rrhk_sync.held[0], (unsigned long long)rrhk_sync.held[1], (unsigned long long)rrhk_sync.held[2],
        (unsigned long long)rrhk_sync.held[3], (unsigned long long)rrhk_sync.late);
    if (machine->timing_report) machine->timing_report(file, frequency);
    timing_work(file, timing);
    fprintf(file, "}\n");
}
