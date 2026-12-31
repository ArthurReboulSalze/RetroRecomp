"""The Game Boy Advance's cartridge save when another program holds its file (native/save_read.h): never replaced, alone or at the end of a match.

The player's own functions are taken from native/gba_machine.cpp as they stand and run over an authored chip: no ROM, no BIOS, no engine.
"""
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.test_held_saves import COMMON, in_utf8

NATIVE = Path(__file__).resolve().parents[1] / 'native'
SOURCE = (NATIVE / 'gba_machine.cpp').read_text(encoding='utf-8')


def functions(*names: str) -> str:
    """These functions of the player, whole, in this order."""
    found = []
    for name in names:
        match = re.search(rf'^[A-Za-z][^\n;=]*\b{name}\([^;{{]*\) \{{(?:[^\n]*\}}$|.*?^\}}$)', SOURCE, re.M | re.S)
        assert match, name
        found.append(match[0])
    return '\n'.join(found) + '\n'


# The engine: a Flash chip of 64 bytes inside the state container the engine writes (gba_save.cpp, serialize), and a save file it writes itself.
ENGINE = r'''
#include <algorithm>
#include <memory>
#include <string>
#include <utility>
#include <vector>
static size_t chip_size = 64;
#define RR_GBA_SAVE_LIMIT chip_size
#define RRHK_SESSION_MAX_SAVE 65536u
static wchar_t g_save_path[2048];
static bool g_save_writes = true, g_session = false, g_link_unwritten = false;
static RrSaveHold g_save_hold = {};
static std::vector<uint8_t> g_link_image;
static std::vector<uint8_t> chip(64, 0xFF);
static bool dirty = false;
static uint8_t cursor = 0;                  /* where the game was in its last access to the chip */
static const uint32_t kSaveTag = 0x30564153u;
static void number(std::vector<uint8_t> &out, uint64_t value, int bytes) { while (bytes--) { out.push_back((uint8_t)value); value >>= 8; } }
struct Api {
   bool save_dirty() const { return dirty; }
   bool flush_save() const;
   bool save_state(std::vector<uint8_t> &out, std::string &) const {
      std::vector<uint8_t> s = {0, dirty};
      number(s, 8192, 8); number(s, 14, 4); number(s, 0, 4);
      s.insert(s.end(), 8192, 0);
      number(s, 3, 4); s.insert(s.end(), 3, cursor);                              /* the commands */
      number(s, 0, 9);                                                            /* the read cursor */
      number(s, 1, 1); number(s, 64, 8); number(s, 1, 4); number(s, cursor, 5);   /* the Flash chip's own fields */
      number(s, chip.size(), 4); s.insert(s.end(), chip.begin(), chip.end());
      number(s, 0, 13);                                                           /* no SRAM */
      out.assign(52, 0); number(out, kSaveTag, 4); number(out, s.size(), 4); out.insert(out.end(), s.begin(), s.end());
      return true;
   }
   bool load_state(const std::vector<uint8_t> &in, std::string &) const { dirty = in[52 + 8 + 1] != 0; return true; }
};
static const Api the_api, *g_api = &the_api;
struct Save { bool dirty() const { return ::dirty; } void clear_dirty() { ::dirty = false; } };
struct Machine { struct { Save chip; Save &save() { return chip; } } bus; };
struct Link { Machine one; Machine &machine(int) { return one; } };
static std::unique_ptr<Link> g_link;
static std::vector<uint8_t> link_chip_bytes(const Save &) { return chip; }
static uint32_t le32(const uint8_t *at) { return at[0] | at[1] << 8 | at[2] << 16 | (uint32_t)at[3] << 24; }
std::vector<uint8_t> chip_image();
'''

MAIN = r'''
bool Api::flush_save() const { return write_atomically(g_save_path, chip) ? !(dirty = false) : false; }
static std::string save;
static std::string full(char c) { return std::string(64, c); }
static void game_writes(char c) { std::fill(chip.begin(), chip.end(), (uint8_t)c); dirty = true; }
static void start(void) {                  /* a new run: what main() does, then the engine reads the bytes it is given (none when the file is held) */
   g_save_hold = {}; g_save_writes = true; dirty = false;
   std::fill(chip.begin(), chip.end(), 0xFF);
   take_save();
   CHECK(!g_save_hold.held || g_link_image.empty());
   std::copy(g_link_image.begin(), g_link_image.end(), chip.begin());
}
static void check_run(bool link) {
   const char *path = save.c_str();
   put(path, full('m').c_str());
   /* free: read, and written as before */
   start();
   CHECK(!g_save_hold.held && chip[0] == 'm' && rrgba_save_refused() == 0);
   if (link) g_link = std::make_unique<Link>();
   game_writes('n');
   if (link) CHECK(rrgba_session_save_commit()); else flush_battery();
   CHECK(holds(path, full('n').c_str()) && !dirty);
   if (link) CHECK(holds((save + ".bak").c_str(), full('m').c_str()));
   g_link.reset();
   if (!link) {      /* a save that cannot be written (a folder where it is staged): to be told until one is, the file as it was */
      const std::string staged = save + ".tmp-" + std::to_string((unsigned long)rr_process_id());
      wchar_t folder[1100];
      rr_from_utf8(staged.c_str(), folder, 1100);
      CHECK(!rrgba_save_failed());
      rr_mkdir(folder);
      game_writes('f'); flush_battery();
      CHECK(rrgba_save_failed() && dirty && holds(path, full('n').c_str()));
      drop_folder(staged.c_str());
      flush_battery();
      CHECK(!rrgba_save_failed() && holds(path, full('f').c_str()));
      game_writes('n'); flush_battery();
   }
   /* held at the start: a blank chip, told once, and nothing over the file, even once it is free */
   hold(path); start(); let_go(path);
   if (link) g_link = std::make_unique<Link>();
   CHECK(g_save_hold.held && chip[0] == 0xFF && rrgba_save_refused() == 1);
   game_writes('x');
   for (int i = 0; i < 4; i++) flush_battery();
   CHECK(rrgba_save_refused() == (link ? 1u : 2u));                               /* alone, told again of the save: once */
   CHECK(!rrgba_session_save_commit());
   CHECK(holds(path, full('n').c_str()));
   if (!link) { cursor++; flush_battery(); flush_battery(); CHECK(rrgba_save_refused() == 2);     /* the game reads its chip: not a new save */
      game_writes('y'); flush_battery(); CHECK(rrgba_save_refused() == 2); flush_battery(); CHECK(rrgba_save_refused() == 3);
      discard_unwritten_save(); CHECK(!dirty); }
   g_link.reset();
   /* held at the end of a match only */
   start();
   if (link) g_link = std::make_unique<Link>();
   CHECK(!g_save_hold.held);
   game_writes('z');
   hold(path);
   CHECK(!rrgba_session_save_commit());
   let_go(path);
   CHECK(holds(path, full('n').c_str()) && dirty);
   CHECK(rrgba_session_save_commit() && holds(path, full('z').c_str()));
   /* the save can be read and not replaced: it stays, and the .bak keeps the one before until the new save has its place */
   CHECK(holds((save + ".bak").c_str(), full('n').c_str()));
   game_writes('w');
   keep_in_place(path);
   CHECK(!rrgba_session_save_commit() && dirty);
   free_place(path);
   CHECK(holds(path, full('z').c_str()) && holds((save + ".bak").c_str(), full('n').c_str()));
   CHECK(rrgba_session_save_commit() && !dirty && holds(path, full('w').c_str()) && holds((save + ".bak").c_str(), full('z').c_str()));
   /* it became another file during the match: not replaced */
   put(path, "another");
   game_writes('z');
   CHECK(!rrgba_session_save_commit() && dirty && holds(path, "another"));
   put(path, full('w').c_str());
   CHECK(rrgba_session_save_commit() && holds(path, full('z').c_str()));
   g_link.reset();
}
int main(int argc, char **argv) {
   if (argc < 2) return 2;
   save = std::string(argv[1]) + "/game.sav";
   rr_from_utf8(save.c_str(), g_save_path, 2048);
   if (!can_hold(save.c_str())) { printf("SKIP\n"); return 0; }
   /* no file: a new save */
   start();
   CHECK(!g_save_hold.held && chip[0] == 0xFF && rrgba_session_save(nullptr, 0) == 0);    /* a blank chip is no save */
   game_writes('a'); flush_battery();
   CHECK(holds(save.c_str(), full('a').c_str()));
   check_run(false);
   check_run(true);
   /* the image « Resume last session » compares: the chip alone */
   start();
   uint8_t one[64], two[64];
   CHECK(rrgba_session_save(one, 64) == 64);
   cursor++; dirty = true;
   CHECK(rrgba_session_save(two, 64) == 64 && !memcmp(one, two, 64) && one[0] == 'z' && rrgba_session_save(two, 63) == 0);
   CHECK(!rrgba_save_aside());
   /* not of the chip's size, larger, cut short or empty: kept aside whole, never one over the other, the player told, and the game saves again */
   for (int i = 1; i <= 4; i++) {
      const std::string other = i == 1 ? full('1') + "+" : i == 2 ? full('2').substr(1) : i == 3 ? "short" : "";
      put(save.c_str(), other.c_str());
      start();
      CHECK(!g_save_hold.held && rrgba_save_aside() && !rrgba_save_refused() && chip[0] == 0xFF && !there(save.c_str()));
      game_writes('s'); flush_battery();
      CHECK(holds(save.c_str(), full('s').c_str()) && holds((save + ".unusable-" + std::to_string(i)).c_str(), other.c_str()));
      start();
      CHECK(!rrgba_save_aside() && chip[0] == 's');
   }
#ifdef _WIN32
   /* cut short because another program is still copying it: it cannot be moved, so nothing is saved over it */
   put(save.c_str(), "short");
   look_at(save.c_str()); start(); let_go(save.c_str());
   CHECK(g_save_hold.held && !rrgba_save_aside() && rrgba_save_refused() == 1 && chip[0] == 0xFF);
   game_writes('x'); flush_battery();
   CHECK(holds(save.c_str(), "short"));
#endif
   /* an EEPROM of 512 bytes, in a game whose EEPROM may be of 8 KB: its own save */
   chip_size = 8192;
   CHECK(save_size_fits(8192) && save_size_fits(512) && !save_size_fits(511) && !save_size_fits(4096) && !save_size_fits(0));
   chip_size = 65536;
   CHECK(save_size_fits(65536) && !save_size_fits(512) && !save_size_fits(32768));
#ifdef _WIN32
   /* a save in the misspelled folder: held, it is no new save; free, it is found */
   chip_size = 64;
   const std::string accent = std::string(argv[1]) + "/\xc3\x89t\xc3\xa9/saves/game.sav";
   if (leave_misspelled(accent.c_str(), full('m').c_str())) {
      rr_from_utf8(accent.c_str(), g_save_path, 2048);
      hold_misspelled(); start();
      CHECK(g_save_hold.held && chip[0] == 0xFF && rrgba_save_refused() == 1 && !there_by_utf8(accent.c_str()));
      game_writes('x'); flush_battery();
      CHECK(!there_by_utf8(accent.c_str()));
      let_go(NULL); start();
      CHECK(!g_save_hold.held && chip[0] == 'm' && there_by_utf8(accent.c_str()));
   }
#endif
   printf("%s\n", failures ? "FAILED" : "PASSED");
   return failures != 0;
}
'''


class GbaHeldSaveTests(unittest.TestCase):
    def test_a_save_held_by_another_program_is_never_replaced(self):
        try:
            from retrorecomp.core import toolchain
            cmake, generator = toolchain()
        except Exception as error:      # no compiler in this installation
            raise unittest.SkipTest(f'no C toolchain: {error}')
        from retrorecomp.platforms import build_executable, cmake_target_args
        common = in_utf8(COMMON).replace('#include "save_read.h"', 'extern "C" {\n#include "save_set_aside.h"\n}\n#include "save_read.h"')
        source = common + ENGINE + functions('make_parent_folders', 'write_atomically', 'save_size_fits', 'keep_link_image', 'take_save', 'tell_unkept_save', 'flush_battery', 'find_section',
                                             'chip_image', 'discard_unwritten_save', 'match_save_image', 'rrgba_session_save', 'rrgba_session_save_commit', 'rrgba_save_refused', 'rrgba_save_aside', 'rrgba_save_failed') + MAIN
        with tempfile.TemporaryDirectory(prefix='rr-gba-held-') as folder:
            root = Path(folder)
            (root / 'harness.cpp').write_text(source, encoding='utf-8')
            listed = ' '.join(f'"{(NATIVE / name).as_posix()}"' for name in ('platform_io.c', 'save_set_aside.c'))
            (root / 'CMakeLists.txt').write_text(
                'cmake_minimum_required(VERSION 3.20)\nproject(HeldSave LANGUAGES C CXX)\nset(CMAKE_C_STANDARD 11)\nset(CMAKE_CXX_STANDARD 20)\n'
                f'add_executable(held harness.cpp {listed})\ntarget_include_directories(held PRIVATE "{NATIVE.as_posix()}")\n', encoding='utf-8')
            for command in ([str(cmake), '-S', folder, '-B', f'{folder}/build', '-G', generator, *cmake_target_args()],
                            [str(cmake), '--build', f'{folder}/build', '--config', 'Release']):
                built = subprocess.run(command, capture_output=True, text=True, errors='replace')
                self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            (root / 'saves').mkdir()
            run = subprocess.run([str(build_executable(root / 'build', 'held')), (root / 'saves').as_posix()], capture_output=True, text=True, timeout=120)
            if 'SKIP' in run.stdout:
                self.skipTest('this account reads every file')
            self.assertEqual((run.returncode, run.stdout.strip()), (0, 'PASSED'), run.stderr)

    def test_the_engine_is_never_given_a_held_file(self):
        # The engine does not start on a file it cannot read, and writes its save itself when it returns.
        main = SOURCE[SOURCE.index('int main('):]
        self.assertIn('if (!g_save_hold.held) take_save();', main)
        self.assertIn('if (g_save_hold.held) save_value += "/held";', main)
        self.assertIn('if (g_save_writes && !g_save_hold.held) flush_battery();\n    else discard_unwritten_save();', SOURCE)


if __name__ == '__main__':
    unittest.main()
