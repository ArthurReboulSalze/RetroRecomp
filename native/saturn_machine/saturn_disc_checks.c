/* The disc this executable holds (saturn_disc.c) against the engine's own reader on the working copy of the same disc, for tools/saturn_disc_selftest.py;
 * never in a game. Original Retro-Recomp code: MIT.
 *     saturn_disc_checks CUE     the layout, every sector and every directory, whole and from any entry on */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "saturn_host.h"
#include "saturnllr/disc_layout.h"

const SaturnDiscSource *saturn_external_disc(const char *path);
#ifndef _WIN32
const void *rr_resource(unsigned id, size_t *size) { (void)id; *size = 0; return NULL; }
#endif

static const SaturnDiscSource *ours, *theirs;
static unsigned long directories, entries_seen, refused;
static unsigned files_tried;

static void differ(const char *what, unsigned long at) {
    printf("different: %s %lu\n", what, at);
    exit(1);
}

/* Both readers on one directory from entry `first` on; the entries when both take it. */
static bool same_directory(const SaturnDiscFileInfo *where, unsigned first, SaturnDiscFileInfo *out, unsigned *count, bool *more) {
    SaturnDiscFileInfo other[SATURN_DISC_DIRECTORY_WINDOW];
    unsigned other_count = 0;
    bool other_more = false;
    const bool a = ours->read_directory(ours->user, where, first, out, count, more), b = theirs->read_directory(theirs->user, where, first, other, &other_count, &other_more);
    if (a != b)
        differ("a directory only one reader takes, at", where ? where->fad : 0);
    if (!a) {
        ++refused;
        return false;
    }
    if (*count != other_count || *more != other_more || memcmp(out, other, (*count + 2) * sizeof(*out)))
        differ("the entries of the directory at", where ? where->fad : 0);
    ++directories;
    entries_seen += *count;
    return true;
}

static void walk(const SaturnDiscFileInfo *where, int depth) {
    SaturnDiscFileInfo *window = calloc(SATURN_DISC_DIRECTORY_WINDOW, sizeof(*window)), aside[SATURN_DISC_DIRECTORY_WINDOW];
    unsigned count = 0, ignored = 0, first = 2;
    bool more = true, unused;
    if (!window)
        exit(2);
    while (more && same_directory(where, first, window, &count, &more)) {
        for (unsigned i = 2; i < count + 2; ++i) {
            if (window[i].attributes & SATURN_DISC_DIRECTORY) {
                if (depth < 8)
                    walk(&window[i], depth + 1);
            } else if (files_tried++ < 400) {        /* a file taken for a directory: refused alike */
                SaturnDiscFileInfo wrong = window[i];
                same_directory(&wrong, 2, aside, &ignored, &unused);
                wrong.attributes |= SATURN_DISC_DIRECTORY;
                same_directory(&wrong, 2, aside, &ignored, &unused);
            }
        }
        same_directory(where, first + count / 2, aside, &ignored, &unused);
        first += count;
        if (!count)
            break;
    }
    free(window);
}

int main(int argc, char **argv) {
    if (argc != 2)
        return 2;
    ours = saturn_external_disc(RR_SATURN_HELD);
    SaturnCue *cue = saturn_cue_open(argv[1]);
    theirs = saturn_cue_source(cue);
    if (!ours || !theirs) {
        printf("cannot open: %s\n", ours ? argv[1] : rr_saturn_media_fault());
        return 2;
    }
    const SaturnDiscLayout *a = &ours->layout, *b = &theirs->layout;
    if (a->track_count != b->track_count || a->leadout_fad != b->leadout_fad)
        differ("the tracks or the lead-out", a->leadout_fad);
    for (unsigned t = 0; t < a->track_count; ++t)
        if (a->start_fad[t] != b->start_fad[t] || a->data_track[t] != b->data_track[t])
            differ("track", t + 1);
    walk(NULL, 0);
    unsigned long sectors = 0;
    for (uint32_t fad = 0; fad < a->leadout_fad + 200; ++fad) {
        uint8_t mine[SATURN_CD_RAW_BYTES], other[SATURN_CD_RAW_BYTES];
        const uint8_t *view = ours->view_sector(ours->user, fad), *reference = theirs->view_sector(theirs->user, fad);
        if (!view != !reference)
            differ("a sector only one reader has", fad);
        if (ours->read_sector(ours->user, fad, mine) != (view != NULL) || theirs->read_sector(theirs->user, fad, other) != (reference != NULL))
            differ("a sector read and seen", fad);
        if (!view)
            continue;
        if (memcmp(view, reference, sizeof(mine)) || memcmp(mine, view, sizeof(mine)) || view != ours->view_sector(ours->user, fad))
            differ("sector", fad);
        ++sectors;
    }
    if (rr_saturn_media_fault())
        differ(rr_saturn_media_fault(), 0);
    printf("same: %u tracks, %lu sectors, %lu directory reads, %lu entries, %lu refused alike\n", a->track_count, sectors, directories, entries_seen, refused);
    saturn_cue_close(cue);
    return 0;
}
