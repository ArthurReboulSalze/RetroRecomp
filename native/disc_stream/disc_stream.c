/* The sectors of a disc held in a CHD, decoded by several threads and written in order on the output (Retro-Recomp's own code, MIT;
 * libchdr is BSD-3-Clause). Nothing of it goes into a game: the converter reads it to compute a disc's digest
 * (retrorecomp/disc_digests.py), which one reader answering one hunk at a time made ten seconds long (native/chd_sectors).
 *
 *     disc_stream <file.chd> <threads>
 *
 * It reads on its input, all little-endian 32-bit: the number of runs, then for each its first CD frame in the CHD, its frames and 1
 * for CD audio (kept big-endian in a CHD, little-endian on a disc). It writes the 2,352 bytes of every frame of every run, in order,
 * and ends with status 0. Any failure (a file that does not open, a hunk whose CRC is wrong, a run past the end) ends it with
 * status 1 and the reason on the error output: what was written before is then worth nothing. Each thread opens the file for itself. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <libchdr/chd.h>

#ifdef _WIN32
#include <windows.h>
#include <fcntl.h>
#include <io.h>
typedef CRITICAL_SECTION Lock;
typedef CONDITION_VARIABLE Signal;
typedef HANDLE Thread;
#define THREAD_RESULT DWORD WINAPI
static void lock_make(Lock *l) { InitializeCriticalSection(l); }
static void lock(Lock *l) { EnterCriticalSection(l); }
static void unlock(Lock *l) { LeaveCriticalSection(l); }
static void signal_make(Signal *s) { InitializeConditionVariable(s); }
static void wait_for(Signal *s, Lock *l) { SleepConditionVariableCS(s, l, INFINITE); }
static void wake(Signal *s) { WakeAllConditionVariable(s); }
static int start(Thread *t, LPTHREAD_START_ROUTINE run, void *of) { return (*t = CreateThread(NULL, 0, run, of, 0, NULL)) != NULL; }
#else
#include <pthread.h>
typedef pthread_mutex_t Lock;
typedef pthread_cond_t Signal;
typedef pthread_t Thread;
#define THREAD_RESULT void *
static void lock_make(Lock *l) { pthread_mutex_init(l, NULL); }
static void lock(Lock *l) { pthread_mutex_lock(l); }
static void unlock(Lock *l) { pthread_mutex_unlock(l); }
static void signal_make(Signal *s) { pthread_cond_init(s, NULL); }
static void wait_for(Signal *s, Lock *l) { pthread_cond_wait(s, l); }
static void wake(Signal *s) { pthread_cond_broadcast(s); }
static int start(Thread *t, void *(*run)(void *), void *of) { return pthread_create(t, NULL, run, of) == 0; }
#endif

enum { FRAME = 2448, SECTOR = 2352, PART = 256, MOST_THREADS = 32, MOST_RUNS = 4096 };

typedef struct { uint32_t frame, count, audio; } Run;
typedef struct { uint8_t *data; uint32_t bytes; int64_t part; } Slot;      /* part: the one it holds, -1 while free */

static const char *path;
static Run *parts;
static int64_t part_count, next_part, written;
static Slot slot[2 * MOST_THREADS];
static int slots, failed;
static char reason[160];
static Lock guard;
static Signal changed;

static void fail(const char *why)
{
    lock(&guard);
    if (!failed) { failed = 1; snprintf(reason, sizeof reason, "%s", why); }
    wake(&changed);
    unlock(&guard);
}

static int decode(chd_file *chd, uint8_t *hunk, int64_t *held, const chd_header *header, const Run *run, uint8_t *out)
{
    const uint32_t frames = header->hunkbytes / FRAME;
    for (uint32_t i = 0; i < run->count; ++i, out += SECTOR) {
        const uint64_t frame = (uint64_t)run->frame + i, number = frame / frames;
        if (number >= header->totalhunks) { fail("a run past the end of the CHD"); return 0; }
        if (*held != (int64_t)number) {
            const chd_error error = chd_read(chd, (uint32_t)number, hunk);
            if (error != CHDERR_NONE) { fail(chd_error_string(error)); return 0; }
            *held = (int64_t)number;
        }
        const uint8_t *in = hunk + frame % frames * FRAME;
        if (!run->audio) memcpy(out, in, SECTOR);
        else for (int at = 0; at < SECTOR; at += 2) { out[at] = in[at + 1]; out[at + 1] = in[at]; }
    }
    return 1;
}

static THREAD_RESULT work(void *unused)
{
    (void)unused;
    chd_file *chd = NULL;
    const chd_error error = chd_open(path, CHD_OPEN_READ, NULL, &chd);
    if (error != CHDERR_NONE) { fail(chd_error_string(error)); return 0; }
    const chd_header *header = chd_get_header(chd);
    uint8_t *hunk = malloc(header->hunkbytes ? header->hunkbytes : 1);
    int64_t held = -1;
    if (!hunk || header->hunkbytes < FRAME || header->hunkbytes % FRAME) fail("not a CHD of CD frames");
    for (;;) {
        lock(&guard);
        const int64_t part = next_part;
        if (failed || part >= part_count) { unlock(&guard); break; }
        ++next_part;
        Slot *mine = &slot[part % slots];
        while (!failed && (mine->part >= 0 || part - written >= slots)) wait_for(&changed, &guard);
        const int stop = failed;
        unlock(&guard);
        if (stop || !decode(chd, hunk, &held, header, &parts[part], mine->data)) break;
        lock(&guard);
        mine->bytes = parts[part].count * SECTOR; mine->part = part;
        wake(&changed);
        unlock(&guard);
    }
    free(hunk);
    chd_close(chd);
    return 0;
}

static int number(uint32_t *out)
{
    uint8_t b[4];
    if (fread(b, 1, 4, stdin) != 4) return 0;
    *out = (uint32_t)b[0] | (uint32_t)b[1] << 8 | (uint32_t)b[2] << 16 | (uint32_t)b[3] << 24;
    return 1;
}

int main(int argc, char **argv)
{
    if (argc != 3) { fprintf(stderr, "usage: disc_stream <file.chd> <threads>\n"); return 2; }
#ifdef _WIN32
    _setmode(_fileno(stdin), _O_BINARY);
    _setmode(_fileno(stdout), _O_BINARY);
#endif
    path = argv[1];
    int threads = atoi(argv[2]);
    threads = threads < 1 ? 1 : threads > MOST_THREADS ? MOST_THREADS : threads;
    uint32_t runs;
    if (!number(&runs) || runs > MOST_RUNS) { fprintf(stderr, "no runs asked\n"); return 1; }
    for (uint32_t i = 0; i < runs; ++i) {
        Run run;
        if (!number(&run.frame) || !number(&run.count) || !number(&run.audio)) { fprintf(stderr, "a run is missing\n"); return 1; }
        while (run.count) {
            /* a part ends where a hunk ends, so that two threads never decode the same one (eight frames a hunk, as chdman makes them) */
            uint32_t count = PART - run.frame % 8;
            if (count > run.count) count = run.count;
            if (part_count % 4096 == 0) {
                Run *more = realloc(parts, (size_t)(part_count + 4096) * sizeof *parts);
                if (!more) { fprintf(stderr, "out of memory\n"); return 1; }
                parts = more;
            }
            parts[part_count++] = (Run){run.frame, count, run.audio};
            run.frame += count; run.count -= count;
        }
    }
    slots = 2 * threads;
    for (int i = 0; i < slots; ++i) {
        slot[i].part = -1;
        if (!(slot[i].data = malloc(PART * SECTOR))) { fprintf(stderr, "out of memory\n"); return 1; }
    }
    lock_make(&guard);
    signal_make(&changed);
    Thread thread[MOST_THREADS];
    int running = 0;
    for (int i = 0; i < threads; ++i) running += start(&thread[i], work, NULL);
    if (!running && part_count) { fprintf(stderr, "no thread\n"); return 1; }
    for (int64_t part = 0; part < part_count; ++part) {
        Slot *next = &slot[part % slots];
        lock(&guard);
        while (!failed && next->part != part) wait_for(&changed, &guard);
        const int stop = failed;
        unlock(&guard);
        if (stop || fwrite(next->data, 1, next->bytes, stdout) != next->bytes) {
            fprintf(stderr, "%s\n", reason[0] ? reason : "the output closed");
            return 1;           /* the other threads end with the process */
        }
        lock(&guard);
        next->part = -1; written = part + 1;
        wake(&changed);
        unlock(&guard);
    }
    return fflush(stdout) ? 1 : 0;
}
