"""The measure of the Amiga 500's and the Amiga 1200's second core, RR-Chips (retrorecomp/amiga_chips.py), a developer's: it publishes nothing; its games
are made by amiga_chips_game (tests/test_amiga_chips_game.py). And what its comparison counts. No game, no ROM, no compiler: tools/amiga_chips_selftest.py converts an authored install with it."""
import json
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
    def test_a_player_is_offered_the_core_and_never_the_measure(self):
        with patch.dict(os.environ):
            os.environ.pop(amiga_chips.SWITCH, None)
            self.assertFalse(amiga_chips.offered())
            self.assertEqual([[core.id for core in machine_cores.offered(system)] for system in ('amiga', 'a1200')], [['vamiga', 'chips'], ['vamiga', 'chips']])
            self.assertEqual([machine_cores.offered(system)[1].converter for system in ('amiga', 'a1200')],
                             ['retrorecomp.amiga_chips_game:convert', 'retrorecomp.amiga_chips_game:convert_1200'])

    def test_a_developer_asks_for_it_from_the_source(self):
        with patch.dict(os.environ, {amiga_chips.SWITCH: '1'}):
            self.assertTrue(amiga_chips.offered())
            with patch('sys.frozen', True, create=True):
                self.assertFalse(amiga_chips.offered())


class ConverterTests(unittest.TestCase):
    ROW = {'route': 'main', 'frames': 3, 'same_length': True, 'resload_match': True, 'disks_match': True,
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
        for change in ({'same_length': False}, {'resload_match': False}, {'disks_match': False}, {'frames_that_differ': {**self.ROW['frames_that_differ'], 'ram': 1}}):
            self.assertFalse(amiga_chips.followed({**self.ROW, **change}), change)

    def test_what_the_machine_cannot_run_is_refused_with_its_reason(self):
        source = SimpleNamespace()
        with patch('retrorecomp.amiga_conversion.is_floppy', return_value=False) as floppy:
            self.assertEqual(amiga_chips.refused(source, None), '')
            self.assertIn('Kickstart', amiga_chips.refused(source, object()))
            self.assertEqual(amiga_chips.refused(source, object(), 'a1200'), '')
            floppy.return_value = True
            self.assertEqual(amiga_chips.refused(source, None), '')
            self.assertEqual(amiga_chips.refused(source, None, 'a1200'), '')

    def test_the_drives_of_two_runs_are_compared(self):
        def run(changed, tracks):
            return {'drive': {'changed': changed, 'refused': [0, 0]}, 'disk': {'changed_tracks': tracks, 'digest': 'its own on each machine'}}
        self.assertTrue(amiga_chips.drives_match({}, {}))
        self.assertTrue(amiga_chips.drives_match(run([[504, 1, 0]], 2), run([[504, 1, 0]], 2)))
        self.assertFalse(amiga_chips.drives_match(run([[504, 1, 0]], 2), run([[505, 1, 0]], 2)))
        self.assertFalse(amiga_chips.drives_match(run([], 1), run([], 0)))

    def test_the_amiga_1200_has_its_own_kickstart_option(self):
        with patch.object(amiga_chips, 'trial', return_value={'routes': [self.ROW], 'followed_the_reference': True, 'report': 'r'}) as trial:
            with self.assertRaises(amiga_chips.NothingPublished):
                amiga_chips.convert_1200('Game.lha', a1200_kickstart='kick.rom')
        self.assertEqual((trial.call_args.kwargs['system'], trial.call_args.kwargs['amiga_kickstart']), ('a1200', 'kick.rom'))


class WorkFolderTests(unittest.TestCase):
    """The work folder of today's conversion is one for each game, whoever converts it."""

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.work, self.project = self.root / 'work', self.root / '.build' / 'amiga-chips' / ('5' * 16)
        self.others = 0         # how many of our conversions are followed at once by another one of the same game
        self.converted = []

    def conversion(self, *_, **__):
        """What the process of today's conversion leaves; then, perhaps, what another one leaves over it."""
        def one(who):
            number = len(self.converted)
            self.converted.append(who)
            checks = self.work / f'qa-{who}-{number}'
            (checks / 'reference-main').mkdir(parents=True)
            for name in ('trace.tsv', 'resload.log'):
                (checks / 'reference-main' / name).write_text('\t'.join(COLUMNS) + '\n')
            (checks / 'reference-main' / 'result.json').write_text('{}')
            os.utime(checks, ns=(number * 10 ** 9, number * 10 ** 9))
            (self.work / 'inputs-main.txt').write_text(who)
            return checks
        checks = one('ours')
        (self.project / 'conversion').mkdir(exist_ok=True)
        (self.project / 'conversion' / 'conversion-report.json').write_text(json.dumps(
            {'qualification_directory': str(checks), 'executable': 'Game', 'final_checks': [{'route': 'main', 'frames': 1000}]}))
        if self.others:
            self.others -= 1
            one('another')
        return SimpleNamespace(returncode=0, stdout='', stderr='')

    def trial(self):
        from retrorecomp.library import entry_lock

        def build(folder, moira, work, system):
            with self.assertRaises(TimeoutError), entry_lock(work / 'lock', timeout=0):
                self.fail('another conversion could write while the game is built')
            (self.root / 'player').write_bytes(b'')
            return self.root / 'player'

        def replay(game, folder, frames, events, may_quit):
            self.assertEqual(events.read_text(), 'ours')
            for name in ('trace.tsv', 'resload.log'):
                (folder / name).write_text('\t'.join(COLUMNS) + '\n')
            return {'native': 1, 'interpreted': 0, 'nonblack_frames': 1}
        source = SimpleNamespace(sha256='5' * 64, slave_path='', disks=())
        with patch.object(amiga_chips, 'ROOT', self.root), patch.object(amiga_chips, 'refused', return_value=''), \
                patch('retrorecomp.amiga.read_input', return_value=source), patch('retrorecomp.amiga_conversion.is_floppy', return_value=True), \
                patch('retrorecomp.amiga_conversion.ntsc_install', return_value=False), \
                patch('retrorecomp.core.run_process', side_effect=self.conversion), \
                patch.object(amiga_chips, 'build_player', side_effect=build), patch.object(amiga_chips, 'replay', side_effect=replay):
            return amiga_chips.trial(Path('Game.lha'), emit=lambda _: None)

    def test_the_game_is_built_under_the_lock_of_its_work_folder(self):
        self.assertTrue(self.trial()['followed_the_reference'])
        self.assertEqual(self.converted, ['ours'])

    def test_another_conversion_in_between_is_never_measured(self):
        self.others = 2
        self.assertTrue(self.trial()['followed_the_reference'])
        self.assertEqual(self.converted, ['ours', 'another'] * 2 + ['ours'])

    def test_it_gives_up_when_others_keep_coming(self):
        self.others = amiga_chips.ATTEMPTS
        with self.assertRaisesRegex(ConversionError, 'other conversions'):
            self.trial()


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
