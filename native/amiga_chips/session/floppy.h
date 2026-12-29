// A game on its floppy disks (MIT, ours): the disks, what the game writes on them, and their changes, by the player's hand or by themselves.
//
// This is the part of RR's session (native/amiga_machine/amiga_session.cpp) that knows of disks, for our machine: the same waits, the same
// trials and the same files, so that both change the same disk at the same frame and read each other's saves. The drive itself is in the
// machine (src/disk.h).
#pragma once
#include "rr_amiga_chipset.h"
#include "amiga_disk_wait.h"
#include "amiga_disksave.h"
#include "amiga_session.h"
#include "disk_loading.h"

#include <cstddef>
#include <cstdint>
#include <memory>
#include <string>
#include <vector>

struct RrFloppy {
    // One disk of the game: the player's image, its tracks as the drive holds them, and those the game changed (since it left the drive).
    struct Side {
        const uint8_t *image = nullptr;
        uint32_t size = 0;
        std::vector<std::vector<uint8_t>> original;
        uint64_t digest = 0; // of the image: what its save file belongs to
        rr_amiga_disksave::Tracks changed;
        rr_amiga_disksave::Slot slot; // its save file
        bool touched = false;         // it may differ from its original
        std::string volume;           // its AmigaDOS name, "" for one that has none of its own
    };
    struct Change { uint64_t frame; unsigned disk; bool press; };

    std::vector<Side> disks;
    std::unique_ptr<RrDisk> drive = std::make_unique<RrDisk>(); // the disk in df0
    size_t at = 0;                                              // which one that is, or the one going in
    int wait = 0;                                               // the frames before it does; 0: it is in
    unsigned late = 0;                                          // rr_amiga_saves_late
    uint64_t dirty = 0;                                         // since when it holds what its save file does not
    RrDiskLoading loading{};                                    // of the host alone: in no snapshot
    // The changes without the player: the watch of the drive, the requests the conversion saw, the next trial, a press to come.
    bool automatic = false, trial = false, cue_pictures = false;
    rr_amiga_diskwait::Watch watch;
    std::vector<rr_amiga_diskwait::Cue> cues;
    size_t try_next = 0;
    uint64_t press_at = 0;
    std::vector<Change> changes;
    unsigned refused[2] = {}; // the trials that changed nothing: after a poll, after a cue
    void (*alive)(void) = nullptr;
};

const char *rr_floppy_refused(const RrAmigaGame *game);                 // why the machine cannot start it, or NULL
void rr_floppy_open(RrAmigaSession *s, const RrAmigaGame *game);        // the machine is there, and has not run yet
void rr_floppy_before(RrAmigaSession *s);                               // before a frame runs
bool rr_floppy_after(RrAmigaSession *s);                                // after it; false: it is one of a trial, nobody sees it or hears it
void rr_floppy_shown(RrAmigaSession *s);                                // its picture and its sound are there
void rr_floppy_leave(RrAmigaSession *s);                                // another disk is about to be the one in the drive: what is there is kept
void rr_floppy_keep(RrAmigaSession *s);                                 // what the game wrote goes to the save files now, as far as they take it
bool rr_floppy_held(const RrAmigaSession *s);                           // whether another program held a disk's save at the start
unsigned rr_floppy_saves_refused(const RrAmigaSession *s);
// The disk in the drive, at the end of a snapshot: its tracks that differ from the original's, and what is waited for.
size_t rr_floppy_snap_bound(const RrAmigaSession *s);
size_t rr_floppy_snap_save(RrAmigaSession *s, uint8_t *out);            // how many bytes
bool rr_floppy_snap_fits(const RrAmigaSession *s, const uint8_t *in, size_t size);
void rr_floppy_snap_load(RrAmigaSession *s, const uint8_t *in);         // after the machine's own bytes
