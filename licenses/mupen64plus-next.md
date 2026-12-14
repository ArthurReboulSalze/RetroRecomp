# Mupen64Plus-Next (the Nintendo 64 machine)

The Nintendo 64 profile ([NINTENDO_64.md](../docs/NINTENDO_64.md)) runs its games on the libretro core
[Mupen64Plus-Next](https://github.com/libretro/mupen64plus-libretro-nx), pinned at
[`15bada85906593376e8fd697f1b0b3af3a20f512`](https://github.com/libretro/mupen64plus-libretro-nx/tree/15bada85906593376e8fd697f1b0b3af3a20f512)
(`retrorecomp/n64_core.py`, `CORE_REV`). The converter fetches that revision into the workspace on the first conversion; nothing of
it is stored in this repository. Its authors are the Mupen64Plus team, the libretro contributors and, for its parts, those named
below and in each file.

## An exported Nintendo 64 game is distributed under the GNU GPL, version 3

What an exported game contains, and the terms of each part (every file the compiler reads was checked against its own notice; the
check is repeated for every change of the pin):

| Part | Licence |
|---|---|
| Mupen64Plus core (`mupen64plus-core`), its HLE RSP plugin and the libretro glue `libretro/libretro.c` | GPL-2.0-or-later |
| The cxd4 RSP interpreter (`mupen64plus-rsp-cxd4`) | CC0-1.0 |
| The answer to the CIC-NUS-6105 challenge (`n64_cic_nus_6105.c` in the core) | BSD-2-Clause |
| ParaLLEl-RSP (`mupen64plus-rsp-paraLLEl`) | MIT |
| GNU Lightning, the code generator of ParaLLEl-RSP | LGPL-3.0-or-later |
| ParaLLEl-RDP and its Vulkan helpers (`mupen64plus-video-paraLLEl/parallel-rdp`) | MIT |
| The Vulkan headers and volk | Apache-2.0 / MIT |
| libretro-common | MIT |
| zlib, libpng, minizip, md5, xxHash (in `custom/` and `mupen64plus-core/subprojects/`) | Zlib, Libpng, Zlib, Public Domain, BSD-2-Clause |
| The OS-abstraction files of GLideN64 (`osal_files_*.c`, Mupen64Plus code) | GPL-2.0-or-later |

GNU Lightning is LGPL-3.0-or-later and the Vulkan headers are Apache-2.0: both are compatible with the GPL version 3 and not with
version 2 only. So a program that contains the Mupen64Plus core (GPL-2.0-or-later) with them is distributed under the **GNU
General Public License, version 3**. Its full text: <https://www.gnu.org/licenses/gpl-3.0.html>.

What this means for an exported game:

* **The whole program is GPL-3.0.** Retro-Recomp's own files in it (the session, the player and the VR4300 hooks in
  `native/n64_machine/`, our glue in `native/n64_machine/glue/`, the host kit, the converter's generated blocks) keep their MIT
  notice, which the GPL allows; the combined program is under the GPL, version 3. The generated native blocks compile the core's own
  instruction functions (`n64_exec.h`, taken from `pure_interp.c` at build time) and so carry its GPL-2.0-or-later terms.
* **Its corresponding source** is: Mupen64Plus-Next at the pinned revision above; the changes Retro-Recomp applies to it at build
  time, listed one by one in `retrorecomp/n64_core.py` (`REPLACEMENTS` and the split of the pure interpreter, each a readable text
  replacement that must find its pinned text exactly once); and Retro-Recomp's own sources at the version named in the game's
  notices (<https://github.com/ArthurReboulSalze/RetroRecomp>). Our changes to the core's files are GPL-2.0-or-later, like those
  files.
* **The game's data is not part of the program's source.** The cartridge image embedded in an export is the player's own; the GPL
  does not make it redistributable, and Retro-Recomp distributes none.
* **No noncommercial code** is in the program.

## Parts of the pinned core that are never used

* **angrylion-rdp-plus** (`mupen64plus-video-angrylion`) is under the old MAME licence, which forbids commercial use. It is never
  copied out of the checkout, never compiled and never in an export or its sources; the converter refuses to build if any angrylion
  file reaches the build folder.
* **The GLideN64 renderer** is GPL-2.0-only, which cannot be combined with GNU Lightning and the Apache-2.0 Vulkan headers: it is
  not compiled. Only its two OS-abstraction files (Mupen64Plus code, GPL-2.0-or-later) are.
* **Eleven upstream files with no licence notice** (the ParaLLEl plugin glue, `z64.h`, the plugin specification header and five
  small libretro headers) are not copied: Retro-Recomp's own MIT files in `native/n64_machine/glue/`, written from the interfaces
  they implement, stand in for those it needs. Their authors were not asked for anything.
* **The new dynamic recompiler** is not compiled: the core's interpreters run, and the native blocks replace hot code.

## Changes Retro-Recomp makes to the core (build time)

Recorded in `retrorecomp/n64_core.py`: only the parts listed in `COPIED` are copied into a build folder; libretro.c includes our
glue's interface; the pure interpreter is split into `n64_exec.h` (its instruction functions and an always-inlined `execute_op`)
and a run loop that calls the hooks of the native blocks and of the observation; the cached interpreter counts the instructions it
runs; the built-in ROM database is read from memory instead of being written into a folder of the host and read back.

## Notices of the MIT and BSD parts

**MIT License**, for each of these, with its copyright line:

* ParaLLEl-RSP: Copyright (c) 2020 Hans-Kristian Arntzen
* ParaLLEl-RDP: Copyright (c) 2020-2021 Themaister; its Vulkan helpers: Copyright (c) 2017-2022 Hans-Kristian Arntzen
* volk: Copyright (c) 2018-2022 Arseny Kapoulkine
* libretro-common: Copyright (C) 2010-2023 The RetroArch team

```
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

**`n64_cic_nus_6105.c`** (BSD-2-Clause):

```
Copyright 2011 X-Scale. All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:

   1. Redistributions of source code must retain the above copyright notice,
      this list of conditions and the following disclaimer.
   2. Redistributions in binary form must reproduce the above copyright
      notice, this list of conditions and the following disclaimer in the
      documentation and/or other materials provided with the distribution.

THIS SOFTWARE IS PROVIDED BY X-Scale ``AS IS'' AND ANY EXPRESS OR IMPLIED
WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF
MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO
EVENT SHALL X-Scale OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT,
INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT
LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA,
OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF
LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING
NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE,
EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.

The views and conclusions contained in the software and documentation are
those of the authors and should not be interpreted as representing official
policies, either expressed or implied, of X-Scale.
```

**xxHash** (BSD 2-Clause License):

```
xxHash - Extremely Fast Hash algorithm
Header File
Copyright (C) 2012-present, Yann Collet.

BSD 2-Clause License (https://www.opensource.org/licenses/bsd-license.php)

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

GNU Lightning is Copyright (C) 2012-2023 Free Software Foundation, Inc.; its licence: <https://www.gnu.org/licenses/lgpl-3.0.html>. The
Vulkan headers are The Khronos Group's; the Apache License 2.0: <https://www.apache.org/licenses/LICENSE-2.0>.
