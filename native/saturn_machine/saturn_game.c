/* The Sega Saturn game's entry point. It gives the engine's runner the BIOS, the disc and the battery file, and asks
 * for the player shell (saturn_host.c) unless the converter's checks run it headless (`--headless`, the runner's own options after it).
 * The player's own BIOS and disc are in the executable (saturn_disc.c), unless `--bios` or `--disc` names a file; the battery memory is
 * `datas/saves/<game>-<disc>.sav`. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <SDL.h>

#include "hostkit/hostkit_session.h"
#include "platform_io.h"
#include "saturn_game_config.h"
#include "saturn_host.h"

int saturn_runner_main(int argc, char **argv);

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
        for (int i = 2; i < argc; ++i)
            if (strcmp(argv[i], "--fine-picture") == 0)
                rr_saturn_fine_threads();
        return saturn_runner_main(argc - 1, argv + 1);
    }
    static char bios[4096] = RR_SATURN_HELD, disc[4096] = RR_SATURN_HELD, battery[4096];
    wchar_t save[4096];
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
        else if (strcmp(argv[i], "--gfx") == 0 && !rr_saturn_gfx_assign(argv[i + 1]))
            fprintf(stderr, "[saturn] --gfx %s: no such option or value\n", argv[i + 1]);
    }
    char *runner[10] = {argv[0], bios, "--frames", "1", "--disc", disc};
    int given = 6;
    const char *session = getenv(RRHK_SESSION_ENV);
    if (session && session[0]) {
        rr_saturn_session_battery = battery;
    } else {
        runner[given++] = "--battery";
        runner[given++] = battery;
    }
    /* A console whose clock was never set (no save file, or one whose clock neither the BIOS nor a game has set) starts at this PC's date and
       time; a clock that was set is the save's. The converter's checks, hidden or headless, keep the engine's fixed date: their pictures and sound
       must come out the same every time. In a match the host's record replaces this one before the first frame. */
    if (!getenv("RETRORECOMP_HOST_TEST_FRAMES"))
        runner[given++] = "--host-clock";
    rr_saturn_host_mode = true;
    const int result = saturn_runner_main(given, runner);
    if (result && argc == 1) {
        const char *fault = rr_saturn_media_fault();
        const char *said = fault ? fault : "Unable to start this Sega Saturn game.";
        fprintf(stderr, "%s\n", said);
        if (!getenv("RETRORECOMP_HOST_TEST_FRAMES"))           /* the converter's check of the game shows nothing and waits for no one */
            SDL_ShowSimpleMessageBox(SDL_MESSAGEBOX_ERROR, RR_SATURN_GAME_NAME, said, NULL);
    }
    return result;
}
