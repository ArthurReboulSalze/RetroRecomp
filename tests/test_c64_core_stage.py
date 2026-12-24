"""The Commodore 64 core (stage 1a): what is staged is our explicit list, and nothing that must stay out gets in.

No ROM and no download. The last class reads a clone of VirtualC64 (RETRO_RECOMP_C64_CLONE) and is skipped without one."""
import os
import tempfile
import unittest
from pathlib import Path

from retrorecomp import c64_core as stage

CLONE = os.environ.get('RETRO_RECOMP_C64_CLONE', '')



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

    def test_every_edit_says_that_it_is_ours(self):
        """The licences of the core ask for it. A text that is only taken out leaves the mark in its place (TAKEN_OUT, put there by `adapt`)."""
        for name, *_, new in (*stage.EDITS, *stage.CUTS):
            self.assertIn('// Retro-Recomp modification', new or stage.TAKEN_OUT, (name, new[:80]))
        for name, old, new in stage.EDITS:
            if not new:                                    # whole lines: the mark, a line of comment, can stand there
                self.assertTrue(old.endswith('\n'), (name, old))
                self.assertRegex(old, r'^(#| {4,}\S)', name)

    def test_the_drive_catches_up_wherever_the_two_machines_meet(self):
        """The drive's cycles are run in groups: each place where the C64 sees or moves the serial bus, or where the host may look at the drive, has its catch-up."""
        added = {}
        for name, old, new in stage.EDITS:
            for text in ('rrDriveSync();', 'rrDriveSync(RRDue::event);', 'rrDriveSync(RRDue::later);'):
                if text in new:
                    added.setdefault(text, []).append(old)
        for place in ('CIA2::updatePA()', 'CIA2::pokePRA(u8 value)', 'CIA2::pokeDDRA(u8 value)', 'isDue<SLOT_DC8>'):
            self.assertTrue(any(place in old for old in added['rrDriveSync();']), place)
        self.assertTrue(any('isDue<SLOT_SER>' in old for old in added['rrDriveSync(RRDue::event);']))
        self.assertTrue(any('sidBridge.endFrame();' in old for old in added['rrDriveSync(RRDue::later);']))
        self.assertTrue(any('rrDriveSync(RRDue::later);\n}' in new for _, _, new in stage.EDITS))          # the end of rrRunFrame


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
        adapted = stage.adapt(files)
        staged = adapted[name].decode('utf-8')
        for changed in {row[0] for row in (*stage.EDITS, *stage.CUTS)}:
            self.assertIn(b'// Retro-Recomp modification', adapted[changed], changed)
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
