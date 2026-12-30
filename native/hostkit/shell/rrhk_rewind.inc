/* ---- Rewind (Arthur, 6 December 2026; HOST_KIT D53) ----
 * Off by default: an options row « Rewind: Off / 30 s / 1 min », kept for this machine ([<Console>.Options] rewind). On, the kit
 * keeps a copy of the machine every REWIND_EVERY frames in one ring allocated once (the rollback hooks of multiplayer: no file, no
 * allocation per copy, at most REWIND_MEMORY in all). Held (Backspace, or a pad combination the player binds: no default), the
 * picture goes back: every REWIND_STEP shown frames the newest copy is loaded and one frame is run from it, silent, without side
 * effects; let go, the game plays on from there. It never crosses the game's own save: the save image (session_save, read-only) is
 * read at each copy and again when a hold begins, and a change drops every older copy (the wall); a machine whose save image cannot
 * be read offers no rewind. Never in a session, never in the converter's runs, only on a machine that proved it (RrhkMachine.rewind:
 * a run, back, the same run gives the same digests). Off, nothing runs: the size of a copy (snap_bound, one snapshot on some
 * machines) is asked only when the option is on; a build without a copy (a bound of 0) then reads « Not with this game ». A reset
 * (Shift+F1, the pad's Restart), a quick load and a resumed session forget the copies. The fallback counters stay cumulative. RETRORECOMP_NO_REWIND keeps it off (tools/hostkit_ab.py). */
/* A save is a burst: the copies in a row whose save image changed (a serial EEPROM is written over about a second) count once.
 * Off for the run (the save memory is the game's work memory) when one burst lasts REWIND_LONG copies, or when REWIND_EVENTS
 * bursts begin within the last REWIND_WINDOW copies. Measured 6 December 2026: .build/hostkit-debts/rewind-smoke/measure.log. */
enum { REWIND_EVERY = 6, REWIND_STEP = 2, REWIND_TOLD = 3, REWIND_WINDOW = 40, REWIND_EVENTS = 8, REWIND_LONG = 30, REWIND_SHORT = 2 };
#define REWIND_MEMORY ((size_t)256 << 20)

static struct {
    bool ready, offered, active, barrier;
    int seconds;                     /* 0 (off), 30, 60: the row's choice */
    uint8_t *ring;                   /* depth slots of slot_size bytes */
    size_t slot_size, *len;
    uint64_t *frame;                 /* r->frame when the copy was taken */
    int depth, newest, count, pace, walls, copies, burst, loaded;
    uint64_t history;                /* the last REWIND_WINDOW copies, a bit set where a save (a burst of changes) began */
    bool last_wall;                  /* the copy before saw a change */
    bool work_memory;                /* the game writes its save memory all the time: no rewind for this run */
    bool no_copy;                    /* the build has no copy (a bound of 0): no rewind for this run */
    bool told_short;                 /* « saves often » said once */
    uint8_t *save;                   /* the save image, read at each copy and at each hold to see whether the game wrote it */
    size_t save_cap;
    uint64_t save_hash;
    bool save_known;
    char value[16];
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
/* What the ring holds goes: a reset, a quick load (F9), a resumed session; the save image is read again at the next copy. */
static void rewind_forget(void) { rw.count = rw.newest = 0; rw.barrier = false; rw.save_known = false; rw.last_wall = false; rw.burst = 0; }
void rrhk_rewind_forget(void) { rewind_forget(); load_restart(); }      /* Shift+F1 (rrhk_events.c) */
/* The run closes (the window's close box included, a hold still down): the side effects come back first, so that the machine's exit
 * save is written (the NES writes its battery file only then), then the ring goes and the choice is forgotten. */
static void rewind_close(RrhkRun *r) {
    const RrhkMachine *m = r->machine;
    if (rw.active) {
        if (m && m->side_effects) m->side_effects(true);
        rrhk_sound_hold(r->speed != 100);
    }
    if (rw.seconds && rw.walls) fprintf(stderr, "[host] rewind: the game wrote its save %d time(s); no copy from before those was kept\n", rw.walls);
    rewind_free(); memset(&rw, 0, sizeof rw);
}
/* The ring for rw.seconds, or none (off): false when it could not be made, the save image's buffer included (no wall, no rewind).
 * The copy's size is asked here, so only once the option is on; a bound of 0 sets no_copy (the row then says so). */
static bool rewind_alloc(const RrhkMachine *m) {
    rewind_free();
    if (!rw.seconds || !rw.offered || rw.work_memory || rw.no_copy) return true;
    const size_t bound = m->snap_bound();
    const double fps = m->frame_seconds > 0.0 ? 1.0 / m->frame_seconds : 60.0;
    int depth = (int)(rw.seconds * fps / REWIND_EVERY + 0.5);
    if (bound == 0) { rw.no_copy = true; rw.seconds = 0; fprintf(stderr, "[host] rewind: this build has no copy, off\n"); return true; }
    if (depth < 1) return false;
    if ((size_t)depth * bound > REWIND_MEMORY) depth = (int)(REWIND_MEMORY / bound);
    if (depth < 1) return false;
    if (m->session_save) {
        const size_t cap = m->session_save(NULL, 0);
        if (cap && !(rw.save = (uint8_t *)malloc(cap))) return false;
        rw.save_cap = cap;
    }
    rw.ring = (uint8_t *)malloc((size_t)depth * bound);
    rw.len = (size_t *)calloc((size_t)depth, sizeof *rw.len);
    rw.frame = (uint64_t *)calloc((size_t)depth, sizeof *rw.frame);
    if (!rw.ring || !rw.len || !rw.frame) { rewind_free(); return false; }
    rw.slot_size = bound; rw.depth = depth;
    return true;
}
static void rewind_options_section(const RrhkMachine *m, wchar_t *out, size_t cap) { swprintf(out, cap, L"%ls.Options", m->ini_section); }
static int rewind_read_seconds(const RrhkMachine *m) {
    wchar_t section[64];
    rewind_options_section(m, section, 64);
    const int seconds = rr_ini_int(section, L"rewind", 0, rrhk.read_file);
    return seconds == 30 || seconds == 60 ? seconds : 0;
}
/* Once, at the first frame: whether this run offers it, and the player's choice. */
static void rewind_setup(RrhkRun *r) {
    const RrhkMachine *m = r->machine;
    const char *testing = getenv("RETRORECOMP_TEST_REWIND"), *refused = getenv("RETRORECOMP_NO_REWIND");
    rw.ready = true;
    rw.offered = m->rewind && m->snap_bound && m->snap_save && m->snap_load && !r->driven && !rrhk_session_on &&
                 (!r->test_frames || (testing && *testing)) && !(refused && *refused) && !(m->unattended && m->unattended());
    if (!rw.offered) return;
    rw.seconds = rewind_read_seconds(m);
    if (!rewind_alloc(m)) { rw.seconds = 0; fprintf(stderr, "[host] rewind: no memory for its copies, off\n"); }
}
/* « Settings: Shared / This game » (D36): the other file's choice, now. */
static void rewind_reload(void) {
    const RrhkMachine *m = rrhk.machine;
    if (!rw.ready || !rw.offered || !m) return;
    const int seconds = rewind_read_seconds(m);
    if (seconds == rw.seconds) return;
    rw.seconds = seconds;
    if (!rewind_alloc(m)) rw.seconds = 0;
}
bool rrhk_rewind_offered(void) { return rw.offered && !rrhk_session_on; }
bool rrhk_rewinding(void) { return rw.active; }
bool rrhk_rewind_on(void) { return rrhk_rewind_offered() && rw.ring != NULL; }
/* The row's value: Off, 30 s, 1 min, or the seconds the memory holds when a copy is too large for the choice. */
const char *rrhk_rewind_value(void) {
    if (rw.work_memory || rw.no_copy) return rr_tr("Not with this game");
    if (!rw.seconds || !rw.ring) return rr_tr("OFF");
    const RrhkMachine *m = rrhk.machine;
    const double fps = m && m->frame_seconds > 0.0 ? 1.0 / m->frame_seconds : 60.0;
    const int held = (int)((double)rw.depth * REWIND_EVERY / fps + 0.5);
    if (held + 1 < rw.seconds) snprintf(rw.value, sizeof rw.value, "%d s", held);
    else snprintf(rw.value, sizeof rw.value, "%s", rw.seconds == 60 ? "1 min" : "30 s");
    return rw.value;
}
/* Pressed while it cannot act (GitHub issue 48: a player gave it a button, and nothing happened): why, and where it is turned on, by the
 * names of the F2 tile and of the row. It turns nothing on: a copy takes memory. */
void rrhk_rewind_refused(void) {
    const RrhkMachine *m = rrhk.machine;
    char key[64], way[128], text[sizeof rrhk.status];
    if (rrhk_session_on) { if (m && m->rewind) rrhk_notice(rr_tr("Not during a multiplayer game"), 1800); return; }
    if (!rrhk_rewind_offered() || rrhk_rewind_on()) return;
    if (rw.work_memory) { rrhk_notice(rr_tr("This game writes its save all the time: no rewind"), 2600); return; }
    if (rw.no_copy) { snprintf(text, sizeof text, rr_tr("Rewind: %s"), rrhk_rewind_value()); rrhk_notice(text, 2600); return; }
    if (!rrhk_hotkey_name(RRHK_COMBO_OPTIONS, key, sizeof key)) snprintf(key, sizeof key, "%s", rrhk_fkeys_guest() ? "Ctrl+F2" : "F2");
    snprintf(way, sizeof way, "%s%s%s > %s", key, key[0] ? " > " : "", rr_tr("Options"), rr_tr("Rewind"));
    snprintf(text, sizeof text, rr_tr("Rewind is off: %s"), way);
    rrhk_notice(text, 2600);
}
/* The options row: Off, 30 s, 1 min, Off… kept for this machine; the ring is made or freed at once. */
void rrhk_rewind_cycle(void) {
    const RrhkMachine *m = rrhk.machine;
    if (!rrhk_rewind_offered()) return;
    if (rw.work_memory) { snprintf(rrhk.status, sizeof(rrhk.status), "%s", rr_tr("This game writes its save all the time: no rewind")); return; }
    if (rw.no_copy) { snprintf(rrhk.status, sizeof(rrhk.status), "%s", rr_tr("Not with this game")); return; }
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
    else if (rw.no_copy) { rr_ini_set(section, L"rewind", L"0", rrhk.ini_file); snprintf(rrhk.status, sizeof(rrhk.status), "%s", rr_tr("Not with this game")); }
}

/* The wall: the save image now against the one the copies were taken after. A change means the game wrote its save: the copies
 * before it go. Read at each copy and when a hold begins (a save made during fast forward, or in the frames since the last copy). */
static void rewind_wall(const RrhkMachine *m) {
    if (!rw.save) return;
    const size_t size = m->session_save(rw.save, rw.save_cap);
    const uint64_t hash = rewind_hash(rw.save, size);
    const bool wall = rw.save_known && hash != rw.save_hash;
    rw.burst = wall ? (rw.last_wall ? rw.burst + 1 : 1) : 0;
    rw.history = (rw.history << 1 | (wall && !rw.last_wall ? 1u : 0u)) & ((1ull << REWIND_WINDOW) - 1u);
    rw.last_wall = wall;
    if (wall) {
        rw.count = 0; rw.barrier = true;
        if (rw.walls++ < REWIND_TOLD) fprintf(stderr, "[host] rewind: the game wrote its save; no copy before it is kept\n");
    }
    rw.save_hash = hash; rw.save_known = true;
    /* M1 (the review of 6 December 2026): Super Mario RPG (SA-1) and Yoshi's Island (Super FX) change their battery RAM at 118 and
     * 158 of 200 copies; the ring never held, the row looked broken. A save that lasts (REWIND_LONG copies in a row) or saves that
     * keep beginning (REWIND_EVENTS in REWIND_WINDOW copies) mean the save memory is the game's work memory: rewind goes off for
     * this run, said once. A save written over a second (a serial EEPROM) is one burst and never comes near. */
    const int begun = __builtin_popcountll(rw.history);
    if (!rw.work_memory && (rw.burst >= REWIND_LONG || (++rw.copies >= REWIND_WINDOW && begun >= REWIND_EVENTS))) {
        rw.work_memory = true;
        fprintf(stderr, "[host] rewind: this game writes its save memory all the time (%d copies in a row changed it, %d saves began in the "
                "last %d copies): off for this run\n", rw.burst, begun, (int)REWIND_WINDOW);
        rrhk_notice(rr_tr("This game writes its save all the time: no rewind"), 3000);
        rw.count = 0;
    }
}
/* After a live frame (not silent, not idle, at the usual speed, not rewinding): every REWIND_EVERY frames, a copy. A full ring has
 * copies older than any wall: its end is the duration's, not the game's save. */
static void rewind_keep(RrhkRun *r) {
    const RrhkMachine *m = r->machine;
    if (!rw.ring || rw.active || r->frame % REWIND_EVERY) return;
    rewind_wall(m);
    if (rw.work_memory) { rewind_free(); return; }
    const int slot = rw.count ? (rw.newest + 1) % rw.depth : 0;
    const size_t n = m->snap_save(rw.ring + (size_t)slot * rw.slot_size, rw.slot_size);
    if (!n) return;
    rw.len[slot] = n; rw.frame[slot] = r->frame;
    rw.newest = slot;
    if (rw.count < rw.depth) ++rw.count;
    if (rw.count == rw.depth) rw.barrier = false;
}

/* Held: whether this iteration rewinds. 0: play as usual; 1: a copy was loaded, run this frame from it (silent, no side effects);
 * 2: no frame (the same picture again, or nothing left to go back to). */
static int rewind_step(RrhkRun *r) {
    const RrhkMachine *m = r->machine;
    if (!rw.ready) rewind_setup(r);
    const bool held = rw.ring && rrhk.rewind_hold && !rrhk.menu && !rrhk_refresh_asking() && !rrhk.paused && !rrhk_session_on;
    if (!held) {
        if (rw.active) {                                   /* let go: the game plays on from the loaded point */
            rw.active = false;
            if (m->side_effects) m->side_effects(true);
            rrhk_sound_hold(r->speed != 100);              /* the speed controls keep theirs (max speed stays silent) */
            rrhk_audio_pause_output(r);
            r->next = now_ticks();
        }
        return 0;
    }
    if (!rw.active) {
        rewind_wall(m);                                    /* a save since the last copy: nothing older is loaded */
        if (rw.work_memory) { rewind_free(); return 0; }
        rw.active = true; rw.pace = 0; rw.loaded = 0;
        if (m->side_effects) m->side_effects(false);
        rrhk_sound_hold(true);
        rrhk_audio_pause_output(r);
    }
    char plate[64];
    if (rw.pace++ % REWIND_STEP || !rw.count) {
        if (!rw.count && rw.barrier && !rw.told_short && rw.loaded * REWIND_EVERY < REWIND_SHORT / (m->frame_seconds > 0.0 ? m->frame_seconds : 1.0 / 60.0)) {
            rw.told_short = true;              /* stopped by a save within REWIND_SHORT seconds: why the rewind is short */
            rrhk_notice(rr_tr("This game saves often: rewind stops at each of its saves"), 3000);
        } else if (!rw.count) rrhk_notice(rr_tr(rw.barrier ? "The game saved here: no further back" : "Rewind: nothing further back"), 600);
        return 2;
    }
    const int slot = rw.newest;
    if (!m->snap_load(rw.ring + (size_t)slot * rw.slot_size, rw.len[slot])) { rw.count = 0; return 2; }
    r->frame = rw.frame[slot];
    rw.newest = (rw.newest + rw.depth - 1) % rw.depth;
    --rw.count; ++rw.loaded;
    const double fps = m->frame_seconds > 0.0 ? 1.0 / m->frame_seconds : 60.0;
    snprintf(plate, sizeof plate, rr_tr("Rewinding: %d s"), (int)((double)rw.count * REWIND_EVERY / fps + 0.5));
    rrhk_notice(plate, 400);
    return 1;
}
