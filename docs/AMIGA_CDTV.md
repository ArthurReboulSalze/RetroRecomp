# Commodore CDTV

Experimental (`cdtv`, from 23 December 2026): the window and the command line convert the discs, with **the player's own two ROMs** chosen in Options (a folder that
holds them, or one file with both; `--cdtv-roms`). They are never supplied.

## 1. The discs

The containers are the Amiga CD32's, read by the same code ([AMIGA_CD32.md](AMIGA_CD32.md#1-the-discs)): CHD, CUE with its BIN files, ISO.

**What makes a disc a CDTV's.** It passes the three tests of a CD32's disc, and a file named `CDTV.TM` is in its root directory. A volume
whose system is `COMMODORE_AMIGA` (The Case of the Cautious Condor, Mud Puddle) is taken too when it has the trademark file. A CDTV title is no
longer taken for a CD32's by itself; the player who chooses the CD32 for it gets it there, since the console plays many of them. A CD32
disc is never a CDTV's: the machine cannot run it.

## 2. The machine

`native/amiga_cdtv` holds the board; the rest is `native/amiga_cd32`, built with `RR_CD_MACHINE=cdtv`:

- **vAmiga's Amiga 500** with 1 MiB of chip RAM and an ECS Agnus, no floppy drive, no clock, the extended ROM at `$F00000`.
- **The controller** (`cdtv_board.cpp`): the autoconfiguration board, the transfer of sectors into memory, its interrupts, the volume of the
  CD, the 2 KiB of battery memory at `$DC8000`. Written from what the machine's own `cdtv.device` does with it.
- **The drive** (`cr511.h`, `cr511.cpp`) and **the port chip** (`tpi6525.h`): MAME's, rewritten ([notice](../licenses/mame-cdtv.md)).
- **The player's two ROMs**, Kickstart 1.3 (34.5) and extended ROM 1.0, 256 KiB each: told by their SHA-1, never supplied. The extended ROMs
  2.x are not taken: none was tried.

```
python -B tools/amiga_cd32_reference.py --machine cdtv --roms <folder of the two ROMs> --disc <disc> --frames 1500 --shot 1400
```

On 23 December 2026, with real ROMs, it started to the machine's own screen with no disc in the drive. Of 29 titles run for a minute in PAL, 28
reached their own pictures, 21 of them with sound in the last second, and the first level of Turrican answered the joystick. No game was played through, and nothing was compared with a real CDTV.

**Known:** Xenon 2 - Megablast stops in PAL before its program loads: Workbench's screen, interlaced by the disc's own preferences, leaves 6 KB
less in one piece than the program asks for (AmigaDOS error 103). In NTSC (`--ntsc`) it starts. Whether a real PAL CDTV does the same is not known.

The mouse (port 1), the joystick (port 2) and the keyboard, which the remote control's digits and playing keys go through, answer: a menu of Classic
Board Games clicked, a page of Mud Puddle chosen with a digit.

The CD's sound was compared with the disc in five games (Battlestorm, Defender of the Crown II, Prehistorik, SimCity, Tie Break): the right place, both
channels, correlation above 0.99 wherever nothing else plays. The battery memory the ROM writes is accepted at the next start.

Not done: the memory card, the clock, the front panel, a drive's real times (an answer takes four lines, a seek the time of a CD32's).

## 3. The conversion

The Amiga CD32's ([AMIGA_CD32.md](AMIGA_CD32.md)), by the same code, with the 68000's instructions and lengths:

```
python -B tools/amiga_cd32_convert.py --machine cdtv --roms <folder of the two ROMs> --out <folder> <disc> [<disc> ...]
```

The routes hold the joystick and the mouse together, since some titles listen to one and some to the other, then the joystick alone, and press three keys of the remote
control: Enter, 1 and Play. Every check of a CD32's conversion runs, on the CDTV's own machine and its 2 KiB of battery memory. The whole
conversion of an authored program, without a ROM, is `python -B tools/amiga_cd32_selftest.py --machine cdtv`.

**The game** (`hostkit/adapters/rrhk_cdtv.c`, with `rrhk_amiga_cd.inc`, which the CD32 shares) is played as on the Amiga 500: the joystick
(arrows, S button A, D button B), Enter as Return, the whole keyboard, and the PC's mouse, taken by a click and freed by the middle button or Ctrl+Alt+M. F1 to F10 are the
game's and Retro-Recomp's keys are under Ctrl (Ctrl+F1 help, Ctrl+F2 menu, Ctrl+F8 and Ctrl+F9 the quick states); Ctrl+Alt+K gives every key to the game
([CONTROLS.md](CONTROLS.md#computer-function-keys-the-computers)). The remote control is not offered: its keypad digits and its Enter are those of the PC's keypad, and its Escape is
the Escape key after Ctrl+Alt+K; Play, Stop, Forward and Reverse have no key. Player 2's pad is a joystick in the mouse's port.

**Converted on 23 December 2026**, on Windows, 4 to 6 minutes each: Turrican, Tie Break, Defender of the Crown, Lemmings, SimCity, Battlestorm, The Town
With No Name and Trivial Pursuit (two discs, two games). Every check passed and no instruction was interpreted on the three routes. Their pictures show play in Turrican, SimCity,
Battlestorm and, with clicks chosen by hand, the first level of Lemmings, which listens to the mouse only; longer runs of it still interpret some code.

**Known:** Tie Break stays on a black screen when the mouse is clicked several times while it starts, native or interpreted; with the joystick alone it reaches its tournament
menu. Whether a real CDTV does the same is not known.

A game's reference is our own machine, interpreted: it proves that the native code changes nothing, not that the machine is the console's.
