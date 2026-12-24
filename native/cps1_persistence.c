/* EEPROM saves of the CPS-1.5 (QSound) and CPS-2 boards, see cps1_persistence.h. Original work: MIT.
 * One file per exact set, written atomically (temporary file, flush, replace). A file that does not belong to this set,
 * has another size or fails its checksum is never used and never overwritten: the game starts with a blank EEPROM.
 * The write is made off the frame path: a worker thread writes the last contents once the EEPROM has been stable for about
 * a second (a game changes its cells one after another on a coin or at start), and the last contents are written when
 * play ends. A flush to disk can wait for a busy disk for a long while; the picture and the sound never do. */
#define WIN32_LEAN_AND_MEAN
#include "platform_io.h"
#include <errno.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#ifndef _WIN32
#include <pthread.h>
#include <time.h>
#endif
#include "cps1_machine.h"
#include "cps1_persistence.h"
#include "retro16_state_config.h"
#include "save_read.h"

/* Two flags and a spin lock shared with the worker thread. Visual Studio (the fallback toolchain) compiles C11 atomics
 * only with /experimental:c11atomics, so there they go through the Interlocked functions; every other compiler (the
 * portable clang, GCC) keeps <stdatomic.h>. */
#if defined(_MSC_VER) && !defined(__clang__)
typedef volatile LONG rr_flag;
#define RR_LOCK_INIT 0
#define flag_store(flag, value) ((void)InterlockedExchange((flag), (value) ? 1 : 0))
#define flag_load(flag) (InterlockedCompareExchange((flag), 0, 0) != 0)
#define lock_try(lock) (InterlockedExchange((lock), 1) != 0)
#define lock_clear(lock) ((void)InterlockedExchange((lock), 0))
typedef volatile LONG rr_lock;
#else
#include <stdatomic.h>
typedef atomic_bool rr_flag;
#define RR_LOCK_INIT ATOMIC_FLAG_INIT
#define flag_store(flag, value) atomic_store((flag), (value))
#define flag_load(flag) atomic_load((flag))
#define lock_try(lock) atomic_flag_test_and_set_explicit((lock), memory_order_acquire)
#define lock_clear(lock) atomic_flag_clear_explicit((lock), memory_order_release)
typedef atomic_flag rr_lock;
#endif

enum { HEADER = 96, PAYLOAD_MAX = 128 };
static const uint8_t magic[8] = {'R', 'R', 'C', 'P', 'S', 'E', '0', '1'};
enum { TICK_MS = 50, STABLE_TICKS = 20 };       /* the contents are written after 1 s without a change */
static bool active, held;
static rr_flag blocked, stopping;
static wchar_t save_path[32768];
static rr_lock lock = RR_LOCK_INIT;
static uint8_t snapshot[PAYLOAD_MAX];
static size_t snapshot_size;
static unsigned generation, written;           /* both under the lock; generation 0 is "nothing changed yet" */
static bool worker_started;
static bool effects_allowed = true;     /* hostkit.h side_effects: a silent frame and a guest ask for no file */
#ifdef _WIN32
static HANDLE worker;
#else
static pthread_t worker;
#endif

static void acquire(void) { while (lock_try(&lock)) { } }
static void release(void) { lock_clear(&lock); }
static void pause_ms(unsigned ms)
{
#ifdef _WIN32
    Sleep(ms);
#else
    struct timespec t = {ms / 1000, (long)(ms % 1000) * 1000000L};
    nanosleep(&t, NULL);
#endif
}

static void put32(uint8_t *p, uint32_t v) { for (unsigned n = 0; n < 4; ++n) p[n] = (uint8_t)(v >> (8 * n)); }
static uint32_t get32(const uint8_t *p) { uint32_t v = 0; for (unsigned n = 0; n < 4; ++n) v |= (uint32_t)p[n] << (8 * n); return v; }
static uint64_t hash(const uint8_t *p, size_t n)
{
    uint64_t h = 14695981039346656037ull;
    for (size_t i = 0; i < n; ++i) h = (h ^ p[i]) * 1099511628211ull;
    return h;
}

bool rr_cps1_save_path(wchar_t *path, size_t capacity)
{
    if (!path || capacity < 32768) return false;
    char tail[128];
    wchar_t wide_tail[128];
    snprintf(tail, sizeof tail, RR_SLASH "datas" RR_SLASH "saves" RR_SLASH "CPS1-%.64s.rrsave", RR16_STATE_ROM);
    return rr_executable_directory(path, capacity) && rr_from_utf8(tail, wide_tail, 128) && rr_wide_append(path, capacity, wide_tail) == 0;
}

/* 1 valid, 0 missing, -1 not usable, -2 held by another program (save_read.h: two seconds of tries). */
static int read_saved(uint8_t *data, size_t size)
{
    uint8_t *header;
    size_t length;
    unsigned tries = RR_SAVE_TRIES;
    const RrSaveFound found = rr_save_read(save_path, HEADER + size, &tries, &header, &length);
    if (found != RR_SAVE_READ) return found == RR_SAVE_NONE ? 0 : -2;
    bool valid = length == HEADER + size && !memcmp(header, magic, 8) && get32(header + 8) == 1 &&
                 get32(header + 12) == size && !memcmp(header + 24, RR16_STATE_ROM, 64);
    for (unsigned n = 88; valid && n < HEADER; ++n) valid = header[n] == 0;
    if (valid) {
        memcpy(data, header + HEADER, size);
        const uint64_t checksum = (uint64_t)get32(header + 20) << 32 | get32(header + 16);
        valid = hash(data, size) == checksum;
    }
    free(header);
    return valid ? 1 : -1;
}

static bool write_atomic(const uint8_t *data, size_t size)
{
    uint8_t header[HEADER] = {0};
    memcpy(header, magic, 8);
    put32(header + 8, 1);
    put32(header + 12, (uint32_t)size);
    const uint64_t checksum = hash(data, size);
    put32(header + 16, (uint32_t)checksum);
    put32(header + 20, (uint32_t)(checksum >> 32));
    memcpy(header + 24, RR16_STATE_ROM, 64);
    wchar_t parent[32768], temporary[32768];
    rr_wide_copy(parent, 32768, save_path);
    for (wchar_t *p = parent + 3; *p; ++p)
        if (*p == L'\\' || *p == L'/') {
            const wchar_t separator = *p;
            *p = 0;
            if (!rr_mkdir(parent)) return false;
            *p = separator;
        }
    swprintf(temporary, 32768, L"%ls.%lu.tmp", save_path, rr_process_id());
    FILE *file = rr_fopen(temporary, L"wb");
    if (!file) return false;
    bool okay = fwrite(header, 1, HEADER, file) == HEADER && fwrite(data, 1, size, file) == size;
    if (okay) okay = rr_flush_file(file);
    if (fclose(file)) okay = false;
    if (okay) okay = rr_replace(temporary, save_path);
    if (!okay) rr_remove(temporary);
    return okay;
}

/* Writes the last snapshot when it is newer than the file. Called by the worker only, and by close after the worker ended. */
static bool flush_snapshot(void)
{
    uint8_t data[PAYLOAD_MAX];
    acquire();
    const unsigned wanted = generation;
    const size_t size = snapshot_size;
    memcpy(data, snapshot, sizeof data);
    const bool needed = wanted != written;
    release();
    if (!needed) return true;
    if (!write_atomic(data, size)) { flag_store(&blocked, true); return false; }   /* a failed write stops further tries, play goes on */
    acquire();
    written = wanted;
    release();
    return true;
}

static void work(void)
{
    unsigned seen = 0, still = 0;
    while (!flag_load(&stopping)) {
        pause_ms(TICK_MS);
        acquire();
        const unsigned now = generation, done = written;
        release();
        if (now == done || flag_load(&blocked)) { still = 0; seen = now; continue; }
        if (now != seen) { seen = now; still = 0; continue; }
        if (++still >= STABLE_TICKS) { flush_snapshot(); still = 0; }
    }
}

#ifdef _WIN32
static DWORD WINAPI worker_main(LPVOID unused) { (void)unused; work(); return 0; }
static bool start_worker(void) { worker = CreateThread(NULL, 0, worker_main, NULL, 0, NULL); return worker != NULL; }
static void join_worker(void) { WaitForSingleObject(worker, INFINITE); CloseHandle(worker); }
#else
static void *worker_main(void *unused) { (void)unused; work(); return NULL; }
static bool start_worker(void) { return pthread_create(&worker, NULL, worker_main, NULL) == 0; }
static void join_worker(void) { pthread_join(worker, NULL); }
#endif

bool rr_cps1_save_begin(void)
{
    active = held = false;
    flag_store(&blocked, false);
    flag_store(&stopping, false);
    worker_started = false;
    generation = written = 0;
    const size_t size = cps1_eeprom_size();
    if (!size || size > PAYLOAD_MAX) return true;           /* a board without an EEPROM keeps nothing */
    if (!rr_cps1_save_path(save_path, 32768)) { flag_store(&blocked, true); return false; }
    uint8_t data[PAYLOAD_MAX];
    const int result = read_saved(data, size);
    if (result == 1 && !cps1_eeprom_load(data, size)) flag_store(&blocked, true);
    else if (result < 0) flag_store(&blocked, true);
    held = result == -2;
    active = true;
    snapshot_size = size;
    return !flag_load(&blocked);
}

bool rr_cps1_save_held(void) { return held; }
void rr_cps1_save_side_effects(bool allowed) { effects_allowed = allowed; }

void rr_cps1_save_frame(void)
{
    if (!active) return;
    const bool changed = cps1_eeprom_changed() != 0;        /* the flag is taken on every frame, whatever the frame may do */
    if (!changed || !effects_allowed || flag_load(&blocked)) return;
    acquire();
    memcpy(snapshot, cps1_eeprom_data(), snapshot_size);
    ++generation;
    release();
    if (!worker_started) worker_started = start_worker();
}

/* The previous file is kept whole as `<file>.bak` (temporary file, flush, rename: a failure leaves the old backup and the file as they were). */
static bool backup_previous(void)
{
    FILE *file;
    unsigned tries = RR_SAVE_TRIES;
    const RrSaveFound found = rr_save_open_by(rr_save_open_wide, save_path, &tries, &file);
    if (found != RR_SAVE_READ) return found == RR_SAVE_NONE;    /* no previous file: nothing to keep; a held one is not written over */
    uint8_t old[HEADER + PAYLOAD_MAX + 16];
    const size_t count = fread(old, 1, sizeof old, file);
    const bool whole = fgetc(file) == EOF && !ferror(file) && count > 0;
    fclose(file);
    if (!whole) return false;
    wchar_t backup[32768], temporary[32768];
    rr_wide_copy(backup, 32768, save_path);
    if (rr_wide_append(backup, 32768, L".bak")) return false;
    swprintf(temporary, 32768, L"%ls.%lu.tmp", backup, rr_process_id());
    FILE *out = rr_fopen(temporary, L"wb");
    if (!out) return false;
    bool okay = fwrite(old, 1, count, out) == count;
    if (okay) okay = rr_flush_file(out);
    if (fclose(out)) okay = false;
    if (okay) okay = rr_replace(temporary, backup);
    if (!okay) rr_remove(temporary);
    return okay;
}

/* The host's save, written back once when a match ends cleanly (hostkit.h session_save_commit): the EEPROM as it is in memory, over the
 * file the game reads alone, atomically, the previous file kept as `.bak`. A file that could not be used at the start (damaged, another
 * set) is never written over. */
bool rr_cps1_save_commit(void)
{
    if (!active || flag_load(&blocked)) return false;
    const size_t size = cps1_eeprom_size();
    if (!size || size > PAYLOAD_MAX || !backup_previous()) return false;
    if (!write_atomic(cps1_eeprom_data(), size)) return false;
    fprintf(stderr, "[cps1] the host's save written back: %u bytes, digest %016llx\n", (unsigned)size,
            (unsigned long long)hash(cps1_eeprom_data(), size));
    return true;
}

bool rr_cps1_save_close(void)
{
    if (!active) return true;
    if (flag_load(&blocked)) {
        if (worker_started) { flag_store(&stopping, true); join_worker(); worker_started = false; }
        return false;
    }
    rr_cps1_save_frame();                                  /* a change of the last frame */
    if (worker_started) { flag_store(&stopping, true); join_worker(); worker_started = false; }
    active = false;
    return flush_snapshot() && !flag_load(&blocked);
}
