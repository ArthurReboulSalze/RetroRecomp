# PSXRecomp, the PlayStation's second core

In development, developer only: no installation offers it and no game of it is published.

The core is built from [PSXRecomp](https://github.com/RetroPortingToolKit/psxrecomp) (RetroPortingToolKit, mstan) at the revision pinned in
`retrorecomp/psxr_engine.py` (`PSXRECOMP_REV`), read from a checkout: nothing of it is copied into this repository. Copyright (c) 2026
Matthew Stanley. Our corrections to it (`FIXES`) name their place by a line number and the SHA-256 of the file. The corrections
are Retro-Recomp's own lines, under Retro-Recomp's licence (MIT), applied to PSXRecomp when the game is built; the program that results is
under PSXRecomp's terms.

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
