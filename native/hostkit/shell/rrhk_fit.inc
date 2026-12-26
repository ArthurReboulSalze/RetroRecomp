/* ---- « Fit the picture » (Arthur, 13 December 2026, docs/HOST_KIT.md D65): the player's own size of the picture, width and height
 * apart, on a bar at the bottom of the window with the game shown behind it. Included by rrhk_menu.c.
 * - The values are percentages of the place the display mode gives the picture (100: unchanged), RRHK_FIT_MIN to RRHK_FIT_MAX,
 *   applied by rrhk_game_rect (rrhk_video.c), so the drawing, the pointer, the guns and the screenshots follow; the save
 *   pictures (the machine's own) and the window's size (D63) do not. One pair for the window, one for full screen: the bar sets the one
 *   the player is in. Saved like the other display settings, shared or this game's (D36), once the direction is let go.
 * - « Frame on this screen » measures the black borders of the picture shown now, once, and sets both values alike (never under
 *   100, no distortion). Nothing moves by itself afterwards: there is no automatic mode, games change their borders.
 * - Arthur, 15 December 2026: a Scale row moves both at once and keeps their ratio; while the bar is open the pad sets them directly, the
 *   right stick the width (left, right) and the height (up, down), L2 and R2 the scale, faster the further they are pushed. None of it
 *   reaches the game: a menu is open, the machine waits (rrhk_main.c) and a match pauses. */
enum { FIT_ROW_SCOPE, FIT_ROW_WIDTH, FIT_ROW_HEIGHT, FIT_ROW_SCALE, FIT_ROW_BUTTONS, FIT_BAR_H = 96 };
static int fit_row, fit_button, fit_out_w, fit_out_h;    /* the output's size as last drawn: what « Frame » measures against */
static char fit_note[96];                                /* what « Frame » or a failed save said, until the next key */

/* The « Settings: Shared / This game » row is offered where the options' row is (not in a multiplayer session). */
static int fit_first_row(void) { return rrhk_profile_switch_offered() ? FIT_ROW_SCOPE : FIT_ROW_WIDTH; }

/* From the « Fit the picture » row of the options (Graphics part): the menu that page was opened from is kept, so the page closes as
 * before once the bar went back to it. */
void rrhk_fit_open(void) {
    fit_from_hub = false;
    rrhk.menu = RRHK_MENU_FIT; rrhk.capturing = 0; rrhk.status[0] = 0; rrhk.on_title = false;
    fit_row = FIT_ROW_WIDTH; fit_button = 0; fit_note[0] = 0;
}
void rrhk_fit_close(void) {
    if (fit_from_hub) { fit_from_hub = false; rrhk.menu = RRHK_MENU_HUB; return; }      /* the Display tile, still selected */
    const int row = rrhk_option_index(RRHK_KEY_FIT);         /* asked again: « Settings » may have changed the rows before it */
    rrhk.menu = RRHK_MENU_OPTIONS;
    if (row >= 0) rrhk_option_select(row);
}
int rrhk_fit_selected(void) { return fit_row == FIT_ROW_BUTTONS ? FIT_ROW_BUTTONS + fit_button : fit_row; }

/* The scale: both values from one pair, the anchor, times one factor; every step is figured from the anchor, so rounding never drifts
 * the ratio. A pair changed another way (a slider, Frame, Normal size, the other display mode) is the next anchor. The factor stops where
 * either value meets RRHK_FIT_MIN or RRHK_FIT_MAX. `step`: in per cent of the larger value. */
static int fit_anchor_w = 100, fit_anchor_h = 100, fit_made_w = -1, fit_made_h = -1;
static double fit_factor = 1.0;
static void fit_scale(double step) {
    int wide, tall;
    rrhk_fit_now(&wide, &tall);
    if (wide != fit_made_w || tall != fit_made_h) { fit_anchor_w = wide; fit_anchor_h = tall; fit_factor = 1.0; }
    const double w = fit_anchor_w, h = fit_anchor_h, big = w > h ? w : h;
    const double low = SDL_max(RRHK_FIT_MIN / w, RRHK_FIT_MIN / h), high = SDL_min(RRHK_FIT_MAX / w, RRHK_FIT_MAX / h);
    fit_factor = SDL_max(low, SDL_min(high, fit_factor + step / big));
    fit_made_w = (int)SDL_floor(w * fit_factor + 0.5); fit_made_h = (int)SDL_floor(h * fit_factor + 0.5);
    rrhk_fit_set(fit_made_w, fit_made_h);
}
/* The Scale row's figure: the mean of the two values (their own figures stand above it). */
static int fit_scale_value(int wide, int tall) { return (wide + tall + 1) / 2; }

/* The pad's direct controls, read once a loop (rrhk_events.c): each pad's right stick and triggers, the furthest one wins. The speed grows
 * as the square of the push past the dead zone, up to FIT_RATE per cent a second: a light push sets one per cent at a time. */
enum { FIT_STICK_DEAD = 8000, FIT_TRIGGER_DEAD = 3000, FIT_RATE = 60 };
static double fit_acc_w, fit_acc_h;
static Uint64 fit_tick_at;
static bool fit_analog;
bool rrhk_fit_analog(void) { return fit_analog; }
static double fit_speed(int value, int dead) {
    const int push = SDL_abs(value);
    if (push <= dead) return 0;
    const double part = (double)(SDL_min(push, 32767) - dead) / (32767 - dead);
    return (value < 0 ? -1 : 1) * part * part * FIT_RATE;
}
/* The bar left with the right stick or a trigger still pushed (review of 15 December 2026, 4): that pad's right stick, L2 and R2 are kept
 * from the game and from the speed combinations until each is back under its dead zone. */
static bool fit_kept[RRHK_MAX_PLAYERS], fit_was_open;
static bool fit_pushed(int p) {
    SDL_GameController *pad = rrhk.pads[p];
    if (!pad || !SDL_GameControllerGetAttached(pad)) return false;
    return SDL_abs(SDL_GameControllerGetAxis(pad, SDL_CONTROLLER_AXIS_RIGHTX)) > FIT_STICK_DEAD ||
           SDL_abs(SDL_GameControllerGetAxis(pad, SDL_CONTROLLER_AXIS_RIGHTY)) > FIT_STICK_DEAD ||
           SDL_GameControllerGetAxis(pad, SDL_CONTROLLER_AXIS_TRIGGERLEFT) > FIT_TRIGGER_DEAD ||
           SDL_GameControllerGetAxis(pad, SDL_CONTROLLER_AXIS_TRIGGERRIGHT) > FIT_TRIGGER_DEAD;
}
bool rrhk_fit_kept(int p) {
    if (p < 0 || p >= RRHK_MAX_PLAYERS || !fit_kept[p]) return false;
    if (!fit_pushed(p)) fit_kept[p] = false;
    return fit_kept[p];
}
void rrhk_fit_tick(Uint64 now) {
    if (rrhk.menu != RRHK_MENU_FIT && fit_was_open)
        for (int p = 0; p < RRHK_MAX_PLAYERS; ++p) fit_kept[p] = fit_pushed(p);
    fit_was_open = rrhk.menu == RRHK_MENU_FIT;
    for (int p = 0; p < RRHK_MAX_PLAYERS; ++p) (void)rrhk_fit_kept(p);
    if (rrhk.menu != RRHK_MENU_FIT) { fit_analog = false; fit_tick_at = 0; fit_acc_w = fit_acc_h = 0; return; }
    const double seconds = fit_tick_at && now > fit_tick_at ? SDL_min(now - fit_tick_at, 100) / 1000.0 : 0;
    fit_tick_at = now;
    int x = 0, y = 0, scale = 0;
    for (int p = 0; p < RRHK_MAX_PLAYERS; ++p) {
        SDL_GameController *pad = rrhk.pads[p];
        if (!pad || !SDL_GameControllerGetAttached(pad)) continue;
        const int px = SDL_GameControllerGetAxis(pad, SDL_CONTROLLER_AXIS_RIGHTX), py = SDL_GameControllerGetAxis(pad, SDL_CONTROLLER_AXIS_RIGHTY);
        const int ps = SDL_GameControllerGetAxis(pad, SDL_CONTROLLER_AXIS_TRIGGERRIGHT) - SDL_GameControllerGetAxis(pad, SDL_CONTROLLER_AXIS_TRIGGERLEFT);
        if (SDL_abs(px) > SDL_abs(x)) x = px;
        if (SDL_abs(py) > SDL_abs(y)) y = py;
        if (SDL_abs(ps) > SDL_abs(scale)) scale = ps;
    }
    const double dw = fit_speed(x, FIT_STICK_DEAD), dh = -fit_speed(y, FIT_STICK_DEAD), ds = fit_speed(scale, FIT_TRIGGER_DEAD);
    fit_analog = dw != 0 || dh != 0 || ds != 0;
    if (!fit_analog) { fit_acc_w = fit_acc_h = 0; return; }
    fit_note[0] = 0;
    fit_acc_w += dw * seconds; fit_acc_h += dh * seconds;
    const int step_w = (int)fit_acc_w, step_h = (int)fit_acc_h;     /* whole per cents; the rest waits */
    fit_acc_w -= step_w; fit_acc_h -= step_h;
    if (step_w || step_h) {
        int wide, tall;
        rrhk_fit_now(&wide, &tall);
        rrhk_fit_set(wide + step_w, tall + step_h);
    }
    if (ds != 0) fit_scale(ds * seconds);
}

/* « Frame on this screen », from the bar's button or in one press (D68): the black borders of the picture shown now, measured once against
 * the output `out_w` x `out_h`, both values alike; the size is this game's from then on (rrhk_fit_game_keep: [<Console>.Frame]; without a
 * name for it, the settings in use keep it as before). What it did, in `said`. true: the size changed. */
static bool fit_frame(int out_w, int out_h, char *said, size_t cap) {
    int wide, tall;
    rrhk_fit_now(&wide, &tall);
    const int size = rrhk_fit_measure(out_w, out_h);
    /* nothing to gain, but a size that is not 100 % cuts or shrinks the picture: 100 % is then the frame */
    if (!size || (size == 100 && wide == 100 && tall == 100)) {
        snprintf(said, cap, "%s", rr_tr(size ? "Nothing to gain without cutting" : "Nothing to frame on this screen"));
        return false;
    }
    rrhk_fit_set(size, size);
    (void)rrhk_fit_game_keep();
    snprintf(said, cap, rr_tr("Framed: %d %%"), size);
    return true;
}
/* D68: in one press, without the bar (Ctrl+F4, the pad's Frame row, Y on the Display tile): the notice says what it did. */
static char fit_said[96];
static Uint64 fit_said_until;
const char *rrhk_fit_said(void) { return fit_said[0] && SDL_GetTicks64() < fit_said_until ? fit_said : NULL; }
bool rrhk_fit_frame_press(void) {
    /* in a multiplayer match too (Arthur, 15 December 2026: « On n'a pas besoin de faire ça en multi » [de l'interdire]): display only, on
     * each PC for itself. It reads this PC's picture and writes this PC's base file; nothing goes over the session, no input, state
     * nor frame of the machine changes. */
    SDL_Window *win = rrhk_window();
    SDL_Renderer *ren = win ? SDL_GetRenderer(win) : NULL;
    int out_w = 0, out_h = 0;
    if (!ren || SDL_GetRendererOutputSize(ren, &out_w, &out_h) != 0) return false;
    const bool framed = fit_frame(out_w, out_h, fit_said, sizeof fit_said);
    if (!rrhk_fit_save()) snprintf(fit_said, sizeof fit_said, "%s", rr_tr("Config unavailable"));
    fit_said_until = SDL_GetTicks64() + 2200;
    rrhk_notice(fit_said, 2200);
    return framed;
}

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
    else if (fit_row == FIT_ROW_SCALE) { if (step) fit_scale(step); }
    else if (fit_row == FIT_ROW_BUTTONS) {
        if (step) fit_button = step > 0;
        /* « Normal size »: a framed game's framing goes (D68), the sizes of the settings in use come back; otherwise 100 % */
        else if (enter && fit_button && rrhk_fit_game()) {
            snprintf(fit_note, sizeof fit_note, "%s", rr_tr(rrhk_fit_game_clear() ? "Framing cleared" : "Config unavailable"));
        } else if (enter && fit_button) rrhk_fit_set(100, 100);
        else if (enter) (void)fit_frame(fit_out_w, fit_out_h, fit_note, sizeof fit_note);
    } else if (step) rrhk_fit_set(wide + (fit_row == FIT_ROW_WIDTH ? step : 0), tall + (fit_row == FIT_ROW_HEIGHT ? step : 0));
    return false;
}

/* RR_MENU_* are three numbers, never the two sides of a ?: ; the chosen one bright, the others gold or dim. */
static void fit_text(SDL_Renderer *ren, int ox, int oy, int unit, int x, int y, int room, const char *text, bool bright, bool gold) {
    if (bright) rr_menu_text_plain(ren, ox, oy, unit, x, y, room, text, RR_MENU_ACCENT);
    else if (gold) rr_menu_text_plain(ren, ox, oy, unit, x, y, room, text, RR_MENU_GOLD);
    else rr_menu_text_plain(ren, ox, oy, unit, x, y, room, text, RR_MENU_HINT);
}

/* One value: its name, a bar with the 100 % mark, the figure. The Scale row's is the mean of the two. */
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
    rr_menu_panel_layout(ren, RRHK_BAR_PERCENT, &ox, &oy, &unit);     /* the letters of the other menus */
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
        rr_menu_hot(ox, oy, unit, 240 - width - 3, 3, width + 6, 15, &fit_row, FIT_ROW_SCOPE, SDL_SCANCODE_RETURN);
        if (selected) rr_menu_box(ren, ox, oy, unit, 240 - width - 3, 6, width + 6, 12, RR_MENU_SELECT, 255);
        fit_text(ren, ox, oy, unit, 240 - width, 7, width, scope, selected, false);
        room = 240 - width - 24;
    }
    rr_menu_text_fit(ren, ox, oy, unit, 16, 7, room, "Fit the picture", RR_MENU_ACCENT);
    int wide, tall;
    rrhk_fit_now(&wide, &tall);
    for (int row = FIT_ROW_WIDTH; row <= FIT_ROW_SCALE; ++row)
        rr_menu_hot(ox, oy, unit, 10, 18 + 12 * (row - FIT_ROW_WIDTH), 236, 12, &fit_row, row, 0);
    for (int i = 0; i < 2; ++i) {
        rr_menu_hot(ox, oy, unit, i ? 156 : 14, 55, i ? 86 : 138, 16, &fit_row, FIT_ROW_BUTTONS, SDL_SCANCODE_RETURN);
        rr_menu_hot_also(&fit_button, i);
    }
    fit_slider(ren, ox, oy, unit, 19, "Width", wide, fit_row == FIT_ROW_WIDTH);
    fit_slider(ren, ox, oy, unit, 31, "Height", tall, fit_row == FIT_ROW_HEIGHT);
    fit_slider(ren, ox, oy, unit, 43, "Scale", fit_scale_value(wide, tall), fit_row == FIT_ROW_SCALE);
    fit_button_draw(ren, ox, oy, unit, 14, 58, 138, "Frame on this screen", fit_row == FIT_ROW_BUTTONS && !fit_button);
    fit_button_draw(ren, ox, oy, unit, 156, 58, 86, "Normal size", fit_row == FIT_ROW_BUTTONS && fit_button);
    /* one line: a setting that could not be written, what was just said, else what the chosen row does */
    const bool told = rrhk.status[0] && (!rrhk.status_until || SDL_GetTicks64() < rrhk.status_until);
    const char *line = told ? rrhk.status : fit_note[0] ? fit_note :
        rr_tr(fit_row == FIT_ROW_SCOPE ? "All settings: shared, or this game's" :
              fit_row == FIT_ROW_SCALE ? "Width and height together, same shape" :
              fit_row != FIT_ROW_BUTTONS ? "100 %: the picture as it was" :
              fit_button ? (rrhk_fit_game() ? "Clears this game's framing" : "Width and height back to 100 %") :
              "Drops the black borders, no distortion");
    fit_text(ren, ox, oy, unit, 16, 71, 228, line, told || fit_note[0] != 0, false);
    rr_menu_hints(ren, ox, oy, unit, 16, 83, 228, rrhk.pads[0] && !rr_menu_touch() ? "R stick: width/height | L2/R2: scale" :
                                                    "Arrows: adjust | Enter: apply | Esc: close", RR_MENU_HINT);
    SDL_SetRenderDrawBlendMode(ren, SDL_BLENDMODE_NONE);
}
