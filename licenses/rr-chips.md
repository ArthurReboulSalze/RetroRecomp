# RR-Chips and Moira

A Commodore Amiga 500, Amiga 1200, CDTV or Amiga CD32 game converted with the RR-Chips core ([AMIGA.md](../docs/AMIGA.md)) runs on Retro-Recomp's own Amiga
chips (`native/amiga_chips/`): Agnus and Denise on the Amiga 500 and the CDTV, Alice and Lisa on the Amiga 1200 and the CD32, each with its Copper and its Blitter, and on
all Paula, the two CIAs, the keyboard and the control ports. They are original code under Retro-Recomp's MIT licence, contributed by Lorenzo Castelletta.

One third-party component is compiled into such a game: Moira, the CPU core of [vAmiga](https://github.com/dirkwhoffmann/vAmiga) by
Dirk W. Hoffmann (`Core/Components/CPU/Moira`; the 68000 of the Amiga 500 and the CDTV, and the 68EC020 of the other two), at the revision pinned in `retrorecomp/amiga_vamiga.py` (`VAMIGA_REV`), with the changes that
script lists. No other file of vAmiga is in the game; the converter runs vAmiga beside it, to compare the two ([its notice](vamiga.md)).

## MIT License (Moira)

Moira's files say "Copyright (C) Dirk W. Hoffmann" and "Published under the terms of the MIT License"; vAmiga's `LICENSE` page names the
MIT License for it without a full text, so the standard text is reproduced here. The files that `retrorecomp/amiga_vamiga.py` changes stay MIT.

```
MIT License

Copyright (C) Dirk W. Hoffmann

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
