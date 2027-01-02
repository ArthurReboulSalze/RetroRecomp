# Third-party notices and licensing scope

The root [MIT license](LICENSE) applies to original RetroRecomp contributions.
It does not relicense third-party code, upstream excerpts used by adapters,
ROMs, artwork, or generated games. Project branding identifies RetroRecomp;
the software license does not grant trademark rights.

## Converter credits music

The credits replay three original four-channel MOD compositions supplied by
Arthur Reboul Salze and created with
[ChipLoom](https://github.com/ArthurReboulSalze/ChipLoom). The converter's native
player statically includes libxmp-lite 4.7.3 and miniaudio 0.11.23; their complete
notices and source links are [included here](assets/credits/NOTICE.md) and in the
credits' legal-notice viewer. These components are not linked into game exports.

## SMS/GG upstream permission and limits

RetroRecomp depends on **mstan/smsggrecomp** at revision
`224d5bb2c150a2c295033d35dec629ef9ee42940`. Its
[pinned README](https://github.com/mstan/smsggrecomp/tree/224d5bb2c150a2c295033d35dec629ef9ee42940#license)
states that its license is **not yet declared**. Public availability on GitHub
is not a general redistribution license. The RetroRecomp project owner reports
receiving the author's explicit permission to use the engine in a
**noncommercial capacity**, with a request for attribution. We credit
[mstan/smsggrecomp](https://github.com/mstan/smsggrecomp) here and in the
[README](README.md). This is a permission communicated to the project owner,
not a published license for all downstream users or commercial use.

The full engine is downloaded during local setup rather than bundled in the
converter executable. Adapters reference and replace portions of upstream code; any
upstream-derived material remains subject to its author's rights. The author's
message does not specify general downstream licensing terms; do not interpret
the MIT badge as clearing the entire toolchain for unrestricted redistribution.

The engine's shared **z80-recomp-core** at revision
`0e6606a41245d54c5fd0c3dc322ef9d6890d3923` uses
**PolyForm Noncommercial 1.0.0**, with an additional clarification from its
author. Its full [license](licenses/z80-recomp-core.md) is retained, including
the commercial licensing contact. This limits permitted uses of that core;
RetroRecomp's MIT license does not remove those limitations. Since 27 November
2026 its author also offers all his own contributions, in existing revisions too,
under MIT (the repository's `LICENSE-SCOPE.md`); the text kept here is that of the
pinned revision.

## Game toolchain and validation

### Sharp X68000 runtime

The X68000 runtime is built from hissorii/px68k at
`74ddbb37b4e12b77362a4e12f28ceb5aaa593684` (2014): Kenjo's WinX68k/Keropi
devices, NONAKA Kimihiro's xkeropi display/keyboard/mouse parts and cisc's
FMGEN OPM, with the Musashi core carried by Geolith at
`2dc88e3fa72ff404213a65d6eb5bb33baa687f73`, the GenesisRecomp /
m68k-recomp-core instruction work, and Retro-Recomp's own MIT host glue and
snapshots. No file of the GPL-declared libretro fork is compiled. Each
component keeps its own terms, and they must not be replaced by a blanket MIT
claim: [machine runtime](licenses/x68000-machine.md), [FMGEN](licenses/fmgen.md),
[Musashi](licenses/musashi.md). Status and links: [the X68000 status](docs/X68000.md).

hissorii's port is used on the same noncommercial terms as the rest of the
Kenjo lineage, as PX68k has been distributed since 2013; Retro-Recomp's own
glue around it is MIT. The converter
includes Retro-Recomp's X68000 sources (MIT) and fetches hissorii/px68k, Geolith
and GenesisRecomp at their pinned revisions on first conversion, as for the other
profiles. No X68000 disk, firmware, generated game or private observation is
shipped; you supply your own IPL and font ROM.

<!-- The README and the index link to this heading: keep its words, or change the links with it (check_doc_links.py). -->
### Components, terms and notices

| Component | Terms | Included notice |
| --- | --- | --- |
| smsggrecomp | No public license declared at the pinned revision; project owner reports explicit noncommercial permission with attribution | Limits above; [notice embedded in games](licenses/smsggrecomp.md) |
| z80-recomp-core | PolyForm Noncommercial 1.0.0 and author clarification; also MIT on the author's own contributions (grant of 27 November 2026) | [Full text](licenses/z80-recomp-core.md) |
| superzazu/z80 reference interpreter | MIT; copyright Nicolas Allemand | [Full text](licenses/superzazu-z80.md) |
| SDL2 | zlib; copyright Sam Lantinga | [Full text](licenses/SDL2.md) |
| Portable compiler runtime (llvm-mingw 20261006: libc++, libc++abi, libunwind, compiler-rt, MinGW-w64 runtime, winpthreads) | Apache-2.0 with LLVM exceptions; MinGW-w64 and winpthreads permissive licences; statically linked into games built with the portable build tools | [Full text](licenses/llvm-mingw.md) |
| Retro-Anvil for Linux, the converter's build kit (`retro-anvil-1-linux-x86_64.tar.xz`, an asset of the release `anvil-1` of github.com/ArthurReboulSalze/RetroRecomp-anvil, not part of the converter or of any game): Zig 0.17.1 with its clang, lld, libc++, libc++abi, libunwind, compiler-rt and the glibc, musl and kernel headers it carries; LLVM compiler-rt 22.1.8's builtins and profile runtime and llvm-profdata 22.1.8, compiled by the kit; CMake 4.4.4; Ninja 1.13.2; the kit's own scripts; the X11 protocol and library headers (xorgproto, libX11, libXi, libXext, libXfixes); SDL2 as above | Zig MIT; LLVM parts Apache-2.0 with LLVM exceptions; glibc headers LGPL-2.1-or-later (headers and symbol lists only, no compiled glibc); CMake BSD-3-Clause; Ninja Apache-2.0; the kit's scripts MIT; X11 headers MIT/X11 terms | Each component's own licence text in the archive's `licenses/` folder, indexed in its `licenses/README.md` ([BUILDING.md](docs/BUILDING.md#retro-anvil)) |
| C++ runtime in Linux games built with Retro-Anvil (Zig's libc++, libc++abi, libunwind and LLVM's compiler-rt builtins, linked statically; glibc linked dynamically from the player's system) | Apache-2.0 with LLVM exceptions: the exception lifts the attribution duties for these parts when they are embedded in a compiled program; glibc LGPL-2.1-or-later, not distributed | Not required in the games; named here |
| Retro-Anvil's Android kit (`retro-anvil-android-1.zip`, fetched when a phone asks for its first game; not part of the converter): the headers and libraries of Android's C library and the C++ library of the NDK r28c for 64-bit ARM, taken from Android's public source repositories, with the kernel headers they read; SDL2 for Android | BSD, MIT, ISC, Apache-2.0 (Android); Apache-2.0 with LLVM exceptions (C++ library, compiler runtime); GPL-2.0 with the Linux-syscall-note, which leaves programs free (kernel headers); zlib, BSD-3-Clause (SDL2 and yuv2rgb in it) | In the archive, `licences/` |
| Android's start files and the C++ runtime in games made for the Android app | BSD-2-Clause; Apache-2.0 with LLVM exceptions | [Full text](licenses/android.md), shown by the app |
| ccache 4.14.3, the compiled-code cache's program (Windows and, with Retro-Anvil, Linux) | GPL-3.0-or-later; a separate program the converter starts, downloaded from ccache's own release, never linked into a game or redistributed by Retro-Recomp | Its licence file is kept beside it in `datas/tools/ccache` |
| xBR-lv2 pixel-art filter | MIT; copyright Hyllian; CPU/SDL adaptation by RetroRecomp | [Full text and pinned source](licenses/xbr.md) |
| CRTS (crt-lottes-fast) CRT shader, the CRT looks' graphics-card pass in every game on the host kit and in the Adventure (ScummVM) executables; ported to HLSL and GLSL by Retro-Recomp | Unlicense (public domain); Timothy Lottes, RetroArch adaptation by hunterk; why no GPL shader, and why not crt-geom-mini, on the page | [Text, pinned source and rationale](licenses/crt-lottes.md) |
| Hyllian's CRT shader (crt-hyllian-fast), the CRT style « Hyllian » of the graphics-card pass in every game on the host kit (not in the Adventure executables); ported by Retro-Recomp with CRTS' mask in place of the original's | MIT; Copyright (C) 2011-2015 Hyllian | [Text and pinned source](licenses/crt-lottes.md#hyllian-the-crt-style--hyllian-) |
| SameBoy LCD shader, the LCD style « SameBoy » of the graphics-card pass in every game on the host kit (not in the Adventure executables); ported to HLSL and GLSL by Retro-Recomp | MIT; Copyright (c) 2015-2016 Lior Halphon (LIJI32) | [Text and pinned source](licenses/crt-lottes.md#sameboy-lcd-the-lcd-style--sameboy-) |
| Authentic GBC shader, the LCD style « Authentic GBC » of the graphics-card pass in every game on the host kit (not in the Adventure executables); ported to HLSL and GLSL by Retro-Recomp | CC0 1.0 (public domain); fishku | [Text and pinned source](licenses/crt-lottes.md#authentic-gbc-the-lcd-style--authentic-gbc-) |
| SingleStepTests/z80 independent vectors | MIT; copyright SingleStepTests | [Full text](licenses/SingleStepTests-z80.md) |
| SingleStepTests/m68000 independent CPU fixtures | MIT; copyright SingleStepTests; development tests only | [Full text](licenses/SingleStepTests-m68000.md) |
| arcanite24/gb-recompiled (Game Boy and Game Boy Color compiler and generated runtime; its colour compatibility palette tables come from SameBoy) | MIT; copyright arcanite24. SameBoy tables: Expat (MIT); copyright Lior Halphon | [Full text](licenses/gb-recompiled.md) |
| Dear ImGui in the Game Boy and Game Boy Color runtime | MIT; copyright Omar Cornut | [Full text](licenses/dear-imgui.md) |
| mstan/nesrecomp NES compiler and generated cycle runtime | PolyForm Noncommercial 1.0.0; copyright Matthew Stanley | [Full text](licenses/nesrecomp.md) |
| emu2413 in the NES runtime, and at `cfcf0386c8bc` in every MSX2+ game and in the MSX and MSX2 games with MSX-MUSIC | MIT; copyright Mitsutaka Okazaki | [Full text](licenses/emu2413.md) |
| segagenesisrecomp and m68k-recomp-core (Mega Drive) | PolyForm Noncommercial 1.0.0 plus retained vendor licences; the author of m68k-recomp-core also offers his own contributions there under MIT (27 November 2026; third-party contributions unchanged) | [Notices](licenses/segagenesisrecomp.md) |
| RetroPortingToolKit/snesrecomp (Super Nintendo) | PolyForm Noncommercial 1.0.0 plus MIT/ISC and other retained vendor licences | [Notices](licenses/snesrecomp.md) |
| Geolith (Neo Geo hardware runtime) | BSD-3-Clause with retained component notices | [Full text](licenses/geolith.md) |
| lithogen and the ROM-free Neo Geo layout catalogue | BSD-3-Clause; Rupert Carmichael and attributed MAME contributors | [Full text and attribution](licenses/lithogen.md) |
| Musashi MC680x0 core (Geolith copy; Neo Geo and X68000) | MIT, Karl Stenerud; `m68kmmu.h` BSD-3-Clause | [Full text](licenses/musashi.md) |
| Sharp X68000 machine (hissorii/px68k `74ddbb3`; fetched at its pinned revision on first conversion) | Kenjo's noncommercial terms; BSD-2-Clause, NONAKA Kimihiro; hissorii's port used on the lineage's noncommercial terms | [Notices and original text](licenses/x68000-machine.md) |
| Capcom CPS-1 and CPS-2 board catalogues, DIP switches, opcode decryption and machine runtime (adapted from MAME's CPS-1 and CPS-2 drivers, `cps2crypt.cpp` and OKI MSM6295 at `61a2229`; the CPS-2 keys are read from the player's own romset and never supplied) | BSD-3-Clause; Paul Leaman, Mirko Buffoni, Aaron Giles, Andrew Gardner, Andreas Naive, Nicola Salmoria, Charles MacDonald and MAME contributors | [Full text](licenses/cps1-machine.md) |
| segacdrecomp and the Genesis engine it pins (Mega-CD) | PolyForm Noncommercial 1.0.0; parts of ares under ISC; Z80 interpreter MIT | [Notices](licenses/segacdrecomp.md) |
| mstan/saturnllr at `25be3b46c9a4` (Sega Saturn machine, with its sh2-recomp-core, m68k-recomp-core, Musashi and shared cores; fetched at its pinned revision on first conversion, staged with our patches (`retrorecomp/saturn_engine.py`) and compiled into each Saturn game) | PolyForm Noncommercial 1.0.0, copyright Matthew Stanley, with an additional personal permission granted to the project owner on 30 December 2026, not transferable to forks; its SH-2 core, Musashi and some shared cores MIT; two SCSP tables from MAME BSD-3-Clause | [Notices](licenses/saturn-engine.md), [permission](licenses/psxrecomp-saturnllr-permission.md) |
| RetroPortingToolKit/psxrecomp at `a7a8041eb18f` (the PlayStation's second core, experimental; fetched at its pinned revision on first conversion, built with our corrections (`retrorecomp/psxr_engine.py`), without the passages that follow DuckStation (`retrorecomp/psxr_parts.py`), and compiled into each game of that core). Two files of this repository follow its text: `native/psxr_machine/psxr_rows.h` and `psxr_precision.h` | PolyForm Noncommercial 1.0.0 with additional permissions, for the engine and those two files; copyright Matthew Stanley; with an additional personal permission granted to the project owner on 30 December 2026, not transferable to forks | [Notices](licenses/psxrecomp.md), [permission](licenses/psxrecomp-saturnllr-permission.md) |
| Konami 68000 board catalogue and board model, adapted from MAME's `tmnt.cpp`, `tmnt2.cpp`, `xmen.cpp`, `rungun.cpp` and `konamipt.h` at `61a2229` | BSD-3-Clause; Nicola Salmoria, R. Belmont, Manuel Abadia | [Notices](licenses/konami-machine.md) |
| Konami GX400 board catalogue, derived from MAME's `nemesis.cpp` and `konamipt.h` at `61a2229`, and its board, its picture and its sound chips adapted from the same revision | BSD-3-Clause; Bryan McPhail, Manuel Abadia, AJR, Derrick Renaud, Tatsuyuki Satoh, Frank Palazzolo, Couriersud, Jonathan Gevaryahu, Nicola Salmoria, Aaron Giles | [Full text](licenses/konami-gx400.md) |
| Mitchell Kabuki board catalogue and board model, adapted from MAME's `mitchell.cpp` and `kabuki.cpp` at `61a2229`, and the YM2413 over ymfm `81aec25` | BSD-3-Clause; Nicola Salmoria, Aaron Giles, Mirko Buffoni, Andrew Gardner | [Full text](licenses/mitchell.md) |
| Sega System 16 and System 18 board catalogues and DIP switches, and the System 16B board (derived from MAME's `segas16a.cpp`, `segas16b.cpp`, `segas18.cpp` and `segaipt.h` at `61a2229`; keys and microcontroller programs are the player's own romset's and never supplied) | BSD-3-Clause; Aaron Giles | [Full text](licenses/sega-system16.md) |
| Chip models of the arcade boards: uPD7759, RF5C68, Sega 315-5296 and 315-5195, and the picture of the Sega 16-bit boards, adapted from MAME at `61a2229`, and the YM3438 over ymfm `81aec25` | BSD-3-Clause; Juergen Buchmueller, Mike Balfour, Howie Cohen, Olivier Galibert, Aaron Giles, hap | [Full text](licenses/sega-arcade.md) |
| Sega System 32 machine (board catalogue and model adapted from MAME's `segas32.cpp`, the scheduler's rules, and the V60 core of `src/devices/cpu/v60` compiled from its pinned sources at `c73201e`, in each System 32 game) | BSD-3-Clause; Aaron Giles, Farfetch'd, R. Belmont, hap, Ariane Fugmann | [Full text](licenses/sys32-mame.md) |
| Sega System 24 board catalogue and DIP switches, derived from MAME's `segas24.cpp` and `segaipt.h` at `61a2229`, and its board and picture chips adapted from the same revision; the disks and the keys are the player's own romset's and never supplied | BSD-3-Clause; Olivier Galibert, Aaron Giles, AJR, smf | [Full text](licenses/sega-system24.md) |
| Sega X Board board catalogue and DIP switches, derived from MAME's `segaxbd.cpp` and `segaipt.h` at `61a2229`, and its board, SegaPCM, road and sprite chips adapted from the same revision; the keys are the player's own romset's and never supplied | BSD-3-Clause; Aaron Giles, AJR, Hiromitsu Shioya, Olivier Galibert | [Full text](licenses/sega-xboard.md) |
| Sega Y Board board catalogue and DIP switches, derived from MAME's `segaybd.cpp` and `segaipt.h` at `61a2229`, and its board, SegaPCM, sprite and rotation chips adapted from the same revision | BSD-3-Clause; Aaron Giles, AJR, Hiromitsu Shioya, Olivier Galibert | [Full text](licenses/sega-yboard.md) |
| ymfm at `81aec25` in the arcade boards' games: YM2151 (OPM), YM3812 (OPL2) and, on Mitchell's Kabuki board, YM2413 (OPLL) | BSD-3-Clause; Aaron Giles | [Full text](licenses/cps1-ymfm.md) |
| rages4calm/pcenginerecomp at `14098c985384` (PC Engine analysis, emitter and runtime; fetched at its pinned revision on first conversion and compiled into each PC Engine and PC Engine CD game) | MIT; copyright Carl Prewitt Jr. and PC Engine Recomp contributors, with the BSD terms of the MAME HuC6280 opcode table and the MIT notice of David Shadoff's PCECD_seek | [Notices](licenses/pcenginerecomp.md) |
| rtissera/libchdr at `47d794151b2b` (CHD disc image reader of the PC Engine CD, fetched at its pinned revision on first conversion and linked statically into each PC Engine CD game; it bundles the LZMA SDK, miniz, Zstandard and dr_flac) | BSD-3-Clause; copyright Romain Tisserand; LZMA SDK public domain, miniz MIT, Zstandard under its BSD licence, dr_flac public domain or MIT-0 | [Notices](licenses/libchdr.md) |
| Zstandard 1.5.7 decoder (`zstddeclib.c`) and dr_flac (`dr_flac.h`), the single files bundled by the pinned libchdr; compiled into each CD-i, Mega-CD and Saturn game, whose disc is held in compressed blocks | Zstandard: BSD-3-Clause, chosen from BSD or GPL-2.0, copyright Meta Platforms, Inc. and affiliates; dr_flac: public domain or MIT-0, copyright David Reid | [Full text](licenses/disc-decoders.md) |
| vs-sr-dev/cdipc at `e1f57c9d40fa` (Philips CD-i machine; fetched at its pinned revision, adapted by `retrorecomp/cdi_engine.py` and compiled into each CD-i game; its disc decoders, window and Digital Video cartridge are not) | MIT; copyright Samuele Voltan | [Notices](licenses/cdipc.md) |
| mstan/m68k-recomp-core at `e6673d7c1ae8`, four rules of its scc68070 profile written again in the CD-i converter (`retrorecomp/cdi_static.py`); nothing fetched, nothing in a game | MIT; copyright Matthew Stanley | [Notice](licenses/m68k-recomp-core-scc68070.md) |
| mstan/sh2-recomp-core at `2b2c7f9e3fe5` (SH-2 of the Sega 32X; fetched at its pinned revision and adapted by `retrorecomp/sh2_core.py`) | MIT; copyright Matthew Stanley | [Full text](licenses/sh2-recomp-core.md) |
| Sega 32X adapter (our own board and boot, written after ares at `1875ec6`, MAME's `mega32x.cpp` at `c73201e` and ChaotixRecompiled at `cddc873`; no file of them is compiled) | ISC, copyright ares team, Near et al; BSD-3-Clause, copyright David Haywood; MIT, copyright YuutaTsubasa | [Full text](licenses/s32x-machine.md) |
| mstan/gbarecomp at `c1a5fda36fb4` (Game Boy Advance recompiler and machine runtime) and its submodule mstan/arm-recomp-core at `63dd32dd210a` (ARM and Thumb decoder, IR, interpreter and emitter); fetched at their pinned revisions on first conversion and compiled into each Game Boy Advance game, with the player's own BIOS | gbarecomp: PolyForm Noncommercial 1.0.0; copyright Matthew Stanley; the project owner reports the author's permission for this use, as for the other mstan engines. Its two files derived from mGBA (MPL-2.0, `bios_hle.*`) are compiled with the runtime and linked into each game, unchanged, their high-level BIOS mode never turned on; their source is in the engine repository at that revision. arm-recomp-core: MIT; copyright Matthew Stanley | [Full text and MIT notice](licenses/gbarecomp.md) |
| dirkwhoffmann/vAmiga `Core/` at `6b213ea` (v5.1) (Commodore Amiga machine; fetched at its pinned revision on first conversion, adapted at build time by `retrorecomp/amiga_vamiga.py`) and Moira, its 68000 core. The games made with vAmiga hold both; those made with RR-Chips, what a new Amiga 500 or 1200 game gets, hold Moira alone (next row) | `Core/`: Mozilla Public License 2.0 per file, our changes to those files MPL-2.0 too; Moira: MIT; copyright Dirk W. Hoffmann. The Core's own third-party files (cpp-httplib, JSON for Modern C++, miniz, LZ4, xDMS, two boot drivers of AmiEmu): MIT, BSD-2-Clause or public domain, named on the page. The vAmiga application (GPL-3.0 or later) is not used | [Notices](licenses/vamiga.md) |
| RR-Chips (`native/amiga_chips/`), the chips of the Amiga, contributed by sanviler: original code, no file of vAmiga; compiled with Moira into each game made with that core | MIT, Retro-Recomp's own; Moira: MIT, copyright Dirk W. Hoffmann | [Notices](licenses/rr-chips.md) |
| xdms 0.2.0 (Rust crate), read to describe the DMS archives of Amiga floppy disks for `retrorecomp/amiga_dms.py`; nothing fetched, copied or compiled, and nothing of it in an Amiga game | MIT (or Apache-2.0, at our choice); Copyright (c) 2026 Mikael Lund. A port of xDMS by André Rodrigues de la Rocha, public domain | [Full text](licenses/xdms.md) |
| ilehtoranta/CopperScreen at `6387b16` (the Amiga CD32's Akiko chip: registers, converter, memory of the saves, drive controller), rewritten in C++ in `native/amiga_cd32/akiko.h`, `akiko.cpp` and the head's travel times of `cd_board.h`, compiled into each Amiga CD32 game (the CDTV's drive takes its head's times); its author names WinUAE (GPL-2.0) as his reference for the chip | MIT, Copyright (c) 2026 ilehtoranta | [Notices](licenses/copperscreen.md) |
| MAME's `cr511b.cpp` and `6525tpi.cpp` (the Commodore CDTV's CD drive and its port chip), rewritten in C++ in `native/amiga_cdtv/`, compiled into each game of that machine | BSD-3-Clause; copyright Dirk Best; Peter Trauner | [Notices](licenses/mame-cdtv.md) |
| dirkwhoffmann/virtualc64 `VCCore` at `0e724e1ccf76` (Commodore 64 machine; fetched at its pinned revision on first conversion, adapted at build time by `retrorecomp/c64_core.py` and compiled into each Commodore 64 game, which is then under the GPL version 2 or later), with its CPU Peddle, the sound chip reSID by Dag Lem and LZ4 by Yann Collet | Core: Mozilla Public License 2.0 per file (some files offer the GPL-3.0-or-later as a choice), our changes MPL-2.0 too; Peddle: MIT; reSID: GPL-2.0-or-later; LZ4: BSD-2-Clause; copyright Dirk W. Hoffmann. The VirtualC64 application is not used; no ROM is included | [Notices](licenses/virtualc64.md) |
| hatari/hatari at `36a8acf02bb3` (Atari ST machine; fetched at its pinned revision on first conversion, adapted at build time by `retrorecomp/atarist_hatari.py` and compiled into each Atari ST game, which is then under the GPL version 2) | GPL-2.0; copyright the Hatari team; its IPF reader BSD-3-Clause, its SoftFloat under its own and BSD-3-Clause terms | [Notices](licenses/hatari.md) |
| m68k-recomp-core 68000 decoder (Atari ST conversions only, at build time; none of its code enters an Atari ST game) | PolyForm Noncommercial 1.0.0; copyright Matthew Stanley; with an additional personal permission granted to the project owner on 13 November 2026 for this Atari ST use next to GPL components, not transferable to forks | [Permission](licenses/m68k-recomp-core-atari-st-permission.md) |
| EmuTOS 1.4 (the Atari ST system of a game that boots it; fetched on first use, its checksums pinned, its complete source carried in each such game) | GPL-2.0-or-later; copyright the EmuTOS development team | [Notices](licenses/emutos.md) |
| NeoFree BIOS 0.3.2 (our own free system ROM of the Neo Geo, from [its repository](https://github.com/ArthurReboulSalze/NeoFree-BIOS); in the repository and the converter as `assets/neofree-bios/neofree-bios-0.3.2.zip`, the project's own release file unchanged, 3,673,328 bytes, SHA-256 `4cb2e19c35240faa13f503f10586ea1a9ff65972a108ed5c401ec596dc452c24`, and in each Neo Geo game made with it) | MIT; copyright the NeoFree BIOS contributors | [Notices](licenses/neofree-bios.md) |
| emibios 0.2.2 (a free BIOS of the Game Boy Advance, from [its repository](https://github.com/coolbho3k/emibios); in the repository and the converter as `assets/emibios/emibios-0.2.2.bin`, the author's release file unchanged, 16,384 bytes, SHA-256 `95e6c8a6c236ed8e2629bdb60bc75791434c4f08ca69ad2305e30ca3f3c29d1b`, with its source as `assets/emibios/emibios-0.2.2-src.tar.xz`, 173,864 bytes, SHA-256 `b5cfda0085abddd32db97c428b703b3a2030d4924163e25ec964e0d2b762c960`, one file of the author's test ROM left out; each Game Boy Advance game made with it holds both, and its code translated) | LGPL-3.0-or-later; copyright Emi Huang (coolbho3k) and contributors; from the BIOS of Cult-of-GBA, MIT, copyright DenSinH and fleroviux | [Notices](licenses/emibios.md) |
| C-BIOS 0.29a (the MSX BIOS of a game that boots it when the player gives no MSX BIOS; fetched on first use, its checksums pinned) | BSD-2-Clause; copyright BouKiCHi, Reikan, Maarten ter Huurne, Albert Beevendorp, Patrick van Arkel, Manuel Bilderbeek, Joost Yervante Damad, Jussi Pitkänen, Eric Boon | [Notices](licenses/cbios.md) |
| ZX Spectrum 48K and 128K ROMs (the ROM a converted Spectrum snapshot runs on; fetched on first use from the Fuse project's `roms/` folder at `089eadf7c175`, its checksums pinned, or the player's own identical ROM) | Copyright Amstrad, redistributed under Amstrad's permission for emulators of 31 August 1999 (no charge for the ROM code, copyright messages unaltered) | [Notices](licenses/zx-spectrum-roms.md) |
| Amstrad CPC 6128 system ROM and AMSDOS (the firmware a converted CPC game runs on; fetched on first use from the Caprice32 project's `rom/` folder at `276658ae9a9e`, its checksums pinned, or the player's own ROMs) | Copyright Amstrad, redistributed under Amstrad's permission for emulators of 1999 (no charge for the ROM code, copyright messages unaltered); Locomotive BASIC is not named in it | [Notices](licenses/amstrad-cpc-roms.md) |
| libretro/beetle-psx-libretro at `b76bfc5f3ea1` (PlayStation machine, derived from Mednafen; fetched at its pinned revision on first conversion, adapted at build time by `retrorecomp/psx_beetle.py` and compiled into each PlayStation game, which is then under the GPL version 2) | GPL-2.0; Beetle and Mednafen authors | [Notices](licenses/beetle-psx.md) |
| libretro/mupen64plus-libretro-nx at `15bada859065` with parallel-rsp and parallel-rdp (Nintendo 64 machine; fetched at its pinned revision on first conversion, adapted at build time by `retrorecomp/n64_core.py` and compiled into each Nintendo 64 game, which is then under the GPL version 3; no angrylion and no GLideN64 file is compiled) | GPL-2.0-or-later, with MIT, LGPL and other parts named per file on the page; Mupen64Plus and libretro authors, Hans-Kristian Arntzen for parallel-rdp | [Notices](licenses/mupen64plus-next.md) |
| gw-libretro at `864cffd1a73a` (the script engine of the LCD handhelds, Game & Watch, in development; fetched at its pinned revision on first conversion, adapted at build time by `retrorecomp/gamewatch_build.py`), with the retroluxury parts and bzip2 1.0.6 it carries, and Lua 5.3.6 (`lua/lua` at `75ea9ccbea7c`, unchanged) in the place of its own | zlib licence, Andre Leiradella; Lua: MIT, Lua.org, PUC-Rio; `class.lua`: MIT, André Leiradella; bzip2: its own BSD-like licence, Julian Seward | [Notices](licenses/gw-libretro.md) |
| ScummVM at `7d2709da5136` (tag v2026.4.0) with Retro-Recomp's patch `native/scummvm`, FreeType at `42608f77f207` (tag VER-2-13-3), and the audio decoders libogg v1.3.5, libvorbis v1.3.7, libFLAC 1.4.3 and libmad 0.15.1b (with Debian's two security patches): the runtime of the Adventure (ScummVM) executables, a separate program fetched and built at its pin; Retro-Recomp's MIT code only starts it and appends the player's game files to it | ScummVM and the patch: GPL-3.0-or-later (the GPL text and a written offer of the corresponding source are inside each such executable); FreeType: FreeType License; the Xiph libraries: BSD-3-Clause; libmad: GPL-2.0-or-later | [Offer and notices](licenses/scummvm.md), [GPL text](native/scummvm/LICENSE), [FreeType](licenses/freetype.md), [audio decoders](licenses/audio-decoders.md) |
| FMGEN OPM (X68000; part of the hissorii/px68k sources) | cisc's freeware terms (noncommercial distribution, notice, modifications stated) | [Original text and modifications](licenses/fmgen.md) |

Named out of courtesy, nothing of it included: the Amiga's Crunch-Mania unpacker
(`resload_Decrunch`, 1.7.6) and its Imploder unpacker (1.7.7) are Retro-Recomp's own MIT
code, written from the formats as temisu/ancient (Teemu Suutari, BSD-2-Clause) describes
them. No code of ancient is copied, so its licence places no obligation here.

Game toolchain source and test vectors are not bundled in the converter executable.
Generated games contain parts of that toolchain and the user's ROM; each one embeds the notices of the components
compiled into it (not this complete list). They are
not automatically covered by the root MIT license and are not distributed here.

## Packaged Windows converter

The Neo Geo converter profile and developer tool use
[Geolith](https://github.com/libretro/geolith-libretro/tree/2dc88e3fa72ff404213a65d6eb5bb33baa687f73)
and [lithogen](https://github.com/carmiker/lithogen/tree/ef0f9bd94e31689def44b49e0f8351e0206b622d).
Their BSD-3-Clause notices, Musashi/Z80/miniz MIT notices, YMFM/Speex notices,
dr_flac alternatives, SDL2 and UPX terms are retained in its embedded component
notice. The loader's MAME-derived layout/decryption notices remain in its source.
No cartridge and no console maker's BIOS is distributed with the converter; the
free NeoFree BIOS and emibios are bundled (table above). The private game embeds
the player's own files and, when it is made with one, that free BIOS. See [its scope](docs/NEOGEO.md).

A Neo Geo game also reuses the existing qualified 68000 decoder
and instruction semantics from the pinned GenesisRecomp/m68k-recomp-core
integration. Their applicable notices remain embedded alongside Geolith's
component notices. No proprietary BIOS is redistributed with Retro-Recomp.

| Component | Release build | Included notice |
| --- | --- | --- |
| CPython and bundled runtime components | 3.14.5; PSF and component licenses | [Full text](licenses/Python.md) |
| The window's Rust crates (winit, softbuffer, fontdue and what they use) | Cargo.lock; MIT, Apache 2.0, BSD, ISC, Zlib, Unicode-3.0 as each crate states | [Every crate's own notice](licenses/Rust-window.md) |
| Pillow and bundled image codecs | 13.0.0; MIT-CMU and component licenses | [Full text](licenses/Pillow.md) |
| PyInstaller | 6.22.3; GPLv2+ with distribution exception | [Full text and exception](licenses/PyInstaller.md) |
| PyInstaller hooks | 2026.7; component terms in the hook package | [Full text](licenses/PyInstaller-hooks.md) |
| UPX executable packer | 5.3.1; GPL with special exception for packed executables | [Full text and exception](licenses/UPX.md), [corresponding source](licenses/upx-5.3.1-src.tar.xz) |
| OpenSSL | 3.0.20; Apache 2.0 | [Full text](licenses/OpenSSL.md) |
| cryptography (multiplayer encryption), with its OpenSSL, cffi and pycparser | 50.0.2 (OpenSSL 4.0.3, cffi 2.1.1, pycparser 3.12); Apache 2.0 OR BSD-3-Clause, OpenSSL Apache 2.0, cffi MIT-0, pycparser BSD-3-Clause | [Full text](licenses/cryptography.md) |
| zlib / zlib-ng | zlib terms; CPython uses zlib-ng 2.2.4 | [zlib](licenses/zlib.md), [zlib-ng](licenses/zlib-ng.md) |

The Discord symbol on the converter's Discord button (`assets/discord-symbol-white.png`) is a trademark of Discord
Inc., taken unmodified from [Discord's brand resources](https://discord.com/branding) and used, as their guidelines
allow, only to link to the Retro-Recomp community server. It is not covered by the root MIT license.

PyInstaller's exception permits distribution of frozen applications under
their own license, subject to the application's dependencies. It does not
change those dependencies' licenses. Python and Pillow notices include the
additional components shipped with their respective distributions.

Full notice files are reproduced from the installed packages or the pinned
upstream sources and bundled inside `Retro-Recomp.exe`. The matching
[UPX source archive](https://github.com/upx/upx/releases/download/v5.3.1/upx-5.3.1-src.tar.xz)
is maintained separately in the public repository and linked from Credits.
The executable download page must also link to that archive. No ROMs, box art,
personal settings, compilation
memories or generated commercial game executables accompany this release.

## Game names fetched by the converter

When the player allows online look-ups (the « online covers » setting), the converter reads the game names of the
[libretro-database](https://github.com/libretro/libretro-database) No-Intro DATs (`metadat/no-intro/`, at the pinned commit
`5be9953e8eeb`, from raw.githubusercontent.com) to give a game a readable title from its checksums. The names are those of the
No-Intro project, and of Redump for disc machines once those are read. The repository is licensed CC BY-SA 4.0
(<https://creativecommons.org/licenses/by-sa/4.0/>), credit: libretro-database contributors; No-Intro; Redump. No file of
it is in this repository, the converter or its installers, and Retro-Recomp redistributes none: the player's own converter fetches
each DAT into the player's cache, sends nothing about the player or the games (a whole DAT per machine, matched on the PC),
and keeps only a table of names by checksum. See [BOXART.md](docs/BOXART.md#readable-titles-and-a-title-typed-when-the-search-misses).

## Machine icons

A game with no cover takes its machine's icon from
[retro-machines-icons](https://github.com/ArthurReboulSalze/retro-machines-icons), by Arthur Reboul Salze, MIT licence.
No file of the set is in this repository, the converter or its installers: the player's converter fetches the one it
needs from a pinned commit, checks it and keeps it in its cache ([BOXART.md](docs/BOXART.md#the-machines-icon-when-there-is-no-cover)).
The Android app carries the set.

## The Android app

A download of its own, beside the converter: Retro-Recomp's code (MIT), SDL2 and its Java classes (zlib; the parts of others inside it are in
[licenses/android.md](licenses/android.md)), Android's start files (BSD-2-Clause), the machines' icons (MIT) and the font of the interface in Japanese
(SIL OFL 1.1). It holds no engine of a machine and no game. About › Licences shows these texts on the phone. A game made for it embeds the notices of
the PC's game, whose engine it shares.

## Linux menu bitmap font

Linux protected cover accounts use SecretStorage. See [licenses/Linux-desktop.md](licenses/Linux-desktop.md).
The Linux converter also embeds the installed packages' complete notices in
`third-party-runtime/`, including their cryptography dependencies.

Game menus embed the printable ASCII subsets of X.Org's Misc Fixed 10x20 and
6x10 bitmaps, both released into the public domain ("Share and enjoy.").
The original notices, sources and checksums are retained in
`native/font10x20.h` and `native/font6x10.h`; games embed [this notice](licenses/misc-fixed.md).
Sources: https://sources.debian.org/src/xfonts-base/1%3A1.0.5%2Bnmu1/font-misc-misc/10x20.bdf/
and https://sources.debian.org/src/xfonts-base/1%3A1.0.5%2Bnmu1/font-misc-misc/6x10.bdf/

## Multilingual menu fonts

The interface and the Android app use renamed subsets of Noto Sans CJK; generated games contain
no Noto-derived glyphs. Copyright Adobe and Google;
SIL Open Font License 1.1. The complete notice is retained in
[licenses/Noto.md](licenses/Noto.md). Full source fonts are not bundled.

## Log font

The log and the welcome logo use RetroRecomp Mono, a subset of Share Tech Mono Regular (Copyright 2012 Carrois Type Design, Ralph du Carrois, SIL OFL 1.1),
so that they look the same on Windows and on a Linux with no monospace font. Generated games do not contain it. The licence is
retained in [licenses/ShareTechMono.md](licenses/ShareTechMono.md).
