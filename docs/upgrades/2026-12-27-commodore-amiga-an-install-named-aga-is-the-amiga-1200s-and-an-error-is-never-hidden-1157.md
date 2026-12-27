## Commodore Amiga: an install named AGA is the Amiga 1200's, and an error is never hidden (1.15.7)

Three corrections from a player's reports of 1.15.1.

- **An AGA install could be converted as an Amiga 500 game.** The slaves of WHDLoad's first years never set the flag that asks for AGA. An
  install whose slave is named as an AGA game's (« Body Blows AGA », « Primal Rage (AGA) », `TrollsAGA.Slave`) now goes to the Amiga 1200, wherever
  it is kept. A name without the word stays on the Amiga 500, and so does one that says « ECS/AGA ». The console menu still decides.
- **Fusion and Steel go to the Amiga 1200.** Each writes at an odd address, which stops a 68000, and stayed black on the Amiga 500.
- **A file name with a letter outside ASCII hid the error.** An install that stopped on such a file (Cogans Run) said « 'utf-8' codec can't
  decode » in place of the game's own message.

A game already converted as an Amiga 500 one is left as it is; added again, it is an Amiga 1200 game, another game for the library.

**What moves:** the game stamps of the Amiga and the Amiga 1200 (`amiga.py`, `amiga_conversion.py`); neither change alters what a conversion
that passed gives. `queue_state.READING_REVISION` is 13: the `.lha`, `.lzh` and `.hdf` of a saved queue are read again, once.
