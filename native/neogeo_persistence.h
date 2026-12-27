/* Ordinary MVS saves, separate from frame snapshots. Original work: MIT. */
#ifndef RR_NEOGEO_PERSISTENCE_H
#define RR_NEOGEO_PERSISTENCE_H
#include <stdbool.h>
#include <stddef.h>
#include <stdio.h>
#include <wchar.h>
bool rr_ng_persist_begin(bool enabled);
/* The file was there at the start and could not be read (native/save_read.h, two seconds of tries), or not be set aside: this run writes nothing over it. */
bool rr_ng_persist_held(void);
/* The file was there and is damaged, or another game's: set aside whole (native/save_set_aside.h), and the game saves again. */
bool rr_ng_persist_aside(void);
void rr_ng_persist_activity(bool active);
void rr_ng_persist_after_state(void);
bool rr_ng_persist_close(void);
/* Multiplayer: false for a guest (it plays on the loaded save and writes nothing) and for silent frames. */
void rr_ng_persist_writes(bool allowed);
/* Multiplayer (session ABI 8): this PC's save image (NULL out: only its size), and the host's, put in memory only. */
size_t rr_ng_session_save(void *out,size_t capacity);
bool rr_ng_session_save_put(const void *in,size_t size);
/* The host, at a clean end of a match: the in-memory save to its own file, atomically, the previous file kept as .bak. */
bool rr_ng_session_save_commit(void);
bool rr_ng_persist_path(wchar_t *path,size_t capacity);
void rr_ng_persist_report(FILE *file);
#endif
