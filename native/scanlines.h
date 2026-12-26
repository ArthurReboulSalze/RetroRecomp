/* Presentation-only CRT gaps, one per guest raster row, and the CRT and LCD looks. Original code. */
#ifndef RETRO_SCANLINES_H
#define RETRO_SCANLINES_H
#include <stdbool.h>
#include <stdint.h>
#include <math.h>

/* No dark gaps between lines above 300 lines a frame (interlaced TV modes, 31 kHz monitors, the ST's mono screen: their lines
 * were too fine to show gaps): the scanlines (30 Nov 2026, the owner's decision) and the CRT looks' beams alike. */
#define RR_CRT_FINE_LINES 300

/* Coverage below the last third of each source row, integrated over one
 * output pixel. Fractional zooms keep partial alpha instead of rounding
 * whole bands to different thicknesses. At less than 2x, gaps cannot be
 * resolved; leave the image intact rather than darkening guest rows; above
 * 300 lines a frame the lines are too fine for gaps (RR_CRT_FINE_LINES). */
static uint64_t rr_scanline_coverage(uint64_t position, uint64_t height) {
    uint64_t remainder = position % (3 * height);
    return position / (3 * height) * height +
        (remainder > 2 * height ? remainder - 2 * height : 0);
}
/* The darkest a gap gets, of 255: the strong scanlines (filter 3) and the light ones (filter 7, G8: Arthur asked for half the
 * strength on 6 December 2026, then chose the lighter of two from pictures, a third: docs/HOST_KIT.md D35). */
#define RR_SCANLINES_STRONG 85
#define RR_SCANLINES_LIGHT 28
static uint8_t rr_scanline_alpha_at(int y, int height, int source_rows, int top) {
    if (source_rows <= 0 || source_rows > RR_CRT_FINE_LINES || height <= 0 || y < 0 || y >= height ||
        (uint64_t)height < 2 * (uint64_t)source_rows) return 0;
    uint64_t step = 3 * (uint64_t)source_rows;
    uint64_t begin = rr_scanline_coverage((uint64_t)y * step, (uint64_t)height);
    uint64_t end = rr_scanline_coverage((uint64_t)(y + 1) * step, (uint64_t)height);
    return (uint8_t)(((uint64_t)top * (end - begin) + step / 2) / step);
}
static uint8_t rr_scanline_alpha(int y, int height, int source_rows) {
    return rr_scanline_alpha_at(y, height, source_rows, RR_SCANLINES_STRONG);
}

/* ---- The CRT and LCD looks (HOST_KIT D35): presentation only, original code ----
 * What each look's overlays hold, one value per output pixel, computed once per size and kept in a texture
 * (scanline_sdl.h draws them). Nothing here reads or changes the machine's picture, state or timing. */

/* The CRT styles (D35, after the players' first shots, 27 Nov 2026): one set of numbers per style, for both stages. Stored
 * ids never change ([<Console>.Video] crt_style): 0 soft, 1 sharp, 2 arcade, 3 light; an unknown value is the machine's default.
 *   Soft: the look as merged (stage 2 is crt-lottes-fast's defaults).
 *   Sharp: a narrow horizontal blend (stage 1: whole-pixel steps, then linear: "sharp bilinear"), a lighter mask and glow.
 *   Arcade: a cabinet monitor: thinner beams with deeper gaps, a strong slot mask (coarser on tall screens), more saturation
 *   and glow, brighter, and a slighter curve.
 *   Light (3 December 2026, a player asked for something subtler): shallow gaps, a faint mask, the light they take given back
 *   (gain, boost), almost no darkening toward the edges; the soft style's curve.
 *   Hyllian (16 December 2026): drawn by the graphics card with its own shader (rrhk_crt_hyllian.inc: Hyllian's
 *   crt-hyllian-fast with CRTS' mask); the numbers below are its stage-1 stand-in (strong scanlines, a half-dark mask,
 *   sharp rows across), and its CRTS fields are read only by a build without that shader. */
#define RR_CRT_STYLES 5
enum { RR_CRT_SOFT, RR_CRT_SHARP, RR_CRT_ARCADE, RR_CRT_LIGHT, RR_CRT_HYLLIAN };
typedef struct RrCrtStyle {
    double sigma, depth;              /* stage 1: the beam's Gaussian (of a line) and how dark its gaps go */
    int boost, glow;                  /* stage 1: the added copies' colour mod (of 255): brightness, glow */
    int mask_lo, mask_flat, mask_curved;   /* stage 1: the unlit stripes' level (of 255); the mask flat and curved: 0 grille, 1 slot */
    bool sharp_rows;                  /* stage 1: whole-pixel steps across before the linear stretch */
    double corner, vignette;          /* the curved frame: corner radius (of the shorter side), edge darkening; the flat one never has more */
    double warp_x, warp_y;            /* the curve, both stages */
    float thin, blur, mask, kind_flat, kind_curved, saturation;   /* stage 2 (CRTS): thin with gaps, blur, mask level, masks, ratio exponent */
    float gain;                       /* stage 2: the light after the mask, before the tone map (what a brighter tube gives back) */
    bool coarse_mask;                 /* the mask's cells grow with the screen (one step per 1,000 rows) */
} RrCrtStyle;
static const RrCrtStyle rr_crt_styles[RR_CRT_STYLES] = {
    {0.24, 0.80, 115, 56, 179, 0, 1, false, 0.06, 0.45, 0.031, 0.041, 0.75f, -2.5f, 0.50f, 1.0f, 3.0f, 1.00f, 1.00f, false},
    {0.24, 0.80, 115, 24, 204, 0, 1, true,  0.06, 0.45, 0.031, 0.041, 0.75f, -6.0f, 0.65f, 1.0f, 3.0f, 1.00f, 1.00f, false},
    {0.20, 0.85, 230, 96, 150, 1, 1, false, 0.04, 0.35, 0.018, 0.024, 0.90f, -3.0f, 0.40f, 3.0f, 3.0f, 1.15f, 1.30f, true},
    {0.30, 0.30, 40,  16, 236, 0, 1, false, 0.04, 0.12, 0.031, 0.041, 0.58f, -3.5f, 0.88f, 1.0f, 3.0f, 1.00f, 1.08f, false},
    {0.24, 0.72, 140, 24, 150, 0, 0, true,  0.06, 0.45, 0.031, 0.041, 0.75f, -6.0f, 0.50f, 1.0f, 3.0f, 1.00f, 1.00f, false},
};
static const RrCrtStyle *rr_crt_style(int style) { return &rr_crt_styles[style >= 0 && style < RR_CRT_STYLES ? style : RR_CRT_SOFT]; }
/* The mask's cell size in output pixels: 1, or with coarse_mask one more per 1,000 rows of the picture's rectangle. */
static int rr_crt_mask_scale(const RrCrtStyle *style, int height) {
    return style->coarse_mask && height >= 1000 ? 1 + height / 1000 : 1;
}
/* What the player's « CRT mask » makes of it (26 December 2026, Arthur on a phone of 400 dots an inch, whose own pixels are too small
 * to be seen): the screen's pixels, as above, or the game's, its red, green and blue stripes together as wide as a line of the machine
 * is high. Whole output pixels, so that no stripe is wider than another, and never finer than the style's own. */
enum { RR_CRT_MASK_SCREEN, RR_CRT_MASK_GAME, RR_CRT_MASKS };
static int rr_crt_mask_cell(const RrCrtStyle *style, int height, int lines, int mask) {
    const int own = rr_crt_mask_scale(style, height);
    if (mask != RR_CRT_MASK_GAME || lines <= 0) return own;
    const int parts = 3 * lines, cell = (height + parts / 2) / parts;
    return cell > own ? cell < 64 ? cell : 64 : own;
}

/* A look's boost (an added copy's colour mod, of 255) as one gain for the three colours of a pixel, as far as its strongest one allows
 * (gain[]: by that strongest one, in 256ths): the colour keeps its hue, where a clipped addition turns an orange yellow. */
static void rr_lit_gains(uint32_t gain[256], int boost) {
    for (uint32_t top = 0; top < 256; ++top) {
        const uint32_t all = 256u * (255u + (uint32_t)boost) / 255u, most = 255u * 256u / (top ? top : 1u);
        gain[top] = all < most ? all : most;
    }
}
static uint32_t rr_lit_pixel(uint32_t p, const uint32_t gain[256]) {
    const uint32_t r = p >> 16 & 255, g = p >> 8 & 255, b = p & 255, top = r > g ? r > b ? r : b : g > b ? g : b, by = gain[top];
    return (p & 0xff000000u) | ((r * by + 128) >> 8) << 16 | ((g * by + 128) >> 8) << 8 | ((b * by + 128) >> 8);
}

/* One bright beam per console line, a Gaussian across the line (sigma: 0.24 of a line in the soft style), averaged over the
 * output row: the alpha of a black overlay. No dark gaps below two output rows a line (they cannot be resolved) or above 300
 * lines a frame (RR_CRT_FINE_LINES, above). */
static uint8_t rr_crt_beam_alpha_style(int y, int height, int lines, double sigma, double depth) {
    if (lines <= 0 || lines > RR_CRT_FINE_LINES || height < 2 * lines || y < 0 || y >= height) return 0;
    double lit = 0.0;
    for (int s = 0; s < 4; ++s) {
        const double pos = ((y + (s + 0.5) / 4.0) * lines) / height;
        const double d = pos - floor(pos) - 0.5;
        lit += exp(-(d * d) / (2.0 * sigma * sigma));
    }
    const long a = lround(255.0 * depth * (1.0 - lit / 4.0));
    return (uint8_t)(a < 0 ? 0 : a > 255 ? 255 : a);
}
static uint8_t rr_crt_beam_alpha(int y, int height, int lines) { return rr_crt_beam_alpha_style(y, height, lines, 0.24, 0.80); }

/* The phosphor mask, screen space, multiplied over the picture (0xffRRGGBB, 0xff = keep). Kind 0: aperture grille,
 * vertical R G B stripes one cell wide; kind 1: slot mask, the stripes staggered every three rows, a little darker for the gaps
 * between the slots. lo: the unlit stripes' level (179: 70 %, the soft style); scale: the cell's size in output pixels.
 * The slot's gaps are a shade over every row, never a dark row of their own (23 December 2026, Arthur on the Neo Geo): a dark row
 * every three cells is laid on the screen, the console's lines on the picture, and wherever the two periods differ (the arcade
 * style at 2160 rows: 9 pixels against 224 lines of 9.64) whole groups of lines came out darker. CRTS' shadow mask, which the
 * graphics card draws, has no such row. The light is the same on average: a quarter off one row in three. */
static uint32_t rr_crt_mask_texel_style(int x, int y, int kind, int lo, int scale) {
    if (scale > 1) { x /= scale; y /= scale; }
    int phase = x % 3;
    if (kind == 1 && (y / 3) % 2) phase = (x + 1) % 3;
    int r = phase == 0 ? 255 : lo, g = phase == 1 ? 255 : lo, b = phase == 2 ? 255 : lo;
    if (kind == 1) { r = (r * 11 + 6) / 12; g = (g * 11 + 6) / 12; b = (b * 11 + 6) / 12; }
    return 0xff000000u | (uint32_t)r << 16 | (uint32_t)g << 8 | (uint32_t)b;
}
static uint32_t rr_crt_mask_texel(int x, int y, int kind) { return rr_crt_mask_texel_style(x, y, kind, 179, 1); }

/* Vignette and rounded corners in the picture's own space (they curve with it), multiplied: grey 0xffKKKKKK.
 * corner: radius as a share of the shorter side; vignette: how much the edges darken. */
static uint32_t rr_crt_frame_texel(int x, int y, int w, int h, double corner, double vignette) {
    const double u = (x + 0.5) / w * 2 - 1, v = (y + 0.5) / h * 2 - 1;
    double k = 1.0 - vignette * (u * u * 0.6 + v * v * 0.8) * 0.5;
    const double radius = corner * (w < h ? w : h);
    if (radius > 0) {
        const double cx = fmax(radius - (x + 0.5), (x + 0.5) - (w - radius));
        const double cy = fmax(radius - (y + 0.5), (y + 0.5) - (h - radius));
        if (cx > 0 && cy > 0) {
            const double a = 0.5 - (sqrt(cx * cx + cy * cy) - radius) / 1.5;   /* anti-aliased over 1.5 pixels */
            k *= a < 0 ? 0 : a > 1 ? 1 : a;
        }
    }
    const long c = lround(255.0 * (k < 0 ? 0 : k > 1 ? 1 : k));
    return 0xff000000u | (uint32_t)c * 0x010101u;
}

/* The curve: crt-lottes' warp sends a screen point p (-1..1) to the picture point p * (1 + warp * p.yx^2). The kit places each
 * vertex of its grid where the warp sends it, so this solves the warp backwards for the picture point (sx, sy). */
static void rr_crt_warp_solve(double sx, double sy, double warp_x, double warp_y, double *px, double *py) {
    double x = sx, y = sy;
    for (int i = 0; i < 8; ++i) { x = sx / (1 + warp_x * y * y); y = sy / (1 + warp_y * x * x); }
    *px = x; *py = y;
}

/* The LCD grid over a picture of src_w x src_h shown at dst_w x dst_h: each cell keeps a dim gap on its right and bottom
 * (a sixth of the cell, at least one pixel) and three faint colour columns. Multiplied: 0xffRRGGBB. */
static uint32_t rr_lcd_texel(int x, int y, int dst_w, int dst_h, int src_w, int src_h) {
    const double cell_w = (double)dst_w / src_w, cell_h = (double)dst_h / src_h;
    const double fx = fmod(x + 0.5, cell_w), fy = fmod(y + 0.5, cell_h);
    const double gap_w = fmax(1.0, cell_w / 6.0), gap_h = fmax(1.0, cell_h / 6.0);
    const bool gap = fx >= cell_w - gap_w || fy >= cell_h - gap_h;
    const int third = (int)(fx * 3.0 / (cell_w - gap_w > 1.0 ? cell_w - gap_w : 1.0));
    const double v = gap ? 0.62 : 1.0;
    const int r = (int)lround(255.0 * v * (third == 0 ? 1.0 : 0.90));
    const int g = (int)lround(255.0 * v * (third == 1 ? 1.0 : 0.90));
    const int b = (int)lround(255.0 * v * (third >= 2 ? 1.0 : 0.90));
    return 0xff000000u | (uint32_t)r << 16 | (uint32_t)g << 8 | (uint32_t)b;
}
/* ---- The handhelds' "Real screen" LCD style (D35, 27 Nov 2026): the screen each handheld had, drawn from its picture ----
 * lcd_style ([<Console>.Video]): 0 real screen, 1 the grid above, 2 soft screen (Arthur, 7 December 2026: about 30 % of the real
 * screen, the colours kept), 3 SameBoy and 4 Authentic GBC (on the graphics card, below); an unknown value is the real screen.
 * The panel is the machine's (RrhkMachine.lcd_panel), never stored:
 *   TFT (Game Boy Color, Game Boy Advance): a dark matrix between the cells, R G B columns in each, a little ghosting;
 *   STN (Game Gear): the same, softer, with the passive screen's slower response;
 *   DMG (Game Boy): a monochrome dot matrix whose gaps show the light screen behind the dots, and the slow response.
 * The response (ghost) is a share of the last shown picture kept in the next, once per game frame: rr_lcd_ghost_pixel.
 * A panel key is the panel for the real screen, the panel + RR_PANELS for its soft screen (rr_lcd_kind gives the panel back).
 * The real screen of the colour panels was calmed on 7 December 2026 (Arthur: « un peu hardcore », the colours damaged): a lighter
 * matrix and columns and a smaller added copy, half the tint; the soft screen is his pick C: about 30 % of the former real
 * screen, the added copy giving the light back. The light kept depends on the picture (the added copy clips the light parts),
 * at three window pixels a cell: real screen 70 % before, 77 % now, soft 93 % of Mario Kart Super Circuit's title screen (the
 * shell's drawing, .build/lcd-soft); on white 57 %, 70 % and 86 %; on mid grey 81 %, 80 % and 96 % (docs/HOST_KIT.md D35). */
#define RR_LCD_STYLES 5
enum { RR_LCD_REAL, RR_LCD_GRID, RR_LCD_SOFT, RR_LCD_SAMEBOY, RR_LCD_GBC };
enum { RR_PANEL_TFT, RR_PANEL_STN, RR_PANEL_DMG, RR_PANELS };
typedef struct RrLcdPanel {
    int ghost;                     /* of 256: the last shown picture's share in the next */
    int gap_div;                   /* the gap: a cell / gap_div, at least one pixel, on each cell's right and bottom */
    double gap_level, off_level;   /* colour panels, multiplied: the gap's level, the two unlit columns' level */
    int boost;                     /* colour panels: an added copy's colour mod (of 255), what the matrix takes back */
    int light;                     /* DMG: the gap's blend toward the screen's own colour (of 255) */
    uint32_t paper;                /* DMG: that colour, the pale olive of the screen where no dot is lit (0xRRGGBB) */
} RrLcdPanel;
static const RrLcdPanel rr_lcd_panels[2 * RR_PANELS] = {
    {64, 6, 0.60, 0.84, 40, 0, 0},          /* real screens: TFT (until 7 Dec 2026: 0.50, 0.68, 110) */
    {115, 7, 0.64, 0.85, 33, 0, 0},         /*   STN, calmed in the same proportions (until then: 0.55, 0.70, 90) */
    {128, 7, 1.0, 1.0, 0, 70, 0xc8d0a8u},   /*   DMG, no tint to calm */
    {19, 6, 0.85, 0.904, 30, 0, 0},         /* soft screens: 30 % of the former real screen's ghost, gap and columns */
    {35, 7, 0.865, 0.91, 30, 0, 0},
    {38, 7, 1.0, 1.0, 0, 21, 0xc8d0a8u},
};
/* The two LCD styles drawn by the graphics card (Arthur, 16 December 2026; HOST_KIT D35 « The LCD on the graphics card »):
 * 3 SameBoy (LIJI32's LCD shader, MIT: rrhk_lcd_sameboy.inc) and 4 Authentic GBC (fishku's Game Boy Color subpixels, CC0:
 * rrhk_lcd_gbc.inc). Where the card's pass cannot draw (rrhk_crt_shader.inc), the real screen is drawn instead; both keep the
 * real screen's slow response (the panel's ghost). Their numbers, per panel: SameBoy's COLOR_LOW, COLOR_HIGH and SCANLINE_DEPTH,
 * Authentic GBC's brightness and blur. SameBoy keeps its own numbers. Authentic GBC's brightness is its largest (1.0, its own
 * default 0.6), tuned on real frames (16 December 2026, .build/lcd-gpu, the shell's own drawing against the plain picture at five
 * window pixels a pixel): at 0.6 it kept 61 % of the light (Kirby's Dream Land, Super Mario Bros. Deluxe, Sonic on the Game
 * Gear), at 1.0 77 to 78 %; SameBoy keeps 88 %, the real screen 83 % of the colour games. */
typedef struct RrLcdCard { float low, high, depth, bright, blur; } RrLcdCard;
static const RrLcdCard rr_lcd_cards[RR_PANELS] = {
    {0.8f, 1.0f, 0.1f, 1.0f, 0.3f},       /* TFT (Game Boy Color, Game Boy Advance) */
    {0.8f, 1.0f, 0.1f, 1.0f, 0.3f},       /* STN (Game Gear) */
    {0.8f, 1.0f, 0.1f, 1.0f, 0.3f},       /* DMG (Game Boy) */
};
static bool rr_lcd_on_card(int lcd_style) { return lcd_style == RR_LCD_SAMEBOY || lcd_style == RR_LCD_GBC; }

static int rr_lcd_kind(int key) { return key >= 0 && key < 2 * RR_PANELS ? key % RR_PANELS : RR_PANEL_TFT; }
static const RrLcdPanel *rr_lcd_panel(int key) { return &rr_lcd_panels[key >= 0 && key < 2 * RR_PANELS ? key : RR_PANEL_TFT]; }

/* The real screen's overlay over a picture of src_w x src_h shown at dst_w x dst_h. Colour panels: multiplied (0xffRRGGBB),
 * the gap dark and three columns in each cell. DMG: blended (0xAARRGGBB), the pale screen over the gaps, nothing over the dots. */
static uint32_t rr_lcd_real_texel(int x, int y, int dst_w, int dst_h, int src_w, int src_h, int panel) {
    const RrLcdPanel *p = rr_lcd_panel(panel);
    const double cell_w = (double)dst_w / src_w, cell_h = (double)dst_h / src_h;
    const double fx = fmod(x + 0.5, cell_w), fy = fmod(y + 0.5, cell_h);
    const double gap_w = fmax(1.0, cell_w / p->gap_div), gap_h = fmax(1.0, cell_h / p->gap_div);
    const bool gap = fx >= cell_w - gap_w || fy >= cell_h - gap_h;
    if (rr_lcd_kind(panel) == RR_PANEL_DMG) return gap ? (uint32_t)p->light << 24 | p->paper : 0u;
    const int third = (int)(fx * 3.0 / (cell_w - gap_w > 1.0 ? cell_w - gap_w : 1.0));
    const double v = gap ? p->gap_level : 1.0;
    const int r = (int)lround(255.0 * v * (third == 0 ? 1.0 : p->off_level));
    const int g = (int)lround(255.0 * v * (third == 1 ? 1.0 : p->off_level));
    const int b = (int)lround(255.0 * v * (third >= 2 ? 1.0 : p->off_level));
    return 0xff000000u | (uint32_t)r << 16 | (uint32_t)g << 8 | (uint32_t)b;
}

/* The slow response: the new picture with `keep` (of 256) of the last shown one left in it, per colour. Opaque. */
static uint32_t rr_lcd_ghost_pixel(uint32_t now, uint32_t before, int keep) {
    uint32_t out = 0xff000000u;
    for (int shift = 0; shift < 24; shift += 8) {
        const int a = (int)(now >> shift & 255), b = (int)(before >> shift & 255);
        out |= (uint32_t)(a + (b - a) * keep / 256) << shift;
    }
    return out;
}
#endif
