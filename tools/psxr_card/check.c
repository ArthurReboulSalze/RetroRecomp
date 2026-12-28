/* check <scale>: what the graphics card draws beside the CPU in a game of ours, against the console's own video memory, point for point.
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
/* Each point of the console's against the middle of the card's square for it. */
static void compare(const char *what, int scale) {
    const int got = gl_renderer_capture_display_hires(shown, SIDE * scale * 4, 100, 100, SIDE, SIDE);
    int apart = got == SIDE * SIDE * scale * scale ? 0 : SIDE * SIDE, first = -1;
    for (int y = 0; y < SIDE && apart < SIDE * SIDE; ++y)
        for (int x = 0; x < SIDE; ++x) {
            const uint32_t p = shown[(y * scale + scale / 2) * SIDE * scale + x * scale + scale / 2];
            const uint16_t is = (uint16_t)((p >> 19 & 31) | (p >> 11 & 31) << 5 | (p >> 3 & 31) << 10), must = image[(100 + y) * 1024 + 100 + x] & 0x7FFF;
            if (is != must && ++apart == 1) first = must << 16 | is;
        }
    wrong += apart != 0;
    printf("%s: %d points apart", what, apart);
    if (first >= 0) printf(", the first is %d and must be %d", first & 31, first >> 16 & 31);
    printf("\n");
}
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
    /* the card is opened in the middle of a game: it takes the whole memory, then a veil */
    gl_renderer_restage_vram_after_savestate(); veil(0, 4); compare("the whole memory sent again, then a veil", real);
    gl_renderer_shutdown();
    SDL_DestroyWindow(window);
    SDL_Quit();
    return wrong ? 1 : 0;
}
