/* The CRT style « Hyllian » on the graphics card (HOST_KIT D35, stage 2, 16 December 2026): Hyllian's crt-hyllian-fast,
 * Copyright (C) 2011-2015 Hyllian, MIT (libretro/glsl-shaders `crt/shaders/hyllian/crt-hyllian-fast.glsl`, read at
 * 69d34290a8bb; ported to GLSL by metallic77): the four-tap cubic filter across, the half-texel shift, the smoothstep
 * scanline, the square-root gamma and the parameters. The dot mask is NOT Hyllian's: the original's is under the GNU GPL
 * (it is crt-geom's) and is not used; ours is CRTS' mask (rrhk_crts.inc rr_mask, public domain) called with two of its
 * kinds, one column each in turn: its grille with the middle third (the magenta column), its slot mask with the same (the
 * green one). The curve is CRTS' too, for CRT curved.
 * Unlike the original, each source row is read at its centre (the original's coordinate falls on the boundary between two rows,
 * where the card's rounding chooses one).
 * Notice: licenses/crt-lottes.md. Included by rrhk_crt_shader.inc only; staged beside the shell (retrorecomp/hostkit.py).
 *
 * Inputs (rrhk_crt_shader.inc hyllian_constants), with CRTS' head (rrhk_crts_hlsl_head / glsl_head) and body before this one:
 *   rr_in   = input grid: width, height (the console's lines), 1/width, 1/height
 *   rr_out  = output rectangle: width, height, 1/width, 1/height
 *   rr_map  = the picture's share of its texture (x, y), warp (x, y; RR_WARP only)
 *   rr_look = Hyllian's SHARPNESS (1), MASK_INTENSITY (0.5), SCANLINES (0.72; 0 where no look draws gaps), BRIGHTBOOST (1.5)
 *   rr_more.x = half a row of the picture (the curve's rows past it are kept on it); rr_more.w = detail, as CRTS': 0 a 2D
 *               picture on the console's grid, 1 a 3D machine's internal resolution, -n mip level n */
static const char rrhk_hyllian_body[] =
    "float3 rr_hy_at(float2 cell, float y) {\n"
    "  float x = clamp(cell.x, 0.0, rr_in.x - 1.0);\n"
    "  float3 c = RR_FETCH(float2((x + 0.5) * rr_in.z, y));\n"
    "  return c * c;\n"
    "}\n"
    "float3 rr_hyllian(float2 ipos) {\n"
    "  float2 uv = ipos * rr_out.zw;\n"
    "#ifdef RR_WARP\n"
    "  float2 p = uv * 2.0 - float2(1.0, 1.0);\n"
    "  p *= float2(1.0 + (p.y * p.y) * rr_map.z, 1.0 + (p.x * p.x) * rr_map.w);\n"
    "  float vin = (1.0 - ((1.0 - saturate(p.x * p.x)) * (1.0 - saturate(p.y * p.y)))) * (0.998 + 0.001 * 3.0);\n"
    "  vin = saturate((-vin) * rr_in.y + rr_in.y);\n"
    "  uv = p * 0.5 + float2(0.5, 0.5);\n"
    "#endif\n"
    "  float2 st = uv * float2(rr_in.x * rr_look.x, rr_in.y);\n"
    "  st.x -= 0.49999;\n"
    "  float2 cell = floor(st);\n"
    "  float2 fp = st - cell;\n"
    "  cell.x = cell.x / rr_look.x;\n"
    "  float detail = max(rr_more.w, 0.0);\n"
    "  float row = clamp(floor(uv.y * rr_in.y), 0.0, rr_in.y - 1.0);\n"
    "  float y = (row + 0.5) * rr_in.w;\n"
    "  y += (clamp(uv.y, rr_more.x, 1.0 - rr_more.x) - y) * detail;\n"    /* the curve can leave the picture */
    "  float step_x = 1.0 / rr_look.x;\n"
    "  float3 c0 = rr_hy_at(float2(cell.x - step_x, cell.y), y);\n"
    "  float3 c1 = rr_hy_at(cell, y);\n"
    "  float3 c2 = rr_hy_at(float2(cell.x + step_x, cell.y), y);\n"
    "  float3 c3 = rr_hy_at(float2(cell.x + 2.0 * step_x, cell.y), y);\n"
    "  float t = fp.x, t2 = fp.x * fp.x, t3 = fp.x * fp.x * fp.x;\n"
    "  float3 color = (-0.5 * t3 + t2 - 0.5 * t) * c0 + (1.5 * t3 - 2.5 * t2 + 1.0) * c1\n"
    "               + (-1.5 * t3 + 2.0 * t2 + 0.5 * t) * c2 + (0.5 * t3 - 0.5 * t2) * c3;\n"
    "  color = saturate(color);\n"
    "  float d = 1.0 - abs(fp.y * 2.0 - 1.0);\n"
    "  d = d * d * (3.0 - 2.0 * d);\n"
    "  color *= rr_look.z * d * rr_look.w + 1.0 - rr_look.z;\n"
    /* the mask, locked to the picture's sampled position as the picture is (the same half-texel shift): column even or odd. The
     * pixel's index plus the shift rounded once: at a whole scale (320 columns at 2880) the boundary falls within float precision
     * of every pixel's centre, and rounding pixel by pixel broke the alternation */
    "  float column = floor(ipos.x) + floor(0.5 - 0.49999 * rr_out.x * rr_in.z / rr_look.x);\n"
    "  column = floor(column / rr_more.y);\n"
    "  float odd = column - 2.0 * floor(column * 0.5);\n"
    "  color *= rr_mask(float2(1.5, 0.0), 1.0 - rr_look.y, odd < 0.5 ? 1.0 : 2.0);\n"
    "#ifdef RR_WARP\n"
    "  color *= vin;\n"
    "#endif\n"
    "  return sqrt(color);\n"
    "}\n";
