/* A save file a game cannot use, set aside under another name (save_set_aside.h). Original RetroRecomp code: MIT. */
#include "platform_io.h"

#include "save_set_aside.h"

bool rr_save_set_aside(const wchar_t *file)
{
    wchar_t aside[32768 + 16];
    for (unsigned n = 1; n <= 99; n++) {
        if (swprintf(aside, 32768 + 16, L"%ls.unusable-%u", file, n) < 0) return false;
        if (rr_exists(aside)) continue;          /* taken, even by a file or a folder that cannot be opened */
        return rr_replace(file, aside) != 0;
    }
    return false;
}
