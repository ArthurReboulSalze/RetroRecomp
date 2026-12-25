# ScummVM runtime patch (GPL-3.0-or-later)

This folder is a **derivative of ScummVM** and is licensed under the **GNU General Public License, version 3 or (at your
option) any later version** (full text in [LICENSE](LICENSE)). It is separate from Retro-Recomp's own code, which is MIT:
nothing here is compiled into the converter, and the converter's MIT code does not include or link any of it. The converter
only starts the build of the patched ScummVM (a separate program) and appends the player's game files to the result.

ScummVM itself is not in this repository. The build fetches the pinned release from <https://github.com/scummvm/scummvm>
(the tag and commit are declared in `retrorecomp/scummvm_build.py` and listed in `docs/UPSTREAMS.md`) and applies the patch
series below. ScummVM is the legal property of its developers (see the COPYRIGHT file of the ScummVM tree). FreeType, built
with it, is under the FreeType License (FTL).

## Patch series

| Patch | What it does |
|---|---|
| `patches/0001-retrorecomp-pack-launch-nodialog.patch` | A read-only file system (`backends/fs/packed/`) that serves `pack:\` from files stored byte for byte at the end of the executable; started with no argument, an executable that carries a game runs it with its configuration, saves and log in `datas/games/<Game>-<id>/` next to it, and the interface language of `datas/Retro-Recomp.ini` (en, fr, de, es, it; anything else gives English) as ScummVM's GUI language; the platform creates no folder outside `datas/` in that mode; no modal window (assertions and runtime errors go to stderr, SDL message boxes are skipped under `RR_NO_DIALOGS`); an authored self-test of the pack streams (`RR_PACK_SELFTEST`). |
| `patches/0005-retrorecomp-game-profiles.patch` | Custom settings per game (docs/HOST_KIT.md D36): with `RETRO_RECOMP_SETTINGS`, the shared settings come from and go to the game's own file in `datas/profiles/`, never `Retro-Recomp.ini`; without it, nothing changes. |
| `patches/0007-retrorecomp-crt-light.patch` | The kit's fourth CRT style, light (number 3): accepted from the settings, offered on the Retro-Recomp page, named in the five languages. |
| `patches/0006-retrorecomp-screen-effect-row.patch` | A « Screen effect » row on the Retro-Recomp page, just above the CRT style: the effects Ctrl+F3 cycles, with the same names and order, applied and remembered by the same code; each follows the other; the CRT style is greyed without a CRT effect; the scaling list in the menus' language. |
| `patches/0008-retrorecomp-settings-switch-row.patch` | The first row of the Retro-Recomp page, « Settings: Shared / This game »: the game keeps its own settings in `datas/profiles/` or follows the shared ones (patch 0005 holds the work: the header's `enabled`, the lookup by the executable's name, the switch). It acts at once and closes the options with a notice. |
| `patches/0009-retrorecomp-f3-looks.patch` | The kit's F3 order (Arthur, 6 December 2026): the effects become sharp pixels, Scale2x, HQ2x, light scanlines, strong scanlines, CRT flat, CRT curved (`rr_scanlines_light`, the kit's `RR_SCANLINES_LIGHT`); Ctrl+F3 walks the kit's looks, each CRT style from the lightest to the strongest, flat then curved, a CRT look setting its style; the page's rows follow. |
| `patches/0010-retrorecomp-style-order.patch` | The kit's style order (Arthur, 7 December 2026): Light, Soft, Sharp, Arcade, for Ctrl+F3's CRT looks and the Retro-Recomp page's CRT style list, as the kit's F3 and « CRT style » row; the stored numbers (`rr_crt_style`) do not change. |
| `patches/0011-retrorecomp-utf8-code-page.patch` | The UTF-8 code page in ScummVM's own Windows manifest, as in the other games (`retrorecomp/metadata.py`): the executable's path and the folders of `datas` pass through narrow Windows calls (patch 0001), and in a folder with an accent the game's files were not found: ScummVM opened without the game. Needs Windows 10 version 1903. |
| `libmad/md_size.diff`, `libmad/length-check.patch` | Not ScummVM patches: Debian's two security fixes of libmad 0.15.1b (package 0.15.1b-8+deb9u1, DSA-4192-1 / DLA-1380-1, Kurt Roeckx; GPL-2.0-or-later like libmad), byte for byte as Debian ships them, for CVE-2017-8372, CVE-2017-8373 and CVE-2017-8374. `scummvm_build` checks each against its size and SHA-256 (`LIBMAD_PATCHES`) and applies them, in that order, to a copy of the pinned tarball's sources before compiling the MP3 decoder. |
| `patches/0003-retrorecomp-theme-colours.patch` | The colours of the default theme (`gui/themes/scummremastered`), dark and gold: its palette, the colours written in it, and four check box and radio button icons. No font, layout or file is added. The build makes the theme's zip again from the patched folder. |
| `patches/0002-retrorecomp-options-page.patch` | A "Retro-Recomp" page in the in-game options of an executable that carries a game (menu language, full screen, scaling, volumes, a button to the keys and pad), and the settings shared through `datas/Retro-Recomp.ini` section `[Adventure]`: applied at the start of every adventure executable of the folder, copied back when the run ends. |
| `patches/0004-retrorecomp-crt-looks.patch` | The host kit's CRT looks (CRT flat, CRT curved; soft, sharp and arcade styles) in the SDL graphics: `rr-crt/rr-crt.c` includes the kit's own sources, which the build script copies beside it from `native/` (nothing of them is in this patch); the game's real rows are drawn in the 4:3 rectangle, never the menus; a CRT style row on the Retro-Recomp page and Ctrl+F3 reaching the looks; Direct3D 11 asked first on Windows; the game pauses while its window is not in use; a pad plugged in later, or left alone by an unplugged one, is taken; authored checks that read the renderer's frame back, run with a hidden window and dump what the mixer played. |

Pack layout: `[program][file data ...][index][trailer]`; trailer = `RRADVPK1`, index offset (u64), index size (u64), little
endian; index entry = u16 path length, UTF-8 path with `/`, u64 offset, u64 size. The launch manifest is the pack file
`.rr/launch.ini` (`target`, `name`, `id`).

## Corresponding source

Every executable built from this patch is distributed with the GPL text and a written offer of the corresponding source: the
pinned ScummVM and FreeType trees, this folder, and the build script (`retrorecomp/scummvm_build.py`).
`tools/build_scummvm_source_archive.py` writes that archive.
