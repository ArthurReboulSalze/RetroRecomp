/* NES adapter: the machine contract of the host kit over the cyc_* functions of the NES runner.
 * Original RetroRecomp code: MIT; the linked NESRecomp machine retains its separate PolyForm
 * Noncommercial terms. This file is the NES host's former nes_host_ui.c reduced to what is the
 * NES's own: the action table, the sprite-flicker option, the Zapper hook and the entry. */
#ifndef SDL_MAIN_HANDLED
#define SDL_MAIN_HANDLED
#endif
#include <SDL.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>
#include "platform_io.h"
#include "cyc_core.h"
#include "cyc_run.h"
#include "retro_menu.h"
#include "runtime_feedback.h"
#include "display_settings.h"
#include "retro_nes.h"
#include "hostkit/hostkit.h"
/* What the notice of a held save reads of its adapter: the kit's loop runs only for a game with a window (cyc_host.c). */
static const struct { bool windowed; } ca = {true};
#include "hostkit/adapters/rrhk_save_held.inc"

void rr_nes_extra_sprites(bool enabled);
/* How many of the game's save files another program held at the start (save_read.h): this run writes none of them. In cyc_host.c
 * (nes_runtime.adapt_saves); named here and not in retro_nes.h, which the quick states' key covers. */
unsigned rr_nes_saves_refused(void);
bool rr_nes_save_aside(void);        /* a file of another size was set aside at the start: the game saves again */
static unsigned save_notice(void) { return rrc_save_aside_notice(rr_nes_save_aside() && !rr_nes_saves_refused()); }
/* Multiplayer (hostkit_session.h): the raw in-process snapshot and the portable digest of nes_machine_state.inc. */
size_t rr_nes_snap_bound(void);
size_t rr_nes_snap_save(void *buffer, size_t capacity);
bool rr_nes_snap_load(const void *buffer, size_t size);
uint64_t rr_nes_digest(void);

enum { A, B, SELECT, START, UP, DOWN, LEFT, RIGHT, ACTIONS };
/* The pad by place (D73): B at the bottom, A right, as on our Game Boy. */
static const RrhkAction actions[ACTIONS] = {
    {"A", L"A", 128, RRHK_FACE, 0, {SDL_SCANCODE_S, SDL_SCANCODE_KP_8}, {SDL_CONTROLLER_BUTTON_B, SDL_CONTROLLER_BUTTON_B}, NULL, SDLK_w, RRHK_FORMER_PAD(SDL_CONTROLLER_BUTTON_A)},
    {"B", L"B", 64, RRHK_FACE, 0, {SDL_SCANCODE_D, SDL_SCANCODE_KP_9}, {SDL_CONTROLLER_BUTTON_A, SDL_CONTROLLER_BUTTON_A}, NULL, SDLK_x, RRHK_FORMER_PAD(SDL_CONTROLLER_BUTTON_B)},
    {"Select", L"Select", 32, RRHK_SYSTEM, 0, {SDL_SCANCODE_LSHIFT, SDL_SCANCODE_KP_4}, {SDL_CONTROLLER_BUTTON_BACK, SDL_CONTROLLER_BUTTON_BACK}},
    {"Start", L"Start", 16, RRHK_SYSTEM, 0, {SDL_SCANCODE_RETURN, SDL_SCANCODE_KP_7}, {SDL_CONTROLLER_BUTTON_START, SDL_CONTROLLER_BUTTON_START}},
    {"Up", L"Up", 8, RRHK_DIR, 0, {SDL_SCANCODE_UP, SDL_SCANCODE_KP_5}, {SDL_CONTROLLER_BUTTON_DPAD_UP, SDL_CONTROLLER_BUTTON_DPAD_UP}},
    {"Down", L"Down", 4, RRHK_DIR, 0, {SDL_SCANCODE_DOWN, SDL_SCANCODE_KP_2}, {SDL_CONTROLLER_BUTTON_DPAD_DOWN, SDL_CONTROLLER_BUTTON_DPAD_DOWN}},
    {"Left", L"Left", 2, RRHK_DIR, 0, {SDL_SCANCODE_LEFT, SDL_SCANCODE_KP_1}, {SDL_CONTROLLER_BUTTON_DPAD_LEFT, SDL_CONTROLLER_BUTTON_DPAD_LEFT}},
    {"Right", L"Right", 1, RRHK_DIR, 0, {SDL_SCANCODE_RIGHT, SDL_SCANCODE_KP_3}, {SDL_CONTROLLER_BUTTON_DPAD_RIGHT, SDL_CONTROLLER_BUTTON_DPAD_RIGHT}}};

/* Host-only extra sprites per scanline (F5); the Zapper options have their own F2 page. */
static int extra_sprites;

/* Precision mode (G10, docs/HOST_KIT.md D57; rule 13: each optimised piece keeps its exact version, selectable). ON is the host's
 * --exact (retro_nes.h): no deferred PPU clock, no batched APU cycles, no cached mix level, no MMC1 A12 shortcut. The machine reads the
 * flag when it powers on and when a state is restored (rr_ppu_lazy_reset), so a toggle in the middle of a game goes through the
 * machine's own in-process snapshot, the one a rewind and a multiplayer rollback use: saved (the pending PPU and APU cycles run first),
 * the flag flipped, loaded again, which sets the machine up for the new mode. The game goes on from the same state: no reset, no
 * progress lost, and a snapshot that cannot be made or is refused leaves the machine and the flag as they were. The F5 extra sprites
 * are a display unlock of their own row and stay as they are in both modes. In a reference conversion (RETRO_RECOMP_NES_EXACT=1)
 * every shortcut is already absent: the row changes nothing there. */
static bool exact_apply(bool on) {
    if ((rr_nes_exact != 0) == on) return true;
    const size_t size = rr_nes_snap_bound();
    void *image = size ? malloc(size) : NULL;
    bool done = false;
    if (image && rr_nes_snap_save(image, size) == size) {
        rr_nes_exact = on;
        done = rr_nes_snap_load(image, size);
        if (!done) rr_nes_exact = !on;          /* a refused image leaves the machine untouched */
    }
    free(image);
    return done;
}

/* The row's own: -1 reads; 0 or 1 sets it and keeps it in the game's settings (NES.Machine, precision_mode), the row's press; 2 or 3
 * set 0 or 1 for this match only, never kept (the kit applies the host's value in a session). Returns the value now. The change is at
 * once in every case, so a match needs no relaunch for it. */
static bool precision(int set) {
    if (set >= 0 && exact_apply((set & 1) != 0) && set < 2) {
        RrhkUi *ui = rrhk_ui();
        if (!rrhk_write_ready() || !rr_display_save(ui->ini_file, ui->data_dir, L"NES.Machine", L"precision_mode", rr_nes_exact))
            snprintf(ui->status, sizeof ui->status, "%s", rrhk_tr("Config unavailable", "Config inaccessible"));
    }
    return rr_nes_exact;
}

/* The Four Score (players 3 and 4) is wired for the games that read it (RR_NES_FOUR_SCORE, the converter's catalogue): four
 * controllers, two per port, in the quick states and in a session's four port words. */
static int players(void) { return RR_NES_FOUR_SCORE ? 4 : 2; }
static int width(void) { return 256; }
static int height(void) { return 240; }

static void reset(void) { cyc_power_on(0); cyc_run_power_on(); }
/* The frame number the kit gave before the frame (autofire counts it); a session's words do not depend on it. */
static uint64_t input_frame_now;
static void before_frame(const RrhkAudioProbe *audio, uint64_t input_frame) {
    (void)audio; input_frame_now = input_frame;
    rrc_save_held_notice(rr_nes_saves_refused(), true);      /* a state holds the whole cartridge, its battery RAM and EEPROM included */
}
/* Players 3 and 4 are read here, not in before_frame: a frame run again after a rollback is silent and has no before_frame,
 * and its pads must be the corrected words of that frame. */
static bool run_frame(uint16_t p1, uint16_t p2) {
    cyc_set_controller(0, (uint8_t)p1);
    cyc_set_controller(1, (uint8_t)p2);
    if (RR_NES_FOUR_SCORE) {
        cyc_set_controller(2, (uint8_t)rrhk_pad_word(2, input_frame_now));
        cyc_set_controller(3, (uint8_t)rrhk_pad_word(3, input_frame_now));
    }
    cyc_run_frame();
    return true;
}
static void pause_machine(bool paused) { (void)paused; }
/* Multiplayer: a guest writes no save file (the program's write at the end is stopped), and plays on the host's save. */
static void side_effects(bool allowed) { rr_nes_saves_allowed(allowed); }
static size_t session_save(void *out, size_t capacity) { return rr_nes_session_save(out, capacity); }
static bool session_save_put(const void *in, size_t size) { return rr_nes_session_save_put(in, size); }
static bool session_save_commit(void) { return rr_nes_session_save_commit(); }
static size_t audio(int16_t *pcm, size_t capacity) { return cyc_audio_read(pcm, capacity); }
static bool audio_enable(unsigned rate) { return cyc_audio_enable((int)rate); }
static uint64_t interpreted(void) { return cyc_run_interp_rom_cycles + cyc_run_interp_ram_cycles + cyc_run_interp_other_cycles; }
static uint64_t audio_interpreted(void) { return 0; }
static bool state_path(wchar_t *path, size_t capacity) { rr_nes_state_path(path, capacity); return path[0] != 0; }
static bool state_ready(void) { return true; }

#ifndef RR_NES_ZAPPER_OPTIONAL
#define RR_NES_ZAPPER_OPTIONAL 0   /* nes_catalog.ZAPPER_OPTIONAL: the pad plays the game, the Zapper is an option */
#endif
/* The Zapper: the picture position and the trigger. The shot off the screen (the right button, the pad's) is the shell's
 * (RrhkMachine.pointer_trigger_only): the trigger pulled off the picture. Nothing is aimed while a menu is open. */
static void pointer_input(int player, RrhkPointer p) {
    /* In a session the pointer is the frame's, the same on every PC (session ABI 10): this PC's menu changes nothing. */
    if (player || !RR_NES_ZAPPER || (rrhk_ui()->menu && !rrhk_session_active())) return;
    rr_nes_zapper_aim(p.x, p.y, p.fire, p.offscreen);
}

static void settings_loaded(RrhkUi *ui) {
    extra_sprites = rr_ini_int(L"NES.Video", L"reduce_sprite_flicker", 0, ui->ini_file) == 1;
    rr_nes_extra_sprites(extra_sprites != 0);
    /* Precision mode, kept with the game's settings. The host's --exact is already on when it was given and is never turned off here. */
    if (rr_ini_int(L"NES.Machine", L"precision_mode", 0, ui->ini_file) == 1 && !exact_apply(true))
        fprintf(stderr, "[host] Precision mode could not be applied: the game starts on its normal paths\n");
    if (rr_nes_exact) fprintf(stderr, "[host] Precision mode ON: the NES machine's exact paths, without its shortcuts\n");
}

/* F5 sprite flicker reduction. F6 autofire is the shell's own key, with its notice (divergence 11). */
/* Multiplayer: the extra sprites are sealed by the host for everyone (they may change what the game sees of sprite 0 and the
 * overflow flag until a probe shows otherwise), and F5 does not change them during a match. */
static bool session_option(const char *key, const char *value) {
    if (strcmp(key, "extra_sprites") || (strcmp(value, "0") && strcmp(value, "1"))) return false;
    extra_sprites = value[0] == '1'; rr_nes_extra_sprites(extra_sprites != 0);
    return true;
}

static size_t session_options(char *out, size_t capacity) {
    const int n = snprintf(out, capacity, "extra_sprites=%d", extra_sprites ? 1 : 0);
    return n > 0 && (size_t)n < capacity ? (size_t)n : 0;
}

static bool key_event(RrhkUi *ui, SDL_Scancode key, bool *running) {
    (void)running;
    if (key == SDL_SCANCODE_F5) {
        extra_sprites = !extra_sprites; rr_nes_extra_sprites(extra_sprites != 0);
        rrhk_notice(extra_sprites ? rrhk_tr("Sprite flicker reduction ON", "Reduction du scintillement ON") :
                                    rrhk_tr("Original console sprite limit", "Limite de sprites de la console"), 1800);
        if (!rrhk_write_ready() || !rr_display_save(ui->ini_file, ui->data_dir, L"NES.Video", L"reduce_sprite_flicker", extra_sprites))
            snprintf(ui->status, sizeof ui->status, "%s", rrhk_tr("Config unavailable", "Config inaccessible"));
        return true;
    }
    return false;
}

static void option_rows(int slot, RrhkOptionRows *rows) {
    if (slot == 0) rrhk_option_row_run(rows, SDL_SCANCODE_F5, RR_ICON_ROW_SPRITE, "F5 Sprite flicker reduction: %s",
                                        rr_tr(extra_sprites ? "ON" : "OFF"));
}

static void help_rows(RrhkHelp *help) {
    rrhk_help_fkey(help, 5, 0, "Less flicker", extra_sprites ? "ON" : "OFF");
    if (RR_NES_FOUR_SCORE) rrhk_help_note(help, RRHK_HELP_GAME, "Four controllers (Four Score)");
}

static int tv_width(void) { return rrhk_tv_width(width(), 256, RR_NES_PAL != 0); }

const RrhkMachine *rrhk_adapter(void) {
    static RrhkMachine machine;
    if (!machine.actions) {
        machine = (RrhkMachine){
            .ini_section = L"NES", .console_name = "NES",
            .table_players = RR_NES_FOUR_SCORE ? 4 : 2, .players = players,
            .actions = actions, .action_count = ACTIONS,
            .up = UP, .down = DOWN, .left = LEFT, .right = RIGHT, .start = START,
            .max_width = 256, .max_height = 240, .frame_seconds = RR_FRAME_SECONDS,
            .pointer = RR_NES_ZAPPER ? RRHK_POINTER_ZAPPER : RRHK_POINTER_NONE,
            .audio_model = RRHK_AUDIO_RING, .audio_rate = 48000u, .audio_enable = audio_enable,
            .pointer_keeps_player2 = true, .pointer_trigger_only = true, .pointer_optional = RR_NES_ZAPPER_OPTIONAL != 0,
            .pointer_section = L"NES.Zapper", .pointer_max = 8,
            .save_failed_en = "Unable to save quick state", .save_failed_fr = "Impossible de sauvegarder",
            .reset = reset, .run_frame = run_frame, .pause = pause_machine,
            .pixels = cyc_frame_argb, .visible_width = width, .visible_height = height,
            .raster_height = height, .display_width = width, .tv_width = tv_width,
            .audio = audio, .interpreted = interpreted, .audio_interpreted = audio_interpreted,
            .state_path = state_path, .state_ready = state_ready, .state_file = rr_nes_state_file, .resume = true,
            .pointer_input = pointer_input,
            .page = RR_NES_ZAPPER ? &rrhk_pointer_page : NULL,
            .settings_loaded = settings_loaded, .option_rows = option_rows, .help_rows = help_rows, .precision = precision,
            .key_event = key_event, .before_frame = before_frame,
            .rewind = true,  /* D53: its rollback (multiplayer smooth mode) proves a copy loaded and run again gives the same digests */
            .snap_bound = rr_nes_snap_bound, .snap_save = rr_nes_snap_save, .snap_load = rr_nes_snap_load,
            .digest = rr_nes_digest, .session_option = session_option,
            .side_effects = side_effects, .session_save = session_save, .session_save_put = session_save_put,
            /* a game with no cartridge save has nothing to write back (the host is then told nothing) */
            .session_save_commit = cyc_nvram_size(0) || cyc_nvram_size(1) ? session_save_commit : NULL, .session_options = session_options,
            .save_notice = save_notice,
        };
    }
    return &machine;
}

/* The runner (cyc_host.c, adapted by nes_runtime.py) calls this for a windowed game. */
int cyc_sdl_main(const char *title, int scale) {
    /* The command line's headless setup is reached only after this early return. */
    rr_feedback_start(cyc_run_native);
    int status = rrhk_main(rrhk_adapter(), title, scale);
    SDL_Quit();
    return status;
}
