/* See arcade_dip_page.h. The look and the keys are the CPS boards' page (hostkit/adapters/rrhk_cps1.c). MIT, Retro-Recomp. */
#ifndef SDL_MAIN_HANDLED
#define SDL_MAIN_HANDLED
#endif
#include <SDL.h>
#include <stdio.h>
#include "arcade_board.h"
#include "arcade_dip_page.h"
#include "retro_menu.h"

enum { SHOWN = 12 };                                    /* rows at a time; the selected one is written out in full below them */

/* The rows are the switches whose condition holds now. */
static int row_count(void)
{
    int count = 0;
    for (int n = 0; n < arcade_game.dip_count; ++n) count += arcade_dip_visible(n);
    return count;
}
static int dip_of_row(int row)
{
    for (int n = 0; n < arcade_game.dip_count; ++n) if (arcade_dip_visible(n) && !row--) return n;
    return -1;
}
static const char *setting_text(int dip)
{
    const int setting = arcade_dip_setting(dip);
    return setting < 0 ? "?" : arcade_game.dips[dip].labels[setting];
}

static bool available(void) { return arcade_game.dip_count > 0; }

static void turn(RrhkUi *ui, int step)
{
    const int dip = dip_of_row(ui->row);
    if (dip < 0) return;
    const int count = arcade_game.dips[dip].count, now = arcade_dip_setting(dip);
    arcade_dip_set(dip, now < 0 ? 0 : (now + step + count) % count);
    arcade_dips_store();
    rrhk_notice(rr_tr("Shift+F1: restart"), 2500);      /* most boards read their switches at power-on */
}

/* Left and Right turn the pages of the menu: Enter and + choose the next value, - the previous one. */
static void key(RrhkUi *ui, SDL_Scancode code)
{
    const int rows = row_count();
    if (!rows) return;
    if (ui->row >= rows) ui->row = rows - 1;            /* a switch changed which ones are shown */
    switch (code) {
    case SDL_SCANCODE_UP: ui->row = (ui->row + rows - 1) % rows; break;
    case SDL_SCANCODE_DOWN: ui->row = (ui->row + 1) % rows; break;
    case SDL_SCANCODE_MINUS: case SDL_SCANCODE_KP_MINUS: turn(ui, -1); break;
    case SDL_SCANCODE_RETURN: case SDL_SCANCODE_KP_ENTER: case SDL_SCANCODE_EQUALS: case SDL_SCANCODE_KP_PLUS: turn(ui, 1); break;
    default: break;
    }
}

static void draw(RrhkUi *ui, const RrhkMenuCtx *ctx)
{
    SDL_Renderer *renderer = ctx->renderer;
    const int ox = ctx->ox, oy = ctx->oy, unit = ctx->unit, count = row_count();
    if (ui->row >= count) ui->row = count ? count - 1 : 0;
    static int kept;
    const int top = rr_menu_window(&kept, ui->row, count, SHOWN);
    rr_menu_scroll_marks(renderer, ox, oy, unit, RR_MENU_FIRST_LINE, RR_MENU_FIRST_LINE + (SHOWN - 1) * RR_MENU_LINE, top > 0, top + SHOWN < count);
    for (int n = 0; n < SHOWN && top + n < count; ++n) {
        const int dip = dip_of_row(top + n), y = RR_MENU_FIRST_LINE + n * RR_MENU_LINE;
        if (top + n == ui->row) {
            rr_menu_box(renderer, ox, oy, unit, 12, y, 232, RR_MENU_LINE, RR_MENU_SELECT, 255);
            rr_menu_text(renderer, ox, oy, unit, 14, y, ">", RR_MENU_ACCENT);
        }
        rr_menu_hot(ox, oy, unit, 12, y, 232, RR_MENU_LINE, &ui->row, top + n, SDL_SCANCODE_RETURN);
        rrhk_menu_icon(ctx, 20, y, RR_ICON_ROW_DIP);
        rr_menu_text_fit(renderer, ox, oy, unit, 32, y, 108, arcade_game.dips[dip].name, RR_MENU_GOLD);
        rr_menu_text_fit(renderer, ox, oy, unit, 144, y, 98, setting_text(dip), RR_MENU_GOLD);
    }
    if (count) {
        const int dip = dip_of_row(ui->row);
        char full[160];
        snprintf(full, sizeof full, "%s: %s", arcade_game.dips[dip].name, setting_text(dip));
        rr_menu_text_fit(renderer, ox, oy, unit, 14, RR_MENU_FIRST_LINE + SHOWN * RR_MENU_LINE, 228, full, RR_MENU_ACCENT);
    }
    rr_menu_hints(renderer, ox, oy, unit, 14, RR_MENU_HINT_LINE, 228, rr_tr("Enter / A / +: next | -: previous"), RR_MENU_HINT);
    if (!ui->status[0]) rr_menu_hints(renderer, ox, oy, unit, 14, rr_menu_last_line(), 228, rr_tr("Left/Right: page | Esc: close"), RR_MENU_HINT);
}

/* run_changing: in a multiplayer session the host's switches are everyone's and the page is read only. */
const RrhkPage arcade_dip_page = {"DIP switches", available, draw, key, true};
