/* A key of the machine on a control of the pad (Arthur, 3 December 2026, a player's request; docs/HOST_KIT.md D48), included by rrhk_menu.c.
 *
 * The bindings of F2 stay as they are: a button (or a PC key) presses a control of the page. Here each control of a computer
 * presses the joystick, as ever, or one key of the machine's keyboard (RrhkMachine.guest_keys), chosen on the gamepad page. The
 * adapter asks rrhk_pad_keys once a frame: the pad word without those controls, and the keys they hold, as host scancodes, which its
 * own table turns into the machine's. So the pad word is all that decides: autofire, the script of a test run, a frame run again and
 * a match need nothing more. Kept per game in pad-keys.cfg, beside the game's player.cfg. Original RetroRecomp code: MIT. */

#define PAD_KEYS_HEAD "Retro-Recomp pad keys 1"
static uint8_t own_keys[RRHK_MAX_PLAYERS][RRHK_MAX_ACTIONS];      /* this game's, by the player: a scancode, 0 the joystick */
static uint8_t match_keys[RRHK_MAX_PLAYERS][RRHK_MAX_ACTIONS];    /* in a multiplayer session: the same on every seat */
static struct { bool open; int row, column; } key_grid;           /* the chooser; row -1: the « Joystick » cell */

static bool pad_key_control(int action) {
    const RrhkMachine *m = rrhk.machine;
    return m->guest_keys && action >= 0 && action < m->action_count && m->actions[action].bit && !rrhk_action_combines(action);
}
static bool key_row(int action) { return rrhk.machine->key_rows && action >= rrhk.machine->key_rows - 1; }
static uint8_t default_key(int p, int action) {
    const RrhkMachine *m = rrhk.machine;
    return m->pad_key_defaults && pad_key_control(action) ? m->pad_key_defaults[p * m->action_count + action] : 0;
}
static const RrhkGuestKey *guest_key(int scan) {
    const RrhkMachine *m = rrhk.machine;
    if (scan) for (int i = 0; i < m->guest_key_count; ++i) if (m->guest_keys[i].label && m->guest_keys[i].scan == scan) return &m->guest_keys[i];
    return NULL;
}

int rrhk_pad_key(int p, int action) {
    if (!rrhk.machine || !rrhk.machine->guest_keys || p < 0 || p >= RRHK_MAX_PLAYERS || action < 0 || action >= RRHK_MAX_ACTIONS) return 0;
    return (rrhk_session_on ? match_keys : own_keys)[p][action];
}
/* A keyboard drawn on the screen (arm64/android) holds the machine's keys as a pad's controls do: the game's and nobody else's, whatever the PC's keys are bound to.
 * Player 1's; not in a match, where the pad words alone decide. */
static volatile uint8_t screen_keys[SDL_NUM_SCANCODES];
void rrhk_screen_key(int scan, bool down) { if (scan > 0 && scan < SDL_NUM_SCANCODES) screen_keys[scan] = down; }
uint16_t rrhk_pad_keys(int p, uint16_t word, uint8_t *held) {
    const RrhkMachine *m = rrhk.machine;
    if (!m || !m->guest_keys) return word;      /* a headless run (the X68000's reference replay) has no machine on the kit */
    uint16_t rest = word;
    for (int a = 0; a < m->action_count; ++a) {
        const int scan = rrhk_pad_key(p, a);
        if (!scan) continue;
        if (word & m->actions[a].bit) held[scan] = 1;
        rest &= (uint16_t)~m->actions[a].bit;
    }
    if (!p && !rrhk_session_on) for (int i = 0; i < m->guest_key_count; ++i) if (screen_keys[m->guest_keys[i].scan]) held[m->guest_keys[i].scan] = 1;
    return rest;
}

/* ---- the file ---- */
static void pad_keys_defaults(int p) { for (int a = 0; a < RRHK_MAX_ACTIONS; ++a) own_keys[p][a] = a < rrhk.machine->action_count ? default_key(p, a) : 0; }
void rrhk_pad_keys_load(void) {
    const RrhkMachine *m = rrhk.machine;
    static wchar_t path[32768];
    key_grid.open = false;
    memset(own_keys, 0, sizeof own_keys); memset(match_keys, 0, sizeof match_keys);
    if (!m->guest_keys) return;
    for (int p = 0; p < m->players(); ++p) pad_keys_defaults(p);
    FILE *f = m->pad_keys_path && m->pad_keys_path(path, 32768) ? rr_fopen(path, L"rb") : NULL;
    if (!f) return;
    /* One line the reader does not know and the whole file is ignored: the defaults. */
    char line[64], extra;
    bool sound = fgets(line, sizeof line, f) && !strcmp(line, PAD_KEYS_HEAD "\n");
    while (sound && fgets(line, sizeof line, f)) {
        int p = 0, a = 0, scan = 0;
        sound = strchr(line, '\n') && sscanf(line, "p%d_%d=%d %c", &p, &a, &scan, &extra) == 3 && p >= 1 && p <= m->players() &&
                pad_key_control(a) && (!scan || guest_key(scan));
        if (sound) own_keys[p - 1][a] = (uint8_t)scan;
    }
    fclose(f);
    if (!sound) {
        fprintf(stderr, "[host] pad-keys.cfg cannot be read: the pad's default controls are used\n");
        for (int p = 0; p < m->players(); ++p) pad_keys_defaults(p);
    }
}
/* Only what differs from the defaults, so that a reviewed default that comes later reaches the controls the player never changed. */
static void pad_keys_save(void) {
    const RrhkMachine *m = rrhk.machine;
    static wchar_t path[32768], part[32768];
    if (rrhk_session_on || !m->pad_keys_path || !m->pad_keys_path(path, 32768) || wcslen(path) + 5 > 32768) return;      /* nobody writes it in a match */
    swprintf(part, 32768, L"%ls.tmp", path);
    FILE *f = rr_fopen(part, L"wb");
    bool ok = f && fprintf(f, PAD_KEYS_HEAD "\n") > 0;
    for (int p = 0; ok && p < m->players(); ++p) for (int a = 0; ok && a < m->action_count; ++a)
        if (own_keys[p][a] != default_key(p, a)) ok = fprintf(f, "p%d_%d=%d\n", p + 1, a, own_keys[p][a]) > 0;
    if (f && fclose(f)) ok = false;
    if (ok) ok = rr_replace(part, path) != 0;
    if (!ok) { rr_remove(part); snprintf(rrhk.status, sizeof rrhk.status, "%s", rr_tr("Config unavailable")); }
}
void rrhk_pad_keys_restore(int p) {
    if (!rrhk.machine->guest_keys || !rrhk.gamepad_page || rrhk_session_on) return;
    pad_keys_defaults(p);
    pad_keys_save();
}

/* ---- a multiplayer session ----
 * The map changes the run, so every seat plays the host's, port by port (the pad word is all that travels). It goes with the run-changing options
 * (session ABI 6), two lines the kit writes and reads itself: « padkeys<player>= », two hexadecimal digits per control in the
 * table's order, the map in force (a reviewed default is written as the key it is), the controls at the end that hold none left out; an empty
 * value is no key at all. It is frozen for the match: nobody writes the file, the F2 page refuses. */
#define PAD_KEYS_DIGITS 32       /* the converter's longest option value: sixteen controls, one per bit of the word */
/* Every seat starts from nothing, the host too: a line that does not come is no key for everyone, never one PC's file. A driven machine restarted
 * in the match runs rrhk_pad_keys_load (nothing again) and then rrhk_session_open, which takes SETUP's options again: that order must stay. */
void rrhk_pad_keys_match(void) { memset(match_keys, 0, sizeof match_keys); }
/* HELLO is made before the session is on: the lines are then this game's own; afterwards the match's, so the baseline and the host's check agree. */
size_t rrhk_pad_keys_options(char *out, size_t capacity) {
    const RrhkMachine *m = rrhk.machine;
    size_t length = 0;
    if (!m->guest_keys) return 0;
    for (int p = 0; p < m->players() && p < RRHK_MAX_PLAYERS; ++p) {
        char digits[PAD_KEYS_DIGITS + 1] = "";
        int used = 0;
        for (int a = 0; a < m->action_count && a < PAD_KEYS_DIGITS / 2; ++a) {
            snprintf(digits + 2 * a, 3, "%02x", rrhk_pad_key(p, a));
            if (rrhk_pad_key(p, a)) used = a + 1;
        }
        const int n = snprintf(out + length, capacity - length, "%spadkeys%d=%.*s", length ? "\n" : "", p + 1, 2 * used, digits);
        if (n < 0 || (size_t)n >= capacity - length) return capacity + 1;
        length += (size_t)n;
    }
    return length;
}
/* 0: not one of these lines; 1: taken; -1: refused, nothing changed. */
int rrhk_pad_keys_option(const char *key, const char *value) {
    const RrhkMachine *m = rrhk.machine;
    uint8_t keys[RRHK_MAX_ACTIONS] = {0};
    if (!m->guest_keys || strncmp(key, "padkeys", 7) || key[7] < '1' || key[7] > '0' + SDL_min(m->players(), RRHK_MAX_PLAYERS) || key[8]) return 0;
    const size_t digits = strlen(value);
    if (digits % 2 || digits > PAD_KEYS_DIGITS || strspn(value, "0123456789abcdef") != digits) return -1;
    for (int a = 0; a < (int)digits / 2; ++a) {
        const char pair[3] = {value[2 * a], value[2 * a + 1], 0};
        keys[a] = (uint8_t)strtol(pair, NULL, 16);
        if (keys[a] && (!pad_key_control(a) || !guest_key(keys[a]))) return -1;
    }
    memcpy(match_keys[key[7] - '1'], keys, sizeof keys);
    return 1;
}
/* Whether the guest is told that the host's keys are used: when it has some of its own, or the host has. */
bool rrhk_pad_keys_differ(void) { return rrhk.machine->guest_keys && memcmp(match_keys, own_keys, sizeof own_keys) != 0; }

/* ---- the page's column ---- */
/* What the control presses, for the gamepad page; `chosen`: a key, drawn as a key cap. */
static bool pad_key_value(int p, int action, char *out, size_t size, bool *chosen) {
    const RrhkMachine *m = rrhk.machine;
    if (!pad_key_control(action)) return false;
    const RrhkGuestKey *key = guest_key(rrhk_pad_key(p, action));
    const char *usual = m->pad_default ? m->pad_default(p, action) : NULL;
    *chosen = key != NULL;
    snprintf(out, size, "%s", !key ? (key_row(action) ? "-" : usual ? usual : rr_tr("Joystick")) :
             key->name && rr_menu_text_width(key->name) <= PAD_KEY_WIDTH - 6 ? key->name : key->label);
    return true;
}

/* ---- the chooser ---- */
static int grid_rows(void) { return (rrhk.machine->guest_key_count + rrhk.machine->guest_key_columns - 1) / rrhk.machine->guest_key_columns; }
static const RrhkGuestKey *grid_cell(int row, int column) {
    const int at = row * rrhk.machine->guest_key_columns + column;
    return row >= 0 && column >= 0 && column < rrhk.machine->guest_key_columns && at < rrhk.machine->guest_key_count &&
           rrhk.machine->guest_keys[at].label ? &rrhk.machine->guest_keys[at] : NULL;
}
void rrhk_pad_key_open(void) {
    const RrhkMachine *m = rrhk.machine;
    if (!rrhk.gamepad_page || !pad_key_control(rrhk_action_row())) return;
    if (rrhk_session_on) { snprintf(rrhk.status, sizeof rrhk.status, "%s", rr_tr("Set by the host in multiplayer")); return; }
    key_grid.open = true; key_grid.row = -1; key_grid.column = 0;
    rrhk.status[0] = 0;
    const RrhkGuestKey *now = guest_key(rrhk_pad_key(rrhk.player, rrhk_action_row()));
    if (now) { key_grid.row = (int)(now - m->guest_keys) / m->guest_key_columns; key_grid.column = (int)(now - m->guest_keys) % m->guest_key_columns; }
}
void rrhk_pad_key_close(void) { key_grid.open = false; }
bool rrhk_pad_key_choosing(void) { return key_grid.open; }
static void grid_choose(int scan) {
    own_keys[rrhk.player][rrhk_action_row()] = (uint8_t)scan;
    rrhk.status[0] = 0;
    key_grid.open = false;
    pad_keys_save();
}
/* The nearest key of the next row that has one, past the empty places; the « Joystick » cell is above the first row and under the last. */
static void grid_move(int down, int right) {
    const int rows = grid_rows(), columns = rrhk.machine->guest_key_columns;
    if (right) {
        if (key_grid.row >= 0) do key_grid.column = (key_grid.column + right + columns) % columns; while (!grid_cell(key_grid.row, key_grid.column));
        return;
    }
    for (;;) {
        key_grid.row += down;
        if (key_grid.row < -1) key_grid.row = rows - 1;
        if (key_grid.row >= rows) key_grid.row = -1;
        if (key_grid.row < 0) return;
        for (int away = 0; away < columns; ++away) for (int side = -1; side <= 1; side += 2)
            if (grid_cell(key_grid.row, key_grid.column + side * away)) { key_grid.column += side * away; return; }
    }
}
/* The machine's key of a press on the PC keyboard: the printed letter on every layout, any other key by its position, as it is
 * typed; a PC key the machine has once (Shift, Ctrl, Enter) from either side. */
static const RrhkGuestKey *typed_key(const SDL_Keysym *sym) {
    static const SDL_Scancode twins[][2] = {{SDL_SCANCODE_RSHIFT, SDL_SCANCODE_LSHIFT}, {SDL_SCANCODE_RCTRL, SDL_SCANCODE_LCTRL},
        {SDL_SCANCODE_RALT, SDL_SCANCODE_LALT}, {SDL_SCANCODE_RGUI, SDL_SCANCODE_LGUI}, {SDL_SCANCODE_KP_ENTER, SDL_SCANCODE_RETURN}};
    if (sym->sym >= SDLK_a && sym->sym <= SDLK_z) return guest_key(SDL_SCANCODE_A + (int)(sym->sym - SDLK_a));
    const RrhkGuestKey *key = sym->scancode <= 255 ? guest_key(sym->scancode) : NULL;
    for (size_t i = 0; !key && i < sizeof twins / sizeof twins[0]; ++i) if (twins[i][0] == sym->scancode) key = guest_key(twins[i][1]);
    return key;
}
/* Before every other reader of the event, only while the chooser is open: true when the event is its own. Releases go on. */
bool rrhk_pad_key_event(const SDL_Event *event, bool repeated) {
    if (!key_grid.open) return false;
    if (rrhk.menu != RRHK_MENU_CONTROLS || !rrhk.gamepad_page) { key_grid.open = false; return false; }
    if (event->type == SDL_KEYDOWN) {
        if (event->key.repeat) return true;
        if (event->key.keysym.scancode == SDL_SCANCODE_ESCAPE) { key_grid.open = false; return true; }      /* the machine's own ESC: the grid's cell */
        const RrhkGuestKey *key = typed_key(&event->key.keysym);
        if (key) grid_choose(key->scan);
        else snprintf(rrhk.status, sizeof rrhk.status, "%s", rr_tr("Not a key of this computer"));
        return true;
    }
    if (event->type != SDL_CONTROLLERBUTTONDOWN) return false;
    if (!repeated) rrhk_options_observe(event);
    switch (event->cbutton.button) {
    case SDL_CONTROLLER_BUTTON_DPAD_UP: grid_move(-1, 0); break;
    case SDL_CONTROLLER_BUTTON_DPAD_DOWN: grid_move(1, 0); break;
    case SDL_CONTROLLER_BUTTON_DPAD_LEFT: grid_move(0, -1); break;
    case SDL_CONTROLLER_BUTTON_DPAD_RIGHT: grid_move(0, 1); break;
    case SDL_CONTROLLER_BUTTON_A: grid_choose(key_grid.row < 0 ? 0 : grid_cell(key_grid.row, key_grid.column)->scan); break;
    case SDL_CONTROLLER_BUTTON_B: key_grid.open = false; break;
    default: break;
    }
    return true;
}
static void grid_box(const RrhkMenuCtx *c, int x, int y, int w, const char *label, bool selected) {
    if (selected) rr_menu_box(c->renderer, c->ox, c->oy, c->unit, x - 1, y - 1, w + 2, 13, RR_MENU_GOLD, 255);
    if (selected) rr_menu_box(c->renderer, c->ox, c->oy, c->unit, x, y, w, 11, RR_MENU_SELECT, 255);
    else rr_menu_box(c->renderer, c->ox, c->oy, c->unit, x, y, w, 11, 34, 30, 22, 255);
    int width = rr_menu_text_width(label);
    if (width > w - 1) width = w - 1;
    if (selected) rr_menu_text_plain(c->renderer, c->ox, c->oy, c->unit, x + (w - width + 1) / 2, y + 1, width, label, RR_MENU_ACCENT);
    else rr_menu_text_plain(c->renderer, c->ox, c->oy, c->unit, x + (w - width + 1) / 2, y + 1, width, label, RR_MENU_GOLD);
}
static void grid_draw(const RrhkMenuCtx *c) {
    enum { LEFT = 14, WIDTH = 228, TOP = 50, STEP = 12 };
    const RrhkMachine *m = rrhk.machine;
    const int step = SDL_min(WIDTH / m->guest_key_columns, 22), left = LEFT + (WIDTH - step * m->guest_key_columns) / 2;
    const int action = rrhk_action_row();
    const char *none = rr_tr(key_row(action) ? "No key" : "Joystick");
    const RrhkGuestKey *now = key_grid.row < 0 ? NULL : grid_cell(key_grid.row, key_grid.column);
    char text[80];
    snprintf(text, sizeof text, rr_tr("Key for: %s"), rr_tr(m->actions[action].name));
    rr_menu_text_plain(c->renderer, c->ox, c->oy, c->unit, LEFT, RR_MENU_FIRST_LINE, 130, text, RR_MENU_GOLD);
    const char *name = !now ? none : now->name ? now->name : now->label;
    const int name_w = SDL_min(rr_menu_text_width(name), 92);
    rr_menu_text_plain(c->renderer, c->ox, c->oy, c->unit, LEFT + WIDTH - name_w, RR_MENU_FIRST_LINE, name_w, name, RR_MENU_ACCENT);
    grid_box(c, left, 36, SDL_max(rr_menu_text_width(none) + 8, 2 * step), none, key_grid.row < 0);
    rr_menu_hot(c->ox, c->oy, c->unit, left, 35, SDL_max(rr_menu_text_width(none) + 8, 2 * step), 13, &key_grid.row, -1, RR_MENU_HOT_PAD(SDL_CONTROLLER_BUTTON_A));
    for (int r = 0; r < grid_rows(); ++r) for (int k = 0; k < m->guest_key_columns; ++k) {
        const RrhkGuestKey *key = grid_cell(r, k);
        if (!key) continue;
        grid_box(c, left + k * step, TOP + r * STEP, step - 1, key->label, r == key_grid.row && k == key_grid.column);
        rr_menu_hot(c->ox, c->oy, c->unit, left + k * step, TOP + r * STEP, step, STEP, &key_grid.row, r, RR_MENU_HOT_PAD(SDL_CONTROLLER_BUTTON_A));
        rr_menu_hot_also(&key_grid.column, k);
    }
    rr_menu_hints(c->renderer, c->ox, c->oy, c->unit, LEFT, RR_MENU_HINT_LINE, WIDTH, rr_tr("Press the key | A: choose | B: back"), RR_MENU_HINT);
}
