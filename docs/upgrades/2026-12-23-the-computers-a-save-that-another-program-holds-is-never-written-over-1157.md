## The computers: a save that another program holds is never written over (1.15.7)

A backup, a synchronisation or an antivirus can hold a save file at the moment a game starts. The Atari ST, the Commodore 64, the Amstrad CPC and
the MSX2+ then took the file for « no save »: the game started from its own disks, and the next time it saved, the player's file was replaced. So did
the WHDLoad installs of the Amiga 500 and 1200, for the files they save, and the X68000 (in development), for its SRAM. The Amiga's games on floppy
disks, new in this release, already left the file alone.

- **What happens now.** The file is tried again for two seconds, shared by all the disks of a game. Still held, it is left alone until the game is closed: the game plays, saves
  nothing over it, and says « Save file in use elsewhere: nothing is saved » at the start and at each save. Start the game again once the other
  program has let the file go, and the save is there.
- **Several files:** on the Amstrad CPC, the MSX2+ and the Amiga, only the held file is left alone; the others are read and saved as before.
- **The X68000** plays on the disk files themselves: a game whose disk is held does not start, and says that the disk is in use. Before, that disk
  could be set aside as damaged.
- **« Resume last session »** writes no session when such a run closes: it would hold none of the player's saves, and the next start would put it over
  the file. A run that did resume a session writes its own, since the saves came with it, and the next start uses it only if the save file has not changed;
  a newer save wins, and the session is set aside. Never on the Amiga, nor for a game of several disks on the MSX2+, whose states hold the disk in the
  drive only. A game closed before its first picture writes no session either.
- **The end of a match** follows the same rule on the host's PC: a held file is not replaced, and the game says that the save was not kept. A guest is
  told nothing of its own save, which a match never uses. On the X68000, a match whose image could not be made no longer writes over the host's disks.
- **Atari ST:** a save that cannot be put in place while the game plays is tried again five seconds later, and when the game closes. Before, it was
  dropped until the game saved again.
- **Nothing else changes:** where the saves are, their format and their names are the same, and a damaged file is still set aside.

**What moves:** the **game and host stamps** of the Amiga 500 and 1200, the Atari ST, the Commodore 64, the Amstrad CPC, the MSX2+ and the X68000,
and those of the MSX and the MSX2, whose program has the same source as the MSX2+'s: their games keep their saves on cartridges, which already
followed this rule, and play the same. The **host stamps** of every other machine move too, for the kit's part of « Resume last session »: their games
play the same. The PlayStation's **game stamp**, which already moves in this release, takes the comment of a shared file (`save_set_aside.h`).

**Proof:** `tools/hostkit_resume_selftest.py` closes a run with its save held, alone, after a resume and after a refused one, with a newer save before the next start, and before its first frame; the tests below also time several held
files and fail the Atari ST's replacement once. `tests/test_held_saves.py` takes each machine's own functions from its player and runs them on a file held without sharing: with the code
of before, the Atari ST, the Commodore 64, the MSX2+ and the X68000's SRAM lose it. `tools/disk_copies_selftest.py`, `tests/test_amiga_resload.py`,
`tests/test_amiga_floppy.py` and `tests/test_x68000_payload.py` hold a file too; the same tests pass on Linux. Then one game for each machine, converted and run
without a window with its save held: every file kept. The Amiga's 5th Gear saves by itself: with its file held for 2.7 seconds and then let go, the game
converted before replaces it, the one converted now does not. The MSX2+ keeps its file the same way, with a disk of our own that writes; with « Resume last session » on and the save held once,
the game converted before this last fix loses it at the next start, the one converted now keeps it. When a run whose save was held had resumed a session and another save was put in
the file before the next start, the games of the Atari ST, the Commodore 64 and the X68000 converted before replaced it; converted now, those and the ones of the CPC and the MSX2+ keep it.
The notice was looked at in pictures of the Atari ST and the Commodore 64 made without a window, not yet on a screen.
