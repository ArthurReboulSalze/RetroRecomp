/* The Amiga consoles with a disc drive (CD32, CDTV) as the computers they are: what rrhk_cd32.c and rrhk_cdtv.c share, for the host kit
 * (docs/HOST_KIT.md). Original Retro-Recomp code, MIT.
 *
 * Both take the Amiga's keyboard and mouse, so their windows answer as the Amiga 500's and 1200's: F1 to F10 are the machine's, Retro-Recomp's
 * own keys are under Ctrl, Ctrl+Alt+K gives the whole keyboard to the game, a click takes the mouse (rrhk_computer.inc, unchanged). What is here:
 * the keys, the joysticks and the mouse handed to cd32_game.cpp, the « Mouse port » and « Acts as » rows, the picture, the sound and the machine table.
 *
 * The including adapter defines, before the #include:
 *   the actions, in menu order, their bit 1 << the index: UP DOWN LEFT RIGHT FIRE FIRE2 START PAUSE and its « Key 1 », KEY1; ACTIONS
 *   CD_INI_SECTION, CD_CONSOLE_NAME, CD_FOLDER ("cd32": its games' folders in datas/games)
 *   CD_WORDS, CD_WORD_COUNT: its own game-menu words
 *   cd_actions[ACTIONS]; cd_joy[ACTIONS], the joystick bits of each action (RR_AMIGA_JOY_*, 0: none)
 *   CD_START_KEY, the raw key Start presses (0: none, a button of the pad), and CD_START_NAME, how it is drawn */
#include <math.h>
#include <stdio.h>
#include "console16_state.h"
#include "display_settings.h"
#ifndef RR_CD_HARNESS
#include "retro16_state_config.h"
#endif

/* The libretro numbers rrhk_computer.inc names the mouse inputs with (only ids here). */
#define RETRO_DEVICE_ID_MOUSE_X 0
#define RETRO_DEVICE_ID_MOUSE_Y 1
#define RETRO_DEVICE_ID_MOUSE_LEFT 2
#define RETRO_DEVICE_ID_MOUSE_RIGHT 3

/* ---- what rrhk_computer.inc reads (see its header) ---- */
#ifndef RR_CD_HARNESS           /* tools/hostkit_padkeys/adapters.c has its own */
static bool guest_keyboard, mouse_grab, mouse_game, input_focus = true, fast_forward, want_swap, want_eject;
static int loading_holdoff, swap_drive, swap_direction, mouse_dx, mouse_dy;
static Uint32 mouse_buttons;
static const Uint8 *keys;
static unsigned width, height;
static double aspect_ratio = 4.0 / 3.0;
static char player_config[1024];
#endif
static char port1_config[1024];
#define RRC_UP UP
#define RRC_DOWN DOWN
#define RRC_LEFT LEFT
#define RRC_RIGHT RIGHT
#define RRC_BUTTON_A FIRE
#define RRC_BUTTON_B FIRE2
#define RRC_START START
#define RRC_PAUSE PAUSE
#define RRC_BIT(action) (1u << (action))
#define RRC_INI_SECTION CD_INI_SECTION
#define RRC_KEYBOARD_ON "Full guest keyboard: ON (every key sent to the Amiga)"
#define RRC_HELP_FKEYS "F1 to F10 alone: the computer's"
#define RRC_HELP_MOUSE 1
#define RRC_HELP_DISKS 0
#include "hostkit/adapters/rrhk_computer.inc"
#ifndef PATH_CAP
#define PATH_CAP 1024
#endif
#include "hostkit/adapters/rrhk_pad_mouse.inc"      /* player 1's pad: the console's pad or the mouse */
#include "hostkit/adapters/rrhk_amiga_keys.h"

/* ---- port 1: the mouse, or the second player's joystick, as on the Amiga 500 and 1200 (rrhk_amiga.inc): the device used last, or the one the
 * player keeps there. The choice is kept per game in port1.cfg. ---- */
static int port1_choice = RR_AMIGA_PORT1_FOLLOW, port1_shown;
static int cd_port1(void) { return port1_choice; }
static void cd_port1_apply(int mode) {
    port1_choice = mode < RR_AMIGA_PORT1_FOLLOW || mode > RR_AMIGA_PORT1_JOYSTICK ? RR_AMIGA_PORT1_FOLLOW : mode;
    rr_cd32_port1(port1_choice);
}
static FILE *cd_port1_file(const wchar_t *mode) {
    wchar_t wide[1024];
    return port1_config[0] && rr_from_utf8(port1_config, wide, 1024) ? rr_fopen(wide, mode) : NULL;
}
static void cd_port1_set(int mode) {
    cd_port1_apply(mode);
    FILE *f = cd_port1_file(L"wb");
    if (!f) return;
    fprintf(f, "port1=%d\n", port1_choice);
    fclose(f);
}
static void cd_port1_load(void) {
    int mode = RR_AMIGA_PORT1_FOLLOW;
    char extra;
    FILE *f = cd_port1_file(L"rb");
    if (f) {
        if (fscanf(f, "port1=%d %c", &mode, &extra) != 1) mode = RR_AMIGA_PORT1_FOLLOW;      /* anything else: the default */
        fclose(f);
    }
    cd_port1_apply(mode);
    port1_shown = rr_cd32_port1_device();
}
static int cd_port1_icon(void) { return rr_cd32_port1_device() ? RR_ICON_ROW_PORT_JOYSTICK : RR_ICON_ROW_PORT_MOUSE; }
static const char *const cd_port1_values[] = {"Auto (last used)", "Mouse", "Pad 2"};
/* The row "Acts as" on player 1's gamepad page, as on the Amiga 500 and 1200: a disc made for the mouse is played with the pad alone. A port 1
 * kept on player 2's pad would never read the mouse: choosing Mouse puts it back to « Auto ». Alone only: this game has no match yet. */
static void cd_pad_mode_set(int mode) {
    if (mode && port1_choice == RR_AMIGA_PORT1_JOYSTICK) cd_port1_set(RR_AMIGA_PORT1_FOLLOW);
    x_pad_mode_set(mode);
}
static const RrhkPadRow cd_pad_rows[] = {{2, "Mouse port", 3, cd_port1_values, cd_port1, cd_port1_set, cd_port1_icon},
                                         {1, "Acts as", 2, x_pad_modes, x_pad_mode, cd_pad_mode_set, x_pad_mode_icon}};

/* ---- one frame ---- */
/* What the pad does as the mouse: the pointer and the two clicks. Its other buttons stay the console's (Play, yellow, green...): a game may wait for one. */
#define CD_MOUSE_ACTIONS (RRC_BIT(UP) | RRC_BIT(DOWN) | RRC_BIT(LEFT) | RRC_BIT(RIGHT) | RRC_BIT(FIRE) | RRC_BIT(FIRE2))
static unsigned cd_joystick(uint16_t pad) {
    unsigned bits = 0;
    for (int a = 0; a < ACTIONS; a++) if (pad & RRC_BIT(a)) bits |= cd_joy[a];
    return bits;
}
static bool cd_run_frame(uint16_t p1, uint16_t p2) {
    const SDL_Keymod mod = SDL_GetModState();
    uint8_t held[128] = {0};
    unsigned one = 0, two = 0, buttons = 0;
    int dx = 0, dy = 0;
    rrc_pads(p1, p2);
    mouse_game = x_pad_is_mouse();
    fast_forward = x_fast_forward();
    player_poll();
    if (rrc_session() || (!player_blocked() && input_focus)) {
        one = cd_joystick(mouse_game ? ca.pad[0] & ~CD_MOUSE_ACTIONS : ca.pad[0]);
        two = cd_joystick(ca.pad[1]);
        dx = player_mouse(RETRO_DEVICE_ID_MOUSE_X, mouse_dx);
        dy = player_mouse(RETRO_DEVICE_ID_MOUSE_Y, mouse_dy);
        buttons = (player_mouse(RETRO_DEVICE_ID_MOUSE_LEFT, mouse_grab && (mouse_buttons & SDL_BUTTON_LMASK)) ? 1u : 0) |
                  (player_mouse(RETRO_DEVICE_ID_MOUSE_RIGHT, mouse_grab && (mouse_buttons & SDL_BUTTON_RMASK)) ? 2u : 0);
        for (int k = 0; k < SDL_NUM_SCANCODES; k++) {
            const uint8_t raw = rrc_guest_key(k, mod) ? rrhk_amiga_raw_key((SDL_Scancode)k) : 0xFF;
            if (raw < 128) held[raw] = 1;
        }
        /* The PC's own Return, which is Start's key too, is the Amiga's Return and no second key. */
        if (CD_START_KEY && !guest_keyboard && !held[0x44] && player_start() > 0) held[CD_START_KEY] = 1;
    }
    rr_cd32_mouse(dx, dy, buttons);
    /* Every key on every frame: a key already as it is asked costs nothing, and a loaded quick state may hold another. */
    for (unsigned code = 0; code < 128; code++) rr_cd32_key(code, held[code] != 0);
    const bool going = rr_cd32_frame(one, two);
    if (rr_cd32_port1_device() != port1_shown) {
        port1_shown = !port1_shown;
        player_notice(port1_shown ? "Mouse port: pad 2" : "Mouse port: mouse");
    }
    return going;
}

static const char *cd_pad_default(int player, int action) { return CD_START_KEY && action == START ? CD_START_NAME : x_pad_mouse_label(player, action); }
static int cd_players(void) { return 2; }
static void cd_reset(void) { rr_cd32_restart(); rrhk_autofire_reset(); }
static void cd_pause(bool paused) { (void)paused; }
/* The console's screen on a 4:3 set: a lores pixel is 16/15 as wide as a line is tall in PAL (320 x 256 fills it), 5/6 in NTSC (320 x 200). */
static int cd_display_width(void) { return rr_cd32_ntsc() ? rr_cd32_width() * 5 / 12 : rr_cd32_width() * 8 / 15; }
static size_t cd_audio(int16_t *pcm, size_t capacity) { return rr_cd32_take_audio(pcm, capacity) / 2; }
static bool cd_audio_enable(unsigned rate) { return rate == RR_AMIGA_AUDIO_RATE; }
static uint64_t cd_audio_interpreted(void) { return 0; }       /* no processor makes the sound */
static uint64_t cd_input_frame(void) { return rr_cd32_frame_index(); }
static void cd_help_rows(RrhkHelp *help) {
    x_help_rows(help);
    rrhk_help_note(help, RRHK_HELP_GAME, "2 players: game menu | pad 2: mouse port");
}

/* ---- the machine table; the adapter adds what is its own ---- */
static RrhkMachine *cd_machine(void) {
    static RrhkMachine machine;
    (void)x_pad_session_mouse; (void)x_pad_run_mouse;       /* what a match asks of the row */
    if (!machine.actions) {
        machine = (RrhkMachine){
            .ini_section = CD_INI_SECTION, .console_name = CD_CONSOLE_NAME,
            .words = CD_WORDS, .word_count = CD_WORD_COUNT,
            .table_players = 2, .players = cd_players,
            .actions = cd_actions, .action_count = ACTIONS,
            .up = UP, .down = DOWN, .left = LEFT, .right = RIGHT, .start = START,
            .max_width = rr_cd32_full_width(), .max_height = rr_cd32_full_rows(),
            .frame_seconds = rr_cd32_ntsc() ? 1.0 / 59.94 : 1.0 / 49.92,
            .audio_model = RRHK_AUDIO_RING, .audio_rate = RR_AMIGA_AUDIO_RATE, .audio_enable = cd_audio_enable, .audio_channels = 2,
            .machine_fkeys = 10,
            .reset = cd_reset, .run_frame = cd_run_frame, .pause = cd_pause,
            .pixels = rr_cd32_picture, .visible_width = rr_cd32_width, .visible_height = rr_cd32_rows,
            .raster_height = rr_cd32_lines, .display_width = cd_display_width,
            .audio = cd_audio, .interpreted = rr_cd32_interpreted, .audio_interpreted = cd_audio_interpreted,
            .native_caption = RRHK_CORE_CAPTION,
            .state_path = rr16_state_path, .state_ready = rr16_state_ready, .state_file = rr16_state_file, .resume = true,
            .session_save = rr_cd32_session_save,       /* read only, for « Resume last session »: there is no match yet */
            .save_notice = rr_cd32_save_notice,
            .input_frame = cd_input_frame,
            .settings_loaded = x_settings_loaded, .help_rows = cd_help_rows, .option_rows = x_option_rows, .key_event = x_key_event,
            .frame_start = x_frame_start, .finished = x_finished, .event = x_event,
            .keyboard_pad = x_keyboard_pad, .fast_forward = x_fast_forward, .action_held = x_action_held, .combo_actions = 1u << PAUSE,
            .pad_rows = cd_pad_rows, .pad_row_count = (int)SDL_arraysize(cd_pad_rows),
        };
        rrc_pad_key_table(&machine, rrhk_amiga_keys, SDL_arraysize(rrhk_amiga_keys), RRHK_AMIGA_KEY_COLUMNS, KEY1, cd_pad_default);
    }
    return &machine;
}
const RrhkMachine *rrhk_adapter(void) { return cd_machine(); }

/* The game's own folder beside the executable, for the player's settings of this game (as the Amiga's: datas/games/amiga-<identity>). */
static void cd_data_folder(void) {
    wchar_t folder[1024], at[1024];
    char text[1000];
    if (!rr_game_data_file(folder, 1000, "games", CD_FOLDER, RR16_STATE_ROM, "") || !rr_to_utf8(folder, text, sizeof text)) return;
    const size_t length = wcslen(folder);
    for (size_t i = wcslen(folder); i-- > 0;) if (!wcsncmp(folder + i, L"datas", 5)) {
        for (size_t end = i; end <= length; end++) if (end == length || folder[end] == L'/' || folder[end] == L'\\') {
            rr_wide_copy(at, 1024, folder);
            at[end] = 0;
            if (!rr_mkdir(at)) return;
        }
        break;
    }
    snprintf(player_config, sizeof player_config, "%s/player.cfg", text);
    snprintf(port1_config, sizeof port1_config, "%s/port1.cfg", text);
}

int rr_cd32_window(const char *title) {
    ca.windowed = true;
    cd_data_folder();
    x_pad_mode_load();
    cd_port1_load();
    return rrhk_main(cd_machine(), title, 3);
}
