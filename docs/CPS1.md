# Capcom CPS-1

**Supported** machine profile (`cps1`, since 1.6.6): the standard CPS-1 arcade boards at 10
and 12 MHz (68000, Z80 sound CPU, YM2151 and OKI MSM6295), and, since 5 November 2026, the QSound boards
(CPS-1.5: Kabuki-encrypted Z80, QSound sound from a high-level model; [below](#cps-15-qsound-boards)); the CPS-2 is a profile of its own,
and bootlegs and a few special boards are outside this scope. The
sources and licences of the board model are in
[cps1-machine.md](../licenses/cps1-machine.md) and
[cps1-ymfm.md](../licenses/cps1-ymfm.md).

## Contents

1. [At a glance](#at-a-glance)
2. [Structure of the machine](#structure-of-the-machine)
3. [Engine and upstream](#engine-and-upstream)
4. [In the project](#in-the-project)
5. [Controls and options](#controls-and-options)
6. [States and saves](#states-and-saves)
7. [Qualification](#qualification)
8. [Known limits](#known-limits)
9. [History](#history)

Processors: [CPU_68000.md](CPU_68000.md) (main CPU) and [CPU_Z80.md](CPU_Z80.md)
(sound CPU). Dated measurements: [CPS1_LOG.md](CPS1_LOG.md).

## At a glance

| | |
|---|---|
| Status | Supported since 1.6.6, on the owner's decision of 1 November 2026 and the evidence in [QUALIFICATION.md](QUALIFICATION.md); the owner's play trials of 3 November (the standard boards) and 5 November 2026 (the QSound boards) are recorded there. The report says `completed` when no 68000 or Z80 instruction was interpreted on the final routes, `experimental` when some was (as for the Neo Geo) |
| Accepted | MAME or FBNeo romset `.zip` files, chosen with **Automatic** detection or **Capcom CPS-1** |
| Scope | 131 of the 233 sets of the catalogue, derived from MAME's CPS-1 driver, and the 18 sets of the QSound boards ([below](#cps-15-qsound-boards)); since 1.15.0, also [Forgotten Worlds, Pang! 3 and the CPS Changer](#forgotten-worlds-pang-3-and-the-cps-changer) in the experimental tier. For a set outside the scope the converter names the reason (timekeeper RAM, bootleg or hack, incomplete dump, not working) |
| Firmware | None for the standard boards. The QSound boards (18 sets) and the CPS Changer cartridge `wofch` need your own QSound DSP ROM, `dl-1425.bin` or the `qsound.zip` that holds it ([below](#cps-15-qsound-boards)) |
| Multiplayer | Up to four players, in the advanced mode ([MULTIPLAYER.md](MULTIPLAYER.md#machines)) |
| Output | `Games/CPS-1` |
| Linux | The profile is marked `witnessed`; on 21 December 2026 eight sets (two of them QSound) gave the same final checks on Debian 13 in WSL as on Windows. Interactive play, sound and pads on Linux were not witnessed |

Sets are recognised by the CRC of their program ROMs, never by name, then every
file is checked against the catalogue's SHA-1, so renamed members and both
romset dialects work. A split clone (for example `sf2ua.zip`) needs its parent
ZIP (`sf2.zip`) in the same folder; nothing is written there. 12 of the 131 sets
have a graphics mapper that MAME marks as unverified (for example `pnickj`,
`pokonyan`): they convert, but never count as evidence for a qualification.

### What a conversion does

1. Assembles the board's memory regions from the ZIPs (in the build folder).
2. Translates the whole 68000 program ROM and the Z80 sound ROM (every byte
   position, both banks) into guarded native code.
3. Runs every route twice in the same executable: once with every instruction
   interpreted (the fresh reference), once with the native code. The per-frame
   CPU registers and clocks, work/graphics/sound RAM, image and sound must be
   identical.
4. Learns work-RAM, graphics-RAM and sound-RAM code that was still interpreted
   and repeats (up to three passes by default).
5. Compresses the executable and compares it again with the reference.
6. Saves a quick state, loads it in a fresh process, requires the same
   continuation, and checks that a damaged state is refused.

Scan levels: **quick** runs one credited play route; **standard** adds the
attract mode; **extended** and **thorough** add one or two 18,000-frame
pseudo-random routes. Routes insert a coin, press Start, then move and press
buttons; each route is reproducible from the romset identity.

The report (`datas/reports/…/conversion-report.json`) separates native code,
interpreter fallback (68000 and Z80 counted separately), the board model's
status and what was not measured: board fidelity against real hardware, full
playthroughs and physical latency are not claimed.

## Structure of the machine

| Block | What the board has | How Retro-Recomp handles it |
|---|---|---|
| Main CPU | MC68000 at 10 or 12 MHz ([CPU_68000.md](CPU_68000.md)); program ROM up to 4 MiB | **Native code**: the whole program ROM is swept (every even offset that decodes legally) into guarded native steps; each step is checked against its live code words. **Reference**: Musashi from the pinned Geolith copy, with every instruction interpreted. **Counted interpreter** for anything not covered |
| Work RAM | 64 KiB at `0xFF0000` | Code the game copies or builds there is observed in one pass and becomes guarded native code in the next |
| Graphics RAM | `0x900000` to `0x92FFFF` (CPS-A/B registers, tile layers, sprites, palette) | Since 1.6.4, code run from it is guarded like work-RAM code (see [Known limits](#known-limits) and [UPGRADES_HISTORY_OLDER.md](UPGRADES_HISTORY_OLDER.md#cps-1-code-run-from-graphics-ram-is-guarded-natively-164-lot-h)) |
| Sound CPU | Z80 at 3.579545 MHz ([CPU_Z80.md](CPU_Z80.md)); ROM `0x0000`-`0x7FFF` plus a switched 16 KiB window at `0x8000`-`0xBFFF` (two banks), RAM `0xD000`-`0xD7FF` | **Native code** at every byte position of the sound ROM, banks included; guarded Z80 RAM variants. **Reference**: the Z80 core of the pinned Geolith copy; the opcode an IM 0 interrupt supplies runs there and, since 1.6.5, is counted as interpreted. Two sound latches written by the 68000 are time-stamped and replayed when the Z80 reaches them |
| Video | CPS-A and CPS-B: three scroll layers (8x8, 16x16 and 32x32 tiles), sprites, star fields on some boards, row scroll, palette; 30 CPS-B board configurations and 58 graphics mappers in the catalogue; 8 MHz pixel clock, 512x262 total, 384x224 visible, about 59.637 Hz | Reference board model in C adapted from MAME's driver ([cps1_machine.c](../native/cps1_machine.c)). The frame is rendered whole at the start of VBLANK and coloured when it ends, as MAME presents it. Graphics ROM bank mapping, priorities and sprite order follow MAME |
| FM sound | YM2151 at 3.579545 MHz, output 55,930 Hz | ymfm (BSD-3-Clause) behind `native/cps1_opm.cpp`; the chip's IRQ goes to the Z80 |
| PCM sound | OKI MSM6295 at 1 MHz, sample rate 7,576 Hz or 6,061 Hz by pin 7 (the Z80 switches it) | Model adapted from MAME's OKI code (`native/cps1_oki.c`), interpolated linearly at the YM2151 rate; the host mixes mono and resamples to 48 kHz |
| Inputs | Joystick, six buttons, Start and coin per player; up to four players; DIP switches (`DSWA` to `DSWC`) | Host kit adapter; the DIP page uses MAME's names and settings |
| Memory | No non-volatile memory on the standard boards | No ordinary saves; quick states only |

Interrupts follow MAME: the 68000 takes its level-2 interrupt at VBLANK and the
interrupt acknowledge waits for the E clock. Prefetch is not modelled and
mid-frame register writes and 68000 bus waits are not either (see
[Known limits](#known-limits)).

## Engine and upstream

Pinned repositories (the table, the update rules and the review record are in
[UPSTREAMS.md](UPSTREAMS.md)):

| Part | Upstream | Licence |
|---|---|---|
| Board data, ROM layouts, DIP names, OKI model | [mamedev/mame](https://github.com/mamedev/mame) at `61a2229`: no code is built from a checkout; the ROM-free catalogue (`assets/cps1-catalogue.json`) and the OKI model are adapted from the driver | BSD-3-Clause |
| YM2151 | [aaronsgiles/ymfm](https://github.com/aaronsgiles/ymfm) at `81aec25` | BSD-3-Clause |
| Reference 68000 and Z80 | [libretro/geolith-libretro](https://github.com/libretro/geolith-libretro) at `2dc88e3` (Musashi, Z80 core) | BSD-3-Clause |
| 68000 translation | [mstan/segagenesisrecomp](https://github.com/mstan/segagenesisrecomp) at `00c60bc` and its submodule [mstan/m68k-recomp-core](https://github.com/mstan/m68k-recomp-core) at `921f67b` (instruction bodies and decoder, through `retrorecomp/m68000.py` and the Mega Drive and Neo Geo generators; never copied into the repository, our fixes are written from the MC68000 manual) | PolyForm Noncommercial 1.0.0 |
| Z80 translation | the Z80 core of the pinned Geolith copy (see `licenses/superzazu-z80.md`) | see the licence file |

The 68000 helpers and the Neo Geo and Mega Drive code generators are shared
with other machines: an edit there moves the CPS-1 game stamp as well as the
owner's. The CPS-1 files are all game files in
[stamp_inputs.py](../retrorecomp/stamp_inputs.py); editing one moves the CPS-1
game stamp and possibly the quick-state key.

### Paths shared between players

CPS-1, the QSound boards included since 5 November 2026, takes part in the shared base of paths in its experimental tier (schema 3 only), because its
engine will still change. The 68000 program and the Z80 sound ROM are
translated whole, so a CPS-1 path is an instruction the game ran from RAM
(work RAM or sound RAM). After a conversion that passed every check, those the
fresh interpreted reference runs executed are turned into **numbers about your
own ROM**: where their bytes sit in your assembled program or sound image. No
ROM byte, RAM word or code is stored or sent. What cannot be tied to your ROM
(code the game builds or unpacks, code run from graphics RAM) stays private and
is counted in the conversion report (`knowledge`).

- A player with the same complete romset rebuilds the instructions from their
  own ROMs; every conversion still compares each route with its fresh
  reference, and a conversion that fails with shared paths starts again without
  them.
- A path counts as qualified only for the engine revision that validated it
  (`knowledge.cores`): a new revision of the CPS-1 recompiler makes them wait
  again until a conversion of the new engine reaches them. The record has its
  own format number (1), and an unknown one is ignored alone. The engine
  revision includes `cps1_knowledge.GENERATOR_REVISION` (7 in the 1.6.4 tree, 8 since the IM 0 count of 1.6.5).
- CPS-1 paths travel in version 3 exchange files and in line 3 of the shared
  base only. The shared paths are stored apart
  (`datas/knowledge/qualified-v3.json.gz` and `imported-v3.json.gz`); the other
  machines' banks are untouched.
- The experimental tier of the base does not change the machine's status (supported since 1.6.6), and
  sharing claims nothing about hardware fidelity or play.
- Feedback kind 14 (a program-ROM instruction left interpreted) is recorded and
  read by nobody: the ROM is swept whole. It is diagnostic only and never
  shared. Kinds 15 and 16 (work-RAM and sound-RAM code met while playing) are
  the player's private build hints and are not persisted.
- The sharing can be withdrawn in one line (`path_profiles.EXPERIMENTAL_SHARED`).
  Details:
  [COMPILATION_LIBRARY.md](COMPILATION_LIBRARY.md#cps-1-joins-the-base-step-5-of-the-standardisation-27-october-2026-part-of-160).
  A path is qualified when a conversion that received it from another player
  reached and checked it; it holds for the engine revision that did.

## In the project

| Part | Files |
|---|---|
| Converter | `retrorecomp/cps1.py` (identification, ZIP reading), `cps1_catalogue.py`, `cps1_board.py` (memory regions and board description), `cps1_codegen.py` (68000 and Z80 translation), `cps1_build.py` (project, state key), `cps1_conversion.py` (routes, passes, checks, report), `cps1_knowledge.py` (shared paths) |
| Profile | `retrorecomp/systems/cps1.py` (quick-state family `rr16`, shared paths withdrawable) |
| Native | `native/cps1_machine.c/.h` (board model), `cps1_native.c/.h` and `cps1_z80_native.h` (guarded native steps), `cps1_oki.c/.h`, `cps1_opm.cpp/.h` (ymfm wrapper), `cps1_host.c/.h`, `cps1_main.c`, `cps1_m68kconf.h`, `cps1_probe.c` (headless reference runner) |
| Host kit | `native/hostkit/adapters/rrhk_cps1.c` (actions, DIP page, players 3 and 4); the shared shell is described in [HOST_KIT.md](HOST_KIT.md) |
| Data | `assets/cps1-catalogue.json` (built by `tools/build_cps1_catalogue.py`); licences in `licenses/cps1-machine.md` and `licenses/cps1-ymfm.md` |
| Tools | `tools/cps1_release_check.py` (release check at the Standard level, wraps `tools/release_check.py`); `tools/cps1_z80_vector_selftest.py` with `native/cps1_z80_vector_checks.c` (independent Z80 vectors), `tools/cps1_mame_compare.py` (picture comparison with a local MAME 0.289, pads replaced at the 68000's input reads); `tools/cps1_vector_selftest.py` with `native/cps1_vector_checks.c` (independent 68000 vectors through the CPS-1 generator, a developer harness that builds no game) |
| Tests | `tests/test_cps1.py`, `test_cps1_board.py`, `test_cps1_codegen.py`, `test_cps1_integration.py`, `test_cps1_knowledge.py`, `test_cps1_liveness.py`, `test_cps1_vectors.py`, `test_cps1_z80_vectors.py`, `test_cps1_mame_compare.py`, `cps1_generator_pins.json` (pins of the generator sources) |

## Controls and options

The game uses the shared 16-bit menus (F1 help, F2 controls, F3 filter, F4
display, F6 autofire, F7 language, F8/F9 quick state, F12 gameplay feedback).
Keys and pads are in [CONTROLS.md](CONTROLS.md#capcom-cps-1): arrows, S/D/F and
E/R/T for the six buttons, Enter for Start, Shift (or Back) for a coin. The
third and fourth controllers play three- and four-player boards (Captain
Commando, The King of Dragons, Knights of the Round, Mercs), as do the keys of
[players 3 and 4](CONTROLS.md#players-3-and-4). Since 1.7.6 player 1's buttons sit on keys at the same place on QWERTY, AZERTY and QWERTZ; a saved key still on the former default (W X C, A S D) moves to the new one by itself, and a key you chose in F2 is kept.

- **Display**: the 384x224 picture is shown at 4:3; vertical games (1941,
  Varth, Mercs…) are rotated and shown at 3:4.
- **DIP switches**: the F2 DIP page sets the board's switches with MAME's names
  and settings; conditional switches appear when their condition holds. The
  choice is kept per game (section `CPS1.Dips.<set>` of the export's settings
  file, keys `DSWA`, `DSWB`, `DSWC`) and most boards read it at power-on
  (Shift+F1 restarts). Conversions always validate the default switches and
  drive players 1 and 2 only. On the CPS-1.5 sets the page also has the
  [service switch of the test menu](#the-games-settings-the-test-menu).
- **Help page**: the window title says **Native code** or **Interpreter
  fallback**; F1 also shows the sound CPU's state.
- **Feedback**: with F12 enabled, interpreted instructions met while playing
  are recorded beside the game and used at the next conversion as private build
  hints ([RUNTIME_FEEDBACK.md](RUNTIME_FEEDBACK.md)).

## States and saves

F8/F9 quick states use the common 16-bit family format; the CPS-1 state has the
magic `CPS1S002` since 1.6.4, with every structure written field by field.
States of 1.6.3 (`CPS1S001`) are refused cleanly. A state loads only into the
same romset and the same board and runtime sources (its key hashes them). The
board keeps no non-volatile memory, so there are no ordinary saves besides
F8/F9. Every conversion saves a state, loads it in a fresh process, requires the
same continuation and checks that a truncated state is rejected. Compatibility
across releases: [GAME_STATES.md](GAME_STATES.md) and
[UPGRADES_HISTORY_OLDER.md](UPGRADES_HISTORY_OLDER.md#exports-of-163-in-164).

## Qualification

The gates are in [QUALIFICATION.md](QUALIFICATION.md). In its matrix, CPS-1 meets G1 to G6, G8 to G10, G12 and G15, is partial on G11,
G13, G14 and G16, and G7 does not apply (non-volatile memory is absent from the standard
boards). Every
conversion runs the fresh-reference comparison (G4), the packed replay (G5) and
the fresh-process state check (G6) itself.

The five measures stay separate. A CPS-1 conversion measures **native code**
(counted per CPU) and **CPU fidelity against its own interpreted reference**,
route by route. **Hardware fidelity** against real boards, **gameplay
validation** (complete playthroughs) and **physical latency** are not measured
and not claimed.

### Qualified sets (29 October 2026, Windows)

All 26 sets of the table passed the standard scan level on 29 October 2026 on the
1.6.5 tree (local `main` at `cd5b69d` with the CPS-1 branches merged; generator
revision 8), one conversion at a time, with an empty library and no shared base.
They were first qualified on 24 October 2026 on the 1.6.3 engine; the 24 October
figures are in [CPS1_LOG.md](CPS1_LOG.md). Standard scan level: attract and
credited play routes of 3,600 frames each, every set against the fresh
interpreted reference on each route, the compressed executable comparison and
the fresh-process F8/F9 check, with the default DIP switches; validation routes
drive players 1 and 2. The per-set native counts are in
[CPS1_LOG.md](CPS1_LOG.md#29-october-2026-165-tree-the-whole-panel-routes-captures-and-long-routes).

| Game | Set | 68000 fallback | Z80 fallback | Notes |
| --- | --- | --- | --- | --- |
| 1941: Counter Attack | `1941` | 0 | 0 | vertical |
| Adventure Quiz Capcom World 2 | `cworld2j` | 0 | 0 |  |
| Captain Commando | `captcomm` | 0 | 0 | 4 players |
| Carrier Air Wing | `cawing` | 0 | 0 |  |
| Dynasty Wars | `dynwar` | 0 | 0 |  |
| Final Fight | `ffight` | 0 | 0 |  |
| Ghouls'n Ghosts | `ghouls` | 0 | 0 |  |
| Knights of the Round | `knights` | 0 | 0 | 3 players |
| Magic Sword: Heroic Fantasy | `msword` | 0 | 0 |  |
| Mega Man: The Power Battle | `megaman` | 0 | 0 |  |
| Mega Twins | `mtwins` | 0 | 0 |  |
| Mercs | `mercs` | 0 | 0 | vertical, 3 players |
| Nemo | `nemo` | 0 | 0 |  |
| Pnickies | `pnickj` | 0 | 0 | graphics mapper unverified by MAME |
| Pokonyan! Balloon | `pokonyan` | 0 | 0 | graphics mapper unverified by MAME |
| Quiz & Dragons: Capcom Quiz Game | `qad` | 0 | 0 |  |
| Quiz Tonosama no Yabou 2: Zenkoku-ban | `qtono2j` | 0 | 0 |  |
| Street Fighter II': Champion Edition | `sf2ce` | 0 | 0 | code run from graphics RAM: see below |
| Street Fighter II': Hyper Fighting | `sf2hf` | 0 | 0 |  |
| Street Fighter II: The World Warrior | `sf2` | 0 | 0 |  |
| Strider | `strider` | 0 | 0 |  |
| The King of Dragons | `kod` | 0 | 0 | 3 players |
| Three Wonders | `3wonders` | 0 | 0 |  |
| U.N. Squadron | `unsquad` | 0 | 0 |  |
| Varth: Operation Thunderstorm | `varth` | 0 | 0 | vertical |
| Willow | `willow` | 0 | 0 |  |

`sf2ce` runs a short routine from graphics RAM (a loop that fills and compares
the graphics memory, copied there by the game). On the 24 October engine the
play route left 75,546 interpreted 68000 instructions (0.06 percent); since
1.6.4 the native code guards instructions run from graphics RAM, and the
29 October conversion reports **zero interpreted instructions** on both routes
(33 graphics-RAM instructions observed, kept as private build hints and never
shared). The 26 sets converted with no 68000 or Z80 instruction interpreted on
the routes run (the build counts the Z80 interrupt mode 0 path since 1.6.5, but
no route met it); `wof` (QSound) was refused with the named reason ("not
supported yet: qsound"). These are agreement of the native code with the board
model's own interpreted reference: they are not CPU, hardware or gameplay
validation, and "zero" means that the routes run met no interpreted
instruction, not that none exists.

### Independent evidence and liveness (29 October 2026)

Two gates of the "supported" checklist got evidence on the 1.6.5 tree. Both are CPU or activity evidence, not hardware
fidelity, gameplay or latency.

**Independent CPU evidence (G10), 68000.** The SingleStepTests vector fixtures of the repository (834 shift, 2,089 prefetch
and 864 exception vectors, MIT, generated with MAME) are replayed through the CPS-1 generator path by
`tools/cps1_vector_selftest.py`: the translated steps agree with every one of them on registers, SR, PC, written bytes and
clocks, and since 3 November 2026 the Musashi reference agrees with them too (the converter corrects the pinned copy,
`retrorecomp/musashi_fixes.py`). The numbers, the two authored trace vectors that neither path delivers and the limits are in
[CPU_68000.md](CPU_68000.md#tests-and-vectors). The 2,895 vectors of `m68k-groups` were replayed too on 3 November 2026 (`python -B tools/cps1_vector_selftest.py m68k-groups`): all clocks equal the vectors'; the CPS-1 now applies the Mega Drive's state rules for `LINK A7`, `UNLK A7` and `NEGX` and Musashi pushes `A7` as it was for `LINK A7`, so the state agrees for 2,873 vectors natively and 2,889 on Musashi, and only the decimal instructions on operands that are not digits differ (`tests/fixtures/m68k-groups/deviations-musashi-machines.json`); the gate's status is unchanged. **Independent CPU evidence (G10), Z80.** The 51,328 vectors of the pinned SingleStepTests/z80 sample (the one the Master System and
Game Gear use) are replayed by `tools/cps1_z80_vector_selftest.py` through the CPS-1 Z80 bodies and the patched Geolith core. The native
and the interpreted path agree on every vector. The pinned core disagreed with the oracle on 899 vectors (flags, WZ, the port address of the
block output instructions, a few undocumented opcodes): since 1.6.6 the converter carries its own corrections of its copy of the core
([UPSTREAMS.md](UPSTREAMS.md#fixes-carried-as-our-own-patches-in-166)), and **51,260 vectors (99.87 percent) agree on the state and all on the
clock**. What remains is the X and Y flags of `SCF` and `CCF`, which need the Q latch of the chip ([CPU_Z80.md](CPU_Z80.md#tests-and-vectors)).
The same core is the Neo Geo's sound core: its conversions were compared before and after (`nam1975`, `mslug3`), with unchanged picture and
sound hashes.

**Liveness (G8).** Since 1.6.5 each route of the conversion report carries `final_checks[].liveness`, read from the route's
per-frame trace: `distinct_pictures`, `picture_changes` and `last_picture_change_frame` (frames whose image hash differs from
the previous frame's), `audible_frames` and `last_audible_frame` (frames whose sound hash is not that of silence). The
conversion is refused when a route's picture never changes (it already required a non-uniform picture on every route and
sound on at least one). Measured on the 26 sets of the table (standard level, 3,600 frames per route; each cell is the pictures seen, or the audible
frames, then the last frame where the picture changed, or was audible):

| Set | Attract: pictures / last change | Attract: audible / last | Play: pictures / last change | Play: audible / last |
| --- | ---: | ---: | ---: | ---: |
| `1941` | 1,765 / 3,600 | 1,456 / 3,600 | 2,376 / 3,600 | 2,434 / 3,600 |
| `cworld2j` | 995 / 3,500 | 2,870 / 3,600 | 1,264 / 3,599 | 2,870 / 3,600 |
| `captcomm` | 2,265 / 3,600 | 2,192 / 3,600 | 1,578 / 3,600 | 2,660 / 3,600 |
| `cawing` | 2,230 / 3,600 | 1,332 / 3,600 | 2,143 / 3,600 | 2,819 / 3,600 |
| `dynwar` | 666 / 3,599 | 0 / 0 | 1,687 / 3,588 | 2,669 / 3,600 |
| `ffight` | 963 / 3,599 | 1,997 / 3,600 | 1,169 / 3,600 | 2,688 / 3,600 |
| `ghouls` | 1,302 / 3,599 | 0 / 0 | 1,195 / 3,600 | 1,795 / 3,600 |
| `knights` | 2,003 / 3,600 | 1,262 / 3,600 | 1,722 / 3,600 | 2,795 / 3,600 |
| `msword` | 2,582 / 3,599 | 1,373 / 3,405 | 2,522 / 3,600 | 2,430 / 3,600 |
| `megaman` | 1,978 / 3,600 | 2,104 / 3,600 | 2,604 / 3,600 | 2,873 / 3,600 |
| `mtwins` | 1,639 / 3,600 | 0 / 0 | 2,388 / 3,600 | 2,715 / 3,600 |
| `mercs` | 1,470 / 3,600 | 706 / 3,600 | 2,118 / 3,584 | 2,482 / 3,600 |
| `nemo` | 2,406 / 3,600 | 2,056 / 3,600 | 2,760 / 3,600 | 2,243 / 3,600 |
| `pnickj` | 598 / 3,594 | 533 / 3,399 | 826 / 3,593 | 2,202 / 3,600 |
| `pokonyan` | 1,308 / 3,600 | 2,661 / 3,600 | 2,196 / 3,600 | 2,595 / 3,600 |
| `qad` | 925 / 3,600 | 2,737 / 3,600 | 994 / 3,600 | 2,817 / 3,600 |
| `qtono2j` | 1,709 / 3,597 | 2,967 / 3,600 | 775 / 3,599 | 2,939 / 3,600 |
| `sf2ce` | 1,515 / 3,600 | 2,702 / 3,600 | 1,534 / 3,600 | 2,614 / 3,600 |
| `sf2hf` | 1,540 / 3,600 | 2,661 / 3,600 | 2,290 / 3,600 | 2,600 / 3,600 |
| `sf2` | 1,382 / 3,600 | 2,684 / 3,600 | 1,400 / 3,598 | 2,649 / 3,600 |
| `strider` | 1,492 / 3,599 | 1,612 / 2,992 | 2,864 / 3,585 | 2,964 / 3,600 |
| `kod` | 1,967 / 3,573 | 3,033 / 3,600 | 1,311 / 3,595 | 2,937 / 3,600 |
| `3wonders` | 1,297 / 3,599 | 2,132 / 3,600 | 2,448 / 3,600 | 2,510 / 3,600 |
| `unsquad` | 302 / 3,593 | 0 / 0 | 1,569 / 3,600 | 2,780 / 3,600 |
| `varth` | 2,764 / 3,600 | 1,908 / 3,600 | 2,719 / 3,600 | 2,846 / 3,600 |
| `willow` | 857 / 3,597 | 53 / 3,255 | 1,301 / 3,596 | 2,602 / 3,600 |

On every route of the 26 sets the picture is still changing within the last 100 frames (the longest gap is the attract route of
`cworld2j`, last change at frame 3,500) and the credited play route is audible up to its last frame. Some attract routes are
silent, nearly silent or stop sounding early: `dynwar`, `ghouls`, `mtwins` and `unsquad` have no audible frame
in their attract mode, `willow` has 53, and `strider`, `msword` and `pnickj` stop sounding before the end (last audible frames
2,992, 3,405 and 3,399); a game's attract mode may be silent, and every one of these sets is audible on its play route. This
shows that pictures and sound move on the routes run; it does not say what they show.

**Route depth (G9).** The credited play route of each of the 26 sets was replayed headless on the delivered executable (the
same script, checked against the report's script hash) and six captures, one every 600 frames, were put on a contact sheet. The specialist agent
inspected the 26 sheets: every set leaves the warning, title or selection screens and reaches play (a fight, a stage, a quiz
round, a puzzle field or an adventure map) within the 3,600 frames, with its status bar or score in view; a few routes end on a
continue screen (`dynwar`, `mercs`, `nemo`, `3wonders`, `msword`). The inspector is the specialist agent, not the owner, and
the sheets (commercial game pictures) stay outside the repository. The extended level (one 18,000-frame pseudo-random route
more) was run on `sf2ce`, `ffight` and `1941`: 0 interpreted instructions, every check passed, the picture changes up to the
last frame, and the captures show `sf2ce` playing a fight, reaching Game Over, the title and a new credit, `ffight` deep in its
first stage and `1941` looping through play and its title.

**Where each gate stands for CPS-1** (the matrix itself is in [QUALIFICATION.md](QUALIFICATION.md)):

| Gate | Evidence for CPS-1 | State |
| --- | --- | --- |
| G1 status | profile, README, COMPATIBILITY, INDEX and interface all say supported (`tools/status_lint.py`: 0 contradictions) | met |
| G2 report | the common report (v2) with separate 68000 and Z80 counters, [CPS1_LOG.md](CPS1_LOG.md#29-october-2026-165-tree-selective-requalification) | met |
| G3 native coverage | zero interpreted 68000 and Z80 instructions on both routes of the 26 sets (29 Oct), counted per CPU in each report | met |
| G4, G5, G6 | `final_checks[].reference_match`, `packed.replay.match`, `game_states.validation` in every conversion | met |
| G7 saves | no non-volatile memory on the standard boards | not applicable |
| G8 liveness | the table above (26 sets) | met |
| G9 route depth | the credited play route reaches play on 26 of 26 sets (captures inspected by the specialist); the 18,000-frame route ran on 3 sets | met for the routes run; the owner has not inspected the captures |
| G10 independent CPU evidence | 68000: 3,787 of 3,787 vectors; Z80: 51,328 vectors, 99.87 percent of the state and all clocks after the 1.6.6 corrections, the `SCF`/`CCF` flags named | met, with that named exception |
| G11 independent hardware evidence | MAME 0.289, picture and sound, repeated on the 1.6.5 tree (30 October and 1 November): 23 sets identical on every compared frame of both routes, one slips; sound within 0.42 dB (median level) and 0.99 (averaged spectra) on 24 sets | partial |
| G12 panel | the 26 sets of the perimeter that the test collection holds, all converted and validated (the owner chose criterion 1, "every set of the perimeter you own", on 1 November 2026); what the panel does not cover is listed under [Panel coverage](#panel-coverage) | met on that criterion |
| G13 cross-OS witness | 21 December 2026, one tree, 3,600 frames, empty libraries: `1941`, `ffight`, `sf2ce`, `strider`, `ghouls`, `wof`, `slammast`, `forgottn`, the 16 routes' final checks equal on Windows and on Debian 13 in WSL; headless | met |
| G14 owner acceptance | exit from the experimental status accepted by the owner on 1 November 2026 on the evidence of 1.6.6; the play trial list is still to do on the 1.6.6 executable ([QUALIFICATION.md](QUALIFICATION.md#owner-acceptance)) | partial |
| G15 honesty | the five measures separate everywhere; "zero" means the routes run | met |
| G16 shared knowledge | numeric paths only, rechecked by every conversion, a conversion that fails with shared paths starts again without them; on 21 December 2026 a second empty library imported the 8 paths of `slammast` (628 bytes) and converted it in one pass instead of two, with equal final checks; experimental tier of the base, sharing withdrawable in one line | met |

### Reference games and risk cases

- **Release check**: `1941` (0 interpreted opcodes on 68000 and Z80).
- **Risk cases** of the qualification campaign: Street Fighter II' Champion
  Edition (`sf2ce`, code run from graphics RAM), Final Fight (`ffight`, the same
  route hashes on Windows and Debian 13), Captain Commando (`captcomm`, four
  players), Strider (`strider`, compared with MAME) and Warriors of Fate
  (`wof`, a QSound set of the experimental tier: converts since 1.6.7 with the player's QSound DSP ROM, see the CPS-1.5 section).

### Comparison with MAME

A development check, not part of each conversion; it measures agreement with MAME 0.289, not with the original boards.
`tools/cps1_mame_compare.py` replays a set's credited play (or attract) route on the delivered game and in a local MAME 0.289, which
saves the raw screen every ten frames; MAME's reads of the input ports are replaced by the values of the route, frame by frame, so
both sides read each value in the same frame.

**Repeated on the 1.6.5 tree (30 October 2026)**, on the 26 sets, 3,600 frames per route, one frame in ten compared pixel for
pixel (details in [CPS1_LOG.md](CPS1_LOG.md#30-october-2026-165-tree-z80-vectors-mame-again-and-a-linux-witness)):

- 24 of the 26 sets can be compared (Adventure Quiz Capcom World 2 and Mercs need PAL dumps `q522b.1a` and `c628` that the
  romsets lack, as before). On the attract route all 24 match MAME on all 360 compared frames. On the credited play route 23
  match on all 360; Street Fighter II' Hyper Fighting (`sf2hf`) matches until frame 1,505 and then differs on isolated whole
  pictures (the same picture appears one frame earlier or later), the interrupt-sampling limit below.
- The King of Dragons and Mega Twins, which slipped in the earlier run, now match on every frame: the earlier run applied the
  pad change at a different point of the frame than the game does. Sound was not compared again.

**Earlier results of 24 and 27 October 2026**, measured on earlier engines and not repeated:

- Attract modes of six sets (ffight, ghouls, sf2, captcomm, strider, megaman)
  match pixel for pixel on every compared frame (one in 30 over 9,000 frames).
- Credited play, 3,600 frames, one frame in ten compared: **21 of 24 sets** match
  on all compared frames; The King of Dragons, Mega Twins and Street Fighter II'
  Hyper Fighting slip by one frame (the interrupt-sampling limit below);
  Adventure Quiz Capcom World 2 and Mercs could not be compared (PAL dumps
  missing).
- Sound (three sets): levels within 0.12 dB (median) and averaged spectra within
  0.998 to 0.99998 (cosine similarity); differences of up to about 18 dB in
  single windows between 5 and 10 kHz, from the OKI interpolation. Physical
  audio and latency are not measured.

**Sound repeated on the 1.6.5 tree (1 November 2026)** with `tools/cps1_mame_compare.py --sound`: MAME's WAV at the YM2151 rate against the
game's own samples, same credited play route, one-second windows with sound on both sides (windows silent on one side are counted, not
compared). On the 24 comparable sets the median difference of level is at most 0.42 dB (0.41 for `sf2hf`, the set that slips by a frame, 0.37 for `pokonyan`; the others 0.006 to 0.14 dB), no
single window differs by more than 1 dB except Street Fighter II' Hyper Fighting (5.4 dB, the set that slips by a frame), the averaged
magnitude spectra agree to a cosine of 0.991 or more (0.986 for `sf2hf`), and every third-octave band of the averaged spectrum agrees within
1.1 dB below 4 kHz and 2 dB from 5 kHz to 16 kHz (1.4 and 1.6 dB for `sf2hf`). The waveform correlation is lower (0.22 to 0.86): the OKI is
interpolated linearly here and filtered differently by MAME, so waveforms are not claimed equal. Per set: [CPS1_LOG.md](CPS1_LOG.md#1-november-2026-166-tree-z80-corrections-sound-against-mame-and-a-third-linux-witness).

## Panel coverage

The panel is every set of the perimeter (129 sets) that the test collection holds: 26. It covers 18 of the 20 board configurations
(CPS-B) and 25 of the 45 graphics mappers of the catalogue. What it does **not** cover, noted here and not added to the panel:

- two boards: `CPS_B_17` (the clones of Street Fighter II such as `sf2ua`) and `CPS_B_21_BT5` (`varthj`);
- 20 mappers that appear only in sets the collection lacks, mostly clones. Their code is the same table in the catalogue as the code of the
  mappers that were seen, but "same code" is not "same result": no claim is made for them beyond the shared board model.

A player who owns one of those sets gets the same checks as any other conversion (fresh reference, 0-interpreted accounting, states); the
sets are simply not part of the qualification evidence.

## Street Fighter II World 910228

`sf2ee` and `sf2ue` (World and USA, 28 February 1991) have a B-board whose PAL maps the CPS-B registers at `0x8001C0` instead of
`0x800140` (MAME's `init_sf2ee`); nothing else differs, so the board description carries that one address (`cps_b_base`). They convert
since 1.15.7. Checked on 21 December 2026: both pixel-identical to MAME 0.289 on the attract and credited play routes (180 captured
frames a route). Sound and interactive play are not checked.

## Forgotten Worlds, Pang! 3 and the CPS Changer

Three players' reports of 13 December 2026 asked for sets the catalogue excluded. They are **experimental** (catalogue column `tier`):
their reports say `experimental`, they are no qualification evidence, and nobody has played them yet.

- **Forgotten Worlds / Lost Worlds** (`forgottn`, 10 sets): the board's two rotary dials are a uPD4701 (12-bit counts at
  0x800052-0x80005D, reset at 0x800040/48). Mouse (player 1), or buttons 2 and 3 on any pad or key (20 counts a frame, MAME's key speed).
- **Pang! 3** (`pang3`, `pang3r1`, `pang3j`): the program from 0x80000 is descrambled as MAME's `init_pang3` does, and the 93C46
  EEPROM at 0x80017A is saved with the game like the QSound boards'. The `pang3b` sets are bootlegs and stay out.
- **CPS Changer** (`sfzch`, `sfach`, `sfzbch`, `wofch`): the same board as the cabinet; the pads' Select is the Coin button.

Checked on 13 December 2026 (`tools/cps1_mame_compare.py`, pixel comparison with MAME 0.289): `sfzch`, `forgottn`, `pang3` and `wofch`
(with the player's QSound ROM), attract route and credited play route identical (60 to 120 captured frames each); Forgotten Worlds also
with the dials turned in play (350 frames, with a control run without the turns that differs). Sound and interactive play are not
checked; `sfach` and `sfzbch` have no dump on the test collection.

## CPS-1.5 (QSound boards)

These boards joined on the 1.6.7 tree as an experimental tier and **left that tier on 5 November 2026, on the owner's decision**
(below). The 18 sets of the catalogue that used the QSound boards (Warriors of Fate, Cadillacs and Dinosaurs, The Punisher, Saturday Night
Slam Masters, Muscle Bomber and their clones) are no longer refused with the reason `qsound`. Between 1.6.7 and that date they carried the
catalogue column `tier = experimental`, which gave their reports `status: experimental` and `board_tier: experimental` and kept them out of the
evidence of the CPS-1 and of the shared base; the column stays in the catalogue for a later board family, and every row reads `supported`
now: a report says `completed` when no 68000 or Z80 instruction was interpreted on the final routes, `board_tier: supported`, and the
sets count as evidence (`cps1_catalogue.qualification_candidate`). The CPS Changer cartridge `wofch` was refused then; it joined the experimental tier on 13 December 2026 ([below](#forgotten-worlds-pang-3-and-the-cps-changer)).

**Owner's decision (G14, 5 November 2026).** After playing The Punisher, Cadillacs and Dinosaurs and Warriors of Fate, converted with the
1.6.8 tree (`cc46a1b`, generator revision 12) in a player's conditions and delivered in `Export`, Arthur wrote « Tu peux aussi sortir le CPS 1.5 de l'expérimental. Je valide le comportement des jeux dessus (ça marche très bien). » His words about the games, the day before: « Les deux marchent parfaitement » (that line also covers the Sharp X68000). It is
the owner's validation of how the games behave; no tool measures feel or latency, and it says nothing about the board's hardware fidelity.

What the board is, from MAME's `cps1.cpp` (BSD-3-Clause, see [UPSTREAMS.md](UPSTREAMS.md)): the 68000 at 12 MHz with its own memory map
(a window of the sound ROM at `f00000` for Slam Masters' protection, RAM shared with the Z80 at `f18000` and `f1e000`, players 3 and 4
at `f1c000`, a serial EEPROM at `f1c006`); a Z80 at 8 MHz with a 250 Hz interrupt and its own map; a QSound chip in place of the YM2151
and the OKI; and a Z80 program encrypted by the Kabuki.

| Step | State | Evidence |
|---|---|---|
| Kabuki decryption (`retrorecomp/cps1_kabuki.py`; four key numbers per game family in the catalogue) | done | `tools/cps1_kabuki_check.py`: the opcode and data images equal MAME 0.289's `opcodes` and `program` spaces byte for byte on `wof`, `dino`, `punisher`, `slammast`, `mbombrd`, `wofch`; `tools/cps1_kabuki_selftest.py`: the patched core and the generator on two different images |
| The board without its sound (`machine qsound` in `board.txt`): maps, shared RAM, banks, interrupt, 93C46 EEPROM with its write times, saved between runs in `datas/saves` (windowed play only) | done; the sound is silent | the five sets of the test collection (one per family; 18 sets exist) against MAME 0.289, `tools/cps1_mame_compare.py` routes `attract` and `play`, 3,600 frames, a picture every 10th: 3,599 of 3,600 identical; `wof` identical on every one of its first 300 frames. `dino` differs on two isolated frames (1,279 and 1,640, 4,400 to 4,700 pixels in the upper right, the frames around them identical), cause not isolated |
| QSound sound: a high-level model of the DSP16 (`native/cps1_qsound.c`, from MAME's `qsoundhle.cpp`), stereo at 24,038 Hz, reading the player's own `dl-1425.bin` (Options, or `--qsound-rom`; `dl-1425.bin` or the `qsound.zip` that holds it, recognised by its CRC `d6cf5ef5`; a conversion without it is refused with that reason) | done | against MAME 0.289, `play` route of the five sets, 60 one-second windows, each channel: level difference 0.005 to 0.011 dB (median) and at most 0.85 dB, averaged spectrum cosine 0.997 to 0.9997, one-third-octave bands within 0.15 dB, waveform correlation 0.96 to 0.99 (median over the windows, each aligned within 40 samples; below 1 because MAME resamples 24,038.46 Hz to the 24,038 Hz asked for and a register write lands on a sample one earlier or later); `wof` converts through the whole chain (`--scan-level quick`: 0 interpreted 68000 and Z80 instructions, reference agreement, quick state continued in a fresh process, 1,634 audible frames of 2,400) |

**Standard level (2 November 2026).** The five sets of the test collection (`wof`, `dino`, `punisher`, `slammast`, `mbombrd`) convert through the
whole chain at the Standard level (attract and credited play routes of 3,600 frames, one pass, an empty library), five of five, in 545 seconds of
conversion in all: 0 interpreted 68000 and Z80 instructions on both routes of each, the reference run (every instruction interpreted) equal
to the native run, the packed copy replayed against the reference, a quick state taken at frame 2,940 of the credited route and continued in a fresh process for
600 frames with the same result, a truncated state refused. Every report said `experimental` and `board_tier: experimental` then (they say `completed` and `supported` since 5 November 2026). `slammast` recorded 8
work-RAM code paths of its own library in its first pass (its checksum routine, copied into RAM); nothing was shared at the time. The five delivered executables, compared
again with MAME 0.289 on both routes (3,600 frames, a picture every 10th frame, the sound of each side), give the figures of the development
builds: pictures 3,599 of 3,600 (the `dino` frame 1,640 again), sound within 0.003 to 0.011 dB (median level, each channel). Started in the
player's way (SDL dummy drivers, 900 frames) each executable wrote its EEPROM file at the first run (224 bytes) and left it unchanged at the second.

### The game's settings: the test menu

These boards have no DIP switches for the game: coinage, difficulty, number of players, continue and the like are kept in the EEPROM and
changed in the game's own test menu, which the board's service switch opens (bit 6 of `IN0`, MAME's `PORT_SERVICE_NO_TOGGLE`). The F2 DIP
page of an exported game has a setting **Service switch (the game's test menu)**: set it to *On*, restart with Shift+F1, and the test menu
appears after the warning screens; move with player 1's joystick, choose with button 1, change a value with Left and Right, choose *Exit*,
then set the switch back to *Off* and restart. The switch is kept per game like the other switches; the game's settings are kept in the save
file.

Measured on 28 November 2026 on `wof` (a conversion, then the delivered executable headless): with the switch off the game shows its title;
with it on, the test menu; its *System configuration* page holds coin, continue, monitor flip, demo sound, sound, play mode, game
difficulty, number of players, extend and factory setting. The other families' menus were not opened, and keeping a changed setting from one
run to the next was not measured again (the EEPROM save itself is unchanged).

**What the comparison with MAME is.** MAME 0.289 plays these boards with the same high-level model by default (`qsound.h` makes `QSOUND`
an alias of `QSOUND_HLE`): the agreement above validates this port of the model against MAME's, not against the hardware, and not against
a run of the DSP16 program. A run of the DSP16 (MAME's `qsound.cpp` and `dsp16.cpp`) is possible later and would make it a third counted
processor; today the report says so: `audio_model.dsp16` is `{model: hle, executed: false}` (no number that could stand next to the
counters of the processors that run), with the hash of the internal ROM it read (the dump itself is never in a report, a library or a shared file).

**The measures, apart.** Native code: counted per processor, 68000 and Z80, like every CPS-1 set; the DSP16 is not a counted
processor. CPU fidelity: the reference run (every instruction interpreted) equals the native run on each route. Hardware fidelity: not
claimed; the pictures of five sets and the sound of the model agree with MAME. Gameplay: the routes of the conversion, not full games. Physical latency: not measured.

**Saves.** The 93C46 EEPROM (settings, scores) is kept in `datas/saves/CPS1-<sha256 of the romset>.rrsave` in interactive play: written when the game changes it,
loaded at start; a file that does not belong to the set or fails its checksum is set aside whole as `<file>.unusable-1` (since 1.15.7; it was left in its place), and the game starts with
a blank EEPROM and saves again. Validation runs never read or write it.

**The sound CPU's ROM.** The Z80 translation covers the fixed 32 KiB and the first two 16 KiB banks of the sound ROM, as on the CPS-1
boards; banks 2 to 5 hold the note data (MAME's comment on the bank register: "banked (contains music data)"). Code that ran from
them would have no native step: it would be interpreted and counted per instruction like any other.

**Sharing (since 5 November 2026).** The QSound sets take part in the shared base of paths as the other CPS-1 sets do: the experimental tier
of the base, schema 3, version 3 exchange files, withdrawable in one line, numbers about the player's own ROM and never bytes, rechecked by
every conversion against its fresh reference. Two things are specific to these boards. A 68000 path is a position in the stored program
(`maincpu`), identical for every player who owns the set. A sound-CPU path would be a position in the *data image* of the Z80 ROM, which the
converter recomputes from the player's own archive with the Kabuki keys of the catalogue (the exchange file records the size and SHA-256 of that image as the
identity of the romset, and a player whose image differs is ignored): another player rebuilds the same instruction from their own zip, and the encrypted
chip contents are never stored or sent. In practice the Z80 side shares nothing today: no QSound set measured so far runs sound-CPU code from
RAM (the path windows of the CPS-1 sound RAM, `0xd000-0xd7ff`, do not exist on these boards, whose RAM is at `0xc000` and `0xf000`), and
if one did the instruction would stay interpreted and counted. Only `slammast` among the five sets measured shares anything, 8 work-RAM
code paths of the 68000; `wof`, `dino`, `punisher` and `mbombrd` observe none at the Standard level. The proof of 5 November 2026 (tree of the
branch `spec/cps1-169`): `slammast`, the one set of the five that learns paths (8 work-RAM code paths of the 68000, all tied to its program ROM), with two empty libraries: conversion A (standard level, no imported path) took 2 passes and made a 660-byte version 3 exchange file; conversion B, in another empty library, imported that file and used its 8 paths from the first pass (`knowledge.use.imported` = 8) in 1 pass; the final CPU, RAM, picture and sound hashes of both routes are identical (`attract` ea610d589e4bfc26, `play` b970de6abef53e3a), 0 interpreted 68000 and Z80 instructions on both, the compressed copy and the states checked as usual. Reports of 1.6.8 or earlier that say `board_tier: experimental` are not collected; reconverting gives a report that is.

**What is still not claimed.** The QSound chip's DSP16 is not run: the sound is a high-level model after MAME's, which MAME itself plays by
default, so the agreement with MAME says nothing about the DSP16 program or the hardware; a run of the DSP16 (MAME's `qsound.cpp` and
`dsp16.cpp`) is possible later and would be a third counted processor. Of the 18 sets only five were converted, the five of the test collection;
on Linux, `wof` and `slammast` ran headless on 21 December 2026 and gave the same final checks as on Windows, and nobody has played a QSound game there; the service *coin* button is not
wired (the [service switch](#the-games-settings-the-test-menu) of the test menu is).

## Known limits

- **Supported, with open items**: the shared base keeps CPS-1 in its
  experimental tier, and only one set measured (`slammast`) learns paths. The QSound boards left their experimental tier on 5 November 2026 with the
  limits listed in their section (DSP16 modelled, 5 of 18 sets converted; `wof` and `slammast` run on Linux, headless, on 21 December 2026). The 26 sets of the table were requalified on the 1.6.5 tree (29 October
  2026) and measured again on the 1.6.6 tree where the CPUs changed.
- **Out of scope**: CPS-2 (a profile of its own), timekeeper boards, bootlegs and hacks, sets that
  are marked not working, and sets with a never-dumped part.
- **Graphics mapper**: 12 convertible sets have a mapper MAME marks as
  unverified (`pnickj`, `pokonyan`, `striderua`, `mercsj` and others); they
  never count as qualification evidence.
- **Interrupt sampling**: the 68000 samples its interrupt lines 4 cycles before
  the end of an instruction, as measured on MAME 0.289 traces. A game's main
  loop can still move by a frame against its input reads (`sf2hf` slips by one
  frame in the 30 October comparison with MAME).
- **Timing model**: the frame is rendered whole at the start of VBLANK;
  mid-frame register writes and 68000 bus waits are not modelled, and the
  native 68000 steps use Musashi's clock table with prefetch disabled, as the
  reference does.
- **Sound**: the OKI is interpolated linearly at the YM2151 rate; MAME resamples
  it with its own filter.
- **Trace and reference differences**: the Musashi reference is built without trace support (no post-instruction trace
  exception on either path), and differs from the MAME-made vectors on the flags of `DIVU`/`DIVS`/`CHK`; the translated
  steps follow the vectors there ([CPU_68000.md](CPU_68000.md#tests-and-vectors)). A game that reached such a case would
  show as a native/reference difference and be refused.
- **Players**: validation drives players 1 and 2 only, with the default DIP
  switches; the third and fourth players and other switches are not exercised by
  conversions.
- **Gameplay and hardware**: complete playthroughs, fidelity against original
  boards and physical latency are not measured. "Zero interpreted" always means
  that the measured routes met no interpreted instruction, not that none exists.
- **Linux**: eight sets give the same final checks on Debian 13 (WSL) as on Windows (21 December 2026), headless;
  interactive play, sound and pads on Linux were not witnessed.
- **Quick-state writer**: no test of its own beyond the magic pinned by
  `tests/test_legacy_compat.py`.

## History

Short list; the dated measurements are in [CPS1_LOG.md](CPS1_LOG.md).

- 23 to 24 October 2026: catalogue and identification, reference board model,
  native 68000 and Z80, sprite order corrected against MAME, tile rendering,
  players 3 and 4, DIP switches,, qualification of 26 sets.
- 27 October 2026: CPS-1 joins the shared base of paths (experimental);
  comparison of credited play and sound with MAME 0.289.
- 29 October 2026 (1.6.5): the Z80 interrupt mode 0 opcode is counted; eleven sets requalified; independent 68000 vectors
  replayed through the CPS-1 generator; route liveness fields in the report; the whole panel of 26 sets requalified, play-route captures
  inspected and the 18,000-frame route run on three sets.
- 1 November 2026 (1.6.6): CPS-1 leaves the experimental status on the owner's decision, taken on the evidence of the 1.6.6 tree and
  before his own play trial (done on 3 November); the profile is `supported`, the Linux gate is lifted, the interface no longer calls it experimental.
- 5 November 2026: the QSound boards (CPS-1.5) leave their experimental tier on the owner's decision and join the shared base of paths.
- 1 November 2026 (1.6.6 tree): the Z80 core corrected in the converter's copy (51,260 of 51,328 vectors, all clocks), the comparison with MAME
  extended to the sound, a third Linux witness (1941).
- 30 October 2026 (1.6.5): independent Z80 vectors replayed through the CPS-1 path, the comparison with MAME repeated on the 26
  sets with a tool kept in the repository, and a Linux witness (Street Fighter II' Champion Edition, identical route hashes).
- 1.6.4: code run from graphics RAM is guarded natively (`sf2ce` goes to zero
  interpreted instructions in the standard routes), quick state `CPS1S002`,
  artwork no longer searches a libretro catalogue that CPS-1 does not have.
