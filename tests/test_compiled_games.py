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
from retrorecomp.memory_view import summaries
from tools.gui_patching import patch_gui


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
        self.report = self.console/'datas/reports/example/conversion-report.json'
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

    def test_cartridge_device_instructions_stay_visible_as_fallback(self):
        # Main CPU clean, device interpreted: the row is still flagged, never silently clean.
        for device, expected in ((40_000_000, True), (0, False)):
            self.data['final_checks'] = [{'interpreter_percent': 0, 'interpreted_opcodes': 0,
                'main_interpreted_opcodes': 0, 'cartridge_chip': 'superfx',
                'coprocessor_instructions': device}]
            self.report.write_text(json.dumps(self.data),encoding='utf8')
            self.assertEqual(game_from_report(self.report).tested_fallback, expected)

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
                                report=str(target.parent/'datas/reports/example/conversion-report.json'),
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
        self.assertEqual(Path(game.report),new/'Games/Master System/datas/reports/example/conversion-report.json')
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
                    report=str(old/'Games/Master System/datas/reports/example/conversion-report.json'), favorite=True)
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

    def test_game_boy_summary_never_rehashes_the_large_trace(self):
        folder = self.root/'knowledge/gb'/self.identity
        folder.mkdir(parents=True)
        trace = folder/'entries.trace'
        trace.write_bytes(b'a'*200000)
        (folder/'trace.json').write_text(json.dumps({'title':'Example GB'}))
        opened = []
        original = Path.open
        def opening(path,*args,**kwargs):
            opened.append(path)
            if path == trace:raise AssertionError('Viewer must not read the trace')
            return original(path,*args,**kwargs)
        with patch.object(Path,'open',opening):
            rows,cache = summaries('gb')
            self.assertEqual(rows[0]['bytes'],200000)
            self.assertEqual(rows[0]['system'],'gb')
            again,_ = summaries('gb',cache)
        self.assertEqual(rows,again)
        self.assertEqual(opened.count(folder/'trace.json'),1)

    def test_reconvert_uses_the_exact_source_and_destination_with_normal_conversion(self):
        from retrorecomp.gui import Application
        from retrorecomp.batch import BatchItem
        source = self.root/'original.sms'
        source.write_bytes(b'placeholder')
        game = game_from_report(self.report,source=str(source))
        second=Game(**{**asdict(game),'executable':str(self.root/'another/Example.exe')})
        owner = Application.__new__(Application)
        owner.busy=owner.updating=False
        owner.items={}
        owner.language='en'
        owner.jobs=Mock();owner.jobs.get.return_value=2
        owner.cancel=Event();owner.messages=Queue()
        owner.set_controls=Mock();owner.preferences=Mock(return_value={'console_jobs':{'sms':1},'discoveries_waiting':True,'rom_paths':{}})
        owner.compiled_inventory=self.inventory
        owner.compiled_view=Mock();owner.progress=Mock()
        from retrorecomp.platforms import target_id
        game.target=target_id()
        second.target=target_id()
        item=BatchItem(source,'Example',system='sms',sha256=self.identity)
        active=maximum=0
        lock=Lock()
        def convert(*args):
            nonlocal active,maximum
            with lock:
                active+=1
                maximum=max(active,maximum)
            time.sleep(.03)
            self.assertEqual(args[5],args[7].parent)
            self.assertIn(args[7],(self.exe,Path(second.executable)))
            self.assertTrue(args[-1]['force'])
            # Interface-only preferences never reach a converter; Master System is set to 1 of the 2 shared jobs.
            self.assertFalse({'console_jobs','discoveries_waiting','rom_paths','jobs'}&set(args[-1]))
            self.assertEqual((args[0],args[-1]['gb_parallel_games'],args[-1]['ng_parallel_games']),(1,1,1))
            folder=args[6]
            folder.mkdir(parents=True,exist_ok=True)
            path=folder/'conversion-report.json'
            path.write_text(json.dumps(self.data))
            args[7].write_bytes(self.exe.read_bytes())
            with lock:active-=1
            return {'status':'success','report':str(path),'executable':str(args[7])}
        # The player's account notes live in the real Export/datas: never note this authored game there.
        with patch_gui('identify',return_value=item), \
             patch('retrorecomp.online.note_conversion',return_value=False), \
             patch('retrorecomp.batch._convert_in_budget',side_effect=convert) as compiler:
            owner.begin_reconvert([(game,source),(second,source)])
            while True:
                event=owner.messages.get(timeout=10)
                if event[0]=='collection_done':break
            self.assertEqual(event,('collection_done',{'success':2,'failed':0}))
        self.assertEqual(compiler.call_count,2)
        self.assertEqual(maximum,1)
        self.assertEqual(self.inventory.snapshot()[0].source,str(source))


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


class GamesToExploreTests(TestCase):
    def test_neo_geo_is_shared_and_named_by_cartridge_and_bios(self):
        from retrorecomp.compiled_games_view import CompiledGamesView, base_key
        from retrorecomp.neogeo_knowledge import key
        with tempfile.TemporaryDirectory() as folder:
            report = Path(folder) / 'conversion-report.json'
            report.write_text(json.dumps({'prepared_cartridge': {'sha256': 'a' * 64}, 'bios': {'sha256': 'b' * 64}}),
                              encoding='utf-8')
            game = Game('game.exe', 'ng', 'c' * 64, 'Neo Geo game', report=str(report))
            game.level = 'standard'
            base = f"ng:{key('a' * 64, 'b' * 64)}"
            self.assertEqual(base_key(game), base)
            self.assertTrue(CompiledGamesView.to_explore(game, {}))
            self.assertFalse(CompiledGamesView.to_explore(game, {base: {'by': None}}))
            # Without a readable report, the file's hash stands in.
            self.assertEqual(base_key(Game('game.exe', 'ng', 'c' * 64, 'Neo Geo game')), 'ng:' + 'c' * 64)
        sms = Game('game.exe', 'sms', 'd' * 64, 'Master System game')
        self.assertEqual(base_key(sms), 'sms:' + 'd' * 64)
