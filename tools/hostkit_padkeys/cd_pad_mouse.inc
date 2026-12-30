/* The « Acts as » row of the Amiga's consoles with a disc drive (rrhk_amiga_cd.inc): player 1's pad as the mouse. Included by adapters.c, inside their
 * programs: the real adapter and kit, a virtual SDL pad; `given[200]` and `given[205]` are player 1's pad, 202 to 204 the mouse. Original
 * Retro-Recomp code, MIT. */
#include "pad_mouse_rig.inc"
static void pm_alone(void) { static uint64_t n; frame(rrhk_local_pad_word(0, ++n), 0); }
static unsigned pm_pad1(void) { return (unsigned)(given[200] | given[205] << 8); }

static void pad_mouse_checks(void) {
    const RrhkPadRow *row = pm_row(1), *port = pm_row(2);
    PM_CHECK(row && row->count == 3 && port && port->count == 3);
    if (!row || !port) return;
    remove("pad-mode.cfg");
    /* until the player chooses, what the conversion says of this disc */
    for (int mode = RR_CD_PAD_BOTH; mode >= RR_CD_PAD_JOYSTICK; --mode) { cd_first_mode = mode | RR_CD_PAD_UNSURE; cd_pad_mode_load(); PM_CHECK(row->get() == mode && mouse_game == (mode == RR_CD_PAD_MOUSE)); }
    cd_first_mode = 0;
    if (!pm_plug()) { PM_CHECK(!"a virtual pad"); return; }
    guest_keyboard = in_session = mouse_grab = false; input_focus = true; rrhk_ui()->menu = 0;
    port->set(RR_AMIGA_PORT1_FOLLOW);

    /* the console's pad, as before the row */
    pm_axis(-32000); pm_button(SDL_CONTROLLER_BUTTON_A, 1); pm_alone();
    PM_CHECK(pm_pad1() == (RR_AMIGA_JOY_LEFT | RR_AMIGA_JOY_FIRE) && !given[202] && !given[204]);
    /* the mouse: the stick moves it, A is its left button, B the right one; the pad's directions and these two buttons rest */
    row->set(1); pm_alone();
    PM_CHECK(!pm_pad1() && (int8_t)given[202] < 0 && !given[203] && given[204] == 1);
    PM_CHECK(!strcmp(rrhk_adapter()->pad_default(0, FIRE), "Left click") && !strcmp(rrhk_adapter()->pad_default(0, FIRE2), "Right click"));
    PM_CHECK(!strcmp(rrhk_adapter()->pad_default(0, UP), "Mouse") && !rrhk_adapter()->pad_default(1, FIRE) && !rrhk_adapter()->pad_default(0, PAUSE));
    pm_axis(0); pm_button(SDL_CONTROLLER_BUTTON_A, 0); pm_button(SDL_CONTROLLER_BUTTON_B, 1); pm_alone();
    PM_CHECK(!pm_pad1() && !given[202] && given[204] == 2);
    pm_button(SDL_CONTROLLER_BUTTON_B, 0); pm_button(SDL_CONTROLLER_BUTTON_DPAD_DOWN, 1); pm_alone();
    PM_CHECK(!pm_pad1() && !given[202] && (int8_t)given[203] > 0 && !given[204]);
    pm_button(SDL_CONTROLLER_BUTTON_DPAD_DOWN, 0);
    /* both: the joystick and the mouse move together, the page names the console's buttons; a second pad in the mouse's port has it for itself */
    row->set(2); pm_axis(-32000); pm_button(SDL_CONTROLLER_BUTTON_A, 1); pm_alone();
    PM_CHECK(pm_pad1() == (RR_AMIGA_JOY_LEFT | RR_AMIGA_JOY_FIRE) && (int8_t)given[202] < 0 && given[204] == 1 && !rrhk_adapter()->pad_default(0, FIRE));
    cd_port1_holder = 1; pm_alone();
    PM_CHECK(pm_pad1() == (RR_AMIGA_JOY_LEFT | RR_AMIGA_JOY_FIRE) && !given[202] && !given[204]);
    cd_port1_holder = 0; pm_axis(0); pm_button(SDL_CONTROLLER_BUTTON_A, 0); row->set(1); pm_alone();
    /* Start and the console's other buttons stay what they are */
    for (int a = START; a < KEY1; ++a) if (rrhk_adapter()->actions[a].pad[0] != SDL_CONTROLLER_BUTTON_INVALID) {
        pm_button(rrhk_adapter()->actions[a].pad[0], 1); pm_alone();
        PM_CHECK(pm_pad1() == cd_joy[a] && !given[204] && (!(CD_START_KEY && a == START) || given[CD_START_KEY]));
        pm_button(rrhk_adapter()->actions[a].pad[0], 0);
    }
    /* a port kept on player 2's pad would never read the mouse: choosing Mouse puts it back to « Auto », choosing Joystick leaves it */
    port->set(RR_AMIGA_PORT1_JOYSTICK); row->set(0); PM_CHECK(port->get() == RR_AMIGA_PORT1_JOYSTICK);
    row->set(1); PM_CHECK(port->get() == RR_AMIGA_PORT1_FOLLOW);
    port->set(RR_AMIGA_PORT1_JOYSTICK); row->set(2); PM_CHECK(port->get() == RR_AMIGA_PORT1_FOLLOW);
    port->set(RR_AMIGA_PORT1_MOUSE); row->set(1); PM_CHECK(port->get() == RR_AMIGA_PORT1_MOUSE);
    port->set(RR_AMIGA_PORT1_FOLLOW);
    /* kept for the game; a damaged file is the default */
    row->set(1); cd_pad_mode_apply(0); cd_pad_mode_load();
    PM_CHECK(row->get() == 1);
    cd_first_mode = RR_CD_PAD_BOTH; row->set(0); cd_pad_mode_load(); PM_CHECK(row->get() == 0); cd_first_mode = 0;       /* the player's choice wins */
    { FILE *f = fopen("pad-mode.cfg", "wb"); if (f) { fputs("pad=7\n", f); fclose(f); } }
    mouse_game = false; cd_pad_mode_load();
    PM_CHECK(row->get() == 0);

    pm_swap_checks(3);
    cd_pad_mode_apply(0); mouse_game = false; remove("pad-mode.cfg");
    pm_unplug();
    for (int a = 0; a < rrhk_adapter()->action_count; ++a) rrhk_ui()->buttons[0][a] = SDL_CONTROLLER_BUTTON_INVALID;
    frame(0, 0);
}
