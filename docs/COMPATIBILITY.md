# Compatibility and evidence

<!-- The README and the index link to this heading: keep its words, or change the links with it (check_doc_links.py). -->
## Current scope

Since release **1.0.3** the supported profiles have joined one after another; the current list is the table of the [README](../README.md#machines).
**Neo Geo** was among them, following renewed user gameplay validation, and Capcom CPS-1 joined in 1.6.6 (see the end of this section).
The following CPU/reference results remain valid for
their tested paths, but do not establish complete rendering or hardware fidelity.
The latest eight-game Neo Geo expansion adds 49 packed/reference comparisons
and eight enhanced-mode comparisons with zero observed fallback; its qualified
numeric observations bring the shared Neo Geo bank to 42 exact identities.
See [the latest campaign](NEOGEO_LOG.md#eight-game-expansion--15-october-2026).
Twenty-four exact cartridge revisions pass 87 packed/reference routes,
826,800 compared native frames, zero observed 68000/Z80 fallback, 72 fresh
snapshot replays and 624 invalid-state rejections. Six paths run 54,000 frames
each (about 15 minutes), with inspected active play and transitions. The 136
independent authored specification checks qualify named hardware behaviors;
they do not make the internal game replays an independent hardware comparison.
AES export firmware now enables optional console mode; other firmware, CD,
special peripherals and unqualified boards remain
separate extensions. See [Neo Geo evidence and limits](NEOGEO.md).
Ten additional Neo Geo revisions pass 20 further packed/reference routes,
108,000 frames and zero observed main/sound fallback, with 30 fresh snapshots
and 260 malformed-state rejections. Their packed gameplay captures are inspected.
The qualified bank now covers 42 exact Neo Geo cartridge/BIOS identities;
new samples do not imply full playthroughs or a new hardware-fidelity measurement.
The **Super Nintendo standard profile is no longer experimental**: ordinary
LoROM/HiROM up to 4 MiB (ExHiROM and the S-DD1 boards up to 8 MiB), PAL/NTSC, quick states, battery saves and Super Scope.
DSP-1, CX4 and Super FX boards are also qualified within [their circuit scope](SNES.md)
([Super FX](SNES_SUPERFX.md)). SA-1 boards (map `$23`, type `$34` or `$35`) and S-DD1 boards (map `$32`, type `$43` or
`$45`; up to 8 MiB since 1.6.7) convert since 1.6.6; the SA-1 program is a counted interpreted device, and only three SA-1 titles and Street Fighter
Alpha 2 have been played (the other cartridges are recognised, not proved). CX4, GSU and SA-1 instruction interpretation stays
visible. Other enhancement circuits, extended maps other than ExHiROM and DSP-1 firmware-dump commands remain unsupported.

The bundled ROM-free bank includes **1,609 exact revisions**, including
**227 Mega Drive and 314 Super Nintendo records** (counted in `assets/compilation-knowledge.json.gz` on 29 October 2026). Unknown eligible cartridges
are analyzed from their own ROM; this is not a game allowlist. Shared hints do
not bypass native/reference comparisons. Native code, internal CPU/state/frame/
PCM comparisons, independent hardware checks, sampled gameplay and physical
latency are separate evidence. Qualification does not promise every game path,
electrical accuracy, complete playthroughs or measured physical latency.

The standard SNES campaign and subsequent circuit qualification are recorded in
[SNES development](SNES.md). Below, dated prior campaigns retain their historical
counts rather than being described as new tests of this package.

The earlier 20-cartridge Mega Drive batch used four final scenarios per cartridge:
7,200 frames each for demo, play and varied input, plus 1,800 early-start frames.
All 80 scenarios finished without interpreted 68000 or Z80 instructions and
matched internal CPU, memory, visible-frame and PCM comparisons. The compressed
exports also passed 1,800-frame early-start checks. Native work-RAM tail
instructions and early input discovery remove repeatedly observed fallback sites.
These are path-specific results, not a claim of interpreter-free full gameplay.

The final local qualification added 24 diverse cartridges in three groups of
eight and rebuilt eight existing feature regressions. Their 158
final ordinary scenarios compared 1,316,400 guest frames, with no
observed 68000 or sound-Z80 fallback. Each actual compressed export also passed
two 7,200-frame routes, CPU/memory/frame/PCM and trace comparison, fresh-process
state continuation, eight corrupt-state rejections and a missing-load check.
Five selected routes were extended to 36,000 frames. Captures looked at by the
specialist agent (not by the owner) show original gameplay, menus or RPG
interactions; they are not complete playthroughs.
Late attract scenes first exposed additional native entries after 18,000 frames.
The production advanced scan now evaluates at least 24,000 demo frames, with
reference validation before learning. Its ordinary conversion and actual packed
export were checked separately; longer qualification paths retain their 36,000
frame checks.

A real raster defect survived the internal CPU checks: full-plane VSRAM values
were applied one row too early after a horizontal interrupt. The shared VDP
correction was checked against authored patterns and a separate software
reference, then all 24 exports were rebuilt. See [video evidence](MEGADRIVE_VIDEO.md).
SRAM persistence and existing EEPROM, mapper, CPU, bus and gun checks complement
these cartridge results. Physical board fidelity and end-to-end latency remain
separate, unmeasured claims. Release 0.25.0 includes this completed qualification.

Mega Drive supports standard linear cartridges, region-driven PAL/NTSC,
three/six-button controls, quick states and qualified Menacer input. Extra or
unrelated cartridge hardware and some CPU exceptions remain outside the
implemented scope. Declared Sega 512 KiB mapping and three serial EEPROM
families now have targeted circuit, persistence and state checks; see
[mapping](MEGADRIVE_MAPPERS.md) and [EEPROM](MEGADRIVE_EEPROM.md).
Super Nintendo supports ordinary LoROM/HiROM, native
main and sound CPU paths, PAL/NTSC, quick states and qualified Super Scope input.
Hires, pseudo-hires, interlace and overscan now have original display/clock
fixtures and targeted cartridge checks; see [SNES development](SNES.md).
Unsupported enhancement chips, extended mappings other than ExHiROM and finer PPU cases remain
unfinished. Ordinary cartridge save files are implemented and qualified within
the documented mapping scope. Recognizing valid Japanese header titles
recovers rejected inputs; it does not qualify those cartridges for gameplay.
See [16-bit scope and remaining work](CONSOLES_16BIT.md) and
[gun controls](GUNS_16BIT.md).

Both profiles count main and sound CPU fallback separately and compare CPU,
memory, video and digital sound before learning. Passing the internal reference
checks does not establish independent hardware accuracy, complete gameplay or
physical latency.

The first 8-bit profiles build Windows and Linux games from Master System,
Game Gear, original Game Boy and Nintendo NES ROMs. The two
SMS/GG profiles use the Sega mapper and offer
extended native coverage and quick states. Selectable PAL/NTSC timing, two players and
catalogue-selected Light Phaser input apply to Master System. Game Gear uses
one controller, Start input, NTSC timing and the 160 × 144 LCD view.
The native LCD window is always used; games are not patched.
See [Game Gear](GAME_GEAR.md). For the Sega profiles, the Codemasters mapper and the cartridge RAM with its saves
are modelled after 1.10.0 (each tried on very few games, [MASTER_SYSTEM.md](MASTER_SYSTEM.md)); the FM unit and the hardware Pause/NMI
are not modelled, so neither validated nor supported (a cartridge that needs one converts and may not start), and complete pixel-clock
raster effects are not validated. PAL and NTSC timing support is not a claim of exact
hardware fidelity; see [video evidence](VIDEO.md).

The Game Boy profile uses a separate pinned SM83 compiler and runtime. It
supports `.gb` and single-ROM ZIP input, but rejects Color-only
cartridges, which have a profile of their own (below). Local Tetris, MBC1 Super Mario Land and MBC2
Lazlos' Leap 120-frame boot scenarios reached zero reported fallback cycles
in their final exports; each matched a 30-frame generated/reference CPU comparison. Super
Mario Land first showed 76 fallback cycles, then a ROM-specific entry trace
eliminated them in the repeat boot test. An isolated Lazlos' Leap launch
created no folder despite its battery RAM remaining unchanged. No full-game, cartridge-peripheral,
independent hardware, or physical latency validation follows from these checks.
Later Super Mario Land checks cover boot and two scripted 3600-frame input
paths. Extra short-branch discovery removes a missing bank-3 JP relay, reducing
the two input runs from 44,272 / 60,656 fallback cycles to zero while preserving
their final guest-state dumps. These remain specific tested paths.
See [Game Boy](GAME_BOY.md).

Ten more Game Boy cartridge cases now pass production CPU checks, 6,000-frame
varied-input probes and save/close/relaunch state comparisons. Eight report zero
fallback on the longer probes; Donkey Kong Land and Wario Land II retain reported
RAM fallback. Common fixes add guarded native RAM helpers and bounded host-stack
dispatch. This broadens the evidence to MBC3/MBC5 without certifying RTC or complete
gameplay. Large cold C builds can still take much longer than the earlier Mario
benchmark. See [the expanded Game Boy checks](GAME_BOY_LOG.md#broader-cartridge-cases--9-october-2026).

The subsequent collection campaign qualified 606 exact Game Boy cartridges:
500 with zero fallback on the tested scenarios and 106 retaining reported
fallback. Three cartridges remain refused after execution timeouts. Recent
bank-boundary, native-entry selection and guarded RAM-helper corrections recover
fourteen previously failing cases; thirteen have zero fallback in their new
four-scenario checks. Optimized generated C and byte-identical object reuse reduce
build work without changing CPU validation. See [current Game Boy evidence](GAME_BOY.md)
and [included compilation hints](COMPILATION_LIBRARY.md).

The supported Nintendo NES profile uses a separate 6502 cycle backend and
accepts headered `.nes` cartridges. Conversion tests count native and fallback
CPU cycles, then compare short frame hashes with the engine's internal
interpreter. Native bodies cover every physical PRG ROM position, with live
bank dispatch and boundary operands. Authored NTSC/PAL compiler checks pass
931,840 recorded instruction cases across fourteen mapper families, including
332,800 added Color Dreams/VRC6/GxROM/Camerica/mapper-78 cases. Eight earlier cartridges
convert successfully; six originally had zero fallback on the checked paths,
while Kirby and Zelda retained RAM interpretation in that historical batch.
Fresh isolated cartridge memory prevents battery saves from contaminating
native/reference comparisons. Ten further cartridges pass another 108,000
matching frame pairs and state-resume checks; eight have zero fallback, while
Wizards & Warriors and Micro Machines originally retained small RAM fallback. See the
[per-game evidence](NES.md#ten-further-cartridge-cases--9-october-2026).
PAL timing, F8/F9 states
and catalogue-selected mouse Zapper input are included. Dendy and dual guns
remain unsupported. The local follow-up adds guarded RAM entries and fetch-time
native handling for PPU-dependent MMC1/MMC1A and mapper 153. Six targeted
cartridges now have zero interpreted cycles on three 3,600-frame paths each,
with full internal CPU/memory/frame/PCM agreement. Authored PAL/NTSC RAM and
unstable-mapping cases pass 155,648 instruction comparisons; ordinary
MMC1/MMC3/MMC5 ROM regressions add 199,680 passing cases. Unobserved RAM and
unsupported windows retain fallback. A further eight-revision gate adds enabled
FME-7 RAM and mapper 153's uncontended RAM mode: the compressed exports match
86,400 internal CPU/frame/PCM frame pairs with zero interpreted cycles on those
paths. Six NTSC revisions also match the separate TriCNES-derived oracle over
7,200 scripted frames. The expanded guard/DMC/OAM/reset matrix passes 1,261,568
PAL/NTSC instruction cases; pending-transfer state tests pass 1,536 round trips
across eight mapper families. Later fresh-process states and incompatible-file
rejections complement these checks. Mapper support and complete gameplay vary by title; these tests do not
establish original-hardware fidelity or full-catalogue compatibility.
See [NES](NES.md).

The current NES development adds lower-address ROM aliases for mappers 40/69
and guarded VRC2/VRC4 and Taito X1 RAM windows. Authored PAL/NTSC fixtures pass
2,421,760 instruction comparisons, retaining fallback for protected registers,
open bus and unexpected fetched bytes. Eight targeted cartridge conversions
report no interpreted cycles on the tested paths; seven NTSC revisions also
match a separate software oracle on 8,400 scripted frames. Mapper 40 has
authored checks only in this set. This extends CPU recompilation coverage
within existing hardware support; it does not add X1-017 IRQ circuitry.

On the Sega profiles, keyboard/gamepad pause suspends execution and audio in the host. It is not
a newly implemented Master System Pause/NMI interrupt.

The machines that joined after those seven consoles follow, one paragraph each. **Capcom CPS-1**
is supported since 1.6.6 for MAME or FBNeo ZIP romsets of the standard boards,
within [its documented scope](CPS1.md) (the QSound boards of the CPS-1.5 included since 5 November 2026, with your own QSound DSP ROM; the DSP16 is a model after MAME's): each conversion compares the guarded
native code with a fresh interpreted reference run, and the report keeps board
fidelity against real hardware, complete gameplay and physical latency outside
what is claimed. The owner's play trial of the 1.6.7 executables passed on 3 November 2026
([QUALIFICATION.md](QUALIFICATION.md#owner-acceptance)). Since 1.15.0 Forgotten Worlds, Pang! 3 and four CPS Changer cartridges convert too, as
[experimental games](CPS1.md#forgotten-worlds-pang-3-and-the-cps-changer) that nobody has played yet. The
**Sharp X68000** is supported since 1.6.9 for floppy games: it converts DIM, XDF and D88 disks and
ordered M3U sets (up to ten disks) with your own IPL and font ROM, within [its documented scope](X68000.md#8-known-limits)
(no hard-disk images; the few games that play only through an external Roland MIDI module run silent, and the report says so).
Each export is compared with a fresh reference run on bounded routes, which
does not establish hardware fidelity, complete gameplay or physical latency. The owner's decision of 5 November 2026 and his play
trials are in [QUALIFICATION.md](QUALIFICATION.md#owner-acceptance). The **Capcom CPS-2** profile is supported since 1.7.0 and no longer experimental (it opened in 1.6.9): it converts ZIP romsets that carry their own key file, with your own QSound DSP ROM ([status](CPS2.md)), and its board model is compared with MAME, which establishes none of hardware fidelity, complete gameplay or physical latency.
The **PC Engine / TurboGrafx-16** profile is supported since 1.7.2 and no longer experimental, on the owner's decision of 10 November 2026 (it opened in 1.6.9; [G14](QUALIFICATION.md#owner-acceptance)): it converts HuCard dumps (`.pce`, or a ZIP holding one) of the standard boards
and the Street Fighter II board (US TurboGrafx-16 cards in both dumping orders, the bit-reversed order tested on two copies made for the test, [measured on twelve conversions of eleven cards](PC_ENGINE.md#us-turbografx-16-cards-6-november-2026)), within [its documented scope](PC_ENGINE.md#2-scope) (no CD-ROM2, no SuperGrafx, NTSC only, two
players, four on Bomberman '93). A game can keep the console's 2 KiB Backup RAM in [a file beside it](PC_ENGINE.md#6-saves). The native code is taken from what each game was seen to run; the rest is interpreted,
counted and reported. On the panel of the release tree, fifteen cards (Street Fighter II' Champion Edition included) ran 0 interpreted
instructions on their three played routes and matched a fresh interpreted reference frame by frame
([panel](PC_ENGINE.md#the-panel-of-the-release-tree-9-november-2026)). This agrees with the
engine's own interpreter, not with real hardware, and it establishes no complete gameplay, speed or physical latency.
The **Game Boy Advance** profile is supported since 1.7.6 and no longer experimental, on the owner's decision of 14 November 2026 (it opened in 1.7.0; [status](GAME_BOY_ADVANCE.md)): `.gba` cartridges are converted with emibios, a free BIOS, or your own (`gba_bios.bin`), the native code comes from what each game was seen to run and the rest is interpreted, counted and reported. Twelve cartridges converted from an empty library match the engine's own interpreter on the picture, the cycles, the state hashes and the sound at 600 and 3,600 frames, and the compressed file that is delivered equals the player as built; that is an agreement with that interpreter, not with real hardware, and it establishes no complete gameplay, speed or physical latency.

The **Commodore Amiga** profile is supported since 1.7.5, on the owner's decision of 14 November 2026 (it opened in 1.7.0; [G14](QUALIFICATION.md#owner-acceptance), [status](AMIGA.md)): it converts Amiga 500 games installed for
WHDLoad (an `.lha` with a `.Slave`), with a Kickstart of your own for those that ask for one (1.2, 1.3, or the 3.1 made for the A500, A600 and A2000), within [its documented scope](AMIGA.md). It has
no list of compatible games: native code, CPU fidelity, hardware fidelity, gameplay validation and physical latency are separate measures there too.
Native code and CPU fidelity are measured on a panel of eight installs, hardware fidelity is not claimed, gameplay rests on owner play trials, latency is
not measured ([AMIGA.md](AMIGA.md#3-the-five-measures)). Games on floppy disks (ADF, ADZ, DMS), of one disk or several, are converted with the player's Kickstart, for the Amiga 500 and the Amiga 1200 (AGA); ADZ and DMS are supported but not guaranteed to work in every case, and reports on such files are welcome ([AMIGA.md](AMIGA.md#2d-games-on-floppy-disks)). The Amiga 1200 has a profile of its own.

The **Commodore Amiga 1200** profile (`a1200`) is supported since 1.7.8 and no longer experimental, on the owner's decision of 16 November 2026 (it
opened in 1.7.6; [G14](QUALIFICATION.md#owner-acceptance), [status](AMIGA.md#7-the-amiga-1200-a1200)): it converts Amiga 1200 WHDLoad installs (an
`.lha` kept in a folder named `amiga1200`, chosen as Amiga 1200, or whose slave asks for a 68020 or AGA), with a Kickstart 3.1 of your own for those
that ask for one, on the same converter with the A1200 model (68EC020, AGA chips, 2 MiB of chip RAM). It has no list of compatible games: native
code and CPU fidelity are measured on a panel of nine installs, hardware fidelity is not claimed, gameplay rests on the owner's play test of eight
installs, latency is not measured ([AMIGA.md](AMIGA.md#7-the-amiga-1200-a1200)). Its paths are shared from 1.7.9, like the Amiga 500's, in the experimental tier of the
base (what the player's game ran in play travels too), and AGA super-hires is shown at half its detail.

The **Atari ST** profile is supported since 1.7.5, on the owner's decision of 14 November 2026 (it opened in 1.7.1; [G14](QUALIFICATION.md#owner-acceptance), [status](ATARI_ST.md)): it converts ST, STF and Mega ST floppy games (IPF, STX, MSA or ST
images, or a ZIP holding only them) on Hatari, with EmuTOS 1.4 by default or your own TOS 1.00 to 1.04, within [its documented scope](ATARI_ST.md). It has no list of
compatible games. The 68000 instructions its reference run saw become native code, Hatari's own instruction handlers compiled again per opcode and chained, and every other
instruction runs on Hatari's interpreter and is counted per route; the video, sound and disk chips are Hatari's. CPU fidelity, hardware fidelity, gameplay
validation and physical latency are separate measures ([ATARI_ST.md](ATARI_ST.md#3-the-five-measures)): hardware fidelity and latency are not claimed, and no game is validated as played. STE, TT, Falcon and hard disks are not converted.

The **Nintendo 64** profile is supported since 1.7.6 and no longer experimental, on the owner's decision of 15 November 2026 (it opened in 1.7.1; [status](NINTENDO_64.md)): it converts cartridge images (.z64, .v64, .n64, in any byte order) on
Mupen64Plus-Next with the ParaLLEl renderer, which needs a graphics card with Vulkan 1.1 (integrated graphics unverified), within
[its documented scope](NINTENDO_64.md). It has no list of compatible games: the VR4300 code a conversion sees running becomes guarded native blocks
and the rest is counted as interpreted; CPU fidelity, hardware fidelity, gameplay validation and physical latency are separate measures that are
not claimed ([NINTENDO_64.md](NINTENDO_64.md#3-the-five-measures)). The 64DD and the Transfer Pak are not supported yet; on Linux two games were converted headless and none was played.

**Adventure (ScummVM)** is a category of its own, supported since 1.7.1 ([what that means here](SCUMMVM.md#what-supported-means-here)): a game folder that ScummVM's own detection
recognises becomes one executable holding the whole game, with ScummVM as its runtime. It is emulated and 0 % native by design;
nothing is recompiled and no native share is measured. A folder that matches several editions asks the player to choose; Ogg Vorbis,
FLAC and MP3 are decoded, but no game of ours tried the last two, and a film in MPEG-2 or Theora does not play ([details](SCUMMVM.md#the-audio-decoders)).

**LCD handhelds (Game & Watch)** (`gnw`) are in the same category, supported from 1.21 ([what that means here](GAME_AND_WATCH.md#what-supported-means-here)): a player's own
`.mgw` file (alone, or in a ZIP that holds only it), a simulation of the console, becomes one executable that shows the whole console in a window of its shape. It is emulated and 0 %
native by nature. 54 files were tried, and all convert ([scope and limits](GAME_AND_WATCH.md)).

The **PC Engine CD / TurboGrafx-CD** profile (`pcecd`) is supported since 1.10.0, on the owner's decision of 27 November 2026 after his play
test ([status](PC_ENGINE_CD.md)): a CD-ROM² or Super CD-ROM² disc (a CHD of version 4 or 5, a CUE sheet with its BIN files, an ISO; the disc is
held by the game) is converted with your own System Card, checked by its hash and never shipped. At the extended level, nine CHD discs of the
maintainer's library, with the Japanese System Card 3.0, convert with no interpreted instruction on their three routes and each has a route that
reaches play; code no route reached runs on the counted interpreter. The drive, CD audio, ADPCM and backup memory were compared with MAME 0.289
on three discs, never with a console. The Arcade Card and SuperGrafx are not supported. Native code, CPU fidelity, hardware fidelity, gameplay
validation and physical latency are separate measures and none is claimed beyond that.

The **Sony PlayStation** profile is supported since 1.7.6, on the owner's decision of 15 November 2026 after his play test (open in 1.7.1; [status](PLAYSTATION.md)): a conversion makes a
playable game whose R3000A code, as far as its routes saw it run, is guarded native steps; the rest runs on the interpreter and
is counted. Its scope (discs as EBOOT, CUE/BIN, CloneCD, CHD or ISO, NTSC and PAL, your own BIOS or the free OpenBIOS, the DualShock
pad) and its checks are on [its page](PLAYSTATION.md). Since 1.7.7 the graphics card draws its picture (Vulkan); the
CPU renderer, one thread, is an option and the fallback: there 1x and 2x hold speed, a higher internal resolution is heavy in 3D scenes.

The **MSX** profile is supported since 1.7.5, on the owner's decision of 14 November 2026 (it opened in 1.7.3; [G14](QUALIFICATION.md#owner-acceptance), [status](MSX.md)): it converts MSX1 cartridges (`.rom`, `.mx1`, or a ZIP
holding one: plain 8 KiB to 64 KiB, Konami, Konami SCC, ASCII 8 KiB and ASCII 16 KiB mappers, R-Type's board), booted by C-BIOS 0.29a or by your own MSX BIOS, within
[its documented scope](MSX.md). It has no list of compatible games. The cartridge and the BIOS are translated ahead of time by the shared banked Z80 chain,
code run from RAM is learned and translated, and what is left runs on a reference Z80 interpreter and is counted. Native code, CPU fidelity, hardware
fidelity, gameplay validation and physical latency are separate measures ([MSX.md](MSX.md#3-the-five-measures)): on the panel of 14 November 2026
(extended level, on Windows and on a Debian 13 PC), eight MSX1 cartridges (Knightmare, Road Fighter, Space Invaders, Nemesis, Salamander, Spy vs Spy II, Dragon Slayer II - Xanadu, Deep Dungeon) end at 0 interpreted instructions on
every route and equal the reference interpreter frame by frame; no game is validated as played, and hardware fidelity and latency are not claimed
([qualification](QUALIFICATION.md)). Salamander (Japan), once seen with a black playfield under C-BIOS in development, is drawn under C-BIOS on the panel's routes ([known failures](MSX.md#5-known-c-bios-failures)). The battery SRAM of ASCII
cartridges is kept (checked on Xanadu and Deep Dungeon). A cartridge that looks for MSX-MUSIC gets its FM sound ([MSX.md](MSX.md#2-how-the-conversion-works)). Cassettes, the FM-PAC cartridge's SRAM and the rarer mappers are not converted, and disk games are the MSX2+'s.

The **MSX2** profile (`msx2`) is supported since 1.7.5 too, on the same decision ([status](MSX.md#8-the-msx2-msx2)): it converts MSX2 cartridges
(a `.mx2`, `.rom` or ZIP chosen as MSX2 or kept in a folder named `msx2`; the same mappers as the MSX), on C-BIOS 0.29a's MSX2 images or your own MSX2 BIOS pair,
with the V9938 drawn by line and a memory mapper. The V9938 command engine runs all twelve commands with their timing approximated (the chip's access slots are not modelled), in the bitmap modes only. On 14 authored
cases native code equals the reference interpreter and ends at 0 interpreted instructions after learning; the eight panel games of 14 November 2026 (Metal Gear, Space Manbow, Aleste, Hydlide 3, Super Daisenryaku, Vampire Killer, Fantasy Zone II, Heroes of the Lance) reach 0 interpreted instructions on every route, on Windows and on a
Debian 13 PC; three long routes stop in a menu (Hydlide 3's set-up at this level, Super Daisenryaku's map setup, a question of Heroes of the Lance, whose Japanese
text C-BIOS draws with the wrong characters) and Metal Gear's play route stops at its first transceiver call, so their play is covered only in part; no game has been played through (gameplay validation: none), and hardware fidelity and
latency are not claimed. Cassettes, the FM-PAC cartridge's SRAM and the clock's battery memory are not converted; disk games are the MSX2+'s.

The **MSX2+** profile (`msx2plus`) is supported since 1.7.6, on the owner's decision of 14 November 2026 after his play test of six games
(open in 1.7.4; [status](MSX.md#9-the-msx2-msx2plus)): MSX2+
cartridges (a `.rom` or ZIP chosen as MSX2+ or kept in a folder named `msx2+`, or a `.mx2` with no other hint:
[the rule](MSX.md#9-the-msx2-msx2plus)), on C-BIOS 0.29a's MSX2+ images or your own MSX2+ BIOS pair, and disk games (a `.dsk` or a set of them) with your own MSX2+ BIOS
pair and your own disk ROM. Its board is the MSX2's, with the V9958 in place of the V9938 (its YJK modes and horizontal scroll), MSX-MUSIC
(the YM2413, from 1.7.6) and, as an option, your own kanji font. A game of several disks gets the next disk when it asks for one. On the panel
of 14 November 2026 (four cartridges and five disk games, extended level) every route ends at 0 interpreted instructions; six of the nine reach
play on their long route, Xak III answers its disk request and loads its third disk, Golvellius II stays in its intro and Pachipro Densetsu in
its birth-date entry; no game has been played through (gameplay validation: none), and hardware fidelity and latency are not claimed.

The **ZX Spectrum** profile (`zxs`) is supported since 1.10.0, on the owner's decision of 27 November 2026 ([status](ZX_SPECTRUM.md)): it
converts 16K, 48K and 128K snapshots (`.z80`, `.sna`, and from 1.15.0 `.szx`, or a ZIP holding one) and `.tap` tapes, and
from 1.15.0 `.tzx` tapes too ([loaded, then snapshotted](ZX_SPECTRUM.md#8-tapes-tap-tzx)), with the ULA's memory contention and the
floating bus modelled from published timings. The +2A, the +3 and disks (`.trd`, `.scl`, +3 `.dsk`) are not converted, and are
refused with a sentence that says so. Panel of eight: seven reach play with no
interpreted instruction on their routes; Elite's snapshot halts in its own decryption, in MAME 0.289 too, and its report says so.
Hardware was compared with MAME 0.289 only, gameplay validation is the owner's play test of the games delivered for him, and physical latency is not measured.

The **SG-1000** profile (`sg1000`) is supported since 1.10.0, on the owner's decision of 27 November 2026 ([status](SG1000.md)). It converts
SG-1000 and SG-1000 II cartridges (a `.sg`, or a `.bin`, `.rom` or ZIP that you choose as SG-1000 or keep in a folder named `sg1000`; 2 KiB to
48 KiB, plain ROM; no firmware) into a game executable checked headless against the reference interpreter on the routes played, with
multiplayer. The five measures stay apart: native code and the agreement with the reference are measured per conversion; hardware fidelity
was compared with an emulator only, gameplay validation is the maintainer's play of a few games, and physical latency is not measured. Windows and
Debian 13 in WSL give equal results, witnessed again on the release candidate without a screen. A file it cannot hold (larger than 48 KiB, or
another board) is refused with a sentence before anything is written. The keyboard, BASIC and cassette of the SC-3000, cartridges with their
own RAM, and the peripherals and boards listed in [SG1000.md](SG1000.md#1-what-is-converted-and-what-is-not), are out of scope.

The **ColecoVision** profile (`coleco`) is supported since 1.10.0, on the owner's decision of 27 November 2026 ([status](COLECOVISION.md)). It
converts ColecoVision cartridges (a `.col`, or a `.bin`, `.rom` or ZIP that you choose as ColecoVision or keep in a folder named `colecovision`,
beginning with a header word; 4 KiB to 32 KiB, plain ROM) with your own BIOS (8 KiB, required, never shipped; the converted game holds it and
is for you only) into a game executable checked headless against the reference interpreter on the routes played, with multiplayer. The five
measures stay apart: native code and that agreement are measured per conversion; hardware fidelity was compared with an emulator only,
gameplay validation is the maintainer's play of a few games, and physical latency is not measured. Windows and Debian 13 in WSL give
equal results, witnessed again on the release candidate without a screen. A file it cannot hold is refused with a sentence. The Super Action Controller, the
roller and driving modules, the Super Game Module and the homebrew boards are out of scope
([COLECOVISION.md](COLECOVISION.md#1-what-is-converted-and-what-is-not)).

The **Amstrad CPC** profile (`cpc`) is supported since 1.10.0, on the owner's decision of 27 November 2026 ([status](AMSTRAD_CPC.md)): it
converts CPC 6128 disk images (`.dsk`, standard or extended, or a ZIP holding one). Its games run on the CPC 6128's system ROM and AMSDOS,
fetched from a pinned, hash-checked source under Amstrad's permission for emulators, or your own if you choose them in Options. A game that
writes on its disk keeps a copy of it beside the game. Not converted: tapes and snapshots, the CPC 464's firmware, the Plus range and the
GX4000; a game on several disks plays its first disk only (no disk swap yet). Hardware was compared with MAME 0.289 only, gameplay validation
is the owner's play of three games, and physical latency is not measured.

The **Mega-CD** profile (`megacd`) is supported ([limits](MEGACD.md#8-what-supported-means-here)): it converts Mega-CD / Sega CD discs of every zone (CHD,
CUE with its BIN files, or ISO), recognised by their boot sector, with your own BIOS of the disc's zone, checked by its hash and never supplied. A Japanese disc needs a
Mega-CD 2 BIOS (2.00 or later). The RAM cartridge, CD+G, the mouse and changing discs are not converted; code a route never reached is interpreted and counted, and
hardware fidelity and physical latency are unmeasured.

The **Konami 68000** profile (`konami`) is supported ([limits](KONAMI.md#9-what-supported-means-here)): it converts the MAME and FBNeo romsets of the
Teenage Mutant Ninja Turtles family of boards, of X-Men and of Run and Gun on one screen (68 sets). Six of the games need the starting contents of their EEPROM, a file of recent romsets, never supplied.

The **Konami GX400** profile (`gx400`) is supported ([limits](KONAMI_GX400.md#8-what-supported-means-here)): it converts the MAME and FBNeo romsets of Konami's GX400 family of boards (19 sets).
The games of the Bubble System are outside it. On both machines, code a route never reached is interpreted and counted; hardware fidelity and physical latency are unmeasured.

The **Game Boy Color** profile (`gbc`) is supported since 1.10.0, on the owner's decision of 27 November 2026 ([status](GAME_BOY_COLOR.md)).
It converts `.gbc` cartridges, and Color-only cartridges in a `.gb` or a single-ROM ZIP, on the engine of the monochrome console in the
colour hardware's model (MBC1, MBC3 with its clock, MBC5; no boot ROM). A Color-enhanced cartridge kept as a `.gb` keeps its monochrome
conversion. Not converted: infrared, the MBC7 tilt sensor, the Printer, the Camera, Super Game Boy borders. On a panel of seven cartridges,
the four final routes of each report 0 interpreter cycles; code run one instruction at a time in writable memory is counted apart and is not
native. The generated code equals the reference interpreter in lock-step over 30 boot frames and 240 frames of each input route (all 3,600
frames on two of the seven). Four of the seven were also converted on Debian 13 in WSL with equal per-frame traces. In the Color build, 115
of 116 public Mooneye and blargg test ROMs pass and `cgb-acid2` differs on 40 of 23,040 pixels. Its paths are shared, in the base's
experimental tier. Hardware fidelity, full games (the owner accepted three games on a short play test) and physical latency are not
established.

The **Philips CD-i** (`cdi`) is supported from 13 December 2026 ([page](CDI.md)): a CHD, or a CUE sheet with its BIN files, in raw sectors, recognised by
its volume label, with the player's own player ROM (CD-i 220 F2 or 200, checked by its hash). Eight discs were converted and compared field by field with the same machine fully
interpreted: on the routes they were made from, code translated to C and native steps ran everything, and on another route 0.00 % to 1.39 % was interpreted. The owner played two
of them, Hotel Mario and Lemmings, and accepted the machine; the other six reach play on scripted routes only. A disc that needs the Digital Video cartridge shows its own
message and stops without your own cartridge ROM; with it, the films of the two such discs tried play ([what was seen](CDI.md#3-what-is-left-out-and-why)). CPU fidelity is checked against independent 68000 vectors and, on boot, against MAME; hardware fidelity, whole games and physical
latency are not established.

The **Sega Saturn** (`saturn`) is experimental from 1.20.0 ([page](SEGA_SATURN.md)): North American and Japanese discs, as a CUE sheet with its BIN files, a CHD or a CloneCD set, with the player's own BIOS of the disc's region.
European discs, plain ISO files and games that need a cartridge are refused or do not run, and few discs were tried: the page names them, with what happens. Both SH-2 and the sound 68000 run as native code on the conversion's route;
the rest is interpreted and counted. CPU fidelity, hardware fidelity, whole games and physical latency are not established.

The **Mitchell** profile (`mitchell`) is supported from 1.20.0 ([limits](MITCHELL.md#6-what-supported-means-here)): it converts the MAME and FBNeo romsets of Pang, Super Pang, Block Block, Dokaben and four quiz games of Capcom
(20 sets, 18 of them converted here). The mahjong and poker games and the bootlegs on another board are outside it. Code a route never reached is interpreted and counted. Hardware fidelity and physical latency are unmeasured.

The **Amiga CD32** (`cd32`) is supported (31 December 2026, [page](AMIGA_CD32.md)): a CHD, a CUE sheet with its BIN files, or an ISO, with the player's own Kickstart 3.1 (40.60)
and extended ROM. Twelve discs were converted and equal the same machine fully interpreted on their routes; hardware fidelity, whole games and physical latency
are not established. WHDLoad installs of CD32 games convert for the Amiga 1200.

The **Commodore CDTV** (`cdtv`) is supported too (31 December 2026, [page](AMIGA_CDTV.md)): the same containers, with the player's own Kickstart 1.3 and extended ROM 1.0.

The **Commodore 64** profile (`c64`) is supported (16 December 2026): it reads the disks of the 1541 drive (`.d64`, `.g64`, alone, in a ZIP
or an M3U, or as the numbered files of a folder) and the single programs `.prg` and `.t64` (put on a one-disk D64), and runs them on VirtualC64's core with the player's own four ROMs (KERNAL, BASIC, characters, 1541 drive), never shipped ([page](COMMODORE_64.md)).
The 6510 and the drive's own 6502 run on generated code, counted native only where a route taught it, each apart in every report. Not converted: tapes, cartridges, a second drive, the SID 8580
and the Commodore 128. CPU fidelity is Peddle's and hardware fidelity VirtualC64's, neither measured here; gameplay is tried on a few games only and physical latency is not measured.

The **Sega System 16** (`sys16`) and **Sega System 18** (`sys18`) profiles are supported from 13 December 2026
([page](SEGA_SYSTEM16.md)). They convert MAME and FBNeo romsets recognised by the CRC of their program ROMs, with a joystick, buttons and, for Laser Ghost,
light guns. Encrypted sets need the key file of the player's own romset, never supplied. Trackball and other special controls, bootlegs and
sets whose microcontroller was never dumped are out of scope. The owner played three sets of each machine; hardware fidelity and physical latency
are unknown, and none is claimed.

The **Sega System 32** profile (`sys32`) is supported from 1.15.0 ([status](SYSTEM32.md)): it converts the single-board System 32 arcade games from
their MAME ZIPs, recognised by the CRC of their program ROMs, with the V60 and the sound Z80 native and the V25 of two games emulated. Rad Rally is
refused (no picture). The games on two linked boards, the quiz boards with a CD-ROM drive and the Multi 32 are outside it. Agreement with MAME on the runs
tried; hardware fidelity and physical latency are unmeasured.

The **Sega 32X** profile (`s32x`) is supported from 1.15.0 ([limits](SEGA_32X.md#what-supported-means-here)): it converts the cartridges (`.32x`), recognised by their
Mega Drive header and their module header. No BIOS is needed. Code a route never reached is interpreted and counted per processor. 32X discs are outside it.
Twenty-five cartridges of the 33 looked at were converted; compared with MAME on two; hardware fidelity and physical latency are unmeasured.

The **Sega System 24** profile (`sys24`) is supported ([limits](SEGA_SYSTEM24.md#5-what-supported-means-here)): it converts the MAME romsets of the System 24
games, except the two mahjong sets. An encrypted set needs the key file of the player's own romset, never supplied, and a floppy game its disk image. Code a route
never reached is interpreted and counted. Hardware fidelity and physical latency are unmeasured.

The **Sega X Board** profile (`xboard`) is supported ([limits](SEGA_XBOARD.md#6-what-supported-means-here)): it converts the MAME and FBNeo romsets of the single-board
X Board games. An encrypted set needs the key file of the player's own romset, never supplied. Twin GP Rider, Last Survivor, bootlegs and link play are outside it.
Code a route never reached is interpreted and counted. Hardware fidelity and physical latency are unmeasured.

The **Sega Y Board** profile (`yboard`) is supported ([limits](SEGA_YBOARD.md#what-supported-means-here)): it converts the MAME and FBNeo romsets of the Y Board games,
except the link version of Power Drift. Code a route never reached is interpreted and counted. Hardware fidelity and physical latency are unmeasured.

## Local game regression set

Alex Kidd in Miracle World, Bomber Raid, Bubble Bobble, Buggy Run and Galaxy
Force were converted locally. Two 3,600-frame scenarios per title pass strict
native checks without fallback and agree with the corrected reference CPU
for final CPU/RAM/image state and VDP traces.

These checks cover startup, attract paths and scripted inputs. They do not
establish that all levels, multiplayer modes or RAM variants are covered.
No game binaries, ROMs, captures or private histories from these runs ship here.
The converter can include verified numeric hints and ROM offsets in its compact
[shared compilation library](COMPILATION_LIBRARY.md); these reconstruct guarded
patterns from the user's own exact ROM and never bypass validation.

<!-- The README and the index link to this heading: keep its words, or change the links with it (check_doc_links.py). -->
## Separate validation areas

Since 0.10.9, end-of-frame video snapshots have been replaced with a
scanline renderer for 192-line Mode 4 video. It preserves raster palette and
scroll changes, limits sprites to eight per line, resolves sprite priority,
and models sprite wrap/zoom and collision/overflow status at scanline precision.
Newly converted games inherit these changes. Older executables contain their
original runtime until explicitly regenerated.

Since 0.10.10, frame limits and host stops wait until the current CPU
step completes. All 72 authored I/O boundary cases pass on native, reference
and fallback paths. This fixes partial-register final-state failures without
excluding registers or weakening the validation gate.

Authored chip fixtures exercise these rules independently of the native vs
reference CPU comparison. The conversion check now includes a pixel hash
for every completed frame. CPU paths still share the hardware model; matching
hashes do not replace a hardware capture or gameplay validation. Version
0.10.15 added PAL scanline/clock/V-counter timing and authored boundary checks,
but these do not independently certify PAL hardware fidelity. Pixel-clock CRAM artifacts,
VRAM bus contention and other video modes remain outside the verified scope.
See [video evidence](VIDEO.md) and [machine profiles](SYSTEM_PROFILES.md).

| Area | What the evidence establishes |
| --- | --- |
| Native coverage | Execution on a specified path, not a whole-game compatibility score. Game Boy reports fallback cycles but no percentage denominator. |
| CPU fidelity | 51,328 cases from 1,604 independent Z80 vector families passed for the 0.10.0 CPU work. The pinned corpus is not a console capture. |
| Hardware fidelity | Native/reference paths share hardware code; agreement does not independently verify the console. |
| Gameplay | Full playthroughs remain unvalidated. Two-player matches were played on two PCs in the multiplayer release ([MULTIPLAYER.md](MULTIPLAYER.md)), not as playthroughs. |
| Physical latency | Device, OS, display and game response have not been measured. |

ROM-free automated tests accompany each release. Earlier input/presentation work
also passed SDL host checks with two virtual controllers and 4,096 simultaneous
input states. Actual
game CPU/RAM/VDP/PCM states are compared across pause/restart. These checks
do not replace physical controller or latency measurements.

Fallback stays observable. Zero fallback on conversion tests must not be
described as universally interpreter-free.
