/* The LCD look « Authentic GBC » on the graphics card (HOST_KIT D35, stage 2, 16 December 2026): Authentic GBC v2.2 by fishku,
 * public domain (CC0), Copyright (C) 2024-2025 (libretro/glsl-shaders `handheld/shaders/authentic_gbc/authentic_gbc_single_pass.glsl`,
 * read at 69d34290a8bb; that file sends to `authentic_gbc.glsl` beside it, which states the
 * licence), ported by Retro-Recomp into the common subset of HLSL (ps_4_0) and GLSL 1.20 that rrhk_crts.inc uses:
 * the Game Boy Color's subpixels drawn as shapes (two rectangles each, for the notch, sizes counted on a photo of the panel), the
 * four nearest pixels rasterised into each output pixel with the anti-banding blur, in linear light, as Authentic GBC draws them.
 * The GLSL 1.30 pieces became the common subset (modf split, the four reads unrolled, the rotation table an if chain, rotation 0);
 * the reads never pass the picture's edge.
 * Notice: licenses/crt-lottes.md. Included by rrhk_crt_shader.inc only; staged beside the shell (retrorecomp/hostkit.py).
 *
 * Inputs (rrhk_crt_shader.inc lcd_constants): rr_in = the picture's width, height, 1/width, 1/height; rr_out = the output
 * rectangle; rr_map = the picture's share of its texture; rr_look = the subpixel rendering for the player's own screen (0 off,
 * Authentic GBC's default), its layout (0 RGB, 1 RGB vertical, 2 BGR, 3 BGR vertical), the brightness, the blur (the panel's,
 * scanlines.h rr_lcd_cards); rr_more.w = 0 (the texture's level 0). Its entry: rr_lcd(ipos), ipos in output pixels. */
static const char rrhk_lcd_gbc_body[] =
    "float4 rr_gbc_mix(float4 a, float4 b, float4 t) { return a + (b - a) * t; }\n"
    "float rr_gbc_area(float4 square, float4 rect, float blur) {\n"
    "  float4 range = (rect.zw - rect.xy).xyxy;\n"
    "  float4 lin = clamp(square - rect.xyxy, float4(0.0, 0.0, 0.0, 0.0), range);\n"
    "  if (blur < 1.0e-6) return (lin.z - lin.x) * (lin.w - lin.y);\n"
    "  float4 center = (0.5 * (rect.xy + rect.zw)).xyxy;\n"
    "  float4 dist = abs(square - center);\n"
    "  float4 blur4 = float4(blur, blur, blur, blur);\n"
    "  float4 x = max(0.5 * (max(range, blur4) + blur4) - dist, float4(0.0, 0.0, 0.0, 0.0)) / blur4;\n"
    "  float4 x2 = x * x;\n"
    "  float4 poly = (-0.3635 * x2 + 0.727 * x + 0.1365) * x2 * min(range, blur4);\n"
    "  float4 transition = rr_gbc_mix(poly, range - poly, step(center, square));\n"
    "  float4 res = rr_gbc_mix(lin, transition, step(0.5 * (range - blur4), dist));\n"
    "  return (res.z - res.x) * (res.w - res.y);\n"
    "}\n"
    "float rr_gbc_cover(float4 square, float2 origin, float4 rect1, float4 rect2, float blur) {\n"
    "  return rr_gbc_area(square, origin.xyxy + rect1, blur) + rr_gbc_area(square, origin.xyxy + rect2, blur);\n"
    "}\n"
    "float3 rr_gbc_pixel(float2 origin, float4 rect1, float4 rect2, float2 shift, float2 to_px, float2 offs, float blur) {\n"
    "  return float3(rr_gbc_cover(float4(-shift - 0.5, -shift + 0.5), origin + float2(offs.x - to_px.x / 3.0, offs.y), rect1, rect2, blur),\n"
    "                rr_gbc_cover(float4(-0.5, -0.5, 0.5, 0.5), origin + offs, rect1, rect2, blur),\n"
    "                rr_gbc_cover(float4(shift - 0.5, shift + 0.5), origin + float2(offs.x + to_px.x / 3.0, offs.y), rect1, rect2, blur));\n"
    "}\n"
    "float3 rr_gbc_at(float2 cell) {\n"
    "  cell = clamp(cell, float2(0.0, 0.0), rr_in.xy - float2(1.0, 1.0));\n"
    "  float3 c = RR_FETCH((cell + float2(0.5, 0.5)) * rr_in.zw);\n"
    "  return pow(c, float3(2.2, 2.2, 2.2));\n"
    "}\n"
    "float3 rr_lcd(float2 ipos) {\n"
    "  float2 to_px = rr_out.xy * rr_in.zw;\n"
    "  float2 shift;\n"
    "  if (rr_look.y < 0.5) shift = float2(1.0, 0.0);\n"
    "  else if (rr_look.y < 1.5) shift = float2(0.0, 1.0);\n"
    "  else if (rr_look.y < 2.5) shift = float2(-1.0, 0.0);\n"
    "  else shift = float2(0.0, -1.0);\n"
    "  shift = shift * (rr_look.x / 3.0);\n"
    "  float2 size = to_px * (float2(0.296, 0.910) + (float2(0.75, 0.93) - float2(0.296, 0.910)) * rr_look.z);\n"
    "  float2 notch = to_px * (float2(0.115, 0.166) + (float2(0.29, 0.17) - float2(0.115, 0.166)) * rr_look.z);\n"
    "  float4 rect1 = float4(0.0, 0.0, size.x, size.y - notch.y);\n"
    "  float4 rect2 = float4(notch.x, size.y - notch.y, size.x, size.y);\n"
    "  float2 offs = (to_px - size) * 0.5;\n"
    "  float blur = rr_look.w * min(to_px.x, to_px.y) * 0.5;\n"
    "  float2 coord = ipos * (rr_in.xy * rr_out.zw);\n"
    "  float2 cell = floor(coord);\n"
    "  float2 f = coord - cell;\n"
    "  float2 off = step(float2(0.5, 0.5), f) * 2.0 - 1.0;\n"
    "  float2 o1 = float2(off.x, 0.0), o2 = float2(0.0, off.y);\n"
    "  float3 res = rr_gbc_pixel(-f * to_px, rect1, rect2, shift, to_px, offs, blur) * rr_gbc_at(cell)\n"
    "             + rr_gbc_pixel((o1 - f) * to_px, rect1, rect2, shift, to_px, offs, blur) * rr_gbc_at(cell + o1)\n"
    "             + rr_gbc_pixel((o2 - f) * to_px, rect1, rect2, shift, to_px, offs, blur) * rr_gbc_at(cell + o2)\n"
    "             + rr_gbc_pixel((off - f) * to_px, rect1, rect2, shift, to_px, offs, blur) * rr_gbc_at(cell + off);\n"
    "  return pow(max(res, float3(0.0, 0.0, 0.0)), float3(1.0 / 2.2, 1.0 / 2.2, 1.0 / 2.2));\n"
    "}\n";
