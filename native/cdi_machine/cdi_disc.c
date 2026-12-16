/* The disc a CD-i machine reads (Retro-Recomp's own code, MIT): the pack the game holds (native/disc_pack.h), or a pack file for the conversion's runs.
 * It answers the engine's disc.h; the engine's own container readers are not compiled. Sector 0 is the disc's 00:02:00 for both. A game on several
 * discs holds them all; `disc` is the one in the drive, chosen by rr_cdi_disc_select. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "cdi_machine.h"
#include "disc.h"
#include "disc_pack.h"

struct disc {
    RrDiscPack *pack;
    int current, count;
    disc_track track[DISC_MAX_TRACKS];
};

/* The table of contents of one disc of the pack; false when it is not a disc in raw sectors. */
static int load(disc *d, int index) {
    const int count = rr_disc_pack_tracks(d->pack, index);
    if (count < 1 || count > DISC_MAX_TRACKS) return 0;
    for (int i = 0; i < count; i++) if (rr_disc_pack_track(d->pack, index, i)->sector_bytes != DISC_SECTOR) return 0;
    for (int i = 0; i < count; i++) {
        const RrDiscTrack *t = rr_disc_pack_track(d->pack, index, i);
        d->track[i] = (disc_track){t->kind == RR_DISC_AUDIO ? TRK_AUDIO : TRK_DATA, t->index0, t->start, t->length};
    }
    d->current = index;
    d->count = count;
    return 1;
}

disc *disc_open(const char *path, char *err, size_t errn, int (*progress)(void *ctx, size_t done, size_t total), void *pctx) {
    (void)progress;
    (void)pctx;
    disc *d = calloc(1, sizeof *d);
    if (!d) return NULL;
    d->pack = rr_disc_pack_open(path, err, errn);
    int raw = d->pack != NULL;
    for (int i = d->pack ? rr_disc_pack_discs(d->pack) - 1 : -1; raw && i >= 0; i--) raw = load(d, i);      /* the first disc last: it is in the drive */
    if (raw) return d;
    if (d->pack) snprintf(err, errn, "the disc pack does not hold a CD-i disc in raw sectors");
    disc_close(d);
    return NULL;
}

int rr_cdi_disc_count(const disc *d) { return rr_disc_pack_discs(d->pack); }
int rr_cdi_disc_current(const disc *d) { return d->current; }
int rr_cdi_disc_select(disc *d, int index) { return index >= 0 && index < rr_disc_pack_discs(d->pack) && load(d, index); }

void disc_close(disc *d) {
    if (!d) return;
    rr_disc_pack_close(d->pack);
    free(d);
}

int disc_tracks(const disc *d) { return d->count; }
const char *rr_cdi_disc_fault(const disc *d) { return rr_disc_pack_fault(d->pack); }
const disc_track *disc_track_info(const disc *d, int n) { return &d->track[n - 1]; }
int32_t disc_leadout(const disc *d) { return rr_disc_pack_leadout(d->pack, d->current); }
const char *disc_format(const disc *d) { (void)d; return "raw 2352"; }
long disc_descrambled(const disc *d) { (void)d; return 0; }

void disc_lba_to_msf(int32_t lba, uint8_t msf[3]) {
    const int at = lba + 150;
    const int part[3] = {at / 4500, at / 75 % 60, at % 75};
    for (int i = 0; i < 3; i++) msf[i] = (uint8_t)((part[i] / 10) << 4 | part[i] % 10);
}

int disc_read(disc *d, int32_t lba, uint8_t *out) {
    static const uint8_t sync[12] = {0, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 0};
    if (rr_disc_pack_read(d->pack, d->current, lba, out, NULL) == DISC_SECTOR) return memcmp(out, sync, sizeof sync) ? DISC_AUDIO : DISC_DATA;
    memset(out, 0, DISC_SECTOR);
    return DISC_NONE;
}
