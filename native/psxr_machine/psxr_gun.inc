/* The light gun of a game on PSXRecomp, included by psxr_main.c: the engine's GunCon (its sio.h, guncon_map.h) aimed by the kit's pointer, as the other core's adapter does it
 * (hostkit/adapters/rrhk_psx.c; the words of the row are its own). The engine has no Justifier: a game for that one is not made by this core (psxr_conversion.refusal).
 * RR_PSX_GUN1, RR_PSX_GUN2 (1: a GunCon in that port) and RR_PSX_GUN_CHOICE (1 the gun first, 2 the pad, 0 no choice) come from psx_guns.py.
 *
 * The gun of a console counts where its beam is: the clocks of the line and the line. So an aim is taken from the picture shown, with its crop, to a place in the console's own
 * (video_aim), never from the size it is drawn at. Out of it there is no light, and the trigger is then the shot off the screen that reloads.
 *
 * A match carries no gun yet: every seat has pads there. Original Retro-Recomp code: MIT. */
#if RR_PSX_GUN1 || RR_PSX_GUN2
#include "guncon_map.h"
#include "retro_menu.h"
enum { GUN_PORT = RR_PSX_GUN1 ? 0 : 1, GUN_ROW = SDL_NUM_SCANCODES + 2, GUN_TRIGGER = 1, GUN_A = 2, GUN_B = 4 };
static RrhkPointer pointers[2] = {{.x = -1, .y = -1, .offscreen = true}, {.x = -1, .y = -1, .offscreen = true}};
static void pointer_input(int player, RrhkPointer p) {
    if (player) { if (player == 1 && RR_PSX_GUN1 && RR_PSX_GUN2) pointers[1] = p; return; }
    pointers[GUN_PORT] = p;             /* one gun in port 2 beside port 1's pad (Die Hard Trilogy 2): player 1 holds both */
}
static bool gun_plugged(void) { return sio_get_port_device(GUN_PORT) == SIO_DEVICE_GUNCON; }

/* The six bytes of the gun for an aim, and what it answers the console with (the checks read it). */
static void gun_aim(int port, double x, double y, unsigned buttons) {
    uint16_t across = GUNCON_NO_LIGHT_X, down = GUNCON_NO_LIGHT_Y;
    uint32_t x1, x2, y1, y2, a, b;
    int dark;
    gpu_get_crtc_debug(&x1, &x2, &y1, &y2, &a, &b);
    guncon_map_pointer(x, y, x1, x2, y1, y2, psx_video_timing_is_pal(), &across, &down);
    sio_set_guncon_state(port, guncon_host_buttons(buttons & GUN_TRIGGER, buttons & GUN_A, buttons & GUN_B, 0, 0, &dark), across, down);
}
/* A route of the conversion holds no mouse: the word it gives player 1's pad fires the gun too (Cross the trigger, Start A, Circle B), at another of nine places each time; between
 * two presses it is aimed nowhere, so a quick state finds it as it was. Both builds do it, so they stay the same console. */
static bool on_a_route(void) {
    static int asked = -1;
    if (asked < 0) asked = !windowed || (getenv("RR_PSXR_GUN_ROUTE") && *getenv("RR_PSXR_GUN_ROUTE"));
    return asked;
}
static void route_aim(int port) {
    static unsigned shots[2], before[2];
    const unsigned word = (uint16_t)~sio_get_pad_buttons_slot(0), pressed = word & (RR_PSX_PAD_B | RR_PSX_PAD_START | RR_PSX_PAD_A);
    if (pressed && !before[port]) ++shots[port];
    before[port] = pressed;
    const unsigned place = 2 + 2 * shots[port];        /* the first shot (1) at the middle, 4 of 0 to 8, then the eight others */
    gun_aim(port, !pressed ? -1 : (1 + place % 3) / 4.0, (1 + place / 3 % 3) / 4.0, (word & RR_PSX_PAD_B ? GUN_TRIGGER : 0u) | (word & RR_PSX_PAD_START ? GUN_A : 0u) | (word & RR_PSX_PAD_A ? GUN_B : 0u));
}
static void feed_guns(void) {
    for (int port = 0; port < 2; ++port) {
        if (sio_get_port_device(port) != SIO_DEVICE_GUNCON) continue;
        if (on_a_route()) { route_aim(port); continue; }
        const RrhkPointer *in = &pointers[port];
        double x = -1, y = -1;
        if (in->offscreen || in->x < 0 || in->y < 0 || !video_aim(in->x, in->y, &x, &y)) x = y = -1;
        gun_aim(port, x, y, (in->fire ? GUN_TRIGGER : 0u) | (in->aux ? GUN_A : 0u) | (in->secondary ? GUN_B : 0u));
    }
}

/* What the ports hold: the guns from the first frame, or the pad where the player chose it, and in a match. The choice is in the other core's own file and words (datas/ports, « port2=gun »:
 * psx_machine/psx_main.c, rr_psx_host_keep_gun), so it follows the player from one core to the other. */
static const wchar_t *gun_file(void) {
    static wchar_t path[4096];
    return rr_game_data_file(path, 4096, "ports", RR_PSXR_STATE_NAME, RR_PSXR_DISC_SHA, ".cfg") ? path : NULL;
}
static bool gun_wanted(void) {
    char word[8] = "";
    int port = 0;
    bool gun = RR_PSX_GUN_CHOICE != 2;
    const wchar_t *const file = windowed && RR_PSX_GUN_CHOICE ? gun_file() : NULL;
    FILE *f = file ? _wfopen(file, L"rb") : NULL;
    if (!f) return gun;
    if (fscanf(f, "port%d=%7s", &port, word) == 2 && port == GUN_PORT + 1 && (!strcmp(word, "gun") || !strcmp(word, "pad"))) gun = word[0] == 'g';
    fclose(f);
    return gun;
}
static int plugged = -1;                /* 1 the gun, 0 the pad, -1 not started */
static void guns_plugged(void) {        /* every frame: the engine puts its own pads back when it starts, and a quick state its own */
    if (plugged < 0) plugged = !in_match() && gun_wanted();
    const int kind = plugged ? SIO_DEVICE_GUNCON : SIO_DEVICE_PAD;
    sio_set_port_device(GUN_PORT, kind);
    if (RR_PSX_GUN1 && RR_PSX_GUN2) sio_set_port_device(1, kind);
}
static bool port_of_pad(int player) { return sio_get_port_device(player) != SIO_DEVICE_GUNCON; }
static void gun_plug(bool gun) {
    plugged = gun;
    guns_plugged();
    pointers[0] = pointers[1] = (RrhkPointer){.x = -1, .y = -1, .offscreen = true};
}

/* « Port 1 » or « Port 2 »: the other core's row, in its words, for a game that a pad plays too. Plugged at once between two frames, as on the console. */
static int row_language(void) {
    static const char *const codes[5] = {"en", "fr", "de", "es", "it"};
    const char *code = rr_language_code(rr_language_get());
    for (int n = 0; n < 5; ++n) if (code && !strcmp(code, codes[n])) return n;
    return 0;
}
static const char *gun_row_label(void) {
    static const char *const label[2][5] = {{"Port 1: %s", "Port 1 : %s", "Anschluss 1: %s", "Puerto 1: %s", "Porta 1: %s"},
                                            {"Port 2: %s", "Port 2 : %s", "Anschluss 2: %s", "Puerto 2: %s", "Porta 2: %s"}};
    return label[GUN_PORT][row_language()];
}
static const char *gun_row_value(void) {
    static const char *const pad[5] = {"Pad", "Manette", "Pad", "Mando", "Pad"};
    return gun_plugged() ? "GunCon" : pad[row_language()];
}
static void gun_rows(int slot, RrhkOptionRows *rows) {
    if (slot == 1 && RR_PSX_GUN_CHOICE) rrhk_option_row_run(rows, GUN_ROW, RR_ICON_ROW_GAMEPAD, gun_row_label(), gun_row_value());
}
static bool gun_key(RrhkUi *ui, SDL_Scancode key, bool *running) {
    char plate[96];
    (void)ui; (void)running;
    if ((int)key != GUN_ROW || !RR_PSX_GUN_CHOICE) return false;
    if (refused_in_match()) return true;
    gun_plug(!gun_plugged());
    const wchar_t *const file = gun_file();
    if (file) make_folders(file);
    FILE *f = file ? _wfopen(file, L"wb") : NULL;
    if (f) { fprintf(f, "port%d=%s\n", GUN_PORT + 1, gun_plugged() ? "gun" : "pad"); fclose(f); }
    snprintf(plate, sizeof plate, gun_row_label(), gun_row_value());
    rrhk_notice(plate, 2500);
    return true;
}
static void gun_machine(RrhkMachine *m) {
    if (in_match()) return;             /* no gun on any seat: the kit must not offer one */
    m->pointer = RRHK_POINTER_GUNCON;
    m->page = &rrhk_pointer_page;
    m->pointer_optional = !RR_PSX_GUN1;
    m->pointer_active = gun_plugged;
    m->pointer_input = pointer_input;
    m->pointer_players = RR_PSX_GUN1 && RR_PSX_GUN2 ? 2 : 1;
    m->pointer_keeps_player2 = !RR_PSX_GUN2;
    m->option_rows = gun_rows;
    m->key_event = gun_key;
}

void rr_port_answer(int slot, uint8_t out[8]);      /* of its sio.c (psxr_engine.FIXES) */
/* --input-check: each button of the gun alone, the middle of the picture, its two sides, and a shot off it, as the console's port would answer them. One line each. */
static int gun_check(FILE *out) {
    static const struct { const char *name; double x; unsigned buttons; uint16_t word; } shots[] = {
        {"trigger", .5, GUN_TRIGGER, 0xDFFF}, {"A", .5, GUN_A, 0xFFF7}, {"B", .5, GUN_B, 0xBFFF}, {"none", .5, 0, 0xFFFF}, {"off screen", -1, GUN_TRIGGER, 0xDFFF}, {"left", 0, 0, 0xFFFF}, {"right", 1, 0, 0xFFFF}};
    int failures = 0;
    for (int port = 0; port < 2; ++port) {
        int across[7] = {0};
        if (sio_get_port_device(port) != SIO_DEVICE_GUNCON) continue;
        for (int i = 0; i < 7; ++i) {
            uint8_t six[8];
            gun_aim(port, shots[i].x, .5, shots[i].buttons);
            rr_port_answer(port, six);
            const uint16_t word = (uint16_t)(six[2] | six[3] << 8);
            across[i] = six[4] | six[5] << 8;
            const bool light = across[i] != GUNCON_NO_LIGHT_X, ok = six[0] == 0x63 && word == shots[i].word && light == (shots[i].x >= 0) && (i < 6 || (across[5] < across[0] && across[0] < across[6]));
            failures += !ok;
            fprintf(out, "{\"player\":%d,\"action\":\"gun %s\",\"console_bits\":%u,\"expected\":%u,\"across\":%d,\"ok\":%s}\n", port + 1, shots[i].name, word, shots[i].word, across[i], ok ? "true" : "false");
        }
    }
    return failures;
}
#else
static void feed_guns(void) {}
static void guns_plugged(void) {}
static bool port_of_pad(int player) { (void)player; return true; }
static void gun_machine(RrhkMachine *m) { (void)m; }
static int gun_check(FILE *out) { (void)out; return 0; }
#endif
