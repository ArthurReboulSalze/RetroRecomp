/* A virtual SDL pad for the checks of the « Acts as » rows (rrhk_pad_mouse.inc), in the program of each computer that has one. Included by their
 * *_pad_mouse.inc. Original Retro-Recomp code, MIT. */
uint16_t rrhk_local_pad_word(int player, uint64_t frame);
void rrhk_open_pads(void);

#define PM_CHECK(condition) do { if (!(condition)) { fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #condition); ++failures; } } while (0)
static SDL_Joystick *pm_pad;
static void pm_axis(int value) { SDL_JoystickSetVirtualAxis(pm_pad, SDL_CONTROLLER_AXIS_LEFTX, (Sint16)value); SDL_JoystickUpdate(); }
static void pm_button(int button, int down) { SDL_JoystickSetVirtualButton(pm_pad, button, (Uint8)down); SDL_JoystickUpdate(); }
static bool pm_plug(void) {
    if (SDL_InitSubSystem(SDL_INIT_GAMECONTROLLER) != 0) return false;
    const int index = SDL_JoystickAttachVirtual(SDL_JOYSTICK_TYPE_GAMECONTROLLER, SDL_CONTROLLER_AXIS_MAX, SDL_CONTROLLER_BUTTON_MAX, 0);
    pm_pad = index < 0 ? NULL : SDL_JoystickOpen(index);
    if (!pm_pad) return false;
    rrhk_ui()->pads[0] = SDL_GameControllerOpen(index);
    for (int a = 0; a < rrhk_adapter()->action_count; ++a) rrhk_ui()->buttons[0][a] = rrhk_adapter()->actions[a].pad[0];
    return rrhk_ui()->pads[0] != NULL;
}
static void pm_unplug(void) {
    SDL_GameControllerClose(rrhk_ui()->pads[0]); rrhk_ui()->pads[0] = NULL;
    SDL_JoystickClose(pm_pad); pm_pad = NULL;
    SDL_JoystickDetachVirtual(0); SDL_QuitSubSystem(SDL_INIT_GAMECONTROLLER);
}
static const RrhkPadRow *pm_row(int player) {
    for (int i = 0; i < rrhk_adapter()->pad_row_count; ++i) if (rrhk_adapter()->pad_rows[i].player == player) return &rrhk_adapter()->pad_rows[i];
    return NULL;
}
/* Ctrl+Alt+J (RrhkMachine.swap; Arthur, 30 December 2026): the row's next value at each press, said in a plate; the press is the kit's, and nothing of it the machine's. */
static bool key_event(SDL_EventType type, SDL_Scancode scan, SDL_Keymod mod);
static void pm_swap_checks(int count) {      /* how many values the key goes round: two on a computer, whose « Both » is chosen on the row */
    const RrhkMachine *m = rrhk_adapter();
    const RrhkPadRow *row = pm_row(1);
    static const char *const said[] = {"Pad: joystick", "Pad: mouse", "Pad: both"};
    const SDL_Keymod chord = (SDL_Keymod)(KMOD_LCTRL | KMOD_LALT);
    PM_CHECK(m->swap && row && row->swapped && row->count == 3);
    if (!m->swap || !row) return;
    rrhk_options_init(L"Padkeys");
    in_session = is_guest = guest_keyboard = false; rrhk_ui()->menu = 0; row->set(count - 1); frame(0, 0);
    for (int i = 0; i < 2 * count; ++i) { m->swap->press(); PM_CHECK(row->get() == i % count && !strcmp(rrhk_ui()->status, said[i % count])); }
    for (int typing = 0; typing < 2; ++typing) {                        /* while the game has the whole keyboard too */
        guest_keyboard = typing != 0; frame(0, 0);
        PM_CHECK(rrhk_swap_key(SDL_SCANCODE_J, chord) && !rrhk_swap_key(SDL_SCANCODE_J, KMOD_LCTRL) && !rrhk_swap_key(SDL_SCANCODE_K, chord));
        PM_CHECK(!key_event(SDL_KEYDOWN, SDL_SCANCODE_J, chord));       /* not consumed: the kit acts on it */
        SDL_SetModState(chord); frame(0, 0);
        bool any = false;
        for (int k = 0; k < 128; ++k) any |= given[k] != 0;
        PM_CHECK(!any);
        SDL_SetModState(KMOD_NONE); key_event(SDL_KEYUP, SDL_SCANCODE_J, KMOD_NONE);
    }
    guest_keyboard = false;
    in_session = is_guest = true; ports = 2; row->set(0); m->swap->press(); PM_CHECK(row->get() == 0 && strcmp(rrhk_ui()->status, said[1]));      /* a guest with a port of their own */
    ports = 1; m->swap->press(); PM_CHECK(row->get() == 1);
    in_session = is_guest = false; ports = 2; row->set(0); frame(0, 0);
}
