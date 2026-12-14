/* Help (F1), controls pages (F2) and the machine's own page, drawn on the
 * shared menu canvas. The lines that belong to one machine come from its
 * adapter through the hooks of RrhkMachine. */
#ifndef SDL_MAIN_HANDLED
#define SDL_MAIN_HANDLED
#endif
#include <ctype.h>
#include <SDL.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "platform_io.h"
#include "retro_menu.h"
#include "display_settings.h"
#include "retro_keyboard.h"
#include "runtime_feedback.h"
#include "hostkit/hostkit_internal.h"
#include "hostkit/hostkit_session.h"

/* Short texts (Arthur, 7 December 2026: F1 lines ran into the second column): while the F1 page measures itself (help_page's pass
 * without a renderer), every text is compared with the room it is drawn in: a key's item with its column (or the whole line), a
 * line of « In this game » with what is left after its icon, a machine's own line with the panel's width. A text wider than its
 * room would be squeezed: counted, and the first one kept for the self-test (rrhk_help_overflow). */
static bool help_measuring;
static int help_squeezed;
static char help_squeezed_text[160];
static void help_fits(const char *text, int width, int room) {
    if (!help_measuring || width <= room) return;
    if (getenv("RR_HELP_FITS")) fprintf(stderr, "[help] squeezed: %s (%d of %d)\n", text, width, room);     /* every one, on request */
    if (!help_squeezed++) snprintf(help_squeezed_text, sizeof help_squeezed_text, "%s (%d of %d)", text, width, room);
}
int rrhk_help_overflow(char *first, size_t size) {
    if (first && size) snprintf(first, size, "%s", help_squeezed ? help_squeezed_text : "");
    return help_squeezed;
}

void rrhk_menu_line(const RrhkMenuCtx *ctx, int y, const char *text) {
    if (text) help_fits(rr_tr(text), rr_menu_text_width(rr_tr(text)), 228);
    rr_menu_text(ctx->renderer, ctx->ox, ctx->oy, ctx->unit, 14, y, text, RR_MENU_GOLD);
}

void rrhk_help_sound_line(const RrhkMenuCtx *ctx, int y) {
    rrhk_menu_line(ctx, y, rrhk.machine->audio_interpreted() ? rrhk_tr("Sound CPU: interpreter fallback", "CPU audio : secours interprete") :
                                                              rrhk_tr("Sound CPU: native code", "CPU audio : code natif"));
}

/* The rows of a page: the actions, player 1's two combinations and, on a gamepad page, the Gamepad row (divergence 10), then on
 * a machine with analog sticks the Stick dead zone row. */
static int stick_row(void) { return rrhk.gamepad_page && rrhk.machine->analog_sticks > 0 ? 1 : 0; }
/* 1.7.5: the machine's own rows of this player's gamepad page come first (RrhkMachine.pad_rows), then the kit's as before. */
const RrhkPadRow *rrhk_pad_row_at(int row) {
    const RrhkMachine *m = rrhk.machine;
    if (!rrhk.gamepad_page || !m->pad_rows || row < 0) return NULL;
    for (int i = 0, here = 0; i < m->pad_row_count; ++i)
        if (m->pad_rows[i].player == rrhk.player + 1 && m->pad_rows[i].count > 0 && here++ == row) return &m->pad_rows[i];
    return NULL;
}
int rrhk_pad_rows_here(void) {
    int count = 0;
    while (rrhk_pad_row_at(count)) ++count;
    return count;
}
int rrhk_action_row(void) { return rrhk.row - rrhk_pad_rows_here(); }
/* 1.7.6: every control page ends with Restore defaults. */
int rrhk_page_rows(void) {
    /* D53: player 1's combinations, the tenth (Rewind) only where it is offered: the other rows keep their places */
    return rrhk_pad_rows_here() + rrhk.machine->action_count + (rrhk.player ? 0 : RRHK_COMBO_ROWS + (rrhk_rewind_offered() ? 1 : 0)) +
           (rrhk.gamepad_page ? 1 : 0) +
           stick_row() + 1;
}
bool rrhk_device_row(void) { return rrhk.gamepad_page && rrhk.row == rrhk_page_rows() - 2 - stick_row(); }
bool rrhk_deadzone_row(void) { return stick_row() && rrhk.row == rrhk_page_rows() - 2; }
bool rrhk_restore_row(void) { return rrhk.row == rrhk_page_rows() - 1; }

/* A control page shows fourteen rows at once: the hint and the status line keep their place in the panel under them (fifteen, until 1.12.1, left the
 * status line under the panel, over the game's picture). Past them the
 * window follows the selected row, moving only when that row would leave it. */
enum { PAGE_ROWS = 14 };
enum { PAD_KEY_X = 184, PAD_KEY_WIDTH = 58 };      /* D48: a computer's gamepad page has a column for what the control presses */
#include "rrhk_padkeys.inc"
static int page_first;
int rrhk_page_scroll(void) {
    const int rows = rrhk_page_rows();
    if (rows <= PAGE_ROWS) return page_first = 0;
    if (rrhk.row < page_first) page_first = rrhk.row;
    if (rrhk.row >= page_first + PAGE_ROWS) page_first = rrhk.row - PAGE_ROWS + 1;
    if (page_first > rows - PAGE_ROWS) page_first = rows - PAGE_ROWS;
    if (page_first < 0) page_first = 0;
    return page_first;
}

/* D14's graphics rows (D57: a part of the options list): the machine's options, the kit's Filter, CRT style and CRT picture (D35),
 * Restore defaults. */
int rrhk_graphics_rows(void) {
    const int options = rrhk.machine->gfx_option_count;
    return (options < RRHK_MAX_GFX_OPTIONS ? options : RRHK_MAX_GFX_OPTIONS) + 4;
}

void rrhk_title_marks(const RrhkMenuCtx *c) {
    if (!rrhk.on_title) return;
    rr_menu_text(c->renderer, c->ox, c->oy, c->unit, 3, RR_MENU_TITLE_LINE, "<", RR_MENU_ACCENT);
    rr_menu_text_fit(c->renderer, c->ox, c->oy, c->unit, 245, RR_MENU_TITLE_LINE, 6, ">", RR_MENU_ACCENT);   /* past rr_menu_text's 242 */
}

static bool from_hub;                  /* the page was opened from the F2 tiles (defined with them, below) */
static int help_first;                 /* the F1 page's first unit shown (review B1, with its drawing below) */
static unsigned help_signature;         /* NEW-B: what the page held when drawn last */
static bool help_own;                   /* a machine's own help page (a computer's Tab) was drawn last */
/* The page rrhk_pages_goto chose: one of the machine's own, or a player's keyboard or gamepad. */
static void show_page(int control) {
    rrhk_page_at = rrhk.menu == RRHK_MENU_PAGE ? control : 0;
    if (rrhk.menu == RRHK_MENU_PAGE) control = 0;
    rrhk.player = control / 2; rrhk.gamepad_page = control % 2;
}
/* Control pages share their rows, so the selected row survives between them. */
void rrhk_turn_page(int step) {
    int control, before = rrhk.menu;
    rrhk.menu = rrhk_pages_goto(rrhk_pages_index() + step, &control);
    /* the wheel's page of the ring opens as its tile opens it; Esc goes back to the tiles */
    /* and on its title (rrhk.on_title): Left/Right go on turning the ring until Down, Enter or A enter the rows */
    if (rrhk.menu == RRHK_MENU_WHEEL) { rrhk_wheel_open(); rrhk.capturing = 0; rrhk.on_title = true; return; }
    show_page(control);
    rrhk.row = before == RRHK_MENU_CONTROLS && rrhk.menu == RRHK_MENU_CONTROLS ? SDL_min(rrhk.row, rrhk_page_rows() - 1) : 0;
    rrhk.capturing = 0; rrhk.status[0] = 0;
}

/* ---- The F2 menu (1.7.4): one tile per page, instead of pages turned with Left and Right ----
 * A tile for each player's keyboard and gamepad, one for the machine's own page when it has one (guns, DIP switches), one for
 * the options: the same pages, in the same order, as rrhk_pages_goto numbers them. Enter opens a page, Esc comes back to the
 * tiles, and Esc on the tiles goes back to where F2 was pressed (the game, or the Pause menu). A page opened another way (the
 * Guide button opens the options) closes as before. */
enum { HUB_COLUMNS = 5, HUB_LINES = 2, TILE_W = 44, TILE_H = 40, TILE_GAP = 2 };
static int hub_tile = -1, hub_parent, hub_first_line;   /* -1: the home tile (hub_home) */
static bool from_hub;
/* 1.9.0 (Arthur, 20 Nov 2026): the players' keyboard and pad tiles are grouped behind one Controls tile, first on the main
 * page; it opens their sub-page (the same tiles, the same pages and rules as before), Esc / B come back to the main page with
 * Controls selected. */
static bool hub_controls;
static bool quit_yes;
static bool asking_relaunch;          /* the question asks « Change this option? » (rrhk_relaunch_ask, below) */
static void relaunch_back(bool yes);

/* 1.7.6 to 1.14: a machine with a graphics page (D14) had one tile more; since D57 its rows are in Options. Multiplayer:
 * the Chat tile (in a session only). 1.9.0: the last tile quits, through the one "Quit? No / Yes" (No selected); No and Esc
 * come back to the tiles; the one before it restarts the game (Arthur, 19 Nov 2026). The order: ..., Graphics, Chat, Restart,
 * Quit (Quit stays last everywhere). */
/* Restart: what Shift+F1 and the pad's Restart combination do, through the same path (rrhk_hub_take_restart, read by the loop).
 * In multiplayer only the host has the tile (it restarts every seat at the same frame); a guest, and a machine that cannot
 * restart inside a session (the N64), have none. */
static bool hub_restart_offered(void) {
    return !rrhk_session_active() || (!rrhk_session_guest() && !rrhk.machine->session_no_restart);
}
static bool restart_asked;
bool rrhk_hub_take_restart(void) { const bool asked = restart_asked; restart_asked = false; return asked; }
/* The tiles after the pages, in their order: Graphics, Chat, then (multiplayer in turns, session ABI 9) Pass the controller for
 * the player who holds it, Give the controller (the host, to any seat) and Everyone at once / Take turns (the host, in a match
 * with shared controls), then Restart and Quit, last everywhere (Arthur, 20 Nov 2026). The calls are the kit's
 * (rrhk_session_pass, rrhk_session_set_sharing); what they change comes back from the worker on every seat. */
/* 1.9.0: the Display mode tile, after the pages (Arthur, 20 Nov 2026: a shortcut, he changes it often): each press is F4,
 * rrhk_cycle_display (the next mode at once, saved as F4 and the options save it); its picture is the current mode. Each
 * player's own in a match, as F4: only the picture changes. */
enum { HUB_CHAT = -4, HUB_QUIT = -5, HUB_RESTART = -6, HUB_PASS = -7, HUB_GIVE = -8, HUB_SHARING = -9,
       HUB_DISPLAY = -10, HUB_CONTROLS = -11, HUB_WHEEL = -12, HUB_PAGE2 = -13, HUB_GUN = -14, HUB_SAVES = -15, HUB_EXTRAS = 10 };
static int hub_extras(int kinds[HUB_EXTRAS]) {
    int n = 0;
    const int sharing = rrhk_session_sharing(), holder = rrhk_session_holder();
    const bool host = rrhk_session_active() && !rrhk_session_guest();
    if (rrhk_chat_offered()) kinds[n++] = HUB_CHAT;
    if (holder >= 0 && holder == rrhk_session_seat()) kinds[n++] = HUB_PASS;
    if (host && holder >= 0 && rrhk_session_seats() > 1) kinds[n++] = HUB_GIVE;
    if (host && (sharing == RRHK_SHARING_EVERYONE || sharing == RRHK_SHARING_TURNS)) kinds[n++] = HUB_SHARING;
    if (hub_restart_offered()) kinds[n++] = HUB_RESTART;
    kinds[n++] = HUB_QUIT;
    return n;
}
static int hub_control_pages(void) { return 2 * rrhk.machine->players(); }
/* The machine page that is how the players aim: the gun page (a machine that declares a gun has it first, D46) or a mouse game's
 * Pointer page (D47); its index among the machine's pages, -1 for none. The Controls sub-page has a tile for it too (Arthur,
 * 4 December 2026: the gun page was reached only by turning the ring from a pad page). */
static int hub_aim_page(void) {
    for (int p = 0; rrhk_machine_page(p); ++p) {
        const RrhkPage *page = rrhk_machine_page(p);
        if (page == &rrhk_motion_page || page == &rrhk_pointer_page || (p == 0 && rrhk.machine->pointer)) return p;
    }
    return -1;
}
/* The main page's tiles in their order (Arthur, 7 December 2026, for every machine: Controls, Display, Options, Saves, Restart,
 * Quit): Controls, Display, Options, the machine's own pages but the gun or pointer page (its DIP switches, a second page), Saves
 * where the states can be kept in slots (D60), a match's tiles (Chat, Pass, Give, Sharing), Restart, Quit. Each: its kind (a
 * HUB_* tile, -2 the options, -1 or HUB_PAGE2 the machine's pages) and the page it opens, as rrhk_pages_goto numbers them. The
 * Controls sub-page: the players' pages, then the wheel and the pedals (D40) where they are offered (D46), then the gun or pointer
 * page: the ring's order. The gun or pointer page has its tile in Controls only (Arthur, 4 December 2026). */
typedef struct { int kind, page; } HubTile;
enum { HUB_MOST = 24 };
static int hub_main(HubTile *out) {
    const int controls = hub_control_pages(), pages = rrhk_hub_pages_count(), aim = hub_aim_page();
    int n = 0, kinds[HUB_EXTRAS];
    out[n++] = (HubTile){HUB_CONTROLS, -1};
    out[n++] = (HubTile){HUB_DISPLAY, -1};
    out[n++] = (HubTile){-2, pages - 1};
    for (int p = controls; p < pages - 1 && n < HUB_MOST; ++p)
        if (p - controls != aim) out[n++] = (HubTile){p == controls ? -1 : HUB_PAGE2, p};
    if (rrhk_saves_offered()) out[n++] = (HubTile){HUB_SAVES, -1};
    const int extras = hub_extras(kinds);
    for (int e = 0; e < extras && n < HUB_MOST; ++e) out[n++] = (HubTile){kinds[e], -1};
    return n;
}
static int hub_tiles(void) {
    if (hub_controls) return hub_control_pages() + (rrhk_wheel_offered() ? 1 : 0) + (hub_aim_page() >= 0 ? 1 : 0);
    HubTile tiles[HUB_MOST];
    return hub_main(tiles);
}
/* The home tile, where F2 opens, a tile out of range or Esc from the Controls sub-page lands: Controls, the first tile of both. */
static int hub_home(void) { return 0; }
/* The page a tile opens, as rrhk_pages_goto numbers them (players first, then the machine's pages, then the options). */
static int hub_page(int tile) {
    if (hub_controls) return tile;
    HubTile tiles[HUB_MOST];
    const int n = hub_main(tiles);
    return tile >= 0 && tile < n ? tiles[tile].page : -1;
}
/* What a tile is: a control page (its number: player * 2 + gamepad), the machine's page (-1), the options (-2), or one of the
 * other tiles (HUB_*). */
static int hub_kind(int tile) {
    const int controls = hub_control_pages();
    if (hub_controls) return tile < controls ? tile : tile == controls && rrhk_wheel_offered() ? HUB_WHEEL : HUB_GUN;
    HubTile tiles[HUB_MOST];
    const int n = hub_main(tiles);
    return tile >= 0 && tile < n ? tiles[tile].kind : HUB_QUIT;
}
/* For the self-tests: the main page's tile of a kind (by name: "controls", "display", "options", "machine", "saves", "chat",
 * "restart", "quit"), -1 for none; and how the tiles stand in lines (the count of each, the first line first). */
int rrhk_hub_tile_of(const char *name) {
    static const struct { const char *name; int kind; } names[] = {{"controls", HUB_CONTROLS}, {"display", HUB_DISPLAY},
        {"options", -2}, {"machine", -1}, {"saves", HUB_SAVES}, {"chat", HUB_CHAT}, {"restart", HUB_RESTART}, {"quit", HUB_QUIT}};
    HubTile tiles[HUB_MOST];
    const int n = hub_main(tiles);
    for (size_t i = 0; i < sizeof names / sizeof names[0]; ++i)
        if (!strcmp(names[i].name, name))
            for (int t = 0; t < n; ++t)
                if (tiles[t].kind == names[i].kind || (names[i].kind == -1 && tiles[t].kind == HUB_PAGE2)) return t;   /* "machine": its first */
    return -1;
}
static void hub_leave(void) { rrhk.menu = 0; rrhk.parent_menu = 0; hub_parent = 0; from_hub = false; hub_controls = false; }
/* A page of rrhk_pages_goto's numbering, opened from the tiles: its first row, nothing captured; Esc comes back to the tiles. */
static void hub_goto(int page) {
    int control;
    rrhk.menu = rrhk_hub_pages_goto(page, &control);
    show_page(control);
    rrhk_pad_key_close();
    rrhk.row = 0; rrhk.capturing = 0; rrhk.status[0] = 0; rrhk.parent_menu = 0;
    from_hub = true;
}
static int give_row;
static void hub_open(int tile) {
    const int kind = hub_kind(tile);
    if (kind == HUB_CONTROLS) { hub_controls = true; hub_tile = hub_first_line = 0; return; }
    if (kind == HUB_SAVES) { rrhk_saves_open(); return; }           /* Esc / B come back here */
    if (kind == HUB_WHEEL) { rrhk_wheel_open(); return; }
    if (kind == HUB_GUN) { hub_goto(hub_control_pages() + hub_aim_page()); return; }   /* the gun or pointer page; Esc comes back here */
    if (kind == HUB_DISPLAY) { rrhk_cycle_display(); return; }     /* the menu stays: the tile shows the new mode */
    if (kind == HUB_QUIT) { rrhk_quit_ask(); return; }
    if (kind == HUB_RESTART) { hub_leave(); restart_asked = true; return; }   /* the loop restarts at its next frame */
    /* Multiplayer: the Chat tile closes the menu (the pause it asked for ends) and opens the chat's entry, with the on-screen
     * keyboard when player 1 has a gamepad. */
    if (kind == HUB_CHAT) { hub_leave(); rrhk_chat_begin(rrhk.pads[0] != NULL); return; }
    if (kind == HUB_PASS) { hub_leave(); rrhk_session_pass(-1); return; }
    if (kind == HUB_SHARING) {
        hub_leave();
        rrhk_session_set_sharing(rrhk_session_sharing() == RRHK_SHARING_TURNS ? RRHK_SHARING_EVERYONE : RRHK_SHARING_TURNS);
        return;
    }
    if (kind == HUB_GIVE) {             /* the chooser: the next seat after the holder is selected */
        const int seats = rrhk_session_seats();
        give_row = seats > 0 ? (rrhk_session_holder() + 1) % seats : 0;
        rrhk.menu = RRHK_MENU_GIVE; rrhk.parent_menu = 0;
        return;
    }
    hub_goto(hub_page(tile));
}
/* The Controls sub-page has four tiles a line, two players a line (Arthur: P3 under P1). The main page balances its lines
 * (Arthur, 7 December 2026: never five and one): one line up to three tiles, then as few lines of at most five as hold them, at
 * least two, the first ones as full as the tiles allow (6: 3 + 3, 4: 2 + 2, 5: 3 + 2, 7: 4 + 3), each centred. */
static int hub_columns(void) {
    if (hub_controls) return 4;
    const int tiles = hub_tiles();
    if (tiles <= 3) return tiles > 0 ? tiles : 1;
    int lines = (tiles + HUB_COLUMNS - 1) / HUB_COLUMNS;
    if (lines < 2) lines = 2;
    return (tiles + lines - 1) / lines;
}
int rrhk_hub_lines(int *counts, int most) {
    const int tiles = hub_tiles(), columns = hub_columns();
    int lines = 0;
    for (int first = 0; first < tiles && lines < most; first += columns)
        counts[lines++] = tiles - first < columns ? tiles - first : columns;
    return lines;
}
/* For the self-test and the drawing: the sub-page is open, the selected tile, the header (MENU, or CONTROLS on the sub-page). */
bool rrhk_hub_in_controls(void) { return hub_controls; }
int rrhk_hub_selected(void) { return hub_tile; }
const char *rrhk_hub_title(void) { return rr_tr(hub_controls ? "Controls" : "Menu"); }
void rrhk_hub_key(SDL_Scancode key) {
    const int tiles = hub_tiles(), columns = hub_columns();
    if (hub_tile < 0 || hub_tile >= tiles) hub_tile = hub_home();
    if (key == SDL_SCANCODE_LEFT) hub_tile = (hub_tile + tiles - 1) % tiles;
    else if (key == SDL_SCANCODE_RIGHT) hub_tile = (hub_tile + 1) % tiles;
    else if (key == SDL_SCANCODE_UP && hub_tile >= columns) hub_tile -= columns;
    else if (key == SDL_SCANCODE_DOWN && hub_tile + columns < tiles) hub_tile += columns;
    else if (key == SDL_SCANCODE_DOWN && hub_tile / columns < (tiles - 1) / columns) hub_tile = tiles - 1;   /* a shorter last line */
    else if (key == SDL_SCANCODE_RETURN || key == SDL_SCANCODE_KP_ENTER) hub_open(hub_tile);
}
static void hub_draw(const RrhkMenuCtx *ctx) {
    const RrhkMachine *m = rrhk.machine;
    SDL_Renderer *ren = ctx->renderer;
    const int ox = ctx->ox, oy = ctx->oy, unit = ctx->unit;
    const int tiles = hub_tiles(), columns = hub_columns(), lines = (tiles + columns - 1) / columns;
    if (hub_tile < 0 || hub_tile >= tiles) hub_tile = hub_home();
    /* A link session (the handhelds' cable, 1.9.0): every PC runs every console; the subtitle says which one is this player's. */
    char seat_line[40] = "";
    if (rrhk_session_link() && rrhk_session_seat() >= 0) snprintf(seat_line, sizeof seat_line, rr_tr("You are P%d"), rrhk_session_seat() + 1);
    rr_menu_header(ren, ox, oy, unit, rrhk_hub_title(), seat_line[0] ? seat_line : NULL);
    const int display = rrhk.fullscreen >= 0 && rrhk.fullscreen < 4 ? rrhk.fullscreen : 0;
    /* 1.9.0: two lines of tiles fit over the name of the selected one; past them (four players, a graphics page and Quit: three
     * lines) the tiles scroll, two lines around the selected one, ^ and v at the right edge when more lie above or below. */
    const int shown = lines < HUB_LINES ? lines : HUB_LINES;
    if (hub_tile / columns < hub_first_line) hub_first_line = hub_tile / columns;
    if (hub_tile / columns >= hub_first_line + shown) hub_first_line = hub_tile / columns - shown + 1;
    if (hub_first_line > lines - shown) hub_first_line = lines - shown;
    if (hub_first_line < 0) hub_first_line = 0;
    const int top = shown > 1 ? 38 : 44;
    rr_menu_scroll_marks(ren, ox, oy, unit, top, top + (shown - 1) * (TILE_H + TILE_GAP) + TILE_H - 10, hub_first_line > 0,
                         hub_first_line + shown < lines);
    char label[16], title[80], value[80];
    for (int i = hub_first_line * columns; i < tiles && i < (hub_first_line + shown) * columns; ++i) {
        /* The main page centres each line (Restart and Quit under the others); the sub-page keeps the first line's grid, so a
         * third player's keyboard and pad come under the first player's. */
        const int line = i / columns, in_line = line == lines - 1 ? tiles - line * columns : columns;
        const int across = hub_controls ? (tiles < columns ? tiles : columns) : in_line;
        const int x = (256 - across * TILE_W - (across - 1) * TILE_GAP) / 2 + (i % columns) * (TILE_W + TILE_GAP);
        const int y = top + (line - hub_first_line) * (TILE_H + TILE_GAP), kind = hub_kind(i);
        const bool selected = i == hub_tile;
        if (selected) {
            rr_menu_box(ren, ox, oy, unit, x - 1, y - 1, TILE_W + 2, TILE_H + 2, RR_MENU_GOLD, 255);
            rr_menu_box(ren, ox, oy, unit, x, y, TILE_W, TILE_H, RR_MENU_ACCENT, 255);
            rr_menu_box(ren, ox, oy, unit, x + 1, y + 1, TILE_W - 2, TILE_H - 2, RR_MENU_SELECT, 255);
        } else {
            rr_menu_box(ren, ox, oy, unit, x, y, TILE_W, TILE_H, RR_MENU_SHADE, 255);
            rr_menu_box(ren, ox, oy, unit, x + 1, y + 1, TILE_W - 2, TILE_H - 2, 26, 24, 20, 255);
        }
        const RrhkPage *aim = kind == HUB_GUN ? rrhk_machine_page(hub_aim_page()) : NULL;
        const int icon = kind == HUB_SAVES ? RR_ICON_SAVES : kind == HUB_CONTROLS ? RR_ICON_CONTROLS : kind == HUB_WHEEL ? RR_ICON_WHEEL :
            kind == HUB_GUN ? (aim == &rrhk_motion_page ? RR_ICON_MOUSE : RR_ICON_PISTOL) :
            kind == HUB_DISPLAY ? RR_ICON_DISPLAY_WINDOW + display :
            kind == HUB_PASS ? RR_ICON_PASS : kind == HUB_GIVE ? RR_ICON_GIVE : kind == HUB_SHARING ? RR_ICON_SHARING :
            kind == -6 ? RR_ICON_RESTART : kind == -5 ? RR_ICON_EXIT : kind == -4 ? RR_ICON_CHAT : kind == -2 ? RR_ICON_OPTIONS : kind == -1 || kind == HUB_PAGE2 ? RR_ICON_SWITCHES :
            kind % 2 ? RR_ICON_GAMEPAD : RR_ICON_KEYBOARD;
        rr_menu_icon(ren, ox, oy, unit, x + (TILE_W - rr_menu_icon_width(icon)) / 2, y + (kind >= 0 ? 4 : 11), icon, !selected);
        if (kind >= 0) {
            snprintf(label, sizeof label, rr_tr("P%d"), kind / 2 + 1);
            const int width = rr_menu_block_width(label, 1);
            if (selected) rr_menu_block(ren, ox, oy, unit, x + (TILE_W - width) / 2, y + 28, 1, label, RR_MENU_ACCENT);
            else rr_menu_block(ren, ox, oy, unit, x + (TILE_W - width) / 2, y + 28, 1, label, RR_MENU_HINT);
        }
    }
    /* Under the tiles: what the selected one is, and for a gamepad which controller that player has. */
    const int y = top + shown * (TILE_H + TILE_GAP) + 4;
    rr_menu_box(ren, ox, oy, unit, 14, y, 228, 1, RR_MENU_SHADE, 255);
    const int kind = hub_kind(hub_tile);
    if (kind >= 0) snprintf(title, sizeof title, rr_tr(kind % 2 ? "Player %d - Gamepad" : "Player %d - Keyboard"), kind / 2 + 1);
    else if (kind == HUB_DISPLAY) snprintf(title, sizeof title, rr_tr("F4 Display: %s"), rrhk_display_name(display));
    else if (kind == HUB_CONTROLS) snprintf(title, sizeof title, "%s", rr_tr("Controls"));
    else if (kind == HUB_SAVES) snprintf(title, sizeof title, "%s", rr_tr("Saves"));
    else if (kind == HUB_WHEEL) snprintf(title, sizeof title, "%s", rr_tr("Wheel and pedals"));
    else {
        /* A page's title names the converter ("Retro-Recomp - Gun"): under the tiles the page alone is named. */
        const char *name = rr_tr(kind == HUB_PASS ? "Pass the controller" : kind == HUB_GIVE ? "Give the controller" :
                                 kind == HUB_SHARING ? (rrhk_session_sharing() == RRHK_SHARING_TURNS ? "Everyone at once" : "Take turns") :
                                 kind == -6 ? "Restart the game" : kind == -5 ? "Quit the game" : kind == -4 ? "Chat" : kind == -2 ? "Options" :
                                 rrhk_machine_page(kind == HUB_GUN ? hub_aim_page() : kind == HUB_PAGE2)->title);
        if (!strncmp(name, "Retro-Recomp - ", 15)) name += 15;
        snprintf(title, sizeof title, "%s", name);
    }
    int width = rr_menu_text_width(title); if (width > 228) width = 228;
    rr_menu_text_fit(ren, ox, oy, unit, 128 - width / 2, y + 6, 228, title, RR_MENU_ACCENT);
    if (kind >= 0 && kind % 2) {
        char pad[60];
        rrhk_pad_value(pad, sizeof pad, kind / 2);
        snprintf(value, sizeof value, "%s: %s", rr_tr("Gamepad"), pad);
        width = rr_menu_text_width(value); if (width > 228) width = 228;
        rr_menu_text_fit(ren, ox, oy, unit, 128 - width / 2, y + 18, 228, value, RR_MENU_HINT);
    }
    rr_menu_hints(ren, ox, oy, unit, 14, RR_MENU_LAST_LINE, 228, rr_tr("Arrows: choose | Enter: open | Esc: close"), RR_MENU_HINT);
}

/* F2 opens the menu of tiles from the game, the help or the Pause menu, and closes F2 from the tiles or from any page. */
void rrhk_toggle_settings(void) {
    rrhk.capturing = 0;
    if (rrhk.menu == RRHK_MENU_FIT) rrhk.menu = RRHK_MENU_OPTIONS;      /* D65: the bar is its options page's: closed with it */
    if (rrhk.menu == RRHK_MENU_HUB || rrhk.menu == RRHK_MENU_WHEEL || rrhk.menu == RRHK_MENU_SAVES || (from_hub && rrhk_pages_ring(rrhk.menu))) {
        rrhk.menu = hub_parent; rrhk.parent_menu = 0; hub_parent = 0; from_hub = false;
    } else if (rrhk_pages_open(rrhk.menu)) rrhk_close_menu();      /* a page opened by itself (the Guide button) */
    else {
        hub_parent = rrhk.menu == RRHK_MENU_PAUSE ? RRHK_MENU_PAUSE : 0;
        rrhk.menu = RRHK_MENU_HUB; rrhk.parent_menu = 0; from_hub = false;
        rrhk.player = rrhk.gamepad_page = rrhk.row = hub_first_line = 0;
        hub_controls = false;
        hub_tile = hub_home();         /* Controls (Arthur, 7 December 2026; until then the save menu where it was offered) */
    }
}

/* Esc, B: back to the menu this one was opened from (the tiles for one of their pages), or to the game. */
void rrhk_close_menu(void) {
    if (rrhk.menu == RRHK_MENU_HELP) help_first = 0;      /* the F1 page opens again at its top */
    if (rrhk.menu == RRHK_MENU_GIVE || rrhk.menu == RRHK_MENU_WHEEL || rrhk.menu == RRHK_MENU_SAVES) { rrhk.menu = RRHK_MENU_HUB; rrhk.parent_menu = 0; return; }
    if (rrhk.menu == RRHK_MENU_FIT) { rrhk_fit_close(); return; }        /* D65: back to its row of the options */
    if (rrhk.menu == RRHK_MENU_QUIT && asking_relaunch) { relaunch_back(false); return; }
    if (rrhk.menu == RRHK_MENU_HUB && hub_controls) { hub_controls = false; hub_first_line = 0; hub_tile = hub_home(); return; }  /* Controls */
    if (rrhk.menu == RRHK_MENU_HUB) { rrhk.menu = hub_parent; hub_parent = 0; rrhk.parent_menu = 0; from_hub = false; return; }
    if (from_hub && rrhk_pages_ring(rrhk.menu)) { rrhk.menu = RRHK_MENU_HUB; rrhk.parent_menu = 0; return; }   /* G5: F1 too */
    rrhk.menu = rrhk.parent_menu;
    rrhk.parent_menu = 0;
}

#include "rrhk_fit.inc"             /* D65: « Fit the picture », the bar at the bottom */

/* ---- Give the controller (1.9.0, turns): the host chooses the seat; Enter gives, Esc and B come back to the tiles ---- */
void rrhk_give_key(SDL_Scancode key) {
    const int seats = rrhk_session_seats();
    if (seats <= 0) { rrhk_close_menu(); return; }
    if (key == SDL_SCANCODE_UP || key == SDL_SCANCODE_LEFT) give_row = (give_row + seats - 1) % seats;
    else if (key == SDL_SCANCODE_DOWN || key == SDL_SCANCODE_RIGHT) give_row = (give_row + 1) % seats;
    else if (key == SDL_SCANCODE_RETURN || key == SDL_SCANCODE_KP_ENTER) {
        hub_leave();
        rrhk_session_pass(give_row);
    }
}
static void give_draw(SDL_Renderer *ren, int ox, int oy, int unit) {
    const int seats = rrhk_session_seats(), holder = rrhk_session_holder();
    const int X = 48, W = 160, H = 30 + 14 * (seats > 0 ? seats : 1), Y = (192 - H) / 2;
    SDL_SetRenderDrawBlendMode(ren, SDL_BLENDMODE_BLEND);
    rr_menu_box(ren, ox, oy, unit, 0, 0, 256, 192, 0, 0, 0, 150);      /* G1: the veil on the canvas only, the game around it */
    rr_menu_box(ren, ox, oy, unit, X - 1, Y - 1, W + 2, H + 2, RR_MENU_SHADE, 255);
    rr_menu_box(ren, ox, oy, unit, X, Y, W, H, RR_MENU_PANEL_RGB, 255);
    rr_menu_box(ren, ox, oy, unit, X - 1, Y - 1, W + 2, 2, RR_MENU_GOLD, 255);
    rr_menu_icon(ren, ox, oy, unit, X + 6, Y + 6, RR_ICON_GIVE, false);
    const char *title = rr_tr("Give the controller");
    rr_menu_text_fit(ren, ox, oy, unit, X + 42, Y + 10, W - 48, title, RR_MENU_GOLD);
    char row[80];
    for (int i = 0; i < seats; ++i) {
        const int y = Y + 28 + i * 14;
        snprintf(row, sizeof row, "P%d  %s", i + 1, rrhk_session_seat_name(i));
        if (i == give_row) {
            rr_menu_box(ren, ox, oy, unit, X + 8, y - 2, W - 16, 13, RR_MENU_ACCENT, 255);
            rr_menu_box(ren, ox, oy, unit, X + 9, y - 1, W - 18, 11, RR_MENU_SELECT, 255);
        }
        rr_menu_text_fit(ren, ox, oy, unit, X + 14, y, W - 40, row, i == give_row ? RR_MENU_ACCENT : RR_MENU_HINT);
        if (i == holder) rr_menu_text_plain(ren, ox, oy, unit, X + W - 22, y, 12, "*", RR_MENU_GOLD);   /* has it now */
    }
}

/* ---- Quit? (1.7.4): Esc in play and the Quit combination ask before the game closes ----
 * Drawn by the kit like every menu, never a window of the system. "No" is selected when it opens. */
/* The question has two kinds: Quit (above) and, in a multiplayer session (ABI 9), the host's « Change this option? » before a
 * key that changes the run relaunches the match for everyone (Arthur, 20 Nov 2026). Its No (or Esc, B) drops the key; its Yes
 * gives the same key back to the loop once (SDL_PushEvent), which then goes on to the machine exactly as before: the session
 * sees the options change and relaunches. A machine page that changes the run (DIP switches) asks once while it is open. */
static bool relaunch_pass, relaunch_page_ok;
static SDL_Scancode relaunch_key;
static int relaunch_menu, relaunch_parent;
bool rrhk_relaunch_ask(SDL_Scancode key) {
    if (relaunch_pass && key == relaunch_key) { relaunch_pass = false; return false; }
    if (rrhk.menu == RRHK_MENU_PAGE && relaunch_page_ok) return false;
    if (rrhk.menu == RRHK_MENU_QUIT) return true;
    relaunch_key = key; relaunch_menu = rrhk.menu; relaunch_parent = rrhk.parent_menu;
    asking_relaunch = true; quit_yes = false;
    rrhk.menu = RRHK_MENU_QUIT; rrhk.capturing = 0;
    return true;
}
/* No, Esc or B on the relaunch question: back where the key was pressed, nothing changed. */
static void relaunch_back(bool yes) {
    rrhk.menu = relaunch_menu; rrhk.parent_menu = relaunch_parent; asking_relaunch = false;
    if (!yes) return;
    if (relaunch_menu == RRHK_MENU_PAGE) relaunch_page_ok = true;
    relaunch_pass = true;
    SDL_Event again;
    SDL_zero(again);
    again.type = SDL_KEYDOWN; again.key.state = SDL_PRESSED; again.key.keysym.scancode = relaunch_key;
    SDL_PushEvent(&again);
}
bool rrhk_relaunch_asking(void) { return asking_relaunch; }

void rrhk_quit_ask(void) {
    if (rrhk.menu == RRHK_MENU_QUIT) return;
    asking_relaunch = false;
    /* No and Esc come back to the Pause menu or (1.9.0) to the F2 tiles it was asked from, else to the game */
    rrhk.parent_menu = rrhk.menu == RRHK_MENU_PAUSE || rrhk.menu == RRHK_MENU_HUB ? rrhk.menu : 0;
    rrhk.menu = RRHK_MENU_QUIT; rrhk.capturing = 0;
    quit_yes = false;
}
/* true: the player chose Yes. */
bool rrhk_quit_key(SDL_Scancode key) {
    if (key == SDL_SCANCODE_LEFT || key == SDL_SCANCODE_RIGHT || key == SDL_SCANCODE_UP || key == SDL_SCANCODE_DOWN) quit_yes = !quit_yes;
    else if (key == SDL_SCANCODE_RETURN || key == SDL_SCANCODE_KP_ENTER) {
        if (asking_relaunch) { relaunch_back(quit_yes); return false; }
        if (quit_yes) return true;
        rrhk_close_menu();
    }
    return false;
}
static void quit_draw(SDL_Renderer *ren, int ox, int oy, int unit) {
    /* In a network match (1.9.0) the question says what Yes does: the host ends the match, a guest leaves it, and either way
     * it ends for everyone (a guest's leave is BYE_LEFT, which stops the match for all). The box is wider and taller there. */
    const bool session = rrhk_session_active() || asking_relaunch;
    const int X = session ? 33 : 58, Y = session ? 58 : 62, W = session ? 190 : 140, H = session ? 70 : 62;
    const char *word = rr_tr(asking_relaunch ? "Change this option" : !session ? "Quit" :
                             rrhk_session_guest() ? "Leave the match" : "End the match");
    char title[64];
    SDL_SetRenderDrawBlendMode(ren, SDL_BLENDMODE_BLEND);
    rr_menu_box(ren, ox, oy, unit, 0, 0, 256, 192, 0, 0, 0, 150);      /* G1: the veil on the canvas only, the game around it */
    rr_menu_box(ren, ox, oy, unit, X - 1, Y - 1, W + 2, H + 2, RR_MENU_SHADE, 255);
    rr_menu_box(ren, ox, oy, unit, X, Y, W, H, RR_MENU_PANEL_RGB, 255);
    rr_menu_box(ren, ox, oy, unit, X - 1, Y - 1, W + 2, 2, RR_MENU_GOLD, 255);
    rr_menu_icon(ren, ox, oy, unit, X + 8, Y + 14, RR_ICON_LOGO, false);
    /* the title after the mark, 8 units left at the right: large where it fits, else small and level with the mark's middle */
    const int left = X + 8 + rr_menu_icon_width(RR_ICON_LOGO) + 5, room = X + W - 8 - left;
    snprintf(title, sizeof title, "%s ?", word);
    if (rr_menu_block_width(title, 2) > room && rr_menu_block_width(title, 1) > room) snprintf(title, sizeof title, "%s", word);
    const bool small = rr_menu_block_width(title, 2) > room;
    rr_menu_block(ren, ox, oy, unit, left, small ? Y + 16 : Y + 14, small ? 1 : 2, title, RR_MENU_GOLD);
    if (session) {
        const char *line = rr_tr(asking_relaunch ? "The game restarts for everyone." : "It ends for everyone.");
        rr_menu_block(ren, ox, oy, unit, X + (W - rr_menu_block_width(line, 1)) / 2, Y + 32, 1, line, RR_MENU_HINT);
    }
    for (int i = 0; i < 2; ++i) {
        const bool selected = (i == 1) == quit_yes;
        const int x = X + (W - 108) / 2 + i * 58, y = Y + (session ? 46 : 38);
        const char *label = rr_tr(i ? "Yes" : "No");
        const int width = rr_menu_block_width(label, 1);
        if (selected) {
            rr_menu_box(ren, ox, oy, unit, x, y, 50, 15, RR_MENU_GOLD, 255);
            rr_menu_box(ren, ox, oy, unit, x + 1, y + 1, 48, 13, RR_MENU_SELECT, 255);
            rr_menu_block(ren, ox, oy, unit, x + (50 - width) / 2, y + 5, 1, label, RR_MENU_ACCENT);
        } else {
            rr_menu_box(ren, ox, oy, unit, x, y, 50, 15, RR_MENU_SHADE, 255);
            rr_menu_box(ren, ox, oy, unit, x + 1, y + 1, 48, 13, 26, 24, 20, 255);
            rr_menu_block(ren, ox, oy, unit, x + (50 - width) / 2, y + 5, 1, label, RR_MENU_HINT);
        }
    }
    rr_menu_end(ren);
}

/* G3 and G11 (Arthur, 6 December 2026): the head of the F1 page and of the options, centred: RETRO-RECOMP in block letters,
 * the page's name under it; the body starts at RRHK_TITLE_BODY. */
void rrhk_menu_title(const RrhkMenuCtx *c, const char *page) {
    static const char *const name = "RETRO-RECOMP";
    rr_menu_block(c->renderer, c->ox, c->oy, c->unit, 128 - rr_menu_block_width(name, 1) / 2, 11, 1, name, RR_MENU_GOLD);
    if (!page) return;
    int width = rr_menu_text_width(page); if (width > 228) width = 228;
    rr_menu_text_plain(c->renderer, c->ox, c->oy, c->unit, 128 - width / 2, 18, 228, page, RR_MENU_HINT);
}

/* A part's title, in capitals, and a rule after it (the options list's parts, the F1 page's « IN THIS GAME »). */
void rrhk_menu_part_title(const RrhkMenuCtx *c, int y, const char *translated) {
    char name[48];
    rr_menu_ascii_text(translated, name, sizeof name);
    for (char *p = name; *p; ++p) if (*p >= 'a' && *p <= 'z') *p = (char)(*p - 'a' + 'A');
    const int width = rr_menu_text_width(name);
    rr_menu_text_plain(c->renderer, c->ox, c->oy, c->unit, 14, y, 150, name, RR_MENU_ACCENT);
    rr_menu_box(c->renderer, c->ox, c->oy, c->unit, 18 + width, y + 5, 224 - width, 1, RR_MENU_SHADE, 255);
}

/* G11: each key of the help is an item, « [key] Function » (the key first since 7 December 2026, Arthur). The help's lines keep
 * their catalogue form, « F5  Reduce sprite flicker » or several keys on a line (« P  Pause | Enter  Start »): a part that starts
 * with a key (a function key, a key followed by two spaces, a combination with '+') gives that key its cap; any other part is
 * plain text. */
size_t rrhk_help_cap_size(void) { return sizeof(RrhkHelpCap); }      /* a check ties it to the limit (RRHK_HELP_CAP_MAX) */
static bool help_key(const char *part, size_t length, size_t *key) {
    size_t n = 0;
    while (n < length && part[n] != ' ') ++n;
    if (!n || n >= length || n > RRHK_HELP_CAP_MAX) return false;       /* "Ctrl+Umschalt+F1" is the longest key (a computer's restart, in German); longer: plain text */
    const bool function = part[0] == 'F' && n >= 2 && part[1] >= '0' && part[1] <= '9';
    const bool spaced = n + 1 < length && part[n + 1] == ' ';
    if (!function && !spaced && !memchr(part, '+', n)) return false;
    *key = n;
    return true;
}
/* A computer's help (R26, Arthur 6 December 2026): while F1-F10 are the machine's, each Retro-Recomp function key the page names is under
 * Ctrl ("F8  Save game state" is Ctrl+F8): F1-F10 and F12 (the fallback hints), with a modifier before it ("Shift+F1" is Ctrl+Shift+F1);
 * F11 (Pause) stays. The lines are the ones every machine shows, so no machine has a text of its own to keep in step. */
static size_t help_fkey_length(const char *part) {
    const char *q = part;
    while (isalpha((unsigned char)*q)) ++q;
    if (q > part && *q == '+') ++q; else q = part;
    if (*q != 'F' || !isdigit((unsigned char)q[1])) return 0;
    int number = 0;
    for (++q; isdigit((unsigned char)*q); ++q) number = number * 10 + (*q - '0');
    return ((number >= 1 && number <= 10) || number == 12) && (*q == ' ' || *q == ':' || !*q) ? (size_t)(q - part) : 0;
}
static void ctrl_put(char *out, size_t size, size_t *used, const char *text, size_t length) {
    const size_t room = size - 1 - *used, copy = length < room ? length : room;
    memcpy(out + *used, text, copy);
    *used += copy;
}
/* The text itself when the host's function keys are the plain ones; else a copy in `out` with Ctrl+ before each of them. Used by the help
 * page, the options rows and the notice of the fallback hints, so the same words name the same keys everywhere. Two keys in a row that follow
 * each other ("F8  Save | F9  Load") share one cap: "Ctrl+F8/F9  Save | Load" (a line holds one cap less, and the German text still fits). */
/* D55: a translated line of the kit's keys (« Tab  Fast-forward | `  Max speed | M  Mute », « M  Mute | Y  Chat ») as a computer
 * has them: Ctrl+ before each key, Ctrl+Alt+ before the chat's Y; with `alt` (kit_keys_alt: the Spectrum) Ctrl+Alt+ before each,
 * T for Tab and S for M. Unchanged elsewhere. */
static const char *kit_keys_line(const char *text, bool computer, bool alt, char *out, size_t size) {
    if (!computer || !size) return text;
    size_t used = 0;
    for (const char *part = text; *part && used + 1 < size;) {
        const char *end = strstr(part, " | ");
        size_t length = end ? (size_t)(end - part) : strlen(part);
        const bool chat = part[0] == 'Y' && part[1] == ' ';
        ctrl_put(out, size, &used, chat || alt ? "Ctrl+Alt+" : "Ctrl+", chat || alt ? 9 : 5);
        if (alt && !strncmp(part, "Tab ", 4)) { ctrl_put(out, size, &used, "T", 1); part += 3; length -= 3; }
        else if (alt && !chat && !strncmp(part, "M ", 2)) { ctrl_put(out, size, &used, "S", 1); part += 1; length -= 1; }
        ctrl_put(out, size, &used, part, length);
        part += length;
        if (end) { ctrl_put(out, size, &used, " | ", 3); part += 3; }
    }
    out[used < size ? used : size - 1] = 0;
    return out;
}
const char *rrhk_ctrl_keys(const char *text, char *out, size_t size) {
    if (!rrhk_fkeys_guest() || !size) return text;
    size_t used = 0;
    for (const char *part = text; *part && used + 1 < size;) {
        const char *end = strstr(part, " | ");
        const size_t length = end ? (size_t)(end - part) : strlen(part), key = help_fkey_length(part);
        const char *next = end ? end + 3 : NULL;
        const size_t second = next ? help_fkey_length(next) : 0;
        const bool pair = key && second && part[0] == 'F' && next[0] == 'F' && strncmp(part, "Ctrl+", 5) && atoi(next + 1) == atoi(part + 1) + 1;
        if (key && strncmp(part, "Ctrl+", 5)) ctrl_put(out, size, &used, "Ctrl+", 5);
        ctrl_put(out, size, &used, part, pair ? key : length);
        if (pair) {
            const char *rest = next + second;
            const char *next_end = strstr(next, " | ");
            ctrl_put(out, size, &used, "/", 1);
            ctrl_put(out, size, &used, next, second);
            ctrl_put(out, size, &used, part + key, length - key);
            ctrl_put(out, size, &used, " | ", 3);
            while (*rest == ' ') ++rest;
            ctrl_put(out, size, &used, rest, next_end ? (size_t)(next_end - rest) : strlen(rest));
            part = next_end ? next_end + 3 : next + strlen(next);
            if (next_end) ctrl_put(out, size, &used, " | ", 3);
            continue;
        }
        part += length;
        if (end) { ctrl_put(out, size, &used, " | ", 3); part += 3; }
    }
    out[used < size ? used : size - 1] = 0;
    return out;
}
enum { HELP_ITEMS = 40, HELP_HALF = 112, HELP_RIGHT = 128 };     /* two columns of 112 units, the second at x 128: 2 apart at least */
typedef struct { RrhkHelpCap cap; char text[100]; int width; bool fkey; } HelpItem;   /* fkey: F1 ... F12, first (help_order) */
typedef char rrhk_help_cap_holds_the_longest_key[sizeof ((HelpItem *)0)->cap == RRHK_HELP_CAP_MAX + 1 ? 1 : -1];
static int cap_width(const char *cap) { return rr_menu_keycap_width(cap); }
/* The parts of one translated line, appended to `items` from `n`; returns the new count. */
/* Two keys that share one cap in rrhk_ctrl_keys' line (« Ctrl+F8/F9  Save | Load », R26) are two items here, each with its own
 * cap (« Save [Ctrl+F8] », « Load [Ctrl+F9] »): the grid has the room, and a cap stays one key. */
static int help_items(const char *text, HelpItem *items, int n) {
    RrhkHelpCap pending = "";      /* the second key of a shared cap, for the next part with none */
    while (*text && n < HELP_ITEMS) {
        const char *end = strstr(text, " | ");
        size_t length = end ? (size_t)(end - text) : strlen(text), key = 0;
        HelpItem *item = &items[n];
        item->cap[0] = 0;
        if (help_key(text, length, &key)) {
            const size_t c = key < sizeof item->cap ? key : sizeof item->cap - 1;
            memcpy(item->cap, text, c); item->cap[c] = 0;
            while (key < length && text[key] == ' ') ++key;
            char *slash = strchr(item->cap, '/'), *plus = strrchr(item->cap, '+');
            if (slash && plus && plus < slash && slash[1] == 'F') {     /* « Ctrl+F8/F9 »: « Ctrl+F8 », then « Ctrl+F9 » */
                const size_t modifiers = (size_t)(plus + 1 - item->cap);
                snprintf(pending, sizeof pending, "%.*s%s", (int)modifiers, item->cap, slash + 1);
                *slash = 0;
            }
        } else if (pending[0]) {
            snprintf(item->cap, sizeof item->cap, "%s", pending);
            pending[0] = 0;
        }
        const size_t w = length - key < sizeof item->text ? length - key : sizeof item->text - 1;
        memcpy(item->text, text + key, w); item->text[w] = 0;
        item->width = rr_menu_text_width(item->text) + (item->cap[0] ? 3 + cap_width(item->cap) : 0);
        if (item->text[0] || item->cap[0]) ++n;
        text = end ? end + 3 : text + length;
    }
    return n;
}
static void help_item(const RrhkMenuCtx *c, int x, int y, int room, const HelpItem *item) {
    help_fits(item->text, item->width, room);
    /* the key first, then what it does (Arthur, 7 December 2026, on the F1 page: « F1 Help », « Shift+F1 Restart »); the options
     * list keeps its rows' name first, the key at the end */
    const int cap = cap_width(item->cap), text = room - (cap ? cap + 3 : 0);
    if (cap) rr_menu_keycap(c->renderer, c->ox, c->oy, c->unit, x, y, item->cap);
    if (item->text[0])
        rr_menu_text_plain(c->renderer, c->ox, c->oy, c->unit, x + (cap ? cap + 3 : 0), y, text > 0 ? text : 1, item->text, RR_MENU_GOLD);
}
const char *rrhk_help_key_of(const char *line, RrhkHelpCap cap) {
    const char *end = strstr(line, " | ");
    size_t length = end ? (size_t)(end - line) : strlen(line), key = 0;
    cap[0] = 0;
    if (!help_key(line, length, &key)) return line;
    memcpy(cap, line, key); cap[key] = 0;          /* key <= RRHK_HELP_CAP_MAX (help_key) */
    while (line[key] == ' ') ++key;
    return line + key;
}
/* Two items a line, in their order; an item wider than a column takes the whole line, and the next narrow item fills the first
 * line left with a free column (first fit). Returns the y under the last line. */
/* The items in their order, read across each line, two a line (Arthur, 7 December 2026: F1, F2 ... F12 in sequence, then the
 * other keys): an item wider than a column takes a line of its own in its turn, nothing comes back to fill a place above, so the
 * order reads straight. The lines are help_pitch apart (RR_MENU_LINE, more where the page has room: help_page). Returns the y
 * under the last line. */
static int help_pitch = RR_MENU_LINE, help_grid_lines;
static int help_grid(const RrhkMenuCtx *c, int y, const HelpItem *items, int n) {
    int line = 0, column = 0;
    for (int i = 0; i < n; ++i) {
        const bool wide = items[i].width > HELP_HALF;
        if (wide && help_measuring && getenv("RR_HELP_FITS"))       /* on request: the items that take a whole line */
            fprintf(stderr, "[help] whole line: %s (%d of %d)\n", items[i].text, items[i].width, (int)HELP_HALF);
        if ((wide || (i > 0 && items[i - 1].fkey && !items[i].fkey)) && column) { ++line; column = 0; }   /* the other keys: a line of their own */
        if (line >= HELP_ITEMS) break;
        help_item(c, column ? HELP_RIGHT : 14, y + line * help_pitch, wide ? 228 : HELP_HALF, &items[i]);
        if (wide || column) { ++line; column = 0; } else column = 1;
    }
    if (column) ++line;
    help_grid_lines = line;
    return y + line * help_pitch;
}
/* An item's place in the order: a function key by its number (« F5 », a computer's « Ctrl+F5 »), first; every other key after them,
 * in the order the page's lines give (Shift+F1 Restart, Alt+Enter Fullscreen, Tab, `, M, a chat key, Esc last). */
static int help_rank(const HelpItem *item, int source) {
    const char *k = item->cap;
    if (!strncmp(k, "Ctrl+", 5)) k += 5;
    if (k[0] == 'F' && isdigit((unsigned char)k[1])) {
        int number = 0;
        const char *q = k + 1;
        while (isdigit((unsigned char)*q)) number = number * 10 + (*q++ - '0');
        if (!*q) return number;
    }
    return 100 + source;
}
static void help_order(HelpItem *items, int n) {
    int rank[HELP_ITEMS];
    for (int i = 0; i < n; ++i) { rank[i] = help_rank(&items[i], i); items[i].fkey = rank[i] < 100; }
    for (int i = 1; i < n; ++i)                          /* stable: equal ranks keep the order of the lines */
        for (int j = i; j > 0 && rank[j - 1] > rank[j]; --j) {
            const HelpItem t = items[j]; items[j] = items[j - 1]; items[j - 1] = t;
            const int r = rank[j]; rank[j] = rank[j - 1]; rank[j - 1] = r;
        }
}

/* G11 (D50): « In this game »: how each gun the game reads is aimed now, the wheel and the pedals, where the coins go (player 1's
 * key and button), and on a computer the key that gives it the whole keyboard. Nothing when the game has none of these. Returns
 * the y under the section. */
static const char *aim_words(const RrhkSpecialNow *now, int g) {
    switch (now->gun_aim[g]) {
    case RRHK_AIM_MOUSE: return "mouse";
    case RRHK_AIM_DEVICE: return "light gun";
    case RRHK_AIM_PAD:
        return now->gun_gyro[g] && now->gun_touchpad[g] ? "gamepad gyro and touchpad" : now->gun_gyro[g] ? "gamepad gyro" :
               now->gun_touchpad[g] ? "gamepad touchpad" : "gamepad";
    default: return "not aimed yet";
    }
}
static int coin_action(void) {
    const RrhkMachine *m = rrhk.machine;
    for (int a = 0; a < m->action_count; ++a) {
        char letters[4];
        if (m->actions[a].name && rrhk_action_icon(m->actions[a].name, letters) == RR_ICON_ROW_COIN) return a;
    }
    return -1;
}
int rrhk_help_special(RrhkHelpLine *out, int max) {
    const RrhkMachine *m = rrhk.machine;
    RrhkSpecialNow now;
    rrhk_special_now(&now);
    int n = 0;
    for (int g = 0; g < now.guns && n < max; ++g, ++n) {
        out[n] = (RrhkHelpLine){.icon = now.gun_aim[g] == RRHK_AIM_MOUSE ? RR_ICON_ROW_MOUSE : RR_ICON_ROW_GAMEPAD, .accent = true};
        snprintf(out[n].text, sizeof out[n].text, rr_tr("Gun active: player %d (%s)"), g + 1, rr_tr(aim_words(&now, g)));
    }
    if (now.wheel_game && n < max) {
        out[n] = (RrhkHelpLine){.icon = RR_ICON_ROW_STICK, .accent = true};
        if (now.wheel_in_use || now.pedals_in_use)
            snprintf(out[n].text, sizeof out[n].text, rr_tr(now.wheel_in_use && now.pedals_in_use ? "Wheel and pedals: player %d" :
                                                            now.wheel_in_use ? "Wheel: player %d" : "Pedals: player %d"), 1);
        else snprintf(out[n].text, sizeof out[n].text, "%s",
                      rr_tr(m->pedals ? "Wheel game: the gamepad's stick and triggers" : "Wheel game: the gamepad's stick"));
        ++n;
    }
    const int coin = m->coin_slot && !m->coin_slot() ? -1 : coin_action();     /* review S5: the Neo Geo as an AES has none */
    if (coin >= 0 && n < max) {      /* « Coins: [5] or [Select] »: player 1's key and button for it */
        const SDL_Scancode k = rrhk.keys[0][coin];
        const char *button = rrhk_pad_binding_name(rrhk.buttons[0][coin]);
        out[n] = (RrhkHelpLine){.icon = RR_ICON_ROW_COIN};
        snprintf(out[n].text, sizeof out[n].text, "%s", rr_tr("Coins:"));
        if (k != SDL_SCANCODE_UNKNOWN) rr_menu_ascii_text(rr_tr(rr_keyboard_name(k)), out[n].cap, sizeof out[n].cap);
        if (button) rr_menu_ascii_text(rr_tr(button), out[n].cap[0] ? out[n].cap2 : out[n].cap, sizeof out[n].cap);
        if (out[n].cap2[0]) snprintf(out[n].between, sizeof out[n].between, "%s", rr_tr("or"));
        if (out[n].cap[0]) ++n;
    }
    if (m->keyboard_pad && n < max) {      /* a computer: Ctrl+Alt+K gives it every key (D48, R26) */
        out[n] = (RrhkHelpLine){.icon = RR_ICON_ROW_KEYBOARD};
        snprintf(out[n].text, sizeof out[n].text, "%s", rr_tr("Whole keyboard to the game:"));
        snprintf(out[n].cap, sizeof out[n].cap, "Ctrl+Alt+K");
        ++n;
    }
    return n;
}
/* The section under the keys, titled « IN THIS GAME »: nothing when the game has none of these. Returns the y under it. */
static int help_special(const RrhkMenuCtx *c, int y) {
    RrhkHelpLine lines[RRHK_GUNS + 3];
    const int n = rrhk_help_special(lines, (int)(sizeof lines / sizeof lines[0]));
    if (!n) return y;
    rrhk_menu_part_title(c, y, rr_tr("In this game"));
    y += RR_MENU_LINE + 1;
    for (int i = 0; i < n; ++i, y += RR_MENU_LINE) {
        const RrhkHelpLine *line = &lines[i];
        {   /* the text, its caps and the word between them, from x 26 to the panel's right (242) */
            int whole = rr_menu_text_width(line->text);
            if (line->cap[0]) whole += 4 + rr_menu_keycap_width(line->cap);
            if (line->between[0]) whole += 4 + rr_menu_text_width(line->between);
            if (line->cap2[0]) whole += 4 + rr_menu_keycap_width(line->cap2);
            help_fits(line->text, whole, 216);
        }
        rr_menu_icon(c->renderer, c->ox, c->oy, c->unit, 14, y, line->icon, false);
        int x = 26, w = rr_menu_text_width(line->text);
        if (w > 216) w = 216;
        if (line->accent) rr_menu_text_plain(c->renderer, c->ox, c->oy, c->unit, x, y, 216, line->text, RR_MENU_ACCENT);
        else rr_menu_text_plain(c->renderer, c->ox, c->oy, c->unit, x, y, 216, line->text, RR_MENU_GOLD);
        x += w + 4;
        if (line->cap[0]) x += rr_menu_keycap(c->renderer, c->ox, c->oy, c->unit, x, y, line->cap) + 4;
        if (line->between[0]) {
            rr_menu_text_plain(c->renderer, c->ox, c->oy, c->unit, x, y, 40, line->between, RR_MENU_HINT);
            x += rr_menu_text_width(line->between) + 4;
        }
        if (line->cap2[0]) rr_menu_keycap(c->renderer, c->ox, c->oy, c->unit, x, y, line->cap2);
    }
    return y;
}
/* A machine without control lines of its own (help_controls NULL): player 1's keys now, « [key] Action » one after the other. */
static void help_actions(const RrhkMenuCtx *c, int y) {
    const RrhkMachine *m = rrhk.machine;
    int x = 14;
    for (int a = 0; a < m->action_count; ++a) {
        char cap[RRHK_HELP_CAP_MAX + 1], name[40];
        if (!m->actions[a].name || rrhk.keys[0][a] == SDL_SCANCODE_UNKNOWN) continue;
        rr_menu_ascii_text(rr_tr(rr_keyboard_name(rrhk.keys[0][a])), cap, sizeof cap);
        rr_menu_ascii_text(rr_tr(m->actions[a].name), name, sizeof name);
        const int key = rr_menu_keycap_width(cap), whole = key + 4 + rr_menu_text_width(name);
        if (x > 14 && x + whole > 242) { x = 14; y += RR_MENU_LINE; }
        help_fits(name, whole, 228);
        rr_menu_keycap(c->renderer, c->ox, c->oy, c->unit, x, y, cap);
        rr_menu_text_plain(c->renderer, c->ox, c->oy, c->unit, x + key + 4, y, 224 - key, name, RR_MENU_GOLD);
        x += whole + 8;
    }
}
/* The body of the F1 page from `y`: the keys, « In this game », then the machine's own controls. */
static void help_body(const RrhkMenuCtx *c, int y, const HelpItem *items, int n) {
    y = help_grid(c, y, items, n);
    y = help_special(c, y + 2);
    rr_menu_box(c->renderer, c->ox, c->oy, c->unit, 14, y + 1, 228, 1, RR_MENU_SHADE, 255);
    if (rrhk.machine->help_controls) rrhk.machine->help_controls(&rrhk, c, y + 4);
    else help_actions(c, y + 4);
}
/* Review B1 (6 December 2026): the body has no fixed height (a machine's own controls, a gun's lines, a computer's « Ctrl+ » keys,
 * a longer language). It is measured first, drawn once with no renderer (rr_menu_extent: its height and the top of each line of
 * text), then drawn clipped to the whole lines that fit between the head and the foot, never past them nor half a line; taller
 * than that, it scrolls a line at a time with Up / Down (the D-pad), with the arrows of D59. */
enum { HELP_TOP = RRHK_TITLE_BODY, HELP_BOTTOM = 173 };     /* the foot's line starts at 175 */
static int help_tops[64], help_lines, help_height;          /* the body's lines (their tops, from HELP_TOP at its top) */
static int help_room(void) { return HELP_BOTTOM - HELP_TOP; }
/* The furthest the body scrolls: the first line top from which the rest fits. */
static int help_most(void) {
    if (help_height <= help_room()) return 0;
    for (int i = 0; i < help_lines; ++i)
        if (HELP_TOP + help_height - help_tops[i] <= help_room()) return help_tops[i] - HELP_TOP;
    return help_lines ? help_tops[help_lines - 1] - HELP_TOP : 0;
}
static void help_page(const RrhkMenuCtx *c, const HelpItem *items, int n) {
    RrhkMenuCtx measure = *c;
    measure.renderer = NULL;
    rr_menu_extent_reset();
    help_measuring = true; help_squeezed = 0;
    help_pitch = RR_MENU_LINE;
    help_body(&measure, HELP_TOP, items, n);
    {   /* the page's room left under it shared between the keys' lines, three units each at most (Arthur: use the height) */
        const int spare = HELP_BOTTOM - rr_menu_extent();
        const int more = help_grid_lines > 0 && spare > 0 ? spare / help_grid_lines : 0;
        if (more > 0) {
            help_pitch = RR_MENU_LINE + (more < 3 ? more : 3);
            rr_menu_extent_reset();
            help_body(&measure, HELP_TOP, items, n);
        }
    }
    help_measuring = false;
    help_height = rr_menu_extent() > HELP_TOP ? rr_menu_extent() - HELP_TOP : 0;
    help_lines = rr_menu_extent_lines(help_tops, 64);
    /* NEW-B: other content (F7's language, a machine's lines that changed, back from a computer's own page) opens at its top */
    const unsigned signature = (unsigned)help_height * 131u + (unsigned)n * 7u + (unsigned)rrhk.language;
    if (signature != help_signature || help_own) help_first = 0;
    help_signature = signature; help_own = false;
    const int most = help_most();
    if (help_first > most) help_first = most;
    if (help_first < 0) help_first = 0;
    /* the clip: from the first line shown to the bottom of the last whole line under HELP_BOTTOM */
    int top = HELP_TOP, bottom = HELP_TOP;
    for (int i = 0; i < help_lines; ++i) {
        const int y = help_tops[i] - help_first;
        if (y < HELP_TOP) continue;
        if (y + RR_MENU_LINE > HELP_BOTTOM) break;
        if (bottom == HELP_TOP) top = y;
        bottom = y + RR_MENU_LINE;
    }
    if (help_first == 0) top = HELP_TOP;
    const SDL_Rect clip = {c->ox + 6 * c->unit, c->oy + top * c->unit, 244 * c->unit, (bottom > top ? bottom - top : 0) * c->unit};
    SDL_RenderSetClipRect(c->renderer, &clip);
    help_body(c, HELP_TOP - help_first, items, n);
    SDL_RenderSetClipRect(c->renderer, NULL);
    rr_menu_scroll_marks(c->renderer, c->ox, c->oy, c->unit, HELP_TOP, HELP_BOTTOM - RR_MENU_LINE, help_first > 0, help_first < most);
}
/* Up / Down on the F1 page: the body moves to the line before or after the first one shown. */
void rrhk_help_scroll(int lines) {
    if (help_own) return;          /* a computer's own page is shown: nothing of the kit's scrolls under it */
    const int most = help_most();
    for (int step = lines; step; step += step > 0 ? -1 : 1) {
        int next = help_first;
        if (step > 0) { for (int i = 0; i < help_lines; ++i) if (help_tops[i] - HELP_TOP > help_first) { next = help_tops[i] - HELP_TOP; break; } }
        else for (int i = help_lines - 1; i >= 0; --i) if (help_tops[i] - HELP_TOP < help_first) { next = help_tops[i] - HELP_TOP; break; }
        help_first = next;
    }
    if (help_first > most) help_first = most;
    if (help_first < 0) help_first = 0;
}
void rrhk_help_layout(int *height, int *first, int *room) { *height = help_height; *first = help_first; *room = help_room(); }
/* The foot of the F1 page: the build's version, one discreet ASCII line at the right (« Retro-Recomp v1.15.0 », RR_RECOMP_VERSION,
 * which every export already compiles in), and the page's hint at the left. */
static void help_foot(const RrhkMenuCtx *c, int y) {
    const char *version = rr_menu_build_label();
    const int width = rr_menu_text_width(version);
    rr_menu_text_plain(c->renderer, c->ox, c->oy, c->unit, 242 - width, y, width, version, RR_MENU_HINT);
    /* the ring's hint only (G5): with the version beside it, « | Esc: close » would no longer fit in key caps, and the keys above
     * already say that Esc closes the menus */
    rr_menu_hints(c->renderer, c->ox, c->oy, c->unit, 14, y, 222 - width, rr_tr("Left/Right: page"), RR_MENU_HINT);
}

void rrhk_menu_draw(SDL_Renderer *ren) {
    const RrhkMachine *m = rrhk.machine;
    static int drawn;              /* the menu drawn last: the F1 page opens at its top */
    if (rrhk.menu == RRHK_MENU_HELP && drawn != RRHK_MENU_HELP) help_first = 0;
    drawn = rrhk.menu;
    /* A menu left another way (a quick state loaded, a restart, the help opened over a page) forgets the tiles. */
    if (rrhk.menu != RRHK_MENU_HUB && rrhk.menu != RRHK_MENU_GIVE && rrhk.menu != RRHK_MENU_WHEEL &&
        rrhk.menu != RRHK_MENU_SAVES && rrhk.menu != RRHK_MENU_FIT && !rrhk_pages_ring(rrhk.menu) &&
        !(rrhk.menu == RRHK_MENU_QUIT && (rrhk.parent_menu == RRHK_MENU_HUB || asking_relaunch))) { from_hub = false; hub_parent = 0; }
    if (rrhk.menu != RRHK_MENU_PAGE && !(rrhk.menu == RRHK_MENU_QUIT && asking_relaunch)) relaunch_page_ok = false;
    if (!rrhk.menu) {
        if (rrhk.paused) {      /* F11 (X68000): the picture stays under the word */
            int ox, oy, unit; rr_menu_layout(ren, &ox, &oy, &unit);
            rr_menu_begin(ren, ox, oy, unit);
            rr_menu_text(ren, ox, oy, unit, 100, 85, rr_tr("Paused"), RR_MENU_GOLD);
            rr_menu_end(ren);
        }
        return;
    }
    if (rrhk.menu == RRHK_MENU_OPTIONS) {
        rrhk_option_page_draw(ren);
        return;
    }
    if (rrhk.menu == RRHK_MENU_SAVES) {
        rrhk_saves_draw(ren);
        return;
    }
    if (rrhk.menu == RRHK_MENU_FIT) {       /* D65: its own bar, over the game */
        rrhk_fit_draw(ren);
        return;
    }
    RrhkMenuCtx ctx = {ren, 0, 0, 0};
    rr_menu_panel_layout(ren, RRHK_PANEL_PERCENT, &ctx.ox, &ctx.oy, &ctx.unit);     /* G1: 66 % of the window, centred */
    const int ox = ctx.ox, oy = ctx.oy, unit = ctx.unit;
    if (rrhk.menu == RRHK_MENU_GIVE) {
        give_draw(ren, ox, oy, unit);
        return;
    }
    if (rrhk.menu == RRHK_MENU_QUIT) {      /* over the game picture, or over the Pause menu it was asked from */
        quit_draw(ren, ox, oy, unit);
        return;
    }
    rr_menu_begin_panel(ren, ox, oy, unit);
    char heading[64], missing[80] = "";
    bool own_help = false;
    const RrhkPage *page = rrhk.menu == RRHK_MENU_PAGE ? rrhk_machine_page(rrhk_page_at) : NULL;
    snprintf(heading, sizeof(heading), rr_tr(rrhk.gamepad_page ? "Player %d - Gamepad" : "Player %d - Keyboard"), rrhk.player + 1);
    /* The head of each menu (1.7.4): the mark and large letters where the body starts lower (help, the F2 tiles, Pause), a small
     * icon and small letters on the title line for the pages whose rows start at RR_MENU_FIRST_LINE. */
    if (rrhk.menu == RRHK_MENU_CONTROLS)
        rr_menu_header_compact(ren, ox, oy, unit, heading, rrhk.gamepad_page ? RR_ICON_GAMEPAD_SMALL : RR_ICON_KEYBOARD_SMALL);
    else if (rrhk.menu == RRHK_MENU_PAGE && page) rr_menu_header_compact(ren, ox, oy, unit, rr_tr(page->title), -1);
    else if (rrhk.menu == RRHK_MENU_PAUSE) rr_menu_header(ren, ox, oy, unit, "Retro-Recomp", NULL);
    if (rrhk.menu == RRHK_MENU_HUB) hub_draw(&ctx);
    else if (rrhk.menu == RRHK_MENU_WHEEL) rrhk_wheel_draw(&ctx);
    else if (rrhk.menu == RRHK_MENU_PAUSE) {
        if (m->pause_page) m->pause_page(&rrhk, &ctx);
    } else if (rrhk.menu == RRHK_MENU_HELP && m->help_page && m->help_page(&rrhk, &ctx)) {
        /* the machine drew a whole page of its own, from RR_MENU_FIRST_LINE (X68000: Tab), with a line of its own on the last line:
         * the foot goes on the hint line above it */
        own_help = help_own = true;
        help_first = 0;
        rr_menu_header_compact(ren, ox, oy, unit, rrhk_tr("RetroRecomp - Help", "RetroRecomp - Aide"), -1);
    } else if (rrhk.menu == RRHK_MENU_HELP) {
        rrhk_menu_title(&ctx, rr_tr("Help"));
        /* The kit's keys and the machine's (G11: the key first, then its function, two to a line), what this game has
         * (the special controls, the coins, a computer's keyboard), then the console's own controls. */
        const char *lines[16]; int count = 0;
        char fire[64];
        snprintf(fire, sizeof(fire), rr_tr("F6  Autofire: %s"), rr_tr(rrhk.autofire ? "ON" : "OFF"));
        /* In a multiplayer session the keys refused there are left out (Tab, the Max speed key; F8/F9 and Shift+F1 for a
         * guest: the host saves, loads and restarts for everyone). */
        lines[count++] = rr_tr(rrhk_session_guest() ? "F1  Help" : "F1  Help | Shift+F1 Restart");
        lines[count++] = rr_tr("F2  Controls & options");
        lines[count++] = rr_tr(m->gfx_option_count > 0 ? "F3  Graphics options" : "F3  Next filter");
        lines[count++] = rr_tr("F4  Display mode | Alt+Enter  Fullscreen");
        if (m->help_lines) m->help_lines(0, lines, &count);
        lines[count++] = fire;
        /* F7 and the screenshot key, where the player has it, share a line (as F8 and F9 do) */
        char language[120], screenshot[40];
        rrhk_combo_value(screenshot, sizeof screenshot, RRHK_COMBO_SHOT, false);
        if (rrhk_combo_set(RRHK_COMBO_SHOT, false) && !strchr(screenshot, ' '))
            snprintf(language, sizeof language, "%s | %s  %s", rr_tr("F7  Next language"), screenshot, rr_tr("Screenshot"));
        else snprintf(language, sizeof language, "%s", rr_tr("F7  Next language"));
        lines[count++] = language;
        /* F8 and F9 share a line (1.7.4): the head of the page is taller, and the longest help (a console with four lines of
         * its own, then two of controls) still ends inside the panel. */
        char states[120];
        snprintf(states, sizeof states, "%s | %s", rr_tr("F8  Save game state"), rr_tr("F9  Load game state"));
        if (!rrhk_session_on || rrhk_session_states()) lines[count++] = states;     /* in a session: the host's, for everyone */
        if (m->help_lines) m->help_lines(1, lines, &count);
        /* D12; on a computer these keys are under Ctrl (D55, 7 December 2026) and its chat is Ctrl+Alt+Y (kit_keys_line) */
        static char kit_line[160];
        lines[count++] = kit_keys_line(rr_tr(rrhk_session_on ? "M  Mute | Y  Chat" : "Tab  Fast-forward | `  Max speed | M  Mute"),
                                       m->keyboard_pad != NULL, m->kit_keys_alt, kit_line, sizeof kit_line);
        if (rrhk_session_on && !m->keyboard_pad) lines[count++] = rr_tr("R3+Select  Chat on the gamepad");
        lines[count++] = rr_tr("F12  Fallback hints");     /* short on this page (its state is the options list's) */
        lines[count++] = rr_tr("Esc  Close / Quit");       /* short (Arthur, 7 December 2026): two to a line in every language */
        HelpItem items[HELP_ITEMS];
        int n = 0;
        for (int i = 0; i < count; ++i) {
            char under_ctrl[160];      /* a computer: Ctrl+ before each Retro-Recomp function key (R26, rrhk_ctrl_keys) */
            n = help_items(rrhk_ctrl_keys(rr_tr(lines[i]), under_ctrl, sizeof under_ctrl), items, n);
        }
        help_order(items, n);                              /* F1 ... F12, then the other keys (Arthur, 7 December 2026) */
        help_page(&ctx, items, n);
    } else if (rrhk.menu == RRHK_MENU_CONTROLS && key_grid.open) grid_draw(&ctx);
    else if (rrhk.menu == RRHK_MENU_CONTROLS) {
        /* Every control fits on the page, up to fourteen rows; player 1's
         * pages end with the quit and restart combinations. Past them (1.7.0: up to twenty actions) the page
         * scrolls: fourteen rows at a time around the selected one, ^ and v at the right edge when more lie above or below. */
        char value[80];
        const int rows = rrhk_page_rows(), shown = rows < PAGE_ROWS ? rows : PAGE_ROWS;
        enum { ICON_X = 20, NAME_X = 32, VALUE_X = 104 };     /* 1.7.5: each row has its icon before the name */
        const int first = rrhk_page_scroll();
        const int stick = stick_row();
        /* the arrows of a list that scrolls, at the right edge (Arthur, 6 December 2026) */
        rr_menu_scroll_marks(ren, ox, oy, unit, RR_MENU_FIRST_LINE, RR_MENU_FIRST_LINE + (shown - 1) * RR_MENU_LINE, first > 0,
                             first + shown < rows);
        const int extra = rrhk_pad_rows_here();
        for (int r = first; r < first + shown; ++r) {
            const int a = r - extra;       /* the action or combination of the row; below 0, a machine row */
            int y = RR_MENU_FIRST_LINE + (r - first) * RR_MENU_LINE;
            if (r == rrhk.row) rr_menu_box(ren, ox, oy, unit, 12, y, 232, RR_MENU_LINE, RR_MENU_SELECT, 255);
            const RrhkPadRow *own = rrhk_pad_row_at(r);
            if (own) {      /* a machine row: its icon, its name, its value */
                const int v = own->get ? own->get() : 0;
                rrhk_draw_icon(ren, ox, oy, unit, ICON_X, y, own->icon ? own->icon() : RR_ICON_ROW_GENERIC, NULL);
                if (r == rrhk.row) rr_menu_text(ren, ox, oy, unit, 14, y, ">", RR_MENU_ACCENT);
                if (r == rrhk.row) rr_menu_text_plain(ren, ox, oy, unit, NAME_X, y, VALUE_X - NAME_X - 4, rr_tr(own->label), RR_MENU_ACCENT);
                else rr_menu_text_plain(ren, ox, oy, unit, NAME_X, y, VALUE_X - NAME_X - 4, rr_tr(own->label), RR_MENU_GOLD);
                rr_menu_text_plain(ren, ox, oy, unit, VALUE_X + 2, y, 240 - VALUE_X,
                                   rr_tr(own->values[v >= 0 && v < own->count ? v : 0]), RR_MENU_GOLD);
                continue;
            }
            const char *name;
            bool cap = false, waiting = false;      /* the value is a key or a button: drawn as a key cap */
            int icon = RR_ICON_ROW_GENERIC;
            char letters[4] = "";
            if (r == rows - 1) {
                /* 1.7.6: this page's bindings (and on player 1's, its combinations and dead zone) as at first start */
                value[0] = 0;
                name = rr_tr("Restore defaults");
                icon = RR_ICON_ROW_RESTORE;
            } else if (rrhk.gamepad_page && r == rows - 2 - stick) {
                rrhk_pad_value(value, sizeof value, rrhk.player);
                name = rr_tr("Gamepad");
                icon = RR_ICON_ROW_GAMEPAD;
            } else if (stick && r == rows - 2) {
                /* "Stick dead zone: %s": the name is what stands before the colon */
                static char dead[48];
                snprintf(dead, sizeof dead, rr_tr("Stick dead zone: %s"), "");
                for (int i = (int)strlen(dead) - 1; i >= 0 && (dead[i] == ' ' || dead[i] == ':'); --i) dead[i] = 0;
                snprintf(value, sizeof value, "%d%%", rrhk.deadzone[rrhk.player]);
                name = dead;
                icon = RR_ICON_ROW_STICK;
            } else if (a >= m->action_count) {
                rrhk_combo_value(value, sizeof value, a - m->action_count, rrhk.gamepad_page != 0);
                name = rrhk_combo_label(a - m->action_count);
                icon = rrhk_combo_icon(a - m->action_count);
                cap = rrhk_combo_set(a - m->action_count, rrhk.gamepad_page != 0) && !rrhk_combo_capturing(a - m->action_count, rrhk.gamepad_page != 0);
                waiting = rrhk_combo_capturing(a - m->action_count, rrhk.gamepad_page != 0);
            } else {
                const SDL_GameControllerButton pad = rrhk.buttons[rrhk.player][a];
                const char *button = !rrhk.gamepad_page ? NULL : rrhk_pad_binding_name(pad);
                const char *bound = rrhk.gamepad_page ? (button ? button : m->actions[a].pad_label ? m->actions[a].pad_label : "-") :
                    rrhk.keys[rrhk.player][a] == SDL_SCANCODE_UNKNOWN ? "-" : rr_keyboard_name(rrhk.keys[rrhk.player][a]);
                waiting = (rrhk.capturing && r == rrhk.row) || (rrhk.gamepad_page && rrhk_action_combo_here(a));
                char several[80];
                if (rrhk.gamepad_page && RRHK_PAD_IS_COMBO(pad)) {       /* D44 */
                    rrhk_pad_names(several, sizeof several, rrhk_action_pad(rrhk.player, a));
                    button = bound = several;
                }
                cap = !waiting && strcmp(bound, "-") != 0;
                /* 1.7.6: a row the machine drives from a stick (pad_label) keeps it; a button bound there is a second way: "X / Left stick" */
                if (!waiting && button && m->actions[a].pad_label)
                    snprintf(value, sizeof value, "%s / %s", rr_tr(button), rr_tr(m->actions[a].pad_label));
                else snprintf(value, sizeof value, "%s", !waiting ? rr_tr(bound) : rrhk.capturing ? rrhk_tr("Press a control...", "Appuie sur une touche...") :
                              rr_tr("Press combo, then release"));
                name = rr_tr(m->actions[a].name);
                icon = rrhk_action_icon(m->actions[a].name, letters);
            }
            rrhk_draw_icon(ren, ox, oy, unit, ICON_X, y, icon, letters);
            if (r == rrhk.row) rr_menu_text(ren, ox, oy, unit, 14, y, ">", RR_MENU_ACCENT);
            const int name_w = value[0] || waiting ? VALUE_X - NAME_X - 4 : 240 - NAME_X;     /* a row without value (Restore) */
            if (r == rrhk.row) rr_menu_text_plain(ren, ox, oy, unit, NAME_X, y, name_w, name, RR_MENU_ACCENT);
            else rr_menu_text_plain(ren, ox, oy, unit, NAME_X, y, name_w, name, RR_MENU_GOLD);
            char pressed[40];
            bool chosen = false;
            const bool column = rrhk.gamepad_page && !waiting && !rrhk_pad_row_at(r) && a >= 0 && r < rows - 2 - stick && pad_key_value(rrhk.player, a, pressed, sizeof pressed, &chosen);
            const int right = column ? PAD_KEY_X - 4 : 242;
            if (column && chosen) rr_menu_keycap(ren, ox, oy, unit, PAD_KEY_X, y, pressed);
            else if (column) rr_menu_text_plain(ren, ox, oy, unit, PAD_KEY_X + 2, y, PAD_KEY_WIDTH - 2, pressed, RR_MENU_HINT);
            if (cap && rr_menu_text_width(value) + 4 <= right - VALUE_X) rr_menu_keycap(ren, ox, oy, unit, VALUE_X, y, value);
            else if (waiting) rr_menu_text_plain(ren, ox, oy, unit, VALUE_X + 2, y, 240 - VALUE_X, value, RR_MENU_ACCENT);
            else rr_menu_text_plain(ren, ox, oy, unit, VALUE_X + 2, y, right - 2 - VALUE_X, value, RR_MENU_GOLD);
        }
        {
            /* 1.7.6: Delete, Backspace or the pad's X clears any binding or combination; the hold a combination needs is said
             * on the status line below. */
            const int combo = rrhk_action_row() - m->action_count;
            const bool combo_row = !rrhk_restore_row() && !rrhk_device_row() && !rrhk_deadzone_row() && combo >= 0;
            const bool plain_combo = combo_row && rrhk_combo_plain(combo, rrhk.gamepad_page != 0);
            const char *hint = rrhk_restore_row() ? rr_tr("Enter / A: restore this page") :
                rrhk_device_row() ? rr_tr("Enter: change gamepad | Delete: Automatic") :
                rrhk_deadzone_row() ? rr_tr("Enter / A: change | X: clear") :
                rrhk_pad_row_at(rrhk.row) ? rr_tr("Enter / A: change") :
                (combo_row && !plain_combo) || rrhk_combo_busy() ? rrhk_combo_hint(combo_row ? combo : 0, rrhk.gamepad_page != 0) :
                rrhk.capturing ? rr_tr("Esc: cancel binding") :
                rrhk.gamepad_page && pad_key_control(rrhk_action_row()) ? rr_tr("Enter: remap | K/Y: key | Del/X: clear") : rr_tr("Enter: remap | Del/X: clear | Left/Right: page");
            rr_menu_hints(ren, ox, oy, unit, 14, RR_MENU_HINT_LINE, 228, hint, RR_MENU_HINT);
            if (plain_combo && !rrhk.status[0])
                snprintf(missing, sizeof missing, "%s", rrhk_combo_hint(combo, rrhk.gamepad_page != 0));
        }
        /* A binding or a combination waits for the selected player's own pad (divergence 3): say so when that
         * player has none. */
        if ((rrhk.capturing || rrhk_combo_capturing_pad()) && rrhk.gamepad_page && !rrhk.pads[rrhk.player])
            snprintf(missing, sizeof missing, rr_tr("No gamepad for player %d"), rrhk.player + 1);
    } else if (rrhk.menu == RRHK_MENU_PAGE) {
        if (page && page->draw) page->draw(&rrhk, &ctx);
    }
    if (rrhk.menu == RRHK_MENU_HELP) help_foot(&ctx, own_help ? RR_MENU_HINT_LINE : RR_MENU_LAST_LINE);
    else if (missing[0]) rrhk_menu_line(&ctx, RR_MENU_LAST_LINE, missing);
    else if (rrhk.status[0] && rrhk.menu != RRHK_MENU_HUB && rrhk.menu != RRHK_MENU_WHEEL) rrhk_menu_line(&ctx, RR_MENU_LAST_LINE, rrhk.status);
    rr_menu_end(ren);
}

/* ---- Row icons of the menus (1.7.5) ----
 * A 9 x 9 pictogram at the left of each row of the control pages, the options page and the graphics page, drawn by retro_menu.c
 * with the F2 tiles' icons (RR_ICON_ROW_*); a face button is the ring with its letters inside. Which icon a row gets is data: the
 * English name of a machine's control, the key of an option row (rrhk_options.c); a row the kit does not know gets the generic
 * one (a small gem), never nothing. */
/* The letter of a face button from its control's name: "Button A", "A", "Trigger B", "Button 3", "L1", "II", the four
 * PlayStation shapes. Up to two letters (or the narrow I of roman numerals) fit in the ring; anything longer is no button. */
static bool button_letters(const char *name, char out[4]) {
    static const struct { const char *name, *letters; } shapes[] = {
        {"Triangle", "^"}, {"Circle", "o"}, {"Square", "["}, {"Cross", "x"}};
    for (size_t i = 0; i < sizeof shapes / sizeof shapes[0]; ++i)
        if (!strcmp(name, shapes[i].name)) { strcpy(out, shapes[i].letters); return true; }
    if (!strncmp(name, "Button ", 7)) name += 7;
    else if (!strncmp(name, "Trigger ", 8)) name += 8;
    const size_t length = strlen(name);
    if (length == 0 || length > 3) return false;
    bool roman = true;
    for (size_t i = 0; i < length; ++i) if (name[i] != 'I' && name[i] != 'V') roman = false;
    if (length == 3 && !roman) return false;
    for (size_t i = 0; i < length; ++i) {
        const char c = roman && length > 1 && name[i] == 'I' ? 'i' : name[i];
        out[i] = c;
    }
    out[length] = 0;
    return rr_menu_button_letters(out);
}

int rrhk_action_icon(const char *name, char letters[4]) {
    static const struct { const char *prefix; int icon; } named[] = {
        {"Up", RR_ICON_ROW_UP}, {"Down", RR_ICON_ROW_DOWN}, {"Left", RR_ICON_ROW_LEFT}, {"Right", RR_ICON_ROW_RIGHT},
        {"Stick up", RR_ICON_ROW_UP}, {"Stick down", RR_ICON_ROW_DOWN}, {"Stick left", RR_ICON_ROW_LEFT}, {"Stick right", RR_ICON_ROW_RIGHT},
        {"C-Up", RR_ICON_ROW_UP}, {"C-Down", RR_ICON_ROW_DOWN}, {"C-Left", RR_ICON_ROW_LEFT}, {"C-Right", RR_ICON_ROW_RIGHT},
        {"Start", RR_ICON_ROW_START}, {"Game Start", RR_ICON_ROW_START}, {"Run", RR_ICON_ROW_START},
        {"Select", RR_ICON_ROW_SELECT}, {"Mode", RR_ICON_ROW_SELECT}, {"Coin", RR_ICON_ROW_COIN},
        {"Pause", RR_ICON_ROW_PAUSE}, {"Analog", RR_ICON_ROW_STICK}, {"Key", RR_ICON_ROW_KEYBOARD}};
    letters[0] = 0;
    if (!name) return RR_ICON_ROW_GENERIC;
    for (size_t i = 0; i < sizeof named / sizeof named[0]; ++i) {
        const size_t n = strlen(named[i].prefix);
        /* "Start (SPACE)", "Pause/Menu", "Start/Menu": the word, then a space, a slash or the end */
        if (!strncmp(name, named[i].prefix, n) && (!name[n] || name[n] == ' ' || name[n] == '/')) return named[i].icon;
    }
    return button_letters(name, letters) ? RR_ICON_ROW_BUTTON : RR_ICON_ROW_GENERIC;
}

void rrhk_draw_icon(SDL_Renderer *r, int ox, int oy, int unit, int x, int y, int icon, const char *letters) {
    if (icon == RR_ICON_ROW_BUTTON) rr_menu_button(r, ox, oy, unit, x, y, letters);
    else rr_menu_icon(r, ox, oy, unit, x, y, icon, false);
}

void rrhk_menu_icon(const RrhkMenuCtx *ctx, int x, int y, int icon) {
    rr_menu_icon(ctx->renderer, ctx->ox, ctx->oy, ctx->unit, x, y, icon, false);
}

/* The combinations below player 1's controls: Quit, Restart (1.7.5: then Quick save and Quick load). */
int rrhk_combo_icon(int index) {
    static const int icons[] = {RR_ICON_ROW_QUIT, RR_ICON_ROW_RESTART, RR_ICON_ROW_SAVE, RR_ICON_ROW_LOAD, RR_ICON_ROW_SPEED,
                                RR_ICON_ROW_MAXSPEED, RR_ICON_ROW_SLIDERS, RR_ICON_ROW_CAMERA, RR_ICON_ROW_AUTOFIRE, RR_ICON_ROW_RESTART};
    return index >= 0 && index < (int)(sizeof icons / sizeof icons[0]) ? icons[index] : RR_ICON_ROW_GENERIC;
}

/* A machine's graphics option (the F3 page of the 3D machines) by its English name: the ones about the picture's size and shape
 * get the screen, the others the generic gem. */
int rrhk_gfx_icon(const char *name) {
    static const char *const screen[] = {"Aspect ratio", "Internal resolution", "Overscan crop"};
    for (size_t i = 0; name && i < sizeof screen / sizeof screen[0]; ++i) if (!strcmp(name, screen[i])) return RR_ICON_ROW_DISPLAY;
    return RR_ICON_ROW_GENERIC;
}
