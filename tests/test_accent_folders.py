"""A game in a folder whose name has an accent, or letters of another alphabet (Windows).

The engines of several machines open files by a UTF-8 path with narrow calls. The code page of the game's manifest (retrorecomp/metadata.py) makes
those calls read UTF-8. Three things are run on real files, with an authored program that carries a game's own resource script (no ROM, no window):
the narrow calls themselves; the settings file, which stays in the PC's own code page (rr_ini_get, rr_ini_set in native/platform_io.h) and is the same
as the one a program without that code page writes; and a save left in a misspelled folder by an earlier game (native/save_misspelled.h).
"""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

from retrorecomp.metadata import MANIFEST_XML, write_game_metadata

NATIVE = Path(__file__).resolve().parents[1] / 'native'
FOLDER = 'Été 日本'
CODE_PAGE = "<activeCodePage xmlns='http://schemas.microsoft.com/SMI/2019/WindowsSettings'>UTF-8</activeCodePage>"

PROGRAM = r'''
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <string>
#include <dirent.h>
#include "platform_io.h"
/* A disk that refuses the copy (RR_NO_FLUSH): what is not on the disk may not take the save's name. */
static int flush_asked(FILE *f) { return getenv("RR_NO_FLUSH") ? 0 : rr_flush_file(f); }
#define rr_flush_file flush_asked
#include "save_misspelled.h"
#undef rr_flush_file
#ifdef _WIN32
#include <direct.h>
#define make_folder(p) _mkdir(p)
#else
#include <sys/stat.h>
#define make_folder(p) mkdir(p, 0700)
#endif
static bool put(const std::string &path, const char *text) { FILE *f = fopen(path.c_str(), "wb"); if (!f) return false; fputs(text, f); return fclose(f) == 0; }
static std::string got(FILE *f) { char text[64] = {0}; if (!f) return "-"; const size_t n = fread(text, 1, 63, f); fclose(f); return std::string(text, n); }
/* Everything by narrow calls, from a folder spelled in UTF-8 as SDL_GetBasePath gives it. */
static int narrow(const std::string &base) {
   int bad = 0;
   const std::string folder = base + RR_SLASH "datas-\xc3\xa9", first = folder + RR_SLASH "\xe6\x97\xa5.tmp", last = folder + RR_SLASH "\xe6\x9c\xac.sav";
   bad |= make_folder(folder.c_str()) ? 1 : 0;
   bad |= put(first, "narrow") ? 0 : 2;
   bad |= rename(first.c_str(), last.c_str()) ? 4 : 0;
   bad |= got(fopen(last.c_str(), "rb")) == "narrow" ? 0 : 8;
   DIR *all = opendir(folder.c_str());
   bool listed = false;
   while (dirent *e = all ? readdir(all) : NULL) listed |= !strcmp(e->d_name, "\xe6\x9c\xac.sav");
   if (all) closedir(all);
   bad |= listed ? 0 : 16;
   const std::filesystem::path path(folder);                                 /* as the Game Boy's runtime takes its folder */
   std::ofstream((path / "stream.sav").string(), std::ios::binary) << "stream";
   bad |= got(fopen((folder + RR_SLASH "stream.sav").c_str(), "rb")) == "stream" ? 0 : 32;
   const char *variable = getenv("RR_ACCENT");                               /* the environment gives a path of the same spelling */
   bad |= variable && base == variable ? 0 : 64;
   return bad;
}
int main(int argc, char **argv) {
   if (argc < 3) return 1;
   const std::string what = argv[1];
#ifdef _WIN32
   int count = 0;
   wchar_t **wide = CommandLineToArgvW(GetCommandLineW(), &count);
   char path[4096], value[1200];
   if (!rr_to_utf8(wide[2], path, sizeof path)) return 1;
   if (what == "page") { printf("%u\n", GetACP()); return 0; }
   if (what == "recover") { printf("%d\n", rr_save_recover_page(wide[2], (unsigned)atoi(argv[3]))); return 0; }
   if (what == "open") { FILE *f = rr_save_open_recovered(path); const int why = errno; printf("%s\n", f ? got(f).c_str() : why == ENOENT ? "none" : "held"); return 0; }
   if (what == "set") { printf("%d\n", rr_ini_set(argc > 5 ? wide[5] : L"S", wide[3], argc > 4 ? wide[4] : NULL, wide[2])); return 0; }
   if (what == "get") {
      wchar_t text[300];
      const unsigned room = argc > 4 ? (unsigned)atoi(argv[4]) : 300;
      if (rr_ini_get(argc > 5 ? wide[5] : L"S", wide[3], L"d\u00e9faut", text, room, wide[2]) != (int)wcslen(text)) return 1;
      if (!rr_to_utf8(text, value, sizeof value)) return 1;
      for (const char *c = value; *c; c++) printf("%02x", (unsigned char)*c);
      printf("\n");
      return 0;
   }
#else
   const char *path = argv[2];
   if (what == "open") { FILE *f = rr_save_open_recovered(path); const int why = errno; printf("%s\n", f ? got(f).c_str() : why == ENOENT ? "none" : "held"); return 0; }
#endif
   if (what == "narrow") { printf("%d\n", narrow(path)); return 0; }
   return 1;
}
'''


class AccentFolderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from retrorecomp.core import toolchain
            cmake, generator = toolchain()
        except Exception as error:      # no compiler in this installation
            raise unittest.SkipTest(f'no C toolchain: {error}')
        from retrorecomp.metadata import _embeds_manifest
        from retrorecomp.platforms import build_executable, cmake_target_args
        if os.name == 'nt' and not _embeds_manifest():
            raise unittest.SkipTest('the Visual Studio fallback writes its own manifest')
        folder = tempfile.TemporaryDirectory(prefix='rr-accent-')
        cls.addClassCleanup(folder.cleanup)
        root = Path(folder.name)
        write_game_metadata(root, 'Authored Game', 'Authored Game.exe', light_phaser=False, icon=False)
        resources = (root / 'game_resources.rc').read_text(encoding='utf-8')
        # « before »: the same program without the code page, as a game made before 1.15.7
        without = '\n'.join(line for line in resources.splitlines() if 'activeCodePage' not in line)
        (root / 'before.rc').write_text(without, encoding='utf-8')
        (root / 'main.cpp').write_text(PROGRAM, encoding='utf-8')
        names = ('game', 'before') if os.name == 'nt' else ('game',)
        lines = ['cmake_minimum_required(VERSION 3.20)', 'project(Accent LANGUAGES C CXX RC)' if os.name == 'nt' else 'project(Accent LANGUAGES C CXX)',
                 'set(CMAKE_CXX_STANDARD 20)', f'include_directories("{NATIVE.as_posix()}")']
        for name in names:
            script = '' if os.name != 'nt' else 'game_resources.rc' if name == 'game' else 'before.rc'
            lines.append(f'add_executable({name} main.cpp "{(NATIVE / "platform_io.c").as_posix()}" {script})')
        (root / 'CMakeLists.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
        for command in ([str(cmake), '-S', str(root), '-B', str(root / 'build'), '-G', generator, *cmake_target_args()],
                        [str(cmake), '--build', str(root / 'build'), '--config', 'Release']):
            built = subprocess.run(command, capture_output=True, text=True, errors='replace')
            if built.returncode:
                raise AssertionError(built.stdout + built.stderr)
        cls.programs = {name: build_executable(root / 'build', name) for name in names}

    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix='rr-accent-')
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()

    def ask(self, program: str, *arguments, **environment) -> str:
        done = subprocess.run([str(self.programs[program]), *map(str, arguments)], capture_output=True, text=True, encoding='utf-8', errors='replace',
                              timeout=60, env={**os.environ, **environment})
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.strip()

    def utf8_page(self):
        """Skips on a Windows that ignores the manifest's line, and on a PC whose own code page is UTF-8 already."""
        if self.ask('game', 'page', '.') != '65001':
            self.skipTest('Windows 10 before version 1903')
        if self.ask('before', 'page', '.') == '65001':
            self.skipTest('this PC is in UTF-8 as a whole')

    def test_the_manifest_asks_for_utf8(self):
        self.assertEqual(MANIFEST_XML.count(CODE_PAGE), 1)

    def test_the_narrow_calls_find_the_folder(self):
        base = self.root / FOLDER
        base.mkdir()
        self.assertEqual(self.ask('game', 'narrow', base, RR_ACCENT=str(base)), '0')
        self.assertEqual({path.relative_to(self.root).as_posix() for path in self.root.rglob('*')},
                         {FOLDER, FOLDER + '/datas-é', FOLDER + '/datas-é/本.sav', FOLDER + '/datas-é/stream.sav'})
        if os.name == 'nt':
            self.utf8_page()
            other = self.root / 'before' / FOLDER
            other.mkdir(parents=True)
            self.assertNotEqual(self.ask('before', 'narrow', other, RR_ACCENT=str(other)), '0')
            self.assertEqual(list(other.iterdir()), [])     # the defect: nothing of it is in the game's folder

    @unittest.skipUnless(os.name == 'nt', 'the settings file of Windows')
    def test_the_settings_file_stays_in_the_code_page_of_the_pc(self):
        self.utf8_page()
        texts = {'device': 'Écouteurs (Realtek)', 'name': 'Manette 日本', 'plain': 'auto', 'long': 'é' * 200, 'empty': ''}
        for folder in ('plain', FOLDER):
            with self.subTest(folder=folder):
                (self.root / folder).mkdir()
                files = {program: self.root / folder / f'{program}.ini' for program in self.programs}
                for program, path in files.items():
                    for key, text in texts.items():
                        self.assertEqual(self.ask(program, 'set', path, key, text), '1')
                self.assertEqual(files['game'].read_bytes(), files['before'].read_bytes())
                for key in (*texts, 'absent'):
                    answers = {self.ask(program, 'get', path, key) for program in self.programs for path in files.values()}
                    self.assertEqual(len(answers), 1, (key, answers))
                    if key == 'absent':
                        self.assertEqual(bytes.fromhex(answers.pop()).decode(), 'défaut')
        # a file that a player saved in UTF-16 stays one; one written in UTF-8 (the PSXRecomp core before 1.15.7) is read as it was meant
        wide = self.root / 'wide.ini'
        wide.write_bytes('\ufeff[S]\r\nother=1\r\n'.encode('utf-16-le'))
        self.assertEqual(self.ask('game', 'set', wide, 'name', texts['name']), '1')
        self.assertIn('name=Manette 日本', wide.read_bytes().decode('utf-16'))
        self.assertEqual(bytes.fromhex(self.ask('game', 'get', wide, 'name')).decode(), texts['name'])
        utf8 = self.root / 'utf8.ini'
        utf8.write_bytes('[S]\r\nname=Écouteurs\r\n'.encode())
        self.assertEqual(bytes.fromhex(self.ask('game', 'get', utf8, 'name')).decode(), 'Écouteurs')

    def saves(self, name: str = FOLDER, page: str = 'cp1252') -> tuple[Path, Path]:
        """The save of a game in `name`, and where a game of before put it."""
        right = self.root / name / 'datas' / 'games' / 'g' / 'g.sav'
        # The five bytes that code page 1252 gives no letter are the control characters of the same number for Windows.
        wrong = ''.join(chr(byte) if page == 'cp1252' and byte in (0x81, 0x8D, 0x8F, 0x90, 0x9D) else bytes((byte,)).decode('cp1252')
                        for byte in name.encode()) if page == 'cp1252' else name.encode().decode(page)
        return right, self.root / wrong / 'datas' / 'games' / 'g' / 'g.sav'

    @staticmethod
    def write(path: Path, data: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    @unittest.skipUnless(os.name == 'nt', 'a path has one spelling elsewhere')
    def test_a_misspelled_save_is_copied_once(self):
        for name in (FOLDER, 'Ágúst', 'Игры'):
            with self.subTest(folder=name):
                right, wrong = self.saves(name)
                (self.root / name).mkdir()
                # none: nothing is made
                self.assertEqual(self.ask('game', 'recover', right, 1252), '1')
                self.assertEqual(list((self.root / name).iterdir()), [])
                # one: copied whole, the original as it was, nothing else left; a second start changes nothing
                self.write(wrong, b'progress')
                was = wrong.stat().st_mtime_ns
                for _ in range(2):
                    self.assertEqual(self.ask('game', 'recover', right, 1252), '1')
                    self.assertEqual((right.read_bytes(), wrong.read_bytes(), wrong.stat().st_mtime_ns), (b'progress', b'progress', was))
                    self.assertEqual([path.name for path in right.parent.iterdir()], ['g.sav'])
                    self.assertEqual(sorted(path.name for path in wrong.parent.iterdir()), ['g.sav', 'g.sav.copied'])
                self.assertEqual((wrong.parent / 'g.sav.copied').read_bytes(), b'')

    @unittest.skipUnless(os.name == 'nt', 'a path has one spelling elsewhere')
    def test_a_deleted_save_stays_deleted(self):
        right, wrong = self.saves()
        right.parents[3].mkdir()
        self.write(wrong, b'progress')
        self.assertEqual(self.ask('game', 'recover', right, 1252), '1')
        right.unlink()
        self.assertEqual(self.ask('game', 'recover', right, 1252), '1')
        self.assertFalse(right.exists())
        shutil.rmtree(right.parents[2])                                            # all of datas
        self.assertEqual(self.ask('game', 'recover', right, 1252), '1')
        self.assertFalse(right.exists())
        self.assertEqual(wrong.read_bytes(), b'progress')
        # the same when the right place had its own save at the first look
        for path in wrong.parent.glob('*.copied'):
            path.unlink()
        self.write(right, b'newer')
        self.assertEqual(self.ask('game', 'recover', right, 1252), '1')
        right.unlink()
        self.assertEqual(self.ask('game', 'recover', right, 1252), '1')
        self.assertFalse(right.exists())

    @unittest.skipUnless(os.name == 'nt', 'a path has one spelling elsewhere')
    def test_the_newer_of_two_saves_wins_once(self):
        for age, mine, theirs, wins in ((-60, b'here', b'there', b'here'), (0, b'here', b'there', b'here'), (60, b'here', b'there', b'there'),
                                        (60, b'same', b'same', b'same'), (60, b'here', b'', b'here')):
            with self.subTest(age=age, theirs=theirs), tempfile.TemporaryDirectory(prefix='rr-accent-') as folder:
                self.root = Path(folder).resolve()
                right, wrong = self.saves()
                self.write(right, mine)
                self.write(wrong, theirs)
                kept = {'g.sav.bak': b'a match', 'g.sav.older-1': b'before'}       # names that are taken are left alone
                for name, data in kept.items():
                    (right.parent / name).write_bytes(data)
                at = right.stat().st_mtime
                os.utime(right, (at, at))
                os.utime(wrong, (at + age, at + age))
                self.assertEqual(self.ask('game', 'recover', right, 1252), '1')
                expected = {**kept, 'g.sav': wins, **({'g.sav.older-2': mine} if wins == b'there' else {})}
                self.assertEqual({path.name: path.read_bytes() for path in right.parent.iterdir()}, expected)
                self.assertEqual({path.name: path.read_bytes() for path in wrong.parent.iterdir()}, {'g.sav': theirs, 'g.sav.copied': b''})
                # only once: the misspelled one written again by an old game is not looked at
                self.write(wrong, b'later')
                os.utime(wrong, (at + 600, at + 600))
                self.assertEqual(self.ask('game', 'recover', right, 1252), '1')
                self.assertEqual(right.read_bytes(), wins)

    @unittest.skipUnless(os.name == 'nt', 'a path has one spelling elsewhere')
    def test_a_save_set_aside_by_its_machine_is_not_copied_again(self):
        """The Game Boy Advance sets a save it cannot use aside: the misspelled one came back, and was set aside, at each start."""
        right, wrong = self.saves()
        right.parents[3].mkdir()
        self.write(wrong, b'too large')
        for _ in range(3):
            self.assertEqual(self.ask('game', 'recover', right, 1252), '1')
            if right.exists():
                right.rename(right.with_name(f'g.sav.unusable-{len(list(right.parent.iterdir()))}'))
        self.assertEqual([path.name for path in right.parent.iterdir()], ['g.sav.unusable-1'])

    @unittest.skipUnless(os.name == 'nt', 'a path has one spelling elsewhere')
    def test_a_folder_that_refuses_the_empty_file(self):
        """The game starts with its save, and looks again at its next start."""
        right, wrong = self.saves()
        right.parents[3].mkdir()
        self.write(wrong, b'progress')
        who = os.environ['USERDOMAIN'] + '\\' + os.environ['USERNAME']
        denied = subprocess.run(['icacls', str(wrong.parent), '/deny', who + ':(WD,AD)'], capture_output=True)
        try:
            try:
                (wrong.parent / 'x').write_bytes(b'')
                self.skipTest('this folder cannot be made read-only here')
            except PermissionError:
                self.assertEqual(denied.returncode, 0)
            self.assertEqual(self.ask('game', 'recover', right, 1252), '1')
            self.assertEqual(right.read_bytes(), b'progress')
            right.write_bytes(b'played on')                                        # newer: it stays
            self.assertEqual(self.ask('game', 'recover', right, 1252), '1')
            self.assertEqual(right.read_bytes(), b'played on')
            self.assertEqual([path.name for path in right.parent.iterdir()], ['g.sav'])
        finally:
            subprocess.run(['icacls', str(wrong.parent), '/remove:d', who], capture_output=True)

    @unittest.skipUnless(os.name == 'nt', 'a path has one spelling elsewhere')
    def test_a_copy_that_is_not_on_the_disk_takes_no_name(self):
        right, wrong = self.saves()
        right.parents[3].mkdir()
        self.write(wrong, b'progress')
        self.assertEqual(self.ask('game', 'recover', right, 1252, RR_NO_FLUSH='1'), '0')
        self.assertEqual(list(right.parent.iterdir()), [])
        self.assertEqual([path.name for path in wrong.parent.iterdir()], ['g.sav'])
        self.write(right, b'older')
        os.utime(right, (1e9, 1e9))
        self.assertEqual(self.ask('game', 'recover', right, 1252, RR_NO_FLUSH='1'), '0')
        self.assertEqual({path.name: path.read_bytes() for path in right.parent.iterdir()}, {'g.sav': b'older'})

    @unittest.skipUnless(os.name == 'nt', 'the settings file of Windows')
    def test_a_settings_value_is_cut_as_before(self):
        self.utf8_page()
        path = self.root / 'cut.ini'
        path.write_bytes('[S]\r\ndevice=Écouteurs\r\n'.encode('cp1252'))
        for room in (1, 2, 5, 9, 10, 11):
            answers = [bytes.fromhex(self.ask(program, 'get', path, 'device', room)).decode() for program in ('before', 'game')]
            self.assertEqual(answers, ['Écouteurs'[:room - 1]] * 2, room)

    @unittest.skipUnless(os.name == 'nt', 'the settings file of Windows')
    def test_a_settings_name_with_an_accent_is_found_as_before(self):
        self.utf8_page()
        path = self.root / 'names.ini'
        path.write_bytes('[Écran]\r\nü=é\r\nplain=1\r\n'.encode('cp1252'))
        for key, value in (('ü', 'é'), ('plain', '1'), ('à', 'défaut')):
            for program in ('before', 'game'):
                self.assertEqual(bytes.fromhex(self.ask(program, 'get', path, key, 300, 'Écran')).decode(), value, (program, key))
        twin = self.root / 'twin.ini'
        twin.write_bytes(path.read_bytes())
        for program, file in (('before', path), ('game', twin)):
            self.assertEqual(self.ask(program, 'set', file, 'ü', 'plain now', 'Écran'), '1')
            self.assertEqual(self.ask(program, 'set', file, 'clé', 'ö', 'Écran'), '1')
        self.assertEqual(twin.read_bytes(), path.read_bytes())
        self.assertEqual(twin.read_bytes().count('ü='.encode('cp1252')), 1)

    @unittest.skipUnless(os.name == 'nt', 'a path has one spelling elsewhere')
    def test_what_is_never_recovered(self):
        right, wrong = self.saves()
        self.write(wrong, b'progress')
        right.parents[3].mkdir()
        self.assertEqual(self.ask('game', 'recover', right, 65001), '1')           # a PC in UTF-8 as a whole: one spelling
        self.assertEqual(self.ask('game', 'recover', right, 0), '1')               # its code page is not known
        self.assertEqual(self.ask('game', 'recover', right, 932), '1')             # no text there: no game could write by it
        self.assertFalse(right.exists())
        plain = self.root / 'plain' / 'datas' / 'g.sav'                            # ASCII: never two spellings, no folder made
        self.assertEqual(self.ask('game', 'recover', plain, 1252), '1')
        self.assertFalse((self.root / 'plain').exists())
        self.write(wrong.parent / 'folder.sav' / 'x', b'')                         # a folder of that name is no save
        self.assertEqual(self.ask('game', 'recover', right.parent / 'folder.sav', 1252), '1')
        self.assertFalse(right.parent.exists())

    @unittest.skipUnless(os.name == 'nt', 'a path has one spelling elsewhere')
    def test_a_save_that_cannot_be_copied_is_held(self):
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.CreateFileW.restype = wintypes.HANDLE
        kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        right, wrong = self.saves()
        self.write(wrong, b'progress')
        right.parents[3].mkdir()
        handle = kernel.CreateFileW(str(wrong), 0x80000000, 0, None, 3, 0, None)   # read, shared with nobody
        try:
            self.assertEqual(self.ask('game', 'recover', right, 1252), '0')
            self.assertFalse(right.exists())
            self.assertEqual(list(right.parent.iterdir()), [])
            self.write(right, b'older')                                            # the newer one is wanted there too: not hidden by the next save
            os.utime(right, (1e9, 1e9))
            self.assertEqual(self.ask('game', 'recover', right, 1252), '0')
            self.assertEqual(right.read_bytes(), b'older')
            right.unlink()
        finally:
            kernel.CloseHandle(handle)
        wrong.chmod(0o444)                                                         # a read-only original: a save that can be written
        try:
            self.assertEqual(self.ask('game', 'recover', right, 1252), '1')
            right.write_bytes(b'written again')
            self.assertEqual(wrong.read_bytes(), b'progress')
        finally:
            wrong.chmod(0o666)

    @unittest.skipUnless(os.name == 'nt', 'a path has one spelling elsewhere')
    def test_the_program_recovers_in_the_code_page_of_the_pc(self):
        """As the Game Boy opens its save: the page of this PC, and never by a program that still uses the misspelled file itself."""
        self.utf8_page()
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'SYSTEM\CurrentControlSet\Control\Nls\CodePage') as key:
            page = winreg.QueryValueEx(key, 'ACP')[0]
        try:
            right, wrong = self.saves('Été', 'cp' + page)
        except (UnicodeDecodeError, LookupError):
            self.skipTest('the name has no other spelling in the code page of this PC')
        self.write(wrong, b'progress')
        right.parents[3].mkdir()
        self.assertEqual(self.ask('before', 'open', right), 'progress')            # the game of before, or of an older Windows
        self.assertFalse(right.exists())
        self.assertEqual(self.ask('game', 'open', right), 'progress')
        self.assertEqual(right.read_bytes(), b'progress')

    def test_no_save_is_still_no_save(self):
        (self.root / FOLDER).mkdir()
        self.assertEqual(self.ask('game', 'open', self.root / FOLDER / 'g.sav'), 'none')
        self.assertEqual(self.ask('game', 'open', self.root / 'absent' / 'g.sav'), 'none')
        self.write(self.root / FOLDER / 'g.sav', b'mine')
        self.assertEqual(self.ask('game', 'open', self.root / FOLDER / 'g.sav'), 'mine')

    def test_the_machines_that_had_the_defect_use_it(self):
        adapter = (NATIVE / 'hostkit/adapters/rrhk_gb.inc').read_text(encoding='utf-8')
        opening = adapter[adapter.index('static FILE *rr_gb_open_save('):]
        self.assertIn('rr_save_open_recovered((const char *)path)', opening[:opening.index('\n}\n')])
        self.assertIn('rr_save_recover(g_save_path)', (NATIVE / 'gba_machine.cpp').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
