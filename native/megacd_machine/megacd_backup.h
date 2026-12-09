/* The 8 KiB a Mega-CD keeps on its battery: one file per game beside it, and the empty memory a new game starts with (Retro-Recomp's own code, MIT). */
#ifndef RR_MEGACD_BACKUP_H
#define RR_MEGACD_BACKUP_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <wchar.h>

enum { RR_MEGACD_BACKUP_BYTES = 0x2000 };

/* An empty, formatted memory, as the console's BIOS leaves one: games refuse a memory that is not formatted, so the machine never starts with a blank one.
 * Checked by a game that wrote its save there (docs/MEGACD.md, "Saves"). */
void rr_megacd_backup_format(uint8_t memory[RR_MEGACD_BACKUP_BYTES]);

/* The file of the game, loaded into `memory` (the machine's own) once it is started; NULL: no file, nothing is ever written. Never a reason not to start. */
bool rr_megacd_backup_path(wchar_t *path, size_t capacity);
void rr_megacd_backup_open(const wchar_t *path, uint8_t *memory);
/* Writes the memory when it has been quiet for two seconds, or at once with force. False: this write failed (retried later). */
bool rr_megacd_backup_flush(uint64_t now_ms, bool force);
/* A multiplayer match that ended cleanly: the host's memory goes to its file once, the previous file kept as <file>.bak. */
bool rr_megacd_backup_commit(void);
/* 0 nothing to say; 1 an unusable file was set aside and the game started formatted; 2 it could not be, saving is off. */
unsigned rr_megacd_backup_notice(void);
#endif
