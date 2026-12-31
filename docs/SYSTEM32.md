# Sega System 32

**Status: supported** (from 1.15.0, on the owner's play test of 13 December 2026). The profile `sys32` recognises Sega System 32 arcade romsets and
converts them through the shared arcade player ([ARCADE_PLAYER.md](ARCADE_PLAYER.md)). This page says what "supported" covers, what was measured and what
is left out.

## At a glance

| | |
|---|---|
| What you give | a MAME romset ZIP. No firmware, no key; a missing EEPROM file is not asked for |
| Controls | a joystick and up to six buttons, a wheel, pedals, guns or trackballs by game ([CONTROLS.md](CONTROLS.md#sega-system-32)) |
| Switches, test menu, quick states | F2's DIP switches page, the cabinet's Test (key 0) and Service (key 9), F8, F9 and F2 › Saves: [what the arcade boards of 1.15.0 share](CONTROLS.md#the-arcade-boards-of-1150) |
| What the cabinet keeps | the 93C46 EEPROM: settings and scores |
| Players | up to four, in the advanced mode; played by the owner between two PCs (Golden Axe: The Revenge of Death Adder, 30 December 2026; [MULTIPLAYER.md](MULTIPLAYER.md#machines)) |
| Qualification | the `sys32` column of [QUALIFICATION.md](QUALIFICATION.md#progress-through-the-qualification-list); partial: the CPU evidence (G10: an independent model, with differences listed [below](#the-v60-against-an-independent-model)), and the hardware proof (G11) |
| Sources | section 4, and [UPSTREAMS.md](UPSTREAMS.md#the-pins): this machine has a MAME pin of its own, for the V60 core |

## What "supported" means here

* **What is offered.** The single-board System 32 games of the catalogue, from the player's own MAME romset ZIPs: the NEC V60 and the sound Z80 run as native
  steps, with a counted interpreter for what they do not reach (0 instructions on every route tried). The V25 of `ga2` and `arabfgt` is **emulated** and counted
  apart, the FD1149 modules are **simulated after MAME**. Up to four players, quick states, the controls pages, CRT looks, multiplayer rollback.
* **What backs it.** An agreement with MAME 0.289 on seventeen sets (memories and, on all but `f1lapj`, pictures), the converter's own fresh interpreted
  reference on every conversion, and the owner's play of F1 Super Lap, Alien3 and Jurassic Park (« perfect »). It is not hardware fidelity: nothing was compared with a real board, and
  no test vectors exist for the V60; an independent model of its instruction set stands in, with the differences listed
  [below](#the-v60-against-an-independent-model) (the Z80's vectors pass, `tools/z80_boards_selftest.py`).
* **Known limits.**
  * Rad Rally (`radr`) is refused: « no picture was produced » (its ZIP lacks two sound ROMs and the factory EEPROM; with substitutes, MAME shows black too).
  * Burning Rival (`brival`) and Dragon Ball Z: V.R. V.S. (`dbzvrvs`) were never run: no romset here matches the catalogue.
  * Games on two linked boards, the quiz boards with a CD-ROM drive, and the Multi 32 are not included.
  * Nobody has listened to the sound against a board. The two gun games were played with a mouse, not with a light gun.
  * No path sharing: the whole program is translated at once and a conversion learns nothing to share (gate G16).

## 1. Scope

| In scope | Left out of this profile |
|---|---|
| The single-board System 32 games: 39 sets (15 parents) of the 63 the driver lists (24 parents), read from the player's own MAME romset ZIPs | the games on two linked boards (`f1en`, `arescue`), the quiz boards with a CD-ROM drive and a printer, the sets MAME marks as not working, the Multi 32 |

The board is a NEC V60 main CPU, a sound Z80, two YM3438 and an RF5C68, tilemaps, zoomed sprites and a mixer with blending, and a
93C46 EEPROM for the settings and the scores. The V60 runs as native steps, one an instruction, with a pinned copy of MAME's own core
(BSD-3-Clause) as the reference and the counted fallback.

### What is left out, and why

| Left out | Reason |
|---|---|
| Air Rescue and F1 Exhaust Note (`arescue`, `f1en`: 6 sets) | F1 Exhaust Note runs on two linked System 32 boards, and Air Rescue on two boards with a uPD77P25 DSP that MAME answers by a simulation: a game that needs two machines, or a chip, is out of the first scope |
| Soreike Kokology and its second volume (3 sets), the AS-1 controller (4 sets) | The CD-ROM and printer boards, two of them not working in MAME; the AS-1 (laserdisc) is not working in MAME either. The converter has no model of those peripherals |
| The Multi 32 (11 sets: Title Fight, OutRunners, Stadium Cross, Hard Dunk) | Another main CPU (V70), another sound chip (MultiPCM) and two screens: a machine of its own, to come later on its own profile and its own qualification. Taken off the list on 3 December 2026: no work on it; maybe later, through multiplayer, each player seeing their own screen on their own PC as on the cabinet |

Also outside this profile: the link between two cabinets, the motors and lamps of a cabinet.

### Protections, by kind

| Kind | Games | For the converter |
|---|---|---|
| none | Alien3: The Gun, Holosseum, Jurassic Park, Rad Mobile, Rad Rally, Slip Stream, Spider-Man: The Videogame, the SegaSonic prototype, F1 Super Lap (unprotected set) | nothing; the two-word ROM patch Jurassic Park needs for its missing drive board would be reviewed data keyed by the dump |
| a NEC V25 running an encrypted program | Golden Axe: The Revenge of Death Adder, Arabian Fight (3 sets each) | MAME's NEC core as a counted device interpreter, named emulated and kept apart from the V60 and Z80 counters; the decryption is done at conversion |
| FD1149 module (its program never read out) | Burning Rival, Dark Edge, Dragon Ball Z: V.R. V.S., F1 Super Lap, SegaSonic The Hedgehog, The J.League 1994 | the small handlers MAME gives, as reviewed data keyed by the dump, named « simulated after MAME », never as hardware fidelity |
| uPD77P25 DSP | Air Rescue | out (see above) |

The Super Visual Football sets run with nothing installed in that slot.

## 2. What is built (2 December 2026)

| Piece | Where | Checked by |
|---|---|---|
| The ROM-free catalogue of 63 sets: ROM layouts, board kinds, inputs and the reason of each refusal, adapted from MAME's driver at a pinned revision (never a ROM byte) | `assets/sys32-catalogue.json`, `retrorecomp/sys32_catalogue.py`, `tools/build_sys32_catalogue.py` | `tests/test_sys32_profile.py` (the pinned hash, 63 sets, 39 in scope) |
| The romset reader: members found by CRC and size, checked against the SHA-1; a split clone reads its parent's ZIP beside it; the former name `spidey` stands for `spidman` | `retrorecomp/sys32.py` | `tests/test_sys32_profile.py` (ZIPs built by the test) |
| The profile: it recognises a romset ZIP by its program ROMs | `retrorecomp/systems/sega_system32.py` | `tests/test_sys32_profile.py`, `tests/test_machine_registry.py` |

| The V60: MAME's core fetched file by file at the pinned revision, staged with anchored edits (what C leaves undefined is fixed to what MAME's x86-64 build gives; what would crash the program is fenced), compiled behind a stand-in for `emu.h` | `retrorecomp/sys32_mame.py`, `native/sys32_machine/mame/`, `sys32_v60.*` | `tools/sys32_v60_selftest.py`: 10,955 cases of random and authored encodings, 0 failed; and 6,000 single instructions (110 handlers, register and immediate operands) run in the MAME 0.289 program itself, one difference: `SHL.B` by -128, undefined in C, where its compiler made a flag that does not match the byte |
| The V60 decoder, its tables read from the executor's own handlers | `retrorecomp/sys32_v60.py` | the same self-test (each length is what the core adds to the PC; what it calls invalid is what the core stops on), `tests/test_sys32_v60.py` |
| The native V60 steps: every byte position of the program ROM has its step. A body is the handler of the staged core compiled for one form of instruction (handler, addressing modes); registers, displacements and immediates are read from the program | `retrorecomp/sys32_codegen.py`, `native/sys32_machine/sys32_native.*` | the same self-test: 69,056 cases of 5,094 forms with random registers and flags, each on the step and on the core; every register, the flags and each bus cycle in its order equal, 0 failed. Four errors put in on purpose (an increment, the sign of a displacement, a carry, an extra read) were each seen |
| The board: memory maps, interrupt controller, timers, EEPROM, and the order of the processors and timers after MAME's scheduler; its I/O chip is the 315-5296 module of the Sega arcade boards | `native/sys32_machine/sys32_board.*`, `sys32_sched.*`, `sys32_eeprom.c` | `tools/sys32_mame_compare.py`, below |
| The picture: tile planes with zoom and row scroll, clip windows, text, bitmap, sprites with zoom and shadows in two frame buffers, the mixer with blending; MAME's code at the pinned revision plus two later MAME commits, `2ff302b` (opaque tile pens) and `3fbae46` (sprites that blend with a layer below, pen priority) | `native/sys32_machine/sys32_video.*` | pictures compared with MAME's, below; `tests/test_sys32_video.py` (authored scenes, no ROM) for the two commits |
| The protections and the special controls: the six FD1149 modules by what MAME says they do (« simulated after MAME »), the V25 of `ga2` and `arabfgt` as MAME's own core, **emulated** and counted apart, the converter of wheels, pedals and guns, the trackball counters | `native/sys32_machine/sys32_extra.*`, `sys32_v25.*`, `mame_v25/` | `tools/sys32_mame_compare.py`, below |
| The sound board: the Z80 (the shared module of the arcade boards: its fixed ROM translated at every byte position), two YM3438 and the RF5C68 (shared modules), the sound interrupt controller | `native/sys32_machine/sys32_sound.*` | shared RAM and recordings compared with MAME's, below |
| A set's memory regions from the player's archives: the shared loader of the arcade machines (`retrorecomp/arcade_regions.py`) and what is the System 32's own | `retrorecomp/sys32_board.py` | `tests/test_sys32_v60.py` (authored bytes) |
| The conversion: the board behind the shared player's contract, and what the machine declares to the shared loop (controls, switches, routes with wheels, pedals, guns and trackballs moving, what is simulated or emulated) | `native/sys32_machine/sys32_arcade.cpp`, `retrorecomp/sys32_machine.py` | `tests/test_sys32_machine.py`; the conversions, below |

### The V60 against an independent model

No test vectors exist for the V60, and no chip is at hand. `tools/sys32_v60_model.py` is an independent model of its instruction set, written
from the processor's documentation by an author who had read neither MAME nor this project's V60 code. `tools/sys32_v60_vectors.py` runs it
against the pinned core and the native step: 101 mnemonics (data movement, arithmetic, logic, shifts, multiply and divide, single bits,
decimal) and the conditional branches, 482 encodings, 34,476 cases of edge and seeded random values. Floating point, strings, bit fields,
control transfer and privileged instructions are not modelled.

* **The native step and the core agreed on every case.**
* **The model and the core agree** on moves and extensions, add, subtract, compare, negate, logic, `ROT`, the branch conditions and decimal
  digits that are valid.
* **The core differs from the documentation**, and the difference is kept (MAME wins by default): `OV` of a left `SHA` that changes the sign
  bit, `OV` of a signed `MUL`, `CY` of a right `SHA` beyond the width; counts of 32 or more, taken modulo 32, and a count of -128; no
  exception on a zero divisor, a bit number above 31 or a bad decimal digit; `OV` left as it was by `MULX` and by a division that worked.
* **The documentation can be read two ways** (`ROTC` by a count of the width or more, among others): counted apart, not judged. The core turns
  the whole ring of width + 1 bits.

The list is in the tool: a difference that is not in it fails the run. It is evidence about what the instructions should do, not a measure of
a real V60; which of these cases a game executes was not measured.

### Where MAME is not followed, and where nothing can be

* **`DIVX` and `DIVUX` whose quotient does not fit, or by zero** (« manual wins », the one case): MAME's program stops with the host's own
  exception there (seen on the 0.289 binary), so it gives no result to follow. The destination is kept and OV is set, as the processor's documentation says.
* `SHL.B` by -128 is undefined in MAME's C; its compiler made a flag that does not match the byte. Not imitated.
* The eighth addressing mode as an address operand: MAME logs it and goes on with what the operand before it left. It stays on the core,
  counted as interpreted, and stops where the left-over would be no register. MAME's note says F1 Super Lap meets it: the 3,000 frames
  of `f1lapj` below do not.
* The sound Z80 runs whole instructions; MAME's stops and goes on inside one. A port write lands a few T-states away from MAME's. What came
  of it on the routes below: no difference in the memories the V60 sees, and voices of `svf` that begin up to some milliseconds away.
* MAME's picture code at the pinned revision is newer than 0.289's (clip windows line by line, sprite group bits, flipped background): a game
  that uses those differs from 0.289's pictures. `f1lapj` does: 239 of its 2,999 pictures have a sprite group another way round, and with 0.289's
  rule put back for one run all are equal. The newer rule is kept.
* The picture also follows two MAME commits newer than the pin, both checked by their author against footage of real boards (`darkedge`, `radm`, `dbzvrvs`,
  `titlef`): `2ff302b`, pen 0 of a tile plane drawn opaque where `$31FF8E` bits 8 to 11 ask for it, only in tiles whose name has bit 13, and the
  bitmap's colour kept below bit 13; `3fbae46`, a sprite whose palette bits above its group are clear blends with a layer below that blends with the
  sprites by a comparison, and the mixer's `$4E` bit 12 lets pens 8 to F of a tile plane of the sprite's own priority cover it. The games that use
  them (black holes in Dark Edge's sky, Dragon Ball Z's title, the rear-view mirror of Rad Mobile among them) differ from MAME 0.289's pictures there,
  as they should; the comparisons in the tables below were made before, against 0.289. Each sprite buffer keeps a blend mark beside it, saved in the
  quick states. Compared on 21 December 2026 with a build of MAME that has both commits (its master at `8b4c02c616`), 9,000 frames each, a long attract
  run then two coins and a seeded play: memories equal on all five sets and every picture equal on `darkedgej` (5,874 of 8,999 differed before the two
  commits were taken), `radmu` (29 did), `alien3`, `sonic` and `f1lapj` (none did, before or after, on these routes).
* The cabinet link board is MAME's simulation as a ring of one cabinet, which is what MAME does by default (its board joined to itself). F1 Super Lap waits for ever
  without a ring. Two cabinets are never linked. Rad Rally's program of that board is written the same way and was never seen working (below).

### The board against MAME 0.289 (2 December 2026, Windows)

`tools/sys32_mame_compare.py` runs a set headless on the board with its native steps, and MAME 0.289 with the same port values. Compared at the start
of every blanking: the V60's PC, a checksum of the work RAM, the video RAM and the sprite RAM, and one of all the pixels.

| Set | Run | Memory and PC | Pictures | V60 instructions, native / interpreted |
|---|---|---|---|---|
| `spidman` | a credited play route of two players, 6,000 frames | all equal | all equal (5,999 compared) | 201,349,375 / 0 |
| `holo` | the same route file, 4,800 frames | all equal | all equal (4,799 compared) | 161,079,500 / 0 |
| `svf` | the same route file, 4,800 frames | all equal | all equal (4,799 compared) | 161,079,500 / 0 |

A frame where the board changes its width is left out: MAME hands out the old picture cut to the new width. The first 2,013,494
instructions of `spidman` (60 frames) were also compared one by one between the native steps and the core: equal. The sound Z80 ran
85,065,269 instructions on `spidman`'s route, 73,323,970 on `holo`'s and 65,728,854 on `svf`'s, all native.

The sound, second by second on those routes (two mixers and two resamplers: the waves are never equal):

| Set | Level against MAME's | Correlation of the waves | Lag |
|---|---|---|---|
| `spidman` | 0.98 to 1.03 | 0.91 to 0.999 | 0.06 to 0.1 ms |
| `holo` | 0.92 to 1.02 | 0.89 to 0.998 | 0.06 to 0.12 ms |
| `svf` | 0.96 to 1.03 | 0.83 to 0.998 up to second 26, then 0.18 to 0.998 | -0.17 to 0.17 ms |

`svf`'s low figures were looked at voice by voice, on ten moments of 0.2 s: given a delay of its own, each voice is MAME's again (what is left falls
from about the size of the sound to a tenth of it). The voices begin at other moments than in MAME, mostly within 2 ms of it, one 5 ms, and a few
very quiet ones where the measure says nothing. The sound program's main loop picks its next note a pass earlier or later; the
Z80 that runs whole instructions is the likely cause, not proven. The V60, the memories and the pictures do not see it on those routes.

Six more sets, 3,000 frames each of a credited route that plays (looked at: a fight, a level, a shooting stage, a race), with the special
controls moving where the game has them:

| Set | What it adds to the board | Memory and PC | Pictures | V60 native / interpreted |
|---|---|---|---|---|
| `ga2` | the V25, 20,834,848 instructions **emulated** | all equal | 2,999 equal | 100,674,688 / 0 |
| `arabfgtu` | the V25, 30,763,180 instructions **emulated** | all equal | 2,999 equal | 100,674,688 / 0 |
| `darkedgej` | the FD1149 module, four-player sub-board | all equal | 2,999 equal | 100,674,688 / 0 |
| `sonic` | the FD1149 module, three trackballs | all equal | 2,997 equal | 100,674,688 / 0 |
| `jpark` | two guns; two words of the program replaced, as MAME does (its drive board has no model) | all equal | 2,999 equal | 100,674,688 / 0 |
| `slipstrm` | a wheel and two pedals | all equal | 2,998 equal | 100,674,688 / 0 |

Three more sets were run on the same route with the wheel or the guns moving, 3,000 frames each, from the maintainer's romsets. These romsets
do not hold the EEPROM of the factory that MAME 0.289 wants for `radmu` and `alien3`, so both sides started with a blank one:

| Set | What it adds to the board | Memory and PC | Pictures | V60 native / interpreted |
|---|---|---|---|---|
| `radmu` | a wheel and two pedals; it says « Motor trouble » in both, no motor being there | all equal | 2,999 equal | 100,674,688 / 0 |
| `f1lapj` | the FD1149 module, the cabinet link board | all equal | 2,760 equal, 239 differ (above) | 100,674,688 / 0 |
| `alien3` | two guns | all equal | 2,999 equal, but on the « PULL TRIGGER » screen: the route's coin went to player 2 and only player 1's trigger was pulled (found 4 December 2026, below) | 100,674,688 / 0 |

**Alien3: The Gun played, and its flickering HUD** (4 December 2026, lead/wave3 33bcdff6). The maintainer saw the life bar « shake » in the delivered game. Run again
with both coins and both triggers, 3,600 frames, a blank EEPROM on both sides: memory all equal, **3,599 pictures equal** to MAME 0.289's, both players in play;
V60 120,809,625 native, 0 interpreted. The bar is drawn on one frame out of two in MAME as on our board, and it is the program's doing: its main loop
runs at 30 Hz and writes two sprite lists each time, the positions of the second a step further (60 Hz motion), and some sprites, the HUD's among them,
in one list only; every frame a jump at the head of the list (word `0x400010`) picks the next of four lists. On a monitor this is a 30 Hz flicker; the
8-pixel jumps are the picture shaking when the player is hit. Nothing was changed in the board. The LCD looks of F3 keep part of the last picture and
soften it; no real board was compared, so whether a cabinet shows the same is not known. The routes of `radmu` and `f1lapj` in the table above were not
checked for play in the same way.

Five more sets, 3,000 frames each of a credited route (3 December 2026), read out of the maintainer's family ZIPs:

| Set | Memory and PC | Pictures | V60 native / interpreted | Sound: level, correlation, lag |
|---|---|---|---|---|
| `ga2u` (the V25 **emulated**, 20,834,848 instructions) | all equal | 2,999 equal | 100,674,688 / 0 | 0.995 to 1.000, 0.998 to 1.000, -0.10 to -0.06 ms |
| `spidmanu` | all equal | 2,999 equal | 100,674,688 / 0 | 0.982 to 0.997, 0.915 to 1.000, -0.10 to -0.06 ms |
| `svs` | all equal | 2,999 equal | not kept / not kept | 0.977 to 1.021, 0.366 to 0.998, -0.17 to 0.12 ms: `svf`'s case (above) |
| `jleagueo` | all equal | 2,999 equal | not kept / not kept | 0.977 to 0.999, 0.961 to 0.999, -0.10 to -0.06 ms |
| `sonicp` | all equal | 2,997 equal | not kept / not kept | 0.972 to 0.998, 0.944 to 0.996, -0.08 to -0.06 ms |

The line with the V60's counts was cut out of the log on three of them; their conversions below have theirs.

**Rad Rally (`radr`) has not been seen working.** Its ZIP lacks two sound ROMs, which are those of Rad Mobile, and the EEPROM of the factory. A scratch copy put
together from the two, with a blank EEPROM, gives a black picture and no sound for 3,000 frames in MAME 0.289 and on our board alike (the memories are equal), and
still no picture after 9,000 frames on ours. The converter refuses it: « no picture was produced ». With its real EEPROM it was never tried.

Never run here for want of a romset that matches the catalogue: `brival`, `dbzvrvs`, `jleague` and the other clones of these families.

The sound of six of them, second by second on those 3,000 frames (left channel; whole band, then both recordings cut above 6 kHz):

| Set | Level, whole band | Correlation, whole band | Level, below 6 kHz | Correlation, below 6 kHz | Lag |
|---|---|---|---|---|---|
| `ga2` | 0.991 to 1.000 | 0.993 to 1.000 | 0.995 to 1.000 | 0.996 to 1.000 | -0.10 to -0.06 ms |
| `arabfgtu` | 1.123 to 1.199 | 0.773 to 0.902 | 0.994 to 1.010 | 0.971 to 0.990 | -0.12 to -0.10 ms |
| `darkedgej` | 0.952 to 0.998 | 0.929 to 0.999 | 0.977 to 0.998 | 0.980 to 0.999 | -0.10 to -0.06 ms |
| `sonic` | 0.897 to 0.998 | 0.856 to 0.999 | 0.950 to 0.999 | 0.945 to 1.000 | -0.10 to -0.06 ms |
| `jpark` | 0.983 to 1.004 | 0.955 to 0.997 | 0.989 to 1.000 | 0.980 to 0.999 | -0.10 to -0.08 ms |
| `slipstrm` | 0.991 to 1.009 | 0.944 to 0.995 | 0.995 to 1.006 | 0.972 to 0.998 | -0.15 to -0.06 ms |

`arabfgtu` is brighter than MAME's recording: within 0.4 dB up to 6 kHz, 1 to 2 dB more from 6 to 10 kHz, more above. The cause is MAME's converter, not the
board: on that route the RF5C68 is silent, and MAME's default converter averages the YM3438s' samples (55,930 Hz) two by two before it makes 48,000 Hz. With
that formula on our own samples (3 December 2026, five seconds of the route) the level is 0.99 to 1.01 of MAME's instead of 1.13 to 1.19; the eight bands from
0 to 24 kHz are within 0.3 dB on four of the seconds, and within 3.6 dB on the quietest. The correlation goes from 0.77-0.90 to 0.86-0.94; what is left may be the
sub-sample phase of two converters and was not looked at. Our board hands the player the chips' own 55,930 Hz samples, so nothing was changed. Neither
has been compared with a board. The V25 of MAME 0.289 is an older text than the pinned one: on the two V25 runs nothing differs.

The three others, the same measure (left channel, whole band), both recordings made in one run (3 December 2026):

| Set | Level | Correlation | Lag |
|---|---|---|---|
| `alien3` | 0.991 to 0.998 | 0.981 to 0.999 | -0.10 to -0.06 ms |
| `f1lapj` | 0.987 to 0.998 | 0.967 to 1.000 | -0.10 to -0.06 ms |
| `radmu` | 0.986 to 1.024 | 0.870 to 0.992 up to second 40, then down to 0.393 at second 47 | -0.17 to -0.06 ms |

The memories the V60 sees and the pictures of `radmu` are equal all the while and the level stays MAME's: it looks like `svf`'s case (voices that begin a little earlier or
later, above), but it was not looked at voice by voice.

On the eight sets of the panel's census, 2,400 frames each, the native steps were also compared with the core in the same build: the same
checksums in every frame. That comparison was made before five of those boards were complete.

| Set | Forms | Generated source | Program |
|---|---|---|---|
| `holo` / `arabfgt` / `jpark` / `sonic` | 6,951 / 8,997 / 9,781 / 10,219 | 5.4 / 6.7 / 7.5 / 8.0 MB | 3.5 / 4.1 / 4.6 / 4.8 MB |
| `slipstrm` / `spidman` / `svf` / `ga2` | 10,304 / 10,743 / 11,265 / 11,824 | 9.7 / 7.4 / 8.6 / 8.7 MB | 6.0 / 4.3 / 5.1 / 4.9 MB |

Translation, build and run took 19 to 30 seconds a set on a busy PC (no timing).

What this says: on those runs our board, its native steps and the order of events agree with MAME. The V60 steps **are** MAME's handlers, so they
are no independent evidence of a V60, and nothing here was compared with a board. A V60 instruction costs MAME's average of 8 clocks,
whatever it is: no timing of the processor is claimed.

### The conversions (2 and 3 December 2026, Windows and Linux, development only)

Seventeen sets were converted through the shared loop at the standard level, 2,400 frames of an attract route and of a play route each (the machine's own script
moves the wheels, pedals, guns and trackballs). On every one of them **no V60 or Z80 instruction was interpreted**, the native traces (registers, RAM,
pictures, sound) were the fresh reference's before and after the compression, F9 went on in a fresh process, a truncated state was refused and 36 of 36 multiplayer
snapshots replayed. The V60 runs 80,539,750 instructions a route, the same number everywhere since each costs 8 clocks.

| Set | Z80 instructions, attract / play | V25 (**emulated**), attract / play | Compressed program |
|---|---|---|---|
| `spidman` | 37,673,113 / 34,751,770 | - | 9.6 MB |
| `ga2` | 39,938,609 / 37,811,293 | 16,668,181 / 16,668,181 | 10.1 MB |
| `arabfgtu` | 37,686,567 / 36,912,712 | 24,775,974 / 24,753,679 | 10.0 MB |
| `holo` | 37,726,447 / 37,046,710 | - | 6.2 MB |
| `svf` | 34,658,970 / 33,407,810 | - | 9.0 MB |
| `darkedgej` | 37,533,083 / 35,317,983 | - | 8.0 MB |
| `sonic` | 33,075,745 / 32,369,274 | - | 6.9 MB |
| `jpark` | 34,152,453 / 33,030,180 | - | 10.4 MB |
| `slipstrm` | 31,835,636 / 31,727,372 | - | 4.6 MB |
| `f1lapj` | 39,720,298 / 37,876,875 | - | 8.2 MB |
| `radmu` | 36,616,538 / 35,716,198 | - | 7.6 MB |
| `alien3` | 35,582,306 / 34,421,180 | - | 11.0 MB |
| `ga2u` | 39,938,609 / 38,660,255 | 16,668,181 / 16,668,181 | 10.1 MB |
| `spidmanu` | 37,673,113 / 35,956,173 | - | 9.6 MB |
| `svs` | 34,658,970 / 33,449,878 | - | 8.9 MB |
| `jleagueo` | 35,577,212 / 34,298,110 | - | 8.4 MB |
| `sonicp` | 33,491,788 / 32,113,841 | - | 5.7 MB |

The last five are of 3 December 2026, on Windows only. Pictures of their play routes were looked at: a fight, a street, two football matches and a trap level.

These are short scripted routes: they say nothing of a whole game. A pass is enough on all of them, since the whole program is translated at once.

**The extended level** (3 December 2026, Windows, eight sets one after the other, each with a third route of 18,000 frames, five minutes of scripted play with a few coins):

| Set | Z80 instructions of the long route | V25 (**emulated**) | Distinct pictures | Last frame heard |
|---|---|---|---|---|
| `spidman` | 271,137,596 | - | 9,561 | 8,119 |
| `ga2` | 282,837,560 | 125,001,515 | 13,124 | 11,290 |
| `slipstrm` | 239,642,388 | - | 8,908 | 18,000 |
| `holo` | 276,440,945 | - | 5,077 | 15,926 |
| `sonic` | 234,952,866 | - | 14,056 | 12,690 |
| `jpark` | 244,446,461 | - | 10,780 | 13,937 |
| `arabfgtu` | 270,392,910 | 179,546,470 | 10,125 | 9,008 |
| `svf` | 252,578,587 | - | 13,368 | 18,000 |

The V60 ran 604,048,125 instructions on each, all native, the Z80 all native too, and the traces are the fresh reference's, before and after the compression; the picture moves to the end. Ten captures a
route were looked at: every set plays (a street, a forest, a race, rounds, a trap level, a jeep ride, a ship, two matches). Where the sound stops early, the captures after it show the game over
and the demonstration. The short attract routes of those six sets are silent too, and on the runs compared with MAME its recording was silent before the first coin. `alien3`, `f1lapj`, `radmu`,
`darkedgej` and the five sets of 3 December were not run at this level. The eight runs are from before Holosseum's picture was turned over.

**Holosseum** shows its monitor in a mirror, so its program draws upside down. The player showed it so until 3 December 2026, when a long route's captures were looked
at; the board now turns the picture over (MAME's `ORIENTATION_FLIP_Y`, the catalogue's `flip_y`, this set alone). Converted again: 2,400 frames of each route, no
V60 or Z80 instruction interpreted, the title, the choice of the fighter and a fight upright. The comparison with MAME above is of the pixels before it.

**Linux** (Debian 13 under WSL, 2 and 3 December 2026, the same loop on the first twelve sets, before the accelerator and the brake had their own words): on both
routes of every set the hashes of the registers, the RAM, the pictures and the sound, the whole trace and the number of instructions of each processor (the
emulated V25 included) are those of Windows, with no V60 or Z80 instruction interpreted. F9 went on in a fresh process and 36 of 36 multiplayer snapshots
replayed. Nobody has seen a window of them, and no match was run on Linux. This compares two builds of one source: it says nothing of a board.

**The exit panel** (13 December 2026, tree `1f8cff86`): `ga2`, `spidman`, `slipstrm`, `holo`, `sonic`, `jpark`, `radm` and `svf` converted at the extended level on
Windows and on Debian 13 (WSL), from empty scratch libraries: every route's hashes and counts are equal on both, 0 V60 and 0 Z80 instructions interpreted, the V25 of
`ga2` 125,001,515 emulated instructions on its longest route, 36 of 36 snapshots, the state continued in a fresh process, `tools/release_check.py` passes on all
sixteen reports. Every `observations.json` is empty: nothing to share.

**The consolidation panel** (21 December 2026, tree `65c1fb2b`, with the two later picture commits): the eight games above plus `alien3`, `arabfgt`, `darkedge` and
`f1lap`, converted at the extended level on Windows and on Debian 13 (WSL), from empty scratch libraries. On each of the twelve, the 18 hashes and every value of
the final checks are the same on both, 0 V60 and 0 Z80 instructions interpreted, the V25 of `ga2` 125,001,515 and of `arabfgt` 179,546,470 emulated instructions on
the longest route, the multiplayer snapshots and the fresh-process state pass, `tools/release_check.py`'s checks pass on all 24 reports. Nobody watched or listened.

### Matches on one PC (2 December 2026)

`tools/netplay_game_smoke.py`, hidden copies of one game with scripted pads, 2,000 to 2,400 frames, the digests of every seat equal every 60 frames:

| Game | Seats | What |
|---|---|---|
| `spidman` | 2 | delay tier; delay tier with a match's state saved and loaded; rollback with latency, jitter and loss |
| `spidman` | 4 | rollback with loss, and a restart for everyone |
| `sonic` | 3 | rollback with loss, the sticks turning three trackballs |
| `alien3` | 2 | rollback, two guns aiming at random |
| `slipstrm` | 2 | rollback with loss, both seats on one cabinet's wheel and pedals, after the accelerator and the brake got their own words |

No two PCs, no person, no Internet in those runs; the owner played Golden Axe: The Revenge of Death Adder between two PCs on 30 December 2026.

Player features that come with the shared player: quick states (machine number 10 of the 16-bit family's file), the controls and autofire pages, the
CRT looks, fast forward, the switch page with the four unnamed switches of the board, the cabinet's Test and Service buttons that open a game's test
menu and choose in it, the accelerator and the brake as one analogue word each, box art, and the hooks of a multiplayer session. The 93C46 EEPROM, which keeps a cabinet's settings and scores, has its save file, and a reset
keeps it, as a cabinet switched off and on. The owner played three games with them (13 December 2026, a mouse for the guns), without checking each one; no match was made between two PCs that day.

The guns: a game puts its own cursor where the value of the gun's potentiometer says, and no game uses the whole range the same way. The board turns the pixel
a player aims at into the value that brings the cursor there, from points measured on the board (`sys32_board.AIM`). On the pixels its cursor can reach, the cursor
of `jpark` was within about 2 pixels of the aim for both guns, and that of `alien3` within about 2 pixels across and down for the first gun (the second was
not measured). `alien3` without the EEPROM of the factory has no gun adjustment at all and cannot be aimed until it is made in the test menu (`sys32_machine.gun_setting` gives the
script that makes it, for the conversion to keep the EEPROM it writes as the first-start save: proven 4 December 2026, the EEPROM then holds X 00 to FF and Y 01 to FF for both guns); the figures above are
after it. The owner played both games with a mouse (13 December 2026: « parfaits, sans flash, impeccables »); a pad or a light gun in a real window was not tried.

With empty limits the cursor of `alien3` does not follow the gun (off the screen, or stuck at its bottom edge). A game closed during that first start left exactly such a save, which no later start mended (seen on 13 December 2026:
the adjustment runs only while there is no save). A saved EEPROM that holds the game's empty limits (81 7F for the four) in a copy whose check word is sound now gets the
adjustment's values and a new check word when it is loaded (`sys32_gun_save.c`); any other value is the player's. The file keeps its old bytes until the game next writes its memory, and is mended again at each start until then. Jurassic Park needs none: its limits are its own
defaults, written in the first quarter of a second of its first start (a close within it leaves one of them at FFFF; not mended).

**What a play teaches (F12, [ARCADE_PLAYER.md](ARCADE_PLAYER.md#what-a-play-teaches-f12)).** The sound Z80 gives its places: an offset in a sample bank, without any byte of the
ROM, or the four bytes of an instruction in the RAM shared with the V60. The V60 gives none, and this is on purpose: its whole program ROM has its steps already, and the
translation has no form for an instruction in RAM, so no row could change the next conversion (an instruction has up to 22 bytes, a record 16). No V60 code in RAM was seen on the
eight sets of the census, nor since. The V25 is emulated and gives none. No set leaves anything to the interpreter today, so this was shown on 3 December 2026 on `spidman` with the sound program
translated on its first 1 KiB only, and conversions whose route only inserts a coin: a played session of 1,800 frames ran 6,324,788 Z80 instructions interpreted; recorded, it gave 843 offsets, and the next
conversion ran the same session with none, with the trace of before and of the reference. A damaged file and another machine's gave nothing, and the library kept no row. Code in the
RAM was not met by a game.

**The gear lever** of Slip Stream and Rad Rally keeps its place since 3 December 2026 (MAME's `PORT_TOGGLE`; before, the car stayed in one gear unless button 1 was
held). Seen on Slip Stream: button 1 pressed for five frames in a race moves the game's dial from LOW to HIGH, and it still says HIGH 800 frames later. At each change the window
says « Gear: High » or « Gear: Low ». The conversions, the matches and the Linux runs above are from before that: their scripts pressed a plain button. Rad Rally's lever was not tried.

**The special controls, set by set** (6 December 2026, conversions from lead/wave3 ef31416e plus spec/sys32-13, Extended, 0 V60 and 0 Z80 instructions
interpreted). The wheel is on the left stick (full lock at full tilt) or left and right; the accelerator on the right stick up, the brake down, or on the
first buttons the game does not read:

| Sets | Controls | Buttons | Seen in a scripted run (values, not a stick) |
|---|---|---|---|
| `slipstrm`, `slipstrmh`, `radr` | wheel, accelerator, brake | 1 gear LOW/HIGH (keeps its place); pedals on 2 and 3 | Slip Stream, 3 December (above); Rad Rally never runs |
| `radm`, `radmu` | wheel, accelerator, brake | 1 lights, 2 wipers; pedals on 3 and 4 | `radmu`: two coins start a race, 129 mph, the wheel turns the car; « Motor trouble » as in MAME (no wheel motor) |
| `f1lap`, `f1lapt`, `f1lapj` | wheel, accelerator, brake | 1 gear up, 2 gear down, 3 overtake; pedals on 4 and 5 | `f1lapj`: 211 km/h in fourth (automatic), the wheel's low values turn left |
| `alien3`, `alien3u`, `alien3j` | two guns | 1 trigger, 2 a second button MAME reads (its use not checked) | the gun adjustment above |
| `jpark`, `jparkj`, `jparkja`, `jparkjc` | two guns | 1 trigger; the cabinet's « Emergency » (MAME: read in the input test only) is not given | `jpark`: the cursor lands where the gun aims at three points |
| `sonic`, `sonicp` | three trackballs | 1 | the matches above |

A stick is a gun only on the `alien3` and `jpark` input ports (`sys32_machine.GUN_INPUTS`): Air Rescue's flight stick is not one (the set is refused:
two linked boards). MAME's sensitivity is not used, and the step of the keys is 10 a frame on every set (MAME has 20 on `f1lap`). No wheel, pedal or gun of a
person was tried.

**The EEPROM** was followed through its save file on the delivered `ga2` and `spidman` (SDL's hidden driver, 3 December 2026): the file is written when the game
closes, a second process leaves it as it is, a byte changed in both of its copies is noticed by the game, and on `spidman` one such byte survived. A
damaged file is set aside under another name and the game starts with a blank EEPROM. No setting or score was made and found again by a person.

What a player's window lacks is what the shared player lacks ([its limits](ARCADE_PLAYER.md#limits)): seats beyond four, and a mouse for the trackballs.

## 3. The five measures

Native code, CPU fidelity, hardware fidelity, gameplay validation and physical latency are separate measures. **Native code**: 0 interpreted instructions of the V60
and the Z80 on every route tried (the V25 is emulated and counted apart). **CPU fidelity**: the native steps equal the pinned core they replace; against an independent
model of the V60 the core differs in the cases listed above. **Hardware fidelity**: none claimed, only agreement with MAME on the runs above. **Gameplay validation**: the owner played F1 Super Lap, Alien3 and Jurassic Park
(13 December 2026); no set has been played through by a person. **Physical latency**: not measured.

## 4. Licences and upstreams

MAME's driver (BSD-3-Clause) is the source of the catalogue and of the board model; its V60 core, `src/devices/cpu/v60`, is staged and
compiled. The pin and the files to watch are in [UPSTREAMS.md](UPSTREAMS.md); the notice is
[`licenses/sys32-mame.md`](../licenses/sys32-mame.md). No firmware is needed and none is shipped.
