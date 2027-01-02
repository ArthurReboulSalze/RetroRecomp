/* The Game & Watch player: one console, drawn whole, in a window of its own shape. MIT, Retro-Recomp.
 *
 * The mouse holds the body to move it, presses the drawn buttons, turns its wheel to change the size, and opens the menu with its right button.
 * The keyboard and a controller play too. The game goes on when the window loses the focus (these consoles are clocks as well); the menu stops it.
 * Its files: datas/games/<name>-<id>/console.ini (place, size, sound, scores); the language is the common one of datas/Retro-Recomp.ini.
 *
 * A checked run has no window, no sound and a fixed clock, and writes no setting:
 *     Game.exe --headless --frames N [--script FILE] --report FILE
 * Each script line is "<frame> key <player> <key> <0|1>", "<frame> mouse <x> <y> <0|1>" (a place on the body), "<frame> menu <page>",
 * "<frame> size <percent>", "<frame> language <n>", "<frame> shot <file.bmp>"; "<frame> board <scancode> <0|1>", "<frame> pad <button> <0|1>" and
 * "<frame> axis <axis> <value>" go the way of a real keyboard and controller (SDL's numbers). */
#include <SDL.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "embedded_resources.h"
#include "gw_game.h"                        /* written by the converter: GW_TITLE, GW_NAME, GW_IDENTITY */
#include "gw_player.h"
#include "hostkit/words/gamewatch.inc"     /* its own menu words (rr_words_add) */
#include "hostkit_home.h"
#include "platform_io.h"
#include "retro_menu.h"

#if defined(__ANDROID__) && !defined(GW_PHONE)
#define GW_PHONE 1                          /* the whole screen of a phone in the place of the small window: gw_phone.inc */
#endif
#define FRAME (1.0 / 60)
enum { SIZE_LEAST = 30, SIZE_MOST = 400, SIZE_STEP = 10 };
enum { PAGE_NONE, PAGE_MENU, PAGE_KEYS };
enum { ROW_SIZE, ROW_TOP, ROW_SOUND, ROW_KEYS, ROW_LANGUAGE, ROW_RESTART, ROW_QUIT, ROWS };

static GwGame game;
static GwPicture console;
static int headless, quit, size = 100, on_top, volume = 100;
static int page, row;
static int body_x, body_y, canvas_w, canvas_h;              /* the body inside the canvas */
#ifdef GW_PHONE
static int see_through;
#else
static int hover = -1, dragging, drag_x, drag_y, place_x, place_y;      /* place: the body on the desktop */
#endif
static uint32_t *canvas;
static size_t canvas_room;
static wchar_t settings_file[32768], common_file[32768];

/* A run nobody looks at: a checked one, a test's, or one whose SDL was given a screen that is not there (`play --headless`). It never opens a box: no
 * one would answer it, and Windows shows it whatever SDL's screen is. What it has to say goes to its output. */
static int nobody_looks(void) {
    const char *screen = SDL_getenv("SDL_VIDEODRIVER");
    return headless || rr_home_test_run() || (screen && (!strcmp(screen, "offscreen") || !strcmp(screen, "dummy")));
}

/* --- a script that does not end ------------------------------------------------------------------------------------------------- */

/* The engine counts Lua's instructions; a single one can still be endless work in C (a pattern in string.find), which nothing there stops. So each
 * piece of the script's work is numbered, and a second thread ends the program when the same one lasts. It counts its own turns, not the clock: a PC
 * that slept meanwhile has not run anything. What the game saved is in its file already. */
enum { WATCH_PAUSE = 250, WATCH_TURNS = 40 };
static SDL_atomic_t at_work;                /* the number of the work under way, 0 for none */
static const char *report_file;

static void work(int begins) {
    static int number;
    if (begins) number = number % 1000000 + 1;
    SDL_AtomicSet(&at_work, begins ? number : 0);
}

static int SDLCALL watch(void *nothing) {
    static const char *const text = "the game's script does not end";
    int last = 0, turns = 0;
    (void)nothing;
    while (turns < WATCH_TURNS) {
        SDL_Delay(WATCH_PAUSE);
        const int now = SDL_AtomicGet(&at_work);
        turns = now && now == last ? turns + 1 : 0;
        last = now;
    }
    fprintf(stderr, "%s\n", text);
    FILE *out = report_file ? fopen(report_file, "w") : NULL;
    if (out) { fprintf(out, "{\"ok\": false, \"error\": \"%s\"}\n", text); fclose(out); }
    if (!nobody_looks()) SDL_ShowSimpleMessageBox(SDL_MESSAGEBOX_ERROR, GW_TITLE, rr_tr("The game's script does not end. The game is closed."), NULL);
    _Exit(3);
    return 0;
}
static void start_watch(void) { SDL_Thread *thread = SDL_CreateThread(watch, "watch", NULL); if (thread) SDL_DetachThread(thread); }

static int changed = 1, redrawn;            /* the window wants a picture; the console was drawn again outside its frame */

static int control_at(int x, int y) {       /* an older game answers this one with its script, which may take the picture away: it is drawn again */
    work(1);
    const int found = gw_engine_control_at(x, y);
    if (gw_picture_draw(&console)) redrawn = changed = 1;
    work(0);
    return found;
}

/* --- files --------------------------------------------------------------------------------------------------------------------- */

static size_t home_length;

static int make_folders(void) {             /* datas, datas/games, datas/games/<name>-<id> */
    wchar_t path[32768];
    rr_wide_copy(path, 32768, settings_file);
    for (wchar_t *at = wcschr(path + home_length + 1, RR_SLASH_W[0]); at; at = wcschr(at + 1, RR_SLASH_W[0])) {
        *at = 0;
        if (!rr_mkdir(path)) return 0;
        *at = RR_SLASH_W[0];
    }
    return 1;
}

static void find_files(void) {
    wchar_t home[32768], tail[1024];
    settings_file[0] = common_file[0] = 0;
    if (headless || rr_home_test_run() || !rr_home_directory(home, 32768)) return;
    home_length = wcslen(home);
    if (home_length && home[home_length - 1] == RR_SLASH_W[0]) home[--home_length] = 0;
    if (!rr_from_utf8(RR_SLASH "datas" RR_SLASH "games" RR_SLASH GW_NAME "-", tail, 1024)) return;
    wchar_t id[16];
    for (int i = 0; i < 12; ++i) id[i] = (wchar_t)GW_IDENTITY[i];
    id[12] = 0;
    if (rr_wide_copy(settings_file, 32768, home) || rr_wide_append(settings_file, 32768, tail) || rr_wide_append(settings_file, 32768, id) ||
        rr_wide_append(settings_file, 32768, RR_SLASH_W L"console.ini")) settings_file[0] = 0;
    if (rr_wide_copy(common_file, 32768, home) || rr_wide_append(common_file, 32768, RR_SLASH_W L"datas" RR_SLASH_W L"Retro-Recomp.ini")) common_file[0] = 0;
}

static void save_text(const wchar_t *section, const wchar_t *key, const wchar_t *value) {
    static int ready = -1;
    if (!settings_file[0]) return;
    if (ready < 0) ready = make_folders();
    if (ready) rr_ini_set(section, key, value, settings_file);
}
static void save_number(const wchar_t *section, const wchar_t *key, int value) {
    wchar_t text[16];
    swprintf(text, 16, L"%d", value);
    save_text(section, key, text);
}

/* The game's own values (scores, modes). In the file: a letter for the kind, then the value, its rare signs as %XX. */
typedef struct { char key[64], value[128]; int type; } Stored;
static Stored stored[64];
static int stored_count;

static Stored *stored_at(const char *key) {
    for (int i = 0; i < stored_count; ++i) if (!strcmp(stored[i].key, key)) return &stored[i];
    return NULL;
}
static int plain_key(const char *key, wchar_t *out, size_t cap) {
    size_t n = 0;
    for (; key[n]; ++n) {
        const char c = key[n];
        if (n + 1 >= cap || !((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_' || c == '.' || c == '-' || c == ' ')) return 0;
        out[n] = (wchar_t)c;
    }
    out[n] = 0;
    return n > 0;
}
const char *gw_store_read(const char *key, int *type) {
    Stored *known = stored_at(key);
    if (!known) {
        wchar_t name[64], text[400];
        if (stored_count == 64 || strlen(key) >= sizeof known->key || !settings_file[0] || !plain_key(key, name, 64)) return NULL;
        rr_ini_get(L"Scores", name, L"", text, 400, settings_file);
        const int kind = text[0] == L'b' ? 1 : text[0] == L'n' ? 2 : text[0] == L's' ? 3 : 0;      /* gwlua.h: GWLUA_BOOLEAN, NUMBER, STRING */
        if (!kind) return NULL;
        known = &stored[stored_count++];
        snprintf(known->key, sizeof known->key, "%s", key);
        known->type = kind;
        size_t n = 0;
        for (const wchar_t *at = text + 1; *at && n + 1 < sizeof known->value; ++at) {
            if (*at == L'%' && at[1] && at[2]) { wchar_t hex[3] = {at[1], at[2], 0}; known->value[n++] = (char)wcstoul(hex, NULL, 16); at += 2; }
            else known->value[n++] = (char)*at;
        }
        known->value[n] = 0;
    }
    *type = known->type;
    return known->value;
}
void gw_store_write(const char *key, const char *value, int type) {
    Stored *known = stored_at(key);
    if (strlen(key) >= sizeof known->key || strlen(value) >= sizeof known->value || type < 1 || type > 3) return;
    if (known && known->type == type && !strcmp(known->value, value)) return;
    if (!known) { if (stored_count == 64) return; known = &stored[stored_count++]; snprintf(known->key, sizeof known->key, "%s", key); }
    known->type = type;
    snprintf(known->value, sizeof known->value, "%s", value);
    wchar_t name[64], text[400];
    size_t n = 0;
    if (!plain_key(key, name, 64)) return;
    text[n++] = L"?bns"[type];
    for (const unsigned char *at = (const unsigned char *)value; *at; ++at) {
        if (*at <= ' ' || *at >= 127 || *at == '%' || *at == '"' || *at == '\'' || *at == ';') n += (size_t)swprintf(text + n, 400 - n, L"%%%02X", *at);
        else text[n++] = *at;
    }
    text[n] = 0;
    save_text(L"Scores", name, text);
}

/* --- the picture shown ----------------------------------------------------------------------------------------------------------- */

static int shown_w(void) { return SDL_max(1, console.width * size / 100); }
static int shown_h(void) { return SDL_max(1, console.height * size / 100); }

/* The keys follow the hands, by the buttons the game has:
 *   HANDS_ONE    a stick or a cross, and buttons: the arrows, and Space for the first button;
 *   HANDS_SIDES  a button at each end, the right one on the engine's A: the two arrows all the same;
 *   HANDS_PAIRS  two buttons one above the other for each hand (Egg's four corners, the two brothers): E and D, then the arrows or P and L.
 * A key is a place on the keyboard (SDL's scancode). Only the letters that are at that place on every AZERTY, QWERTY and QWERTZ keyboard are taken, so
 * that the page, the documents and the player name the same key (Arthur, 2 January 2027): no A, Q, W, Z, Y or M, no punctuation
 * (tests/test_gamewatch.py). */
enum { HANDS_ONE, HANDS_SIDES, HANDS_PAIRS };
static int hands(void) {
    const GwControl *list;
    const int count = gw_engine_controls(&list);
    unsigned used = 0;
    for (int i = 0; i < count; ++i) if (list[i].key[0] >= 0) used |= 1u << list[i].key[0];
    const unsigned up = 1u << GW_UP, down = 1u << GW_DOWN, left = 1u << GW_LEFT, right = 1u << GW_RIGHT, x = 1u << GW_X, b = 1u << GW_B, a = 1u << GW_A;
    if ((used & (up | down | x | b)) == (up | down | x | b) && !(used & (left | right))) return HANDS_PAIRS;
    return (used & left) && (used & a) && !(used & right) ? HANDS_SIDES : HANDS_ONE;
}
typedef struct { int code, player, key; } KeyPlace;
static const KeyPlace places_one[] = {      /* the first place of a key is the one the Keys page names */
    {SDL_SCANCODE_UP, 0, GW_UP}, {SDL_SCANCODE_DOWN, 0, GW_DOWN}, {SDL_SCANCODE_LEFT, 0, GW_LEFT}, {SDL_SCANCODE_RIGHT, 0, GW_RIGHT},
    {SDL_SCANCODE_X, 0, GW_A}, {SDL_SCANCODE_SPACE, 0, GW_B}, {SDL_SCANCODE_S, 0, GW_X}, {SDL_SCANCODE_D, 0, GW_Y},
    {SDL_SCANCODE_E, 0, GW_L1}, {SDL_SCANCODE_R, 0, GW_R1}, {SDL_SCANCODE_C, 0, GW_L2}, {SDL_SCANCODE_V, 0, GW_R2},
    {SDL_SCANCODE_I, 1, GW_UP}, {SDL_SCANCODE_K, 1, GW_DOWN}, {SDL_SCANCODE_J, 1, GW_LEFT}, {SDL_SCANCODE_L, 1, GW_RIGHT},
    {SDL_SCANCODE_O, 1, GW_A}, {SDL_SCANCODE_U, 1, GW_B}, {SDL_SCANCODE_P, 1, GW_X}, {SDL_SCANCODE_H, 1, GW_Y}};
static const KeyPlace places_sides[] = {
    {SDL_SCANCODE_LEFT, 0, GW_LEFT}, {SDL_SCANCODE_RIGHT, 0, GW_A}, {SDL_SCANCODE_X, 0, GW_A}, {SDL_SCANCODE_SPACE, 0, GW_B},
    {SDL_SCANCODE_S, 0, GW_X}, {SDL_SCANCODE_D, 0, GW_Y}};
static const KeyPlace places_pairs[] = {
    {SDL_SCANCODE_E, 0, GW_UP}, {SDL_SCANCODE_D, 0, GW_DOWN}, {SDL_SCANCODE_UP, 0, GW_X}, {SDL_SCANCODE_DOWN, 0, GW_B},
    {SDL_SCANCODE_P, 0, GW_X}, {SDL_SCANCODE_L, 0, GW_B}};
static const KeyPlace *key_places(size_t *count) {
    switch (hands()) {
    case HANDS_SIDES: *count = SDL_arraysize(places_sides); return places_sides;
    case HANDS_PAIRS: *count = SDL_arraysize(places_pairs); return places_pairs;
    default: *count = SDL_arraysize(places_one); return places_one;
    }
}
static const char *key_name(int player, int key) {
    size_t count;
    const KeyPlace *places = key_places(&count);
    for (size_t i = 0; i < count; ++i) if (places[i].player == (player & 1) && places[i].key == key) {
        const char *name = headless ? "" : SDL_GetKeyName(SDL_GetKeyFromScancode((SDL_Scancode)places[i].code));
        return name[0] ? name : SDL_GetScancodeName((SDL_Scancode)places[i].code);
    }
    return "";
}
static const char *pad_name(int key) {
    static const char *const names[GW_KEYS] = {"Up", "Down", "Left", "Right", "B", "A", "Y", "X", "L1", "R1", "L2", "R2"};
    return key == GW_A && hands() == HANDS_SIDES ? "Right" : names[key];
}
/* The buttons no key of the engine works: the digits, and the shoulder buttons of a controller. On every console Game A is the first and Game B the
 * second; the others follow as the game lists them, those of the clock and of the light last. */
static int keyless(int index) {             /* the index-th one's place in the list, -1 when there are fewer */
    static const char *const order[] = {"Game A", "Game B", NULL, "ACL", "Light", "Sound"};      /* NULL: every other one */
    const GwControl *list;
    const int count = gw_engine_controls(&list);
    for (size_t turn = 0; turn < SDL_arraysize(order); ++turn)
        for (int i = 0; i < count; ++i) {
            size_t mine = 2;
            for (size_t k = 0; k < SDL_arraysize(order); ++k) if (order[k] && !strcmp(list[i].label, order[k])) mine = k;
            if (mine == turn && list[i].key[0] < 0 && list[i].key[1] < 0 && list[i].w > 0 && !index--) return i;
        }
    return -1;
}

/* A phone's screen has no window to keep on top, and a size only where the console floats. */
static int row_absent(int which) {
#ifdef GW_PHONE
    return which == ROW_TOP || (which == ROW_SIZE && !see_through);
#else
    (void)which;
    return 0;
#endif
}
static int row_line(int which) { int line = 0; while (which-- > 0) line += !row_absent(which); return line; }

static void menu_row(SDL_Renderer *r, int ox, int oy, int unit, int index, int icon, const char *label, const char *value, int steps) {
    if (row_absent(index)) return;
    const int y = 32 + row_line(index) * 18, chosen = index == row;
    if (chosen) rr_menu_box(r, ox, oy, unit, 12, y - 4, 232, 17, RR_MENU_SELECT, 255);
    rr_menu_icon(r, ox, oy, unit, 18, y, icon, !chosen);
    rr_menu_text_fit(r, ox, oy, unit, 34, y, 104, label, RR_MENU_GOLD);
    if (!value) return;
    const int width = SDL_min(rr_menu_text_width(value), 76);
    rr_menu_text_plain(r, ox, oy, unit, 190 - width / 2, y, 76, value, RR_MENU_ACCENT);
    if (steps) { rr_menu_text_plain(r, ox, oy, unit, 140, y, 8, "<", RR_MENU_HINT); rr_menu_text_plain(r, ox, oy, unit, 233, y, 8, ">", RR_MENU_HINT); }
}

static int menu_unit(void) {
    SDL_Rect screen;
    if (headless || SDL_GetDisplayUsableBounds(0, &screen)) return 2;
    return SDL_clamp(screen.h / 500, 1, 6);
}
static int panel_x, panel_y, panel_unit;

static void draw_menu(void) {
    SDL_Surface *surface = SDL_CreateRGBSurfaceWithFormatFrom(canvas, canvas_w, canvas_h, 32, canvas_w * 4, SDL_PIXELFORMAT_ARGB8888);
    SDL_Renderer *r = surface ? SDL_CreateSoftwareRenderer(surface) : NULL;
    const int ox = panel_x, oy = panel_y, unit = panel_unit;
    if (r && rr_menu_init(r)) {
        char text[64];
        rr_menu_begin_panel(r, ox, oy, unit);
        if (page == PAGE_MENU) {
            rr_menu_header_compact(r, ox, oy, unit, "Menu", RR_ICON_OPTIONS_SMALL);
            snprintf(text, sizeof text, "%d %%", size);
            menu_row(r, ox, oy, unit, ROW_SIZE, RR_ICON_ROW_DISPLAY, "Size", text, 1);
            menu_row(r, ox, oy, unit, ROW_TOP, RR_ICON_ROW_UP, "Always on top", rr_tr(on_top ? "Yes" : "No"), 0);
            snprintf(text, sizeof text, "%d %%", volume);
            menu_row(r, ox, oy, unit, ROW_SOUND, RR_ICON_ROW_VOLUME, "Sound", text, 1);
            menu_row(r, ox, oy, unit, ROW_KEYS, RR_ICON_ROW_KEYBOARD, "Keys", NULL, 0);
            menu_row(r, ox, oy, unit, ROW_LANGUAGE, RR_ICON_ROW_LANGUAGE, "Language", rr_language_name(rr_language_get()), 1);
            menu_row(r, ox, oy, unit, ROW_RESTART, RR_ICON_ROW_RESTART, "Restart", NULL, 0);
            menu_row(r, ox, oy, unit, ROW_QUIT, RR_ICON_ROW_QUIT, "Quit", NULL, 0);
            if (!row_absent(ROW_SIZE)) rr_menu_text_fit(r, ox, oy, unit, 18, 168, 222, "Drag the console to move it", RR_MENU_HINT);
        } else {
            const GwControl *list;
            const int count = gw_engine_controls(&list);
            int line = 0;
            rr_menu_header_compact(r, ox, oy, unit, "Keys", RR_ICON_KEYBOARD_SMALL);
            rr_menu_text_fit(r, ox, oy, unit, 112, 30, 62, "Keyboard", RR_MENU_HINT);
            rr_menu_text_fit(r, ox, oy, unit, 180, 30, 62, "Gamepad", RR_MENU_HINT);
            for (int row_ = 0, digit = 0; row_ < 2 * count && line < 12; ++row_) {       /* first the digits' buttons in their order, then the others */
                const int i = row_ < count ? keyless(digit) : row_ - count;
                if (i < 0 || (row_ >= count && list[i].key[0] < 0 && list[i].key[1] < 0)) continue;
                const int player = list[i].key[0] < 0 && list[i].key[1] >= 0, key = list[i].key[player], y = 42 + line * 11;
                char own[8];
                rr_menu_text_fit(r, ox, oy, unit, 18, y, 90, list[i].label, RR_MENU_GOLD);
                if (key >= 0) {
                    rr_menu_text_fit(r, ox, oy, unit, 112, y, 62, key_name(player, key), RR_MENU_ACCENT);
                    rr_menu_text_fit(r, ox, oy, unit, 180, y, 62, player ? "" : pad_name(key), RR_MENU_ACCENT);
                } else {
                    static const char *const shoulders[] = {"L1", "R1", "L2", "R2"};
                    snprintf(own, sizeof own, "%d", ++digit);
                    rr_menu_text_plain(r, ox, oy, unit, 112, y, 62, own, RR_MENU_ACCENT);
                    rr_menu_text_plain(r, ox, oy, unit, 180, y, 62, digit <= 4 ? shoulders[digit - 1] : "", RR_MENU_ACCENT);
                }
                ++line;
            }
        }
        rr_menu_end(r);
        SDL_RenderPresent(r);
    }
    rr_menu_shutdown();
    if (r) SDL_DestroyRenderer(r);
    SDL_FreeSurface(surface);
}

static int canvas_of(size_t need) {
    if (need > canvas_room) {
        uint32_t *larger = realloc(canvas, need * 4);
        if (!larger) return 0;
        canvas = larger; canvas_room = need;
    }
    return 1;
}
#ifdef GW_PHONE
static int compose_panel(int unit) {        /* the menu alone */
    panel_unit = unit; panel_x = panel_y = 0;
    canvas_w = 256 * unit; canvas_h = 192 * unit;
    if (!canvas_of((size_t)canvas_w * canvas_h)) return 0;
    memset(canvas, 0, (size_t)canvas_w * canvas_h * 4);
    draw_menu();
    return 1;
}
#endif

/* The body at its size, and the menu over its middle; the canvas is as large as both, clear around them. */
static int compose(void) {
    const int w = shown_w(), h = shown_h();
    canvas_w = w; canvas_h = h; body_x = body_y = 0;
    if (page) {
        panel_unit = menu_unit();
        canvas_w = SDL_max(w, 256 * panel_unit); canvas_h = SDL_max(h, 192 * panel_unit);
        body_x = (canvas_w - w) / 2; body_y = (canvas_h - h) / 2;
        panel_x = (canvas_w - 256 * panel_unit) / 2; panel_y = (canvas_h - 192 * panel_unit) / 2;
    }
    const size_t need = (size_t)canvas_w * canvas_h;
    if (!canvas_of(need)) return 0;
    if (page) memset(canvas, 0, need * 4);
    gw_resize(console.pixels, console.stride, console.width, console.height, canvas + (size_t)body_y * canvas_w + body_x, canvas_w, w, h);
    if (page) draw_menu();
    return 1;
}

/* --- what the player does ---------------------------------------------------------------------------------------------------------- */

static SDL_Window *window;
static SDL_AudioDeviceID sound;
static int restart;
static int held = -1, pressing;             /* held: a button worked through its drawing by a key */
static SDL_GameController *pad;
static Uint32 pad_used;                     /* when it was last touched, 0 once the PC's screen may sleep again */
static unsigned stick;                      /* the directions the stick gives now */

#ifndef GW_PHONE
static void save_place(void) { save_number(L"Window", L"x", place_x); save_number(L"Window", L"y", place_y); }

static void set_size(int percent, int at_x, int at_y) {          /* the point of the desktop under the mouse stays on the same place of the body */
    percent = SDL_clamp(percent, SIZE_LEAST, SIZE_MOST);
    if (percent == size) return;
    const int w = shown_w(), h = shown_h();
    size = percent;
    place_x = at_x - (int)((long long)(at_x - place_x) * shown_w() / w);
    place_y = at_y - (int)((long long)(at_y - place_y) * shown_h() / h);
    save_number(L"Window", L"size", size); save_place();
    changed = 1;
}
static void centre_of(int *x, int *y) { *x = place_x + shown_w() / 2; *y = place_y + shown_h() / 2; }
#endif

#ifdef GW_PHONE
static void fingers_up(void);
static void phone_resize(int percent);
static void phone_save(void);
#endif
static void let_go(void) {
    for (int player = 0; player < 2; ++player) for (int key = 0; key < GW_KEYS; ++key) gw_engine_key(player, key, 0);
    gw_engine_pointer(0, 0, 0);
    held = -1; pressing = 0; stick = 0;
#ifdef GW_PHONE
    fingers_up();
#endif
}
static void open_page(int next) {
    if (!page && next) let_go();
    while (row_absent(row)) row = (row + 1) % ROWS;
    page = next; changed = 1;
}

static void set_top(int yes) { on_top = yes; if (window) SDL_SetWindowAlwaysOnTop(window, yes ? SDL_TRUE : SDL_FALSE); save_number(L"Window", L"on_top", yes); changed = 1; }

static void act(int which, int step) {      /* step: -1 or 1 on a row with values, 0 to choose the row */
    switch (which) {
#ifdef GW_PHONE
    case ROW_SIZE: if (step) { phone_resize(size + step * 5); phone_save(); } break;
#else
    case ROW_SIZE: if (step) { int x, y; centre_of(&x, &y); set_size(size + step * SIZE_STEP, x, y); } break;
#endif
    case ROW_TOP: set_top(!on_top); break;
    case ROW_SOUND: volume = SDL_clamp(volume + (step ? step * 10 : 0), 0, 100); if (!step) volume = volume ? 0 : 100; save_number(L"Sound", L"volume", volume); break;
    case ROW_KEYS: if (step >= 0) open_page(PAGE_KEYS); break;
    case ROW_LANGUAGE:
        rr_language_set((rr_language_get() + (step < 0 ? RR_LANGUAGE_COUNT - 1 : 1)) % RR_LANGUAGE_COUNT);
        if (common_file[0] && make_folders()) rr_ini_set(L"Interface", L"language", rr_language_wide(rr_language_get()), common_file);
        break;
    case ROW_RESTART: if (!step) { restart = 1; open_page(PAGE_NONE); } break;
    case ROW_QUIT: if (!step) quit = 1; break;
    }
    changed = 1;
}

static int row_at(int x, int y, int *step) {        /* the menu's row under a point of the canvas, -1 for none; the side of its value */
    const int ux = (x - panel_x) / panel_unit, uy = (y - panel_y) / panel_unit;
    if (x < panel_x || y < panel_y || ux < 12 || ux >= 244 || uy < 28 || uy >= 28 + ROWS * 18) return -1;
    int found = 0;
    while (found < ROWS && (row_absent(found) || row_line(found) != (uy - 28) / 18)) ++found;
    if (found == ROWS) return -1;
    *step = (found == ROW_SIZE || found == ROW_SOUND || found == ROW_LANGUAGE) ? (ux >= 130 ? ux < 190 ? -1 : 1 : 0) : 0;
    return found;
}

static void menu_key(int key) {             /* an SDL scancode */
    if (page == PAGE_KEYS) { if (key == SDL_SCANCODE_ESCAPE || key == SDL_SCANCODE_RETURN || key == SDL_SCANCODE_BACKSPACE) open_page(PAGE_MENU); return; }
    switch (key) {
    case SDL_SCANCODE_UP: do row = (row + ROWS - 1) % ROWS; while (row_absent(row)); changed = 1; break;
    case SDL_SCANCODE_DOWN: do row = (row + 1) % ROWS; while (row_absent(row)); changed = 1; break;
    case SDL_SCANCODE_LEFT: if (row == ROW_SIZE || row == ROW_SOUND || row == ROW_LANGUAGE) act(row, -1); break;
    case SDL_SCANCODE_RIGHT: if (row == ROW_SIZE || row == ROW_SOUND || row == ROW_LANGUAGE) act(row, 1); break;
    case SDL_SCANCODE_RETURN: case SDL_SCANCODE_SPACE: act(row, 0); break;
    case SDL_SCANCODE_ESCAPE: case SDL_SCANCODE_BACKSPACE: open_page(PAGE_NONE); break;
    }
}

static void work_drawn(int index, int down) {       /* a button with no key: pressed through its drawing, as the mouse does */
    const GwControl *list;
    if (pressing) return;
    if (!down) { if (held == index) { gw_engine_pointer(0, 0, 0); held = -1; } return; }
    if (index < 0 || held >= 0 || index >= gw_engine_controls(&list)) return;
    held = index;
    gw_engine_pointer(list[index].x + list[index].w / 2, list[index].y + list[index].h / 2, 1);
}

static void game_key(int code, int down) {
    if (code >= SDL_SCANCODE_1 && code <= SDL_SCANCODE_9) { work_drawn(keyless(code - SDL_SCANCODE_1), down); return; }
    size_t count;
    const KeyPlace *places = key_places(&count);
    for (size_t i = 0; i < count; ++i) if (places[i].code == code) gw_engine_key(places[i].player, places[i].key, down);
}
/* A direction of the cross or of the left stick. */
static void pad_direction(int key, int down) { gw_engine_key(0, key == GW_RIGHT && hands() == HANDS_SIDES ? GW_A : key, down); }

static void pad_button(int button, int down) {
    static const int menu[][2] = {{SDL_CONTROLLER_BUTTON_DPAD_UP, SDL_SCANCODE_UP}, {SDL_CONTROLLER_BUTTON_DPAD_DOWN, SDL_SCANCODE_DOWN},
        {SDL_CONTROLLER_BUTTON_DPAD_LEFT, SDL_SCANCODE_LEFT}, {SDL_CONTROLLER_BUTTON_DPAD_RIGHT, SDL_SCANCODE_RIGHT},
        {SDL_CONTROLLER_BUTTON_A, SDL_SCANCODE_RETURN}, {SDL_CONTROLLER_BUTTON_B, SDL_SCANCODE_ESCAPE}};
    if (button == SDL_CONTROLLER_BUTTON_START || button == SDL_CONTROLLER_BUTTON_GUIDE) { if (down) open_page(page ? PAGE_NONE : PAGE_MENU); return; }
    if (page) { if (down) for (size_t i = 0; i < SDL_arraysize(menu); ++i) if (menu[i][0] == button) { menu_key(menu[i][1]); return; } return; }
    switch (button) {
    case SDL_CONTROLLER_BUTTON_DPAD_UP: pad_direction(GW_UP, down); break;
    case SDL_CONTROLLER_BUTTON_DPAD_DOWN: pad_direction(GW_DOWN, down); break;
    case SDL_CONTROLLER_BUTTON_DPAD_LEFT: pad_direction(GW_LEFT, down); break;
    case SDL_CONTROLLER_BUTTON_DPAD_RIGHT: pad_direction(GW_RIGHT, down); break;
    case SDL_CONTROLLER_BUTTON_A: gw_engine_key(0, GW_B, down); break;
    case SDL_CONTROLLER_BUTTON_B: gw_engine_key(0, GW_A, down); break;
    case SDL_CONTROLLER_BUTTON_X: gw_engine_key(0, GW_Y, down); break;
    case SDL_CONTROLLER_BUTTON_Y: gw_engine_key(0, GW_X, down); break;
    }
}
/* L1, R1, L2, R2: the game's own use of them when it has one, else the buttons with no key. */
static void pad_shoulder(int index, int down) {
    const GwControl *list;
    const int count = gw_engine_controls(&list);
    if (page) return;
    for (int i = 0; i < count; ++i) if (list[i].key[0] == GW_L1 + index) { gw_engine_key(0, GW_L1 + index, down); return; }
    work_drawn(keyless(index), down);
}
static void pad_axis(int axis, int value) {
    static int pulled[2];
    if (axis == SDL_CONTROLLER_AXIS_TRIGGERLEFT || axis == SDL_CONTROLLER_AXIS_TRIGGERRIGHT) {
        const int which = axis == SDL_CONTROLLER_AXIS_TRIGGERRIGHT, down = value > 12000;
        if (down != pulled[which]) pad_shoulder(2 + which, pulled[which] = down);
        return;
    }
    if (axis == SDL_CONTROLLER_AXIS_RIGHTY && !page && hands() == HANDS_PAIRS) {      /* the right hand's two buttons */
        gw_engine_key(0, GW_X, value < -16000);
        gw_engine_key(0, GW_B, value > 16000);
        return;
    }
    if (axis != SDL_CONTROLLER_AXIS_LEFTX && axis != SDL_CONTROLLER_AXIS_LEFTY) return;
    const int low = axis == SDL_CONTROLLER_AXIS_LEFTY ? GW_UP : GW_LEFT, high = low + 1;
    const unsigned now = (stick & ~(1u << low | 1u << high)) | (value < -16000 ? 1u << low : 0) | (value > 16000 ? 1u << high : 0);
    static const int codes[] = {SDL_SCANCODE_UP, SDL_SCANCODE_DOWN, SDL_SCANCODE_LEFT, SDL_SCANCODE_RIGHT};
    for (int key = low; key <= high; ++key)
        if ((now ^ stick) >> key & 1) { if (!page) pad_direction(key, now >> key & 1); else if (now >> key & 1) menu_key(codes[key]); }
    stick = now;
}

#ifdef GW_PHONE
#include "gw_phone.inc"
#else
static void mouse_button(int button, int down, int x, int y) {      /* x, y: on the canvas */
    if (button == SDL_BUTTON_RIGHT) { if (down) open_page(page ? PAGE_NONE : PAGE_MENU); return; }
    if (button != SDL_BUTTON_LEFT) return;
    if (!down) {
        if (dragging) { dragging = 0; SDL_CaptureMouse(SDL_FALSE); save_place(); }
        if (pressing) { pressing = 0; gw_engine_pointer((x - body_x) * 100 / size, (y - body_y) * 100 / size, 0); }
        return;
    }
    if (page) {
        int step = 0;
        const int found = page == PAGE_MENU ? row_at(x, y, &step) : -1;
        if (found >= 0) { row = found; act(found, step); return; }
        if (page == PAGE_KEYS) { open_page(PAGE_MENU); return; }
        if (x < panel_x || y < panel_y || x >= panel_x + 256 * panel_unit || y >= panel_y + 192 * panel_unit) open_page(PAGE_NONE);
        return;
    }
    const int at_x = (x - body_x) * 100 / size, at_y = (y - body_y) * 100 / size;
    if (held < 0 && control_at(at_x, at_y) >= 0) { pressing = 1; gw_engine_pointer(at_x, at_y, 1); return; }
    int desk_x, desk_y;
    if (gw_window_moved(window, &desk_x, &desk_y)) { place_x = desk_x + body_x; place_y = desk_y + body_y; }        /* the desktop chose another place */
    SDL_GetGlobalMouseState(&desk_x, &desk_y);
    dragging = 1; drag_x = desk_x - place_x; drag_y = desk_y - place_y;
    SDL_CaptureMouse(SDL_TRUE);
}

#endif
#if !defined(_WIN32) && !defined(GW_PHONE)
/* Wayland lets no window place itself: there the desktop moves the one whose body is held. */
static SDL_HitTestResult hold(SDL_Window *held_window, const SDL_Point *at, void *nothing) {
    (void)held_window; (void)nothing;
    return page || control_at((at->x - body_x) * 100 / size, (at->y - body_y) * 100 / size) >= 0 ? SDL_HITTEST_NORMAL : SDL_HITTEST_DRAGGABLE;
}
#endif

static void take_pad(void) {                /* the first one there, when none is in use */
    for (int i = 0; i < SDL_NumJoysticks() && !pad; ++i) if (SDL_IsGameController(i)) pad = SDL_GameControllerOpen(i);
}
static void pad_touched(void) { if (!pad_used) SDL_DisableScreenSaver(); pad_used = SDL_GetTicks() | 1; }

#ifndef GW_PHONE
/* At least a corner of the body on one of the screens; else the middle of the first one. */
static int keep_in_sight(void) {
    const SDL_Rect mine = {place_x, place_y, shown_w(), shown_h()};
    SDL_Rect screen = {0, 0, 1280, 720};
    for (int i = 0; i < SDL_GetNumVideoDisplays(); ++i) {
        SDL_Rect desk, both;
        if (!SDL_GetDisplayUsableBounds(i, &desk) && SDL_IntersectRect(&mine, &desk, &both) && both.w >= 48 && both.h >= 48) return 0;
    }
    SDL_GetDisplayUsableBounds(0, &screen);
    place_x = screen.x + (screen.w - shown_w()) / 2; place_y = screen.y + (screen.h - shown_h()) / 2;
    return 1;
}
#endif

static void handle(const SDL_Event *event) {
#ifdef GW_PHONE
    if (phone_event(event)) return;
#else
    int x, y;
#endif
    switch (event->type) {
    case SDL_QUIT: quit = 1; break;
#ifndef GW_PHONE
    case SDL_WINDOWEVENT:
        if (event->window.event == SDL_WINDOWEVENT_FOCUS_LOST) { let_go(); if (dragging) { dragging = 0; SDL_CaptureMouse(SDL_FALSE); save_place(); } }
        if (event->window.event == SDL_WINDOWEVENT_MOVED && !dragging && gw_window_moved(window, &x, &y)) { place_x = x + body_x; place_y = y + body_y; save_place(); changed = 1; }
        if (event->window.event == SDL_WINDOWEVENT_RESTORED || event->window.event == SDL_WINDOWEVENT_EXPOSED) changed = 1;
        break;
    case SDL_DISPLAYEVENT: if (!dragging && keep_in_sight()) { save_place(); changed = 1; } break;          /* a screen came, left or turned */
#endif
    case SDL_KEYDOWN: case SDL_KEYUP: {
        const int code = event->key.keysym.scancode, down = event->type == SDL_KEYDOWN;
        if (event->key.keysym.mod & (KMOD_ALT | KMOD_GUI) && down) break;
        if (down && !page && !event->key.repeat && (code == SDL_SCANCODE_ESCAPE || code == SDL_SCANCODE_F2)) { open_page(PAGE_MENU); break; }
        if (down && !event->key.repeat && code == SDL_SCANCODE_F1) { open_page(page == PAGE_KEYS ? PAGE_NONE : PAGE_KEYS); break; }
        if (page) { if (down) { if (code == SDL_SCANCODE_F2) open_page(PAGE_NONE); else menu_key(code); } break; }
        if (!event->key.repeat) game_key(code, down);
        break;
    }
#ifndef GW_PHONE
    case SDL_MOUSEBUTTONDOWN: case SDL_MOUSEBUTTONUP: mouse_button(event->button.button, event->type == SDL_MOUSEBUTTONDOWN, event->button.x, event->button.y); break;
    case SDL_MOUSEMOTION:
        if (dragging) {
            SDL_GetGlobalMouseState(&x, &y);
            if (x - drag_x != place_x || y - drag_y != place_y) { place_x = x - drag_x; place_y = y - drag_y; changed = 1; }
        } else if (page == PAGE_MENU) {
            int step;
            const int found = row_at(event->motion.x, event->motion.y, &step);
            if (found != hover) { hover = found; if (found >= 0) { row = found; changed = 1; } }
        }
        break;
    case SDL_MOUSEWHEEL:
        if (dragging || pressing) break;
        SDL_GetGlobalMouseState(&x, &y);
        if (page) centre_of(&x, &y);
        set_size(size + (event->wheel.y > 0 ? SIZE_STEP : event->wheel.y < 0 ? -SIZE_STEP : 0), x, y);
        break;
#endif
    case SDL_CONTROLLERDEVICEADDED: take_pad(); break;
    case SDL_CONTROLLERDEVICEREMOVED:
        if (pad && event->cdevice.which == SDL_JoystickInstanceID(SDL_GameControllerGetJoystick(pad))) { SDL_GameControllerClose(pad); pad = NULL; let_go(); take_pad(); }
        break;
    case SDL_CONTROLLERBUTTONDOWN: case SDL_CONTROLLERBUTTONUP: {
        const int down = event->type == SDL_CONTROLLERBUTTONDOWN, button = event->cbutton.button;
        pad_touched();
        if (button == SDL_CONTROLLER_BUTTON_LEFTSHOULDER) pad_shoulder(0, down);
        else if (button == SDL_CONTROLLER_BUTTON_RIGHTSHOULDER) pad_shoulder(1, down);
        else pad_button(button, down);
        break;
    }
    case SDL_CONTROLLERAXISMOTION: if (abs(event->caxis.value) > 12000) pad_touched(); pad_axis(event->caxis.axis, event->caxis.value); break;
    }
}

/* --- the program ---------------------------------------------------------------------------------------------------------------- */

static int start_again(void) {
    let_go();
    work(1);
    memset(&console, 0, sizeof console);    /* its pixels go with the engine */
    gw_engine_stop();
    const int ok = gw_engine_start(&game);
    if (ok) gw_picture_draw(&console);
    work(0);
    return ok && console.pixels != NULL;
}

#ifndef GW_PHONE
/* In range, else in the middle of the first display; at a size that fits it the first time. */
static void first_place(void) {
    SDL_Rect screen = {0, 0, 1280, 720};
    SDL_GetDisplayUsableBounds(0, &screen);
    size = settings_file[0] ? rr_ini_int(L"Window", L"size", 0, settings_file) : 0;
    if (size < SIZE_LEAST || size > SIZE_MOST) {
        const int fits = SDL_min(screen.h * 85 / SDL_max(1, console.height), screen.w * 85 / SDL_max(1, console.width));
        size = SDL_clamp(SDL_min(fits, 100) / SIZE_STEP * SIZE_STEP, SIZE_LEAST, 100);
    }
    const int none = -1000000;
    place_x = settings_file[0] ? rr_ini_int(L"Window", L"x", none, settings_file) : none;
    place_y = settings_file[0] ? rr_ini_int(L"Window", L"y", none, settings_file) : none;
    keep_in_sight();
}
#endif

static void send_sound(void) {
    int16_t loud[2048];
    int frames;
    const int16_t *samples = gw_engine_sound(&frames);
    if (!sound || frames * 2 > 2048) return;
    if (SDL_GetQueuedAudioSize(sound) > 44100 * 4 / 10) return;         /* a tenth of a second late: this piece is left out */
    for (int i = 0; i < frames * 2; ++i) loud[i] = (int16_t)(samples[i] * volume / 100);
    SDL_QueueAudio(sound, loud, (Uint32)frames * 4);
}

static void complain(const char *text) {
    fprintf(stderr, "%s\n", text);
    if (!nobody_looks()) SDL_ShowSimpleMessageBox(SDL_MESSAGEBOX_ERROR, GW_TITLE, text, window);
}

/* The script's first failure, in the game's own file: what to send with a report of a game that misbehaves. */
static void note_failure(void) {
    char text[200];
    wchar_t wide[200];
    size_t n = 0;
    for (const char *at = gw_engine_error(); *at && n + 1 < sizeof text; ++at) if (*at != '=' || n) text[n++] = *at >= ' ' && *at < 127 ? *at : ' ';
    while (n && text[n - 1] == ' ') --n;
    text[n] = 0;
    if (rr_from_utf8(text, wide, 200)) save_text(L"Errors", L"first", wide);
}

static int play(void) {
    const char *limit = getenv("RETRORECOMP_HOST_TEST_FRAMES");
    long left = limit && limit[0] ? strtol(limit, NULL, 10) : -1;
    SDL_SetHint(SDL_HINT_MOUSE_FOCUS_CLICKTHROUGH, "1");            /* the click that brings the window forward plays too */
    SDL_SetHint(SDL_HINT_VIDEO_ALLOW_SCREENSAVER, "1");             /* a clock left open does not keep the PC's screen on; a controller does (pad_touched) */
#ifdef GW_PHONE
    phone_prepare();
#else
    gw_window_prepare();
#endif
    if (SDL_Init(SDL_INIT_VIDEO | SDL_INIT_GAMECONTROLLER)) { complain(SDL_GetError()); return 2; }
#if !defined(_WIN32) && !defined(GW_PHONE)
    /* With no desktop to talk to, SDL takes a screen that is not there unless it was asked for: the game would run unseen. */
    const char *asked_for = SDL_getenv("SDL_VIDEODRIVER"), *desktop = SDL_GetCurrentVideoDriver();
    if (!(asked_for && asked_for[0]) && desktop && !strcmp(desktop, "offscreen")) { complain("No desktop was found: neither X11 nor Wayland answers."); SDL_Quit(); return 2; }
#endif
    start_watch();
    if (!start_again()) { complain(gw_engine_error()); return 3; }
#ifndef GW_PHONE
    first_place();
#endif
    if (settings_file[0]) { on_top = rr_ini_int(L"Window", L"on_top", 0, settings_file) != 0; volume = SDL_clamp(rr_ini_int(L"Sound", L"volume", 100, settings_file), 0, 100); }
    if (common_file[0]) { wchar_t language[12]; rr_ini_get(L"Interface", L"language", L"en", language, 12, common_file); rr_language_set(rr_language_from_wide(language)); }
#ifdef GW_PHONE
    if (!(window = phone_window())) { complain(SDL_GetError()); return 2; }
#else
    window = SDL_CreateWindow(GW_TITLE, place_x, place_y, shown_w(), shown_h(), SDL_WINDOW_BORDERLESS | SDL_WINDOW_HIDDEN);
    if (!window) { complain(SDL_GetError()); return 2; }
    rr_set_window_icon(window);
    gw_window_adopt(window);
#ifndef _WIN32
    if (desktop && !strcmp(desktop, "wayland")) SDL_SetWindowHitTest(window, hold, NULL);
#endif
    if (on_top) SDL_SetWindowAlwaysOnTop(window, SDL_TRUE);
#endif
    if (!getenv("RETRORECOMP_HOST_TEST_NO_AUDIO") && !SDL_InitSubSystem(SDL_INIT_AUDIO)) {
        SDL_AudioSpec want = {0};
        want.freq = 44100; want.format = AUDIO_S16SYS; want.channels = 2; want.samples = 512;
        if ((sound = SDL_OpenAudioDevice(NULL, 0, &want, NULL, 0)) != 0) {
            static const int16_t silence[735 * 2 * 2];
            SDL_QueueAudio(sound, silence, sizeof silence);
            SDL_PauseAudioDevice(sound, 0);
        }
    }
    const double unit = 1.0 / (double)SDL_GetPerformanceFrequency();
    double due = (double)SDL_GetPerformanceCounter() * unit;
    int shown = 0, code = 0, noted = 0;
    Uint32 unseen = 0;                      /* since when the window takes no picture */
    while (!quit && left) {
        SDL_Event event;
        const double wait = due - (double)SDL_GetPerformanceCounter() * unit;
        if (SDL_WaitEventTimeout(&event, wait > 0 ? (int)(wait * 1000) : 0)) do handle(&event); while (SDL_PollEvent(&event));
        const double now = (double)SDL_GetPerformanceCounter() * unit;
        if (now - due > 0.25) due = now;    /* the PC slept, or the window was held: no rush afterwards */
        while (due <= now && left) {
            due += FRAME;
            if (left > 0) --left;
            if (restart) { restart = 0; changed = 1; if (!start_again()) { complain(gw_engine_error()); quit = 1; code = 3; break; } }
            if (page) continue;             /* the menu stops the game, as everywhere in Retro-Recomp */
            work(1);
            const int going = gw_engine_frame();
            send_sound();
#ifdef GW_PHONE
            phone_frame();
#endif
            changed |= gw_picture_draw(&console);
            work(0);
            if (!noted && gw_engine_error()[0]) { noted = 1; note_failure(); }
            if (!going) { complain(gw_engine_error()); quit = 1; code = 3; break; }
            if (going == 2 && !nobody_looks())
                SDL_ShowSimpleMessageBox(SDL_MESSAGEBOX_WARNING, GW_TITLE, rr_tr("The game's script fails now and then. The game goes on, but something in it may not work."), window);
        }
        if (pad_used && SDL_TICKS_PASSED(SDL_GetTicks(), pad_used + 5 * 60 * 1000)) { pad_used = 0; SDL_EnableScreenSaver(); }
#ifdef GW_PHONE
        phone_turn();
#endif
        if (!changed || quit) continue;
        changed = 0;
#ifdef GW_PHONE
        if (!phone_show()) {
#else
        if (!compose() || !gw_window_show(window, canvas, canvas_w, canvas_h, place_x - body_x, place_y - body_y)) {
#endif
            /* A graphics driver that starts again takes a moment: a new try at each frame for five seconds. */
            if (!unseen) unseen = SDL_GetTicks() | 1;
            if (SDL_TICKS_PASSED(SDL_GetTicks(), unseen + 5000)) { complain("The console could not be shown."); code = 4; break; }
            changed = 1;
            continue;
        }
        unseen = 0;
        if (!shown++ && !rr_home_test_run()) { SDL_ShowWindow(window); SDL_RaiseWindow(window); }
    }
#ifdef GW_PHONE
    phone_close();
#else
    gw_window_close();
#endif
    if (sound) SDL_CloseAudioDevice(sound);
    if (pad) SDL_GameControllerClose(pad);
    gw_engine_stop();
    SDL_DestroyWindow(window);
    SDL_Quit();
    return code;
}

/* --- the checked run ------------------------------------------------------------------------------------------------------------- */

static uint64_t digest(uint64_t hash, const void *data, size_t size_) {
    const unsigned char *at = data;
    while (size_--) hash = (hash ^ *at++) * 0x100000001B3ull;
    return hash;
}

static int save_picture(const char *path) {
    if (!compose()) return 0;
    SDL_Surface *surface = SDL_CreateRGBSurfaceWithFormatFrom(canvas, canvas_w, canvas_h, 32, canvas_w * 4, SDL_PIXELFORMAT_ARGB8888);
    const int ok = surface && SDL_SaveBMP(surface, path) == 0;
    SDL_FreeSurface(surface);
    return ok;
}

static int check(long frames, const char *script, const char *report) {
    uint64_t pictures = 0xCBF29CE484222325ull, sounds = pictures, shown = 0;
    long changes = 0, heard = 0, done = 0;
    char line[1100] = "", word[16], name[16], path[1024];
    FILE *in = script ? fopen(script, "r") : NULL;
    long at = -1;
    int fresh = 1, a, b, c;
    if (script && !in) { fprintf(stderr, "no script %s\n", script); return 2; }
    report_file = report;
    start_watch();
    int ok = start_again();
    for (; ok && done < frames; ++done) {
        for (;;) {
            if (at < 0) { if (!in || !fgets(line, sizeof line, in)) { at = frames; break; } if (sscanf(line, "%ld %15s", &at, word) != 2) { at = -1; continue; } }
            if (at > done) break;
            at = -1;
            if (!strcmp(word, "key") && sscanf(line, "%*s %*s %d %15s %d", &a, name, &b) == 3) {
                static const char *const names[GW_KEYS] = {"up", "down", "left", "right", "a", "b", "x", "y", "l1", "r1", "l2", "r2"};
                for (int i = 0; i < GW_KEYS; ++i) if (!strcmp(name, names[i])) gw_engine_key(a, i, b);
            } else if (!strcmp(word, "mouse") && sscanf(line, "%*s %*s %d %d %d", &a, &b, &c) == 3) {
                if (!c || control_at(a, b) >= 0) gw_engine_pointer(a, b, c);
            } else if (!strcmp(word, "menu") && sscanf(line, "%*s %*s %d", &a) == 1) page = a;
            else if (!strcmp(word, "size") && sscanf(line, "%*s %*s %d", &a) == 1) size = SDL_clamp(a, SIZE_LEAST, SIZE_MOST);
            else if (!strcmp(word, "language") && sscanf(line, "%*s %*s %d", &a) == 1) rr_language_set(a);
            else if (!strcmp(word, "board") && sscanf(line, "%*s %*s %d %d", &a, &b) == 2) game_key(a, b);
            else if (!strcmp(word, "pad") && sscanf(line, "%*s %*s %d %d", &a, &b) == 2) pad_button(a, b);
            else if (!strcmp(word, "axis") && sscanf(line, "%*s %*s %d %d", &a, &b) == 2) pad_axis(a, b);
            else if (!strcmp(word, "restart")) { ok = start_again(); fresh = 1; }
            else if (!strcmp(word, "shot") && sscanf(line, "%*s %*s %1023[^\r\n]", path) == 1) ok = save_picture(path);
            else { fprintf(stderr, "script: %s", line); ok = 0; }
            if (!ok) break;
        }
        work(1);
        if (!ok || !gw_engine_frame()) { work(0); ok = 0; break; }
        int count;
        const int16_t *samples = gw_engine_sound(&count);
        int loud = 0;
        for (int i = 0; i < count * 2; ++i) loud |= samples[i];
        heard += loud != 0;
        sounds = digest(sounds, samples, (size_t)count * 4);
        /* Every frame counts in the digest of the run, by the digest of its picture, which is taken again only when the picture changed. */
        const int moved = gw_picture_draw(&console) | redrawn;
        redrawn = 0;
        work(0);
        changes += moved;
        if (moved || fresh) {
            fresh = 0;
            shown = 0xCBF29CE484222325ull;
            for (int y = 0; y < console.height; ++y) shown = digest(shown, console.pixels + (size_t)y * console.stride, (size_t)console.width * 4);
        }
        pictures = digest(pictures, &shown, sizeof shown);
    }
    if (in) fclose(in);
    size_t clear = 0;
    for (int y = 0; y < console.height; ++y) for (int x = 0; x < console.width; ++x) clear += !(console.pixels[(size_t)y * console.stride + x] >> 24);
    FILE *out = report ? fopen(report, "w") : stdout;
    if (!out) return 2;
    fprintf(out, "{\"ok\": %s, \"frames\": %ld, \"width\": %d, \"height\": %d, \"clear_pixels\": %lu, \"picture_changes\": %ld, \"audible_frames\": %ld,\n",
            ok ? "true" : "false", done, console.width, console.height, (unsigned long)clear, changes, heard);
    fprintf(out, " \"memory_kb\": %ld,\n", gw_engine_memory());
    fprintf(out, " \"picture_fnv\": \"%016llx\", \"sound_fnv\": \"%016llx\", \"error\": \"", (unsigned long long)pictures, (unsigned long long)sounds);
    for (const char *p = gw_engine_error(); *p; ++p) if (*p == '"' || *p == '\\') fprintf(out, "\\%c", *p); else if ((unsigned char)*p < ' ') fputs("\\n", out); else fputc(*p, out);
    fputs("\",\n \"controls\": [", out);
    const GwControl *list;
    const int count = gw_engine_controls(&list);
    for (int i = 0; i < count; ++i) {
        fputs(i ? ", {\"label\": \"" : "{\"label\": \"", out);
        for (const char *p = list[i].label; *p; ++p) if (*p != '"' && *p != '\\' && (unsigned char)*p >= ' ') fputc(*p, out);
        fprintf(out, "\", \"place\": [%d, %d, %d, %d], \"keys\": [%d, %d]}", list[i].x, list[i].y, list[i].w, list[i].h, list[i].key[0], list[i].key[1]);
    }
    fputs("],\n \"stored\": {", out);
    for (int i = 0; i < stored_count; ++i) { int letters = 1; for (const char *p = stored[i].key; *p; ++p) letters &= *p > ' ' && *p != '"' && *p != '\\'; if (letters) fprintf(out, "%s\"%s\": %d", i ? ", " : "", stored[i].key, stored[i].type); }
    fputs("}}\n", out);
    if (out != stdout) fclose(out);
    gw_engine_stop();
    return ok ? 0 : 3;
}

static const char *script, *report;
static long frames = 600;
static int SDLCALL run(void *nothing) { (void)nothing; return headless ? check(frames, script, report) : play(); }

int main(int count, char **words) {
    for (int i = 1; i < count; ++i) {
        if (!strcmp(words[i], "--headless")) headless = 1;
        else if (!strcmp(words[i], "--frames") && i + 1 < count) frames = strtol(words[++i], NULL, 10);
        else if (!strcmp(words[i], "--script") && i + 1 < count) script = words[++i];
        else if (!strcmp(words[i], "--report") && i + 1 < count) report = words[++i];
    }
    rr_words_add(RR_WORDS_GAMEWATCH_ROWS, RR_WORDS_GAMEWATCH_COUNT);
    game.game = rr_resource(103, &game.game_size);
    game.start = rr_resource(104, &game.start_size);
    if (game.start_size < 2) { game.start = NULL; game.start_size = 0; }        /* a file that keeps its own start script */
    game.fixed_clock = headless || rr_home_test_run();
    SDL_SetMainReady();
    find_files();
#ifdef __ANDROID__
    /* Lua lets a script nest two hundred calls of its C functions, each with a buffer of 8 KB: the app's own thread has about one megabyte. */
    int code = 2;
    SDL_Thread *thread = SDL_CreateThreadWithStackSize(run, "game", 8 << 20, NULL);
    SDL_WaitThread(thread, &code);
    return code;
#else
    return run(NULL);
#endif
}
