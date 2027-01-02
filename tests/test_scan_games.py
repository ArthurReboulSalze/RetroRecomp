"""A scan of Compiled Games the player asks (2 January 2027): one machine, one folder just added or everything; what it says while it runs (ScanProgress),
its Stop, the sentence it leaves, and that a game put aside and copied back is read once, the games already there not at all."""
from __future__ import annotations

import builtins
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import threading
import time
import unittest
from unittest.mock import Mock, patch

from retrorecomp import batch, compiled_games
from retrorecomp.compiled_games import ExeRead, FolderCache, Stopped, _exe_facts, folders_changed, refresh_changed, scan
from retrorecomp.scan_progress import ScanProgress
from tests.test_reportless_games import NOTICE, Scratch, marked, report_for, unmarked

A, B, C, D = (letter * 64 for letter in 'abcd')



def exports_of(folder, **wanted):
    """batch._export_records, these authored Windows programs taken as this system's own (on Linux, another target's are left alone)."""
    with patch.object(batch, '_foreign_binary', return_value=False):
        return list(batch._export_records(folder, **wanted))


class Opens:
    """The files opened while it is on, by name, with how much of each was read."""

    def __init__(self):
        self.opened, self.read = [], {}
        self.patches = []

    def __enter__(self):
        owner = self

        class Told(io.FileIO):
            def readinto(self, buffer):
                count = super().readinto(buffer)
                owner.read[Path(self.name).name] = owner.read.get(Path(self.name).name, 0) + (count or 0)
                return count
        real = io.open

        def opening(file, mode='r', *args, **kwargs):
            if isinstance(file, (str, os.PathLike)) and Path(file).suffix == '.exe':
                owner.opened.append(Path(file).name)
                if mode == 'rb':
                    return io.BufferedReader(Told(os.fspath(file)))
            return real(file, mode, *args, **kwargs)
        self.patches = [patch.object(builtins, 'open', opening), patch.object(io, 'open', opening)]
        for each in self.patches:
            each.start()
        return self

    def __exit__(self, *_):
        for each in self.patches:
            each.stop()


class Reads(Scratch):
    def setUp(self):
        super().setUp()
        self.folder = self.games / 'PlayStation'
        for name, identity in (('One.exe', A), ('Two.exe', B)):
            report_for(marked(self.folder / name, identity), identity, system='psx')
        scan(self.inventory, [self.games], {})

    def test_a_game_added_opens_no_executable_listed_already(self):
        report_for(marked(self.folder / 'Three.exe', C), C, system='psx')
        with Opens() as seen:
            self.assertEqual(scan(self.inventory, [self.games], {}), 3)
        self.assertEqual(seen.opened, [], 'its report names it: no file is opened at all')

    def test_a_whole_library_read_again_opens_no_executable(self):
        # from 24 December 2026 each executable of a folder read again was opened to see that it is no bundle: 47 s for 50 games on a hard disk
        for name, prepare in (('the folders forgotten', lambda: None), ('nothing known, a first scan', self.inventory.games.clear)):
            prepare()
            folders = FolderCache(self.root / 'none.json')
            with Opens() as seen:
                self.assertEqual(scan(self.inventory, [self.games], {}, folders=folders), 2)
            self.assertEqual(seen.opened, [], name)

    def test_beside_a_bundle_only_what_the_list_does_not_know_is_opened(self):
        (self.folder / 'datas/bundles/Pack').mkdir(parents=True)
        report_for(marked(self.folder / 'Three.exe', C), C, system='psx')
        with Opens() as seen:
            scan(self.inventory, [self.games], {}, folders=FolderCache(self.root / 'none.json'))
        self.assertEqual(set(seen.opened), {'Three.exe'})
        from retrorecomp.bundle_files import Finder
        with Opens() as seen:
            Finder().look([self.folder], games=self.inventory.snapshot())
        self.assertEqual(seen.opened, [])

    def test_a_conversion_reads_no_other_game_the_index_knows(self):
        marked(self.folder / 'Three.exe', C)
        scan(self.inventory, [self.games], {})
        shutil.rmtree(self.folder / 'datas/reports')
        with Opens() as seen:
            self.assertEqual(exports_of(self.folder, identities={D}), [])
        self.assertEqual(set(seen.opened), {'One.exe', 'Two.exe'}, 'never read by a scan: their reports named them')
        with Opens() as seen:
            self.assertEqual(exports_of(self.folder, identities={C}), [('Three.exe', C)])
        self.assertIn('Three.exe', seen.opened, 'its own game is proved by the file')

    def test_a_large_report_is_parsed_once(self):
        report = report_for(marked(self.folder / 'Three.exe', C), C, system='psx')
        data = json.loads(report.read_text(encoding='utf-8'))
        data['final_checks'] = [{'interpreter_percent': 0, 'frames': [{'x': 1}] * 50, 'processors': [{'role': 'second', 'interpreted': 3}]}]
        report.write_text(json.dumps(data), encoding='utf-8')
        real, read = compiled_games.read_json, []
        with patch.object(compiled_games, 'read_json', side_effect=lambda path, *a: read.append(Path(path)) or real(path, *a)):
            scan(self.inventory, [self.games], {})
        self.assertEqual(read.count(report), 1)
        light = compiled_games.light_report(data)
        self.assertEqual(light['final_checks'], [{'interpreter_percent': 0, 'processors': [{'role': 'second', 'interpreted': 3}]}])
        for says in (compiled_games.report_fallbacks, compiled_games.report_level, compiled_games.report_missing_hardware):
            self.assertEqual(says(light), says(data))
        self.assertEqual(self.listed()['Games/PlayStation/Three.exe'].status, 'fallback')

    def test_one_that_was_replaced_is_looked_at_again(self):
        marked(self.folder / 'One.exe', A, extra=b'another build')
        with Opens() as seen:
            scan(self.inventory, [self.games], {})
        self.assertEqual(set(seen.opened), {'One.exe'})

    def test_an_executable_copied_back_alone_is_read_once_and_gets_the_same_report(self):
        size = 3 << 20
        exe = marked(self.folder / 'Three.exe', C, extra=b'Retro-Recomp v1.19.2\0' + bytes(size))
        with Opens() as seen:
            scan(self.inventory, [self.games], {})
        self.assertLess(seen.read['Three.exe'], exe.stat().st_size + (1 << 20), 'the whole file once')
        report = json.loads(Path(self.listed()['Games/PlayStation/Three.exe'].report).read_text(encoding='utf-8'))
        self.assertEqual((report['export_receipt']['sha256'], report['version'], report['rom']['sha256']),
                         (hashlib.sha256(exe.read_bytes()).hexdigest(), '1.19.2', C))

    def test_a_renamed_executable_takes_its_report_back_from_the_same_read(self):
        (self.folder / 'One.exe').rename(self.folder / 'Renamed.exe')
        with patch('retrorecomp.library.file_sha256', side_effect=AssertionError('hashed already')):
            scan(self.inventory, [self.games], {})
        self.assertEqual(self.listed()['Games/PlayStation/Renamed.exe'].version, '1.11.0')

    def test_a_report_missing_while_a_conversion_ran_is_written_by_the_next_scan(self):
        marked(self.folder / 'Three.exe', C)
        scan(self.inventory, [self.games], {}, rebuild=False)
        self.assertTrue(self.listed()['Games/PlayStation/Three.exe'].reportless)
        scan(self.inventory, [self.games], {}, rebuild=False)
        self.assertTrue(folders_changed(self.inventory, {'psx'}), 'the quiet refresh of the machine sees it too')
        scan(self.inventory, [self.games], {})
        self.assertFalse(self.listed()['Games/PlayStation/Three.exe'].reportless)
        scan(self.inventory, [self.games], {})              # (a folder a scan wrote in is read once more)
        self.assertFalse(folders_changed(self.inventory, {'psx'}))

    def test_one_read_says_what_two_did_wherever_the_pieces_are_cut(self):
        for at in (*range((1 << 20) - 90, (1 << 20) + 4, 3), 200):
            path = self.root / 'cut.bin'
            path.write_bytes(b'MZ' + bytes(at) + b'Retro-Recomp v1.20.0\0' + b'[Retro-Recomp]\0' + D.encode() + b'\0' + bytes(5000))
            seen = ExeRead()
            self.assertEqual(batch._embedded_export_identity(path, seen), D)
            self.assertEqual((seen.facts(), seen.brand, seen.size), (_exe_facts(path), True, path.stat().st_size), at)
            seen.hasher.shutdown()
        for content, ours in ((b'MZ' + bytes(1 << 20) + b'another program', False), (b'MZ' + bytes((1 << 20) - 6) + NOTICE, True)):
            path.write_bytes(content)
            seen = ExeRead()
            batch._embedded_export_identity(path, seen)
            self.assertEqual((seen.brand, compiled_games.branded(path)), (ours, ours))
            seen.hasher.shutdown()


class Where(Scratch):
    def setUp(self):
        super().setUp()
        report_for(marked(self.games / 'PlayStation/One.exe', A), A, system='psx')
        report_for(marked(self.games / 'Mega Drive/Two.exe', B), B)
        report_for(marked(self.games / 'Mega Drive/mine/Three.exe', C), C)
        scan(self.inventory, [self.games], {})

    def walked(self, *args, **kwargs):
        real, seen = compiled_games.folder_signature, []
        with patch.object(compiled_games, 'folder_signature', side_effect=lambda folder: seen.append(Path(folder).relative_to(self.root).as_posix()) or real(folder)):
            scan(self.inventory, *args, **kwargs)
        return sorted(seen)             # (the folders' order on the disk is the system's)

    def test_one_machine_reads_no_other_machines_folder(self):
        (self.games / 'Mega Drive/Two.exe').unlink()
        self.assertEqual(self.walked([self.games], {}, systems={'psx'}), ['Games', 'Games/Mega Drive/mine', 'Games/PlayStation'],
                         'another machine\'s own files are not read; what stands inside may be this one\'s')
        self.assertEqual(len(self.listed()), 3, 'the other machines stay as they were')
        self.assertEqual(self.walked([self.games], {}), ['Games', 'Games/Mega Drive', 'Games/Mega Drive/mine', 'Games/PlayStation'])
        self.assertEqual(len(self.listed()), 2)

    def test_a_folder_added_is_all_that_is_looked_at_with_every_machine_in_it(self):
        added = self.root / 'Old disk'
        report_for(marked(added / 'Game Gear/Four.exe', D), D, system='gg')
        marked(added / 'Nintendo NES/Five.exe', 'e' * 64)
        (self.games / 'PlayStation/One.exe').unlink()
        self.assertEqual(self.walked([added], {}, within=True), ['Old disk', 'Old disk/Game Gear', 'Old disk/Nintendo NES'])
        found = self.listed()
        self.assertEqual((found['Old disk/Game Gear/Four.exe'].system, found['Old disk/Nintendo NES/Five.exe'].system), ('gg', 'nes'))
        self.assertIn('Games/PlayStation/One.exe', found, 'nothing outside it is judged')
        (added / 'Nintendo NES/Five.exe').unlink()
        scan(self.inventory, [added], {}, within=True)
        self.assertNotIn('Old disk/Nintendo NES/Five.exe', self.listed())


class While(Scratch):
    """What happens to the disk while a scan runs (independent review, 2 January 2027)."""

    def setUp(self):
        super().setUp()
        report_for(marked(self.games / 'Mega Drive/Two.exe', B), B)
        report_for(marked(self.games / 'PlayStation/One.exe', A), A, system='psx')
        scan(self.inventory, [self.games], {})

    def when(self, happens, **kwargs):
        """A scan during which `happens` is called, once every folder is counted and none is read."""
        real, done = ScanProgress.counted, []

        def counted(told, *figures):
            real(told, *figures)
            if not done:
                done.append(True)
                happens()
        with patch.object(ScanProgress, 'counted', counted):
            return scan(self.inventory, [self.games], {}, **kwargs)

    def test_a_game_copied_in_after_the_count_is_listed(self):
        def copied():
            report_for(marked(self.games / 'PlayStation/Three.exe', C), C, system='psx')
            marked(self.games / 'PlayStation/Four.exe', D)
        self.assertEqual(self.when(copied), 4)
        for name in ('Three', 'Four'):
            self.assertIn(f'Games/PlayStation/{name}.exe', self.listed())
        scan(self.inventory, [self.games], {})
        self.assertFalse(folders_changed(self.inventory, {'psx', 'md'}))

    def test_a_folder_that_leaves_after_the_count_takes_its_games_alone(self):
        self.when(lambda: shutil.rmtree(self.games / 'PlayStation'))
        self.assertEqual(list(self.listed()), ['Games/Mega Drive/Two.exe'])

    def test_a_drive_unplugged_during_the_scan_takes_nothing_from_the_list(self):
        away = []
        real = {name: getattr(os, name) for name in ('stat', 'lstat', 'scandir')}

        def answering(name):
            def answer(path='.', *args, **kwargs):
                if away and isinstance(path, (str, os.PathLike)) and os.path.normcase(os.fspath(path)).startswith(os.path.normcase(str(self.root))) \
                        and 'converter' not in os.fspath(path):
                    raise FileNotFoundError(2, 'no such drive', os.fspath(path))
                return real[name](path, *args, **kwargs)
            return answer
        # the drive of a path is its anchor: here the games folder's own
        anchor = patch.object(compiled_games, 'gone', side_effect=lambda path, known=compiled_games.gone: known(path) and not away)
        with patch.multiple(os, **{name: answering(name) for name in real}), anchor:
            self.when(lambda: away.append(True))
        self.assertEqual(len(self.inventory.snapshot()), 2, 'greyed, never taken out')
        scan(self.inventory, [self.games], {})
        self.assertEqual(len(self.listed()), 2)

    def test_a_machine_kept_inside_another_s_folder_is_found(self):
        marked(self.games / 'Mega Drive/PlayStation/Inside.exe', C)
        scan(self.inventory, [self.games], {}, systems={'psx'})
        self.assertIn('Games/Mega Drive/PlayStation/Inside.exe', self.listed())

    def test_a_read_that_fails_half_way_is_no_answer(self):
        exe = marked(self.games / 'PlayStation/Large.exe', D, extra=bytes(1 << 20))
        exe.write_bytes(b'MZ' + bytes(3 << 20) + exe.read_bytes()[2:])
        real = ExeRead.__call__

        def failing(seen, data):
            real(seen, data)
            if seen.size > 1 << 20:
                raise OSError(5, 'the disk does not answer')
        unknown = {}
        with patch.object(ExeRead, '__call__', failing):
            scan(self.inventory, [self.games], {}, unknown=unknown)
        self.assertEqual(unknown, {str(exe): 'unreadable'})
        self.assertEqual(exports_of(exe.parent, identities={D}), [(exe.name, D)], 'the conversion still finds it')
        scan(self.inventory, [self.games], {})
        self.assertIn('Games/PlayStation/Large.exe', self.listed())

    def test_an_answer_kept_by_a_version_that_did_not_check_it_is_read_again_once(self):
        exe = marked(self.games / 'PlayStation/Kept.exe', D)
        index = compiled_games.ExeIndex(exe.parent)
        stat = exe.stat()
        index.entries[exe.name], index.dirty = {'stat': [stat.st_size, stat.st_mtime_ns, stat.st_ino], 'platform': 'windows-x86_64', 'identity': ''}, True
        index.save({exe.name})
        self.assertEqual(exports_of(exe.parent, identities={D}), [(exe.name, D)])
        scan(self.inventory, [self.games], {})
        self.assertIn('Games/PlayStation/Kept.exe', self.listed())
        other = unmarked(self.games / 'PlayStation/Other.exe', notice=False)
        scan(self.inventory, [self.games], {})
        marked(self.games / 'PlayStation/Last.exe', C)
        with Opens() as seen:
            scan(self.inventory, [self.games], {})
        self.assertNotIn(other.name, seen.opened, 'one read to its end is known')

    def test_stop_is_heard_in_the_second_pass_of_an_old_export(self):
        exe = self.games / 'PlayStation/Old.exe'
        exe.write_bytes(b'MZ' + bytes(200) + b'[Retro-Recomp]' + bytes(6 << 20))
        cancel, passes = threading.Event(), []
        seen = ExeRead(cancel)
        self.addCleanup(seen.hasher.shutdown)
        first = ExeRead.__call__

        def told(reader, data):
            first(reader, data)
            passes.append(len(data))
            if sum(passes) >= exe.stat().st_size:
                cancel.set()                    # pressed as the first pass ends
        with patch.object(ExeRead, '__call__', told), self.assertRaises(Stopped):
            batch._embedded_export_identity(exe, seen)

    def test_the_reports_read_are_not_kept_for_the_whole_scan(self):
        folders = FolderCache(self.root / 'none.json')
        one = compiled_games.Scan(self.inventory, [self.games], {}, threading.Event(), lambda count: None, [], [], True, None, folders)
        self.inventory.games.clear()
        one.run()
        self.assertEqual(one.parsed, {})


class Bundles(Scratch):
    def setUp(self):
        super().setUp()
        self.folder = self.games / 'Mega Drive'
        self.exe = marked(self.folder / 'Two.exe', B)
        self.report = report_for(self.exe, B)
        scan(self.inventory, [self.games], {})

    def bundle(self):
        from retrorecomp.bundle_format import FOOTER, MAGIC
        return b'MZ' + bytes(5000) + bytes(FOOTER.size - 8) + MAGIC

    def test_one_put_in_the_place_of_a_listed_game_is_never_taken_for_it(self):
        from retrorecomp.bundle_files import Finder
        (self.folder / 'datas/bundles/Pack').mkdir(parents=True)
        self.exe.write_bytes(self.bundle())
        refresh_changed(self.inventory, {})             # the window comes back to the front before any scan
        with Opens() as seen:
            Finder().look([self.folder], games=self.inventory.snapshot())
        self.assertEqual(seen.opened[:1], ['Two.exe'], 'looked at as what it is now')

    def test_one_older_than_the_report_that_names_it_is_no_game(self):
        self.exe.write_bytes(self.bundle())
        old = self.report.stat().st_mtime - 5 * 86400
        os.utime(self.exe, (old, old))
        self.inventory.games.clear()
        scan(self.inventory, [self.games], {}, folders=FolderCache(self.root / 'none.json'))
        self.assertEqual(self.listed(), {})
        # a game as old, whose report says its size, is not opened
        marked(self.exe, B)
        os.utime(self.exe, (old, old))
        data = json.loads(self.report.read_text(encoding='utf-8'))
        self.report.write_text(json.dumps({**data, 'packing': {'published': {'bytes': self.exe.stat().st_size}}}), encoding='utf-8')
        with Opens() as seen:
            scan(self.inventory, [self.games], {}, folders=FolderCache(self.root / 'none.json'))
        self.assertEqual((seen.opened, list(self.listed())), ([], ['Games/Mega Drive/Two.exe']))


class Told(Scratch):
    def setUp(self):
        super().setUp()
        for number in range(6):
            identity = f'{number}' * 64
            exe = marked(self.games / ('PlayStation' if number < 4 else 'Nintendo NES') / f'{number}.exe', identity)
            if number % 2:
                report_for(exe, identity, system='psx' if number < 4 else 'nes')
        self.said = []

    def run_scan(self, known=(), **kwargs):
        told = ScanProgress(self.said.append, known, len(self.inventory.snapshot()))
        told.EVERY = 0
        scan(self.inventory, [self.games], {}, told=told, **kwargs)
        refresh_changed(self.inventory, {}, told=told)
        return told

    def test_the_folders_are_counted_before_a_total_is_said_and_the_total_never_changes(self):
        told = self.run_scan()
        counting = [fields for fields in self.said if fields.get('counting')]
        self.assertEqual(self.said[:len(counting)], counting)
        self.assertEqual([fields['folders'] for fields in counting], [1, 2, 3])
        running = self.said[len(counting):]
        self.assertEqual({(fields['folders'], fields['total']) for fields in running}, {(3, 6)})
        for figure in ('done', 'folder', 'count', 'new'):
            values = [fields[figure] for fields in running]
            self.assertEqual(values, sorted(values), figure)
        self.assertEqual((running[-1]['done'], running[-1]['folder'], running[-1]['count'], running[-1]['new']), (6, 3, 6, 6))
        self.assertIn(str(self.games / 'PlayStation' / '0.exe'), [fields['place'] for fields in running], 'a file is named before it is read')
        self.assertLessEqual({fields['machine'] for fields in running}, {'', 'psx', 'nes'})
        self.assertEqual(len(told.games), 6)

    def test_a_scan_that_finds_nothing_new_ends_at_its_total(self):
        self.run_scan()
        self.said.clear()
        told = self.run_scan(known={game.key for game in self.inventory.snapshot()})
        self.assertEqual((told.done, told.total, told.new), (12, 12, 0))

    def test_the_games_of_other_machines_in_a_folder_of_the_players_are_not_counted(self):
        for name, identity, system in (('mine.exe', C, 'psx'), ('other.exe', D, 'nes')):
            report_for(marked(self.games / 'My games' / name, identity), identity, system=system)
        scan(self.inventory, [self.games], {})
        scan(self.inventory, [self.games], {})
        told = self.run_scan(known={game.key for game in self.inventory.snapshot() if game.system == 'psx'}, systems={'psx'})
        self.assertEqual((len(told.games), told.new), (5, 0))

    def test_a_folder_without_a_file_says_nothing(self):
        lines = []
        (self.games / 'Empty').mkdir()
        scan(self.inventory, [self.games], {}, told=ScanProgress(log=lines.append))
        self.assertFalse([line for line in lines if line.startswith((f'  {self.games}:', f'  {self.games / "Empty"}:'))], lines)
        self.assertTrue([line for line in lines if line.startswith(f'  {self.games / "PlayStation"}: 4 games') and line.endswith('; read in full')], lines)

    def test_ten_lines_a_second_at_most(self):
        told = ScanProgress(self.said.append)
        told.counted(1, 10000)
        for number in range(5000):
            told.listed(str(number))
        self.assertLess(len(self.said), 30)

    def test_stop_in_the_middle_of_a_large_file_keeps_what_was_found_and_loses_nothing(self):
        scan(self.inventory, [self.games], {})
        (self.games / 'Nintendo NES/4.exe').unlink()
        marked(self.games / 'PlayStation/Large.exe', D, extra=bytes(4 << 20))
        cancel, real = threading.Event(), ExeRead.__call__

        def reading(seen, data):
            real(seen, data)
            cancel.set()
        with patch.object(ExeRead, '__call__', reading):
            scan(self.inventory, [self.games], {}, cancel=cancel)
        self.assertEqual(len(self.listed()), 6, 'none added, none taken away')
        self.assertFalse((self.games / f'PlayStation/datas/reports/{D}').exists())
        scan(self.inventory, [self.games], {})
        self.assertIn('Games/PlayStation/Large.exe', self.listed())
        self.assertNotIn('Games/Nintendo NES/4.exe', self.listed())

    def test_a_stopped_read_ends_at_once(self):
        cancel = threading.Event()
        cancel.set()
        seen = ExeRead(cancel)
        with self.assertRaises(Stopped):
            seen(b'x')
        seen.hasher.shutdown()

    def test_why_a_file_is_no_game_of_the_list(self):
        unmarked(self.games / 'PlayStation/Old export.exe')
        unmarked(self.games / 'PlayStation/Emulator.exe', notice=False)
        marked(self.games / 'Nowhere/Lost.exe', D)
        later = unmarked(self.games / 'Nintendo NES/Later.exe')
        report = report_for(later, C, system='nes')
        report.write_text(report.read_text(encoding='utf-8').replace('"nes"', '"a-machine-of-later"'), encoding='utf-8')
        for turn in ('read', 'kept from the last scan'):
            unknown = {}
            scan(self.inventory, [self.games], {}, unknown=unknown)
            self.assertEqual({Path(path).name: why for path, why in unknown.items()},
                             {'Old export.exe': 'no_identity', 'Emulator.exe': 'not_ours', 'Lost.exe': 'no_system', 'Later.exe': 'later'}, turn)


class Bridge(Scratch):
    def setUp(self):
        super().setUp()
        from retrorecomp.ui_bridge_games import GamesServices
        self.services = GamesServices.__new__(GamesServices)
        self.services.games_setup()
        self.services.channel, self.services.line, self.services.saved = Mock(), None, {}
        self.services.compiled_inventory, self.services.games_records, self.services.look_for_bundles = self.inventory, lambda: [], lambda: None
        report_for(marked(self.games / 'PlayStation/One.exe', A), A, system='psx')
        report_for(marked(self.games / 'Mega Drive/Two.exe', B), B)
        roots = patch('retrorecomp.ui_bridge_games.default_roots', return_value=[self.games])
        roots.start()
        self.addCleanup(roots.stop)
        self.setUpLog()

    def events(self, name):
        return [call.kwargs for call in self.services.channel.event.call_args_list if call.args[0] == name]

    def setUpLog(self):
        self.lines = []
        self.services.log = self.lines.append

    def asked(self, **fields):
        before = len(self.events('games_done'))
        self.assertEqual(self.services.op_games_scan(**fields), {'started': True})
        for _ in range(1000):
            if len(self.events('games_done')) > before and not self.services.games_running:
                break
            time.sleep(0.01)
        done = self.events('games_done')[-1]
        self.assertIsNone(done['error'])
        return done['summary']

    def test_the_sentence_a_scan_leaves(self):
        nothing = {'moved': 0, 'updated': 0, 'removed': 0, 'missing': 0, 'stopped': False, 'away': [], 'unrecognised': 0, 'unknown': []}
        self.assertEqual(self.asked(), {'added': 2, 'same': 0, **nothing})
        self.assertEqual(self.asked(), {'added': 0, 'same': 2, **nothing})
        marked(self.games / 'PlayStation/Three.exe', C)
        unmarked(self.games / 'PlayStation/Emulator.exe', notice=False)
        (self.games / 'Mega Drive/Two.exe').unlink()
        self.assertEqual(self.asked(systems=['psx']), {**nothing, 'added': 1, 'same': 1, 'unrecognised': 1, 'unknown': [{'name': 'Emulator.exe', 'why': 'not_ours'}]})
        marked(self.games / 'PlayStation/One.exe', A, extra=b'another build')
        self.assertEqual(self.asked(), {**nothing, 'added': 0, 'same': 1, 'updated': 1, 'removed': 1})

    def test_the_log_says_what_is_scanned_each_folder_each_change_and_the_total(self):
        self.asked()
        folder = self.games / 'PlayStation'
        marked(folder / 'Three.exe', C)
        unmarked(folder / 'Emulator.exe', notice=False)
        marked(folder / 'One.exe', A, extra=b'another build')
        (self.root / 'elsewhere').mkdir()
        (self.games / 'Mega Drive/Two.exe').rename(self.games / 'Mega Drive/Two again.exe')
        self.lines.clear()
        summary = self.asked()
        self.assertEqual((summary['added'], summary['moved'], summary['updated'], summary['same'], summary['removed']), (1, 1, 1, 0, 0))
        log = '\n'.join(self.lines)
        for said in ('3 folders, 4 files to look at', f'{folder}: 2 games, 1 new (', 's); changed since the last scan, read again', 'Mega Drive: 1 game, 1 new (',
                     '    renamed: Two.exe is now Two again.exe', f'  In {folder}:\n    new: Three.exe\n    replaced by another file: One.exe', 'not recognised: Emulator.exe (not made by Retro-Recomp)'):
            if said.startswith('not recognised'):
                self.assertNotIn(said, log, 'a scan of everything names what may be a game')
            else:
                self.assertIn(said, log)
        self.assertRegex(self.lines[-1], r'^Scan done in \d+\.\d s: 1 game added, 0 unchanged, 0 removed, 1 moved, 1 replaced\.$')
        self.lines.clear()
        self.asked(systems=['psx'])
        self.asked(systems=['psx'])
        self.assertIn('    not recognised: Emulator.exe (not made by Retro-Recomp)', self.lines)
        self.assertTrue(any(line.startswith(f'  {folder}: 2 games, nothing changed (') for line in self.lines), self.lines)

    def test_folders_last_read_by_an_earlier_version_say_so_in_the_log_and_in_the_progress(self):
        self.asked()
        path = self.inventory.directory / 'settings' / 'game-folders.json'
        path = next(iter(self.root.rglob('game-folders.json')))
        data = json.loads(path.read_text(encoding='utf-8'))
        for entry in data['folders'].values():
            entry['layout'] = 1
        path.write_text(json.dumps(data), encoding='utf-8')
        self.lines.clear()
        with patch.object(ScanProgress, 'EVERY', 0):
            self.asked()
        self.assertTrue(any('; last read by an earlier version, read again' in line for line in self.lines), self.lines)
        self.assertTrue(any(fields['again'] for fields in self.events('games_progress')))

    def test_a_game_moved_says_from_where_and_many_new_ones_are_summed_up(self):
        place = str(self.root / 'Games')
        row = lambda number, folder='A': (f'{number:064}', 1, 2, os.path.join(place, folder, f'{number}.exe'))
        before = {'moved': row(0)}
        now = {'there': row(0, 'B'), **{f'new {number}': row(number) for number in range(1, 2001)}}
        lines = []
        summary = ScanProgress(None, before, log=lines.append).changes(now)
        self.assertEqual((summary['added'], summary['moved'], summary['removed']), (2000, 1, 0))
        self.assertIn(f'    moved: 0.exe, from {os.path.join(place, "A")}', lines)
        self.assertEqual((len([line for line in lines if line.startswith('    new: ')]), lines[51]), (51, '    new: and 1,950 more'))

    def test_a_step_that_lasts_says_what_it_is_at(self):
        exe = marked(self.games / 'PlayStation/Three.exe', C, extra=bytes(3_000_000))
        real = batch._embedded_export_identity

        def slow(path, seen=None):
            time.sleep(0.5)
            return real(path, seen)
        with patch.object(ScanProgress, 'SLOW', 0.15), patch.object(ScanProgress, 'BEAT', 0.02), patch.object(batch, '_embedded_export_identity', side_effect=slow):
            self.asked()
        said = [line for line in self.lines if f'still at {exe} (3 MB), for ' in line]
        self.assertEqual(len(said), 1, self.lines)
        self.assertIn(str(exe), [fields['place'] for fields in self.events('games_progress')], 'the panel names it while it is read')

    def test_a_rescan_and_a_deletion_say_what_they_did(self):
        self.asked()
        self.lines.clear()
        self.services.op_games_rescan([game.key for game in self.inventory.snapshot()])
        for _ in range(500):
            if not self.services.games_running:
                break
            time.sleep(0.01)
        self.assertEqual(len([line for line in self.lines if ', checked' in line]), 2, self.lines)
        self.assertTrue(self.lines[-1].startswith('Rescan done in '))

    def test_a_folder_added_is_kept_for_the_next_scans_and_looked_at_alone(self):
        self.asked()
        added = self.root / 'Old disk'
        marked(added / 'Nintendo NES/Four.exe', D)
        (self.games / 'PlayStation/One.exe').unlink()
        summary = self.asked(folder=str(added))
        self.assertEqual((summary['added'], summary['same'], summary['removed']), (1, 0, 0))
        self.assertEqual(self.inventory.roots, [str(added)])
        self.assertEqual(self.asked()['removed'], 1)

    def test_a_folder_that_does_not_answer_is_said_and_one_added_is_not_kept(self):
        self.asked()
        self.games.rename(self.root / 'unplugged')
        with patch('retrorecomp.compiled_games.gone', return_value=False):
            summary = self.asked()
        self.assertEqual((summary['away'], summary['missing'], summary['same'], summary['removed']), ([str(self.games)], 2, 0, 0))
        self.assertIn(f'  cannot be read: {self.games}', self.lines)
        self.assertIn('2 out of reach', self.lines[-1])
        summary = self.asked(folder=str(self.root / 'Not there'))
        self.assertEqual((summary['away'], self.inventory.roots), ([str(self.root / 'Not there')], []))

    def test_a_folder_of_foreign_programs_does_not_fill_the_log(self):
        for number in range(60):
            for name in range(4):
                unmarked(self.root / f'Programs/{number}/tool {name}.exe', notice=False)
        for turn in ('first', 'again'):
            self.lines.clear()
            summary = self.asked(folder=str(self.root / 'Programs'))
            self.assertLess(len(self.lines), 120, turn)
            self.assertIn('  not recognised: and 190 more', self.lines)
            self.assertTrue(any('60 folders without a game' in line for line in self.lines), self.lines)
            self.assertEqual((len(summary['unknown']), summary['unrecognised']), (50, 240))

    def test_a_list_that_cannot_be_sent_still_ends_the_scan(self):
        self.services.games_records = Mock(side_effect=ValueError('a damaged row'))
        self.services.op_games_scan()
        for _ in range(500):
            if self.events('games_done'):
                break
            time.sleep(0.01)
        done = self.events('games_done')[-1]
        self.assertEqual((done['error'], done['games'], done['waiting'], self.services.games_running), ('a damaged row', None, False, False))
        self.services.games_records = lambda: []
        self.assertEqual(self.asked()['same'], 2, 'the next one runs')

    def test_a_quiet_refresh_says_nothing(self):
        self.services.scan_machines({'psx'}, {})
        self.assertEqual(self.events('games_progress'), [])

    def test_stop_takes_back_a_scan_that_waits_for_a_refresh(self):
        release = threading.Event()
        self.addCleanup(release.set)
        self.services.games_work(lambda: release.wait(5))
        self.services.op_games_scan(systems=['psx'])
        self.services.op_games_scan_stop()
        self.assertTrue(self.events('games_done')[-1]['summary']['stopped'])
        release.set()
        for _ in range(500):
            if not self.services.games_running:
                break
            time.sleep(0.01)
        self.assertEqual(self.inventory.snapshot(), [])

    def test_a_stopped_scan_says_so_and_the_next_one_runs(self):
        self.asked()
        shutil.rmtree(self.games / 'Mega Drive')
        real = compiled_games.folder_signature

        def signature(folder):
            self.services.games_cancel.set()
            return real(folder)
        with patch.object(compiled_games, 'folder_signature', side_effect=signature):
            summary = self.asked()
        self.assertEqual((summary['stopped'], summary['removed'], summary['same']), (True, 0, 2))
        self.assertEqual(self.asked()['removed'], 1)


if __name__ == '__main__':
    unittest.main()
