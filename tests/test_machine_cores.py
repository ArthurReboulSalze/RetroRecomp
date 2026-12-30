"""Selectable cores per machine (retrorecomp/machine_cores.py, 1.15.2), proved on a machine of the tests' own.

A machine may declare several cores: the first, its primary one, is the whole machine for the stamps, the request and the
simulation identity (declaring cores moves none of its games); every other core is a stamp unit 'machine/<core>' with
stamps, a request, knowledge and an identity of its own. These tests register a dummy machine, give it cores, and check
that work on a core in development (its files, its upstreams, a third core) moves no stamp of the primary core nor of any
other machine; then the request, the option, the report, the identity and the multiplayer recipe on a real machine whose
cores are patched in. No ROM, no window, no sound.
"""
import importlib
import json
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from retrorecomp import compilation_inputs as inputs
from retrorecomp import machine_cores, stamp_inputs, stamp_units
from retrorecomp.machine_cores import Core
from retrorecomp.systems import Cpu, SystemProfile, registry

DUMMY = 'dummycore'
# A file that is in no machine's stamps, standing for core B's own model: only its name and digest are read.
CORE_B_FILE = 'docs/NEW_MACHINE.md'
TWO = (Core('alpha', 'Alpha'), Core('beta', 'Beta', status='experimental', upstreams=('beta-upstream',)))


class Dummy(SystemProfile):
    id = DUMMY
    name = 'Dummy'
    extensions = ('.dummycore',)
    export_folder = 'Dummy'
    video_modes = ('ntsc',)
    status = 'experimental'
    cpus = (Cpu('z80', 'main', 'instructions'),)

    def read_rom(self, path):
        raise NotImplementedError

    def default_video_mode(self, path):
        return 'ntsc'

    def convert(self, path, **options):
        raise NotImplementedError


def all_stamps(systems) -> dict:
    """{'machine' or 'machine/unit': role stamps} of these machines, each unit of each."""
    return {f'{system}/{unit}' if unit else system: inputs.role_stamps(system, unit)
            for system in sorted(systems) for unit in (inputs.stamp_units(system) or ('',))}


class StampTests(unittest.TestCase):
    """A core in development moves no stamp of the primary core, nor of any other machine."""

    @classmethod
    def setUpClass(cls):
        registry.register(Dummy())
        cls.fresh = importlib.reload(stamp_inputs)
        cls.patches = [patch.object(inputs, 'INPUTS', {**cls.fresh.INPUTS}),
                       patch.object(inputs, 'SYSTEMS', inputs.SYSTEMS | {DUMMY})]
        for item in cls.patches:
            item.start()

    @classmethod
    def tearDownClass(cls):
        for item in reversed(cls.patches):
            item.stop()
        registry.unregister(DUMMY)
        importlib.reload(stamp_inputs)

    def test_only_seven_machines_have_cores(self):
        self.assertEqual(set(machine_cores.CORES), {'sms', 'gg', 'psx', 'amiga', 'a1200', 'cd32', 'cdtv'})
        for system in sorted(inputs.SYSTEMS - {DUMMY, 'sms', 'gg', 'psx', 'amiga', 'a1200', 'cd32', 'cdtv'}):
            self.assertNotIn('', stamp_units.units(system), system)
        self.assertEqual(stamp_units.units('sms'), ('', 'functions'))
        self.assertEqual(stamp_units.units('psx'), ('', 'psxrecomp'))
        for system in ('amiga', 'a1200', 'cd32', 'cdtv'):
            self.assertEqual(stamp_units.units(system), ('', 'chips'))
        # RR-Chips is the Amigas' default and the CD32's and the CDTV's second choice.
        self.assertEqual([machine_cores.default(system).id for system in ('amiga', 'a1200', 'cd32', 'cdtv')], ['chips', 'chips', 'vamiga', 'vamiga'])

    def test_the_playstation_s_core_in_development_moves_none_of_its_games(self):
        # PSXRecomp (22 December 2026): declaring it, its modules and its upstream leave Beetle PSX's stamps and identity as they were.
        now = {unit: inputs.role_stamps('psx', unit) for unit in ('', 'psxrecomp')}
        with patch.dict(machine_cores.CORES, clear=True):
            self.assertEqual(now[''], inputs.role_stamps('psx'))
        self.assertNotEqual(now['psxrecomp']['game'], now['']['game'])
        self.assertEqual(set(machine_cores.foreign_upstreams('psx')), {'psxrecomp'})

    def test_the_amiga_s_core_in_development_moves_none_of_its_games(self):
        for system in ('amiga', 'a1200'):
            with self.subTest(system):
                now = {unit: inputs.role_stamps(system, unit) for unit in ('', 'chips')}
                with patch.dict(machine_cores.CORES, clear=True):
                    self.assertEqual(now[''], inputs.role_stamps(system))
                self.assertNotEqual(now['chips']['game'], now['']['game'])
                self.assertEqual(set(machine_cores.foreign_upstreams(system)), set())

    def test_the_banked_core_is_the_machine_as_it_was(self):
        for system in ('sms', 'gg'):
            with self.subTest(system):
                now = {unit: inputs.role_stamps(system, unit) for unit in ('', 'functions')}
                with patch.dict(machine_cores.CORES, clear=True):
                    before = inputs.role_stamps(system)
                self.assertEqual(now[''], before)
                self.assertNotEqual(now['functions']['game'], before['game'])

    def test_declaring_cores_moves_nothing_and_core_b_has_a_stamp_of_its_own(self):
        others = sorted(inputs.SYSTEMS - {DUMMY})
        before, alone = all_stamps(others), inputs.role_stamps(DUMMY)
        with patch.dict(machine_cores.CORES, {DUMMY: TWO}), \
                patch.dict(inputs.INPUTS, {(stamp_inputs.unit_owner(DUMMY, 'beta'),): (CORE_B_FILE,)}):
            self.assertEqual(stamp_units.units(DUMMY), ('', 'beta'))
            self.assertEqual(inputs.role_stamps(DUMMY, ''), alone)            # the primary core is the whole machine, as before
            self.assertEqual(inputs.role_stamps(DUMMY), alone)
            self.assertNotIn(CORE_B_FILE, inputs.manifest_names(DUMMY))
            self.assertIn(CORE_B_FILE, inputs.manifest_names(DUMMY, 'beta'))
            beta = inputs.role_stamps(DUMMY, 'beta')
            self.assertNotEqual(beta['game'], alone['game'])
            self.assertEqual(all_stamps(others), before)
            with self.assertRaises(ValueError):
                inputs.role_stamps(DUMMY, 'gamma')                       # a core it does not declare has no stamp

    def test_an_edit_of_core_b_s_file_moves_core_b_only(self):
        with patch.dict(machine_cores.CORES, {DUMMY: TWO}), \
                patch.dict(inputs.INPUTS, {(stamp_inputs.unit_owner(DUMMY, 'beta'),): (CORE_B_FILE,)}):
            before = all_stamps(inputs.SYSTEMS)
            real = inputs._file_digest

            def edited(path, *rest):
                return 'edited' if Path(path).as_posix().endswith(CORE_B_FILE) else real(path, *rest)
            with patch.object(inputs, '_file_digest', edited):
                after = all_stamps(inputs.SYSTEMS)
        self.assertEqual({key for key in before if before[key] != after[key]}, {f'{DUMMY}/beta'})

    def test_adding_a_third_core_moves_neither_the_primary_nor_core_b(self):
        owned = {(stamp_inputs.unit_owner(DUMMY, 'beta'),): (CORE_B_FILE,)}
        with patch.dict(machine_cores.CORES, {DUMMY: TWO}), patch.dict(inputs.INPUTS, owned):
            before = all_stamps(inputs.SYSTEMS)
        with patch.dict(machine_cores.CORES, {DUMMY: TWO + (Core('gamma', 'Gamma', status='experimental'),)}), \
                patch.dict(inputs.INPUTS, {**owned, (stamp_inputs.unit_owner(DUMMY, 'gamma'),): ('docs/ARCHITECTURE.md',)}):
            after = all_stamps(inputs.SYSTEMS)
        self.assertEqual({key: after[key] for key in before}, before)
        self.assertIn(f'{DUMMY}/gamma', after)

    def test_a_file_the_machine_owns_moves_every_core(self):
        with patch.dict(machine_cores.CORES, {DUMMY: TWO}), \
                patch.dict(inputs.INPUTS, {(stamp_inputs.unit_owner(DUMMY, 'beta'),): (CORE_B_FILE,),
                                           (DUMMY,): ('docs/ARCHITECTURE.md',)}):
            before = all_stamps(inputs.SYSTEMS)
            real = inputs._file_digest
            with patch.object(inputs, '_file_digest', lambda path, *rest: 'edited' if Path(path).as_posix().endswith(
                    'docs/ARCHITECTURE.md') else real(path, *rest)):
                after = all_stamps(inputs.SYSTEMS)
        self.assertEqual({key for key in before if before[key] != after[key]}, {DUMMY, f'{DUMMY}/beta'})

    def test_the_compatibility_keys_name_the_primary_by_the_machine(self):
        from retrorecomp import compatibility
        with patch.dict(machine_cores.CORES, {DUMMY: TWO}):
            self.assertEqual(compatibility.stamp_keys(DUMMY), [DUMMY, f'{DUMMY}/beta'])
        self.assertEqual(compatibility.stamp_keys(DUMMY), [DUMMY])


class ChoiceTests(unittest.TestCase):
    """The request names a core only when it is not the primary one; every other machine's choice is dropped."""

    def test_the_primary_core_leaves_the_request_as_it_was(self):
        with patch.dict(machine_cores.CORES, {'gb': TWO, 'nes': TWO}):
            settings = {'gb_core': 'alpha', 'nes_core': 'beta', 'passes': 3}
            self.assertEqual(machine_cores.resolve('gb', settings).id, 'alpha')
            self.assertEqual(settings, {'passes': 3})
            settings = {'gb_core': 'beta', 'nes_core': 'beta'}
            self.assertEqual(machine_cores.resolve('gb', settings).id, 'beta')
            self.assertEqual(settings, {'gb_core': 'beta'})
            settings = {'nes_core': 'beta'}
            self.assertIsNone(machine_cores.resolve('md', settings))      # a machine of one core drops the others' choices too
            self.assertEqual(settings, {})
            with self.assertRaises(ValueError):
                machine_cores.resolve('gb', {'gb_core': 'nothing'})

    def test_a_developer_only_core_is_offered_only_where_its_files_are(self):
        hidden = (Core('alpha', 'Alpha'), Core('beta', 'Beta', status='experimental', developer_only=True,
                                                available='retrorecomp.machine_cores:option_names'))
        with patch.dict(machine_cores.CORES, {'gb': hidden}):
            # option_names() is not empty here: the check says « available »
            self.assertEqual([core.id for core in machine_cores.offered('gb')], ['alpha', 'beta'])
        absent = (hidden[0], Core('beta', 'Beta', status='experimental', developer_only=True))
        with patch.dict(machine_cores.CORES, {'gb': absent}):
            self.assertEqual([core.id for core in machine_cores.offered('gb')], ['alpha'])
            from retrorecomp.systems import get_profile
            self.assertIsNone(machine_cores.option_key(get_profile('gb')))
            with self.assertRaises(ValueError):
                machine_cores.chosen('gb', {'gb_core': 'beta'})

    def test_the_option_page_and_the_command_line_list_the_choice(self):
        from retrorecomp.paths import console_options
        from retrorecomp.systems import get_profile
        self.assertNotIn('gb_core', {key.name for _, key in console_options('choice')})
        with patch.dict(machine_cores.CORES, {'gb': TWO}):
            key = machine_cores.option_key(get_profile('gb'))
            self.assertEqual((key.name, key.kind, key.choices, key.default, key.changes_run, key.label),
                             ('gb_core', 'choice', ('automatic', 'alpha', 'beta'), None, True, 'option_core'))
            self.assertIn(('gb', 'gb_core'), {(profile.id, key.name) for profile, key in console_options('choice')})
            from retrorecomp.ui_bridge_options import OptionsServices
            page = OptionsServices.machine_page(SimpleNamespace(tr=lambda key, **_: key.upper(), language='en'), get_profile('gb'), {}, ())
            entry = next(entry for entry in page['options'] if entry['name'] == 'gb_core')
            self.assertEqual(entry['choices'], [{'value': 'automatic', 'key': None, 'text': 'OPTION_CORE_AUTOMATIC · OPTION_CORE_RECOMMENDED'},
                                                {'value': 'alpha', 'key': None, 'text': 'Alpha'},
                                                {'value': 'beta', 'key': None, 'text': 'Beta · OPTION_CORE_EXPERIMENTAL'}])
            self.assertTrue(entry['label_key'])

    def test_the_master_system_s_cores_by_arthur_s_names(self):
        self.assertEqual([(core.label, core.status) for core in machine_cores.cores('sms')],
                         [('RR-Banked', 'supported'), ('Functions (smsggrecomp, mstan)', 'experimental')])


class RequestTests(unittest.TestCase):
    """A core in development has its own request, unit and knowledge part; the primary core's is today's."""

    def parts(self, options, system='gb', resolve=True):
        from retrorecomp import freshness
        item = SimpleNamespace(system=system, path=Path('game.bin'), sha256='e' * 64, title='Game', cover=None)
        settings = {'use_cover': False, 'passes': 3, 'frames': 1200, **options}
        if resolve:
            machine_cores.resolve(system, settings)
        return freshness.request_parts(item, settings)

    def test_banked_games_keep_their_request_and_functions_games_move_once(self):
        for system in ('sms', 'gg'):
            with self.subTest(system):
                with patch.dict(machine_cores.CORES, clear=True):     # before the cores: the request as the batch gave it
                    before = {backend: self.parts({'backend': backend} if backend else {}, system, resolve=False)
                              for backend in ('', 'banked', 'functions')}
                self.assertEqual(self.parts({}, system), before[''])
                self.assertEqual(self.parts({'backend': 'banked'}, system), before['banked'])
                self.assertEqual(self.parts({'backend': 'functions', f'{system}_core': 'banked'}, system), before['banked'])
                functions = self.parts({'backend': 'functions'}, system)
                self.assertNotEqual(functions['game'], before['functions']['game'])
                self.assertEqual(self.parts({f'{system}_core': 'functions'}, system), functions)
                self.assertEqual(self.parts({'backend': 'banked', f'{system}_core': 'functions'}, system), functions)

    def test_backend_is_in_no_other_machine_s_request(self):
        # 1.15.2: only the Master System and the Game Gear read `backend` (a mode of their build); every other machine's request
        # is the same with or without it, whatever its value.
        for system in ('md', 'nes', 'gb', 'snes', 'msx', 'psx'):
            with self.subTest(system):
                plain = self.parts({}, system)
                for backend in ('banked', 'functions'):
                    self.assertEqual(self.parts({'backend': backend}, system), plain)
                settings = {'backend': 'functions'}
                machine_cores.resolve(system, settings)
                self.assertEqual(settings, {})
        for system in ('sms', 'gg'):
            with self.subTest(system):
                self.assertNotEqual(self.parts({'backend': 'functions'}, system)['game'], self.parts({}, system)['game'])

    def test_the_former_switch_still_chooses_the_engine(self):
        settings = {'backend': 'functions', 'gg_core': 'banked'}
        self.assertEqual(machine_cores.resolve('sms', settings).id, 'functions')
        self.assertEqual(settings, {'backend': 'functions', 'sms_core': 'functions'})
        settings = {'sms_core': 'banked', 'backend': 'functions'}
        self.assertEqual(machine_cores.resolve('sms', settings).id, 'banked')
        self.assertEqual(settings, {'backend': 'banked'})
        settings = {}
        machine_cores.resolve('gg', settings)
        self.assertEqual(settings, {})                    # the converter's default (banked), as before

    def test_requests(self):
        today = self.parts({})
        owned = {(stamp_inputs.unit_owner('gb', 'beta'),): (CORE_B_FILE,)}
        with patch.dict(machine_cores.CORES, {'gb': TWO}), patch.dict(inputs.INPUTS, owned):
            self.assertEqual(self.parts({}), today)
            self.assertEqual(self.parts({'gb_core': 'alpha'}), today)
            beta = self.parts({'gb_core': 'beta'})
            self.assertNotEqual(beta['game'], today['game'])     # its own unit (host and build stamps are the unit's too)
            self.assertNotEqual(beta['request'], today['request'])


class OtherMachinesTests(unittest.TestCase):
    """Choosing « Functions » for the Master System changes nothing for any other machine: a Mega Drive, a NES, and a Game Gear
    left on RR-Banked keep their request, stamps and identity byte for byte (the lead's check, 15 December 2026). The batch
    resolves the core on its own copy of the run's options (`settings = dict(options)`), never in the saved preferences."""

    def item(self, system):
        return SimpleNamespace(system=system, path=Path('game.bin'), sha256='e' * 64, title='Game', cover=None)

    def outcome(self, system, preferences):
        from retrorecomp import freshness, simulation_identity as identity
        from retrorecomp.systems import drop_foreign_options, get_profile
        settings = dict(preferences)                    # what the batch does for each game
        drop_foreign_options(system, settings)
        machine_cores.resolve(system, settings)
        unit = machine_cores.unit(system, settings)
        return (freshness.request_parts(self.item(system), settings), inputs.role_stamps(system, unit),
                identity.run_options(get_profile(system), settings), identity.engine_pins(system, unit))

    def test_the_master_system_s_choice_moves_no_other_machine(self):
        run = {'use_cover': False, 'passes': 3, 'frames': 1200, 'backend': 'banked'}
        before = {system: self.outcome(system, run) for system in ('md', 'nes', 'gg')}
        chosen = {**run, 'sms_core': 'functions'}
        after = {system: self.outcome(system, chosen) for system in ('md', 'nes', 'gg')}
        self.assertEqual(after, before)
        self.assertEqual(chosen, {**run, 'sms_core': 'functions'})                  # the preferences are left as they were
        self.assertNotEqual(self.outcome('sms', chosen)[0], self.outcome('sms', run)[0])


class BatchTests(unittest.TestCase):
    """A non-primary core goes through the batch: the converter gets its mode by `backend`, never the core preference (the
    review of 15 December 2026: a `sms_core` keyword reached core.convert, which takes none), and the report names it."""

    def setUp(self):
        import tempfile
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        packer = patch('retrorecomp.publishing.compact_executable')
        packer.start()
        self.addCleanup(packer.stop)
        self.root = Path(self.temp.name).resolve()

    def convert(self, **options):
        import inspect, json
        from retrorecomp import core
        from retrorecomp.batch import convert_batch, identify
        path = self.root / 'Game (Europe).sms'
        path.write_bytes(bytes([7]) * 8192)
        seen = []

        def compiler(rom, **arguments):
            inspect.signature(core.convert).bind(rom, **arguments)       # what core.convert really takes, nothing more
            seen.append(arguments)
            output = arguments['output']
            output.mkdir(parents=True, exist_ok=True)
            import os
            exe = output / ('Game.exe' if os.name == 'nt' else 'Game')
            exe.write_bytes(rom.read_bytes())
            (output / 'conversion-report.json').write_text(json.dumps({
                'executable': exe.name, 'rom': {'name': rom.name}, 'backend': arguments.get('backend', 'banked'),
                'video_model': {'standard': 'pal'}, 'final_checks': [{'interpreter_percent': 0}],
                'reference_vdp_trace_match': True}))
            return exe
        with patch('retrorecomp.systems.master_system.MasterSystemProfile.convert', side_effect=compiler):
            record = convert_batch([identify(path)], self.root / 'Games', emit=lambda text: None, force=True, **options)
        game = record['games'][0]
        self.assertEqual(record['succeeded'], 1, game.get('message'))
        self.published = Path(game['executable']), Path(game['report'])
        return seen[0], json.loads(Path(game['report']).read_text(encoding='utf-8'))

    def test_the_recording_choice_of_a_1_15_1_game_follows_it_to_its_core(self):
        import hashlib
        self.convert(backend='banked')
        exe, report = self.published
        report.write_text(json.dumps({'backend': 'functions', 'executable': exe.name}), encoding='utf-8')   # what 1.15.1 left
        key = 'sms.' + hashlib.sha256(bytes([7]) * 8192).hexdigest()
        ini = exe.parent / 'datas/Retro-Recomp.ini'
        ini.parent.mkdir(parents=True, exist_ok=True)
        with ini.open('ab') as stream:
            stream.write(f'\r\n[FallbackRecording]\r\n{key}=0\r\n'.encode('ascii'))
        self.convert(backend='functions')
        self.assertIn(f'{key}.functions=0', ini.read_bytes().decode('utf-8', 'replace').replace(' ', ''))

    def test_the_functions_core_converts_through_the_batch(self):
        for options in ({'sms_core': 'functions', 'backend': 'banked'}, {'backend': 'functions'}):
            with self.subTest(options):
                arguments, report = self.convert(**options)
                self.assertNotIn('sms_core', arguments)
                self.assertEqual(arguments['backend'], 'functions')
                self.assertEqual(report['core'], 'functions')

    def test_no_path_gives_a_converter_a_core_keyword(self):
        """The queue, a reconversion from Compiled Games and the command line all keep the core choice in the request and
        all reach the converter without it; a machine without cores drops every machine's choice."""
        import argparse
        import RetroRecomp
        from retrorecomp import ui_bridge
        from retrorecomp.gui_common import run_options
        from retrorecomp.reconvert_run import reconvert_options
        saved = {'sms_core': 'functions', 'gg_core': 'banked', 'backend': 'banked'}
        preferences = ui_bridge.conversion_preferences(saved)
        parser = argparse.ArgumentParser()
        RetroRecomp.add_machine_options(parser)
        with patch('RetroRecomp.load_preferences', return_value=saved):
            command_line = {**RetroRecomp.machine_keywords(parser.parse_args([])), 'backend': 'banked'}
        paths = {'queue': run_options(preferences), 'reconversion': reconvert_options(preferences)[0], 'command line': command_line}
        for name, options in paths.items():
            with self.subTest(name):
                self.assertEqual(options.get('sms_core'), 'functions', 'the request names the core')
                options = {key: value for key, value in options.items() if key not in ('force', 'overwrite', 'emit')}
                arguments, report = self.convert(**options)
                self.assertFalse(machine_cores.option_names() & set(arguments), arguments)
                self.assertEqual((arguments['backend'], report['core']), ('functions', 'functions'))
                settings = dict(options)
                self.assertIsNone(machine_cores.resolve('ng', settings))
                self.assertFalse(machine_cores.option_names() & set(settings))

    def test_the_banked_core_keeps_its_arguments(self):
        arguments, report = self.convert(backend='banked', sms_core='banked')
        self.assertEqual(arguments['backend'], 'banked')
        self.assertEqual(report['core'], 'banked')


def takes_none(system, path, variant):
    return 'needs a disk drive' if Path(path).name.startswith('Game') else ''


class CoreInsteadTests(BatchTests):
    """A game the chosen core cannot run is the primary core's: told before it is converted, and the same request as without the choice."""
    SECOND = replace(machine_cores.SEGA8[1], refusal=f'{__name__}:takes_none')

    def setUp(self):
        super().setUp()
        cores = patch.dict(machine_cores.CORES, {'sms': (machine_cores.SEGA8[0], self.SECOND)})
        cores.start()
        self.addCleanup(cores.stop)

    def test_the_functions_core_converts_through_the_batch(self):
        arguments, report = self.convert(sms_core='functions', backend='banked')
        self.assertEqual((arguments['backend'], report['core']), ('banked', 'banked'))
        self.assertIn('it needs a disk drive. It is converted with RR-Banked', report['core_instead'])
        plain, usual = self.convert(backend='banked')
        self.assertNotIn('core_instead', usual)
        self.assertEqual(report['export_receipt']['request'] if 'export_receipt' in report else None,
                         usual['export_receipt']['request'] if 'export_receipt' in usual else None)

    def test_its_request_is_the_primary_s_and_another_game_keeps_the_choice(self):
        chosen, usual = {'sms_core': 'functions', 'backend': 'banked'}, {'backend': 'banked'}
        core, reason = machine_cores.for_game('sms', chosen, 'Game.sms')
        self.assertEqual(core, machine_cores.primary('sms'))
        self.assertTrue(reason.startswith('Functions (smsggrecomp, mstan) cannot run this game: it needs a disk drive.'), reason)
        self.assertEqual(machine_cores.for_game('sms', usual, 'Game.sms'), (core, ''))
        self.assertEqual(chosen, usual)
        kept = {'sms_core': 'functions', 'backend': 'banked'}
        self.assertEqual(machine_cores.for_game('sms', kept, 'Other.sms'), (self.SECOND, ''))
        self.assertEqual(kept, {'sms_core': 'functions', 'backend': 'functions'})

    test_the_recording_choice_of_a_1_15_1_game_follows_it_to_its_core = None
    test_no_path_gives_a_converter_a_core_keyword = None
    test_the_banked_core_keeps_its_arguments = None


class CommandLineTests(unittest.TestCase):
    """An explicit --backend, or --sms-core, wins over the core saved in Options."""

    def keywords(self, argv, saved):
        import argparse
        import RetroRecomp
        parser = argparse.ArgumentParser()
        RetroRecomp.add_machine_options(parser)
        parser.add_argument('--backend', choices=('functions', 'banked'), default=None)
        args = parser.parse_args(argv)
        with patch('RetroRecomp.load_preferences', return_value=saved):
            return RetroRecomp.machine_keywords(args), args

    def test_explicit_choices_win(self):
        saved = {'sms_core': 'banked', 'gg_core': 'banked'}
        machine, args = self.keywords(['--backend', 'functions'], saved)
        for system in ('sms', 'gg'):
            self.assertEqual(machine_cores.chosen(system, {**machine, 'backend': args.backend}).id, 'functions')
        machine, args = self.keywords(['--backend', 'functions', '--sms-core', 'banked'], saved)
        self.assertEqual(machine_cores.chosen('sms', {**machine, 'backend': args.backend}).id, 'banked')
        machine, args = self.keywords([], {'sms_core': 'functions'})
        self.assertEqual(machine_cores.chosen('sms', {**machine, 'backend': args.backend or 'banked'}).id, 'functions')
        self.assertEqual(machine_cores.chosen('gg', {**machine, 'backend': args.backend or 'banked'}).id, 'banked')


def command_line(argv, saved=None, systems=('sms',)):
    """`convert` or `batch` as typed, through RetroRecomp.main with the conversion replaced: (exit code, stderr, the keywords
    convert_batch got or None)."""
    from tests.test_cli import run
    got = []
    items = [SimpleNamespace(system=system, error='', title=system, cover=None, sha256='', path=None) for system in systems]

    def batch(found, output, **options):
        got.append(options)
        return {'games': [], 'failed': 0, 'succeeded': 0, 'requested': 0, 'current': 0, 'existing': 0, 'pending': 0}
    with patch('RetroRecomp.load_preferences', return_value=dict(saved or {})), \
            patch('RetroRecomp.identify_all', return_value=items), patch('RetroRecomp.convert_batch', side_effect=batch), \
            patch('RetroRecomp.conversion_counts.after_run'), patch('retrorecomp.shared_batch.prepare', return_value={
                'base': None, 'summary': None, 'error': None, 'paths': {}}), \
            patch('retrorecomp.shared_batch.start_source'), patch('retrorecomp.shared_batch.stop_source'), \
            patch('retrorecomp.shared_batch.forget_rejected'), patch('RetroRecomp.save_game_language'), \
            patch('retrorecomp.updater.use_installed_tools'):
        code, _, err = run(*argv)
    return code, err, got[0] if got else None


class EveryCoreOnTheCommandLineTests(unittest.TestCase):
    """Every declared core of every machine is reached from the command line through machine_cores alone, so that a core added
    later shows up with no other edit (Arthur, 16 December 2026)."""

    def taken(self, system, argv, saved=None):
        code, err, options = command_line(argv, saved, (system,))
        self.assertEqual(code, 0, err)
        return machine_cores.resolve(system, dict(options)).id

    def reach_every_core(self):
        from retrorecomp import cli_commands, netplay_recipe, simulation_identity
        from retrorecomp.compiled_games import Game
        from retrorecomp.systems import get_profile
        from tests.test_cli import run
        import json, tempfile
        helps = {command: ' '.join(run(command, '--help')[1].split()) for command in ('convert', 'batch')}
        reached = []
        for system in machine_cores.CORES:
            offered = machine_cores.offered(system)
            if len(offered) < 2:
                continue
            profile = get_profile(system)
            for command in ('convert', 'batch'):
                self.assertIn('--%s-core {%s}' % (system, ','.join(['automatic', *(core.id for core in offered)])), helps[command])
                self.assertEqual(self.taken(system, [command, 'game']), machine_cores.default(system).id, 'nothing chosen: the default')
            for core in offered:
                with self.subTest(system=system, core=core.id):
                    reached.append(f'{system}/{core.id}')
                    other = next(item for item in offered if item != core)
                    for command in ('convert', 'batch'):
                        self.assertIn(f'{core.id} ({core.label}', helps[command])
                        self.assertEqual(self.taken(system, [command, 'game'], {f'{system}_core': core.id}), core.id)
                        for flag in ('--core', f'--{system}-core'):
                            for name in (core.id, core.label):
                                argv = [command, 'game', flag, name]
                                self.assertEqual(self.taken(system, argv, {f'{system}_core': other.id}), core.id, argv)
                            self.assertEqual(self.taken(system, [command, 'game', flag, 'automatic'], {f'{system}_core': core.id}),
                                             machine_cores.default(system).id, 'whatever Options say')
                    with tempfile.TemporaryDirectory() as folder:
                        report = Path(folder) / 'conversion-report.json'
                        report.write_text(json.dumps({'core': core.id}), encoding='utf-8')
                        row = cli_commands.game_row(Game(str(Path(folder) / 'Game.exe'), system, 'a' * 64, 'Game',
                                                         report=str(report)))
                        self.assertEqual((row['core'], row['core_name']), (core.id, core.label))
                    host = simulation_identity.run_options(profile, {f'{system}_core': core.id})
                    guest = netplay_recipe.job_keywords(
                        {'system': system, 'options': netplay_recipe._options(profile, host)}, {f'{system}_core': other.id})
                    self.assertEqual(machine_cores.resolve(system, guest).id, core.id)
        return reached

    def test_every_declared_core(self):
        self.assertIn('sms/functions', self.reach_every_core())

    def test_a_core_registered_later_is_reached_with_no_other_edit(self):
        third = Core('third', 'RR-Third', status='experimental')
        pair = (Core('one', 'RR-One'), Core('two', 'RR-Two', status='experimental'))
        with patch.dict(machine_cores.CORES, {'sms': machine_cores.SEGA8 + (third,), 'nes': pair}):
            reached = self.reach_every_core()
            for core in ('sms/third', 'nes/one', 'nes/two', 'gg/functions'):
                self.assertIn(core, reached)
            code, err, options = command_line(['convert', 'game', '--core', 'RR-Third'], systems=('gg',))
            self.assertEqual((code, options), (2, None), err)          # the Game Gear did not get that core


class OneRuleTests(unittest.TestCase):
    """The core of a player who never chose one comes from one function, for the window and the command line."""

    def test_no_other_module_computes_it(self):
        root = Path(__file__).resolve().parents[1]
        users = sorted(path.relative_to(root).as_posix() for path in [root / 'RetroRecomp.py', *(root / 'retrorecomp').rglob('*.py')]
                       if 'extended_default' in path.read_text(encoding='utf-8'))
        self.assertEqual(users, ['retrorecomp/i18n.py', 'retrorecomp/machine_cores.py'],
                         'call machine_cores.former_backend(saved) instead')

    def test_no_other_module_compares_against_a_core_or_mode_name(self):
        """A core's id or its mode (`Core.backend`) typed in a comparison elsewhere is a second place that knows the cores:
        use machine_cores (core_of_report, primary, BANKED_MODE, FUNCTIONS_MODE, by_backend)."""
        import ast
        root = Path(__file__).resolve().parents[1]
        declared = [core for cores in machine_cores.CORES.values() for core in cores]
        names = {core.id for core in declared} | {core.backend for core in declared if core.backend}
        found = []
        for path in [root / 'RetroRecomp.py', *(root / 'retrorecomp').rglob('*.py')]:
            if path.name == 'machine_cores.py':
                continue
            for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
                if isinstance(node, ast.Compare):
                    parts = [node.left, *node.comparators]
                elif isinstance(node, ast.MatchValue):
                    parts = [node.value]
                else:
                    continue
                for part in [item for part in parts
                             for item in (part.elts if isinstance(part, (ast.Tuple, ast.List, ast.Set)) else [part])]:
                    if isinstance(part, ast.Constant) and part.value in names:
                        found.append(f'{path.relative_to(root).as_posix()}:{node.lineno} {part.value!r}')
        self.assertEqual(found, [])


class RemovedCoreTests(unittest.TestCase):
    """An export built with a core this version no longer declares is of an unknown core, never judged as the primary's."""

    def test_the_verdicts(self):
        import json, tempfile
        from retrorecomp import compatibility
        from retrorecomp.compiled_games import Game, refresh
        from retrorecomp.platforms import target_id
        stamps = ('a' * 64, 'b' * 64, 'c' * 64)
        table = {'1.15.1': {'sms': {**dict(zip(compatibility.ROLES, stamps)), 'rows': 'r'}}}
        judge = lambda unit: compatibility.compatible_version('1.15.1', 'sms', table, lambda key: stamps, running='1.15.2',
                                                              rows=lambda system: 'r', unit=unit)
        self.assertEqual(judge(''), '1.15.2')                    # the primary's export: compatible
        self.assertEqual(judge(compatibility.UNKNOWN_CORE), '')  # whatever the stamps say
        for content in ({'core': 'gone'}, {'backend': 'gone'}):
            with self.subTest(content), tempfile.TemporaryDirectory() as folder:
                root = Path(folder).resolve()
                exe, report = root / 'Game.exe', root / 'conversion-report.json'
                exe.write_bytes(b'MZ')
                report.write_text(json.dumps({**content, 'rom': {'sha256': 'd' * 64}, 'executable': exe.name}), encoding='utf-8')
                self.assertEqual(compatibility.export_unit('sms', report), compatibility.UNKNOWN_CORE)
                game = refresh(Game(str(exe), 'sms', 'd' * 64, 'Game', version='1.15.1', target=target_id(), report=str(report)))
                self.assertEqual(game.status, 'unknown_core')
                self.assertIn(game.status, compatibility.UNVOUCHED)
                self.assertIsNone(compatibility.export_unit('md', report))
        self.assertEqual(machine_cores.core_of_report('sms', {'backend': 'functions'}).id, 'functions')
        self.assertEqual(machine_cores.core_of_report('sms', {}).id, 'banked')


class ManifestImportTests(unittest.TestCase):
    """`memory ROM --import-manifest` writes into the library of the manifest's core."""

    def test_the_library_it_writes(self):
        import json, os, tempfile
        from retrorecomp.library import read_observations, write_manifest
        from retrorecomp.systems import get_profile
        from tests.test_cli import run
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {'RETRO_RECOMP_LIBRARY_DIR': folder}):
            root = Path(folder).resolve()
            path = root / 'Game (Europe).sms'
            path.write_bytes(bytes([0]) * 32768)
            digest = get_profile('sms').read_rom(path).sha256
            signature = 2166136261                        # the FNV of a 256-byte window of this all-zero ROM (library.classify)
            for _ in range(256):
                signature = signature * 16777619 & 0xFFFFFFFF
            exported = root / 'export' / 'Game.manifest'
            exported.parent.mkdir()
            write_manifest(exported, {(0x100, 0, 1, 2, signature)})
            loose = root / 'loose.manifest'
            write_manifest(loose, {(0x200, 0, 1, 2, signature)})
            banked, functions = (machine_cores.library_root('sms', core) for core in machine_cores.cores('sms'))

            def imported(manifest, saved, *flags):
                """The library `manifest` landed in: 'banked' or 'functions' (the one whose journal grew), or the exit code."""
                for library in (banked, functions):
                    for journal in library.glob(f'*{digest}/observations.log'):
                        journal.unlink()
                with patch('retrorecomp.paths.load_preferences', return_value=saved):
                    code, out, err = run('memory', path, '--import-manifest', manifest, '--json', *flags)
                if code:
                    return code
                found = [name for name, library in (('banked', banked), ('functions', functions))
                         if any(read_observations(journal) for journal in library.glob(f'*{digest}/observations.log'))]
                self.assertEqual(len(found), 1, err)
                return found[0]

            former_off = {'backend': 'functions', 'coverage_default_revision': 2}
            self.assertEqual(imported(loose, {}), 'banked')
            self.assertEqual(imported(loose, {'sms_core': 'functions'}), 'functions')
            self.assertEqual(imported(loose, former_off), 'functions')
            self.assertEqual(imported(loose, {'sms_core': 'functions'}, '--core', 'RR-Banked'), 'banked')
            report = exported.parent / 'conversion-report.json'
            report.write_text(json.dumps({'core': 'functions', 'rom': {'sha256': digest}}), encoding='utf-8')
            self.assertEqual(imported(exported, {}), 'functions')                 # its export's core, not the saved one
            self.assertEqual(imported(exported, {}, '--core', 'banked'), 'banked')
            report.write_text(json.dumps({'core': 'functions', 'rom': {'sha256': 'e' * 64}}), encoding='utf-8')
            self.assertEqual(imported(exported, {}), 'banked')                    # another game's report says nothing
            report.write_text(json.dumps({'core': 'gone', 'rom': {'sha256': digest}}), encoding='utf-8')
            self.assertEqual(imported(exported, {}), 5)
            self.assertEqual(imported(exported, {}, '--core', 'functions'), 'functions')
            self.assertEqual(imported(loose, {}, '--core', 'nothing'), 2)


class MemoryCommandTests(unittest.TestCase):
    """`memory` reads the library of each core of a machine that has several."""

    def test_each_core_and_its_own_library(self):
        import json, os, tempfile
        from retrorecomp.systems import get_profile
        from tests.test_cli import run
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {'RETRO_RECOMP_LIBRARY_DIR': folder}):
            path = Path(folder).resolve() / 'Game (Europe).sms'
            path.write_bytes(bytes([7]) * 8192)
            digest = get_profile('sms').read_rom(path).sha256
            other = machine_cores.library_root('sms', machine_cores.cores('sms')[1]) / f'Game-{digest}'
            other.mkdir(parents=True)
            code, out, err = run('memory', path, '--json')
            self.assertEqual(code, 0, err)
            found = {entry['core']: entry['directory'] for entry in json.loads(out)['result']['cores']}
            self.assertEqual(found['functions'], str(other))
            self.assertNotEqual(found['banked'], str(other))
            code, out, err = run('memory', '--json')
            self.assertEqual(code, 0, err)
            games = json.loads(out)['result']['core_games']
            self.assertEqual([(game['system'], game['core'], game['sha256']) for game in games], [('sms', 'functions', digest)])


class CoreCommandTests(unittest.TestCase):
    """`convert` and `batch` as typed (RetroRecomp.main, the conversion replaced): the saved core, --core, their refusals."""

    def chosen(self, argv, saved=None, system='sms', systems=None):
        code, err, options = command_line(argv, saved, systems or (system,))
        self.assertEqual(code, 0, err)
        settings = dict(options)
        return machine_cores.resolve(system, settings).id

    def test_without_a_flag_the_core_of_options_as_the_window_takes_it(self):
        from retrorecomp import ui_bridge
        former_off = {'backend': 'functions', 'coverage_default_revision': 2}
        for command in ('convert', 'batch'):
            for saved, core in (({}, 'banked'), ({'sms_core': 'functions'}, 'functions'), ({'sms_core': 'banked'}, 'banked'),
                                (former_off, 'functions'), ({**former_off, 'sms_core': 'banked'}, 'banked'),
                                ({'backend': 'functions'}, 'banked')):       # before that checkbox's new default: banked
                with self.subTest(command=command, saved=saved):
                    self.assertEqual(self.chosen([command, 'game.sms'], saved), core)
                    window = ui_bridge.conversion_preferences(saved)
                    self.assertEqual(machine_cores.chosen('sms', window).id, core)

    def test_core_takes_an_id_or_the_name_players_see(self):
        for command in ('convert', 'batch'):
            for given, core in (('functions', 'functions'), ('Functions', 'functions'),
                                ('Functions (smsggrecomp, mstan)', 'functions'), ('rr-banked', 'banked'), ('banked', 'banked')):
                with self.subTest(command=command, given=given):
                    saved = {'sms_core': 'banked' if core == 'functions' else 'functions'}
                    self.assertEqual(self.chosen([command, 'game.sms', '--core', given], saved), core)
        self.assertEqual(self.chosen(['convert', 'game.sms', '--sms-core', 'RR-Banked'], {'sms_core': 'functions'}), 'banked')
        self.assertEqual(self.chosen(['convert', 'game.sms', '--core', 'functions', '--sms-core', 'banked']), 'banked')
        self.assertEqual(self.chosen(['convert', 'game.sms', '--backend', 'functions'], {'sms_core': 'banked'}), 'functions')

    def test_a_machine_without_that_core_is_a_usage_error(self):
        for argv, systems in ((['convert', 'game.nes', '--core', 'functions'], ('nes',)),
                              (['convert', 'game.nes', '--backend', 'banked'], ('nes',)),
                              (['batch', 'game.nes', '--core', 'RR-Banked'], ('nes', 'md')),
                              (['convert', 'game.sms', '--core', 'nothing'], ('sms',)),
                              (['convert', 'game.sms', '--core', 'banked', '--backend', 'functions'], ('sms',))):
            with self.subTest(argv):
                code, err, options = command_line(argv, systems=systems)
                self.assertEqual((code, options), (2, None), err)

    def test_a_mixed_batch_applies_it_where_it_exists(self):
        code, err, options = command_line(['batch', 'a', '--core', 'functions'], systems=('nes', 'sms'))
        self.assertEqual(code, 0, err)
        self.assertEqual((options['sms_core'], options['gg_core']), ('functions', 'functions'))
        self.assertIn('left aside for Nintendo NES', err)


class GoneSavedCoreTests(unittest.TestCase):
    """A core saved in Options that is not there any more never refuses a conversion: the primary converts, said once."""

    SAVED = {'sms_core': 'gone', 'backend': 'functions', 'coverage_default_revision': 2}

    def test_the_rule(self):
        read = machine_cores.usable(self.SAVED)
        self.assertEqual(read['sms_core'], 'banked')            # the primary, not what the former switch said
        self.assertEqual(machine_cores.chosen('sms', read).id, 'banked')
        self.assertEqual(self.SAVED['sms_core'], 'gone')        # the file's values are left as they are
        kept = {'sms_core': 'functions'}
        self.assertIs(machine_cores.usable(kept), kept)
        self.assertEqual(machine_cores.fallbacks(kept), {})
        both = {'sms_core': 'gone', 'gg_core': 'gone'}
        self.assertEqual(list(machine_cores.fallbacks(both)), ['RR-Banked'])
        self.assertEqual(len(machine_cores.fallbacks(both)['RR-Banked'].split(', ')), 2)
        self.assertNotIn(', ', machine_cores.fallbacks(both, {'gg'})['RR-Banked'])
        with self.assertRaises(ValueError):                     # what a request names is still refused
            machine_cores.chosen('sms', self.SAVED)

    def test_the_command_line(self):
        said = 'is not available:'
        code, err, got = command_line(['convert', 'game.sms'], saved=self.SAVED)
        self.assertEqual((code, got['sms_core'], err.count(said)), (0, 'banked', 1), err)
        self.assertIn('RR-Banked', err)
        for flags in (['--sms-core', 'functions'], ['--core', 'functions'], ['--backend', 'functions']):
            with self.subTest(flags):
                code, err, got = command_line(['convert', 'game.sms', *flags], saved=self.SAVED)
                self.assertEqual((code, err.count(said)), (0, 0), err)
        code, err, got = command_line(['convert', 'game.gg'], saved=self.SAVED, systems=('gg',))
        self.assertEqual((code, err.count(said)), (0, 0), err)    # nothing of this command's machines is gone


class OwnCoreImportTests(unittest.TestCase):
    """A conversion reads the earlier exports and portable libraries of its own core only."""

    def test_reports_and_portable_libraries(self):
        import json, tempfile
        from retrorecomp import core, sega8_conversion
        banked, functions = machine_cores.cores('sms')
        rom = SimpleNamespace(system_id='sms', sha256='d' * 64)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            games, destination = root / 'games', root / 'games' / 'Master System'
            for name, content in (('core-banked', {'core': 'banked'}), ('core-functions', {'core': 'functions'}),
                                  ('old-banked', {'backend': 'banked'}), ('old-functions', {'backend': 'functions'}),
                                  ('older', {}), ('removed', {'core': 'gone'})):
                (games / name).mkdir(parents=True)
                (games / name / 'conversion-report.json').write_text(json.dumps({**content, 'rom': {'sha256': rom.sha256}}),
                                                                     encoding='utf-8')
            portable = root / 'portable'
            portable.mkdir()

            def read(running):
                """(the export folders whose manifest was imported, whether the portable library was)."""
                seen = []

                class Memory:
                    directory = root / 'memory'

                    def import_manifest(self, path):
                        seen.append(path)
                        return {'added': 0}

                    def import_code_patterns(self, path):
                        return 0

                with patch.object(core, 'games_directory', return_value=games), patch.object(core, 'ROOT', root / 'nothing'), \
                        patch.object(core, 'GameMemory', return_value=SimpleNamespace(directory=portable)):
                    sega8_conversion.import_previous(rom, destination, Memory(), running)
                return (sorted(path.parent.name for path in seen if path.name == 'dispatch_manifest.txt'),
                        any(path.name == 'observations.log' for path in seen))

            primary = (['core-banked', 'old-banked', 'older'], True)
            self.assertEqual(read(banked), primary)
            self.assertEqual(read(None), primary)
            self.assertEqual(read(functions), (['core-functions', 'old-functions'], False))


class CompatibilityTests(unittest.TestCase):
    """An export of a machine of several cores is judged on its own core's key alone."""

    def test_each_core_on_its_own_key(self):
        import json, tempfile
        from retrorecomp import compatibility
        stamps = {'sms': ('a' * 64, 'b' * 64, 'c' * 64), 'sms/functions': ('d' * 64, 'e' * 64, 'f' * 64)}
        table = {'1.15.1': {'sms': {**dict(zip(compatibility.ROLES, stamps['sms'])), 'rows': 'r'}}}
        check = lambda unit: compatibility.compatible_version('1.15.1', 'sms', table, stamps.__getitem__, running='1.15.2',
                                                              rows=lambda system: 'r', unit=unit)
        self.assertEqual(check(''), '1.15.2')        # a Banked export: 'sms' alone, as recorded
        self.assertEqual(check('functions'), '')     # a Functions export: its key was not in 1.15.1's table
        self.assertEqual(check(None), '')            # unknown core: every key (never more than proved)
        with tempfile.TemporaryDirectory() as folder:
            report = Path(folder) / 'conversion-report.json'
            for content, unit in (({'backend': 'banked'}, ''), ({'backend': 'functions'}, 'functions'),
                                  ({'core': 'functions', 'backend': 'functions'}, 'functions'), ({'core': 'banked'}, '')):
                report.write_text(json.dumps(content), encoding='utf-8')
                self.assertEqual(compatibility.export_unit('sms', report), unit, content)
            self.assertIsNone(compatibility.export_unit('md', report))
            self.assertIsNone(compatibility.export_unit('sms', Path(folder) / 'missing.json'))


class LibraryTests(unittest.TestCase):
    def test_each_core_keeps_its_own_library(self):
        from retrorecomp.library import library_root
        self.assertEqual(machine_cores.library_root('sms', machine_cores.primary('sms')), library_root('sms'))
        self.assertEqual(machine_cores.library_root('gg', machine_cores.by_backend('gg', 'functions')),
                         library_root('gg') / 'core-functions')
        self.assertIsNone(machine_cores.by_backend('md', 'banked'))


class IdentityTests(unittest.TestCase):
    """The report and the identity name the core; two players on two cores never match."""

    def test_report_unit_and_run_options(self):
        from retrorecomp import simulation_identity as identity
        from retrorecomp.systems import get_profile
        profile = get_profile('gb')
        self.assertEqual(identity.run_options(profile, {'gb_core': 'beta'}), identity.run_options(profile, {}))
        with patch.dict(machine_cores.CORES, {'gb': TWO}):
            self.assertEqual(identity.run_options(profile, {'gb_core': 'alpha'}), identity.run_options(profile, {}))
            self.assertEqual(identity.run_options(profile, {'gb_core': 'beta'})['gb_core'], 'beta')
            self.assertEqual(identity._unit_of('gb', {'core': 'beta'}), 'beta')
            self.assertEqual(identity._unit_of('gb', {'core': 'alpha'}), '')
            self.assertEqual(identity._unit_of('gb', {}), '')

    def test_another_core_s_upstream_is_out_of_the_primary_identity(self):
        from retrorecomp import simulation_identity as identity, upstreams
        today = identity.engine_pins('gb')
        extra = upstreams.MACHINE_UPSTREAMS['gb'][0]
        beta = Core('beta', 'Beta', status='experimental', upstreams=(extra.key,))
        with patch.dict(machine_cores.CORES, {'gb': (Core('alpha', 'Alpha'), beta)}):
            self.assertNotIn(extra.key, identity.engine_pins('gb'))
            self.assertIn(extra.key, identity.engine_pins('gb', 'beta'))
        self.assertEqual(machine_cores.foreign_upstreams('gb'), frozenset())
        self.assertIn(extra.key, today)

    def test_the_normalised_report_names_the_core(self):
        from retrorecomp import report_schema
        self.assertIn("'core'", report_schema.__doc__)

    def test_a_recipe_carries_a_core_and_the_lobby_names_it(self):
        from retrorecomp import multiplayer_services, netplay_recipe, simulation_identity as identity
        from retrorecomp.systems import get_profile
        profile = get_profile('gb')
        with patch.dict(machine_cores.CORES, {'gb': TWO}):
            options = identity.run_options(profile, {'gb_core': 'beta'})
            self.assertEqual(netplay_recipe._options(profile, options)['gb_core'], 'beta')
            with self.assertRaises(netplay_recipe.RecipeError):
                netplay_recipe._options(profile, {**options, 'gb_core': 'alpha'})   # the primary is never written
            self.assertEqual(netplay_recipe.conversion_options(options, profile)['gb_core'], 'beta')
            self.assertEqual(multiplayer_services.option_label('gb_core', 'gb'), ('key', 'option_core'))
        with self.assertRaises(netplay_recipe.RecipeError):
            netplay_recipe._options(profile, options)                    # a machine without that core refuses it


if __name__ == '__main__':
    unittest.main()
