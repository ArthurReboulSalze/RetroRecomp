/* A game of the Amiga 500 or the Amiga 1200 may be made on two cores (vAmiga and native/amiga_chips), each with quick states of its own. The files the
 * game saves are the same for both: they are the game's. Original Retro-Recomp code, MIT. */
#ifndef RR_AMIGA_TWO_CORES_H
#define RR_AMIGA_TWO_CORES_H
#include <stdbool.h>
#include <stdio.h>
#include "platform_io.h"

/* A save is never lost. A « last session » (hostkit/shell/rrhk_resume.inc) brings back the saves it held, so it may be resumed only by the start that comes
 * just after it; the kit removes it at any other start, but knows the last session of one state file only. Before this run can save anything, the
 * other core's (`other`, its state file in `folder`) is given the empty mark, which matches no save: its next start sets it aside (.last.old) and the game begins from
 * its saves as they are. Without the mark (a folder that refuses a new file) the session goes. True when nothing is left that could be resumed. */
static bool rr_amiga_other_session(const char *folder, const char *other) {
   char path[4096];
   wchar_t last[4096], mark[4096];
   FILE *f;
   int n = snprintf(path, sizeof path, "%s/%s.last", folder, other);
   if (n < 0 || (size_t)n + 6 > sizeof path || !rr_from_utf8(path, last, 4096)) return false;
   if (!rr_exists(last)) return true;
   snprintf(path + n, sizeof path - (size_t)n, ".save");
   if (rr_from_utf8(path, mark, 4096) && (f = rr_fopen(mark, L"wb")) != NULL && fclose(f) == 0) return true;
   rr_remove(last);
   return !rr_exists(last);
}
#endif
