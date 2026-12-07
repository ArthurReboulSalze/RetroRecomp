/* ---- HOST_KIT D54 (6 December 2026, Arthur): « Screen refresh: the desktop's / the game's » ----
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
 * screen_rate_ok). Windows gives the desktop's mode back when the program ends, a crash or a kill included; X11 keeps a changed mode
 * after a crash (a guard waits for the Linux check).
 * The rate decided from is the machine's rate held for REFRESH_HOLD frames, never one frame's (a Game Boy recomputes its rate
 * every frame, an LCD-off frame included). Back from Alt+Tab (SDL minimizes a changed-mode window and restores it), Sync to display
 * measures the screen again. The desktop's mode comes back with the window, with « the desktop's », when the window closes
 * (SDL_DestroyWindow) and while the game is minimized. Nothing changes: in a window, when the desktop already runs at the game's
 * rate, when the screen offers no such mode at the desktop's resolution (said once for that rate), in a network session (a mode
 * change stalls one seat for a second or more: the session keeps the desktop's), under Wayland and XWayland (SDL only imitates a
 * mode there: the row says « Not on this system »), and in a hidden-window test run. */

enum { REFRESH_MODES = 256, REFRESH_HOLD = 60, REFRESH_CONFIRM = 10 };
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
    Uint32 confirm_asked;         /* the tick the question was first asked: a press older than it (made during the black screen) is no answer */
    int confirm_shown;            /* the seconds left the notice last said (rrhk_refresh_countdown) */
    int confirm_hz;               /* the rate the question names */
    char question[128];           /* the question as last shown, taken off the screen when the question goes without an answer */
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

/* The question of a mode this folder never kept (7 December 2026: Arthur saw it stay on the screen past its 10 s). It runs on the
 * clock alone: the loop asks it first at every iteration, before anything that depends on the window, the focus, a menu or the
 * machine's rate, and the event pump never holds an iteration back for long (RRHK_EVENTS_PER_ITERATION). Pure, for the kit's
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
/* Ask whether to keep `mode` (just set), within `ms`; the notice says it at once and counts down. */
void rrhk_refresh_ask(const SDL_DisplayMode *mode, Uint32 ms) {
    const Uint64 now = SDL_GetTicks64();
    swprintf(refresh.key, 32, L"%dx%d@%d", mode->w, mode->h, mode->refresh_rate);
    refresh.confirm_hz = mode->refresh_rate;
    refresh.confirm_until = now + ms;
    refresh.confirm_asked = (Uint32)now;
    refresh.confirm_shown = 0;
    refresh.question[0] = 0;
}
bool rrhk_refresh_asking(void) { return refresh.confirm_until != 0; }
/* The question ends without an answer (the mode left by F4, a session, another display): no question stays on the screen. */
static void refresh_unask(void) {
    if (!refresh.confirm_until) return;
    refresh.confirm_until = 0;
    if (refresh.question[0] && !strcmp(rrhk.status, refresh.question)) { rrhk.status[0] = 0; rrhk.status_until = 0; }
    refresh.question[0] = 0;
}
static void refresh_confirm_tick(Uint64 now) {
    const int said = rrhk_refresh_countdown(now, refresh.confirm_until, &refresh.confirm_shown);
    if (said > 0) {
        snprintf(refresh.question, sizeof refresh.question, rr_tr("Keep %d Hz? Any key keeps it, else the desktop's in %d s"),
                 refresh.confirm_hz, said);
        rrhk_notice(refresh.question, 1500);
    } else if (said < 0) {
        /* back to the desktop's: the row says it, the base file keeps it, and refresh_follow leaves the mode at once (the row changed) */
        refresh.confirm_until = 0;
        refresh.question[0] = 0;
        screen_rate = 0;
        if (rrhk_base_write_ready()) rr_ini_set(L"Interface", L"screen_rate", L"desktop", rrhk_base_file());
        rrhk_notice(rr_tr("No key pressed: back to the desktop's rate"), 4000);
        fprintf(stderr, "[host] screen refresh: not confirmed in time, the desktop's again\n");
    }
}

/* Each iteration: the screen's mode as the row, the display mode (F4), a session and the machine's stable rate want it now. Work
 * is done only when one of them changed. */
static void refresh_follow(RrhkRun *r) {
    const RrhkMachine *m = r->machine;
    if (!r->win) return;
    if (refresh.confirm_until) refresh_confirm_tick(SDL_GetTicks64());    /* first, on the clock alone (a test run asks it too) */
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
            snprintf(text, sizeof text, rr_tr("No %d Hz mode on this screen: the desktop's"), rounded);
            rrhk_notice(text, 3500);
            refresh_log("no mode at the game's rate, the desktop's kept", NULL, game_hz);
        }
    }
    if (pick == 1) {
        if (refresh.exclusive && want.refresh_rate == refresh.hz) return;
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
        rr_ini_get(L"Interface", L"screen_rate_ok", L"", kept, 32, rrhk_base_read_file());
        if (wcscmp(kept, key)) rrhk_refresh_ask(&want, REFRESH_CONFIRM * 1000u);
    } else if (refresh.exclusive) {
        SDL_SetWindowFullscreen(r->win, rrhk.fullscreen ? SDL_WINDOW_FULLSCREEN_DESKTOP : 0);
        refresh.exclusive = false; refresh.hz = 0;
        refresh_unask();                   /* F4, a session, another display: the question goes with the mode, never left on show */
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

/* Any key, pad button or mouse button while a new mode waits for its confirmation: kept, and remembered for this folder. The event
 * goes on (it does what it does as well). A key held since before the question (its repeats: the Enter that chose the row, held a
 * little long) and an event SDL queued before the question was asked are no answer: the player has not seen the screen yet. */
void rrhk_refresh_event(const SDL_Event *event) {
    if (!refresh.confirm_until) return;
    if (event->type != SDL_KEYDOWN && event->type != SDL_CONTROLLERBUTTONDOWN && event->type != SDL_MOUSEBUTTONDOWN) return;
    if (event->type == SDL_KEYDOWN && event->key.repeat) return;
    if ((Sint32)(event->common.timestamp - refresh.confirm_asked) < 0) return;
    refresh.confirm_until = 0;
    refresh.question[0] = 0;
    if (rrhk_base_write_ready()) rr_ini_set(L"Interface", L"screen_rate_ok", refresh.key, rrhk_base_file());
    rrhk_notice(rr_tr("Screen refresh kept"), 1500);
}
bool rrhk_refresh_game(void) { return screen_rate != 0; }
const char *rrhk_refresh_value(void) {
    if (refresh_wayland()) return rr_tr("Not on this system");
    if (screen_rate && rrhk_sync.mode == RRHK_SYNC_VARIABLE) return rr_tr("Not with Variable refresh");
    return rr_tr(screen_rate ? "The game's" : "The desktop's");
}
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
