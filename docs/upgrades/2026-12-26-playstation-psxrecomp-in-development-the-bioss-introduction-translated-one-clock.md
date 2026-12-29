## PlayStation: PSXRecomp in development, the BIOS's introduction translated, one clock, one file (1.15.7), no stamp moves

Nothing changes for a player: Beetle PSX stays the PlayStation's core and the only one offered, and no game of PSXRecomp is published
([PLAYSTATION.md](PLAYSTATION.md)). For a developer who names a checkout of it:

- The introduction of the BIOS is translated during the conversion, from the player's own BIOS. Tomba! ran 144 million of its instructions on the
  interpreter before its first screen; it runs 100.
- Translated code now counts time as the interpreter does. The engine's default gives it an approximate clock, so a game took another way once
  translated. The report of a conversion says at which frame, if any, a route parts from the interpreter.
- A conversion of a game of several discs checks each disc after the first: Change disc, then a start on it.
- The game is one file, with its discs and the BIOS in it. The discs are read there, an EBOOT's without being inflated first; nothing of them is copied at a start.
- A quick state holds the whole console, and one saved while an interrupt waits goes on as the console that was saved (Metal Gear Solid did not).
  The conversion's check of 26 December found it; the correction is the third we carry on the engine ([UPSTREAMS.md](UPSTREAMS.md)).
- Its game has the graphics rows of the other core, with the same words and starting values: Renderer (graphics card by OpenGL, or CPU), Internal
  resolution, Texture filtering, Geometry precision (PGXP), Perspective-correct textures and Dithering. The console does not change with them: the CPU
  keeps drawing the console's own video memory at 1x, and only the picture shown is another. Without a usable card the CPU draws and the game says so.
- A quick state names the engine and the settings of the game that saved it, and one of another build is refused.
- The page, the report, the log and the notices say that the game's file holds the player's disc and BIOS and is not to be shared. The report counts
  what a player's own start leaves to the interpreter beside the routes' counts.

**What moves:** no stamp a player has; only `psx/psxrecomp`, which is in no release.
