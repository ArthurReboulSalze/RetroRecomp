## PlayStation: its +22 % a frame compared two different BIOSes (1.15.7; no stamp moves)

The README said that a PlayStation game took 22 % more computing time a frame in 1.15.0 than in 1.12.1. It did not compare the same thing.

- **What was wrong:** the 1.12.1 copy ran on the console's own BIOS, the 1.15.0 copy on the free one, and the figure covers the first
  four seconds, which are the BIOS's opening. With the same BIOS both versions run the same number of instructions and give the same
  pictures and sound. The page [PERFORMANCE.md](PERFORMANCE.md) says it, and withdraws the « 9 % faster over 1,500 frames » of the same two copies.
- **So that it does not come back:** the README gives a change only between two rows of the same game, and a row on another BIOS says so.
- **What moves:** no stamp, no game: a page, the README and `tools/qualification_gauges.py`.
