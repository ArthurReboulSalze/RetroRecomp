/* The keys of the Amiga's consoles with a disc drive (rrhk_amiga_cd.inc; Arthur, 30 December 2026): Retro-Recomp's are direct, as on a console; a computer's
 * window only while the player gave the whole keyboard to the game (Ctrl+Alt+K). Included by adapters.c. Original Retro-Recomp code, MIT. */
#define CK_CHECK(...) ((__VA_ARGS__) ? (void)0 : (void)(++failures, fprintf(stderr, "FAIL cd_keys.inc:%d %s\n", __LINE__, #__VA_ARGS__)))
static bool ck_press(Uint8 *held, SDL_Scancode scan, SDL_Keymod mod) {      /* true: the kit never sees it */
    held[SDL_SCANCODE_LCTRL] = (mod & KMOD_CTRL) != 0; held[SDL_SCANCODE_LSHIFT] = (mod & KMOD_SHIFT) != 0; SDL_SetModState(mod);
    const bool taken = key_event(SDL_KEYDOWN, scan, mod);
    held[scan] = 1; frame(0, 0);
    return taken;
}
static void ck_release(Uint8 *held, SDL_Scancode scan) {
    held[scan] = held[SDL_SCANCODE_LCTRL] = held[SDL_SCANCODE_LSHIFT] = 0; SDL_SetModState(KMOD_NONE);
    key_event(SDL_KEYUP, scan, KMOD_NONE); frame(0, 0);
}
static bool ck_only(int raw) {              /* the one raw key the machine has; -1: none */
    for (int k = 0; k < 128; ++k) if (given[k] != (k == raw)) return false;
    return true;
}
void rrhk_options_init(const wchar_t *console);
static bool ck_hotkey(const wchar_t *row, int key) {      /* the row's keys as the player's file holds them, read again */
    static wchar_t file[4096];
    if (!rrhk_ui()->ini_file[0] && !file[0]) {
        char *folder = SDL_GetBasePath();
        char path[4096];
        snprintf(path, sizeof path, "%s%s-keys.ini", folder ? folder : "", rrhk_adapter()->console_name);
        SDL_free(folder);
        if (!rr_from_utf8(path, file, 4096)) return false;
        rr_remove(file);
    }
    if (file[0]) wcscpy(rrhk_ui()->ini_file, file);
    for (int i = 0; i < 3; ++i) {
        wchar_t entry[48], value[16];
        swprintf(entry, 48, L"%ls_key%d", row, i); swprintf(value, 16, L"%d", i ? 0 : key);
        if (!rr_ini_set(L"Padkeys.Options", entry, value, rrhk_ui()->ini_file)) return false;
    }
    rrhk_options_init(L"Padkeys");
    return true;
}
static void cd_keys_checks(Uint8 *held) {
    map_one(0, up, 0);
    rrhk_ui()->menu = 0; input_focus = true; guest_keyboard = in_session = false;
    memset(held, 0, SDL_NUM_SCANCODES); SDL_SetModState(KMOD_NONE); frame(0, 0);
    CK_CHECK(!rrhk_adapter()->keyboard_pad && !rrhk_fkeys_guest());         /* the kit takes it for a console: every key of its own is direct */
    for (int f = 0; f < 12; ++f) {
        const SDL_Scancode scan = (SDL_Scancode)(SDL_SCANCODE_F1 + f);
        const bool taken = ck_press(held, scan, KMOD_NONE);
        CK_CHECK(taken == (f == 10) && ck_only(-1));                        /* F11, the pause, is the adapter's */
        if (f == 10) rrhk_ui()->paused = false;
        CK_CHECK(f == 4 ? rrhk_adapter()->fast_forward() : !rrhk_adapter()->fast_forward());
        ck_release(held, scan);
    }
    static const SDL_Scancode letters[] = {SDL_SCANCODE_M, SDL_SCANCODE_TAB, SDL_SCANCODE_GRAVE};
    for (int i = 0; i < 3; ++i) { CK_CHECK(!ck_press(held, letters[i], KMOD_NONE) && ck_only(-1)); ck_release(held, letters[i]); }
    CK_CHECK(!ck_press(held, SDL_SCANCODE_P, KMOD_NONE) && ck_only(0x19)); ck_release(held, SDL_SCANCODE_P);      /* the others are the Amiga's */
    /* one the player gave a row of the kit (Quick save on P) is the kit's alone, the whole keyboard to the game apart */
    CK_CHECK(!rrhk_moved_key(SDL_SCANCODE_P, KMOD_NONE) && ck_hotkey(L"quick_save", SDL_SCANCODE_P) && rrhk_moved_key(SDL_SCANCODE_P, KMOD_NONE));
    CK_CHECK(!ck_press(held, SDL_SCANCODE_P, KMOD_NONE) && ck_only(-1)); ck_release(held, SDL_SCANCODE_P);
    guest_keyboard = true; frame(0, 0); ck_press(held, SDL_SCANCODE_P, KMOD_NONE); CK_CHECK(ck_only(0x19)); ck_release(held, SDL_SCANCODE_P); guest_keyboard = false; frame(0, 0);
    CK_CHECK(ck_hotkey(L"quick_save", SDL_SCANCODE_F8) && !rrhk_moved_key(SDL_SCANCODE_P, KMOD_NONE));
    /* Ctrl gives a function key to the game, without that Ctrl; Ctrl+F4 is the kit's frame, as on every console, so F4 is with Shift too */
    for (int f = 0; f < 10; ++f) {
        const SDL_Scancode scan = (SDL_Scancode)(SDL_SCANCODE_F1 + f);
        const SDL_Keymod with = f == 3 ? (SDL_Keymod)(KMOD_LCTRL | KMOD_LSHIFT) : KMOD_LCTRL;
        CK_CHECK(ck_press(held, scan, with) && given[0x50 + f] && !given[0x63] && !rrhk_adapter()->fast_forward());
        held[SDL_SCANCODE_LCTRL] = 0; SDL_SetModState((SDL_Keymod)(with & KMOD_SHIFT)); frame(0, 0);
        CK_CHECK(given[0x50 + f] && !rrhk_adapter()->fast_forward());       /* Ctrl let go first: still the game's */
        ck_release(held, scan);
        CK_CHECK(ck_only(-1));
    }
    CK_CHECK(rrhk_frame_key(SDL_SCANCODE_F4, KMOD_LCTRL) && !ck_press(held, SDL_SCANCODE_F4, KMOD_LCTRL)); ck_release(held, SDL_SCANCODE_F4);
    rrhk_ui()->menu = RRHK_MENU_OPTIONS; CK_CHECK(!ck_press(held, SDL_SCANCODE_F2, KMOD_LCTRL) && ck_only(-1)); ck_release(held, SDL_SCANCODE_F2); rrhk_ui()->menu = 0;
    /* a window that loses the focus holds none */
    ck_press(held, SDL_SCANCODE_F1, KMOD_LCTRL);
    { SDL_Event e = {.type = SDL_WINDOWEVENT}; bool running = true; e.window.event = SDL_WINDOWEVENT_FOCUS_LOST; rrhk_adapter()->event(&e, &running); e.window.event = SDL_WINDOWEVENT_FOCUS_GAINED; rrhk_adapter()->event(&e, &running); }
    held[SDL_SCANCODE_F1] = held[SDL_SCANCODE_LCTRL] = 0; SDL_SetModState(KMOD_NONE); frame(0, 0); CK_CHECK(ck_only(-1)); key_event(SDL_KEYUP, SDL_SCANCODE_F1, KMOD_NONE);
    /* the whole keyboard to the game: a computer's window, as on the Amiga 500 */
    guest_keyboard = true; frame(0, 0);
    CK_CHECK(rrhk_adapter()->keyboard_pad && rrhk_fkeys_guest());
    CK_CHECK(ck_press(held, SDL_SCANCODE_F1, KMOD_NONE) && ck_only(0x50)); ck_release(held, SDL_SCANCODE_F1);
    CK_CHECK(!ck_press(held, SDL_SCANCODE_F8, KMOD_LCTRL) && !given[0x57]); ck_release(held, SDL_SCANCODE_F8);
    ck_press(held, SDL_SCANCODE_M, KMOD_NONE); CK_CHECK(ck_only(0x37)); ck_release(held, SDL_SCANCODE_M);
    guest_keyboard = false; frame(0, 0);
    CK_CHECK(!rrhk_adapter()->keyboard_pad && !rrhk_fkeys_guest());
}
