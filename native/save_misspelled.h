/* A cartridge's save that a game made before 1.15.7 left in a misspelled folder (Windows). MIT, Retro-Recomp.
 *
 * Those games gave their save's UTF-8 path to calls that read it in the PC's own code page: in a folder « Été » the save went to « Ã‰tÃ© », beside it,
 * and was found there again. The manifest of a game now makes its narrow calls UTF-8 (retrorecomp/metadata.py), so the save is looked for in the right
 * folder. The two places are compared once:
 *   - no save in the right place: the misspelled one is copied there, whole or not at all;
 *   - one in both, the misspelled one newer: the one that was there is kept as « <save>.older-1 » (-2..., the first free name; not .bak, which the end
 *     of a match writes over) and the newer one is copied in. Older or of the same age, or the same bytes: the right place stays as it is.
 * Then an empty file « <misspelled save>.copied » beside the original says that it is settled, and nothing looks there again: a save that the player
 * deletes stays deleted. The original is never moved, changed or deleted. Where that empty file cannot be written, the game starts all the same and
 * the two places are compared again at its next start: a save deleted from the right place then comes back.
 * The ages are the files' dates: a program that gives a copy the date of the day makes an old save look new.
 *
 * A path in ASCII, which never had two spellings, is left at once. On a Windows that ignores that line of the manifest (before version 1903 of Windows
 * 10) the game still reads and writes the misspelled file: nothing is copied, or the copy, older from that day on, would be the one a later Windows
 * finds. A machine that opens its save by its wide path does so on every Windows: it asks rr_save_recover_wide. Elsewhere than on Windows, nothing at all.
 *
 * Header-only, C and C++, after platform_io.h; for the cartridge saves that can be there (its owners: retrorecomp/stamp_inputs.py). */
#ifndef RR_SAVE_MISSPELLED_H
#define RR_SAVE_MISSPELLED_H
#include <errno.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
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

/* The same bytes: 1; others: 0; one of them cannot be read now: -1. */
static inline int rr_save_same_bytes(const wchar_t *a, const wchar_t *b)
{
    FILE *x = rr_fopen(a, L"rb"), *y = rr_fopen(b, L"rb");
    int same = x && y ? 1 : -1;
    while (same == 1) {
        char one[4096], two[4096];
        const size_t n = fread(one, 1, sizeof one, x), m = fread(two, 1, sizeof two, y);
        if (ferror(x) || ferror(y)) same = -1;
        else if (n != m || memcmp(one, two, n)) same = 0;
        else if (n < sizeof one) break;
    }
    if (x) fclose(x);
    if (y) fclose(y);
    return same;
}

/* `from` copied to `path` through `staged`, on the disk before it takes its name; a save already there goes to a free name first. False: `path` is as
 * it was. */
static inline bool rr_save_copy_in(const wchar_t *from, const wchar_t *path, bool there, wchar_t *staged, wchar_t *older, size_t cap)
{
    if (swprintf(staged, cap, L"%ls.%lu.tmp", path, rr_process_id()) <= 0) return false;
    bool ok = CopyFileW(from, staged, FALSE) != 0;
    if (ok) SetFileAttributesW(staged, FILE_ATTRIBUTE_NORMAL);         /* a read-only original does not make a save that cannot be written */
    FILE *f = ok ? rr_fopen(staged, L"r+b") : NULL;
    ok = f && rr_flush_file(f);
    if (f && fclose(f)) ok = false;
    bool kept = false;
    for (int n = 1; ok && there && !kept && n < 100; n++)
        kept = swprintf(older, cap, L"%ls.older-%d", path, n) > 0 && MoveFileExW(path, older, MOVEFILE_WRITE_THROUGH);
    ok = ok && kept == there && MoveFileExW(staged, path, MOVEFILE_WRITE_THROUGH);       /* never over a save that came meanwhile */
    if (!ok && kept) MoveFileExW(older, path, MOVEFILE_WRITE_THROUGH);
    if (rr_exists(staged)) rr_remove(staged);
    return ok;
}

/* The question settled once, as told above. False: the misspelled save is wanted and could not be copied (another program holds one of the two, the
 * right folder refuses files); the caller treats the save as one that cannot be read, so that no new one hides it. */
static inline bool rr_save_recover_page(const wchar_t *path, unsigned page)
{
    enum { CAP = 32768 };
    if (!rr_beyond_ascii(path)) return true;
    wchar_t *from = (wchar_t *)malloc(4 * CAP * sizeof *from);
    if (!from) return true;
    wchar_t *mark = from + CAP, *staged = mark + CAP, *older = staged + CAP;
    WIN32_FILE_ATTRIBUTE_DATA wrong, right;
    bool ok = true;
    if (rr_save_misspelled(path, page, from, CAP) && GetFileAttributesExW(from, GetFileExInfoStandard, &wrong) &&
        !(wrong.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) && swprintf(mark, CAP, L"%ls.copied", from) > 0 && !rr_exists(mark)) {
        const bool there = GetFileAttributesExW(path, GetFileExInfoStandard, &right) != 0;
        bool wanted = !there;
        if (there && (wrong.nFileSizeLow || wrong.nFileSizeHigh) && CompareFileTime(&wrong.ftLastWriteTime, &right.ftLastWriteTime) > 0) {
            const int same = rr_save_same_bytes(from, path);
            ok = same >= 0;
            wanted = same == 0;
        }
        for (const wchar_t *p = path; wanted && !there && (p = wcspbrk(p, L"\\/")) != NULL; p++) {      /* the folders of the first save */
            if (p == path) continue;
            rr_wide_copy(staged, CAP, path);
            staged[p - path] = 0;
            if (!rr_exists(staged)) rr_mkdir(staged);
        }
        if (wanted) {
            ok = rr_save_copy_in(from, path, there, staged, older, CAP);
            fprintf(stderr, !ok ? "[host] a save left in a misspelled folder by an earlier version could not be copied to the game's folder\n" :
                    there ? "[host] a newer save left in a misspelled folder by an earlier version was copied to the game's folder; the one there is kept (.older-N)\n" :
                    "[host] a save left in a misspelled folder by an earlier version was copied to the game's folder\n");
        }
        if (ok) {
            const HANDLE file = CreateFileW(mark, GENERIC_WRITE, 0, NULL, CREATE_NEW, FILE_ATTRIBUTE_NORMAL, NULL);
            if (file != INVALID_HANDLE_VALUE) CloseHandle(file);
            else fprintf(stderr, "[host] the misspelled folder refuses files: its save will be looked at again at the next start\n");
        }
    }
    free(from);
    return ok;
}
static inline bool rr_save_recover_wide(const wchar_t *path) { return rr_save_recover_page(path, rr_system_code_page()); }
static inline bool rr_save_recover(const wchar_t *path) { return GetACP() != CP_UTF8 || rr_save_recover_wide(path); }
#else
static inline bool rr_save_recover_wide(const wchar_t *path) { (void)path; return true; }
static inline bool rr_save_recover(const wchar_t *path) { (void)path; return true; }
#endif

/* A save opened for reading by its UTF-8 path, once recovered. One that could not be is no missing file: errno is not ENOENT (save_read.h). */
static inline FILE *rr_save_open_recovered(const char *path)
{
#ifdef _WIN32
    wchar_t wide[4096];
    if (rr_from_utf8(path, wide, 4096) && !rr_save_recover(wide)) { errno = EACCES; return NULL; }
#endif
    return fopen(path, "rb");
}
#endif
