/* The empty backup memory of a Mega-CD (Retro-Recomp's own code, MIT). See megacd_backup.h. */
#include "megacd_backup.h"
#include <string.h>

/* The last 64 bytes describe the volume: its name (eleven times "_"), then the free blocks of 64 bytes and the files, four times each, then the two
 * marks of the format. Read from memories the console's own BIOS and games had written; 125 of the 128 blocks are free when there is no file. */
void rr_megacd_backup_format(uint8_t memory[RR_MEGACD_BACKUP_BYTES])
{
    uint8_t *volume = memory + RR_MEGACD_BACKUP_BYTES - 64;
    const unsigned blocks = RR_MEGACD_BACKUP_BYTES / 64 - 3;
    memset(memory, 0, RR_MEGACD_BACKUP_BYTES);
    memset(volume, '_', 11);
    volume[15] = 0x40;
    for (int n = 0; n < 4; ++n) volume[17 + 2 * n] = (uint8_t)blocks;
    memcpy(volume + 32, "SEGA_CD_ROM", 11);
    volume[44] = 1;
    memcpy(volume + 48, "RAM_CARTRIDGE___", 16);
}
