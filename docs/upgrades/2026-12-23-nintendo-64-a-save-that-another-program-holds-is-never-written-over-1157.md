## Nintendo 64: a save that another program holds is never written over (1.15.7)

A backup, a synchronisation or an antivirus can hold a game's save file at the moment the game starts. A Nintendo 64 game then took it for « no save », and
replaced the player's file the next time it saved. The same rule as [the computers'](UPGRADES.md#the-computers-a-save-that-another-program-holds-is-never-written-over-1157)
now covers its one save file, `saves.bin`: the cartridge's EEPROM, SRAM or Flash and the four controller paks.

- **Held at the start:** the file is tried again for two seconds. Still held, it is left alone until the game is closed: the game plays without its save, writes nothing over the
  file, and says « Save file in use elsewhere: nothing is saved » at the start and at each save. Start the game again once the other program has let the file go, and
  the save is there.
- **A file of another size** was left alone when it was smaller than expected, but replaced when it was larger. Now neither is loaded nor replaced: both are set aside whole
  ([a file cut short is set aside](UPGRADES.md#saves-a-file-cut-short-is-set-aside-and-the-save-before-a-match-stays-until-the-new-one-is-written-1157)).
- **The end of a match**, on the host's PC: a file that is held, or that has another size by then, is not replaced, and the game says « Save not updated ». A guest is told
  nothing of its own save.
- **Nothing else changes:** the file, its place, its format and what a game does with a free one. « Resume last session » is not offered on the Nintendo 64.

**What moves:** the Nintendo 64's **game and host stamps**.

**Proof:** `tests/test_n64_held_saves.py` runs the player's own functions on a file held without sharing, on one let go after 0.6 seconds, and on files of four other sizes, with every kind of
save in it; the code of before fails it. `tools/n64_sticks_selftest.py` checks the notice in the kit's real loop.
Then real games, run without a window by `tools/n64_saves_check.py`, their save held at the start and let go while they play: F-Zero X converted before replaces the file, and a file
one byte too long too; Super Mario 64 converted now leaves both as they were, and plays on its save once the file is free. The notice was not looked at on a screen, and no match was played.
