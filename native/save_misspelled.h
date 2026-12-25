/* A cartridge's save that a game made before 1.15.7 left in a misspelled folder (Windows). MIT, Retro-Recomp.
 *
 * Those games gave their save's UTF-8 path to calls that read it in the PC's own code page: in a folder « Été » the save went to « Ã‰tÃ© », beside it,
 * and was found there again. The manifest of a game now makes its narrow calls UTF-8 (retrorecomp/metadata.py), so the save is looked for in the right
 * folder: when none is there, the misspelled one is copied to it, whole or not at all. The original is never moved, changed or deleted, a save that is
 * there is never replaced, and a path in ASCII, which never had two spellings, is left at once.
 *
 * On a Windows that ignores that line of the manifest (before version 1903 of Windows 10) the game still reads and writes the misspelled file: nothing is
 * copied, or the copy, older from that day on, would be the one a later Windows finds. Elsewhere than on Windows, nothing at all.
 *
 * Header-only, C and C++, after platform_io.h; for the machines that had the defect (the Game Boy's and the Game Boy Advance's cartridge saves). */
#ifndef RR_SAVE_MISSPELLED_H
#define RR_SAVE_MISSPELLED_H
#include <errno.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <wchar.h>
#include "platform_io.h"

#ifdef _WIN32
/* `path`, a full path, as a narrow call read its UTF-8 bytes in the code page `page`; false: they were no text there (no such call ever worked), or
 * the two spellings are one. */
static inline bool rr_save_misspelled(const wchar_t *path, unsigned page, wchar_t *out, size_t cap)
{
    const size_t room = 4 * wcslen(path) + 1;
    char *bytes = page && page != CP_UTF8 ? (char *)malloc(room) : NULL;
    const bool read = bytes && rr_to_utf8(path, bytes, room) && MultiByteToWideChar(page, MB_ERR_INVALID_CHARS, bytes, -1, out, (int)cap) != 0;
    free(bytes);
    return read && wcscmp(path, out) != 0;
}

/* No save at `path`: the misspelled one is copied there. False: there is one and it could not be copied (another program holds it, the right folder
 * refuses files); the caller treats the save as one that cannot be read, so that no new one hides it. */
static inline bool rr_save_recover_page(const wchar_t *path, unsigned page)
{
    enum { CAP = 32768 };
    const wchar_t *c = path;
    while (*c && *c < 128) c++;
    if (!*c || rr_exists(path)) return true;
    wchar_t *from = (wchar_t *)malloc(2 * CAP * sizeof *from), *staged = from ? from + CAP : NULL;
    bool ok = true;
    if (from && rr_save_misspelled(path, page, from, CAP)) {
        const DWORD kind = GetFileAttributesW(from);
        if (kind != INVALID_FILE_ATTRIBUTES && !(kind & FILE_ATTRIBUTE_DIRECTORY)) {
            for (const wchar_t *p = path; (p = wcspbrk(p, L"\\/")) != NULL; p++) {        /* the folders of the first save */
                if (p == path) continue;
                rr_wide_copy(staged, CAP, path);
                staged[p - path] = 0;
                if (!rr_exists(staged)) rr_mkdir(staged);
            }
            ok = swprintf(staged, CAP, L"%ls.%lu.tmp", path, rr_process_id()) > 0 && CopyFileW(from, staged, FALSE);
            if (ok) {
                SetFileAttributesW(staged, FILE_ATTRIBUTE_NORMAL);                      /* a read-only original does not make a save that cannot be written */
                ok = MoveFileExW(staged, path, MOVEFILE_WRITE_THROUGH) || rr_exists(path);     /* never over a save that came meanwhile */
                if (rr_exists(staged)) rr_remove(staged);
            }
            fprintf(stderr, ok ? "[host] a save left in a misspelled folder by an earlier version was copied to the game's folder\n"
                               : "[host] a save left in a misspelled folder by an earlier version could not be copied to the game's folder\n");
        }
    }
    free(from);
    return ok;
}
static inline bool rr_save_recover(const wchar_t *path) { return GetACP() != CP_UTF8 || rr_save_recover_page(path, rr_system_code_page()); }
#else
static inline bool rr_save_recover(const wchar_t *path) { (void)path; return true; }
#endif

/* A save opened for reading by its UTF-8 path, once recovered. The errno (and on Windows the last error) of a file that is not there are kept for the
 * caller, who tells « no save » by them (save_read.h). */
static inline FILE *rr_save_open_recovered(const char *path)
{
    FILE *file = fopen(path, "rb");
#ifdef _WIN32
    if (file || errno != ENOENT) return file;
    const DWORD why = GetLastError();
    wchar_t wide[4096];
    if (rr_from_utf8(path, wide, 4096)) {
        if (!rr_save_recover(wide)) { errno = EACCES; return NULL; }
        if (rr_exists(wide)) return fopen(path, "rb");
    }
    errno = ENOENT;
    SetLastError(why);
#endif
    return file;
}
#endif
