"""A save another program holds when a Game Boy or Game Boy Color game starts, or when a match ends: never replaced (native/save_read.h).

The adapter's own functions (native/hostkit/adapters/rrhk_gb.inc) and the two readings of the pinned platform file, as retrorecomp/gameboy_host.py leaves
them, are compiled around authored stand-ins (no ROM, no engine, no window) and run on files that another handle holds without sharing them.
"""
from pathlib import Path
import subprocess
import tempfile
import unittest

from retrorecomp import gameboy_host, hostkit
from tests.test_held_saves import COMMON

ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT / 'native'
ADAPTER = (NATIVE / 'hostkit/adapters/rrhk_gb.inc').read_text(encoding='utf-8')


def part(first: str, last: str) -> str:
    """The adapter's text from one line to the one before another."""
    start = ADAPTER.index(first)
    return ADAPTER[start:ADAPTER.index(last, start)]


# The two readings of the pinned runtime/src/platform_sdl.cpp (gb-recompiled, MIT), whose text the patch must find.
PINNED = ''.join(f'''
static bool sdl_load_{name}(GBContext* ctx, const char* rom_name, void* data, size_t size) {{
    char filename[512];
    sdl_get_path(filename, sizeof(filename), rom_name, "{suffix}");

    FILE* f = fopen(filename, "rb");
    if (!f) return false;

    std::vector<uint8_t> loaded(size);
    size_t read = fread(loaded.data(), 1, size, f);
    const int trailing = fgetc(f);
    fclose(f);

    if (read != size || trailing != EOF) {{
        if (ctx) {{
            ctx->persistence_load_failed = true;
        }}
        return false;
    }}

    memcpy(data, loaded.data(), size);
    return true;
}}

static bool sdl_save_{name}(void);
''' for name, suffix in (('battery_ram', '.sav'), ('rtc_data', '.rtc')))

BEFORE = r'''
#include <cerrno>
#include <chrono>
#include <filesystem>
#include <string>
#include <vector>
namespace fs = std::filesystem;
struct GBContext { const uint8_t *rom; size_t rom_size; uint8_t *eram; size_t eram_size; bool persistence_load_failed, eram_dirty; };
enum GBPersistenceTestTarget { GB_PERSISTENCE_TEST_TARGET_BATTERY, GB_PERSISTENCE_TEST_TARGET_RTC };
static std::string g_persistence_dir;
static GBContext *g_registered_ctx;
static std::vector<uint8_t> g_rr_session_image;
static bool g_rr_effects = true;
/* the kit */
enum { RRHK_SAVE_ASIDE = 1, RRHK_SAVE_OFF = 2 };
static bool in_match, guest;
static int notices, held_whole = -1;
static bool rrhk_session_active(void) { return in_match; }
static bool rrhk_session_guest(void) { return in_match && guest; }
static bool rrhk_session_waiting(void) { return false; }
static unsigned rr_gb_save_notice(void);
static void rrhk_save_held(bool whole) { held_whole = whole; }
static const char *rr_tr(const char *text) { return text; }
static void rrhk_notice(const char *, unsigned) { ++notices; }
/* the runtime */
static bool ensure_parent_directory(const fs::path &) { return true; }
static void sdl_get_path(char *out, size_t size, const char *name, const char *suffix) { snprintf(out, size, "%s/%s%s", g_persistence_dir.c_str(), name, suffix); }
static bool write_persistence_transaction(const char *path, const void *data, size_t size, GBPersistenceTestTarget) {
   const std::string staged = std::string(path) + ".tmp-v1";      /* as the runtime's: a staged file, then a replace */
   FILE *f = fopen(staged.c_str(), "wb");
   const bool done = f && fwrite(data, 1, size, f) == size;
   if (f) fclose(f);
   std::error_code error;
   if (done) fs::rename(staged, path, error);
   return done && !error;
}
'''

MAIN = r'''
static uint8_t rom[0x150], ram[512];
static GBContext game;
static std::string sav, rtc;
static std::string text(char c) { return std::string(512, c); }
static bool saved(char c) {              /* the save file is 512 of this byte */
   char got[1024];
   FILE *f = fopen(sav.c_str(), "rb");
   const size_t n = f ? fread(got, 1, sizeof got, f) : 0;
   if (f) fclose(f);
   return std::string(got, n) == text(c);
}
/* a new process: everything that a run remembers, then the runtime's order (the game reads its save, then its clock) */
static bool start(bool clock) {
   g_rr_save_tries = RR_SAVE_TRIES; g_rr_save_held = g_rr_match_save_held = g_rr_state_loaded = false;
   g_rr_files_read.clear(); g_rr_session_image.clear(); in_match = guest = false; held_whole = -1;
   rom[0x147] = clock ? 0x10 : 0x03; memset(ram, 0, sizeof ram);
   game = GBContext{rom, sizeof rom, ram, sizeof ram, false, false};
   g_registered_ctx = &game;
   return true;
}
static bool load(void) { return sdl_load_battery_ram(&game, "game", ram, sizeof ram) || sdl_load_battery_ram(&game, "OLD TITLE", ram, sizeof ram); }
static bool load_clock(void) { uint8_t time[4]; return sdl_load_rtc_data(&game, "game", time, sizeof time) || sdl_load_rtc_data(&game, "OLD TITLE", time, sizeof time); }
static double seconds(std::chrono::steady_clock::time_point since) { return std::chrono::duration<double>(std::chrono::steady_clock::now() - since).count(); }

int main(int argc, char **argv) {
   if (argc < 2) return 2;
   g_persistence_dir = std::string(argv[1]) + "/game";
   fs::create_directories(g_persistence_dir);
   sav = g_persistence_dir + "/game.sav"; rtc = g_persistence_dir + "/game.rtc";
   const std::string old = g_persistence_dir + "/OLD TITLE.sav", bak = sav + ".bak";
   uint8_t image[1024];
   if (!can_hold(sav.c_str())) { printf("SKIP\n"); return 0; }
   auto since = std::chrono::steady_clock::now();
   /* no file: a new save, at once, nobody told */
   start(true);
   CHECK(!load() && !load_clock() && !game.persistence_load_failed && !g_rr_save_held);
   CHECK(!sdl_load_battery_ram(&game, "WHO? <ME>", ram, sizeof ram) && !g_rr_save_held);        /* a title that is no file name on Windows */
   rr_gb_tell_held(); CHECK(!notices && held_whole == -1);
   CHECK(rr_gb_session_save(NULL, 0) == 0);
   /* the file is free: read as it is */
   put(sav.c_str(), text('a').c_str()); put(rtc.c_str(), "time");
   start(true);
   CHECK(load() && load_clock() && ram[0] == 'a' && ram[511] == 'a' && !game.persistence_load_failed);
   CHECK(rr_gb_session_save(NULL, 0) == 512 && rr_gb_session_save(image, 1024) == 512 && image[5] == 'a' && g_rr_session_image.size() == 512);
   CHECK(rr_gb_session_save(image, 100) == 0);
   rr_gb_tell_held(); CHECK(!notices && held_whole == -1);
   CHECK(seconds(since) < 1.0);
   /* a file of another size, shorter or longer: refused, not written, not waited for */
   for (int longer = 0; longer < 2; ++longer) {
      put(sav.c_str(), (text('a') + "0123").substr(0, longer ? 516 : 200).c_str());
      start(false);
      CHECK(!sdl_load_battery_ram(&game, "game", ram, sizeof ram) && game.persistence_load_failed && !g_rr_save_held && !ram[0]);
      rr_gb_tell_held(); CHECK(!notices && held_whole == -1 && rr_gb_save_notice() == RRHK_SAVE_OFF);          /* the kit's: its words, and no last session but a resumed one */
      start(false);                         /* a match whose game never read it: still not replaced */
      memset(ram, 'm', sizeof ram); in_match = true;
      CHECK(!rr_gb_session_save_commit() && fs::file_size(sav) == (longer ? 516u : 200u) && !there(bak.c_str()));
   }
   /* The save that a resumed session goes with, in a run whose file was refused: the files as the start read them. The same at the next start, so the session
    * goes on; not the same once one of them has changed, even while the run lasts, so a newer save, whole by then, is never under an older session. */
   for (int kind = 0; kind < 4; ++kind) {              /* shorter, longer, the same with a clock, the clock's own file */
      const bool clock = kind > 1;
      static uint8_t first[2048], next[2048];
      put(sav.c_str(), kind == 3 ? text('a').c_str() : (text('a') + "0123").substr(0, kind == 1 || kind == 2 ? 516 : 200).c_str());
      put(rtc.c_str(), kind == 3 ? "ti" : "time");
      start(clock); load(); if (clock) load_clock();
      CHECK(game.persistence_load_failed && rr_gb_save_notice() == RRHK_SAVE_OFF);
      memset(ram, 's', sizeof ram); g_rr_state_loaded = true;                        /* the waiting session */
      const size_t size = rr_gb_session_save(NULL, 0);
      CHECK(size && size <= sizeof first && rr_gb_session_save(first, sizeof first) == size && rr_gb_session_save(next, size - 1) == 0);
      start(clock); load(); if (clock) load_clock();                                 /* the next start, the same files */
      CHECK(rr_gb_session_save(next, sizeof next) == size && !memcmp(first, next, size));
      put(kind == 3 ? rtc.c_str() : sav.c_str(), kind == 3 ? "time" : text('b').c_str());    /* the copy ends, this run still playing */
      CHECK(rr_gb_session_save(next, sizeof next) == size && !memcmp(first, next, size));
      start(clock); CHECK(load() && (!clock || load_clock()) && !game.persistence_load_failed && !rr_gb_save_notice());
      const size_t now = rr_gb_session_save(next, sizeof next);
      CHECK(now && (now != size || memcmp(first, next, size)));
      in_match = true; g_rr_state_loaded = true;
      CHECK(rr_gb_session_save(NULL, 0) == 512);                                      /* a match carries the save file itself */
   }
   put(rtc.c_str(), "time");
   /* the save held at the start: two seconds in all, no older save in its place, the clock left alone too, the player told once */
   put(sav.c_str(), text('a').c_str()); put(old.c_str(), text('o').c_str());
   start(true); hold(sav.c_str());
   since = std::chrono::steady_clock::now();
   CHECK(!load() && !load_clock() && game.persistence_load_failed && g_rr_save_held && !ram[0]);
   CHECK(seconds(since) > 1.0 && seconds(since) < 4.0);
   let_go(sav.c_str());
   rr_gb_tell_held(); rr_gb_tell_held();
   CHECK(notices == 1 && held_whole == 0);                          /* a clock: its file is not in the image of the save */
   CHECK(!rr_gb_session_save_commit() && saved('a'));
   CHECK(rr_gb_session_save(image, 1024) == 512 && image[0] == 'a');          /* free again: the kit sees the save that is there */
   /* the clock alone held: the save is read, and neither is written */
   start(true); hold(rtc.c_str());
   CHECK(load() && !load_clock() && ram[0] == 'a' && game.persistence_load_failed && g_rr_save_held);
   let_go(rtc.c_str());
   /* let go within the two seconds: an ordinary start */
   start(true); hold(sav.c_str());
   { FILE *f = NULL; unsigned tries = 3; CHECK(rr_save_open_by(rr_gb_open_save, sav.c_str(), &tries, &f) == RR_SAVE_HELD && tries == 1); }
   let_go(sav.c_str());
   CHECK(load() && load_clock() && !game.persistence_load_failed);
   /* « Resume last session » in a held run without a clock: the image is the one that the state brought, never the file's */
   start(false); hold(sav.c_str());
   CHECK(!load());
   rr_gb_tell_held(); CHECK(held_whole == 1);
   CHECK(rr_gb_session_save(NULL, 0) == 0);                         /* held: none */
   let_go(sav.c_str());
   memset(ram, 's', sizeof ram); g_rr_state_loaded = true;
   CHECK(rr_gb_session_save(NULL, 0) == 512 && rr_gb_session_save(image, 1024) == 512 && image[0] == 's' && rr_gb_session_save(image, 100) == 0);
   /* a match's end. Free: written, the one before kept */
   start(true); CHECK(load() && load_clock());
   in_match = true; memset(ram, 'm', sizeof ram);
   CHECK(rr_gb_session_save_commit() && there(bak.c_str()));
   CHECK(saved('m'));
   /* the save can be read and not replaced (another program reads it): it stays, and the .bak keeps the one before until the new save has its place */
   start(true); CHECK(load() && load_clock());
   in_match = true; memset(ram, 'w', sizeof ram); put(bak.c_str(), "older");
   keep_in_place(sav.c_str());
   CHECK(!rr_gb_session_save_commit());
   free_place(sav.c_str());
   CHECK(saved('m') && holds(bak.c_str(), "older"));
   CHECK(rr_gb_session_save_commit() && saved('w') && fs::file_size(bak) == 512);
   memset(ram, 'm', sizeof ram); CHECK(rr_gb_session_save_commit());
   fs::remove(bak);
   /* held when the kit asked for it, free since: every seat started blank, so the end writes nothing; the host is told, a guest is not */
   start(true); hold(sav.c_str());
   CHECK(rr_gb_session_save(NULL, 0) == 0);
   let_go(sav.c_str());
   CHECK(load() && load_clock() && !game.persistence_load_failed);
   in_match = true; memset(ram, 'x', sizeof ram);
   notices = 0; guest = true; rr_gb_tell_held(); CHECK(!notices);
   CHECK(!rr_gb_session_save_commit() && !there(bak.c_str()));
   CHECK(saved('m'));
   /* one of the two held at the end only */
   for (int clock = 0; clock < 2; ++clock) {
      const std::string &file = clock ? rtc : sav;
      start(true); CHECK(load() && load_clock());
      in_match = true; memset(ram, 'x', sizeof ram); hold(file.c_str());
      CHECK(!rr_gb_session_save_commit());
      let_go(file.c_str());
      CHECK(!there(bak.c_str()));
      CHECK(saved('m'));
   }
   /* no file at the end: the match's save is a new one */
   start(false); fs::remove(sav); in_match = true; memset(ram, 'n', sizeof ram);
   CHECK(rr_gb_session_save_commit() && saved('n'));
#ifdef _WIN32
   /* the drive of the data folder is gone: not a new save */
   char letter = 'Z';
   while (letter > 'D' && GetLogicalDrives() >> (letter - 'A') & 1) letter--;
   g_persistence_dir = std::string(1, letter) + ":/datas/game";
   start(true);
   CHECK(!load() && !load_clock() && game.persistence_load_failed && g_rr_save_held);
#endif
   printf("%s\n", failures ? "FAILED" : "PASSED");
   return failures != 0;
}
'''


class GameBoyHeldSaveTests(unittest.TestCase):
    def test_a_held_save_is_never_replaced(self):
        try:
            from retrorecomp.core import toolchain
            cmake, generator = toolchain()
        except Exception as error:      # no compiler in this installation
            raise unittest.SkipTest(f'no C toolchain: {error}')
        from retrorecomp.platforms import build_executable, cmake_target_args
        notice = (NATIVE / 'hostkit/adapters/rrhk_save_held.inc').read_text(encoding='utf-8')
        source = '\n'.join((
            COMMON, BEFORE, part('static const struct { bool windowed; } ca', '#include "hostkit/adapters/rrhk_save_held.inc"'), notice,
            part('static unsigned g_rr_save_tries', '/* Interleaved stereo'),
            part("/* ---- the game's files ---- */", '/* One frame of the machine is the guest'), gameboy_host.held_saves(PINNED),
            part('static bool rr_gb_save_size_valid(', 'static bool rr_gb_session_save_put('),
            part('static bool rr_gb_session_save_commit(void) {', '/* What a frame may do outside the machine'), MAIN))
        with tempfile.TemporaryDirectory(prefix='rr-held-gb-') as folder:
            root = Path(folder)
            (root / 'harness.cpp').write_text(source, encoding='utf-8')
            (root / 'CMakeLists.txt').write_text(
                'cmake_minimum_required(VERSION 3.20)\nproject(HeldSave LANGUAGES C CXX)\nset(CMAKE_CXX_STANDARD 17)\n'
                f'add_executable(held harness.cpp "{(NATIVE / "platform_io.c").as_posix()}" "{(NATIVE / "save_set_aside.c").as_posix()}")\n'
                f'target_include_directories(held PRIVATE "{NATIVE.as_posix()}")\n', encoding='utf-8')
            for command in ([str(cmake), '-S', folder, '-B', f'{folder}/build', '-G', generator, *cmake_target_args()],
                            [str(cmake), '--build', f'{folder}/build', '--config', 'Release']):
                built = subprocess.run(command, capture_output=True, text=True, errors='replace')
                self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            (root / 'saves').mkdir()
            run = subprocess.run([str(build_executable(root / 'build', 'held')), (root / 'saves').as_posix()], capture_output=True, text=True, timeout=120)
            if 'SKIP' in run.stdout:
                self.skipTest('this account reads every file')
            self.assertEqual((run.returncode, run.stdout.strip()), (0, 'PASSED'), run.stderr)

    def test_the_pieces_are_staged_with_the_adapter(self):
        for machine in ('gb', 'gbc'):
            self.assertEqual(hostkit.adapter_includes(machine), ['adapters/rrhk_save_held.inc'])
        self.assertIn('rr_gb_tell_held();', part('static bool rr_gb_run_frame(', '\n}\n'))
        self.assertIn('g_rr_state_loaded = true;', part('static bool rr_gb_state_file(', '\n}\n'))


if __name__ == '__main__':
    unittest.main()
