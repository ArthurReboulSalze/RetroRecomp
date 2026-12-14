/* The F1 page of one real adapter (tools/hostkit_f1_selftest.py), with no game and no machine: the kit's shell, the adapter and stubs for what
 * the machine's engine would give. Hidden window, software renderer.
 *
 *   page list             every row the page holds, in each game language: « language<TAB>section<TAB>key<TAB>how<TAB>action<TAB>cap<TAB>text »;
 *                         the page drawn at every position it scrolls to, each text measured: one wider than its place fails;
 *   page answers          the function keys the adapter itself takes, one a line;
 *   page shot <file> <w> <h> <language> <first|whole>   the first screen, or every screen one under the other, as a BMP.
 * Original Retro-Recomp code: MIT. */
#define SDL_MAIN_HANDLED
#include <SDL.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "hostkit/hostkit_internal.h"
#include "retro_menu.h"
#include "game_options.h"
const RrhkMachine *rrhk_adapter(void);

static SDL_Renderer *renderer;
static int failures;
static bool open_page(int w, int h) {
    SDL_Window *window = SDL_CreateWindow("help", 0, 0, w, h, SDL_WINDOW_HIDDEN);
    renderer = window ? SDL_CreateRenderer(window, -1, SDL_RENDERER_SOFTWARE) : NULL;
    if (!renderer || !rr_menu_init(renderer)) return false;
    const bool trace = getenv("RR_F1_TRACE") != NULL;
    const RrhkMachine *m = rrhk_adapter();
    if (trace) fprintf(stderr, "adapter\n");
    rrhk_bind(m);
    rrhk_options_init(m->ini_section);
    if (trace) fprintf(stderr, "bound\n");
    if (m->machine_fkeys) rrhk_options_keyboard(m->console_name, m->machine_fkeys);
    return true;
}
static void language(int n) { rr_language_set(n); rrhk_ui()->language = n; }
static void draw(void) {
    rrhk_ui()->menu = RRHK_MENU_HELP;
    SDL_SetRenderDrawColor(renderer, 24, 40, 56, 255); SDL_RenderClear(renderer);
    rrhk_menu_draw(renderer);
}
static int list(void) {
    static RrhkHelpRow rows[256];
    char first[160];
    for (int n = 0; n < 5; ++n) {
        language(n);
        bool said = false;
        draw();
        const int count = rrhk_help_list(rows, 256);
        for (int i = 0; i < count; ++i)
            printf("%s\t%d\t%d\t%d\t%d\t%s\t%s\n", rr_language_code(n), rows[i].section, rows[i].key, rows[i].how, rows[i].action, rows[i].cap, rows[i].text);
        for (int row = 0, last = -1, height, at, room; row < 256; ++row) {       /* every position */
            draw();
            if (rrhk_help_overflow(first, sizeof first) && !said) { said = true; fprintf(stderr, "FAIL %s: %s\n", rr_language_code(n), first); ++failures; }
            rrhk_help_layout(&height, &at, &room);
            if (at == last) break;
            last = at;
            rrhk_help_scroll(1);
        }
        for (int s = 0; s < 6; ++s) rrhk_help_jump(-1);
        if (rrhk_help_section()) { fprintf(stderr, "FAIL the first section is not reached\n"); ++failures; }
        for (int s = 1; s <= 3; ++s) { rrhk_help_jump(1); draw(); if (rrhk_help_section() != s) { fprintf(stderr, "FAIL section %d not reached\n", s); ++failures; } }
        rrhk_help_top();
    }
    return failures ? 1 : 0;
}
/* Each function key sent to the adapter's own handler: the rows it declares are compared with what it takes, both ways. */
static int answers(void) {
    const RrhkMachine *m = rrhk_adapter();
    for (int n = 1; n <= 12 && m->key_event; ++n) {
        bool running = true;
        if (m->key_event(rrhk_ui(), (SDL_Scancode)(SDL_SCANCODE_F1 + n - 1), &running)) printf("%d\n", n);
    }
    return 0;
}
static int shot(const char *file, int w, int h, int lang, bool whole) {
    SDL_Surface *screens[16];
    int count = 0;
    language(lang);
    for (int last = -1, height, at, room; count < 16; rrhk_help_screen(1)) {
        draw();
        rrhk_help_layout(&height, &at, &room);
        if (at == last) break;
        last = at;
        SDL_Surface *screen = screens[count++] = SDL_CreateRGBSurfaceWithFormat(0, w, h, 32, SDL_PIXELFORMAT_ARGB8888);
        if (!screen || SDL_RenderReadPixels(renderer, NULL, screen->format->format, screen->pixels, screen->pitch)) return 3;
        if (!whole) break;
    }
    SDL_Surface *picture = SDL_CreateRGBSurfaceWithFormat(0, w, h * count + 8 * (count - 1), 32, SDL_PIXELFORMAT_ARGB8888);
    for (int i = 0; picture && i < count; ++i) { SDL_Rect to = {0, i * (h + 8), w, h}; SDL_BlitSurface(screens[i], NULL, picture, &to); }
    return picture && SDL_SaveBMP(picture, file) == 0 ? 0 : 3;
}
int main(int argc, char **argv) {
    SDL_SetMainReady();
    if (SDL_Init(SDL_INIT_VIDEO) != 0) { fprintf(stderr, "SDL: %s\n", SDL_GetError()); return 2; }
    const bool picture = argc > 6 && !strcmp(argv[1], "shot");
    const int w = picture ? atoi(argv[3]) : 1280, h = picture ? atoi(argv[4]) : 960;
    if (!open_page(w, h)) return 2;
    const int result = picture ? shot(argv[2], w, h, atoi(argv[5]), !strcmp(argv[6], "whole")) : argc > 1 && !strcmp(argv[1], "answers") ? answers() : list();
    SDL_Quit();
    return result;
}
