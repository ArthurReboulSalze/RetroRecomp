## PlayStation: PSXRecomp in development, five new discs, quick states and saves (1.15.7), no stamp moves

Nothing changes for a player: Beetle PSX stays the PlayStation's core and the only one offered, and no game of PSXRecomp is published
([PLAYSTATION.md](PLAYSTATION.md)). For a developer who names a checkout of it:

- The pin moves to the engine's head of 26 December 2026. NTSC frames now have a console's length (59.82 or 59.93 a second, it was 60).
- Five discs it had never seen were converted with no work by hand: a game of films, one of two discs, a PAL one, a heavy 3D one, one with CD music.
- Tomb Raider II stayed black after its title: the engine's disc drive said the wrong track. Corrected in our builds ([UPSTREAMS.md](UPSTREAMS.md)).
- F8 and F9 work, and Change disc and Restart on a game of several discs. A conversion checks that each load brings back the console that was saved, part
  by part, and that the game then goes on as it did. An earlier form of this check compared the loads with one another only; the stricter one
  showed that the engine made the disc drive faster for 3 seconds after a load, which our games no longer do.
- A game whose disc or BIOS is missing or damaged says so instead of closing.
- The game finds its discs and its BIOS in a `disc` folder beside it, wherever that folder is.

**What moves:** no stamp a player has; only `psx/psxrecomp`, which is in no release.
