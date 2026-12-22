/* The Amiga's « Acts as » row: player 1's pad as the mouse, alone and in a match; the checks of atarist_pad_mouse.inc, with the Amiga's port 1
 * and its « Mouse port ». Included by adapters.c, inside the Amiga's program: the real adapter and kit, a virtual SDL pad; `given[200]` is the
 * joystick of port 2 (player 1's), `port1` what the guest reads of port 1 (adapters.c). Original Retro-Recomp code, MIT. */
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
    for (int a = 0; a <= A_START; ++a) rrhk_ui()->buttons[0][a] = rrhk_adapter()->actions[a].pad[0];
    return rrhk_ui()->pads[0] != NULL;
}
static void pm_unplug(void) {
    SDL_GameControllerClose(rrhk_ui()->pads[0]); rrhk_ui()->pads[0] = NULL;
    SDL_JoystickClose(pm_pad); pm_pad = NULL;
    SDL_JoystickDetachVirtual(0); SDL_QuitSubSystem(SDL_INIT_GAMECONTROLLER);
}
static uint16_t pm_word(void) { static uint64_t n; return rrhk_local_pad_word(0, ++n); }
/* One frame alone: this PC's pad word, as the kit reads it, and player 2's. */
static void pm_alone(uint16_t p2) { port1.dx = port1.dy = 0; frame(pm_word(), p2); }
/* This PC's part of a match's frame (its LOCAL), and the machine given a frame of the match (the RUN). */
static uint16_t pm_local(RrhkPointer *pointer) {
    const uint16_t word = pm_word();
    if (!rrhk_adapter()->session_mouse(pointer)) *pointer = (RrhkPointer){.x = -1, .y = -1, .offscreen = true};
    return word;
}
static void pm_run(uint16_t p1, uint16_t p2, RrhkPointer pointer) { port1.dx = port1.dy = 0; run_pointer = pointer; frame(p1, p2); }
static const RrhkPadRow *pm_row(int player) {
    for (int i = 0; i < rrhk_adapter()->pad_row_count; ++i) if (rrhk_adapter()->pad_rows[i].player == player) return &rrhk_adapter()->pad_rows[i];
    return NULL;
}

static void pad_mouse_checks(void) {
    const RrhkPadRow *row = pm_row(1), *port = pm_row(2);
    PM_CHECK(port && port->count == 3);
#ifdef PADKEYS_CD32
    PM_CHECK(!row && !x_pad_is_mouse());                                    /* no row on a CD32 install: its pad keeps its seven buttons */
#else
    const RrhkPointer still = {.x = -1, .y = -1, .offscreen = true};
    RrhkPointer moved, other;
    PM_CHECK(row && row->count == 2);
    if (!row) return;
    remove("pad-mode.cfg");
    x_pad_mode_load();
    PM_CHECK(row->get() == 0);                                              /* the joystick, for every game, until the player chooses */
    if (!pm_plug()) { PM_CHECK(!"a virtual pad"); return; }
    guest_keyboard = in_session = mouse_grab = false; input_focus = true; rrhk_ui()->menu = 0;
    memset(&port1, 0, sizeof port1); a_set_port1_mode(RR_AMIGA_PORT1_FOLLOW, false);

    /* alone, the joystick: as before the row */
    pm_axis(-32000); pm_button(SDL_CONTROLLER_BUTTON_A, 1); pm_alone(0);
    PM_CHECK(given[200] == (RR_AMIGA_JOY_LEFT | RR_AMIGA_JOY_FIRE) && !port1.dx && !port1.left);
    /* alone, the mouse: the stick moves it, A is its left button, B the right one, Start stays Return, the joystick rests */
    row->set(1); pm_alone(0);
    PM_CHECK(!given[200] && !port1.joystick && port1.dx < 0 && !port1.dy && port1.left && !port1.right);
    PM_CHECK(!strcmp(rrhk_adapter()->pad_default(0, A_FIRE), "Left click") && !strcmp(rrhk_adapter()->pad_default(0, A_FIRE2), "Right click"));
    PM_CHECK(!strcmp(rrhk_adapter()->pad_default(0, A_START), "RETURN") && !rrhk_adapter()->pad_default(1, A_FIRE));      /* and the page says so */
    pm_axis(0); pm_button(SDL_CONTROLLER_BUTTON_A, 0); pm_button(SDL_CONTROLLER_BUTTON_B, 1); pm_button(SDL_CONTROLLER_BUTTON_START, 1); pm_alone(0);
    PM_CHECK(!given[200] && !port1.dx && !port1.left && port1.right && given[0x44] == 1);
    pm_button(SDL_CONTROLLER_BUTTON_B, 0); pm_button(SDL_CONTROLLER_BUTTON_START, 0);
    pm_button(SDL_CONTROLLER_BUTTON_DPAD_DOWN, 1); pm_alone(0);
    PM_CHECK(!given[200] && !port1.dx && port1.dy > 0);
    pm_button(SDL_CONTROLLER_BUTTON_DPAD_DOWN, 0);
    /* player 2's pad still takes port 1 when it is used, and player 1's gives it back: the device used last */
    pm_alone(1u << A_FIRE); PM_CHECK(port1.joystick && port1.bits == RR_AMIGA_JOY_FIRE && !given[200]);
    pm_alone(0); pm_axis(32000); pm_alone(0); PM_CHECK(!port1.joystick && port1.dx > 0);
    /* a port kept on player 2's pad would never read the mouse: choosing Mouse puts it back to « Auto », choosing Joystick leaves it */
    row->set(0); port->set(RR_AMIGA_PORT1_JOYSTICK); pm_alone(0);
    PM_CHECK(port1.joystick && port->get() == RR_AMIGA_PORT1_JOYSTICK);
    row->set(0); PM_CHECK(port->get() == RR_AMIGA_PORT1_JOYSTICK);
    row->set(1); PM_CHECK(port->get() == RR_AMIGA_PORT1_FOLLOW);
    pm_alone(0); PM_CHECK(!port1.joystick && port1.dx > 0);
    port->set(RR_AMIGA_PORT1_MOUSE); row->set(1); PM_CHECK(port->get() == RR_AMIGA_PORT1_MOUSE);
    port->set(RR_AMIGA_PORT1_FOLLOW); pm_axis(0);
    /* kept for the game; a damaged file is the default */
    x_pad_mouse = false; x_pad_mode_load();
    PM_CHECK(row->get() == 1);
    { FILE *f = fopen("pad-mode.cfg", "wb"); fputs("pad=7\n", f); fclose(f); }
    mouse_game = false; x_pad_mode_load();
    PM_CHECK(row->get() == 0);

    /* a match: the pad that is the mouse sends the mouse, and says that its directions and its buttons are not the joystick's */
    in_session = true; is_guest = false; ports = 2; a_boot_used = 1; a_session_begin(0);
    row->set(1); pm_axis(-32000); pm_button(SDL_CONTROLLER_BUTTON_A, 1);
    const uint16_t word = pm_local(&moved);
    PM_CHECK(moved.x < 0 && moved.fire && moved.secondary && !moved.offscreen && word == (1u << A_LEFT | 1u << A_FIRE));
    pm_axis(0); pm_button(SDL_CONTROLLER_BUTTON_A, 0); pm_button(SDL_CONTROLLER_BUTTON_B, 1);
    PM_CHECK(pm_local(&other) == 1u << A_FIRE2 && other.aux && other.secondary);          /* the joystick's second button, which the ST has not */
    pm_button(SDL_CONTROLLER_BUTTON_B, 0);
    PM_CHECK(pm_local(&other) == 0 && !other.x && !other.fire && !other.secondary);      /* at rest it holds nobody's joystick */
    /* the same frames given to two PCs whose own rows, pads and roles differ: the same machine */
    for (int way = 0; way < 8; ++way) {
        row->set(way & 1); is_guest = (way & 2) != 0; ports = way & 4 ? 1 : 2;
        a_port1_choice = way & 1 ? RR_AMIGA_PORT1_FOLLOW : RR_AMIGA_PORT1_JOYSTICK;
        memset(&port1, 0, sizeof port1); a_session_begin(0);
        pm_axis(way & 1 ? 32000 : 0); pm_button(SDL_CONTROLLER_BUTTON_B, way & 1);
        pm_run(word, 0, moved);
        PM_CHECK(!given[200] && !port1.joystick && port1.dx == moved.x && port1.left && !port1.right);
        pm_run(1u << A_FIRE2, 0, (RrhkPointer){.aux = true, .secondary = true});
        PM_CHECK(!given[200] && !port1.joystick && port1.right);
        pm_run(word, 0, still);                                             /* a joystick seat's frame, whatever this PC's row */
        PM_CHECK(given[200] == (RR_AMIGA_JOY_LEFT | RR_AMIGA_JOY_FIRE) && !port1.left && !port1.right);
        /* player 2's pad takes the port, a movement of player 1's does not take it back, its click does; player 1's joystick rests all along */
        pm_run(1u << A_LEFT, 1u << A_UP, (RrhkPointer){.x = -4, .secondary = true});
        PM_CHECK(!given[200] && port1.joystick && port1.bits == RR_AMIGA_JOY_UP);
        pm_run(1u << A_LEFT, 0, (RrhkPointer){.x = -4, .secondary = true});
        PM_CHECK(!given[200] && port1.joystick && !port1.dx);
        pm_run(1u << A_FIRE, 0, (RrhkPointer){.fire = true, .secondary = true});
        PM_CHECK(!given[200] && !port1.joystick && port1.left);
    }
    /* the keys bound to player 1's controls are the mouse too, but not while the host types (Ctrl+Alt+K): then its pad alone is */
    Uint8 *typed = (Uint8 *)SDL_GetKeyboardState(NULL);
    const SDL_Scancode click = rrhk_ui()->keys[0][A_FIRE], go = rrhk_ui()->keys[0][A_LEFT];
    row->set(1); is_guest = false; ports = 2; pm_axis(0); pm_button(SDL_CONTROLLER_BUTTON_B, 0);
    typed[click] = typed[go] = 1;
    pm_local(&moved); PM_CHECK(click && go && moved.fire && moved.x < 0 && moved.secondary);
    session_typing = true;
    pm_local(&moved); PM_CHECK(!moved.fire && !moved.x && !moved.secondary);
    pm_button(SDL_CONTROLLER_BUTTON_A, 1); pm_local(&moved); PM_CHECK(moved.fire && !moved.x && moved.secondary);
    pm_button(SDL_CONTROLLER_BUTTON_A, 0); session_typing = false; typed[click] = typed[go] = 0;
    /* one controller per player: the machine's mouse is the host's, so a guest's pad stays its joystick; shared controls carry it */
    row->set(1); is_guest = true; pm_axis(-32000); pm_button(SDL_CONTROLLER_BUTTON_B, 0);
    ports = 2; PM_CHECK(pm_local(&moved) == 1u << A_LEFT && moved.offscreen);
    ports = 1; pm_local(&moved); PM_CHECK(moved.x < 0 && moved.secondary);

    pm_axis(0); in_session = is_guest = false; ports = 2; run_pointer = still; a_boot_used = 0;
    x_pad_mouse = mouse_game = false; remove("pad-mode.cfg"); a_set_port1_mode(RR_AMIGA_PORT1_FOLLOW, false);
    memset(&port1, 0, sizeof port1);
    pm_unplug();
    for (int a = 0; a <= A_START; ++a) rrhk_ui()->buttons[0][a] = SDL_CONTROLLER_BUTTON_INVALID;
    frame(0, 0);
#endif
}

/* `pad-page <file> <0 or 1> <row>`: player 1's gamepad page with the row at that value, the real kit's drawing, saved as a BMP. Nothing shown. */
static int pad_page(const char *file, int value, int selected) {
    SDL_Window *window = SDL_CreateWindow("page", 0, 0, 1024, 768, SDL_WINDOW_HIDDEN);
    SDL_Renderer *renderer = window ? SDL_CreateRenderer(window, -1, SDL_RENDERER_SOFTWARE) : NULL;
    if (!renderer || !rr_menu_init(renderer) || !pm_plug()) return 2;
    rrhk_options_init(L"Padkeys"); rrhk_options_keyboard(rrhk_adapter()->console_name, rrhk_adapter()->machine_fkeys);
    x_pad_mouse = value != 0;
    rrhk_ui()->menu = RRHK_MENU_CONTROLS; rrhk_ui()->player = 0; rrhk_ui()->gamepad_page = 1; rrhk_ui()->row = selected;
    SDL_SetRenderDrawColor(renderer, 0, 0, 0, 255); SDL_RenderClear(renderer);
    rrhk_menu_draw(renderer);
    int w, h; SDL_GetRendererOutputSize(renderer, &w, &h);
    SDL_Surface *picture = SDL_CreateRGBSurfaceWithFormat(0, w, h, 32, SDL_PIXELFORMAT_ARGB8888);
    const int ok = picture && SDL_RenderReadPixels(renderer, NULL, picture->format->format, picture->pixels, picture->pitch) == 0 && SDL_SaveBMP(picture, file) == 0;
    pm_unplug();
    return ok ? 0 : 3;
}
