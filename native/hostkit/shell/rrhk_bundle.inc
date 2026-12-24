/* « Switch game » (FR « Changer de jeu »): a game started by a bundle's launcher (« Coffret », docs/BUNDLES.md, Arthur's decisions
 * of 6 December 2026) has one F2 tile more, before Restart and Quit. It opens the bundle's list of games: the titles, the running
 * one marked and selected; Up and Down choose (the list scrolls past its rows), Enter on another game asks the launcher for it and
 * ends this one the normal way, as Quit's Yes does (the cartridge save is written, « Resume last session » keeps its state); Enter on
 * the running game, Esc and B come back to the tiles. Included by rrhk_menu.c.
 *
 * The launcher (native/bundle/bundle_launcher.c) gives two variables: RETRO_RECOMP_BUNDLE, its menu file ("RRBUNDLE-MENU 1", the
 * bundle's name, then one line per game, "<id>\t<title>", UTF-8), and RETRO_RECOMP_BUNDLE_GAME, the running game's id (its dump's
 * SHA-256). The choice is written to "<menu file>.choice" (a staged file renamed over it), which the launcher reads once the game
 * has ended. Without the variables, with a file that does not read (one line in the game's log), with fewer than two games, in a
 * multiplayer session, in a hidden-window test run or an unattended run of the converter there is no tile: a single executable
 * never has one, and a conversion's runs never read a player's file. */
#include "hostkit/hostkit_home.h"          /* rr_home_test_run */

#define RRHK_BUNDLE_GAMES 256
#define RRHK_BUNDLE_ROWS 8                     /* rows of the list on screen; more scroll */

static struct {
    int state;                                 /* 0 not read yet, 1 offered, -1 none */
    int count, current, row, first;
    char ids[RRHK_BUNDLE_GAMES][65];
    char titles[RRHK_BUNDLE_GAMES][64];        /* what the menu draws: ASCII, accents dropped (rr_menu_ascii_text) */
    wchar_t menu[32768];
} bundle;

static bool bundle_variable(const char *name, wchar_t *out, size_t cap) {
#ifdef _WIN32
    wchar_t wide[64];
    if (!MultiByteToWideChar(CP_UTF8, 0, name, -1, wide, 64)) return false;
    const DWORD n = GetEnvironmentVariableW(wide, out, (DWORD)cap);
    return n && n < cap;
#else
    const char *value = getenv(name);
    return value && value[0] && rr_from_utf8(value, out, cap);
#endif
}

/* Reads the menu file once; true when this game was started by a bundle of two games or more. */
static bool bundle_load(void) {
    if (bundle.state) return bundle.state > 0;
    bundle.state = -1;
    wchar_t current[80];
    char id[80];
    if (!bundle_variable("RETRO_RECOMP_BUNDLE", bundle.menu, 32768) || !bundle_variable("RETRO_RECOMP_BUNDLE_GAME", current, 80) ||
            !rr_to_utf8(current, id, sizeof id) || strlen(id) != 64)
        return false;
    FILE *f = rr_fopen(bundle.menu, L"rb");
    if (!f) { fprintf(stderr, "[host] bundle: its menu file cannot be read: no Switch game tile\n"); return false; }
    char line[2048];
    int number = 0;
    bundle.count = 0; bundle.current = -1;
    while (fgets(line, sizeof line, f)) {
        size_t n = strlen(line);
        while (n && (line[n - 1] == '\n' || line[n - 1] == '\r')) line[--n] = 0;
        ++number;
        if (number == 1) { if (strcmp(line, "RRBUNDLE-MENU 1")) break; continue; }
        if (number == 2) continue;                                   /* the bundle's name */
        char *tab = strchr(line, '\t');
        if (!tab || tab - line != 64 || bundle.count == RRHK_BUNDLE_GAMES) { bundle.count = 0; break; }
        *tab = 0;
        memcpy(bundle.ids[bundle.count], line, 65);
        rr_menu_ascii_text(tab + 1, bundle.titles[bundle.count], sizeof bundle.titles[0]);
        if (!strcmp(line, id)) bundle.current = bundle.count;
        ++bundle.count;
    }
    fclose(f);
    if (number < 4 || bundle.count < 2 || bundle.current < 0) {
        fprintf(stderr, "[host] bundle: its menu file does not list this game among two or more: no Switch game tile\n");
        return false;
    }
    bundle.state = 1;
    return true;
}

/* The tile: a game of a bundle, never in a network match (the room chose one game for every seat). */
bool rrhk_bundle_offered(void) {
    const RrhkMachine *m = rrhk.machine;
    return !rrhk_session_active() && !rr_home_test_run() && !(m && m->unattended && m->unattended()) && bundle_load();
}

static void bundle_open(void) {
    bundle.row = bundle.current;
    bundle.first = 0;
    rrhk.menu = RRHK_MENU_BUNDLE; rrhk.parent_menu = 0;
}

/* The launcher's request: "<menu file>.choice" holds the chosen id, written whole before it is renamed into place. */
static bool bundle_choose(int index) {
    static wchar_t staged[32768], choice[32768];        /* not on the stack (a game's thread may have a small one) */
    if (rr_wide_copy(choice, 32768, bundle.menu) || rr_wide_append(choice, 32768, L".choice") ||
            rr_wide_copy(staged, 32768, choice) || rr_wide_append(staged, 32768, L".part"))
        return false;
    FILE *f = rr_fopen(staged, L"wb");
    if (!f) return false;
    const bool written = fprintf(f, "%s\n", bundle.ids[index]) > 0;
    if (fclose(f) != 0 || !written || !rr_replace(staged, choice)) { rr_remove(staged); return false; }
    fprintf(stderr, "[host] bundle: switching to game %d of %d\n", index + 1, bundle.count);
    return true;
}

/* A key on the list; true when the game is to end (another game was chosen), as rrhk_quit_key's Yes. */
bool rrhk_bundle_key(SDL_Scancode key) {
    if (bundle.state <= 0) { rrhk_close_menu(); return false; }
    if (key == SDL_SCANCODE_UP) bundle.row = (bundle.row + bundle.count - 1) % bundle.count;
    else if (key == SDL_SCANCODE_DOWN) bundle.row = (bundle.row + 1) % bundle.count;
    else if (key == SDL_SCANCODE_PAGEUP) bundle.row = bundle.row >= RRHK_BUNDLE_ROWS ? bundle.row - RRHK_BUNDLE_ROWS : 0;
    else if (key == SDL_SCANCODE_PAGEDOWN) bundle.row = bundle.row + RRHK_BUNDLE_ROWS < bundle.count ? bundle.row + RRHK_BUNDLE_ROWS : bundle.count - 1;
    else if (key == SDL_SCANCODE_RETURN || key == SDL_SCANCODE_KP_ENTER) {
        if (bundle.row == bundle.current) { rrhk_close_menu(); return false; }
        if (!bundle_choose(bundle.row)) {
            snprintf(rrhk.status, sizeof rrhk.status, "%s", rr_tr("The game could not be switched"));
            rrhk_close_menu();
            return false;
        }
        rrhk.menu = 0; rrhk.parent_menu = 0;
        return true;
    }
    return false;
}

static void bundle_draw(SDL_Renderer *ren, int ox, int oy, int unit) {
    const int rows = bundle.count < RRHK_BUNDLE_ROWS ? bundle.count : RRHK_BUNDLE_ROWS;
    const int X = 38, W = 180, H = 34 + 14 * rows, Y = (192 - H) / 2;
    if (bundle.row < bundle.first) bundle.first = bundle.row;
    if (bundle.row >= bundle.first + rows) bundle.first = bundle.row - rows + 1;
    SDL_SetRenderDrawBlendMode(ren, SDL_BLENDMODE_BLEND);
    SDL_SetRenderDrawColor(ren, 0, 0, 0, 150); SDL_RenderFillRect(ren, NULL);
    rr_menu_box(ren, ox, oy, unit, X - 1, Y - 1, W + 2, H + 2, RR_MENU_SHADE, 255);
    rr_menu_box(ren, ox, oy, unit, X, Y, W, H, RR_MENU_PANEL_RGB, 255);
    rr_menu_box(ren, ox, oy, unit, X - 1, Y - 1, W + 2, 2, RR_MENU_GOLD, 255);
    rr_menu_icon(ren, ox, oy, unit, X + 6, Y + 6, RR_ICON_SWITCH_GAME, false);
    rr_menu_text_fit(ren, ox, oy, unit, X + 42, Y + 10, W - 48, rr_tr("Switch game"), RR_MENU_GOLD);
    for (int i = bundle.first; i < bundle.count && i < bundle.first + rows; ++i) {
        const int y = Y + 28 + (i - bundle.first) * 14;
        if (i == bundle.row) {
            rr_menu_box(ren, ox, oy, unit, X + 8, y - 2, W - 16, 13, RR_MENU_ACCENT, 255);
            rr_menu_box(ren, ox, oy, unit, X + 9, y - 1, W - 18, 11, RR_MENU_SELECT, 255);
        }
        rr_menu_text_fit(ren, ox, oy, unit, X + 14, y, W - 40, bundle.titles[i], i == bundle.row ? RR_MENU_ACCENT : RR_MENU_HINT);
        if (i == bundle.current) rr_menu_text_plain(ren, ox, oy, unit, X + W - 22, y, 12, "*", RR_MENU_GOLD);   /* playing now */
    }
    if (bundle.first > 0) rr_menu_text_plain(ren, ox, oy, unit, X + W - 12, Y + 26, 5, "^", RR_MENU_HINT);
    if (bundle.first + rows < bundle.count) rr_menu_text_plain(ren, ox, oy, unit, X + W - 12, Y + H - 12, 5, "v", RR_MENU_HINT);
}
