## The computers: the window's size and the keyboard's owner kept in a folder with an accent (1.15.7)

A computer's game keeps its window's size and who owns the keyboard (the game or the controls) in its own `player.cfg`. On Windows,
in a folder whose name has a letter beyond ASCII (an accent, another alphabet), that file was neither written nor read: the game
always opened at its first size, with the game controls, without a word. It is now opened by its full path, as the game's other
files already were. A game in a plain folder is not concerned.

- **What moves:** the **host stamps** of the Amiga 500 and 1200, the Atari ST, the Commodore 64, the Amstrad CPC, the MSX, MSX2 and
  MSX2+, the X68000 and the ZX Spectrum (their adapters' shared part, `rrhk_computer.inc`). All of them already move in this release:
  no game is converted again for this alone. How a game plays, sounds and saves is the same.

**Quick states:** not concerned.
