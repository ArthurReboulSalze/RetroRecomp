/* The disc of a game, from the common pack (native/disc_pack.h), as the Mega-CD's drive sees it: a table of the tracks and raw sectors of 2,352 bytes
 * (Retro-Recomp's own code, MIT). */
#ifndef RR_MEGACD_DISC_H
#define RR_MEGACD_DISC_H
#include "segacd.h"
#include "disc_pack.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef struct { RrDiscPack *pack; int disc; SegaCDTOC toc; } RrMegaCdDisc;

/* The table of a disc of the pack. 0 and a reason when the drive cannot mount it. */
int rr_megacd_disc_open(RrMegaCdDisc *disc, RrDiscPack *pack, int number, char *error, size_t size);
/* One raw sector (the engine's SegaCDReadSector, `user` is the RrMegaCdDisc). 0 on a read error only: a gap the dump left out is an empty sector of its track. */
int rr_megacd_disc_read(void *user, int32_t lba, uint8_t raw[2352]);

#ifdef __cplusplus
}
#endif
#endif
