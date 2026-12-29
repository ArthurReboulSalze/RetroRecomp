import json
import os
from pathlib import Path
import subprocess
import tempfile
from threading import Barrier, Event
import unittest
from unittest.mock import ANY, Mock, patch

from retrorecomp import batch, core
from retrorecomp.batch import identify, convert_batch, system_output
from retrorecomp.systems import discover_roms
from retrorecomp.core import ConversionError, executable_name
from retrorecomp.library import atomic_json
from retrorecomp.platforms import target_id


EXT = '.exe' if os.name == 'nt' else ''
MACHINE = 183 if target_id().endswith('arm64') else 62         # a game of this computer: AArch64 or x86-64
NATIVE_MAGIC = b'MZ' if os.name == 'nt' else b'\x7fELF\x02\x01' + bytes(12) + MACHINE.to_bytes(2, 'little')

def exports(folder):
    return (p for p in folder.glob('*' + EXT) if p.is_file() and
            not p.name.startswith('.') and p.suffix!='.desktop')


def folder_entries(names):
    names=set(names)
    return names|{'datas'}|({name+'.desktop' for name in names} if os.name!='nt' else set())  # the game stays visible: no .hidden (1.7.6)


class TimedOutResultTests(unittest.TestCase):
    """A row says when the failure was a step past its time limit, however the converter wrapped it."""

    def row(self, failure):
        from types import SimpleNamespace
        from retrorecomp import batch
        from retrorecomp.systems import get_profile
        item = SimpleNamespace(system='md', sha256='0' * 64, title='Slow', path=Path('Slow.md'), cover=object(),
                               standard_override=None, variant=None)
        with patch('retrorecomp.freshness.request_parts', side_effect=failure):
            return batch._convert_one(0, item, 1, get_profile('md'), Path('unused'), Path('unused'), Path('unused'), [],
                                      lambda message: None, {})

    def test_direct_and_wrapped_time_limits_are_marked(self):
        limit = subprocess.TimeoutExpired('game.exe', 600)

        def caused():
            try:
                raise ConversionError('The player did not end in time.') from limit
            except ConversionError as error:
                return error

        def during():
            try:
                try:
                    raise subprocess.TimeoutExpired('cmake', 600)
                except subprocess.TimeoutExpired:
                    raise ConversionError('The generator did not end in time.')
            except ConversionError as error:
                return error

        for failure in (limit, caused(), during()):
            row = self.row(failure)
            self.assertEqual((row['status'], row.get('timed_out')), ('error', True), failure)
        row = self.row(ConversionError('reference mismatch'))
        self.assertEqual(row['status'], 'error')
        self.assertNotIn('timed_out', row)


class SecondCoreTests(unittest.TestCase):
    """What a machine's other core may bring of its own: the identity its converter wrote, and the saves of the core a game had."""

    def conversion(self, folder, *, other, report):
        from types import SimpleNamespace
        run = object.__new__(batch._Conversion)
        run.report_path, run.target = Path(folder) / 'conversion-report.json', Path(folder) / 'Game.exe'
        run.report_path.write_text(json.dumps({'final_checks': [], **report}), encoding='utf-8')
        run.core, run.other_core, run.core_instead = SimpleNamespace(id='second' if other else 'first'), other, ''
        run.inherited = run.shared_used = run.known_used = None
        run.system, run.item, run.settings = SimpleNamespace(id='made-up'), SimpleNamespace(sha256='ab' * 32, title='Game'), {}
        run.said, run.pending, run.previous_executables = [], False, []
        run.publish_emit = run.emit = run.said.append
        return run

    def test_the_identity_a_second_cores_converter_wrote_is_kept(self):
        """The machine's own files say nothing of a game of another engine: the room would call two different games the same."""
        from retrorecomp import simulation_identity
        for other, written, expected in ((True, {'identity': 'its own'}, 'its own'), (True, None, "the machine's"), (False, {'identity': 'its own'}, "the machine's")):
            with tempfile.TemporaryDirectory() as folder, patch('retrorecomp.route_verdict.verdict', return_value=None), \
                    patch('retrorecomp.batch.fallback_summary', return_value={'interpreter_percent': None}), \
                    patch.object(simulation_identity, 'for_conversion', return_value={'identity': "the machine's"}):
                run = self.conversion(folder, other=other, report={simulation_identity.REPORT_KEY: written} if written else {})
                run.complete_report()
                self.assertEqual(run.report[simulation_identity.REPORT_KEY]['identity'], expected, (other, written))

    def test_the_saves_of_the_core_a_game_had_are_offered_to_the_one_it_has(self):
        from types import SimpleNamespace
        from retrorecomp import machine_cores
        cores = (SimpleNamespace(id='first'), SimpleNamespace(id='second', carry_saves='module:carry'))
        for answer, said in ((lambda *given: ' '.join(map(str, given[1:])), 'Game: Game ' + 'ab' * 32 + ' first'), (lambda *given: '', None),
                             (Mock(side_effect=OSError('held')), "Game: the saves of this game's other core could not be copied (held); they stay where they are.")):
            with tempfile.TemporaryDirectory() as folder, patch.object(machine_cores, 'cores', return_value=cores), \
                    patch.object(machine_cores, '_function', return_value=answer) as named:
                run = self.conversion(folder, other=False, report={})       # back on the machine's first core: it asks too
                run.carry_saves()
                self.assertEqual((run.said, named.call_args.args), ([said] if said else [], ('module:carry',)))
        with patch.object(machine_cores, 'cores', return_value=cores), patch.object(machine_cores, '_function') as named, tempfile.TemporaryDirectory() as folder:
            for other in (True, False):         # the game is being played: its saves are not finished. Said to who chose a core, to nobody else
                run = self.conversion(folder, other=other, report={})
                run.pending = True
                run.carry_saves()
                self.assertEqual((named.called, len(run.said)), (False, int(other)))
        with patch.object(machine_cores, 'cores', return_value=cores), patch.object(machine_cores, '_function') as named, tempfile.TemporaryDirectory() as folder, \
                patch('retrorecomp.player_copies.game_running', return_value=True) as asked:
            run = self.conversion(folder, other=True, report={})        # found up to date, or replaced while it runs (Linux): `pending` does not say it is open
            run.previous_executables = [Path(folder) / 'Old.exe']
            run.carry_saves()
            self.assertEqual((named.called, len(run.said), asked.call_args.args[0]), (False, 1, [run.target, *run.previous_executables]))
        with patch.object(machine_cores, 'cores', return_value=()), patch.object(machine_cores, '_function') as named, tempfile.TemporaryDirectory() as folder:
            self.conversion(folder, other=False, report={}).carry_saves()
            self.assertFalse(named.called)

    def test_a_published_game_stays_a_success_whatever_the_copy_of_its_saves_meets(self):
        import subprocess
        from types import SimpleNamespace
        from retrorecomp import machine_cores
        cores = (SimpleNamespace(id='first'), SimpleNamespace(id='second', carry_saves='module:carry'))
        for wrong in (ValueError('no card'), RuntimeError('odd'), AttributeError('no such function'), subprocess.TimeoutExpired('copy', 5), core.StopRequested()):
            for made in (True, False):          # just published, or found up to date
                with self.subTest(wrong=type(wrong).__name__, made=made), tempfile.TemporaryDirectory() as folder, patch.object(machine_cores, 'cores', return_value=cores), \
                        patch.object(machine_cores, '_function', return_value=Mock(side_effect=wrong)), patch('retrorecomp.msu1_pack.place_for'), \
                        patch('retrorecomp.core_records.keep_recording_choice'), patch('retrorecomp.batch.release_build'), \
                        patch('retrorecomp.batch.fallback_summary', return_value={'video_standard': 'ntsc'}):
                    run = self.conversion(folder, other=True, report={})
                    run.result, run.report, run.game_output, run.stays = {}, {}, Path(folder), False
                    run.system.id, run.item.path, run.position = 'made-up', Path('game.rom'), 1
                    run.executable, run.item.also_build, run.replaced, run.verdict = run.target, None, None, None
                    for name in ('other_bios_saves', 'tell_core', 'keep_core_told', 'place_launcher', 'is_current', 'earlier_left'):
                        setattr(run, name, Mock(return_value=True))
                    if made:
                        run.finish()
                    else:
                        self.assertTrue(run.up_to_date())
                    self.assertEqual(run.result['status'], 'success' if made else 'current')
                    self.assertEqual(sum("saves of this game's other core" in line for line in run.said), 1, run.said)


class StopFlagTests(unittest.TestCase):
    """A unit that joins a running line must not lower the Stop flag the player raised."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.addCleanup(core.reset_stop)

    def test_a_line_unit_keeps_the_stop_flag_and_a_single_run_clears_it(self):
        stop = Event()
        stop.set()
        core.stop_processes()
        convert_batch([], self.root, cancel=stop, clear_stop=False, emit=lambda message: None)
        self.assertTrue(core.stop_requested())
        convert_batch([], self.root, emit=lambda message: None)         # a run of its own: as before
        self.assertFalse(core.stop_requested())


class BatchTests(unittest.TestCase):
    def measured(self, path, **options):
        """A core in development: it measures the game and publishes none."""
        self.tried.append(Path(path))
        error = ConversionError('Nothing was published.')
        error.nothing_published = True
        raise error

    def test_the_batch_counts_a_measured_game_and_a_second_copy_is_a_duplicate(self):
        self.tried = []
        first, copy, other = self.item('first', 1), self.item('copy', 1), self.item('other', 2)
        with patch('retrorecomp.systems.master_system.MasterSystemProfile.convert', side_effect=self.measured):
            record = convert_batch([first, copy, other], self.games_root, emit=lambda _: None)
        self.assertEqual([row['status'] for row in record['games']], ['measured', 'duplicate', 'measured'])
        self.assertEqual(record['games'][1]['duplicate_of'], first.title)
        self.assertEqual(self.tried, [first.path, other.path])
        self.assertEqual({name: record[name] for name in ('requested', 'measured', 'duplicates', 'succeeded', 'failed', 'skipped', 'pending')},
                         {'requested': 3, 'measured': 2, 'duplicates': 1, 'succeeded': 0, 'failed': 0, 'skipped': 0, 'pending': 0})
        self.assertEqual(json.loads((self.games_root / 'datas/Retro-Recomp-batch.json').read_text(encoding='utf-8'))['measured'], 2)
        self.assertEqual(list(exports(self.output)), [])

    def test_the_window_s_records_count_a_measured_game(self):
        from retrorecomp.conversion_run import unit_record
        from retrorecomp.queue_state import merge_records
        rows = [{'status': 'measured'}, {'status': 'success'}, {'status': 'measured'}, None]
        unit = unit_record(rows)
        self.assertEqual((unit['measured'], unit['succeeded'], unit['pending']), (2, 1, 1))
        merged = merge_records([None] * 5, [*rows, {'status': 'measured'}], [0, 1], [unit, unit_record([{'status': 'measured'}])], 1, 0.0, Path('games'))
        self.assertEqual((merged['measured'], merged['succeeded'], merged['requested'], merged['pending']), (3, 1, 5, 1))

    def test_single_rom_inventory_does_not_open_other_reported_executables(self):
        from retrorecomp.batch import _foreign_binary
        selected, unrelated = self.item('selected', 1), self.item('unrelated', 2)
        self.output.mkdir(parents=True)
        selected.title, unrelated.title = 'Selected', 'Unrelated'
        blocked = self.output / ('Unrelated' + EXT)
        for item in (selected, unrelated):
            target = self.output / (item.title + EXT)
            target.write_bytes(NATIVE_MAGIC + b'\0[Retro-Recomp]\0' + item.sha256.encode() + b'\0')
            report = self.output / 'datas/reports' / item.key / 'conversion-report.json'
            report.parent.mkdir(parents=True)
            atomic_json(report, {'executable': target.name,
                'rom': {'sha256': item.sha256, 'name': item.path.name}})
        def header(path):
            self.assertNotEqual(path, blocked, 'An unrelated EXE must not delay this conversion')
            return _foreign_binary(path)
        with patch('retrorecomp.batch._foreign_binary', side_effect=header), \
                patch('retrorecomp.systems.master_system.MasterSystemProfile.convert', side_effect=self.compiler):
            record = convert_batch([selected], self.games_root, emit=lambda _: None)
        self.assertEqual((record['succeeded'], record['failed']), (1, 0))
        self.assertEqual(Path(record['games'][0]['executable']).name, 'Selected' + EXT)

    def test_scoped_inventory_preserves_conflicting_unselected_revision_claims(self):
        first, other = self.item('selected', 1), self.item('other', 2)
        self.output.mkdir(parents=True)
        target = self.output / ('Same title' + EXT)
        original = NATIVE_MAGIC + b' unrelated executable'
        target.write_bytes(original)
        for item in (first, other):
            report = self.output / 'datas/reports' / item.key / 'conversion-report.json'
            report.parent.mkdir(parents=True)
            atomic_json(report, {'executable': target.name,
                'rom': {'sha256': item.sha256, 'name': item.path.name}})
        with patch('retrorecomp.systems.master_system.MasterSystemProfile.convert', side_effect=self.compiler):
            record = convert_batch([first], self.games_root, emit=lambda _: None)
        self.assertEqual(record['succeeded'], 1)
        self.assertNotEqual(Path(record['games'][0]['executable']), target)
        self.assertEqual(target.read_bytes(), original)

    def test_stopping_during_inventory_never_starts_a_compiler(self):
        from retrorecomp.batch import _OutputNames
        item = self.item('selected', 1)
        stop = Event()
        def inspect(*args, **kwargs):
            value = _OutputNames(*args, **kwargs)
            stop.set()
            return value
        with patch('retrorecomp.batch._OutputNames', side_effect=inspect), \
                patch('retrorecomp.systems.master_system.MasterSystemProfile.convert') as compiler:
            record = convert_batch([item], self.games_root, cancel=stop, emit=lambda _: None)
        compiler.assert_not_called()
        self.assertTrue(record['cancelled'])
        self.assertEqual((record['succeeded'], record['pending']), (0, 1))

    def test_a_foreign_target_export_is_never_claimed_for_replacement(self):
        from retrorecomp.batch import _export_records
        item = self.item('foreign', 1)
        self.output.mkdir(parents=True)
        candidate = self.output / ('Same title' + EXT)
        foreign = b'\x7fELF\x02\x01' + bytes(12) + (245 - MACHINE).to_bytes(2, 'little')        # the other of the two
        candidate.write_bytes(foreign + b'[Retro-Recomp]\0' + item.sha256.encode() + b'\0')
        report = self.output / 'datas/reports/foreign/conversion-report.json'
        report.parent.mkdir(parents=True)
        atomic_json(report, {'executable': candidate.name, 'rom': {'sha256': item.sha256}})
        before = candidate.read_bytes()
        self.assertEqual(list(_export_records(self.output)), [])
        self.assertEqual(candidate.read_bytes(), before)

    def test_old_unmarked_exports_are_owned_through_their_reports_only(self):
        # Exports from before receipts and markers (0.2x) can be reconverted
        # from the collection, with the queue's rule: one exact report claim.
        from retrorecomp.batch import reported_owner
        item, other = self.item('old', 1), self.item('other', 2)
        self.output.mkdir(parents=True)
        candidate = self.output / ('Same title' + EXT)
        candidate.write_bytes(NATIVE_MAGIC + b'old runtime without marker')
        report = self.output / 'datas/reports/old/conversion-report.json'
        report.parent.mkdir(parents=True)
        atomic_json(report, {'executable': candidate.name, 'rom': {'sha256': item.sha256}, 'version': '0.22.0'})
        self.assertTrue(reported_owner(candidate, item.sha256))
        self.assertFalse(reported_owner(candidate, other.sha256))
        self.assertFalse(reported_owner(self.output / ('Unreported' + EXT), item.sha256))
        conflict = self.output / 'datas/reports/conflict/conversion-report.json'
        conflict.parent.mkdir(parents=True)
        atomic_json(conflict, {'executable': candidate.name, 'rom': {'sha256': other.sha256}})
        self.assertFalse(reported_owner(candidate, item.sha256))

    def test_cli_accepts_an_unchanged_successful_export(self):
        import RetroRecomp
        item = self.item('current-cli', 1)
        result = {'games': [{'status': 'current', 'executable': str(self.root / 'current-game')}]}
        # Linux: never the real Retro-Anvil install from a test (cli_commands.ensure_build_tools; tests/test_cli.run).
        with patch('sys.argv', ['RetroRecomp.py', 'convert', str(item.path)]), \
                patch('retrorecomp.cli_commands.ensure_build_tools'), \
                patch('RetroRecomp.convert_batch', return_value=result), \
                patch('RetroRecomp.save_game_language'):
            self.assertEqual(RetroRecomp.main(), 0)

    def test_cli_batch_applies_the_shared_base_like_the_window(self):
        # 1.6.1 never asked the base from the command line: a known game was discovered in full there.
        import RetroRecomp
        item = self.item('shared-cli', 1)
        result = {'games': [{'status': 'success', 'system': 'sms', 'sha256': item.sha256,
                             'executable': str(self.root / 'game'), 'imported_hints_rejected': True}],
                  'succeeded': 1, 'requested': 1, 'failed': 0, 'current': 0, 'existing': 0, 'pending': 0}
        key = f'sms:{item.sha256}'
        outcome = {'paths': {key: {'level': 'standard'}}, 'summary': None, 'error': None,
                   'base': {'version': 4, 'games': 1, 'asked': 1, 'error': None}}
        for flag, preference, expected in ((None, {}, True), ('--no-shared-base', {}, False),
                                           (None, {'use_shared_base': False}, False), ('--shared-base', {'use_shared_base': False}, True)):
            argv = ['RetroRecomp.py', 'batch', str(item.path), '--output', str(self.root / 'out')]
            with self.subTest(flag=flag, preference=preference), \
                    patch('sys.argv', argv + ([flag] if flag else [])), \
                    patch('RetroRecomp.load_preferences', return_value=preference), \
                    patch('retrorecomp.cli_commands.ensure_build_tools'), \
                    patch('RetroRecomp.convert_batch', return_value=result) as convert, \
                    patch('RetroRecomp.save_game_language'), \
                    patch('retrorecomp.shared_batch.prepare', return_value=outcome) as prepare, \
                    patch('retrorecomp.online.forget_shared') as forget, \
                    patch('sys.stdout'), patch('sys.stderr'):
                self.assertEqual(RetroRecomp.main(), 0)
                prepare.assert_called_once_with([key], expected, ANY)            # ANY: what says its steps
                self.assertEqual(convert.call_args.kwargs['shared_paths'], outcome['paths'])
                forget.assert_called_once_with([key])

    def test_branded_elf_ownership_requires_one_exact_identity(self):
        from retrorecomp.batch import _embedded_export_identity
        with tempfile.TemporaryDirectory() as folder:
            candidate = Path(folder) / 'Linux game'
            marker = b'[Retro-Recomp]\0'
            candidate.write_bytes(b'\x7fELF' + marker + b'1' * 64 + b'\0')
            self.assertEqual(_embedded_export_identity(candidate), '1' * 64)
            candidate.write_bytes(candidate.read_bytes() + marker + b'2' * 64 + b'\0')
            self.assertIsNone(_embedded_export_identity(candidate))
            candidate.write_bytes(b'not executable' + marker + b'1' * 64 + b'\0')
            self.assertIsNone(_embedded_export_identity(candidate))

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        # Synthetic fixture bytes are not PE files; exercise publication
        # compression separately with a real Windows executable.
        packer = patch('retrorecomp.publishing.compact_executable')
        packer.start()
        self.addCleanup(packer.stop)
        # Match production path resolution even when TEMP uses a Windows 8.3 alias.
        self.root = Path(self.temp.name).resolve()
        self.games_root = self.root / "jeux partagÃƒÆ’Ã‚Â©s"
        self.output = self.games_root / "Master System"

    def item(self, directory, value):
        folder = self.root / directory
        folder.mkdir(exist_ok=True)
        path = folder / "Same title (Europe).sms"
        path.write_bytes(bytes([value]) * 8192)
        return identify(path)

    def compiler(self, path, *, output, title, **options):
        output.mkdir(parents=True, exist_ok=True)
        exe = output / ('Same_title' + EXT)
        exe.write_bytes(path.read_bytes())
        (output / "conversion-report.json").write_text(json.dumps({"executable": exe.name,
            "rom": {"name": path.name},
            "video_model": {"standard": options.get('standard_override') or 'pal'},
            "final_checks": [{"interpreter_percent": 0}], "reference_vdp_trace_match": True}))
        return exe

    def test_console_folder_isolates_same_title_editions_and_deduplicates_exact_rom(self):
        first, second, alias = self.item("one", 1), self.item("two", 2), self.item("alias", 1)
        with patch("retrorecomp.systems.master_system.MasterSystemProfile.convert", side_effect=self.compiler) as compiler:
            record = convert_batch([first, second, alias], self.games_root, emit=lambda text: None)
        self.assertEqual((record["succeeded"], record["duplicates"]), (2, 1))
        self.assertEqual(compiler.call_count, 2)
        self.assertFalse(compiler.call_args.kwargs['publish_result'])
        self.assertFalse(list(self.output.rglob('*.txt')))
        names = {item.sha256: f'Same title (Europe, version {letter}){EXT}'
                 for letter, item in zip('AB', sorted((first, second), key=lambda game: game.sha256))}
        self.assertEqual({p.name for p in self.output.iterdir()}, folder_entries(names.values()))
        for item in (first, second):
            report = self.output / "datas/reports" / item.sha256 / "conversion-report.json"     # its identity (1.15.4)
            self.assertEqual(json.loads(report.read_text())["executable"], names[item.sha256])
        # Reversed order in a later conversion must preserve revision/name pairing.
        with patch('retrorecomp.systems.master_system.MasterSystemProfile.convert', side_effect=self.compiler):
            repeated = convert_batch([second, first], self.games_root, emit=lambda text: None)
        self.assertEqual([Path(game['executable']).name for game in repeated['games']],
                         [names[second.sha256], names[first.sha256]])
        # Regenerating only one edition must not discard its region/version label.
        with patch('retrorecomp.systems.master_system.MasterSystemProfile.convert', side_effect=self.compiler):
            alone = convert_batch([first], self.games_root, emit=lambda text: None)
        self.assertEqual(Path(alone['games'][0]['executable']).name, names[first.sha256])
        self.assertEqual({path.name for path in exports(self.output)}, set(names.values()))

    def test_a_packing_notice_reaches_the_conversion_log_once(self):
        # UPX could not pack and test the game (Linux): the log the interface shows says so, once.
        item = self.item("one", 1)
        notice = 'UPX 5.3.0 could not pack and verify the executable (test). It is published unpacked.'
        def compact(staged, emit=None):
            emit(notice)
        def convert(said_during_conversion):
            def compile(path, **options):
                if said_during_conversion:    # a console that packs while converting (Neo Geo, CPS-1)
                    options['emit'](notice)
                return self.compiler(path, **options)
            log = []
            with patch("retrorecomp.systems.master_system.MasterSystemProfile.convert", side_effect=compile), \
                    patch('retrorecomp.publishing.compact_executable', side_effect=compact):
                record = convert_batch([item], self.games_root, emit=log.append, force=True)
            self.assertEqual(record["succeeded"], 1)
            return [line for line in log if notice in line]
        self.assertEqual(convert(False), [f'{item.title}: {notice}'])
        self.assertEqual(convert(True), [f'[1/1 - {item.title}] {notice}'])

    def test_a_game_whose_every_route_is_still_is_delivered_and_said_so_in_the_report_the_log_and_the_row(self):
        item = self.item("one", 1)
        moving, log = {'last': 3500}, []

        def compile(path, **options):
            executable = self.compiler(path, **options)
            report_path = options['output'] / 'conversion-report.json'
            report = json.loads(report_path.read_text())
            report['final_checks'] = [{'scenario': name, 'interpreter_percent': 97.0, 'liveness': {
                'frames': 3600, 'distinct_pictures': 2, 'last_picture_change_frame': moving['last']}} for name in ('demo', 'play')]
            report['route_warnings'] = ['demo: kept']
            report_path.write_text(json.dumps(report))
            return executable

        def convert():
            log.clear()
            with patch("retrorecomp.systems.master_system.MasterSystemProfile.convert", side_effect=compile):
                record = convert_batch([item], self.games_root, emit=log.append, force=True)
            self.assertEqual(record['succeeded'], 1)
            return record['games'][0], json.loads(Path(record['games'][0]['report']).read_text(encoding='utf-8'))
        row, report = convert()
        self.assertNotIn('route_verdict', row)
        self.assertEqual(report['route_warnings'], ['demo: kept'])
        moving['last'] = 9
        row, report = convert()
        self.assertEqual(row['route_verdict'], {'kind': 'still', 'routes': 2, 'interpreted_percent': 97.0})
        self.assertEqual(report['route_verdict'], row['route_verdict'])
        self.assertEqual(report['route_warnings'][0], 'demo: kept')
        self.assertEqual([line for line in log if 'Check this game' in line], [f"{item.title}: {report['route_warnings'][1]}"])

    def test_failure_preserves_previous_executable_and_next_rom_still_runs(self):
        first, second = self.item("one", 1), self.item("two", 2)
        self.output.mkdir(parents=True)
        old = self.output / (first.key+('' + EXT))
        old.write_bytes(b"previous good executable")
        def compile(path, **options):
            if path == first.path:
                raise ConversionError("Invalid encoding")
            return self.compiler(path, **options)
        with patch("retrorecomp.systems.master_system.MasterSystemProfile.convert", side_effect=compile):
            result = convert_batch([first, second], self.games_root, emit=lambda text: None)
        self.assertEqual((result["failed"], result["succeeded"]), (1, 1))
        self.assertEqual(old.read_bytes(), b"previous good executable")
        # Each game's log (datas/logs/conversions, 4 December 2026): the failed one keeps its message and its trace,
        # and the record names the file; the trace never stays in the record.
        failed, made = (next(row for row in result["games"] if row["rom"] == str(item.path)) for item in (first, second))
        text = Path(failed["conversion_log"]).read_text(encoding="utf-8")
        self.assertIn("Result: error: Invalid encoding", text)
        self.assertIn("Traceback (most recent call last):", text)
        self.assertNotIn("_trace", failed)
        self.assertIn("Result: success", Path(made["conversion_log"]).read_text(encoding="utf-8"))

    def test_a_game_the_bundled_knowledge_holds_gets_the_quick_check(self):
        item = self.item('known', 1)
        seen = []
        def compile(path, **options):
            seen.append(options.get('scan_level'))
            return self.compiler(path, **options)
        with patch('retrorecomp.knowledge_exchange._bundled', return_value={'rom_entries': [[512]]}), patch('retrorecomp.knowledge_document._bundled', return_value={'rom_entries': [[512]]}), \
                patch('retrorecomp.systems.master_system.MasterSystemProfile.convert', side_effect=compile):
            record = convert_batch([item], self.games_root, emit=lambda text: None)
        self.assertEqual((record['succeeded'], seen), (1, ['quick']))
        # Not qualified in the base, or a deeper level asked: a real discovery.
        seen.clear()
        other = self.item('unknown', 2)
        with patch('retrorecomp.knowledge_exchange._bundled', return_value={}), patch('retrorecomp.knowledge_document._bundled', return_value={}), \
                patch('retrorecomp.systems.master_system.MasterSystemProfile.convert', side_effect=compile):
            convert_batch([other], self.games_root, emit=lambda text: None)
        self.assertEqual(seen, [None])

    def test_a_failed_quick_check_from_the_bundled_knowledge_discovers_in_full(self):
        item = self.item('known', 1)
        seen = []
        def compile(path, **options):
            seen.append(options.get('scan_level'))
            if options.get('scan_level') == 'quick':
                raise ConversionError('quick routes failed')
            return self.compiler(path, **options)
        with patch('retrorecomp.knowledge_exchange._bundled', return_value={'rom_entries': [[512]]}), patch('retrorecomp.knowledge_document._bundled', return_value={'rom_entries': [[512]]}), \
                patch('retrorecomp.systems.master_system.MasterSystemProfile.convert', side_effect=compile):
            record = convert_batch([item], self.games_root, emit=lambda text: None)
        self.assertEqual((record['succeeded'], seen), (1, ['quick', None]))

    def test_stop_waits_for_current_game_and_changed_rom_is_refused(self):
        first, second = self.item("one", 1), self.item("two", 2)
        stop = Event()
        def event(kind, index, value):
            if kind == "result":
                stop.set()
        with patch("retrorecomp.systems.master_system.MasterSystemProfile.convert", side_effect=self.compiler) as compiler:
            result = convert_batch([first, second], self.games_root, cancel=stop, on_event=event, emit=lambda text: None)
        self.assertEqual(compiler.call_count, 1)
        self.assertTrue(result["cancelled"])
        self.assertEqual(result["pending"], 1)
        first.path.write_bytes(bytes([9])*8192)
        with patch("retrorecomp.systems.master_system.MasterSystemProfile.convert", side_effect=AssertionError("modified ROM must not compile")):
            result = convert_batch([first], self.games_root, emit=lambda text: None)
        self.assertEqual(result["failed"], 1)

    def test_parallel_batch_overlaps_mixed_consoles_and_reserves_same_title_names(self):
        first, second = self.item('one', 1), self.item('two', 2)
        gear = self.root / 'Same title.gg'
        gear.write_bytes(bytes(32768))
        third = identify(gear)
        rendezvous = Barrier(3)

        def compile(path, **options):
            rendezvous.wait(timeout=5)  # All three conversions must overlap.
            return self.compiler(path, **options)

        with patch('retrorecomp.systems.master_system.MasterSystemProfile.convert', side_effect=compile), \
                patch('retrorecomp.systems.game_gear.GameGearProfile.convert', side_effect=compile):
            record = convert_batch([first, second, third], self.games_root,
                                   jobs=3, emit=lambda text: None)
        self.assertEqual(record['succeeded'], 3)
        self.assertEqual(record['jobs'], 3)
        self.assertEqual([game['sha256'] for game in record['games']],
                         [first.sha256, second.sha256, third.sha256])
        self.assertEqual([Path(game['executable']).name for game in record['games']],
                         [f'Same title (Europe, version {"A" if first.sha256 < second.sha256 else "B"}){EXT}',
                          f'Same title (Europe, version {"A" if second.sha256 < first.sha256 else "B"}){EXT}',
                          ('Same title' + EXT)])
        self.assertEqual({Path(game['executable']).parent.name for game in record['games']},
                         {'Master System', 'Game Gear'})

    def test_parallel_stop_finishes_started_games_without_launching_next(self):
        items = [self.item(str(index), index) for index in range(1, 4)]
        stop = Event()
        rendezvous = Barrier(2)
        starts = []

        def event(kind, index, value):
            if kind == 'start':
                starts.append(index)
                if len(starts) == 2:
                    stop.set()

        def compile(path, **options):
            rendezvous.wait(timeout=5)
            return self.compiler(path, **options)

        with patch('retrorecomp.systems.master_system.MasterSystemProfile.convert', side_effect=compile) as compiler:
            record = convert_batch(items, self.games_root, jobs=2, cancel=stop,
                                   on_event=event, emit=lambda text: None)
        self.assertEqual(compiler.call_count, 2)
        self.assertEqual(starts, [0, 1])
        self.assertEqual((record['succeeded'], record['pending'], record['cancelled']), (2, 1, True))

    def test_a_console_with_its_own_number_runs_as_a_group_of_the_real_batch_with_one_summary(self):
        from retrorecomp.queue_state import convert_in_groups
        from threading import Barrier, BrokenBarrierError, Lock
        import time
        sms = [self.item(str(index), index) for index in range(1, 4)]
        gear = []
        for value in (1, 2):
            path = self.root / f'Gear {value}.gg'
            path.write_bytes(bytes([value]) * 32768)
            gear.append(identify(path))
        queue = [sms[0], gear[0], sms[1], gear[1], sms[2]]
        lock, active, peak, together = Lock(), {'sms': 0, 'gg': 0}, {'sms': 0, 'gg': 0}, []
        events = []
        # The three Master System games meet at a barrier, so their overlap does not depend on how busy the PC is:
        # a pool that ran fewer than three at once leaves the barrier broken after its timeout and the peak below 3.
        meet = Barrier(3, timeout=10)

        def compile(console):
            def run(path, **options):
                with lock:
                    active[console] += 1
                    peak[console] = max(peak[console], active[console])
                    together.append(active['sms'] and active['gg'])
                if console == 'sms':
                    try:
                        meet.wait()
                    except BrokenBarrierError:
                        pass
                time.sleep(0.15)
                with lock:
                    active[console] -= 1
                return self.compiler(path, **options)
            return run

        with patch('retrorecomp.systems.master_system.MasterSystemProfile.convert', side_effect=compile('sms')), \
                patch('retrorecomp.systems.game_gear.GameGearProfile.convert', side_effect=compile('gg')):
            record = convert_in_groups(queue, self.games_root, jobs=3, per_console={'gg': 1},
                                       on_event=lambda *event: events.append(event), emit=lambda text: None)
        self.assertEqual((record['succeeded'], record['requested'], record['jobs']), (5, 5, 3))
        self.assertEqual([game['sha256'] for game in record['games']], [item.sha256 for item in queue])
        # Master System keeps the shared 3; Game Gear, set to 1, never overlaps itself. 3 + 1 > 3,
        # so the two groups do not run together.
        self.assertEqual(peak, {'sms': 3, 'gg': 1})
        self.assertFalse(any(together))
        self.assertEqual(sorted(index for kind, index, _ in events if kind == 'result'), [0, 1, 2, 3, 4])
        saved = json.loads((self.games_root / 'datas/Retro-Recomp-batch.json').read_text(encoding='utf-8'))
        self.assertEqual((saved['succeeded'], len(saved['games'])), (5, 5))

    def test_groups_that_fit_under_the_shared_value_run_together(self):
        from retrorecomp.queue_state import convert_in_groups
        from threading import Lock
        import time
        sms = [self.item(str(index), index) for index in range(1, 3)]
        path = self.root / 'Gear 1.gg'
        path.write_bytes(bytes([1]) * 32768)
        gear = identify(path)
        lock, active, together = Lock(), {'sms': 0, 'gg': 0}, []

        def compile(console):
            def run(path, **options):
                with lock:
                    active[console] += 1
                    together.append(bool(active['sms'] and active['gg']))
                time.sleep(0.2)
                with lock:
                    active[console] -= 1
                return self.compiler(path, **options)
            return run

        with patch('retrorecomp.systems.master_system.MasterSystemProfile.convert', side_effect=compile('sms')), \
                patch('retrorecomp.systems.game_gear.GameGearProfile.convert', side_effect=compile('gg')):
            record = convert_in_groups([sms[0], gear, sms[1]], self.games_root, jobs=3, per_console={'gg': 1},
                                       emit=lambda text: None)
        self.assertEqual(record['succeeded'], 3)
        # 2 Master System workers + 1 Game Gear worker fit in 3.
        self.assertTrue(any(together))

    def test_identical_bytes_under_a_sequel_name_reports_the_actual_source(self):
        first_path = self.root / 'Strider.sms'
        sequel_path = self.root / 'Strider II.sms'
        first_path.write_bytes(bytes([7]) * 8192)
        sequel_path.write_bytes(first_path.read_bytes())
        first, sequel = identify(first_path), identify(sequel_path)
        with patch('retrorecomp.systems.master_system.MasterSystemProfile.convert', side_effect=self.compiler) as compiler:
            record = convert_batch([first, sequel], self.games_root, jobs=2,
                                   emit=lambda message: None)
        self.assertEqual(compiler.call_count, 1)
        self.assertEqual((record['succeeded'], record['duplicates']), (1, 1))
        self.assertEqual(record['games'][1]['duplicate_of'], 'Strider')
        self.assertEqual({path.name for path in exports(self.output)}, {('Strider' + EXT)})
        with patch('retrorecomp.systems.master_system.MasterSystemProfile.convert',
                   side_effect=AssertionError('Do not relabel identical ROM bytes')):
            again = convert_batch([sequel], self.games_root, emit=lambda message: None)
        self.assertEqual(again['games'][0]['duplicate_of'], 'Strider')

    def test_waiting_duplicate_does_not_block_an_unrelated_parallel_conversion(self):
        first, alias, other = self.item('first', 1), self.item('alias', 1), self.item('other', 2)
        rendezvous = Barrier(2)

        def compile(path, **options):
            # Only different ROMs may enter the compiler, and both must overlap.
            self.assertNotEqual(path, alias.path)
            rendezvous.wait(timeout=5)
            return self.compiler(path, **options)

        with patch('retrorecomp.systems.master_system.MasterSystemProfile.convert', side_effect=compile) as compiler:
            record = convert_batch([first, alias, other], self.games_root, jobs=2,
                                   emit=lambda message: None)
        self.assertEqual(compiler.call_count, 2)
        self.assertEqual((record['succeeded'], record['duplicates'], record['failed']), (2, 1, 0))
        self.assertEqual([entry['status'] for entry in record['games']], ['success', 'duplicate', 'success'])

    def test_waiting_duplicate_can_retry_after_the_first_copy_fails(self):
        first, alias, other = self.item('first', 1), self.item('alias', 1), self.item('other', 2)
        other_started = Event()

        def compile(path, **options):
            if path == first.path:
                self.assertTrue(other_started.wait(timeout=5))
                raise ConversionError('Authored first attempt failure')
            if path == other.path:
                other_started.set()
            return self.compiler(path, **options)

        with patch('retrorecomp.systems.master_system.MasterSystemProfile.convert', side_effect=compile) as compiler:
            record = convert_batch([first, alias, other], self.games_root, jobs=2,
                                   emit=lambda message: None)
        self.assertEqual(compiler.call_count, 3)
        self.assertEqual((record['succeeded'], record['duplicates'], record['failed']), (2, 0, 1))
        self.assertEqual([entry['status'] for entry in record['games']], ['error', 'success', 'success'])

    def test_distinct_region_editions_use_their_source_labels(self):
        paths = [self.root / f'Game ({region}).sms' for region in ('USA', 'Europe')]
        for value, path in enumerate(paths, 1):
            path.write_bytes(bytes([value]) * 8192)
        with patch('retrorecomp.systems.master_system.MasterSystemProfile.convert', side_effect=self.compiler):
            record = convert_batch([identify(path) for path in paths], self.games_root,
                                   jobs=2, emit=lambda message: None)
        self.assertEqual([Path(game['executable']).name for game in record['games']],
                         [('Game (USA)' + EXT), ('Game (Europe)' + EXT)])

    def test_disabling_overwrite_skips_a_finished_game_without_touching_its_executable(self):
        item = self.item('one', 1)
        with patch('retrorecomp.systems.master_system.MasterSystemProfile.convert', side_effect=self.compiler):
            first = convert_batch([item], self.games_root, emit=lambda message: None)
        executable = Path(first['games'][0]['executable'])
        before = executable.read_bytes()
        with patch('retrorecomp.systems.master_system.MasterSystemProfile.convert',
                   side_effect=AssertionError('Existing game must not be recompiled')):
            record = convert_batch([item], self.games_root, overwrite=False,
                                   emit=lambda message: None)
        self.assertEqual((record['existing'], record['succeeded'], record['failed']), (1, 0, 0))
        self.assertEqual(record['games'][0]['executable'], str(executable))
        self.assertEqual(executable.read_bytes(), before)

    def test_report_write_failure_does_not_replace_a_working_game(self):
        item = self.item("one", 1)
        self.output.mkdir(parents=True)
        old = self.output / (item.key+('' + EXT))
        old.write_bytes(b"previous good executable")
        def write_report(path, value):
            if path.name == "conversion-report.json":
                raise PermissionError("report is locked")
            return atomic_json(path, value)
        with patch("retrorecomp.systems.master_system.MasterSystemProfile.convert", side_effect=self.compiler), patch("retrorecomp.batch.atomic_json", side_effect=write_report):
            result = convert_batch([item], self.games_root, emit=lambda text: None)
        self.assertEqual(result["failed"], 1)
        self.assertEqual(old.read_bytes(), b"previous good executable")

    def test_readable_names_preserve_unicode_and_obey_windows_rules(self):
        self.assertEqual(executable_name('Buggy Run'), ('Buggy Run' + EXT))
        self.assertEqual(executable_name('ÃƒÆ’Ã¢â‚¬Â°tÃƒÆ’Ã‚Â© : test? '), ('ÃƒÆ’Ã¢â‚¬Â°tÃƒÆ’Ã‚Â© _ test_' + EXT))
        self.assertEqual(executable_name('CON'), ('_CON' + EXT))
        self.assertEqual(executable_name('LPT1.foo'), ('_LPT1.foo' + EXT))

    def test_unknown_file_is_preserved_and_legacy_export_is_removed_without_archive(self):
        item = self.item('one', 1)
        self.output.mkdir(parents=True)
        unrelated = self.output / ('Same title' + EXT)
        unrelated.write_bytes(b'unrelated program')
        legacy = self.output / (item.key + ('' + EXT))
        legacy.write_bytes(b'old generated version')
        reports = self.output / 'datas/reports' / item.key
        reports.mkdir(parents=True)
        (reports / 'conversion-report.json').write_text(json.dumps({
            'executable': legacy.name, 'rom': {'sha256': item.sha256}}))
        with patch('retrorecomp.systems.master_system.MasterSystemProfile.convert', side_effect=self.compiler):
            result = convert_batch([item], self.games_root, emit=lambda text: None)
        self.assertEqual(result['succeeded'], 1)
        self.assertEqual(Path(result['games'][0]['executable']).name, ('Same title (2)' + EXT))
        self.assertEqual(unrelated.read_bytes(), b'unrelated program')
        self.assertFalse(legacy.exists())
        self.assertFalse((self.output / 'datas/previous-executables').exists())

    def test_renamed_game_replaces_its_previous_export_without_keeping_copies(self):
        item = self.item('one', 1)
        with patch('retrorecomp.systems.master_system.MasterSystemProfile.convert', side_effect=self.compiler):
            convert_batch([item], self.games_root, emit=lambda text: None)
            item.title = 'New game title'
            result = convert_batch([item], self.games_root, emit=lambda text: None)
        self.assertEqual(result['succeeded'], 1)
        self.assertEqual({p.name for p in exports(self.output)}, {('New game title' + EXT)})
        self.assertFalse((self.output / 'datas/previous-executables').exists())

    def test_old_revision_report_cannot_claim_current_branded_export_or_source_name(self):
        from retrorecomp.batch import _OutputNames
        item = self.item('current', 1)
        old = self.item('old', 2)
        self.output.mkdir(parents=True)
        target = self.output / ('Same title' + EXT)
        target.write_bytes((NATIVE_MAGIC + b'\x00[Retro-Recomp]\x00') + item.sha256.encode('ascii') + b'\x00')
        for key, identity, source in (('current', item.sha256, item.path.name),
                                      ('old', old.sha256, 'cartridge.bin')):
            report = self.output / 'datas/reports' / key / 'conversion-report.json'
            report.parent.mkdir(parents=True)
            report.write_text(json.dumps({'executable': target.name,
                'rom': {'sha256': identity, 'name': source}}))
        names = _OutputNames(self.output)
        self.assertEqual(names.owners[target.name.casefold()], {item.sha256})
        self.assertTrue(names.same_source_name(item, target))
        with patch('retrorecomp.systems.master_system.MasterSystemProfile.convert', side_effect=self.compiler):
            result = convert_batch([item], self.games_root, emit=lambda text: None)
        self.assertEqual((result['succeeded'], result['duplicates']), (1, 0))
        self.assertEqual(Path(result['games'][0]['executable']), target)
        self.assertEqual({p.name for p in exports(self.output)}, {target.name})

    def test_conflicting_reports_do_not_claim_an_unbranded_file(self):
        from retrorecomp.batch import _OutputNames
        first, second = self.item('first', 1), self.item('second', 2)
        self.output.mkdir(parents=True)
        target = self.output / ('Same title' + EXT)
        original = (NATIVE_MAGIC + b' unrelated executable')
        target.write_bytes(original)
        for item in (first, second):
            report = self.output / 'datas/reports' / item.key / 'conversion-report.json'
            report.parent.mkdir(parents=True)
            report.write_text(json.dumps({'executable': target.name,
                'rom': {'sha256': item.sha256, 'name': item.path.name}}))
        names = _OutputNames(self.output)
        reserved, previous = names.reserve(first)
        self.assertNotEqual(reserved, target)
        self.assertNotIn(target, previous)
        self.assertEqual(target.read_bytes(), original)

    def test_missing_reports_recover_embedded_rom_identity(self):
        first, second = self.item('one', 1), self.item('two', 2)
        self.output.mkdir(parents=True)
        # Authored binary fixtures model the runtime's brand/identity strings.
        def generated(item):
            # Real EXEs also contain ABI/build hashes; only the adjacent
            # branded cartridge marker identifies the game after report loss.
            return ((NATIVE_MAGIC + b'\x00[Retro-Recomp]\x00') + item.sha256.encode('ascii') + b'\x00' +
                    b'authored state ABI\x00' + b'1' * 64 + b'\x00')
        base = self.output / ('Same title' + EXT)
        base.write_bytes(generated(first))
        revision = self.output / ('Same title (2)' + EXT)
        revision.write_bytes(generated(second))
        duplicate = self.output / ('Same title (3)' + EXT)
        duplicate.write_bytes(generated(first))
        with patch('retrorecomp.systems.master_system.MasterSystemProfile.convert', side_effect=self.compiler):
            result = convert_batch([second, first], self.games_root, emit=lambda text: None)
        # Each edition keeps the executable it had (Arthur, 21 December 2026: no rename on a reconversion); up to 1.15.6 both
        # were renamed « Same title (Europe, version A/B) ».
        names = {first.sha256: 'Same title' + EXT, second.sha256: 'Same title (2)' + EXT}
        self.assertEqual([Path(game['executable']).name for game in result['games']],
                         [names[second.sha256], names[first.sha256]])
        self.assertEqual(result['succeeded'], 2)
        # no report names the third: it may be a copy the player pasted (player_copies), so it stays
        self.assertEqual({p.name for p in exports(self.output)}, {*names.values(), duplicate.name})

    def test_embedded_hash_without_runtime_brand_does_not_claim_an_unknown_file(self):
        item = self.item('one', 1)
        self.output.mkdir(parents=True)
        unknown = self.output / ('Same title' + EXT)
        original = (NATIVE_MAGIC + b'\x00') + item.sha256.encode('ascii') + b'\x00'
        unknown.write_bytes(original)
        with patch('retrorecomp.systems.master_system.MasterSystemProfile.convert', side_effect=self.compiler):
            result = convert_batch([item], self.games_root, emit=lambda text: None)
        self.assertEqual(Path(result['games'][0]['executable']).name, ('Same title (2)' + EXT))
        self.assertEqual(unknown.read_bytes(), original)

    def test_single_rom_default_uses_the_shared_folder_and_keeps_custom_options(self):
        item = self.item('one', 1)
        import retrorecomp.core as core
        with patch('retrorecomp.core.games_root', return_value=self.games_root), \
                patch('retrorecomp.systems.master_system.MasterSystemProfile.convert', side_effect=self.compiler) as compiler:
            executable = core.convert(item.path, title='Custom title', frames=5, passes=2,
                                      online_cover=False, use_cover=False, icon_tags=False)
        self.assertEqual(executable, self.output / ('Custom title' + EXT))
        self.assertEqual(compiler.call_args.kwargs['frames'], 5)
        self.assertEqual(compiler.call_args.kwargs['passes'], 2)
        self.assertFalse(compiler.call_args.kwargs['icon_tags'])
        self.assertEqual({p.name for p in self.output.iterdir()}, folder_entries({'Custom title'+EXT}))

    def test_each_rom_keeps_its_own_video_override_in_a_mixed_batch(self):
        first, second = self.item('one', 1), self.item('two', 2)
        self.assertEqual((first.system, first.video_hint), ('sms', 'pal'))
        first.standard_override = 'ntsc'
        with patch('retrorecomp.systems.master_system.MasterSystemProfile.convert',
                   side_effect=self.compiler) as compiler:
            record = convert_batch([first, second], self.games_root, emit=lambda text: None)
        self.assertEqual(record['succeeded'], 2)
        self.assertEqual([game['video_standard'] for game in record['games']], ['ntsc', 'pal'])
        self.assertEqual(compiler.call_args_list[0].kwargs['standard_override'], 'ntsc')
        self.assertNotIn('standard_override', compiler.call_args_list[1].kwargs)

    def test_deep_game_boy_validation_only_reaches_its_console(self):
        sms = self.item('sms', 1)
        gg = self.root / 'Authored.gg'
        gg.write_bytes(bytes(32768))
        gb = self.root / 'Authored.gb'
        gb.write_bytes(bytes(32768))
        with patch('retrorecomp.systems.master_system.MasterSystemProfile.convert', side_effect=self.compiler) as sms_compiler, \
                patch('retrorecomp.systems.game_gear.GameGearProfile.convert', side_effect=self.compiler) as gg_compiler, \
                patch('retrorecomp.systems.game_boy.GameBoyProfile.convert', side_effect=self.compiler) as gb_compiler:
            record = convert_batch([sms, identify(gg), identify(gb)], self.games_root,
                                   gb_deep_validation=True, emit=lambda text: None)
        self.assertEqual(record['succeeded'], 3)
        self.assertNotIn('gb_deep_validation', sms_compiler.call_args.kwargs)
        self.assertNotIn('gb_deep_validation', gg_compiler.call_args.kwargs)
        self.assertTrue(gb_compiler.call_args.kwargs['gb_deep_validation'])
        self.assertNotIn('gb_parallel_games', sms_compiler.call_args.kwargs)
        self.assertNotIn('gb_parallel_games', gg_compiler.call_args.kwargs)
        self.assertEqual(gb_compiler.call_args.kwargs['gb_parallel_games'], 1)

    def test_advanced_md_scan_is_filtered_out_of_other_console_compilers(self):
        from tests.test_console16 import md, snes
        master = self.item('sms', 1)
        genesis = self.root / 'Authored.md'
        genesis.write_bytes(md(b'U'))
        super_nintendo = self.root / 'Authored.sfc'
        super_nintendo.write_bytes(snes())
        with patch('retrorecomp.systems.master_system.MasterSystemProfile.convert', side_effect=self.compiler) as sms_compiler, \
                patch('retrorecomp.systems.console16.MegaDriveProfile.convert', side_effect=self.compiler) as md_compiler, \
                patch('retrorecomp.systems.console16.SnesProfile.convert', side_effect=self.compiler) as snes_compiler:
            record = convert_batch([master, identify(genesis), identify(super_nintendo)], self.games_root,
                                   md_advanced_scan=True, emit=lambda text: None)
        self.assertEqual(record['succeeded'], 3)
        self.assertNotIn('md_advanced_scan', sms_compiler.call_args.kwargs)
        # Both 16-bit compilers share the long pseudo-random routes.
        self.assertTrue(snes_compiler.call_args.kwargs['md_advanced_scan'])
        self.assertTrue(md_compiler.call_args.kwargs['md_advanced_scan'])
        # The former switch means the thorough level; standard sends no level.
        self.assertEqual(md_compiler.call_args.kwargs['scan_level'], 'thorough')
        self.assertNotIn('scan_level', sms_compiler.call_args.kwargs)

    def test_scan_levels_passes_and_frames_resolve_per_console(self):
        from tests.test_console16 import md, snes
        master = self.item('sms', 1)
        genesis = self.root / 'Authored.md'
        genesis.write_bytes(md(b'U'))
        super_nintendo = self.root / 'Authored.sfc'
        super_nintendo.write_bytes(snes())
        items = [master, identify(genesis), identify(super_nintendo)]
        console_scan = {'md': {'level': 'extended', 'passes': 2}, 'sms': {'frames': 1800},
                        'bogus': {'level': 'thorough'}}
        patches = (patch('retrorecomp.systems.master_system.MasterSystemProfile.convert', side_effect=self.compiler),
                   patch('retrorecomp.systems.console16.MegaDriveProfile.convert', side_effect=self.compiler),
                   patch('retrorecomp.systems.console16.SnesProfile.convert', side_effect=self.compiler))
        with patches[0] as sms_compiler, patches[1] as md_compiler, patches[2] as snes_compiler:
            record = convert_batch(items, self.games_root, console_scan=console_scan, passes=3, frames=3600,
                                   emit=lambda text: None)
        self.assertEqual(record['succeeded'], 3)
        for compiler in (sms_compiler, md_compiler, snes_compiler):
            self.assertNotIn('console_scan', compiler.call_args.kwargs)
        md_kwargs = md_compiler.call_args.kwargs
        self.assertEqual((md_kwargs['scan_level'], md_kwargs['passes'], md_kwargs['frames'], md_kwargs['md_advanced_scan']),
                         ('extended', 2, 3600, True))
        snes_kwargs = snes_compiler.call_args.kwargs
        self.assertEqual((snes_kwargs['passes'], snes_kwargs['frames'], snes_kwargs['md_advanced_scan']), (3, 3600, False))
        self.assertNotIn('scan_level', snes_kwargs)
        sms_kwargs = sms_compiler.call_args.kwargs
        self.assertEqual((sms_kwargs['passes'], sms_kwargs['frames']), (3, 1800))
        self.assertNotIn('scan_level', sms_kwargs)
        # A batch-wide level overrides the saved entries; quick runs one capped pass.
        with patches[0] as sms_compiler, patches[1] as md_compiler, patches[2] as snes_compiler:
            convert_batch(items, self.games_root, console_scan=console_scan, scan_level='quick', passes=3,
                          frames=3600, force=True, emit=lambda text: None)
        for compiler, frames in ((sms_compiler, 1800), (md_compiler, 1200), (snes_compiler, 1200)):
            kwargs = compiler.call_args.kwargs
            self.assertEqual((kwargs['scan_level'], kwargs['passes'], kwargs['frames']), ('quick', 1, frames))

    def test_advanced_nes_scan_is_filtered_out_of_other_console_compilers(self):
        from tests.test_nes import cartridge
        master=self.item('sms',1)
        path=self.root/'Authored.nes';path.write_bytes(cartridge())
        with patch('retrorecomp.systems.master_system.MasterSystemProfile.convert',side_effect=self.compiler) as sega, \
                patch('retrorecomp.systems.nes.NesProfile.convert',side_effect=self.compiler) as nes:
            record=convert_batch([master,identify(path)],self.games_root,
                nes_advanced_scan=True,emit=lambda _message:None)
        self.assertEqual(record['succeeded'],2)
        self.assertNotIn('nes_advanced_scan',sega.call_args.kwargs)
        self.assertTrue(nes.call_args.kwargs['nes_advanced_scan'])

    def test_mixed_folders_route_by_console_and_report_unknown_without_touching_sources(self):
        source = self.root / 'incoming'
        source.mkdir()
        sms = source / 'Same title.sms'
        sms.write_bytes(bytes(8192))
        gg = source / 'Same title.gg'
        game_gear = bytearray(32768)
        game_gear[0x7ff0:0x7ff8] = b'TMR SEGA'
        game_gear[0x7fff] = 0x70
        gg.write_bytes(game_gear)
        other = source / 'Other game.a26'
        other.write_bytes(b'GBA' + bytes(100))
        (source / 'notes.txt').write_text('Ignore this documentation.')
        (source / 'README.md').write_text('Also ignore this Markdown file.')
        before = {path: path.read_bytes() for path in (sms, gg, other)}
        paths = discover_roms(source)
        self.assertEqual(paths, [other, gg, sms])
        with patch('retrorecomp.systems.master_system.MasterSystemProfile.convert', side_effect=self.compiler), \
                patch('retrorecomp.systems.game_gear.GameGearProfile.convert', side_effect=self.compiler):
            record = convert_batch([identify(path) for path in paths], self.games_root,
                                   emit=lambda text: None)
        self.assertEqual((record['succeeded'], record['unrecognized'], record['failed']), (2, 1, 0))
        self.assertEqual({path.parent.name for path in self.games_root.rglob(('Same title' + EXT))},
                         {'Master System', 'Game Gear'})
        self.assertEqual(before, {path: path.read_bytes() for path in before})

    def test_ambiguous_bin_requires_explicit_console_choice(self):
        path = self.root / 'Headerless.bin'
        path.write_bytes(bytes(8192))
        self.assertTrue(identify(path).unknown)
        item = identify(path, 'sms')
        self.assertEqual((item.system, item.selected_system, item.error), ('sms', 'sms', ''))
        self.assertEqual(system_output(self.games_root, 'gb'), self.games_root / 'Game Boy')

        identified = bytearray(32768)
        identified[0x7ff0:0x7ff8] = b'TMR SEGA'
        identified[0x7fff] = 0x70
        path.write_bytes(identified)
        self.assertEqual(identify(path).system, 'gg')
        self.assertTrue(identify(path, 'sms').skipped)

        named = self.root / 'Clearly Game Gear.gg'
        named.write_bytes(identified)
        mismatch = identify(named, 'sms')
        self.assertEqual((mismatch.system, mismatch.skipped, mismatch.unknown), ('gg', True, False))

        game_boy = bytearray(32768)
        game_boy[0x134:0x13a] = b'SAMPLE'
        checksum = 0
        for value in game_boy[0x134:0x14d]:
            checksum = (checksum - value - 1) & 0xff
        game_boy[0x14d] = checksum
        path.write_bytes(game_boy)
        self.assertEqual(identify(path).system, 'gb')

    def test_sega_header_overrides_misnamed_extensions_and_zipped_members(self):
        from zipfile import ZipFile
        game_gear = bytearray(65536)
        game_gear[0x7ff0:0x7ff8] = b'TMR SEGA'
        game_gear[0x7fff] = 0x70
        path = self.root / 'Misnamed.sms'
        path.write_bytes(game_gear)
        self.assertEqual(identify(path).system, 'gg')
        mismatch = identify(path, 'sms')
        self.assertEqual((mismatch.system, mismatch.skipped, mismatch.unknown), ('gg', True, False))
        original = path.read_bytes()
        archive = self.root / 'Misnamed.zip'
        with ZipFile(archive, 'w') as zipped:
            zipped.writestr('Misnamed.sms', game_gear)
        self.assertEqual(identify(archive).system, 'gg')
        self.assertTrue(identify(archive, 'sms').skipped)
        # Account for an optional copier header and a ROM bigger than the
        # limited identification read; headerless games keep their extension.
        path.write_bytes(bytes(512) + game_gear)
        self.assertEqual(identify(path).system, 'gg')
        game_gear[0x7fff] = 0x40
        sms = self.root / 'Misnamed.gg'
        sms.write_bytes(game_gear)
        self.assertEqual(identify(sms).system, 'sms')
        path.write_bytes(bytes(8192))
        self.assertEqual(identify(path).system, 'sms')
        path.write_bytes(original)
        self.assertEqual(path.read_bytes(), original)


class CommandLineLanguageTests(unittest.TestCase):
    """`RetroRecomp.py batch` and `convert` without --language keep the language a console folder's games already use."""

    def run_main(self, command, output, language=None, preference=None):
        import RetroRecomp
        from retrorecomp.batch import BatchItem
        from retrorecomp.paths import save_game_language
        rom = output.parent / 'game.sms'
        rom.write_bytes(b'rom')
        item = BatchItem(path=rom, system='sms', sha256='0' * 64, title='Game')
        folder = system_output(output, 'sms')
        folder.mkdir(parents=True, exist_ok=True)
        seen = []

        def convert(items, destination, **options):
            seen.append(options['language'])
            save_game_language(folder, options['language'])   # what batch.py does for each game it reaches
            return {'games': [{'status': 'success', 'system': 'sms', 'sha256': item.sha256,
                               'executable': str(folder / 'Game.exe')}],
                    'succeeded': 1, 'requested': 1, 'failed': 0, 'current': 0, 'existing': 0, 'pending': 0}
        argv = ['RetroRecomp.py', command, str(rom), '--output', str(output)] + (['--language', language] if language else [])
        outcome = {'paths': {}, 'summary': None, 'error': None, 'base': None}
        with patch('sys.argv', argv), patch('RetroRecomp.load_preferences', return_value=preference or {}), \
                patch('RetroRecomp.identify_all', return_value=[item]), patch('RetroRecomp.convert_batch', side_effect=convert), \
                patch('retrorecomp.shared_batch.prepare', return_value=outcome), patch('retrorecomp.online.forget_shared'), \
                patch('retrorecomp.cli_commands.ensure_build_tools'), patch('sys.stdout'), patch('sys.stderr'):
            self.assertEqual(RetroRecomp.main(), 0)
        return seen, folder / 'datas' / 'Retro-Recomp.ini'

    def language(self, ini):
        import configparser
        config = configparser.ConfigParser(interpolation=None, strict=False)
        config.read(ini, encoding='utf-8')
        return config.get('Interface', 'language', fallback=None)

    def test_the_player_language_survives_and_an_explicit_one_wins(self):
        for command in ('batch', 'convert'):
            with self.subTest(command=command), tempfile.TemporaryDirectory() as scratch:
                output = Path(scratch) / 'Export' / 'Games'
                ini = system_output(output, 'sms') / 'datas' / 'Retro-Recomp.ini'
                ini.parent.mkdir(parents=True)
                ini.write_text('[Interface]\nlanguage=fr\n[Video]\nfilter=2\n', encoding='utf-8')
                seen, _ = self.run_main(command, output)
                self.assertEqual((seen, self.language(ini)), (['en'], 'fr'))   # no saved preference: messages in English
                seen, _ = self.run_main(command, output, preference={'language': 'it'})
                self.assertEqual((seen, self.language(ini)), (['it'], 'fr'))   # the window's language, the games' own kept
                seen, _ = self.run_main(command, output, language='de', preference={'language': 'it'})
                self.assertEqual((seen, self.language(ini)), (['de'], 'de'))
                self.assertIn('[Video]', ini.read_text(encoding='utf-8'))

    def test_a_new_console_folder_takes_the_saved_language(self):
        for command in ('batch', 'convert'):
            with self.subTest(command=command), tempfile.TemporaryDirectory() as scratch:
                seen, ini = self.run_main(command, Path(scratch) / 'Games', preference={'language': 'fr'})
                self.assertEqual((seen, self.language(ini)), (['fr'], 'fr'))
