"""The automatic clean-up of what earlier versions left (leftovers.py): an authored installation that holds every kind of save and of
player's file beside what goes, compared file by file before and after."""
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
import shutil
import subprocess
import sys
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

    def date(self, days):
        return datetime.fromtimestamp(self.now - days * DAY, timezone.utc).isoformat()

    def game(self, system, sha, machine, title, days=20.0):
        exe = self.put(f'Games/{machine}/{title}.exe', b'MZ' + title.encode(), days)
        report = self.put(f'Games/{machine}/datas/reports/{title}-{sha[:12]}/conversion-report.json',
                          json.dumps({'system': system, 'rom': {'sha256': sha}, 'created_utc': self.date(days)}).encode(), days)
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
                for folder, _, names in os.walk(self.root) for name in names if name != build_cleanup.RUNS}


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

    # --- « finished » is the conversion's date, not the executable's ---------------------------------------------------------
    def kinds(self, folder):
        return [piece.kind for piece in self.plan() if folder in piece.path.name]

    def test_an_executable_written_again_does_not_end_a_later_conversion(self):
        """A cover changed in place, a game restored from a backup: the exe is dated now, its report is not."""
        sonic = next(game for game in self.here.games if game.system == 'sms')
        os.utime(sonic.executable)
        self.assertEqual(self.kinds('sms_Sonic'), [])
        report = json.loads(Path(sonic.report).read_text())
        Path(sonic.report).write_text(json.dumps({**report, 'created_utc': self.here.date(4.9)}))
        self.assertEqual(self.kinds('sms_Sonic'), ['finished'])             # the proof itself: both dates are later
        os.utime(sonic.executable, (self.here.now - 20 * DAY,) * 2)
        self.assertEqual(self.kinds('sms_Sonic'), [])                       # the earlier of the two counts

    def test_a_report_without_a_date_proves_nothing(self):
        metroid = next(game for game in self.here.games if game.system == 'nes')
        for report in ({'system': 'nes'}, {'created_utc': 'yesterday'}, {'created_utc': 5}, {'created_utc': '2026-12-01T10:00:00'}):
            Path(metroid.report).write_text(json.dumps(report))
            self.assertEqual(self.kinds('nes_Metroid'), [], report)
        Path(metroid.report).unlink()
        self.assertEqual(self.kinds('nes_Metroid'), [])

    def test_an_install_made_for_one_amiga_does_not_end_the_others_conversion(self):
        """One archive, two machines, two folders: the Amiga 500's game says nothing of the Amiga 1200's folder."""
        self.here.work(f'amiga/win-llvm/{FORMER}/{a1200_folder(A500)}', 35.1)
        self.here.settle()
        self.here.games = [game for game in self.here.games if game.identity == A500]
        self.assertEqual(self.kinds(a1200_folder(A500)), ['failed'])
        self.assertEqual(self.kinds(A500[:16]), ['finished'])

    def test_a_games_folder_inside_a_work_folder_keeps_it_whole(self):
        for place in (f'.build/snes-rom-{FAILED[:16]}', f'.build/amiga/win-llvm/{FORMER}/{A500[:16]}', f'.build/n64/win-llvm/core-{FORMER}/core'):
            with self.subTest(place=place):
                exe = self.here.put(f'{place}/Games/Mine.exe')
                card = self.here.put(f'{place}/Games/datas/saves/card1.mcd')
                self.here.settle()
                row = SimpleNamespace(system='gb', identity=MINE, executable=str(exe), report='')
                top = next(piece.path for piece in self.plan() if exe.is_relative_to(piece.path))
                before = {path: value for path, value in self.here.files().items() if path.is_relative_to(top)}
                for games, folders in (([*self.here.games, row], ()), (self.here.games, (exe.parent,))):     # a listed game, or the games folder alone
                    self.assertFalse([piece for piece in leftovers.plan(games, self.data, self.root, folders=folders) if card.is_relative_to(piece.path)])
                self.here.games.append(row)
                self.clean()
                self.assertEqual({path: value for path, value in self.here.files().items() if path.is_relative_to(top)}, before)

    def test_a_trace_written_within_the_hour_stays(self):
        trace = next(path for path, kind in self.here.goes.items() if kind == 'trace')
        os.utime(trace, (self.here.now - 1800,) * 2)
        self.assertNotIn(trace, [piece.path for piece in self.plan()])
        self.assertEqual(sum(piece.kind == 'trace' for piece in self.plan()), 3)

    def test_the_traces_of_a_report_folder_without_the_games_digest_stay(self):
        sonic = next(game for game in self.here.games if game.system == 'sms')
        folder = Path(sonic.report).parent
        renamed = folder.rename(folder.with_name('Sonic'))
        for game in self.here.games:
            if game.report == sonic.report and game is not sonic:
                game.report = str(renamed / 'conversion-report.json')
        sonic.report = str(renamed / 'conversion-report.json')
        self.clean()
        self.assertEqual(len(list(renamed.glob('validation/*/vdp.csv'))), 3)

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
        begun = [piece for piece in self.plan() if piece.kind == 'begun']   # at once: nothing ever works in such a folder
        self.assertEqual(len(begun), 2)
        for piece in begun:
            os.utime(piece.path)                                            # dated a moment ago, as the removal that stopped leaves it
        self.clean()
        self.assertFalse([path for path in (self.root / '.build').iterdir() if path.name.startswith(build_cleanup.REMOVING)])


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

    def test_an_engine_that_holds_a_link_is_left(self):
        outside = self.root.parent / 'another disk'
        outside.mkdir()
        (outside / 'mine.txt').write_text('mine')
        base = self.root / f'.build/amiga/win-llvm/{FORMER}'
        shutil.rmtree(base / 'vamiga')
        link(base / 'vamiga', outside)
        self.here.settle()
        self.clean()
        self.assertTrue((base / 'reference/player.exe').is_file())
        self.assertEqual((outside / 'mine.txt').read_text(), 'mine')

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


RUN = '''
import sys, time
from pathlib import Path
from retrorecomp import build_cleanup
with build_cleanup.hold_work_folders(Path(sys.argv[1])):
    print('held', flush=True)
    sys.stdin.readline()
'''


class AnotherProcessTests(Case):
    """A conversion of the command line, in a process of its own (`RetroRecomp convert`)."""

    def run_apart(self):
        process = subprocess.Popen([sys.executable, '-B', '-c', RUN, str(self.root)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                                   cwd=Path(__file__).resolve().parents[1])
        self.addCleanup(process.wait, 30)
        self.addCleanup(process.stdout.close)
        self.addCleanup(process.stdin.close)
        self.assertEqual(process.stdout.readline().strip(), 'held')
        return process

    def test_nothing_leaves_its_name_while_one_runs(self):
        gate = lambda: build_cleanup.no_run_begins(self.root)
        one, two = self.run_apart(), self.run_apart()                       # two at once do not wait for each other
        before = self.here.files()
        folders = [piece for piece in self.plan() if piece.kind not in ('trace', 'copy')]
        for piece in folders:
            if piece.path.name == FORMER:                                   # its games are there still: it is not asked
                self.assertIsNone(leftovers.remove(piece, self.root, gate=gate))
                continue
            with self.assertRaises(build_cleanup.ConversionRuns):
                leftovers.remove(piece, self.root, gate=gate)
        self.assertEqual(self.here.files().keys(), before.keys())
        one.communicate('\n', 30)
        with self.assertRaises(build_cleanup.ConversionRuns):
            leftovers.remove(folders[0], self.root, gate=gate)
        two.kill()                                                          # ended anyhow: the system gives the lock back
        two.wait(30)
        for piece in folders:
            self.assertIsNotNone(leftovers.remove(piece, self.root, gate=gate))

    def test_one_that_starts_waits_for_the_folder_that_is_leaving(self):
        held = []
        with build_cleanup.no_run_begins(self.root):
            worker = threading.Thread(target=lambda: held.append(self.run_apart()), daemon=True)
            worker.start()
            worker.join(1.5)
            self.assertEqual(held, [])
        worker.join(30)
        self.assertEqual(len(held), 1)

    def test_a_conversion_is_never_held_back_for_long_nor_by_a_lock_it_cannot_make(self):
        with patch.object(build_cleanup, 'RUN_WAIT', .05), build_cleanup.no_run_begins(self.root), build_cleanup.hold_work_folders(self.root):
            pass
        nowhere = self.root / 'Retro-Recomp.exe'                            # a file: no folder can be made below it
        with build_cleanup.hold_work_folders(nowhere):
            pass
        with self.assertRaises(build_cleanup.ConversionRuns), build_cleanup.no_run_begins(nowhere):
            pass

    def test_every_way_the_command_line_converts_holds_it(self):
        root = Path(__file__).resolve().parents[1]
        for name, count in (('RetroRecomp.py', 2), ('retrorecomp/netplay_recipe.py', 1)):
            text = (root / name).read_text(encoding='utf-8')
            self.assertEqual(text.count('= convert_batch('), count, name)
            self.assertEqual(text.count('with hold_work_folders():'), count, name)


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
            line=None, converting=False, cleaning=False, looking_up=False, games_running=False, media_move=None, updating=False, update_ready=None, game_process=None, program_running=None, mp_role=None,
            stop_update=threading.Event(), leftovers_lock=threading.Lock(), start_deferred=lambda: None,
            compiled_inventory=SimpleNamespace(lock=threading.Lock(), roots=[], games={game.executable: game for game in self.here.games}))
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

    LOOKING = 'Looking for what earlier versions left, in the background…'

    def test_one_line_when_it_looks_one_at_the_start_and_one_at_the_end(self):
        real, said_before = leftovers.plan, []

        def plan(*args, **options):
            said_before.append(list(self.bridge.lines))                     # said before the long measure, not after it
            return real(*args, **options)
        with patch.object(leftovers, 'plan', plan):
            self.run_it()
        self.assertEqual(said_before, [[self.LOOKING]])
        self.assertEqual(self.after(), {path: value for path, value in self.before.items() if path not in self.here.goes})
        self.assertEqual(len(self.bridge.lines), 3)
        self.assertIn('Removing', self.bridge.lines[1])
        self.assertIn('work folders of finished conversions (3), work folders of failed or stopped conversions (1)', self.bridge.lines[2])
        self.bridge.lines.clear()
        self.run_it()                                                       # not due any more
        with patch.object(leftovers, 'due', return_value=True):
            self.run_it()                                                   # due, and nothing left: silent
        self.assertEqual(self.bridge.lines, [])                             # it looked once for this version, and says no more
        with patch('retrorecomp.paths.data_directory', return_value=self.data):
            self.assertIn('(3)', self.bridge.leftovers_said())              # the page still shows it

    def test_the_look_is_said_once_a_version_even_when_the_window_closed_during_it(self):
        def closed(*args, **options):
            self.bridge.stop_update.set()
            raise InterruptedError
        with patch.object(leftovers, 'plan', closed):
            self.run_it()
        self.assertEqual(self.bridge.lines, [self.LOOKING])
        self.bridge.stop_update.clear()
        self.bridge.lines.clear()
        self.run_it()
        self.assertNotIn(self.LOOKING, self.bridge.lines)
        self.assertEqual(len(self.bridge.lines), 2)

    def test_nothing_is_said_when_nothing_can_be_there(self):
        shutil.rmtree(self.root / '.build')
        self.run_it()
        self.assertNotIn(self.LOOKING, self.bridge.lines)
        self.assertFalse(leftovers.may_be_there(self.root))

    def test_an_engine_of_another_version_alone_is_worth_a_look(self):
        shutil.rmtree(self.root / '.build')
        self.here.put(f'.build/amiga/win-llvm/{CURRENT}/reference/player.exe')
        self.assertFalse(leftovers.may_be_there(self.root))                 # this version's own
        self.here.put(f'.build/amiga/win-llvm/{FORMER}/reference/player.exe')
        self.assertTrue(leftovers.may_be_there(self.root))

    def test_nothing_goes_while_a_conversion_or_a_game_runs_and_the_rest_follows(self):
        states = [{'line': object()}, {'converting': True}, {'cleaning': True}, {'looking_up': True}, {'mp_role': 'host'}, {'program_running': object()},
                  {'games_running': True}, {'media_move': SimpleNamespace(is_alive=lambda: True)},     # a scan, the covers' move
                  {'updating': True}, {'update_ready': ('folder', 'token')},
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

    def test_it_waits_for_a_conversion_of_the_command_line(self):
        asked = []

        def run(root):
            asked.append(root)
            raise build_cleanup.ConversionRuns
        with patch.object(build_cleanup, 'no_run_begins', run):
            worker = threading.Thread(target=self.run_it, daemon=True)
            worker.start()
            time.sleep(.5)
            self.assertTrue(worker.is_alive())
            self.assertLess(len(asked), 60)                                 # it looks again now and then, and never spins
            self.assertEqual(self.after(), self.before)
        worker.join(30)
        self.assertFalse(worker.is_alive())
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
        self.bridge.lines.clear()
        self.run_it()
        self.assertNotIn(self.LOOKING, self.bridge.lines)                   # said already, for this version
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
