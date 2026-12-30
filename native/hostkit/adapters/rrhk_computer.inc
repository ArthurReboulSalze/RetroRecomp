/* The computer's side of a host kit adapter (docs/HOST_KIT.md, section 5). Original Retro-Recomp code, MIT.
 *
 * What every computer that boots from disks and is played with a pad shares, written once: the guest keyboard and its Ctrl+Alt chords, the captured mouse
 * and the mouse-game profile, the floppy drives (swap, eject), the fast-loading key, the function keys the computer keeps, its rows of the F1 page, the
 * window preferences, the pad that stands for the mouse. The Sharp X68000 includes it from rrhk_x68k.inc; the Amiga includes it from its own adapter.
 *
 * The including adapter defines, before the #include:
 *   the actions of its pad table and their bit:      RRC_UP RRC_DOWN RRC_LEFT RRC_RIGHT RRC_BUTTON_A RRC_BUTTON_B RRC_START RRC_PAUSE   RRC_BIT(action)
 *   its section of the settings file:                RRC_INI_SECTION
 *   the notice of the full guest keyboard (a translated text, it names the machine): RRC_KEYBOARD_ON
 *   for the F1 page: RRC_HELP_FKEYS, what its plain function keys are (English, in the catalogue); RRC_HELP_MOUSE, 1 when it has a mouse;
 *   RRC_HELP_DISKS, the drives its disk keys answer for (0, 1, 2)
 * and its frontend (the file that includes the adapter) defines these variables, which the libretro callbacks and the kit's loop share:
 *   guest_keyboard mouse_grab mouse_game input_focus fast_forward loading_holdoff want_swap swap_drive swap_direction want_eject
 *   keys mouse_dx mouse_dy mouse_buttons width height aspect_ratio player_config
 * What the computer does not decide stays in the adapter: the actions themselves, the picture, the sound, the state, the machine table.
 * A key of the machine on a control of the pad (docs/HOST_KIT.md D48): the adapter gives its frame's words to rrc_pads, asks rrc_guest_key for each key of
 * the PC's keyboard its table knows, and wires guest_keys, key_rows (RRC_KEY1, its « Key 1 » action) and pad_keys_path.
 * The machine table wires the computer's hooks: settings_loaded, option_rows, key_event, help_rows, frame_start,
 * finished, event, keyboard_pad, fast_forward, game_rect and action_held (the x_ functions below). */

/* The function keys F1-F10 are the computer's own (Arthur, 6 December 2026, R26 choice D), on every computer, by default (game_options.h keeps
 * a player's "fkeys_machine=0"): they reach the guest, and every Retro-Recomp shortcut is under Ctrl (Ctrl+F1 help, Ctrl+F2 menu,
 * Ctrl+F3 filter, Ctrl+F4 display, Ctrl+F5 fast loading, Ctrl+F6 autofire, Ctrl+F7 language, Ctrl+F8/F9 quick states, Ctrl+Shift+F1
 * restart, Ctrl+F12 the fallback hints). F11 (Pause) and F12 (the menu, as Ctrl+F2) are on no computer's keyboard and stay as they are.
 * With full typing (Ctrl+Alt+K) the rule is unchanged. Only the function keys the guest HAS go to it (RrhkMachine.machine_fkeys: the CPC's f1-f9
 * and f0, the MSX's F1-F5 and Shift+F1-F5 as F6-F10, ten on the others; the Spectrum has none and keeps every F key for Retro-Recomp): a key must
 * never reach neither side.
 * A function key the host took at its press stays the host's until it is let go, and the Ctrl of that shortcut is not the guest's while it is held,
 * so that letting Ctrl go first does not hand the F key to the guest, and a host shortcut does not press the guest's own Ctrl (SYMBOL SHIFT, CTRL). The
 * few frames between Ctrl and the F key cannot be taken back. */
static int rrc_fkeys(void) { const RrhkMachine *m = rrhk_ui()->machine; return m ? m->machine_fkeys : 10; }    /* a headless run: ten */
static Uint8 fkey_host[SDL_SCANCODE_F12 - SDL_SCANCODE_F1 + 1];       /* a function key the host took when it went down */
static Uint8 kit_key_host[SDL_NUM_SCANCODES];                         /* the kit's chords (D55, rrhk_kit_chord), until let go */
static bool ctrl_taken;                                               /* the Ctrl of a host shortcut, until Ctrl is let go */

/* The state of the windowed player that the computer's functions keep. */
static struct {
   bool windowed;                 /* the kit runs the loop */
   uint16_t pad[2];               /* the kit's pad word of each player for this frame, without the controls that hold a key (D48) */
   Uint8 pad_key[SDL_NUM_SCANCODES];   /* the keys those controls hold, as host keys */
   int escape_held;
   bool started, relative;
   bool capture_click;            /* the click that captured the mouse is the host's: the guest's left button stays up until it is released */
} ca;

/* The F2 options row that hands the whole keyboard to the computer, as Ctrl+Alt+K does: a pseudo-key past every scancode,
 * which no keyboard sends, so only the row reaches the machine's key hook (decision of 5 November 2026: a keyboard game
 * keeps its keys, the pad keys bound on the keyboard stop, and only a real gamepad plays the joystick). */
#define RRC_ROW_KEYBOARD RRHK_ROW_KEYBOARD      /* the shell's key for this row, which chooses its icon */

/* A multiplayer session (rrhk_session_active) carries the two pad words, since session ABI 9 the host's keys and since session
 * ABI 10 the mouse (port 0's: the host's in one controller per player, x_session_mouse and player_mouse), the network's, the
 * same on every seat: no key, mouse or local gamepad of this PC reaches the guest, a local menu or focus
 * changes nothing the guest reads, and the seat's own disk and fast-loading keys do nothing (they would change one seat
 * only). The host types with Ctrl+Alt+K (Arthur, 19 Nov 2026: the host has the keyboard, guests stay on their pads): its
 * keys travel (x_session_keys) and every seat's guest types what the frame's RUN says (player_poll), guest_keyboard
 * included. Start stays the guest's Return key of the first player, from the pad word. Written once for every computer. */
static bool rrc_session(void) { return rrhk_session_active(); }
static bool session_typing;            /* the host's Ctrl+Alt+K in this session (never written to player.cfg) */
static Uint8 session_key_state[SDL_NUM_SCANCODES];

/* The frame's pad words: what the joysticks are, and the keys of the machine the pads hold. */
static void rrc_pads(uint16_t p1, uint16_t p2) {
   memset(ca.pad_key, 0, sizeof ca.pad_key);
   ca.pad[0] = rrhk_pad_keys(0, p1, ca.pad_key);
   ca.pad[1] = rrhk_pad_keys(1, p2, ca.pad_key);
}

/* A menu, the pause or the screen-mode question (D54: its keys, buttons and the mouse's movement are never the guest's): the guest
 * reads nothing of this PC. */
static int player_blocked(void) {
   const RrhkUi *ui = rrhk_ui();
   return ca.windowed && !rrc_session() && (ui->menu || ui->paused || rrhk_refresh_asking());
}
/* The mouse is the menu's while one is open, in a match too: there the rest of this PC still plays. */
static bool mouse_with_game(void) { return mouse_grab && input_focus && !player_blocked() && !(ca.windowed && rrhk_ui()->menu); }
static int player_escape_held(void) { return ca.windowed && ca.escape_held; }

static void player_notice(const char *message) { if (ca.windowed) rrhk_notice(rr_tr(message), 3500); }

/* F1-F10 are the guest's (the options row can give them back to Retro-Recomp, and full typing keeps them for the guest
 * whatever the row says: Pinball Dreams picks its table with F1-F4). Ctrl+F1-F12 (not Ctrl+Alt), F11, F12 and any function key
 * inside a menu stay with Retro-Recomp, so the help is at Ctrl+F1 and Ctrl+Alt+H. */
static int player_host_fkey(int key, SDL_Keymod mod) {
   if (key < SDL_SCANCODE_F1 || key > SDL_SCANCODE_F12) return 0;
   if (rrc_session()) return 1;                    /* no function key reaches the guest in a session */
   if ((ca.windowed && rrhk_ui()->menu) || ((mod & KMOD_CTRL) && !(mod & KMOD_ALT))) return 1;
   if (guest_keyboard && key < SDL_SCANCODE_F1 + rrc_fkeys()) return 0;
   return rrhk_options_host_fkey(key, mod, false);
}

/* The notice at the start of a game on the CPC, the MSX and the Spectrum: help, and the key
 * that gives the whole keyboard to the computer. Help is Ctrl+F1 while F1-F10 are the computer's. */
static void rrc_start_notice(const char *name) {
   char english[96], french[96];
   const char *ctrl = rrhk_options_host_fkey(SDL_SCANCODE_F1, KMOD_NONE, false) ? "" : "Ctrl+";
   snprintf(english, sizeof english, "%sF1: help | Ctrl+Alt+K: %s keyboard", ctrl, name);
   snprintf(french, sizeof french, "%sF1 : aide | Ctrl+Alt+K : clavier %s", ctrl, name);
   rrhk_notice(rrhk_tr(english, french), 2400);
}

/* The Return key of the guest: Start of the first player (any binding), or -1 without the kit. */
static int player_start(void) {
   if (!ca.windowed) return -1;
   if (!rrc_session() && (player_blocked() || !input_focus)) return 0;
   return (ca.pad[0] & RRC_BIT(RRC_START)) != 0;
}
static int player_pad_start(void) {
   /* A key given to what the Start button presses (D48) is that key alone. */
   int a;
   if (rrhk_ui()->machine)       /* a headless run has no machine on the kit, and no pad */
      for (a = 0; a < rrhk_ui()->machine->action_count; a++)
         if (rrhk_ui()->buttons[0][a] == SDL_CONTROLLER_BUTTON_START && rrhk_pad_key(0, a)) return 0;
   SDL_GameController *pad = ca.windowed && !rrc_session() ? rrhk_ui()->pads[0] : NULL;
   return pad && !rrhk_options_hidden(0, SDL_CONTROLLER_BUTTON_START) && SDL_GameControllerGetButton(pad, SDL_CONTROLLER_BUTTON_START);
}

/* A key bound to a button of player 1 is that button (decision of 28 October 2026, "same rules on every machine"): while
 * autofire releases the button, the key the guest reads is released too. -1: not such a key. */
static int player_face_alias(unsigned scan) {
   unsigned action;
   if (!ca.windowed || guest_keyboard || !scan) return -1;
   if (rrc_session()) return 0;
   for (action = RRC_BUTTON_A; action <= RRC_BUTTON_B; action++)
      if ((unsigned)rrhk_ui()->keys[0][action] == scan) return !player_blocked() && input_focus && (ca.pad[0] & RRC_BIT(action)) != 0;
   return -1;
}

/* In a session (ABI 10) the guest's mouse is the frame's, port 0's pointer of the RUN (its movement and two buttons), the same on
 * every seat and in a frame run again; nothing when no seat moves it (at rest: off the picture). */
static int session_mouse_value(unsigned id) {
   RrhkPointer p;
   if (!rrhk_session_pointer(0, &p) || p.offscreen) return 0;
   if (id == RETRO_DEVICE_ID_MOUSE_LEFT) return p.fire;
   if (id == RETRO_DEVICE_ID_MOUSE_RIGHT) return p.aux;
   if (id == RETRO_DEVICE_ID_MOUSE_X) return p.x;
   if (id == RETRO_DEVICE_ID_MOUSE_Y) return p.y;
   return 0;
}

/* The stick moves the mouse up to 5 counts a frame: its travel past the kit's threshold (rrhk_stick_travel, round), in steps of this. */
#define RRC_STICK_STEP 5500

/* This PC's mouse for its LOCAL (RrhkMachine.session_mouse, session ABI 10): the captured mouse's movement since the last LOCAL
 * and its two buttons and, in a mouse game, the pad standing for it as alone (its directions and stick move it, Button A and
 * Button B are its buttons: a host with a pad alone plays a mouse game in a match); false while neither moves it (not
 * captured and no mouse game, no focus, a menu): the seat sends a mouse at rest. The click that captured it stays the host's.
 * Read here only, so what the RUN carries is all the guest gets. */
/* In a mouse game a control with a key (D48) is that key alone: no mouse button and no movement, the stick's side of that direction included.
 * rrc_held is for what this PC sends in a match only: alone, the mouse is read from the pad word (player_mouse), which follows x_keyboard_pad by
 * itself. While the host types, or in a Ctrl+Alt chord, the keys are no control: the pad's part of rrhk_action_held is left. */
static bool x_keyboard_pad(void);
static int rrc_held(int action) {
   SDL_GameController *pad = rrhk_ui()->pads[0];
   const SDL_GameControllerButton button = rrhk_ui()->buttons[0][action];
   if (rrhk_pad_key(0, action)) return 0;
   if (x_keyboard_pad()) return rrhk_action_held(0, action);
   return pad && button >= 0 && button < SDL_CONTROLLER_BUTTON_MAX && !rrhk_options_hidden(0, button) && SDL_GameControllerGetButton(pad, button);
}
static int rrc_mouse_axis(SDL_GameController *pad, bool horizontal) {
   const int axis = pad ? SDL_GameControllerGetAxis(pad, horizontal ? SDL_CONTROLLER_AXIS_LEFTX : SDL_CONTROLLER_AXIS_LEFTY) : 0;
   return rrhk_pad_key(0, horizontal ? (axis < 0 ? RRC_LEFT : RRC_RIGHT) : (axis < 0 ? RRC_UP : RRC_DOWN)) ? 0 : axis;
}
static bool x_session_mouse(RrhkPointer *mouse) {
   int dx = 0, dy = 0, travel_x = 0, travel_y = 0, turned_x, turned_y;
   unsigned clicked;
   Uint32 buttons = rrhk_mouse_shown(SDL_GetRelativeMouseState(&dx, &dy));     /* D54: not the click that answered the question */
   const bool grabbed = mouse_with_game();
   const bool pad = mouse_game && input_focus && !player_blocked();
   const bool turned = rrhk_motion_mouse(0, &turned_x, &turned_y, &clicked);     /* D47: read every LOCAL, so nothing piles up */
   bool left, right;
   SDL_GameController *controller;
   if (!grabbed && !pad) return false;
   if (!grabbed) { dx = dy = 0; buttons = 0; }
   if (ca.capture_click) {
      if (buttons & SDL_BUTTON_LMASK) buttons &= ~SDL_BUTTON_LMASK;
      else ca.capture_click = false;
   }
   left = (buttons & SDL_BUTTON_LMASK) != 0;
   right = (buttons & SDL_BUTTON_RMASK) != 0;
   if (pad) {
      controller = rrhk_ui()->pads[0];
      left = left || rrc_held(RRC_BUTTON_A);
      right = right || rrc_held(RRC_BUTTON_B);
      /* the stick as every pointer reads it (rrhk_stick_travel), its side of a direction that holds a key left out (D48) */
      if (controller) rrhk_stick_travel(rrc_mouse_axis(controller, true), rrc_mouse_axis(controller, false), &travel_x, &travel_y);
      dx += travel_x || travel_y ? travel_x / RRC_STICK_STEP : 6 * (rrc_held(RRC_RIGHT) - rrc_held(RRC_LEFT));
      dy += travel_x || travel_y ? travel_y / RRC_STICK_STEP : 6 * (rrc_held(RRC_DOWN) - rrc_held(RRC_UP));
   }
   if (turned) { dx += turned_x; dy += turned_y; left = left || (clicked & 1); right = right || (clicked & 2); }
   *mouse = (RrhkPointer){.x = dx, .y = dy, .fire = left, .aux = right};
   return true;
}

/* The mouse of a mouse game: the buttons are Button A and Button B (with their autofire), the directions of the first
 * player and the stick move the pointer. */
static unsigned motion_clicked;           /* D47: the touchpad's buttons this frame (1 left, 2 right), read in player_poll */
static int player_mouse(unsigned id, int value) {
   if (rrc_session()) return session_mouse_value(id);      /* the frame's mouse (session ABI 10), whatever this PC's */
   if (!mouse_game || !ca.windowed || !input_focus || player_blocked()) return value;
   /* a button with a key leaves the captured mouse its own (D48; x_action_held then leaves it out of the pad word); the touchpad's click adds */
   if (id == RETRO_DEVICE_ID_MOUSE_LEFT)
      return (rrhk_pad_key(0, RRC_BUTTON_A) ? value != 0 : (ca.pad[0] & RRC_BIT(RRC_BUTTON_A)) != 0) || (motion_clicked & 1);
   if (id == RETRO_DEVICE_ID_MOUSE_RIGHT)
      return (rrhk_pad_key(0, RRC_BUTTON_B) ? value != 0 : (ca.pad[0] & RRC_BIT(RRC_BUTTON_B)) != 0) || (motion_clicked & 2);
   if (id == RETRO_DEVICE_ID_MOUSE_X || id == RETRO_DEVICE_ID_MOUSE_Y) {
      int horizontal = id == RETRO_DEVICE_ID_MOUSE_X;
      SDL_GameController *pad = rrhk_ui()->pads[0];
      int step = ((ca.pad[0] & RRC_BIT(horizontal ? RRC_RIGHT : RRC_DOWN)) != 0) - ((ca.pad[0] & RRC_BIT(horizontal ? RRC_LEFT : RRC_UP)) != 0);
      int travel_x = 0, travel_y = 0, delta = step * 6;
      /* The stick as every pointer reads it: the threshold of every console (decision D1, 28 October 2026), round; a direction that
       * holds a key (D48) leaves its side out. */
      if (pad) rrhk_stick_travel(rrc_mouse_axis(pad, true), rrc_mouse_axis(pad, false), &travel_x, &travel_y);
      if (travel_x || travel_y) delta = (horizontal ? travel_x : travel_y) / RRC_STICK_STEP;
      return (horizontal ? mouse_dx : mouse_dy) + delta;
   }
   return value;
}

/* Keyboard and mouse of this frame. */
static void player_poll(void) {
   static const Uint8 no_keys[SDL_NUM_SCANCODES];
   keys = rrhk_keyboard_state();
   /* In a session the movement is read once, for the LOCAL (x_session_mouse): a second read here would take some of it. */
   if (rrc_session()) { mouse_dx = mouse_dy = 0; mouse_buttons = 0; }
   else mouse_buttons = rrhk_mouse_shown(SDL_GetRelativeMouseState(&mouse_dx, &mouse_dy));     /* D54: not the answer's click */
   if (!mouse_grab || !input_focus || rrc_session()) { mouse_dx = mouse_dy = 0; mouse_buttons = 0; }
   /* D47: the pad's gyro and touchpad move the mouse while the game holds it (captured, or a mouse game), as the mouse does; read every
    * frame, so nothing piles up while it does not. In a session the LOCAL reads them (x_session_mouse). */
   motion_clicked = 0;
   if (!rrc_session()) {
      int turned_x, turned_y;
      unsigned clicked;
      if (rrhk_motion_mouse(0, &turned_x, &turned_y, &clicked) && (mouse_grab || mouse_game) && input_focus && !player_blocked()) {
         mouse_dx += turned_x; mouse_dy += turned_y; motion_clicked = clicked;
         if (mouse_grab) mouse_buttons |= (clicked & 1 ? SDL_BUTTON_LMASK : 0) | (clicked & 2 ? SDL_BUTTON_RMASK : 0);
      }
   }
   /* In a session the keys are the host's of this frame, the same on every seat (none while it does not type). */
   if (rrc_session()) {
      guest_keyboard = rrhk_session_keys(session_key_state);
      keys = guest_keyboard ? session_key_state : no_keys;
   }
   if (ca.capture_click && !rrc_session()) {
      if (mouse_buttons & SDL_BUTTON_LMASK) mouse_buttons &= ~SDL_BUTTON_LMASK;
      else ca.capture_click = false;
   }
}

/* A scancode bound to an action of a player, which the guest does not see while the pad has the keyboard. */
static int rrc_bound(int k) {
   const RrhkUi *ui = rrhk_ui();
   int p, a;
   if (!ui->machine) return 0;
   for (p = 0; p < 2; p++) for (a = 0; a < ui->machine->action_count; a++) if ((int)ui->keys[p][a] == k && k != SDL_SCANCODE_UNKNOWN) return 1;
   return 0;
}
/* D55: a key the kit took with one of its chords, and that chord's Ctrl, are up for the guest until each is let go (also read by the
 * keyboard of a frontend that reads its keys directly). */
static bool rrc_kit_taken(int k, SDL_Keymod mod) {
   if (ctrl_taken && !(mod & KMOD_CTRL)) ctrl_taken = false;
   return (k > 0 && k < SDL_NUM_SCANCODES && kit_key_host[k]) || ((k == SDL_SCANCODE_LCTRL || k == SDL_SCANCODE_RCTRL) && ctrl_taken);
}
/* Whether the guest has host key `k` down this frame, once player_poll read the keyboard: a key a pad holds (D48), always; a key
 * of the PC, every one with full typing, else those no binding takes; never a Ctrl+Alt chord, Escape (full typing only) nor a
 * function key Retro-Recomp keeps. In a session, what the host types. The two add up, on every seat: while the host types, Start's key and the cursor
 * and SPACE aliases of a pad are left out (each adapter, `guest_keyboard`), a key the player gave to a control never is.
 * The caller asks in a session always, and alone with the focus and no menu only: in a match nothing of this PC may decide. */
static int rrc_guest_key(int k, SDL_Keymod mod) {
   if (ca.pad_key[k]) return 1;
   if (!keys || !keys[k]) { if (!rrc_session()) rrc_kit_taken(k, mod); return 0; }
   /* in a session every seat reads the host's packed keys: no seat's own latch may hide one of them (the x68 specialist's
    * finding, 7 December 2026); the host leaves its latched keys out of what it sends (x_session_keys) */
   if (rrc_session()) return guest_keyboard;
   if (rrc_kit_taken(k, mod)) return 0;
   if ((mod & KMOD_CTRL) && (mod & KMOD_ALT)) return 0;
   if (k >= SDL_SCANCODE_F1 && k <= SDL_SCANCODE_F12 && (fkey_host[k - SDL_SCANCODE_F1] || player_host_fkey(k, mod))) return 0;
   return guest_keyboard || !(rrc_bound(k) || k == SDL_SCANCODE_ESCAPE);
}

/* pad-keys.cfg, beside the game's player.cfg. */
static bool x_pad_keys_path(wchar_t *wide, size_t capacity) {
   char path[1400];
   const char *slash = strrchr(player_config, '/'), *back = strrchr(player_config, '\\');
   size_t folder;
   if (back && (!slash || back > slash)) slash = back;
   folder = slash ? (size_t)(slash - player_config) + 1 : 0;
   if (!player_config[0] || folder + sizeof "pad-keys.cfg" > sizeof path) return false;
   memcpy(path, player_config, folder);
   strcpy(path + folder, "pad-keys.cfg");
   return rr_from_utf8(path, wide, capacity) != 0;
}

/* The end of each machine table: its keyboard for the pad (D48). `key1`: its « Key 1 » action. */
static void rrc_pad_key_table(RrhkMachine *machine, const RrhkGuestKey *table, size_t count, int columns, int key1, const char *(*usual)(int, int)) {
   machine->guest_keys = table; machine->guest_key_count = (int)count; machine->guest_key_columns = columns;
   machine->key_rows = key1 + 1; machine->pad_default = usual; machine->pad_keys_path = x_pad_keys_path;
}

/* The picture keeps the aspect ratio of the machine. In the window and in Pixel mode it is the largest whole multiple of the
 * picture's own pixel grid, centred (the common integer rule, HOST_KIT.md divergence 9, applied to the window in phase 4: the
 * window used to stretch to the aspect-correct fit); only Fit mode fills the output. */
static bool x_game_rect(int rw, int rh, int mode, SDL_Rect *rect) {
   SDL_Rect dst;
   if (!width || !height) return false;
   dst.x = 0; dst.y = 0; dst.w = rw; dst.h = (int)round(rw / aspect_ratio);
   if (dst.h > rh) { dst.h = rh; dst.w = (int)round(rh * aspect_ratio); }
   if (mode != 2) {
      int scale = SDL_min(rw / (int)width, rh / (int)height);
      if (scale >= 1) { dst.w = (int)width * scale; dst.h = (int)height * scale; }
   }
   dst.x = (rw - dst.w) / 2; dst.y = (rh - dst.h) / 2;
   *rect = dst;
   return true;
}

/* ---- the machine ---- */
static bool x_fast_forward(void) {
   const Uint8 *state = rrhk_keyboard_state();
   return !rrc_session() && input_focus && !player_blocked() && state && state[SDL_SCANCODE_F5] && player_host_fkey(SDL_SCANCODE_F5, SDL_GetModState());
}

static bool x_keyboard_pad(void) {
   SDL_Keymod mod = SDL_GetModState();
   /* The host typing in a session: its keys are the guest's, not the pad's (as alone with full typing). */
   return !(rrc_session() ? session_typing : guest_keyboard) && !((mod & KMOD_CTRL) && (mod & KMOD_ALT));
}

/* The host's keys for its LOCAL (RrhkMachine.session_keys, session ABI 9): every key it holds while it types, never a
 * Ctrl+Alt chord nor a function key (in a session they are all Retro-Recomp's: F8/F9 are the match's state), nothing while
 * its window has not the focus. false: it does not type. */
static bool x_session_keys(uint8_t *bits) {
   const Uint8 *state = rrhk_keyboard_state();
   SDL_Keymod mod = SDL_GetModState();
   int k;
   if (!session_typing) return false;
   if (!input_focus || !state || ((mod & KMOD_CTRL) && (mod & KMOD_ALT))) { rrhk_keys_pack(NULL, bits); return true; }
   {  /* D55: a key the kit took with a chord, and that chord's Ctrl, are left out of what the host sends: every seat the same */
      static Uint8 sent[SDL_NUM_SCANCODES];
      memcpy(sent, state, sizeof sent);
      for (k = 0; k < SDL_NUM_SCANCODES; k++) if (sent[k] && rrc_kit_taken(k, mod)) sent[k] = 0;
      rrhk_keys_pack(sent, bits);
   }
   for (k = SDL_SCANCODE_F1; k <= SDL_SCANCODE_F12; k++) bits[(k - 4) >> 3] &= (uint8_t)~(1u << ((k - 4) & 7));
   return true;
}

/* The pointer's buttons are Button A and Button B of the first player while a mouse game holds the mouse. */
static bool x_action_held(int player, int action) {
   Uint32 buttons;
   if (player || rrhk_pad_key(0, action) || !mouse_game || !mouse_grab || !input_focus || rrhk_ui()->menu || rrhk_ui()->paused) return false;
   buttons = rrhk_mouse_shown(SDL_GetMouseState(NULL, NULL));     /* D54: not the click that answered the screen-mode question */
   return action == RRC_BUTTON_A ? (buttons & SDL_BUTTON_LMASK) != 0 : action == RRC_BUTTON_B && (buttons & SDL_BUTTON_RMASK) != 0;
}

/* ---- window state kept in datas/player.cfg since the first player (width and height are all that is read back) ----
 * Opened by its wide path: the narrow fopen of the UTF-8 name found no file in a folder with an accent on Windows (24 December 2026). */
static FILE *player_file(const wchar_t *mode) {
   static wchar_t wide[4096];
   return player_config[0] && rr_from_utf8(player_config, wide, 4096) ? rr_fopen(wide, mode) : NULL;
}
static void player_load(SDL_Window *window) {
   FILE *f = player_file(L"rb"); unsigned full = 0, keyboard = 0, fire = 0, w = 0, h = 0; char extra;
   if (f) {
      int n = fscanf(f, "fullscreen=%u keyboard=%u autofire=%u width=%u height=%u %c", &full, &keyboard, &fire, &w, &h, &extra);
      fclose(f);
      if (n == 5 && full < 2 && keyboard < 2 && fire < 2 && w >= 400 && w <= 8192 && h >= 300 && h <= 8192) {
         guest_keyboard = keyboard != 0;
         if (window && !(SDL_GetWindowFlags(window) & (SDL_WINDOW_FULLSCREEN_DESKTOP | SDL_WINDOW_MAXIMIZED))) {
            rrhk_window_kit_resize(false);      /* D63: the player's saved size, kept as it is */
            SDL_SetWindowSize(window, (int)w, (int)h);
         }
      }
   }
}
static void player_write(SDL_Window *window) {
   FILE *f; int w = 900, h = 675;
   if (!window) return;
   SDL_GetWindowSize(window, &w, &h);
   f = player_file(L"wb");
   if (f) { fprintf(f, "fullscreen=%u keyboard=%u autofire=%u width=%d height=%d\n",
      (SDL_GetWindowFlags(window) & SDL_WINDOW_FULLSCREEN_DESKTOP) != 0, guest_keyboard, rrhk_ui()->autofire != 0, w, h); fclose(f); }
}
static void player_save(void) { player_write(rrhk_window()); }
static void x_finished(double elapsed) { (void)elapsed; player_save(); }
/* The keyboard's owner is kept per game, in the game's own player.cfg (player_load at the first frame): a game never
 * inherits it from the last game played. Each game starts with the game controls until the player chooses. */
static void x_settings_loaded(RrhkUi *ui) {
   if (!ui->settings_reload) guest_keyboard = false;      /* the F2 settings switch (D36) keeps the owner chosen in play */
}

/* Ctrl+Alt+K and the F2 row: the keyboard goes to the computer (the keys bound to the pad stop, a real gamepad still plays)
 * or back to the game controls. The choice is written at once, so a game closed any way keeps it. */
static void x_toggle_keyboard(void) {
   if (rrc_session()) {
      /* The host types for everyone (its keys travel); a guest stays on its pad. Never written to player.cfg. */
      if (rrhk_session_guest()) { player_notice("Only the host types in multiplayer"); return; }
      session_typing = !session_typing;
      player_notice(session_typing ? "Computer keyboard (host): ON" : "Computer keyboard (host): OFF");
      return;
   }
   guest_keyboard = !guest_keyboard;
   if (guest_keyboard && !rrhk_ui()->pads[0])
      player_notice(rrhk_tr("Computer keyboard: no gamepad connected", "Clavier de l'ordinateur : aucune manette connectee"));
   else player_notice(guest_keyboard ? RRC_KEYBOARD_ON : (rrhk_fkeys_guest() ? rrhk_tr("Game shortcuts: ON (Ctrl+F8/F9 save and load)", "Raccourcis du jeu : OUI (Ctrl+F8/F9 sauvegarde et charge)")
                                                                  : rrhk_tr("Game shortcuts: ON (F8/F9 save and load)", "Raccourcis du jeu : OUI (F8/F9 sauvegarde et charge)")));
   player_save();
}
static void x_option_rows(int slot, RrhkOptionRows *rows) {
   if (slot == 1)
      rrhk_option_row(rows, RRC_ROW_KEYBOARD, "Keyboard (Ctrl+Alt+K): %s",
                      (rrc_session() ? session_typing : guest_keyboard) ? rr_tr("computer only") : rr_tr("game controls"));
}
static bool x_key_event(RrhkUi *ui, SDL_Scancode key, bool *running) {
   (void)ui; (void)running;
   if ((int)key != RRC_ROW_KEYBOARD) return false;
   x_toggle_keyboard();
   return true;
}

/* What a capture notice says: Ctrl+Alt+M or a press of the middle button (the wheel) releases the mouse; neither
 * computer's mouse had a middle button, so the guest never needs it. */
#define RRC_MOUSE_CAPTURED rrhk_tr("Mouse captured (Ctrl+Alt+M or middle click releases it)", \
                                   "Souris capturee (Ctrl+Alt+M ou clic du milieu pour la liberer)")

/* The mouse is captured (relative) only while the game runs in a focused window. */
static void x_sync_mouse(void) {
   bool wanted = mouse_with_game();
   if (wanted != ca.relative) { SDL_SetRelativeMouseMode(wanted ? SDL_TRUE : SDL_FALSE); ca.relative = wanted; }
   if (player_blocked() || rrhk_ui()->menu) SDL_GetRelativeMouseState(NULL, NULL);   /* motion during a menu is not the guest's */
}
static void x_frame_start(void *window, void *renderer) {
   (void)renderer;
   if (!ca.started) {
      ca.started = true;
      SDL_SetWindowMinimumSize((SDL_Window *)window, 400, 340);
      player_load((SDL_Window *)window);
      if (mouse_game) { mouse_grab = true; player_notice(RRC_MOUSE_CAPTURED); }
   }
   x_sync_mouse();
}

/* The computer's own events, before the kit sees them: the guest keyboard, Ctrl+Alt chords, focus, mouse capture,
 * pause (F11 or the Pause binding). true: consumed. */
static bool x_event(const SDL_Event *e, bool *running) {
   RrhkUi *ui = rrhk_ui();
   int key = e->type == SDL_KEYDOWN && !e->key.repeat ? e->key.keysym.scancode : 0;
   SDL_Keymod mod = key ? (SDL_Keymod)e->key.keysym.mod : KMOD_NONE;
   /* Any input interrupts an automatic fast loading. */
   if ((e->type == SDL_KEYDOWN && !e->key.repeat && e->key.keysym.sym != SDLK_F5) || e->type == SDL_MOUSEBUTTONDOWN ||
       e->type == SDL_CONTROLLERBUTTONDOWN || (e->type == SDL_MOUSEMOTION && (e->motion.xrel || e->motion.yrel)) ||
       (e->type == SDL_CONTROLLERAXISMOTION && (e->caxis.value > 12000 || e->caxis.value < -12000)))
      loading_holdoff = 16;
   if (e->type == SDL_WINDOWEVENT && e->window.event == SDL_WINDOWEVENT_FOCUS_LOST) input_focus = false;
   if (e->type == SDL_WINDOWEVENT && e->window.event == SDL_WINDOWEVENT_FOCUS_GAINED) input_focus = true;
   if (e->type == SDL_QUIT) return false;
   if (e->type == SDL_KEYUP && e->key.keysym.scancode >= SDL_SCANCODE_F1 && e->key.keysym.scancode <= SDL_SCANCODE_F12)
      fkey_host[e->key.keysym.scancode - SDL_SCANCODE_F1] = 0;
   if (e->type == SDL_KEYUP && e->key.keysym.scancode < SDL_NUM_SCANCODES) kit_key_host[e->key.keysym.scancode] = 0;
   if (e->type == SDL_WINDOWEVENT && e->window.event == SDL_WINDOWEVENT_FOCUS_LOST) {
      memset(fkey_host, 0, sizeof fkey_host); memset(kit_key_host, 0, sizeof kit_key_host); ctrl_taken = false;
   }
   /* D55: a chord of the kit (Ctrl+M, Ctrl+`, Ctrl+Tab, Ctrl+Backspace where Rewind is offered; Ctrl+Alt+S, `, T, R on a machine with
    * `kit_keys_alt`) is the kit's while the game's controls are on the keyboard (full typing gives the whole keyboard, Ctrl
    * included, to the guest): the key and that Ctrl never reach the guest, until each is let go. */
   const bool kit_chord = key && rrhk_kit_chord(rrhk_ui()->machine, key, (Uint16)mod) && !(rrc_session() ? session_typing : guest_keyboard);
   if (kit_chord) {
      kit_key_host[key] = 1;
      ctrl_taken = true;
   }
   /* D68: « Frame on this screen » (Ctrl+F4, Ctrl+Shift+F4 where F1 to F10 are the computer's, Ctrl+Alt+C on the Spectrum) is the kit's:
    * the key and that Ctrl never reach the guest, until each is let go (the Spectrum's Ctrl is SYMBOL SHIFT, its Right Ctrl the Fire) */
   if (key && rrhk_frame_key((SDL_Scancode)key, (Uint16)mod)) {
      kit_key_host[key] = 1;
      ctrl_taken = true;
      rrhk_options_observe(e);
      return false;
   }
   /* RrhkMachine.swap (Ctrl+Alt+J unless the player moved it) is the kit's too; without both Ctrl and Alt, not while the game has the whole keyboard. */
   if (key && !ui->capturing && !rrhk_combo_busy() && rrhk_swap_key((SDL_Scancode)key, (Uint16)mod) &&
       (((mod & KMOD_CTRL) && (mod & KMOD_ALT)) || !(rrc_session() ? session_typing : guest_keyboard))) {
      kit_key_host[key] = 1;
      if (mod & KMOD_CTRL) ctrl_taken = true;
      rrhk_options_observe(e);
      return false;
   }
   if (key >= SDL_SCANCODE_F1 && key <= SDL_SCANCODE_F12 && player_host_fkey(key, mod)) {
      fkey_host[key - SDL_SCANCODE_F1] = 1;                         /* the host's until it is let go */
      if (key == SDL_SCANCODE_F5 && rrc_session() && !ui->menu) player_notice(rr_tr("Not during a multiplayer game"));    /* no fast loading in a match */
      /* only when Ctrl is what made it the host's: a Spectrum's SYMBOL SHIFT held while F8 is tapped stays the guest's */
      if ((mod & KMOD_CTRL) && !(mod & KMOD_ALT) && !player_host_fkey(key, (SDL_Keymod)(mod & ~KMOD_CTRL))) ctrl_taken = true;
   }
   /* A function key handed to the guest never reaches the frontend. */
   if (key >= SDL_SCANCODE_F1 && key <= SDL_SCANCODE_F12 && !player_host_fkey(key, mod)) { rrhk_options_observe(e); return true; }
   /* A menu's Escape belongs entirely to the frontend until key release: it must not pause the guest or quit twice. */
   if (e->type == SDL_KEYUP && e->key.keysym.scancode == SDL_SCANCODE_ESCAPE) ca.escape_held = 0;
   if (e->type == SDL_KEYDOWN && e->key.keysym.scancode == SDL_SCANCODE_ESCAPE && ca.escape_held) { rrhk_options_observe(e); return true; }
   if (key == SDL_SCANCODE_ESCAPE && ui->menu) ca.escape_held = 1;
   if (ui->capturing || rrhk_combo_busy()) return false;      /* a chord being given to a row is no shortcut (Ctrl+Alt with a key for Quit) */
   /* A press of the middle button (the wheel) releases a captured mouse and never reaches the guest. */
   if (e->type == SDL_MOUSEBUTTONDOWN && e->button.button == SDL_BUTTON_MIDDLE && mouse_grab) {
      mouse_grab = false; player_notice(rrhk_tr("Mouse released", "Souris liberee")); return true;
   }
   if (e->type == SDL_MOUSEBUTTONUP && e->button.button == SDL_BUTTON_MIDDLE) return true;
   /* A click on an unknown computer game captures its mouse; menus and an unfocused window never do. That click is the host's: it never
    * reaches the guest (the guest's left button stays up until it is released), on every computer machine (lead, 12 November 2026:
    * Another World's protection screen locked on it). */
   if (e->type == SDL_MOUSEBUTTONDOWN && e->button.button == SDL_BUTTON_LEFT && input_focus && !player_blocked() && !ui->menu && !mouse_grab) {
      mouse_grab = true; player_notice(RRC_MOUSE_CAPTURED);
      ca.capture_click = true;
      return true;
   }
   /* Full computer typing reserves the ordinary keys for the guest (in a session, the host's own typing: its keys travel).
    * Guide and explicit Ctrl+Alt shortcuts remain. */
   if ((rrc_session() ? session_typing : guest_keyboard) && !ui->menu && (e->type == SDL_KEYDOWN || e->type == SDL_KEYUP) &&
       !(key && (mod & KMOD_CTRL) && (mod & KMOD_ALT)) && !(key >= SDL_SCANCODE_F1 && key <= SDL_SCANCODE_F12)) {
      rrhk_options_observe(e); return true;
   }
   if (kit_chord && (mod & KMOD_ALT)) { rrhk_options_observe(e); return false; }    /* the kit's Ctrl+Alt chord: the shell acts on it */
   if (key && (mod & KMOD_CTRL) && (mod & KMOD_ALT)) {
      SDL_Keycode sym = e->key.keysym.sym;
      rrhk_options_observe(e);
      if (sym == SDLK_h) ui->menu = ui->menu ? 0 : RRHK_MENU_HELP;
      else if (sym == SDLK_o) { rrhk_option_list_opened(); ui->menu = RRHK_MENU_OPTIONS; }   /* NEW-A: no « Mouse captured » left on its hint line */
      else if (sym == SDLK_RETURN) rrhk_cycle_display();
      else if (sym == SDLK_q) *running = false;
      else if (sym == SDLK_k) x_toggle_keyboard();
      else if (sym == SDLK_f) rrhk_toggle_autofire();
      else if (sym == SDLK_m) { mouse_grab = !mouse_grab; player_notice(mouse_grab ? RRC_MOUSE_CAPTURED : rrhk_tr("Mouse released", "Souris liberee")); }
      else if ((sym == SDLK_PAGEUP || sym == SDLK_PAGEDOWN || sym == SDLK_BACKSPACE) && rrc_session()) { /* one seat's disk keys */ }
      else if (sym == SDLK_PAGEUP || sym == SDLK_PAGEDOWN) { want_swap = true; swap_drive = (mod & KMOD_SHIFT) ? 1 : 0; swap_direction = sym == SDLK_PAGEUP ? -1 : 1; }
      else if (sym == SDLK_BACKSPACE) { want_eject = true; swap_drive = (mod & KMOD_SHIFT) ? 1 : 0; }
      return true;
   }
   if (key == SDL_SCANCODE_F11) { ui->paused = !ui->paused; return true; }
   /* The Pause binding of either player, when no menu is open and the guest does not have the keyboard. */
   if (!(rrc_session() ? session_typing : guest_keyboard) && rrhk_action_pressed(e, RRC_PAUSE)) { ui->paused = !ui->paused; return true; }
   return false;
}

/* ---- help (F1) ---- */
/* The computers' part of the F1 page (D66): its F5 and F11, then the chords x_event answers, each once. A chord is read by its letter,
 * so it is named by it on every keyboard. */
static void x_help_rows(RrhkHelp *help) {
   const int chord = RRHK_HELP_CTRL | RRHK_HELP_ALT, letter = chord | RRHK_HELP_LETTER;
   if (!rrc_session()) rrhk_help_fkey(help, 5, RRHK_HELP_HELD, "Fast loading", NULL);      /* it would change one seat only */
   rrhk_help_fkey(help, 11, 0, "Pause", NULL);
   if (!rrhk_session_guest()) rrhk_help_key(help, RRHK_HELP_MACHINE, SDLK_k, letter, "Whole keyboard to the game");
#if RRC_HELP_MOUSE
   rrhk_help_key(help, RRHK_HELP_MACHINE, SDLK_m, letter, "Take or free the mouse");
   rrhk_help_input(help, RRHK_HELP_MACHINE, "Middle click", "Free the mouse");
#endif
   rrhk_help_key(help, RRHK_HELP_MACHINE, SDLK_f, letter, "Autofire");
#if RRC_HELP_DISKS
   if (!rrc_session()) {
#if RRC_HELP_DISKS > 1
      rrhk_help_key(help, RRHK_HELP_MACHINE, SDL_SCANCODE_PAGEUP, chord, "Drive 0: previous disk");
      rrhk_help_key(help, RRHK_HELP_MACHINE, SDL_SCANCODE_PAGEDOWN, chord, "Drive 0: next disk");
      rrhk_help_key(help, RRHK_HELP_MACHINE, SDL_SCANCODE_BACKSPACE, chord, "Drive 0: eject");
      rrhk_help_note(help, RRHK_HELP_MACHINE, "The same with Shift: drive 1");
#else
      rrhk_help_key(help, RRHK_HELP_MACHINE, SDL_SCANCODE_PAGEUP, chord, "Previous disk");
      rrhk_help_key(help, RRHK_HELP_MACHINE, SDL_SCANCODE_PAGEDOWN, chord, "Next disk");
#endif
   }
#endif
   rrhk_help_key(help, RRHK_HELP_MACHINE, SDLK_h, letter, "Help");
   rrhk_help_key(help, RRHK_HELP_MACHINE, SDLK_o, letter, "Options");
   rrhk_help_key(help, RRHK_HELP_MACHINE, SDL_SCANCODE_RETURN, chord, "Display");
   rrhk_help_key(help, RRHK_HELP_MACHINE, SDLK_q, letter, "Quit at once");
   if (rrhk_fkeys_guest()) rrhk_help_note(help, RRHK_HELP_MACHINE, RRC_HELP_FKEYS);
}
/* Preferences written when the game closes, as the former host did (the keyboard's owner is the game's own, in player.cfg). */
static void player_store_exit(void) {
   const RrhkUi *ui = rrhk_ui();
   if (!ca.windowed || !ui->ini_file[0] || !rrhk_write_ready()) return;     /* D36: the profile, if it is still there */
   rr_display_save(ui->ini_file, ui->data_dir, RRC_INI_SECTION, L"autofire", ui->autofire != 0);
}
