## Saves: a file cut short is set aside, and the save before a match stays until the new one is written (1.15.7)

Rare cases left by the work on saves that another program holds, found by reading the code. None was met in play. The rule is the same everywhere: a save that could not be read whole is
never written over, the player is told, and the last good copy stays until the new one is on the disk.

- **Game Boy Advance: a save file cut short.** The engine read what there was of it, and the game's next write went over the file. A file that has not the chip's size (an EEPROM's has 512 bytes
  or 8 KB) is now set aside whole, as a larger one already was: `<file>.unusable-1`, `-2`... The size is that of the chip the engine gives the game, also where the cartridge names two chips (Super Monkey Ball Jr.).
- **Amstrad CPC and MSX2+: the copy of a written disk.** A copy of another size, half copied for instance, was not read, and the next write replaced it. It is now set aside whole, and so is a
  CPC copy of the right size that is no DSK image. The game starts from its own disk and saves again.
- **X68000: `sram.dat`.** Its size was not checked: a short file was read as far as it went, then written over when the game closed. It is set aside like the others.
- **Nintendo 64, Game Boy, Game Boy Color, Neo Geo, CPS-1.5 and CPS-2: a save of another size, or damaged.** It stayed in its place and nothing was saved any more, in that run nor in a later one;
  the Nintendo 64 and the Neo Geo did not say it in the game's window as the others do. It is set aside whole, and the game saves again. One case stays as it was: a Game Boy clock file of the right size whose version the
  game does not know. Both files stay, and the game says that saving is off.
- **PlayStation: a good memory card taken for a bad one.** A card that another program held at the start was renamed `.unusable-1` after one try, and the game began on an empty card. The card is tried for
  two seconds, then left alone for the run, and the game says so. Only a card read whole and of another size is set aside. The second PlayStation core does the same.
- **A folder on a network, or on a drive, that is gone.** Windows answers « not found » for it, so the game took its save for a new one. It is now a save that cannot be read: left alone, and the
  player is told. A first start, whose `datas` folder does not exist yet, is still a new save, at once and without a word.
- **A file that cannot be set aside** (another program is still copying it) is left alone for the run: nothing is saved over it. The name it takes is one that no file or folder has, also when that one cannot be opened.
- **What the player reads:** « Save unreadable: set aside » or, for the last case, « Save file in use elsewhere: nothing is saved ». Both sentences existed. The Atari ST and the Commodore 64 now say
  the first one too, in the place of their hint of the start: they already set a damaged file aside, without a word.
- **The end of a match, on the host's PC.** The Game Boy, the Game Boy Color, the Game Boy Advance, the NES, the Nintendo 64, the PlayStation, the Atari ST, the Commodore 64 and the X68000 made the new `.bak` first,
  then wrote the save. If that write failed, the save of the match before was gone from the `.bak`. Now the `.bak` changes only once the new save is in place, as on the other machines; a
  match that cannot be saved leaves both files as they were.
- **A save that became unusable during a match** (half of a newer one) no longer takes the `.bak`'s place on the PlayStation, the Atari ST, the Commodore 64 and the X68000: nothing is written, as on the other machines.
- **Commodore Amiga: the same order at a match's end.** The copy in `saves.bak` is replaced once the new save is in place.
- **Game Boy on Linux:** the end of a match stopped the game when its folder's name is no UTF-8. The match's save is not written there, and the host's stays.
- **A `.bak` that can never be replaced** (a folder has its name, for instance) left one more temporary file at each match. One is kept, `<file>.bak.tmp`, and it goes once the `.bak` is free again.
- **Neo Geo: closing a game whose save file is damaged** ended with « Unable to start this Neo Geo game. », after a session that had worked; the change between AES and MVS did not restart the game either.
  Nothing more is said now: the player was told at the start. A save that really cannot be written says so, once.
- **Nothing else changes:** where the saves are, their names and their format. A game whose save is sound reads and writes the same bytes.

**What moves:** the **game stamps** of every machine that keeps a save through `native/save_read.h`, and the **host stamps** of the computers, the Game Boy, the Game Boy Color, the Game Boy Advance, the NES,
the Nintendo 64, the PlayStation, the Neo Geo, the CPS-1, the CPS-1.5 and the CPS-2. All of them already move in this release: no game is converted again for this alone.

**Quick states:** their format does not change.

**Proof:** `tests/test_held_saves.py`, `tests/test_gba_held_save.py`, `tests/test_n64_held_saves.py`, `tests/test_gameboy_held_save.py`, `tests/test_nes_held_save.py`, `tests/test_amiga_resload.py` and `tools/disk_copies_selftest.py` take the players' own
functions and run them on short, long and empty files, on a file that can be read and not replaced when a match ends, and on a `.bak` that a folder stands in for. With the code of before,
each of them fails on the case it is there for. The same tests pass on Linux. The Neo Geo's messages are checked in that way only: no window was opened.
Seven games converted with the change, without a window: Table Football (Amstrad CPC) and Yoshida Kensetsu (MSX2+), whose conversion puts a copy of another size in the way and finds it set aside;
Bubble Bobble (X68000), whose `sram.dat` cut to 5,000 bytes is set aside while the game starts and writes its own; F-Zero - Maximum Velocity
(Game Boy Advance), whose save, empty, cut in half or 64 bytes too long, is set aside while the game starts without one, and is read when it is sound.
The Legend of Zelda (NES), Puzzle De Pon! (Neo Geo) and Bloody Roar II (PlayStation) convert and pass their usual checks. No match between two PCs was played.
