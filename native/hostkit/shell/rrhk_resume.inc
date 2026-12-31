/* « Resume last session » (29 November 2026, docs/HOST_KIT.md D38): with the F2 row on for this game, closing the game writes a
 * quick state to a file of its own, <state path>.last, and the next start loads it after the first frames. The player's F8
 * slot is never touched. Included in rrhk_main.c (like rrhk_session.inc) so that no machine's build list changes.
 *
 * Offered only where the machine opts in (RrhkMachine.resume) and has a state path, never in a hidden-window test run, an
 * unattended run of the converter (RrhkMachine.unattended), a test process or a network match. Saving on close: every way the
 * loop stops (Esc then Yes, the pad's Quit, the F2 Quit tile, the window's close box, a computer's own quit key) first posts a
 * save of .last and lets the machine run on until it is done, two seconds at most; a hung machine never blocks closing. The
 * state is written to <last>.tmp, renamed over .last when complete. A .last that does not load (another version's, a
 * damaged file) or that the machine refuses to resume (RrhkMachine.resume_allowed: the X68000's disks changed since) is set
 * aside as .last.old and the game starts fresh, with one notice.
 *
 * A last session never rolls a save back (Fable's review B1): a state carries the cartridge RAM, an X68000's disks, a computer's
 * files, and a load writes them. So .last exists only while the session before ended with its own save: it is consumed when it
 * loads, and any start that does not load it removes it (the row off, a network match, a restart). A session that ends without
 * its save (a crash, a kill, the bound) therefore leaves nothing to resume, and the game starts from its saves as they are.
 * So does a run whose save file was left alone at its start, held by another program or not usable (rrhk_save_held): its session has none of the player's saves in it. One that resumed a
 * session has those of that session: it writes its own, with the mark below for the save it resumed, so that a save brought meanwhile is not replaced.
 * A run that does not offer the row (a hidden test run, a converter's or an agent's headless one) keeps the player's .last, but
 * may write the game's save: it leaves <last>.save, the hash of the save image as it found it (session_save, a match's image). The
 * next start that would resume compares it with the save it finds, and a save written since sets the last session aside. No such
 * run in between, no mark: nothing is compared.
 * A machine whose saves other programs of ours write too (the Amiga: the same game on its other core, the other games of its archive) gives them in one
 * number (RrhkMachine.resume_save): its session always goes with the mark of the saves it knew, so that any newer one sets it aside, whoever wrote it.
 * A session set aside for a newer save is kept with its date (rrhk_last_session.inc), and the player is told; one that does not load here is kept as the one .last.old.
 * A restart starts fresh and writes nothing (review B2): the kit's own reopen (rrhk_stop, the Master System's reset) and a
 * machine that starts itself again (rrhk_start_again, rrhk_restart.inc: the Amiga, the Atari ST, a Neo Geo changing mode). */

#include <wctype.h>
#include "rrhk_last_session.inc"

#define RESUME_CLOSING_MS 2000
#define RESUME_FIRST_FRAMES 2
#ifndef RRHK_SAVE_FAILED_MS      /* the self-test builds with a short one */
#define RRHK_SAVE_FAILED_MS 12000
#endif

static struct {
    bool offered;              /* this run may resume: the machine opts in, a state path, not a test, not a match */
    bool on;                   /* the player's choice for this game ([Resume] <key> in the preferences) */
    wchar_t key[24];
    wchar_t last[32768], aside[32768], tmp[32768], mark[32768];
    bool load_due;             /* a .last waits to be loaded once the machine has run its first frames */
    int closing;               /* 1: asked to stop, running on until .last is written (closing_until at most); 2: done */
    Uint64 closing_until;
    bool saved;                /* this run wrote .last when it closed */
    bool skip;                 /* this stop must not save (a Neo Geo restarting itself in its other mode) */
    bool save_told;            /* the player was told what became of the save file (RrhkMachine.save_notice) */
    bool save_failed_told;     /* ... and that a save could not be written: once a run, whatever is tried since */
    Uint64 failed_for, failed_at, failed_frame;      /* how long the save has not been written, in play; the last look: its time, its frame (failed_at 0: nothing failed) */
    bool save_moved;           /* a session was set aside for a newer save: to be told */
    bool stuck;                /* that session could not be moved (another program has it open): never loaded in this run, tried again at its close */
    bool save_held, whole;     /* rrhk_save_held: this run plays without the game's save; the states hold all of it */
    char held_mark[64];        /* the save as the session resumed by a run without the game's brought it (resume_save_text); empty: not known */
    bool retry;                /* the machine names its state file only once its game runs: asked again each frame */
    uint64_t quit_at;          /* the converter's resume check (RETRORECOMP_HOST_RESUME_QUIT): stop as a player does at this frame */
} resume;

/* What the converter's resume check compares between the run that saved and the run that resumed: the guest's frame and, where
 * the machine has one, its digest (the multiplayer one), at the moment the state is written and once it is loaded. */
static void resume_trace(const char *what) {
    const RrhkMachine *m = run.machine;
    fprintf(stderr, "[host] last session %s: guest frame %llu digest %016llx\n", what,
            (unsigned long long)(m->input_frame ? m->input_frame() : run.frame), (unsigned long long)(m->digest ? m->digest() : 0));
}

/* A restart asked in this process (rrhk_stop) or by the process that started this one (RETRORECOMP_RESUME_FRESH): the next
 * open starts fresh. Outside `resume`, which every open clears. */
static bool resume_restart_pending;
#define RESUME_FRESH_ENV "RETRORECOMP_RESUME_FRESH"

static bool resume_path(wchar_t *out, const wchar_t *suffix) {
    return rr_wide_copy(out, 32768, resume.last) == 0 && (!suffix || rr_wide_append(out, 32768, suffix) == 0);   /* 0: done */
}

/* The game's key: its state file, which names the game (its ROM's SHA-256 or its own folder), hashed (FNV-1a, 64 bits). */
static void resume_key(const wchar_t *state_path) {
    uint64_t hash = 14695981039346656037ull;
    for (const wchar_t *c = state_path; *c; ++c) {
        hash ^= (uint64_t)towlower(*c);
        hash *= 1099511628211ull;
    }
    swprintf(resume.key, sizeof resume.key / sizeof resume.key[0], L"g%016llx", (unsigned long long)hash);
}

static uint64_t rewind_hash(const uint8_t *data, size_t size);     /* rrhk_rewind.inc */
#define RESUME_MARK_TEXT (sizeof resume.held_mark)
#define RESUME_NO_SAVE "RRSAVE1 none"
/* The game's save as this start finds it, before its first frame (after the first ones where the state file has no name before):
 * the size and the hash of the image a match carries, « none » without one. false: no memory to read it. */
static bool resume_save_text(const RrhkMachine *m, char text[RESUME_MARK_TEXT]) {
    if (m->resume_save) {
        uint64_t saves;
        if (!m->resume_save(&saves)) return false;
        snprintf(text, RESUME_MARK_TEXT, "RRSAVE2 %016llx", (unsigned long long)saves);
        return true;
    }
    const size_t size = m->session_save(NULL, 0);
    uint8_t *image = size ? (uint8_t *)malloc(size) : NULL;
    if (size && !image) return false;
    const size_t got = image ? m->session_save(image, size) : 0;
    if (got && got <= size) snprintf(text, RESUME_MARK_TEXT, "RRSAVE1 %llu %016llx", (unsigned long long)got, (unsigned long long)rewind_hash(image, got));
    else snprintf(text, RESUME_MARK_TEXT, RESUME_NO_SAVE);
    free(image);
    return true;
}
static bool resume_reads_save(const RrhkMachine *m) { return m->resume_save || m->session_save; }
static bool resume_write_mark(const char *text) {
    FILE *f = rr_fopen(resume.mark, L"wb");
    bool ok = f && fwrite(text, 1, strlen(text), f) == strlen(text);
    if (f && fclose(f)) ok = false;
    return ok;
}
/* This run leaves a last session waiting (it does not offer the row, or it was closed before the load without the game's save): the mark of the save as
 * it was goes with it. The first such run's stays. A save that another program held is not known: the mark is empty and matches no save, since the program
 * at the file may be bringing a newer one, and a last session is worth less than a save. A session that always goes with its saves (resume_save) has its
 * mark, which says more than the empty one: the next start compares it, once the save can be read. */
static void resume_mark_save(const RrhkMachine *m) {
    char text[RESUME_MARK_TEXT];
    if (!rr_exists(resume.last) || (m->resume_save && rr_exists(resume.mark)) || (!resume.save_held && (!resume_reads_save(m) || rr_exists(resume.mark)))) return;
    if (resume.save_held || !resume_save_text(m, text)) text[0] = 0;         /* not known: the mark matches no save */
    fprintf(stderr, "[host] last session kept, not loaded in this run: the game's save %s\n", resume_write_mark(text) ? "marked" : "could not be marked");
}
enum { RESUME_SAME, RESUME_MOVED, RESUME_UNSURE, RESUME_UNREAD };
/* The save against the one the waiting session goes with: the same, another one; RESUME_UNSURE, nothing tells (the empty mark): set aside all the same, but
 * nothing says that the game was saved; RESUME_UNREAD, a save cannot be read now, and a later start will tell. */
static int resume_save_moved(const RrhkMachine *m) {
    char now[RESUME_MARK_TEXT], then[RESUME_MARK_TEXT] = {0};
    uint64_t saves;
    if (m->resume_save && !m->resume_save(&saves)) return RESUME_UNREAD;
    if (!rr_exists(resume.mark)) return RESUME_SAME;
    if (!resume_reads_save(m)) return RESUME_UNSURE;              /* left by a held run: nothing here can tell which save is there */
    FILE *f = rr_fopen(resume.mark, L"rb");
    if (!f) return RESUME_UNSURE;                        /* a mark that cannot be read matches no save */
    then[fread(then, 1, sizeof then - 1, f)] = 0;
    fclose(f);
    if (!then[0]) return RESUME_UNSURE;
    return !resume_save_text(m, now) || strcmp(now, then) != 0 ? RESUME_MOVED : RESUME_SAME;
}
/* The mark of a session that is gone goes. One that is still there (another program has it open) gets the empty mark: no later start may load it. */
static void resume_unmark(void) { if (rr_exists(resume.last)) resume_write_mark(""); else rr_remove(resume.mark); }
/* The last session goes, its mark with it. */
static void resume_drop(void) { rr_remove(resume.last); resume_unmark(); }
/* A .last that a newer save makes past: kept with its date, and said in the game (resume_start). */
static void resume_past(bool saved) {
    resume.stuck = !rr_last_session_aside(resume.last);
    if (resume.stuck) resume_unmark();
    fprintf(stderr, "[host] last session %s: the game's save is not the one it goes with any more\n", resume.stuck ? "in use elsewhere, not loaded" : "set aside");
    resume.save_moved = saved;
}
/* A .last that will not resume here: set aside (one .old kept), the game goes on from its start. */
static void resume_set_aside(const char *why) {
    rr_remove(resume.aside);
    if (!rr_replace(resume.last, resume.aside)) rr_remove(resume.last);
    rr_remove(resume.mark);
    fprintf(stderr, "[host] last session set aside: %s\n", why);
}

/* Whether this run resumes, once the machine names its state file (at open, or after its first frames for a machine whose
 * file is named by its running game: the Game Boy). The name is asked in every run, one that never resumes and a match included:
 * F8, F9 and the save menu need it too, and a restart's mark below waits for it. */
static void resume_setup(RrhkRun *r) {
    const RrhkMachine *m = r->machine;
    resume.retry = !r->state_path[0] && m->state_path && m->state_file;
    if (resume.retry) return;
    const char *testing = getenv("RETRO_RECOMP_TESTING"), *refused = getenv("RETRORECOMP_NO_RESUME");
    const bool may = m->resume && m->state_file && !r->test_frames && !rrhk_session_on && !(testing && *testing) &&
                     !(refused && *refused) && !(m->unattended && m->unattended());
    const char *fresh_env = getenv(RESUME_FRESH_ENV);
    const bool fresh = resume_restart_pending || (fresh_env && *fresh_env);
    resume_restart_pending = false;
    if (fresh_env && *fresh_env) rrhk_environment(RESUME_FRESH_ENV, "");        /* this run only: a game it starts in turn resumes as usual */
    resume.offered = may && r->state_path[0];
    if (!m->state_file || !r->state_path[0]) return;
    if (rr_wide_copy(resume.last, 32768, r->state_path) != 0 || rr_wide_append(resume.last, 32768, L".last") != 0 ||
        !resume_path(resume.aside, L".old") || !resume_path(resume.tmp, L".tmp") || !resume_path(resume.mark, L".save")) { resume.offered = false; return; }
    /* A network match commits the host's saves when it ends: a last session from before it would roll them back. */
    if (rrhk_session_on) {
        if (rr_exists(resume.last)) { resume_drop(); fprintf(stderr, "[host] last session removed: a network match\n"); }
        return;
    }
    if (!resume.offered) { resume_mark_save(m); return; }
    resume_key(r->state_path);
    resume.on = rr_ini_int(L"Resume", resume.key, 0, rrhk.read_file) == 1;
    /* Only the session just before, ended with its own save, may be resumed: any other start removes it. */
    if (rr_exists(resume.last) && (!resume.on || fresh)) {
        resume_drop();
        fprintf(stderr, "[host] last session removed: %s\n", fresh ? "a restart starts fresh" : "the row is off");
    }
    const int save = rr_exists(resume.last) ? resume_save_moved(m) : RESUME_SAME;
    if (save == RESUME_MOVED || save == RESUME_UNSURE) resume_past(save == RESUME_MOVED);
    if (save == RESUME_UNREAD) fprintf(stderr, "[host] last session kept, not loaded in this run: the game's save cannot be read now\n");
    resume.load_due = resume.on && !fresh && save == RESUME_SAME && rr_exists(resume.last);
    const char *quit_at = getenv("RETRORECOMP_HOST_RESUME_QUIT");
    resume.quit_at = quit_at ? strtoull(quit_at, NULL, 10) : 0;
    fprintf(stderr, "[host] last session: [Resume] %ls %s in %ls%s\n", resume.key, resume.on ? "on" : "off", rrhk.ini_file,
            resume.load_due ? ", a last session waits" : "");
}

static void resume_open(RrhkRun *r) {
    memset(&resume, 0, sizeof resume);
    resume_setup(r);
}

bool rrhk_resume_offered(void) { return resume.offered; }
bool rrhk_resume_on(void) { return resume.offered && resume.on; }
bool rrhk_resume_saved(void) { return resume.saved; }
const wchar_t *rrhk_resume_last(void) { return resume.offered ? resume.last : NULL; }
void rrhk_resume_skip(void) { resume.skip = true; }
/* The empty mark at once: a machine that gives no image of its save (« none » each time) could not tell a newer one at the next start. A session that this
 * run loads takes the mark with it. */
void rrhk_save_held(bool whole) {
    if (!resume.save_held && resume.mark[0] && rr_exists(resume.last) && !(run.machine->resume_save && rr_exists(resume.mark))) resume_write_mark("");
    resume.save_held = true;
    resume.whole = whole;
}
/* The save file of a machine that keeps one (RrhkMachine.save_notice), before anything can stop this run. The words wait for a last session's load, whose
 * own notice would take their place. */
static void resume_save_notice(const RrhkMachine *m) {
    /* A file that could not be used may be half of a newer one, still being copied: a run that left it there keeps no session that would go over it. */
    const unsigned what = m->save_notice && !rrhk_session_waiting() && !rrhk_session_guest() ? m->save_notice() : 0;
    /* A program that reads the file for a moment refuses one write, and most machines try again within ten seconds (cart_save.c): told once a failure has lasted
     * longer than that, in play (a paused machine tries nothing), and one that is over is forgotten. A machine that does not try again is told as late. */
    if (what != RRHK_SAVE_FAILED) resume.failed_at = 0;
    else {                                    /* the last session keeps what the file could not take: it is written as ever */
        const Uint64 now = SDL_GetTicks64();
        if (!resume.failed_at) resume.failed_for = 0;
        else if (run.frame != resume.failed_frame) resume.failed_for += now - resume.failed_at;
        resume.failed_at = now ? now : 1; resume.failed_frame = run.frame;
        if (resume.failed_for < RRHK_SAVE_FAILED_MS || resume.save_failed_told || resume.load_due || resume.retry) return;
        resume.save_failed_told = true;
        fprintf(stderr, "[host] the game's save could not be written: its file is as it was\n");
        rrhk_notice(rr_tr("Save not updated"), 12000);
        return;
    }
    if (what >= RRHK_SAVE_OFF) rrhk_save_held(true);
    if (!what || what == RRHK_SAVE_LEFT || resume.save_told || resume.load_due || resume.retry) return;
    resume.save_told = true;
    if (what == RRHK_SAVE_IN_USE) rrhk_notice(rr_tr("Save file in use elsewhere: nothing is saved"), 12000);
    else rrhk_notice(rr_tr(what == RRHK_SAVE_ASIDE ? "Save unreadable: set aside" : "Save unreadable: saving is off"), 6000);
}
void rrhk_resume_fresh_child(void) { resume.skip = true; rrhk_environment(RESUME_FRESH_ENV, "1"); }
/* The kit's own reopen (rrhk_stop: the Master System's reset): no save at this stop, a fresh start at the next open. */
static void resume_restart_in_process(void) { resume.skip = true; resume_restart_pending = true; }

/* ---- The F8 file a 1.12.1 game of the Master System or the Game Gear left aside (it renamed the file around a last-session request; a kill there
 * left it as `hold`, or an empty `hold` when there was none). Given back, or no file as it was; nothing writes a hold any more. */
static bool hold_empty(const wchar_t *hold) {
    FILE *f = rr_fopen(hold, L"rb");
    if (!f) return false;
    const int c = fgetc(f);
    fclose(f);
    return c == EOF;
}
bool rrhk_hold_recover(const wchar_t *quick, const wchar_t *hold) {
    if (!rr_exists(hold)) return true;
    if (hold_empty(hold)) { rr_remove(quick); rr_remove(hold); }     /* no F8 file before: none after (never a phantom) */
    else rr_replace(hold, quick);
    return !rr_exists(hold);
}
void rrhk_toggle_resume(void) {
    if (!resume.offered) return;
    resume.on = !resume.on;
    if (!rrhk_write_ready() || !rr_ini_set(L"Resume", resume.key, resume.on ? L"1" : L"0", rrhk.ini_file)) {
        resume.on = !resume.on;
        snprintf(rrhk.status, sizeof(rrhk.status), "%s", rrhk_tr("Config unavailable", "Config inaccessible"));
    }
}

static void resume_loaded(RrhkRun *r) {
    resume_trace("resumed");
    if (resume.save_held && resume.whole && r->machine->session_save &&
        (!resume_save_text(r->machine, resume.held_mark) || !strcmp(resume.held_mark, RESUME_NO_SAVE))) resume.held_mark[0] = 0;
    resume_drop();                     /* consumed: only this session's own close writes the next one */
    rrhk_notice(rr_tr("Last session resumed"), 2500);
    state_loaded(r);                   /* D53: no copy from before the resumed session */
}

/* The load at start: once, after the first frames, out of the menus, at the machine's safe boundary. */
static void resume_start(RrhkRun *r) {
    const RrhkMachine *m = r->machine;
    if (resume.retry && !resume.closing && state_path_known(r)) resume_setup(r);
    if (resume.save_moved && !rrhk.menu && r->frame >= RESUME_FIRST_FRAMES) {
        resume.save_moved = false;
        if (!resume.save_held) rrhk_notice(rr_tr("Saved since the last session: new start"), 4000);     /* the notice of a held save is worth more */
    }
    if (!resume.load_due || rrhk.menu || r->pending_state || r->frame < RESUME_FIRST_FRAMES ||
        !m->state_ready())
        return;
    resume.load_due = false;
    if (m->resume_allowed && !m->resume_allowed(resume.last)) {
        resume_set_aside("the machine refused it");
        rrhk_notice(rr_tr("Disks changed since the last session: new start"), 4000);
        return;
    }
    if (rrhk_state_file(m, resume.last, true)) resume_loaded(r);
    else {
        resume_set_aside("it does not load here");
        rrhk_notice(rr_tr("Last session is from another version: new start"), 4000);
    }
}

/* The session of this run would bring the game back without a save that is there: held or not usable at the start, and no session resumed brought it. */
static bool resume_lacks_save(void) {
    if (!resume.save_held || (resume.whole && resume.held_mark[0])) return false;
    fprintf(stderr, "[host] last session not saved: this run plays without the game's save file, which was held or could not be used at the start\n");
    return true;
}

/* The loop was asked to stop: true when it must run on to write .last first (the stop then comes from resume_closing). */
static bool resume_hold_stop(RrhkRun *r) {
    if (resume.closing == 1) { r->running = true; return true; }      /* asked again (the close box twice): still saving */
    if (resume.load_due && resume.save_held) resume_mark_save(r->machine);
    if (!resume.on || resume.skip || resume.closing || resume.load_due || !r->win) return false;
    if (!r->frame || resume_lacks_save()) return false;               /* no frame: nothing to resume, and a machine says that its save is held in one */
    resume.closing = 1;
    resume.closing_until = SDL_GetTicks64() + RESUME_CLOSING_MS;
    r->pending_state = 0;
    rrhk.menu = rrhk.parent_menu = 0; rrhk.capturing = 0; rrhk.paused = 0;
    rrhk_sound_hold(true);
    rrhk_notice(rr_tr("Saving the session..."), 2000);
    r->running = true;
    return true;
}

static void resume_stop(RrhkRun *r) { resume.closing = 2; r->running = false; }

static void resume_closing(RrhkRun *r) {
    const RrhkMachine *m = r->machine;
    if (resume.closing != 1) return;
    if (SDL_GetTicks64() >= resume.closing_until) {
        fprintf(stderr, "[host] last session not saved: the machine was not ready within %d ms\n", RESUME_CLOSING_MS);
        resume_stop(r);
        return;
    }
    if (!m->state_ready()) return;     /* no boundary yet: one more frame */
    if (resume_lacks_save()) { resume_stop(r); return; }              /* said in the frames since the stop was asked */
    rr_remove(resume.tmp);
    resume_trace("saving");
    const bool held = resume.save_held, marked = held || m->resume_save;      /* the mark first: never a last session that needs one without it */
    char text[RESUME_MARK_TEXT] = {0};
    if (held) memcpy(text, resume.held_mark, sizeof text);
    else if (m->resume_save && !resume_save_text(m, text)) text[0] = 0;                       /* before the state: a disk the game wrote on goes to its file here */
    if (resume.stuck) resume.stuck = !rr_last_session_aside(resume.last);     /* the one that waits keeps its place, if it can be moved now */
    if (rrhk_state_file(m, resume.tmp, false) && (!marked || resume_write_mark(text)) && rr_replace(resume.tmp, resume.last)) {
        resume.saved = true;
        if (!marked) rr_remove(resume.mark);
    } else { rr_remove(resume.tmp); resume_unmark(); fprintf(stderr, "[host] last session not saved: the machine could not write it\n"); }
    resume_stop(r);
}

/* The converter's resume check: the stop a player makes (Esc then Yes), at a frame. */
static void resume_test_quit(RrhkRun *r) {
    if (resume.quit_at && !resume.closing && r->frame >= resume.quit_at) r->running = false;
}
