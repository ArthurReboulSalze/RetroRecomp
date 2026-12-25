## ZX Spectrum: the floating bus read at the moment real machines read it (1.15.7)

On a real Spectrum, reading a port that nothing answers gives the byte the picture chip is fetching at that instant: the « floating
bus ». A few games use it to follow the beam. Ours was read a little late; it is now read when real machines read it.

- **What changes:** the first byte of the picture is on the bus at T-state 14339 of the frame on the 48K (it was 14347) and 14365 on the
  128K (it was 14368).
- **Proof:** test programs whose expected results come from real machines. Butler's Timing Tests 48K now pass whole (tests 36 and 37 failed),
  and so does the floating bus test of fusetest, on the 48K and the 128K. One T-state more or less, and fusetest fails again.
- **In the games:** seven games of the panel were compared frame by frame, before and after. Manic Miner, Jetpac, Robocop, Match Day II, The
  Hobbit and Head over Heels are the same to the last byte. **Arkanoid** plays as before, at the same speed, but **other bricks release a
  capsule**: the game draws them from a counter that depends on this timing.
- **What moves:** the **game stamp** of the ZX Spectrum, once in this release.
- **Not claimed:** the picture chip's timing was not measured on a real Spectrum here.

**Quick states:** those of 1.15.6 are still read.
