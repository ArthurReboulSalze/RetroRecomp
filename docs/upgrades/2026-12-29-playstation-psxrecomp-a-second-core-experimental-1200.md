## Sony PlayStation: PSXRecomp, a second core (experimental, Windows) (1.20.0)

- **Options › Sony PlayStation › Core** offers PSXRecomp beside Beetle PSX, on Windows: mstan's engine (RetroPortingToolKit), which translates a game's program and
  the BIOS to native code before the game is built ([PLAYSTATION.md](PLAYSTATION.md)). Beetle PSX stays the core used when nothing is chosen, and its games do not
  change. On the command line: `--psx-core psxrecomp`.
- **Its games are finished games:** window, menus, cover, notices and report, F8 and F9, Change disc and Restart, the graphics rows of the other core (resolution,
  anti-aliasing, texture filtering, PGXP, aspect ratio, crop), and two players over the network, which was tried on one PC only.
- **What it asks:** a version 3.0 BIOS (SCPH-5500, SCPH-5501 or SCPH-5502) or none, and then the free OpenBIOS. With another BIOS the conversion stops at once and says so.
- **What it does not have:** light guns, and sets of discs that hold two programs, as Resident Evil 2 (such a game is converted with Beetle PSX, and the log says why), Linux, and the paths other players shared.
- **What is not known:** no route is compared with another emulator nor with a console, and few games were tried. The report says it.
- **Memory cards:** each core has its own. The first time a game changes core, the new one gets a copy of the card if it has none; a card that exists is never written over. Quick states stay with their core.
- **What follows another emulator:** the engine's authors name passages that follow DuckStation. None is in our games: they are taken out when a game is built, and six small pieces were written again from the
  public hardware documentation. Passages that follow Beetle PSX stay, credited, while the authors replace them ([licenses/psxrecomp.md](../licenses/psxrecomp.md)).
- **The first conversion** fetches the engine (about 100 MB) and builds its tools. A game then takes longer than with Beetle PSX.
- PSXRecomp is noncommercial: the game made with it, with its notices inside, is free and is not to be sold. As every PlayStation game here, its file holds your disc and
  your BIOS, and is not to be shared.
- In a multiplayer room, a game's identity is the one its core wrote: the report of a core with a converter of its own is no longer given the machine's.
- A machine's page and the command line offer a core only where it can be built.

**What moves:** no stamp of a game players have. PSXRecomp's own files (`psx/psxrecomp`) move its games only.
