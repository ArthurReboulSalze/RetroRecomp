# The Sega Saturn engine

A Sega Saturn game runs on [saturnllr](https://github.com/mstan/saturnllr), mstan's whole-machine engine, at the revision pinned in
`retrorecomp/saturn_engine.py` (`ENGINE_COMMIT`), with our patch series applied. The engine is used with its author's
written permission of 30 December 2026:
https://github.com/ArthurReboulSalze/RetroRecomp/blob/main/licenses/psxrecomp-saturnllr-permission.md

**Licence.** saturnllr is under the [PolyForm Noncommercial License 1.0.0](https://polyformproject.org/licenses/noncommercial/1.0.0)
(its `LICENSE`, scope in its `LICENSING.md`). That licence allows use, changes and distribution for noncommercial purposes; a copy
carries the terms or their address, with the licensor's `Required Notice:` lines. Both files go into each game's notices, read from
the engine at the pinned revision.

Compiled into the game:

| Part | Licence |
|---|---|
| The Saturn machine (both SH-2, SCU and its DSP, VDP1, VDP2, SCSP and its DSP, SMPC, CD block) | PolyForm Noncommercial 1.0.0 |
| The SH-2 core (sh2-recomp-core) | MIT |
| The 68000 step core (m68k-recomp-core) | PolyForm Noncommercial 1.0.0 |
| The disc image core (recomp-image-core) | PolyForm Noncommercial 1.0.0 |
| The input, persistence, diagnostics and mod cores | MIT |
| The PNG writer (recomp-presentation-core) | MIT |
| Musashi (the 68000 reference) | MIT |
| The SCSP envelope and oscillator tables (from MAME) | BSD-3-Clause |
| Our patches (`retrorecomp/saturn_engine.py`), all but the next four | MIT |
| Patches 47 (sprite corners past 11 bits), 57 (byte and word accesses), 58 (repeated addresses) and 69 (voices of noise): saturnllr's own commits `48541a8`, `e3d5988`, `ac88e78`, and `2699465` with `7c3205a`, by mstan, put on the pinned revision; the test in 57 is ours, those in 69 are his; in 71 (line windows) the reading of the edges is his too, `d855909a8` and `12d7712` | PolyForm Noncommercial 1.0.0 |

The game also holds its disc in compressed blocks, as a CD-i or a Mega-CD game does, and decodes them with Zstandard (BSD-3-Clause) and dr_flac
(public domain or MIT-0): [their texts](disc-decoders.md).

The full terms of each part are its own licence file at the pinned revision. A game built with this engine holds noncommercial code: no
GPL part is ever linked into the same executable.
