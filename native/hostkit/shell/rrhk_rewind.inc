/* ---- Rewind (Arthur, 6 December 2026; HOST_KIT D50) ----
 * Off by default: an options row « Rewind: Off / 30 s / 1 min », kept for this machine ([<Console>.Options] rewind). On, the kit
 * keeps a copy of the machine every REWIND_EVERY frames in one ring allocated once (the rollback hooks of multiplayer: no file, no
 * allocation per copy, at most REWIND_MEMORY in all). Held (Backspace, or a pad combination the player binds: no default), the
 * picture goes back: every REWIND_STEP shown frames the newest copy is loaded and one frame is run from it, silent, without side
 * effects; let go, the game plays on from there. It never crosses the game's own save: when the save image (session_save) changed
 * since the last copy, every older copy is dropped. Never in a session, never in the converter's runs, only on a machine that
 * proved it (RrhkMachine.rewind: a run, back, the same run gives the same digests). The fallback counters stay cumulative. */
enum { REWIND_EVERY = 6, REWIND_STEP = 2 };
#define REWIND_MEMORY ((size_t)256 << 20)

static struct {
    bool ready, offered, active, barrier;
    int seconds;                     /* 0 (off), 30, 60 */
    uint8_t *ring;                   /* depth slots of slot_size bytes */
    size_t slot_size, *len;
    uint64_t *frame;                 /* r->frame when the copy was taken */
    int depth, newest, count, pace;
    uint8_t *save;                   /* the save image, read at each copy to see whether the game wrote it */
    size_t save_cap;
    uint64_t save_hash;
    bool save_known;
} rw;

static uint64_t rewind_hash(const uint8_t *data, size_t size) {
    uint64_t h = 1469598103934665603ull;
    for (size_t i = 0; i < size; ++i) { h ^= data[i]; h *= 1099511628211ull; }
    return h;
}
static void rewind_free(void) {
    free(rw.ring); free(rw.len); free(rw.frame); free(rw.save);
    rw.ring = NULL; rw.len = NULL; rw.frame = NULL; rw.save = NULL;
    rw.depth = rw.count = rw.newest = 0; rw.save_cap = 0; rw.save_known = false; rw.barrier = false;
}
/* The run closes: nothing kept for the next one, which reads the choice again at its first frame. */
static void rewind_close(void) { rewind_free(); memset(&rw, 0, sizeof rw); }
/* The ring for rw.seconds, or none (off, no memory): false when it could not be made. */
static bool rewind_alloc(const RrhkMachine *m) {
    rewind_free();
    if (!rw.seconds || !rw.offered) return true;
    const size_t bound = m->snap_bound();
    const double fps = m->frame_seconds > 0.0 ? 1.0 / m->frame_seconds : 60.0;
    int depth = (int)(rw.seconds * fps / REWIND_EVERY + 0.5);
    if (bound == 0 || depth < 1) return false;
    if ((size_t)depth * bound > REWIND_MEMORY) depth = (int)(REWIND_MEMORY / bound);
    if (depth < 1) return false;
    rw.ring = (uint8_t *)malloc((size_t)depth * bound);
    rw.len = (size_t *)calloc((size_t)depth, sizeof *rw.len);
    rw.frame = (uint64_t *)calloc((size_t)depth, sizeof *rw.frame);
    if (m->session_save) {
        rw.save_cap = m->session_save(NULL, 0);
        rw.save = rw.save_cap ? (uint8_t *)malloc(rw.save_cap) : NULL;
        if (rw.save_cap && !rw.save) rw.save_cap = 0;
    }
    if (!rw.ring || !rw.len || !rw.frame) { rewind_free(); return false; }
    rw.slot_size = bound; rw.depth = depth;
    return true;
}
static void rewind_options_section(const RrhkMachine *m, wchar_t *out, size_t cap) { swprintf(out, cap, L"%ls.Options", m->ini_section); }
/* Once, at the first frame: whether this run offers it, and the player's choice. */
static void rewind_setup(RrhkRun *r) {
    const RrhkMachine *m = r->machine;
    const char *testing = getenv("RETRORECOMP_TEST_REWIND"), *refused = getenv("RETRORECOMP_NO_REWIND");
    rw.ready = true;
    /* RETRORECOMP_NO_REWIND: a tool comparing builds (tools/hostkit_ab.py) keeps the pages as they were before D50 */
    rw.offered = m->rewind && m->snap_bound && m->snap_save && m->snap_load && !r->driven && !rrhk_session_on &&
                 (!r->test_frames || (testing && *testing)) && !(refused && *refused) && !(m->unattended && m->unattended());
    if (!rw.offered) return;
    wchar_t section[64];
    rewind_options_section(m, section, 64);
    const int seconds = rr_ini_int(section, L"rewind", 0, rrhk.read_file);
    rw.seconds = seconds == 30 || seconds == 60 ? seconds : 0;
    if (!rewind_alloc(m)) { rw.seconds = 0; fprintf(stderr, "[host] rewind: no memory for its copies, off\n"); }
}
bool rrhk_rewind_offered(void) { return rw.offered && !rrhk_session_on; }
bool rrhk_rewind_on(void) { return rrhk_rewind_offered() && rw.ring != NULL; }
const char *rrhk_rewind_value(void) { return rw.seconds == 60 ? "1 min" : rw.seconds == 30 ? "30 s" : rr_tr("OFF"); }
/* The options row: Off, 30 s, 1 min, Off… kept for this machine; the ring is made or freed at once. */
void rrhk_rewind_cycle(void) {
    const RrhkMachine *m = rrhk.machine;
    if (!rrhk_rewind_offered()) return;
    const int before = rw.seconds;
    rw.seconds = rw.seconds == 0 ? 30 : rw.seconds == 30 ? 60 : 0;
    wchar_t section[64], value[8];
    rewind_options_section(m, section, 64);
    swprintf(value, 8, L"%d", rw.seconds);
    if (!rrhk_write_ready() || !rr_ini_set(section, L"rewind", value, rrhk.ini_file)) {
        rw.seconds = before;
        snprintf(rrhk.status, sizeof(rrhk.status), "%s", rrhk_tr("Config unavailable", "Config inaccessible"));
        return;
    }
    if (!rewind_alloc(m)) { rw.seconds = 0; snprintf(rrhk.status, sizeof(rrhk.status), "%s", rr_tr("Not enough memory to rewind")); }
}

/* After a live frame (not silent, not idle, at the usual speed, not rewinding): every REWIND_EVERY frames, a copy. The save image
 * read first: a change since the last copy means the game wrote its save, and the copies before it go. */
static void rewind_keep(RrhkRun *r) {
    const RrhkMachine *m = r->machine;
    if (!rw.ring || rw.active || r->frame % REWIND_EVERY) return;
    if (rw.save) {
        const size_t size = m->session_save(rw.save, rw.save_cap);
        const uint64_t hash = rewind_hash(rw.save, size);
        if (rw.save_known && hash != rw.save_hash) { rw.count = 0; rw.barrier = true; }
        rw.save_hash = hash; rw.save_known = true;
    }
    const int slot = rw.count ? (rw.newest + 1) % rw.depth : 0;
    const size_t n = m->snap_save(rw.ring + (size_t)slot * rw.slot_size, rw.slot_size);
    if (!n) return;
    rw.len[slot] = n; rw.frame[slot] = r->frame;
    rw.newest = slot;
    if (rw.count < rw.depth) ++rw.count;
}

/* Held: whether this iteration rewinds. 0: play as usual; 1: a copy was loaded, run this frame from it (silent, no side effects);
 * 2: no frame (the same picture again, or nothing left to go back to). */
static int rewind_step(RrhkRun *r) {
    const RrhkMachine *m = r->machine;
    if (!rw.ready) rewind_setup(r);
    const bool held = rw.ring && rrhk.rewind_hold && !rrhk.menu && !rrhk.paused && !rrhk_session_on;
    if (!held) {
        if (rw.active) {                                   /* let go: the game plays on from the loaded point */
            rw.active = false;
            if (m->side_effects) m->side_effects(true);
            rrhk_sound_hold(false);
            rrhk_audio_pause_output(r);
            r->next = now_ticks();
        }
        return 0;
    }
    if (!rw.active) {
        rw.active = true; rw.pace = 0;
        if (m->side_effects) m->side_effects(false);
        rrhk_sound_hold(true);
        rrhk_audio_pause_output(r);
    }
    char plate[64];
    if (rw.pace++ % REWIND_STEP || !rw.count) {
        if (!rw.count) rrhk_notice(rr_tr(rw.barrier ? "The game saved here: no further back" : "Rewind: nothing further back"), 600);
        return 2;
    }
    const int slot = rw.newest;
    if (!m->snap_load(rw.ring + (size_t)slot * rw.slot_size, rw.len[slot])) { rw.count = 0; return 2; }
    r->frame = rw.frame[slot];
    rw.newest = (rw.newest + rw.depth - 1) % rw.depth;
    --rw.count;
    const double fps = m->frame_seconds > 0.0 ? 1.0 / m->frame_seconds : 60.0;
    snprintf(plate, sizeof plate, rr_tr("Rewinding: %d s"), (int)((double)rw.count * REWIND_EVERY / fps + 0.5));
    rrhk_notice(plate, 400);
    return 1;
}
