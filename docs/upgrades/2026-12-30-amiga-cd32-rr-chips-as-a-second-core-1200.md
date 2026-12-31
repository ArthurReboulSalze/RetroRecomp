## Amiga CD32: RR-Chips as a second core (1.20.0)

- **An Amiga CD32 disc can be converted with RR-Chips**, sanviler's Amiga chips, beside vAmiga: on the machine's Options page, with `--cd32-core chips`, or « Reconvert with RR-Chips… » on one game. It is experimental.
  vAmiga stays what a new disc gets, and no game changes core by itself ([AMIGA_CD32.md](AMIGA_CD32.md#a-second-core-rr-chips)).
- The console's own parts (Akiko, the CD drive and its sound, the saves, the window and the pads) are the same as with vAmiga. A game's saves are the same file for both cores; its quick states are each core's own, in a file of its own.
  « Resume last session » compares the saves at every start: a save made on the other core is never replaced by an older session. When the save file cannot be written as the game closes (the disk is full, another program holds the file), the
  game's log says so, and the last session, which holds the newer saves, still resumes at the next start and writes them. The card of « Reconvert with… » says that the last session starts anew.
- Once a disc's game is made, its build folder is removed on this core too, and « Free space » lists the ones that are left; the other core's project of the same disc stays.
- The conversion ends with the same routes on both cores and says in how many frames they differ.
- **What moves:** the game and host stamps of the Amiga CD32 and of the Commodore CDTV (the part of the machine that both cores share is in a file of its own now; the pictures, the memory, the registers and the sound are the same as before),
  and those of the Amiga 500's and 1200's RR-Chips games (the chips can have another board beside them, and real CD32 and CDTV games corrected them in four places: how the CIAs' area answers (a read that no CIA answers; on the Amiga 1200, words and longs, read or written, since its two CIAs share one 16-bit word and were taken for 8-bit chips), a 60 Hz line that VPOSW cuts short, a write to the clock's area, FMODE changed in the middle of a line). The Amiga 500's and 1200's vAmiga games do not move.
  A quick state or a last session of a CD32 or CDTV game made before this change, on vAmiga too, is refused by the game made again; its saves stay. No release had these two machines.
