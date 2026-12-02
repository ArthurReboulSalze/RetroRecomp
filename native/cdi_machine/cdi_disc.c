/* The disc a CD-i machine reads (Retro-Recomp's own code, MIT): raw 2,352-byte sectors of one image file, described by a track table the
 * converter wrote from its own disc readers. It answers the engine's disc.h; the engine's own container readers are not compiled.
 *
 * The table is a text file, one line each:
 *     cdi-disc 1
 *     image <path>
 *     track <number> <data|audio> <index0> <start> <length> <byte offset of index0 in the image>
 * Sector numbers are the engine's: 0 is the disc's 00:02:00, `index0` the first sector the image stores of the track (its pregap), `start` its
 * index 01, `length` the sectors from there to the next track or the lead-out. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "disc.h"
#include "cdi_machine.h"

#ifdef _WIN32
#define seek64 _fseeki64
#else
#define seek64 fseeko
#endif

struct disc {
    FILE *file;
    int count;
    int32_t leadout;
    disc_track track[DISC_MAX_TRACKS];
    long long offset[DISC_MAX_TRACKS];
};

static int fail(disc *d, char *err, size_t errn, const char *text) {
    snprintf(err, errn, "%s", text);
    disc_close(d);
    return 0;
}

static int read_table(disc *d, FILE *table, char *err, size_t errn) {
    char line[2048], kind[8];
    int version = 0;
    if (!fgets(line, sizeof line, table) || sscanf(line, "cdi-disc %d", &version) != 1 || version != 1)
        return fail(d, err, errn, "not a CD-i disc table of version 1");
    while (fgets(line, sizeof line, table)) {
        line[strcspn(line, "\r\n")] = 0;
        if (!strncmp(line, "image ", 6)) {
            d->file = fopen(line + 6, "rb");
            if (!d->file) return fail(d, err, errn, "the disc image cannot be opened");
            continue;
        }
        int number;
        long index0, start, length;
        long long offset;
        if (sscanf(line, "track %d %7s %ld %ld %ld %lld", &number, kind, &index0, &start, &length, &offset) != 6
            || number != d->count + 1 || number > DISC_MAX_TRACKS || index0 > start || length <= 0 || offset < 0
            || (strcmp(kind, "data") && strcmp(kind, "audio")))
            return fail(d, err, errn, "a damaged line in the disc table");
        d->track[d->count] = (disc_track){kind[0] == 'd' ? TRK_DATA : TRK_AUDIO, (int32_t)index0, (int32_t)start, (int32_t)length};
        d->offset[d->count++] = offset;
        d->leadout = (int32_t)(start + length);
    }
    if (!d->file || !d->count) return fail(d, err, errn, "the disc table names no image or no track");
    return 1;
}

disc *disc_open(const char *path, char *err, size_t errn, int (*progress)(void *ctx, size_t done, size_t total), void *pctx) {
    (void)progress;
    (void)pctx;
    FILE *table = fopen(path, "rb");
    if (!table) {
        snprintf(err, errn, "the disc table cannot be opened");
        return NULL;
    }
    disc *d = calloc(1, sizeof *d);
    const int good = d && read_table(d, table, err, errn);
    fclose(table);
    return good ? d : NULL;
}

void disc_close(disc *d) {
    if (!d) return;
    if (d->file) fclose(d->file);
    free(d);
}

int disc_tracks(const disc *d) { return d->count; }
const disc_track *disc_track_info(const disc *d, int n) { return &d->track[n - 1]; }
int32_t disc_leadout(const disc *d) { return d->leadout; }
const char *disc_format(const disc *d) { (void)d; return "raw 2352"; }
long disc_descrambled(const disc *d) { (void)d; return 0; }

void disc_lba_to_msf(int32_t lba, uint8_t msf[3]) {
    const int at = lba + 150;
    const int part[3] = {at / 4500, at / 75 % 60, at % 75};
    for (int i = 0; i < 3; i++) msf[i] = (uint8_t)((part[i] / 10) << 4 | part[i] % 10);
}

int disc_read(disc *d, int32_t lba, uint8_t *out) {
    static const uint8_t sync[12] = {0, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 0};
    for (int i = 0; i < d->count; i++) {
        const disc_track *t = &d->track[i];
        if (lba < t->index0 || lba >= t->start + t->length) continue;
        if (seek64(d->file, d->offset[i] + (long long)(lba - t->index0) * DISC_SECTOR, SEEK_SET)
            || fread(out, 1, DISC_SECTOR, d->file) != DISC_SECTOR)
            break;
        return memcmp(out, sync, sizeof sync) ? DISC_AUDIO : DISC_DATA;
    }
    memset(out, 0, DISC_SECTOR);
    return DISC_NONE;
}
