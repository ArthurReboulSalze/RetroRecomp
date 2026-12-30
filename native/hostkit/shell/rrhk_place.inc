/* D73: the pad's default buttons stand by place (Arthur, 30 December 2026) ---- included by rrhk_input.c.
 *
 * A machine's table names a face button by SDL's letters, which are the places of an Xbox pad: A at the bottom, B on the right, X on the
 * left, Y at the top. A pad whose letters stand elsewhere (Nintendo's, many of 8BitDo's) is given by SDL by its LETTERS, so its A is on the
 * right. A default no player touched is turned here into the letter that stands at the wanted place of the pad in hand. SDL's own switch
 * for this (SDL_GAMECONTROLLER_USE_BUTTON_LABELS 0) is left alone on purpose: it would also move every button a player saved, the names on
 * the screen and what the menus call A and B.
 *
 * What a player bound is never moved, and nothing is written at a start. One face button bound in a player's page makes the whole page
 * theirs: the face buttons still at their default are written with it, as they were; a file of an earlier version with some of them bound
 * keeps, for the others, the defaults of that version (RrhkAction.former_pad). « Restore defaults » gives the page back to the kit.
 * The pad drawn on a phone's screen (arm64/) sends the letters it shows by the tables of before: it keeps the former defaults. */
#define RRHK_TOUCH_PAD "Retro-Recomp touch pad"
#define PAD_DEFAULT (-1000000)      /* what the file holds for « the default »: every version since 1.7.0 reads it as an entry that is not there */
enum { FACE_BUTTONS = 4 };          /* SDL's A, B, X, Y: 0..3 */

static SDL_GameControllerButton place[RRHK_MAX_PLAYERS][RRHK_MAX_ACTIONS];     /* the table's, by place */
static bool placed[RRHK_MAX_PLAYERS][RRHK_MAX_ACTIONS];      /* still the kit's to place */
static bool gun_placed[RRHK_GUN_PAD_ROLES];
static bool signs[RRHK_MAX_PLAYERS];                         /* the pad each player holds is a PlayStation's: its buttons are signs */
static int letters[RRHK_MAX_PLAYERS];                        /* RRHK_LETTERS_*: of the pad each player holds */

static bool face(int button) { return button >= 0 && button < FACE_BUTTONS; }

/* The letter SDL gives for the button at a place (named by the Xbox pad's letter there). */
int rrhk_letter_at(int order, int button) {
    if (!face(button)) return button;
    if (order == RRHK_LETTERS_NINTENDO) return button ^ 1;                       /* B at the bottom, A right, Y left, X top */
    if (order == RRHK_LETTERS_GAMECUBE) return button == SDL_CONTROLLER_BUTTON_B ? SDL_CONTROLLER_BUTTON_X : button == SDL_CONTROLLER_BUTTON_X ? SDL_CONTROLLER_BUTTON_B : button;
    return button;
}

/* How SDL names the face buttons of a pad. `labels`: SDL's hint, on by default. The gamepad database says it in the mapping it chose (a
 * line with the hint, not its negation); SDL's own HID drivers decide in their code: the list is theirs (SDL_hidapi_switch.c, _wii.c,
 * _gamecube.c). A pad without the four buttons in a diamond (the Nintendo 64's, the Mega Drive's, 8BitDo's M30) has no such places:
 * it keeps SDL's letters, as before. */
int rrhk_pad_letters_of(SDL_JoystickGUID guid, SDL_GameControllerType type, const char *name, const char *mapping, bool labels) {
    const Uint8 *g = guid.data;
    const unsigned vendor = g[4] | (unsigned)g[5] << 8, product = g[8] | (unsigned)g[9] << 8;
    if (name && !strcmp(name, RRHK_TOUCH_PAD)) return RRHK_LETTERS_DRAWN;
    if (g[14] == 'h') {
        if ((vendor == 0x057e && product == 0x0337) || (vendor == 0x0079 && (product == 0x1843 || product == 0x1846)) ||        /* the adapters */
            (vendor == 0x0e6f && product == 0x0185) || (vendor == 0x20d6 && product == 0xa711))                                 /* pads of its shape */
            return labels ? RRHK_LETTERS_GAMECUBE : RRHK_LETTERS_XBOX;
        if (vendor == 0x057e) switch (g[15]) {
            case 7: case 8: case 9: case 10: return RRHK_LETTERS_NINTENDO;      /* the Famicom's and the NES's: by letter whatever the hint says */
            case 11: case 130: case 131: return labels ? RRHK_LETTERS_NINTENDO : RRHK_LETTERS_XBOX;      /* Super Nintendo, Wii Classic, Wii U Pro */
            case 12: case 13: case 128: case 129: return RRHK_LETTERS_XBOX;     /* Nintendo 64, Mega Drive, a Wii Remote */
        }
        const bool switch_pad = type == SDL_CONTROLLER_TYPE_NINTENDO_SWITCH_PRO || type == SDL_CONTROLLER_TYPE_NINTENDO_SWITCH_JOYCON_LEFT ||
            type == SDL_CONTROLLER_TYPE_NINTENDO_SWITCH_JOYCON_RIGHT || type == SDL_CONTROLLER_TYPE_NINTENDO_SWITCH_JOYCON_PAIR;
        return switch_pad && labels ? RRHK_LETTERS_NINTENDO : RRHK_LETTERS_XBOX;
    }
    if (!mapping || !strstr(mapping, "hint:" SDL_HINT_GAMECONTROLLER_USE_BUTTON_LABELS)) return RRHK_LETTERS_XBOX;
    return strstr(mapping, "M30") ? RRHK_LETTERS_XBOX : strstr(mapping, "GameCube") ? RRHK_LETTERS_GAMECUBE : RRHK_LETTERS_NINTENDO;
}
/* The names of the pad's buttons that follow are those of player p's (D73): a PlayStation pad's signs, letters on any other. The menus speak to
 * player 1's pad; a player's own page, to that player's. */
void rrhk_pad_signs(int p) { rr_menu_pad_signs(p >= 0 && p < RRHK_MAX_PLAYERS && signs[p]); }
static int pad_letters(SDL_GameController *pad) {
    if (!pad) return RRHK_LETTERS_XBOX;
    char *mapping = SDL_GameControllerMapping(pad);
    const int order = rrhk_pad_letters_of(SDL_JoystickGetGUID(SDL_GameControllerGetJoystick(pad)), SDL_GameControllerGetType(pad), SDL_GameControllerName(pad),
                                          mapping, SDL_GetHintBoolean(SDL_HINT_GAMECONTROLLER_USE_BUTTON_LABELS, SDL_TRUE));
    SDL_free(mapping);
    return order;
}

/* A control of the page's layout: a face button by default, now or before D73 (a six-button page moves its shoulders with them). */
static bool layout(int p, int a) { return face((int)place[p][a]) || rrhk.machine->actions[a].former_pad; }

/* The default a version before D73 gave this control: the table's, unless the row says it moved. */
static SDL_GameControllerButton former_place(int p, int a) {
    const int former = rrhk.machine->actions[a].former_pad;
    return former ? (SDL_GameControllerButton)(former - 1) : place[p][a];
}

/* The defaults of one player on the pad that player holds; every pad change and every reading of the preferences ends here. */
static void place_follow(int p) {
    const SDL_GameControllerType type = rrhk.pads[p] ? SDL_GameControllerGetType(rrhk.pads[p]) : SDL_CONTROLLER_TYPE_UNKNOWN;
    letters[p] = pad_letters(rrhk.pads[p]);
    signs[p] = type == SDL_CONTROLLER_TYPE_PS3 || type == SDL_CONTROLLER_TYPE_PS4 || type == SDL_CONTROLLER_TYPE_PS5;
    if (p == 0) rrhk_pad_signs(0);
    for (int a = 0; a < rrhk.machine->action_count; ++a) if (placed[p][a])
        rrhk.buttons[p][a] = letters[p] == RRHK_LETTERS_DRAWN ? former_place(p, a) : (SDL_GameControllerButton)rrhk_letter_at(letters[p], place[p][a]);
}

/* Before the preferences are read again without rrhk_bind: what the kit placed is the table's again. */
static void place_reset(void) {
    for (int p = 0; p < RRHK_MAX_PLAYERS; ++p) for (int a = 0; a < RRHK_MAX_ACTIONS; ++a) if (placed[p][a]) { rrhk.buttons[p][a] = place[p][a]; placed[p][a] = false; }
}

/* The preferences are read (saved_button says what they held, a former file's button differs from the table's): whose page is it? */
static void place_settle(void) {
    for (int p = 0; p < RRHK_MAX_PLAYERS; ++p) {
        bool theirs = false;
        for (int a = 0; a < rrhk.machine->action_count; ++a)
            if (saved_button[p][a] && (layout(p, a) || face((int)rrhk.buttons[p][a]))) theirs = true;
        for (int a = 0; a < rrhk.machine->action_count; ++a) {
            placed[p][a] = !theirs && !saved_button[p][a] && layout(p, a);
            if (theirs && !saved_button[p][a]) rrhk.buttons[p][a] = former_place(p, a);
        }
        place_follow(p);
    }
}

/* ---- the gun's buttons on the pad (RrhkUi.pointer_pad): one set for every pad, each player's pad with its own letters ---- */
int rrhk_gun_role_button(int p, int role) {
    return gun_placed[role] && p >= 0 && p < RRHK_MAX_PLAYERS ? rrhk_letter_at(letters[p], rrhk.pointer_pad[role]) : rrhk.pointer_pad[role];
}
static const int gun_table[RRHK_GUN_PAD_ROLES] = {
    [RRHK_GUN_PAD_FIRE] = SDL_CONTROLLER_BUTTON_A, [RRHK_GUN_PAD_AUX] = SDL_CONTROLLER_BUTTON_B, [RRHK_GUN_PAD_SECONDARY] = SDL_CONTROLLER_BUTTON_X,
    [RRHK_GUN_PAD_PRECISE] = SDL_CONTROLLER_BUTTON_LEFTSHOULDER, [RRHK_GUN_PAD_RELOAD] = SDL_CONTROLLER_BUTTON_Y};
static void gun_settle(const bool saved[RRHK_GUN_PAD_ROLES]) {
    bool theirs = false;
    for (int r = 0; r < RRHK_GUN_PAD_ROLES; ++r) if (saved[r] && (face(gun_table[r]) || face(rrhk.pointer_pad[r]))) theirs = true;
    for (int r = 0; r < RRHK_GUN_PAD_ROLES; ++r) gun_placed[r] = !theirs && !saved[r] && face(gun_table[r]);
}
/* The player changes one of them: those of the pad in hand (player 1's, the page's) are theirs from now on. One bit per role to write. */
unsigned rrhk_gun_buttons_theirs(void) {
    unsigned kept = 0;
    for (int r = 0; r < RRHK_GUN_PAD_ROLES; ++r) if (gun_placed[r]) {
        rrhk.pointer_pad[r] = rrhk_gun_role_button(0, r);
        gun_placed[r] = false; kept |= 1u << r;
    }
    return kept;
}
