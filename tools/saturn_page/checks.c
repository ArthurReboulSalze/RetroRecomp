/* The Saturn's graphics page, from a row to the picture (tests/test_saturn_adapter.py): the real adapter and the real player shell, on an engine
 * that is not there. What stands for it draws one colour for the console's own picture and another for a finer one, and keeps what it was asked. */
#define SDL_MAIN_HANDLED
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>

#include "saturn_game_config.h"
#include "saturn_host.h"
#include "battery.h"
#include "hostkit/hostkit.h"
#include "hostkit/hostkit_session.h"

#define CHECK(condition) do { if (!(condition)) { fprintf(stderr, "checks.c:%d: %s\n", __LINE__, #condition); exit(1); } } while (0)

enum { WIDTH = 320, HEIGHT = 224, OWN = 0x102030, FINER = 0x405060 };
static SaturnFinePicture asked = {1, false, SATURN_TEXTURE_NEAREST};
static unsigned askings, threads_started, finer_made, own_made;
static bool covered = true;         /* false: a picture the finer drawing leaves to the console's (a menu in high resolution) */

bool saturn_machine_set_fine_picture(SaturnMachine *machine, SaturnFinePicture picture) { (void)machine; asked = picture; ++askings; return true; }
void rr_saturn_fine_threads(void) { ++threads_started; }
bool saturn_machine_render_fine_picture(const SaturnMachine *machine, uint32_t *pixels, size_t pitch, size_t rows, unsigned *width, unsigned *height) {
    (void)machine;
    if (!covered) return false;
    const unsigned scale = asked.points / (asked.halve ? 2 : 1);
    *width = WIDTH * scale;
    *height = HEIGHT * scale;
    CHECK(*width <= pitch && *height <= rows);
    for (unsigned y = 0; y < *height; ++y)
        for (unsigned x = 0; x < *width; ++x)
            pixels[y * pitch + x] = 0xff000000u | FINER;
    ++finer_made;
    return true;
}
bool saturn_machine_render_frame(const SaturnMachine *machine, uint8_t *rgb, size_t capacity, unsigned *width, unsigned *height) {
    (void)machine;
    *width = covered ? WIDTH : 2 * WIDTH;
    *height = HEIGHT;
    CHECK((size_t)*width * *height * 3 <= capacity);
    for (size_t i = 0; i < (size_t)*width * *height; ++i) {
        rgb[3 * i] = OWN >> 16; rgb[3 * i + 1] = OWN >> 8 & 255; rgb[3 * i + 2] = OWN & 255;
    }
    ++own_made;
    return true;
}

static const RrhkMachine *page;

/* One frame, as the kit takes it: the picture's size, its shape on the screen, the colour of its four corners. */
static void frame(int scale, int width, unsigned color) {
    CHECK(page->run_frame(0, 0));
    const int height = HEIGHT * scale, pitch = page->pixel_pitch();
    const uint32_t *pixels = page->pixels();
    CHECK(page->visible_width() == width && page->visible_height() == height);
    CHECK(page->raster_height() == HEIGHT && page->display_width() == HEIGHT * 4 / 3);     /* the same shape whatever the points */
    CHECK(pitch >= width);
    CHECK(pixels[0] == (0xff000000u | color) && pixels[width - 1] == (0xff000000u | color));
    CHECK(pixels[(size_t)(height - 1) * pitch] == (0xff000000u | color) && pixels[(size_t)(height - 1) * pitch + width - 1] == (0xff000000u | color));
}

static int row(const char *name) {
    for (int i = 0; i < page->gfx_option_count; ++i)
        if (!strcmp(page->gfx_options[i].name, name))
            return i;
    fprintf(stderr, "no row « %s »\n", name);
    exit(1);
}

/* ---- the light gun, in a game that takes one (saturn_game_config.h: RR_SATURN_GUN) and in the others ---- */
static SaturnGun plugged[2];
static bool stops;                  /* the machine meets what the engine does not have */
Sh2StepResult saturn_machine_run_frame(SaturnMachine *machine) { (void)machine; return stops ? (Sh2StepResult)(SH2_STEP_OK + 1) : SH2_STEP_OK; }
static unsigned fed;                /* the engine opens the ports to the program at the first gun it is told of, plugged or not */
bool saturn_machine_set_gun(SaturnMachine *machine, unsigned port, SaturnGun gun) { (void)machine; CHECK(port == 1 || port == 2); plugged[port - 1] = gun; ++fed; return true; }
const char *rr_tr(const char *english) { return english; }      /* the words of a row, in the language the game speaks */
/* This PC is a guest of the match (the kit's own answer, where the kit is not). */
static bool guest;
bool rrhk_session_guest(void) { return guest; }
#define PORTS_ROW ((SDL_Scancode)(SDL_NUM_SCANCODES + 2))
static void ports_are(bool guns_there) {
    char said[64] = "";
    CHECK(page->run_frame(0, 0) && page->pointer_active() == guns_there && plugged[0].connected == guns_there && plugged[1].connected == guns_there && fed);
    CHECK(page->session_options(said, sizeof(said)) == 11 && !strcmp(said, guns_there ? "ports=guns\n" : "ports=pads\n"));
}
#ifndef RR_SATURN_GUN
#define RR_SATURN_GUN 0
#endif
#ifndef RR_SATURN_GUN_ONLY
#define RR_SATURN_GUN_ONLY 0
#endif

const RrhkPage rrhk_pointer_page;   /* the kit's own page of the gun, not called here */
static void guns(void) {
    char said[64] = "";
    if (!page->pointer) {
        CHECK(!page->page && !page->pointer_players && !page->pointer_active && !plugged[0].connected && !plugged[1].connected);
        CHECK(!page->session_options(said, sizeof(said)) && !page->session_option("ports", "guns"));
        CHECK(!fed && !page->pointer_keeps_player2);                               /* its ports stay the SMPC's */
        return;
    }
    static RrhkUi ui;
    bool running = true;
    if (RR_SATURN_GUN_ONLY) {                                                       /* no choice: a kept word, a row or a host's word changes nothing */
        CHECK(rr_saturn_keep_ports(false));
        page->settings_loaded(&ui);
        CHECK(!page->key_event(&ui, PORTS_ROW, &running) && !page->session_options(said, sizeof(said)) && !page->session_option("ports", "pads"));
        page->session_begin(0);
        CHECK(page->run_frame(0, 0) && page->pointer_active() && plugged[0].connected && plugged[1].connected);
        return;
    }
    CHECK(rr_saturn_ports_kept() == -1);
    page->settings_loaded(&ui);
    ports_are(RR_SATURN_GUN == 1);                                                  /* nothing kept: the game's own order */
    /* The row of F2: changed at once, kept for the next start of this game. */
    CHECK(!page->key_event(&ui, SDL_SCANCODE_A, &running));
    for (int turn = 0; turn < 2; ++turn) {
        const bool now = page->pointer_active();
        CHECK(page->key_event(&ui, PORTS_ROW, &running) && page->pointer_active() == !now && rr_saturn_ports_kept() == !now);
        page->key_event(&ui, PORTS_ROW, &running);
        CHECK(rr_saturn_keep_ports(!now));                                          /* as an earlier start left it */
        page->settings_loaded(&ui);
        ports_are(!now);
    }
    /* Stopped with the ports the player chose: the next start has the game's own. Stopped with its own: nothing is written. */
    for (int own = 0; own < 2; ++own) {
        const bool guns_there = (RR_SATURN_GUN == 1) == own;
        CHECK(rr_saturn_keep_ports(guns_there));
        page->settings_loaded(&ui);
        stops = true;
        CHECK(!page->run_frame(0, 0) && rr_saturn_ports_kept() == (RR_SATURN_GUN == 1));
        stops = false;
        page->settings_loaded(&ui);
        ports_are(RR_SATURN_GUN == 1);
    }
    CHECK(rr_saturn_keep_ports(true));
    page->settings_loaded(&ui);
    CHECK(running && page->pointer_keeps_player2);
    CHECK(page->page && page->pointer_players == 2 && page->pointer_trigger_only && !strcmp(page->pointer_name, "Virtua Gun") && page->pointer_active());
    const int width = page->display_width(), height = page->raster_height();
    /* Beside the picture until something aims; then the corners and the middle, whatever the size it is drawn at. */
    CHECK(page->run_frame(0, 0) && plugged[0].connected && plugged[1].connected && !plugged[0].aimed && !plugged[0].pressed);
    page->pointer_input(0, (RrhkPointer){.x = width - 1, .y = height - 1, .fire = true});
    page->pointer_input(1, (RrhkPointer){.x = 0, .y = 0});
    CHECK(page->run_frame(0, SATURN_PAD_START));
    CHECK(plugged[0].aimed && plugged[0].across == 65535 && plugged[0].down == 65535 && plugged[0].pressed == SATURN_GUN_TRIGGER);
    const unsigned late = RR_SATURN_GUN == 1 ? 45 : SATURN_GUN_LATE_DOTS;             /* this game's own where it is known */
    CHECK(plugged[0].late_dots == late && plugged[1].late_dots == late && plugged[1].late_lines == 7);
    CHECK(plugged[1].aimed && !plugged[1].across && !plugged[1].down && plugged[1].pressed == SATURN_GUN_START);
    page->pointer_input(0, (RrhkPointer){.x = width / 2, .y = height / 2, .fire = true, .offscreen = true});       /* the reload */
    CHECK(page->run_frame(0, 0) && plugged[0].connected && !plugged[0].aimed && plugged[0].pressed == SATURN_GUN_TRIGGER);
    /* The same place is the same share at every size the picture has: 640 dots, then twice the resolution. */
    const SaturnGun middle = {.across = (uint16_t)((int64_t)(width / 2) * 65535 / (width - 1)), .down = (uint16_t)((int64_t)(height / 2) * 65535 / (height - 1))};
    for (int size = 0; size < 3; ++size) {
        covered = size != 1;
        page->gfx_apply(row("Internal resolution"), size == 2);
        CHECK(page->run_frame(0, 0) && page->display_width() == width && page->raster_height() == height);
        page->pointer_input(0, (RrhkPointer){.x = width / 2, .y = height / 2});
        CHECK(page->run_frame(0, 0) && plugged[0].aimed && plugged[0].across == middle.across && plugged[0].down == middle.down);
    }
    page->gfx_apply(row("Internal resolution"), 0);
    /* A match plays with the host's choice, a word it does not know is refused. */
    CHECK(page->session_options(said, sizeof(said)) == 11 && !strcmp(said, "ports=guns\n"));
    CHECK(!page->session_option("ports", "gun") && !page->session_option("port", "pads") && page->session_option("ports", "pads"));
    page->session_begin(0);
    CHECK(!page->pointer_active() && page->run_frame(0, 0) && !plugged[0].connected && !plugged[1].connected);
    CHECK(page->session_option("ports", "guns"));
    page->session_begin(0);
    CHECK(page->pointer_active() && page->run_frame(0, 0) && plugged[0].connected && !plugged[0].aimed && !plugged[0].pressed);
    /* The row in a match: a guest's changes nothing; the host's is said, and comes with the match started again. */
    guest = true;
    CHECK(page->key_event(&ui, PORTS_ROW, &running) && page->session_options(said, sizeof(said)) && !strcmp(said, "ports=guns\n") && page->pointer_active());
    guest = false;
    CHECK(page->key_event(&ui, PORTS_ROW, &running) && page->session_options(said, sizeof(said)) && !strcmp(said, "ports=pads\n") && page->pointer_active());
    CHECK(page->run_frame(0, 0) && plugged[0].connected && rr_saturn_ports_kept() == 0);
    CHECK(page->session_option("ports", "pads"));
    page->session_begin(0);
    ports_are(false);
}

/* ---- a match: the battery memory of the engine that is not there is one byte repeated ---- */
enum { ALONE, GUEST, HOST, NOT_BEGUN, DAMAGED_GUEST, DAMAGED_HOST };
static uint8_t memory_byte = 1;
static unsigned files_written, writes_refused;       /* the writes to refuse first (a full disk) */
static bool has_run;
static int seat;
#define DAMAGED (seat == DAMAGED_GUEST || seat == DAMAGED_HOST)
static unsigned clocks_seeded;

void saturn_machine_get_battery(const SaturnMachine *machine, SaturnBattery *battery) { (void)machine; memset(battery, memory_byte, sizeof(*battery)); }
size_t saturn_battery_image(SaturnMachine *machine, uint8_t *image) { (void)machine; memset(image, memory_byte, SATURN_BATTERY_IMAGE_BYTES); return SATURN_BATTERY_IMAGE_BYTES; }
bool saturn_battery_put(SaturnMachine *machine, const uint8_t *image, size_t size) {
    (void)machine;
    if (has_run || size != SATURN_BATTERY_IMAGE_BYTES) return false;
    memory_byte = image[0];
    return true;
}
bool saturn_battery_read(const char *path, SaturnMachine *machine) { (void)path; (void)machine; if (DAMAGED) return false; memory_byte = 3; return true; }
bool saturn_battery_seed_host_clock(SaturnMachine *machine) { (void)machine; ++clocks_seeded; return true; }
bool saturn_battery_write(const char *path, SaturnMachine *machine) { (void)path; (void)machine; if (writes_refused) { --writes_refused; return false; } ++files_written; return true; }

static int file_byte(const char *path) {
    FILE *file = fopen(path, "rb");
    const int byte = file ? fgetc(file) : -1;
    if (file) fclose(file);
    return byte;
}
static const char *save_path;
static bool disk_full;                               /* a game alone whose first write of the battery fails */

/* The kit, for a game of 200 frames in which the console's memory changes once: alone, as a guest given the host's record, as the host. */
int rrhk_main(const RrhkMachine *machine, const char *title, int flags) {
    (void)title; (void)flags;
    uint8_t record[SATURN_BATTERY_IMAGE_BYTES];
    const size_t size = machine->session_save(NULL, 0);
    CHECK(size == sizeof(record) && !machine->session_save(record, size - 1) && machine->session_save(record, size) == size && record[0] == memory_byte);
    if (disk_full) {                           /* the player is to be told, until a write succeeds */
        static const unsigned said[3] = {0, RRHK_SAVE_FAILED, 0};
        for (int part = 0; part < 3; ++part) {
            memory_byte = (uint8_t)(memory_byte + (part != 0));
            for (int i = 0; i < 200; ++i) CHECK(machine->run_frame(0, 0));
            CHECK(machine->save_notice() == said[part]);
        }
        return 0;
    }
    if (seat == NOT_BEGUN) return 0;           /* the other seat's game stopped first: the kit leaves before it sets the match up */
    if (seat != ALONE) machine->side_effects(false);
    if (seat == DAMAGED_HOST) {                /* its own file cannot be read, and nobody gives it another */
        CHECK(!machine->run_frame(0, 0) && !machine->session_save_commit());
        return 0;
    }
    if (seat == GUEST || seat == DAMAGED_GUEST) {
        memset(record, 7, sizeof(record));
        CHECK(!machine->session_save_put(record, size - 1) && machine->session_save_put(record, size) && memory_byte == 7);
    }
    has_run = true;
    CHECK(!machine->session_save_put(record, size));
    for (int i = 0; i < 200; ++i) {
        if (i == 20) memory_byte = 9;
        CHECK(machine->run_frame(0, 0));
    }
    CHECK(files_written == (seat == ALONE));
    if (seat == HOST) {
        char backup[4096];
        snprintf(backup, sizeof(backup), "%s.bak", save_path);
        CHECK(machine->session_save_commit() && file_byte(save_path) == 9 && file_byte(backup) == 3);
    }
    return 0;
}

static void matches(const char *path) {
    save_path = path;
    for (seat = ALONE; seat <= DAMAGED_HOST; ++seat) {
        uint8_t old[SATURN_BATTERY_IMAGE_BYTES];
        memset(old, 3, sizeof(old));
        FILE *file = fopen(path, "wb");
        CHECK(file && fwrite(old, 1, sizeof(old), file) == sizeof(old) && !fclose(file));
        memory_byte = 1;
        files_written = 0;
        has_run = false;
        rr_saturn_saves_allowed(true);
        clocks_seeded = 0;
        rr_saturn_session_battery = seat >= NOT_BEGUN ? path : NULL;
        if (seat == NOT_BEGUN) {
#ifdef _WIN32
            _putenv(RRHK_SESSION_ENV "=a-pipe");
#else
            setenv(RRHK_SESSION_ENV, "a-pipe", 1);
#endif
        }
        CHECK(saturn_external_host(NULL, seat >= NOT_BEGUN ? NULL : path) == (seat == DAMAGED_HOST ? 2 : 0));
        CHECK(clocks_seeded == (seat >= NOT_BEGUN));
        CHECK(files_written == (seat == ALONE ? 2u : 0u));                /* alone: after the change, and at the end */
        CHECK(seat == HOST || file_byte(path) == 3);
    }
}

int main(int argc, char **argv) {
    CHECK(argc == 2);
    page = rrhk_adapter();
    CHECK(page->gfx_apply && page->gfx_option_count == 3);
    const int resolution = row("Internal resolution"), supersampling = row("Supersampling"), filter = row("Texture filtering");

    /* What the kit does when the game starts: each row at its default. Nothing is asked, no thread is started. */
    for (int i = 0; i < page->gfx_option_count; ++i) {
        CHECK(page->gfx_options[i].def == 0);
        page->gfx_apply(i, page->gfx_options[i].def);
    }
    frame(1, WIDTH, OWN);
    CHECK(!askings && !threads_started && !finer_made);

    /* Every choice of the page: what the engine is asked, and what is shown. */
    for (int r = 0; r < page->gfx_options[resolution].count; ++r)
        for (int s = 0; s < page->gfx_options[supersampling].count; ++s)
            for (int f = 0; f < page->gfx_options[filter].count; ++f) {
                page->gfx_apply(resolution, r);
                page->gfx_apply(supersampling, s);
                page->gfx_apply(filter, f);
                const bool off = !r && !s && !f;
                CHECK(page->drawn_scale && page->drawn_scale() == 1 << (r + s));             /* « Resolution too heavy » (HOST_KIT D72) */
                CHECK(asked.points == 1u << (r + s) && asked.halve == (s != 0) && (int)asked.filter == f);
                const unsigned finer = finer_made, own = own_made;
                frame(1 << r, WIDTH << r, off ? OWN : FINER);
                CHECK(off ? finer_made == finer && own_made == own + 1 : finer_made == finer + 1 && own_made == own);
                if (!off) {
                    covered = false;                                                         /* a menu in high resolution: the console's, whole, then back */
                    frame(1, 2 * WIDTH, OWN);
                    covered = true;
                    frame(1 << r, WIDTH << r, FINER);
                }
            }
    CHECK(threads_started);

    /* The same choice again asks nothing; a value that is not there changes nothing; back to off, the console's own picture. */
    const unsigned before = askings;
    page->gfx_apply(resolution, 1);
    page->gfx_apply(resolution, 7);
    page->gfx_apply(resolution, -1);
    page->gfx_apply(9, 1);
    CHECK(askings == before);
    page->gfx_apply(resolution, 0);
    page->gfx_apply(supersampling, 0);
    page->gfx_apply(filter, 0);
    frame(1, WIDTH, OWN);
    guns();
    disk_full = true; writes_refused = 1;
    CHECK(saturn_external_host(NULL, argv[1]) == 0 && !writes_refused);
    disk_full = false;
    matches(argv[1]);
    puts("the page reaches the picture, a match leaves the saves alone: right");
    return 0;
}
