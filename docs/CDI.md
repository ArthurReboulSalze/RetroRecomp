# Philips CD-i

Status: **experimental, developer-only, in development since 2 December 2026**. The profile (`cdi`) recognises CD-i discs and player ROMs. **It
converts nothing yet** and no installation offers it. What runs today is the machine alone, in a development probe without a window (section 4).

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
| Philips CD-i 220 F2 (PAL) | `53360a1f21ddac952e95306ced64186a3fc0b93e` | accepted; the seven discs of section 4 |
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

## 4. The five measures, and what was checked on 2 December 2026

Kept apart, as everywhere. **Native code**: none, every instruction is interpreted. **CPU fidelity**, **hardware fidelity**, **gameplay validation** and
**physical latency**: not measured. The checks below say that the machine runs and repeats itself, not that it equals a player.

With `native/cdi_machine/cdi_probe.c`, every instruction interpreted, and the 220 F2 ROM:

| Disc (CHD of the maintainer's library) | Fields | What its pictures show (looked at) |
|---|---|---|
| Hotel Mario (Europe) | 6,000 | the introduction, then the title menu |
| Link: The Faces of Evil (France) | 4,500 | the title, the menu, then the first film |
| Zelda's Adventure (Europe) | 4,500 | the introduction, the title, then the next film |
| Tetris (USA, Europe) | 4,500 | the introduction, then the level menu |
| Lemmings (Europe) | 4,500 | the introduction film |
| Pinball (World) | 4,500 | the title, then the number of players |
| Rise of the Robots (Europe) | 4,500 | the titles, then the introduction film |

- **None of the seven asked for the Digital Video cartridge** on these fields. MAME's list says Rise of the Robots needs it; its fights were not reached, so
  that is not settled. A disc that does need it, Playboy's Complete Massage, shows its own message and stops there, as intended.
- Two runs of Hotel Mario are equal on every one of the 6,000 fields (CPU, RAM, picture, sound), and so are Windows and Linux (WSL) on Hotel Mario (6,000)
  and Zelda's Adventure (4,500).
- The clock chip's calendar equals Python's on 67,101 dates from 1970 to 2099.
- The readers: of ten CHD discs, nine are recognised and the tenth, a Video CD, is refused with its reason. All ten have one track.

No game was played: the routes only press PLAY CD-I. The engine's public history is one week long, and its wait states are its author's estimates.

## 5. Where the code is

| File | Role |
|---|---|
| `retrorecomp/systems/philips_cdi.py` | the profile |
| `retrorecomp/cdi_disc.py`, `cdi_rom.py` | the disc label and directories; the table of player ROMs |
| `retrorecomp/cdi_engine.py` | the pinned engine and the replacements of its copy |
| `retrorecomp/cdi.py`, `cdi_conversion.py` | the input and its identity; the conversion, which refuses |
| `native/cdi_machine/` | our disc provider, the empty cartridge slot, the clock, the gain table, the access to the machine's state, the probe |
| `tests/test_cdi_disc.py`, `tests/test_cdi_engine.py` | authored discs and ROM tables; the replacements on an authored tree |

The game's identity is the digest of the disc's raw sectors, so a CHD and the CUE/BIN set it was made from are one game. The player ROM is part of what an
export depends on (its hash), not of the game.
