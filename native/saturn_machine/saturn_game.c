/* The Sega Saturn game's entry point (private branch). It gives the engine's runner the BIOS, the disc and the battery file, and asks
 * for the player shell (saturn_host.c) unless the converter's checks run it headless (`--headless`, the runner's own options after it).
 * The BIOS and the disc sit beside the game for now: `saturn-bios.bin` and `disc/disc.cue` (or `--bios`, `--disc`). */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "saturn_host.h"

int saturn_runner_main(int argc, char **argv);

static void beside(char *out, size_t capacity, const char *exe, const char *name) {
    const char *slash = strrchr(exe, '\\');
    const char *other = strrchr(exe, '/');
    if (!slash || (other && other > slash))
        slash = other;
    const size_t folder = slash ? (size_t)(slash - exe + 1) : 0;
    snprintf(out, capacity, "%.*s%s", (int)folder, exe, name);
}

int main(int argc, char **argv) {
    if (argc > 1 && strcmp(argv[1], "--headless") == 0) {
        argv[1] = argv[0];
        return saturn_runner_main(argc - 1, argv + 1);
    }
    static char bios[4096], disc[4096], battery[4096];
    beside(bios, sizeof(bios), argv[0], "saturn-bios.bin");
    beside(disc, sizeof(disc), argv[0], "disc/disc.cue");
    beside(battery, sizeof(battery), argv[0], "saturn-backup.sav");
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
