# xdms, the DMS unpacker (Commodore Amiga floppy disks)

`retrorecomp/amiga_dms.py` reads the DMS archives (Disk Masher System) of Amiga floppy disks. The format has no official description: the module was written
from a description of it made by reading the source of the Rust crate [xdms](https://crates.io/crates/xdms) 0.2.0, by Mikael Lund. The layouts, the constants and the
rules are the crate's; none of its files is copied, fetched or compiled. The module works in the converter only: nothing of it is in an Amiga game.

The crate is offered under the MIT licence or the Apache License 2.0; Retro-Recomp takes the MIT licence, below. The crate is itself a port of **xDMS**, written by
André Rodrigues de la Rocha and placed in the public domain: thanks to its author. The copy of xDMS inside vAmiga is named in [vamiga.md](vamiga.md).

## Licence

```
MIT License

Copyright (c) 2026 Mikael Lund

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
