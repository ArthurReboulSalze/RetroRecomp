/* The clock and the gain table of the CD-i machine (Retro-Recomp's own code, MIT; cdi_machine.h). */
#include "cdi_machine.h"
#include "os.h"

/* The engine opens a file for its own NVRAM and memory dumps only, which a game never asks for. */
FILE *os_fopen(const char *path, const char *mode) { return fopen(path, mode); }

int rr_cdi_play(int field, int *x, int *y, int *buttons) {
    static const struct { int field, x, y, buttons; } step[3] = {{300, 572, 320, 0}, {310, 572, 320, 1}, {320, 572, 320, 0}};
    for (int i = 0; i < 3; i++)
        if (step[i].field == field) {
            *x = step[i].x;
            *y = step[i].y;
            *buttons = step[i].buttons;
            return 1;
        }
    return 0;
}

static int64_t days_from_civil(int64_t y, int m, int d) {
    y -= m <= 2;
    const int64_t era = (y >= 0 ? y : y - 399) / 400;
    const int64_t yoe = y - era * 400;
    const int64_t doy = (153 * (m + (m > 2 ? -3 : 9)) + 2) / 5 + d - 1;
    return era * 146097 + yoe * 365 + yoe / 4 - yoe / 100 + doy - 719468;
}

int64_t rr_cdi_seconds(int year, int month, int day, int hour, int minute, int second) {
    return days_from_civil(year, month, day) * 86400 + hour * 3600 + minute * 60 + second;
}

void rr_cdi_civil(int64_t seconds, int out[7]) {
    const int64_t day = seconds >= 0 ? seconds / 86400 : -((86399 - seconds) / 86400);
    const int rest = (int)(seconds - day * 86400);
    const int64_t z = day + 719468, era = (z >= 0 ? z : z - 146096) / 146097, doe = z - era * 146097;
    const int64_t yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365, doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    const int mp = (int)((5 * doy + 2) / 153), month = mp < 10 ? mp + 3 : mp - 9;
    const int64_t year = yoe + era * 400 + (month <= 2);
    out[0] = rest % 60;
    out[1] = rest / 60 % 60;
    out[2] = rest / 3600;
    out[3] = (int)(((day + 4) % 7 + 7) % 7) + 1;      /* 1970-01-01 was a Thursday; 1 is Sunday */
    out[4] = (int)(doy - (153 * mp + 2) / 5 + 1);
    out[5] = month;
    out[6] = (int)((year % 100 + 100) % 100);
}

const uint16_t rr_cdi_gain[128] = {
    32768, 29205, 26029, 23198, 20675, 18427, 16423, 14637, 13045, 11627, 10362, 9235, 8231, 7336, 6538, 5827,
    5193, 4629, 4125, 3677, 3277, 2920, 2603, 2320, 2068, 1843, 1642, 1464, 1305, 1163, 1036, 924,
    823, 734, 654, 583, 519, 463, 413, 368, 328, 292, 260, 232, 207, 184, 164, 146,
    130, 116, 104, 92, 82, 73, 65, 58, 52, 46, 41, 37, 33, 29, 26, 23,
    21, 18, 16, 15, 13, 12, 10, 9, 8, 7, 7, 6, 5, 5, 4, 4,
    3, 3, 3, 2, 2, 2, 2, 1, 1, 1, 1, 1, 1, 1, 1, 1,
    1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
};
