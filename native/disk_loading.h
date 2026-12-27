/* Whether a computer's program is loading from a disk and shows nothing meanwhile: the drive reads, or did a moment ago, and the picture
 * stands still. The host may then run the frames as fast as it can (« fast loading », never a change to the machine: the same frames run,
 * without a wait between them). Original Retro-Recomp code, MIT.
 *
 * A machine says whether its drive read during the frame, by any sign it has; the rest is the same for all. The picture and the silence must both have
 * held for about a second, so a slow animation without a sound, a cursor that blinks and a music keep their own speed. A page that stands still and silent
 * for longer while the drive reads cannot be told from a loading: what is left of it is shortened.
 *
 * All zero is the start. It belongs to the host alone: in no quick state, read by nothing of the machine, never used in a match. */
#ifndef RR_DISK_LOADING_H
#define RR_DISK_LOADING_H

#include <stddef.h>
#include <stdint.h>

enum {
    RR_LOADING_LATELY = 50,        /* frames since the last reading */
    RR_LOADING_START = 500,        /* the frames a machine takes at most to its first one */
    RR_LOADING_STILL = 50,         /* frames of the same picture, and frames without a sound */
    RR_LOADING_LONGEST = 9000      /* the same picture for longer (three minutes, more than a Commodore 64 takes to fill its memory): a program that asks its
                                    * drive again and again while it waits for a disk loads nothing, and has its own speed back */
};

typedef struct RrDiskLoading {
    uint64_t picture, read_at, count;      /* `count`: the frames of a loading, for the reports */
    unsigned still, silent;
    int begun;                             /* the drive read once, or the machine is another moment of itself: no longer its start */
    int now;                               /* the last frame was one of a loading that shows nothing */
} RrDiskLoading;

/* The drive's part of a frame. 1: its picture and its sound matter, and rr_loading_note follows (they are looked at only then). */
static inline int rr_loading_busy(RrDiskLoading *l, uint64_t frame, int reads) {
    int works;
    if (reads) { l->read_at = frame; l->begun = 1; }
    works = l->begun ? l->read_at && frame >= l->read_at && frame - l->read_at <= RR_LOADING_LATELY : frame < RR_LOADING_START;
    if (!works) { l->still = l->silent = 0; l->now = 0; }
    return works;
}

/* `shown`: a digest of the picture. `sounds`: rr_loading_sounds. */
static inline void rr_loading_note(RrDiskLoading *l, uint64_t shown, int sounds) {
    l->still = shown == l->picture ? l->still + (l->still < RR_LOADING_LONGEST) : 0;
    l->picture = shown;
    l->silent = sounds ? 0 : l->silent + (l->silent < RR_LOADING_STILL);
    l->now = l->still >= RR_LOADING_STILL && l->still < RR_LOADING_LONGEST && l->silent >= RR_LOADING_STILL;
    l->count += (uint64_t)l->now;
}

/* A quick state or a rewind: another moment of the game, where nothing was read yet. */
static inline void rr_loading_moved(RrDiskLoading *l) { l->still = l->silent = 0; l->now = 0; l->read_at = 0; l->begun = 1; }

/* Whether `count` samples hold a sound someone hears. */
static inline int rr_loading_sounds(const int16_t *pcm, size_t count) {
    size_t n;
    for (n = 0; n < count; n++) if (pcm[n] > 200 || pcm[n] < -200) return 1;
    return 0;
}

#endif
