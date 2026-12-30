/* Commodore Amiga adapter for the host kit (docs/HOST_KIT.md, a computer like the X68000). Original Retro-Recomp code, MIT.
 *
 * Included by native/amiga_machine/amiga_player.c, which owns the Amiga session (amiga_session.h) and defines the frontend
 * variables that rrhk_computer.inc reads. What the computers share (the guest keyboard and its Ctrl+Alt chords, the captured
 * mouse, the mouse-game profile, the function keys, the rows of the F1 page, the window preferences) comes from
 * rrhk_computer.inc, unchanged; what is the Amiga's stays here: the joystick of port 2, port 1 (the mouse, or the second player's
 * joystick: a_port1_*), which device player 1's pad is (rrhk_pad_mouse.inc), the raw key codes, the picture and the sound of the session. Guest state is never filtered. */
#include "hostkit/hostkit.h"
#include "hostkit/hostkit_session.h"
#include "retro_menu.h"
#include "runtime_i18n.h"
#include "hostkit/words/amiga.inc"   /* its own game-menu words (rr_words_add) */
#include "display_settings.h"
#include <math.h>

/* The libretro numbers rrhk_computer.inc names the mouse inputs with (the Amiga has no libretro core: these are only ids). */
#define RETRO_DEVICE_ID_MOUSE_X 0
#define RETRO_DEVICE_ID_MOUSE_Y 1
#define RETRO_DEVICE_ID_MOUSE_LEFT 2
#define RETRO_DEVICE_ID_MOUSE_RIGHT 3

/* The actions, in menu order; the bit of an action is 1 << its index. Fire is the joystick's button (and the mouse's left
 * button in a mouse game), Button B its second button (the right one). */
enum { A_UP, A_DOWN, A_LEFT, A_RIGHT, A_FIRE, A_FIRE2, A_START, A_PAUSE, A_KEY1, A_ACTIONS = A_KEY1 + RRHK_KEY_ROWS };
#define A_NO_PAD ((SDL_GameControllerButton)SDL_CONTROLLER_BUTTON_INVALID)
static const RrhkAction a_actions[A_ACTIONS] = {
   {"Up", L"Up", 1u << A_UP, RRHK_DIR, 0, {SDL_SCANCODE_UP, SDL_SCANCODE_UNKNOWN}, {SDL_CONTROLLER_BUTTON_DPAD_UP, SDL_CONTROLLER_BUTTON_DPAD_UP}},
   {"Down", L"Down", 1u << A_DOWN, RRHK_DIR, 0, {SDL_SCANCODE_DOWN, SDL_SCANCODE_UNKNOWN}, {SDL_CONTROLLER_BUTTON_DPAD_DOWN, SDL_CONTROLLER_BUTTON_DPAD_DOWN}},
   {"Left", L"Left", 1u << A_LEFT, RRHK_DIR, 0, {SDL_SCANCODE_LEFT, SDL_SCANCODE_UNKNOWN}, {SDL_CONTROLLER_BUTTON_DPAD_LEFT, SDL_CONTROLLER_BUTTON_DPAD_LEFT}},
   {"Right", L"Right", 1u << A_RIGHT, RRHK_DIR, 0, {SDL_SCANCODE_RIGHT, SDL_SCANCODE_UNKNOWN}, {SDL_CONTROLLER_BUTTON_DPAD_RIGHT, SDL_CONTROLLER_BUTTON_DPAD_RIGHT}},
   {"Button A", L"Button A", 1u << A_FIRE, RRHK_FACE, 0, {SDL_SCANCODE_S, SDL_SCANCODE_UNKNOWN}, {SDL_CONTROLLER_BUTTON_A, SDL_CONTROLLER_BUTTON_A}, NULL, SDLK_w},
   {"Button B", L"Button B", 1u << A_FIRE2, RRHK_FACE, 0, {SDL_SCANCODE_D, SDL_SCANCODE_UNKNOWN}, {SDL_CONTROLLER_BUTTON_B, SDL_CONTROLLER_BUTTON_B}, NULL, SDLK_x},
   {"Start", L"Start", 1u << A_START, RRHK_SYSTEM, 0, {SDL_SCANCODE_RETURN, SDL_SCANCODE_UNKNOWN}, {SDL_CONTROLLER_BUTTON_START, SDL_CONTROLLER_BUTTON_START}},
   {"Pause", L"Pause", 1u << A_PAUSE, RRHK_SYSTEM, 0, {SDL_SCANCODE_UNKNOWN, SDL_SCANCODE_UNKNOWN}, {A_NO_PAD, A_NO_PAD}},
   RRHK_KEY_ACTIONS(A_KEY1)};
#define A_BIT(action) (1u << (action))

/* A CD32 install (RR_AMIGA_CD32_PAD, or --cd32-pad): the CD32 pad's seven buttons. Red is Button A, blue Button B, play is Start
 * (it holds no Return then); yellow, green, forward and reverse take four new rows, laid out as on the pad (yellow left, green top,
 * forward right shoulder, reverse left shoulder), and the keyboard keeps four key rows instead of six (Key 1 to 4: the same names
 * and saved keys as the other table; no pad default, the pad's buttons are the CD32's). Every page, the help, the pad words and the
 * saved controls read the table the machine gives (the interface specialist's choice of 6 December 2026: no shared change). */
enum { A_YELLOW = A_KEY1, A_GREEN, A_FORWARD, A_REVERSE, A_CD32_KEY1, A_CD32_ACTIONS = A_CD32_KEY1 + 4 };
_Static_assert(A_CD32_ACTIONS <= 16, "the CD32 table must fit the kit's 16-bit pad word");
static const RrhkAction a_cd32_actions[A_CD32_ACTIONS] = {
   {"Up", L"Up", 1u << A_UP, RRHK_DIR, 0, {SDL_SCANCODE_UP, SDL_SCANCODE_UNKNOWN}, {SDL_CONTROLLER_BUTTON_DPAD_UP, SDL_CONTROLLER_BUTTON_DPAD_UP}},
   {"Down", L"Down", 1u << A_DOWN, RRHK_DIR, 0, {SDL_SCANCODE_DOWN, SDL_SCANCODE_UNKNOWN}, {SDL_CONTROLLER_BUTTON_DPAD_DOWN, SDL_CONTROLLER_BUTTON_DPAD_DOWN}},
   {"Left", L"Left", 1u << A_LEFT, RRHK_DIR, 0, {SDL_SCANCODE_LEFT, SDL_SCANCODE_UNKNOWN}, {SDL_CONTROLLER_BUTTON_DPAD_LEFT, SDL_CONTROLLER_BUTTON_DPAD_LEFT}},
   {"Right", L"Right", 1u << A_RIGHT, RRHK_DIR, 0, {SDL_SCANCODE_RIGHT, SDL_SCANCODE_UNKNOWN}, {SDL_CONTROLLER_BUTTON_DPAD_RIGHT, SDL_CONTROLLER_BUTTON_DPAD_RIGHT}},
   {"Red", L"Button A", 1u << A_FIRE, RRHK_FACE, 0, {SDL_SCANCODE_S, SDL_SCANCODE_UNKNOWN}, {SDL_CONTROLLER_BUTTON_A, SDL_CONTROLLER_BUTTON_A}, NULL, SDLK_w},
   {"Blue", L"Button B", 1u << A_FIRE2, RRHK_FACE, 0, {SDL_SCANCODE_D, SDL_SCANCODE_UNKNOWN}, {SDL_CONTROLLER_BUTTON_B, SDL_CONTROLLER_BUTTON_B}, NULL, SDLK_x},
   {"Play", L"Start", 1u << A_START, RRHK_SYSTEM, 0, {SDL_SCANCODE_RETURN, SDL_SCANCODE_UNKNOWN}, {SDL_CONTROLLER_BUTTON_START, SDL_CONTROLLER_BUTTON_START}},
   {"Pause", L"Pause", 1u << A_PAUSE, RRHK_SYSTEM, 0, {SDL_SCANCODE_UNKNOWN, SDL_SCANCODE_UNKNOWN}, {A_NO_PAD, A_NO_PAD}},
   {"Yellow", L"Yellow", 1u << A_YELLOW, RRHK_FACE, 0, {SDL_SCANCODE_A, SDL_SCANCODE_UNKNOWN}, {SDL_CONTROLLER_BUTTON_Y, SDL_CONTROLLER_BUTTON_Y}, NULL, 0, RRHK_FORMER_PAD(SDL_CONTROLLER_BUTTON_X)},
   {"Green", L"Green", 1u << A_GREEN, RRHK_FACE, 0, {SDL_SCANCODE_W, SDL_SCANCODE_UNKNOWN}, {SDL_CONTROLLER_BUTTON_X, SDL_CONTROLLER_BUTTON_X}, NULL, 0, RRHK_FORMER_PAD(SDL_CONTROLLER_BUTTON_Y)},
   {"Forward", L"Forward", 1u << A_FORWARD, RRHK_FACE, 0, {SDL_SCANCODE_E, SDL_SCANCODE_UNKNOWN},
    {SDL_CONTROLLER_BUTTON_RIGHTSHOULDER, SDL_CONTROLLER_BUTTON_RIGHTSHOULDER}},
   {"Reverse", L"Reverse", 1u << A_REVERSE, RRHK_FACE, 0, {SDL_SCANCODE_Q, SDL_SCANCODE_UNKNOWN},
    {SDL_CONTROLLER_BUTTON_LEFTSHOULDER, SDL_CONTROLLER_BUTTON_LEFTSHOULDER}},
   RRHK_KEY_ROW_(1, A_CD32_KEY1, SDL_CONTROLLER_BUTTON_INVALID), RRHK_KEY_ROW_(2, A_CD32_KEY1, SDL_CONTROLLER_BUTTON_INVALID),
   RRHK_KEY_ROW_(3, A_CD32_KEY1, SDL_CONTROLLER_BUTTON_INVALID), RRHK_KEY_ROW_(4, A_CD32_KEY1, SDL_CONTROLLER_BUTTON_INVALID)};

#define RRC_UP A_UP
#define RRC_DOWN A_DOWN
#define RRC_LEFT A_LEFT
#define RRC_RIGHT A_RIGHT
#define RRC_BUTTON_A A_FIRE
#define RRC_BUTTON_B A_FIRE2
#define RRC_START A_START
#define RRC_PAUSE A_PAUSE
#define RRC_BIT(action) A_BIT(action)
#define RRC_INI_SECTION L"Amiga"
#define RRC_KEYBOARD_ON "Full guest keyboard: ON (every key sent to the Amiga)"
#define RRC_HELP_FKEYS "F1 to F10 alone: the computer's"
#define RRC_HELP_MOUSE 1
#if defined(RR_AMIGA_DISK_COUNT) && RR_AMIGA_DISK_COUNT > 1
#define RRC_HELP_DISKS 1   /* a floppy game of several disks: the disk in df0 (a_disks) */
#else
#define RRC_HELP_DISKS 0   /* a WHDLoad install, or a game of one disk, has none to change: the keys do nothing here, the help lists none */
#endif
#include "hostkit/adapters/rrhk_computer.inc"
#include "hostkit/adapters/rrhk_save_held.inc"
static int a_port1_device(void);
#define X_PAD_PORT_TAKEN() (a_port1_device() != 0)
#include "hostkit/adapters/rrhk_pad_mouse.inc"   /* player 1's pad as the mouse */
#include "hostkit/adapters/rrhk_start_hint.inc"

/* The Amiga raw key code of an SDL scancode (US layout positions), 0xFF: none. */
static uint8_t a_raw_key(SDL_Scancode k) {
   static const struct { SDL_Scancode scan; uint8_t raw; } map[] = {
      {SDL_SCANCODE_GRAVE, 0x00}, {SDL_SCANCODE_1, 0x01}, {SDL_SCANCODE_2, 0x02}, {SDL_SCANCODE_3, 0x03}, {SDL_SCANCODE_4, 0x04},
      {SDL_SCANCODE_5, 0x05}, {SDL_SCANCODE_6, 0x06}, {SDL_SCANCODE_7, 0x07}, {SDL_SCANCODE_8, 0x08}, {SDL_SCANCODE_9, 0x09},
      {SDL_SCANCODE_0, 0x0A}, {SDL_SCANCODE_MINUS, 0x0B}, {SDL_SCANCODE_EQUALS, 0x0C}, {SDL_SCANCODE_BACKSLASH, 0x0D},
      {SDL_SCANCODE_KP_0, 0x0F}, {SDL_SCANCODE_Q, 0x10}, {SDL_SCANCODE_W, 0x11}, {SDL_SCANCODE_E, 0x12}, {SDL_SCANCODE_R, 0x13},
      {SDL_SCANCODE_T, 0x14}, {SDL_SCANCODE_Y, 0x15}, {SDL_SCANCODE_U, 0x16}, {SDL_SCANCODE_I, 0x17}, {SDL_SCANCODE_O, 0x18},
      {SDL_SCANCODE_P, 0x19}, {SDL_SCANCODE_LEFTBRACKET, 0x1A}, {SDL_SCANCODE_RIGHTBRACKET, 0x1B}, {SDL_SCANCODE_KP_1, 0x1D},
      {SDL_SCANCODE_KP_2, 0x1E}, {SDL_SCANCODE_KP_3, 0x1F}, {SDL_SCANCODE_A, 0x20}, {SDL_SCANCODE_S, 0x21}, {SDL_SCANCODE_D, 0x22},
      {SDL_SCANCODE_F, 0x23}, {SDL_SCANCODE_G, 0x24}, {SDL_SCANCODE_H, 0x25}, {SDL_SCANCODE_J, 0x26}, {SDL_SCANCODE_K, 0x27},
      {SDL_SCANCODE_L, 0x28}, {SDL_SCANCODE_SEMICOLON, 0x29}, {SDL_SCANCODE_APOSTROPHE, 0x2A}, {SDL_SCANCODE_NONUSHASH, 0x2B},
      {SDL_SCANCODE_KP_4, 0x2D}, {SDL_SCANCODE_KP_5, 0x2E}, {SDL_SCANCODE_KP_6, 0x2F}, {SDL_SCANCODE_NONUSBACKSLASH, 0x30},
      {SDL_SCANCODE_Z, 0x31}, {SDL_SCANCODE_X, 0x32}, {SDL_SCANCODE_C, 0x33}, {SDL_SCANCODE_V, 0x34}, {SDL_SCANCODE_B, 0x35},
      {SDL_SCANCODE_N, 0x36}, {SDL_SCANCODE_M, 0x37}, {SDL_SCANCODE_COMMA, 0x38}, {SDL_SCANCODE_PERIOD, 0x39}, {SDL_SCANCODE_SLASH, 0x3A},
      {SDL_SCANCODE_KP_PERIOD, 0x3C}, {SDL_SCANCODE_KP_7, 0x3D}, {SDL_SCANCODE_KP_8, 0x3E}, {SDL_SCANCODE_KP_9, 0x3F},
      {SDL_SCANCODE_SPACE, 0x40}, {SDL_SCANCODE_BACKSPACE, 0x41}, {SDL_SCANCODE_TAB, 0x42}, {SDL_SCANCODE_KP_ENTER, 0x43},
      {SDL_SCANCODE_RETURN, 0x44}, {SDL_SCANCODE_ESCAPE, 0x45}, {SDL_SCANCODE_DELETE, 0x46}, {SDL_SCANCODE_KP_MINUS, 0x4A},
      {SDL_SCANCODE_UP, 0x4C}, {SDL_SCANCODE_DOWN, 0x4D}, {SDL_SCANCODE_RIGHT, 0x4E}, {SDL_SCANCODE_LEFT, 0x4F},
      {SDL_SCANCODE_F1, 0x50}, {SDL_SCANCODE_F2, 0x51}, {SDL_SCANCODE_F3, 0x52}, {SDL_SCANCODE_F4, 0x53}, {SDL_SCANCODE_F5, 0x54},
      {SDL_SCANCODE_F6, 0x55}, {SDL_SCANCODE_F7, 0x56}, {SDL_SCANCODE_F8, 0x57}, {SDL_SCANCODE_F9, 0x58}, {SDL_SCANCODE_F10, 0x59},
      {SDL_SCANCODE_KP_LEFTPAREN, 0x5A}, {SDL_SCANCODE_KP_RIGHTPAREN, 0x5B}, {SDL_SCANCODE_KP_DIVIDE, 0x5C}, {SDL_SCANCODE_KP_MULTIPLY, 0x5D}, {SDL_SCANCODE_KP_PLUS, 0x5E}, {SDL_SCANCODE_INSERT, 0x5F},
      {SDL_SCANCODE_LSHIFT, 0x60}, {SDL_SCANCODE_RSHIFT, 0x61}, {SDL_SCANCODE_CAPSLOCK, 0x62}, {SDL_SCANCODE_LCTRL, 0x63},
      {SDL_SCANCODE_RCTRL, 0x63}, {SDL_SCANCODE_LALT, 0x64}, {SDL_SCANCODE_RALT, 0x65}, {SDL_SCANCODE_LGUI, 0x66},
      {SDL_SCANCODE_RGUI, 0x67}};
   unsigned n;
   for (n = 0; n < sizeof map / sizeof map[0]; n++) if (map[n].scan == k) return map[n].raw;
   return 0xFF;
}

static struct {
   int16_t audio[2 * 4096];
   size_t audio_count, audio_taken;
} aa;

/* ---- port 1: the mouse, or the second player's joystick ------------------------------------------------------------------
 * As on a real Amiga, where the mouse is unplugged from port 1 for a two-player game. By default the port follows the device used
 * last (the session's RR_AMIGA_PORT1_FOLLOW: player 2's pad plugs the joystick, a mouse motion or click plugs the mouse back); the
 * player may keep it on one device. The choice is kept per game in port1.cfg ("port1=N"); a plate says when the device changes.
 * a_port1_mode / a_set_port1_mode / a_port1_device are what the shell's row "Mouse port" on player 2's pad page reads and sets. */
static int a_port1_choice = RR_AMIGA_PORT1_FOLLOW, a_port1_shown;

static int a_port1_mode(void) { return a_port1_choice; }

/* `save`: kept for the next start (a choice made in the window), or this run only (--port1). */
static void a_set_port1_mode(int mode, bool save) {
   FILE *f;
   wchar_t wide[PATH_CAP];
   if (mode < RR_AMIGA_PORT1_FOLLOW || mode > RR_AMIGA_PORT1_JOYSTICK) mode = RR_AMIGA_PORT1_FOLLOW;
   a_port1_choice = mode;
   if (!rrhk_session_active()) rr_amiga_port1_mode(session, mode);    /* a match has its own rule (a_session_port1) */
   if (!save || !port1_config[0] || !rr_from_utf8(port1_config, wide, PATH_CAP) || !(f = rr_fopen(wide, L"wb"))) return;
   fprintf(f, "port1=%d\n", mode);
   fclose(f);
}

/* The device port 1 holds now: 0 the mouse, 1 the joystick (the row's icon). */
static int a_port1_device(void) { return rr_amiga_port1_device(session); }

static void a_port1_load(void) {
   FILE *f;
   wchar_t wide[PATH_CAP];
   int mode = RR_AMIGA_PORT1_FOLLOW;
   char extra;
   if (port1_option >= 0) { a_set_port1_mode(port1_option, false); return; }
   if (port1_config[0] && rr_from_utf8(port1_config, wide, PATH_CAP) && (f = rr_fopen(wide, L"rb"))) {
      if (fscanf(f, "port1=%d %c", &mode, &extra) != 1) mode = RR_AMIGA_PORT1_FOLLOW;     /* anything else: the default */
      fclose(f);
   }
   a_set_port1_mode(mode, false);
}

/* The plate when port 1 changes device. */
static void a_port1_notice(void) {
   int device = a_port1_device();
   if (device == a_port1_shown) return;
   a_port1_shown = device;
   if (ca.windowed) rrhk_notice(rr_tr(device ? "Mouse port: pad 2" : "Mouse port: mouse"), 3500);
}

/* The F1 page: the computers' rows, then how two players play. An Amiga game chooses one or two players in its own menu, and its player 2 holds the
 * joystick of port 1, where the mouse usually is: player 2's pad plays there (a_port1_*; in a match,
 * a_session_port1). Arthur did not find Alien Breed 2's two-player mode (19 Nov 2026): it is its title screen's "Number Of Players", 1 by default. */
static void a_help_rows(RrhkHelp *help) { x_help_rows(help); rrhk_help_note(help, RRHK_HELP_GAME, "2 players: game menu | pad 2: mouse port"); }

/* The row "Mouse port" at the top of player 2's gamepad page (the shell's RrhkPadRow): its value is the player's choice, kept per game; its
 * icon shows the device port 1 holds now (a mouse or a joystick plugged into the port). */
static const char *const a_port1_values[3] = {"Auto (last used)", "Mouse", "Pad 2"};
static void a_pad_port1_set(int value) { a_set_port1_mode(value, true); }
static int a_pad_port1_icon(void) { return a_port1_device() ? RR_ICON_ROW_PORT_JOYSTICK : RR_ICON_ROW_PORT_MOUSE; }
/* The row "Acts as" at the top of player 1's gamepad page: its pad is the joystick of port 2 or the mouse (rrhk_pad_mouse.inc). A port 1 kept
 * on "Pad 2" would never read that mouse: choosing Mouse puts the port back to the device used last. A CD32 install has no such row: as the
 * mouse its pad would lose the CD32's other buttons, Play included. */
static void a_pad_mode_set(int mode) {
   if (mode && a_port1_choice == RR_AMIGA_PORT1_JOYSTICK) a_set_port1_mode(RR_AMIGA_PORT1_FOLLOW, true);
   x_pad_mode_set(mode);
}
static const RrhkPadRow a_pad_rows[2] = {{2, "Mouse port", 3, a_port1_values, a_port1_mode, a_pad_port1_set, a_pad_port1_icon},
                                         {1, "Acts as", 3, x_pad_modes, x_pad_mode, a_pad_mode_set, x_pad_mode_icon, true}};      /* not on a CD32 install */

/* The CPU's speed, the player's option (HOST_KIT D14's one exception, the owner's decision of 15 November 2026): Normal (the model's
 * own clock, the default), x2 or x4, as an accelerator card gave. The row on F2's options page cycles it; the choice is kept per game in
 * cpu.cfg ("cpu=N") and holds across quick states (the session sets it again after a load). --cpu-factor sets it for one run, not saved.
 * A game the conversion lists as needing the normal speed (cpu_stock_only) stays at Normal and says so. Headless runs never read cpu.cfg:
 * the conversion's routes and checks run at Normal. */
#define A_ROW_CPU (SDL_NUM_SCANCODES + 2)   /* the row's key: past the computers' keyboard row (+1), before the kit's own rows (+16) */
static int a_cpu_choice = 1;

/* `save`: kept for the next start (a choice made in the window), or this run only (--cpu-factor). */
static void a_set_cpu(int factor, bool save) {
   FILE *f;
   wchar_t wide[PATH_CAP];
   if (cpu_stock_only || (factor != 2 && factor != 4)) factor = 1;
   a_cpu_choice = factor;
   rr_amiga_cpu_factor(session, factor);
   if (!save || !cpu_config[0] || !rr_from_utf8(cpu_config, wide, PATH_CAP) || !(f = rr_fopen(wide, L"wb"))) return;
   fprintf(f, "cpu=%d\n", factor);
   fclose(f);
}

static void a_cpu_load(void) {
   FILE *f;
   wchar_t wide[PATH_CAP];
   int factor = 1;
   char extra;
   if (cpu_option) { a_set_cpu(cpu_option, false); return; }
   if (cpu_config[0] && rr_from_utf8(cpu_config, wide, PATH_CAP) && (f = rr_fopen(wide, L"rb"))) {
      if (fscanf(f, "cpu=%d %c", &factor, &extra) != 1) factor = 1;     /* anything else: the normal speed */
      fclose(f);
   }
   a_set_cpu(factor, false);
}

/* The row's value now, e.g. "x2 (28 MHz)". */
static const char *a_cpu_value(void) {
   static char text[64];
   if (cpu_stock_only) return rr_tr("Normal (this game)");
   if (a_cpu_choice == 1) snprintf(text, sizeof text, "%s (%d MHz)", rr_tr("Normal"), cpu_mhz);
   else snprintf(text, sizeof text, "x%d (%d MHz)", a_cpu_choice, cpu_mhz * a_cpu_choice);
   return text;
}

static void a_option_rows(int slot, RrhkOptionRows *rows) {
   x_option_rows(slot, rows);
   if (slot == 1) rrhk_option_row_run(rows, A_ROW_CPU, RR_ICON_ROW_SPEED, "CPU speed: %s", a_cpu_value());
}

/* The row cycles Normal, x2, x4; a plate says the new speed (or, for a game listed as needing it, that it stays at Normal). */
static bool a_key_event(RrhkUi *ui, SDL_Scancode key, bool *running) {
   char plate[96];
   if ((int)key != A_ROW_CPU) return x_key_event(ui, key, running);
   /* In a session a guest plays the host's speed (the kit fades the row and says so); the host changes it, and the match then
    * starts again for everyone at the new speed (session ABI 9: its session_options changed). */
   if (rrhk_session_guest()) return true;
   if (!cpu_stock_only) a_set_cpu(a_cpu_choice == 1 ? 2 : a_cpu_choice == 2 ? 4 : 1, true);
   snprintf(plate, sizeof plate, rr_tr("CPU speed: %s"), a_cpu_value());
   rrhk_notice(plate, 2500);
   return true;
}

/* A pad word's joystick bits. */
static unsigned a_joy_bits(uint16_t pad) {
   unsigned bits = 0;
   if (pad & A_BIT(A_UP)) bits |= RR_AMIGA_JOY_UP;
   if (pad & A_BIT(A_DOWN)) bits |= RR_AMIGA_JOY_DOWN;
   if (pad & A_BIT(A_LEFT)) bits |= RR_AMIGA_JOY_LEFT;
   if (pad & A_BIT(A_RIGHT)) bits |= RR_AMIGA_JOY_RIGHT;
   if (pad & A_BIT(A_FIRE)) bits |= RR_AMIGA_JOY_FIRE;
   if (pad & A_BIT(A_FIRE2)) bits |= RR_AMIGA_JOY_FIRE2;
   if (cd32_pad) {      /* the CD32 table: its four rows after Pause, and Start as play */
      if (pad & A_BIT(A_YELLOW)) bits |= RR_AMIGA_JOY_YELLOW;
      if (pad & A_BIT(A_GREEN)) bits |= RR_AMIGA_JOY_GREEN;
      if (pad & A_BIT(A_FORWARD)) bits |= RR_AMIGA_JOY_FORWARD;
      if (pad & A_BIT(A_REVERSE)) bits |= RR_AMIGA_JOY_REVERSE;
      if (pad & A_BIT(A_START)) bits |= RR_AMIGA_JOY_PLAY;
   }
   return bits;
}

static void a_keyboard(uint8_t held[128], SDL_Keymod mod) {
   int k;
   for (k = 0; k < SDL_NUM_SCANCODES; k++) {
      uint8_t raw = rrc_guest_key(k, mod) ? a_raw_key((SDL_Scancode)k) : 0xFF;
      if (raw < 128) held[raw] = 1;
   }
}

/* This PC's mouse for a match (rrhk_pad_mouse.inc): the Amiga's joystick has a second button, Button B, which rests with the others. */
static bool a_session_mouse(RrhkPointer *mouse) {
   if (!x_pad_session_mouse(mouse)) return false;
   if (mouse_game && !x_pad_both && (rrc_held(RRC_BUTTON_B) || x_action_held(0, RRC_BUTTON_B))) mouse->secondary = true;
   return true;
}

/* Port 1 in a match, from the frame's own words and pointer and from what the port holds (in the snapshot), so the same on every seat
 * and in a frame run again: player 2's pad takes the port as soon as it is used, and only a click of the match's mouse, with that pad
 * at rest, gives it back. A mouse that only moves never takes it from the pad: between two players on pads, a host whose captured
 * mouse is nudged changes nothing. The mouse goes first: the button that the pad's press lets go would plug the mouse in again. */
static void a_session_port1(unsigned bits2) {
   int left = player_mouse(RETRO_DEVICE_ID_MOUSE_LEFT, 0), right = player_mouse(RETRO_DEVICE_ID_MOUSE_RIGHT, 0);
   int dx = player_mouse(RETRO_DEVICE_ID_MOUSE_X, 0), dy = player_mouse(RETRO_DEVICE_ID_MOUSE_Y, 0);
   if (bits2 || (a_port1_device() && !left && !right)) left = right = dx = dy = 0;
   rr_amiga_mouse(session, dx, dy, left, right);
   rr_amiga_joystick2(session, bits2);
}

/* The guest's inputs of this frame from the kit's pad words, the keyboard and the mouse. In a multiplayer session, from the frame's
 * words and the host's keys alone, whatever this window's focus or menus (they are the same on every seat): the two joysticks, the
 * keys the host types (session ABI 9), else Start as the guest's Return; the mouse of the frame (session ABI 10, player_mouse). Never this
 * PC's own "Acts as": a pad that is the mouse says it in the frame's pointer (x_pad_run_mouse). */
static void a_inputs(void) {
   uint8_t held[128];
   unsigned bits = 0, bits2 = 0;
   uint16_t pad = ca.pad[0], pad2 = ca.pad[1];
   int left = 0, right = 0, dx = 0, dy = 0;
   SDL_Keymod mod = SDL_GetModState();
   memset(held, 0, sizeof held);
   mouse_game = x_pad_is_mouse();
   player_poll();
   if (rrhk_session_active()) {
      a_keyboard(held, mod);
      if (!guest_keyboard && !cd32_pad && (pad & A_BIT(A_START))) held[0x44] = 1;   /* a CD32 pad's Start is its play button */
      rr_amiga_joystick(session, x_pad_run_mouse() ? 0 : a_joy_bits(pad));
      a_session_port1(a_joy_bits(pad2));
      rr_amiga_keys(session, held);
      return;
   }
   if (!player_blocked() && input_focus) {
      if (!mouse_game || x_pad_both) bits = a_joy_bits(pad);
      /* Player 2's pad: the joystick of port 1, which takes the port from the mouse when it is used (a_port1_*). */
      bits2 = a_joy_bits(pad2);
      /* The mouse: captured motion and buttons, or (a mouse game) the pad standing for it. */
      left = player_mouse(RETRO_DEVICE_ID_MOUSE_LEFT, mouse_grab && (mouse_buttons & SDL_BUTTON_LMASK) != 0);
      right = player_mouse(RETRO_DEVICE_ID_MOUSE_RIGHT, mouse_grab && (mouse_buttons & SDL_BUTTON_RMASK) != 0);
      dx = player_mouse(RETRO_DEVICE_ID_MOUSE_X, mouse_dx);
      dy = player_mouse(RETRO_DEVICE_ID_MOUSE_Y, mouse_dy);
      /* The keyboard and the keys the pads hold; Start is the guest's Return. */
      a_keyboard(held, mod);
      if (!guest_keyboard && !cd32_pad && player_start() > 0) held[0x44] = 1;
   }
   rr_amiga_joystick(session, bits);
   rr_amiga_joystick2(session, bits2);     /* before the mouse: a mouse used in the same frame keeps the port */
   rr_amiga_mouse(session, dx, dy, left, right);
   rr_amiga_keys(session, held);
   a_port1_notice();
}

/* What the player shows: the display window the game opens (the union of its DIWSTRT/DIWSTOP, measured over the conversion's
 * reference routes and grown by what this run opens), never the overscan border around it, and nothing inside it is cut. The
 * kit's whole-pixel step is the Amiga's lores pixel and line (`width` x `height` for x_game_rect), as the X68000 presents its
 * own resolution: enlarging the window enlarges the picture every 320 x 256 (PAL). The texture keeps hires columns and one
 * row per line (the scanline filter draws one line per row). The window opens at 3x. */
#define A_PAR_PAL (16.0 / 15.0)      /* a PAL lores pixel on a 4:3 screen (320 x 256 fills it) */
#define A_PAR_NTSC (5.0 / 6.0)       /* an NTSC one (320 x 200) */
static struct { int x, y, w, h, ntsc; } av;
static uint32_t av_pixels[RR_AMIGA_PICTURE_WIDTH * RR_AMIGA_PICTURE_MAX_ROWS];
static int av_rows = 1;      /* rows per line of the last picture: 2 while the screen is interlaced (woven fields, amiga_session.h) */

static void a_view_place(int x, int y, int w, int h) {
   int lines = av.ntsc ? RR_AMIGA_PICTURE_LINES_NTSC : RR_AMIGA_PICTURE_LINES_PAL;
   if (x & 1) { x--; w++; }
   w = (w + 1) & ~1;                                 /* whole lores pixels */
   if (x < 0) { w += x; x = 0; }
   if (y < 0) { h += y; y = 0; }
   if (x + w > RR_AMIGA_PICTURE_WIDTH) w = RR_AMIGA_PICTURE_WIDTH - x;
   if (y + h > lines) h = lines - y;
   av.x = x; av.y = y; av.w = w; av.h = h;
   width = (unsigned)(w / 2); height = (unsigned)h;
   aspect_ratio = (av.ntsc ? A_PAR_NTSC : A_PAR_PAL) * (double)width / (double)height;
}

/* The window the conversion measured (w or h 0: none, the standard one: $2C81-$2CC1 PAL, $2C81-$F4C1 NTSC). */
static void a_view_init(int ntsc, int x, int y, int w, int h) {
   av.ntsc = ntsc;
   if (w < 64 || h < 32) { x = 32; w = 640; y = ntsc ? 18 : 12; h = ntsc ? 200 : 256; }
   a_view_place(x, y, w, h);
}

/* The picture has grown from old_w x old_h: the window grows with it before the frame is drawn, at the same whole scale. Left to the
 * kit (rrhk_window_fit_tick) it follows half a second later, and until then the larger picture is shown one whole scale smaller. No side
 * gets smaller, and the window stays on the screen. A size the screen cannot hold, and a window the player may be dragging, are left to
 * the kit. */
static void a_view_window(unsigned old_w, unsigned old_h) {
   SDL_Window *win = rrhk_window();
   SDL_Renderer *ren = win ? SDL_GetRenderer(win) : NULL;
   SDL_Rect room;
   int w, h, ow, oh, x, y, nx, ny, was_w, was_h, scale, top = 0, left = 0, bottom = 0, right = 0, display;
   if (!ren || rrhk_ui()->fullscreen || getenv("RETRORECOMP_HOST_TEST_WINDOW")) return;
   if (SDL_GetWindowFlags(win) & (SDL_WINDOW_MAXIMIZED | SDL_WINDOW_FULLSCREEN | SDL_WINDOW_MINIMIZED)) return;
   if (SDL_GetGlobalMouseState(NULL, NULL) & SDL_BUTTON_LMASK) return;
   SDL_GetWindowSize(win, &w, &h);
   was_w = w; was_h = h;
   if (SDL_GetRendererOutputSize(ren, &ow, &oh) != 0 || w <= 0 || ow <= 0) return;
   scale = SDL_min(ow / (int)old_w, oh / (int)old_h);
   if (scale < 1 || (ow >= scale * (int)width && oh >= scale * (int)height)) return;      /* still whole: nothing would shrink */
   w = SDL_max(was_w, (int)ceil((double)scale * width * w / ow)); h = SDL_max(was_h, (int)ceil((double)scale * height * h / oh));
   display = SDL_GetWindowDisplayIndex(win);
   SDL_GetWindowBordersSize(win, &top, &left, &bottom, &right);
   if (display < 0 || SDL_GetDisplayUsableBounds(display, &room) != 0 || w + left + right > room.w || h + top + bottom > room.h) return;
   SDL_GetWindowPosition(win, &x, &y);
   nx = SDL_max(SDL_min(x, room.x + room.w - w - right), room.x + left);
   ny = SDL_max(SDL_min(y, room.y + room.h - h - bottom), room.y + top);
   rrhk_window_kit_resize(false);
   if (nx != x || ny != y) SDL_SetWindowPosition(win, nx, ny);
   SDL_SetWindowSize(win, w, h);
}

/* A window this run opens beyond the measured one widens what is shown (it never shrinks: the size stays put). What was in the
 * middle of the picture stays there: a window wider on one side only widens both. */
static void a_view_follow(void) {
   const bool centred = 2 * av.x + av.w == RR_AMIGA_PICTURE_WIDTH;
   const unsigned old_w = width, old_h = height;
   int x, y, w, h, x1, y1;
   if (!rr_amiga_viewport(session, &x, &y, &w, &h)) return;
   x1 = SDL_max(av.x + av.w, x + w); y1 = SDL_max(av.y + av.h, y + h);
   x = SDL_min(av.x, x); y = SDL_min(av.y, y);
   if (centred) { x = SDL_min(x, RR_AMIGA_PICTURE_WIDTH - x1) & ~1; x1 = RR_AMIGA_PICTURE_WIDTH - x; }
   if (x == av.x && y == av.y && x1 - x == av.w && y1 - y == av.h) return;
   a_view_place(x, y, x1 - x, y1 - y);
   a_view_window(old_w, old_h);
}

static const uint32_t *a_pixels(void) {
   int w, h, row;
   const uint32_t *src = rr_amiga_picture(session, &w, &h);
   for (row = 0; row < av.h * av_rows; row++)
      memcpy(av_pixels + (size_t)row * RR_AMIGA_PICTURE_WIDTH, src + (size_t)(av.y * av_rows + row) * (size_t)w + (size_t)av.x, (size_t)av.w * sizeof(uint32_t));
   return av_pixels;
}
static int a_width(void) { return av.w; }             /* texture columns (hires) */
static int a_display_width(void) { return av.w / 2; } /* lores pixels */
static int a_height(void) { return av.h * av_rows; }  /* lines, one row each (two while interlaced: the same window, twice the rows) */

static size_t a_audio(int16_t *pcm, size_t capacity) {
   size_t n = aa.audio_count - aa.audio_taken;
   if (n > capacity) n = capacity;
   if (!n) { aa.audio_count = aa.audio_taken = 0; return 0; }
   memcpy(pcm, aa.audio + aa.audio_taken, n * sizeof(int16_t));
   aa.audio_taken += n;
   return n;
}

/* The disks of a floppy game by Ctrl+Alt+Page Up/Down, the one asked for going into df0 (rr_amiga_insert_disk). */
static bool other_core_left;     /* set by the player: the last session was the other core's, set aside (amiga_two_cores.h), and this game starts anew */
static void a_disks(void) {
   static unsigned changes;
   uint64_t frame;
   int press;
   const unsigned count = rr_amiga_disk_count(session);
   unsigned at;
   char text[96];
   if (rrc_save_held_notice(rr_amiga_saves_refused(session), false)) rrc_start_told = true;      /* this one is worth more than the hint of the start */
   else if (other_core_left && ca.windowed && !rrhk_session_active()) {
      rrhk_notice(rr_tr("Last session is from another version: new start"), 4000);
      rrc_start_told = true;
   }
   other_core_left = false;
   {  /* a disk's file taken by another program in the middle of the game: told, and the last session stays, which has what was written on the disk in the drive */
      static unsigned told;
      const unsigned late = rr_amiga_saves_late(session);
      if (late != told && ca.windowed) rrhk_notice(rr_tr("Save file in use elsewhere: nothing is saved"), 12000);
      told = late;
   }
   if (rrhk_session_active() || count < 2) { want_eject = want_swap = false; return; }
   /* The game's own « insert disk » screen asks the player to act: say that the disk changes by itself, and the keys for a request that stays (a game that
    * writes on the disk it asks for: disk_trial), or, when the drive is left to the player (amiga_player.c), the keys alone. Never for a game of one disk
    * (count). */
   rrc_start_hint(getenv("RETRO_RECOMP_AMIGA_MANUAL_DISKS") ? rr_tr("Ctrl+Alt+Page Down  Next disk")
                                                            : rr_tr("Auto disk change; if not, Ctrl+Alt+Page Down"), true);
   if (rr_amiga_disk_auto_change(session, 0, &frame, &at, &press) != changes) {      /* the session put one in by itself (amiga_disk_wait.h) */
      changes = rr_amiga_disk_auto_change(session, 0, &frame, &at, &press);
      snprintf(text, sizeof text, rr_tr("Disk %u of %u in drive df0"), rr_amiga_disk_index(session) + 1, count);
      if (ca.windowed) rrhk_notice(text, 2000);
   }
   want_eject = false;
   if (!want_swap) return;
   want_swap = false;
   at = (rr_amiga_disk_index(session) + (swap_direction < 0 ? count - 1 : 1)) % count;
   if (rr_amiga_insert_disk(session, at)) return;      /* a change is under way: the next press counts */
   snprintf(text, sizeof text, rr_tr("Disk %u of %u in drive df0"), at + 1, count);
   if (ca.windowed) rrhk_notice(text, 3500);
}
/* The same on the kit's menu row; no row for a game of one disk. */
static int a_media_count(void) { const unsigned count = rr_amiga_disk_count(session); return count > 1 ? (int)count : 0; }
static int a_media_current(void) { return (int)rr_amiga_disk_index(session); }
static bool a_media_select(int index) { return !rrhk_session_active() && rr_amiga_insert_disk(session, (unsigned)index) == 0; }

/* Fast loading by the key, and by itself while a floppy game reads its disk behind a picture that stands still. Never in a match. No input holds
 * it off, as on the C64: a game that answers moves its picture, and runs at its own speed again. */
static bool a_fast_forward(void) { return x_fast_forward() || (!rrc_session() && !player_blocked() && rr_amiga_loading(session)); }

static bool a_run_frame(uint16_t p1, uint16_t p2) {
   size_t got;
   rrc_pads(p1, p2);
   fast_forward = a_fast_forward();
   a_inputs();
   a_disks();
   if (rr_amiga_frame(session) != 0) { fail(rr_amiga_error(session)); return false; }
   frame_number++;
   a_view_follow();
   {  /* the rows of this frame's picture, known before the kit asks for its height or its pixels */
      int w, h;
      rr_amiga_picture(session, &w, &h);
      av_rows = h > (av.ntsc ? RR_AMIGA_PICTURE_LINES_NTSC : RR_AMIGA_PICTURE_LINES_PAL) ? 2 : 1;
   }
   if (aa.audio_taken) { memmove(aa.audio, aa.audio + aa.audio_taken, (aa.audio_count - aa.audio_taken) * sizeof(int16_t)); aa.audio_count -= aa.audio_taken; aa.audio_taken = 0; }
   got = rr_amiga_audio(session, aa.audio + aa.audio_count, (sizeof aa.audio / sizeof aa.audio[0] - aa.audio_count) / 2);
   aa.audio_count += got * 2;
   return !quit_requested && (!frame_limit || frame_number < frame_limit);
}
static void a_pause(bool paused) { (void)paused; }
/* Two joysticks: port 2 (player 1) and port 1 (player 2's, when it takes the port from the mouse), so F2 offers two players' pages. */
static int a_players(void) { return 2; }
/* ---- multiplayer (hostkit_session.h) ----------------------------------------------------------------------------------------
 * A session (RETRORECOMP_NETPLAY_PIPE at the start: amiga_player.c then opens the machine with
 * RrAmigaGame.session: the install's files and the match's saves, kept in memory) plays from what the match carries alone (a_inputs): the pad
 * words, the host's keys and mouse, port 1 following a_session_port1's rule, the CPU at the host's speed ("cpu": 1, 2 or 4, pushed to every seat; a game listed as needing the normal speed takes 1
 * only; the export's own speed when none is pushed). A guest's own keyboard and mouse are not carried (the computers' shared rule, rrhk_computer.inc). */
static int a_session_cpu;            /* the host's "cpu" (a_session_option), 0: the export's own speed */
static uint8_t *a_boot;              /* the machine as the session found it (a_session_begin): the session's restart */
static size_t a_boot_size, a_boot_used;

static size_t a_snap_bound(void) { return rr_amiga_snap_bound(session); }
static size_t a_snap_save(void *buffer, size_t capacity) { return rr_amiga_snap_save(session, buffer, capacity); }
static bool a_snap_load(const void *buffer, size_t size) { return rr_amiga_snap_load(session, buffer, size) != 0; }
static uint64_t a_digest(void) { return rr_amiga_digest(session); }
static void a_side_effects(bool allowed) { rr_amiga_side_effects(session, allowed); }
/* The saves of the match: this player's, for the host's HELLO; the host's, which a guest plays on (in memory, never written). */
static size_t a_session_save(void *out, size_t capacity) { return rr_amiga_session_save(session, out, capacity); }
static bool a_session_save_put(const void *in, size_t size) { return rr_amiga_session_save_put(session, in, size) != 0; }
/* The host at the match's clean end: the match's saves back to its own save folder, the previous files kept in "saves.bak". Whether one changed. */
static int a_saves_written_back;
static bool a_session_save_commit(void) { return rr_amiga_session_save_commit(session, &a_saves_written_back) != 0; }

static bool a_session_option(const char *key, const char *value) {
   if (strcmp(key, "cpu") || (strcmp(value, "1") && strcmp(value, "2") && strcmp(value, "4"))) return false;
   if (cpu_stock_only && value[0] != '1') return false;
   a_session_cpu = value[0] - '0';
   return true;
}

/* This PC's run-changing options for the host's HELLO: the player's own CPU speed (a game listed as needing the normal speed: 1). The
 * host's value comes back to every seat through a_session_option before the session begins. */
static size_t a_session_options(char *out, size_t capacity) {
   int n = snprintf(out, capacity, "cpu=%d", cpu_stock_only ? 1 : a_cpu_choice);
   return n > 0 && (size_t)n < capacity ? (size_t)n : 0;
}

/* No real-time clock to set: the machine has none fitted, and resload's TIME_GET answers a fixed date. */
static void a_session_begin(uint64_t clock) {
   (void)clock;
   /* Port 1 starts with the mouse, as alone (a CD32 install: with player 2's pad, which a game may look for once, at its start), then
    * follows a_session_port1's rule: this player's own "Mouse port" is not the match's. */
   rr_amiga_port1_mode(session, cd32_pad ? RR_AMIGA_PORT1_JOYSTICK : RR_AMIGA_PORT1_MOUSE);
   rr_amiga_port1_mode(session, RR_AMIGA_PORT1_FOLLOW);
   a_set_cpu(a_session_cpu ? a_session_cpu : 1, false);
   if (a_boot_used) return;
   a_boot_size = rr_amiga_snap_bound(session);
   a_boot = (uint8_t *)malloc(a_boot_size);
   a_boot_used = a_boot ? rr_amiga_snap_save(session, a_boot, a_boot_size) : 0;
}

/* A game of several disks: the machine switched off and on keeps the disk of its drive, as the real one does (« insert the game disk and
 * reset »); told to the process that takes over, which forgets it at once. */
#define RESTART_DISK "RETRO_RECOMP_AMIGA_DISK"

/* A reset starts the install again from ws_GameLoader: the process restarts itself (the session is one per process). In a
 * multiplayer session, at the same frame on every seat, the machine goes back to the session's start instead. */
static void a_reset(void) {
   if (rrhk_session_active()) {
      if (!a_boot_used || !rr_amiga_snap_load(session, a_boot, a_boot_used)) fail("The session's restart failed");
      return;
   }
   if (rr_amiga_disk_count(session) > 1) {
      char number[16];
      snprintf(number, sizeof number, "%u", rr_amiga_disk_index(session));
      rrhk_environment(RESTART_DISK, number);
   }
   if (rrhk_start_again(NULL)) quit_requested = true;
   else rrhk_environment(RESTART_DISK, "");
}
/* The reference CPU runs no hook, so nothing is counted: the run is the interpreter's all the same. */
static uint64_t a_interpreted(void) { return interpreter_only ? 1 : rr_amiga_interpreted_count(session); }
static uint64_t a_zero(void) { return 0; }
static uint64_t a_input_frame(void) { return frame_number; }
static bool a_state_ready(void) { return !rr_amiga_disk_changing(session); }
/* D38: a windowed run of the converter's (--frames) never resumes and never writes a last session. */
static bool a_resume_save(uint64_t *saves) { return rr_amiga_saves_mark(session, saves) != 0; }
static bool a_unattended(void) { return frame_limit != 0; }
static bool a_state_path(wchar_t *path, size_t capacity) { return rr_from_utf8(state_slot, path, capacity) != 0; }
static bool a_state_file(const wchar_t *path, bool load) {
   char utf8[PATH_CAP];
   if (!rr_to_utf8(path, utf8, sizeof utf8)) return false;
   return (load ? rr_amiga_state_load(session, utf8, RR_AMIGA_STATE_ABI, RR_AMIGA_SOURCE_IDENTITY)
                : rr_amiga_state_save(session, utf8, RR_AMIGA_STATE_ABI, RR_AMIGA_SOURCE_IDENTITY)) == 0;
}

/* The Amiga 500's keys as its keyboard is drawn, for the keys of the pad (docs/HOST_KIT.md D48). */
#define A_KEY_COLUMNS 13
static const RrhkGuestKey a_guest_keys[] = {
   {"ESC", NULL, SDL_SCANCODE_ESCAPE}, {"F1", NULL, SDL_SCANCODE_F1}, {"F2", NULL, SDL_SCANCODE_F2}, {"F3", NULL, SDL_SCANCODE_F3}, {"F4", NULL, SDL_SCANCODE_F4},
   {"F5", NULL, SDL_SCANCODE_F5}, {"F6", NULL, SDL_SCANCODE_F6}, {"F7", NULL, SDL_SCANCODE_F7}, {"F8", NULL, SDL_SCANCODE_F8}, {"F9", NULL, SDL_SCANCODE_F9},
   {"F10", NULL, SDL_SCANCODE_F10}, {"DEL", NULL, SDL_SCANCODE_DELETE}, {"HLP", "HELP", SDL_SCANCODE_INSERT},
   {"`", NULL, SDL_SCANCODE_GRAVE}, {"1", NULL, SDL_SCANCODE_1}, {"2", NULL, SDL_SCANCODE_2}, {"3", NULL, SDL_SCANCODE_3}, {"4", NULL, SDL_SCANCODE_4},
   {"5", NULL, SDL_SCANCODE_5}, {"6", NULL, SDL_SCANCODE_6}, {"7", NULL, SDL_SCANCODE_7}, {"8", NULL, SDL_SCANCODE_8}, {"9", NULL, SDL_SCANCODE_9},
   {"0", NULL, SDL_SCANCODE_0}, {"-", NULL, SDL_SCANCODE_MINUS}, {"=", NULL, SDL_SCANCODE_EQUALS},
   {"TAB", NULL, SDL_SCANCODE_TAB}, {"Q", NULL, SDL_SCANCODE_Q}, {"W", NULL, SDL_SCANCODE_W}, {"E", NULL, SDL_SCANCODE_E}, {"R", NULL, SDL_SCANCODE_R},
   {"T", NULL, SDL_SCANCODE_T}, {"Y", NULL, SDL_SCANCODE_Y}, {"U", NULL, SDL_SCANCODE_U}, {"I", NULL, SDL_SCANCODE_I}, {"O", NULL, SDL_SCANCODE_O},
   {"P", NULL, SDL_SCANCODE_P}, {"[", NULL, SDL_SCANCODE_LEFTBRACKET}, {"]", NULL, SDL_SCANCODE_RIGHTBRACKET},
   {"CTL", "CTRL", SDL_SCANCODE_LCTRL}, {"A", NULL, SDL_SCANCODE_A}, {"S", NULL, SDL_SCANCODE_S}, {"D", NULL, SDL_SCANCODE_D}, {"F", NULL, SDL_SCANCODE_F},
   {"G", NULL, SDL_SCANCODE_G}, {"H", NULL, SDL_SCANCODE_H}, {"J", NULL, SDL_SCANCODE_J}, {"K", NULL, SDL_SCANCODE_K}, {"L", NULL, SDL_SCANCODE_L},
   {";", NULL, SDL_SCANCODE_SEMICOLON}, {"'", NULL, SDL_SCANCODE_APOSTROPHE}, {"RET", "RETURN", SDL_SCANCODE_RETURN},
   {"SH", "LEFT SHIFT", SDL_SCANCODE_LSHIFT}, {"<", NULL, SDL_SCANCODE_NONUSBACKSLASH}, {"Z", NULL, SDL_SCANCODE_Z}, {"X", NULL, SDL_SCANCODE_X},
   {"C", NULL, SDL_SCANCODE_C}, {"V", NULL, SDL_SCANCODE_V}, {"B", NULL, SDL_SCANCODE_B}, {"N", NULL, SDL_SCANCODE_N}, {"M", NULL, SDL_SCANCODE_M},
   {",", NULL, SDL_SCANCODE_COMMA}, {".", NULL, SDL_SCANCODE_PERIOD}, {"/", NULL, SDL_SCANCODE_SLASH}, {"SHR", "RIGHT SHIFT", SDL_SCANCODE_RSHIFT},
   {"ALT", "LEFT ALT", SDL_SCANCODE_LALT}, {"AMI", "LEFT AMIGA", SDL_SCANCODE_LGUI}, {"SPC", "SPACE", SDL_SCANCODE_SPACE}, {"AMR", "RIGHT AMIGA", SDL_SCANCODE_RGUI},
   {"ALR", "RIGHT ALT", SDL_SCANCODE_RALT}, {"CAP", "CAPS LOCK", SDL_SCANCODE_CAPSLOCK}, {"\\", NULL, SDL_SCANCODE_BACKSLASH},
   {"BKS", "BACKSPACE", SDL_SCANCODE_BACKSPACE}, {"^", "CURSOR UP", SDL_SCANCODE_UP}, {"v", "CURSOR DOWN", SDL_SCANCODE_DOWN},
   {"<", "CURSOR LEFT", SDL_SCANCODE_LEFT}, {">", "CURSOR RIGHT", SDL_SCANCODE_RIGHT}, {"#", NULL, SDL_SCANCODE_NONUSHASH},
   {"k7", "KEYPAD 7", SDL_SCANCODE_KP_7}, {"k8", "KEYPAD 8", SDL_SCANCODE_KP_8}, {"k9", "KEYPAD 9", SDL_SCANCODE_KP_9}, {"k-", "KEYPAD -", SDL_SCANCODE_KP_MINUS},
   {"k4", "KEYPAD 4", SDL_SCANCODE_KP_4}, {"k5", "KEYPAD 5", SDL_SCANCODE_KP_5}, {"k6", "KEYPAD 6", SDL_SCANCODE_KP_6}, {"k+", "KEYPAD +", SDL_SCANCODE_KP_PLUS},
   {"k(", "KEYPAD (", SDL_SCANCODE_KP_LEFTPAREN}, {"k)", "KEYPAD )", SDL_SCANCODE_KP_RIGHTPAREN}, {"k/", "KEYPAD /", SDL_SCANCODE_KP_DIVIDE}, {"k*", "KEYPAD *", SDL_SCANCODE_KP_MULTIPLY}, {0},
   {"k1", "KEYPAD 1", SDL_SCANCODE_KP_1}, {"k2", "KEYPAD 2", SDL_SCANCODE_KP_2}, {"k3", "KEYPAD 3", SDL_SCANCODE_KP_3}, {"k0", "KEYPAD 0", SDL_SCANCODE_KP_0},
   {"k.", "KEYPAD .", SDL_SCANCODE_KP_PERIOD}, {"kE", "KEYPAD ENTER", SDL_SCANCODE_KP_ENTER}, {0}, {0}, {0}, {0}, {0}, {0}, {0}};
/* What a control of the pad does without a key, on the gamepad page: Return, the joystick (NULL) or the mouse. */
static const char *a_pad_default(int player, int action) { return action == A_START ? "RETURN" : x_pad_mouse_label(player, action); }

const RrhkMachine *rrhk_adapter(void) {
   static RrhkMachine machine;
   if (!machine.actions) {
      memset(&machine, 0, sizeof machine);
      machine.ini_section = L"Amiga"; machine.console_name = "Amiga";
      machine.words = RR_WORDS_AMIGA_ROWS; machine.word_count = RR_WORDS_AMIGA_COUNT;
      machine.table_players = 2; machine.players = a_players;
      machine.actions = cd32_pad ? a_cd32_actions : a_actions; machine.action_count = cd32_pad ? A_CD32_ACTIONS : A_ACTIONS;
      machine.up = A_UP; machine.down = A_DOWN; machine.left = A_LEFT; machine.right = A_RIGHT; machine.start = A_START;
      machine.max_width = RR_AMIGA_PICTURE_WIDTH; machine.max_height = RR_AMIGA_PICTURE_MAX_ROWS;
      machine.frame_seconds = 1.0 / 50.0;
      machine.audio_model = RRHK_AUDIO_QUEUE; machine.audio_rate = RR_AMIGA_AUDIO_RATE; machine.audio_chunked = true;
      machine.video_section = L"Amiga"; machine.autofire_section = L"Amiga"; machine.indexed_bindings = true;
      machine.machine_fkeys = 10;
      machine.save_failed_en = "Cannot save game state"; machine.save_failed_fr = "Impossible de sauvegarder";
      machine.reset = a_reset; machine.run_frame = a_run_frame; machine.pause = a_pause;
      machine.pixels = a_pixels; machine.visible_width = a_width; machine.visible_height = a_height; machine.raster_height = a_height;
      machine.display_width = a_display_width;
      machine.audio = a_audio; machine.interpreted = a_interpreted; machine.audio_interpreted = a_zero;
      machine.native_caption = RRHK_CORE_CAPTION;
      machine.state_path = a_state_path; machine.state_ready = a_state_ready; machine.state_file = a_state_file; machine.resume = true; machine.resume_save = a_resume_save; machine.unattended = a_unattended; machine.input_frame = a_input_frame;
      machine.settings_loaded = x_settings_loaded; machine.help_rows = a_help_rows;
      /* The F2 row "Keyboard (Ctrl+Alt+K): game controls / computer only" of rrhk_computer.inc, kept per game in player.cfg. */
      machine.option_rows = a_option_rows; machine.key_event = a_key_event;   /* the computers' keyboard row, then the CPU's speed */
      machine.frame_start = x_frame_start; machine.finished = x_finished;
      machine.event = x_event; machine.keyboard_pad = x_keyboard_pad; machine.fast_forward = a_fast_forward; machine.game_rect = x_game_rect;
      machine.action_held = x_action_held; machine.combo_actions = 1u << RRC_PAUSE;
      machine.pad_rows = a_pad_rows; machine.pad_row_count = cd32_pad ? 1 : 2; machine.swap = cd32_pad ? NULL : &x_pad_swap_row;      /* "Mouse port" on player 2's gamepad page, "Acts as" on player 1's */
      machine.media_count = a_media_count; machine.media_current = a_media_current; machine.media_select = a_media_select;
      machine.snap_bound = a_snap_bound; machine.snap_save = a_snap_save; machine.snap_load = a_snap_load;
      machine.digest = a_digest; machine.side_effects = a_side_effects;
      machine.session_save = a_session_save; machine.session_save_put = a_session_save_put;
      machine.session_save_commit = a_session_save_commit;
      machine.session_option = a_session_option; machine.session_options = a_session_options; machine.session_begin = a_session_begin;
      machine.session_keys = x_session_keys;
      machine.session_mouse = a_session_mouse;
      rrc_pad_key_table(&machine, a_guest_keys, sizeof a_guest_keys / sizeof a_guest_keys[0], A_KEY_COLUMNS, cd32_pad ? A_CD32_KEY1 : A_KEY1, a_pad_default);
   }
   return &machine;
}

/* The windowed game: the kit runs the loop and calls a_run_frame for each guest frame. */
static int player_run_windowed(const char *title, int ntsc) {
   RrhkMachine *machine = (RrhkMachine *)rrhk_adapter();
   machine->frame_seconds = ntsc ? 1.0 / 59.94 : 1.0 / 49.92;
   ca.windowed = true;
   if (!cd32_pad) x_pad_mode_load();
   a_port1_load();
   a_port1_shown = a_port1_device();
   a_cpu_load();
   return rrhk_main(machine, title, 3);
}
