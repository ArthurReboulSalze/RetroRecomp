/* Options, F2 pages, quit/restart combinations and the audio filter: the only
 * file of the kit that includes game_options.h. That header keeps its settings
 * in file-level statics, so a second includer would get a second, separate
 * copy of them. Everything the rest of the shell needs from it is here. */
#ifndef SDL_MAIN_HANDLED
#define SDL_MAIN_HANDLED
#endif
#include "game_options.h"
#include "runtime_feedback.h"
#include "hostkit/hostkit_internal.h"

/* The menu numbers and the combination rows belong to game_options.h; the
 * other files of the kit use these names. A mismatch is a negative array size. */
typedef char rrhk_menu_numbers_follow_game_options[
    (RRHK_MENU_CONTROLS == RR_CONTROLS_MENU && RRHK_MENU_PAGE == RR_GUN_MENU &&
     RRHK_MENU_OPTIONS == RR_OPTIONS_MENU && RRHK_COMBO_ROWS + 1 == RR_COMBO_ROWS && RRHK_COMBO_REWIND == RR_COMBO_REWIND &&
     RRHK_COMBO_L2 == RR_PAD_L2 && RRHK_COMBO_R2 == RR_PAD_R2 && RRHK_COMBO_SHOT == RR_COMBO_SHOT && RRHK_COMBO_FAST == RR_COMBO_FAST && RRHK_COMBO_MAX == RR_COMBO_MAX) ? 1 : -1];

/* The options page holds more rows than the fourteen game_options.h draws at once (1.7.0: the kit's own rows, the shared ones
 * and a machine's): the kit keeps them all here and hands game_options.h a window of fourteen around the selected row, which
 * scrolls. A page of fourteen rows or fewer (every machine of 1.6.9) is handed over whole, as before. Past RRHK_OPTION_ROWS a
 * row is not shown, and stderr says so once. */
#define RRHK_OPTION_ROWS 32
#define RRHK_OPTION_WINDOW ((int)(sizeof ((RrOptionRows *)0)->keys / sizeof ((RrOptionRows *)0)->keys[0]))
/* icons: -1 by key. run: the row changes the run (multiplayer: the host sets it for everyone, the row is faded and its key
 * refused during a match). */
struct RrhkOptionRows { char text[RRHK_OPTION_ROWS][80]; int keys[RRHK_OPTION_ROWS], icons[RRHK_OPTION_ROWS], count;
                        bool run[RRHK_OPTION_ROWS]; };

static void add_row(RrhkOptionRows *rows, int key, const char *text) {
    static bool told;
    if (rows->count >= RRHK_OPTION_ROWS) {
        if (!told) fprintf(stderr, "[host] the options page has more than %d rows: \"%s\" is not shown\n", RRHK_OPTION_ROWS, text);
        told = true;
        return;
    }
    snprintf(rows->text[rows->count], sizeof rows->text[0], "%s", text);
    rows->icons[rows->count] = -1;
    rows->run[rows->count] = false;
    rows->keys[rows->count++] = key;
}
void rrhk_option_row(RrhkOptionRows *rows, int key, const char *format, const char *value) {
    char text[80];
    snprintf(text, sizeof text, rr_tr(format), value);       /* as rr_option_row formats it */
    add_row(rows, key, text);
}
/* 1.7.5: the same row with its own icon (RR_ICON_ROW_*), for a machine's row the kit cannot choose one for by its key. */
void rrhk_option_row_icon(RrhkOptionRows *rows, int key, int icon, const char *format, const char *value) {
    const int before = rows->count;
    rrhk_option_row(rows, key, format, value);
    if (rows->count > before) rows->icons[before] = icon >= 0 && icon < RR_ICON_COUNT ? icon : -1;
}

/* A row that changes the run (a machine's sprite option, its region, its DIP-like switches): the same row, marked. In a
 * multiplayer session the host sets it for everyone (RrhkMachine.session_option): it is faded and its key refused. */
void rrhk_option_row_run(RrhkOptionRows *rows, int key, int icon, const char *format, const char *value) {
    const int before = rows->count;
    rrhk_option_row_icon(rows, key, icon, format, value);
    if (rows->count > before) rows->run[before] = true;
}

static void host_actions_start(void);      /* D44, below */
void rrhk_options_init(const wchar_t *console) {
    /* D36: the game's profile when the shell resolved one (rrhk.ini_file is then that file), else the base file */
    rr_options_init_in(console, rrhk.ini_file, rrhk_base_file(), rrhk_write_ready, rrhk_base_write_ready);
    rr_sound_load(rrhk.audio_volume, rrhk.audio_muted, rrhk.audio_device);
    host_actions_start();
}
/* D36, 3 December 2026: the F2 settings switch reads every option again from the file now in use (rrhk.ini_file), as a start on it
 * would; what game_options.h holds that is not a setting (the menu row, a capture under way, the keys and pads held, focus, the
 * machine's F keys, the host's actions, the renderer) is kept, so the page stays where it was. */
void rrhk_options_reload(const wchar_t *console) {
    static __typeof__(rr_options) kept;
    kept = rr_options;
    rr_options_init_in(console, rrhk.ini_file, rrhk_base_file(), rrhk_write_ready, rrhk_base_write_ready);
    SDL_AtomicSet(&rr_options.audio_epoch, SDL_AtomicGet(&kept.audio_epoch) + 1);
    SDL_AtomicSet(&rr_options.speed_held, SDL_AtomicGet(&kept.speed_held));
    SDL_AtomicSet(&rr_options.device_serial, SDL_AtomicGet(&kept.device_serial));
    memcpy(rr_options.device, kept.device, sizeof rr_options.device);
    rr_options.row = kept.row; rr_options.capture = kept.capture; rr_options.armed = kept.armed;
    memcpy(rr_options.pending_key, kept.pending_key, sizeof rr_options.pending_key);
    rr_options.count = kept.count; rr_options.pending_pad = kept.pending_pad; rr_options.trigger_press = kept.trigger_press;
    rr_options.capture_pad = kept.capture_pad; rr_options.capture_guard = kept.capture_guard; rr_options.capture_from = kept.capture_from;
    memcpy(rr_options.down, kept.down, sizeof rr_options.down);
    memcpy(rr_options.pads, kept.pads, sizeof rr_options.pads);
    rr_options.suppressed = kept.suppressed; rr_options.focused = kept.focused;
    rr_options.fkeys = kept.fkeys; rr_options.fkeys_machine = kept.fkeys_machine;
    memcpy(rr_options.machine, kept.machine, sizeof rr_options.machine);
    rr_options.menu_request = kept.menu_request; rr_options.menu_hold = kept.menu_hold;
    rr_options.menu_wait = kept.menu_wait; rr_options.menu_from = kept.menu_from;
    rr_options.host = kept.host; rr_options.host_player = kept.host_player; rr_options.chat = kept.chat;
    rr_options.move_to = kept.move_to; rr_options.move_gamepad = kept.move_gamepad; rr_options.let_go = kept.let_go;
    rr_options.renderer = kept.renderer;
    rr_sound_load(rrhk.audio_volume, rrhk.audio_muted, rrhk.audio_device);
}
void rrhk_options_keyboard(const char *machine, int count) { rr_options_keyboard(machine, count); }
void rrhk_options_observe(const SDL_Event *event) { rr_options_observe(event); }
bool rrhk_options_host_fkey(int key, SDL_Keymod mod, bool menu) { return rr_options_host_fkey(key, mod, menu); }
bool rrhk_options_event(const SDL_Event *event, int *menu, bool binding_capture) {
    const bool used = rr_options_event(event, menu, binding_capture);
    rrhk_options_notice();
    /* 1.9.0: the Options combination (Guide by default) opens and closes the F2 tiles, as F2 does. */
    if (rr_options.menu_request) { rr_options.menu_request = 0; rrhk_toggle_settings(); }
    return used;
}
/* 1.7.5: a combination refused (another one has it) or a fixed key: game_options.h says why, the kit shows it. */
void rrhk_options_notice(void) {
    if (!rr_options.notice) return;
    rr_options.notice = 0;
    rrhk_notice(rr_options.status, 2200);
}
bool rrhk_options_component(int key, int button) { return rr_options_component(key, button); }
/* D44: the host-side actions of the machine, described to game_options.h: its capture names them and moves a combination from or to them. */
static const char *action_label(int row) { return rrhk.machine->actions[row].name; }
static Uint32 action_pad(int player, int row) { return rrhk_action_pad(player, row); }
static bool action_set(int player, int row, Uint32 pad) { return rrhk_action_set_pad(player, row, pad); }
static RrComboHost combo_host = {0, action_pad, action_label, action_set};
bool rrhk_pad_mask(int p, unsigned *held) {
    *held = 0;
    if (!rr_options.focused || p < 0 || p >= RRHK_MAX_PLAYERS || !rrhk.pads[p]) return false;
    const SDL_JoystickID id = SDL_JoystickInstanceID(SDL_GameControllerGetJoystick(rrhk.pads[p]));
    for (int i = 0; i < 4; ++i) if (rr_options.pads[i].id == id) { *held = rr_options.pads[i].mask; return true; }
    return false;
}
bool rrhk_pad_longer(int p, unsigned pad, unsigned held, bool whole) {
    rr_options.chat = rrhk_session_on;
    return rr_pad_longer(p, pad, held, whole);
}
/* Quit's own combination keeps its buttons from the host-side actions, as before D44; a press row of the same buttons acts alone. */
bool rrhk_pad_taken(int p, unsigned pad) {
    for (int c = 0; c < RR_COMBO_ROWS && p == 0; ++c)
        if ((c == RR_COMBO_QUIT || !rr_combo_info[c].hold_ms) && (Uint32)rr_options.combo[c].pad == pad) return true;
    return false;
}
/* A combination of two buttons or more that acted is no longer the game's: its buttons are kept from the pad word until all of them are
 * up. Nothing is kept back before: no game control waits. One button alone hides nothing (a button the player gave to both does both). */
static Uint32 hidden[RRHK_MAX_PLAYERS];
static void host_actions_start(void) {
    combo_host.count = rrhk.machine->action_count;
    rr_options.host = &combo_host;
    memset(hidden, 0, sizeof hidden);
}
void rrhk_pad_hide(int p, unsigned pad) {
    if (p >= 0 && p < RRHK_MAX_PLAYERS && (pad & (pad - 1))) hidden[p] |= pad;
}
/* A menu closed into the game: whatever that player's pad holds now (the A that loaded a save) is kept from the game until all is up. */
void rrhk_pad_hide_held(int p) {
    SDL_GameController *pad = p >= 0 && p < RRHK_MAX_PLAYERS ? rrhk.pads[p] : NULL;
    if (!pad || !SDL_GameControllerGetAttached(pad)) return;
    for (int b = 0; b < SDL_CONTROLLER_BUTTON_MAX; ++b) if (SDL_GameControllerGetButton(pad, (SDL_GameControllerButton)b)) hidden[p] |= 1u << b;
    if (rr_trigger_step(true, SDL_GameControllerGetAxis(pad, SDL_CONTROLLER_AXIS_TRIGGERLEFT))) hidden[p] |= RR_PAD_L2;
    if (rr_trigger_step(true, SDL_GameControllerGetAxis(pad, SDL_CONTROLLER_AXIS_TRIGGERRIGHT))) hidden[p] |= RR_PAD_R2;
}
/* Another pad, or none, in the player's hands: nothing of the former one's is kept back. */
void rrhk_pad_unhide(int p) { if (p >= 0 && p < RRHK_MAX_PLAYERS) hidden[p] = 0; }
/* As the pad itself says, not as the events told: a window that lost the focus forgets what is held, the player still holds it. */
static bool hidden_down(int p) {
    SDL_GameController *pad = rrhk.pads[p];
    if (!pad || !SDL_GameControllerGetAttached(pad)) return false;
    for (int b = 0; b < SDL_CONTROLLER_BUTTON_MAX; ++b)
        if ((hidden[p] & (1u << b)) && SDL_GameControllerGetButton(pad, (SDL_GameControllerButton)b)) return true;
    return ((hidden[p] & RR_PAD_L2) && rr_trigger_step(true, SDL_GameControllerGetAxis(pad, SDL_CONTROLLER_AXIS_TRIGGERLEFT))) ||
           ((hidden[p] & RR_PAD_R2) && rr_trigger_step(true, SDL_GameControllerGetAxis(pad, SDL_CONTROLLER_AXIS_TRIGGERRIGHT)));
}
void rrhk_combo_hide(int index) {
    if (rr_options.combo[index].held >= 2) rrhk_pad_hide(0, (Uint32)rr_options.combo[index].pad);
}
void rrhk_pad_names(char *out, size_t size, unsigned pad) { rr_pad_names(out, size, pad); }
bool rrhk_combo_busy(void) { return rr_options.capture || rr_options.move_to; }
/* 1.9.0: a pad button (or trigger) of the Options combination that opened or closed the menu: hidden from the game until every
 * button of that combination is released, on every pad. */
bool rrhk_options_hidden(int p, int button) {
    if (!rr_options.menu_hold && !hidden[p]) return false;
    const Uint32 bit = button >= 0 && button < SDL_CONTROLLER_BUTTON_MAX ? 1u << button :
        button == RRHK_PAD_LEFT_TRIGGER ? RR_PAD_L2 : button == RRHK_PAD_RIGHT_TRIGGER ? RR_PAD_R2 : 0;
    Uint32 held = 0;
    for (int i = 0; i < 4; ++i) held |= rr_options.pads[i].mask;
    if (!(held & rr_options.menu_hold)) rr_options.menu_hold = 0;
    if (hidden[p] && !hidden_down(p)) hidden[p] = 0;       /* D44: that player's pad alone */
    return (bit & (rr_options.menu_hold | hidden[p])) != 0;
}
/* The gamepad Quit and Restart combinations are held on player 1's pad only, as the F2 capture takes the selected player's:
 * on an arcade board Start+Coin is any player's normal play, and another player's hold must not restart or quit the game for
 * everyone (docs/HOST_KIT.md, D13). Player 1 without a pad: no gamepad combination (the keyboard ones, Shift+F1 and Esc remain).
 * game_options.h tracks every pad it has seen; for the two checks the kit hides the buttons of the pads that are not player 1's
 * (looked up at each poll, so hot-plug and the Gamepad row of F2 are followed) and gives them back at once. */
static bool player1_only(bool (*check)(int), int menu) {
    rr_options.chat = rrhk_session_on;
    const SDL_JoystickID owner = rrhk.pads[0] ? SDL_JoystickInstanceID(SDL_GameControllerGetJoystick(rrhk.pads[0])) : -1;
    const int count = (int)(sizeof rr_options.pads / sizeof rr_options.pads[0]);
    Uint32 held[sizeof rr_options.pads / sizeof rr_options.pads[0]];
    for (int i = 0; i < count; ++i) {
        held[i] = rr_options.pads[i].mask;
        if (owner < 0 || rr_options.pads[i].id != owner) rr_options.pads[i].mask = 0;
    }
    const bool fired = check(menu);
    for (int i = 0; i < count; ++i) rr_options.pads[i].mask = held[i];
    return fired;
}
/* The row acted: its buttons are kept from the game until they are up (D44). The speed rows say it themselves: a trigger the game has wins. */
static bool acted(int index, bool fired) {
    if (fired) rrhk_combo_hide(index);
    return fired;
}
bool rrhk_options_quit(int menu) { return acted(RR_COMBO_QUIT, player1_only(rr_options_quit, menu)); }
bool rrhk_options_restart(int menu) { return acted(RR_COMBO_RESTART, player1_only(rr_options_restart, menu)); }
bool rrhk_options_quick_save(int menu) { return acted(RR_COMBO_SAVE, player1_only(rr_options_quick_save, menu)); }
bool rrhk_options_quick_load(int menu) { return acted(RR_COMBO_LOAD, player1_only(rr_options_quick_load, menu)); }
bool rrhk_options_autofire(int menu) { return acted(RR_COMBO_FIRE, player1_only(rr_options_autofire, menu)); }
/* Screenshot (D43). On a computer the guest may have the key: with the function keys handed to it or the full typing, only Ctrl+F1 to F12 are ours
 * (rr_options_host_fkey's rule), and no other key with the full typing. */
bool rrhk_options_screenshot(int menu) {
    if (!acted(RR_COMBO_SHOT, player1_only(rr_options_screenshot, menu))) return false;
    const RrCombo *combo = &rr_options.combo[RR_COMBO_SHOT];
    if (combo->held != 1) return true;                       /* a pad's */
    const SDL_Keymod mod = SDL_GetModState();
    const bool typing = rrhk.machine->keyboard_pad && !rrhk.machine->keyboard_pad(), ctrl = (mod & KMOD_CTRL) && !(mod & KMOD_ALT);
    if (combo->key[0] < SDL_SCANCODE_F1 || combo->key[0] > SDL_SCANCODE_F12) return !typing;
    return rr_options_host_fkey(combo->key[0], mod, false) && (!typing || ctrl);
}
/* Issue 8 (3 December 2026): Quick save or Quick load let go before its hold was over, in play: one short notice says to hold longer.
 * Not when the game itself has one of these buttons on player 1's pad: there a short press is the game's. */
void rrhk_options_let_go(bool playing) {
    const int index = rr_options.let_go - 1;
    rr_options.let_go = 0;
    if (!playing || (index != RR_COMBO_SAVE && index != RR_COMBO_LOAD)) return;
    const Uint32 mask = (Uint32)rr_options.combo[index].pad;
    for (int a = 0; a < rrhk.machine->action_count; ++a) {
        const int button = (int)rrhk.buttons[0][a];
        if (button >= 0 && button < SDL_CONTROLLER_BUTTON_MAX && (mask & (1u << button))) return;
    }
    if (((mask & RR_PAD_R2) && rrhk_trigger_bound(0)) || ((mask & RR_PAD_L2) && rrhk_trigger_bound(1))) return;
    for (int b = 0; b < SDL_CONTROLLER_BUTTON_MAX; ++b) if ((mask & (1u << b)) && rrhk_gun_button(0, b)) return;
    rrhk_notice(rr_tr(rr_combo_info[index].hint), 1800);
}
bool rrhk_options_fast_forward(int menu) { return player1_only(rr_options_fast_forward, menu); }
bool rrhk_options_max_speed(int menu) { return player1_only(rr_options_max_speed, menu); }
bool rrhk_options_rewind(int menu) { return player1_only(rr_options_rewind, menu); }
void rrhk_options_audio(void *pcm, unsigned frames, int channels, int floating, int rate) {
    rr_options_audio(pcm, frames, channels, floating, rate);
}
void rrhk_options_audio_reset(void) { rr_options_audio_reset(); }

/* The sound controls of every console (decision D12): volume and mute are applied by rrhk_options_audio to whatever the
 * machine plays, the hold silences the output while the speed is not 100%, the device is the one asked for. */
bool rrhk_sound_toggle_mute(void) { return rr_sound_toggle_mute(); }
bool rrhk_sound_muted(void) { return rr_sound_muted(); }
void rrhk_sound_hold(bool held) { SDL_AtomicSet(&rr_options.speed_held, held ? 1 : 0); }
bool rrhk_audio_held(void) { return SDL_AtomicGet(&rr_options.speed_held) != 0; }
const char *rrhk_audio_device(void) { return rr_sound_device()[0] ? rr_sound_device() : NULL; }
unsigned rrhk_audio_device_serial(void) { return rr_sound_device_serial(); }

/* F2 pages: each player's keyboard then gamepad, the machine's own page, then
 * the options. */
static RrPages settings_pages(void) {
    int pages = 0;
    while (rrhk_machine_page(pages)) ++pages;
    return (RrPages){2 * rrhk.machine->players(), pages};
}
int rrhk_page_at;
/* After the machine's own pages, a mouse game's « Pointer » page (D47) when player 1's pad has a gyro or a touchpad: at most two pages
 * in all (the F2 tiles have two places), so it comes only where the machine has one page at most. */
const RrhkPage *rrhk_machine_page(int index) {
    const RrhkPage *const own[3] = {rrhk.machine->page, rrhk.machine->page2, rrhk.machine->page2 ? NULL : &rrhk_motion_page};
    for (int i = 0; i < 3; ++i)
        if (own[i] && (!own[i]->available || own[i]->available()) && index-- == 0) return own[i];
    return NULL;
}
/* The F2 tiles number their pages as game_options.h does: each player's keyboard and gamepad, the machine's own pages, the options. */
int rrhk_hub_pages_count(void) { return rr_pages_count(settings_pages()); }
int rrhk_hub_pages_goto(int page, int *control) { return rr_pages_goto(settings_pages(), page, control); }

/* The ring that Left/Right, Tab and LB/RB turn, and the dots of the pages' headers (Arthur, 3 December 2026: « Gauche/Droite
 * devrait aussi atteindre ces pages »): every page the machine has, in one order. Each player's keyboard and gamepad, the wheel
 * and pedals (D40) where offered, the machine's own pages (a gun's, DIP switches), the graphics page (D14), then the options. */
enum { RING_CONTROL, RING_WHEEL, RING_MACHINE, RING_GRAPHICS, RING_OPTIONS, RING_MAX = 2 * RRHK_MAX_PLAYERS + 5 };
static int ring(int kind[RING_MAX], int sub[RING_MAX]) {
    int n = 0;
    for (int c = 0; c < 2 * rrhk.machine->players() && n < RING_MAX - 5; ++c) { kind[n] = RING_CONTROL; sub[n++] = c; }
    if (rrhk_wheel_offered()) { kind[n] = RING_WHEEL; sub[n++] = 0; }
    for (int p = 0; rrhk_machine_page(p); ++p) { kind[n] = RING_MACHINE; sub[n++] = p; }
    if (rrhk.machine->gfx_option_count > 0) { kind[n] = RING_GRAPHICS; sub[n++] = 0; }
    kind[n] = RING_OPTIONS; sub[n++] = 0;
    return n;
}
int rrhk_pages_count(void) { int kind[RING_MAX], sub[RING_MAX]; return ring(kind, sub); }
int rrhk_pages_index(void) {
    int kind[RING_MAX], sub[RING_MAX];
    const int n = ring(kind, sub);
    const int want = rrhk.menu == RRHK_MENU_CONTROLS ? RING_CONTROL : rrhk.menu == RRHK_MENU_WHEEL ? RING_WHEEL :
                     rrhk.menu == RRHK_MENU_PAGE ? RING_MACHINE : rrhk.menu == RRHK_MENU_GRAPHICS ? RING_GRAPHICS : RING_OPTIONS;
    const int at = want == RING_CONTROL ? rrhk.player * 2 + (rrhk.gamepad_page ? 1 : 0) : want == RING_MACHINE ? rrhk_page_at : 0;
    for (int i = 0; i < n; ++i) if (kind[i] == want && sub[i] == at) return i;
    for (int i = 0; i < n; ++i) if (kind[i] == want) return i;
    return n - 1;
}
/* The menu of `page` (wrapping both ways), its control page or machine page in `control`; each page opens on its first row. */
int rrhk_pages_goto(int page, int *control) {
    int kind[RING_MAX], sub[RING_MAX];
    const int n = ring(kind, sub);
    page = (page % n + n) % n;
    *control = sub[page];
    rr_options.row = 0; rr_options.status[0] = 0;
    switch (kind[page]) {
    case RING_CONTROL: return RRHK_MENU_CONTROLS;
    case RING_WHEEL: return RRHK_MENU_WHEEL;
    case RING_MACHINE: return RRHK_MENU_PAGE;
    case RING_GRAPHICS: return RRHK_MENU_GRAPHICS;
    default: return RRHK_MENU_OPTIONS;
    }
}
/* Tab / Shift+Tab and LB / RB: the turns of the ring on the pages whose Left and Right change a value (graphics, wheel). */
int rrhk_pages_step_shoulders(const SDL_Event *event) {
    if (event->type == SDL_KEYDOWN && !event->key.repeat && event->key.keysym.scancode == SDL_SCANCODE_TAB)
        return (event->key.keysym.mod & KMOD_SHIFT) ? -1 : 1;
    if (event->type == SDL_CONTROLLERBUTTONDOWN) {
        if (event->cbutton.button == SDL_CONTROLLER_BUTTON_LEFTSHOULDER) return -1;
        if (event->cbutton.button == SDL_CONTROLLER_BUTTON_RIGHTSHOULDER) return 1;
    }
    return 0;
}
bool rrhk_pages_open(int menu) { return rr_pages_open(menu); }
int rrhk_pages_step(const SDL_Event *event) { return rr_pages_step(event); }

/* The icon of an options row (1.7.5), chosen by its key: the kit's rows, the shared ones, a computer's keyboard row. */
int rrhk_option_icon(int key) {
    switch (key) {
    case SDL_SCANCODE_F3: return RR_ICON_ROW_FILTER;
    case SDL_SCANCODE_F4: return RR_ICON_ROW_DISPLAY;
    case SDL_SCANCODE_F6: return RR_ICON_ROW_AUTOFIRE;
    case SDL_SCANCODE_F7: return RR_ICON_ROW_LANGUAGE;
    case SDL_SCANCODE_F12: return RR_ICON_ROW_RECORD;
    case SDL_SCANCODE_M: return RR_ICON_ROW_SOUND;
    case SDL_SCANCODE_GRAVE: return RR_ICON_ROW_MAXSPEED;
    case RRHK_KEY_RUMBLE: return RR_ICON_ROW_RUMBLE;
    case RRHK_KEY_SYNC: return RR_ICON_ROW_SYNC;
    case RRHK_KEY_SCREEN_RATE: return RR_ICON_ROW_DISPLAY;
    case RRHK_KEY_START_HELP: return RR_ICON_ROW_REMINDER;
    case RRHK_KEY_PROFILE: return RR_ICON_ROW_SLIDERS;
    case RRHK_KEY_REWIND: return RR_ICON_ROW_RESTART;
    case RRHK_KEY_TURN_BADGE: return RR_ICON_ROW_GAMEPAD;
    case RR_ROW_AUDIO: return RR_ICON_ROW_WAVE;
    case RR_ROW_FKEYS: return RR_ICON_ROW_FKEY;
    case RR_ROW_VOLUME: return RR_ICON_ROW_VOLUME;
    case RR_ROW_DEVICE: return RR_ICON_ROW_HEADPHONES;
    case RRHK_ROW_KEYBOARD: return RR_ICON_ROW_KEYBOARD;
    default: return RR_ICON_ROW_GENERIC;     /* a machine's own row (F5, F11): HOST_KIT.md D20 lists them */
    }
}

/* Option rows run their function keys exactly as the shortcuts do. */
static RrhkOptionRows option_rows(void) {
    const RrhkMachine *m = rrhk.machine;
    RrhkOptionRows d; d.count = 0;
    /* D36, 3 December 2026 (Arthur): first, which settings this game uses; not in a session, which never reads a profile */
    if (rrhk_profile_switch_offered())
        rrhk_option_row_icon(&d, RRHK_KEY_PROFILE, RR_ICON_ROW_SLIDERS, "Settings: %s", rr_tr(rrhk_profile_switch_on() ? "This game" : "Shared"));
    /* 1.7.6: on a machine with a graphics page (D14), F3 opens that page (the filter is one of its rows): the row says so */
    if (m->gfx_option_count > 0) rrhk_option_row_icon(&d, SDL_SCANCODE_F3, RR_ICON_ROW_GRAPHICS, "%s", rr_tr("F3 Graphics"));
    else rrhk_option_row(&d, SDL_SCANCODE_F3, "F3 Filter: %s", rr_option_filter_name(rrhk.filter));
    /* D35: the looks' styles, kept per machine: the CRT's (on the graphics page where there is one), and a handheld's LCD */
    if (m->gfx_option_count <= 0) rrhk_option_row_icon(&d, RRHK_KEY_CRT_STYLE, RR_ICON_ROW_FILTER, "CRT style: %s", rrhk_crt_style_name(rrhk.crt_style));
    if (m->lcd_screen) rrhk_option_row_icon(&d, RRHK_KEY_LCD_STYLE, RR_ICON_ROW_FILTER, "LCD style: %s", rrhk_lcd_style_name(rrhk.lcd_style));
    rrhk_option_row(&d, SDL_SCANCODE_F4, "F4 Display: %s", rr_option_mode_name(rrhk.fullscreen));
    /* D54 (Arthur, 6 December 2026): in full screen, the desktop's rate or the game's (a changed mode); one choice for this PC */
    rrhk_option_row(&d, RRHK_KEY_SCREEN_RATE, "Screen refresh: %s", rrhk_refresh_value());
    /* 1.7.6: on a machine whose games may draw a widescreen picture, this game's screen format */
    if (m->widescreen) rrhk_option_row_icon(&d, RRHK_KEY_WIDESCREEN, RR_ICON_ROW_WIDESCREEN, "Screen format: %s", rrhk.widescreen ? "16:9" : "4:3");
    {   /* 1.7.7 (D30): Sync to display, kept for this machine */
        char value[48];
        rrhk_sync_value(value, sizeof value);
        rrhk_option_row(&d, RRHK_KEY_SYNC, "Sync to display: %s", value);
    }
    if (m->option_rows) m->option_rows(0, &d);
    rrhk_option_row(&d, SDL_SCANCODE_F6, "F6 Autofire: %s", rr_tr(rrhk.autofire ? "ON" : "OFF"));
    rrhk_option_row(&d, SDL_SCANCODE_F7, "F7 Language: %s", rr_language_name(rrhk.language));
    if (m->option_rows) m->option_rows(1, &d);
    /* The shared Vibration row, on a machine that vibrates (1.7.0): [Manettes] rumble. */
    if (m->rumble) rrhk_option_row(&d, RRHK_KEY_RUMBLE, "Vibration: %s", rr_tr(rrhk.rumble ? "ON" : "OFF"));
    /* D38: this game's last session, written when it closes and loaded when it starts; absent where the machine does not offer
     * it, in a match and in the converter's own runs. */
    if (rrhk_resume_offered()) rrhk_option_row_icon(&d, RRHK_KEY_RESUME, RR_ICON_ROW_SAVE, "Resume last session: %s", rr_tr(rrhk_resume_on() ? "ON" : "OFF"));
    /* D53: Rewind, where the machine proved it (never in a match, nor in the converter's runs): Off, 30 s, 1 min */
    if (rrhk_rewind_offered()) rrhk_option_row_icon(&d, RRHK_KEY_REWIND, RR_ICON_ROW_RESTART, "Rewind: %s", rrhk_rewind_value());
    rrhk_option_row(&d, SDL_SCANCODE_F12, "%s", rr_tr(rr_feedback_label()));
    RrOptionRows shared; shared.count = 0;
    rr_option_shared_rows(&shared);
    for (int i = 0; i < shared.count; ++i) add_row(&d, shared.keys[i], shared.text[i]);
    /* 1.7.4: the plates of the first seconds (F1, F2, Esc, the gamepad's combinations, a computer's keyboard) may be turned off. */
    rrhk_option_row(&d, RRHK_KEY_START_HELP, "Start-up reminders: %s", rr_tr(rrhk_start_help() ? "ON" : "OFF"));
    /* 1.9.0: in a session, the plate that names who holds the controls in turns may be hidden ([Interface] turn_badge). */
    if (rrhk_session_active()) rrhk_option_row(&d, RRHK_KEY_TURN_BADGE, "Turn badge: %s", rr_tr(rrhk_turn_badge() ? "ON" : "OFF"));
    rrhk_option_row(&d, SDL_SCANCODE_GRAVE, "` Max speed: %s", rr_tr(rrhk.max_speed ? "ON" : "OFF"));
    if (d.count && d.keys[d.count - 1] == SDL_SCANCODE_GRAVE) d.run[d.count - 1] = true;   /* the pace is the session's */
    /* 1.9.0: quitting is the F2 menu's last tile (the one "Quit? No / Yes"), no longer a row of this page (1.7.6 to 1.8.0). */
    return d;
}

bool rrhk_option_key_run(int key) {
    if (!key) return false;
    RrhkOptionRows all = option_rows();
    for (int i = 0; i < all.count; ++i) if (all.keys[i] == key && all.run[i]) return true;
    return false;
}

/* The rows game_options.h is handed: all of them up to its fourteen, else the window that starts at `first`. */
static RrOptionRows option_window(const RrhkOptionRows *all, int first) {
    RrOptionRows d;
    d.count = SDL_min(all->count - first, RRHK_OPTION_WINDOW);
    for (int i = 0; i < d.count; ++i) {
        memcpy(d.text[i], all->text[first + i], sizeof d.text[i]);
        d.keys[i] = all->keys[first + i];
        d.icons[i] = all->icons[first + i] >= 0 ? all->icons[first + i] : rrhk_option_icon(d.keys[i]);
    }
    return d;
}
/* Past fourteen rows rr_options.row is the row of the whole list; the window follows it, moving only when it would leave. */
static int option_first;
int rrhk_option_scroll(void) {
    RrhkOptionRows all = option_rows();
    if (all.count <= RRHK_OPTION_WINDOW) return option_first = 0;
    if (rr_options.row < 0 || rr_options.row >= all.count) rr_options.row = 0;
    if (rr_options.row < option_first) option_first = rr_options.row;
    if (rr_options.row >= option_first + RRHK_OPTION_WINDOW) option_first = rr_options.row - RRHK_OPTION_WINDOW + 1;
    if (option_first > all.count - RRHK_OPTION_WINDOW) option_first = all.count - RRHK_OPTION_WINDOW;
    return option_first;
}
int rrhk_option_selected(void) { return rr_options.row; }
int rrhk_option_page_event(const SDL_Event *event) {
    RrhkOptionRows all = option_rows();
    if (all.count <= RRHK_OPTION_WINDOW) {
        RrOptionRows d = option_window(&all, 0);
        return rr_option_page_event(event, &d);
    }
    /* Up and Down move over the whole list (as rr_option_page_event does over its rows); the rest acts in the window. */
    const int key = event->type == SDL_KEYDOWN && !event->key.repeat ? event->key.keysym.scancode : 0;
    const int button = event->type == SDL_CONTROLLERBUTTONDOWN ? event->cbutton.button : -1;
    if (rr_options.row < 0 || rr_options.row >= all.count) rr_options.row = 0;
    if (key == SDL_SCANCODE_UP || button == SDL_CONTROLLER_BUTTON_DPAD_UP) { rr_options.row = (rr_options.row + all.count - 1) % all.count; return -1; }
    if (key == SDL_SCANCODE_DOWN || button == SDL_CONTROLLER_BUTTON_DPAD_DOWN) { rr_options.row = (rr_options.row + 1) % all.count; return -1; }
    const int first = rrhk_option_scroll();
    RrOptionRows d = option_window(&all, first);
    rr_options.row -= first;
    const int chosen = rr_option_page_event(event, &d);
    rr_options.row += first;
    return chosen;
}
/* Multiplayer: the rows the host sets are drawn faded on a guest (the panel's colour over them, the selected one included):
 * they show the host's value. The host changes them (session ABI 9: the match then starts again for everyone with the new
 * value); only the pace (` Max speed) stays the session's, faded on every seat. */
static void fade_run_rows(SDL_Renderer *renderer, const RrhkOptionRows *all, int first, int count) {
    if (!rrhk_session_on) return;
    int x, y, unit; rr_menu_layout(renderer, &x, &y, &unit);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    for (int i = 0; i < count; ++i)
        if (all->run[first + i] && (rrhk_session_guest() || all->keys[first + i] == SDL_SCANCODE_GRAVE)) rr_menu_box(renderer, x, y, unit, 12, RR_MENU_FIRST_LINE + i * RR_MENU_LINE, 232, RR_MENU_LINE,
                                             RR_MENU_PANEL_RGB, 160);
}
void rrhk_option_page_draw(SDL_Renderer *renderer) {
    RrhkOptionRows all = option_rows();
    if (all.count <= RRHK_OPTION_WINDOW) {
        RrOptionRows d = option_window(&all, 0);
        rr_option_page_draw(renderer, &d, rrhk_pages_index(), rrhk_pages_count());
        fade_run_rows(renderer, &all, 0, d.count);
        return;
    }
    const int first = rrhk_option_scroll();
    RrOptionRows d = option_window(&all, first);
    rr_options.row -= first;
    rr_option_page_draw(renderer, &d, rrhk_pages_index(), rrhk_pages_count());
    rr_options.row += first;
    fade_run_rows(renderer, &all, first, d.count);
    /* ^ and v at the right edge: more rows above or below, as on the control pages */
    int x, y, unit; rr_menu_layout(renderer, &x, &y, &unit);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    if (first > 0) rr_menu_text(renderer, x, y, unit, 246, RR_MENU_FIRST_LINE, "^", RR_MENU_HINT);
    if (first + d.count < all.count)
        rr_menu_text(renderer, x, y, unit, 246, RR_MENU_FIRST_LINE + (d.count - 1) * RR_MENU_LINE, "v", RR_MENU_HINT);
    rr_menu_end(renderer);
}

/* A gamepad combination is captured from the selected player's own pad, like a button binding (divergence 3): a
 * player without a pad waits, and the page says so (rrhk_menu_draw). */
void rrhk_combo_start(int index, bool gamepad) {
    rr_options.host_player = rrhk.player;
    rr_combo_start(index, gamepad);
    rrhk_options_notice();
    if (!gamepad) return;
    SDL_GameController *pad = rrhk.pads[rrhk.player];
    rr_options.capture_guard = 1;
    rr_options.capture_from = pad ? SDL_JoystickInstanceID(SDL_GameControllerGetJoystick(pad)) : -1;
}
void rrhk_action_combo_start(int action) { rrhk_combo_start(RR_COMBO_HOST + action, true); }
unsigned rrhk_combo_buttons(void) {
    unsigned used = 0;
    for (int c = 0; c < RR_COMBO_ROWS; ++c) used |= (unsigned)rr_options.combo[c].pad;
    return used;
}
bool rrhk_action_combo_here(int action) { return rrhk_combo_capturing(RR_COMBO_HOST + action, true); }
bool rrhk_combo_capturing_pad(void) { return rr_options.capture && rr_options.capture % 2 == 0; }
bool rrhk_combo_capturing(int index, bool gamepad) { return rr_options.capture == rr_combo_id(index, gamepad); }
bool rrhk_combo_set(int index, bool gamepad) { return rr_combo_set(index, gamepad); }
/* 1.7.5: the one trigger reading (game_options.h), for the shell's own (game rows, speed controls). */
bool rrhk_trigger_step(bool down, int value) { return rr_trigger_step(down, value); }
unsigned rrhk_combo_triggers(int index) {
    const Uint32 pad = (Uint32)rr_options.combo[index].pad;
    return ((pad & RR_PAD_R2) ? 1u : 0u) | ((pad & RR_PAD_L2) ? 2u : 0u);
}
void rrhk_combo_clear(int index, bool gamepad) { rr_combo_clear(index, gamepad); }
/* 1.7.6: the combination's row has the page's own footer (Enter, Delete): not a fixed key, no capture under way. */
bool rrhk_combo_plain(int index, bool gamepad) { return !rr_options.capture && !rr_options.move_to && !rr_combo_fixed(index, gamepad); }
bool rrhk_combo_moving(void) { return rr_options.move_to != 0; }      /* « move it here? » waits for its answer */
/* 1.7.6: Restore defaults on player 1's page: every combination of that page as a first start gives it (no keys; the pad's
 * defaults), written as such. */
void rrhk_combo_restore(bool gamepad) {
    for (int c = 0; c < RR_COMBO_ROWS; ++c) {
        if (rr_combo_fixed(c, gamepad)) continue;
        if (c == RR_COMBO_REWIND && !rrhk_rewind_offered()) continue;     /* D53: no rewind_pad written where it is not offered */
        RrCombo *combo = &rr_options.combo[c];
        if (!gamepad) {
            const wchar_t *const *entries = rr_combo_info[c].keys;
            if (rr_options_store(entries[0], rr_combo_info[c].key_default) && rr_options_store(entries[1], 0) && rr_options_store(entries[2], 0)) {
                memset(combo->key, 0, sizeof combo->key);
                combo->key[0] = rr_combo_info[c].key_default;
            }
        } else if (rr_options_store(rr_combo_info[c].pad, (int)rr_combo_info[c].pad_default)) combo->pad = (int)rr_combo_info[c].pad_default;
    }
    rr_options.status[0] = 0;
}
void rrhk_combo_value(char *out, size_t size, int index, bool gamepad) { rr_combo_value(out, size, index, gamepad); }
const char *rrhk_combo_label(int index) { return rr_combo_label(index); }
const char *rrhk_combo_hint(int index, bool gamepad) { return rr_combo_hint(index, gamepad); }
const char *rrhk_filter_name(int filter) { return rr_option_filter_name(filter); }
/* D35: the stored ids (scanlines.h): CRT 0 soft, 1 sharp, 2 arcade, 3 light; LCD 0 real screen, 1 grid */
const char *rrhk_crt_style_name(int style) {
    static const char *const names[RR_CRT_STYLES] = {"Soft", "Sharp", "Arcade", "Light"};
    return rr_tr(names[style >= 0 && style < RR_CRT_STYLES ? style : 0]);
}
const char *rrhk_crt_picture_name(int picture) {
    static const char *const names[RRHK_CRT_PICTURES] = {"Internal resolution", "Console resolution"};
    return rr_tr(names[picture >= 0 && picture < RRHK_CRT_PICTURES ? picture : 0]);
}
const char *rrhk_lcd_style_name(int style) {
    static const char *const names[RR_LCD_STYLES] = {"Real screen", "Grid"};
    return rr_tr(names[style >= 0 && style < RR_LCD_STYLES ? style : 0]);
}
const char *rrhk_display_name(int mode) { return rr_option_mode_name(mode); }
void rrhk_menu_page_header(const RrhkMenuCtx *ctx, const char *title) {
    rr_menu_page_header(ctx->renderer, ctx->ox, ctx->oy, ctx->unit, title, rrhk_pages_index(), rrhk_pages_count());
}
