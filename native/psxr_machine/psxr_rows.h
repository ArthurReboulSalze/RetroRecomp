/* PSXRecomp's CPU picture drawn a row at a time. Included by the engine's gpu_sw_renderer.c (retrorecomp/psxr_engine.py, FIXES), after its
 * `blend_pixels` and its targets. It follows that file's own loops operation for operation: it is under the engine's terms (PSXRecomp, Copyright (c) 2026
 * Matthew Stanley), not under MIT, and is here with its author's permission (licenses/psxrecomp.md).
 *
 * Every point gets the same float arithmetic as in the engine's loops (`put_opaque`, `put_textured`, `texel_fetch`), worked out for a piece of the
 * row first, which the compiler does several at a time. Then the points are read and written one after the other, in the same order, so that a
 * texture lying under the picture being drawn gives the same points. Bilinear filtering keeps the engine's loops.
 * A textured triangle is drawn whole, eight points at a time (rr_triangle, below); its rows here are for a texture under the picture.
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
/* ---- a textured triangle, eight points at a time ----
 * The edges are divided once a half and then added, every value of a row is worked out with the others, and a row is read, lit, blended and written by eights.
 * The last eight of a row are whole too: the points past its end are worked out and left as they were. Only a texture that lies under the picture being drawn
 * needs one point after the other: it takes the rows above. The arithmetic is the engine's, operation for operation. */
typedef float RrF8 __attribute__((vector_size(32)));
typedef int32_t RrI8 __attribute__((vector_size(32)));
typedef int16_t RrS8 __attribute__((vector_size(16)));
enum { RR_U, RR_V, RR_Q, RR_UQ, RR_VQ, RR_R, RR_G, RR_B };             /* the values of a vertex, in a RrF8 */
static const RrS8 rr_first[9] = {{0}, {-1}, {-1, -1}, {-1, -1, -1}, {-1, -1, -1, -1}, {-1, -1, -1, -1, -1}, {-1, -1, -1, -1, -1, -1}, {-1, -1, -1, -1, -1, -1, -1},
                                 {-1, -1, -1, -1, -1, -1, -1, -1}};
#define RR_S(n) ((RrS8){n, n, n, n, n, n, n, n})
#define RR_PICK(m, a, b) (((m) & (a)) | (~(m) & (b)))
RR_ALWAYS RrS8 rr_upto(RrS8 a, RrS8 most) { const RrS8 m = a < most; return RR_PICK(m, a, most); }
RR_ALWAYS RrS8 rr_from(RrS8 a, RrS8 least) { const RrS8 m = a > least; return RR_PICK(m, a, least); }
/* blend_pixels, eight at a time */
RR_ALWAYS RrS8 rr_blend8(RrS8 back, RrS8 front, int mode) {
    const RrS8 low = RR_S(31);
    const RrS8 br = back & low, bg = back >> 5 & low, bb = back >> 10 & low;
    RrS8 r = front & low, g = front >> 5 & low, b = front >> 10 & low;
    if (mode == 0) { r = (br + r) >> 1; g = (bg + g) >> 1; b = (bb + b) >> 1; }
    else if (mode == 1) { r = rr_upto(br + r, low); g = rr_upto(bg + g, low); b = rr_upto(bb + b, low); }
    else if (mode == 2) { r = rr_from(br - r, RR_S(0)); g = rr_from(bg - g, RR_S(0)); b = rr_from(bb - b, RR_S(0)); }
    else { r = rr_upto(br + (r >> 2), low); g = rr_upto(bg + (g >> 2), low); b = rr_upto(bb + (b >> 2), low); }
    return r | g << 5 | b << 10;
}
RR_ALWAYS RrI8 rr_light(RrI8 c) { const RrI8 over = c > 0, most = c < 255; c &= over; return RR_PICK(most, c, ~most & 255); }

typedef struct { int x0, y0, x1, y1, x2, y2; RrF8 v[3]; uint16_t clut_x, clut_y, texpage; } RowTriangle;       /* the vertices from the highest down */
RR_ALWAYS void rr_triangle_body(const RTarget *t, const RowTriangle *in, const int depth, const int perspective, const int shade) {
    const int um = ~(g_tw_mask_x * 8), uo = (g_tw_off_x & g_tw_mask_x) * 8, vm = ~(g_tw_mask_y * 8), vo = (g_tw_off_y & g_tw_mask_y) * 8;
    const int tpx = (in->texpage & 0xF) * 64, tpy = (int)PSX_GPU_TPAGE_Y_BITS(in->texpage) * 256, clut_x = in->clut_x;
    const uint16_t *const vram = g_vram, *const clut = g_vram + (in->clut_y & (VRAM_HEIGHT - 1)) * VRAM_WIDTH;
    const int semi = g_semi_trans_enabled, mode = g_semi_trans_mode, check = g_mask_check_bit, kept = semi | check;
    const RrS8 set = RR_S((int16_t)(g_mask_set_bit ? 0x8000 : 0)), low = RR_S(31), top = RR_S((int16_t)0x8000);
    const RrF8 across = in->v[2] - in->v[0], eighths = {0, 1, 2, 3, 4, 5, 6, 7};
    const float height = (float)(in->y2 - in->y0);
    const int first = max_i(max_i(in->y0, t->cy1), 0), last = min_i(min_i(in->y2 - 1, t->cy2), t->h - 1);
    const int64_t long_step = psx_edge_step(in->x2 - in->x0, in->y2 - in->y0);
    uint64_t long_x = (uint64_t)psx_edge_fp(in->x0) + (uint64_t)long_step * (uint64_t)(int64_t)(first - in->y0), short_x = 0;
    int64_t short_step = 0;
    int half = -1, sy = 0;
    float part = 1.0f;
    RrF8 from_v = in->v[0], down = across;
    for (int y = first; y <= last; ++y, long_x += (uint64_t)long_step, short_x += (uint64_t)short_step) {
        if (half != (y >= in->y1)) {
            half = y >= in->y1;
            const int xs = half ? in->x1 : in->x0, xe = half ? in->x2 : in->x1, ye = half ? in->y2 : in->y1;
            sy = half ? in->y1 : in->y0;
            part = (float)(ye - sy);
            short_step = psx_edge_step(xe - xs, ye - sy);
            short_x = (uint64_t)psx_edge_fp(xs) + (uint64_t)short_step * (uint64_t)(int64_t)(y - sy);
            from_v = in->v[half]; down = in->v[half + 1] - in->v[half];
        }
        const float alpha = (float)(y - in->y0) / height, beta = (float)(y - sy) / part;
        int xa = psx_edge_unfp((int64_t)long_x), xb = psx_edge_unfp((int64_t)short_x);
        RrF8 a = in->v[0] + across * alpha, b = from_v + down * beta;
        if (xa > xb) { const int x = xa; xa = xb; xb = x; const RrF8 v = a; a = b; b = v; }
        const int sx = max_i(max_i(xa, t->cx1), 0), ex = min_i(min_i(xb, t->cx2 + 1), t->w);
        if (sx >= ex) continue;
        const RrF8 d = b - a;
        const float span = (float)(xb - xa);
        uint16_t *const row = t->buf + (size_t)y * t->w;
        RrS8 any = {0};
        for (int x = sx; x < ex; x += 8) {
            const RrF8 k = ((float)(x - xa) + eighths) / span;
            RrF8 fu = a[RR_U] + d[RR_U] * k, fv = a[RR_V] + d[RR_V] * k;
            if (perspective) {
                const RrF8 q = a[RR_Q] + d[RR_Q] * k, pu = (a[RR_UQ] + d[RR_UQ] * k) / q, pv = (a[RR_VQ] + d[RR_VQ] * k) / q;
                const RrI8 m = q > 1.0e-12f;
                fu = (RrF8)RR_PICK(m, (RrI8)pu, (RrI8)fu); fv = (RrF8)RR_PICK(m, (RrI8)pv, (RrI8)fv);
            }
            const RrI8 u = ((__builtin_convertvector(fu, RrI8) & 0xFF) & um) | uo, v = ((__builtin_convertvector(fv, RrI8) & 0xFF) & vm) | vo;
            const RrI8 at = ((tpy + v) & (VRAM_HEIGHT - 1)) * VRAM_WIDTH + ((tpx + (depth == 0 ? u >> 2 : depth == 1 ? u >> 1 : u)) & (VRAM_WIDTH - 1));
#define RR_TEXEL(i) (int16_t)(depth == 0 ? clut[(clut_x + (vram[at[i]] >> (u[i] & 3) * 4 & 0xF)) & (VRAM_WIDTH - 1)] : \
                              depth == 1 ? clut[(clut_x + (vram[at[i]] >> (u[i] & 1) * 8 & 0xFF)) & (VRAM_WIDTH - 1)] : vram[at[i]])
            RrS8 texel = {RR_TEXEL(0), RR_TEXEL(1), RR_TEXEL(2), RR_TEXEL(3), RR_TEXEL(4), RR_TEXEL(5), RR_TEXEL(6), RR_TEXEL(7)};
#undef RR_TEXEL
            const int n = ex - x < 8 ? ex - x : 8, whole = x + 8 <= t->w;
            texel &= rr_first[n];
            RrS8 drawn = texel != 0, color = texel & 0x7FFF, there = {0};
            if (whole) memcpy(&there, row + x, sizeof there); else memcpy(&there, row + x, (size_t)n * 2);
            if (shade) {
                RrS8 mr = RR_S(g_mod_r), mg = RR_S(g_mod_g), mb = RR_S(g_mod_b);
                if (shade == 2) {
#define RR_LIGHT(c) __builtin_convertvector(rr_light(__builtin_convertvector(a[c] + d[c] * k, RrI8)), RrS8)
                    mr = RR_LIGHT(RR_R); mg = RR_LIGHT(RR_G); mb = RR_LIGHT(RR_B);
#undef RR_LIGHT
                }
                color = rr_upto((texel & low) * mr >> 7, low) | rr_upto((texel >> 5 & low) * mg >> 7, low) << 5 | rr_upto((texel >> 10 & low) * mb >> 7, low) << 10;
            }
            if (kept) {
                if (check) drawn &= there >= 0;
                if (semi) { const RrS8 m = texel < 0; color = RR_PICK(m, rr_blend8(there, color, mode), color); }
            }
            color |= (texel & top) | set;
            const RrS8 out = RR_PICK(drawn, color, there);
            any |= drawn;
            if (whole) memcpy(row + x, &out, sizeof out); else memcpy(row + x, &out, (size_t)n * 2);
        }
        if (GPU_VRAM_DIRTY_TRACKING_ON() && t->buf == g_vram) {
            uint64_t two[2]; memcpy(two, &any, sizeof two);
            if (two[0] | two[1]) gpu_vram_dirty_mark_row((uint32_t)y);
        }
    }
}
#define RR_TRI(d, p, s) static __attribute__((noinline)) void rr_triangle_##d##p##s(const RTarget *t, const RowTriangle *in) { rr_triangle_body(t, in, d, p, s); }
#define RR_TRIS(d) RR_TRI(d,0,0) RR_TRI(d,0,1) RR_TRI(d,0,2) RR_TRI(d,1,0) RR_TRI(d,1,1) RR_TRI(d,1,2)
RR_TRIS(0) RR_TRIS(1) RR_TRIS(2)
typedef void (*TriangleDraw)(const RTarget *, const RowTriangle *);
#define RR_TRI_NAMES(d) {{rr_triangle_##d##00, rr_triangle_##d##01, rr_triangle_##d##02}, {rr_triangle_##d##10, rr_triangle_##d##11, rr_triangle_##d##12}}
static const TriangleDraw rr_triangles[3][2][3] = {RR_TRI_NAMES(0), RR_TRI_NAMES(1), RR_TRI_NAMES(2)};
/* Whether the texture, or its colours, may lie under the points this triangle writes. */
static int rr_under(const RTarget *t, const RowTriangle *in, int depth) {
    if (t->buf != g_vram) return 0;
    const int x0 = max_i(min_i(min_i(in->x0, in->x1), in->x2), t->cx1), x1 = min_i(max_i(max_i(in->x0, in->x1), in->x2), t->cx2), y0 = max_i(in->y0, t->cy1), y1 = min_i(in->y2, t->cy2);
    const int tx = (in->texpage & 0xF) * 64, ty = ((int)PSX_GPU_TPAGE_Y_BITS(in->texpage) * 256) & (VRAM_HEIGHT - 1), w = depth == 0 ? 64 : depth == 1 ? 128 : 256;
    const int cy = in->clut_y & (VRAM_HEIGHT - 1);
    if (y0 <= ty + 255 && y1 >= ty && ((x0 < tx + w && x1 >= tx) || (tx + w > VRAM_WIDTH && x0 < tx + w - VRAM_WIDTH))) return 1;
    return depth < 2 && y0 <= cy && y1 >= cy;
}
/* true: the triangle is drawn. */
static int rr_triangle(const RTarget *t, const RowTriangle *in, int perspective, int shade) {
    const int page = (in->texpage >> 7) & 3, depth = page > 2 ? 2 : page;
    if (g_texture_filter || rr_under(t, in, depth)) return 0;
    if (shade == 1 && g_mod_r == 128 && g_mod_g == 128 && g_mod_b == 128) shade = 0;      /* times 128, divided by 128 */
    rr_triangles[depth][perspective ? 1 : 0][shade](t, in);
    return 1;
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
