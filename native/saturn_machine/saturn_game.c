/* The Sega Saturn game's entry point. It gives the engine's runner the BIOS, the disc and the battery file, and asks
 * for the player shell (saturn_host.c) unless the converter's checks run it headless (`--headless`, the runner's own options after it).
 * The player's own BIOS and the copy of the disc sit in the game's data folder beside it, `datas/saturn/<disc>/bios.bin` and
 * `datas/saturn/<disc>/disc/disc.cue` (or `--bios`, `--disc`); the battery memory is `datas/saves/<game>-<disc>.sav`. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "platform_io.h"
#include "saturn_game_config.h"
#include "saturn_host.h"

int saturn_runner_main(int argc, char **argv);

/* `datas/saturn/<the disc's first 12 digits>/<name>` beside the executable, in UTF-8 for the runner. */
static bool game_file(char *out, size_t capacity, const char *name) {
    wchar_t path[4096], tail[512];
    char ascii[512];
    if (!rr_executable_directory(path, 4096))
        return false;
    snprintf(ascii, sizeof(ascii), RR_SLASH "datas" RR_SLASH "saturn" RR_SLASH "%.12s" RR_SLASH "%s", RR_SATURN_DISC_SHA, name);
    return rr_from_utf8(ascii, tail, 512) && rr_wide_append(path, 4096, tail) == 0 && rr_to_utf8(path, out, capacity);
}

/* The folders above a file (the battery's `datas/saves`, written at exit). */
static void make_parents(const wchar_t *path) {
    wchar_t parent[4096];
    if (rr_wide_copy(parent, 4096, path) != 0)
        return;
    for (wchar_t *p = parent + 3; *p; ++p)
        if (*p == L'\\' || *p == L'/') {
            const wchar_t separator = *p;
            *p = 0;
            rr_mkdir(parent);
            *p = separator;
        }
}

int main(int argc, char **argv) {
    rr_saturn_bands_start();
    if (argc > 1 && strcmp(argv[1], "--headless") == 0) {
        argv[1] = argv[0];
        return saturn_runner_main(argc - 1, argv + 1);
    }
    static char bios[4096], disc[4096], battery[4096];
    wchar_t save[4096];
    game_file(bios, sizeof(bios), "bios.bin");
    game_file(disc, sizeof(disc), "disc" RR_SLASH "disc.cue");
    if (rr_game_data_file(save, 4096, "saves", RR_SATURN_GAME_NAME, RR_SATURN_DISC_SHA, ".sav")) {
        make_parents(save);
        rr_to_utf8(save, battery, sizeof(battery));
    }
    for (int i = 1; i + 1 < argc; i += 2) {
        if (strcmp(argv[i], "--bios") == 0)
            snprintf(bios, sizeof(bios), "%s", argv[i + 1]);
        else if (strcmp(argv[i], "--disc") == 0)
            snprintf(disc, sizeof(disc), "%s", argv[i + 1]);
        else if (strcmp(argv[i], "--battery") == 0)
            snprintf(battery, sizeof(battery), "%s", argv[i + 1]);
    }
    char *runner[] = {argv[0], bios, "--frames", "1", "--disc", disc, "--battery", battery, NULL};
    rr_saturn_host_mode = true;
    return saturn_runner_main(8, runner);
}
