# The Sega 32X adapter: the sources its board follows

`native/s32x_machine/s32x_board.c` (registers, video chip, PWM, the data port and the order of the processors) and `retrorecomp/s32x_board.py` (the boot) are written for
this project. What each part does follows three projects, adapted to our own structure; their notices are kept here. No file of them is copied or compiled.

| Source | Revision | What was followed |
|---|---|---|
| [ares](https://github.com/ares-emulator/ares) (`ares/md/m32x/`) | `1875ec6ec4942e162b1ac84ed482dc8d960ed69f` | the registers on both sides, interrupts, frame buffer and palette access, the fill, the three picture modes and the mix, the PWM |
| ares (`mia/medium/mega-32x.cpp`) | the same | three facts by product number, in `retrorecomp/s32x.py`: the serial memory of two cartridges and the regions of a third |
| [MAME](https://github.com/mamedev/mame) (`src/mame/shared/mega32x.cpp`, `license:BSD-3-Clause`, `copyright-holders:David Haywood`) | `c73201ecb503da24faa6b3492e4353b9765da9d6` | the two blocks of the 68000's data port, the byte writes of zero to the frame buffer |
| [ChaotixRecompiled](https://github.com/YuutaTsubasa/ChaotixRecompiled) (`src/runtime/system.cpp`, `md_bus.cpp`) | `cddc8737e91f2bca2ea76b9940ae44f344b72dc9` | what the boot leaves: the copied program, the stack, the answers in the ports, the 68000's vector table |

No boot ROM of Sega's is in this repository or in a game: the boot programs are our own.

## ares (ISC)

```
Copyright (c) 2004-2025 ares team, Near et al

Permission to use, copy, modify, and/or distribute this software for any
purpose with or without fee is hereby granted, provided that the above
copyright notice and this permission notice appear in all copies.

THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES
WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF
MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR
ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES
WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN
ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF
OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE.
```

## MAME's `mega32x.cpp` (BSD-3-Clause)

```
Copyright David Haywood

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

## ChaotixRecompiled (MIT)

```
MIT License

Copyright (c) 2026 YuutaTsubasa

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
