/* A « last session » (hostkit/shell/rrhk_resume.inc) that may no longer be resumed because the game's saves are newer than it: moved out of the way, never
 * thrown away. Header-only, over platform_io. Original Retro-Recomp code, MIT. */
#ifndef RR_LAST_SESSION_H
#define RR_LAST_SESSION_H
#include <stdbool.h>
#include <stdio.h>
#include <sys/stat.h>
#include <time.h>
#include <wchar.h>
#include "platform_io.h"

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
        return true;
    }
    return false;
}
#endif
