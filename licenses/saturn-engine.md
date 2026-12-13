# The Sega Saturn engine

A Sega Saturn game runs on [saturnllr](https://github.com/mstan/saturnllr), mstan's whole-machine engine, at the revision pinned in
`retrorecomp/saturn_engine.py` (`ENGINE_COMMIT`), with our patch series applied. The engine is used with its author's permission.

**Licence.** There is no licence file at the pinned revision. saturnllr has been licensed under the
[PolyForm Noncommercial License 1.0.0](https://polyformproject.org/licenses/noncommercial/1.0.0) since its commit `41a0fde9`
(12 December 2026), after the pin; its `LICENSING.md` says that earlier commits keep the licences supplied with them. That licence
allows use, changes and distribution for noncommercial purposes; a copy carries the terms or their address, with the licensor's
`Required Notice:` lines. Our patches do not apply to the licensed commits yet; when the pin moves past them, the engine's `LICENSE`
and `LICENSING.md` go into each game's notices.

Compiled into the game:

| Part | Licence |
|---|---|
| The Saturn machine (both SH-2, SCU and its DSP, VDP1, VDP2, SCSP and its DSP, SMPC, CD block) | its author's; no licence file at the pinned revision (PolyForm Noncommercial 1.0.0 upstream since a later commit) |
| The SH-2 core (sh2-recomp-core) | MIT |
| The 68000 step core (m68k-recomp-core) | PolyForm Noncommercial 1.0.0 |
| The disc image core (recomp-image-core) | PolyForm Noncommercial 1.0.0 |
| The input, persistence, diagnostics and mod cores | MIT |
| Musashi (the 68000 reference) | MIT |
| The SCSP envelope and oscillator tables (from MAME) | BSD-3-Clause |
| Our patches (`retrorecomp/saturn_engine.py`) | MIT |

The full terms of each part are its own licence file at the pinned revision. A game built with this engine holds noncommercial code: no
GPL part is ever linked into the same executable.
