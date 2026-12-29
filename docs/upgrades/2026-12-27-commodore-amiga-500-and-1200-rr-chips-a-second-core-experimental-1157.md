## Commodore Amiga 500 and 1200: RR-Chips, a second core (experimental) (1.15.7)

As RR-Chips was first offered. It is supported since, plays multiplayer matches and is what a new game gets, each with its own note.

- **Options › Commodore Amiga › Core**, and the Amiga 1200's page, offer RR-Chips beside vAmiga, with what it lacks in the tooltip: the two machines' chips written by us, contributed by Lorenzo Castelletta. vAmiga stays
  the core used when nothing is chosen, and its games do not change. On the command line: `--amiga-core chips`, `--a1200-core chips`.
- **Its games are finished games**: window, menus, saves, quick states, cover, notices and report, on Windows and Linux, checked as every Amiga
  game is. Each conversion also compares the game with vAmiga and writes the result in the report (`vamiga_comparison`).
- **What it does not have:** no multiplayer. Games on floppy disks and Amiga 500 installs that need a Kickstart are
  converted with vAmiga: the log says why before the conversion, and the row and the report name the core the game runs on.
- The two cores share the game's own saves, and nothing else: quick states, learned paths and play records (F12) are each core's own. With « Resume last session », a session
  left on one core is set aside once the game is played on the other, and the game says that it starts anew: a newer save is never replaced by an older one. The session is kept
  beside the quick states with the date it was left (`.last.<date>.old`), and none replaces another.
- In a multiplayer room, a guest whose game is on the other core is told so: the core here, the core at the host's.
- **Every machine with several cores:** the row of a game names its core when it is not the machine's first one. The Master System's and the Game Gear's games made with
  « Functions » now say it too (« Ready · Functions »), and a game copied without its report keeps its core: the executable carries it.

**What moves:** the game and host stamps of the Amiga and the Amiga 1200, once, with no change of their games: the conversion asks the machine it converts for
(`amiga_conversion.VAmiga`), the CPU speed row and the quick state's file name can be set by the build (`rrhk_amiga.inc`, `amiga_player.c`),
and a game moves the other core's last session aside before it plays and when it closes (`amiga_two_cores.h`). On Lotus 2 (Amiga 500)
and Zool 2 (Amiga 1200) the generated text and the picture, RAM, registers and sound of every frame are the same before and after. RR-Chips' own files
(`amiga/chips`, `a1200/chips`) move its own games only.
