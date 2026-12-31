/* Commodore 64 adapter for the host kit (docs/HOST_KIT.md, a computer like the Atari ST and the CPC). Original Retro-Recomp code, MIT.
 *
 * Included by native/c64_machine/c64_player.c, which owns the session (c64_session.h) and defines the frontend variables that rrhk_computer.inc
 * reads. What the computers share comes from rrhk_computer.inc, unchanged; what is the C64's stays here:
 *  - the joysticks: player 1 plays in control port 2, where the games for one player read it, player 2 in port 1; « Player 1's port » (F2's
 *    options, Ctrl+Alt+J: RrhkMachine.swap) swaps them, per game;
 *  - the keyboard by position (c_key_at): Escape is RUN/STOP, Tab CTRL, Ctrl and Alt the Commodore key, Page Up RESTORE, F1-F8 the C64's f1-f8
 *    (an even one is SHIFT and the key before, as on the machine), the cursor keys its two keys with or without SHIFT;
 *  - the disks of the game and the blank save disk (Ctrl+Alt+Page Up/Down);
 *  - the keys that a PC does not have: said at the start, listed first in the help and in the chooser, RUN/STOP on the pad's X and SPACE on its B;
 *  - an exported game starts after the load of its first program (c64_player.c from_started). Where it loads (`--power-on`), fast forward by itself:
 *    the real drive takes a minute or more. Nothing the player does stops it, and nothing of the player reaches the machine meanwhile. Ctrl+F5
 *    held does the same for the loads of the game itself. */
#include "hostkit/hostkit.h"
#include "retro_menu.h"
#include "runtime_i18n.h"
#include "hostkit/words/c64.inc"   /* its own game-menu words (rr_words_add) */
#include "display_settings.h"
#include <math.h>

/* The four libretro mouse ids rrhk_computer.inc names (no mouse on these games: they only keep its code compiling). */
#ifndef RETRO_DEVICE_ID_MOUSE_X
#define RETRO_DEVICE_ID_MOUSE_X 0
#define RETRO_DEVICE_ID_MOUSE_Y 1
#define RETRO_DEVICE_ID_MOUSE_LEFT 2
#define RETRO_DEVICE_ID_MOUSE_RIGHT 3
#endif

/* The actions, in menu order; the bit of an action is 1 << its index. A C64 joystick has one button: the other controls press keys. */
enum { C_UP, C_DOWN, C_LEFT, C_RIGHT, C_FIRE, C_SECOND, C_START, C_SELECT, C_PAUSE, C_KEY1, C_ACTIONS = C_KEY1 + RRHK_KEY_ROWS };
#define C_NO_PAD ((SDL_GameControllerButton)SDL_CONTROLLER_BUTTON_INVALID)
static const RrhkAction c_actions[C_ACTIONS] = {
   {"Up", L"Up", 1u << C_UP, RRHK_DIR, 0, {SDL_SCANCODE_UP, SDL_SCANCODE_UNKNOWN}, {SDL_CONTROLLER_BUTTON_DPAD_UP, SDL_CONTROLLER_BUTTON_DPAD_UP}},
   {"Down", L"Down", 1u << C_DOWN, RRHK_DIR, 0, {SDL_SCANCODE_DOWN, SDL_SCANCODE_UNKNOWN}, {SDL_CONTROLLER_BUTTON_DPAD_DOWN, SDL_CONTROLLER_BUTTON_DPAD_DOWN}},
   {"Left", L"Left", 1u << C_LEFT, RRHK_DIR, 0, {SDL_SCANCODE_LEFT, SDL_SCANCODE_UNKNOWN}, {SDL_CONTROLLER_BUTTON_DPAD_LEFT, SDL_CONTROLLER_BUTTON_DPAD_LEFT}},
   {"Right", L"Right", 1u << C_RIGHT, RRHK_DIR, 0, {SDL_SCANCODE_RIGHT, SDL_SCANCODE_UNKNOWN}, {SDL_CONTROLLER_BUTTON_DPAD_RIGHT, SDL_CONTROLLER_BUTTON_DPAD_RIGHT}},
   {"Button A", L"Button A", 1u << C_FIRE, RRHK_FACE, 0, {SDL_SCANCODE_S, SDL_SCANCODE_UNKNOWN}, {SDL_CONTROLLER_BUTTON_A, SDL_CONTROLLER_BUTTON_A}, NULL, SDLK_w},
   {"Button B", L"Button B", 1u << C_SECOND, RRHK_FACE, 0, {SDL_SCANCODE_D, SDL_SCANCODE_UNKNOWN}, {SDL_CONTROLLER_BUTTON_B, SDL_CONTROLLER_BUTTON_B}, NULL, SDLK_x},
   {"Start", L"Start", 1u << C_START, RRHK_SYSTEM, 0, {SDL_SCANCODE_RETURN, SDL_SCANCODE_UNKNOWN}, {SDL_CONTROLLER_BUTTON_START, SDL_CONTROLLER_BUTTON_START}},
   {"Select", L"Select", 1u << C_SELECT, RRHK_SYSTEM, 0, {SDL_SCANCODE_UNKNOWN, SDL_SCANCODE_UNKNOWN}, {SDL_CONTROLLER_BUTTON_BACK, SDL_CONTROLLER_BUTTON_BACK}},
   {"Pause", L"Pause", 1u << C_PAUSE, RRHK_SYSTEM, 0, {SDL_SCANCODE_UNKNOWN, SDL_SCANCODE_UNKNOWN}, {C_NO_PAD, C_NO_PAD}},
   RRHK_KEY_ACTIONS(C_KEY1)};
#define C_BIT(action) (1u << (action))

#define RRC_UP C_UP
#define RRC_DOWN C_DOWN
#define RRC_LEFT C_LEFT
#define RRC_RIGHT C_RIGHT
#define RRC_BUTTON_A C_FIRE
#define RRC_BUTTON_B C_SECOND
#define RRC_START C_START
#define RRC_PAUSE C_PAUSE
#define RRC_BIT(action) C_BIT(action)
#define RRC_INI_SECTION L"C64"
#define RRC_KEYBOARD_ON "Full guest keyboard: ON (every key sent to the Commodore 64)"
#define RRC_HELP_FKEYS "F1-F8 alone: the C64's f1-f8; pad Select: f1"
#define RRC_HELP_MOUSE 0
#define RRC_HELP_DISKS 0                              /* listed by c_help_rows itself, at the top of the C64's page */
#include "hostkit/adapters/rrhk_computer.inc"
#include "hostkit/adapters/rrhk_save_held.inc"
#include "hostkit/adapters/rrhk_start_hint.inc"

/* ---- the keyboard, by position ---- */
enum { C_SHIFT = RR_C64_KEY(6, 4), C_NONE = 255 };       /* the right SHIFT: what the machine's own cursor-up needs */
/* The C64 key of an SDL scancode; *shift: with SHIFT held. */
static int c_key_at(int k, bool *shift) {
   static const struct { int scan; uint8_t key, shift; } map[] = {
      {SDL_SCANCODE_BACKSPACE, RR_C64_KEY(0, 0), 0}, {SDL_SCANCODE_RETURN, RR_C64_KEY(0, 1), 0}, {SDL_SCANCODE_KP_ENTER, RR_C64_KEY(0, 1), 0},
      {SDL_SCANCODE_RIGHT, RR_C64_KEY(0, 2), 0}, {SDL_SCANCODE_LEFT, RR_C64_KEY(0, 2), 1}, {SDL_SCANCODE_DOWN, RR_C64_KEY(0, 7), 0},
      {SDL_SCANCODE_UP, RR_C64_KEY(0, 7), 1}, {SDL_SCANCODE_F7, RR_C64_KEY(0, 3), 0}, {SDL_SCANCODE_F8, RR_C64_KEY(0, 3), 1},
      {SDL_SCANCODE_F1, RR_C64_KEY(0, 4), 0}, {SDL_SCANCODE_F2, RR_C64_KEY(0, 4), 1}, {SDL_SCANCODE_F3, RR_C64_KEY(0, 5), 0},
      {SDL_SCANCODE_F4, RR_C64_KEY(0, 5), 1}, {SDL_SCANCODE_F5, RR_C64_KEY(0, 6), 0}, {SDL_SCANCODE_F6, RR_C64_KEY(0, 6), 1},
      {SDL_SCANCODE_LSHIFT, RR_C64_KEY(1, 7), 0}, {SDL_SCANCODE_RSHIFT, RR_C64_KEY(6, 4), 0},
      {SDL_SCANCODE_MINUS, RR_C64_KEY(5, 0), 0}, {SDL_SCANCODE_EQUALS, RR_C64_KEY(5, 3), 0}, {SDL_SCANCODE_PERIOD, RR_C64_KEY(5, 4), 0},
      {SDL_SCANCODE_SEMICOLON, RR_C64_KEY(5, 5), 0}, {SDL_SCANCODE_LEFTBRACKET, RR_C64_KEY(5, 6), 0}, {SDL_SCANCODE_COMMA, RR_C64_KEY(5, 7), 0},
      {SDL_SCANCODE_INSERT, RR_C64_KEY(6, 0), 0}, {SDL_SCANCODE_RIGHTBRACKET, RR_C64_KEY(6, 1), 0}, {SDL_SCANCODE_APOSTROPHE, RR_C64_KEY(6, 2), 0},
      {SDL_SCANCODE_HOME, RR_C64_KEY(6, 3), 0}, {SDL_SCANCODE_BACKSLASH, RR_C64_KEY(6, 5), 0}, {SDL_SCANCODE_NONUSHASH, RR_C64_KEY(6, 5), 0},
      {SDL_SCANCODE_DELETE, RR_C64_KEY(6, 6), 0}, {SDL_SCANCODE_NONUSBACKSLASH, RR_C64_KEY(6, 6), 0}, {SDL_SCANCODE_SLASH, RR_C64_KEY(6, 7), 0},
      {SDL_SCANCODE_GRAVE, RR_C64_KEY(7, 1), 0}, {SDL_SCANCODE_TAB, RR_C64_KEY(7, 2), 0}, {SDL_SCANCODE_SPACE, RR_C64_KEY(7, 4), 0},
      {SDL_SCANCODE_LCTRL, RR_C64_KEY(7, 5), 0}, {SDL_SCANCODE_LALT, RR_C64_KEY(7, 5), 0}, {SDL_SCANCODE_ESCAPE, RR_C64_KEY(7, 7), 0},
      {SDL_SCANCODE_PAGEUP, RR_C64_KEY_RESTORE, 0},
      {SDL_SCANCODE_KP_PLUS, RR_C64_KEY(5, 0), 0}, {SDL_SCANCODE_KP_MINUS, RR_C64_KEY(5, 3), 0}, {SDL_SCANCODE_KP_MULTIPLY, RR_C64_KEY(6, 1), 0},
      {SDL_SCANCODE_KP_DIVIDE, RR_C64_KEY(6, 7), 0}, {SDL_SCANCODE_KP_PERIOD, RR_C64_KEY(5, 4), 0}};
   /* A to Z, then 1 to 9 and 0, as the matrix has them */
   static const uint8_t letters[26] = {
      RR_C64_KEY(1, 2), RR_C64_KEY(3, 4), RR_C64_KEY(2, 4), RR_C64_KEY(2, 2), RR_C64_KEY(1, 6), RR_C64_KEY(2, 5), RR_C64_KEY(3, 2), RR_C64_KEY(3, 5),
      RR_C64_KEY(4, 1), RR_C64_KEY(4, 2), RR_C64_KEY(4, 5), RR_C64_KEY(5, 2), RR_C64_KEY(4, 4), RR_C64_KEY(4, 7), RR_C64_KEY(4, 6), RR_C64_KEY(5, 1),
      RR_C64_KEY(7, 6), RR_C64_KEY(2, 1), RR_C64_KEY(1, 5), RR_C64_KEY(2, 6), RR_C64_KEY(3, 6), RR_C64_KEY(3, 7), RR_C64_KEY(1, 1), RR_C64_KEY(2, 7),
      RR_C64_KEY(3, 1), RR_C64_KEY(1, 4)};
   static const uint8_t digits[10] = {RR_C64_KEY(7, 0), RR_C64_KEY(7, 3), RR_C64_KEY(1, 0), RR_C64_KEY(1, 3), RR_C64_KEY(2, 0),
                                      RR_C64_KEY(2, 3), RR_C64_KEY(3, 0), RR_C64_KEY(3, 3), RR_C64_KEY(4, 0), RR_C64_KEY(4, 3)};
   unsigned n;
   *shift = false;
   if (k >= SDL_SCANCODE_A && k <= SDL_SCANCODE_Z) return letters[k - SDL_SCANCODE_A];
   if (k >= SDL_SCANCODE_1 && k <= SDL_SCANCODE_0) return digits[k - SDL_SCANCODE_1];
   if (k >= SDL_SCANCODE_KP_1 && k <= SDL_SCANCODE_KP_0) return digits[k - SDL_SCANCODE_KP_1];
   for (n = 0; n < sizeof map / sizeof map[0]; n++) if (map[n].scan == k) { *shift = map[n].shift != 0; return map[n].key; }
   return C_NONE;
}

/* ---- inputs ---- */
#define C_ROW_PORT (SDL_NUM_SCANCODES + 2)      /* the row's key: past the computers' keyboard row (+1), before the kit's own (+16) */
static struct {
   bool port1;                   /* player 1 plays in control port 1 */
   bool effects_off;             /* a silent frame, or a guest in a match: the disk-writes file is not written */
   bool save_put;                /* the host's written disks were given to this guest (session_save_put) */
   bool save_kept;               /* the host's writes were too big for a match: its file stays as it is */
   char commit_path[PATH_CAP + 8];      /* the host's disk-writes file, written back once at a clean end */
} sa;

static unsigned c_joystick(uint16_t pad) {
   return ((pad & C_BIT(C_UP)) ? RR_C64_JOY_UP : 0) | ((pad & C_BIT(C_DOWN)) ? RR_C64_JOY_DOWN : 0) | ((pad & C_BIT(C_LEFT)) ? RR_C64_JOY_LEFT : 0) |
          ((pad & C_BIT(C_RIGHT)) ? RR_C64_JOY_RIGHT : 0) | ((pad & C_BIT(C_FIRE)) ? RR_C64_JOY_FIRE : 0);
}

/* What the pad's other controls press when the player gave them no key (D48, c_pad_default names them): SPACE, RETURN and f1, where C64 games
 * ask for them. With full typing too: the keyboard is then the computer's alone, and the pad word holds a real pad only. */
static void c_pad_keys(uint8_t held[RR_C64_KEYS], uint16_t pad) {
   if (pad & C_BIT(C_SECOND)) held[RR_C64_KEY(7, 4)] = 1;
   if (pad & C_BIT(C_START)) held[RR_C64_KEY(0, 1)] = 1;
   if (pad & C_BIT(C_SELECT)) held[RR_C64_KEY(0, 4)] = 1;
}

/* The machine's inputs of the frame to come. In a match: the frame's words and the host's keys only, the same on every seat, player 1 in port 2.
 * Nothing until the first program runs (a part of the state, so the same on every seat): RUN/STOP would break the load, and a letter would stand
 * before the RUN that is typed at its end. */
static void c_inputs(void) {
   uint8_t held[RR_C64_KEYS];
   unsigned stick1 = 0, stick2 = 0;
   SDL_Keymod mod = SDL_GetModState();
   const bool swapped = sa.port1 && !rrc_session();
   memset(held, 0, sizeof held);
   player_poll();
   if (!rr_c64_starting(session) && (rrc_session() || (!player_blocked() && input_focus))) {
      int k;
      stick1 = c_joystick(ca.pad[0]); stick2 = c_joystick(ca.pad[1]);
      for (k = 0; k < SDL_NUM_SCANCODES; k++) {
         bool shift;
         int key;
         if (!rrc_guest_key(k, mod) || (key = c_key_at(k, &shift)) == C_NONE) continue;
         held[key] = 1;
         if (shift) held[C_SHIFT] = 1;
      }
      c_pad_keys(held, ca.pad[0]); c_pad_keys(held, ca.pad[1]);
   }
   rr_c64_joystick(session, swapped ? 1 : 2, stick1);
   rr_c64_joystick(session, swapped ? 2 : 1, stick2);
   rr_c64_keys(session, held);
}

static const char *c_port_value(void) { return sa.port1 ? "1" : "2"; }
static void c_port_load(void) {
   char path[PATH_CAP + 16];
   uint32_t size;
   uint8_t *data;
   snprintf(path, sizeof path, "%s/joystick-port.cfg", game_dir);
   if (!(data = read_file(path, &size))) return;
   sa.port1 = size >= 1 && data[0] == '1';
   free(data);
}
static void c_port_swap(void) {
   char path[PATH_CAP + 16], text[96];
   FILE *f;
   if (rrc_session()) { player_notice("Not during a multiplayer game"); return; }
   sa.port1 = !sa.port1;
   snprintf(path, sizeof path, "%s/joystick-port.cfg", game_dir);
   if ((f = open_utf8(path, L"wb"))) { fprintf(f, "%s\n", c_port_value()); fclose(f); }
   snprintf(text, sizeof text, rr_tr("Player 1's joystick: port %s"), c_port_value());
   rrhk_notice(text, 3000);
}
static const RrhkSwap c_swap = {"Swap ports", "Press: swap the joystick ports", c_port_swap};

/* The disks by Ctrl+Alt+Page Up/Down: the game's, then the blank save disk. */
static void c_disks(void) {
   unsigned count = rr_c64_disk_count(session), at;
   char text[96];
   if (rrhk_session_active()) { want_eject = want_swap = false; return; }      /* one seat's key: no change in a match */
   if (want_eject) { want_eject = false; player_notice("Eject is not available on the Commodore 64"); }
   if (!want_swap) return;
   want_swap = false;
   if (swap_drive) { player_notice("Drive 9 is not used"); return; }
   at = rr_c64_disk_index(session) == RR_C64_SAVE_DISK ? count : rr_c64_disk_index(session);
   at = (at + (swap_direction < 0 ? count : 1)) % (count + 1);
   if (rr_c64_insert_disk(session, at == count ? RR_C64_SAVE_DISK : at)) return;      /* a change is under way: the next press counts */
   if (at == count) snprintf(text, sizeof text, "%s", rr_tr("Save disk in the drive"));
   else snprintf(text, sizeof text, rr_tr("Disk %u of %u in the drive"), at + 1, count);
   if (ca.windowed) rrhk_notice(text, 3500);
}

/* ---- the machine table ---- */
/* Fast forward by itself until the first program runs, then while the game reads its disk behind a picture that stands still; never in a match. No input holds it off (loading_holdoff is the X68000's): a mouse that moves
 * over the window or a stick that is never at rest would keep the speed of a real drive for the whole load. */
static bool c_fast_forward(void) {
   return x_fast_forward() || (!rrc_session() && !player_blocked() && (rr_c64_starting(session) || rr_c64_loading(session)));
}
/* The button of player 1's pad that presses a key of the machine, named as the pages name it (the letter at its place, D73, a PlayStation pad's sign, « L2 »): the control
 * that holds `scan` (D48; 0: none is looked for), else `usual`, a control that presses the key while it holds none (-1: none does). NULL: no button does. */
static const char *c_pad_name(int scan, int usual) {
   const RrhkUi *ui = rrhk_ui();
   const char *name = NULL;
   int a;
   for (a = 0; scan && a < C_ACTIONS && !name; a++) if (rrhk_pad_key(0, a) == scan) name = rrhk_pad_binding_name((int)ui->buttons[0][a]);
   if (!name && usual >= 0 && !rrhk_pad_key(0, usual)) name = rrhk_pad_binding_name((int)ui->buttons[0][usual]);
   return name ? rr_tr(name) : NULL;
}
/* What the first page of many games waits for: « Esc / pad X  RUN/STOP | pad B  SPACE », with the buttons of the pad in hand. */
static void c_keys_hint(char *text, size_t size) {
   const char *stop = c_pad_name(SDL_SCANCODE_ESCAPE, -1), *space = c_pad_name(SDL_SCANCODE_SPACE, C_SECOND);
   size_t used;
   if (stop) snprintf(text, size, rr_tr("Esc / pad %s  RUN/STOP"), stop);
   else snprintf(text, size, "%s", rr_tr("Esc  RUN/STOP"));
   used = strlen(text);
   if (space && used + 3 < size) { strcpy(text + used, " | "); snprintf(text + used + 3, size - used - 3, rr_tr("pad %s  SPACE"), space); }
}
/* What the player reads meanwhile, with a moving sign; a notice of the kit's own stays up until its time is over. Once the game runs, its own loads are
 * at the drive's speed: the first time the drive turns for five seconds, the key that speeds them up is said, once. */
static void c_loading_notice(void) {
   static const char *const sign[4] = {"o...", ".o..", "..o.", "...o"};      /* as wide at every step */
   static char shown[sizeof rrhk_ui()->status];
   static unsigned turning;
   static bool told;
   const RrhkUi *ui = rrhk_ui();
   char text[sizeof shown];
   if (!ca.windowed) return;
   if (rrc_save_held_notice(writes_hold.refused, true) || writes_hold.aside) rrc_start_told = true;      /* worth more than the hint of the start (« set aside » is the kit's: c_save_notice) */
   if (!rr_c64_starting(session)) {
      /* What the first page of many games asks for. A swap is kept for the game's next starts, where nothing else would say why the fire is dead (Arthur on
       * Bombjack, 13 December 2026). */
      if (sa.port1) { char named[96]; rrc_start_hint(rrhk_swap_key_text(rr_tr("Ctrl+Alt+J  Player 1's joystick is in port 1"), named, sizeof named), false); }
      /* A game on several disks asks for the other one without saying which keys change it (Arthur on Turrican II, 16 December 2026). */
      else if (rr_c64_disk_count(session) > 1 && !rrc_session()) rrc_start_hint(rr_tr("Ctrl+Alt+Page Down  Next disk or side"), true);
      else { char keys_text[96]; c_keys_hint(keys_text, sizeof keys_text); rrc_start_hint(keys_text, true); }
      turning = rr_c64_drive_turning(session) ? turning + 1 : 0;
      if (told || turning < 250 || fast_forward || rrc_session()) return;
      told = true;
      snprintf(text, sizeof text, rr_tr("Disk loading: hold %sF5 to speed it up"),
               player_host_fkey(SDL_SCANCODE_F5, KMOD_NONE) ? "" : "Ctrl+");
      rrhk_notice(text, 5000);
      return;
   }
   if (ui->status[0] && SDL_GetTicks64() < ui->status_until && strcmp(ui->status, shown)) return;
   snprintf(shown, sizeof shown, "%s %s", fast_forward ? rr_tr("Loading the disk, sped up") :
                                                              rr_tr("Loading the disk at its real speed"),
            sign[SDL_GetTicks64() / 250 % 4]);
   rrhk_notice(shown, 500);
}
static const uint32_t *c_pixels(void) { return rr_c64_picture(session); }
static int c_width(void) { return RR_C64_PICTURE_WIDTH; }
static int c_height(void) { return rr_c64_picture_height(session); }

static bool c_run_frame(uint16_t p1, uint16_t p2) {
   rrc_pads(p1, p2);
   (void)loading_holdoff;
   fast_forward = c_fast_forward();
   c_loading_notice();
   c_inputs();
   c_disks();
   if (rr_c64_frame(session) != 0) { fail(rr_c64_error(session)); return false; }
   frame_number++;
   if (!sa.effects_off) writes_tick(false);
   return !quit_requested && (!frame_limit || frame_number < frame_limit);
}
static size_t c_audio(int16_t *pcm, size_t capacity) {
   int16_t lost[2 * 512];
   if (!rrhk_session_silent() && !fast_forward) return 2 * rr_c64_audio(session, pcm, capacity / 2);
   /* Frames run again after a load make no sound. Nor do sped-up ones: the kit waits until the sound it was given is played, so that their sound
    * would bring them back to the machine's own speed. */
   while (rr_c64_audio(session, lost, 512)) {}
   return 0;
}
static void c_pause(bool paused) { (void)paused; }
static int c_players(void) { return 2; }
static void c_reset(void) { if (!machine_restart()) player_notice("The game could not restart"); }
static uint64_t c_zero(void) { return 0; }
static uint64_t c_interpreted(void) { return rr_c64_interpreted(session); }
static uint64_t c_input_frame(void) { return frame_number; }
static bool c_state_ready(void) { return true; }
static bool c_unattended(void) { return frame_limit != 0; }
static bool c_state_path(wchar_t *path, size_t capacity) { return rr_from_utf8(state_slot, path, capacity) != 0; }
static bool c_state_file(const wchar_t *path, bool load) {
   char utf8[PATH_CAP];
   return rr_to_utf8(path, utf8, sizeof utf8) && (load ? state_load(utf8) : state_save(utf8)) == 0;
}

/* The set's disks on the kit's menu row, the save disk last. */
static int c_media_count(void) { return (int)rr_c64_disk_count(session) + 1; }
static int c_media_current(void) { unsigned at = rr_c64_disk_index(session); return (int)(at == RR_C64_SAVE_DISK ? rr_c64_disk_count(session) : at); }
static bool c_media_select(int index) {
   return !rrc_session() && rr_c64_insert_disk(session, index == (int)rr_c64_disk_count(session) ? RR_C64_SAVE_DISK : (unsigned)index) == 0;
}

static void c_option_rows(int slot, RrhkOptionRows *rows) {
   x_option_rows(slot, rows);
   if (slot == 1 && !rrc_session()) {
      char text[80], named[80];
      snprintf(text, sizeof text, rr_tr("Player 1's port (Ctrl+Alt+J): %s"), c_port_value());
      rrhk_option_row_icon(rows, C_ROW_PORT, RR_ICON_ROW_PORT_JOYSTICK, "%s", rrhk_swap_key_text(text, named, sizeof named));
   }
}
static bool c_key_event(RrhkUi *ui, SDL_Scancode key, bool *running) {
   if ((int)key != C_ROW_PORT) return x_key_event(ui, key, running);
   c_port_swap();
   return true;
}
/* A row of that page for a key that the PC and the pad both press: « Esc, pad X ». */
static void c_help_both(RrhkHelp *help, const char *text, const char *both, int key, const char *button) {
   char cap[80];
   if (!button) { rrhk_help_key(help, RRHK_HELP_MACHINE, key, 0, text); return; }      /* no button of the pad presses it: the PC's key alone */
   snprintf(cap, sizeof cap, rr_tr(both), button);
   rrhk_help_input(help, RRHK_HELP_MACHINE, text, cap);
}
/* The C64's part of the F1 page (D66): first the keys a PC does not have, each with the PC key or the pad button that presses it, then the
 * computers' own rows. The words are the group runtime:c64 (words/c64.inc). */
static void c_help_rows(RrhkHelp *help) {
   static const char *const keys[][2] = {
      {"RESTORE", "Page Up"}, {"C= (Commodore)", "Ctrl or Alt"}, {"CTRL", "Tab"}, {"CLR/HOME", "Home"}, {"INST/DEL", "Backspace"},
      {"Left arrow", "Key above Tab"}, {"Up arrow", "Delete"}};
   unsigned n;
   /* The disks first: a game that asks to turn its disk over says nothing of the keys. The same ones reach the blank save disk. */
   if (!rrc_session()) {
      rrhk_help_key(help, RRHK_HELP_MACHINE, SDL_SCANCODE_PAGEDOWN, RRHK_HELP_CTRL | RRHK_HELP_ALT, "Next disk or side");
      rrhk_help_key(help, RRHK_HELP_MACHINE, SDL_SCANCODE_PAGEUP, RRHK_HELP_CTRL | RRHK_HELP_ALT, "Previous disk");
   }
   c_help_both(help, "RUN/STOP", "Esc, pad %s", SDL_SCANCODE_ESCAPE, c_pad_name(SDL_SCANCODE_ESCAPE, -1));
   c_help_both(help, "SPACE", "D, pad %s", SDL_SCANCODE_D, c_pad_name(SDL_SCANCODE_SPACE, C_SECOND));
   c_help_both(help, "RETURN", "Enter, pad %s", SDL_SCANCODE_RETURN, c_pad_name(SDL_SCANCODE_RETURN, C_START));
   for (n = 0; n < sizeof keys / sizeof keys[0]; n++) rrhk_help_input(help, RRHK_HELP_MACHINE, keys[n][0], keys[n][1]);
   c_help_both(help, "Fire", "S, pad %s", SDL_SCANCODE_S, c_pad_name(0, C_FIRE));
   x_help_rows(help);
}

/* The C64's keys for the keys of the pad (docs/HOST_KIT.md D48): first those a PC does not have, with the PC key that presses them, then f1 to f8 and
 * the cursor, then the rest as its keyboard is drawn. */
#define C_KEY_COLUMNS 13
static const RrhkGuestKey c_guest_keys[] = {
   {"STP", "RUN/STOP (Esc)", SDL_SCANCODE_ESCAPE}, {"SPC", "SPACE", SDL_SCANCODE_SPACE}, {"RET", "RETURN (Enter)", SDL_SCANCODE_RETURN},
   {"RST", "RESTORE (Page Up)", SDL_SCANCODE_PAGEUP}, {"C=", "COMMODORE (Ctrl)", SDL_SCANCODE_LCTRL}, {"CTL", "CTRL (Tab)", SDL_SCANCODE_TAB},
   {"HOM", "CLR HOME (Home)", SDL_SCANCODE_HOME}, {"DEL", "INST DEL (Backspace)", SDL_SCANCODE_BACKSPACE},
   {"<-", "LEFT ARROW (above Tab)", SDL_SCANCODE_GRAVE}, {"^|", "UP ARROW (Delete)", SDL_SCANCODE_DELETE},
   {"#", "POUND (Insert)", SDL_SCANCODE_INSERT}, {0}, {0},
   {"f1", NULL, SDL_SCANCODE_F1}, {"f2", NULL, SDL_SCANCODE_F2}, {"f3", NULL, SDL_SCANCODE_F3}, {"f4", NULL, SDL_SCANCODE_F4},
   {"f5", NULL, SDL_SCANCODE_F5}, {"f6", NULL, SDL_SCANCODE_F6}, {"f7", NULL, SDL_SCANCODE_F7}, {"f8", NULL, SDL_SCANCODE_F8},
   {"^", "CURSOR UP", SDL_SCANCODE_UP}, {"v", "CURSOR DOWN", SDL_SCANCODE_DOWN}, {"<", "CURSOR LEFT", SDL_SCANCODE_LEFT},
   {">", "CURSOR RIGHT", SDL_SCANCODE_RIGHT}, {0},
   {"1", NULL, SDL_SCANCODE_1}, {"2", NULL, SDL_SCANCODE_2}, {"3", NULL, SDL_SCANCODE_3}, {"4", NULL, SDL_SCANCODE_4}, {"5", NULL, SDL_SCANCODE_5},
   {"6", NULL, SDL_SCANCODE_6}, {"7", NULL, SDL_SCANCODE_7}, {"8", NULL, SDL_SCANCODE_8}, {"9", NULL, SDL_SCANCODE_9}, {"0", NULL, SDL_SCANCODE_0},
   {"+", NULL, SDL_SCANCODE_MINUS}, {"-", NULL, SDL_SCANCODE_EQUALS}, {0},
   {"Q", NULL, SDL_SCANCODE_Q}, {"W", NULL, SDL_SCANCODE_W}, {"E", NULL, SDL_SCANCODE_E}, {"R", NULL, SDL_SCANCODE_R}, {"T", NULL, SDL_SCANCODE_T},
   {"Y", NULL, SDL_SCANCODE_Y}, {"U", NULL, SDL_SCANCODE_U}, {"I", NULL, SDL_SCANCODE_I}, {"O", NULL, SDL_SCANCODE_O}, {"P", NULL, SDL_SCANCODE_P},
   {"@", NULL, SDL_SCANCODE_LEFTBRACKET}, {"*", NULL, SDL_SCANCODE_RIGHTBRACKET}, {0},
   {"A", NULL, SDL_SCANCODE_A}, {"S", NULL, SDL_SCANCODE_S}, {"D", NULL, SDL_SCANCODE_D}, {"F", NULL, SDL_SCANCODE_F}, {"G", NULL, SDL_SCANCODE_G},
   {"H", NULL, SDL_SCANCODE_H}, {"J", NULL, SDL_SCANCODE_J}, {"K", NULL, SDL_SCANCODE_K}, {"L", NULL, SDL_SCANCODE_L},
   {":", NULL, SDL_SCANCODE_SEMICOLON}, {";", NULL, SDL_SCANCODE_APOSTROPHE}, {"=", NULL, SDL_SCANCODE_BACKSLASH}, {0},
   {"SH", "LEFT SHIFT", SDL_SCANCODE_LSHIFT}, {"Z", NULL, SDL_SCANCODE_Z}, {"X", NULL, SDL_SCANCODE_X}, {"C", NULL, SDL_SCANCODE_C},
   {"V", NULL, SDL_SCANCODE_V}, {"B", NULL, SDL_SCANCODE_B}, {"N", NULL, SDL_SCANCODE_N}, {"M", NULL, SDL_SCANCODE_M},
   {",", NULL, SDL_SCANCODE_COMMA}, {".", NULL, SDL_SCANCODE_PERIOD}, {"/", NULL, SDL_SCANCODE_SLASH}, {"SHR", "RIGHT SHIFT", SDL_SCANCODE_RSHIFT},
   {0}};
/* The keys the pad's other buttons hold until the player chooses: X is RUN/STOP, which the docs pages and the trainers of many disks ask for. */
static uint8_t c_usual_keys[2][C_ACTIONS];
static const char *c_pad_default(int player, int action) {
   (void)player;
   return action == C_SECOND ? "SPACE" : action == C_START ? "RETURN" : action == C_SELECT ? "f1" : NULL;
}

/* Multiplayer and rewind: the session's own state is the snapshot (memory only, no pointer, refused before anything changes). */
static size_t c_snap_bound(void) { return rr_c64_state_bound(session); }
static size_t c_snap_save(void *buffer, size_t capacity) { return rr_c64_state_save(session, buffer, capacity); }
static bool c_snap_load(const void *buffer, size_t size) { return rr_c64_state_load(session, buffer, size) != 0; }
static uint64_t c_digest(void) {
   RrC64FrameInfo i;
   uint64_t h;
   rr_c64_frame_info(session, &i);
   h = i.ram ^ (i.drive << 1 | i.drive >> 63);
   return h ^ ((uint64_t)i.pc << 48 | (uint64_t)i.a << 40 | (uint64_t)i.x << 32 | (uint64_t)i.y << 24 | (uint64_t)i.sp << 16 | (uint64_t)i.p << 8) ^ i.frame;
}
static void c_side_effects(bool allowed) { sa.effects_off = !allowed; }

/* The disks the host's game wrote (session ABI 8): the table of half-tracks that differ from the export's own disks, the same bytes as its disk-writes file. A guest
 * plays on them in memory, and nobody writes the file during the match. 0: none, or more than a match can carry. */
#define C_MAX_SAVE (2u * 1024u * 1024u)      /* RRHK_SESSION_MAX_SAVE of hostkit_session.h: the largest save image a match carries */
static size_t c_session_save(void *out, size_t capacity) {
   uint8_t *data = NULL;
   size_t size = rr_c64_writes_serialize(session, &data);
   if (!size || !data || size > C_MAX_SAVE || (out && size > capacity)) { free(data); return 0; }
   if (out) memcpy(out, data, size);
   free(data);
   return size;
}
static bool c_session_save_put(const void *in, size_t size) {
   if (!size || !machine_forget_writes() || rr_c64_writes_restore(session, (const uint8_t *)in, size)) return false;
   sa.save_put = true;
   return true;
}
/* A match ended cleanly: the host writes its file back, the disks as they are in memory now (a temporary file, then a rename; the file it replaces is then kept as `.bak`: save_read.h).
 * Nothing is written when the match played on the untouched disks because the saved ones were too big, or when nothing was written. */
static int c_writes_refused(const uint8_t *data, size_t size) { return rr_c64_writes_refused(session, data, size); }
static bool c_session_save_commit(void) {
   uint8_t *data = NULL;
   size_t size;
   wchar_t path[PATH_CAP];
   unsigned tries = RR_SAVE_TRIES;
   bool ok;
   if (!sa.commit_path[0] || sa.save_kept) return false;
   if (!rr_c64_writes_count(session)) return true;
   if (!(size = rr_c64_writes_serialize(session, &data)) || !data) return false;
   ok = rr_from_utf8(sa.commit_path, path, PATH_CAP) && rr_save_replaceable(path, 64u << 20, &tries, c_writes_refused) && rr_save_write_kept(path, data, size, &tries);
   free(data);
   return ok;
}
static unsigned c_save_notice(void) { return rrc_save_state_notice(writes_hold.failed, writes_hold.aside); }
/* The match's disks are the host's: a guest without the host's writes starts from the export's own disks (what it wrote before is not read), and so does the host when its
 * writes are more than a match can carry. Neither writes its file during the match. */
extern bool rrhk_session_guest(void);       /* the kit's: this seat is a guest in the match */
static void c_session_begin(uint64_t clock) {
   (void)clock;                              /* the machine has no clock of this PC's: its time-of-day clocks count the machine's own cycles */
   if (writes_path[0] && !writes_hold.held) snprintf(sa.commit_path, sizeof sa.commit_path, "%s", writes_path);
   writes_path[0] = 0;
   sa.save_kept = false;
   if (rrhk_session_guest()) {
      if (!sa.save_put) machine_forget_writes();                 /* a guest: the host had none */
   } else if (rr_c64_writes_count(session) && !c_session_save(NULL, 0)) {
      machine_forget_writes();
      sa.save_kept = true;                                      /* its file is left as it is: the match played on the untouched disks */
      player_notice("The saved disks are too big for a match: the game starts from its own disks");
   }
   sa.save_put = false;
}

const RrhkMachine *rrhk_adapter(void) {
   static RrhkMachine machine;
   if (!machine.actions) {
      RrhkMachine *t = &machine;
      memset(t, 0, sizeof *t);
      t->ini_section = L"C64"; t->console_name = "Commodore 64";
      t->table_players = 2; t->players = c_players;
      t->actions = c_actions; t->action_count = C_ACTIONS;
      t->up = C_UP; t->down = C_DOWN; t->left = C_LEFT; t->right = C_RIGHT; t->start = C_START;
      t->max_width = RR_C64_PICTURE_WIDTH; t->max_height = RR_C64_PICTURE_MAX_HEIGHT;
      t->frame_seconds = 1.0 / 50.125;
      t->audio_model = RRHK_AUDIO_QUEUE; t->audio_rate = RR_C64_AUDIO_RATE; t->audio_chunked = true;
      t->video_section = L"C64"; t->autofire_section = L"C64"; t->indexed_bindings = true;
      t->machine_fkeys = 8;
      t->save_failed_en = "Cannot save game state"; t->save_failed_fr = "Impossible de sauvegarder";
      t->reset = c_reset; t->run_frame = c_run_frame; t->pause = c_pause;
      t->pixels = c_pixels; t->visible_width = c_width; t->visible_height = c_height; t->raster_height = c_height; t->display_width = c_width;
      t->audio = c_audio; t->interpreted = c_interpreted; t->audio_interpreted = c_zero;
      t->native_caption = RRHK_CORE_CAPTION;
      t->state_path = c_state_path; t->state_ready = c_state_ready; t->state_file = c_state_file; t->resume = true; t->unattended = c_unattended; t->input_frame = c_input_frame;
      t->settings_loaded = x_settings_loaded; t->help_rows = c_help_rows; t->words = RR_WORDS_C64_ROWS; t->word_count = RR_WORDS_C64_COUNT;
      t->option_rows = c_option_rows; t->key_event = c_key_event;
      t->frame_start = x_frame_start; t->finished = x_finished;
      t->event = x_event; t->swap = &c_swap; t->keyboard_pad = x_keyboard_pad; t->fast_forward = c_fast_forward; t->game_rect = x_game_rect;
      t->action_held = x_action_held; t->combo_actions = 1u << RRC_PAUSE;
      t->media_count = c_media_count; t->media_current = c_media_current; t->media_select = c_media_select;
      t->snap_bound = c_snap_bound; t->snap_save = c_snap_save; t->snap_load = c_snap_load; t->digest = c_digest; t->side_effects = c_side_effects;
      t->session_save = c_session_save; t->session_save_put = c_session_save_put; t->session_save_commit = c_session_save_commit; t->save_notice = c_save_notice; t->session_begin = c_session_begin;
      t->session_keys = x_session_keys;
      c_usual_keys[0][C_KEY1] = c_usual_keys[1][C_KEY1] = SDL_SCANCODE_ESCAPE;      /* RUN/STOP */
      t->pad_key_defaults = &c_usual_keys[0][0];
      rrc_pad_key_table(t, c_guest_keys, sizeof c_guest_keys / sizeof c_guest_keys[0], C_KEY_COLUMNS, C_KEY1, c_pad_default);
   }
   return &machine;
}

/* The windowed game: the kit runs the loop and calls c_run_frame for each frame. */
static int player_run_windowed(const char *title) {
   RrhkMachine *machine = (RrhkMachine *)rrhk_adapter();
   machine->frame_seconds = 1.0 / rr_c64_refresh_rate(session);
   height = (unsigned)rr_c64_picture_height(session);
   aspect_ratio = rr_c64_aspect(session);
   ca.windowed = true;
   c_port_load();
   return rrhk_main(machine, title, 2);
}
