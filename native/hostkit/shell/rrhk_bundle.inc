/* A bundle's game (« Coffret », docs/BUNDLES.md, HOST_KIT.md D70): the screen of covers, and where its window comes up.
 * Included by rrhk_menu.c.
 *
 * One screen for two places (Arthur's preview of 24 December 2026, « Oui, il me va »): the games of the bundle as covers in a row,
 * the selected one large in the middle with its name under it, its neighbours smaller and dimmed, ending short of the arrows at
 * the edges; a game without a cover is a plain label (the machine's name and the title). Past ten games a counter (« 7 / 20 »)
 * takes the place of the dots. One row of keys, for the device in use: the pad's words when player 1 has a pad, as the kit's fit
 * page does. It is drawn on the kit's panel, over the darkened game, as F2's other pages are.
 *   - At the start of a bundle (the launcher's RETRO_RECOMP_BUNDLE_START: the first game of a start the player made) it opens by
 *     itself once the window is open, on the last game played, which is the game running: Enter plays it (the screen closes),
 *     Enter on another switches; Esc and B ask « Quit? », whose No comes back to the covers. While it is open nothing else of the
 *     kit acts (rrhk_bundle_event: no F-key, no pad combination, no quick save over the player's; F4 and the window's close pass).
 *   - From F2, the « Switch game » tile (just before Restart): the running game marked « (playing) »; Enter on another switches,
 *     Enter on the running one, Esc and B come back to the tiles.
 * Left and Right (Up and Down too) stop at the first and the last game, as the arrows show. Enter and A act when they are let go,
 * not when pressed. A switch writes the chosen id to "<menu file>.choice" (staged, renamed into place) and ends the game by Quit's
 * Yes path, so its cartridge save and its last session are written as on Quit; the launcher starts the chosen game.
 *
 * The launcher (native/bundle/bundle_launcher.c) gives RETRO_RECOMP_BUNDLE (its menu file: "RRBUNDLE-MENU 1", the bundle's name,
 * then "<id>\t<title>" per game; the covers beside it, covers/<id>.bmp, which SDL reads), RETRO_RECOMP_BUNDLE_GAME (the running
 * game's id), RETRO_RECOMP_BUNDLE_LAUNCHER (its process id) and, after a switch, RETRO_RECOMP_BUNDLE_RAISE.
 *
 * The window after a switch: on Windows a process the player did not just use may not take the foreground, and a right given to
 * another process is lost at the player's next input that is not its own. So the choice is made when Enter or A is let go (its
 * key-up is then behind it); the game the player leaves hands the right to the launcher (AllowSetForegroundWindow) at the choice
 * and again just before its window closes (rrhk_bundle_close: the session's save may take a moment), the launcher hands it to the
 * new game once it can be given, and the new game raises its window once it is shown (rrhk_bundle_raise). Each refusal is logged. On Linux the new game
 * raises its window once too; a compositor or window manager that prevents focus stealing may still keep it behind (no activation
 * token is passed yet: docs/BUNDLES.md).
 *
 * Without the variables, with a menu file that does not read (one line in the game's log), with fewer than two games, in a
 * multiplayer session, in a hidden-window test run or an unattended run of the converter, nothing of this is offered: a single
 * executable never shows it, and a conversion's runs never read a player's file. */
#include "hostkit/hostkit_home.h"          /* rr_home_test_run */

#define RRHK_BUNDLE_GAMES 256
#define BUNDLE_DOTS_MOST 10                /* past this many games, a counter instead of the dots */

static struct {
    int state;                             /* 0 not read yet, 1 offered, -1 none */
    int count, current, row;
    bool start_mode, start_done, raised;
    bool pressed;                          /* Enter or A is down on this row: the screen acts when it is let go (review S1) */
    bool switching;                        /* a game was chosen: this run ends, and hands the foreground on as its window closes */
    bool failed;                           /* the choice could not be written: said on the screen, which stays (review S3) */
    char ids[RRHK_BUNDLE_GAMES][65];
    char titles[RRHK_BUNDLE_GAMES][64];    /* what the menu draws: ASCII, accents dropped (rr_menu_ascii_text) */
    char name[64];
    wchar_t menu[32768];
    SDL_Renderer *renderer;                /* the textures below belong to it */
    SDL_Texture *covers[RRHK_BUNDLE_GAMES];
    int cover_w[RRHK_BUNDLE_GAMES], cover_h[RRHK_BUNDLE_GAMES];
    bool cover_tried[RRHK_BUNDLE_GAMES];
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
/* A one-time request of the launcher (START, RAISE): read once, then taken out of this process's environment, so that a game that
 * starts itself again (a machine changing mode) does not take it for its own. */
static bool bundle_take_flag(const char *name) {
    const char *v = getenv(name);
    const bool on = v && v[0] == '1';
#ifdef _WIN32
    if (v) _putenv_s(name, "");
#else
    if (v) unsetenv(name);
#endif
    return on;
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
        if (number == 2) { rr_menu_ascii_text(line, bundle.name, sizeof bundle.name); continue; }
        char *tab = strchr(line, '\t');
        if (!tab || tab - line != 64 || bundle.count == RRHK_BUNDLE_GAMES) { bundle.count = 0; break; }
        *tab = 0;
        memcpy(bundle.ids[bundle.count], line, 65);
        rr_menu_ascii_text(tab + 1, bundle.titles[bundle.count], sizeof bundle.titles[0]);
        if (!bundle.titles[bundle.count][0]) snprintf(bundle.titles[bundle.count], sizeof bundle.titles[0], "%d", bundle.count + 1);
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

/* Offered: a bundle's game, not in a match, a hidden-window test run or an unattended run. */
bool rrhk_bundle_offered(void) {
    const RrhkMachine *m = rrhk.machine;
    return !rrhk_session_active() && !rr_home_test_run() && !(m && m->unattended && m->unattended()) && bundle_load();
}

static void bundle_open(bool start) {
    bundle.row = bundle.current;
    bundle.start_mode = start;
    bundle.pressed = bundle.failed = false;
    rrhk.menu = RRHK_MENU_BUNDLE; rrhk.parent_menu = 0;
}

/* The screen of covers at a bundle's start, on the last game played (the running one): once, when the window is open. */
void rrhk_bundle_open_start(void) {
    if (bundle.start_done) return;
    bundle.start_done = true;
    if (bundle_take_flag("RETRO_RECOMP_BUNDLE_START") && rrhk_bundle_offered()) bundle_open(true);
}

/* After a switch the new game's window comes to the front once it is shown (this process was given the right on Windows). */
void rrhk_bundle_raise(SDL_Window *window) {
    if (bundle.raised || !window) return;
    bundle.raised = true;
    const RrhkMachine *m = rrhk.machine;
    if (!bundle_take_flag("RETRO_RECOMP_BUNDLE_RAISE") || rr_home_test_run() || (m && m->unattended && m->unattended()) ||
            !bundle_load())
        return;
    SDL_RaiseWindow(window);
    fprintf(stderr, "[host] bundle: the window of the game switched to is raised\n");
}

/* Esc and B: at the start, « Quit? » (its No comes back to the covers: rrhk_quit_ask keeps this menu as its parent); from F2,
 * back to the tiles (rrhk_close_menu). */
bool rrhk_bundle_closing_asks_quit(void) { return bundle.start_mode; }
/* The screen opened at the start is up, or « Quit? » asked from it: nothing else of the kit may act (review B1, B1b). */
bool rrhk_bundle_start_open(void) {
    return bundle.state > 0 && bundle.start_mode &&
           (rrhk.menu == RRHK_MENU_BUNDLE || (rrhk.menu == RRHK_MENU_QUIT && rrhk.parent_menu == RRHK_MENU_BUNDLE));
}

/* Windows: this game still has the foreground: the launcher may take it on and hand it to the next game. A refusal is logged. */
static void bundle_hand_foreground(const char *when) {
#ifdef _WIN32
    const char *launcher = getenv("RETRO_RECOMP_BUNDLE_LAUNCHER");
    const unsigned long pid = launcher ? strtoul(launcher, NULL, 10) : 0;
    if (pid && !AllowSetForegroundWindow((DWORD)pid))
        fprintf(stderr, "[host] bundle: the foreground was not handed to the launcher %s (error %lu)\n", when,
                (unsigned long)GetLastError());
#else
    (void)when;
#endif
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
    bundle.switching = true;
    bundle_hand_foreground("at the choice");
    fprintf(stderr, "[host] bundle: switching to game %d of %d\n", index + 1, bundle.count);
    return true;
}

/* Enter or A let go on the selected game: play it (at the start), come back to the tiles (from F2), or switch. true when the game
 * is to end, as rrhk_quit_key's Yes. A choice that cannot be written stays on the screen and says so (review S3). */
static bool bundle_act(void) {
    if (bundle.row == bundle.current) {
        if (bundle.start_mode) { bundle.start_mode = false; rrhk.menu = 0; rrhk.parent_menu = 0; rrhk_start_plates_again(); }   /* play it */
        else rrhk_close_menu();
        return false;
    }
    if (!bundle_choose(bundle.row)) { bundle.failed = true; return false; }
    bundle.start_mode = false;
    rrhk.menu = 0; rrhk.parent_menu = 0;
    return true;
}

/* A key on the screen (from the F2 tiles' own handling, which maps the pad there too): the moves only; Enter acts when let go. */
bool rrhk_bundle_key(SDL_Scancode key) {
    if (bundle.state <= 0) { rrhk_close_menu(); return false; }
    const int count = bundle.count, before = bundle.row;
    if (key == SDL_SCANCODE_LEFT || key == SDL_SCANCODE_UP) bundle.row = bundle.row > 0 ? bundle.row - 1 : 0;
    else if (key == SDL_SCANCODE_RIGHT || key == SDL_SCANCODE_DOWN) bundle.row = bundle.row + 1 < count ? bundle.row + 1 : count - 1;
    else if (key == SDL_SCANCODE_PAGEUP) bundle.row = bundle.row >= 5 ? bundle.row - 5 : 0;
    else if (key == SDL_SCANCODE_PAGEDOWN) bundle.row = bundle.row + 5 < count ? bundle.row + 5 : count - 1;
    else if (key == SDL_SCANCODE_HOME) bundle.row = 0;
    else if (key == SDL_SCANCODE_END) bundle.row = count - 1;
    if (bundle.row != before) { bundle.pressed = false; bundle.failed = false; }
    return false;
}

/* Every event while the screen is up, before the rest of the kit reads it (rrhk_poll_events). true: it was the screen's.
 *   - At the start nothing else acts (review B1): only the screen's keys and buttons, F4 (the display) and what is not input (the
 *     window's close, devices) go on; F1, F2, F8, F9, the pad's Guide, its combinations and the machine's keys are dropped. The
 *     same holds under « Quit? » asked from there, whose own keys and buttons only go on to it (B1b).
 *   - From F2 the kit's function keys go on, as on its other pages.
 * Enter and A act when let go (review S1: the key-up is behind the choice, so it cannot take the foreground right away).
 * Every real press and release the screen takes is shown to the combinations (rrhk_options_observe), never the kit's own repeats
 * (`ours`): a key, trigger or button let go here is not left held in the game (review N1). The system's key repeats are dropped:
 * a held direction repeats at the kit's pace, as on its other pages (N2). */
/* « Quit? » asked from the start screen (review B1b): only the question's own keys and buttons (the arrows, Enter, Esc; the D-pad, A,
 * B), F4 and what is not input go on to it; the rest is shown to the combinations (never the kit's own repeats) and dropped. */
static bool bundle_quit_event(const SDL_Event *event, bool ours) {
    if (event->type == SDL_KEYDOWN) {
        const SDL_Scancode code = event->key.keysym.scancode;
        if (code == SDL_SCANCODE_F4 || (!event->key.repeat && (code == SDL_SCANCODE_LEFT || code == SDL_SCANCODE_RIGHT ||
                code == SDL_SCANCODE_UP || code == SDL_SCANCODE_DOWN || code == SDL_SCANCODE_RETURN ||
                code == SDL_SCANCODE_KP_ENTER || code == SDL_SCANCODE_ESCAPE)))
            return false;
    } else if (event->type == SDL_KEYUP) {
        return false;                      /* a release acts on nothing here; the kit sees it as ever */
    } else if (event->type == SDL_CONTROLLERBUTTONDOWN || event->type == SDL_CONTROLLERBUTTONUP) {
        const int b = event->cbutton.button;
        if (b == SDL_CONTROLLER_BUTTON_A || b == SDL_CONTROLLER_BUTTON_B || b == SDL_CONTROLLER_BUTTON_DPAD_UP ||
                b == SDL_CONTROLLER_BUTTON_DPAD_DOWN || b == SDL_CONTROLLER_BUTTON_DPAD_LEFT || b == SDL_CONTROLLER_BUTTON_DPAD_RIGHT)
            return false;
    } else if (!(event->type == SDL_CONTROLLERAXISMOTION || event->type == SDL_TEXTINPUT || event->type == SDL_TEXTEDITING ||
                 event->type == SDL_MOUSEBUTTONDOWN || event->type == SDL_MOUSEBUTTONUP || event->type == SDL_MOUSEWHEEL ||
                 event->type == SDL_JOYBUTTONDOWN || event->type == SDL_JOYBUTTONUP || event->type == SDL_JOYAXISMOTION ||
                 event->type == SDL_JOYHATMOTION || event->type >= SDL_USEREVENT)) {
        return false;                      /* the window, devices, sound: as always */
    }
    if (!ours && (event->type == SDL_KEYDOWN || event->type == SDL_CONTROLLERBUTTONDOWN || event->type == SDL_CONTROLLERBUTTONUP ||
                  event->type == SDL_CONTROLLERAXISMOTION))
        rrhk_options_observe(event);
    return true;
}

bool rrhk_bundle_event(const SDL_Event *event, bool ours, bool *running) {
    if (rrhk.menu == RRHK_MENU_QUIT && rrhk_bundle_start_open()) return bundle_quit_event(event, ours);
    if (rrhk.menu != RRHK_MENU_BUNDLE) return false;
    if (bundle.state <= 0) { rrhk_close_menu(); return true; }
    const bool start = bundle.start_mode;
    if (event->type == SDL_KEYDOWN) {
        const SDL_Scancode code = event->key.keysym.scancode;
        if (code == SDL_SCANCODE_F4) return false;                                      /* the display, as everywhere */
        if (!start && code >= SDL_SCANCODE_F1 && code <= SDL_SCANCODE_F12) return false;   /* from F2: the kit's keys */
    }
    if (!ours && (event->type == SDL_KEYDOWN || event->type == SDL_KEYUP || event->type == SDL_CONTROLLERBUTTONDOWN ||
                  event->type == SDL_CONTROLLERBUTTONUP || event->type == SDL_CONTROLLERAXISMOTION))
        rrhk_options_observe(event);
    int key = -1;                          /* the screen's own key, from the keyboard or the pad */
    bool down = false, up = false;
    if (event->type == SDL_KEYDOWN) {
        if (event->key.repeat) return true;
        key = event->key.keysym.scancode; down = true;
    } else if (event->type == SDL_KEYUP) {
        key = event->key.keysym.scancode; up = true;
    } else if (event->type == SDL_CONTROLLERBUTTONDOWN || event->type == SDL_CONTROLLERBUTTONUP) {
        const int b = event->cbutton.button;
        key = b == SDL_CONTROLLER_BUTTON_DPAD_UP ? SDL_SCANCODE_UP : b == SDL_CONTROLLER_BUTTON_DPAD_DOWN ? SDL_SCANCODE_DOWN :
              b == SDL_CONTROLLER_BUTTON_DPAD_LEFT ? SDL_SCANCODE_LEFT : b == SDL_CONTROLLER_BUTTON_DPAD_RIGHT ? SDL_SCANCODE_RIGHT :
              b == SDL_CONTROLLER_BUTTON_A ? SDL_SCANCODE_RETURN : b == SDL_CONTROLLER_BUTTON_B ? SDL_SCANCODE_ESCAPE : -1;
        down = event->type == SDL_CONTROLLERBUTTONDOWN; up = !down;
    } else if (event->type == SDL_TEXTINPUT || event->type == SDL_TEXTEDITING || event->type == SDL_MOUSEBUTTONDOWN ||
               event->type == SDL_MOUSEBUTTONUP || event->type == SDL_MOUSEWHEEL || event->type == SDL_JOYBUTTONDOWN ||
               event->type == SDL_JOYBUTTONUP || event->type == SDL_CONTROLLERAXISMOTION || event->type == SDL_JOYAXISMOTION ||
               event->type == SDL_JOYHATMOTION || event->type >= SDL_USEREVENT) {
        return true;                       /* input of nothing on this screen, and the kit's own host actions */
    } else {
        return false;                      /* the window, devices, sound: as always */
    }
    const bool enter = key == SDL_SCANCODE_RETURN || key == SDL_SCANCODE_KP_ENTER;
    if (down && enter) { bundle.pressed = true; return true; }
    if (up && enter) {
        if (!bundle.pressed) return true;  /* a press that began before the screen (or was cancelled by a move) does nothing */
        bundle.pressed = false;
        if (bundle_act()) *running = false;
        return true;
    }
    if (down && key == SDL_SCANCODE_ESCAPE) { bundle.pressed = false; rrhk_close_menu(); return true; }
    if (down && key >= 0) rrhk_bundle_key((SDL_Scancode)key);
    return true;
}

/* The run ends: the covers' textures go with the renderer (review M1), and a game that was left for another hands the foreground
 * on once more, its window still up (whatever the player pressed while its session was saved). */
void rrhk_bundle_close(void) {
    for (int i = 0; i < RRHK_BUNDLE_GAMES; ++i) if (bundle.covers[i]) SDL_DestroyTexture(bundle.covers[i]);
    memset(bundle.covers, 0, sizeof bundle.covers);
    memset(bundle.cover_tried, 0, sizeof bundle.cover_tried);
    bundle.renderer = NULL;
    if (bundle.switching) bundle_hand_foreground("as its window closes");
}

/* ---- drawing ---- */
/* The covers, read once per renderer (covers/<id>.bmp beside the menu file); a cover that does not read is drawn as a label. */
static SDL_Texture *bundle_cover(SDL_Renderer *ren, int index) {
    if (ren != bundle.renderer) {          /* another renderer: rrhk_bundle_close dropped the old one's textures with it */
        memset(bundle.covers, 0, sizeof bundle.covers);
        memset(bundle.cover_tried, 0, sizeof bundle.cover_tried);
        bundle.renderer = ren;
    }
    if (bundle.cover_tried[index]) return bundle.covers[index];
    bundle.cover_tried[index] = true;
    static wchar_t path[32768];
    static char utf8[32768];
    wchar_t *slash = NULL;
    if (rr_wide_copy(path, 32768, bundle.menu)) return NULL;
    for (wchar_t *p = path; *p; ++p) if (*p == L'\\' || *p == L'/') slash = p;
    if (!slash) return NULL;
    slash[1] = 0;
    wchar_t tail[96];
    for (int i = 0; i < 64; ++i) tail[i] = (wchar_t)(unsigned char)bundle.ids[index][i];
    tail[64] = 0;
    if (rr_wide_append(path, 32768, L"covers" RR_SLASH_W) || rr_wide_append(path, 32768, tail) ||
            rr_wide_append(path, 32768, L".bmp") || !rr_to_utf8(path, utf8, sizeof utf8))
        return NULL;
    SDL_Surface *surface = SDL_LoadBMP(utf8);
    if (!surface) return NULL;
    bundle.cover_w[index] = surface->w; bundle.cover_h[index] = surface->h;
    bundle.covers[index] = SDL_CreateTextureFromSurface(ren, surface);
    if (bundle.covers[index]) SDL_SetTextureScaleMode(bundle.covers[index], SDL_ScaleModeLinear);   /* a picture: smooth (review S5) */
    SDL_FreeSurface(surface);
    return bundle.covers[index];
}

/* `text` cut to `available` units with "..." (the kit's own text shrinks instead). */
static void bundle_fit(char *out, size_t cap, const char *text, int available) {
    snprintf(out, cap, "%s", text);
    if (rr_menu_text_width(out) <= available) return;
    size_t n = strlen(out);
    while (n > 0) {
        out[--n] = 0;
        char tried[96];
        snprintf(tried, sizeof tried, "%s...", out);
        if (rr_menu_text_width(tried) <= available) { snprintf(out, cap, "%s", tried); return; }
    }
}

/* A game without a cover: the machine's name on a plate, the title under it in up to four lines. */
static void bundle_label(SDL_Renderer *ren, int ox, int oy, int unit, int x, int y, int w, int h, int index, bool dim) {
    const int shade = dim ? 2 : 1;
    rr_menu_box(ren, ox, oy, unit, x, y, w, h, 46 / shade, 38 / shade, 20 / shade, 255);
    rr_menu_box(ren, ox, oy, unit, x + 1, y + 1, w - 2, h - 2, 30 / shade, 27 / shade, 20 / shade, 255);
    rr_menu_box(ren, ox, oy, unit, x + 3, y + 3, w - 6, 11, 46 / shade, 38 / shade, 20 / shade, 255);
    char plate[40];
    bundle_fit(plate, sizeof plate, rrhk.machine && rrhk.machine->console_name ? rrhk.machine->console_name : "", w - 8);
    const int pw = rr_menu_text_width(plate);
    rr_menu_text_plain(ren, ox, oy, unit, x + (w - pw) / 2, y + 4, w - 8, plate, 196 / shade, 160 / shade, 72 / shade);
    char lines[4][64], line[64] = "";
    int count = 0;
    const char *s = bundle.titles[index];
    while (*s && count < 4) {
        char word[64];
        size_t n = 0;
        while (*s == ' ') ++s;
        while (*s && *s != ' ' && n < sizeof word - 1) word[n++] = *s++;
        word[n] = 0;
        if (!n) break;
        char joined[130];
        snprintf(joined, sizeof joined, "%s%s%s", line, line[0] ? " " : "", word);
        if (rr_menu_text_width(joined) <= w - 6) snprintf(line, sizeof line, "%s", joined);
        else {
            if (line[0]) snprintf(lines[count++], 64, "%s", line);
            bundle_fit(line, sizeof line, word, w - 6);
        }
    }
    if (line[0] && count < 4) snprintf(lines[count++], 64, "%s", line);
    const int top = y + 16 + (h - 18 - count * 10) / 2;
    for (int i = 0; i < count; ++i) {
        const int lw = rr_menu_text_width(lines[i]);
        rr_menu_text_plain(ren, ox, oy, unit, x + (w - lw) / 2, top + i * 10, w - 6, lines[i], 239 / shade, 198 / shade, 79 / shade);
    }
}

static void bundle_card(SDL_Renderer *ren, int ox, int oy, int unit, int x, int y, int w, int h, int index, bool selected) {
    if (selected) {
        rr_menu_box(ren, ox, oy, unit, x - 2, y - 2, w + 4, h + 4, RR_MENU_GOLD, 255);
        rr_menu_box(ren, ox, oy, unit, x - 1, y - 1, w + 2, h + 2, RR_MENU_ACCENT, 255);
    }
    SDL_Texture *cover = bundle_cover(ren, index);
    if (!cover) { bundle_label(ren, ox, oy, unit, x, y, w, h, index, !selected); return; }
    rr_menu_box(ren, ox, oy, unit, x, y, w, h, 30, 27, 20, 255);
    /* its own proportions, fitted in the card */
    const double fit = SDL_min((double)(w * unit) / bundle.cover_w[index], (double)(h * unit) / bundle.cover_h[index]);
    const int dw = (int)(bundle.cover_w[index] * fit), dh = (int)(bundle.cover_h[index] * fit);
    SDL_Rect dest = {ox + x * unit + (w * unit - dw) / 2, oy + y * unit + (h * unit - dh) / 2, dw, dh};
    const Uint8 light = selected ? 255 : 120;
    SDL_SetTextureColorMod(cover, light, light, light);
    SDL_RenderCopy(ren, cover, NULL, &dest);
}

static void bundle_draw(SDL_Renderer *ren, int ox, int oy, int unit) {
    if (bundle.state <= 0) return;
    rr_menu_begin_panel(ren, ox, oy, unit);
    /* the title: the bundle's name at the start, « Switch game » from F2; under it the number of games, or the bundle's name */
    char title[64], under[64];
    snprintf(title, sizeof title, "%s", bundle.start_mode && bundle.name[0] ? bundle.name : rr_tr("Switch game"));
    if (bundle.start_mode) snprintf(under, sizeof under, rr_tr("%d games"), bundle.count);
    else snprintf(under, sizeof under, "%s", bundle.name);
    const int big = rr_menu_block_width(title, 2), small = rr_menu_block_width(title, 1);
    if (big <= 228) rr_menu_block(ren, ox, oy, unit, 128 - big / 2, 12, 2, title, RR_MENU_GOLD);
    else if (small <= 228) rr_menu_block(ren, ox, oy, unit, 128 - small / 2, 15, 1, title, RR_MENU_GOLD);
    else {
        char cut[64];
        bundle_fit(cut, sizeof cut, title, 228);
        rr_menu_text_plain(ren, ox, oy, unit, 128 - rr_menu_text_width(cut) / 2, 14, 228, cut, RR_MENU_GOLD);
    }
    const int uw = rr_menu_text_width(under);
    rr_menu_text_plain(ren, ox, oy, unit, 128 - (uw < 228 ? uw : 228) / 2, 27, 228, under, RR_MENU_HINT);
    /* the row of covers: the selected one large in the middle, its neighbours smaller, cut short of the arrows */
    enum { BW = 58, BH = 81, SW = 42, SH = 58, GAP = 6, TOP = 39, LEFT_EDGE = 18, RIGHT_EDGE = 238 };
    SDL_Rect before, clip = {ox + LEFT_EDGE * unit, oy, (RIGHT_EDGE - LEFT_EDGE) * unit, 192 * unit};
    const SDL_bool clipped = SDL_RenderIsClipEnabled(ren);
    SDL_RenderGetClipRect(ren, &before);
    SDL_RenderSetClipRect(ren, &clip);
    for (int side = 3; side >= 1; --side)
        for (int sign = -1; sign <= 1; sign += 2) {
            const int index = bundle.row + sign * side;
            if (index < 0 || index >= bundle.count) continue;
            const int x = sign < 0 ? 128 - BW / 2 - GAP - SW - (side - 1) * (SW + GAP) : 128 + BW / 2 + GAP + (side - 1) * (SW + GAP);
            if (x + SW <= LEFT_EDGE || x >= RIGHT_EDGE) continue;
            rr_menu_hot(ox, oy, unit, x, TOP + (BH - SH) / 2, SW + GAP, SH, &bundle.row, index, 0);
            bundle_card(ren, ox, oy, unit, x, TOP + (BH - SH) / 2, SW, SH, index, false);
        }
    bundle_card(ren, ox, oy, unit, 128 - BW / 2, TOP, BW, BH, bundle.row, true);
    rr_menu_hot(ox, oy, unit, 128 - BW / 2, TOP, BW, BH, &bundle.row, bundle.row, SDL_SCANCODE_RETURN);
    SDL_RenderSetClipRect(ren, clipped ? &before : NULL);
    if (bundle.row > 0) rr_menu_text_plain(ren, ox, oy, unit, 9, TOP + BH / 2 - 5, 8, "<", RR_MENU_ACCENT);
    if (bundle.row < bundle.count - 1) rr_menu_text_plain(ren, ox, oy, unit, 242, TOP + BH / 2 - 5, 8, ">", RR_MENU_ACCENT);
    /* the name under the covers, and where this game stands */
    char name[96];
    bundle_fit(name, sizeof name, bundle.titles[bundle.row], 228);
    rr_menu_text_plain(ren, ox, oy, unit, 128 - rr_menu_text_width(name) / 2, TOP + BH + 5, 228, name, RR_MENU_ACCENT);
    if (bundle.failed) {                   /* the choice could not be written: said here, the screen stays (notices are not drawn over a menu) */
        char said[96];
        bundle_fit(said, sizeof said, rr_tr("The game could not be switched"), 228);
        rr_menu_text_plain(ren, ox, oy, unit, 128 - rr_menu_text_width(said) / 2, TOP + BH + 16, 228, said, RR_MENU_ACCENT);
    } else if (bundle.row == bundle.current) {
        const char *tag = rr_tr(bundle.start_mode ? "Last played" : "(playing)");
        rr_menu_text_plain(ren, ox, oy, unit, 128 - rr_menu_text_width(tag) / 2, TOP + BH + 16, 228, tag, RR_MENU_HINT);
    }
    const int marks = TOP + BH + 29;
    if (bundle.count <= BUNDLE_DOTS_MOST) {
        for (int i = 0; i < bundle.count; ++i) {
            const int x = 128 - bundle.count * 4 + i * 8 + 2;
            if (i == bundle.row) rr_menu_box(ren, ox, oy, unit, x, marks, 4, 2, RR_MENU_ACCENT, 255);
            else rr_menu_box(ren, ox, oy, unit, x, marks, 4, 2, RR_MENU_SHADE, 255);
        }
    } else {
        char counter[24];
        snprintf(counter, sizeof counter, "%d / %d", bundle.row + 1, bundle.count);
        rr_menu_text_plain(ren, ox, oy, unit, 128 - rr_menu_text_width(counter) / 2, marks - 4, 228, counter, RR_MENU_HINT);
    }
    rr_menu_box(ren, ox, oy, unit, 14, 160, 228, 1, RR_MENU_SHADE, 255);
    const bool pad = rrhk.pads[0] != NULL;
    const char *keys = bundle.start_mode ? (pad ? "D-pad: choose | A: play | B: quit" : "Left/Right: choose | Enter: play | Esc: quit")
                                         : (pad ? "D-pad: choose | A: switch | B: back" : "Left/Right: choose | Enter: switch | Esc: back");
    rr_menu_hints(ren, ox, oy, unit, 14, RR_MENU_LAST_LINE - 6, 228, keys, RR_MENU_HINT);
    rr_menu_end(ren);
}
