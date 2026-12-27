## Commodore Amiga: a 60 Hz screen ends in black, and its quick states continue (1.15.7)

- **A game that goes to 60 Hz showed a grey checkerboard at the bottom.** Such a frame has 262 or 263 lines and ends above the bottom of our PAL
  picture; vAmiga leaves the rest as it was. The lines a frame does not draw are now black.
- **Such a game could not be converted.** A line of an older frame stayed in one of vAmiga's eight pictures, and a loaded quick state did not have
  it: « Amiga F9 continuation differs from its saved timeline » (Fury of the Furries, from a player's report). Only the picture differed.

**What moves:** the game stamps of the Amiga and the Amiga 1200 (`amiga_session.cpp`). A picture whose lines are all drawn is the same as before,
and quick states keep their format. Checked by `tools/amiga_rollback_selftest.py`: an authored program goes to 60 Hz on both machines, and the
same check fails on the code before the change.
