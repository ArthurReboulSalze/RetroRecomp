/* Nintendo 64 adapter for the host kit (docs/HOST_KIT.md, a console with sticks, rumble and the graphics page of F3, section 2.4
 * and D14). Original Retro-Recomp code, MIT; the game it is linked into is GPL-3.0 as a whole (licenses/mupen64plus-next.md).
 *
 * Included by native/n64_machine/n64_player.c, which owns the session (n64_session.h). Four players with the N64 pad: A, B, Z,
 * Start, L, R, the four C buttons, the d-pad and the control stick. A gamepad's left stick is the control stick (its axes go to the
 * core); its right stick presses the C buttons through the kit's stick-direction bindings (1.7.6, RRHK_PAD_RSTICK_*, rebindable in
 * F2 like any button), and its axes are no longer handed to the core, which used to read them as C buttons past half way. On the
 * keyboard the four Stick actions push the control stick to its edge (the d-pad has its own keys); on the gamepad page they read
 * "Left stick". The picture is the renderer's image read back after each frame, as large as the internal resolution makes it.
 * The sound is 44.1 kHz stereo through the kit's ring. Guest state is never filtered. */
#include "hostkit/hostkit.h"
#include "hostkit/hostkit_session.h"
#include "retro_keyboard.h"
#include "retro_menu.h"
#include "runtime_i18n.h"

/* The pad word's bits are the session's (RR_N64_PAD_*). The Stick actions are host-side (bit 0): the adapter reads their keys and
 * buttons itself and turns them into the stick (the pad word has sixteen bits and the console's fourteen buttons use them). */
#define N64_PADS(button) {button, button, button, button}
#define N64_NO_PAD ((SDL_GameControllerButton)SDL_CONTROLLER_BUTTON_INVALID)
enum { N_A, N_B, N_Z, N_START, N_L, N_R, N_CUP, N_CDOWN, N_CLEFT, N_CRIGHT, N_UP, N_DOWN, N_LEFT, N_RIGHT,
       N_SUP, N_SDOWN, N_SLEFT, N_SRIGHT, N_ACTIONS };
static const RrhkAction n64_actions[N_ACTIONS] = {
    {"A", L"A", RR_N64_PAD_A, RRHK_FACE, SDLK_x, {SDL_SCANCODE_X, SDL_SCANCODE_KP_2}, N64_PADS(SDL_CONTROLLER_BUTTON_A)},
    {"B", L"B", RR_N64_PAD_B, RRHK_FACE, SDLK_c, {SDL_SCANCODE_C, SDL_SCANCODE_KP_4}, N64_PADS(SDL_CONTROLLER_BUTTON_X)},
    {"Z", L"Z", RR_N64_PAD_Z, RRHK_SYSTEM, SDLK_w, {SDL_SCANCODE_W, SDL_SCANCODE_KP_0}, N64_PADS(RRHK_PAD_LEFT_TRIGGER)},
    {"Start", L"Start", RR_N64_PAD_START, RRHK_SYSTEM, 0, {SDL_SCANCODE_RETURN, SDL_SCANCODE_KP_ENTER}, N64_PADS(SDL_CONTROLLER_BUTTON_START)},
    {"L", L"L", RR_N64_PAD_L, RRHK_SYSTEM, SDLK_q, {SDL_SCANCODE_Q, SDL_SCANCODE_KP_7}, N64_PADS(SDL_CONTROLLER_BUTTON_LEFTSHOULDER)},
    {"R", L"R", RR_N64_PAD_R, RRHK_SYSTEM, SDLK_e, {SDL_SCANCODE_E, SDL_SCANCODE_KP_9}, N64_PADS(SDL_CONTROLLER_BUTTON_RIGHTSHOULDER)},
    {"C-Up", L"CUp", RR_N64_PAD_C_UP, RRHK_SYSTEM, 0, {SDL_SCANCODE_I, SDL_SCANCODE_UNKNOWN}, N64_PADS(RRHK_PAD_RSTICK_UP)},
    {"C-Down", L"CDown", RR_N64_PAD_C_DOWN, RRHK_SYSTEM, 0, {SDL_SCANCODE_K, SDL_SCANCODE_UNKNOWN}, N64_PADS(RRHK_PAD_RSTICK_DOWN)},
    {"C-Left", L"CLeft", RR_N64_PAD_C_LEFT, RRHK_SYSTEM, 0, {SDL_SCANCODE_J, SDL_SCANCODE_UNKNOWN}, N64_PADS(RRHK_PAD_RSTICK_LEFT)},
    {"C-Right", L"CRight", RR_N64_PAD_C_RIGHT, RRHK_SYSTEM, 0, {SDL_SCANCODE_L, SDL_SCANCODE_UNKNOWN}, N64_PADS(RRHK_PAD_RSTICK_RIGHT)},
    {"Up", L"Up", RR_N64_PAD_UP, RRHK_DIR, 0, {SDL_SCANCODE_T, SDL_SCANCODE_UNKNOWN}, N64_PADS(SDL_CONTROLLER_BUTTON_DPAD_UP)},
    {"Down", L"Down", RR_N64_PAD_DOWN, RRHK_DIR, 0, {SDL_SCANCODE_G, SDL_SCANCODE_UNKNOWN}, N64_PADS(SDL_CONTROLLER_BUTTON_DPAD_DOWN)},
    {"Left", L"Left", RR_N64_PAD_LEFT, RRHK_DIR, 0, {SDL_SCANCODE_F, SDL_SCANCODE_UNKNOWN}, N64_PADS(SDL_CONTROLLER_BUTTON_DPAD_LEFT)},
    {"Right", L"Right", RR_N64_PAD_RIGHT, RRHK_DIR, 0, {SDL_SCANCODE_H, SDL_SCANCODE_UNKNOWN}, N64_PADS(SDL_CONTROLLER_BUTTON_DPAD_RIGHT)},
    {"Stick up", L"StickUp", 0, RRHK_SYSTEM, 0, {SDL_SCANCODE_UP, SDL_SCANCODE_KP_8}, N64_PADS(N64_NO_PAD), "Left stick"},
    {"Stick down", L"StickDown", 0, RRHK_SYSTEM, 0, {SDL_SCANCODE_DOWN, SDL_SCANCODE_KP_5}, N64_PADS(N64_NO_PAD), "Left stick"},
    {"Stick left", L"StickLeft", 0, RRHK_SYSTEM, 0, {SDL_SCANCODE_LEFT, SDL_SCANCODE_KP_1}, N64_PADS(N64_NO_PAD), "Left stick"},
    {"Stick right", L"StickRight", 0, RRHK_SYSTEM, 0, {SDL_SCANCODE_RIGHT, SDL_SCANCODE_KP_3}, N64_PADS(N64_NO_PAD), "Left stick"}};

/* ---- the graphics page (D14): what the player sees only; each default is the reference setting every check uses ----
 * Five rows since 1.7.6 (Arthur, 15 November 2026: « Oui, valide »), six with Supersampling. The renderer's other settings are fixed at the glue's defaults, which
 * are the reference: the super-sampled read-back off, native texture LOD off (it acts only above 1x; F-Zero X's level of detail is the
 * game's own models), Bob deinterlacing (an N64 has no progressive mode for an interlaced picture, and
 * Bob never combs; ParaLLEl keeps Weave for 1x with CRT shaders), the gamma dither on and native texture rectangles on, as the console;
 * the divot filter follows "Edge smoothing", whose notches it removes. A saved value of a removed row is read by no one.
 * Supersampling (Arthur, 15 November 2026: « Ok pour ta proposition d'anti-crénelage. ») draws at twice the internal resolution and
 * ParaLLEl's scanout reduces the picture by two after the VI: the picture keeps the size the resolution row gives, each pixel the
 * mean of four drawn ones, for four times the GPU work. Off, the renderer gets exactly the options it got before the row. 8x, ParaLLEl's
 * largest drawing (Arthur, « Dans la 1.7.6 »), joins the resolution row; at 8x Supersampling has nothing larger to draw and does
 * nothing. */
static const char *const n64_resolutions[] = {"1x (native)", "2x", "4x", "8x"};
static const char *const n64_upscalings[] = {"1x", "2x", "4x", "8x"};
static const char *const n64_off_on[] = {"Off", "On"};
static const char *const n64_false_true[] = {"False", "True"};
/* Overscan crop: "Picture area (auto)" (1.7.6, the default, Arthur: « Oui, auto par défaut ») cuts the frame to the window the game's
 * VI opens (the glue, each frame), so the blank area a television hid is not shown and the pixels keep their shape. It is the last
 * value so a saved choice keeps its index: Off, 8 and 16 pixels stay what a player chose; one who never touched the row gets auto. */
static const char *const n64_crops[] = {"Off", "8 pixels", "16 pixels", "Picture area (auto)"};
static const char *const n64_crop_values[] = {"0", "8", "16", "auto"};
enum { G_RESOLUTION, G_SUPERSAMPLING, G_EDGES, G_SCALING, G_DITHER, G_OVERSCAN, G_COUNT };
static const RrhkGfxOption n64_gfx_options[G_COUNT] = {
    {"Internal resolution", L"resolution", n64_resolutions, 4, 0},
    {"Supersampling", L"supersampling", n64_off_on, 2, 0},
    {"Edge smoothing (console)", L"viaa", n64_off_on, 2, 1},
    {"Smooth scaling (console)", L"vibilinear", n64_off_on, 2, 1},
    {"Dither smoothing", L"ditherfilter", n64_off_on, 2, 1},
    {"Overscan crop", L"overscan", n64_crops, 4, 3}};
/* The rows a core option follows directly; the resolution and supersampling rows set the upscaling and downscaling together. */
static const char *const *const n64_gfx_values[G_COUNT] = {
    NULL, NULL, n64_false_true, n64_false_true, n64_false_true, n64_crop_values};
static const char *const n64_gfx_keys[G_COUNT] = {
    NULL, NULL, "parallel-rdp-vi-aa", "parallel-rdp-vi-bilinear", "parallel-rdp-dither-filter", "parallel-rdp-overscan"};
static int n64_scale = 1;   /* the internal resolution in force: the picture's size against the console's, supersampled or not */
static int n64_resolution = 0, n64_supersampling = 0;

static void n64_gfx_apply(int option, int value) {
    if (option < 0 || option >= G_COUNT || value < 0 || value >= n64_gfx_options[option].count) return;
    if (option == G_RESOLUTION || option == G_SUPERSAMPLING) {
        if (option == G_RESOLUTION) n64_resolution = value;
        else n64_supersampling = value;
        const bool reduce = n64_supersampling && n64_resolution < 3;
        rr_n64_option(session, "parallel-rdp-upscaling", n64_upscalings[n64_resolution + reduce]);
        rr_n64_option(session, "parallel-rdp-downscaling", reduce ? "1/2" : "disable");
        n64_scale = 1 << n64_resolution;
        return;
    }
    rr_n64_option(session, n64_gfx_keys[option], n64_gfx_values[option][value]);
    if (option == G_EDGES) rr_n64_option(session, "parallel-rdp-divot-filter", n64_gfx_values[option][value]);
}

/* D72: what is drawn, the supersampled picture included (n64_scale is the size of the one that is shown). */
static int n64_drawn_scale(void) { return 1 << (n64_resolution + (n64_supersampling && n64_resolution < 3)); }

/* Headless runs never open the kit: the defaults (or `--gfx key=index`, for a capture) are applied here. */
static void n64_gfx_defaults(void) { for (int i = 0; i < G_COUNT; ++i) n64_gfx_apply(i, n64_gfx_options[i].def); }
static bool n64_gfx_assign(const char *assignment, bool windowed) {
    const char *equals = strchr(assignment, '=');
    if (windowed) return rrhk_gfx_override(rrhk_adapter(), assignment);
    if (!equals) return false;
    for (int i = 0; i < G_COUNT; ++i) {
        char key[64];
        snprintf(key, sizeof key, "%ls", n64_gfx_options[i].ini_key);
        if (strlen(key) == (size_t)(equals - assignment) && !strncmp(assignment, key, strlen(key))) {
            const int value = atoi(equals + 1);
            if (value < 0 || value >= n64_gfx_options[i].count) return false;
            n64_gfx_apply(i, value);
            return true;
        }
    }
    return false;
}

/* ---- the machine ---- */
static int n64_players(void) { return 4; }
static uint16_t n64_rumbling[4][2];
static void n64_rumble(void) {
    for (int p = 0; p < 4; ++p) {
        uint16_t strong = 0, weak = 0;
        rr_n64_rumble(session, p, &strong, &weak);
        /* A motor the game keeps running is renewed every frame; a stop is sent once. */
        if (strong || weak || n64_rumbling[p][0] || n64_rumbling[p][1]) rrhk_rumble(p, strong, weak, strong || weak ? 100 : 0);
        n64_rumbling[p][0] = strong;
        n64_rumbling[p][1] = weak;
    }
}

/* ---- the controller pak of each port ----
 * A row at the top of each player's gamepad page (the shell's RrhkPadRow, as the Amiga's "Mouse port"): the memory pak (the default,
 * and the one every check of the conversion uses: games keep their notes and ghosts on it), the rumble pak, or no pak. Before this
 * row the memory pak was the only one a player could have, so rumble never reached a pad. The choice is kept per game in pak.cfg
 * (four lines "padN=memory|rumble|none", like the Amiga's port1.cfg: a file of the game, not a setting of a profile) and applied at
 * once, as a pak swapped on the console: the game sees it the next time it looks at the port (most look at their start or on their
 * options screen). The memory pak's contents stay in saves.bin while another pak is in. `--pak` sets the four for one run, not
 * saved; headless runs never read pak.cfg. In a multiplayer session the pak changes the run: the host's four go to every seat
 * (session_options), a guest's row only says so, and a change by the host starts the match again for everyone (session ABI 9). */
static const char *const n64_pak_names[3] = {"memory", "rumble", "none"};
static const char *const n64_pak_values[3] = {"Memory pak", "Rumble pak", "No pak"};
static int n64_pak[4];

static int n64_pak_index(const char *name) {
    for (int i = 0; i < 3; ++i) if (name && !strcmp(name, n64_pak_names[i])) return i;
    return -1;
}
static void n64_pak_apply(int port, int value) {
    char key[8];
    n64_pak[port] = value;
    snprintf(key, sizeof key, "pak%d", port + 1);
    rr_n64_option(session, key, n64_pak_names[value]);
}
static void n64_pak_save(void) {
    wchar_t wide[PATH_CAP];
    FILE *f;
    if (!pak_config[0] || !rr_from_utf8(pak_config, wide, PATH_CAP) || !(f = rr_fopen(wide, L"wb"))) return;
    for (int p = 0; p < 4; ++p) fprintf(f, "pad%d=%s\n", p + 1, n64_pak_names[n64_pak[p]]);
    fclose(f);
}
/* Before the first frame: --pak, else pak.cfg, else the memory pak. A line that is not "padN=<name>" is ignored (its port keeps the
 * memory pak). */
static void n64_pak_load(void) {
    wchar_t wide[PATH_CAP];
    char line[64], name[16];
    int port, value[4] = {0, 0, 0, 0};
    FILE *f;
    if (pak_option) {
        const int v = n64_pak_index(pak_option);
        for (port = 0; port < 4; ++port) value[port] = v < 0 ? 0 : v;
    } else if (pak_config[0] && rr_from_utf8(pak_config, wide, PATH_CAP) && (f = rr_fopen(wide, L"rb"))) {
        while (fgets(line, sizeof line, f)) {
            int v;
            if (sscanf(line, "pad%d=%15[a-z]", &port, name) == 2 && port >= 1 && port <= 4 && (v = n64_pak_index(name)) >= 0)
                value[port - 1] = v;
        }
        fclose(f);
    }
    for (port = 0; port < 4; ++port) n64_pak_apply(port, value[port]);
}
static void n64_pak_choose(int port, int value) {
    if (value < 0 || value >= 3) return;
    if (rrhk_session_guest()) { rrhk_notice(rr_tr("Set by the host in multiplayer"), 2500); return; }
    n64_pak_apply(port, value);
    n64_pak_save();
}
static int n64_pak_icon_of(int port) {
    return n64_pak[port] == 1 ? RR_ICON_ROW_RUMBLE : n64_pak[port] == 0 ? RR_ICON_ROW_SAVE : RR_ICON_ROW_GENERIC;
}
#define N64_PAK_ROW(n) \
    static int n64_pak_get##n(void) { return n64_pak[n - 1]; } \
    static void n64_pak_set##n(int value) { n64_pak_choose(n - 1, value); } \
    static int n64_pak_icon##n(void) { return n64_pak_icon_of(n - 1); }
N64_PAK_ROW(1) N64_PAK_ROW(2) N64_PAK_ROW(3) N64_PAK_ROW(4)
#undef N64_PAK_ROW
static const RrhkPadRow n64_pad_rows[4] = {
    {1, "Controller pak", 3, n64_pak_values, n64_pak_get1, n64_pak_set1, n64_pak_icon1},
    {2, "Controller pak", 3, n64_pak_values, n64_pak_get2, n64_pak_set2, n64_pak_icon2},
    {3, "Controller pak", 3, n64_pak_values, n64_pak_get3, n64_pak_set3, n64_pak_icon3},
    {4, "Controller pak", 3, n64_pak_values, n64_pak_get4, n64_pak_set4, n64_pak_icon4}};

/* ---- the CPU's speed ----
 * The row « CPU speed: Normal / x2 / x4 » of F2's options page, as the Amiga's (HOST_KIT.md, D14): a console whose CPU runs two or four times
 * the instructions while the video, the sound and the timers keep their pace, so a game slowed by its CPU drops fewer pictures. Normal by
 * default, kept per game in cpu.cfg; the conversion's checks, routes and state proofs run at Normal; a quick state loads at the player's
 * current choice. In a multiplayer session it is the host's for every seat (session_options, session ABI 9). */
#define N64_ROW_CPU (SDL_NUM_SCANCODES + 2)
static int n64_cpu_choice = 1;

static int n64_language(void) {
    static const char *const codes[5] = {"en", "fr", "de", "es", "it"};
    const char *code = rr_language_code(rr_language_get());
    for (int n = 0; n < 5; ++n) if (code && !strcmp(code, codes[n])) return n;
    return 0;
}
/* `save`: kept for the next start (a choice made in the window), or this run only (--cpu-factor, a session's value). */
static void n64_cpu_apply(int factor, bool save) {
    wchar_t wide[PATH_CAP];
    FILE *f;
    if (factor != 2 && factor != 4) factor = 1;
    n64_cpu_choice = factor;
    rr_n64_cpu_factor(session, factor);
    if (!save || !cpu_config[0] || !rr_from_utf8(cpu_config, wide, PATH_CAP) || !(f = rr_fopen(wide, L"wb"))) return;
    fprintf(f, "cpu=%d\n", factor);
    fclose(f);
}
static void n64_cpu_load(void) {
    wchar_t wide[PATH_CAP];
    int factor = 1;
    char extra;
    FILE *f;
    if (cpu_option) factor = cpu_option;
    else if (cpu_config[0] && rr_from_utf8(cpu_config, wide, PATH_CAP) && (f = rr_fopen(wide, L"rb"))) {
        if (fscanf(f, "cpu=%d %c", &factor, &extra) != 1) factor = 1;   /* anything else: the normal speed */
        fclose(f);
    }
    n64_cpu_apply(factor, false);
}
static const char *n64_cpu_label(void) {
    static const char *const label[5] = {"CPU speed: %s", "Vitesse du processeur : %s", "CPU-Takt: %s", "Velocidad de la CPU: %s",
                                         "Velocita della CPU: %s"};
    return label[n64_language()];
}
static const char *n64_cpu_value(void) {
    static const char *const normal[5] = {"Normal", "Normale", "Normal", "Normal", "Normale"};
    return n64_cpu_choice == 4 ? "x4" : n64_cpu_choice == 2 ? "x2" : normal[n64_language()];
}
static void n64_option_rows(int slot, RrhkOptionRows *rows) {
    if (slot == 1) rrhk_option_row_run(rows, N64_ROW_CPU, RR_ICON_ROW_SPEED, n64_cpu_label(), n64_cpu_value());
}
/* The row cycles Normal, x2, x4; a plate says the new speed. A guest of a session keeps the host's (the kit fades the row and says so). */
static bool n64_key_event(RrhkUi *ui, SDL_Scancode key, bool *running) {
    char plate[96];
    (void)ui; (void)running;
    if ((int)key != N64_ROW_CPU) return false;
    if (rrhk_session_guest()) return true;
    n64_cpu_apply(n64_cpu_choice == 1 ? 2 : n64_cpu_choice == 2 ? 4 : 1, true);
    snprintf(plate, sizeof plate, n64_cpu_label(), n64_cpu_value());
    rrhk_notice(plate, 2500);
    return true;
}

/* A session: the host's CPU speed ("cpu=2") and paks, port by port ("pak1=rumble"), before frame 0 on every seat; never written to a
 * guest's cpu.cfg or pak.cfg. */
static bool n64_session_option(const char *key, const char *value) {
    const int v = n64_pak_index(value);
    if (!strcmp(key, "cpu")) {
        if (strcmp(value, "1") && strcmp(value, "2") && strcmp(value, "4")) return false;
        n64_cpu_apply(value[0] - '0', false);
        return true;
    }
    if (strncmp(key, "pak", 3) || key[3] < '1' || key[3] > '4' || key[4] || v < 0) return false;
    n64_pak_apply(key[3] - '1', v);
    return true;
}
static size_t n64_session_options(char *out, size_t capacity) {
    const int n = snprintf(out, capacity, "cpu=%d\npak1=%s\npak2=%s\npak3=%s\npak4=%s", n64_cpu_choice,
                           n64_pak_names[n64_pak[0]], n64_pak_names[n64_pak[1]], n64_pak_names[n64_pak[2]], n64_pak_names[n64_pak[3]]);
    return n > 0 && (size_t)n < capacity ? (size_t)n : 0;
}

/* The notice of a save that another program holds. It asks the computers' adapter whether the game has a window: here it always has, a
 * headless run never comes through the kit. */
static const struct { bool windowed; } ca = {true};
#include "hostkit/adapters/rrhk_save_held.inc"
static unsigned n64_save_notice(void) { return rrc_save_state_notice(saves_hold.failed, saves_hold.aside); }

static bool n64_run_frame(uint16_t p1, uint16_t p2) {
    const uint64_t frame = frame_number;
    rrc_save_held_notice(saves_hold.refused, false);                 /* false: a state holds none of the save file */
    gfx_changes_due(rr_n64_frame_index(session));
    if (event_count) scripted_inputs(rr_n64_frame_index(session));   /* a test run replays its script */
    else for (int p = 0; p < 4; ++p) {
        int16_t axes[RRHK_AXES] = {0, 0, 0, 0};
        const uint16_t word = p == 0 ? p1 : p == 1 ? p2 : rrhk_pad_word(p, frame);
        rrhk_pad_axes(p, frame, axes);
        axes[RRHK_AXIS_RX] = axes[RRHK_AXIS_RY] = 0;   /* the right stick is the C buttons' bindings, not the core's */
        /* The keyboard's Stick actions: the stick at its edge, as a pad's stick pushed all the way. They read this PC's keys, so
         * not in a multiplayer session, where every port's stick is the session's (rrhk_pad_axes) on every seat: the kit folds
         * them into what this PC sends (RrhkMachine.stick_actions). */
        if (!rrhk_session_active()) {
            if (rrhk_action_held(p, N_SLEFT)) axes[RRHK_AXIS_LX] = -32767;
            if (rrhk_action_held(p, N_SRIGHT)) axes[RRHK_AXIS_LX] = 32767;
            if (rrhk_action_held(p, N_SUP)) axes[RRHK_AXIS_LY] = -32767;
            if (rrhk_action_held(p, N_SDOWN)) axes[RRHK_AXIS_LY] = 32767;
        }
        player_inputs(p, word, axes);
    }
    if (!player_frame()) return false;
    n64_rumble();
    return !quit_requested && (!frame_limit || frame_number < frame_limit);
}
/* --frame-times of a windowed run: the kit's cost of each frame (the machine, the sound, the drawing, the present; not the pacing). */
static bool n64_cost_enabled(void) { return frame_log != NULL; }
static void n64_cost(double busy_ms, double present_ms) {
    fprintf(frame_log, "%llu\t%.4f\t%.4f\n", (unsigned long long)rr_n64_frame_index(session), busy_ms, present_ms);
}
static void n64_pause(bool paused) {
    if (paused) for (int p = 0; p < 4; ++p) if (n64_rumbling[p][0] || n64_rumbling[p][1]) { rrhk_rumble(p, 0, 0, 0); n64_rumbling[p][0] = n64_rumbling[p][1] = 0; }
}
/* The session is one per process: a restart starts the program again. In a multiplayer session that would end the match: the kit
 * refuses the restart there (session_no_restart); should one still arrive, every seat ignores it alike. */
static void n64_reset(void) {
    if (rrhk_start_again(NULL)) quit_requested = true;
}

/* Multiplayer (hostkit_session.h): the delay tier only (no in-process snapshot). The digest folds named fields (n64_cpu.c); a
 * guest writes no save; the cartridge clock runs on the session's. The graphics rows stay per seat: they change the picture
 * only (the internal resolution and supersampling were measured: RAM, sound and CPU equal to 1x). The rumble stays each seat's
 * own, like its sound: the delay tier never runs a silent frame. */
static uint64_t n64_digest(void) { return rr_n64_digest(session); }
static void n64_side_effects(bool allowed) { saves_allowed = allowed; }
static void n64_session_begin(uint64_t clock) { rr_n64_session_clock(session, clock); }
/* The host's saves travel to every seat for the match (session ABI 8): the whole save memory, cartridge EEPROM / SRAM / flash
 * and the four controller paks (296,960 bytes), put in memory before the boot digest; a guest never writes its own file
 * (side_effects). */
static size_t n64_session_save(void *out, size_t capacity) {
    size_t size = 0;
    const uint8_t *memory = rr_n64_save_memory(session, &size);
    if (!memory || !size) return 0;
    if (!out) return size;
    if (capacity < size) return 0;
    memcpy(out, memory, size);
    return size;
}
static bool n64_session_save_put(const void *in, size_t size) {
    size_t have = 0;
    uint8_t *memory = rr_n64_save_memory(session, &have);
    if (!memory || !in || size != have) return false;
    memcpy(memory, in, size);
    return true;
}
/* The keyboard's Stick actions, which the kit folds into the sticks this PC sends in a session (LX left, LX right, LY up, LY down). */
static const int n64_stick_actions[4] = {N_SLEFT, N_SRIGHT, N_SUP, N_SDOWN};

/* The picture: rows packed at its width, which grows with the internal resolution. */
static const uint32_t *n64_pixels(void) { return rr_n64_picture(session, NULL, NULL); }
static int n64_pixel_pitch(void) { int w = 0; rr_n64_picture(session, &w, NULL); return w ? w : 320; }
static int n64_visible_width(void) { int w = 0; rr_n64_picture(session, &w, NULL); return w ? w : 320; }
static int n64_visible_height(void) { int h = 0; rr_n64_picture(session, NULL, &h); return h ? h : 240; }
/* The shape the picture is shown at: the console's lines (the picture's divided by the internal resolution); the whole frame has the
 * core's display aspect (4:3 on a television), so a picture cut to the VI's window keeps the frame's pixel shape. */
static int n64_raster_height(void) { const int h = n64_visible_height() / n64_scale; return h > 0 ? h : 240; }
static int n64_display_width(void) {
    int w = 0, h = 0, fw = 0, fh = 0;
    rr_n64_picture(session, &w, &h);
    rr_n64_picture_frame(session, &fw, &fh);
    if (w <= 0 || h <= 0 || fw < w || fh < h) return (int)(rr_n64_aspect(session) * n64_raster_height() + 0.5);
    return (int)(rr_n64_aspect(session) * ((double)fh / n64_scale) * w / fw + 0.5);
}
static size_t n64_audio(int16_t *pcm, size_t capacity) { return player_audio(pcm, capacity); }
static bool n64_audio_enable(unsigned rate) { return rate == rr_n64_audio_rate(session); }
static uint64_t n64_interpreted(void) { return rr_n64_interpreted_count(session); }
static uint64_t n64_zero(void) { return 0; }   /* the RSP's microcode runs on its own recompiler (ParaLLEl-RSP), not counted as VR4300 code */
static uint64_t n64_input_frame(void) { return frame_number; }
static bool n64_state_ready(void) { return true; }
static bool n64_state_path(wchar_t *path, size_t capacity) { return rr_from_utf8(state_slot, path, capacity) != 0; }
static bool n64_state_file(const wchar_t *path, bool load) {
    char utf8[PATH_CAP];
    if (!rr_to_utf8(path, utf8, sizeof utf8)) return false;
    return (load ? state_load(utf8) : state_save(utf8)) == 0;
}


const RrhkMachine *rrhk_adapter(void) {
    static RrhkMachine machine;
    if (!machine.actions) {
        machine = (RrhkMachine){
            .ini_section = L"Nintendo64", .console_name = "Nintendo 64",
            .table_players = 4, .players = n64_players,
            .actions = n64_actions, .action_count = N_ACTIONS,
            .up = N_UP, .down = N_DOWN, .left = N_LEFT, .right = N_RIGHT, .start = N_START,
            .max_width = RR_N64_MAX_WIDTH, .max_height = RR_N64_MAX_HEIGHT,
            .frame_seconds = 1.0 / 60.0,
            .audio_model = RRHK_AUDIO_RING, .audio_rate = 44100, .audio_enable = n64_audio_enable, .audio_channels = 2,
            .reset = n64_reset, .run_frame = n64_run_frame, .pause = n64_pause,
            .pixels = n64_pixels, .pixel_pitch = n64_pixel_pitch, .visible_width = n64_visible_width,
            .visible_height = n64_visible_height, .raster_height = n64_raster_height, .display_width = n64_display_width,
            .audio = n64_audio, .interpreted = n64_interpreted, .audio_interpreted = n64_zero,
            .state_path = n64_state_path, .state_ready = n64_state_ready, .state_file = n64_state_file,
            .input_frame = n64_input_frame,
            .cost_enabled = n64_cost_enabled, .cost = n64_cost,
            .analog_sticks = 1, .wheel = RRHK_WHEEL_PLUGGED, .rumble = true, .native_caption = RRHK_CORE_CAPTION,
            .widescreen = true,   /* GoldenEye 007, Perfect Dark, Banjo-Tooie... squeeze a 16:9 picture with their own option */
            .gfx_options = n64_gfx_options, .gfx_option_count = G_COUNT, .gfx_apply = n64_gfx_apply, .drawn_scale = n64_drawn_scale,
            .digest = n64_digest, .side_effects = n64_side_effects, .session_begin = n64_session_begin,
            .stick_actions = n64_stick_actions,
            .session_save = n64_session_save, .session_save_put = n64_session_save_put, .session_save_commit = saves_commit, .save_notice = n64_save_notice,
            .session_option = n64_session_option, .session_options = n64_session_options,
            .option_rows = n64_option_rows, .key_event = n64_key_event,   /* "CPU speed" on F2's options page */
            .pad_rows = n64_pad_rows, .pad_row_count = 4,   /* "Controller pak" on each player's gamepad page */
            .session_no_restart = true,   /* the restart starts the program again: the kit refuses it in a session, every path */
        };
    }
    return &machine;
}

/* The windowed game: the kit runs the loop and calls n64_run_frame for each frame. */
static int player_run_windowed(const char *title) {
    RrhkMachine *machine = (RrhkMachine *)rrhk_adapter();
    machine->frame_seconds = 1.0 / rr_n64_fps(session);
    machine->audio_rate = rr_n64_audio_rate(session);
    n64_pak_load();
    n64_cpu_load();
    return rrhk_main(machine, title, 2);
}
