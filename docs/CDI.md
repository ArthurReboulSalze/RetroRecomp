# Philips CD-i

Status: **experimental, developer-only, in development since 2 December 2026**. The profile (`cdi`) recognises CD-i discs and player ROMs. **It
converts nothing yet** and no installation offers it. What runs today is the machine and its native steps, in a development probe without a window
(sections 4 and 5).

## 1. The machine

- **A base Mono-I player** (Philips CD-i 220 F2, Magnavox CD-i 200): the SCC68070, its on-chip devices, the MCD212 video, the CDIC (the drive, the
  ADPCM sound), the slave processor (the pointer, the panel) and 8 KiB of battery memory with a clock. It is
  [cdiPC](https://github.com/vs-sr-dev/cdipc) (MIT, Samuele Voltan) at the revision pinned in `retrorecomp/cdi_engine.py`, fetched when it is needed
  and compiled from an adapted copy ([licence](../licenses/cdipc.md)). Our replacements take the host's clock and the floating-point mixing out
  of it; each must find its text exactly once, or the conversion stops.
- **Your own player ROM**, checked by its hash and never shipped (`retrorecomp/cdi_rom.py`). It holds CD-RTOS, the CD-i's operating system, and no free
  replacement is known. A file, a folder or a ZIP such as `cdimono1.zip` is accepted; a ZIP is searched by the hash of its members.
- **Nothing of CD-RTOS is replaced.** The player's own system boots, its menu appears, and the disc is started by a press on its PLAY CD-I button
  (`rr_cdi_play`), the same for every disc and both ROMs.

| Player ROM (512 KiB) | SHA-1 | |
|---|---|---|
| Philips CD-i 220 F2 (PAL) | `53360a1f21ddac952e95306ced64186a3fc0b93e` | accepted; the seven discs of section 5 |
| Magnavox CD-i 200 (NTSC) | `d961de803c89b3d1902d656ceb9ce7c02dccb40a` | accepted; Hotel Mario's introduction |
| Philips CD-i 220, an image with no player menu | `5d757ab46b8c8fc36361555d978d7af768342d47` | refused |
| Philips CD-i 490 (two images) | `c9bf3c4c7e4fe5cbec3fe3fc993c77a4522ca547`, `f71be031a5dfa837de225081b2ddc8dcb74a0552` | refused: a player with other chips |

## 2. Discs

Read in place and never changed: a **CHD**, or a **CUE sheet** with its BIN files, in raw 2,352-byte sectors. A disc is recognised by what it holds, never
by its extension: the label in sector 16 (`CD-I `, system `CD-RTOS`), which names the application the player starts. `retrorecomp/cdi_disc.py` reads the
label and the directories of the Green Book on top of the converter's common disc readers (`psx_disc`, `cd_chd`).

Refused, with the reason:

- a dump of 2,048-byte sectors (a plain ISO): the CD-i interleaves sound, pictures and data, told apart by the sub-header of each sector, which such a
  dump has lost;
- a CD-i Bridge disc (Video CD, Photo CD): its CD-i program only plays the film or the pictures.

## 3. What is left out, and why

- **The Digital Video cartridge** (MPEG films): a stage of its own, later. The engine's model of it and its MPEG decoders are not compiled. A disc that
  needs it starts and shows its own message; nothing in the label says so beforehand.
- **CD-i Ready** discs (the program in the pregap of the first audio track) are not recognised: none has been in hand. No disc with CD audio was read.
- A CUE sheet that names its tracks `CDI/2352` is not read by the common reader.
- The second controller, the keyboard, audio CDs in the player's menu and the other player boards.

## 4. The native steps

**What "native" means here.** A step is one C function for one distinct instruction a run met: cdiPC's **own handler of that instruction, specialised**, with all
its words fixed (the opcode and the operands), as the PlayStation's steps hold its core's handlers. It is decoded once, when the game is built. It is
not a translation of the game, and the chips stay the engine's code. The native share therefore says how much of what the CPU ran avoided the
interpreter; it cannot be compared with a machine whose game code is translated, and it says nothing about hardware fidelity.

- **Found by content, never by address**: CD-RTOS loads position-independent modules wherever it has room, and the same instruction is the same step
  everywhere (PC-relative operands read the live PC). One set of steps serves several discs.
- **Guarded each time it runs**: the words in memory at that moment must be the step's. Code loaded later, changed by the program or by the disc's DMA
  simply finds another step, or none.
- **Counted fallback**: an instruction with no step runs on the engine's interpreter and is counted.
- The fetches still make their bus accesses, whose wait states are part of the time; traps, interrupts, STOP and faults stay the interpreter's code.
- `retrorecomp/cdi_codegen.py` makes the handlers' text from the pinned `m68k.c` by counted replacements and writes the steps; `native/cdi_machine/cdi_steps.c`
  finds them and records the instructions that have none.

## 5. The five measures, and what was checked on 2 December 2026

Kept apart, as everywhere. **Native code**: the table below, on the probe's routes only. **CPU fidelity**, **hardware fidelity**, **gameplay validation** and
**physical latency**: not measured. The checks below say that the machine runs, repeats itself and gives the same run with and without its native
steps, not that it equals a player.

With `native/cdi_machine/cdi_probe.c` and the 220 F2 ROM. Each disc ran once with every instruction interpreted (the reference) and once with the steps of all
seven (18,412 distinct instructions, built in 56 seconds with four compilers):

| Disc (CHD of the maintainer's library) | Fields | Native instructions run / interpreted | What its pictures show (looked at) |
|---|---|---|---|
| Hotel Mario (Europe) | 6,000 | 43,737,621 / 0 | the introduction, then the title menu |
| Link: The Faces of Evil (France) | 4,500 | 33,556,295 / 0 | the title, the menu, then the first film |
| Zelda's Adventure (Europe) | 4,500 | 10,505,429 / 0 | the introduction, the title, then the next film |
| Tetris (USA, Europe) | 4,500 | 37,015,596 / 0 | the introduction, then the level menu |
| Lemmings (Europe) | 4,500 | 35,811,480 / 0 | the introduction film |
| Pinball (World) | 4,500 | 30,580,811 / 0 | the title, then the number of players |
| Rise of the Robots (Europe) | 4,500 | 32,969,387 / 0 | the titles, then the introduction film |

- On each of the seven, the run with the native steps equals the reference on every field: CPU, RAM, picture and sound.
- **The zero is the zero of these routes**: the steps were made from the same runs. The count can count: Hotel Mario's steps alone, on 1,500 fields of Zelda's
  Adventure, leave 477,024 of 5,693,990 instructions to the interpreter, and the run still equals its reference. A step made wrong on purpose
  (one MOVEQ value) changes the trace.
- **None of the seven asked for the Digital Video cartridge** on these fields. MAME's list says Rise of the Robots needs it; its fights were not reached, so
  that is not settled. A disc that does need it, Playboy's Complete Massage, shows its own message and stops there, as intended.
- Two runs of Hotel Mario are equal on every one of the 6,000 fields. On Debian 13 (WSL, headless), the native runs of Hotel Mario, Zelda's Adventure and
  Rise of the Robots equal the Windows references on every field.
- The clock chip's calendar equals Python's on 67,101 dates from 1970 to 2099.
- The readers: of ten CHD discs, nine are recognised and the tenth, a Video CD, is refused with its reason. All ten have one track.

No game was played: the routes only press PLAY CD-I. The engine's public history is one week long, and its wait states are its author's estimates.

## 6. Where the code is

| File | Role |
|---|---|
| `retrorecomp/systems/philips_cdi.py` | the profile |
| `retrorecomp/cdi_disc.py`, `cdi_rom.py` | the disc label and directories; the table of player ROMs |
| `retrorecomp/cdi_engine.py` | the pinned engine and the replacements of its copy |
| `retrorecomp/cdi_codegen.py` | the native steps |
| `retrorecomp/cdi.py`, `cdi_conversion.py` | the input and its identity; the conversion, which refuses |
| `native/cdi_machine/` | our disc provider, the empty cartridge slot, the clock, the gain table, the search of the steps, the access to the machine's state, the probe |
| `tests/test_cdi_disc.py`, `test_cdi_engine.py`, `test_cdi_codegen.py` | authored discs and ROM tables; the replacements on an authored tree; the lengths, the files and the refusals of the generator |

The game's identity is the digest of the disc's raw sectors, so a CHD and the CUE/BIN set it was made from are one game. The player ROM is part of what an
export depends on (its hash), not of the game.
