"""The Master System / Game Gear runtime profile (retrorecomp/sega8_pgo.py): applied only on what it was recorded on."""
import hashlib
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from retrorecomp import sega8_pgo, toolchain
from retrorecomp.paths import ASSETS
from tests.pinned_sources import SMSGG_ENGINE, needs_smsgg_engine


class GuardTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.game, self.native, self.engine = (self.root / name for name in ('game', 'native', 'engine'))
        for path in (self.game, self.native, self.engine / 'runner'):
            path.mkdir(parents=True)
        for name in sega8_pgo.PROFILED[:-1]:
            (self.game / name).write_text('#include "shared.h"\n#include "game_banked.h"\n', encoding='utf-8')
        (self.native / 'banked_dispatch.c').write_text('int dispatch;\n', encoding='utf-8')
        (self.native / 'CMakeLists.txt').write_text('project(x)\n', encoding='utf-8')
        (self.native / 'shared.h').write_text('#define A 1\n', encoding='utf-8')
        profile, record = self.root / 'p.profdata', self.root / 'p.json'
        profile.write_bytes(b'counts')
        record.write_text(json.dumps({'compiler': 'llvm-mingw 1', 'profile_sha256': hashlib.sha256(b'counts').hexdigest(),
                                      'runtime_sha256': {'sms': self.digest()}}), encoding='utf-8')
        for name, value in (('PROFILE_FILE', profile), ('RECORD_FILE', record)):
            patcher = mock.patch.object(sega8_pgo, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        environment = mock.patch.dict('os.environ', {'SMSRECOMP_PGO': ''})
        environment.start()
        self.addCleanup(environment.stop)

    def digest(self):
        return sega8_pgo.runtime_digest(self.game, self.native, self.engine)

    def install(self, compiler='llvm-mingw 1'):
        return sega8_pgo.install_profile(self.game, self.native, self.engine, compiler)

    def refused(self, why, compiler='llvm-mingw 1'):
        (self.game / sega8_pgo.PROJECT_PROFILE).write_bytes(b'left by an earlier conversion')
        profile, message = self.install(compiler)
        self.assertIsNone(profile)
        self.assertIn('NOT used', message)
        self.assertIn(why, message)
        self.assertFalse((self.game / sega8_pgo.PROJECT_PROFILE).exists())

    def test_applied_and_copied_into_the_game_folder(self):
        profile, message = self.install()
        self.assertEqual(profile, self.game / sega8_pgo.PROJECT_PROFILE)
        self.assertEqual(profile.read_bytes(), b'counts')
        self.assertIn('recorded profile', message)

    def test_a_changed_source_include_or_cmake_file_is_refused(self):
        for path in (self.game / 'runtime_glue.c', self.native / 'shared.h', self.native / 'banked_dispatch.c', self.native / 'CMakeLists.txt'):
            before = path.read_bytes()
            path.write_bytes(before + b'/* changed */\n')
            self.refused('runtime changed')
            path.write_bytes(before)

    def test_per_game_headers_and_line_endings_do_not_count(self):
        digest = self.digest()
        (self.game / 'game_banked.h').write_text('#define BANKS 32\n', encoding='utf-8')
        (self.native / 'shared.h').write_bytes(b'#define A 1\r\n')
        self.assertEqual(self.digest(), digest)

    def test_another_compiler_or_a_damaged_profile_is_refused(self):
        self.refused('recorded with llvm-mingw 1', compiler='llvm-mingw 2')
        sega8_pgo.PROFILE_FILE.write_bytes(b'other counts')
        self.refused('does not match its record')
        sega8_pgo.RECORD_FILE.write_text('[]', encoding='utf-8')
        self.refused('no recorded profile')

    def test_a_record_whose_digests_are_not_a_table_is_refused_without_stopping_the_conversion(self):
        entry = sega8_pgo.record()
        for value in (None, 'text', [self.digest()]):
            with self.subTest(value=value):
                sega8_pgo.RECORD_FILE.write_text(json.dumps({**entry, 'runtime_sha256': value}), encoding='utf-8')
                self.refused('runtime changed')

    def test_the_functions_backend_takes_none_and_removes_a_copy_a_banked_conversion_left(self):
        self.install()
        self.assertEqual(sega8_pgo.install_profile(self.game, self.native, self.engine, 'llvm-mingw 1', banked=False), (None, ''))
        self.assertFalse((self.game / sega8_pgo.PROJECT_PROFILE).exists())

    def test_silent_without_the_portable_clang_and_switchable(self):
        self.assertEqual(self.install(compiler=None), (None, ''))
        with mock.patch.dict('os.environ', {'SMSRECOMP_PGO': 'off'}):
            profile, message = self.install()
        self.assertIsNone(profile)
        self.assertIn('switched off', message)


class RecorderTests(unittest.TestCase):
    def test_a_training_run_must_leave_its_one_counter_file(self):
        from tools import pgo_common
        with tempfile.TemporaryDirectory() as folder:
            raw = Path(folder)
            for name, data in (('empty', b''), ('ran', b'counts')):
                (raw / f'{name}.profraw').write_bytes(data)
            self.assertEqual(pgo_common.counters_of(raw, 'ran.profraw', 'game'), raw / 'ran.profraw')
            for pattern in ('empty.profraw', 'never-ran.profraw'):
                with self.subTest(pattern=pattern), self.assertRaisesRegex(SystemExit, 'nothing is recorded'):
                    pgo_common.counters_of(raw, pattern, 'game')

    def test_the_check_reads_the_counted_interpreter_fallback_and_refuses_a_log_without_it(self):
        from tools import sega8_pgo_profile
        log = '[frame] 3600\n[exec] hybrid(interp): 12 calls, 340 of 107524810 Z80 cyc = 0.000% interp\n'
        self.assertEqual(sega8_pgo_profile.interpreter_count(log), '12 calls, 340 of 107524810 cycles')
        with self.assertRaisesRegex(SystemExit, 'nothing to compare'):
            sega8_pgo_profile.interpreter_count('no such line')


    def test_a_game_argument_may_carry_its_weight(self):
        from tools import sega8_pgo_profile
        for argument, name, weight in (('games/sonic@4', 'sonic', 4), ('games/sonic', 'sonic', 1), ('games/a@b', 'a@b', 1), ('games/x@0', 'x@0', 1)):
            with self.subTest(argument=argument):
                self.assertEqual(sega8_pgo_profile.weighted(argument), (Path(argument.removesuffix('@4')).resolve(), weight))
                self.assertEqual(sega8_pgo_profile.weighted(argument)[0].name, name)


class ShippedTests(unittest.TestCase):
    def test_the_shipped_profile_is_the_recorded_one_for_the_pinned_compiler(self):
        entry = sega8_pgo.record()
        self.assertEqual(entry.get('profile_sha256'), hashlib.sha256(sega8_pgo.PROFILE_FILE.read_bytes()).hexdigest())
        self.assertEqual(entry.get('compiler'), f'llvm-mingw {toolchain.LLVM_MINGW_VERSION}')
        self.assertEqual(sorted(entry.get('runtime_sha256', {})), sorted('-'.join(v) for v in sega8_pgo.VARIANTS))

    def test_the_profile_was_trained_on_every_variant_but_the_one_without_a_game(self):
        from tools import sega8_pgo_profile
        self.assertEqual(sorted({'-'.join(v) for v in sega8_pgo.VARIANTS} - set(sega8_pgo_profile.MUST_TRAIN)), ['gg-ntsc-codemasters'])
        self.assertLessEqual(set(sega8_pgo_profile.MUST_TRAIN), set(sega8_pgo.record().get('trained_variants', ())))

    def test_the_variants_are_the_ones_a_conversion_can_build(self):
        from retrorecomp import core
        self.assertEqual({(v[0], v[1]) for v in sega8_pgo.VARIANTS},
                         {(system, standard) for system in ('sms', 'gg') for standard in core.find_profile(system).video_modes})

    def test_the_build_gives_the_profile_to_the_listed_files(self):
        text = (ASSETS / 'native' / 'CMakeLists.txt').read_text(encoding='utf-8')
        listed = re.search(r'set\(RR_PGO_FILES([^)]*)\)', text)[1].split()
        self.assertEqual(sorted(Path(item.strip('"')).name for item in listed), sorted(sega8_pgo.PROFILED))

    @needs_smsgg_engine
    def test_the_record_still_matches_the_runtime(self):
        """Fails after any edit of what the profiled files are built from: record again (tools/sega8_pgo_profile.py)."""
        from retrorecomp import sega8_conversion
        with tempfile.TemporaryDirectory() as folder:
            digests = sega8_pgo.variant_digests(Path(folder), sega8_conversion.prepare_native_source(), SMSGG_ENGINE)
        self.assertEqual(digests, sega8_pgo.record().get('runtime_sha256'))


if __name__ == '__main__':
    unittest.main()
