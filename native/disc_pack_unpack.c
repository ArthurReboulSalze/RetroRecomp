/* The sectors of a game's disc pack written out again, for the take-back of an original from its own export (Retro-Recomp's own code, MIT;
 * retrorecomp/disc_unpack.py). The converter's helper around the game's own reader (disc_pack.c): nothing of it goes into a game.
 *
 *     disc_pack_unpack            the path of the game on the first line of its input, UTF-8
 *
 * In its working directory, one file per track of the first disc, "1.bin", "2.bin"...: every sector the pack holds of the track, from the first
 * stored one, each as long as the track's sectors. It fails, saying why, on a pack of several discs, a damaged one or a full disk. */
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "disc_pack.h"

static int fail(const char *why)
{
    fprintf(stderr, "%s\n", why);
    return 1;
}

int main(void)
{
    static char path[32768];
    static uint8_t sector[2352];
    char error[512] = "";
    if (!fgets(path, sizeof path, stdin)) return fail("no path was given");
    path[strcspn(path, "\r\n")] = 0;
    RrDiscPack *pack = rr_disc_pack_open(path, error, sizeof error);
    if (!pack) return fail(error);
    if (rr_disc_pack_discs(pack) != 1) return fail("more than one disc");
    for (int n = 0; n < rr_disc_pack_tracks(pack, 0); n++) {
        const RrDiscTrack *track = rr_disc_pack_track(pack, 0, n);
        char name[16];
        snprintf(name, sizeof name, "%d.bin", n + 1);
        FILE *out = fopen(name, "wb");
        if (!out) return fail("a track's file cannot be made");
        for (int32_t at = track->stored; at < track->start + track->length; at++) {
            const int bytes = rr_disc_pack_read(pack, 0, at, sector, NULL);
            if (bytes != (int)track->sector_bytes) return fail(rr_disc_pack_fault(pack) ? rr_disc_pack_fault(pack) : "a sector is missing");
            if (fwrite(sector, 1, (size_t)bytes, out) != (size_t)bytes) return fail("a track's file cannot be written");
        }
        if (fclose(out)) return fail("a track's file cannot be written");
    }
    rr_disc_pack_close(pack);
    return 0;
}
