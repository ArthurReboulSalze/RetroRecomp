"""The Commodore 64 core (stage 1a): what is staged is our explicit list, and nothing that must stay out gets in.

No ROM and no download. The last class reads a clone of VirtualC64 (RETRO_RECOMP_C64_CLONE) and is skipped without one."""
import importlib.util
import os
import tempfile
import unittest
from pathlib import Path

FOLDER = Path(__file__).resolve().parents[1] / 'tools' / 'c64_core'
CLONE = os.environ.get('RETRO_RECOMP_C64_CLONE', '')


def _load(name):
    spec = importlib.util.spec_from_file_location(f'c64_core_{name}', FOLDER / f'{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


stage = _load('stage')


class FileListTest(unittest.TestCase):
    def test_the_list_names_nothing_forbidden(self):
        names = stage.listed()
        self.assertGreater(len(names), 400)
        self.assertEqual(len(names), len(set(names)))
        for name in names:
            parts = name.split('/')
            self.assertNotIn(parts[-1], stage.FORBIDDEN_NAMES, name)
            self.assertFalse(set(parts[:-1]) & set(stage.FORBIDDEN_FOLDERS), name)

    def test_the_parts_that_make_the_machine_are_listed(self):
        names = set(stage.listed())
        for name in ('Components/CPU/Peddle/Peddle.cpp', 'Components/SID/resid/sid.cc', 'Components/VICII/VICII.cpp',
                     'Peripherals/Drive/Drive.cpp', 'rvlib/Images/D64/D64File.cpp', 'Media/G64File.cpp'):
            self.assertIn(name, names)


class ForbiddenContentTest(unittest.TestCase):
    """Positive controls: each excluded thing, put into a tree, is reported."""

    def found(self, name, data=b'int x;\n'):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            return stage.check_stage(Path(folder))

    def test_a_clean_tree_is_clean(self):
        self.assertEqual([], self.found('Components/C64.cpp'))

    def test_every_forbidden_file_is_reported(self):
        for name in stage.FORBIDDEN_NAMES:
            self.assertTrue(self.found(f'Media/{name}'), name)

    def test_every_forbidden_folder_is_reported(self):
        for name in stage.FORBIDDEN_FOLDERS:
            self.assertTrue(self.found(f'rvlib/{name}/file.cpp'), name)

    def test_the_open_roms_under_another_name_are_reported(self):
        for array in (b'basic_generic', b'kernel_generic', b'chargen_openroms'):
            self.assertTrue(self.found('Media/Renamed.h', b'const unsigned char ' + array + b'[] = { 0 };\n'), array)


class EditTest(unittest.TestCase):
    def test_an_edit_must_find_its_text_exactly_once(self):
        self.assertEqual('a-c', stage.replace_once('abc', 'b', '-', 'here'))
        for text in ('ac', 'abbc'):
            with self.assertRaises(stage.StageError):
                stage.replace_once(text, 'b', '-', 'here')

    def test_every_edited_file_is_listed(self):
        names = set(stage.listed())
        for edit in (*stage.EDITS, *stage.CUTS):
            self.assertIn(edit[0], names)


@unittest.skipUnless(CLONE, 'RETRO_RECOMP_C64_CLONE does not name a clone of VirtualC64')
class PinnedCoreTest(unittest.TestCase):
    def test_the_pinned_core_stages_clean_and_the_same_twice(self):
        with tempfile.TemporaryDirectory() as folder:
            first = stage.stage(Path(CLONE), Path(folder) / 'one')
            self.assertEqual(first, stage.stage(Path(CLONE), Path(folder) / 'two'))
            (Path(folder) / 'one' / 'Media' / 'OpenRoms.h').write_bytes(b'basic_generic')
            self.assertTrue(stage.check_stage(Path(folder) / 'one'))
            stage.stage(Path(CLONE), Path(folder) / 'one')              # a file that is not ours is removed
            self.assertFalse((Path(folder) / 'one' / 'Media' / 'OpenRoms.h').exists())

    def test_the_original_loop_stays_as_pinned_and_the_inverted_one_is_added(self):
        name = stage.ORIGINAL_LOOP[0]
        files = stage.read_clone(Path(CLONE), stage.listed())
        staged = stage.adapt(files)[name].decode('utf-8')
        self.assertEqual(stage.original_loop(files[name].decode('utf-8')), stage.original_loop(staged))
        for text in ('C64::rrRunFrame(u64 target)', 'if (rrHook) rrHook(rrHookData);'):
            self.assertEqual(1, staged.count(text), text)
        # Positive control: an edit inside the original loop is refused.
        inside = ('Components/C64.cpp', '    cpu.execute<CPURevision::MOS_6510>();\n    if constexpr (enable8)',
                  '    cpu.execute<CPURevision::MOS_6510>(); /* moved */\n    if constexpr (enable8)')
        stage.EDITS.append(inside)
        try:
            with self.assertRaisesRegex(stage.StageError, 'original loop was changed'):
                stage.adapt(files)
        finally:
            stage.EDITS.remove(inside)


if __name__ == '__main__':
    unittest.main()
