"""A save another program holds when the game starts (native/save_read.h): never replaced, on every machine that keeps what a game wrote on its disks, nor
the one file of a cartridge, a console's memory or an arcade board (native/cart_save.c).

Each machine's own functions are taken from its player's source as they stand (no ROM, no engine, no window: the engine's few calls are authored
stand-ins over a buffer) and run on a file that another handle holds without sharing it. The Amstrad CPC's are native/disk_copies.inc, checked by
tools/disk_copies_selftest.py; the Amiga's disks by tests/test_amiga_floppy.py.
"""
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT / 'native'


def functions(source: str, *names: str) -> str:
    """These functions of a C file, whole, in this order."""
    text = (NATIVE / source).read_text(encoding='utf-8')
    found = []
    for name in names:
        match = re.search(rf'^static [^\n;]*\b{name}\([^;{{]*\)\s*\{{(?:[^\n]*\}}$|.*?^\}}$)', text, re.M | re.S)
        assert match, (source, name)
        found.append(match[0])
    return '\n'.join(found) + '\n'


# What every check needs: a file held as another program holds it, and what it contains.
COMMON = r'''
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "platform_io.h"
#include "save_read.h"
#ifdef _WIN32
static HANDLE holder;
static void hold(const char *path) { wchar_t w[1024]; rr_from_utf8(path, w, 1024); holder = CreateFileW(w, GENERIC_READ, 0, NULL, OPEN_EXISTING, 0, NULL); }
static void let_go(const char *path) { (void)path; CloseHandle(holder); }
static void drop_folder(const char *path) { wchar_t w[1024]; rr_from_utf8(path, w, 1024); RemoveDirectoryW(w); }
#else
#include <sys/stat.h>
#include <unistd.h>
static void drop_folder(const char *path) { rmdir(path); }
static void hold(const char *path) { chmod(path, 0); }                    /* no such lock there: the file cannot be read */
static void let_go(const char *path) { chmod(path, 0600); }
#endif
static int failures;
#define CHECK(x) do { if (!(x)) { printf("FAIL line %d: %s\n", __LINE__, #x); failures++; } } while (0)
static void put(const char *path, const char *text) { FILE *f = fopen(path, "wb"); fwrite(text, 1, strlen(text), f); fclose(f); }
static bool holds(const char *path, const char *text) {
   char got[256] = {0};
   FILE *f = fopen(path, "rb");
   size_t n = f ? fread(got, 1, sizeof got - 1, f) : 0;
   if (f) fclose(f);
   return f && n == strlen(text) && !memcmp(got, text, n);
}
static bool there(const char *path) { FILE *f = fopen(path, "rb"); if (f) fclose(f); return f != NULL; }
/* Can this account be kept out of a file at all? (root reads everything on Linux) */
static bool can_hold(const char *path) { put(path, "x"); hold(path); bool kept_out = !there(path); let_go(path); remove(path); return kept_out; }
'''

# The engine of a computer whose disk writes are one file: a text, "bad" for one that it refuses.
WRITES = r'''
#define PATH_CAP 1024
static char writes_path[PATH_CAP + 32];
static char machine_writes[64];
static int due;
static void *session;
static RrSaveHold writes_hold;
static int take(const uint8_t *data, size_t size) {
   if (size >= sizeof machine_writes || (size == 3 && !memcmp(data, "bad", 3))) return 1;
   memcpy(machine_writes, data, size); machine_writes[size] = 0;
   return 0;
}
static size_t give(uint8_t **out) { size_t n = strlen(machine_writes); *out = n ? (uint8_t *)malloc(n) : NULL; if (n) memcpy(*out, machine_writes, n); return n; }
static void game_writes(const char *text) { strcpy(machine_writes, text); due = 1; }
static int was_due(void) { int now = due; due = 0; return now; }
'''

WRITES_MAIN = r'''
int main(int argc, char **argv) {
   char aside[1100];
   if (argc < 2) return 2;
   snprintf(writes_path, sizeof writes_path, "%s/disk-writes.bin", argv[1]);
   if (!can_hold(writes_path)) { printf("SKIP\n"); return 0; }
   /* no file: the first save makes it; the next start reads it */
   writes_load();
   CHECK(!machine_writes[0]);
   game_writes("mine");
   writes_tick(false);
   CHECK(holds(writes_path, "mine"));
   machine_writes[0] = 0;
   writes_load();
   CHECK(!strcmp(machine_writes, "mine"));
   /* a file that is not valid is kept aside and the game saves again */
   put(writes_path, "bad"); machine_writes[0] = 0;
   writes_load();
   snprintf(aside, sizeof aside, "%s.unusable-1", writes_path);
   CHECK(holds(aside, "bad") && !there(writes_path));
   game_writes("again");
   writes_tick(false);
   CHECK(holds(writes_path, "again"));
   /* a file held at the start: this run starts from the game's disks, and what it saves never replaces what the file holds */
   machine_writes[0] = 0;
   hold(writes_path);
   writes_load();
   let_go(writes_path);
   CHECK(!machine_writes[0]);
   CHECK_TOLD(1);
   game_writes("lost");
   writes_tick(false);
   CHECK(holds(writes_path, "again"));
   CHECK_TOLD(2);
   writes_tick(true);
   CHECK(holds(writes_path, "again"));
   AFTER
   printf("%s\n", failures ? "FAILED" : "PASSED");
   return failures != 0;
}
'''

# The Atari ST's save when its file cannot be replaced during play (a folder in its place): tried again by itself, and at the close.
AGAIN = r'''
#define AFTER again_checks();
static void writes_load(void);
static void writes_tick(bool now);
static void again_checks(void) {
   wchar_t folder[1100];
   writes_hold = (RrSaveHold){0};
   rr_from_utf8(writes_path, folder, 1100);
   for (int closing = 0; closing < 2; closing++) {
      remove(writes_path);
      rr_mkdir(folder);
      game_writes("late");
      writes_tick(false);
      CHECK(!holds(writes_path, "late"));
      drop_folder(writes_path);
      if (closing) writes_tick(true);
      else for (int n = 0; n < 300; n++) writes_tick(false);
      CHECK(holds(writes_path, "late"));
      remove(writes_path);
      writes_tick(true);                          /* written once: nothing is due any more */
      CHECK(!there(writes_path));
   }
}
'''

ATARIST = r'''
static int rr_st_writes_restore(void *s, const uint8_t *data, size_t size) { (void)s; return take(data, size); }
static size_t rr_st_writes_serialize(const void *s, uint8_t **out) { (void)s; return give(out); }
static int rr_st_writes_pending(void *s, unsigned quiet) { (void)s; (void)quiet; return was_due(); }
'''

C64 = r'''
static int rr_c64_writes_restore(void *s, const uint8_t *data, size_t size) { (void)s; return take(data, size); }
static size_t rr_c64_writes_serialize(const void *s, uint8_t **out) { (void)s; return give(out); }
static int rr_c64_writes_pending(void *s) { (void)s; return was_due(); }
'''

MSX = r'''
#include "disk_copies.inc"
#define RR_MSX_DISKS 2
static RrDiskCopies copies;
static const uint32_t disk_sizes[RR_MSX_DISKS] = {4, 4};
static uint8_t disk_data[RR_MSX_DISKS][4];
static uint8_t disk_dirty[RR_MSX_DISKS];
static char disk_folder[1024];
static int disk_copies = 1;
static void disk_take_written(void) {}
'''

MSX_MAIN = r'''
int main(int argc, char **argv) {
   char first[1100], second[1100];
   if (argc < 2) return 2;
   snprintf(disk_folder, sizeof disk_folder, "%s", argv[1]);
   snprintf(first, sizeof first, "%s/disk-1.dsk", argv[1]);
   snprintf(second, sizeof second, "%s/disk-2.dsk", argv[1]);
   if (!can_hold(first)) { printf("SKIP\n"); return 0; }
   memcpy(disk_data, "aaaabbbb", 8);
   disks_load_copies();
   CHECK(!memcmp(disk_data, "aaaabbbb", 8));
   disk_data[1][0] = 'B'; disk_dirty[1] = 1;
   disks_save();
   CHECK(holds(second, "Bbbb") && !there(first) && !disk_dirty[1]);
   memcpy(disk_data, "aaaabbbb", 8);
   disks_load_copies();
   CHECK(!memcmp(disk_data, "aaaaBbbb", 8));
   /* disk 2's copy held at the start: the embedded disk plays, its copy is left alone, disk 1 is saved as ever */
   memcpy(disk_data, "aaaabbbb", 8);
   hold(second);
   disks_load_copies();
   let_go(second);
   CHECK(!memcmp(disk_data, "aaaabbbb", 8));
   CHECK_TOLD(1);
   disk_data[0][0] = 'A'; disk_data[1][3] = 'X'; disk_dirty[0] = disk_dirty[1] = 1;
   disks_save();
   CHECK(holds(first, "Aaaa") && holds(second, "Bbbb"));
   CHECK_TOLD(2);
   printf("%s\n", failures ? "FAILED" : "PASSED");
   return failures != 0;
}
'''

# The X68000's SRAM as its core reads it at the start and writes it at the end (px68k sram.c: open, else create).
X68 = r'''
unsigned rr_x68k_sram_held(void);
void file_setcd(const char *directory);
void *file_open_c(const char *name);
void *file_create_c(const char *name);
uint32_t file_lread(void *handle, void *data, uint32_t length);
uint32_t file_lwrite(void *handle, const void *data, uint32_t length);
short file_close(void *handle);
int main(int argc, char **argv) {
   char sram[1100], got[8] = {0};
   void *f;
   if (argc < 2) return 2;
   snprintf(sram, sizeof sram, "%s/sram.dat", argv[1]);
   if (!can_hold(sram)) { printf("SKIP\n"); return 0; }
   file_setcd(argv[1]);
   CHECK(!file_open_c("sram.dat"));
   f = file_create_c("sram.dat");
   CHECK(f && file_lwrite(f, "mine", 4) == 4 && !file_close(f) && holds(sram, "mine"));
   f = file_open_c("sram.dat");
   CHECK(f && file_lread(f, got, 4) == 4 && !memcmp(got, "mine", 4) && !file_close(f));
   hold(sram);
   f = file_open_c("sram.dat");
   CHECK(!f);
   let_go(sram);
   CHECK_TOLD(1);
   if (!(f = file_open_c("sram.dat"))) f = file_create_c("sram.dat");
   if (f) { file_lwrite(f, "lost", 4); file_close(f); }
   CHECK(holds(sram, "mine"));
   printf("%s\n", failures ? "FAILED" : "PASSED");
   return failures != 0;
}
'''

# The one file of the cartridges, the consoles' memories and the arcade boards, with a format that sets a damaged file aside and one that does not.
CART = r'''
#include "cart_save.h"
#ifdef _WIN32
static DWORD WINAPI soon(void *path) { Sleep(500); let_go(path); return 0; }
static void let_go_soon(char *path) { CloseHandle(CreateThread(NULL, 0, soon, path, 0, NULL)); }
#else
#include <pthread.h>
static void *soon(void *path) { usleep(500000); let_go(path); return NULL; }
static void let_go_soon(char *path) { pthread_t thread; pthread_create(&thread, NULL, soon, path); pthread_detach(thread); }
#endif
static uint8_t memory[8], saved[8], observed[8];
static int given;
static const uint8_t *install(void *context, const uint8_t *payload) { (void)context; if (payload) { memcpy(memory, payload, 8); given++; } return memory; }
static uint8_t before[256], after[256];
static size_t bytes_of(const char *path, uint8_t *out) { FILE *f = fopen(path, "rb"); size_t n = f ? fread(out, 1, 256, f) : 0; if (f) fclose(f); return n; }
int main(int argc, char **argv) {
   char path[1100], folder[1100];
   wchar_t wide[1100];
   if (argc < 2) return 2;
   for (unsigned flags = 0; flags <= RR_CART_SAVE_SET_ASIDE; flags++) {
      const RrCartSaveFormat format = {{'R','R','T','E','S','T','1',0}, flags, 8, 0, 16};
      static RrCartSave save;
      save.format = &format; save.saved = saved; save.observed = observed;
      snprintf(path, sizeof path, "%s/%u.rrsram", argv[1], flags);
      rr_from_utf8(path, wide, 1100);
      if (!can_hold(path)) { printf("SKIP\n"); return 0; }
      memset(memory, 0, 8); given = 0;
      CHECK(rr_cart_save_open(&save, wide, 8, NULL, install, NULL) && !save.notice && !given);       /* no file: a new save */
      memcpy(memory, "progress", 8);
      CHECK(rr_cart_save_flush(&save, memory, 8, NULL, 9000, true));
      const size_t size = bytes_of(path, before);
      CHECK(size == 120);
      /* held for the whole start: the game plays, nothing is written over the file, whatever becomes of it since */
      memset(memory, 0, 8);
      hold(path);
      CHECK(!rr_cart_save_open(&save, wide, 8, NULL, install, NULL) && save.notice == RR_CART_SAVE_NOTICE_HELD && !rr_cart_save_active(&save) && !given);
      let_go(path);
      memcpy(memory, "nothing!", 8);
      CHECK(!rr_cart_save_commit(&save, memory, 8, NULL));
      CHECK(bytes_of(path, after) == size && !memcmp(before, after, size));
      /* free at the start, held when the match ends: tried for two seconds, and the file stays as it was; let go meanwhile, it is written */
      CHECK(rr_cart_save_open(&save, wide, 8, NULL, install, NULL));
      memcpy(memory, "match...", 8);
      hold(path);
      CHECK(!rr_cart_save_commit(&save, memory, 8, NULL));
      let_go(path);
      CHECK(bytes_of(path, after) == size && !memcmp(before, after, size));
      hold(path);
      let_go_soon(path);
      CHECK(rr_cart_save_commit(&save, memory, 8, NULL) && bytes_of(path, after) == size && memcmp(before, after, size));
      snprintf(folder, sizeof folder, "%s.bak", path);
      CHECK(bytes_of(folder, after) == size && !memcmp(before, after, size));
      memcpy(memory, "progress", 8);
      CHECK(rr_cart_save_flush(&save, memory, 8, NULL, 9000, true));
      given = 0;
      /* let go half a second later: read as ever */
      hold(path);
      let_go_soon(path);
      CHECK(rr_cart_save_open(&save, wide, 8, NULL, install, NULL) && !save.notice && given == 1 && !memcmp(memory, "progress", 8));
      CHECK(rr_cart_save_flush(&save, memory, 8, NULL, 9000, true) && bytes_of(path, after) == size && !memcmp(before, after, size));
      /* a folder in its place cannot be read either: left there */
      snprintf(folder, sizeof folder, "%s/folder-%u", argv[1], flags);
      rr_from_utf8(folder, wide, 1100);
      rr_mkdir(wide);
      CHECK(!rr_cart_save_open(&save, wide, 8, NULL, install, NULL) && save.notice == RR_CART_SAVE_NOTICE_HELD && rr_exists(wide));
   }
   printf("%s\n", failures ? "FAILED" : "PASSED");
   return failures != 0;
}
'''

# The Neo Geo (NVRAM and memory card) and the CPS-1.5 and CPS-2 boards (EEPROM) keep a file of their own beside the game: the same start, the same end of a match.
BOARD = CART[CART.index('#ifdef _WIN32'):CART.index('static uint8_t memory[8]')] + r'''
static uint8_t before[70000], after[70000];
static size_t bytes_of(const char *path, uint8_t *out) { FILE *f = fopen(path, "rb"); size_t n = f ? fread(out, 1, 70000, f) : 0; if (f) fclose(f); return n; }
#define SAME(path) (bytes_of(path, after) == size && !memcmp(before, after, size))
int main(void) {
   wchar_t wide[32768];
   char path[4096], probe[4200];
   BLANK();
   CHECK(PATH(wide, 32768) && rr_to_utf8(wide, path, sizeof path));
   CHECK(BEGIN && !HELD);                                         /* no file: a new save */
   CHANGE(1);
   CHECK(CLOSE && !HELD);
   const size_t size = bytes_of(path, before);
   CHECK(size == FILE_BYTES);
   snprintf(probe, sizeof probe, "%s.probe", path);
   if (!can_hold(probe)) { printf("SKIP\n"); return 0; }
   /* held for the whole start: the board starts blank, nothing is written over the file */
   BLANK();
   hold(path);
   CHECK(!BEGIN && HELD && VALUE == 0xff);
   let_go(path);
   CHANGE(2);
   CHECK(!COMMIT && !CLOSE && SAME(path));
   /* let go half a second later: read as ever, and written as ever */
   BLANK();
   hold(path);
   let_go_soon(path);
   CHECK(BEGIN && !HELD && VALUE == 1 && CLOSE && SAME(path));
   /* free at the start, held when the match ends, then let go meanwhile */
   BLANK();
   CHECK(BEGIN && VALUE == 1);
   CHANGE(3);
   hold(path);
   CHECK(!COMMIT);
   let_go(path);
   CHECK(SAME(path));
   hold(path);
   let_go_soon(path);
   CHECK(COMMIT && bytes_of(path, after) == size && memcmp(before, after, size));
   CLOSE;
   /* a damaged file is not a held one: left alone, and the player is told nothing new */
   FILE *f = fopen(path, "r+b");
   fseek(f, (long)size - 1, SEEK_SET); fputc(0x55, f); fclose(f);
   bytes_of(path, before);
   BLANK();
   CHECK(!BEGIN && !HELD && VALUE == 0xff);
   CHANGE(4);
   CHECK(!COMMIT && !CLOSE && SAME(path));
   printf("%s\n", failures ? "FAILED" : "PASSED");
   return failures != 0;
}
'''
NEOGEO = r'''
#include "geo.h"
#include "neogeo_persistence.h"
bool rr_ng_session_save_commit(void);
struct Boards ngsys;
#define PATH rr_ng_persist_path
#define BEGIN rr_ng_persist_begin(true)
#define HELD rr_ng_persist_held()
#define CLOSE rr_ng_persist_close()
#define COMMIT rr_ng_session_save_commit()
#define VALUE ngsys.nvram[512]
#define BLANK() (memset(ngsys.nvram, 0xff, sizeof ngsys.nvram), memset(ngsys.memcard, 0xff, sizeof ngsys.memcard))
#define CHANGE(v) (rr_ng_persist_activity(true), ngsys.nvram[512] = (v))
#define FILE_BYTES (128 + 65536 + 2048)
'''
CPS = r'''
#include "cps1_eeprom.h"
#include "cps1_persistence.h"
static cps1_eeprom chip;
size_t cps1_eeprom_size(void) { return CPS1_EEPROM_BYTES; }
const uint8_t *cps1_eeprom_data(void) { return chip.data; }
int cps1_eeprom_load(const uint8_t *data, size_t size) { if (size != CPS1_EEPROM_BYTES) return 0; memcpy(chip.data, data, size); chip.changed = 0; return 1; }
int cps1_eeprom_changed(void) { return cps1_eeprom_take_changed(&chip); }
#define PATH rr_cps1_save_path
#define BEGIN rr_cps1_save_begin()
#define HELD rr_cps1_save_held()
#define CLOSE rr_cps1_save_close()
#define COMMIT rr_cps1_save_commit()
#define VALUE chip.data[3]
#define BLANK() cps1_eeprom_reset(&chip, 12)
#define CHANGE(v) (chip.data[3] = (v), chip.changed = 1)
#define FILE_BYTES (96 + CPS1_EEPROM_BYTES)
'''


# How often the player is to be told: once at the start, once more for each save refused since.
TOLD = '#define CHECK_TOLD(n) CHECK({} == (n))\n'


class HeldSaveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from retrorecomp.core import toolchain
            cls.cmake, cls.generator = toolchain()
        except Exception as error:      # no compiler in this installation
            raise unittest.SkipTest(f'no C toolchain: {error}')

    def check(self, source: str, *, files=(), folders=(), headers=None):
        from retrorecomp.platforms import build_executable, cmake_target_args
        with tempfile.TemporaryDirectory(prefix='rr-held-') as folder:
            root = Path(folder)
            for name, text in {'harness.c': source, **(headers or {})}.items():
                (root / name).write_text(text, encoding='utf-8')
            listed = ' '.join(f'"{(NATIVE / name).as_posix()}"' for name in ('platform_io.c', 'save_set_aside.c', *files))
            include = ' '.join(f'"{(NATIVE / name).as_posix()}"' for name in ('.', *folders)) + ' "${CMAKE_CURRENT_SOURCE_DIR}"'
            (root / 'CMakeLists.txt').write_text(
                'cmake_minimum_required(VERSION 3.20)\nproject(HeldSave LANGUAGES C)\nset(CMAKE_C_STANDARD 11)\n'
                f'add_executable(held harness.c {listed})\ntarget_include_directories(held PRIVATE {include})\n', encoding='utf-8')
            for command in ([str(self.cmake), '-S', folder, '-B', f'{folder}/build', '-G', self.generator, *cmake_target_args()],
                            [str(self.cmake), '--build', f'{folder}/build', '--config', 'Release']):
                built = subprocess.run(command, capture_output=True, text=True, errors='replace')
                self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            (root / 'saves').mkdir()
            run = subprocess.run([str(build_executable(root / 'build', 'held')), (root / 'saves').as_posix()], capture_output=True, text=True, timeout=120)
            if 'SKIP' in run.stdout:
                self.skipTest('this account reads every file')
            self.assertEqual((run.returncode, run.stdout.strip()), (0, 'PASSED'), run.stderr)

    def test_the_atari_st(self):
        self.check(COMMON + WRITES + AGAIN + ATARIST + TOLD.format('writes_hold.refused') + functions('atarist_machine/atarist_player.c', 'open_utf8', 'read_file', 'writes_restore',
                                                             'writes_load', 'writes_save', 'writes_tick') + WRITES_MAIN)

    def test_the_commodore_64(self):
        self.check(COMMON + WRITES + '#define AFTER\n' + C64 + TOLD.format('writes_hold.refused') + functions('c64_machine/c64_player.c', 'open_utf8', 'read_file', 'write_file', 'writes_restore',
                                                         'writes_load', 'writes_tick') + WRITES_MAIN)

    def test_the_msx(self):
        self.check(COMMON + MSX + TOLD.format('copies.refused') + functions('msx_machine/msx_player.c', 'disks_load_copies', 'disks_save') + MSX_MAIN)

    def test_the_cartridges_the_consoles_memories_and_the_arcade_boards(self):
        self.check(COMMON + CART, files=('cart_save.c',), headers={
            'retro16_state_config.h': f'#pragma once\n#define RR16_STATE_NAME "Authored"\n#define RR16_STATE_ROM "{"ab" * 32}"\n'})

    def test_the_neo_geo(self):
        self.check(COMMON + NEOGEO + BOARD, files=('neogeo_persistence.c',), headers={
            'geo.h': '#pragma once\n#include <stdint.h>\nstruct Boards { uint8_t nvram[65536], memcard[2048]; };\nextern struct Boards ngsys;\n',
            'retro16_state_config.h': f'#pragma once\n#define RR16_STATE_ROM "{"ab" * 32}"\n'})

    def test_the_cps_boards(self):
        self.check(COMMON + CPS + BOARD, files=('cps1_persistence.c', 'cps1_eeprom.c'), headers={
            'retro16_state_config.h': f'#pragma once\n#define RR16_STATE_ROM "{"ab" * 32}"\n'})

    def test_the_sram_of_the_x68000(self):
        self.check(COMMON + TOLD.format('rr_x68k_sram_held()') + X68, files=('x68000_machine/base74/fileio.c', 'x68000_machine/state/rr_state.c'),
                   folders=('x68000_machine/state',))


if __name__ == '__main__':
    unittest.main()
