/* The Saturn's picture made on several threads: its rows only read the machine (12-picture-bands.patch), so the host shares them between
 * the calling thread and a few helpers that sleep in between. The picture is the same to the bit, whatever the number of threads.
 * RR_SATURN_BANDS=1 in the environment keeps the plain path, every row in order on one thread: the reference of the checks. */
#ifndef SDL_MAIN_HANDLED
#define SDL_MAIN_HANDLED
#endif
#include <SDL.h>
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
    int threads = asked ? atoi(asked) : SDL_min(SDL_GetCPUCount() / 2, 6);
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
