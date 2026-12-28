/* A « last session » (hostkit/shell/rrhk_resume.inc) that may no longer be resumed because the game's saves are newer than it: moved out of the way, never
 * overwritten by the next one: the RR_SESSIONS_KEPT most recent of a state file stay. Header-only, over platform_io. Original Retro-Recomp code, MIT. */
#ifndef RR_LAST_SESSION_H
#define RR_LAST_SESSION_H
#include <stdbool.h>
#include <stdio.h>
#include <sys/stat.h>
#include <time.h>
#include <wchar.h>
#include "platform_io.h"
#ifndef _WIN32
#include <dirent.h>
#endif
#define RR_SESSIONS_KEPT 5

/* The date the session was left, as the file set aside carries it; the present one when the file's cannot be read. */
static inline void rr_last_session_date(const wchar_t *last, wchar_t *out, size_t size) {
    time_t when = time(NULL);
    const struct tm *t;
#ifdef _WIN32
    struct _stat64 info;
    if (_wstat64(last, &info) == 0) when = info.st_mtime;
#else
    char path[4096];
    struct stat info;
    if (rr_to_utf8(last, path, sizeof path) && stat(path, &info) == 0) when = info.st_mtime;
#endif
    t = localtime(&when);
    if (!t || !wcsftime(out, size, L"%Y%m%d-%H%M%S", t)) swprintf(out, size, L"undated");
}

/* When the session `name` was left, from the name rr_last_session_aside gave it (`prefix`, a date, « .old »): larger for a later one; 0 for any other file. */
static inline unsigned long long rr_last_session_when(const wchar_t *name, const wchar_t *prefix) {
    const size_t n = wcslen(prefix);
    unsigned long long when = 0, copy = 1;
    if (wcsncmp(name, prefix, n) != 0) return 0;
    name += n;
    for (int i = 0; i < 15; ++i, ++name) {
        if (i == 8) { if (*name != L'-') return 0; continue; }
        if (*name < L'0' || *name > L'9') return 0;
        when = when * 10 + (unsigned)(*name - L'0');
    }
    if (*name == L'-') for (copy = 0, ++name; *name >= L'0' && *name <= L'9' && copy < 100; ++name) copy = copy * 10 + (unsigned)(*name - L'0');
    return wcscmp(name, L".old") == 0 ? when * 1000 + copy : 0;
}
/* The oldest sessions set aside for `last` leave until RR_SESSIONS_KEPT stay. Nothing but a file named by rr_last_session_aside is ever removed,
 * and never the one just set aside (`end`: what follows `last` in its name), whatever its date: a clock may have gone back. */
static inline void rr_last_session_trim(const wchar_t *last, const wchar_t *end) {
    static wchar_t folder[32768], path[32768], oldest[1024];
    wchar_t prefix[1024], kept[1024];
    size_t cut = wcslen(last);
    while (cut && last[cut - 1] != L'/' && last[cut - 1] != L'\\') --cut;
    if (rr_wide_copy(folder, 32768, last) != 0 || swprintf(prefix, 1024, L"%ls.", last + cut) < 0 || swprintf(kept, 1024, L"%ls%ls", last + cut, end) < 0) return;
    folder[cut] = 0;
    for (int turn = 0; turn < 200; ++turn) {
        unsigned long long first = 0, when;
        int count = 0;
#ifdef _WIN32
        WIN32_FIND_DATAW found;
        HANDLE list;
        if (rr_wide_copy(path, 32768, folder) != 0 || rr_wide_append(path, 32768, prefix) != 0 || rr_wide_append(path, 32768, L"*.old") != 0) return;
        list = FindFirstFileW(path, &found);
        if (list == INVALID_HANDLE_VALUE) return;
        do {
            const wchar_t *name = found.cFileName;
#else
        char where[4096];
        struct dirent *entry;
        DIR *list;
        if (!rr_to_utf8(cut ? folder : L".", where, sizeof where) || !(list = opendir(where))) return;
        while ((entry = readdir(list))) {
            wchar_t wide[1024];
            const wchar_t *name = rr_from_utf8(entry->d_name, wide, 1024) ? wide : L"";
#endif
            if (!(when = rr_last_session_when(name, prefix))) continue;
            ++count;
            if (wcscmp(name, kept) != 0 && (!first || when < first)) { first = when; rr_wide_copy(oldest, 1024, name); }
#ifdef _WIN32
        } while (FindNextFileW(list, &found));
        FindClose(list);
#else
        }
        closedir(list);
#endif
        if (count <= RR_SESSIONS_KEPT || rr_wide_copy(path, 32768, folder) != 0 || rr_wide_append(path, 32768, oldest) != 0) return;
        rr_remove(path);
        if (rr_exists(path)) return;                         /* held by another program: another time */
    }
}

/* `last` (<state file>.last) becomes <last>.<date it was left>.old; one set aside before keeps its place, and the mark beside a session that is gone goes.
 * False: it could not be moved, and is where it was. */
static inline bool rr_last_session_aside(const wchar_t *last) {
    static wchar_t to[32768];
    wchar_t date[32], end[64];
    rr_last_session_date(last, date, sizeof date / sizeof date[0]);
    for (int copy = 1; copy < 100; copy++) {
        if (copy == 1) swprintf(end, 64, L".%ls.old", date);
        else swprintf(end, 64, L".%ls-%d.old", date, copy);
        if (rr_wide_copy(to, 32768, last) != 0 || rr_wide_append(to, 32768, end) != 0) return false;
        if (rr_exists(to)) continue;
        if (!rr_replace(last, to)) return false;
        if (rr_wide_copy(to, 32768, last) == 0 && rr_wide_append(to, 32768, L".save") == 0) rr_remove(to);
        rr_last_session_trim(last, end);
        return true;
    }
    return false;
}
#endif
