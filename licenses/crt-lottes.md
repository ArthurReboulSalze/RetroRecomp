# CRTS (crt-lottes-fast), Hyllian, SameBoy LCD and Authentic GBC

The shaders of the looks' graphics-card pass: CRTS for the CRT looks, Hyllian for the CRT style of that name, SameBoy LCD
and Authentic GBC for two LCD styles (below).

## CRTS (crt-lottes-fast)

Timothy Lottes, "PUBLIC DOMAIN CRT-STYLED SCALAR" (CRTS, 20180120b), adapted for RetroArch by hunterk;
ported by Retro-Recomp to one source for Direct3D 11 (HLSL) and OpenGL (GLSL 1.20) in
`native/hostkit/shell/rrhk_crts.inc`, the CRT looks' graphics-card pass (host kit decision D35).

Source: https://github.com/libretro/glsl-shaders/blob/a35069864b4bf30f8c8e740d57206543fb7e745e/crt/shaders/crt-lottes-fast.glsl

The file states its licence as follows:

LICENSE = UNLICENSE (aka PUBLIC DOMAIN)

This is free and unencumbered software released into the public domain.

Anyone is free to copy, modify, publish, use, compile, sell, or distribute this
software, either in source code form or as a compiled binary, for any purpose,
commercial or non-commercial, and by any means.

In jurisdictions that recognize copyright laws, the author or authors of this
software dedicate any and all copyright interest in the software to the public
domain. We make this dedication for the benefit of the public at large and to
the detriment of our heirs and successors. We intend this dedication to be an
overt act of relinquishment in perpetuity of all present and future rights to
this software under copyright law.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN
ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION
WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

For more information, please refer to <http://unlicense.org/>

Retro-Recomp's port keeps CRTS' 8-tap filter, warp, masks, tone map and saturation option. The numbers each CRT style
hands it (soft, sharp, arcade: `native/scanlines.h`), the mask's larger cells on tall screens and the gain after the mask
are Retro-Recomp's own (MIT), as are the LCD looks drawn without the graphics card.

## Hyllian (the CRT style « Hyllian »)

Hyllian's crt-hyllian-fast (ported to GLSL by metallic77), as carried by RetroArch; ported by Retro-Recomp to the same pass in
`native/hostkit/shell/rrhk_crt_hyllian.inc` (host kit decision D35, 16 December 2026).

Source: https://github.com/libretro/glsl-shaders/blob/69d34290a8bb300764b7fcf4171c820874c6e09a/crt/shaders/hyllian/crt-hyllian-fast.glsl

The file states its licence as follows:

Hyllian's CRT Shader
with cgwg's magenta/green dotmask
ported to GLSL by metallic77

Copyright (C) 2011-2015 Hyllian - sergiogdb@gmail.com

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in
all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
THE SOFTWARE.

**The dot mask is Retro-Recomp's own (CRTS).** The original's mask lines are credited to cgwg and match the GNU GPL shader
crt-geom; Retro-Recomp's port does not use them. It draws the mask by calling CRTS' `rr_mask` (public domain, above) with two
of its mask kinds in turn.

## SameBoy LCD (the LCD style « SameBoy »)

SameBoy's LCD shader by LIJI32 (Lior Halphon), as carried by RetroArch; ported by Retro-Recomp to the same pass in
`native/hostkit/shell/rrhk_lcd_sameboy.inc` (host kit decision D35, 16 December 2026). It reads each pixel exactly and never
past the picture's edge; the numbers each handheld's panel hands it are Retro-Recomp's (`native/scanlines.h`).

Source: https://github.com/libretro/glsl-shaders/blob/69d34290a8bb300764b7fcf4171c820874c6e09a/handheld/shaders/sameboy-lcd.glsl

The file states its licence as follows:

SameBoy LCD shader
Author: LIJI32
License: MIT

Copyright (c) 2015-2016 Lior Halphon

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

SameBoy's own repository (https://github.com/LIJI32/SameBoy) states the Expat (MIT) licence for its shaders too.

## Authentic GBC (the LCD style « Authentic GBC »)

Authentic GBC v2.2 by fishku, its single-pass version, as carried by RetroArch; ported by Retro-Recomp to the same pass in
`native/hostkit/shell/rrhk_lcd_gbc.inc` (host kit decision D35, 16 December 2026). The subpixel rendering for the player's own
screen is off, the shader's default; the numbers each handheld's panel hands it are Retro-Recomp's (`native/scanlines.h`).

The code ported is the single-pass file:
https://github.com/libretro/glsl-shaders/blob/69d34290a8bb300764b7fcf4171c820874c6e09a/handheld/shaders/authentic_gbc/authentic_gbc_single_pass.glsl

That file states no licence of its own: its line 3 reads « See the main shader file for copyright and other information. ».
The licence is stated by the main file of the same directory and revision:
https://github.com/libretro/glsl-shaders/blob/69d34290a8bb300764b7fcf4171c820874c6e09a/handheld/shaders/authentic_gbc/authentic_gbc.glsl

Its header reads:

Authentic GBC by fishku
Copyright (C) 2024-2025
Public domain license (CC0)

CC0 1.0 Universal waives the author's copyright as far as the law allows: https://creativecommons.org/publicdomain/zero/1.0/

## Why this shader

Every game of every machine on the host kit carries the same looks. Many of the
host kit's machines compile code under noncommercial terms (PolyForm
Noncommercial and the like), which cannot sit in one executable with code under
the GNU GPL. So the CRT and LCD looks use only public-domain (Unlicense, CC0) or MIT shaders. The
well-known CRT shaders crt-geom, crt-easymode, crt-royale, crt-guest-advanced,
zfast_crt and crt-pi are under the GPL and are not used.

crt-geom-mini (DariusG, glsl-shaders `crt/shaders/crt-geom-mini.glsl` at the
same revision) carries an MIT notice but is not used. It describes itself as a
"CRT-Geom replica", and its code is crt-geom's (GPL-2.0-or-later, cgwg,
Themaister and DOLLS):
- the same `scanlineWeights(distance, color)` function, with crt-geom's
  Gaussian beam width `0.3 + 0.1 * ...` from crt-geom's `USEGAUSSIAN` branch;
- the same `ratio_scale` and `uv_ratio = fract(ratio_scale)`;
- the two lines `weights = scanlineWeights(uv_ratio.y, col)` and
  `weights2 = scanlineWeights(1.0 - uv_ratio.y, col2)` (crt-geom lines
  487-488, crt-geom-mini lines 196-197).

A third party cannot relicense a derivative of a GPL file, so its MIT notice
cannot be relied on.
