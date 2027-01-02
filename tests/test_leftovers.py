"""The automatic clean-up of what earlier versions left (leftovers.py): an authored installation that holds every kind of save and of
player's file beside what goes, compared file by file before and after."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from retrorecomp import amiga_conversion, build_cleanup, leftovers, ui_bridge_options
from retrorecomp.library import entry_lock
from tests import bridge_host
from tests.test_build_cleanup import link

DAY = 86400
digest = lambda text: hashlib.sha256(text.encode()).hexdigest()
NES, SONIC, GEAR, A500, A1200, FAILED, YOUNG, GONE, MINE = (digest(name) for name in (
    'nes', 'sonic', 'gear', 'a500', 'a1200', 'failed', 'young', 'gone', 'mine'))
CURRENT, FORMER = 'c' * 12, 'f' * 12
TRACE = b'frame,vram_h,cram_h,reg_h,ram_h,r8,r9,r0,r1,sp,pixels_h\n1,be7f,eebe,4e27,8d9b,00,00,00,00,DFF0,abfd\n'


def a1200_folder(sha):
    return hashlib.sha256(f'{sha}:{amiga_conversion.MODELS["a1200"].number}'.encode()).hexdigest()[:16]


class Installation:
    """A packaged installation as 1.15 left it. `goes` and `stays`: its files, by what the clean-up must do with them."""

    def __init__(self, root: Path):
        self.root, self.now = root, time.time()
        self.goes, self.games = {}, []
        for write in (self.work_folders, self.engines, self.reports, self.lists, self.the_players):
            write()

    def put(self, name, text=b'x' * 100, days=60.0, goes=None):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text)
        os.utime(path, (self.now - days * DAY,) * 2)
        if goes:
            self.goes[path] = goes
        return path

    def settle(self):
        """Every folder dated as a copy of the installation dates them (two hours ago), which says nothing of their files."""
        for folder, names, _ in os.walk(self.root):
            for name in names:
                os.utime(Path(folder, name), (self.now - 7200,) * 2)

    def game(self, system, sha, machine, title, days=20.0):
        exe = self.put(f'Games/{machine}/{title}.exe', b'MZ' + title.encode(), days)
        report = self.put(f'Games/{machine}/datas/reports/{title}-{sha[:12]}/conversion-report.json',
                          json.dumps({'system': system, 'rom': {'sha256': sha}}).encode(), days)
        self.games.append(SimpleNamespace(system=system, identity=sha, executable=str(exe), report=str(report)))

    def work(self, name, days, goes=None):
        for file in ('generated/game.c', 'build/game.exe', 'lock/entry.lock'):
            self.put(f'.build/{name}/{file}', days=days, goes=goes)

    def work_folders(self):
        self.game('nes', NES, 'Nintendo NES', 'Metroid')
        self.game('sms', SONIC, 'Master System', 'Sonic')
        self.game('gg', GEAR, 'Game Gear', 'Columns')
        self.game('amiga', A500, 'Amiga', 'Lotus 2', 35)
        self.game('a1200', A1200, 'Amiga 1200', 'Bagitman', 35)
        copied = self.put('Games/Master System/Sonic (my copy).exe', days=20)           # a second row with the same report
        self.games.append(SimpleNamespace(**{**vars(self.games[1]), 'executable': str(copied)}))
        # the game is there and every file is older than it
        self.work(f'nes_Metroid_{NES[:12]}_1b0c621a_ntsc', 20.1, 'finished')
        self.work(f'amiga/win-llvm/{FORMER}/{a1200_folder(A1200)}', 35.1, 'finished')
        self.work(f'amiga/win-llvm/{FORMER}/{A500[:16]}', 35.1, 'finished')
        # a later conversion of the same game failed: its folder waits as any other
        self.work(f'sms_Sonic_887D9F6B_{SONIC[:12]}_banked', 5)
        # failed or stopped, by age
        self.work(f'snes-rom-{FAILED[:16]}', 31, 'failed')
        self.work(f'snes-rom-{YOUNG[:16]}', 29)
        # the game left the list, or its file is gone: 30 days too
        self.games.append(SimpleNamespace(system='gb', identity=GONE, executable=str(self.root / 'Games/Game Boy/Gone.exe'), report=''))
        self.work(f'gb_Gone_{GONE[:12]}_0123abcd', 10)
        # a removal an earlier session began
        self.work(build_cleanup.REMOVING + '0123456789abcdef', 3, 'begun')
        # no rule names these
        for name in ('object-store/a/b', 'native-source/x', 'nes-compiler/y', 'my notes/z', 'nes_Metroid/old', 'amiga/win-llvm/notes/z',
                     f'amiga/mac/{FORMER}/reference/r'):
            self.put(f'.build/{name}', days=400)

    def engines(self):
        for base, days, goes in ((FORMER, 40, 'engine'), (CURRENT, 40, None), ('a' * 12, 10, None)):
            for file in ('reference/player.exe', 'reference-lock/entry.lock', 'vamiga/Core/a.cpp', 'vamiga-lock/entry.lock'):
                self.put(f'.build/amiga/win-llvm/{base}/{file}', days=days, goes=goes)
        # one that holds what no version put there, and one a young failed conversion is in
        self.put(f'.build/n64/win-llvm/{FORMER}/reference/player.exe', days=40)
        self.put(f'.build/n64/win-llvm/{FORMER}/my notes.txt', days=40)
        self.put(f'.build/n64/win-llvm/{"b" * 12}/reference/player.exe', days=40)
        self.work(f'n64/win-llvm/{"b" * 12}/{YOUNG[:16]}', 12)
        self.put(f'.build/n64/win-llvm/core-{FORMER}/core/a.c', days=40, goes='engine')
        self.put(f'.build/n64/win-llvm/core-{CURRENT}/core/a.c', days=40)

    def reports(self):
        for machine, title, sha in (('Master System', 'Sonic', SONIC), ('Game Gear', 'Columns', GEAR)):
            folder = f'Games/{machine}/datas/reports/{title}-{sha[:12]}'
            for route in ('demo', 'play'):
                self.put(f'{folder}/validation/{route}/vdp.csv', TRACE, goes='trace')
                for name in ('frame.png', 'result.json', 'runtime.log'):
                    self.put(f'{folder}/validation/{route}/{name}')
            self.put(f'{folder}/game.toml')
            self.put(f'{folder}/vdp.csv', TRACE)                            # not where the converter puts one
            self.put(f'{folder}/validation/mine/vdp.csv', b'my;own;table\n')
        self.put('Games/Master System/datas/reports/Unlisted-0123456789ab/validation/demo/vdp.csv', TRACE)
        self.put(f'Games/Nintendo NES/datas/reports/Metroid-{NES[:12]}/validation/demo/vdp.csv', TRACE)

    def lists(self):
        for name in ('compiled-games.before-path-migration.json', 'knowledge/imported.json.gz.migrated',
                     'knowledge/imported-observations.json.gz.migrated', 'knowledge/shared-cursors.json.migrated'):
            self.put('datas/' + name, goes='copy')
        for name in ('settings/compiled-games.json', 'knowledge/imported/store.json', f'knowledge/imported/nes/{NES}.json.gz',
                     'compiled-games.avant-20261120-2006.json', 'knowledge/imported.json.gz.unreadable', 'knowledge/qualified.json.gz',
                     'knowledge/base/state.json', 'knowledge/base/v2/store.json', 'settings/queue-20261201-101010.json'):
            self.put('datas/' + name)

    def the_players(self):
        """What is never touched, in every machine's games folder and in the converter's own data."""
        for machine in ('Nintendo NES', 'Master System', 'Game Gear', 'Amiga', 'Amiga 1200', 'PlayStation', 'Neo Geo', 'X68000', 'Atari ST'):
            for name in ('saves/Game.sav', 'saves/Game.srm', 'saves/Game.eep', 'saves/Game-0123.rrsram', 'saves/NeoGeo-key.rrsave', 'saves/Game.sav.bak',
                         'saves/card1.mcd', 'saves/card2.mcr', 'saves/disk1.adf', 'saves/Game.20261201.old', 'states/Game.rrstate', 'states/Game-1.state',
                         'sessions/last.rrsession', 'settings/Game.json', 'Game.ini', 'feedback/Game.jsonl', 'play-records/Game.json',
                         'reports-merged/Old-0123456789ab/conversion-report.json', 'vdp.csv'):
                self.put(f'Games/{machine}/datas/{name}')
            self.put(f'Games/{machine}/My folder/vdp.csv', TRACE)
            self.put(f'Games/{machine}/My folder/datas/reports/x/validation/demo/vdp.csv', TRACE)
        for name in ('settings/Retro-Recomp.json', 'settings/front-end.json', 'online/account.json', f'library/nes/{NES}/compilation.json',
                     f'library/amiga/{A500}/observations.json', 'bios/kick13.rom', 'bios/vdp.csv', 'BoxArt/mine.png', 'Artwork/NES/covers/Metroid.png',
                     f'game-cards/nes/{NES}/cover.png', 'logs/conversions/a.log', 'pending-batches/a.json', 'x68000-development/a/observations.json',
                     'tools/llvm/clang.exe', 'wall-covers/a'):
            self.put('datas/' + name)
        for name in ('Retro-Recomp.exe', 'Retro-Recomp-base.zip', 'ROMS/Sonic.sms', f'ROMS/nes_Metroid_{NES[:12]}_1b0c621a_ntsc/mine.nes',
                     '.deps/SDL/a.c', 'My saves/vdp.csv', 'Retro-Recomp.7z'):
            self.put(name)

    def files(self):
        """Every file there, with its bytes and its date."""
        return {Path(folder, name): (Path(folder, name).read_bytes(), os.stat(Path(folder, name)).st_mtime_ns)
                for folder, _, names in os.walk(self.root) for name in names}


def current(system):
    return frozenset((CURRENT, 'core-' + CURRENT))


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve() / 'Retro-Recomp'
        self.data = self.root / 'datas'
        self.here = Installation(self.root)
        self.here.settle()
        bases = patch.object(build_cleanup, 'current_bases', current)
        bases.start()
        self.addCleanup(bases.stop)

    def plan(self):
        return leftovers.plan(self.here.games, self.data, self.root)

    def clean(self):
        return {piece: leftovers.remove(piece, self.root) for piece in self.plan()}

    def assertOnlyGone(self, before, gone):
        """Exactly these files left, and every other is there with its bytes and its date."""
        after = self.here.files()
        self.assertEqual(sorted(map(str, before.keys() - after.keys())), sorted(map(str, gone)))
        self.assertEqual(after, {path: value for path, value in before.items() if path not in gone})
        self.assertEqual(len(after), len(before) - len(gone))


class PlanTests(Case):
    def test_exactly_what_the_rules_name_goes_and_every_other_file_stays(self):
        before = self.here.files()
        self.assertGreater(len(before), 250)
        pieces = self.plan()
        self.assertEqual(self.here.files(), before)                         # the plan reads only
        counts = {kind: sum(piece.kind == kind for piece in pieces) for kind in leftovers.KINDS}
        self.assertEqual(counts, {'finished': 3, 'failed': 1, 'begun': 1, 'engine': 2, 'trace': 4, 'copy': 4})
        self.assertEqual(sum(piece.size for piece in pieces), sum(len(before[path][0]) for path in self.here.goes))
        for path, kind in self.here.goes.items():
            owner = max((piece for piece in pieces if path.is_relative_to(piece.path)), key=lambda piece: len(piece.path.parts))
            self.assertEqual(owner.kind, kind, path)
        freed = self.clean()
        self.assertNotIn(None, freed.values())
        self.assertEqual(sum(freed.values()), sum(len(before[path][0]) for path in self.here.goes))
        self.assertOnlyGone(before, set(self.here.goes))
        self.assertEqual(self.plan(), [])                                   # and nothing more the next time

    def test_a_player_without_what_replaced_a_copy_keeps_the_copy(self):
        (self.data / 'knowledge/imported/store.json').unlink()
        (self.data / 'settings/compiled-games.json').unlink()
        self.assertFalse([piece for piece in self.plan() if piece.kind == 'copy'])

    def test_an_empty_list_of_games_takes_no_young_folder(self):
        self.here.games = []
        self.assertEqual({piece.kind for piece in self.plan()}, {'failed', 'begun', 'engine', 'copy'})

    def test_a_folder_written_within_the_hour_or_locked_stays(self):
        name = self.root / f'.build/nes_Metroid_{NES[:12]}_1b0c621a_ntsc'
        os.utime(name / 'generated')
        locked = self.root / f'.build/amiga/win-llvm/{FORMER}/{A500[:16]}'
        before = self.here.files()
        with entry_lock(locked / 'lock', timeout=0):
            self.clean()
        for path in (name, locked):
            kept = {file: value for file, value in before.items() if file.is_relative_to(path)}
            self.assertTrue(kept)
            self.assertLessEqual(kept.keys(), self.here.files().keys())
        self.assertTrue((self.root / f'.build/amiga/win-llvm/{FORMER}/reference/player.exe').is_file())     # its base too

    def test_an_engine_whose_lock_is_held_stays(self):
        base = self.root / f'.build/amiga/win-llvm/{FORMER}'
        with entry_lock(base / 'reference-lock', timeout=0):
            self.clean()
        self.assertTrue((base / 'vamiga/Core/a.cpp').is_file())

    def test_an_engine_stays_when_this_version_cannot_name_its_own(self):
        def refused(system):
            raise OSError('unreadable')
        with patch.object(build_cleanup, 'current_bases', refused):
            self.assertFalse([piece for piece in self.plan() if piece.kind == 'engine'])

    def test_what_changed_since_the_plan_stays(self):
        pieces = self.plan()
        changed = {}
        for piece in pieces:
            file = piece.path if piece.path.is_file() else next(path for path in self.here.goes if path.is_relative_to(piece.path))
            file.write_bytes(b'written since')
            changed[file] = piece.kind
            os.utime(file, (self.here.now - 8000,) * 2)      # not within the hour: the date alone says it
        self.here.settle()
        self.assertEqual({leftovers.remove(piece, self.root) for piece in pieces}, {None})
        self.assertTrue(all(file.read_bytes() == b'written since' for file in changed))

    def test_a_removal_that_stops_part_way_is_ended_by_the_next(self):
        piece = next(piece for piece in self.plan() if piece.kind == 'failed')
        with patch.object(build_cleanup, '_delete_tree', side_effect=OSError('held')):
            self.assertIsNone(leftovers.remove(piece, self.root))
        self.assertFalse(piece.path.exists())
        self.here.settle()
        self.assertEqual(sum(piece.kind == 'begun' for piece in self.plan()), 2)


class LinkTests(Case):
    def test_nothing_is_taken_through_a_link(self):
        """The same folders and files behind a link: the work folder, the machine's games, the whole .build."""
        outside = self.root.parent / 'another disk'
        name = f'nes_Metroid_{NES[:12]}_1b0c621a_ntsc'
        machine = self.root / 'Games/Master System'
        for path in (self.root / '.build' / name, machine):
            target = outside / path.name
            target.parent.mkdir(exist_ok=True)
            shutil.move(path, target)
            link(path, target)
        before = {path: path.read_bytes() for path in outside.rglob('*') if path.is_file()}
        self.assertTrue(any(path.name == 'vdp.csv' for path in before))
        self.clean()
        self.assertEqual({path: path.read_bytes() for path in outside.rglob('*') if path.is_file()}, before)
        os.rmdir(machine) if os.name == 'nt' and not machine.is_symlink() else machine.unlink()

    def test_a_whole_build_folder_behind_a_link_is_left(self):
        outside = self.root.parent / 'another disk'
        shutil.move(self.root / '.build', outside)
        link(self.root / '.build', outside)
        self.assertEqual({piece.kind for piece in self.plan()}, {'trace', 'copy'})

    def test_a_file_with_a_second_name_is_left(self):
        trace = next(path for path, kind in self.here.goes.items() if kind == 'trace')
        try:
            os.link(trace, self.root / 'My saves/trace.csv')
        except OSError:
            self.skipTest('No hard links on this disk.')
        self.clean()
        self.assertTrue(trace.is_file())


class RealNamesTests(unittest.TestCase):
    def test_the_current_engine_of_every_machine_has_a_name_its_rule_reads(self):
        for system in build_cleanup._BASED:
            names = build_cleanup.current_bases(system)
            self.assertTrue(names)
            for name in names:
                self.assertEqual(build_cleanup.base_rule((system, 'win-llvm', name))[0], system, name)

    def test_a_base_is_never_a_games_project_nor_the_reverse(self):
        for parts in (('amiga', 'win-llvm', FORMER), ('n64', 'linux', 'core-' + FORMER), ('atarist', 'win', 'hatari-' + FORMER), ('c64', 'win-llvm', 'core-' + FORMER)):
            self.assertIsNotNone(build_cleanup.base_rule(parts))
            self.assertIsNone(build_cleanup.classify(parts))
        for parts in (('amiga', 'win-llvm', FORMER, A500[:16]), ('amiga', 'win-llvm', 'core-' + FORMER), ('x68', 'win', 'hatari-' + FORMER), ('psx', 'win', FORMER),
                      ('amiga', 'win-llvm'), ('amiga', 'mac', FORMER), ('cd32', 'machine', FORMER), ('object-store', 'win', FORMER)):
            self.assertIsNone(build_cleanup.base_rule(parts), parts)


class WhenTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.data = Path(folder.name)

    def test_once_after_an_update_then_every_week(self):
        self.assertTrue(leftovers.due('1.21.0', self.data))
        leftovers.remember('1.21.0', None, self.data)
        now = time.time()
        self.assertFalse(leftovers.due('1.21.0', self.data, now + 6 * DAY))
        self.assertTrue(leftovers.due('1.21.0', self.data, now + 8 * DAY))
        self.assertTrue(leftovers.due('1.21.1', self.data, now))
        self.assertTrue(leftovers.due('1.21.0', self.data, now - DAY))           # the clock went back
        (self.data / 'settings/clean-up.json').write_text('{"version": "1.21.0", "at": "x"}')
        self.assertTrue(leftovers.due('1.21.0', self.data, now))

    def test_the_last_one_that_freed_something_is_remembered(self):
        self.assertIsNone(leftovers.last(self.data))
        leftovers.remember('1.21.0', {'freed': 55_400_000_000, 'finished': 184, 'engine': 2}, self.data)
        leftovers.remember('1.21.0', None, self.data)
        self.assertEqual(leftovers.last(self.data)['finished'], 184)
        from retrorecomp.i18n import LANGUAGES, tr
        self.assertEqual(leftovers.words(leftovers.last(self.data), lambda key, **values: tr(key, 'en', **values)),
                         '55.4 GB freed: work folders of finished conversions (184), engines of former versions (2).')
        for language in LANGUAGES:
            self.assertIn('184', leftovers.words(leftovers.last(self.data), lambda key, **values: tr(key, language, **values)))


class WindowTests(Case):
    """The window's side: when it runs, what it says, and that it never stands in the way."""

    def setUp(self):
        super().setUp()
        self.bridge = bridge_host.bridge(
            line=None, converting=False, cleaning=False, looking_up=False, game_process=None, program_running=None, mp_role=None,
            stop_update=threading.Event(), leftovers_lock=threading.Lock(), start_deferred=lambda: None,
            compiled_inventory=SimpleNamespace(lock=threading.Lock(), games={game.executable: game for game in self.here.games}))
        for patched in (patch.object(ui_bridge_options, 'LEFTOVERS_AFTER', 0), patch.object(ui_bridge_options, 'LEFTOVERS_LOOK', 0.01),
                        patch('retrorecomp.run_priority.background_thread'),
                        patch('retrorecomp.game_logs.swallowed', side_effect=lambda where, error: self.fail(f'{where}: {error!r}'))):
            patched.start()
            self.addCleanup(patched.stop)
        self.before = self.here.files()

    def run_it(self):
        self.bridge.clean_leftovers(self.root, self.data)

    def after(self):
        found = self.here.files()
        found.pop(self.data / 'settings/clean-up.json', None)
        return found

    def test_one_line_at_the_start_and_one_at_the_end(self):
        self.run_it()
        self.assertEqual(self.after(), {path: value for path, value in self.before.items() if path not in self.here.goes})
        self.assertEqual(len(self.bridge.lines), 2)
        self.assertIn('in the background', self.bridge.lines[0])
        self.assertIn('work folders of finished conversions (3), work folders of failed or stopped conversions (1)', self.bridge.lines[1])
        self.bridge.lines.clear()
        self.run_it()                                                       # not due any more
        with patch.object(leftovers, 'due', return_value=True):
            self.run_it()                                                   # due, and nothing left: silent
        self.assertEqual(self.bridge.lines, [])
        with patch('retrorecomp.paths.data_directory', return_value=self.data):
            self.assertIn('(3)', self.bridge.leftovers_said())              # the page still shows it

    def test_nothing_goes_while_a_conversion_or_a_game_runs_and_the_rest_follows(self):
        states = [{'line': object()}, {'converting': True}, {'cleaning': True}, {'looking_up': True}, {'mp_role': 'host'}, {'program_running': object()},
                  {'game_process': SimpleNamespace(poll=lambda: None)}]
        for state in states:
            with self.subTest(state=state):
                usual = {name: getattr(self.bridge, name) for name in state}
                for name, value in state.items():
                    setattr(self.bridge, name, value)
                worker = threading.Thread(target=self.run_it, daemon=True)
                worker.start()
                time.sleep(.1)
                self.assertTrue(worker.is_alive())
                self.assertEqual(self.after(), self.before)
                if state is states[-1]:                                     # the game ends: the clean-up goes on
                    self.bridge.game_process = None
                    worker.join(30)
                    self.assertEqual(len(self.after()), len(self.before) - len(self.here.goes))
                else:                                                       # the window closes
                    self.bridge.stop_update.set()
                    worker.join(30)
                    self.bridge.stop_update.clear()
                    for name, value in usual.items():
                        setattr(self.bridge, name, value)
                self.assertFalse(worker.is_alive())

    def test_a_conversion_that_starts_between_two_folders_keeps_its_own(self):
        """It opens just before a folder leaves its name: that folder stays, whole, and goes once the conversion is over."""
        real, seen = leftovers.remove, []

        def remove(piece, root, *, gate):
            if not seen and piece.kind == 'finished':
                self.bridge.line = object()
                seen.append(piece)
                try:
                    return real(piece, root, gate=gate)
                finally:
                    self.assertEqual({path: value for path, value in self.after().items() if path.is_relative_to(piece.path)},
                                     {path: value for path, value in self.before.items() if path.is_relative_to(piece.path)})
                    self.bridge.line = None
            return real(piece, root, gate=gate)
        with patch.object(leftovers, 'remove', remove):
            self.run_it()
        self.assertTrue(seen)
        self.assertEqual(len(self.after()), len(self.before) - len(self.here.goes))

    def test_a_window_closed_in_the_middle_leaves_the_rest_to_the_next_start(self):
        real, done = leftovers.remove, []

        def remove(piece, root, *, gate):
            done.append(piece)
            if len(done) == 2:
                self.bridge.stop_update.set()
            return real(piece, root, gate=gate)
        with patch.object(leftovers, 'remove', remove):
            self.run_it()
        self.assertEqual(len(done), 2)
        from retrorecomp import __version__
        self.assertTrue(leftovers.due(__version__, self.data))
        self.bridge.stop_update.clear()
        self.run_it()
        self.assertEqual(len(self.after()), len(self.before) - len(self.here.goes))

    def test_a_source_tree_and_keep_build_start_nothing(self):
        with patch.object(threading, 'Thread') as thread:
            self.bridge.leftovers_at_start()                                # not a packaged installation
            with patch.object(build_cleanup, 'managed_root', return_value=self.root), patch.dict(os.environ, {build_cleanup.KEEP_VARIABLE: '1'}):
                self.bridge.leftovers_at_start()
            thread.assert_not_called()
            with patch.object(build_cleanup, 'managed_root', return_value=self.root):
                self.bridge.leftovers_at_start()
                self.bridge.leftovers_at_start()
            self.assertEqual(thread.call_count, 1)


if __name__ == '__main__':
    unittest.main()
