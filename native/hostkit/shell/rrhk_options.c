/* Options, F2 pages, quit/restart combinations and the audio filter: the only
 * file of the kit that includes game_options.h. That header keeps its settings
 * in file-level statics, so a second includer would get a second, separate
 * copy of them. Everything the rest of the shell needs from it is here. */
#ifndef SDL_MAIN_HANDLED
#define SDL_MAIN_HANDLED
#endif
#include "game_options.h"
#include "runtime_feedback.h"
#include "hostkit/hostkit_internal.h"

/* The menu numbers and the combination rows belong to game_options.h; the
 * other files of the kit use these names. A mismatch is a negative array size. */
typedef char rrhk_menu_numbers_follow_game_options[
    (RRHK_MENU_CONTROLS == RR_CONTROLS_MENU && RRHK_MENU_PAGE == RR_GUN_MENU &&
     RRHK_MENU_OPTIONS == RR_OPTIONS_MENU && RRHK_COMBO_ROWS + 6 == RR_COMBO_ROWS && RRHK_COMBO_SWAP == RR_COMBO_SWAP && RRHK_COMBO_FRAME == RR_COMBO_FRAME && RRHK_COMBO_REWIND == RR_COMBO_REWIND && RRHK_COMBO_ALL == RR_COMBO_ROWS &&
     RRHK_COMBO_LOOK == RR_COMBO_LOOK && RRHK_COMBO_MODE == RR_COMBO_MODE && RRHK_COMBO_BACK == RR_COMBO_BACK &&
     RRHK_COMBO_L2 == RR_PAD_L2 && RRHK_COMBO_R2 == RR_PAD_R2 && RRHK_COMBO_SHOT == RR_COMBO_SHOT && RRHK_COMBO_FAST == RR_COMBO_FAST && RRHK_COMBO_MAX == RR_COMBO_MAX && RRHK_COMBO_OPTIONS == RR_COMBO_OPTIONS && RRHK_COMBO_FIRE == RR_COMBO_FIRE && RRHK_COMBO_SAVE == RR_COMBO_SAVE && RRHK_COMBO_LOAD == RR_COMBO_LOAD) ? 1 : -1];

/* The options list (D57, Arthur's G2-G4 and G10, 6 December 2026: one list in three titled parts, the graphics rows inside it): the
 * kit keeps every row here, each with its part, and draws them itself, the parts' titles and a row's note as lines of their own
 * that scroll with the rows. Past RRHK_OPTION_ROWS a row is not shown, and stderr says so once. */
#define RRHK_OPTION_ROWS 48
/* icons: -1 by key. run: the row changes the run (multiplayer: the host sets it for everyone, the row is faded and its key
 * refused during a match). part: RRHK_PART_*. note: a line under the row (English, translated when drawn), or NULL: only where
 * the row alone would mislead (Arthur, 7 December 2026: no note under a row that says what it does). idle: the row sets a look the
 * filter does not show (Arthur, 30 December 2026): greyed, Up and Down pass over it, nothing acts on it. */
struct RrhkOptionRows { char text[RRHK_OPTION_ROWS][80]; int keys[RRHK_OPTION_ROWS], icons[RRHK_OPTION_ROWS], count;
                        bool run[RRHK_OPTION_ROWS], idle[RRHK_OPTION_ROWS]; unsigned char part[RRHK_OPTION_ROWS]; const char *note[RRHK_OPTION_ROWS];
                        int part_now; };

static void add_row(RrhkOptionRows *rows, int key, const char *text) {
    static bool told;
    if (rows->count >= RRHK_OPTION_ROWS) {
        if (!told) fprintf(stderr, "[host] the options list has more than %d rows: \"%s\" is not shown\n", RRHK_OPTION_ROWS, text);
        told = true;
        return;
    }
    char under_ctrl[80];
    snprintf(rows->text[rows->count], sizeof rows->text[0], "%s", rrhk_ctrl_keys(text, under_ctrl, sizeof under_ctrl));      /* R26: a computer's F6 is Ctrl+F6 */
    rows->icons[rows->count] = -1;
    rows->run[rows->count] = rows->idle[rows->count] = false;
    rows->part[rows->count] = (unsigned char)rows->part_now;
    rows->note[rows->count] = NULL;
    rows->keys[rows->count++] = key;
}
void rrhk_option_row(RrhkOptionRows *rows, int key, const char *format, const char *value) {
    char text[80];
    snprintf(text, sizeof text, rr_tr(format), value);       /* as rr_option_row formats it */
    add_row(rows, key, text);
}
/* 16 December 2026: a row that wears a hotkey's key (« F3 Filter: … »): the key the player set instead, or none when cleared. */
static void hotkey_option_row(RrhkOptionRows *rows, int row, int key, int icon, const char *format, const char *value) {
    char body[160], text[80];
    const char *words = rr_tr(format);
    const size_t first = strcspn(words, " ");                  /* the row's own key, the format's first word in every language */
    char token[16];
    snprintf(token, sizeof token, "%.*s", (int)(first < sizeof token ? first : sizeof token - 1), words);
    /* the value first, then the key: a player's key name is never a format (review M6) */
    snprintf(body, sizeof body, words, value);
    char named[160];
    snprintf(text, sizeof text, "%s", rrhk_key_text(body, token, row, named, sizeof named));
    const int before = rows->count;
    add_row(rows, key, text);
    if (icon >= 0 && rows->count > before) rows->icons[before] = icon < RR_ICON_COUNT ? icon : -1;
}
/* 1.7.5: the same row with its own icon (RR_ICON_ROW_*), for a machine's row the kit cannot choose one for by its key. */
void rrhk_option_row_icon(RrhkOptionRows *rows, int key, int icon, const char *format, const char *value) {
    const int before = rows->count;
    rrhk_option_row(rows, key, format, value);
    if (rows->count > before) rows->icons[before] = icon >= 0 && icon < RR_ICON_COUNT ? icon : -1;
}

/* A row that changes the run (a machine's sprite option, its region, its DIP-like switches): the same row, marked. In a
 * multiplayer session the host sets it for everyone (RrhkMachine.session_option): it is faded and its key refused. */
void rrhk_option_row_run(RrhkOptionRows *rows, int key, int icon, const char *format, const char *value) {
    const int before = rows->count;
    rrhk_option_row_icon(rows, key, icon, format, value);
    if (rows->count > before) rows->run[before] = true;
}

static void host_actions_start(void);      /* D44, below */
/* D68's Frame keys on this machine, its row's default (16 December 2026: they can be moved): Ctrl+F4; Ctrl+Shift+F4 on a computer with
 * F1 to F10 of its own (Ctrl+F4 is its F4 there); Ctrl+Alt+C where the machine's keyboard uses Ctrl itself (`kit_keys_alt`). */
static bool keys_fixed_here(void);
static void frame_default(void) {
    const RrhkMachine *m = rrhk.machine;
    int keys[3] = {SDL_SCANCODE_LCTRL, SDL_SCANCODE_F4, 0};
    if (m && m->kit_keys_alt) { keys[1] = SDL_SCANCODE_LALT; keys[2] = SDL_SCANCODE_C; }
    else if (m && rrhk_fkeys_guest()) { keys[1] = SDL_SCANCODE_LSHIFT; keys[2] = SDL_SCANCODE_F4; }     /* as it acts now (review M9) */
    if (memcmp(keys, rr_options.key_default[RR_COMBO_FRAME], sizeof keys)) rr_options_key_default(RR_COMBO_FRAME, keys);
    /* the machine's own swap: Ctrl+Alt+J where it is offered, no key, no button and no name where it is not (another game of the same file may have it) */
    const RrhkSwap *swap = m ? m->swap : NULL;
    const int chord[3] = {swap ? SDL_SCANCODE_LCTRL : 0, swap ? SDL_SCANCODE_LALT : 0, swap ? SDL_SCANCODE_J : 0};
    rr_options.swap_label = swap ? swap->label : NULL;
    rr_options.swap_hint = swap ? swap->hint : NULL;
    if (memcmp(chord, rr_options.key_default[RR_COMBO_SWAP], sizeof chord)) rr_options_key_default(RR_COMBO_SWAP, chord);
    if (!swap) { memset(rr_options.combo[RR_COMBO_SWAP].key, 0, sizeof chord); rr_options.combo[RR_COMBO_SWAP].pad = 0; }
    /* a computer's or an arcade board's keys: the defaults, whatever a save holds (Arthur, 16 December 2026). A disc console whose whole keyboard was the game's for a
     * while (Ctrl+Alt+K) is a console again after it: the player's keys come back */
    const bool fixed = keys_fixed_here();
    if (rr_options.keys_fixed && !fixed) rr_options_read_keys();
    rr_options.keys_fixed = fixed;
    for (int c = 0; c < RR_COMBO_ROWS && rr_options.keys_fixed; ++c)
        if (rr_combo_fixed(c, false)) memcpy(rr_options.combo[c].key, rr_options.key_default[c], sizeof rr_options.combo[c].key);
}
void rrhk_options_init(const wchar_t *console) {
    /* D36: the game's profile when the shell resolved one (rrhk.ini_file is then that file), else the base file */
    rr_options_init_in(console, rrhk.ini_file, rrhk_base_file(), rrhk_write_ready, rrhk_base_write_ready);
    rr_sound_load(rrhk.audio_volume, rrhk.audio_muted, rrhk.audio_device);
    host_actions_start();
    frame_default();
    snprintf(rr_options.frame_key, sizeof rr_options.frame_key, "%s", rrhk_frame_key_name());     /* D68 */
}
/* D36, 3 December 2026: the F2 settings switch reads every option again from the file now in use (rrhk.ini_file), as a start on it
 * would; what game_options.h holds that is not a setting (the menu row, a capture under way, the keys and pads held, focus, the
 * machine's F keys, the host's actions, the renderer) is kept, so the page stays where it was. */
void rrhk_options_reload(const wchar_t *console) {
    static __typeof__(rr_options) kept;
    kept = rr_options;
    rr_options_init_in(console, rrhk.ini_file, rrhk_base_file(), rrhk_write_ready, rrhk_base_write_ready);
    SDL_AtomicSet(&rr_options.audio_epoch, SDL_AtomicGet(&kept.audio_epoch) + 1);
    SDL_AtomicSet(&rr_options.speed_held, SDL_AtomicGet(&kept.speed_held));
    SDL_AtomicSet(&rr_options.device_serial, SDL_AtomicGet(&kept.device_serial));
    memcpy(rr_options.device, kept.device, sizeof rr_options.device);
    rr_options.row = kept.row; rr_options.capture = kept.capture; rr_options.armed = kept.armed;
    memcpy(rr_options.pending_key, kept.pending_key, sizeof rr_options.pending_key);
    rr_options.count = kept.count; rr_options.pending_pad = kept.pending_pad; rr_options.trigger_press = kept.trigger_press;
    rr_options.capture_pad = kept.capture_pad; rr_options.capture_guard = kept.capture_guard; rr_options.capture_from = kept.capture_from;
    memcpy(rr_options.down, kept.down, sizeof rr_options.down);
    memcpy(rr_options.pads, kept.pads, sizeof rr_options.pads);
    rr_options.suppressed = kept.suppressed; rr_options.focused = kept.focused;
    rr_options.fkeys = kept.fkeys; rr_options.fkeys_machine = kept.fkeys_machine;
    memcpy(rr_options.machine, kept.machine, sizeof rr_options.machine);
    rr_options.menu_request = kept.menu_request; rr_options.menu_hold = kept.menu_hold;
    rr_options.menu_wait = kept.menu_wait; rr_options.menu_from = kept.menu_from;
    rr_options.host = kept.host; rr_options.host_player = kept.host_player; rr_options.chat = kept.chat;
    rr_options.move_to = kept.move_to; rr_options.move_gamepad = kept.move_gamepad; rr_options.let_go = kept.let_go;
    rr_options.focus_at = kept.focus_at; rr_options.keyboard_guest = kept.keyboard_guest;
    memcpy(rr_options.frame_key, kept.frame_key, sizeof rr_options.frame_key);
    frame_default();
    rr_options.old_keys = rr_options.old_keys || kept.old_keys;
    rr_options.renderer = kept.renderer;
    rr_sound_load(rrhk.audio_volume, rrhk.audio_muted, rrhk.audio_device);
}
void rrhk_options_keyboard(const char *machine, int count) { rr_options_keyboard(machine, count); }
void rrhk_options_observe(const SDL_Event *event) { rr_options_observe(event); }
bool rrhk_options_held(void) { return rr_options_any_down(); }
bool rrhk_options_host_fkey(int key, SDL_Keymod mod, bool menu) { return rr_options_host_fkey(key, mod, menu); }
bool rrhk_options_event(const SDL_Event *event, int *menu, bool binding_capture) {
    /* a computer with the whole keyboard (Screenshot's rule): no keyboard Quit or Restart but on Ctrl + F1 to F12, every other key is the guest's */
    rr_options.keyboard_guest = rrhk.machine && rrhk.machine->keyboard_pad && !rrhk.machine->keyboard_pad();
    if (rrhk.machine) { frame_default(); snprintf(rr_options.frame_key, sizeof rr_options.frame_key, "%s", rrhk_frame_key_name()); }   /* D68 */
    const bool used = rr_options_event(event, menu, binding_capture);
    rrhk_options_notice();
    /* 1.9.0: the Options combination (Guide by default) opens and closes the F2 tiles, as F2 does. */
    if (rr_options.menu_request) { rr_options.menu_request = 0; rrhk_toggle_settings(); }
    return used;
}
/* 1.7.5: a combination refused (another one has it) or a fixed key: game_options.h says why, the kit shows it. */
void rrhk_options_notice(void) {
    if (!rr_options.notice) return;
    rr_options.notice = 0;
    rrhk_notice(rr_options.status, 2200);
}
bool rrhk_options_component(int key, int button) { return rr_options_component(key, button); }
/* D44: the host-side actions of the machine, described to game_options.h: its capture names them and moves a combination from or to them. */
static const char *action_label(int row) { return rrhk.machine->actions[row].name; }
static Uint32 action_pad(int player, int row) { return rrhk_action_pad(player, row); }
static bool action_set(int player, int row, Uint32 pad) { return rrhk_action_set_pad(player, row, pad); }
/* Keyboard Quit and Restart act at the press: not with a Ctrl, Alt or Shift that is a control of the game (of any player), nor, on a
 * computer whose F1 to F10 may be the machine's, with Alt + one of them (the machine takes it before the kit sees it). */
static bool keys_taken(const int keys[3]) {
    const RrhkMachine *m = rrhk.machine;
    bool ctrl = false, alt = false, fkey = false, c = false;
    for (int i = 0; i < 3; ++i) {
        const int key = keys[i];
        c |= key == SDL_SCANCODE_C;
        ctrl |= key == SDL_SCANCODE_LCTRL || key == SDL_SCANCODE_RCTRL;
        alt |= key == SDL_SCANCODE_LALT || key == SDL_SCANCODE_RALT;
        fkey |= key >= SDL_SCANCODE_F1 && key <= SDL_SCANCODE_F12;
        if (key && rr_modifier_key(key))
            for (int p = 0; p < m->table_players; ++p) for (int a = 0; a < m->action_count; ++a) if ((int)rrhk.keys[p][a] == key) return true;
    }
    if (m->kit_keys_alt && ctrl && alt && c) return true;          /* D68: the Spectrum's Frame */
    return m->machine_fkeys > 0 && alt && fkey && !ctrl;
}
/* Arthur, 16 December 2026: the hotkeys' keyboard keys move on the consoles and the handhelds only; a computer (keyboard_pad: its keyboard
 * is the guest's) and an arcade board keep them fixed, saved entries unread. A fixed row is named as it acts there: a computer's kit chords
 * (D55: Ctrl+Tab, Ctrl+Alt+Tab where Ctrl is a guest key), its function keys under Ctrl while F1 to F10 are its own (R26), Frame's own. */
static bool keys_fixed_here(void) { const RrhkMachine *m = rrhk.machine; return m && (m->keyboard_pad || m->arcade); }
static void fixed_keys(int row, char *out, size_t size) {
    const RrhkMachine *m = rrhk.machine;
    if (!size) return;
    out[0] = 0;
    if (row == RR_COMBO_FRAME) { snprintf(out, size, "%s", rrhk_frame_key_name()); return; }
    const int *keys = rr_options.key_default[row];
    bool fkey = false, chord = false;
    for (int i = 0; i < 3; ++i) {
        fkey |= keys[i] >= SDL_SCANCODE_F1 && keys[i] <= SDL_SCANCODE_F12;
        chord |= keys[i] == SDL_SCANCODE_TAB || keys[i] == SDL_SCANCODE_GRAVE || keys[i] == SDL_SCANCODE_BACKSPACE;
    }
    /* the kit's chords do nothing while the whole keyboard is the computer's (the F1 page hides them then too, third review) */
    if (m && m->keyboard_pad && chord && rr_options.keyboard_guest) { snprintf(out, size, "-"); return; }
    const char *before = !m || !m->keyboard_pad ? "" : chord ? (m->kit_keys_alt ? "Ctrl+Alt+" : "Ctrl+") : fkey && rrhk_fkeys_guest() ? "Ctrl+" : "";
    size_t used = (size_t)snprintf(out, size, "%s", before);
    for (int i = 0; i < 3 && used < size; ++i) {
        int k = keys[i];
        if (!k) continue;
        /* the Spectrum's kit chords are Ctrl+Alt+T and Ctrl+Alt+R (rrhk_kit_chord), never Tab nor Backspace (third review M3) */
        if (m && m->keyboard_pad && m->kit_keys_alt) k = k == SDL_SCANCODE_TAB ? SDL_SCANCODE_T : k == SDL_SCANCODE_BACKSPACE ? SDL_SCANCODE_R : k;
        const char *name = k == SDL_SCANCODE_LSHIFT || k == SDL_SCANCODE_RSHIFT ? "Shift" : k == SDL_SCANCODE_GRAVE ? "`" :   /* as F1 names it */
                           rr_tr(rr_keyboard_name((SDL_Scancode)k));
        const int wrote = snprintf(out + used, size - used, "%s%s", used && out[used - 1] != '+' ? "+" : "", name);
        if (wrote < 0) break;
        used += (size_t)wrote;
    }
}
/* The game control (player * RRHK_MAX_ACTIONS + action) whose key these keys take: a modifier a control has, or, without Ctrl or Alt, a
 * key a control has; -1: none. */
static int key_control(const int keys[3]) {
    const RrhkMachine *m = rrhk.machine;
    /* the game still reads a key a hotkey has with Ctrl (review M10): asked */
    for (int i = 0; i < 3; ++i) {
        if (!keys[i]) continue;
        for (int p = 0; p < m->table_players; ++p) for (int a = 0; a < m->action_count; ++a)     /* left and right alike (third review) */
            if (rrhk.keys[p][a] != SDL_SCANCODE_UNKNOWN && rr_key_alike((int)rrhk.keys[p][a], keys[i])) return p * RRHK_MAX_ACTIONS + a;
    }
    return -1;
}
static const char *control_label(int control) {
    static char named[96];       /* « Jump (P2) » for another player's (review nit) */
    const int p = control / RRHK_MAX_ACTIONS;
    const char *name = rr_tr(rrhk.machine->actions[control % RRHK_MAX_ACTIONS].name);
    if (!p) return name;
    snprintf(named, sizeof named, "%s (P%d)", name, p + 1);
    return named;
}
static bool control_free(int control) { return rrhk_free_key(control / RRHK_MAX_ACTIONS, control % RRHK_MAX_ACTIONS); }
/* The shortcuts a computer's adapter (and the disc consoles, on the same code: guest_keys) answers before the kit: Ctrl+Alt with H, O, Q, K, F, M, Y, Enter, Page Up, Page
 * Down or Backspace, the kit's own chords, and a function key (with Ctrl, or on a computer at all). A row on them would never act. Asked for the swap everywhere, for
 * the other rows where they can be moved. */
static bool chord_taken(int row, const int keys[3]) {
    /* by letter, as the adapters read them (x_event): on a French keyboard Q and M are elsewhere */
    static const SDL_Keycode own[] = {SDLK_h, SDLK_o, SDLK_q, SDLK_k, SDLK_f, SDLK_m, SDLK_y, SDLK_RETURN, SDLK_PAGEUP, SDLK_PAGEDOWN, SDLK_BACKSPACE};
    const RrhkMachine *m = rrhk.machine;
    if (!m->guest_keys || (row != RR_COMBO_SWAP && rr_options.keys_fixed)) return false;
    Uint16 mod = 0;
    for (int i = 0; i < 3; ++i) {
        if (keys[i] == SDL_SCANCODE_LCTRL || keys[i] == SDL_SCANCODE_RCTRL) mod |= KMOD_LCTRL;
        if (keys[i] == SDL_SCANCODE_LALT || keys[i] == SDL_SCANCODE_RALT) mod |= KMOD_LALT;
    }
    for (int i = 0; i < 3; ++i) {
        const int k = keys[i];
        if (!k || rr_modifier_key(k)) continue;
        if (k >= SDL_SCANCODE_F1 && k <= SDL_SCANCODE_F12 && ((mod & KMOD_CTRL) || row == RR_COMBO_SWAP)) return true;
        if (rrhk_kit_chord(m, k, mod) || (m->kit_keys_alt && (mod & KMOD_CTRL) && (mod & KMOD_ALT) && k == SDL_SCANCODE_C)) return true;
        for (int o = 0; o < (int)(sizeof own / sizeof own[0]); ++o) if (SDL_GetKeyFromScancode((SDL_Scancode)k) == own[o] && (mod & KMOD_CTRL) && (mod & KMOD_ALT)) return true;
    }
    return false;
}
static RrComboHost combo_host = {0, action_pad, action_label, action_set, keys_taken, fixed_keys, key_control, control_label, control_free, chord_taken};

/* ---- 16 December 2026: the table's keyboard keys, as the kit's own keys (rrhk_events.c) ---- */
/* `key` completes this row's keys: one of them, the others held (a modifier as `mod` says, the others as seen). How many it has, 0: no. */
static int keys_complete(const int *keys, int key, Uint16 mod) {
    int count = 0;
    bool mine = false;
    for (int i = 0; i < 3; ++i) {
        const int k = keys[i];
        if (!k) continue;
        ++count;
        if (rr_key_alike(k, key)) { mine = true; continue; }
        const bool held = k == SDL_SCANCODE_LCTRL || k == SDL_SCANCODE_RCTRL ? (mod & KMOD_CTRL) != 0 :
                          k == SDL_SCANCODE_LSHIFT || k == SDL_SCANCODE_RSHIFT ? (mod & KMOD_SHIFT) != 0 :
                          k == SDL_SCANCODE_LALT || k == SDL_SCANCODE_RALT ? (mod & KMOD_ALT) != 0 :
                          k == SDL_SCANCODE_LGUI || k == SDL_SCANCODE_RGUI ? (mod & KMOD_GUI) != 0 : rr_key_held(k);
        if (!held) return 0;
    }
    return mine ? count : 0;
}
/* Review M11: a game control captured on a key that is a row's alone takes it from there, cleared and written, and the notice says from
 * which (« Moved from Quick save »). The row, -1: none. */
int rrhk_hotkey_give(int key) {
    const int alone[3] = {key, 0, 0};
    if (rr_options.keys_fixed) return -1;     /* a computer's or an arcade board's Screenshot keeps its key, as before D69 (third review) */
    for (int c = 0; c < RR_COMBO_ROWS; ++c) {
        /* only a row the player gave that key: a default (Tab, Backspace, `) stays the kit's, as before D69 (the control wins while it has
         * it), second review N2 */
        if (!rrhk_hotkey_moved(c) || !rr_same_keys(rr_options.combo[c].key, alone)) continue;
        rr_combo_clear(c, false);
        if (rr_combo_set(c, false)) return -1;          /* not written: nothing said, nothing taken */
        snprintf(rr_options.status, sizeof rr_options.status, rr_tr("Moved from %s"), rr_combo_name(c));
        rr_options.notice = 1;
        rrhk_options_notice();
        return c;
    }
    return -1;
}
/* Alt+F4 is the window's close: no row on F4 without Alt in its keys takes it (review nit). */
static bool window_close(const int *keys, int key, Uint16 mod) {
    if (key != SDL_SCANCODE_F4 || !(mod & KMOD_ALT)) return false;
    for (int i = 0; i < 3; ++i) if (keys[i] == SDL_SCANCODE_LALT || keys[i] == SDL_SCANCODE_RALT) return false;
    return true;
}
int rrhk_hotkey_count(int row, int key, Uint16 mod) {
    if (row < 0 || row >= RR_COMBO_ROWS || key <= 0 || key >= SDL_NUM_SCANCODES || window_close(rr_options.combo[row].key, key, mod)) return 0;
    return keys_complete(rr_options.combo[row].key, key, mod);
}
/* The row of the table this press completes most fully (Quit, Restart and Screenshot left out: their own paths, game_options.h); *taken:
 * one of those three completes as many keys or more, so the press is theirs and no row's (third review M1; Quit asks first). */
static int table_row(int key, Uint16 mod, bool *taken) {
    int row = -1, most = 0;
    *taken = false;
    if (key <= 0 || key >= SDL_NUM_SCANCODES) return -1;
    for (int c = 0; c < RR_COMBO_ROWS; ++c) {
        if (c == RR_COMBO_QUIT || c == RR_COMBO_RESTART || c == RR_COMBO_SHOT) continue;
        const int count = rrhk_hotkey_count(c, key, mod);
        if (count > most) { most = count; row = c; }
    }
    for (int c = 0; c < RR_COMBO_ROWS && row >= 0; ++c)
        if ((c == RR_COMBO_QUIT || c == RR_COMBO_RESTART || c == RR_COMBO_SHOT) && rr_options.combo[c].key[0] &&
            keys_complete(rr_options.combo[c].key, key, mod) >= most) { *taken = true; return -1; }
    return row;
}
int rrhk_hotkey_row(int key, Uint16 mod) { bool taken; return table_row(key, mod, &taken); }
/* The press completes a row (one at its default keys too: Shift+F8 holds F8) that Quit, Restart or Screenshot took: the kit drops it
 * whole, so that its raw key acts in no other branch either (fourth review: Screenshot on Shift+F8 also saved). */
bool rrhk_hotkey_taken(int key, Uint16 mod) { bool taken; table_row(key, mod, &taken); return taken; }
/* A row moved away whose default keys this press completes (the longest; `count`: how many keys): its old keys do nothing now (review M5). */
int rrhk_hotkey_old_row(int key, Uint16 mod, int *count) {
    int row = -1;
    *count = 0;
    if (key <= 0 || key >= SDL_NUM_SCANCODES) return -1;
    for (int c = 0; c < RR_COMBO_ROWS; ++c) {
        if (c == RR_COMBO_QUIT || c == RR_COMBO_RESTART || c == RR_COMBO_SHOT || !rrhk_hotkey_moved(c)) continue;
        const int *old = rr_options.key_default[c];
        const int n = window_close(old, key, mod) ? 0 : keys_complete(old, key, mod);
        if (n > *count) { *count = n; row = c; }
    }
    return row;
}
bool rrhk_hotkey_moved(int row) {
    return row >= 0 && row < RR_COMBO_ROWS && !rr_same_keys(rr_options.combo[row].key, rr_options.key_default[row]) &&
           (rr_key_count(rr_options.combo[row].key) || rr_key_count(rr_options.key_default[row]));
}
bool rrhk_moved_key(SDL_Scancode key, Uint16 mod) { return rrhk_hotkey_moved(rrhk_hotkey_row(key, mod)); }
int rrhk_hotkey_key(int row) { return row >= 0 && row < RR_COMBO_ROWS ? (int)rr_combo_info[row].fixed_key : 0; }
/* The keys the player gave a row, as every text names them (« Ctrl+J », « Shift+F5 »; nothing when cleared). False: the row keeps its
 * default keys, and the text its own name for them (with the computers' Ctrl, rrhk_ctrl_keys). */
bool rrhk_hotkey_name(int row, char *out, size_t size) {
    if (!size) return false;
    out[0] = 0;
    if (!rrhk_hotkey_moved(row)) return false;
    size_t used = 0;
    for (int i = 0; i < 3; ++i) {
        const int k = rr_options.combo[row].key[i];
        if (!k) continue;
        const char *name = k == SDL_SCANCODE_LCTRL || k == SDL_SCANCODE_RCTRL ? "Ctrl" : k == SDL_SCANCODE_LSHIFT || k == SDL_SCANCODE_RSHIFT ? "Shift" :
                           k == SDL_SCANCODE_LALT || k == SDL_SCANCODE_RALT ? "Alt" : k == SDL_SCANCODE_LGUI || k == SDL_SCANCODE_RGUI ? "Win" :
                           rr_tr(rr_keyboard_name((SDL_Scancode)k));
        const int wrote = snprintf(out + used, size - used, "%s%s", used ? "+" : "", name);
        if (wrote < 0 || (size_t)wrote >= size - used) break;
        used += (size_t)wrote;
    }
    return true;
}
/* A text that names a row's default key (`key`, « F2 » in « F2: aim the gun with the pad »): the player's keys in its place, or, cleared, the
 * text without it (« aim… » after its « : », « Quick save » without its « (F8) »). The text itself while the row keeps its defaults. */
const char *rrhk_key_text(const char *text, const char *key, int row, char *out, size_t size) {
    char name[64];
    const char *at = strstr(text, key);
    if (!rrhk_hotkey_name(row, name, sizeof name) || !at || !size) return text;
    const size_t before = (size_t)(at - text);
    const char *after = at + strlen(key);
    if (name[0]) { snprintf(out, size, "%.*s%s%s", (int)before, text, name, after); return out; }
    size_t cut = before;
    if (cut && text[cut - 1] == '(' && *after == ')') { --cut; ++after; }          /* « (F8) » */
    while (cut && text[cut - 1] == ' ') --cut;
    while (*after == ':' || *after == ' ') ++after;                                  /* « F2: », « F3 » */
    snprintf(out, size, "%.*s%s%s", (int)cut, text, cut && *after ? " " : "", after);
    return out;
}
/* For an adapter's own texts (hostkit.h): the menu's key in a text that names F2, as the player set it. */
const char *rrhk_menu_key_text(const char *text, char *out, size_t size) { return rrhk_key_text(text, "F2", RR_COMBO_OPTIONS, out, size); }
const char *rrhk_swap_key_text(const char *text, char *out, size_t size) { return rrhk_key_text(text, "Ctrl+Alt+J", RR_COMBO_SWAP, out, size); }
/* The row's keys hold Ctrl or Alt (a chord: never a game control's key alone). */
bool rrhk_hotkey_chord(int row) {
    for (int i = 0; i < 3 && row >= 0 && row < RR_COMBO_ROWS; ++i) {
        const int k = rr_options.combo[row].key[i];
        if (k == SDL_SCANCODE_LCTRL || k == SDL_SCANCODE_RCTRL || k == SDL_SCANCODE_LALT || k == SDL_SCANCODE_RALT) return true;
    }
    return false;
}
bool rrhk_pad_mask(int p, unsigned *held) {
    *held = 0;
    if (!rr_options.focused || p < 0 || p >= RRHK_MAX_PLAYERS || !rrhk.pads[p]) return false;
    const SDL_JoystickID id = SDL_JoystickInstanceID(SDL_GameControllerGetJoystick(rrhk.pads[p]));
    for (int i = 0; i < 4; ++i) if (rr_options.pads[i].id == id) { *held = rr_options.pads[i].mask; return true; }
    return false;
}
bool rrhk_pad_longer(int p, unsigned pad, unsigned held, bool whole) {
    rr_options.chat = rrhk_session_on;
    return rr_pad_longer(p, pad, held, whole);
}
/* Quit's own combination keeps its buttons from the host-side actions, as before D44; a press row of the same buttons acts alone. */
bool rrhk_pad_taken(int p, unsigned pad) {
    for (int c = 0; c < RR_COMBO_ROWS && p == 0; ++c)
        if ((c == RR_COMBO_QUIT || !rr_combo_info[c].hold_ms) && (Uint32)rr_options.combo[c].pad == pad) return true;
    return false;
}
/* A combination of two buttons or more that acted is no longer the game's: its buttons are kept from the pad word until all of them are
 * up. Nothing is kept back before: no game control waits. One button alone hides nothing (a button the player gave to both does both). */
static Uint32 hidden[RRHK_MAX_PLAYERS];
static void host_actions_start(void) {
    combo_host.count = rrhk.machine->action_count;
    rr_options.host = &combo_host;
    memset(hidden, 0, sizeof hidden);
}
void rrhk_pad_hide(int p, unsigned pad) {
    if (p >= 0 && p < RRHK_MAX_PLAYERS && (pad & (pad - 1))) hidden[p] |= pad;
}
/* D54: every button and trigger of the player's pad that is down now, hidden from the game until all are let go (a press made for
 * the screen-mode question is never the game's). */
static unsigned question_hidden[RRHK_MAX_PLAYERS];      /* D54: hidden button by button, each until its own release */
/* What the pad itself holds now (its buttons, and its triggers past their step), not what the events told: the screen-mode
 * question takes the button events it answers or drops, so the events never saw them (the third review's B1). */
static unsigned pad_down(int p, bool release) {
    SDL_GameController *pad = rrhk.pads[p];
    unsigned down = 0;
    if (!pad || !SDL_GameControllerGetAttached(pad)) return 0;
    for (int b = 0; b < SDL_CONTROLLER_BUTTON_MAX; ++b)
        if (SDL_GameControllerGetButton(pad, (SDL_GameControllerButton)b)) down |= 1u << b;
    if (rr_trigger_step(release, SDL_GameControllerGetAxis(pad, SDL_CONTROLLER_AXIS_TRIGGERLEFT))) down |= RR_PAD_L2;
    if (rr_trigger_step(release, SDL_GameControllerGetAxis(pad, SDL_CONTROLLER_AXIS_TRIGGERRIGHT))) down |= RR_PAD_R2;
    return down;
}
unsigned rrhk_trigger_bit(int axis) { return axis == SDL_CONTROLLER_AXIS_TRIGGERLEFT ? RR_PAD_L2 : axis == SDL_CONTROLLER_AXIS_TRIGGERRIGHT ? RR_PAD_R2 : 0; }
unsigned rrhk_pad_down(int p, bool release) { return p >= 0 && p < RRHK_MAX_PLAYERS ? pad_down(p, release) : 0; }
void rrhk_pad_hide_buttons(int p, unsigned pad) { if (pad) question_hidden[p] |= pad & rrhk_pad_down(p, true); }
void rrhk_pad_hide_held(int p) {
    /* taken as the game reads a trigger (pressed past its step): one resting a little open is not held for ever */
    if (p >= 0 && p < RRHK_MAX_PLAYERS) question_hidden[p] = pad_down(p, false);
}
/* Another pad, or none, in the player's hands: nothing of the former one's is kept back. */
void rrhk_pad_unhide(int p) { if (p >= 0 && p < RRHK_MAX_PLAYERS) hidden[p] = question_hidden[p] = 0; }
/* As the pad itself says, not as the events told: a window that lost the focus forgets what is held, the player still holds it. */
static bool hidden_down(int p) {
    SDL_GameController *pad = rrhk.pads[p];
    if (!pad || !SDL_GameControllerGetAttached(pad)) return false;
    for (int b = 0; b < SDL_CONTROLLER_BUTTON_MAX; ++b)
        if ((hidden[p] & (1u << b)) && SDL_GameControllerGetButton(pad, (SDL_GameControllerButton)b)) return true;
    return ((hidden[p] & RR_PAD_L2) && rr_trigger_step(true, SDL_GameControllerGetAxis(pad, SDL_CONTROLLER_AXIS_TRIGGERLEFT))) ||
           ((hidden[p] & RR_PAD_R2) && rr_trigger_step(true, SDL_GameControllerGetAxis(pad, SDL_CONTROLLER_AXIS_TRIGGERRIGHT)));
}
void rrhk_combo_hide(int index) {
    if (rr_options.combo[index].held >= 2) rrhk_pad_hide(0, (Uint32)rr_options.combo[index].pad);
}
void rrhk_pad_names(char *out, size_t size, unsigned pad) { rr_pad_names(out, size, pad); }
bool rrhk_combo_busy(void) { return rr_options.capture || rr_options.move_to; }
/* 1.9.0: a pad button (or trigger) of the Options combination that opened or closed the menu: hidden from the game until every
 * button of that combination is released, on every pad. */
bool rrhk_options_hidden(int p, int button) {
    if (p < 0 || p >= RRHK_MAX_PLAYERS) return false;        /* public (hostkit.h): an adapter's player number */
    if (!rr_options.menu_hold && !hidden[p] && !question_hidden[p]) return false;
    const Uint32 bit = button >= 0 && button < SDL_CONTROLLER_BUTTON_MAX ? 1u << button :
        button == RRHK_PAD_LEFT_TRIGGER ? RR_PAD_L2 : button == RRHK_PAD_RIGHT_TRIGGER ? RR_PAD_R2 : 0;
    Uint32 held = 0;
    for (int i = 0; i < 4; ++i) held |= rr_options.pads[i].mask;
    if (!(held & rr_options.menu_hold)) rr_options.menu_hold = 0;
    if (hidden[p] && !hidden_down(p)) hidden[p] = 0;       /* D44: that player's pad alone */
    if (question_hidden[p]) question_hidden[p] &= pad_down(p, true);     /* D54: each button the game's again once let go */
    return (bit & (rr_options.menu_hold | hidden[p] | question_hidden[p])) != 0;
}
/* The gamepad Quit and Restart combinations are held on player 1's pad only, as the F2 capture takes the selected player's:
 * on an arcade board Start+Coin is any player's normal play, and another player's hold must not restart or quit the game for
 * everyone (docs/HOST_KIT.md, D13). Player 1 without a pad: no gamepad combination (the keyboard ones, Shift+F1 and Esc remain).
 * game_options.h tracks every pad it has seen; for the two checks the kit hides the buttons of the pads that are not player 1's
 * (looked up at each poll, so hot-plug and the Gamepad row of F2 are followed) and gives them back at once. */
static bool player1_only(bool (*check)(int), int menu) {
    rr_options.chat = rrhk_session_on;
    const SDL_JoystickID owner = rrhk.pads[0] ? SDL_JoystickInstanceID(SDL_GameControllerGetJoystick(rrhk.pads[0])) : -1;
    const int count = (int)(sizeof rr_options.pads / sizeof rr_options.pads[0]);
    Uint32 held[sizeof rr_options.pads / sizeof rr_options.pads[0]];
    for (int i = 0; i < count; ++i) {
        held[i] = rr_options.pads[i].mask;
        if (owner < 0 || rr_options.pads[i].id != owner) rr_options.pads[i].mask = 0;
    }
    const bool fired = check(menu);
    for (int i = 0; i < count; ++i) rr_options.pads[i].mask = held[i];
    return fired;
}
/* The row acted: its buttons are kept from the game until they are up (D44). The speed rows say it themselves: a trigger the game has wins. */
static bool acted(int index, bool fired) {
    if (fired) rrhk_combo_hide(index);
    return fired;
}
bool rrhk_options_quit(int menu) { return acted(RR_COMBO_QUIT, player1_only(rr_options_quit, menu)); }
bool rrhk_options_restart(int menu) { return acted(RR_COMBO_RESTART, player1_only(rr_options_restart, menu)); }
bool rrhk_options_quick_save(int menu) { return acted(RR_COMBO_SAVE, player1_only(rr_options_quick_save, menu)); }
bool rrhk_options_quick_load(int menu) { return acted(RR_COMBO_LOAD, player1_only(rr_options_quick_load, menu)); }
bool rrhk_options_autofire(int menu) { return acted(RR_COMBO_FIRE, player1_only(rr_options_autofire, menu)); }
bool rrhk_options_look(int menu) { return acted(RR_COMBO_LOOK, player1_only(rr_options_look, menu)); }
bool rrhk_options_display(int menu) { return acted(RR_COMBO_MODE, player1_only(rr_options_display, menu)); }
bool rrhk_options_frame(int menu) { return acted(RR_COMBO_FRAME, player1_only(rr_options_frame, menu)); }
bool rrhk_options_look_back(int menu) { return acted(RR_COMBO_BACK, player1_only(rr_options_look_back, menu)); }
bool rrhk_options_swap(int menu) { return acted(RR_COMBO_SWAP, player1_only(rr_options_swap, menu)); }
/* Screenshot (D43). On a computer the guest may have the key: with the function keys handed to it or the full typing, only Ctrl+F1 to F12 are ours
 * (rr_options_host_fkey's rule), and no other key with the full typing. */
bool rrhk_options_screenshot(int menu) {
    if (!acted(RR_COMBO_SHOT, player1_only(rr_options_screenshot, menu))) return false;
    const RrCombo *combo = &rr_options.combo[RR_COMBO_SHOT];
    if (combo->held != 1) return true;                       /* a pad's */
    const SDL_Keymod mod = SDL_GetModState();
    const bool typing = rrhk.machine->keyboard_pad && !rrhk.machine->keyboard_pad(), ctrl = (mod & KMOD_CTRL) && !(mod & KMOD_ALT);
    if (combo->key[0] < SDL_SCANCODE_F1 || combo->key[0] > SDL_SCANCODE_F12) return !typing;
    return rr_options_host_fkey(combo->key[0], mod, false) && (!typing || ctrl);
}
/* The game itself has one of these buttons on player 1's pad: a control, a trigger a control is on, a button of its gun. */
static bool combo_is_games(Uint32 mask) {
    for (int a = 0; a < rrhk.machine->action_count; ++a) {
        const int button = (int)rrhk.buttons[0][a];
        if (button >= 0 && button < SDL_CONTROLLER_BUTTON_MAX && (mask & (1u << button))) return true;
    }
    if (((mask & RR_PAD_R2) && rrhk_trigger_bound(0)) || ((mask & RR_PAD_L2) && rrhk_trigger_bound(1))) return true;
    for (int b = 0; b < SDL_CONTROLLER_BUTTON_MAX; ++b) if ((mask & (1u << b)) && rrhk_gun_button(0, b)) return true;
    return false;
}
/* A command that cannot act now (Rewind off, a pace in a match) says so when it is pressed; not when it is one button that the game has:
 * each press of it in play is the game's. Several buttons together are no press of the game. */
bool rrhk_combo_may_speak(int index) {
    const Uint32 mask = (Uint32)rr_options.combo[index].pad;
    return (mask & (mask - 1)) || !combo_is_games(mask);
}
/* Issue 8 (3 December 2026): Quick save or Quick load let go before its hold was over, in play: one short notice says to hold longer.
 * Not when the game itself has one of these buttons on player 1's pad: there a short press is the game's. */
void rrhk_options_let_go(bool playing) {
    const int index = rr_options.let_go - 1;
    rr_options.let_go = 0;
    if (!playing || (index != RR_COMBO_SAVE && index != RR_COMBO_LOAD)) return;
    const Uint32 mask = (Uint32)rr_options.combo[index].pad;
    if (combo_is_games(mask)) return;
    rrhk_notice(rr_tr(rr_combo_info[index].hint), 1800);
}
bool rrhk_options_fast_forward(int menu) { return player1_only(rr_options_fast_forward, menu); }
bool rrhk_options_max_speed(int menu) { return player1_only(rr_options_max_speed, menu); }
bool rrhk_options_rewind(int menu) { return player1_only(rr_options_rewind, menu); }
void rrhk_options_audio(void *pcm, unsigned frames, int channels, int floating, int rate) {
    rr_options_audio(pcm, frames, channels, floating, rate);
}
void rrhk_options_audio_reset(void) { rr_options_audio_reset(); }

/* The sound controls of every console (decision D12): volume and mute are applied by rrhk_options_audio to whatever the
 * machine plays, the hold silences the output while the speed is not 100%, the device is the one asked for. */
bool rrhk_sound_toggle_mute(void) { return rr_sound_toggle_mute(); }
bool rrhk_sound_muted(void) { return rr_sound_muted(); }
void rrhk_sound_hold(bool held) { SDL_AtomicSet(&rr_options.speed_held, held ? 1 : 0); }
bool rrhk_audio_held(void) { return SDL_AtomicGet(&rr_options.speed_held) != 0; }
const char *rrhk_audio_device(void) { return rr_sound_device()[0] ? rr_sound_device() : NULL; }
unsigned rrhk_audio_device_serial(void) { return rr_sound_device_serial(); }

/* F2 pages: each player's keyboard then gamepad, the machine's own page, then
 * the options. */
static RrPages settings_pages(void) {
    int pages = 0;
    while (rrhk_machine_page(pages)) ++pages;
    return (RrPages){2 * rrhk.machine->players(), pages};
}
int rrhk_page_at;
/* After the machine's own pages, a mouse game's « Pointer » page (D47) when player 1's pad has a gyro or a touchpad: at most two pages
 * in all (the F2 tiles have two places), so it comes only where the machine has one page at most. */
const RrhkPage *rrhk_machine_page(int index) {
    const RrhkPage *const own[3] = {rrhk.machine->page, rrhk.machine->page2, rrhk.machine->page2 ? NULL : &rrhk_motion_page};
    for (int i = 0; i < 3; ++i)
        if (own[i] && (!own[i]->available || own[i]->available()) && index-- == 0) return own[i];
    return NULL;
}
/* The menu's pages: built small rather than fast by clang (nothing here is in a frame's work). */
#ifdef __clang__
#pragma clang attribute push(__attribute__((minsize)), apply_to = function)
#endif

/* The F2 tiles number their pages as game_options.h does: each player's keyboard and gamepad, the machine's own pages, the options. */
int rrhk_hub_pages_count(void) { return rr_pages_count(settings_pages()); }
int rrhk_hub_pages_goto(int page, int *control) { return rr_pages_goto(settings_pages(), page, control); }

/* The ring that Left/Right, Tab and LB/RB turn, and the dots of the pages' headers (Arthur, 3 December 2026: « Gauche/Droite
 * devrait aussi atteindre ces pages »): every page the machine has, in one order. Each player's keyboard and gamepad, the wheel
 * and pedals (D40) where offered, the machine's own pages (a gun's, DIP switches), the options (D57: the graphics rows are a
 * part of them, no page of their own), then the F1 page (G5, Arthur, 6 December 2026: « Gauche/Droite fait le tour de toutes les
 * pages utiles [...] les options et la page F1 »). */
enum { RING_CONTROL, RING_WHEEL, RING_MACHINE, RING_OPTIONS, RING_HELP, RING_MAX = 2 * RRHK_MAX_PLAYERS + 6 };
static int ring(int kind[RING_MAX], int sub[RING_MAX]) {
    int n = 0;
    for (int c = 0; c < 2 * rrhk.machine->players() && n < RING_MAX - 5; ++c) { kind[n] = RING_CONTROL; sub[n++] = c; }
    if (rrhk_wheel_offered()) { kind[n] = RING_WHEEL; sub[n++] = 0; }
    for (int p = 0; rrhk_machine_page(p); ++p) { kind[n] = RING_MACHINE; sub[n++] = p; }
    kind[n] = RING_OPTIONS; sub[n++] = 0;
    kind[n] = RING_HELP; sub[n++] = 0;
    return n;
}
int rrhk_pages_count(void) { int kind[RING_MAX], sub[RING_MAX]; return ring(kind, sub); }
int rrhk_pages_index(void) {
    int kind[RING_MAX], sub[RING_MAX];
    const int n = ring(kind, sub);
    const int want = rrhk.menu == RRHK_MENU_CONTROLS ? RING_CONTROL : rrhk.menu == RRHK_MENU_WHEEL ? RING_WHEEL :
                     rrhk.menu == RRHK_MENU_PAGE ? RING_MACHINE : rrhk.menu == RRHK_MENU_HELP ? RING_HELP : RING_OPTIONS;
    const int at = want == RING_CONTROL ? rrhk.player * 2 + (rrhk.gamepad_page ? 1 : 0) : want == RING_MACHINE ? rrhk_page_at : 0;
    for (int i = 0; i < n; ++i) if (kind[i] == want && sub[i] == at) return i;
    for (int i = 0; i < n; ++i) if (kind[i] == want) return i;
    return n - 1;
}
/* The menu of `page` (wrapping both ways), its control page or machine page in `control`; each page opens on its first row. */
int rrhk_pages_goto(int page, int *control) {
    int kind[RING_MAX], sub[RING_MAX];
    const int n = ring(kind, sub);
    page = (page % n + n) % n;
    *control = sub[page];
    rr_options.row = 0; rr_options.status[0] = 0;
    switch (kind[page]) {
    case RING_CONTROL: return RRHK_MENU_CONTROLS;
    case RING_WHEEL: return RRHK_MENU_WHEEL;
    case RING_MACHINE: return RRHK_MENU_PAGE;
    case RING_HELP: return RRHK_MENU_HELP;
    default: return RRHK_MENU_OPTIONS;
    }
}
/* Tab / Shift+Tab and LB / RB: the turns of the ring on the pages whose Left and Right change a value (graphics, wheel). */
int rrhk_pages_step_shoulders(const SDL_Event *event) {
    if (event->type == SDL_KEYDOWN && !event->key.repeat && event->key.keysym.scancode == SDL_SCANCODE_TAB)
        return (event->key.keysym.mod & KMOD_SHIFT) ? -1 : 1;
    if (event->type == SDL_CONTROLLERBUTTONDOWN) {
        if (event->cbutton.button == SDL_CONTROLLER_BUTTON_LEFTSHOULDER) return -1;
        if (event->cbutton.button == SDL_CONTROLLER_BUTTON_RIGHTSHOULDER) return 1;
    }
    return 0;
}
bool rrhk_pages_open(int menu) { return rr_pages_open(menu); }
/* G5: the F1 page is in the ring too; its Left and Right turn it as everywhere (15 December 2026; D66 gave them its sections). */
int rrhk_pages_step(const SDL_Event *event) {
    return rr_pages_step(event);
}
bool rrhk_pages_ring(int menu) { return rr_pages_open(menu) || menu == RRHK_MENU_HELP; }

/* The icon of an options row (1.7.5), chosen by its key: the kit's rows, the shared ones, a computer's keyboard row. */
int rrhk_option_icon(int key) {
    switch (key) {
    case SDL_SCANCODE_F3: return RR_ICON_ROW_FILTER;
    case SDL_SCANCODE_F4: return RR_ICON_ROW_DISPLAY;
    case SDL_SCANCODE_F6: return RR_ICON_ROW_AUTOFIRE;
    case SDL_SCANCODE_F7: return RR_ICON_ROW_LANGUAGE;
    case SDL_SCANCODE_F12: return RR_ICON_ROW_RECORD;
    case SDL_SCANCODE_M: return RR_ICON_ROW_SOUND;
    case SDL_SCANCODE_GRAVE: return RR_ICON_ROW_MAXSPEED;
    case RRHK_KEY_RUMBLE: return RR_ICON_ROW_RUMBLE;
    case RRHK_KEY_PAD_LIGHT: case RRHK_KEY_TOUCH_STICK: return RR_ICON_ROW_GAMEPAD;
    case RRHK_KEY_SYNC: return RR_ICON_ROW_SYNC;
    case RRHK_KEY_SCREEN_RATE: case RRHK_KEY_FIT: return RR_ICON_ROW_DISPLAY;
    case RRHK_KEY_START_HELP: return RR_ICON_ROW_REMINDER;
    case RRHK_KEY_PROFILE: return RR_ICON_ROW_SLIDERS;
    case RRHK_KEY_REWIND: return RR_ICON_ROW_RESTART;
    case RRHK_KEY_TURN_BADGE: return RR_ICON_ROW_GAMEPAD;
    case RR_ROW_AUDIO: return RR_ICON_ROW_WAVE;
    case RR_ROW_FKEYS: return RR_ICON_ROW_FKEY;
    case RR_ROW_VOLUME: return RR_ICON_ROW_VOLUME;
    case RR_ROW_DEVICE: return RR_ICON_ROW_HEADPHONES;
    case RRHK_ROW_KEYBOARD: return RR_ICON_ROW_KEYBOARD;
    default: return RR_ICON_ROW_GENERIC;     /* a machine's own row (F5, F11): HOST_KIT.md D20 lists them */
    }
}

/* D57: where a machine's own row goes. Its unlocks (a CPU's speed, sprites past the console's limit: a row that changes the run)
 * are Optimisations, as Arthur's G10 keeps them apart from Precision; a picture-only switch (a palette, the TMS9918A's flicker
 * reduction) is Graphics; anything else (a keyboard, a sound output, a gun, the system) Misc. */
static int machine_part(int icon, bool run) {
    if (icon == RR_ICON_ROW_SPEED || icon == RR_ICON_ROW_MAXSPEED) return RRHK_PART_OPTIMISATIONS;
    if (icon == RR_ICON_ROW_SPRITE) return run ? RRHK_PART_OPTIMISATIONS : RRHK_PART_GRAPHICS;
    if (icon == RR_ICON_ROW_PALETTE || icon == RR_ICON_ROW_FILTER || icon == RR_ICON_ROW_DISPLAY || icon == RR_ICON_ROW_WIDESCREEN ||
        icon == RR_ICON_ROW_GRAPHICS) return RRHK_PART_GRAPHICS;
    return RRHK_PART_MISC;
}
static void machine_rows(RrhkOptionRows *d, const RrhkOptionRows *own, int part) {
    for (int i = 0; i < own->count; ++i) {
        const int icon = own->icons[i] >= 0 ? own->icons[i] : rrhk_option_icon(own->keys[i]);
        if (machine_part(icon, own->run[i]) != part) continue;
        const int at = d->count;
        add_row(d, own->keys[i], own->text[i]);
        if (d->count > at) { d->icons[at] = own->icons[i]; d->run[at] = own->run[i]; }
    }
}
/* One of the shared rows (game_options.h: Audio filter, Volume, M Sound, Output device, the computers' F-keys), by its key. */
static void shared_row(RrhkOptionRows *d, const RrOptionRows *shared, int key) {
    for (int i = 0; i < shared->count; ++i) if (shared->keys[i] == key) add_row(d, key, shared->text[i]);
}
/* The game window's renderer, asked each time (never kept: a renderer made again, or one a check drew on, would be freed). */
static SDL_Renderer *window_renderer(void) { SDL_Window *win = rrhk_window(); return win ? SDL_GetRenderer(win) : NULL; }

/* A row of the looks' settings, idle while the filter shows another kind of look: the row stays, so that the list keeps its length. */
static void look_row(RrhkOptionRows *d, bool acts, int key, const char *format, const char *value) {
    const int before = d->count;
    rrhk_option_row_icon(d, key, RR_ICON_ROW_FILTER, format, value);
    if (d->count > before) d->idle[before] = !acts;
}
/* Right under Filter, where F3 no longer changes it; every CRT style has both forms. */
static void curved_row(RrhkOptionRows *d) {
    look_row(d, rrhk_crt_shown(), RRHK_KEY_CRT_CURVED, "Curved screen: %s", rr_tr(rrhk_crt_curved() ? "ON" : "OFF"));
}
/* The Filter row's key: where the selection goes when a look leaves it on an idle row. */
static int filter_row_key(void) { return rrhk.machine->gfx_option_count > 0 ? RRHK_KEY_GFX_ROW + rrhk_graphics_rows() - 4 : SDL_SCANCODE_F3; }

/* Option rows run their function keys exactly as the shortcuts do. In the order of the sheet Arthur chose (en-jeu/02, way A):
 * Graphics, Misc, Optimisations. */
static RrhkOptionRows option_rows(void) {
    const RrhkMachine *m = rrhk.machine;
    RrhkOptionRows d; d.count = 0; d.part_now = RRHK_PART_GRAPHICS;
    static RrhkOptionRows own;              /* the machine's rows of both slots, before they are shared out among the parts */
    own.count = 0; own.part_now = RRHK_PART_MISC;
    if (m->option_rows) { m->option_rows(0, &own); m->option_rows(1, &own); }
    /* ---- Graphics ---- */
    if (m->gfx_option_count > 0) {
        /* D14's graphics page, now rows of this list (G2): the machine's options, the Filter (F3's looks, rrhk_step_look), the CRT
         * style and picture (D35); its Restore defaults closes the part */
        const int options = rrhk_graphics_rows() - 4;
        char line[80], name[80];
        for (int i = 0; i < options; ++i) {
            const RrhkGfxOption *option = &m->gfx_options[i];
            const int value = rrhk.gfx[i] >= 0 && rrhk.gfx[i] < option->count ? rrhk.gfx[i] : option->def;
            snprintf(line, sizeof line, "%s: %s", rr_tr(option->name), option->count > 0 ? rr_tr(option->values[value]) : "-");
            add_row(&d, RRHK_KEY_GFX_ROW + i, line);
            if (d.count) d.icons[d.count - 1] = rrhk_gfx_icon(option->name);
        }
        /* scanlines need two window pixels a row and 300 lines or fewer (RR_CRT_FINE_LINES): otherwise the filter does nothing,
         * and the row says so */
        bool inert = false;
        SDL_Renderer *renderer = window_renderer();
        if (renderer) {
            const SDL_Rect dst = rrhk_game_rect(renderer);
            const bool lines = rrhk.filter == RR_FILTER_SCANLINES || rrhk.filter == RR_FILTER_SCANLINES_LIGHT;
            inert = (lines && (dst.h < 2 * m->raster_height() || m->raster_height() > RR_CRT_FINE_LINES)) ||
                    (rrhk.filter == RR_FILTER_LCD && !rr_look_lcd_fits(&dst, m->visible_width(), m->visible_height()));
        }
        if (inert) snprintf(name, sizeof name, rr_tr("%s (not at this size)"), rrhk_filter_name(rrhk.filter));
        else snprintf(name, sizeof name, "%s", rrhk_filter_name(rrhk.filter));
        /* F3 walks these looks here too (15 December 2026): the row wears its key, as on every machine */
        hotkey_option_row(&d, RR_COMBO_LOOK, RRHK_KEY_GFX_ROW + options, RR_ICON_ROW_FILTER, "F3 Filter: %s", name);
        curved_row(&d);
        look_row(&d, rrhk_crt_shown(), RRHK_KEY_GFX_ROW + options + 1, "CRT style: %s", rrhk_crt_style_name(rrhk.crt_style));
        look_row(&d, rrhk_crt_shown(), RRHK_KEY_GFX_ROW + options + 2, "CRT picture: %s", rrhk_crt_picture_name(rrhk.crt_picture));
    } else {
        hotkey_option_row(&d, RR_COMBO_LOOK, SDL_SCANCODE_F3, -1, "F3 Filter: %s", rr_option_filter_name(rrhk.filter));
        curved_row(&d);
        /* D35: the looks' styles, kept per machine */
        look_row(&d, rrhk_crt_shown(), RRHK_KEY_CRT_STYLE, "CRT style: %s", rrhk_crt_style_name(rrhk.crt_style));
    }
    look_row(&d, rrhk_crt_shown(), RRHK_KEY_CRT_MASK, "CRT mask: %s", rrhk_crt_mask_name(rrhk.crt_mask));
    if (m->lcd_screen) look_row(&d, rrhk.filter == RR_FILTER_LCD, RRHK_KEY_LCD_STYLE, "LCD style: %s", rrhk_lcd_style_name(rrhk.lcd_style));
    hotkey_option_row(&d, RR_COMBO_MODE, SDL_SCANCODE_F4, -1, "F4 Display: %s", rr_option_mode_name(rrhk.fullscreen));
    /* D54 (Arthur, 6 December 2026): in full screen, the desktop's rate or the game's (a changed mode); one choice for this PC.
     * Named for what the player sees (Arthur, 7 December 2026, who looked for it in vain on Alex Kidd): borderless, or real. */
    /* An ON / OFF row (Arthur, 7 December 2026), with no note: it says what it does; OFF borderless, ON the game's rate are said
     * in CONTROLS and HOST_KIT D54. */
    if (!RRHK_NO_WINDOW) rrhk_option_row(&d, RRHK_KEY_SCREEN_RATE, "Real full screen: %s", rrhk_refresh_value());
    /* D65 (Arthur, 13 December 2026: « not a tile, in the options, the graphics part »): Enter opens the bar where the player sets the
     * size; no figure on the row (Arthur, the same day: « 125 % » read as a preset) */
    rrhk_option_row(&d, RRHK_KEY_FIT, "%s", rr_tr("Fit the picture..."));
    if (m->tv_width) {      /* D74: a console whose pixels were not square on a television */
        rrhk_option_row_icon(&d, RRHK_KEY_TV_SHAPE, RR_ICON_ROW_WIDESCREEN, "Picture shape: %s", rr_tr(rrhk.tv_shape ? "TV" : "Square pixels"));
        if (d.count && d.keys[d.count - 1] == RRHK_KEY_TV_SHAPE) d.note[d.count - 1] = "Wider or narrower, as on an old TV set.";
    }
    /* 1.7.6: on a machine whose games may draw a widescreen picture, this game's screen format */
    if (m->widescreen) rrhk_option_row_icon(&d, RRHK_KEY_WIDESCREEN, RR_ICON_ROW_WIDESCREEN, "Screen format: %s", rrhk.widescreen ? "16:9" : "4:3");
    if (!RRHK_NO_WINDOW) {   /* 1.7.7 (D30): Sync to display, kept for this machine */
        char value[48];
        rrhk_sync_value(value, sizeof value);
        rrhk_option_row(&d, RRHK_KEY_SYNC, "Sync to display: %s", value);
    }
    machine_rows(&d, &own, RRHK_PART_GRAPHICS);
    if (m->gfx_option_count > 0)
        rrhk_option_row_icon(&d, RRHK_KEY_GFX_ROW + rrhk_graphics_rows() - 1, RR_ICON_ROW_RESTORE, "%s", rr_tr("Restore graphics defaults"));
    /* ---- Misc ---- */
    d.part_now = RRHK_PART_MISC;
    /* D36, 3 December 2026 (Arthur): which settings this game uses; not in a session, which never reads a profile */
    if (rrhk_profile_switch_offered())
        rrhk_option_row_icon(&d, RRHK_KEY_PROFILE, RR_ICON_ROW_SLIDERS, "Settings: %s", rr_tr(rrhk_profile_switch_on() ? "This game" : "Shared"));
    if (rrhk_drawn_pad) rrhk_option_row(&d, RRHK_KEY_TOUCH_STICK, "Touch pad: %s", rr_tr(rrhk_touch_ways_name()));
    rrhk_option_row(&d, SDL_SCANCODE_F7, "F7 Language: %s", rr_language_name(rrhk.language));
    hotkey_option_row(&d, RR_COMBO_FIRE, SDL_SCANCODE_F6, -1, "F6 Autofire: %s", rr_tr(rrhk.autofire ? "ON" : "OFF"));
    machine_rows(&d, &own, RRHK_PART_MISC);
    /* The shared Vibration row, on a machine that vibrates (1.7.0): [Manettes] rumble. */
    if (m->rumble) rrhk_option_row(&d, RRHK_KEY_RUMBLE, "Vibration: %s", rr_tr(rrhk.rumble ? "ON" : "OFF"));
    RrOptionRows shared; shared.count = 0;
    rr_option_shared_rows(&shared);
    shared_row(&d, &shared, SDL_SCANCODE_M);
    shared_row(&d, &shared, RR_ROW_VOLUME);
    shared_row(&d, &shared, RR_ROW_AUDIO);
    shared_row(&d, &shared, RR_ROW_DEVICE);
    shared_row(&d, &shared, RR_ROW_FKEYS);
    for (int i = 0; i < shared.count; ++i)      /* review N7: a shared row added later, not placed above, is never lost */
        if (shared.keys[i] != SDL_SCANCODE_M && shared.keys[i] != RR_ROW_VOLUME && shared.keys[i] != RR_ROW_AUDIO &&
            shared.keys[i] != RR_ROW_DEVICE && shared.keys[i] != RR_ROW_FKEYS) add_row(&d, shared.keys[i], shared.text[i]);
    /* D61 (Arthur, 7 December 2026): the light of a pad that has one (DualShock 4, DualSense), on every machine; this PC's choice.
     * Near the end of Misc, after the sound's rows (Arthur's look at Alex Kidd's page, the same day); no note (the same day: the
     * colour kept after the game and Bluetooth's full mode are said in CONTROLS and HOST_KIT D61). */
    rrhk_option_row(&d, RRHK_KEY_PAD_LIGHT, "Pad light: %s", rrhk_pad_light_value());
    /* 1.7.4: the plates of the first seconds (F1, F2, Esc, the gamepad's combinations, a computer's keyboard) may be turned off. */
    rrhk_option_row(&d, RRHK_KEY_START_HELP, "Start-up reminders: %s", rr_tr(rrhk_start_help() ? "ON" : "OFF"));
    /* 1.9.0: in a session, the plate that names who holds the controls in turns may be hidden ([Interface] turn_badge). */
    if (rrhk_session_active()) rrhk_option_row(&d, RRHK_KEY_TURN_BADGE, "Turn badge: %s", rr_tr(rrhk_turn_badge() ? "ON" : "OFF"));
    /* D38: this game's last session, written when it closes and loaded when it starts; absent where the machine does not offer
     * it, in a match and in the converter's own runs. */
    if (rrhk_resume_offered()) rrhk_option_row_icon(&d, RRHK_KEY_RESUME, RR_ICON_ROW_SAVE, "Resume last session: %s", rr_tr(rrhk_resume_on() ? "ON" : "OFF"));
    /* D53: Rewind, where the machine proved it (never in a match, nor in the converter's runs): Off, 30 s, 1 min */
    if (rrhk_rewind_offered()) rrhk_option_row_icon(&d, RRHK_KEY_REWIND, RR_ICON_ROW_RESTART, "Rewind: %s", rrhk_rewind_value());
    /* ---- Optimisations ---- */
    d.part_now = RRHK_PART_OPTIMISATIONS;
    /* G10: the machine's exact paths instead of its shortcuts, where it can select them; the unlocks stay rows of their own */
    if (m->precision) {
        rrhk_option_row_run(&d, RRHK_KEY_PRECISION, RR_ICON_ROW_SPEED, "Precision mode: %s", rr_tr(m->precision(-1) ? "ON" : "OFF"));
        if (d.count && d.keys[d.count - 1] == RRHK_KEY_PRECISION) d.note[d.count - 1] = m->precision_note ? m->precision_note : "Everything exact, without the shortcuts.";
    }
    machine_rows(&d, &own, RRHK_PART_OPTIMISATIONS);
    hotkey_option_row(&d, RR_COMBO_MAX, SDL_SCANCODE_GRAVE, -1, "` Max speed: %s", rr_tr(rrhk.max_speed ? "ON" : "OFF"));
    if (d.count && d.keys[d.count - 1] == SDL_SCANCODE_GRAVE) d.run[d.count - 1] = true;   /* the pace is the session's */
    if (rrhk_hints_kept()) rrhk_option_row(&d, SDL_SCANCODE_F12, "%s", rr_tr(rr_feedback_label()));      /* no row on a machine that records nothing */
    /* 1.9.0: quitting is the F2 menu's last tile (the one "Quit? No / Yes"), no longer a row of this page (1.7.6 to 1.8.0). */
    return d;
}

bool rrhk_option_key_run(int key) {
    if (!key) return false;
    RrhkOptionRows all = option_rows();
    for (int i = 0; i < all.count; ++i) if (all.keys[i] == key && all.run[i]) return true;
    return false;
}
int rrhk_option_count(void) { RrhkOptionRows all = option_rows(); return all.count; }
int rrhk_option_index(int key) {
    RrhkOptionRows all = option_rows();
    for (int i = 0; i < all.count; ++i) if (all.keys[i] == key) return i;
    return -1;
}
const char *rrhk_option_note(int row) {   /* the note under a row, NULL: none (a self-test reads the Precision row's) */
    RrhkOptionRows all = option_rows();
    return row >= 0 && row < all.count ? all.note[row] : NULL;
}
int rrhk_option_key(int row) {
    RrhkOptionRows all = option_rows();
    return row >= 0 && row < all.count ? all.keys[row] : 0;
}
const char *rrhk_option_text(int row) {
    static char text[80];
    RrhkOptionRows all = option_rows();
    snprintf(text, sizeof text, "%s", row >= 0 && row < all.count ? all.text[row] : "");
    return text;
}
bool rrhk_option_idle(int row) {
    RrhkOptionRows all = option_rows();
    return row >= 0 && row < all.count && all.idle[row];
}
int rrhk_option_part(int row) {
    RrhkOptionRows all = option_rows();
    return row >= 0 && row < all.count ? all.part[row] : -1;
}
void rrhk_option_select(int row) { rr_options.row = row; rr_options.status[0] = 0; }
/* The selection on a row that can have it. True: F3 (or the settings switched) had left it on an idle one, it is on Filter now. */
static bool option_settle(const RrhkOptionRows *all) {
    if (rr_options.row < 0 || rr_options.row >= all->count) rr_options.row = 0;
    if (!all->count || !all->idle[rr_options.row]) return false;
    const int filter = filter_row_key();
    for (int i = 0; i < all->count; ++i) if (all->keys[i] == filter) rr_options.row = i;
    return true;
}
static void option_move(const RrhkOptionRows *all, int step) {
    int row = rr_options.row;
    do row = (row + all->count + step) % all->count; while (all->idle[row] && row != rr_options.row);
    rr_options.row = row;
}

/* The list's lines: each part's title (before its first row), each row, a row's note under it. */
enum { LINE_TITLE, LINE_ROW, LINE_NOTE };
typedef struct { unsigned char kind; unsigned char part; short row; } OptionLine;
static int option_lines(const RrhkOptionRows *all, OptionLine *lines) {
    int n = 0, part = -1;
    for (int i = 0; i < all->count; ++i) {
        if (all->part[i] != part) { part = all->part[i]; lines[n++] = (OptionLine){LINE_TITLE, (unsigned char)part, (short)i}; }
        lines[n++] = (OptionLine){LINE_ROW, (unsigned char)part, (short)i};
        if (all->note[i]) lines[n++] = (OptionLine){LINE_NOTE, (unsigned char)part, (short)i};
    }
    return n;
}
#define OPTION_LINES (RRHK_OPTION_ROWS * 2 + RRHK_PARTS)
enum { OPTION_SHOWN = 13 };      /* from RRHK_TITLE_BODY, thirteen lines of ten units end above the hint line */
/* The first line shown: it moves only when the selected row (with its part's title just above it, and its notes) would leave. */
static int option_first;
static int option_scroll_in(const RrhkOptionRows *all, const OptionLine *lines, int n) {
    option_settle(all);
    int at = 0;
    while (at < n && !(lines[at].kind == LINE_ROW && lines[at].row == rr_options.row)) ++at;
    const int top = at > 0 && lines[at - 1].kind == LINE_TITLE ? at - 1 : at;
    int bottom = at;
    while (bottom + 1 < n && lines[bottom + 1].kind == LINE_NOTE) ++bottom;
    if (n <= OPTION_SHOWN) return option_first = 0;
    if (top < option_first) option_first = top;
    if (bottom >= option_first + OPTION_SHOWN) option_first = bottom - OPTION_SHOWN + 1;
    if (option_first > n - OPTION_SHOWN) option_first = n - OPTION_SHOWN;
    if (option_first < 0) option_first = 0;
    return option_first;
}
int rrhk_option_scroll(void) {
    RrhkOptionRows all = option_rows();
    OptionLine lines[OPTION_LINES];
    return option_scroll_in(&all, lines, option_lines(&all, lines));
}
int rrhk_option_selected(void) { const RrhkOptionRows all = option_rows(); option_settle(&all); return rr_options.row; }
int rrhk_option_selected_key(void) {        /* the key the selected row stands for (a self-test finds a row by it) */
    const RrhkOptionRows all = option_rows();
    option_settle(&all);
    return rr_options.row >= 0 && rr_options.row < all.count ? all.keys[rr_options.row] : 0;
}

/* Up and Down move over the whole list, past the idle rows; Enter, A, + and = change the row to its next value, - to the one before.
 * The graphics rows (D57) change here; the shared rows (game_options.h) too; the others return their key, which the loop runs as the shortcut.
 * -1: the event was used; 0: the loop keeps it (Left/Right turn the ring, Esc and B close, the function keys). */
int rrhk_option_page_event(RrhkRun *run, const SDL_Event *event) {
    RrhkOptionRows all = option_rows();
    if (all.count <= 0) return 0;
    const bool moved = option_settle(&all);
    const int key = event->type == SDL_KEYDOWN && !event->key.repeat ? event->key.keysym.scancode : 0;
    const int button = event->type == SDL_CONTROLLERBUTTONDOWN ? event->cbutton.button : -1;
    if (key == SDL_SCANCODE_UP || button == SDL_CONTROLLER_BUTTON_DPAD_UP) { option_move(&all, -1); return -1; }
    if (key == SDL_SCANCODE_DOWN || button == SDL_CONTROLLER_BUTTON_DPAD_DOWN) { option_move(&all, 1); return -1; }
    const bool back = key == SDL_SCANCODE_MINUS || key == SDL_SCANCODE_KP_MINUS;
    const bool next = key == SDL_SCANCODE_RETURN || key == SDL_SCANCODE_KP_ENTER || key == SDL_SCANCODE_EQUALS ||
                      key == SDL_SCANCODE_KP_PLUS || button == SDL_CONTROLLER_BUTTON_A;
    if (!back && !next) return 0;
    if (moved) return -1;       /* pressed on the row the look just greyed: nothing, and never on the one the player has not seen chosen */
    const int row = rr_options.row, own = all.keys[row];
    rr_options.status[0] = 0; rrhk.status[0] = 0; rrhk.status_until = 0;   /* what the row says next is the list's (0: until the next change) */
    if (own >= RRHK_KEY_GFX_ROW && own < RRHK_KEY_GFX_ROW + RRHK_MAX_GFX_OPTIONS + 4) {
        rrhk_graphics_row(run, own - RRHK_KEY_GFX_ROW, back);
        return -1;
    }
    if (own == RRHK_KEY_PRECISION) {
        const RrhkMachine *m = rrhk.machine;
        /* It changes the run: in a match the host's value is every seat's (rrhk_session.inc, « precision=0|1 »). A guest's row says
         * so; the host's press is kept as alone, and the session's option check then starts the match again for everyone. */
        if (rrhk_session_on && rrhk_session_guest()) rrhk_notice(rr_tr("Set by the host in multiplayer"), 1800);
        else if (m->precision) rrhk_notice(rr_tr(m->precision(!m->precision(-1)) ? "Precision mode ON" : "Precision mode OFF"), 1800);
        return -1;
    }
    /* the shared rows and the function keys, as game_options.h runs them: that row alone, pressed with Enter or - */
    RrOptionRows one;
    one.count = 1; one.keys[0] = own; one.icons[0] = -1;
    snprintf(one.text[0], sizeof one.text[0], "%s", all.text[row]);
    SDL_Event press;
    SDL_zero(press);
    press.type = SDL_KEYDOWN; press.key.state = SDL_PRESSED;
    press.key.keysym.scancode = back ? SDL_SCANCODE_MINUS : SDL_SCANCODE_RETURN;
    rr_options.row = 0;
    const int chosen = rr_option_page_event(&press, &one);
    rr_options.row = row;
    return chosen;
}

/* G4: a row's text says the function first, its shortcut key at the end in a key cap: « Filter: Sharp pixels [F3] ». The rows keep
 * their catalogue form, « F3 Filter: %s », « M Sound: %s », « ` Max speed: %s », and on a computer « Ctrl+F3 Filter: %s » (R26): a
 * first word that is a function key, M or `, after any modifiers (« Ctrl+ », « Ctrl+Umschalt+ »), becomes the cap, if it is no
 * longer than RRHK_HELP_CAP_MAX. */
const char *rrhk_row_key(const char *text, RrhkHelpCap cap) {
    size_t n = 0, key = 0;
    while (text[n] && text[n] != ' ') ++n;
    for (size_t i = 0; i < n; ++i) if (text[i] == '+') key = i + 1;       /* the key after the last modifier */
    const size_t k = n - key;
    bool function = k >= 2 && k <= 3 && text[key] == 'F';
    for (size_t i = key + 1; function && i < n; ++i) if (text[i] < '0' || text[i] > '9') function = false;
    const bool single = k == 1 && (text[key] == 'M' || text[key] == '`');
    cap[0] = 0;
    if (!text[n] || n > RRHK_HELP_CAP_MAX || !(function || single)) return text;
    memcpy(cap, text, n); cap[n] = 0;
    return text + n + 1;
}
static const char *const part_names[RRHK_PARTS] = {"Graphics", "Misc", "Optimisations"};
/* Drawn faded, the panel's colour over them: the rows of a look not shown (idle), and in multiplayer the rows the host sets on a guest (the
 * selected one included):
 * they show the host's value. The host changes them (session ABI 9: the match then starts again for everyone with the new
 * value); only the pace (` Max speed) stays the session's, faded on every seat. */
static bool faded(const RrhkOptionRows *all, int row) {
    return all->idle[row] || (rrhk_session_on && all->run[row] && (rrhk_session_guest() || all->keys[row] == SDL_SCANCODE_GRAVE));
}
/* NEW-A (6 December 2026): the hint line as the list drew it last, for the self-test. */
static char hint_shown[120];
const char *rrhk_option_hint_shown(void) { return hint_shown; }
static bool option_footer_one;       /* the last drawing put the footer's hints on one line (the checks read it) */
bool rrhk_option_footer_one(void) { return option_footer_one; }
/* The footer on one line, in this language: the three with the arrows written « </> » (the word Left/Right is what made the line
 * too long in four of the five languages); a computer's row hint is its own, longer one (always two lines so far). */
void rrhk_option_footer_text(bool computer, char *out, size_t size) {
    if (computer) snprintf(out, size, "%s | %s", rr_tr("Ctrl+F1-F12: Retro-Recomp shortcuts"), rr_tr("Left/Right: page | Esc: close"));
    else snprintf(out, size, "%s", rr_tr("Enter / A: change | </>: page | Esc: close"));
}
bool rrhk_option_footer_fits(const char *text) { return rr_menu_hints_width(text) <= 228; }    /* measured as drawn */
/* A way into the list that clears nothing itself (a computer's Ctrl+Alt+O): a notice the game showed before is not the list's. */
void rrhk_option_list_opened(void) { rrhk.status[0] = 0; rrhk.status_until = 0; }
void rrhk_option_page_draw(SDL_Renderer *renderer) {
    bool hint_drawn = false;
    rr_options.renderer = window_renderer();      /* game_options.h's own mouse reading: the window's, never a check's */
    RrhkOptionRows all = option_rows();
    OptionLine lines[OPTION_LINES];
    const int n = option_lines(&all, lines), first = option_scroll_in(&all, lines, n);
    RrhkMenuCtx c = {renderer, 0, 0, 0};
    rr_menu_panel_layout(renderer, RRHK_PANEL_PERCENT, &c.ox, &c.oy, &c.unit);
    rr_menu_begin_panel(renderer, c.ox, c.oy, c.unit);
    rrhk_menu_title(&c, rr_tr("Options"));
    for (int i = first; i < n && i < first + OPTION_SHOWN; ++i) {
        const int y = RRHK_TITLE_BODY + (i - first) * RR_MENU_LINE;
        const OptionLine *line = &lines[i];
        if (line->kind == LINE_TITLE) {      /* GRAPHICS, MISC, OPTIMISATIONS: the part's name and a rule after it */
            rrhk_menu_part_title(&c, y, rr_tr(part_names[line->part]));
            continue;
        }
        if (line->kind == LINE_NOTE) {
            rr_menu_text_fit(renderer, c.ox, c.oy, c.unit, 32, y, 210, all.note[line->row], RR_MENU_HINT);
            continue;
        }
        const int row = line->row;
        const bool lit = row == rr_options.row;
        if (!all.idle[row]) rr_menu_hot(c.ox, c.oy, c.unit, 12, y, 232, RR_MENU_LINE, &rr_options.row, row, SDL_SCANCODE_RETURN);
        if (lit) {
            rr_menu_box(renderer, c.ox, c.oy, c.unit, 12, y, 232, RR_MENU_LINE, RR_MENU_SELECT, 255);
            rr_menu_text(renderer, c.ox, c.oy, c.unit, 14, y, ">", RR_MENU_ACCENT);
        }
        rrhk_draw_icon(renderer, c.ox, c.oy, c.unit, 20, y, all.icons[row] >= 0 ? all.icons[row] : rrhk_option_icon(all.keys[row]), NULL);
        RrhkHelpCap cap;
        const char *text = rrhk_row_key(all.text[row], cap);
        char key[40];
        snprintf(key, sizeof key, "%s", cap);
        if (cap[0] && (all.keys[row] == SDL_SCANCODE_M || all.keys[row] == SDL_SCANCODE_GRAVE)) rrhk_kit_row_cap(all.keys[row], key, sizeof key);
        if (rr_menu_touch()) key[0] = 0;
        const int cap_w = rr_menu_keycap_width(key), room = 210 - (cap_w ? cap_w + 3 : 0);
        int width = rr_menu_text_width(text); if (width > room) width = room;
        rr_menu_text_plain(renderer, c.ox, c.oy, c.unit, 32, y, room, text, RR_MENU_GOLD);
        if (cap_w) rr_menu_keycap(renderer, c.ox, c.oy, c.unit, 35 + width, y, key);
        if (faded(&all, row)) {
            SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
            rr_menu_box(renderer, c.ox, c.oy, c.unit, 12, y, 232, RR_MENU_LINE, RR_MENU_PANEL_RGB, 160);
        }
    }
    /* the arrows at the right edge: more lines above or below */
    rr_menu_scroll_marks(renderer, c.ox, c.oy, c.unit, RRHK_TITLE_BODY, RRHK_TITLE_BODY + (OPTION_SHOWN - 1) * RR_MENU_LINE, first > 0,
                         first + OPTION_SHOWN < n);
    const bool computer = all.keys[rr_options.row] == RR_ROW_FKEYS;
    if (rr_options.status[0]) rr_menu_text(renderer, c.ox, c.oy, c.unit, 14, RR_MENU_HINT_LINE, rr_options.status, RR_MENU_GOLD);
    /* review S3: what a row said (a 3D machine's graphics note, « Config unavailable », Precision's notice): the notices are not drawn
     * over a menu, so the list shows it: a notice while it lasts (status_until), a message written as it is (no time: the list cleared
     * status_until to 0 when it opened and at each change) until the next change. A notice of the game from before the list opened
     * (a computer's « Mouse captured ») never shows there: every way in clears it (the tiles, the ring and F3 already did; a computer's
     * Ctrl+Alt+O calls rrhk_option_list_opened). */
    else if (rrhk.status[0] && (!rrhk.status_until || SDL_GetTicks64() < rrhk.status_until)) {
        rr_menu_text(renderer, c.ox, c.oy, c.unit, 14, RR_MENU_HINT_LINE, rrhk.status, RR_MENU_GOLD);
        snprintf(hint_shown, sizeof hint_shown, "%s", rrhk.status);
        hint_drawn = true;
    }
    /* The footer (Arthur, 7 December 2026: « two lines for nothing »): the row's hint and the page's on one line, the last, when the
     * three fit in its 228 units in this language (measured as drawn); else on two lines as before. The line above keeps the notices. */
    const char *hint = rr_tr(computer ? "Ctrl+F1-F12: Retro-Recomp shortcuts" : "Enter / A: change");
    const char *page = rr_tr("Left/Right: page | Esc: close");
    /* The same footer whether a notice or a row's hint stands on the line above or not (review c, 7 December 2026): the last
     * line never changes under the player's eyes. */
    char both[200];
    rrhk_option_footer_text(computer, both, sizeof both);
    option_footer_one = rrhk_option_footer_fits(both);
    if (!rr_options.status[0] && !hint_drawn) {
        if (!option_footer_one) rr_menu_hints(renderer, c.ox, c.oy, c.unit, 14, RR_MENU_HINT_LINE, 228, hint, RR_MENU_HINT);
        snprintf(hint_shown, sizeof hint_shown, "%s", hint);
    } else if (rr_options.status[0]) snprintf(hint_shown, sizeof hint_shown, "%s", rr_options.status);
    rr_menu_hints(renderer, c.ox, c.oy, c.unit, 14, rr_menu_last_line(), 228, option_footer_one ? both : page, RR_MENU_HINT);
    rr_menu_end(renderer);
}

/* A gamepad combination is captured from the selected player's own pad, like a button binding (divergence 3): a
 * player without a pad waits, and the page says so (rrhk_menu_draw). */
void rrhk_combo_start(int index, bool gamepad) {
    rr_options.host_player = rrhk.player;
    rr_combo_start(index, gamepad);
    rrhk_options_notice();
    if (!gamepad) return;
    SDL_GameController *pad = rrhk.pads[rrhk.player];
    rr_options.capture_guard = 1;
    rr_options.capture_from = pad ? SDL_JoystickInstanceID(SDL_GameControllerGetJoystick(pad)) : -1;
}
void rrhk_action_combo_start(int action) { rrhk_combo_start(RR_COMBO_HOST + action, true); }
unsigned rrhk_combo_buttons(void) {
    unsigned used = 0;
    for (int c = 0; c < RR_COMBO_ROWS; ++c) used |= (unsigned)rr_options.combo[c].pad;
    return used;
}
bool rrhk_action_combo_here(int action) { return rrhk_combo_capturing(RR_COMBO_HOST + action, true); }
bool rrhk_combo_capturing_pad(void) { return rr_options.capture && rr_options.capture % 2 == 0; }
bool rrhk_combo_capturing(int index, bool gamepad) { return rr_options.capture == rr_combo_id(index, gamepad); }
bool rrhk_combo_set(int index, bool gamepad) { return rr_combo_set(index, gamepad); }
/* 1.7.5: the one trigger reading (game_options.h), for the shell's own (game rows, speed controls). */
bool rrhk_trigger_step(bool down, int value) { return rr_trigger_step(down, value); }
unsigned rrhk_combo_triggers(int index) {
    const Uint32 pad = (Uint32)rr_options.combo[index].pad;
    return ((pad & RR_PAD_R2) ? 1u : 0u) | ((pad & RR_PAD_L2) ? 2u : 0u);
}
void rrhk_combo_clear(int index, bool gamepad) { rr_combo_clear(index, gamepad); }
void rrhk_combo_default(int index, bool gamepad) { rr_combo_default(index, gamepad); rrhk_options_notice(); }   /* one row's defaults */
/* 1.7.6: the combination's row has the page's own footer (Enter, Delete): not a fixed key, no capture under way. */
bool rrhk_combo_plain(int index, bool gamepad) { return !rr_options.capture && !rr_options.move_to && !rr_combo_fixed(index, gamepad); }
bool rrhk_combo_fixed(int index, bool gamepad) { return index >= 0 && index < RR_COMBO_ROWS && rr_combo_fixed(index, gamepad); }   /* drawn greyed */
bool rrhk_combo_moving(void) { return rr_options.move_to != 0; }      /* « move it here? » waits for its answer */
/* 1.7.6: Restore defaults on player 1's page: every combination of that page as a first start gives it (no keys; the pad's
 * defaults), written as such. */
void rrhk_combo_restore(bool gamepad) {
    for (int c = 0; c < RR_COMBO_ROWS; ++c) {
        if (rr_combo_fixed(c, gamepad)) continue;
        if (c == RR_COMBO_REWIND && !rrhk_rewind_offered()) continue;     /* D53: no rewind_pad written where it is not offered */
        if (c == RR_COMBO_SWAP && !rrhk.machine->swap) continue;          /* the same */
        RrCombo *combo = &rr_options.combo[c];
        if (!gamepad) {
            const wchar_t *const *entries = rr_combo_info[c].keys;
            const int *keys = rr_options.key_default[c];
            if (c == RR_COMBO_FRAME) {
                /* Frame's default is the machine's as it acts now (M9): its entries go, so that it follows the F keys option (second
                 * review N4: a written Ctrl+F4 became a « moved » Frame once the F keys went back to the computer) */
                bool gone = rr_options.file[0] && rrhk_write_ready();
                for (int i = 0; i < 3 && gone; ++i) gone = rr_ini_erase(rr_options.section, entries[i], rr_options.file);
                if (gone) memcpy(combo->key, keys, sizeof combo->key);
                continue;
            }
            if (rr_options_store(entries[0], keys[0]) && rr_options_store(entries[1], keys[1]) && rr_options_store(entries[2], keys[2]))
                memcpy(combo->key, keys, sizeof combo->key);
        } else if (rr_options_store(rr_combo_info[c].pad, (int)rr_combo_info[c].pad_default)) combo->pad = (int)rr_combo_info[c].pad_default;
    }
    rr_options.status[0] = 0;
}
void rrhk_combo_value(char *out, size_t size, int index, bool gamepad) { rr_combo_value(out, size, index, gamepad); }
const char *rrhk_combo_label(int index) { return rr_combo_label(index); }
const char *rrhk_combo_hint(int index, bool gamepad) { return rr_combo_hint(index, gamepad); }
const char *rrhk_filter_name(int filter) { return rr_option_filter_name(filter); }
/* D35: the stored ids (scanlines.h): CRT 0 soft, 1 sharp, 2 arcade, 3 light; LCD 0 real screen, 1 grid */
const char *rrhk_crt_style_name(int style) {
    static const char *const names[RR_CRT_STYLES] = {"Soft", "Sharp", "Arcade", "Light", "Hyllian"};
    return rr_tr(names[style >= 0 && style < RR_CRT_STYLES ? style : 0]);
}
const char *rrhk_crt_picture_name(int picture) {
    static const char *const names[RRHK_CRT_PICTURES] = {"Internal resolution", "Console resolution"};
    return rr_tr(names[picture >= 0 && picture < RRHK_CRT_PICTURES ? picture : 0]);
}
const char *rrhk_crt_mask_name(int mask) {
    static const char *const names[RR_CRT_MASKS] = {"Screen pixels", "Game pixels"};
    return rr_tr(names[mask >= 0 && mask < RR_CRT_MASKS ? mask : 0]);
}
const char *rrhk_lcd_style_name(int style) {
    static const char *const names[RR_LCD_STYLES] = {"Real screen", "Grid", "Soft screen", "SameBoy", "Authentic GBC"};
    return rr_tr(names[style >= 0 && style < RR_LCD_STYLES ? style : 0]);
}
const char *rrhk_display_name(int mode) { return rr_option_mode_name(mode); }
void rrhk_menu_page_header(const RrhkMenuCtx *ctx, const char *title) {
    rr_menu_page_header(ctx->renderer, ctx->ox, ctx->oy, ctx->unit, title, rrhk_pages_index(), rrhk_pages_count());
}

#ifdef __clang__
#pragma clang attribute pop
#endif
