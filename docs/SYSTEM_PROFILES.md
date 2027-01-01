# Machine profiles and video standards

Every machine of the [README's table](../README.md#machines) has a profile. The first ones were **Master System**, **Game Gear**, **Game Boy**,
**Nintendo NES**, **Mega Drive** (`md`) and **Super Nintendo** (`snes`); see
[16-bit scope](CONSOLES_16BIT.md). All profiles are registered through
`retrorecomp/systems/__init__.py`. A profile owns its cartridge extensions, ROM
reader, converter, export category and supported video modes. Unknown formats
are rejected; ZIP inputs must contain exactly one supported cartridge, including
`.sms`, `.gg`, `.gb`, `.nes`, `.bin`, `.rom`, `.md`/`.gen` plain dumps, interleaved `.smd` and validated
`.sfc`/`.smc` images. The 16-bit profiles derive analysis from each cartridge;
an unknown revision does not require a catalogue entry. Hardware limits and
native/reference validation still apply before export.
The **Neo Geo** (`ng`) joined in 1.0.2, in the documented cartridge scope.
Its ZIP reader identifies a multi-file cartridge by verified
CRC/layout metadata before the ordinary single-cartridge ZIP reader. `.neo`
containers use independent region hashes. Identification uses a ROM-free
catalogue bundled from pinned lithogen and needs no compiler or BIOS selection.
Conversion requires the selected, verified MVS Europe BIOS. Exports go to
`Games/Neo Geo`; shared menus, mapping, settings and quick states use the same
host as the 16-bit consoles. Optional verified AES export firmware enables F11
console/arcade switching with restart and separate saves. Other firmware and CD
remain outside this scope. Ordinary game-scoped NVRAM/card saves are independent of F8/F9;
native mapping now includes standard/CT0/KOF '98/SMA/MSLUGX/PVC families.
The final 24-cartridge campaign passes 87 packed/reference routes and six
54,000-frame controller paths. Ten additional exact sets pass 20 more routes;
34 verified cartridge/BIOS numeric records are included in the local converter.
Independent authored hardware fixtures and
fresh states/ordinary saves complement these routes. Unseen paths still report
fallback; electrical timing and full playthroughs are separate evidence.
See [Neo Geo scope](NEOGEO.md).
The **Capcom CPS-1** profile (`cps1`) reads MAME/FBNeo ZIP romsets
of the standard boards. Automatic mode checks CPS-1 program ROM CRCs before the
Neo Geo and single-cartridge readers; a split clone reads its parent ZIP beside
it. Exports go to `Games/CPS-1` with the shared 16-bit host. See
[CPS-1](CPS1.md).
The **Capcom CPS-2** profile (`cps2`, supported since 1.7.0) reads MAME/FBNeo ZIP romsets that hold their own key file, is converted by the CPS-1's
modules with your own QSound DSP ROM (`qsound_rom`), and exports to `Games/CPS-2`. Its path sections are `m68k/cps2` and `z80/cps2-sound` (path order 9) and
its gameplay feedback kinds 17 to 19. See [CPS-2](CPS2.md).
The **Sharp X68000** profile (`x68`, supported since 1.6.9) converts `.dim`, `.xdf` and `.d88` disks (the format is read from the content)
and `.m3u` disk sets with the player's own IPL and font ROM, and exports to
`Games/Sharp X68000`; see [X68000](X68000.md).
The **PC Engine** profile (`pce`, supported since 1.7.2, listed since 1.6.9 when the installation carries its native files) identifies `.pce`
HuCards, or a ZIP holding one (header, bit order and board read from the content), and converts them to Windows games; see
[PC Engine](PC_ENGINE.md).
The **PC Engine CD** profile (`pcecd`, supported since 1.10.0; listed since 21 November 2026 when the installation carries its native files) identifies a `.chd`, `.cue` or `.iso`
by the boot record of its first data track (never by its extension), converts the disc with the player's own System Card (a file or a folder, checked by its hash) and exports to
`Games/PC Engine CD`, the disc held by the game; no path is shared for a disc (declined, QUALIFICATION.md; its path order, 21, is declared for later); see [PC Engine CD](PC_ENGINE_CD.md).
The **Game Boy Advance** profile (`gba`, supported since 1.7.6, listed since 1.7.0 when the installation carries its native files) identifies `.gba`
cartridges, or a ZIP holding exactly one (the profile declares the 32 MiB cartridge limit the shared ZIP reader uses), converts them to
Windows games with emibios, a free BIOS that comes with the converter, or your own (`gba_bios.bin`, chosen in Options) and
exports to `Games/Game Boy Advance`. Its status is supported; its paths come after the others in the path order (11) and its
gameplay feedback kind is 21. See [Game Boy Advance](GAME_BOY_ADVANCE.md).

The **Commodore Amiga** profile (`amiga`, supported since 1.7.5, open since 1.7.0) converts `.lha` WHDLoad installs
(a Kickstart of your own for those that ask for one) and exports to `Games/Amiga`; see [Amiga](AMIGA.md). The **Amiga 1200** profile (`a1200`, supported
since 1.7.8) is its second one: the same converter with the A1200 model, for an install kept in a folder named `amiga1200`, chosen as Amiga 1200, or whose slave
asks for a 68020 or AGA. It exports to `Games/Amiga 1200` (path section `m68k/a1200`, order 19); see [Amiga 1200](AMIGA.md#7-the-amiga-1200-a1200).

The **Atari ST** profile (`atarist`, supported since 1.7.5) converts floppy images (`.ipf`, `.stx`, `.msa`, `.st`, a ZIP holding only them, an M3U that lists them, or the numbered disks of a folder) on Hatari, with EmuTOS or
your own TOS (`atarist_tos`), and exports to `Games/Atari ST`. Its path section is `m68k/atarist` (order 13) and its gameplay feedback kind 24. See [Atari ST](ATARI_ST.md).

The **Nintendo 64** profile (`n64`, supported since 1.7.6) converts cartridge images (`.z64`, `.v64`, `.n64`, or a ZIP holding one) on Mupen64Plus-Next, with no
firmware, and exports to `Games/Nintendo 64`. Its path section is `vr4300/n64` (order 15), it shares no path, and its gameplay feedback kind is 25. See
[Nintendo 64](NINTENDO_64.md).

The **Adventure (ScummVM)** profile (`scummvm`, supported since 1.7.1) takes the folder of a game, recognised by ScummVM's own detection, and exports to `Games/ScummVM`.
It is emulated: it has no CPU, no path section and no feedback kind. See [ScummVM](SCUMMVM.md).

The **LCD handhelds (Game & Watch)** profile (`gnw`, in development, offered in no installation) takes a player's own `.mgw` file, alone or in a ZIP of its own, and exports to
`Games/LCD handhelds`. It is emulated as ScummVM is, with a player of its own. See [LCD handhelds](GAME_AND_WATCH.md).

The **Sony PlayStation** profile (`psx`, supported since 1.7.6, open in 1.7.1) converts discs (EBOOT, CUE/BIN, CloneCD, ISO)
and exports to `Games/PlayStation`; see [PlayStation](PLAYSTATION.md).

The **MSX** profile (`msx`, supported since 1.7.5) identifies MSX1 cartridges (`.mx1`, or a `.rom` or `.bin` whose bytes hold an MSX cartridge
header, or a ZIP holding one) and converts them to Windows games booted by C-BIOS 0.29a or by your own MSX BIOS (`msx_bios`, a 32 KiB main ROM chosen in
Options, never shipped), and exports to `Games/MSX`. Its path section is `z80/msx` (sources `rom` and `bios`), it uses the shared banked Z80 chain, and its
gameplay feedback kind is 26. See [MSX](MSX.md).

The **MSX2** profile (`msx2`, supported since 1.7.5) is the second profile of the MSX family, beside `msx` as the Game Gear is beside the Master System. It
identifies a `.mx2`, or a `.rom` or ZIP that you choose as MSX2 or that sits in a folder named `msx2` (checked before the MSX1's content sniff), and exports to
`Games/MSX2`. Its options are `msx2_bios` and `msx2_subrom` (your own main ROM and its 16 KiB sub-ROM, never shipped) and `msx2_ram` (128, 256 or 512 KiB of
mapper RAM, part of the request); its path section is `z80/msx2`, it uses the shared banked Z80 chain, and its gameplay feedback kind is 27. See
[MSX](MSX.md#8-the-msx2-msx2).

The **MSX2+** profile (`msx2plus`, supported since 1.7.6) is the third: MSX2+ cartridges, and disk games (`.dsk`, `.di1`, `.di2`, or a set of them) with your own BIOS and disk
ROM. It exports to `Games/MSX2+`; its path section is `z80/msx2plus` (order 18) and its gameplay feedback kind 27, the MSX2's. Its option `msx2plus_soundcart` plugs Konami's
Sound Cartridge. See [MSX](MSX.md#9-the-msx2-msx2plus).

The **ZX Spectrum** profile (`zxs`, supported since 1.10.0; opened on 21 November 2026 as an experimental, developer-only
profile) converts snapshots of the 16K, 48K and 128K (`.z80` versions 1 to 3, `.sna` and `.szx`) and tapes (`.tap`, `.tzx`), or a ZIP holding one. It
exports to `Games/ZX Spectrum`, on the shared banked Z80 chain, with the Amstrad ROMs fetched from a pinned source or your own identical ROM
(`zxs_rom48`, `zxs_rom128`). It does not share its paths (gate G16 declined on its measure). Its path section is `z80/zxs` (sources `snapshot` and `rom`), path order 20; its gameplay feedback kind is 28,
reserved with the SG-1000's, the ColecoVision's and the CPC's (nothing is recorded under it yet, as on the MSX). See [ZX Spectrum](ZX_SPECTRUM.md).

The **SG-1000** profile (`sg1000`, supported) identifies a `.sg`, or a `.bin`, `.rom` or ZIP that you choose as
SG-1000 or that sits in a folder named `sg1000` (`sg-1000` and `sg_1000` too), and reads it (2 KiB to 48 KiB, plain ROM; no firmware and no option); its
conversion translates the cartridge, checks it against the reference interpreter and delivers a game executable, and it
exports to `Games/SG-1000`. Its path section is `z80/sg1000` (source `rom`), it uses the
shared banked Z80 chain with its own machine description (`SG1000_MACHINE`, with the /NMI pin of the Pause button) and the shared TMS9918A, and its gameplay
feedback kind is 29 (reserved; nothing is recorded under it yet). See [SG-1000](SG1000.md).

The **ColecoVision** profile (`coleco`, supported) identifies a `.col`, or a `.bin`, `.rom` or ZIP that you choose as
ColecoVision or that sits in a folder named `colecovision` (`coleco`, `coleco vision` and `coleco_vision` too) and begins with a header word, and reads it (4 KiB to
32 KiB, plain ROM). It has one firmware option, `coleco_bios` (your own 8 KiB BIOS, required to convert, never shipped), whose digest is part of a request's identity;
its conversion translates the cartridge with the BIOS, checks it against the reference interpreter and delivers a game executable, and it exports to `Games/ColecoVision`. Its path section is `z80/coleco` (sources `rom` and `bios`), path order 24; it uses the shared banked Z80 chain with its own machine
description (`COLECO_MACHINE`, with the VDP's interrupt on /NMI) and its gameplay feedback kind is 30 (reserved; nothing is recorded under it yet). See [ColecoVision](COLECOVISION.md).

The **Amstrad CPC** profile (`cpc`, experimental and developer-only from 21 November 2026, supported since 1.10.0 on the owner's decision of 27 November 2026) identifies CPC
6128 disk images (`.dsk`, standard or EXTENDED, by their CPCEMU signature, or a ZIP holding one; asked before the MSX2+, which takes every
other `.dsk`), reads the disk's AMSDOS catalogue for the command that starts the game from BASIC, and exports to `Games/Amstrad CPC`. Its
firmware options are `cpc_system` (your own 32 KiB system ROM, or its 16 KiB OS and BASIC halves) and `cpc_amsdos` (your own AMSDOS ROM);
without them the converter fetches the 6128's two ROMs once from a pinned source, checked by their digests. Its path section is `z80/cpc`
(sources `disk`, `system` and `amsdos`), path order 25; it uses the shared banked Z80 chain with its own machine description
(`CPC_MACHINE`: the Gate Array's microsecond costs and 16-bit ports), and its gameplay feedback kind is 31, reserved: the chain records
nothing from play (F2 has no F12 row), and what a conversion learns comes from its own routes, as on the MSX. Its paths are not shared. See
[Amstrad CPC](AMSTRAD_CPC.md).

The **Mega-CD** profile (`megacd`, supported from 13 December 2026) identifies a disc (CHD, CUE, ISO) by the
`SEGADISCSYSTEM` of its first sector, after the PC Engine CD, reads its zone from the security code and its BIOS from the zone. It exports to `Games/Mega-CD`. Its path sections are `m68k/megacd`, `m68k-sub/megacd-sub` (the CD unit's 68000) and `z80/megacd-sound` (sources `disc` and
`bios`), path order 31. Its gameplay feedback kinds are its own, 5 to 7 (the BIOS, a 68000 instruction in RAM, the Z80). See [Mega-CD](MEGACD.md).

The **Konami 68000** profile (`konami`, supported from 13 December 2026) identifies the MAME and FBNeo
romset ZIPs of the Teenage Mutant Ninja Turtles family of boards, of X-Men and of Run and Gun by the CRC of their program ROMs, after the Capcom boards and before the Neo Geo.
It exports to `Games/Konami 68000`. Its path sections are `m68k/konami` and `z80/konami-sound` (sources `maincpu` and `audiocpu`), path order 26;
its gameplay feedback kinds are the arcade player's (14 to 16). See [Konami 68000](KONAMI.md).

The **Konami GX400** profile (`gx400`, supported from 13 December 2026) identifies the romset ZIPs of Konami's GX400 family
of boards by the CRC of their program ROMs, at the identification order 21. It exports to `Games/Konami GX400`. Its path sections are `m68k/gx400` and `z80/gx400-sound`
(sources `maincpu` and `audiocpu`), path order 36; its quick states have the number 16. The profile is `retrorecomp/systems/konami_gx400.py`; see [Konami GX400](KONAMI_GX400.md).

The **Mitchell** profile (`mitchell`, supported from 23 December 2026) identifies the romset ZIPs of Pang and its family by the CRC of their program ROMs, at the identification
order 19. It exports to `Games/Mitchell`. Its path section is `z80/mitchell` (source `maincpu`), path order 39; its quick states have the number 18 and its gameplay
feedback kinds are the arcade player's (14 to 16). See [Mitchell](MITCHELL.md).

The **Philips CD-i** profile (`cdi`, supported from 13 December 2026) identifies a `.chd`, `.cue` or `.iso` by
the CD-i label of its sector 16, after every other machine of the path stage (order 69), and refuses a disc whose sub-headers are lost and a
CD-i Bridge disc with their reason. It exports to `Games/Philips CD-i`; its quick states are
the 16-bit family's, machine number 13. Its CPU is the `scc68070`, a name of its own: no file of the 68000
family is built into it. Its path section is `scc68070/cdi` (path order 27, sources `disc` and `bios`), and its gameplay feedback kind is 22, the Amiga's number in its own files.
The profile is `retrorecomp/systems/philips_cdi.py`; see [Philips CD-i](CDI.md).

The **Sega Saturn** profile (`saturn`, experimental, open to players from 1.20.0) recognises a CUE sheet (in a ZIP too), a CHD, a CloneCD set or an image alone by the header in the disc's first
sector, at the identification order 71, and refuses a disc of another region or without its raw sectors with the reason. It exports to `Games/Sega Saturn`; its quick states are the engine's own family (`saturn`). Its CPUs are
two `sh2` (main and sub) and the `m68000` (sound); its path section is `sh2/saturn` (sources `disc` and `bios`), path order 37, and no path is shared. The profile is `retrorecomp/systems/sega_saturn.py`; see [Sega Saturn](SEGA_SATURN.md).

The **Amiga CD32** profile (`cd32`, from 22 December 2026, supported from 1.20.0) recognises a CHD, a CUE sheet or an ISO by the disc's label
and its trademark file, at the identification order 72. It exports to `Games/Amiga CD32`; its quick states are the 16-bit family's, machine number 19. Its CPU is the `m68ec020` (main); its path section is `m68k/cd32`
(sources `disc`, `kickstart` and `extended`), path order 40. The profile is `retrorecomp/systems/amiga_cd32.py`; see [Amiga CD32](AMIGA_CD32.md).

The **Commodore CDTV** profile (`cdtv`, from 23 December 2026, supported from 1.20.0) recognises the same containers when the disc's root holds
`CDTV.TM`, at the identification order 73. It exports to `Games/Commodore CDTV`; its quick states have the number 20. Its CPU is the `m68000` (main); its path section is `m68k/cdtv`, path order 41.
The profile is `retrorecomp/systems/amiga_cdtv.py`; see [Commodore CDTV](AMIGA_CDTV.md).

The **Commodore 64** profile (`c64`, supported from 16 December 2026) identifies a `.d64` or `.g64` disk image, a `.prg` or `.t64` program (checked: not an Atari ST program, a tape with a program), a ZIP that holds
only such images (asked before the arcade sets, at the identification order 36) and an M3U that lists them, and exports to `Games/Commodore 64`. Its game runs on VirtualC64's core with the
player's own ROMs, given as the four path options `c64_kernal`, `c64_basic`, `c64_chars` and `c64_drive` (recognised by their SHA-1, none shipped; the request identity holds their SHA-256, never a path). Its CPU
is the `6502` (main), the 6510, and the 1541 drive's own `6502` (sub), counted apart; its path section is `mos6502/c64` (sources `disk`, `kernal` and `basic`), path order 38, and nothing is recorded or shared yet.
It has no gameplay feedback kind yet and its quick states are the family `c64`. The profile is `retrorecomp/systems/commodore_64.py`; see [Commodore 64](COMMODORE_64.md).

The **Sega System 16** and **Sega System 18** profiles (`sys16`, `sys18`, supported from 13 December 2026) identify the MAME and FBNeo
romset ZIPs of their catalogues (`assets/sys16-catalogue.json`, `assets/sys18-catalogue.json`) by the CRC of their program ROMs, never by name, and check every file by SHA-1, the key
and microcontroller files included. They export to `Games/Sega System 16` and `Games/Sega System 18`, with no firmware and no option. They are converted by the shared arcade loop (report shape `arcade_conversion`,
host-kit adapter `rrhk_arcade.c`). Their CPUs are the 68000 (main) and the sound Z80; their path sections are `m68k/sys16` and `z80/sys16-sound` (path order 28), `m68k/sys18` and
`z80/sys18-sound` (29). Their gameplay feedback kinds are the arcade player's, 14 to 16, as those of every board on that player (the two Konami profiles, the System 24 and 32, the X Board and
the Y Board): one record format, `native/arcade_player/arcade_hints.h`. The profiles are in `retrorecomp/systems/sega_system16.py`; see [Sega System 16 and 18](SEGA_SYSTEM16.md).

The **Sega System 32** profile (`sys32`, supported from 1.15.0; experimental from 2 December 2026) identifies the MAME romset ZIPs of
the single-board System 32 games (39 sets of the 63 its catalogue lists: the catalogue is adapted from MAME's driver and holds no ROM byte) by the CRC
and size of their program ROMs, never by name; its identification order (29) asks it after the other
arcade boards and before the Neo Geo. It is converted by the shared arcade loop (`retrorecomp/sys32_machine.py`, report
shape `arcade_conversion`, stamp group `arcade_player`, host-kit adapter `rrhk_arcade.c`, quick-state machine 10). Its CPUs are the NEC V60 (main) and the
sound Z80, its path sections are `v60/sys32` and `z80/sys32-sound` (path order 30), and its gameplay feedback kinds are the arcade player's (14 to 16). The profile
is `retrorecomp/systems/sega_system32.py`; see [Sega System 32](SYSTEM32.md).

The **Sega 32X** profile (`s32x`, supported from 1.15.0; experimental from 2 December 2026) takes the `.32x` files at its identification
order (70) and reads them by the Mega Drive header at `$100` and the module header at `$3C0`, never by name.
Its CPUs are the 68000 (main), the master and the slave SH-2 (`sub`, `sub2`) and the sound Z80; its path sections are `m68k/s32x`, `sh2/s32x` and
`z80/s32x-sound` (path order 32), and its gameplay feedback number (32) is reserved: nothing a player's game interprets is recorded yet. The profile is
`retrorecomp/systems/sega_32x.py`; see [Sega 32X](SEGA_32X.md).

The **Sega X Board** profile (`xboard`, supported from 13 December 2026) identifies the MAME and FBNeo romset ZIPs of
the single-board X Board games (23 sets of the 43 its catalogue lists: the catalogue is adapted from MAME's driver and holds no ROM byte and no key) by
the CRC and size of their program ROMs, never by name; its identification order is 24, between the two Capcom
boards. 22 of them convert: Last Survivor is refused, for its knob. Its CPUs are the main and the sub 68000 and the sound Z80; its path section is `m68k/xboard` (path order 33) and is
not shared. The profile is `retrorecomp/systems/sega_xboard.py`; see [Sega X Board](SEGA_XBOARD.md).

The **Sega Y Board** profile (`yboard`, supported from 13 December 2026) identifies the MAME and FBNeo romset ZIPs of
the Y Board games (20 sets of the 21 its catalogue lists) the same way, at the identification order 23. Its CPUs are
the main 68000, X and Y (`sub` and `sub2`) and the sound Z80; its path section is `m68k/yboard` (path order 34) and is not shared. The profile is
`retrorecomp/systems/sega_yboard.py`; see [Sega Y Board](SEGA_YBOARD.md).

The **Sega System 24** profile (`sys24`, supported from 13 December 2026) identifies the MAME romset ZIPs of the System 24
games (26 sets of the 27 its catalogue lists) by the CRC of their main program, disk and ROM board, at the identification order 22. 24 of
them convert: the two mahjong games are refused, for their panel. Its CPUs are two 68000; its path section is `m68k/sys24` (path order 35) and is not shared. The profile is
`retrorecomp/systems/sega_system24.py`; see [Sega System 24](SEGA_SYSTEM24.md).

The batch queue scans mixed folders recursively and routes recognized games to
the correct machine folder below `Games`, even when a custom output root is
chosen. Foreign ROM extensions appear as **Unknown console** and are skipped,
without preventing other games in the batch from converting. Automatic mode
uses the known extension or a recognizable header for `.bin`/`.rom` dumps.
For Master System and Game Gear, a recognized Sega cartridge header also
corrects a misleading `.sms`/`.gg` extension, including ZIP members;
manual mode can resolve headerless `.bin`/`.rom` files. A selected machine does
not override a conflicting detected machine. Headerless `.sms`/`.gg` files keep
their extension-based profile. These checks
identify a plausible machine, not hardware fidelity or successful gameplay.

The Master System profile uses `sms` as its stable system ID, `.sms` inputs,
`Export/Games/Master System` output and an existing converter library below
`Export/datas/library`. The Game Gear profile uses `gg`, `.gg` input,
`Export/Games/Game Gear` output and an isolated library namespace. It uses
Game Gear's 12-bit CRAM and Start/stereo ports, a one-player runtime, a
160 × 144 LCD output and a separate save-state machine ID. The wider internal
VDP raster is never exposed in this version; see [Game Gear](GAME_GEAR.md).
The original Game Boy profile uses `gb`, `.gb` input,
`Export/Games/Game Boy` output, a separate SM83 compiler, a DMG 160 × 144
runtime and ROM-specific trace memory. Game Boy Color-only ROMs are rejected;
see [Game Boy](GAME_BOY.md). The Game Boy Color profile (`gbc`, supported since 1.10.0) uses `.gbc` input (and Color-only cartridges in a `.gb` or a ZIP), `Export/Games/Game Boy Color` output, the same compiler in the
colour hardware's model and its own library and paths; see [Game Boy Color](GAME_BOY_COLOR.md).
The NES profile uses `nes`, `.nes` input, `Export/Games/Nintendo NES` output,
a separate 6502 compiler, its own verified ROM entry library and PAL/NTSC
runtimes. NES 2.0 timing is identified; legacy filename hints can be overridden
per game. Dendy remains unsupported; see
[NES](NES.md). Game Boy's DMG profile has no PAL/NTSC selection.
Future profiles require their own hardware/timing and validation decisions.
There is no shared assumption that every machine has exactly PAL and NTSC modes.

## Cartridge region versus console timing

The [Master System cartridge header's region code](https://www.smspower.org/Development/ROMHeader)
distinguishes Japan from Export; it does **not** select a 50/60 Hz console clock.
A Europe-only filename gives
a default PAL proposal. A mixed-region filename or one without an unambiguous
Europe label defaults to NTSC. These are heuristics, not hardware detection.

Each ROM can choose `Auto`, `PAL` or `NTSC` in the converter list. `Auto` reuses
the exact ROM's saved compilation profile when it is valid for the current
engine. The selected video standard is stored separately by ROM SHA256, so it
survives an engine revision that invalidates the older compilation recipe.
Older library records recover this choice from an intact, ROM-matched recipe.
Only when neither saved choice is available does `Auto` use the filename
proposal. An explicit choice is applied to that ROM only. A supplied
`--profile` can also set:

```toml
[video]
standard = "pal"
```

The CLI accepts `--video-standard auto|pal|ntsc|dmg|mvs` for one conversion or a whole
batch. An explicit CLI choice overrides a saved or supplied profile. The
`dmg` choice applies only to Game Boy and `mvs` only to Neo Geo; Game Gear accepts only NTSC, and the
PAL/NTSC choices apply to Master System, NES and eligible 16-bit cartridges.
Mega Drive and SNES use the cartridge header and exact-ROM overrides; an incompatible
override is rejected before compilation. Multi-region Mega Drive cartridges
can select either declared standard, with fresh conversion checks. Master System records the
effective timing and its selection source in its compilation library. Game
Gear and Game Boy use their fixed console modes. New game EXEs include the
machine and mode in Windows version information. A regenerated game keeps
the same ROM identity and readable filename; PAL and NTSC Master System
states have distinct machine identifiers.

Validation remains separate: native coverage and reference-CPU agreement do
not prove the chosen machine timing matches original hardware, whole-game
behavior, or physical latency. The user validates visual gameplay. See
[video timing and limits](VIDEO.md) and [game states](GAME_STATES.md).
