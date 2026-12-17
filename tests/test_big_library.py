"""A big library, made of fake executables and reports (no ROM, nothing built): every game is listed exactly once by the
library scan and recognised by the queue, whatever the player did (F-V10, F-V11, 1.15.4: « make the base solid »).

1,600 games across ten machines, each in one of these states:
  0-2  the layout 1.15.3 left: the report folder named after the row's readable title;
  3    the layout of this release: the folder named after the ROM identity;
  4    two folders for one game (the row was retitled between two conversions): the file's name, older, and the readable one;
  5    the same, the older one naming the executable the newer conversion replaced (gone);
  6    the executable moved by the player into a subfolder of his own, its report left behind;
  7    the report removed, the executable alone;
  8    the executable renamed by the player;
  9    an older revision's report claiming the same executable, which carries no identity (the SMS exports before 1.11.0).
The Amiga's rows are games of an archive (a file of several games: one row per game, each its own identity); the Neo Geo's
reports carry the cartridge and BIOS keys. A second scan changes nothing. The folder cache 1.15.3 leaves is in
test_report_folders (Upgrade)."""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from retrorecomp import report_folders
from retrorecomp.compiled_games import Inventory, scan
from retrorecomp.core import slug
from retrorecomp.paths import DATA_DIRECTORY_VARIABLE
from retrorecomp.queue_import import known_exports, prepare_item
from retrorecomp.systems import get_profile

# 1,600 games: on the owner's PC each freshly written file's first read costs a few ms (its antivirus), 2,000 took 70 s
GAMES = 1600
MACHINES = ('sms', 'gg', 'md', 'nes', 'snes', 'gb', 'amiga', 'ng', 'pce', 'psx')
NOTICE = b'\r\n## RetroRecomp\r\n\r\nMIT License\r\n'
OLD = time.time() - 3 * report_folders.RECENT_SECONDS
SCAN_SECONDS = 120           # generous (a fresh file's first read is slow under an antivirus): catches a scan that grows
                             # with the square of the library, not a busy PC


def identity(number: int) -> str:
    return hashlib.sha256(f'game-{number}'.encode()).hexdigest()


class BigLibrary(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.root = Path(cls.folder.name).resolve()
        # the data folder named once (paths.data_directory asks how the process started at each call otherwise)
        cls.environment = patch.dict(os.environ, {DATA_DIRECTORY_VARIABLE: str(cls.root / 'datas')})
        cls.environment.start()
        cls.games_root = cls.root / 'Games'
        cls.expected = {}            # (system, identity) -> the executable the scan must list
        cls.rows = []                # what the queue gets: one item per game, titled as a fresh drop titles it
        for number in range(GAMES):
            cls.make(number)
        started = time.perf_counter()
        cls.inventory = Inventory(cls.root / 'datas/compiled-games.json', base=cls.root)
        cls.first = scan(cls.inventory, [cls.games_root], {})
        cls.seconds = time.perf_counter() - started

    @classmethod
    def tearDownClass(cls):
        cls.environment.stop()
        cls.folder.cleanup()

    @classmethod
    def machine_folder(cls, system):
        return cls.games_root / get_profile(system).export_folder

    @classmethod
    def exe(cls, path: Path, sha: str, number: int, marked=True) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'MZ' + b'\0' * 64 + ((b'[Retro-Recomp]\0' + sha.encode() + b'\0') if marked else b'')
                         + NOTICE + number.to_bytes(4, 'little'))
        return path

    @classmethod
    def report(cls, folder: Path, system: str, sha: str, executable: Path | str, title: str, *, age=None, receipt=None):
        name = executable if isinstance(executable, str) else executable.name
        data = {'tool': 'Retro-Recomp', 'version': '1.15.3', 'system': {'id': system}, 'title': title,
                'rom': {'sha256': sha, 'name': f'{title}.rom'}, 'executable': name, 'scan_level': 'standard',
                'final_checks': [{'interpreter_percent': 1}]}
        if receipt is not None:
            data['export_receipt'] = {'sha256': receipt}
        if system == 'ng':
            data.update(prepared_cartridge={'sha256': sha}, bios={'sha256': 'b' * 64})
        path = folder / 'conversion-report.json'
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding='utf-8')
        if age is not None:
            for dated in (path, path.parent):
                os.utime(dated, (age, age))
        return path

    @classmethod
    def make(cls, number: int):
        system = MACHINES[number % len(MACHINES)]
        state = (number // len(MACHINES)) % 10
        sha, machine = identity(number), cls.machine_folder(system)
        readable, file_title = f'Game {number}', f'Game{number}'
        reports = machine / 'datas/reports'
        exe = cls.exe(machine / f'{readable}.exe', sha, number, marked=state != 9)
        titled = reports / f'{slug(readable)}-{sha[:12]}'
        if state in (0, 1, 2, 6, 8, 9):
            cls.report(titled, system, sha, exe, readable, age=OLD + 100,
                       receipt=hashlib.sha256(exe.read_bytes()).hexdigest())
        elif state == 3:
            cls.report(reports / sha, system, sha, exe, readable)
        elif state in (4, 5):
            cls.report(titled, system, sha, exe, readable, age=OLD + 100)
            cls.report(reports / f'{slug(file_title)}-{sha[:12]}', system, sha, exe if state == 4 else f'{file_title}.exe',
                       file_title, age=OLD)
        if state == 6:
            sorted_folder = machine / 'Sorted' / 'ABC'[number % 3]
            sorted_folder.mkdir(parents=True, exist_ok=True)
            exe = exe.rename(sorted_folder / exe.name)
        elif state == 8:
            exe = exe.rename(exe.with_name(f'{readable} (my copy).exe'))
        elif state == 9:
            other = hashlib.sha256(f'revision-{number}'.encode()).hexdigest()
            cls.report(reports / f'{slug(readable)}-{other[:12]}', system, other, exe, readable, age=OLD)
        cls.expected[(system, sha)] = os.path.normcase(str(exe.resolve()))
        # The row a drop of the ROM makes: titled after the file (a WHDLoad name), before any readable title is known.
        variant = f'{file_title}/{file_title}.slave' if system == 'amiga' else ''
        cls.rows.append(SimpleNamespace(system=system, sha256=sha, title=file_title, key=f'{slug(file_title)}-{sha[:12]}',
                                        video_hint='ntsc', skipped=False, unknown=False, error=None, variant=variant,
                                        state=state))

    @classmethod
    def duplicate_count(cls) -> int:
        """Games of the states with two folders (4, 5) that still have more than one, by the folders' names."""
        names = {system: os.listdir(cls.machine_folder(system) / 'datas/reports') for system in MACHINES}
        return sum(1 for row in cls.rows if row.state in (4, 5)
                   and sum(name.endswith(row.sha256[:12]) for name in names[row.system]) != 1)

    def listed(self) -> dict:
        found = {}
        for game in self.inventory.snapshot():
            if os.path.isfile(game.executable):
                found.setdefault((game.system, game.identity), []).append(os.path.normcase(game.executable))
        return found

    def test_every_game_is_listed_exactly_once_where_it_is(self):
        listed = self.listed()
        missing = [key for key in self.expected if key not in listed]
        self.assertEqual(missing, [])
        twice = {key: paths for key, paths in listed.items() if len(paths) > 1}
        self.assertEqual(twice, {})
        self.assertEqual({key: paths[0] for key, paths in listed.items()}, self.expected)
        self.assertEqual(self.first, GAMES)

    def test_duplicate_folders_are_merged_and_nothing_is_deleted(self):
        self.assertEqual(self.duplicate_count(), 0)
        merged = sum(len(os.listdir(self.machine_folder(system) / 'datas' / report_folders.MERGED))
                     for system in MACHINES if (self.machine_folder(system) / 'datas' / report_folders.MERGED).is_dir())
        self.assertEqual(merged, GAMES // 10 * 2)

    def test_a_renamed_executable_keeps_its_real_report(self):
        renamed = [row for row in self.rows if row.state == 8]
        games = {(game.system, game.identity): game for game in self.inventory.snapshot()}
        for row in renamed[:50]:
            game = games[(row.system, row.sha256)]
            self.assertFalse(game.rebuilt or game.reportless, game)
            self.assertEqual(game.level, 'standard')

    def test_disagreeing_reports_never_drop_the_game(self):
        games = {(game.system, game.identity) for game in self.inventory.snapshot()}
        for row in self.rows:
            if row.state == 9:
                self.assertIn((row.system, row.sha256), games)

    def test_the_queue_recognises_every_game_dropped_again(self):
        known = known_exports(self.inventory)
        listing = report_folders.Listing()
        started = time.perf_counter()
        waiting = [row for row in self.rows
                   if prepare_item(row, None, self.games_root, known, listing)['result'] is None]
        self.assertEqual([(row.system, row.state) for row in waiting], [])
        self.assertLess(time.perf_counter() - started, SCAN_SECONDS)

    def test_a_conversion_of_a_retitled_row_writes_into_the_games_own_folder(self):
        for row in self.rows:
            if row.state in (0, 4):
                machine = self.machine_folder(row.system)
                folder = report_folders.folder_for(machine, row.sha256, executable=f'Game {self.rows.index(row)}.exe')
                self.assertEqual(folder.name, f'{slug(f"Game {self.rows.index(row)}")}-{row.sha256[:12]}')

    def test_a_second_scan_finds_the_same_and_moves_nothing(self):
        before = {system: sorted(os.listdir(self.machine_folder(system) / 'datas/reports')) for system in MACHINES}
        self.assertEqual(scan(self.inventory, [self.games_root], {}), GAMES)
        self.assertEqual({system: sorted(os.listdir(self.machine_folder(system) / 'datas/reports')) for system in MACHINES},
                         before)
        self.test_every_game_is_listed_exactly_once_where_it_is()

    def test_the_scan_stays_fast(self):
        self.assertLess(self.seconds, SCAN_SECONDS, 'the first scan, every report read')


if __name__ == '__main__':
    unittest.main()
