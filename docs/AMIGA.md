# Commodore Amiga

Supported profile (`amiga`) since 1.7.5, on the owner's decision of 14 November 2026 (opened as experimental in 1.7.0): the converter
offers it when the installation carries the Amiga files, and its paths travel through the shared base (section 6). It converts an Amiga 500 game installed for WHDLoad into a standalone Windows
executable, with guarded native code for the 68000 code the game runs from RAM and a counted interpreter for everything else. The Amiga
1200 has a profile of its own, supported since 1.7.8 ([section 7](#7-the-amiga-1200-a1200)).
Nothing here says that a game plays completely, that the hardware is reproduced faithfully or how long input takes to reach the
screen: those are separate measures, listed below with what is known of each.

**What "native" means here.** The game runs on a complete machine emulated inside the executable, with its chips, their timing and its 68000, Moira: RR-Chips, our own chips, for a new game, or
vAmiga for an Amiga 500 install that needs a Kickstart, a game made before 1.20.0 or by your choice ([the two cores](#a-second-core-rr-chips)). Only the
68000 instructions that the conversion saw running (the player's Kickstart included) become native code, per opcode behind a guard: translated C for the forms the translator
knows (about 99 % of what four games execute), Moira's code specialised for the others, the two counted apart. The translation stops at the CPU: its bus functions, the custom chips, the CIAs and the floppy drive are the core's own code, emulated. With vAmiga, the Blitter's copy blits of the shapes a conversion saw run its own microprogram compiled for that shape (specialised routines, not a translated program, with their own counters). So the native share below measures how much CPU code avoids the
core's interpreter; it cannot be compared with the figures of a machine whose game code is translated, and it says nothing about hardware fidelity. See [ARCHITECTURE.md](ARCHITECTURE.md#machines-that-run-on-an-emulator-core).

## 1. What is converted, and what is not

| Converted | Not yet |
| --- | --- |
| Amiga 500 (68000, OCS/ECS) games installed for WHDLoad: one `.lha` (or `.lzh`) archive holding exactly one `.Slave` and the game's files or `Disk.N` images, or the same install on a hard-disk image (`.hdf`, one OFS volume, 1.20.0) | Installs that accept only the Kickstart 3.1 of the Amiga 1200 or 4000 (6 of the library's installs without a 68020/AGA flag: they convert for the Amiga 1200); the installs that also need resload calls the layer lacks stop with the call's number |
| Installs that need a Kickstart 1.3 (in the slave header or through `resload_LoadKick`), with the player's own image chosen in Options (section 2a). First milestone: about 230 of the library's installs ask for Kickstart 1.x and no resload service the layer lacked (1,280 ask for 1.3 in all); `resload_Examine`, `ExNext` and `ListFiles` are answered too: none of the Kickstart installs converted through the converter calls them (the five of section 3 and the 1.7.1 checks); tested on authored data only | The installs whose slave asks for a registered WHDLoad for an option of their icon (section 2c) |
| WHDLoad installs of CD32 games kept in a CD32 folder, on the Amiga 1200, with the seven-button CD32 pad (1.15.0: red, blue, yellow, green, forward, reverse and play, read as lowlevel.library reads them; also for an install whose slave names lowlevel.library or says CD32; autofire, Ctrl+F6, applies to every button of the pad, the shoulders too) | CD32 disc images (a machine of its own: [AMIGA_CD32.md](AMIGA_CD32.md)) |
| The joystick (port 2, two buttons); port 1, the mouse (captured on a click) or, since 1.7.5, the second player's joystick (the device used last holds the port, as when a mouse is unplugged for a two-player game; « Mouse port » on player 2's pad page keeps it on one; the game itself chooses one or two players in its own menu, as the F1 help says); player 1's gamepad as the mouse, for a game that reads the mouse only (1.20.0: « Acts as » on player 1's pad page, Joystick by default, kept per game; not on a CD32 install, whose pad would lose its other buttons); the keyboard; quick states (Ctrl+F8 and Ctrl+F9) and the files an install saves | Floppy games kept as IPF; hard-disk images on the Fast File System, partitioned (RDB) or started from their own startup-sequence without WHDLoad; CDTV. The Amiga 1200 (68020, AGA) has its own profile ([section 7](#7-the-amiga-1200-a1200)) |
| Games on floppy disks, for the Amiga 500 and, when a name says AGA, the Amiga 1200 (`.adf`, `.adz`, `.dms`; several disks as loose files, a `.zip` or an `.m3u`, which may also list one `.zip` for each disk), with the player's own Kickstart (section 2d) | `.ipf` images; a disk whose copy protection is not in its image |
| Windows; Linux (`linux = 'witnessed'`): two conversions checked on a Debian 13 PC with the system GCC (9 November 2026, routes of 3,000 frames; Rick Dangerous: 0 interpreted; Civilization, with the player's Kickstart: 19, all the Kickstart's; both validated on both routes, compressed copy and quick state included, every frame compared equal to the Windows run of the same inputs), not played there | A panel on Linux: two installs were run there, none played |
| | Qualified shared paths: the Amiga shares its paths since 1.7.5, none is qualified in the base yet |

A `.lha` that holds no slave is refused with a sentence. With several slaves (40 of the 4,788 archives of the maintainer's library), the one
named as the install's folder is the game and its intro, editor or helper slaves stay aside (25 of the 40; the report names the slave used, and the others in `other_slaves`);
when that same slave is also kept in the data folder, the copy in the install's folder is taken (4 of the 40). An archive where no single
slave is named so, a collection such as Dizzy Collection, Populous 2 & Challenge Games or Time Runners Series (11 of the 40), is never
guessed: from 1.15.0 each of its slaves is a game of its own, one row each, with its own identity (the SHA-256 of
« archive SHA-256:slave member name »), report, library folder and export, titled with the slave's own name
([variants](ARCHITECTURE.md#variants-one-file-several-games)); before, it was refused (« Unknown console »). A machine is chosen per
archive: the Amiga 1200 when it sits in an Amiga 1200 folder, or when one of its games asks for a 68020 or AGA, accepts only a Kickstart made for a 68020, or is one of three installs
that need one without saying so (BMX Simulator, Fusion, Raider, Steel, Suspicious Cargo). The install's folder is found wherever it sits in the archive (1.15.0): inside
another folder or with its release in its name (`3DPool_v1.2_0621/`). The archive's file name never decides: several slaves at the
archive's root are several games, whatever the archive is called. Known limit (plausible, none in the maintainer's library): a
collection whose games sit in sub-folders, where exactly one slave bears its sub-folder's name, is read as that one game.
The archive's first folder is still asked first: on the 4,788 archives the same 29 slaves are chosen and the same 11 archives refused.
The detection and the conversion choose with the same rule (`amiga_whdload.slave_choice`, 1.10.0). The archive is read in place and never
changed. An install that asks for a Kickstart uses the player's own image (section 2a); Retro-Recomp supplies none, fetches none
and shares none. The player supplies the install; Retro-Recomp publishes no game, no disk and no firmware.

## 2. How the conversion works

1. **Reading the install.** `retrorecomp/amiga_lha.py` lists and extracts the members of the archive (LHA levels 0 to 2, methods
   `-lh0-` and `-lh5-` to `-lh7-`, CRC-16 checked); `retrorecomp/amiga_whdload.py` reads the slave's AmigaDOS hunk file and its
   `ws_` header (memory sizes, flags, the Kickstart it asks for) and lays out the install: the slave, its data folder, the disk
   images. The data folder is the one the icon's `DATA` ToolType names when the archive has it (1.7.2), else the one `ws_CurrentDir` names (Drakkhen's slave names none,
   its icon says `DATA=data`). The identity of a game is the SHA-256 of the archive.
   A hard-disk image (`.hdf`, 1.20.0) is read by `retrorecomp/amiga_hdf.py` instead: one AmigaDOS volume on the Original File System
   (`DOS\0`), no partition table, the install's folder as the volume's name. `retrorecomp/amiga_media.py` chooses the reader from the
   file's bytes, never its name, and lists the volume as an archive of the same install (`<volume>/<path>`), so everything after it is
   the same code. These images name the main slave `game.slave`, the name the launcher they were made for starts; the listing gives it
   back the name an icon of its folder gives (`SLAVE=`) and the volume lacks, when exactly one exists, so its icon and the choice
   among several slaves follow the archive's rules. Every block read is checked (type, checksum, order and owner of the data blocks):
   an image with one wrong block is refused with the file's name, never read around. The identity is the SHA-256 of the `.hdf`.
2. **No WHDLoad, no Kickstart.** WHDLoad is closed source with all rights reserved; it is neither run nor copied. The slave is a
   68000 program that calls a table of `resload_*` services, so `native/amiga_whdload/` answers those calls itself (our own MIT
   code, written from the public autodoc; every call is counted and a service it does not provide is refused with its number,
   never answered with a pretended success). The machine boots through an authored boot ROM that enters the slave in supervisor
   mode; an install that needs no Kickstart runs no code from Commodore's firmware.
2a. **The player's Kickstart** (decisions of 6 November 2026). Options > Machines > Commodore Amiga takes one file or a folder of images
   and a Check button; images are recognised by content (`retrorecomp/amiga_kickstart.py`: plain, doubled, byte-swapped, and
   Cloanto Amiga Forever files with their `rom.key`, decoded in memory), by size and CRC-32 for the version, size and CRC-16
   for a slave's request, SHA-256 as identity. A v16+ slave that names a Kickstart in its header gets it at the start of ExpMem
   before it starts, as WHDLoad does; an older one gets it from `resload_LoadKick`. WHDLoad relocates the image with hand-made
   `.RTB` tables, which we neither make nor ship: the image keeps the addresses it was built for, and vAmiga's own writable-ROM
   mechanism (the A1000's WOM, left unlocked) is pointed at the copy, so the ROM window `$FC0000-$FFFFFF` and ExpMem are one set
   of bytes, read and written by both addresses (the slaves write into the image through its ROM addresses). The Kickstart's
   code is native too (1.7.1): the library's private memory of that image keeps only the *addresses* of the instructions run (never a
   byte; `converter-kickstart-addresses.txt`). Since 1.7.2 the run's own observation of it (`<observations>.kick`) also keeps the words as
   they stood, a slave's patches included, but only in the conversion's private work folder beside the image, never in the library; the
   steps are written from those words and from the player's own image, in memory, so the generated source and the game built from it
   belong to that player's image alone. What still runs on the interpreter (an instruction not reached in the observed runs, or one a
   slave patched) is counted apart in the report (`kickstart_interpreted` and `kickstart_native` per route). The image is copied only into the
   conversion's private work folder and into the player's own export (resource 298), never into the repository, the library
   or a shared record; the report names it by numbers only. 256 KiB images (1.x), or a 512 KiB one a 68000 runs (the Kickstart 3.1 for the A500, A600 and A2000, section 2c).
   **Memory beyond the slow RAM** (1.7.1): an ExpMem too large for the 1.5 MiB of slow RAM at `$C00000` goes to a fast RAM board
   at `$200000` (up to 8 MiB; the slave area stays at `$C00000`), and the Kickstart copy and its ROM window follow it there. On the
   Amiga 1200 every ExpMem goes there since 1.20.0 (section 7); a
   BaseMem above 1 MiB gets 2 MiB of chip RAM. CUSTOM1 to 5 come from the install's icon.
2b. **The slave's keys** (1.20.0). WHDLoad always writes its own debug key into `ws_keydebug` before the slave starts (its autodoc, since
   version 17.0; the real WHDLoad 20.1 writes `$78`, a code no key sends); the session does the same. Left at the slave's value, most
   often 0, a game whose keyboard handler reads code 0 after a key (Project X SE, Unreal, the Turtles' coin-op game) was ended for
   debugging (`resload_Abort` reason 5).
   `ws_keyexit`, the key that quits (F10 or Del in most installs), gets the same code: no key ends a converted game, which has the player's
   menu for that, and the key goes to the game like any other. Here the converted game differs from WHDLoad on purpose, where only a
   `QuitKey` option changes it. A few slaves compare with a number of their own instead of `ws_keyexit`; when the comparison leads to
   `resload_Abort` with `TDREASON_OK`, at once or after one harmless instruction, its key is changed too (`rr_resload_remove_quit_key`; of 2,631
   different slaves read on 26 December 2026, 32 do). A slave that reached its quit by a longer path would keep its key.
   The slave's other keys (trainers, level skip, coins) and a Quit the game itself offers stay.

3. **The machine.** The games run on the Amiga machine of [vAmiga](https://github.com/dirkwhoffmann/vAmiga) (Agnus, Denise, Paula,
   the CIAs, the floppy drive), pinned at one revision and adapted at build time by `retrorecomp/amiga_vamiga.py`, which drives it
   frame by frame inside the game. Its 68000 core, Moira, is the reference CPU of the Amiga profile.
4. **Native code.** A conversion first runs the install on the interpreted machine and records the 68000 instructions seen
   executing from RAM. Each opcode seen becomes a form: written out as C by the translator (`retrorecomp/amiga_translate.py`), calling the machine's bus functions in the
   order and at the cycles of Moira's handler, or, for a form it does not know, the very template Moira dispatches the opcode to, compiled for that opcode alone (Moira's
   code specialised, not a translation). Chip-RAM contention stays exact either way. Each instruction seen runs its form and goes straight on to the instruction it knows comes next, when the CPU is
   there with that opcode latched and nothing is pending for a run loop. A form reads its extension words on the bus, so it is right
   for its opcode at any address, and the guard is the latched opcode alone: unpacked, patched or self-modified code that changes an
   opcode goes back to the counted interpreter, and any other rewritten word needs no tracking (`retrorecomp/amiga_codegen.py`). Beyond what ran, a sweep over the memory each
   route left adds what branches lead to and the rest of the 4 KiB pages where code ran, with the same guard; a swept instruction counts apart when it runs
   (`final_checks.native_swept`), and no route proves those that did not run. Code that is not in memory when a route ends, not loaded yet or already overwritten, cannot be swept.
   The sweep stops at 150,000 instructions per conversion. When more is reachable, the bound is shared equally between each memory image's branch walk and page fill, so one
   image cannot take it all, and the report counts what it left out (`native_forms.sweep_limit_reached`, `sweep_left_out`, `sweep_buckets`). The Kickstart is not swept: the code apertures end below its ROM.
   The Blitter's copy blits have a specialised routine per shape (BLTCON0 and BLTCON1 without the shift fields; at most 64 per game, the most words first): vAmiga's microprogram at its accuracy level 2,
   compiled for that shape from vAmiga's own text at build time (`amiga_vamiga.blitter_shape_header`), one step per bus slot, in the slots the reference uses, reading shifts, pointers, masks and modulos live. It is not a
   translated program: nothing is known of what a game blits, only how. A routine checks its shape at every slot, and a game that changes BLTCON during a blit goes on in vAmiga's table. Line blits and other
   shapes stay in vAmiga's microprogram. Each shape has its own native and interpreted counters (`final_checks[].blitter`), with words for a copy blit and steps for a line blit.
   The Copper is not compiled: its lists hold values that change from frame to frame (colour gradients, scroll offsets, page pointers; a guard on the whole list held 7 to 20 % of the time on the
   games that do this, measured over 72 s of eight games), and it takes at most 0.5 % of a frame, so a compiled list would be vAmiga's fetch and write with a guard in front. It stays vAmiga's unless new evidence changes one of those two figures.
5. **Validation.** The game executable is copied alone and replayed headless on the same bounded scripts (a main route of joystick,
   mouse and keyboard inputs, and at the Standard level a joystick exploration route, 3,000 frames each, and at the Extended level one long varied route of 18,000 frames seeded from the install): the picture, sound, RAM
   and CPU registers of every frame and the resload calls must equal those of the fresh interpreted reference. So must the
   compressed copy that is delivered. A quick state saved by it is loaded by a fresh process, which must continue the same
   timeline (CPU, RAM, picture and the sound samples of every frame; vAmiga's snapshot leaves out the state of its sound path, so
   the adapted core saves and restores the samplers' pending samples, the filters' memory and the volume ramps itself). A conversion that fails any of these keeps the earlier export.
   Each traced frame hashes the picture, the sound and the RAM once. A headless run without a trace or rollback check skips these
   hashes (1.9.0); the window never computes them.
6. **Report.** The conversion report (schema v2, shape `amiga_conversion`) carries the interpreter fallback per CPU and keeps the
   five measures in separate objects.
7. **Picture.** The game shows the display window the game opens, not the overscan border around it: the union of its
   DIWSTRT/DIWSTOP over the reference routes (vAmiga's viewport tracking, read only) is built into the executable (`display` in the
   report), and a window the game opens later beyond it widens what is shown; nothing inside the window is cut. A union wider on one side only takes the
   same margin on the other when most full screens of the routes are nearer the middle that way (Pinball Dreams). Without any, the
   standard window is shown (320 x 256 PAL, 320 x 200 NTSC). In the window and the first fullscreen mode the picture grows in whole
   steps of one lores pixel per line (320 x 256 PAL: 2x at 640 x 512, 3x at 960 x 768), as the other machines do; the second
   fullscreen mode fills the screen with the 4:3 aspect. The window opens at 3x.
   A game that goes to 60 Hz itself (Fury of the Furries) draws 262 or 263 lines: the rows below them are black (1.20.0). Such a game runs at its own speed on a
   screen that is not at 50 Hz; on a 50 Hz screen it is locked to 50 frames a second, about 16 % slow, with gaps in the sound (measured on a stand-in screen, open).
8. **The CPU's speed (1.7.6), a player's option.** The row « CPU speed » of the options (Ctrl+F2) sets Normal (the model's own clock: the
   68000's 7 MHz, the A1200's 68EC020 at 14 MHz), x2 or x4, as an accelerator card gave; it is kept per game (`cpu.cfg` beside its quick
   state). vAmiga runs the CPU's own cycles faster, while chip-bus and CIA accesses keep the chipset's pace. The conversion never uses
   it: its routes, checks and state proofs run at Normal, and nothing it generates depends on the speed (each native form calls the same
   cycle accounting as the interpreter). A quick state loads at the player's current speed, whatever speed it was saved at. An install
   listed as needing the normal speed (`amiga_conversion.CPU_STOCK_ONLY`, reviewed data by SHA-256, empty in 1.7.6) keeps the row at
   Normal and says so; WHDLoad has no flag for it. The exception to the host kit's rule that no option changes a game's timing
   ([HOST_KIT.md, D14](HOST_KIT.md#d14)) is the owner's decision of 15 November 2026. What it does, measured headless on Fears (the A1200,
   800 frames walking and turning, an indicative host figure on a PC that was not quiet): a new picture every 3.36, 2.19 and 1.33 frames
   at Normal, x2 and x4, the corridor reached at the same frame in all three (the game's logic follows time, not pictures), the host
   18.2, 19.4 and 20.5 ms a frame. These host costs are indicative only: no timing pass on a quiet PC has been made for x2 and x4
   yet, and a slower PC may not hold 50 frames a second at x4 on a demanding game. A game whose logic counts pictures, or whose music or delays count CPU cycles, would run faster or
   break: the player sees it and goes back to Normal.

## 2c. Kickstart 1.2 and the 3.1 for the A500, A600 and A2000 (1.15.0)

Counted on 3 December 2026 in the amiga500 folder of the maintainer's library (headers and calls of the slaves): 1,311 installs ask for Kickstart 1.3, 17 for
1.2 (33.180) and 33 for a 512 KiB one. Of those 33, 21 say they need a 68020 or AGA and 12 do not.

- **Kickstart 1.2 needed no code.** On the interpreted machine, 1,800 frames, 13 of the 17 start and show their demo or a title: the Arcadia coin-op games Xenon,
  Road Wars, Side Winder, Space Ranger, Spot, Table Hockey, Ten Pin Bowling, World Darts, World Trophy Soccer, Magic Johnson's Fast Break, Ninja Mission,
  Leader Board and Delta Command. The claim is « start and show their demo or title » until a person plays one. By script, on the interpreted machine, two of them
  take a coin and start a game: Xenon and World Trophy Soccer. The keys are those of the installs' own ReadMe: **F3** or F4 a coin, **F1** and **F2** the two
  players' start buttons, F5 the configuration (F10 quits under WHDLoad only, section 2b). They go straight to the game: Retro-Recomp's own keys are under Ctrl ([CONTROLS.md](CONTROLS.md#computer-function-keys-the-computers)).
- **The other four stop by themselves**: Up Scope, Up Scope (Arcadia), Blasta Ball (Arcadia) and Pharaohs Match. Their icon sets `CUSTOM1=1`, an option their
  slave keeps for a registered WHDLoad (it compares the option with the answer to an undocumented tag, then ends with reason 15). The
  layer's answer to that tag is not changed to pass the check, and the icon's option is not changed for the player; the message now says why.
- **A 512 KiB image on the Amiga 500.** The Amiga 1200's 3.1 (40.068) is made for a 68020: six installs accept nothing else, and none shows its game on a 68000. The other
  six accept the Kickstart 3.1 for the A500, A600 and A2000 (40.063) too (sold as an upgrade: the A600 shipped with 2.05), and the conversion takes that one (`amiga_kickstart.require(plain_68000=True)`), where the slave's
  order names the Amiga 1200's first. Five start: Enemy 2 (English and German), Funturatum, Valhalla Before the War and Valhalla and the Lord of Infinity.
  **Legion (PL) does not**: it stays black and repeats one resload call (`$7C`) without end over 9,000 frames, not explained. Its Kickstart instructions are native but
  stay private: the shared rows of the Amiga 500 are those of a 256 KiB image.
- An install that accepts the Amiga 1200's image alone goes to the Amiga 1200 by itself. If you choose the Amiga 500 for it, the conversion stops with a sentence that says so.
- **Seven native conversions** through the converter (3 December 2026, tree `b2f4105a`, the standard level, two routes of 3,600 frames each, a scratch library): Xenon and
  World Trophy Soccer (Kickstart 1.2), Valhalla and the Lord of Infinity and Enemy 2 (the 3.1 for the A500, A600 and A2000), Impact, Lotus 2 and Super Stardust AGA (Amiga 1200).
  All seven are ready. Both routes of each equal the interpreted reference machine (picture, sound, RAM, registers), and so does the packed copy. None gets the warning
  about a still or black game. Impact shows a picture on 3,450 and 3,433 frames of 3,600 (it was black on 1.12.1). Lotus 2, Impact and Super Stardust run 0 instructions
  on the interpreter. The four Kickstart installs run 1 per route, the Kickstart's own (`kickstart_interpreted`). Native Kickstart instructions per route: Xenon 2.20 M
  and 2.23 M, World Trophy Soccer 1.00 M and 1.00 M, Valhalla 389 k and 372 k, Enemy 2 275 k and 224 k. The 3.1's are native in the export and stay private, as above.
  These are runs by script, not a person's play, and no time is claimed (the PC was not quiet).

### 2d. Games on floppy disks

A game given as the images of its disks starts as on the machine: the player's Kickstart (1.3 is tried first, then 1.2, then the 3.1 of
the A500/A600; Options > Machines > Commodore Amiga) is the ROM, its disk is in df0, and the Amiga 500 has 512 KiB of chip RAM and 512 KiB of slow
RAM. A game whose file name says « (AGA) », whose disks sit in an Amiga 1200 or CD32 folder, or that the player gives to the Amiga 1200 by hand, runs on the Amiga 1200 (68EC020, AGA, 2 MiB of chip RAM) with
the player's Kickstart 3.1: the A1200's own (40.068) first, else the A500/A600's (40.063), which knows AGA too. No WHDLoad slave and no resload call are involved. The machine reads the disk at the drive's own speed, so the
validation routes are longer (9,000 frames at least; 12,000 for a game of several disks); the player waits less, see « Loading is sped up ».

- **Several disks make one game, and one executable.** They come as loose files of one folder named with their numbers (« (Disk 1 of 2) »; « Game Disk 1 » without brackets too, when only disk 1 starts and no number is missing,
  so that a series of magazine or public domain disks is never taken for one game),
  as a `.zip` that holds only disk images (texts and pictures beside them are ignored; a `.md` is a Mega Drive cartridge), or as an `.m3u`. The game is its
  disks' sectors: the same disks give the same game, with the same saves, whichever way they came, ADF, ADZ or DMS. Up to 16 disks. A disk
  given twice is refused, blank disks apart (a game may come with two to save on). A dump code on one disk only (« (Disk 1 of 2)[cr X] » beside a plain disk 2) does not split a set.
- **The disk the machine starts with** is disk 1, or the one its name marks « [bootable] » when disk 1 is the story or the intro.
- **When the game asks for another disk, do nothing: wait.** The « insert disk » screen is the game's own; after a few seconds the right disk goes in,
  the window says « Disk 2 of 3 in drive df0 » and the game goes on, without a key or a click. A notice says so when a game of several disks
  starts, with the keys for a request that stays on the screen: Ctrl+Alt+Page Down puts the next disk in by hand (below).
- **A game that writes on the disk it asks for.** Devious Designs changes one sector of its disk 2 as soon as it has it, and does so on a blank
  disk too, before it stops. A disk written on while it is tried goes in by itself only when the game changed at most 11 sectors of it, each on a track
  that stays AmigaDOS's, then loads from it (8 cylinders at least), and reads at most half as much with every other disk of the set. Anything else
  (a disk being formatted, two disks the game takes alike) is left to the player: Ctrl+Alt+Page Down, then fire if the game asks for it.
- **The disk changes by itself.** A game that asks for another disk keeps reading the same few tracks; the session sees it
  (`native/amiga_machine/amiga_disk_wait.h`). Before it touches the drive it proves the wait: it keeps the machine, runs the frames to come
  with another disk, alone and then with a press of fire, does the same with the disk already there, and takes everything back. What the trial's frames counted (instructions, blits, lines) is taken back too, so the report counts what the game ran. The disk goes
  in only when the game reads much more with it, or stops polling, and wrote nothing on it but what is said above. A trial takes a moment, during which the picture
  stands still. There is one drive, df0; it stays empty two seconds, so that every loader sees the change.
- **Loading is sped up by itself.** While the drive reads, once the picture has stood still and silent for a second, the window runs the machine's frames as fast as the PC can,
  with the « Fast loading » notice (`rr_amiga_loading`; the same way as Ctrl+F5 held). As soon as the picture moves or a sound plays the game is back at its
  own speed, and so it is after three minutes of the same picture. A page that stays still and silent for longer than a second while the drive reads cannot be told from a loading: it is on screen for a shorter time. Nothing
  changes in the machine: the same frames run, only without a wait between them. A loading behind a moving picture keeps its real time. Never in
  a multiplayer match.
- **Games that run on AmigaDOS** read nothing while they wait. AmigaDOS looks for a disk by its name: while the machine idles, the session finds
  that name in RAM, in the « Please insert volume » requester or where the system cuts the path a game asked for, and tries that disk. For
  a game that asks in words of its own, each other disk is tried once when a loading is over and the picture stands still.
- **What the conversion adds:** it runs each route on the reference machine and learns how the game's request looks, the picture or the loop
  in which it waits for fire (`amiga_floppy.cues_at`; `floppy.requests` in the report). With such a cue the disk changes as soon as the
  request shows, and fire is pressed for the player when the game wants it. The changes happen inside the machine, at the same frame in the
  reference and in the converted game. A change that no cue brings back stays in the route's script (`floppy.scripted_changes`).
- **By hand:** Ctrl+Alt+Page Down and Page Up, or the disk row of the game menu: for a request the session does not see (one that waits for fire
  in a way the conversion never met), and for a save disk, which it never puts in by itself unless the game loads from it. Resetting the game keeps
  the disk in the drive (Windows). `RETRO_RECOMP_AMIGA_MANUAL_DISKS=1` leaves the drive to the player alone.
- **Refused, with the reason in the row:** a game with a disk missing (by the file names: « 1 of 3 », or a number left out), a damaged archive, a high-density disk, an image
  that is cut or has no valid boot block.
- **Saves.** What the game writes on a disk is kept in the game's save folder, one file for each disk (`disk1.rrdisk`, `disk2.rrdisk`...): the
  changed tracks only, with the digest of the original disk's sectors and a checksum. An AmigaDOS track is kept as its sectors, so a save does not
  depend on how vAmiga lays a track out; only a track the game formats its own way is kept as the drive held it (`amiga_disksave.h`). The player's images are never changed. A damaged file is set aside (`.damaged`, `.damaged2`...) and the game starts from its
  original disk. A file that another program holds (a backup, an antivirus) is tried for two seconds; still held, the game starts from its original disk, writes nothing over
  the file during that run and says so on the screen, at the start and at each save.
  A file taken in the middle of the game is tried again until the end, and for two seconds more when the game closes; after five to ten seconds the screen says that it is in use elsewhere. What was
  written on a disk that is no longer in the drive is lost if the file is still held then; what was written on the one in the drive is in the last session too.
- **Quick states** hold the disk in the drive: loading one puts that disk back, as it was then; the other disks keep what they hold now. None is
  saved during the two seconds of a change.
- **ADZ and DMS are supported, not guaranteed to work in every case**, alone or in a `.zip` or an `.m3u`: the files tried so far
  were made from ADF disks, none came from a player's collection. If you own one, please use it with Retro-Recomp, and report a file that does not work with « Report this
  problem », giving its name and its format: that is how their support gets better.
- **Not yet:** multiplayer and shared paths for these games. The report says so (`multiplayer`), so the converter greys « Host a multiplayer game » for them. A dump of a protected original may stop where the game checks its protection:
  an ADF holds sectors only.

## 3. The five measures

| Measure | What is known today |
| --- | --- |
| Native code | Measured with the 1.7.2 tree (8 November 2026; main and exploration routes of 3,600 frames; native entries, then instructions left on the counted interpreter): Rick Dangerous 36.1 M and 36.5 M, 0 and 0; Civilization (Kickstart) 4.42 M and 4.35 M, 19 and 19; California Games (Kickstart) 45.8 M and 46.1 M, 48 and 49; Twylyte (Kickstart) 49.0 M and 43.1 M, 10,638 and 10,601 (0.022 % and 0.025 %). Every interpreted instruction of the three Kickstart installs is the Kickstart's, counted apart (`kickstart_interpreted`). **Not measured again since 1.7.0:** the ten-install panel (6 November 2026: 0 interpreted on every route of 3,000 frames, 44.8 to 76.0 million native entries per game over two routes) and the five Kickstart 1.3 installs (main route, native entries / Kickstart instructions interpreted: Black Tiger 31.1 M / 2.34 M, Flying Shark 23.7 M / 1.58 M, North & South (NTSC) 13.1 M / 3.42 M, Dungeon Master 19.7 M / 7.67 M, Hostages 23.7 M / 5.32 M); the Kickstart counts there were taken before 1.7.2 stopped a slave's patched words from missing their guard. |
| Native code, the player's own record | Pinball Dreams (the NTSC archive) at the quick level on Windows (9 November 2026), played by script, headless, with the recorder on, then reconverted beside its game: on Ignition the same script went from 13.4 million interpreted instructions to 0 (10.9 million `native_learned`, 2.4 million `native_walked`). With all four tables recorded (18,000 frames each, 1,337 records of 4,096, none dropped), the same scripts ran 0 interpreted on all four. Steel Wheel and Beat Box equal their fresh reference on all 18,000 frames, Ignition on 7,000 (picture, sound, RAM, CPU registers). In a hidden window, a normal exit writes the file; with the hints off (Ctrl+F12) it writes none. On a Debian 13 PC (same day, headless, the PAL archive): the same path on Ignition went from 16.9 million interpreted instructions to 0 (14.3 million `native_learned`, 2.6 million `native_walked`, 560 records, none dropped) and equals its fresh reference on all 7,000 frames; the reconverted game was validated on both Standard routes, compressed copy and quick state included. Rick Dangerous interpreted nothing over 18,000 frames there, so it recorded nothing. No window was run on Linux and no frame was compared across the two systems for this path. Scripted keys, not a person's play; one game on each system |
| Native code, panel | 15 installs at the extended level, 9 November 2026 ([QUALIFICATION.md](QUALIFICATION.md#commodore-amiga-the-panel-9-november-2026)): 14 converted, 3.48 billion native instructions, 420 interpreted, all the Kickstart's; 337.8 million Blitter copy words in specialised routines, none in vAmiga's microprogram. Only what the routes ran is measured: three of Pinball Dreams' four tables run partly on the interpreter (16 % to 52 % of the 3,000 frames after the table is picked), counted and shown |
| Native code, Blitter | Measured with the 1.7.2 tree (9 November 2026; two routes of 3,600 frames): every copy word of the routes ran in a specialised routine on Rick Dangerous (1 shape), Apidya (4), Lemmings (3) and Civilization (12), and none changed shape on the way; Civilization's line blits, 32 and 16, stay in vAmiga's microprogram. These counts are of the shapes the same routes taught: a shape new to a player's game runs on vAmiga, counted. The Blitter is 0.1 to 3.6 % of a frame (private profile, a loaded PC), so this is not where the machine spends its time. |
| CPU fidelity | `tools/amiga_vector_selftest.py`: every translated opcode (40,586) against Moira's handler on random states, 0 differ. Moira (MIT) was compared with the SingleStepTests 68000 vectors; its deviations from them are recorded in 15 families (private engine-gate notes). On Rick Dangerous the trace of every frame (picture, sound, RAM, CPU registers) and the resload log of the native game are identical to the interpreted reference machine's, on both routes. |
| Hardware fidelity | Not claimed. `tools/amiga_blitter_selftest.py` shows the Blitter's routines equal vAmiga's microprogram (1,023 shapes, 8,184 random blits, 970,162 bus slots, 0 differ), not the chip. `tools/amiga_display_selftest.py` (10 November 2026, for the Agnus and Denise fast paths to come) runs authored scenarios (a display set up and hammered by a 68000 program, no ROM image) and records every instruction and every frame: the records replay the same (12 scenarios, 427,604 instructions), an injected fault is seen and placed, and the build with Denise's line work by table (step 1, [UPGRADES.md](UPGRADES.md)) gives the same records as the build before it on 40 more scenarios (1,301,275 instructions); with a line's bitplane slots taken in a batch (step 2), each scenario gives the same records batched and with every line on vAmiga's events (12 scenarios, 420,350 instructions, 9,755 lines batched), and the same as the build of step 0 on 40 more (1,297,343 instructions); with a quiet line's pass in one loop (step 3) added, the same again on both sets (50,072 visible lines in one pass). This is equality with vAmiga's own paths, not with the chips. As a development check, the same installs were run privately in an independent emulator with the real WHDLoad and its pictures compared with ours on 59 reference frames each: Lotus 2 matched 59/59, Lemmings 58/59, Speedball 2 54/59, Elite 51/59, Turrican 2 49/59. Pinball Dreams (NTSC) first scored 19/59; looked for at any offset at the Amiga's 4-bit colour depth, all 59 of its pictures are in the other emulator's stream (the two tools crop some display windows differently). These are counts of equal pictures on a few frames, not a fidelity claim. |
| Gameplay validation | Owner play tests: the ten panel installs of 6 November 2026 (tree `977cf63e`) worked; on 14 November 2026 the six installs of the exit checklist (Lotus 2, Another World, Monkey Island 2, Lemmings, Pinball Dreams, Panza Kick Boxing, the exports of 13 November), and the decision to leave the experimental status ([QUALIFICATION.md](QUALIFICATION.md#owner-acceptance)). Play tests, not a coverage claim: no game was checked end to end, and code past the routes runs interpreted, counted and shown in the window title. |
| Physical latency | Not measured. |

## 4. Known limits

- Of the 2,967 Amiga 500 installs of the maintainer's library that the profile can read, 1,180 carry the `Examine` flag
  (their slave answers the game's file requests through its own operating-system emulation, which asks the resload layer
  for each file's information) and 1,040 of those also ask for a Kickstart. Until 1.7.1 they stopped at boot with a
  memory error (see UPGRADES); the fix is checked headless on eight of them, and through the converter on the ones listed
  in section 3. The other Examine installs are not checked.
- CD32 discs ([AMIGA_CD32.md](AMIGA_CD32.md)) and CDTV discs ([AMIGA_CDTV.md](AMIGA_CDTV.md)) are out of its scope, and so are, on the Amiga 500, the installs that want the Amiga 1200's Kickstart 3.1; Linux is witnessed, not played (section 1). With a Kickstart, the operating system loads through the
  resload layer at no emulated cost: loading is faster than on the real machine (a hardware-fidelity limit, not claimed
  otherwise).
- The first conversion needs the pinned vAmiga sources (fetched into the workspace) and the C++ toolchain of the converter.
- The slave is entered in the CPU state WHDLoad 20.1 gives it (supervisor, interrupt mask 0, marked registers), read once in a
  private run of the real WHDLoad; installs that depend on other WHDLoad behaviour stop with the reason in the report.
  CIA-B is left as the system leaves it (read on the real WHDLoad: DDRA `$C0`, DDRB `$FF`, no drive selected, motor off): the disk
  lines are outputs, so a read of `$BFD100` gives back what the game wrote there. A slave that reads the side-select bit to know which
  side of a disk the game asked for (Blood Money's does: 26 slaves of the library name `$BFD100`) otherwise reads the idle pin (1) and
  loads the wrong tracks.
  The priority of the sprites over the playfields is also the system's (20 December 2026): `BPLCON2` `$0024`, every sprite in front, as
  graphics.library's view leaves it (the Kickstart 1.3 writes it at boot). A register cannot be read back, so the value stays for the slave,
  and a game that never writes it counts on it: Alpha-1 never does, and with the reset's 0 its ship flew behind the stars and the clouds
  and its explosions behind the floor. On 3,000 frames Alpha-1's sound, memory and CPU are the same before and after (Amiga 500 and
  Amiga 1200), its pictures change; Cannon Fodder, Street Rod 2, Larry 5 and Berlin 1948 give the same trace, and Alien Breed TA and
  Arcade Pool (Amiga 1200) the same pictures, their timing moved by the boot program's one more instruction. Read on the real WHDLoad 20.1
  as a slave starts (23 December 2026, an authored slave in a private run of the interpreted machine): `$0024` on an Amiga 500 and on an Amiga 1200, both with
  the Kickstart 3.1.
- (1.7.2) The player's own record keeps at most 4,096 records per game, the default bound of the shared format (the Mega Drive alone has a larger one since 1.7.3). Each is one window of 16 bytes at an interpreted instruction, read when the instruction runs, so the instructions a walk finds are as they stood at that moment; each native instruction keeps its guard on the opcode. Past the limit the newest are kept and the file counts the others. Pinball Dreams used 1,337 and Lotus 2 used 5, none dropped. A game with much more unseen code could reach it (about 3 instructions per window on Pinball Dreams, so about 12,000 unseen instructions would fill it); not measured on such a game. Memory images are not taken at each load, and the Kickstart is not recorded.
- (1.7.2) A key changing sets the keyboard's bit in CIA-A's interrupt mask (`CIAICRF_SP`), unless the slave has `WHDLF_NoKbd`. WHDLoad's autodoc says it sets that bit on each
  interrupt when it uses the VBR, and that before 19.0 AmigaOS's mask stayed active; a game that takes the machine over may install a level 2 handler and never enable the
  bit itself. Pinball Dreams does: until this change no key reached it, on the reference machine either, so F1 to F4 could not pick a table and no conversion had seen a table run. The bit is
  written when a key changes because that is the only moment it can matter: a route without a key sees no difference. Exports made before this keep the old behaviour until they are reconverted.
- (1.7.1) After a quick state is loaded, the sound samples are bit-identical to an unbroken run on the games checked (Apidya, Zeewolf, Cyber Games, 200 frames each); a state saved by an earlier build is refused.
- (1.7.1) Apidya's bee flickers, and is whole, cut to a thin strip or missing from frame to frame: the game draws it with the
  blitter while the screen is being scanned. Compared with Copperline running the real WHDLoad (private, comparison only; the same
  Apidya, the same joystick play): the scroll cadence (1 lores pixel every second frame) and the screen wipes agree frame for frame,
  0.1 to 0.8 % of the playfield pixels differ (small moving objects), and the bee flickers on both with the same character, its pattern
  differing from frame to frame as it depends on the exact timing. So it is the game's behaviour on this hardware model, not a defect of
  the native steps (the interpreted run shows it too), of the display crop (nothing is drawn outside the shown window) or of the layer.
  Does it depend on the machine's memory or timing settings? Same joystick play, 181 frames, each frame's picture compared with the
  baseline's: **identical** with 512 KiB of slow RAM instead of our 1.5 MiB (the original configuration: chip 512 KiB plus 512 KiB slow;
  Apidya has no ExpMem, so the fast RAM at `$200000` is not in play), with the slow-RAM delay off, with an OCS Agnus (8371) instead of
  the ECS one, and with the collision detection on. Only the blitter's two less accurate modes change it (181 and 103 of 181 frames);
  the machine runs vAmiga's most precise mode (its default 2, which vAmiga calls cycle-exact; not checked here against hardware). A faster CPU changes the course of the game, so that run
  cannot be compared and nothing is claimed from it. Whether a real Amiga 500 shows it as strongly is not measured here (hardware
  fidelity is not claimed).
- **Impact: a black screen, fixed (1.15.0).** Reported by a player on 1.12.1, on the Amiga 500 and the Amiga 1200, the reference machine
  and the native game alike. The slave (v1.1, 2003, both `Impact.lha` and `Impact 95.lha`) reads the right mouse button with the CD32 pad
  routine and never sets the number of the CIA bit it works on (D3): it takes what the game left there. On the title's first interrupt that
  is 0, the ROM overlay's line, which it makes an input; the line goes high, the ROM covers the first 512 KiB and the game's code is gone
  (frame 132, in our boot ROM's idle loop for ever). Our 1.5 MiB of slow RAM plays no part, nor does a Kickstart: the slave asks for none.
  The overlay is now over once our boot ROM has cleared it, before the slave starts (`rr_overlay_over`, `amiga_vamiga.py` and
  `amiga_session.cpp`): the documentation of the A600 and the A1200 describes it so, Gayle ending the overlay at the first access to a CIA
  (read, not measured here). On an Amiga 500, where PA0 drives the overlay, this slave would cover its own memory: our machine departs
  from that A500 here, for every install, because nothing an install needs is behind the overlay (it would only show our boot ROM).
  Who can meet it: of the 2,631 distinct slaves of 4,788 installs, two hold that routine without D3 set, Impact's (4 archives) and
  Pick'N'Pile's (1 archive; the same run with and without the change on the standard route). The search reads the slaves, not the games'
  own code. 60 installs drawn at random, 600 frames each, gave the same trace with and without the change (42 others drawn did not run:
  a Kickstart not given, or a refusal). `GENERATOR_REVISION` stays 3: a RAM path is an instruction seen running from RAM, and behind the
  overlay the CPU reads the ROM (the reason is beside the digest in `tests/amiga_generator_pins.json`). The flag belongs to the process, not
  to a state: it is set before the slave's first frame, so no state exists from before it. On the reference, Impact's states taken at frames 60, 400
  and 1,200 and loaded by a fresh process continue the unbroken run exactly, every column of the trace, and a rollback every 25 frames
  changes nothing. `tools/amiga_rollback_selftest.py` now turns PA0 into an input and back in its loop, on both models: it passes
  with the change and fails without it (the program's saves are never made). The native game, converted at the standard level on Windows:
  Impact, Impact 95, Sensible World of Soccer 96/97 and Lotus 2 equal the fresh reference on both routes, the packed copy too, with 0
  interpreted instructions. A two-seat match of Impact on one PC (`tools/netplay_game_smoke.py`, no network) passes with rollback, with a restart, a
  save and a load, and on the delay tier with 2 % of packets lost. Without the change the same conversion ended as « validated » on a black picture (1
  picture not black in 3,600 frames, 97 % interpreted): native and reference agreed on the fault, and no route warning is raised for it.
- **Sensible World of Soccer 96/97 on the Amiga 500 is slower than on the A1200, and so is the machine.** The install's slave (v1.7, Galahad,
  2001, BaseMem 2 MiB, no ExpMem) runs the whole game from chip RAM, where the 68000 at 7 MHz shares the bus with the bitplanes and the
  Blitter. Measured on a match between two computer teams (vAmiga's interpreted 68000, guest frames, no host time; matches of
  different course, frames 5400-9000, 7400-11000 on the A1200; a picture held up to four frames counts as motion):

  | Machine | New pictures per second in motion (50 at most) | Late pictures |
  |---|---|---|
  | Amiga 500, Normal | 41.9 | 18 % (510 of 2,897) |
  | Amiga 500, « CPU speed x2 » | 47.5 | 5 % (160 of 3,213) |
  | Amiga 500, « CPU speed x4 » | 47.4 | 4 % (127 of 3,066) |
  | Amiga 1200, Normal | 48.8 | 2 % (73 of 3,502) |

  The match clock moves at most 3 minutes between two captures 250 frames apart, at x1, x2 and x4 alike: it follows the frames, not the CPU's speed. The music
  at x2 was not listened to. The slow RAM holds only the slave and its stack. The newer slaves (2.0 to 2.3, 2021-2024, JOTD) say that
  they cure « the long-standing slowdown » by running the game in fast RAM and ask for 1,280 KiB of ExpMem, which our Amiga 500 puts on
  its fast RAM board; that install was not at hand and is not tested here.
<a id="left-and-right"></a>
- **Left and right** (1.20.0): Paula's channels 0 and 3 are heard on the left and 1 and 2 on the right; before, they were the other way round. vAmiga's pan defaults give the opposite, as Commodore's
  Hardware Reference Manual does in its [third edition](http://amigadev.elowar.com/read/ADCD_2.1/Hardware_Manual_guide/node00D9.html) (the first edition, 1986, says left for 0 and 3 according to a reader who has both). What decided:
  a [study of the chip itself](http://forum.6502.org/viewtopic.php?f=4&t=7681) has channels 0 and 3 on its left pin; the [schematics](https://www.amigawiki.org/doku.php?id=en:service:schematics)
  of the Amiga 500 (rev. 6A/7, sheet 4), the Amiga 1200 (rev. 2, sheet 5) and the CD32 (rev. 4, sheets 5 and 7) lead that pin to the jack marked LEFT; owners who tried an A500 and an A1200
  [hear them so](https://forum.amiga.org/index.php?topic=7862); MAME 0.289 gives the same sides, measured one channel at a time on its A500, A1200 and CD32. No real Amiga was recorded here, no schematic of the
  CDTV was found (it has the same chip and takes the same path), and the Amiga 2000 is reported to be wired the other way. The finished samples are exchanged as they are stored (`AudioPort.cpp`), not the pan options, which vAmiga
  keeps in its snapshots. On five games, 6,000 frames each, every sample of one side is the other's of before, with the same pictures, RAM and registers.
- The chipset's collision detection (CLXCON/CLXDAT: sprite-sprite, sprite-playfield, playfield-playfield) is on since 1.7.1; vAmiga ships
  it off for speed (`DENISE_CLX_SPR_SPR`, `DENISE_CLX_SPR_PLF`, `DENISE_CLX_PLF_PLF`), which would have hidden every collision from a game
  that reads CLXDAT. Apidya reads it never (0 reads in 1,700 frames); Blood Money does (36 reads over the 2,500 frames of the standard
  route, and its RAM then differs from frame 859 of that route with the detection on).
- (1.7.2) The files an install saves go to `datas/games/amiga-<identity>/saves` (one game of an archive of several: the archive's
  SHA-256, shared by its games, 1.15.0), below that folder only, whole or not at all (a temporary file replaces the old
  one once every byte is flushed and closed; a refusal is reported to the slave as a full disk and leaves the file and the game's view of it as they were).
  Shown on one game, 5th Gear (`tools/amiga_saves_check.py`, 8 November 2026): it writes `5thgear.highs` by itself on the exploration route, a relaunch keeps it, a fresh
  process reads it (through a one-byte-changed copy: the game saved what its install already holds), a quick state does not roll it back, a damaged file never stops the
  game, and a refused save is reported as DOS error 221 (a slave that sets NoError then stops there, as WHDLoad does). A saved file that another program holds when the game starts is left alone for that run, the
  others are kept as usual: the game reads the install's own file, saves in memory only, and the screen says so. On 13 November 2026, Panza Kick Boxing (FR) the
  same way, on the route a player uses to save (OPTIONS, the save row, MAINTENANT): it writes its two boxer files through `resload_SaveFileOffset`, and the refused
  one stops the run after the other was written. Panza's default setting (SI PROGRES) saves only after progress, so a player who changes nothing finds no new file:
  MAINTENANT saves at once. A really full disk, a new high score and a changed boxer are not checked.
- (1.7.2) The library's memory of an install (earlier observations, Kickstart addresses) only helps: one that cannot be read, or is past the bound of an observation,
  is ignored, and a conversion that fails after merging it is tried once more without it (`remembered_data` in the report). Shown with an oversized valid file on Rick Dangerous (quick level): ignored, the conversion finished and replaced it; the retry itself is tested with a fake conversion.
- (1.7.3) Another World (the French WHDLoad install): on its code-wheel protection screen, the C key, a left click or the second
  button of port 1 locks the game on a dark green screen until it is restarted.
  - **The install's part.** The slave turns those three inputs into a shortcut to the access-code screen ("CODE D'ACCES"). That
    screen's bytecode checks four variables only a passed protection sets, and stops every thread when they are missing. The
    interpreted reference and the native build end with the same memory; our resload layer, the Kickstart side and vAmiga play no
    part.
  - **Our part, fixed in 1.7.3.** The click that captures the mouse in the window used to reach the game as a left click, so a
    player who clicked into the window locked it without meaning to. That click is now the host's (UPGRADES). On a hidden desktop,
    through the windowed player, an exe with the fix passes the protection after a capture click and a joystick answer, and the
    delivered exe built before it locks.
  - **What still locks it.** A deliberate click, or C, on the wheel: answer that screen with the joystick. After the protection, C or
    a click opens the access-code screen normally.
  - **Routes.** Since 1.7.4 every route of this install starts by answering the wheel with the joystick, as its owner would (three
    submissions, `ROUTE_ANSWERS`). The generic part that follows leaves the mouse out, because its clicks would bring back the
    access-code screen. Headless, with the answer, the protection passes by frame 1,500 and the intro runs to the laboratory by
    frame 7,000, with sound. Before 1.7.4 no route answered, and they all stayed on the wheel, silent. A route is a scripted input,
    not gameplay validation.
- (1.7.4) Lemmings (Image): its menu waits for a click on "1 PLAYER", which no generic route gives. Its routes now wait for the intro,
  move the pointer onto that button, click it and then the level's briefing, so level 1 is played from about frame 4,500 on.
- **The debugging aids of a patch list (1.15.1).** `PL_BKPT` leaves memory as it is: WHDLoad's autodoc says that without a freezer
  « nothing will be done » (the ILLEGAL it plants gives the original word back when it is reached). `PL_BELL` (a colour cycle of a given
  time, or until the left button) is skipped: no colour cycle and no wait, a difference from WHDLoad that changes the time a game takes
  there. Both were refused before. Ambermoon (DE) stopped at frame 242 on `PL_BKPT` (a player's report on 1.15.0); its reference runs now
  reach 3,600 frames on both routes, and a quick state continues the run (600 frames, equal). Not converted to the end.
- **The observation bound counts instructions (1.15.1).** The player records 12 bytes (14 on the A1200) at each instruction it interprets; the
  generator uses only the instruction they start with. A window whose following words changed was a new sample until now, and the bound
  (1,048,576 samples a route) refused Armageddon Man (a player's report on 1.15.0): a `move.w` and an `rts` before a buffer the game rewrites
  gave 1,058,476 windows on the exploration route for 1,248 addresses. Windows that start with the same instruction are now one sample
  (`read_observations`), and a pass ends when no new *instruction* was seen. On Ambermoon (DE) 46,095 windows are 6,086 instructions, and the
  generated steps are byte for byte those of the raw windows (both routes, private check).
- **The DOS error a slave asks for (1.15.1).** `WHDLTAG_IOERR_GET` gives the DOS error of the last resload call: the autodoc says every
  call but `resload_Control` sets or resets it, and that `resload_GetFileSize` of a file that cannot be opened leaves the error, which tells a
  missing file from an empty one. Only a failure set it before, and `GetFileSize` never did. Treasure Trap's slave makes its save disk
  (`disk.2`) when that error says the file is missing; it read 0, made none, and stopped at frame 1,939 on « DiskLoad failed with DOS error
  205 (Disk.2) » (a player's report on 1.12.1).
- **The Kickstart on a 24-bit bus (1.15.1).** The 68000 and the 68EC020 drive 24 address lines: a pc whose top byte is set runs the code
  of its low 24 bits. The session counted every such pc above $FC0000 as the Kickstart's, and its address then stopped the conversion on
  « Unsupported Kickstart address » (seven players' reports on 1.12.1). On the library's copies: Roadwar Europa plays (its code keeps flags in
  the top byte of its pointers; 101,667 of its 120,980 « Kickstart » samples were such RAM code); Berlin 1948 runs through memory from
  `$CCCCCCCC` at frame 169 and stays black (not traced); Butcher Hill, Racter and Fascination (IT) play and had none. Such RAM code stays
  interpreted and counted: a step translated at its 24-bit address would give pc-relative results without the top byte.
- **The fill of the memory (1.15.1).** WHDLoad fills BaseMem with `$CCCCCCCC` and ExpMem with `$DDDDDDDD` unless the slave sets
  `WHDLF_ClearMem` (autodoc); ExpMem had `$CCCCCCCC` too. With this, the DOS error and the 24-bit window together, the reference runs of
  ten installs that already played (both routes, 3,600 frames) keep their whole trace on eight of them; on Ambermoon (DE) and Purple Saturn
  Day only the memory's digest differs, on 38 and 15 frames (ExpMem not yet written), with the same registers, pictures and sound. Alien
  Breed Tower Assault (A1200) gives the same trace as before the change.
- **The Kickstart's return addresses (19 December 2026).** WHDLoad runs the Kickstart inside ExpMem, relocated; ours keeps its ROM
  addresses, with its copy at the start of ExpMem showing the same bytes (section 2a). A return address the Kickstart left on a stack was
  therefore `$FCxxxx`, where WHDLoad's is an ExpMem address below the process stacks. Street Rod 2 (StingRay's v1.2 slave, 2022) reads one as
  data: its `_bootdos` runs as a CLI command and calls the game with a plain JSR, without the stack size a CLI pushes, so the game's Lattice C
  startup (`move.l a7,d0; sub.l $38(a7),d0; addi.l #$80,d0`) takes the Kickstart's return address for its stack size. Above the stack, it put
  the stack's lower bound above every address and the first stack check of every function failed: the « Stack Overflow » requester. Now a JSR
  of the Kickstart to code outside it and its copy leaves the copy's address, as WHDLoad's relocated Kickstart would, and an instruction
  reached in the copy runs at its ROM address: the same bytes, so the same instructions and native steps (Moira's `execJsr`, the translated
  JSR and the CPU loop, `amiga_vamiga.py`; `GENERATOR_REVISION` 4). A JSR inside the Kickstart, and every JSR of RAM code, leaves what it left.
  Only a 256 KiB Kickstart (1.x) is redirected (`native_kick_window`, `amiga_session.cpp`): the slaves that load the 512 KiB Kickstart 3.1
  themselves with `resload_LoadKick` showed a green screen with it (Spot, Jouster 3 and Super Loopz on the Amiga 1200, found by the
  maintainers), so a 512 KiB image keeps its ROM return addresses (`tests/test_amiga_translate.py`).
- **The name of the base directory (19 December 2026).** `resload_Examine` of `""` named the data folder with an empty name. AmigaDOS names
  every directory, and a slave's file system gives the name to the game as the volume's. Street Rod 2 lists the mounted devices with the
  volume each holds, and an empty floppy drive's volume, read through its null name pointer, is an empty string too: the game took the install
  for a disk in DF0: and asked for « SR_DISK2 » for ever; Leisure Suit Larry 5, the same way, failed to load its driver (« Couldn't load
  amiga3v.drv ») and asked for its Startup Disk. The base directory now answers with the volume name the kickemu's file system mounts
  it as, « WHDLoad » (the name it gives a null lock), with the type of a volume's root, `ST_ROOT` (1), whatever the slave. The folder's own name (« data ») was tried: Street Rod 2 plays
  with it, Larry 5 stays black. WHDLoad 20.1, measured by the maintainers on the real one, answers the
  same name and type. With both changes the interpreted machine runs
  Street Rod 2 to its driving-licence screen (4,000 frames of the main route, 3,372 pictures not black); not played to the end.
- **The slave's own data at an odd address (20 December 2026).** Berlin 1948 is not Street Rod 2's cause. Its slave (StingRay's v1.01, 2013)
  has its `WHDLTAG` list right after the text « Out of memory! », whose length is odd, and reads two of its values with `TST.L` and one with
  `MOVE.L`. A 68020 reads a long at an odd address; a 68000 stops in an address error, here in the `_bootdos` at frame 169, and the
  Kickstart's exception handler then waits for ever on a black picture. **This is a tolerance, not the machine:** a real 68000 stops there too, and WHDLoad ends a program on an address
  error, so no slave can count on one. The instructions of the slave's image now reach an odd address on the Amiga 500 too, byte by byte with the
  bus cycles that takes (Moira's `read`, `write`, MOVE and MOVEM, and the translated forms: `rrMisalignedData`, `amiga_vamiga.py`;
  `GENERATOR_REVISION` 5). The game, the Kickstart and any odd program counter or stack pointer keep the 68000's address error.
- **The vertical display window at the end of a short frame (21 December 2026, GitHub pull request 24).** vAmiga closes the vertical
  window on its stop line or on line 312 (PAL) or 262 (NTSC), a long frame's last line; once an interlaced screen ends on a short frame,
  every frame is short, and a window whose stop line lies past it never closed. Alien Breed: Tower Assault's title (DIWSTOP `$3CD1`,
  line 316) then ran bitplane DMA through the vertical blank, its Copper list set the 256 colours before the bitplane pointers, and the
  picture came out broken. The adapted `Sequencer::eolHandler` closes it on the last line of every frame, as vAmiga did before its NTSC
  overscan fix of 29 December 2024 (commit `dae01fb7`, its issue 852, which does not explain this line); the shadow bus model follows
  (`amiga_bus.cpp`). Not checked on a real Amiga either way: a screen that keeps its window open across the end of a short frame into
  the next one's first lines would lose them. Of 18 installs (both routes, 3,600 frames, whole traces) only Alien Breed: Tower
  Assault changes.
- **The last pixels of a wide AGA picture (22 December 2026).** With a wide fetch (FMODE), Denise shifts out words after the horizontal
  counter wrapped, in the first drawing cycle of the next line; a line is not a whole number of drawing cycles, so vAmiga drew that word over
  the end of the one before it. Pinball Illusions' table (336 pixels, DIWSTOP `$1D1`, four words a fetch) lost its last 10 pixels. The word now
  follows the one before it (`rrWordAt`, `amiga_vamiga_display.py`; a picture change, so no path is qualified again). Not compared with a
  real Amiga: the bitmap in memory holds these pixels. The game delays the table by 2 pixels (BPLCON1 `$0022`) in a window of 336, so
  a black strip of 2 pixels stays on its left and about 2 of its pixels fall past the window on its right, as its registers ask. The score panel above it is 320 pixels wide from the window's
  left edge, by the game's own registers: it does not reach the right edge, and that is not a fault. Of nine games (15,000 frames each)
  only Pinball Illusions' pictures change; memory, registers and sound are equal in all nine.
- **An Amiga 500 game in the Amiga 1200's folder (20 December 2026).** Alpha-1 (v1.0) played on the Amiga 500 and stayed black as an Amiga 1200
  game (a player's report on 1.15.0, the same resload calls on both). Its start loop waits at `$074712` for the vertical-blank bit of
  INTREQR, which its own level 3 handler clears first, so a read must land in the few clocks between the two. The loop and the handler
  together took the same time every frame, and no read ever landed there. WHDLoad moves the vector table from a 68010 up, and reads
  the keyboard's CIA at each interrupt before the program's handler (its `NoVBRMove` option's text): that read waits for the E clock, which a
  frame does not divide, so the handler's start moves from frame to frame. The Amiga 1200 session now makes that wait (levels 1 to 3, not
  with `WHDLF_NoKbd`; `rr_moira_whdload_keyboard`, `amiga_vamiga.py`, `GENERATOR_REVISION` 5), and the game starts. The rest of WHDLoad's handler
  has no cost here. Measured on the real WHDLoad 20.1 (23 December 2026, an authored slave, 61 vertical blanks, Moira's count of clocks): the program's handler starts after 152 to 162
  clocks, 16 without the moved vector table; with `WHDLF_NoKbd`, 144 or 148, so without the wait; level 4 goes to the program at once. A program's handler therefore
  still starts about 130 clocks earlier here than under WHDLoad on an Amiga 1200 (20, 60 and 100 clocks more change nothing for Alpha-1). The instruction
  cache stays off as WHDLoad leaves it without an MMU; turning it on also starts the game, but is not what WHDLoad does by default. The message of a
  conversion without a picture still names the Amiga 500 when the slave asks for neither a 68020 nor AGA.
- The profile is hidden unless the installation carries the Amiga converter's files (`retrorecomp/amiga.py`, `converter_available`).

**In play**: **Ctrl+F5 held is fast loading** (a floppy game does it by itself, 2d): no pacing, no sound, a few pictures a second; not in a multiplayer match. A pad button can press a key of the machine, for a game played at the keyboard ([how](CONTROLS.md#a-key-of-the-computer-on-the-pad)).

### A second core: RR-Chips

vAmiga is the Amiga's first core, and the one of every game made before there were two. A second one, RR-Chips, supported like the first since 1.20.0, is **what a new game gets on « Automatic »**, the Options page's first choice (since 29 December 2026); either is
named on that page, or by `--amiga-core chips|vamiga|automatic` (Amiga 500) and `--a1200-core chips|vamiga|automatic` (Amiga 1200): the games are then made again with it. For one game, right-click it in Compiled Games: « Reconvert with vAmiga… » or
« Reconvert with RR-Chips… ». **A game already made keeps its core** on Automatic:
its quick states, its last session and its matches are that core's. The same game in another archive is not made a second time either, whichever core the first has. **A core you name leaves one version of a game, the new one**
(1.21): it takes the place and the file name of the one made with the other core, also when that one came from another archive of the same install; its saves, its pad, mouse port and CPU speed, its custom settings, its favourite and its cover
go on, its quick states and its last session do not ([the rules](COMPILED_GAMES.md#another-core-for-one-game)). The second core is the chips of the Amiga 500 (OCS) and of the Amiga 1200 (AGA), written by us in C++, MIT ([native/amiga_chips](../native/amiga_chips/README.md)), contributed by sanviler: Agnus or
Alice with their Copper and their Blitter, Denise or Lisa, Paula, the two CIAs, the floppy drive, the keyboard and the control ports. Every clock is worked out in our own code, many at once where nothing happens; they are
emulated, not a translated program. The CPU's code is translated as for vAmiga, with the same counted interpreter. Each machine has its own switch (`machine_cores.AMIGA`, `AMIGA_1200`).

**A game made with it is a finished game**, made by the same conversion (`amiga_conversion`), which asks its machine for what differs (`VAmiga`; `amiga_chips_game.Chips` for this core).
Its reference is our own machine with every instruction interpreted; picture, sound, RAM and registers of every frame, the compressed copy and the quick state are held to it.
Then the delivered game plays the same routes once more with the chips « like vAmiga », against vAmiga itself. The report's `vamiga_comparison` counts the frames that differ. This says how near two
emulated machines are, not how near the real one. The game itself runs without that mode: in the five places its README lists the chips follow the published hardware where vAmiga does not, and in a sixth, a key pressed during an answer the keyboard does not wait for, the two differ and which is right is not known.

**What stays on vAmiga**, whatever is chosen: **Amiga 500 installs that need a Kickstart.** An Amiga 1200 install that needs a Kickstart 3.1 runs on RR-Chips, with the player's own.

Such an Amiga 500 install is converted with vAmiga; the log says so before the conversion, then the row and the report (`core_instead`).

The Amiga CD32 and the Commodore CDTV have both cores too, vAmiga first ([AMIGA_CD32.md](AMIGA_CD32.md#a-second-core-rr-chips), [AMIGA_CDTV.md](AMIGA_CDTV.md#a-second-core-rr-chips)).

**Games on floppy disks** run on it like the others, on both machines, with the player's Kickstart as the ROM (section 2d): everything said there holds for either core, and the files that keep what a game writes on its disks
(`disk1.rrdisk`...) are the same for both. Traps 'n' Treasures, Devious Designs and Gravity Force, three Amiga 500 games, were played by hand on Windows on this drive (Arthur, 29 December 2026); no Amiga 1200 game on floppy disks
was played by a person yet. It is one double-density drive whose motor
never varies; what differs from vAmiga is in [its README](../native/amiga_chips/README.md#the-floppy-drive).

**Multiplayer matches** are played with either core (section 8), and both players need the same one. Joining a match already under way is closed for the Amiga with both, and a game on floppy disks plays none.

**The CPU's speed** (section 2, point 8) is the same row with the same values, kept in the same `cpu.cfg`, so a game keeps its choice from one core to the other. It is counted as on vAmiga: the CPU's own cycles are two or four
times shorter, its memory and the ROM answer at that pace, and an access to chip RAM, slow RAM, the chips or the CIAs begins with a colour clock, waits for its slot and holds the CPU until that clock is over. The timers, the sound and the
picture keep their rate. Compared with vAmiga at x2 and x4 (« like vAmiga », random play): the same pictures, memory, registers and number of instructions in every frame of the games tried, but for the start at x4 on the Amiga 500, two colour clocks
apart until the game waits for a frame. Some games do not take x4 from their start on either core (Alien Breed 3D, with a key pressed while it starts, stops on a black screen).

**The sound** is compared by correlation only (0.979 to 0.999 a side with vAmiga, one gain, one delay): two mixers and two filters never give the same samples. Neither was compared with a recording of a real Amiga.

**Apart from vAmiga's games**: its stamps are its own (`amiga/chips`, `a1200/chips`), so work on it moves no other game; what it learns stays in a folder of its own
(`core-chips` in the machine's), the play record (F12) is `amiga-<game>.chips.rrfb` or `a1200-<game>.chips.rrfb`, and it sends no shared path. It reads the ones other players shared, whichever core they were found with: a path names an instruction of the install, nothing of the chips. They are hints, rebuilt from the player's own
archive and checked again like any other (`received_paths` in its report). Its quick states have their own file (`quick-rr-chips.rrstate`), and a state of
one core is refused by the other. The game's own saves are the same files for both: they are the game's, not the machine's.
A « last session » brings back a game that has the saves of its time in memory and may write them again, so before a run of one core can save anything, and once more when it closes, it moves the other core's
aside (`amiga_two_cores.h`): `<state file>.last.<date it was left>.old`, none replaces another. The game says that it starts anew. The exe of an earlier version finds no session there either.
Every last session also goes with the saves it knew, in one number (`rr_amiga_saves_mark`): a save written since by the other core, by another game of the archive or by a headless run sets it aside.

For developers, `retrorecomp/amiga_chips.py` measures the core on a vAmiga conversion and publishes nothing: `tools/amiga_chips_selftest.py` does it with an authored install, without a game or a ROM (`--a1200` for the Amiga 1200),
and `RR_ECS=1` gives the machine the ECS Denise.

## 5. Licences

- Retro-Recomp's Amiga files (the converter modules, `native/amiga_whdload/`, `native/amiga_machine/`, the host-kit adapter) are MIT.
- vAmiga's `Core/` is **MPL-2.0** per file; our changes to those files, applied at build time, are MPL-2.0 too. Moira, the CPU
  inside it, is **MIT**. The vAmiga application (GPL-3.0 or later) is not used. Notice: [licenses/vamiga.md](../licenses/vamiga.md).
- Nothing of the PolyForm Noncommercial engines (segagenesisrecomp, m68k-recomp-core) is used since 1.7.2: the instructions' lengths come from Moira's
  disassembler. So an exported Amiga game is MIT and MPL-2.0; no GPL code joins it
  (searched on 8 November 2026 in the adapted Core, the Amiga's native files and the notices of SDL and xBR: no GPL notice).
- Each exported game carries its notices as resource 203, like the other machines: Retro-Recomp's licence, vAmiga and Moira (Moira alone with RR-Chips), SDL and the
  host kit's parts
  (`amiga_conversion.NOTICE_FILES`).
- WHDLoad is freeware with all rights reserved and is not distributed or run. The JST resload emulation (MIT) was read as a
  reference only; none of its decrunchers is copied. The Crunch-Mania unpacker of `resload_Decrunch` (1.7.6) is our own C, written from the
  format as the `ancient` library describes it (Teemu Suutari, BSD-2-Clause, read and not copied), and tested on files our own test packs.
- Upstream pins and review: [UPSTREAMS.md](UPSTREAMS.md).

## 6. Where it stands in the qualification

The Amiga column of [QUALIFICATION.md](QUALIFICATION.md#commodore-amiga-evidence-behind-its-column-8-november-2026) reads, on 14 November 2026: `Y` on G1 to G9 and G12 to G15; `P` on G10, G11 and G16. The evidence of 13 November is [its panel of eight installs](QUALIFICATION.md#commodore-amiga-the-panel-of-13-november-2026). Each `P` names what is shown and what is missing there; no letter says hardware fidelity, gameplay coverage or latency.

### Shared paths (1.7.5)

The Amiga's paths travel through the shared base, as the experimental tier, like the X68000's ([COMPILATION_LIBRARY.md](COMPILATION_LIBRARY.md#commodore-amiga-joins-the-base-in-the-experimental-tier-175-14-november-2026)): RAM code found as it is in the player's own install, and Kickstart instructions of the player's own image, as numbers only. A conversion that receives them rebuilds the instructions from its own archive, makes them native and validates the game on its routes as always; the report says what they gave (`knowledge.received`). Code a game unpacks does not travel (Monkey Island 2's files are packed: none of its observed code is in them). The owner decided on 14 November 2026 that the Amiga shares its paths (« Oui, partage direct »). G16 is `P`.

The proof of 14 November 2026 (tree `ceed7b28`, one conversion at a time, each player with its own data folder): player A converted three installs at the extended level and exported its paths; player B imported them into an empty library and converted the same installs at the standard level; player C converted them the same way with nothing imported.

| Install | Passes, B / C | Interpreted after pass 1, B / C | Received: offered, reached, added | Native generated, B minus C | Wall time, B / C |
|---|---|---|---|---|---|
| Lotus 2 | 1 / 1 | 0 / 0 | 8,848, 8,246, 602 | +20 | 391 s / 420 s |
| Lemmings (Image) | 1 / 1 | 0 / 0 | 3,847, 3,780, 67 | 0 | 663 s / 680 s |
| Another World (FR) | 1 / 1 | 38 / 38 (the Kickstart's) | 22,353, 21,791, 562 | +489 | 695 s / 690 s |

On these routes the received paths saved no pass and changed neither the interpreted counts nor the wall time; they made a few hundred instructions native that the routes did not run, most of which the conversion's own sweep of memory finds anyway. The gain beyond the routes was not measured on the Amiga: the decision rests on the shared mechanism and on the Atari ST's Turrican II, whose unpacked code ties to the player's own disk (about 90 % fewer interpreted instructions on a route beyond the receiver's own). No Amiga path is qualified in the base yet (reached and validated by a conversion that received it from another player, counted by the site).

**What travels, and since when.** Until 1.7.8 a record held only what the fresh reference runs of a conversion saw: the instructions the player's game ran on the interpreter during play (the F12 record, kind 22) were made native for that player alone and never travelled. From 1.7.9 they travel too, on the owner's word of 16 November 2026: « Je préfère que tu mettes en place directement le partage de chemin pour l'Amiga 500 et 1200. Ça permettra à tous les joueurs d'utiliser les temps de jeu des autres utilisateurs, même si à la recompilation du jeu, on n'a rien découvert. Il y a certaines personnes qui peuvent lancer des recompilations très avancées et nous faire découvrir d'autres chemins. » A conversion that passed puts into the record, beside its routes' instructions, the first instruction of each window of the player's F12 record (the one that ran; the instructions a walk finds after it do not travel, nothing says they ran), tied to the player's own install like the others; code a game unpacks or builds stays private and is counted. The report says what play added (`knowledge.promotion.play`: offered, new, tied, anchored, private). The same holds for the Amiga 1200 ([section 7](#shared-paths-179)).

### Leaving the experimental status (14 November 2026)

The Amiga is **supported from 1.7.5**. The owner played the six installs of [the checklist](QUALIFICATION.md#checklist-for-arthur-commodore-amiga-play-test-g14) (the exports of 13 November in `Export/Games/Amiga`) and wrote « je te valide bien que tous ces jeux marchent parfaitement. »; asked whether to take the Amiga out of the experimental status: « Oui, sors-le » (G14, [the owner-acceptance table](QUALIFICATION.md#owner-acceptance)). The checks of tests/test_machine_registry.py for a `supported` machine pass on the real profile: the Amiga shares its paths, has five risk cases, is witnessed on Linux and has no failed gate. G10 (Moira against MAME-made vectors, 322 differences in named families) and G11 (pictures compared with another emulator, not with the chips) stay `P`, worded as they are: G11 is `P` on every machine, and the X68000 left the experimental status with G10 `P` too.

**Scope of the status.** Amiga 500 games installed for WHDLoad (an `.lha` with a slave), with the player's own Kickstart 1.x for those that ask for one, on the evidence above: a panel of eight installs at the extended level and six played by the owner. Not converted yet: installs that need Kickstart 3.x, ADF disk images, the Amiga 1200 (AGA) (its own profile since 1.7.6, supported since 1.7.8:
[section 7](#7-the-amiga-1200-a1200)). Code past the routes runs interpreted, counted and shown; the hardware is vAmiga's (Agnus, Denise, Paula and the CIAs emulated, not translated), and neither its fidelity nor any latency is claimed.

**Still to deploy with the release:** the site side of the sharing, the limits of the `amiga` machine and the schema 3 validation of its records.

## 7. The Amiga 1200 (`a1200`)

**Supported from 1.7.8** (the owner's decision of 16 November 2026; [the exit record](#leaving-the-experimental-status-16-november-2026)), opened
as experimental in 1.7.6 on his go of 14 November 2026. The Amiga 1200 has a profile of its own beside the Amiga 500,
as the MSX2+ beside the MSX2: the same converter, session, resload layer and host adapter, run with the A1200 model. The Amiga 500 profile is
not changed by it.

- **The machine.** vAmiga's own A1200 scheme: a 68EC020 with its instruction cache (Moira), the AGA chips (Alice and Lisa), 2 MiB of chip RAM
  on a 32-bit bus, the A1200 bank map. The slave is told an AGA machine with a 68020 (`resload_Control`: AttnFlags, ChipRevBits), and
  `resload_SetCPU`, `resload_SetCACR` and `resload_FlushCache` drive the instruction cache. The Blitter is busy from the write that starts it. Gayle, IDE, PCMCIA and the CD32's Akiko are not modelled (vAmiga
  has none): WHDLoad installs do not need them.
- **Which installs.** An `.lha` chosen as Amiga 1200, kept in a folder named `amiga1200` (or `a1200`, `aga`), or whose slave asks for a
  68020 or for AGA (`WHDLF_Req68020`, `WHDLF_ReqAGA`), or is named as an AGA game's (« Body Blows AGA », `TrollsAGA.Slave`): the slaves of
  WHDLoad's first years never set the flag. Any other install stays the Amiga 500's, a name that says « ECS/AGA » included.
- **Native code.** The 68EC020 instructions seen running become Moira's 68020 code specialised per opcode, with the same one-comparison
  guard as on the Amiga 500. A 68020 instruction's length depends on its extension words (up to 22 bytes): `retrorecomp/m68020_lengths.py`
  holds Moira's own table of where they sit, and the conversion checks it against the Moira it builds. The observation window is 16 bytes: a MOVE between two full-extension
  modes (up to 22 bytes) stays interpreted, counted.
- **The five measures** stay apart. Native code and CPU agreement with the reference are measured on a panel of eight installs (15 November
  2026, [the evidence](QUALIFICATION.md#commodore-amiga-1200-evidence-behind-its-column-15-november-2026)): 0 or 1 interpreted instruction a
  route, the 1 a Kickstart instruction. Hardware fidelity is not claimed (vAmiga marks its AGA Denise as partly done; pictures are compared
  with another emulator only); gameplay rests on Arthur's play test of eight installs (16 November 2026); latency is not measured.
- **Alien Breed 3D starts (1.7.7).** In 1.7.6 it stayed black. `resload_Relocate` building a LoadSeg list wrote each segment's size
  padded to the alignment, where AmigaDOS stores the hunk's size plus 8; `resload_PatchSeg` counts its offsets with those sizes, so
  every padded segment moved the patches after it by 4 bytes. The slave's skip over the game's `ciaa.resource` probe landed 8 bytes
  early, inside the code it skips, and the game called `OpenResource` through the slave's ExecBase, where it is ILLEGAL. The size is
  now the exact one; its title and its music come (2,969 pictures of 3,000 not black, on the interpreted machine). Thirteen other
  installs, five of them using Relocate or PatchSeg, give the same traces as before.
- **Pinball Illusions' black title, fixed in 1.7.7.** In 1.7.6 its screen stayed black with the music playing after the intro; that
  screen is the table selection, and F1 to F4 still choose a table there (Arthur, 15 November 2026). The game was running: its title is an eight-plane dual playfield whose two priorities in `BPLCON2` are 7 (`$003F`). OCS and ECS Denise draw
  such a playfield transparent; AGA's Lisa draws it, and vAmiga applied the OCS rule on every chipset, so each pixel became colour 0.
  The adapted Core now keeps that rule for OCS and ECS only (`retrorecomp/amiga_vamiga_display.py`, picture-only changes kept apart
  from the generator's sources). The picture alone changes: on 5,600 frames of the game the sound, the memory and the CPU are the
  same before and after, and the pictures differ from the title's first frame on. The title then matches the private oracle's
  (« Loading », then the rings and the credits). Slam Tilt and Roadkill (AGA) and Civilization (Amiga 500) give the same trace as before, pictures included.
- **Imploder (1.7.7).** `resload_Decrunch` also unpacks the File Imploder (`IMP!`, `ATN!`), our own C written from the format's
  description (the one temisu/ancient gives, as for Crunch-Mania), checked by the checksum that closes each file. Alien Breed 2 and
  Body Blows Galactic (AGA) stopped at their first frame without it; both convert now, every check passed, 0 interpreted instructions.
- **Packed files.** `resload_Decrunch` unpacks Crunch-Mania (standard and LZH modes, delta-coded or not) on both Amigas since 1.7.6:
  Gloom and Super Stardust convert with it on the Amiga 1200, and Five A Side Soccer on the Amiga 500 (46 files unpacked on its main
  route, every check passed).
- **RNC and TPWM (1.15.0).** `resload_Decrunch` also unpacks Rob Northen's RNC (both methods, and the older header without checksums) and TPWM, our own C again; players' reports
  of 13 December 2026 asked for them.
- **No battery clock (1.7.7, both Amigas).** A stock Amiga 500 or Amiga 1200 has no clock; vAmiga gave both an OKI clock reading the
  host's time, so a game or a Kickstart that read it would have seen another date in the reference run and in the native one. The
  clock is off; Pinball Illusions, Slam Tilt, Banshee, Fears, Gloom and Civilization give the same traces as before (none reads it).
- **The Amiga 1200's ExpMem is in fast RAM, for every game (Arthur's decision, 20 December 2026: « Pour tous »; 1.20.0).** It replaces
  his decision of 16 November 2026 (« Ok, on garde comme ça, note-le »), which kept ExpMem in our 1.5 MiB of slow RAM at `$C00000`, on the
  chip bus, at a stock A1200's speed, with fast RAM at `$200000` only for an ExpMem too large for it. That reasoning said a game shows no
  gain; a ten-game measure showed one (20 December 2026, both routes of 3,600 frames and a quick state each, ExpMem at `$200000` against
  `$C00000`): Alien Breed Tower Assault reached its first level about 1,200 frames sooner (on `$C00000` it held its logo, then about 20 s of
  black; a player had taken it for a stop), Banshee was in the game at frame 1,200 instead of still on its objective screen at 3,600. Zool 2,
  Body Blows, The Chaos Engine, Pinball Illusions and Gloom gave identical pictures; Slam Tilt and Super Stardust the same screens a few
  frames apart; Valhalla showed its intro credits (the route's key skipped them before); nothing broke. A1200 owners mostly run WHDLoad with
  a fast RAM card, and the real WHDLoad then puts ExpMem there. The slave area takes the start of the slow RAM. Installs without ExpMem, and
  those whose ExpMem was already too large, keep their addresses; for the others, the addresses of ExpMem's code and of the slave area moved,
  so the converter leaves out what it remembers or receives at addresses of the slow RAM for them (the library's observations, the paths
  offered, the player's own record and F12 windows), and keeps the chip RAM's (`amiga_conversion.moved_window`). The Amiga 500 is unchanged.
- **The display's speed shortcuts on the Amiga 1200 (1.7.7).** The four shortcuts of the Amiga 500's display (one pass for both
  parities of a line, a line's bitplane slots in a batch, the quiet line, the idle sprites) were switched off under AGA until they were
  checked there; an AGA game paid vAmiga's slower path for every line. They are open to AGA, each replayed against vAmiga's own path
  by `tools/amiga_display_selftest.py` on AGA scenarios (eight planes, FMODE's wide fetches, colour banks, BPLCON4's XOR), and real
  A1200 games give the same traces with and without them (Pinball Illusions (6,400 frames, its F10 interlaced table), Slam Tilt, Banshee, Fears, Gloom, Zool 2, Roadkill, Super Stardust and Alien Breed 3D (3,000 frames each), Civilization and an Amiga 500 game (2,500): identical traces, pictures included; on Fears 936,000 of 939,000 lines are batched and 858,003 visible lines take the one-pass loop, against none before). The gain per frame is not measured yet (a timing pass on a
  quiet PC). The shortcuts live in `retrorecomp/amiga_vamiga_display.py`, outside the generator pins.
- **The Kickstart a slave asks for in its code (1.7.7).** A slave that does not name its Kickstart in its header calls
  `resload_LoadKick` with the image's size and CRC-16 in its registers. The converter used to choose for it by version (1.3 first,
  256 KiB), an Amiga 500 habit: All New World of Lemmings (AGA) asks for 3.1 (512 KiB, `$9FF5`) and stopped at its first frame. The
  converter now reads what the code passes, just before each call (`moveq`/`move.l` into D0, `move.w`/`move.l` into D1, the name
  in A0), and matches it exactly; the old choice stays for a call it cannot read. On 250 installs sampled in each NAS folder, 46 of
  the 47 slaves of that kind are read so, and the player's images match every one.
- **Interlaced screens** (on both Amigas, for any game that sets LACE): the machine draws a long and a short field in turn; the picture
  weaves them into one of twice the lines, so it no longer moves a line every frame (Arthur's play test of 15 November 2026 found it on
  Banshee's title). A display change only: the machine, the CPU and the checks are as before; a screen without LACE is shown as it was,
  byte for byte (Slam Tilt's traces unchanged); the field held for the weave is part of a quick state.
  **Where the screen moves (1.7.7)**, the two fields, 1/50 s apart, combed: Pinball Illusions' whole-table view (F10, interlaced hi-res)
  doubled every moving edge while the table scrolled. The weave now follows the motion: a pixel of the held field is kept where this
  frame's field is the same as two frames before around it, and replaced by the mean of this field's lines above and below where it
  changed. A still interlaced screen is the plain weave, byte for byte; each field keeps its own rows, so nothing shakes again.
- **Not yet:** AGA super-hires shown at full width (the picture keeps one column per hires pixel).

### Leaving the experimental status (16 November 2026)

The Amiga 1200 is **supported from 1.7.8**. The owner played the eight installs of his checklist (Slam Tilt, Pinball Illusions, Alien Breed 3D, Fears, Banshee, Super Stardust, Chaos Engine, All New World of Lemmings),
converted by the 1.7.7 candidate (`rc-177` at `35ac18c9`, the standard level) and delivered in `Export/Games/Amiga 1200`, and wrote
« Je viens de tester les huit jeux Amiga 1200, ça marche impeccable, tu peux le sortir de l'expérimental. » (G14, [the owner-acceptance table](QUALIFICATION.md#owner-acceptance)). All eight passed
every check of their conversion: 0 interpreted instructions on both routes, but for one Kickstart instruction on Pinball Illusions and
Banshee and the Kickstart's 59,006 on All New World of Lemmings (0.10 %), counted and shown. The checks of tests/test_machine_registry.py
for a `supported` machine pass on the real profile: five risk cases, witnessed on Linux, no failed gate. On the exit's tree, four of
them (Slam Tilt, Pinball Illusions, Alien Breed 3D, All New World of Lemmings) were converted again on Windows (llvm-mingw) and on WSL
Debian 13 (GCC): every field of every route is the same on both and the same as in the conversions the owner played.

**Its paths were not shared in 1.7.8** (G16 `?`): on the owner's word of 15 November 2026, then pending a measure with and without
received paths. They are shared from 1.7.9 ([below](#shared-paths-179)).

### Shared paths (1.7.9)

The Amiga 1200 shares its paths from 1.7.9, like the Amiga 500 and in the same experimental tier of the base, on the owner's word of
16 November 2026 (« Je préfère que tu mettes en place directement le partage de chemin pour l'Amiga 500 et 1200. Ça permettra à tous les
joueurs d'utiliser les temps de jeu des autres utilisateurs, même si à la recompilation du jeu, on n'a rien découvert. »); the measure
planned before was cancelled with it. Its module is `retrorecomp/a1200_knowledge.py`: the Amiga 500's rules on its own `a1200` section, the
68EC020's lengths and its Kickstart 3.x (512 KiB at $F80000; a Kickstart 1.3 run on the A1200 keeps its Kickstart rows private). What the
player's game ran in play travels too, on both Amigas ([section 6](#shared-paths-175)).

The proof (16 November 2026, branch `spec/a1200-share-179`, Windows, llvm-mingw, the standard level, one conversion at a time, each player
with an empty data folder of its own): player A converted All New World of Lemmings with the owner's own F12 record of that install (219
instructions his game ran on the interpreter, written while he played it) and exported its paths (a version 3 file of 28,310 bytes);
player B imported that file and converted the same install with no F12 record; player C converted it with nothing.

| | A (sender) | B (receiver) | C (nothing received) |
|---|---|---|---|
| Record: RAM spans, Kickstart rows | 364, 28,616 | 186, 28,616 | 186, 28,616 |
| Play (`knowledge.promotion.play`): offered, tied, private | 219, 217, 2 | 0 | 0 |
| Received (`knowledge.received`): offered, reached, added | 0 | 32,127, 31,910, 217 | 0 |
| The 219 played instructions native in the generated game | (its own F12) | 219 | 0 |
| Native instructions generated (observed and swept) | | 93,053 | 82,949 |
| Interpreted on each route (the Kickstart's) | 59,006 | 59,006 | 59,006 |
| Wall time | 693 s | 601 s | 604 s |

The routes' traces are the same for the three (CPU, RAM, picture and sound), so the received paths change nothing the routes see: what
they add is code the routes do not run. B got as native the 217 played instructions that sit in the install, and its sweep of memory went on
from them to 2 more and to 10,104 native instructions C does not have. Before 1.7.9 the Amiga 1200's record held no Kickstart row (its 3.x
image was counted as a 256 KiB one: all private); A's holds 28,616. Not measured: how much of a later play session these instructions
cover; no path is qualified in the base yet.

**Partial, worded as they are:** G9 (routes reach play on Slam Tilt and Zool 2, not recorded install by install), G10 (Moira against
Musashi's 68EC020 on 200,000 random instructions, 76 cases still to referee), G11 (pictures compared with another emulator, not with
the chips) and G15 (no exported A1200 game read in its window for the interpreter-fallback title yet). As on the Amiga 500 and the X68000,
they stay `P`; no gate was relaxed for the exit.

**Scope of the status.** Amiga 1200 WHDLoad installs (an `.lha` with a slave) on the A1200 model, with the player's own Kickstart 3.1
(or 1.3) for those that ask for one, on the evidence above and [in QUALIFICATION.md](QUALIFICATION.md#commodore-amiga-1200-evidence-behind-its-column-15-november-2026).
AGA games on floppy disks are converted too ([section 2d](#2d-games-on-floppy-disks)). Not converted here: CD32 and CDTV discs, which have machines of their own ([AMIGA_CD32.md](AMIGA_CD32.md), [AMIGA_CDTV.md](AMIGA_CDTV.md)); the WHDLoad installs of CD32 games are. Known: AGA super-hires at half its detail. Code past the routes runs interpreted, counted and
shown; the hardware is vAmiga's (Alice, Lisa, Paula and the CIAs emulated, not translated), and neither its fidelity nor any latency is
claimed. ExpMem is in fast RAM at `$200000` for every game since 1.20.0 (the owner's decision of 20 December 2026, replacing the slow RAM
he had kept on 16 November; see above).

## 8. Multiplayer (1.9.0)

Both Amigas play in a multiplayer session at the NES's level: the rollback tier and the host's F8 / F9 for everyone (Arthur, 17 November
2026: « pour les consoles à sprite, j'aimerais quand même atteindre ce qu'on arrive à faire avec la NES… Y compris pour de l'Amiga »).

- **What the session carries.** The two joysticks (port 2, and port 1) and Start, the guest's Return key; and the host's keyboard
  (Ctrl+Alt+K) and mouse, the same on every PC. A guest's own keyboard and mouse are not carried.
- **Port 1 in a match (1.20.0)** holds the host's mouse until player 2's pad is used, then the pad; only a click of the mouse with that
  pad at rest gives it back, so a nudged mouse never takes the port from player 2 (a CD32 install starts with the pad). Before, port 1
  held the joystick for the whole match and the mouse never reached the game. The host's gamepad set to « Acts as: Mouse » is that mouse
  ([UPGRADES.md](UPGRADES.md#commodore-amiga-500-and-1200-the-hosts-mouse-works-in-a-match-1200)).
- **The snapshot** (`rr_amiga_snap_*`, in memory only, one per frame on the rollback tier) is the whole machine: vAmiga's state through
  its own serialiser without its per-component checksums, the sound path, the resload state, the inputs and the keyboard's held keys,
  and the session's saves. No allocation per call. About 2.2 MB on the Amiga 500 and 3.7 MB on the Amiga 1200 (the boot ROM, the same on every
  seat and never written, is left out); its time is not measured yet.
- **An image is checked before it is loaded (1.20.0)**: a match's image and a quick state's file go through the same checks, whole, before any part
  is loaded ([UPGRADES.md](UPGRADES.md#commodore-amiga-500-and-1200-an-image-is-checked-whole-before-it-is-loaded-1200)).
- **Saves.** The host's saves travel to every seat for the match (Arthur's rule of 17 November 2026): a guest plays on the host's
  save files instead of its own, in memory only. What the game saves during the match stays in memory (inside the snapshot, so a
  rollback takes it back) and no seat writes it during the match. When the match ends cleanly (it ended, or the host closed the room or
  quit its game), the host writes it back to its own save folder once (Arthur, 19 November 2026: « Oui, réécris la carte de l'hôte à
  la fin »): only the files that changed, each one's previous bytes kept in `saves.bak/` beside the folder once the new ones are in place. A guest never writes,
  and nothing is written after a desync, a refused boot or a lost connection.
- **The CPU speed** (x1, x2, x4) changes the run: the host's value is played by every seat, and the F2 row is refused during the match
  (Arthur, 17 November 2026: « Cette partie-là devra être synchro par l'hôte »).
- **Restart.** The host's restart takes every seat back to the state the session started with; alone, a restart still starts the process
  again.
- **Proof.** `tools/amiga_rollback_selftest.py` on an authored slave (both models), a headless `--rollback-check` of Lotus 2 (native
  code), and two copies of Lotus 2 on the rollback tier with the host's save, load and restart (`tools/netplay_game_smoke.py`); the
  same on All New World of Lemmings for the Amiga 1200; details
  in [UPGRADES.md](UPGRADES.md#commodore-amiga-500-and-1200-multiplayer-on-the-rollback-tier-190). Physical latency is not measured.
- **With RR-Chips (1.20.0)** a match works the same way. Its snapshot is the chips' own state, the memory, the CPU, the resload state and the rows of the picture that were drawn (all of them, also when a long blit ends a frame late); what is compared between the PCs leaves the picture out, which is
  drawn from the rest. `tools/amiga_rollback_selftest.py --chips` holds it to the same checks and damages an image byte by byte, then bends many fields of the machine at once (`native/amiga_chips/check/images.cpp`): each damaged one is refused whole, or runs without leaving its memory.
  Joining a match under way stays closed for the Amiga, with either core.
