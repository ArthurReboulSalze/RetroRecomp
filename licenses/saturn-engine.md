# The Sega Saturn engine

A Sega Saturn game runs on [saturnllr](https://github.com/mstan/saturnllr), mstan's whole-machine engine, at the revision pinned in
`retrorecomp/saturn_engine.py` (`ENGINE_COMMIT`), with our patch series applied. There is no licence file at the pinned revision; the
engine is used with its author's permission.

Compiled into the game:

| Part | Licence |
|---|---|
| The Saturn machine (both SH-2, SCU and its DSP, VDP1, VDP2, SCSP and its DSP, SMPC, CD block) | its author's; no licence file at the pinned revision |
| The SH-2 core (sh2-recomp-core) | MIT |
| The 68000 step core (m68k-recomp-core) | PolyForm Noncommercial 1.0.0 |
| The disc image core (recomp-image-core) | PolyForm Noncommercial 1.0.0 |
| The input, persistence, diagnostics and mod cores | MIT |
| Musashi (the 68000 reference) | MIT |
| The SCSP envelope and oscillator tables (from MAME) | BSD-3-Clause |
| Our patches (`retrorecomp/saturn_engine.py`) | MIT |

The full terms of each part are its own licence file at the pinned revision. A game built with this engine holds noncommercial code: no
GPL part is ever linked into the same executable.
