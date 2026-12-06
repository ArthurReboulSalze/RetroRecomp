# Chip models of the arcade boards (MAME, ymfm)

Retro-Recomp's neutral chip modules of the Sega arcade boards, also used by other boards that have the same chips. Each was adapted to C from
one file of MAME at revision
[`61a222977fd29f22ce11fbea3f7c290fd7ced091`](https://github.com/mamedev/mame/tree/61a222977fd29f22ce11fbea3f7c290fd7ced091),
and that file states `license:BSD-3-Clause`.

| Module | MAME file | Copyright holders |
|---|---|---|
| `native/upd7759/` (NEC uPD7759 speech chip) | `src/devices/sound/upd7759.cpp` | Juergen Buchmueller, Mike Balfour, Howie Cohen, Olivier Galibert, Aaron Giles |
| `native/rf5c68/` (Ricoh RF5C68 PCM chip) | `src/devices/sound/rf5c68.cpp` | Olivier Galibert, Aaron Giles |
| `native/sega_arcade/sega_315_5195` (Sega 315-5195 memory mapper) | `src/mame/sega/315_5195.cpp` | Aaron Giles |
| `native/sega_arcade/sega16_video` (tilemaps, sprites and palette of the 16-bit boards) | `src/mame/sega/segaic16.cpp`, `sega16sp.cpp`, `segas16a.cpp`, `segas16b_v.cpp` | Aaron Giles |
| `native/sega_arcade/sega_math` (Sega 315-5248 multiplier, 315-5249 divider, 315-5250 compare timer) | `src/mame/sega/segaic16_m.cpp` | Aaron Giles |
| `native/sega_arcade/fd1094` and the rules of `sega_encrypted_68000.h` (Hitachi FD1094, encrypted 68000; used at the conversion) | `src/mame/sega/fd1094.cpp` | Nicola Salmoria, Andreas Naive, Charles MacDonald |
| `native/sega_arcade/fd1089` (Hitachi FD1089A and FD1089B, encrypted 68000; used at the conversion) | `src/mame/sega/fd1089.cpp` | Nicola Salmoria, Andreas Naive, Charles MacDonald |
| `native/sega_arcade/mc8123` (NEC MC-8123, encrypted Z80; used at the conversion) | `src/devices/cpu/z80/mc8123.cpp` | Nicola Salmoria, David Widel |
| `native/mcs51/` (Intel 8051 and 8751 microcontroller) | `src/devices/cpu/mcs51/i8051.cpp`, `mcs51ops.cpp` | Steve Ellenoff, Manuel Abadia, Couriersud |
| `native/mcs48/` (Intel 8048 as the NEC uPD7751, with the 8243 expander) | `src/devices/cpu/mcs48/mcs48.cpp`, `src/devices/machine/i8243.cpp` | Dan Boris, Mirko Buffoni, Aaron Giles, Couriersud |
| `native/sega_arcade/sega_vdp18` (Sega 315-5313, as the System 18 uses it) | `src/devices/video/315_5313.cpp` | David Haywood |
| `native/sega_arcade/sega_io_5296` (Sega 315-5296 I/O chip) | `src/mame/sega/315_5296.cpp` | hap, with thanks to Charles MacDonald |

`native/ym_opn/` (Yamaha YM3438) is our interface over ymfm by Aaron Giles,
[`aaronsgiles/ymfm` at `81aec25ccbb98f4873a255f7551ac4dadac59b4a`](https://github.com/aaronsgiles/ymfm/tree/81aec25ccbb98f4873a255f7551ac4dadac59b4a).
`retrorecomp/ym_opn.py` copies its files into the game's build folder. One of them, `ymfm_fm.ipp`, gets two corrections there, so that a restored
chip goes on exactly like the saved one. The way a mode write and an interrupt check wait for the next synchronisation follows MAME's
`src/devices/sound/ymfm_mame.h` (`license:BSD-3-Clause`, `copyright-holders:Aaron Giles`).

No ROM data, no encryption key and no microcontroller program is included: they are files of the player's own romset. The decryption modules hold the
permutation tables of the chips, as MAME's files do, and none of the keys or seeds those files list in their comments.

## BSD-3-Clause licence of the MAME files above

Copyright the holders named in the table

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

## Licence of ymfm

The text below is the unmodified `LICENSE` file of that revision.

```text
BSD 3-Clause License

Copyright (c) 2021, Aaron Giles
All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:

1. Redistributions of source code must retain the above copyright notice, this
   list of conditions and the following disclaimer.

2. Redistributions in binary form must reproduce the above copyright notice,
   this list of conditions and the following disclaimer in the documentation
   and/or other materials provided with the distribution.

3. Neither the name of the copyright holder nor the names of its
   contributors may be used to endorse or promote products derived from
   this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE
FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL
DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR
SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER
CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY,
OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
```
