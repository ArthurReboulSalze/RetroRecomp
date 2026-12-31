"""The Sega Saturn's graphics page: the finer picture is the player's choice, off by default, and shown at the size it has."""
import importlib.util
import re
import sys
import tempfile
import unittest
from pathlib import Path

from retrorecomp import saturn_guns

ROOT = Path(__file__).resolve().parents[1]
ADAPTER = (ROOT / 'native/hostkit/adapters/rrhk_saturn.c').read_text(encoding='utf-8')
HOST = (ROOT / 'native/saturn_machine/saturn_host.c').read_text(encoding='utf-8')
HEADER = (ROOT / 'native/saturn_machine/saturn_host.h').read_text(encoding='utf-8')
PLAYSTATION = (ROOT / 'native/hostkit/adapters/rrhk_psx.c').read_text(encoding='utf-8')


class GraphicsPageTests(unittest.TestCase):
    def test_every_row_is_off_by_default(self):
        rows = re.findall(r'\{"([^"]+)", L"(\w+)", (\w+), (\d), (\d)\}', ADAPTER)
        self.assertEqual([(name, key, default) for name, key, _, _, default in rows],
                         [('Internal resolution', 'resolution', '0'), ('Supersampling', 'supersampling', '0'), ('Texture filtering', 'texture_filter', '0')])
        for _, _, values, count, _ in rows:
            listed = re.search(rf'{values}\[\] = \{{([^}}]*)\}}', ADAPTER).group(1)
            self.assertEqual(listed.count('"') // 2, int(count), values)

    def test_the_words_are_the_playstations(self):
        for values in ('"Off", "Bilinear", "3-point"',):
            self.assertIn(values, ADAPTER)
            self.assertIn(values, PLAYSTATION)

    def test_the_largest_picture_fits_the_store(self):
        size = {name: int(value) for name, value in re.findall(r'#define (RR_SATURN_\w+) (\d+)', HEADER)}
        largest = 1 << (len(re.search(r'resolutions\[\] = \{([^}]*)\}', ADAPTER).group(1).split(',')) - 1)
        self.assertGreaterEqual(size['RR_SATURN_PITCH'], 352 * largest)
        self.assertGreaterEqual(size['RR_SATURN_PITCH'], size['RR_SATURN_MAX_WIDTH'])
        self.assertGreaterEqual(size['RR_SATURN_ROWS'], max(240 * largest, size['RR_SATURN_MAX_HEIGHT']))
        self.assertIn('static uint32_t picture[RR_SATURN_PITCH * RR_SATURN_ROWS];', HOST)
        self.assertNotIn('* RR_SATURN_MAX_WIDTH + x', HOST)

    def test_the_console_picture_is_drawn_when_nothing_is_asked(self):
        self.assertIn('if (fine_scale && saturn_machine_render_fine_picture(', HOST)
        self.assertIn('visible_height() / rr_saturn_picture_scale()', ADAPTER)


LIBRARIES = ['-lSDL2', '-lm'] + (['-lkernel32', '-luser32', '-lgdi32', '-lwinmm', '-limm32', '-lole32', '-loleaut32', '-lversion', '-luuid', '-ladvapi32', '-lsetupapi',
                                  '-lshell32', '-ldinput8'] if sys.platform == 'win32' else ['-ldl', '-lpthread'])


def _selftest():
    """The kit of tools/hostkit_f1_selftest.py: its compiler, its pinned SDL2, and what it does for functions that are not there."""
    sys.path.insert(0, str(ROOT / 'tools'))
    spec = importlib.util.spec_from_file_location('hostkit_f1_for_the_saturn', ROOT / 'tools/hostkit_f1_selftest.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class PageToPictureTests(unittest.TestCase):
    """From a row of the page to the picture shown: the real adapter and the real shell, on a stand-in for the engine (tools/saturn_page/checks.c)."""

    def run_checks(self, *changes, config=''):
        """The checks' verdict, on the sources with `changes` made: (file name, text, text in its place)."""
        kit = _selftest()
        if reason := kit.ready():
            self.skipTest(reason)
        with tempfile.TemporaryDirectory(prefix='saturn-page-') as folder:
            folder = Path(folder)
            build = kit.Build(folder, ROOT / '.deps')
            (folder / 'saturn_title_build.h').write_text('#define SATURN_TITLE_ENGINE_COMMIT "x"\n#define SATURN_TITLE_SOURCE_COMMIT "x"\n', encoding='utf-8')
            (folder / 'saturn_game_config.h').write_text(f'#pragma once\n#define RR_SATURN_GAME_NAME "x"\n#define RR_SATURN_DISC_SHA "x"\n{config}', encoding='utf-8')
            (folder / 'battery.h').write_text('#pragma once\n#include "saturnllr/machine.h"\nenum { SATURN_BATTERY_IMAGE_BYTES = 64 };\n'
                                             'size_t saturn_battery_image(SaturnMachine *, uint8_t *);\nbool saturn_battery_put(SaturnMachine *, const uint8_t *, size_t);\n'
                                             'bool saturn_battery_write(const char *, SaturnMachine *);\nbool saturn_battery_read(const char *, SaturnMachine *);\n'
                                             'bool saturn_battery_seed_host_clock(SaturnMachine *);\n', encoding='utf-8')
            includes = ['-I', folder, '-I', ROOT / 'tools/saturn_page/engine', '-I', ROOT / 'native/saturn_machine']
            objects, called = [], set()
            # Off Windows the files of a save go through platform_io.c: without it their functions answer 0, and no write is ever tried.
            files = [] if sys.platform == 'win32' else [ROOT / 'native/platform_io.c']
            for source in (ROOT / 'native/hostkit/adapters/rrhk_saturn.c', ROOT / 'native/saturn_machine/saturn_host.c', ROOT / 'tools/saturn_page/checks.c', *files):
                text = source.read_text(encoding='utf-8')
                for name, old, new in changes:
                    if name == source.name:
                        self.assertEqual(text.count(old), 1, old)
                        text = text.replace(old, new)
                copy = folder / source.name
                copy.write_text(text, encoding='utf-8', newline='\n')
                self.assertEqual(build.compile(copy, folder / f'{source.stem}.o', includes), '')
                called |= build.functions(copy, includes)
                objects.append(folder / f'{source.stem}.o')
            # What none of them has is a function that answers 0: nothing the picture goes through.
            defined = set(re.findall(r'^\w[^\n;=]*?\b(\w+)\([^;]*?\) \{', ''.join((folder / f'{part.stem}.c').read_text(encoding='utf-8') for part in objects), re.M))
            absent = sorted(name for name in called - defined if name.startswith(('rr', 'saturn_')))
            (folder / 'absent.c').write_text(''.join(f'unsigned long long {name}(void) {{ return 0; }}\n' for name in absent), encoding='utf-8')
            self.assertEqual(build.compile(folder / 'absent.c', folder / 'absent.o'), '')
            program = folder / 'checks.exe'
            linked = build.run([build.compiler, '-o', program, *objects, folder / 'absent.o', '-L', build.sdl / 'lib', *LIBRARIES])
            self.assertEqual(linked.returncode, 0, linked.stderr[:900])
            result = build.run([program, folder / 'game.sav'], timeout=60)
            return result.returncode, result.stdout + result.stderr

    def test_every_choice_of_the_page_reaches_the_engine_and_the_picture(self):
        code, said = self.run_checks()
        self.assertEqual(code, 0, said)
        self.assertIn('right', said)

    def test_a_game_that_takes_the_light_gun_has_one_in_each_port(self):
        config = saturn_guns.config('JG', 'MK-81043')
        for other in (config, saturn_guns.config('JG', 'another game'), saturn_guns.config('JG', 'MK-81802')):
            code, said = self.run_checks(config=other)
            self.assertEqual(code, 0, said)
        self.assertNotEqual(self.run_checks(('saturn_host.c', 'gun_game && port < 2', 'port < 2'))[0], 0)      # a game without a gun: its ports stay closed
        for change in (('saturn_host.c', 'saturn_machine_set_gun(machine, port + 1, guns[port]);', '(void)port;'),
                       ('rrhk_saturn.c', '!in->offscreen && across', 'across'), ('rrhk_saturn.c', 'in->x * 65535 / (across - 1)', 'in->x * 65535 / across'),
                       ('rrhk_saturn.c', 'if (RR_SATURN_GUN) plug(host_guns >= 0 ? host_guns != 0 : RR_SATURN_GUN == 1);', ''),
                       ('rrhk_saturn.c', 'if (kept >= 0) plug(kept != 0);', ''), ('rrhk_saturn.c', 'if (in_match) { wanted_guns = guns; return true; }', ''),
                       ('rrhk_saturn.c', 'if (!ran && PORTS_CHOICE', 'if (0 && PORTS_CHOICE'), ('rrhk_saturn.c', 'if (in_match && rrhk_session_guest())', 'if (0)'), ('saturn_host.c', 'chosen ? "guns" : "pads"', '"guns"'), ('rrhk_saturn.c', 'pads[port] & SATURN_PAD_START', 'pads[0] & SATURN_PAD_START')):
            with self.subTest(change[1]):
                self.assertNotEqual(self.run_checks(change, config=config)[0], 0)

    def test_a_match_that_writes_a_save_or_goes_on_without_the_hosts_is_seen(self):
        for change in (('saturn_host.c', "|| !saves_allowed || ++battery_frames", '|| ++battery_frames'),
                       ('saturn_host.c', 'if (battery_path && saves_allowed && !saturn', 'if (battery_path && !saturn'),
                       ('saturn_host.c', 'if (!saturn_battery_put(machine, in, size))\n        return false;', 'saturn_battery_put(machine, in, size);'),
                       ('saturn_host.c', 'if (session && session[0])', 'if (0)'),
                       ('saturn_host.c', '    if (own_save_refused) {  ', '    if (0) {  '), ('saturn_host.c', '    own_save_refused = false;\n    return true;', '    return true;'),
                       ('saturn_host.c', 'if (own_save_refused || !battery_path_kept', 'if (!battery_path_kept'),
                       ('saturn_host.c', 'return SATURN_BATTERY_IMAGE_BYTES;', 'return 0;'),
                       ('rrhk_saturn.c', '.side_effects = rr_saturn_saves_allowed,', '')):
            with self.subTest(change[2]):
                self.assertNotEqual(self.run_checks(change)[0], 0)

    def test_a_player_starts_at_the_pcs_date_and_a_check_never_does(self):
        """What the entry point asks the engine's runner: `--host-clock` gives a clock that was never set the PC's date (the engine's own rule)."""
        import os
        import subprocess
        kit = _selftest()
        if reason := kit.ready():
            self.skipTest(reason)
        with tempfile.TemporaryDirectory(prefix='saturn-start-') as folder:
            folder = Path(folder)
            build = kit.Build(folder, ROOT / '.deps')
            (folder / 'saturn_game_config.h').write_text('#define RR_SATURN_GAME_NAME "x"\n#define RR_SATURN_DISC_SHA "x"\n', encoding='utf-8')
            source = ROOT / 'native/saturn_machine/saturn_game.c'
            (folder / 'around.c').write_text("""#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "platform_io.h"
#include "saturn_host.h"
bool rr_saturn_host_mode;
const char *rr_saturn_session_battery;
bool rr_saturn_handed_over, rr_saturn_save_stopped;
@SENTENCE@
int told_box(unsigned flags, const char *title, const char *said, void *window) { (void)flags; (void)title; (void)window; printf("box: %s\\n", said); return 0; }
int saturn_runner_main(int argc, char **argv) {
    const char *end = getenv("END");                /* how the engine's runner ends */
    if (end) { rr_saturn_handed_over = *end != 'r'; rr_saturn_save_stopped = *end == 's'; return 2; }
    for (int i = 1; getenv("READS") && i + 1 < argc; ++i) if (!strcmp(argv[i], "--battery")) {      /* it opens the save once */
        FILE *save = fopen(argv[i + 1], "rb"); puts(save ? "save-read" : "save-held"); if (save) fclose(save); }
    for (int i = 1; i < argc; ++i) puts(argv[i]); if (rr_saturn_session_battery) puts("held-back"); return argv[argc] != NULL; }
const char *rr_saturn_media_fault(void) { return getenv("DISC"); }
bool rr_saturn_gfx_assign(const char *text) { (void)text; return true; }
void rr_saturn_bands_start(void) {}
void rr_saturn_fine_threads(void) {}
""".replace('@SENTENCE@', '#include "runtime_i18n.h"\n#include "hostkit/words/saturn.inc"\n' +
                                                          re.search(r'const char \*rr_saturn_save_sentence\(void\) \{.*?\n\}', ADAPTER, re.S).group(0)), encoding='utf-8')
            includes = ['-DSDL_MAIN_HANDLED', '-DSDL_ShowSimpleMessageBox=told_box', '-I', folder, '-I', ROOT / 'tools/saturn_page/engine', '-I', ROOT / 'native/saturn_machine']
            parts = [('game', source), ('around', folder / 'around.c'), ('menu', ROOT / 'native/retro_menu.c')]
            parts += [] if sys.platform == 'win32' else [('io', ROOT / 'native/platform_io.c')]
            for name, path in parts:
                self.assertEqual(build.compile(path, folder / f'{name}.o', includes), '')
            program = folder / 'start.exe'
            link = [build.compiler, '-o', program, *(folder / f'{name}.o' for name, _ in parts), '-L', build.sdl / 'lib', *LIBRARIES]
            linked = build.run(link)
            self.assertEqual(linked.returncode, 0, linked.stderr[:900])

            def asked(*options, code=0, words=True, **more):
                environment = {key: value for key, value in os.environ.items() if key not in ('RETRORECOMP_HOST_TEST_FRAMES', 'RETRORECOMP_NETPLAY_PIPE')}
                run = subprocess.run([str(program), *options], capture_output=True, text=True, timeout=60, env={**environment, **more},
                                     creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
                self.assertEqual(run.returncode, code, run.stderr)
                return run.stdout.split() if words else run.stdout
            self.assertIn('--host-clock', asked('--bios', 'b'))
            self.assertIn('--battery', asked('--battery', 'mine.sav'))
            # Started for a match, the runner never opens this seat's file: a damaged one would stop a guest who does not need it.
            match = asked('--battery', 'mine.sav', RETRORECOMP_NETPLAY_PIPE='a,b')
            self.assertEqual(('--battery' in match, 'mine.sav' in match, 'held-back' in match), (False, False, True))
            self.assertNotIn('--host-clock', asked('--bios', 'b', RETRORECOMP_HOST_TEST_FRAMES='60'))
            self.assertNotIn('--host-clock', asked('--headless', 'b', '--frames', '60'))

            self.assertNotIn('--own-words', asked('--bios', 'b') + asked('--headless', 'b', '--frames', '60'))
            # A game of saturn_words.py asks for its second processor's copy, the player's start and a check's run alike.
            config = folder / 'saturn_game_config.h'
            config.write_text(config.read_text(encoding='utf-8') + '#define RR_SATURN_OWN_WORDS "0x06049600", "1616"\n', encoding='utf-8')
            self.assertEqual(build.compile(source, folder / 'game.o', includes), '')
            self.assertEqual(build.run(link).returncode, 0)
            for start in (('--bios', 'b'), ('--headless', 'b', '--frames', '60')):
                words = asked(*start)
                at = words.index('--own-words')
                self.assertEqual(words[at + 1:at + 3], ['0x06049600', '1616'])

            # A start that the save stopped names the file, in the player's language; any other failure says its own words.
            def box(**more):
                return asked(code=2, words=False, **more)
            save = folder / 'datas/saves/x-x.sav'
            self.assertIn('box: Unable to start this Sega Saturn game.', box(END='runner'))       # no save: not its fault
            save.write_bytes(b'damaged')
            said = box(END='runner')
            self.assertIn("box: This game's save is damaged or in use by another program. Move it away to start without it:", said)
            self.assertIn(save.name, said)
            self.assertIn("This game's save is damaged", box(END='stopped in a match'))
            self.assertIn('box: Unable to start this Sega Saturn game.', box(END='later'))        # the machine was handed over: another reason
            self.assertIn('box: The disc', box(END='runner', DISC='The disc'))
            (folder / 'datas/Retro-Recomp.ini').write_text('[Interface]\nlanguage=fr\n', encoding='utf-8')
            self.assertIn('La sauvegarde de ce jeu est abimee', box(END='runner'))
            self.assertNotIn('box:', box(END='runner', RETRORECOMP_HOST_TEST_FRAMES='60'))
            self.assertEqual(save.read_bytes(), b'damaged')
            if sys.platform == 'win32':
                self.held_for_a_moment(save, lambda: asked('--bios', 'b', READS='1'))

    def held_for_a_moment(self, save, start):
        """A save that another program holds for half a second is read by the runner; one held for good is not, and the start ends as before."""
        import ctypes
        import threading
        from ctypes import wintypes
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.CreateFileW.restype = wintypes.HANDLE
        kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]

        def hold():
            handle = kernel.CreateFileW(str(save), 0x80000000, 0, None, 3, 0, None)      # read, shared with nobody
            self.assertNotEqual(handle, wintypes.HANDLE(-1).value)
            return handle
        self.assertIn('save-read', start())
        handle = hold()
        timer = threading.Timer(0.6, kernel.CloseHandle, [handle])
        timer.start()
        said = start()
        timer.join()
        self.assertIn('save-read', said)
        handle = hold()
        try:
            self.assertIn('save-held', start())
        finally:
            kernel.CloseHandle(handle)

    def test_a_dead_option_is_seen(self):
        for change in (('saturn_host.c', 'fine_scale = set && !off ?', 'fine_scale = 0 && set && !off ?'),
                       ('rrhk_saturn.c', 'if (changes)', 'if (0)'),
                       ('rrhk_saturn.c', '.halve = chosen[GFX_SUPERSAMPLING] != 0', '.halve = false'),
                       ('rrhk_saturn.c', '(SaturnTextureFilter)chosen[GFX_TEXTURE_FILTER]', 'SATURN_TEXTURE_NEAREST'),
                       ('rrhk_saturn.c', '{"Internal resolution", L"resolution", resolutions, 2, 0}', '{"Internal resolution", L"resolution", resolutions, 2, 1}'),
                       ('saturn_host.c', 'picture_scale = fine_scale;', 'picture_scale = 1;')):
            with self.subTest(change[2]):
                self.assertNotEqual(self.run_checks(change)[0], 0)


if __name__ == '__main__':
    unittest.main()
