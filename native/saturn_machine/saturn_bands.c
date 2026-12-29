/* The Saturn's picture made on several threads: its rows only read the machine (12-picture-bands.patch), so the host shares them between
 * the calling thread and a few helpers that sleep in between. The picture is the same to the bit, whatever the number of threads.
 * RR_SATURN_BANDS=1 in the environment keeps the plain path, every row in order on one thread: the reference of the checks. */
#ifndef SDL_MAIN_HANDLED
#define SDL_MAIN_HANDLED
#endif
#include <SDL.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include "saturnllr/machine.h"
#include "saturn_host.h"

enum { MAX_HELPERS = 7, BANDS_PER_THREAD = 2 };

static SDL_sem *work, *done;
static SDL_atomic_t next_band;
static void (*band_job)(void *user, unsigned index);
static void *band_user;
static unsigned band_total, helpers;

static void take_bands(void) {
    for (unsigned index; (index = (unsigned)SDL_AtomicAdd(&next_band, 1)) < band_total;)
        band_job(band_user, index);
}

static int SDLCALL helper(void *unused) {
    (void)unused;
    SDL_SetThreadPriority(SDL_THREAD_PRIORITY_HIGH);
    while (SDL_SemWait(work) == 0) {
        take_bands();
        SDL_SemPost(done);
    }
    return 0;
}

static void run_bands(void (*band)(void *user, unsigned index), void *user, unsigned count) {
    band_job = band;
    band_user = user;
    band_total = count;
    SDL_AtomicSet(&next_band, 0);
    for (unsigned i = 0; i < helpers; ++i)
        SDL_SemPost(work);
    take_bands();
    for (unsigned i = 0; i < helpers; ++i)
        SDL_SemWait(done);
}

void rr_saturn_bands_start(void) {
    const char *asked = getenv("RR_SATURN_BANDS");
    /* Half the PC's logical processors at most: the rest is the player's. */
    int threads = asked ? atoi(asked) : SDL_min(SDL_GetCPUCount() / 2, 8);
    threads = SDL_min(threads, MAX_HELPERS + 1);
    if (helpers || threads < 2 || !(work = SDL_CreateSemaphore(0)) || !(done = SDL_CreateSemaphore(0)))
        return;
    for (int i = 1; i < threads; ++i) {
        SDL_Thread *thread = SDL_CreateThread(helper, "picture", NULL);
        if (!thread)
            break;
        SDL_DetachThread(thread);
        ++helpers;
    }
    if (helpers)
        saturn_vdp2_set_band_runner(run_bands, (helpers + 1) * BANDS_PER_THREAD);
}

/* The finer picture's sprites are drawn again behind the machine, each thread its own band of rows, while the machine goes on; the picture waits
 * for them. RR_SATURN_FINE_THREADS=0 draws them on the machine's thread: the reference of the checks, the same picture to the bit. */
enum { MAX_FINE = 6 };
static SDL_sem *fine_work[MAX_FINE], *fine_room;
static unsigned fine_threads;

static int SDLCALL fine_worker(void *number) {
    const unsigned band = (unsigned)(uintptr_t)number;
    while (SDL_SemWait(fine_work[band]) == 0)
        while (saturn_fine_picture_work(band))
            if (!SDL_SemValue(fine_room))       /* nobody may be waiting: one is enough, they would add up */
                SDL_SemPost(fine_room);
    return 0;
}

/* A thread that has a call waiting gets no second one. It may be taking that call at this very moment, and look at its work before what was just
 * added can be seen: a wait for the threads therefore calls again, at each turn (fine_wait in vdp1_fine.inc). */
static void fine_wake(void) {
    for (unsigned i = 0; i < fine_threads; ++i)
        if (!SDL_SemValue(fine_work[i]))
            SDL_SemPost(fine_work[i]);
}

/* A millisecond at most: a thread may have finished between the look at its work and this wait. */
static void fine_pause(void) { SDL_SemWaitTimeout(fine_room, 1); }

void rr_saturn_fine_threads(void) {
    static bool started;
    if (started)
        return;
    started = true;
    const char *asked = getenv("RR_SATURN_FINE_THREADS");
    const int wanted = asked ? atoi(asked) : SDL_min(SDL_GetCPUCount() / 4, MAX_FINE);
    if (wanted < 1 || wanted > MAX_FINE || !(fine_room = SDL_CreateSemaphore(0)))
        return;
    for (int i = 0; i < wanted; ++i)
        if (!(fine_work[i] = SDL_CreateSemaphore(0)))
            return;
    /* The bands are shared out by their number: all the threads or none. */
    SDL_Thread *threads[MAX_FINE];
    for (int i = 0; i < wanted; ++i) {
        threads[i] = SDL_CreateThread(fine_worker, "sprites", (void *)(uintptr_t)i);
        if (!threads[i])
            return;
        SDL_DetachThread(threads[i]);
    }
    fine_threads = (unsigned)wanted;
    saturn_fine_picture_workers(fine_threads, fine_wake, fine_pause);
}
