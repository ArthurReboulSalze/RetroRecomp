"""The choice of BIOS (bios_choice.py): what a conversion is given, when the player is asked, what an Options save writes. No ROM."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

from retrorecomp import __version__, batch, bios_choice, bios_tree, gba_emibios, neogeo_neofree
from retrorecomp.gui_common import run_options
from retrorecomp.ui_bridge_bios import BiosServices, console_mode, NO_QUESTION

FREE = neogeo_neofree.FAMILY
CHOICE = bios_choice.CHOICES['ng']


class ChoiceCase(unittest.TestCase):
    """The Neo Geo's free BIOS is in this version (an authored file stands for it), no other machine's is, and our BIOS folder is empty, unless a
    test says otherwise."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.archive = self.root / 'neofree-neogeo.zip'
        self.archive.write_bytes(b'authored')
        self.tree = {}
        self.advance = None
        for target, name, value in ((neogeo_neofree, 'archive', lambda: self.archive), (gba_emibios, 'archive', lambda: self.advance),
                                    (bios_tree, 'lookup', lambda wanted, root=None: {k: v for k, v in self.tree.items() if k in wanted})):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def report(self, name, bios, **more):
        path = self.root / (name + '.json')
        path.write_text(json.dumps({'bios': bios, **more}), encoding='utf-8')
        return SimpleNamespace(system='ng', identity=name, report=str(path), executable=str(self.root / 'none.exe'))


class ConversionTests(ChoiceCase):
    def given(self, **saved):
        return run_options(saved).get('ng_bios')

    def test_a_new_player_has_the_free_bios(self):
        self.assertEqual(self.given(ng_bios=''), str(self.archive))

    def test_a_player_with_a_bios_set_has_it_too_and_the_run_remembers_theirs(self):
        self.assertEqual(self.given(ng_bios='own.zip'), str(self.archive))
        self.assertEqual(run_options({'ng_bios': 'own.zip'})[bios_choice.UNASKED], {'ng': 'own.zip'})
        self.tree = {'ng_bios': 'folder/neogeo.zip'}
        self.assertEqual(self.given(ng_bios=''), str(self.archive))
        self.assertEqual(run_options({'ng_bios': ''})[bios_choice.UNASKED], {'ng': 'folder/neogeo.zip'})

    def test_the_answer_wins(self):
        self.assertEqual(self.given(ng_bios='own.zip', ng_firmware=FREE), str(self.archive))
        self.assertEqual(self.given(ng_bios='', ng_firmware='own'), '')          # then the conversion says that a BIOS is needed
        self.assertEqual(self.given(ng_bios='own.zip', ng_firmware='own'), 'own.zip')
        self.tree = {'ng_bios': 'folder/neogeo.zip'}
        self.assertEqual(self.given(ng_bios='', ng_firmware='own'), 'folder/neogeo.zip')
        self.assertEqual(self.given(ng_bios='own.zip', ng_firmware='unknown'), str(self.archive))       # no answer
        for value in (FREE, 'own'):
            self.assertNotIn(bios_choice.UNASKED, run_options({'ng_bios': 'own.zip', 'ng_firmware': value}))

    def test_the_setting_never_reaches_a_conversion(self):
        self.assertNotIn('ng_firmware', run_options({'ng_bios': '', 'ng_firmware': FREE}))

    def test_without_the_free_bios_everything_is_as_before(self):
        with mock.patch.object(neogeo_neofree, 'archive', lambda: None):
            self.assertIsNone(bios_choice.of('ng'))
            self.assertEqual(self.given(ng_bios='', ng_firmware=FREE), '')

    def test_the_command_line_takes_the_setting_and_its_own_flag_first(self):
        import RetroRecomp
        from retrorecomp.paths import console_options
        flags = {key.name: None for _, key in console_options('path', 'choice')}
        def given(saved, **named):
            with mock.patch.object(RetroRecomp, 'load_preferences', return_value=saved):
                return RetroRecomp.machine_keywords(argparse.Namespace(**{**flags, 'backend': None, **named}))['ng_bios']
        self.assertEqual(given({}), str(self.archive))
        self.assertEqual(given({'ng_bios': 'own.zip'}), str(self.archive))
        self.assertEqual(given({'ng_bios': 'own.zip', 'ng_firmware': 'own'}), 'own.zip')
        self.assertEqual(given({'ng_bios': 'own.zip'}, ng_bios=self.root / 'named.zip'), (self.root / 'named.zip').resolve())
        self.assertEqual(given({'ng_firmware': FREE}, ng_bios=self.root / 'named.zip'), (self.root / 'named.zip').resolve())


class UnaskedTests(ChoiceCase):
    """A game made with the player's own BIOS is never made again with the free one unasked."""
    OWN_REPORT, FREE_REPORT = {'bios': {'sha256': 'a' * 64}}, {'bios': {'sha256': 'b' * 64, 'family': FREE}}

    def left(self, saved, report, options=None):
        options = run_options(saved) if options is None else options
        self.archive.with_name('Made.exe').write_bytes(b'authored')
        return bios_choice.waits('ng', options, options.get(bios_choice.UNASKED, {}), report, [self.archive.with_name('Made.exe')] if report else [])

    def test_which_games_are_left(self):
        self.assertTrue(self.left({}, self.OWN_REPORT))                                 # --ng-bios always, or the field was emptied
        self.assertFalse(self.left({}, self.FREE_REPORT))
        self.assertFalse(self.left({}, None))                                           # never made: the free one
        self.assertFalse(self.left({'ng_firmware': FREE}, self.OWN_REPORT))             # answered
        self.assertFalse(self.left({'ng_bios': 'own.zip'}, self.OWN_REPORT))            # made again with it (the next test)
        self.assertFalse(self.left({}, {'bios': {'sha256': neogeo_neofree.IDENTITY}}))  # a report rebuilt from the exe names no family

    def test_which_games_keep_the_bios_set(self):
        def bios(saved, report):
            options = run_options(saved)
            return bios_choice.kept('ng', options, options.pop(bios_choice.UNASKED, {}), report)['ng_bios']
        self.assertEqual(bios({'ng_bios': 'own.zip'}, self.OWN_REPORT), 'own.zip')
        for report in (None, {}, self.FREE_REPORT):                                     # never made, or made with the free one
            self.assertEqual(bios({'ng_bios': 'own.zip'}, report), str(self.archive))
        self.assertEqual(bios({'ng_bios': 'own.zip', 'ng_firmware': FREE}, self.OWN_REPORT), str(self.archive))         # answered
        self.assertEqual(bios({'ng_bios': 'own.zip', 'ng_firmware': 'own'}, self.FREE_REPORT), 'own.zip')
        self.assertEqual(bios({}, self.OWN_REPORT), str(self.archive))                  # none set: `waits`

    def test_a_missing_report_asks_the_exe(self):
        exe = self.root / 'Game.exe'
        exe.write_bytes(b'authored')
        options = run_options({})
        def left(record, held=None):
            outcome = SimpleNamespace(options={'ng_bios': 'held.zip' if held else ''})
            with mock.patch('retrorecomp.compiled_games.trailer_record', return_value=record), \
                    mock.patch('retrorecomp.firmware_back.complete', return_value=outcome) as read, \
                    mock.patch('retrorecomp.neogeo.validate_bios', return_value=held):
                self.read = read
                return bios_choice.waits('ng', options, {'ng': ''}, None, [exe])
        self.assertTrue(left(self.OWN_REPORT))                          # its identity record, and nothing more is read
        self.read.assert_not_called()
        self.assertFalse(left({'bios': {'sha256': neogeo_neofree.IDENTITY}}))
        self.assertTrue(left(None, {'sha256': 'a' * 64}))               # an older export: the BIOS it holds
        self.assertFalse(left(None, {'sha256': 'b' * 64, 'family': FREE}))
        self.assertTrue(left(None))                                     # nothing says it: when in doubt, never switched
        exe.unlink()
        self.assertFalse(left(None))                                    # nor is it there: never made
        self.assertFalse(bios_choice.waits('ng', run_options({'ng_firmware': FREE}), {}, None, [exe]))

    def test_the_command_line_can_name_the_free_one(self):
        given = bios_choice.apply({'ng_bios': self.root / 'neofree'}, {}, {'ng_bios'})
        self.assertEqual(given, {'ng_bios': str(self.archive)})
        (self.root / 'neofree').write_bytes(b'a file of that name')
        self.assertEqual(bios_choice.apply({'ng_bios': self.root / 'neofree'}, {}, {'ng_bios'}), {'ng_bios': self.root / 'neofree'})

    def test_a_reconversion_looks_for_the_bios_in_the_export_first(self):
        own, free = self.report('one', {'sha256': 'a' * 64}), self.report('two', {'sha256': 'b' * 64, 'family': FREE})
        options = run_options({})
        self.assertEqual(bios_choice.own_of_export(own, options)['ng_bios'], '')
        self.assertIs(bios_choice.own_of_export(free, options), options)
        set_one = run_options({'ng_bios': 'own.zip'})
        self.assertEqual(bios_choice.own_of_export(own, set_one)['ng_bios'], 'own.zip')         # a file that is gone: firmware_back's own rule
        self.assertIs(bios_choice.own_of_export(free, set_one), set_one)
        answered = run_options({'ng_firmware': FREE})
        self.assertIs(bios_choice.own_of_export(own, answered), answered)

    def test_the_rules_mark_reaches_neither_the_request_nor_the_converter(self):
        from retrorecomp.systems import get_profile
        item = batch.BatchItem(path=self.root / 'game.zip', title='Game', system='ng', sha256='a' * 64)
        seen = []
        with mock.patch('retrorecomp.freshness.request_parts', side_effect=lambda item, settings: seen.append(dict(settings)) or {'request': 'r'}):
            one = batch._Conversion('1/1', item, get_profile('ng'), self.root, self.root, self.root / 'Game.exe', [], print, run_options({}), {})
            one.resolve_settings()
        self.assertEqual(one.bios_unasked, {'ng': ''})
        for settings in (*seen, one.settings, one.run_settings):
            self.assertNotIn(bios_choice.UNASKED, settings)
            self.assertEqual(settings['ng_bios'], str(self.archive))

    def test_a_batch_makes_each_game_with_its_own_bios(self):
        """A BIOS set and no answer: the request of a game made with it is the one a player who chose « My own BIOS » has, so it stays up to
        date; a game never made, or made with the free one, takes the free one."""
        from retrorecomp.systems import get_profile
        item, target = batch.BatchItem(path=self.root / 'game.zip', title='Game', system='ng', sha256='a' * 64), self.root / 'Game.exe'
        def request(saved, report):
            with mock.patch('retrorecomp.freshness.request_parts', side_effect=lambda item, settings: {'request': dict(settings)}):
                one = batch._Conversion('1/1', item, get_profile('ng'), self.root, self.root, target, [], print, run_options(saved), {})
                one.report_path = Path(self.report('conversion', report['bios']).report)
                one.resolve_settings()
            self.assertFalse(one.left_for_choice())
            self.assertEqual(one.run_settings, one.parts['request'])
            return one.parts['request']
        saved = {'ng_bios': 'own.zip'}
        own, free = request({**saved, 'ng_firmware': 'own'}, self.OWN_REPORT), request({**saved, 'ng_firmware': FREE}, self.FREE_REPORT)
        self.assertEqual((own['ng_bios'], free['ng_bios']), ('own.zip', str(self.archive)))
        self.assertEqual(request(saved, self.OWN_REPORT), own)                  # its exe is gone: its scores may be there still
        self.assertEqual(request(saved, {'bios': None}), free)                  # never made
        target.write_bytes(b'authored')
        self.assertEqual(request(saved, self.OWN_REPORT), own)
        self.assertEqual(request(saved, self.FREE_REPORT), free)

    def test_the_log_says_once_per_run_that_new_games_take_the_free_one(self):
        """The games of a run, in as many batches as the queue makes of it, share the run's options."""
        from retrorecomp.systems import get_profile
        class Stopped(Exception):
            pass
        def said(saved, names, exes=()):
            lines, options = [], run_options(saved)
            for name in names:
                item, target = batch.BatchItem(path=self.root / 'game.zip', title=name, system='ng', sha256='a' * 64), self.root / (name + '.exe')
                if name in exes:
                    target.write_bytes(b'authored')
                one = batch._Conversion('1/1', item, get_profile('ng'), self.root, self.root, target, [], lines.append, {**options}, {})
                one.report_path = Path(self.report('conversion', {'sha256': 'b' * 64, 'family': FREE}).report)
                with mock.patch('retrorecomp.freshness.request_parts', return_value={'request': 'r'}), \
                        mock.patch.multiple(one, settle_cover=mock.DEFAULT, keep_folder_choices=mock.DEFAULT, up_to_date=lambda: name == 'Current',
                                            choose_paths=mock.Mock(side_effect=Stopped)):
                    try:
                        one.run()
                    except Stopped:
                        pass
            return [line for line in lines if 'new games' in line]
        line = 'Neo Geo: new games are made with NeoFree BIOS; to use your own BIOS, choose it in Options.'
        self.assertEqual(said({'ng_bios': 'own.zip', 'language': 'fr'}, ['One', 'Two']), [line])
        self.assertEqual(said({'ng_bios': 'own.zip'}, ['One']), [line])                         # the next run says it again
        self.assertEqual(said({'ng_bios': 'own.zip'}, ['Current', 'Made'], ('Made',)), [])      # no game never made
        for saved in ({}, {'ng_bios': 'own.zip', 'ng_firmware': FREE}, {'ng_bios': 'own.zip', 'ng_firmware': 'own'}):
            self.assertEqual(said(saved, ['One']), [], saved)

    def test_the_batch_leaves_the_game_and_says_how_to_choose(self):
        target = self.root / 'Game.exe'
        said, result = [], {}
        item = SimpleNamespace(title='Game', system='ng', sha256='a' * 64)
        one = batch._Conversion('1/1', item, SimpleNamespace(id='ng'), self.root, self.root, target, [], said.append, {'language': 'en'}, result)
        one.settings = run_options({})
        one.bios_unasked = one.settings.pop(bios_choice.UNASKED)
        one.report_path = Path(self.report('conversion', {'sha256': 'a' * 64}).report)
        one.report_path, kept = self.root / 'none.json', one.report_path
        self.assertFalse(one.left_for_choice())                 # never made
        one.report_path = kept
        self.assertFalse(one.left_for_choice())                 # its exe is gone and no BIOS is set: a new game
        target.write_bytes(b'authored')
        self.assertTrue(one.left_for_choice())
        self.assertEqual(result['status'], 'skipped')
        self.assertIn('--ng-bios', said[0])
        self.assertEqual(target.read_bytes(), b'authored')


class WholeRunTests(ChoiceCase):
    """An authored cartridge through the whole of a run, with a converter that only notes the BIOS it was given. A BIOS set, no answer."""

    def setUp(self):
        super().setUp()
        from retrorecomp.neogeo import validate_bios
        self.used, self.own = [], self.root / 'own.zip'
        self.own.write_bytes(b'authored')
        self.games, self.cartridge = self.root / 'Games', self.root / 'game.neo'
        self.write_cartridge()
        records = {str(self.own.resolve()): {'sha256': 'a' * 64}, str(self.archive.resolve()): {'sha256': 'b' * 64, 'family': FREE}}
        validate = lambda path: records[str(Path(path).resolve())] if str(Path(path).resolve()) in records and Path(path).is_file() else validate_bios(path)
        for patcher in (mock.patch('retrorecomp.neogeo.validate_bios', validate), mock.patch('retrorecomp.publishing.compact_executable'),
                        mock.patch('retrorecomp.freshness._no_new_hints', return_value=True),
                        mock.patch('retrorecomp.neogeo_takeover.take_over', return_value=None),
                        mock.patch('retrorecomp.systems.neogeo.NeoGeoProfile.convert', self.converter(validate))):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.first = self.run_batch(ng_bios=str(self.own), ng_firmware='own')
        self.assertEqual((self.first['status'], self.used), ('success', ['own']))
        self.exe, self.report_file = Path(self.first['executable']), Path(self.first['report'])

    def write_cartridge(self, music=0x100):
        from tests.test_neogeo_homebrew import neo_container
        self.cartridge.write_bytes(neo_container(lengths=(0x400, 0x20000, 0x10000, 0x1000, 0, music)))

    def program(self):
        from tests.test_batch import NATIVE_MAGIC
        return NATIVE_MAGIC + b'[Retro-Recomp]\0' + batch.identify(self.cartridge).sha256.encode() + b'\0'

    def converter(self, validate):
        def convert(path, *, output, title, **options):
            bios = validate(Path(options['ng_bios']))
            self.used.append('free' if bios.get('family') else 'own')
            output.mkdir(parents=True, exist_ok=True)
            built = output / ('built' + batch_exe())
            built.write_bytes(self.program())
            (output / 'conversion-report.json').write_text(json.dumps(
                {'version': __version__, 'runtime_feedback': {'identity': 'i', 'fingerprint': 'f'}, 'system': {'id': 'ng'}, 'executable': built.name, 'rom': {'name': path.name}, 'bios': bios, 'video_model': {'standard': 'mvs'},
                 'final_checks': [{'interpreter_percent': 0}]}), encoding='utf-8')
            return built
        return staticmethod(convert)

    def run_batch(self, output=None, force=True, **saved):
        self.log = []
        options = run_options({'online_cover': False, 'use_cover': False, **saved})
        return batch.convert_batch([batch.identify(self.cartridge)], output or self.games, emit=self.log.append, **{**options, 'force': force})['games'][0]

    def again(self, **more):
        """The BIOS the game is made with the next time."""
        self.used.clear()
        self.run_batch(ng_bios=str(self.own), **more)
        return self.used

    def renamed(self, name):
        self.exe.rename(self.exe.with_name(name.replace('T', self.exe.stem) + batch_exe()))

    def test_a_game_made_with_the_own_bios_keeps_it(self):
        self.assertEqual(self.again(), ['own'])
        self.assertFalse([line for line in self.log if 'new games' in line])

    def test_an_exe_the_player_renamed(self):
        for name in ('T (mine)', 'T (mine) old', 'T (MVS) v1.0'):
            with self.subTest(name=name):
                self.renamed(name)
                self.assertEqual(self.again(), ['own'])
                self.assertEqual(json.loads(self.report_file.read_text(encoding='utf-8'))['bios'], {'sha256': 'a' * 64})
                next(path for path in self.exe.parent.glob('*' + batch_exe()) if path != self.exe and path.is_file()).unlink()

    def test_a_renamed_exe_whose_report_says_nothing(self):
        """No report names it: it is one of the player's copies, and it answers for the game."""
        self.renamed('T (mine) old')
        self.report_file.write_text('{', encoding='utf-8')
        item = batch.identify(self.cartridge)
        names = batch._OutputNames(self.exe.parent, identities={item.sha256})
        target, previous = names.reserve(item)
        self.assertEqual((target, previous, len(names.copies(item, target, previous))), (self.exe, [], 1))
        self.assertEqual(self.again(), ['own'])

    def test_a_game_whose_title_changed_and_whose_report_does_not_say(self):
        """The earlier exe is one a report names, not a copy."""
        report = json.loads(self.report_file.read_text(encoding='utf-8'))
        del report['bios']
        former = self.exe.with_name('Another title' + batch_exe())
        self.exe.rename(former)
        self.report_file.write_text(json.dumps({**report, 'executable': former.name}), encoding='utf-8')
        item, given = batch.identify(self.cartridge), {}
        names = batch._OutputNames(self.exe.parent, identities={item.sha256})
        target, previous = names.reserve(item)
        self.assertEqual((target, previous, names.copies(item, target, previous)), (self.exe, [former], []))
        options = {**run_options({'ng_bios': str(self.own)}), 'use_cover': False}
        with mock.patch('retrorecomp.freshness.request_parts', side_effect=lambda item, settings: given.update(settings) or {'request': 'r'}):
            batch._Conversion('1/1', item, batch.get_profile('ng'), self.exe.parent, self.report_file.parent, target, previous, print, options,
                              {}).resolve_settings()
        self.assertEqual(given['ng_bios'], str(self.own))

    def test_a_game_that_does_not_say_its_bios_is_never_switched(self):
        import shutil
        shutil.rmtree(self.report_file.parent)
        self.exe.write_bytes(self.program())
        self.assertEqual(self.again(), ['own'])

    def test_a_deleted_exe_whose_report_is_there(self):
        self.exe.unlink()
        self.assertEqual(self.again(), ['own'])
        self.assertFalse([line for line in self.log if 'new games' in line])

    def test_a_bios_set_whose_file_is_gone_fails_that_game_alone_and_leaves_it(self):
        self.own.unlink()
        before = self.exe.read_bytes(), self.report_file.read_bytes()
        other = self.root / 'other.neo'
        first = self.cartridge.read_bytes()
        self.write_cartridge(0x200)
        self.cartridge.rename(other)
        self.cartridge.write_bytes(first)
        self.used.clear()
        options = run_options({'online_cover': False, 'use_cover': False, 'ng_bios': str(self.own)})
        with mock.patch.object(self, 'cartridge', other):       # what the converter writes for the game never made
            rows = batch.convert_batch([batch.identify(self.root / 'game.neo'), batch.identify(other)], self.games, emit=lambda text: None,
                                       **{**options, 'force': True})['games']
        self.assertEqual(([row['status'] for row in rows], self.used), (['error', 'success'], ['free']))
        self.assertEqual((self.exe.read_bytes(), self.report_file.read_bytes()), before)

    def test_another_folder_makes_a_new_game(self):
        self.assertEqual(self.again(output=self.root / 'Elsewhere'), ['free'])
        self.assertEqual(len([line for line in self.log if 'new games' in line]), 1)

    def test_another_game_is_a_new_one(self):
        self.write_cartridge(0x200)
        self.assertEqual(self.again(), ['free'])

    def switched(self, force=False, picked=False, **saved):
        """The status of the game the player's choice of the free BIOS finds, the BIOS it was made with then, and what the log says."""
        self.used.clear()
        with mock.patch.object(batch.BatchItem, 'picked', picked):
            row = self.run_batch(force=force, **{'ng_bios': str(self.own), 'ng_firmware': FREE, **saved})
        said = [line for line in self.log if 'to switch it to' in line.lower()]
        return row['status'], [*self.used], len(said)

    def test_no_answer_and_keep_leave_a_game_that_is_up_to_date(self):
        for saved in ({'ng_firmware': ''}, {'ng_firmware': 'own'}):
            self.assertEqual(self.switched(picked=True, **saved), ('current', [], 0))

    def test_all_the_games_the_ones_up_to_date_stay_and_the_log_says_how_to_switch(self):
        before = self.exe.read_bytes(), self.report_file.read_bytes()
        self.assertEqual(self.switched(), ('current', [], 1))
        self.assertEqual((self.exe.read_bytes(), self.report_file.read_bytes()), before)
        self.assertIn(self.exe.stem + ': up to date with your own BIOS; to switch it to NeoFree BIOS, Reconvert it in Compiled Games (--force).', self.log)
        self.assertEqual(self.switched(), ('current', [], 1), 'and the next time')

    def test_a_game_the_player_picked_switches(self):
        self.assertEqual(self.switched(picked=True), ('success', ['free'], 0))
        self.assertEqual(self.switched(), ('current', [], 0), 'made with the free one now')

    def test_a_forced_game_switches(self):
        self.assertEqual(self.switched(force=True), ('success', ['free'], 0))

    def test_a_game_that_must_be_made_again_anyway_switches(self):
        report = json.loads(self.report_file.read_text(encoding='utf-8'))
        report['export_receipt']['request'] = 'another version'
        self.report_file.write_text(json.dumps(report), encoding='utf-8')
        self.assertEqual(self.switched(), ('success', ['free'], 0))

    def test_with_no_bios_set_the_choice_is_followed(self):
        self.assertEqual(self.switched(ng_bios=''), ('success', ['free'], 0))

    def test_a_bios_set_that_cannot_be_read_leaves_all_its_games_and_says_so(self):
        """A disk that is off starts no long run."""
        self.own.unlink()
        before = self.exe.read_bytes(), self.report_file.read_bytes()
        self.assertEqual(self.switched(), ('skipped', [], 1))
        self.assertEqual((self.exe.read_bytes(), self.report_file.read_bytes()), before)
        self.assertTrue([line for line in self.log if 'left as it is: it was made with your own BIOS, which cannot be read now' in line])
        item = batch.identify(self.cartridge)
        options = {**run_options({'ng_bios': str(self.own), 'ng_firmware': FREE}), 'use_cover': False}
        self.assertTrue(batch.leaves_as_it_is(item, self.exe.parent, self.exe, self.report_file, options))
        self.assertEqual(self.switched(picked=True), ('success', ['free'], 0))

    def test_a_deleted_exe_with_no_bios_set_is_a_new_game(self):
        self.used.clear()
        self.assertEqual(self.run_batch(force=False)['status'], 'skipped')
        self.exe.unlink()
        self.assertEqual((self.run_batch(force=False)['status'], self.used), ('success', ['free']))

    def test_a_reconversion_gives_the_copies_as_text(self):
        self.exe.unlink()
        self.report_file.write_text('{', encoding='utf-8')
        item, copy = batch.identify(self.cartridge), self.exe.with_name('Copy' + batch_exe())
        copy.write_bytes(self.program())
        row = batch._convert_one(0, item, 1, batch.get_profile('ng'), self.exe.parent, self.report_file.parent, self.exe, [], print,
                                 {**run_options({'ng_bios': str(self.own)}), 'use_cover': False}, copies=[str(copy)])
        self.assertEqual((row['status'], self.used[1:]), ('success', ['own']), row)

    def test_the_command_line_picks_the_games_it_names_not_those_of_a_folder(self):
        import contextlib
        import io
        import RetroRecomp
        for arguments, picked in ((('batch', str(self.cartridge)), True), (('convert', str(self.cartridge)), True),
                                  (('batch', str(self.root / 'roms')), False), (('batch', '--rom-dir', str(self.root / 'roms')), False)):
            (self.root / 'roms').mkdir(exist_ok=True)
            (self.root / 'roms/other.neo').write_bytes(self.cartridge.read_bytes())
            given, resolved, resolve = [], [], Path.resolve
            record = {'games': [], 'succeeded': 0, 'requested': 1, 'failed': 0, 'current': 1, 'existing': 0, 'pending': 0}
            with mock.patch('sys.argv', ['RetroRecomp.py', *arguments, '--output', str(self.games)]), \
                    mock.patch('retrorecomp.cli_commands.ensure_build_tools'), mock.patch('retrorecomp.conversion_counts.after_run'), \
                    mock.patch('retrorecomp.cli_commands.place_folder_icons'), \
                    mock.patch.object(Path, 'resolve', lambda path, *more: resolved.append(path.name) or resolve(path, *more)), \
                    mock.patch('RetroRecomp.convert_batch', side_effect=lambda items, *_, **__: given.extend(items) or record), \
                    mock.patch('retrorecomp.shared_batch.prepare', return_value={'paths': {}, 'summary': None, 'error': None, 'base': None}), \
                    contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as said:
                self.assertEqual(RetroRecomp.main(), 0, said.getvalue())
            self.assertEqual([item.picked for item in given], [picked], arguments)
            if not picked:
                self.assertEqual(resolved.count('other.neo'), 2, 'the list and the reading of the file, none for the mark')

    def test_a_reconversion_from_compiled_games(self):
        """The window's « Reconvert » hands the batch the player's own BIOS, or the game's own taken back from it."""
        import queue
        import threading
        from retrorecomp import reconvert_run
        from retrorecomp.compiled_games import Game
        given = []
        identity = batch.identify(self.cartridge).sha256
        game = Game(str(self.exe), 'ng', identity, 'Authored', str(self.report_file))
        window = SimpleNamespace(cancel=threading.Event(), messages=queue.Queue(), tr=lambda key, **values: key, tr_en=lambda key, **values: key,
                                 saved={'write_gamelist': False}, compiled_inventory=SimpleNamespace(snapshot=list, remember=lambda game: None, save=lambda: None), shared_rom_keys=lambda rows, options: [],
                                 prepare_shared_paths=lambda keys, use: {}, share_source=lambda *arguments: None)

        def back(game, options, folder, *_):        # firmware_back.complete, for an export that holds its BIOS
            path = options['ng_bios']
            return SimpleNamespace(options={**options, 'ng_bios': path or 'taken back'}, taken=[], unproved=[])
        for saved, expected in (({'ng_bios': str(self.own)}, str(self.own)), ({}, 'taken back'), ({'ng_firmware': FREE}, str(self.archive))):
            options = reconvert_run.reconvert_options(saved)[0]
            with mock.patch('retrorecomp.batch._convert_in_budget', side_effect=lambda *arguments, **_: given.append(arguments[10]['ng_bios']) or
                            {'status': 'error', 'message': ''}), mock.patch('retrorecomp.firmware_back.complete', side_effect=back), \
                    mock.patch('retrorecomp.game_details.Cards'):
                for _, _, work in reconvert_run.ReconvertSide(window, None).tasks([(game, self.cartridge)], options, 1, {}, False):
                    work()
            self.assertTrue(given, list(window.messages.queue))
            self.assertEqual(given.pop(), expected, (saved, list(window.messages.queue)))

    def test_the_command_line_keeps_the_mark_of_the_run(self):
        import contextlib
        import io
        import RetroRecomp
        self.used.clear()
        keys = []
        for command in ('batch', 'convert'):
            argv = ['RetroRecomp.py', command, str(self.cartridge), '--output', str(self.games), '--no-online-cover', '--no-cover'] + (
                ['--force'] if command == 'batch' else [])
            if command == 'convert':
                self.report_file.unlink()           # not up to date: made again
            with mock.patch('sys.argv', argv), mock.patch.object(RetroRecomp, 'load_preferences', return_value={'ng_bios': str(self.own)}), \
                    mock.patch('retrorecomp.cli_commands.ensure_build_tools'), mock.patch('retrorecomp.batch._prepare_shared'), \
                    mock.patch('retrorecomp.batch._prepare_sdl'), mock.patch('retrorecomp.conversion_counts.after_run'), \
                    mock.patch('retrorecomp.cli_commands.place_folder_icons'), \
                    mock.patch('retrorecomp.shared_batch.rom_keys', side_effect=lambda rows, *bioses: keys.append(bioses) or []), \
                    mock.patch('retrorecomp.shared_batch.prepare', return_value={'paths': {}, 'summary': None, 'error': None, 'base': None}), \
                    contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as said:
                self.assertEqual(RetroRecomp.main(), 0, said.getvalue())
        self.assertEqual(self.used, ['own', 'own'])
        self.assertEqual(keys, [(str(self.archive), str(self.own))])


def batch_exe() -> str:
    return '.exe' if os.name == 'nt' else ''


class SwitchTests(unittest.TestCase):
    def test_not_offered_or_not_there_is_no_archive(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch('retrorecomp.paths.ASSETS', Path(folder)):
            self.assertIsNone(neogeo_neofree.archive())
            path = Path(folder) / neogeo_neofree.ARCHIVE
            path.parent.mkdir(parents=True)
            path.write_bytes(b'authored')
            self.assertIsNone(neogeo_neofree.archive())             # damaged: not offered
            with mock.patch.object(neogeo_neofree, 'ARCHIVE_SHA256', hashlib.sha256(b'authored').hexdigest()):
                self.assertEqual(neogeo_neofree.archive(), path)
            with mock.patch.object(neogeo_neofree, 'OFFERED', False):
                self.assertIsNone(neogeo_neofree.archive())


class QuestionTests(ChoiceCase):
    def ask(self, games, saved, line=None, where='games'):
        bridge = BiosServices()
        bridge.saved, bridge.line, bridge.tr = saved, line, lambda key: key
        bridge.chosen_games = lambda keys: games
        bridge.items = {name: SimpleNamespace(system='ng', sha256=name) for name in ('one', 'never made')}
        bridge.compiled_inventory = SimpleNamespace(snapshot=lambda: games)
        return bridge.op_firmware_question(['one', 'never made'], where)

    def test_it_is_asked_once_before_a_game_made_with_the_own_bios_is_made_again(self):
        own, free = self.report('one', {'sha256': 'a' * 64}), self.report('two', {'sha256': 'b' * 64, 'family': FREE})
        saved = {'ng_bios': 'own.zip'}
        told = {'ask': True, 'machine': 'ng', 'option': 'ng_firmware', 'games': 1, 'saves': 'carried', 'console': True}           # that archive cannot be read: the console mode is named
        self.assertEqual(self.ask([own, free], saved), told)
        self.assertEqual(self.ask([own, free], saved, where='queue'), told)
        self.assertEqual(self.ask([own, free], {}), {**told, 'console': False})         # none set, and a game made with one
        self.assertEqual(self.ask([], saved, where='queue'), NO_QUESTION)               # a first conversion: the free one
        for games, preferences, line in (([free], {}, None), ([free], saved, None), ([own], saved, object()), ([], saved, None),
                                         ([own], {**saved, 'ng_firmware': 'own'}, None), ([own], {**saved, 'ng_firmware': FREE}, None)):
            self.assertEqual(self.ask(games, preferences, line), NO_QUESTION)

    def test_a_report_that_cannot_be_read_counts_for_no_game(self):
        broken = SimpleNamespace(system='ng', identity='one', report=str(self.root / 'missing.json'), executable='')
        self.assertEqual(self.ask([broken], {'ng_bios': 'own.zip'}), NO_QUESTION)

    def test_the_console_mode_is_named_to_a_player_who_has_it(self):
        mode = lambda made, **found: self.with_archive(made, found)
        self.assertTrue(mode((), aes={'crc32': 'd27a71f1'}))
        self.assertFalse(mode(()))
        plain, console = self.report('plain', {'sha256': 'a' * 64}), self.report('console', {'sha256': 'a' * 64}, runtime_modes={'aes_available': True})
        self.assertFalse(console_mode(CHOICE, {}, [plain]))
        self.assertTrue(console_mode(CHOICE, {}, [plain, console]))             # no archive set any more: the game made tells
        (self.root / 'lost.exe').write_bytes(b'authored')
        lost = SimpleNamespace(system='ng', identity='lost', report=str(self.root / 'gone.json'), executable=str(self.root / 'lost.exe'))
        self.assertTrue(console_mode(CHOICE, {}, [lost]))                       # known by its exe alone: it cannot be told
        with mock.patch.object(bios_choice, 'of_export', return_value='own'):
            self.assertEqual(self.ask([lost], {}), {'ask': True, 'machine': 'ng', 'option': 'ng_firmware', 'games': 1, 'saves': 'carried', 'console': True})
        self.assertEqual(self.ask([lost], {})['games'], 1)                      # nor does its exe say it: when in doubt, asked

    def with_archive(self, made, found):
        with mock.patch('retrorecomp.neogeo.validate_bios', return_value={'sha256': 'a' * 64, **found}):
            return console_mode(CHOICE, {'ng_bios': str(self.root / 'own.zip')}, made)

    def test_a_room_names_the_hosts_pick_or_the_guests_own_export(self):
        own = self.report('one', {'sha256': 'a' * 64})
        for keys, answer, asks in ((['pick'], None, True), ([], {'entry': SimpleNamespace(key='mine')}, True), ([], None, False), (['gone'], None, False)):
            bridge = BiosServices()
            bridge.saved, bridge.line = {'ng_bios': 'own.zip'}, None
            bridge.mp_entry = lambda key: SimpleNamespace(key=key) if key == 'pick' else None
            bridge.mp_own_answer = lambda: answer
            bridge.chosen_games = lambda keys: [own] if keys in (['pick'], ['mine']) else []
            self.assertEqual(bridge.op_firmware_question(keys, 'room')['ask'], asks, (keys, answer))

    def test_the_card_says_the_scores_that_wait(self):
        bridge = BiosServices()
        bridge.tr = lambda key: key
        free = {'sha256': 'b' * 64, 'family': FREE}
        for record, waits in ((None, False), ({'final': False}, True), ({'final': True}, False)):
            game = self.report('one', free, **({bios_choice.SCORES: record} if record else {}))
            self.assertEqual(bridge.firmware_of(game)['firmware']['scores_wait'], waits, record)

    def test_the_answer_is_the_setting(self):
        bridge, kept, self.advance = BiosServices(), {}, self.archive
        bridge.set_preferences = kept.update
        self.assertEqual(bridge.op_firmware_answer('ng', 'free'), {'option': 'ng_firmware', 'value': FREE})
        self.assertEqual(bridge.op_firmware_answer('gba', 'own'), {'option': 'gba_firmware', 'value': 'own'})
        self.assertEqual(kept, {'ng_firmware': FREE, 'gba_firmware': 'own'})
        for machine, answer in (('ng', 'other'), ('md', 'free')):
            with self.assertRaises(ValueError):
                bridge.op_firmware_answer(machine, answer)

    def test_one_question_a_machine_and_the_next_once_the_first_is_answered(self):
        self.advance = self.archive
        neo = self.report('one', {'sha256': 'a' * 64})
        gba = SimpleNamespace(system='gba', identity='two', report=self.report('two', {'sha256': 'c' * 64}).report, executable='')
        free = SimpleNamespace(system='gba', identity='two', report=self.report('three', {'sha256': 'b' * 64, 'family': 'emibios'}).report, executable='')
        self.assertEqual(self.ask([neo, gba], {})['machine'], 'ng')
        told = {'ask': True, 'machine': 'gba', 'option': 'gba_firmware', 'games': 1, 'saves': 'kept', 'console': False}
        self.assertEqual(self.ask([neo, gba], {'ng_firmware': FREE}), told)
        self.assertEqual(self.ask([neo, gba], {'ng_firmware': FREE, 'gba_firmware': 'own'}), NO_QUESTION)
        self.assertEqual(self.ask([free], {}), NO_QUESTION)

    def test_the_window_knows_the_same_machines(self):
        import re
        text = (Path(__file__).resolve().parents[1] / 'gui/src/firmware_app.rs').read_text(encoding='utf-8')
        listed = text[text.index('const MACHINES'):text.index('const FREE')]
        self.assertEqual(re.findall(r'\("(\w+)", "[\w-]+\.png"', listed), list(bios_choice.CHOICES))
        for name in re.findall(r'"([\w-]+\.png)"', listed):
            self.assertTrue((Path(__file__).resolve().parents[1] / 'assets' / name).is_file(), name)

    def test_every_choice_has_its_words(self):
        from retrorecomp.i18n import STRINGS
        for choice in bios_choice.CHOICES.values():
            for word in ('label', 'hint', 'needed', 'title', 'message', 'saves', 'keep', 'switch', *(f'choice_{value}' for value in choice.values())):
                self.assertIn(f'{choice.option}_{word}', STRINGS)
            self.assertIn(choice.path + '_invalid', STRINGS)

    def test_the_card_names_the_bios_of_a_game(self):
        bridge = BiosServices()
        bridge.tr = lambda key: key
        self.assertEqual(bridge.firmware_of(self.report('one', {'sha256': 'b' * 64, 'family': FREE})), {'firmware': {'id': FREE, 'label': 'NeoFree BIOS', 'scores_wait': False}})
        self.assertEqual(bridge.firmware_of(self.report('two', {'sha256': 'a' * 64})), {'firmware': {'id': 'own', 'label': 'ng_firmware_choice_own', 'scores_wait': False}})
        self.assertEqual(bridge.firmware_of(self.report('three', {})), {})
        self.assertEqual(bridge.firmware_of(SimpleNamespace(system='md', report='x')), {})


class OptionsTests(ChoiceCase):
    def test_a_save_that_did_not_touch_it_is_no_answer(self):
        self.assertEqual(bios_choice.saved_change(CHOICE, {}, FREE), {})
        self.assertEqual(bios_choice.saved_change(CHOICE, {'ng_bios': 'own.zip'}, FREE), {})
        self.assertEqual(bios_choice.saved_change(CHOICE, {'ng_bios': 'own.zip'}, 'own'), {'ng_firmware': 'own'})
        self.assertEqual(bios_choice.saved_change(CHOICE, {'ng_firmware': FREE}, 'own'), {'ng_firmware': 'own'})
        self.assertEqual(bios_choice.saved_change(CHOICE, {}, ''), {})

    def page(self, window):
        options = window.ask('options')
        return options['values'], next(machine for machine in options['machines'] if machine['id'] == 'ng')['options']

    def test_the_options_page(self):
        from tests.test_ui_bridge import Conversation
        with tempfile.TemporaryDirectory() as games:
            window = Conversation()
            self.addCleanup(window.close)
            # the data folder is that of the whole run: the next test finds no BIOS set
            self.addCleanup(lambda: window.ask('preferences', values={'ng_bios': '', 'ng_firmware': '', 'output': '', 'custom_output': False}))
            window.ask('preferences', values={'output': games, 'custom_output': True, 'language': 'en', 'ng_bios': 'own.zip'})
            values, options = self.page(window)
            self.assertEqual((options[0]['name'], options[0]['kind'], options[0]['top']), ('ng_firmware', 'choice', True))
            self.assertEqual([choice['value'] for choice in options[0]['choices']], [FREE, 'own'])
            self.assertEqual([(option['name'], option['when']) for option in options if 'when' in option], [('ng_bios', ['ng_firmware', 'own'])])
            self.assertEqual(values['ng_firmware'], FREE)                   # what the next new game takes
            self.assertNotIn('error', window.ask('save_options', values=values))
            from retrorecomp.paths import load_preferences
            self.assertNotIn('ng_firmware', load_preferences())
            self.assertEqual(load_preferences()['ng_bios'], 'own.zip')
            for value in ('own', FREE):
                self.assertNotIn('error', window.ask('save_options', values={**values, 'ng_firmware': value}))
                self.assertEqual(load_preferences()['ng_firmware'], value)
                self.assertEqual(self.page(window)[0]['ng_firmware'], value)
            with mock.patch.object(neogeo_neofree, 'archive', lambda: None):
                values, options = self.page(window)
                self.assertNotIn('ng_firmware', values)
                self.assertFalse([option for option in options if 'when' in option or option['name'] == 'ng_firmware'])


class SearchTests(ChoiceCase):
    def test_a_free_archive_in_a_folder_is_not_the_players_bios(self):
        from retrorecomp import firmware_search
        for found, count in (({'sha256': 'b' * 64, 'family': FREE}, 0), ({'sha256': 'a' * 64}, 1)):
            with mock.patch('retrorecomp.neogeo.validate_bios', return_value=found):
                self.assertEqual(len(firmware_search._neogeo(self.archive)), count)


if __name__ == '__main__':
    unittest.main()
