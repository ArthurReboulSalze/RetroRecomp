/* What a cabinet keeps without power (ArcadeBoard.saves), between two runs of the game on this PC: one file a set, every piece in it by its name. Windowed play
 * only: a run without a window opens no file. The rules of the file (atomic write, two quiet seconds, an unusable file set aside, the previous one kept as
 * `.bak` by a match) are native/cart_save.c's, shared with the cartridge machines. MIT, Retro-Recomp.
 *
 * The memory is compared with what was written, so the writer needs no « changed » flag: a loaded quick state, a restart and a session are seen the same way. A
 * memory that the game changes at every frame is never quiet: it is written once a minute, and when the game closes. */
#ifndef ARCADE_SAVES_H
#define ARCADE_SAVES_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/* After arcade_start and before the first frame, with a window: the saved pieces are put in the board. `path` NULL: datas/saves beside the game. false: saving is off
 * for this run and the game plays on (no memory, a file that cannot be read, or one that could not be set aside). A set without saves: true. */
bool arcade_saves_begin(const wchar_t *path);
bool arcade_saves_fresh(void);                              /* the last begin found no file: the board's memory is its blank one (a first start) */
void arcade_saves_frame(uint64_t now_ms);                   /* after every frame the window ran; costs a comparison twice a second */
void arcade_saves_side_effects(bool allowed);               /* hostkit.h side_effects: off, nothing is written, at the close neither */
/* hostkit.h session_save, session_save_put and session_save_commit. The image is the content of the file: the host's on every seat, in memory. 0: the set keeps nothing. */
size_t arcade_saves_session(void *out, size_t capacity);
bool arcade_saves_session_put(const void *in, size_t size);
bool arcade_saves_commit(void);
bool arcade_saves_close(void);                              /* false: the last write failed, the file is the one of before */
unsigned arcade_saves_notice(void);                         /* 0 nothing to say; 1 an unusable file was set aside; 2 saving is off, the file there is untouched */
#endif
