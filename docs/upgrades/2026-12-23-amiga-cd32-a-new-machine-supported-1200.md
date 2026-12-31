## Amiga CD32: a new machine, supported (1.20.0)

A new machine, written by [sanviler](https://github.com/sanviler): the Amiga CD32, from the player's own discs (CHD, CUE/BIN or ISO). It is **supported**, on the owner's
decision of 31 December 2026; the page says what was checked and what was not ([AMIGA_CD32.md](AMIGA_CD32.md)).

- **Your own two ROMs are needed**, never supplied: Kickstart 3.1 (40.60) and the extended ROM (40.60), recognised by their content. Options, Amiga CD32: choose
  the folder that holds them, or one file with both. « Find firmware in a folder » finds them too.
- What is there: 68EC020, AGA, Akiko, the CD drive with its music, the seven-button pad for two players, the keyboard and the mouse. Its saves are kept
  beside the game, quick states and « Resume last session » work. What is missing or differs is on [the machine's page](AMIGA_CD32.md#4-what-is-missing).
- **A game made for the mouse is played with the gamepad**: player 1's gamepad page starts with **Acts as** (Joystick or Mouse), as on the Amiga 500 and 1200.
- An ISO has lost the CD's music: a CHD or a CUE/BIN keeps it. A disc in a ZIP is not read. No multiplayer over a network, no Digital Video (FMV) module.
- The disc is inside the game: count its size for each one.

**What moves:** nothing. No stamp of another machine moves. The queue reads a `.bin` without its sheet again, once.

**Proof:** `tools/amiga_cd32_selftest.py` converts an authored program on an authored disc (no ROM): both builds agree on every frame, each button of both pads,
saves, quick states, damaged files. The author converted twelve discs and played four; the owner converted and played four. `tests/test_amiga_cd32_*.py`, `tools/hostkit_padkeys_selftest.py`.
**Not covered:** nothing was compared with a real console; the times of its CD drive are modelled; no game was finished, and none was played in its window on Linux.
