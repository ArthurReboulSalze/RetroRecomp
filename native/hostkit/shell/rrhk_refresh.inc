/* ---- HOST_KIT D54 (6 December 2026, Arthur): « Real full screen: ON / OFF » (first « Screen refresh », then « Full screen ») ----
 * Included by rrhk_main.c after rrhk_shot.inc. In full screen, « the game's » changes the screen's mode to the desktop's
 * resolution at the game's own rate (50 Hz for a PAL game): SDL_WINDOW_FULLSCREEN with that display mode. On Windows SDL changes the
 * monitor's mode (ChangeDisplaySettingsEx) and keeps the same flip presents as the borderless window: the gain is the rate (Sync to
 * display then locks a 50 Hz game), never a promise on latency, which stays unmeasured. Only the game's rate itself, never twice it:
 * Sync to display locks one frame per refresh (rrhk_sync_decide), so a 100 Hz mode would change the screen for nothing (the second
 * review, 6 December 2026). Named by what it gives, not « exclusive » (.build/next-version/exclusive-fullscreen.md).
 * One choice for the games of a games folder, a base-only key ([Interface] screen_rate in that folder's datas/Retro-Recomp.ini, the
 * base file: never in a game's own settings). Nothing changes either with Sync to display on Variable refresh (the screen already
 * follows the game there). A mode not confirmed yet asks for any key or button within REFRESH_CONFIRM seconds and otherwise goes
 * back to the desktop's by itself (the player may not see the screen at all): the kept mode is remembered ([Interface]
 * screen_rate_seen). Windows gives the desktop's mode back when the program ends, a crash or a kill included; X11 keeps a changed mode
 * after a crash (a guard waits for the Linux check).
 * The rate decided from is the machine's rate held for REFRESH_HOLD frames, never one frame's (a Game Boy recomputes its rate
 * every frame, an LCD-off frame included). Back from Alt+Tab (SDL minimizes a changed-mode window and restores it), Sync to display
 * measures the screen again. The desktop's mode comes back with the window, with « the desktop's », when the window closes
 * (SDL_DestroyWindow) and while the game is minimized. Nothing changes: in a window, when the desktop already runs at the game's
 * rate, when the screen offers no such mode at the desktop's resolution (said once for that rate), in a network session (a mode
 * change stalls one seat for a second or more: the session keeps the desktop's), under Wayland and XWayland (SDL only imitates a
 * mode there: the row says « Not on this system »), and in a hidden-window test run. */

enum { REFRESH_MODES = 256, REFRESH_HOLD = 60, REFRESH_CONFIRM = 10,
       REFRESH_SEEN_PRESENTS = 3, REFRESH_SEEN_MS = 1500,   /* presented this often and this long before a key counts (a screen
                                                            takes 1 to 3 s to lock on a new mode: the lead, 7 December 2026) */
       REFRESH_UNSEEN_MS = 15000,                           /* never presented at all: back to the desktop's after this */
       REFRESH_PLATE_Y = 88 };                              /* the question's plates, in the middle of the 256 x 192 canvas */
static struct {
    bool exclusive;               /* the window holds a changed mode now */
    int hz;                       /* that mode's refresh */
    bool known;                   /* the inputs below were seen once */
    int fullscreen, rate, display;
    bool session, variable;
    double game_hz;               /* the stable rate the last decision was made for */
    double pending_hz;            /* the machine's rate now, and for how many frames it has held */
    int held;
    double stable_hz;             /* the rate held REFRESH_HOLD frames: the one decided from */
    int told_hz;                  /* the rate « no such mode » was said for (said once per rate and per choice) */
    Uint64 confirm_until;         /* a mode set but not confirmed yet: back to the desktop's at this tick */
    Uint64 confirm_asked;         /* when the mode was set and the question asked */
    Uint32 confirm_ms;            /* how long the player has, counted from the first frame that shows the question */
    Uint64 first_seen;            /* the tick of the first presented frame that showed the question, 0 before */
    int presents;                 /* the presented frames that showed it */
    bool drawn;                   /* this frame drew it (rrhk_refresh_draw), not presented yet */
    bool answerable;              /* seen long enough: a fresh press answers it */
    Uint8 keys_down[SDL_NUM_SCANCODES];   /* the keys down when it became answerable: no answer until let go and pressed again */
    int confirm_shown;            /* the seconds left the plate last said (rrhk_refresh_countdown) */
    int confirm_hz;               /* the rate the question names */
    int dropped;                  /* presses that came before the question could be seen (logged once at the end) */
    wchar_t key[32];              /* the mode set, « WxH@Hz », as remembered once confirmed */
} refresh;

static bool refresh_wayland(void) {
    const char *driver = SDL_GetCurrentVideoDriver(), *wayland = getenv("WAYLAND_DISPLAY");
    if (driver && !strcmp(driver, "wayland")) return true;
    return driver && !strcmp(driver, "x11") && wayland && *wayland;        /* XWayland: the compositor owns the mode */
}

/* The mode for a game running at `game_hz` on a screen whose desktop mode is `desk`, among the screen's `modes`. 0: the desktop
 * fits (its rate is the game's, within RRHK_REFRESH_GAP, the gap within which Sync to display's Auto locks); 1: `out` is the mode
 * to set (the desktop's resolution at the nearest whole hertz SDL lists to the game's rate); -1: no such mode. SDL 2 knows only
 * whole hertz, so 59.94 and 60 are one mode. Pure: the kit's checks give it made-up lists. */
/* How far a mode's whole hertz may be from `game_hz`: SDL 2 gives whole hertz, and Windows reports a 59.94 Hz mode as 59 (the
 * NTSC family, N x 1000/1001): both readings are tried. */
static double refresh_gap(int hz, double game_hz) {
    const double whole = SDL_fabs(hz - game_hz) / game_hz, ntsc = SDL_fabs((hz + 1) * 1000.0 / 1001.0 - game_hz) / game_hz;
    return whole < ntsc ? whole : ntsc;
}
int rrhk_refresh_pick(const SDL_DisplayMode *modes, int count, const SDL_DisplayMode *desk, double game_hz, SDL_DisplayMode *out) {
    if (!desk || game_hz <= 0.0) return 0;
    if (desk->refresh_rate > 0 && refresh_gap(desk->refresh_rate, game_hz) <= RRHK_REFRESH_GAP) return 0;
    int best = -1;
    double best_gap = RRHK_REFRESH_GAP;
    for (int i = 0; i < count; ++i) {
        if (modes[i].w != desk->w || modes[i].h != desk->h || modes[i].refresh_rate <= 0) continue;
        const double gap = refresh_gap(modes[i].refresh_rate, game_hz);
        /* the same pixel format as the desktop when two modes tie */
        if (gap < best_gap || (best >= 0 && gap == best_gap && modes[i].format == desk->format && modes[best].format != desk->format)) {
            best = i; best_gap = gap;
        }
    }
    if (best < 0) return -1;
    if (out) *out = modes[best];
    return 1;
}

static void refresh_log(const char *what, const SDL_DisplayMode *mode, double game_hz) {
    RrhkNumeric numeric;
    rrhk_numeric_begin(&numeric);
    if (mode) fprintf(stderr, "[host] screen refresh: %s, %dx%d at %d Hz for a game at %.3f Hz; physical latency unmeasured\n",
                      what, mode->w, mode->h, mode->refresh_rate, game_hz);
    else fprintf(stderr, "[host] screen refresh: %s (game %.3f Hz)\n", what, game_hz);
    rrhk_numeric_end(&numeric);
}

/* The machine's rate, kept only once it held REFRESH_HOLD frames (within 0.1 %). 0 until then. */
static double refresh_stable(const RrhkMachine *m) {
    const double now_hz = m->frame_seconds > 0.0 ? 1.0 / m->frame_seconds : 0.0;
    if (refresh.pending_hz <= 0.0 || SDL_fabs(now_hz - refresh.pending_hz) > 0.001 * refresh.pending_hz) {
        refresh.pending_hz = now_hz; refresh.held = 0;
    } else if (refresh.held < REFRESH_HOLD) ++refresh.held;
    if (refresh.held >= REFRESH_HOLD) refresh.stable_hz = refresh.pending_hz;
    return refresh.stable_hz;
}

/* The question of a mode this folder never kept (Arthur, 7 December 2026: on his first try he never saw it). The question has its
 * own plate, drawn over everything at every frame while it waits (rrhk_refresh_draw, called by the loop just before the present: the
 * menus, the F2 tiles and the notices cannot hide it), and its clock starts with the first presented frame that showed it on the new
 * mode. No press counts before it was presented REFRESH_SEEN_PRESENTS times and for REFRESH_SEEN_MS: what was pressed during the black
 * screen of the change is dropped (SDL 2 stamps an event when it pumps it, not when it was pressed, so a timestamp proves nothing),
 * and a key already down then counts only once let go and pressed again. A question never presented at all goes back to the desktop's
 * by itself after REFRESH_UNSEEN_MS. One log line says when it was shown and one how it ended (a key, the time, cancelled), so a
 * player's next run tells which case it was. The cause of what Arthur saw is not established (no real mode change can be tried here):
 * this makes both suspects impossible, an answer before the question was seen and a question never presented. Pure, for the kit's
 * checks: at tick `now`, for a question due back at `until`, -1 once the time is up, the seconds to say when they changed since
 * `*shown` (then kept there), 0 otherwise (nothing asked, or nothing new to say). */
int rrhk_refresh_countdown(Uint64 now, Uint64 until, int *shown) {
    if (!until) return 0;
    if (now >= until) return -1;
    const int left = (int)((until - now + 999) / 1000);
    if (left == *shown) return 0;
    *shown = left;
    return left;
}
static void refresh_question_log(const char *what) {
    const Uint64 now = SDL_GetTicks64();
    fprintf(stderr, "[host] screen refresh: question %s (%d Hz, asked %llu ms ago, shown in %d frames%s%s)\n", what,
            refresh.confirm_hz, (unsigned long long)(now - refresh.confirm_asked), refresh.presents,
            refresh.first_seen ? "" : ", never presented", refresh.dropped ? ", presses before it was seen dropped" : "");
}
/* Ask whether to keep `mode` (just set): the player has `ms` from the first frame that shows the question. */
void rrhk_refresh_ask(const SDL_DisplayMode *mode, Uint32 ms) {
    const Uint64 now = SDL_GetTicks64();
    swprintf(refresh.key, 32, L"%dx%d@%d", mode->w, mode->h, mode->refresh_rate);
    refresh.confirm_hz = mode->refresh_rate;
    refresh.confirm_asked = now;
    refresh.confirm_ms = ms;
    refresh.confirm_until = now + ms + REFRESH_UNSEEN_MS;     /* until it is presented; then first_seen + ms */
    refresh.first_seen = 0;
    refresh.presents = refresh.confirm_shown = refresh.dropped = 0;
    refresh.drawn = refresh.answerable = false;
    memset(refresh.keys_down, 0, sizeof refresh.keys_down);
    fprintf(stderr, "[host] screen refresh: question asked for %d Hz\n", mode->refresh_rate);
}
bool rrhk_refresh_asking(void) { return refresh.confirm_until != 0; }
/* The question ends (an answer, the time, a cancel): the machine runs again, but every key, pad button and mouse button down now is
 * the player's answer or a press made for the question, never the game's: hidden from it until let go (rrhk_hold_input). */
static void refresh_end(void) {
    refresh.confirm_until = 0;
    rrhk_hold_input();
}
bool rrhk_refresh_answerable(void) { return refresh.confirm_until && refresh.answerable; }
int rrhk_refresh_seen_frames(void) { return refresh.confirm_until ? refresh.presents : 0; }     /* for the kit's checks */
/* The question ends without an answer (the mode left by F4, a session, another display, a mode already kept, a mode not set). */
static void refresh_unask(const char *why) {
    if (!refresh.confirm_until) return;
    char what[96];
    snprintf(what, sizeof what, "cancelled: %s", why);
    refresh_question_log(what);
    refresh_end();
}
static void refresh_confirm_tick(Uint64 now) {
    if (rrhk_refresh_countdown(now, refresh.confirm_until, &refresh.confirm_shown) >= 0) return;
    /* back to the desktop's: the row says it, the base file keeps it, and refresh_follow leaves the mode at once (the row changed) */
    refresh_question_log(refresh.first_seen ? "not answered in time: the desktop's again" : "never shown: the desktop's again");
    refresh_end();
    screen_rate = 0;
    if (rrhk_base_write_ready()) rr_ini_set(L"Interface", L"screen_rate", L"desktop", rrhk_base_file());
    rrhk_notice(rr_tr("No key pressed: back to borderless"), 4000);
}
/* Just before each present: the question's plate over everything, with the seconds left (the whole time until it was seen). */
void rrhk_refresh_draw(SDL_Renderer *renderer) {
    if (!refresh.confirm_until || !renderer) return;
    const Uint64 now = SDL_GetTicks64();
    const Uint64 until = refresh.first_seen ? refresh.confirm_until : now + refresh.confirm_ms;
    int left = until > now ? (int)((until - now + 999) / 1000) : 1;      /* never a wrapped number at the very end */
    if (left < 1) left = 1;
    char text[160];
    snprintf(text, sizeof text, rr_tr("Keep %d Hz? Any key keeps it, else borderless in %d s"), refresh.confirm_hz, left);
    /* two plates in the middle of the screen, the question over its answer (one line would be cut in some languages) */
    char *rest = strchr(text, '?');
    int ox, oy, unit;
    rr_menu_layout(renderer, &ox, &oy, &unit);
    if (rest && rest[1]) {
        *++rest = 0;
        ++rest;
        while (*rest == ' ') ++rest;
        rr_menu_plate(renderer, ox, oy, unit, REFRESH_PLATE_Y - 9, text, -1);
        rr_menu_plate(renderer, ox, oy, unit, REFRESH_PLATE_Y + 9, rest, -1);
    } else rr_menu_plate(renderer, ox, oy, unit, REFRESH_PLATE_Y, text, -1);
    refresh.drawn = true;
}
/* Just after each present: a frame that showed the question counts, when it could be seen (`visible`: the window is neither hidden
 * nor minimised and has the keyboard; a full-screen window that lost it is minimised by SDL and the desktop's mode is back); seen
 * long enough, a fresh press answers it. A present that failed cannot be told (SDL 2 says nothing). */
void rrhk_refresh_presented(bool visible) {
    if (!refresh.confirm_until || !refresh.drawn) return;
    refresh.drawn = false;
    if (!visible) return;
    const Uint64 now = SDL_GetTicks64();
    ++refresh.presents;
    if (!refresh.first_seen) {
        refresh.first_seen = now;
        refresh.confirm_until = now + refresh.confirm_ms;      /* the player's whole time, from what they can see */
        refresh_question_log("shown");
    }
    if (!refresh.answerable && refresh.presents >= REFRESH_SEEN_PRESENTS && now - refresh.first_seen >= REFRESH_SEEN_MS) {
        int count = 0;
        const Uint8 *state = SDL_GetKeyboardState(&count);
        for (int i = 0; i < count && i < SDL_NUM_SCANCODES; ++i) refresh.keys_down[i] = state[i];
        refresh.answerable = true;
    }
}

/* Each iteration: the screen's mode as the row, the display mode (F4), a session and the machine's stable rate want it now. Work
 * is done only when one of them changed. */
static void refresh_follow(RrhkRun *r) {
    const RrhkMachine *m = r->machine;
    if (!r->win) return;
    if (refresh.confirm_until) refresh_confirm_tick(SDL_GetTicks64());    /* the question's clock, before the rest (a test run too) */
    if (r->test_frames) return;
    const double game_hz = refresh_stable(m);
    const int display = SDL_GetWindowDisplayIndex(r->win);
    const bool session = rrhk_session_on;
    if (refresh.known && refresh.fullscreen == (rrhk.fullscreen != 0) && refresh.rate == screen_rate && refresh.display == display &&
        refresh.game_hz == game_hz && refresh.session == session && refresh.variable == (rrhk_sync.mode == RRHK_SYNC_VARIABLE)) return;
    if (refresh.rate != screen_rate) refresh.told_hz = 0;              /* the choice made again: a refusal is said again */
    refresh.known = true; refresh.fullscreen = rrhk.fullscreen != 0; refresh.rate = screen_rate; refresh.display = display;
    refresh.game_hz = game_hz; refresh.session = session; refresh.variable = rrhk_sync.mode == RRHK_SYNC_VARIABLE;
    SDL_DisplayMode want, desk;
    int pick = 0;
    if (rrhk.fullscreen && screen_rate && game_hz > 0.0 && !session && !refresh_wayland() && rrhk_sync.mode != RRHK_SYNC_VARIABLE &&
        display >= 0 &&
        SDL_GetDesktopDisplayMode(display, &desk) == 0) {
        static SDL_DisplayMode modes[REFRESH_MODES];
        int count = SDL_GetNumDisplayModes(display);
        if (count > REFRESH_MODES) count = REFRESH_MODES;
        int listed = 0;
        for (int i = 0; i < count; ++i) if (SDL_GetDisplayMode(display, i, &modes[listed]) == 0) ++listed;
        pick = rrhk_refresh_pick(modes, listed, &desk, game_hz, &want);
        const int rounded = (int)(game_hz + 0.5);
        if (pick < 0 && refresh.told_hz != rounded) {
            char text[96];
            refresh.told_hz = rounded;
            snprintf(text, sizeof text, rr_tr("No %d Hz mode on this screen: borderless"), rounded);
            rrhk_notice(text, 3500);
            refresh_log("no mode at the game's rate, the desktop's kept", NULL, game_hz);
        }
    }
    if (pick == 1) {
        if (refresh.exclusive && want.refresh_rate == refresh.hz) return;
        refresh_unask("another mode");     /* a question never outlives its mode */
        if (SDL_SetWindowDisplayMode(r->win, &want) != 0 || SDL_SetWindowFullscreen(r->win, SDL_WINDOW_FULLSCREEN) != 0) {
            fprintf(stderr, "[host] screen refresh: the mode could not be set (SDL: %s), the desktop's kept\n", SDL_GetError());
            SDL_SetWindowFullscreen(r->win, SDL_WINDOW_FULLSCREEN_DESKTOP);
            refresh.exclusive = false; refresh.hz = 0;
            return;
        }
        refresh.exclusive = true; refresh.hz = want.refresh_rate;
        refresh_log("the game's", &want, game_hz);
        /* a mode this folder never kept: a key or a button confirms it, else back to the desktop's (the screen may show nothing) */
        wchar_t kept[32], key[32];
        swprintf(key, 32, L"%dx%d@%d", want.w, want.h, want.refresh_rate);
        /* « screen_rate_seen », not the earlier « screen_rate_ok »: a build whose question could be answered unseen wrote that one
         * (Arthur's base file, 7 December 2026); D54 was never released, so it is simply not read */
        rr_ini_get(L"Interface", L"screen_rate_seen", L"", kept, 32, rrhk_base_read_file());
        if (wcscmp(kept, key)) rrhk_refresh_ask(&want, REFRESH_CONFIRM * 1000u);
    } else if (refresh.exclusive) {
        SDL_SetWindowFullscreen(r->win, rrhk.fullscreen ? SDL_WINDOW_FULLSCREEN_DESKTOP : 0);
        refresh.exclusive = false; refresh.hz = 0;
        refresh_unask(session ? "a network session" : "the desktop's mode");   /* the question goes with its mode */
        refresh_log(session ? "the desktop's again (a network session)" : "the desktop's again", NULL, game_hz);
    } else {
        return;
    }
    /* the screen's rate changed: Sync to display measures it again */
    rrhk_sync.remeasure = true;
    rrhk_sync.announce = true;
}

static void refresh_close(void) { memset(&refresh, 0, sizeof refresh); }

/* Back to the game after Alt+Tab (focus gained, window restored): SDL sets the changed mode again; Sync to display measures it. */
void rrhk_refresh_focus(void) {
    if (!refresh.exclusive) return;
    rrhk_sync.remeasure = true;
    rrhk_sync.announce = true;
}

/* Any key, pad button or mouse button while a new mode waits for its confirmation. true: the event is the question's (it goes no
 * further: the Enter that keeps the mode does not also flip the row back). Before the question was seen long enough every press is
 * dropped; a key already down then is the player's only once let go and pressed again; a release goes on as usual. */
bool rrhk_refresh_event(const SDL_Event *event) {
    if (!refresh.confirm_until) return false;
    if (event->type == SDL_KEYUP) {
        if (event->key.keysym.scancode < SDL_NUM_SCANCODES) refresh.keys_down[event->key.keysym.scancode] = 0;
        return false;
    }
    if (event->type != SDL_KEYDOWN && event->type != SDL_CONTROLLERBUTTONDOWN && event->type != SDL_MOUSEBUTTONDOWN) return false;
    if (event->type == SDL_KEYDOWN) {
        const SDL_Scancode key = event->key.keysym.scancode;
        const Uint16 mod = event->key.keysym.mod;
        /* the keys a player presses to get out (the lead, 7 December 2026): Escape, F4, Alt+Enter, Alt+F4 mean « the desktop's
         * rate, now », at any moment, and then do what they always do */
        if (!event->key.repeat && (key == SDL_SCANCODE_ESCAPE || key == SDL_SCANCODE_F4 ||
                                   ((mod & KMOD_ALT) && (key == SDL_SCANCODE_RETURN || key == SDL_SCANCODE_KP_ENTER)))) {
            char how[80];
            snprintf(how, sizeof how, "refused by %s%s: the desktop's again", (mod & KMOD_ALT) ? "Alt+" : "", SDL_GetScancodeName(key));
            refresh_question_log(how);
            refresh_end();
            screen_rate = 0;
            if (rrhk_base_write_ready()) rr_ini_set(L"Interface", L"screen_rate", L"desktop", rrhk_base_file());
            rrhk_notice(rr_tr("Real full screen: OFF"), 3000);     /* said, so a refusal is never silent */
            return false;
        }
        /* a modifier alone is never an answer (Alt of Alt+Tab, Ctrl, Shift, the Windows key) */
        if (key == SDL_SCANCODE_LCTRL || key == SDL_SCANCODE_RCTRL || key == SDL_SCANCODE_LSHIFT || key == SDL_SCANCODE_RSHIFT ||
            key == SDL_SCANCODE_LALT || key == SDL_SCANCODE_RALT || key == SDL_SCANCODE_LGUI || key == SDL_SCANCODE_RGUI)
            return false;
    }
    if (event->type == SDL_CONTROLLERBUTTONDOWN) rrhk_options_observe(event);    /* taken, but the pad's held mask stays true */
    if (!refresh.answerable) { ++refresh.dropped; return true; }
    if (event->type == SDL_KEYDOWN && (event->key.repeat || (event->key.keysym.scancode < SDL_NUM_SCANCODES &&
                                                             refresh.keys_down[event->key.keysym.scancode]))) return true;
    char how[80];
    snprintf(how, sizeof how, "kept by %s", event->type == SDL_KEYDOWN ? SDL_GetScancodeName(event->key.keysym.scancode) :
             event->type == SDL_MOUSEBUTTONDOWN ? "a mouse button" : "a pad button");
    refresh_question_log(how);
    refresh_end();
    if (rrhk_base_write_ready()) rr_ini_set(L"Interface", L"screen_rate_seen", refresh.key, rrhk_base_file());
    rrhk_notice(rr_tr("Real full screen: ON, kept"), 1500);
    return true;
}
bool rrhk_refresh_game(void) { return screen_rate != 0; }
const char *rrhk_refresh_value(void) {
    if (refresh_wayland()) return rr_tr("Not on this system");
    if (screen_rate && rrhk_sync.mode == RRHK_SYNC_VARIABLE) return rr_tr("Not with Variable refresh");
    return rr_tr(screen_rate ? "ON" : "OFF");
}
bool rrhk_refresh_offered(void) { return !refresh_wayland(); }
/* The row pressed: kept in the base file (this PC), never in a game's own settings (D36). */
void rrhk_refresh_cycle(void) {
    if (refresh_wayland()) {
        snprintf(rrhk.status, sizeof rrhk.status, "%s", rr_tr("Not on this system"));
        return;
    }
    screen_rate = !screen_rate;
    if (!rrhk_base_write_ready() || !rr_ini_set(L"Interface", L"screen_rate", screen_rate ? L"game" : L"desktop", rrhk_base_file()))
        snprintf(rrhk.status, sizeof(rrhk.status), "%s", rrhk_tr("Config unavailable", "Config inaccessible"));
}
