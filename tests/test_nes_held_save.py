"""A NES save that another program holds when the game starts (native/save_read.h): the game plays, and the file is never replaced. One that is
not the cartridge's (another size) is set aside whole (native/save_set_aside.h), and the game saves again.

The engine's own save file, as a conversion patches it (nes_runtime.adapt_saves), and the end of a match (SESSION_COMMIT) are built with an
authored stand-in for the cartridge's memory and run on real files (no ROM, no window). Skipped without the pinned engine.
"""
import unittest
from pathlib import Path

from retrorecomp import hostkit, nes_runtime
from tests import test_held_saves as held

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / '.deps' / 'nesrecomp' / 'runner' / 'cyc' / 'cyc_save.inc'

# The cartridge's memory (region 0) and the Datach's (region 1), and what cyc_host.c gives the save file.
MACHINE = r'''
static uint8_t memory[2][65536];
static size_t sizes[2] = {8, 4};
static size_t cyc_nvram_size(unsigned region) { return sizes[region]; }
static bool cyc_nvram_export(unsigned region, void *out, size_t n) { if (n != sizes[region]) return false; memcpy(out, memory[region], n); return true; }
static bool cyc_nvram_import(unsigned region, const void *in, size_t n) { if (n != sizes[region]) return false; memcpy(memory[region], in, n); return true; }
static bool allowed = true;
static void rr_nes_saves_allowed(bool on) { allowed = on; }
static bool rr_nes_saves_blocked(void) { return !allowed; }
static char retro_games_dir[4096];
static int retro_auto_save;
static uint8_t *retro_initial_save;
static size_t retro_initial_size;
'''

MAIN = r'''
static char cartridge[1100], datach[1100], backup[1100];
static double now_s(void) {
#ifdef _WIN32
   return GetTickCount64() / 1000.0;
#else
   struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec + t.tv_nsec / 1e9;
#endif
}
/* the file let go half a second from now, while the game is starting */
#ifdef _WIN32
static DWORD WINAPI later(void *path) { Sleep(500); let_go(path); return 0; }
static void let_go_later(char *path) { CloseHandle(CreateThread(NULL, 0, later, path, 0, NULL)); }
#else
static void let_go_later(char *path) { if (!fork()) { usleep(500000); let_go(path); _exit(0); } }
#endif
static void power_on(void) {      /* a new process: a blank cartridge, nothing held yet */
   memset(memory, 0, sizeof memory);
   memset(save_hold, 0, sizeof save_hold);
   save_start_tries = RR_SAVE_TRIES;
   allowed = true;
}
int main(int argc, char **argv) {
   static uint8_t blank[8];
   if (argc < 2) return 2;
   snprintf(cartridge, sizeof cartridge, "%s/game.sav", argv[1]);
   snprintf(datach, sizeof datach, "%s/datach.sav", argv[1]);
   snprintf(backup, sizeof backup, "%s.bak", cartridge);
   snprintf(retro_games_dir, sizeof retro_games_dir, "%s", argv[1]);
   retro_auto_save = 1; retro_initial_save = blank; retro_initial_size = 8;
   retro_commit_file = cartridge;
   if (!can_hold(cartridge)) { printf("SKIP\n"); return 0; }

   /* no file: the game starts, a cartridge left blank makes none, the first save makes it, the next start reads it */
   power_on();
   CHECK(save_load(cartridge, 0) && !save_hold[0].held && !rr_nes_saves_refused());
   CHECK(save_write(cartridge, 0) && !there(cartridge));
   memcpy(memory[0], "progress", 8);
   CHECK(save_write(cartridge, 0) && holds(cartridge, "progress"));
   power_on();
   CHECK(save_load(cartridge, 0) && !memcmp(memory[0], "progress", 8) && !rr_nes_saves_refused());
   memcpy(memory[0], "progres2", 8);
   CHECK(save_write(cartridge, 0) && holds(cartridge, "progres2"));

   /* a file of another size (empty, short, long) is set aside whole, the player is told, and the game starts blank and saves again */
   static const char *const sizes_met[] = {"", "prog", "progress and more"};
   for (unsigned i = 0; i < 3; i++) {
      char aside[1200];
      snprintf(aside, sizeof aside, "%s.unusable-%u", cartridge, i + 1);
      put(cartridge, sizes_met[i]);
      power_on();
      CHECK(!rr_nes_save_aside());
      CHECK(save_load(cartridge, 0) && !save_hold[0].held && rr_nes_save_aside() && !rr_nes_saves_refused());
      CHECK(!there(cartridge) && holds(aside, sizes_met[i]) && !memcmp(memory[0], blank, 8));
      CHECK(save_write(cartridge, 0) && !there(cartridge));      /* nothing saved in this run: no file */
      memcpy(memory[0], "new game", 8);
      CHECK(save_write(cartridge, 0) && holds(cartridge, "new game") && holds(aside, sizes_met[i]));
      power_on();
      CHECK(save_load(cartridge, 0) && !rr_nes_save_aside() && !memcmp(memory[0], "new game", 8));
   }
   /* the Datach's own file the same way, the cartridge's beside it untouched */
   {
      char aside[1200];
      snprintf(aside, sizeof aside, "%s.unusable-1", datach);
      put(datach, "too long");
      power_on();
      CHECK(save_load(cartridge, 0) && save_load(datach, 1) && !save_hold[0].aside && save_hold[1].aside && rr_nes_save_aside());
      CHECK(!there(datach) && holds(aside, "too long") && holds(cartridge, "new game") && !memcmp(memory[0], "new game", 8));
      memcpy(memory[1], "card", 4);
      CHECK(save_write(datach, 1) && holds(datach, "card"));
      remove(datach);
   }
   /* a file of another size that cannot be moved (another program reads it) is left alone for the run, like one that cannot be read */
   put(cartridge, "prog");
   power_on();
   keep_in_place(cartridge);
   CHECK(save_load(cartridge, 0) && save_hold[0].held && !rr_nes_save_aside() && rr_nes_saves_refused() == 1);
   free_place(cartridge);
   memcpy(memory[0], "new game", 8);
   CHECK(save_write(cartridge, 0) && holds(cartridge, "prog"));
   CHECK(!rr_nes_session_save_commit() && holds(cartridge, "prog") && !there(backup));

   /* every size a cartridge of the console keeps, as the game of before wrote it (its memory, byte for byte): read, never set aside */
   {
      static const size_t kept[] = {128, 256, 512, 1024, 1152, 2048, 4096, 8192, 8320, 9216, 16384, 32768, 33792, 65536};
      for (unsigned i = 0; i < sizeof kept / sizeof *kept; i++) {
         sizes[0] = kept[i];
         FILE *f = fopen(cartridge, "wb");
         for (size_t k = 0; k < kept[i]; k++) fputc((int)(k * 7 + i) & 255, f);
         fclose(f);
         power_on();
         CHECK(save_load(cartridge, 0) && !rr_nes_save_aside() && !rr_nes_saves_refused());
         bool same = true;
         for (size_t k = 0; k < kept[i]; k++) same = same && memory[0][k] == ((k * 7 + i) & 255);
         CHECK(same && there(cartridge));
      }
      sizes[0] = 8;
   }

   /* held for the whole start: the game starts on a blank cartridge, the player is told once, nothing is written once the file is free */
   put(cartridge, "progress");
   power_on();
   hold(cartridge);
   double start = now_s();
   CHECK(save_load(cartridge, 0));
   CHECK(now_s() - start > 1.5 && now_s() - start < 4.0);
   let_go(cartridge);
   CHECK(save_hold[0].held && rr_nes_saves_refused() == 1 && !memcmp(memory[0], blank, 8));
   memcpy(memory[0], "new game", 8);
   CHECK(save_write(cartridge, 0) && holds(cartridge, "progress"));
   CHECK(!rr_nes_session_save_commit() && holds(cartridge, "progress") && !there(backup));      /* a match's end, on the host's PC */
   CHECK(allowed);                       /* alone (a phone's player who leaves the screen): the game goes on saving after */
   allowed = false;                      /* in a match the kit has blocked the saves: still blocked after its end, until the kit says */
   CHECK(!rr_nes_session_save_commit() && holds(cartridge, "progress") && !allowed);

   /* let go in time: read as if nothing had happened, and saved as ever */
   power_on();
   hold(cartridge);
   let_go_later(cartridge);
   CHECK(save_load(cartridge, 0) && !save_hold[0].held && !memcmp(memory[0], "progress", 8));

   /* the two files of a start share the two seconds; the one that is free is read and written */
   put(datach, "card");
   power_on();
   hold(cartridge);
   start = now_s();
   CHECK(save_load(cartridge, 0) && save_load(datach, 1));
   CHECK(now_s() - start < 4.0);
   let_go(cartridge);
   CHECK(save_hold[0].held && !save_hold[1].held && !memcmp(memory[1], "card", 4));
   memcpy(memory[1], "CARD", 4);
   CHECK(save_write(cartridge, 0) && save_write(datach, 1) && holds(cartridge, "progress") && holds(datach, "CARD"));
   power_on();
   hold(datach);
   start = now_s();
   CHECK(save_load(datach, 1) && save_load(datach, 1));      /* two held files, one after the other */
   CHECK(now_s() - start < 4.0);
   let_go(datach);

   /* a match's end: held only then, the file stays and the host is told; free, it is replaced and the one before is kept */
   power_on();
   CHECK(save_load(cartridge, 0));
   memcpy(memory[0], "matchend", 8);
   hold(cartridge);
   CHECK(!rr_nes_session_save_commit());
   let_go(cartridge);
   CHECK(holds(cartridge, "progress") && !there(backup));
   allowed = false;
   CHECK(rr_nes_session_save_commit() && holds(cartridge, "matchend") && holds(backup, "progress"));
   CHECK(!allowed);
   CHECK(rr_nes_session_save_commit() && holds(backup, "progress"));                         /* already equal: left alone */
   /* the save can be read and not replaced: it stays, and the .bak keeps the one before until the new save has its place */
   memcpy(memory[0], "matchtwo", 8);
   keep_in_place(cartridge);
   CHECK(!rr_nes_session_save_commit());
   free_place(cartridge);
   CHECK(holds(cartridge, "matchend") && holds(backup, "progress"));
   CHECK(rr_nes_session_save_commit() && holds(cartridge, "matchtwo") && holds(backup, "matchend"));
   memcpy(memory[0], "matchend", 8);
   CHECK(rr_nes_session_save_commit());

   /* a guest writes nothing of its own */
   power_on();
   CHECK(save_load(cartridge, 0));
   memcpy(memory[0], "hostsave", 8);
   allowed = false;
   CHECK(save_write(cartridge, 0) && holds(cartridge, "matchend"));
   printf("%s\n", failures ? "FAILED" : "PASSED");
   return failures != 0;
}
'''


class NesHeldSaveTests(unittest.TestCase):
    @unittest.skipUnless(ENGINE.is_file(), 'the pinned NES engine is not here')
    def test_the_file_is_never_replaced(self):
        held.HeldSaveTests.setUpClass.__func__(type(self))      # the C toolchain, or a skip
        saves = nes_runtime.adapt_saves(ENGINE.read_text(encoding='utf-8'))
        extra = '#ifndef _WIN32\n#include <time.h>\n#endif\n'
        held.HeldSaveTests.check(self, '#define _GNU_SOURCE\n' + held.COMMON + extra + MACHINE + saves + nes_runtime.SESSION_COMMIT + MAIN)

    @unittest.skipUnless(ENGINE.is_file(), 'the pinned NES engine is not here')
    def test_a_save_is_written_beside_its_file_then_put_in_place(self):
        saves = nes_runtime.adapt_saves(ENGINE.read_text(encoding='utf-8'))
        write = saves[saves.index('static bool save_write('):]
        self.assertNotIn('fopen(', write.replace('save_fdopen(', ''))
        self.assertLess(write.index('save_open(temporary)'), write.index('rr_nes_replace(temporary,path)'))     # Windows
        self.assertLess(write.index('save_flush(fd)'), write.index('rename(temporary,path)'))                       # Linux

    def test_the_player_is_told_and_the_kit_knows(self):
        adapter = (ROOT / 'native/hostkit/adapters/rrhk_nes.c').read_text(encoding='utf-8')
        frame = adapter[adapter.index('static void before_frame('):]
        # Every frame (rrhk_save_held is forgotten when the kit opens its last session), and « whole »: a state holds the battery RAM.
        self.assertIn('rrc_save_held_notice(rr_nes_saves_refused(), true);', frame[:frame.index('\n}\n')])
        self.assertIn('.before_frame = before_frame', adapter)
        self.assertEqual(hostkit.adapter_includes('nes'), ['adapters/rrhk_save_held.inc'])
        # A file set aside: the kit says it (« Save unreadable: set aside »).
        self.assertIn('.save_notice = save_notice', adapter)
        self.assertIn('rrc_save_aside_notice(rr_nes_save_aside()', adapter)


if __name__ == '__main__':
    unittest.main()
