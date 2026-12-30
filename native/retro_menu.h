#ifndef RETRO_RECOMP_MENU_H
#define RETRO_RECOMP_MENU_H

#include <SDL.h>
#include <stdbool.h>
#include "runtime_i18n.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Shared 256 x 192 pixel menu canvas for every generated console runtime.
 * Text cells are 5 x 10; menus use 10-unit lines from RR_MENU_FIRST_LINE,
 * with the title on RR_MENU_TITLE_LINE and hints from RR_MENU_HINT_LINE. */
#define RR_MENU_TITLE_LINE 12
#define RR_MENU_FIRST_LINE 24
#define RR_MENU_LINE 10
#define RR_MENU_HINT_LINE 164
#define RR_MENU_LAST_LINE 175
/* Converter identity (smsrecomp/branding.py): near-black panels and gold
 * lettering in every console menu. Colors only: no texture, font or asset. */
#define RR_MENU_PANEL_RGB 18, 18, 18
#define RR_MENU_GOLD 239, 198, 79    /* titles and ordinary lines */
#define RR_MENU_HINT 196, 160, 72    /* key hints and secondary lines */
#define RR_MENU_ACCENT 255, 222, 128 /* emphasis: guns, cartridge Start, notices */
#define RR_MENU_SELECT 81, 68, 42    /* selected row, as in the converter lists */
/* Stored IDs remain stable: sharp=0, xBR=1, Scale2x=2, strong scanlines=3, CRT flat=4, CRT curved=5, LCD=6, light scanlines=7
 * (display_settings.h). F3's looks (G9, Arthur 6 December 2026): sharp, Scale2x, xBR, light then strong scanlines, then the CRT
 * styles, all flat or all curved (« Curved screen », Arthur, 30 December 2026: the table holds both forms, a walk meets the chosen
 * one), then the LCD screen's soft and real screens on a machine with one (lcd), and back to sharp. The
 * styles' order is Arthur's (7 December 2026, docs/HOST_KIT.md D35), by strength: light, soft, sharp, Hyllian (16 December 2026),
 * arcade; the soft LCD before the strong one. A look is a filter and the style it sets: a CRT look's (scanlines.h RR_CRT_*: 0 soft,
 * 1 sharp, 2 arcade, 3 light, 4 Hyllian: the stored numbers never move), the LCD's (RR_LCD_*: 0 real screen, 1 grid, 2 soft screen);
 * -1 keeps the style. */
#define RR_MENU_LOOKS 17
static inline int rr_menu_look_part(int look, int part) {
    static const signed char looks[RR_MENU_LOOKS][2] = {{0, -1}, {2, -1}, {1, -1}, {7, -1}, {3, -1},
        {4, 3}, {5, 3}, {4, 0}, {5, 0}, {4, 1}, {5, 1}, {4, 4}, {5, 4}, {4, 2}, {5, 2}, {6, 2}, {6, 0}};
    return looks[look >= 0 && look < RR_MENU_LOOKS ? look : 0][part];
}
static inline int rr_menu_look_filter(int look) { return rr_menu_look_part(look, 0); }
static inline int rr_menu_look_style(int look) { return rr_menu_look_part(look, 1); }
/* The look a filter and its style show (the CRT style for a CRT look, the LCD style for the LCD). A style F3 never sets counts
 * as the last look of its filter, so F3 goes on past them: the LCD styles on the card and the grid as the last LCD look (F3 goes on
 * to sharp). 0, sharp, for an unknown filter. */
static inline int rr_menu_look_at(int filter, int crt_style, int lcd_style) {
    const int style = filter == 6 ? lcd_style : crt_style;
    int last = 0;
    for (int look = 0; look < RR_MENU_LOOKS; ++look) {
        if (rr_menu_look_filter(look) != filter) continue;
        if (rr_menu_look_style(look) < 0 || rr_menu_look_style(look) == style) return look;
        last = look;
    }
    return last;
}
/* The next look (step 1) or the one before (step -1); the LCD screen's only with lcd, the CRT looks curved or flat only. */
static inline int rr_menu_look_step(int look, int step, int lcd, int curved) {
    look = look >= 0 && look < RR_MENU_LOOKS ? look : 0;
    for (int turn = 0; turn < RR_MENU_LOOKS; ++turn) {
        look = (look + (step < 0 ? RR_MENU_LOOKS - 1 : 1)) % RR_MENU_LOOKS;
        const int filter = rr_menu_look_filter(look);
        if (filter == 6 ? lcd : filter == 4 ? !curved : filter == 5 ? curved : 1) break;
    }
    return look;
}
/* The « CRT style » and « LCD style » rows walk the styles in the order F3's looks meet them (Arthur, 7 December 2026: light,
 * soft, sharp, Hyllian since 16 December, arcade; the soft LCD screen, then the real one), read from the table above, never from a list of its own; a style
 * F3 never sets (the LCD grid) comes after them, by its number. styles: how many there are (RR_CRT_STYLES, RR_LCD_STYLES). The
 * next style (step 1) or the one before (-1); an unknown style gives the first. */
static inline int rr_menu_style_step(int style, int step, int lcd, int styles) {
    int order[RR_MENU_LOOKS + 8], count = 0, at = -1;
    for (int look = 0; look < RR_MENU_LOOKS + styles; ++look) {
        const int s = look < RR_MENU_LOOKS ? ((rr_menu_look_filter(look) == 6) == (lcd != 0) ? rr_menu_look_style(look) : -1)
                                           : look - RR_MENU_LOOKS;
        int seen = s < 0 || count >= RR_MENU_LOOKS + 8;
        for (int i = 0; i < count && !seen; ++i) seen = order[i] == s;
        if (seen) continue;
        if (s == style) at = count;
        order[count++] = s;
    }
    if (at < 0) return order[0];
    return order[(at + (step < 0 ? count - 1 : 1)) % count];
}
bool rr_menu_init(SDL_Renderer *renderer);
void rr_menu_shutdown(void);
void rr_menu_layout(SDL_Renderer *renderer, int *x, int *y, int *scale);
/* The canvas at `percent` of rr_menu_layout's size, centred, with a whole unit (G1: the host kit's menus at 66 %). */
void rr_menu_panel_layout(SDL_Renderer *renderer, int percent, int *x, int *y, int *scale);
int rr_menu_panel_unit(int w, int h, int percent);     /* its unit for a w x h output */
/* The bottom (in units) of the lowest text drawn since rr_menu_extent_reset, counted even with a NULL renderer: a page drawn once
 * with no renderer measures its own height. */
void rr_menu_extent_reset(void);
int rr_menu_extent(void);
int rr_menu_extent_lines(int *tops, int max);    /* the distinct tops of that text, in order; how many (at most 64) */
void rr_menu_box(SDL_Renderer *renderer, int ox, int oy, int unit,
                 int x, int y, int w, int h, int red, int green, int blue, int alpha);
void rr_menu_text(SDL_Renderer *renderer, int ox, int oy, int unit,
                  int x, int y, const char *label, int red, int green, int blue);
void rr_menu_text_fit(SDL_Renderer *renderer, int ox, int oy, int unit, int x, int y,
                      int available, const char *label, int red, int green, int blue);
/* Text that is already translated: drawn as it is, with no look-up in the catalogue. */
void rr_menu_text_plain(SDL_Renderer *renderer, int ox, int oy, int unit, int x, int y,
                        int available, const char *text, int red, int green, int blue);
int rr_menu_text_width(const char *text);
/* UTF-8 in, the ASCII a game draws out (accents dropped, other characters '?'), at most cap - 1 characters; returns how many. */
size_t rr_menu_ascii_text(const char *text, char *out, size_t cap);
void rr_menu_begin(SDL_Renderer *renderer, int ox, int oy, int unit);
void rr_menu_begin_panel(SDL_Renderer *renderer, int ox, int oy, int unit);   /* the veil on the canvas only (G1) */
void rr_menu_end(SDL_Renderer *renderer);
/* A scrolling list's arrows at its right edge: up on the line `top` (rows above), down on the line `bottom` (rows below). */
/* The first row a list shows, `shown` at a time: it moves only when the selected row would leave the rows shown (`first` is the page's own). */
int rr_menu_window(int *first, int row, int count, int shown);
void rr_menu_scroll_marks(SDL_Renderer *renderer, int ox, int oy, int unit, int top, int bottom, bool above, bool below);
void rr_menu_page_header(SDL_Renderer *renderer, int ox, int oy, int unit,
                         const char *title, int page, int count);
/* Pixel art of the menus (1.7.4): small icons, block letters, key caps and notice plates, all drawn from packed rows of
 * retro_menu.c (no image, no texture). Coordinates are menu units, as for the text. */
#define RR_MENU_SHADE 46, 38, 20     /* dark gold: icon fills, the lower edge of a key cap, separators */
/* 1.7.5: the 9 x 9 row icons (RR_ICON_ROW_*) follow the tiles', drawn by the same rr_menu_icon. */
enum { RR_ICON_KEYBOARD, RR_ICON_GAMEPAD, RR_ICON_OPTIONS, RR_ICON_POINTER, RR_ICON_SWITCHES, RR_ICON_LOGO,
       RR_ICON_KEYBOARD_SMALL, RR_ICON_GAMEPAD_SMALL, RR_ICON_OPTIONS_SMALL,
       RR_ICON_GRAPHICS,  /* 1.7.6: the F2 tile of the graphics page, a 3D shape on a screen */
       RR_ICON_CHAT,      /* the F2 tile of the multiplayer chat, a speech bubble */
       RR_ICON_EXIT,      /* 1.9.0: the F2 tile that quits the game, a door and an arrow */
       RR_ICON_RESTART,   /* 1.9.0: the F2 tile that restarts the game, two arcs of a ring with their arrows */
       RR_ICON_PASS,      /* 1.9.0: multiplayer, turns: pass the controller (a pad, an arrow on) */
       RR_ICON_GIVE,      /* 1.9.0: the host gives the controller (a pad, an arrow to a player) */
       RR_ICON_SHARING,   /* 1.9.0: the host switches everyone at once / turns (two players, arrows both ways) */
       RR_ICON_CONTROLS,  /* 1.9.0: the F2 tile of the players' controls (a keyboard and a pad) */
       RR_ICON_DISPLAY_WINDOW, RR_ICON_DISPLAY_PIXEL, RR_ICON_DISPLAY_FIT, RR_ICON_DISPLAY_STRETCH,   /* 1.9.0: the F2 display
                          * mode tile, one a mode in display_mode's order (RR_ICON_DISPLAY_WINDOW + mode) */
       RR_ICON_WHEEL,     /* D40: the F2 Controls tile of the wheel and the pedals */
       RR_ICON_MOUSE,     /* D47: the F2 tile of a mouse game's Pointer page, a mouse */
       RR_ICON_PISTOL,    /* 4 December 2026: the F2 Controls tile of a gun's page, a pistol */
       RR_ICON_SAVES,     /* the F2 tile of the save menu (slots with their pictures), a floppy disk */
       RR_ICON_HELP,      /* the F2 tile that opens the F1 page, a question mark in a ring */
       RR_ICON_SWITCH_GAME, /* a bundle's game (docs/BUNDLES.md): the F2 tile « Switch game », two cartridges and arrows both ways */
       /* <row enum> */
       RR_ICON_ROW_UP, RR_ICON_ROW_DOWN, RR_ICON_ROW_LEFT, RR_ICON_ROW_RIGHT, RR_ICON_ROW_BUTTON, RR_ICON_ROW_START,
       RR_ICON_ROW_SELECT, RR_ICON_ROW_COIN, RR_ICON_ROW_PAUSE, RR_ICON_ROW_QUIT, RR_ICON_ROW_RESTART, RR_ICON_ROW_SAVE,
       RR_ICON_ROW_LOAD, RR_ICON_ROW_GAMEPAD, RR_ICON_ROW_STICK, RR_ICON_ROW_KEYBOARD, RR_ICON_ROW_FILTER,
       RR_ICON_ROW_DISPLAY, RR_ICON_ROW_AUTOFIRE, RR_ICON_ROW_LANGUAGE, RR_ICON_ROW_RECORD, RR_ICON_ROW_WAVE,
       RR_ICON_ROW_VOLUME, RR_ICON_ROW_SOUND, RR_ICON_ROW_HEADPHONES, RR_ICON_ROW_FKEY, RR_ICON_ROW_REMINDER,
       RR_ICON_ROW_SPEED, RR_ICON_ROW_RUMBLE, RR_ICON_ROW_RESTORE, RR_ICON_ROW_PORT_MOUSE, RR_ICON_ROW_PORT_JOYSTICK,
       RR_ICON_ROW_EXIT, RR_ICON_ROW_PALETTE, RR_ICON_ROW_SPRITE, RR_ICON_ROW_DIP, RR_ICON_ROW_DISK, RR_ICON_ROW_MOUSE,
       RR_ICON_ROW_HELP, RR_ICON_ROW_SLIDERS, RR_ICON_ROW_MAXSPEED, RR_ICON_ROW_GRAPHICS, RR_ICON_ROW_WIDESCREEN,
       RR_ICON_ROW_SYNC, RR_ICON_ROW_CAMERA, RR_ICON_ROW_GENERIC,
       /* </row enum> */ RR_ICON_COUNT };
int rr_menu_icon_width(int icon);
/* A face button's row icon (1.7.5): the ring with up to three letters inside ("A", "3", "L1", "ii" for II, "^" "o" "[" "x" for the
 * PlayStation shapes); false when a letter has no drawing (the caller then shows the generic icon). */
bool rr_menu_button_letters(const char *letters);
void rr_menu_button(SDL_Renderer *renderer, int ox, int oy, int unit, int x, int y, const char *letters);
void rr_menu_icon(SDL_Renderer *renderer, int ox, int oy, int unit, int x, int y, int icon, bool dim);
/* Block letters, five cells tall, `k` units a cell; both translate `text` and return its width in units. */
int rr_menu_block_width(const char *text, int k);
int rr_menu_block(SDL_Renderer *renderer, int ox, int oy, int unit, int x, int y, int k, const char *text,
                  int red, int green, int blue);
/* A key cap around `label` as it is (already translated); returns its width. */
int rr_menu_keycap(SDL_Renderer *renderer, int ox, int oy, int unit, int x, int y, const char *label);
int rr_menu_keycap_width(const char *label);    /* the width rr_menu_keycap would draw, 0 for none */
/* A hint line such as "Enter: remap | Left/Right: page": the keys become key caps. Wider than `available`, it is drawn as
 * plain narrowed text. */
int rr_menu_last_line(void);      /* RR_MENU_LAST_LINE, lower under a line of buttons (a finger in use) */
int rr_menu_hints_width(const char *text);
void rr_menu_hints(SDL_Renderer *renderer, int ox, int oy, int unit, int x, int y, int available, const char *text,
                   int red, int green, int blue);
/* Touch and the mouse (Arthur, 26 December 2026: every menu by finger, on every system). While it draws, a page says where a row, a tile or a
 * button is, the variable that keeps the selection with its value there (NULL: none) and the key that then acts (a scancode;
 * RR_MENU_HOT_PAD: a pad's button; 0: selected only). The host reads it at the next press; drawing the menu again starts a new list. */
#define RR_MENU_HOTS 160
#define RR_MENU_HOT_PAD(button) (-1 - (button))
typedef struct { int x, y, w, h, *row, value, *row2, value2, key; bool *flag, on; } RrMenuHot;      /* output pixels */
void rr_menu_hot_begin(bool by_finger);             /* a new list; by_finger: the hints are drawn as buttons, without the names of keys nobody has there */
void rr_menu_hot_end(void);
bool rr_menu_hot_fresh(void);                      /* once per list: false until the menus are drawn again */
bool rr_menu_touch(void);
/* A button of w units, its word (already translated) in the middle: a press sends the key. */
void rr_menu_touch_button(SDL_Renderer *r, int ox, int oy, int unit, int x, int y, int w, const char *word, int key);
void rr_menu_hot(int ox, int oy, int unit, int x, int y, int w, int h, int *row, int value, int key);
void rr_menu_hot_also(int *row, int value);        /* the last one: a second variable */
void rr_menu_hot_flag(bool *flag, bool on);        /* the last one: a yes or no */
void rr_menu_shown_layout(int *ox, int *oy, int *unit);      /* where the panel was drawn last */
const RrMenuHot *rr_menu_hot_at(int x, int y);     /* NULL: none there */
const RrMenuHot *rr_menu_hot_edge(bool last);      /* the first or last row shown of the page's list */
bool rr_menu_more(bool below);                     /* the list goes on past its last (first) row shown: rr_menu_scroll_marks */
/* A notice over the game picture: a dark plate, centred, with an optional icon (-1: none). */
void rr_menu_plate(SDL_Renderer *renderer, int ox, int oy, int unit, int y, const char *text, int icon);
void rr_menu_header(SDL_Renderer *renderer, int ox, int oy, int unit, const char *title, const char *subtitle);
void rr_menu_header_compact(SDL_Renderer *renderer, int ox, int oy, int unit, const char *title, int icon);
/* D73: the pad in hand is a PlayStation's: its face buttons are named by their signs, in the names and in the hints. */
void rr_menu_pad_signs(bool on);
const char *rr_menu_pad_name(int button);   /* "L3", "Select", "D-pad up" (translated) */
/* The converter injects this version at build time, never from user settings. */
const char *rr_menu_build_label(void);
void rr_menu_build_footer(SDL_Renderer *renderer, int ox, int oy, int unit);

#ifdef __cplusplus
}
#endif

#endif
