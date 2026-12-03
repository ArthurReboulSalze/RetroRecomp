/* Prints what native/disc_pack.c reads of a pack, for tools/disc_pack_selftest.py; never in a game. Original Retro-Recomp code: MIT.
 *     disc_pack_checks FILE|-     "-": the pack this executable holds */
#include <stdio.h>
#include <string.h>

#include "disc_pack.h"

int main(int argc, char **argv) {
    char error[128];
    if (argc != 2) return 2;
    RrDiscPack *pack = rr_disc_pack_open(strcmp(argv[1], "-") ? argv[1] : NULL, error, sizeof error);
    if (!pack) {
        printf("refused: %s\n", error);
        return 3;
    }
    for (int d = 0; d < rr_disc_pack_discs(pack); d++) {
        printf("disc %d tracks %d leadout %ld\n", d, rr_disc_pack_tracks(pack, d), (long)rr_disc_pack_leadout(pack, d));
        for (int t = 0; t < rr_disc_pack_tracks(pack, d); t++) {
            const RrDiscTrack *k = rr_disc_pack_track(pack, d, t);
            printf("track %u %u %u %ld %ld %ld %ld\n", k->number, k->kind, k->sector_bytes, (long)k->index0, (long)k->stored, (long)k->start, (long)k->length);
        }
        for (int32_t sector = -152; sector < rr_disc_pack_leadout(pack, d) + 2; sector++) {
            uint8_t data[2352];
            const RrDiscTrack *k;
            const int n = rr_disc_pack_read(pack, d, sector, data, &k);
            uint64_t hash = 0xcbf29ce484222325ull;
            for (int i = 0; i < n; i++) hash = (hash ^ data[i]) * 0x100000001b3ull;
            printf("%ld %u %d %016llx\n", (long)sector, k ? k->number : 0, n, (unsigned long long)(n > 0 ? hash : 0));
        }
    }
    if (rr_disc_pack_fault(pack)) printf("fault: %s\n", rr_disc_pack_fault(pack));
    rr_disc_pack_close(pack);
    return 0;
}
