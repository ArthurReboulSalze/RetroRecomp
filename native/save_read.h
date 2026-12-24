/* A save file at the start of a game: there is none, here it is, or it is there and cannot be read. Machine-neutral, MIT, Retro-Recomp.
 *
 * A backup, a synchronisation, an antivirus or a second copy of the game can hold a file without sharing it. Taken for « no save », such
 * a file is replaced by the game's next one: the player loses what they had. The three answers are told apart here, for the machines that
 * keep what a game wrote on its disks and for the cartridges, the consoles' memories and the arcade boards (cart_save.c, neogeo_persistence.c, cps1_persistence.c):
 *   - a file that cannot be read is tried again for two seconds, shared by all the files of a start: most programs let it go by then;
 *   - still held, it is left alone for the whole run: the game plays, nothing is written over it, whatever becomes of it since;
 *   - the player is told, at the start and again at each save that is not kept (`refused` counts them).
 *
 * Header-only, C and C++, no system header: a machine whose own names cannot meet windows.h gives the function that opens its path.
 * After platform_io.h it also offers the two calls by a wide path; rr_save_take then needs save_set_aside.c. */
#ifndef RR_SAVE_READ_H
#define RR_SAVE_READ_H
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <wchar.h>
#ifdef _WIN32
#ifdef __cplusplus
extern "C"
#endif
__declspec(dllimport) void __stdcall Sleep(unsigned long);     /* as windows.h declares it */
#else
#include <sys/select.h>
#endif

#define RR_SAVE_TRIES 20u                        /* a tenth of a second apart; shared by all the files of one start, or of one match's end */

typedef enum {
    RR_SAVE_NONE,                                /* no file: the game never saved */
    RR_SAVE_READ,                                /* here it is */
    RR_SAVE_HELD                                 /* there, and it cannot be read: nothing may be written over it */
} RrSaveFound;

typedef struct {
    bool held;                                   /* this run may not write the file */
    unsigned refused;                            /* the times the player is to be told: the file held at the start, then each save not kept */
} RrSaveHold;

typedef FILE *(*RrSaveOpen)(const void *path);   /* opens the path for reading; NULL with errno set as fopen sets it */

static inline void rr_save_wait(void)
{
#ifdef _WIN32
    Sleep(100);
#else
    struct timeval tenth = {0, 100000};
    select(0, NULL, NULL, NULL, &tenth);
#endif
}

/* After a try that failed: whether another is left, once waited for. The last one of `*tries` is never spent, so that each file has at least
 * one, and the files read with the same count wait two seconds together, however many are held. */
static inline bool rr_save_again(unsigned *tries)
{
    if (*tries <= 1) return false;
    --*tries;
    rr_save_wait();
    return true;
}

/* The file open for reading in `*file` (RR_SAVE_READ: the caller closes it). */
static inline RrSaveFound rr_save_open_by(RrSaveOpen open_path, const void *path, unsigned *tries, FILE **file)
{
    do {
        errno = 0;
        if ((*file = open_path(path)) != NULL) return RR_SAVE_READ;
        if (errno == ENOENT) return RR_SAVE_NONE;
    } while (rr_save_again(tries));
    return RR_SAVE_HELD;
}

/* The bytes of the file. RR_SAVE_READ: `*size` is the file's own size and `*data` (the caller frees it) its bytes, the first `limit` of
 * them when it is larger. The two others leave `*data` NULL. */
static inline RrSaveFound rr_save_read_by(RrSaveOpen open_path, const void *path, size_t limit, unsigned *tries, uint8_t **data, size_t *size)
{
    *data = NULL;
    *size = 0;
    do {
        FILE *f = NULL;
        unsigned once = 1;
        const RrSaveFound found = rr_save_open_by(open_path, path, &once, &f);
        if (found == RR_SAVE_NONE) return found;
        if (found == RR_SAVE_HELD) continue;
        const long end = fseek(f, 0, SEEK_END) ? -1 : ftell(f);
        const size_t want = end < 0 ? 0 : (size_t)end < limit ? (size_t)end : limit;
        uint8_t *bytes = end < 0 || fseek(f, 0, SEEK_SET) ? NULL : (uint8_t *)malloc(want + 1);
        bool whole = bytes && fread(bytes, 1, want, f) == want && !ferror(f);
        whole = fclose(f) == 0 && whole;
        if (whole) {
            *data = bytes;
            *size = (size_t)end;
            return RR_SAVE_READ;
        }
        free(bytes);
    } while (rr_save_again(tries));
    return RR_SAVE_HELD;
}

#ifdef RR_PLATFORM_IO_H
#include "save_set_aside.h"

static inline FILE *rr_save_open_wide(const void *path) { return rr_fopen((const wchar_t *)path, L"rb"); }
static inline RrSaveFound rr_save_read(const wchar_t *path, size_t limit, unsigned *tries, uint8_t **data, size_t *size)
{
    return rr_save_read_by(rr_save_open_wide, path, limit, tries, data, size);
}

/* `staged`, a file written whole beside it, put in the place of `path`. A program that reads the old one can refuse that for a moment. */
static inline bool rr_save_replace(const wchar_t *staged, const wchar_t *path, unsigned *tries)
{
    do {
        if (rr_replace(staged, path)) return true;
    } while (rr_save_again(tries));
    return false;
}

/* The same when a match ends: the file that was there becomes "<path>.bak", one step back. Its copy is made first and takes that name only
 * once the new save is in place. False: `path` and its .bak are as they were, `staged` is still the caller's. */
static inline bool rr_save_replace_kept(const wchar_t *staged, const wchar_t *path, unsigned *tries)
{
    FILE *in, *out = NULL;
    const RrSaveFound found = rr_save_open_by(rr_save_open_wide, path, tries, &in);
    if (found == RR_SAVE_NONE) return rr_save_replace(staged, path, tries);
    if (found == RR_SAVE_HELD) return false;
    const size_t room = wcslen(path) + 32;
    wchar_t *backup = (wchar_t *)malloc(2 * room * sizeof *backup), *copy = backup ? backup + room : NULL;
    if (backup) {
        swprintf(backup, room, L"%ls.bak", path);
        swprintf(copy, room, L"%ls.bak.%lu.tmp", path, (unsigned long)rr_process_id());
        out = rr_fopen(copy, L"wb");
    }
    bool ok = out != NULL;
    uint8_t chunk[4096];
    while (ok) {
        const size_t got = fread(chunk, 1, sizeof chunk, in);
        ok = fwrite(chunk, 1, got, out) == got && !ferror(in);
        if (got < sizeof chunk) break;
    }
    ok = ok && rr_flush_file(out);
    if (out && fclose(out)) ok = false;
    fclose(in);
    ok = ok && rr_save_replace(staged, path, tries);
    if (!ok && out) rr_remove(copy);
    if (ok && !rr_save_replace(copy, backup, tries))
        fprintf(stderr, "The save before this match could not take its .bak name: it is kept beside it, under a temporary one.\n");
    free(backup);
    return ok;
}

/* The one save file of a game, given to its machine: `restore` answers 0 for bytes it took. A file that it refuses is set aside
 * (save_set_aside.h), and held like one that cannot be read when that fails: the next save would replace it. */
static inline RrSaveFound rr_save_take(RrSaveHold *hold, const wchar_t *path, size_t limit, int (*restore)(const uint8_t *data, size_t size))
{
    uint8_t *data;
    size_t size;
    unsigned tries = RR_SAVE_TRIES;
    RrSaveFound found = rr_save_read(path, limit, &tries, &data, &size);
    hold->held = false;
    if (found == RR_SAVE_READ && (size > limit || restore(data, size))) {
        found = rr_save_set_aside(path) ? RR_SAVE_NONE : RR_SAVE_HELD;
        if (found == RR_SAVE_NONE) fprintf(stderr, "The save file is not valid: kept aside, the game starts from its disks.\n");
    }
    free(data);
    if (found == RR_SAVE_HELD) {
        hold->held = true;
        hold->refused++;
        fprintf(stderr, "The save file is held by another program: it is left alone, nothing is saved in this run.\n");
    }
    return found;
}
#endif
#endif
