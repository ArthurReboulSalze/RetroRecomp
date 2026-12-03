# Sega System 16 and System 18 board data (MAME)

Retro-Recomp's System 16 and System 18 catalogues (`assets/sys16-catalogue.json` and `assets/sys18-catalogue.json`) are derived from MAME's
drivers at revision
[`61a222977fd29f22ce11fbea3f7c290fd7ced091`](https://github.com/mamedev/mame/tree/61a222977fd29f22ce11fbea3f7c290fd7ced091/src/mame/sega):
`src/mame/sega/segas16a.cpp`, `segas16b.cpp`, `segas18.cpp` and the input macros of `segaipt.h`. Each file states `license:BSD-3-Clause` and
`copyright-holders:Aaron Giles`. The shared switch labels come from the `input_port_default_strings` table of `src/emu/ioport.cpp`
(`license:BSD-3-Clause`, `copyright-holders:Aaron Giles`) at the same revision. `tools/build_sys16_catalogue.py` reads the files at that
revision, checks their SHA-256 values and writes the catalogues, which record the same revision and notice.

**No ROM data, no encryption key and no microcontroller program is included.** The catalogues record, for each set, the name, size and
hashes of the files a player's own romset holds, so that they can be recognised. The encryption keys (`317-xxxx.key`) and the programs of the
i8751 and uPD7751 are data of that romset: Retro-Recomp supplies, embeds, publishes and downloads none, and refuses a set whose file is
missing. The key files are not copied into a report.

`native/sys16b_machine.c` and `native/sys16a_machine.c` are the System 16B and 16A boards, adapted to C from `segas16b.cpp` and `segas16a.cpp` at the same revision under
the same licence, over `native/sys16_core.inc`. `native/sys18_machine.c` is the System 18 board, after `segas18.cpp` and `segas18_v.cpp`. `native/sys16_bat.h` is the bat of two baseball games, after the input ports of `segas16b.cpp`. Laser Ghost's gun converter there follows `src/devices/machine/msm6253.cpp` (`license:BSD-3-Clause`, `copyright-holders:AJR`). The handshake of the 16A's 8255 follows `src/devices/machine/i8255.cpp` (`license:BSD-3-Clause`, `copyright-holders:Curt Coder`). The values of
the parts of its analogue stage come from `src/mame/sega/nl_segas16b.cpp` (`license:CC0-1.0`, `copyright-holders:Couriersud`). The chips it
shares with other boards have their own page ([sega-arcade.md](sega-arcade.md)).

The decryption of the encrypted processors and the i8751 are in that page too.

## BSD-3-Clause licence of the MAME files above

Copyright Aaron Giles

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
