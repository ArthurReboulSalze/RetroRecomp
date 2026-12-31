"""A finished game on the second core of the two Amigas, RR-Chips (retrorecomp/amiga_chips_game.py): what the core takes, what it keeps apart from
vAmiga's games, and what its report says. No game and no ROM; one test builds a small C program."""
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from retrorecomp import amiga_chips_game as game, amiga_conversion, build_cleanup, compilation_inputs, core_records, machine_cores, stamp_inputs
from retrorecomp.amiga_conversion import A500
from retrorecomp.core import ConversionError
from retrorecomp.systems import get_profile

ROOT = Path(__file__).resolve().parents[1]
IDENTITY = 'ab' * 32


class RefusalTests(unittest.TestCase):
    def reason(self, *, system='amiga', floppy=False, kickstart='', error=None):
        game._refusal.cache_clear()
        self.addCleanup(game._refusal.cache_clear)
        source = SimpleNamespace(slave_path='Game.Slave', data=lambda: b'archive')
        read = {'side_effect': error} if error else {'return_value': source}
        with TemporaryDirectory() as folder, patch('retrorecomp.amiga.read_input', **read), \
                patch('retrorecomp.amiga_conversion.is_floppy', return_value=floppy), \
                patch('retrorecomp.amiga_whdload.install', return_value=SimpleNamespace(slave_path='Game.Slave')), \
                patch('retrorecomp.amiga_media.members', return_value=[SimpleNamespace(name='Game.Slave')]), \
                patch('retrorecomp.amiga_media.extract', return_value=b'WHDLOADS'), \
                patch('retrorecomp.amiga_kickstart.request_of_slave', return_value=SimpleNamespace(mode=kickstart)):
            path = Path(folder) / 'Game.lha'
            path.write_bytes(b'archive')
            return game.refusal(system, path)

    def test_each_reason_is_a_sentence_of_its_own(self):
        self.assertEqual(self.reason(), '')
        self.assertEqual(self.reason(kickstart='header'), game.KICKSTART)
        self.assertIn('Kickstart', game.KICKSTART)

    def test_each_machine_refuses_what_it_has_not(self):
        aga = {'system': 'a1200'}
        self.assertEqual([self.reason(**aga), self.reason(**aga, kickstart='header')], ['', ''])

    def test_a_game_on_floppy_disks_is_taken_on_both_machines(self):
        for system in game.MACHINES:
            self.assertEqual(self.reason(system=system, floppy=True, error=None), '')

    def test_a_file_that_cannot_be_read_is_left_to_its_conversion(self):
        self.assertEqual(self.reason(error=ValueError('no slave')), '')
        self.assertEqual(game.refusal('amiga', 'nowhere/Game.lha'), '')

    def test_a_file_held_for_a_moment_is_asked_again(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'Game.lha'
            path.write_bytes(b'archive')
            game._refusal.cache_clear()
            self.addCleanup(game._refusal.cache_clear)
            source = SimpleNamespace(slave_path='Game.Slave', data=lambda: b'archive')
            with patch('retrorecomp.amiga.read_input', side_effect=[PermissionError('held'), source]), \
                    patch('retrorecomp.amiga_whdload.install', return_value=source), patch('retrorecomp.amiga_media.members', return_value=[SimpleNamespace(name='Game.Slave')]), \
                    patch('retrorecomp.amiga_media.extract', return_value=b'WHDLOADS'), \
                    patch('retrorecomp.amiga_kickstart.request_of_slave', return_value=SimpleNamespace(mode='header')):
                self.assertEqual([game.refusal('amiga', path), game.refusal('amiga', path)], ['', game.KICKSTART])

    def test_such_a_game_is_vamiga_s_and_says_so(self):
        settings = {'amiga_core': 'chips', 'frames': 3000}
        with patch.object(game, 'refusal', return_value=game.KICKSTART):
            core, said = machine_cores.for_game('amiga', settings, 'Game.lha')
        self.assertEqual((core.id, settings), ('vamiga', {'frames': 3000}))
        self.assertEqual(said, 'RR-Chips cannot run this game: it needs a Kickstart, which this core does not run yet. '
                               'It is converted with vAmiga (Dirk W. Hoffmann).')

    def test_the_row_names_the_core_the_game_runs_on(self):
        self.assertEqual(machine_cores.told_core('amiga', {'core': 'vamiga'}), '')
        self.assertEqual(machine_cores.told_core('amiga', {'core': 'chips'}), 'RR-Chips')
        self.assertEqual(machine_cores.told_core('amiga', {'core': 'vamiga', 'core_instead': 'why'}), 'vAmiga')
        self.assertEqual(machine_cores.told_core('md', {}), '')


class ApartTests(unittest.TestCase):
    """Nothing one core learned or saved is read by the other."""
    chips = game.Chips('amiga')

    def test_what_it_learns(self):
        self.assertFalse(self.chips.shares)
        self.assertTrue(all(machine_cores.reads_imported(system, {f'{system}_core': 'chips'}) for system in ('amiga', 'a1200')))
        self.assertTrue(amiga_conversion.VAMIGA.shares)
        source = SimpleNamespace(game_key=IDENTITY, sha256=IDENTITY)
        theirs, ours = (amiga_conversion.game_entry(source, None, 'amiga', machine) for machine in (amiga_conversion.VAMIGA, self.chips))
        self.assertEqual(ours.relative_to(theirs.parent), Path('core-chips') / IDENTITY)

    def test_the_shared_paths_it_reads_are_part_of_its_request(self):
        """As vAmiga's: a path that comes or goes makes the game again. Without any the request is the one of before it read them; a core that
        reads none never moves."""
        from retrorecomp import freshness, knowledge
        def request(system, core, record, qualified=None):
            item = SimpleNamespace(system=system, path=Path('Game.lha'), sha256=IDENTITY, title='Game', cover=None)
            with patch.object(knowledge, 'imported_game', return_value=record), patch.object(knowledge, 'qualified_game', return_value=qualified or {}), \
                    patch.object(knowledge, 'imported_record', return_value=record), patch.object(knowledge, 'imported_observations', return_value=[]), \
                    patch.dict(os.environ, {'RETRO_RECOMP_LIBRARY_DIR': '', 'SMSRECOMP_LIBRARY_DIR': '', 'RETRO_RECOMP_BUNDLED_KNOWLEDGE': ''}):
                return freshness.request_parts(item, {'use_cover': False, machine_cores.option_name(system): core})['request']
        for system in ('amiga', 'a1200'):
            none, some, more = (request(system, 'chips', record) for record in ({}, {'game': 1}, {'game': 2}))
            self.assertEqual(len({none, some, more, request(system, 'chips', {}, {'game': 1})}), 4)
            with patch.object(machine_cores, 'reads_imported', return_value=False):
                self.assertEqual(request(system, 'chips', {}), none)
        self.assertEqual(request('sms', 'functions', {}), request('sms', 'functions', {'game': 1}))

    def test_the_player_s_record(self):
        names = {core_records.file_name('amiga', IDENTITY, core) for core in machine_cores.cores('amiga')}
        self.assertEqual(names, {f'amiga-{IDENTITY}.rrfb', f'amiga-{IDENTITY}.chips.rrfb'})
        with TemporaryDirectory() as folder:
            config = Path(folder) / 'runtime_feedback_config.h'
            config.write_text(f'#define RR_FEEDBACK_SYSTEM "amiga"\n#define RR_FEEDBACK_IDENTITY "{IDENTITY}"\n', encoding='ascii')
            chips = game.Chips('amiga')
            chips.identity = IDENTITY
            with patch.object(game, 'build_player', return_value=Path('player')) as build:
                for _ in range(2):              # a second pass of the conversion builds again
                    chips.build(Path(folder), None, None, emit=None, generated=None, payload=Path(folder), stamp='')
            self.assertEqual(build.call_args.args[-1], 'amiga')           # a game's player is for its Amiga alone
            self.assertIn(f'"{IDENTITY}.chips"', config.read_text(encoding='ascii'))

    def test_a_game_s_player_is_built_for_one_amiga(self):
        for system, model in (('amiga', '500'), ('a1200', '1200'), ('', '')):        # '': the reference, for both
            with patch('retrorecomp.core.toolchain', return_value=('cmake', 'Ninja')), patch('retrorecomp.core.run') as run, \
                    patch('retrorecomp.platforms.sdl_install', return_value=Path('sdl')), patch('retrorecomp.platforms.build_executable'):
                game.build_player(Path('build'), Path('core'), system=system)
            self.assertIn(f'-DRR_CHIPS_MODEL={model}', run.call_args_list[0].args[0])

    def test_the_work_folder(self):
        base, source = Path('amiga/win-llvm/0123456789ab'), SimpleNamespace(sha256=IDENTITY)
        theirs, ours = (machine.work(base, source, A500) for machine in (amiga_conversion.VAMIGA, self.chips))
        self.assertNotEqual(theirs, ours)
        self.assertNotEqual(ours, game.Chips('a1200').work(base, source, A500))         # one archive may be converted for both machines
        for folder in (theirs, ours):           # both are a game's project for the cleanup; the machine built beside them is not
            self.assertEqual(build_cleanup.classify(folder.parts), ('amiga', folder.name))
        self.assertIsNone(build_cleanup.classify((base / 'core-0123456789ab').parts))

    def test_the_player_chooses_the_cpu_s_speed_as_on_vamiga(self):
        """The row and cpu.cfg are the shared player's: nothing of this build takes them away. The speeds themselves: test_amiga_chips_saves.py."""
        self.assertNotIn('CPU_STOCK_ONLY', (ROOT / 'native/amiga_chips/session/CMakeLists.txt').read_text(encoding='utf-8'))
        self.assertIn('rr_amiga_cpu_factor(RrAmigaSession *s, int factor) { s->cpu->speed(factor); }', (ROOT / 'native/amiga_chips/session/session.cpp').read_text(encoding='utf-8'))

    def test_the_quick_states(self):
        """Another magic, and another file beside the game: a state of one core is refused by the other and never written over by it."""
        ours = (ROOT / 'native/amiga_chips/session/session.cpp').read_text(encoding='utf-8')
        theirs = (ROOT / 'native/amiga_machine/amiga_session.cpp').read_text(encoding='utf-8')
        magic = re.search(r'STATE_MAGIC\[16\] = "([^"]+)"', ours)[1]
        self.assertNotIn(magic, theirs)
        self.assertEqual(game.state_schema(), magic)
        build = (ROOT / 'native/amiga_chips/session/CMakeLists.txt').read_text(encoding='utf-8')
        self.assertIn('RR_AMIGA_STATE_FILE="quick-rr-chips.rrstate"', build)
        self.assertIn('"%s/" RR_AMIGA_STATE_FILE', (ROOT / 'native/amiga_machine/amiga_player.c').read_text(encoding='utf-8'))


class StampTests(unittest.TestCase):
    def test_a_file_of_rr_chips_moves_its_own_games_only(self):
        own = stamp_inputs.INPUTS[('amiga/chips', 'a1200/chips')]
        self.assertIn('retrorecomp.amiga_chips_game', own)
        self.assertIn('native/amiga_chips/session/session.cpp', own)
        for system in game.MACHINES:
            self.assertLessEqual(set(own), {name for name, _ in compilation_inputs.input_fingerprints(system, 'chips')}, system)
        for system, unit in (('amiga', ''), ('a1200', ''), ('cd32', ''), ('cdtv', '')):
            self.assertFalse(set(own) & {name for name, _ in compilation_inputs.input_fingerprints(system, unit)}, system)
        # and no file of that folder is another machine's, nor another core's: the second core of the CD32 and the CDTV is made of the chips too, not of the session
        for owners, names in stamp_inputs.INPUTS.items():
            if not all(owner.endswith('/chips') for owner in owners):
                self.assertFalse([name for name in names if 'amiga_chips' in name], owners)

    def test_no_shared_file_of_the_conversion_names_the_core(self):
        """The conversion asks its machine (`amiga_conversion.VAmiga`): work on this core needs no edit of a file vAmiga's games are stamped with."""
        for name in ('amiga_conversion.py', 'amiga_codegen.py', 'amiga_translate.py', 'amiga_knowledge.py'):
            text = (ROOT / 'retrorecomp' / name).read_text(encoding='utf-8')
            self.assertNotRegex(text, r'import[^\n]*amiga_chips|core == |CORE_CHIPS', name)


class ReportTests(unittest.TestCase):
    SAME = {'route': 'main', 'frames': 1200, 'same_length': True, 'resload_match': True, 'disks_match': True, 'same': True,
            'frames_that_differ': {'picture': 0, 'sound': 900, 'ram': 0, 'cpu_registers': 0}}
    OTHER = {**SAME, 'route': 'explore', 'same': False, 'frames_that_differ': {'picture': 3, 'sound': 900, 'ram': 5, 'cpu_registers': 7}}

    def test_the_comparison_in_words(self):
        self.assertIn('in all 1200 frames', game.told([self.SAME]))
        said = game.told([self.SAME, self.OTHER, {'route': 'long-1', 'stopped': {'RR-Chips': 'why'}, 'same': False}])
        self.assertIn('explore: of 1200 frames the picture differs in 3, the memory in 5, the registers in 7', said)
        self.assertIn('long-1: stopped on RR-Chips', said)
        self.assertNotIn('main', said)

    def test_what_the_report_says_of_the_machine(self):
        before = {'machine': {'model': 'x', 'reference': 'vAmiga Core', 'boot_rom': 'authored'}, 'game_states': {'supported': True, 'schema': 'RRAMIGA-STATE-8'},
                  'final_checks': [{'route': 'main', 'interpreted_opcodes': 4, 'blitter': {}, 'agnus_denise': {}}], 'input_players': 2}
        done = game.completed('amiga', before, [self.SAME, self.OTHER], 6.5)
        self.assertEqual(done['final_checks'], [{'route': 'main', 'interpreted_opcodes': 4}])       # the counted interpreter stays
        self.assertNotIn('vAmiga', done['machine']['reference'])
        self.assertEqual({device['mode'] for device in done['hardware_devices']}, {'emulated'})
        self.assertEqual((done['vamiga_comparison']['same'], done['vamiga_comparison']['seconds']), (False, 6.5))
        self.assertEqual(done['game_states']['schema'], game.state_schema())
        from retrorecomp.compiled_games import no_session
        self.assertEqual((no_session(done), 'multiplayer' in done), ('', False))      # it plays a match, as vAmiga's games
        self.assertEqual((done['status'], done['input_players']), ('supported', 2))
        self.assertNotIn('cpu_speed', done)         # it has the player's choice of speed, as vAmiga's games

    def test_what_the_report_says_of_a_floppy_game(self):
        for system, memory in (('amiga', '512 KiB of chip RAM and 512 KiB of slow RAM'), ('a1200', '2 MiB of chip RAM')):
            before = {'machine': {'model': f'Amiga (one, two), {memory}', 'boot_rom': "the player's Kickstart 1.3, the machine's own ROM"}, 'game_states': {}, 'final_checks': [],
                      'whdload': None, 'floppy': {'disks': [{}, {}], 'drive': 'df0, vAmiga'}, 'multiplayer': {'session': False, 'reason': 'why'}}
            done = game.completed(system, before, [self.SAME], 1.0)
            self.assertEqual(done['machine']['model'], f'{game.MACHINES[system].name}, {memory}')
            self.assertNotIn('vAmiga', done['floppy']['drive'])
            self.assertIn('floppy_drive', [device['id'] for device in done['hardware_devices']])
            self.assertEqual((len(done['floppy']['disks']), done['multiplayer']), (2, before['multiplayer']))

    def test_the_notices_name_what_is_in_the_game(self):
        text = self.notices()
        self.assertIn('Copyright (C) Dirk W. Hoffmann', text)               # Moira, MIT
        self.assertNotIn('Mozilla', text)                                   # no other file of vAmiga
        self.assertIn('## SDL2', text)
        self.assertIn('contributed by sanviler', text)
        self.assertIn('Mozilla', amiga_conversion.VAMIGA.notices('amiga'))

    def notices(self):
        return game.Chips('amiga').notices('amiga')

    def test_a_notice_that_moved_is_an_error(self):
        with patch.object(type(get_profile('amiga')), 'notice_files', ('licenses/copperscreen.md',)), \
                patch('retrorecomp.notices.notice_text', return_value='nothing'), self.assertRaises(ValueError):
            self.notices()


class ComparisonTests(unittest.TestCase):
    """The comparison with vAmiga comes last: what stops it is told apart from what stops the game."""

    def compare(self, error):
        chips = game.Chips('amiga')
        chips.vamiga = Path('reference')
        with TemporaryDirectory() as folder, patch('retrorecomp.amiga_chips.replay', side_effect=error), \
                patch('retrorecomp.amiga_conversion.replay', side_effect=error), patch('retrorecomp.amiga_conversion.route_workers', return_value=1):
            exe = Path(folder) / 'game'
            exe.write_bytes(b'game')
            return chips._compare([{'route': 'main', 'frames': 1200}], Path(folder), exe, Path(folder), {'main': 'inputs'}, {}, False)

    def test_stop_ends_the_conversion(self):
        from retrorecomp.core import StopRequested
        with self.assertRaises(StopRequested):
            self.compare(StopRequested('Stop'))

    def test_a_game_is_not_lost_for_a_comparison_that_ran_out_of_time(self):
        (row,) = self.compare(subprocess.TimeoutExpired('game', 600))
        self.assertEqual((row['same'], row['stopped']), (False, dict.fromkeys(('RR-Chips', 'vAmiga'), 'the comparison ran out of time')))

    def test_one_that_stopped_is_a_figure(self):
        (row,) = self.compare(ConversionError('the install stopped'))
        self.assertEqual(row['stopped']['RR-Chips'], 'the install stopped')

    def test_two_runs_that_end_are_compared_frame_by_frame(self):
        def play(_game, folder, *_, **__):
            (folder / 'trace.tsv').write_text('frame\tvideo\tpcm\tram\tpc\n1\ta\tb\tc\td\n', encoding='ascii')
            (folder / 'resload.log').write_bytes(b'')
            return {'frames': 1}
        (row,) = self.compare(play)
        self.assertEqual((row['same'], row['frames'], row['resload_match'], row['disks_match']), (True, 1, True, True))

    def test_stop_during_it_publishes_nothing(self):
        """Through the batch: the export there keeps its bytes and its report."""
        import json
        from retrorecomp import core
        from retrorecomp.batch import _Conversion, BatchItem
        with TemporaryDirectory() as folder:
            exe, report = Path(folder) / 'Game.exe', Path(folder) / 'conversion-report.json'
            exe.write_bytes(b'before')
            report.write_text(json.dumps({'before': True}), encoding='utf-8')
            conversion = _Conversion('1/1', BatchItem(Path('Game.lha'), 'Game', 'amiga', sha256=IDENTITY), get_profile('amiga'), Path(folder), Path(folder), exe, [], print, {}, {})
            conversion.core, conversion.run_settings = machine_cores.cores('amiga')[1], {}
            with patch.object(conversion, 'convert_with', side_effect=core.StopRequested('Stop')), self.assertRaises(core.StopRequested):
                conversion.convert()
            self.assertEqual((exe.read_bytes(), json.loads(report.read_text('utf-8'))), (b'before', {'before': True}))


class AloneTests(unittest.TestCase):
    """An executable without its report: its own identity record names the core."""

    def rebuilt(self, core=None):
        from tests.test_netplay_lobby import report
        raw = report(machine='amiga', rom=IDENTITY)
        raw['simulation_identity'] = {**raw['simulation_identity'], 'options': {'standard': 'pal', **({'amiga_core': core} if core else {})}}
        raw.pop('core', None)
        return {**raw, 'rebuilt': {'from': 'executable+trailer'}}

    def test_its_core_its_row_and_its_match(self):
        from retrorecomp.compiled_games import no_session
        from retrorecomp.netplay import lobby_check
        alone, usual = self.rebuilt('chips'), self.rebuilt()
        self.assertEqual([machine_cores.core_of_report('amiga', raw).id for raw in (alone, usual)], ['chips', 'vamiga'])
        self.assertEqual([machine_cores.told_core('amiga', raw) for raw in (alone, usual)], ['RR-Chips', ''])
        self.assertEqual([no_session(raw) for raw in (alone, usual)], ['', ''])
        self.assertTrue(all(lobby_check.game_from_report(raw, 'G').game for raw in (alone, usual)))
        self.assertTrue(machine_cores.unknown_core('amiga', self.rebuilt('gone')))
        self.assertEqual(machine_cores.core_of_report('sms', {'simulation_identity': {'options': {'sms_core': 'functions'}}}).id, 'functions')

    def test_it_can_be_the_host_s(self):
        from tests.test_netplay_lobby import Scratch
        mine = Scratch(self)
        mine.add({**self.rebuilt('chips'), 'core': 'chips'}, machine='amiga', rom=IDENTITY)
        self.assertEqual(len(mine.library().hostable()), 1)

    def test_a_core_that_says_why_it_plays_no_match_is_never_picked(self):
        """`Core.no_match`: for a core still without its session, known from the executable alone."""
        from dataclasses import replace
        from unittest import mock
        from retrorecomp.compiled_games import no_session
        from tests.test_netplay_lobby import Scratch
        cores = (machine_cores.AMIGA[0], replace(machine_cores.AMIGA[1], no_match='authored'))
        with mock.patch.dict(machine_cores.CORES, amiga=cores):
            mine = Scratch(self)
            mine.add(self.rebuilt('chips'), machine='amiga', rom=IDENTITY)
            self.assertEqual((no_session(self.rebuilt('chips')), mine.library().hostable()), ('authored', []))

    def test_a_guest_is_told_the_core_the_host_has(self):
        """« Reconvert » alone would never end: the guest's Options choose this core again."""
        from retrorecomp.netplay import control, lobby_check
        from retrorecomp.ui_bridge_multiplayer import MultiplayerServices
        from tests.test_netplay_lobby import Scratch
        mine = Scratch(self)
        mine.add({**self.rebuilt('chips'), 'core': 'chips'}, machine='amiga', rom=IDENTITY)
        host = lobby_check.game_from_report(self.rebuilt(), 'G').game
        answer = mine.library().check(host)
        self.assertEqual(answer.status, control.CHECK_OTHER)
        self.assertTrue(answer.reasons & lobby_check.R_OPTIONS)
        self.assertFalse(answer.reasons & lobby_check.R_NO_IDENTITY)
        self.assertIn("its core is RR-Chips, the host's vAmiga", answer.text)
        (told,) = MultiplayerServices.mp_differs(None, lobby_check.option_differences(host.run_options, answer.run_options), 'amiga')
        self.assertEqual((told['label'], told['here'], told['there']), (machine_cores.LABEL_KEY, 'RR-Chips', 'vAmiga'))


class ReleasedTests(unittest.TestCase):
    def test_the_build_folder_of_each_machine_and_core_goes_after_the_publication(self):
        from retrorecomp.amiga_conversion import MODELS
        with TemporaryDirectory() as folder:
            root = Path(folder)
            source, made = SimpleNamespace(sha256=IDENTITY), {}
            for system, model in MODELS.items():
                for name, machine in (('vamiga', amiga_conversion.VAMIGA), ('chips', game.Chips(system))):
                    made[system, name] = machine.work(root / '.build/amiga/win-llvm/0123456789ab', source, model)
                    (made[system, name] / 'build').mkdir(parents=True)
                    (made[system, name] / 'build/player.exe').write_bytes(b'x' * 1000)
            self.assertEqual(len(set(made.values())), 4)
            for (system, name), project in made.items():
                said = []
                freed = build_cleanup.release_build(SimpleNamespace(title='Game', system=system, sha256=IDENTITY),
                                                    {'build_executable': str(project / 'build/player.exe')}, said.append, root=root)
                self.assertEqual((freed, project.exists()), (1000, False), (system, name, said))
                left = [key for key, path in made.items() if path.exists()]         # the archive's other games may be converting
                self.assertEqual(len(left), 3 - list(made).index((system, name)))


class ToldTests(unittest.TestCase):
    """« The core used instead » in the report of an export that stays as it is follows the request."""

    def test_it_comes_and_it_goes(self):
        import json
        from retrorecomp.batch import _Conversion
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'conversion-report.json'
            conversion = _Conversion.__new__(_Conversion)
            conversion.report_path, conversion.system, conversion.result = path, get_profile('amiga'), {}
            for before, asked in (({'core': 'vamiga'}, 'why'), ({'core': 'vamiga', 'core_instead': 'why'}, ''), ({'core': 'vamiga'}, '')):
                path.write_text(json.dumps(before), encoding='utf-8')
                conversion.report, conversion.core_instead, conversion.result = dict(before), asked, {}
                conversion.keep_core_told()
                conversion.tell_core()
                self.assertEqual(json.loads(path.read_text('utf-8')).get('core_instead', ''), asked)
                self.assertEqual(conversion.result.get('core', ''), 'vAmiga' if asked else '')


class MemoryTests(unittest.TestCase):
    def test_what_each_core_learned_of_a_game(self):
        import json
        import os
        from retrorecomp import cli_commands
        with TemporaryDirectory() as folder, patch.dict(os.environ, {'RETRO_RECOMP_LIBRARY_DIR': folder}):
            entry = machine_cores.library_root('amiga', machine_cores.cores('amiga')[1]) / IDENTITY
            entry.mkdir(parents=True)
            (entry / 'compilation.json').write_text(json.dumps({'title': 'Authored', 'rom_sha256': IDENTITY}), encoding='utf-8')
            (entry / 'converter-observations.txt').write_text('008000 6000\n008004 48e7\n', encoding='ascii')
            (row,) = cli_commands.core_games()
            self.assertEqual((row['system'], row['core'], row['title'], row['observations']), ('amiga', 'chips', 'Authored', 2))
            self.assertEqual([(each['core'], each['observations']) for each in cli_commands.core_entries('amiga', IDENTITY)], [('vamiga', 0), ('chips', 2)])
            self.assertEqual(cli_commands.core_entries('snes', IDENTITY), [])

    def test_the_notice_names_both_machines(self):
        page = (ROOT / game.NOTICE).read_text(encoding='utf-8')
        for name in ('Amiga 500', 'Amiga 1200', 'Alice', 'Lisa', '68EC020'):
            self.assertIn(name, page)


HARNESS = """#include "amiga_two_cores.h"
int main(int argc, char **argv) { return argc == 3 ? 1 + rr_amiga_other_session(argv[1], argv[2]) : 9; }
"""


class TwoCoreSavesTests(unittest.TestCase):
    """A game's saves are the same on both cores: a run of one never lets a last session of the other bring older ones back."""

    def test_each_build_names_the_other_ones_state_file(self):
        player = (ROOT / 'native/amiga_machine/amiga_player.c').read_text(encoding='utf-8')
        chips = (ROOT / 'native/amiga_chips/session/CMakeLists.txt').read_text(encoding='utf-8')
        both = lambda text, between: [re.search(rf'RR_AMIGA_{name}{between}"([^"]+)"', text)[1] for name in ('STATE_FILE', 'OTHER_STATE_FILE')]
        self.assertEqual(both(player, ' '), both(chips, '=')[::-1])
        self.assertLess(player.index('rr_amiga_other_session(game_dir'), player.index('session = rr_amiga_open('))     # before anything can be saved
        closing = player.index('result = player_run_windowed(RR_AMIGA_GAME_TITLE')
        self.assertIn('rr_amiga_other_session(game_dir', player[closing:player.index('player_store_exit();', closing)])       # and one left while the window was open
        # In a match neither call is made: a guest writes no save, and keeps the last session of the game it has on the other core.
        self.assertIn('const bool own_saves = !slot && !save_dir_arg && !game.session;', player)
        self.assertLess(player.index('game.session = !headless'), player.index('const bool own_saves'))
        self.assertEqual(len(re.findall(r'if \(own_saves\)[^;]*rr_amiga_other_session\(', player)), 1)
        # The host's saves written back are newer than that session, which an exe that knows no mark (1.15.6) would resume.
        self.assertRegex(player[closing:], r'if \(own_saves \|\| a_saves_written_back\)[^\n]*\n\s*rr_amiga_other_session\(')
        adapter = (ROOT / 'native/hostkit/adapters/rrhk_amiga.inc').read_text(encoding='utf-8')
        self.assertIn('rrhk_notice(rr_tr("Last session is from another version: new start"), 4000);', adapter)       # said in the game, in the kit's words

    def test_the_other_cores_last_session_is_set_aside_with_its_date(self):
        import os
        import time
        from retrorecomp.core import toolchain
        from retrorecomp.platforms import build_executable, cmake_target_args
        native = (ROOT / 'native').as_posix()
        with TemporaryDirectory(prefix='rr-two-cores-') as folder:
            root = Path(folder)
            (root / 'main.c').write_text(HARNESS, encoding='utf-8')
            (root / 'CMakeLists.txt').write_text(
                'cmake_minimum_required(VERSION 3.20)\nproject(TwoCores LANGUAGES C)\n'
                f'add_executable(checks main.c "{native}/platform_io.c")\ntarget_include_directories(checks PRIVATE "{native}" "{native}/amiga_machine")\n',
                encoding='utf-8')
            cmake, generator = toolchain()
            for command in ([str(cmake), '-S', str(root), '-B', str(root / 'build'), '-G', generator, *cmake_target_args()],
                            [str(cmake), '--build', str(root / 'build'), '--config', 'Release']):
                built = subprocess.run(command, capture_output=True, text=True, errors='replace')
                self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            program = str(build_executable(root / 'build', 'checks'))
            game_folder = root / 'jeu \u00e9t\u00e9'
            game_folder.mkdir()
            ask = lambda: subprocess.run([program, '.', 'quick.rrstate'], cwd=game_folder, timeout=60).returncode
            last, mark = game_folder / 'quick.rrstate.last', game_folder / 'quick.rrstate.last.save'
            held = lambda: {path.name: path.read_bytes() for path in game_folder.iterdir()}
            nothing, aside = 1, 2
            self.assertEqual((ask(), held()), (nothing, {}))                                # nothing waits: nothing is written
            kept, day = {}, time.mktime((2026, 12, 27, 22, 35, 7, 0, 0, -1))
            for number, name in enumerate(('20261227-223507', '20261227-223507-2', '20261227-223508')):      # a session set aside before is never replaced
                last.write_bytes(b'session %d' % number)
                mark.write_bytes(b'RRSAVE1 none')
                os.utime(last, (day + (number == 2),) * 2)
                kept[f'quick.rrstate.last.{name}.old'] = b'session %d' % number
                self.assertEqual((ask(), held()), (aside, kept))
            for number in range(4):                                                         # five stay, the oldest leaves
                last.write_bytes(b'later')
                os.utime(last, (day + 60 + number,) * 2)
                self.assertEqual(ask(), aside)
            self.assertEqual(sorted(name.split('.')[3] for name in held()), ['20261227-223508', *(f'20261227-2236{second:02}' for second in range(7, 11))])
            kept = held()
            if os.name == 'nt':                                                             # held by another program: marked, for the next start
                last.write_bytes(b'session')
                with last.open('rb'):
                    self.assertEqual((ask(), last.read_bytes(), mark.read_bytes()), (aside, b'session', b''))


if __name__ == '__main__':
    unittest.main()
