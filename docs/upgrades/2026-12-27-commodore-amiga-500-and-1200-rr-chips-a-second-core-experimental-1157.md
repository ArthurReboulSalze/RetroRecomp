## Commodore Amiga 500 and 1200: RR-Chips, a second core (experimental) (1.15.7)

- **Options › Commodore Amiga › Core**, and the Amiga 1200's page, offer RR-Chips beside vAmiga: the two machines' chips written by us, contributed by Lorenzo Castelletta. vAmiga stays
  the core used when nothing is chosen, and its games do not change. On the command line: `--amiga-core chips`, `--a1200-core chips`.
- **Its games are finished games**: window, menus, saves, quick states, cover, notices and report, on Windows and Linux, checked as every Amiga
  game is. Each conversion also compares the game with vAmiga and writes the result in the report (`vamiga_comparison`).
- **What it does not have:** no multiplayer, no choice of CPU speed. Games on floppy disks, Amiga 500 installs that need a Kickstart and 60 Hz Amiga 1200 installs are
  converted with vAmiga: the log says why before the conversion, and the row and the report name the core the game runs on.
- The two cores share the game's own saves, and nothing else: quick states, learned paths and play records (F12) are each core's own.

**What moves:** the game and host stamps of the Amiga and the Amiga 1200, once, with no change of their games: the conversion asks the machine it converts for
(`amiga_conversion.VAmiga`), and the CPU speed row and the quick state's file name can be set by the build (`rrhk_amiga.inc`, `amiga_player.c`). On Lotus 2 (Amiga 500)
and Zool 2 (Amiga 1200) the generated text and the picture, RAM, registers and sound of every frame are the same before and after. RR-Chips' own files
(`amiga/chips`, `a1200/chips`) move its own games only.
