# Upstream repositories

Retro-Recomp builds on pinned revisions of other people's repositories. This page says, at any time, which ones,
where each pin lives in the code, under which licence, what we compile from it, and where it stood at the last
review. It also holds the rules for moving a pin, the method that measures what a move would cost, and the list of
upstream work we chose to leave for later, each with the event that would bring it back.

Last full review: **29 October 2026**, against the upstream state of that day. Every pin below was read from the
code, not from a note. The tool [`tools/check_upstreams.py`](../tools/check_upstreams.py) redoes the comparison in
one command; [How to record a review](#how-to-record-a-review) says what to update after it.

## Where the list comes from

The list is declared in [`retrorecomp/upstreams.py`](../retrorecomp/upstreams.py), one entry per machine plus a
shared list (SDL, the toolchain, the independent CPU vectors). An upstream used by several machines is defined once
and appears once here, with all its machines. The revisions themselves are never copied into that file: each entry
says where the code holds its pin, and the tool and the tests read it from there. A new machine declares its
upstreams in the same change as its profile ([NEW_MACHINE.md](NEW_MACHINE.md)), and adds its rows to the two tables
below. `tests/test_upstreams.py` fails when a machine has no declaration, when a declared pin cannot be read, and
when a pin or a repository is missing from this page.

Machine ids: `sms` Master System, `gg` Game Gear, `gb` Game Boy, `gbc` Game Boy Color, `nes` NES, `md` Mega Drive, `snes` Super Nintendo,
`ng` Neo Geo, `cps1` Capcom CPS-1, `cps2` Capcom CPS-2, `x68` Sharp X68000, `pce` PC Engine, `gba` Game Boy Advance, `amiga` Commodore Amiga, `a1200` Amiga 1200, `atarist` Atari ST, `psx` PlayStation, `n64` Nintendo 64, `msx`, `msx2` and `msx2plus` the MSX family, `zxs` ZX Spectrum, `cpc` Amstrad CPC,
`sg1000` SG-1000, `coleco` ColecoVision, `pcecd` PC Engine CD, `megacd` Mega-CD, `s32x` Sega 32X, `cdi` Philips CD-i, `sys16` Sega System 16, `sys18` Sega System 18, `sys24` Sega System 24, `sys32` Sega System 32,
`xboard` and `yboard` Sega X Board and Y Board, `konami` Konami 68000, `gx400` Konami GX400, `mitchell` Mitchell, `scummvm` adventures, `gnw` LCD handhelds (in development), `saturn` Sega Saturn (experimental).

<!-- The README and the index link to this heading: keep its words, or change the links with it (check_doc_links.py). -->
## The pins

| Upstream | Machines | Pin | Full revision | Pinned in |
|---|---|---|---|---|
| [mstan/smsggrecomp](https://github.com/mstan/smsggrecomp) | sms, gg, msx, msx2, msx2plus, zxs, sg1000, coleco, cpc | `224d5bb` | `224d5bb2c150a2c295033d35dec629ef9ee42940` | `core.ENGINE_REV` |
| [mstan/z80-recomp-core](https://github.com/mstan/z80-recomp-core) (submodule) | sms, gg, md, msx, msx2, msx2plus, zxs, sg1000, coleco, cpc | `0e6606a` | `0e6606a41245d54c5fd0c3dc322ef9d6890d3923` | submodule `external/z80-recomp-core` of smsggrecomp and segagenesisrecomp |
| [arcanite24/gb-recompiled](https://github.com/arcanite24/gb-recompiled) | gb, gbc | `9150f87` | `9150f87d82fa98abcb6ea22329170463f9702eb8` | `gameboy.ENGINE_REV` |
| [mstan/nesrecomp](https://github.com/mstan/nesrecomp) | nes | `1b0c621` | `1b0c621a927db17afa9723bf456a89ad15809907` | `nes.ENGINE_REV` |
| [mstan/segagenesisrecomp](https://github.com/mstan/segagenesisrecomp) | md, ng, cps1, cps2, konami, gx400, x68, atarist, sys16, sys18, megacd, xboard, yboard, sys24 | `00c60bc` | `00c60bc855a7998f92e5614585d52bca8fffcaf2` | `engine_checkouts.REPOSITORIES['md']`; the Mega-CD has its own revision, `767e17d` (`767e17df75a7276c24ccae62229153bfd52c9cca`), submodule `external/segagenesisrecomp` of segacdrecomp |
| [mstan/m68k-recomp-core](https://github.com/mstan/m68k-recomp-core) (submodule) | md, ng, cps1, cps2, konami, gx400, x68, atarist, sys16, sys18, megacd, xboard, yboard, sys24 | `921f67b` | `921f67b1e62bf24ee0a8f2aaad0ff50cbbc4b41a` | submodule `external/m68k-recomp-core` of segagenesisrecomp; the Mega-CD has its own revision, `6326f4f` (`6326f4f70d9f3b144fa9d39786da61f87c3ed172`), the submodule of that segagenesisrecomp; the CD-i only read `e6673d7` (`e6673d7c1ae80c6d15a3367988fa41b8e7989ae8`, `cdi_static.OS9_RULES_REV`) |
| [mstan/segacdrecomp](https://github.com/mstan/segacdrecomp) | megacd | `73c9508` | `73c9508cf2fa21a5c7f7c9270bdc65bcb329d7c8` | `megacd_engine.SEGACD_REV` |
| [RetroPortingToolKit/rbengine](https://github.com/RetroPortingToolKit/rbengine) (submodule) | md | `2a03e73` | `2a03e73693acee0fb78076ea058642c931bef12e` | submodule `external/rbengine` of segagenesisrecomp |
| [RetroPortingToolKit/snesrecomp](https://github.com/RetroPortingToolKit/snesrecomp) | snes | `fb8cf15` | `fb8cf15d9296c59e7653e495ef38c9136546e9c1` | `engine_checkouts.REPOSITORIES['snes']` |
| [libretro/geolith-libretro](https://github.com/libretro/geolith-libretro) | ng, cps1, cps2, konami, gx400, mitchell, x68, sys16, sys18, sys32, megacd, xboard, yboard, sys24 | `2dc88e3` | `2dc88e3fa72ff404213a65d6eb5bb33baa687f73` | `neogeo_build.GEOLITH_REV` |
| [carmiker/lithogen](https://github.com/carmiker/lithogen) | ng | `ef0f9bd` | `ef0f9bd94e31689def44b49e0f8351e0206b622d` | `neogeo_build.LITHOGEN_REV` (also `neogeo_catalogue.LOADER`) |
| [aaronsgiles/ymfm](https://github.com/aaronsgiles/ymfm) | cps1, cps2, konami, gx400, mitchell, sys16, sys18, sys32, xboard, yboard, sys24 | `81aec25` | `81aec25ccbb98f4873a255f7551ac4dadac59b4a` | `cps1_build.YMFM_REVISION` (also `ym_opm.REVISION`, `ym_opn.REVISION`) |
| [mamedev/mame](https://github.com/mamedev/mame) | cps1, cps2, konami, gx400, mitchell, sys16, sys18, xboard, yboard, sys24; sys32, s32x and cdtv (each its own pin, keys `mame-sys32`, `mame-s32x` and `mame-cdtv`) | `61a2229` (cps1, cps2, konami, gx400, mitchell, sys16, sys18, xboard, yboard, sys24); `c73201e` (sys32, s32x); `e26608f` (cdtv) | `61a222977fd29f22ce11fbea3f7c290fd7ced091` (cps1, cps2, konami, gx400, mitchell, sys16, sys18, xboard, yboard, sys24); `c73201ecb503da24faa6b3492e4353b9765da9d6` (sys32, s32x); `e26608f19f9c8bf268453f40ec58982c82cb5cdc` (cdtv) | `cps1_catalogue.MAME_REVISION` (also `tools/mame_driver_parse.MAME_REVISION`, `cps2_catalogue.MAME_REVISION`, `konami_catalogue.MAME_REVISION`, `gx400_catalogue.MAME_REVISION`, `mitchell_catalogue.MAME_REVISION`, `sys16_catalogue.MAME_REVISION`, `xboard_catalogue.MAME_REVISION`, `yboard_catalogue.MAME_REVISION`, `sys24_catalogue.MAME_REVISION`); `sys32_catalogue.MAME_REVISION`, `s32x_board.MAME_REVISION`; `amiga_cd32_build.MAME_REVISION`. The System 32 picture also carries two later commits as our own port (`2ff302b`, `3fbae46`, [SYSTEM32.md](SYSTEM32.md)) |
| [hissorii/px68k](https://github.com/hissorii/px68k) | x68 | `74ddbb3` | `74ddbb37b4e12b77362a4e12f28ceb5aaa593684` | `tools/x68000_reference.HISSORII_REV` (also `tools/x68000_base74.COMMIT`) |
| [libretro/px68k-libretro](https://github.com/libretro/px68k-libretro) | x68 | `0ad84d7` | `0ad84d7058a12b7db4f7f7a906e87fad4e2f26f6` | `tools/x68000_reference.PX68K_REV` (also `native/x68000_machine/provenance.json`) |
| [rages4calm/pcenginerecomp](https://github.com/rages4calm/pcenginerecomp) | pce, pcecd | `14098c9` | `14098c985384279071380d918e88fa304d33ee62` | `pce_conversion.ENGINE_REV` |
| [rtissera/libchdr](https://github.com/rtissera/libchdr) | pcecd; cdi, megacd, cd32, cdtv and saturn (the zstd and FLAC decoders it bundles) | `47d7941` | `47d794151b2b64f6aba60304e6480f4f5a2bc24b` | `pcecd_build.LIBCHDR_REV` |
| [vs-sr-dev/cdipc](https://github.com/vs-sr-dev/cdipc) | cdi | `e1f57c9` | `e1f57c9d40fa52ea97e05ef66d17086137ae92fa` | `cdi_engine.ENGINE_REV` |
| [mstan/saturnllr](https://github.com/mstan/saturnllr) | saturn | `25be3b4` | `25be3b46c9a4c1996131b0d773fa4daa3df7c2ec` | `saturn_engine.ENGINE_COMMIT` |
| [mstan/sh2-recomp-core](https://github.com/mstan/sh2-recomp-core) | s32x | `2b2c7f9` | `2b2c7f9e3fe54989bad02cefe4d2115bb7b59df9` | `sh2_core.REVISION` |
| [ares-emulator/ares](https://github.com/ares-emulator/ares) | s32x | `1875ec6` | `1875ec6ec4942e162b1ac84ed482dc8d960ed69f` | `s32x_board.ARES_REVISION` |
| [YuutaTsubasa/ChaotixRecompiled](https://github.com/YuutaTsubasa/ChaotixRecompiled) | s32x | `cddc873` | `cddc8737e91f2bca2ea76b9940ae44f344b72dc9` | `s32x_board.CHAOTIX_REVISION` |
| [mstan/gbarecomp](https://github.com/mstan/gbarecomp) | gba | `c1a5fda` | `c1a5fda36fb41c2fcba6c901692006ac69d50555` | `gba_conversion.ENGINE_REV` |
| [mstan/arm-recomp-core](https://github.com/mstan/arm-recomp-core) (submodule) | gba | `63dd32d` | `63dd32dd210a8bf18bbd11933393a7b87f9b3bf6` | submodule `external/arm-recomp-core` of gbarecomp |
| [coolbho3k/emibios](https://github.com/coolbho3k/emibios) | gba | `0.2.2` (release of 25 November 2026) | `32fe90ff9b9c2c0c47147abe6401ccafe2c18a4b` | `gba_emibios.VERSION` (also the SHA-256 of the file and of its source, both in `assets/emibios/`) |
| [dirkwhoffmann/vAmiga](https://github.com/dirkwhoffmann/vAmiga) | amiga, a1200, cd32, cdtv | `6b213ea` (v5.1) | `6b213ea37db742cba9c1837c350e928b500df34a` | `amiga_vamiga.VAMIGA_REV` |
| [ilehtoranta/CopperScreen](https://github.com/ilehtoranta/CopperScreen) | cd32, cdtv | `6387b16` | `6387b164f97dc8935fe48cf42c1f1b57ec64cc8b` | `amiga_cd32_build.COPPERSCREEN_REV` |
| [dirkwhoffmann/virtualc64](https://github.com/dirkwhoffmann/virtualc64) | c64 | `0e724e1` | `0e724e1ccf7610ad4bf363d2ea9549f3e9671b02` | `c64_core.REVISION` |
| [hatari/hatari](https://github.com/hatari/hatari) | atarist | `36a8acf` | `36a8acf02bb3f08749d1a4db165f85328e60793b` | `atarist_hatari.HATARI_REV` |
| [libretro/mupen64plus-libretro-nx](https://github.com/libretro/mupen64plus-libretro-nx) | n64 | `15bada8` | `15bada85906593376e8fd697f1b0b3af3a20f512` | `n64_core.CORE_REV` |
| [emutos/emutos](https://github.com/emutos/emutos) | atarist | `978e375` (tag `VERSION_1_4`, release 1.4) | `978e37569bff95841e42675d11fcc6799aad8483` | `atarist_emutos.RELEASE_REV` |
| [libretro/beetle-psx-libretro](https://github.com/libretro/beetle-psx-libretro) | psx | `b76bfc5` | `b76bfc5f3ea1e4894aa4dda5682cb3326d977921` | `psx_beetle.BEETLE_REV` |
| [RetroPortingToolKit/psxrecomp](https://github.com/RetroPortingToolKit/psxrecomp) | psx (second core, experimental) | `a7a8041` | `a7a8041eb18f6962dadd0dc36c76561c0d74777d` | `psxr_engine.PSXRECOMP_REV` |
| [KhronosGroup/Vulkan-Headers](https://github.com/KhronosGroup/Vulkan-Headers) | psx | `88487f6` (tag `v1.4.368`) | `88487f687f3100ebe1d3559a8a34d971ee85b977` | `psx_beetle.VULKAN_HEADERS_REV` |
| [cbios/cbios](https://sourceforge.net/projects/cbios/) (SourceForge) | msx, msx2, msx2plus | `0.29a` (release 0.29a) | `0.29a` | `msx_cbios.VERSION` (also the archive's SHA-256 in `msx_cbios.ARCHIVE`) |
| [digital-sound-antiques/emu2413](https://github.com/digital-sound-antiques/emu2413) | msx, msx2, msx2plus | `cfcf038` (v1.7.1) | `cfcf0386c8bc1eba283cd032c5e27e75ee10d94d` | `native/msx_machine/emu2413/revision.json` (`commit`, and the files' SHA-256) |
| [fuse-emulator/fuse](https://github.com/fuse-emulator/fuse) (its `roms/` folder only) | zxs | `089eadf` | `089eadf7c175c54a37ff66843479235a845890fd` | `zxs_roms.SOURCE_COMMIT` (also each ROM's size and SHA-256 in `zxs_roms.FILES`) |
| [ColinPitrat/caprice32](https://github.com/ColinPitrat/caprice32) (its `rom/` folder only) | cpc | `276658a` | `276658ae9a9e40fc899987e69c3f5653ece37693` | `cpc_roms.SOURCE_COMMIT` (also each ROM's size, Git blob SHA-1 and SHA-256 in `cpc_roms.FILES`) |
| [libsdl-org/SDL](https://github.com/libsdl-org/SDL) | all | `5d24957` (release 2.32.10) | `5d249570393f7a37e037abf22cd6012a4cc56a71` | `core.SDL_REV` |
| [mstorsjo/llvm-mingw](https://github.com/mstorsjo/llvm-mingw) | all (Windows build) | `20261006` | `20261006` | `toolchain.LLVM_MINGW_VERSION` |
| [prebuilts/ndk](https://android.googlesource.com/platform/prebuilts/ndk) (Android) | sms, gg, sg1000, coleco, zxs, cpc, msx, msx2, gb, gbc, nes, pce (Android app) | `28c` (tag `ndk-r28c`) | `28c` | `android_kit.NDK_VERSION` (also each repository's commit in `arm64/android/fetch_kit.sh`) |
| [Kitware/CMake](https://github.com/Kitware/CMake) | all (Windows build) | `4.4.4` | `4.4.4` | `toolchain.CMAKE_VERSION` |
| [ninja-build/ninja](https://github.com/ninja-build/ninja) | all (Windows build) | `1.13.2` | `1.13.2` | `toolchain.NINJA_VERSION` |
| [ccache/ccache](https://github.com/ccache/ccache) | all (Windows build) | `4.14.3` | `4.14.3` | `object_store.CCACHE_VERSION` |
| [upx/upx](https://github.com/upx/upx) | all | `5.3.1` | `5.3.1` | `packing.UPX_VERSION` |
| [SingleStepTests/z80](https://github.com/SingleStepTests/z80) | sms, gg, md, msx, msx2, msx2plus, sg1000, coleco | `ebe1875` | `ebe1875d48f374bcfd4b505d8eb8ee751568b5f7` | `tools/fetch_z80_vectors.REVISION` |
| [SingleStepTests/65816](https://github.com/SingleStepTests/65816) | snes | `307c63f` | `307c63f5673c8c6b861c52f71ddb89212a227480` | `tools/fetch_snes_vectors.REVISION_65816` |
| [SingleStepTests/spc700](https://github.com/SingleStepTests/spc700) | snes | `67d15f4` | `67d15f492b2740964abd4efd1229e0ec9c342228` | `tools/fetch_snes_vectors.REVISION_SPC700` |
| [SingleStepTests/sm83](https://github.com/SingleStepTests/sm83) | gb, gbc | `f9c3021` | `f9c30210245dd691661db39f5ace022c465ecc2f` | `tools/fetch_sm83_vectors.REVISION` |
| [SingleStepTests/huc6280](https://github.com/SingleStepTests/huc6280) | pce | `4ce378e` | `4ce378e04e243437e6f74dfe76c3cb7c70e45bf1` | `tools/fetch_huc6280_vectors.REVISION` |
| [SingleStepTests/m68000](https://github.com/SingleStepTests/m68000) | md | `64b2531` | `64b253116a3de04aaac4346c43680960dc9b67e5` | `tests/fixtures/md-prefetch/cases.json` (also `tests/fixtures/md-exceptions/cases.json`) |
| [libretro/gw-libretro](https://github.com/libretro/gw-libretro) | gnw | `864cffd` | `864cffd1a73acfecc79c9e9daec9f45d71b44efd` | `gamewatch_build.ENGINE_REV` |
| [lua/lua](https://github.com/lua/lua) | gnw | `75ea9cc` (tag `v5.3.6`) | `75ea9ccbea7c4886f30da147fb67b693b2624c26` | `gamewatch_build.LUA_REV` |
| [scummvm/scummvm](https://github.com/scummvm/scummvm) | scummvm | `7d2709d` (tag v2026.4.0) | `7d2709da5136866589f7602f5f5a7b17de03420e` | `scummvm_build.SCUMMVM_REV` |
| [freetype/freetype](https://github.com/freetype/freetype) | scummvm | `42608f7` (tag VER-2-13-3) | `42608f77f20749dd6ddc9e0536788eaad70ea4b5` | `scummvm_build.FREETYPE_REV` |
| [xiph/ogg](https://github.com/xiph/ogg) | scummvm | `e1774cd` (tag v1.3.5) | `e1774cd77f471443541596e09078e78fdc342e4f` | `scummvm_build.OGG_REV` |
| [xiph/vorbis](https://github.com/xiph/vorbis) | scummvm | `0657aee` (tag v1.3.7) | `0657aee69dec8508a0011f47f3b69d7538e9d262` | `scummvm_build.VORBIS_REV` |
| [xiph/flac](https://github.com/xiph/flac) | scummvm | `28e4f05` (tag 1.4.3) | `28e4f0528c76b296c561e922ba67d43751990599` | `scummvm_build.FLAC_REV` (also `disc_encoder.FLAC_REV`, the encoder of a CD-i or Mega-CD disc, in no game) |
| [mad/libmad](https://sourceforge.net/projects/mad/) (SourceForge) | scummvm | `0.15.1b` (release 0.15.1b) | `0.15.1b` | `scummvm_build.LIBMAD_VERSION` (also the tarball's SHA-256 in `scummvm_build.LIBMAD_SHA256`) |

The three submodule pins are not in our code: they are recorded by the pinned tree of their parent. The tool reads
them with `git ls-tree` on the pinned checkout under `.deps` when it is there, and asks GitHub for the parent's
tree otherwise. SDL is followed on its `release-2.32.x` branch, because the pin is a release commit and the
`SDL2` branch does not contain it.
The games look for gamepads on a second thread while the window opens (`native/hostkit/shell/rrhk_main.c`), which rests on how
this release starts its parts: read `SDL_hints.c` and `SDL.c` again at each SDL pin.

<!-- The README and the index link to this heading: keep its words, or change the links with it (check_doc_links.py). -->
## Role, licence, what we compile, and the last review

Licence summaries are those of [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md), which stays the authority.
"Ahead" counts upstream commits after our pin on the branch named in the first command of the next section.

| Upstream | Role | Licence | What we compile or use | Review of 29 Oct 2026 |
|---|---|---|---|---|
| [mstan/smsggrecomp](https://github.com/mstan/smsggrecomp) | Z80 recompiler and runner (Master System, Game Gear) | No licence declared; noncommercial permission reported by the project owner | Recompiler (rebuilt with our patches) and runner glue | 1 ahead. Its change (direct calls to paged addresses) is carried as our patch in 1.6.3. Keep the pin. |
| [mstan/z80-recomp-core](https://github.com/mstan/z80-recomp-core) | Z80 decoder and runtime headers | PolyForm Noncommercial 1.0.0 at the pin; MIT on the author's own contributions since 27 November 2026 ([grant](#the-mit-grant-of-27-november-2026)) | Shared Z80 headers and sources used by the SMS/GG and Mega Drive engines | Identical to `main` (a side branch exists for a CD bus). Keep. |
| [arcanite24/gb-recompiled](https://github.com/arcanite24/gb-recompiled) | Game Boy recompiler and generated runtime | MIT | Compiler and runtime | Identical. Keep. |
| [mstan/nesrecomp](https://github.com/mstan/nesrecomp) | NES recompiler and cycle runtime | PolyForm Noncommercial 1.0.0 | Compiler and the cycle runtime (with its vendored emu2413) | 122 ahead. Nothing needed now; candidates in "Deferred". Keep. |
| [mstan/segagenesisrecomp](https://github.com/mstan/segagenesisrecomp) | Mega Drive recompiler and runner; source of the 68000 instruction bodies of four machines | PolyForm Noncommercial 1.0.0 plus retained vendor licences | Recompiler, `runner/`, `m68k_interp.c` (adapted by `m68000.adapt_semantics`); the CD code is not used | 106 ahead. A bump breaks 6 anchors. A 68000 fix is carried as our patch in 1.6.3. Keep. |
| [mstan/m68k-recomp-core](https://github.com/mstan/m68k-recomp-core) | 68000 decoder | PolyForm Noncommercial 1.0.0; MIT on the author's own contributions only since 27 November 2026 ([grant](#the-mit-grant-of-27-november-2026)) | `common/m68k_decoder.h`, read by four generators | 11 ahead; a stricter decode validator, not shown to matter for us. Keep. |
| [mstan/segacdrecomp](https://github.com/mstan/segacdrecomp) | Mega-CD devices, the scheduler of the two 68000 and the interpreter; the Genesis engine and the 68000 core it pins are submodules of it | PolyForm Noncommercial 1.0.0, with the ISC notice of ares | `runner/cd`, adapted by `megacd_engine.py`; not its standalone runner, its machine file, its disc archive nor its BIOS services |
| [RetroPortingToolKit/rbengine](https://github.com/RetroPortingToolKit/rbengine) | Rollback engine, submodule of the Mega Drive engine | MIT | Nothing: initialised with the checkout, linked only by upstream's own tests | Identical. Keep. |
| [RetroPortingToolKit/snesrecomp](https://github.com/RetroPortingToolKit/snesrecomp) | Super Nintendo interpreter and runner | PolyForm Noncommercial 1.0.0 plus MIT/ISC and other vendor licences | The 65816 interpreter, SPC700/DSP core and `runner/`; not the analyser | Bumped on 4 November 2026 (release 1.6.8) from `a00df26` to `fb8cf15`, the tip of `main` that day: 275 commits, 20 of 20 adapters apply ([the bump](#super-nintendo-the-pin-of-168)). 65816 timing fixes are carried as our patches. Checked 29 October 2026: hardware NMI/IRQ entry does not need upstream's `interp816_doInterrupt` (reached only through the SA-1 core, which Retro-Recomp refuses). The adapter's entry `rr_snes_cpu_interrupt` (since 1.0.0) stacks the bank only in native mode, charges 7 cycles in emulation mode and 8 in native, and takes `$FFFA/$FFFE` in emulation mode, `$FFEA/$FFEE` in native (`native/snes_bus_checks.c`, both modes). |
| [libretro/geolith-libretro](https://github.com/libretro/geolith-libretro) | Neo Geo hardware runtime; its Musashi 68000 is the reference CPU of Neo Geo, CPS-1 and X68000 | BSD-3-Clause | Machine, video and audio sources, `src/m68k` | Identical. Keep. |
| [carmiker/lithogen](https://github.com/carmiker/lithogen) | Neo Geo cartridge layout knowledge | BSD-3-Clause | The loader behind our ROM-free layout catalogue | Identical. Keep. |
| [aaronsgiles/ymfm](https://github.com/aaronsgiles/ymfm) | YM2151 emulation for CPS-1, YM3438 for the Sega arcade boards, YM2413 for Mitchell's | BSD-3-Clause | `ymfm.h`, `ymfm_fm.h`, `ymfm_fm.ipp`, `ymfm_opm.h`, `ymfm_opm.cpp`; `ymfm_opn`, `ymfm_ssg` and `ymfm_adpcm` for the YM3438; `ymfm_opl`, `ymfm_adpcm` and `ymfm_pcm` for the YM2413 | Identical. Keep. |
| [mamedev/mame](https://github.com/mamedev/mame) | CPS-1 board data, Kabuki keys, QSound and EEPROM models and OKI MSM6295 reference; Sega System 32 board data and NEC V60 core; the CD drive and port chip of the Commodore CDTV | BSD-3-Clause | No code is built from a checkout: the ROM-free catalogue, the Kabuki decryption of the CPS-1.5 sound CPU (`kabuki.cpp`, four numbers per game family and the algorithm; checked against MAME 0.289 byte for byte), the high-level QSound model (`qsoundhle.cpp`), the 93C46 EEPROM (`eepromser.cpp`, `eeprom.cpp`) and the OKI model are adapted from the driver | No change to the CPS-1 driver files, `cps1_v.cpp`, `cps1.h`, `kabuki.cpp`, `qsoundhle.cpp`, the EEPROM files or the OKI model since the pin (the rest of the repository moves daily and is not followed). Keep. |
| [hissorii/px68k](https://github.com/hissorii/px68k) | X68000 machine base, inactive since 2014 | Kenjo noncommercial terms, BSD-2-Clause (NONAKA), FMGEN freeware terms | Device sources (`x68k/`, `fmgen/`, line composition) adapted by `tools/x68000_base74.py` | Identical. Keep. |
| [libretro/px68k-libretro](https://github.com/libretro/px68k-libretro) | X68000 libretro port, private comparison mode only | GPL-2.0 | Nothing is compiled or shipped | 23 ahead. Reviewed on 29 October 2026 from the public pull-request texts only (no code read): two fixes carried as our own patches in 1.6.5, one not adopted ("Deferred"). Keep. |
| [rages4calm/pcenginerecomp](https://github.com/rages4calm/pcenginerecomp) | PC Engine HuC6280 recompiler and C++ runtime (PC Engine since 1.6.9; PC Engine CD) | MIT, with the BSD MAME opcode notice and the MIT PCECD_seek notice it carries ([pcenginerecomp.md](../licenses/pcenginerecomp.md)) | The Python analysis and emitter and the C++ `pce-runtime`, fetched at the pin when a conversion needs them (no copy in this repository) | Pinned 5 November 2026 after the engine gate ([PC_ENGINE.md](PC_ENGINE.md)): no release or tag upstream, so the pin is a commit; runtime ABI 29; every ABI change means re-emitting, rebuilding and requalifying. Reviewed 8 November 2026: head `45c243b` adds only tests and documents (our HuC6280 vector adapter, merged as their #6), no runtime change, so the pin stays. **Bumped 9 November 2026** from `81b5c23` to `6bb848e` (29 commits, 21 without the merges, ABI still 29), the owner's decision, for its larger capture format, because Street Fighter II' CE needs more than the 65,536 identities of the ordinary one (their #11, #12), and for its input for declared roots, how a player receives paths without an invented capture (their #13, #15). What touches the runtime or the emitter beyond that format: an opt-in software bus-event observer (`bus_trace`, their `7801f68`), called from `Bus::read`, `Bus::write` and the block transfers, with instruction fetches going through a new `Bus::fetch_code` of the same guest semantics, in the interpreter and in emitted block transfers. No host of ours enables it. It adds a check on those paths, so it is declared as a hot-path change for the speed measure. The last three commits (`379db44`, `0f1e564`, merge `6bb848e`) touch the Python side only (declarations, emitter, catalogue, preparation): no runtime file. The rest is tests, documents and tools: vector and bus qualification, CHD coverage, preparation of consumers, histories. **Bumped 28 November 2026** from `6bb848e` to `14098c9` (111 commits, ABI still 29), the owner's decision after a trial ([PC_ENGINE.md](PC_ENGINE.md)): his `shared` emission layout (the Street Fighter II board's module builds in under a minute instead of eleven, same instructions) and his static discovery of code from observed entry points. The captures, histories, declared roots and runtime headers did not change; the runtime gained the disc-origin observer of his developer hosts, which our patch 8 takes out of the game's bus (+1 to +3 % of the frame with it). Our six patched files are checked against the new originals; the four of 1.9.0 did not change. |
| [rtissera/libchdr](https://github.com/rtissera/libchdr) | CHD disc image reader, for the PC Engine CD | BSD-3-Clause, with its bundled LZMA SDK (public domain), miniz (MIT), zstd (BSD-3-Clause) and dr_flac (public domain or MIT-0) | The library, linked into a PC Engine CD game instead of being loaded as a DLL by path as the pinned engine does; compiled into each PC Engine CD game. The same revision the engine pins for its CHD reading | Identical on master (21 November 2026). Keep. |
| [vs-sr-dev/cdipc](https://github.com/vs-sr-dev/cdipc) | Philips CD-i machine, a Mono-I player | MIT ([cdipc.md](../licenses/cdipc.md)) | The machine files of `src/`, adapted at build time by `retrorecomp/cdi_engine.py`; not its disc containers and decoders, its window, its serial port, its Digital Video cartridge and its MPEG decoders | Pinned on 2 December 2026 at the head of its default branch (8 Nov); its public history is one week long (2 to 8 November 2026), so we expect to carry our own fixes. Nothing was offered upstream. |
| [mstan/saturnllr](https://github.com/mstan/saturnllr) | Sega Saturn machine (experimental) | PolyForm Noncommercial 1.0.0 (its `LICENSE` and `LICENSING.md`, 12 December 2026); used with its author's written permission of 30 December 2026 ([text](../licenses/psxrecomp-saturnllr-permission.md)). Two submodules since 25be3b4 (20 December 2026), MIT: recomp-presentation-core (its PNG writer is compiled into the game, for the check run's pictures) and recomp-audio-core (configured, not built) | The whole machine, staged per conversion with our patches, cloned at the pin when a conversion needs it | Thirty-nine patches in `native/saturn_machine/patches`: 01 to 03 are our open pull requests saturnllr#10, #11 and #15, 05 is sh2-recomp-core#7, and 04 holds what only the converter needs (the player shell's hand-over, code images taken from a given field, the full list of missed places, the smallest boot program). 06 to 10 were found on Power Slave and Sega Rally and are not offered yet: the video state the firmware leaves, a drawing list that goes on past words the chip cannot draw, a processor waiting for a running SCU DMA, a picture change or an erase asked for just after the field began, the drawing time of lines outside the screen with pre-clipping, a manual SCU DMA start that ran every enabled level. 11 writes out the sound drivers and DSP programs a run goes through, for the build. 12 lets the host make the rows of the picture on several threads (the same picture). 13 enlarges the tables a preparation run records its calls in. 14 keeps the stacks of the native processors and the modules refused in a field, instead of making and hashing them again at each way back from the interpreter. 17 ends a slice of native code at an event the program has just made, and gives the pad chip its real delay in native code (Power Slave, Street Fighter Alpha 2). 18 reads the table of a turned background in the colour memory, as Quake lays it out. 19 is the conversion's proof: while a game runs, stretches of its native code are run again by the interpreter from the same registers and memory, with the same answers from the devices, and everything must come out the same. 20 makes a processor that sets up an SCU copy wait for the one still running (Power Slave lost 360 copies in the slow reference machine; a game's native build copies at once and was never wrong). 22 changes the native processors' stacks on Linux in a few instructions instead of handing over to another thread, with its own test (`tests/function_fiber.c`). 23 starts more discs: stacks anywhere above the Initial Program (Panzer Dragoon II Zwei), the whole first file when its header asks for less (Virtua Fighter Remix), two more ROM services the firmware leaves (seen in MAME 0.289), the user break controller kept (never arming a break). 24 lets a disc start through the firmware (`"boot": "firmware"` in the title), for a program that relies on what the firmware's own boot sets up, with the console past its first setup: a blank backup device formatted and the clock set, as the firmware itself does on its language and clock screens (never over someone's own backup contents). 25 keeps the sound chip's timers counting past FFh to 00h, flagging each time they reach FFh, as Panzer Dragoon II's sound driver needs (it clears the flags after starting timer A and reloads it only once it has seen the flag; the game then plays its whole intro as in MAME 0.289). 26 makes the console's area code a build choice (`SATURNLLR_SMPC_AREA`: 4 North America, the default, or 1 Japan), for the Japanese discs. 27 stops the run when a device refuses a copy by the processor's own DMA controller, as it does for the same write by an instruction (Radiant Silvergun copies a double-interlaced picture mode to the video chip that way: the converter now names it instead of making a black game). 28 draws the high-resolution and interlaced pictures: 640 and 704 dots, 448 and 480 lines (the double-density fields woven from the shown VDP1 buffer and the one kept at the last change), and the VDP1's 8-bit dots with the sprite types that read them (Sonic Jam, Virtual On, Virtua Fighter Remix and Radiant Silvergun use them; the GPU path still refuses them). 29 lets a sound slot play from the zero source (silence through its loop), which Sega Rally's attract keys on once its sound timers go on past FFh (25). 30 gives the SH-2's DMA controller its 16-byte units (four long reads, then four long writes, counted in longs), which Radiant Silvergun's copies use: refused before, they left the controller stopped with no message. 31 and 32 initialize the SH-2's free-running timer, DMA control registers and serial unit in standby (SH7604 manual, table 14.3): a capture from before a clock change no longer comes back as an endless interrupt; the noise source stays refused. 33 keeps the VDP1's erase area across a clock change, as Street Fighter Alpha 2 counts on (its moving things left trails); 34 and 35 draw the VDP2's vertical cell scroll (that game's opening movie), to the VDP2 manual's rules for high resolution and mosaic. 33 and 34 were written by an author kept away from GPL emulators, from the game, MAME 0.289 run as a program and three of its files under BSD-3-Clause; no code of MAME is in them. 36 makes an SH-2 that signals the other one (the capture input of its timer) wait inside that instruction until the other has looked at the signal, for one turn's length (256 clocks) at most, and keeps one that waits for a signal, in a loop or asleep, within 16 clocks of the sender: Radiant Silvergun empties its list of work and fills it again 182 clocks later with a signal each time, the second processor saw only the last one and the picture stayed black. Its own test (`tests/signal.c`, with a small SH-2 program compiled by the engine's generator) also holds that no pair of signals stops time, that a quick state goes on as the game did, and that rewritten code is left at the right instruction. 37 moves the VDP1's change of field, in every mode, to the first horizontal blank after the vertical one, taken from the raster (VDP1 User's Manual ST-013-R3, 4.2; the place inside the line is our reading): Radiant Silvergun reads in the interrupt before it whether its drawing is over; a drawing the program asks for in that first line begins at a change that is due (Power Slave), an assumption, counted in the conversion's report. 38 answers 0 to a processor's read of the SH7604's reserved area (H'80000000 to H'BFFFFFFF, its manual's table 7.3) and counts it, where the game stopped before; the 0 is an assumption. 39 lets the player shell give the engine its disc and its BIOS from inside the executable. 40 makes the head of every loop that lasts (one that calls, or that nothing leaves) a way back from the interpreter to native code. 41 has the interpreter run a function without a native body while the native functions that called it wait, where their frames were dropped before; its own test (`tests/callee.c`) holds that a call is made once, whatever a quick state or a write over code does between its end and its caller's next turn. 42 compiles every case of a program's `switch` whose table has a bound the build can read. When upstream merges one, move the pin past it and drop its patch. No GPL code joins (the engine links none, its `LICENSING.md`). |
| [mstan/m68k-recomp-core](https://github.com/mstan/m68k-recomp-core) (read only) | CD-i: four OS-9 rules of the search for code | MIT at that revision for the files read ([notice](../licenses/m68k-recomp-core-scc68070.md)) | Nothing: the rules are written again in `retrorecomp/cdi_static.py` | Read on 2 December 2026 at the head of its default branch. No file is fetched. The comparison that chose the rules is in [CDI.md](CDI.md#5-the-native-code). |
| [mstan/sh2-recomp-core](https://github.com/mstan/sh2-recomp-core) | SH-2 of the Sega 32X: decoder, operations, interpreter, the models of the SH7604 cache and on-chip registers | MIT ([sh2-recomp-core.md](../licenses/sh2-recomp-core.md)) | Twenty-one files fetched at the pin and adapted at build time by `retrorecomp/sh2_core.py`; not its code generators | Pinned on 2 December 2026 at the head of `main` (28 November). Our edits add five instructions it does not decode (`CMP/STR`, `ADDV`, `SUBV`, `NEGC`, `TRAPA`), the entry of an exception, the `MACH` bit of an overflowing `MAC.W` and a retried `RTE`. The author is refactoring it: no bump without a review. |
| [ares-emulator/ares](https://github.com/ares-emulator/ares) | Sega 32X adapter: the registers, the video chip and the PWM our board follows | ISC ([s32x-machine.md](../licenses/s32x-machine.md)) | Nothing: `native/s32x_machine/s32x_board.c` is written here after `ares/md/m32x` | Read on 2 December 2026 at the pin. On 13 December, at the same pin, `mia/medium/mega-32x.cpp` for what two kinds of header do not say: which serial memory NBA Jam Tournament Edition (24C04) and NFL Quarterback Club (24C02) have and on which lines, and that Shadow Squadron is for two regions (`retrorecomp/s32x.py`). Keep. |
| [YuutaTsubasa/ChaotixRecompiled](https://github.com/YuutaTsubasa/ChaotixRecompiled) | Sega 32X: what the boot of the adapter leaves | MIT ([s32x-machine.md](../licenses/s32x-machine.md)) | Nothing: `retrorecomp/s32x_board.py` is written here after its description | Read on 2 December 2026 at the pin. Keep. |
| [mstan/gbarecomp](https://github.com/mstan/gbarecomp) | Game Boy Advance recompiler and machine runtime | PolyForm Noncommercial 1.0.0 plus two MPL-2.0 files (`bios_hle.*`, derived from mGBA) | The recompiler and the machine runtime; the netplay, mod, upscaling and launcher parts are not used. The two MPL-2.0 files are compiled with the runtime and linked into each game; their high-level BIOS mode is never turned on | Pinned on 5 November 2026 at the head of `main` (31 Oct); read, built with our toolchain and run headless in a development trial, never copied here. The author's permission is held by the maintainer. Upstream's `main` (read 27 November 2026) has a third MPL-2.0 file in the runtime, `src/runtime/bios_interrupt_hle.cpp`, absent at the pin: a bump reads and declares it. |
| [mstan/arm-recomp-core](https://github.com/mstan/arm-recomp-core) | ARM and Thumb decoder, IR, interpreter and C emitter, submodule of the Game Boy Advance engine | MIT | The decoder, the IR, the reference interpreter and the ARMv4T emitter, at the revision the engine records (not the head of this repository) | The engine records `63dd32d`; the head of `master` is newer. On 27 November 2026 the recorded revision was on a release branch only ([orphaned pins](#orphaned-pins)). Keep the engine's own revision. |
| [coolbho3k/emibios](https://github.com/coolbho3k/emibios) | Game Boy Advance BIOS of a game when the player does not choose their own | LGPL-3.0-or-later ([emibios.md](../licenses/emibios.md)) | The BIOS file of the release, unchanged, and its source without one file of its test ROM, both in this repository and in each game made with it, whose code is translated like the cartridge's | Pinned 30 December 2026 (release 0.2.2 of 25 November 2026). A new release: replace the two files and the names in `retrorecomp/gba_emibios.py`, find its own entries for `gba_bios.RESUMED` by running it, and run its test ROM with both BIOSes. |
| [dirkwhoffmann/vAmiga](https://github.com/dirkwhoffmann/vAmiga) | Amiga machine (custom chips, CIAs, floppy) and its 68000 core Moira, for the Commodore Amiga | MPL-2.0 per file (`Core/`); Moira (inside it) MIT; the application (not used) GPL-3.0 or later | `Core/` only, copied into a build folder and adapted at build time by `retrorecomp/amiga_vamiga.py`; our changes to MPL-2.0 files stay MPL-2.0 ([licenses/vamiga.md](../licenses/vamiga.md)) | Pinned on 5 November 2026 for the Amiga's engine gate; moved to v5.1 (`6b213ea`) on 28 November 2026, whose release holds our four pull requests (#1036 to #1039), so two carried fixes are dropped ([below](#commodore-amiga-a-picture-fix-carried-on-vamiga-177-merged-upstream)). Keep. |
| [ilehtoranta/CopperScreen](https://github.com/ilehtoranta/CopperScreen) | The Akiko chip and the CD drive of the Amiga CD32 | MIT; its author names WinUAE (GPL-2.0) as his reference for the chip ([notice](../licenses/copperscreen.md)) | Nothing is compiled: `native/amiga_cd32/akiko.cpp` and the travel times of `cd_board.h` are rewritten from three files | Pinned on 22 December 2026, with the machine |
| [dirkwhoffmann/virtualc64](https://github.com/dirkwhoffmann/virtualc64) | Commodore 64 machine (VIC-II, the CIAs, the 1541 drive with its own 6502, the CPU Peddle and the sound chip reSID), for the Commodore 64 | MPL-2.0 per file (some offer GPL-3.0-or-later as a choice; the MPL-2.0 is taken); Peddle MIT; reSID GPL-2.0-or-later; LZ4 BSD-2-Clause; the application (not used) GPL-3.0 | The files of `native/c64_machine/core/core_files.txt` only (`VCCore`), read from the pinned objects of a clone and adapted at build time by `retrorecomp/c64_core.py` (each edit must find its pinned text exactly once); no Open ROMs, network, shell, ZIP, JSON or PNG code; the exported game is GPL-2.0-or-later ([licenses/virtualc64.md](../licenses/virtualc64.md)) | Pinned on 25 November 2026 for the Commodore 64's core gate; not reviewed against later commits yet (no network was used for this entry). Keep. |
| [hatari/hatari](https://github.com/hatari/hatari) | Atari ST machine (WinUAE cycle-exact 68000, Shifter/GLUE/MMU video, YM2149, MFP, IKBD, WD1772 and DMA, IPF/STX/MSA readers) and its libretro frontend, for the Atari ST | GPL-2.0-or-later; three WinUAE headers say version 2 only, so a build is GPL-2.0; `src/floppies/ipf_dsk.c` is BSD-3-Clause | `CMakeLists.txt`, `cmake/` and `src/` only, copied into a build folder and adapted at build time by `retrorecomp/atarist_hatari.py`, built as a static libretro core (no capsimg, zlib, PNG or SDL program); the exported game is GPL-2.0 ([licenses/hatari.md](../licenses/hatari.md)) | Pinned on 6 November 2026 for the Atari ST engine gate; not reviewed against later commits yet. Keep. |
| [libretro/mupen64plus-libretro-nx](https://github.com/libretro/mupen64plus-libretro-nx) | Nintendo 64 machine (Mupen64Plus core with its pure and cached interpreters, the HLE and cxd4 RSP, ParaLLEl-RSP, ParaLLEl-RDP on Vulkan) and its libretro frontend, for the Nintendo 64 | GPL-2.0-or-later core; ParaLLEl-RDP and ParaLLEl-RSP MIT, GNU Lightning LGPL-3.0-or-later, cxd4 CC0-1.0, so an export is GPL-3.0; angrylion (no commercial use) and the GLideN64 renderer (GPL-2.0-only) are never compiled | The parts listed in `retrorecomp/n64_core.py` (`COPIED`) only, copied into a build folder and adapted at build time (the pure interpreter split for the native blocks, counters, the ROM database read from memory); eleven unmarked upstream files replaced by our MIT glue ([licenses/mupen64plus-next.md](../licenses/mupen64plus-next.md)) | Pinned on 7 November 2026 for the Nintendo 64 engine gate; not reviewed against later commits yet. Keep. |
| [emutos/emutos](https://github.com/emutos/emutos) | Atari ST operating system booted when the player gives no TOS | GPL-2.0-or-later | The official 1.4 release files from SourceForge (`emutos-192k-1.4.zip`, `emutos-src-1.4.tar.gz`), fetched on first use and checked by size and SHA-256 every time; the UK image and the source archive are embedded in a game that boots it ([licenses/emutos.md](../licenses/emutos.md)) | Pinned on 7 November 2026 (latest release). Keep. |
| [libretro/beetle-psx-libretro](https://github.com/libretro/beetle-psx-libretro) | PlayStation machine derived from Mednafen | GPL-2.0-or-later where a file says so, GPL v2 for the files that say nothing: the game executable is GPL-2.0-only as a whole and holds no noncommercial code ([beetle-psx.md](../licenses/beetle-psx.md)); OpenBIOS inside is MIT | The software-rendered machine, fetched at the pin when a conversion needs it and compiled into the game; its EBOOT reader (GPL-3.0 code and PSP keys), lightrec and the hardware renderers are left out (`psx_beetle.EXCLUDED`) | Pinned 6 November 2026 (no release; about 100 commits in 37 days by one account upstream): a commit pin, each bump a requalification. |
| [RetroPortingToolKit/psxrecomp](https://github.com/RetroPortingToolKit/psxrecomp) | The PlayStation's second core, experimental: its translators and its runtime | PolyForm Noncommercial 1.0.0 with additional permissions, used with its author's written permission of 30 December 2026 ([text](../licenses/psxrecomp-saturnllr-permission.md), [licenses/psxrecomp.md](../licenses/psxrecomp.md)) | Fetched at the pin when a conversion needs it, copied and corrected in the build folder, and compiled into the game; none of its files is in the repository, where two files of ours follow its text (the notice names them). Its docs/PROVENANCE.md names code that follows Beetle PSX, which its authors are replacing (their issue 443), and code that follows DuckStation, which we take out ([below](#playstation-second-core-what-is-taken-out-of-psxrecomp-and-written-again)). A fix goes back as a pull request | Pinned on 22 December 2026 (head of 20 December), moved on 26 December to `30537de` (11 pull requests: NTSC frames of the right length, a seek time of the disc drive written from public documents, quick states another build can read), and on 29 December to `a7a8041` (62 commits; for us: the code of a game captured from its start, memory cards never written over when they do not open, and an entry of late-loaded code that is data left to the interpreter). **Kept there for 1.20.0**, but for a fault that stops a game: each move asks for the panel again. |
| [KhronosGroup/Vulkan-Headers](https://github.com/KhronosGroup/Vulkan-Headers) | The Vulkan C headers the PlayStation's Vulkan renderer compiles against (from 1.7.7), in place of Beetle's Apache-2.0 copy | Apache-2.0 OR MIT, taken under MIT ([beetle-psx.md](../licenses/beetle-psx.md)) | `vulkan.h`, `vulkan_core.h`, `vk_platform.h` and `include/vk_video` (declarations only), fetched at the pin when a conversion needs them | Pinned 15 November 2026 at the tag v1.4.368; two enum sizes Beetle uses and the headers dropped after 1.1 are defined by the build (`psx_beetle.DEFINES`). |
| [cbios/cbios](https://sourceforge.net/projects/cbios/) | MSX BIOS booted by an MSX game when the player gives no MSX BIOS of their own | BSD-2-Clause ([cbios.md](../licenses/cbios.md)) | The MSX1, MSX2 and MSX2+ main, logo and sub ROMs and the MSX-MUSIC ROM (`cbios_music.rom`, since 1.7.6) of the official release archive `cbios-0.29a.zip`, fetched on first use and checked by size and SHA-256, embedded unchanged in a game that boots them; nothing of it in this repository | Pinned 12 November 2026 (the last release, 2014; the project is not on GitHub, so `tools/check_upstreams.py` leaves it to a hand check). Salamander's playfield, once seen black on C-BIOS in development, is drawn on the panel of the 1.7.3 release tree ([MSX.md](MSX.md#5-known-c-bios-failures)). Keep. |
| [digital-sound-antiques/emu2413](https://github.com/digital-sound-antiques/emu2413) | The YM2413 (OPLL) of MSX-MUSIC, built into every MSX2+ (1.7.6), and into an MSX or MSX2 game whose cartridge looks for it | MIT ([emu2413.md](../licenses/emu2413.md)) | `emu2413.c` and `emu2413.h` v1.7.1, vendored unmodified in `native/msx_machine/emu2413/` with `revision.json` (the commit and the SHA-256 of each file; the NES engine vendors its own copy, v1.5.9, for its VRC7); compiled into such a game, one sample every 72 cycles at its own rate | Pinned 14 November 2026; bumped to v1.6.4 on 28 November 2026 and to v1.7.1 on 21 December 2026 (tag `1.7.1`, commit `cfcf038`, also the heads of `develop` and `main`; the envelope stops one step past the sustain level, `117275a`, and a YM2420 chip type our games never select; the structure is unchanged, so `msx_opll_state.inc` is too; branch `develop`; its `OPLL_save_state` is a raw copy of the struct with its pointers, so the field-by-field `msx_opll_state.inc` stays). Keep the files unchanged; a bump replaces them and `revision.json` together, regenerates `msx_opll_state.inc` (tests/test_msx_music.py) and runs `msx_music_checks` (`tools/msx_reference.py`): the quiet step of `msx_music.c` leans on emu2413's internals (1.9.0). |
| [fuse-emulator/fuse](https://github.com/fuse-emulator/fuse) | The Amstrad ZX Spectrum 48K and 128K ROMs a converted snapshot runs on (ZX Spectrum) | Amstrad copyright, distribution allowed for emulators with no charge for the ROM code (Cliff Lawson, 31 August 1999; [zx-spectrum-roms.md](../licenses/zx-spectrum-roms.md)); the ROM files are not under Fuse's GPL (`roms/README.copyright`) | `roms/48.rom`, `roms/128-0.rom` and `roms/128-1.rom` only, fetched on first use and checked by size and SHA-256 (their SHA-1 agree with MAME's `spectrum` and `spec128`); no Fuse code is read, built or linked, and nothing of it is in this repository | Pinned 21 November 2026 on the maintainer's choice of the same day (route A, the ROMs fetched under the 1999 permission, the player's own ROM as an option). The ROM files have not changed in years: a bump only if they do. Keep. |
| [ColinPitrat/caprice32](https://github.com/ColinPitrat/caprice32) | The Amstrad CPC 6128 system ROM and AMSDOS a converted disk game runs on (Amstrad CPC) | Amstrad copyright, distribution allowed for emulators with no charge for the ROM code (Cliff Lawson, 1999); Locomotive BASIC is not named in it ([amstrad-cpc-roms.md](../licenses/amstrad-cpc-roms.md)); the ROM files are not Caprice32's code | `rom/cpc6128.rom` and `rom/amsdos.rom` only, fetched on first use and checked by size, Git blob SHA-1, MAME 0.289's SHA-1 and SHA-256; no Caprice32 code is read, built or linked, and nothing of it is in this repository | Pinned 21 November 2026 on the maintainer's choice of the same day (the firmware fetched under the 1999 permission, the player's own ROMs as an option). A bump only if the ROM files change. Keep. |
| [libsdl-org/SDL](https://github.com/libsdl-org/SDL) | Window, audio and input library | zlib | The SDL2 library built from source and linked into the games | Moved from release 2.32.8 to the release 2.32.10 commit in 1.6.4 (36 commits, modest fixes: Switch Pro stick calibration and sensor coefficients, Pipewire device formats on Linux). Moves every machine's game stamp. The newest SDL2 release; the branch is 88 commits ahead with unreleased work, not followed. Keep. |
| [mstorsjo/llvm-mingw](https://github.com/mstorsjo/llvm-mingw) | Portable Windows C toolchain | Apache-2.0 with LLVM exceptions; permissive runtime licences | Release archive checked by SHA-256 | `20261020` (LLVM 23.1.4) exists. Corrective. Keep. |
| [prebuilts/ndk](https://android.googlesource.com/platform/prebuilts/ndk) (Android) | Android's C and C++ libraries for the games of the Android app | BSD, MIT, ISC, Apache-2.0; Apache-2.0 with LLVM exceptions; kernel headers GPL-2.0 WITH Linux-syscall-note | Headers, start files and libraries for 64-bit ARM, packed out of the public repositories (`arm64/android/pack_kit.py`) | Added 27 December 2026. A new tag is a new kit (`android_kit.KIT`), and every phone's game is made again. Followed by hand. |
| [Kitware/CMake](https://github.com/Kitware/CMake) | Build generator | BSD-3-Clause | Release archive checked by SHA-256 | 4.4.5 exists. Corrective. Keep. |
| [ninja-build/ninja](https://github.com/ninja-build/ninja) | Build tool | Apache-2.0 | Release archive checked by SHA-256 | Current. |
| [ccache/ccache](https://github.com/ccache/ccache) | Compiler cache of the compiled-code cache (`object_store`) | GPL-3.0-or-later; a separate program the converter runs, nothing of it linked into a game | Release archive checked by size and SHA-256 (minisign signature checked when pinned, 1 Dec 2026) | Pinned 1 December 2026. Keep. |
| [upx/upx](https://github.com/upx/upx) | Executable packer | GPL with special exception for packed executables | Official 5.3.1 binaries and the source archive in `licenses/` | Current. |
| [SingleStepTests/z80](https://github.com/SingleStepTests/z80) | Independent Z80 vectors, development tests only | MIT | Fetched on demand into `.deps`; not shipped | Identical. Keep. |
| [SingleStepTests/sm83](https://github.com/SingleStepTests/sm83) | Independent SM83 vectors, development tests only | MIT | Fetched on demand into `.deps` and checked against a pinned corpus digest; not shipped | Last pushed 10 May 2024. Keep. |
| [SingleStepTests/huc6280](https://github.com/SingleStepTests/huc6280) | Independent HuC6280 vectors (generated by Mesen), development tests only | MIT | Fetched on demand into `.deps` and checked against a pinned corpus digest; not shipped | Last pushed 6 July 2025. Keep. |
| [SingleStepTests/m68000](https://github.com/SingleStepTests/m68000) | Independent 68000 vectors, development tests only | MIT | A small extract in `tests/fixtures`; not shipped | Identical. Keep. |
| [SingleStepTests/65816](https://github.com/SingleStepTests/65816) | Independent 65816 vectors, development tests only | MIT | Fetched on demand into `.deps` (489 MB corpus, a sample of 64 cases per family kept, the whole corpus checked against a pinned digest); not shipped | Added 2 November 2026 (release 1.6.7). Keep. |
| [SingleStepTests/spc700](https://github.com/SingleStepTests/spc700) | Independent SPC700 vectors, development tests only | MIT | Fetched on demand into `.deps` (16 MB corpus, 128 cases per family kept, checked against a pinned digest); not shipped | Added 2 November 2026 (release 1.6.7). Keep. |
| [libretro/gw-libretro](https://github.com/libretro/gw-libretro) | Script engine of the LCD handhelds (Game & Watch) | zlib; inside it `gwlua/lua/class.lua` (MIT), bzip2 1.0.6, a CC0 font ([gw-libretro.md](../licenses/gw-libretro.md)) | Its script library, timers, sounds and bzip2, copied from the pinned checkout with the marked edits of `gamewatch_build.EDITS` (the script's limits, a check of every object a script hands back, a failed step that no longer stops the game, CVE-2019-12900 of bzip2), and one of its start scripts per listed game; not its file reader, drawing, libretro layer or Lua 5.3.0 | Added 1 January 2027, in development. Could be offered back, on the owner's word: the failed step (`gwlua_tick`), the checks of the objects, the end of `loadbs`, a later Lua, the bound on a sound's channel, and the year and holder its `gwlua/LICENSE` leaves unfilled. Keep. |
| [lua/lua](https://github.com/lua/lua) | The language of the LCD handhelds' scripts | MIT ([gw-libretro.md](../licenses/gw-libretro.md)) | The interpreter and its libraries, unchanged; neither `lua.c` nor its tests | Added 1 January 2027: 5.3.6 is the last 5.3, and its branch is closed. gw-libretro carries 5.3.0, where a `for` with ten expressions writes outside the interpreter's memory. A later version (5.4) is another language for these scripts. Keep. |
| [scummvm/scummvm](https://github.com/scummvm/scummvm) | Runtime of the adventure exes, a separate GPL program | GPL-3.0-or-later (third-party parts keep the notices of its `LICENSES/` folder) | The release tree at the pin with the patch series of `native/scummvm`, fetched into `.deps` at build time and built per engine family; never copied into the repository | Added 6 November 2026 (ScummVM step 2). Keep. |
| [freetype/freetype](https://github.com/freetype/freetype) | Font renderer of the ScummVM runtime | FreeType License (FTL) | The library, static, without zlib, png, bzip2, HarfBuzz or Brotli | Added 6 November 2026 (ScummVM step 2). Keep. |
| [xiph/ogg](https://github.com/xiph/ogg) | Ogg container library under the Ogg Vorbis decoder of the ScummVM runtime | BSD-3-Clause ([audio-decoders.md](../licenses/audio-decoders.md)) | The library, static, linked into the runtime | Added 27 November 2026 (ScummVM audio decoders, Arthur's yes). Keep. |
| [xiph/vorbis](https://github.com/xiph/vorbis) | Ogg Vorbis decoder of the ScummVM runtime (CD tracks ripped to files, compressed speech) | BSD-3-Clause ([audio-decoders.md](../licenses/audio-decoders.md)) | libvorbis and libvorbisfile, static | Added 27 November 2026. Keep. |
| [xiph/flac](https://github.com/xiph/flac) | FLAC decoder of the ScummVM runtime | BSD-3-Clause for the library ([audio-decoders.md](../licenses/audio-decoders.md)) | libFLAC only, static: no programs, no C++ library, no Ogg container | Added 27 November 2026. Keep. |
| [mad/libmad](https://sourceforge.net/projects/mad/) | MP3 decoder of the ScummVM runtime (the project is not on GitHub: `tools/check_upstreams.py` leaves it to a hand check) | GPL-2.0-or-later ([audio-decoders.md](../licenses/audio-decoders.md)); fine in the GPL-3.0-or-later runtime, never in MIT code | The release tarball `libmad-0.15.1b.tar.gz` (502,379 bytes, SHA-256 `bbfac3ed6bfbc2823d3775ebb931087371e142bb0e9bb1bee51a76a6e0078690`), fetched into `.deps`, checked by size and SHA-256 and compiled by `scummvm_build` (autotools are not run); the last release is from 2004. Carried: Debian's two security patches (0.15.1b-8+deb9u1, CVE-2017-8372, -8373, -8374) in `native/scummvm/libmad/`, pinned by SHA-256 | Added 27 November 2026; Debian's fixes carried from 28 November 2026. Keep. |

Licences of the four engines that PolyForm Noncommercial covers (nesrecomp, segagenesisrecomp, m68k-recomp-core,
snesrecomp) were compared with upstream on the review day: same terms, same files. Two third parties appear upstream
only after our pins (xxHash, BSD-2-Clause, in segagenesisrecomp; ares, ISC, for its CD code); they matter only if a
pin moves.

### The MIT grant of 27 November 2026

Read on 28 November 2026 from `LICENSE-SCOPE.md` at the head of each repository. The author offers every contribution
whose copyright he holds under MIT, in all revisions and branches existing on 27 November 2026, so the grant reaches
our pins.

- **z80-recomp-core**: the repository now classifies itself as MIT as a whole (its SuperZazu-derived helpers were
  already MIT). Its `PERMISSIONS.md` still calls it PolyForm Noncommercial.
- **m68k-recomp-core**: the repository stays PolyForm Noncommercial, because of other people's contributions, which
  the grant does not cover. Authorship was not checked file by file here: do that before relying on the grant for a
  file.
- **segagenesisrecomp** itself carries no such grant (`m68k_interp.c`, `runner/`).

Nothing changes in what we do: both stay downloaded at their pins, the [licence rule](#licence-rule) is unchanged, and
the notices embedded in games keep the PolyForm text of the pinned revisions.

### Orphaned pins

A pinned revision that upstream's branches and tags no longer hold can be deleted by the host one day; a new install
would then fail to fetch it. State on 27 November 2026:

| Pin | Where it stands upstream |
|---|---|
| segagenesisrecomp `00c60bc` | On no branch or tag (history rewritten). `ac1a6ea3cba4134dcfd22de98d77530c86fb8b86` on `master` has the identical tree |
| arm-recomp-core `63dd32d` | Only on the branch `release/mksc-gpu-v0.1.10-20261028` |

Both still fetched by revision into an empty repository that day. The maintainer keeps local copies of these two
revisions (and of the three submodules the converter takes with segagenesisrecomp), outside this repository. The
converter does not read them: they let the maintainer restore a checkout, not a player's new install.

## How to check an upstream

One command checks all of them. It reads every pin from the code, then asks GitHub (through `gh` when it is
installed, through the public API otherwise) how many commits the default branch has after the pin, the compare URL,
and the date of the latest upstream commit. A failed request is reported on its own row and never stops the others.

```
python -B tools/check_upstreams.py                 # the table
python -B tools/check_upstreams.py --only snesrecomp --only SDL
python -B tools/check_upstreams.py --json          # the same rows as JSON
python -B tools/check_upstreams.py --list          # offline: only the pins the code holds
```

One repository by hand (the tool does exactly this):

```
gh api repos/<owner>/<repo>/compare/<pin>...<branch> --jq '{status, ahead_by, behind_by}'
gh api repos/<owner>/<repo>/compare/<pin>...<branch> --jq '.commits[] | .sha[0:7] + " " + (.commit.message | split("\n")[0])'
```

For a pin that is a version (llvm-mingw, CMake, Ninja, UPX) the tool compares with the latest release tag. For MAME
it counts only the commits that touch the CPS-1 driver files and the OKI model, since the rest of the repository
changes daily. For the submodules, ask for the parent's tree: `gh api repos/<parent>/contents/<path>?ref=<pin>`.

What to read next, in this order:

1. The list of upstream commits since the pin (the second command). Read the messages and the changed files, not
   only the count.
2. Which of those commits change a function we compile, or one that our adapters patch. Most commits on the engines
   are other machines, tools or documentation.
3. A fix we want: take it as our own patch (next section) unless the change is too big to rewrite.
4. A change that forces a bump: measure the cost with the anchor method before deciding.
5. A licence change: read the new licence file first. Nothing moves until it is understood.

## Decision rule

**Moving a pin.** Our base of qualified paths is keyed by the pinned upstream revision of each machine. Bumping a pin
therefore makes that machine's qualified paths in the base lapse. A bump also means: repair the anchors that break
(see the anchor method), run a requalification campaign for the machine, and expect the quick-state key to move
often, since the runtime state structures belong to the upstream. Do it for a reason (a feature we need, a defect we
cannot patch), for one machine at a time, and not in the same release as another structural change.

**Carrying a fix as our own patch.** The pin stays, so the base stays. Only the game stamp of the machines whose
generated code changes moves, with a note in [UPGRADES.md](UPGRADES.md) ("Exports of the previous release in the
new one"). The patch lives in the adapter function that already rewrites that upstream file, uses the strict helper
(`replace` or `replace_once`, which raise when the upstream text is not found, never a bare `str.replace`), and has
a unit test that the patched text contains the fix exactly once.

**Why a code-generation patch is honest.** The pinned revision keeps naming the upstream code we started from, and
the fix is visible in our repository as a change to an adapter that is an input of the game stamp. When the patch
changes the generated code, the game stamp of the machines concerned moves, so an export of the previous release is
recognised as outdated and is rebuilt from its learned paths; nothing keeps running with the old code under a stamp
that claims the new one. The fix is a statement about CPU fidelity only. It says nothing about hardware fidelity,
gameplay validation or physical latency, which stay separate measures ([STANDARDS.md](STANDARDS.md), rule 8).

**Fallback and counting do not change.** A patch never hides an interpreted instruction: the counters stay per CPU
and per device.

## Licence rule

- **PolyForm Noncommercial upstreams are never copied.** This covers segagenesisrecomp, m68k-recomp-core,
  nesrecomp, snesrecomp and z80-recomp-core. We use them at their pinned revisions, downloaded on first conversion.
  A fix we want from them is rewritten by us from the processor manual (for example the MC68000 or 65816
  programmer's manual), never from the upstream diff. An anchor is a short search string that locates the place;
  the replacement text is ours. The rule follows the revision: at `e6673d7c` the author's `LICENSE-SCOPE.md` puts m68k-recomp-core under MIT except four
  files of `profiles/genesis`; the CD-i takes four rules from its scc68070 profile there, with the notice. The revisions the other machines pin are older.
- **GPL code (px68k-libretro after its 2020 relicensing) is rewritten from a description only.** What a defect does
  and what the correct behaviour is can be described; the code is not read while writing ours. The policy and the
  manifest of what may be kept are in [`native/x68000_machine/provenance.json`](../native/x68000_machine/provenance.json),
  and new items are added to its `reimplement_from_documentation` list before they are written.
- **Permissive upstreams** (MIT, BSD, zlib) may be adapted with their notice kept in `licenses/`; shared code stays
  MIT ([STANDARDS.md](STANDARDS.md), rule 10).
- A licence that changes upstream is read before any bump. A pin whose licence became worse for us does not move.

## The anchor method

A bump breaks our adapters when the upstream text they look for has changed. Measure it before deciding; do not guess
from the number of commits.

1. **Extract the anchors.** Parse each adapter module with `ast` and collect the literal first arguments of the
   strict helpers (`replace_once` of `core`, `replace` of `cpu`, `pinned_text`, `snes_timing`, and the local
   `replace` functions of the Mega Drive modules) and of the plain `str.replace` calls that act on upstream text.
   Those strings are the anchors; each one must be found, usually exactly once.
2. **Export the upstream tree.** Make a clean export (`git archive` or a clone under `.build/`) of the candidate
   revision. Never touch `.deps`.
3. **Replay the adapters.** Run our adapt functions on the exported files (the pipeline reads `.deps/<repo>`; point
   the replay at the export). Every anchor that raises is a break to repair. An adapter that no longer changes the
   output is a silent break: compare with the control.
4. **Keep a control.** Do the same replay at the pinned revision. It must pass with zero breaks and produce
   byte-identical output to the real pipeline; otherwise the replay itself is wrong.
5. **Read the result as a cost, not a verdict.** A count of broken anchors, which machine they belong to, and
   whether a repaired anchor changes generated code (so the game stamp, and the qualified paths, go with it).
   The 29 October 2026 review measured it this way: 6 broken anchors for a Mega Drive bump (two of them in the
   68000 helpers shared by Neo Geo and CPS-1), 1 for a Super Nintendo bump, and 18 for a NES bump to the first
   revision that handles the Famicom Disk System.

The review scripts are not part of this repository; the method above is enough to rebuild them. Run Python on
exported upstream trees with `python -I`, so that a file of the export cannot shadow a module.

## Super Nintendo: the pin of 1.6.8

Release 1.6.8 moves the Super Nintendo's engine from `a00df26` to `fb8cf15` (4 November 2026, 275 commits, the tip of `main` that day). The
reasons are the November bus fixes (the HDMA slot before the first visible line, the single owner of the RDNMI edge, no synthetic
HVBJOY clocks for independently clocked reads, the mosaic spans bounded), the DSP-1 chosen at build time (`SNESRECOMP_DSP1_IMPL`), and the
work upstream did on its own speed items, which we had listed as deferred. The rules of this page apply: one machine at a time, the anchors
repaired, the qualified paths of the base lapse with the pin ([COMPILATION_LIBRARY.md](COMPILATION_LIBRARY.md)), a requalification
on the panel ([UPGRADES.md](UPGRADES.md)).

- **Licence.** Read first: `LICENSE` and the `third_party/` notices are the same files as at the old pin (PolyForm Noncommercial 1.0.0 plus the
  vendor licences); no new third party appears in the range. Nothing is copied; the anchors are search strings and the replacements are ours.
- **The anchors.** The method of this page, run on the new tree before any change: 16 of 20 adapters applied, four did not. The four are
  reworked in `snes_dma` (the HBlank split now reads `(!hdmaBeamOff || autoJoyTimer)`; our replacement, which owns the split on a beam-owned
  host, keeps its behaviour), `snes_bus` (the read of the bridge is the statement of an `if (!stable_rom)` whose fused ROM path is compiled out; our
  steps go in braces), `snes_chips` (the DSP-1 is chosen at build time: the project sets `SNESRECOMP_DSP1_IMPL` to HLE, and the search for a
  firmware file is still removed from the source we compile) and the frame driver (the start-of-frame HDMA slot is a plain line now). `snes_ppu_bus`
  failed by cascade only.
- **What the engine now does that we carried.** A native-mode `BRK` takes 8 cycles in the engine itself; the correction we carried since 1.6.3 is
  retired (the adapter now requires the engine's line and refuses a text that lost it), so no stamp-visible cycle changes.
- **What the range offers behind a build selection and we do not enable.** The fused read of immutable ROM bytes
  (`SNESRECOMP_INTERP_FUSED_ROM_READ`), the fused dry and echo mixing of the DSP, the batched legacy Mode 7
  line images and the HD Mode 7 and render-worker machinery. Each one is a speed or presentation choice with its own proof; none is on
  here. They are the candidates of the next performance pass, which needs a timing on a quiet PC.
- **What the engine chose for us without our saying so.** The native APU spans (`SNESRECOMP_APU_TIME_IMPL`) are the engine's default on
  Windows x64 only: the games of 1.6.8 to 1.12.1 had them on Windows and not on Linux (an earlier text of this page said none was on).
  `snes_timing.build_choices` gives both systems the spans now; the proof is in [UPGRADES.md](UPGRADES.md).

## Fixes carried as our own patches in 1.6.3

Three defects found by the review are repaired as patches on the current pins, without changing any pinned
revision. They are rewritten from the processor manuals. They are CPU fidelity fixes only.

| Fix | Machines | Our file | Game stamp that moves |
|---|---|---|---|
| 68000: `ROXL`/`ROXR` with a register count of zero (modulo 64) must copy X into C, and `ASL.L` by 31 must compute the overflow mask without a 32-bit shift | md, ng, cps1, x68 | `m68000.py` (`adapt_semantics`) | those four machines |
| 65816: `BRK` in native mode takes 8 cycles (7 in emulation mode) because the program bank is pushed (the `BRK` part is retired in 1.6.8: upstream counts it; the `COP` part stays); `COP` follows the mode (in emulation mode no bank pushed, 7 cycles, vector $FFF4) | snes | `snes_codegen.py` (`read_core`) | snes |
| Z80: a direct call to a paged address must go through the dispatch that checks the bank in place (the "functions" engine only; the default "banked" engine is not affected, and no game is known to trigger it) | sms, gg | `core.py` (`patched_generator_source`) | sms, gg |

Each is described in the section "CPU fixes carried from the upstream review in 1.6.3" of [UPGRADES.md](UPGRADES.md),
because existing exports of 1.6.2 are rebuilt from their learned paths. The `COP` correction in emulation mode goes beyond
upstream, which does not handle it either.

## Fixes carried as our own patches in 1.6.4

Defects of the Z80 "functions" engine (Master System and Game Gear), found on Alex Kidd in Miracle World and Factory Panic,
which that engine could not convert: the run ended early or the conversion stopped at the comparison with the reference
CPU. Both convert with the default "banked" engine, which is not affected. The pin does not move. They are CPU fidelity
fixes only; they change the share of native code only where a game stopped at the first affected frame and now goes on,
so that more of it is reached and compiled. Interpreter fallback stays counted per CPU. The last row is a Game Boy fix
for code a game runs from its RAM, described after the table.

| Fix | Machines | Our file | Game stamp that moves |
|---|---|---|---|
| Z80 HALT in the generated function: the interrupt that ends it pushes the address after the HALT (the runner pushed the HALT's own address), and a handler that drops the halted frame (SP above its value at the HALT) now ends the function, as a call site already does, instead of letting the next `RET` unwind the whole C stack and end the run | sms, gg ("functions" engine only) | `core.py` (`patched_generator_source`) | sms, gg |
| Z80 interrupt acceptance in the runner of the "functions" engine: /INT is sampled at one instruction boundary and accepted at the next (including the boundary after the handler's own `RET`), as the reference CPU and the banked engine do, instead of at the boundary where the VDP made it visible, one instruction earlier (another pushed address, other registers seen by the handler, another cycle count in a polling loop); a VDP port access that raises or clears /INT brings the next sync to the next instruction instead of the next scanline; and a `RET` that unwinds every generated frame (a game that reloads SP and returns into its main code) continues at the address it popped instead of ending the run | sms, gg ("functions" engine only) | `core.py` (`prepare_functions_irq`, applied to the pinned `runner/glue.c`) | sms, gg |
| Z80 repeating block instructions (`LDIR`, `LDDR`, `CPIR`, `CPDR`, `INIR`, `INDR`, `OTIR`, `OTDR`) that go on after an iteration: the generated loop left the flags of the last iteration, while the NMOS repeat cycle takes X and Y from the high byte of the instruction's address (the PC is wound back to it) and, for the input and output groups, adjusts H and P from B; an interrupt accepted between two iterations pushes AF with those flags. The address is recorded before the loop (the handler of an accepted interrupt changes `g_dbg_pc`). The banked emitter and the corrected reference already followed this rule | sms, gg ("functions" engine only) | `core.py` (`patched_generator_source`) | sms, gg |
| Z80 `RET` that pops a slot the function pushed itself ("push continuation; jump; ret", "push de; ret"): the generated `RET` was `sp += 2; return;` and resumed the caller while the Z80 continues at the popped address. Every function now keeps its entry SP (the slot of its own return address, `_esp`); a `RET` or taken `RET cc` with SP below it pops a local address and continues there as a nested call (a function entry, or the counted hybrid interpreter), whose own `RET` pops the real return address; a tail jump to another function (`RR_TAIL`) does the same when the callee came back below the function's own return slot. A `RET` at the entry SP is the ordinary return and one above it still unwinds several frames through the call-site check. The nesting is bounded (256); beyond it the continuation runs in the counted hybrid interpreter (`sms_dispatch_miss`), never silently as a plain return, and the count is printed as `[exec] ret_nest_overflow` and carried by the probe result (`ret_nest_overflow`) | sms, gg ("functions" engine only) | `core.py` (`patched_generator_source`) | sms, gg |
| Z80 `jp`/`jr`/`djnz` that crosses a 16 KiB slot inside one generated function (a function that starts in one slot and continues in another): it was a `goto` to code decoded with the bank the static walk assumed for the other slot, which may have changed since (Sonic Triple Trouble: `call $349A` pages slot 2, then `jp $B811`). It now goes through the bank-checking dispatch, like the calls to paged addresses since 1.6.3; jumps inside one slot and jumps to the fixed first KiB (`$0000-$03FF`) stay direct, and no label is emitted for a target that does not | sms, gg ("functions" engine only) | `core.py` (`patched_generator_source`) | sms, gg |
| Z80 WZ (MEMPTR) in the functions engine: the generator did not keep it (only `EX (SP),HL` set it) and `BIT n,(HL)` took its X and Y flags from H, while the Z80, the corrected reference and the banked engine take them from the high byte of WZ. WZ is now kept as the banked emitter keeps it (`banked_wz` for the memory, I/O, index and 16-bit arithmetic instructions, the target for `JP`, `JR`, `CALL`, `RST` and `RET` and, when taken only, for `JR cc`, `DJNZ` and `RET cc`; always for `JP cc` and `CALL cc`; the instruction address + 1 while a block instruction repeats), an accepted interrupt sets it to `$0038`, and `BIT n,(HL)` reads it | sms, gg ("functions" engine only) | `core.py` (`patched_generator_source`, `prepare_functions_irq`) | sms, gg |
| Z80 word bus read (`sms_read16` of the shared header, used by both engines): two reads in one C expression have no defined order, so a read with an effect could run high byte first. The staged header now reads the low byte, then the high byte, in two statements; the upstream carries the same correction on a side branch (z80-recomp-core `4dfc5fc`, "Sequence Z80 word bus reads"), the pin does not move | sms, gg (the Mega Drive receives the pinned header unpatched) | `cpu.py` (`prepare_cpu_headers`) | sms, gg |
| Z80 "functions" engine, learning: a dispatch miss runs the whole call tree below it in the counted interpreter and only the missed address was recorded, so a main loop entered by a miss stayed interpreted and each pass learned one or two entries more (Aladdin and Sonic Spinball were 99 % interpreted in their first pass and still 85 to 98 % in the third). The targets of the `CALL`, `RST` and `JP (HL)/(IX)/(IY)` the interpreter takes are now recorded too, as function-entry candidates, with the manifest's own record (address, slot banks, code CRC), once per address and slot bank, ROM addresses only, 4096 per run at most. What runs is unchanged; they are executed addresses, so they decode, and the static walk and the CRC check them like any seed | sms, gg ("functions" engine only) | `core.py` (`prepare_functions_irq`, on the pinned `runner/glue.c`) | sms, gg |
| Z80 repeating block instruction, first iteration: it has no pre-tick of its own (its iterations tick after their effect), so the interrupt asserted at its start was sampled one iteration late (Sonic Spinball: accepted after the second iteration of an `LDIR`, the reference accepts it after the first). The generated loop now starts with `sms_tick(0)`, the sync every other instruction has at its start, with no cycles of its own | sms, gg ("functions" engine only) | `core.py` (`patched_generator_source`) | sms, gg |
| Game Boy: the pinned runtime's RAM stub (`gbrt_try_execute_ram_stub`) covers only part of the SM83 opcodes. Any other opcode executed from WRAM or HRAM (for example `LD HL,nn`, `LD A,(DE)`, `INC BC`, `ADD A,n` in a routine a game copies from its cartridge and patches) started an interpreter session that went on interpreting the ROM code the routine jumped to (Donkey Kong Land: 6,350 sessions, 3,160,836 interpreted cycles in 6,000 frames). The remaining non-prefixed, non-branch opcodes are now executed **one instruction at a time from their live bytes by a counted executor** (`rr_gb_try_ram_instruction`, behind `rr_gb_try_ram_dispatch`), after the guarded helpers and the stub have declined, and the ROM routine they jump to runs as native code again. The executor is not native code and not ahead-of-time translation: it is a per-opcode switch, written after the interpreter's own cases (same helpers, operand reads and cycle split), cheaper than an interpreter session. It, the upstream RAM stub and the upstream stub for code run from 0xFF00-0xFF7F (`gbrt_try_execute_highmem_stub`, also a per-opcode executor), the last two never counted before, are counted: instructions and guest cycles of each, per probe, in the conversion report. The counts cover the generated dispatch only; the same stubs called by the pinned interpreter inside a session are part of that session's instruction and cycle figures. The HRAM stub (`gbrt_try_execute_hram_stub`, the OAM-DMA wait routine matched by its bytes and run as one helper) is not counted, like our guarded helpers | gb | `native/gb_ram_helpers.h` (`rr_gb_try_ram_instruction`, `rr_gb_try_ram_dispatch`, `rr_gb_try_highmem_dispatch`), hooked and given its host-only counters by `gameboy_runtime.py` (`adapt_generated_project`: the `game.c` dispatch, the `GBContext` fields, the `[RR-RAM]` line of the summary); read by `gameboy.py` (`_probe`) and `report_schema.py` | gb |

The two Z80 fixes are described in [UPGRADES_HISTORY_OLDER.md](UPGRADES_HISTORY_OLDER.md#master-system-and-game-gear-the-functions-engine-164-lot-f). The second one is not a defect of the pin: it makes our
two engines agree on a convention that was ours to choose (the reference CPU follows it since the sampling change of 1.6.x,
`prepare_reference_irq`). Games that still fail the comparison with the "functions" engine for other reasons keep failing it; the banked
engine converts them. **Causes found on 29 October 2026** (first divergent write of the native run against its own interpreter twin, same
VDP, audio and memory; CPU fidelity against the project's reference only):

| Cause | Games | Status |
|---|---|---|
| A `RET` pops an address other than the one the generated C call stack expects, because the routine pushed a continuation itself ("push continuation; jump; ret"): Action Fighter pushes `$0677`, jumps into a shared tail that ends in `ret nz` (`$0693`) and the Z80 continues at `$0677` while the generated function returns to its caller (frame 2530); Sonic Spinball (Game Gear) `ret` at `$1F72` continues at `$2273` (frame 64); Super Columns `ret z` at `$05D4` continues at `$05D6` (frame 313); Alex Kidd: The Lost Stars, once the block-flag patch below lets it go on, fails the same way (frame 247) and then on the WZ row below (1.6.6: it passes). The generated `RET` is `sp += 2; return;` and never reads the popped address | Action Fighter, Sonic Spinball (Game Gear; the Master System edition passes), Super Columns, Alex Kidd: The Lost Stars | **fixed in 1.6.5** (row above): Action Fighter and Super Columns pass; Sonic Spinball (Game Gear) failed later, first at frame 1521: an interrupt accepted one iteration late inside an `LDIR` (row "first iteration" above, 1.6.6), and passes since and Alex Kidd: The Lost Stars fails on another cause: `BIT n,(HL)` takes X and Y from the internal WZ register (after a `RET`, the popped address), which the functions engine does not track (it passes H instead) |
| A repeating block instruction (`LDIR` at `$087B`) interrupted before it ends: the generated body set the X and Y flags from the last byte copied, the Z80 and our corrected reference set them from the high byte of the PC while it repeats, so the AF pushed by the interrupt differed (`$64` against `$4C`) | Alex Kidd: High-Tech World (frame 69), Alex Kidd: The Lost Stars (frame 64) | **fixed in 1.6.5** (row above): High-Tech World passes |
| A `jp` across 16 KiB slots compiled as a `goto` inside the generated function: Sonic Triple Trouble `jp $B811` follows a `call $349A` that changed the bank of slot 2, so the reference runs the bytes of the new bank (a 3-byte, 13-cycle instruction) and the function the statically decoded old bank (`ld a,b`, 4 cycles) (frame 84) | Sonic The Hedgehog: Triple Trouble | **fixed in 1.6.5** (row above): passes the comparison with the reference CPU |

The pinned compiler and runtime are untouched (the cached checkout must stay clean); every hook is a `replace_once` on the generated
project. `tools/gameboy_ram_selftest.py` builds the adapted runtime and compares every handled opcode with the pinned interpreter
(177 plain opcodes, 24 random states at each of four placements, WRAM and HRAM, memory, flags, cycles and timed bus effects; 1.6.5 adds the `CB` prefix, each of its 256 second bytes at 8 random states and four placements), and checks the
counters (and, on the fixture of the trampoline test, that an interpreter session counts the stub instructions it runs itself as its own
instructions and cycles, with the dispatch counters left at zero). **Counting.** `final_checks` and `history` carry `ram_stub_instructions`,
`ram_stub_cycles`, `ram_single_step_instructions`, `ram_single_step_cycles`, `highmem_stub_instructions` and `highmem_stub_cycles` for each
probe; the schema-2 report carries them as `cpus[].scenarios[].ram_single_step` with a `ram_single_step_present` flag, and while that flag
is true the report's `native_code.zero_fallback_on_tested_scenarios` is false and its claim says that some WRAM/HRAM and 0xFF00-0xFF7F
instructions run one at a time by counted executors, not as native code (the interpreter figures stay what they are: sessions, instructions
and cycles of the interpreter). **Scope of the counts.** They cover what the generated dispatch runs, through two hooks: the upstream RAM stub
and the single-instruction executor through `rr_gb_try_ram_dispatch`, and the upstream stub for 0xFF00-0xFF7F through
`rr_gb_try_highmem_dispatch` (both `replace_once` on the generated `game.c`). Inside an interpreter session the pinned interpreter calls the
same stubs itself, and `continue`s past its own switch; the session loop has already counted that iteration, so those instructions are in the
session's instruction count and their cycles in its cycles (interpreter use, already shown) and are deliberately not added to the dispatch
counters. The HRAM stub (`gbrt_try_execute_hram_stub`) matches the whole OAM-DMA wait routine by its bytes and runs it as one batched helper,
the same category as our guarded multi-instruction helpers, and is not counted. The window adds "N RAM instructions executed one by one (not native)"
to the line of a finished conversion, and the library lists such a game as a game with fallback. The guarded multi-instruction helpers
(named routines checked by a live signature: store-and-increment, copies, DMA page selection) are not counted, as before. The change is a
statement about CPU fidelity of writable-memory code only; it says nothing about hardware fidelity, gameplay validation or physical
latency. Instructions that still reach the interpreter (`HALT`, `STOP`, `RST` outside the 0xFF00-0xFF7F stub, which
executes `RST 00` to `RST 38`, illegal opcodes, code spanning two memory regions) stay counted as interpreter use. See "Game Boy exports in 1.6.4" in [UPGRADES.md](UPGRADES.md).

## Patches carried in 1.6.6 (Super Nintendo)

None of them changes a pinned revision; they are applied by fail-closed replacements on the staged copy (`snes_codegen.adapt_bridge`,
`snes_cart.adapt_cart`):

| Patch | Our file | Why |
|---|---|---|
| The per-game fast-forwards of the pinned bridge are switched off in every build: the Super Mario RPG wait loop at `$C0:84B2` (`s_d9ff`, on unless `SNESRECOMP_NO_D9FF` is set) and the vblank-wait skip at fixed addresses of Star Ocean and Super Mario RPG (`s_vff_ok`, on unless `SNESRECOMP_NO_VBLANK_FF` is set) | `snes_codegen.py` (`adapt_bridge`) | Arthur's decision of 1 November 2026: no code for one title. The pinned `sa1.c` was validated upstream on that one cartridge. Neither engaged in the three SA-1 titles' routes |
| The SA-1's IRQ request follows its flags: `sa1_request_interrupt` assigns `irqWanted` (a level) instead of only setting it | `snes_chips.py` (`sa1`) | The pinned core latched the request and never withdrew it: the `RTI` of a handler that had cleared its flag took a second IRQ whose vector was read from the ROM, and the SA-1 left its loop (authored cartridge, `tools/snes_sa1_selftest.py`) |
| The SA-1's NMI is an edge: `sa1_request_interrupt` requests it once, when the (enabled and flagged) line rises, and the flag is raised only on the 0 to 1 write of bit 4 of `$2200` | `snes_chips.py` (`sa1`) | The pinned core re-armed `nmiWanted` before every instruction while the flag stayed set, so the handler never reached the instruction that clears it and the SA-1 looped on its NMI. On hardware the NMI is edge-triggered. The authored cartridge has an S-CPU to SA-1 NMI case that failed before the fix (`fail_sa1_nmi_once`) |
| The S-DD1 counts its decompression DMA sessions, bytes asked and CPU-read blocks (`rr_sdd1_*`) | `snes_chips.py` (`sdd1`) | So the report can say the chip worked; no decompression code is touched. The duplicate, outdated S-DD1 section of `licenses/snesrecomp.md` ("review required") is removed |
| The S-CPU reaches the SA-1 at the master clock of its own bus cycle (`cart_sync_coprocessors(cart, g_cpu.master_cycles)` in the `CART_SA1` cases of `cart_read` and `cart_write`) instead of the clock of the end of the previous instruction | `snes_cart.py` (`adapt_cart`) | Measured on Super Mario RPG with the pinned clock (the end of the previous instruction), taken after the SA-1 had been synced to that clock: the SA-1 stood behind the S-CPU by more than 32 master clocks at 3 % of the accesses and by more than 8,192 at 17 of them. The counters that remain (`sa1_behind_buckets`, `sa1_behind_max`) are taken before each sync, which is the real granularity; `sa1_synced_behind_max` is the remainder after it and `sa1_ahead_max` how far an instruction ran past the target: both are measurements on a cartridge, not bounds |

Noted, not carried: the pinned bridge has a special case for the SA-1 in the absolute SPC700 timeline (`interp_bridge_use_absolute_apu_timeline(frame_timeline_active, is_sa1, mapped_extended_frame)` returns `frame_timeline_active && (is_sa1 || mapped_extended_frame)`). In our hosts the port time is valid from power-on and the extended frame timing is on, so the SA-1 case changes nothing; if a host stops providing either, the SA-1 would follow a different timeline from the other boards.

## Fixes carried as our own patches in 1.6.5

Two of the three px68k-libretro fixes that were deferred are carried as patches of the machine base (`tools/x68000_base74.py`, which
adapts the pinned hissorii/px68k files at build time). The pin does not move. They were written from the public pull-request texts
(libretro/px68k-libretro pull requests 225 and 226), from the behaviour of MAME's HD63450 (BSD-3-Clause) and from our own reading of
the pinned line drawing; no libretro code was read, and both are listed in `reimplement_from_documentation` of
[`provenance.json`](../native/x68000_machine/provenance.json). Each has an authored reproducer in the suite that fails on the previous
code. They change what the machine does in two cases and say nothing about hardware fidelity.

| Fix | Our file | Reproducer | Game stamp that moves |
|---|---|---|---|
| A DMA START on a channel that is still active, or whose completion or error flags were not acknowledged, restarts the channel with those flags cleared instead of ending in an operation timing error (CER `0x02`). | `tools/x68000_base74.py` (`adapt_dmac`) | `tests/test_x68000_dmac.py` | x68 |
| A write to a sprite register marks the screen lines the sprite covers by the mapping the line drawing uses, not sixteen lines at an offset that ignores the background's vertical start and the line counts of the background and the display. | `tools/x68000_base74.py` (`adapt_bg`) | `tests/test_x68000_sprite_dirty.py` | x68 |

The first fix agrees with MAME (the `hd63450.cpp` read on 29 October 2026 never raises the timing error on a start); the pinned base
ended the channel with that error. The libretro fork reports a game whose ADPCM stopped for that reason; we have not looked for a game of our collection
that depends on it. The second is a defect of the pinned base itself, found with its reproducer; the pull request names frozen sprites
in Gardis Light 2.10, which is in our test collection and has not been converted again for this change. The reproducer shows 2 of 16 lines left unmarked at a 2-line start offset, and 32 of 64 with a 256-line background on a 512-line display.
Both are described in [UPGRADES_HISTORY_OLDER.md](UPGRADES_HISTORY_OLDER.md#x68000-dma-channel-restart-and-moved-sprite-redraw-165).

**Next release after 1.10.0**: one more, from the public text of libretro/px68k-libretro pull request 252 (review of
28 November 2026, texts only): the ADPCM chip asks its DMA channel for data only while it plays, so a voice no longer loses
its first byte (`tools/x68000_base74.py`, `adapt_adpcm`; reproducer `tests/test_x68000_adpcm.py`, which fails on the previous
code with one byte of four lost). Not adopted from the same review: the vertical-blank interrupt line (pull request 243, a
timing change with no game of ours shown wrong), layer priority (237, 251: the text gives no rule to rewrite from), CRTC mode
timing (239) and the wait-state option (247); the mixing, serialisation, input, MIDI and front-end pull requests do not
concern our host.

And two 68000 fixes for the Mega Drive:

| Fix | Machines | Our file | Game stamp that moves |
|---|---|---|---|
| 68000: a register-count shift or rotate (`Dx,Dy`) is charged `6 + 2n` clocks (byte, word) or `8 + 2n` (long), `n` the count modulo 64, instead of the pinned estimate for a count of four. Written from the Motorola manual; the other three 68000 machines already charged this time | md | `megadrive_codegen.py` (`adapt_shift_timing`; `m68000.py` untouched) | md, cps1 and x68 (the module is in their stamp groups; their output is unchanged) |
| 68000: the supervisor `RESET` instruction is executed (program counter and 132 clocks) instead of halting as unimplemented; on the Mega Drive its output reaches only the cartridge port | md | `megadrive_codegen.py` (`adapt_reset`; `m68000.py` untouched) | md, cps1 and x68 (the module is in their stamp groups; their output is unchanged) |

Both are CPU fidelity fixes. The shift clocks are checked by the 834 SingleStepTests shift vectors replayed with their clocks on the
native and the reference paths (the independent vectors cover `ROXL`, `ROXR` and `ASL.L`). `RESET` is checked by its manual total
(132 clocks, program counter advanced by two) on both paths in `tools/megadrive_cycles_selftest.py`, and by a conversion of Boxing
Legends of the Ring, which executes it at boot. Described in [UPGRADES.md](UPGRADES.md).

One more patch of 1.6.5 is a speed change with no change of result, on the NES. The pinned `hw_mapper.c` rebuilds the MMC1 bank tables
(`mmc1_apply`) at every change of PPU address line A12, which happens several times per scanline. A12 only chooses between CHR register 0
and 1 for the board's CPU-side signals (SxROM: the outer 256 KiB PRG bank, the work RAM bank and its enable), which the function derives
from bits 2 to 4 of that register; the PRG and CHR windows always use their own registers. The staged copy now rebuilds only when the 4 KiB
CHR mode is on and the two registers differ in those bits (`nes_machine._mmc1_a12`), and still records the pin. The upstream took the same
condition later (nesrecomp `67691b9`); the pin does not move. Proof: `tools/nes_mmc1_selftest.py` compares the original and the patched
machine step by step (a digest of the PRG and CHR windows, mirroring, work RAM bank and enables, and the pin after each of 15,165
register writes and A12 changes) on 13 boards (128 KiB to 512 KiB, CHR ROM or RAM, 8 to 32 KiB of work RAM, submappers 0, 3, 5 and 7,
mapper 155) and fails with a mask of bits 2-3 only. Real conversions with `tools/ab_conversion.py` (tree before the change against tree
after it, same empty library) give identical generated sources, reports and evidence (frame, audio and state hashes): The Legend of Zelda
(MMC1, 8 KiB CHR RAM; 472 files compared), Metroid (MMC1; 466), Dragon Warrior IV (512 KiB MMC1, the board where A12 selects the outer PRG
bank; 874 files compared; both trees stopped at the same point, the then 120-second limit of the UPX packing of the large executable under load, after the checks; the limit grows with the file since 1.6.5) and Balloon Fight as a control (mapper 0; 400). The only file that differs in
each is the patched `hw_mapper.c` (and the new check file). The gain is not measured yet.

| Fix | Machines | Our file | Game stamp that moves |
|---|---|---|---|
| MMC1: a PPU A12 change rebuilds the bank tables only when CHR registers 0 and 1 differ in bits 2-4 in 4 KiB mode | nes | `nes_machine.py` (`_mmc1_a12`, applied to the staged `hw_mapper.c`) | nes |

**MMC1 work RAM bank (after 1.10.0, still in the upstream's `master` on 28 November 2026).** The pinned `mmc1_apply` takes
bit 4 of the CHR register as the work RAM bank whenever more than 8 KiB of CHR and at least 16 KiB of RAM are declared; an
iNES 1.0 header declares 32 KiB, so a board with more than 64 KiB of CHR ROM (SKROM: one 8 KiB chip) split its RAM in two
(seen on Zelda II). Only CHR ROM up to 64 KiB takes that bit now (`nes_machine._mmc1_ram_bank`); proof: the geometry cases of
`tools/nes_mmc1_selftest.py`. A candidate to offer upstream.

| Fix | Machines | Our file | Game stamp that moves |
|---|---|---|---|
| MMC1: CHR ROM larger than 64 KiB never selects a work RAM bank | nes | `nes_machine.py` (`_mmc1_ram_bank`, applied to the staged `hw_mapper.c`) | nes |

## Fixes carried as our own patches in 1.6.6

The Z80 of Geolith (SuperZazu derived: the sound CPU of the Neo Geo and of the CPS-1) is corrected in the converter's copy of its text.
The corrections are strict replacements in `retrorecomp/neogeo_z80.py` (`FIXES`, applied by `adapt_source`), so the interpreter used as
the reference and the translated bodies take them together, and a changed pin refuses the adaptation. The pin does not move. They were
written from the instruction behaviours in the Zilog manual, from the public research on the behaviours the manual leaves out and from the
51,328 independent SingleStepTests/z80 vectors. The rules for X, Y, H and P of the repeating block instructions and for the high byte of PC
they take come from the research of Patrik Rak (2012), and the Q latch that SCF and CCF depend on (not carried) from the research of Banks
(2022), as relayed in the maintainer's review of these corrections; neither author's code was read. No other emulator's code was read either, and
the corrections of our own Master System reference (`retrorecomp/cpu.py`), written earlier from the same sources, served as the checklist. Each
rule was then checked against the vectors, which are the only authority this page claims. Reproducers: `tools/cps1_z80_vector_selftest.py` (matching states go from 50,429 to 51,260 of 51,328,
matching clocks from 51,200 to 51,328; only the X and Y flags of `SCF`/`CCF` remain) and `tests/test_z80_fixes.py` (each replacement
applies once, a changed pin fails).

| Fix | Machines | Our file | Game stamps that move |
|---|---|---|---|
| WZ of `LD IX/IY,(nn)` and `LD (nn),IX/IY` is the address plus one; `JP (IX/IY)` leaves WZ alone, like `JP (HL)` | ng, cps1 | `neogeo_z80.py` (`FIXES`) | ng, cps1 |
| `IN r,(C)`: WZ is BC plus one and X and Y follow the value read | ng, cps1 | same | ng, cps1 |
| `LD A,I` and `LD A,R` copy X and Y from A | ng, cps1 | same | ng, cps1 |
| A repeating block instruction (`LDIR`, `LDDR`, `CPIR`, `CPDR`, `INIR`, `INDR`, `OTIR`, `OTDR`): WZ is PC plus one, X and Y come from the high byte of the rewound PC, the repeating input and output forms adjust H and P; the last pass of `CPIR`/`CPDR` moves WZ once | ng, cps1 | same | ng, cps1 |
| `OUTI` and `OUTD` put the decremented B on the address bus; `OUTD` has its own L, WZ and flags | ng, cps1 | same | ng, cps1 |
| `RETI` restores IFF1; `ED 4E` and `ED 6E` are `IM 0`; the other undocumented `ED` encodings are two-byte NOPs of 8 T-states | ng, cps1 | same | ng, cps1 |

`GENERATOR_REVISION` of the CPS-1 goes to 9 (the file is a pinned generator source), so a CPS-1 path qualified by the old code waits again;
none was qualified. Real conversions with `tools/ab_conversion.py` (tree before against tree after, same empty library; `sf2ce` and `ffight`
on the CPS-1, `nam1975` and `mslug3` on the Neo Geo): the CPS-1 sets give identical generated sources except the Z80 core and its translated
bodies, and identical reports and evidence (CPU, RAM, picture and sound hashes of every route) except the knowledge record (engine revision) and
the size of the compressed executable. On the Neo Geo the picture and sound hashes are identical on every route; the Z80 and hardware hashes
(registers and memory of the sound CPU) differ in the AES play route of `nam1975` from frame 2380 and in the per-frame state checks of
`mslug3` from row 506. The causes were found by converting again with the corrections switched off one at a time (a control run with all of
them off reproduces the hashes of 1.6.5 exactly). In `nam1975`, `LD A,R` alone reproduces all three changed hashes of the AES play route
(`z80_hash`, `hardware_hash` and `ram_hash`): the game reads R, and the X and Y bits of F are now those of the result. The `ram_hash` of the
Neo Geo covers the main RAM up to the palette RAM and the Z80 RAM, where that F is pushed by the interrupt handler (the saved state at frame 2380
differs in one byte, F, `0x2c` against `0x04`); nothing else in the route changed. In `mslug3` the WZ of `LD IX,(nn)` and `LD (nn),IX` is the
first cause (row 506), then the X and Y bits and WZ of `IN r,(C)` (row 3113 alone). These are internal registers and flag bits that the picture
and the sound never show (their hashes are identical over the whole routes).

One more correction was measured and **not taken**: for `SCF` and `CCF` the classic approximation "X and Y are those of A or F" costs nothing per
instruction and leaves 18 vectors different instead of 68, but only because it fixes the undocumented `DD`/`FD` duplicates (0 instead of 57);
for the documented `SCF` and `CCF` it is worse (18 vectors against 11 with X and Y of A alone, which are right whenever the previous instruction
changed the flags). The Q latch itself would be exact but is not carried (a store per instruction, a field in the saved state).

| Fix | Machines | Our file | Game stamp that moves |
|---|---|---|---|
| 68000 decoding rules the pinned decoder (68010/68020-aware) does not apply: `MOVEC`, `BKPT` and a non-control addressing mode of `JMP`, `JSR`, `LEA`, `PEA` are the illegal instruction (390 words); `$xxFF` branches are one word with the displacement -1 | md, ng, cps1, x68 | `native/md_exception_decode.h` (read by the offline decoding tools of the four; the X68000 length table too), written from the Motorola manual | md, ng, cps1, x68 |

The pinned `m68k-recomp-core` is not edited and no upstream change was copied: the revision `6df014b` of that repository was read only
to find which opcodes differ, and the rules were written from the manual. Described in [UPGRADES.md](UPGRADES.md) and
[CPU_68000.md](CPU_68000.md).

**`sms_read16` of the pinned Z80 core, checked for the Mega Drive.** `external/z80-recomp-core/include/sms_runtime.h` reads a 16-bit value
with two reads in one C expression, so their order is not defined; the Master System and Game Gear copy is split into low then high
(`retrorecomp/cpu.py`). The Mega Drive does not compile that code: its sound CPU is the private SuperZazu copy, whose 16-bit accesses
are already two ordered reads (`megadrive_z80_timing.py`), the pinned `runner/z80_recomp.c` is copied into the project but not in its
sources, and `GENESIS_Z80_RECOMP` is never defined. Nothing to patch; `tests/test_megadrive.py` fails if the build starts compiling it.

| Fix | Machines | Our file | Game stamp that moves |
|---|---|---|---|
| NES PAL: /NMI is sampled at tick 6 of the 16-tick CPU cycle, not 5 (the 2A07's M2 stays low 6.5 master clocks against the 2A03's 4.5, and both lines are polled during phi2; the IRQ sample was already moved by the same two clocks). Derived from the NESdev duty cycle and checked against the later PAL commit of the pinned upstream without copying it; no console measurement. Three PAL games give identical frame, audio and state evidence; the authored vblank sweep detects the NMI one cycle later in 2 of 16 cases | nes | `nes_machine.py` (`_machine`, `_pal_ticks`) | nes |

## Game Boy Advance: patches on the staged engine (spec/gba-170)

The engine is staged per conversion and patched by anchored text replacements (`retrorecomp/gba_patches.py`, applied by
`gba_engine.stage`; an anchor that is not found exactly once refuses the pinned engine instead of patching blindly). The pins
do not move. The 77 patches (47 in 1.7.2; one reads the strict switch once, the last row, 1.15.0; eight take a pending interrupt at the return of an exception, the row before it, since 1.11.1; three route the interpreter bridge through the runtime; six carry upstream fixes since 1.11.0, the last rows of the table; five are new in 1.7.3, the last two rows before the player's seam, and the probe's RAM sampler was rewritten as a helper; four are new in 1.9.0: the counted interpreter fallback of a cable match; three are new in 1.7.5: the hash of the mixed samples) are general: none names a game. They were found by the gate of 5 November 2026 (public vectors,
authored hardware tests and four commercial cartridges; the guest-timed clock and the common end of a bounded run, by the panel of the same week with Pokémon Emerald), kept as small as the defect, and checked after the fact: the eight
authored ROMs that can pass (ARM, Thumb, BIOS, memory and the four save variants) pass with them, and the call-stack fix
changes nothing on three of the four cartridges (same return code, coverage, picture hash and cycle count over 3,600 frames).

| Fix | Measure | File of the engine | Anchors |
|---|---|---|---|
| VRAM mirror: `0x06018000-0x0601FFFF` is `0x06010000-0x06017FFF` | hardware fidelity | `src/gba/gba_memory.cpp` | 1 |
| Save window with no chip reads `0xFF` (8, 16 and 32 bits) | hardware fidelity | `src/gba/gba_bus.cpp` | 3 |
| Save bus is 8 bits wide: a halfword or word store reaches the byte lane its address selects (bus and generated or interpreted `STR`/`STRH`) | hardware fidelity | `src/gba/gba_bus.cpp`, `arm_codegen.cpp`, `interpreter.cpp` | 5 |
| Byte stores to palette and background VRAM write the duplicated halfword; to OBJ VRAM and OAM they are ignored | hardware fidelity | `src/gba/gba_bus.cpp` | 1 |
| Thumb `CMP PC, Rm` (and the other test operations) is not an exception return: no `SPSR` restore, in generated code and in the interpreter | CPU fidelity | `arm_codegen.cpp`, `interpreter.cpp` | 5 |
| Interrupt and software-interrupt entry swap the FIQ bank `R8-R12`; a register-offset operand `Rm = R15` reads the pipeline value, as the generated code does | CPU fidelity | `interpreter.cpp` | 3 |
| Generated call-return stack: the interrupt handler's entry drops the call-return entries it pushed when it finishes (it left them, so a game that takes many interrupts inside deep calls overflowed the 1,024-entry stack and the run aborted) | native code (runtime) | `src/armv4t/runtime_arm.cpp` | 2 |
| The opcode fetch of an instruction is charged with the wait states of before it ran (a store to WAITCNT changes the next fetches, not its own), as the generated code does | CPU fidelity (timing) | `interpreter.cpp` | 2 |
| A scripted key word of a headless run is applied inside the VBlank tick, at one machine cycle in both execution modes; and with `GBARECOMP_RTC_GUEST_EPOCH` set (every check of a conversion, and the player's test switches) the cartridge's RTC starts from that fixed time and advances with the guest's cycles instead of the host's wall clock (the interpreter replay lasts a hundred times longer than the native run, so two runs read different seconds and a game that shows the time differed by a frame, Pokémon Emerald at frame 288; a person playing keeps the host's clock) | harness (the probe host and the player's checks) | `src/runtime/runtime.cpp` | 2 |
| The end of a bounded headless run is one event in both modes: the VBlank where the probe took its state, the first one after the frame counter reaches the limit. The two modes used to end on the counter: the interpreter as it changed, a whole frame before the generated code (Pokémon Emerald, frames 288 and 290, one animation step apart with equal CPU state), then after the VBlank when a machine waiting in HALT goes through the wake-up inside one step (a frame late: Golden Sun), and the generated code when a function returns to the run loop between the frame wrap and that VBlank (no state taken at all: Mario Kart, 600 frames). Both modes now end on the snapshot | harness (the probe host) | `src/runtime/runtime.cpp` | 2 |
| With `GBARECOMP_VBLANK_SNAPSHOT` set (every scenario of a conversion) the probe prints once, at the first VBlank after the frame limit (the same machine cycle in both modes), the guest's cycle count, a hash of work RAM, IWRAM, VRAM, OAM, palette and I/O registers and a hash of the CPU registers (`vblank_snapshot`). The engine's own final `cycles=` is its idle-pump counter, which stops growing after the first seconds of every cartridge (62,191,750 on three), so it was never evidence | harness (the probe host) | `src/runtime/runtime.cpp` | 0 (in the clock patch) |
| A bridge through the interpreter is stopped by no progress, not by length: a routine the generated functions do not cover and that the game runs from RAM (Golden Sun's own loop in work RAM) stayed in one bridge for as long as the game ran, and the cap of 200 million interpreted instructions killed a game that was working. At each VBlank the work RAM (EWRAM and IWRAM) is hashed, and a hash different from the one of the VBlank before restarts the count; a bridge whose work RAM never changes for the whole cap is still stopped and named. The instructions it interpreted stay counted per CPU | native code (runtime) | `src/runtime/runtime_arm_default_aborts.cpp` | 2 |
| A bridge through the interpreter leaves at the VBlank yield point of the generated code (user or system mode, no interrupt in service; `runtime_should_yield()` decides, so the windowed presentation, a bounded run and the player's frame step all see the same event). A game whose own loop is a bridge (Golden Sun) never gave the hand back: a bounded check never ended and the player's frame step, which returns at each VBlank, never returned (packed player: no picture, test killed after 900 s). The call-return stack is left as it was and the runner re-dispatches the address | harness and host (the probe, the player) | `src/runtime/runtime_arm_default_aborts.cpp` | 3 |
| A bridge through the interpreter waits in HALT as the runner does: the runner idles before every dispatch while the machine is halted and so does the interpreter's own loop, but the bridge did neither, so a game whose own loop is a bridge (Golden Sun) went on with its next instruction while the machine should have been waiting for its interrupt; native and interpreter parted at frame 290 to 300 and agreed again from the change on, up to 3,600 frames (equal cycle, memory hash and CPU hash at 300, 500, 800, 1,100, 1,700, 2,200 and 3,600) | CPU fidelity (timing and interrupts) | `src/runtime/runtime_arm_default_aborts.cpp`, `src/runtime/runtime.cpp` | 4 |
| What the probe tells the converter about code a game runs from work RAM: the end of a run can dump the 256 KB of EWRAM as it dumps the IWRAM (`GBARECOMP_EWRAM_DUMP`), and `GBARECOMP_MISS_BYTES` records the 1,024 bytes found at a RAM address the first time it is reached with no generated function (and again for each version of the bytes: up to 256, a new one being one that differs outside the words that have already taken eight different values, so a routine whose caller rewrites its arguments stays one version per code shape), because the work RAM at the end of a run is not the work RAM at the time of the miss. The converter looks for the source of those bytes in the cartridge and keeps numbers only (address, cartridge offset, length); the bytes of code the cartridge does not hold stay in the memory of the conversion and in the generated code of the player's own game, never in the paths library | harness (the probe host) | `src/runtime/runtime.cpp`, `src/runtime/runtime_arm_default_aborts.cpp` | 2 |
| RAM code fragments (at most 64 bytes, compared with the live RAM before entry): bytes of the source declared as `RAM parameter word` in a `[[data_range]]` are not part of the template and are not compared (a routine whose caller writes its arguments into its own literal pool has other values there at every call; the generated loads read them from the live RAM). Only that note is read: the jump-table ranges the finder adds itself keep being compared | CPU fidelity (guard) | `src/recompile/ram_templates.cpp` | 3 |
| The probe's bridge proposes the callees of a routine it interprets (`rr_bridge_callee`: every `BL`/`BLX` target and computed non-return jump, as a miss with count 0; not a return, an exception return or the stop address; exact work-RAM windows; saved once every 32 new targets), with a mark in the call-nesting update that says a transfer closed a call (1.7.3). A recorder of the probe host: it changes which roots a first conversion learns, not what the generated code does with a root; the probe's recorders are pinned with the recompiler's patches by `tests/test_gba_knowledge.py` | native coverage (learning) | `src/runtime/runtime_arm_default_aborts.cpp` | 3 |
| (Finding, not a patch.) The pinned generator `gba_recompile` can loop forever on a wrong ARM or Thumb root that points into cartridge data (a single root of the Minish Cap was enough). We bound it on our side (`GENERATION_TIMEOUT`, `RECEIVED_GENERATION_TIMEOUT`) and convert again without received rows; a report upstream is for the maintainer to post. | A cartridge with one wrong root (Minish Cap): the generator was stopped by the limit and the conversion passed without the row. | `src/recompile/` (not patched) | none |
| A Thumb block transfer with an empty register list stores the instruction address plus 6 (the hardware's value; the interpreter's `stm_pc_store_value` and the generated code's `pc_expr`); the loads of the same class stay as the engine has them, so the vector self-test's class falls from 138 to 76 (interpreter) and 4 to 2 (generated) of the vectors (1.7.3) | CPU fidelity | `interpreter.cpp`, `arm_codegen.cpp` | 2 |
| The sound of a bounded run: the mixer keeps a hash of every sample it produces (`GbaAudio::ring_push`, one place, the 16-bit value in order) and the probe's snapshot line prints it with the sample count, so that the native run and the interpreter's run are compared on the sound too (gate G4). | A conversion's verdict gains `audio` and `audio_samples` next to the picture, the cycles and the memory and CPU hashes. | `src/gba/gba_audio.h` (accessor and member), `src/gba/gba_audio.cpp`, `src/runtime/runtime.cpp` (the snapshot line) | three anchors; none of the recompiler's or the core's, so no path can notice it |
| The player's seam: a driver called by `run_game()` in place of its loop, and the cartridge and system ROM taken from images linked into the executable (`native/gba_driver.h`, added to the staged copy as `src/runtime/rr_driver.h`) | host (the player) | `src/runtime/runtime.cpp`, `src/runtime/asset_picker.cpp` | 6 |
| The link cable on every cartridge (1.9.0): inside a match (a `GbaMultiplayerSession`) an address with no generated function stopped the match ("multiplayer native dispatch entry is missing", `runtime_arm.cpp`: the consoles take turns, so a whole interpreted function cannot be bridged as a single player's run does). The address now asks a hook first (`g_runtime_session_miss_hook`, four anchors in `runtime_arm.h`, `runtime_arm.cpp` twice and `runtime_bus_bridge.cpp`): called from a generated body it resumes the address from the session's own loop, exactly as the session already does for a RAM callback (`runtime_session_ram_dispatch_boundary`: after every machine paid the caller's cycle debt); called from that loop it runs ONE instruction of the reference interpreter (`runtime_force_interp_step`, cycles charged to the console like any instruction's, the next dispatch looks for a generated entry again). Off unless the host sets `g_runtime_session_interp_fallback` (our player does for a cable match, `RETRORECOMP_GBA_LINK_FALLBACK=0` brings the stop back for a maintainer's probe); counted (`g_runtime_session_fallback_entries`, `g_runtime_session_fallback_distinct`, and the engine's own interpreted-instruction count) and the first 32 distinct addresses written to the log. A single player's run and the engine's own multiplayer product are unchanged (the hook is null outside a session). On the author's route with every reviewed root removed the digests equal those of the native build at four checkpoints (the interpreter charges what the generated code charges). To offer upstream: a session fallback switch, with this reasoning | native code (runtime), counted | `src/armv4t/runtime_arm.h`, `runtime_arm.cpp`, `src/runtime/runtime_bus_bridge.cpp` | 4 |
| Carried from upstream without a pin bump (`b8602ad22`, read at head `23f6350`): the SDK string `SRAM_F_V` names an SRAM (FRAM) cartridge; the pinned table had no such entry (`SRAM_V` does not match it) and we pass no save type, so such a cartridge got **no save chip** in its export although our reader reports SRAM | hardware (the save chip) | `src/gba/gba_rom_header.cpp` | 1 |
| Carried from upstream (`c0f3e81ac`): a semi-transparent sprite is alpha-blended even where a window turns colour effects off (the window still hides the layer) | hardware fidelity | `src/gba/gba_ppu.cpp` | 3 |
| Carried from upstream: a HALT ends when `IE & IF` overlap even with the interrupt not taken (IME clear or CPSR.I set); the pin only woke a HALT through the vectored entry. The cable session already woke on `IE & IF` | hardware fidelity | `src/gba/gba_io.h`, `src/runtime/runtime_bus_bridge.cpp` | 2 |
| The interpreter bridge made its data accesses on the raw bus (`Interpreter::step(cpu, *bus, ...)` in `runtime_bridge_interpret`), while generated code and the force-interpreter go through `bus_read_*` / `bus_write_*`, which catch the devices up on an I/O access: a DMA started by a bridged store stole its cycles at a later instruction, so memory and sound differed from the interpreter. The force-interpreter's data adapter now stands before the bridge, which uses it (fetches unchanged). Found on an unused walk of Alien Hominid; checked without a ROM by `tools/gba_bridge_selftest.py`. To offer upstream | CPU fidelity (timing of interpreted code) | `src/runtime/runtime_arm_default_aborts.cpp` | 3 |
| Interrupts at the return of an exception. The generated return (`subs pc, lr, #4` of the BIOS IRQ handler, `movs pc, lr` of its BIOS-call epilogue) charged its cycles while IRQs were still masked and then restored the CPSR, so an interrupt already pending (a second source raised in the handler, or one a BIOS call left pending) was taken one instruction of the interrupted code later than on the ARM7TDMI and in the engine's interpreter, which take it before that instruction. The native run then stayed a cycle off the interpreter and the conversion's final check failed on games with several interrupt sources (five player reports of 30 November 2026). Now: after an IRQ handler returns, `runtime_irq` takes a pending interrupt in a loop at the same host depth (`runtime_irq_once`), never a nested call, so a source that stays raised does not grow the host stack; the interpreter's own IRQ return defers to that loop instead of nesting in its tick (it nested before, one host level a return); the return of a BIOS call takes it by one call. The BIOS call's return runs as the same generated code in the reference replay, so that part changes both runs alike. Checked without a ROM by `tools/gba_irq_return_selftest.py` (authored handlers: a second source, a source raised for 4096 returns with one host level, a BIOS call's return; without the fix all three fail). To offer upstream | CPU fidelity (interrupt timing of generated code) | `src/armv4t/runtime_arm.cpp`, `src/runtime/runtime_bus_bridge.cpp`, `src/runtime/runtime_arm_default_aborts.cpp` | 8 |
| The refusal of interpreted code (`GBARECOMP_STRICT_STATIC`) asked the environment at every instruction of the interpreter replay; the switch is now read once. The runner already refuses the switch together with the forced interpreter, so there it was never true. Zapper, boot, 600 frames: 38,536,608 `getenv` calls before, 88 after, for the same 38,536,521 interpreted instructions and the same final state. Not to offer: upstream made the refusal a build switch on 2 December 2026 (`bb559d9`); this patch goes at the next bump of the pin | host cost of the reference replay; no fidelity change | `src/runtime/runtime_arm_default_aborts.cpp` | 1 |
| A jump into ARM code ignores the two low bits of its address, as the ARM7TDMI's fetch does. The engine cleared bit 0 only, so the common `bx pc` at an address with bit 1 set went on two bytes too far, on shifted words, until one of them was undefined and the run aborted (Donkey Kong Country, Golden Sun - The Lost Age and Mario Golf - Advance Tour, players' reports on 1.15.6). BX, LDR PC, LDM with R15 and the return of an exception, in the generated code, the interpreter and the finder. A routine that reads R15 right after such a jump gets the aligned address; the ARM manual calls these bits undefined, and the vectors' model keeps bit 1, so the vector check no longer compares them in ARM state. Checked without a ROM by `tools/gba_dispatch_selftest.py`. To offer upstream | CPU fidelity | `arm_codegen.cpp`, `interpreter.cpp`, `src/armv4t/runtime_arm.cpp`, `src/recompile/function_finder.cpp` | 10 |
| A full call-return stack is not an error. Each generated call leaves one of 1,024 entries and a host frame; a loop closed by a Thumb `bl` its code never returns through (Banjo-Kazooie - Grunty's Revenge) leaves one a turn until the next VBlank unwinds the host, and the run aborted when a frame held more turns than entries. The far-branch rule of the engine does not see such a loop when its head jumps through a table. Now the callee's first instruction yields as it does at a VBlank, the host frames unwind, and the loop that dispatches (the runner, or `runtime_irq` for a handler) drops the entries: they are hints, a return that finds none dispatches. The guest's state and clock do not change; the depth stays bounded by 1,024. Checked without a ROM by `tools/gba_dispatch_selftest.py`, in the main code and in an interrupt handler. To offer upstream | native code (runtime) | `src/armv4t/runtime_arm.cpp`, `src/armv4t/runtime_arm.h`, `src/runtime/runtime_bus_bridge.cpp`, `src/runtime/runtime.cpp` | 9 |
| An interrupt handler that switches threads: it saves the interrupted thread, writes another one's registers where the BIOS takes them back, and returns to that one. The engine put R0-R3 and R12 of the interrupted thread back afterwards, and the interrupted generated code went on whatever address the handler had returned to: old code on the new thread's stack, until the run aborted (The Ant Bully). Now the BIOS code alone restores the registers, and a return to another address or state keeps the CPU as the handler left it, unwinds the host frames as a full call-return stack does and dispatches the new thread. In a match the registers follow the same rule and the address already did. Checked without a ROM by `tools/gba_dispatch_selftest.py`. To offer upstream | CPU fidelity (runtime) | `src/armv4t/runtime_arm.cpp`, `src/runtime/runtime.cpp`, `runtime_bus_bridge.cpp`, `runtime_arm_default_aborts.cpp` | 9 |
| Bit 4 of the CPSR is always 1 on the ARM7TDMI; the engine let an MSR clear it and stayed in a mode 0 that does not exist. Banjo-Kazooie - Grunty's Revenge writes 0x40000000 there to set the Z flag: the yield at each VBlank, which knows user and system mode only, never came again, so the run went on for thousands of frames past its end. The vectors' model agrees on every MSR vector for this bit. To offer upstream | CPU fidelity | `src/armv4t/runtime_arm.cpp`, `interpreter.cpp` | 2 |

To propose upstream (the maintainer posts): the call-stack fix, the save-bus
fixes and the VRAM mirror, each as a small pull request to `mstan/gbarecomp` with the authored test ROM that shows it. The
`arm-recomp-core` fixes go to its own repository (MIT). A bump of the pin re-checks the anchors before anything else.

## PlayStation: a fix carried on Beetle PSX (1.7.6)

The machine is prepared by anchored text replacements (`psx_beetle.REPLACEMENTS`, applied by `psx_beetle.adapt`; an anchor
not found exactly once refuses the pinned tree). Most of them are the game's own seams (the BIOS from memory, the counters
and the native steps' hook, the Analog button, the CPU state of the trace). Two are fixes of the machine:

| Fix | Measure | File of the machine | Anchors |
|---|---|---|---|
| Loading a quick state gave back five of the GTE's data registers (OTZ, the Z FIFO, register 23, LZCS and LZCR) from the GTE as it was before the load: `GTE_StateAction` restores them through the macros that read the live registers, not from the values just read from the state (the locals `_OTZ`, `Z_FIFO[i]`, `_Reg23`, `_LZCS`, `_LZCR`). Seen on 14 November 2026 by the CPU-state column of the per-frame trace: Ape Escape's F9 continuation differed in the CPU state on 37 of 600 frames, RAM, picture and sound equal | CPU fidelity (quick states) | `mednafen/psx/gte.c` | 4 |
| The state kept LZCR computed from LZCS instead of the register itself, which `GTE_Power` sets to 0 while the computed value of an LZCS of 0 is 32: until a game first writes LZCS, LZCR read 0 before a save and 32 after the load. The state now keeps the register as it is (Beetle's behaviour at power-on is not changed). Seen on Soul Reaver's F9 continuation (14 November 2026): the CPU state differed on all 600 frames, in LZCR alone | CPU fidelity (quick states) | `mednafen/psx/gte.c` | 1 |

**Merged upstream and dropped (28 November 2026).** Both fixes went upstream as the maintainer's pull request
`beetle-psx-libretro#1035` (merged 18 November); with the bump to `b76bfc5` the five replacements are gone and the pinned tree's own
`GTE_StateAction` restores from the state's values and keeps `DR[31]`. The same bump re-fitted one anchor of `cpu.c`
(`BEGIN_OPF(INTERRUPT)` without its semicolon), taught `psx_native.handlers` the new form of the opcode macro, and added
`streams/data_transfer_file.c` and `streams/image_texture_file.c` (MIT) to the compiled files. A bump of the pin re-checks the
anchors before anything else.

## PlayStation, second core: what is taken out of PSXRecomp and written again

The engine's `docs/PROVENANCE.md` names the passages of its runtime that follow another emulator's source. Those that follow Beetle PSX (GPL v2) stay as they are and are credited
([licenses/psxrecomp.md](../licenses/psxrecomp.md)); its authors are replacing them. DuckStation's licence (CC BY-NC-ND 4.0) allows no modified copy, so on the owner's decision of 29 December 2026
**what follows it is not in our games**. `retrorecomp/psxr_parts.py` lists each passage, by line number and SHA-256 of its file at the pin, and nothing of its text. Our builds switch
it off in their copy of the engine, and put one of our headers behind it where the function is needed.

| Passage | Where | In our games |
|---|---|---|
| The edges of a triangle | `gpu_sw_edges.h` (the page does not name it) and a copy in `gpu.c` that nothing calls | `clean/psxr_edges.h`: the first whole point at or right of the exact edge. The same points as before on every triangle tried (535,560,704 rows) |
| The lines a television shows | `display_scanout.h` | `clean/psxr_scanout.h`: the scanlines PSX-SPX gives. NTSC as before; PAL 19 to 306, where it was 20 to 307 |
| The disc drive: when the next sector is told, a Read asked while it reads, a second answer dropped by a new command | `cdrom.c` | `clean/psxr_drive.h` for the three rules and the length of the small delay, `clean/psxr_notice.h` for when a sector is told after an acknowledge |
| Where a voice starts | `spu.c` | `clean/psxr_voice.h`: the block of 16 bytes that holds the address, as before |
| The end mark of a poly-line | `gpu.c` | `clean/psxr_polyline.h`: PSX-SPX's own test |
| PGXP's cache by position, its precise culling, its depth buffer and seams | `gte.cpp`, `pgxp.cpp`, `gpu_gl_renderer.c` | Taken out, nothing in its place: our games never switched them on |

**How they were written.** One agent read the old passages and wrote a contract for each piece: what goes in, what comes out, what a game needs of it. The briefs hold the engine's own field names and argument order,
nothing of the passages: no figure, no formula, no order of steps. Another agent, started for it, had only that contract and PSX-SPX (revision `6d7d1bc1`), and wrote the header and its test. It is a program of the same model as the
first: that it used no memory of an emulator's source is its own word, in its notes, and nothing can show it. `tools/psxr_clean_selftest.py` runs the tests, in C and in C++.
`tools/psxr_drive_selftest.py` drives the engine's own disc drive, with these rules in it, by its registers: suites of commands, a game late by every length up to three sectors, and the sectors it then copies.

**Three values are our choices**, where PSX-SPX gives no figure. None is a measure of a console:

- **3,843 cycles between the acknowledge of a sector and the next one's notice.** PSX-SPX says « a small delay ». It is the time of the 83 instructions its text lists for the BIOS's copy of a sector, run from
  ROM at the cost it gives, and a quarter more. The engine had 500.
- **A Read that names the very next sector goes on without a seek.** The page speaks of the same place and of another one, not of this case.
- **Which second answers a new command drops.** The page settles five pairs and calls the others « unknown ». Ours: a command that has a second answer of its own drops the earlier one, a command that ends with its
  first answer leaves it. The end of a seek is then told after a Setloc sent meanwhile, and one line of ours keeps that Setloc for the next command (`psxr_engine.KEPT_SETLOC`): the engine, which dropped that
  answer, had no need of it. Two things stay the engine's: a command it refuses drops the earlier answer too, and it holds one late answer, so after a Pause and a Stop the Stop's alone is given.

What stays the engine's own: PGXP itself, the following of each point from the GTE to the screen (`pgxp.cpp`), is mstan's own part of the engine, and is in our games as it is made there. Its author says it was written without copying any code, after reading how two other emulators do it
(`docs/ENHANCEMENTS.md`, G1.2, G1.10 and G1.14, which `docs/PROVENANCE.md` says are to be reconciled). It stays as it is, credited, on the owner's decision of 29 December 2026; one of our own can come later.

## PlayStation, second core: the fixes carried on PSXRecomp

`psxr_engine.FIXES` holds our corrections to PSXRecomp. Our builds read a copy of the checkout under `.build` with them applied; the checkout
itself is never written. A correction holds our added lines and their place (a line number, the SHA-256 of the file at the pin), none of the
engine's text; at a pin where that file changed, the build stops.

- **A call right after a load of its own link register** (`runtime/src/dirty_ram_interp.c`, 22 December 2026). In `beq; lw ra; jal`, the
  interpreter gave `ra` back to the load when the call's delay slot started, over the link the `jal` had just written. The callee then
  returned one call too high and its caller's frame was never released. The BIOS shell of the SCPH-5501 and SCPH-5502 does this at
  `0x80047268`: 40 bytes of stack were lost and the console's introduction stopped before the game. Reproduced without a BIOS by three
  short programs in the engine's own `test_interp_load_delay.c`; with the fix that test passes whole and both BIOSes play their
  introduction and start their game. Not offered upstream yet; still needed at the pin of 26 December 2026 (looked at again there).
- **Where the drive is on a disc with music** (`runtime/src/cdrom.c`, GetlocP, 26 December 2026). When no music played, the answer was track 1,
  index 1, wherever the pickup was. Sub-channel Q names the track there, and index 0 in its gap, with a time that runs down. Tomb Raider II seeks
  into the gap before a piece of music and waits until the drive says that track and index 0, ten times, before it plays it: it stayed black
  after its title, on every path. The engine already finds the track of a place for its Play command; the answer uses that now. With the fix the
  game goes on to Lara's home. Not offered upstream yet.
- **A branch right after the load of the register it reads** (`recompiler/src/code_generator.cpp`, 29 December 2026). The console gives it the old value, as the engine's interpreter does; the translator did so for every other instruction, and wrote
  « UNMODELED » in its log for this one. Tekken 3's drawing does it twice (`0x800374FC`, `0x80037728`): it tests a value of the GTE taken in the slot of the branch before, and with the new value it turned over the depth offset of some polygons seen
  from behind. A few lines hold back every load of a block, and one in a branch's slot, until the next instruction has run: branches, a second load of the same register, LWL and LWR. Of the panel's eleven discs, Tekken 3 alone has the shape. In a fight, with and without it, the difference is small: at most 29 points of a picture, at the edge of hair or a collar, and another draw of its random numbers. `tools/psxr_vector_selftest.py`, `tools/psxr_translator_selftest.py`. To offer upstream; nothing is sent.
- **A BREAK that the game handles itself** (`runtime/src/dirty_ram_interp.c`, one line, and `native/psxr_machine/psxr_break.h`, 1 January 2027). The engine's interpreter gives it to the game's handler; its translated code passed over it, in silence at our
  pin, counted and logged since its #1268. F1 2000 checks the value its handler leaves: with its second program translated it stopped at once, on mstan's master `d11a2fbf` too. The handler now runs inside the translated function, by the engine's own interpreter, and
  the function goes on when it comes back to EPC+4; anything else is told apart (`tools/psxr_break_selftest.py`). To be removed the day the engine does it itself: that line of `psxr_engine.FIXES`, the file, and `RR_OWN_BREAK` in `psxr_translated.h`.
  A shorter form of it is in our drafted answer to its issue 1256; nothing is sent.
- **A sector told before the one that waited** (`runtime/src/cdrom.c`, `process_read_stream`, 29 December 2026). After an acknowledge, the engine leaves a small delay before it tells a sector that waited. One that came off the disc
  during that delay was told at once: it took the place of the sector the game was about to copy, or passed before the older one. It waits for the end of the delay now, as the public documentation says of « the next interrupt ». The
  engine's own delay is 500 cycles, so it had the fault for a 450th of the moments; ours is 3,843. Found by `tools/psxr_drive_selftest.py`. Not offered upstream yet.
- **An answer of the drive taken before its interrupt** (`runtime/src/cdrom.c`, `psxr_engine.TOLD_TOGETHER`, 29 December 2026). The engine fills the flags of an answer, then holds its interrupt for 5,000 cycles. What a game
  read or acknowledged in between never had its interrupt; on a console the flags are the interrupt's. Resident Evil 2 empties the drive there (PsyQ's CdFlush, before its first file), and its library waited for ever for the
  answer to a GetStat: a black game, interpreted or translated. Of the rest, PSX-SPX says that the response is there first, that it « can be read immediately » when the busy bit ends, and that the interrupt comes
  « 1000-6000 cycles later ». Ours is the careful choice and not that order: until the interrupt is due, the flags, the response and the bit that says there is one show nothing, the command of a first answer is still busy,
  and an acknowledge leaves it all. Whatever a game waits for, it finds the answer whole; it may see it up to 5,000 cycles later than a console shows it. No interrupt moves. `tools/psxr_drive_selftest.py`: the drive emptied at any
  moment, games that poll the flags, the response bit or the busy bit with no interrupt, a command written and a quick state taken in that time. Six of the seven engine tests of the
  drive look at an answer before its interrupt is due, and pass once they wait for it. Not offered upstream yet.
- **A quick state saved while an interrupt waits** (`runtime/src/traps.c`, `psx_scheduler_run`, 26 December 2026). After a load, the engine takes the
  interrupt check of the block it goes on with before it enters any code. A run that was not saved takes it one call deep; there, a switch of threads
  asked by the interrupt's handler waits for the end of the block, while at the outermost level it is made at once and the block's work is lost. Metal
  Gear Solid, saved in its waiting loop, came back two instructions and 13 clocks short, and its loop then turned another number of times. A game entry
  makes that check itself, so with the fix it is left to it; for any other code the check stays here, made at the depth of the run that was saved.
  With it 300 frames are equal, RAM and picture, at the two moments that failed. Not offered upstream yet.
- **A quad drawn otherwise with PGXP** (`runtime/src/gpu.c` and `gpu_gl_renderer.c`, 29 December 2026). A straight textured quad is drawn as a rectangle; when PGXP knows its four corners, as two
  triangles, in the console's memory too when the CPU draws beside the card. A few points then differ, which a game may read back. The CPU keeps the rectangle and the card alone has the
  triangles. Tekken 3: 2 digests of 42 differed, none now; `tools/psxr_card_selftest.py`. To offer upstream; nothing is sent.
- **A hidden run held at its first frame** (`runtime/src/debug_server.c`, 29 December 2026): one line, for the value `1h` of the engine's own `PSX_X_DEBUG_PAUSE`; in the build of
  the checks alone. Asked over the network, the pause came some frames later, more on a busy PC. Not for upstream unless it wants it.
- **What a port answers** (`runtime/src/sio.c`, 1 January 2027): one function at its end, for the conversion's check of a light gun, which no function of the engine gives back. Not for upstream.
- **A memory card that is not written** (`runtime/src/memcard.c`, 29 December 2026): three lines, for a match, where the card is the host's. Not for upstream, which has its own way.
- **MSAA** (`native/psxr_machine/psxr_card.h`, 28 December 2026): a few lines let our window give the engine's surface several samples a point, and have the part
  that is read resolved first; a point whose corner a triangle does not cover takes its texture from a covered place (since 29 December 2026: before,
  short dark dashes stayed in the background of Tekken 3). Nothing of the engine's drawing changes without it.
- **A branch in the card's shader** (`psxr_engine.THREE_POINT`, 28 December 2026): the 3-point texture filter, beside the engine's own filters. It corrects
  nothing; our own window alone asks for it.
- **A veil drawn twice by the graphics card** (`runtime/src/gpu_gl_renderer.c`, `cpu_raster_required`, 28 December 2026). When the CPU and the card both
  draw (`gl_renderer_set_cpu_auth_dual`, which the engine has for its network play), a picture sent by the game waits until the card's next draw. The CPU
  had drawn that next veil in the console's memory by then, so the card received the picture already veiled and veiled it again: 6 where the console has 12,
  and the same for lights and for a copy over itself. The picture is now given to the card before the CPU draws. Only what is shown was wrong, never the
  console. Found by the review of our graphics rows. `tools/psxr_card_selftest.py` compares the card with the console's memory, point for point, on an
  RTX 3090 so far. Not offered upstream yet.

One call of the engine is also answered by an empty function of ours when it is compiled, with no change to its text (`psxr_window.STATE_HOOKS`):
`cdrom_accelerate_after_savestate`, which cuts every wait of the disc drive to 4,096 cycles for 180 pictures after a quick state is loaded. It shows the
next picture sooner when a state was taken during a read, but the game then takes another way than the console that was saved (Resident Evil: Director's
Cut, 26 December 2026: every part equal at the load but the drive, another RAM from the first frame; without it, 300 frames equal). Not offered upstream.

What follows corrects nothing, it is only quicker. A game made with `RETRO_RECOMP_PSXR_REFERENCE=1` has the engine's own way of all of it, and
`tools/psxr_speed_selftest.py` compares the two. To offer upstream; nothing is sent.

- **The CPU's picture by rows** (`runtime/src/gpu_sw_renderer.c`, 26 December 2026). A few lines in the engine's loops hand a whole row to
  `native/psxr_machine/psxr_rows.h`, which follows their arithmetic and is under the engine's terms, with its author's permission. The engine's loops stay in the file.
  Since 29 December 2026 a textured triangle is drawn whole there, eight points at a time.
- **The clock of translated code** (`native/psxr_machine/psxr_translated.h`, given before each file of it, 28 December 2026; one line in
  `runtime/include/psx_cyc.h`). Its `psx_cyc_charge` asks six questions at every charge. A translated function holds the clock back from its first line to its last, so there the
  charge is an addition: the engine's file is read a second time under other names, with that addition in the place of the questions, and none of its text is ours or kept here. A function without that guard keeps the engine's way, and the builds of a conversion's checks ask every question again.
- **PGXP switched off** (the same file, the same day). Translated code called one of its functions after nearly every instruction, to be told that it is off. It
  reads the switch the engine already shows it (`psx_pgxp_plain_enabled`) and calls only when it is on.
- **PGXP switched on** (`native/psxr_machine/psxr_precision.h`, included by the same file and, for what it shows of its own, by `runtime/src/pgxp.cpp`, 29 December 2026).
  Nearly every value a game moves stands for no place on the screen, before and after, and the engine's function was called to write that again. Translated code sees it
  first and calls the function only where a place is at stake. The file follows the rules of `pgxp.cpp` and is under the engine's terms, with its author's permission. Only in the engine's plain mode (no arithmetic mode, no source followed, no render pass).
- **The instruction cache** (the same file, the same day). The engine's `psx_icache_fetch_interp`, which sees a line that is there without a call, was kept
  for its interpreter; translated code uses it too.
- **The count of translated instructions** (the same file and two lines in `runtime/src/execution_counts.c`, the same day). It was an addition locked against
  other threads, by a call, at each piece of code, though only the game's own thread adds. That thread now keeps its sum, and the engine adds it when asked.

## Commodore Amiga: a picture fix carried on vAmiga (1.7.7), merged upstream

vAmiga's Core is prepared by anchored replacements (`amiga_vamiga.REPLACEMENTS`, and since 1.7.7 the picture-only ones of
`amiga_vamiga_display.REPLACEMENTS`, applied after them; an anchor not found exactly once refuses the pinned tree). Two of them were
fixes we offered upstream. Both are in v5.1 (pull requests #1036 and #1039, merged on 22 November 2026), so they are no longer carried:

- `Texture::clear` added the cycle offset twice and wrote past the texture on the last cycle of a short PAL line (a crash with MinGW).
- In dual-playfield mode a playfield whose `BPLCON2` priority is above 4 was drawn transparent on every chipset; AGA's Lisa draws it
  (Pinball Illusions' title was black).

Our two other pull requests of the same day (#1037, the A1200 scheme choosing its bank map, and #1038, a manual page) are in v5.1 too; the A1200's
bank map is no longer set by `amiga_session.cpp` as well.

Since 1.15.0, a third layer, `amiga_vamiga_ports.REPLACEMENTS` (between the picture's and the session's), carries the CD32
pad: vAmiga's joystick has three buttons, and the CD32 installs read seven through the pad's serial protocol. It is our own
addition, off unless the session turns it on; it could be offered upstream as a new device of the control port (on Arthur's word).

Since 22 December 2026 the picture's layer carries a fix that could be offered upstream too: the words of an AGA wide fetch drawn after the
end of the line no longer cover the last pixels of the line (`rrWordAt`; Pinball Illusions' table, [AMIGA.md](AMIGA.md)).

## NES: a PAL NES 2.0 header carried on nesrecomp (1.7.9)

The staged copy of `common/nes_cart.h` is prepared by one anchored replacement (`nes_codegen.patched_cart_header`, used by the compiler's
stage and by the machine; a line not found exactly once refuses the pinned tree).

| Fix | Measure | File of the machine | Anchors |
|---|---|---|---|
| `nes_cart_variant_supported` refused every NES 2.0 header whose timing field is not 0 or 2, so a PAL (1) dump failed with « unsupported cartridge metadata » in the compiler and in the runtime although the converter models PAL itself. Only Dendy (3) is refused now. | A Super Mario Bros. 3 header rewritten as NES 2.0 timing 1 stopped in the compiler of 1.7.8 and converts now (pass 1, no interpreted cycle); the state key does not move | `nes_codegen.py` | `c->nes2 && c->timing != 0 && c->timing != 2` |

The engine's master already has this: its check refuses only timing 3 (read on 16 November 2026 on `common/nes_cart.h`; it came with its own PAL
work after our pin). Nothing to propose upstream; the patch goes when the pin moves past that work.

## PC Engine: our patches of the pinned engine (1.9.0)

Until 1.9.0 no engine source was patched. Since then the game compiles our copies `native/pce_engine/{pcm,scanline,video,raster}.cpp` (and, from the pin `14098c9` of 28 November 2026, `runtime.cpp` and `block.cpp`) in place of the engine's
`runtime/src/` files of the same names (`pce_build.PATCHED_ENGINE_FILES`, `engine_patch_lines`, `stage_engine_patch`; the game's CMake marks the pinned file as header-only and
adds ours to `pce-runtime`). The SHA-256 of the pinned original our copy was made from is recorded there and checked whenever the engine is fetched
(`verify_patched_base`), so a bump of the pin that touches the file stops the build and asks for a review of the patch. The file is a game-role input
of the PC Engine stamps and of the simulation identity (`native/pce_engine/pcm.cpp` in `stamp_inputs.py`). It is the owner's decision (20 November 2026)
to carry it ourselves and not to offer it upstream first (« pour le PC Engine, on va juste le faire pour nous »).

| Fix | Measure | Our file | Edits |
|---|---|---|---|
| `AudioOutput::advance_to` runs after every retired instruction (`Bus::sync`). With no CD and no sample due it still brought the CD audio source's phase fields (`silent_source_to`), its cursor and the sample clock up to date, and called the CD transport's `advance_to` (which returns at once): about 31 % of the engine's frame in a sampling profile of Blazing Lazers (main `4aafb3fd`, 20 November 2026). A HuCard has no CD, ADPCM or CD audio: those fields are read by nothing. | frame cost only; the output is unchanged (below) | `native/pce_engine/pcm.cpp` | patch 1 skips `cd.advance_to` while the transport is off; patch 2 returns before the CD source updates when the CD, its transport, CD audio and ADPCM are all off and the timing is not the legacy one; patch 3 adds `settle_silent_cd_source(Bus&)`, the same three calls in the same order at the last tick `advance_to` saw. The host calls it before it reads the engine's whole state (`pce_machine_state_save`, `pce_snapshot_save`, the snapshot probe), so a checkpoint is what it was when every instruction updated the fields. |

Three more edits of the picture and raster code, from the same profile (the owner's go for the whole wave, 20 November 2026). Each is one marked edit of one file and
changes the cost, never the output:

| Fix | Measure | Our file | Edit |
|---|---|---|---|
| `VideoOutput::pixel` converted the palette word of every dot with an out-of-line `vce_rgb` (about 11 % of the frame with the dot's own bookkeeping) | frame cost only | `native/pce_engine/scanline.cpp` | patch 4: with the colour output (VCE control bit 7 clear) the three 3-bit levels are read from a table built at compile time with `step * 255 / 7`, the formula of `vce_rgb`; the grey output still calls `vce_rgb` |
| `scanline_indices` called `background_pixel` for every pixel of a line, which divides twice by a variable and reads the descriptor and both pattern words from VRAM again (about 12 % with `Vdc::read_vram` out of line) | frame cost only | `native/pce_engine/video.cpp` | patch 5: the three words are read once per tile, at the first pixel of the tile, in the same order (descriptor, low, high); the line's rows, the shifts and the colour are the original expressions. The VRAM bus latch ends the line as before (a repeat re-reads the same words after the descriptor read that sets the latch, so an address past the VRAM returns the same value). The copy keeps the engine's `-ffp-contract=off` for this file (`PATCHED_ENGINE_OPTIONS`) |
| `Vdc::advance_raster` took `hclock % divider` with a variable divider at every step (the divider is 2, 3 or 4) | frame cost only | `native/pce_engine/raster.cpp` | patch 6: the remainder as a mask for 4 and 2, a division by the constant 3 otherwise |

One more edit, of the same file as the first, for the PC Engine CD's multiplayer (21 November 2026, step 3; the lead's condition: the HuCard output stays identical, proved by an A/B
of two HuCard games and by the snapshot self-test):

| Fix | Measure | Our file | Edit |
|---|---|---|---|
| A disc machine's multiplayer digest must read the CD drive and the ADPCM unit (sectors, interrupts, end flags decide the guest's future) and the engine already lists those fields once, in its checkpoint (`AudioCheckpointAccess::cd` and `::adpcm`, private to `pcm.cpp`). | none: no instruction path changes | `native/pce_engine/pcm.cpp` | patch 7 adds `checkpoint::write_cd_digest(Writer&, const Bus&)`, those two accessors and nothing else, declared in `native/pce_machine_internal.hpp`; only a disc machine's digest calls it (`native/pce_snapshot.cpp`), a HuCard never does. A field added to the engine's lists at a new pin is hashed without a copy of the list. |

At the pin `14098c9` the four originals of the picture and audio patches did not change, so the copies are the same files.

One more patch, with the new pin (28 November 2026, patch 8):

| Fix | Measure | Our file | Edits |
|---|---|---|---|
| The new `pce::DiscOrigin` observer (disc byte ancestry, attached only by the engine's own developer hosts) is asked for at every bus read, write and code fetch, in every build: `disc_origin()` lives in another translation unit and a game is built without link-time optimisation. | trial of 27-28 November 2026, Windows, quiet PC, engine figure: Blazing Lazers +3.0 % and Lords of Thunder +1.0 % (+1.8 % in the player's loop) with the calls; +0.35 % and -0.3 % without them. Host CPU time only. | `native/pce_engine/runtime.cpp`, `block.cpp` | patch 8: the two observer calls of `Bus::read` and `Bus::write`, the `DiscOriginFetch` of `Bus::fetch_code`, the disc-offset computation of the CD data port and the two calls of the block transfers are removed. The scope in `step()` stays (our loop calls the generated and interpreter entries directly). |

Five more patches from the frame-cost study of 1 December 2026 (a sampling profile of Blazing Lazers, Lords of Thunder and Akumajō Dracula X: on a disc machine the drive's
and the ADPCM unit's clocks were about 31 % of the frame, the per-instruction bookkeeping 11 to 17 %). The owner's go for all five the same day. Each changes
the cost, never the output: see the proof below the table.

| Fix | Measure | Our file | Edit |
|---|---|---|---|
| `CdControl::advance_to` runs at every sync of a disc machine, three times through `Adpcm::advance_to`, and almost never has an event due | the drive's clock was 17 % of a disc frame (profile) | `native/pce_engine/scsi.cpp`, `adpcm.cpp` (new copies) | patch 9: when none of the four deadlines its loop reads is due, it only moves the clock (the loop's own test); `Adpcm::advance_to` does not advance the drive again to the time its previous pass just advanced it to, unless the DMA read the drive in between |
| `begin_instruction` synced every device to the time `retire` had just synced them to | half of the 11 to 17 % of bookkeeping | `native/pce_engine/raster.cpp` | patch 10: `retire` marks (this bus, this time) when its interrupt service did not move the clock; `begin_instruction` skips its sync only for that mark, and the host forgets it whenever it replaces the state (`rr_forget_sync`: a new machine, a reset, a quick state, a rollback snapshot) |
| `Interrupts::advance_to`, an out-of-line call twice per instruction, almost always only stores the time | 3 to 6 % | `native/pce_engine/raster.cpp` | patch 11: `Bus::sync` stores the time in place when the interrupts are on, the clock does not go back and no timer edge is due (the function's own three tests); otherwise it calls the function |
| `CdAudio::Cursor::observe` runs at every sync of a disc machine and nearly always returns at its first test | 4 % of a disc frame | `native/pce_engine/pcm.cpp` | patch 12: the same test (no reset request, the same provider, five drive fields unchanged) is made before the call |
| `observe_bus_access` is called at every bus read and write and returns at once unless a `pce::BusTrace` is attached, which no game does; its test reads a variable private to `bus_trace.cpp` | about 1 % | `native/pce_engine/runtime.cpp`, `block.cpp` | patch 13: the calls are made only while `pce::rr_bus_observer` is set: false in a game, set by our CD comparison probe (`native/pcecd_mame_probe.cpp`), which hooks that observer |
| Players' reports of 13 December 2026: the run stopped when a game asked the CD directory with a byte that is no BCD (Double Dragon II sends `$1A`, Valis IV `$5E`) or asked CD audio to play from a track past the last one. Mednafen's drive reads the byte digit by digit, answers lead-out for a position past the last track and refuses a directory track past 99. | nine reports, both messages | `native/pce_engine/scsi.cpp`, `cdda.cpp` (new copy) | patch 14: those cases answer as Mednafen's `DoNEC_PCE_*` commands; a run that stopped goes on, an answer that was given is unchanged |

**Proof of identity.** (1) A synthetic comparison with no ROM (a private study tool): six seeds each write their own HuC6280 program (random writes and
reads of the VDC, VCE, PSG, timer and interrupt ports and, on a System Card board with the CD transport and ADPCM, of the drive's and ADPCM ports; interrupts,
speed switches, block transfers) and run 1.5 million interpreted instructions on a HuCard and on a disc machine. Between instructions the disc machine also gets
what a drive does and the program cannot ask for: audio commands between two CD audio source edges, and data phases with a waiting sector that the ADPCM's DMA
reads. The hash covers every instruction's CPU and device clocks and flags, every frame, every PCM sample and the engine's whole checkpoint every 200,000
instructions. Without the patches, with each one alone and with all five: the same hashes (2,650 frames, 3.9 million samples, about 8,000 interrupt entries,
28,000 drive signal changes, 1,820 audio commands and 688 data phases set, no fault). A `BusTrace` attached through `pce::step()` records the same 12,224 events
once our probe flag is set, and none with it clear, as patch 13 intends. Deliberate breaks make it differ: the drive's command events left out of the early
return (9), the drive not advanced at the end of an ADPCM pass (9), no sync at instruction boundaries (10), the timer edge test dropped (11), the cursor never
observed after a sync (12). Two guards are defensive and no break of them shows: a drive read by the DMA schedules nothing at the current time (9), and nothing
moves the CPU's clock between `retire` and the next `begin_instruction` (10). (2) The three games of the study, converted with the patches (0 instructions
interpreted on every route, equal to the all-interpreted reference): each game's project rebuilt with the copies of one variant only, its three routes replayed
(25,200 frames on the card, 25,200 of the discs' 28,800), the per-frame trace (CPU, RAM, picture and sound hashes), the final report and the saved quick state
(the engine's checkpoint) byte-equal without the patches, with each alone and with all five. Blazing Lazers' hashes are also those of its 1.10.0 report.

Patches 9, 11 and 13 are prepared for upstream in their upstream form (the same edits in his files; for 13 an
inline `bus_trace_attached()` in `bus_trace.hpp` instead of our flag), checked with the same synthetic comparison on his tree alone (`14098c9` with and without
them: the same hashes, the same trace); nothing is posted without the owner's word. Patches 10 and 12 stay ours: 10 needs the host to forget the mark, 12 touches a file we carry anyway.

Nothing to propose upstream before the first measure; if any of it is offered later, it is these files (and the added function of patch 7) against the head of that day with the digests below as the proof.

## PC Engine CD: our own disc provider beside the engine's reader (stage 1 of its profile)

The pinned engine (ABI 29; `sector.cpp` unchanged from `6bb848e` to `14098c9`) reads a disc through `runtime/src/sector.cpp`. For a game that holds its disc inside its executable, that reader needed three
changes at once, and the engine stays as it is: the game links **`native/pcecd_disc.cpp`, a sector provider of our own** (it implements the engine's public
`pce::SectorProvider` and attaches through `CdControl::set_sector_provider`, which the engine documents for providers other than its own), and it does not compile the
engine's reader into a different shape. What the provider does that the engine's reader does not:

| Need | Engine's reader | `native/pcecd_disc.cpp` |
|---|---|---|
| A CHD of **version 4** (11 of the 42 CHD of the maintainer's library) | refused: `chd_metadata` requires the 124-byte version 5 header (`be32(header + 12) != 5`) | libchdr reads versions 1 to 5; the provider asks it for the header and the `CHT2` or `CHTR` track records, and accepts 4 and 5 |
| **No DLL beside the game** | loads libchdr as a shared library by path (`LoadLibraryExW`, `dlopen`) | libchdr (pinned, BSD-3-Clause) linked statically as `chdr-static` |
| The disc **inside the executable** | a whole file named by a path; hashes the whole file at open (hundreds of megabytes) | `length` bytes of a file at `offset` through libchdr's core-file callbacks; the converter gives the digest it computed |

The numbering of sectors, the classification of tracks and the errors a guest can see are the engine's (the same rules, written again): `tools/pcecd_disc_selftest.py`
compares the provider with the engine's and finds them equal on the version 5 discs tried, audio included (Ys III, Lords of Thunder and an authored set of CHD, ISO and embedded forms), and equal to the
pure-Python reader of `retrorecomp/cd_chd.py` on version 4 (Dracula X, Valis IV). The ISO of the engine's reader is read the same way. Nothing here is offered upstream yet: a
version 4 header in the engine's reader would be a small change against the head of that day, on the maintainer's word.

## Nintendo 64: patches carried on Mupen64Plus-Next (1.9.0)

The pinned core is prepared by anchored replacements (`n64_core.REPLACEMENTS`, applied when the core is adapted; an anchor
not found exactly once refuses the pinned tree). Since 1.9.0 some are for speed only, the same results on every frame:

| Patch | Measure | File of the machine | Anchors |
|---|---|---|---|
| `set_rounding` called `fesetround` before every FPU operation; with llvm-mingw that rewrites the x87 control word and MXCSR each time (about 13 % of a Super Mario 64 frame's main thread). On x86-64 with GCC or Clang it now reads both rounding fields first and returns when they already hold the guest's mode | Same evidence as main on three games (11,200 frames each); engine −13.3 %, loop −19.0 % (Super Mario 64, quiet PC) | `mupen64plus-core/src/device/r4300/fpu.h` | the head of `set_rounding` |

To propose upstream (the maintainer posts, on Arthur's word): the rounding check, as a small pull request to
`libretro/mupen64plus-libretro-nx`; it helps every build whose `fesetround` is costly. A bump of the pin re-checks the anchors
before anything else.

Merged upstream, 7 December 2026: [mupen64plus-core pull request 1210](https://github.com/mupen64plus/mupen64plus-core/pull/1210) (`eb40331`, "savestates: save the addresses of the two queued AI DMAs (version 1.10)"), from our pull request of 15 November 2026. It writes `ai.fifo[0].address` and `ai.fifo[1].address` into the core's own state and raises its format to 1.10. We do not carry it as an anchored replacement: our quick state keeps the two addresses itself, in the extra block of `rr_n64_core_extra` (`native/n64_machine/n64_cpu.c`), so nothing in `n64_core.REPLACEMENTS` is to be removed. The pinned tree (`15bada8`) and the head of `libretro/mupen64plus-libretro-nx` of 24 November 2026 (`8623e49`) still hold the 1.9 format (`savestate_latest_version = 0x00010900`): the change reaches the libretro core only when it syncs its copy of `mupen64plus-core`. At a bump to a revision that holds `0x00010A00`, the two addresses may leave our extra block (a smaller block, so a new quick-state format that refuses old states cleanly), once the Banjo-Tooie resume check shows the same frames as before; until then the block stays, and keeping it does no harm (it restores the same values the core restores).

## The shared 68000: what the review of 22 December 2026 found (1.20.0)

The pins do not move. Every rule is an anchored replacement of our copy, written from the Motorola manual or seen on the machine, never an
upstream change; described in [CPU_68000.md](CPU_68000.md) and [UPGRADES.md](UPGRADES.md).

| Fix | Machines | Our file |
|---|---|---|
| `NEGX` with X set borrows on a zero operand too (`flags_sub` of the pinned `runner/m68k_interp.c` looks at the operand alone) | every machine of the chain; the Mega-CD's engine, whose text is the same | `megadrive_rules.STATE_RULES` |
| Every word the pinned decoder names and the 68000 does not define is the illegal instruction (7,424 beyond the 390 of 1.6.6) | the same; on the Mega-CD through a patch of `m68k_decode_68000` | `native/md_exception_decode.h`, `megacd_patches.py` |
| The program counter keeps its upper byte where a program sees it (`LEA`, `PEA`, pushed addresses) | Mega-CD, both 68000 | `megacd_patches.py` (`COUNTER`) |
| `TAS` on memory loses its write on the console | Mega Drive, 32X, Mega-CD (main 68000 only) | `megadrive_bus_rules.TAS_RULES`, `megacd_patches.py` (`TAS`) |

## Deferred

Upstream work that is worth having but not taken yet, with the event that brings it back. Time measurements need a
quiet machine, so anything that has to be timed waits for that.

| Topic | Upstream | Why not now | Trigger |
|---|---|---|---|
| SNES: idle detector with hash buckets | snesrecomp (`interp_bridge.c`) | Same behaviour, faster lookup instead of a linear scan per instruction. Needs a timing measurement. | Next SNES performance pass, with an A/B comparison of frame fingerprints. |
| SNES: APU advance by blocks | snesrecomp | State of the SPC700/DSP and the sound must be proven equal before any timing. | Same pass. |
| NES: larger known-cartridge database | nesrecomp (195 entries to 3,825) | Its record structure changes and the provenance must be written down. | Before widening NES compatibility. |
| NES: Famicom Disk System | nesrecomp, about thirty commits | Needs a bump (18 anchors break), a player-supplied BIOS, a Disk action in the host kit and a full NES requalification. Upstream excluded the FDS from its own validation. | A decision to support the FDS. |
| Mega Drive: revision bump | segagenesisrecomp, 106 commits | 6 anchors break, including the divide and clear helpers in `m68000.py`, which Neo Geo and CPS-1 share. The rest duplicates what we have. | A fix of theirs that we need. (The Mega-CD, once the reason expected, came by another engine: the segacdrecomp row above.) |
| X68000: paired-bit OR in the graphic layer, and text transparency tested at one priority (px68k-libretro pull request 228, GPL, rewrite from description only) | px68k-libretro | The first part changes a behaviour the pull request itself calls unsure in other emulators (it picks one of the two likeliest readings of the documents); the second turns the text transparency test on at one priority so that a game's water composites. Neither has a reference here: the two games it names are not in our test collection, and no document of the machine settles the first. Not adopted. | A game of the collection that shows the problem, or a document of the machine that gives the behaviour; then write it from that, list it in `provenance.json`, and add a reproducer like `tests/test_x68000_sprite_dirty.py`. |
| Neo Geo: static sweep of the second megabyte of a 2 MiB program ROM | geolith-libretro (the mapping) and our generator (`neogeo_codegen.generate`) | For a program ROM of at most 2 MiB the window at `0x200000` never switches (`banksw_addr` starts at `0x100000` and `data & banksw_mask` is 0), so the second megabyte could be swept like the first. Measured on 29 October 2026: 1 set of 4 at 2 MiB runs code of it in the counted interpreter (Twinkle Star Sprites, about 1.4 million instructions, 0.4 %, 3,043 sites, only in a versus game), none of the 15 larger sets measured. Cost, generate-only on the real ROMs: step sources +65 % and index +89 % for Twinkle Star Sprites (Python generation 17 s to 65 s), +16 % and +19 % for The King of Fighters '94; about +15 to +35 % of the conversion time on the 18 of 68 exports at 2 MiB. Cost against gain does not justify it while the interpreter use is counted and shown. | Further 2 MiB sets measured with such code in the interpreter, or a cheaper sweep (only runs that look like function bodies) or a cheaper compilation of the steps. Details: [NEOGEO_LOG.md](NEOGEO_LOG.md#fallback-measured-on-exports-and-an-attract-route-for-the-bios-restart--29-and-30-october-2026). |
| llvm-mingw `20261020`, CMake 4.4.5 | toolchain | Corrective versions; nothing needed. | The next toolchain change. |

## How to record a review

After running the check, in one change:

1. Run `python -B tools/check_upstreams.py` and read the commits of every row that is ahead (see "How to check an
   upstream").
2. Update the line "Last full review" at the top with the date, and the last column of the second table with the
   date's verdict for each upstream: keep, patch, bump, or new finding. Put the ahead count in the verdict.
3. If a pin moved, change it in the code first, then both tables here (short and full hash); the test fails until
   they agree. Add the bump to the release notes and, if the qualified paths of a machine lapse, to
   [COMPILATION_LIBRARY.md](COMPILATION_LIBRARY.md).
4. A fix taken as our patch goes in "Fixes carried as our own patches" and in [UPGRADES.md](UPGRADES.md); a decision to
   wait goes in "Deferred" with its trigger.
5. Run `python -B -m unittest tests.test_upstreams`, `python -B tools/prepare_publication.py --tracked` and
   `python -B tools/check_doc_links.py --public`.

The review date lives on this page only. The tool shows where upstream stands today; this page says what we decided
about it and when.
