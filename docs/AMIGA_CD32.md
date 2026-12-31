# Amiga CD32

Supported from 1.20.0 (`cd32`, by sanviler), on the owner's decision of 31 December 2026, after his play. It says what was checked, no more: four commercial discs of his own were converted, played, and are equal to the same machine
interpreted; twelve more by the author. Nobody finished a game, and a match over the network is not offered.
The window and the command line convert the discs, with **the player's own two ROMs** chosen in Options (a folder that
holds them, one file with both, or either file with the other beside it; `--cd32-roms`). They are never supplied. Nothing was compared with a real console: the
times of the CD drive and of Akiko's transfers are modelled, and are the first ones to check. WHDLoad installs of CD32 games are another road and already convert, for the
Amiga 1200 ([AMIGA.md](AMIGA.md#1-what-is-converted-and-what-is-not)).

## 1. The discs

| Container | Read |
|---|---|
| CHD (version 4 or 5) | yes, sectors of 2,048 bytes included (`MODE1` tracks, as a CHD made from an ISO holds) |
| CUE sheet with its BIN files (one or several) | yes |
| ISO of 2,048-byte sectors | yes; such a dump has lost the disc's audio tracks |
| A single raw BIN without its sheet | yes, its data track only |

The readers are the converter's common ones (`psx_disc`, `cd_chd`); `retrorecomp/amiga_cd32_disc.py` adds the `MODE1` track of a CHD, which
the common reader refuses. It is added there because the common reader is part of every disc machine's stamps.

**What makes a disc a CD32's.** What it holds, never its name or extension:

1. its ISO 9660 volume names the system `CDTV` (or `CD32`): the CD32 discs read so far all say `CDTV`;
2. the volume descriptor holds the options of the mastering tool (ISOCD), and the `TM` one gives the size and the sector of a trademark file;
3. that file is one of Commodore's. Jim Power in Mutant Planet and Metro Siege give its sector and a size of 0: the file is there and is read.

A disc that passes 1 but not the others is refused with that reason. Six CD32 discs were read on 22 December 2026, all recognised:

| Disc | Tracks | Trademark file |
|---|---|---|
| Alien Breed 3D (Europe) | data, 5 audio | the CDTV's, 1990 |
| Beneath a Steel Sky (Europe) | data | the CD32's, 1993 |
| Cannon Fodder (Europe) | data, 1 of Mode 2 (played by the disc's `cdmpeg` program) | the CDTV's, 1990 |
| Shadow Fighter (Europe) | data, 14 audio | the CD32's, 1993 |
| Ultimate Super Skidmarks | data, 2,048-byte sectors | the CD32's, 1993 |
| Worms (Europe) | data, 7 audio | the CD32's, 1993 |

**A CDTV title** passes the three tests too, and CD32 games hold the CDTV's trademark file. A file named `CDTV.TM` in the root directory tells
it: such a disc is the [Commodore CDTV](AMIGA_CDTV.md)'s, and a CD32's only when the player chooses that console for it. The identity keeps which
trademark file was found (`trademark`) and which machine the disc was made for (`made_for`).

A game's identity is the digest of the disc's tracks: a CHD and the CUE and BIN set it was made from are one game. A 2,048-byte dump
and a raw dump of the same disc are two, since the first has left out what the second keeps.

## 2. The machine

`native/amiga_cd32` is the console in a run without a window (`tools/amiga_cd32_reference.py`, with `--disc` for a disc in the drive):

- **vAmiga's Amiga 1200**: 68EC020, AGA, 2 MiB of chip RAM, with the extended ROM at `$E00000`, no floppy drive and no clock.
  `retrorecomp/amiga_cd32_vamiga.py` gives a copy of the Core one port at `$B80000`; the Core of the Amiga 500 and 1200 has none of it. The copy differs in two more
  things games showed: the ROM stays hidden once the Kickstart has hidden it (the bit that maps it on an Amiga 500 mutes the CD here),
  and the internal floppy drive is really absent, which leaves its memory to the game. The blitter busy from the write that starts it is the
  Amiga 1200's too (`amiga_vamiga.py`). Since 30 December 2026 the copy also counts the second playfield's colours from the pixel they are moved at: Dangerous Streets
  moves them at the start of each line and had its backgrounds in wrong colours above one straight line; the same stage in MAME 0.289 has the colours the game has now.
- **Akiko** (`akiko.h`, `akiko.cpp`): the identifier, the chunky-to-planar converter, the 1 KiB memory of the saves and the drive with
  its controller: the table of contents, seeks, reading at one and two times the speed, the transfer of sectors, the subcode, and the play
  of a sound track with its pauses and its position. Rewritten from CopperScreen (MIT), whose author names
  WinUAE as his reference for this chip ([notice](../licenses/copperscreen.md)).
- **The CD's sound** (`cd32_sound.h`, `cd32_sound.cpp`): the disc's 44,100 samples a second follow the console's clock and are brought to
  the Amiga's 48,000 with a 64-tap low-pass, then added to Paula's. The mute is the first bit of CIA-A's port.
- **The disc** (`cd32_disc.h`, `cd32_disc.cpp`): the converter's common disc pack. The drive reads whole sectors of 2,352 bytes; what a
  2,048-byte dump has left out (sync, address, error codes) is made again.
- **The player's two ROMs**, Kickstart 3.1 (40.60, CRC-32 `1E62D4A5`) and extended ROM (40.60, CRC-32 `87746BE2`), 512 KiB each: told by
  their SHA-1, in two files or one, never supplied (`retrorecomp/amiga_cd32_rom.py`).

On 22 December 2026, with real ROMs, it started to the console's animation and music in PAL and in NTSC (the picture up after 500 frames
in PAL). The pad opened the console's own save manager and left it, and the ROM wrote its 1 KiB of saves. Two runs gave the same pictures
and the same sound. The console's screen has the place and the width WinUAE gives it (358 lores
pixels, from a picture of it); it is interlaced, and the run's pictures weave its two fields. Nothing was compared with a real console; the times of the drive and
of Akiko's transfers are the ones to check first.

**With a disc**, the same day, about 25 commercial discs were started, with some presses of the pad:

- Ultimate Super Skidmarks (CHD) goes through its menu and its choice of track, and a race was driven. Its menu takes about 36 seconds:
  it reads the disc some 90 times, with a seek each time.
- One disc of each container reaches play: Super Skidmarks (CHD), Exile (CUE and BIN), Pinball Prelude (ISO).
- Cannon Fodder reaches its first mission; Alien Breed 3D its question for the manual's code; Superfrog and Super Stardust their introduction.
- **Apidya** (an unofficial disc) stops at the AmigaDOS prompt: its program asks for more memory than the console has.

A run is a start and a few presses, not a game played through.

**The CD's sound**, on 23 December 2026: what the run gave was compared with the samples of the track on the disc. In Shadow Fighter,
Super Stardust, The Chaos Engine, Pinball Fantasies, Exile, Banshee, Zool and Super Street Fighter II Turbo it is the track asked for, on its two
sides, at a constant level, and what differs is 50 to 73 dB below it wherever Paula is silent. In Shadow Fighter a fight was started too, with its own track under the effects.
Two things are choices, not measures: a
disc at full scale is as loud as two of Paula's channels at their loudest, and the head takes the same time to reach a track of sound as to reach data.
On 27 December 2026 Paula's two sides were exchanged ([why](AMIGA.md#left-and-right)) and the disc's were not: the console's own music, 1,300 frames, is the
same sample for sample with its sides exchanged, and a disc written for the test keeps its left tone on the left (`CH1OUT` of the console's converter goes to the left jack too). In
Pinball Illusions, 6,000 frames, every sample of Paula's is exchanged.

`native/amiga_cd32` starts the machine by itself because the Amiga's session starts WHDLoad installs only. The two are meant to become
one when that session starts from a Kickstart.

### A second core: RR-Chips

vAmiga is this machine's core and what « Automatic » gives. **RR-Chips**, our own Amiga chips ([native/amiga_chips](../native/amiga_chips/README.md), MIT, contributed by sanviler), is the second choice, experimental:
on the Options page, with `--cd32-core chips`, or « Reconvert with RR-Chips… » on one game. One commercial disc has gone through a whole conversion with it, Rise of the Robots, and the owner played it on 31 December 2026; four more have played its routes, below.

- `cd32_chips.cpp` is a second machine behind `cd32_machine.h`: the chips of our Amiga 1200 with this console's board. Akiko, the drive, the CD's sound, the disc and the window are the same files as on vAmiga;
  what both make of a frame is in `cd32_frame.h`. `RR_CD_CORE` chooses at build time.
- The chips have a door for such a board (`RrBoard`): its ROM, its addresses, a call per line, the level 2 interrupt, RESET, and no floppy drive.
- The conversion is the one of section 3, on our machine: the reference, the native game, its compressed copy, its quick states, its restart and its saves. Then the delivered game plays the same routes once more with the chips « like vAmiga »,
  against vAmiga (`retrorecomp/amiga_cd32_chips.py`); the report's `vamiga_comparison` counts the frames that differ. This says how near two emulated machines are, not how near the real one.
- A game's 1 KiB of saves is the same file for both cores. Quick states are each core's own, in a file of its own (RR-Chips' end in `-rr-chips.rrstate`), and so is the play record (`cd32-<game>.chips.rrfb`).
  A last session always goes with the saves it knew: one written since on the other core sets it aside, and no save is lost.
  When the save file cannot be written at the close, the session goes with the save the file still holds: the next start loads it and writes the newer one.

`tools/amiga_cd32_chips_selftest.py` compares the two machines on random programs of its own, with no ROM: Akiko's registers in bytes, words and longs, its converter, the drive's commands and transfers, the interrupts, code in the
extended ROM and RESET. On 30 December 2026 (Linux, GCC), 200 programs of 100 frames, half at 50 Hz and half at 60 Hz: the same registers, clock, RAM and picture in all. These programs do not read CIA A's event counter:
vAmiga lets an idle CIA sleep and shows a new count late, ours at once. In 100 others that read it six differed, all by that count. Left out of the comparison: the clock of the first frame (it ends before the first instruction), the picture of a frame a RESET cuts short (vAmiga has none) and the sound, which two mixers never give alike.
A button held and the mouse's counters across a RESET are forgotten by vAmiga and kept here.

**With commercial discs**, the same day (Linux, the player's own ROMs, every instruction interpreted, the chips « like vAmiga »): Banshee, Shadow Fighter, Super Stardust and Ultimate Super SkidMarks on the conversion's routes, 12,000 frames each at 50 Hz and
4,500 at 60 Hz. The RAM is the same in all 66,000. The picture differs in one frame of each start, while the ROM's logo goes out: FMODE changes in the middle of a line (about 1,000 of its 204,480 pixels, half of them on one line); vAmiga works such a line out again from its beginning. At 60 Hz it differs in one more,
where the program goes to 50 Hz and vAmiga shows its own chequerboard for a frame. The registers with the clock differ in some of the first eight frames, before the first picture. A frame's sound lasts as long as its picture's standard says, 50 or 60 Hz, as in vAmiga, whatever the console's crystal: the window's clock reads it (`cd32_beat.h`). Processor time a frame: 67 to 93 % of vAmiga's.

**A whole conversion on Windows**, 31 December 2026: Rise of the Robots, standard level, three routes, 10,500 frames, no instruction interpreted; its quick states, its restart and its saves pass their checks. « Like vAmiga », the RAM is the same in every frame, the picture differs in one a route
(538, the logo going out) and the registers in six of the first eight. As shipped, 202 pictures of the console's own start differ, all before the game's first one; then none. The memory of the saves it writes is the same as with vAmiga. Processor time a frame: 96 % of vAmiga's native game (a tendency, the PC in use).

## 3. The conversion

`retrorecomp/amiga_cd32_conversion.py` (`tools/amiga_cd32_convert.py --roms FOLDER --out FOLDER IMAGE...` converts several discs in one go for a developer). The game's own program runs on the
player's own ROMs, from the start of the console; nothing of it is replaced or changed.

1. The disc goes into the common pack, whatever file it came in, and vAmiga's Core is built, once for every game.
2. Two routes of the pad (one plays, one touches nothing) run with every instruction interpreted. Each distinct instruction is noted, the game's and the ROMs'.
3. The native code is written from them by the Amiga's generator (`amiga_codegen.py`), with what a sweep of the memory reaches from them. The words of the player's
   ROMs and disc stay in the private work folder and in the player's own game.
4. The same routes run on the native build: processor, memory, picture and sound must be the same on every frame. What has no native code runs on the interpreter,
   counted, the game's and the ROMs' apart.
5. The disc is attached after the program, and the delivered file is compared again. In fresh processes, a quick state must go on the same, the console's memory
   for saves must be found again, damaged files of both must be refused, and a restart in the middle of a route must be the run of a fresh start.

"Native" is what it is for the Amiga 500 and 1200: the Core's own processor code specialised for each instruction, not a translation ([AMIGA.md](AMIGA.md)).

**The game** (`cd32_game.cpp`, `hostkit/adapters/rrhk_cd32.c`) is the host kit's window with two pads of seven buttons. It shows the display window the program opens,
in the middle and with no less around it than a standard screen (`cd32_view.h`); the machine's own picture, which the checks compare, stays whole. On the keyboard: S red, D blue, A yellow,
W green, E forward, Q reverse, Enter play, as on the Amiga 1200. On a pad the four colours stand as on the console's own: red at the bottom, blue right, green left, yellow top (since 1.20.0). **A game made for the mouse** is played with the pad too, without a setting: the conversion has a route with the mouse alone, and where the disc hears it and not the pad, the pad is the mouse
(stick and directions move the pointer, A and B click; Play and the four other buttons stay the console's). **Ctrl+Alt+J**, or **Acts as** at the top of player 1's gamepad page, changes it, per game. Retro-Recomp's keys are direct, as on a console (F1 help, F2 menu; since 1.20.0); the game gets the Amiga's F1 to F10 with Ctrl, or every key with
Ctrl+Alt+K (`rrhk_amiga_cd.inc`, [CONTROLS.md](CONTROLS.md#the-amiga-cd32-and-the-cdtv)). F8 and F9 take and give back the whole machine, with the drive and the sound in play. The console's 1 KiB of saves is a file
beside the game (`datas/saves`), written when a game writes it; a restart keeps it. Pinball Illusions keeps its best scores there and shows them again at a later start (30 December 2026).

The seven buttons of both pads reach the game: read one by one, as `lowlevel.library` does, and red and blue as the two buttons of a joystick.

A game is named after its file. It gives back the ROMs and the disc it was made from when they are no longer on the PC, for a new conversion
(`firmware_back.py`, `rom_from_export.py`).

`tools/amiga_cd32_selftest.py` does the whole conversion of an authored program and an authored disc: no ROM is needed (`--core chips` for RR-Chips).
On 24 December 2026 it passed on Windows and on a Debian 13 PC, with the same count of instructions on both. The same day the console was started from the real
ROMs with no disc on the two systems: the pictures of frames 200, 500 and 900 are the same files.
On 30 December 2026 Dangerous Streets was converted on Windows and on Debian 13 with Retro-Anvil: processor, memory, picture and sound of every frame of its three routes are the same.

**Converted by its author on 23 December 2026**, on Windows, 4 to 10 minutes each, every check above passed. He played four of them by hand: Banshee, Ultimate Super Skidmarks, Jim Power in Mutant Planet and Alien Breed 3D, past its question for the manual's code:

| From | Games |
|---|---|
| CHD | Shadow Fighter, Ultimate Super Skidmarks, Super Stardust, The Chaos Engine, Superfrog, Alien Breed 3D, Jim Power in Mutant Planet, Metro Siege |
| CUE and BIN | Exile, Banshee, Cannon Fodder |
| ISO | Pinball Prelude |

No instruction was interpreted on the routes, but for 31 in Alien Breed 3D: after a wrong answer to the question for the manual's code, which the route
cannot know, the game crashes on purpose and runs on from an odd address, where no native code is made. With the right code it plays; both its routes were silent.
Superfrog's route without the pad is silent too, and its picture stops after 477 frames. The sweep of Metro Siege stopped at its limit of 150,000
instructions: the interpreter may be needed further in the game. Pinball Prelude (an unofficial disc) shows noise for a moment between its loader and the table;
it was not compared with another emulator. Ultimate Super Skidmarks takes about 40 seconds to reach its menu, on the drive's modelled times: they were not compared with a real console.

## 4. What is missing

- **Several discs in one game**: each disc is a game of its own. The five other points below are the CDTV's too.
- **A disc kept in a ZIP** is not read: unpack it first. The converter's common reader (`disc_zip.py`, a CUE sheet and its BIN files) does it for four other machines and is not called here.
- **Two players on two PCs**: not planned for 1.20.0. Two pads on one PC work.
- **A comparison with a real console**: the times of the drive, of a seek and of Akiko's transfers are modelled.
- **Sprites whose palette is changed at the start of each line** (`BPLCON4`, by the Copper) would have the next line's: vAmiga reads the register when it draws the line. The playfields were corrected
  ([above](#2-the-machine)); no disc seen shows this one. `BRDSPRT` is read the same way.
- The time-of-day clock of CIA-A follows the picture; on the console Akiko drives it.

Not planned: the Digital Video (FMV) module.

## 5. The five measures

Native code, CPU fidelity, hardware fidelity, gameplay validation and physical latency: only the first is counted, in each conversion's report. The reference is
our own machine, interpreted: it proves that the native code changes nothing, not that the machine is the console's.
