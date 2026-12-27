/* The disc and the BIOS a Sega Saturn game holds, for the engine's runner (SATURNLLR_EXTERNAL_MEDIA, 39-external-media.patch): the player's disc follows the
 * program (disc_pack.h) and is read as the game asks for it; the player's BIOS is resource 103. Retro-Recomp's own code, MIT.
 *
 * The engine keeps pointers to the sectors it was given until the machine ends (SaturnDiscView), so a sector read once stays in memory. A pregap the dump left
 * out is silence, as in the working copy the conversion builds the game with (saturn_build.write_disc). One thread, the machine's, asks. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "disc_pack.h"
#include "embedded_resources.h"
#include "saturn_host.h"
#include "saturnllr/disc_layout.h"

enum { RUN = 8, SECTOR = SATURN_CD_RAW_BYTES, USER = 2048 };      /* sectors read at once: those of a block of the pack */

typedef struct {
    uint8_t raw[RUN][SECTOR];
    uint8_t bad;                    /* one bit a sector that could not be read */
} Run;

static RrDiscPack *pack;
static Run **runs;                  /* by run of sectors from 00:02:00, made when first asked for */
static SaturnDiscSource source;
static char fault[200];

const char *rr_saturn_media_fault(void) {
    const char *damaged = pack ? rr_disc_pack_fault(pack) : NULL;
    return damaged ? damaged : fault[0] ? fault : NULL;
}

bool saturn_external_firmware(const char *path, uint8_t *bytes, size_t size) {
    if (strcmp(path, RR_SATURN_HELD) != 0)
        return false;
    size_t held = 0;
    const void *bios = rr_resource(103, &held);
    if (!bios || held != size) {
        snprintf(fault, sizeof(fault), "no Sega Saturn BIOS in this executable");
        return false;
    }
    memcpy(bytes, bios, size);
    return true;
}

static bool read_raw(uint32_t lba, uint8_t *raw) {
    const int bytes = rr_disc_pack_read(pack, 0, (int32_t)lba, raw, NULL);      /* 0: a pregap the dump left out, silence */
    return bytes == SECTOR || !bytes;                                           /* whole sectors only: the converter refuses any other dump */
}

static const uint8_t *view_sector(void *user, uint32_t fad) {
    (void)user;
    if (fad < SATURN_CD_FAD_OFFSET || fad >= source.layout.leadout_fad)
        return NULL;
    const uint32_t lba = fad - SATURN_CD_FAD_OFFSET, within = lba % RUN, first = lba - within;
    Run *run = runs[lba / RUN];
    if (!run) {
        run = calloc(1, sizeof(*run));
        if (!run)
            return NULL;
        for (uint32_t i = 0; i < RUN && first + i + SATURN_CD_FAD_OFFSET < source.layout.leadout_fad; ++i)
            if (!read_raw(first + i, run->raw[i]))
                run->bad |= (uint8_t)(1u << i);
        runs[lba / RUN] = run;
    }
    return run->bad >> within & 1 ? NULL : run->raw[within];
}

static bool read_sector(void *user, uint32_t fad, uint8_t sector[SATURN_CD_RAW_BYTES]) {
    const uint8_t *raw = view_sector(user, fad);
    if (raw)
        memcpy(sector, raw, SECTOR);
    return raw != NULL;
}

/* The 2,048 bytes of a sector of a Mode 1 track, from its index 01 on; NULL for any other. */
static const uint8_t *data_sector(uint32_t lba) {
    static const uint8_t sync[12] = {0, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 0};
    const uint8_t *raw = view_sector(NULL, lba + SATURN_CD_FAD_OFFSET);
    return raw && memcmp(raw, sync, sizeof(sync)) == 0 && raw[15] == 1 ? raw + 16 : NULL;
}

/* Whether `bytes` bytes from sector `lba` lie in one Mode 1 track. */
static bool in_data_track(uint32_t lba, uint32_t bytes) {
    for (int t = rr_disc_pack_tracks(pack, 0) - 1; t >= 0; --t) {
        const RrDiscTrack *track = rr_disc_pack_track(pack, 0, t);
        if ((int64_t)lba >= track->start)
            return track->kind == RR_DISC_MODE1 && (int64_t)lba + (int64_t)(((uint64_t)bytes + USER - 1) / USER) <= (int64_t)track->start + track->length;
    }
    return false;
}

static bool both_endian(const uint8_t *p, uint32_t *value) {
    const uint32_t little = p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
    *value = (uint32_t)p[4] << 24 | (uint32_t)p[5] << 16 | (uint32_t)p[6] << 8 | p[7];
    return little == *value;
}

/* An ISO 9660 directory record (ECMA-119 9.1), with the attributes and the file number of its CD-ROM XA system use field when it has one. */
static bool directory_record(const uint8_t *record, size_t room, SaturnDiscFileInfo *file) {
    uint32_t lba, size;
    if (room < 34 || record[0] < 34 || record[0] > room || record[1] || !record[32] || record[32] > record[0] - 33 || !both_endian(record + 2, &lba)
        || !both_endian(record + 10, &size) || lba > UINT32_MAX - SATURN_CD_FAD_OFFSET)
        return false;
    *file = (SaturnDiscFileInfo){lba + SATURN_CD_FAD_OFFSET, size, record[26], record[27], 0, record[25]};
    const size_t system = 33u + (record[32] | 1u);
    if (system + 14 <= record[0] && record[system + 6] == 'X' && record[system + 7] == 'A') {
        file->attributes = (uint8_t)((file->attributes & SATURN_DISC_DIRECTORY) | (record[system + 4] & 0xf8));
        file->number = record[system + 8];
    }
    file->attributes &= 0xfa;
    return true;
}

static bool root_directory(SaturnDiscFileInfo *root) {
    const uint8_t *volume = data_sector(16);
    return volume && volume[0] == 1 && memcmp(volume + 1, "CD001", 5) == 0 && volume[6] == 1 && !volume[128] && volume[129] == USER >> 8
           && volume[130] == USER >> 8 && !volume[131] && directory_record(volume + 156, USER - 156, root) && (root->attributes & SATURN_DISC_DIRECTORY);
}

/* The directory itself, its parent, then its entries from number `first` on: as many as the window holds, and whether more follow. */
static bool read_directory(void *user, const SaturnDiscFileInfo *directory, unsigned first, SaturnDiscFileInfo *entries, unsigned *count, bool *more) {
    (void)user;
    SaturnDiscFileInfo where, found[SATURN_DISC_DIRECTORY_WINDOW];
    if (directory)
        where = *directory;
    else if (!root_directory(&where))
        return false;
    if (first < 2 || !(where.attributes & SATURN_DISC_DIRECTORY) || where.fad < SATURN_CD_FAD_OFFSET || !where.size
        || !in_data_track(where.fad - SATURN_CD_FAD_OFFSET, where.size))
        return false;
    unsigned number = 0, kept = 0;
    bool full = false;
    for (uint32_t at = 0; at < where.size && !full; at += USER) {
        const uint8_t *page = data_sector(where.fad - SATURN_CD_FAD_OFFSET + at / USER);
        const size_t used = where.size - at < USER ? where.size - at : USER;
        if (!page)
            return false;
        for (size_t start = 0; start < used && page[start] && !full; start += page[start], ++number) {
            const uint8_t *record = page + start;
            SaturnDiscFileInfo file;
            if (!directory_record(record, used - start, &file)
                || (number < 2 && (record[32] != 1 || record[33] != number || !(file.attributes & SATURN_DISC_DIRECTORY))))
                return false;
            if (number >= 2 && number < first)
                continue;
            if (kept == SATURN_DISC_DIRECTORY_WINDOW)
                full = true;
            else
                found[kept++] = file;
        }
    }
    if (kept < 2)
        return false;
    memcpy(entries, found, kept * sizeof(*found));
    *count = kept - 2;
    *more = full;
    return true;
}

const SaturnDiscSource *saturn_external_disc(const char *path) {
    if (strcmp(path, RR_SATURN_HELD) != 0)
        return NULL;
    if (pack)
        return &source;
    pack = rr_disc_pack_open(NULL, fault, sizeof(fault));
    if (!pack)
        return NULL;
    const int tracks = rr_disc_pack_tracks(pack, 0);
    const int32_t leadout = rr_disc_pack_leadout(pack, 0);
    if (tracks <= SATURN_CD_MAX_TRACKS && leadout > 0)
        runs = calloc((size_t)leadout / RUN + 1, sizeof(*runs));
    if (!runs) {
        snprintf(fault, sizeof(fault), tracks > SATURN_CD_MAX_TRACKS ? "the disc of this game has more tracks than a CD can have" :
                 "no memory for the disc of this game");
        rr_disc_pack_close(pack);
        pack = NULL;
        return NULL;
    }
    source.layout.track_count = (unsigned)tracks;
    source.layout.leadout_fad = (uint32_t)leadout + SATURN_CD_FAD_OFFSET;
    for (int t = 0; t < tracks; ++t) {
        source.layout.start_fad[t] = (uint32_t)(rr_disc_pack_track(pack, 0, t)->start + SATURN_CD_FAD_OFFSET);
        source.layout.data_track[t] = rr_disc_pack_track(pack, 0, t)->kind != RR_DISC_AUDIO;
    }
    source.read_sector = read_sector;
    source.view_sector = view_sector;
    source.read_directory = read_directory;
    return &source;
}
