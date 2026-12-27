/* Checks of the arcade player's saves (arcade_saves.c over cart_save.c) with a stand-in board of two pieces (tools/arcade_saves_selftest.py): a first run, a reload,
 * the quiet time, a session's bytes, a guest, the host's write back with its backup, a damaged file, a file with other pieces. The scratch folder is the argument.
 * MIT, Retro-Recomp. */
#include "platform_io.h"
#include <stdlib.h>
#include <string.h>
#include "arcade_core.h"
#include "arcade_saves.h"

static int passed, failed;
static void check(bool ok, const char *what) { if (ok) passed++; else { failed++; printf("FAILED: %s\n", what); } }

static uint8_t eeprom[128], battery[4096];
static void eeprom_get(uint8_t *out) { memcpy(out, eeprom, sizeof eeprom); }
static void eeprom_put(const uint8_t *in) { memcpy(eeprom, in, sizeof eeprom); }
static void battery_get(uint8_t *out) { memcpy(out, battery, sizeof battery); }
static void battery_put(const uint8_t *in) { memcpy(battery, in, sizeof battery); }
static ArcadeBoard board;
const ArcadeBoard *arcade_machine(void) { return &board; }

static void power_on(void) { memset(eeprom, 0xff, sizeof eeprom); memset(battery, 0, sizeof battery); }
static wchar_t path[1024], other[1100];
static const wchar_t *with(const wchar_t *tail) { swprintf(other, 1100, L"%ls%ls", path, tail); return other; }
static bool exists(const wchar_t *name) { FILE *f = rr_fopen(name, L"rb"); if (f) fclose(f); return f != NULL; }
static int byte_at(const wchar_t *name, long at)
{
    FILE *f = rr_fopen(name, L"rb");
    if (!f) return -1;
    const int value = fseek(f, at, SEEK_SET) ? -1 : fgetc(f);
    fclose(f);
    return value;
}
enum { DIRECTORY = 2 * 28, EEPROM_AT = 112 + DIRECTORY, BATTERY_AT = EEPROM_AT + 128 };

int main(int argc, char **argv)
{
    if (argc < 2) return 2;
    if (!rr_from_utf8(argv[1], path, 1024 - 16) || rr_wide_append(path, 1024, L"/set.rrsram")) return 2;
    board.saves[0] = (ArcadeSave){"eeprom", "ER5911 EEPROM", sizeof eeprom, eeprom_get, eeprom_put, NULL};
    board.saves[1] = (ArcadeSave){"backup1", "battery RAM", sizeof battery, battery_get, battery_put, NULL};

    check(arcade_saves_begin(path) && !arcade_saves_session(NULL, 0) && arcade_saves_close() && !exists(path), "a set that keeps nothing has no file");
    board.save_count = 2;
    power_on();
    check(arcade_saves_begin(path) && !arcade_saves_notice() && eeprom[0] == 0xff, "a first run keeps the board's own contents");
    for (uint64_t now = 0; now < 5000; now += 100) arcade_saves_frame(now);
    check(!exists(path), "nothing changed, nothing is written");
    eeprom[3] = 7; battery[4095] = 9;
    for (uint64_t now = 5000; now < 6500; now += 100) arcade_saves_frame(now);
    check(!exists(path), "a change waits for two quiet seconds");
    for (uint64_t now = 6500; now < 9000; now += 100) arcade_saves_frame(now);
    check(byte_at(path, EEPROM_AT + 3) == 7 && byte_at(path, BATTERY_AT + 4095) == 9, "then both pieces are written");
    for (uint64_t now = 9000; now < 20000; now += 100) { battery[0]++; arcade_saves_frame(now); }
    check(byte_at(path, BATTERY_AT) == 0, "a memory that never rests is not written after two seconds");
    int writes = 0, content = 0;
    for (uint64_t now = 20000; now < 200000; now += 100) {
        battery[0] = (uint8_t)(now / 100 % 251 + 1);
        arcade_saves_frame(now);
        const int there = byte_at(path, BATTERY_AT);
        if (there != content) { content = there; writes++; }
    }
    check(writes == 3, "but once a minute");
    arcade_saves_side_effects(false);
    for (uint64_t now = 200000; now < 400000; now += 100) { battery[0] ^= 0xff; arcade_saves_frame(now); }
    check(byte_at(path, BATTERY_AT) == content, "never while a session holds the writes");
    arcade_saves_side_effects(true);
    battery[0] = 0x5a;
    const uint8_t last = battery[0];
    check(arcade_saves_close() && byte_at(path, BATTERY_AT) == last, "and at the close");

    power_on();
    check(arcade_saves_begin(path) && eeprom[3] == 7 && battery[4095] == 9 && battery[0] == last, "a second run finds them");
    const size_t size = arcade_saves_session(NULL, 0);
    uint8_t *match = malloc(size);
    check(size == DIRECTORY + 128 + 4096 && match && arcade_saves_session(match, size) == size && !arcade_saves_session(match, size - 1), "a session's image");
    match[DIRECTORY + 3] = 21;                                  /* the host's EEPROM differs */
    arcade_saves_side_effects(false);
    check(arcade_saves_session_put(match, size) && eeprom[3] == 21, "the host's bytes are played on");
    match[0] = 'x';
    check(!arcade_saves_session_put(match, size) && !arcade_saves_session_put(match, size - 1) && eeprom[3] == 21, "another set's bytes are refused");
    for (uint64_t now = 30000; now < 40000; now += 100) arcade_saves_frame(now);
    check(arcade_saves_close() && byte_at(path, EEPROM_AT + 3) == 7, "a guest's file is left as it was");

    power_on();
    check(arcade_saves_begin(path), "the host's next match");
    arcade_saves_side_effects(false);
    eeprom[3] = 33;
    check(arcade_saves_commit() && byte_at(path, EEPROM_AT + 3) == 33, "the host writes its save back once");
    check(byte_at(with(L".bak"), EEPROM_AT + 3) == 7, "and keeps the one before");
    check(arcade_saves_close(), "the end of the match");

    board.saves[1].id = "backup2";
    power_on();
    check(!arcade_saves_begin(path) && arcade_saves_notice() == 2 && battery[4095] == 0 && eeprom[3] == 0xff, "a file with other pieces is not used");
    eeprom[3] = 1;
    for (uint64_t now = 0; now < 5000; now += 100) arcade_saves_frame(now);
    check(arcade_saves_close() && byte_at(path, EEPROM_AT + 3) == 33, "nor written over");
    board.saves[1].id = "backup1";

    wchar_t folder[1024];                                                   /* cannot be read, as a file another program holds: left alone, and the player told */
    rr_wide_copy(folder, 1024, path);
    rr_wide_append(folder, 1024, L".folder");
    rr_mkdir(folder);
    power_on();
    check(!arcade_saves_begin(folder) && arcade_saves_notice() == 3 && eeprom[3] == 0xff && arcade_saves_close() && rr_exists(folder), "a file that cannot be read is left alone");

    FILE *f = rr_fopen(path, L"r+b");
    if (f) { fseek(f, EEPROM_AT, SEEK_SET); fputc(0, f); fclose(f); }
    power_on();
    check(arcade_saves_begin(path) && arcade_saves_notice() == 1 && eeprom[3] == 0xff && !exists(path) && exists(with(L".unusable-1")), "a damaged file is set aside whole");
    check(arcade_saves_close() && !exists(path), "and an unchanged memory writes none");
    board.saves[0].id = "a name that does not fit in the file";
    check(!arcade_saves_begin(path) && !arcade_saves_session(NULL, 0) && arcade_saves_close(), "a table that cannot be held turns saving off");
    free(match);
    printf("{\"passed\": %d, \"failed\": %d}\n", passed, failed);
    return failed != 0;
}
