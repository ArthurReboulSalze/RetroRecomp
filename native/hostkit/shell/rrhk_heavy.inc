/* D72: an internal resolution this PC does not draw in time. The game is slow and its sound breaks up, and nothing tells the player why. Over five seconds of
 * play without a halt, 8 % behind the console's rate: one notice, until the resolution changes. A halt starts the count again: a turn of the loop that runs no
 * live frame (a menu, a pause, a match that waits for another player), a loaded state, a restart, a frame of a quarter of a second, a speed key. The
 * wait for another player's frame within a turn is taken off (begin_frame). It reads the clock, never the machine. Called once a turn (`played`: it ran a live frame), for a machine that says at which resolution it draws (drawn_scale). */
static struct { Uint64 last, start; double due; int frames, warned; } load;
static void load_restart(void) { load.last = 0; }
static void watch_load(RrhkRun *r, bool played) {
    enum { FRAMES = 300 };
    const RrhkMachine *m = r->machine;
    if (!m->drawn_scale) return;
    /* a window that the player does not see may be slowed by the desktop (Wayland), and its notice would be lost */
    const Uint32 flags = SDL_GetWindowFlags(r->win);
    const bool seen = r->test_frames || (!(flags & (SDL_WINDOW_HIDDEN | SDL_WINDOW_MINIMIZED)) && (flags & SDL_WINDOW_INPUT_FOCUS));
    const int scale = m->drawn_scale();
    const Uint64 now = SDL_GetPerformanceCounter(), hz = SDL_GetPerformanceFrequency();
    const bool halted = !played || !seen || !load.last || now - load.last > hz / 4 || rrhk_audio_held();
    load.last = played ? now : 0;
    if (halted || scale <= 1 || load.warned == scale) { load.start = now; load.due = 0.0; load.frames = 0; return; }
    load.due += m->frame_seconds;              /* frame by frame: a game may change its rate (PAL to 60 Hz) */
    if (++load.frames < FRAMES) return;
    const double behind = (double)(now - load.start) / (double)hz / load.due;
    if (behind > 1.08) {
        char text[160];
        load.warned = scale;
        fprintf(stderr, "[host] internal resolution %dx: %.0f%% of the console's speed on this PC\n", scale, 100.0 / behind);
        rrhk_notice(rrhk_key_text(rr_tr("Resolution too heavy for this PC: lower it with F2"), "F2", RRHK_COMBO_OPTIONS, text, sizeof text), 6000);
    }
    load.start = now; load.due = 0.0; load.frames = 0;
}
