## Commodore Amiga 1200: ExpMem in fast RAM for every game (1.15.7)

An Amiga 1200 game now always gets the memory it asks for as extra (ExpMem) in fast RAM, as on an A1200 with a fast RAM card, the
usual way to run WHDLoad. Before, it sat in the slow RAM, which shares the chip bus: Alien Breed Tower Assault reached its first level
about 1,200 frames later, Banshee was still on its objective screen after a minute. Of ten AGA games measured, five play exactly as before
and none broke. The Amiga 500 keeps its memory as it was. A game made earlier needs one new conversion.

- **Quick saves made before are refused** with « No compatible quick state to load », and the file is left as it is.
- **What the converter remembers of a game is kept where it still holds.** For the installs whose memory moved, what it learned at
  addresses of the slow RAM, and the same rows of a player's play record or of received paths, is left out, never used at the wrong place;
  the chip RAM's is kept, and the conversion learns the rest again.
- **What moves:** the **game stamps of the Amiga 1200 and the Amiga 500**, which shares the files that changed (its memory and its games
  play as before; its stamp moves in this release anyway, for the key below). No other machine's.
