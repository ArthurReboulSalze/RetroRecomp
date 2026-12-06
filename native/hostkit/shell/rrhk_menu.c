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

void rrhk_menu_line(const RrhkMenuCtx *ctx, int y, const char *text) {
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

/* The graphics page (D14): the machine's options, the kit's Filter row, CRT style and CRT picture (D35), Restore defaults. */
int rrhk_graphics_rows(void) {
    const int options = rrhk.machine->gfx_option_count;
    return (options < RRHK_MAX_GFX_OPTIONS ? options : RRHK_MAX_GFX_OPTIONS) + 4;
}

void rrhk_graphics_draw(SDL_Renderer *ren) {
    const RrhkMachine *m = rrhk.machine;
    RrhkMenuCtx ctx = {ren, 0, 0, 0};
    rr_menu_layout(ren, &ctx.ox, &ctx.oy, &ctx.unit);
    rr_menu_begin(ren, ctx.ox, ctx.oy, ctx.unit);
    rr_menu_header_compact(ren, ctx.ox, ctx.oy, ctx.unit, rr_tr("Retro-Recomp - Graphics"), RR_ICON_OPTIONS_SMALL);
    rrhk_title_marks(&ctx);
    const int rows = rrhk_graphics_rows(), options = rows - 4;
    if (rrhk.gfx_row < 0 || rrhk.gfx_row >= rows) rrhk.gfx_row = 0;
    char line[120];
    for (int r = 0; r < rows; ++r) {
        const int y = RR_MENU_FIRST_LINE + r * RR_MENU_LINE;
        const bool lit = r == rrhk.gfx_row && !rrhk.on_title;
        if (lit) rr_menu_box(ren, ctx.ox, ctx.oy, ctx.unit, 12, y, 232, RR_MENU_LINE, RR_MENU_SELECT, 255);
        /* 1.7.5: the mark, the row's icon, then its text */
        if (lit) rr_menu_text(ren, ctx.ox, ctx.oy, ctx.unit, 14, y, ">", RR_MENU_ACCENT);
        int icon = r >= options && r <= options + 2 ? RR_ICON_ROW_FILTER : r > options ? RR_ICON_ROW_RESTORE : RR_ICON_ROW_GENERIC;
        if (r < options) {
            const RrhkGfxOption *option = &m->gfx_options[r];
            const int value = rrhk.gfx[r] >= 0 && rrhk.gfx[r] < option->count ? rrhk.gfx[r] : option->def;
            snprintf(line, sizeof line, "%s: %s", rr_tr(option->name), option->count > 0 ? rr_tr(option->values[value]) : "-");
            icon = rrhk_gfx_icon(option->name);
        } else if (r == options) {
            /* scanlines need two window pixels a row and 300 lines or fewer (RR_CRT_FINE_LINES): otherwise the filter does
             * nothing, and the row says so (xBR is not offered on this page: rrhk_filter_offered) */
            char value[80], name[80];
            const SDL_Rect dst = rrhk_game_rect(ren);
            const bool lines = rrhk.filter == RR_FILTER_SCANLINES || rrhk.filter == RR_FILTER_SCANLINES_LIGHT;
            const bool inert = (lines && (dst.h < 2 * m->raster_height() || m->raster_height() > RR_CRT_FINE_LINES)) ||
                               (rrhk.filter == RR_FILTER_LCD && !rr_look_lcd_fits(&dst, m->visible_width(), m->visible_height()));
            if (inert) snprintf(name, sizeof name, rr_tr("%s (not at this size)"), rrhk_filter_name(rrhk.filter));
            else snprintf(name, sizeof name, "%s", rrhk_filter_name(rrhk.filter));
            snprintf(value, sizeof value, rr_tr("Filter: %s"), name);
            snprintf(line, sizeof line, "%s", value);
        } else if (r == options + 1) snprintf(line, sizeof line, rr_tr("CRT style: %s"), rrhk_crt_style_name(rrhk.crt_style));
        else if (r == options + 2) snprintf(line, sizeof line, rr_tr("CRT picture: %s"), rrhk_crt_picture_name(rrhk.crt_picture));
        else snprintf(line, sizeof line, "%s", rr_tr("Restore defaults"));
        rrhk_draw_icon(ren, ctx.ox, ctx.oy, ctx.unit, 20, y, icon, NULL);
        rr_menu_text_fit(ren, ctx.ox, ctx.oy, ctx.unit, 32, y, 210, line, RR_MENU_GOLD);
    }
    rr_menu_hints(ren, ctx.ox, ctx.oy, ctx.unit, 14, RR_MENU_HINT_LINE, 228,
                  rr_tr(rrhk.on_title ? "Left/Right: page | Esc: close" : "Up/Down: row | Left/Right: change"), RR_MENU_HINT);
    if (rrhk.status[0]) rr_menu_text(ren, ctx.ox, ctx.oy, ctx.unit, 14, RR_MENU_LAST_LINE, rrhk.status, RR_MENU_GOLD);
    else rr_menu_hints(ren, ctx.ox, ctx.oy, ctx.unit, 14, RR_MENU_LAST_LINE, 228, rr_tr("Tab / LB / RB: page | Esc / B: close"), RR_MENU_HINT);   /* the ring */
    rr_menu_end(ren);
}

void rrhk_title_marks(const RrhkMenuCtx *c) {
    if (!rrhk.on_title) return;
    rr_menu_text(c->renderer, c->ox, c->oy, c->unit, 3, RR_MENU_TITLE_LINE, "<", RR_MENU_ACCENT);
    rr_menu_text_fit(c->renderer, c->ox, c->oy, c->unit, 245, RR_MENU_TITLE_LINE, 6, ">", RR_MENU_ACCENT);   /* past rr_menu_text's 242 */
}

static bool from_hub;                  /* the page was opened from the F2 tiles (defined with them, below) */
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
    /* the wheel and graphics pages of the ring open as their tiles open them; Esc goes back to the tiles */
    /* and on their title (rrhk.on_title): Left/Right go on turning the ring until Down, Enter or A enter the rows */
    if (rrhk.menu == RRHK_MENU_WHEEL) { rrhk_wheel_open(); rrhk.capturing = 0; rrhk.on_title = true; return; }
    if (rrhk.menu == RRHK_MENU_GRAPHICS) {
        rrhk.parent_menu = from_hub ? RRHK_MENU_HUB : 0; rrhk.gfx_row = 0; rrhk.capturing = 0; rrhk.status[0] = 0;
        rrhk.on_title = true;
        return;
    }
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
static int hub_tile, hub_parent, hub_first_line;
static bool from_hub;
/* 1.9.0 (Arthur, 20 Nov 2026): the players' keyboard and pad tiles are grouped behind one Controls tile, first on the main
 * page; it opens their sub-page (the same tiles, the same pages and rules as before), Esc / B come back to the main page with
 * Controls selected. */
static bool hub_controls;
static bool quit_yes;
static bool asking_relaunch;          /* the question asks « Change this option? » (rrhk_relaunch_ask, below) */
static void relaunch_back(bool yes);

/* 1.7.6: a machine with a graphics page (D14) has one tile more: it opens that page, which comes back to the tiles. Multiplayer:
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
enum { HUB_GRAPHICS = -3, HUB_CHAT = -4, HUB_QUIT = -5, HUB_RESTART = -6, HUB_PASS = -7, HUB_GIVE = -8, HUB_SHARING = -9,
       HUB_DISPLAY = -10, HUB_CONTROLS = -11, HUB_WHEEL = -12, HUB_PAGE2 = -13, HUB_GUN = -14, HUB_EXTRAS = 10 };
static int hub_extras(int kinds[HUB_EXTRAS]) {
    int n = 0;
    const int sharing = rrhk_session_sharing(), holder = rrhk_session_holder();
    const bool host = rrhk_session_active() && !rrhk_session_guest();
    kinds[n++] = HUB_DISPLAY;
    if (rrhk.machine->gfx_option_count > 0) kinds[n++] = HUB_GRAPHICS;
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
/* The main page: Controls, then the pages after the players' (the machine's own, the options) but the gun or pointer page, then
 * the extras; the Controls sub-page: the players' pages, then the wheel and the pedals (D40) where they are offered (D46), then
 * the gun or pointer page: the ring's order. The gun or pointer page has its tile in Controls only (Arthur, 4 December 2026). */
static int hub_main_pages(void) { return rrhk_hub_pages_count() - hub_control_pages() - (hub_aim_page() >= 0 ? 1 : 0); }
static int hub_tiles(void) {
    if (hub_controls) return hub_control_pages() + (rrhk_wheel_offered() ? 1 : 0) + (hub_aim_page() >= 0 ? 1 : 0);
    int kinds[HUB_EXTRAS];
    return 1 + hub_main_pages() + hub_extras(kinds);
}
/* The page a tile opens, as rrhk_pages_goto numbers them (players first, then the machine's pages, then the options); the main
 * page steps over the gun or pointer page. */
static int hub_page(int tile) {
    if (hub_controls) return tile;
    const int aim = hub_aim_page();
    return hub_control_pages() + tile - 1 + (aim >= 0 && tile - 1 >= aim ? 1 : 0);
}
/* What a tile is: a control page (its number: player * 2 + gamepad), the machine's page (-1), the options (-2), or one of the
 * other tiles (HUB_*). */
static int hub_kind(int tile) {
    const int pages = rrhk_hub_pages_count(), controls = hub_control_pages();
    if (hub_controls) return tile < controls ? tile : tile == controls && rrhk_wheel_offered() ? HUB_WHEEL : HUB_GUN;
    if (tile == 0) return HUB_CONTROLS;
    if (tile <= hub_main_pages()) return hub_page(tile) == pages - 1 ? -2 : hub_page(tile) == controls ? -1 : HUB_PAGE2;
    int kinds[HUB_EXTRAS];
    const int count = hub_extras(kinds), extra = tile - 1 - hub_main_pages();
    return extra < count ? kinds[extra] : HUB_QUIT;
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
    if (kind == HUB_GRAPHICS) { rrhk_open_graphics(); return; }
    hub_goto(hub_page(tile));
}
/* The main page has five tiles a line; the Controls sub-page four, two players a line (Arthur: P3 under P1). */
static int hub_columns(void) { return hub_controls ? 4 : HUB_COLUMNS; }
/* For the self-test and the drawing: the sub-page is open, the selected tile, the header (MENU, or CONTROLS on the sub-page). */
bool rrhk_hub_in_controls(void) { return hub_controls; }
int rrhk_hub_selected(void) { return hub_tile; }
const char *rrhk_hub_title(void) { return rr_tr(hub_controls ? "Controls" : "Menu"); }
void rrhk_hub_key(SDL_Scancode key) {
    const int tiles = hub_tiles(), columns = hub_columns();
    if (hub_tile < 0 || hub_tile >= tiles) hub_tile = 0;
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
    if (hub_tile < 0 || hub_tile >= tiles) hub_tile = 0;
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
    if (hub_first_line > 0) rr_menu_text_plain(ren, ox, oy, unit, 245, top + 2, 5, "^", RR_MENU_HINT);
    if (hub_first_line + shown < lines)
        rr_menu_text_plain(ren, ox, oy, unit, 245, top + (shown - 1) * (TILE_H + TILE_GAP) + TILE_H - 12, 5, "v", RR_MENU_HINT);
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
        const int icon = kind == HUB_CONTROLS ? RR_ICON_CONTROLS : kind == HUB_WHEEL ? RR_ICON_WHEEL :
            kind == HUB_GUN ? (aim == &rrhk_motion_page ? RR_ICON_MOUSE : RR_ICON_PISTOL) :
            kind == HUB_DISPLAY ? RR_ICON_DISPLAY_WINDOW + display :
            kind == HUB_PASS ? RR_ICON_PASS : kind == HUB_GIVE ? RR_ICON_GIVE : kind == HUB_SHARING ? RR_ICON_SHARING :
            kind == -6 ? RR_ICON_RESTART : kind == -5 ? RR_ICON_EXIT : kind == -4 ? RR_ICON_CHAT : kind == -3 ? RR_ICON_GRAPHICS : kind == -2 ? RR_ICON_OPTIONS : kind == -1 || kind == HUB_PAGE2 ? RR_ICON_SWITCHES :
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
    else if (kind == HUB_WHEEL) snprintf(title, sizeof title, "%s", rr_tr("Wheel and pedals"));
    else {
        /* A page's title names the converter ("Retro-Recomp - Gun"): under the tiles the page alone is named. */
        const char *name = rr_tr(kind == HUB_PASS ? "Pass the controller" : kind == HUB_GIVE ? "Give the controller" :
                                 kind == HUB_SHARING ? (rrhk_session_sharing() == RRHK_SHARING_TURNS ? "Everyone at once" : "Take turns") :
                                 kind == -6 ? "Restart the game" : kind == -5 ? "Quit the game" : kind == -4 ? "Chat" : kind == -3 ? "Retro-Recomp - Graphics" : kind == -2 ? "Options" :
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
    if (rrhk.menu == RRHK_MENU_HUB || rrhk.menu == RRHK_MENU_WHEEL || (from_hub && rrhk_pages_open(rrhk.menu))) {
        rrhk.menu = hub_parent; rrhk.parent_menu = 0; hub_parent = 0; from_hub = false;
    } else if (rrhk_pages_open(rrhk.menu)) rrhk_close_menu();      /* a page opened by itself (the Guide button) */
    else {
        hub_parent = rrhk.menu == RRHK_MENU_PAUSE ? RRHK_MENU_PAUSE : 0;
        rrhk.menu = RRHK_MENU_HUB; rrhk.parent_menu = 0; from_hub = false;
        rrhk.player = rrhk.gamepad_page = rrhk.row = hub_tile = hub_first_line = 0;
        hub_controls = false;
    }
}

/* Esc, B: back to the menu this one was opened from (the tiles for one of their pages), or to the game. */
void rrhk_close_menu(void) {
    if (rrhk.menu == RRHK_MENU_GIVE || rrhk.menu == RRHK_MENU_WHEEL) { rrhk.menu = RRHK_MENU_HUB; rrhk.parent_menu = 0; return; }
    if (rrhk.menu == RRHK_MENU_QUIT && asking_relaunch) { relaunch_back(false); return; }
    if (rrhk.menu == RRHK_MENU_HUB && hub_controls) { hub_controls = false; hub_tile = hub_first_line = 0; return; }  /* Controls */
    if (rrhk.menu == RRHK_MENU_HUB) { rrhk.menu = hub_parent; hub_parent = 0; rrhk.parent_menu = 0; from_hub = false; return; }
    if (from_hub && rrhk_pages_open(rrhk.menu)) { rrhk.menu = RRHK_MENU_HUB; rrhk.parent_menu = 0; return; }
    rrhk.menu = rrhk.parent_menu;
    rrhk.parent_menu = 0;
}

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
    SDL_SetRenderDrawColor(ren, 0, 0, 0, 150); SDL_RenderFillRect(ren, NULL);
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
    SDL_SetRenderDrawColor(ren, 0, 0, 0, 150); SDL_RenderFillRect(ren, NULL);
    rr_menu_box(ren, ox, oy, unit, X - 1, Y - 1, W + 2, H + 2, RR_MENU_SHADE, 255);
    rr_menu_box(ren, ox, oy, unit, X, Y, W, H, RR_MENU_PANEL_RGB, 255);
    rr_menu_box(ren, ox, oy, unit, X - 1, Y - 1, W + 2, 2, RR_MENU_GOLD, 255);
    rr_menu_icon(ren, ox, oy, unit, X + 8, Y + 9, RR_ICON_LOGO, false);
    snprintf(title, sizeof title, "%s ?", word);
    if (rr_menu_block_width(title, 2) > W - 50 && rr_menu_block_width(title, 1) > W - 50) snprintf(title, sizeof title, "%s", word);
    rr_menu_block(ren, ox, oy, unit, X + 42, Y + 14, rr_menu_block_width(title, 2) > W - 50 ? 1 : 2, title, RR_MENU_GOLD);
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

/* One line of the help: "F5  Reduce sprite flicker", or several keys on a line ("P  Pause | Enter  Start"). A part that starts
 * with a key (a function key, a key followed by two spaces, a combination with '+') gets a key cap; any other line is plain. */
/* The longest key a help line draws as a cap, and the buffer that holds one with its terminator: one constant, so the two cannot drift. */
#define RRHK_HELP_CAP_MAX 16
typedef char RrhkHelpCap[RRHK_HELP_CAP_MAX + 1];
size_t rrhk_help_cap_size(void) { return sizeof(RrhkHelpCap); }      /* a check ties it to the limit */
static bool help_key(const char *part, size_t length, size_t *key) {
    size_t n = 0;
    while (n < length && part[n] != ' ') ++n;
    if (!n || n >= length || n > RRHK_HELP_CAP_MAX) return false;       /* "Ctrl+Umschalt+F1" is the longest key (a computer's restart, in German) */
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
static void help_line(const RrhkMenuCtx *ctx, int y, const char *text) {
    enum { COLUMN = 38 };
    int x = 14;
    bool first = true;
    while (*text) {
        const char *end = strstr(text, " | ");
        size_t length = end ? (size_t)(end - text) : strlen(text), key = 0;
        char word[100];
        RrhkHelpCap cap;
        if (help_key(text, length, &key)) {
            memcpy(cap, text, key); cap[key] = 0;
            x += rr_menu_keycap(ctx->renderer, ctx->ox, ctx->oy, ctx->unit, x, y, cap) + 3;
            if (first && x < COLUMN) x = COLUMN;
            while (key < length && text[key] == ' ') ++key;
        }
        size_t n = length - key < sizeof word ? length - key : sizeof word - 1;
        memcpy(word, text + key, n); word[n] = 0;
        const int room = 242 - x, width = (int)n * 5;
        rr_menu_text_plain(ctx->renderer, ctx->ox, ctx->oy, ctx->unit, x, y, room > 0 ? room : 1, word, RR_MENU_GOLD);
        x += (width < room ? width : room) + 8;
        first = false;
        text = end ? end + 3 : text + length;
    }
}

void rrhk_menu_draw(SDL_Renderer *ren) {
    const RrhkMachine *m = rrhk.machine;
    /* A menu left another way (a quick state loaded, a restart, the help opened over a page) forgets the tiles. */
    if (rrhk.menu != RRHK_MENU_HUB && rrhk.menu != RRHK_MENU_GRAPHICS && rrhk.menu != RRHK_MENU_GIVE && rrhk.menu != RRHK_MENU_WHEEL && !rrhk_pages_open(rrhk.menu) &&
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
    if (rrhk.menu == RRHK_MENU_GRAPHICS) {
        rrhk_graphics_draw(ren);
        return;
    }
    RrhkMenuCtx ctx = {ren, 0, 0, 0};
    rr_menu_layout(ren, &ctx.ox, &ctx.oy, &ctx.unit);
    const int ox = ctx.ox, oy = ctx.oy, unit = ctx.unit;
    if (rrhk.menu == RRHK_MENU_GIVE) {
        give_draw(ren, ox, oy, unit);
        return;
    }
    if (rrhk.menu == RRHK_MENU_QUIT) {      /* over the game picture, or over the Pause menu it was asked from */
        quit_draw(ren, ox, oy, unit);
        return;
    }
    rr_menu_begin(ren, ox, oy, unit);
    char heading[64], missing[80] = "";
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
        /* the machine drew a whole page of its own, from RR_MENU_FIRST_LINE (X68000: Tab) */
        rr_menu_header_compact(ren, ox, oy, unit, rrhk_tr("RetroRecomp - Help", "RetroRecomp - Aide"), -1);
    } else if (rrhk.menu == RRHK_MENU_HELP) {
        rr_menu_header(ren, ox, oy, unit, "Retro-Recomp", rr_tr("Help"));
        /* One line per function key, then the console's own controls. */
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
        lines[count++] = rr_tr(rrhk_session_on ? "M  Mute | Y  Chat" : "Tab  Fast-forward | `  Max speed | M  Mute");   /* D12 */
        if (rrhk_session_on && !m->keyboard_pad) lines[count++] = rr_tr("R3+Select  Chat on the gamepad");
        lines[count++] = rr_feedback_label();
        lines[count++] = rrhk_tr("Esc  Quit (close menus first)", "Echap  Quitter (fermer les menus)");
        int y = 36;
        for (int i = 0; i < count; ++i, y += RR_MENU_LINE) {
            char under_ctrl[160];      /* a computer: Ctrl+ before each Retro-Recomp function key */
            help_line(&ctx, y, rrhk_ctrl_keys(rr_tr(lines[i]), under_ctrl, sizeof under_ctrl));
        }
        rr_menu_box(ren, ox, oy, unit, 14, y + 1, 228, 1, RR_MENU_SHADE, 255);
        y += 4;
        m->help_controls(&rrhk, &ctx, y);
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
        /* 1.7.6: drawn in their own cell (rr_menu_text fits text up to x 242: at 246 it had no room and drew nothing) */
        if (first > 0) rr_menu_text_plain(ren, ox, oy, unit, 245, RR_MENU_FIRST_LINE, 5, "^", RR_MENU_HINT);
        if (first + shown < rows) rr_menu_text_plain(ren, ox, oy, unit, 245, RR_MENU_FIRST_LINE + (shown - 1) * RR_MENU_LINE, 5, "v", RR_MENU_HINT);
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
    if (rrhk.menu == RRHK_MENU_HELP) rr_menu_build_footer(ren, ox, oy, unit);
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
