"""Custom settings per game (docs/HOST_KIT.md D36): RETRO_RECOMP_SETTINGS names a profile in datas/profiles/; every setting is
read from and written to it except the base-only keys. The loop checks of tools/hostkit_profiles_selftest.py (run when a C
compiler and the pinned SDL2 build are available, skipped cleanly otherwise), and the write sites read in the sources. No ROM,
no visible window, no sound device."""
import importlib.util
import json
import os
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / 'native/hostkit'
spec = importlib.util.spec_from_file_location('hostkit_profiles_selftest', ROOT / 'tools' / 'hostkit_profiles_selftest.py')
selftest = importlib.util.module_from_spec(spec)
spec.loader.exec_module(selftest)


def read(path: Path) -> str:
    return path.read_text(encoding='utf-8')


class ProfileLoopTests(unittest.TestCase):
    def test_profile_base_only_missing_unwritable_refused_and_session_through_the_kit(self):
        reason = selftest.ready()
        if reason:
            self.skipTest(reason)
        if hasattr(os, 'geteuid') and os.geteuid() == 0:
            self.skipTest('running as root: root can write to a read-only profile, so its "unwritable" checks prove nothing')
        code, output, seconds = selftest.run_checks(ROOT / '.build/hostkit-profiles-selftest')
        self.assertEqual(code, 0, output)
        self.assertIn('PASS', output)
        self.assertGreaterEqual(int(re.search(r'(\d+) checks', output).group(1)), 100, output)
        self.assertLess(seconds, selftest.HANG_SECONDS, output)


class WriteSiteTests(unittest.TestCase):
    """Every write of the kit asks the one write-ready step (a profile deleted during play is not created again), and the
    base-only keys go to the base file."""

    def test_every_write_to_the_settings_file_asks_the_write_ready_step(self):
        files = [*sorted((KIT / 'shell').glob('*.c')), *sorted((KIT / 'adapters').glob('*.c')),
                 *sorted((KIT / 'adapters').glob('*.inc'))]
        for path in files:
            lines = read(path).splitlines()
            for index, line in enumerate(lines):
                if not re.search(r'(rr_ini_set|rr_display_save)\(.*(ini_file|rrhk_base_file\(\)|base_file)', line):
                    continue
                window = '\n'.join(lines[max(0, index - 6):index + 1])
                self.assertRegex(window, r'rrhk_(base_)?write_ready\(\)', f'{path.name}:{index + 1}: {line.strip()}')

    def test_the_base_only_keys_use_the_base_file(self):
        events = read(KIT / 'shell/rrhk_events.c')
        self.assertIn('rr_ini_set(L"Interface", L"language", rr_language_wide(rrhk.language), rrhk_base_file());', events)
        self.assertNotIn('L"language", rr_language_wide(rrhk.language), rrhk.ini_file', events)
        input_c = read(KIT / 'shell/rrhk_input.c')
        self.assertIn('rr_ini_get(L"Interface", L"language", rr_language_wide(rrhk.language), language, 12, base_read);', input_c)
        self.assertIn('rr_ini_get(options, L"audio_device", fallback, device, 300, base_read);', input_c)
        self.assertIn('rr_ini_get(sec, L"device", L"auto", wide, CHOICE_TEXT, base_read);', input_c)
        self.assertIn('rr_ini_set(sec, L"device", wide, base_file);', input_c)
        self.assertIn('rr_ini_set(sec, L"name", wide, base_file);', input_c)
        # only the language is base-only in [Interface]: start_help and turn_badge follow the profile
        main = read(KIT / 'shell/rrhk_main.c')
        self.assertIn('rr_ini_int(L"Interface", L"start_help", 1, rrhk.read_file)', main)
        self.assertIn('rr_ini_int(L"Interface", L"turn_badge", 1, rrhk.read_file)', main)
        ng = read(KIT / 'adapters/rrhk_ng.c')
        self.assertIn('rr_display_save(rrhk_base_file(), ui->data_dir, L"NeoGeo.Runtime", L"aes"', ng)
        self.assertIn('rr_display_save(ui->ini_file, ui->data_dir, L"NeoGeo.Runtime", L"enhanced"', ng)
        options = read(ROOT / 'native/game_options.h')
        self.assertIn('rr_options_store_base_text(L"audio_device", name);', options)
        self.assertIn('rr_ini_set(rr_options.section, entry, text, rr_options.base);', options)
        self.assertIn('rr_options_init_in(console, rrhk.ini_file, rrhk_base_file(), rrhk_write_ready, rrhk_base_write_ready);',
                      read(KIT / 'shell/rrhk_options.c'))

    def test_one_resolver_and_no_second_reader_of_the_variable(self):
        hits = sorted(path.relative_to(ROOT).as_posix() for path in (ROOT / 'native').rglob('*')
                if path.suffix in ('.c', '.h', '.inc', '.cpp') and 'third_party' not in path.parts
                and '"RETRO_RECOMP_SETTINGS"' in path.read_text(encoding='utf-8', errors='replace'))
        # A bundle's launcher (docs/BUNDLES.md) never reads it: it only takes it away from the games after the first, which follow
        # their own switch (D36).
        self.assertEqual(hits, ['native/bundle/bundle_launcher.c', 'native/hostkit/hostkit.h'])
        launcher = read(ROOT / 'native/bundle/bundle_launcher.c')
        self.assertEqual(launcher.count('"RETRO_RECOMP_SETTINGS"'), launcher.count('set_variable_utf8("RETRO_RECOMP_SETTINGS", NULL);'))
        input_c = read(KIT / 'shell/rrhk_input.c')
        self.assertEqual(input_c.count('RRHK_PROFILE_ENV'), 2)        # _wgetenv on Windows, getenv elsewhere
        self.assertIn('getenv(RRHK_SESSION_ENV)', input_c)             # a multiplayer session ignores the variable
        # the data folder is never repointed: datas/ for mkdir, the Game Boy's former file, the CPS-1 DIPs
        self.assertNotRegex(input_c, r'rr_wide_copy\(rrhk\.data_dir, 32768, profile')

    def test_the_notices_are_in_every_locale_and_the_game_catalogue(self):
        keys = ('Custom settings', 'Custom settings not found: default settings')
        for code in ('fr', 'it', 'es', 'de', 'ja', 'ru', 'zh'):
            runtime = json.loads((ROOT / f'assets/locales/{code}.json').read_text(encoding='utf-8'))['runtime']
            for key in keys:
                self.assertIn(key, runtime, (code, key))
        catalogue = (ROOT / 'native/runtime_catalog.inc').read_text(encoding='ascii')
        for key in keys:
            self.assertIn('{"' + key + '",', catalogue)
            # the status line holds 80 bytes in every game language
            row = next(line for line in catalogue.splitlines() if line.startswith('    {"' + key + '",'))
            for text in re.findall(r'"((?:[^"\\]|\\.)*)"', row):
                self.assertLess(len(text), 80, text)


if __name__ == '__main__':
    unittest.main()
