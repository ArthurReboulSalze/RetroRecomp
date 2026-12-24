"""An export made by a later Retro-Recomp, for a machine this converter does not know, is never rebuilt over, replaced or deleted
(batch.newer_export, 14 December 2026). On authored files: the batch, the collection's « Reconvert » (the front-end's too), « Delete
game », the covers applied and undone, and the report the scan rebuilds. « zz9 » stands for the unknown machine."""
import hashlib
import json
import os
import queue
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from retrorecomp import cover_apply, export_identity, game_removal, reconvert_run, rom_from_export
from retrorecomp.batch import convert_batch, identify, newer_export
from retrorecomp.compiled_games import Game, Inventory, scan
from retrorecomp.i18n import tr
from retrorecomp.library import atomic_json
from retrorecomp.platforms import target_id

EXT = '.exe' if os.name == 'nt' else ''
MACHINE = 183 if target_id().endswith('arm64') else 62         # a game of this computer: AArch64 or x86-64
MAGIC = b'MZ' if os.name == 'nt' else b'\x7fELF\x02\x01' + bytes(12) + MACHINE.to_bytes(2, 'little')
UNKNOWN = 'zz9'


def program(identity: str, extra: bytes = b'') -> bytes:
    return MAGIC + b'[Retro-Recomp]\0' + identity.encode() + b'\0' + extra


def export(console: Path, name: str, identity: str, machine: str, source: str | None = None):
    """An export and its report, as a converter of `machine` writes them."""
    console.mkdir(parents=True, exist_ok=True)
    exe = console / (name + EXT)
    exe.write_bytes(program(identity, b'the newer code'))
    report = console / 'datas/reports' / f'{name}-{identity[:12]}' / 'conversion-report.json'
    report.parent.mkdir(parents=True, exist_ok=True)
    atomic_json(report, {'tool': 'Retro-Recomp', 'version': '9.0.0', 'system': {'id': machine}, 'title': name,
                         'executable': exe.name, 'rom': {'sha256': identity, 'name': (source or name) + '.sms'}})
    return exe, report


def snapshot(folder: Path) -> dict:
    return {path.relative_to(folder).as_posix(): path.read_bytes() for path in folder.rglob('*') if path.is_file()}


class Scratch(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.games = self.root / 'Games'
        self.console = self.games / 'Master System'
        for patcher in (patch.dict(os.environ, {'RETRO_RECOMP_LIBRARY_DIR': str(self.root / 'knowledge')}),
                        patch('retrorecomp.publishing.compact_executable')):
            patcher.start()
            self.addCleanup(patcher.stop)

    def item(self, value: int, name: str = 'Game'):
        folder = self.root / f'roms{value}'
        folder.mkdir(exist_ok=True)
        path = folder / f'{name}.sms'
        path.write_bytes(bytes([value]) * 8192)
        return identify(path)

    def compiler(self, path, *, output, title, **options):
        output.mkdir(parents=True, exist_ok=True)
        exe = output / ('built' + EXT)
        exe.write_bytes(MAGIC + path.read_bytes()[:64])
        (output / 'conversion-report.json').write_text(json.dumps({'executable': exe.name, 'rom': {'name': path.name},
            'video_model': {'standard': 'pal'}, 'final_checks': [{'interpreter_percent': 0}]}), encoding='utf-8')
        return exe

    def convert(self, items, **options):
        log = []
        with patch('retrorecomp.systems.master_system.MasterSystemProfile.convert', side_effect=self.compiler) as compiler:
            record = convert_batch(items, self.games, emit=log.append, **options)
        return record, compiler, log


class Batch(Scratch):
    def assert_left(self, item, record, compiler, before):
        self.assertEqual([game['status'] for game in record['games']], ['skipped'])
        self.assertEqual(record['games'][0]['message'], tr('newer_export'))
        compiler.assert_not_called()
        self.assertEqual(snapshot(self.console), before)

    def test_a_newer_export_is_not_rebuilt_over_even_when_forced(self):
        item = self.item(1)
        export(self.console, 'Game', item.sha256, UNKNOWN)
        before = snapshot(self.console)
        record, compiler, log = self.convert([item], force=True)
        self.assert_left(item, record, compiler, before)
        self.assertIn(f'[1/1 - {item.title}] {tr("newer_export")}', log)

    def test_one_under_another_name_is_not_replaced(self):
        item = self.item(1)
        # Made from the same file: the batch would publish under its own title and remove this one as a previous export.
        export(self.console, 'Named by the newer one', item.sha256, UNKNOWN, source='Game')
        before = snapshot(self.console)
        record, compiler, _ = self.convert([item], force=True)
        self.assert_left(item, record, compiler, before)

    def test_one_the_player_renamed_is_not_deleted(self):
        # A machine without an identity record (a disc game): the report still names the file's former name.
        item = self.item(1)
        exe, _ = export(self.console, 'Game', item.sha256, UNKNOWN)
        exe.rename(exe.with_name('Game (mine)' + EXT))
        before = snapshot(self.console)
        record, compiler, _ = self.convert([item], force=True)
        self.assert_left(item, record, compiler, before)

    def test_a_report_folder_with_more_in_its_name_is_read(self):
        item = self.item(1)
        exe, report = export(self.console, 'Game', item.sha256, UNKNOWN)
        report.parent.rename(report.parent.with_name(report.parent.name + '-second'))
        self.assertTrue(newer_export(self.console, item.sha256, [exe]))

    def test_a_report_left_by_a_deleted_newer_export_holds_nothing_against_our_own(self):
        item = self.item(1)
        exe, _ = export(self.console, 'Game', item.sha256, UNKNOWN, source='Game')
        report = self.console / 'datas/reports' / item.key / 'conversion-report.json'
        report.parent.rename(report.parent.with_name(f'Former_title-{item.sha256[:12]}'))
        exe.write_bytes(program(item.sha256, b'our own code'))             # this release's export, under the same name
        self.assertTrue(newer_export(self.console, item.sha256, [exe]))    # nothing says yet whose bytes these are
        report.parent.mkdir(parents=True)
        atomic_json(report, {'system': {'id': 'sms'}, 'executable': exe.name, 'rom': {'sha256': item.sha256},
                             'export_receipt': {'sha256': hashlib.sha256(exe.read_bytes()).hexdigest()}})
        self.assertFalse(newer_export(self.console, item.sha256, [exe]))
        atomic_json(report, {'system': {'id': 'sms'}, 'executable': exe.name, 'rom': {'sha256': item.sha256}})
        export_identity.append(exe, {'system': {'id': 'sms'}, 'rom': {'sha256': item.sha256}})
        self.assertFalse(newer_export(self.console, item.sha256, [exe]))

    def test_an_exe_whose_report_is_lost_says_it_in_its_identity_record(self):
        item = self.item(1)
        self.console.mkdir(parents=True)
        exe = self.console / ('Game' + EXT)
        exe.write_bytes(program(item.sha256))
        export_identity.append(exe, {'system': {'id': UNKNOWN}, 'rom': {'sha256': item.sha256}})
        before = snapshot(self.console)
        record, compiler, _ = self.convert([item], force=True)
        self.assert_left(item, record, compiler, before)

    def test_the_other_games_of_the_batch_are_converted_and_the_sentence_follows_the_language(self):
        item, other = self.item(1), self.item(2, 'Other')
        exe, _ = export(self.console, 'Game', item.sha256, UNKNOWN)
        kept = exe.read_bytes()
        record, compiler, _ = self.convert([item, other], language='ja')
        self.assertEqual([game['status'] for game in record['games']], ['skipped', 'success'])
        self.assertEqual(record['games'][0]['message'], tr('newer_export', 'ja'))
        self.assertEqual(compiler.call_count, 1)
        self.assertEqual(exe.read_bytes(), kept)

    def test_a_known_machine_or_a_report_without_its_exe_holds_nothing_back(self):
        item = self.item(1)
        exe, report = export(self.console, 'Game', item.sha256, 'sms')
        self.assertFalse(newer_export(self.console, item.sha256, [exe]))
        export(self.console, 'Game', item.sha256, UNKNOWN)
        self.assertTrue(newer_export(self.console, item.sha256))
        exe.unlink()
        self.assertFalse(newer_export(self.console, item.sha256, [exe]))
        record, _, _ = self.convert([item], force=True)
        self.assertEqual(record['succeeded'], 1)


class Collection(Scratch):
    """The routes that start from a row of Compiled Games (the window's and the front-end's)."""

    def setUp(self):
        super().setUp()
        self.identity = 'a' * 64
        self.exe, self.report = export(self.console, 'Alpha', self.identity, UNKNOWN)
        self.game = Game(str(self.exe), 'sms', self.identity, 'Alpha', str(self.report))
        self.before = snapshot(self.console)

    def unchanged(self):
        self.assertEqual(snapshot(self.console), self.before)

    def test_reconvert_refuses_before_it_reads_the_rom_back_or_converts(self):
        messages = queue.Queue()
        window = SimpleNamespace(cancel=threading.Event(), messages=messages, tr=lambda key, **values: tr(key, 'en', **values))
        side = reconvert_run.ReconvertSide(window, None)
        with patch.object(rom_from_export, 'write') as taken, patch('retrorecomp.batch._convert_in_budget') as converted:
            for _, _, work in side.tasks([(self.game, rom_from_export.Embedded())], {}, 1, {}, False):
                work()
        taken.assert_not_called()
        converted.assert_not_called()
        sentence = f'Alpha: {tr("newer_export")}'
        self.assertEqual((side.counts['failed'], side.errors), (1, [sentence]))
        said = [messages.get() for _ in range(messages.qsize())]
        self.assertIn(('reconverted', 'sms', self.identity, 'error', sentence), said)
        self.unchanged()

    def test_delete_refuses_and_says_why(self):
        with self.assertRaises(game_removal.Newer):
            game_removal.plan(self.game, [self.games])
        self.unchanged()

    def test_the_window_says_the_sentence_and_deletes_nothing_of_the_selection(self):
        from retrorecomp import ui_bridge_games
        holder = next(value for value in vars(ui_bridge_games).values()
                      if isinstance(value, type) and 'op_delete_plan' in vars(value))
        other, _ = export(self.console, 'Beta', 'b' * 64, 'sms')
        ours = Game(str(other), 'sms', 'b' * 64, 'Beta')
        window = SimpleNamespace(chosen_games=lambda keys: [ours, self.game], games_running=False, line=None, saved={},
                                 game_running=lambda game: False, tr=lambda key, **values: tr(key, 'fr', **values),
                                 compiled_inventory=SimpleNamespace(roots=[str(self.games)]), delete_plans=['stale'])
        window.output_folders = lambda: holder.output_folders(window)
        with patch('retrorecomp.ui_bridge.conversion_preferences', return_value={}), \
                patch.object(ui_bridge_games, 'default_roots', return_value=[]):
            with self.assertRaises(ValueError) as said:
                holder.op_delete_plan(window, ['alpha', 'beta'])
        self.assertEqual(str(said.exception), f'Alpha: {tr("newer_export", "fr")}')
        self.assertEqual(window.delete_plans, [])
        self.assertTrue(other.is_file())

    def test_a_cover_is_neither_applied_nor_undone(self):
        backup = self.exe.with_name(self.exe.name + cover_apply.BACKUP)
        backup.write_bytes(b'an export of before')
        self.before = snapshot(self.console)
        applied = cover_apply.apply_cover(self.game, b'not read', work=self.root / 'work')
        undone = cover_apply.undo_cover(self.game)
        self.assertEqual((applied.applied, applied.reason), (False, 'newer_export'))
        self.assertEqual((undone.applied, undone.reason), (False, 'newer_export'))
        self.unchanged()

    def test_the_scan_writes_no_report_of_its_own_over_it(self):
        self.report.parent.rename(self.report.parent.parent / f'Another_title-{self.identity[:12]}')
        self.before = snapshot(self.console)
        rebuilt = []
        scan(Inventory(self.root / 'converter' / 'compiled-games.json'), [self.games], rebuilt=rebuilt)
        self.assertEqual(rebuilt, [])
        self.unchanged()


if __name__ == '__main__':
    unittest.main()
