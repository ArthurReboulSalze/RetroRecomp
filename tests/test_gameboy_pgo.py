"""The recorded profile of the Game Boy runtime (retrorecomp/gameboy_pgo.py, tools/gameboy_pgo_profile.py): when the converter applies it, when it
refuses it and says why, and that the shipped profiles match the records. No ROM, no compiler. That a build with the profile gives the same picture, sound and
machine state as one without is checked by `tools/gameboy_pgo_profile.py check` on real kept builds (it needs a ROM)."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from retrorecomp import gameboy_pgo as pgo


def make_project(root: Path, body: str = 'int a;') -> Path:
    for folder, name in (('src', 'ppu.c'), ('include', 'gbrt.h'), ('src', 'platform_sdl.cpp')):
        (root / 'runtime' / folder).mkdir(parents=True, exist_ok=True)
        (root / 'runtime' / folder / name).write_text(body if name != 'platform_sdl.cpp' else 'title A', encoding='utf-8')
    return root


class RuntimeDigestTests(unittest.TestCase):
    def test_the_title_of_the_game_does_not_move_the_digest_but_the_code_does(self):
        with tempfile.TemporaryDirectory() as one, tempfile.TemporaryDirectory() as two, tempfile.TemporaryDirectory() as three:
            first, second, third = make_project(Path(one)), make_project(Path(two)), make_project(Path(three), 'int b;')
            (second / 'runtime/src/platform_sdl.cpp').write_text('another title', encoding='utf-8')
            self.assertEqual(pgo.runtime_digest(first), pgo.runtime_digest(second))
            self.assertNotEqual(pgo.runtime_digest(first), pgo.runtime_digest(third))


class ProfileForTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.native = Path(self.folder.name) / 'native'
        self.native.mkdir()
        self.project = make_project(Path(self.folder.name) / 'project')
        patcher = mock.patch.object(pgo, 'NATIVE', self.native)
        patcher.start()
        self.addCleanup(patcher.stop)

    def record(self, model: str, profile: bytes = b'profile', digest: str | None = None):
        (self.native / pgo.PROFILE_FILES[model]).write_bytes(profile)
        entry = {'runtime_sha256': digest or pgo.runtime_digest(self.project), 'profile_sha256': hashlib.sha256(profile).hexdigest()}
        (self.native / pgo.RECORD_FILES[model]).write_text(json.dumps(entry), encoding='utf-8')

    def test_nothing_recorded_means_the_plain_build_and_says_so(self):
        file, reason = pgo.profile_for(self.project, 'dmg')
        self.assertIsNone(file)
        self.assertIn('no recorded profile', reason)

    def test_a_profile_recorded_on_this_runtime_is_applied(self):
        self.record('dmg')
        file, reason = pgo.profile_for(self.project, 'dmg')
        self.assertEqual(file, self.native / pgo.PROFILE_FILES['dmg'])
        self.assertIn('applied', reason)

    def test_a_runtime_that_changed_since_the_recording_is_refused_with_the_way_out(self):
        self.record('dmg')
        (self.project / 'runtime/src/ppu.c').write_text('int changed;', encoding='utf-8')
        file, reason = pgo.profile_for(self.project, 'dmg')
        self.assertIsNone(file)
        self.assertIn('gameboy_pgo_profile.py record', reason)

    def test_a_profile_file_that_is_not_the_recorded_one_is_refused(self):
        self.record('dmg')
        (self.native / pgo.PROFILE_FILES['dmg']).write_bytes(b'something else')
        self.assertIsNone(pgo.profile_for(self.project, 'dmg')[0])

    def test_each_machine_reads_only_its_own_record(self):
        self.record('cgb')
        self.assertIsNone(pgo.profile_for(self.project, 'dmg')[0])
        self.assertIsNotNone(pgo.profile_for(self.project, 'cgb')[0])


class CMakeTests(unittest.TestCase):
    def test_the_option_is_inert_without_a_profile_and_only_for_clang_and_the_runtime_library(self):
        text = pgo.adapt_cmake('project(x)\n')
        self.assertTrue(text.startswith('project(x)\n'))
        self.assertIn('set(RR_GB_PGO_PROFILE "" CACHE FILEPATH', text)
        self.assertIn('if(RR_GB_PGO_PROFILE AND CMAKE_C_COMPILER_ID STREQUAL "Clang")', text)
        self.assertIn('target_compile_options(gbrt PRIVATE "-fprofile-instr-use=${RR_GB_PGO_PROFILE}"', text)
        self.assertNotIn('fprofile-instr-generate', text)             # nothing is trained at conversion time


class ShippedProfileTests(unittest.TestCase):
    def test_each_shipped_profile_matches_its_record(self):
        for model in ('dmg', 'cgb'):
            with self.subTest(model=model):
                entry = pgo.record_of(model)
                self.assertTrue(entry, 'the record of the profile is missing: run tools/gameboy_pgo_profile.py record')
                profile = pgo.NATIVE / pgo.PROFILE_FILES[model]
                self.assertEqual(hashlib.sha256(profile.read_bytes()).hexdigest(), entry['profile_sha256'])
                self.assertEqual(len(entry['runtime_sha256']), 64)


if __name__ == '__main__':
    unittest.main()
