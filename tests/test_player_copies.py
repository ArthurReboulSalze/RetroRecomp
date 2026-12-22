"""The player's own copies of a game converted again (player_copies, 22 December 2026): which exes they are, the question before a
line, and that one goes only on « Remove them », after a success, once its bytes say it is that game. On authored files."""
import json
import os
import queue
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from retrorecomp import batch, export_identity, player_copies, reconvert_run, ui_bridge
from retrorecomp.batch import convert_batch, identify
from retrorecomp.compiled_games import Game, Inventory, refresh, scan
from retrorecomp.core import ConversionError, StopRequested
from retrorecomp.player_copies import beside, converter_duplicate, offered, place

EXT = '.exe' if os.name == 'nt' else ''
MAGIC = b'MZ' if os.name == 'nt' else b'\x7fELF\x02\x01' + bytes(12) + b'\x3e\x00'
SHA = 'ab' * 32
WAIT = 20


def program(identity: str, extra: bytes = b'') -> bytes:
    return MAGIC + b'[Retro-Recomp]\0' + identity.encode() + b'\0' + extra


class Names(unittest.TestCase):
    def test_what_the_converter_names_itself_and_what_it_does_not_on_both_systems(self):
        for system, ending in (('nt', '.exe'), ('posix', '')):
            with self.subTest(system=system), patch('os.name', system):
                named = lambda name, *titles: converter_duplicate(name + ending, titles or ('Sonic',), SHA)
                for name in ('Sonic (2)', 'Sonic (99)', f'Sonic-{SHA[:12]}', f'Old_title-{SHA[:12]}'):
                    self.assertTrue(named(name), name)
                for name in ('Sonic', 'Sonic - Copy', 'Sonic - Copy (2)', 'Sonic (1)', 'Sonic (0)', 'Sonic (02)', 'Sonic (100)', 'Sonic (1991)',
                             'Sonic (De)', 'Sonic (version B)', 'Sonic (mine) (2)', 'Sonic 2 (2)', f'Sonic-{"cd" * 6}', f'my Sonic-{SHA[:12]}',
                             'Sonic (2) for Tom', 'Sonic (2) '):
                    self.assertFalse(named(name), name)
                self.assertTrue(named('Sonic (De) (2)', 'Sonic', 'Sonic (De)'))
                self.assertFalse(named('Sonic (version B) (2)', 'Sonic', 'Sonic (De)'), 'a label this game has not')
                long = 'A very long title ' * 20
                from retrorecomp.core import executable_name
                self.assertTrue(converter_duplicate(executable_name(long, suffix=' (3)'), (long,), SHA))
                self.assertEqual(named('SONIC (2)'), system == 'nt', 'Windows names have no case')


class Scratch(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.games = self.root / 'Games'
        self.console = self.games / 'Master System'
        self.console.mkdir(parents=True)
        for patcher in (patch.dict(os.environ, {'RETRO_RECOMP_LIBRARY_DIR': str(self.root / 'knowledge')}),
                        patch('retrorecomp.publishing.compact_executable')):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.failure = None

    def item(self, value=1, name='Sonic'):
        folder = self.root / f'roms{value}'
        folder.mkdir(exist_ok=True)
        path = folder / f'{name}.sms'
        path.write_bytes(bytes([value]) * 8192)
        return identify(path)

    def compiler(self, path, *, output, title, **options):
        if self.failure is not None:
            raise self.failure
        output.mkdir(parents=True, exist_ok=True)
        exe = output / ('built' + EXT)
        exe.write_bytes(program(identify(path).sha256, b'new'))
        (output / 'conversion-report.json').write_text(json.dumps({'tool': 'Retro-Recomp', 'version': '1.0', 'system': {'id': 'sms'},
            'executable': exe.name, 'rom': {'name': path.name}, 'video_model': {'standard': 'pal'},
            'final_checks': [{'interpreter_percent': 0}]}), encoding='utf-8')
        return exe

    def convert(self, items, **options):
        self.log = []
        with patch('retrorecomp.systems.master_system.MasterSystemProfile.convert', side_effect=self.compiler):
            return convert_batch(items, self.games, emit=self.log.append, **{'force': True, **options})

    def exe(self, name, identity, extra=b''):
        path = self.console / (name + EXT)
        path.write_bytes(program(identity, extra))
        return path

    def names(self):
        return {path.name[:len(path.name) - len(EXT)] for path in self.console.iterdir()
                if path.is_file() and path.suffix != '.desktop'}

    def said(self, path):
        """The log's lines that name this copy: there is one."""
        lines = [line for line in self.log if line.endswith(f': {path}')]
        self.assertEqual(len(lines), 1, self.log)
        return lines[0]


class AfterTheConversion(Scratch):
    def setUp(self):
        super().setUp()
        self.game = self.item()
        self.convert([self.game])
        self.copy = self.exe('Sonic - Copy', self.game.sha256)
        self.gift = self.exe('Sonic for Tom', self.game.sha256)

    def test_without_an_answer_every_copy_stays_and_the_converters_own_names_go(self):
        self.exe('Sonic (2)', self.game.sha256)
        self.exe(self.game.key, self.game.sha256)
        record = self.convert([self.game])
        self.assertEqual(record['succeeded'], 1)
        self.assertEqual(self.names(), {'Sonic', 'Sonic - Copy', 'Sonic for Tom'})
        for path in (self.copy, self.gift):
            self.assertEqual(self.said(path), f'Sonic: your copy stays: {path}')
        self.assertNotIn('copies_removed', record['games'][0])

    def test_remove_takes_the_copies_asked_about_only_and_leaves_saves_reports_and_settings(self):
        others = [self.console / 'datas/saves/Sonic - Copy.sav', self.console / 'datas/reports/copy/conversion-report.json',
                  self.console / 'datas/settings.json']
        for path in others:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('{}', encoding='utf-8')
        record = self.convert([self.game], remove_copies={place(self.copy)})
        self.assertEqual(self.names(), {'Sonic', 'Sonic for Tom'})
        self.assertEqual(record['games'][0]['copies_removed'], [str(self.copy)])
        self.assertEqual(self.said(self.copy), f'Sonic: your copy was removed, as you asked: {self.copy}')
        self.said(self.gift)
        self.assertTrue(all(path.is_file() for path in others))

    def kept(self, reason, **options):
        self.convert([self.game], remove_copies={place(self.copy)}, **options)
        self.assertTrue(self.copy.is_file())
        self.assertIn(reason, self.said(self.copy))

    def test_a_conversion_that_fails_is_stopped_or_finds_the_game_current_removes_nothing(self):
        self.failure = ConversionError('the build failed')
        self.kept('the conversion failed')
        self.failure = StopRequested('stopped')
        self.kept('the conversion was stopped')
        self.failure = None
        with patch('retrorecomp.freshness.current', return_value=True):
            self.kept('the game was up to date', force=False)

    def test_a_new_game_that_waits_for_the_old_one_to_close_removes_nothing(self):
        def waits(temporary, target, report, **options):
            from retrorecomp.publishing import job_path
            job = job_path(target)
            job.parent.mkdir(parents=True, exist_ok=True)
            staged = self.root / 'staged'
            staged.write_bytes(temporary.read_bytes())
            job.write_text(json.dumps({'staged': str(staged), 'sha256': '0' * 64}), encoding='utf-8')
            return True
        with patch('retrorecomp.batch.publish_build', side_effect=waits):
            self.kept('waits for the one that runs to close')

    def test_the_file_itself_must_still_be_that_game(self):
        for changed in (program('cd' * 32), MAGIC + b'another program', b'text'):
            result = {'status': 'success', 'executable': str(self.console / ('Sonic' + EXT))}
            self.copy.write_bytes(changed)
            self.log = []
            player_copies.settle('Sonic', 'sms', self.game.sha256, [self.copy], {place(self.copy)}, result, self.log.append)
            self.assertEqual(self.copy.read_bytes(), changed)
            self.assertIn('does not say that it is this game', self.said(self.copy))

    def test_one_that_names_another_machine_at_its_end_stays(self):
        record = {'version': '9.0', 'system': {'id': 'zz9'}, 'rom': {'sha256': self.game.sha256}}
        self.copy.write_bytes(program(self.game.sha256) + export_identity.trailer(export_identity.record_of(record)))
        self.log = []
        player_copies.settle('Sonic', 'sms', self.game.sha256, [self.copy], {place(self.copy)}, {'status': 'success'}, self.log.append)
        self.assertTrue(self.copy.is_file())

    def test_a_copy_that_runs_stays(self):
        self.kept('it is running', in_use=lambda path: Path(path) == self.copy)
        with patch('retrorecomp.player_copies._running', return_value=True):
            self.kept('it is running')

    @unittest.skipUnless(os.name == 'nt', 'Windows refuses to delete a file that is open')
    def test_a_locked_copy_stays(self):
        with self.copy.open('rb'):
            self.kept('running, locked or protected')

    @unittest.skipUnless(os.path.exists('/proc/self/exe'), 'Linux: a running program is found by /proc')
    def test_a_running_program_is_found(self):
        import shutil
        import subprocess
        program_copy = self.root / 'sleeper'
        shutil.copy2('/bin/sleep', program_copy)
        self.assertFalse(player_copies._running(program_copy))
        process = subprocess.Popen([str(program_copy), '30'])
        try:
            self.assertTrue(player_copies._running(program_copy))
        finally:
            process.kill()
            process.wait()

    def test_an_editions_name_is_the_converters_when_kept_and_the_players_beside_another(self):
        import shutil
        (self.console / ('Sonic' + EXT)).unlink()
        shutil.rmtree(self.console / 'datas/reports')
        labelled = self.exe('Sonic (De)', self.game.sha256)
        second = self.exe('Sonic (version B)', self.game.sha256)
        record = self.convert([self.game], remove_copies=())
        self.assertEqual(Path(record['games'][0]['executable']), labelled)
        self.said(second)
        self.assertEqual(self.names(), {'Sonic (De)', 'Sonic (version B)', 'Sonic - Copy', 'Sonic for Tom'})

    def test_a_copy_listed_first_never_makes_the_game_there_under_another_name(self):
        import shutil
        shutil.rmtree(self.console / 'datas/reports')
        self.exe('A gift', self.game.sha256)
        self.assertEqual(self.convert([self.game])['succeeded'], 1)


class Question(Scratch):
    def setUp(self):
        super().setUp()
        self.one, self.two = self.item(1, 'Sonic'), self.item(2, 'Columns')
        self.convert([self.one, self.two])
        self.copy = self.exe('Sonic - Copy', self.one.sha256)
        self.inventory = Inventory(self.root / 'converter/compiled-games.json')

    def listed(self):
        scan(self.inventory, [self.games], {})
        return self.inventory.snapshot()

    def asked(self, rows, items=None):
        found, unread = offered(items or [self.one, self.two], self.games, rows)
        self.assertEqual(unread, 0)
        return [Path(copy['path']).name[:-len(EXT) or None] for copy in found]

    def test_the_question_is_about_what_the_conversion_then_leaves(self):
        for name in ('Sonic (2)', self.one.key, 'Sonic (version B)'):
            self.exe(name, self.one.sha256)
        rows = self.listed()
        with patch('retrorecomp.batch._embedded_export_identity', side_effect=AssertionError('an exe was read whole')):
            self.assertEqual(self.asked(rows), ['Sonic (version B)', 'Sonic - Copy'])
            self.assertEqual(self.asked(rows, [self.two]), [])
        self.assertEqual(offered([self.one], self.games, rows)[0][0]['machine'], 'Master System')
        self.convert([self.one, self.two])
        stays = {line.rsplit(os.sep, 1)[-1] for line in self.log if 'your copy stays' in line}
        self.assertEqual(stays, {'Sonic (version B)' + EXT, 'Sonic - Copy' + EXT})

    def test_a_copy_no_list_knows_yet_is_known_by_its_end_and_an_old_one_is_not_asked_about(self):
        rows = self.listed()
        record = export_identity.record_of({'version': '1.0', 'system': {'id': 'sms'}, 'rom': {'sha256': self.one.sha256}})
        fresh = self.console / ('Sonic today' + EXT)
        fresh.write_bytes(program(self.one.sha256) + export_identity.trailer(record))
        self.exe('Sonic without a record', self.one.sha256)
        with patch('retrorecomp.batch._embedded_export_identity', side_effect=AssertionError('an exe was read whole')):
            self.assertEqual(self.asked(rows), ['Sonic - Copy', 'Sonic today'])
            self.assertEqual(offered([self.one], self.games, rows, seconds=-1)[1], 2, 'out of time: they are counted, and stay')
            self.assertEqual(offered([self.one], self.games, rows, seconds=-9), ([], 3), 'a folder that answers too slowly: none is asked about')

    def test_a_file_replaced_since_the_list_was_made_is_not_what_the_list_says(self):
        rows = self.listed()
        self.copy.write_bytes(program('cd' * 32, b'another game now'))
        self.assertEqual(self.asked(rows), [])

    def test_a_game_its_conversion_finds_up_to_date_is_not_asked_about(self):
        # nothing would be removed: « about to be converted again » would be false (seen on a real conversion, 22 December 2026)
        rows = self.listed()
        asked = lambda options: [Path(copy['path']) for copy in offered([self.one], self.games, rows, options=options)[0]]
        for current, expected in ((True, []), (False, [self.copy])):
            with patch('retrorecomp.freshness.current', return_value=current) as judged:
                self.assertEqual(asked({'overwrite': True, 'language': 'en'}), expected)
            (_, target, report, *_), _ = judged.call_args
            self.assertEqual((target.name, report.is_file()), ('Sonic' + EXT, True))
        with patch('retrorecomp.freshness.current', side_effect=AssertionError('judged')):
            self.assertEqual(asked({'force': True}), [self.copy])
            with patch('retrorecomp.player_copies.READ_WHOLE', 10):
                self.assertEqual(asked({}), [self.copy], 'too large to read: asked about')
        with patch('retrorecomp.freshness.request_parts', side_effect=ValueError('no firmware')), \
                patch('retrorecomp.game_logs.swallowed'):
            self.assertEqual(asked({}), [self.copy])

    def test_the_question_judges_with_the_request_of_the_run(self):
        with patch('retrorecomp.freshness.request_parts', side_effect=ValueError('seen')) as before, patch('retrorecomp.game_logs.swallowed'):
            offered([self.one], self.games, self.listed(), options={'overwrite': True, 'passes': 2, 'language': 'en'})
        with patch('retrorecomp.freshness.request_parts', side_effect=ValueError('seen')) as run:
            self.convert([self.one], force=False, passes=2, language='en')
        same = lambda settings: {key: value for key, value in settings.items() if key != 'parallel_games'}
        self.assertEqual(same(before.call_args[0][1]).keys() - same(run.call_args[0][1]).keys(), set())
        self.assertEqual(before.call_args[0][1]['passes'], run.call_args[0][1]['passes'])

    def test_nothing_is_asked_for_a_game_the_batch_leaves_under_another_name(self):
        import shutil
        shutil.rmtree(self.console / 'datas/reports')
        (self.console / ('Sonic' + EXT)).unlink()
        rows = self.listed()
        self.assertEqual(self.asked(rows), [])
        self.assertEqual(self.convert([self.one])['duplicates'], 1)

    def test_a_report_whose_exe_is_gone_still_gives_the_name(self):
        rows = self.listed()
        (self.console / ('Sonic' + EXT)).unlink()
        record = export_identity.record_of({'version': '1.0', 'system': {'id': 'sms'}, 'rom': {'sha256': self.one.sha256}})
        self.exe('Sonic (De)', self.one.sha256, export_identity.trailer(record))
        self.assertEqual(self.asked(rows), ['Sonic (De)', 'Sonic - Copy'])
        self.convert([self.one])
        self.assertEqual(self.names(), {'Sonic', 'Sonic (De)', 'Sonic - Copy', 'Columns'})
        self.assertEqual(sum('your copy stays' in line for line in self.log), 2)

    def test_another_systems_program_is_not_a_copy(self):
        rows = self.listed()
        with patch('retrorecomp.batch._foreign_binary', side_effect=lambda path: path == self.copy):
            self.assertEqual(self.asked(rows), [])

    def test_a_games_folder_that_is_not_there_asks_nothing(self):
        self.assertEqual(offered([self.one], self.root / 'nowhere', self.listed()), ([], 0))

    def test_reconvert_asks_about_the_other_exes_neither_chosen_nor_named_by_the_converter(self):
        self.exe('Sonic (2)', self.one.sha256)
        rows = {Path(row.executable).stem if EXT else Path(row.executable).name: row for row in self.listed()}
        names = lambda chosen, **options: sorted(Path(copy['path']).name for copies in beside(
            [rows[name] for name in chosen], list(rows.values()), **options)[0].values() for copy in copies)
        for options in ({}, {'read': False}):
            self.assertEqual(names(['Sonic', 'Columns'], **options), ['Sonic - Copy' + EXT])
            self.assertEqual(names(['Sonic', 'Sonic - Copy'], **options), [], 'both are reconverted')
        title = rows['Sonic - Copy'].title
        rows['Sonic - Copy'].title = 'Sonic'
        self.assertEqual(names(['Sonic - Copy']), [], f'the converter named the game itself (listed as {title})')


class Bridge(Scratch):
    """The window's side: one question, before a line, with no lock held; the answer goes with the request that follows."""

    def setUp(self):
        super().setUp()
        self.one = self.item()
        self.convert([self.one])
        self.copy = self.exe('Sonic - Copy', self.one.sha256)
        self.host = ui_bridge.Bridge(Mock())
        self.host.compiled_inventory = Inventory(self.root / 'converter/compiled-games.json')
        scan(self.host.compiled_inventory, [self.games], {})
        self.host.saved = {'custom_output': True, 'output': str(self.games), 'write_gamelist': False}
        self.host.items = {'a': self.one}
        self.host.log = Mock()
        for name in ('prepare_shared_paths', 'share_source', 'stop_shared_source', 'refresh_first_use', 'send_discoveries_soon', 'send_counts',
                     'start_estimate_clock', 'stop_estimate_clock', 'note_conversion'):
            setattr(self.host, name, Mock(return_value={}))

    def ended(self):
        deadline = time.monotonic() + WAIT
        while self.host.line is not None and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertIsNone(self.host.line)

    def test_the_question_waits_for_no_lock(self):
        answers = []
        held, asked = threading.Event(), threading.Event()

        def hold():
            with ui_bridge.LINE_LOCK:
                held.set()
                asked.wait(WAIT)
        thread = threading.Thread(target=hold, daemon=True)
        thread.start()
        held.wait(WAIT)
        worker = threading.Thread(target=lambda: answers.append(self.host.op_copies(['a'])), daemon=True)
        worker.start()
        worker.join(WAIT)
        asked.set()
        thread.join(WAIT)
        self.assertEqual([copy['path'] for copy in answers[0]['copies']], [str(self.copy)])
        self.assertTrue(ui_bridge.Bridge.op_copies.background, 'answered from a worker')

    def test_an_answer_holds_for_its_own_question_once(self):
        first = self.host.op_copies(['a'])['id']
        second = self.host.op_copies(['a'])['id']
        self.assertEqual(self.host.copies_to_remove(first), {})
        self.assertEqual(self.host.copies_to_remove(None), {})
        self.assertEqual(set(self.host.copies_to_remove(second)), {place(self.copy)})
        self.assertEqual(self.host.copies_to_remove(second), {})

    def test_nothing_is_asked_while_a_line_runs_nor_when_games_are_not_replaced_and_a_failure_keeps_all(self):
        self.host.line = object()
        self.assertEqual(self.host.op_copies(['a'])['copies'], [])
        self.host.line = None
        self.host.saved = {**self.host.saved, 'overwrite': False}
        self.assertEqual(self.host.op_copies(['a'])['copies'], [])
        with patch.object(self.host, 'find_copies', side_effect=OSError('a share that went away')):
            answer = self.host.op_copies(['a'])
        self.assertEqual((answer['copies'], self.host.copies_to_remove(answer['id'])), ([], {}))

    def run_queue(self, **answer):
        self.host.settings = lambda keys: {'options': {'force': True}, 'output': self.games, 'per_console': {}, 'jobs': 1, 'use_shared': False,
                                           'pad_light': None}
        with patch('retrorecomp.systems.master_system.MasterSystemProfile.convert', side_effect=self.compiler), \
                patch('retrorecomp.ui_bridge.check_firmware'):
            self.host.op_convert(['a'], **answer)
            self.ended()

    def test_convert_keeps_them_without_the_answer_and_removes_them_with_it(self):
        self.host.op_copies(['a'])
        self.run_queue()
        self.assertTrue(self.copy.is_file())
        self.run_queue(remove_copies=self.host.op_copies(['a'])['id'])
        self.assertEqual(self.names(), {'Sonic'})
        self.assertEqual([Path(row.executable).name for row in self.host.compiled_inventory.snapshot()], ['Sonic' + EXT], 'the list forgets it')

    def test_rows_that_join_a_running_line_are_not_asked_about_and_keep_theirs(self):
        side = SimpleNamespace(remove_copies={}, add=Mock(), taken_up_to=Mock(), save_rows=Mock())
        line = SimpleNamespace(batch_side=side, add_rows=Mock(return_value=0))
        self.host.counts = Mock()
        self.host.active = []
        self.host.hand(line, ['a'])
        self.assertEqual(side.remove_copies, {})

    def test_reconvert_removes_them_with_the_answer_only_and_after_a_success(self):
        game = next(row for row in self.host.compiled_inventory.snapshot() if Path(row.executable) != self.copy)
        self.host.compiled_inventory.remember(refresh(game, {}))
        for failure, answered, left in ((None, False, {'Sonic', 'Sonic - Copy'}), (ConversionError('no'), True, {'Sonic', 'Sonic - Copy'}),
                                        (None, True, {'Sonic'})):
            self.failure = failure
            number = self.host.op_copies([game.key], kind='games')
            self.assertEqual([copy['path'] for copy in number['copies']], [str(self.copy)])
            remove = self.host.copies_to_remove(number['id'] if answered else None)
            with patch('retrorecomp.systems.master_system.MasterSystemProfile.convert', side_effect=self.compiler):
                self.assertTrue(self.host.begin_reconvert([(game, self.one.path)], None, remove))
                self.ended()
            self.assertEqual(self.names(), left)
            game = next(row for row in self.host.compiled_inventory.snapshot() if row.key == game.key)


if __name__ == '__main__':
    unittest.main()
