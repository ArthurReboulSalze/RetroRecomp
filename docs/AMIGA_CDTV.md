# Commodore CDTV

Supported from 1.20.0 (`cdtv`, by sanviler), on the owner's decision of 31 December 2026, after his play. It says what was checked, no more: three commercial discs of his own were converted, played, and are equal to the same machine
interpreted; eight more by the author. None of the three writes a save of its own, nobody finished a game, and a match over the network is not offered.
The window and the command line convert the discs, with **the player's own two ROMs** chosen in Options (a folder that
holds them, one file with both, or either file with the other beside it; `--cdtv-roms`). They are never supplied. Nothing was compared with a real
console: no time of its CD drive is known, and those are the first to check.

## 1. The discs

The containers are the Amiga CD32's, read by the same code ([AMIGA_CD32.md](AMIGA_CD32.md#1-the-discs)): CHD, CUE with its BIN files, ISO.

**What makes a disc a CDTV's.** It passes the three tests of a CD32's disc, and a file named `CDTV.TM` is in its root directory. A volume
whose system is `COMMODORE_AMIGA` (The Case of the Cautious Condor, Mud Puddle) is taken too when it has the trademark file. A CDTV title is no
longer taken for a CD32's by itself; the player who chooses the CD32 for it gets it there, since the console plays many of them. A title without that
file (one of 26 seen) goes to the CD32, and to the CDTV when the player chooses it. A disc with the CD32's own trademark file, of 1993, is never a
CDTV's: the machine cannot run it.

## 2. The machine

`native/amiga_cdtv` holds the board; the rest is `native/amiga_cd32`, built with `RR_CD_MACHINE=cdtv`:

- **vAmiga's Amiga 500** with 1 MiB of chip RAM and an ECS Agnus, no floppy drive, no clock, the extended ROM at `$F00000`.
- **The controller** (`cdtv_board.cpp`): the autoconfiguration board, the transfer of sectors into memory, its interrupts, the volume of the
  CD, the 2 KiB of battery memory at `$DC8000`. A copy waits while the console speaks to the drive, and loses no byte: its own check holds it, and the three discs converted on 25 December 2026 (Battlestorm, Defender of the Crown II, Psycho Killer) ran with it. Written from what the machine's own `cdtv.device` does with it.
- **The drive** (`cr511.h`, `cr511.cpp`) and **the port chip** (`tpi6525.h`): MAME's, rewritten ([notice](../licenses/mame-cdtv.md)). One thing is not MAME's: a stop of the music is told twice, under way
  then over, the second once the console has read the first. The ROM's `cdtv.device` 35.9 gives back the play it stops only then; told once, every read of the disc after it waited for ever, and Defender of the Crown II stayed at its map (30 December 2026).
- **A program may change the screen's rate** (`BEAMCON0`): a click or a button on Defender of the Crown II's first picture changes it between 50 and 60 Hz, as often as it is pressed. The window follows (`cd32_beat.h`).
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
channels, correlation above 0.99 wherever nothing else plays. On 27 December 2026 Paula's two
sides were exchanged ([why](AMIGA.md#left-and-right)); the disc's stay where they were (Battlestorm, 5,000 frames, whose music is the disc's: the same samples). The battery memory the ROM writes is accepted at the next start.


## 3. The conversion

The Amiga CD32's ([AMIGA_CD32.md](AMIGA_CD32.md)), by the same code, with the 68000's instructions and lengths:

```
python -B tools/amiga_cd32_convert.py --machine cdtv --roms <folder of the two ROMs> --out <folder> <disc> [<disc> ...]
```

The routes hold the joystick and the mouse together, since some titles listen to one and some to the other, then the joystick alone, and press three keys of the remote
control: Enter, 1 and Play. Every check of a CD32's conversion runs, on the CDTV's own machine and its 2 KiB of battery memory. The whole
conversion of an authored program, without a ROM, is `python -B tools/amiga_cd32_selftest.py --machine cdtv`.
On 24 December 2026 it passed on Windows and on a Debian 13 PC, with the same count of instructions on both. The same day the console was started from the real
ROMs with no disc on the two systems: the pictures of frames 200, 500 and 900 are the same files.
On 30 December 2026 Defender of the Crown II was converted on Windows and on Debian 13 with Retro-Anvil: every frame of its three routes is the same.

**The game** (`hostkit/adapters/rrhk_cdtv.c`, with `rrhk_amiga_cd.inc`, which the CD32 shares) is played as on the Amiga 500: the joystick
(arrows, S button A, D button B), the pad's Start as the remote control's Enter, the whole keyboard (Enter is the Amiga's Return), and the PC's mouse, taken by a click and freed by the middle button or Ctrl+Alt+M. Retro-Recomp's
keys are direct, as on a console (F1 help, F2 menu, F8 and F9 the quick states; since 1.20.0); the game gets the Amiga's F1 to F10 with Ctrl, or every key with Ctrl+Alt+K
([CONTROLS.md](CONTROLS.md#the-amiga-cd32-and-the-cdtv)). **A game made for the mouse** is played with the pad from its first second: the pad is the joystick and the mouse at once, as the remote control is either, unless the
routes of the conversion showed that the disc hears one of them only or stops on the other. **Ctrl+Alt+J**, or **Acts as** at the top of player 1's gamepad page, changes it. The rest of the remote control is not offered: its keypad digits and its Enter are those of the PC's keypad, and its Escape is
the Escape key after Ctrl+Alt+K; Play, Stop, Forward and Reverse have no key. Player 2's pad is a joystick in the mouse's port. On **Both**, the first pad presses that port too until a second one has played: **if a second player moves by itself, press Ctrl+Alt+J** (the joystick alone). The real
remote control was one or the other, by a switch.

**Converted by its author on 23 December 2026**, on Windows, 4 to 6 minutes each: Turrican, Tie Break, Defender of the Crown, Lemmings, SimCity, Battlestorm, The Town
With No Name and Trivial Pursuit (two discs, two games). Start sent Return then; it sends the remote's Enter since. Every check passed and no instruction was interpreted on the three routes. Their pictures show play in Turrican, SimCity,
Battlestorm and, with clicks chosen by hand, the first level of Lemmings, which listens to the mouse only; longer runs of it still interpret some code.

**Known:** Tie Break stays on a black screen when the mouse is clicked several times while it starts, native or interpreted; with the joystick alone it reaches its tournament
menu. Whether a real CDTV does the same is not known.

## 4. What is missing

- What the CD32 lacks too: several discs in one game, a disc in a ZIP, two players on two PCs (not planned for 1.20.0) ([AMIGA_CD32.md](AMIGA_CD32.md#4-what-is-missing)).
- **The drive's real times**: an answer takes four lines and a seek the time of a CD32's. No time of this drive is known.
- A game that writes a save of its own: none of the three discs at hand does. The memory is read again at a later start: with the console's screen position changed in the file, Defender of the Crown II's picture
  moves by as much.
- The memory card, the clock and the front panel; Play, Stop, Forward and Reverse of the remote control have no key.
- The extended ROMs 2.x: none was tried.

## 5. The five measures

A game's reference is our own machine, interpreted: it proves that the native code changes nothing, not that the machine is the console's.

### A second core: RR-Chips

As on the Amiga CD32 ([there](AMIGA_CD32.md#a-second-core-rr-chips), with what the comparison leaves out): vAmiga is this machine's core and what « Automatic » gives; **RR-Chips** is the second choice, experimental, on the Options page, with
`--cdtv-core chips`, or « Reconvert with RR-Chips… » on one game. The chips are those of our Amiga 500, with the Agnus of 1 MiB and OCS Denise, 1 MiB of chip RAM and no floppy drive; the board, the CR-511 drive, the port chip and the CD's sound are
the same files as on vAmiga. A game's 2 KiB of battery memory is the same file for both cores. One commercial disc has gone through a whole conversion with it, Defender of the Crown II, and the owner played it on 31 December 2026; three more have played its routes, below.

`tools/amiga_cd32_chips_selftest.py --machine cdtv` compares the two machines on random programs of its own, with no ROM: the controller's and the 6525's registers, the drive's commands and transfers, the interrupts, code in the extended ROM
and RESET. On 30 December 2026 (Linux, GCC), 200 programs of 100 frames, half at 50 Hz and half at 60 Hz: the same registers, clock, RAM and picture in all. As on the CD32, a button held and the mouse's counters across a RESET are forgotten
by vAmiga and kept here.

**With commercial discs**, the same day (Linux, the player's own ROMs, every instruction interpreted, the chips « like vAmiga »): Lemmings, SimCity and Turrican on the conversion's three routes, 12,000 frames each at 50 Hz and as many at 60 Hz.
Picture, RAM and registers are the same in all 72,000. Processor time a frame: Turrican as much as vAmiga, Lemmings 93 % and SimCity 85 %.

**A whole conversion on Windows**, 31 December 2026: Defender of the Crown II, standard level, three routes, 10,500 frames, no instruction interpreted; its quick states, its restart and its saves pass their checks. « Like vAmiga », nothing differs in the route that presses nothing. In the two others, 11 pictures
of 4,500, where the press on « Commodore presents » takes the console to 60 Hz: vAmiga leaves its own chequerboard in the rows it did not draw, these are black here. When the game leaves that picture an interrupt falls some instructions earlier or later: a few words left under the stack differ, for one frame and for 19,
and the registers in one. The same disc past its map, 9,000 frames with the mouse's button: the same, no more. Each core reads the battery memory the other wrote, and the two write the same. In the window, one press on that picture and 5,500 frames: no gap in the sound. Processor time a frame: 93 % of vAmiga's native game (a tendency, the PC in use).
