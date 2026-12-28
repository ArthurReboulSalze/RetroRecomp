/* D72: an internal resolution this PC does not draw in time. The game is slow and its sound breaks up, and nothing tells the player why. Over five seconds of
 * play, 8 % behind the console's rate: one notice per resolution. Only a menu, a pause or a speed change (a long frame, or the kit holding the sound) starts
 * the count again. It reads the clock, never the machine. Called once a frame has run, for a machine that says at which resolution it draws (drawn_scale). */
static void watch_load(const RrhkMachine *m) {
    enum { FRAMES = 300 };
    static Uint64 window_start, last;
    static int frames, warned;
    const int scale = m->drawn_scale ? m->drawn_scale() : 1;
    const Uint64 now = SDL_GetPerformanceCounter(), hz = SDL_GetPerformanceFrequency();
    const bool interrupted = !last || now - last > hz / 4 || rrhk_audio_held();
    last = now;
    if (scale <= 1 || warned == scale || interrupted) { window_start = now; frames = 0; return; }
    if (++frames < FRAMES) return;
    const double behind = (double)(now - window_start) / (double)hz / (frames * m->frame_seconds);
    if (behind > 1.08) {
        warned = scale;
        fprintf(stderr, "[host] internal resolution %dx: %.0f%% of the console's speed on this PC\n", scale, 100.0 / behind);
        rrhk_notice(rrhk_tr("Resolution too heavy for this PC: lower it with F2", "Resolution trop lourde pour ce PC : baisse-la avec F2"), 6000);
    }
    window_start = now;
    frames = 0;
}
