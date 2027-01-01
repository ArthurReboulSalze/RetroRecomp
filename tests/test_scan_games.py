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
from retrorecomp.compiled_games import ExeRead, ScanProgress, Stopped, _exe_facts, folders_changed, refresh_changed, scan
from tests.test_reportless_games import NOTICE, Scratch, marked, report_for, unmarked

A, B, C, D = (letter * 64 for letter in 'abcd')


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
        self.assertEqual(set(seen.opened), {'Three.exe'})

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
        return seen

    def test_one_machine_walks_no_other_machines_folder_nor_what_it_holds(self):
        (self.games / 'Mega Drive/Two.exe').unlink()
        self.assertEqual(self.walked([self.games], {}, systems={'psx'}), ['Games', 'Games/PlayStation'])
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

    def events(self, name):
        return [call.kwargs for call in self.services.channel.event.call_args_list if call.args[0] == name]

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
        nothing = {'updated': 0, 'removed': 0, 'stopped': False, 'unknown': []}
        self.assertEqual(self.asked(), {'added': 2, 'same': 0, **nothing})
        self.assertEqual(self.asked(), {'added': 0, 'same': 2, **nothing})
        marked(self.games / 'PlayStation/Three.exe', C)
        unmarked(self.games / 'PlayStation/Emulator.exe', notice=False)
        (self.games / 'Mega Drive/Two.exe').unlink()
        self.assertEqual(self.asked(systems=['psx']), {**nothing, 'added': 1, 'same': 1, 'unknown': [{'name': 'Emulator.exe', 'why': 'not_ours'}]})
        marked(self.games / 'PlayStation/One.exe', A, extra=b'another build')
        self.assertEqual(self.asked(), {**nothing, 'added': 0, 'same': 1, 'updated': 1, 'removed': 1})

    def test_a_folder_added_is_kept_for_the_next_scans_and_looked_at_alone(self):
        self.asked()
        added = self.root / 'Old disk'
        marked(added / 'Nintendo NES/Four.exe', D)
        (self.games / 'PlayStation/One.exe').unlink()
        summary = self.asked(folder=str(added))
        self.assertEqual((summary['added'], summary['same'], summary['removed']), (1, 0, 0))
        self.assertEqual(self.inventory.roots, [str(added)])
        self.assertEqual(self.asked()['removed'], 1)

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
