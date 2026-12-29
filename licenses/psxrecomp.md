# PSXRecomp, the PlayStation's second core

In development, developer only: no installation offers it and no game of it is published.

The core is built from [PSXRecomp](https://github.com/RetroPortingToolKit/psxrecomp) (RetroPortingToolKit, mstan) at the revision pinned in
`retrorecomp/psxr_engine.py` (`PSXRECOMP_REV`), read from a checkout: none of its files is in this repository. Copyright (c) 2026
Matthew Stanley. Our corrections to it (`FIXES`) name their place by a line number and the SHA-256 of the file. The corrections
are Retro-Recomp's own lines, under Retro-Recomp's licence (MIT), applied to PSXRecomp when the game is built; the program that results is
under PSXRecomp's terms.

**What follows its text here.** Two files of this repository do again, quicker, what routines of the engine do, and follow them operation for operation:

| File | Follows |
|---|---|
| `native/psxr_machine/psxr_rows.h` | the drawing loops of `runtime/src/gpu_sw_renderer.c`: the rows of a triangle and of a rectangle, a texel's address, its light and its blending |
| `native/psxr_machine/psxr_precision.h` | the rules of `runtime/src/pgxp.cpp` for a load, a store, an operation and a move to the GTE, and the layout of its slot |

They are under PSXRecomp's terms, not under the MIT licence of this repository, and are here with the permission of its author (mstan, RetroPortingToolKit), as the
owner of Retro-Recomp received it. That is a permission given to this project, not a licence for others beyond the one below.

Everything else in `native/psxr_machine` is Retro-Recomp's own, under MIT: it calls the engine or is called by it. `psxr_card.h` and `psxr_display.h` are compiled as a part of
an engine's file, and are under its terms in the program that results. The console's clock is not here: `psxr_translated.h` has the engine's own `psx_cyc.h` read when a game is built.

A game of this core carries its notices in the executable (resource 203, where every machine's game keeps them): the page a player reads first
is [psxrecomp-game.md](psxrecomp-game.md), then come both texts below and the licence of each part (`psxr_engine.notices`).

**Licence.** [PolyForm Noncommercial License 1.0.0](https://polyformproject.org/licenses/noncommercial/1.0.0) (its `LICENSE`), with the
additional permissions of its `PERMISSIONS.md`: donations, sponsorship and advertising are permitted; the software, the games built with it,
their updates and their content must be free. A copy carries both texts or their addresses.

**Beside Beetle PSX.** The PlayStation's other core is Beetle PSX, under the GPL v2, whose terms do not allow the noncommercial
condition above. A game is made by one core: our Beetle PSX core is not built into a game of this one, and the build refuses a file or a
folder named after an emulator the engine's authors compare it with (`psxr_engine.check_link_inputs`, which reads names only).

**What bars publication.** The engine's own `docs/PROVENANCE.md`, at the pinned revision, says that code of its runtime follows the source of
Beetle PSX (GPL v2: a routine of `spu.c` « ported verbatim », the cycle and instruction-cache model, `mdec.c`, `cdrom.c`) and of DuckStation
(CC BY-NC-ND 4.0, which allows no modified copy: `gpu.c`, `cdrom.c`). Its authors are replacing these parts (their issue 443). They are in
every game of this core, so none is published: `psxr_engine.PROVENANCE_CLEARED` names the revision found free of them, none today.

Compiled into a game of this core:

| Part | Licence |
|---|---|
| The PlayStation runtime (GPU, SPU, CD-ROM, MDEC, GTE, timers, pads, cards) and the C it generates from the disc and the BIOS | PolyForm Noncommercial 1.0.0, except the parts named above, whose terms are not settled |
| The shared cores of the same author (image, audio, input, persistence, presentation, diagnostics, mod, MIPS, compression) | their own licence files at the pinned revision |
| OpenBIOS (PCSX-Redux), used when the player gives no BIOS | MIT |
| libchdr, with its zstd (BSD option), LZMA and miniz | BSD-3-Clause, public domain, MIT |
| libwebp, its decoder | BSD-3-Clause |
| zlib | zlib |
| toml11, json11, fmt, stb_image, xxHash, FidelityFX FSR 1 | MIT, public domain, BSD-2-Clause |
| SDL2 | zlib |
