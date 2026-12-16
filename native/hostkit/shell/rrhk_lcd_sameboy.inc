/* The LCD look « SameBoy » on the graphics card (HOST_KIT D35, stage 2, 16 December 2026): SameBoy's LCD shader, by LIJI32
 * (Lior Halphon), MIT, Copyright (c) 2015-2016 Lior Halphon (libretro/glsl-shaders `handheld/shaders/sameboy-lcd.glsl`, read at
 * 69d34290a8bb; SameBoy's own Shaders/LCD.fsh with its numbers as parameters), ported by Retro-Recomp into the common subset of HLSL (ps_4_0) and
 * GLSL 1.20 that rrhk_crts.inc uses: each pixel cut in sixths, its R G B columns walking into the neighbours', its top and bottom
 * sixths blending with the rows above and below and darkened by the rows' depth, as SameBoy draws them. The pixels are read
 * exactly (SameBoy asks for nearest filtering: here each read is a texel's centre) and never past the picture's edge.
 * Notice: licenses/sameboy-lcd.md. Included by rrhk_crt_shader.inc only; staged beside the shell (retrorecomp/hostkit.py).
 *
 * Inputs (rrhk_crt_shader.inc lcd_constants): rr_in = the picture's width, height, 1/width, 1/height; rr_out = the output
 * rectangle; rr_map = the picture's share of its texture; rr_look = SameBoy's COLOR_LOW, COLOR_HIGH, SCANLINE_DEPTH (the panel's,
 * scanlines.h rr_lcd_cards); rr_more.w = 0 (the texture's level 0). Its entry: rr_lcd(ipos), ipos in output pixels. */
static const char rrhk_lcd_sameboy_body[] =
    "float3 rr_lcd_mix(float3 a, float3 b, float t) { return a + (b - a) * t; }\n"
    "float3 rr_lcd_at(float2 cell) {\n"
    "  cell = clamp(cell, float2(0.0, 0.0), rr_in.xy - float2(1.0, 1.0));\n"
    "  return RR_FETCH((cell + float2(0.5, 0.5)) * rr_in.zw);\n"
    "}\n"
    "float3 rr_lcd(float2 ipos) {\n"
    "  float2 coord = ipos * (rr_in.xy * rr_out.zw);\n"
    "  float2 cell = floor(coord);\n"
    "  float2 pos = coord - cell;\n"
    "  float2 sub = frac(coord * 6.0);\n"
    "  float low = rr_look.x, high = rr_look.y, depth = rr_look.z;\n"
    "  float3 center = rr_lcd_at(cell);\n"
    "  float3 left = rr_lcd_at(cell + float2(-1.0, 0.0));\n"
    "  float3 right = rr_lcd_at(cell + float2(1.0, 0.0));\n"
    "  if (pos.y < 1.0 / 6.0) {\n"
    "    float m = 0.5 - sub.y / 2.0, s = sub.y * depth + (1.0 - depth);\n"
    "    center = rr_lcd_mix(center, rr_lcd_at(cell + float2(0.0, -1.0)), m) * s;\n"
    "    left = rr_lcd_mix(left, rr_lcd_at(cell + float2(-1.0, -1.0)), m) * s;\n"
    "    right = rr_lcd_mix(right, rr_lcd_at(cell + float2(1.0, -1.0)), m) * s;\n"
    "  } else if (pos.y > 5.0 / 6.0) {\n"
    "    float m = sub.y / 2.0, s = (1.0 - sub.y) * depth + (1.0 - depth);\n"
    "    center = rr_lcd_mix(center, rr_lcd_at(cell + float2(0.0, 1.0)), m) * s;\n"
    "    left = rr_lcd_mix(left, rr_lcd_at(cell + float2(-1.0, 1.0)), m) * s;\n"
    "    right = rr_lcd_mix(right, rr_lcd_at(cell + float2(1.0, 1.0)), m) * s;\n"
    "  }\n"
    "  float3 midleft = rr_lcd_mix(left, center, 0.5);\n"
    "  float3 midright = rr_lcd_mix(right, center, 0.5);\n"
    "  float3 a, b;\n"
    "  if (pos.x < 1.0 / 6.0) {\n"
    "    a = float3(high * center.r, low * center.g, high * left.b);\n"
    "    b = float3(high * center.r, low * center.g, low * left.b);\n"
    "  } else if (pos.x < 2.0 / 6.0) {\n"
    "    a = float3(high * center.r, low * center.g, low * left.b);\n"
    "    b = float3(high * center.r, high * center.g, low * midleft.b);\n"
    "  } else if (pos.x < 3.0 / 6.0) {\n"
    "    a = float3(high * center.r, high * center.g, low * midleft.b);\n"
    "    b = float3(low * midright.r, high * center.g, low * center.b);\n"
    "  } else if (pos.x < 4.0 / 6.0) {\n"
    "    a = float3(low * midright.r, high * center.g, low * center.b);\n"
    "    b = float3(low * right.r, high * center.g, high * center.b);\n"
    "  } else if (pos.x < 5.0 / 6.0) {\n"
    "    a = float3(low * right.r, high * center.g, high * center.b);\n"
    "    b = float3(low * right.r, low * midright.g, high * center.b);\n"
    "  } else {\n"
    "    a = float3(low * right.r, low * midright.g, high * center.b);\n"
    "    b = float3(high * right.r, low * right.g, high * center.b);\n"
    "  }\n"
    "  return rr_lcd_mix(a, b, sub.x);\n"
    "}\n";
