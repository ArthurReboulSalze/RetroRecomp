/* The Sega Saturn's player shell side. The runner has read the BIOS, set the native code and the programs, mounted the
 * disc and read the battery; this host keeps the machine, gives the kit its frames, picture and sound, and saves states and the battery. */
#include "saturn_host.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <SDL.h>

#include "platform_io.h"
#include "save_read.h"
#include "saturn_title_build.h"
#include "saturn_game_config.h"
#include "battery.h"
#include "hostkit/hostkit_session.h"

#ifndef SATURNLLR_TITLE_NAME
#define SATURNLLR_TITLE_NAME "saturn"
#endif

bool rr_saturn_host_mode;
const char *rr_saturn_session_battery;
bool rr_saturn_handed_over, rr_saturn_save_stopped;

static SaturnMachine *machine;
static SaturnMachineState *power_on;
static uint8_t rgb[RR_SATURN_MAX_WIDTH * RR_SATURN_MAX_HEIGHT * 3];
static uint32_t picture[RR_SATURN_PITCH * RR_SATURN_ROWS];
static int picture_width, picture_height, picture_scale = 1;
static int fine_scale;               /* 0: the machine's own picture; else the size of the finer one */

/* The sound the machine gives between two frames, drained by the kit after each frame (a few frames of room). */
enum { AUDIO_VALUES = 16384 };
static int16_t audio_ring[AUDIO_VALUES];
static size_t audio_count;

static void audio_sink(void *user, int16_t left, int16_t right) {
    (void)user;
    if (audio_count + 2 <= AUDIO_VALUES) {
        audio_ring[audio_count++] = left;
        audio_ring[audio_count++] = right;
    }
}

/* The battery memory is written as soon as the game has finished changing it, not only when the player quits: a PC that stops, or a game
 * that does, loses nothing saved more than two seconds before. Looked at once a second; a save still under way waits for the next look. */
enum { BATTERY_LOOK = 60 };
static const char *battery_file;
static bool saves_allowed = true;    /* false in a game started for a match, even one that never begins: no seat writes its file, the host once at a clean end (rr_saturn_battery_commit) */
static const char *battery_path_kept; /* the same, also for the write of a match's end */
static SaturnBattery battery_kept, battery_seen;
static unsigned battery_frames;
static bool battery_failed;
bool rr_saturn_save_failed(void) { return battery_failed; }
static bool own_save_refused;        /* in a match: this seat's file is damaged or closed to us; only the host's record may start the game */

static bool battery_same(const SaturnBattery *a, const SaturnBattery *b) {
    return !memcmp(a->backup_ram, b->backup_ram, sizeof(a->backup_ram)) && !memcmp(a->settings, b->settings, sizeof(a->settings));
}

static void battery_frame(void) {
    if (!battery_file || !saves_allowed || ++battery_frames < BATTERY_LOOK)
        return;
    battery_frames = 0;
    static SaturnBattery now;
    saturn_machine_get_battery(machine, &now);
    if (!battery_same(&now, &battery_kept) && battery_same(&now, &battery_seen)) {
        battery_failed = !saturn_battery_write(battery_file, machine);      /* told by the kit; the next change, and the end, try again */
        battery_kept = now;
    }
    battery_seen = now;
}

bool saturn_external_host_requested(void) { return rr_saturn_host_mode; }

static SaturnGun guns[2];
static bool gun_game;
void rr_saturn_gun(int port, SaturnGun gun) { guns[port & 1] = gun; gun_game = true; }

bool rr_saturn_frame(uint16_t pad1, uint16_t pad2) {
    if (own_save_refused) {                                /* the host: no match on an empty memory, and its file stays as it is */
        rr_saturn_save_stopped = true;
        return false;
    }
    saturn_machine_set_digital_pad(machine, 1, true, pad1);
    saturn_machine_set_digital_pad(machine, 2, true, pad2);
    for (unsigned port = 0; gun_game && port < 2; ++port)
        saturn_machine_set_gun(machine, port + 1, guns[port]);      /* also after a quick state, which brings its own */
    if (saturn_machine_run_frame(machine) != SH2_STEP_OK)
        return false;
    battery_frame();
    static bool said;
    if (!said && rr_saturn_media_fault()) {
        said = true;
        fprintf(stderr, "%s\n", rr_saturn_media_fault());      /* the player reads it in the window: rrhk_saturn.c */
    }
    unsigned width = 0, height = 0;
    /* A picture the finer one does not cover (a high-resolution menu) is the machine's own, at its own size. */
    if (fine_scale && saturn_machine_render_fine_picture(machine, picture, RR_SATURN_PITCH, RR_SATURN_ROWS, &width, &height)) {
        picture_width = (int)width;
        picture_height = (int)height;
        picture_scale = fine_scale;
        return true;
    }
    if (saturn_machine_render_frame(machine, rgb, sizeof(rgb), &width, &height) && width <= RR_SATURN_MAX_WIDTH &&
        height <= RR_SATURN_MAX_HEIGHT) {
        for (unsigned y = 0; y < height; ++y) {
            const uint8_t *in = rgb + (size_t)y * width * 3;
            uint32_t *out = picture + (size_t)y * RR_SATURN_PITCH;
            for (unsigned x = 0; x < width; ++x, in += 3)
                out[x] = 0xff000000u | (uint32_t)in[0] << 16 | (uint32_t)in[1] << 8 | in[2];
        }
        picture_width = (int)width;
        picture_height = (int)height;
        picture_scale = 1;
    }
    return true;
}

bool rr_saturn_fine_picture(SaturnFinePicture asked) {
    const bool off = asked.points == 1 && asked.filter == SATURN_TEXTURE_NEAREST;
    if (!off) rr_saturn_fine_threads();
    const bool set = saturn_machine_set_fine_picture(machine, asked);
    fine_scale = set && !off ? (int)asked.points / (asked.halve ? 2 : 1) : 0;
    return set;
}

int rr_saturn_picture_scale(void) { return picture_scale; }

const uint32_t *rr_saturn_pixels(int *width, int *height) {
    *width = picture_width;
    *height = picture_height;
    return picture;
}

size_t rr_saturn_take_audio(int16_t *pcm, size_t capacity) {
    const size_t n = audio_count < (capacity & ~(size_t)1) ? audio_count : capacity & ~(size_t)1;
    memcpy(pcm, audio_ring, n * sizeof(*pcm));
    memmove(audio_ring, audio_ring + n, (audio_count - n) * sizeof(*audio_ring));
    audio_count -= n;
    return n;
}

uint64_t rr_saturn_interpreted(void) {
    return saturn_machine_cpu_stats(machine, SATURN_MASTER).interpreted_steps + saturn_machine_cpu_stats(machine, SATURN_SLAVE).interpreted_steps;
}

uint64_t rr_saturn_audio_interpreted(void) {
    uint64_t native = 0, interpreted = 0;
    saturn_machine_sound_cpu_coverage(machine, &native, &interpreted);
    return interpreted;
}

/* Restart: the machine as the runner handed it over (an in-memory state of that moment), but with the battery memory of now, as a console
 * switched off and on: without that, a restart took back what the player had saved since the game was started. */
void rr_saturn_restart(void) {
    static SaturnBattery now;
    if (power_on) {
        saturn_machine_get_battery(machine, &now);
        if (saturn_machine_load_state(machine, power_on) && !saturn_machine_load_battery(machine, &now))
            fprintf(stderr, "[saturn] restart: the battery memory was not put back\n");
    }
    audio_count = 0;
}

/* A match (docs/SEGA_SATURN.md, « Two players over the network »): the state compared, and the battery memory with the console's clock and settings,
 * the host's on every seat. */
uint64_t rr_saturn_digest(void) { return saturn_machine_digest(machine); }
void rr_saturn_saves_allowed(bool allowed) { saves_allowed = allowed; }

/* Always a record, with or without a save file: it holds the console's clock and settings, and two seats that each kept their own would not play
 * the same game. One that was never set was given this PC's date at the start (saturn_game.c). */
size_t rr_saturn_battery_image(void *out, size_t capacity) {
    if (!out)
        return SATURN_BATTERY_IMAGE_BYTES;
    return capacity < SATURN_BATTERY_IMAGE_BYTES ? 0 : saturn_battery_image(machine, out);
}

/* false: not such a record, or the machine has already run; the match then does not start. */
bool rr_saturn_battery_put(const void *in, size_t size) {
    if (!saturn_battery_put(machine, in, size))
        return false;
    saturn_machine_get_battery(machine, &battery_kept);
    battery_seen = battery_kept;
    own_save_refused = false;
    return true;
}

bool rr_saturn_battery_commit(void) {
    static uint8_t image[SATURN_BATTERY_IMAGE_BYTES];
    wchar_t path[4096];
    unsigned tries = RR_SAVE_TRIES;
    if (own_save_refused || !battery_path_kept || !rr_from_utf8(battery_path_kept, path, sizeof(path) / sizeof(*path)) || !rr_save_replaceable(path, sizeof(image), &tries, NULL))
        return false;
    return rr_save_write_kept(path, image, saturn_battery_image(machine, image), &tries);
}

static const SaturnStateIdentity identity = {SATURN_TITLE_ENGINE_COMMIT, SATURN_TITLE_SOURCE_COMMIT, "retrorecomp-saturn-shell-1"};

bool rr_saturn_state_path(wchar_t *path, size_t capacity) {
    return rr_game_data_file(path, capacity, "states", RR_SATURN_GAME_NAME, RR_SATURN_DISC_SHA, ".rrstate") != 0;   /* non-zero: done */
}

/* The folders above a file of the game's data. */
static bool make_folders(const wchar_t *path) {
    static wchar_t parent[32768];
    if (rr_wide_copy(parent, 32768, path) != 0)
        return false;
    for (wchar_t *p = parent + 3; *p; ++p)
        if (*p == L'\\' || *p == L'/') {
            const wchar_t separator = *p;
            *p = 0;
            if (!rr_mkdir(parent))
                return false;
            *p = separator;
        }
    return true;
}

static bool ports_path(wchar_t *path, size_t capacity) {
    return rr_game_data_file(path, capacity, "ports", RR_SATURN_GAME_NAME, RR_SATURN_DISC_SHA, ".cfg") != 0;
}
int rr_saturn_ports_kept(void) {
    wchar_t path[4096];
    char word[8] = "";
    FILE *file = ports_path(path, sizeof(path) / sizeof(*path)) ? rr_fopen(path, L"rb") : NULL;
    if (!file)
        return -1;
    const bool read = fscanf(file, "ports=%7s", word) == 1;
    fclose(file);
    return read && !strcmp(word, "guns") ? 1 : read && !strcmp(word, "pads") ? 0 : -1;
}
bool rr_saturn_keep_ports(bool chosen) {
    wchar_t path[4096];
    if (!ports_path(path, sizeof(path) / sizeof(*path)) || !make_folders(path))
        return false;
    FILE *file = rr_fopen(path, L"wb");
    if (!file)
        return false;
    const bool written = fprintf(file, "ports=%s\n", chosen ? "guns" : "pads") > 0;
    return fclose(file) == 0 && written;
}

/* F8 writes the whole machine to a new file beside the old one, then puts it in place (as console16_state.c); F9 reads one back, or
 * changes nothing when it is refused. */
bool rr_saturn_state_file(const wchar_t *path, bool load) {
    if (!path || !path[0])
        return false;
    if (load) {
        FILE *file = rr_fopen(path, L"rb");
        if (!file)
            return false;
        const char *reason = NULL;
        SaturnMachineState *state = saturn_machine_read_state_file(machine, &identity, file, &reason);
        fclose(file);
        const bool loaded = state && saturn_machine_load_state(machine, state);
        saturn_machine_free_state(state);
        if (reason)
            fprintf(stderr, "[saturn] quick state refused: %s\n", reason);
        if (loaded)
            audio_count = 0;
        return loaded;
    }
    static wchar_t staged[32768];
    if (!make_folders(path))
        return false;
    swprintf(staged, 32768, L"%ls.%lu.tmp", path, rr_process_id());
    SaturnMachineState *state = saturn_machine_save_state(machine);
    FILE *file = state ? rr_fopen(staged, L"wb") : NULL;
    bool ok = file && saturn_machine_write_state_file(machine, state, &identity, file);
    if (file) {
        ok = ok && rr_flush_file(file);
        ok = fclose(file) == 0 && ok;
    }
    saturn_machine_free_state(state);
    if (ok)
        ok = rr_replace(staged, path);
    if (!ok)
        rr_remove(staged);
    return ok;
}

static uint64_t picture_hash(void) {
    uint64_t hash = 1469598103934665603ull;
    for (int y = 0; y < picture_height; ++y)
        for (int x = 0; x < picture_width; ++x)
            hash = (hash ^ picture[(size_t)y * RR_SATURN_PITCH + x]) * 1099511628211ull;
    return hash;
}

/* A hidden test run of the converter's checks only (RETRORECOMP_HOST_TEST_FRAMES and RR_SATURN_TEST_CHECK=<file.ppm>), after the
 * kit's last frame: the picture as a PPM, then F8 through the real state file, 30 frames, F9 and the same 30 frames, which must give
 * the same picture. One line on the error output says what it found. With RR_SATURN_TEST_RESUME too, nothing is kept: a new process takes up
 * the state an earlier one left, and plays the same 30 frames. */
static void test_check(void) {
    const char *picture_file = getenv("RR_SATURN_TEST_CHECK");
    if (!picture_file || !getenv("RETRORECOMP_HOST_TEST_FRAMES"))
        return;
    FILE *ppm = fopen(picture_file, "wb");
    if (ppm) {
        fprintf(ppm, "P6\n%d %d\n255\n", picture_width, picture_height);
        for (int y = 0; y < picture_height; ++y)
            for (int x = 0; x < picture_width; ++x) {
                const uint32_t p = picture[(size_t)y * RR_SATURN_PITCH + x];
                const uint8_t rgb3[3] = {(uint8_t)(p >> 16), (uint8_t)(p >> 8), (uint8_t)p};
                fwrite(rgb3, 1, 3, ppm);
            }
        fclose(ppm);
    }
    wchar_t path[4096];
    const bool resumed = getenv("RR_SATURN_TEST_RESUME") != NULL;
    const bool saved = rr_saturn_state_path(path, sizeof(path) / sizeof(*path)) && (resumed || rr_saturn_state_file(path, false));
    uint64_t first = 0, again = 0;
    for (int i = 0; saved && !resumed && i < 30; ++i)
        rr_saturn_frame(0, 0);
    first = picture_hash();
    const bool loaded = saved && rr_saturn_state_file(path, true);
    for (int i = 0; loaded && i < 30; ++i)
        rr_saturn_frame(0, 0);
    again = picture_hash();
    fprintf(stderr, "{\"saturn_check\":1,\"picture\":\"%dx%d\",\"saved\":%d,\"loaded\":%d,\"same_after_load\":%d,\"after\":\"%016llx\"}\n", picture_width,
            picture_height, saved, loaded, loaded && (resumed || first == again), (unsigned long long)again);
}

int saturn_external_host(SaturnMachine *handed, const char *battery_path) {
    machine = handed;
    rr_saturn_handed_over = true;
    if (rr_saturn_session_battery && rr_saturn_session_battery[0]) {
        /* The engine's runner stops on a file it cannot read. A guest needs none: the host's record comes before the first frame. */
        battery_path = rr_saturn_session_battery;
        own_save_refused = !saturn_battery_read(battery_path, machine);
        if (!getenv("RETRORECOMP_HOST_TEST_FRAMES"))
            saturn_battery_seed_host_clock(machine);       /* a clock that file does not say set: as the runner does (saturn_game.c) */
    }
    saturn_machine_set_audio_sink(machine, audio_sink, NULL);
    power_on = saturn_machine_save_state(machine);
    battery_file = battery_path_kept = battery_path && battery_path[0] ? battery_path : NULL;
    saturn_machine_get_battery(machine, &battery_kept);
    battery_seen = battery_kept;
    const char *session = getenv(RRHK_SESSION_ENV);
    if (session && session[0])
        saves_allowed = false;                             /* a match that fails before its setup never tells the machine so */
    const int code = rr_saturn_sdl_main(SATURNLLR_TITLE_NAME);
    battery_file = NULL;                                   /* the last write is below, after the checks of a test run */
    test_check();
    if (battery_path && saves_allowed && !saturn_battery_write(battery_path, machine))
        fprintf(stderr, "The Saturn battery could not be written to %s\n", battery_path);
    saturn_machine_free_state(power_on);
    power_on = NULL;
    return rr_saturn_save_stopped ? 2 : code;
}
