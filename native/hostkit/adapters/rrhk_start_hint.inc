/* The one hint a computer says when its game starts (« Start-up reminders »): the keys that change the disk, or the keys the first page of most games
 * asks for. Included by an adapter after rrhk_computer.inc; the words are the adapter's own (hostkit/words). Original Retro-Recomp code, MIT. */
#include "hostkit/hostkit_internal.h"      /* rrhk_start_help: read only */
static bool rrc_start_told;      /* said, or given way to a notice worth more (rrc_save_held_notice) */
/* The first hint asked for is said, no other after it. `reminder`: one that the option « Start-up reminders » silences. `text` is translated. */
static void rrc_start_hint(const char *text, bool reminder) {
   if (rrc_start_told || !ca.windowed) return;
   rrc_start_told = true;
   if (!reminder || rrhk_start_help()) rrhk_notice(text, 8000);
}
