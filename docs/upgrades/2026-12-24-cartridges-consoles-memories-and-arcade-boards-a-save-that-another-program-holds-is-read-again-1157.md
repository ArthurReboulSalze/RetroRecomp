## Cartridges, consoles' memories and arcade boards: a save that another program holds is read again, and never lost to the last session (1.15.7)

The Mega Drive, the 32X, the Super Nintendo, the PC Engine and its CD, the Mega-CD, the CD-i, the Master System, the Game Gear, the MSX's cartridges,
the Neo Geo, the CPS-1.5, the CPS-2 and the other arcade boards already left alone, for the whole run, a save file that a backup, a synchronisation or an antivirus held when the game started. Two
things were missing.

- **« Resume last session » no longer replaces that save.** With the row on, such a run wrote its last session when it was closed: a game without its save.
  The next start loaded it, and the game's next write went over the file. No last session is written now. A run that did resume a session writes its own,
  since the save came with it, and the next start uses it only if the file still holds the save of that session: a newer one wins, as on the computers.
- **The file is tried again for two seconds**, at the start and when a match ends. A program that holds it for a moment no longer costs the run, or the match, its saves.
  At a match's end this counts for a program that only reads the file too, and for the copies of the MSX2+'s and the Amstrad CPC's disks. The previous save takes its
  `.bak` name once the new one is in place: a match that cannot be saved leaves both files as they were.
- **A save caught half copied is not lost either.** Not valid, it is set aside; where that cannot be done, or where the machine leaves such a file in its place (the Mega Drive, the 32X, the
  Neo Geo, the CPS-1.5 and CPS-2, the Game Boy), the run saves nothing, as before, and now writes no last session: the next start would have put it over the file, whole by then.
  As long as such a file stays there, no new last session is kept. One that was waiting is played: on the Game Boy and the Game Boy Color it goes on from start to start, and is set aside as soon as the
  file has changed; on the others the start after sets it aside (`.last.old`).
- **The CPS-1.5, the CPS-2, the Game Boy and the Game Boy Color say it**, where they said nothing: « Save unreadable: saving is off », the sentence of the other machines.
- **The player is told**, in one sentence on every machine, at each start (on the Master System and the Game Gear at each reset too, which opens the save again): « Save file in use elsewhere: nothing is saved ». Before, the Mega Drive opened a
  box in English that stopped the start, the Super Nintendo, the Master System and the Game Gear said nothing, and the others said that the save was unreadable.
  The Neo Geo opened such a box too, and another one when the game was closed; the CPS boards said nothing. The other
  arcade boards said nothing of their saves at all: they now tell this, and a damaged file set aside, as the consoles do. On the Master System and the Game Gear the words about a
  damaged save were covered at once by those of the keys: they are seen now.
- **Nothing else changes:** where the saves are, their format and names, what is done with a damaged file. In a match a guest reads nothing about its own save, which the match does not use. A game whose save is free plays the same frames and writes the same bytes.

**What moves:** the **game and host stamps** of these machines, of the Amiga, the Atari ST, the Commodore 64, the Amstrad CPC and the X68000, and of the NES, the Nintendo 64, the Game Boy, the
Game Boy Color and the Game Boy Advance (they all include `native/save_read.h`, and their words lose their own copy of the sentence); the **host stamps** of every other machine (the sentence and the
rule are the kit's). All of them already move in this release: no game is converted again for this alone.

**Quick states:** those of the Super Nintendo, the PC Engine and its CD made in 1.15.6 are refused by a game converted again in 1.15.7, and so is a last session waiting from
1.15.6: their key hashes the writer of the save file. The game's own saves are not concerned. The other machines' quick states are not refused by this change, or already were by another one of this release.

**Proof:** three games converted before the change (Pang, Phantasy Star on the Master System, Phantasy Star II on the Mega Drive), each given a save of its own, held at one
start, closed, then started free with the row on: each lost it to the last session. Phantasy Star and Phantasy Star II converted again, the same runs, without a window on Windows: each keeps its save; the
save held again in a run that resumed its session, then replaced by a newer one, the newer one stays and the waiting session is set aside; held for one second, it is read and the session is
written. With the save free, the two games' state is the same before and after the change at three moments (200, 700 and 1,500 frames), and so is the save that a played route of Phantasy Star II writes.
The same runs on NAM-1975 (Neo Geo) and 19XX (CPS-2), before and after: both lost the save, both keep it now. With the save free, NAM-1975 plays 1,500 frames with the same trace, picture and
sound, 19XX has the same state after 200 and 700 frames, and the save its played route writes is the same.
Half of a save at a start, the game closed, the whole save back, a free start with the row on: Phantasy Star II, 19XX and NAM-1975 lost it before this rule and keep it now; Kirby's Dream Land 2
(Game Boy) keeps it, and with a last session waiting goes on with it over three starts beside a save 48 bytes too long, which stays as it is; a whole newer save then wins.
`tests/test_held_saves.py` holds the file of `native/cart_save.c`, of the Neo Geo and of the CPS boards for a whole start, for half a second, and at the end of a match, then half of a save; the same for the MSX's end of a match; `tools/hostkit_resume_selftest.py`
plays the held runs through the machine's table; `tools/hostkit_session_selftest.py` plays a guest and a host whose own save is held; `tests/test_hostkit_adapters.py` checks that every machine built on that file gives its answer to the kit.
