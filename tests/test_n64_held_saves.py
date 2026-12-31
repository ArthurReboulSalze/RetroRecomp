"""The Nintendo 64's save file when another program holds it, or when it has another size (native/n64_machine/n64_player.c): never written over.

The player's own functions are taken from its source as they stand and run on the core's save memory (its real size and layout: the EEPROM, the four
controller paks, the SRAM and the Flash, one file), around a stand-in for the core. No ROM, no engine, no window. The kit's side (the notice, a
match's guest) is tools/n64_sticks_selftest.py's and tools/hostkit_padkeys'.
"""
import unittest

from tests import test_held_saves as held
from tools.n64_saves_check import KINDS, SIZE

ENGINE = r'''
#define PATH_CAP 2048
typedef struct RrN64Session RrN64Session;
static RrN64Session *session;
static char save_path[PATH_CAP];
static uint64_t save_hash;
static RrSaveHold saves_hold;
static bool saves_allowed = true;
static uint8_t memory[SAVE_BYTES];
static uint8_t *rr_n64_save_memory(RrN64Session *s, size_t *size) { (void)s; *size = sizeof memory; return memory; }
'''

MAIN = r'''
static char file[1100], backup[1200], aside[1200];
static uint8_t image[SAVE_BYTES + 64], got[SAVE_BYTES + 128];
/* The file is `size` bytes of `text` in every kind of save, over the erased value. */
static void fill(uint8_t *data, char text) {
    memset(data, 0xFF, SAVE_BYTES);
    for (unsigned k = 0; k < KINDS; k++) { data[kinds[k][0]] = (uint8_t)text; data[kinds[k][0] + kinds[k][1] - 1] = (uint8_t)text; }
}
static void write_file(char text, size_t size) {
    FILE *f = fopen(file, "wb");
    memset(image, 0x55, sizeof image);
    fill(image, text);
    fwrite(image, 1, size, f);
    fclose(f);
}
static bool file_is(const char *path, char text, size_t size) {
    FILE *f = fopen(path, "rb");
    const size_t n = f ? fread(got, 1, sizeof got, f) : 0;
    if (f) fclose(f);
    memset(image, 0x55, sizeof image);
    fill(image, text);
    return f && n == size && !memcmp(got, image, size);
}
static bool memory_is(char text) { fill(image, text); return !memcmp(memory, image, SAVE_BYTES); }
/* A new run: the core's blank memory, and the file as it is found. */
static void start(void) {
    memset(memory, 0xFF, sizeof memory);
    snprintf(save_path, sizeof save_path, "%s", file);
    saves_hold = (RrSaveHold){0};
    saves_allowed = true;
    saves_load();
}
static void game_saves(char text) { fill(memory, text); saves_store(); }
#ifdef _WIN32
static DWORD WINAPI lets_go(void *path) { Sleep(600); let_go((const char *)path); return 0; }
#endif

int main(int argc, char **argv) {
    if (argc < 2) return 2;
    snprintf(file, sizeof file, "%s/saves.bin", argv[1]);
    snprintf(backup, sizeof backup, "%s.bak", file);
    snprintf(aside, sizeof aside, "%s.unusable-1", file);
    if (!can_hold(file)) { printf("SKIP\n"); return 0; }

    /* no file: a new save, and the next run reads it; a game that saves nothing writes nothing */
    start();
    CHECK(!saves_hold.held && !saves_hold.refused);
    saves_store();
    CHECK(!there(file));
    game_saves('m');
    CHECK(file_is(file, 'm', SAVE_BYTES));
    start();
    CHECK(memory_is('m') && !saves_hold.refused);

    /* held at the start: blank memory, told once, then once for each save not kept; the file stays, whatever becomes of it since */
    hold(file);
    start();
    let_go(file);
    CHECK(!memory_is('m') && saves_hold.held && saves_hold.refused == 1);
    saves_store();
    CHECK(saves_hold.refused == 1);
    game_saves('l');
    CHECK(file_is(file, 'm', SAVE_BYTES) && saves_hold.refused == 2);
    saves_store();                               /* the same save, two seconds later */
    CHECK(file_is(file, 'm', SAVE_BYTES) && saves_hold.refused == 2);
    CHECK(!saves_commit());                      /* the host of a match that began without its save */
    CHECK(file_is(file, 'm', SAVE_BYTES) && !there(backup));
#ifdef _WIN32
    /* let go while the start still tries: read as ever */
    hold(file);
    HANDLE other = CreateThread(NULL, 0, lets_go, file, 0, NULL);
    start();
    WaitForSingleObject(other, INFINITE);
    CloseHandle(other);
    CHECK(memory_is('m') && !saves_hold.held && !saves_hold.refused);
    game_saves('n');
    CHECK(file_is(file, 'n', SAVE_BYTES));
    game_saves('m');
#endif

    /* another size, larger, smaller or empty: set aside whole, and the game saves again, by itself and at a match's end */
    const size_t sizes[] = {SAVE_BYTES + 64, SAVE_BYTES + 1, SAVE_BYTES - 1, 0};
    for (unsigned n = 0; n < sizeof sizes / sizeof sizes[0]; n++) {
        write_file('o', sizes[n]);
        start();
        CHECK(!memory_is('o') && !saves_hold.held && !saves_hold.refused && saves_hold.aside);
        CHECK(file_is(aside, 'o', sizes[n]) && !there(file));
        saves_store();
        CHECK(!there(file));                     /* a game that saves nothing writes nothing */
        game_saves('l');
        CHECK(file_is(file, 'l', SAVE_BYTES));
        fill(memory, 'k');
        CHECK(saves_commit() && file_is(file, 'k', SAVE_BYTES) && file_is(backup, 'l', SAVE_BYTES));
        start();
        CHECK(memory_is('k') && !saves_hold.aside && file_is(aside, 'o', sizes[n]));
        remove(aside); remove(backup); remove(file);
    }
    /* one that cannot be set aside, a program reading it (half of a newer save, being copied there): left alone, and the player is told */
    write_file('o', SAVE_BYTES - 1);
    keep_in_place(file);
    start();
    free_place(file);
    CHECK(saves_hold.held && saves_hold.refused == 1 && !saves_hold.aside);
    game_saves('l');
    CHECK(file_is(file, 'o', SAVE_BYTES - 1) && !there(aside) && saves_hold.refused == 2);

    /* a save that cannot be written (a folder where it is staged): known, the file as it was, written at a later look */
    write_file('h', SAVE_BYTES);
    start();
    char staged[1200];
    wchar_t folder[1200];
    snprintf(staged, sizeof staged, "%s.tmp", file);
    rr_from_utf8(staged, folder, 1200);
    CHECK(!saves_hold.failed);
    rr_mkdir(folder);
    game_saves('f');
    CHECK(file_is(file, 'h', SAVE_BYTES) && saves_hold.failed);
    drop_folder(staged);
    saves_store();
    CHECK(file_is(file, 'f', SAVE_BYTES) && !saves_hold.failed);

    /* a match's end, on the host: the save written back, the one before kept; nothing before that */
    write_file('h', SAVE_BYTES);
    start();
    saves_allowed = false;
    game_saves('w');
    CHECK(file_is(file, 'h', SAVE_BYTES));
    CHECK(saves_commit());
    CHECK(file_is(file, 'w', SAVE_BYTES) && file_is(backup, 'h', SAVE_BYTES));
    /* only read by another program when the match ends: the save stays, and so does the .bak, until the new one has its place */
    fill(memory, 'y');
    keep_in_place(file);
    CHECK(!saves_commit());
    free_place(file);
    CHECK(file_is(file, 'w', SAVE_BYTES) && file_is(backup, 'h', SAVE_BYTES));
    CHECK(saves_commit() && file_is(file, 'y', SAVE_BYTES) && file_is(backup, 'w', SAVE_BYTES));
    fill(memory, 'w');
    CHECK(saves_commit());
    remove(backup);
    /* held at that moment: not replaced, nor after, in what is left of the run */
    fill(memory, 'x');
    hold(file);
    CHECK(!saves_commit());
    let_go(file);
    saves_allowed = true;
    saves_store();
    CHECK(file_is(file, 'w', SAVE_BYTES) && !there(backup));
    /* it became another one during the match, larger or cut: not replaced, and no part of it taken for a copy */
    for (unsigned n = 0; n < sizeof sizes / sizeof sizes[0]; n++) {
        write_file('h', SAVE_BYTES);
        start();
        write_file('o', sizes[n]);
        fill(memory, 'x');
        CHECK(!saves_commit());
        saves_store();
        CHECK(file_is(file, 'o', sizes[n]) && !there(backup));
    }
    /* no file at the end: written, with nothing to keep */
    start();
    remove(file);
    snprintf(save_path, sizeof save_path, "%s", file);
    fill(memory, 'x');
    CHECK(saves_commit());
    CHECK(file_is(file, 'x', SAVE_BYTES) && !there(backup));
    printf("%s\n", failures ? "FAILED" : "PASSED");
    return failures != 0;
}
'''

FUNCTIONS = ('open_utf8', 'read_file', 'fnv', 'saves_take', 'saves_load', 'write_whole', 'saves_store', 'saves_commit')


class HeldSaveTests(unittest.TestCase):
    setUpClass = classmethod(held.HeldSaveTests.setUpClass.__func__)
    check = held.HeldSaveTests.check

    def test_no_kind_of_save_is_written_over_when_the_file_is_held_or_has_another_size(self):
        self.assertEqual(sum(size for _, _, size in KINDS), SIZE)
        layout = (f'enum {{ SAVE_BYTES = {SIZE}, KINDS = {len(KINDS)} }};\nstatic const unsigned kinds[KINDS][2] = {{'
                  + ', '.join(f'{{{offset}, {size}}}' for _, offset, size in KINDS) + '};\n')
        self.check(held.COMMON + layout + ENGINE + held.functions('n64_machine/n64_player.c', *FUNCTIONS) + MAIN)


if __name__ == '__main__':
    unittest.main()
