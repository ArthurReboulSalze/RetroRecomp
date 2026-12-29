/* The Saturn's graphics page, from a row to the picture (tests/test_saturn_adapter.py): the real adapter and the real player shell, on an engine
 * that is not there. What stands for it draws one colour for the console's own picture and another for a finer one, and keeps what it was asked. */
#define SDL_MAIN_HANDLED
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>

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

/* ---- a match: the battery memory of the engine that is not there is one byte repeated ---- */
enum { ALONE, GUEST, HOST, NOT_BEGUN, DAMAGED_GUEST, DAMAGED_HOST };
static uint8_t memory_byte = 1;
static unsigned files_written;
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
bool saturn_battery_write(const char *path, SaturnMachine *machine) { (void)path; (void)machine; ++files_written; return true; }

static int file_byte(const char *path) {
    FILE *file = fopen(path, "rb");
    const int byte = file ? fgetc(file) : -1;
    if (file) fclose(file);
    return byte;
}
static const char *save_path;

/* The kit, for a game of 200 frames in which the console's memory changes once: alone, as a guest given the host's record, as the host. */
int rrhk_main(const RrhkMachine *machine, const char *title, int flags) {
    (void)title; (void)flags;
    uint8_t record[SATURN_BATTERY_IMAGE_BYTES];
    const size_t size = machine->session_save(NULL, 0);
    CHECK(size == sizeof(record) && !machine->session_save(record, size - 1) && machine->session_save(record, size) == size && record[0] == memory_byte);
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
#ifdef _WIN32       /* the wide names of a file are platform_io.c's elsewhere, which is not in this program */
    if (seat == HOST) {
        char backup[4096];
        snprintf(backup, sizeof(backup), "%s.bak", save_path);
        CHECK(machine->session_save_commit() && file_byte(save_path) == 9 && file_byte(backup) == 3);
    }
#endif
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
    matches(argv[1]);
    puts("the page reaches the picture, a match leaves the saves alone: right");
    return 0;
}
