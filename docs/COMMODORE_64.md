# Commodore 64

**Status: supported (on the owner's play test of 16 December 2026; started on 3 December 2026; it comes with 1.15.2).** The profile `c64`
converts Commodore 64 games that come on the disks of a 1541 drive (D64 and G64 images), or single programs (`.prg`, `.t64`), with the player's
own four ROMs. The 6510 runs on code generated from our own cycle tables, equal to Peddle's frame by frame; what the report counts as native is
smaller than what that code runs, and the page says by how much ([section 5](#5-the-five-measures)). The gates and their evidence, with what is
only partly met, are in [QUALIFICATION.md](QUALIFICATION.md#commodore-64-evidence-behind-its-column-16-december-2026). The profile is
`retrorecomp/systems/commodore_64.py`.

## 1. Scope

| Converted | Not converted yet |
|---|---|
| A game on the disks of a 1541 drive: a `.d64` or `.g64` image, a ZIP that holds only such images, an M3U that lists one to eight of them, or the numbered files of one folder (`Disk 1`, `Disk 2`...); a single program, a `.prg` or a `.t64` tape image, put on a one-disk D64 built in memory | tapes (`.tap`), cartridges (`.crt`), a second drive, the SID 8580 (the 6581 is the machine's), the Commodore 128 |

The machine is [VirtualC64](https://github.com/dirkwhoffmann/virtualc64)'s core, cycle by cycle, with the whole 1541 drive emulated
beside it (its own 6502 and its ROM), so a game's own fast loader and protection run as they are. PAL and NTSC are both played: the
player chooses, else a file whose name says USA, Japan or NTSC runs as NTSC and every other one as PAL. PAL is 312 lines of 63 cycles at 50.125 Hz and a 384 x 284 picture, NTSC 263 lines of 65 cycles at 59.826 Hz and 384 x 234; a small program of ours that follows the raster saw 311 and 262 as its last line, and an NTSC conversion plays and compares as a PAL one does. The core is pinned and staged at each build ([UPSTREAMS.md](UPSTREAMS.md)); no file of it is in this repository.

An exported game is a program linked with the core and with reSID, so it is distributed under the GNU GPL, version 2 or later; the
converter's own code stays MIT ([licenses/virtualc64.md](../licenses/virtualc64.md), [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md)).

## 2. The player's ROMs

The machine starts with four ROMs of the player's own. None is shipped, fetched or replaced by a free one: no free replacement runs
enough games. They are recognised by their content (size and SHA-1, never the file name) by `retrorecomp/c64_firmware.py`;
Options > Machines > Commodore 64 takes a file for each, and « Find firmware in a folder... » looks for all four.

| Option | ROM | Size | SHA-1 |
|---|---|---|---|
| `c64_kernal` | KERNAL 901227-03 | 8 KiB | `1d503e56df85a62fee696e7618dc5b4e781df1bb` |
| `c64_basic` | BASIC 901226-01 | 8 KiB | `79015323128650c742a3694c9429aa91f355905e` |
| `c64_chars` | Character ROM 901225-01 | 4 KiB | `adc7c31e18c7c7413d54802ef2f4193da14711aa` |
| `c64_drive` | 1541 DOS ROM 355640-01 (325302-01 + 901229-05) | 16 KiB | `ab16f56989b27d89babe5f89c5a8cb3da71a82f0` |

Also accepted:

- The 1541 ROM as two 8 KiB files in one folder: 325302-01 (for `$C000`, SHA-1 `8e0547430135ba462525c224e76356bd3d430f11`) and
  901229-05 (for `$E000`, `f5d60777440829e46dc91285e662ba072acd2d8b`). Given one half, the other is found by content among the 8 KiB
  files beside it and the two are joined.
- The 1541-II DOS ROM 251968-03 (16 KiB, `d3b78c3dbac55f5199f33f3fe0036439811f7fb3`), ranked after the 1541's.
- A C64C ROM 251913-01: BASIC then KERNAL in one 16 KiB file. It is recognised by its two halves and answers both `c64_basic` and
  `c64_kernal`.
- The Danish character ROM (V3, `41b2ee311b022980144cf8abbf74c00494f34265`) when it is given by hand: some of its letters differ from
  the standard ROM, so a folder search never picks it.

The SHA-256 of each ROM is part of what a conversion is made of, never its path: with another ROM the game is converted again.

## 3. How a game starts

A C64 disk is loaded by the real drive, so the first program starts after ten seconds or after a minute and a half. The conversion
runs that load once on the reference, measures the frame the program starts at (every route counts from it) and keeps the machine's
state there. **The exported game starts from that state**, without the wait; the conversion checks on the delivered copy that it goes on
for 1,500 frames exactly as the reference that loaded the disk (`floppy.start.embedded_state` in the report). The game's option
`--power-on` starts with the load instead: it then runs as fast as the PC can, without sound, and says so. Nothing the player does
changes that, and no key or pad reaches the C64 until the program runs.

**What « starts » means** (`native/c64_machine/c64_start.h`). When BASIC waits for a line again, `RUN` is typed and the program has started. Many original disks start
by themselves instead. In machine code, a frame that ends in the program's RAM tells it, the RAM under the ROMs included. In BASIC (many menus), the processor stays
in the ROMs: it has started once BASIC runs a line of a program and the drive has been stopped for half a second. A program's own `INPUT` is left to the player. The
conversion waits 14,900 frames (five minutes) at most, for a small program that loads a whole game through the KERNAL, and stops waiting as soon as the program starts. A
disk that starts nothing is refused with the place where the processor, the drive and the picture were.

The loads that a game does later are sped up by themselves (1.20.0) while the drive sends to the machine and the picture has stood still and silent for a second
(`native/disk_loading.h`, shared with the Amiga and the Atari ST; `rr_c64_loading`): the same frames, only without a wait between them and
without sound. A page that stays still and silent for longer than a second meanwhile cannot be told from a loading: it is on screen for a shorter
time. A load behind a moving picture or a tune keeps the drive's own speed; Ctrl+F5 held speeds it up, and a notice says it at the
first one. The motor alone does not count, since a game may leave it on: the bus between the drive and the machine must have moved within
the second. In a match a load is always at the drive's speed.

- **The program** is the first closed program of the disk's directory whose name can be typed (many cracks begin with separator
  entries, so `LOAD"*"` is not the first choice). A name that a wildcard pattern would also match on an earlier entry is skipped for the
  next unambiguous program.
- **The player can say it**: a text file beside the disk, named like the disk and ending in `.start.txt` (`Game.d64` and
  `Game.start.txt`), with one line, the command to type. It wins over the rule and the export is converted again when it changes.
- **A single program** (`.prg`: two bytes of load address and the data; `.t64`: a tape image of up to 144 of them) is put on a 35 track D64 that
  is built again, identical, each time: every program under its own name, so that a program that loads another by name finds it. The
  game's identity is the SHA-256 of the file, not of that disk. A program loaded at `$0801` starts like a disk's (`LOAD"NAME",8,1`, then
  `RUN`). Any other load address is machine code with no BASIC line to run: a first program of the disk, `RETRO-RECOMP RUN`, loads it by
  the first-line idiom (`10 IF A=0 THEN A=1:LOAD"NAME",8,1`, `20 SYS address`) and calls it at its load address, which is only a guess
  (the file gives no other entry; the report says it). A T64's end address that runs past the next file or the file's end, as many old
  tapes have, is cut there. Programs that do not fit one disk (about 165 KB), a `.prg` that starts with an Atari ST header, and a ZIP of
  programs are not read.
- **Disk sets**: an M3U, a ZIP of several images or the numbered files of one folder give a set of up to eight disks, in order. Its
  identity is the SHA-256 of the disks' hashes in order, never of the archive.
- **Reading limits**: a D64 is at most 206,114 bytes (35, 40 and 42 tracks, with or without error bytes), a G64 at most 1 MiB, a ZIP
  64 MiB, a `.prg` 65,538 bytes, a `.t64` 1 MiB. A damaged directory gives what could be read, never a crash.

## 4. Controls, saves and states

| Control | What it does |
|---|---|
| Joystick | **Port 2 is player 1** (where games for one player read it), port 1 is player 2. **Ctrl+Alt+J** swaps the ports, kept per game; the row **Swap ports** of F2's combinations moves the key or gives it a button of the pad (1.20.0) |
| Ctrl+Alt+K | The full keyboard: every key goes to the machine |
| Ctrl+Alt+Page Up / Page Down | Next or previous disk of the set, and a blank save disk after the last one |
| Escape, X on the pad | RUN/STOP ("to start" on the first page of many disks) |
| Tab | CTRL |
| Left Ctrl (and left Alt) | The Commodore key |
| Page Up | RESTORE |
| Home, Backspace | CLR/HOME, INST/DEL |
| The key above Tab, Delete | The left arrow, the up arrow |
| F1 to F8 | The machine's f1 to f8 (an even one is SHIFT with the key before, as on the machine) |
| Cursor keys | The machine's two cursor keys, with or without SHIFT |

F1 to F8 being the machine's, Retro-Recomp's own keys are under Ctrl: Ctrl+F8 saves a quick state and Ctrl+F9 loads it, F12 opens the menu.
The common controls are in [CONTROLS.md](CONTROLS.md). A game on several disks says at start that Ctrl+Alt+Page Down puts the next disk or side in the drive, and the help lists both keys first.
The one-button joystick is the first button; the pad's B presses SPACE, X RUN/STOP, Start RETURN and Select
f1 until the player gives them other keys. The help (Ctrl+F1; Tab: its other pages) and the chooser of the pad's keys list the keys that a PC does not have first. No light
pen, gun, paddle or mouse is read yet: a game that needs one is not offered one.

**Saves.** The player's disk images are never changed. What a game writes, on its own disks or on the blank save disk, is kept in
`disk-writes.bin` beside the game (the tracks that differ, as the drive's head wrote them), written when the drive stops after a write and at exit; a file that is not valid is kept aside as `disk-writes.bin.unusable-N`
and the game starts from its disks. A file that another program holds is tried for two seconds; still held, it is left alone for the whole run and
the game says that nothing is saved (`native/save_read.h`).

**The disks come back from the game.** When the player's disk images are gone, the converter reads them out of the exported game, checks each
one against the report's SHA-256, and converts from them ([UPGRADES.md](UPGRADES.md)). The ROMs are still asked for.

**Quick states** (`quick.rrstate` beside the game, state family `c64`) restore the whole machine, the drive included, in a fresh
process. They are the converter's own format and may be refused after an update, cleanly. The disk in the drive is stored as the half-tracks that differ from the image the
game started from (a state is about 290 KB, not the 970 KB of the whole disk), under a versioned header (`RRC64ST2`): a state of another version, another game or another
build is refused before anything changes, and a truncated or damaged one too.

## 5. The five measures

| Measure | Today |
|---|---|
| Native code | **Counted from a table of shapes, game code only.** The 6510 runs on generated code (`retrorecomp/c64_cpu_forms.py`); an instruction counts as native only when the main route taught that address and opcode (`native_observed`) or a walk through the code it left in memory reached it (`native_swept`), and the memory still holds the program that taught it (`native_reused` does not count). The KERNAL and BASIC are counted apart (`rom_native`). The interrupt entries of both processors are generated too and counted apart; what is left to the interpreter is 19 opcodes (twelve JAMs and seven unstable ones). The main route's figure is near 100 % by construction: the one to quote is a route that taught nothing (`explore`). The drive's own 6502 runs on generated code too (`retrorecomp/c64_drive_forms.py`) and is counted apart, by the same rule on a table of its own: its share (`drive_native_percent`) is that of the code a game sends to its 2 KiB of RAM, and the DOS ROM has a line of its own (`drive_rom_native`), in no share. Most games send the drive no code: the report then says so and gives no share. What a table does not hold is fallback in the common report, for both processors, beside what Peddle ran, though the interpreter ran none of it (`fast_interpreted_opcodes` and `native_reused` of the 6510, `drive_unlisted` and `drive_native_reused` of the drive). A conversion is refused when the counters of a route do not add up to what the reference ran, on either processor. The code is generated once per opcode, not per address of a game. Details and what the figure does not say: `retrorecomp/c64_shapes.py`, the report's `native_shapes.means`. |
| CPU fidelity | Peddle's. A generated 6510 executor (`retrorecomp/c64_cpu_forms.py`, the default; `--peddle-cpu` runs Peddle alone, and every reference run is Peddle's) is checked against Peddle with random RDY, IRQ and NMI (`tools/c64_cpu_selftest.py`) and every conversion compares its frames with Peddle's; where the table of shapes does not hold an address it is reported as `fast_interpreted`, never as native. The drive's 6502 (`--peddle-drive` puts it back on Peddle, as in every reference run) can stop before any cycle, and the same test compares its whole state with Peddle's at random stops. It runs its cycles in groups, up to the moment one side looks at the serial bus or changes it, the only thing the two processors share; the same test runs the two machines together on authored programs, without a ROM, and compares every frame and every saved state. One declared difference from the hardware: Peddle's PLA makes no dummy stack read. |
| Hardware fidelity | VirtualC64's (VIC-II, SID 6581 with reSID, the two CIAs, the 1541). Not measured here. The player hears the SID at its full level (the core halves it on each side for a mono chip; the session doubles it back). |
| Gameplay validation | The owner's play test of 16 December 2026 on Windows, a few games (IK+, Archon, Elite, Impossible Mission, Bomb Jack, Maniac Mansion, Turrican II). A conversion itself plays short scripted routes (the first program, then a stick and a few keys, drawn from the game's SHA-256); it does not finish a game. |
| Physical latency | Not measured. |

**Speed** (16 December 2026, the maintainer's Windows PC with nothing else running; the delivered games, headless, without picture presentation or check hashes;
3,000 frames from the start of the program with a short input script, median of three runs that agree within 3 %): one frame of the whole machine takes 2.1 ms (Maniac
Mansion), 2.4 ms (IK+), 2.5 ms (Bomb Jack) and 2.7 ms (Turrican II), that is 7.4 to 9.4 times real time (a PAL frame is 19.95 ms). The generated 6510
and Peddle alone differ by 2 % or less: the chips of the machine take most of the frame, so the native code brings the player no speed. A save and a
load of the state take 0.6 ms each. This is host time on one PC, not a latency and not a figure for the player's machine.

Each conversion starts from a reference run on the core with every instruction counted. The game's executable is then replayed headless
and its trace (picture, sound, RAM, the drive's RAM and the registers of every frame) must equal the reference's; so must the compressed
copy that is delivered, and a quick state saved by it must go on in a fresh process as the run that saved it did. That compares the
game with its reference run on the same core: it proves neither the core nor the game right.

## 6. Known limits

- After a JAM opcode (an undocumented opcode that locks a real 6510) the core goes on with the next instruction where a real processor
  stops until a reset. The report gives the number of JAMs run on each route, for the 6510 (`jams`) and for the
  drive's processor (`drive_jams`).
- Tapes, cartridges, a second drive, the SID 8580 and the Commodore 128 are not read.
- A real game writing its own save was not tried; the save path is proved with an authored program.
- Light pens and guns are not read yet, so a game that needs one has no way to use it.
- Nothing is learned from a play: the table of shapes is the main route's and only counts, so no path is recorded or shared; the multiplayer session (two players, the rollback tier with the delay tier as the fallback) is proved with two copies on one PC (Windows and Debian). No match between two PCs over a network was run: on 16 December 2026 the owner validated it without running it, on the netplay path every machine shares.
- The machine icon of the set is not pinned yet; a converted game takes Retro-Recomp's own icon.

## 7. Where it is

| Piece | File |
|---|---|
| Profile | `retrorecomp/systems/commodore_64.py` |
| ROMs | `retrorecomp/c64_firmware.py` (`tests/test_c64_firmware.py`) |
| Disks, start command, sets | `retrorecomp/c64_disk.py` (`tests/test_c64_disk.py`) |
| Core staging | `retrorecomp/c64_core.py` (`tests/test_c64_core_stage.py`), `native/c64_machine/core/` |
| Generated processors, table of shapes | `retrorecomp/c64_cpu_forms.py` (6510), `c64_drive_forms.py` (the drive's 6502), `c64_shapes.py`; `tools/c64_cpu_selftest.py`, `tools/c64_core/bus_test.py` (the two processors together, no ROM), and `tools/c64_core/fast_loader.py`, an authored program with a fast loader of its own |
| Conversion, build, routes | `retrorecomp/c64_conversion.py`, `c64_build.py`, `c64_routes.py` |
| Where a disk's program starts | `native/c64_machine/c64_start.h`, `tests/test_c64_start.py`; `tools/c64_start_selftest.py`: the rule alone, then authored disks with the player's own ROMs (`--roms`) |
| Player and session | `native/c64_machine/`, host-kit adapter `native/hostkit/adapters/rrhk_c64.inc` |
