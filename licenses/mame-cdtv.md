# MAME parts of the Commodore CDTV machine

The Commodore CDTV machine of Retro-Recomp was written with the following files of
[MAME](https://github.com/mamedev/mame) as they stood on its master branch on 22 December 2026 (commit `e26608f1`; the
last change to either is of 30 September 2026), both under the BSD-3-Clause licence:

| What | MAME file | Copyright holder |
|---|---|---|
| The CD drive: its commands, its answers and its status bits (`native/amiga_cdtv/cr511.cpp`, `cr511.h`) | `src/devices/machine/cr511b.cpp` | Dirk Best |
| The 6525 port chip: its registers and the order of its interrupts (`native/amiga_cdtv/tpi6525.h`) | `src/devices/machine/6525tpi.cpp` | Peter Trauner |

MAME's CD controller of the CDTV (`dmac.cpp`) and its Amiga driver (`amiga.cpp`) are under the GPL: nothing here comes from them. The controller of
`native/amiga_cdtv/cdtv_board.cpp` was written from three things: what the machine's own `cdtv.device` (35.9) does with it; the names and the places of the
registers of the A2091's DMAC in NetBSD's `atzscreg.h`; the memory map of the CDTV's service manual. No line of the last two is in Retro-Recomp.

**Not known yet:** the page of the service manual, and the source of what the volume chip (the attenuator of the CD's sound, on port B of the 6525) does
with its bits. Neither is named in the code; the question is put to its author.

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
