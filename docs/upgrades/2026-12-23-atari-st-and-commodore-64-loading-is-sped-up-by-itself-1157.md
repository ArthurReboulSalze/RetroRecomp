## Atari ST and Commodore 64: loading is sped up by itself (1.15.7)

A disk game waited for its drive as long as the real machine did, unless the player held Ctrl+F5. The Amiga's floppy games, new in this version, no longer
do; the Atari ST and the Commodore 64 now follow.

- **While the drive reads and the picture stands still**, the game runs as fast as the PC can, without sound, with the « Fast loading » notice. As soon as
  the picture moves it is back at its own speed, so an intro or a game that reads while it plays is not touched. While a sound plays, the picture
  must have been still for a second.
- **Nothing changes in the machine:** the same frames run, only without a wait between them.
- **Ctrl+F5 held** works as before, for a loading behind a moving picture. **Never in a multiplayer match**, as before.
- **On the Atari ST** the start of the machine is sped up too, up to its first reading.
- **The MSX2+ and the Amstrad CPC gain nothing from it:** their disk operations already complete at once.

**Seen:** the first 60 seconds of Turrican II on the Atari ST took 27, in a hidden window on a busy PC (not a measured speed); its intro and its title ran at their
own speed. On the Commodore 64, the load that follows Maniac Mansion's first screen,
nearly two minutes behind a blank picture, is sped up.

**What moves:** the **game and host stamps** of the Atari ST and the Commodore 64, and the **game stamps** of the Amiga 500 and 1200, whose detection moved to the
shared file with the same results. All of them already move in this version. No other machine's.
