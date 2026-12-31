/* The notice of a save that another program holds (native/save_read.h), one text for the machines that keep what a game wrote on its disks.
 * Included by an adapter after rrhk_computer.inc, whose word table (hostkit/words) carries the sentence. Original Retro-Recomp code, MIT.
 *
 * `refused` counts the times the player is to be told: true when one was new, so that a lesser notice of the start gives way. A match's guest is told
 * nothing: it plays on the host's save, and its own is neither read into the match nor written. `whole`: this machine's states hold all that its save
 * files hold, and it gives their image outside a match (session_save); false where they hold the disk in the drive alone and the game has others, and on
 * the Amiga, which gives that image in a match only (rrhk_save_held). */
static bool rrc_save_held_notice(unsigned refused, bool whole) {
   static unsigned told;
   if (!refused || rrhk_session_waiting() || rrhk_session_guest()) return false;
   rrhk_save_held(whole);      /* « Resume last session » would bring the disks without the save back over it at the next start */
   if (refused == told) return false;
   told = refused;
   if (ca.windowed) rrhk_notice(rr_tr("Save file in use elsewhere: nothing is saved"), 12000);
   return true;
}
/* RrhkMachine.save_notice of these machines: the file was not one the game can use and was set aside; the game saves again. */
static inline unsigned rrc_save_aside_notice(bool aside) { return aside ? RRHK_SAVE_ASIDE : 0; }
/* The same, and a save that could not be written (RrSaveHold.failed), which says more. */
static inline unsigned rrc_save_state_notice(bool failed, bool aside) { return failed ? RRHK_SAVE_FAILED : rrc_save_aside_notice(aside); }
