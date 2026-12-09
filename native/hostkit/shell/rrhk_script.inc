/* The controls of a hidden-window test run from a script (3 December 2026): a scene of play instead of the attract mode, for the
 * timed passes. Included in rrhk_main.c; rrhk_input.c takes its words where it reads the pads and the sticks.
 *
 * RETRORECOMP_HOST_TEST_INPUT=<file>, read only in a test run (RETRORECOMP_HOST_TEST_FRAMES). One change a line, frames not
 * decreasing, '#' starts a comment:
 *
 *     FRAME PLAYER CONTROLS [LX LY RX RY]
 *
 * PLAYER is 1 or more. CONTROLS are the machine's own preference keys joined by '+' ("Start", "Up+A"), '-' for none, or the
 * machine's whole pad word (0x1f); the four
 * numbers are the sticks, -32767 to 32767, 0 when left out. They hold until the player's next line. While a script plays, the
 * controls are its own alone: no keyboard, no pad, no autofire. An unknown control or a wrong line refuses the run.
 * Not covered: a computer's keyboard, a gun, a mouse. */
typedef struct { uint64_t frame; int player; uint16_t word; int16_t axes[RRHK_AXES]; } ScriptRow;
bool rrhk_script_on;               /* the only thing a player's game reads of all this */
static ScriptRow *script_rows;
static size_t script_count, script_at[RRHK_MAX_PLAYERS];

static bool script_name(const char *name, size_t length, const RrhkMachine *m, uint16_t *word) {
    for (int a = 0; a < m->action_count; ++a) {
        const wchar_t *key = m->actions[a].ini_key;
        size_t n = 0;
        while (n < length && key[n] == (wchar_t)(unsigned char)name[n]) ++n;
        if (n == length && !key[n] && m->actions[a].bit) { *word |= m->actions[a].bit; return true; }
    }
    return false;
}

static bool script_line(const char *line, const RrhkMachine *m, ScriptRow *out) {
    unsigned long long frame;
    char controls[256];
    int player, stick[RRHK_AXES] = {0}, used = 0;
    if (sscanf(line, "%llu %d %255s%n", &frame, &player, controls, &used) != 3 || player < 1 || player > RRHK_MAX_PLAYERS) return false;
    const char *rest = line + used + strspn(line + used, " \t\r\n");
    if (*rest && (sscanf(rest, "%d %d %d %d %n", &stick[0], &stick[1], &stick[2], &stick[3], &used) != RRHK_AXES || rest[used])) return false;
    memset(out, 0, sizeof *out);
    out->frame = frame;
    out->player = player - 1;
    for (int i = 0; i < RRHK_AXES; ++i) {
        if (stick[i] < -32767 || stick[i] > 32767) return false;
        out->axes[i] = (int16_t)stick[i];
    }
    if (!strcmp(controls, "-")) return true;
    if (controls[0] == '0' && controls[1] == 'x') {         /* a conversion's own route: the machine's word as it is */
        char *end;
        const unsigned long word = strtoul(controls + 2, &end, 16);
        out->word = (uint16_t)word;
        return controls[2] && !*end && word <= 0xffff;
    }
    for (const char *name = controls;; ) {
        const size_t length = strcspn(name, "+");
        if (!length || !script_name(name, length, m, &out->word)) return false;
        if (!name[length]) return true;
        name += length + 1;
    }
}

void rrhk_script_close(void) {
    free(script_rows);
    script_rows = NULL; script_count = 0; rrhk_script_on = false;
    memset(script_at, 0, sizeof script_at);
}

/* Called once by a hidden-window test run. false: a script was asked for and cannot be played. */
bool rrhk_script_open(const RrhkMachine *m) {
    rrhk_script_close();
    const char *path = getenv("RETRORECOMP_HOST_TEST_INPUT");
    if (!path || !*path) return true;
    FILE *file = fopen(path, "r");
    if (!file) { fprintf(stderr, "[host] test script: the script cannot be read\n"); return false; }
    char line[512];
    unsigned number = 0;
    bool ok = true;
    while (ok && fgets(line, sizeof line, file)) {
        ++number;
        char *comment = strchr(line, '#');
        if (comment) *comment = 0;
        if (!line[strspn(line, " \t\r\n")]) continue;
        ScriptRow row, *grown = (ScriptRow *)realloc(script_rows, (script_count + 1) * sizeof *script_rows);
        if (grown) script_rows = grown;
        ok = grown && script_line(line, m, &row) && (!script_count || row.frame >= script_rows[script_count - 1].frame);
        if (ok) script_rows[script_count++] = row;
    }
    fclose(file);
    if (!ok) {
        fprintf(stderr, "[host] test script: line %u is wrong, or names a control this machine does not have\n", number);
        return false;
    }
    rrhk_script_on = true;
    return true;
}

/* The player's line in force at this frame, NULL before the first. A frame that goes back (a quick state) starts again. */
static const ScriptRow *script_now(int player, uint64_t frame) {
    if (player < 0 || player >= RRHK_MAX_PLAYERS) return NULL;
    size_t *at = &script_at[player];         /* the number of lines whose frame has come */
    if (*at && script_rows[*at - 1].frame > frame) *at = 0;
    while (*at < script_count && script_rows[*at].frame <= frame) ++*at;
    for (size_t i = *at; i-- > 0; ) if (script_rows[i].player == player) return &script_rows[i];
    return NULL;
}

uint16_t rrhk_script_word(int player, uint64_t frame) {
    const ScriptRow *row = script_now(player, frame);
    return row ? row->word : 0;
}

bool rrhk_script_axes(int player, uint64_t frame, int16_t axes[RRHK_AXES]) {
    const ScriptRow *row = script_now(player, frame);
    for (int i = 0; i < RRHK_AXES; ++i) axes[i] = row ? row->axes[i] : 0;
    return true;
}
