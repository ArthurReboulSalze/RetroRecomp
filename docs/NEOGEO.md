# Neo Geo

Supported profile (`ng`) for SNK Neo Geo cartridge games: the arcade **MVS** and,
when your BIOS archive allows it, the console **AES** mode. Neo Geo CD, linked
cabinets, special peripherals, gambling boards and unqualified bootlegs are
outside this scope. "Supported" is a scope statement made with written criteria
([QUALIFICATION.md](QUALIFICATION.md)); it is not a claim of hardware fidelity.

Contents: [At a glance](#at-a-glance) · [Structure of the machine](#structure-of-the-machine) ·
[Engine and upstream](#engine-and-upstream) · [In the project](#in-the-project) ·
[Controls and options](#controls-and-options) · [States and saves](#states-and-saves) ·
[Qualification](#qualification) · [Known limits](#known-limits) · [History](#history)

## At a glance

| | |
|---|---|
| Status | **Supported** since 1.0.2 for the cartridge scope above (`status = 'supported'` in `retrorecomp/systems/neogeo.py`). |
| What is converted | The cartridge program (68000) and the sound program (Z80) become native C; the BIOS code is translated too. Code that was not translated runs in a counted interpreter fallback. |
| Accepted files | A `.neo` container, or a MAME/FBNeo-style ZIP set. A ZIP is identified by the CRC of its program ROMs against a ROM-free catalogue of 282 cartridge layouts; renamed members and merged archives work, a split clone needs its parent ZIP in the same folder (nothing is written there). The catalogue describes layouts, not game bytes, and is not a list of approved titles. |
| Where games are written | `Games/Neo Geo` in the export folder. |
| Firmware needed | **None since 1.15.7: [NeoFree BIOS](#neofree-bios) comes with Retro-Recomp.** Or your own BIOS ZIP, chosen in **Options → Machines → Neo Geo**: it must hold `sp-s2.sp1`, `sfix.sfix`, `sm1.sm1` and `000-lo.lo` (MVS Europe, sizes and CRCs checked), and `neo-epo.bin` too for AES. That BIOS is never supplied, downloaded or embedded in the repository or the releases. |
| Window caption | `Native code` or `Interpreter fallback`, from what actually ran (the caption stays in English). |

**Decisions of 29 October 2026 (release 1.6.4, lot NGE).**

- **The picture keeps all 320 columns.** It is never cropped.
- **A coloured fix-layer edge mask is painted black on screen.** The BIOS draws a
  solid fix tile in fix columns 0 and 39 as an overscan mask. Most games keep it
  black; a few (2020 Super Baseball, Joy Joy Kid, Puzzle Bobble 2, Ghostlop)
  leave it grey or orange and the picture shows a bright 8-pixel band. A
  detector reads the video chip's own fix map, tile and palette (no per-game
  list) and the host paints a latched band black **at display time only**; the
  validation hashes, reference comparisons and image dumps read the same
  pixels as before and nothing enters a saved state. It is a display
  heuristic judged on a sample of 118 games, not a hardware fact.
- **A black edge mask left open at its top or bottom is closed on screen** (23 December 2026, 1.15.7). Metal Slug fills the two columns
  with black, then the arcade credit line writes the whole last visible row with transparent blanks, and the scenery shows in the two
  bottom corners, in MAME 0.289 too. Where a side is black on at least 26 of its 28 rows, the rows at its very top or bottom
  that hold a fully transparent tile take the mask's own black, at display time only, frame by frame. A tile that draws anything is
  left alone.
- **AES needs `neo-epo.bin` in the BIOS archive.** Without it F11 says "AES
  requires neo-epo.bin in your BIOS archive. Regenerate this game." The
  MVS-only archive stays supported.
- **With no BIOS chosen, the conversion says so** (until 1.15.7, which uses NeoFree BIOS). The window asks you to select
  the archive in Options → Machines → Neo Geo; the command line and batch raise "Neo Geo
  needs the MVS BIOS archive (neogeo.zip): choose it in Options, Neo Geo page,
  then convert again." (before 1.6.4 this was an internal `NoneType` error).

Details and evidence: [UPGRADES_HISTORY_OLDER.md](UPGRADES_HISTORY_OLDER.md#neo-geo-a-coloured-edge-mask-is-painted-black-on-screen-164-lot-nge),
[RELEASE_NOTES.md](RELEASE_NOTES.md) and [NEOGEO_LOG.md](NEOGEO_LOG.md).

**Converting.** Add the cartridge with **Automatic** detection or choose **Neo
Geo**; Neo Geo joins ordinary mixed batches (as many conversions at once as the PC allows,
stop-after-active, overwrite controls, atomic publication). Each conversion
builds a fresh interpreted reference from the exact input, learns the code that
the qualification routes reach, translates it, and compares every route with the
packed executable that will be delivered: CPU registers and clocks, RAM, image
and PCM must agree. It then checks fresh-process quick states, damaged-state
rejection and ordinary saves, for MVS and, where available, AES. No comparison
is waived because the game is in the shared bank. The probes of a conversion run as many at a time as its
CPU share allows (one per route, at most eight; a batch keeps its per-game share), which changes the schedule and nothing else. The report keeps both
interpreter counters, the internal agreement and the limits apart
(`retrorecomp/report_schema.py`).
**Options → Machines → Neo Geo → Discovery scan**: the qualification routes are the
minimum, so *Quick* equals *Standard*; *Extended* adds one reproducible
pseudo-random route of 18,000 frames with a credit inserted before Start
(`retrorecomp/random_routes.py`), *Thorough* two. The fallback they meet is
reported, not fatal; the report records `scan_level`.

## Structure of the machine

| Part | Hardware | How Retro-Recomp handles it |
|---|---|---|
| Main CPU | Motorola 68000 (12 MHz; 24 MHz in enhanced mode, below) | Cartridge P ROM and BIOS: every even candidate in the fixed aperture (up to 1 MiB) is translated offline to guarded native C; banked code uses exact physical observations and static successors; observed work-RAM instructions become native variants guarded by their full instruction words. Anything else is the **counted interpreter** (Geolith's Musashi, the reference CPU). See [CPU_68000.md](CPU_68000.md). |
| Sound CPU | Zilog Z80 with the cartridge M1 and the BIOS SM1 program | Structural translation of both ROMs plus the observed mutable-RAM routine; bank boundaries and live accesses are guarded; external IM0 opcodes are counted fallback. Since 1.6.6 the converter's copy of the Geolith Z80 carries 19 corrections (WZ, X and Y flags, `OUTI`/`OUTD`, `RETI`, undocumented `ED` opcodes), checked against 51,328 independent vectors and by A/B on `nam1975` and `mslug3` ([UPSTREAMS.md](UPSTREAMS.md#fixes-carried-as-our-own-patches-in-166)). See [CPU_Z80.md](CPU_Z80.md). |
| Video | LSPC: 320x224 picture, sprites, fix layer, raster timer | The reference engine (Geolith), not translated. Sprite limit 96 columns per line, 381 in enhanced mode. The edge mask (above) is a display step in the host kit view. |
| Sound | YM2610 (FM, SSG, ADPCM) | The reference engine. The first out-of-range ADPCM byte at the end of a region is rejected, small M1/SM1 ROMs are mirrored inside their chip. |
| Cartridge | Regions P (program), S (fix), M (Z80), V1/V2 (ADPCM), C (sprites) | Prepared with lithogen from the ZIP or `.neo`; regions and alignments are checked before the engine sees them. |
| Boards | Standard, linkable, PRO-CT0, KOF '98, SMA, MSLUGX, PVC | The native code view admits these mapping families (`native/neogeo_code_view.inc`). Guards never read protection ports: they do not consume CT0 responses or advance the SMA generator, and an instruction cannot straddle a port or KOF '98's mutable header overlay. Real data accesses use the board handlers. Unknown mappings stay counted fallback. |
| Memory and saves | 64 KiB MVS NVRAM, 2 KiB memory card, RTC | Ordinary saves, see below. PVC protection RAM is volatile and kept in quick states, not in the saves. |
| Peripherals | Two joysticks (A/B/C/D, Start, Coin) | Host kit controls. No light gun; the physical link cabinet is not implemented (the serial status port is excluded from code guards). The trackball of Irritating Maze is unqualified. |
| Firmware | Four BIOS components; `neo-epo.bin`, optional, of a player's own BIOS | NeoFree BIOS or your files, hashed into the identity of the game. |

**Enhanced mode (F5).** It doubles the virtual 68000 capacity (12 to 24 MHz) and
raises the sprite limit from 96 to 381 columns per line. Video, Z80/YM audio and
watchdog time stay on the master clocks. Two sound commands sent less than 12 ms apart in one frame keep the spacing they have at 12 MHz (1.15.0,
`retrorecomp/neogeo_enhanced_sound.py`): Street Hoop and Blazing Star lost their sound without it. Since 1.15.7 the sound ends a frame at most one frame ahead
and its buffer holds two frames (a long burst overflowed it and closed Blazing Star), and two commands on both sides of a frame's end keep their
spacing too (up to 12 ms): the second no longer replaces the first before the Z80 reads it, which silenced Blazing Star. What the rule remembers
of the last command is in the quick state. The time a game waits for the Z80's reply is not doubled. A burst that reaches the bound loses its spacing before it loses a command. Enhanced mode is the fresh-install default since
1.0.2; an explicit choice is respected and saved in `NeoGeo.Runtime/enhanced` of
the shared `datas/Retro-Recomp.ini`. Headless qualification uses standard clocks
unless `--enhanced` is given. It is a deliberate extension of the machine's
limits, qualified on tested paths, and claims neither original electrical timing
nor physical latency. Why it exists: crowded scenes (Metal Slug 3) exceed the
sprite limit and repeat frames at original clocks, which is not evidence of a
translator error ([log](NEOGEO_LOG.md)).

**Machine mode (F11).** Arcade MVS or console AES, chosen per game and restarted
cleanly; MVS and AES have separate identities for quick states, ordinary saves
and fallback hints. A cartridge the pinned loader supports only in arcade shows
"Arcade Only" and keeps running. The capability is read from the verified
cartridge (including revision signatures), not from a title list.

**Arcade and Home (F11), in a game made with NeoFree BIOS (1.15.7).** Its system ROM carries a mark (`NeoFree\0` at `$C00600`, bit 0 of the
word at `$C0060A`) that lets the program hold Home: bit 7 of `$380000` reads 0 from the first instruction and for the whole session, and
everything else stays the arcade board. F11 restarts the game in Arcade or in Home, in the place of the console AES
(`retrorecomp/neogeo_home.py`). Quick states have one identity per mode; scores, memory card and fallback hints are shared: same board, same
ROMs. Without the mark, so with a player's own BIOS, the bit is never touched. An arcade-only cartridge still says "Arcade Only".

### NeoFree BIOS

[NeoFree BIOS](https://github.com/ArthurReboulSalze/NeoFree-BIOS) is a free system ROM written from nothing, MIT, by its own project. Release
0.3.2 is inside the converter and is the only ROM of this repository ([notice](../licenses/neofree-bios.md)); one release is accepted at a time,
by the exact content of its four system files (`retrorecomp/neogeo_neofree.py`). The archive is the one its project publishes, unchanged: it holds
the same system ROM under 18 more names, for other emulators. None of them is read here, `neo-epo.bin` included (no console AES comes with it), and
a game embeds the four files alone. A player who chooses that download as their own BIOS gets the same games as with the one inside.

- **Which BIOS a conversion takes** (`retrorecomp/bios_choice.py`): `--ng-bios` when given; else the answer saved for the machine; else
  NeoFree BIOS, also when a BIOS of the player's own is set, except for a game already made with that one, which keeps it (below).
  The log then says once per run that new games take NeoFree BIOS and where to choose the other.
  `--ng-bios neofree` names NeoFree BIOS. Changing the setting marks no
  game "to reconvert", but a game that is converted again takes the BIOS chosen. The report names the BIOS of the game, and so does its card in
  Compiled Games.
- **The question.** A player who has games made with their own BIOS is asked once, before a conversion that starts a line and whose rows hold
  one of them, up to date or not: Convert, Convert all, Reconvert in Compiled Games and in the front-end, and a room's Reconvert
  (`gui/src/firmware_app.rs`, `retrorecomp/ui_bridge_bios.py`). Closed without an answer, the card converts nothing and comes back the next time.
  Games added to a running line are not asked about: a new one takes that line's BIOS, one made with the player's keeps it. A game never made
  asks nothing. The answer is the setting: "Keep my BIOS" is "My own BIOS" for the next new games too.
  The card says that the console AES goes away only to a player whose archive, or one of the games concerned, has it.
- **What the choice of NeoFree BIOS makes again**, on the card or in Options. A game made with the player's own BIOS that is up to date with it
  stays as it is when everything is converted ("Convert all", a folder on the command line), and the log says how to switch it. It is made again with
  NeoFree BIOS when the player selected its row and pressed Convert, named its file on the command line, or forces it ("Reconvert" in Compiled
  Games, "Force regeneration", `--force`), and when it had to be made again anyway. "Retry" asks again what was asked the first time.
  With the player's archive set but impossible to read (a disk that is off, a file that moved), nothing tells which games are up to date: all
  those made with it are left (`skipped`) and the log says why. With no BIOS set at all, they are made again with NeoFree BIOS.
- **A game made with the player's own BIOS is never made again with NeoFree BIOS unasked.** With nothing chosen, it is
  made again with the BIOS set, in a batch, on the command line and when it joins a running line, and its request is the same as before: it
  stays up to date. With no BIOS set any more, the window asks, and the command line leaves that game as it is (`skipped`) with a line that
  says how to choose. "Reconvert" in Compiled Games takes the BIOS back from the game itself when none is set or its file is gone; a batch
  ends in an error for that game alone when the file is gone, and leaves it.
  What counts as such a game: its report says so, also when its exe was deleted while a BIOS is set (its scores may be there still; with none
  set it is a new game); else its exe says so, one the
  player renamed included; and a game that is there but does not say its BIOS counts too. What counts as a new game: the same cartridge
  converted into another folder (`--output`), and a set whose content changed, such as a ZIP packed again with one more file, which was
  always another game for the converter: the earlier one stays beside it, untouched.
- **Scores and memory card.** The games made with NeoFree BIOS have a save of their own, the same for each of its releases. When a game that was
  played with the player's BIOS is delivered with NeoFree BIOS, its scores and its card are carried over into it
  (`retrorecomp/neogeo_takeover.py`): the new game is started twice, hidden, on a copy, and they are kept only if it accepts them and leaves
  the card as it was. The settings of the BIOS menu are not carried over, nor is the memory card of the console mode (F11). The old save is
  only read, and a NeoFree save is never written over. A game that does not pass starts fresh.
  The report says it in `own_bios_scores`, the `card` and the `scores` as two facts: `carried`, `not carried` (the game makes its own scores
  again at its start), `not shown` (it writes in them at its start: whether they show was not checked) or `waiting`.
- **Nothing is carried over while the game is open**: it writes its scores when it closes. That, Stop, or a file held by another program leaves it
  for the next time the game is converted, also when it is up to date (`final` false in the report). A hidden run that fails three times is given up. Do it before you play the new game: once
  that has a save of its own, the old scores stay in theirs.
- **Its start screen is shown**; the black cover of the first seconds is for a player's own BIOS only.
- **Checked on release 0.3**, on Windows: Magician Lord and Pulstar converted with no BIOS set, no interpreted instruction on the checked routes
  in Arcade and in Home. Each writes the same memory card as with the usual BIOS, byte for byte; Magician Lord offers to load it at the next
  start; a marked score carried over is shown and kept after a whole game of Pulstar. At the same frame from power-on, 149 bytes of Magician Lord's block
  of the backup RAM can differ from those with the usual BIOS: NeoFree BIOS starts the demo earlier, and the game writes that block when a demo
  ends. With the coin 100 frames later on the usual BIOS, no byte differs. A game
  of Pulstar closed in the middle of a play keeps its scores, as with the usual BIOS. The other games of the library
  were not played with this release here.
- **Checked on release 0.3.1**, on Windows, on one converted game, Blazing Star, which restarts the board by itself at its first start in Arcade: one opening
  (two with 0.3), a short black, then the game; one opening and no restart at the next start with its save, and in Home; F11 to Home and back.
  No interpreted instruction on the checked route. The other games were seen with 0.3.1 in MAME only.
- **Checked on release 0.3.2**, on Windows, against 0.3.1, on Blazing Star and Metal Slug, both converted with each release: only the system ROM changed,
  which looks at the coin inputs once at a power-on in Home. No interpreted instruction. In Arcade every picture and every sound sample is the same (up to
  9,000 frames, enhanced and standard mode). In Home the start is a few clocks later: one picture of 9,000 differs in a played game (up to twelve of
  3,000 in standard mode, two or three dots each where it was looked at), and part of the sound falls at another sample, as loud as before. A save and a
  memory card made with 0.3.1 are read and kept byte for byte, in both modes. F11 to Home and back twice, a restart from the menu and a new start of the
  program in each mode: one opening each time. The two games wrote nothing on their card in these runs: the filled card came from another game.

**CPU timing.** The native 68000 keeps Geolith's instruction-boundary schedule
with operand-dependent costs and disabled prefetch; the Mega Drive bus and prefetch timing is not
transplanted. Some native extension fetches and our corrected MOVEM discarded
read differ from Musashi's access count even where retired clocks and serialized
state agree; wait counters describe the reference profile, not measured
electrical waits. See [CPU_68000.md](CPU_68000.md).

## Engine and upstream

Pins live in `retrorecomp/upstreams.py` and are tracked in
[UPSTREAMS.md](UPSTREAMS.md).

| Upstream | Pin | Licence | Role |
|---|---|---|---|
| [libretro/geolith-libretro](https://github.com/libretro/geolith-libretro) | `2dc88e3` (`neogeo_build.GEOLITH_REV`) | BSD-3-Clause | Hardware runtime (cartridge boards, LSPC, YM2610) and the Musashi 68000, also used by CPS-1 and the X68000. Private adapter copy; the libretro frontend and the CHD stack are not included. |
| [carmiker/lithogen](https://github.com/carmiker/lithogen) | `ef0f9bd` (`neogeo_build.LITHOGEN_REV`, `neogeo_catalogue.LOADER`) | BSD-3-Clause, with MAME-derived data | Cartridge layout and decryption knowledge behind the ROM-free catalogue; run in an isolated process, with Unicode paths on Windows. |
| mstan/segagenesisrecomp, mstan/m68k-recomp-core | `00c60bc`, `921f67b` | PolyForm Noncommercial 1.0.0 | 68000 instruction bodies and decoder shared with Mega Drive, CPS-1 and X68000 (`retrorecomp/m68000.py`). |

Both Geolith and lithogen were reviewed identical to their pins on 29 October 2026.
The pinned checkouts are never edited; our changes are made in the adapter copy:

- M1/SM1 mirroring and the ADPCM end-of-region rejection;
- the state serializer completed with what it omits: 68000 STOP/reset/run
  latches, the YM2610 SSG divider and held samples, the palette selector, both
  LSPC sprite line buffers and their render flags, SMA's pseudo-random state,
  KOF '98's overlay mode and PVC's volatile protection RAM;
- the video timer period (the programmed value counts **N+1 pixels**), the
  eight-bit Z80 bank selection, and the sound command latch while the sound NMI
  is masked (an unacknowledged command survives masking);
- cheaper sprite-row decoding and release link-time optimisation (same results, checked against the unmodified scalar renderer);
- on Windows with the portable llvm-mingw tools, a clang profile for the engine and the host (ThinLTO): the converter builds the
  game instrumented, runs the conversion's own `play` route in a private folder, merges the counters and rebuilds with
  them (`retrorecomp/neogeo_optimization.py`, as the Super Nintendo does). The cartridge translation stays in ordinary
  objects. The profile only chooses code layout and inlining; where training fails the game is built without it, and
  `RETRO_RECOMP_PGO=0` turns it off. Outputs are identical (see [log](NEOGEO_LOG.md));
- the fix-layer routine notes its two edge tiles for the edge mask.

Licences and notices: [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md).

## In the project

- **Converter** (`retrorecomp/`): `systems/neogeo.py` (profile: CPUs, stamp
  groups, path shapes), `neogeo.py` (inputs, `.neo`, ZIP identification, BIOS
  validation), `neogeo_catalogue.py` (pinned catalogue, `assets/neogeo-catalogue.json`),
  `neogeo_build.py` (project preparation, reference and native builds, state
  key, AES capability), `neogeo_codegen.py` (68000), `neogeo_z80.py` (sound),
  `neogeo_conversion.py` (the conversion and the packed-route checks),
  `neogeo_validation.py` (routes and the comparison), `neogeo_optimization.py` (Windows clang profile of the native build), `neogeo_knowledge.py`
  (numeric, BIOS-scoped hints of the shared bank), `neogeo_state_checks.py`,
  `neogeo_persistence_checks.py`, `random_routes.py` and `scan_levels.py`.
- **Native** (`native/`): `neogeo_main.c` (machine loop, modes, CLI), `neogeo_host.c/.h`
  (menu and presentation adapter), `neogeo_native.c/.h`, `neogeo_z80_native.h`,
  `neogeo_code_view.inc` (what code may be executed natively), `neogeo_decode.c`
  (offline 68000 front end), `neogeo_lithogen.c`, `neogeo_reference.c/.h`,
  `neogeo_state.c`, `neogeo_state_validate.c`, `neogeo_lspc_state.inc`,
  `neogeo_ym_state.inc`, `neogeo_persistence.c/.h`, `neogeo_fixmask.h`,
  `neogeo_sprite_decode.h`, `neogeo_sprite_scan.h`, `neogeo_input.h`, `neogeo_path_io.h`; the 68000
  backend is shared (`m68000_backend*`).
- **Host-kit adapter**: `native/hostkit/adapters/rrhk_ng.c` (F5/F11 rows, the help
  lines and the displayed view where the edge mask is applied); see [HOST_KIT.md](HOST_KIT.md).
- **ROM-free checks** (`native/neogeo_*_checks.c`, built by `tools/neogeo_*_selftest.py`):
  board and protection fixtures (`board`), keyboard and MVS switch wiring (`controls`),
  the edge-mask detector (`fixmask`), the real shared SDL menus with virtual controllers
  (`host`), 68000 ABI, dynamic cycles, IRQ and guards (`m68000`), Z80 ABI and guards (`z80`),
  ordinary saves in fresh processes (`persistence`), and `neogeo_state_selftest.py`
  for a converted game; LSPC, timer, sound-latch and YM2610 fixtures are in the same C checks.
- **Independent vectors**: `tools/neogeo_vector_selftest.py` with `native/neogeo_vector_checks.c` (a developer harness that builds no
  game, about five minutes) and `tests/test_neogeo_vectors.py` (no compiler).
- **Independent Z80 vectors**: `tools/neogeo_z80_vector_selftest.py` with `native/neogeo_z80_vector_checks.c` (same kind, about two minutes after
  `tools/fetch_z80_vectors.py` has cached the corpus) and `tests/test_neogeo_z80_vectors.py` (no compiler).
- **Campaign and developer tools**: `tools/neogeo_campaign.py` and
  `neogeo_campaign_review.py` (finite qualification campaign and replay review),
  `neogeo_qualification.py`, `neogeo_prototype.py` (developer entry), `neogeo_state_cross.py`
  (two builds, frame by frame, and states across them), `build_neogeo_knowledge.py`.
  Developer probes accept `--headless --frames N`, `--script`, `--report`, `--capture`,
  `--pcm`, `--save-state`/`--load-state`, `--trace`, `--rtc-seed`, `--reference` and
  `--reference-z80`; none creates a file in a normal launch.
- **Tests**: `tests/test_neogeo.py`, `test_neogeo_converter.py`, `test_neogeo_fixmask.py`,
  `test_neogeo_native.py`.
- **Stamps**: the game stamp groups are `neogeo_codegen` (also CPS-1 and X68000),
  `neogeo_build` (also CPS-1), `neogeo_native` (also X68000) and `conversion_gates`;
  editing `neogeo_build.py` also moves the CPS-1 game stamp and the Neo Geo
  quick-state key. See [ARCHITECTURE.md](ARCHITECTURE.md) and [UPGRADES.md](UPGRADES.md).

## Controls and options

The Neo Geo shares the common menus, the F3 looks and the F2 pages
([CONTROLS.md](CONTROLS.md)). Two players can play over a network, in the advanced mode ([MULTIPLAYER.md](MULTIPLAYER.md#machines)).

- **Player 1**: arrows, **S/D/F/E** for A/B/C/D (the same place on every keyboard
  layout), **Enter** for Start, either **Shift** for Coin. **Player 2**: keypad
  5/2/1/3, 8/9/6/4 for A/B/C/D, keypad Enter, keypad 0. **Controllers**: D-pad or
  left stick, A/B/X/Y, Start, Back (Coin). Start of player 2 is wired to
  STATUS_B bit 2, separately from Select. F2 remaps keyboard and gamepad per player. Since 1.7.6 player 1's buttons sit on keys at the same place on QWERTY, AZERTY and QWERTZ; a saved key still on the former default (W X C V) moves to the new one by itself, and a key you chose in F2 is kept.
- **Test button** (1.15.0). The cabinet's Test button is the last row of each player's keyboard page of F2, **0** by default, with no pad button until you
  bind one; held, it opens the BIOS system menu (REG_SYSTYPE bit 7: soft DIP switches, calendar, memory management). Its « clear backup RAM » erases the
  game's saves. Arcade MVS only: in console AES the row does nothing. A script (`--script`) holds it with an optional sixth column of 0 or 1. The key
  is on the F1 page, with each player's controls (**This game**).
- **Coin and AES.** In arcade MVS, Back is Coin. In console AES the host does not
  drive the firmware Select lines from the Coin action, so Back never opens the
  BIOS menu by accident; explicit hardware-test scripts keep the raw switch lines.
  The F1 page in AES names no coin (until 1.6.4 it wrongly said
  "Shift/Back: Select").
- **Pause and reset.** Enter (Start) pauses the game itself, P is free; F1 opens
  help, Shift+F1 restarts.
- **F5** toggles enhanced mode (F1 help shows ON/OFF). **F11** switches MVS/AES and
  restarts, or shows "Arcade Only". F3/F4/F6/F7 are common; settings are read lazily
  from `datas/Retro-Recomp.ini` in independent `NeoGeo` sections, and opening, closing
  or inspecting a menu creates no file.
- **Display.** The picture is 320x224, never cropped; the edge mask is the only
  display-time change. A presentation-only power-on cover shows black over the
  firmware's initial colour-test output until the first clean monochrome intro;
  an unfamiliar screen releases it after 240 guest frames, Reset rearms it and
  loading a state releases it. The BIOS, CPU scheduling, raw framebuffer, sound
  and headless output are unchanged.
- **Options → Machines → Neo Geo**: NeoFree BIOS or yours, for the next conversions; with yours, your BIOS archive (checked before conversion, path stored
  with the preferences, a relative path inside the app folder stays portable) and the
  discovery scan level.
- **Front art.** Reviewed cover references (public links and metadata only) replace
  misleading automatic results; a manually chosen cover keeps priority.

## States and saves

General rules: [GAME_STATES.md](GAME_STATES.md).

### Persistent F8/F9 state

F8 atomically replaces the quick state, `datas/states/<game>-<cartridge-and-BIOS-sha12>.rrstate` (F2 › **Saves** has ten more slots);
F9 resumes it, also after restarting the executable. The payload (`RNGSTATE`, version
3) holds the canonical 68000/Z80, bank and IRQ state, LSPC video and palette RAM,
YM2610, timers and RTC, work RAM, NVRAM, memory-card data, the frame index, the
machine mode and the presented image. It embeds no cartridge or BIOS. Files are
about 500 KiB: **512,325 bytes** on the tested boards, **520,517** on PVC boards
(volatile protection RAM). The exact cartridge, BIOS, MVS/AES mode and runtime ABI
identify a compatible state; incompatible, truncated or altered files are rejected
without touching the machine. Only a successful F8 creates the directory; a missing
F9 creates nothing. A state keeps its clock mode: the standard version-2 state of the
previous qualified ABI loads as standard; press F5 afterwards to compare.

**Between releases.** From 1.6.5 quick states need not survive an update: no
compatibility key is listed, and a quick state of 1.6.4 or earlier is refused cleanly
([GAME_STATES.md](GAME_STATES.md)). Memory cards and scores are not quick states.

### Ordinary scores and memory card

Games reload 64 KiB of MVS NVRAM and a 2 KiB memory card independently of F8/F9, from
`datas/saves/NeoGeo-<cartridge-and-BIOS-key>.rrsave` (one atomic file of **67,712
bytes**, header included). The key does not depend on the executable's name or the
runtime ABI. A plain launch, close, help menu or missing F9 creates nothing; changed
memory after real guest input is flushed at clean exit; a successful F9 makes its
restored memories eligible. This is not continuous autosave and is no protection
against a forced termination. A bad or incompatible file is preserved, not loaded,
and ordinary saving is disabled for that session with a short warning.

## Qualification

Gates and the matrix: [QUALIFICATION.md](QUALIFICATION.md) (27 October 2026, G8 and G10
updated on 2 November: Neo Geo meets G1-G10, G12, G14 to G16; **partial** on G11 independent
hardware evidence and G13 cross-OS witness). Qualification is **per exact
ROM identity** (cartridge and BIOS) and per engine revision; only numeric
observations enter the shared bank ([COMPILATION_LIBRARY.md](COMPILATION_LIBRARY.md)).

- **Library (24 October 2026)**: of 135 archives of the maintainer's test library,
  **134 exact identities are qualified** with zero observed main and sound fallback on
  the tested routes. `fightfev` stops on a bad dump of one file ([KNOWN_FAILURES.md](KNOWN_FAILURES.md#the-list)) and
  `pnyaa` has the same contents as the qualified `pnyaaa`. Irritating Maze's
  trackball stays unqualified. Every identity needs a reconversion for 1.6.4.
- **Independent checks**: 136 authored ROM-free specification checks (video timer,
  VRAM/raster/sprites, sound latch and bank, YM2610 timers) from the documented
  hardware rather than from replaying Geolith ([log](NEOGEO_LOG.md)); sources:
  [display timing](https://wiki.neogeodev.org/index.php/Display_timing),
  [timer interrupt](https://wiki.neogeodev.org/index.php/Timer_interrupt),
  [VRAM](https://wiki.neogeodev.org/index.php/VRAM),
  [sprites](https://wiki.neogeodev.org/index.php/Sprites),
  [Z80 bankswitching](https://wiki.neogeodev.org/index.php/Z80_bankswitching),
  [68k/Z80 communication](https://wiki.neogeodev.org/index.php/68k/Z80_communication),
  [YM2610 timers](https://wiki.neogeodev.org/index.php/YM2610_timers). These
  qualify the named behaviours, not electrical bus phases.
- **Independent 68000 vectors (G10, CPU evidence)**: the three SingleStepTests/m68000 fixtures of the repository (834 shift, 2,089
  prefetch and 864 exception vectors, plus 82 authored cases; MIT, generated with MAME, not recorded from hardware) are replayed by
  `tools/neogeo_vector_selftest.py` through the Neo Geo generator (`neogeo_codegen.generate` on a synthetic cartridge) and the same
  Musashi interpreting every instruction, on a flat bus. All 3,869 vectors ran as native steps; the native steps agree with 3,867
  of them on registers, SR, PC, written bytes and clocks (the two others set the trace bit, which neither path delivers); the
  Musashi reference agrees with all of them too, since the converter corrects the pinned Musashi in its copy (`musashi_fixes.py`: the flags of
  a divide overflow, `DIVS` of `0x80000000` by -1, the flags and clocks of `CHK`, line F on `F620`-`F627`) and no group is a known deviation any more. It shows CPU behaviour against an oracle neither was written from; it shows nothing of the board, of
  hardware fidelity or of gameplay, and the clocks are Musashi's table with prefetch disabled ([log](NEOGEO_LOG.md)). A fourth fixture, the 2,895 vectors of `m68k-groups`, was replayed on 3 November 2026 (`python -B tools/neogeo_vector_selftest.py m68k-groups`): every vector runs natively, all clocks equal the vectors', and since the Neo Geo applies the Mega Drive's state rules for `LINK A7`, `UNLK A7` and `NEGX` to its translated steps and Musashi pushes `A7` as it was for `LINK A7`, the state agrees for 2,873 vectors natively and 2,889 on Musashi; only the decimal instructions on operands that are not digits differ, recorded in `tests/fixtures/m68k-groups/deviations-musashi-machines.json` ([CPU_68000.md](CPU_68000.md#tests-and-vectors)). This does not change the status of the gate.
- **Independent Z80 vectors (G10, CPU evidence)**: the 51,328 vectors of the pinned SingleStepTests/z80 sample (32 per family, 1,604 families; MIT,
  generated by JSMoo, not recorded from hardware) are replayed by `tools/neogeo_z80_vector_selftest.py` through the Neo Geo Z80 generator
  (`neogeo_z80.generate` on a synthetic cartridge) and the same patched Geolith core interpreting every instruction, on a flat bus whose ports
  answer from the vector. 49,685 vectors ran as native steps through the M1 lookup and 1,643 through observed sound-RAM variants (the window at
  `0xf800`), none outside. The native and the interpreted path agree on every vector, state and clock; both agree with the oracle on 51,260
  vectors for the state and on all 51,328 for the clock. The 68 others are the X and Y flags of `SCF` and `CCF` and their `DD`/`FD`
  duplicates, which need the Q latch of the original chip, not modelled. The very figures of the CPS-1 replay, as expected from one shared core.
  It says nothing of the board, the YM2610, the 68000-to-Z80 command latch, hardware fidelity or gameplay ([log](NEOGEO_LOG.md)).
- **Liveness (G8)**: every route of a conversion, MVS and AES, replays the delivered file with `--trace`; `final_checks[].liveness` gives the frames, the
  distinct pictures, the picture changes and the last change, the audible frames and the last audible frame (the CPS-1 keys, through the shared
  `delivery_evidence.py`), and a route whose picture never changes stops the conversion. It says that picture and sound change, not what they show.
- **Release check game**: NAM-1975 (`nam1975`), zero interpreted instructions on the
  main and sound CPUs.
- **Risk cases** (`tools/campaign-risk-cases.json`): Metal Slug 3 (state-ABI
  reference), KOF 2003 (PVC protection RAM, 520,517-byte states), Garou (SMA),
  KOF '98 (own mapper, code view and state extension), Twinkle Star Sprites
  (enhanced mode).
- **The five measures stay apart.** Native code: counted per CPU and per device, shown
  in the window and the report. CPU fidelity: native against the fresh reference on
  registers, clocks, RAM, image and PCM, per route. Hardware fidelity: most
  comparisons share Geolith's hardware implementation, so agreement does not qualify
  video or audio timing independently (only the authored checks above do).
  Gameplay validation: bounded routes (the longest long-play paths are 54,000
  frames), not completed playthroughs. Physical latency: not measured; the audio queue
  figures are logical samples, not jack latency.

## Known limits

- **Physical latency**, listening quality and controller response are not measured.
- **Hardware fidelity** is the reference engine's: fine bus phases, electrical timing
  and prefetch are not qualified; the sprite limit and slowdown behaviour of original
  games are kept at standard clocks and altered only by the optional enhanced mode.
- **Interpreter fallback** is never promised away: unseen code, unseen guards and
  some RAM variants stay counted, and a conversion with observed fallback is marked
  experimental at cartridge level. A pointer with a flagged high byte keeps its full
  PC (the reference CPU does too, so `BSR` pushes `0x8004e806` on Gowcaizer); this is
  reference agreement, not proof of real 68000 behaviour, and CPS-1 shares the pattern.
- **Observed code the reference runs could not keep** is counted. The reference runs keep at most 4,096 variants of work-RAM 68000
  code and 4,096 of Z80 code; the conversion report's `native_discovery` gives the cap, what was dropped past it (notes, not distinct
  variants), and `observed_code_dropped`, and the log says so. Nothing in the panel reaches the cap (at most 565 68000 variants, on
  Matrimelee); dropped code is not translated and runs through the counted interpreter if a run reaches it.
- **Deferred: the second megabyte of 2 MiB cartridges.** A program ROM of at most 2 MiB has a constant window at `0x200000`, which the static
  sweep does not cover (only the first megabyte is swept). Sweeping it would remove the interpreter use of Twinkle Star Sprites (0.4 %), at about
  +15 to +35 % of the conversion time on the 18 exports of that size; decided against for now, with the event that brings it back in
  [UPSTREAMS.md](UPSTREAMS.md#deferred).
- **Measured fallback.** Beyond the routes of a conversion, a 18,000-frame pseudo-random route on copies of 20 exports found zero
  fallback in 13 sets and fallback in 7 ([log](NEOGEO_LOG.md)). Six of them ran the same nine instruction sites of a routine the BIOS copies
  into work RAM when it restarts a game left without a credit: every cartridge now replays an attract route of at least 7,200 frames
  (1.6.5) so that it is observed and translated. Twinkle Star Sprites still runs about 1.4 million instructions (0.4 %) of its second
  megabyte of program ROM in the counted interpreter on that route; its conversion routes never play a versus game.
- **Edge mask**: a display heuristic, checked on converted exports of 2020 Super
  Baseball, Puzzle De Pon!, Joy Joy Kid, Puzzle Bobble 2 and Ghostlop (only the
  outer 8 columns of a latched side change; the 304 between stay identical), on
  attract and scripted screens, not on a played game. A band that has just appeared
  stays visible for the 30 frames the latch needs.
  The closed corners of a black mask were checked on converted exports, hidden, arcade mode, one frame in ten over 6,000: on Metal
  Slug the picture shown differs from the frame the engine sent in the two bottom corner cells only; 2020 Super Baseball keeps its
  coloured rule; Puzzle De Pon! and Metal Slug 3 show the frame unchanged. Not checked: AES, and the other black-edged games.
- **Cartridges with a 64 KiB fixed ROM** (Last Hope) convert since 1.6.5: the container carries the ROM twice, as its chip repeats it; a `.neo` file handed in directly with such a ROM is still refused.
- **Not covered**: Neo Geo CD, physical cabinet linking, the trackball of Irritating
  Maze, mahjong panels and quiz/board sets needing other hardware, other BIOS
  revisions and regions, free system ROMs other than NeoFree BIOS.
- **Linux and controllers**: Windows and Linux share the same host code; the ROM-free
  checks claim no physical controller test and no Linux desktop test.

## History

The dated journal (campaigns from 13 October 2026, fixes, measurements, the
decisions behind them) is [NEOGEO_LOG.md](NEOGEO_LOG.md). Milestones:

| Date | Milestone |
|---|---|
| 13-15 Oct 2026 | Private prototype, converter integration, protected boards, ordinary saves, 24-game MVS qualification, enhanced mode; supported scope from release 1.0.2 (AES firmware support) |
| 20 Oct 2026 | Release 1.1.8: arcade-only notice, native link-board code view, startup cover, AES Select |
| 24 Oct 2026 | Library campaign: 134 of 135 identities qualified; 32-bit PC fix |
| 29 Oct 2026 | Lot NGE of 1.6.4: edge mask, BIOS messages; then the mask checked on Joy Joy Kid, Puzzle Bobble 2 and Ghostlop, AES help line (1.6.5) |

The original plan and choices (French) are in the local maintainer document `NEOGEO_PLAN.md`.
