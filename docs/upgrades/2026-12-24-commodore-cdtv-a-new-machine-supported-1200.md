## Commodore CDTV: a new machine, supported (1.20.0)

A second machine by [sanviler](https://github.com/sanviler), on the Amiga CD32's code: the Commodore CDTV, from the player's own discs (CHD, CUE/BIN or ISO). It is
**supported**, on the owner's decision of 31 December 2026; the page says what was checked and what was not ([AMIGA_CDTV.md](AMIGA_CDTV.md)).

- **Your own two ROMs are needed**, never supplied: Kickstart 1.3 (34.5) and the CDTV's extended ROM 1.0, recognised by their content. Options, Commodore CDTV:
  choose the folder that holds them, or one file with both. « Find firmware in a folder » finds them too.
- It is played as an Amiga 500: joystick, mouse, keyboard. The pad's Start is the remote control's Enter; **Acts as**, on player 1's gamepad page, makes the pad the
  mouse for the games made for it (Lemmings).
- A CDTV disc is recognised by a file it holds. For the rare one without it, choose Commodore CDTV and it is taken.
- The console's memory is kept beside the game, quick states work. No multiplayer over a network, no memory card.

**What moves:** nothing. No stamp of another machine moves.

**Proof:** the board's own checks (`tests/test_amiga_cd32_machine.py`) include a command sent in the middle of a read, a sector past the end of the disc and a restart
during a read; `tools/amiga_cd32_selftest.py --machine cdtv` converts an authored program on an authored disc (no ROM). The author converted eight games and
played three; the owner converted and played three. **Not covered:** nothing was compared with a real console; no time of its CD drive is known; no disc tried writes a save of its own; no game was finished, and none was played in its window on Linux.
