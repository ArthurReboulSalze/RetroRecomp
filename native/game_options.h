/* Shared host-only options for all seven consoles. Settings stay in datas;
 * chord observation never writes during gameplay or bypasses normal shutdown. */
#ifndef RR_GAME_OPTIONS_H
#define RR_GAME_OPTIONS_H
#include <SDL.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include "platform_io.h"
#include "hostkit/hostkit_home.h"
#include "retro_menu.h"
#include "display_settings.h"
#include "retro_keyboard.h"
#include "audio_filter.h"
#define RR_OPTIONS_MENU 5
/* F2 gathers every setting on pages: the console's control pages (with the
 * quit and restart combinations), the gun page of gun games, then the
 * options. Left/Right, Tab, LB/RB or the D-pad turn pages. */
#define RR_CONTROLS_MENU 2
#define RR_GUN_MENU 4
typedef struct { int controls, gun; } RrPages;
/* Controller defaults: hold Start+Select (Back) half a second to restart the
 * console, L3+R3 half a second to quit. Both can be changed or cleared. */
#define RR_OPTIONS_RESTART_PAD ((1u << SDL_CONTROLLER_BUTTON_START) | (1u << SDL_CONTROLLER_BUTTON_BACK))
#define RR_OPTIONS_QUIT_PAD ((1u << SDL_CONTROLLER_BUTTON_LEFTSTICK) | (1u << SDL_CONTROLLER_BUTTON_RIGHTSTICK))
/* 1.9.0: the pad's Options action, the Guide button by default: it opens and closes the F2 menu of tiles, as F2 does. */
#define RR_OPTIONS_MENU_PAD (1u << SDL_CONTROLLER_BUTTON_GUIDE)
/* R3 + Select (Back): the multiplayer chat's own chord (a session only), which no Options combination may overlap. */
#define RR_CHAT_PAD ((1u << SDL_CONTROLLER_BUTTON_RIGHTSTICK) | (1u << SDL_CONTROLLER_BUTTON_BACK))
/* The host's combinations, one table (1.7.5): Quit and Restart (keys or buttons), Quick save and Quick load (buttons only, F8 and
 * F9 stay their keys; unassigned by default, so that no game saves or loads by accident). Each fires after its hold: Quit while
 * it is held, the others once per hold. The quick ones' holds are the owner's choice (14 November 2026): a stray save destroys
 * the one quick slot as surely as a stray load, so both need a hold, and the load the longer one. Arthur, 15 December 2026: the
 * holds are shorter (Quit, Restart and Quick load 0.5 s, Quick save 0.25 s) and they are the pad's only: a keyboard combination
 * acts at its press (« surtout pas » a hold on the keyboard). */
/* A trigger read as a button (L2, R2), the one reading of the kit: pressed past the stick threshold of decision D1, released
 * only under half of it, so that a half-pulled trigger does not flicker (1.7.5). In a combination mask the two triggers are
 * bits 24 and 25, past SDL's buttons; these numbers are kept in the preferences and never change. */
#define RR_TRIGGER_PRESS 16000
#define RR_TRIGGER_RELEASE 8000
static inline bool rr_trigger_step(bool down, int value) {return down ? value >= RR_TRIGGER_RELEASE : value > RR_TRIGGER_PRESS;}
#define RR_PAD_L2 (1u << 24)
#define RR_PAD_R2 (1u << 25)
#define RR_PAD_MASK (((1u << SDL_CONTROLLER_BUTTON_MAX) - 1u) | RR_PAD_L2 | RR_PAD_R2)
/* 1.7.6: Fast forward (held) and Max speed (a press toggles it) join the table, on the triggers by default as the speed
 * controls of decision D12 always were (R2 and L2), Tab and ` fixed on the keyboard; the player may move or clear them, so that
 * L2 and R2 are free for the game. */
/* 1.9.0: Options, last (the stored entries and the capture ids of the others do not move): a press of its buttons opens the F2
 * tiles, F2 itself on the keyboard. It replaces the Guide button's fixed opening of the options page. */
#define RR_COMBO_ROWS 15
enum { RR_COMBO_QUIT, RR_COMBO_RESTART, RR_COMBO_SAVE, RR_COMBO_LOAD, RR_COMBO_FAST, RR_COMBO_MAX, RR_COMBO_OPTIONS,
       RR_COMBO_SHOT,        /* Screenshot (issue 7), after Options: a press; F10 unless the player moved it, no pad button by default */
       RR_COMBO_FIRE,        /* Autofire on/off (D44): a press, F6 on the keyboard, no pad button by default */
       RR_COMBO_REWIND,      /* Rewind (D53, 6 December 2026): held, Backspace on the keyboard, no pad button by default; shown only
                             * where the kit offers it (rrhk_rewind_offered) */
       RR_COMBO_LOOK,        /* Arthur, 15 December 2026: what F3 does (the next look), on the pad: a press (he walks several looks in a row) */
       RR_COMBO_MODE,        /* and F4 (the next display mode), held a quarter of a second; no pad button by default, F3 and F4 fixed on the keyboard */
       RR_COMBO_FRAME,       /* D68: « Frame on this screen » at once, held a quarter of a second; no pad button by default, Ctrl+F4 on the keyboard */
       RR_COMBO_BACK,       /* Arthur, 16 December 2026: the previous look, F3's list the other way round: a press, Shift+F3 on the keyboard */
       RR_COMBO_SWAP };      /* Arthur, 30 December 2026: a press, the machine's own (the pad as the joystick or the mouse, the C64's two ports): Ctrl+Alt+J on the
                             * keyboard, no pad button by default; named by the host, and shown only where it says so (swap_label) */
/* D44: the host's own actions outside this table (Pause/Menu, Change disc, the keypad...), one set per player, take combinations too.
 * The host describes them; RR_COMBO_HOST + row names one where a row of this table is named (RR_COMBO_ROWS is the chat). */
#define RR_COMBO_HOST (RR_COMBO_ROWS + 1)
typedef struct {
    int count;
    Uint32 (*pad)(int player, int row);                  /* its buttons, 0: none, or no such action */
    const char *(*label)(int row);                       /* English, for rr_tr */
    bool (*set)(int player, int row, Uint32 pad);        /* keeps it; 0 clears it; false: it could not be written */
    bool (*keys_taken)(const int keys[3]);               /* the game has one of these keys: no keyboard Quit or Restart on them; NULL: never */
    /* 16 December 2026, the keyboard keys of the other rows: a fixed row's keys as they act on this machine (« Ctrl+Tab », keys_fixed);
     * the game control (of any player) whose key they are, -1: none; and that control's key taken away (the move). */
    void (*fixed_keys)(int row, char *out, size_t size);
    int (*key_control)(const int keys[3]);
    const char *(*control_label)(int control);
    bool (*control_free)(int control);
    bool (*chord_taken)(int row, const int keys[3]);     /* the machine's own keyboard shortcuts have these keys: no row on them; NULL: never */
} RrComboHost;
/* A game control named as the one that has a key a hotkey wants (rr_combo_used_by): RR_COMBO_CONTROL + its number. */
#define RR_COMBO_CONTROL 1000
#define RR_COMBO_CONTROLS_MAX 64      /* the most controls the move may free, a bound for its loop */
#define RR_COMBO_HOLD_MS 500     /* Quit, Restart */
#define RR_COMBO_SAVE_MS 250
#define RR_COMBO_LOAD_MS 500
#define RR_COMBO_VIEW_MS 250     /* the display mode (F4); the look (F3) is a press */
#define RR_COMBO_BRUSH_MS 60     /* a shorter press is a brush, not a hold let go too soon */
#define RR_FOCUS_QUIET_MS 300    /* after the window comes back, no keyboard Quit or Restart (second review of 15 December 2026) */
/* blocked: a longer combination around this one was held whole, this one does nothing until it is let go (D44); waiting: a press inside a
 * longer combination, which acts when it is let go. */
/* late: a held row inside a longer combination of the pad, which acts when it is let go (held its time) or after the longer row's hold
 * (review of 15 December 2026, 3). */
typedef struct { int key[3], pad, held, fired, blocked, waiting, late; Uint64 hold; } RrCombo;
static const struct {
    const wchar_t *keys[3];      /* the keyboard entries; NULL: the row's key is fixed (fixed_key) */
    const wchar_t *pad;          /* the gamepad entry */
    unsigned pad_default;        /* a missing gamepad entry; a stored 0 is an explicitly cleared one */
    SDL_Scancode fixed_key;
    Uint64 hold_ms;              /* the pad's hold; a keyboard combination never waits (Arthur, 15 December 2026) */
    const char *label, *hint, *fixed_hint;
    SDL_Scancode key_default;    /* the key of a row that can be moved, when its entries are missing (a stored 0: cleared) */
    const char *key_hint;        /* the keyboard page's hint of a row whose keys can be moved, NULL: hint */
    SDL_Scancode key_with;       /* a modifier held with key_default by default (Previous look: Shift+F3), 0: none */
} rr_combo_info[RR_COMBO_ROWS] = {
    {{L"quit_key0", L"quit_key1", L"quit_key2"}, L"quit_pad", RR_OPTIONS_QUIT_PAD, SDL_SCANCODE_UNKNOWN, RR_COMBO_HOLD_MS,
     "Quit", "Hold 0.5 s: quit", NULL, SDL_SCANCODE_UNKNOWN, "Press: quit"},
    {{L"restart_key0", L"restart_key1", L"restart_key2"}, L"restart_pad", RR_OPTIONS_RESTART_PAD, SDL_SCANCODE_UNKNOWN, RR_COMBO_HOLD_MS,
     "Restart", "Hold 0.5 s: restart", NULL, SDL_SCANCODE_UNKNOWN, "Press: restart"},
    /* Arthur, 16 December 2026: every row's keyboard keys can be moved too; a save without them keeps today's keys (fixed_key: the key the
     * kit's own handling knows the row by, rrhk_hotkey) */
    {{L"quick_save_key0", L"quick_save_key1", L"quick_save_key2"}, L"quick_save_pad", 0, SDL_SCANCODE_F8, RR_COMBO_SAVE_MS, "Quick save",
     "Hold 0.25 s: quick save", NULL, SDL_SCANCODE_F8, "Press: quick save"},
    {{L"quick_load_key0", L"quick_load_key1", L"quick_load_key2"}, L"quick_load_pad", 0, SDL_SCANCODE_F9, RR_COMBO_LOAD_MS, "Quick load",
     "Hold 0.5 s: quick load", NULL, SDL_SCANCODE_F9, "Press: quick load"},
    {{L"fast_forward_key0", L"fast_forward_key1", L"fast_forward_key2"}, L"fast_forward_pad", RR_PAD_R2, SDL_SCANCODE_TAB, 0,
     "Fast forward", "Hold: fast forward", NULL, SDL_SCANCODE_TAB},
    {{L"max_speed_key0", L"max_speed_key1", L"max_speed_key2"}, L"max_speed_pad", RR_PAD_L2, SDL_SCANCODE_GRAVE, 0, "Max speed",
     "Press: maximum speed on/off", NULL, SDL_SCANCODE_GRAVE},
    {{L"options_key0", L"options_key1", L"options_key2"}, L"options_pad", RR_OPTIONS_MENU_PAD, SDL_SCANCODE_F2, 0, "Options",
     "Press: open the menu", NULL, SDL_SCANCODE_F2},
    {{L"screenshot_key0", L"screenshot_key1", L"screenshot_key2"}, L"screenshot_pad", 0, SDL_SCANCODE_UNKNOWN, 0, "Screenshot",
     "Press: screenshot", NULL, SDL_SCANCODE_F10},
    {{L"autofire_key0", L"autofire_key1", L"autofire_key2"}, L"autofire_pad", 0, SDL_SCANCODE_F6, 0, "Autofire", "Press: autofire on/off",
     NULL, SDL_SCANCODE_F6},
    {{L"rewind_key0", L"rewind_key1", L"rewind_key2"}, L"rewind_pad", 0, SDL_SCANCODE_BACKSPACE, 0, "Rewind", "Hold: rewind", NULL,
     SDL_SCANCODE_BACKSPACE},
    {{L"look_key0", L"look_key1", L"look_key2"}, L"look_pad", 0, SDL_SCANCODE_F3, 0, "Picture", "Press: next look", NULL, SDL_SCANCODE_F3},
    {{L"display_key0", L"display_key1", L"display_key2"}, L"display_pad", 0, SDL_SCANCODE_F4, RR_COMBO_VIEW_MS, "Display",
     "Hold 0.25 s: next display mode", NULL, SDL_SCANCODE_F4, "Press: next display mode"},
    /* Frame's keys by default are the machine's (Ctrl+F4, Ctrl+Shift+F4 or Ctrl+Alt+C, D68): the host gives them (rr_options_key_default) */
    {{L"frame_key0", L"frame_key1", L"frame_key2"}, L"frame_pad", 0, SDL_SCANCODE_F4, RR_COMBO_VIEW_MS, "Frame",
     "Hold 0.25 s: frame the picture", NULL, SDL_SCANCODE_UNKNOWN, "Press: frame the picture"},
    {{L"look_back_key0", L"look_back_key1", L"look_back_key2"}, L"look_back_pad", 0, SDL_SCANCODE_F3, 0, "Previous look",
     "Press: previous look", NULL, SDL_SCANCODE_F3, NULL, SDL_SCANCODE_LSHIFT},
    /* its name, its hint and its keys by default are the host's (rr_options.swap_label, rr_options_key_default): nothing where it is not offered */
    {{L"swap_key0", L"swap_key1", L"swap_key2"}, L"swap_pad", 0, SDL_SCANCODE_UNKNOWN, 0, "", "", NULL, SDL_SCANCODE_UNKNOWN}};
/* The hold a combination needs from who holds it (rr_combo_source: 1 the keyboard): never on the keyboard. */
static Uint64 rr_combo_hold_ms(int index, int source) {return source == 1 ? 0 : rr_combo_info[index].hold_ms;}
static struct {
    /* file: where the options are read and written, the machine's datas/Retro-Recomp.ini or the game's profile (docs/HOST_KIT.md
     * D36); base: always datas/Retro-Recomp.ini, which keeps the base-only audio_device. Without a profile they are the same. */
    wchar_t file[32768], dir[32768], section[64], base[32768];
    /* The host kit's write-ready steps (rrhk_write_ready, rrhk_base_write_ready): every write asks first, so that a profile
     * deleted during play is not created again with one key. NULL (the self-tests): the folder is created, as before. */
    bool (*ready)(void), (*base_ready)(void);
    SDL_atomic_t audio_mode;
    SDL_atomic_t audio_epoch;
    /* Sound controls of every console (docs/HOST_KIT.md, decision D12): the volume in percent (0..200), the mute, the
     * speed hold (the speed is not 100%: the sound is dropped by the producers and silent here) and the output device
     * asked for ("" is the system default). The device name is written by the main thread only; the serial moves when
     * it changes. The three numbers are read by the audio callback. */
    SDL_atomic_t volume, muted, speed_held, device_serial;
    char device[256];
    RrCombo combo[RR_COMBO_ROWS];
    int row, capture, armed, pending_key[3], count;
    Uint32 pending_pad, trigger_press;     /* trigger_press: the trigger bit the event being observed has just pressed */
    SDL_JoystickID capture_pad;
    /* When set by the host, a gamepad combination is captured from this pad only (the selected player's, as the
     * button bindings are: docs/HOST_KIT.md, divergence 3); rr_combo_start clears it, so other hosts take any pad. */
    Uint8 capture_guard;
    SDL_JoystickID capture_from;
    Uint8 down[SDL_NUM_SCANCODES];
    struct { SDL_JoystickID id; Uint32 mask; } pads[4];
    int suppressed, focused;
    int fkeys, fkeys_machine;
    char machine[16];
    char status[100];
    int notice;      /* 1.7.5: the status says why a binding was not taken; the host shows it (the control pages draw no status) */
    int menu_request;   /* 1.9.0: the Options combination was pressed: the host opens or closes its F2 tiles */
    Uint32 menu_hold;   /* 1.9.0: its buttons, hidden from the game until every one of them is released */
    int menu_wait;      /* D44: the Options combination is inside a longer one: it waits for its release, on the pad menu_from */
    SDL_JoystickID menu_from;
    const RrComboHost *host;      /* D44: the host's own actions; NULL: none */
    int host_player;              /* the player whose actions the F2 capture looks at; the table is player 1's */
    bool chat;                    /* a multiplayer session: R3 + Select is the chat's, a longer combination around R3 or Select */
    /* A capture another row holds (a player's request, issue 6): 1 + the row that asks for it while the question « move it here? »
     * waits for its answer (0: none), and whether it is the gamepad's. The captured keys or buttons stay in pending_key, pending_pad. */
    int move_to;
    bool move_gamepad;
    int let_go;         /* 1 + the row whose combination was let go before its hold was over (issue 8); the host reads it and clears it */
    /* Keyboard Quit and Restart (second review of 15 December 2026): they act on the KEYDOWN that completes them, never polled; not in
     * the RR_FOCUS_QUIET_MS after the window comes back (SDL forgot what was held: a key still down comes again as a new press), nor
     * while the computer has the keyboard (keyboard_guest, set by the host). */
    int keyed;          /* 1 + the row (Quit or Restart) pressed on the keyboard, for this frame's polls; 0: none */
    Uint64 focus_at;
    bool keyboard_guest;
    char frame_key[48];     /* D68: the keyboard's Frame on this machine, as the host names it (« Ctrl+F4 » when it says none) */
    int key_default[RR_COMBO_ROWS][3];      /* each row's keyboard keys when its entries are missing (Frame's: the host's) */
    /* Arthur, 16 December 2026: the player moves the hotkeys' keyboard keys on the consoles and the handhelds only. A computer (its
     * keyboard is the guest's) and an arcade board keep them fixed, their entries unread: only Quit, Restart and Screenshot, as before. */
    bool keys_fixed;
    const char *swap_label, *swap_hint;      /* RR_COMBO_SWAP on this machine (English, for rr_tr); NULL: not offered */
    bool old_keys;      /* a saved keyboard Quit or Restart without Ctrl or Alt (1.15.0's) was put aside at start: said once at the next event */
    SDL_Renderer *renderer;
} rr_options;
static RrAudioFilter rr_options_dsp;
static int rr_options_audio_epoch;
#define RR_HOST_AUDIO_FILTER rr_options_audio
#define RR_HOST_AUDIO_RESET rr_options_audio_reset

/* One key or a combination (up to three keys), acting at its press (15 December 2026; a hold
 * guarded it until then). Duplicates and out-of-range entries are ignored. Once the first entry is there, the stored keys are the row's
 * whole: none of its defaults is left in a slot (review of 16 December 2026, B1: Previous look moved to K came back as K + F3); without
 * it, `out` keeps what it has (the defaults, rr_options_key_fallback). */
static void rr_options_load_keys(const wchar_t *const entries[3], int out[3]) {
    if (rr_ini_int(rr_options.section, entries[0], -1, rr_options.file) == -1) return;
    int packed[3] = {0, 0, 0}, count = 0;
    for (int i = 0; i < 3; ++i) {
        const int key = rr_ini_int(rr_options.section, entries[i], 0, rr_options.file);
        bool duplicate = false;
        for (int j = 0; j < count; ++j) if (packed[j] == key) duplicate = true;
        if (key > 0 && key < SDL_NUM_SCANCODES && !duplicate) packed[count++] = key;
    }
    memcpy(out, packed, sizeof packed);
}
/* A stored 0 is an explicitly cleared binding; a missing entry is the default. */
static int rr_options_load_pad(const wchar_t *entry, unsigned fallback) {
    unsigned mask = (unsigned)rr_ini_int(rr_options.section, entry, (int)fallback, rr_options.file);
    return (int)(mask & RR_PAD_MASK);
}

/* file and base: the paths the host kit resolved (D36: the game's profile and datas/Retro-Recomp.ini, or the base file twice);
 * NULL builds the base file from the executable's folder, as before 1.11. ready and base_ready: the kit's write-ready steps. */
static bool rr_quit_keys_refused(const int *keys, int count);
static int rr_key_count(const int keys[3]);
static bool rr_options_store(const wchar_t *entry, int value);
/* The same keys, in any order (a modifier's left and right are one, rr_key_alike). */
static bool rr_key_alike(int a, int b);
/* An entry gone, so that its default applies again (Frame's keys, D69). Windows deletes it (a NULL value); platform_io.c's Linux
 * writer takes no NULL (it crashed there, 17 December 2026), so it writes an empty value, which rr_ini_int reads as missing. */
static bool rr_ini_erase(const wchar_t *section, const wchar_t *entry, const wchar_t *file) {
#ifdef _WIN32
    return rr_ini_set(section, entry, NULL, file) != 0;
#else
    return rr_ini_set(section, entry, L"", file) != 0;
#endif
}
static bool rr_same_keys(const int a[3], const int b[3]) {
    int matched = 0, in_a = 0, in_b = 0;
    bool used[3] = {false, false, false};       /* one key of b matches once ({LCtrl, RCtrl, X} is not {LCtrl, X, K}: third review) */
    for (int i = 0; i < 3; ++i) {
        in_a += a[i] != 0; in_b += b[i] != 0;
        bool found = false;
        for (int j = 0; j < 3 && !found; ++j) if (a[i] && !used[j] && rr_key_alike(a[i], b[j])) found = used[j] = true;
        matched += found;
    }
    return in_a && in_a == in_b && matched == in_a;
}
/* A row without stored keys takes its defaults, unless another row already has exactly these keys (the player moved them there). */
static void rr_options_key_fallback(int c) {
    int keys[3];
    memcpy(keys, rr_options.key_default[c], sizeof keys);
    for (int other = 0; other < RR_COMBO_ROWS; ++other) {
        if (other == c) continue;
        /* Screenshot is polled (rr_combo_source): a key it shares with another row (Quit on Ctrl + F10) would take it too */
        bool shared = false;
        for (int i = 0; i < 3; ++i) for (int j = 0; j < 3; ++j) shared |= keys[i] && rr_key_alike(keys[i], rr_options.combo[other].key[j]);
        if (c == RR_COMBO_SHOT ? shared : rr_same_keys(rr_options.combo[other].key, keys)) memset(keys, 0, sizeof keys);
    }
    memcpy(rr_options.combo[c].key, keys, sizeof keys);
}
/* The host's default keys for a row (Frame's, by machine), applied when its entries are missing. */
static void rr_options_key_default(int c, const int keys[3]) {
    if (c < 0 || c >= RR_COMBO_ROWS) return;
    memcpy(rr_options.key_default[c], keys, sizeof rr_options.key_default[c]);
    if (rr_ini_int(rr_options.section, rr_combo_info[c].keys[0], -1, rr_options.file) == -1) rr_options_key_fallback(c);
}
/* Every row's keyboard keys as the file has them (their defaults where it has none). */
static void rr_options_read_keys(void) {
    for (int c = 0; c < RR_COMBO_ROWS; ++c) memcpy(rr_options.combo[c].key, rr_options.key_default[c], sizeof rr_options.combo[c].key);
    for (int c = 0; c < RR_COMBO_ROWS; ++c) {
        rr_options_load_keys(rr_combo_info[c].keys, rr_options.combo[c].key);
        if (rr_ini_int(rr_options.section, rr_combo_info[c].keys[0], -1, rr_options.file) == -1) rr_options_key_fallback(c);
    }
}
static void rr_options_init_in(const wchar_t *console, const wchar_t *file, const wchar_t *base,
                               bool (*ready)(void), bool (*base_ready)(void)) {
    memset(&rr_options, 0, sizeof rr_options);
    memset(&rr_options_dsp, 0, sizeof rr_options_dsp);
    rr_options_audio_epoch = 0;
    SDL_AtomicSet(&rr_options.volume, 100);
    rr_options.focused = 1;
    for (int c = 0; c < RR_COMBO_ROWS; ++c) {
        rr_options.combo[c].pad = (int)rr_combo_info[c].pad_default;
        int *keys = rr_options.key_default[c];
        if (rr_combo_info[c].key_with) {keys[0] = rr_combo_info[c].key_with; keys[1] = rr_combo_info[c].key_default;}
        else keys[0] = rr_combo_info[c].key_default;
        memcpy(rr_options.combo[c].key, keys, sizeof rr_options.combo[c].key);
    }
    for (int i = 0; i < 4; ++i) rr_options.pads[i].id = -1;
    if (!rr_home_directory(rr_options.dir, 32600)) return;
    rr_wide_append(rr_options.dir, 32768, RR_SLASH_W L"datas");
    rr_wide_copy(rr_options.file, 32768, rr_options.dir);
    rr_wide_append(rr_options.file, 32768, RR_SLASH_W L"Retro-Recomp.ini");
    if (file && rr_wide_copy(rr_options.file, 32768, file)) rr_options.file[0] = 0;
    if (base ? rr_wide_copy(rr_options.base, 32768, base) != 0 : rr_wide_copy(rr_options.base, 32768, rr_options.file) != 0)
        rr_options.base[0] = 0;
    rr_options.ready = ready; rr_options.base_ready = base_ready;
    swprintf(rr_options.section, 64, L"%ls.Options", console);
    int mode = rr_ini_int(rr_options.section, L"audio_filter", 0, rr_options.file);
    SDL_AtomicSet(&rr_options.audio_mode, mode >= 0 && mode <= 2 ? mode : 0);
    for (int c = 0; c < RR_COMBO_ROWS; ++c) {
        if (rr_combo_info[c].keys[0]) rr_options_load_keys(rr_combo_info[c].keys, rr_options.combo[c].key);
        if (rr_ini_int(rr_options.section, rr_combo_info[c].keys[0], -1, rr_options.file) == -1) rr_options_key_fallback(c);
        rr_options.combo[c].pad = rr_options_load_pad(rr_combo_info[c].pad, rr_combo_info[c].pad_default);
        /* 1.15.0 held them half a second, so a key alone was allowed; they act at the press now and need Ctrl or Alt: an entry without
         * one is put aside (unassigned), written so, never kept as it was, and said once */
        if ((c == RR_COMBO_QUIT || c == RR_COMBO_RESTART) && rr_key_count(rr_options.combo[c].key) &&
            rr_quit_keys_refused(rr_options.combo[c].key, 3)) {
            memset(rr_options.combo[c].key, 0, sizeof rr_options.combo[c].key);
            for (int i = 0; i < 3; ++i) rr_options_store(rr_combo_info[c].keys[i], 0);
            rr_options.old_keys = true;
            rr_options.status[0] = 0;
        }
    }
}
static void rr_options_init(const wchar_t *console) { rr_options_init_in(console, NULL, NULL, NULL, NULL); }

/* Computers have their own function keys F1..F`count`, and they belong to the guest (Arthur, 6 December 2026, R26 choice D: on by
 * default; the options row gives them back to Retro-Recomp, which a player's own "fkeys_machine=0" keeps); Ctrl+F1-F12 reach
 * Retro-Recomp, and so does F11 (Pause) and F12 (the menu). */
static void rr_options_keyboard(const char *machine, int count) {
    snprintf(rr_options.machine, sizeof rr_options.machine, "%s", machine);
    rr_options.fkeys = count;
    rr_options.fkeys_machine = !rr_options.file[0] || rr_ini_int(rr_options.section, L"fkeys_machine", 1, rr_options.file) == 1;
}

/* True when this function key is a Retro-Recomp shortcut rather than a key
 * of the computer: always with Ctrl (not Ctrl+Alt) or inside a menu. */
static bool rr_options_host_fkey(int key, SDL_Keymod mod, bool menu) {
    if (key < SDL_SCANCODE_F1 || key > SDL_SCANCODE_F12) return false;
    if (menu || ((mod & KMOD_CTRL) && !(mod & KMOD_ALT))) return true;
    return !rr_options.fkeys_machine || key >= SDL_SCANCODE_F1 + rr_options.fkeys;
}

static bool rr_options_store(const wchar_t *entry, int value) {
    wchar_t text[24];
    swprintf(text, 24, L"%d", value);
    bool ok = rr_options.file[0] && (rr_options.ready ? rr_options.ready() : rr_mkdir(rr_options.dir) != 0) &&
        rr_ini_set(rr_options.section, entry, text, rr_options.file);
    snprintf(rr_options.status, sizeof rr_options.status, "%s", rr_tr(ok ? "Settings saved" : "Config unavailable"));
    return ok;
}

/* ---- The sound controls of every console: volume, mute, output device (decision D12) ----
 * They are kept in `[<Console>.Options]` as audio_volume (0..200), audio_muted (0 or 1) and audio_device (the name SDL gives
 * the device, empty for the system default). Every console's output goes through rr_options_audio below. */
#define RR_VOLUME_MAX 200
#define RR_VOLUME_STEP 10
#define RR_DEVICE_MAX 32     /* the devices of the cycle; SDL's list is cut there */
/* The output device belongs to this PC: always the base file, even in a game's profile (D36). */
static bool rr_options_store_base_text(const wchar_t *entry, const char *utf8) {
    wchar_t text[300];
    bool ok = rr_from_utf8(utf8, text, 300) && rr_options.base[0] &&
        (rr_options.base_ready ? rr_options.base_ready() : rr_mkdir(rr_options.dir) != 0) &&
        rr_ini_set(rr_options.section, entry, text, rr_options.base);
    snprintf(rr_options.status, sizeof rr_options.status, "%s", rr_tr(ok ? "Settings saved" : "Config unavailable"));
    return ok;
}
/* The values read at start (by the host, from the preferences or from the machine's former file). */
static void rr_sound_load(int volume, int muted, const char *device) {
    SDL_AtomicSet(&rr_options.volume, volume < 0 ? 0 : volume > RR_VOLUME_MAX ? RR_VOLUME_MAX : volume);
    SDL_AtomicSet(&rr_options.muted, muted != 0);
    snprintf(rr_options.device, sizeof rr_options.device, "%s", device ? device : "");
}
static int rr_sound_volume(void) {return SDL_AtomicGet(&rr_options.volume);}
static bool rr_sound_muted(void) {return SDL_AtomicGet(&rr_options.muted) != 0;}
static void rr_sound_set_volume(int volume) {
    volume = volume < 0 ? 0 : volume > RR_VOLUME_MAX ? RR_VOLUME_MAX : volume;
    SDL_AtomicSet(&rr_options.volume, volume);      /* applied first: a folder that cannot be written only loses the choice at the next start */
    rr_options_store(L"audio_volume", volume);
}
static bool rr_sound_toggle_mute(void) {
    const int muted = !rr_sound_muted();
    SDL_AtomicSet(&rr_options.muted, muted);
    rr_options_store(L"audio_muted", muted);
    return rr_sound_muted();
}
/* The output devices SDL lists now (none before the audio subsystem is started), at most RR_DEVICE_MAX. */
static int rr_sound_devices(char names[][256]) {
    if (!(SDL_WasInit(SDL_INIT_AUDIO) & SDL_INIT_AUDIO)) return 0;
    int total = SDL_GetNumAudioDevices(0), count = 0;
    for (int i = 0; i < total && count < RR_DEVICE_MAX; ++i) {
        const char *name = SDL_GetAudioDeviceName(i, 0);
        if (name && name[0]) snprintf(names[count++], 256, "%s", name);
    }
    return count;
}
static const char *rr_sound_device(void) {return rr_options.device;}
static unsigned rr_sound_device_serial(void) {return (unsigned)SDL_AtomicGet(&rr_options.device_serial);}
static void rr_sound_set_device(const char *name) {
    snprintf(rr_options.device, sizeof rr_options.device, "%s", name);
    SDL_AtomicAdd(&rr_options.device_serial, 1);
    rr_options_store_base_text(L"audio_device", name);   /* says "Config unavailable" when it cannot be kept */
}
/* The next (or previous) choice of the cycle: the system default, then each device SDL lists. */
static void rr_sound_cycle_device(int step) {
    char names[RR_DEVICE_MAX][256];
    const int count = rr_sound_devices(names);
    int position = 0;
    for (int i = 0; i < count && rr_options.device[0]; ++i) if (!strcmp(names[i], rr_options.device)) position = i + 1;
    position = ((position + step) % (count + 1) + count + 1) % (count + 1);
    rr_sound_set_device(position ? names[position - 1] : "");
}
/* The name on the options page (the menu drops the accents itself). */
static void rr_sound_device_label(char *out, size_t size) {
    const char *name = rr_options.device[0] ? rr_options.device : rr_tr("System default");
    size_t n = 0;
    for (; *name && n + 1 < size; ++name) out[n++] = (unsigned char)*name >= 32 ? *name : '?';
    out[n] = 0;
}

/* The volume of the host sound, in percent: 100 leaves the samples as they are (byte for byte), more or less scales them
 * and clamps, 0 is silence. A multiplication in integers for 16-bit samples, in floating point for the device format F32. */
static void rr_audio_gain(void *pcm, unsigned frames, int channels, int floating, int volume) {
    const unsigned count = frames * (unsigned)channels;
    if (floating) {
        const float gain = volume / 100.0f;
        for (unsigned i = 0; i < count; ++i) ((float *)pcm)[i] = SDL_clamp(((float *)pcm)[i] * gain, -1.0f, 1.0f);
    } else {
        for (unsigned i = 0; i < count; ++i)
            ((int16_t *)pcm)[i] = (int16_t)SDL_clamp((int32_t)((int16_t *)pcm)[i] * volume / 100, -32768, 32767);
    }
}

/* Called only by the PCM consumer. The mode, the volume, the mute and the hold are the cross-thread fields: the sound
 * stage runs on every console's output, before the audio filter (the order of the former Game Boy callback). Silence
 * resets the filter, which starts again from the first sample that follows. */
static void rr_options_audio(void *pcm, unsigned frames, int channels, int floating, int rate) {
    int epoch = SDL_AtomicGet(&rr_options.audio_epoch);
    if (epoch != rr_options_audio_epoch) {rr_options_dsp.ready = 0; rr_options_audio_epoch = epoch;}
    const int volume = SDL_AtomicGet(&rr_options.volume);
    if (volume <= 0 || SDL_AtomicGet(&rr_options.muted) || SDL_AtomicGet(&rr_options.speed_held)) {
        memset(pcm, 0, (size_t)frames * (size_t)channels * (floating ? sizeof(float) : sizeof(int16_t)));
        rr_options_dsp.ready = 0;
        return;
    }
    if (volume != 100) rr_audio_gain(pcm, frames, channels, floating, volume);
    rr_audio_filter(pcm, frames, channels, floating, rate,
        SDL_AtomicGet(&rr_options.audio_mode), &rr_options_dsp);
}
static void rr_options_audio_reset(void) {SDL_AtomicAdd(&rr_options.audio_epoch, 1);}

static bool rr_options_any_down(void) {
    for (int i = 0; i < SDL_NUM_SCANCODES; ++i) if (rr_options.down[i]) return true;
    for (int i = 0; i < 4; ++i) if (rr_options.pads[i].mask) return true;
    return false;
}

/* A modifier's two keys are one in a combination: Left Shift + F3 is also Right Shift + F3 (16 December 2026). */
static int rr_key_twin(int key) {
    switch (key) {
    case SDL_SCANCODE_LCTRL: return SDL_SCANCODE_RCTRL;   case SDL_SCANCODE_RCTRL: return SDL_SCANCODE_LCTRL;
    case SDL_SCANCODE_LSHIFT: return SDL_SCANCODE_RSHIFT; case SDL_SCANCODE_RSHIFT: return SDL_SCANCODE_LSHIFT;
    case SDL_SCANCODE_LALT: return SDL_SCANCODE_RALT;     case SDL_SCANCODE_RALT: return SDL_SCANCODE_LALT;
    case SDL_SCANCODE_LGUI: return SDL_SCANCODE_RGUI;     case SDL_SCANCODE_RGUI: return SDL_SCANCODE_LGUI;
    default: return key;
    }
}
static bool rr_key_alike(int a, int b) { return a && (a == b || rr_key_twin(a) == b); }
static bool rr_key_held(int key) { return rr_options.down[key] || rr_options.down[rr_key_twin(key)]; }
/* `key` completes this keyboard combination: one of its keys, the others held. How many keys it has, 0: no. */
static int rr_keys_complete(const RrCombo *combo, int key) {
    int count = 0;
    bool mine = false;
    for (int i = 0; i < 3; ++i) if (combo->key[i]) {
        ++count;
        if (rr_key_alike(combo->key[i], key)) mine = true;
        else if (!rr_key_held(combo->key[i])) return 0;
    }
    return mine ? count : 0;
}
/* A key that completes Quit or Restart, and the buttons of the quit binding, take priority over host shortcuts (the key alone stays the
 * host's: with Quit on Ctrl + F8, F8 saves). Restart buttons (Start/Select by default) keep their cartridge and pause roles until the hold
 * completes. */
static bool rr_options_component(int key, int button) {
    if (key && (rr_keys_complete(&rr_options.combo[RR_COMBO_QUIT], key) || rr_keys_complete(&rr_options.combo[RR_COMBO_RESTART], key))) return true;
    if (key && rr_options.combo[RR_COMBO_SHOT].key[0] == key && !rr_options.combo[RR_COMBO_SHOT].key[1]) return true;
    return button >= 0 && button < SDL_CONTROLLER_BUTTON_MAX && (rr_options.combo[RR_COMBO_QUIT].pad & (1u << button)) != 0;
}

static void rr_options_observe(const SDL_Event *e) {
    if (e->type == SDL_KEYDOWN || e->type == SDL_KEYUP) {
        int k = e->key.keysym.scancode;
        if (k > 0 && k < SDL_NUM_SCANCODES) rr_options.down[k] = e->type == SDL_KEYDOWN;
    } else if (e->type == SDL_CONTROLLERBUTTONDOWN || e->type == SDL_CONTROLLERBUTTONUP) {
        int index = -1;
        for (int i = 0; i < 4; ++i) if (rr_options.pads[i].id == e->cbutton.which) index = i;
        if (index < 0) for (int i = 0; i < 4; ++i) if (rr_options.pads[i].id < 0) {index = i; break;}
        if (index >= 0) {
            int i = index;
            rr_options.pads[i].id = e->cbutton.which;
            if (e->cbutton.button < SDL_CONTROLLER_BUTTON_MAX) {
                Uint32 bit = 1u << e->cbutton.button;
                if (e->type == SDL_CONTROLLERBUTTONDOWN) rr_options.pads[i].mask |= bit;
                else rr_options.pads[i].mask &= ~bit;
            }
        }
    } else if (e->type == SDL_CONTROLLERAXISMOTION &&
               (e->caxis.axis == SDL_CONTROLLER_AXIS_TRIGGERLEFT || e->caxis.axis == SDL_CONTROLLER_AXIS_TRIGGERRIGHT)) {
        /* L2 and R2 held like buttons of the pad that sent them (the one reading: rr_trigger_step) */
        int index = -1;
        for (int i = 0; i < 4; ++i) if (rr_options.pads[i].id == e->caxis.which) index = i;
        if (index < 0) for (int i = 0; i < 4; ++i) if (rr_options.pads[i].id < 0) {index = i; break;}
        if (index >= 0) {
            const Uint32 bit = e->caxis.axis == SDL_CONTROLLER_AXIS_TRIGGERLEFT ? RR_PAD_L2 : RR_PAD_R2;
            const bool was = (rr_options.pads[index].mask & bit) != 0, down = rr_trigger_step(was, e->caxis.value);
            rr_options.pads[index].id = e->caxis.which;
            if (down) rr_options.pads[index].mask |= bit; else rr_options.pads[index].mask &= ~bit;
            if (down && !was) rr_options.trigger_press = bit;
        }
    } else if (e->type == SDL_CONTROLLERDEVICEREMOVED) {
        if (rr_options.capture && rr_options.capture % 2 == 0 && rr_options.capture_pad == e->cdevice.which) rr_options.capture = 0;
        for (int i = 0; i < 4; ++i) if (rr_options.pads[i].id == e->cdevice.which) {
            rr_options.pads[i].id = -1; rr_options.pads[i].mask = 0;
        }
        for (int c = 0; c < RR_COMBO_ROWS; ++c) rr_options.combo[c].waiting = 0;
        rr_options.menu_wait = 0;
    } else if (e->type == SDL_WINDOWEVENT && e->window.event == SDL_WINDOWEVENT_FOCUS_LOST) {
        rr_options.capture = rr_options.keyed = 0;
        rr_options.focused = 0; rr_options.suppressed = 1;
        memset(rr_options.down, 0, sizeof rr_options.down);
        for (int i = 0; i < 4; ++i) rr_options.pads[i].mask = 0;
        for (int c = 0; c < RR_COMBO_ROWS; ++c) rr_options.combo[c].held = rr_options.combo[c].waiting = 0;
        rr_options.menu_wait = 0;
    } else if (e->type == SDL_WINDOWEVENT && e->window.event == SDL_WINDOWEVENT_FOCUS_GAINED) {
        rr_options.focused = 1;
        rr_options.focus_at = SDL_GetTicks64();
    }
}

/* Capture ids: 2 * index + 1 with the keyboard, + 1 more with a gamepad (quit 1/2, restart 3/4, quick save 5/6, quick load 7/8).
 * One hold must never do two things: a capture that equals another combination of the same kind names that row and asks to move it
 * here, which frees it there (rr_options_move); until 1.12.1 it was refused and the player had to find the row and clear it. */
static bool rr_pad_nested(Uint32 a, Uint32 b) { return a && b && ((a & b) == a || (a & b) == b); }
/* R3 + Select stays the multiplayer chat's (RR_COMBO_ROWS: "the chat"): Options never overlaps it, another press never equals it. A
 * combination inside or around another one is the player's choice (D44): the longest one held whole wins (rr_pad_longer). */
static bool rr_combo_fixed(int index, bool gamepad);
static int rr_combo_used_by(int index, bool gamepad, const int *keys, Uint32 pad) {
    if (gamepad && (index == RR_COMBO_OPTIONS ? rr_pad_nested(pad, RR_CHAT_PAD) :
                    pad == RR_CHAT_PAD && (index >= RR_COMBO_HOST || !rr_combo_info[index].hold_ms))) return RR_COMBO_ROWS;
    for (int c = 0; c < RR_COMBO_ROWS; ++c) {
        if (c == index) continue;
        if (gamepad) {
            if (!rr_options.host_player && rr_options.combo[c].pad && (Uint32)rr_options.combo[c].pad == pad) return c;
            continue;
        }
        if (rr_combo_fixed(c, false) || !rr_options.combo[c].key[0]) continue;
        /* a modifier's left and right are one, as at the press (review of 16 December 2026, B3) */
        if (rr_same_keys(keys, rr_options.combo[c].key)) return c;
    }
    if (gamepad && rr_options.host)
        for (int r = 0; r < rr_options.host->count; ++r)
            if (RR_COMBO_HOST + r != index && rr_options.host->pad(rr_options.host_player, r) == pad) return RR_COMBO_HOST + r;
    /* a game control's key (16 December 2026): asked to move, as a hotkey's */
    /* not for Quit, Restart and Screenshot, whose own rules stay (keys_taken) */
    if (!gamepad && index < RR_COMBO_ROWS && index != RR_COMBO_QUIT && index != RR_COMBO_RESTART && index != RR_COMBO_SHOT &&
        rr_options.host && rr_options.host->key_control) {
        const int control = rr_options.host->key_control(keys);
        if (control >= 0) return RR_COMBO_CONTROL + control;
    }
    return -1;
}
static const char *rr_combo_name(int index) {
    if (index >= RR_COMBO_CONTROL) return rr_tr(rr_options.host->control_label(index - RR_COMBO_CONTROL));
    return rr_tr(index >= RR_COMBO_HOST ? rr_options.host->label(index - RR_COMBO_HOST) :
                 index == RR_COMBO_SWAP && rr_options.swap_label ? rr_options.swap_label : rr_combo_info[index].label);
}
/* A combination of this player's pad around `pad` (its buttons and others): with `whole`, one whose buttons are all in `held` now;
 * else whether one exists at all. Player 1 (0) has the table and, in a session, the chat; every player its own host actions. */
static bool rr_pad_longer(int player, Uint32 pad, Uint32 held, bool whole) {
    const int host = rr_options.host ? rr_options.host->count : 0;
    for (int i = player ? RR_COMBO_HOST : 0; i < RR_COMBO_HOST + host; ++i) {
        const Uint32 other = i < RR_COMBO_ROWS ? (Uint32)rr_options.combo[i].pad : i == RR_COMBO_ROWS ? (rr_options.chat ? RR_CHAT_PAD : 0) :
            rr_options.host->pad(player, i - RR_COMBO_HOST);
        if (pad && other != pad && (other & pad) == pad && (!whole || (held & other) == other)) return true;
    }
    return false;
}
/* Keeps a captured or cleared pad combination: a row of the table, or one of the host's actions. */
static bool rr_combo_keep(int index, Uint32 pad) {
    if (index >= RR_COMBO_HOST) {
        const bool ok = rr_options.host->set(rr_options.host_player, index - RR_COMBO_HOST, pad);
        snprintf(rr_options.status, sizeof rr_options.status, "%s", rr_tr(ok ? "Settings saved" : "Config unavailable"));
        return ok;
    }
    if (!rr_options_store(rr_combo_info[index].pad, (int)pad)) return false;
    rr_options.combo[index].pad = (int)pad;
    return true;
}
/* Screenshot is a press, so it cannot be a key the kit uses alone: the function keys but F10, Tab, the backquote. */
static bool rr_frame_keys(const int *keys, int count);
static bool rr_shot_key_taken(const int *keys, int count) {
    return (count == 1 && ((keys[0] >= SDL_SCANCODE_F1 && keys[0] <= SDL_SCANCODE_F12 && keys[0] != SDL_SCANCODE_F10) ||
                           keys[0] == SDL_SCANCODE_TAB || keys[0] == SDL_SCANCODE_GRAVE)) || rr_frame_keys(keys, count);
}
/* D68: Ctrl+F4 and Ctrl+Shift+F4 are « Frame on this screen » (the one or the other by machine): no Quit, Restart or Screenshot on them. */
static bool rr_frame_keys(const int *keys, int count) {
    bool ctrl = false, alt = false, f4 = false, other = false;
    for (int i = 0; i < count && i < 3; ++i) {
        const int key = keys[i];
        if (key == SDL_SCANCODE_LCTRL || key == SDL_SCANCODE_RCTRL) ctrl = true;
        else if (key == SDL_SCANCODE_LALT || key == SDL_SCANCODE_RALT) alt = true;
        else if (key == SDL_SCANCODE_F4) f4 = true;
        else if (key && key != SDL_SCANCODE_LSHIFT && key != SDL_SCANCODE_RSHIFT) other = true;
    }
    return ctrl && f4 && !alt && !other;
}
/* Keyboard Quit and Restart act at the press (15 December 2026), so they hold Ctrl or Alt and one key more (second review of the same day):
 * a plain key, Shift + a key or a modifier alone is refused, and the window's own chords too (Alt+Enter: full screen, Alt+F4: the close). */
static bool rr_modifier_key(int key) {
    return key == SDL_SCANCODE_LCTRL || key == SDL_SCANCODE_RCTRL || key == SDL_SCANCODE_LALT || key == SDL_SCANCODE_RALT ||
           key == SDL_SCANCODE_LSHIFT || key == SDL_SCANCODE_RSHIFT || key == SDL_SCANCODE_LGUI || key == SDL_SCANCODE_RGUI;
}
static bool rr_quit_keys_refused(const int *keys, int count) {
    bool chord = false, other = false, alt = false, enter = false, f4 = false;
    for (int i = 0; i < count && i < 3; ++i) {
        const int key = keys[i];
        if (!key) continue;
        if (key == SDL_SCANCODE_LCTRL || key == SDL_SCANCODE_RCTRL || key == SDL_SCANCODE_LALT || key == SDL_SCANCODE_RALT) chord = true;
        if (key == SDL_SCANCODE_LALT || key == SDL_SCANCODE_RALT) alt = true;
        if (!rr_modifier_key(key)) other = true;
        if (key == SDL_SCANCODE_RETURN || key == SDL_SCANCODE_KP_ENTER) enter = true;
        if (key == SDL_SCANCODE_F4) f4 = true;
    }
    return !chord || !other || (alt && (enter || f4)) || rr_frame_keys(keys, count);
}
static int rr_key_count(const int keys[3]) { int n = 0; for (int i = 0; i < 3; ++i) n += keys[i] != 0; return n; }
/* The kit's own keys, which no row takes (16 December 2026): Esc, F1 Help, F7 Language, F12, M Sound, the window's Alt+Enter and Alt+F4,
 * and modifiers alone. */
/* A key the menus read (Enter, the arrows, Space, Tab, Delete, Backspace, Page Up and Down, Home, End): Options acts in the menus, so
 * never there without Ctrl or Alt (review M8). */
static bool rr_menu_key(int key) {
    return key == SDL_SCANCODE_RETURN || key == SDL_SCANCODE_KP_ENTER || key == SDL_SCANCODE_UP || key == SDL_SCANCODE_DOWN ||
           key == SDL_SCANCODE_LEFT || key == SDL_SCANCODE_RIGHT || key == SDL_SCANCODE_SPACE || key == SDL_SCANCODE_TAB ||
           key == SDL_SCANCODE_DELETE || key == SDL_SCANCODE_BACKSPACE || key == SDL_SCANCODE_PAGEUP || key == SDL_SCANCODE_PAGEDOWN ||
           key == SDL_SCANCODE_HOME || key == SDL_SCANCODE_END;
}
static bool rr_options_menu_keys(const int *keys, int count) {
    bool chord = false, menu = false;
    for (int i = 0; i < count && i < 3; ++i) {
        chord |= keys[i] == SDL_SCANCODE_LCTRL || keys[i] == SDL_SCANCODE_RCTRL || keys[i] == SDL_SCANCODE_LALT || keys[i] == SDL_SCANCODE_RALT;
        menu |= rr_menu_key(keys[i]);
    }
    return menu && !chord;
}
static bool rr_hotkey_reserved(const int *keys, int count) {
    bool alt = false, other = false;
    for (int i = 0; i < count && i < 3; ++i) {
        const int key = keys[i];
        if (!key) continue;
        if (key == SDL_SCANCODE_LALT || key == SDL_SCANCODE_RALT) alt = true;
        if (!rr_modifier_key(key)) other = true;
        if (key == SDL_SCANCODE_ESCAPE || key == SDL_SCANCODE_F1 || key == SDL_SCANCODE_F7 || key == SDL_SCANCODE_F12) return true;
        /* the machines' own keys (F5: sprites, enhanced mode, a computer's fast load; F11: Pause, the Neo Geo's switch), review M1 */
        if (key == SDL_SCANCODE_F5 || key == SDL_SCANCODE_F11) return true;
    }
    for (int i = 0; i < count && i < 3; ++i) {
        const int key = keys[i];
        if (count == 1 && key == SDL_SCANCODE_M) return true;
        if (alt && (key == SDL_SCANCODE_RETURN || key == SDL_SCANCODE_KP_ENTER || key == SDL_SCANCODE_F4)) return true;
    }
    return !other;
}
static void rr_options_capture_done(void) {
    const int index = (rr_options.capture - 1) / 2;
    const bool gamepad = rr_options.capture % 2 == 0;
    if (((index == RR_COMBO_SHOT && rr_shot_key_taken(rr_options.pending_key, rr_options.count)) ||
         ((index == RR_COMBO_QUIT || index == RR_COMBO_RESTART || index == RR_COMBO_SWAP) && rr_quit_keys_refused(rr_options.pending_key, rr_options.count))) && !gamepad) {
        snprintf(rr_options.status, sizeof rr_options.status, "%s",
                 rr_tr(index == RR_COMBO_SHOT ? "Reserved key or config unavailable" : "Ctrl or Alt with a key"));
        rr_options.notice = 1; rr_options.capture = 0; rr_options.suppressed = 1;
        return;
    }
    /* a Ctrl or an Alt that plays the game (the Spectrum's Fire is Right Ctrl) would quit or restart in play (third review); a machine's own
     * kit chord (the Spectrum's Ctrl+Alt+C, D68) is no Quit, Restart or Screenshot either */
    if ((index == RR_COMBO_QUIT || index == RR_COMBO_RESTART || index == RR_COMBO_SHOT) && !gamepad && rr_options.count && rr_options.host &&
        rr_options.host->keys_taken &&
        rr_options.host->keys_taken(rr_options.pending_key)) {
        snprintf(rr_options.status, sizeof rr_options.status, "%s", rr_tr("Reserved key or config unavailable"));
        rr_options.notice = 1; rr_options.capture = 0; rr_options.suppressed = 1;
        return;
    }
    if (!gamepad && rr_options.count && rr_options.host && rr_options.host->chord_taken && rr_options.host->chord_taken(index, rr_options.pending_key)) {
        snprintf(rr_options.status, sizeof rr_options.status, "%s", rr_tr("Reserved key or config unavailable"));
        rr_options.notice = 1; rr_options.capture = 0; rr_options.suppressed = 1;
        return;
    }
    /* 16 December 2026: the other rows' keyboard keys: never a key the kit keeps (Esc, F1, F7, F12, M, Alt+Enter, Alt+F4, a modifier
     * alone) */
    if (!gamepad && rr_options.count && index != RR_COMBO_QUIT && index != RR_COMBO_RESTART && index != RR_COMBO_SHOT) {
        if (rr_hotkey_reserved(rr_options.pending_key, rr_options.count) ||
            (index == RR_COMBO_OPTIONS && rr_options_menu_keys(rr_options.pending_key, rr_options.count))) {
            snprintf(rr_options.status, sizeof rr_options.status, "%s", rr_tr("Reserved key or config unavailable"));
            rr_options.notice = 1; rr_options.capture = 0; rr_options.suppressed = 1;
            return;
        }
    }
    const int used = rr_combo_used_by(index, gamepad, rr_options.pending_key, rr_options.pending_pad);
    if ((gamepad ? rr_options.pending_pad != 0 : rr_options.count != 0) && used >= 0) {
        if (used == RR_COMBO_ROWS) snprintf(rr_options.status, sizeof rr_options.status, "%s", rr_tr("Kept for the chat (R3 + Select)"));
        else {
            snprintf(rr_options.status, sizeof rr_options.status, rr_tr("%s uses it: move it here?"), rr_combo_name(used));
            rr_options.move_to = index + 1; rr_options.move_gamepad = gamepad;
        }
        rr_options.notice = 1;
    } else if (!gamepad && rr_options.count) {
        for (int i = 0; i < 3; ++i)
            if (rr_options_store(rr_combo_info[index].keys[i], rr_options.pending_key[i])) rr_options.combo[index].key[i] = rr_options.pending_key[i];
    } else if (gamepad && rr_options.pending_pad) rr_combo_keep(index, rr_options.pending_pad);
    else snprintf(rr_options.status, sizeof rr_options.status, "%s", rr_tr("Press a control..."));
    rr_options.capture = 0;
    rr_options.suppressed = 1;
}

static bool rr_pages_open(int menu) {
    return menu == RR_CONTROLS_MENU || menu == RR_GUN_MENU || menu == RR_OPTIONS_MENU;
}
/* pages.gun: the machine's own pages (a gun's, its DIP switches), 0 to 2; `control` numbers them on RR_GUN_MENU (D46). */
static int rr_pages_count(RrPages pages) {return pages.controls + pages.gun + 1;}
static int rr_pages_index(RrPages pages, int menu, int control) {
    if (menu == RR_CONTROLS_MENU) return control >= 0 && control < pages.controls ? control : 0;
    if (menu == RR_GUN_MENU) return pages.controls + (control >= 0 && control < pages.gun ? control : 0);
    return pages.controls + pages.gun;
}
/* Returns the menu of `page` (wrapping both ways) and sets its control page.
 * Each page opens on its first row. */
static int rr_pages_goto(RrPages pages, int page, int *control) {
    int count = rr_pages_count(pages);
    page = (page % count + count) % count;
    *control = page < pages.controls ? page : page < pages.controls + pages.gun ? page - pages.controls : 0;
    rr_options.row = 0; rr_options.status[0] = 0;
    if (page < pages.controls) return RR_CONTROLS_MENU;
    return page < pages.controls + pages.gun ? RR_GUN_MENU : RR_OPTIONS_MENU;
}
/* -1 or 1 to turn the page, 0 otherwise. Hosts call it outside binding capture. */
static int rr_pages_step(const SDL_Event *e) {
    if (e->type == SDL_KEYDOWN && !e->key.repeat) {
        SDL_Scancode key = e->key.keysym.scancode;
        if (key == SDL_SCANCODE_LEFT) return -1;
        if (key == SDL_SCANCODE_RIGHT) return 1;
        if (key == SDL_SCANCODE_TAB) return (e->key.keysym.mod & KMOD_SHIFT) ? -1 : 1;
    } else if (e->type == SDL_CONTROLLERBUTTONDOWN) {
        int button = e->cbutton.button;
        if (button == SDL_CONTROLLER_BUTTON_LEFTSHOULDER || button == SDL_CONTROLLER_BUTTON_DPAD_LEFT) return -1;
        if (button == SDL_CONTROLLER_BUTTON_RIGHTSHOULDER || button == SDL_CONTROLLER_BUTTON_DPAD_RIGHT) return 1;
    }
    return 0;
}

/* The combinations sit below player 1's controls: keyboard ones on the keyboard page, controller ones on the gamepad page. The
 * quick ones show their fixed key on the keyboard page, which Enter does not change. */
static int rr_combo_id(int index, bool gamepad) {return 2 * index + 1 + (gamepad ? 1 : 0);}
/* a host action is the gamepad's only; on a machine whose keys are fixed (keys_fixed), every row but Quit, Restart, Screenshot and the machine's own swap */
static bool rr_combo_fixed(int index, bool gamepad) {
    return !gamepad && (!rr_combo_info[index].keys[0] ||
                        (rr_options.keys_fixed && index != RR_COMBO_QUIT && index != RR_COMBO_RESTART && index != RR_COMBO_SHOT &&
                         index != RR_COMBO_SWAP));
}
static const char *rr_combo_fixed_hint(int index) { return rr_tr(rr_combo_info[index].fixed_hint ? rr_combo_info[index].fixed_hint : "Fixed key"); }
static bool rr_combo_set(int index, bool gamepad);
static const char *rr_combo_label(int index) {return rr_combo_name(index);}
static void rr_combo_start(int index, bool gamepad) {
    if (rr_combo_fixed(index, gamepad)) {
        snprintf(rr_options.status, sizeof rr_options.status, "%s", rr_combo_fixed_hint(index));
        rr_options.notice = 1;
        return;
    }
    rr_options.capture = rr_combo_id(index, gamepad);
    rr_options.armed = 0; rr_options.count = 0; rr_options.pending_pad = 0; rr_options.capture_guard = 0;
    memset(rr_options.pending_key, 0, sizeof rr_options.pending_key);
    rr_options.status[0] = 0; rr_options.suppressed = 1;
}
static void rr_combo_clear(int index, bool gamepad) {
    if (rr_combo_fixed(index, gamepad)) return;
    if (!gamepad) {
        const wchar_t *const *entries = rr_combo_info[index].keys;
        if (rr_options_store(entries[0], 0) && rr_options_store(entries[1], 0) && rr_options_store(entries[2], 0))
            memset(rr_options.combo[index].key, 0, sizeof rr_options.combo[index].key);
    } else rr_combo_keep(index, 0);
}
/* The answer to « move it here? ». Yes: every row that holds the captured combination is freed (it shows « Unassigned », kept as such), then
 * the row that asked takes it. No: nothing changed. */
static void rr_options_move(bool yes) {
    const int index = rr_options.move_to - 1;
    const bool gamepad = rr_options.move_gamepad;
    rr_options.move_to = 0; rr_options.suppressed = 1; rr_options.notice = 1;
    if (!yes) {snprintf(rr_options.status, sizeof rr_options.status, "%s", rr_tr("Nothing changed")); return;}
    for (int turn = 0; turn < RR_COMBO_HOST + (rr_options.host ? rr_options.host->count : 0); ++turn) {
        const int used = rr_combo_used_by(index, gamepad, rr_options.pending_key, rr_options.pending_pad);
        if (used < 0 || used == RR_COMBO_ROWS || used >= RR_COMBO_CONTROL) break;      /* a game control's: after this row is written */
        rr_combo_clear(used, gamepad);
        if (rr_combo_set(used, gamepad)) return;        /* it could not be written: « Config unavailable », nothing is taken */
    }
    if (gamepad) { rr_combo_keep(index, rr_options.pending_pad); return; }
    for (int i = 0; i < 3; ++i)
        if (!rr_options_store(rr_combo_info[index].keys[i], rr_options.pending_key[i])) return;     /* « Config unavailable »: no control loses its key */
    memcpy(rr_options.combo[index].key, rr_options.pending_key, sizeof rr_options.combo[index].key);
    /* then each game control that had the key is left without it (review M7: written first, a control never loses its key for nothing) */
    for (int turn = 0; turn < 2 * RR_COMBO_CONTROLS_MAX; ++turn) {
        const int used = rr_combo_used_by(index, false, rr_options.pending_key, 0);
        if (used < RR_COMBO_CONTROL) break;
        if (!rr_options.host->control_free(used - RR_COMBO_CONTROL)) {
            snprintf(rr_options.status, sizeof rr_options.status, "%s", rr_tr("Config unavailable"));
            return;
        }
    }
}
/* Arthur, 16 December 2026: one row back to its own defaults (keys, or the pad's buttons), the others as they are. Another row on those
 * keys asks « move it here? » as a capture does; a game control that has one of them keeps it, as before D69 (the control wins while it has
 * it). Frame's keys are the host's by machine: their entries go, and the host's default follows (rr_options_key_default). */
static void rr_combo_default(int index, bool gamepad) {
    if (index < 0 || index >= RR_COMBO_ROWS || rr_combo_fixed(index, gamepad)) return;
    rr_options.notice = 1; rr_options.suppressed = 1;
    if (gamepad) {
        rr_options.pending_pad = rr_combo_info[index].pad_default;
        const int used = rr_options.pending_pad ? rr_combo_used_by(index, true, rr_options.pending_key, rr_options.pending_pad) : -1;
        if (used >= 0 && used != RR_COMBO_ROWS && used < RR_COMBO_CONTROL) {
            snprintf(rr_options.status, sizeof rr_options.status, rr_tr("%s uses it: move it here?"), rr_combo_name(used));
            rr_options.move_to = index + 1; rr_options.move_gamepad = true;
            return;
        }
        rr_combo_keep(index, rr_options.pending_pad);
        return;
    }
    memcpy(rr_options.pending_key, rr_options.key_default[index], sizeof rr_options.pending_key);
    rr_options.count = rr_key_count(rr_options.pending_key);
    for (int c = 0; c < RR_COMBO_ROWS && rr_options.count; ++c) {
        if (c == index || !rr_same_keys(rr_options.pending_key, rr_options.combo[c].key)) continue;
        snprintf(rr_options.status, sizeof rr_options.status, rr_tr("%s uses it: move it here?"), rr_combo_name(c));
        rr_options.move_to = index + 1; rr_options.move_gamepad = false;
        return;
    }
    if (index == RR_COMBO_FRAME) {
        bool gone = rr_options.file[0] && (rr_options.ready ? rr_options.ready() : rr_mkdir(rr_options.dir) != 0);
        for (int i = 0; i < 3 && gone; ++i) gone = rr_ini_erase(rr_options.section, rr_combo_info[index].keys[i], rr_options.file);
        snprintf(rr_options.status, sizeof rr_options.status, "%s", rr_tr(gone ? "Settings saved" : "Config unavailable"));
        if (gone) memcpy(rr_options.combo[index].key, rr_options.pending_key, sizeof rr_options.pending_key);
        return;
    }
    for (int i = 0; i < 3; ++i) if (!rr_options_store(rr_combo_info[index].keys[i], rr_options.pending_key[i])) return;
    memcpy(rr_options.combo[index].key, rr_options.pending_key, sizeof rr_options.pending_key);
}
/* The combination has keys or buttons (a fixed key counts). */
static bool rr_combo_set(int index, bool gamepad) {
    if (rr_combo_fixed(index, gamepad)) return true;
    if (index >= RR_COMBO_HOST) return rr_options.host->pad(rr_options.host_player, index - RR_COMBO_HOST) != 0;
    return gamepad ? rr_options.combo[index].pad != 0 : rr_options.combo[index].key[0] != 0;
}
/* "Select + R1 + L2": the buttons of a pad combination, the triggers last, as printed on a pad. */
static void rr_pad_names(char *out, size_t size, Uint32 pad) {
    out[0] = 0;
    for (int i = 0; i < SDL_CONTROLLER_BUTTON_MAX; ++i) if (pad & (1u << i)) {
        size_t used = strlen(out);
        snprintf(out + used, size - used, "%s%s", used ? " + " : "", rr_menu_pad_name(i));
    }
    for (int t = 0; t < 2; ++t) if (pad & (t ? RR_PAD_R2 : RR_PAD_L2)) {
        size_t used = strlen(out);
        snprintf(out + used, size - used, "%s%s", used ? " + " : "", t ? "R2" : "L2");
    }
}
/* "Ctrl + Q", "Start + Back", "Unassigned" or the capture prompt. */
static void rr_combo_value(char *out, size_t size, int index, bool gamepad) {
    out[0] = 0;
    if (rr_options.capture == rr_combo_id(index, gamepad)) {snprintf(out, size, "%s", rr_tr("Press combo, then release")); return;}
    if (rr_combo_fixed(index, gamepad)) {
        if (rr_options.keys_fixed && rr_combo_info[index].keys[0] && rr_options.host && rr_options.host->fixed_keys)
            rr_options.host->fixed_keys(index, out, size);         /* the keys as they act here (« Ctrl+Tab ») */
        else if (index == RR_COMBO_FRAME) snprintf(out, size, "%s", rr_options.frame_key[0] ? rr_options.frame_key : "Ctrl+F4");     /* D68 */
        else snprintf(out, size, "%s", rr_tr(rr_keyboard_name(rr_combo_info[index].fixed_key)));
        return;
    }
    if (!gamepad) {
        const int *keys = rr_options.combo[index].key;
        for (int i = 0; i < 3; ++i) if (keys[i]) {
            size_t used = strlen(out);
            snprintf(out + used, size - used, "%s%s", used ? " + " : "", rr_tr(rr_keyboard_name((SDL_Scancode)keys[i])));
        }
    } else rr_pad_names(out, size, index >= RR_COMBO_HOST ? rr_options.host->pad(rr_options.host_player, index - RR_COMBO_HOST) :
                                                            (Uint32)rr_options.combo[index].pad);
    if (!out[0]) snprintf(out, size, "%s", rr_tr("Unassigned"));
}
/* Hint line for a selected combination row. */
static const char *rr_combo_hint(int index, bool gamepad) {
    if (rr_options.move_to) return rr_tr("Enter / A: move it here | Esc / B: keep");
    if (rr_options.capture) return rr_tr("Esc: cancel binding");
    if (index >= RR_COMBO_HOST) return "";
    if (rr_combo_fixed(index, gamepad)) return rr_combo_fixed_hint(index);
    if (index == RR_COMBO_SWAP && rr_options.swap_hint) return rr_tr(rr_options.swap_hint);
    return rr_tr(!gamepad && rr_combo_info[index].key_hint ? rr_combo_info[index].key_hint : rr_combo_info[index].hint);
}

/* The options page: the function-key settings, the audio filter and, on
 * computers, the function-key choice. Each host builds its rows. */
#define RR_ROW_AUDIO (-1)
#define RR_ROW_FKEYS (-2)
#define RR_ROW_VOLUME (-3)
#define RR_ROW_DEVICE (-4)
/* The rows hold their own text and no pointer, so a host can build them in a
 * function and return the struct by value (a pointer to text[i] would point
 * into the callee's frame once copied, which GCC does not hide as MSVC does). */
/* 1.7.5: each row may have its icon (retro_menu.h's RR_ICON_ROW_*, -1 none), drawn at its left; the host chooses them. */
typedef struct { char text[14][80]; int keys[14], icons[14], count; } RrOptionRows;
static void rr_option_row(RrOptionRows *d, int key, const char *format, const char *value) {
    if (d->count >= 14) return;
    snprintf(d->text[d->count], sizeof d->text[0], rr_tr(format), value);
    d->keys[d->count] = key; d->icons[d->count] = -1; ++d->count;
}
/* Rows every console shares, after its function-key rows. */
static void rr_option_shared_rows(RrOptionRows *d) {
    static const char *const modes[] = {"Off", "Light", "Soft"};
    char text[80];
    snprintf(text, sizeof text, "%s: %s", rr_tr("Audio filter"), rr_tr(modes[SDL_AtomicGet(&rr_options.audio_mode)]));
    rr_option_row(d, RR_ROW_AUDIO, "%s", text);
    char value[100];
    snprintf(value, sizeof value, "%d%%", rr_sound_volume());
    rr_option_row(d, RR_ROW_VOLUME, "Volume: %s", value);
    rr_option_row(d, SDL_SCANCODE_M, "M Sound: %s", rr_tr(rr_sound_muted() ? "OFF" : "ON"));
    rr_sound_device_label(value, sizeof value);
    rr_option_row(d, RR_ROW_DEVICE, "Output device: %s", value);
    if (rr_options.fkeys) {
        snprintf(text, sizeof text, rr_tr("F1-F%d keys: %s"), rr_options.fkeys,
            rr_options.fkeys_machine ? rr_options.machine : "Retro-Recomp");
        rr_option_row(d, RR_ROW_FKEYS, "%s", text);
    }
}
static const char *rr_option_filter_name(int filter) {
    /* « CRT », flat or curved: the row « Curved screen » says which (30 December 2026) */
    static const char *const names[] = {"Sharp pixels", "xBR smooth", "Scale2x", "Strong scanlines", "CRT", "CRT", "LCD screen",
                                         "Light scanlines"};
    typedef char rr_one_name_per_filter[sizeof names / sizeof names[0] == RR_FILTERS ? 1 : -1];   /* C and C++ alike */
    (void)sizeof(rr_one_name_per_filter);
    return rr_tr(names[filter >= 0 && filter < RR_FILTERS ? filter : 0]);
}
static const char *rr_option_mode_name(int mode) {
    static const char *const names[] = {"Windowed", "Pixel perfect", "Fit to screen", "Stretched"};
    return rr_tr(names[mode >= 0 && mode < 4 ? mode : 0]);
}
/* Rows of the options page: one menu line each, from the first line. */
static int rr_pages_row_at(const SDL_Event *e, int count) {
    if (e->type != SDL_MOUSEBUTTONDOWN || e->button.button != SDL_BUTTON_LEFT || !rr_options.renderer) return -1;
    SDL_Window *win = SDL_GetWindowFromID(e->button.windowID);
    if (!win) return -1;
    int x, y, scale, ww, wh, rw, rh;
    rr_menu_layout(rr_options.renderer, &x, &y, &scale);
    SDL_GetWindowSize(win, &ww, &wh); SDL_GetRendererOutputSize(rr_options.renderer, &rw, &rh);
    if (ww <= 0 || wh <= 0 || scale <= 0) return -1;
    int px = (e->button.x * rw / ww - x) / scale, py = (e->button.y * rh / wh - y) / scale;
    if (px < 12 || px >= 244 || py < RR_MENU_FIRST_LINE || py >= RR_MENU_FIRST_LINE + count * RR_MENU_LINE) return -1;
    return (py - RR_MENU_FIRST_LINE) / RR_MENU_LINE;
}
/* Function-key rows run their key exactly as the shortcut does; the audio
 * filter and computer rows change here. Enter / A / + choose the next value,
 * - the previous one. Returns the function key to run, -1 when the event was
 * used, 0 for events the host keeps (pages, shortcuts, Esc). */
static int rr_option_page_event(const SDL_Event *e, const RrOptionRows *d) {
    if (d->count <= 0) return 0;
    int *row = &rr_options.row;
    if (*row >= d->count) *row = 0;
    int key = e->type == SDL_KEYDOWN && !e->key.repeat ? e->key.keysym.scancode : 0;
    int button = e->type == SDL_CONTROLLERBUTTONDOWN ? e->cbutton.button : -1;
    int clicked = rr_pages_row_at(e, d->count);
    if (clicked >= 0) {*row = clicked; key = SDL_SCANCODE_RETURN;}
    if (key == SDL_SCANCODE_UP || button == SDL_CONTROLLER_BUTTON_DPAD_UP) {*row = (*row + d->count - 1) % d->count; return -1;}
    if (key == SDL_SCANCODE_DOWN || button == SDL_CONTROLLER_BUTTON_DPAD_DOWN) {*row = (*row + 1) % d->count; return -1;}
    bool back = key == SDL_SCANCODE_MINUS || key == SDL_SCANCODE_KP_MINUS;
    bool next = key == SDL_SCANCODE_RETURN || key == SDL_SCANCODE_KP_ENTER || key == SDL_SCANCODE_EQUALS ||
        key == SDL_SCANCODE_KP_PLUS || button == SDL_CONTROLLER_BUTTON_A;
    if (!back && !next) return 0;
    if (d->keys[*row] == RR_ROW_AUDIO) {
        int mode = (SDL_AtomicGet(&rr_options.audio_mode) + (back ? 2 : 1)) % 3;
        if (rr_options_store(L"audio_filter", mode)) SDL_AtomicSet(&rr_options.audio_mode, mode);
        return -1;
    }
    if (d->keys[*row] == RR_ROW_VOLUME) {
        int volume = rr_sound_volume() + (back ? -RR_VOLUME_STEP : RR_VOLUME_STEP);
        rr_sound_set_volume(volume < 0 ? RR_VOLUME_MAX : volume > RR_VOLUME_MAX ? 0 : volume);
        return -1;
    }
    if (d->keys[*row] == RR_ROW_DEVICE) {rr_sound_cycle_device(back ? -1 : 1); return -1;}
    if (d->keys[*row] == RR_ROW_FKEYS) {
        if (rr_options_store(L"fkeys_machine", !rr_options.fkeys_machine)) rr_options.fkeys_machine = !rr_options.fkeys_machine;
        return -1;
    }
    return next ? d->keys[*row] : -1;
}
static void rr_option_page_draw(SDL_Renderer *r, const RrOptionRows *d, int page, int pages) {
    rr_options.renderer = r;
    int x, y, unit; rr_menu_layout(r, &x, &y, &unit);
    rr_menu_begin(r, x, y, unit);
    (void)page; (void)pages;      /* 1.7.4: the pages are tiles of the F2 menu, no longer squares in this head */
    rr_menu_header_compact(r, x, y, unit, rr_tr("Retro-Recomp - Options"), RR_ICON_OPTIONS_SMALL);
    if (rr_options.row >= d->count) rr_options.row = 0;
    for (int i = 0; i < d->count; ++i) {
        int line = RR_MENU_FIRST_LINE + i * RR_MENU_LINE;
        if (i == rr_options.row) rr_menu_box(r, x, y, unit, 12, line, 232, RR_MENU_LINE, RR_MENU_SELECT, 255);
        if (d->icons[i] >= 0) {     /* the icon, then the text, narrowed rather than past the row */
            rr_menu_icon(r, x, y, unit, 18, line, d->icons[i], false);
            rr_menu_text_fit(r, x, y, unit, 30, line, 212, d->text[i], RR_MENU_GOLD);
        } else rr_menu_text(r, x, y, unit, 16, line, d->text[i], RR_MENU_GOLD);
    }
    bool computer = d->count && d->keys[rr_options.row] == RR_ROW_FKEYS;
    if (rr_options.status[0]) rr_menu_text(r, x, y, unit, 14, RR_MENU_HINT_LINE, rr_options.status, RR_MENU_GOLD);
    else rr_menu_hints(r, x, y, unit, 14, RR_MENU_HINT_LINE, 228,
        rr_tr(computer ? "Ctrl+F1-F12: Retro-Recomp shortcuts" : "Enter / A: change"), RR_MENU_HINT);
    rr_menu_hints(r, x, y, unit, 14, RR_MENU_LAST_LINE, 228, rr_tr("Left/Right: page | Esc: close"), RR_MENU_HINT);
    rr_menu_end(r);
}

/* The buttons the pad `from` holds now (the event being observed included). */
static Uint32 rr_options_pad_mask(SDL_JoystickID from) {
    for (int i = 0; i < 4; ++i) if (rr_options.pads[i].id == from && from >= 0) return rr_options.pads[i].mask;
    return 0;
}
/* The Options combination acts: the host opens or closes its F2 tiles. */
static void rr_options_menu_press(Uint32 pad) {
    rr_options.menu_request = 1;
    rr_options.menu_hold = pad;   /* the press that opened or closed the menu never reaches the game */
    rr_options.row = 0; rr_options.status[0] = 0; rr_options.suppressed = 1;
}

/* Returns true when the host must not process the event again. A quit or
 * restart capture takes every event; an existing binding capture has
 * priority. The Options combination (Guide by default, 1.9.0) asks the host to open or close its F2 tiles (menu_request). */
static bool rr_options_event(const SDL_Event *e, int *menu, bool binding_capture) {
    rr_options.trigger_press = 0;
    if (rr_options.old_keys) {          /* said once, in the player's language (read by now) */
        rr_options.old_keys = false;
        snprintf(rr_options.status, sizeof rr_options.status, "%s", rr_tr("Keyboard Quit and Restart need Ctrl or Alt: unassigned"));
        rr_options.notice = 1;
    }
    rr_options_observe(e);
    if (binding_capture) rr_options.suppressed = 1;
    if (e->type == SDL_QUIT) return false;
    int key = e->type == SDL_KEYDOWN && !e->key.repeat ? e->key.keysym.scancode : 0;
    int button = e->type == SDL_CONTROLLERBUTTONDOWN ? e->cbutton.button : -1;
    /* « Move it here? »: Enter or A moves it, any other key or button keeps things as they were; the press is nothing else. */
    if (rr_options.move_to) {
        if (e->type == SDL_CONTROLLERDEVICEREMOVED || (e->type == SDL_WINDOWEVENT && e->window.event == SDL_WINDOWEVENT_FOCUS_LOST)) {
            rr_options_move(false);
            return false;
        }
        if (key || button >= 0)
            rr_options_move(key == SDL_SCANCODE_RETURN || key == SDL_SCANCODE_KP_ENTER || button == SDL_CONTROLLER_BUTTON_A);
        return e->type == SDL_KEYDOWN || e->type == SDL_CONTROLLERBUTTONDOWN;
    }
    /* D44: Options inside a longer combination acts when it is let go, unless the longer one was completed meanwhile. */
    const Uint32 menu_mask = (Uint32)rr_options.combo[RR_COMBO_OPTIONS].pad;
    if (rr_options.menu_wait) {
        const Uint32 held = rr_options_pad_mask(rr_options.menu_from);
        if (rr_options.capture || binding_capture || rr_pad_longer(0, menu_mask, held, true)) rr_options.menu_wait = 0;
        else if ((held & menu_mask) != menu_mask) {
            rr_options.menu_wait = 0;
            rr_options_menu_press(menu_mask);
            /* the release that lets it go is used; any other event that finds it let go (a pad plugged in) is still the host's */
            if ((e->type == SDL_CONTROLLERBUTTONUP && e->cbutton.which == rr_options.menu_from) ||
                (e->type == SDL_CONTROLLERAXISMOTION && e->caxis.which == rr_options.menu_from)) return true;
        }
    }
    /* Keyboard Quit and Restart (second review of 15 December 2026): at the KEYDOWN, not a repeat, that completes the combination with its
     * other keys held; never while a kit menu is open (tested before this event closes anything: « Quit? » answers with its own keys), nor
     * while the computer has the keyboard, nor in the quiet time after the window came back. */
    if (key && !binding_capture && !rr_options.capture && !(menu && *menu) && rr_options.focused &&
        (!rr_options.focus_at || SDL_GetTicks64() - rr_options.focus_at >= RR_FOCUS_QUIET_MS)) {
        /* one press completes several: the longest alone (D44's rule; third review, 2), Quit first of two alike (it asks) */
        static const int rows[] = {RR_COMBO_QUIT, RR_COMBO_RESTART, RR_COMBO_SHOT};
        int row = -1, most = 0;
        for (int i = 0; i < 3; ++i) {
            const int count = rr_keys_complete(&rr_options.combo[rows[i]], key);
            if (count > most) {most = count; row = rows[i];}
        }
        /* a row of the table whose keys the press completes more fully is the press's (third review M1: Quit on Ctrl+K, Quick save on
         * Ctrl+Shift+K) */
        for (int c = 0; c < RR_COMBO_ROWS && row >= 0; ++c)
            if (c != RR_COMBO_QUIT && c != RR_COMBO_RESTART && c != RR_COMBO_SHOT && rr_options.combo[c].key[0] &&
                rr_keys_complete(&rr_options.combo[c], key) > most) row = -1;
        /* Ctrl + F1 to F12 stay the kit's while the computer has the rest of the keyboard, as for Screenshot (third review, 4) */
        const Uint8 *down = rr_options.down;
        const bool ours = !rr_options.keyboard_guest || (key >= SDL_SCANCODE_F1 && key <= SDL_SCANCODE_F12 &&
            (down[SDL_SCANCODE_LCTRL] || down[SDL_SCANCODE_RCTRL]) && !down[SDL_SCANCODE_LALT] && !down[SDL_SCANCODE_RALT]);
        if (ours && (row == RR_COMBO_QUIT || row == RR_COMBO_RESTART)) rr_options.keyed = row + 1;
    }
    if (rr_options.capture) {
        if (key == SDL_SCANCODE_ESCAPE) {rr_options.capture = 0; return true;}
        if (!rr_options.armed) {
            if (!rr_options_any_down()) rr_options.armed = 1;
            return true;
        }
        if (rr_options.capture % 2 == 1 && key && rr_options.count < 3) {
            bool found = false;
            for (int i = 0; i < rr_options.count; ++i) if (rr_options.pending_key[i] == key) found = true;
            if (!found) rr_options.pending_key[rr_options.count++] = key;
        }
        /* a button, or a trigger pulled past the threshold (L2, R2) */
        const Uint32 pressed = button >= 0 && button < SDL_CONTROLLER_BUTTON_MAX ? 1u << button : rr_options.trigger_press;
        const SDL_JoystickID from = e->type == SDL_CONTROLLERAXISMOTION ? e->caxis.which : e->cbutton.which;
        if (rr_options.capture % 2 == 0 && pressed && !(rr_options.capture_guard && from != rr_options.capture_from)) {
            if (!rr_options.pending_pad) rr_options.capture_pad = from;
            if (rr_options.capture_pad == from) rr_options.pending_pad |= pressed;
        }
        if ((rr_options.count || rr_options.pending_pad) && !rr_options_any_down()) rr_options_capture_done();
        return true;
    }
    /* The press (a button, or a trigger pulled past its threshold) that completes the Options combination on one pad. */
    const Uint32 pressed = button >= 0 && button < SDL_CONTROLLER_BUTTON_MAX ? 1u << button :
        e->type == SDL_CONTROLLERAXISMOTION ? rr_options.trigger_press : 0;
    (void)menu;
    if (!binding_capture && pressed && (menu_mask & pressed) && (Uint32)rr_options.combo[RR_COMBO_QUIT].pad != menu_mask) {
        const SDL_JoystickID from = e->type == SDL_CONTROLLERAXISMOTION ? e->caxis.which : e->cbutton.which;
        const Uint32 held = rr_options_pad_mask(from);
        if ((held & menu_mask) == menu_mask && !rr_pad_longer(0, menu_mask, held, true)) {
            if (rr_pad_longer(0, menu_mask, held, false)) {rr_options.menu_wait = 1; rr_options.menu_from = from;}
            else rr_options_menu_press(menu_mask);
            return true;
        }
    }
    /* An explicitly assigned quit chord takes priority over host-only
     * shortcuts; ordinary cartridge buttons keep their usual behavior. */
    return !binding_capture && rr_options_component(key,button) &&
        ((key >= SDL_SCANCODE_F1 && key <= SDL_SCANCODE_F12) ||
         key == SDL_SCANCODE_P || button == SDL_CONTROLLER_BUTTON_GUIDE);
}

/* Who holds a whole combination now: 1 the keyboard, 2 + n the n-th pad seen, 0 nobody. */
static int rr_combo_source(const RrCombo *combo) {
    /* keyboard Quit and Restart are never polled: they act at their KEYDOWN (rr_options_event); the other rows' keys are the kit's
     * own keys, at their press (rrhk_hotkey, 16 December 2026): Screenshot alone is polled on the keyboard */
    bool down = combo->key[0] != 0 && combo == &rr_options.combo[RR_COMBO_SHOT];
    for (int i = 0; i < 3; ++i) if (combo->key[i] && !rr_key_held(combo->key[i])) down = false;
    /* a row of the table held whole with more keys that holds Screenshot's own (Screenshot on K, a row on Shift+K) is that press's
     * (third review M1; fourth review: only a row around Screenshot's keys, a Fast forward held elsewhere does not stop F10) */
    for (int c = 0; c < RR_COMBO_ROWS && down; ++c) {
        if (c == RR_COMBO_QUIT || c == RR_COMBO_RESTART || c == RR_COMBO_SHOT || !rr_options.combo[c].key[0] ||
            rr_key_count(rr_options.combo[c].key) <= rr_key_count(combo->key)) continue;
        bool whole = true, around = true;
        for (int i = 0; i < 3; ++i) if (rr_options.combo[c].key[i] && !rr_key_held(rr_options.combo[c].key[i])) whole = false;
        for (int i = 0; i < 3; ++i) {
            if (!combo->key[i]) continue;
            bool in = false;
            for (int j = 0; j < 3; ++j) in |= rr_key_alike(combo->key[i], rr_options.combo[c].key[j]);
            around &= in;
        }
        if (whole && around) down = false;
    }
    int source = down ? 1 : 0;
    for (int i = 0; i < 4; ++i)
        if (combo->pad && (rr_options.pads[i].mask & (Uint32)combo->pad) == (Uint32)combo->pad) source = i + 2;
    return source;
}

/* The same, while no longer combination of that pad is held whole; once one was, this one waits to be let go. */
static int rr_combo_live(RrCombo *combo) {
    const int source = rr_combo_source(combo);
    if (!source) {combo->blocked = 0; return 0;}
    if (source >= 2 && rr_pad_longer(0, (Uint32)combo->pad, rr_options.pads[source - 2].mask, true)) combo->blocked = 1;
    return combo->blocked ? 0 : source;
}

/* The longest hold of a row that holds `pad` and more buttons (Quit, Restart, the quick ones...), 0: none, or only presses. */
static Uint64 rr_pad_longer_hold(Uint32 pad) {
    Uint64 most = 0;
    for (int c = 0; c < RR_COMBO_ROWS; ++c) {
        const Uint32 other = (Uint32)rr_options.combo[c].pad;
        if (pad && other != pad && (other & pad) == pad && rr_combo_info[c].hold_ms > most) most = rr_combo_info[c].hold_ms;
    }
    return most;
}
/* A keyboard Quit or Restart pressed since the last frame: read first, and gone whatever becomes of it (third review, 2 and 3). The host
 * polls both at every frame, so that a press never waits for a later one. */
static bool rr_options_keyed(int index) {
    if (rr_options.keyed != index + 1) return false;
    rr_options.keyed = 0;
    return rr_options.focused && !rr_options.capture;
}
static bool rr_options_quit(int menu) {
    (void)menu;
    RrCombo *quit = &rr_options.combo[RR_COMBO_QUIT];
    if (rr_options_keyed(RR_COMBO_QUIT)) return true;
    if (!rr_options.focused || rr_options.capture || rr_options.suppressed) {
        quit->held = 0;
        if (!rr_options_any_down()) rr_options.suppressed = 0;
        return false;
    }
    const int source = rr_combo_live(quit);
    if (!source) {quit->held = 0; return false;}
    if (quit->held != source) {quit->held = source; quit->hold = SDL_GetTicks64();}
    /* inside a longer combination of the pad: not before that row's hold (review, 3) */
    const Uint64 longer = source >= 2 ? rr_pad_longer_hold((Uint32)quit->pad) : 0;
    const Uint64 hold = rr_combo_hold_ms(RR_COMBO_QUIT, source);
    return SDL_GetTicks64() - quit->hold >= (longer > hold ? longer : hold);
}

/* Restart, Quick save, Quick load (and the look and the display mode): each fires once after its hold of the whole combination (the
 * pad's; at the press on the keyboard), then re-arms only when it is released. Hosts poll them every frame. A press (no hold) inside a longer combination of the pad fires when it is let go (D44). */
static bool rr_options_fired(int index) {
    RrCombo *combo = &rr_options.combo[index];
    if (rr_options_keyed(index)) return true;        /* Restart on the keyboard */
    if (!rr_options.focused || rr_options.capture) {combo->held = combo->waiting = combo->late = 0; return false;}
    if (rr_options.suppressed && !rr_options_any_down()) rr_options.suppressed = 0;
    const int source = rr_combo_live(combo);
    if (!source) {
        const Uint64 held_for = SDL_GetTicks64() - combo->hold;
        /* a press inside a longer combination acts when it is let go; a held one too, if it was held its time (review, 3) */
        const bool tap = !combo->blocked && !combo->fired && combo->held &&
                         (combo->waiting || (combo->late && held_for >= rr_combo_info[index].hold_ms));
        if (combo->held && !combo->fired && !combo->blocked && !tap && held_for >= RR_COMBO_BRUSH_MS) rr_options.let_go = index + 1;
        combo->held = combo->waiting = combo->late = 0;
        return tap;
    }
    /* A combination still held after a binding capture or a menu never fires. */
    if (rr_options.suppressed) {combo->held = source; combo->fired = 1; combo->waiting = combo->late = 0; return false;}
    if (combo->held != source) {
        const bool inside = source >= 2 && rr_pad_longer(0, (Uint32)combo->pad, 0, false);
        combo->held = source; combo->hold = SDL_GetTicks64();
        combo->fired = 0;
        combo->waiting = !rr_combo_hold_ms(index, source) && inside;
        combo->late = rr_combo_hold_ms(index, source) && inside;
    }
    if (combo->fired || combo->waiting) return false;
    /* held inside a longer combination: at the release (above), or once it was held as long as the longer row's hold, if that row is held */
    const Uint64 hold = rr_combo_hold_ms(index, source), longer = combo->late ? rr_pad_longer_hold((Uint32)combo->pad) : 0;
    if (combo->late && !longer) return false;
    if (SDL_GetTicks64() - combo->hold < (longer > hold ? longer : hold)) return false;
    combo->fired = 1;
    return true;
}
static bool rr_options_restart(int menu) {(void)menu; return rr_options_fired(RR_COMBO_RESTART);}
static bool rr_options_quick_save(int menu) {(void)menu; return rr_options_fired(RR_COMBO_SAVE);}
static bool rr_options_quick_load(int menu) {(void)menu; return rr_options_fired(RR_COMBO_LOAD);}
static bool rr_options_screenshot(int menu) {(void)menu; return rr_options_fired(RR_COMBO_SHOT);}
static bool rr_options_autofire(int menu) {(void)menu; return rr_options_fired(RR_COMBO_FIRE);}
static bool rr_options_look(int menu) {(void)menu; return rr_options_fired(RR_COMBO_LOOK);}
static bool rr_options_display(int menu) {(void)menu; return rr_options_fired(RR_COMBO_MODE);}
static bool rr_options_frame(int menu) {(void)menu; return rr_options_fired(RR_COMBO_FRAME);}
static bool rr_options_look_back(int menu) {(void)menu; return rr_options_fired(RR_COMBO_BACK);}
static bool rr_options_swap(int menu) {(void)menu; return rr_options_fired(RR_COMBO_SWAP);}
/* 1.7.6: Max speed toggles on the press (no hold); Fast forward lasts while the whole combination is held. */
static bool rr_options_max_speed(int menu) {(void)menu; return rr_options_fired(RR_COMBO_MAX);}
static bool rr_options_fast_forward(int menu) {
    (void)menu;
    RrCombo *combo = &rr_options.combo[RR_COMBO_FAST];
    if (!rr_options.focused || rr_options.capture) {combo->held = 0; return false;}
    combo->held = rr_combo_live(combo);      /* at once: a longer combination stops it when it is complete */
    return combo->held != 0;
}
/* D53: Rewind lasts while its whole combination is held, as Fast forward. */
static bool rr_options_rewind(int menu) {
    (void)menu;
    RrCombo *combo = &rr_options.combo[RR_COMBO_REWIND];
    if (!rr_options.focused || rr_options.capture) {combo->held = 0; return false;}
    combo->held = rr_combo_live(combo);
    return combo->held != 0;
}
#endif
