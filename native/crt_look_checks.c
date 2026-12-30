/* The CRT and LCD looks (HOST_KIT D35), checked without a window: the overlays' values, the curve, the LCD grid and real
 * screens, the styles, the slow response, the F3 cycle, then whole looks drawn by SDL's software renderer onto a surface, both
 * the light way (no graphics card) and the full way (render targets: the way a graphics card draws them), in every style.
 * Prints one JSON line {"passed": n, "failed": m}. */
#define SDL_MAIN_HANDLED
#include <SDL.h>
#include <math.h>
#include <stdio.h>
#include <string.h>
#include "scanline_sdl.h"
#include "retro_menu.h"
#include "display_settings.h"

static int passed, failed;
#define CHECK(c) do { if (c) ++passed; else { ++failed; fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #c); } } while (0)

/* The scanlines (30 Nov 2026): no bands above 300 lines a frame; up to 300 every row as before the change (the rows' alphas
 * folded into one number, recorded with the code of 15b8019e). */
static void scanline_checks(void) {
    static const struct { int lines, height; unsigned sum, nonzero; } before[] = {
        {192, 1080, 1113808128u, 528}, {192, 2160, 2119108096u, 864}, {224, 1080, 3747907840u, 576},
        {224, 2160, 2794843648u, 928}, {240, 1080, 1687257088u, 480}, {240, 2160, 2536198912u, 720},
        {300, 1080, 2070582912u, 600}, {300, 2160, 877564160u, 960}};
    for (size_t i = 0; i < sizeof before / sizeof before[0]; ++i) {
        unsigned sum = 0, nonzero = 0;
        for (int y = 0; y < before[i].height; ++y) {
            const unsigned a = rr_scanline_alpha(y, before[i].height, before[i].lines);
            sum = sum * 31u + a; nonzero += a != 0;
        }
        CHECK(sum == before[i].sum && nonzero == before[i].nonzero);
    }
    const int fine[] = {301, 400, 448, 480, 512};
    for (size_t i = 0; i < sizeof fine / sizeof fine[0]; ++i)
        for (int height = 1080; height <= 2160; height += 1080) {
            int lit = 0;
            for (int y = 0; y < height; ++y) lit += rr_scanline_alpha(y, height, fine[i]) != 0;
            CHECK(lit == 0);
        }
    /* G8: the light scanlines are the same bands, RR_SCANLINES_LIGHT deep instead of RR_SCANLINES_STRONG: lit on the same rows,
     * never darker, and the strong ones are the function of before (85) */
    CHECK(RR_SCANLINES_STRONG == 85 && RR_SCANLINES_LIGHT > 0 && RR_SCANLINES_LIGHT < RR_SCANLINES_STRONG);
    for (size_t i = 0; i < sizeof before / sizeof before[0]; ++i) {
        int same_rows = 1, lighter = 1, strong_same = 1;
        for (int y = 0; y < before[i].height; ++y) {
            const unsigned strong = rr_scanline_alpha(y, before[i].height, before[i].lines);
            const unsigned light = rr_scanline_alpha_at(y, before[i].height, before[i].lines, RR_SCANLINES_LIGHT);
            same_rows &= (strong != 0) == (light != 0) || strong <= 1; lighter &= light <= strong;
            strong_same &= strong == rr_scanline_alpha_at(y, before[i].height, before[i].lines, RR_SCANLINES_STRONG);
        }
        CHECK(same_rows && lighter && strong_same);
    }
}

static void overlay_checks(void) {
    /* beams: dark gaps at 2x and more, none below 2x, none above 300 lines; light at the line's centre, dark between lines */
    CHECK(rr_crt_beam_alpha(0, 191, 192) == 0 && rr_crt_beam_alpha(0, 448, 448) == 0);
    CHECK(rr_crt_beam_alpha(2, 1080, 480) == 0);                      /* 480 lines: fine lines, no gaps */
    int lo = 255, hi = 0;
    for (int y = 0; y < 1080; ++y) { const int a = rr_crt_beam_alpha(y, 1080, 192); if (a < lo) lo = a; if (a > hi) hi = a; }
    CHECK(lo < 40 && hi > 120 && hi <= 204);
    const int centre = rr_crt_beam_alpha((int)(1080.0 / 192 * 10.5), 1080, 192), edge = rr_crt_beam_alpha((int)(1080.0 / 192 * 11) - 1, 1080, 192);
    CHECK(centre < edge);
    CHECK(rr_crt_beam_alpha(-1, 1080, 192) == 0 && rr_crt_beam_alpha(1080, 1080, 192) == 0 && rr_crt_beam_alpha(5, 1080, 0) == 0);
    /* mask: one stripe lit in three, opaque, periodic; the slot mask staggered */
    for (int x = 0; x < 9; ++x) {
        const uint32_t t = rr_crt_mask_texel(x, 0, 0);
        const int lit = ((t >> 16 & 255) == 255) + ((t >> 8 & 255) == 255) + ((t & 255) == 255);
        CHECK((t >> 24) == 255 && lit == 1 && t == rr_crt_mask_texel(x + 3, 7, 0));
    }
    CHECK(rr_crt_mask_texel(0, 0, 1) != rr_crt_mask_texel(0, 3, 1));
    /* frame: white in the middle, black past the rounded corner, a darker edge with the vignette */
    CHECK((rr_crt_frame_texel(320, 240, 640, 480, 0.06, 0.45) & 255) == 255);
    CHECK((rr_crt_frame_texel(0, 0, 640, 480, 0.06, 0.45) & 255) == 0);
    CHECK((rr_crt_frame_texel(0, 240, 640, 480, 0.06, 0.45) & 255) < 255);
    CHECK((rr_crt_frame_texel(0, 0, 640, 480, 0.0, 0.0) & 255) == 255);
    /* the curve: the solved screen point warps back onto the picture point; inside the screen; the centre stays */
    double worst = 0;
    for (int j = 0; j <= 10; ++j)
        for (int i = 0; i <= 10; ++i) {
            const double sx = i / 5.0 - 1, sy = j / 5.0 - 1;
            double px, py;
            rr_crt_warp_solve(sx, sy, 0.031, 0.041, &px, &py);
            const double wx = px * (1 + 0.031 * py * py), wy = py * (1 + 0.041 * px * px);
            worst = fmax(worst, fmax(fabs(wx - sx), fabs(wy - sy)));
            CHECK(fabs(px) <= fabs(sx) + 1e-12 && fabs(py) <= fabs(sy) + 1e-12);
        }
    CHECK(worst < 1e-6);
    /* LCD: at 6x each cell has its gap on the right and bottom, and the cells repeat */
    CHECK((rr_lcd_texel(5, 0, 960, 864, 160, 144) & 255) < 200 && (rr_lcd_texel(0, 5, 960, 864, 160, 144) >> 8 & 255) < 200);
    CHECK((rr_lcd_texel(1, 1, 960, 864, 160, 144) >> 16 & 255) == 255);
    CHECK(rr_lcd_texel(2, 2, 960, 864, 160, 144) == rr_lcd_texel(8, 14, 960, 864, 160, 144));
    SDL_Rect small = {0, 0, 319, 288}, big = {0, 0, 480, 432};
    CHECK(!rr_look_lcd_fits(&small, 160, 144) && rr_look_lcd_fits(&big, 160, 144));
}

/* The styles (27 Nov 2026): soft is the look as merged; sharp blends less across; arcade has deeper gaps, a stronger mask
 * (coarser on tall screens), more saturation and a slighter curve; light (3 Dec 2026) has the shallowest gaps
 * and the faintest mask. The LCD's real screens and their slow response. */
static void style_checks(void) {
    const RrCrtStyle *soft = rr_crt_style(RR_CRT_SOFT), *sharp = rr_crt_style(RR_CRT_SHARP), *arcade = rr_crt_style(RR_CRT_ARCADE);
    CHECK(soft->sigma == 0.24 && soft->depth == 0.80 && soft->boost == 115 && soft->glow == 56 && soft->mask_lo == 179);
    CHECK(soft->mask_flat == 0 && soft->mask_curved == 1 && soft->warp_x == 0.031 && soft->warp_y == 0.041 && !soft->sharp_rows);
    CHECK(soft->thin == 0.75f && soft->blur == -2.5f && soft->mask == 0.5f && soft->kind_flat == 1.0f && soft->kind_curved == 3.0f);
    CHECK(soft->saturation == 1.0f && soft->gain == 1.0f && !soft->coarse_mask && soft->corner == 0.06 && soft->vignette == 0.45);
    CHECK(sharp->gain == 1.0f && arcade->gain > 1.0f && arcade->boost > soft->boost);
    CHECK(rr_crt_style(-1) == soft && rr_crt_style(RR_CRT_STYLES) == soft && rr_crt_style(99) == soft);
    CHECK(sharp->blur < soft->blur && sharp->sharp_rows && sharp->mask_lo > soft->mask_lo && sharp->glow < soft->glow);
    CHECK(arcade->mask_lo < soft->mask_lo && arcade->mask < soft->mask && arcade->saturation > 1.0f && arcade->thin > soft->thin);
    CHECK(arcade->warp_x < soft->warp_x && arcade->warp_y < soft->warp_y && arcade->mask_flat == 1 && arcade->glow > soft->glow);
    /* light: the fourth number, shallower gaps and a fainter mask than any other, hardly any darkening at the edges */
    const RrCrtStyle *light = rr_crt_style(RR_CRT_LIGHT);
    CHECK(RR_CRT_SOFT == 0 && RR_CRT_SHARP == 1 && RR_CRT_ARCADE == 2 && RR_CRT_LIGHT == 3 && RR_CRT_HYLLIAN == 4 && RR_CRT_STYLES == 5 && light == &rr_crt_styles[3]);
    for (int style = RR_CRT_SOFT; style <= RR_CRT_ARCADE; ++style) {
        const RrCrtStyle *other = rr_crt_style(style);
        CHECK(light->depth < other->depth && light->thin < other->thin && light->thin > 0.5f && light->vignette < other->vignette);
        CHECK(light->mask_lo > other->mask_lo && light->mask > other->mask && other->vignette >= 0.25 && other->corner >= 0.0105);
        /* (the flat frame's own 0.25 and 0.0105 stay those of the three first styles: scanline_sdl.h rr_look_frame_texel) */
    }
    int light_hi = 0;
    for (int y = 0; y < 1080; ++y) light_hi = SDL_max(light_hi, rr_crt_beam_alpha_style(y, 1080, 224, light->sigma, light->depth));
    CHECK(light_hi > 25 && light_hi <= 77);
    /* the soft overlays are the merged ones */
    for (int y = 0; y < 1080; y += 7) CHECK(rr_crt_beam_alpha(y, 1080, 224) == rr_crt_beam_alpha_style(y, 1080, 224, soft->sigma, soft->depth));
    for (int x = 0; x < 12; ++x) CHECK(rr_crt_mask_texel(x, x / 2, 1) == rr_crt_mask_texel_style(x, x / 2, 1, 179, 1));
    /* the slot mask's shade: over three by three cells, 11/12 of the grille's light in each colour, within one level */
    for (int style = 0; style < RR_CRT_STYLES; ++style)
        for (int scale = 1; scale <= 3; ++scale)
            for (int shift = 0; shift <= 16; shift += 8) {
                const int side = 3 * scale, lo = rr_crt_style(style)->mask_lo;
                double slot = 0, grille = 0;
                for (int y = 0; y < side; ++y)
                    for (int x = 0; x < side; ++x) {
                        slot += rr_crt_mask_texel_style(x, y, 1, lo, scale) >> shift & 255;
                        grille += rr_crt_mask_texel_style(x, y, 0, lo, scale) >> shift & 255;
                    }
                CHECK(fabs(slot - grille * 11 / 12) <= side * side);
            }
    /* 23 December 2026: the lines stay even under the beams and the mask at any size, a whole multiple or not (the slot mask had a
     * dark row every three cells, which beat with the lines: up to 19 % between two lines in the arcade style). A line's light:
     * its rows' beam times the mask's mean across, the rows it shares with its neighbours counted by their part. */
    static const int heights[] = {896, 900, 1000, 1050, 1080, 1200, 1440, 1600, 2016, 2160}, counts[] = {192, 224, 240, 256};
    for (int style = 0; style < RR_CRT_STYLES; ++style)
        for (int kind = 0; kind < 2 * RR_CRT_MASKS; ++kind)      /* flat and curved, in each « CRT mask » */
            for (size_t i = 0; i < sizeof heights / sizeof heights[0]; ++i)
                for (size_t j = 0; j < sizeof counts / sizeof counts[0]; ++j) {
                    const RrCrtStyle *s = rr_crt_style(style);
                    const int h = heights[i], lines = counts[j], curved = kind & 1, scale = rr_crt_mask_cell(s, h, lines, kind / 2);
                    if (h < 7 * lines / 2) continue;          /* under 3.5 rows a line the beams themselves are uneven */
                    double low = 1e9, high = 0;
                    for (int line = 0; line < lines; ++line) {
                        const double top = (double)line * h / lines, end = (double)(line + 1) * h / lines;
                        double light = 0;
                        for (int y = (int)top; y < end && y < h; ++y) {
                            int mask = 0;
                            for (int x = 0; x < 3 * scale; ++x) mask += (int)(rr_crt_mask_texel_style(x, y, curved ? s->mask_curved : s->mask_flat, s->mask_lo, scale) >> 8 & 255);
                            light += (fmin(end, y + 1) - fmax(top, y)) * (255 - rr_crt_beam_alpha_style(y, h, lines, s->sigma, s->depth)) * mask;
                        }
                        low = fmin(low, light); high = fmax(high, light);
                    }
                    CHECK(high <= low * 1.04);
                }
    /* arcade: darker gaps than soft at 1080 rows for 224 lines */
    int soft_hi = 0, arcade_hi = 0;
    for (int y = 0; y < 1080; ++y) {
        soft_hi = SDL_max(soft_hi, rr_crt_beam_alpha_style(y, 1080, 224, soft->sigma, soft->depth));
        arcade_hi = SDL_max(arcade_hi, rr_crt_beam_alpha_style(y, 1080, 224, arcade->sigma, arcade->depth));
    }
    CHECK(arcade_hi > soft_hi);
    /* the mask's cells: one pixel below 1,000 rows and for soft; arcade's grow on a tall screen and repeat at their size */
    CHECK(rr_crt_mask_scale(soft, 2160) == 1 && rr_crt_mask_scale(arcade, 900) == 1 && rr_crt_mask_scale(arcade, 1080) == 2 &&
          rr_crt_mask_scale(arcade, 2160) == 3);
    /* « CRT mask »: the screen's pixels as they were, a stripe for half a pixel of the game, or for each; never finer than the style's */
    uint32_t gain[256];      /* « true colours »: no colour past its place, the hue kept, the boost whole where there is room */
    rr_lit_gains(gain, 115);
    CHECK(rr_lit_pixel(0xff000000u, gain) == 0xff000000u && rr_lit_pixel(0xffffffffu, gain) == 0xffffffffu && rr_lit_pixel(0x80ff8000u, gain) == 0x80ff8000u);
    CHECK((rr_lit_pixel(0xff282828u, gain) & 255) == 58 && (rr_lit_pixel(0xffc86400u, gain) >> 16 & 255) == 255 && (rr_lit_pixel(0xffc86400u, gain) >> 8 & 255) == 127);
    CHECK(rr_crt_mask_cell(soft, 1080, 192, RR_CRT_MASK_SCREEN) == 1 && rr_crt_mask_cell(arcade, 2160, 224, RR_CRT_MASK_SCREEN) == 3);
    CHECK(rr_crt_mask_cell(soft, 1080, 192, RR_CRT_MASK_GAME) == 2 && rr_crt_mask_cell(soft, 1080, 144, RR_CRT_MASK_GAME) == 3);
    CHECK(rr_crt_mask_cell(soft, 2160, 224, RR_CRT_MASK_GAME) == 3 && rr_crt_mask_cell(soft, 4320, 224, RR_CRT_MASK_GAME) == 6);
    CHECK(rr_crt_mask_cell(arcade, 1080, 480, RR_CRT_MASK_GAME) == 2 && rr_crt_mask_cell(soft, 200, 240, RR_CRT_MASK_GAME) == 1);
    CHECK(rr_crt_mask_cell(soft, 1080, 0, RR_CRT_MASK_GAME) == 1 && rr_crt_mask_cell(soft, 1080, 192, 9) == 1);
    CHECK(rr_crt_mask_texel_style(0, 0, 0, 140, 2) == rr_crt_mask_texel_style(1, 1, 0, 140, 2));
    CHECK(rr_crt_mask_texel_style(0, 0, 0, 140, 2) != rr_crt_mask_texel_style(2, 0, 0, 140, 2));
    CHECK(rr_crt_mask_texel_style(0, 0, 0, 140, 2) == rr_crt_mask_texel_style(6, 0, 0, 140, 2));
    CHECK((rr_crt_mask_texel_style(1, 0, 0, 140, 1) >> 16 & 255) == 140);
    /* the LCD's real screens at 6x (160 x 144 in 960 x 864): DMG lightens the gaps only; the colour panels darken them and
     * split each cell in three columns; STN softer than TFT */
    CHECK(rr_lcd_real_texel(1, 1, 960, 864, 160, 144, RR_PANEL_DMG) == 0);
    CHECK(rr_lcd_real_texel(5, 1, 960, 864, 160, 144, RR_PANEL_DMG) == (70u << 24 | 0xc8d0a8u));
    CHECK(rr_lcd_real_texel(1, 5, 960, 864, 160, 144, RR_PANEL_DMG) >> 24 == 70);
    for (int panel = RR_PANEL_TFT; panel <= RR_PANEL_STN; ++panel) {
        const uint32_t red = rr_lcd_real_texel(0, 1, 960, 864, 160, 144, panel), green = rr_lcd_real_texel(2, 1, 960, 864, 160, 144, panel);
        const uint32_t blue = rr_lcd_real_texel(4, 1, 960, 864, 160, 144, panel), gap = rr_lcd_real_texel(5, 5, 960, 864, 160, 144, panel);
        CHECK((red >> 16 & 255) == 255 && (red >> 8 & 255) < 255 && (green >> 8 & 255) == 255 && (green & 255) < 255);
        CHECK((blue & 255) == 255 && (blue >> 16 & 255) < 255 && (gap >> 16 & 255) < (red >> 8 & 255) && gap >> 24 == 255);
        CHECK(rr_lcd_real_texel(1, 1, 960, 864, 160, 144, panel) == rr_lcd_real_texel(7, 7, 960, 864, 160, 144, panel));
    }
    CHECK((rr_lcd_real_texel(2, 1, 960, 864, 160, 144, RR_PANEL_STN) & 255) > (rr_lcd_real_texel(2, 1, 960, 864, 160, 144, RR_PANEL_TFT) & 255));
    CHECK(rr_lcd_panel(99) == rr_lcd_panel(RR_PANEL_TFT) && rr_lcd_panel(-1) == rr_lcd_panel(RR_PANEL_TFT));
    CHECK(rr_lcd_panel(RR_PANEL_DMG)->ghost > rr_lcd_panel(RR_PANEL_TFT)->ghost && rr_lcd_panel(RR_PANEL_STN)->ghost > rr_lcd_panel(RR_PANEL_TFT)->ghost);
    /* the soft screens (Arthur, 7 December 2026): each panel's, lighter everywhere than its real screen, the same kind; DMG's gaps
     * fainter; the keys past them are the TFT's real screen */
    for (int panel = 0; panel < RR_PANELS; ++panel) {
        const RrLcdPanel *real = rr_lcd_panel(panel), *soft = rr_lcd_panel(panel + RR_PANELS);
        CHECK(rr_lcd_kind(panel + RR_PANELS) == panel && rr_lcd_kind(panel) == panel && soft->ghost < real->ghost);
        CHECK(soft->gap_level >= real->gap_level && soft->off_level >= real->off_level && soft->light <= real->light);
        for (int x = 0; x < 6; ++x)
            for (int y = 0; y < 6; ++y) {
                const uint32_t a = rr_lcd_real_texel(x, y, 960, 864, 160, 144, panel), b = rr_lcd_real_texel(x, y, 960, 864, 160, 144, panel + RR_PANELS);
                if (panel == RR_PANEL_DMG) CHECK((b >> 24) <= (a >> 24));
                else CHECK((b >> 16 & 255) >= (a >> 16 & 255) && (b >> 8 & 255) >= (a >> 8 & 255) && (b & 255) >= (a & 255));
            }
    }
    CHECK(rr_lcd_real_texel(5, 1, 960, 864, 160, 144, RR_PANELS + RR_PANEL_DMG) == (21u << 24 | 0xc8d0a8u));
    CHECK(rr_lcd_kind(2 * RR_PANELS) == RR_PANEL_TFT && rr_lcd_panel(2 * RR_PANELS) == rr_lcd_panel(RR_PANEL_TFT));
    /* the slow response: nothing kept is the new picture; half is the middle; opaque; a still picture is reached exactly */
    CHECK(rr_lcd_ghost_pixel(0x00102030u, 0xff908070u, 0) == 0xff102030u);
    CHECK(rr_lcd_ghost_pixel(0xff000000u, 0xffc8c8c8u, 128) == 0xff646464u);
    CHECK(rr_lcd_ghost_pixel(0xffc8c8c8u, 0xff000000u, 128) == 0xff646464u);
    uint32_t shown = 0xff000000u;
    int steps = 0;
    while (shown != 0xffffffffu && steps < 64) { shown = rr_lcd_ghost_pixel(0xffffffffu, shown, 128); ++steps; }
    CHECK(shown == 0xffffffffu && steps > 3 && steps < 16);
    shown = 0xffffffffu; steps = 0;
    while (shown != 0xff000000u && steps < 64) { shown = rr_lcd_ghost_pixel(0xff000000u, shown, 128); ++steps; }
    CHECK(shown == 0xff000000u && steps < 16);
}

/* G9 (Arthur, 6 December 2026): F3's looks, in his order (the styles, and the soft LCD before the strong one: 7 December) */
static void cycle_checks(void) {
    static const int order[][2] = {{0, -1}, {2, -1}, {1, -1}, {RR_FILTER_SCANLINES_LIGHT, -1}, {RR_FILTER_SCANLINES, -1},
        {RR_FILTER_CRT_FLAT, RR_CRT_LIGHT}, {RR_FILTER_CRT_CURVED, RR_CRT_LIGHT}, {RR_FILTER_CRT_FLAT, RR_CRT_SOFT},
        {RR_FILTER_CRT_CURVED, RR_CRT_SOFT}, {RR_FILTER_CRT_FLAT, RR_CRT_SHARP}, {RR_FILTER_CRT_CURVED, RR_CRT_SHARP},
        {RR_FILTER_CRT_FLAT, RR_CRT_HYLLIAN}, {RR_FILTER_CRT_CURVED, RR_CRT_HYLLIAN}, {RR_FILTER_CRT_FLAT, RR_CRT_ARCADE}, {RR_FILTER_CRT_CURVED, RR_CRT_ARCADE}, {RR_FILTER_LCD, RR_LCD_SOFT}, {RR_FILTER_LCD, RR_LCD_REAL}};
    CHECK(sizeof order / sizeof order[0] == RR_MENU_LOOKS);
    for (int look = 0; look < RR_MENU_LOOKS; ++look)
        CHECK(rr_menu_look_filter(look) == order[look][0] && rr_menu_look_style(look) == order[look][1]);
    /* « Curved screen » (Arthur, 30 December 2026): a walk meets the CRT looks in one form, the chosen one, and never the other */
    for (int walk = 0; walk < 4; ++walk) {
        const int lcd = walk & 1, curved = walk >> 1, form = curved ? RR_FILTER_CRT_CURVED : RR_FILTER_CRT_FLAT, other = curved ? RR_FILTER_CRT_FLAT : RR_FILTER_CRT_CURVED;
        int look = 0, filters = 0, crt = 0, length = 0;
        do {
            const int filter = rr_menu_look_filter(look), style = rr_menu_look_style(look);
            filters |= 1 << filter; if (style >= 0 && filter != RR_FILTER_LCD) crt |= 1 << style;
            CHECK(rr_menu_look_step(rr_menu_look_step(look, 1, lcd, curved), -1, lcd, curved) == look);
            CHECK(rr_menu_look_at(filter, filter != RR_FILTER_LCD && style >= 0 ? style : RR_CRT_ARCADE,
                                  filter == RR_FILTER_LCD ? style : RR_LCD_GRID) == look);     /* a look found again from what it set */
            look = rr_menu_look_step(look, 1, lcd, curved); ++length;
        } while (look != 0 && length < 40);
        CHECK(length == RR_MENU_LOOKS - RR_CRT_STYLES - (lcd ? 0 : 2));
        CHECK(filters == (((1 << RR_FILTERS) - 1) & ~(1 << other) & ~(lcd ? 0 : 1 << RR_FILTER_LCD)));   /* every filter but the other form */
        CHECK(crt == (1 << RR_CRT_STYLES) - 1);                    /* every style (Hyllian too since 16 December 2026) */
        /* a style it does not know: the last look of that form, so that the next is past the CRT looks */
        CHECK(rr_menu_look_at(form, RR_CRT_STYLES, 0) == rr_menu_look_at(form, RR_CRT_ARCADE, 0));
        CHECK(rr_menu_look_filter(rr_menu_look_step(rr_menu_look_at(form, RR_CRT_STYLES, 0), 1, lcd, curved)) == (lcd ? RR_FILTER_LCD : 0));
        CHECK(rr_menu_look_step(0, -1, lcd, curved) == (lcd ? RR_MENU_LOOKS - 1 : rr_menu_look_at(form, RR_CRT_ARCADE, 0)));
    }
    CHECK(rr_menu_look_at(99, 0, 0) == 0 && rr_menu_look_at(RR_FILTER_LCD, RR_CRT_SOFT, RR_LCD_REAL) == RR_MENU_LOOKS - 1);
    CHECK(rr_menu_look_at(RR_FILTER_LCD, RR_CRT_SOFT, RR_LCD_SOFT) == RR_MENU_LOOKS - 2);
    CHECK(rr_menu_look_at(RR_FILTER_LCD, RR_CRT_SOFT, RR_LCD_GRID) == RR_MENU_LOOKS - 1);     /* the grid: F3 goes on to sharp */
    CHECK(rr_menu_look_at(RR_FILTER_LCD, RR_CRT_SOFT, RR_LCD_SAMEBOY) == RR_MENU_LOOKS - 1);  /* the styles on the card too */
    CHECK(rr_menu_look_at(RR_FILTER_LCD, RR_CRT_SOFT, RR_LCD_GBC) == RR_MENU_LOOKS - 1);
    /* Hyllian, flat or curved, between sharp and arcade (Arthur, 16 December 2026), both ways, in its own form */
    for (int curved = 0; curved < 2; ++curved) {
        const int form = curved ? RR_FILTER_CRT_CURVED : RR_FILTER_CRT_FLAT, look = rr_menu_look_at(form, RR_CRT_HYLLIAN, RR_LCD_REAL);
        const int before = rr_menu_look_step(look, -1, 0, curved), after = rr_menu_look_step(look, 1, 0, curved);
        CHECK(rr_menu_look_style(look) == RR_CRT_HYLLIAN && rr_menu_look_filter(look) == form);
        CHECK(rr_menu_look_style(before) == RR_CRT_SHARP && rr_menu_look_filter(before) == form);
        CHECK(rr_menu_look_style(after) == RR_CRT_ARCADE && rr_menu_look_filter(after) == form);
    }
    CHECK(!rr_lcd_on_card(RR_LCD_REAL) && !rr_lcd_on_card(RR_LCD_GRID) && !rr_lcd_on_card(RR_LCD_SOFT) && !rr_lcd_on_card(RR_LCD_STYLES));
    CHECK(rr_lcd_on_card(RR_LCD_SAMEBOY) && rr_lcd_on_card(RR_LCD_GBC));
    CHECK(rr_menu_look_filter(-1) == 0 && rr_menu_look_filter(RR_MENU_LOOKS) == 0);
    /* Arthur, 7 and 16 December 2026: the « CRT style » row walks the styles as F3 meets them (light, soft, sharp, Hyllian, arcade), both ways */
    static const int styles[RR_CRT_STYLES] = {RR_CRT_LIGHT, RR_CRT_SOFT, RR_CRT_SHARP, RR_CRT_HYLLIAN, RR_CRT_ARCADE};
    int met[RR_CRT_STYLES], count = 0;
    for (int look = 0, length = 0; length < RR_MENU_LOOKS; look = rr_menu_look_step(look, 1, 1, 0), ++length) {
        const int style = rr_menu_look_style(look);
        if (style >= 0 && rr_menu_look_filter(look) != RR_FILTER_LCD && (count == 0 || met[count - 1] != style)) { CHECK(count < RR_CRT_STYLES); if (count < RR_CRT_STYLES) met[count++] = style; }
    }
    CHECK(count == RR_CRT_STYLES);                                        /* F3 meets every style */
    for (int i = 0; i < count; ++i) CHECK(met[i] == styles[i]);
    for (int i = 0; i < RR_CRT_STYLES; ++i) {                             /* the row the same way */
        CHECK(rr_menu_style_step(styles[i], 1, 0, RR_CRT_STYLES) == styles[(i + 1) % RR_CRT_STYLES]);
        CHECK(rr_menu_style_step(styles[i], -1, 0, RR_CRT_STYLES) == styles[(i + RR_CRT_STYLES - 1) % RR_CRT_STYLES]);
    }
    CHECK(rr_menu_style_step(-1, 1, 0, RR_CRT_STYLES) == RR_CRT_LIGHT && rr_menu_style_step(RR_CRT_STYLES, -1, 0, RR_CRT_STYLES) == RR_CRT_LIGHT);
    /* the « LCD style » row: the soft screen, the real one (F3's), then the grid, SameBoy and Authentic GBC (by their numbers), both ways */
    static const int lcd_styles[RR_LCD_STYLES] = {RR_LCD_SOFT, RR_LCD_REAL, RR_LCD_GRID, RR_LCD_SAMEBOY, RR_LCD_GBC};
    for (int i = 0; i < RR_LCD_STYLES; ++i) {
        CHECK(rr_menu_style_step(lcd_styles[i], 1, 1, RR_LCD_STYLES) == lcd_styles[(i + 1) % RR_LCD_STYLES]);
        CHECK(rr_menu_style_step(lcd_styles[i], -1, 1, RR_LCD_STYLES) == lcd_styles[(i + RR_LCD_STYLES - 1) % RR_LCD_STYLES]);
    }
    CHECK(rr_menu_style_step(99, 1, 1, RR_LCD_STYLES) == RR_LCD_SOFT);
}

/* A test picture: 256 x 192, bars, a white line every 8 rows, alpha 0 like some machines' pictures (the looks must not care). */
static SDL_Texture *picture(SDL_Renderer *ren) {
    static uint32_t px[256 * 192];
    for (int y = 0; y < 192; ++y)
        for (int x = 0; x < 256; ++x)
            px[y * 256 + x] = y % 8 == 0 ? 0x00ffffffu : (x / 32 % 2 ? 0x00ff4020u : 0x002040ffu);
    SDL_Texture *t = SDL_CreateTexture(ren, SDL_PIXELFORMAT_ARGB8888, SDL_TEXTUREACCESS_STREAMING, 256, 192);
    SDL_UpdateTexture(t, NULL, px, 256 * 4);
    SDL_SetTextureBlendMode(t, SDL_BLENDMODE_NONE);
    SDL_SetTextureScaleMode(t, SDL_ScaleModeNearest);
    return t;
}

static uint64_t draw(SDL_Surface *canvas, SDL_Renderer *ren, RrLook *look, SDL_Texture *t, int kind, bool software, int style,
                     long *lit, uint32_t *corner) {
    SDL_SetRenderDrawColor(ren, 0, 0, 0, 255); SDL_RenderClear(ren);
    const SDL_Rect source = {0, 0, 256, 192}, dst = {64, 0, 512, 384};
    const bool drawn = rr_look_draw(ren, look, t, &source, &dst, 192, kind, software, style);
    CHECK(drawn);
    SDL_RenderPresent(ren);
    uint64_t hash = 1469598103934665603ull;
    *lit = 0;
    long outside = 0;
    const uint32_t *p = (const uint32_t *)canvas->pixels;
    for (int y = 0; y < canvas->h; ++y)
        for (int x = 0; x < canvas->w; ++x) {
            const uint32_t v = p[y * (canvas->pitch / 4) + x] & 0xffffff;
            hash = (hash ^ v) * 1099511628211ull;
            if (v) ++*lit;
            if ((x < 64 || x >= 576) && v) ++outside;
        }
    CHECK(outside == 0);                                     /* nothing outside the picture's rectangle */
    *corner = p[0 * (canvas->pitch / 4) + 64] & 0xffffff;
    return hash;
}

static void draw_checks(void) {
    SDL_Surface *canvas = SDL_CreateRGBSurfaceWithFormat(0, 640, 384, 32, SDL_PIXELFORMAT_ARGB8888);
    SDL_Renderer *ren = canvas ? SDL_CreateSoftwareRenderer(canvas) : NULL;
    CHECK(ren != NULL);
    if (!ren) return;
    SDL_Texture *t = picture(ren);
    RrLook look = {0};
    long lit; uint32_t corner;
    for (int pass = 0; pass < 2; ++pass) {       /* light (no graphics card), then full (render targets) */
        const bool software = pass == 0;
        uint64_t flats[RR_CRT_STYLES], curveds[RR_CRT_STYLES];
        for (int style = 0; style < RR_CRT_STYLES; ++style) {
            const uint64_t flat = flats[style] = draw(canvas, ren, &look, t, RR_LOOK_CRT_FLAT, software, style, &lit, &corner);
            CHECK(lit > 640 * 384 / 2);
            CHECK(flat == draw(canvas, ren, &look, t, RR_LOOK_CRT_FLAT, software, style, &lit, &corner));   /* the same picture again */
            const uint64_t curved = curveds[style] = draw(canvas, ren, &look, t, RR_LOOK_CRT_CURVED, software, style, &lit, &corner);
            if (software) CHECK(lit > 640 * 384 / 2);  /* drawn flat, with the slot mask */
            else CHECK(corner == 0 && lit > 640 * 384 / 3);   /* the rounded, curved corner is black */
            /* the light way draws flat: only a different mask tells the two apart there */
            if (!software || rr_crt_style(style)->mask_flat != rr_crt_style(style)->mask_curved) CHECK(curved != flat);
        }
        /* each style its own picture, flat and curved; back to soft: the soft picture again (the overlays made anew) */
        for (int a = 0; a < RR_CRT_STYLES; ++a)
            for (int b = a + 1; b < RR_CRT_STYLES; ++b) CHECK(flats[a] != flats[b] && curveds[a] != curveds[b]);
        CHECK(flats[0] == draw(canvas, ren, &look, t, RR_LOOK_CRT_FLAT, software, RR_CRT_SOFT, &lit, &corner));
    }
    /* LCD: 2x does not fit (false: the caller draws the picture plain); 3x does */
    SDL_SetRenderDrawColor(ren, 0, 0, 0, 255); SDL_RenderClear(ren);
    const SDL_Rect source = {0, 0, 160, 144}, two = {0, 0, 320, 288}, three = {0, 0, 480, 384};
    CHECK(!rr_look_draw(ren, &look, t, &source, &two, 144, RR_LOOK_LCD, true, -1));
    CHECK(rr_look_draw(ren, &look, t, &source, &three, 144, RR_LOOK_LCD, true, -1) == false);     /* 384 < 3 x 144 */
    CHECK(!rr_look_draw(ren, &look, t, &source, &two, 144, RR_LOOK_LCD_REAL, true, RR_PANEL_DMG));
    const SDL_Rect fits = {0, 0, 480, 432};
    SDL_Surface *tall = SDL_CreateRGBSurfaceWithFormat(0, 480, 432, 32, SDL_PIXELFORMAT_ARGB8888);
    SDL_Renderer *lcd = SDL_CreateSoftwareRenderer(tall);
    SDL_Texture *t2 = picture(lcd);
    RrLook look2 = {0};
    CHECK(rr_look_draw(lcd, &look2, t2, &source, &fits, 144, RR_LOOK_LCD, true, -1));
    SDL_RenderPresent(lcd);
    const uint32_t *p = (const uint32_t *)tall->pixels;
    const uint32_t cell = p[1 * (tall->pitch / 4) + 1] & 0xffffff, gap = p[1 * (tall->pitch / 4) + 2] & 0xffffff;   /* 3 px cells: gap at x 2 */
    CHECK(cell != gap);
    /* the real screens, at 3x: DMG's gap lighter than its dot (a blue one), the colour panels' darker */
    uint32_t real[RR_PANELS];
    for (int panel = 0; panel < RR_PANELS; ++panel) {
        SDL_SetRenderDrawColor(lcd, 0, 0, 0, 255); SDL_RenderClear(lcd);
        CHECK(rr_look_draw(lcd, &look2, t2, &source, &fits, 144, RR_LOOK_LCD_REAL, true, panel));
        SDL_RenderPresent(lcd);
        const uint32_t dot = p[4 * (tall->pitch / 4) + 1] & 0xffffff, between = p[4 * (tall->pitch / 4) + 2] & 0xffffff;   /* row 1: blue */
        const int dot_luma = (int)((dot >> 16 & 255) + (dot >> 8 & 255) + (dot & 255));
        const int gap_luma = (int)((between >> 16 & 255) + (between >> 8 & 255) + (between & 255));
        if (panel == RR_PANEL_DMG) CHECK(gap_luma > dot_luma);
        else CHECK(gap_luma < dot_luma);
        real[panel] = between;
    }
    CHECK(real[RR_PANEL_TFT] != real[RR_PANEL_STN] && real[RR_PANEL_STN] != real[RR_PANEL_DMG]);
    /* a picture with no size draws nothing */
    const SDL_Rect none = {0, 0, 0, 0};
    CHECK(!rr_look_draw(ren, &look, t, &none, &fits, 144, RR_LOOK_CRT_FLAT, false, RR_CRT_SOFT));
    rr_look_destroy(&look); rr_look_destroy(&look2);
    CHECK(look.mask == NULL && look.picture == NULL);
    SDL_DestroyTexture(t); SDL_DestroyTexture(t2);
    SDL_DestroyRenderer(ren); SDL_DestroyRenderer(lcd);
    SDL_FreeSurface(canvas); SDL_FreeSurface(tall);
}

int main(void) {
    scanline_checks();
    overlay_checks();
    style_checks();
    cycle_checks();
    draw_checks();
    printf("{\"passed\": %d, \"failed\": %d}\n", passed, failed);
    return failed != 0;
}
