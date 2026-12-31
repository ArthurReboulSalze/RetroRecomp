## A save that cannot be written is said, once (1.20.0)

When a game saved and its file could not be written (a full disk, a folder that Windows or an antivirus closes to it), nothing told the player: the game went on and the
save was lost when it closed. It now says « Save not updated », once in a run, when a save has not been written for twelve seconds of play. Most machines try again
within ten seconds, so a program that holds the file for a moment (an antivirus, a backup) only delays the save, and nothing is said. CPS-1.5, CPS-2, Saturn, Commodore 64
and the disks of the MSX do not try again by themselves, and say it then too.

- **Where.** The Master System, Game Gear, Mega Drive, 32X, Mega-CD, Super Nintendo, PC Engine, CD-i, CD32, CDTV and MSX, the disks of the Amstrad CPC and the MSX, CPS-1.5 and CPS-2,
  the other arcade boards, Game Boy Advance, Nintendo 64, PlayStation (Beetle PSX), Sega Saturn, Atari ST and Commodore 64. The Neo Geo says it when the game closes, as before.
- **Not yet.** NES, Game Boy, X68000, the Amiga 500 and 1200 (which already say that a disk's file is in use elsewhere) and PlayStation on PSXRecomp.
- **What does not change.** The former file stays whole and the write is tried again when it was before; the Amstrad CPC
  alone tried again at every frame, and now waits about three seconds between two tries. A match, which writes nothing until its end, says nothing;
  its end keeps its own words.
  « Resume last session » works as ever: that session has the save that the file could not take.
- **In the code.** `RRHK_SAVE_FAILED` in the hook the kit already asks (`RrhkMachine.save_notice`, `native/hostkit/shell/rrhk_resume.inc`).
- **Checked** without a ROM: `tests/test_held_saves.py`, `tests/test_n64_held_saves.py`, `tests/test_saturn_adapter.py`, the self-tests of the disk copies, the CPS EEPROM and « Resume last session ». No game was played on a full disk.

**What moves:** the host stamps of every machine and the game stamps of those that keep a save, all already moved in this release.
