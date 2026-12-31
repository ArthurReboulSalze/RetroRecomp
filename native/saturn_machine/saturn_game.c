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
#include "runtime_i18n.h"
#include "saturn_game_config.h"
#include "saturn_host.h"
#include "save_read.h"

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

/* The save is why the game did not start: a match stopped on it, or the engine's runner, which reads it last, after the BIOS and the disc, never
   handed the machine over. In the player's language (the kit, which sets it, may not have started), with the file to move: never touched here. */
static const char *save_fault(const char *battery) {
    static char said[4096 + 512];
    wchar_t path[32768], language[12];
    if (!rr_saturn_save_stopped && (rr_saturn_handed_over || rr_saturn_media_fault() || !rr_from_utf8(battery, path, 4096) || !rr_exists(path)))
        return NULL;
    if (rr_executable_directory(path, 32768) && !rr_wide_append(path, 32768, RR_SLASH_W L"datas" RR_SLASH_W L"Retro-Recomp.ini")) {
        rr_ini_get(L"Interface", L"language", L"en", language, 12, path);
        rr_language_set(rr_language_from_wide(language));
    }
    snprintf(said, sizeof(said), "%s\n%s", rr_saturn_save_sentence(), battery);
    return said;
}

/* A backup, a synchronisation or an antivirus may hold the save for a moment, and the runner reads it once: it is given the two seconds of every machine
   (save_read.h) before the runner starts. Still held then, it stops the start as before (save_fault), and is not touched. */
static void wait_for_save(const char *battery) {
    wchar_t path[4096];
    unsigned tries = RR_SAVE_TRIES;
    uint8_t *data;
    size_t size;
    if (!rr_from_utf8(battery, path, 4096))
        return;
    rr_save_read(path, 1u << 20, &tries, &data, &size);
    free(data);
}

/* The options of the engine's runner this game always has, a check's run included: the second SH-2's own copy of some words (saturn_words.py). */
static int own_words(char **runner) {
#ifdef RR_SATURN_OWN_WORDS
    static char *const asked[] = {"--own-words", RR_SATURN_OWN_WORDS};
    for (int i = 0; i < 3; ++i)
        runner[i] = asked[i];
    return 3;
#else
    (void)runner;
    return 0;
#endif
}

int main(int argc, char **argv) {
    rr_saturn_bands_start();
    if (argc > 1 && strcmp(argv[1], "--headless") == 0) {
        argv[1] = argv[0];
        for (int i = 2; i < argc; ++i)
            if (strcmp(argv[i], "--fine-picture") == 0)
                rr_saturn_fine_threads();
        char **runner = calloc((size_t)argc + 4, sizeof(*runner));
        if (!runner)
            return 2;
        memcpy(runner, argv + 1, (size_t)(argc - 1) * sizeof(*runner));
        return saturn_runner_main(argc - 1 + own_words(runner + argc - 1), runner);     /* the runner keeps them to its end, and the program's */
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
    char *runner[13] = {argv[0], bios, "--frames", "1", "--disc", disc};
    int given = 6;
    const char *session = getenv(RRHK_SESSION_ENV);
    if (session && session[0]) {
        rr_saturn_session_battery = battery;
    } else {
        runner[given++] = "--battery";
        runner[given++] = battery;
    }
    /* A console whose clock was never set (no save file, or one whose clock neither the BIOS nor a game has set) starts at this PC's date and
       time; a clock that was set is the save's. The converter's checks (`--headless` here, or a run of so many hidden frames) keep the engine's fixed
       date: their pictures and sound must come out the same every time. `play --headless` of the command line is a player's game: the PC's date. In a match the host's record replaces this one before the first frame. */
    if (!getenv("RETRORECOMP_HOST_TEST_FRAMES"))
        runner[given++] = "--host-clock";
    given += own_words(runner + given);
    wait_for_save(battery);
    rr_saturn_host_mode = true;
    const int result = saturn_runner_main(given, runner);
    if (result && argc == 1) {
        const char *fault = rr_saturn_media_fault() ? rr_saturn_media_fault() : save_fault(battery);
        const char *said = fault ? fault : "Unable to start this Sega Saturn game.";
        fprintf(stderr, "%s\n", said);
        if (!getenv("RETRORECOMP_HOST_TEST_FRAMES"))           /* the converter's check of the game shows nothing and waits for no one */
            SDL_ShowSimpleMessageBox(SDL_MESSAGEBOX_ERROR, RR_SATURN_GAME_NAME, said, NULL);
    }
    return result;
}
