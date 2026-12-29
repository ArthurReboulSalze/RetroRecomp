/* check <thousands of primitives> <scale> <seed>: random primitives through the engine's gpu_sw_renderer.c. A digest of the video memory and of the rows
 * marked as written after every thousand, then one of the enlarged picture; on stderr, the seconds. tools/psxr_speed_selftest.py. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <time.h>
#include "gpu_sw_renderer.h"
#include "gpu_vram_dirty.h"
int psx_ws_prim_in_backdrop(void) { return 0; }
int g_ws_bd_stretch_on, g_ws_bd_stretch_pct;
static uint8_t marks[512];
void gpu_vram_dirty_mark_row_impl(uint32_t y) { marks[y & 511] = 1; }
static uint64_t s = 0x9E3779B97F4A7C15ull;
static uint32_t R(uint32_t n) { s ^= s << 13; s ^= s >> 7; s ^= s << 17; return (uint32_t)((s >> 20) % n); }
static uint16_t vram[1024 * 512];
static uint64_t digest(uint64_t h) { for (size_t i = 0; i < sizeof vram / 8; ++i) h = (h ^ ((uint64_t *)vram)[i]) * 0x100000001B3ull; for (int i = 0; i < 512; ++i) h = (h ^ marks[i]) * 0x100000001B3ull; memset(marks, 0, sizeof marks); return h; }
int main(int argc, char **argv) {
    const int total = argc > 1 ? atoi(argv[1]) : 1600, scale = argc > 2 ? atoi(argv[2]) : 1; uint64_t h = 1; double in = 0;
    if (argc > 3) s ^= strtoull(argv[3], 0, 0) * 0xBF58476D1CE4E5B9ull;
    for (size_t i = 0; i < 1024 * 512; ++i) vram[i] = (uint16_t)(R(5) ? R(65536) : 0);
    sw_renderer_init(vram); if (scale > 1) sw_renderer_set_scale(scale);
    for (int k = 0; k < total; ++k) {
        clock_t a = clock();
        for (int j = 0; j < 1000; ++j) {
            if (!R(4)) { int x = (int)R(1024), y = (int)R(512); sw_set_draw_area(x, y, x + (int)R((uint32_t)(1024 - x)), y + (int)R((uint32_t)(512 - y))); }
            if (!R(9)) sw_set_draw_area(0, 0, 1023, 511);
            sw_set_semi_transparency((int)R(2), (int)R(4)); sw_set_mask_bits(!R(4), !R(4)); sw_set_texture_window(R(3) ? 0 : R(1u << 20));
            sw_set_color_modulation(R(3) ? (int)R(256) : 128, R(3) ? (int)R(256) : 128, R(3) ? (int)R(256) : 128, !R(3)); sw_set_draw_offset(0, 0);
            const int big = !R(12), w = big ? 1023 : 90, d = big ? 511 : 70, x = (int)R(1100) - 40, y = (int)R(560) - 24;
            int px[3], py[3], u[3], v[3]; uint32_t c[3];
            for (int i = 0; i < 3; ++i) { px[i] = x + (int)R((uint32_t)w) - (big ? 300 : 0); py[i] = y + (int)R((uint32_t)d) - (big ? 150 : 0); u[i] = (int)R(256); v[i] = (int)R(256); c[i] = R(1u << 24); }
            const uint16_t cx = (uint16_t)(R(64) * 16), cy = (uint16_t)R(512), page = (uint16_t)R(512); const int persp = !R(3);
            float q[3] = {(float)(R(1000) + 1) / 700.0f, (float)(R(1000) + 1) / 700.0f, R(20) ? (float)(R(1000) + 1) / 700.0f : 0.0f};
            int32_t fx[3] = {(int32_t)((px[0] << 16) + (int)R(65536)), (int32_t)((px[1] << 16) + (int)R(65536)), (int32_t)((px[2] << 16) + (int)R(65536))}, fy[3] = {(int32_t)(py[0] * 65536), (int32_t)(py[1] * 65536), (int32_t)(py[2] * 65536)};
            if (persp) { sw_set_perspective_triangle(1, q[0], q[1], q[2]); if (R(2)) sw_set_precise_triangle(1, fx[0], fy[0], fx[1], fy[1], fx[2], fy[2]); }
            switch (R(8)) {
            case 0: sw_draw_flat_triangle(px[0], py[0], px[1], py[1], px[2], py[2], (uint16_t)(c[0] & 0x7FFF)); break;
            case 1: sw_draw_gouraud_triangle(px[0], py[0], c[0], px[1], py[1], c[1], px[2], py[2], c[2]); break;
            case 2: case 3: sw_draw_textured_triangle(px[0], py[0], u[0], v[0], px[1], py[1], u[1], v[1], px[2], py[2], u[2], v[2], cx, cy, page); break;
            case 4: case 5: sw_draw_shaded_textured_triangle(px[0], py[0], u[0], v[0], c[0], px[1], py[1], u[1], v[1], c[1], px[2], py[2], u[2], v[2], c[2], cx, cy, page, (int)R(2)); break;
            case 6: sw_draw_textured_rect(px[0], py[0], (int)R(big ? 512 : 64), (int)R(big ? 300 : 64), u[0], v[0], cx, cy, page); break;
            default: sw_draw_flat_rect(px[0], py[0], (int)R(big ? 1023 : 90), (int)R(big ? 511 : 60), (uint16_t)(c[0] & 0x7FFF)); break;
            }
        }
        in += (double)(clock() - a) / CLOCKS_PER_SEC; h = digest(h); printf("%d %016llx\n", k, (unsigned long long)h);
    }
    if (scale > 1) { static uint32_t out[640 * 4 * 512 * 4]; sw_render_display_hires(out, 640 * scale * 4, 100, 0, 640, 512); for (size_t i = 0; i < sizeof out / 4; ++i) h = (h ^ out[i]) * 0x100000001B3ull; printf("hires %016llx\n", (unsigned long long)h); }
    fprintf(stderr, "%.2f s\n", in); return 0;
}
int g_psx_vram_dirty_tracking = 1;
void gpu_vram_dirty_mark_all(void) {}
void gpu_vram_dirty_mark_rect(int x, int y, int w, int h) { (void)x; (void)y; (void)w; (void)h; }
int gpu_ws_local_split_source_width(void) { return 0; }
