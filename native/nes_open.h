/* The NES's files by a UTF-8 path. The engine (nesrecomp) keeps its paths as char strings and opens them with fopen, which Windows reads in the
 * PC's own code page: a folder named « Été » was not found, and the cartridge's save was never written. On Windows the path goes to the wide
 * calls of platform_io.h; elsewhere it goes to the calls it always went to. Host only: no part of the machine's state. Used by the text that
 * retrorecomp/nes_runtime.py (cyc_host.c, cyc_save.inc) and nes_machine.py (the RAM trace, the pictures) stage. */
#ifndef RR_NES_OPEN_H
#define RR_NES_OPEN_H
#include "platform_io.h"
#ifdef _WIN32
#include <fcntl.h>
#include <stdlib.h>
#include <sys/stat.h>
/* A path that is not valid UTF-8, or too long to be one, is no missing file: errno is not ENOENT, and a save is then left alone (save_read.h). */
static inline FILE *rr_nes_fopen(const char *path, const char *mode)
{
    wchar_t wide[32768], how[8];
    if (rr_from_utf8(path, wide, 32768) && rr_from_utf8(mode, how, 8)) return rr_fopen(wide, how);
    errno = EINVAL;
    return NULL;
}
/* A new file, refused (EEXIST) when the name is taken: the engine's temporary save. */
static inline int rr_nes_create(const char *path)
{
    wchar_t wide[32768];
    if (rr_from_utf8(path, wide, 32768)) return _wopen(wide, _O_WRONLY | _O_CREAT | _O_EXCL | _O_BINARY, _S_IREAD | _S_IWRITE);
    errno = EINVAL;
    return -1;
}
static inline int rr_nes_replace(const char *staged, const char *path)
{
    wchar_t from[32768], to[32768];
    return rr_from_utf8(staged, from, 32768) && rr_from_utf8(path, to, 32768) && rr_replace(from, to);
}
static inline void rr_nes_remove(const char *path)
{
    wchar_t wide[32768];
    if (rr_from_utf8(path, wide, 32768)) rr_remove(wide);
}
/* Two names of one file? As Windows compares names: whole paths, the case of every letter ignored. A path that cannot be read counts as the same. */
static inline int rr_nes_same_path(const char *a, const char *b)
{
    wchar_t wide[32768];
    wchar_t *x = rr_from_utf8(a, wide, 32768) ? _wfullpath(NULL, wide, 0) : NULL;
    wchar_t *y = rr_from_utf8(b, wide, 32768) ? _wfullpath(NULL, wide, 0) : NULL;
    const int same = !x || !y || CompareStringOrdinal(x, -1, y, -1, TRUE) == CSTR_EQUAL;
    free(x);
    free(y);
    return same;
}
#else
#define rr_nes_fopen fopen
#endif
#endif
