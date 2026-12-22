# Mitchell Kabuki board data and board model (MAME)

The catalogue `assets/mitchell-catalogue.json` (ROM names, sizes, hashes and layouts, inputs, and the four numbers of each game's Kabuki decryption) is generated
by `tools/build_mitchell_catalogue.py` from [mamedev/mame](https://github.com/mamedev/mame) at `61a222977fd29f22ce11fbea3f7c290fd7ced091`. **No ROM data is
included.**

* `src/mame/capcom/mitchell.cpp`: `license:BSD-3-Clause`, `copyright-holders:Nicola Salmoria`;
* `src/mame/capcom/kabuki.cpp` (the numbers of the decryption): `license:BSD-3-Clause`, `copyright-holders:Nicola Salmoria`;
* `src/emu/ioport.cpp` (labels of the switches, of which these boards have none): `license:BSD-3-Clause`, `copyright-holders:Aaron Giles`.

The board model is in `native/mitchell_machine/` and `retrorecomp/mitchell_board.py`. It follows these files of the same revision, each `license:BSD-3-Clause` on
its first line. The Z80 core is in [superzazu-z80.md](superzazu-z80.md).

The YM2413 is ymfm's, by Aaron Giles (BSD-3-Clause), [`aaronsgiles/ymfm` at `81aec25ccbb98f4873a255f7551ac4dadac59b4a`](https://github.com/aaronsgiles/ymfm/tree/81aec25ccbb98f4873a255f7551ac4dadac59b4a):
`src/ymfm.h`, `ymfm_fm.h`, `ymfm_fm.ipp`, and `ymfm_opl`, `ymfm_adpcm` and `ymfm_pcm` (`.h` and `.cpp`), copied by `retrorecomp/ym_opll.py` behind our interface `native/ym_opll/`.
`ymfm_fm.ipp` gets small corrections there, so that a restored chip goes on exactly like the saved one; the others are unmodified. Its instrument table is the one in
ymfm's source, not a dump of a chip. The licence text is the one of [cps1-ymfm.md](cps1-ymfm.md), which names ymfm's other chips; no YM2151 and no YM3812 is in these games.

| MAME file | Copyright holders | Here |
|---|---|---|
| `src/mame/capcom/mitchell.cpp` | Nicola Salmoria | `mitchell_board.c`, `mitchell_video.c`: memory and port maps, wiring of the chips, interrupts, picture, mix, dials |
| `src/mame/capcom/kabuki.cpp` | Nicola Salmoria | `retrorecomp/cps1_kabuki.py`: the decryption, undone by the conversion |
| `src/devices/sound/okim6295.cpp`, `okiadpcm.cpp` | Mirko Buffoni, Aaron Giles, Andrew Gardner | `native/cps1_oki.c`: the MSM6295 |
| `src/devices/machine/eepromser.cpp`, `eeprom.cpp` | Aaron Giles | `native/cps1_eeprom.c`: the 93C46 |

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
