# vAmiga Core and Moira

The Commodore Amiga and Amiga 1200 profiles ([AMIGA.md](../docs/AMIGA.md)) run their games on the Amiga
machine of [vAmiga](https://github.com/dirkwhoffmann/vAmiga) by Dirk W. Hoffmann, pinned at
[`6b213ea37db742cba9c1837c350e928b500df34a`](https://github.com/dirkwhoffmann/vAmiga/tree/6b213ea37db742cba9c1837c350e928b500df34a)
(`retrorecomp/amiga_vamiga.py`, `VAMIGA_REV`). The converter fetches that revision into the workspace on the first conversion;
nothing of vAmiga is stored in this repository.

vAmiga's own `LICENSE` page divides the project in three parts, and Retro-Recomp uses two of them:

| Part | Where | Terms | Used by Retro-Recomp |
| --- | --- | --- | --- |
| The vAmiga application | everything outside `Core/` | GPL-3.0 or later | No: not compiled, not copied, not read to write ours |
| The Amiga machine (the "Core") | `Core/` | **Mozilla Public License 2.0**, stated in each file's header | Yes: the Core files we compile |
| The CPU emulator Moira | `Core/Components/CPU/Moira` | **MIT License**, stated in each file's header | Yes: its instruction templates run the 68000 and the Amiga 1200's 68EC020, and the generated native steps call them |

## Mozilla Public License 2.0 (the Core)

The Core files we compile are published under the Mozilla Public License, version 2.0. Their headers read: "Licensed under the
Mozilla Public License v2. See https://mozilla.org/MPL/2.0 for license information." The full text is at
<https://mozilla.org/MPL/2.0/>; it is a file-level (weak) copyleft licence.

* **Our changes to those files are MPL-2.0 too.** `retrorecomp/amiga_vamiga.py` copies `Core/` of the pinned revision into a build
  folder and applies a list of text replacements (each must find its pinned text exactly once, so an upstream change fails loudly
  instead of building something else). The modified Core files stay under the MPL-2.0, keep their headers and their notices, and
  the replacements are the readable record of every change: that script is the "Source Code Form" of our modifications, under
  the MIT licence of Retro-Recomp as a script, and the text it inserts into an MPL-2.0 file is MPL-2.0.
* **Our own files are not covered by the MPL-2.0.** The glue around the machine (`native/amiga_machine/`, the resload layer
  `native/amiga_whdload/`, the host-kit adapter, the converter modules) is Retro-Recomp's own code under the MIT licence; it
  uses the Core through its interfaces and contains no Core file.
* **Source availability.** The pinned revision is public at the address above. A distributed executable that contains compiled Core
  files is accompanied by this notice, the revision, and the build script that shows every change we made.

## MIT License (Moira)

Moira, the 68000 core inside the Core, is published under the MIT License. Its files say "Copyright (C) Dirk W. Hoffmann" and
"Published under the terms of the MIT License"; vAmiga's `LICENSE` page names the MIT License for it without a full text, so the
standard text is reproduced here. The few Moira files that `retrorecomp/amiga_vamiga.py` changes (so that a guarded native step
can call an instruction's template and a hook can run it instead of the jump table) stay MIT.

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

## Third-party files inside the Core

The Core also compiles the files below, unchanged, each under its own terms. The MIT License is the text given above for Moira, with the
copyright lines of this table.

| Part | Where in `Core/` | Terms |
| --- | --- | --- |
| cpp-httplib 0.18.3 | `ThirdParty/httplib.h`, `utlib/thirdparty/httplib.h` | MIT License. Copyright (c) 2024 Yuji Hirose |
| JSON for Modern C++ 3.12.0 | `ThirdParty/json.h`, `utlib/thirdparty/json.h` | MIT License. Copyright 2013-2025 Niels Lohmann; parts: copyright 2016-2021 Evan Nemerson, 2018 The Abseil Authors, 2008-2009 Björn Hoehrmann, 2009 Florian Loitsch |
| miniz 3.1.0 | `utlib/thirdparty/miniz.h` | MIT License. Copyright 2013-2014 RAD Game Tools and Valve Software; 2010-2014 Rich Geldreich and Tenacious Software LLC |
| The small ZIP library over miniz | `utlib/thirdparty/zip.c`, `zip.h` | no terms in its files but the MIT License's disclaimer of warranty |
| LZ4 | `utlib/thirdparty/lz4.c`, `lz4.h` | BSD 2-Clause License, below. Copyright (C) 2011-2023, Yann Collet |
| xDMS, the DMS unpacker | `rvlib/ThirdParty/xdms/` | public domain, written by Andre Rodrigues de la Rocha |
| The boot drivers of two expansion boards | `Components/Zorro/HdControllerRom.h`, `DiagBoardRom.h` | from [AmiEmu](https://github.com/mras0/AmiEmu), MIT License. Copyright (c) 2022 Michael Rasmussen |

DiagROM (`Media/Rom/DiagRom.h`, MIT) belongs to vAmiga's headless test program and is in no game.

### LZ4 (BSD 2-Clause License)

```
LZ4 - Fast LZ compression algorithm
Copyright (C) 2011-2023, Yann Collet.

BSD 2-Clause License (http://www.opensource.org/licenses/bsd-license.php)

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are
met:

 * Redistributions of source code must retain the above copyright
notice, this list of conditions and the following disclaimer.
 * Redistributions in binary form must reproduce the above
copyright notice, this list of conditions and the following disclaimer
in the documentation and/or other materials provided with the
distribution.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS
"AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT
LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR
A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT
OWNER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL,
SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT
LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE,
DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY
THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT
(INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
```

## What is not used

* The vAmiga application (GPL-3.0 or later), its manuals and its graphical front end.
* A Kickstart of ours: the machine starts from an authored boot ROM. An install that asks for a Kickstart uses the player's own image,
  which that game then holds. Retro-Recomp stores, fetches and ships no Commodore or Cloanto code.
* WHDLoad itself: it is closed source and is not run. Our MIT resload layer replaces the part of it a game calls.
