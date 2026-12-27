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
