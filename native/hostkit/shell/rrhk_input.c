/* Bindings, preferences file, controllers and the pad word of each player.
 * One implementation for every machine; the machine only lists its actions. */
#ifndef SDL_MAIN_HANDLED
#define SDL_MAIN_HANDLED
#endif
#include <SDL.h>
#include <stdlib.h>
#include <string.h>
#include <wctype.h>
#ifndef _WIN32
#include <sys/stat.h>
#endif
#include "platform_io.h"
#include "hostkit/hostkit_home.h"   /* a bundle's game keeps its files in the bundle's datas (docs/BUNDLES.md) */
#include "retro_keyboard.h"
#include "autofire.h"
#include "display_settings.h"
#include "runtime_i18n.h"
#include "retro_menu.h"
#include "hostkit/hostkit_internal.h"
#include "hostkit/hostkit_session.h"

RrhkUi rrhk;
#include "rrhk_light.inc"     /* D61: a pad's light, set once as it opens (shared with the converter's bridge, player_gamepad.c) */
static int pad_light = RR_PAD_LIGHT_ORANGE;     /* [Manettes] pad_light in the base file: this PC's choice */
static RrAutofire fire_state[RRHK_MAX_PLAYERS][RRHK_MAX_ACTIONS];

RrhkUi *rrhk_ui(void) { return &rrhk; }
const char *rrhk_tr(const char *english, const char *french) {
    return rr_translate(rrhk.language, english, french);
}

/* A machine reset or load forgets which buttons were already held down. */
void rrhk_autofire_reset(void) { memset(fire_state, 0, sizeof fire_state); }

/* Default keys of players 3 and 4 when the adapter lists none for them (a board with more players than the two keyboard layouts
 * of player 1 and 2): free physical keys at the same place on QWERTY, AZERTY and QWERTZ (1.7.6), clear of player 1's keys (S D F
 * and E R T since 1.7.6), player 2's numeric keypad and the kit's keys (function keys, Esc, Enter, Shift, Tab, `, M, P, the
 * arrows). Directions, the first three buttons (FACE, in table order), Start and the button player 1 has on Shift (Coin, Select,
 * Mode); the arcade convention puts Start 3-4 on 3 and 4 and their coins on 7 and 8. F2 binds the rest. 1.7.6: player 3 takes
 * the block player 4 had (I K J L, U O N), player 4 G B V H (up, down, left, right) with C, X and 9. */
enum { EXTRA_BUTTONS = 3 };
static const struct { SDL_Scancode up, down, left, right, button[EXTRA_BUTTONS], start, coin; } extra_keys[RRHK_MAX_PLAYERS - 2] = {
    {SDL_SCANCODE_I, SDL_SCANCODE_K, SDL_SCANCODE_J, SDL_SCANCODE_L, {SDL_SCANCODE_U, SDL_SCANCODE_O, SDL_SCANCODE_N}, SDL_SCANCODE_3, SDL_SCANCODE_7},
    {SDL_SCANCODE_G, SDL_SCANCODE_B, SDL_SCANCODE_V, SDL_SCANCODE_H, {SDL_SCANCODE_C, SDL_SCANCODE_X, SDL_SCANCODE_9}, SDL_SCANCODE_4, SDL_SCANCODE_8}};

static bool kit_key[RRHK_MAX_PLAYERS][RRHK_MAX_ACTIONS];   /* the key is one of these defaults, not the adapter's or the player's */
static bool saved_button[RRHK_MAX_PLAYERS][RRHK_MAX_ACTIONS];   /* D48: the same, of a pad button */
static bool saved_key[RRHK_MAX_PLAYERS][RRHK_MAX_ACTIONS]; /* 1.7.6: the key was read from the preferences (the player's choice) */

#include "rrhk_place.inc"     /* D73: a default button stands by its place on the pad in hand */

static bool key_listed(SDL_Scancode key) {
    for (int p = 0; p < RRHK_MAX_PLAYERS; ++p) for (int a = 0; a < RRHK_MAX_ACTIONS; ++a) if (rrhk.keys[p][a] == key) return true;
    return false;
}

static void extra_player_keys(const RrhkMachine *m, int p) {
    for (int a = 0; a < m->action_count; ++a) if (rrhk.keys[p][a] != SDL_SCANCODE_UNKNOWN) return;   /* the adapter chose */
    int face = 0;
    bool coin = false;
    for (int a = 0; a < m->action_count; ++a) {
        const RrhkAction *action = &m->actions[a];
        SDL_Scancode key = SDL_SCANCODE_UNKNOWN;
        if (a == m->up) key = extra_keys[p - 2].up;
        else if (a == m->down) key = extra_keys[p - 2].down;
        else if (a == m->left) key = extra_keys[p - 2].left;
        else if (a == m->right) key = extra_keys[p - 2].right;
        else if (a == m->start) key = extra_keys[p - 2].start;
        else if (action->group == RRHK_FACE) { if (face < EXTRA_BUTTONS) key = extra_keys[p - 2].button[face]; ++face; }
        /* Select, Coin or Mode: the action player 1 has on Shift (CONTROLS.md); a host action (bit 0) gets none. */
        else if (action->bit && !coin && rr_keyboard_shift_twin(action->key[0]) != SDL_SCANCODE_UNKNOWN) {
            key = extra_keys[p - 2].coin; coin = true;
        }
        if (key != SDL_SCANCODE_UNKNOWN && !key_listed(key)) { rrhk.keys[p][a] = key; kit_key[p][a] = true; }
    }
}

/* Once player 1's letters follow the layout and the saved bindings are read: a default of players 3 and 4 that another binding
 * now uses (a key saved before these defaults existed, a letter of player 1 on another layout) is dropped, never shared. */
static void drop_shadowed_extras(const RrhkMachine *m);
/* 1.7.6: any default (the adapter's or the kit's) that a saved binding uses is dropped, never shared: a player's choice saved
 * before the defaults moved (S D F E R T) keeps its key, and the default it now meets has none (F2 binds it again). */
/* D51: the Stick dead zone row's default, percent: the machine's own, 0 (the raw sticks) when it says nothing or something out of range. */
static int machine_deadzone(const RrhkMachine *m) {
    return m && m->stick_deadzone > 0 && m->stick_deadzone <= RRHK_DEADZONE_MAX ? m->stick_deadzone : 0;
}
static void drop_shadowed_defaults(const RrhkMachine *m) {
    for (int p = 0; p < m->table_players && p < RRHK_MAX_PLAYERS; ++p) for (int a = 0; a < m->action_count; ++a) {
        if (saved_key[p][a] || rrhk.keys[p][a] == SDL_SCANCODE_UNKNOWN) continue;
        for (int q = 0; q < m->table_players && q < RRHK_MAX_PLAYERS; ++q) for (int b = 0; b < m->action_count; ++b)
            if ((q != p || b != a) && saved_key[q][b] && rrhk.keys[q][b] == rrhk.keys[p][a]) { rrhk.keys[p][a] = SDL_SCANCODE_UNKNOWN; kit_key[p][a] = false; }
    }
}
static void drop_shadowed_extras(const RrhkMachine *m) {
    for (int p = 2; p < m->table_players && p < RRHK_MAX_PLAYERS; ++p) for (int a = 0; a < m->action_count; ++a) {
        if (!kit_key[p][a] || rrhk.keys[p][a] == SDL_SCANCODE_UNKNOWN) continue;
        for (int q = 0; q < m->table_players && q < RRHK_MAX_PLAYERS; ++q) for (int b = 0; b < m->action_count; ++b)
            if ((q != p || b != a) && !kit_key[q][b] && rrhk.keys[q][b] == rrhk.keys[p][a]) { rrhk.keys[p][a] = SDL_SCANCODE_UNKNOWN; kit_key[p][a] = false; }
    }
}

/* The bindings a first start gives: the adapter's table, player 1's pad layout for players it leaves empty, the kit's keys of
 * players 3 and 4. Player 1's letters follow the layout once SDL's video runs (rrhk_load_bindings, default_letters). */
static void default_bindings(const RrhkMachine *machine) {
    memset(rrhk.keys, 0, sizeof rrhk.keys);
    memset(rrhk.buttons, 0, sizeof rrhk.buttons);
    memset(kit_key, 0, sizeof kit_key);
    for (int p = 0; p < RRHK_MAX_PLAYERS; ++p) for (int a = 0; a < machine->action_count; ++a) {
        rrhk.keys[p][a] = machine->actions[a].key[p];
        rrhk.buttons[p][a] = machine->actions[a].pad[p];
    }
    /* Pads are laid out alike: a player whose buttons the adapter leaves empty (every one 0, SDL's A) gets player 1's, so raising
     * a machine's player count never maps all its actions to A. A column the adapter wrote (CPS-1's PADS) stays as it is. */
    for (int p = 1; p < RRHK_MAX_PLAYERS; ++p) {
        bool empty = machine->action_count > 1;
        for (int a = 0; a < machine->action_count; ++a) if (machine->actions[a].pad[p] != 0) empty = false;
        if (empty) for (int a = 0; a < machine->action_count; ++a) rrhk.buttons[p][a] = rrhk.buttons[0][a];
    }
    memcpy(place, rrhk.buttons, sizeof place);
    for (int p = 2; p < machine->table_players && p < RRHK_MAX_PLAYERS; ++p) extra_player_keys(machine, p);
}
static void default_letters(const RrhkMachine *m) {
    for (int a = 0; a < m->action_count; ++a)
        if (m->actions[a].letter) rrhk.keys[0][a] = rr_keyboard_letter(m->actions[a].letter, m->actions[a].key[0]);
}

void rrhk_bind(const RrhkMachine *machine) {
    rrhk.machine = machine;
    memset(placed, 0, sizeof placed); memset(gun_placed, 0, sizeof gun_placed);      /* rrhk_load_bindings says which are the kit's */
    rr_words_add(machine->words, machine->word_count);      /* its own words, after the shell's catalogue (P4) */
    default_bindings(machine);
    if (machine->video_section) swprintf(rrhk.video_section, 64, L"%ls", machine->video_section);
    else swprintf(rrhk.video_section, 64, L"%ls.Video", machine->ini_section);
    if (machine->pointer_section) swprintf(rrhk.pointer_section, 64, L"%ls", machine->pointer_section);
    else swprintf(rrhk.pointer_section, 64, L"%ls.Gun", machine->ini_section);
    rrhk.pointer_shape = rrhk.pointer_color = 0;
    rrhk.pointer_size = 3;
    rrhk.pointer_turbo = 1;
    /* 28 November 2026: the pad aims the gun; A fires, B shoots off the screen (or is the gun's own second button, Y then shoots
     * off the screen), L1 held is precise. A game where the gun is only an option keeps its pad: aiming Off until F2 says so. */
    rrhk.pointer_speed = machine->pointer_optional ? 0 : 5;
    memcpy(rrhk.pointer_pad, gun_table, sizeof gun_table);
    /* D47: the gyro off, the touchpad on where the pad has one by itself (a Bluetooth Sony pad only on the player's word: full_mode) */
    rrhk.gyro = 0; rrhk.gyro_hold = -1; rrhk.gyro_invert = 0; rrhk.gyro_recentre = -1; rrhk.touchpad = 5; rrhk.full_mode = 0;
    rrhk.gyro_speed_before = -1;
    rrhk.audio_volume = 100; rrhk.audio_muted = 0; rrhk.audio_device[0] = 0;
    rrhk.max_speed = rrhk.fast_hold = 0;
    /* 1.7.0: the machine's dead zone (D51; 0, the raw sticks, unless it says), every graphics option at its default (the reference
     * setting), vibration on. */
    for (int p = 0; p < RRHK_MAX_PLAYERS; ++p) rrhk.deadzone[p] = machine_deadzone(machine);
    memset(rrhk.gfx, 0, sizeof rrhk.gfx);
    for (int i = 0; i < machine->gfx_option_count && i < RRHK_MAX_GFX_OPTIONS; ++i) rrhk.gfx[i] = machine->gfx_options[i].def;
    rrhk.gfx_row = 0;
    rrhk.rumble = 1;
}

/* The machine's former preferences file (RrhkMachine.legacy_ini), beside the executable. It is read only while datas holds
 * no Retro-Recomp.ini, and copied to it before the first write (the copy-before-first-write rule of the Master System host). */
static wchar_t legacy_file[32768];

/* ---- Custom settings per game (docs/HOST_KIT.md, decision D36) ----
 * Retro-Recomp's launch names a profile: it starts the game with RETRO_RECOMP_SETTINGS=<file name>, a bare name looked up in
 * datas/profiles/ of the game's own folder; without it the game follows its own switch (rrhk_profile_switch.inc). Then every setting is read from and written to that file, except the base-only
 * keys (rrhk_base_file: the interface language, which gamepad is which player, the audio output device; F12 recording and
 * the Neo Geo AES/MVS key, read by the game's own code, never leave the base file either). Without the variable nothing
 * changes: the machine's datas/Retro-Recomp.ini, as before. A multiplayer session ignores the variable (every seat keeps the
 * machine's settings). A named profile that is missing, or a name that is refused, gives the base file and a short notice; a
 * profile that cannot be written says "Config unavailable" and is never replaced by the base file. */
static wchar_t base_file[32768], base_read[32768];
static int profile_state = RRHK_PROFILE_NONE;

/* A bare file name only: no separator, drive or stream colon, no wildcard or control character, not "." or "..", no trailing
 * dot or space (Windows drops them, so two names would be one file), no Windows device name (CON, NUL, COM1...). */
bool rrhk_profile_name_ok(const wchar_t *name) {
    if (!name || !name[0]) return false;
    const size_t n = wcslen(name);
    if (n > 200) return false;
    for (const wchar_t *c = name; *c; ++c)
        if (*c < 32 || *c == 127 || wcschr(L"/\\:*?\"<>|", *c)) return false;
    if (!wcscmp(name, L".") || !wcscmp(name, L"..") || name[n - 1] == L'.' || name[n - 1] == L' ') return false;
    static const wchar_t *const devices[] = {L"CON", L"PRN", L"AUX", L"NUL", L"COM", L"LPT", L"CONIN$", L"CONOUT$"};
    size_t stem = wcscspn(name, L".");
    while (stem > 0 && name[stem - 1] == L' ') --stem;
    for (int d = 0; d < (int)(sizeof devices / sizeof devices[0]); ++d) {
        const size_t len = wcslen(devices[d]);
        const bool numbered = d == 4 || d == 5;
        if (stem != len + (numbered ? 1 : 0)) continue;
        bool same = true;
        for (size_t i = 0; i < len && same; ++i) same = towupper(name[i]) == (wint_t)devices[d][i];
        if (same && (!numbered || (name[len] >= L'0' && name[len] <= L'9'))) return false;
    }
    return true;
}

/* The profile is a regular file: a folder named like it (rr_exists alone accepts one) is no profile, every write to it would
 * fail. */
static bool profile_file(const wchar_t *path) {
#ifdef _WIN32
    const DWORD a = GetFileAttributesW(path);
    return a != INVALID_FILE_ATTRIBUTES && !(a & FILE_ATTRIBUTE_DIRECTORY);
#else
    static char utf8[32768];
    struct stat st;
    return rr_to_utf8(path, utf8, sizeof utf8) && stat(utf8, &st) == 0 && S_ISREG(st.st_mode);
#endif
}

/* Where the variable points: RRHK_PROFILE_ACTIVE with the profile's path in `out`, or why the base file stays. Pure but for
 * the one look at the profile (profile_file). */
int rrhk_profile_resolve(const wchar_t *datas, const wchar_t *name, bool session, wchar_t *out, size_t cap) {
    if (out && cap) out[0] = 0;
    if (!name || !name[0]) return RRHK_PROFILE_NONE;
    if (session) return RRHK_PROFILE_SESSION;
    if (!out || !datas || !datas[0] || !rrhk_profile_name_ok(name)) return RRHK_PROFILE_REFUSED;
    if (rr_wide_copy(out, cap, datas) || rr_wide_append(out, cap, RR_SLASH_W L"profiles" RR_SLASH_W) || rr_wide_append(out, cap, name)) {
        out[0] = 0;
        return RRHK_PROFILE_REFUSED;
    }
    if (!profile_file(out)) { out[0] = 0; return RRHK_PROFILE_MISSING; }
    return RRHK_PROFILE_ACTIVE;
}

/* The variable as the launcher wrote it: the wide environment on Windows (a name in any script), UTF-8 elsewhere. A value
 * too long or not text stands as a refused name. */
static bool profile_variable(wchar_t *out, size_t cap) {
    out[0] = 0;
#ifdef _WIN32
    const wchar_t *value = _wgetenv(RRHK_PROFILE_ENV_W);
    if (!value || !value[0]) return false;
    if (rr_wide_copy(out, cap, value)) { out[0] = L'/'; out[1] = 0; }
#else
    const char *value = getenv(RRHK_PROFILE_ENV);
    if (!value || !value[0]) return false;
    if (strlen(value) >= cap || !rr_from_utf8(value, out, cap)) { out[0] = L'/'; out[1] = 0; }
#endif
    return true;
}

/* Built small rather than fast by clang, as the menu is: none of it is in a frame's work. */
#ifdef __clang__
#pragma clang attribute push(__attribute__((minsize)), apply_to = function)
#endif
#include "rrhk_profile_switch.inc"      /* the F2 switch and the game's own profile (D36, 3 December 2026) */
#ifdef __clang__
#pragma clang attribute pop
#endif

void rrhk_settings_path(void) {
    legacy_file[0] = 0;
    profile_state = RRHK_PROFILE_NONE;
    base_file[0] = base_read[0] = 0;
    if (!rr_home_directory(rrhk.data_dir, 32600)) { rrhk.ini_file[0] = rrhk.read_file[0] = 0; return; }
    rr_wide_copy(rrhk.ini_file, 32768, rrhk.data_dir);
    if (rrhk.machine->legacy_ini) {
        rr_wide_copy(legacy_file, 32768, rrhk.data_dir);
        rr_wide_append(legacy_file, 32768, RR_SLASH_W);
        rr_wide_append(legacy_file, 32768, rrhk.machine->legacy_ini);
    }
    rr_wide_append(rrhk.data_dir, 32768, RR_SLASH_W L"datas");
    rr_wide_append(rrhk.ini_file, 32768, RR_SLASH_W L"datas" RR_SLASH_W L"Retro-Recomp.ini");
    rr_wide_copy(rrhk.read_file, 32768, legacy_file[0] && !rr_exists(rrhk.ini_file) && rr_exists(legacy_file) ? legacy_file : rrhk.ini_file);
    rr_wide_copy(base_file, 32768, rrhk.ini_file);
    rr_wide_copy(base_read, 32768, rrhk.read_file);
    static wchar_t name[1024], profile[32768];
    own_profile_path();
    const char *session = getenv(RRHK_SESSION_ENV);
    const bool in_session = session && session[0];
    /* the F2 switch made under the variable wins over it (rrhk_profile_switch.inc) */
    if (!in_session && profile_chosen()) {
        if (profile_choice && profile_file(profile_current)) {
            profile_state = RRHK_PROFILE_ACTIVE;
            rr_wide_copy(rrhk.ini_file, 32768, profile_current);
            rr_wide_copy(rrhk.read_file, 32768, profile_current);
        }
        return;
    }
    if (!profile_variable(name, 1024)) {
        /* No variable: the game's own profile when its switch is on (a start by double-click or by a launcher follows it too),
         * unless the launch asked for the console's settings */
        if (!in_session && !profile_shared_asked() && own_profile[0] && profile_file(own_profile) && profile_enabled(own_profile)) {
            profile_state = RRHK_PROFILE_ACTIVE;
            rr_wide_copy(rrhk.ini_file, 32768, own_profile);
            rr_wide_copy(rrhk.read_file, 32768, own_profile);
            rr_wide_copy(profile_current, 32768, own_profile);
            fprintf(stderr, "[host] custom settings: this game's own (switched on)\n");
        }
        return;
    }
    profile_state = rrhk_profile_resolve(rrhk.data_dir, name, in_session, profile, 32768);
    char shown[600];
    if (!rr_to_utf8(name, shown, sizeof shown)) snprintf(shown, sizeof shown, "?");
    switch (profile_state) {
    case RRHK_PROFILE_ACTIVE:
        /* the profile holds everything but the base-only keys; a machine's former file never stands in for it */
        rr_wide_copy(rrhk.ini_file, 32768, profile);
        rr_wide_copy(rrhk.read_file, 32768, profile);
        rr_wide_copy(profile_current, 32768, profile);
        fprintf(stderr, "[host] custom settings: datas/profiles/%s\n", shown);
        break;
    case RRHK_PROFILE_MISSING:
        fprintf(stderr, "[host] custom settings not found (datas/profiles/%s): default settings\n", shown);
        break;
    case RRHK_PROFILE_REFUSED:
        fprintf(stderr, "[host] custom settings refused (not a bare file name): default settings\n");
        break;
    case RRHK_PROFILE_SESSION:
        fprintf(stderr, "[host] custom settings ignored in a multiplayer session: every seat keeps the machine's settings\n");
        break;
    default: break;
    }
}

int rrhk_settings_profile(void) { return profile_state; }
const wchar_t *rrhk_base_file(void) { return base_file; }
const wchar_t *rrhk_base_read_file(void) { return base_read; }

/* Before a write of a base-only key: the folder exists, and a machine's former file becomes the base file. */
bool rrhk_base_write_ready(void) {
    if (!base_file[0]) return false;
    if (!rr_mkdir(rrhk.data_dir) && !rr_exists(rrhk.data_dir)) return false;
    if (legacy_file[0] && !rr_exists(base_file) && rr_exists(legacy_file) && !rr_copy_new(legacy_file, base_file)) return false;
    return true;
}

/* Before any other write, at every write site: the folder exists, and (without a profile) a machine's former file becomes the
 * file that is written. With a profile: the profile still exists. A profile deleted while the game runs is never created again
 * (Windows' WritePrivateProfileString would make it a file of one key, every other setting at its default): the write is
 * refused, "Config unavailable". false: it cannot be written. A profile takes no part in the former file's copy. */
bool rrhk_write_ready(void) {
    if (!rrhk.ini_file[0]) return false;
    if (profile_state != RRHK_PROFILE_ACTIVE) return rrhk_base_write_ready();
    return profile_file(rrhk.ini_file);
}

static void section(wchar_t *out, int p, bool pad) {
    swprintf(out, 64, L"%ls.%ls.Player%d", rrhk.machine->ini_section, pad ? L"Gamepad" : L"Keyboard", p + 1);
}

/* Where a binding lives: the kit's section and the action's own name, or, for a machine that keeps the layout
 * of its earlier host (X68000, divergence 14 pending), [<ini_section>] and p<player>_key<index> / p<player>_pad<index>. */
static void binding_entry(wchar_t *sec, wchar_t *key, int p, int action, bool pad) {
    if (rrhk.machine->indexed_bindings) {
        swprintf(sec, 64, L"%ls", rrhk.machine->ini_section);
        swprintf(key, 48, pad ? L"p%d_pad%d" : L"p%d_key%d", p, action);
    } else {
        section(sec, p, pad);
        swprintf(key, 48, L"%ls", rrhk.machine->actions[action].ini_key);
    }
}
/* The second gamepad page of a console (RrhkMachine.second_pad_page): the CPS games with six buttons, whose layout is not that of the others.
 * What it reads until it has entries of its own is the page they all shared before 1.20.0, so a choice made then is kept. The first change made to
 * either page writes it whole as it reads at that moment: a change of one page then never reaches the other. */
static bool second_own[RRHK_MAX_PLAYERS];      /* it has entries of its own in the file in use */
static void second_entry(wchar_t *sec, wchar_t *key, int p, int action) {
    section(sec, p, true);
    swprintf(key, 48, L"%ls%ls", rrhk.machine->second_pad_page, rrhk.machine->actions[action].ini_key);
}
static bool second_present(int p, const wchar_t *file) {
    enum { ABSENT = PAD_DEFAULT - 1 };         /* « the default » is an entry: a page given back to the kit is still its own */
    wchar_t sec[64], key[48];
    for (int a = 0; rrhk.machine->second_pad_page && file[0] && a < rrhk.machine->action_count; ++a) {
        second_entry(sec, key, p, a);
        if (rr_ini_int(sec, key, ABSENT, file) != ABSENT) return true;
    }
    return false;
}
static void second_give(int p) {               /* the file can be written (rrhk_write_ready) */
    if (!rrhk.machine->second_pad_page || second_own[p]) return;
    second_own[p] = true;
    if (second_present(p, rrhk.ini_file)) return;
    wchar_t sec[64], key[48], value[16];
    if (!rrhk_write_ready()) return;
    for (int a = 0; a < rrhk.machine->action_count; ++a) {
        binding_entry(sec, key, p, a, true);
        swprintf(value, 16, L"%d", rr_ini_int(sec, key, PAD_DEFAULT, rrhk.ini_file));
        second_entry(sec, key, p, a);
        rr_ini_set(sec, key, value, rrhk.ini_file);
    }
}

static void load_choice(int p);
static void load_capabilities(void);
static void wheel_load_actions(void);      /* rrhk_wheel.inc, below: wheels and pedals (D40) */
static void wheel_map_known(void);
static void wheel_follow(void);
static void wheel_close(void);
static const wchar_t *autofire_section(void) { return rrhk.machine->autofire_section ? rrhk.machine->autofire_section : L"Manettes"; }

/* A saved combination (D44): the buttons this kit knows; none of them, the default stays. */
static void rrhk_combo_load(int p, int action, int value) {
    const unsigned pad = (unsigned)value & (((1u << SDL_CONTROLLER_BUTTON_MAX) - 1u) | RRHK_COMBO_L2 | RRHK_COMBO_R2);
    if (pad) rrhk.buttons[p][action] = (SDL_GameControllerButton)(RRHK_PAD_COMBO | (int)pad);
}
/* D65: the picture's size, a pair for the window and a pair for the full screen (a size framed in full screen would cut the picture in
 * a window of its shape). The two first names are the full screen's: a file with one pair is read as its. */
static const wchar_t *const fit_keys[4] = {L"fit_width", L"fit_height", L"fit_window_width", L"fit_window_height"};
static unsigned fit_changed;        /* one bit per key: set on the bar, not written yet */
static int *fit_value(int i) { return i & 1 ? &rrhk.fit_h[i < 2] : &rrhk.fit_w[i < 2]; }
static void fit_reset(void) { for (int i = 0; i < 4; ++i) *fit_value(i) = 100; fit_changed = 0; }
/* D68 (Arthur, 15 December 2026: « ça serait dommage que ça soit appliqué sur toutes les consoles et qu'on doive le refaire à chaque
 * fois »): a Frame is this game's. [<Console>.Frame] g<hash of the game's name> = "full width, full height, window width, window height" in
 * the base file (base-only: never copied into a D36 profile), 0 0 for a pair never framed, which keeps the size of the settings in use
 * (shared or this game's, D36); a framed pair is read over them. While the pair the player is in is framed, the bar edits it; « Normal
 * size » clears it (« 0 0 0 0 » once neither pair is framed). In a multiplayer match too: display only, this PC's base file, never sent. */
static bool fit_game_pair[2];       /* [0] the full screen's, [1] the window's */
static int fit_pair(int i) { return i < 2 ? 0 : 1; }
static int fit_pair_now(void) {
    if (RRHK_NO_WINDOW) {      /* Android: the second pair is the screen held upright, where a size made for the wide one would cut the picture */
        SDL_DisplayMode screen;      /* not the window: the game's room is wide on an upright screen too */
        return !SDL_GetDesktopDisplayMode(0, &screen) && screen.h > screen.w;
    }
    return rrhk.fullscreen ? 0 : 1;
}
static void fit_game_section(wchar_t *out, size_t cap) { swprintf(out, cap, L"%ls.Frame", rrhk.machine->ini_section); }
static void fit_scope_load(int pair) {
    for (int i = 0; i < 4; ++i) {                                                             /* D65 */
        if (pair >= 0 && fit_pair(i) != pair) continue;
        const int size = rrhk.read_file[0] ? rr_ini_int(rrhk.video_section, fit_keys[i], 100, rrhk.read_file) : 100;
        *fit_value(i) = size >= RRHK_FIT_MIN && size <= RRHK_FIT_MAX ? size : 100;
    }
}
static void fit_game_load(void) {
    wchar_t section[96], name[64], value[96];
    int sizes[4];
    fit_game_pair[0] = fit_game_pair[1] = false;
    if (!rrhk_game_key(name, 64)) return;
    fit_game_section(section, 96);
    rr_ini_get(section, name, L"", value, 96, rrhk_base_read_file());
    if (swscanf(value, L"%d %d %d %d", &sizes[0], &sizes[1], &sizes[2], &sizes[3]) != 4) return;
    for (int pair = 0; pair < 2; ++pair) {           /* each pair 0 0 (not framed) or both in range; anything else: none at all */
        const int a = sizes[2 * pair], b = sizes[2 * pair + 1];
        if ((a || b) && (a < RRHK_FIT_MIN || a > RRHK_FIT_MAX || b < RRHK_FIT_MIN || b > RRHK_FIT_MAX)) return;
    }
    for (int pair = 0; pair < 2; ++pair) if (sizes[2 * pair]) {
        *fit_value(2 * pair) = sizes[2 * pair]; *fit_value(2 * pair + 1) = sizes[2 * pair + 1];
        fit_game_pair[pair] = true;
    }
}
static bool fit_game_write(void) {
    wchar_t section[96], name[64], value[96];
    if (!rrhk_game_key(name, 64) || !rrhk_base_write_ready()) return false;
    fit_game_section(section, 96);
    /* nothing framed: « 0 0 0 0 » (deleting the key needs platform_io.c, a game file) */
    int v[4];
    for (int i = 0; i < 4; ++i) v[i] = fit_game_pair[fit_pair(i)] ? *fit_value(i) : 0;
    swprintf(value, 96, L"%d %d %d %d", v[0], v[1], v[2], v[3]);
    return rr_ini_set(section, name, value, rrhk_base_file()) != 0;
}
bool rrhk_fit_game(void) { return fit_game_pair[fit_pair_now()]; }
/* The pair the player is in is this game's from now on (a Frame); false: no name or the base file refused it (the size stays
 * in the settings in use, as before D68). */
bool rrhk_fit_game_keep(void) {
    const int pair = fit_pair_now();
    const bool was = fit_game_pair[pair];
    fit_game_pair[pair] = true;
    if (!fit_game_write()) { fit_game_pair[pair] = was; return false; }
    fit_changed &= ~(pair ? 12u : 3u);
    return true;
}
/* « Normal size » on a framed pair: the framing goes, the size of the settings in use comes back. */
bool rrhk_fit_game_clear(void) {
    const int pair = fit_pair_now();
    if (!fit_game_pair[pair]) return true;
    fit_game_pair[pair] = false;
    if (!fit_game_write()) { fit_game_pair[pair] = true; return false; }
    fit_changed &= ~(pair ? 12u : 3u);
    fit_scope_load(pair);
    return true;
}

void rrhk_load_bindings(void) {
    const RrhkMachine *m = rrhk.machine;
    /* Resolve letters after SDL video initialization, before loading physical
     * bindings saved by the user. W must mean W on AZERTY and QWERTY alike. */
    default_letters(m);
    rrhk_settings_path();
    /* D35: the looks' styles start from the machine's (an arcade board's monitor) and the real screen */
    const int crt_default = m->crt_style >= 0 && m->crt_style < RR_CRT_STYLES ? m->crt_style : RR_CRT_SOFT;
    rrhk.fullscreen_last = 1;
    if (RRHK_NO_WINDOW) rrhk.fullscreen = rrhk.fullscreen_last = RRHK_FIRST_DISPLAY;
    rrhk.crt_style = crt_default; rrhk.lcd_style = RR_LCD_REAL; rrhk.crt_picture = RRHK_CRT_PICTURE_INTERNAL; rrhk.crt_curved = 0;
    rrhk.tv_shape = 0;
    rrhk.crt_mask = RRHK_CRT_MASK_FIRST; rrhk.touch_stick = rrhk.touch_gun = 0;
    fit_reset(); fit_game_pair[0] = fit_game_pair[1] = false;
    wheel_load_actions();
    memset(saved_key, 0, sizeof saved_key); memset(saved_button, 0, sizeof saved_button);
    place_reset();
    if (!rrhk.ini_file[0]) { drop_shadowed_extras(m); place_settle(); return; }
    rr_display_load(rrhk.read_file, rrhk.video_section, &rrhk.filter, &rrhk.fullscreen);
    {   /* an unknown value is the default */
        const int crt = rr_ini_int(rrhk.video_section, L"crt_style", crt_default, rrhk.read_file);
        const int lcd = rr_ini_int(rrhk.video_section, L"lcd_style", RR_LCD_REAL, rrhk.read_file);
        rrhk.crt_style = crt >= 0 && crt < RR_CRT_STYLES ? crt : crt_default;
        rrhk.lcd_style = lcd >= 0 && lcd < RR_LCD_STYLES ? lcd : RR_LCD_REAL;
        rrhk.crt_curved = rr_ini_int(rrhk.video_section, L"crt_curved", 0, rrhk.read_file) == 1;      /* a file of 1.15.6 has the filter alone */
        const int picture = rr_ini_int(rrhk.video_section, L"crt_picture", RRHK_CRT_PICTURE_INTERNAL, rrhk.read_file);
        rrhk.crt_picture = picture >= 0 && picture < RRHK_CRT_PICTURES ? picture : RRHK_CRT_PICTURE_INTERNAL;
        const int mask = rr_ini_int(rrhk.video_section, L"crt_mask", RRHK_CRT_MASK_FIRST, rrhk.read_file);
        rrhk.crt_mask = mask >= 0 && mask < RR_CRT_MASKS ? mask : RRHK_CRT_MASK_FIRST;
        rrhk.tv_shape = m->tv_width && rr_ini_int(rrhk.video_section, L"picture_shape", 0, rrhk.read_file) == 1;       /* D74 */
        rrhk.touch_stick = rr_ini_int(rrhk.video_section, L"touch_stick", 0, rrhk.read_file) == 1;
        rrhk.touch_gun = rr_ini_int(rrhk.video_section, L"touch_gun", 0, rrhk.read_file) == 1;
        fit_scope_load(-1);                                                                        /* D65 */
        fit_game_load();                                                                           /* D68: over them */
    }
    if (m->settings_loaded) {
        static SDL_GameControllerButton before[RRHK_MAX_PLAYERS][RRHK_MAX_ACTIONS];
        memcpy(before, rrhk.buttons, sizeof before);
        m->settings_loaded(&rrhk);
        /* D73: a button read in the machine's former file is the player's */
        for (int p = 0; p < RRHK_MAX_PLAYERS; ++p) for (int a = 0; a < m->action_count; ++a) if (rrhk.buttons[p][a] != before[p][a]) saved_button[p][a] = true;
    }
    /* The stretched mode (1.7.4) is only ever written in the kit's key: a machine that reads its former keys in settings_loaded
     * and knows three modes (Master System, Game Gear, Game Boy) keeps it all the same. */
    if (rr_ini_int(rrhk.video_section, L"display_mode", -1, rrhk.read_file) == 3) rrhk.fullscreen = 3;
    if (RRHK_NO_WINDOW && !rrhk.fullscreen) rrhk.fullscreen = RRHK_FIRST_DISPLAY;
    rrhk.fullscreen_last = rr_ini_int(rrhk.video_section, L"fullscreen_mode", 1, rrhk.read_file);        /* D45 */
    if (rrhk.fullscreen) rrhk.fullscreen_last = rrhk.fullscreen;
    if (rrhk.fullscreen_last < 1 || rrhk.fullscreen_last >= RR_DISPLAY_MODES) rrhk.fullscreen_last = 1;
    /* D35: the LCD look is a handheld's; a machine without an LCD screen shows sharp pixels for it. A 3D machine (a graphics
     * page) offers no xBR nor Scale2x (30 Nov 2026): a saved one is sharp pixels too, the file untouched until the row changes. */
    if (!rrhk_filter_offered(rrhk.filter)) rrhk.filter = 0;
    wchar_t sec[64], entry[48];
    /* A stored key 0 or button -1 is "no binding" on every machine: F2 writes it when a swap leaves an action without its key
     * (rrhk_assign), and the Delete of a clearable machine (X68000) writes it too. A missing entry keeps the default. */
    enum { MISSING = PAD_DEFAULT };
    for (int p = 0; p < m->players(); ++p) for (int mode = 0; mode < 2; ++mode) {
        if (mode) second_own[p] = second_present(p, rrhk.read_file);
        for (int a = 0; a < m->action_count; ++a) {
            if (mode && m->on_second_pad_page && second_own[p]) second_entry(sec, entry, p, a);
            else binding_entry(sec, entry, p, a, mode != 0);
            const int value = rr_ini_int(sec, entry, MISSING, rrhk.read_file);
            if (mode && value != MISSING) saved_button[p][a] = true;
            if (mode && RRHK_PAD_IS_COMBO(value) && rrhk_action_combines(a)) rrhk_combo_load(p, a, value);      /* D44 */
            if (mode && ((value >= -1 && value < SDL_CONTROLLER_BUTTON_MAX) ||
                         value == RRHK_PAD_LEFT_TRIGGER || value == RRHK_PAD_RIGHT_TRIGGER || RRHK_PAD_IS_STICK(value)))
                rrhk.buttons[p][a] = (SDL_GameControllerButton)value;
            /* 1.7.6: player 1's saved key still equal to the row's former default (W X C ..., on this layout) is no choice of
             * the player: the new default (S D F ...) stays. A key the player chose is kept. */
            if (!mode && p == 0 && m->actions[a].former_letter && value > 0 &&
                value == (int)rr_keyboard_letter(m->actions[a].former_letter, SDL_SCANCODE_UNKNOWN)) continue;
            if (!mode && value >= 0 && value < SDL_NUM_SCANCODES) {
                rrhk.keys[p][a] = (SDL_Scancode)value; kit_key[p][a] = false; saved_key[p][a] = true;
            }
        }
    }
    drop_shadowed_extras(m);
    drop_shadowed_defaults(m);
    place_settle();
    for (int p = 0; p < m->players(); ++p) load_choice(p);
    /* A machine that read its former preferences in settings_loaded (Game Boy: its own file) has set the language and the
     * autofire these start from; the kit's keys win when present. */
    wchar_t language[12];
    rr_ini_get(L"Interface", L"language", rr_language_wide(rrhk.language), language, 12, base_read);     /* base-only (D36) */
    rrhk.language = rr_language_from_wide(language); rr_language_set(rrhk.language);
    rrhk.autofire = rr_ini_int(autofire_section(), L"autofire", rrhk.autofire != 0, rrhk.read_file) != 0;
    /* A machine that read its former keys in settings_loaded has set the values these start from; the kit's keys win when present. */
    rrhk.pointer_shape = rr_ini_int(rrhk.pointer_section, L"shape", rrhk.pointer_shape, rrhk.read_file);
    if (rrhk.pointer_shape < 0 || rrhk.pointer_shape > 2) rrhk.pointer_shape = 0;
    if (m->pointer) rrhk_border_load();       /* D41: base-only, as the two mice */
    rrhk.pointer_size = rr_ini_int(rrhk.pointer_section, L"size", rrhk.pointer_size, rrhk.read_file);
    if (rrhk.pointer_size < 1 || rrhk.pointer_size > (m->pointer_max ? m->pointer_max : 12)) rrhk.pointer_size = 3;
    rrhk.pointer_color = rr_ini_int(rrhk.pointer_section, L"color", rrhk.pointer_color, rrhk.read_file);
    if (rrhk.pointer_color < 0 || rrhk.pointer_color > 2) rrhk.pointer_color = 0;
    rrhk.pointer_turbo = rr_ini_int(rrhk.pointer_section, L"turbo", rrhk.pointer_turbo, rrhk.read_file) != 0;
    const int speed = rr_ini_int(rrhk.pointer_section, L"pad_speed", rrhk.pointer_speed, rrhk.read_file);
    if (speed >= 0 && speed <= RRHK_GUN_SPEED_MAX) rrhk.pointer_speed = speed;
    {
        static const wchar_t *const keys[RRHK_GUN_PAD_ROLES] = {L"pad_fire", L"pad_aux", L"pad_secondary", L"pad_precise", L"pad_reload"};
        bool saved[RRHK_GUN_PAD_ROLES];
        for (int r = 0; r < RRHK_GUN_PAD_ROLES; ++r) {
            const int button = rr_ini_int(rrhk.pointer_section, keys[r], MISSING, rrhk.read_file);
            saved[r] = button >= (r == RRHK_GUN_PAD_FIRE ? 0 : -1) && button < SDL_CONTROLLER_BUTTON_MAX;
            if (saved[r]) rrhk.pointer_pad[r] = button;
        }
        gun_settle(saved);
    }
    rrhk_motion_load();       /* D47: the gyro and the touchpad, in the same section */
    /* The sound controls (decision D12). A machine that read its former keys in settings_loaded (Game Boy) has set the values
     * these start from. They are kept in [<Console>.Options] beside the audio filter. */
    wchar_t options[64], fallback[300], device[300];
    char text[sizeof rrhk.audio_device];
    swprintf(options, 64, L"%ls.Options", m->ini_section);
    rrhk.audio_volume = rr_ini_int(options, L"audio_volume", rrhk.audio_volume, rrhk.read_file);
    if (rrhk.audio_volume < 0 || rrhk.audio_volume > 200) rrhk.audio_volume = 100;
    rrhk.audio_muted = rr_ini_int(options, L"audio_muted", rrhk.audio_muted, rrhk.read_file) != 0;
    if (!rr_from_utf8(rrhk.audio_device, fallback, 300)) fallback[0] = 0;
    rr_ini_get(options, L"audio_device", fallback, device, 300, base_read);     /* base-only (D36): this PC's output */
    if (rr_to_utf8(device, text, sizeof text)) snprintf(rrhk.audio_device, sizeof rrhk.audio_device, "%s", text);
    load_capabilities();
    {   /* D61: base-only, this PC's choice; a test run leaves the real pads of the PC alone unless it asks for a choice */
        const char *forced = getenv("RETRORECOMP_HOST_PAD_LIGHT");
        wchar_t wide[16];
        char value[16];
        if (forced) pad_light = rr_pad_light_mode(forced);
        else if (getenv("RETRORECOMP_HOST_TEST_FRAMES")) pad_light = RR_PAD_LIGHT_LEAVE;
        else {
            rr_ini_get(L"Manettes", L"pad_light", L"orange", wide, 16, base_read);
            pad_light = rr_pad_light_mode(rr_to_utf8(wide, value, sizeof value) ? value : NULL);
        }
        rr_pad_light_hint(pad_light);
    }
}

/* D48: the « Key » rows came after players had bound their pads. A default button of theirs that another control of this player has, or that a
 * combination uses (Quit, a quick state, Pause...), is dropped, never shared: F2 binds the row again. What the player bound there stays. */
void rrhk_key_rows_settle(void) {
    const RrhkMachine *m = rrhk.machine;
    if (!m->key_rows) return;
    for (int p = 0; p < m->players(); ++p) for (int a = m->key_rows - 1; a < m->action_count; ++a) {
        const int button = (int)rrhk.buttons[p][a];
        if (saved_button[p][a] || button < 0 || button >= SDL_CONTROLLER_BUTTON_MAX) continue;
        bool used = p == 0 && (rrhk_combo_buttons() >> button & 1u);
        for (int b = 0; b < m->action_count && !used; ++b) {
            const unsigned host = rrhk_action_pad(p, b);
            used = b != a && ((int)rrhk.buttons[p][b] == button || (host >> button & 1u));
        }
        if (used) rrhk.buttons[p][a] = (SDL_GameControllerButton)-1;
    }
}

static bool write_entry(int p, int action, bool pad, int number) {
    if (!rrhk_write_ready()) return false;
    wchar_t sec[64], entry[48], value[16];
    if (pad) second_give(p);
    if (pad && rrhk.machine->on_second_pad_page) second_entry(sec, entry, p, action);
    else binding_entry(sec, entry, p, action, pad);
    swprintf(value, 16, L"%d", number);
    return rr_ini_set(sec, entry, value, rrhk.ini_file) != 0;
}
static bool store_entry(int p, int action, bool pad) {
    if (pad) {
        const bool moves = layout(p, action) || face((int)rrhk.buttons[p][action]);
        placed[p][action] = false; saved_button[p][action] = true;
        /* D73: the page is the player's, as it stands. What the next start gives anyway is not written, nor a « Key » row that was dropped: it is
         * still no choice of the player's (D48). */
        if (moves) for (int a = 0; a < rrhk.machine->action_count; ++a) if (placed[p][a]) {
            const bool dropped = rrhk.machine->key_rows && a >= rrhk.machine->key_rows - 1 && (int)rrhk.buttons[p][a] < 0;
            placed[p][a] = false;
            if (dropped || rrhk.buttons[p][a] == former_place(p, a)) continue;
            saved_button[p][a] = true;
            write_entry(p, a, true, (int)rrhk.buttons[p][a]);
        }
    }
    return write_entry(p, action, pad, pad ? (int)rrhk.buttons[p][action] : (int)rrhk.keys[p][action]);
}

void rrhk_store_binding(void) { store_entry(rrhk.player, rrhk_action_row(), rrhk.gamepad_page != 0); }

/* F2 binds a key or a pad button to one action. The keyboard is shared: a key that already drives another action, of any player
 * in play, would make both act at once, so the two actions swap their keys (the other one gets the key this action had, perhaps
 * none). A pad belongs to its player: a button another action of the same player uses swaps the same way. Both are kept. */
void rrhk_assign(int p, int action, bool pad, int value) {
    const RrhkMachine *m = rrhk.machine;
    const int old = pad ? (int)rrhk.buttons[p][action] : (int)rrhk.keys[p][action];
    const bool none = pad ? value < 0 : value == SDL_SCANCODE_UNKNOWN;     /* no binding takes nothing from another action */
    /* D44: a combination is a host-side action's only, it is never given to a game control */
    const int spare = RRHK_PAD_IS_COMBO(old) ? -1 : old;
    if (old != value && !none) for (int q = 0; q < m->players(); ++q) for (int a = 0; a < m->action_count; ++a) {
        if ((pad && q != p) || (q == p && a == action)) continue;
        if (pad && rrhk.buttons[q][a] == (SDL_GameControllerButton)value) { rrhk.buttons[q][a] = (SDL_GameControllerButton)(rrhk_action_combines(a) ? old : spare); store_entry(q, a, true); }
        if (!pad && rrhk.keys[q][a] == (SDL_Scancode)value) { rrhk.keys[q][a] = (SDL_Scancode)old; kit_key[q][a] = false; store_entry(q, a, false); }
    }
    if (pad) rrhk.buttons[p][action] = (SDL_GameControllerButton)value;
    else { rrhk.keys[p][action] = (SDL_Scancode)value; kit_key[p][action] = false; }
    store_entry(p, action, pad);
}

/* ---- D44: a host-side action on a combination of the pad ---- */
bool rrhk_action_combines(int action) {
    const RrhkMachine *m = rrhk.machine;
    return action >= 0 && action < m->action_count &&
        (action == m->host_pause - 1 || action == m->host_media - 1 || ((m->combo_actions >> action) & 1u));
}
unsigned rrhk_action_pad(int p, int action) {
    if (p < 0 || p >= rrhk.machine->players() || !rrhk_action_combines(action)) return 0;
    const int value = (int)rrhk.buttons[p][action];
    if (RRHK_PAD_IS_COMBO(value)) return (unsigned)(value & ~RRHK_PAD_COMBO);
    return value >= 0 && value < SDL_CONTROLLER_BUTTON_MAX ? 1u << value : value == (int)RRHK_PAD_LEFT_TRIGGER ? RRHK_COMBO_L2 :
        value == (int)RRHK_PAD_RIGHT_TRIGGER ? RRHK_COMBO_R2 : 0;
}
/* One button is kept as ever and swaps with the game control that has it (rrhk_assign); a trigger alone or several buttons are the new value. */
bool rrhk_action_set_pad(int p, int action, unsigned pad) {
    if (!pad || (!(pad & (pad - 1)) && pad < (1u << SDL_CONTROLLER_BUTTON_MAX))) {
        int button = -1;
        for (int b = 0; b < SDL_CONTROLLER_BUTTON_MAX; ++b) if (pad == 1u << b) button = b;
        rrhk_assign(p, action, true, button);
    } else rrhk.buttons[p][action] = (SDL_GameControllerButton)(RRHK_PAD_COMBO | (int)pad);
    return store_entry(p, action, true);
}

/* Delete, Backspace or the pad's X on a binding row (every machine since 1.7.6): no key, no button. It is saved as such (key 0,
 * button -1), so the next start keeps the row empty instead of giving the default back. */
bool rrhk_free_key(int p, int a) {
    if (p < 0 || p >= RRHK_MAX_PLAYERS || a < 0 || a >= rrhk.machine->action_count) return false;
    const SDL_Scancode had = rrhk.keys[p][a];
    const bool kit = kit_key[p][a];
    rrhk.keys[p][a] = SDL_SCANCODE_UNKNOWN; kit_key[p][a] = false;
    if (store_entry(p, a, false)) return true;
    rrhk.keys[p][a] = had; kit_key[p][a] = kit;      /* not written: the control keeps its key (review M7) */
    return false;
}
void rrhk_clear_binding(void) {
    const int a = rrhk_action_row();
    if (a < 0 || a >= rrhk.machine->action_count) return;
    if (rrhk.gamepad_page) rrhk.buttons[rrhk.player][a] = (SDL_GameControllerButton)-1;
    else { rrhk.keys[rrhk.player][a] = SDL_SCANCODE_UNKNOWN; kit_key[rrhk.player][a] = false; }
    rrhk_store_binding();
}

/* 1.7.6: Restore defaults, the last row of a control page: this player's keys (or buttons) as a first start gives them, each
 * through rrhk_assign (a default another action holds now swaps with it, as F2 does), written to the preferences; on player 1's
 * pages the combinations of that page too, and on a gamepad page the dead zone. The gamepad choice and the machine's own rows
 * (an Amiga's mouse port) stay: they are not bindings. */
void rrhk_restore_page(void) {
    const RrhkMachine *m = rrhk.machine;
    const int p = rrhk.player;
    const bool pad = rrhk.gamepad_page != 0;
    static SDL_Scancode keys[RRHK_MAX_PLAYERS][RRHK_MAX_ACTIONS];
    static SDL_GameControllerButton buttons[RRHK_MAX_PLAYERS][RRHK_MAX_ACTIONS];
    static bool kit[RRHK_MAX_PLAYERS][RRHK_MAX_ACTIONS];
    int wanted[RRHK_MAX_ACTIONS];
    bool wanted_kit[RRHK_MAX_ACTIONS];
    memcpy(keys, rrhk.keys, sizeof keys); memcpy(buttons, rrhk.buttons, sizeof buttons); memcpy(kit, kit_key, sizeof kit);
    default_bindings(m);
    default_letters(m);
    for (int a = 0; a < m->action_count; ++a) {
        wanted[a] = pad ? (int)rrhk.buttons[p][a] : (int)rrhk.keys[p][a];
        wanted_kit[a] = kit_key[p][a];
    }
    memcpy(rrhk.keys, keys, sizeof keys); memcpy(rrhk.buttons, buttons, sizeof buttons); memcpy(kit_key, kit, sizeof kit);
    for (int a = 0; a < m->action_count; ++a) {
        rrhk_assign(p, a, pad, wanted[a]);
        if (!pad) kit_key[p][a] = wanted_kit[a];
    }
    if (pad) {      /* D73: the page is the kit's again, by place on this pad and on the next one */
        for (int a = 0; a < m->action_count; ++a) { placed[p][a] = layout(p, a); saved_button[p][a] = false; write_entry(p, a, true, PAD_DEFAULT); }
        place_follow(p);
    }
    if (p == 0) rrhk_combo_restore(pad);
    if (pad) rrhk_key_rows_settle();      /* D48, against the combinations as they are now */
    if (pad && m->analog_sticks > 0) rrhk_deadzone_step(p, true);
    snprintf(rrhk.status, sizeof rrhk.status, "%s", rr_tr("Default bindings restored"));
}

const wchar_t *rrhk_autofire_section(void) { return autofire_section(); }

/* Which gamepad each player uses (divergence 10, decided 28 October 2026, HOST_KIT D11; hot-plug rules of 27 November
 * 2026). By default pads go to players in plug order, the first free player (Automatic). A player may instead be pinned to
 * one gamepad, by its SDL GUID, or set to None (keyboard only). The choice is kept in the game's preferences, in the
 * player's gamepad section:
 *   device=auto | none | <SDL joystick GUID string>      name=<name of the pinned gamepad, for display>
 * Unplugged, a pad frees its player at once. A pad plugged in takes back the player it left when that player is free; any
 * other pad goes to the first free player, so player 1 is filled first. A player whose pinned pad is missing is free too:
 * another pad stands in for it (until 27 November 2026 it waited for that pad, and a game whose player 1 was pinned stayed
 * deaf to every other pad), and the pinned pad takes its player back when it returns, the stand-in going to the first free
 * player or to nobody; no other pad ever moves a player's pad away. A pinned pad is known by its model (the vendor and
 * product of its GUID): the same pad on another USB port or through another of SDL's drivers keeps its pin.
 * Two identical pads are one model: the first unclaimed one matches. In a multiplayer session only player 1's slot
 * plays (the local seat): when it is empty, a pad another player holds moves to it. */
enum { PAD_AUTO, PAD_NONE, PAD_PINNED };
static bool redeal;      /* a player went back to Automatic: the automatic players are dealt their pads again, as at start */
#define PAD_MAX 16
#define GUID_SIZE 40
#define CHOICE_TEXT (GUID_SIZE + 64)
typedef struct { int mode; char guid[GUID_SIZE]; char name[64]; } PadChoice;
static PadChoice choice[RRHK_MAX_PLAYERS];
typedef struct { int index; SDL_JoystickID id; char guid[GUID_SIZE]; char name[64]; int rank; } PadInfo;

static void plain_name(const char *source, char *out, size_t size) {
    size_t n = 0;
    if (!source) source = "";
    for (; *source && n + 1 < size; ++source) out[n++] = *source >= 32 && *source < 127 ? *source : '?';
    out[n] = 0;
}

static int list_pads(PadInfo *list) {
    int count = 0;
    for (int i = 0; i < SDL_NumJoysticks() && count < PAD_MAX; ++i) if (SDL_IsGameController(i)) {
        PadInfo *info = &list[count++];
        info->index = i; info->id = SDL_JoystickGetDeviceInstanceID(i); info->rank = 0;
        SDL_JoystickGetGUIDString(SDL_JoystickGetDeviceGUID(i), info->guid, GUID_SIZE);
        plain_name(SDL_GameControllerNameForIndex(i), info->name, sizeof info->name);
    }
    for (int i = 0; i < count; ++i) {
        int same = 0, before = 0;
        for (int j = 0; j < count; ++j) if (!strcmp(list[i].name, list[j].name)) { ++same; if (j < i) ++before; }
        list[i].rank = same > 1 ? before + 1 : 0;   /* numbered only when two pads share a name */
    }
    return count;
}

static SDL_JoystickID pad_id(SDL_GameController *pad) { return SDL_JoystickInstanceID(SDL_GameControllerGetJoystick(pad)); }
static int pad_position(const PadInfo *list, int count, SDL_GameController *pad) {
    if (!pad || !SDL_GameControllerGetAttached(pad)) return -1;
    for (int j = 0; j < count; ++j) if (list[j].id == pad_id(pad)) return j;
    return -1;
}

/* One model of gamepad, from two GUID strings. SDL's GUID is bus, a CRC of the name, vendor, product, version and the
 * driver: the same pad on another port, through RawInput or XInput, or renamed by Windows, changes the CRC, the driver
 * and sometimes the bus and version, never the vendor and product. A GUID without them (no USB identity) is compared
 * whole, its CRC aside. */
static bool same_model(const char *a, const char *b) {
    if (!a[0] || !b[0]) return false;
    const SDL_JoystickGUID x = SDL_JoystickGetGUIDFromString(a), y = SDL_JoystickGetGUIDFromString(b);
    const Uint8 *u = x.data, *v = y.data;
    /* SDL's layout with an identity: bytes 6-7 and 10-11 zero, vendor (4-5) not zero */
    const bool usb_u = !u[6] && !u[7] && !u[10] && !u[11] && (u[4] || u[5]);
    const bool usb_v = !v[6] && !v[7] && !v[10] && !v[11] && (v[4] || v[5]);
    if (usb_u && usb_v) return u[4] == v[4] && u[5] == v[5] && u[8] == v[8] && u[9] == v[9];
    for (int i = 0; i < 16; ++i) if (i != 2 && i != 3 && u[i] != v[i]) return false;
    return true;
}

/* The model of the pad each player held when it was unplugged, while that player stays free (its pad takes it back). */
static char left_by[RRHK_MAX_PLAYERS][GUID_SIZE];

/* D61: a pad the kit opens gets this PC's light at once; never again each frame. */
static void pad_light_set(SDL_GameController *pad, int p) {
    if (!pad || pad_light == RR_PAD_LIGHT_LEAVE) return;
    const int outcome = rr_pad_light_apply(pad, pad_light);
    if (outcome != RR_LIGHT_NONE)       /* an Xbox pad has none: nothing to say */
        fprintf(stderr, "[host] pad %d light %s: %s\n", p + 1, rr_pad_light_keys[pad_light], rr_pad_light_said(outcome));
}
static SDL_GameController *open_pad(int index, int p) {
    SDL_GameController *pad = SDL_GameControllerOpen(index);
    pad_light_set(pad, p);
    return pad;
}

void rrhk_open_pads(void) {
    const RrhkMachine *m = rrhk.machine;
    wheel_map_known();       /* a wheel that was set up is a pad too */
    PadInfo list[PAD_MAX];
    int count = list_pads(list), players = m->players();
    int target[RRHK_MAX_PLAYERS];     /* position in the list, -1: no pad */
    bool taken[PAD_MAX] = {false};
    for (int p = 0; p < RRHK_MAX_PLAYERS; ++p) target[p] = -1;
    /* A pad that was unplugged: its player remembers the model until another pad fills it. */
    for (int p = 0; p < players; ++p) if (rrhk.pads[p] && !SDL_GameControllerGetAttached(rrhk.pads[p]))
        SDL_JoystickGetGUIDString(SDL_JoystickGetGUID(SDL_GameControllerGetJoystick(rrhk.pads[p])), left_by[p], GUID_SIZE);
    /* Every player first keeps the pad it holds: a pinned player when the pad is still of its model, an automatic player
     * unless another player claimed it. Only then does a pinned player without its pad look for an unclaimed one of that
     * model, so unplugging one of two identical pinned pads never moves the other to another player, and a pinned pad that
     * is missing is never replaced by an identical pad another player is using. */
    for (int p = 0; p < players; ++p) if (choice[p].mode == PAD_PINNED) {
        int held = pad_position(list, count, rrhk.pads[p]);
        if (held >= 0 && !taken[held] && same_model(list[held].guid, choice[p].guid)) { target[p] = held; taken[held] = true; }
    }
    for (int p = 0; p < players && !redeal; ++p) if (choice[p].mode == PAD_AUTO) {
        int held = pad_position(list, count, rrhk.pads[p]);
        if (held >= 0 && !taken[held]) { target[p] = held; taken[held] = true; }
    }
    redeal = false;
    for (int p = 0; p < players; ++p) if (choice[p].mode == PAD_PINNED && target[p] < 0) {
        for (int j = 0; j < count && target[p] < 0; ++j) if (!taken[j] && same_model(list[j].guid, choice[p].guid)) target[p] = j;
        if (target[p] >= 0) taken[target[p]] = true;
    }
    /* A pinned player whose pad is still missing keeps the pad that stands in for it; once its own pad is back (above), the
     * stand-in goes to the first free player below, or to nobody. */
    for (int p = 0; p < players; ++p) if (choice[p].mode == PAD_PINNED && target[p] < 0) {
        int held = pad_position(list, count, rrhk.pads[p]);
        if (held >= 0 && !taken[held]) { target[p] = held; taken[held] = true; }
    }
    /* A pad back: the free player it left (two identical pads that left two players: the first back takes the lower one). */
    for (int j = 0; j < count; ++j) if (!taken[j])
        for (int p = 0; p < players; ++p) if (choice[p].mode != PAD_NONE && target[p] < 0 && same_model(list[j].guid, left_by[p])) {
            target[p] = j; taken[j] = true; break;
        }
    /* The pads that are left go to the first free player in plug order: an automatic one, or one whose pinned pad is missing. */
    for (int j = 0; j < count; ++j) if (!taken[j])
        for (int p = 0; p < players; ++p) if (choice[p].mode != PAD_NONE && target[p] < 0) { target[p] = j; taken[j] = true; break; }
    /* A multiplayer session plays player 1's slot only (rrhk_session.inc reads it for the local seat): an empty seat takes the
     * pad of the first other player that holds one. */
    if (rrhk_session_on && players > 1 && target[0] < 0 && choice[0].mode != PAD_NONE)
        for (int p = 1; p < players; ++p) if (target[p] >= 0) { target[0] = target[p]; target[p] = -1; break; }
    for (int p = 0; p < players; ++p) if (target[p] >= 0) left_by[p][0] = 0;
    SDL_GameController *old[RRHK_MAX_PLAYERS], *now[RRHK_MAX_PLAYERS];
    memcpy(old, rrhk.pads, sizeof old);
    memset(now, 0, sizeof now);
    for (int p = 0; p < players; ++p) if (target[p] >= 0) {
        for (int q = 0; q < m->table_players && !now[p]; ++q)
            if (old[q] && SDL_GameControllerGetAttached(old[q]) && pad_id(old[q]) == list[target[p]].id) now[p] = old[q];
        if (!now[p]) now[p] = open_pad(list[target[p]].index, p);
    }
    for (int q = 0; q < m->table_players; ++q) if (old[q]) {
        bool kept = false;
        for (int p = 0; p < RRHK_MAX_PLAYERS; ++p) if (now[p] == old[q]) kept = true;
        if (!kept) SDL_GameControllerClose(old[q]);
    }
    for (int p = 0; p < RRHK_MAX_PLAYERS; ++p) if (now[p] != rrhk.pads[p]) rrhk_pad_unhide(p);
    memcpy(rrhk.pads, now, sizeof now);
    for (int p = 0; p < RRHK_MAX_PLAYERS; ++p) place_follow(p);      /* D73 */
    rrhk_key_rows_settle();      /* D48, after the places: which button a « Key » row meets depends on the pad in hand */
    wheel_follow();
}

/* The slots are emptied too: a driven machine (SMS/GG) closes and opens the shell again on every restart, after
 * SDL_Quit, and the next rrhk_open_pads must never see a freed controller. */
void rrhk_close_pads(void) {
    wheel_close();
    for (int p = 0; p < rrhk.machine->table_players; ++p) if (rrhk.pads[p]) {
        SDL_GameControllerClose(rrhk.pads[p]);
        rrhk.pads[p] = NULL;
    }
}

/* Only a change made on the Gamepad row is written; the default (automatic) leaves the file as it was. */
static void store_choice(int p) {
    if (!rrhk_base_write_ready()) return;      /* which pad is which player belongs to this PC: base-only (D36) */
    wchar_t sec[64], wide[CHOICE_TEXT];
    section(sec, p, true);
    const char *device = choice[p].mode == PAD_AUTO ? "auto" : choice[p].mode == PAD_NONE ? "none" : choice[p].guid;
    if (rr_from_utf8(device, wide, CHOICE_TEXT)) rr_ini_set(sec, L"device", wide, base_file);
    if (rr_from_utf8(choice[p].mode == PAD_PINNED ? choice[p].name : "", wide, CHOICE_TEXT)) rr_ini_set(sec, L"name", wide, base_file);
}

static void load_choice(int p) {
    wchar_t sec[64], wide[CHOICE_TEXT];
    char text[CHOICE_TEXT * 3];
    PadChoice *c = &choice[p];
    memset(c, 0, sizeof *c);
    section(sec, p, true);
    rr_ini_get(sec, L"device", L"auto", wide, CHOICE_TEXT, base_read);
    if (!rr_to_utf8(wide, text, sizeof text)) return;
    if (!strcmp(text, "none")) c->mode = PAD_NONE;
    else if (strlen(text) == 32 && strspn(text, "0123456789abcdefABCDEF") == 32) {
        c->mode = PAD_PINNED;
        for (int i = 0; i < 32; ++i) c->guid[i] = (char)(text[i] >= 'A' && text[i] <= 'F' ? text[i] + 32 : text[i]);
        rr_ini_get(sec, L"name", L"", wide, CHOICE_TEXT, base_read);
        if (!rr_to_utf8(wide, text, sizeof text)) text[0] = 0;
        plain_name(text, c->name, sizeof c->name);
    }
}

/* Pin the player to the gamepad at `position` of the list. It is taken from the player that holds it, who falls back to automatic. */
static void pin_pad(int p, const PadInfo *info) {
    SDL_GameController *chosen = NULL;
    for (int q = 0; q < rrhk.machine->table_players; ++q)
        if (rrhk.pads[q] && SDL_GameControllerGetAttached(rrhk.pads[q]) && pad_id(rrhk.pads[q]) == info->id) {
            chosen = rrhk.pads[q];
            if (q == p) continue;
            rrhk.pads[q] = NULL;
            if (choice[q].mode == PAD_PINNED) { memset(&choice[q], 0, sizeof choice[q]); store_choice(q); }
        }
    if (!chosen) chosen = open_pad(info->index, p);
    if (rrhk.pads[p] && rrhk.pads[p] != chosen) SDL_GameControllerClose(rrhk.pads[p]);
    rrhk.pads[p] = chosen;
    choice[p].mode = PAD_PINNED;
    snprintf(choice[p].guid, sizeof choice[p].guid, "%s", info->guid);
    snprintf(choice[p].name, sizeof choice[p].name, "%s", info->name);
}

/* Enter on the Gamepad row: Automatic, each connected gamepad in turn, None, Automatic... */
void rrhk_pad_next(int p) {
    PadInfo list[PAD_MAX];
    int count = list_pads(list), held = pad_position(list, count, rrhk.pads[p]);
    PadChoice *c = &choice[p];
    if (c->mode == PAD_NONE) memset(c, 0, sizeof *c);
    else if (c->mode == PAD_AUTO) { if (count) pin_pad(p, &list[0]); else c->mode = PAD_NONE; }
    else if (held >= 0 && held + 1 < count) pin_pad(p, &list[held + 1]);
    else if (held >= 0) { memset(c, 0, sizeof *c); c->mode = PAD_NONE; }
    /* A pinned gamepad that is not plugged in: the cycle goes on with the connected pads, then None. */
    else if (count) pin_pad(p, &list[0]);
    else { memset(c, 0, sizeof *c); c->mode = PAD_NONE; }
    store_choice(p);
    redeal = c->mode == PAD_AUTO;
    rrhk_open_pads();
}

void rrhk_pad_automatic(int p) {
    memset(&choice[p], 0, sizeof choice[p]);
    store_choice(p);
    redeal = true;
    rrhk_open_pads();
}

/* The value of the Gamepad row: Automatic (with the pad it gives), a pinned gamepad, a pinned gamepad that is missing, or None. */
void rrhk_pad_value(char *out, size_t size, int p) {
    PadInfo list[PAD_MAX];
    int count = list_pads(list), held = pad_position(list, count, rrhk.pads[p]);
    char name[80];
    name[0] = 0;
    if (held >= 0) {
        if (list[held].rank) snprintf(name, sizeof name, "%s #%d", list[held].name, list[held].rank);
        else snprintf(name, sizeof name, "%s", list[held].name);
    }
    if (choice[p].mode == PAD_NONE) snprintf(out, size, "%s", rr_tr("None"));
    else if (choice[p].mode == PAD_AUTO) {
        if (name[0]) snprintf(out, size, "%s (%s)", rr_tr("Automatic"), name);
        else snprintf(out, size, "%s", rr_tr("Automatic"));
    } else if (name[0] && same_model(list[held].guid, choice[p].guid)) snprintf(out, size, "%s", name);
    /* 27 November 2026: another pad stands in for a pinned pad that is missing */
    else if (name[0]) snprintf(out, size, rr_tr("%s (in place of %s)"), name, choice[p].name[0] ? choice[p].name : rr_tr("Gamepad"));
    else snprintf(out, size, rr_tr("%s (disconnected)"), choice[p].name[0] ? choice[p].name : rr_tr("Gamepad"));
}

#include "rrhk_wheel.inc"

/* 1.7.6: a stick direction bound to a control: which axis, which way. */
static const struct { SDL_GameControllerAxis axis; int sign; const char *name; } stick_dirs[8] = {
    {SDL_CONTROLLER_AXIS_LEFTY, -1, "L stick up"}, {SDL_CONTROLLER_AXIS_LEFTY, 1, "L stick down"},
    {SDL_CONTROLLER_AXIS_LEFTX, -1, "L stick left"}, {SDL_CONTROLLER_AXIS_LEFTX, 1, "L stick right"},
    {SDL_CONTROLLER_AXIS_RIGHTY, -1, "R stick up"}, {SDL_CONTROLLER_AXIS_RIGHTY, 1, "R stick down"},
    {SDL_CONTROLLER_AXIS_RIGHTX, -1, "R stick left"}, {SDL_CONTROLLER_AXIS_RIGHTX, 1, "R stick right"}};
int rrhk_stick_direction(int axis, int value) {
    for (int d = 0; d < 8; ++d)
        if (stick_dirs[d].axis == axis && rrhk_trigger_step(false, stick_dirs[d].sign * value)) return (int)RRHK_PAD_LSTICK_UP + d;
    return -1;
}
const char *rrhk_pad_binding_name(int value) {
    if (value == RRHK_PAD_LEFT_TRIGGER) return "L2";
    if (value == RRHK_PAD_RIGHT_TRIGGER) return "R2";
    if (RRHK_PAD_IS_STICK(value)) return stick_dirs[value - (int)RRHK_PAD_LSTICK_UP].name;
    return value >= 0 && value < SDL_CONTROLLER_BUTTON_MAX ? rr_menu_pad_name(value) : NULL;
}
/* A stick direction held, with the hysteresis of the triggers' reading: pressed past the threshold, released under half. */
static bool stick_down[RRHK_MAX_PLAYERS][8];
static bool stick_held(int p, SDL_GameController *pad, SDL_GameControllerButton button) {
    const int d = (int)button - (int)RRHK_PAD_LSTICK_UP;
    const int value = stick_dirs[d].sign * SDL_GameControllerGetAxis(pad, stick_dirs[d].axis);
    return stick_down[p][d] = rrhk_trigger_step(stick_down[p][d], value);
}

/* No button of this player's pad is down, and no trigger: one counts as released under half of the press threshold, as
 * the options read it (rr_trigger_step). Without a pad: true. The on-screen keypad and the chat wait for it before they give the pad back. */
bool rrhk_pad_released(int p) {
    SDL_GameController *pad = p >= 0 && p < RRHK_MAX_PLAYERS ? rrhk.pads[p] : NULL;
    if (!pad) return true;
    for (int b = 0; b < SDL_CONTROLLER_BUTTON_MAX; ++b) if (SDL_GameControllerGetButton(pad, (SDL_GameControllerButton)b)) return false;
    return SDL_GameControllerGetAxis(pad, SDL_CONTROLLER_AXIS_TRIGGERLEFT) < 8000 &&
           SDL_GameControllerGetAxis(pad, SDL_CONTROLLER_AXIS_TRIGGERRIGHT) < 8000;
}

/* A pad button held, or a trigger bound to a control past the stick threshold (D1); on every machine since 1.7.5. 1.7.6: or a
 * stick direction. */
static bool pad_held(int p, SDL_GameController *pad, SDL_GameControllerButton button) {
    if (!pad || button < 0 || rrhk_options_hidden(p, button)) return false;   /* 1.9.0: the Options press stays the menu's; D44 */
    /* the triggers and the right stick still pushed from « Fit the picture » are not the game's until let go (review of 15 December 2026, 4) */
    if ((button == RRHK_PAD_LEFT_TRIGGER || button == RRHK_PAD_RIGHT_TRIGGER || (RRHK_PAD_IS_STICK(button) &&
         (stick_dirs[button - (int)RRHK_PAD_LSTICK_UP].axis == SDL_CONTROLLER_AXIS_RIGHTX ||
          stick_dirs[button - (int)RRHK_PAD_LSTICK_UP].axis == SDL_CONTROLLER_AXIS_RIGHTY))) && rrhk_fit_kept(p)) return false;
    if (button < SDL_CONTROLLER_BUTTON_MAX) return SDL_GameControllerGetButton(pad, button) != 0;
    if (RRHK_PAD_IS_STICK(button)) return stick_held(p, pad, button);
    if (button != RRHK_PAD_LEFT_TRIGGER && button != RRHK_PAD_RIGHT_TRIGGER) return false;
    return rrhk_trigger_step(false, SDL_GameControllerGetAxis(pad, button == RRHK_PAD_LEFT_TRIGGER ? SDL_CONTROLLER_AXIS_TRIGGERLEFT :
                                                                                                   SDL_CONTROLLER_AXIS_TRIGGERRIGHT));
}

bool rrhk_action_on_pad(int p, int action) { return pad_held(p, rrhk.pads[p], rrhk.buttons[p][action]); }

/* A trigger of player 1's pad (0 right, 1 left) bound to a control of the game: the game has it, no speed combination on it. */
bool rrhk_trigger_bound(int side) {
    const RrhkMachine *m = rrhk.machine;
    if (!m) return false;
    const SDL_GameControllerButton trigger = side ? RRHK_PAD_LEFT_TRIGGER : RRHK_PAD_RIGHT_TRIGGER;
    for (int a = 0; a < m->action_count; ++a) if (rrhk.buttons[0][a] == trigger) return true;
    return wheel_trigger(0, side) || trigger_pedal(0, side);       /* a pedal (D40), or the cabinet's by default (D52) */
}

/* In a multiplayer session every port's word comes from the session (hostkit_session.h), whichever adapter asks and however
 * often in a frame; alone, the game reads its controls as it always did. */
uint16_t rrhk_pad_word(int p, uint64_t frame) {
    if (rrhk_session_on) return rrhk_session_port(p);
    return rrhk_local_pad_word(p, frame);
}

/* D45: Alt+Enter, as on most PC games. The press is the kit's alone: no row, chat, guest or game sees it, and the Enter and the Alt are up for
 * everyone until both are let go. With the whole keyboard given to a computer (Ctrl+Alt+K) it is the computer's (Ctrl+Alt+Enter is the
 * kit's there). AltGr, which Windows says as Ctrl+Alt, is not Alt. */
static bool alt_enter;
static const SDL_Scancode alt_enter_keys[4] = {SDL_SCANCODE_RETURN, SDL_SCANCODE_KP_ENTER, SDL_SCANCODE_LALT, SDL_SCANCODE_RALT};
/* D54: the keys down when the screen-mode question ended, each hidden from the game until it is let go (rrhk_hold_input). */
static Uint8 held_back[SDL_NUM_SCANCODES];
static bool any_held_back;
/* The keys held as a menu closed into the game (the Enter that loaded a save, the Esc that closed a page): the menu's, kept
 * from the game until each is let go. Port onto wave3: the same keys as D54's question (held_back), one array. */
void rrhk_keep_held_keys(void) {
    int count = 0;
    const Uint8 *state = SDL_GetKeyboardState(&count);
    for (int k = 0; k < count && k < SDL_NUM_SCANCODES; ++k) if (state[k]) { held_back[k] = 1; any_held_back = true; }
    for (int p = 0; p < RRHK_MAX_PLAYERS; ++p) rrhk_pad_hide_held(p);
}
void rrhk_hide_key(SDL_Scancode key) { if (key && SDL_GetKeyboardState(NULL)[key]) { held_back[key] = 1; any_held_back = true; } }
const Uint8 *rrhk_keyboard_state(void);
/* Every frame, read or not by the game: what was let go is the game's again, so a new press after it is never kept back. */
void rrhk_kept_update(void) {
    (void)rrhk_keyboard_state();
    for (int p = 0; p < RRHK_MAX_PLAYERS; ++p) (void)rrhk_options_hidden(p, -1);
}
const Uint8 *rrhk_keyboard_state(void) {
    static Uint8 without[SDL_NUM_SCANCODES];
    const Uint8 *state = SDL_GetKeyboardState(NULL);
    if (alt_enter && !(state[alt_enter_keys[0]] | state[alt_enter_keys[1]] | state[alt_enter_keys[2]] | state[alt_enter_keys[3]]))
        alt_enter = false;
    if (any_held_back) {
        any_held_back = false;
        for (int k = 0; k < SDL_NUM_SCANCODES; ++k) {
            if (held_back[k] && !state[k]) held_back[k] = 0;       /* let go: the game's again at its next press */
            if (held_back[k]) any_held_back = true;
        }
    }
    if (!alt_enter && !any_held_back) return state;
    memcpy(without, state, sizeof without);
    if (alt_enter) for (int i = 0; i < 4; ++i) without[alt_enter_keys[i]] = 0;
    if (any_held_back) for (int k = 0; k < SDL_NUM_SCANCODES; ++k) if (held_back[k]) without[k] = 0;
    return without;
}
/* D54: the screen-mode question ended: every key, pad button and mouse button down now was pressed for it (or held through it), never
 * for the game: each is hidden from the machine until let go. */
void rrhk_hold_input(void) {
    int count = 0;
    const Uint8 *state = SDL_GetKeyboardState(&count);
    for (int k = 0; k < count && k < SDL_NUM_SCANCODES; ++k) if (state[k]) { held_back[k] = 1; any_held_back = true; }
    for (int p = 0; p < RRHK_MAX_PLAYERS; ++p) rrhk_pad_hide_held(p);
    rrhk_pointer_hide_buttons();
    SDL_GetRelativeMouseState(NULL, NULL);      /* a captured mouse's movement during the question is not the game's */
}
bool rrhk_alt_enter(const SDL_Event *event) {
    const RrhkMachine *m = rrhk.machine;
    if (event->type != SDL_KEYDOWN) return false;
    const SDL_Scancode key = event->key.keysym.scancode;
    if (key != SDL_SCANCODE_RETURN && key != SDL_SCANCODE_KP_ENTER) return false;
    if (event->key.repeat) return alt_enter;
    const Uint16 mod = event->key.keysym.mod;
    if (!(mod & KMOD_ALT) || (mod & (KMOD_CTRL | KMOD_GUI | KMOD_MODE | KMOD_SHIFT))) return false;
    if (m->keyboard_pad && !m->keyboard_pad() && !rrhk.menu) return false;
    alt_enter = true;
    rrhk_toggle_fullscreen();
    return true;
}

/* The key of player p's control `a` is down in `state`. Either Shift is Select/Coin (retro_keyboard.h). */
bool rrhk_control_key(const Uint8 *state, int p, int a) {
    return rr_keyboard_held(state, rrhk.keys[p][a], &rrhk.keys[0][0], (int)(sizeof rrhk.keys / sizeof rrhk.keys[0][0]));
}

uint16_t rrhk_local_pad_word(int p, uint64_t frame) {
    if (rrhk_script_on) return rrhk_script_word(p, frame);      /* a hidden-window test run with a script: rrhk_script.inc */
    const RrhkMachine *m = rrhk.machine;
    const Uint8 *state = rrhk_keyboard_state();
    uint16_t value = 0;
    const bool keyboard = !m->keyboard_pad || m->keyboard_pad();
    for (int a = 0; a < m->action_count; ++a) {
        const RrhkAction *action = &m->actions[a];
        bool down = (keyboard && rrhk_control_key(state, p, a)) ||
            (pad_held(p, rrhk.pads[p], rrhk.buttons[p][a]) && !rrhk_gun_button(p, rrhk.buttons[p][a]) && !wheel_button(p, rrhk.buttons[p][a])) ||
            (m->action_held && m->action_held(p, a));
        if (action->group == RRHK_FACE) down = rr_autofire(&fire_state[p][a], down, rrhk.autofire != 0, frame);
        if (down || wheel_pressed(p, a)) value |= action->bit;       /* a pedal is held, never pulsed */
    }
    const uint16_t left = m->actions[m->left].bit, right = m->actions[m->right].bit;
    const uint16_t up = m->actions[m->up].bit, down_bit = m->actions[m->down].bit;
    /* The left stick is the four directions (D1), unless the machine reads the sticks themselves (rrhk_pad_axes) or the stick
     * aims a gun (28 November 2026). */
    if (rrhk.pads[p] && !m->analog_sticks && !rrhk_gun_pad(p)) {
        Sint16 x = SDL_GameControllerGetAxis(rrhk.pads[p], SDL_CONTROLLER_AXIS_LEFTX);
        Sint16 y = SDL_GameControllerGetAxis(rrhk.pads[p], SDL_CONTROLLER_AXIS_LEFTY);
        if (wheel_live(p, WHEEL_STEER)) x = (Sint16)(32767 * wheel_digital(p, frame));       /* D40: the wheel, not the stick */
        if (x < -RRHK_STICK_THRESHOLD) value |= left; else if (x > RRHK_STICK_THRESHOLD) value |= right;
        if (y < -RRHK_STICK_THRESHOLD) value |= up; else if (y > RRHK_STICK_THRESHOLD) value |= down_bit;
    }
    if ((value & (left | right)) == (left | right)) value &= ~(left | right);
    if ((value & (up | down_bit)) == (up | down_bit)) value &= ~(up | down_bit);
    return value;
}

/* ---- 1.7.0: sticks, graphics options, vibration (HOST_KIT.md section 2.4). Nothing below runs for a machine that declares
 * none of them: their preferences are not read, and the loop never calls these functions for it. ---- */

static void load_capabilities(void) {
    const RrhkMachine *m = rrhk.machine;
    wchar_t sec[64];
    /* [<Console>.Gamepad.PlayerN] deadzone=<percent>, 0..30; anything else is the machine's default (D51), 0 (the raw sticks) unless it says. */
    if (m->analog_sticks) for (int p = 0; p < m->players() && p < RRHK_MAX_PLAYERS; ++p) {
        section(sec, p, true);
        const int value = rr_ini_int(sec, L"deadzone", machine_deadzone(m), rrhk.read_file);
        rrhk.deadzone[p] = value >= 0 && value <= RRHK_DEADZONE_MAX ? value : machine_deadzone(m);
    }
    /* [<Console>.Video] <ini_key>=<value index>; an unknown or out-of-range value keeps the default, never an error. */
    for (int i = 0; i < m->gfx_option_count && i < RRHK_MAX_GFX_OPTIONS; ++i) {
        const RrhkGfxOption *option = &m->gfx_options[i];
        const int value = rr_ini_int(rrhk.video_section, option->ini_key, option->def, rrhk.read_file);
        rrhk.gfx[i] = value >= 0 && value < option->count ? value : option->def;
    }
    /* [Manettes] rumble, shared by every machine that vibrates (the section of the kit's own controller settings). */
    if (m->rumble) rrhk.rumble = rr_ini_int(L"Manettes", L"rumble", 1, rrhk.read_file) != 0;
}

/* A round dead zone on one stick: inside it the stick is centred; outside, the travel that is left is spread over the whole
 * range, so that the edge still gives full scale. The length is not clamped to the circle and each axis is clamped on its own:
 * a pad whose stick reaches the corners of a square (32767, 32767) still gives full scale on both axes there. 0 % leaves the
 * values as SDL gives them. */
static void dead_zone(int16_t *x, int16_t *y, int percent) {
    if (percent <= 0) return;
    const double fx = *x, fy = *y, length = SDL_sqrt(fx * fx + fy * fy), zone = 32767.0 * percent / 100.0;
    if (length <= zone) { *x = *y = 0; return; }
    const double factor = (length - zone) / (32767.0 - zone) * 32767.0 / length;
    const double nx = fx * factor, ny = fy * factor;
    *x = (int16_t)(nx > 32767.0 ? 32767 : nx < -32767.0 ? -32767 : nx);
    *y = (int16_t)(ny > 32767.0 ? 32767 : ny < -32767.0 ? -32767 : ny);
}

/* 1.7.6: a stick is symmetric for the machines, -32767..32767. SDL gives -32768 at the left or top edge, which a core may not take:
 * Beetle's DualShock turned it into the opposite edge (32768 + v * 32768 / 32767 = -1, byte 0xFF), and Mupen64Plus-Next's
 * x*x + y*y overflows an int when both axes are -32768 (the stick read as centred). */
static int16_t symmetric(int16_t value) { return value < -32767 ? -32767 : value; }

/* In a multiplayer session every port's sticks come from the session (session ABI 7), as its words do. */
bool rrhk_pad_axes(int p, uint64_t frame, int16_t axes[RRHK_AXES]) {
    if (rrhk_session_on) {
        rrhk_session_axes(p, axes);
        return true;
    }
    return rrhk_local_pad_axes(p, frame, axes);
}

bool rrhk_local_pad_axes(int p, uint64_t frame, int16_t axes[RRHK_AXES]) {
    const RrhkMachine *m = rrhk.machine;
    static const SDL_GameControllerAxis source[RRHK_AXES] = {SDL_CONTROLLER_AXIS_LEFTX, SDL_CONTROLLER_AXIS_LEFTY,
                                                             SDL_CONTROLLER_AXIS_RIGHTX, SDL_CONTROLLER_AXIS_RIGHTY};
    for (int i = 0; i < RRHK_AXES; ++i) axes[i] = 0;
    if (!m || p < 0 || p >= RRHK_MAX_PLAYERS) return false;
    /* A replay inside the window: the recorded sticks, as they were recorded (after the dead zone of that run). */
    if (m->script_axes && m->script_axes(p, frame, axes)) return true;
    if (rrhk_script_on) {
        const bool known = rrhk_script_axes(p, frame, axes);
        if (m->pedals) pedals_of_stick(axes);      /* the script plays a gamepad: a cabinet's pedals are its right stick, as a player's */
        return known;
    }
    for (int i = 0; i < RRHK_AXES; ++i) axes[i] = 0;
    SDL_GameController *pad = rrhk.pads[p];
    if (!pad || !SDL_GameControllerGetAttached(pad)) return false;
    for (int i = 0; i < RRHK_AXES; ++i) axes[i] = symmetric(SDL_GameControllerGetAxis(pad, source[i]));
    dead_zone(&axes[RRHK_AXIS_LX], &axes[RRHK_AXIS_LY], rrhk.deadzone[p]);
    dead_zone(&axes[RRHK_AXIS_RX], &axes[RRHK_AXIS_RY], rrhk.deadzone[p]);
    if (rrhk_fit_kept(p)) axes[RRHK_AXIS_RX] = axes[RRHK_AXIS_RY] = 0;     /* still pushed from « Fit the picture » */
    wheel_axes(p, frame, axes);
    return true;
}

/* Enter on the Stick dead zone row: 0, 5, 10 ... 30 %, then 0 again; Delete (and Restore defaults): the machine's default (D51), 0 unless
 * it says. Kept in the player's gamepad section. */
void rrhk_deadzone_step(int p, bool reset) {
    if (p < 0 || p >= RRHK_MAX_PLAYERS) return;
    rrhk.deadzone[p] = reset ? machine_deadzone(rrhk.machine) : rrhk.deadzone[p] + 5 > RRHK_DEADZONE_MAX ? 0 : rrhk.deadzone[p] + 5;
    wchar_t sec[64], value[16];
    section(sec, p, true);
    swprintf(value, 16, L"%d", rrhk.deadzone[p]);
    if (!rrhk_write_ready() || !rr_ini_set(sec, L"deadzone", value, rrhk.ini_file))
        snprintf(rrhk.status, sizeof rrhk.status, "%s", rr_tr("Config unavailable"));
}

void rrhk_rumble(int p, uint16_t low, uint16_t high, uint32_t milliseconds) {
    const RrhkMachine *m = rrhk.machine;
    if (!m || !m->rumble || !rrhk.rumble || p < 0 || p >= RRHK_MAX_PLAYERS || !rrhk.pads[p]) return;
    SDL_GameControllerRumble(rrhk.pads[p], low, high, milliseconds);
}

void rrhk_rumble_stop(void) {
    if (!rrhk.machine || !rrhk.machine->rumble) return;
    for (int p = 0; p < RRHK_MAX_PLAYERS; ++p) if (rrhk.pads[p]) SDL_GameControllerRumble(rrhk.pads[p], 0, 0, 0);
}

/* D61: the « Pad light » row of F2 › Options: Dim orange, Off, Leave as it is, then Dim orange again. Kept in the base file (every
 * game of this folder); the pads open now take it at once. « Leave as it is » touches nothing, the colour shown stays. */
void rrhk_pad_light_cycle(void) {
    pad_light = (pad_light + 1) % RR_PAD_LIGHT_MODES;
    rr_pad_light_hint(pad_light);
    for (int p = 0; p < RRHK_MAX_PLAYERS; ++p) if (rrhk.pads[p]) pad_light_set(rrhk.pads[p], p);
    wchar_t wide[16];
    if (!rrhk_base_write_ready() || !rr_from_utf8(rr_pad_light_keys[pad_light], wide, 16) ||
        !rr_ini_set(L"Manettes", L"pad_light", wide, base_file))
        snprintf(rrhk.status, sizeof rrhk.status, "%s", rr_tr("Config unavailable"));
}
const char *rrhk_pad_light_value(void) {
    static const char *const shown[RR_PAD_LIGHT_MODES] = {"Dim orange", "Off", "Leave as it is"};
    return rr_tr(shown[pad_light]);
}
bool rrhk_pad_light_full(void) { return pad_light != RR_PAD_LIGHT_LEAVE; }

void rrhk_toggle_rumble(void) {
    rrhk.rumble = !rrhk.rumble;
    if (!rrhk.rumble) rrhk_rumble_stop();
    if (!rrhk_write_ready() || !rr_ini_set(L"Manettes", L"rumble", rrhk.rumble ? L"1" : L"0", rrhk.ini_file))
        snprintf(rrhk.status, sizeof rrhk.status, "%s", rr_tr("Config unavailable"));
}

/* The graphics options (D14). `--gfx` asks a value for this run only; a hidden-window test run starts from the defaults (the
 * reference setting every gate uses), never from the player's saved choice. */
static int gfx_forced[RRHK_MAX_GFX_OPTIONS];     /* 1 + the value `--gfx` asked for, 0: none */

bool rrhk_gfx_override(const RrhkMachine *machine, const char *assignment) {
    const char *equals = assignment ? strchr(assignment, '=') : NULL;
    if (!machine || !equals || equals == assignment || !equals[1]) return false;
    char *end = NULL;
    const long value = strtol(equals + 1, &end, 10);
    if (!end || *end) return false;
    const size_t length = (size_t)(equals - assignment);
    for (int i = 0; i < machine->gfx_option_count && i < RRHK_MAX_GFX_OPTIONS; ++i) {
        const RrhkGfxOption *option = &machine->gfx_options[i];
        size_t k = 0;
        while (k < length && option->ini_key[k] && option->ini_key[k] == (wchar_t)(unsigned char)assignment[k]) ++k;
        if (k != length || option->ini_key[k]) continue;
        if (value < 0 || value >= option->count) return false;
        gfx_forced[i] = (int)value + 1;
        return true;
    }
    return false;
}

/* 1.7.6: the screen format of this game (RrhkMachine.widescreen), under [<Console>.Widescreen], one key per game: its title
 * with every character but letters and digits turned to '_'. */
static wchar_t widescreen_key[64];
void rrhk_widescreen_load(const char *title) {
    const RrhkMachine *m = rrhk.machine;
    rrhk.widescreen = 0;
    widescreen_key[0] = 0;
    if (!m->widescreen || !title) return;
    size_t n = 0;
    for (const char *c = title; *c && n + 1 < sizeof widescreen_key / sizeof widescreen_key[0]; ++c)
        widescreen_key[n++] = (wchar_t)(((*c >= 'a' && *c <= 'z') || (*c >= 'A' && *c <= 'Z') || (*c >= '0' && *c <= '9')) ? *c : '_');
    widescreen_key[n] = 0;
    wchar_t section[80];
    swprintf(section, 80, L"%ls.Widescreen", m->ini_section);
    rrhk.widescreen = n && rr_ini_int(section, widescreen_key, 0, rrhk.read_file) == 1;
}
void rrhk_widescreen_toggle(void) {
    const RrhkMachine *m = rrhk.machine;
    if (!m->widescreen) return;
    rrhk.widescreen = !rrhk.widescreen;
    rrhk_notice(rrhk.widescreen ? "16:9" : "4:3", 1800);
    wchar_t section[80];
    swprintf(section, 80, L"%ls.Widescreen", m->ini_section);
    if (!widescreen_key[0] || !rrhk_write_ready() || !rr_ini_set(section, widescreen_key, rrhk.widescreen ? L"1" : L"0", rrhk.ini_file))
        snprintf(rrhk.status, sizeof rrhk.status, "%s", rr_tr("Config unavailable"));
}

/* D35: the CRT or LCD style's next (step 1) or previous (-1) value, named and kept in [<Console>.Video] crt_style / lcd_style.
 * Both in F3's order (retro_menu.h rr_menu_style_step: light, soft, sharp, Hyllian, arcade; the soft LCD screen, the real one, the
 * grid; Arthur, 7 and 16 December 2026). */
void rrhk_look_style_next(bool lcd, int step) {
    int *value = lcd ? &rrhk.lcd_style : &rrhk.crt_style;
    *value = rr_menu_style_step(*value, step, lcd, lcd ? RR_LCD_STYLES : RR_CRT_STYLES);
    rrhk_notice(lcd ? rrhk_lcd_style_name(*value) : rrhk_crt_style_name(*value), 1800);
    if (!rrhk_write_ready() || !rr_display_save(rrhk.ini_file, rrhk.data_dir, rrhk.video_section, lcd ? L"lcd_style" : L"crt_style", *value))
        snprintf(rrhk.status, sizeof rrhk.status, "%s", rr_tr("Config unavailable"));
}

/* G9: the style an F3 look sets (retro_menu.h), kept like the row's; F3 names the look itself. */
void rrhk_crt_style_set(int style) {
    if (style < 0 || style >= RR_CRT_STYLES || style == rrhk.crt_style) return;
    rrhk.crt_style = style;
    if (!rrhk_write_ready() || !rr_display_save(rrhk.ini_file, rrhk.data_dir, rrhk.video_section, L"crt_style", style))
        snprintf(rrhk.status, sizeof rrhk.status, "%s", rr_tr("Config unavailable"));
}
/* The LCD style an F3 look sets (the soft or the real screen), kept like the row's; F3 names the look itself. */
void rrhk_lcd_style_set(int style) {
    if (style < 0 || style >= RR_LCD_STYLES || style == rrhk.lcd_style) return;
    rrhk.lcd_style = style;
    if (!rrhk_write_ready() || !rr_display_save(rrhk.ini_file, rrhk.data_dir, rrhk.video_section, L"lcd_style", style))
        snprintf(rrhk.status, sizeof rrhk.status, "%s", rr_tr("Config unavailable"));
}

bool rrhk_crt_shown(void) { return rrhk.filter == RR_FILTER_CRT_FLAT || rrhk.filter == RR_FILTER_CRT_CURVED; }
bool rrhk_crt_curved(void) { return rrhk_crt_shown() ? rrhk.filter == RR_FILTER_CRT_CURVED : rrhk.crt_curved != 0; }
/* Compared with the file, not with the memory: an older game may have left the filter curved and no key, or changed the filter alone. */
void rrhk_crt_curved_set(bool curved) {
    rrhk.crt_curved = curved;
    if (!rrhk.ini_file[0] || (rr_ini_int(rrhk.video_section, L"crt_curved", 0, rrhk.read_file) == 1) == curved) return;
    if (!rrhk_write_ready() || !rr_display_save(rrhk.ini_file, rrhk.data_dir, rrhk.video_section, L"crt_curved", curved))
        snprintf(rrhk.status, sizeof rrhk.status, "%s", rr_tr("Config unavailable"));
}

/* D35, a 3D machine's « CRT picture »: the next value, named and kept in [<Console>.Video] crt_picture. */
void rrhk_crt_picture_next(int step) {
    rrhk.crt_picture = ((rrhk.crt_picture + step) % RRHK_CRT_PICTURES + RRHK_CRT_PICTURES) % RRHK_CRT_PICTURES;
    rrhk_notice(rrhk_crt_picture_name(rrhk.crt_picture), 1800);
    if (!rrhk_write_ready() || !rr_display_save(rrhk.ini_file, rrhk.data_dir, rrhk.video_section, L"crt_picture", rrhk.crt_picture))
        snprintf(rrhk.status, sizeof rrhk.status, "%s", rr_tr("Config unavailable"));
}
/* D35, « CRT mask »: the next value, named and kept in [<Console>.Video] crt_mask. */
void rrhk_crt_mask_next(int step) {
    rrhk.crt_mask = ((rrhk.crt_mask + step) % RR_CRT_MASKS + RR_CRT_MASKS) % RR_CRT_MASKS;
    rrhk_notice(rrhk_crt_mask_name(rrhk.crt_mask), 1800);
    if (!rrhk_write_ready() || !rr_display_save(rrhk.ini_file, rrhk.data_dir, rrhk.video_section, L"crt_mask", rrhk.crt_mask))
        snprintf(rrhk.status, sizeof rrhk.status, "%s", rr_tr("Config unavailable"));
}
/* D74, « Picture shape »: square pixels or a television's, named and kept in [<Console>.Video] picture_shape (0, 1). The window follows at once. */
void rrhk_tv_shape_next(void) {
    const RrhkMachine *m = rrhk.machine;
    SDL_Window *win = rrhk_window();
    if (!m->tv_width) return;
    rrhk.tv_shape = !rrhk.tv_shape;
    if (win && m->minimum_window) SDL_SetWindowMinimumSize(win, rrhk_shown_width(), m->raster_height());
    rrhk_window_shape_changed();
    rrhk_notice(rr_tr(rrhk.tv_shape ? "TV" : "Square pixels"), 1800);
    if (!rrhk_write_ready() || !rr_display_save(rrhk.ini_file, rrhk.data_dir, rrhk.video_section, L"picture_shape", rrhk.tv_shape))
        snprintf(rrhk.status, sizeof rrhk.status, "%s", rr_tr("Config unavailable"));
}
/* D65: the size where the player is; set at each step, written once (rrhk_events.c: let go, the bar left, the game closed). */
void rrhk_fit_now(int *width, int *height) {
    const int full = !fit_pair_now();
    *width = rrhk.fit_w[full] ? rrhk.fit_w[full] : 100; *height = rrhk.fit_h[full] ? rrhk.fit_h[full] : 100;
}
void rrhk_fit_set(int width, int height) {
    const int first = 2 * fit_pair_now(), wanted[2] = {width, height};
    for (int i = 0; i < 2; ++i) {
        const int size = SDL_max(RRHK_FIT_MIN, SDL_min(RRHK_FIT_MAX, wanted[i]));
        if (*fit_value(first + i) != size) { *fit_value(first + i) = size; fit_changed |= 1u << (first + i); }
    }
}
bool rrhk_fit_save(void) {
    const unsigned changed = fit_changed;
    fit_changed = 0;                  /* a folder that refuses is not tried again at every frame */
    if (!changed) return true;
    bool kept = true, game = false;
    for (int i = 0; i < 4; ++i) if (changed & 1u << i) {
        if (fit_game_pair[fit_pair(i)]) { game = true; continue; }        /* D68: a framed pair is this game's */
        kept = kept && rrhk_write_ready() &&
               rr_display_save(rrhk.ini_file, rrhk.data_dir, rrhk.video_section, fit_keys[i], *fit_value(i));
    }
    return game ? fit_game_write() && kept : kept;
}

/* The filters a machine offers. The LCD look is a handheld's. xBR and Scale2x are pixel-art filters: a machine with a graphics
 * page (D14: the 3D machines, whose picture is drawn at an internal resolution) does not offer them (the owner, 30 November
 * 2026: « on enlève le Scale2x et xBR de la PlayStation et de la Nintendo 64 »). F3's looks skip the filters not offered. */
bool rrhk_filter_offered(int filter) {
    const RrhkMachine *m = rrhk.machine;
    if (filter == RR_FILTER_LCD) return m && m->lcd_screen;
    if (filter == 1 || filter == 2) return !m || m->gfx_option_count <= 0;
    return true;
}

/* The style of the look the filter shows (rrhk_video.c): the CRT style, the panel of the LCD's real screen (also SameBoy's and
 * Authentic GBC's, drawn by the card), -1 for the grid. */
int rrhk_look_style(void) {
    const RrhkMachine *m = rrhk.machine;
    if (rrhk.filter == RR_FILTER_LCD)    /* a panel key (scanlines.h): the soft screen's is the panel + RR_PANELS */
        return rrhk.lcd_style == RR_LCD_GRID ? -1 : (m->lcd_panel ? m->lcd_panel() : RR_PANEL_TFT) + (rrhk.lcd_style == RR_LCD_SOFT ? RR_PANELS : 0);
    return rrhk.crt_style;
}

int rrhk_gfx_value(int option) { return option >= 0 && option < RRHK_MAX_GFX_OPTIONS ? rrhk.gfx[option] : 0; }

void rrhk_gfx_start(bool test_run) {
    const RrhkMachine *m = rrhk.machine;
    for (int i = 0; i < m->gfx_option_count && i < RRHK_MAX_GFX_OPTIONS; ++i) {
        if (test_run) rrhk.gfx[i] = m->gfx_options[i].def;
        if (gfx_forced[i]) rrhk.gfx[i] = gfx_forced[i] - 1;
        if (m->gfx_apply) m->gfx_apply(i, rrhk.gfx[i]);
    }
}

void rrhk_gfx_set(int option, int value) {
    const RrhkMachine *m = rrhk.machine;
    if (option < 0 || option >= m->gfx_option_count || option >= RRHK_MAX_GFX_OPTIONS) return;
    const RrhkGfxOption *o = &m->gfx_options[option];
    if (value < 0 || value >= o->count) return;
    rrhk.gfx[option] = value;
    if (m->gfx_apply) m->gfx_apply(option, value);
    wchar_t text[16];
    swprintf(text, 16, L"%d", value);
    if (!rrhk_write_ready() || !rr_ini_set(rrhk.video_section, o->ini_key, text, rrhk.ini_file))
        snprintf(rrhk.status, sizeof rrhk.status, "%s", rr_tr("Config unavailable"));
}

void rrhk_gfx_defaults(void) {
    const RrhkMachine *m = rrhk.machine;
    for (int i = 0; i < m->gfx_option_count && i < RRHK_MAX_GFX_OPTIONS; ++i) rrhk_gfx_set(i, m->gfx_options[i].def);
}
