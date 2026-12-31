/* A save file at the start of a game: there is none, here it is, or it is there and cannot be read. Machine-neutral, MIT, Retro-Recomp.
 *
 * A backup, a synchronisation, an antivirus or a second copy of the game can hold a file without sharing it. Taken for « no save », such
 * a file is replaced by the game's next one: the player loses what they had. The three answers are told apart here, for the machines that
 * keep what a game wrote on its disks and for the cartridges, the consoles' memories and the arcade boards (cart_save.c, neogeo_persistence.c, cps1_persistence.c):
 *   - a file that cannot be read is tried again for two seconds, shared by all the files of a start: most programs let it go by then;
 *   - still held, it is left alone for the whole run: the game plays, nothing is written over it, whatever becomes of it since;
 *   - the player is told, at the start and again at each save that is not kept (`refused` counts them).
 * A network share or a drive that is gone is not « no save » either, though Windows says « no such file »: held, at once (rr_save_place_gone).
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
#include <string.h>
#include <wchar.h>
#ifdef _WIN32
#ifdef __cplusplus
extern "C" {
#endif
__declspec(dllimport) void __stdcall Sleep(unsigned long);     /* the three as windows.h declares them */
__declspec(dllimport) unsigned long __stdcall GetLastError(void);
__declspec(dllimport) unsigned long __stdcall GetFileAttributesW(const wchar_t *);
#ifdef __cplusplus
}
#endif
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
    bool aside;                                  /* the file was there and not valid: it was set aside, and the game saves again */
    bool failed;                                 /* the last save could not be written: the file is as it was (hostkit.h RRHK_SAVE_FAILED); the machine sets it at each write */
} RrSaveHold;

typedef FILE *(*RrSaveOpen)(const void *path);   /* opens the path for reading, through rr_save_opened; NULL with errno set as fopen sets it */
enum { RR_SAVE_GONE = ENXIO };                   /* the errno of a file whose place is gone; no fopen of a file answers it */

#ifdef _WIN32
/* Asked right after an open that failed with ENOENT, the C runtime's word for a server that does not answer (53), a share (67) or a drive (15, 3) that is
 * gone, and a missing folder (3). That last one is a game that never saved, whose data folder its first save makes: its place is gone only when none of the
 * folders above it is there, the root included. `path` NULL: not known, and 3 is taken for a missing folder. */
static inline bool rr_save_place_gone(const wchar_t *path)
{
    const unsigned long why = GetLastError();
    if (why != 3 || !path) return why == 53 || why == 67 || why == 15;
    size_t end = wcslen(path);
    wchar_t *part = (wchar_t *)malloc((end + 1) * sizeof *part);
    if (!part) return true;
    memcpy(part, path, (end + 1) * sizeof *part);
    bool gone = false;
    while (end) {
        while (end && part[end - 1] != L'/' && part[end - 1] != L'\\') end--;
        size_t folder = end;
        while (folder && (part[folder - 1] == L'/' || part[folder - 1] == L'\\')) folder--;
        if (!folder) { gone = end == 2; break; }                /* « \\ »: no share above it answered; « \ » or nothing: the drive or the folder in use */
        const bool drive = part[folder - 1] == L':';
        part[drive ? folder + 1 : folder] = 0;                  /* « C:\ » keeps its separator */
        gone = GetFileAttributesW(part) == 0xFFFFFFFFul;
        if (!gone || drive) break;
        end = folder;
    }
    free(part);
    return gone;
}
#endif
/* What an opener answers: `file`, or why there is none. `path` is its wide path on Windows (NULL: not known). Elsewhere nothing is asked: a mounted share
 * that is gone gives other errors (held), or an empty folder that looks like any other. */
static inline FILE *rr_save_opened(FILE *file, const wchar_t *path)
{
#ifdef _WIN32
    if (!file && errno == ENOENT && rr_save_place_gone(path)) errno = RR_SAVE_GONE;
#endif
    (void)path;
    return file;
}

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
        if ((*file = rr_save_opened(open_path(path), NULL)) != NULL) return RR_SAVE_READ;
        if (errno == ENOENT) return RR_SAVE_NONE;
        if (errno == RR_SAVE_GONE) { *tries = 1; break; }      /* it does not come back in two seconds, and each try can wait long for the network */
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
        if (found == RR_SAVE_HELD && errno == RR_SAVE_GONE) { *tries = 1; break; }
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
#ifdef __ANDROID__
#ifdef __cplusplus
extern "C"
#else
extern
#endif
bool rr_save_no_backup;                          /* the write is not a match's end (rrhk_main.c, left_screen): the .bak stays as it is */
#endif

static inline FILE *rr_save_open_wide(const void *path) { return rr_save_opened(rr_fopen((const wchar_t *)path, L"rb"), (const wchar_t *)path); }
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

/* The end of a match, on the host: the save that was there becomes "<path>.bak", one step back. Its copy is made first, beside it, and takes
 * that name only once the new save is in place: whatever fails on the way, `path` and its .bak are as they were. A machine whose save is
 * written by its engine calls the two halves around that write; the others give their bytes to rr_save_write_kept. */
typedef struct {
    wchar_t *names;                              /* the three names in one block; NULL: there was no save, nothing to keep */
    const wchar_t *backup, *copy, *left;         /* "<path>.bak", its copy until then, and the one name of a copy that could not take it */
} RrSaveKeep;

/* The first half. False: the save is held by another program, or its copy cannot be written; the new one must not replace it. */
static inline bool rr_save_keep(RrSaveKeep *keep, const wchar_t *path, unsigned *tries)
{
    FILE *in, *out = NULL;
    keep->names = NULL;
#ifdef __ANDROID__
    if (rr_save_no_backup) return true;
#endif
    const RrSaveFound found = rr_save_open_by(rr_save_open_wide, path, tries, &in);
    if (found != RR_SAVE_READ) return found == RR_SAVE_NONE;
    const size_t room = wcslen(path) + 32;
    keep->names = (wchar_t *)malloc(3 * room * sizeof *keep->names);
    if (keep->names) {
        swprintf(keep->names, room, L"%ls.bak", path);
        swprintf(keep->names + room, room, L"%ls.bak.%lu.tmp", path, (unsigned long)rr_process_id());
        swprintf(keep->names + 2 * room, room, L"%ls.bak.tmp", path);
        keep->backup = keep->names;
        keep->copy = keep->names + room;
        keep->left = keep->names + 2 * room;
        out = rr_fopen(keep->copy, L"wb");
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
    if (ok) return true;
    if (out) rr_remove(keep->copy);
    free(keep->names);
    keep->names = NULL;
    return false;
}

/* The second half, once the new save was `written`, or not. A .bak that cannot be replaced (a folder, a file another program holds) stays:
 * the copy is then left under one name, the same for every match, so that they do not add up. */
static inline void rr_save_kept(RrSaveKeep *keep, bool written, unsigned *tries)
{
    if (!keep->names) return;
    if (!written) rr_remove(keep->copy);
    else if (rr_save_replace(keep->copy, keep->backup, tries)) rr_remove(keep->left);
    else {
        fprintf(stderr, "The save before this match could not take its .bak name: it is kept beside it as .bak.tmp.\n");
        if (!rr_replace(keep->copy, keep->left)) rr_remove(keep->copy);
    }
    free(keep->names);
    keep->names = NULL;
}

/* The two halves around `staged`, a file written whole beside it. False: `staged` is still the caller's. */
static inline bool rr_save_replace_kept(const wchar_t *staged, const wchar_t *path, unsigned *tries)
{
    RrSaveKeep keep;
    if (!rr_save_keep(&keep, path, tries)) return false;
    const bool ok = rr_save_replace(staged, path, tries);
    rr_save_kept(&keep, ok, tries);
    return ok;
}

/* The same from the bytes of the new save: written whole beside the old one, on the disk before it takes its place. The folder exists. */
static inline bool rr_save_write_kept(const wchar_t *path, const void *data, size_t size, unsigned *tries)
{
    const size_t room = wcslen(path) + 32;
    wchar_t *staged = (wchar_t *)malloc(room * sizeof *staged);
    if (!staged) return false;
    swprintf(staged, room, L"%ls.%lu.tmp", path, (unsigned long)rr_process_id());
    FILE *f = rr_fopen(staged, L"wb");
    bool ok = f && fwrite(data, 1, size, f) == size && rr_flush_file(f);
    if (f && fclose(f)) ok = false;
    ok = ok && rr_save_replace_kept(staged, path, tries);
    if (!ok && f) rr_remove(staged);
    free(staged);
    return ok;
}

/* Whether the end of a match may write over the file: it is not there, or it is still a save of this machine: `check` answers 0 for its bytes, as `restore`
 * below, or NULL, and it has `limit` bytes. One that has become something else since the start (half of a newer one, being copied) is left as it is, and so
 * is the .bak, which may be the last good one. */
static inline bool rr_save_replaceable(const wchar_t *path, size_t limit, unsigned *tries, int (*check)(const uint8_t *data, size_t size))
{
    uint8_t *data;
    size_t size;
    const RrSaveFound found = rr_save_read(path, limit, tries, &data, &size);
    const bool ours = found == RR_SAVE_NONE || (found == RR_SAVE_READ && size <= limit && (check ? !check(data, size) : size == limit));
    free(data);
    if (!ours) fprintf(stderr, "The save file is held by another program, or is not one of this game's any more: it is left as it is.\n");
    return ours;
}

/* The one save file of a game, given to its machine: `restore` answers 0 for bytes it took. A file that it refuses is set aside
 * (save_set_aside.h), and held like one that cannot be read when that fails: the next save would replace it. */
static inline RrSaveFound rr_save_take(RrSaveHold *hold, const wchar_t *path, size_t limit, int (*restore)(const uint8_t *data, size_t size))
{
    uint8_t *data;
    size_t size;
    unsigned tries = RR_SAVE_TRIES;
    RrSaveFound found = rr_save_read(path, limit, &tries, &data, &size);
    hold->held = hold->aside = false;
    if (found == RR_SAVE_READ && (size > limit || restore(data, size))) {
        found = rr_save_set_aside(path) ? RR_SAVE_NONE : RR_SAVE_HELD;
        hold->aside = found == RR_SAVE_NONE;
        if (hold->aside) fprintf(stderr, "The save file is not valid: kept aside, the game starts without it.\n");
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
