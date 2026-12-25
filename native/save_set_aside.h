/* A save file a game cannot use, set aside under another name: the one rule of every machine (the PlayStation's memory card first,
 * then the computers' disks and the saves of the other machines; cart_save.c keeps its own copy, with identical results). Original RetroRecomp code: MIT. */
#ifndef RR_SAVE_SET_ASIDE_H
#define RR_SAVE_SET_ASIDE_H
#include <stdbool.h>
#include <wchar.h>

/* Moves `file` to "<file>.unusable-N", the first N from 1 to 99 that is free. Never deletes it, and never replaces a file already
 * set aside: with all 99 names taken, or when the move fails, it returns false and the file stays where it is. */
#ifdef __cplusplus
extern "C"
#endif
bool rr_save_set_aside(const wchar_t *file);
#endif
