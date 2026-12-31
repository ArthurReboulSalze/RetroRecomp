## Covers: the Sega Saturn, the Amiga CD32, the CDTV, the Commodore 64 and the CD-i find theirs (1.20.0)

- **Four machines looked up no cover at all:** the Sega Saturn, the Commodore 64, the Amiga CD32 and the Commodore CDTV. They now ask the same
  sources as every machine: libretro's covers, then ScreenScraper and TheGamesDB for a player who has an account there (TheGamesDB has no CDTV).
- **The CD-i's covers of libretro were never found:** its collection is kept on a branch of another name, like the CD32's and the CDTV's. Each
  collection is now read on its own branch.
- **« (US) », « (EU) » or « (JP) » in a file's name** chooses the cover of that region, as « (USA) », « (Europe) » and « (Japan) » did.
  It is asked for even when the box of another region was downloaded before.
- **Many covers that libretro has were never shown, on every machine:** some of its pictures only name another one, and the name is now followed. That is one
  box in ten on the Saturn and one in six on the Super Nintendo.
- **Two games whose lists of disks say the same words** (« disk1, disk2 » in an `.m3u` or a `.cue`) shared one saved cover: Turrican II showed
  Maniac Mansion's. Each has its own now, on every machine, and a right cover saved before is kept.
- A game already made and without a cover takes it from the window, without a new conversion. One that shows another game's keeps it until you search again.
- **What moves:** the host stamp of every machine (the search of a cover), and the game stamp of the four machines, whose profile names its sources. No
  game changes: a Saturn game made just before keeps its place, its former stamp is listed as equal.
