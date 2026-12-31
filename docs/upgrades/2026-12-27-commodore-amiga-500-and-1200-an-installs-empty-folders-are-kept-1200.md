## Commodore Amiga 500 and 1200: an install's empty folders are kept (1.20.0)

- **Pinball Fantasies for the Amiga 1200 converts.** It keeps its high scores in a folder that is empty in the archive (`highs/Pinball`), looks for it when it
  starts and stopped without it (« SYS:highs », file not found). The converter now passes an install's empty folders on to the game.
- 327 of the 4,788 archives of the maintainer's library have such a folder in the game's data, most of them made for saves (`save`, `savegame`, `games`). Only
  Pinball Fantasies was seen to stop; whether another one saves better now was not tried. Reconverting a game of that kind gives it its folder.
- A game converted from now on gives its empty folders back when it is reconverted from its export.

**What moves:** the game stamps of the Amiga and the Amiga 1200 (`amiga_whdload.py`, `amiga_lha.py`, `amiga_hdf.py`, `amiga_conversion.py`, `rr_resload.c`). An install without an empty folder
gives the same game.
