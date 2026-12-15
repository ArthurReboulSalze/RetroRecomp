# VirtualC64, Peddle, reSID and LZ4 (the Commodore 64 machine)

The Commodore 64 profile (experimental: [COMMODORE_64.md](../docs/COMMODORE_64.md)) runs its games on the core of
[VirtualC64](https://github.com/dirkwhoffmann/virtualc64) by Dirk W. Hoffmann, pinned at
[`0e724e1ccf7610ad4bf363d2ea9549f3e9671b02`](https://github.com/dirkwhoffmann/virtualc64/tree/0e724e1ccf7610ad4bf363d2ea9549f3e9671b02)
(`retrorecomp/c64_core.py`, `REVISION`). The converter fetches that revision into the workspace on the first conversion; no file of it is
stored in this repository.

| Part | Author | Licence taken |
|---|---|---|
| VirtualC64's core, with its libraries `rvlib` and `utlib` | Dirk W. Hoffmann | Mozilla Public License 2.0 (some files offer the GPL-3.0-or-later as a choice; the MPL-2.0 is the one taken) |
| Peddle, the 6502 family CPU (`Components/CPU/Peddle`) | Dirk W. Hoffmann | MIT |
| reSID, the SID sound chip (`Components/SID/resid`) | Dag Lem | GNU General Public License, version 2 or any later version |
| LZ4 (`utlib/thirdparty`) | Yann Collet | BSD 2-Clause |

## An exported Commodore 64 game is distributed under the GNU GPL

reSID is free software: "you can redistribute it and/or modify it under the terms of the GNU General Public License as published by the Free
Software Foundation; either version 2 of the License, or (at your option) any later version". A program that contains it, as every
Commodore 64 game exported by Retro-Recomp does, is distributed under the **GNU General Public License, version 2 or any later version**
(<https://www.gnu.org/licenses/old-licenses/gpl-2.0.html>). The MPL-2.0 (its section 3.3), the MIT licence and the BSD 2-Clause licence
all allow their files to be part of such a program; each file keeps its own terms.

What this means for an exported game:

* **Its corresponding source** is: VirtualC64 at the pinned revision above; the list of the files taken from it
  (`native/c64_machine/core/core_files.txt`); the changes Retro-Recomp applies to them at build time, listed one by one in
  `retrorecomp/c64_core.py` (`EDITS` and `CUTS`, each a readable text replacement that must find its pinned text exactly once); and
  Retro-Recomp's own sources at the version named in the game's notices (<https://github.com/ArthurReboulSalze/Retro-Recomp>). A change to
  a file is under that file's own licence.
* **Retro-Recomp's own files** in it (`native/c64_machine/`, the host kit) keep their MIT notice.
* **The game's data is not part of the program's source.** The disk images and the four ROM images (KERNAL, BASIC, characters, 1541 drive)
  embedded in an export are the player's own; the GPL does not make them redistributable, and Retro-Recomp distributes none of them.
* **No noncommercial code** is in the same program.

## What is left out of VirtualC64

The MEGA65 Open ROMs (`Media/OpenRoms.h`, LGPL-3.0), the network servers, the command shell, the ZIP, JSON and PNG libraries and the disk
formats of other computers are never copied, compiled or embedded: `retrorecomp/c64_core.py` refuses a copy that holds one of them.

## Peddle (MIT)

> Copyright (C) Dirk W. Hoffmann. www.dirkwhoffmann.de
>
> Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the
> "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish,
> distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to
> the following conditions:
>
> The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.
>
> THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF
> MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR
> ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH
> THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

## LZ4 (BSD 2-Clause)

> Copyright (C) 2011-2023, Yann Collet.
>
> Redistribution and use in source and binary forms, with or without modification, are permitted provided that the following conditions are
> met:
>
> * Redistributions of source code must retain the above copyright notice, this list of conditions and the following disclaimer.
> * Redistributions in binary form must reproduce the above copyright notice, this list of conditions and the following disclaimer in the
>   documentation and/or other materials provided with the distribution.
>
> THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT
> LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT
> OWNER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT
> LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY
> THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
> OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
