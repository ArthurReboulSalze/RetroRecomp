## Sega Saturn, developer-only: Radiant Silvergun no longer stops in its first stage (1.15.7)

- Radiant Silvergun (Japan) stayed on "PLEASE WAIT" for ever when Start was pressed in its first scene. It reads, in the interrupt that ends the
  vertical blank, whether the sprite chip has finished its drawing, and asks for the next picture only then. The engine had already changed the
  picture and begun the next drawing at that very moment, so the answer was always "not finished".
- The sprite chip (VDP1) now changes its picture at the first horizontal blank after the vertical blank, in every mode (patch 37). Before, only a
  change asked for by the program waited until then. The source is Sega's VDP1 User's Manual (ST-013-R3), 4.2: the change mode is to be written right
  after the vertical-blank-out interrupt and left alone from the first horizontal blank after it until the next. The exact dot inside that line
  is not in the manual. An erase during the vertical blank still stops with the blank.
- The same game stopped in its first stage: its arctangent of 0 by 0 reads the address 8606A3A2, which the SH-2's manual reserves (SH7604, table
  7.3, H'80000000 to H'BFFFFFFF). Such a read by a processor now gives 0 and the game goes on (patch 38). **The 0 is an assumption**: what a console
  answers is not known. Every such read is counted, said in the conversion's log and kept in the report beside the hardware fidelity
  (`hardware_assumptions`), which stays "not validated".
- A write there, a transfer by a DMA controller and code fetched from there still stop the game: no game is known to need them.
- Checked on two routes, with and without Start pressed in the first scene, as far as "GAME OVER": the ship is lost at the first stage's boss on
  both, so nobody has finished the stage yet. Six other games were played before and after. Their pictures are the same, but for a few steps of
  fades that come one field earlier in Sega Rally and Power Slave, and a few hundred dots of Sega Rally's demonstration race in its native build.
- **What moves:** the Sega Saturn's stamp only, a machine offered to nobody yet. Its preparation runs are made again, because the change of
  picture is part of what they record. Quick states of earlier Saturn builds are refused, cleanly.
