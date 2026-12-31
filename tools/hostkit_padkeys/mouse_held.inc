/* What holds a control of the pad that stands for the mouse (rrhk_computer.inc). Included by adapters.c, in every computer's program: the
 * real adapter and kit, a virtual SDL pad. In a match this PC's part is rrc_held: with the controls on the keyboard it is the kit's own
 * answer (rrhk_action_held), and while the host types (Ctrl+Alt+K) or holds a Ctrl+Alt chord the pad's part of that answer, a button that
 * the kit keeps from the game included. Alone, the mouse is read from the pad word (player_mouse), never through rrc_held: checked beside
 * it, so that both follow one rule. Original Retro-Recomp code, MIT. */
uint16_t rrhk_local_pad_word(int player, uint64_t frame);
void rrhk_pad_hide(int player, unsigned pad);
void rrhk_pad_hide_held(int player);
bool rrhk_options_event(const SDL_Event *event, int *menu, bool binding_capture);

#define MH_CHECK(condition, name) do { if (!(condition)) { fprintf(stderr, "FAIL %s:%d: %s: %s\n", __FILE__, __LINE__, name, #condition); ++failures; } } while (0)
static const int mh_controls[6] = {RRC_UP, RRC_DOWN, RRC_LEFT, RRC_RIGHT, RRC_BUTTON_A, RRC_BUTTON_B};
static SDL_Joystick *mh_pad;
static void mh_button(int button, int down) { SDL_JoystickSetVirtualButton(mh_pad, button, (Uint8)down); SDL_JoystickUpdate(); }
/* The same press as the kit hears it: the pad and its event. The menu it asks for, if any. */
static void mh_press(int button, int down) {
    SDL_Event e;
    int menu = 0;
    mh_button(button, down);
    memset(&e, 0, sizeof e);
    e.type = down ? SDL_CONTROLLERBUTTONDOWN : SDL_CONTROLLERBUTTONUP;
    e.cbutton.which = SDL_JoystickInstanceID(mh_pad); e.cbutton.button = (Uint8)button; e.cbutton.state = down ? SDL_PRESSED : SDL_RELEASED;
    rrhk_options_event(&e, &menu, false);
}
/* The host types, or not: rrc_held and the kit's answer, no key being held. */
static void mh_same(int action, int want, const char *name) {
    for (int way = 0; way < 3; ++way) {
        session_typing = way == 1; SDL_SetModState(way == 2 ? KMOD_LCTRL | KMOD_LALT : KMOD_NONE);
        MH_CHECK(!!rrc_held(action) == want && rrhk_action_held(0, action) == (want != 0), name);
    }
    session_typing = false; SDL_SetModState(KMOD_NONE);
}
static int mh_alone(int action) {
    static uint64_t n;
    ca.pad[0] = rrhk_local_pad_word(0, ++n);
    if (action == RRC_BUTTON_A || action == RRC_BUTTON_B) return player_mouse(action == RRC_BUTTON_A ? RETRO_DEVICE_ID_MOUSE_LEFT : RETRO_DEVICE_ID_MOUSE_RIGHT, 0);
    return player_mouse(action == RRC_LEFT || action == RRC_RIGHT ? RETRO_DEVICE_ID_MOUSE_X : RETRO_DEVICE_ID_MOUSE_Y, 0) != 0;
}

static void mouse_held_checks(Uint8 *held) {
    RrhkUi *ui = rrhk_ui();
    SDL_GameControllerButton kept[6];
    if (SDL_InitSubSystem(SDL_INIT_GAMECONTROLLER) != 0) { MH_CHECK(!"controllers", SDL_GetError()); return; }
    const int index = SDL_JoystickAttachVirtual(SDL_JOYSTICK_TYPE_GAMECONTROLLER, SDL_CONTROLLER_AXIS_MAX, SDL_CONTROLLER_BUTTON_MAX, 0);
    mh_pad = index < 0 ? NULL : SDL_JoystickOpen(index);
    if (!mh_pad) { MH_CHECK(!"a virtual pad", SDL_GetError()); return; }
    ui->pads[0] = SDL_GameControllerOpen(index);
    memset(held, 0, SDL_NUM_SCANCODES); SDL_SetModState(KMOD_NONE);
    map_one(0, RRC_UP, 0);
    guest_keyboard = mouse_grab = in_session = false; input_focus = true; ui->menu = 0; ui->autofire = 0;
    for (int i = 0; i < 6; ++i) { kept[i] = ui->buttons[0][mh_controls[i]]; ui->buttons[0][mh_controls[i]] = rrhk_adapter()->actions[mh_controls[i]].pad[0]; }
    for (int i = 0; i < 6; ++i) {
        const int action = mh_controls[i], button = ui->buttons[0][action];
        const SDL_Scancode key = ui->keys[0][action];
        const char *name = rrhk_adapter()->actions[action].name;
        const bool keyed = key != SDL_SCANCODE_UNKNOWN;      /* the Spectrum's Fire 2 has no key by default */
        MH_CHECK((keyed || action == RRC_BUTTON_B) && button >= 0 && button < SDL_CONTROLLER_BUTTON_MAX, name);
        in_session = true;
        /* the default settings, the controls on the keyboard: the kit's answer, whatever holds the control */
        for (int way = 0; way < 4; ++way) {
            if ((way & 1) && !keyed) continue;
            held[key] = way & 1; mh_button(button, way >> 1);
            MH_CHECK(!!rrc_held(action) == (way != 0) && rrhk_action_held(0, action) == (way != 0), name);
        }
        /* the host types, or holds a chord: its key is no control, the pad still is */
        for (int way = 0; way < 2; ++way) {
            session_typing = !way; SDL_SetModState(way ? KMOD_LCTRL | KMOD_LALT : KMOD_NONE);
            held[key] = keyed; mh_button(button, 0); MH_CHECK(!rrc_held(action), name);
            mh_button(button, 1); MH_CHECK(rrc_held(action), name);
        }
        session_typing = false; SDL_SetModState(KMOD_NONE); held[key] = 0;
        /* a button the kit keeps from the game: one that answered its question, one of a combination that acted; then the game's again */
        mh_same(action, 1, name);
        rrhk_pad_hide_held(0); mh_same(action, 0, name);
        mh_button(button, 0); mh_same(action, 0, name); mh_button(button, 1); mh_same(action, 1, name);
        rrhk_pad_hide(0, 1u << button | 1u << SDL_CONTROLLER_BUTTON_GUIDE); mh_same(action, 0, name);
        mh_button(button, 0); mh_same(action, 0, name); mh_button(button, 1); mh_same(action, 1, name);
        mh_button(button, 0);
        /* alone: the keys and the pad move the mouse; with the whole keyboard given to the computer, or in a chord, the pad alone does */
        in_session = false;
        for (int way = 0; way < 3; ++way) {
            guest_keyboard = way == 1; SDL_SetModState(way == 2 ? KMOD_LCTRL | KMOD_LALT : KMOD_NONE); mouse_game = true;
#ifdef RR_CD_HARNESS
            cd_keys_owner();                /* what its loop does; a console whose keys are direct has no chord to leave its controls out of */
            const bool keys_play = way != 1;
#else
            const bool keys_play = way == 0;
#endif
            MH_CHECK(!mh_alone(action), name);
            held[key] = keyed; MH_CHECK(mh_alone(action) == (keyed && keys_play), name);
            held[key] = 0; mh_button(button, 1); MH_CHECK(mh_alone(action) == 1, name);
            mh_button(button, 0);
        }
        guest_keyboard = mouse_game = false; SDL_SetModState(KMOD_NONE); ca.pad[0] = 0;
    }
    /* a click bound to a trigger, or to a direction of a stick, clicks for a match as it does alone (the kit's own names for them, past SDL's buttons) */
    SDL_JoystickSetVirtualAxis(mh_pad, SDL_CONTROLLER_AXIS_TRIGGERLEFT, -32768); SDL_JoystickSetVirtualAxis(mh_pad, SDL_CONTROLLER_AXIS_TRIGGERRIGHT, -32768);
    SDL_JoystickUpdate();
    for (int i = 0; i < 9; ++i) {
        static const struct { int button; int axis, pushed, rest; } bound[3] = {{(int)RRHK_PAD_LEFT_TRIGGER, SDL_CONTROLLER_AXIS_TRIGGERLEFT, 32767, -32768},
            {(int)RRHK_PAD_RIGHT_TRIGGER, SDL_CONTROLLER_AXIS_TRIGGERRIGHT, 32767, -32768}, {(int)RRHK_PAD_RSTICK_LEFT, SDL_CONTROLLER_AXIS_RIGHTX, -32768, 0}};
        const int action = mh_controls[(const int[3]){2, 4, 5}[i / 3]];      /* a direction of the mouse, then its two buttons */
        const char *name = rrhk_adapter()->actions[action].name;
        const SDL_GameControllerButton had = ui->buttons[0][action];
        ui->buttons[0][action] = (SDL_GameControllerButton)bound[i % 3].button;
        for (int pushed = 0; pushed < 2; ++pushed) {
            SDL_JoystickSetVirtualAxis(mh_pad, bound[i % 3].axis, (Sint16)(pushed ? bound[i % 3].pushed : bound[i % 3].rest)); SDL_JoystickUpdate();
            in_session = true;
            for (int way = 0; way < 3; ++way) {
                session_typing = way == 1; SDL_SetModState(way == 2 ? KMOD_LCTRL | KMOD_LALT : KMOD_NONE);
                MH_CHECK(!!rrc_held(action) == pushed, name);
            }
            session_typing = false; SDL_SetModState(KMOD_NONE);
            mouse_game = true;
            if (action == RRC_BUTTON_A || action == RRC_BUTTON_B) {
                RrhkPointer local;
                MH_CHECK(x_session_mouse(&local) && (action == RRC_BUTTON_A ? local.fire : local.aux) == (pushed != 0), name);
            }
            in_session = false;
            MH_CHECK(!!mh_alone(action) == pushed, name);
            mouse_game = false; ca.pad[0] = 0;
        }
        SDL_JoystickSetVirtualAxis(mh_pad, bound[i % 3].axis, (Sint16)bound[i % 3].rest); SDL_JoystickUpdate();
        ui->buttons[0][action] = had;
    }
    /* the combination that opens the menu, given two buttons by the player (Back and Button A's): the menu's until both are let go */
    {
        const int a = ui->buttons[0][RRC_BUTTON_A];
        const size_t room = sizeof ui->ini_file / sizeof ui->ini_file[0];
        FILE *f = rr_executable_directory(ui->ini_file, room - 32) ? rr_fopen(wcscat(ui->ini_file, L"/mouse-held.ini"), L"wb") : NULL;
        MH_CHECK(f, "menu");
        if (f) { fprintf(f, "[Padkeys.Options]\noptions_pad=%u\n", 1u << a | 1u << SDL_CONTROLLER_BUTTON_BACK); fclose(f); }
        rrhk_options_init(L"Padkeys");
        in_session = true;
        mh_press(SDL_CONTROLLER_BUTTON_BACK, 1); mh_same(RRC_BUTTON_A, 0, "menu");
        mh_press(a, 1); mh_same(RRC_BUTTON_A, 0, "menu");
        mh_press(SDL_CONTROLLER_BUTTON_BACK, 0); mh_same(RRC_BUTTON_A, 0, "menu");
        mh_press(a, 0); mh_same(RRC_BUTTON_A, 0, "menu");
        mh_press(a, 1); mh_same(RRC_BUTTON_A, 1, "menu"); mh_press(a, 0);
        in_session = false;
        ui->ini_file[0] = 0;
        rrhk_options_init(L"Padkeys");
    }
    for (int i = 0; i < 6; ++i) ui->buttons[0][mh_controls[i]] = kept[i];
    SDL_GameControllerClose(ui->pads[0]); ui->pads[0] = NULL;
    SDL_JoystickClose(mh_pad); mh_pad = NULL;
    SDL_JoystickDetachVirtual(0); SDL_QuitSubSystem(SDL_INIT_GAMECONTROLLER);
}
