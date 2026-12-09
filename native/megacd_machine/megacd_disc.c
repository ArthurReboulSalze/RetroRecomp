/* The disc of a game as the Mega-CD's drive sees it (Retro-Recomp's own code, MIT). See megacd_disc.h. */
#include "megacd_disc.h"
#include <stdio.h>
#include <string.h>

enum { LEAD_IN = -150 };                             /* the two seconds before track 1 exist on every disc */

/* A sector the dump holds as 2,048 bytes of data, or does not hold: its sync, its address, its mode and its EDC. The P and Q parity is left at zero: the
 * controller model never reads it. */
static void data_sector(uint8_t raw[2352], int32_t lba)
{
    const uint32_t msf = (uint32_t)(lba - LEAD_IN);
    const uint32_t field[3] = {msf / 4500, msf / 75 % 60, msf % 75};
    raw[0] = 0; memset(raw + 1, 0xff, 10); raw[11] = 0;
    for (int i = 0; i < 3; ++i) raw[12 + i] = (uint8_t)(field[i] / 10 << 4 | field[i] % 10);
    raw[15] = 1;
    uint32_t crc = 0;
    for (int i = 0; i < 2064; ++i) {
        crc ^= raw[i];
        for (int bit = 0; bit < 8; ++bit) crc = (crc >> 1) ^ ((crc & 1u) ? 0xd8018001u : 0u);
    }
    for (int i = 0; i < 4; ++i) raw[2064 + i] = (uint8_t)(crc >> (8 * i));
}

int rr_megacd_disc_open(RrMegaCdDisc *disc, RrDiscPack *pack, int number, char *error, size_t size)
{
    memset(disc, 0, sizeof *disc);
    const int count = rr_disc_pack_tracks(pack, number);
    if (count < 1 || count > 99) { snprintf(error, size, "a disc of %d tracks", count); return 0; }
    disc->pack = pack; disc->disc = number;
    disc->toc.count = (unsigned)count;
    disc->toc.leadout = rr_disc_pack_leadout(pack, number);
    for (int n = 0; n < count; ++n) {
        const RrDiscTrack *from = rr_disc_pack_track(pack, number, n);
        SegaCDTrack *to = &disc->toc.track[n];
        to->start = from->start;
        to->end = from->start + from->length;
        to->index00 = n ? disc->toc.track[n - 1].end : LEAD_IN;
        to->data = from->kind != RR_DISC_AUDIO;
    }
    if (disc->toc.track[0].start != 0 || disc->toc.track[count - 1].end != disc->toc.leadout) {
        snprintf(error, size, "the first track starts at sector %d and the last one ends at %d of %d", (int)disc->toc.track[0].start,
                 (int)disc->toc.track[count - 1].end, (int)disc->toc.leadout);
        return 0;
    }
    return 1;
}

int rr_megacd_disc_read(void *user, int32_t lba, uint8_t raw[2352])
{
    RrMegaCdDisc *disc = user;
    uint8_t stored[2352];
    if (lba < LEAD_IN || lba >= disc->toc.leadout) return 0;
    const int bytes = rr_disc_pack_read(disc->pack, disc->disc, lba, stored, NULL);
    if (bytes < 0) return 0;
    if (bytes == 2352) { memcpy(raw, stored, 2352); return 1; }
    memset(raw, 0, 2352);
    unsigned n = 0;
    while (n + 1 < disc->toc.count && lba >= disc->toc.track[n + 1].index00) ++n;
    if (disc->toc.track[n].data) {
        if (bytes == 2048) memcpy(raw + 16, stored, 2048);
        data_sector(raw, lba);
    }
    return bytes == 0 || bytes == 2048;              /* 2,336 bytes is a mode 2 dump, which no Mega-CD game uses */
}
