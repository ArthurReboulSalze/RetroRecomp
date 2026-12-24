## Commodore Amiga 500 and 1200: games on floppy disks (1.15.7)

Contributed by Lorenzo Castelletta.

A game on floppy disks (`.adf`, `.adz`, `.dms`) converts, with the player's own Kickstart ([AMIGA.md](AMIGA.md#2d-games-on-floppy-disks)): 1.3 for the Amiga 500; 3.1 for
the Amiga 1200, chosen when the name says « (AGA) », when the disks sit in an Amiga 1200 or CD32 folder, or by hand. Before, only WHDLoad installs did.

- **Several disks, one executable.** Loose files of one folder, a `.zip` or an `.m3u` of the disks of a game (up to 16) give one row and one game.
  The game is its disks' sectors: from ADF, ADZ or DMS it is the same game, with the same saves. « Game Disk 1 » without brackets works too, when only disk 1 starts and no number is missing.
- **The disk changes by itself.** On an « insert disk » screen there is nothing to do but wait a few seconds; a notice at the start of the game says so.
  Ctrl+Alt+Page Down puts the next disk in by hand if the request stays.
  A game that writes a score or a mark on the disk it asks for (Devious Designs) gets it by itself too, when no other disk of the set would do.
- **Loading is sped up by itself**: while the drive reads, once the picture has stood still and silent for a second, the game runs as fast as the PC can, then at its
  normal speed again. A still page without a sound is shortened too.
- **Saves.** What a game writes on a disk is kept beside its other saves; the disk images are never changed.
  A save file that another program holds when the game starts is never written over: the game says that nothing is saved.
- **No multiplayer yet** for these games: the converter greys the entry and says so.
- **ADZ and DMS are supported, not guaranteed to work in every case**: they were tried on files made from ADF disks, none from a
  player's collection. If you keep games in these formats, try them, and send « Report this problem » with the file's name and format when one fails.
- `.ipf` images are still refused. Every refusal says its reason in the eight languages.
- **The last pixels of a wide AGA picture are drawn**, WHDLoad installs included: Pinball Illusions' table lost its last 10 pixels
  ([AMIGA.md](AMIGA.md)). Amiga 500 pictures do not change.

**What moves:** the **game and host stamps of the Amiga 500 and the Amiga 1200** (session, player, conversion, picture, window). No other machine's. A game
converted before is unchanged until it is converted again; WHDLoad installs run as before. The paths already learned stay qualified. The queue reads
its Amiga floppy images, its ZIPs and its playlists again, once.

**Proof:** 12 games converted (7 Amiga 500, 5 Amiga 1200; 7 of them on several disks), from loose files, ZIPs and playlists; nine compared with the interpreted
machine over 12,000 to 15,600 frames, disk changes included: whole traces equal. `tests/test_amiga_disk.py`, `tests/test_amiga_dms.py`,
`tests/test_amiga_floppy.py`, on authored disks. The counters of four games whose disk changes by itself equal those of the same
route with the change scripted. `tools/amiga_display_selftest.py` draws a wide line of its own and fails without the picture fix. One game from a ZIP of ADZ and one from a playlist
of DMS give the same traces as from their ADF. **Not covered:** a copy protection an image does not hold; IPF; ADZ and DMS files of players,
DMS above all (its compressed modes are checked on authored archives only); the converted games on Linux were not played by a person.
