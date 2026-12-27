## Commodore Amiga: the left and the right of the sound are the right way round (1.15.7)

- **The two sides of the sound were exchanged.** The Amiga's four sound channels are split between its two jacks: 0 and 3 on the left, 1 and 2 on
  the right. Our games had them the other way round, on the Amiga 500, the Amiga 1200, the CD32 and the CDTV. Only the sides change: the sound
  itself, and how far apart the two sides are, stay the same. The music of a CD32 or CDTV disc was already on its own sides and does not move.
- Commodore's own books disagree on this: the Hardware Reference Manual's 1991 edition gives the opposite. What decided is in
  [AMIGA.md](AMIGA.md#left-and-right).

**What moves:** the game stamps of the Amiga, the Amiga 1200, the CD32 and the CDTV (the adapted vAmiga Core, `retrorecomp/amiga_vamiga.py`). As with every
change of the machine, a quick state of an earlier build is refused with its message; the games' own saves are kept, and received paths stay qualified.
Checked by `tools/amiga_rollback_selftest.py`: an authored program plays one channel at a time on both machines, before and after a quick state, and
the same check fails on the code before the change.
