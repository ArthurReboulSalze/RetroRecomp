# MSX

Profiles `msx`, and `msx2` for the MSX2 (described in section 8): supported since 1.7.5, on the owner's decision of 14 November 2026 after his play test (open as
experimental in 1.7.3); the MSX2+ of section 9 is supported since 1.7.6 (open as experimental in 1.7.4). The `msx` profile converts an MSX1 cartridge into a standalone Windows
executable whose Z80 code, as far as the conversion saw it run, is translated ahead of time to C, with a counted interpreter for the rest.
The cartridge boots on C-BIOS 0.29a or on the player's own MSX BIOS. Nothing here says that a game plays completely, that the hardware is
reproduced faithfully or how long input takes to reach the screen: those are separate measures, listed below with what is known of each, and
for the MSX most of them are not known yet.

## 1. What is converted, and what is not

| Converted | Not yet |
| --- | --- |
| MSX1 cartridges, read from a `.rom`, a `.mx1` or a ZIP holding one (a `.rom` or `.bin` is the MSX's when its bytes hold an MSX cartridge header; a `.mx1` always is) | The turbo R; disk games (a `.dsk` is the MSX2+'s, section 9; the MSX2 is the `msx2` profile, section 8) |
| Plain cartridges of 8 KiB to 64 KiB, and the Konami, Konami SCC, ASCII 8 KiB and ASCII 16 KiB mappers, with the battery SRAM of an ASCII cartridge (since 1.7.4, section 4); R-Type's own board (1.11.0: 16 KiB banks, 4000h-7FFFh fixed to bank 0Fh, where its header sits, 8000h-BFFFh switched by writes to 7000h-7FFFh) | The other mappers (the rare ones), FM-PAC and its SRAM, the MSX2 clock's memory between runs |
| C-BIOS 0.29a (BSD-2-Clause), fetched by the converter from its official release on first use and pinned by SHA-256; or the player's own MSX1 BIOS (a 32 KiB main ROM; an MSX2 or later BIOS is refused), chosen in Options > Machines > MSX | Disks, cassettes, MSX-BASIC under C-BIOS |
| The keyboard, joysticks 1 and 2 (the keyboard's arrows and keys or a gamepad, and a second gamepad), the TMS9918A picture and sprites, the AY-3-8910 sound, the key click, the Konami SCC sound and MSX-MUSIC for a cartridge that looks for it (section 2); quick states (Ctrl+F8 and Ctrl+F9) | The FM-PAC cartridge's own ROM and its SRAM |
| Windows; Linux: one MSX1 and one MSX2 game converted headless on a Debian 13 PC, with the same results as on Windows | Windowed play on Linux |

C-BIOS runs cartridges only: it has no MSX-BASIC, so a BASIC cartridge is refused under C-BIOS, and it has no disk and no cassette. A game that needs
those, or a BASIC cartridge, needs the player's own MSX BIOS. The input is read in place and never changed. The player supplies the cartridge (and
their BIOS if they want one); Retro-Recomp publishes no game and no firmware, and an MSX BIOS is never shipped. A game converted with your own BIOS holds
that BIOS and code translated from it, as on the other machines that take your own firmware: keep it for yourself.

## 2. How the conversion works

1. **Reading the input.** `retrorecomp/msx_rom.py` reads the cartridge (or the ZIP holding one) and takes its SHA-256 as the identity of the game. It
   guesses the mapper from the cartridge's own bytes; for a mapper cartridge, when that guess is not enough, short probe runs of the reference under each mapper settle it (the share of the program's cartridge writes that land on that mapper's registers, among runs that do not fall into empty memory; Aleste was guessed Konami SCC and is ASCII 16; a MegaROM whose bytes show no store to a mapper register at all, as Bubble Bobble's, is not refused but probed the same way, and refused only when no mapper's run is credible). `retrorecomp/msx_cbios.py` fetches C-BIOS 0.29a from its official release on first use and checks
   its SHA-256 against the pin. A BIOS of your own (a 32 KiB main ROM) is checked by its content and its SHA-256 is the identity of the firmware, in the
   request, instead of the pin of C-BIOS.
   The probe's choice is then played longer (1,800 frames of keys and joystick, 1.11.0): a run that reads empty
   memory more than the probe allows, or that never gets past the BIOS's start-up (silent, on a picture the start-up already showed),
   gives way to another mapper whose run works. A conversion whose routes show either of these is refused, the native bodies and the
   reference being equal on a broken run too. On 139 mapper cartridges of a player's two folders: five changed mapper, each checked on its
   picture (Animal Land, King Knight, Girly Block, Han Seimei Senki Andorogynus, Penguin-kun Wars 2), and five that stayed on the BIOS's
   screen under every mapper are now refused (Harryfox Yki No Maoh, Tumego 120, The Eidolon, Mirai, Super Load Runner).
   A refusal on this board says first to try the game as an MSX2 one (1.15.7): nothing in a cartridge names its machine, and an MSX2 cartridge
   given as a plain `.rom` is converted here (section 9, the order of the choice).
2. **Native code.** The cartridge and the BIOS are translated ahead of time to C by the shared banked Z80 chain, the one the Master System and the Game
   Gear use (`retrorecomp/z80_chain.py`), on the MSX's own description: a region map of eight 8 KiB regions with the cartridge and the BIOS as sources,
   one wait state per M1 cycle, and /INT read at the end of each instruction. Code run from RAM is learned and translated with byte guards. What the
   translation does not cover runs on a reference Z80 interpreter and is counted.
3. **The machine.** The TMS9918A video, the AY-3-8910 sound, the Konami SCC sound, the PPI (keyboard and slot select), the slots and the mappers are
   Retro-Recomp's own C (`native/msx_machine/`, MIT). No emulator core is inside the executable: this is not a machine that runs on an emulator core.
4. **Routes.** A conversion plays the routes of its scan level, as the PC Engine does: `attract` (no input), `play` and, at the extended and thorough
   levels, one or two long routes of 18,000 frames. A route presses what a player's default mapping presses (a direction on joystick 1 and the cursor
   key together, fire on trigger A and SPACE together, RETURN, 1 and 2). How `play` starts is chosen on the reference interpreter for each
   cartridge: fire pressed 1, 2, 3, 4 or 6 times, or 1 to 3 times each followed by RETURN; the variant kept stays alive to its end and reaches the most
   pictures of its own, then a walk seeded by the cartridge. The report records the choice and every variant's numbers.
5. **Comparison.** Native code is compared with the reference Z80 interpreter on the same machine, on every route: the state fields at its last frame
   and one row per frame (CPU, RAM, picture, sound). A conversion whose native run differs is refused. The delivered (compressed) game is then replayed
   on every route and must give the same rows. An external emulator (openMSX) is used privately for comparisons during development and is never
   shipped.

**MSX-MUSIC (FM) on the MSX and MSX2 (1.11.0).** A program that plays the YM2413 first looks for its signature,
"OPLL" at 401Ch of a slot. A cartridge whose bytes name it gets the internal MSX-MUSIC: the YM2413 on ports 7Ch-7Dh and its BIOS in a
free slot (slot 2 on the MSX board, 3-1 on the MSX2's), C-BIOS's music ROM by default or your own 16 KiB MSX-MUSIC ROM (Options; the
« Find firmware in a folder » search recognises it). Every other cartridge converts as before. On a player's library of 28 November 2026,
8 of 83 MSX2 cartridges name it and none of 439 MSX1. C-BIOS's music ROM carries the signature ("APRLOPLL") but none of the FM-BIOS
routines does anything: a game that plays through them could be silent in FM mode, so a reviewed table, `msx_rom.FM_KEPT_ON_PSG`, can
keep such a game on the PSG without your own ROM; it is empty (Penguin-kun Wars 2, whose bytes call those routines, was seen to write
nothing to the chip over 18,000 frames and three starts, and to sound the same with or without FM). The FM-PAC cartridge's own 64 KiB
ROM and its SRAM are not converted.

On the eight cartridges of that library (reference interpreter, attract and play, 3,600 frames each, 28 November 2026): seven write the
FM chip with C-BIOS's music ROM (Aleste, Monmon Kaibutsu, Pac-Mania, Pro Yakyuu Family Stadium, Quinpl, Tetris, Xevious); with one real
16 KiB MSX-MUSIC ROM, which has no start-up routine, six behave identically and Pac-Mania (it calls INIOPL) writes a little differently.
Pac-Mania's attract is audible on 110 frames with FM against 218 without, with no key-on; whether the machine with FM does the same is
not known. Sound was not compared with real hardware.

## 3. The five measures

Kept separate here, as everywhere. Interpreter fallback is always counted, per CPU (the Z80) and reported by the conversion.

| Measure | What is known | What is not |
| --- | --- | --- |
| Native code | On the panel of 14 November 2026 (extended level: attract, play and an 18,000-frame route, from an empty library, C-BIOS 0.29a), eight MSX1 cartridges (Knightmare, Road Fighter, Space Invaders, Nemesis, Salamander, Spy vs Spy II, Dragon Slayer II - Xanadu, Deep Dungeon; plain, Konami, Konami SCC, ASCII 8 with battery SRAM, NTSC and PAL) end at 0 interpreted instructions on every route, on Windows and on a Debian 13 PC alike; Salamander also with an MSX BIOS of its owner (12 November) | Nothing is said of the games not named here. A game's first conversion interprets C-BIOS's own start-up code (about 24,700 instructions, the same for every game) until its second pass translates it |
| CPU fidelity | On the same games the native code is equal to the reference Z80 interpreter on every route, on the state fields at its end and on one row per frame (CPU, RAM, picture, sound); the delivered (compressed) game gives the same rows, and the Debian 13 PC the same fields as Windows. The 51,328 SingleStepTests/z80 vectors pass through the MSX's own build of the generator (13 November 2026). This is agreement with our own reference interpreter and with an emulator's vectors, not with a real MSX | No comparison on a real machine; the vectors run on a flat test bus, so the region map is covered by the panel, not by them |
| Hardware fidelity | Nothing is claimed. The mixing levels of the sound (PSG, key click, SCC) are a stated choice, not validated; only the key click's level was measured against openMSX (a private comparison emulator, run as a separate program) | The TMS9918A, the AY-3-8910 and the SCC against an independent reference |
| Gameplay validation | None: no game has been played through by the owner (his play checklist is in [QUALIFICATION.md](QUALIFICATION.md)) | Everything |
| Physical latency | Not measured | No latency figure; none is claimed |

These are the panel's measures (section 7). They say nothing for other games, other mappers or the player's own BIOS.

## 4. Controls

The keys of a converted game, also in [CONTROLS.md](CONTROLS.md#msx-and-msx2):

| Key | MSX |
| --- | --- |
| Arrow keys | Joystick 1; they also press the MSX cursor keys |
| D | Trigger A (it also presses SPACE) |
| S | Trigger B |
| Start (Enter, pad Start) | The MSX SPACE key |
| Select (right Shift, pad Back) | The MSX F1 key |
| Ctrl+Alt+K | Hands the whole keyboard to the MSX; F1 to F5 are the MSX's own keys in any case (since 6 December 2026, R26), and the help is at Ctrl+F1 |
| Ctrl+F2 (or F12), options | **Sprite flicker reduction** (off by default): the sprites past the line limit (4 on the TMS9918A and in the V9938's sprite mode 1, 8 in its sprite mode 2) are also drawn, behind the others; the picture only, nothing the game reads changes. Ctrl+F5 held is fast loading |

A pad button can press a key of the machine, for a game played at the keyboard ([how](CONTROLS.md#a-key-of-the-computer-on-the-pad)). Two players can play together over a network; the host types on the keyboard ([MULTIPLAYER.md](MULTIPLAYER.md#machines)).

Since 1.7.6 player 1's buttons sit on keys at the same place on QWERTY, AZERTY and QWERTZ; a saved key still on the former default (W X) moves to the new one by itself, and a key you chose in F2 is kept.

Ctrl+F8 saves a quick state and Ctrl+F9 loads it (F8 and F9 are the computer's since R26, 6 December 2026), at the end of a frame, in the game's folder beside its settings (`datas/games/msx-<identity>`, or `msx2-<identity>`
on the MSX2). A state is refused, and the game goes on untouched, when anything differs: the cartridge, the BIOS, the options or the build. The state of a game of several disks also names the disk in drive A and puts it back when loaded (1.15.7; the
states of before are refused), so its bytes land on that disk only (`tools/msx_drive_state_selftest.py`). Each conversion
checks it on the delivered file: a state saved near the end of the route is loaded by a fresh process, which must continue the same frames for 600 frames,
and damaged or missing states must be refused and left as they were. The F2 pages, autofire and the speed and sound controls are the common ones of the host kit.

**Saves (battery SRAM, since 1.7.4).** An ASCII 8 KiB or 16 KiB cartridge with battery SRAM keeps it in `datas/saves/<game>-<cartridge>.rrsram`
beside the game: loaded at start, written two seconds after the game last wrote it and when the window closes. The conversion finds the SRAM
from the bank values the game writes (a bit above the bank number, which depends on the cartridge's wiring); its mapper probe counts the writes to
that SRAM apart from the writes a cartridge would ignore (since 14 November 2026: Deep Dungeon, ASCII 8 with 2 KiB of SRAM, was read as ASCII 16
before, and Super Daisenryaku, ASCII 16 with 2 KiB, as ASCII 8). The size is the mapper's, not the board's: 8 KiB on ASCII 8 and 2 KiB repeated over
the page on ASCII 16 (Deep Dungeon's 2 KiB live in an 8 KiB file); a game that selects its SRAM only later than its routes keeps none. A file the game
cannot use is moved aside (`.unusable-1`) and the game starts blank. Checked on Dragon Slayer II - Xanadu and Deep Dungeon (Japan): the play route
writes the SRAM, a fresh process finds it, damaged files are set aside. No MSX2 game of the panel selected its SRAM on its routes. Quick states carry the SRAM of their moment. The FM-PAC's SRAM is not converted (MSX-MUSIC's sound is: section 2). The MSX2 clock's battery memory (the RP5C01's 26 nibbles, where the BIOS keeps its screen settings, a title and a password) is not kept between runs: no game was checked for it and none of the panel is known to use it, and it can be added if a game needs it (the owner's decision, 14 November 2026).

## 5. Known C-BIOS failures

C-BIOS is a free BIOS, not Microsoft's, and a few games depend on what only the original has.

- **Salamander (Japan): no longer seen failing.** In development (12 November 2026) its playfield stayed black under C-BIOS 0.29a while the score and
  the lives changed, on our machine and on openMSX 22.0 with the same C-BIOS. On the panel of the 1.7.3 release tree it is drawn under C-BIOS on all three
  routes, as with the owner's own MSX BIOS (the stars, the ships, the enemies, the mothership and the score panel of the first stage, the same pictures
  on both BIOSes). Why the earlier run differed is not established, and nothing past the start of the first stage was looked at; if your copy shows a
  black playfield, choose your own MSX BIOS in Options > Machines > MSX.
- **Heroes of the Lance (Japan, MSX2): its Japanese text is drawn with the wrong characters under C-BIOS** (seen on the panel of 14 November 2026:
  the character introductions and the menus show Greek letters and symbols). C-BIOS's character set is not a Japanese MSX's; with your own Japanese
  MSX2 BIOS it is not checked yet. The game runs (0 interpreted instructions on every route).
- **BASIC cartridges** are refused under C-BIOS, which has no MSX-BASIC.

Other known limits: the FM-PAC cartridge's SRAM and cassettes are not converted, disk games are the MSX2+'s (section 9; MSX2 cartridges are the `msx2` profile, section 8), and no game other than the ones named in sections 3 and 4 has been checked.

## 6. Licences

Original code, the machine, the translator glue and the checks are MIT, like the rest of Retro-Recomp. C-BIOS is BSD-2-Clause and is downloaded by the
converter from its official release, not kept in this repository. The player's own MSX BIOS is never shipped. openMSX is used privately for comparisons only
and nothing of it is in an executable or in this repository. The Z80 translator and the reference Z80 interpreter are the ones of the Master System and the Game Gear, under
their own licences, listed in [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md) (z80-recomp-core, superzazu/z80).

## 7. Where it stands in the qualification

The `msx` and `msx2` columns of [QUALIFICATION.md](QUALIFICATION.md) were evaluated again on 14 November 2026, on a panel of eight cartridges per
machine converted at the extended level from an empty library, on Windows and on a Debian 13 PC (the evidence of each letter is there). Met: the status
(G1), the common report (G2), native coverage (G3), the fresh reference run (G4), the replay of the delivered file (G5), the fresh-process quick states
(G6), liveness (G8), the independent Z80 vectors (G10), the panel (G12), the Linux witness (G13: the sixteen games give the same report fields on both
systems), honesty (G15), the owner's acceptance (G14, 14 November 2026) and, on the MSX, battery saves (G7: two games). Partial: battery saves on the MSX2 (G7: no MSX2 game of the panel selected its
SRAM on its routes), route depth (G9: thirteen of the sixteen long routes reach play; Deep Dungeon stays in its name entry, Super Daisenryaku in its map
setup, Heroes of the Lance at a question of its menu) and independent hardware evidence (G11). The owner played the six games of his checklist and decided the exit (the
owner-acceptance table of QUALIFICATION.md).

**Shared paths: declined (G16 `-`).** Sharing paths serves no purpose here, so the MSX and the MSX2 do not share them (the owner's rule of 14 November
2026). The evidence is the panel's: the only code its sixteen games run from RAM is the BIOS hooks they write, a jump into the cartridge followed by a return
(`C3 nn nn C9`), whose bytes are in no cartridge, so a game's record would hold no path; and the instructions a game's first conversion interprets are
C-BIOS's own start-up code (about 24,700 on most games) and those hooks. A received path would add no native instruction and save no conversion pass. The sharing code that was
written for them now serves the MSX2+ (section 9), whose disk games load their program from the disks into RAM.

**Status.** The MSX and the MSX2 are supported since 1.7.5, on the owner's decision of 14 November 2026, in his words: « Donc, je viens de tester les jeux MSX1 et MSX2, ça marche impeccable. Tu peux les sortir de l'expérimental. » The MSX2+ followed in 1.7.6 (section 9).

## 8. The MSX2 (`msx2`)

Profile `msx2`, the second profile of the MSX family, beside `msx` as the Game Gear is beside the Master System. It shares the Z80 chain, the
keyboard, the sound and the cartridge mappers of the MSX1 and adds the V9938, a memory mapper and a clock. It is supported since 1.7.5 (open as experimental in 1.7.3), and
**the V9938 command engine's timing is approximated**.

**Converted:** MSX2 cartridges (plain, Konami, Konami SCC, ASCII 8 KiB and ASCII 16 KiB mappers, R-Type's board), from a `.mx2`, `.rom` or ZIP that you
choose as MSX2 in the machine list or that sits in a folder named `msx2` (a `.mx2` with no such hint goes to the MSX2+: section 9). The machine (implemented, and checked only as section 8's table says): the V9938 drawn line by line (all screen modes, sprite mode 2, the
palette, scrolling, the line interrupt, the display pages; VRAM is held as the chip holds it, in two banks, so Graphic 6 and 7 reach their logical addresses interleaved), the V9938 command engine (all twelve commands, HMMC, YMMM, HMMM, HMMV, LMMC, LMCM, LMMM, LMMV, LINE, SRCH, PSET and POINT, and STOP, with the logical operations, in the bitmap modes G4 to G7 only; V9938 commands: all twelve, timing approximated), the memory mapper (128, 256 or 512 KiB of RAM, chosen in Options > Machines > MSX2, default 256) and the
RP5C01 clock, frozen at 2000-01-01 12:00:00 and then running on machine time (not your PC's clock). The picture is 544 x 228 (see [CONTROLS.md](CONTROLS.md#msx-and-msx2)).

**Firmware:** C-BIOS 0.29a MSX2 images (main ROM, logo and sub-ROM), fetched and pinned like the MSX1's, or your own MSX2 BIOS pair: the main ROM
(`msx2_bios`) and its 16 KiB sub-ROM (`msx2_subrom`, the file beginning "CD"), chosen in Options > Machines > MSX2 and never shipped. The same rules as for the MSX1:
the input is never changed, and a game converted with your own BIOS holds it and code translated from it.

**Timing approximated** means an average cost per byte or dot in three classes (display off or outside the picture; picture with sprites off; with sprites on) plus a line-end cost; the chip's access slots and the slots the CPU takes are not modelled. C-BIOS's MSX2 logo, drawn by an HMMC, now appears.

**Not yet:** disks,
cassettes, the FM-PAC cartridge's SRAM, the turbo R, windowed play on Linux (the MSX2+ is its own profile, section 9).

**Not modelled in the V9938:** the access-slot timing of port 98h and of the command engine, the F and FH status flags' lost windows, the change of frame length when R#9's LN bit
switches, mid-line effects, the field offset of interlace, superimpose and digitise, and expansion RAM, and a flags-only sprite pass after the picture. The audio of an MSX2 game under heavy load is an open point, to check on a quiet PC. Where hardware reports disagree on sprite mode 2's rules,
the profile follows openMSX's reading; that is a choice, not a proof.

**The five measures for the MSX2**, kept separate:

| Measure | What is known | What is not |
| --- | --- | --- |
| Native code | On 14 authored cases, on both boards, 0 interpreted instructions after learning; on the panel of 14 November 2026 (extended level, from an empty library) Metal Gear, Space Manbow, Aleste, Hydlide 3, Super Daisenryaku, Vampire Killer, Fantasy Zone II, Heroes of the Lance end at 0 interpreted instructions on every route, equal to our reference interpreter frame by frame, on Windows and on a Debian 13 PC alike | Hydlide 3's long route stays in its character set-up menu at this level (at the thorough level, 13 November, it walks the overworld); Super Daisenryaku stays in its map setup and Heroes of the Lance at a question of its menu; Metal Gear's play route stops at its first transceiver call (its long route goes on); pad routes, not full games |
| CPU fidelity | On the same 14 cases the native code equals the reference Z80 interpreter on 39 compared fields (the 37 of the MSX1 plus the V9938 state and the mapper). This is agreement with our own reference, not with a real MSX2 | No independent comparison on a real machine |
| Hardware fidelity | Nothing is claimed as exact. 682 hand-worked checks of the V9938, the engine and the MSX2 board pass (development checks, not a qualification): they check our model against our own reading of the documents. Against openMSX (a private comparison emulator, never shipped) the 128 KiB VRAM, the 47 VDP registers and the palette are equal at chosen still frames for the C-BIOS logo, two authored cartridges, Metal Gear, Space Manbow, Aleste and Hydlide 3; at other frames the differences are timing (a command still running, a palette fade step, a sprite double-buffer phase) | Other frames; command timing; the RP5C01; everything in the list above |
| Gameplay validation | None: no game has been played through | Everything |
| Physical latency | Not measured | No latency figure; none is claimed |

Section 3's remarks apply here too. The `msx2` column of [QUALIFICATION.md](QUALIFICATION.md) has the `msx` column's letters but for battery saves
(G7, partial: section 7).

## 9. The MSX2+ (`msx2plus`)

Profile `msx2plus`, the third profile of the family: supported since 1.7.6, on the owner's decision of 14 November 2026, in his words, after playing the six games of the checklist: « Ok, je viens de tester MSX2, donc c'est ok, ça marche. » (he said "MSX2"; the games he had just played were the MSX2+ ones), then, asked whether to take the MSX2+ out of the experimental status: « Oui, sors-le ».
It was experimental from 1.7.4. It is the MSX2's board with the V9958
in place of the V9938 and the I/O port F4h, and the same cartridges, mappers, SRAM, routes, checks and quick states.

**Converted:** MSX2+ cartridges, from a `.rom` or ZIP that you choose as MSX2+ in the machine list or that sits in a folder named `msx2+`
(or `msx2plus`, `msx2p`).

**MSX2 or MSX2+: which machine a file goes to** (Arthur's rule, 13 November 2026), in this order:

1. MSX2 chosen in the machine list, or the file in an `msx2` folder: the MSX2.
2. MSX2+ chosen, or the file in an `msx2+` folder: the MSX2+.
3. A file known to be at least MSX2 with nothing saying which (a `.mx2`, or a ZIP holding one, outside those folders): the MSX2+, which runs
   nearly every MSX2 game, while the MSX2 cannot run an MSX2+ game.
4. A plain `.rom` with no hint: the MSX1's check, as before (the doubt is not widened to MSX1 files).

The conversion says in one line which hint decided (`msx2+ folder`, `msx2 folder`, `chosen in the menu`, or `in doubt between MSX2 and
MSX2+: MSX2+`). There is no table of checksums and no scan of the code. **Firmware:** C-BIOS 0.29a's MSX2+ images (main ROM, logo, and the MSX2 sub-ROM), from the same pinned archive as the MSX1's
and MSX2's, or your own MSX2+ BIOS pair (the main ROM, byte 2Dh = 2, and its 16 KiB sub-ROM), chosen in Options > Machines > MSX2+ and never shipped.

**The V9958, as written from Yamaha's V9958 technical data and the MSX2+ technical documents:** R#25 (CMD, VDS, YAE, YJK, WTE, MSK, SP2), R#26
and R#27 (the horizontal scroll: R#26 moves the picture left in 8-dot steps, R#27 back right by 0 to 7 dots; SP2 shows two pages side by side;
MSK covers the left 8 dots with the border), the ID 2 in S#1, YJK and YJK+YAE in Graphic 7 (15-bit colours: R = Y + J, G = Y + K,
B = (5Y - 2J - K) / 4 rounded down, each clipped to 0-31; with YAE a byte with bit 3 set shows the palette colour of its bits 7-4), and the
command engine in every screen mode with CMD (as Graphic 7). Sprites do not scroll; in the YJK modes they take the palette's colours. Port F4h
is a latch, 00h at power-on.

**Not modelled:** WTE's wait states (no access slots here), the VDS pin, the horizontal scroll in the text modes. **Not yet:** cassettes,
disks on the MSX1 and MSX2 profiles.

**MSX-MUSIC (1.7.6).** The YM2413 every MSX2+ has, on I/O ports 7Ch-7Dh, from emu2413 v1.7.1 (MIT, vendored unmodified in
`native/msx_machine/emu2413/`, the files the NES engine vendors for its VRC7), one sample every 72 Z80 cycles at its own rate, added to the
other sounds; its BIOS in slot 3-1 page 1: C-BIOS's music ROM by default, or your own (16 KiB with the "APRLOPLL" signature, Options > Machines > MSX2+,
never shipped). Since 1.11.0 an MSX or MSX2 cartridge that names it gets it too ([section 2](#2-how-the-conversion-works)); every other MSX or MSX2 game links nothing of it. Its level against the PSG was set to openMSX 22.0's balance on an authored cartridge (`tools/msx_fm_cart.py`, one voice
and one PSG tone): the FM 0.382 and the PSG 0.379 of openMSX's levels, the envelope per frame correlated at 0.91, the pitches within 0.5 %; not
compared on games. The chip is in the quick state (layout `msx-state-7` since emu2413 1.6.4).

**Kanji (1.7.6).** Your own kanji font ROM (128 KiB for JIS level 1, 256 KiB with level 2, Options > Machines > MSX2+, never shipped), on ports
D8h-DBh as openMSX's kanji device reads it: D8h/DAh set the address's bits 5-10, D9h/DBh bits 11-16, and each read of D9h/DBh returns a byte
and steps the five low bits (the 32 bytes of a 16 x 16 glyph). C-BIOS has none: without your font the ports read FFh. Checked by ten fixtures
(`msx_hardware_checks.c`) and an authored cartridge (`tools/msx_kanji_cart.py`): with the font its picture follows the glyphs (18 distinct
pictures against 7 without), 0 interpreted, equal to the reference and in the delivered file.

**Disk requests (1.7.6).** A game of several disks gets the next disk when it asks for one, in its routes and in play: the machine's
drive tells when the program reads the boot sector (the sector that tells one disk of a set from another) with no other drive command
for a second before and after it, while the picture has held still for a quarter of a second, and the picture is afterwards as it was
when the program read; the program looked at which disk is in and went back to the screen it was waiting on ("SET DISK 3 AND PUSH SPACE
PLEASE"). The next disk of the set then goes in drive A, round the set, and in play a notice says so; Page Up / Page Down stay yours,
and a change made with them drops a request still waiting. A program that took the disk shows something else and then waits for the
player with no other read (SD Snatcher's list of saves on the user disk): its disk stays in (13 December 2026, issue 14; before that it
was changed a second later, and a save chosen then was written on a game disk). One limit is the disk ROM's own: it looks for a change
only once its motor timer has run out, about a second after the last access, so a disk changed by hand within that second is read with
the list of files of the one before until the next try (measured on the FS-A1WSX's ROM with an authored pair of disks; the second try
loads). The rule names no game and no disk (`native/media_request.h`, written to serve other machines too). It was set on the four
multi-disk games of the disk panel: on each game's first disk, 18,000 frames each, the rule fires only on Xak III's request screen. Xak
III, converted with it, gets disk 2 and then disk 3 on its two requests and loads from disk 3 to the end of its long route (1.7.5's
fixed rhythm left it on that screen). The routes no longer change disks at fixed frames.

**Shared paths (1.7.6, G16 `P`).** The MSX2+ shares the RAM windows a conversion learned, as offsets in your cartridge or in your disks
(`retrorecomp/msx_knowledge.py`), the experimental tier of the base: a disk game loads its program into RAM, so most of what a first
conversion learns is in the disks (Quinpl: 540 of 561 windows). Received windows are translated from the first pass, each guarded by its four
bytes, so a window that does not fit never runs; the routes are replayed whatever was received. What it buys is time and a smaller first pass,
not a better game (the evidence is in [QUALIFICATION.md](QUALIFICATION.md)). The MSX and the MSX2 decline it (section 7).

### Disks (13 November 2026, branch `spec/msx2plus-disk-174`)

**Converted:** an MSX2+ disk game, from a `.dsk` (720 KiB double-sided or 360 KiB single-sided) or a set of one to ten `.dsk` files. A set is
grouped as the Atari ST's and the X68000's are (`rom_sources.disk_sets`, shared: names that differ only by "Disk 1", "Disk 2"...), into an M3U
whose first line marks the machine (`# Retro-Recomp system: msx2plus`). A `.dsk` (or `.di1`, `.di2`, the same raw disk) is the MSX2+'s by its size (360 or 720 KiB; an Amstrad CPC disk is told by its signature, anything else is named as neither); an MSX1 or MSX2 disk game therefore goes to the MSX2+ too (only MSX2+ games were on the panel).
The disks are embedded in the game, in order; the game boots from the first.

**Firmware:** a disk game needs **your own** MSX2+ BIOS pair and **your own** disk ROM (16 KiB starting with "AB", chosen in Options > Machines > MSX2+
disk ROM): C-BIOS has no disk ROM and cannot start a disk, also when its files are chosen as your own BIOS, and none is shipped. The panel
used one machine's firmware (Panasonic FS-A1WSX: main ROM, sub-ROM, disk ROM).

**« Find firmware in a folder » (29 November 2026):** a frontend's BIOS folder holds the files of many MSX machines side by side, so the
search proposes one machine's whole set, by the files' SHA-1 (`firmware_search.MSX_SETS`, from MAME 0.289's lists): for the MSX2+, a
Panasonic FS-A1WSX, else an FS-A1WX or a Sanyo PHC-70FD2, the set with the most of its files first; for the MSX2 a Japanese MSX2, else a
Philips NMS 8250 (a European BIOS runs its games at 50 Hz); for the MSX a Japanese BIOS, else a European one. A disk ROM must have a disk
driver's entries, and the known disk ROMs of another controller (WD2793) are left out. A field that holds C-BIOS, which the converter uses
by itself when the field is empty, is ticked for replacement; a BIOS of your own is kept, and no sub-ROM or disk ROM is ticked beside a
main ROM that is not the proposed one. Machines the table does not know are listed after, for you to choose.

Each field names the usual files and their size (a file is still read by its content, whatever its name): for the MSX2+,
`fs-a1wsx_basic-bios2p.rom`, `fs-a1wsx_msx2psub.rom`, `fs-a1wsx_disk.rom`, `fs-a1wsx_fmbasic.rom` and `fs-a1wsx_kanjifont.rom`
(openMSX's names), or blueMSX's `MSX2P.ROM`, `MSX2PEXT.ROM`, `PANASONICDISK.rom`, `MSX2PMUS.rom` and `KANJI.rom`; for the MSX and MSX2,
`MSX.ROM`, `MSX2.ROM` and `MSX2EXT.ROM`.

**The disk interface, our own code** (`native/msx_machine/msx_fdc.c`, MIT): the TC8566AF with the uPD765 command set, one drive, in slot 2
page 1 with the disk ROM, registers at 7FF8h-7FFBh (mirrored at BFF8h). The addresses and the commands were read from MAME's MSX disk
interface (BSD-3) as documentation only; no line is copied. There are no rotation or seek delays: a command ends when the program reads its
result. The disk ROM is Z80 code like the game's and is translated with it; the report names the disk interface in the cartridge's place.

**What a game writes:** the embedded disks never change. A written disk is copied beside the game's settings
(`datas/games/msx2plus-<id>/disk-N.dsk`) a few seconds after the last write and at exit, and is read back the next time the game starts; a copy
of the wrong size is not read, and is set aside whole since 1.15.7 (`disk-N.dsk.unusable-1`, `-2`...; before, the next write went over it), which the player is told. **Disk change:** Page Up / Page Down, with the same notices as the Atari ST; the long routes of
a multi-disk game insert the next disk at frame 6,000 and then every 3,000 frames (the play route never changes disk). Quick states include
the controller and the disk in the drive.

**The disk panel (13 November 2026, extended level, two conversions at a time, online covers on):** Arc, Quinpl, Nyancle Racing, Sonyc
(one disk each), Laydock 2 - Last Attack, F-1 Spirit 3D Special, Golvellius II, Xak III - The Tower of Gazzel (several disks). On all eight,
0 interpreted Z80 instructions on attract, play and the long route (18,000 frames), each equal to its fresh reference and to the packed file,
quick states passing in fresh processes. Where the long routes get: Arc, Quinpl, Laydock 2 and F-1 Spirit 3D Special play (F-1's attract and
play look alike, and its dashboard digits were not checked); Nyancle Racing enters a name and races; Sonyc plays a stage, then waits on its
password screen; Golvellius II stays in its Japanese intro; Xak III shows its intro, then asks for disk 3 ("SET DISK 3 AND PUSH SPACE
PLEASE"), which the route's fixed disk changes do not answer. Xak III showed no sign of needing the kanji ROM on its routes; what its later
screens need is not known. Covers: Quinpl and Xak III found one (libretro); the other six have none.

**Writes, proven on an authored disk:** no panel game writes to its disks on its routes. `tools/msx_write_disk.py` builds a 720 KiB disk of
our own (an MSX-DOS boot sector, no game data) whose boot program refuses the MSX-DOS boot call, hooks H.STKE and, once BASIC has started,
writes one 512-byte pattern to sector 20 through PHYDIO. Converted as a game (0 interpreted instructions), it writes; the copy kept beside the
game differs from the image in sector 20 only, which holds the pattern, every other byte identical; a fresh process starts from the copy, and a
copy of the wrong size is ignored. A copy that another program holds at the start is left alone for the whole run, and the game says that nothing is saved
(`native/save_read.h`). A first version wrote 256 sectors: it wrote from the MSX-DOS boot call, where page 0 is RAM, so its
`CALL 0144h` ran RAM instead of PHYDIO (traced: the call never passed the H.PHYD hook). The controller wrote exactly what the disk ROM sent it,
one WRITE command a sector, each ended by the terminal count. `tools/msx_fdc_selftest.py` checks the controller alone (21 checks, needs a C
compiler): one sector asked, one written and the rest of the image unchanged; up to EOT; past EOT without terminal count; write protection; a
sector off the track; a stray byte in the result phase; a read.

**First comparison (13 and 14 November 2026).** Family Stadium Professional Baseball slides its title in with the horizontal scroll
(R#25 = 3, R#26 from 0 to 32, ending at R#26 = 32, R#27 = 4); openMSX 22.0 (a private comparison emulator run as a separate program, never
shipped) with its C-BIOS MSX2+ machine shows the same slide at the same speed and the same final values, about 60 frames later (its boot is
longer). The R#1 difference seen on 13 November (openMSX's line interrupt off, 42h; ours on, 62h) came from MSX-MUSIC: the game takes another
path when the chip is there. With MSX-MUSIC (1.7.6) our R#1 is 42h too; without the FM BIOS it is 62h again.

**The five measures:** native code: 0 interpreted Z80 instructions on the 27 routes of the 1.7.6 panel (four cartridges, five disk games;
the first conversion of each game learns its paths, counted in that pass, none after). CPU fidelity: each route equals a fresh run of the
reference (the same Z80 interpreter on the same machine model), not real hardware. Hardware fidelity: not validated (the V9958, the PSG, the
YM2413 and the disk controller are C models; openMSX comparisons of the scroll and of MSX-MUSIC's levels, above). Gameplay: bounded pad
routes, not full games. Physical latency: not measured. The `msx2plus` column of [QUALIFICATION.md](QUALIFICATION.md) has the letters and their evidence.

### Konami's Sound Cartridge, for SD Snatcher (7 December 2026, branch `spec/msx-scc-plus`)

**Why:** Konami's SD Snatcher (1990, three disks and a save disk) looks for the **Sound Cartridge** (the SCC+, "SCC-I": the Konami 052539 sound chip and 64 KB
of RAM, no ROM) before it shows its title: without it the game stops on "INSERT SOUND CARTRIDGE". It then loads its own programs and data into the
cartridge's RAM and plays its music on the SCC+'s five voices, each with a wave of its own. (Issue 14 of the project's tracker.)

**What is modelled** (`native/msx_machine/msx_cart.c`, our own C, MIT; the register behaviour was read from the public descriptions of the cartridge and settled on
what SD Snatcher itself does, never copied from an emulator): the cartridge sits in slot 1 of a disk game, in place of the empty cartridge of its
BIOS source. Four banks of 8 KB at 4000h-BFFFh, selected by writes to 5000h-57FFh, 7000h-77FFh, 9000h-97FFh and B000h-B7FFh (the 128 KB space of 16 areas, the low four bits
of the value); a mode register, write-only, at BFFEh and BFFFh: bit 5 SCC+ mode (otherwise SCC mode), bit 4 RAM mode (the whole memory is writable), bits 0-2 let bank 1, 2 or 3 be written (bit 2 only with bit 5). The register of a bank that is writable stops answering: its write is data and the bank keeps the area it showed. In bank-select mode the memory reads like a
ROM: a write reaches the RAM only in a bank the mode makes writable, and then it is the RAM that is written, not the sound chip. The SCC window is 9800h-9FDFh
when bank 3 holds a value ending in 3Fh; the SCC+ window is B800h-BFDFh when bank 4's bit 7 is set (five waves of 32 bytes, the periods at B8A0h, the volumes at B8AAh, the
switches at B8AFh, the test register at B8C0h). In SCC mode a write to the fourth voice's wave also fills the fifth's, as on the real chip. The mixing levels are
stated, not validated.

**Two layouts:** the RAM is where the bank value says. Snatcher's layout has it at the bank values 0-7, SD Snatcher's at 8-15 (before the game writes anything,
the banks show nothing after a reset). SD Snatcher's detection loop tries the values 8 to 15 in turn (mode 20h, bank 3 = k, mode 3Fh, k written at 9000h-9003h,
mode 20h again); under the wrong layout the game says "INSERT SOUND CARTRIDGE" (seen on the reference), under the right one it goes on to its Konami
logo and its title. Later it alternates modes 20h and 3Fh every frame to stream data into the RAM.

**Which game gets it:** none by default. A reviewed table (`msx_rom.SOUND_CARTRIDGE`) lists the **first disk's SHA-256** of the Japanese and of the English set
of SD Snatcher, and of Project Melancholia's English translation v0.92 as its player reported its disk 1 (issue 14; that set was not run here) (numbers about a file, no disk byte); **Options > Machines > MSX2+ > Konami Sound Cartridge** (`--msx2plus-soundcart auto|none|snatcher|sd-snatcher`) overrides it. The
option exists for the MSX2+ only, which is where disk games are (an MSX1 or MSX2 disk game goes to the MSX2+). The report lists the cartridge under
`hardware_devices`; code run from its RAM is learned and translated with byte guards like any RAM code, and what the routes did not reach is the counted
interpreter fallback, shown per game as always. Quick states are `msx-state-8`: the mode, the banks and the 64 KB are in the state.

**Disk sets:** the Japanese set is `Disk 1 of 3`, `Disk 2 of 3`, `Disk 3 of 3` and a `Save Disk`; the English set's second disk is a hacked dump
(`[h Thevma][SCC]`, for the plain SCC) beside two `[SCC+]` disks. The automatic grouping of disks (`rom_sources.disk_sets`) keys on the title and the dump flags: it
groups the Japanese set into its three disks (the save disk stays a separate file), but it cannot group the English one (it lists the `[SCC+]` disks 1 and 3 as an
incomplete set and leaves disk 2 alone). For the English set, and to keep the save disk in the game's drive list, give the converter an M3U of your own that names the
disks in order, the save disk last: the converted games delivered with this change were made so. Disk 1 boots from a plain `.dsk`; the bad-sector protection of
the original disk is not triggered by these dumps.

**Proof, and its limits.** Hardware (`native/msx_machine/msx_hardware_checks.c`, 60 added checks, authored Z80 writes to the registers): the layouts, the ROM-like reads,
the bank registers, the mode bits, the two windows, the five waves, the sound steps. Against **the reference interpreter** (the three programs compared as for every game): on
the extended level, attract 7,000 frames, play 7,000 and a long route of 18,000, **0 interpreted instructions**, each route equal to a fresh reference field by field and frame by
frame and to the compressed file (both sets). A 12,000-frame run of the reference, with the cartridge's register writes traced, against the delivered game: every frame's row (CPU,
RAM, picture, sound) equal. Played with no input, both games go through the Konami logo, the title, the "First Contact" text, the skull, "SD SNATCHER" and the city scene of the
intro, in Japanese or in English. **Against openMSX 22.0** (a private comparison emulator, run headless as a separate program and read as a black box; the Windows release zip, SHA-256 7168fe87…f7c9): our own Z80 test program (authored for this, no ROM byte of anyone's) runs from a 32 KB cartridge in slot 1, switches pages 1 and 2 to the Sound Cartridge in slot 2 and replays a table of writes and reads of 4000h-BFFFh, then page 3 is dumped on both machines (C-BIOS 0.29a, the cartridge's power-on RAM set to FFh on ours, as openMSX's). Every mode value 00h-FFh, for each of the two layouts, with the four banks on their own areas: which banks take a write and which bank registers answer, 256 modes each. The first run found one difference: openMSX stops the register of **each bank that is writable**, not only with bit 4 (104 of 256 modes differed); ours was changed to that and the 256 modes now agree in both layouts. Sixteen seeded random sequences (about 2,000 operations each, banks, modes, writes and reads anywhere, in each layout): 4,783 reads of the memory, **0 differences**. Reads inside the sound chip's windows (9800h-9FDFh, B800h-BFDFh): 296 of 6,285 differ, always a waveform byte read back; a plain write and read-back of a wave (even with the channel playing) agrees, the cause of the rest was not isolated, and the test and deformation registers are never written by this test. The sound itself (the mixing, the periods, the volumes) was not compared with openMSX. **Not done:** no comparison with a real cartridge; the English disk 2 was not reached by the routes (it needs a played game; its cartridge accesses sit in compressed data, so they
could not be read from the disk), so it is **not shown** that the hack works with this model; the SCC+ sound itself was not listened to against a real machine. Native code, CPU
agreement: as above. CPU fidelity, hardware fidelity, gameplay and physical latency: not claimed.
