## Compiled Games: a column for the core (1.20.0)

The list of compiled games has a new column, « Core », after the machine: the core each game was made with, on every machine. On those that have the choice (Master System, Game
Gear, PlayStation, Amiga 500 and 1200, Amiga CD32 and CDTV), it says which one: RR-Chips or vAmiga, Beetle PSX or PSXRecomp, RR-Banked or Functions. The core was said before in the
« Conversion » column, and only when it was not the machine's first one.

- **Another project's core keeps its name**: nesrecomp, Geolith, Hatari. The card of the chosen game says whose it is: « Core: nesrecomp (mstan) ».
- **A core of our own starts with « RR- »**: RR-Arcade (Konami, Sega and Mitchell boards), RR-Combo (CPS-1 and CPS-2), RR-Micro (MSX, ZX Spectrum, Amstrad CPC, ColecoVision, SG-1000), RR-Twin
  (Sega 32X), with RR-Banked and RR-Chips. Rest the pointer on its line of the card, or on its cell in the list, to read the projects whose work is in it.
- **Like the other columns:** it sorts, a right click on the captions hides it, its edge is dragged. Hidden columns and widths chosen before stay as they are.
- **Where there is little room** (the smallest window, an upright one, « Modern » with its side bar open in a narrow window) it goes first, so that titles stay whole; the card says it
  everywhere. In a wide window it is as wide as its names.
- **Search** finds games by it: « RR-Chips ».
- **It is a name, not a new choice**: Options and `--core` offer what they offered. `games --json` gives `core_name` for every machine; `core`, what `--core` takes, stays null where a machine has one core.
- **What it says comes from the game's report** where there is a choice, never from a guess: a report that names no core is of the machine's first one, « — » means that no report tells, or that it names a
  core this version does not know. Games listed by an earlier version, before their machine had this choice, have their report read once more, in the background.
- In « Retro », when the list has no room for every column at its usual width, the sentence of « Conversion » is cut before the titles.
- The credits have a box for the MSX, with emu2413, the YM2413 of its FM music, by Mitsutaka Okazaki.

**What moves:** nothing: the window, its list and `games` only.
