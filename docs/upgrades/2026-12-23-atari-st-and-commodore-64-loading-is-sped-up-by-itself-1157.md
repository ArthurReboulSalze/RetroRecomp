## Atari ST and Commodore 64: loading is sped up by itself (1.15.7)

A disk game waited for its drive as long as the real machine did, unless the player held Ctrl+F5. The Amiga's floppy games, new in this version, no longer
do; the Atari ST and the Commodore 64 now follow.

- **While the drive reads, once the picture has stood still and silent for a second**, the game runs as fast as the PC can, with the « Fast loading »
  notice. A picture that moves or a sound brings it back to its own speed, and three minutes of the same picture too.
- **The limit:** music, animations and a cursor that blinks keep their speed, but a page that stays still and silent for longer than a second while the drive
  reads cannot be told from a loading: it is on screen for a shorter time.
- **The Amiga's floppy games follow the same rule**, more careful than the one they first came with: a fifth of a second was enough, and a silent animation
  could run in jerks (Devious Designs).
- **Nothing changes in the machine:** the same frames run, only without a wait between them.
- **Ctrl+F5 held** works as before, for a loading behind a moving picture. **Never in a multiplayer match**, as before.
- **On the Atari ST** the start of the machine is sped up too, up to its first reading.
- **The MSX2+ and the Amstrad CPC gain nothing from it:** their disk operations already complete at once.

**Seen** over the first four minutes of the machine (12,000 frames), as the seconds that run without a wait, with the first rule and with this one: Turrican II on
the Atari ST 34 and 30; Maniac Mansion on the Commodore 64 29 and 27; on the Amiga, Traps'N'Treasures 56 and 38, Dalek Attack 75 and 56, Devious Designs 37 and 12, most of
the difference being its silent animations, now at their own speed. The frames themselves are the same with both.

**What moves:** the **game and host stamps** of the Atari ST and the Commodore 64, and the **game stamps** of the Amiga 500 and 1200, whose detection moved to the
shared file and follows its rule. All of them already move in this version. No other machine's.
