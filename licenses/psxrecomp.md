# PSXRecomp, the PlayStation's second core

In development, developer only: no installation offers it and no game of it is published.

The core is built from [PSXRecomp](https://github.com/RetroPortingToolKit/psxrecomp) (RetroPortingToolKit, mstan) at the revision pinned in
`retrorecomp/psxr_engine.py` (`PSXRECOMP_REV`), read from a checkout: nothing of it is copied into this repository but the few lines our
corrections replace (`FIXES`, under PSXRecomp's own terms). Copyright (c) 2026 Matthew Stanley.

A game of this core carries its notices in the executable (resource 203, where every machine's game keeps them): the page a player reads first
is [psxrecomp-game.md](psxrecomp-game.md), then come both texts below and the licence of each part (`psxr_engine.notices`).

**Licence.** [PolyForm Noncommercial License 1.0.0](https://polyformproject.org/licenses/noncommercial/1.0.0) (its `LICENSE`), with the
additional permissions of its `PERMISSIONS.md`: donations, sponsorship and advertising are permitted; the software, the games built with it,
their updates and their content must be free. A copy carries both texts or their addresses.

**Never with Beetle PSX.** The PlayStation's other core is Beetle PSX, under the GPL v2, whose terms do not allow the noncommercial
condition above. A game is made by one core, so the two never meet in one executable, and the build refuses a source that names an emulator
the engine's authors compare it with (`psxr_engine.check_link_inputs`).

Compiled into a game of this core:

| Part | Licence |
|---|---|
| The PlayStation runtime (GPU, SPU, CD-ROM, MDEC, GTE, timers, pads, cards) and the C it generates from the disc and the BIOS | PolyForm Noncommercial 1.0.0 |
| The shared cores of the same author (image, audio, input, persistence, presentation, diagnostics, mod, MIPS, compression) | their own licence files at the pinned revision |
| OpenBIOS (PCSX-Redux), used when the player gives no BIOS | MIT |
| libchdr, with its zstd (BSD option), LZMA and miniz | BSD-3-Clause, public domain, MIT |
| libwebp, its decoder | BSD-3-Clause |
| zlib | zlib |
| toml11, json11, fmt, stb_image, xxHash, FidelityFX FSR 1 | MIT, public domain, BSD-2-Clause |
| SDL2 | zlib |

The engine's `docs/PROVENANCE.md` lists parts of its runtime whose code still follows an emulator's source (Beetle PSX, DuckStation), which its
authors say they will replace (their issue 443). It is recorded here as they state it; it must be looked at again before any game of this core is
published.
