/* CPS-1 adapter: the machine contract of the host kit over the rr16_*
 * functions of the CPS-1 host, plus the board's DIP switch page. Original
 * RetroRecomp code: MIT; the linked machine keeps its own terms. */
#ifndef SDL_MAIN_HANDLED
#define SDL_MAIN_HANDLED
#endif
#include <SDL.h>
#include "retro_console16.h"
#include "cps1_host.h"
#include "cps1_machine.h"
#include "cps1_persistence.h"
#include "console16_state.h"
#include "retro_menu.h"
#include "platform_io.h"
#include "hostkit/hostkit.h"

static unsigned save_notice(void) { return rr_cps1_save_held() ? RRHK_SAVE_IN_USE : rr_cps1_save_failed() ? RRHK_SAVE_FAILED : rr_cps1_save_aside() ? RRHK_SAVE_ASIDE : 0; }

/* Bits follow cps1_host.h; each game maps them to its own ports. Players 3 and
 * 4 list no keys: the kit gives them its own (rrhk_input.c: directions, buttons
 * 1-3, Start and Coin), and F2 binds the rest. */
#define PADS(button) {button, button, button, button}
enum { A, B, C, X, Y, Z, START, COIN, UP, DOWN, LEFT, RIGHT, ACTIONS };
#define SYSTEM_AND_DIRECTIONS \
    {"Start", L"Start", 64, RRHK_SYSTEM, 0, {SDL_SCANCODE_RETURN, SDL_SCANCODE_KP_ENTER}, PADS(SDL_CONTROLLER_BUTTON_START)}, \
    {"Coin", L"Coin", 128, RRHK_SYSTEM, 0, {SDL_SCANCODE_LSHIFT, SDL_SCANCODE_KP_0}, PADS(SDL_CONTROLLER_BUTTON_BACK)}, \
    {"Up", L"Up", 256, RRHK_DIR, 0, {SDL_SCANCODE_UP, SDL_SCANCODE_KP_5}, PADS(SDL_CONTROLLER_BUTTON_DPAD_UP)}, \
    {"Down", L"Down", 512, RRHK_DIR, 0, {SDL_SCANCODE_DOWN, SDL_SCANCODE_KP_2}, PADS(SDL_CONTROLLER_BUTTON_DPAD_DOWN)}, \
    {"Left", L"Left", 1024, RRHK_DIR, 0, {SDL_SCANCODE_LEFT, SDL_SCANCODE_KP_1}, PADS(SDL_CONTROLLER_BUTTON_DPAD_LEFT)}, \
    {"Right", L"Right", 2048, RRHK_DIR, 0, {SDL_SCANCODE_RIGHT, SDL_SCANCODE_KP_3}, PADS(SDL_CONTROLLER_BUTTON_DPAD_RIGHT)}
static const RrhkAction actions[ACTIONS] = {
    {"Button 1", L"B1", 1, RRHK_FACE, 0, {SDL_SCANCODE_S, SDL_SCANCODE_KP_7}, PADS(SDL_CONTROLLER_BUTTON_A), NULL, SDLK_w},
    {"Button 2", L"B2", 2, RRHK_FACE, 0, {SDL_SCANCODE_D, SDL_SCANCODE_KP_8}, PADS(SDL_CONTROLLER_BUTTON_B), NULL, SDLK_x},
    {"Button 3", L"B3", 4, RRHK_FACE, 0, {SDL_SCANCODE_F, SDL_SCANCODE_KP_9}, PADS(SDL_CONTROLLER_BUTTON_X), NULL, SDLK_c},
    {"Button 4", L"B4", 8, RRHK_FACE, 0, {SDL_SCANCODE_E, SDL_SCANCODE_KP_4}, PADS(SDL_CONTROLLER_BUTTON_Y), NULL, SDLK_a},
    {"Button 5", L"B5", 16, RRHK_FACE, 0, {SDL_SCANCODE_R, SDL_SCANCODE_KP_6}, PADS(SDL_CONTROLLER_BUTTON_LEFTSHOULDER), NULL, SDLK_s},
    {"Button 6", L"B6", 32, RRHK_FACE, 0, {SDL_SCANCODE_T, SDL_SCANCODE_KP_PLUS}, PADS(SDL_CONTROLLER_BUTTON_RIGHTSHOULDER), NULL, SDLK_d},
    SYSTEM_AND_DIRECTIONS};
/* A six-button panel by place (D73): two rows of three, the punches (1 to 3) above on the left button, the top one and L1, the kicks (4 to 6) below on the
 * bottom button, the right one and R1. Which sets have one is the board's catalogue's word: buttons 5 and 6 are in this game's input table. */
static const RrhkAction six_actions[ACTIONS] = {
    {"Button 1", L"B1", 1, RRHK_FACE, 0, {SDL_SCANCODE_S, SDL_SCANCODE_KP_7}, PADS(SDL_CONTROLLER_BUTTON_X), NULL, SDLK_w, RRHK_FORMER_PAD(SDL_CONTROLLER_BUTTON_A)},
    {"Button 2", L"B2", 2, RRHK_FACE, 0, {SDL_SCANCODE_D, SDL_SCANCODE_KP_8}, PADS(SDL_CONTROLLER_BUTTON_Y), NULL, SDLK_x, RRHK_FORMER_PAD(SDL_CONTROLLER_BUTTON_B)},
    {"Button 3", L"B3", 4, RRHK_FACE, 0, {SDL_SCANCODE_F, SDL_SCANCODE_KP_9}, PADS(SDL_CONTROLLER_BUTTON_LEFTSHOULDER), NULL, SDLK_c, RRHK_FORMER_PAD(SDL_CONTROLLER_BUTTON_X)},
    {"Button 4", L"B4", 8, RRHK_FACE, 0, {SDL_SCANCODE_E, SDL_SCANCODE_KP_4}, PADS(SDL_CONTROLLER_BUTTON_A), NULL, SDLK_a, RRHK_FORMER_PAD(SDL_CONTROLLER_BUTTON_Y)},
    {"Button 5", L"B5", 16, RRHK_FACE, 0, {SDL_SCANCODE_R, SDL_SCANCODE_KP_6}, PADS(SDL_CONTROLLER_BUTTON_B), NULL, SDLK_s, RRHK_FORMER_PAD(SDL_CONTROLLER_BUTTON_LEFTSHOULDER)},
    {"Button 6", L"B6", 32, RRHK_FACE, 0, {SDL_SCANCODE_T, SDL_SCANCODE_KP_PLUS}, PADS(SDL_CONTROLLER_BUTTON_RIGHTSHOULDER), NULL, SDLK_d},
    SYSTEM_AND_DIRECTIONS};
static bool six_buttons(void) {
#ifdef RR_CPS1_INPUT_TABLE
    static const struct { int port; unsigned mask; int action, player; } inputs[] = {RR_CPS1_INPUT_TABLE};
    unsigned seen = 0;
    for (size_t i = 0; i < sizeof inputs / sizeof inputs[0]; ++i) if (inputs[i].player == 1 && inputs[i].action >= A && inputs[i].action <= Z) seen |= 1u << inputs[i].action;
    return seen == 0x3f;
#else
    return false;
#endif
}

/* Autofire counts guest frames; a reset or a load forgets held buttons. */
void rr16_host_discontinuity(void) { rrhk_autofire_reset(); }

/* DIP switches, per set in the export's settings file: applied before the
 * first frame and kept across Shift+F1 and F9. Only bits of known settings are
 * read back; anything else keeps the catalogue default. */
static const wchar_t *const dip_keys[3] = {L"DSWA", L"DSWB", L"DSWC"};
static void dip_section(wchar_t *out, size_t size) {
    const wchar_t *prefix = L"CPS1.Dips.";
    const char *set = RR_CPS1_SET;
    size_t n = 0;
    for (; prefix[n] && n + 1 < size; ++n) out[n] = prefix[n];
    for (size_t i = 0; set[i] && n + 1 < size; ++i) out[n++] = (wchar_t)(unsigned char)set[i];
    out[n] = 0;
}
static void settings_loaded(RrhkUi *ui) {
    if (!ui->ini_file[0] || !rr_cps1_dip_count()) return;
    wchar_t sec[64]; dip_section(sec, 64);
    uint16_t values[3]; rr_cps1_dip_values(values);
    bool stored_any = false;
    for (int port = 0; port < 3; ++port) {
        int stored = rr_ini_int(sec, dip_keys[port], -1, ui->ini_file);
        if (stored < 0 || stored > 0xffff) continue;
        for (int i = 0; i < rr_cps1_dip_count(); ++i) {
            const RrCps1Dip *dip = rr_cps1_dip(i);
            for (int k = 0; dip->port == port && k < dip->count; ++k)
                if ((stored & dip->mask) == dip->values[k]) {
                    values[port] = (uint16_t)((values[port] & ~dip->mask) | dip->values[k]);
                    stored_any = true;
                    break;
                }
        }
    }
    if (stored_any) rr_cps1_set_dip_values(values);
}
static void save_dips(const RrhkUi *ui) {
    if (!ui->ini_file[0] || !rrhk_write_ready()) return;      /* the kit's one write-ready step (D36: a profile still there) */
    wchar_t sec[64], value[16]; dip_section(sec, 64);
    uint16_t values[3]; rr_cps1_dip_values(values);
    for (int port = 0; port < 3; ++port) { swprintf(value, 16, L"%d", values[port]); rr_ini_set(sec, dip_keys[port], value, ui->ini_file); }
}
/* Rows of the DIP page: the switches whose condition holds now. */
static int dip_rows(int *rows) {
    int count = 0;
    for (int i = 0; i < rr_cps1_dip_count(); ++i) if (rr_cps1_dip_visible(i)) rows[count++] = i;
    return count;
}
static void dip_option(RrhkUi *ui, int step) {
    int rows[RR_CPS1_DIP_COUNT + 1], count = dip_rows(rows);
    if (!count) return;
    if (ui->row >= count) ui->row = count - 1;
    rr_cps1_dip_cycle(rows[ui->row], step);
    save_dips(ui);
    /* Most boards read their switches at power-on. */
    rrhk_notice(rr_tr("Shift+F1: restart"), 2500);
}
/* Multiplayer: the DIP switches change the run, so the host's three words go to every seat (hostkit.h session_options) and the page is
 * run-changing (the kit refuses its keys in a session). They are applied in memory only: a guest's own file is never written, and its
 * settings come back when it plays alone again. */
static size_t session_options(char *out, size_t capacity) {
    if (!rr_cps1_dip_count()) return 0;
    uint16_t values[3];
    rr_cps1_dip_values(values);
    const int n = snprintf(out, capacity, "dips=%04x,%04x,%04x", values[0], values[1], values[2]);
    return n > 0 && (size_t)n < capacity ? (size_t)n : 0;
}
static bool session_option(const char *key, const char *value) {
    if (strcmp(key, "dips")) return false;
    unsigned a, b, c;
    char tail;
    if (sscanf(value, "%x,%x,%x%c", &a, &b, &c, &tail) != 3 || a > 0xffffu || b > 0xffffu || c > 0xffffu) return false;
    const uint16_t values[3] = {(uint16_t)a, (uint16_t)b, (uint16_t)c};
    rr_cps1_set_dip_values(values);
    return true;
}
static bool dip_available(void) { return rr_cps1_dip_count() > 0; }
static void dip_key(RrhkUi *ui, SDL_Scancode key) {
    /* Left/Right turn pages: Enter / + choose the next value, - the previous. */
    int shown[RR_CPS1_DIP_COUNT + 1], rows = dip_rows(shown);
    if (!rows) return;
    if (key == SDL_SCANCODE_UP) ui->row = (ui->row + rows - 1) % rows;
    else if (key == SDL_SCANCODE_DOWN) ui->row = (ui->row + 1) % rows;
    else if (key == SDL_SCANCODE_MINUS || key == SDL_SCANCODE_KP_MINUS) dip_option(ui, -1);
    else if (key == SDL_SCANCODE_RETURN || key == SDL_SCANCODE_KP_ENTER || key == SDL_SCANCODE_EQUALS ||
             key == SDL_SCANCODE_KP_PLUS) dip_option(ui, 1);
}
static void dip_draw(RrhkUi *ui, const RrhkMenuCtx *ctx) {
    SDL_Renderer *ren = ctx->renderer;
    const int ox = ctx->ox, oy = ctx->oy, unit = ctx->unit;
    /* Twelve switches at a time, the selected one written out in full
     * below them; MAME's English names and settings. */
    int rows[RR_CPS1_DIP_COUNT + 1], count = dip_rows(rows);
    if (ui->row >= count) ui->row = count ? count - 1 : 0;
    static int kept;
    const int shown = 12, top = rr_menu_window(&kept, ui->row, count, shown);
    rr_menu_scroll_marks(ren, ox, oy, unit, RR_MENU_FIRST_LINE, RR_MENU_FIRST_LINE + (shown - 1) * RR_MENU_LINE, top > 0, top + shown < count);
    for (int n = 0; n < shown && top + n < count; ++n) {
        const RrCps1Dip *dip = rr_cps1_dip(rows[top + n]);
        const int setting = rr_cps1_dip_setting(rows[top + n]), y = RR_MENU_FIRST_LINE + n * RR_MENU_LINE;
        if (top + n == ui->row) rr_menu_box(ren, ox, oy, unit, 12, y, 232, RR_MENU_LINE, RR_MENU_SELECT, 255);
        if (top + n == ui->row) rr_menu_text(ren, ox, oy, unit, 14, y, ">", RR_MENU_ACCENT);
        rr_menu_hot(ox, oy, unit, 12, y, 232, RR_MENU_LINE, &ui->row, top + n, SDL_SCANCODE_RETURN);
        rrhk_menu_icon(ctx, 20, y, RR_ICON_ROW_DIP);       /* 1.7.6: each switch has its icon, the name after it */
        rr_menu_text_fit(ren, ox, oy, unit, 32, y, 108, dip->name, RR_MENU_GOLD);
        rr_menu_text_fit(ren, ox, oy, unit, 144, y, 98, setting < 0 ? "?" : dip->labels[setting], RR_MENU_GOLD);
    }
    if (count) {
        const RrCps1Dip *dip = rr_cps1_dip(rows[ui->row]);
        const int setting = rr_cps1_dip_setting(rows[ui->row]);
        char full[96];
        snprintf(full, sizeof full, "%s: %s", dip->name, setting < 0 ? "?" : dip->labels[setting]);
        rr_menu_text_fit(ren, ox, oy, unit, 14, RR_MENU_FIRST_LINE + shown * RR_MENU_LINE, 228, full, RR_MENU_ACCENT);
    }
    rr_menu_hints(ren, ox, oy, unit, 14, RR_MENU_HINT_LINE, 228, rr_tr("Enter / A / +: next | -: previous"), RR_MENU_HINT);
    if (!ui->status[0]) rr_menu_hints(ren, ox, oy, unit, 14, rr_menu_last_line(), 228, rr_tr("Left/Right: page | Esc: close"), RR_MENU_HINT);
}
static const RrhkPage dip_page = {"DIP switches", dip_available, dip_draw, dip_key, true};   /* run_changing */

static void help_rows(RrhkHelp *help) {
    if (cps1_dial_kind()) {        /* the mouse turns player 1's spinner or paddle */
        rrhk_help_input(help, RRHK_HELP_GAME, "Mouse", cps1_dial_kind() == CPS1_DIAL_PADDLE ? "Paddle" : "Spinner");
        rrhk_help_input(help, RRHK_HELP_GAME, "Left click", "Button 1");
        rrhk_help_input(help, RRHK_HELP_GAME, "Middle click", "Free the mouse");
    }
    rrhk_help_sound_note(help);
}

/* A spinner or paddle game (Eco Fighters, Puzz Loop 2): the mouse turns player 1's, captured while the game plays in a focused
 * window, and its left button is Button 1; the pad turns it too (cps1_host.c). A click captures the mouse, a middle click releases
 * it. In a multiplayer session each PC's movement travels in its LOCAL (session_mouse) and every seat turns the controls by what the
 * RUN gives, one port per player (turn_controls). */
static bool mouse_grab = true, mouse_focus = true, mouse_relative;
static bool mouse_playing(void) {
    return cps1_dial_kind() && mouse_grab && mouse_focus && !rrhk_ui()->menu && !rrhk_ui()->paused;
}
static void frame_start(void *window, void *renderer) {
    (void)window; (void)renderer;
    const bool wanted = mouse_playing();
    if (wanted == mouse_relative) return;
    mouse_relative = wanted;
    SDL_SetRelativeMouseMode(wanted ? SDL_TRUE : SDL_FALSE);
    SDL_GetRelativeMouseState(NULL, NULL);          /* motion made outside the game is not the spinner's */
    if (wanted) rrhk_notice(rrhk_tr("Mouse: spinner (middle click releases it)", "Souris : molette (clic du milieu pour la liberer)"), 3000);
}
static bool dial_event(const SDL_Event *e, bool *running) {
    (void)running;
    if (e->type == SDL_WINDOWEVENT && e->window.event == SDL_WINDOWEVENT_FOCUS_LOST) mouse_focus = false;
    if (e->type == SDL_WINDOWEVENT && e->window.event == SDL_WINDOWEVENT_FOCUS_GAINED) mouse_focus = true;
    if (!cps1_dial_kind() || rrhk_ui()->menu || rrhk_ui()->capturing) return false;
    if (e->type == SDL_MOUSEBUTTONDOWN && e->button.button == SDL_BUTTON_MIDDLE && mouse_grab) {
        mouse_grab = false;
        rrhk_notice(rrhk_tr("Mouse released", "Souris liberee"), 2000);
        return true;
    }
    if (e->type == SDL_MOUSEBUTTONDOWN && e->button.button == SDL_BUTTON_LEFT && !mouse_grab) { mouse_grab = true; return true; }
    return false;
}
static bool dial_action(int player, int action) {
    /* D54: not the click that answered the screen-mode question, until let go (rrhk_mouse_shown, as the computers read theirs) */
    return !player && action == A && mouse_relative && (rrhk_mouse_shown(SDL_GetMouseState(NULL, NULL)) & SDL_BUTTON_LMASK);
}
/* The mouse's horizontal movement, with the pad's gyro and touchpad (D47, rrhk_motion_mouse: the horizontal only). */
static int mouse_moved(void) {
    int moved = 0, pad_x, pad_y;
    unsigned clicked;
    if (mouse_relative && mouse_playing()) SDL_GetRelativeMouseState(&moved, NULL);
    if (rrhk_motion_mouse(0, &pad_x, &pad_y, &clicked)) moved += pad_x;
    return moved > 100 ? 100 : moved < -100 ? -100 : moved;     /* under half a turn of the 8-bit counter */
}
/* Multiplayer: this PC's movement since the last call and its button, for its LOCAL (hostkit.h session_mouse). */
static bool session_mouse(RrhkPointer *pointer) {
    const int moved = mouse_moved();
    if (!(mouse_relative && mouse_playing()) && !moved) return false;
    *pointer = (RrhkPointer){.x = moved, .fire = mouse_relative && mouse_playing()
                                                  && (rrhk_mouse_shown(SDL_GetMouseState(NULL, NULL)) & SDL_BUTTON_LMASK) != 0};
    return true;
}
/* Before every frame, silent ones included. In a session: each player's movement as the RUN gives it, never this PC's mouse; a
 * seat at rest (a menu, no mouse) is off the picture and turns nothing. Alone: the mouse turns player 1's control. */
static void turn_controls(void) {
    if (!cps1_dial_kind()) return;
    if (rrhk_session_active()) {
        for (int port = 0; port < 2; ++port) {
            RrhkPointer moved;
            if (rrhk_session_pointer(port, &moved) && !moved.offscreen) cps1_dial_turn(port, moved.x);
        }
    } else {
        const int moved = mouse_moved();          /* read every frame: the pad's gyro and touchpad pile up nothing meanwhile */
        if (moved) cps1_dial_turn(0, moved);
    }
}

/* CPS-1 three- and four-player boards also read the third and fourth controllers. */
static int players(void) { return RR_CPS1_PLAYERS; }
/* Players 3 and 4 are read here, in the frame itself, and not in before_frame: a frame run again after a correction in a multiplayer
 * session (hostkit_session.h, a "silent" frame) calls run_frame with the session's words but never before_frame, so pads set there would be
 * those of the last live frame and the seats would diverge. Alone, the pad word of the frame about to run is the same either way. */
static bool run_frame(uint16_t p1, uint16_t p2) {
    const uint64_t input_frame = rr16_input_frame();
    rr_cps1_set_extra_pads(players() > 2 ? rrhk_pad_word(2, input_frame) : 0,
                           players() > 3 ? rrhk_pad_word(3, input_frame) : 0);
    turn_controls();
    return rr16_frame(p1, p2);
}

const RrhkMachine *rrhk_adapter(void) {
    static RrhkMachine machine;
    if (!machine.actions) {
        machine = (RrhkMachine){
            .ini_section = RR16_SECTION, .console_name = cps1_is_cps2() ? "CPS-2" : RR16_CONSOLE,
            .crt_style = RRHK_CRT_ARCADE, .arcade = true,          /* D35: an arcade monitor's look when the CRT is chosen */
            .table_players = 4, .players = players,
            .actions = six_buttons() ? six_actions : actions, .action_count = ACTIONS, .second_pad_page = L"Six", .on_second_pad_page = six_buttons(),
            .up = UP, .down = DOWN, .left = LEFT, .right = RIGHT, .start = START,
            .max_width = RR16_WIDTH, .max_height = RR16_HEIGHT, .frame_seconds = RR16_FRAME_SECONDS,
            .reset = rr16_reset, .run_frame = run_frame, .pause = rr16_pause,
            .pixels = rr16_pixels, .visible_width = rr16_visible_width, .visible_height = rr16_visible_height,
            .raster_height = rr16_raster_height, .display_width = rr_cps1_display_width,
            .audio = rr16_audio, .interpreted = rr16_interpreted, .audio_interpreted = rr16_audio_interpreted,
            .state_path = rr16_state_path, .state_ready = rr16_state_ready, .state_file = rr16_state_file, .resume = true,
            .input_frame = rr16_input_frame,
            .page = &dip_page, .settings_loaded = settings_loaded, .help_rows = help_rows,
            .rewind = true,  /* D53: its rollback (multiplayer smooth mode) proves a copy loaded and run again gives the same digests */
            .snap_bound = rr_cps1_snap_bound, .snap_save = rr_cps1_snap_save, .snap_load = rr_cps1_snap_load,
            .digest = rr_cps1_digest, .side_effects = rr_cps1_side_effects,
            .session_save = rr_cps1_session_save, .session_save_put = rr_cps1_session_save_put,
            /* a board without an EEPROM has no save to write back: the kit then does what it does for a machine without the hook */
            .session_save_commit = cps1_eeprom_size() ? rr_cps1_session_save_commit : NULL, .save_notice = save_notice,
            .session_option = session_option, .session_options = session_options,
            .frame_start = frame_start, .event = dial_event, .action_held = dial_action,
            /* only a spinner or paddle game carries a pointer in a session */
            .session_mouse = cps1_dial_kind() ? session_mouse : NULL,
        };
    }
    return &machine;
}

int rr16_sdl_main(const char *title, int scale) { return rrhk_main(rrhk_adapter(), title, scale); }
