# Documentation index

Retro-Recomp turns the game files you own (cartridge dumps, arcade romsets, disk images) into standalone Windows or
Linux programs. It translates as much of each game as possible into native code, checks that code against a reference
processor, and keeps a counted interpreter as a fallback for the rest: what still runs interpreted is always reported,
never hidden. 33 machines are statically recompiled, eight more are supported on an emulator core:
the [table of the machines](../README.md#machines) names them all. Adventure (ScummVM) and the LCD handhelds (Game & Watch) are a category of their own, supported, emulated and 0 % native.

## Find it fast

| Question | Go to |
| --- | --- |
| What do players ask most? | [FAQ, short answers](FAQ.md#questions) |
| Which machines are supported? | [Table of the machines](MACHINES.md#every-machine) |
| What does each machine take, and what are its limits? | [One page per machine](#machines) |
| Which games fail? | [The list](KNOWN_FAILURES.md#the-list) |
| Which file do I download? | [Table of the files](INSTALLING.md#which-file-do-i-download) · [Linux](INSTALLING.md#linux-x86-64) |
| Do I need a BIOS? | [Files by machine](INSTALLING.md#files-some-machines-need-from-you) |
| What are the keys? | [Every game](CONTROLS.md#keys-of-every-game) · [by machine](CONTROLS.md#controls-by-machine) |
| How many players, and how? | [Multiplayer by machine](MULTIPLAYER.md#machines) · [host and join](MULTIPLAYER.md#hosting-and-joining) |
| What does a frame cost? | [CPU time figures](PERFORMANCE.md#the-figures) (not latency) |
| What has been checked? | [Qualification matrix](QUALIFICATION.md#progress-through-the-qualification-list) · [what each measure proves](COMPATIBILITY.md#separate-validation-areas) |
| Do I have to convert again after an update? | [When a game is upgraded](UPGRADES.md#when-an-export-is-upgraded) |
| How do I script it? | [Commands](COMMAND_LINE.md#commands) · [exit codes](COMMAND_LINE.md#exit-codes) · [with an AI agent](COMMAND_LINE.md#driving-retro-recomp-with-an-ai-agent) |
| Where is the code, and how do I test it? | [Repository map](AGENTS_GUIDE.md#map-of-the-repository) · [checks without a ROM](AGENTS_GUIDE.md#checks-that-need-no-rom) · [pitfalls](AGENTS_GUIDE.md#rules-that-are-easy-to-break) |
| Which licence? | [Components and terms](../THIRD_PARTY_NOTICES.md#components-terms-and-notices) · [engines by machine](UPSTREAMS.md#the-pins) · [their licences](UPSTREAMS.md#role-licence-what-we-compile-and-the-last-review) |
| What's new, and what's next? | [Latest release](RELEASE_NOTES.md) · [next machines](ROADMAP.md#next-machines-order-of-1-december-2026) |

The [agents' guide](AGENTS_GUIDE.md) is the page to read whole before changing the code.

## Where to start

- *I want to install it and play:* [INSTALLING.md](INSTALLING.md), then [CONTROLS.md](CONTROLS.md).
- *I want to know whether my game works:* [COMPATIBILITY.md](COMPATIBILITY.md) and the page of your machine below; games known not to convert are in [KNOWN_FAILURES.md](KNOWN_FAILURES.md).
- *I want to understand how it works:* [ARCHITECTURE.md](ARCHITECTURE.md), then the page of a processor.
- *I want to change the code or add a machine:* [AGENTS_GUIDE.md](AGENTS_GUIDE.md), [STANDARDS.md](STANDARDS.md),
  [BUILDING.md](BUILDING.md) and [NEW_MACHINE.md](NEW_MACHINE.md).

**What it does, and where each part is described**

- *Convert a collection:* detect the machine, discover the code, translate it, compare it with a reference
  ([ARCHITECTURE.md](ARCHITECTURE.md), scan levels in [CONSOLES_16BIT.md](CONSOLES_16BIT.md#scan-levels)).
- *Keep games current:* upgrade exports without rediscovery ([UPGRADES.md](UPGRADES.md)), the Compiled Games collection
  ([COMPILED_GAMES.md](COMPILED_GAMES.md)).
- *Learn and share:* games save fallback hints when they close ([RUNTIME_FEEDBACK.md](RUNTIME_FEEDBACK.md)); verified
  paths are shared between players ([COMPILATION_LIBRARY.md](COMPILATION_LIBRARY.md)).
- *Play:* one menu on every machine, quick states, languages, light guns
  ([CONTROLS.md](CONTROLS.md), [GAME_STATES.md](GAME_STATES.md), [LANGUAGES.md](LANGUAGES.md)).
- *Play together:* a room on the local network or over the Internet, up to four players, rollback, the handhelds' link cable ([MULTIPLAYER.md](MULTIPLAYER.md)).

The documentation follows how the project is built, along two crossing axes: the **processors** (recompilation, paths,
fixes, test vectors) and the **machines** (processors plus video, sound, cartridges and options). Native code, CPU
fidelity, hardware fidelity, gameplay validation and physical latency are five separate measures in every page.

| Machine | 68000 | Z80 | 6502 | SM83 | 65816 and SPC700 |
|---|---|---|---|---|---|
| [Master System](MASTER_SYSTEM.md) | none | main | none | none | none |
| [Game Gear](GAME_GEAR.md) | none | main | none | none | none |
| [Game Boy](GAME_BOY.md) | none | none | none | main | none |
| [Game Boy Color](GAME_BOY_COLOR.md) | none | none | none | main | none |
| [NES](NES.md) | none | none | main | none | none |
| [Mega Drive](MEGADRIVE.md) | main | sound | none | none | none |
| [Sega 32X](SEGA_32X.md) (with two [SH-2](CPU_SH2.md)) | main | sound | none | none | none |
| [Super Nintendo](SNES.md) | none | none | none | none | main (65816), sound (SPC700) |
| [Neo Geo](NEOGEO.md) | main | sound | none | none | none |
| [Capcom CPS-1](CPS1.md) | main | sound | none | none | none |
| [Sharp X68000](X68000.md) | main | none | none | none | none |
| [Capcom CPS-2](CPS2.md) | main | sound | none | none | none |
| [Konami 68000](KONAMI.md) | main | sound | none | none | none |
| [Konami GX400](KONAMI_GX400.md) | main | sound | none | none | none |
| [Mitchell](MITCHELL.md) | none | main | none | none | none |
| [Sega System 16 and System 18](SEGA_SYSTEM16.md) | main | sound | none | none | none |
| [Sega System 24](SEGA_SYSTEM24.md) | main, sub | none | none | none | none |
| [Sega System 32](SYSTEM32.md) | none (its main processor is a NEC V60) | sound | none | none | none |
| [Sega X Board](SEGA_XBOARD.md) | main, sub | sound | none | none | none |
| [Sega Y Board](SEGA_YBOARD.md) | three | sound | none | none | none |
| [Mega-CD](MEGACD.md) | main, sub | sound | none | none | none |
| [Commodore Amiga](AMIGA.md) | main | none | none | none | none |
| [Atari ST](ATARI_ST.md) | main | none | none | none | none |
| [MSX](MSX.md) | none | main | none | none | none |
| [MSX2](MSX.md#8-the-msx2-msx2) | none | main | none | none | none |
| [MSX2+](MSX.md#9-the-msx2-msx2plus) | none | main | none | none | none |
| [SG-1000](SG1000.md) | none | main | none | none | none |
| [ColecoVision](COLECOVISION.md) | none | main | none | none | none |
| [Amstrad CPC](AMSTRAD_CPC.md) | none | main | none | none | none |
| [ZX Spectrum](ZX_SPECTRUM.md) | none | main | none | none | none |
| *Processor page* | [CPU_68000.md](CPU_68000.md) | [CPU_Z80.md](CPU_Z80.md) | [CPU_6502.md](CPU_6502.md) | [CPU_SM83.md](CPU_SM83.md) | [CPU_65816_SPC700.md](CPU_65816_SPC700.md) |

The PC Engine (HuC6280), the Game Boy Advance (ARM), the Nintendo 64 (VR4300), the Sony PlayStation (R3000A), the Philips CD-i (SCC68070), the Amiga 1200 (68EC020) and the System 32's NEC V60
have no processor page: their processor is described on their machine page. "Main" is the processor that runs the game; "sound" is a processor dedicated to the sound chips. The X68000 has no
sound processor in the project: its YM2151 and ADPCM are part of the reference machine.

## Play

- [FAQ.md](FAQ.md) — the questions players ask, in short answers.
- [INSTALLING.md](INSTALLING.md) — which file to download, Windows installers and portable downloads, your first game.
- [CONTROLS.md](CONTROLS.md) — shortcut table for every machine profile.
- [GAME_STATES.md](GAME_STATES.md) — persistent F8/F9 game states.
- [LANGUAGES.md](LANGUAGES.md) — interface and generated-game languages.
- [BOXART.md](BOXART.md) — box art and game icons.
- [COMPILED_GAMES.md](COMPILED_GAMES.md) — the compiled-games list and controller browsing.
- [FRONT_END_OTHER.md](FRONT_END_OTHER.md) — the front-end's « Other » category: the player's own programs, how they are started, their file.
- [BUNDLES.md](BUNDLES.md) — bundles (« Coffret »): several converted games of one small machine in one executable.
- [ANDROID.md](ANDROID.md) — the Android app (beta): install it, get your games from the PC, what it does and does not.
- [LINUX.md](LINUX.md) — Linux package, launchers, build tools and cover accounts.
- [AUDIO.md](AUDIO.md) — audio output per machine.
- [VIDEO.md](VIDEO.md) — video presentation and timing: filters, scanlines, display modes.
- [COMPATIBILITY.md](COMPATIBILITY.md) — compatibility and evidence per machine profile.
- [KNOWN_FAILURES.md](KNOWN_FAILURES.md) — games known not to convert, or refused by design, with what was tried.
- [CREDITS.md](CREDITS.md) — animated credits and module playback.
- [SCREENSHOTS.md](SCREENSHOTS.md) — the converter's windows in pictures.

## How it is built

- [ARCHITECTURE.md](ARCHITECTURE.md) — converter pipeline, native backends, the five measures kept separate.
- [SYSTEM_PROFILES.md](SYSTEM_PROFILES.md) — machine profiles and video standards.
- [HOST_KIT.md](HOST_KIT.md) — the common host kit contract for exported games: machine-core interface, one behaviour per host divergence, preferences migration and the migration order.
- [COMPILATION_LIBRARY.md](COMPILATION_LIBRARY.md) — shared compilation knowledge: per-machine and per-ROM observations, embedded snapshot.
- [RUNTIME_FEEDBACK.md](RUNTIME_FEEDBACK.md) — gameplay fallback feedback written by the exported games.
- [PERFORMANCE.md](PERFORMANCE.md) — CPU time per frame for each machine on one reference PC (the README's column; not a latency).
- [RUNTIME_PERFORMANCE.md](RUNTIME_PERFORMANCE.md) — runtime performance work that does not change the output.
- [STANDARDS.md](STANDARDS.md) — the rules every change follows, the target shape (profiles, CPU-keyed paths, reports, host kit) and the "supported" checklist.
- [BUILDING.md](BUILDING.md) — build and run from source.

## Processors

Each page covers one processor family across all the machines that use it: who uses it, the recompiler and its
upstream, how code is found and translated, what stays interpreted, semantics and timing, tests and vectors.

- [CPU_68000.md](CPU_68000.md) — Motorola 68000: the Mega Drive, Mega-CD and 32X, the Neo Geo, Capcom's, Sega's and Konami's arcade boards, the Sharp X68000.
- [CPU_Z80.md](CPU_Z80.md) — Zilog Z80: the Master System, Game Gear, MSX family, SG-1000, ColecoVision, Amstrad CPC and ZX Spectrum (main); the sound processor of the Mega Drive, the Neo Geo and the arcade boards.
- [CPU_6502.md](CPU_6502.md) — 6502 (Ricoh 2A03 and 2A07): NES.
- [CPU_SM83.md](CPU_SM83.md) — SM83: the original Game Boy and the Game Boy Color.
- [CPU_65816_SPC700.md](CPU_65816_SPC700.md) — 65816 and SPC700: Super Nintendo.
- [CPU_SH2.md](CPU_SH2.md) — Hitachi SH-2 (SH7604): Sega 32X; the Saturn uses it too.

<!-- The README and the index link to this heading: keep its words, or change the links with it (check_doc_links.py). -->
## Machines

Each machine has a page (status, structure of the machine, engine and upstream, controls, states and saves,
qualification, known limits), often a `_LOG` companion with the dated evidence, and deep dives.

- **Master System** — [MASTER_SYSTEM.md](MASTER_SYSTEM.md). Deep dive: [LIGHT_PHASER.md](LIGHT_PHASER.md) (the Light Phaser).
- **Game Gear** — [GAME_GEAR.md](GAME_GEAR.md), sharing the Master System engine.
- **Game Boy** — [GAME_BOY.md](GAME_BOY.md) (original DMG profile and qualification); log: [GAME_BOY_LOG.md](GAME_BOY_LOG.md).
- **Game Boy Color** — [GAME_BOY_COLOR.md](GAME_BOY_COLOR.md) (supported since 1.10.0: Color cartridges on the Game Boy's engine; scope, the five measures, the sixteen gates).
- **NES** — [NES.md](NES.md) (profile, cartridge and peripheral scope); log: [NES_LOG.md](NES_LOG.md).
- **Mega Drive** — [MEGADRIVE.md](MEGADRIVE.md); log: [MEGADRIVE_LOG.md](MEGADRIVE_LOG.md). Deep dives:
  [MEGADRIVE_CPU_EXCEPTIONS.md](MEGADRIVE_CPU_EXCEPTIONS.md) (synchronous MC68000 exceptions),
  [MEGADRIVE_EEPROM.md](MEGADRIVE_EEPROM.md) (serial EEPROM wire model),
  [MEGADRIVE_MAPPERS.md](MEGADRIVE_MAPPERS.md) (cartridge bank mapping),
  [MEGADRIVE_PREFETCH.md](MEGADRIVE_PREFETCH.md) (MC68000 prefetch and transaction phases),
  [MEGADRIVE_VIDEO.md](MEGADRIVE_VIDEO.md) (video qualification),
  [MEGADRIVE_Z80_TIMING.md](MEGADRIVE_Z80_TIMING.md) (Z80 machine-cycle placement).
- **Super Nintendo** — [SNES.md](SNES.md); log: [SNES_LOG.md](SNES_LOG.md). Deep dive:
  [SNES_SUPERFX.md](SNES_SUPERFX.md) (Super FX (GSU) study, experimental first slice and costed plan).
- **What the two 16-bit machines share** — [CONSOLES_16BIT.md](CONSOLES_16BIT.md) (game interface, scan levels, build and
  dependency contract) and [GUNS_16BIT.md](GUNS_16BIT.md) (Menacer, Justifier and Super Scope input).
- **Neo Geo** — [NEOGEO.md](NEOGEO.md); log: [NEOGEO_LOG.md](NEOGEO_LOG.md).
- **Capcom CPS-1** — [CPS1.md](CPS1.md) (supported since 1.6.6: conversion, controls, qualified sets); log: [CPS1_LOG.md](CPS1_LOG.md).
- **Sharp X68000** — [X68000.md](X68000.md) (supported since 1.6.9: floppy games, availability and licences).
- **Capcom CPS-2** — [CPS2.md](CPS2.md) (supported since 1.7.0, experimental in 1.6.9: the standard boards, with the key file of your own romset and your own QSound DSP ROM).
- **PC Engine / TurboGrafx-16** — [PC_ENGINE.md](PC_ENGINE.md) (HuCards, panel, shared paths, limits; open since 1.6.9, supported since 1.7.2).
- **PC Engine CD / TurboGrafx-CD** — [PC_ENGINE_CD.md](PC_ENGINE_CD.md) (supported since 1.10.0: discs as CHD, CUE/BIN or ISO with your own System Card; scope, the five measures, where it stands).
- **Game Boy Advance** — [GAME_BOY_ADVANCE.md](GAME_BOY_ADVANCE.md) (supported since 1.7.6, experimental from 1.7.0: scope, BIOS, engine, the panels, the exit record, known gaps).
- **Commodore Amiga** — [AMIGA.md](AMIGA.md) (supported since 1.7.5, open since 1.7.0: Amiga 500 WHDLoad installs, with your own Kickstart when one asks for it; scope, the five measures, licences); [section 7](AMIGA.md#7-the-amiga-1200-a1200) is the Amiga 1200 profile (supported since 1.7.8, experimental from 1.7.6: AGA WHDLoad installs, with your own Kickstart 3.1 when one asks for it; the exit record).
- **Atari ST** — [ATARI_ST.md](ATARI_ST.md) (supported since 1.7.5, open since 1.7.1: ST, STF and Mega ST floppy games on Hatari; scope, the five measures, licences); [ATARI_ST_TRANSLATION.md](ATARI_ST_TRANSLATION.md) (a plan for translated 68000 code, not started).
- **Nintendo 64** — [NINTENDO_64.md](NINTENDO_64.md) (supported since 1.7.6, experimental from 1.7.1: cartridges on Mupen64Plus-Next with the ParaLLEl renderer on Vulkan, guarded native blocks of the VR4300; scope, the five measures, licences).
- **Sony PlayStation** — [PLAYSTATION.md](PLAYSTATION.md) (supported since 1.7.6, open as experimental in 1.7.1: discs on Beetle PSX with guarded native steps; scope, the five measures, licences, the exit record).
- **MSX** — [MSX.md](MSX.md) (supported since 1.7.5, open since 1.7.3: MSX1 cartridges booted by C-BIOS or your own MSX BIOS, on the shared Z80 chain; scope, the five measures, licences, known C-BIOS failures); [section 8](MSX.md#8-the-msx2-msx2) is the MSX2 profile (the V9938 with its command engine, its timing approximated); [section 9](MSX.md#9-the-msx2-msx2plus) the MSX2+ (supported since 1.7.6, experimental from 1.7.4: the V9958, MSX-MUSIC, the kanji font, disk games with their requests answered, shared paths).
- **ZX Spectrum** — [ZX_SPECTRUM.md](ZX_SPECTRUM.md) (supported since 1.10.0: 16K, 48K and 128K snapshots; scope, route, the Amstrad ROMs, the panel).
- **SG-1000** — [SG1000.md](SG1000.md) (supported since 1.10.0: SG-1000 and SG-1000 II cartridges; scope, the five measures, licences).
- **ColecoVision** — [COLECOVISION.md](COLECOVISION.md) (supported since 1.10.0: cartridges with your own BIOS; scope, the BIOS, the five measures, licences).
- **Sega System 16 and System 18** — [SEGA_SYSTEM16.md](SEGA_SYSTEM16.md) (supported: romsets converted, keys, boards, what « supported » means here).
- **The shared arcade player** — [ARCADE_PLAYER.md](ARCADE_PLAYER.md): the program and the conversion loop of the arcade machines that joined after 1.12.1.
- **Amstrad CPC** — [AMSTRAD_CPC.md](AMSTRAD_CPC.md) (supported since 1.10.0: CPC 6128 disk games on the 6128's firmware; scope, the firmware, the five measures, the panel, multiplayer, the optimisation plan).
- **Mega-CD / Sega CD** — [MEGACD.md](MEGACD.md) (supported: discs of every zone with your own BIOS; scope, route, licences, the engine gate, the five measures, what « supported » means here).
- **Konami 68000 arcade boards** — [KONAMI.md](KONAMI.md) (supported: the Teenage Mutant Ninja Turtles family, X-Men and Run and Gun; scope, route, comparison with MAME, what « supported » means here).
- **Konami GX400 arcade boards** — [KONAMI_GX400.md](KONAMI_GX400.md) (supported: nineteen sets; scope, comparison with MAME, the five measures, what « supported » means here).
- **Mitchell's Kabuki board** — [MITCHELL.md](MITCHELL.md) (supported from 1.20.0: Pang and its family; scope, comparison with MAME, the five measures, what « supported » means here).
- **Philips CD-i** — [CDI.md](CDI.md) (supported: CHD or CUE discs with your own player ROM; the pointer on mouse or pad, saves, code translated to C, what is refused and why, the known limits).
- **Sega System 32** — [SYSTEM32.md](SYSTEM32.md) (supported from 1.15.0: scope, known limits, what is left out and why, the five measures).
- **Sega 32X** — [SEGA_32X.md](SEGA_32X.md) (supported from 1.15.0: scope, known limits, the SH-2 chain, the adapter, multiplayer, the five measures).
- **Sega System 24** — [SEGA_SYSTEM24.md](SEGA_SYSTEM24.md) (supported from 1.15.0: scope, disks, keys, what is measured and what is not).
- **Sega X Board** — [SEGA_XBOARD.md](SEGA_XBOARD.md) (supported from 1.15.0: scope, keys, controls, the five measures, what « supported » means here).
- **Sega Y Board** — [SEGA_YBOARD.md](SEGA_YBOARD.md) (supported from 1.15.0: scope, board, what is measured and what is not).
- **Sega Saturn** — [SEGA_SATURN.md](SEGA_SATURN.md) (experimental: the discs tried, what you need, what is refused, the engine, the five measures).
- **Amiga CD32** — [AMIGA_CD32.md](AMIGA_CD32.md) (which discs are recognised and how, what is missing)
- **Commodore CDTV** — [AMIGA_CDTV.md](AMIGA_CDTV.md) (the discs, the machine, what is missing)
- **Commodore 64** — [COMMODORE_64.md](COMMODORE_64.md) (D64 and G64 disks and single programs on VirtualC64's core with your own four ROMs, the 6510 on generated code counted from a table of shapes; scope, the ROMs, the start command, controls, the five measures, known limits).
- **LCD handhelds (Game & Watch)** — [GAME_AND_WATCH.md](GAME_AND_WATCH.md) (supported from 1.21: emulated and 0 % native, what a `.mgw` is, the window of the console's shape, controls, limits, licences).
- **Adventure games (ScummVM)** — [SCUMMVM.md](SCUMMVM.md) (a category of its own, supported since 1.7.1: emulated and 0 % native, one executable per game, licences, limits, evidence).

## Running the project

- [QUALIFICATION.md](QUALIFICATION.md) — per-machine qualification record: the G1-G16 gates, the status matrix and the owner-acceptance log.
- [UPGRADES.md](UPGRADES.md) — upgrading exports without rediscovery; host versus game inputs; the current and the previous release. The changes of the release being prepared wait in [upgrades/](upgrades/README.md).
- [UPGRADES_HISTORY.md](UPGRADES_HISTORY.md) and [UPGRADES_HISTORY_OLDER.md](UPGRADES_HISTORY_OLDER.md) — the same detail for releases 1.8.0, 1.6.9, 1.6.7 and 1.6.6, and for 1.6.5 and before.
- [UPSTREAMS.md](UPSTREAMS.md) — every pinned upstream repository (revision, where it is pinned, licence, what we compile, last review), how to check them with `tools/check_upstreams.py`, the rules for moving a pin or carrying a fix, and the deferred list.
- [NEW_MACHINE.md](NEW_MACHINE.md) — the playbook for adding a machine, from the study to the release (experimental profile, qualification, multiplayer, optimisation, sharing, release kit, who decides what, a progress board), then the registration steps, reuse by CPU and the Atari ST dry run behind them.
- [RELEASE_NOTES.md](RELEASE_NOTES.md) — what changed, release by release.
- [ROADMAP.md](ROADMAP.md) — current scope and the next machines.
- [QUALITY_REVIEW.md](QUALITY_REVIEW.md) — final local review before a release.
- [FORMATS.md](FORMATS.md) — the file formats each machine accepts, playlists, shared names, and the formats that are named and not read.
- [COMMAND_LINE.md](COMMAND_LINE.md) — the command line: `games`, `play`, `covers`, `sync`, `profile`, `doctor`, the exit codes, the `--json` schema, the packaged program, and driving Retro-Recomp with an AI agent.
- [AGENTS_GUIDE.md](AGENTS_GUIDE.md) — entry page for coding agents and assistants: repository map, checks without ROM, the pitfalls (roles and stamps, public file list, no ROM, the five measures).
- [AGENT_TEAM.md](AGENT_TEAM.md) — who writes Retro-Recomp: the lead session, the specialists and their sub-agents, how a change reaches a release, and the maintainer's part.
- The [README](../README.md) is the front page of the repository.

## Local documents (not in the repository)

The maintainer keeps working notes, studies and the history of closed development stages on the development machine.
They are not published, and no public page links to them.

`python tools/check_doc_links.py` verifies that every relative link in the documentation points at an existing file, and its anchor at a heading of that page; `--public` restricts the check to the files of the public repository, and fails on a link from a public file to a file that is not public.
