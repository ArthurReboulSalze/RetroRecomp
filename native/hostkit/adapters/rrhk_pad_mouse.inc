/* What player 1's pad is on a computer that reads both a joystick and a mouse: the joystick (the default) or the mouse. Original
 * Retro-Recomp code, MIT. Included after rrhk_computer.inc by the adapters that offer the choice (the Atari ST, the Amiga).
 *
 * The row « Acts as » at the top of player 1's gamepad page (the shell's RrhkPadRow; its name is a word of the adapter's own table, so
 * the adapter writes the row, on x_pad_modes and the three functions below). As the mouse the pad is what a mouse game's is on every
 * computer (rrhk_computer.inc: mouse_game): its stick and its directions move the pointer, Button A and Button B are the left and the
 * right button, Start stays Return, and a control that holds a key stays that key. « Both » (1.20.0) is the joystick and the mouse together: never at first on a computer,
 * where a game may read the mouse's port as the second player's joystick; once that joystick plays, the pad leaves the port (X_PAD_PORT_TAKEN). Player 2's joystick is not concerned. Kept per game,
 * one line "pad=N" in pad-mode.cfg beside the game's player.cfg. Ctrl+Alt+J, or the combination of the pad the player gives it, changes the row in play
 * (x_pad_swap, the machine's RrhkMachine.swap; its row says `swapped`).
 *
 * The adapter calls x_pad_mode_load before its window opens, sets `mouse_game = x_pad_is_mouse()` at each frame's inputs, gives
 * x_pad_session_mouse as its session_mouse, and in a match leaves player 1's joystick at rest while x_pad_run_mouse says so. */
static bool x_pad_mouse, x_pad_both;       /* both: only with x_pad_mouse */
#ifndef X_PAD_PORT_TAKEN
#define X_PAD_PORT_TAKEN() false        /* the second player's joystick is in the mouse's port now */
#endif
#ifndef X_PAD_SWAP_VALUES
#define X_PAD_SWAP_VALUES 2             /* what Ctrl+Alt+J goes round: a computer's joystick and mouse; « Both » is chosen on the row */
#endif

/* Whether this PC's pad is the mouse now. In a match with one controller per player (a port a seat) the machine's mouse is the host's
 * (seat_map.pointers: port 0's), so a guest's pad stays its joystick there. Asked for what this PC sends only, never for what the
 * machine is given (x_pad_run_mouse). */
static bool x_pad_is_mouse(void) {
   return x_pad_mouse && !(x_pad_both && X_PAD_PORT_TAKEN()) && !(rrhk_session_active() && rrhk_session_guest() && rrhk_session_ports() > 1);
}
static bool x_pad_mode_path(wchar_t *wide, size_t capacity) {
   static const wchar_t keys_name[] = L"pad-keys.cfg", name[] = L"pad-mode.cfg";      /* the same folder, a name of the same length */
   if (!x_pad_keys_path(wide, capacity)) return false;
   memcpy(wide + wcslen(wide) - (sizeof keys_name / sizeof keys_name[0] - 1), name, sizeof name);
   return true;
}
static void x_pad_apply(int mode) { x_pad_mouse = mode != 0; x_pad_both = mode == 2; }
static void x_pad_mode_load(void) {
   static wchar_t path[PATH_CAP];
   FILE *f = x_pad_mode_path(path, PATH_CAP) ? rr_fopen(path, L"rb") : NULL;
   int mode = 0;
   char extra;
   x_pad_both = false;
   x_pad_mouse = mouse_game;                      /* what the conversion says; the joystick for every game today */
   if (!f) return;
   if (fscanf(f, "pad=%d %c", &mode, &extra) == 1 && mode >= 0 && mode <= 2) x_pad_apply(mode);      /* anything else: the default */
   fclose(f);
}
static int x_pad_mode(void) { return x_pad_both ? 2 : x_pad_mouse; }
static void x_pad_mode_set(int mode) {
   static wchar_t path[PATH_CAP];
   FILE *f;
   x_pad_apply(mode);
   if (!x_pad_mode_path(path, PATH_CAP) || !(f = rr_fopen(path, L"wb"))) return;
   fprintf(f, "pad=%d\n", mode);
   fclose(f);
}
static int x_pad_mode_icon(void) { return x_pad_is_mouse() && !x_pad_both ? RR_ICON_ROW_PORT_MOUSE : RR_ICON_ROW_PORT_JOYSTICK; }
static const char *const x_pad_modes[3] = {"Joystick", "Mouse", "Both"};

/* In a match the setting is each player's own, so no machine may read it: a seat whose pad is the mouse says so in what it sends. Its
 * pointer (port 0's of the RUN, the same on every seat) carries `secondary`, a button no mouse of a computer has, while its pad holds
 * a direction or Button A (an adapter whose joystick has a second button adds it), and every seat then leaves player 1's joystick at rest for that frame (x_pad_run_mouse). */
static bool x_pad_session_mouse(RrhkPointer *mouse) {
   int x = 0, y = 0;
   SDL_GameController *pad = rrhk_ui()->pads[0];
   mouse_game = x_pad_is_mouse();
   if (!x_session_mouse(mouse)) return false;
   if (!mouse_game || x_pad_both) return true;      /* both: the joystick does not rest */
   if (pad) rrhk_stick_travel(SDL_GameControllerGetAxis(pad, SDL_CONTROLLER_AXIS_LEFTX), SDL_GameControllerGetAxis(pad, SDL_CONTROLLER_AXIS_LEFTY), &x, &y);
   mouse->secondary = x || y || rrc_held(RRC_UP) || rrc_held(RRC_DOWN) || rrc_held(RRC_LEFT) || rrc_held(RRC_RIGHT) ||
                      rrc_held(RRC_BUTTON_A) || x_action_held(0, RRC_BUTTON_A);
   return true;
}
/* The frame of the match was sent by a pad that is the mouse: the same answer on every seat and in a frame run again. */
static bool x_pad_run_mouse(void) {
   RrhkPointer pointer;
   return rrhk_session_pointer(0, &pointer) && pointer.secondary;
}

/* What a control does on the gamepad page while the pad is the mouse; NULL: what it does as the joystick. */
static const char *x_pad_mouse_label(int player, int action) {
   if (player || x_pad_both || !x_pad_is_mouse()) return NULL;
   if (action == RRC_BUTTON_A) return rr_tr("Left click");
   if (action == RRC_BUTTON_B) return rr_tr("Right click");
   return action == RRC_UP || action == RRC_DOWN || action == RRC_LEFT || action == RRC_RIGHT ? rr_tr("Mouse") : NULL;
}

/* The next value of the row, in play, and a plate that says it. In a match each player's pad is their own; a guest who has a port of their own is a joystick there. */
static void x_pad_swap(void) {
   static const char *const now[] = {"Pad: joystick", "Pad: mouse", "Pad: both"};      /* as the row's values stand */
   const RrhkMachine *m = rrhk_adapter();
   if (rrhk_session_active() && rrhk_session_guest() && rrhk_session_ports() > 1) { player_notice("Not during a multiplayer game"); return; }
   for (int i = 0; i < m->pad_row_count; ++i) {
      const RrhkPadRow *row = &m->pad_rows[i];
      if (!row->swapped) continue;
      row->set((row->get() + 1) % X_PAD_SWAP_VALUES);
      player_notice(now[row->get()]);
      return;
   }
}
static const RrhkSwap x_pad_swap_row = {"Pad or mouse", "Press: pad as joystick or mouse", x_pad_swap};
