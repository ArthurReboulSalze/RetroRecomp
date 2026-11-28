# The audio decoders of the ScummVM runtime (Ogg Vorbis, FLAC, MP3)

Built from source, static, into the ScummVM runtime of the adventure executables (docs/SCUMMVM.md) so that games with Ogg Vorbis,
FLAC or MP3 audio (CD tracks ripped to files, compressed speech) play. Each library is fetched at its pin by `retrorecomp/scummvm_build.py`
(listed in docs/UPSTREAMS.md) and built by it; none is copied into the repository, and none is in the converter's own MIT code.

| Library | Pin | Licence |
| --- | --- | --- |
| libogg 1.3.5 | https://github.com/xiph/ogg, tag `v1.3.5`, commit `e1774cd77f471443541596e09078e78fdc342e4f` | BSD-3-Clause (Xiph.Org), text below |
| libvorbis 1.3.7 | https://github.com/xiph/vorbis, tag `v1.3.7`, commit `0657aee69dec8508a0011f47f3b69d7538e9d262` | BSD-3-Clause (Xiph.Org), text below |
| libFLAC 1.4.3 (the library only: no flac programs) | https://github.com/xiph/flac, tag `1.4.3`, commit `28e4f0528c76b296c561e922ba67d43751990599` | BSD-3-Clause (Xiph.Org), text below |
| libmad 0.15.1b | https://sourceforge.net/projects/mad/, `libmad-0.15.1b.tar.gz`, 502,379 bytes, SHA-256 `bbfac3ed6bfbc2823d3775ebb931087371e142bb0e9bb1bee51a76a6e0078690` | GPL-2.0-or-later (Underbit Technologies), see below; with Debian's two security patches (below) |

The three Xiph libraries are under the BSD-3-Clause licence, compatible with the GPL-3.0-or-later of the ScummVM runtime that links
them; their notices below travel with every executable (a binary must reproduce them). libmad is under the GNU General Public License
version 2 or (at your option) any later version: that is compatible with the GPL-3.0-or-later runtime, and it is linked into the ScummVM
program only, never into Retro-Recomp's MIT code. Its full corresponding source is the pinned tarball, part of the source archive offered
with the executables (docs/UPSTREAMS.md; the written offer in licenses/scummvm.md). The GPL text is in native/scummvm/LICENSE and inside
every such executable.

## libogg 1.3.5

```
Copyright (c) 2002, Xiph.org Foundation

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions
are met:

- Redistributions of source code must retain the above copyright
notice, this list of conditions and the following disclaimer.

- Redistributions in binary form must reproduce the above copyright
notice, this list of conditions and the following disclaimer in the
documentation and/or other materials provided with the distribution.

- Neither the name of the Xiph.org Foundation nor the names of its
contributors may be used to endorse or promote products derived from
this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS
``AS IS'' AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT
LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR
A PARTICULAR PURPOSE ARE DISCLAIMED.  IN NO EVENT SHALL THE FOUNDATION
OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL,
SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT
LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE,
DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY
THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT
(INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
```

## libvorbis 1.3.7

```
Copyright (c) 2002-2020 Xiph.org Foundation

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions
are met:

- Redistributions of source code must retain the above copyright
notice, this list of conditions and the following disclaimer.

- Redistributions in binary form must reproduce the above copyright
notice, this list of conditions and the following disclaimer in the
documentation and/or other materials provided with the distribution.

- Neither the name of the Xiph.org Foundation nor the names of its
contributors may be used to endorse or promote products derived from
this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS
``AS IS'' AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT
LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR
A PARTICULAR PURPOSE ARE DISCLAIMED.  IN NO EVENT SHALL THE FOUNDATION
OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL,
SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT
LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE,
DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY
THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT
(INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
```

## libFLAC 1.4.3

```
Copyright (C) 2000-2009  Josh Coalson
Copyright (C) 2011-2023  Xiph.Org Foundation

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions
are met:

- Redistributions of source code must retain the above copyright
notice, this list of conditions and the following disclaimer.

- Redistributions in binary form must reproduce the above copyright
notice, this list of conditions and the following disclaimer in the
documentation and/or other materials provided with the distribution.

- Neither the name of the Xiph.Org Foundation nor the names of its
contributors may be used to endorse or promote products derived from
this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS
``AS IS'' AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT
LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR
A PARTICULAR PURPOSE ARE DISCLAIMED.  IN NO EVENT SHALL THE FOUNDATION OR
CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL,
EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO,
PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR
PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF
LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING
NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS
SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
```

## libmad 0.15.1b

libmad is built with Debian's two security fixes for CVE-2017-8372, CVE-2017-8373 and CVE-2017-8374, from the libmad source package
0.15.1b-8+deb9u1 (DSA-4192-1, DLA-1380-1), written by Kurt Roeckx and distributed under libmad's own licence (GPL-2.0-or-later). They
are kept byte for byte in `native/scummvm/libmad/` and pinned by size and SHA-256:

| Patch | Fetched from | Size | SHA-256 |
| --- | --- | --- | --- |
| `md_size.diff` (the size of the main data: CVE-2017-8372, CVE-2017-8373) | https://sources.debian.org/data/main/libm/libmad/0.15.1b-8%2Bdeb9u1/debian/patches/md_size.diff | 2,295 bytes | `6bb89c1b244912e6a863b451743e4c19145f0b75b8ac502eedc5f8b9bf998fdd` |
| `length-check.patch` (the size checked before every read: CVE-2017-8374) | https://sources.debian.org/data/main/libm/libmad/0.15.1b-8%2Bdeb9u1/debian/patches/length-check.patch | 24,629 bytes | `388f2fde37cb6bce2f58324880095efc41e490f41ef06bbac8ca850f7ac58728` |

```
 libmad - MPEG audio decoder library
 Copyright (C) 2000-2004 Underbit Technologies, Inc.

 This program is free software; you can redistribute it and/or modify
 it under the terms of the GNU General Public License as published by
 the Free Software Foundation; either version 2 of the License, or
 (at your option) any later version.

 This program is distributed in the hope that it will be useful,
 but WITHOUT ANY WARRANTY; without even the implied warranty of
 MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 GNU General Public License for more details.

 You should have received a copy of the GNU General Public License
 along with this program; if not, write to the Free Software
 Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  USA

 If you would like to negotiate alternate licensing terms, you may do
 so by contacting: Underbit Technologies, Inc. <info@underbit.com>
```
