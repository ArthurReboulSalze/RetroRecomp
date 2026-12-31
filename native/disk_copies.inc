/* The copies of the disks a game writes, kept beside the game: machine-neutral, MIT, Retro-Recomp. Included by a disk machine's
 * player (the Amstrad CPC, the MSX2+), compiled with platform_io.c and save_set_aside.c.
 *
 * A disk game's disks are embedded in the game and never changed there. What the game writes goes to the disk in memory (the
 * machine's controller writes `data`), and to a copy beside the game's settings, `<folder>/disk-<n>.dsk`:
 *   - at the start, a copy whose size is the disk's replaces the embedded bytes in memory; a copy of another size (cut short, or
 *     another disk's) is set aside whole (save_set_aside.h) and the embedded disk plays: the next write would replace it. So is one
 *     the machine cannot use for another reason (rr_disk_copy_refused); one that cannot be moved is held, like the next;
 *   - a write marks the disk (rr_disk_copies_written); once the disks have been quiet for RR_DISK_COPY_QUIET frames, the marked
 *     ones are written (rr_disk_copies_frame), and again when the game closes (rr_disk_copies_save);
 *   - each copy is written beside its file (`.tmp`), flushed, then put in its place: a write that fails leaves the old copy
 *     whole and the disk marked, to be tried again;
 *   - a copy that is there and cannot be read at the start (another program holds it: save_read.h) is never written in that run: the
 *     embedded disk plays, and `refused` counts the times the player is to be told;
 *   - at the clean end of a multiplayer match the host writes the match's disks once (rr_disk_copies_commit), each previous copy
 *     kept as `.bak`; a copy whose `.bak` cannot be made is not rewritten.
 * Whether a frame may write at all (a silent frame, a guest in a session: never) is the machine's `allowed`. A copies folder that
 * is empty (a headless run) reads and writes nothing. */
#ifndef RETRO_RECOMP_DISK_COPIES_INC
#define RETRO_RECOMP_DISK_COPIES_INC
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <wchar.h>

#include "platform_io.h"
#include "save_read.h"

#define RR_DISK_COPIES_MAX 16
#define RR_DISK_COPY_QUIET 180                   /* frames with no write before the copies are written: about three seconds */

typedef struct {
    uint8_t *data;                               /* the disk the machine reads and writes, in memory */
    uint32_t size;
    uint8_t dirty;                               /* written since its copy was last written */
    uint8_t held;                                /* its copy could not be read at the start: not to be written in this run */
} RrDiskImage;

typedef struct {
    RrDiskImage disk[RR_DISK_COPIES_MAX];
    unsigned count;
    char folder[1024];                           /* UTF-8; empty: no copies */
    unsigned quiet;                              /* frames since the last write */
    unsigned refused;                            /* the times the player is to be told of a held copy (RrSaveHold) */
    int aside;                                   /* a copy was set aside at the start: the player is told, and the game saves again */
    int failed;                                  /* a copy could not be written at the last save: the player is told (hostkit.h RRHK_SAVE_FAILED), and it is tried again */
} RrDiskCopies;

/* `folder` NULL or empty: a run that keeps no copy. Returns 0 when the folder's name is too long (no copies then). */
static int rr_disk_copies_init(RrDiskCopies *c, const char *folder)
{
    c->folder[0] = 0;
    c->quiet = 0;
    if (!folder || !folder[0]) return 1;
    if (strlen(folder) >= sizeof c->folder) return 0;
    strcpy(c->folder, folder);
    return 1;
}

static int rr_disk_copies_enabled(const RrDiskCopies *c) { return c->folder[0] != 0; }

static int rr_disk_copy_path(const RrDiskCopies *c, unsigned n, wchar_t *out, size_t capacity)
{
    char path[1100];
    if (!rr_disk_copies_enabled(c) || snprintf(path, sizeof path, "%s/disk-%u.dsk", c->folder, n + 1) >= (int)sizeof path) return 0;
    return rr_from_utf8(path, out, capacity);
}

static void rr_disk_copy_hold(RrDiskCopies *c, unsigned n)
{
    c->disk[n].held = 1;
    ++c->refused;
    fprintf(stderr, "The copy of disk %u is held by another program: it is left alone, nothing is saved in it in this run.\n", n + 1);
}

/* The copy of disk `n` is there and is not a disk this game can play on: set aside, or held when that fails. */
static void rr_disk_copy_refused(RrDiskCopies *c, unsigned n)
{
    wchar_t path[1100];
    if (!rr_disk_copy_path(c, n, path, sizeof path / sizeof *path)) return;
    if (!rr_save_set_aside(path)) { rr_disk_copy_hold(c, n); return; }
    c->aside = 1;
    fprintf(stderr, "The copy of disk %u is not this disk's: kept aside, the game starts from its own disk.\n", n + 1);
}

/* The copies the game wrote in earlier runs, into memory; the number of disks that took one. */
static unsigned rr_disk_copies_load(RrDiskCopies *c)
{
    unsigned taken = 0, tries = RR_SAVE_TRIES;      /* shared: a folder whose copies are all held waits two seconds, not two for each */
    for (unsigned n = 0; n < c->count; ++n) {
        wchar_t path[1100];
        if (!rr_disk_copy_path(c, n, path, sizeof path / sizeof *path)) continue;
        uint8_t *copy;
        size_t got;
        const RrSaveFound found = rr_save_read(path, c->disk[n].size, &tries, &copy, &got);
        c->disk[n].held = 0;
        if (found == RR_SAVE_HELD) rr_disk_copy_hold(c, n);
        else if (found == RR_SAVE_READ && got == c->disk[n].size) {
            memcpy(c->disk[n].data, copy, got);
            ++taken;
        } else if (found == RR_SAVE_READ) rr_disk_copy_refused(c, n);
        free(copy);
    }
    return taken;
}

static void rr_disk_copies_written(RrDiskCopies *c, unsigned n)
{
    if (n < c->count) c->disk[n].dirty = 1;
    c->quiet = 0;
}

static int rr_disk_copies_dirty_any(const RrDiskCopies *c)
{
    for (unsigned n = 0; n < c->count; ++n) if (c->disk[n].dirty) return 1;
    return 0;
}

/* The disk to its copy. `tries`: a match's end, which keeps the previous copy as ".bak" (save_read.h); NULL: any other save. */
static int rr_disk_copy_write(const RrDiskCopies *c, unsigned n, unsigned *tries)
{
    wchar_t path[1100], staged[1110];
    if (!rr_disk_copy_path(c, n, path, sizeof path / sizeof *path)) return 0;
    swprintf(staged, sizeof staged / sizeof *staged, L"%ls.tmp", path);
    FILE *f = rr_fopen(staged, L"wb");
    if (!f) return 0;
    int ok = fwrite(c->disk[n].data, 1, c->disk[n].size, f) == c->disk[n].size && rr_flush_file(f);
    ok = fclose(f) == 0 && ok;
    if (ok) ok = tries ? rr_save_replace_kept(staged, path, tries) : rr_replace(staged, path) != 0;
    if (!ok) rr_remove(staged);
    return ok;
}

/* Every marked disk to its copy; 1 when none is left marked (a run without copies forgets the marks: it writes nothing; so does a disk
 * whose copy is held, and the player is told again). */
static int rr_disk_copies_save(RrDiskCopies *c)
{
    if (!rr_disk_copies_enabled(c)) {
        for (unsigned n = 0; n < c->count; ++n) c->disk[n].dirty = 0;
        return 1;
    }
    for (unsigned n = 0; n < c->count; ++n) {
        if (!c->disk[n].dirty) continue;
        if (c->disk[n].held) { c->disk[n].dirty = 0; ++c->refused; continue; }
        if (rr_disk_copy_write(c, n, NULL)) c->disk[n].dirty = 0;
    }
    c->failed = rr_disk_copies_dirty_any(c);
    return !c->failed;
}

/* Once a frame, after the machine marked this frame's writes: `written_now`, a disk was written this frame; `allowed`, this frame
 * may write files. The marked disks are written once the disks have been quiet for RR_DISK_COPY_QUIET frames; a frame that may not
 * write keeps them due for the next one that may, and a write that fails is tried again after as many frames. */
static void rr_disk_copies_frame(RrDiskCopies *c, int written_now, int allowed)
{
    if (written_now) { c->quiet = 0; return; }
    if (++c->quiet < RR_DISK_COPY_QUIET) return;
    if (!rr_disk_copies_dirty_any(c)) { c->quiet = RR_DISK_COPY_QUIET; return; }
    c->quiet = allowed && !rr_disk_copies_save(c) ? 0 : RR_DISK_COPY_QUIET - 1;      /* a write that failed waits as long again; one not allowed yet is due at the next frame */
}

/* The host, at the clean end of a match: every marked disk to its copy, the previous one kept as ".bak". One that could not be written, or
 * that is held, is not tried again (its mark is dropped). 1 when every marked disk was written. */
static int rr_disk_copies_commit(RrDiskCopies *c)
{
    if (!rr_disk_copies_enabled(c)) return 1;
    int ok = 1;
    unsigned tries = RR_SAVE_TRIES;                 /* shared by the disks, as at the start */
    for (unsigned n = 0; n < c->count; ++n) {
        if (!c->disk[n].dirty) continue;
        if (c->disk[n].held) ++c->refused;
        if (c->disk[n].held || !rr_disk_copy_write(c, n, &tries)) ok = 0;
        c->disk[n].dirty = 0;
    }
    return ok;
}
#endif
