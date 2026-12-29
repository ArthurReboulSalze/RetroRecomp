## PlayStation: PSXRecomp in development, the graphics card's picture (1.20.0), no stamp moves

Nothing changes for a player: Beetle PSX stays the PlayStation's core and the only one offered, and no game of PSXRecomp is published
([PLAYSTATION.md](PLAYSTATION.md)). For a developer who names a checkout of it, when the graphics card draws:

- A veil, a light or a scroll over a picture the game has just sent is no longer drawn twice. Only the picture shown was wrong, never the console
  ([UPSTREAMS.md](UPSTREAMS.md)).
- A graphics card that is lost while the game plays (its driver started again) is noticed: the CPU draws, and the game says so. The picture stopped before.
- 8x on a card that cannot hold it is drawn at 4x by the card. The game said that there was no usable card.
- Supersampling, in the other core's Anti-aliasing row: the card draws at twice the internal resolution and gives the picture already reduced by two. The card
  also fills the colours itself now, which the CPU did point by point after reading the picture.
- MSAA 2x, 4x and 8x, in the same row: the polygons' edges alone are smoothed. The console's memory is still drawn by the CPU, without samples.
  The short dark dashes it left where two polygons meet are gone, but for a point here and there.
- The 3-point texture filter, beside Bilinear, as in the other core's row.
- Aspect ratio and Overscan crop, with the other core's words and starting values. The picture starts « Corrected » now, a little narrower than 4:3, as the
  other core shows it.
- PGXP asks the processor for less: translated code sees by itself that a value stands for no place on the screen, which is nearly always so. The console's
  own picture, which the CPU draws under the card's, costs less too. Pictures, sound and memory are the same.
- Two players over the network, in the same way as the other core: synchronised, on the host's memory card, which alone is written at the end. Shown on one PC so far.
  A card file that cannot be opened is left as it is, and a disc with its protection's record (`.sbi`) is not matched with one without it: the room names that file. Two conversions
  of one game with the same settings give the same translated code, so the room takes them as one version.
- PGXP no longer changes anything in the console's memory: it did for a few points of some straight pictures.

**What moves:** no stamp a player has; only `psx/psxrecomp`, which is in no release. Quick states of a PSXRecomp game made before this are refused.
