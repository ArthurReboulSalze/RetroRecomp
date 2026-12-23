/* The notice of a save that another program holds (native/save_read.h), one text for the machines that keep what a game wrote on its disks.
 * Included by an adapter after rrhk_computer.inc, whose word table (hostkit/words) carries the sentence. Original Retro-Recomp code, MIT.
 *
 * `refused` counts the times the player is to be told: true when one was new, so that a lesser notice of the start gives way. */
static bool rrc_save_held_notice(unsigned refused) {
   static unsigned told;
   if (refused == told) return false;
   told = refused;
   if (ca.windowed) rrhk_notice(rr_tr("Save file in use elsewhere: nothing is saved"), 12000);
   return true;
}
