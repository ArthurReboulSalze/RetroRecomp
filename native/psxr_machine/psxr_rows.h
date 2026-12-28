/* PSXRecomp's CPU picture drawn a row at a time. Included by the engine's gpu_sw_renderer.c (retrorecomp/psxr_engine.py, FIXES), after its
 * `blend_pixels` and its targets. It follows the arithmetic of that file's own loops, so it is under the engine's terms (licenses/psxrecomp.md).
 *
 * Every point gets the same float arithmetic as in the engine's loops (`put_opaque`, `put_textured`, `texel_fetch`), worked out for a piece of the
 * row first, which the compiler does several at a time. Then the points are read and written one after the other, in the same order, so that a
 * texture lying under the picture being drawn gives the same points. Bilinear filtering keeps the engine's loops.
 *
 * Built with RR_REFERENCE, none of it is there and the engine's loops draw everything: tools/psxr_speed_selftest.py compares the two. */
#define RR_PIECE 256
#define RR_ALWAYS static inline __attribute__((always_inline))
typedef struct { int xa, span; float ua, ub, va, vb, qa, qb, uqa, uqb, vqa, vqb, ra, rb, ga, gb, ba, bb; } RowIn;
RR_ALWAYS int rr_row_limits(const RTarget *t, int y, int *sx, int *ex) {
    if (y < 0 || y >= t->h) return 0;
    if (*sx < 0) *sx = 0;
    if (*ex > t->w) *ex = t->w;
    return *sx < *ex;
}
RR_ALWAYS void rr_textured_row_body(const RTarget *t, int y, int sx, int ex, const RowIn *in, uint16_t clut_x, uint16_t clut_y,
                                    uint16_t texpage, const int depth, const int perspective, const int shade /* 0 as it is, 1 one colour, 2 a colour per point */) {
    int32_t at[RR_PIECE], part[RR_PIECE], mr[RR_PIECE], mg[RR_PIECE], mb[RR_PIECE];
    const int um = ~(g_tw_mask_x * 8), uo = (g_tw_off_x & g_tw_mask_x) * 8, vm = ~(g_tw_mask_y * 8), vo = (g_tw_off_y & g_tw_mask_y) * 8;
    const int tpx = (texpage & 0xF) * 64, tpy = (int)PSX_GPU_TPAGE_Y_BITS(texpage) * 256;
    const uint16_t *const vram = g_vram, *const clut = g_vram + (clut_y & (VRAM_HEIGHT - 1)) * VRAM_WIDTH;
    uint16_t *const row = t->buf + (size_t)y * t->w;
    const int semi = g_semi_trans_enabled, mode = g_semi_trans_mode, check = g_mask_check_bit, set = g_mask_set_bit ? 0x8000 : 0;
    const float span = (float)in->span, du = in->ub - in->ua, dv = in->vb - in->va, dq = in->qb - in->qa, duq = in->uqb - in->uqa, dvq = in->vqb - in->vqa;
    const float dr = in->rb - in->ra, dg = in->gb - in->ga, db = in->bb - in->ba;
    const int fr = g_mod_r, fg = g_mod_g, fb = g_mod_b;
    int wrote = 0;
    for (int from = sx; from < ex; from += RR_PIECE) {
        const int n = ex - from < RR_PIECE ? ex - from : RR_PIECE, base = from - in->xa;
        for (int i = 0; i < n; ++i) {
            const float k = (float)(base + i) / span;
            float fu = in->ua + du * k, fv = in->va + dv * k;
            if (perspective) {
                const float q = in->qa + dq * k, pu = (in->uqa + duq * k) / q, pv = (in->vqa + dvq * k) / q;
                fu = q > 1.0e-12f ? pu : fu;
                fv = q > 1.0e-12f ? pv : fv;
            }
            const int u = (((int)fu & 0xFF) & um) | uo, v = (((int)fv & 0xFF) & vm) | vo;
            at[i] = ((tpy + v) & (VRAM_HEIGHT - 1)) * VRAM_WIDTH + ((tpx + (depth == 0 ? u >> 2 : depth == 1 ? u >> 1 : u)) & (VRAM_WIDTH - 1));
            part[i] = depth == 0 ? (u & 3) * 4 : depth == 1 ? (u & 1) * 8 : 0;
        }
        if (shade == 2) for (int i = 0; i < n; ++i) {
            const float k = (float)(base + i) / span;
            int r = (int)(in->ra + dr * k), g = (int)(in->ga + dg * k), b = (int)(in->ba + db * k);
            r = r < 0 ? 0 : r; g = g < 0 ? 0 : g; b = b < 0 ? 0 : b;
            mr[i] = r > 255 ? 255 : r; mg[i] = g > 255 ? 255 : g; mb[i] = b > 255 ? 255 : b;
        }
        for (int i = 0; i < n; ++i) {
            unsigned texel = vram[at[i]];
            if (depth < 2) texel = clut[(clut_x + ((texel >> part[i]) & (depth == 0 ? 0xF : 0xFF))) & (VRAM_WIDTH - 1)];
            if (!texel) continue;
            uint16_t *const p = row + from + i;
            if (check && (*p & 0x8000)) continue;
            unsigned color = texel & 0x7FFF;
            if (shade) {
                unsigned r = ((texel & 0x1F) * (unsigned)(shade == 2 ? mr[i] : fr)) >> 7, g = (((texel >> 5) & 0x1F) * (unsigned)(shade == 2 ? mg[i] : fg)) >> 7,
                         b = (((texel >> 10) & 0x1F) * (unsigned)(shade == 2 ? mb[i] : fb)) >> 7;
                r = r > 31 ? 31 : r; g = g > 31 ? 31 : g; b = b > 31 ? 31 : b;
                color = r | g << 5 | b << 10;
            }
            if (semi && (texel & 0x8000)) color = blend_pixels(*p, (uint16_t)color, mode);
            *p = (uint16_t)(color | (texel & 0x8000) | set);
            wrote = 1;
        }
    }
    if (wrote && t->buf == g_vram) gpu_vram_dirty_mark_row((uint32_t)y);
}
#define RR_ROW(d, p, s) static __attribute__((noinline)) void rr_row_##d##p##s(const RTarget *t, int y, int sx, int ex, const RowIn *in, uint16_t cx, uint16_t cy, uint16_t tp) \
    { rr_textured_row_body(t, y, sx, ex, in, cx, cy, tp, d, p, s); }
#define RR_ROWS(d) RR_ROW(d,0,0) RR_ROW(d,0,1) RR_ROW(d,0,2) RR_ROW(d,1,0) RR_ROW(d,1,1) RR_ROW(d,1,2)
RR_ROWS(0) RR_ROWS(1) RR_ROWS(2)
typedef void (*RowDraw)(const RTarget *, int, int, int, const RowIn *, uint16_t, uint16_t, uint16_t);
#define RR_NAMES(d) {{rr_row_##d##00, rr_row_##d##01, rr_row_##d##02}, {rr_row_##d##10, rr_row_##d##11, rr_row_##d##12}}
static const RowDraw rr_rows[3][2][3] = {RR_NAMES(0), RR_NAMES(1), RR_NAMES(2)};
static inline RowDraw rr_row_for(uint16_t texpage, int perspective, int shade) {
    const int depth = (texpage >> 7) & 3;
    if (shade == 1 && g_mod_r == 128 && g_mod_g == 128 && g_mod_b == 128) shade = 0;      /* times 128, divided by 128 */
    return rr_rows[depth > 2 ? 2 : depth][perspective ? 1 : 0][shade];
}
/* A row of whole texels: a rectangle at the console's own size. */
static void rr_rect_row(const RTarget *t, int y, int sx, int ex, int x, int u, int v, uint16_t clut_x, uint16_t clut_y, uint16_t texpage) {
    const int um = ~(g_tw_mask_x * 8), uo = (g_tw_off_x & g_tw_mask_x) * 8;
    const int depth = (texpage >> 7) & 3, tpx = (texpage & 0xF) * 64, tpy = (int)PSX_GPU_TPAGE_Y_BITS(texpage) * 256;
    const uint16_t *const line = g_vram + ((tpy + ((v & ~(g_tw_mask_y * 8)) | ((g_tw_off_y & g_tw_mask_y) * 8))) & (VRAM_HEIGHT - 1)) * VRAM_WIDTH;
    const uint16_t *const clut = g_vram + (clut_y & (VRAM_HEIGHT - 1)) * VRAM_WIDTH;
    uint16_t *const row = t->buf + (size_t)y * t->w;
    const int semi = g_semi_trans_enabled, mode = g_semi_trans_mode, check = g_mask_check_bit, set = g_mask_set_bit ? 0x8000 : 0;
    const int fr = g_mod_r, fg = g_mod_g, fb = g_mod_b, shade = !g_raw_texture && !(fr == 128 && fg == 128 && fb == 128);
    int wrote = 0;
    for (int px = sx; px < ex; ++px) {
        const int c = (((u + px - x) & 0xFF) & um) | uo;
        unsigned texel;
        if (depth == 0) texel = clut[(clut_x + ((line[(tpx + (c >> 2)) & (VRAM_WIDTH - 1)] >> (c & 3) * 4) & 0xF)) & (VRAM_WIDTH - 1)];
        else if (depth == 1) texel = clut[(clut_x + ((line[(tpx + (c >> 1)) & (VRAM_WIDTH - 1)] >> (c & 1) * 8) & 0xFF)) & (VRAM_WIDTH - 1)];
        else texel = line[(tpx + c) & (VRAM_WIDTH - 1)];
        if (!texel) continue;
        uint16_t *const p = row + px;
        if (check && (*p & 0x8000)) continue;
        unsigned color = texel & 0x7FFF;
        if (shade) {
            unsigned r = ((texel & 0x1F) * (unsigned)fr) >> 7, g = (((texel >> 5) & 0x1F) * (unsigned)fg) >> 7, b = (((texel >> 10) & 0x1F) * (unsigned)fb) >> 7;
            r = r > 31 ? 31 : r; g = g > 31 ? 31 : g; b = b > 31 ? 31 : b;
            color = r | g << 5 | b << 10;
        }
        if (semi && (texel & 0x8000)) color = blend_pixels(*p, (uint16_t)color, mode);
        *p = (uint16_t)(color | (texel & 0x8000) | set);
        wrote = 1;
    }
    if (wrote && t->buf == g_vram) gpu_vram_dirty_mark_row((uint32_t)y);
}
/* A row of one colour, or of a colour per point worked out before. */
RR_ALWAYS void rr_plain_row(const RTarget *t, int y, int sx, int ex, const uint16_t *colors, uint16_t one) {
    uint16_t *const row = t->buf + (size_t)y * t->w;
    const int semi = g_semi_trans_enabled, mode = g_semi_trans_mode, check = g_mask_check_bit;
    const uint16_t set = g_mask_set_bit ? 0x8000 : 0;
    int wrote = 0;
    if (!semi && !check) {
        if (colors) for (int x = sx; x < ex; ++x) row[x] = colors[x - sx] | set;
        else for (int x = sx; x < ex; ++x) row[x] = one | set;
        wrote = 1;
    } else for (int x = sx; x < ex; ++x) {
        uint16_t c = colors ? colors[x - sx] : one;
        if (check && (row[x] & 0x8000)) continue;
        if (semi) c = blend_pixels(row[x], c, mode);
        row[x] = c | set;
        wrote = 1;
    }
    if (wrote && t->buf == g_vram) gpu_vram_dirty_mark_row((uint32_t)y);
}
static void rr_shaded_row(const RTarget *t, int y, int sx, int ex, int xa, int span, int ra, int rb, int ga, int gb, int ba, int bb) {
    uint16_t c[RR_PIECE];
    const float s = (float)span, dr = (float)(rb - ra), dg = (float)(gb - ga), db = (float)(bb - ba);
    for (int from = sx; from < ex; from += RR_PIECE) {
        const int n = ex - from < RR_PIECE ? ex - from : RR_PIECE, base = from - xa;
        for (int i = 0; i < n; ++i) {
            const float k = (float)(base + i) / s;
            int r = ra + (int)(dr * k), g = ga + (int)(dg * k), b = ba + (int)(db * k);
            r = r < 0 ? 0 : r; g = g < 0 ? 0 : g; b = b < 0 ? 0 : b;
            r = r > 255 ? 255 : r; g = g > 255 ? 255 : g; b = b > 255 ? 255 : b;
            c[i] = (uint16_t)((r >> 3) | ((g >> 3) << 5) | ((b >> 3) << 10));
        }
        rr_plain_row(t, y, from, from + n, c, 0);
    }
}
