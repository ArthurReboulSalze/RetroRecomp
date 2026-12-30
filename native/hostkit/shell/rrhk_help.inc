/* The F1 page (docs/HOST_KIT.md D66, Arthur, 14 December 2026), included by rrhk_menu.c.
 *
 * One list of rows, gathered at each drawing from the one place each fact lives in: the kit's own keys here, the player's bindings and
 * combinations as they are now, and what a machine adds by its `help_rows` (a key of its own, a mouse, a note). Nothing is written
 * twice, and a machine that declares nothing has a correct page. Four sections: the function keys (the first screen, whole), the machine,
 * the gamepad, this game. The page scrolls by whole rows; the tabs at its top name the sections and light up as it scrolls (Arthur,
 * 15 December 2026: no jump to a section, Left and Right turn the F2 ring as on every page). The gamepad section holds the combinations
 * alone; « This game » the keyboard's keys: the pad's own buttons are on the controls page already (the same day: « ça sert à rien »).
 *
 * Every text is measured, never squeezed: a row wider than the panel goes on a second line (help_place). */
enum { HELP_KEYS, HELP_SECTIONS = RRHK_HELP_GAME + 1 };
enum { HELP_ROW_TITLE, HELP_ROW_FKEYS, HELP_ROW_OTHERS, HELP_ROW_KEY, HELP_ROW_HEAD, HELP_ROW_CONTROL, HELP_ROW_NOTE };
enum { HELP_ROWS_MAX = 128, HELP_OWN_MAX = 64, HELP_LEFT = 14, HELP_WIDTH = 226, HELP_SECOND = 128, HELP_COLUMN = 112,
       HELP_TABS_Y = 29, HELP_BODY = 43, HELP_BODY_END = 163, HELP_MORE_Y = 164, HELP_FOOT_Y = 175, HELP_CAP_GAP = 3 };
typedef struct {
    int kind, section;
    RrhkHelpRow left, right;       /* the second one: the other function key, or a control's button (its `cap`) */
    int y, height, at, at2;        /* placed: the top from the body's, the x of the text or of the two columns */
    bool broken;                   /* the text (a control: its caps) on a line of its own under the first */
} HelpLine;
struct RrhkHelp {
    HelpLine line[HELP_ROWS_MAX];
    int count;
    RrhkHelpRow fkey[12], other[4];
    int others;
    RrhkHelpRow own[HELP_OWN_MAX]; /* the machine's and the kit's rows of the three sections, in the order they come */
    int owns;
};
static struct RrhkHelp help;
static int help_first, help_signature;     /* the first line shown */
static int help_squeezed;
static char help_squeezed_text[160];

static void help_measure(const char *text, int width, int room) {
    if (width <= room) return;
    if (getenv("RR_HELP_FITS")) fprintf(stderr, "[help] wider than its place: %s (%d of %d)\n", text, width, room);
    if (!help_squeezed++) snprintf(help_squeezed_text, sizeof help_squeezed_text, "%s (%d of %d)", text, width, room);
}
int rrhk_help_overflow(char *first, size_t size) {
    if (first && size) snprintf(first, size, "%s", help_squeezed ? help_squeezed_text : "");
    return help_squeezed;
}

/* ---- the name of a key ---- */
/* A key as this keyboard prints it, in the player's language: « Left Shift », « Keypad 8 » (the F2 page of controls names it the same). */
const char *rrhk_key_label(SDL_Scancode key) {
    static char label[48];
    const char *name = key == SDL_SCANCODE_RETURN ? "Enter" : rr_keyboard_name(key);
    if (!strcmp(name, "Keypad Enter")) snprintf(label, sizeof label, rr_tr("Keypad %s"), rr_tr("Enter"));
    else if (!strncmp(name, "Keypad ", 7)) snprintf(label, sizeof label, rr_tr("Keypad %s"), name + 7);
    else snprintf(label, sizeof label, "%s", rr_tr(name));
    return label;
}
/* `key` as this keyboard prints it, with what is held with it; `how`: RRHK_HELP_SHIFT, _CTRL, _ALT, _LETTER (an SDL keycode: a shortcut
 * the machine reads by its letter, wherever the layout puts it). */
static void help_key_name(char *out, size_t size, int key, int how) {
    char ascii[32];
    const char *name = how & RRHK_HELP_LETTER ? SDL_GetKeyName((SDL_Keycode)key) : rrhk_key_label((SDL_Scancode)key);
    rr_menu_ascii_text(name, ascii, sizeof ascii);
    if (!ascii[0]) snprintf(ascii, sizeof ascii, "?");
    snprintf(out, size, "%s%s%s%s", how & RRHK_HELP_CTRL ? "Ctrl+" : "", how & RRHK_HELP_ALT ? "Alt+" : "",
             how & RRHK_HELP_SHIFT ? rr_tr("Shift+") : "", ascii);
}
/* A Retro-Recomp function key: under Ctrl while a computer has the plain ones (R26); F11 (Pause) and F12 (the menu) stay. */
static int help_fkey_how(int number) { return rrhk_fkeys_guest() && number <= 10 ? RRHK_HELP_CTRL : 0; }

/* ---- declaring ---- */
static RrhkHelpRow *help_own_row(RrhkHelp *h, int section, const char *text) {
    if (h->owns >= HELP_OWN_MAX) return NULL;
    RrhkHelpRow *row = &h->own[h->owns++];
    memset(row, 0, sizeof *row);
    row->section = section > HELP_KEYS && section < HELP_SECTIONS ? section : RRHK_HELP_MACHINE;
    rr_menu_ascii_text(rr_tr(text ? text : ""), row->text, sizeof row->text);
    return row;
}
static void help_held(RrhkHelpRow *row, int how) {      /* « Rewind (hold) » */
    if (!(how & RRHK_HELP_HELD)) return;
    const size_t used = strlen(row->text);
    snprintf(row->text + used, sizeof row->text - used, " %s", rr_tr("(hold)"));
}
void rrhk_help_key(RrhkHelp *h, int section, int key, int how, const char *text) {
    if (!key) return;
    RrhkHelpRow *row = help_own_row(h, section, text);
    if (!row) return;
    row->key = key; row->how = how;
    help_key_name(row->cap, sizeof row->cap, key, how);
    help_held(row, how);
}
void rrhk_help_input(RrhkHelp *h, int section, const char *cap, const char *text) {
    RrhkHelpRow *row = help_own_row(h, section, text);
    if (row) rr_menu_ascii_text(rr_tr(cap), row->cap, sizeof row->cap);
}
void rrhk_help_note(RrhkHelp *h, int section, const char *text) { help_own_row(h, section, text); }
void rrhk_help_fkey(RrhkHelp *h, int number, int how, const char *text, const char *state) {
    if (number < 1 || number > 12) return;
    RrhkHelpRow *row = &h->fkey[number - 1];
    memset(row, 0, sizeof *row);
    row->section = HELP_KEYS; row->key = SDL_SCANCODE_F1 + number - 1;
    row->how = help_fkey_how(number) | (how & RRHK_HELP_HELD);
    help_key_name(row->cap, sizeof row->cap, row->key, row->how);
    if (!text) return;             /* it does nothing on this machine: drawn dim, without a text */
    rr_menu_ascii_text(rr_tr(text), row->text, sizeof row->text);
    const int room = HELP_COLUMN - rr_menu_keycap_width(row->cap) - HELP_CAP_GAP;
    char longer[96], value[48];
    if (state) {                   /* « Autofire: OFF », where both fit; the name alone otherwise */
        rr_menu_ascii_text(rr_tr(state), value, sizeof value);
        snprintf(longer, sizeof longer, "%s%s%s", row->text, rr_language_get() == 1 ? " : " : ": ", value);
    } else if (how & RRHK_HELP_HELD) snprintf(longer, sizeof longer, "%s %s", row->text, rr_tr("(hold)"));
    else return;
    if (rr_menu_text_width(longer) <= room) snprintf(row->text, sizeof row->text, "%s", longer);
}
static void help_other(RrhkHelp *h, int key, int how, const char *text) {
    if (h->others >= (int)(sizeof h->other / sizeof h->other[0])) return;
    RrhkHelpRow *row = &h->other[h->others++];
    memset(row, 0, sizeof *row);
    row->section = HELP_KEYS; row->key = key; row->how = how;
    help_key_name(row->cap, sizeof row->cap, key, how);
    rr_menu_ascii_text(rr_tr(text), row->text, sizeof row->text);
}

/* ---- what the kit itself answers to ---- */
static const char *help_look(void) {       /* the look's family, short */
    switch (rrhk.filter) {
    case RR_FILTER_CRT_FLAT: case RR_FILTER_CRT_CURVED: return "CRT";
    case RR_FILTER_LCD: return "LCD";
    case 0: return "Sharp";
    case 1: return "xBR";
    case 2: return "Scale2x";
    default: return "Scanlines";
    }
}
/* Does this game record fallback hints? Several machines never start the recorder (docs/RUNTIME_FEEDBACK.md), and F12 changes nothing there:
 * asked of the recorder itself, whose switch moves only when it runs. */
bool rrhk_hints_kept(void) {
    static bool kept;
    if (!kept) { const int once = rr_feedback_toggle(); kept = rr_feedback_toggle() != once; }
    return kept;
}
/* The keyboard plays the game's controls: always on a console; on a computer not while it has the whole keyboard (Ctrl+Alt+K), when the
 * kit's own keys and the pad's speed controls rest too (sound_keys_open, rrhk_events.c). Its adapter also answers no while Ctrl and Alt
 * are held: the last answer before them, so that the page does not change under a player who tries a chord. */
static bool help_controls_on_keys(void) {
    static bool controls = true;
    const SDL_Keymod mod = SDL_GetModState();
    if (!rrhk.machine->keyboard_pad) return true;
    if (!((mod & KMOD_CTRL) && (mod & KMOD_ALT))) controls = rrhk.machine->keyboard_pad();
    return controls;
}
/* One of the kit's own keys, when it answers now. */
static bool help_kit_key(SDL_Scancode key) { return help_controls_on_keys() && rrhk_kit_key_free(key); }
static int help_kit_how(void) {       /* what a computer wants held with them */
    const RrhkMachine *m = rrhk.machine;
    return !m->keyboard_pad ? 0 : m->kit_keys_alt ? RRHK_HELP_CTRL | RRHK_HELP_ALT : RRHK_HELP_CTRL;
}
/* The shortcut of F2's two rows whose key is no function key, Sound and Max speed, as this page names it. */
void rrhk_kit_row_cap(int key, char *out, size_t size) {
    help_key_name(out, size, key == SDL_SCANCODE_M && rrhk.machine->kit_keys_alt ? SDL_SCANCODE_S : key, help_kit_how());
}
/* 16 December 2026: a row of the table on keys the player chose: its own line in the machine's section, with those keys (or none when they
 * were cleared); its function key's cell dims, the key no longer does it. True: moved. */
static bool help_moved(RrhkHelp *h, int row, const char *text) {
    char keys[64];
    if (!rrhk_hotkey_name(row, keys, sizeof keys)) return false;
    if (keys[0]) rrhk_help_input(h, RRHK_HELP_MACHINE, keys, text);
    return true;
}
static void help_kit_keys(RrhkHelp *h) {
    const RrhkMachine *m = rrhk.machine;
    const bool computer = m->keyboard_pad != NULL, states = !rrhk_session_on || rrhk_session_states();
    const int ctrl = help_kit_how();
    for (int n = 1; n <= 12; ++n) rrhk_help_fkey(h, n, 0, NULL, NULL);
    rrhk_help_fkey(h, 1, 0, "Help", NULL);
    rrhk_help_fkey(h, 2, 0, help_moved(h, RRHK_COMBO_OPTIONS, "Menu") ? NULL : "Menu", NULL);
    rrhk_help_fkey(h, 3, 0, help_moved(h, RRHK_COMBO_LOOK, "Picture") ? NULL : "Picture", help_look());   /* every machine, the 3D ones too (15 December 2026) */
    rrhk_help_fkey(h, 4, 0, help_moved(h, RRHK_COMBO_MODE, "Display") ? NULL : "Display", NULL);
    rrhk_help_fkey(h, 6, 0, help_moved(h, RRHK_COMBO_FIRE, "Autofire") ? NULL : "Autofire", rrhk.autofire ? "ON" : "OFF");
    rrhk_help_fkey(h, 7, 0, "Language", NULL);
    if (states) {
        rrhk_help_fkey(h, 8, 0, help_moved(h, RRHK_COMBO_SAVE, "Save state") ? NULL : "Save state", NULL);
        rrhk_help_fkey(h, 9, 0, help_moved(h, RRHK_COMBO_LOAD, "Load state") ? NULL : "Load state", NULL);
    }
    char shot[64];
    rrhk_combo_value(shot, sizeof shot, RRHK_COMBO_SHOT, false);
    const bool shot_set = rrhk_combo_set(RRHK_COMBO_SHOT, false), shot_f10 = shot_set && !strcmp(shot, "F10");
    if (shot_f10) rrhk_help_fkey(h, 10, 0, "Screenshot", NULL);
    const bool menu_f12 = rrhk_fkeys_guest();       /* F12 opens the menu there, Ctrl+F12 is the fallback hints' */
    if (menu_f12 || rrhk_hints_kept()) rrhk_help_fkey(h, 12, 0, menu_f12 ? "Menu" : "Fallback hints", NULL);
    /* the four most used of the others, each while it answers; the pace is not a player's in a match, nor the restart a guest's */
    const SDL_Scancode fast = m->kit_keys_alt ? SDL_SCANCODE_T : SDL_SCANCODE_TAB, sound = m->kit_keys_alt ? SDL_SCANCODE_S : SDL_SCANCODE_M,
                       back = m->kit_keys_alt ? SDL_SCANCODE_R : SDL_SCANCODE_BACKSPACE;
    if (!rrhk_session_on && !help_moved(h, RRHK_COMBO_FAST, "Fast forward") && help_kit_key(fast)) help_other(h, fast, ctrl | RRHK_HELP_HELD, "Fast forward");
    if (help_kit_key(sound)) help_other(h, sound, ctrl, "Sound");
    if (!rrhk_session_on && !help_moved(h, RRHK_COMBO_MAX, "Max speed") && help_kit_key(SDL_SCANCODE_GRAVE)) help_other(h, SDL_SCANCODE_GRAVE, ctrl, "Max speed");
    if (rrhk_chat_opens(false)) help_other(h, SDLK_y, (computer ? RRHK_HELP_CTRL | RRHK_HELP_ALT : 0) | RRHK_HELP_LETTER, "Chat");
    if (rrhk_restart_offered()) help_other(h, SDL_SCANCODE_F1, RRHK_HELP_SHIFT | help_fkey_how(1), "Restart");

    /* the machine's section: the kit's keys that depend on it first */
    if (menu_f12 && rrhk_hints_kept()) rrhk_help_key(h, RRHK_HELP_MACHINE, SDL_SCANCODE_F12, RRHK_HELP_CTRL, "Fallback hints");
    if (shot_set && !shot_f10) rrhk_help_input(h, RRHK_HELP_MACHINE, shot, "Screenshot");
    if (rrhk_rewind_on() && !help_moved(h, RRHK_COMBO_REWIND, "Rewind") && help_kit_key(back)) rrhk_help_key(h, RRHK_HELP_MACHINE, back, ctrl | RRHK_HELP_HELD, "Rewind");
    for (int i = 0; i <= 1; ++i) {       /* Quit and Restart, the keyboard combinations the player set in F2: none at first; at the press */
        char keys[64];
        if (!rrhk_combo_set(i, false) || (i == 1 && !rrhk_restart_offered())) continue;
        rrhk_combo_value(keys, sizeof keys, i, false);
        RrhkHelpRow *row = help_own_row(h, RRHK_HELP_MACHINE, rrhk_combo_label(i));
        if (!row) break;
        rr_menu_ascii_text(rr_tr(keys), row->cap, sizeof row->cap);
    }
    if (help_controls_on_keys()) rrhk_help_key(h, RRHK_HELP_MACHINE, SDL_SCANCODE_RETURN, RRHK_HELP_ALT, "Fullscreen");
    /* D68: « Frame on this screen » at once, kept for this game (Ctrl+Shift+F4 where Ctrl+F4 is a computer's F4, Ctrl+Alt+C on the
     * Spectrum); in a match too, on each PC for itself (display only) */
    /* 16 December 2026: F3's list backwards (the keys section's other row is full: four) */
    if (!help_moved(h, RRHK_COMBO_BACK, "Previous look"))
        rrhk_help_key(h, RRHK_HELP_MACHINE, SDL_SCANCODE_F3, RRHK_HELP_SHIFT | help_fkey_how(3), "Previous look");
    if (help_moved(h, RRHK_COMBO_FRAME, "Frame the picture")) {}
    else if (m->kit_keys_alt) rrhk_help_key(h, RRHK_HELP_MACHINE, SDLK_c, RRHK_HELP_CTRL | RRHK_HELP_ALT | RRHK_HELP_LETTER, "Frame the picture");
    else rrhk_help_key(h, RRHK_HELP_MACHINE, SDL_SCANCODE_F4, RRHK_HELP_CTRL | (rrhk_fkeys_guest() ? RRHK_HELP_SHIFT : 0), "Frame the picture");
    if (m->swap && !help_moved(h, RRHK_COMBO_SWAP, m->swap->label)) rrhk_help_key(h, RRHK_HELP_MACHINE, SDL_SCANCODE_J, RRHK_HELP_CTRL | RRHK_HELP_ALT, m->swap->label);
    rrhk_help_key(h, RRHK_HELP_MACHINE, SDL_SCANCODE_ESCAPE, 0, "Close / Quit");
}
/* Player 1's combinations as they are bound now; one that does nothing now (a trigger the game has, a pace in a match) is left out. Then
 * each player's control bound to a combination of buttons (D44): the one pad binding the page names (a plain button is on F2's page). */
static void help_kit_pad(RrhkHelp *h) {
    const RrhkMachine *m = rrhk.machine;
    enum { QUIT, RESTART, SAVE, LOAD, OPTIONS = 6 };
    for (int i = 0; i < RRHK_COMBO_ALL; ++i) {
        if (!rrhk_combo_set(i, true)) continue;
        const bool pace = i == RRHK_COMBO_FAST || i == RRHK_COMBO_MAX || i == RRHK_COMBO_REWIND;
        if (pace && (rrhk_session_on || !rrhk_speed_free(i))) continue;
        if ((i == RRHK_COMBO_FAST || i == RRHK_COMBO_MAX) && !help_controls_on_keys()) continue;
        if (i == RRHK_COMBO_REWIND && !rrhk_rewind_on()) continue;
        if (i == RESTART && !rrhk_restart_offered()) continue;
        if ((i == SAVE || i == LOAD) && rrhk_session_on && !rrhk_session_states()) continue;        /* the host's, for everyone, where the machine keeps the match's */
        char value[64];
        rrhk_combo_value(value, sizeof value, i, true);
        RrhkHelpRow *row = help_own_row(h, RRHK_HELP_PAD, i == OPTIONS ? "Menu" : rrhk_combo_label(i));
        if (!row) return;
        rr_menu_ascii_text(value, row->cap, sizeof row->cap);
        help_held(row, i <= LOAD || i == RRHK_COMBO_FAST || i == RRHK_COMBO_REWIND || i == RRHK_COMBO_MODE || i == RRHK_COMBO_FRAME ? RRHK_HELP_HELD : 0);
    }
    if (rrhk_chat_opens(true)) rrhk_help_input(h, RRHK_HELP_PAD, "R3 + Select", "Chat");
    const int players = m->players ? m->players() : 1;
    for (int p = 0; p < players && p < 2 && p < m->table_players; ++p)
        for (int a = 0; a < m->action_count; ++a) {
            if (!RRHK_PAD_IS_COMBO(rrhk.buttons[p][a])) continue;
            if (a == m->host_media - 1 && (rrhk_session_on || !m->media_count || m->media_count() < 2)) continue;     /* Change disc */
            char name[96], cap[80];
            if (players > 1) snprintf(name, sizeof name, "%s (%s)", rr_tr(m->actions[a].name), rr_tr(p ? "P2" : "P1"));
            else snprintf(name, sizeof name, "%s", rr_tr(m->actions[a].name));
            rrhk_pad_signs(p);
            rrhk_pad_names(cap, sizeof cap, rrhk_action_pad(p, a));
            rrhk_pad_signs(0);
            rrhk_help_input(h, RRHK_HELP_PAD, cap, name);
        }
}

/* ---- this game: the bindings in force ---- */
static const char *aim_words(const RrhkSpecialNow *now, int g) {
    switch (now->gun_aim[g]) {
    case RRHK_AIM_MOUSE: return "mouse";
    case RRHK_AIM_DEVICE: return "light gun";
    case RRHK_AIM_PAD:
        return now->gun_gyro[g] && now->gun_touchpad[g] ? "gamepad gyro and touchpad" : now->gun_gyro[g] ? "gamepad gyro" :
               now->gun_touchpad[g] ? "gamepad touchpad" : "gamepad";
    default: return "not aimed yet";
    }
}
/* How each gun the game reads is aimed now, the wheel and the pedals. */
static void help_special(RrhkHelp *h) {
    const RrhkMachine *m = rrhk.machine;
    RrhkSpecialNow now;
    char text[120];
    rrhk_special_now(&now);
    for (int g = 0; g < now.guns; ++g) {
        snprintf(text, sizeof text, rr_tr("Gun active: player %d (%s)"), g + 1, rr_tr(aim_words(&now, g)));
        rrhk_help_note(h, RRHK_HELP_GAME, text);
    }
    if (now.guns) {                /* the mouse always aims player 1's gun, until a device is plugged */
        rrhk_help_input(h, RRHK_HELP_GAME, "Mouse", "Aim");
        rrhk_help_input(h, RRHK_HELP_GAME, "Left click", "Fire");
        if (m->pointer_trigger_only) rrhk_help_input(h, RRHK_HELP_GAME, "Right click", "Fire off the screen");
    }
    if (!now.wheel_game) return;
    if (now.wheel_in_use || now.pedals_in_use)
        snprintf(text, sizeof text, rr_tr(now.wheel_in_use && now.pedals_in_use ? "Wheel and pedals: player %d" :
                                          now.wheel_in_use ? "Wheel: player %d" : "Pedals: player %d"), 1);
    else snprintf(text, sizeof text, "%s", rr_tr(m->pedals ? "Wheel game: the gamepad's stick and triggers" : "Wheel game: the gamepad's stick"));
    rrhk_help_note(h, RRHK_HELP_GAME, text);
}
static HelpLine *help_line(RrhkHelp *h, int kind, int section) {
    static HelpLine spare;         /* past the last row: written to, never shown */
    HelpLine *line = h->count < HELP_ROWS_MAX ? &h->line[h->count++] : &spare;
    memset(line, 0, sizeof *line);
    line->kind = kind; line->section = section;
    return line;
}
static bool help_is_coin(const RrhkAction *action) {
    char letters[4];
    return rrhk_action_icon(action->name, letters) == RR_ICON_ROW_COIN;
}
/* One player's controls on the keyboard: the four directions on the four arrows are one row. None while the keyboard does not play
 * them (a computer's whole keyboard is the guest's). */
static void help_controls_of(RrhkHelp *h, int player) {
    const RrhkMachine *m = rrhk.machine;
    static const SDL_Scancode arrows[4] = {SDL_SCANCODE_UP, SDL_SCANCODE_DOWN, SDL_SCANCODE_LEFT, SDL_SCANCODE_RIGHT};
    const int way[4] = {m->up, m->down, m->left, m->right};
    const bool keys_read = help_controls_on_keys();
    bool one = true, any = false, directions = false;
    for (int i = 0; i < 4 && one; ++i)
        one = way[i] >= 0 && way[i] < m->action_count && rrhk.keys[player][way[i]] == arrows[i];
    for (int a = 0; a < m->action_count; ++a) any |= rrhk.keys[player][a] != SDL_SCANCODE_UNKNOWN;
    if (!any || !keys_read) return;
    HelpLine *head = help_line(h, HELP_ROW_HEAD, RRHK_HELP_GAME);
    char number[40];
    snprintf(number, sizeof number, rr_tr("Player %d"), player + 1);
    rr_menu_ascii_text(number, head->left.text, sizeof head->left.text);
    rr_menu_ascii_text(rr_tr("Keyboard"), head->left.cap, sizeof head->left.cap);
    for (int a = 0; a < m->action_count; ++a) {
        const bool way_row = a == way[0] || a == way[1] || a == way[2] || a == way[3];
        if (a == m->host_media - 1 && (rrhk_session_on || !m->media_count || m->media_count() < 2)) continue;        /* Change disc */
        if (one && way_row && directions) continue;
        if (m->coin_slot && !m->coin_slot() && help_is_coin(&m->actions[a])) continue;      /* a Neo Geo as an AES takes no coin */
        char presses[40];
        bool chosen = false;
        const bool guest_key = pad_key_value(player, a, presses, sizeof presses, &chosen) && chosen;
        if (m->key_rows && a >= m->key_rows - 1 && !guest_key) continue;            /* « Key 1 » presses nothing until a key is given */
        HelpLine line = {.kind = HELP_ROW_CONTROL, .section = RRHK_HELP_GAME};
        line.left.action = a + 1; line.left.player = player;
        if (one && way_row) {
            directions = true;
            line.left.action = 0;
            rr_menu_ascii_text(rr_tr("Directions"), line.left.text, sizeof line.left.text);
            rr_menu_ascii_text(rr_tr("Arrows"), line.left.cap, sizeof line.left.cap);
        } else {
            /* on a computer, the key of the machine the control presses, when it presses one: « Start (SPACE) » */
            const char *usual = m->pad_default && !guest_key ? m->pad_default(player, a) : NULL;
            if (usual && strchr(m->actions[a].name, '(')) usual = NULL;         /* the control's own name says it */
            char name[96];
            if (m->key_rows && a >= m->key_rows - 1) snprintf(name, sizeof name, "%s", presses);
            else if (guest_key || usual) snprintf(name, sizeof name, "%s (%s)", rr_tr(m->actions[a].name), guest_key ? presses : usual);
            else snprintf(name, sizeof name, "%s", rr_tr(m->actions[a].name));
            rr_menu_ascii_text(name, line.left.text, sizeof line.left.text);
            if (rrhk.keys[player][a] != SDL_SCANCODE_UNKNOWN) {
                line.left.key = rrhk.keys[player][a];
                help_key_name(line.left.cap, sizeof line.left.cap, line.left.key, 0);
            }
        }
        if (line.left.cap[0]) *help_line(h, HELP_ROW_CONTROL, RRHK_HELP_GAME) = line;
    }
}

/* ---- gathering and placing ---- */
static void help_title_text(int section, char *out, size_t size) {
    const char *name = rrhk.machine->console_name ? rrhk.machine->console_name : "Retro-Recomp";
    rr_menu_ascii_text(section == HELP_KEYS ? rr_tr("Keys F1 to F12") : section == RRHK_HELP_MACHINE ? name :
                       rr_tr(section == RRHK_HELP_PAD ? "Gamepad" : "This game: your controls"), out, size);
}
static void help_tab_text(int section, char *out, size_t size) {
    if (section == HELP_KEYS || section == RRHK_HELP_GAME) rr_menu_ascii_text(rr_tr(section == HELP_KEYS ? "Keys" : "This game"), out, size);
    else help_title_text(section, out, size);
}
/* A line of text, on two lines at a space when the panel is too narrow for it in this language. */
static void help_note_line(RrhkHelp *h, int section, const RrhkHelpRow *row, bool accent) {
    const int most = HELP_WIDTH / rr_menu_text_width("M");
    int cut = (int)strlen(row->text);
    if (cut > most) for (cut = most; cut > 0 && row->text[cut] != ' '; --cut) {}
    if (!cut) cut = (int)strlen(row->text);
    HelpLine *line = help_line(h, HELP_ROW_NOTE, section);
    line->left = *row;
    line->left.accent = accent;
    line->left.text[cut] = 0;
    if (!row->text[cut]) return;
    line = help_line(h, HELP_ROW_NOTE, section);
    line->left.accent = accent;
    snprintf(line->left.text, sizeof line->left.text, "%s", row->text + cut + 1);
}
static int help_item_width(const RrhkHelpRow *row) { return rr_menu_keycap_width(row->cap) + HELP_CAP_GAP + rr_menu_text_width(row->text); }
static void help_own_lines(RrhkHelp *h, int section, int from, int to, bool keys, bool notes, bool accent) {
    for (int i = from; i < to; ++i) {
        const bool key = h->own[i].cap[0] != 0;
        if (h->own[i].section != section || !(key ? keys : notes)) continue;
        if (!key) help_note_line(h, section, &h->own[i], accent);
        else help_line(h, HELP_ROW_KEY, section)->left = h->own[i];
    }
}
static void help_gather(RrhkHelp *h) {
    const RrhkMachine *m = rrhk.machine;
    memset(h, 0, sizeof *h);
    help_kit_keys(h);
    if (m->help_rows) m->help_rows(h);
    if (rrhk_session_guest())           /* a key of an option the host sets for everyone is refused on this PC (rrhk_events.c) */
        for (int n = 1; n <= 12; ++n) if (h->fkey[n - 1].text[0] && rrhk_option_key_run(SDL_SCANCODE_F1 + n - 1)) rrhk_help_fkey(h, n, 0, NULL, NULL);
    help_kit_pad(h);
    const int declared = h->owns;
    help_special(h);
    help_line(h, HELP_ROW_TITLE, HELP_KEYS);
    for (int i = 0; i < 6; ++i) {
        HelpLine *line = help_line(h, HELP_ROW_FKEYS, HELP_KEYS);
        line->left = h->fkey[i]; line->right = h->fkey[i + 6];
    }
    HelpLine *half = NULL;                 /* the others, two a line; one wider than its column has the line to itself */
    for (int i = 0; i < h->others; ++i) {
        const bool narrow = help_item_width(&h->other[i]) <= HELP_COLUMN;
        if (narrow && half) { half->right = h->other[i]; half = NULL; continue; }
        HelpLine *line = help_line(h, HELP_ROW_OTHERS, HELP_KEYS);
        line->left = h->other[i];
        if (narrow) half = line;
    }
    for (int section = RRHK_HELP_MACHINE; section <= RRHK_HELP_PAD; ++section) {
        help_line(h, HELP_ROW_TITLE, section);
        help_own_lines(h, section, 0, declared, true, true, false);
        if (section == RRHK_HELP_PAD && h->line[h->count - 1].kind == HELP_ROW_TITLE)      /* every combination cleared */
            rr_menu_ascii_text(rr_tr("No combination set"), help_line(h, HELP_ROW_NOTE, section)->left.text, sizeof h->line[0].left.text);
    }
    /* this game: the guns and the wheel, the machine's keys and mouse, the controls, the notes */
    help_line(h, HELP_ROW_TITLE, RRHK_HELP_GAME);
    help_own_lines(h, RRHK_HELP_GAME, declared, h->owns, false, true, true);
    help_own_lines(h, RRHK_HELP_GAME, declared, h->owns, true, false, false);
    help_own_lines(h, RRHK_HELP_GAME, 0, declared, true, false, false);
    const int players = m->players ? m->players() : 1;
    for (int p = 0; p < players && p < 2 && p < m->table_players; ++p) help_controls_of(h, p);
    help_own_lines(h, RRHK_HELP_GAME, 0, declared, false, true, false);
    char menu[40];
    RrhkHelpRow change = {.section = RRHK_HELP_GAME};
    help_key_name(menu, sizeof menu, SDL_SCANCODE_F2, help_fkey_how(2));
    snprintf(change.text, sizeof change.text, rr_tr("To change them: %s, Controls"), menu);
    help_note_line(h, RRHK_HELP_GAME, &change, true);
}
/* The text columns of a section's keys and controls, and each line's top and height. A cap past the column, or a text past the panel,
 * breaks its own row in two; nothing is narrowed. */
static void help_place(RrhkHelp *h) {
    enum { END = HELP_LEFT + HELP_WIDTH, CAP_MOST = 96, NAME_MOST = 80, COLUMN_MOST = 74 };
    int text_x[HELP_SECTIONS] = {0}, key_x = 0, pad_x = 0, pad_w = 0;
    for (int i = 0; i < h->count; ++i) {
        const HelpLine *l = &h->line[i];
        const int cap = rr_menu_keycap_width(l->left.cap), name = rr_menu_text_width(l->left.text), pad = rr_menu_keycap_width(l->right.cap);
        if (l->kind == HELP_ROW_KEY && cap <= CAP_MOST && cap > text_x[l->section]) text_x[l->section] = cap;
        if (l->kind != HELP_ROW_CONTROL && l->kind != HELP_ROW_HEAD) continue;
        if (name <= NAME_MOST && name > key_x) key_x = name;
        if (cap <= COLUMN_MOST && cap > pad_x) pad_x = cap;
        if (pad <= COLUMN_MOST && pad > pad_w) pad_w = pad;
    }
    key_x += HELP_LEFT + 8; pad_x += key_x + 8;
    if (pad_x + pad_w + 12 < END) { const int spare = (END - 12 - pad_x - pad_w) / 3; key_x += spare; pad_x += 2 * spare; }
    int y = 0;
    for (int i = 0; i < h->count; ++i) {
        HelpLine *l = &h->line[i];
        const int cap = rr_menu_keycap_width(l->left.cap), name = rr_menu_text_width(l->left.text), pad = rr_menu_keycap_width(l->right.cap);
        if (l->kind == HELP_ROW_TITLE && l->section == RRHK_HELP_MACHINE) help_measure("The first screen's height", y, HELP_BODY_END - HELP_BODY);
        if (l->kind == HELP_ROW_TITLE && l->section == RRHK_HELP_MACHINE && y < HELP_BODY_END - HELP_BODY) y = HELP_BODY_END - HELP_BODY;   /* the first screen is the keys' alone */
        else if (l->kind == HELP_ROW_TITLE && i) y += 3;
        else if (l->kind == HELP_ROW_OTHERS && h->line[i - 1].kind == HELP_ROW_FKEYS) y += 3;
        l->y = y;
        l->height = RR_MENU_LINE + (l->kind == HELP_ROW_TITLE ? 2 : l->kind == HELP_ROW_FKEYS ? 1 : 0);
        if (l->kind == HELP_ROW_KEY) {
            l->at = HELP_LEFT + (cap > text_x[l->section] ? cap : text_x[l->section]) + 6;
            if (l->at + name > END && HELP_LEFT + cap + 6 + name <= END) l->at = HELP_LEFT + cap + 6;      /* out of the column, on its line */
            if (l->at + name > END) { l->at = HELP_LEFT + 20; l->broken = true; l->height += RR_MENU_LINE; }
        } else if (l->kind == HELP_ROW_CONTROL || l->kind == HELP_ROW_HEAD) {
            l->at = key_x; l->at2 = pad_x;
            if (HELP_LEFT + name + 4 > key_x || key_x + cap + 4 > pad_x || pad_x + pad > END) {
                l->broken = true; l->height += RR_MENU_LINE;
                l->at = HELP_LEFT + 20;
                l->at2 = l->at + (cap ? cap + 8 : 0);
            }
        }
        y += l->height;
    }
}
static int help_height(const RrhkHelp *h) { return h->count ? h->line[h->count - 1].y + h->line[h->count - 1].height : 0; }
static int help_room(void) { return HELP_BODY_END - HELP_BODY; }
static int help_most(const RrhkHelp *h) {      /* the furthest line the page scrolls to: the rest fits under it */
    for (int i = 0; i < h->count; ++i) if (help_height(h) - h->line[i].y <= help_room()) return i;
    return h->count ? h->count - 1 : 0;
}
static int help_last_shown(const RrhkHelp *h) {
    int last = help_first;
    for (int i = help_first; i < h->count && h->line[i].y + h->line[i].height - h->line[help_first].y <= help_room(); ++i) last = i;
    while (last > help_first && last + 1 < h->count && (h->line[last].kind == HELP_ROW_TITLE || h->line[last].kind == HELP_ROW_HEAD)) --last;      /* no heading alone at the bottom */
    return last;
}
static int help_section_now(const RrhkHelp *h) {
    if (!h->count) return HELP_KEYS;
    return help_first && help_first >= help_most(h) ? h->line[h->count - 1].section : h->line[help_first].section;
}

/* ---- moving ---- */
void rrhk_help_scroll(int lines) {
    const int most = help_most(&help);
    help_first += lines;
    if (help_first > most) help_first = most;
    if (help_first < 0) help_first = 0;
}
/* A screen further: the first line not whole on this one comes to the top; back, as many as fill a screen. */
void rrhk_help_screen(int way) {
    if (way > 0) { rrhk_help_scroll(help_last_shown(&help) + 1 - help_first); return; }
    int to = help_first;
    while (to > 0 && help.line[help_first].y - help.line[to - 1].y <= help_room()) --to;
    rrhk_help_scroll(to - help_first);
}
void rrhk_help_top(void) { help_first = 0; }
void rrhk_help_layout(int *height, int *first, int *room) {
    *height = help_height(&help); *first = help.count ? help.line[help_first].y : 0; *room = help_room();
}
int rrhk_help_section(void) { return help_section_now(&help); }
/* What the page holds now, for the self-tests: each key and each control with its section, what it is bound to and its text. */
int rrhk_help_list(RrhkHelpRow *out, int max) {
    int n = 0;
    help_gather(&help);
    help_place(&help);
    for (int i = 0; i < help.count; ++i) {
        const HelpLine *l = &help.line[i];
        if (l->kind == HELP_ROW_TITLE || l->kind == HELP_ROW_HEAD) continue;
        if (n < max) { out[n] = l->left; out[n++].section = l->section; }
        if ((l->kind == HELP_ROW_FKEYS || l->kind == HELP_ROW_OTHERS) && l->right.cap[0] && n < max) { out[n] = l->right; out[n++].section = l->section; }
    }
    return n;
}

/* ---- drawing ---- */
#define HELP_AT c->renderer, c->ox, c->oy, c->unit
static void help_text(const RrhkMenuCtx *c, int x, int y, int room, const char *text, bool accent) {
    help_measure(text, rr_menu_text_width(text), room);
    if (accent) rr_menu_text_plain(HELP_AT, x, y, room, text, RR_MENU_ACCENT);
    else rr_menu_text_plain(HELP_AT, x, y, room, text, RR_MENU_GOLD);
}
static void help_cell(const RrhkMenuCtx *c, int x, int y, int room, const RrhkHelpRow *row) {
    const int cap = rr_menu_keycap_width(row->cap);
    if (!row->cap[0]) return;
    if (!row->text[0]) {          /* a function key this machine does not use: there, and silent */
        rr_menu_box(HELP_AT, x, y, cap, 9, 28, 25, 20, 255);
        rr_menu_text_plain(HELP_AT, x + 2, y, cap, row->cap, 78, 68, 44);
        return;
    }
    rr_menu_keycap(HELP_AT, x, y, row->cap);
    help_text(c, x + cap + HELP_CAP_GAP, y, room - cap - HELP_CAP_GAP, row->text, false);
}
static void help_line_draw(const RrhkMenuCtx *c, const HelpLine *l, int y) {
    const int below = y + (l->broken ? RR_MENU_LINE : 0);
    char title[64];
    switch (l->kind) {
    case HELP_ROW_TITLE: {
        help_title_text(l->section, title, sizeof title);
        for (char *p = title; *p; ++p) if (*p >= 'a' && *p <= 'z') *p = (char)(*p - 'a' + 'A');
        const int width = rr_menu_text_width(title);
        help_text(c, HELP_LEFT, y, HELP_WIDTH, title, true);
        if (width + 8 < HELP_WIDTH) rr_menu_box(HELP_AT, HELP_LEFT + width + 4, y + 5, HELP_WIDTH - width - 4, 1, RR_MENU_SHADE, 255);
        break;
    }
    case HELP_ROW_FKEYS: case HELP_ROW_OTHERS:
        help_cell(c, HELP_LEFT, y, l->right.cap[0] ? HELP_COLUMN : HELP_WIDTH, &l->left);
        help_cell(c, HELP_SECOND, y, HELP_COLUMN, &l->right);
        break;
    case HELP_ROW_KEY:
        help_measure(l->left.cap, rr_menu_keycap_width(l->left.cap), HELP_WIDTH);
        rr_menu_keycap(HELP_AT, HELP_LEFT, y, l->left.cap);
        help_text(c, l->at, below, HELP_LEFT + HELP_WIDTH - l->at, l->left.text, false);
        break;
    case HELP_ROW_HEAD:
        help_text(c, HELP_LEFT, y, HELP_WIDTH, l->left.text, true);
        rr_menu_text_plain(HELP_AT, l->at, below, 90, l->left.cap, RR_MENU_HINT);
        rr_menu_text_plain(HELP_AT, l->at2, below, 90, l->right.cap, RR_MENU_HINT);
        break;
    case HELP_ROW_CONTROL:
        help_text(c, HELP_LEFT, y, HELP_WIDTH, l->left.text, false);
        if (l->left.cap[0]) rr_menu_keycap(HELP_AT, l->at, below, l->left.cap);
        if (!l->right.cap[0]) break;
        help_measure(l->right.cap, l->at2 + rr_menu_keycap_width(l->right.cap), HELP_LEFT + HELP_WIDTH);
        rr_menu_keycap(HELP_AT, l->at2, below, l->right.cap);
        break;
    default: help_text(c, HELP_LEFT, y, HELP_WIDTH, l->left.text, l->left.accent); break;
    }
}
/* The tabs: each section's name on a plate, the one on screen lit. Too wide for the panel in a language, the gaps go first, the plates'
 * margins after, and then the machine's name: « Machine » in its place. */
static void help_tabs(const RrhkMenuCtx *c, int now) {
    char name[HELP_SECTIONS][64];
    int text = 0, margin = 5, gap = 4, x = HELP_LEFT;
    for (int s = 0; s < HELP_SECTIONS; ++s) { help_tab_text(s, name[s], sizeof name[s]); text += rr_menu_text_width(name[s]); }
#define HELP_TABS_WIDTH (text + HELP_SECTIONS * 2 * margin + (HELP_SECTIONS - 1) * gap)
    while (HELP_TABS_WIDTH > HELP_WIDTH && (margin > 2 || gap > 2)) { if (gap > 2) --gap; else --margin; }
    if (HELP_TABS_WIDTH > HELP_WIDTH) {
        text -= rr_menu_text_width(name[RRHK_HELP_MACHINE]);
        rr_menu_ascii_text(rr_tr("Machine"), name[RRHK_HELP_MACHINE], sizeof name[RRHK_HELP_MACHINE]);
        text += rr_menu_text_width(name[RRHK_HELP_MACHINE]);
    }
    help_measure(name[RRHK_HELP_MACHINE], HELP_TABS_WIDTH, HELP_WIDTH);
#undef HELP_TABS_WIDTH
    for (int s = 0; s < HELP_SECTIONS; ++s) {
        const int w = rr_menu_text_width(name[s]) + 2 * margin;
        int first = 0;
        while (first < help.count && help.line[first].section != s) ++first;
        rr_menu_hot(c->ox, c->oy, c->unit, x, HELP_TABS_Y - 4, w + gap, 18, &help_first, first < help_most(&help) ? first : help_most(&help), 0);
        if (s == now) {
            rr_menu_box(HELP_AT, x, HELP_TABS_Y, w, 10, RR_MENU_SELECT, 255);
            rr_menu_text_plain(HELP_AT, x + margin, HELP_TABS_Y, w, name[s], RR_MENU_ACCENT);
        } else {
            rr_menu_box(HELP_AT, x, HELP_TABS_Y, w, 10, 28, 25, 20, 255);
            rr_menu_text_plain(HELP_AT, x + margin, HELP_TABS_Y, w, name[s], RR_MENU_HINT);
        }
        x += w + gap;
    }
    rr_menu_box(HELP_AT, HELP_LEFT, HELP_TABS_Y + 11, HELP_WIDTH, 1, RR_MENU_SHADE, 255);
}
void rrhk_help_draw(const RrhkMenuCtx *c) {
    help_squeezed = 0;
    help_gather(&help);
    help_place(&help);
    /* another content (F7's language, a gun plugged, a match) opens at its top */
    const int signature = help_height(&help) * 131 + help.count * 7 + rrhk.language + 1;
    if (signature != help_signature) rrhk_help_top();
    help_signature = signature;
    const int most = help_most(&help);
    if (help_first > most) help_first = most;
    rr_menu_header(c->renderer, c->ox, c->oy, c->unit, rr_tr("Help"), NULL);
    const int now = help_section_now(&help);
    const int last = help_last_shown(&help);
    help_tabs(c, now);
    for (int i = help_first; i <= last && i < help.count; ++i)
        help_line_draw(c, &help.line[i], HELP_BODY + help.line[i].y - help.line[help_first].y);
    /* the bar at the right, as long as what is on screen */
    const int height = help_height(&help), room = help_room();
    if (height > room) {
        const int length = room * room / height < 8 ? 8 : room * room / height, offset = help.line[help_first].y, end = help.line[most].y;
        rr_menu_box(HELP_AT, 246, HELP_BODY, 2, room, RR_MENU_SHADE, 255);
        rr_menu_box(HELP_AT, 246, HELP_BODY + (end ? (room - length) * offset / end : 0), 2, length, RR_MENU_GOLD, 255);
    }
    if (last + 1 < help.count) {       /* what lies below: the next section that begins there, else the one that goes on */
        int next = help.line[last + 1].section;
        for (int i = last + 1; i < help.count; ++i) if (help.line[i].kind == HELP_ROW_TITLE) { next = help.line[i].section; break; }
        char name[64], text[120] = "v  ";
        help_tab_text(next, name, sizeof name);
        snprintf(text + 3, sizeof text - 3, rr_tr("Below: %s"), name);
        help_text(c, HELP_LEFT, HELP_MORE_Y, HELP_WIDTH, text, true);
    }
    const char *foot = rr_tr("Up/Down: scroll | </>: page | Esc: close");
    help_measure(foot, rr_menu_hints_width(foot), HELP_WIDTH);
    rr_menu_hints(HELP_AT, HELP_LEFT, HELP_FOOT_Y, HELP_WIDTH, foot, RR_MENU_HINT);
}
#undef HELP_AT
