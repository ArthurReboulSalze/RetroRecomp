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

int main(void) {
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
    puts("the page reaches the picture: right");
    return 0;
}
