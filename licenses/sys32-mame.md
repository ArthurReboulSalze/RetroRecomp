# MAME parts of the Sega System 32 machine

The Sega System 32 machine of Retro-Recomp takes the following from [MAME](https://github.com/mamedev/mame), at revision
`c73201ecb503da24faa6b3492e4353b9765da9d6`, all under the BSD-3-Clause licence:

| What | MAME file | Copyright holders |
|---|---|---|
| ROM layouts, board and input descriptions (`assets/sys32-catalogue.json`) | `src/mame/sega/segas32.cpp` | Aaron Giles |
| The NEC V60: compiled from the pinned sources with anchored edits (`retrorecomp/sys32_mame.py`); the native steps of a game, which are its handlers compiled for one form of instruction each (`retrorecomp/sys32_codegen.py`); its instruction tables (`retrorecomp/sys32_v60.py`) | `src/devices/cpu/v60/` (`v60.cpp`, `v60.h`, the `.hxx` files) | Farfetch'd, R. Belmont |
| The board model (`native/sys32_machine/sys32_board.c`) | `src/mame/sega/segas32.cpp`, `segas32_v.cpp`, `s32comm.cpp` | Aaron Giles; Ariane Fugmann |
| The picture (`native/sys32_machine/sys32_video.c`); with two later commits of that file, `2ff302b60ec49301d8c20e1d44a3b2ec381dadf7` (opaque tile pens) and `3fbae46d1d23997cb20a4b57f711b56149fda172` (sprites blending with a layer below, pen priority) | `src/mame/sega/segas32_v.cpp`, `segas32.h` | Aaron Giles |
| The NEC V25 of two games' protection board: compiled from the pinned sources with anchored edits; its opcode tables and the order of its address lines (`native/sys32_machine/sys32_v25.cpp`) | `src/devices/cpu/nec/` (`v25.cpp`, `v25.h`, `v25sfr.cpp` and the files they include); `src/mame/sega/segas32_m.cpp` | Bryan McPhail, Alex W. Jackson; Aaron Giles |
| What the FD1149 modules do, the MSM6253 converter and the uPD4701A counters (`native/sys32_machine/sys32_extra.c`) | `src/mame/sega/segas32_m.cpp`, `segas32.cpp`; `src/devices/machine/msm6253.cpp`; `src/devices/machine/upd4701.cpp` | Aaron Giles; AJR; smf, AJR |
| The sound board (`native/sys32_machine/sys32_sound.c`) | `src/mame/sega/segas32.cpp` | Aaron Giles |
| The 93C46 EEPROM (`native/cps1_eeprom.c`, the Capcom boards' model, at their revision `61a222977fd29f22ce11fbea3f7c290fd7ced091`) | `src/devices/machine/eepromser.cpp`, `eeprom.cpp` | Aaron Giles |
| The order of processors and timers (`native/sys32_machine/sys32_sched.c`) | `src/emu/schedule.cpp`, `diexec.cpp`, `attotime.h`, `screen.cpp` | Aaron Giles |

The RF5C68, the 315-5296 and the YM3438 have a page of their own, [sega-arcade.md](sega-arcade.md).

The full licence text:

```
Redistribution and use in source and binary forms, with or without modification, are permitted provided that the following
conditions are met:

1. Redistributions of source code must retain the above copyright notice, this list of conditions and the following disclaimer.
2. Redistributions in binary form must reproduce the above copyright notice, this list of conditions and the following disclaimer
   in the documentation and/or other materials provided with the distribution.
3. Neither the name of the copyright holder nor the names of its contributors may be used to endorse or promote products derived
   from this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT
NOT LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE
COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES
(INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION)
HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE)
ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
```
