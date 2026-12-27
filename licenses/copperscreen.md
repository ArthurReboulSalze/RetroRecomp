# CopperScreen: the Amiga CD32's Akiko chip

Retro-Recomp's model of the Akiko chip (`native/amiga_cd32/akiko.h` and `akiko.cpp`: registers, chunky-to-planar converter, the memory
of the saves, the controller of the CD drive) and the times its head takes to travel (`travel()` of `native/amiga_cd32/cd_board.h`) are rewritten in C++ from [CopperScreen](https://github.com/ilehtoranta/CopperScreen) by
ilehtoranta, commit `6387b164f97dc8935fe48cf42c1f1b57ec64cc8b`, files `LightweightAkiko.cs`, `LightweightAkikoCd.cs` and
`LightweightCd32Eeprom.cs` of `CopperMod.Amiga.Lightweight/`. Nothing else of CopperScreen is used.

Its own origin: CopperScreen's author names WinUAE (GPL-2.0) as his reference for this chip. The project's page `docs/engine/CD32.md` (read at
commit `265d6601`) says that Akiko's access widths, checksums, rings, block priority and subcode layout were implemented against
WinUAE's `akiko.cpp`. He publishes the result under the MIT license below, which is what Retro-Recomp relies on. The author of
Retro-Recomp's version worked from CopperScreen's files and says that he did not read WinUAE's source; a review found no text of it here.

Its license:

MIT License

Copyright (c) 2026 ilehtoranta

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
