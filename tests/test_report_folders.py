"""One report folder per game, found by its identity (F-V11, 1.15.4): a player's 166 games had two folders each in
datas/reports, one named after the row's file name, one after its readable title, and were neither « already converted » nor
listed. In scratch folders only: no ROM, no conversion (the Master System's converter is replaced by one that writes a file)."""
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from retrorecomp.platforms import target_id  # noqa: E402
from retrorecomp import __version__, report_folders
from retrorecomp.batch import convert_batch, identify
from retrorecomp.compiled_games import Inventory, scan
from retrorecomp.core import slug
from retrorecomp.feedback import ingest

A, B = 'a' * 64, 'b' * 64
OLD = time.time() - 2 * report_folders.RECENT_SECONDS


def report(folder: Path, identity: str, executable: str, *, rebuilt=False, age=None) -> Path:
    path = folder / 'conversion-report.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {'tool': 'Retro-Recomp', 'system': {'id': 'sms'}, 'rom': {'sha256': identity}, 'executable': executable}
    if rebuilt:
        data['rebuilt'] = {'schema': 1}
    path.write_text(json.dumps(data), encoding='utf-8')
    if age is not None:
        aged(path.parent, age)
    return path


def aged(folder: Path, age: float) -> None:
    """Date a folder and what it holds, as a folder nobody wrote into since `age`."""
    for path in [*folder.rglob('*'), folder]:
        os.utime(path, (age, age))


class Scratch(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.machine = self.root / 'Master System'
        self.reports = self.machine / 'datas/reports'
        self.reports.mkdir(parents=True)


class Lookup(Scratch):
    def test_new_folders_are_named_after_the_identity_and_old_names_are_found_by_it(self):
        self.assertEqual(report_folders.name_for(A), A)
        self.assertEqual(report_folders.folder_for(self.machine, A), self.reports / A)
        old = report(self.reports / f'Action_Fighter-{A[:12]}', A, 'Action Fighter.exe')
        report(self.reports / f'Other-{B[:12]}', B, 'Other.exe')
        self.assertEqual(report_folders.find(self.machine, A), old)
        self.assertEqual(report_folders.folder_for(self.machine, A), old.parent)
        self.assertIsNone(report_folders.find(self.machine, 'c' * 64))

    def test_a_folder_whose_name_holds_the_digits_but_another_game_is_not_this_one(self):
        from types import SimpleNamespace
        from retrorecomp.queue_import import prepare_item
        other = report(self.reports / f'Lookalike-{A[:12]}', 'a' * 12 + 'f' * 52, 'Lookalike.exe')
        (self.machine / 'Lookalike.exe').write_bytes(b'MZ')
        self.assertEqual(report_folders.entries_of(self.machine, A), [])
        self.assertIsNone(report_folders.find(self.machine, A, executable='Lookalike.exe'))
        # A game with one folder is answered by its name, unread: the queue reads it and sees it is another game's.
        self.assertEqual(report_folders.find(self.machine, A), other)
        item = SimpleNamespace(system='sms', sha256=A, video_hint='ntsc', skipped=False, unknown=False, error=None)
        with patch('retrorecomp.queue_import.system_output', return_value=self.machine):
            self.assertIsNone(prepare_item(item, None, self.root)['result'])

    def test_the_choice_prefers_the_present_executable_then_a_real_report_then_the_newest(self):
        (self.machine / 'Here.exe').write_bytes(b'MZ')
        gone = report(self.reports / f'Gone-{A[:12]}', A, 'Gone.exe', age=time.time())
        here = report(self.reports / f'Here-{A[:12]}', A, 'Here.exe', age=OLD)
        self.assertEqual(report_folders.find(self.machine, A), here)
        rebuilt = report(self.reports / A, A, 'Here.exe', rebuilt=True, age=time.time())
        self.assertEqual(report_folders.find(self.machine, A), here, 'a real report before a rebuilt one')
        newer = report(self.reports / f'Here_again-{A[:12]}', A, 'Here.exe', age=time.time())
        self.assertEqual(report_folders.find(self.machine, A), newer)
        self.assertEqual(report_folders.find(self.machine, A, executable='Gone.exe'), gone)
        del rebuilt

    def test_one_listing_serves_a_whole_scan(self):
        report(self.reports / f'One-{A[:12]}', A, 'One.exe')
        listing = report_folders.Listing()
        with patch('os.scandir', wraps=os.scandir) as listed:
            for _ in range(50):
                self.assertIsNotNone(report_folders.find(self.machine, A, listing=listing))
                self.assertIsNone(report_folders.find(self.machine, B, listing=listing))
        self.assertEqual(listed.call_count, 1)


class Merge(Scratch):
    def entries(self):
        return [report_folders.entry(path) for path in sorted(self.reports.glob('*/conversion-report.json'))]

    def test_duplicates_of_the_present_executable_leave_the_listing_whole(self):
        (self.machine / 'Action Fighter.exe').write_bytes(b'MZ')
        kept = report(self.reports / f'Action_Fighter-{A[:12]}', A, 'Action Fighter.exe', age=OLD + 60)
        (kept.parent / 'native.patterns').write_text('kept', encoding='utf-8')
        older = report(self.reports / f'ActionFighter-{A[:12]}', A, 'Action Fighter.exe', age=OLD)
        (older.parent / 'native.patterns').write_text('older', encoding='utf-8')
        aged(older.parent, OLD)
        stale = report(self.reports / f'Old_name-{A[:12]}', A, 'Old name.exe', age=OLD)
        moved = report_folders.retire_duplicates(self.machine, self.entries(), os.listdir(self.machine))
        self.assertEqual({found.folder.name for found in moved}, {older.parent.name, stale.parent.name})
        self.assertEqual([path.name for path in self.reports.iterdir()], [kept.parent.name])
        merged = self.machine / 'datas' / report_folders.MERGED
        self.assertEqual((merged / older.parent.name / 'native.patterns').read_text(encoding='utf-8'), 'older')
        self.assertTrue((merged / stale.parent.name / 'conversion-report.json').is_file())
        # a second merge of the same name keeps both
        # the same name merged again and again (a converter of the release before naming it anew) keeps KEEP_MERGED of it
        for _ in range(report_folders.KEEP_MERGED + 2):
            again = report(self.reports / f'ActionFighter-{A[:12]}', A, 'Action Fighter.exe', age=OLD)
            report_folders.retire_duplicates(self.machine, self.entries(), os.listdir(self.machine))
            self.assertFalse(again.parent.exists())
        self.assertEqual(len([path for path in merged.iterdir() if path.name.startswith(again.parent.name)]),
                         report_folders.KEEP_MERGED)

    def test_recent_reports_another_present_copy_and_unanchored_games_stay(self):
        for name in ('Game.exe', 'Game - Copy.exe'):
            (self.machine / name).write_bytes(b'MZ')
        report(self.reports / f'Game-{A[:12]}', A, 'Game.exe', age=OLD)
        report(self.reports / A, A, 'Game - Copy.exe', rebuilt=True)          # another export of the same ROM, there
        report(self.reports / f'Game_new-{A[:12]}', A, 'Gone.exe')             # recent: a conversion may be writing it
        report(self.reports / f'X-{B[:12]}', B, 'X.exe', age=OLD)
        report(self.reports / f'Y-{B[:12]}', B, 'Y.exe', age=OLD)              # neither executable is there
        self.assertEqual(report_folders.retire_duplicates(self.machine, self.entries(), os.listdir(self.machine)), [])
        self.assertEqual(len(list(self.reports.iterdir())), 5)


class Guards(Scratch):
    """What is never moved (independent review of 17 December 2026)."""
    entries = Merge.entries

    def setUp(self):
        super().setUp()
        (self.machine / 'Game.exe').write_bytes(b'MZ')
        self.kept = report(self.reports / f'Game-{A[:12]}', A, 'Game.exe', age=OLD + 60)
        self.other = report(self.reports / f'Game_old-{A[:12]}', A, 'Game.exe', age=OLD)

    def retire(self):
        return report_folders.retire_duplicates(self.machine, self.entries(), os.listdir(self.machine))

    def test_a_folder_written_lately_anywhere_inside_stays(self):
        build = self.other.parent / 'validation' / 'route-1'
        build.mkdir(parents=True)
        (build / 'frame.png').write_bytes(b'new')            # a conversion writes its data before its report
        os.utime(self.other.parent, (OLD, OLD))
        os.utime(self.other.parent / 'validation', (OLD, OLD))
        self.assertEqual(self.retire(), [])
        aged(self.other.parent, OLD)
        self.assertEqual(len(self.retire()), 1)

    def test_a_game_this_process_converts_and_a_failed_move_stay(self):
        with report_folders.converting(A):
            self.assertEqual(self.retire(), [])
        with patch('os.rename', side_effect=PermissionError('in use')):
            self.assertEqual(self.retire(), [])
        self.assertTrue(self.other.is_file())

    def test_a_real_report_never_leaves_for_a_rebuilt_one(self):
        (self.machine / 'Game.exe').rename(self.machine / 'Renamed.exe')
        report(self.reports / A, A, 'Renamed.exe', rebuilt=True, age=OLD)
        self.assertEqual(self.retire(), [], 'the real reports whose executable is gone stay for the scan to claim')

    def test_an_identity_that_is_not_one_never_names_a_folder(self):
        for wrong in ('', 'x', 'A' * 63, '../' + 'a' * 61, 'g' * 64):
            self.assertRaises(ValueError, report_folders.name_for, wrong)
            self.assertRaises(ValueError, report_folders.folder_for, self.machine, wrong)
            self.assertEqual(report_folders.folder_for(self.machine, wrong, fallback='Game-old'), self.reports / 'Game-old')
            self.assertIsNone(report_folders.find(self.machine, wrong))


class ScanClaims(Scratch):
    """The scan gives a real report back to its executable before any merge, and asks no later-converter check per game."""

    def exe(self, name, extra=b''):
        path = self.machine / name
        path.write_bytes(b'MZ' + b'\0' * 64 + b'[Retro-Recomp]\0' + A.encode() + b'\0' + extra)
        return path

    def scan(self):
        from retrorecomp.compiled_games import Inventory, scan
        inventory = Inventory(self.root / 'datas/compiled-games.json', base=self.root)
        with patch('retrorecomp.batch.newer_export', return_value=False) as newer:
            self.assertEqual(scan(inventory, [self.root], {}), 1)
        return inventory.snapshot()[0], newer

    def test_a_renamed_exe_with_a_cover_applied_takes_its_real_report_back_from_a_rebuilt_one(self):
        real = report(self.reports / f'Game-{A[:12]}', A, 'Game.exe', age=OLD)
        data = json.loads(real.read_text(encoding='utf-8'))
        data.update(export_receipt={'sha256': '0' * 64}, scan_level='extended')     # the bytes changed since (a cover)
        real.write_text(json.dumps(data), encoding='utf-8')
        aged(real.parent, OLD)
        self.exe('Renamed.exe', b'cover')
        report(self.reports / A, A, 'Renamed.exe', rebuilt=True, age=OLD)
        game, newer = self.scan()
        self.assertEqual((Path(game.report), game.rebuilt, game.level), (real, False, 'extended'))
        self.assertEqual(json.loads(real.read_text(encoding='utf-8'))['executable'], 'Renamed.exe')
        self.assertEqual([path.name for path in self.reports.iterdir()], [real.parent.name])
        self.assertTrue((self.machine / 'datas' / report_folders.MERGED / A).is_dir(), 'the rebuilt one set aside')
        newer.assert_not_called()

    def test_a_large_report_is_read_and_takes_the_place_of_the_one_rebuilt_for_it(self):
        """The Nintendo 64 games of a real library (18 December 2026): reports of 32 to 55 MB, over the 16 MB limit, were taken as
        damaged; the scan had written « rebuilt » ones and the games had lost their level and version."""
        self.exe('Game.exe')
        real = report(self.reports / f'Game-{A[:12]}', A, 'Game.exe')
        data = json.loads(real.read_text(encoding='utf-8'))
        real.write_text(json.dumps({**data, 'scan_level': 'extended', 'record': 'x' * (17 << 20)}), encoding='utf-8')
        aged(real.parent, OLD)
        report(self.reports / A, A, 'Game.exe', rebuilt=True, age=OLD + 60)
        game, _ = self.scan()
        self.assertEqual((Path(game.report), game.rebuilt, game.level), (real, False, 'extended'))
        self.assertEqual([path.name for path in self.reports.iterdir()], [real.parent.name])

    def test_a_small_file_never_takes_a_buffer_of_the_limit(self):
        small, asked = report(self.reports / A, A, 'Game.exe'), []
        opened = Path.open

        def watched(path, *args, **kwargs):
            stream = opened(path, *args, **kwargs)
            read = stream.read
            self.addCleanup(stream.close)
            return type('Stream', (), {'fileno': lambda _: stream.fileno(), '__enter__': lambda me: me,
                                       '__exit__': lambda *_: stream.close(),
                                       'read': lambda _, count=-1: asked.append(count) or read(count)})()
        with patch.object(Path, 'open', watched):
            self.assertEqual(report_folders.read_report(small)['rom']['sha256'], A)
        self.assertTrue(asked and all(0 <= count <= 4096 for count in asked), asked)
        self.assertIsNone(report_folders.read_bounded(small, 10), 'a file over the limit')

    def test_a_later_converters_report_holds_the_merge_from_the_same_listing(self):
        self.exe('Game.exe')
        report(self.reports / f'Game-{A[:12]}', A, 'Game.exe', age=OLD + 60)
        report(self.reports / f'Game_old-{A[:12]}', A, 'Game.exe', age=OLD)
        later = self.reports / f'Game_later-{A[:12]}' / 'conversion-report.json'
        later.parent.mkdir()
        later.write_text(json.dumps({'tool': 'Retro-Recomp', 'system': {'id': 'a-machine-of-later'}, 'rom': {'sha256': A},
                                     'executable': 'Other.exe'}), encoding='utf-8')
        aged(later.parent, OLD)
        _, newer = self.scan()
        self.assertEqual(len(list(self.reports.iterdir())), 3)
        newer.assert_not_called()


class FolderCache(Scratch):
    """The folder cache 1.15.3 left says « unchanged » for a folder with duplicates: this release reads it once more."""

    def test_a_folder_the_release_before_recorded_is_read_once_more_and_merged(self):
        from retrorecomp import compiled_games
        exe = self.machine / 'Action Fighter.exe'
        exe.write_bytes(b'MZ' + b'\0' * 64 + b'[Retro-Recomp]\0' + A.encode() + b'\0')
        report(self.reports / f'Action_Fighter-{A[:12]}', A, exe.name, age=OLD + 60)
        report(self.reports / f'ActionFighter-{A[:12]}', A, exe.name, age=OLD)
        inventory = Inventory(self.root / 'datas/compiled-games.json', base=self.root)
        with patch.object(compiled_games, 'merge_reports', return_value=set()):        # as 1.15.3 scans
            self.assertEqual(scan(inventory, [self.root], {}), 1)
        cache = self.root / 'datas/settings' / compiled_games.FOLDERS_FILE
        data = json.loads(cache.read_text(encoding='utf-8'))
        for entry in data['folders'].values():
            entry.pop('layout')
        cache.write_text(json.dumps(data), encoding='utf-8')
        self.assertTrue(compiled_games.folders_changed(inventory, {'sms'}), 'the front-end scans the machine again')
        self.assertEqual(scan(inventory, [self.root], {}), 1)
        self.assertEqual([path.name for path in self.reports.iterdir()], [f'Action_Fighter-{A[:12]}'])
        self.assertFalse(compiled_games.folders_changed(inventory, {'sms'}))


class Upgrade(unittest.TestCase):
    """An export of 1.15.3, its report folder named after its title, stays « unchanged »: no reconversion for the new names,
    nor for the merge of its duplicates."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.output = self.root / 'Games'
        rom = self.root / 'ActionFighter.sms'
        rom.write_bytes(bytes(8192))
        self.item = identify(rom)
        for name, value in [('retrorecomp.publishing.compact_executable', None),
                            ('retrorecomp.paths.load_preferences', {}),
                            ('retrorecomp.cover_settings.load_settings', {}),
                            ('retrorecomp.library.library_root', self.root / 'bank')]:
            mocked = patch(name, return_value=value)
            mocked.start()
            self.addCleanup(mocked.stop)
        mocked = patch('retrorecomp.systems.master_system.MasterSystemProfile.convert', side_effect=self.compiler)
        self.compiler_mock = mocked.start()
        self.addCleanup(mocked.stop)

    def compiler(self, path, *, output, title, **options):
        output.mkdir(parents=True, exist_ok=True)
        exe = output / 'build.exe'
        # this platform's own kind of executable: another's is foreign (batch._foreign_binary), an ELF of this machine on Linux
        elf = b'\x7fELF\x02\x01' + bytes(12) + (183 if target_id().endswith('arm64') else 62).to_bytes(2, 'little')
        exe.write_bytes((b'MZ' if os.name == 'nt' else elf) + b' authored executable')
        data = {'tool': 'Retro-Recomp', 'system': {'id': 'sms'}, 'version': __version__, 'rom': {'name': path.name},
                'executable': exe.name,
                'runtime_feedback': ingest(self.item.system, self.item.sha256, output),
                'final_checks': [{'interpreter_percent': 0}]}
        (output / 'conversion-report.json').write_text(json.dumps(data))
        return exe

    def run_batch(self):
        return convert_batch([self.item], self.output, emit=lambda _: None)['games'][0]

    def test_a_1153_folder_is_read_where_it_is_and_its_duplicates_merge_without_a_conversion(self):
        first = self.run_batch()
        reports = Path(first['report']).parents[1]
        self.assertEqual(Path(first['report']).parent.name, self.item.sha256)
        # The layout 1.15.3 left: the folder named after the readable title the row had at its conversion...
        titled = reports / f'{slug("Action Fighter")}-{self.item.sha256[:12]}'
        os.rename(Path(first['report']).parent, titled)
        self.assertEqual(self.run_batch()['status'], 'current')
        self.assertEqual(self.compiler_mock.call_count, 1)
        self.assertEqual([path.name for path in reports.iterdir()], [titled.name], 'no new folder for the same game')
        # ...and an older one under the file's name, from a conversion before it was retitled.
        older = reports / f'{slug(self.item.title)}-{self.item.sha256[:12]}'
        older.mkdir()
        (older / 'conversion-report.json').write_bytes((titled / 'conversion-report.json').read_bytes())
        aged(older, OLD)
        self.assertEqual(self.run_batch()['status'], 'current')
        inventory = Inventory(self.root / 'datas/compiled-games.json', base=self.root)
        self.assertEqual(scan(inventory, [self.output], {}), 1)
        self.assertEqual([path.name for path in reports.iterdir()], [titled.name])
        self.assertTrue((reports.parent / report_folders.MERGED / older.name).is_dir())
        self.assertEqual(Path(inventory.snapshot()[0].report).parent, titled)
        self.assertEqual(self.run_batch()['status'], 'current')
        self.assertEqual(self.compiler_mock.call_count, 1)


if __name__ == '__main__':
    unittest.main()
