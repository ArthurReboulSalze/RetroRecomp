"""A machine's default core apart from its primary one (machine_cores.Core.default): what a game never made is converted with when the
player chose nothing. The primary stays what every game that names no core runs on, so no game already made changes core, stamp or
request. No ROM, no window, no sound."""
from dataclasses import replace
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from retrorecomp import machine_cores
from retrorecomp.gui_common import run_options
from tests.test_amiga_same_game import Machine, archive
from tests.test_machine_cores import command_line

AMIGAS = ('amiga', 'a1200')
EVERY = ('sms', 'gg', *AMIGAS, 'cd32', 'cdtv')           # the machines with several cores for a player
UNCHOSEN = 'cores_unchosen'


def setUpModule():
    """The PlayStation's second core as it is while it is developer only, whatever its switch says and on both systems: these are the rules of any core. Where one is offered, a test says so."""
    beetle, second = machine_cores.CORES['psx']
    closed = patch.dict(machine_cores.CORES, {'psx': (beetle, replace(second, developer_only=True))})
    closed.start()
    unittest.addModuleCleanup(closed.stop)


class OldGamesTests(unittest.TestCase):
    """The games players have (1.15.6 and before) name no core: 462 of them in the maintainer's library, every one made with vAmiga."""

    def test_a_game_that_names_no_core_is_vamiga_s(self):
        from retrorecomp.compatibility import export_unit
        from retrorecomp.compiled_games import no_session
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'conversion-report.json'
            for system in AMIGAS:
                for report in ({}, {'version': '1.15.6'}, {'rebuilt': {'schema': 1}}, {'simulation_identity': {'schema': 2, 'options': {'standard': 'pal'}}}):
                    report = {'system': {'id': system}, **report}
                    path.write_text(json.dumps(report), encoding='utf-8')
                    with self.subTest(report=report):
                        self.assertEqual(machine_cores.core_of_report(system, report).id, 'vamiga')
                        self.assertEqual(machine_cores.told_core(system, report), '')
                        self.assertEqual(no_session(report), '', 'it still plays a match')
                        self.assertEqual(export_unit(system, path), '', 'judged by the stamps it was made with')

    def test_the_default_is_not_the_primary(self):
        from retrorecomp.library import library_root
        for system in AMIGAS:
            self.assertEqual((machine_cores.primary(system).id, machine_cores.default(system).id), ('vamiga', 'chips'))
            self.assertEqual(machine_cores.library_root(system, machine_cores.primary(system)), library_root(system))
            # inside, a request that names no core is still the primary's: its request and its unit are those of today
            settings = {'passes': 3}
            self.assertEqual(machine_cores.resolve(system, settings).id, 'vamiga')
            self.assertEqual((settings, machine_cores.unit(system, {})), ({'passes': 3}, ''))
        for system in ('sms', 'gg', 'psx'):
            self.assertEqual(machine_cores.default(system), machine_cores.primary(system))
        self.assertIsNone(machine_cores.default('md'))

    def test_a_default_this_installation_does_not_offer_is_the_primary(self):
        first, second = machine_cores.AMIGA
        from dataclasses import replace
        with patch.dict(machine_cores.CORES, {'amiga': (first, replace(second, developer_only=True))}):
            self.assertEqual(machine_cores.default('amiga').id, 'vamiga')
            self.assertEqual(machine_cores.apply_default({})[UNCHOSEN], ('sms', 'gg', 'a1200', 'cd32', 'cdtv'), 'one core here: nothing to choose')


class OptionsTests(unittest.TestCase):
    def test_a_first_save_of_the_options_is_no_choice(self):
        from retrorecomp.paths import load_preferences
        from tests.test_ui_bridge import Conversation
        names = [machine_cores.option_name(system) for system in AMIGAS]
        with tempfile.TemporaryDirectory() as games:
            window = Conversation()
            self.addCleanup(window.close)
            self.addCleanup(lambda: window.ask('preferences', values={**dict.fromkeys(names, ''), 'output': '', 'custom_output': False}))
            window.ask('preferences', values={'output': games, 'custom_output': True, **dict.fromkeys(names, '')})
            values = window.ask('options')['values']
            self.assertEqual([values[name] for name in names], ['automatic', 'automatic'])
            self.assertNotIn('error', window.ask('save_options', values=values))
            self.assertEqual([load_preferences().get(name) or '' for name in names], ['', ''])
            self.assertEqual(run_options(load_preferences())[UNCHOSEN], EVERY)
            self.assertNotIn('error', window.ask('save_options', values={**values, 'amiga_core': 'vamiga'}))
            self.assertEqual(load_preferences()['amiga_core'], 'vamiga')
            self.assertEqual(run_options(load_preferences())[UNCHOSEN], tuple(system for system in EVERY if system != 'amiga'))
            # the default named is a choice, for the games one has; « Automatic » takes any choice back
            for value, kept in (('chips', 'chips'), ('automatic', None)):
                self.assertNotIn('error', window.ask('save_options', values={**values, 'amiga_core': value}))
                self.assertEqual(load_preferences()['amiga_core'], kept)
                self.assertEqual(window.ask('options')['values']['amiga_core'], value)

    def test_what_a_save_writes(self):
        for shown, kept in (('automatic', None), ('banked', 'banked'), ('functions', 'functions'), ('gone', None)):
            self.assertEqual(machine_cores.saved_change('sms', shown), {'sms_core': kept})

    def test_the_window_never_says_recommended_beside_experimental(self):
        words = {'option_core_automatic': 'Automatic', 'option_core_recommended': 'recommended', 'option_core_experimental': 'experimental'}.get
        for system in machine_cores.CORES:
            self.assertEqual(machine_cores.label(system, 'automatic', words), 'Automatic · recommended')
            self.assertFalse([core.label for core in machine_cores.cores(system) if 'recommended' in machine_cores.label(system, core.id, words)])
        said = {core.id: machine_cores.label(system, core.id, words) for system in machine_cores.CORES if system not in ('cd32', 'cdtv') for core in machine_cores.cores(system)}
        self.assertEqual({core for core, text in said.items() if 'experimental' in text}, {'functions', 'psxrecomp'})
        self.assertEqual((said['chips'], said['vamiga']), ('RR-Chips', 'vAmiga (Dirk W. Hoffmann)'))
        # The two consoles' second choice is one: vAmiga is what a new disc gets.
        for system in ('cd32', 'cdtv'):
            self.assertEqual([machine_cores.label(system, core, words) for core in ('vamiga', 'chips')], ['vAmiga (Dirk W. Hoffmann)', 'RR-Chips · experimental'])


class EdgeTests(unittest.TestCase):
    """The default enters a run at its edges: the window's queue and Reconvert (gui_common.run_options), the command line."""

    def test_the_window(self):
        from retrorecomp.reconvert_run import reconvert_options
        from retrorecomp.ui_bridge import conversion_preferences
        for read in (run_options, lambda saved: run_options(conversion_preferences(saved)),
                     lambda saved: reconvert_options(conversion_preferences(saved))[0]):
            new, asked = read({}), read({'amiga_core': 'vamiga', 'a1200_core': 'chips'})
            self.assertEqual((new['amiga_core'], new['a1200_core'], new['sms_core'], new[UNCHOSEN]), ('chips', 'chips', 'banked', EVERY))
            self.assertEqual((asked['amiga_core'], asked['a1200_core'], asked[UNCHOSEN]), ('vamiga', 'chips', ('sms', 'gg', 'cd32', 'cdtv')))
            self.assertNotIn('psx_core', new, 'one core offered: nothing to choose')

    def test_a_saved_core_that_is_gone_is_no_choice(self):
        saved = {'amiga_core': 'gone'}
        self.assertEqual(run_options(machine_cores.usable(saved))[UNCHOSEN], EVERY)
        self.assertEqual(list(machine_cores.fallbacks(saved)), ['RR-Chips'])

    def test_the_command_line(self):
        for command in ('convert', 'batch'):
            for argv, saved, core, unchosen in (((), {}, 'chips', True), ((), {'amiga_core': 'vamiga'}, 'vamiga', False),
                                                (('--core', 'chips'), {}, 'chips', False), (('--amiga-core', 'chips'), {}, 'chips', False),
                                                (('--core', 'vamiga'), {'amiga_core': 'chips'}, 'vamiga', False)):
                with self.subTest(command=command, argv=argv, saved=saved):
                    code, err, options = command_line([command, 'game.lha', *argv], saved, ('amiga',))
                    self.assertEqual((code, options['amiga_core'], 'amiga' in options.get(UNCHOSEN, ())), (0, core, unchosen), err)

    def test_a_multiplayer_recipe_without_a_core_is_still_the_primary_s(self):
        from retrorecomp import netplay_recipe
        with patch.object(netplay_recipe, 'conversion_options', return_value={}):
            keywords = netplay_recipe.job_keywords({'system': 'amiga', 'options': {}}, {})
        self.assertNotIn(UNCHOSEN, keywords)
        self.assertEqual(machine_cores.resolve('amiga', keywords).id, 'vamiga')

    def test_a_manifest_goes_to_the_core_a_new_game_gets(self):
        from retrorecomp.cli_commands import manifest_core
        with tempfile.TemporaryDirectory() as folder, patch('retrorecomp.paths.load_preferences', return_value={}):
            manifest = Path(folder) / 'manifest.json'
            self.assertEqual(manifest_core('amiga', 'a' * 64, manifest, None).id, 'chips')
            (Path(folder) / 'conversion-report.json').write_text(json.dumps({'rom': {'sha256': 'a' * 64}}), encoding='utf-8')
            self.assertEqual(manifest_core('amiga', 'a' * 64, manifest, None).id, 'vamiga', 'beside a game made before the cores')


class BatchCase(unittest.TestCase):

    def setUp(self):
        self.machine = Machine(self)
        self.source = self.machine.write('first/Game.lha', archive())
        self.exe = self.machine.folder / 'Game.exe'
        self.reports = self.machine.folder / 'datas/reports/x'
        self.reports.mkdir(parents=True)

    def conversion(self, options, report=None, exe=True, refusal='', previous=()):
        from retrorecomp import batch
        from retrorecomp.systems import get_profile
        path = self.reports / 'conversion-report.json'
        path.unlink(missing_ok=True)
        if report is not None:
            path.write_text(json.dumps(report), encoding='utf-8')
        self.exe.unlink(missing_ok=True)
        if exe:
            self.exe.write_bytes(b'MZ')
        item = batch.identify(self.source)
        self.result = {}
        made = batch._Conversion('1/1', item, get_profile(item.system), self.machine.folder, self.reports, self.exe, list(previous),
                                 lambda text: None, {'use_cover': False, **options}, self.result)
        with patch('retrorecomp.amiga_chips_game.refusal', return_value=refusal):
            made.resolve_settings()
        self.assertNotIn(UNCHOSEN, made.settings, 'no conversion sees it')
        return made


class KeptTests(BatchCase):
    """What the batch converts a game with: its own core when there is a game already, unless the player chose one."""

    def test_a_game_never_made_takes_the_default(self):
        made = self.conversion(run_options({}), exe=False)
        self.assertEqual((made.core.id, made.settings['amiga_core'], made.other_core), ('chips', 'chips', True))

    def test_a_game_already_made_keeps_its_core(self):
        for report, core in (({}, 'vamiga'), ({'version': '1.15.6'}, 'vamiga'), ({'core': 'vamiga'}, 'vamiga'), ({'core': 'chips'}, 'chips'),
                             (None, 'vamiga')):
            with self.subTest(report=report):
                self.assertEqual(self.conversion(run_options({}), report).core.id, core)
        # its request is the one of before the cores, so that it is found up to date
        self.assertEqual(self.conversion(run_options({}), {}).parts['request'], self.conversion({}, {}).parts['request'])
        self.assertEqual(self.conversion(run_options({}), {'version': '1.15.6'}, exe=False).core.id, 'vamiga', 'its report and saves are there')

    def test_a_game_whose_report_is_lost_is_read(self):
        record = {'simulation_identity': {'options': {'amiga_core': 'chips'}}}
        with patch('retrorecomp.compiled_games.trailer_record', return_value=record):
            self.assertEqual(self.conversion(run_options({}), None).core.id, 'chips')
        elsewhere = self.machine.folder / 'Game by another name.exe'
        elsewhere.write_bytes(b'MZ')
        self.assertEqual(self.conversion(run_options({}), None, exe=False, previous=[elsewhere]).core.id, 'vamiga')

    def test_a_core_that_is_gone_gives_way_to_the_default(self):
        self.assertEqual(self.conversion(run_options({}), {'core': 'gone'}).core.id, 'chips')

    def test_a_chosen_core_wins(self):
        self.assertEqual(self.conversion(run_options({'amiga_core': 'chips'}), {'core': 'vamiga'}).core.id, 'chips')
        self.assertEqual(self.conversion(run_options({'amiga_core': 'vamiga'}), {'core': 'chips'}).core.id, 'vamiga')

    def test_a_game_the_default_cannot_run(self):
        made = self.conversion(run_options({}), exe=False, refusal='needs a Kickstart')
        self.assertEqual(made.core.id, 'vamiga')
        self.assertIn('needs a Kickstart', made.core_instead)
        # made again: what its report said stays, and one that never said it does not begin to
        self.assertEqual(self.conversion(run_options({}), {'core': 'vamiga', 'core_instead': 'why'}, refusal='needs a Kickstart').core_instead, 'why')
        self.assertEqual(self.conversion(run_options({}), {'version': '1.15.6'}, refusal='needs a Kickstart').core_instead, '')

    def test_a_failure_with_shared_paths_is_tried_again_without_them_by_the_core_that_reads_them(self):
        from dataclasses import replace
        apart = replace(machine_cores.AMIGA[1], imported=False)
        with patch.dict(machine_cores.CORES, {'amiga': (machine_cores.AMIGA[0], apart)}):
            for report, own_paths_only in ((None, True), ({'version': '1.15.6'}, False)):
                self.conversion(run_options({}), report, exe=report is not None)
                self.assertEqual(self.result.get('_own_paths_only', False), own_paths_only)


class SharedPathsTests(BatchCase):
    """A core that reads the paths other players shared is told what the batch received."""

    def test_what_the_batch_received_reaches_it(self):
        given = {'shared_paths': {f'amiga:{self.machine_identity()}': {'level': 'thorough', 'records': 2}}}
        for core in ('chips', 'vamiga'):
            made = self.conversion({'amiga_core': core, **given}, exe=False)
            self.assertEqual(made.shared, {'level': 'thorough', 'records': 2})
        from dataclasses import replace
        with patch.dict(machine_cores.CORES, {'amiga': (machine_cores.AMIGA[0], replace(machine_cores.AMIGA[1], imported=False))}):
            self.assertIsNone(self.conversion({'amiga_core': 'chips', **given}, exe=False).shared)

    def machine_identity(self):
        import hashlib
        return hashlib.sha256(self.source.read_bytes()).hexdigest()


class RepackedTests(unittest.TestCase):
    """The same game in another archive is not made a second time beside the first, whichever core the first has."""

    def setUp(self):
        self.machine = Machine(self)
        self.first = self.machine.write('first/Game.lha', archive())
        self.again = self.machine.write('again/Game.lha', archive('Game AV'))

    def found(self, options):
        from retrorecomp import amiga
        from retrorecomp.same_game import same_game_export
        from retrorecomp.systems import get_profile
        with patch('retrorecomp.amiga_chips_game.refusal', return_value=''):
            found = same_game_export(get_profile('amiga'), amiga.read_input(self.again), self.machine.folder, self.machine.reports(), options)
        return found.name if found else None

    def test_either_core_s_copy_is_the_game_when_nothing_is_chosen(self):
        self.machine.converted(self.first)
        self.assertEqual(self.found(run_options({})), 'Game.exe')
        self.assertIsNone(self.found(run_options({'amiga_core': 'chips'})), 'a chosen core makes its own')
        self.machine.converted(self.first, 'Game Chips.exe', core='chips')
        self.assertEqual(self.found(run_options({})), 'Game Chips.exe', 'the default first')

    def test_the_copy_of_the_default_alone(self):
        self.machine.converted(self.first, 'Game Chips.exe', core='chips')
        self.assertEqual(self.found(run_options({})), 'Game Chips.exe')
        self.assertIsNone(self.found(run_options({'amiga_core': 'vamiga'})))


if __name__ == '__main__':
    unittest.main()
