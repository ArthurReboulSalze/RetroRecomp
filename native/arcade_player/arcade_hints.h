/* What the player's own game teaches the next conversion (F12, native/runtime_feedback.h): the places a processor ran an instruction without a native step. The same
 * rows as ArcadeBoard.write_observed, in the private file beside the game, and only those a conversion reads back. MIT, Retro-Recomp.
 *
 * Every machine on the arcade player writes this one format, « arcade places ». Its three numbers are the Capcom boards' in the Capcom boards' files: a kind number
 * belongs to its machine's own file, whose header names the machine (docs/ARCADE_PLAYER.md). `processor` is the index in ArcadeBoard.cpus.
 * The numbers are in arcade_board.h.
 *
 *   number                    address                  auxiliary                    bytes
 *   ARCADE_HINT_PLACE         offset in the region     processor << 24 | region     the instruction's words, high byte first
 *   ARCADE_HINT_ROM           offset in the ROM        processor << 24              one 0: the ROM is the player's (a banked sound ROM, a V60's program)
 *   ARCADE_HINT_SOUND_RAM     address                  processor << 24              the four bytes there
 *
 * A region whose ROM the conversion translates whole has no place here: its rows would teach nothing and put program bytes in a file. */
#ifndef ARCADE_HINTS_H
#define ARCADE_HINTS_H
#include <stdbool.h>

void arcade_hints_begin(bool diagnostics);      /* after arcade_start: a conversion's run always observes, a play when F12 says so */
void arcade_hints_frame(void);                  /* before a frame of the window: follows F12 */
void arcade_hints_side_effects(bool allowed);   /* hostkit.h side_effects: a match teaches nothing */
void arcade_hints_keep(void);                   /* at the end of a play, before the recorder writes its file */
#endif
