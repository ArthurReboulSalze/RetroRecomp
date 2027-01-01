# PSXRecomp, the PlayStation's second core

Experimental, offered on Windows from 1.20.0. Beetle PSX stays the PlayStation's first core; a game is made by one of the two.

The core is built from [PSXRecomp](https://github.com/RetroPortingToolKit/psxrecomp) (RetroPortingToolKit, mstan) at the revision pinned in
`retrorecomp/psxr_engine.py` (`PSXRECOMP_REV`), fetched when a conversion needs it: none of its files is in this repository. Copyright (c) 2026
Matthew Stanley. Our corrections to it (`FIXES`) name their place by a line number and the SHA-256 of the file. The corrections
are Retro-Recomp's own lines, under Retro-Recomp's licence (MIT), applied to PSXRecomp when the game is built; the program that results is
under PSXRecomp's terms.

**What follows its text here.** Two files of this repository do again, quicker, what routines of the engine do, and follow them operation for operation:

| File | Follows |
|---|---|
| `native/psxr_machine/psxr_rows.h` | the drawing loops of `runtime/src/gpu_sw_renderer.c`: the rows of a triangle and of a rectangle, a texel's address, its light and its blending |
| `native/psxr_machine/psxr_precision.h` | the rules of `runtime/src/pgxp.cpp` for a load, a store, an operation and a move to the GTE, and the layout of its slot |

They are under PSXRecomp's terms, not under the MIT licence of this repository, and are here with the permission of its author (mstan, RetroPortingToolKit), as the
owner of Retro-Recomp received it in writing on 30 December 2026: [psxrecomp-saturnllr-permission.md](psxrecomp-saturnllr-permission.md). That is a permission given to this project, not a licence for others beyond the one below.

Everything else in `native/psxr_machine` is Retro-Recomp's own, under MIT: it calls the engine or is called by it. `psxr_card.h`, `psxr_display.h` and `psxr_break.h` are compiled as a part of
an engine's file, and are under its terms in the program that results. The console's clock is not here: `psxr_translated.h` has the engine's own `psx_cyc.h` read when a game is built.

A game of this core carries its notices in the executable (resource 203, where every machine's game keeps them): the page a player reads first
is [psxrecomp-game.md](psxrecomp-game.md), then come both texts below and the licence of each part (`psxr_engine.notices`).

**Licence.** [PolyForm Noncommercial License 1.0.0](https://polyformproject.org/licenses/noncommercial/1.0.0) (its `LICENSE`), with the
additional permissions of its `PERMISSIONS.md`: donations, sponsorship and advertising are permitted; the software, the games built with it,
their updates and their content must be free. A copy carries both texts or their addresses.

**Beside Beetle PSX.** The PlayStation's other core is Beetle PSX, under the GPL v2, whose terms do not allow the noncommercial
condition above. A game is made by one core: our Beetle PSX core is not built into a game of this one, and the build refuses a file or a
folder named after an emulator the engine's authors compare it with (`psxr_engine.check_link_inputs`, which reads names only).

**Code of the engine that follows others.** The engine's own `docs/PROVENANCE.md`, at the pinned revision, names passages of its runtime that follow the source of two emulators.

| What | Follows | In our games |
|---|---|---|
| the sound's envelopes (`spu.c`), the instruction cache and the clock (`psx_icache.c`, `psx_cyc.h`, `psx_cycles.c`, `memory.c`...), the film decoder (`mdec.c`), times of the disc drive and its notifications (`cdrom.c`), the places of texture points (`gpu_uv.h`), the cost of a sound copy (`dma.c`) | Beetle PSX (GPL v2) | **yes, as the engine's authors made them.** They are replacing them (their issue 443) |
| the edges of a triangle (`gpu_sw_edges.h`, which the page does not name, and a copy in `gpu.c` that nothing calls), the lines a television shows (`display_scanout.h`), three rules of the disc drive (`cdrom.c`), where a voice starts (`spu.c`) | DuckStation (CC BY-NC-ND 4.0, which allows no modified copy) | **no:** taken out when a game is built, and written again by us |
| in PGXP, the cache by position and the culling by the precise place (`gte.cpp`, `pgxp.cpp`), the depth buffer with its seams (`gpu_gl_renderer.c`) | DuckStation, or the engine's authors after reading it | **no:** taken out; our games never used them |

`retrorecomp/psxr_parts.py` has the place of each passage taken out, by line number and SHA-256, and nothing of its text. What we wrote again is in `native/psxr_machine/clean/`, under
Retro-Recomp's licence (MIT). Each piece was written from a contract and PSX-SPX, the public hardware documentation, by an agent which had been given neither the old passage nor an emulator's source, and has a test of its own
(`tools/psxr_clean_selftest.py`). The agent which wrote the contracts had read the old passages. PGXP itself, the following of each point from the GTE to the screen (`pgxp.cpp`), is mstan's own part of the engine, and is in our games as it is made there. Its author says it was written without copying any
code, after reading how two other emulators do it (`docs/ENHANCEMENTS.md` in PSXRecomp, G1.2, G1.10 and G1.14; `docs/PROVENANCE.md` says these texts are to be reconciled).

None of these files is in this repository or in the converter: the engine is fetched from its authors' repository, at the pinned revision, by the player's own PC.
`retrorecomp/psxr_gate.py` names the revision whose games may be made for players, on the maintainer's word.

Compiled into a game of this core:

| Part | Licence |
|---|---|
| The PlayStation runtime (GPU, SPU, CD-ROM, MDEC, GTE, timers, pads, cards) and the C it generates from the disc and the BIOS | PolyForm Noncommercial 1.0.0; the parts named above that follow Beetle PSX come from a GPL v2 source |
| The shared cores of the same author (image, audio, input, persistence, presentation, diagnostics, mod, MIPS, compression) | their own licence files at the pinned revision |
| OpenBIOS (PCSX-Redux), used when the player gives no BIOS | MIT |
| libchdr, with its zstd (BSD option), LZMA and miniz | BSD-3-Clause, public domain, MIT |
| libwebp, its decoder | BSD-3-Clause |
| zlib | zlib |
| toml11, json11, fmt, stb_image, xxHash, FidelityFX FSR 1 | MIT, public domain, BSD-2-Clause |
| SDL2 | zlib |
