/* ---- « Fit the picture » (Arthur, 13 December 2026, docs/HOST_KIT.md D65): the player's own size of the picture, width and height
 * apart, on a bar at the bottom of the window with the game shown behind it. Included by rrhk_menu.c.
 * - The values are percentages of the place the display mode gives the picture (100: unchanged), RRHK_FIT_MIN to RRHK_FIT_MAX,
 *   applied by rrhk_game_rect (rrhk_video.c), so the drawing, the pointer, the guns and the screenshots follow; the save
 *   pictures (the machine's own) and the window's size (D63) do not. One pair for the window, one for full screen: the bar sets the one
 *   the player is in. Saved like the other display settings, shared or this game's (D36), once the direction is let go.
 * - « Frame on this screen » measures the black borders of the picture shown now, once, and sets both values alike (never under
 *   100, no distortion). Nothing moves by itself afterwards: there is no automatic mode, games change their borders. */
enum { FIT_ROW_SCOPE, FIT_ROW_WIDTH, FIT_ROW_HEIGHT, FIT_ROW_BUTTONS, FIT_BAR_H = 82 };
static int fit_row, fit_button, fit_out_w, fit_out_h;    /* the output's size as last drawn: what « Frame » measures against */
static char fit_note[96];                                /* what « Frame » or a failed save said, until the next key */

/* The « Settings: Shared / This game » row is offered where the options' row is (not in a multiplayer session). */
static int fit_first_row(void) { return rrhk_profile_switch_offered() ? FIT_ROW_SCOPE : FIT_ROW_WIDTH; }

/* From the « Fit the picture » row of the options (Graphics part): the menu that page was opened from is kept, so the page closes as
 * before once the bar went back to it. */
void rrhk_fit_open(void) {
    rrhk.menu = RRHK_MENU_FIT; rrhk.capturing = 0; rrhk.status[0] = 0; rrhk.on_title = false;
    fit_row = FIT_ROW_WIDTH; fit_button = 0; fit_note[0] = 0;
}
void rrhk_fit_close(void) {
    const int row = rrhk_option_index(RRHK_KEY_FIT);         /* asked again: « Settings » may have changed the rows before it */
    rrhk.menu = RRHK_MENU_OPTIONS;
    if (row >= 0) rrhk_option_select(row);
}
int rrhk_fit_selected(void) { return fit_row == FIT_ROW_BUTTONS ? FIT_ROW_BUTTONS + fit_button : fit_row; }

bool rrhk_fit_key(SDL_Scancode key) {
    const int first = fit_first_row();
    const int step = key == SDL_SCANCODE_LEFT ? -1 : key == SDL_SCANCODE_RIGHT ? 1 : 0;
    const bool enter = key == SDL_SCANCODE_RETURN || key == SDL_SCANCODE_KP_ENTER;
    if (fit_row < first) fit_row = first;
    fit_note[0] = 0; rrhk.status[0] = 0;
    int wide, tall;
    rrhk_fit_now(&wide, &tall);
    if (key == SDL_SCANCODE_UP) fit_row = fit_row > first ? fit_row - 1 : FIT_ROW_BUTTONS;
    else if (key == SDL_SCANCODE_DOWN) fit_row = fit_row < FIT_ROW_BUTTONS ? fit_row + 1 : first;
    else if (fit_row == FIT_ROW_SCOPE) return step != 0 || enter;          /* rrhk_events.c switches the settings */
    else if (fit_row == FIT_ROW_BUTTONS) {
        if (step) fit_button = step > 0;
        else if (enter && fit_button) rrhk_fit_set(100, 100);
        else if (enter) {
            const int size = rrhk_fit_measure(fit_out_w, fit_out_h);
            /* nothing to gain, but a size that is not 100 % cuts or shrinks the picture: 100 % is then the frame */
            if (!size || (size == 100 && wide == 100 && tall == 100)) snprintf(fit_note, sizeof fit_note, "%s", rr_tr(size ? "Nothing to gain without cutting" : "Nothing to frame on this screen"));
            else {
                rrhk_fit_set(size, size);
                snprintf(fit_note, sizeof fit_note, rr_tr("Framed: %d %%"), size);
            }
        }
    } else if (step) rrhk_fit_set(wide + (fit_row == FIT_ROW_WIDTH ? step : 0), tall + (fit_row == FIT_ROW_HEIGHT ? step : 0));
    return false;
}

/* RR_MENU_* are three numbers, never the two sides of a ?: ; the chosen one bright, the others gold or dim. */
static void fit_text(SDL_Renderer *ren, int ox, int oy, int unit, int x, int y, int room, const char *text, bool bright, bool gold) {
    if (bright) rr_menu_text_plain(ren, ox, oy, unit, x, y, room, text, RR_MENU_ACCENT);
    else if (gold) rr_menu_text_plain(ren, ox, oy, unit, x, y, room, text, RR_MENU_GOLD);
    else rr_menu_text_plain(ren, ox, oy, unit, x, y, room, text, RR_MENU_HINT);
}

/* One value: its name, a bar with the 100 % mark, the figure. */
static void fit_slider(SDL_Renderer *ren, int ox, int oy, int unit, int y, const char *name, int value, bool selected) {
    enum { X = 84, LENGTH = 120, SPAN = RRHK_FIT_MAX - RRHK_FIT_MIN };
    if (selected) rr_menu_box(ren, ox, oy, unit, 10, y - 1, 236, 12, RR_MENU_SELECT, 255);
    fit_text(ren, ox, oy, unit, 16, y, X - 20, rr_tr(name), selected, true);
    const int at = (value - RRHK_FIT_MIN) * LENGTH / SPAN;
    rr_menu_box(ren, ox, oy, unit, X, y + 4, LENGTH, 3, RR_MENU_SHADE, 255);
    rr_menu_box(ren, ox, oy, unit, X, y + 4, at, 3, RR_MENU_GOLD, 255);
    rr_menu_box(ren, ox, oy, unit, X + (100 - RRHK_FIT_MIN) * LENGTH / SPAN, y + 1, 1, 9, RR_MENU_HINT, 255);
    rr_menu_box(ren, ox, oy, unit, X + at - 1, y + 1, 3, 9, RR_MENU_ACCENT, 255);
    char figure[16];
    snprintf(figure, sizeof figure, "%d %%", value);
    fit_text(ren, ox, oy, unit, 212, y, 34, figure, selected, true);
}

static void fit_button_draw(SDL_Renderer *ren, int ox, int oy, int unit, int x, int y, int w, const char *name, bool selected) {
    if (selected) {
        rr_menu_box(ren, ox, oy, unit, x, y - 2, w, 14, RR_MENU_GOLD, 255);
        rr_menu_box(ren, ox, oy, unit, x + 1, y - 1, w - 2, 12, RR_MENU_SELECT, 255);
    } else {
        rr_menu_box(ren, ox, oy, unit, x, y - 2, w, 14, RR_MENU_SHADE, 255);
        rr_menu_box(ren, ox, oy, unit, x + 1, y - 1, w - 2, 12, 26, 24, 20, 255);
    }
    const char *word = rr_tr(name);
    int width = rr_menu_text_width(word); if (width > w - 6) width = w - 6;
    fit_text(ren, ox, oy, unit, x + (w - width) / 2, y, w - 6, word, selected, false);
}

void rrhk_fit_draw(SDL_Renderer *ren) {
    int ox, oy, unit;
    if (SDL_GetRendererOutputSize(ren, &fit_out_w, &fit_out_h) != 0) return;
    rr_menu_panel_layout(ren, RRHK_PANEL_PERCENT, &ox, &oy, &unit);     /* the letters of the other menus */
    oy = fit_out_h - rrhk_border_room(fit_out_h) - FIT_BAR_H * unit;
    /* the picture's edges, so that a size is seen against the black */
    const SDL_Rect edge = rrhk_game_rect(ren);
    SDL_SetRenderDrawBlendMode(ren, SDL_BLENDMODE_BLEND);
    SDL_SetRenderDrawColor(ren, RR_MENU_GOLD, 255);
    SDL_RenderDrawRect(ren, &edge);
    rr_menu_box(ren, ox, oy, unit, 0, 0, 256, FIT_BAR_H, RR_MENU_PANEL_RGB, 232);
    rr_menu_box(ren, ox, oy, unit, 0, 0, 256, 2, RR_MENU_GOLD, 255);
    const int first = fit_first_row();
    if (fit_row < first) fit_row = first;
    int room = 228;
    if (first == FIT_ROW_SCOPE) {       /* whose settings, at the right of the title */
        char scope[64];
        snprintf(scope, sizeof scope, rr_tr("Settings: %s"), rr_tr(rrhk_profile_switch_on() ? "This game" : "Shared"));
        int width = rr_menu_text_width(scope); if (width > 112) width = 112;
        const bool selected = fit_row == FIT_ROW_SCOPE;
        if (selected) rr_menu_box(ren, ox, oy, unit, 240 - width - 3, 6, width + 6, 12, RR_MENU_SELECT, 255);
        fit_text(ren, ox, oy, unit, 240 - width, 7, width, scope, selected, false);
        room = 240 - width - 24;
    }
    rr_menu_text_fit(ren, ox, oy, unit, 16, 7, room, "Fit the picture", RR_MENU_ACCENT);
    int wide, tall;
    rrhk_fit_now(&wide, &tall);
    fit_slider(ren, ox, oy, unit, 19, "Width", wide, fit_row == FIT_ROW_WIDTH);
    fit_slider(ren, ox, oy, unit, 31, "Height", tall, fit_row == FIT_ROW_HEIGHT);
    fit_button_draw(ren, ox, oy, unit, 14, 46, 138, "Frame on this screen", fit_row == FIT_ROW_BUTTONS && !fit_button);
    fit_button_draw(ren, ox, oy, unit, 156, 46, 86, "Normal size", fit_row == FIT_ROW_BUTTONS && fit_button);
    /* one line: a setting that could not be written, what was just said, else what the chosen row does */
    const bool told = rrhk.status[0] && (!rrhk.status_until || SDL_GetTicks64() < rrhk.status_until);
    const char *line = told ? rrhk.status : fit_note[0] ? fit_note :
        rr_tr(fit_row == FIT_ROW_SCOPE ? "All settings: shared, or this game's" :
              fit_row != FIT_ROW_BUTTONS ? "100 %: the picture as it was" :
              fit_button ? "Width and height back to 100 %" : "Drops the black borders, no distortion");
    fit_text(ren, ox, oy, unit, 16, 59, 228, line, told || fit_note[0] != 0, false);
    rr_menu_hints(ren, ox, oy, unit, 16, 70, 228, "Arrows: adjust | Enter: apply | Esc: close", RR_MENU_HINT);
    SDL_SetRenderDrawBlendMode(ren, SDL_BLENDMODE_NONE);
}
