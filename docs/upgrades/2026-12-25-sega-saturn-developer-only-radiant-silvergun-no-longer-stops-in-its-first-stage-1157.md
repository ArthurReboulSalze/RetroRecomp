## Sega Saturn, developer-only: Radiant Silvergun no longer stops in its first stage (1.15.7)

- Radiant Silvergun (Japan) stayed on "PLEASE WAIT" for ever when Start was pressed in its first scene. It reads, in the interrupt that ends the
  vertical blank, whether the sprite chip has finished its drawing, and asks for the next picture only then. The engine had already changed the
  picture and begun the next drawing at that very moment, so the answer was always "not finished".
- The sprite chip (VDP1) now changes its picture at the first horizontal blank after the vertical blank, in every mode (patch 37): 320 or 352 dots
  into the first line, the moment the engine's own raster gives, so a program woken by the horizontal blank sees the new picture. Before, only a
  change asked for by the program waited. The source is Sega's VDP1 User's Manual (ST-013-R3), 4.2: the change mode is to be written right
  after the vertical-blank-out interrupt and left alone from the first horizontal blank after it until the next. Where the change falls between
  those two is not in the manual: the first one is our reading. An erase during the vertical blank still stops with the blank.
- **A drawing the program asks for in that first line** (PTMR 1) while a change is due begins at the change, in the new picture.
  To the letter of the manual (4.3) it would begin at once, in the picture about to be shown, and be cut there. Power Slave asks for the change
  and starts its drawing about 1,100 clocks later, in some scenes a hundred clocks before the horizontal blank: 443 drawings in 2,400 fields.
  This is an assumption, not something seen on a console: such drawings are counted, said in the conversion's log and kept in the report
  (`hardware_assumptions`). With no change due, the drawing begins at once.
- These two assumptions, the moment of the change and the drawing that waits for it, depend on each other: a change anywhere from
  about 93 to 1,165 clocks after the vertical blank would explain Power Slave with no waiting at all. Only a console can settle it.
- A drawing that ends just before the change keeps its end and its interrupt, however late the board comes to it.
- The same game stopped in its first stage: its arctangent of 0 by 0 reads the address 8606A3A2, which the SH-2's manual reserves (SH7604, table
  7.3, H'80000000 to H'BFFFFFFF). Such a read by a processor now gives 0 and the game goes on (patch 38). **The 0 is an assumption**: what a console
  answers is not known. Every such read is counted for the whole run, whatever quick state is loaded, said in the conversion's log and
  kept in the report beside the hardware fidelity (`hardware_assumptions` too), which stays "not validated".
- A write there, a transfer by a DMA controller and code fetched from there still stop the game: no game is known to need them.
- Checked on two routes, with and without Start pressed in the first scene, as far as "GAME OVER": the ship is lost at the first stage's boss on
  both, so nobody has finished the stage yet. Six other games were played before and after, 2,400 fields in native code. Guardian Heroes,
  Sonic R, Panzer Dragoon II and Alpha 2 show the same pictures. Four of Sega Rally's 150 kept pictures differ by 40 to 91 dots. Two scenes
  of Power Slave show the same pictures three fields later: the game misses one of its own deadlines there by a few clocks.
- In the slow reference machine, a few steps of Sega Rally's fades come one field earlier, together with the sprites. MAME 0.289 shows the same
  colours, but the sprites and the fade in alternate fields, as this engine did before. It cannot settle it: it changes the picture at the
  start of the vertical blank, not where the manual puts it.
- **What moves:** the Sega Saturn's stamp only, a machine offered to nobody yet. Its preparation runs are made again, because the change of
  picture is part of what they record. Quick states of earlier Saturn builds are refused, cleanly.
