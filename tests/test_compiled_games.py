from dataclasses import asdict
import hashlib
import json
import os
import shutil
from pathlib import Path
import tempfile
import time
from unittest import TestCase
from unittest.mock import patch
from unittest.mock import Mock
from threading import Event, Lock
from queue import Queue

from retrorecomp.compiled_games import Inventory, Game, game_from_report, refresh, scan
from retrorecomp.feedback import Observation, encode


class CompiledGamesTests(TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        # Windows CI may expose TEMP through an 8.3 alias; production readers
        # resolve paths. Compare the same canonical spelling in these fixtures.
        self.root = Path(self.temp.name).resolve()
        self.console = self.root/'Games/Master System'
        self.console.mkdir(parents=True)
        self.identity = 'a'*64
        self.exe = self.console/'Example.exe'
        self.exe.write_bytes(b'MZ[Retro-Recomp]\0'+self.identity.encode()+b'\0')
        self.report = self.console/'datas/reports/example-aaaaaaaaaaaa/conversion-report.json'
        self.report.parent.mkdir(parents=True)
        self.data = {'tool':'Retro-Recomp','version':'1.1.4','system':{'id':'sms'},
            'rom':{'sha256':self.identity,'name':'Example.sms'},'executable':self.exe.name,
            'runtime_feedback':{'identity':self.identity,'fingerprint':
                hashlib.sha256(encode([],'sms',self.identity)).hexdigest()},
            'export_receipt':{'sha256':hashlib.sha256(self.exe.read_bytes()).hexdigest()},
            'final_checks':[{'interpreter_percent':0}]}
        self.report.write_text(json.dumps(self.data),encoding='utf8')
        self.inventory = Inventory(self.root/'converter/compiled-games.json')
        self.env = patch.dict(os.environ,{'RETRO_RECOMP_LIBRARY_DIR':str(self.root/'knowledge')})
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_collection_is_restored_without_scanning_or_opening_games(self):
        game = game_from_report(self.report)
        game.source = str(self.root/'original.sms')
        self.inventory.remember(game)
        self.inventory.roots = [str(self.console)]
        self.inventory.save()
        with patch('retrorecomp.compiled_games.scan',side_effect=AssertionError('No startup scan')):
            restored = Inventory(self.inventory.path)
        self.assertEqual([asdict(g) for g in restored.snapshot()],[asdict(game)])
        self.assertEqual(restored.roots,self.inventory.roots)

    def test_the_list_names_the_core_of_a_game_whose_machine_has_the_choice(self):
        def named(**changed):
            data = {key: value for key, value in {**self.data, **changed}.items() if value is not None}
            self.report.write_text(json.dumps(data), encoding='utf8')
            game = game_from_report(self.report)
            return self.inventory.core_name(game)
        self.assertEqual(named(), 'RR-Banked')                              # a report that names none: the machine's primary core
        self.assertEqual(named(core='functions'), 'Functions')
        self.assertEqual(named(backend='functions'), 'Functions')           # as a report of 1.15.1 says it
        self.assertEqual(named(core='one-day'), '—')                        # not one this version knows: no guess
        self.assertEqual(named(system={'id': 'md'}), 'segagenesisrecomp')   # a machine of one core
        self.assertEqual(named(system={'id': 'md'}, core='one-day'), '—')
        self.assertEqual(self.inventory.core_name(Game(str(self.exe), 'sms', self.identity, 'Example')), '—')      # no report beside it

    def test_a_row_read_before_its_machine_had_a_choice_of_core_is_read_once_more(self):
        from retrorecomp.compiled_games import refresh_changed
        # Defender of the Crown II, 31 December 2026: made with RR-Chips, listed by a version that knew one core for the CDTV
        self.data['core'] = 'functions'
        self.report.write_text(json.dumps(self.data), encoding='utf8')
        game = refresh(game_from_report(self.report))
        game.core = ''
        self.inventory.remember(game)
        self.inventory.save()
        saved = json.loads(self.inventory.path.read_text(encoding='utf8'))
        del saved['cores']                                                  # the release before writes none
        self.inventory.path.write_text(json.dumps(saved), encoding='utf8')
        restored = Inventory(self.inventory.path)
        self.assertEqual(restored.core_name(restored.snapshot()[0]), '')    # not known yet, and not called the primary one
        with patch('retrorecomp.compiled_games.refresh', side_effect=AssertionError('no file of it changed')):
            self.assertTrue(refresh_changed(restored))
            again = Inventory(self.inventory.path)
            self.assertEqual([again.core_name(row) for row in again.snapshot()], ['Functions'])
            with patch('retrorecomp.compiled_games.report_core', side_effect=AssertionError('read once')):
                self.assertFalse(refresh_changed(again))
        # its report away with its drive: not called the primary one, and read once it is back
        self.inventory.path.write_text(json.dumps(saved), encoding='utf8')
        away = Inventory(self.inventory.path)
        kept = self.report.read_bytes()
        self.report.unlink()
        refresh_changed(away)
        self.assertEqual(away.core_name(away.snapshot()[0]), '—')
        self.report.write_bytes(kept)
        refresh_changed(away)
        self.assertEqual(away.core_name(away.snapshot()[0]), 'Functions')

    def test_the_release_before_reads_the_list_with_the_primary_cores_games_in_it(self):
        self.inventory.remember(refresh(game_from_report(self.report)))
        self.inventory.save()
        self.assertNotIn('core', json.loads(self.inventory.path.read_text(encoding='utf8'))['games'][0])

    def test_hardware_a_report_says_is_missing_stays_with_the_game_and_its_queue_row(self):
        from types import SimpleNamespace
        from retrorecomp.i18n import STRINGS
        from retrorecomp.queue_import import prepare_item
        from retrorecomp.ui_bridge_games import game_record
        game = game_from_report(self.report)
        self.assertIsNone(game.missing_hardware)
        self.inventory.remember(game)
        self.inventory.save()
        self.assertNotIn('missing_hardware', self.inventory.path.read_text(encoding='utf8'))   # read by the release before
        self.data['missing_hardware'] = ['digital_video']
        self.report.write_text(json.dumps(self.data), encoding='utf8')
        game = game_from_report(self.report)
        self.assertEqual(game.missing_hardware, ['digital_video'])
        self.inventory.remember(game)
        self.inventory.save()
        self.assertEqual(Inventory(self.inventory.path).snapshot()[0].missing_hardware, ['digital_video'])
        self.assertFalse(game.no_session)                           # a game that plays no match though its machine does: the same
        self.assertNotIn('no_session', self.inventory.path.read_text(encoding='utf8') + str(game_record(game)))
        self.data['multiplayer'] = {'session': False, 'reason': 'authored'}
        self.report.write_text(json.dumps(self.data), encoding='utf8')
        self.inventory.remember(game_from_report(self.report))
        self.inventory.save()
        self.assertTrue(Inventory(self.inventory.path).snapshot()[0].no_session)
        self.assertTrue(game_record(self.inventory.snapshot()[0])['no_session'])
        item = SimpleNamespace(system='sms', key='example', sha256=self.identity, video_hint='ntsc', skipped=False, unknown=False, error=None)
        with patch('retrorecomp.queue_import.system_output', return_value=self.console):
            result = prepare_item(item, False, self.root)['result']
        self.assertEqual(result['missing_hardware'], ['digital_video'])
        for key in ('missing_digital_video', 'missing_digital_video_detail'):
            self.assertIn(key, STRINGS)

    def test_cartridge_chip_instructions_are_a_calm_status_never_hidden(self):
        # Main CPU clean, chip interpreted: « chip », not the red fallback and not silently clean. The CPUs still say « fallback ».
        for device, main, status in ((40_000_000, 0, 'chip'), (0, 0, 'no_hints'), (40_000_000, 3, 'fallback'), (0, 3, 'fallback')):
            self.data['final_checks'] = [{'interpreter_percent': 0, 'interpreted_opcodes': 0,
                'main_interpreted_opcodes': main, 'cartridge_chip': 'superfx', 'coprocessor_instructions': device}]
            self.report.write_text(json.dumps(self.data),encoding='utf8')
            with self.subTest(device=device, main=main):
                game = game_from_report(self.report)
                self.assertEqual((game.status, game.tested_fallback, game.tested_chip),
                                 (status, status == 'fallback', status == 'chip'))

    def test_another_processor_is_fallback_and_a_microcontroller_emulated_on_purpose_is_not(self):
        clean = {'interpreter_percent': 0, 'interpreted_opcodes': 0, 'audio_interpreted_opcodes': 0}
        device = {'role': 'device', 'name': 'i8751', 'native': 0, 'emulated': 40}
        for extra, expected in (({'processors': [{'role': 'main', 'native': 9, 'interpreted': 0}, device]}, False),
                                ({'processors': [{'role': 'sub', 'native': 9, 'interpreted': 3}, device]}, True),
                                ({'sub_native_entries': 8, 'sub_interpreted_opcodes': 1}, True),      # the Mega-CD's form
                                ({'sub_native_entries': 8, 'sub_interpreted_opcodes': 0}, False)):
            self.data['final_checks'] = [{**clean, **extra}]
            self.report.write_text(json.dumps(self.data), encoding='utf8')
            with self.subTest(extra):
                self.assertEqual(game_from_report(self.report).tested_fallback, expected)

    def test_complete_scan_never_runs_executables_and_prunes_deleted_entries(self):
        with patch('subprocess.Popen',side_effect=AssertionError('Never run a scanned binary')):
            count = scan(self.inventory,[self.root/'Games'],{})
        self.assertEqual(count,1)
        game = self.inventory.snapshot()[0]
        self.assertEqual(game.status,'no_hints')
        self.exe.unlink()
        scan(self.inventory,[self.root/'Games'],{})
        self.assertEqual(game.status,'missing')
        self.assertEqual(Inventory(self.inventory.path).snapshot(),[])

    def test_moving_a_modern_collection_rebases_owned_paths_without_opening_games(self):
        old = self.root/'portable'
        target = old/'Games/Master System/Example.exe'
        target.parent.mkdir(parents=True)
        target.write_bytes(self.exe.read_bytes())
        source = str(self.root/'ROMS/Example.sms')
        inventory = Inventory(old/'datas/compiled-games.json')
        inventory.remember(Game(str(target),'sms',self.identity,'Example',
                                report=str(target.parent/'datas/reports/example-aaaaaaaaaaaa/conversion-report.json'),
                                source=source,favorite=True))
        external = self.root/'another-library'
        inventory.roots=[str(old/'Games'),str(external)]
        inventory.save()
        new=self.root/'installed'
        shutil.copytree(old,new)
        with patch('retrorecomp.compiled_games.scan',side_effect=AssertionError('No startup scan')), \
             patch('retrorecomp.batch._embedded_export_identity',side_effect=AssertionError('Do not inspect binaries')):
            restored=Inventory(new/'datas/compiled-games.json')
            restored.relocate()
        game=restored.snapshot()[0]
        self.assertEqual(Path(game.executable),new/'Games/Master System/Example.exe')
        self.assertEqual(Path(game.report),new/'Games/Master System/datas/reports/example-aaaaaaaaaaaa/conversion-report.json')
        self.assertEqual(game.source,source)
        self.assertTrue(game.favorite)
        self.assertEqual(restored.roots,[str(new/'Games'),str(external)])
        self.assertTrue((old/'Games/Master System/Example.exe').exists())
        self.assertFalse((new/'datas/compiled-games.before-path-migration.json').exists())

    def test_an_inventory_without_a_recorded_base_is_read_as_it_is_and_never_migrated(self):
        # Inventories of releases before 1.6.0 that recorded no base are not guessed at any more.
        old = self.root/'old-app'
        new = self.root/'installed-app'
        shutil.copytree(self.root/'Games', new/'Games')
        game = Game(str(old/'Games/Master System/Example.exe'), 'sms', self.identity, 'Example',
                    report=str(old/'Games/Master System/datas/reports/example-aaaaaaaaaaaa/conversion-report.json'), favorite=True)
        path = new/'datas/compiled-games.json'
        path.parent.mkdir(parents=True)
        original = json.dumps(dict(schema=1, games=[asdict(game)]))
        path.write_text(original, encoding='utf-8')
        inventory = Inventory(path)
        self.assertFalse(inventory.relocation_pending)
        self.assertEqual(inventory.relocate(), 0)
        self.assertEqual(inventory.snapshot()[0].executable, game.executable)
        self.assertEqual(path.read_text(encoding='utf-8'), original)
        self.assertFalse(path.with_name('compiled-games.before-path-migration.json').exists())

    def test_two_existing_copies_remain_distinct_and_missing_external_alias_is_pruned(self):
        scan(self.inventory,[self.root/'Games'],{})
        second=self.root/'another-library'
        second.mkdir()
        other=second/'Example.exe'
        shutil.copy2(self.exe,other)
        original=self.inventory.snapshot()[0]
        original.favorite=True
        scan(self.inventory,[second],{})
        self.assertEqual(len(self.inventory.snapshot()),2)
        other.unlink()
        # Even a scan of the local root checks the formerly saved external path.
        scan(self.inventory,[self.root/'Games'],{})
        self.assertEqual(len(self.inventory.snapshot()),1)
        self.assertTrue(self.inventory.snapshot()[0].favorite)

    def test_cancelled_scan_does_not_prune_existing_collection(self):
        scan(self.inventory,[self.root/'Games'],{})
        self.exe.unlink()
        cancel=Event()
        cancel.set()
        scan(self.inventory,[self.root/'Games'],{},cancel=cancel)
        self.assertEqual(len(self.inventory.snapshot()),1)

    def test_unavailable_root_does_not_remove_saved_games(self):
        missing=self.root/'unavailable-drive/Games/Example.exe'
        self.inventory.remember(Game(str(missing),'sms',self.identity,'Offline copy'))
        scan(self.inventory,[self.root/'Games',self.root/'unavailable-drive'],{})
        self.assertEqual(len(self.inventory.snapshot()),2)
        self.assertEqual(next(g for g in self.inventory.snapshot() if Path(g.executable)==missing).status,'missing')

    def test_new_fallback_survives_removing_the_original_file(self):
        game = game_from_report(self.report)
        folder = self.console/'datas/fallbacks'
        folder.mkdir(parents=True)
        payload = encode([Observation(1,123,0,b'abcd')],'sms',self.identity)
        file = folder/f'sms-{self.identity}.rrfb'
        file.write_bytes(payload)
        refresh(game)
        self.assertEqual(game.status,'new_hints')
        self.assertEqual(game.hints,1)
        file.unlink()
        refresh(game)
        self.assertEqual(game.status,'new_hints')
        self.data['runtime_feedback']['fingerprint'] = hashlib.sha256(payload).hexdigest()
        self.report.write_text(json.dumps(self.data))
        refresh(game)
        self.assertEqual(game.status,'covered')

    def test_a_mega_drive_record_above_4096_rows_is_neither_refused_nor_rewritten(self):
        from retrorecomp.feedback import private_file, _load
        game = Game(str(self.exe),'md',self.identity,'Big record')
        folder = self.console/'datas/fallbacks'
        folder.mkdir(parents=True)
        rows = [Observation(5,0x200+2*n,0,n.to_bytes(4,'little')+b'abcd') for n in range(20000)]
        (folder/f'md-{self.identity}.rrfb').write_bytes(encode(rows,'md',self.identity))
        refresh(game)
        self.assertEqual((game.hints,game.feedback_error),(20000,False))
        saved = private_file('md',self.identity)
        self.assertEqual(_load(saved,'md',self.identity),(rows,0))
        stamp = saved.stat().st_mtime_ns
        refresh(game)
        self.assertEqual((game.hints,saved.stat().st_mtime_ns),(20000,stamp))

    def test_bad_feedback_and_modified_executables_are_not_reported_as_clean(self):
        game = game_from_report(self.report)
        folder = self.console/'datas/fallbacks'
        folder.mkdir(parents=True)
        (folder/f'sms-{self.identity}.rrfb').write_bytes(b'broken')
        refresh(game)
        self.assertEqual(game.status,'unreadable')
        self.exe.write_bytes(self.exe.read_bytes()+b'changed')
        refresh(game)
        self.assertEqual(game.status,'changed')

    def test_reports_cannot_escape_the_scanned_folder(self):
        for name in ('../another.exe','..\\another.exe','/another.exe','C:\\another.exe'):
            self.data['executable'] = name
            self.report.write_text(json.dumps(self.data))
            with self.assertRaises(ValueError):game_from_report(self.report)

    def test_conflicting_revision_reports_follow_the_real_binary_identity(self):
        other = self.report.parent.parent/'other/conversion-report.json'
        other.parent.mkdir()
        bad = dict(self.data,rom={'sha256':'b'*64})
        other.write_text(json.dumps(bad))
        scan(self.inventory,[self.root/'Games'],{})
        self.assertEqual(len(self.inventory.snapshot()),1)
        self.assertEqual(self.inventory.snapshot()[0].identity,self.identity)

    def test_moved_game_with_no_reports_reuses_persistent_identity(self):
        self.inventory.remember(game_from_report(self.report))
        moved = self.root/'moved'
        moved.mkdir()
        (moved/'Example.exe').write_bytes(self.exe.read_bytes())
        scan(self.inventory,[moved],{})
        found = [g for g in self.inventory.snapshot() if Path(g.executable).parent==moved]
        self.assertEqual(len(found),1)
        self.assertEqual(found[0].identity,self.identity)


class GoneGamesLeave(TestCase):
    """Arthur, 27 November 2026: exes deleted from an output folder stayed greyed after Rescan. One rule now
    (compiled_games.gone) for the full scan, Rescan and the quiet refresh: a game whose executable was deleted leaves
    the list; only a game on a drive or share that cannot be reached stays, greyed (« missing »)."""
    setUp = CompiledGamesTests.setUp
    def scanned(self):
        scan(self.inventory, [self.root / 'Games'])
        return {g.title: g.status for g in self.inventory.snapshot()}

    def test_a_deleted_exe_leaves_on_the_quiet_refresh(self):
        self.assertEqual(len(self.scanned()), 1)
        self.exe.unlink()
        from retrorecomp.compiled_games import gone, refresh_changed
        self.assertTrue(gone(self.exe))
        refresh_changed(self.inventory)
        self.assertEqual(self.inventory.snapshot(), [])
        self.assertEqual(Inventory(self.inventory.path).snapshot(), [])          # saved so

    def test_a_deleted_exe_and_a_deleted_folder_leave_on_a_full_scan(self):
        self.assertEqual(len(self.scanned()), 1)
        shutil.rmtree(self.console)                                              # the whole console folder
        self.assertEqual(self.scanned(), {})

    def test_a_row_already_greyed_leaves_once_its_folder_answers_without_it(self):
        """Greyed while its drive was away, deleted meanwhile: its files say nothing new (absent, as before), so it stayed for good."""
        from retrorecomp.compiled_games import refresh_changed, watch_signature
        self.scanned()
        self.exe.unlink()
        game = self.inventory.snapshot()[0]
        game.status, game.watch = 'missing', watch_signature(game)
        refresh_changed(self.inventory)
        self.assertEqual(self.inventory.snapshot(), [])

    def test_a_game_that_comes_back_has_its_favourite_and_its_own_settings_again(self):
        from retrorecomp.compiled_games import refresh_changed
        self.scanned()
        game = self.inventory.snapshot()[0]
        self.inventory.set_favorite(game, True)
        self.inventory.set_custom_settings(game, True)
        content = self.exe.read_bytes()
        self.exe.unlink()
        refresh_changed(self.inventory)
        self.assertEqual(self.inventory.snapshot(), [])
        self.exe.write_bytes(content)
        self.inventory = Inventory(self.inventory.path)                         # another day
        self.scanned()
        back = self.inventory.snapshot()[0]
        self.assertEqual((back.favorite, back.custom_settings), (True, True))
        # no longer a favourite, then gone and back again: it stays so
        self.inventory.set_favorite(back, False)
        self.exe.unlink()
        refresh_changed(self.inventory)
        self.exe.write_bytes(content)
        self.scanned()
        self.assertFalse(self.inventory.snapshot()[0].favorite)

    def test_a_game_on_a_drive_that_cannot_be_reached_stays_greyed(self):
        import string
        from retrorecomp.compiled_games import gone, refresh_changed
        free = next((letter for letter in reversed(string.ascii_uppercase)
                     if os.name == 'nt' and not Path(f'{letter}:/').exists()), None)
        if free is None:
            self.skipTest('no unused drive letter here')
        away = Game(executable=f'{free}:/Games/Master System/Away.exe', system='sms', identity='c' * 64, title='Away')
        self.assertFalse(gone(away.executable))
        self.inventory.remember(away)
        refresh_changed(self.inventory)
        self.assertEqual([(g.title, g.status) for g in self.inventory.snapshot()], [('Away', 'missing')])


class FavoritesSaveOnce(TestCase):
    """Several games marked at once (the front-end's and the collection's menus) are saved once: a save writes the whole
    inventory with fsync (about 45 ms for 1,322 games), and one save per game held Tk's thread about a second for 20."""
    def test_many_games_one_save(self):
        with tempfile.TemporaryDirectory() as folder:
            inventory = Inventory(Path(folder) / 'compiled-games.json')
            games = []
            for number in range(20):
                game = Game(title=f'Game {number}', system='sms', identity=f'{number:064x}',
                            executable=str(Path(folder) / f'Game {number}.exe'))
                inventory.remember(game)
                games.append(game)
            with patch.object(inventory, 'save') as save:
                inventory.set_favorites(games[:15], True)
                inventory.set_favorites([], False)
            self.assertEqual(save.call_count, 1)
            self.assertEqual(sum(g.favorite for g in inventory.snapshot()), 15)
            with patch.object(inventory, 'save') as save:
                inventory.set_favorite(games[0], False)
            self.assertEqual(save.call_count, 1)
            self.assertFalse(next(g for g in inventory.snapshot() if g.identity == games[0].identity).favorite)


class IncrementalRefreshTests(TestCase):
    """Rows are read again only when their files change; no full scan."""

    def test_only_rows_whose_files_changed_are_read_again(self):
        from retrorecomp.compiled_games import refresh_changed, watch_signature
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            exe = root / 'Game.exe'
            exe.write_bytes(b'MZ game')
            identity = 'a' * 64
            inventory = Inventory(root / 'datas/compiled-games.json')
            inventory.remember(Game(str(exe), 'gb', identity, 'Game'))
            def read(game, preferences=None):
                game.watch = watch_signature(game)
                return game
            with patch('retrorecomp.library.library_root', return_value=root / 'library'), \
                    patch('retrorecomp.compiled_games.refresh', side_effect=read) as reader:
                self.assertEqual(refresh_changed(inventory), 1)
                self.assertEqual(refresh_changed(inventory), 0)
                # A game closed after play: its hints file appears beside it.
                hints = root / 'datas/fallbacks' / f'gb-{identity}.rrfb'
                hints.parent.mkdir(parents=True)
                hints.write_bytes(b'saved on exit')
                self.assertEqual(refresh_changed(inventory), 1)
                self.assertEqual(refresh_changed(inventory), 0)
                self.assertEqual(reader.call_count, 2)




class PerMachineScan(TestCase):
    """The front-end's refresh of the machine shown (Arthur, 17 Dec 2026; a player's library of 5-6,000 games, F-V7): a scan
    limited to some machines, a folder unchanged since the last scan not read again (datas/game-folders.json, versioned, safe
    to delete), and in a folder that changed only the reports that changed are read."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.inventory = Inventory(self.root / 'datas/compiled-games.json')
        env = patch.dict(os.environ, {'RETRO_RECOMP_LIBRARY_DIR': str(self.root / 'knowledge')})
        env.start()
        self.addCleanup(env.stop)
        self.count = 0
        for at in range(3):
            self.export('Master System', 'sms')
            self.export('Mega Drive', 'md')

    def test_a_folder_no_machine_names_is_not_taken_as_read_by_another_machines_scan(self):
        # an independent review (17 Dec 2026): a subfolder or a mixed folder read by a scan limited to another machine kept
        # its new signature with that machine's games only, and a game added there never showed again
        from retrorecomp.compiled_games import folders_changed
        for place in ('Master System/Collection', 'Mix'):
            with self.subTest(place):
                self.export(place, 'sms')
                if place == 'Mix':
                    self.export(place, 'md')
                self.scanned()
                before = len(self.inventory.snapshot())
                self.export(place, 'sms')
                self.scanned({'md'})                    # on the Mega Drive shelf, Refresh
                self.assertTrue(folders_changed(self.inventory, {'sms'}), 'the switch to the Master System sees it')
                self.assertEqual(len(self.scanned({'sms'})[1]), before + 1, 'Refresh on the Master System lists it')
                self.assertEqual(len(self.scanned()[1]), before + 1)

    def export(self, folder, system):
        self.count += 1
        identity = f'{self.count:064x}'
        console = self.root / 'Games' / folder
        exe = console / f'Game {self.count}.exe'
        report = console / f'datas/reports/game-{self.count}/conversion-report.json'
        report.parent.mkdir(parents=True, exist_ok=True)
        exe.write_bytes(b'MZ[Retro-Recomp]\0' + identity.encode() + b'\0')
        report.write_text(json.dumps({'tool': 'Retro-Recomp', 'version': '1.15.2', 'system': {'id': system},
                                      'rom': {'sha256': identity, 'name': 'Game.rom'}, 'executable': exe.name,
                                      'final_checks': [{'interpreter_percent': 0}]}), encoding='utf8')
        return exe

    def scanned(self, systems=None):
        from retrorecomp import compiled_games
        with patch.object(compiled_games, 'game_from_report', wraps=compiled_games.game_from_report) as read:
            scan(self.inventory, [self.root / 'Games'], systems=systems)
        return read.call_count, sorted((g.system, g.title) for g in self.inventory.snapshot())

    def test_only_the_machine_shown_and_only_what_changed(self):
        from retrorecomp.compiled_games import folders_changed
        reads, games = self.scanned({'sms'})
        self.assertEqual((reads, {system for system, _ in games}), (3, {'sms'}), 'the other machine is not read')
        self.assertEqual(self.scanned({'sms'})[0], 0, 'unchanged: no report read again')
        self.assertFalse(folders_changed(self.inventory, {'sms'}))
        self.export('Master System', 'sms')
        self.assertTrue(folders_changed(self.inventory, {'sms'}), 'a game added there')
        reads, games = self.scanned({'sms'})
        self.assertEqual((reads, len(games)), (1, 4), 'only the new report read')
        reads, games = self.scanned()
        self.assertEqual((reads, len(games)), (3, 7), '« All machines »: the other machine read once')
        self.assertEqual(self.scanned()[0], 0)
        self.assertFalse(folders_changed(self.inventory, {'sms', 'md'}))

    def test_a_lost_or_damaged_cache_or_inventory_means_one_full_read(self):
        from retrorecomp.compiled_games import FOLDERS_FILE
        self.assertEqual(self.scanned()[0], 6)
        cache = self.root / 'datas/settings' / FOLDERS_FILE
        self.assertEqual(json.loads(cache.read_text(encoding='utf8'))['schema'], 1)
        for damage in (b'{not json', b'{"schema": 99, "folders": {}}', b'[]'):
            cache.write_bytes(damage)
            reads, games = self.scanned()
            self.assertEqual((reads, len(games)), (6, 6), damage)
        cache.unlink()
        from retrorecomp.compiled_games import folders_changed
        self.assertTrue(folders_changed(self.inventory, {'sms'}), 'a machine no scan recorded: scanned once on the switch')
        self.assertEqual(self.scanned()[0], 6, 'deleted: read once')
        self.assertFalse(folders_changed(self.inventory, {'sms'}), 'then the signatures decide')
        self.assertEqual(self.scanned()[0], 0)
        # the inventory lost while the cache stays: the games are read again, never left out
        (self.root / 'datas/compiled-games.json').unlink()
        self.inventory = Inventory(self.root / 'datas/compiled-games.json')
        reads, games = self.scanned()
        self.assertEqual((reads, len(games)), (6, 6))

    def test_a_removed_game_leaves_and_the_others_are_not_read(self):
        self.scanned()
        exe = self.root / 'Games/Mega Drive/Game 2.exe'
        exe.unlink()
        shutil.rmtree(self.root / 'Games/Mega Drive/datas/reports/game-2')
        reads, games = self.scanned({'md'})
        self.assertEqual((reads, len(games)), (0, 5))

    def test_an_exe_alone_in_a_folder_read_again_is_named_by_its_index(self):
        # the signatures say which folders to read; in one read again, exe-alone's index answers for the exes without report
        from retrorecomp.compiled_games import INDEX_NAME
        self.scanned({'sms'})
        exe = self.root / 'Games/Master System/Alone.exe'
        exe.write_bytes(b'MZ[Retro-Recomp]\0' + ('f' * 64).encode() + b'\0')
        reads, games = self.scanned({'sms'})
        self.assertEqual((reads, len(games)), (1, 4), 'the exe alone listed, from the report the scan rebuilt for it')
        self.assertTrue((self.root / 'Games/Master System/datas' / INDEX_NAME).is_file())
        self.assertEqual(self.scanned({'sms'}), (1, games), 'the folder a scan wrote to read once more: the new report only')
        self.assertEqual(self.scanned({'sms'}), (0, games), 'then nothing read again')
