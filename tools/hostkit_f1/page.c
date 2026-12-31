/* The F1 page of one real adapter (tools/hostkit_f1_selftest.py), with no game and no machine: the kit's shell, the adapter and stubs for what
 * the machine's engine would give. Hidden window, software renderer.
 *
 *   page list             every row the page holds, in each game language: « language<TAB>section<TAB>key<TAB>how<TAB>action<TAB>cap<TAB>text »;
 *                         the page drawn at every position it scrolls to, each text measured: one wider than its place fails;
 *   page answers          the function keys the adapter itself takes, one a line;
 *   page shot <file> <w> <h> <language> <first|whole>   the first screen, or every screen one under the other, as a BMP.
 * RR_F1_AZERTY=1: the same on a French keyboard.
 * Original Retro-Recomp code: MIT. */
#define SDL_MAIN_HANDLED
#undef SDL_GetKeyFromScancode          /* the kit and the adapter are built with page_key and page_scancode in their place */
#undef SDL_GetScancodeFromKey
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
/* A French AZERTY keyboard, as Windows gives it to SDL: what each place types without Shift. */
static bool azerty;
static SDL_Keycode azerty_key(SDL_Scancode key) {
    static const SDL_Keycode digits[10] = {'&', 0xE9, '"', '\'', '(', '-', 0xE8, '_', 0xE7, 0xE0};
    if (key >= SDL_SCANCODE_1 && key <= SDL_SCANCODE_0) return digits[key - SDL_SCANCODE_1];
    switch (key) {
    case SDL_SCANCODE_GRAVE: return 0xB2; case SDL_SCANCODE_Q: return 'a'; case SDL_SCANCODE_A: return 'q'; case SDL_SCANCODE_W: return 'z';
    case SDL_SCANCODE_Z: return 'w'; case SDL_SCANCODE_M: return ','; case SDL_SCANCODE_SEMICOLON: return 'm'; case SDL_SCANCODE_APOSTROPHE: return 0xF9;
    case SDL_SCANCODE_COMMA: return ';'; case SDL_SCANCODE_PERIOD: return ':'; case SDL_SCANCODE_SLASH: return '!'; case SDL_SCANCODE_MINUS: return ')';
    case SDL_SCANCODE_LEFTBRACKET: return '^'; case SDL_SCANCODE_RIGHTBRACKET: return '$'; case SDL_SCANCODE_BACKSLASH: return '*';
    default: return SDL_GetKeyFromScancode(key);
    }
}
SDL_Keycode page_key(SDL_Scancode key) { return azerty ? azerty_key(key) : SDL_GetKeyFromScancode(key); }
SDL_Scancode page_scancode(SDL_Keycode sign) {
    if (!azerty) return SDL_GetScancodeFromKey(sign);
    for (int key = 1; key < SDL_NUM_SCANCODES; ++key) if (azerty_key((SDL_Scancode)key) == sign) return (SDL_Scancode)key;
    return SDL_SCANCODE_UNKNOWN;
}
/* F2's rows Sound and Max speed name their key as this page does; a key has a name the font draws, on this keyboard. */
static void same_names(const RrhkHelpRow *rows, int count) {
    char cap[48];
    int seen = 0;
    for (int i = 0; i < count; ++i) {
        const bool sound = rows[i].key == (rrhk_ui()->machine->kit_keys_alt ? SDL_SCANCODE_S : SDL_SCANCODE_M) && !strcmp(rows[i].text, rr_tr("Sound"));
        if (rows[i].section || (!sound && rows[i].key != SDL_SCANCODE_GRAVE)) continue;
        ++seen;
        rrhk_kit_row_cap(sound ? SDL_SCANCODE_M : SDL_SCANCODE_GRAVE, cap, sizeof cap);
        if (strcmp(cap, rows[i].cap)) { fprintf(stderr, "FAIL %s: F1 says %s, F2 %s\n", rows[i].text, rows[i].cap, cap); ++failures; }
        const char *place = sound ? "," : rr_tr("Under Esc");
        rr_menu_ascii_text(place, cap, sizeof cap);
        if (azerty && (strlen(rows[i].cap) < strlen(cap) || strcmp(rows[i].cap + strlen(rows[i].cap) - strlen(cap), cap)) && !(sound && rrhk_ui()->machine->kit_keys_alt)) {
            fprintf(stderr, "FAIL %s: %s instead of %s on AZERTY\n", rows[i].text, rows[i].cap, cap); ++failures;
        }
    }
    if (seen != 2) { fprintf(stderr, "FAIL %d of Sound and Max speed on the page\n", seen); ++failures; }
    for (int key = SDL_SCANCODE_A; azerty && key <= SDL_SCANCODE_SLASH; ++key) {
        rr_menu_ascii_text(rrhk_key_label((SDL_Scancode)key), cap, sizeof cap);
        const bool digit = key >= SDL_SCANCODE_1 && key <= SDL_SCANCODE_0;
        if (strchr(cap, '?') || (digit && (cap[0] != (key == SDL_SCANCODE_0 ? '0' : '1' + key - SDL_SCANCODE_1) || cap[1]))) { fprintf(stderr, "FAIL scancode %d is named %s\n", key, cap); ++failures; }
    }
}
static bool open_page(int w, int h) {
    SDL_Window *window = SDL_CreateWindow("help", 0, 0, w, h, SDL_WINDOW_HIDDEN);
    renderer = window ? SDL_CreateRenderer(window, -1, SDL_RENDERER_SOFTWARE) : NULL;
    if (!renderer || !rr_menu_init(renderer)) return false;
    const bool trace = getenv("RR_F1_TRACE") != NULL;
    const RrhkMachine *m = rrhk_adapter();
    if (trace) fprintf(stderr, "adapter\n");
    rrhk_bind(m);
    rrhk_pad_keys_load();      /* as the window does: a page may name the button that holds a key (the Commodore 64's RUN/STOP) */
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
/* F2's options list in this language: « F2<TAB>language<TAB>row's key, and the choice<TAB>text<TAB>note », each row with its words, within its
 * line; the graphics rows again at each of their choices. */
static void options_at(int n, int choice) {
    const RrhkMachine *m = rrhk_ui()->machine;
    for (int o = 0; choice && o < m->gfx_option_count; ++o) rrhk_ui()->gfx[o] = choice <= m->gfx_options[o].count ? choice - 1 : 0;
    for (int i = 0; i < rrhk_option_count(); ++i) {
        char text[120], cap[48];
        RrhkHelpCap own;
        const int key = rrhk_option_key(i);
        if (choice && (key < RRHK_KEY_GFX_ROW || key >= RRHK_KEY_GFX_ROW + m->gfx_option_count)) continue;
        rr_menu_ascii_text(rrhk_option_text(i), text, sizeof text);
        const char *words = rrhk_row_key(text, own), *note = rrhk_option_note(i);
        snprintf(cap, sizeof cap, "%s", own);
        if (own[0] && (key == SDL_SCANCODE_M || key == SDL_SCANCODE_GRAVE)) rrhk_kit_row_cap(key, cap, sizeof cap);
        if (!words[0]) { fprintf(stderr, "FAIL %s: row %d of F2 (key %d) has no text\n", rr_language_code(n), i, key); ++failures; }
        const int wide = rr_menu_text_width(words) + (cap[0] ? 3 + rr_menu_keycap_width(cap) : 0);
        if (wide > 210) { fprintf(stderr, "FAIL %s: F2's row \"%s\" is %d wide (210)\n", rr_language_code(n), text, wide); ++failures; }
        printf("F2\t%s\t%d:%d\t%s\t", rr_language_code(n), key, choice, words);
        rr_menu_ascii_text(note ? rr_tr(note) : "", text, sizeof text);
        printf("%s\n", text);
        if (note && rr_menu_text_width(text) > 210) { fprintf(stderr, "FAIL %s: F2's note \"%s\" is %d wide (210)\n", rr_language_code(n), text, rr_menu_text_width(text)); ++failures; }
    }
}
static void options(int n) {
    const RrhkMachine *m = rrhk_ui()->machine;
    int most = 0, kept[RRHK_MAX_GFX_OPTIONS];
    memcpy(kept, rrhk_ui()->gfx, sizeof kept);
    for (int o = 0; o < m->gfx_option_count; ++o) if (m->gfx_options[o].count > most) most = m->gfx_options[o].count;
    for (int choice = 0; choice <= most; ++choice) options_at(n, choice);
    memcpy(rrhk_ui()->gfx, kept, sizeof kept);
}
static int list(void) {
    static RrhkHelpRow rows[256];
    char first[160];
    for (int n = 0; n < 5; ++n) {
        language(n);
        bool said = false;
        draw();
        const int count = rrhk_help_list(rows, 256);
        same_names(rows, count);
        for (int i = 0; i < count; ++i)
            printf("%s\t%d\t%d\t%d\t%d\t%s\t%s\n", rr_language_code(n), rows[i].section, rows[i].key, rows[i].how, rows[i].action, rows[i].cap, rows[i].text);
        options(n);
        /* every position, from the top; the tabs light up as the page scrolls (15 December 2026: no jump to a section), in order, the keys'
         * first and this game's last */
        rrhk_help_top();
        int lit = 0;
        for (int row = 0, last = -1, height, at, room; row < 256; ++row) {
            draw();
            if (rrhk_help_overflow(first, sizeof first) && !said) { said = true; fprintf(stderr, "FAIL %s: %s\n", rr_language_code(n), first); ++failures; }
            if (rrhk_help_section() < lit) { fprintf(stderr, "FAIL %s: the tab lit goes back from %d to %d\n", rr_language_code(n), lit, rrhk_help_section()); ++failures; }
            if (!row && rrhk_help_section()) { fprintf(stderr, "FAIL %s: the top lights section %d\n", rr_language_code(n), rrhk_help_section()); ++failures; }
            lit = rrhk_help_section();
            rrhk_help_layout(&height, &at, &room);
            if (at == last) break;
            last = at;
            rrhk_help_scroll(1);
        }
        if (lit != 3) { fprintf(stderr, "FAIL %s: the end lights section %d\n", rr_language_code(n), lit); ++failures; }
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
    azerty = getenv("RR_F1_AZERTY") != NULL;
    const bool picture = argc > 6 && !strcmp(argv[1], "shot");
    const int w = picture ? atoi(argv[3]) : 1280, h = picture ? atoi(argv[4]) : 960;
    if (!open_page(w, h)) return 2;
    const int result = picture ? shot(argv[2], w, h, atoi(argv[5]), !strcmp(argv[6], "whole")) : argc > 1 && !strcmp(argv[1], "answers") ? answers() : list();
    SDL_Quit();
    return result;
}
