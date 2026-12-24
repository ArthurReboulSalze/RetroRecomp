/* The Atari ST's « Acts as » row: player 1's pad as the mouse, alone and in a match. Included by adapters.c, inside the ST's program: the
 * real adapter and kit, a virtual SDL pad, what the machine is given in `given` (901 port 1, 900 port 0, 902 and 903 the mouse's movement,
 * 904 its buttons). Original Retro-Recomp code, MIT. */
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
    for (int a = 0; a <= S_START; ++a) rrhk_ui()->buttons[0][a] = s_actions[a].pad[0];
    return rrhk_ui()->pads[0] != NULL;
}
static void pm_unplug(void) {
    SDL_GameControllerClose(rrhk_ui()->pads[0]); rrhk_ui()->pads[0] = NULL;
    SDL_JoystickClose(pm_pad); pm_pad = NULL;
    SDL_JoystickDetachVirtual(0); SDL_QuitSubSystem(SDL_INIT_GAMECONTROLLER);
}
/* One frame alone: this PC's pad word, as the kit reads it. */
static void pm_alone(void) { static uint64_t n; frame(rrhk_local_pad_word(0, ++n), 0); }
/* This PC's part of a match's frame (its LOCAL), and the machine given a frame of the match (the RUN). */
static uint16_t pm_local(RrhkPointer *pointer) {
    static uint64_t n;
    const uint16_t word = rrhk_local_pad_word(0, ++n);
    if (!rrhk_adapter()->session_mouse(pointer)) *pointer = (RrhkPointer){.x = -1, .y = -1, .offscreen = true};
    return word;
}
static void pm_run(uint16_t p1, uint16_t p2, RrhkPointer pointer) { run_pointer = pointer; frame(p1, p2); }

static void pad_mouse_checks(void) {
    const RrhkPadRow *row = rrhk_adapter()->pad_rows;
    static uint8_t one[sizeof given];
    RrhkPointer moved, other;
    PM_CHECK(rrhk_adapter()->pad_row_count == 1 && row->player == 1 && row->count == 2);
    remove("pad-mode.cfg");
    s_pad_mode_load();
    PM_CHECK(row->get() == 0);                                              /* the joystick, for every game, until the player chooses */
    if (!pm_plug()) { PM_CHECK(!"a virtual pad"); return; }
    guest_keyboard = in_session = mouse_grab = false; input_focus = true; rrhk_ui()->menu = 0;

    /* alone, the joystick: as before the row */
    pm_axis(-32000); pm_button(SDL_CONTROLLER_BUTTON_A, 1); pm_alone();
    PM_CHECK(given[901] == (RR_ST_JOY_LEFT | RR_ST_JOY_FIRE) && !given[902] && !given[904]);
    /* alone, the mouse: the stick moves it, A is its left button, B the right one, Start stays Return, the joystick rests */
    row->set(1); pm_alone();
    PM_CHECK(!given[901] && (int8_t)given[902] < 0 && !given[903] && given[904] == 1);
    PM_CHECK(!strcmp(rrhk_adapter()->pad_default(0, S_FIRE), "Left click") && !rrhk_adapter()->pad_default(1, S_FIRE));      /* and the page says so */
    pm_axis(0); pm_button(SDL_CONTROLLER_BUTTON_A, 0); pm_button(SDL_CONTROLLER_BUTTON_B, 1); pm_button(SDL_CONTROLLER_BUTTON_START, 1); pm_alone();
    PM_CHECK(!given[901] && !given[902] && given[904] == 2 && given[RETROK_RETURN] == 1);
    pm_button(SDL_CONTROLLER_BUTTON_B, 0); pm_button(SDL_CONTROLLER_BUTTON_START, 0);
    pm_button(SDL_CONTROLLER_BUTTON_DPAD_DOWN, 1); pm_alone();
    PM_CHECK(!given[901] && !given[902] && (int8_t)given[903] > 0);
    pm_button(SDL_CONTROLLER_BUTTON_DPAD_DOWN, 0);
    frame(0, 1u << S_FIRE);
    PM_CHECK(!given[901] && given[900] == RR_ST_JOY_FIRE);                  /* player 2's joystick is not concerned */
    /* kept for the game; a damaged file is the default */
    s_pad_mouse = false; s_pad_mode_load();
    PM_CHECK(row->get() == 1);
    { FILE *f = fopen("pad-mode.cfg", "wb"); fputs("pad=7\n", f); fclose(f); }
    mouse_game = false; s_pad_mode_load();
    PM_CHECK(row->get() == 0);
    /* a game whose conversion says the mouse (RR_ST_MOUSE_GAME) starts as it, a damaged file included; the player's Joystick is kept */
    mouse_game = true; s_pad_mode_load();
    PM_CHECK(row->get() == 1);
    remove("pad-mode.cfg"); mouse_game = true; s_pad_mode_load(); pm_axis(-32000); pm_alone();
    PM_CHECK(row->get() == 1 && !given[901] && (int8_t)given[902] < 0);
    row->set(0); mouse_game = true; s_pad_mode_load(); pm_alone();
    PM_CHECK(row->get() == 0 && given[901] == RR_ST_JOY_LEFT && !given[902]);
    pm_axis(0); mouse_game = false;

    /* a match: the pad that is the mouse sends the mouse, and says that its directions and Button A are not the joystick's */
    in_session = true; is_guest = false; ports = 2;
    row->set(1); pm_axis(-32000); pm_button(SDL_CONTROLLER_BUTTON_A, 1);
    const uint16_t word = pm_local(&moved);
    PM_CHECK(moved.x < 0 && moved.fire && moved.secondary && !moved.offscreen && word == (1u << S_LEFT | 1u << S_FIRE));
    pm_axis(0); pm_button(SDL_CONTROLLER_BUTTON_A, 0);
    PM_CHECK(pm_local(&other) == 0 && !other.x && !other.fire && !other.secondary);      /* at rest it holds nobody's joystick */
    pm_button(SDL_CONTROLLER_BUTTON_B, 1);                                  /* the right click alone: the joystick has no second button to rest */
    pm_local(&other); PM_CHECK(other.aux && !other.secondary);
    pm_button(SDL_CONTROLLER_BUTTON_B, 0);
    /* the same frame given to two PCs whose own rows, pads and roles differ: the same machine */
    for (int way = 0; way < 8; ++way) {
        row->set(way & 1); is_guest = (way & 2) != 0; ports = way & 4 ? 1 : 2;
        pm_axis(way & 1 ? 32000 : 0); pm_button(SDL_CONTROLLER_BUTTON_B, way & 1);
        pm_run(word, 1u << S_UP, moved);
        if (!way) memcpy(one, given, sizeof one);
        PM_CHECK(!memcmp(one, given, sizeof one));
        PM_CHECK(!given[901] && given[900] == RR_ST_JOY_UP && (int8_t)given[902] == moved.x && given[904] == 1);
        pm_run(word, 0, (RrhkPointer){.x = -1, .y = -1, .offscreen = true});       /* a joystick seat's frame, whatever this PC's row */
        PM_CHECK(given[901] == (RR_ST_JOY_LEFT | RR_ST_JOY_FIRE) && !given[902] && !given[904]);
    }
    /* the keys bound to player 1's controls are the mouse too, but not while the host types (Ctrl+Alt+K): then its pad alone is */
    Uint8 *typed = (Uint8 *)SDL_GetKeyboardState(NULL);
    const SDL_Scancode click = rrhk_ui()->keys[0][S_FIRE], go = rrhk_ui()->keys[0][S_LEFT];
    row->set(1); is_guest = false; ports = 2; pm_axis(0); pm_button(SDL_CONTROLLER_BUTTON_B, 0);
    typed[click] = typed[go] = 1;
    pm_local(&moved); PM_CHECK(click && go && moved.fire && moved.x < 0 && moved.secondary);
    session_typing = true;
    pm_local(&moved); PM_CHECK(!moved.fire && !moved.x && !moved.secondary);
    pm_button(SDL_CONTROLLER_BUTTON_A, 1); pm_local(&moved); PM_CHECK(moved.fire && !moved.x && moved.secondary);
    pm_button(SDL_CONTROLLER_BUTTON_A, 0); session_typing = false; typed[click] = typed[go] = 0;
    /* one controller per player: the machine's mouse is the host's, so a guest's pad stays its joystick; shared controls carry it */
    row->set(1); is_guest = true; pm_axis(-32000); pm_button(SDL_CONTROLLER_BUTTON_B, 0);
    ports = 2; PM_CHECK(pm_local(&moved) == 1u << S_LEFT && moved.offscreen);
    ports = 1; pm_local(&moved); PM_CHECK(moved.x < 0 && moved.secondary);

    pm_axis(0); in_session = is_guest = false; ports = 2; run_pointer = (RrhkPointer){.x = -1, .y = -1, .offscreen = true};
    s_pad_mouse = mouse_game = false; remove("pad-mode.cfg");
    pm_unplug();
    for (int a = 0; a <= S_START; ++a) rrhk_ui()->buttons[0][a] = SDL_CONTROLLER_BUTTON_INVALID;
    frame(0, 0);
}

/* `pad-page <file> <0 or 1> <row>`: player 1's gamepad page with the row at that value, the real kit's drawing, saved as a BMP. Nothing shown. */
static int pad_page(const char *file, int value, int selected) {
    SDL_Window *window = SDL_CreateWindow("page", 0, 0, 1024, 768, SDL_WINDOW_HIDDEN);
    SDL_Renderer *renderer = window ? SDL_CreateRenderer(window, -1, SDL_RENDERER_SOFTWARE) : NULL;
    if (!renderer || !rr_menu_init(renderer) || !pm_plug()) return 2;
    rrhk_options_init(L"Padkeys"); rrhk_options_keyboard(rrhk_adapter()->console_name, rrhk_adapter()->machine_fkeys);
    s_pad_mouse = value != 0;
    rrhk_ui()->menu = RRHK_MENU_CONTROLS; rrhk_ui()->player = 0; rrhk_ui()->gamepad_page = 1; rrhk_ui()->row = selected;
    SDL_SetRenderDrawColor(renderer, 0, 0, 0, 255); SDL_RenderClear(renderer);
    rrhk_menu_draw(renderer);
    int w, h; SDL_GetRendererOutputSize(renderer, &w, &h);
    SDL_Surface *picture = SDL_CreateRGBSurfaceWithFormat(0, w, h, 32, SDL_PIXELFORMAT_ARGB8888);
    const int ok = picture && SDL_RenderReadPixels(renderer, NULL, picture->format->format, picture->pixels, picture->pitch) == 0 && SDL_SaveBMP(picture, file) == 0;
    pm_unplug();
    return ok ? 0 : 3;
}
