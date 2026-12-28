## Amiga: the same game from another file is not converted again (1.15.7)

- **The same install packed again is left out of a batch**: a WHDLoad game converted from one archive and queued again from another
  (another collection, another LHA tool, other icons or readme, an `.hdf` of an `.lha`) is no longer built a second time beside the first
  (« Game (2).exe »). Its row says « Same game as … » and points to the game you have.
- It is decided at the conversion, just before the build, from the reports' own record of each game (the slave and every file by SHA-256,
  the icon's CUSTOM and DATA lines, NTSC, CD32 pads, the core): the scan reads nothing more, and the first archive need not be there any more.
- If that game is out of date, the row still makes nothing: update it from **Compiled Games**, as any other.
- Such a row is not counted as a game converted (it made none), and it never points to an executable that now holds another game
  (its marker) or that was built for another system in a folder shared by Windows and Linux.
- Two installs that differ in any of these are two games, and both are converted, as before.
- **What moves:** no stamp, and nothing in the queue or the scan.
