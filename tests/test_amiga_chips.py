"""The Amiga 500's core in development, RR-Chips (retrorecomp/amiga_chips.py): offered to a developer only, publishing nothing, and what its
comparison counts. No game, no ROM, no compiler: tools/amiga_chips_selftest.py converts an authored install with it."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from retrorecomp import amiga_chips, machine_cores
from retrorecomp.core import ConversionError

COLUMNS = ('frame', 'video', 'pcm', 'ram', 'PC', 'SR', 'D0')


class OfferedTests(unittest.TestCase):
    def test_a_player_is_never_offered_the_core(self):
        with patch.dict(os.environ), patch('shutil.which', return_value='cargo'):
            os.environ.pop(amiga_chips.SWITCH, None)
            self.assertFalse(amiga_chips.offered())
            self.assertEqual([core.id for core in machine_cores.offered('amiga')], ['vamiga'])

    def test_a_developer_asks_for_it_from_the_source_with_cargo(self):
        with patch.dict(os.environ, {amiga_chips.SWITCH: '1'}):
            with patch('shutil.which', return_value='cargo'):
                self.assertTrue(amiga_chips.offered())
                with patch('sys.frozen', True, create=True):
                    self.assertFalse(amiga_chips.offered())
            with patch('shutil.which', return_value=None):
                self.assertFalse(amiga_chips.offered())


class ConverterTests(unittest.TestCase):
    ROW = {'route': 'main', 'frames': 3, 'same_length': True, 'resload_match': True,
           'frames_that_differ': {'picture': 0, 'sound': 3, 'ram': 0, 'cpu_registers': 0}}

    def test_a_conversion_ends_with_its_report_and_no_game(self):
        for followed, words in ((True, '3 frames'), (False, 'not as in the reference')):
            done = {'routes': [self.ROW], 'followed_the_reference': followed, 'report': Path('chips-report.json')}
            with patch.object(amiga_chips, 'trial', return_value=done), self.assertRaises(ConversionError) as raised:
                amiga_chips.convert('Game.lha', title='Game', output='reports', cover=None)
            self.assertTrue(raised.exception.nothing_published)
            self.assertIn(words, str(raised.exception))
            self.assertIn('chips-report.json', str(raised.exception))

    def test_the_sound_is_reported_and_not_judged(self):
        self.assertTrue(amiga_chips.followed(self.ROW))
        for change in ({'same_length': False}, {'resload_match': False}, {'frames_that_differ': {**self.ROW['frames_that_differ'], 'ram': 1}}):
            self.assertFalse(amiga_chips.followed({**self.ROW, **change}), change)

    def test_what_the_machine_cannot_run_is_refused_with_its_reason(self):
        source = SimpleNamespace()
        with patch('retrorecomp.amiga_conversion.is_floppy', return_value=False) as floppy:
            self.assertEqual(amiga_chips.refused(source, None), '')
            self.assertIn('Kickstart', amiga_chips.refused(source, object()))
            floppy.return_value = True
            self.assertIn('floppy', amiga_chips.refused(source, None))


class DeniseTests(unittest.TestCase):
    def test_the_ecs_denise_is_asked_for(self):
        with patch.dict(os.environ):
            os.environ.pop(amiga_chips.ECS, None)
            self.assertFalse(amiga_chips.ecs_denise())
            os.environ[amiga_chips.ECS] = '1'
            self.assertTrue(amiga_chips.ecs_denise())


class DifferencesTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def trace(self, name, rows, columns=COLUMNS):
        path = self.folder / name
        path.write_text('\n'.join('\t'.join(map(str, row)) for row in (columns, *rows)) + '\n', encoding='ascii')
        return path

    def test_frames_are_counted_by_kind(self):
        ours = self.trace('ours', [(0, 1, 1, 1, 1, 1, 1), (1, 1, 1, 1, 1, 1, 1), (2, 1, 1, 1, 1, 1, 1)])
        reference = self.trace('reference', [(0, 1, 2, 1, 1, 1, 1), (1, 1, 2, 1, 1, 2, 2), (2, 3, 1, 1, 1, 1, 1)])
        self.assertEqual(amiga_chips.differences(ours, reference),
                         {'frames': 3, 'same_length': True, 'frames_that_differ': {'picture': 1, 'sound': 2, 'ram': 0, 'cpu_registers': 1}})

    def test_a_shorter_run_is_not_the_same(self):
        ours, reference = self.trace('ours', [(0,) * 7]), self.trace('reference', [(0,) * 7, (1,) * 7])
        self.assertFalse(amiga_chips.differences(ours, reference)['same_length'])

    def test_other_columns_are_refused(self):
        with self.assertRaises(ConversionError):
            amiga_chips.differences(self.trace('ours', []), self.trace('reference', [], COLUMNS[:-1]))


if __name__ == '__main__':
    unittest.main()
