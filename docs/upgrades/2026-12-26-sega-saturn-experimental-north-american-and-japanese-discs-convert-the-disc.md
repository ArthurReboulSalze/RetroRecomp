## Sega Saturn, experimental: North American and Japanese discs convert, the disc inside the game (1.15.7)

- **The Saturn is offered to players, as an experimental machine** ([page](SEGA_SATURN.md)): few discs were tried, the page names them with what happens. North American and Japanese discs, as a CUE sheet with its BIN files (also in one
  ZIP), a CHD, a CloneCD set or an image alone, with your own BIOS of the disc's region. European discs, plain ISO files and games that need a cartridge do not convert or do not run.
- **One file per game.** The disc follows the program, compressed without loss, in the format of the CD-i and the Mega-CD, and your BIOS is inside. Nothing is copied beside the game any more, and both can be taken back
  from it. The finished file plays the conversion's route once more from what it holds, and is refused when a processor counts another number of instructions.
- **On Linux too.** Two games converted on Debian 13 (WSL) give the pictures, the sound and the instruction counts of the Windows ones; none was played in a window there.
- **The whole route is checked.** The batch command had the game play 3,600 of the 6,400 fields the preparation runs, so what came after was compiled but neither checked nor learned from.
- **Shorter conversions.** The run that plays the game to find its code was built without optimisation. It now records the same data two to eight times faster. Six
  games converted one after another on the development PC, beside other work, took 25 to 67 minutes; Power Slave takes 16 to 25 on Windows, from one run to another, and 23 on Linux with the converter's own build tools, where that run alone took 80.
- **Fewer passes for nothing.** Beyond the three usual ones, a pass is made only if the last one gained at least 0.1 point on one of the two SH-2. Radiant Silvergun stops after 4 passes instead of 7, about 19 minutes
  less, with the same native share. **Passes** set to 7 (`--passes 7`) asks for all of them.
- **A game that meets unknown code comes back to native code.** Power Slave slowed down when a pot exploded, and stayed slow: the effect's code had never been seen by the conversion, and the second SH-2 then found
  no way back from the interpreter. Every lasting loop is now such a way back, and functions named by a pointer are compiled in more games. Only the unknown code itself is interpreted: the native functions that called
  it wait, and each runs once whatever a quick state does meanwhile. The cases of a program's `switch` tables are compiled whole (Power Slave had met 52 of 515). A loaded quick state had the same cost.
- The patches of an engine apply in a data folder that lies inside a git repository too: git skipped them there without a word.
- **Said rather than silent:** a list of discs (`.m3u`) gives its first disc only, and the log says so; a damaged CloneCD control file is named with what is wrong in it.
- **Read again once:** the queue reads its discs again at the first start (READING_REVISION 14), so that a Saturn disc added before gets its machine.
- **What moves:** the Sega Saturn's stamp only. Games made with a developer build convert again; quick states of those are refused, cleanly.
