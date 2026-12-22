/* Atari ST adapter for the host kit (docs/HOST_KIT.md, a computer like the X68000 and the Amiga). Original Retro-Recomp code,
 * MIT.
 *
 * Included by native/atarist_machine/atarist_player.c, which owns the Atari ST session (atarist_session.h) and defines the frontend
 * variables that rrhk_computer.inc reads. What the computers share (the guest keyboard and its Ctrl+Alt chords, the captured
 * mouse, the mouse-game profile, the floppy keys, the function keys, the rows of the F1 page, the window preferences) comes from
 * rrhk_computer.inc, unchanged; what is the ST's stays here: the joysticks of ports 1 and 0, the mouse of port 0, which of them player 1's pad is, the keys as
 * libretro key codes (Hatari's IKBD maps them to ST scan codes), the floppy changes, the picture and the sound of the session.
 * Guest state is never filtered. */
#include "hostkit/hostkit.h"
#include "retro_menu.h"
#include "runtime_i18n.h"
#include "display_settings.h"
#include "../../atarist_machine/atarist_snapshot.h"
#include "hostkit/words/atarist.inc"   /* its own game-menu words (rr_words_add) */
#include <math.h>

/* The actions, in menu order; the bit of an action is 1 << its index. Fire is the joystick's button (and the mouse's left
 * button in a mouse game), Button B the mouse's right button in a mouse game (an ST joystick has one button). */
enum { S_UP, S_DOWN, S_LEFT, S_RIGHT, S_FIRE, S_FIRE2, S_START, S_PAUSE, S_KEY1, S_ACTIONS = S_KEY1 + RRHK_KEY_ROWS };
#define S_NO_PAD ((SDL_GameControllerButton)SDL_CONTROLLER_BUTTON_INVALID)
static const RrhkAction s_actions[S_ACTIONS] = {
   {"Up", L"Up", 1u << S_UP, RRHK_DIR, 0, {SDL_SCANCODE_UP, SDL_SCANCODE_UNKNOWN}, {SDL_CONTROLLER_BUTTON_DPAD_UP, SDL_CONTROLLER_BUTTON_DPAD_UP}},
   {"Down", L"Down", 1u << S_DOWN, RRHK_DIR, 0, {SDL_SCANCODE_DOWN, SDL_SCANCODE_UNKNOWN}, {SDL_CONTROLLER_BUTTON_DPAD_DOWN, SDL_CONTROLLER_BUTTON_DPAD_DOWN}},
   {"Left", L"Left", 1u << S_LEFT, RRHK_DIR, 0, {SDL_SCANCODE_LEFT, SDL_SCANCODE_UNKNOWN}, {SDL_CONTROLLER_BUTTON_DPAD_LEFT, SDL_CONTROLLER_BUTTON_DPAD_LEFT}},
   {"Right", L"Right", 1u << S_RIGHT, RRHK_DIR, 0, {SDL_SCANCODE_RIGHT, SDL_SCANCODE_UNKNOWN}, {SDL_CONTROLLER_BUTTON_DPAD_RIGHT, SDL_CONTROLLER_BUTTON_DPAD_RIGHT}},
   {"Button A", L"Button A", 1u << S_FIRE, RRHK_FACE, 0, {SDL_SCANCODE_S, SDL_SCANCODE_UNKNOWN}, {SDL_CONTROLLER_BUTTON_A, SDL_CONTROLLER_BUTTON_A}, NULL, SDLK_w},
   {"Button B", L"Button B", 1u << S_FIRE2, RRHK_FACE, 0, {SDL_SCANCODE_D, SDL_SCANCODE_UNKNOWN}, {SDL_CONTROLLER_BUTTON_B, SDL_CONTROLLER_BUTTON_B}, NULL, SDLK_x},
   {"Start", L"Start", 1u << S_START, RRHK_SYSTEM, 0, {SDL_SCANCODE_RETURN, SDL_SCANCODE_UNKNOWN}, {SDL_CONTROLLER_BUTTON_START, SDL_CONTROLLER_BUTTON_START}},
   {"Pause", L"Pause", 1u << S_PAUSE, RRHK_SYSTEM, 0, {SDL_SCANCODE_UNKNOWN, SDL_SCANCODE_UNKNOWN}, {S_NO_PAD, S_NO_PAD}},
   RRHK_KEY_ACTIONS(S_KEY1)};
#define S_BIT(action) (1u << (action))

#define RRC_UP S_UP
#define RRC_DOWN S_DOWN
#define RRC_LEFT S_LEFT
#define RRC_RIGHT S_RIGHT
#define RRC_BUTTON_A S_FIRE
#define RRC_BUTTON_B S_FIRE2
#define RRC_START S_START
#define RRC_PAUSE S_PAUSE
#define RRC_BIT(action) S_BIT(action)
#define RRC_INI_SECTION L"AtariST"
#define RRC_KEYBOARD_ON "Full guest keyboard: ON (every key sent to the Atari ST)"
#define RRC_HELP_FKEYS "F1 to F10 alone: the computer's"
#define RRC_HELP_MOUSE 1
#define RRC_HELP_DISKS 1   /* the game's disks and the blank save disk; no drive B, no eject (s_disks) */
#include "hostkit/adapters/rrhk_computer.inc"

/* The libretro key code of an SDL scancode (the code Hatari's frontend maps to an ST scan code), 0: none. Home is ClrHome,
 * End Undo, Page Up Help (as on Hatari's own host); the keypad keeps its keys. */
static unsigned s_retro_key(SDL_Scancode k) {
   static const struct { SDL_Scancode scan; unsigned key; } map[] = {
      {SDL_SCANCODE_ESCAPE, RETROK_ESCAPE}, {SDL_SCANCODE_GRAVE, RETROK_BACKQUOTE}, {SDL_SCANCODE_MINUS, RETROK_MINUS},
      {SDL_SCANCODE_EQUALS, RETROK_EQUALS}, {SDL_SCANCODE_BACKSPACE, RETROK_BACKSPACE}, {SDL_SCANCODE_TAB, RETROK_TAB},
      {SDL_SCANCODE_LEFTBRACKET, RETROK_LEFTBRACKET}, {SDL_SCANCODE_RIGHTBRACKET, RETROK_RIGHTBRACKET},
      {SDL_SCANCODE_RETURN, RETROK_RETURN}, {SDL_SCANCODE_SEMICOLON, RETROK_SEMICOLON}, {SDL_SCANCODE_APOSTROPHE, RETROK_QUOTE},
      {SDL_SCANCODE_BACKSLASH, RETROK_BACKSLASH}, {SDL_SCANCODE_NONUSHASH, RETROK_BACKSLASH}, {SDL_SCANCODE_COMMA, RETROK_COMMA},
      {SDL_SCANCODE_PERIOD, RETROK_PERIOD}, {SDL_SCANCODE_SLASH, RETROK_SLASH}, {SDL_SCANCODE_SPACE, RETROK_SPACE},
      {SDL_SCANCODE_NONUSBACKSLASH, RETROK_LESS}, {SDL_SCANCODE_CAPSLOCK, RETROK_CAPSLOCK},
      {SDL_SCANCODE_LSHIFT, RETROK_LSHIFT}, {SDL_SCANCODE_RSHIFT, RETROK_RSHIFT}, {SDL_SCANCODE_LCTRL, RETROK_LCTRL},
      {SDL_SCANCODE_RCTRL, RETROK_RCTRL}, {SDL_SCANCODE_LALT, RETROK_LALT}, {SDL_SCANCODE_RALT, RETROK_RALT},
      {SDL_SCANCODE_UP, RETROK_UP}, {SDL_SCANCODE_DOWN, RETROK_DOWN}, {SDL_SCANCODE_LEFT, RETROK_LEFT}, {SDL_SCANCODE_RIGHT, RETROK_RIGHT},
      {SDL_SCANCODE_INSERT, RETROK_INSERT}, {SDL_SCANCODE_DELETE, RETROK_DELETE}, {SDL_SCANCODE_HOME, RETROK_HOME},
      {SDL_SCANCODE_END, RETROK_END}, {SDL_SCANCODE_PAGEUP, RETROK_F13},
      {SDL_SCANCODE_KP_0, RETROK_KP0}, {SDL_SCANCODE_KP_1, RETROK_KP1}, {SDL_SCANCODE_KP_2, RETROK_KP2}, {SDL_SCANCODE_KP_3, RETROK_KP3},
      {SDL_SCANCODE_KP_4, RETROK_KP4}, {SDL_SCANCODE_KP_5, RETROK_KP5}, {SDL_SCANCODE_KP_6, RETROK_KP6}, {SDL_SCANCODE_KP_7, RETROK_KP7},
      {SDL_SCANCODE_KP_8, RETROK_KP8}, {SDL_SCANCODE_KP_9, RETROK_KP9}, {SDL_SCANCODE_KP_PERIOD, RETROK_KP_PERIOD},
      {SDL_SCANCODE_KP_LEFTPAREN, RETROK_LEFTPAREN}, {SDL_SCANCODE_KP_RIGHTPAREN, RETROK_RIGHTPAREN}, {SDL_SCANCODE_KP_DIVIDE, RETROK_KP_DIVIDE}, {SDL_SCANCODE_KP_MULTIPLY, RETROK_KP_MULTIPLY},
      {SDL_SCANCODE_KP_MINUS, RETROK_KP_MINUS}, {SDL_SCANCODE_KP_PLUS, RETROK_KP_PLUS}, {SDL_SCANCODE_KP_ENTER, RETROK_KP_ENTER},
      {SDL_SCANCODE_F1, RETROK_F1}, {SDL_SCANCODE_F2, RETROK_F2}, {SDL_SCANCODE_F3, RETROK_F3}, {SDL_SCANCODE_F4, RETROK_F4},
      {SDL_SCANCODE_F5, RETROK_F5}, {SDL_SCANCODE_F6, RETROK_F6}, {SDL_SCANCODE_F7, RETROK_F7}, {SDL_SCANCODE_F8, RETROK_F8},
      {SDL_SCANCODE_F9, RETROK_F9}, {SDL_SCANCODE_F10, RETROK_F10}};
   unsigned n;
   if (k >= SDL_SCANCODE_A && k <= SDL_SCANCODE_Z) return RETROK_a + (unsigned)(k - SDL_SCANCODE_A);
   if (k >= SDL_SCANCODE_1 && k <= SDL_SCANCODE_9) return RETROK_1 + (unsigned)(k - SDL_SCANCODE_1);
   if (k == SDL_SCANCODE_0) return RETROK_0;
   for (n = 0; n < sizeof map / sizeof map[0]; n++) if (map[n].scan == k) return map[n].key;
   return 0;
}

static struct {
   int16_t audio[2 * 8192];
   size_t audio_count, audio_taken;
   uint8_t held[RETROK_LAST];       /* the keys the guest holds, to send changes only */
   unsigned settle;                 /* frames to wait after a state load: its restore released the keys the guest held, the keys still held are pressed again after it */
   bool effects_off;                /* a silent frame, or a guest in a match: the disk-writes file is not written (side_effects) */
   bool save_put;                   /* the host's written disk was given to this guest (session_save_put) */
   bool save_kept;                  /* the host's saved disk was too big for the match: its file is not written back */
   char commit_path[PATH_CAP];      /* the host's own disk-writes file */
   uint8_t *boot, *scratch;         /* in a match: the machine after its first frame (a restart goes back to it) and room to compose the restart */
   size_t boot_size, capacity;
   int rate; unsigned rate_held;    /* the picture rate of the last live frame, and for how many frames it has held */
} sa;

/* ---- what player 1's pad is: the joystick of port 1 (the default) or the mouse -------------------------------------------------
 * The row « Acts as » at the top of player 1's gamepad page (the shell's RrhkPadRow, as the Amiga's « Mouse port »). As the mouse the
 * pad is what a mouse game's is on every computer (rrhk_computer.inc: mouse_game): its stick and its directions move the pointer,
 * Button A and Button B are the left and the right button, Start stays Return, and a control that holds a key stays that key.
 * Player 2's joystick is not concerned. Kept per game, one line "pad=N" in pad-mode.cfg beside the game's player.cfg. */
static bool s_pad_mouse;

/* Whether this PC's pad is the mouse now. In a match with one controller per player (a port a seat) the machine's mouse is the host's
 * (seat_map.pointers: port 0's), so a guest's pad stays its joystick there. Asked for what this PC sends only, never for what the
 * machine is given (s_inputs). */
static bool s_pad_is_mouse(void) {
   return s_pad_mouse && !(rrhk_session_active() && rrhk_session_guest() && rrhk_session_ports() > 1);
}
static bool s_pad_mode_path(wchar_t *wide, size_t capacity) {
   static const wchar_t keys_name[] = L"pad-keys.cfg", name[] = L"pad-mode.cfg";      /* the same folder, a name of the same length */
   if (!x_pad_keys_path(wide, capacity)) return false;
   memcpy(wide + wcslen(wide) - (sizeof keys_name / sizeof keys_name[0] - 1), name, sizeof name);
   return true;
}
static void s_pad_mode_load(void) {
   static wchar_t path[PATH_CAP];
   FILE *f = s_pad_mode_path(path, PATH_CAP) ? rr_fopen(path, L"rb") : NULL;
   int mode = 0;
   char extra;
   s_pad_mouse = mouse_game;                      /* what the conversion says; the joystick for every game today */
   if (!f) return;
   if (fscanf(f, "pad=%d %c", &mode, &extra) == 1 && (mode == 0 || mode == 1)) s_pad_mouse = mode != 0;      /* anything else: the default */
   fclose(f);
}
static int s_pad_mode(void) { return s_pad_mouse; }
static void s_pad_mode_set(int mode) {
   static wchar_t path[PATH_CAP];
   FILE *f;
   s_pad_mouse = mode != 0;
   if (!s_pad_mode_path(path, PATH_CAP) || !(f = rr_fopen(path, L"wb"))) return;
   fprintf(f, "pad=%d\n", mode != 0);
   fclose(f);
}
static int s_pad_mode_icon(void) { return s_pad_is_mouse() ? RR_ICON_ROW_PORT_MOUSE : RR_ICON_ROW_PORT_JOYSTICK; }
static const char *const s_pad_modes[2] = {"Joystick", "Mouse"};
static const RrhkPadRow s_pad_rows[1] = {{1, "Acts as", 2, s_pad_modes, s_pad_mode, s_pad_mode_set, s_pad_mode_icon}};

/* In a match the setting is each player's own, so no machine may read it: a seat whose pad is the mouse says so in what it sends. Its
 * pointer (port 0's of the RUN, the same on every seat) carries `secondary`, a button no mouse of a computer has, while its pad holds
 * a direction or Button A, and every seat then leaves player 1's joystick at rest for that frame (s_inputs). */
static bool s_session_mouse(RrhkPointer *mouse) {
   int x = 0, y = 0;
   SDL_GameController *pad = rrhk_ui()->pads[0];
   mouse_game = s_pad_is_mouse();
   if (!x_session_mouse(mouse)) return false;
   if (!mouse_game) return true;
   if (pad) rrhk_stick_travel(SDL_GameControllerGetAxis(pad, SDL_CONTROLLER_AXIS_LEFTX), SDL_GameControllerGetAxis(pad, SDL_CONTROLLER_AXIS_LEFTY), &x, &y);
   mouse->secondary = x || y || rrc_held(S_UP) || rrc_held(S_DOWN) || rrc_held(S_LEFT) || rrc_held(S_RIGHT) || rrc_held(S_FIRE) || x_action_held(0, S_FIRE);
   return true;
}

static unsigned s_joystick_bits(uint16_t pad) {
   unsigned bits = 0;
   if (pad & S_BIT(S_UP)) bits |= RR_ST_JOY_UP;
   if (pad & S_BIT(S_DOWN)) bits |= RR_ST_JOY_DOWN;
   if (pad & S_BIT(S_LEFT)) bits |= RR_ST_JOY_LEFT;
   if (pad & S_BIT(S_RIGHT)) bits |= RR_ST_JOY_RIGHT;
   if (pad & S_BIT(S_FIRE)) bits |= RR_ST_JOY_FIRE;
   return bits;
}

static void s_keyboard(uint8_t held[RETROK_LAST], SDL_Keymod mod) {
   int k;
   for (k = 0; k < SDL_NUM_SCANCODES; k++) {
      unsigned code = rrc_guest_key(k, mod) ? s_retro_key((SDL_Scancode)k) : 0;
      if (code && code < RETROK_LAST) held[code] = 1;
   }
}

/* The guest's inputs of this frame from the kit's pad words, the keyboard and the mouse: player 1 is the joystick of port 1,
 * player 2 the joystick of port 0 (where the mouse is plugged: a two-player game unplugs it). */
static void s_inputs(void) {
   uint8_t held[RETROK_LAST];
   unsigned bits1 = 0, bits0 = 0, n;
   int left = 0, right = 0, dx = 0, dy = 0;
   SDL_Keymod mod = SDL_GetModState();
   memset(held, 0, sizeof held);
   mouse_game = s_pad_is_mouse();
   player_poll();
   if (!player_blocked() && input_focus) {
      if (!mouse_game) bits1 = s_joystick_bits(ca.pad[0]);
      bits0 = s_joystick_bits(ca.pad[1]);
      left = player_mouse(RETRO_DEVICE_ID_MOUSE_LEFT, mouse_grab && (mouse_buttons & SDL_BUTTON_LMASK) != 0);
      right = player_mouse(RETRO_DEVICE_ID_MOUSE_RIGHT, mouse_grab && (mouse_buttons & SDL_BUTTON_RMASK) != 0);
      dx = player_mouse(RETRO_DEVICE_ID_MOUSE_X, mouse_dx);
      dy = player_mouse(RETRO_DEVICE_ID_MOUSE_Y, mouse_dy);
      /* The keyboard and the keys the pads hold; Start is the guest's Return. */
      s_keyboard(held, mod);
      if (!guest_keyboard && player_start() > 0) held[RETROK_RETURN] = 1;
   }
   /* In a match the guest gets the frame's words and the host's keys only, the same on every seat, whatever this window's focus
    * or menus: the two joysticks, the keys the host types (session ABI 9), else Start as Return, the mouse of the frame (session
    * ABI 10, player_mouse). Never this PC's own « Acts as »: a pad that is the mouse says it in the frame's pointer (s_session_mouse). */
   if (rrhk_session_active()) {
      RrhkPointer pointer;
      memset(held, 0, sizeof held);
      left = player_mouse(RETRO_DEVICE_ID_MOUSE_LEFT, 0); right = player_mouse(RETRO_DEVICE_ID_MOUSE_RIGHT, 0);
      dx = player_mouse(RETRO_DEVICE_ID_MOUSE_X, 0); dy = player_mouse(RETRO_DEVICE_ID_MOUSE_Y, 0);
      bits1 = rrhk_session_pointer(0, &pointer) && pointer.secondary ? 0 : s_joystick_bits(ca.pad[0]);
      bits0 = s_joystick_bits(ca.pad[1]);
      s_keyboard(held, mod);
      if (!guest_keyboard && player_start() > 0) held[RETROK_RETURN] = 1;
   }
   rr_st_joystick(session, 1, bits1);
   rr_st_joystick(session, 0, bits0);
   rr_st_mouse(session, dx, dy, left, right);
   if (sa.settle && !--sa.settle) memset(sa.held, 0, sizeof sa.held);
   if (!sa.settle)
      for (n = 1; n < RETROK_LAST; n++)
         if (held[n] != sa.held[n]) { rr_st_key(session, n, held[n]); sa.held[n] = held[n]; }
}

/* A floppy change asked by the keys of rrhk_computer.inc (Ctrl+Alt+Page Up/Down): the previous or next disk in drive A, the
 * game's disks then the blank save disk. Drive B and eject are not offered (no game of the first scope needs them). */
static void s_disks(void) {
   unsigned count = rr_st_disk_count(session), index, at;
   char text[96];
   if (rrhk_session_active()) { want_eject = want_swap = false; return; }      /* a snapshot does not swap disks: no change in a match */
   if (want_eject) { want_eject = false; player_notice("Eject is not available on the Atari ST"); }
   if (!want_swap) return;
   want_swap = false;
   if (swap_drive) { player_notice("Drive B is not used"); return; }
   /* count + 1 places: the game's disks, then the save disk. */
   at = rr_st_disk_index(session) == RR_ST_SAVE_DISK ? count : rr_st_disk_index(session);
   at = (at + (swap_direction < 0 ? count : 1)) % (count + 1);
   index = at == count ? RR_ST_SAVE_DISK : at;
   if (rr_st_insert_disk(session, index) == 0) {
      if (index == RR_ST_SAVE_DISK) snprintf(text, sizeof text, "%s", rrhk_tr("Save disk in drive A", "Disquette de sauvegarde dans le lecteur A"));
      else snprintf(text, sizeof text, rrhk_tr("Disk %u of %u in drive A", "Disquette %u sur %u dans le lecteur A"), index + 1, count);
      if (ca.windowed) rrhk_notice(text, 3500);
   }
}

/* What the player shows: the whole picture Hatari draws (the ST screen and its borders, where overscan code draws too), never
 * cropped, on a 4:3 screen. */
static const uint32_t *s_pixels(void) {
   int w, h, stride;
   return rr_st_picture(session, &w, &h, &stride);
}
static int s_width(void) { int w, h, stride; rr_st_picture(session, &w, &h, &stride); return w; }
static int s_height(void) { int w, h, stride; rr_st_picture(session, &w, &h, &stride); return h; }

static size_t s_audio(int16_t *pcm, size_t capacity) {
   size_t n = sa.audio_count - sa.audio_taken;
   if (n > capacity) n = capacity;
   if (!n) { sa.audio_count = sa.audio_taken = 0; return 0; }
   memcpy(pcm, sa.audio + sa.audio_taken, n * sizeof(int16_t));
   sa.audio_taken += n;
   return n;
}

/* The kit paces the game, and decides Sync to display, by frame_seconds, which it reads at every frame. The machine's rate is
 * not known when the game opens: Hatari comes out of its reset at 60 Hz and the TOS of a PAL machine sets 50 Hz three frames
 * later (and a game may switch at any time). The rate is taken once it has held S_RATE_HELD frames, so that neither the reset
 * nor a frame or two at another rate moves the pace. Read once before the first frame, as before 1.15.7, it stayed at 60 Hz
 * for the whole game: on a 60 Hz screen a 50 Hz game was locked to it, 20 % too fast, and its sound piled up in the queue
 * (tools/atarist_display_rate_check.py). */
#define S_RATE_HELD 10u
static void s_follow_rate(void) {
   const int rate = rr_st_refresh_rate(session);
   sa.rate_held = rate == sa.rate ? sa.rate_held + 1 : 1;
   sa.rate = rate;
   if (sa.rate_held == S_RATE_HELD && rate > 0) ((RrhkMachine *)rrhk_adapter())->frame_seconds = 1.0 / (double)rate;
}

static bool s_run_frame(uint16_t p1, uint16_t p2) {
   size_t got;
   int w, h, stride;
   rrc_pads(p1, p2);
   fast_forward = x_fast_forward();
   live_test_tick(frame_number);
   s_inputs();
   s_disks();
   if (rr_st_frame(session) != 0) { fail(rr_st_error(session)); return false; }
   frame_number++;
   if (!rrhk_session_silent()) s_follow_rate();      /* a frame run again after a correction is no new frame */
   if (sa.boot && !sa.boot_size && rrhk_session_active()) sa.boot_size = rr_st_snapshot_save(session, sa.boot, sa.capacity);      /* the first frame of a match: what a restart goes back to */
   if (!sa.effects_off) writes_tick(false);
   rr_st_picture(session, &w, &h, &stride);
   if (w > 0 && h > 0) { width = (unsigned)w; height = (unsigned)h; }
   if (sa.audio_taken) { memmove(sa.audio, sa.audio + sa.audio_taken, (sa.audio_count - sa.audio_taken) * sizeof(int16_t)); sa.audio_count -= sa.audio_taken; sa.audio_taken = 0; }
   got = rr_st_audio(session, sa.audio + sa.audio_count, (sizeof sa.audio / sizeof sa.audio[0] - sa.audio_count) / 2);
   sa.audio_count += got * 2;
   if (rrhk_session_silent()) sa.audio_count = sa.audio_taken = 0;      /* frames run again after a load make no sound */
   return !quit_requested && (!frame_limit || frame_number < frame_limit);
}
static void s_pause(bool paused) { (void)paused; }
static int s_players(void) { return 2; }
/* A reset boots the machine again (alone: the process restarts itself, the session is one per process). */
static void s_reset(void) {
   /* In a match the machine restarts in place, from the state after its first frame (the process stays: the session is its own); alone it boots again as a new process. */
   if (rrhk_session_active() && sa.boot_size && rr_st_snapshot_restart(session, sa.boot, sa.boot_size, sa.scratch, sa.capacity)) {
      memset(sa.held, 0, sizeof sa.held);
      return;
   }
   restart_requested = true; quit_requested = true;
   rrhk_resume_fresh_child();      /* D38: the process this one starts again begins fresh, and this stop saves nothing */
}
static uint64_t s_zero(void) { return 0; }
static uint64_t s_interpreted(void) { return rr_st_interpreted_count(session); }
static uint64_t s_input_frame(void) { return frame_number; }
static bool s_state_ready(void) { return true; }
/* D38: a windowed run of the converter's (--frames) never resumes and never writes a last session. */
static bool s_unattended(void) { return frame_limit != 0; }
static bool s_state_path(wchar_t *path, size_t capacity) { return rr_from_utf8(state_slot, path, capacity) != 0; }
static bool s_state_file(const wchar_t *path, bool load) {
   char utf8[PATH_CAP];
   if (!rr_to_utf8(path, utf8, sizeof utf8)) return false;
   if (load) {
      if (state_load(utf8)) return false;
      sa.settle = 3;                /* Hatari restores inside the next frame: the keys are pressed again after it */
      return true;
   }
   return state_save(utf8, false) == 0;
}

/* Multiplayer (hostkit_session.h): the in-process snapshot of atarist_snapshot.h, its digest, and what a frame may do outside the guest. */
/* A key is an edge the guest's keyboard controller queues (the queue is in the snapshot), so which keys this adapter holds down goes
 * with it: one byte per key after the snapshot (Start's Return and the keys the host types in a match). A load without it would press or
 * release them again. */
static size_t s_snap_bound(void) { return rr_st_snapshot_bound() + sizeof sa.held; }
static size_t s_snap_save(void *buffer, size_t capacity) {
   size_t size = capacity > sizeof sa.held ? rr_st_snapshot_save(session, buffer, capacity - sizeof sa.held) : 0;
   if (!size) return 0;
   memcpy((uint8_t *)buffer + size, sa.held, sizeof sa.held);
   return size + sizeof sa.held;
}
static bool s_snap_load(const void *buffer, size_t size) {
   if (size <= sizeof sa.held || !rr_st_snapshot_load(session, buffer, size - sizeof sa.held)) return false;
   memcpy(sa.held, (const uint8_t *)buffer + size - sizeof sa.held, sizeof sa.held);
   return true;
}
static uint64_t s_digest(void) { return rr_st_snapshot_digest(session); }
/* A silent frame and a guest's match write no file. */
static void s_side_effects(bool allowed) { sa.effects_off = !allowed; }
/* The host's written disk (session ABI 8): the table of sectors its game wrote, the same bytes as its disk-writes file. A guest plays on it in memory. */
static size_t s_session_save(void *out, size_t capacity) { return rr_st_session_save(session, out, capacity); }
static bool s_session_save_put(const void *in, size_t size) {
   if (!size || rr_st_writes_restore(session, (const uint8_t *)in, size)) return false;
   sa.save_put = true;
   return true;
}
/* A match ended cleanly: the host writes its file back, the table of sectors as it is in memory now (temporary file, then a rename; the file it replaces is kept as `.bak`).
 * Nothing is written when the match played on the untouched disks because the saved one was too big, or when the host has no file and wrote nothing. */
static bool s_session_save_commit(void) {
   uint8_t *data = NULL, *previous;
   uint32_t previous_size;
   size_t size;
   char temporary[PATH_CAP + 8], backup[PATH_CAP + 8];
   wchar_t from[PATH_CAP], to[PATH_CAP];
   FILE *f;
   bool ok;
   if (!sa.commit_path[0] || sa.save_kept) return false;
   if (!rr_st_writes_count(session)) return true;
   if (!(size = rr_st_writes_serialize(session, &data)) || !data) return false;
   snprintf(temporary, sizeof temporary, "%s.tmp", sa.commit_path);
   snprintf(backup, sizeof backup, "%s.bak", sa.commit_path);
   if ((previous = read_file(sa.commit_path, &previous_size))) {         /* the file it replaces, kept */
      f = open_utf8(backup, L"wb");
      ok = f && fwrite(previous, 1, previous_size, f) == previous_size;
      if (f && fclose(f)) ok = false;
      free(previous);
      if (!ok) { free(data); return false; }
   }
   if (!(f = open_utf8(temporary, L"wb"))) { free(data); return false; }
   ok = fwrite(data, 1, size, f) == size;
   free(data);
   return !fclose(f) && ok && rr_from_utf8(temporary, from, PATH_CAP) && rr_from_utf8(sa.commit_path, to, PATH_CAP) && rr_replace(from, to);
}

/* The match's disks are the host's: a guest without the host's writes starts from the export's own disks (what it wrote before is not read), and so does the host when its writes are
 * more than the match can carry. Neither writes its file during the match: the writes stay in memory. */
extern bool rrhk_session_guest(void);       /* the kit's: this seat is a guest in the match */
static void s_session_begin(uint64_t clock) {
   if (writes_path[0]) snprintf(sa.commit_path, sizeof sa.commit_path, "%s", writes_path);      /* the host's own file, written back once at a clean end */
   writes_path[0] = 0;
   if (rrhk_session_guest()) {
      if (!sa.save_put) rr_st_writes_forget(session);               /* a guest: the host had none */
   } else if (rr_st_writes_count(session) && !rr_st_session_save(session, NULL, 0)) {
      rr_st_writes_forget(session);
      sa.save_kept = true;                                           /* its file is left as it is: the match played on the untouched disks */
      player_notice("The saved disk is too big for a match: the game starts from its own disks");
   }
   sa.save_put = false;
   rr_st_session_begin(session, clock);
   if (!sa.boot && (sa.capacity = rr_st_snapshot_bound()) != 0) { sa.boot = (uint8_t *)malloc(sa.capacity); sa.scratch = (uint8_t *)malloc(sa.capacity); }
   sa.boot_size = 0;
}

/* The ST's keys as its keyboard is drawn, for the keys of the pad (docs/HOST_KIT.md D48). */
#define S_KEY_COLUMNS 13
static const RrhkGuestKey s_guest_keys[] = {
   {"ESC", NULL, SDL_SCANCODE_ESCAPE}, {"F1", NULL, SDL_SCANCODE_F1}, {"F2", NULL, SDL_SCANCODE_F2}, {"F3", NULL, SDL_SCANCODE_F3}, {"F4", NULL, SDL_SCANCODE_F4},
   {"F5", NULL, SDL_SCANCODE_F5}, {"F6", NULL, SDL_SCANCODE_F6}, {"F7", NULL, SDL_SCANCODE_F7}, {"F8", NULL, SDL_SCANCODE_F8}, {"F9", NULL, SDL_SCANCODE_F9},
   {"F10", NULL, SDL_SCANCODE_F10}, {"HLP", "HELP", SDL_SCANCODE_PAGEUP}, {"UND", "UNDO", SDL_SCANCODE_END},
   {"`", NULL, SDL_SCANCODE_GRAVE}, {"1", NULL, SDL_SCANCODE_1}, {"2", NULL, SDL_SCANCODE_2}, {"3", NULL, SDL_SCANCODE_3}, {"4", NULL, SDL_SCANCODE_4},
   {"5", NULL, SDL_SCANCODE_5}, {"6", NULL, SDL_SCANCODE_6}, {"7", NULL, SDL_SCANCODE_7}, {"8", NULL, SDL_SCANCODE_8}, {"9", NULL, SDL_SCANCODE_9},
   {"0", NULL, SDL_SCANCODE_0}, {"-", NULL, SDL_SCANCODE_MINUS}, {"=", NULL, SDL_SCANCODE_EQUALS},
   {"TAB", NULL, SDL_SCANCODE_TAB}, {"Q", NULL, SDL_SCANCODE_Q}, {"W", NULL, SDL_SCANCODE_W}, {"E", NULL, SDL_SCANCODE_E}, {"R", NULL, SDL_SCANCODE_R},
   {"T", NULL, SDL_SCANCODE_T}, {"Y", NULL, SDL_SCANCODE_Y}, {"U", NULL, SDL_SCANCODE_U}, {"I", NULL, SDL_SCANCODE_I}, {"O", NULL, SDL_SCANCODE_O},
   {"P", NULL, SDL_SCANCODE_P}, {"[", NULL, SDL_SCANCODE_LEFTBRACKET}, {"]", NULL, SDL_SCANCODE_RIGHTBRACKET},
   {"CTL", "CONTROL", SDL_SCANCODE_LCTRL}, {"A", NULL, SDL_SCANCODE_A}, {"S", NULL, SDL_SCANCODE_S}, {"D", NULL, SDL_SCANCODE_D}, {"F", NULL, SDL_SCANCODE_F},
   {"G", NULL, SDL_SCANCODE_G}, {"H", NULL, SDL_SCANCODE_H}, {"J", NULL, SDL_SCANCODE_J}, {"K", NULL, SDL_SCANCODE_K}, {"L", NULL, SDL_SCANCODE_L},
   {";", NULL, SDL_SCANCODE_SEMICOLON}, {"'", NULL, SDL_SCANCODE_APOSTROPHE}, {"RET", "RETURN", SDL_SCANCODE_RETURN},
   {"SH", "LEFT SHIFT", SDL_SCANCODE_LSHIFT}, {"<", NULL, SDL_SCANCODE_NONUSBACKSLASH}, {"Z", NULL, SDL_SCANCODE_Z}, {"X", NULL, SDL_SCANCODE_X},
   {"C", NULL, SDL_SCANCODE_C}, {"V", NULL, SDL_SCANCODE_V}, {"B", NULL, SDL_SCANCODE_B}, {"N", NULL, SDL_SCANCODE_N}, {"M", NULL, SDL_SCANCODE_M},
   {",", NULL, SDL_SCANCODE_COMMA}, {".", NULL, SDL_SCANCODE_PERIOD}, {"/", NULL, SDL_SCANCODE_SLASH}, {"SHR", "RIGHT SHIFT", SDL_SCANCODE_RSHIFT},
   {"ALT", "ALTERNATE", SDL_SCANCODE_LALT}, {"SPC", "SPACE", SDL_SCANCODE_SPACE}, {"CAP", "CAPS LOCK", SDL_SCANCODE_CAPSLOCK}, {"\\", NULL, SDL_SCANCODE_BACKSLASH},
   {"BKS", "BACKSPACE", SDL_SCANCODE_BACKSPACE}, {"DEL", "DELETE", SDL_SCANCODE_DELETE}, {"INS", "INSERT", SDL_SCANCODE_INSERT},
   {"HOM", "CLR HOME", SDL_SCANCODE_HOME}, {"^", "CURSOR UP", SDL_SCANCODE_UP}, {"v", "CURSOR DOWN", SDL_SCANCODE_DOWN}, {"<", "CURSOR LEFT", SDL_SCANCODE_LEFT},
   {">", "CURSOR RIGHT", SDL_SCANCODE_RIGHT}, {0},
   {"k7", "KEYPAD 7", SDL_SCANCODE_KP_7}, {"k8", "KEYPAD 8", SDL_SCANCODE_KP_8}, {"k9", "KEYPAD 9", SDL_SCANCODE_KP_9}, {"k-", "KEYPAD -", SDL_SCANCODE_KP_MINUS},
   {"k4", "KEYPAD 4", SDL_SCANCODE_KP_4}, {"k5", "KEYPAD 5", SDL_SCANCODE_KP_5}, {"k6", "KEYPAD 6", SDL_SCANCODE_KP_6}, {"k+", "KEYPAD +", SDL_SCANCODE_KP_PLUS},
   {"k/", "KEYPAD /", SDL_SCANCODE_KP_DIVIDE}, {"k*", "KEYPAD *", SDL_SCANCODE_KP_MULTIPLY}, {"k(", "KEYPAD (", SDL_SCANCODE_KP_LEFTPAREN}, {"k)", "KEYPAD )", SDL_SCANCODE_KP_RIGHTPAREN}, {0},
   {"k1", "KEYPAD 1", SDL_SCANCODE_KP_1}, {"k2", "KEYPAD 2", SDL_SCANCODE_KP_2}, {"k3", "KEYPAD 3", SDL_SCANCODE_KP_3}, {"k0", "KEYPAD 0", SDL_SCANCODE_KP_0},
   {"k.", "KEYPAD .", SDL_SCANCODE_KP_PERIOD}, {"kE", "KEYPAD ENTER", SDL_SCANCODE_KP_ENTER}, {0}, {0}, {0}, {0}, {0}, {0}, {0}};
/* What a control of the pad does without a key, on the gamepad page: Return, the joystick (NULL) or the mouse. */
static const char *s_pad_default(int player, int action) {
   if (action == S_START) return "RETURN";
   if (player || action > S_FIRE2 || !s_pad_is_mouse()) return NULL;
   return rr_tr(action == S_FIRE ? "Left click" : action == S_FIRE2 ? "Right click" : "Mouse");
}

const RrhkMachine *rrhk_adapter(void) {
   static RrhkMachine machine;
   if (!machine.actions) {
      memset(&machine, 0, sizeof machine);
      machine.ini_section = L"AtariST"; machine.console_name = "Atari ST";
      machine.table_players = 2; machine.players = s_players;
      machine.actions = s_actions; machine.action_count = S_ACTIONS;
      machine.up = S_UP; machine.down = S_DOWN; machine.left = S_LEFT; machine.right = S_RIGHT; machine.start = S_START;
      machine.max_width = RR_ST_PICTURE_MAX_WIDTH; machine.max_height = RR_ST_PICTURE_MAX_HEIGHT;
      machine.frame_seconds = 1.0 / 50.0;          /* until s_follow_rate knows the machine's */
      machine.audio_model = RRHK_AUDIO_QUEUE; machine.audio_rate = 44100; machine.audio_chunked = true;
      machine.video_section = L"AtariST"; machine.autofire_section = L"AtariST"; machine.indexed_bindings = true;
      machine.machine_fkeys = 10;
      machine.save_failed_en = "Cannot save game state"; machine.save_failed_fr = "Impossible de sauvegarder";
      machine.reset = s_reset; machine.run_frame = s_run_frame; machine.pause = s_pause;
      machine.pixels = s_pixels; machine.visible_width = s_width; machine.visible_height = s_height; machine.raster_height = s_height;
      machine.display_width = s_width;
      machine.audio = s_audio; machine.interpreted = s_interpreted; machine.audio_interpreted = s_zero;
      machine.native_caption = RRHK_CORE_CAPTION;
      machine.state_path = s_state_path; machine.state_ready = s_state_ready; machine.state_file = s_state_file; machine.resume = true; machine.unattended = s_unattended; machine.input_frame = s_input_frame;
      machine.settings_loaded = x_settings_loaded; machine.help_rows = x_help_rows;
      machine.option_rows = x_option_rows; machine.key_event = x_key_event;
      machine.frame_start = x_frame_start; machine.finished = x_finished;
      machine.event = x_event; machine.keyboard_pad = x_keyboard_pad; machine.fast_forward = x_fast_forward; machine.game_rect = x_game_rect;
      machine.action_held = x_action_held; machine.combo_actions = 1u << RRC_PAUSE;
      machine.snap_bound = s_snap_bound; machine.snap_save = s_snap_save; machine.snap_load = s_snap_load;
      machine.digest = s_digest; machine.side_effects = s_side_effects; machine.session_begin = s_session_begin;
      machine.session_keys = x_session_keys;
      machine.session_mouse = s_session_mouse;
      machine.words = RR_WORDS_ATARIST_ROWS; machine.word_count = RR_WORDS_ATARIST_COUNT;
      machine.pad_rows = s_pad_rows; machine.pad_row_count = 1;      /* « Acts as » on player 1's gamepad page */
      machine.session_save = s_session_save; machine.session_save_put = s_session_save_put; machine.session_save_commit = s_session_save_commit;
      rrc_pad_key_table(&machine, s_guest_keys, sizeof s_guest_keys / sizeof s_guest_keys[0], S_KEY_COLUMNS, S_KEY1, s_pad_default);
   }
   return &machine;
}

/* The windowed game: the kit runs the loop and calls s_run_frame for each guest frame. */
static int player_run_windowed(const char *title) {
   RrhkMachine *machine = (RrhkMachine *)rrhk_adapter();
   machine->audio_rate = rr_st_audio_rate(session);
   s_pad_mode_load();
   ca.windowed = true;
   return rrhk_main(machine, title, 2);
}
