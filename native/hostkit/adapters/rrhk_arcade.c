/* The host-kit adapter of every machine on the arcade player (native/arcade_player): the kit's contract over arcade_core.h. It names no machine: the board's table and the
 * set's generated tables say everything. MIT, Retro-Recomp. */
#ifndef SDL_MAIN_HANDLED
#define SDL_MAIN_HANDLED
#endif
#include <SDL.h>
#include <stdlib.h>
#include <string.h>
#include "arcade_window.h"
#include "arcade_dip_page.h"
#include "arcade_hints.h"
#include "arcade_saves.h"
#include "console16_state.h"
#include "retro_menu.h"
#include "platform_io.h"
#include "hostkit/hostkit.h"
#include "hostkit/hostkit_session.h"

/* The first twelve are the CPS boards' rows, keys and pad buttons included, so that a player's habits hold. The last two are the buttons inside the cabinet, under the names written there
 * and in the games' own menus (not translated, as the DIP switches): keys 0 and 9, no pad button until the player binds one. Buttons 7 and 8 have no row yet. */
#define NO_PAD PADS(SDL_CONTROLLER_BUTTON_INVALID)
#define PADS(button) {button, button, button, button}
enum { ROW_UP = 8, ROW_DOWN, ROW_LEFT, ROW_RIGHT, ROWS = 14 };
static const RrhkAction actions[ROWS] = {
    {"Button 1", L"B1", 1 << ARCADE_B1, RRHK_FACE, 0, {SDL_SCANCODE_S, SDL_SCANCODE_KP_7}, PADS(SDL_CONTROLLER_BUTTON_A), NULL, SDLK_w},
    {"Button 2", L"B2", 1 << ARCADE_B2, RRHK_FACE, 0, {SDL_SCANCODE_D, SDL_SCANCODE_KP_8}, PADS(SDL_CONTROLLER_BUTTON_B), NULL, SDLK_x},
    {"Button 3", L"B3", 1 << ARCADE_B3, RRHK_FACE, 0, {SDL_SCANCODE_F, SDL_SCANCODE_KP_9}, PADS(SDL_CONTROLLER_BUTTON_X), NULL, SDLK_c},
    {"Button 4", L"B4", 1 << ARCADE_B4, RRHK_FACE, 0, {SDL_SCANCODE_E, SDL_SCANCODE_KP_4}, PADS(SDL_CONTROLLER_BUTTON_Y), NULL, SDLK_a},
    {"Button 5", L"B5", 1 << ARCADE_B5, RRHK_FACE, 0, {SDL_SCANCODE_R, SDL_SCANCODE_KP_6}, PADS(SDL_CONTROLLER_BUTTON_LEFTSHOULDER), NULL, SDLK_s},
    {"Button 6", L"B6", 1 << ARCADE_B6, RRHK_FACE, 0, {SDL_SCANCODE_T, SDL_SCANCODE_KP_PLUS}, PADS(SDL_CONTROLLER_BUTTON_RIGHTSHOULDER), NULL, SDLK_d},
    {"Start", L"Start", 1 << ARCADE_START, RRHK_SYSTEM, 0, {SDL_SCANCODE_RETURN, SDL_SCANCODE_KP_ENTER}, PADS(SDL_CONTROLLER_BUTTON_START), NULL, 0},
    {"Coin", L"Coin", 1 << ARCADE_COIN, RRHK_SYSTEM, 0, {SDL_SCANCODE_LSHIFT, SDL_SCANCODE_KP_0}, PADS(SDL_CONTROLLER_BUTTON_BACK), NULL, 0},
    {"Up", L"Up", 1 << ARCADE_UP, RRHK_DIR, 0, {SDL_SCANCODE_UP, SDL_SCANCODE_KP_5}, PADS(SDL_CONTROLLER_BUTTON_DPAD_UP), NULL, 0},
    {"Down", L"Down", 1 << ARCADE_DOWN, RRHK_DIR, 0, {SDL_SCANCODE_DOWN, SDL_SCANCODE_KP_2}, PADS(SDL_CONTROLLER_BUTTON_DPAD_DOWN), NULL, 0},
    {"Left", L"Left", 1 << ARCADE_LEFT, RRHK_DIR, 0, {SDL_SCANCODE_LEFT, SDL_SCANCODE_KP_1}, PADS(SDL_CONTROLLER_BUTTON_DPAD_LEFT), NULL, 0},
    {"Right", L"Right", 1 << ARCADE_RIGHT, RRHK_DIR, 0, {SDL_SCANCODE_RIGHT, SDL_SCANCODE_KP_3}, PADS(SDL_CONTROLLER_BUTTON_DPAD_RIGHT), NULL, 0},
    {"Test", L"Test", 1 << ARCADE_TEST, RRHK_SYSTEM, 0, {SDL_SCANCODE_0, 0}, NO_PAD, NULL, 0},
    {"Service", L"Service", 1 << ARCADE_SERVICE, RRHK_SYSTEM, 0, {SDL_SCANCODE_9, 0}, NO_PAD, NULL, 0}};

static SDL_AudioStream *resampler;
static bool sound_waits;                        /* the last frame's sound was not given to the kit yet */
static uint32_t *turned;
static int turned_side;

/* A control that keeps its place (a gear lever) shows nothing of it on most screens: a notice says each change. Only in frames the player sees: a frame a session
 * runs again silently leaves `said` alone, so a change it makes is said at the next frame seen, once; a loaded state or a restart is no change. */
static uint32_t said;
static bool said_known;
static void toggle_notices(void)
{
    const uint32_t now = arcade_toggles_kept();
    for (int n = 0; said_known && n < arcade_game.toggle_count; ++n) {
        const ArcadeToggle *toggle = &arcade_game.toggles[n];
        const uint32_t own = 1u << (toggle->number - 1);
        if (!((now ^ said) & own)) continue;
        char text[96];
        if (toggle->form == ARCADE_TOGGLE_GEAR) snprintf(text, sizeof text, "%s", rr_tr(now & own ? "Gear: High" : "Gear: Low"));
        else snprintf(text, sizeof text, "%s: %s", toggle->name, rr_tr(now & own ? "ON" : "OFF"));
        rrhk_notice(text, 1500);
    }
    said = now;
    said_known = true;
}

void arcade_window_discontinuity(void)
{
    said_known = false;
    sound_waits = false;
    if (resampler) SDL_AudioStreamClear(resampler);
    if (rrhk_window()) rrhk_autofire_reset();
}

/* ------------------------------------------------------------------ the frame */
static int players(void) { return arcade_game.players < RRHK_MAX_PLAYERS ? arcade_game.players : RRHK_MAX_PLAYERS; }

/* Light guns: the kit's reticle in the shown picture (display_width() across, not the board's pixels), turned back to a place of the board's.
 * display_width() follows the picture's height, the same on every seat. A TURNED gun set on a board whose width changes (System 32) would follow the last picture's
 * width instead, which no state holds: there is none today. The trigger is Button 1, the gun's other buttons 2 and 3. */
static ArcadeGun aim[ARCADE_GUNS];
static uint16_t trigger[ARCADE_GUNS];
static int guns(void) { return arcade_game.guns < RRHK_GUNS ? arcade_game.guns : RRHK_GUNS; }
static int visible_height(void), display_width(void);
static void pointer_input(int player, RrhkPointer p)
{
    if (player < 0 || player >= guns()) return;
    /* Off the screen the core keeps the last position (arcade_core.c: it is in the states, so a frame that runs again has the same) and the board is told. */
    aim[player] = p.offscreen ? (ArcadeGun){0, 0, 1, 0} : arcade_gun_shown(p.x, p.y, display_width(), visible_height(), arcade_game.rotation);
    trigger[player] = (uint16_t)((p.fire ? 1 << ARCADE_B1 : 0) | (p.aux ? 1 << ARCADE_B2 : 0) | (p.secondary ? 1 << ARCADE_B3 : 0) | (p.start ? 1 << ARCADE_START : 0));
}
/* D49: a gun set's first start plays its own adjustment, a few frames at a time, before the game: the picture stays dark, nothing is heard, a notice says it.
 * Each window frame spends about SETTING_MS on it. Alone only: a match is set before its window opens (match_guns). */
#define SETTING_MS 14
static bool setting;
static bool dark;                 /* a match whose guns were just set: nothing of the adjustment is shown before its first frame */
/* Until the adjustment has run to its end the board's memory is half set: nothing of it is kept (the save file, a state, the last session), so that a game closed
 * during it plays it again at the next start instead of keeping empty limits for ever. */
static bool half_set;
/* The kit's write (a match's end; a phone's player who leaves the screen): never a memory whose guns are not set, or no later start would set them. */
static bool saves_commit(void) { return !half_set && arcade_saves_commit(); }
static void setting_begin(void) { setting = half_set = arcade_set_guns_begin(arcade_game.gun_setting, GUN_SETTING_SETTLE); }
static bool state_ready(void) { return !setting && rr16_state_ready(); }
static bool setting_frame(void)
{
    const Uint64 begun = SDL_GetPerformanceCounter(), budget = SDL_GetPerformanceFrequency() * SETTING_MS / 1000;
    int done;
    do done = arcade_set_guns_step(20); while (done >= 0 && done < 100 && SDL_GetPerformanceCounter() - begun < budget);
    if (done < 0 || done >= 100) {
        setting = false;
        half_set = done < 0;
        fprintf(stderr, done < 0 ? "[host] the guns' adjustment failed; the game starts as it is\n" : "[host] guns set by the game's own adjustment (a first start)\n");
        rrhk_notice(rr_tr(done < 0 ? "Guns not set: the game asks for it" : "Guns set"), 2000);
        return true;
    }
    char text[96];
    snprintf(text, sizeof text, rr_tr("Setting the guns, once only... %d%%"), done);
    rrhk_notice(text, 500);
    return true;
}
/* Start on a cabinet without a Start button (arcade_game.start_is_button1), where Button 1 joins, continues and plays: the pad's Start stands for Button 1, and must
 * do nothing to a player already in the game (Discord, 2 January 2027: a turtle jumped). Made of the seat's own controls alone, so it reads no memory of a game and is the
 * same on every PC of a match:
 * - until the seat has put a coin in, Start is Button 1: a game on free play starts as it always did;
 * - then a coin (the free credit of « Service » too) makes Start ready. What ends that: the player's own Button 1, which joins as well as Start does, or the first
 *   direction or button that follows Start. Not Start itself: a Start the game was not ready for can be pressed again. Until the next coin Start presses nothing;
 *   Button 1 is always the cabinet's own way.
 * - a coin put in by a player who has joined before is for a continue screen or for more lives: any button but Start says he is playing and ends it. His directions
 *   alone do not: a stick moved before Start, at the continue screen, would leave him without it.
 * Several coins before one Start make it ready once, not once each: most of these games turn every coin into lives or time at once (MAME 0.289: tmnt, tmnt2, punkshot), and
 * each coin too many would be a jump later. Sunset Riders and Laser Ghost keep credits: there the next ones are used with Button 1.
 * The seats' places are in the snapshots and in the digest, never in a quick state (its format is the game's): after one is loaded Start is ready until the
 * player's next direction or button, on free play too, where no coin makes it ready again. tools/arcade_start_selftest.py compiles the text between the two
 * marks, then this whole file for what keeps the places. */
/* arcade start: begin */
enum { COIN_SEEN = 1, COIN_HELD = 2, START_READY = 4, START_USED = 8, SEAT_JOINED = 16, COIN_START_LOADED = COIN_SEEN | START_READY | START_USED };
static uint16_t coin_start_word(uint8_t *seat, uint16_t pad)
{
    const uint16_t money = 1 << ARCADE_COIN | 1 << ARCADE_SERVICE, aside = (uint16_t)(money | 1 << ARCADE_START | 1 << ARCADE_TEST);
    const uint16_t ways = 1 << ARCADE_UP | 1 << ARCADE_DOWN | 1 << ARCADE_LEFT | 1 << ARCADE_RIGHT, own = pad & (uint16_t)~aside;
    unsigned now = *seat;
    if (!(pad & money)) now &= ~(unsigned)COIN_HELD;
    else if (!(now & COIN_HELD)) now = (now & SEAT_JOINED) | COIN_SEEN | COIN_HELD | START_READY;
    const bool start = pad >> ARCADE_START & 1;
    if (now & START_READY && (own & (now & SEAT_JOINED ? (uint16_t)~ways : 1 << ARCADE_B1) || (!start && now & START_USED && own)))
        now = (now & ~(unsigned)(START_READY | START_USED)) | SEAT_JOINED;
    if (start) {
        if (now & START_READY) now |= START_USED;
        if (now & START_READY || !(now & COIN_SEEN)) pad |= 1 << ARCADE_B1;
    }
    *seat = (uint8_t)now;
    return pad;
}
/* arcade start: end */
static uint8_t coin_start[RRHK_MAX_PLAYERS];
static size_t coin_start_bytes(void) { return arcade_game.start_is_button1 ? sizeof coin_start : 0; }
static bool state_file(const wchar_t *path, bool load)
{
    if (!rr16_state_file(path, load)) return false;
    for (int seat = 0; load && seat < RRHK_MAX_PLAYERS; ++seat) coin_start[seat] = COIN_START_LOADED;
    return true;
}
/* The words of players 3 and 4 are read here and not in a hook before the frame: a frame a session runs again calls run_frame only (hostkit_session.h). */
static bool run_frame(uint16_t p1, uint16_t p2)
{
    if (setting) return setting_frame();
    dark = false;
    ArcadeHeld held;
    memset(&held, 0, sizeof held);
    const uint64_t frame = arcade_frame_index();
    held.pad[0] = p1; held.pad[1] = p2;
    for (int seat = 2; seat < players(); ++seat) held.pad[seat] = rrhk_pad_word(seat, frame);
    held.live = true;
    /* In a session the kit gives every seat the same sticks, so the positions stay equal on every PC. */
    if (arcade_game.analog_count) for (int seat = 0; seat < players(); ++seat) rrhk_pad_axes(seat, frame, held.axis[seat]);
    for (int gun = 0; gun < guns(); ++gun) {
        held.gun[gun] = aim[gun];
        held.pad[gun] |= trigger[gun];
    }
    if (arcade_game.start_is_button1)                                    /* after the guns: a trigger is a button, and a gun may have a Start of its own */
        for (int seat = 0; seat < players(); ++seat) held.pad[seat] = coin_start_word(&coin_start[seat], held.pad[seat]);
    arcade_hints_frame();
    arcade_step(&held);
    if (!rrhk_session_silent()) { if (!half_set) arcade_saves_frame(SDL_GetTicks64()); toggle_notices(); }
    sound_waits = true;
    static const char *told;
    const char *reason = arcade_stopped();
    if (reason && !told) rrhk_notice(reason, 15000);                     /* once, until a state or a restart takes it away */
    told = reason;
    return true;
}
static uint64_t input_frame(void) { return arcade_frame_index(); }
static void reset(void)
{
    arcade_restart();
    memset(coin_start, 0, sizeof coin_start);
    if (setting) setting_begin();                                       /* the adjustment from its first row again */
    arcade_window_discontinuity();
}

/* ------------------------------------------------------------------ picture */
static ArcadePicture shown(void) { ArcadePicture picture; arcade_machine()->picture(0, &picture); return picture; }
static bool sideways(void) { return arcade_game.rotation == 90 || arcade_game.rotation == 270; }
static int visible_width(void) { const ArcadePicture p = shown(); return sideways() ? p.height : p.width; }
static int visible_height(void) { const ArcadePicture p = shown(); return sideways() ? p.width : p.height; }
/* An arcade monitor is 4:3, or 3:4 on its side, whatever the board's pixels. */
static int display_width(void) { return sideways() ? visible_height() * 3 / 4 : (visible_height() * 4 + 1) / 3; }
/* The store is square so that both orientations fit. ROT270: the monitor is turned a quarter counter-clockwise. */
static const uint32_t *pixels(void)
{
    const ArcadePicture p = shown();
    if (setting || dark) {                                                /* D49: the adjustment is not the player's to see */
        for (size_t at = 0; at < (size_t)turned_side * turned_side; ++at) turned[at] = 0xff000000u;
        return turned;
    }
    for (int y = 0; y < p.height; ++y) {
        const uint32_t *line = p.pixels + (size_t)y * p.pitch;
        for (int x = 0; x < p.width; ++x) {
            size_t at;
            switch (arcade_game.rotation) {
            case 90: at = (size_t)x * turned_side + (p.height - 1 - y); break;
            case 180: at = (size_t)(p.height - 1 - y) * turned_side + (p.width - 1 - x); break;
            case 270: at = (size_t)(p.width - 1 - x) * turned_side + y; break;
            default: at = (size_t)y * turned_side + x; break;
            }
            turned[at] = line[x] | 0xff000000u;
        }
    }
    return turned;
}

/* ------------------------------------------------------------------ sound: the board's rate to 48 kHz stereo */
static size_t audio(int16_t *out, size_t capacity)
{
    const ArcadeBoard *board = arcade_machine();
    if (!resampler) resampler = SDL_NewAudioStream(AUDIO_S16SYS, 2, (int)((board->audio_numerator + board->audio_denominator / 2) / board->audio_denominator), AUDIO_S16SYS, 2, 48000);
    if (!resampler) return 0;
    if (sound_waits) {
        size_t count = 0;
        const int16_t *made = board->audio(&count);
        int16_t stereo[1024];
        sound_waits = false;
        for (size_t done = 0; done < count;) {
            const size_t n = count - done > 512 ? 512 : count - done;
            for (size_t k = 0; k < n; ++k) {
                stereo[2 * k] = made[(done + k) * board->audio_channels];
                stereo[2 * k + 1] = made[(done + k) * board->audio_channels + board->audio_channels - 1];
            }
            if (SDL_AudioStreamPut(resampler, stereo, (int)(n * 4))) return 0;
            done += n;
        }
    }
    const int bytes = SDL_AudioStreamGet(resampler, out, (int)(capacity * 2));
    return bytes > 0 ? (size_t)bytes / 2 : 0;
}
static void pause_sound(bool paused) { if (paused && resampler) SDL_AudioStreamClear(resampler); }

/* ------------------------------------------------------------------ the counters the window shows: one processor apart from the others */
static uint64_t count_of(bool sound)
{
    ArcadeCpu cpus[ARCADE_CPUS];
    uint64_t total = 0;
    for (int n = arcade_machine()->cpus(cpus); n-- > 0;)
        if (cpus[n].role != ARCADE_DEVICE && (cpus[n].role == ARCADE_SOUND || cpus[n].role == ARCADE_SOUND2) == sound) total += cpus[n].interpreted;
    return total;
}
static uint64_t interpreted(void) { return count_of(false); }
static uint64_t sound_interpreted(void) { return count_of(true); }
static void help_rows(RrhkHelp *help) { rrhk_help_sound_note(help); }

/* ------------------------------------------------------------------ switches kept in the preferences, and sent in a session */
static void dip_section(wchar_t *out, size_t size)
{
    size_t n = 0;
    for (const wchar_t *p = arcade_machine()->ini_section; *p && n + 1 < size; ++p) out[n++] = *p;
    for (const wchar_t *p = L".Dips."; *p && n + 1 < size; ++p) out[n++] = *p;
    for (const char *p = arcade_game.set; *p && n + 1 < size; ++p) out[n++] = (wchar_t)(unsigned char)*p;
    out[n] = 0;
}
/* A switch is kept as « <port>.<mask> = <value> »: a catalogue that gains or moves a row never moves a player's choice. */
static void dip_key(const ArcadeDip *dip, wchar_t *out, size_t size)
{
    size_t n = 0;
    for (const char *p = arcade_game.port_names[dip->port]; *p && n + 12 < size; ++p) out[n++] = (wchar_t)(unsigned char)*p;
    swprintf(out + n, size - n, L".%x", (unsigned)dip->mask);
}
static void settings_loaded(RrhkUi *ui)
{
    wchar_t section[96], key[48];
    if (!ui->ini_file[0]) return;
    dip_section(section, 96);
    for (int n = 0; n < arcade_game.dip_count; ++n) {
        const ArcadeDip *dip = &arcade_game.dips[n];
        dip_key(dip, key, 48);
        const int stored = rr_ini_int(section, key, -1, ui->ini_file);
        for (int k = 0; stored >= 0 && k < dip->count; ++k) if ((uint32_t)stored == dip->values[k]) arcade_dip_set(n, k);     /* an unknown value keeps the default */
    }
}
/* arcade_dip_page.h: the page calls it after a change. Nothing in a session, or without a preferences file. */
void arcade_dips_store(void)
{
    wchar_t section[96], key[48], value[16];
    if (rrhk_session_active() || !rrhk_ui()->ini_file[0]) return;
    dip_section(section, 96);
    if (!rrhk_write_ready()) return;
    for (int n = 0; n < arcade_game.dip_count; ++n) {
        const int setting = arcade_dip_setting(n);
        if (setting < 0) continue;
        dip_key(&arcade_game.dips[n], key, 48);
        swprintf(value, 16, L"%u", (unsigned)arcade_game.dips[n].values[setting]);
        rr_ini_set(section, key, value, rrhk_ui()->ini_file);
    }
}
static size_t session_options(char *out, size_t capacity)
{
    const int n = arcade_game.dip_count ? snprintf(out, capacity, "dips=") : 0;
    if (n <= 0 || (size_t)n >= capacity) return 0;
    const size_t rest = arcade_dips_text(out + n, capacity - (size_t)n);
    return rest ? (size_t)n + rest : 0;
}
static bool session_option(const char *key, const char *value) { return !strcmp(key, "dips") && arcade_dips_parse(value); }

/* ------------------------------------------------------------------ multiplayer */
static size_t snap_bytes(void) { return arcade_snap_bytes() + coin_start_bytes(); }
static size_t snap_save(void *buffer, size_t capacity)
{
    const size_t bytes = snap_bytes();
    if (!buffer || capacity < bytes) return 0;
    arcade_snap_save(buffer);
    memcpy((uint8_t *)buffer + arcade_snap_bytes(), coin_start, coin_start_bytes());
    return bytes;
}
static bool snap_load(const void *buffer, size_t size)
{
    if (size != snap_bytes() || !arcade_snap_load(buffer, arcade_snap_bytes())) return false;
    memcpy(coin_start, (const uint8_t *)buffer + arcade_snap_bytes(), coin_start_bytes());
    sound_waits = false;
    return true;
}
static uint64_t digest(void)
{
    uint64_t hash = arcade_digest();
    for (size_t n = 0; n < coin_start_bytes(); ++n) hash = (hash ^ coin_start[n]) * 1099511628211ull;
    return hash;
}

/* A cabinet driven with a wheel or with pedals: its catalogue's controls (D46). */
static int driven(void)
{
    for (int n = 0; n < arcade_game.analog_count; ++n)
        if (arcade_game.analogs[n].kind == ARCADE_WHEEL || arcade_game.analogs[n].kind == ARCADE_PEDAL) return RRHK_WHEEL_GAME;
    return RRHK_WHEEL_NONE;
}
static void side_effects(bool allowed) { arcade_saves_side_effects(allowed); arcade_hints_side_effects(allowed); }
static void finished(double elapsed) { (void)elapsed; arcade_hints_keep(); }

const RrhkMachine *rrhk_adapter(void)
{
    static RrhkMachine machine;
    static double seconds;
    if (!machine.actions) {
        const ArcadeBoard *board = arcade_machine();
        turned_side = board->max_width > board->max_height ? board->max_width : board->max_height;
        turned = calloc((size_t)turned_side * turned_side, sizeof *turned);
        if (!turned) { fprintf(stderr, "Not enough memory for the picture.\n"); exit(3); }
        seconds = (double)board->frames_denominator / board->frames_numerator;
        machine = (RrhkMachine){
            .ini_section = board->ini_section, .console_name = board->name, .crt_style = RRHK_CRT_ARCADE, .arcade = true, .table_players = RRHK_MAX_PLAYERS, .players = players,
            .actions = actions, .action_count = ROWS, .up = ROW_UP, .down = ROW_DOWN, .left = ROW_LEFT, .right = ROW_RIGHT, .start = ARCADE_START,
            .max_width = turned_side, .max_height = turned_side, .frame_seconds = seconds, .reset = reset, .run_frame = run_frame, .pause = pause_sound,
            .pixels = pixels, .visible_width = visible_width, .visible_height = visible_height, .raster_height = visible_height, .display_width = display_width,
            .audio = audio, .interpreted = interpreted, .audio_interpreted = sound_interpreted, .state_path = rr16_state_path, .state_ready = state_ready,
            .state_file = state_file, .resume = true, .input_frame = input_frame, .settings_loaded = settings_loaded, .help_rows = help_rows,
            .snap_bound = snap_bytes, .snap_save = snap_save, .snap_load = snap_load, .digest = digest,
            /* the two sticks move the analogue controls; the left one then no longer stands for the four directions */
            .analog_sticks = arcade_game.analog_count ? 2 : 0, .stick_deadzone = arcade_game.analog_count ? 15 : 0, .pedals = arcade_has_pedals(),
            .pointer = arcade_game.guns ? RRHK_POINTER_GUNCON : RRHK_POINTER_NONE, .pointer_input = arcade_game.guns ? pointer_input : NULL, .pointer_players = guns(),
            .pointer_keeps_player2 = arcade_game.guns > 0,          /* a coin, the joystick and the buttons a gun does not have */
            .session_option = session_option, .session_options = session_options, /* a gun set has the reticle's page, then its switches' */
            .page = arcade_game.guns ? &rrhk_pointer_page : NULL, .page2 = arcade_game.dip_count ? &arcade_dip_page : NULL,
            .pointer_name = "Light gun", .wheel = driven(),
            .side_effects = side_effects, .finished = finished,
            /* a cabinet that keeps nothing has no save to send or to write back: the kit then does what it does for a machine without the hooks */
            .session_save = board->save_count ? arcade_saves_session : NULL, .session_save_put = board->save_count ? arcade_saves_session_put : NULL,
            .session_save_commit = board->save_count ? saves_commit : NULL,
            .save_notice = arcade_saves_notice,
        };
    }
    return &machine;
}

/* A gun set that never ran, in a match. Its host plays the adjustment here, before the window and before the game says its save: every seat then starts from
 * guns that are set. A guest has nothing to play: it starts from the host's memory, and its own next start alone will set its guns. The converter says which
 * one this game is (RETRORECOMP_NETPLAY_HOST=1, netplay/session_game.py); an older one says nothing, and the match runs as the cabinet first starts.
 * 30 December 2026: the adjustment was left to the first frame of the match, which ended the game there (Line of Fire, on two PCs). */
static bool match_asked(void) { const char *pipes = getenv(RRHK_SESSION_ENV); return pipes && *pipes; }
/* The adjustment, then the board as a guest's stands: just started, and given what the adjustment wrote. The board of before the adjustment is taken whole and put
 * back: a restart is not enough, since a 68000's reset leaves its registers as they were, and the match would be refused (another start on each PC). */
static bool match_guns_set(void)
{
    const size_t board = arcade_snap_bytes(), size = arcade_saves_session(NULL, 0);
    uint8_t *const start = board && size ? malloc(board + size) : NULL, *const set = start ? start + board : NULL;
    if (!start) return false;
    arcade_snap_save(start);
    bool ok = arcade_set_guns(arcade_game.gun_setting, GUN_SETTING_SETTLE) && arcade_saves_session(set, size) == size;
    ok = arcade_snap_load(start, board) && ok && arcade_saves_session_put(set, size);
    free(start);
    return ok;
}
static void match_guns(void)
{
    const char *host = getenv("RETRORECOMP_NETPLAY_HOST");
    half_set = !(host && !strcmp(host, "1") && match_guns_set());
    dark = !half_set;
    fprintf(stderr, half_set ? "[host] a first start in a match: the guns of this PC's own game stay to be set\n" : "[host] guns set by the game's own adjustment (a first start, before the match)\n");
}

int arcade_window(void)
{
    arcade_saves_begin(NULL);                                             /* false: the game plays on without saving, and says it */
    /* D49: a gun set on its first start (no saved memory yet) plays its own adjustment, a few frames a window frame with a notice (setting_frame), so that a
     * player alone with a mouse is not stopped by it (Laser Ghost asks for two players' buttons together, Alien3 its test menu for the gun limits a blank
     * EEPROM lacks). The saved memory keeps it from then on. */
    if (arcade_saves_fresh() && arcade_game.gun_setting) { if (match_asked()) match_guns(); else setting_begin(); }
    int result = rrhk_main(rrhk_adapter(), arcade_game.title, sideways() ? 2 : 3);
    if (half_set) arcade_saves_side_effects(false);
    if (!arcade_saves_close()) { fprintf(stderr, "The cabinet's saved memory could not be written.\n"); result = result ? result : 3; }
    if (resampler) SDL_FreeAudioStream(resampler);
    resampler = NULL;
    free(turned);
    turned = NULL;
    return result;
}
