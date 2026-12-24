/* The folder whose `datas` a game uses (bundles, « Coffret »: retrorecomp/bundle_format.py, docs/BUNDLES.md). MIT, Retro-Recomp.
 *
 * A bundle's launcher starts a stored game with RETRO_RECOMP_HOME = the bundle's own folder, so the game keeps its settings,
 * custom settings, quick states and save slots in that folder's `datas`: the same files as the same game converted alone and
 * placed beside the bundle. Anything but an absolute path to an existing folder is ignored, and so is the variable in a
 * hidden-window test run (RETRORECOMP_HOST_TEST_FRAMES): a conversion's runs never read a player's datas. Without it, the
 * executable's own folder, as before.
 *
 * A header of the host kit (hostkit.HEADERS: staged with the kit into every kit build; host role, owner every machine): the kit's
 * settings path, game_options.h and the players of the machines whose profile says `bundle_home` include it. `platform_io.h`, a
 * game input of every machine on the shell, stays as it is, so no machine's game stamp moves for this (review B1). */
#ifndef RRHK_HOME_H
#define RRHK_HOME_H
#include <stdlib.h>
#include <string.h>
#include <wchar.h>
#include "platform_io.h"
#ifndef _WIN32
#include <sys/stat.h>
#endif

static inline int rr_home_test_run(void) {
    const char *frames = getenv("RETRORECOMP_HOST_TEST_FRAMES");
    return frames && frames[0];
}

/* The folder (no separator at its end, but a root keeps its own: "E:\", "/"); 0 when there is none. */
static inline int rr_home_directory(wchar_t *out, size_t cap) {
    if (!rr_home_test_run()) {
#ifdef _WIN32
        DWORD n = GetEnvironmentVariableW(L"RETRO_RECOMP_HOME", out, (DWORD)cap);
        if (n && n < cap && ((out[0] && out[1] == L':' && out[2] == L'\\') || (out[0] == L'\\' && out[1] == L'\\'))) {
            DWORD a = GetFileAttributesW(out);
            if (a != INVALID_FILE_ATTRIBUTES && (a & FILE_ATTRIBUTE_DIRECTORY)) {
                while (n > 3 && out[n - 1] == L'\\') out[--n] = 0;
                return 1;
            }
        }
#else
        const char *home = getenv("RETRO_RECOMP_HOME");
        struct stat st;          /* a folder, not a file of that name (review M7) */
        if (home && home[0] == '/' && stat(home, &st) == 0 && S_ISDIR(st.st_mode) && rr_from_utf8(home, out, cap)) {
            size_t n = wcslen(out);
            while (n > 1 && out[n - 1] == L'/') out[--n] = 0;
            return 1;
        }
#endif
    }
    return rr_executable_directory(out, cap);
}

/* rr_home_directory in UTF-8 ending with a separator, as SDL_GetBasePath gives the executable's folder: for the players that
 * build their data paths in UTF-8 (SG-1000, ColecoVision). 0 when there is none or it does not fit in `cap`. */
static inline int rr_home_base_utf8(char *out, size_t cap) {
    static wchar_t wide[32768];
    if (!cap || !rr_home_directory(wide, 32768) || !rr_to_utf8(wide, out, cap)) return 0;
    size_t n = strlen(out);
    if (n + 2 > cap) return 0;
    if (!n || out[n - 1] != RR_SLASH[0]) { out[n] = RR_SLASH[0]; out[n + 1] = 0; }
    return 1;
}
#endif
