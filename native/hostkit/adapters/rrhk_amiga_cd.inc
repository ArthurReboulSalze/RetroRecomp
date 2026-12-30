/* The Amiga consoles with a disc drive (CD32, CDTV) as the computers they are: what rrhk_cd32.c and rrhk_cdtv.c share, for the host kit
 * (docs/HOST_KIT.md). Original Retro-Recomp code, MIT.
 *
 * They were sold without a keyboard, so Retro-Recomp's keys are direct, as on a console (F1 help, F2 menu, F8 and F9, M, Tab...: Arthur, 30 December 2026);
 * a game made for the Amiga's function keys gets them with Ctrl, or the whole keyboard with Ctrl+Alt+K, which makes the window a computer's until it is
 * given back (cd_keys_owner). A click takes the mouse (rrhk_computer.inc, unchanged). What is here: that, the keys, the joysticks and the mouse handed to
 * cd32_game.cpp, the « Mouse port » and « Acts as » rows, the picture, the sound and the machine table.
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
#define RRC_HELP_FKEYS "F1 to F10 alone: the computer's"      /* while the whole keyboard is the game's */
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
/* The row "Acts as" on player 1's gamepad page. A disc made for the mouse is played with the pad from its first second, without a setting: the
 * conversion says what the pad is at first (rr_cd32_pad_mode, from what the disc answered on its routes), the player's own choice wins and is kept
 * per game. BOTH: the joystick and the mouse move together, as a CDTV's remote control is either; never at first on a CD32, whose games read
 * port 1, the mouse's, as a second player's pad. Once a second pad plays in that port, the first one leaves it alone.
 * A port 1 kept on player 2's pad would never read the mouse: choosing Mouse puts it back to « Auto ». Alone only: this game has no match yet. */
static int cd_pad_choice;           /* RR_CD_PAD_* */
static int cd_pad_mode(void) { return cd_pad_choice; }
static void cd_pad_mode_apply(int mode) { cd_pad_choice = mode; x_pad_mouse = mode != RR_CD_PAD_JOYSTICK; }
static void cd_pad_mode_set(int mode) {
    static wchar_t path[PATH_CAP];
    FILE *f;
    if (mode != RR_CD_PAD_JOYSTICK && port1_choice == RR_AMIGA_PORT1_JOYSTICK)      /* « Both » is the mouse too */ cd_port1_set(RR_AMIGA_PORT1_FOLLOW);
    cd_pad_mode_apply(mode);
    if (!x_pad_mode_path(path, PATH_CAP) || !(f = rr_fopen(path, L"wb"))) return;
    fprintf(f, "pad=%d\n", mode);
    fclose(f);
}
static bool cd_pad_mode_kept;
static void cd_pad_mode_load(void) {
    static wchar_t path[PATH_CAP];
    int mode = 0;
    char extra;
    FILE *f = x_pad_mode_path(path, PATH_CAP) ? rr_fopen(path, L"rb") : NULL;
    cd_pad_mode_kept = f && fscanf(f, "pad=%d %c", &mode, &extra) == 1 && mode >= RR_CD_PAD_JOYSTICK && mode <= RR_CD_PAD_BOTH;    /* anything else: the conversion's */
    if (f) fclose(f);
    cd_pad_mode_apply(cd_pad_mode_kept ? mode : rr_cd32_pad_mode() & 3);
    mouse_game = cd_pad_choice == RR_CD_PAD_MOUSE;       /* its first frame takes the PC's mouse and says how to free it (x_frame_start) */
}
static int cd_pad_mode_icon(void) { return cd_pad_choice == RR_CD_PAD_MOUSE ? RR_ICON_ROW_PORT_MOUSE : RR_ICON_ROW_PORT_JOYSTICK; }
static const char *const cd_pad_modes[] = {"Joystick", "Mouse", "Both"};
static const RrhkPadRow cd_pad_rows[] = {{2, "Mouse port", 3, cd_port1_values, cd_port1, cd_port1_set, cd_port1_icon},
                                         {1, "Acts as", 3, cd_pad_modes, cd_pad_mode, cd_pad_mode_set, cd_pad_mode_icon, true}};

/* ---- whose keys: direct as on a console, or a computer's while the player gave the whole keyboard to the game (Ctrl+Alt+K) ---- */
static RrhkMachine cd_table;
static Uint8 cd_fkey[10];           /* Ctrl+F1 to Ctrl+F10, the Amiga's own while they are held */
static void cd_keys_owner(void) {
    cd_table.keyboard_pad = guest_keyboard ? x_keyboard_pad : NULL;      /* NULL: the kit takes the machine for a console */
    cd_table.machine_fkeys = guest_keyboard ? 10 : 0;
}
static bool cd_function_key(void) {
    for (int n = 0; n < 10; n++) if (cd_fkey[n]) return true;
    return false;
}
/* A key the kit acts on by itself on a console is not typed into the game too. */
static bool cd_kit_letter(int k) {
    return !guest_keyboard && !ca.pad_key[k] && (k == SDL_SCANCODE_M || k == SDL_SCANCODE_TAB || k == SDL_SCANCODE_GRAVE ||
                                                 rrhk_moved_key((SDL_Scancode)k, (Uint16)SDL_GetModState()));      /* or one the player gave a row of the kit (P for Quick save) */
}
static bool cd_event(const SDL_Event *e, bool *running) {
    const int n = e->type == SDL_KEYDOWN || e->type == SDL_KEYUP ? (int)e->key.keysym.scancode - SDL_SCANCODE_F1 : -1;
    bool taken;
    if (e->type == SDL_WINDOWEVENT && e->window.event == SDL_WINDOWEVENT_FOCUS_LOST) memset(cd_fkey, 0, sizeof cd_fkey);
    if (n >= 0 && n < 10) {
        const Uint16 mod = e->key.keysym.mod;
        if (e->type == SDL_KEYUP && cd_fkey[n]) { cd_fkey[n] = 0; rrhk_options_observe(e); return true; }
        /* Ctrl+F4 frames the picture, as on every console: that one is Ctrl+Shift+F4 */
        if (e->type == SDL_KEYDOWN && !guest_keyboard && !player_blocked() && !rrhk_ui()->menu && (mod & KMOD_CTRL) && !(mod & KMOD_ALT) &&
            !rrhk_frame_key(e->key.keysym.scancode, mod)) {
            cd_fkey[n] = 1;
            rrhk_options_observe(e);
            return true;
        }
    }
    taken = x_event(e, running);
    cd_keys_owner();
    return taken;
}
static bool cd_key_event(RrhkUi *ui, SDL_Scancode key, bool *running) {
    const bool taken = x_key_event(ui, key, running);
    cd_keys_owner();
    return taken;
}
static bool cd_fast_forward(void) { return x_fast_forward() && !cd_fkey[4]; }
static void cd_frame_start(void *window, void *renderer) {
    const bool first = !ca.started;
    x_frame_start(window, renderer);
    cd_keys_owner();
    if (!first) return;
    if (cd_pad_choice == RR_CD_PAD_BOTH) player_notice("Pad or mouse (click the window)");
    else if (rr_cd32_pad_mode() & RR_CD_PAD_UNSURE && !cd_pad_mode_kept) {
        char text[96];
        const bool keyed = rrhk_swap_key_text("Ctrl+Alt+J", text, sizeof text)[0] != 0;      /* the player may have taken its key away */
        rrhk_notice(keyed ? rrhk_swap_key_text(rr_tr("A mouse game? Ctrl+Alt+J: pad as the mouse"), text, sizeof text) : rr_tr("A mouse game? F2, gamepad page: Acts as"), 3500);
    }
}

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
    cd_keys_owner();
    rrc_pads(p1, p2);
    mouse_game = x_pad_is_mouse() && !(cd_pad_choice == RR_CD_PAD_BOTH && rr_cd32_port1_device());
    fast_forward = cd_fast_forward();
    player_poll();
    if (rrc_session() || (!player_blocked() && input_focus)) {
        one = cd_joystick(cd_pad_choice == RR_CD_PAD_MOUSE ? ca.pad[0] & ~CD_MOUSE_ACTIONS : ca.pad[0]);
        two = cd_joystick(ca.pad[1]);
        dx = player_mouse(RETRO_DEVICE_ID_MOUSE_X, mouse_dx);
        dy = player_mouse(RETRO_DEVICE_ID_MOUSE_Y, mouse_dy);
        buttons = (player_mouse(RETRO_DEVICE_ID_MOUSE_LEFT, mouse_grab && (mouse_buttons & SDL_BUTTON_LMASK)) ? 1u : 0) |
                  (player_mouse(RETRO_DEVICE_ID_MOUSE_RIGHT, mouse_grab && (mouse_buttons & SDL_BUTTON_RMASK)) ? 2u : 0);
        for (int k = 0; k < SDL_NUM_SCANCODES; k++) {
            const uint8_t raw = rrc_guest_key(k, mod) && !cd_kit_letter(k) ? rrhk_amiga_raw_key((SDL_Scancode)k) : 0xFF;
            if (raw < 128) held[raw] = 1;
        }
        if (cd_function_key()) {
            held[0x63] = 0;                      /* that Ctrl only says whose key it is */
            for (int n = 0; n < 10; n++) if (cd_fkey[n]) held[rrhk_amiga_raw_key((SDL_Scancode)(SDL_SCANCODE_F1 + n))] = 1;
        }
        /* The PC's own Return, which is Start's key too, is the Amiga's Return and no second key. */
        if (CD_START_KEY && !guest_keyboard && !held[0x44] && player_start() > 0) held[CD_START_KEY] = 1;
    }
    rr_cd32_mouse(dx, dy, buttons);
    /* Every key on every frame: a key already as it is asked costs nothing, and a loaded quick state may hold another. */
    for (unsigned code = 0; code < 128; code++) rr_cd32_key(code, held[code] != 0);
    const bool going = rr_cd32_frame(one, two);
    cd_table.frame_seconds = rr_cd32_frame_seconds();
    if (rr_cd32_port1_device() != port1_shown) {
        port1_shown = !port1_shown;
        player_notice(port1_shown ? "Mouse port: pad 2" : "Mouse port: mouse");
    }
    return going;
}

static const char *cd_pad_default(int player, int action) { return CD_START_KEY && action == START ? CD_START_NAME : cd_pad_choice == RR_CD_PAD_MOUSE ? x_pad_mouse_label(player, action) : NULL; }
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
    if (!guest_keyboard) rrhk_help_input(help, RRHK_HELP_MACHINE, "Ctrl+F1-F10", "The Amiga's F1 to F10");
    rrhk_help_note(help, RRHK_HELP_GAME, "2 players: game menu | pad 2: mouse port");
}

/* ---- the machine table; the adapter adds what is its own ---- */
static RrhkMachine *cd_machine(void) {
    (void)x_pad_session_mouse; (void)x_pad_run_mouse;       /* what a match asks of the row */
    (void)x_pad_mode_load; (void)x_pad_mode; (void)x_pad_mode_set; (void)x_pad_mode_icon; (void)x_pad_modes;       /* the row here has a third value */
    if (!cd_table.actions) {
        cd_table = (RrhkMachine){
            .ini_section = CD_INI_SECTION, .console_name = CD_CONSOLE_NAME,
            .words = CD_WORDS, .word_count = CD_WORD_COUNT,
            .table_players = 2, .players = cd_players,
            .actions = cd_actions, .action_count = ACTIONS,
            .up = UP, .down = DOWN, .left = LEFT, .right = RIGHT, .start = START,
            .max_width = rr_cd32_full_width(), .max_height = rr_cd32_full_rows(),
            .frame_seconds = rr_cd32_frame_seconds(),
            .audio_model = RRHK_AUDIO_RING, .audio_rate = RR_AMIGA_AUDIO_RATE, .audio_enable = cd_audio_enable, .audio_channels = 2,
            .reset = cd_reset, .run_frame = cd_run_frame, .pause = cd_pause,
            .pixels = rr_cd32_picture, .visible_width = rr_cd32_width, .visible_height = rr_cd32_rows,
            .raster_height = rr_cd32_lines, .display_width = cd_display_width,
            .audio = cd_audio, .interpreted = rr_cd32_interpreted, .audio_interpreted = cd_audio_interpreted,
            .native_caption = RRHK_CORE_CAPTION,
            .state_path = rr16_state_path, .state_ready = rr16_state_ready, .state_file = rr16_state_file, .resume = true,
            .session_save = rr_cd32_session_save,       /* read only, for « Resume last session »: there is no match yet */
            .save_notice = rr_cd32_save_notice,
            .input_frame = cd_input_frame,
            .settings_loaded = x_settings_loaded, .help_rows = cd_help_rows, .option_rows = x_option_rows, .key_event = cd_key_event,
            .frame_start = cd_frame_start, .finished = x_finished, .event = cd_event,
            .fast_forward = cd_fast_forward, .action_held = x_action_held, .combo_actions = 1u << PAUSE,
            .pad_rows = cd_pad_rows, .pad_row_count = (int)SDL_arraysize(cd_pad_rows), .swap = &x_pad_swap_row,
        };
        rrc_pad_key_table(&cd_table, rrhk_amiga_keys, SDL_arraysize(rrhk_amiga_keys), RRHK_AMIGA_KEY_COLUMNS, KEY1, cd_pad_default);
    }
    return &cd_table;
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
    cd_pad_mode_load();
    cd_port1_load();
    return rrhk_main(cd_machine(), title, 3);
}
