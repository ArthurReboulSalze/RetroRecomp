# cdiPC (the machine of the Philips CD-i)

A Philips CD-i game runs on [cdiPC](https://github.com/vs-sr-dev/cdipc) at the revision pinned in `retrorecomp/cdi_engine.py` (`ENGINE_REV`): the
SCC68070, its on-chip devices, the MCD212 video, the CDIC and the slave processor of a Mono-I player. The sources are fetched at that revision
when a conversion needs them (no copy in this repository), adapted by the replacements listed in that file and compiled into the game.

Not compiled: its disc containers and their decoders (CHD, zip, deflate, LZMA, FLAC), its window, its serial port, and its model of the Digital Video
cartridge with the MPEG-1 decoders. The disc provider, the empty cartridge slot, the clock and the gain table are our own files
(`native/cdi_machine/`, MIT).

## Licence

```
MIT License

Copyright (c) 2026 Samuele Voltan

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

## What its author says it was written from

cdiPC's own notice says that its code is its own and that, where another project's source was read, it was read as documentation and
nothing was copied: MAME's CD-i driver files (BSD-3-Clause; Ryan Holtz, Vincent Halver) and its Musashi core (BSD-3-Clause), beside the Philips and
Motorola data sheets and the system ROM's own drivers.
