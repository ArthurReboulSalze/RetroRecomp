"""A NES game in a folder whose name has an accent, or letters of another alphabet, keeps its cartridge's save (native/nes_open.h).

The engine opened, wrote and renamed the file by calls that Windows reads in the PC's own code page: no save was ever written there. The engine's
save file as a conversion patches it, and the end of a match, run on real files in such folders (no ROM, no window). Skipped without the pinned engine.
"""
import os
import re
import tempfile
import unittest
from pathlib import Path

from retrorecomp import nes_machine, nes_runtime
from tests import test_held_saves as held
from tests.test_nes_held_save import ENGINE, MACHINE

MAIN = r'''
#ifndef _WIN32
#include <dirent.h>
#endif
static bool file_is(const char *path, const char *text) {
   wchar_t wide[1200]; char got[64] = {0};
   FILE *f = rr_from_utf8(path, wide, 1200) ? rr_fopen(wide, L"rb") : NULL;
   const size_t n = f ? fread(got, 1, sizeof got - 1, f) : 0;
   if (f) fclose(f);
   return f && n == strlen(text) && !memcmp(got, text, n);
}
static bool file_there(const char *path) { wchar_t wide[1200]; return rr_from_utf8(path, wide, 1200) && rr_exists(wide); }
static int files_of(const char *folder) {      /* no temporary file is left behind */
   int n = 0;
#ifdef _WIN32
   wchar_t wide[1200]; WIN32_FIND_DATAW found;
   rr_from_utf8(folder, wide, 1200); rr_wide_append(wide, 1200, L"\\*");
   HANDLE all = FindFirstFileW(wide, &found);
   if (all == INVALID_HANDLE_VALUE) return -1;
   do n += wcscmp(found.cFileName, L".") && wcscmp(found.cFileName, L".."); while (FindNextFileW(all, &found));
   FindClose(all);
#else
   DIR *all = opendir(folder);
   if (!all) return -1;
   for (struct dirent *e; (e = readdir(all));) n += strcmp(e->d_name, ".") && strcmp(e->d_name, "..");
   closedir(all);
#endif
   return n;
}
static void power_on(void) {
   memset(memory, 0, sizeof memory); memset(save_hold, 0, sizeof save_hold);
   save_start_tries = RR_SAVE_TRIES; allowed = true;
}
int main(int argc, char **argv) {
   static const char *const names[] = {"plain", "\xc3\x89t\xc3\xa9", "\xe6\x97\xa5\xe6\x9c\xac", "\xd0\x98\xd0\xb3\xd1\x80\xd1\x8b", "\xf0\x9f\x8e\xae"};
   static uint8_t blank[8];
   if (argc < 2) return 2;
   retro_auto_save = 1; retro_initial_save = blank; retro_initial_size = 8;
   for (size_t i = 0; i < sizeof names / sizeof *names; i++) {
      const int before = failures;
      char folder[1000], cartridge[1100], datach[1100], backup[1100], other[1100];
      wchar_t wide[1200];
      snprintf(folder, sizeof folder, "%s/%s", argv[1], names[i]);
      CHECK(rr_from_utf8(folder, wide, 1200) && rr_mkdir(wide));
      snprintf(retro_games_dir, sizeof retro_games_dir, "%s", folder);
      snprintf(cartridge, sizeof cartridge, "%s" RR_SLASH "games" RR_SLASH "game.sav", folder);
      snprintf(datach, sizeof datach, "%s" RR_SLASH "games" RR_SLASH "datach.sav", folder);
      snprintf(other, sizeof other, "%s" RR_SLASH "games", folder);
      snprintf(backup, sizeof backup, "%s.bak", cartridge);
      retro_commit_file = cartridge; retro_commit_datach = datach;

      /* the first launch makes the folder and the file, the next one reads it, the save after replaces it */
      power_on();
      CHECK(save_load(cartridge, 0) && !rr_nes_saves_refused());
      memcpy(memory[0], "progress", 8);
      CHECK(save_write(cartridge, 0) && file_is(cartridge, "progress"));
      power_on();
      CHECK(save_load(cartridge, 0) && !memcmp(memory[0], "progress", 8));
      memcpy(memory[0], "progres2", 8);
      CHECK(save_write(cartridge, 0) && file_is(cartridge, "progres2"));
      /* the Datach's own save, beside it */
      CHECK(save_load(datach, 1));
      memcpy(memory[1], "card", 4);
      CHECK(save_write(datach, 1) && file_is(datach, "card"));
      memset(memory[1], 0, 4);
      CHECK(save_load(datach, 1) && !memcmp(memory[1], "card", 4));
      CHECK(files_of(other) == 2);
      /* the end of a match: the save before it is kept as .bak */
      memcpy(memory[0], "matchend", 8);
      CHECK(rr_nes_session_save_commit() && file_is(cartridge, "matchend") && file_is(backup, "progres2"));
      CHECK(files_of(other) == 3);
      /* a file of another size is set aside beside it */
      CHECK(rr_from_utf8(cartridge, wide, 1200));
      FILE *f = rr_fopen(wide, L"wb");
      if (f) { fputs("short", f); fclose(f); }
      power_on();
      snprintf(other, sizeof other, "%s.unusable-1", cartridge);
      CHECK(save_load(cartridge, 0) && rr_nes_save_aside() && !file_there(cartridge) && file_is(other, "short"));
      snprintf(other, sizeof other, "%s" RR_SLASH "games", folder);
      /* a save that cannot take its place leaves the one there, and no temporary file */
      power_on();
      CHECK(rr_mkdir(wide));
      memcpy(memory[0], "refused!", 8);
      CHECK(!save_write(cartridge, 0) && file_there(cartridge) && files_of(other) == 4);
      /* the two saves have to be two files */
      CHECK(save_paths_distinct(cartridge, datach) && !save_paths_distinct(cartridge, cartridge) && save_paths_distinct(NULL, datach));
#ifdef _WIN32
      char upper[1100];
      snprintf(upper, sizeof upper, "%s\\games\\GAME.SAV", folder);
      CHECK(!save_paths_distinct(cartridge, upper));
#endif
      if (failures > before) printf("in folder %u\n", (unsigned)i);
   }
   /* a path that is not UTF-8 is no missing file: nothing would be known of the save there */
#ifdef _WIN32
   power_on();
   CHECK(save_load("\xe9t\xe9.sav", 0) && save_hold[0].held);
#endif
   printf("%s\n", failures ? "FAILED" : "PASSED");
   return failures != 0;
}
'''


# A save of 1.15.6 can be in the misspelled folder: its narrow calls wrote there when a Game Boy game beside it had made that folder. This program has no
# manifest, as on a Windows that ignores the code page: the NES opens its save by its wide path there too, so it looks all the same.
RECOVER = held.MISSPELLED + MAIN[:MAIN.index('int main(')] + r'''
int main(int argc, char **argv) {
   static uint8_t blank[8];
   char cartridge[1100], gone[] = "?:\\datas\\games\\game.sav";
   wchar_t right[1200], mark[1200];
   if (argc < 2) return 2;
   retro_auto_save = 1; retro_initial_save = blank; retro_initial_size = 8;
   snprintf(cartridge, sizeof cartridge, "%s\\\xc3\x89t\xc3\xa9\\datas\\games\\game.sav", argv[1]);
   CHECK(rr_from_utf8(cartridge, right, 1200));
   if (!leave_misspelled(cartridge, "progress")) { printf("one spelling only on this PC\nPASSED\n"); return 0; }
   swprintf(mark, 1200, L"%ls.copied", wrong);
   /* held by another program: the game plays without it and writes nothing that would hide it */
   hold_misspelled();
   power_on(); save_start_tries = 2;
   CHECK(save_load(cartridge, 0) && save_hold[0].held && rr_nes_saves_refused() == 1 && !rr_exists(right) && !rr_exists(mark));
   save_write(cartridge, 0);
   CHECK(!rr_exists(right));
   let_go(NULL);
   /* free: found, once */
   power_on();
   CHECK(save_load(cartridge, 0) && !rr_nes_saves_refused() && !memcmp(memory[0], "progress", 8) && file_is(cartridge, "progress") && rr_exists(mark));
   rr_remove(right);
   power_on();
   CHECK(save_load(cartridge, 0) && !rr_nes_saves_refused() && !memory[0][0] && !rr_exists(right) && rr_exists(wrong));
   /* a drive that is gone is not « no save » */
   const DWORD drives = GetLogicalDrives();
   for (int letter = 25; letter > 1; letter--) if (!(drives >> letter & 1)) { gone[0] = (char)('A' + letter); break; }
   power_on();
   CHECK(gone[0] == '?' || (save_load(gone, 0) && save_hold[0].held));
   printf("%s\n", failures ? "FAILED" : "PASSED");
   return failures != 0;
}
'''


@unittest.skipUnless(ENGINE.is_file(), 'the pinned NES engine is not here')
class NesAccentSaveTests(unittest.TestCase):
    def test_the_save_is_kept_in_every_folder(self):
        held.HeldSaveTests.setUpClass.__func__(type(self))      # the C toolchain, or a skip
        saves = nes_runtime.adapt_saves(ENGINE.read_text(encoding='utf-8'))
        held.HeldSaveTests.check(self, '#define _GNU_SOURCE\n' + held.COMMON + MACHINE + saves + nes_runtime.SESSION_COMMIT + MAIN)

    @unittest.skipUnless(os.name == 'nt', 'a path has one spelling elsewhere')
    def test_a_save_in_the_misspelled_folder_is_found(self):
        held.HeldSaveTests.setUpClass.__func__(type(self))
        saves = nes_runtime.adapt_saves(ENGINE.read_text(encoding='utf-8'))
        held.HeldSaveTests.check(self, '#define _GNU_SOURCE\n' + held.COMMON + MACHINE + saves + nes_runtime.SESSION_COMMIT + RECOVER)

    def test_no_file_is_opened_by_a_narrow_path(self):
        """The host and the machine's sources as a conversion writes them: the miss log, the RAM trace, the pictures and the traces too."""
        engine = ENGINE.parents[2]
        with tempfile.TemporaryDirectory(prefix='rr-nes-open-') as folder:
            project = Path(folder)
            nes_runtime.prepare_host(project, engine, '0' * 64, 'T', mapper=0)
            machine = next(project.rglob('cyc_png.c')).parent
            written = {path.name: path.read_text(encoding='utf-8') for path in
                       (project / 'cyc_host.c', project / 'cyc_save.inc', machine / 'cyc_png.c', machine / 'hw_mapper.c')}
        for name, text in written.items():
            with self.subTest(file=name):
                self.assertEqual(re.findall(r'\bfopen\(|\bMoveFileExA\b|\b_open\(|\b_fullpath\(', text), [])
                self.assertIn('nes_open.h', text)
        self.assertIn('argv = retro_arguments(&argc, argv);', written['cyc_host.c'])

    def test_how_a_file_is_opened_is_no_part_of_a_quick_state(self):
        with tempfile.TemporaryDirectory(prefix='rr-nes-open-') as folder:
            keys = []
            for name, opened in (('now', nes_machine._open_by_utf8), ('before', lambda _name, data: data)):
                kept, nes_machine._open_by_utf8 = nes_machine._open_by_utf8, opened
                try:
                    keys.append((nes_machine.prepare_machine(Path(folder) / name, ENGINE.parents[2]) / 'nes_state_abi.h').read_text())
                finally:
                    nes_machine._open_by_utf8 = kept
        self.assertEqual(*keys)
        self.assertTrue(re.search(r'"[0-9a-f]{64}"', keys[0]))


if __name__ == '__main__':
    unittest.main()
