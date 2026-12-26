/* The save menu, included by rrhk_main.c after rrhk_rewind.inc: the first tile of F2. A row of slots at the bottom of the menu,
 * each with the picture the game showed when it was saved; the quick save (F8) first, which this menu loads and never writes,
 * then numbered slots. Left and Right choose a slot, Enter (A) loads it (an empty numbered slot is saved instead), S (X) saves
 * in it, Delete (Y) deletes it. Above the row, on the left, Undo and Redo take back the last saves and loads, one at a time, and give them again.
 *
 * Files, beside the quick state (RrhkRun.state_path, called <state> here), written and read through the machine's own
 * state_file, so a slot is what F8 writes and F9 reads:
 *   <state>.shot                   the quick save's picture (F8 writes it beside its state)
 *   <state>.slot<N>, .slot<N>.shot a numbered slot and its picture
 *   <state>.undo<K>, .undo<K>.shot what an undo or a redo puts back (the slot's former files, or the game before a load)
 * A picture file: "RRSS", then little-endian 32-bit words: version (2), width, height, the shape the player saw (width over
 * height, times 10000), and the save's time (seconds since 1970, 64 bits). Then the machine's own pixels, width x height
 * 0xFFRRGGBB little-endian words, row after row, packed as a zlib stream (rrhk_pack.inc): the picture as the machine made it, pixel
 * for pixel, never the window, a filter or a scale. Version 1 held the same words unpacked; it is still read.
 * The states themselves are packed by rrhk_state_file (rrhk_pack.inc), the machine's own file inside.
 *
 * Every step of the history undoes itself: a save's step swaps the slot's files with the former ones; a load's step saves the
 * game as it is now and loads the game kept before it. Undo applies the last step and moves it to the redo list, Redo the other
 * way. The history is this run's: its files go when the game ends, and any an earlier run left are removed at the first step.
 * Offered out of a session, on a machine that keeps quick states (not no_states). Original RetroRecomp
 * code: MIT. */
#include <time.h>

#define SAVES_SLOTS 10                 /* numbered 1 to 10; tile 0 is the quick save */
#define SAVES_STEPS 16                 /* how many steps Undo goes back */
#define SAVES_SHOWN 5                  /* tiles shown at once in the row */
#define SAVES_PATH 4200                /* a slot's path: the state's own, and a few characters (the buffers are static: a
                                        * driven machine's guest may call the loop on a small stack) */
#define SAVES_PICTURE_MAX 16384        /* a picture file wider or taller than this is not one of ours */
enum { SAVES_STEP_SAVE = 1, SAVES_STEP_LOAD, SAVES_STEP_DELETE };   /* a save's and a delete's steps are files only */
enum { SAVES_ASK_NONE, SAVES_ASK_SAVE, SAVES_ASK_LOAD, SAVES_ASK_UNDO, SAVES_ASK_REDO };
typedef struct { int kind, slot, id; } SavesStep;
typedef struct {
    bool read, state;                  /* read from the disk since the menu opened; a state is there */
    SDL_Texture *texture;              /* its picture, NULL: none */
    int w, h;
    double shape;                      /* width over height as the player saw it */
    int64_t time;                      /* when it was saved, 0: unknown */
} SavesSlot;
static struct {
    SavesStep undo[SAVES_STEPS], redo[SAVES_STEPS];
    int undos, redos;
    bool cleaned;                      /* the history files of an earlier run are gone */
    int selected, first;               /* the selected tile, the first one shown */
    bool on_buttons;                   /* Undo and Redo have the focus */
    int button;                        /* 0 Undo, 1 Redo */
    int ask, ask_slot;                 /* a request the loop serves at the machine's safe boundary (saves_serve) */
    SDL_Renderer *renderer;            /* the renderer the textures belong to */
    SavesSlot slot[SAVES_SLOTS + 1];
} saves = {.selected = 1};

/* <state>, <state>.slot<N>, <state>.undo<K>, each with an optional ending (".shot", ".swap"...). false: no room. */
static bool saves_name(wchar_t *out, const wchar_t *middle, int number, const wchar_t *ending) {
    wchar_t part[32];
    if (rr_wide_copy(out, SAVES_PATH, run.state_path)) return false;
    if (middle) { swprintf(part, 32, L".%ls%d", middle, number); if (rr_wide_append(out, SAVES_PATH, part)) return false; }
    return !ending || !rr_wide_append(out, SAVES_PATH, ending);
}
static bool saves_slot_name(wchar_t *out, int slot, const wchar_t *ending) { return saves_name(out, slot ? L"slot" : NULL, slot, ending); }
static bool saves_step_name(wchar_t *out, int id, const wchar_t *ending) { return saves_name(out, L"undo", id, ending); }

bool rrhk_saves_offered(void) {
    const RrhkMachine *m = run.machine;
    return m && m->state_file && m->state_ready && !m->no_states && !rrhk_session_on && run.state_path[0] &&
           wcslen(run.state_path) < SAVES_PATH - 40;
}

/* `to` takes what `from` holds, or goes when `from` holds nothing. */
static void saves_move(const wchar_t *from, const wchar_t *to) {
    if (rr_exists(from)) pack_rename(from, to);
    else rr_remove(to);
}
/* The self-test's hook between the stages of a slot's save (it ends the process there, as a crash would); NULL in a game. */
void (*rrhk_saves_test_stage)(int stage);
#define SAVES_STAGE(n) do { if (rrhk_saves_test_stage) rrhk_saves_test_stage(n); } while (0)

/* `out` = `path` + `ending`; false: no room. */
static bool saves_beside(wchar_t *out, const wchar_t *path, const wchar_t *ending) {
    return !rr_wide_copy(out, SAVES_PATH, path) && !rr_wide_append(out, SAVES_PATH, ending);
}
/* `to` holds a copy of `from`, or nothing when `from` is empty: written beside it, flushed, then renamed over it (never half a
 * file, and on the disk before its name: A3). */
static bool saves_copy(const wchar_t *from, const wchar_t *to) {
    if (!rr_exists(from)) { rr_remove(to); return !rr_exists(to); }
    size_t length = 0;
    uint8_t *data = pack_read_file(from, PACK_STATE_MOST, &length);
    const void *parts[1] = {data};
    const size_t sizes[1] = {length};
    const bool ok = data && pack_write_file(to, parts, sizes, 1);
    free(data);
    return ok;
}
/* `a` (a slot's file) takes `b`'s content and `b` (a step's) takes `a`'s, either may be empty, with `a` whole at every moment (the
 * save menu's review, S1): a copy of `a` is made beside `b` first, then `b` is renamed over `a`, then the copy over `b`. */
static bool saves_swap_one(const wchar_t *a, const wchar_t *b) {
    static wchar_t spare[SAVES_PATH];
    if (!saves_beside(spare, b, L".swap")) return false;
    /* A copy beside a missing `b`: an earlier swap stopped after `b` went over `a` (a rename refused even after its retries).
     * `a` already holds `b`'s side: that swap is finished, never erased (the second review's A1). With `b` there, it is a copy
     * cut short: `b` is whole. */
    if (rr_exists(spare)) {
        if (!rr_exists(b)) return pack_rename(spare, b);
        rr_remove(spare);
    }
    const bool a_full = rr_exists(a) != 0;
    if (a_full && !saves_copy(a, spare)) { rr_remove(spare); return false; }
    if (rr_exists(b) ? !pack_rename(b, a) : (rr_remove(a), rr_exists(a) != 0)) { rr_remove(spare); return false; }
    if (a_full) return pack_rename(spare, b);
    rr_remove(b);
    return true;
}
/* A slot's state and picture change places with a step's. */
static bool saves_swap(const wchar_t *a_state, const wchar_t *a_shot, const wchar_t *b_state, const wchar_t *b_shot) {
    if (!saves_swap_one(a_state, b_state)) return false;
    saves_swap_one(a_shot, b_shot);         /* a picture that could not follow is read again: at worst « No picture » */
    return true;
}

/* ---- the pictures ---- */
/* The file's words are little-endian: on a little-endian PC (every one the games run on) the pixels are read and written as they lie. */
static void saves_put32(uint8_t *at, uint32_t value) { value = SDL_SwapLE32(value); memcpy(at, &value, 4); }
static uint32_t saves_get32(const uint8_t *at) { uint32_t value; memcpy(&value, at, 4); return SDL_SwapLE32(value); }

/* The picture the machine shows now, as it made it, packed and written atomically beside a state (behind the game when `behind`
 * and large, after F8). false: no picture, the file goes. */
static bool saves_picture_write_ex(const wchar_t *path, const wchar_t *state, bool behind) {
    const RrhkMachine *m = run.machine;
    const uint32_t *pixels = m->pixels ? m->pixels() : NULL;
    const int w = pixels ? m->visible_width() : 0, h = pixels ? m->visible_height() : 0;
    const int pitch = m->pixel_pitch ? m->pixel_pitch() : m->max_width;
    if (!pixels || w <= 0 || h <= 0 || w > SAVES_PICTURE_MAX || h > SAVES_PICTURE_MAX || pitch < w) { rr_remove(path); return false; }
    const size_t size = (size_t)w * h * 4;
    uint32_t *flat = (uint32_t *)malloc(size);
    if (!flat) { rr_remove(path); return false; }
    for (int y = 0; y < h; ++y) {
        const uint32_t *in = pixels + (size_t)y * pitch;
        uint32_t *out = flat + (size_t)y * w;
        for (int x = 0; x < w; ++x) out[x] = SDL_SwapLE32(in[x] | 0xFF000000u);    /* the alpha byte, never read, packs as one value */
    }
    uint8_t head[36];
    const double shape = rrhk_picture_shape() > 0.0 ? rrhk_picture_shape() : (double)w / h;
    const uint64_t now = (uint64_t)time(NULL);
    memcpy(head, "RRSS", 4);
    saves_put32(head + 4, 3); saves_put32(head + 8, (uint32_t)w); saves_put32(head + 12, (uint32_t)h);
    saves_put32(head + 16, (uint32_t)(shape * 10000.0 + 0.5));
    saves_put32(head + 20, (uint32_t)now); saves_put32(head + 24, (uint32_t)(now >> 32));
    /* its state's tag (A2): read now from the state written before it; behind the game, by the worker once that state is written
     * (a state queued: the picture goes behind it, whatever its size) */
    pack_tag(state, head + 28);
    if (behind && (size >= PACK_BEHIND_BYTES || pack_behind.count) &&
        pack_behind_add_tagged(head, sizeof head, (uint8_t *)flat, size, path, pack_behind.count ? 28 : 0)) return true;
    uint8_t *packed = (uint8_t *)malloc(size + size / 8 + 64);
    const size_t length = packed ? pack_zlib((const uint8_t *)flat, size, packed) : 0;
    const void *parts[2] = {head, packed};
    const size_t sizes[2] = {sizeof head, length};
    const bool ok = length && pack_write_file(path, parts, sizes, 2);
    free(flat); free(packed);
    if (!ok) rr_remove(path);
    return ok;
}
static bool saves_picture_write(const wchar_t *path, const wchar_t *state) { return saves_picture_write_ex(path, state, false); }

/* A slot as the disk has it now: whether a state is there, and its picture as a texture of the menu's renderer. */
static void saves_read(SDL_Renderer *ren, int index) {
    pack_wait();                                    /* F8's quick save and picture, whole first */
    SavesSlot *s = &saves.slot[index];
    static wchar_t path[SAVES_PATH];
    s->read = true; s->state = false; s->w = s->h = 0; s->shape = 0.0; s->time = 0;
    if (s->texture) { SDL_DestroyTexture(s->texture); s->texture = NULL; }
    if (!saves_slot_name(path, index, NULL)) return;
    s->state = rr_exists(path) != 0;
    if (!s->state || !saves_slot_name(path, index, L".shot")) return;
    size_t length = 0;
    uint8_t *file = pack_read_file(path, 64u << 20, &length);
    uint32_t version = file && length >= 28 && !memcmp(file, "RRSS", 4) ? saves_get32(file + 4) : 0;
    /* version 3 carries its state's tag after the 28 bytes: another save's picture (a crash between the two renames) is none */
    const size_t at = version == 3 ? 36 : 28;
    if (version == 3) {
        uint8_t tag[8];
        if (length < 36 || !saves_slot_name(path, index, NULL)) version = 0;
        else { pack_tag(path, tag); if (memcmp(tag, file + 28, 8)) version = 0; }
        if (!saves_slot_name(path, index, L".shot")) version = 0;
    }
    const uint32_t w = version ? saves_get32(file + 8) : 0, h = version ? saves_get32(file + 12) : 0;
    const size_t size = (size_t)w * h * 4;
    /* a size its file could hold: as it is (version 1) or packed (version 2, PACK_RATIO_MOST), checked before the allocation */
    const bool possible = version == 1 ? length - at == size : version >= 2 && size <= (uint64_t)(length - at) * PACK_RATIO_MOST;
    if (version >= 2 && w && h && w <= SAVES_PICTURE_MAX && h <= SAVES_PICTURE_MAX && !possible) ++rrhk_pack_refused;
    uint32_t *pixels = w && h && w <= SAVES_PICTURE_MAX && h <= SAVES_PICTURE_MAX && possible ? (uint32_t *)malloc(size) : NULL;
    /* version 1 (the first days of the menu): the pixels as they are; 2: packed (rrhk_pack.inc) */
    const bool whole = pixels && (version == 1 ? length - at == size && memcpy(pixels, file + at, size) :
                                  version >= 2 && unpack_zlib(file + at, length - at, (uint8_t *)pixels, size));
    if (whole) {
        if (SDL_BYTEORDER != SDL_LIL_ENDIAN) for (size_t i = 0; i < (size_t)w * h; ++i) pixels[i] = SDL_SwapLE32(pixels[i]);
        s->texture = SDL_CreateTexture(ren, SDL_PIXELFORMAT_ARGB8888, SDL_TEXTUREACCESS_STATIC, (int)w, (int)h);
        if (s->texture && SDL_UpdateTexture(s->texture, NULL, pixels, (int)w * 4) == 0) {
            SDL_SetTextureBlendMode(s->texture, SDL_BLENDMODE_NONE);
            SDL_SetTextureScaleMode(s->texture, SDL_ScaleModeNearest);      /* each of the machine's pixels stays a square block */
            s->w = (int)w; s->h = (int)h;
            s->shape = saves_get32(file + 16) / 10000.0;
            s->time = (int64_t)((uint64_t)saves_get32(file + 20) | (uint64_t)saves_get32(file + 24) << 32);
        } else if (s->texture) { SDL_DestroyTexture(s->texture); s->texture = NULL; }
    }
    free(pixels); free(file);
}
/* The self-test: whether the page shows a picture for that slot now (read at its last drawing). */
bool rrhk_saves_slot_shown(int slot) { return slot >= 0 && slot <= SAVES_SLOTS && saves.slot[slot].read && saves.slot[slot].texture; }
/* A slot changed on the disk: read again at the next drawing. */
static void saves_forget(int index) { if (index >= 0 && index <= SAVES_SLOTS) saves.slot[index].read = false; }
/* Every slot read again; `destroy`: their textures go too (false: they went with their renderer). */
static void saves_drop_textures(bool destroy) {
    for (int i = 0; i <= SAVES_SLOTS; ++i) {
        if (destroy && saves.slot[i].texture) SDL_DestroyTexture(saves.slot[i].texture);
        saves.slot[i].texture = NULL; saves.slot[i].read = false;
    }
}


/* The pictures read before are kept: every change this run makes to a slot marks it to be read again (saves_forget). */
void rrhk_saves_open(void) {
    saves.on_buttons = false; saves.button = 0;          /* the slots have the focus; Up reaches Undo */
    if (saves.selected < 0 || saves.selected > SAVES_SLOTS) saves.selected = 1;
    rrhk.menu = RRHK_MENU_SAVES; rrhk.parent_menu = RRHK_MENU_HUB; rrhk.capturing = 0;
    rrhk.status[0] = 0;                 /* the page's hint line says only what happens on it */
}

/* ---- the history ---- */
static void saves_step_remove(int id) {
    static wchar_t path[SAVES_PATH];
    if (saves_step_name(path, id, NULL)) rr_remove(path);
    if (saves_step_name(path, id, L".shot")) rr_remove(path);
}
/* The first step of this run: the files an earlier run left are removed (the history is kept in memory only). */
/* Whether `path` holds the same bytes as the state of a slot or the quick save. */
static bool saves_redundant(const wchar_t *path) {
    static wchar_t slot[SAVES_PATH];
    size_t length = 0, other = 0;
    uint8_t *data = pack_read_file(path, PACK_STATE_MOST, &length);
    bool same = false;
    for (int i = 0; data && !same && i <= SAVES_SLOTS; ++i) {
        if (!saves_slot_name(slot, i, NULL)) continue;
        uint8_t *bytes = pack_read_file(slot, PACK_STATE_MOST, &other);
        same = bytes && other == length && !memcmp(bytes, data, length);
        free(bytes);
    }
    free(data);
    return same;
}
/* A state (and its picture) left by a run that ended without its own cleaning (a crash, a kill, the power): removed when a slot
 * holds the same bytes, else kept aside as `<state>.kept<N>`, never removed by the kit (the save menu's review, S1). */
/* The kept leftovers are `<state>.kept0` (the oldest) up to `kept7` (the newest): past eight the oldest goes (the second review of
 * the save menu, A4); the numbers stay without gaps, so the newest is always the highest. */
enum { SAVES_KEPT_MOST = 8, SAVES_KEPT_SCAN = 1000 };
static int saves_kept_told = -1;                   /* the kept<N> this run's first step made, said once on the page */
static bool saves_kept_names(int n, wchar_t *state, wchar_t *shot) {
    return saves_name(state, L"kept", n, NULL) && saves_name(shot, L"kept", n, L".shot");
}
static void saves_leftover(const wchar_t *state, const wchar_t *shot) {
    static wchar_t kept[SAVES_PATH], kept_shot[SAVES_PATH], older[SAVES_PATH], older_shot[SAVES_PATH];
    static int have[SAVES_KEPT_SCAN];
    if (!rr_exists(state)) { rr_remove(shot); return; }
    if (saves_redundant(state)) { rr_remove(state); rr_remove(shot); return; }
    int count = 0, first = 0, next = 0;
    for (int n = 0; n < SAVES_KEPT_SCAN; ++n) if (saves_kept_names(n, kept, kept_shot) && rr_exists(kept)) have[count++] = n;
    for (; count - first >= SAVES_KEPT_MOST; ++first)               /* room for one more: the oldest go */
        if (saves_kept_names(have[first], kept, kept_shot)) { rr_remove(kept); rr_remove(kept_shot); }
    for (int i = first; i < count; ++i, ++next) {                     /* kept0, kept1... in their order */
        if (have[i] == next || !saves_kept_names(have[i], older, older_shot) || !saves_kept_names(next, kept, kept_shot)) continue;
        if (!pack_rename(older, kept)) { next = have[count - 1] + 1; break; }    /* refused: no later one may land on a kept one (N5) */
        if (rr_exists(older_shot)) pack_rename(older_shot, kept_shot); else rr_remove(kept_shot);
    }
    if (!saves_kept_names(next, kept, kept_shot) || !pack_rename(state, kept)) {
        fprintf(stderr, "[host] saves: a state left by a run that ended early could not be kept aside\n");
        return;
    }
    if (!rr_exists(shot) || !pack_rename(shot, kept_shot)) rr_remove(kept_shot);
    fprintf(stderr, "[host] saves: a state left by a run that ended early is kept as %ls\n", kept);
    saves_kept_told = next;
}
/* The first step of this run: what an earlier run left of its history (it ends with the game, or here after a crash). A step's
 * state, a swap's copy of a slot and a slot's new state not yet renamed in are kept unless a slot holds the same bytes; the
 * spare copies and the machine's unpacked files are only copies, and go. */
static void saves_clean(void) {
    static wchar_t a[SAVES_PATH], b[SAVES_PATH], c[SAVES_PATH], d[SAVES_PATH];
    pack_wait();
    static const wchar_t *const spares[] = {L".copy", L".tmp", L".raw", L".new.tmp", L".new.raw", L".new.copy"};
    if (saves.cleaned) return;
    saves.cleaned = true;
    saves_kept_told = -1;
    for (int id = 0; id < 2 * SAVES_STEPS + 1; ++id) {
        if (!saves_step_name(a, id, NULL) || !saves_step_name(b, id, L".shot")) continue;
        if (saves_beside(c, a, L".swap") && saves_beside(d, b, L".swap")) saves_leftover(c, d);
        saves_leftover(a, b);
        for (size_t k = 0; k < sizeof spares / sizeof *spares; ++k) {
            if (saves_beside(c, a, spares[k])) rr_remove(c);
            if (saves_beside(c, b, spares[k])) rr_remove(c);
        }
    }
    for (int slot = 0; slot <= SAVES_SLOTS; ++slot) {
        if (!saves_slot_name(a, slot, NULL) || !saves_slot_name(b, slot, L".shot")) continue;
        if (slot && saves_beside(c, a, L".new") && saves_beside(d, b, L".new")) {
            if (!rr_exists(c) && rr_exists(d)) pack_rename(d, b);     /* the state was renamed in before the end: its picture too (A2) */
            else saves_leftover(c, d);
        }
        for (size_t k = 0; k < sizeof spares / sizeof *spares; ++k) {
            if (saves_beside(c, a, spares[k])) rr_remove(c);
            if (saves_beside(c, b, spares[k])) rr_remove(c);
        }
    }
    for (int slot = 0; slot <= SAVES_SLOTS; ++slot) saves_forget(slot);    /* what the sorting moved is read again */
}
/* After the action that sorted the leftovers: what it says, then that a save was kept aside, once, on the page's line (A4). */
static void saves_kept_say(void) {
    if (saves_kept_told < 0) return;
    char kept[160], both[sizeof rrhk.status];
    snprintf(kept, sizeof kept, rr_tr("Kept a save from an interrupted session: kept%d"), saves_kept_told);
    if (rrhk.status[0] && SDL_GetTicks64() < rrhk.status_until) snprintf(both, sizeof both, "%s - %s", kept, rrhk.status);   /* kept<N> first (N2) */
    else snprintf(both, sizeof both, "%s", kept);
    rrhk_notice(both, 6000);
    saves_kept_told = -1;
}
/* The window closes: the textures go before their renderer. When the game ends (not a machine reopened in the same process, whose
 * history goes on), Undo's files go with the history: they are this run's alone. */
static void saves_close(void) {
    saves_drop_textures(saves.renderer != NULL); saves.renderer = NULL; saves.ask = SAVES_ASK_NONE;
    if (resume_restart_pending || !saves.cleaned) return;          /* reopened, or no step made in this run: nothing of ours there */
    for (int id = 0; id < 2 * SAVES_STEPS + 1; ++id) saves_step_remove(id);
    saves.undos = saves.redos = 0;
    saves.cleaned = false;
}
/* A number no step in either list has. */
static int saves_new_id(void) {
    for (int id = 0;; ++id) {
        bool used = false;
        for (int i = 0; i < saves.undos; ++i) used = used || saves.undo[i].id == id;
        for (int i = 0; i < saves.redos; ++i) used = used || saves.redo[i].id == id;
        if (!used) return id;
    }
}
/* A new step: what Redo had goes, and past SAVES_STEPS the oldest. */
static void saves_push(int kind, int slot, int id) {
    for (int i = 0; i < saves.redos; ++i) saves_step_remove(saves.redo[i].id);
    saves.redos = 0;
    if (saves.undos == SAVES_STEPS) {
        saves_step_remove(saves.undo[0].id);
        memmove(saves.undo, saves.undo + 1, sizeof saves.undo[0] * (SAVES_STEPS - 1));
        --saves.undos;
    }
    saves.undo[saves.undos++] = (SavesStep){kind, slot, id};
}

/* A load is done: back to the game, as after F9. */
static void saves_loaded(RrhkRun *r) {
    state_loaded(r);
    rrhk.menu = rrhk.parent_menu = 0; rrhk.capturing = 0;
}

void rrhk_saves_slot_label(char *out, size_t size, int slot) {
    if (slot) snprintf(out, size, rr_tr("Slot %d"), slot);
    else {
        /* D55: « Ctrl+F8 » on a computer, whose F keys are its own (the key inside the label, every language's) */
        const char *text = rr_tr("Quick save (F8)"), *key = rrhk_fkeys_guest() ? strstr(text, "F8") : NULL;
        char named[96];
        if (rrhk_hotkey_moved(RRHK_COMBO_SAVE)) snprintf(out, size, "%s", rrhk_key_text(text, "F8", RRHK_COMBO_SAVE, named, sizeof named));   /* the player's key */
        else if (key) snprintf(out, size, "%.*sCtrl+%s", (int)(key - text), text, key);
        else snprintf(out, size, "%s", text);
    }
}

/* A slot's save, with the slot whole at every moment (the save menu's review, S1): the new state and picture are written beside it
 * (`.new`), the slot's former files copied for Undo, then the new ones renamed over the slot's. A crash or a kill at any point leaves
 * the slot's former state or its new one, never neither; what it leaves beside is sorted at the next run's first step. A machine
 * that wrote nothing at the path given (it kept the state its own way) has not saved the slot. */
static void saves_save(RrhkRun *r, int slot) {
    const RrhkMachine *m = r->machine;
    static wchar_t state[SAVES_PATH], shot[SAVES_PATH], kept[SAVES_PATH], kept_shot[SAVES_PATH], fresh[SAVES_PATH], fresh_shot[SAVES_PATH];
    saves_clean();
    const int id = saves_new_id();
    if (slot < 1 || !saves_slot_name(state, slot, NULL) || !saves_slot_name(shot, slot, L".shot") ||
        !saves_step_name(kept, id, NULL) || !saves_step_name(kept_shot, id, L".shot") ||
        !saves_beside(fresh, state, L".new") || !saves_beside(fresh_shot, shot, L".new"))
        return;
    rr_remove(fresh); rr_remove(fresh_shot);
    const bool saved = rrhk_state_file(m, fresh, false) && rr_exists(fresh);
    SAVES_STAGE(1);
    const bool pictured = saved && saves_picture_write(fresh_shot, fresh);      /* tagged with the new state (A2) */
    SAVES_STAGE(2);
    bool ok = saved && saves_copy(state, kept);
    SAVES_STAGE(3);
    ok = ok && saves_copy(shot, kept_shot);
    SAVES_STAGE(4);
    ok = ok && pack_rename(fresh, state);
    SAVES_STAGE(5);
    if (!ok) {
        rr_remove(fresh_shot); rr_remove(fresh); saves_step_remove(id);      /* the picture first: a .shot.new alone means « renamed in » */
        rrhk_notice(m->save_failed_en ? rrhk_tr(m->save_failed_en, m->save_failed_fr) : rr_tr("Cannot save game state"), 1800);
        return;
    }
    if (!pictured || !pack_rename(fresh_shot, shot)) { rr_remove(fresh_shot); rr_remove(shot); }    /* no picture rather than another's */
    SAVES_STAGE(6);
    saves_push(SAVES_STEP_SAVE, slot, id);
    saves_forget(slot);
    char line[80];
    snprintf(line, sizeof line, rr_tr("Saved in slot %d"), slot);
    rrhk_notice(line, 1800);
}

/* Delete: the slot's files go to a step, so Undo puts them back (files only: at once, out of the loop). */
static void saves_delete(int slot) {
    static wchar_t state[SAVES_PATH], shot[SAVES_PATH], kept[SAVES_PATH], kept_shot[SAVES_PATH];
    if (!slot) { rrhk_notice(rr_tr("The quick save cannot be deleted here"), 1800); return; }
    if (!saves_slot_name(state, slot, NULL) || !saves_slot_name(shot, slot, L".shot")) return;
    if (!rr_exists(state)) { rrhk_notice(rr_tr("Empty slot: nothing to delete"), 1800); return; }
    saves_clean();
    const int id = saves_new_id();
    if (!saves_step_name(kept, id, NULL) || !saves_step_name(kept_shot, id, L".shot")) return;
    saves_move(state, kept);
    if (rr_exists(state)) { saves_step_remove(id); rrhk_notice(rr_tr("Cannot save game state"), 1800); return; }   /* held by another program */
    saves_move(shot, kept_shot);
    saves_push(SAVES_STEP_DELETE, slot, id);
    saves_forget(slot);
    char line[80];
    snprintf(line, sizeof line, rr_tr("Slot %d deleted"), slot);
    rrhk_notice(line, 1800);
}

static void saves_load(RrhkRun *r, int slot) {
    const RrhkMachine *m = r->machine;
    static wchar_t state[SAVES_PATH], kept[SAVES_PATH], kept_shot[SAVES_PATH];
    saves_clean();
    const int id = saves_new_id();
    if (!saves_slot_name(state, slot, NULL) || !saves_step_name(kept, id, NULL) || !saves_step_name(kept_shot, id, L".shot")) return;
    if (!rr_exists(state)) { rrhk_notice(rr_tr("Empty slot: nothing to load"), 1800); return; }
    const bool undoable = rrhk_state_file(m, kept, false);              /* the game as it is now, for Undo (no picture: none is shown) */
    if (!rrhk_state_file(m, state, true)) {
        saves_step_remove(id);
        rrhk_notice(rr_tr("No compatible quick state to load"), 1800);
        return;
    }
    if (undoable) saves_push(SAVES_STEP_LOAD, slot, id);
    else saves_step_remove(id);
    char line[80];
    if (slot) snprintf(line, sizeof line, rr_tr("Loaded from slot %d"), slot);
    else snprintf(line, sizeof line, "%s", rr_tr("Quick save loaded"));
    rrhk_notice(line, 1800);
    saves_loaded(r);
}

/* Undo or Redo a step; a load's needs the machine's safe boundary (saves_serve), a save's is only files. */
static bool saves_apply(RrhkRun *r, const SavesStep *step) {
    const RrhkMachine *m = r->machine;
    static wchar_t state[SAVES_PATH], shot[SAVES_PATH], kept[SAVES_PATH], kept_shot[SAVES_PATH];
    if (!saves_step_name(kept, step->id, NULL) || !saves_step_name(kept_shot, step->id, L".shot")) return false;
    if (step->kind != SAVES_STEP_LOAD) {       /* a save or a delete: the slot's files and the kept ones change places */
        if (!saves_slot_name(state, step->slot, NULL) || !saves_slot_name(shot, step->slot, L".shot")) return false;
        const bool swapped = saves_swap(state, shot, kept, kept_shot);
        saves_forget(step->slot);
        return swapped;
    }
    if (!saves_step_name(state, step->id, L".swap") || !saves_step_name(shot, step->id, L".shot.swap")) return false;
    if (!rrhk_state_file(m, state, false)) { rr_remove(state); return false; }      /* the game now: the step's other side */
    if (!rrhk_state_file(m, kept, true)) { rr_remove(state); rr_remove(shot); return false; }
    saves_move(state, kept); saves_move(shot, kept_shot);
    saves_loaded(r);
    return true;
}
/* The step Undo (`back`) or Redo would apply now; NULL: none. */
static const SavesStep *saves_top(bool back) {
    const int count = back ? saves.undos : saves.redos;
    return count ? &(back ? saves.undo : saves.redo)[count - 1] : NULL;
}
/* Undo (`back`) or Redo: the step moves to the other list when it was applied. */
static void saves_history(RrhkRun *r, bool back) {
    const SavesStep *top = saves_top(back);
    if (!top) { rrhk_notice(rr_tr(back ? "Nothing to undo" : "Nothing to redo"), 1800); return; }
    const SavesStep step = *top;
    if (!saves_apply(r, &step)) { rrhk_notice(rr_tr("No compatible quick state to load"), 1800); return; }
    SavesStep *to = back ? saves.redo : saves.undo;
    int *to_count = back ? &saves.redos : &saves.undos;
    --*(back ? &saves.undos : &saves.redos);
    to[(*to_count)++] = step;          /* never full: both lists together hold at most SAVES_STEPS steps */
    rrhk_notice(rr_tr(step.kind == SAVES_STEP_SAVE ? (back ? "Save undone" : "Save redone") :
                      step.kind == SAVES_STEP_DELETE ? (back ? "Delete undone" : "Delete redone") : (back ? "Load undone" : "Load redone")), 1800);
}

/* The loop, where F8 and F9 are served: a request of the menu, once the machine is at a safe boundary. */
static void saves_serve(RrhkRun *r) {
    /* D53: never while a rewind runs (its frames have the side effects off): the request waits for the next frame, where the open
     * menu has stopped the rewind and the game is as the player left it */
    if (!saves.ask || resume.closing || rw.active || !r->machine->state_ready()) return;
    const int ask = saves.ask, slot = saves.ask_slot;
    saves.ask = SAVES_ASK_NONE;
    if (!rrhk_saves_offered()) return;
    if (ask == SAVES_ASK_SAVE) saves_save(r, slot);
    else if (ask == SAVES_ASK_LOAD) saves_load(r, slot);
    else saves_history(r, ask == SAVES_ASK_UNDO);
    saves_kept_say();
}
/* F8 wrote the quick save: its picture beside it, for this menu. */
static void saves_quick_saved(void) {
    static wchar_t shot[SAVES_PATH];
    static wchar_t state[SAVES_PATH];
    if (rrhk_saves_offered() && saves_slot_name(shot, 0, L".shot") && saves_slot_name(state, 0, NULL))
        saves_picture_write_ex(shot, state, true);
    saves_forget(0);
}

/* A request for the loop. A machine whose guest owns the loop serves it only out of the menus: the menu closes first. */
static void saves_ask(int ask, int slot) {
    saves.ask = ask; saves.ask_slot = slot;
    if (run.driven) { rrhk.menu = rrhk.parent_menu = 0; rrhk.capturing = 0; }
}

void rrhk_saves_to_slots(void) { saves.on_buttons = false; }      /* a swipe moves the slots, wherever the focus was */
void rrhk_saves_key(SDL_Scancode key) {
    if (saves.ask) return;             /* the last request is not served yet */
    const bool enter = key == SDL_SCANCODE_RETURN || key == SDL_SCANCODE_KP_ENTER;
    if (saves.on_buttons) {
        if (key == SDL_SCANCODE_LEFT || key == SDL_SCANCODE_RIGHT) saves.button ^= 1;
        else if (key == SDL_SCANCODE_DOWN) saves.on_buttons = false;
        else if (enter) {
            const bool back = saves.button == 0;
            const SavesStep *step = saves_top(back);
            if (!step || step->kind != SAVES_STEP_LOAD) saves_history(&run, back);     /* files only: at once */
            else saves_ask(back ? SAVES_ASK_UNDO : SAVES_ASK_REDO, 0);
        }
        return;
    }
    const int tiles = SAVES_SLOTS + 1, slot = saves.selected;
    if (key == SDL_SCANCODE_LEFT) saves.selected = (saves.selected + tiles - 1) % tiles;
    else if (key == SDL_SCANCODE_RIGHT) saves.selected = (saves.selected + 1) % tiles;
    else if (key == SDL_SCANCODE_UP) saves.on_buttons = true;
    else if (key == SDL_SCANCODE_HOME) saves.selected = 0;
    else if (key == SDL_SCANCODE_END) saves.selected = SAVES_SLOTS;
    else if (enter) {
        if (saves.slot[slot].read && !saves.slot[slot].state) {
            if (slot) saves_ask(SAVES_ASK_SAVE, slot);                  /* an empty slot: Enter saves in it */
            else rrhk_notice(rr_tr("Empty slot: nothing to load"), 1800);
        } else saves_ask(SAVES_ASK_LOAD, slot);
    } else if (key == SDL_SCANCODE_DELETE) {
        saves_delete(slot);
        saves_kept_say();
    } else if (key == SDL_SCANCODE_S) {
        if (slot) saves_ask(SAVES_ASK_SAVE, slot);
        else rrhk_notice(rr_tr("The quick save cannot be overwritten here"), 1800);
    }
}

/* ---- drawing ---- */
enum { SAVES_TILE_W = 40, SAVES_TILE_H = 30, SAVES_TILE_GAP = 4, SAVES_ROW_Y = 130,
       SAVES_BUTTON_Y = 110, SAVES_BUTTON_W = 46, SAVES_BUTTON_H = 14,
       SAVES_VIEW_X = 92, SAVES_VIEW_Y = 24, SAVES_VIEW_W = 150, SAVES_VIEW_H = 80 };

/* The shape (width over height) a slot is shown at: its picture's; without one, the game's picture as shown now. */
static double saves_shape(const SavesSlot *s) {
    if (s->texture) return s->shape > 0.05 && s->shape < 20.0 ? s->shape : (double)s->w / s->h;
    const double now = rrhk_picture_shape();
    return now > 0.05 && now < 20.0 ? now : 4.0 / 3.0;
}
/* The largest rectangle of that shape inside an area of the menu grid, centred, in pixels: the frame fits the picture, no bars. */
static SDL_Rect saves_fit(int ox, int oy, int unit, int x, int y, int w, int h, double shape) {
    const SDL_Rect area = {ox + x * unit, oy + y * unit, w * unit, h * unit};
    int dw = area.w, dh = (int)(area.w / shape + 0.5);
    if (dh > area.h) { dh = area.h; dw = (int)(area.h * shape + 0.5); }
    return (SDL_Rect){area.x + (area.w - dw) / 2, area.y + (area.h - dh) / 2, dw, dh};
}
/* A rectangle grown by `by` pixels on every side, filled. */
static void saves_fill(SDL_Renderer *ren, SDL_Rect r, int by, Uint8 red, Uint8 green, Uint8 blue) {
    const SDL_Rect grown = {r.x - by, r.y - by, r.w + 2 * by, r.h + 2 * by};
    SDL_SetRenderDrawColor(ren, red, green, blue, 255);
    SDL_RenderFillRect(ren, &grown);
}
/* A slot's picture filling `at`; each of the machine's pixels a block. */
static void saves_picture(SDL_Renderer *ren, const SavesSlot *s, SDL_Rect at) {
    if (s->texture) SDL_RenderCopy(ren, s->texture, NULL, &at);
}

/* A colour of the menu as one value: the RR_MENU_* colours are three numbers each, never an operand of a conditional. */
typedef struct { Uint8 r, g, b; } SavesColour;

static void saves_button(SDL_Renderer *ren, int ox, int oy, int unit, int x, const char *label, bool focus, bool usable) {
    static const SavesColour accent = {RR_MENU_ACCENT}, gold = {RR_MENU_GOLD}, dim = {96, 80, 44};
    const int y = SAVES_BUTTON_Y, width = rr_menu_text_width(rr_tr(label));
    if (focus) {
        rr_menu_box(ren, ox, oy, unit, x, y, SAVES_BUTTON_W, SAVES_BUTTON_H, RR_MENU_GOLD, 255);
        rr_menu_box(ren, ox, oy, unit, x + 1, y + 1, SAVES_BUTTON_W - 2, SAVES_BUTTON_H - 2, RR_MENU_SELECT, 255);
    } else {
        rr_menu_box(ren, ox, oy, unit, x, y, SAVES_BUTTON_W, SAVES_BUTTON_H, RR_MENU_SHADE, 255);
        rr_menu_box(ren, ox, oy, unit, x + 1, y + 1, SAVES_BUTTON_W - 2, SAVES_BUTTON_H - 2, 26, 24, 20, 255);
    }
    const int room = SAVES_BUTTON_W - 6, shown = width < room ? width : room;
    const SavesColour c = !usable ? dim : focus ? accent : gold;
    rr_menu_text_fit(ren, ox, oy, unit, x + (SAVES_BUTTON_W - shown) / 2, y + 2, room, label, c.r, c.g, c.b);
}

/* What the focused button would do: « Undo: save, slot 3 ». */
static void saves_step_line(char *out, size_t size, bool back) {
    const SavesStep *step = saves_top(back);
    if (!step) { snprintf(out, size, "%s", rr_tr(back ? "Nothing to undo" : "Nothing to redo")); return; }
    char slot[40];
    rrhk_saves_slot_label(slot, sizeof slot, step->slot);
    snprintf(out, size, rr_tr(step->kind == SAVES_STEP_SAVE ? (back ? "Undo: save, %s" : "Redo: save, %s") :
                              step->kind == SAVES_STEP_DELETE ? (back ? "Undo: delete, %s" : "Redo: delete, %s") :
                                                                (back ? "Undo: load, %s" : "Redo: load, %s")), slot);
}

void rrhk_saves_draw(SDL_Renderer *ren) {
    if (ren != saves.renderer) {       /* another renderer (the window was made again): its textures are new ones */
        saves_drop_textures(false);
        saves.renderer = ren;
    }
    int ox, oy, unit;
    rr_menu_panel_layout(ren, RRHK_PANEL_PERCENT, &ox, &oy, &unit);     /* D57 G1: 66 % of the window, centred, as every page */
    rr_menu_begin_panel(ren, ox, oy, unit);
    rr_menu_header_compact(ren, ox, oy, unit, rr_tr("Retro-Recomp - Saves"), -1);
    const int tiles = SAVES_SLOTS + 1;
    if (saves.selected < 0 || saves.selected >= tiles) saves.selected = 1;
    if (saves.selected < saves.first) saves.first = saves.selected;
    if (saves.selected >= saves.first + SAVES_SHOWN) saves.first = saves.selected - SAVES_SHOWN + 1;
    for (int i = saves.first; i < saves.first + SAVES_SHOWN && i < tiles; ++i) if (!saves.slot[i].read) saves_read(ren, i);
    const SavesSlot *chosen = &saves.slot[saves.selected];
    char line[100], label[40];

    /* The selected slot, large, with its name and when it was saved. */
    const SDL_Rect view = saves_fit(ox, oy, unit, SAVES_VIEW_X, SAVES_VIEW_Y, SAVES_VIEW_W, SAVES_VIEW_H, saves_shape(chosen));
    saves_fill(ren, view, unit, RR_MENU_SHADE);
    saves_fill(ren, view, 0, 0, 0, 0);
    saves_picture(ren, chosen, view);
    rrhk_saves_slot_label(label, sizeof label, saves.selected);
    rr_menu_text_plain(ren, ox, oy, unit, 14, SAVES_VIEW_Y + 2, SAVES_VIEW_X - 18, label, RR_MENU_ACCENT);
    if (!chosen->state) rr_menu_text_fit(ren, ox, oy, unit, 14, SAVES_VIEW_Y + 14, SAVES_VIEW_X - 18, "Empty", RR_MENU_HINT);
    else if (!chosen->texture) rr_menu_text_fit(ren, ox, oy, unit, 14, SAVES_VIEW_Y + 14, SAVES_VIEW_X - 18, "No picture", RR_MENU_HINT);
    if (chosen->state && chosen->time) {
        const time_t at = (time_t)chosen->time;
        const struct tm *when = localtime(&at);
        if (when) {
            strftime(line, sizeof line, "%Y-%m-%d", when);
            rr_menu_text_plain(ren, ox, oy, unit, 14, SAVES_VIEW_Y + 14, SAVES_VIEW_X - 18, line, RR_MENU_GOLD);
            strftime(line, sizeof line, "%H:%M:%S", when);
            rr_menu_text_plain(ren, ox, oy, unit, 14, SAVES_VIEW_Y + 24, SAVES_VIEW_X - 18, line, RR_MENU_GOLD);
        }
    }

    /* Undo and Redo, above the row on the left; what the focused one would do beside them. */
    saves_button(ren, ox, oy, unit, 14, "Undo", saves.on_buttons && saves.button == 0, saves.undos > 0);
    saves_button(ren, ox, oy, unit, 14 + SAVES_BUTTON_W + 4, "Redo", saves.on_buttons && saves.button == 1, saves.redos > 0);
    for (int i = 0; i < 2; ++i) {
        rr_menu_hot(ox, oy, unit, 14 + i * (SAVES_BUTTON_W + 4), SAVES_BUTTON_Y - 2, SAVES_BUTTON_W + 4, SAVES_BUTTON_H + 4, &saves.button, i, SDL_SCANCODE_RETURN);
        rr_menu_hot_flag(&saves.on_buttons, true);
    }
    if (saves.on_buttons) {
        saves_step_line(line, sizeof line, saves.button == 0);
        const int hint_x = 14 + 2 * SAVES_BUTTON_W + 12;
        rr_menu_text_plain(ren, ox, oy, unit, hint_x, SAVES_BUTTON_Y + 2, 242 - hint_x, line, RR_MENU_HINT);
    }

    /* The row of slots: the quick save, then the numbered ones; < and > when more lie beyond the edges. */
    const int left = (256 - SAVES_SHOWN * SAVES_TILE_W - (SAVES_SHOWN - 1) * SAVES_TILE_GAP) / 2;
    if (saves.first > 0) rr_menu_text_plain(ren, ox, oy, unit, left - 7, SAVES_ROW_Y + 10, 5, "<", RR_MENU_HINT);
    if (saves.first + SAVES_SHOWN < tiles)
        rr_menu_text_plain(ren, ox, oy, unit, left + SAVES_SHOWN * (SAVES_TILE_W + SAVES_TILE_GAP) - 2, SAVES_ROW_Y + 10, 5, ">", RR_MENU_HINT);
    for (int i = saves.first; i < saves.first + SAVES_SHOWN && i < tiles; ++i) {
        const int x = left + (i - saves.first) * (SAVES_TILE_W + SAVES_TILE_GAP), y = SAVES_ROW_Y;
        const bool selected = i == saves.selected, lit = selected && !saves.on_buttons;
        /* a press chooses the slot; the line below loads, saves or deletes it, and so does a second press what Enter does */
        rr_menu_hot(ox, oy, unit, x, y, SAVES_TILE_W + SAVES_TILE_GAP, SAVES_TILE_H, &saves.selected, i, lit ? SDL_SCANCODE_RETURN : 0);
        rr_menu_hot_flag(&saves.on_buttons, false);
        /* the frame follows the picture's own shape, inside the tile's place */
        const SDL_Rect at = saves_fit(ox, oy, unit, x + 1, y + 1, SAVES_TILE_W - 2, SAVES_TILE_H - 2, saves_shape(&saves.slot[i]));
        if (lit) { saves_fill(ren, at, 2 * unit, RR_MENU_GOLD); saves_fill(ren, at, unit, RR_MENU_ACCENT); }
        else if (selected) saves_fill(ren, at, unit, RR_MENU_HINT);    /* Undo has the focus */
        else saves_fill(ren, at, unit, RR_MENU_SHADE);
        saves_fill(ren, at, 0, 26, 24, 20);
        saves_picture(ren, &saves.slot[i], at);
        /* its number (Q for the quick save) on a plate in the picture's corner, on the menu grid */
        if (i) snprintf(label, sizeof label, "%d", i); else snprintf(label, sizeof label, "Q");
        const int plate = (int)strlen(label) * 5 + 3;
        const int px = (at.x - ox + unit - 1) / unit, py = (at.y + at.h - oy) / unit - 10;
        rr_menu_box(ren, ox, oy, unit, px, py, plate, 10, 0, 0, 0, 200);
        static const SavesColour accent = {RR_MENU_ACCENT}, gold = {RR_MENU_GOLD};
        const SavesColour c = lit ? accent : gold;
        rr_menu_text_plain(ren, ox, oy, unit, px + 2, py, plate, label, c.r, c.g, c.b);
    }
    /* D57: the notices are not drawn over a menu, so the page says its own (« Saved in slot 3 », « Nothing to undo ») on its hint
     * line while they last, then its keys again. A notice of the game from before the page opened never shows here. */
    if (rrhk.status[0] && SDL_GetTicks64() < rrhk.status_until)
        rr_menu_text_fit(ren, ox, oy, unit, 14, RR_MENU_LAST_LINE, 228, rrhk.status, RR_MENU_GOLD);
    else rr_menu_hints(ren, ox, oy, unit, 14, RR_MENU_LAST_LINE, 228,
                       rr_tr(saves.on_buttons ? "Enter: do it" : saves.selected ? "Enter: load | S: save | Del: delete" : "Enter: load | Esc: back"),
                       RR_MENU_HINT);
    rr_menu_end(ren);
}
