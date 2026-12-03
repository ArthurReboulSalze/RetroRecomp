/* The discs a game holds, read in place: one format for the machines that join it (Retro-Recomp's own code, MIT; written by retrorecomp/disc_pack.py, which
 * describes the layout). The pack follows the program in the executable, or is a file of its own for the conversion's runs. Every offset inside it
 * counts from its own start, so it can follow a program of another length unchanged.
 *
 * Sectors are numbered as the disc counts them: 0 is 00:02:00. A track's sectors are those of the player's dump, byte for byte (CD audio little-endian), of
 * 2,352, 2,336 or 2,048 bytes. One reader is used by one thread.
 *
 * Version 1 of the pack holds the sectors as they are; version 2 in compressed blocks (zstd; CD audio in FLAC), each checked when it is decoded. A reader keeps the last few blocks: they are
 * not part of a machine's state, and what a sector reads never depends on them. */
#ifndef RR_DISC_PACK_H
#define RR_DISC_PACK_H
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif

enum { RR_DISC_AUDIO = 0, RR_DISC_MODE1 = 1, RR_DISC_MODE2 = 2 };

typedef struct {
    uint32_t number;
    uint32_t kind;            /* RR_DISC_AUDIO, MODE1 or MODE2, as the dump says */
    uint32_t sector_bytes;    /* 2352, 2336 or 2048 */
    int32_t index0;           /* first sector of the track's pregap, stored or not (= start when it has none) */
    int32_t stored;           /* first sector of the track the pack holds: from index0 to start */
    int32_t start;            /* index 01 */
    int32_t length;           /* sectors from start to the next track's index0, or to the lead-out */
    uint64_t offset;          /* of the sector `stored`, from the start of the pack */
} RrDiscTrack;

typedef struct RrDiscPack RrDiscPack;

/* The pack at the end of the file at `path` (UTF-8), or of the running executable when `path` is NULL. NULL and a reason in `error` when there is none or
 * when it is damaged: the table is checked against its SHA-256, and every track must lie inside the pack. */
RrDiscPack *rr_disc_pack_open(const char *path, char *error, size_t error_size);
void rr_disc_pack_close(RrDiscPack *pack);

int rr_disc_pack_discs(const RrDiscPack *pack);
int rr_disc_pack_tracks(const RrDiscPack *pack, int disc);
const RrDiscTrack *rr_disc_pack_track(const RrDiscPack *pack, int disc, int index);      /* index from 0 */
int32_t rr_disc_pack_leadout(const RrDiscPack *pack, int disc);

/* The stored bytes of a sector into `out` (2,352 bytes of room): how many (the track's sector_bytes), 0 for a sector the pack does not hold (outside the disc, a
 * pregap the dump left out), -1 when it cannot be read or its block is damaged (rr_disc_pack_fault). `track`, when not NULL, receives the track the sector belongs to (NULL: none). */
int rr_disc_pack_read(RrDiscPack *pack, int disc, int32_t sector, uint8_t *out, const RrDiscTrack **track);

/* Inside the reader (disc_pack_sector.c): the 304 bytes a raw Mode 1 sector holds beside its data (raw[16] to raw[2063]). */
void rr_disc_pack_mode1(uint8_t raw[2352], int32_t sector);

/* Inside the reader (disc_pack_sound.c): one FLAC frame of CD audio. 0 when it is not what it should be. */
enum { RR_DISC_FLAC_HEADER = 42 };
int rr_disc_pack_flac(uint8_t *in, size_t frame_bytes, uint8_t *out, uint32_t bytes, uint8_t *memory, size_t memory_bytes);

/* Why the first sector that could not be read was not, in English; NULL as long as all could. */
const char *rr_disc_pack_fault(const RrDiscPack *pack);

#ifdef __cplusplus
}
#endif
#endif
