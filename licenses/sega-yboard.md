# Sega Y Board board data and chip models (MAME)

Retro-Recomp's Y Board catalogue (`assets/yboard-catalogue.json`) is derived from MAME's driver at revision
[`61a222977fd29f22ce11fbea3f7c290fd7ced091`](https://github.com/mamedev/mame/tree/61a222977fd29f22ce11fbea3f7c290fd7ced091/src/mame/sega):
`src/mame/sega/segaybd.cpp` and the input macros of `segaipt.h`. Each file states `license:BSD-3-Clause` and `copyright-holders:Aaron Giles`. The shared
switch labels come from the `input_port_default_strings` table of `src/emu/ioport.cpp` (`license:BSD-3-Clause`, `copyright-holders:Aaron Giles`) at
the same revision. `tools/build_yboard_catalogue.py` reads the files at that revision, checks their SHA-256 values and writes the catalogue, which
records the same revision and notice. **No ROM data is included.**

The board and two of its chips were adapted to C from MAME at the same revision; each file states `license:BSD-3-Clause`. The chips it shares with other
boards are in [sega-arcade.md](sega-arcade.md), the YM2151 in [cps1-ymfm.md](cps1-ymfm.md).

| Module | MAME file | Copyright holders |
|---|---|---|
| `native/yboard_machine.c` (the board, with its MSM6253) | `src/mame/sega/segaybd.cpp`; `src/devices/machine/msm6253.cpp` | Aaron Giles; AJR |
| `native/segapcm/` (Sega 315-5218 PCM chip) | `src/devices/sound/segapcm.cpp` | Hiromitsu Shioya, Olivier Galibert |
| `native/sega_arcade/sega_ysprite` (zoomed sprites and rotation) | `src/mame/sega/sega16sp.cpp`, `segaic16.cpp` | Aaron Giles |

## BSD-3-Clause licence of the MAME files above

Copyright the holders named above

Redistribution and use in source and binary forms, with or without modification, are permitted provided that the following conditions are
met:

1. Redistributions of source code must retain the above copyright notice, this list of conditions and the following disclaimer.
2. Redistributions in binary form must reproduce the above copyright notice, this list of conditions and the following disclaimer in the
   documentation and/or other materials provided with the distribution.
3. Neither the name of the copyright holder nor the names of its contributors may be used to endorse or promote products derived from this
   software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED
TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR
CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO,
PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF
LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS
SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
