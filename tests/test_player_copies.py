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
from retrorecomp.player_copies import Asked, beside, former_export, offered, place
from retrorecomp.report_folders import Entry
from retrorecomp.platforms import target_id

EXT = '.exe' if os.name == 'nt' else ''
MACHINE = 183 if target_id().endswith('arm64') else 62         # a game of this computer: AArch64 or x86-64
MAGIC = b'MZ' if os.name == 'nt' else b'\x7fELF\x02\x01' + bytes(12) + MACHINE.to_bytes(2, 'little')
SHA = 'ab' * 32
WAIT = 20


def program(identity: str, extra: bytes = b'') -> bytes:
    return MAGIC + b'[Retro-Recomp]\0' + identity.encode() + b'\0' + extra


class Names(unittest.TestCase):
    def test_a_real_report_makes_an_exe_the_converters_and_its_name_never_does(self):
        report = lambda name, rebuilt=False: Entry(Path('conversion-report.json'), SHA, name, rebuilt)
        for system in ('nt', 'posix'):
            with self.subTest(system=system), patch('os.name', system):
                reports = [report('Sonic.exe'), report('Sonic for Tom.exe', rebuilt=True)]
                self.assertTrue(former_export('Sonic.exe', reports))
                for name in ('Sonic (2).exe', f'Sonic-{SHA[:12]}.exe', 'Sonic for Tom.exe'):
                    self.assertFalse(former_export(name, reports), name)
                self.assertFalse(former_export('Sonic.exe', ()))
                self.assertTrue(former_export('Sonic.exe', reports, 'Sonic for Tom.exe'), 'the game has no report of its own')
                reports.append(report('New title.exe'))
                self.assertFalse(former_export('Sonic.exe', reports, 'New title.exe'))
                self.assertEqual(former_export('SONIC.exe', reports), system == 'nt', 'Windows names have no case')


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

    def report(self, path, identity, **more):
        """A report of its own for the exe `path`, as a conversion writes one."""
        report = self.console / 'datas/reports' / f'{path.name}-{identity[:12]}' / 'conversion-report.json'
        report.parent.mkdir(parents=True)
        report.write_text(json.dumps({'tool': 'Retro-Recomp', 'version': '1.0', 'system': {'id': 'sms'}, 'executable': path.name,
                                      'rom': {'sha256': identity, 'name': 'Sonic.sms'}, **more}), encoding='utf-8')
        return report

    def names(self):
        return {path.name[:len(path.name) - len(EXT)] for path in self.console.iterdir()
                if path.is_file() and path.suffix != '.desktop'}

    def card(self, *paths, remove=True):
        """A card that showed these copies of the first game, and its answer."""
        return Asked([{'path': str(path), 'system': 'sms', 'identity': self.game.sha256, 'title': 'Sonic'} for path in paths], [self.games],
                     remove=remove)

    def settle(self, *paths, card=None, system='sms', **result):
        self.log = []
        return player_copies.settle('Sonic', system, self.game.sha256, paths, card or self.card(*paths), {'status': 'success', **result}, self.log.append)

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

    def test_without_an_answer_every_copy_stays_whatever_its_name(self):
        pasted, oldest = self.exe('Sonic (2)', self.game.sha256), self.exe(self.game.key, self.game.sha256)
        self.report(pasted, self.game.sha256, rebuilt={'schema': 1})       # the scan wrote it for the copy: no conversion's own
        record = self.convert([self.game])
        self.assertEqual(record['succeeded'], 1)
        self.assertEqual(self.names(), {'Sonic', 'Sonic - Copy', 'Sonic for Tom', 'Sonic (2)', self.game.key})
        for path in (self.copy, self.gift, pasted, oldest):
            self.assertEqual(self.said(path), f'Sonic: your copy stays (it was not asked about): {path}')
        self.assertNotIn('copies_removed', record['games'][0])

    def test_remove_takes_the_copies_asked_about_only_and_leaves_saves_reports_and_settings(self):
        others = [self.console / 'datas/saves/Sonic - Copy.sav', self.console / 'datas/reports/copy/conversion-report.json',
                  self.console / 'datas/settings.json']
        for path in others:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('{}', encoding='utf-8')
        record = self.convert([self.game], asked=self.card(self.copy))
        self.assertEqual(self.names(), {'Sonic', 'Sonic for Tom'})
        self.assertEqual(record['games'][0]['copies_removed'], [str(self.copy)])
        self.assertEqual(self.said(self.copy), f'Sonic: your copy was removed, as you asked: {self.copy}')
        self.said(self.gift)
        self.assertTrue(all(path.is_file() for path in others))

    def kept(self, reason, **options):
        self.convert([self.game], asked=self.card(self.copy), **options)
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
            self.copy.write_bytes(changed)
            self.settle(self.copy, executable=str(self.console / ('Sonic' + EXT)))
            self.assertEqual(self.copy.read_bytes(), changed)
            self.assertIn('does not say that it is this game', self.said(self.copy))

    def test_it_is_proved_as_delete_game_proves_an_exe(self):
        with patch('retrorecomp.game_removal.identity_of', return_value='cd' * 32) as proof:
            self.settle(self.copy)
        proof.assert_called_once_with(self.copy)
        self.assertTrue(self.copy.is_file())
        elsewhere = self.root / 'elsewhere' / self.copy.name
        elsewhere.parent.mkdir()
        elsewhere.write_bytes(self.copy.read_bytes())
        self.settle(elsewhere)
        self.assertTrue(elsewhere.is_file())
        self.assertIn('outside the output folders', self.said(elsewhere))

    def test_another_machines_build_of_the_rom_stays(self):
        record = lambda machine, identity: export_identity.trailer(export_identity.record_of(
            {'version': '9.0', 'system': {'id': machine}, 'rom': {'sha256': identity}}))
        marker, own = program(self.game.sha256), self.game.sha256
        for body, machine, stays in ((marker, 'gg', True), (MAGIC, 'gg', True), (marker, 'zz9', True), (marker, 'sms', False),
                                     (MAGIC, 'sms', False)):
            with self.subTest(marker=body is marker, machine=machine):
                self.copy.write_bytes(body + record(machine, own))
                self.settle(self.copy)
                self.assertEqual(self.copy.is_file(), stays, self.log)
                if stays and machine == 'gg':
                    self.assertIn('it was made for another machine', self.said(self.copy))
        # the marker says which game it is, as for « Delete game »; the end says for which machine
        self.copy.write_bytes(marker + record('sms', 'cd' * 32))
        self.settle(self.copy)
        self.assertFalse(self.copy.exists())

    def test_a_folder_that_leads_out_of_the_output_folders_is_outside(self):
        outside, inner = self.root / 'outside', self.console / 'linked'
        outside.mkdir()
        try:
            inner.symlink_to(outside, target_is_directory=True)
        except OSError:
            if os.name != 'nt':
                raise
            import _winapi
            _winapi.CreateJunction(str(outside), str(inner))
        (outside / self.copy.name).write_bytes(self.copy.read_bytes())
        for path in (inner / self.copy.name, self.games / '..' / 'outside' / self.copy.name):
            self.settle(path)
            self.assertTrue(path.is_file())
            self.assertIn('outside the output folders', self.said(path))

    def test_a_link_stays_and_so_does_what_it_leads_to(self):
        link = self.console / ('Sonic linked' + EXT)
        try:
            link.symlink_to(self.copy)
        except OSError:
            self.skipTest('this account cannot make a link')
        self.settle(link)
        self.assertTrue(link.is_symlink() and self.copy.is_file())
        self.assertIn('it is a link', self.said(link))

    def test_what_a_link_stands_for_is_judged_without_the_right_to_make_one(self):
        with patch.object(Path, 'is_symlink', return_value=True):
            self.settle(self.copy)
        self.assertTrue(self.copy.is_file())
        self.assertIn('it is a link', self.said(self.copy))

    def test_the_game_itself_never_goes_as_a_copy(self):
        own = self.console / ('Sonic' + EXT)
        self.assertEqual(self.settle(own, executable=str(own)), [])
        self.assertTrue(own.is_file())
        self.assertIn('it is the game itself', self.said(own))

    def test_a_copy_only_the_card_knows_is_the_runs_too(self):
        # an identity record and no marker: the run's own list does not hold it (the review of 22 December 2026, B4)
        record = export_identity.record_of({'version': '1.0', 'system': {'id': 'sms'}, 'rom': {'sha256': self.game.sha256}})
        marked = self.console / ('Sonic marked at its end' + EXT)
        for remove in (False, True):
            marked.write_bytes(MAGIC + export_identity.trailer(record))
            self.convert([self.game], asked=self.card(marked, remove=remove))
            self.assertEqual(marked.exists(), not remove)
            self.assertIn('as you asked' if remove else 'you chose to keep it', self.said(marked))

    def test_a_name_the_card_showed_is_never_retired_as_the_converters(self):
        numbered = self.exe('Sonic (2)', self.game.sha256)
        self.report(numbered, self.game.sha256)         # it came to be there after the question
        self.convert([self.game], asked=self.card(numbered, remove=False))
        self.assertTrue(numbered.is_file())
        self.assertIn('you chose to keep it', self.said(numbered))

    def test_a_later_converters_copy_leaves_the_game_and_its_copies_alone(self):
        with patch('retrorecomp.batch.newer_export', side_effect=lambda folder, identity, paths: self.copy in paths):
            record = self.convert([self.game], asked=self.card(self.copy))
        self.assertEqual(record['games'][0]['status'], 'skipped')
        self.assertIn('nothing was converted', self.said(self.copy))
        self.assertTrue(self.copy.is_file())

    def test_what_no_conversion_reached_has_its_line_at_the_end_of_the_line(self):
        result = lambda status: [{'system': 'sms', 'sha256': self.game.sha256, 'status': status}]
        for card, results, stopped, reason in (
                (self.card(self.copy), [], False, 'its game was not converted'), (self.card(self.copy), [], True, 'the conversion was stopped'),
                (self.card(self.copy), result('error'), False, 'the conversion failed'),
                (self.card(self.copy), result('duplicate'), False, 'already there under another name'),
                (self.card(self.copy, remove=False), result('error'), False, 'you chose to keep it')):
            self.log = []
            card.rest(self.log.append, results, stopped)
            self.assertIn(reason, self.said(self.copy))
            card.rest(self.log.append)
            self.assertEqual(len(self.log), 1, 'said once')
        self.assertTrue(self.copy.is_file())

    def test_a_copy_that_runs_stays(self):
        self.kept('it is running', in_use=lambda path: Path(path) == self.copy)
        with patch('retrorecomp.player_copies._running', return_value=True):
            self.kept('it is running')

    def test_a_protected_copy_stays(self):
        self.copy.chmod(0o444)
        self.addCleanup(lambda: self.copy.exists() and self.copy.chmod(0o666))
        self.kept('running, locked or protected')

    @unittest.skipUnless(os.name == 'nt', 'Windows refuses to delete a file that is open')
    def test_a_locked_copy_stays(self):
        with self.copy.open('rb'):
            self.kept('running, locked or protected')

    def test_an_open_game_is_found_on_both_systems(self):
        """A small program of the system, copied: what `game_running` says of it before, during and after its run."""
        import shutil, subprocess, tempfile, time
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            source = Path(os.environ['SystemRoot'], 'System32', 'PING.EXE') if os.name == 'nt' else Path(shutil.which('sleep'))
            # The copy keeps its name: where coreutils is one program for every command (Ubuntu 26.04), it reads its own name.
            game = Path(folder) / ('ping.exe' if os.name == 'nt' else 'sleep')
            shutil.copy2(source, game)
            self.assertFalse(player_copies.game_running([game]))
            command = [str(game), '-n', '30', '127.0.0.1'] if os.name == 'nt' else [str(game), '30']
            process = subprocess.Popen(command, stdout=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
            try:
                time.sleep(0.3)
                self.assertTrue(player_copies.game_running([Path(folder) / 'other', game]))
                if os.name != 'nt':                                     # Linux replaces the file of a running program
                    shutil.copy2(source, game.with_name('next'))
                    os.replace(game.with_name('next'), game)
                    self.assertTrue(player_copies.game_running([game]))
            finally:
                process.kill()
                process.wait()
            self.assertFalse(player_copies.game_running([game]))

    @unittest.skipUnless(os.path.exists('/proc/self/exe'), 'Linux: a running program is found by /proc')
    def test_a_running_program_is_found(self):
        import shutil
        import subprocess
        program_copy = self.root / 'sleep'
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
        record = self.convert([self.game])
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
        pasted = sorted(('Sonic (2)', self.one.key, 'Sonic (version B)', 'Sonic - Copy'), key=lambda name: (name + EXT).casefold())
        rows = self.listed()
        with patch('retrorecomp.batch._embedded_export_identity', side_effect=AssertionError('an exe was read whole')):
            self.assertEqual(self.asked(rows), pasted)
            self.assertEqual(self.asked(rows, [self.two]), [])
        self.assertEqual(offered([self.one], self.games, rows)[0][0]['machine'], 'Master System')
        self.convert([self.one, self.two])
        stays = {line.rsplit(os.sep, 1)[-1] for line in self.log if 'your copy stays' in line}
        self.assertEqual(stays, {name + EXT for name in pasted})

    def test_a_title_that_comes_back_leaves_no_twin_either(self):
        # a report of the first title is still there, its exe is not: the exe of the second goes
        old = self.exe('Sonic the old title', self.one.sha256)
        self.report(old, self.one.sha256)
        for name in ('Sonic', 'Sonic - Copy'):
            (self.console / (name + EXT)).unlink()
        self.assertEqual(self.asked(self.listed()), [])
        self.convert([self.one])
        self.assertEqual(self.names(), {'Sonic', 'Columns'})

    def test_a_game_whose_title_changed_leaves_no_twin_and_asks_nothing(self):
        self.copy.unlink()
        self.one.title = 'Sonic the Hedgehog'
        self.assertEqual(self.asked(self.listed()), [])
        self.assertEqual(self.convert([self.one])['succeeded'], 1)
        self.assertEqual(self.names(), {'Sonic the Hedgehog', 'Columns'})
        self.assertFalse([line for line in self.log if 'your copy' in line])

    def test_a_pasted_copy_explorer_numbered_is_on_the_card_and_kept_without_an_answer(self):
        self.copy.unlink()
        pasted = self.exe('Sonic (2)', self.one.sha256)
        rows = self.listed()
        self.assertTrue(next(row for row in rows if Path(row.executable) == pasted).rebuilt, 'the scan writes a report for it')
        self.assertEqual(self.asked(rows), ['Sonic (2)'])
        self.convert([self.one])
        self.assertTrue(pasted.is_file())
        self.assertIn('it was not asked about', self.said(pasted))

    def test_the_converters_own_numbered_export_is_the_game_when_it_is_the_name_kept(self):
        # `Sonic` is another game's: this one's export is `Sonic (2)`, and what is pasted beside it is the player's
        self.copy.unlink()
        self.exe('Sonic', self.two.sha256)
        numbered = self.exe('Sonic (2)', self.one.sha256)
        import shutil
        shutil.rmtree(self.console / 'datas/reports')
        self.report(numbered, self.one.sha256)
        pasted = self.exe('Sonic (3)', self.one.sha256)
        self.assertEqual(self.asked(self.listed(), [self.one]), ['Sonic (3)'])
        record = self.convert([self.one])
        self.assertEqual(Path(record['games'][0]['executable']), numbered)
        self.assertTrue(numbered.read_bytes().startswith(program(self.one.sha256, b'new')))
        self.assertTrue(pasted.is_file())

    def test_a_copy_no_list_knows_yet_is_known_by_its_end_and_an_old_one_is_not_asked_about(self):
        rows = self.listed()
        record = export_identity.record_of({'version': '1.0', 'system': {'id': 'sms'}, 'rom': {'sha256': self.one.sha256}})
        fresh = self.console / ('Sonic today' + EXT)
        fresh.write_bytes(program(self.one.sha256) + export_identity.trailer(record))
        self.exe('Sonic without a record', self.one.sha256)
        (self.console / 'Sonic - Copy.json').write_bytes(fresh.read_bytes())         # not a name a game has
        with patch('retrorecomp.batch._embedded_export_identity', side_effect=AssertionError('an exe was read whole')):
            self.assertEqual(self.asked(rows), ['Sonic - Copy', 'Sonic today'])
            player_copies._ends.clear()
            self.assertEqual(offered([self.one], self.games, rows, seconds=-1)[1], 2, 'out of time: they are counted, and stay')
            self.assertEqual(offered([self.one], self.games, rows, seconds=-9), ([], 3), 'a folder that answers too slowly: none is asked about')

    def test_what_was_read_is_kept_for_the_next_question(self):
        rows = self.listed()
        record = export_identity.record_of({'version': '1.0', 'system': {'id': 'sms'}, 'rom': {'sha256': self.one.sha256}})
        fresh = self.console / ('Sonic today' + EXT)
        fresh.write_bytes(program(self.one.sha256) + export_identity.trailer(record))
        self.exe('Sonic without a record', self.one.sha256)
        asked = lambda: [Path(copy['path']).name[:-len(EXT) or None] for copy in offered([self.one], self.games, rows, seconds=WAIT)[0]]
        asked()
        with patch('retrorecomp.compiled_games.trailer_record', side_effect=AssertionError('read again')):
            self.assertEqual(asked(), ['Sonic - Copy', 'Sonic today'])
            self.assertEqual(offered([self.one], self.games, rows, seconds=-1)[1], 0, 'known, even out of time')
        fresh.write_bytes(program('cd' * 32, b'another game') + b'!')
        self.assertEqual(asked(), ['Sonic - Copy'], 'a file that changed is read again')

    def test_a_file_that_does_not_answer_holds_neither_the_question_nor_the_program(self):
        rows, free = self.listed(), threading.Event()
        self.addCleanup(free.set)
        record = export_identity.record_of({'version': '1.0', 'system': {'id': 'sms'}, 'rom': {'sha256': self.one.sha256}})
        for name in ('Sonic slow', 'Sonic today'):
            (self.console / (name + EXT)).write_bytes(program(self.one.sha256) + export_identity.trailer(record))
        from retrorecomp.compiled_games import trailer_record as real

        def slow(path):
            if 'slow' in Path(path).name:
                free.wait(3 * WAIT)             # a share that hangs
            return real(path)
        answers = []
        with patch('retrorecomp.compiled_games.trailer_record', side_effect=slow):
            question = threading.Thread(target=lambda: answers.append(offered([self.one], self.games, rows, seconds=1)), daemon=True)
            question.start()
            question.join(WAIT)
            self.assertFalse(question.is_alive(), 'the question waits for the slow file')
            self.assertEqual(([Path(copy['path']).stem if EXT else Path(copy['path']).name for copy in answers[0][0]], answers[0][1]),
                             (['Sonic - Copy', 'Sonic today'], 1))
            left = [thread for thread in threading.enumerate() if thread.name == 'retro-recomp-copies']
            self.assertTrue(left and all(thread.daemon for thread in left), 'nothing holds the end of the program')
            free.set()
            for thread in left:
                thread.join(WAIT)
        self.assertEqual(offered([self.one], self.games, rows, seconds=-1)[1], 0, 'what it read then is known')

    def test_a_copy_that_cannot_be_opened_is_not_asked_about_and_holds_nothing(self):
        rows, free = self.listed(), threading.Event()
        self.addCleanup(free.set)
        with patch('retrorecomp.batch._foreign_binary', side_effect=lambda path: free.wait(3)), \
                patch('retrorecomp.player_copies.OPEN_SECONDS', 0.2):
            self.assertEqual(offered([self.one], self.games, rows, seconds=0.2), ([], 1))
            game = next(row for row in rows if Path(row.executable).name == 'Sonic' + EXT)
            self.assertEqual(beside([game], rows, seconds=0.2), ({game.key: []}, 1))

    def test_each_copy_of_the_card_goes_with_its_own_game(self):
        other = self.exe('Columns - Copy', self.two.sha256)
        found, _ = offered([self.one, self.two], self.games, self.listed())
        card = Asked(found, [self.games], remove=True)
        self.assertEqual({(item.title, Path(path)) for item in (self.one, self.two) for path in card.of('sms', item.sha256, self.console)},
                         {('Sonic', self.copy), ('Columns', other)})

    def test_a_copy_converted_another_way_says_how(self):
        def exe(name, **options):
            report = {'version': '1.0', 'system': {'id': 'sms'}, 'rom': {'sha256': self.one.sha256}}
            if options:
                report['simulation_identity'] = {'schema': 3, 'options': options}
            path = self.console / (name + EXT)
            path.write_bytes(program(self.one.sha256) + export_identity.trailer(export_identity.record_of(report)))
        exe('Sonic', standard='ntsc')
        exe('Sonic same', standard='ntsc')
        exe('Sonic pal', standard='pal')
        exe('Sonic functions', standard='ntsc', sms_core='functions')
        exe('Sonic unsaid')
        rows = self.listed()
        built = lambda copies: {Path(copy['path']).name[:-len(EXT) or None]: copy['build'] for copy in copies}
        expected = {'Sonic - Copy': '', 'Sonic same': '', 'Sonic pal': 'PAL', 'Sonic functions': 'Functions', 'Sonic unsaid': ''}
        self.assertEqual(built(offered([self.one], self.games, rows)[0]), expected)
        game = next(row for row in rows if Path(row.executable).name == 'Sonic' + EXT)
        self.assertEqual(built(beside([game], rows)[0][game.key]), expected)

    def test_a_linked_exe_is_not_a_copy(self):
        rows = self.listed()
        seen = []

        class Entry:
            def __init__(self, entry):
                self.entry, self.name, self.stat = entry, entry.name, entry.stat

            def is_file(self, *, follow_symlinks=True):
                seen.append(follow_symlinks)
                return follow_symlinks      # as a link to a file answers

        class Entries(list):
            __enter__ = lambda self: self
            __exit__ = lambda self, *failure: None
        real = os.scandir
        with patch('retrorecomp.player_copies.os.scandir', side_effect=lambda path: Entries(map(Entry, real(path)))):
            self.assertEqual(self.asked(rows), [])
        self.assertIn(False, seen)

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

    def test_reconvert_asks_about_the_other_exes_neither_chosen_nor_named_by_a_report(self):
        self.exe('Sonic (2)', self.one.sha256)
        rows = {Path(row.executable).stem if EXT else Path(row.executable).name: row for row in self.listed()}
        names = lambda chosen, **options: sorted({Path(copy['path']).name for copies in beside(
            [rows[name] for name in chosen], list(rows.values()), **options)[0].values() for copy in copies})
        title, rows['Sonic - Copy'].title = rows['Sonic - Copy'].title, 'Another title'
        for options in ({}, {'read': False}):
            self.assertEqual(names(['Sonic', 'Columns'], **options), ['Sonic (2)' + EXT, 'Sonic - Copy' + EXT])
            self.assertEqual(names(['Sonic', 'Sonic - Copy'], **options), ['Sonic (2)' + EXT], 'both are reconverted')
            self.assertEqual(names(['Sonic - Copy'], **options), ['Sonic (2)' + EXT], 'a report names « Sonic »: the converter made it')
        rows['Sonic - Copy'].title = title
        self.assertEqual(names(['Sonic - Copy']), ['Sonic (2)' + EXT], 'the converter named the game itself')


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
        for number in (first, None, 0):
            self.assertEqual(self.host.copies_answered(number, True).copies, {})
        answer = self.host.copies_answered(second, True)
        self.assertEqual({where: copy['remove'] for where, copy in answer.copies.items()}, {place(self.copy): True})
        self.assertEqual(self.host.copies_answered(second, True).copies, {})
        for said in (False, None, 1, 'true'):
            number = self.host.op_copies(['a'])['id']
            self.assertEqual([copy['remove'] for copy in self.host.copies_answered(number, said).copies.values()], [False], said)

    def test_nothing_is_asked_while_a_line_runs_nor_when_games_are_not_replaced_and_a_failure_keeps_all(self):
        self.host.line = object()
        self.assertEqual(self.host.op_copies(['a'])['copies'], [])
        self.host.line = None
        self.host.saved = {**self.host.saved, 'overwrite': False}
        self.assertEqual(self.host.op_copies(['a'])['copies'], [])
        with patch.object(self.host, 'find_copies', side_effect=OSError('a share that went away')):
            answer = self.host.op_copies(['a'])
        self.assertEqual((answer['copies'], self.host.copies_answered(answer['id'], True).copies), ([], {}))

    def test_nothing_outside_the_output_folders_is_offered(self):
        self.assertEqual(len(self.host.op_copies(['a'])['copies']), 1)
        with patch.object(self.host, 'output_folders', return_value=[self.root / 'elsewhere']):
            self.assertEqual(self.host.op_copies(['a'])['copies'], [])

    def run_queue(self, **answer):
        self.host.settings = lambda keys: {'options': {'force': True}, 'output': self.games, 'per_console': {}, 'jobs': 1, 'use_shared': False,
                                           'pad_light': None}
        with patch('retrorecomp.systems.master_system.MasterSystemProfile.convert', side_effect=self.compiler), \
                patch('retrorecomp.ui_bridge.check_firmware'):
            self.host.op_convert(['a'], **answer)
            self.ended()

    def line_about(self, path):
        """The one line of the log about this copy since the last time."""
        lines = [text for (text,), _ in self.host.log.call_args_list if text.endswith(f': {path}')]
        self.host.log.reset_mock()
        self.assertEqual(len(lines), 1, lines)
        return lines[0]

    def test_a_row_that_reaches_no_worker_and_a_request_that_starts_nothing_say_what_stays(self):
        self.one.path.write_bytes(b'\x07' * 8192)               # the ROM changed since it was added
        self.run_queue(copies=self.host.op_copies(['a'])['id'], remove_copies=True)
        self.assertIn('the conversion failed', self.line_about(self.copy))
        number = self.host.op_copies(['a'])['id']
        with self.assertRaises(ValueError):
            self.host.op_convert(['gone'], copies=number, remove_copies=True)
        self.assertIn('its game was not converted', self.line_about(self.copy))
        self.assertTrue(self.copy.is_file())

    def test_the_exes_left_unread_are_said_when_the_line_ends(self):
        # said before the line, the window cleared it with the log of the line before (the review's B5)
        with patch('retrorecomp.ui_bridge_copies.offered', return_value=([], 4)):
            number = self.host.op_copies(['a'])['id']
        self.host.log.assert_not_called()
        self.run_queue(copies=number)
        self.assertEqual(sum('4 exe(s) of the games folders' in text for (text,), _ in self.host.log.call_args_list), 1)

    def test_a_copy_reconverted_from_the_collection_is_still_the_players(self):
        # its reconversion wrote it a report of its own: the queue then took it for a former export and deleted it without a word
        copy = next(row for row in self.host.compiled_inventory.snapshot() if Path(row.executable) == self.copy)
        with patch('retrorecomp.systems.master_system.MasterSystemProfile.convert', side_effect=self.compiler):
            self.assertTrue(self.host.begin_reconvert([(copy, self.one.path)], None, Asked()))
            self.ended()
        rows = {Path(row.executable): row for row in self.host.compiled_inventory.snapshot()}
        self.assertFalse(rows[self.copy].rebuilt)
        game = rows[self.console / ('Sonic' + EXT)]
        for keys, kind in ((['a'], 'queue'), ([game.key], 'games')):
            self.assertEqual([copy['path'] for copy in self.host.op_copies(keys, kind)['copies']], [str(self.copy)])
        self.assertEqual([copy['path'] for copy in beside([game], list(rows.values()), read=False)[0][game.key]], [str(self.copy)])
        self.convert([self.one])
        self.assertEqual(self.names(), {'Sonic', 'Sonic - Copy'})
        self.assertIn('it was not asked about', self.said(self.copy))

    def test_convert_keeps_them_without_the_answer_and_removes_them_with_it(self):
        self.host.op_copies(['a'])
        self.run_queue()
        self.assertTrue(self.copy.is_file())
        self.assertIn('it was not asked about', self.line_about(self.copy))
        self.run_queue(copies=self.host.op_copies(['a'])['id'])
        self.assertTrue(self.copy.is_file())
        self.assertIn('you chose to keep it', self.line_about(self.copy))
        self.run_queue(copies=self.host.op_copies(['a'])['id'], remove_copies=True)
        self.assertIn('was removed, as you asked', self.line_about(self.copy))
        self.assertEqual(self.names(), {'Sonic'})
        self.assertEqual([Path(row.executable).name for row in self.host.compiled_inventory.snapshot()], ['Sonic' + EXT], 'the list forgets it')

    def test_rows_that_join_a_running_line_are_not_asked_about_and_keep_theirs(self):
        side = SimpleNamespace(copies=Asked(), add=Mock(), taken_up_to=Mock(), save_rows=Mock(), take_back=Mock())
        line = SimpleNamespace(batch_side=side, add_rows=Mock(return_value=None), accepting=lambda: True, pending_rows=lambda: [])
        self.host.counts = Mock()
        self.host.active = []
        self.host.hand(line, ['a'])
        self.assertEqual(side.copies.copies, {})
        # asked about before the line began, answered while it runs: the answer joins with the rows, once the line takes them
        number = self.host.op_copies(['a'])['id']
        asked = self.host.copies_answered(number, True)
        self.host.hand(line, ['a'], asked=asked)
        self.assertEqual((len(asked.copies), side.copies.copies), (1, {}), 'the line had closed')

        def takes(rows, first, on_taken):
            on_taken(0, len(rows))
            return 0
        line.add_rows = takes
        side.settings = {'options': {}}
        self.host.line = line
        with patch('retrorecomp.ui_bridge.check_firmware'):
            self.assertEqual(self.host.join(['a'], asked), ['a'])
        self.assertEqual((asked.copies, [copy['remove'] for copy in side.copies.copies.values()]), ({}, [True]))

    def test_reconvert_removes_them_with_the_answer_only_and_after_a_success(self):
        game = next(row for row in self.host.compiled_inventory.snapshot() if Path(row.executable) != self.copy)
        self.host.compiled_inventory.remember(refresh(game, {}))
        for failure, answered, left in ((None, False, {'Sonic', 'Sonic - Copy'}), (ConversionError('no'), True, {'Sonic', 'Sonic - Copy'}),
                                        (None, True, {'Sonic'})):
            self.failure = failure
            number = self.host.op_copies([game.key], kind='games')
            self.assertEqual([copy['path'] for copy in number['copies']], [str(self.copy)])
            asked = self.host.copies_answered(number['id'], answered)
            with patch('retrorecomp.systems.master_system.MasterSystemProfile.convert', side_effect=self.compiler):
                self.assertTrue(self.host.begin_reconvert([(game, self.one.path)], None, asked))
                self.ended()
            self.assertEqual(asked.copies, {})
            self.line_about(self.copy)
            self.assertEqual(self.names(), left)
            game = next(row for row in self.host.compiled_inventory.snapshot() if row.key == game.key)

    def reconvert(self, sources=None, cleaning=False, **answer):
        """Reconvert as the window asks for it: the ROM looked for, then the line."""
        game = next(row for row in self.host.compiled_inventory.snapshot() if Path(row.executable) != self.copy)
        number = self.host.op_copies([game.key], kind='games')['id']

        def resolve(games, *_, **named):
            self.host.cleaning = cleaning       # Options began to remove folders meanwhile
            return [(each, sources) for each in games]
        with patch('retrorecomp.rom_sources.RomSources.resolve', side_effect=resolve), \
                patch.object(self.host, 'take_back_from_exports', side_effect=lambda pairs: pairs), \
                patch('retrorecomp.systems.master_system.MasterSystemProfile.convert', side_effect=self.compiler):
            started = self.host.op_reconvert([game.key], copies=number, **answer)['started']
            deadline = time.monotonic() + WAIT
            while self.host.looking_up and time.monotonic() < deadline:
                time.sleep(0.01)
            self.ended()
        return started

    def test_the_answer_goes_through_the_lookup_of_the_roms(self):
        self.assertTrue(self.reconvert(sources=self.one.path))
        self.assertIn('you chose to keep it', self.line_about(self.copy))
        self.assertTrue(self.reconvert(sources=self.one.path, remove_copies=True))
        self.assertIn('was removed, as you asked', self.line_about(self.copy))
        self.assertFalse(self.copy.exists())

    def test_a_core_named_with_reconvert_leaves_out_the_copies_it_replaces(self):
        game = next(row for row in self.host.compiled_inventory.snapshot() if Path(row.executable) != self.copy)
        report = {'version': '1.0', 'system': {'id': 'sms'}, 'rom': {'sha256': self.one.sha256},
                  'simulation_identity': {'schema': 3, 'options': {'standard': 'pal'}}}
        self.copy.write_bytes(program(self.one.sha256) + export_identity.trailer(export_identity.record_of(report)))         # RR-Banked, the primary
        for saved, core, asked in (({}, None, 1), ({}, 'functions', 0), ({}, 'banked', 1), ({'sms_core': 'functions'}, None, 0), ({'sms_core': 'functions'}, 'banked', 1)):
            with self.subTest(saved=saved, core=core):
                self.host.saved.pop('sms_core', None)
                self.host.saved.update(saved)
                self.assertEqual(len(self.host.op_copies([game.key], 'games', core)['copies']), asked)

    def test_a_lookup_that_finds_no_rom_or_a_reconversion_refused_says_what_stays(self):
        self.reconvert(skip_missing=True, remove_copies=True)
        self.assertIn('its game was not converted', self.line_about(self.copy))
        with patch.object(self.host, 'can_reconvert', return_value=False):
            self.assertFalse(self.reconvert(remove_copies=True))
        self.assertIn('its game was not converted', self.line_about(self.copy))
        self.assertTrue(self.copy.is_file())

    def test_a_reconversion_that_joins_a_line_brings_its_answer(self):
        game = next(row for row in self.host.compiled_inventory.snapshot() if Path(row.executable) != self.copy)
        asked = self.host.copies_answered(self.host.op_copies([game.key], kind='games')['id'], True)
        side = SimpleNamespace(copies=Asked(), tasks=Mock(return_value=[]))

        def add_tasks(tasks, taken):
            taken()
            return True
        self.host.line, self.host.counts = SimpleNamespace(reconvert_side=side, jobs=1, per_console={}, add_tasks=add_tasks), Mock()
        with patch.object(self.host, 'joinable', return_value=True):
            self.assertTrue(self.host.begin_reconvert([(game, self.one.path)], None, asked))
        self.assertEqual((asked.copies, [copy['remove'] for copy in side.copies.copies.values()]), ({}, [True]))

    def test_a_lookup_cancelled_and_asked_again_starts_its_own_games_only(self):
        game = next(row for row in self.host.compiled_inventory.snapshot() if Path(row.executable) != self.copy)
        ask = lambda level, remove: self.host.op_reconvert(
            [game.key], level, copies=self.host.op_copies([game.key], kind='games')['id'], remove_copies=remove)
        for cancelled_in in ('the search of the ROMs', 'the look into the exports'):
            reading, over, began, looked = threading.Event(), threading.Event(), [], []

            def hold(step):
                if step == cancelled_in and not reading.is_set():
                    reading.set()
                    over.wait(WAIT)             # the first one still reads when the second has ended

            def resolve(games, *_, **named):
                hold('the search of the ROMs')
                return [(each, self.one.path) for each in games]

            def take_back(pairs):
                looked.append(threading.current_thread())
                hold('the look into the exports')
                return pairs

            def begin(chosen, level, asked, core=None):
                began.append((level, [copy['remove'] for copy in asked.copies.values()]))
                asked.copies.clear()
                return True
            with self.subTest(cancelled_in), patch('retrorecomp.rom_sources.RomSources.resolve', side_effect=resolve), \
                    patch.object(self.host, 'begin_reconvert', begin), patch.object(self.host, 'take_back_from_exports', side_effect=take_back):
                before = set(threading.enumerate())
                self.assertTrue(ask('first', False)['started'])
                self.assertTrue(reading.wait(WAIT))
                first, = [thread for thread in set(threading.enumerate()) - before if thread.name == 'retro-recomp-lookup']
                self.host.op_lookup_cancel()
                self.assertIn('you chose to keep it', self.line_about(self.copy))
                self.assertTrue(ask('second', True)['started'])
                deadline = time.monotonic() + WAIT
                while self.host.looking_up and time.monotonic() < deadline:
                    time.sleep(0.01)
                over.set()
                first.join(WAIT)
                self.assertEqual((began, self.host.looking_up), ([('second', [True])], False))
                self.assertEqual(first in looked, cancelled_in == 'the look into the exports', 'it stops where it was')

    def test_a_window_closed_with_the_card_open_starts_nothing_and_every_copy_stays(self):
        self.host.op_copies(['a'])
        self.host.close()
        self.assertIsNone(self.host.line)
        self.assertEqual(self.names(), {'Sonic', 'Sonic - Copy'})

    def test_a_pause_holds_the_copies_with_their_game(self):
        number = self.host.op_copies(['a'])['id']
        built, compiler = threading.Event(), self.compiler

        def paused(*arguments, **options):
            self.host.op_pause()
            built.set()
            return compiler(*arguments, **options)
        self.host.settings = lambda keys: {'options': {'force': True}, 'output': self.games, 'per_console': {}, 'jobs': 1, 'use_shared': False,
                                           'pad_light': None}
        with patch('retrorecomp.systems.master_system.MasterSystemProfile.convert', side_effect=paused), \
                patch('retrorecomp.ui_bridge.check_firmware'):
            self.host.op_convert(['a'], copies=number, remove_copies=True)
            self.assertTrue(built.wait(WAIT))
            self.host.op_resume()
            self.ended()
        self.assertIn('was removed, as you asked', self.line_about(self.copy))
        self.assertEqual(self.names(), {'Sonic'})

    def test_a_reconversion_kept_for_later_keeps_the_answer(self):
        self.assertTrue(self.reconvert(sources=self.one.path, cleaning=True, remove_copies=True))
        self.assertEqual(len(self.host.deferred_reconversions), 1)
        self.assertTrue(self.copy.is_file())
        self.host.log.assert_not_called()
        self.host.cleaning = False
        with patch('retrorecomp.systems.master_system.MasterSystemProfile.convert', side_effect=self.compiler):
            self.host.start_deferred()
            self.ended()
        self.assertIn('was removed, as you asked', self.line_about(self.copy))
        self.assertFalse(self.copy.exists())


if __name__ == '__main__':
    unittest.main()
