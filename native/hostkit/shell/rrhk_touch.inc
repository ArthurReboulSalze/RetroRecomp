/* ---- Touch and the mouse in the menus (Arthur, 26 December 2026) ---- included by rrhk_events.c.
 * Every menu by finger, on every system: a page says where its rows, tiles and buttons are while it draws (rr_menu_hot, retro_menu.c).
 * - A press let go in place chooses what is under it and sends the key it stands for, so that each page keeps one way of doing things.
 * - A finger moved up or down moves the list, moved sideways turns the page (the saves, the covers and a slider of « Fit the picture »
 *   move by themselves). A press beside the panel closes the menu, and one anywhere on the Pause page resumes.
 * - The mouse does the same with its left button, but beside the panel, where it does nothing.
 * It acts when let go: a gun game whose menu closes on the press would fire. What is under it is read at the press: the panel changes size
 * when a finger takes over from the keys, and the list is then drawn elsewhere. */
enum { TOUCH_SLOP = 6, TOUCH_LINE = 10, TOUCH_TURN = 40, TOUCH_SLOT = 44 };      /* the menu's own units */
enum { TOUCH_ASKED = 400 };       /* milliseconds: the second press of a double click acts on nothing the first one opened, a question above all */
static struct { Uint32 sent_at; int sent_from; bool down, finger, turned, scrolled, found, inside, answered; RrMenuHot hot; int menu, way, x, y, last_x, last_y; SDL_FingerID id; } touch;      /* way: 0 in place, 1 sideways, 2 up and down */

/* A key pressed and let go, or a pad's button (RR_MENU_HOT_PAD), as the page reads them. */
static void touch_key(int key) {
    SDL_Event e;
    for (int up = 0; up < 2; ++up) {
        SDL_zero(e);
        if (key < 0) {
            e.type = up ? SDL_CONTROLLERBUTTONUP : SDL_CONTROLLERBUTTONDOWN;
            e.cbutton.which = TOUCH_PAD; e.cbutton.button = (Uint8)(-1 - key); e.cbutton.state = up ? SDL_RELEASED : SDL_PRESSED;
        } else {
            e.type = up ? SDL_KEYUP : SDL_KEYDOWN;
            e.key.state = up ? SDL_RELEASED : SDL_PRESSED; e.key.padding2 = TOUCH_MARK;
            e.key.keysym.scancode = (SDL_Scancode)key; e.key.keysym.sym = SDL_GetKeyFromScancode((SDL_Scancode)key);
        }
        SDL_PushEvent(&e);
    }
}
/* What the player uses now, for the hints: a finger, or keys and buttons. Back (Escape) and the pad drawn on the screen are no change. */
/* Android: a key of the ColecoVision's keypad drawn on the screen comes as a key of its own (arm64/android Keys.java) */
static bool touch_drawn_key(SDL_Scancode k) {
    return RRHK_NO_WINDOW && ((k >= SDL_SCANCODE_1 && k <= SDL_SCANCODE_0) || k == SDL_SCANCODE_LEFTBRACKET || k == SDL_SCANCODE_RIGHTBRACKET);
}
static void touch_observe(const SDL_Event *e) {
    if (e->type == SDL_FINGERDOWN) rrhk_touched = true;
    else if (e->type == SDL_MOUSEBUTTONDOWN && e->button.which != SDL_TOUCH_MOUSEID) rrhk_touched = false;
    else if (e->type == SDL_KEYDOWN && !e->key.repeat && e->key.padding2 != TOUCH_MARK && e->key.keysym.scancode != SDL_SCANCODE_ESCAPE &&
             e->key.keysym.scancode != SDL_SCANCODE_AC_BACK && !touch_drawn_key(e->key.keysym.scancode)) rrhk_touched = false;
    else if (e->type == SDL_CONTROLLERBUTTONDOWN && rrhk_touched && e->cbutton.which != TOUCH_PAD) {
        const char *name = SDL_GameControllerName(SDL_GameControllerFromInstanceID(e->cbutton.which));
        if (!name || strcmp(name, "Retro-Recomp touch pad")) rrhk_touched = false;
    }
}
/* For a pad drawn on the screen: 0 the game plays; 1 a menu reads the pad, whose buttons are then named by what they do there; 2 a menu waits for the button of an action. */
int rrhk_menu_state(void) { return !rrhk.menu ? 0 : rrhk.capturing || rrhk_combo_busy() ? 2 : 1; }
/* « Touch pad: D-pad / Floating stick » (Arthur, 27 December 2026), kept for this machine in [<Console>.Video] touch_stick; read by the app from its own thread.
 * While a gun is plugged, « No D-pad / D-pad » instead, in touch_gun: the finger that aims takes the whole screen, and few of these games read a direction. */
int rrhk_touch_ways(void) { return !rrhk_drawn_pad ? RRHK_WAYS_CROSS : rrhk_gun_plugged() ? (rrhk.touch_gun ? RRHK_WAYS_CROSS : RRHK_WAYS_NONE) : rrhk.touch_stick ? RRHK_WAYS_STICK : RRHK_WAYS_CROSS; }
const char *rrhk_touch_ways_name(void) { const int w = rrhk_touch_ways(); return w == RRHK_WAYS_STICK ? "Floating stick" : w == RRHK_WAYS_NONE ? "No D-pad" : "D-pad"; }
void rrhk_touch_ways_next(void) {
    const bool gun = rrhk_gun_plugged();
    int *const kept = gun ? &rrhk.touch_gun : &rrhk.touch_stick;
    *kept = !*kept;
    rrhk_notice(rr_tr(rrhk_touch_ways_name()), 1800);
    if (!rrhk_write_ready() || !rr_display_save(rrhk.ini_file, rrhk.data_dir, rrhk.video_section, gun ? L"touch_gun" : L"touch_stick", *kept))
        snprintf(rrhk.status, sizeof rrhk.status, "%s", rr_tr("Config unavailable"));
}
static void touch_choose(void) {
    const RrMenuHot *hot = touch.found ? &touch.hot : NULL;
    if (rrhk.capturing || rrhk_combo_busy()) {      /* a control is waited for: a press can only give it up */
        if (hot ? hot->key == SDL_SCANCODE_ESCAPE : touch.finger && !touch.inside) touch_key(SDL_SCANCODE_ESCAPE);
        else if (hot && !hot->row && hot->key == SDL_SCANCODE_RETURN && rrhk_combo_moving()) touch_key(SDL_SCANCODE_RETURN);      /* « move it here » */
    } else if (hot) {
        if (hot->row) *hot->row = hot->value;
        if (hot->row2) *hot->row2 = hot->value2;
        if (hot->flag) *hot->flag = hot->on;
        /* Restore defaults asks for a press that chooses it, then one that does it: a list pulled to its end has chosen it without one */
        const bool only_chosen = touch.scrolled && hot->row && rrhk.menu == RRHK_MENU_CONTROLS && rrhk_restore_row();
        touch.scrolled = false;
        if (hot->key && !only_chosen) { touch.sent_at = SDL_GetTicks(); touch.sent_from = rrhk_menu_place(); touch_key(hot->key); }
    } else if (touch.finger && (rrhk.menu == RRHK_MENU_PAUSE || (rrhk.menu != RRHK_MENU_FIT && rrhk.menu != RRHK_MENU_BUNDLE && !touch.inside)))
        touch_key(SDL_SCANCODE_ESCAPE);
}
/* One line of the list, once per picture: the last row shown is chosen first, then the page's own Down shows the next. */
static bool touch_scroll(bool below) {
    if (rrhk.menu == RRHK_MENU_HELP) { rrhk_help_scroll(below ? 1 : -1); return true; }
    if (!rr_menu_more(below) || !rr_menu_hot_fresh()) return false;
    const RrMenuHot *edge = rr_menu_hot_edge(below);
    if (!edge) return false;
    touch.scrolled = true;
    if (*edge->row != edge->value) { *edge->row = edge->value; return false; }
    touch_key(below ? SDL_SCANCODE_DOWN : SDL_SCANCODE_UP);
    return true;
}
static void touch_move(int unit) {
    const int dx = touch.x - touch.last_x, dy = touch.y - touch.last_y;
    if (!touch.way) {
        if (SDL_abs(dx) < TOUCH_SLOP * unit && SDL_abs(dy) < TOUCH_SLOP * unit) return;
        touch.way = SDL_abs(dx) > SDL_abs(dy) ? 1 : 2;
        if (rrhk.menu == RRHK_MENU_FIT) {
            if (touch.found && touch.hot.row && !touch.hot.key) *touch.hot.row = touch.hot.value; else touch.turned = true;      /* not on a slider */
        }
    }
    if (rrhk.capturing || rrhk_combo_busy() || rrhk_pad_key_choosing()) return;
    if (touch.way == 2) {
        if (SDL_abs(dy) >= TOUCH_LINE * unit && rrhk.menu != RRHK_MENU_FIT && touch_scroll(dy < 0)) touch.last_y += dy < 0 ? -TOUCH_LINE * unit : TOUCH_LINE * unit;
        return;
    }
    if (rrhk.menu == RRHK_MENU_FIT) {
        for (int left = SDL_abs(dx) / unit; left > 0 && !touch.turned; --left) {
            touch_key(dx < 0 ? SDL_SCANCODE_LEFT : SDL_SCANCODE_RIGHT); touch.last_x += dx < 0 ? -unit : unit;
        }
    } else if (rrhk.menu == RRHK_MENU_SAVES || rrhk.menu == RRHK_MENU_BUNDLE) {
        if (SDL_abs(dx) >= TOUCH_SLOT * unit) { rrhk_saves_to_slots(); touch_key(dx < 0 ? SDL_SCANCODE_RIGHT : SDL_SCANCODE_LEFT); touch.last_x += dx < 0 ? -TOUCH_SLOT * unit : TOUCH_SLOT * unit; }
    } else if (rrhk_pages_ring(rrhk.menu) && !touch.turned && SDL_abs(dx) >= TOUCH_TURN * unit) {
        touch.turned = touch.scrolled = true;     /* one page for one movement; the row kept may be the other page's last */
        rrhk_turn_page(dx < 0 ? 1 : -1);
        touch.menu = rrhk.menu;
    }
}
/* Before every reader of the event. True: it was the menus' alone. */
static bool rrhk_touch_event(const SDL_Event *e) {
    touch_observe(e);
    const bool finger = e->type == SDL_FINGERDOWN || e->type == SDL_FINGERMOTION || e->type == SDL_FINGERUP;
    const bool mouse = e->type == SDL_MOUSEBUTTONDOWN || e->type == SDL_MOUSEBUTTONUP ? e->button.button == SDL_BUTTON_LEFT : e->type == SDL_MOUSEMOTION;
    if (!finger && !mouse) return false;
    if (finger && touch.answered) { touch.down = false; if (e->type == SDL_FINGERUP) touch.answered = false; return true; }
    if (!rrhk.menu || rrhk_chat_open() || rrhk_refresh_asking()) {      /* the screen-mode question takes the mouse press SDL makes of a finger; the finger's own events follow it */
        touch.down = false;
        if (e->type == SDL_MOUSEBUTTONDOWN && e->button.which == SDL_TOUCH_MOUSEID && rrhk_refresh_asking()) touch.answered = true;
        return false;
    }
    if (mouse && (e->type == SDL_MOUSEMOTION ? e->motion.which : e->button.which) == SDL_TOUCH_MOUSEID) return e->type == SDL_MOUSEBUTTONDOWN;      /* the finger's own events are read */
    if (mouse && SDL_GetRelativeMouseMode()) return false;
    SDL_Window *win = rrhk_window();
    SDL_Renderer *ren = win ? SDL_GetRenderer(win) : NULL;
    int w, h, ww, wh, ox, oy, unit;
    if (!ren || SDL_GetRendererOutputSize(ren, &w, &h)) return finger;
    SDL_GetWindowSize(win, &ww, &wh);
    if (ww <= 0 || wh <= 0) return finger;
    const bool down = e->type == SDL_FINGERDOWN || e->type == SDL_MOUSEBUTTONDOWN, up = e->type == SDL_FINGERUP || e->type == SDL_MOUSEBUTTONUP;
    if (!down && (!touch.down || touch.finger != finger || (finger && touch.id != e->tfinger.fingerId))) return finger;
    if (down && touch.down && touch.finger) return finger;      /* a second finger */
    touch.x = finger ? (int)(e->tfinger.x * (float)w) : (e->type == SDL_MOUSEMOTION ? e->motion.x : e->button.x) * w / ww;
    touch.y = finger ? (int)(e->tfinger.y * (float)h) : (e->type == SDL_MOUSEMOTION ? e->motion.y : e->button.y) * h / wh;
    SDL_Rect panel = {0, 0, 256, 192};
    if (rrhk.menu == RRHK_MENU_QUIT) panel = rrhk_quit_box();
    if (down) {
        if (rrhk_menu_place() != rrhk_menu_drawn() ||
            (touch.sent_at && rrhk_menu_place() != touch.sent_from && SDL_GetTicks() - touch.sent_at < TOUCH_ASKED) ||
            (rrhk.menu == RRHK_MENU_QUIT && SDL_GetTicks() - rrhk_quit_asked_at() < TOUCH_ASKED)) { touch.down = false; return finger; }
        const RrMenuHot *hot = rr_menu_hot_at(touch.x, touch.y);
        rr_menu_shown_layout(&ox, &oy, &unit);
        const SDL_Point at = {touch.x - ox, touch.y - oy};
        panel.x *= unit; panel.y *= unit; panel.w *= unit; panel.h *= unit;
        touch.inside = SDL_PointInRect(&at, &panel);
        touch.found = hot != NULL;
        if (hot) touch.hot = *hot;
        touch.down = true; touch.finger = finger; touch.turned = false; touch.menu = rrhk.menu; touch.way = 0;
        touch.last_x = touch.x; touch.last_y = touch.y; touch.id = finger ? e->tfinger.fingerId : 0;
        return finger;
    }
    if (up) touch.down = false;
    if (touch.menu != rrhk.menu) return finger;                 /* the menu it began on is gone */
    rr_menu_panel_layout(ren, rrhk.menu == RRHK_MENU_FIT ? RRHK_BAR_PERCENT : RRHK_PANEL_PERCENT, &ox, &oy, &unit);
    if (unit <= 0) return finger;
    touch_move(unit);
    if (up && !touch.way) touch_choose();
    return finger;
}
