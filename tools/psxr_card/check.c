/* check <scale> [samples]: what the graphics card draws beside the CPU in a game of ours, against the console's own video memory, point for point.
 * tools/psxr_card_selftest.py puts this after the opening of the engine's own test of its OpenGL renderer (runtime/tests/test_gl_readback_region.c),
 * which includes the renderer and gives it what it asks for (`image`, the console's video memory). No game, no BIOS, a window that never shows. */
#define SIDE 64
static uint32_t shown[SIDE * 8 * SIDE * 8];
static uint16_t sent[SIDE * SIDE];
static int wrong;
static uint16_t grey(int v) { return (uint16_t)(v | v << 5 | v << 10); }
static void send(int v) {       /* a picture of one grey, or a ramp */
    for (int i = 0; i < SIDE * SIDE; ++i) sent[i] = v < 0 ? grey(i % SIDE >> 1) : grey(v);
    glb_set_semi_transparency(0, 0);
    glb_vram_transfer_in(100, 100, SIDE, SIDE, sent);
}
static void veil(int mode, int v) {
    glb_set_semi_transparency(1, mode);
    glb_draw_flat_rect(100, 100, SIDE, SIDE, grey(v));
    glb_set_semi_transparency(0, 0);
}
static int samples = 1;
static int take(int scale) {            /* the card's picture, the console's 64 x 64 points at `scale` */
#ifdef PSXR_CARD_H
    if (samples > 1) return rr_card_picture(shown, SIDE * scale, 100, 100, SIDE, SIDE, 1);      /* only ours reads a surface of several samples */
#endif
    return gl_renderer_capture_display_hires(shown, SIDE * scale * 4, 100, 100, SIDE, SIDE);
}
/* Each point of the console's against the middle of the card's square for it. */
static void compare_but(const char *what, int scale, int known) {
    const int got = take(scale);
    int apart = got == SIDE * SIDE * scale * scale ? 0 : SIDE * SIDE, first = -1;
    for (int y = 0; y < SIDE && apart < SIDE * SIDE; ++y)
        for (int x = 0; x < SIDE; ++x) {
            const uint32_t p = shown[(y * scale + scale / 2) * SIDE * scale + x * scale + scale / 2];
            const uint16_t is = (uint16_t)((p >> 19 & 31) | (p >> 11 & 31) << 5 | (p >> 3 & 31) << 10), must = image[(100 + y) * 1024 + 100 + x] & 0x7FFF;
            if (is != must && ++apart == 1) first = must << 16 | is;
        }
    if (apart == known) apart = 0;
    wrong += apart != 0;
    printf("%s: %d points apart", what, apart);
    if (first >= 0 && apart) printf(", the first is %d and must be %d", first & 31, first >> 16 & 31);
    printf("\n");
}
#ifdef PSXR_CARD_H
/* Our picture (psxr_card.h) against every point the card drew, filled, and reduced by two, by the CPU. */
static uint32_t drawn[SIDE * 8 * SIDE * 8], ours[SIDE * 8 * SIDE * 8];
static uint32_t filled(uint32_t p) { return 0xFF000000u | p | (p >> 5 & 0x070707u); }
static void given(const char *what, int scale, int by) {
    const int n = SIDE * scale, w = n / by;
    int apart = gl_renderer_capture_display_hires(drawn, n * 4, 100, 100, SIDE, SIDE) != n * n;
    memset(ours, 0, sizeof ours);
    apart |= rr_card_picture(ours, w, 100, 100, SIDE, SIDE, by) != w * w;
    if (apart) apart = w * w;
    else for (int y = 0; y < w; ++y) for (int x = 0; x < w; ++x) {
        uint32_t must = filled(drawn[y * n + x]);
        if (by == 2) {
            uint32_t c[3] = {2, 2, 2};
            for (int i = 0; i < 4; ++i) { const uint32_t p = filled(drawn[(2 * y + i / 2) * n + 2 * x + i % 2]); for (int k = 0; k < 3; ++k) c[k] += p >> 8 * k & 255; }
            must = 0xFF000000u | c[2] >> 2 << 16 | c[1] >> 2 << 8 | c[0] >> 2;
        }
        apart += ours[y * w + x] != must;
    }
    wrong += apart != 0;
    printf("%s: %d points apart\n", what, apart);
}
/* A texture of eight texels drawn over the square: each texel is eight points of the console wide. The colour (red, 0 to 31) of a place in it. */
static int texel_at(int mode, int scale, float u, float v) {
    rr_card_texture_filter(mode);
    glb_draw_textured_triangle(100, 100, 0, 0, 164, 100, 8, 0, 100, 164, 0, 8, 0, 0, 0x100);
    glb_draw_textured_triangle(164, 100, 8, 0, 164, 164, 8, 8, 100, 164, 0, 8, 0, 0, 0x100);
    rr_card_texture_filter(0);
    take(scale);
    return (int)(shown[(int)(v * 8 * scale) * SIDE * scale + (int)(u * 8 * scale)] >> 19 & 31);
}
/* The engine samples a little beside the place asked (half a point of the console, less at a higher scale): hence the width of what is allowed. */
static void expect(const char *what, int is, int low, int high) {
    wrong += is < low || is > high;
    printf("%s: %s\n", what, is < low || is > high ? "wrong" : "0 points apart");
    if (is < low || is > high) printf("(it is): %d\n", is);
}
/* A slanted edge between black and white: how many points of the card are neither. */
static void edge(int scale) {
    send(0);
    glb_draw_flat_triangle(100, 100, 160, 100, 100, 143, grey(31));
    take(scale);
    int between = 0;
    for (int i = 0; i < SIDE * scale * SIDE * scale; ++i) { const int v = shown[i] >> 19 & 31; between += v > 0 && v < 31; }
    const int right = samples > 1 ? between > 40 * scale : between == 0;
    wrong += !right;
    printf("a slanted edge, points between: %d%s\n", between, right ? "" : " (wrong)");
}
/* A texture turned on its corner, black beside it in the memory, over its own colour: what is taken outside of it is dark.
 * The console does it itself on the last points of a turned edge: the card may not do it more, for the same surface. */
static void seams(int scale) {
    static uint16_t texture[16 * 16];
    for (int i = 0; i < 256; ++i) texture[i] = i % 16 < 8 && i < 128 ? grey(20) : grey(0) | 0x8000;
    send(20);
    glb_vram_transfer_in(0, 0, 16, 16, texture);
    glb_set_color_modulation(128, 128, 128, 1);
    glb_draw_textured_triangle(132, 101, 0, 0, 163, 131, 8, 0, 101, 133, 0, 8, 0, 0, 0x100);
    glb_draw_textured_triangle(163, 131, 8, 0, 131, 163, 8, 8, 101, 133, 0, 8, 0, 0, 0x100);
    glb_set_color_modulation(128, 128, 128, 0);
    take(scale);
    double card = 0, console = 0;
    for (int i = 0; i < SIDE * scale * SIDE * scale; ++i) card += SDL_max(20 - (int)(shown[i] >> 19 & 31), 0);
    for (int y = 0; y < SIDE; ++y) for (int x = 0; x < SIDE; ++x) console += SDL_max(20 - (image[(100 + y) * 1024 + 100 + x] & 31), 0);
    card /= scale * scale;
    wrong += card > 1.05 * console;
    printf("a turned texture, dark outside of it: %.0f, on the console %.0f%s\n", card, console, card > 1.05 * console ? " (wrong)" : "");
}
/* A straight quad whose corners PGXP knows: the card draws two triangles, and the console's memory must hold the rectangle that it holds without PGXP. */
static void slope(int scale) {     /* two halves of a wall whose seam goes down by a point or two over its length, each its own part of the texture, black around it in the memory.
    * The lower one is upside down: its texture ends at the seam, so a point there that is wholly drawn but for its corner took the black row beside it (Tekken 3's dashes). */
    static uint16_t texture[64 * 64];
    int black[2] = {0, 0};
    for (int i = 0; i < 64 * 64; ++i) texture[i] = i % 64 < 60 && i / 64 % 32 < 24 ? grey(20) : grey(0) | 0x8000;
    glb_vram_transfer_in(0, 0, 64, 64, texture);
    glb_set_color_modulation(128, 128, 128, 1);
    for (int drop = 1; drop < 4; ++drop) {
        send(20);
        glb_draw_textured_triangle(100, 100, 0, 0, 163, 100, 60, 0, 100, 130, 0, 24, 0, 0, 0x100);
        glb_draw_textured_triangle(163, 100, 60, 0, 163, 130 + drop, 60, 24, 100, 130, 0, 24, 0, 0, 0x100);
        glb_draw_textured_triangle(100, 130, 0, 56, 163, 130 + drop, 60, 56, 100, 163, 0, 32, 0, 0, 0x100);
        glb_draw_textured_triangle(163, 130 + drop, 60, 56, 163, 163, 60, 32, 100, 163, 0, 32, 0, 0, 0x100);
        take(scale);
        for (int y = 0; y < 60 * scale; ++y) for (int x = 0; x < 62 * scale; ++x) black[0] += (shown[y * SIDE * scale + x] >> 19 & 31) < 10;
        for (int y = 0; y < 60; ++y) for (int x = 0; x < 62; ++x) black[1] += (image[(100 + y) * 1024 + 100 + x] & 31) < 10;
    }
    glb_set_color_modulation(128, 128, 128, 0);
    const int bad = black[0] > black[1] * scale * scale;
    wrong += bad;
    printf("a sloping seam, black points: %d, on the console %d%s\n", black[0], black[1], bad ? " (wrong)" : "");
}
static void quad(void) {
    static uint16_t texture[64 * 64], plain[SIDE * SIDE];
    const int32_t vx[4] = {105, 158, 105, 158}, vy[4] = {104, 104, 151, 151};
    const int u[4] = {3, 60, 3, 60}, v[4] = {61, 61, 2, 2};
    int apart[2] = {0, 0};
    for (int i = 0; i < 64 * 64; ++i) texture[i] = (uint16_t)((i * 2654435761u >> 17) & 0x7FFF) | 1;
    glb_vram_transfer_in(0, 0, 64, 64, texture);
    glb_set_color_modulation(128, 128, 128, 1);
    for (int way = 0; way < 3; ++way) {         /* without PGXP; the two triangles as the engine drew them; as they are drawn now */
        send(5);
        if (way == 0) glb_draw_textured_rect_scaled(105, 104, 53, 47, 3, 61, 60, 2, 0, 0, 0x100);
        else {
            if (way == 2) rr_quad_for_cpu(vx, vy, u, v, 0, 0, 0x100, 2);
            glb_draw_textured_triangle(vx[0], vy[0], u[0], v[0], vx[1], vy[1], u[1], v[1], vx[2], vy[2], u[2], v[2], 0, 0, 0x100);
            glb_draw_textured_triangle(vx[2], vy[2], u[2], v[2], vx[1], vy[1], u[1], v[1], vx[3], vy[3], u[3], v[3], 0, 0, 0x100);
        }
        for (int y = 0; y < SIDE; ++y) for (int x = 0; x < SIDE; ++x) {
            const uint16_t point = image[(100 + y) * 1024 + 100 + x];
            if (!way) plain[y * SIDE + x] = point; else apart[way - 1] += point != plain[y * SIDE + x];
        }
    }
    glb_draw_textured_triangle(110, 110, 0, 0, 120, 110, 10, 0, 110, 120, 0, 10, 0, 0, 0x100);        /* the next triangle is the CPU's again */
    const int again = image[111 * 1024 + 111] == texture[64 + 1];
    glb_set_color_modulation(128, 128, 128, 0);
    wrong += apart[1] != 0 || !apart[0] || !again;
    printf("a quad PGXP knows, points of the console's memory apart: %d, %d as the engine drew it%s\n", apart[1], apart[0], again ? "" : ", and the CPU stopped drawing");
}
static void filters(int scale) {
    static uint16_t texture[8 * 8];
    for (int i = 0; i < 64; ++i) texture[i] = grey((i + i / 8) % 2 ? 1 : 31);         /* a chessboard, no hole */
    glb_vram_transfer_in(0, 0, 8, 8, texture);
    glb_set_color_modulation(128, 128, 128, 1);
    expect("filter off, a texel is flat", texel_at(0, scale, 2.9f, 2.9f), 31, 31);
    expect("bilinear, the middle of its own texel", texel_at(1, scale, 2.5f, 2.5f), 22, 31);
    expect("3-point, the middle of its own texel", texel_at(2, scale, 2.5f, 2.5f), 22, 31);
    expect("bilinear, where four texels meet, their mean", texel_at(1, scale, 3.0f, 3.0f), 14, 18);
    expect("3-point, where four texels meet, two of them alone", texel_at(2, scale, 3.0f, 3.0f), 1, 9);
    expect("3-point, between two texels of a row", texel_at(2, scale, 3.0f, 2.5f), 8, 22);
    for (int i = 0; i < 64; ++i) texture[i] = i % 8 < 4 ? grey(20) : 0;           /* a hole beside a colour: the edge keeps its colour */
    glb_vram_transfer_in(0, 0, 8, 8, texture);
    glb_draw_flat_rect(100, 100, SIDE, SIDE, grey(3));
    expect("3-point, beside a hole", texel_at(2, scale, 3.9f, 2.5f), 20, 20);
    glb_draw_flat_rect(100, 100, SIDE, SIDE, grey(3));
    expect("3-point, in the hole", texel_at(2, scale, 4.1f, 2.5f), 3, 3);
    glb_set_color_modulation(128, 128, 128, 0);
}
#endif
static void compare(const char *what, int scale) { compare_but(what, scale, 0); }
int main(int argc, char **argv) {
    const int scale = argc > 1 ? atoi(argv[1]) : 1;
    if (SDL_Init(SDL_INIT_VIDEO)) return 3;
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_PROFILE_MASK, SDL_GL_CONTEXT_PROFILE_CORE);
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_MAJOR_VERSION, 3);
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_MINOR_VERSION, 3);
    SDL_Window *window = SDL_CreateWindow("", 0, 0, 64, 64, SDL_WINDOW_OPENGL | SDL_WINDOW_HIDDEN);
    /* as native/psxr_machine/psxr_video.c opens the card */
    glb_init(image);
    gl_renderer_set_swap_interval(0);
    gl_renderer_set_cpu_auth_dual(1);
    sw_set_faithful_authority(1);
    glb_set_scale(scale);
    if (!window || !gl_renderer_init_context(window)) { printf("no card: %s\n", SDL_GetError()); return 3; }
    printf("card: %s\n", (const char *)glGetString(GL_RENDERER));
    const int real = glb_scale();
#ifdef PSXR_CARD_H
    if (argc > 2) {
        rr_card_opened();
        samples = rr_card_multisample(atoi(argv[2]));
        printf("samples: %d\n", samples);
    }
#endif
    printf("scale: %d\n", real);
    glb_set_draw_area(0, 0, 1023, 511);
    glb_set_mask_bits(0, 0);
    glb_set_color_modulation(128, 128, 128, 0);
    send(24); compare("a picture sent", real);
    send(24); veil(0, 0); compare("a picture, then a half-black veil", real);
    send(24); veil(1, 3); compare("a picture, then a light that adds", real);
    send(24); veil(2, 8); compare("a picture, then a veil that takes", real);
    send(16); veil(3, 20); compare("a picture, then a light that adds a quarter", real);
    send(24); veil(0, 0); veil(2, 3); compare("a picture, then two veils", real);
    veil(0, 31); compare("a veil a frame later, nothing sent", real);
    send(-1); glb_copy_rect(100, 100, 108, 100, 32, SIDE); compare("a ramp, then moved over itself", real);
    /* a small picture sent beside, then a veil over both */
    send(24); veil(0, 0); for (int i = 0; i < 64; ++i) sent[i] = grey(30);
    glb_vram_transfer_in(140, 140, 8, 8, sent); veil(0, 8); compare("a small picture over a drawn one, then a veil", real);
    glb_draw_flat_rect(110, 110, 20, 20, grey(9)); veil(1, 5); compare("a rectangle, then a light", real);
    /* the mask bit: a picture that is protected, and one that is not, under a rectangle that asks */
    glb_set_mask_bits(1, 0); glb_draw_flat_rect(100, 100, 32, SIDE, grey(7)); glb_set_mask_bits(0, 0); glb_draw_flat_rect(132, 100, 32, SIDE, grey(12));
    glb_set_mask_bits(0, 1); glb_draw_flat_rect(104, 104, 56, 56, grey(25)); veil(0, 2); glb_set_mask_bits(0, 0); compare("what the mask bit protects", real);
    /* a texture that was just drawn, as games do for a mirror or a screen in the scene */
    glb_draw_flat_rect(200, 100, SIDE, SIDE, grey(5)); glb_draw_flat_rect(216, 116, 32, 32, grey(28)); glb_set_color_modulation(128, 128, 128, 1);
    glb_draw_textured_rect(100, 100, SIDE, SIDE, 200, 100, 0, 0, 0x100); compare("a texture that was just drawn", real);
    glb_draw_line(102, 110, 160, 110, grey(20)); glb_draw_line(110, 102, 110, 160, grey(14)); 
    compare_but("two lines", real, real == 1 ? 2 : 0);          /* at 1x the engine's OpenGL lines lack their last point, with samples or without */
    glb_set_color_modulation(128, 128, 128, 0);
    /* the card is opened in the middle of a game: it takes the whole memory, then a veil */
    gl_renderer_restage_vram_after_savestate(); veil(0, 4); compare("the whole memory sent again, then a veil", real);
#ifdef PSXR_CARD_H
    /* Noise, a shaded triangle and slanted edges; then a scene drawn after our picture was taken: the renderer must have its own state back. */
    for (int i = 0; i < SIDE * SIDE; ++i) sent[i] = (uint16_t)(i * 7919 & 0x7FFF);
    glb_vram_transfer_in(100, 100, SIDE, SIDE, sent);
    glb_draw_gouraud_triangle(102, 103, 0x2040F0, 160, 110, 0xF0A010, 120, 161, 0x10F080);
    if (samples == 1) given("our picture, filled by the card", real, 1);
    if (samples == 1 && real % 2 == 0) given("our picture, reduced by two by the card", real, 2);
    send(24); veil(0, 0); compare("a veil after our picture was taken", real);
    edge(real);
    seams(real);
    quad();
    slope(real);
    if (real >= 4) filters(real);
#endif
    gl_renderer_shutdown();
    SDL_DestroyWindow(window);
    SDL_Quit();
    return wrong ? 1 : 0;
}
