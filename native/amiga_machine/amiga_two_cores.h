/* A game of the Amiga 500 or the Amiga 1200 may be made on two cores (vAmiga and native/amiga_chips), each with quick states of its own. The files the
 * game saves are the same for both: they are the game's. Original Retro-Recomp code, MIT. */
#ifndef RR_AMIGA_TWO_CORES_H
#define RR_AMIGA_TWO_CORES_H
#include <stdbool.h>
#include <stdio.h>
#include <sys/stat.h>
#include <time.h>
#include "platform_io.h"

/* The date a session was left, as its set aside file carries it; the present one when the file's cannot be read. */
static void rr_amiga_session_date(const wchar_t *last, const char *utf8, char *out, size_t size) {
   time_t when = time(NULL);
   const struct tm *t;
#ifdef _WIN32
   struct _stat64 info;
   (void)utf8;
   if (_wstat64(last, &info) == 0) when = info.st_mtime;
#else
   struct stat info;
   (void)last;
   if (stat(utf8, &info) == 0) when = info.st_mtime;
#endif
   t = localtime(&when);
   if (!t || !strftime(out, size, "%Y%m%d-%H%M%S", t)) snprintf(out, size, "undated");
}

/* A save is never lost. A « last session » (hostkit/shell/rrhk_resume.inc) brings back a game that has the saves of its time in memory and may write them
 * again, so it may be resumed only by the start that comes just after it. The kit sees to that for one state file only: the other core's (`other`, its
 * state file in `folder`) is moved out of the way here, to `<other>.last.<date it was left>.old`: nothing is thrown away, a session set aside before keeps its place.
 * Asked before this run can save anything, and once more when it closes, for a session the other program left meanwhile. A file that cannot be moved is
 * given the empty mark, which matches no save (the kit of this release sets it aside at the next start), and where no mark can be written either it goes: the save is
 * worth more. 0: no session there; 1: none can be resumed any more; -1: it is still there. */
static int rr_amiga_other_session(const char *folder, const char *other) {
   char path[4096], date[32];
   wchar_t last[4096], to[4096];
   FILE *f;
   const int n = snprintf(path, sizeof path, "%s/%s.last", folder, other);
   if (n < 0 || (size_t)n + sizeof date + 16 > sizeof path || !rr_from_utf8(path, last, 4096)) return -1;
   if (!rr_exists(last)) return 0;
   rr_amiga_session_date(last, path, date, sizeof date);
   for (int copy = 1; copy < 100; copy++) {
      if (copy == 1) snprintf(path + n, sizeof path - (size_t)n, ".%s.old", date);
      else snprintf(path + n, sizeof path - (size_t)n, ".%s-%d.old", date, copy);
      if (!rr_from_utf8(path, to, 4096)) break;
      if (rr_exists(to)) continue;
      if (!rr_replace(last, to)) break;
      snprintf(path + n, sizeof path - (size_t)n, ".save");         /* the mark of a session that is gone */
      if (rr_from_utf8(path, to, 4096)) rr_remove(to);
      return 1;
   }
   snprintf(path + n, sizeof path - (size_t)n, ".save");
   if (rr_from_utf8(path, to, 4096) && (f = rr_fopen(to, L"wb")) != NULL && fclose(f) == 0) return 1;
   rr_remove(last);
   return rr_exists(last) ? -1 : 1;
}

/* Whether `state` in `folder` has a last session. */
static bool rr_amiga_has_session(const char *folder, const char *state) {
   char path[4096];
   wchar_t last[4096];
   const int n = snprintf(path, sizeof path, "%s/%s.last", folder, state);
   return n > 0 && (size_t)n < sizeof path && rr_from_utf8(path, last, 4096) && rr_exists(last);
}
#endif
