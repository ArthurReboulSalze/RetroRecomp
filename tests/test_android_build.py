"""A game made once more for the phone, without a ROM or a compiler: what is read from the PC's project, what the phone is told, the kit's check; and that
the PC's game, its report and its receipt are out of its reach."""
import hashlib
import io
import json
import os
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from retrorecomp import android_build, android_kit, batch, phone_link
from retrorecomp.compiled_games import Game
from retrorecomp.updater import ToolInstallError
from tests.bridge_host import bridge


class Folder(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)


class ContractTests(unittest.TestCase):
    def test_a_machine_the_old_apps_show_wrong_asks_for_more_and_no_other(self):
        """The apps of 1.20 and 1.21 take a contract of 1: they drew a pad over an LCD handheld. A higher number for all would close every game to them."""
        self.assertEqual({system: android_build.contract(system) for system in android_build.MACHINES}, {**dict.fromkeys(android_build.MACHINES, 1), 'gnw': 2})
        games = (Path(__file__).parents[1] / 'arm64/android/app/src/Games.java').read_text(encoding='utf-8')
        self.assertIn(f'int CONTRACT = {max(map(android_build.contract, android_build.MACHINES))};', games)


class ProjectTests(Folder):
    def test_the_settings_of_the_pc_build_and_never_its_compiler(self):
        cache = self.root / 'CMakeCache.txt'
        cache.write_text('CMAKE_HOME_DIRECTORY:INTERNAL=/p/native-source\nCMAKE_C_COMPILER:FILEPATH=/bin/cc\nSDL2_DIR:PATH=/sdl\nGAME_DIR:UNINITIALIZED=/p/game=1\n'
                         'RR_GB_PGO:BOOL=OFF\nEMPTY:STRING=\nRR_FOUND:INTERNAL=1\n', encoding='utf-8')
        self.assertEqual(android_build.recorded(cache), (Path('/p/native-source'), ['-DGAME_DIR=/p/game=1', '-DRR_GB_PGO=OFF']))

    def test_the_files_a_windows_project_names(self):
        (self.root / 'content.rc').write_text('#include "game_resources.rc"\n102 RCDATA "rom.bin"\n', encoding='utf-8')
        (self.root / 'game_resources.rc').write_text('1 ICON "game.ico"\n110 RCDATA "legal\\\\page.md"\n', encoding='utf-8')
        self.assertEqual(sorted(android_build.resources(self.root)), [102, 110])
        self.assertEqual(android_build.resources(self.root / 'none'), {})

    def test_a_project_of_windows_gets_the_bytes_of_linux_wherever_its_cmake_folder_is(self):
        for inner in ('', 'source'):            # the PC Engine's CMake folder is not the project's own
            with self.subTest(inner):
                project = self.root / (inner or 'flat') / 'p'
                source = project / inner
                source.mkdir(parents=True)
                (source / 'CMakeLists.txt').write_text('target_sources(game PRIVATE embedded_resources.c embedded_resources.S)', encoding='utf-8')
                (source / 'rom.bin').write_bytes(b'rom')
                (source / 'content.rc').write_text('102 RCDATA "rom.bin"\n', encoding='utf-8')
                android_build.embed(project, source)
                self.assertTrue((source / 'embedded_resources.c').is_file() and (source / 'embedded_resources.S').is_file())

    def test_the_name_on_the_phone_is_the_pcs(self):
        self.assertEqual([android_build.file_name(name) for name in ('/x/Dr. Mario.exe', '/x/Dr. Mario', '/x/A.EXE')], ['Dr. Mario', 'Dr. Mario', 'A'])

    def test_the_mark_follows_what_the_game_computes(self):
        report = lambda identity: {'simulation_identity': {'identity': identity}}
        one = android_build.made('nes', report('a'))
        self.assertEqual(one, android_build.made('nes', report('a')))
        self.assertEqual(len({one, android_build.made('nes', report('b')), android_build.made('gb', report('a'))}), 3)
        with patch.object(android_kit, 'KIT', 2):
            self.assertNotEqual(one, android_build.made('nes', report('a')))

    def test_every_machine_offered_is_one_of_the_converters(self):
        from retrorecomp.systems.lookup import convertible_profiles
        self.assertLessEqual(set(android_build.MACHINES), {profile.id for profile in convertible_profiles()})


class MakeTests(Folder):
    """The conversion is replaced: what it is given, and what is left after it."""

    def setUp(self):
        super().setUp()
        self.export = self.root / 'Export/Nintendo NES'
        (self.export / 'datas/reports/duck').mkdir(parents=True)
        self.exe = self.export / 'Duck Hunt.exe'
        self.exe.write_bytes(b'the PC game')
        self.report = self.export / 'datas/reports/duck/conversion-report.json'
        self.report.write_text(json.dumps({'simulation_identity': {'identity': 'same'}}), encoding='utf-8')
        self.game = Game(str(self.exe), 'nes', 'a' * 64, 'Duck Hunt', report=str(self.report))
        self.place, self.levels = self.root / 'android/nes-a', []

    def make(self, fails=(), learned=True, trouble=None):
        def convert(at_once, index, item, total, profile, output, reports, target, previous, emit, options):
            self.levels.append(options.get('scan_level'))
            self.assertTrue(output.is_relative_to(self.place) and reports.is_relative_to(self.place) and target.parent == output)
            if options.get('scan_level') in fails:
                return {'status': 'error', 'message': 'the quick check did not pass'}
            target.write_bytes(b'another PC game')
            item.also_build({'simulation_identity': {'identity': 'same'}}, reports / 'conversion-report.json')
            return {'status': 'success'}

        def build(system, report, folder, emit=print, compiled=None):
            if trouble:
                raise trouble
            folder.mkdir(parents=True)
            (folder / 'game.so').write_bytes(b'\x7fELF phone')
            return folder / 'game.so'
        item = batch.BatchItem(self.root / 'duck.nes', 'duck', 'nes', 'a' * 64)
        before = {path: path.read_bytes() for path in self.export.rglob('*') if path.is_file()}
        with patch.object(batch, 'identify', return_value=item), patch.object(batch, '_convert_in_budget', getattr(self, 'stopped', convert)), patch.object(android_build, 'build', build), \
                patch.object(android_build, 'folder_of', return_value=self.place), patch.object(android_kit, 'install'), patch.object(android_kit, 'compiler'), patch.object(android_kit, 'cmake'), patch.object(android_build, 'cover', return_value=b'png'), \
                patch.object(batch._Conversion, 'is_current', return_value=learned), patch('retrorecomp.freshness.upgradable', return_value=None), \
                patch('retrorecomp.firmware_back.complete', side_effect=lambda game, options, *rest: SimpleNamespace(options=options)):
            try:
                return android_build.make(self.game, self.root / 'duck.nes', {}, gun=True, emit=lambda text: None)
            finally:
                self.assertEqual(before, {path: path.read_bytes() for path in self.export.rglob('*') if path.is_file()})

    def test_three_files_are_left_and_the_pc_game_is_not_touched(self):
        made = self.make()
        self.assertEqual(sorted(path.name for path in made.folder.iterdir()), ['Duck Hunt', 'card.json', 'cover.png'])
        self.assertEqual([path.name for path in self.place.iterdir()], ['phone'])
        card = json.loads((made.folder / 'card.json').read_text(encoding='utf-8'))
        self.assertEqual((card['title'], card['gun'], card['sha256'], card['simulation']), ('Duck Hunt', True, hashlib.sha256(b'\x7fELF phone').hexdigest(), {'identity': 'same'}))
        self.assertEqual((card['file'], card['console'], card['saves']), ('Duck Hunt', 'Nintendo NES', ['Duck_Hunt', 'Duck Hunt']))
        self.assertEqual((card['made'], self.levels), (android_build.made('nes', {'simulation_identity': {'identity': 'same'}}), ['quick']))

    def test_the_quick_check_that_fails_is_followed_by_the_whole_conversion(self):
        self.make(fails=('quick',))
        self.assertEqual(self.levels, ['quick', None])

    def test_the_android_build_that_fails_is_not_the_conversions_fault(self):
        with self.assertRaisesRegex(RuntimeError, 'the linker'):
            self.make(trouble=RuntimeError('the linker'))
        self.assertEqual((self.levels, self.place.exists()), (['quick'], False))

    def test_paths_that_may_be_missing_are_looked_for(self):
        self.make(learned=False)
        self.assertEqual(self.levels, [None])

    def test_nothing_is_left_of_a_game_that_cannot_be_made(self):
        with self.assertRaisesRegex(android_build.NotForPhone, 'did not pass'):
            self.make(fails=('quick', None))
        self.assertFalse(self.place.exists())

    def test_a_stop_is_no_failure_of_the_game(self):
        from retrorecomp.core import StopRequested
        with patch.object(batch, '_convert_in_budget', return_value={'status': 'stopped'}) as convert, self.assertRaises(StopRequested):
            self.stopped = convert
            self.make()
        self.assertFalse(self.place.exists())

    def test_a_machine_the_app_does_not_play(self):
        self.game.system = 'psx'
        with self.assertRaises(android_build.NotForPhone):
            self.make()


class ProgressTests(unittest.TestCase):
    def test_the_step_follows_the_conversion_and_each_line_is_said_once(self):
        from retrorecomp import timings
        progress = android_build.Progress()
        self.assertEqual(progress.told(), {'step': 0, 'lines': []})
        recorder, token = timings.start()
        try:
            with timings.phase('compile'):
                progress.line('[1/1 - Sonic] Testing play: 3600 frames…\n\n' + 'x' * 500)
                self.assertEqual(progress.told(), {'step': 0, 'lines': ['Testing play: 3600 frames…', 'x' * 160]})
            with timings.phase('reference_runs'):
                self.assertEqual(progress.told(), {'step': 1, 'lines': []})
            with timings.phase('compile'):
                self.assertEqual(progress.told()['step'], 1, 'never back')
        finally:
            timings.stop(token)
        progress.building()
        for n in range(30):
            progress.line(str(n))
        self.assertEqual(progress.told(), {'step': 2, 'lines': [str(n) for n in range(18, 30)]})


class AlsoBuildTests(unittest.TestCase):
    def test_no_queue_keeps_the_hook(self):
        from dataclasses import asdict
        item = batch.BatchItem(Path('a.nes'), 'a')
        item.also_build = print
        self.assertNotIn('also_build', asdict(item))


class KitTests(Folder):
    def archive(self, names=android_kit.NEEDED):
        data = io.BytesIO()
        with zipfile.ZipFile(data, 'w') as out:
            for name in names:
                out.writestr('android-kit/' + name, name)
        path = self.root / 'kit.zip'
        path.write_bytes(data.getvalue())
        return path

    def test_a_whole_archive_is_installed_once_and_another_refused(self):
        with patch.object(android_kit, 'directory', return_value=self.root / 'tools/android-kit-1'), patch.dict(os.environ, {android_kit.ARCHIVE_VARIABLE: str(self.archive())}):
            with patch.object(android_kit, 'SHA256', '0' * 64), self.assertRaises(ToolInstallError):
                android_kit.install()
            self.assertFalse(android_kit.installed())
            self.archive(android_kit.NEEDED[:-1])
            with patch.object(android_kit, 'SHA256', ''), self.assertRaises(ToolInstallError):
                android_kit.install()
            self.archive()
            with patch.object(android_kit, 'SHA256', ''):
                android_kit.install()
            self.assertTrue(android_kit.installed())
            (self.root / 'kit.zip').unlink()
            android_kit.install()


class MachinesTests(unittest.TestCase):
    """A machine is offered once one of its games was made by the converter and seen on a real phone: docs/ANDROID.md says which one."""

    def test_the_player_page_the_register_and_the_code_name_the_same_machines(self):
        from retrorecomp import upstreams
        from retrorecomp.systems import get_profile
        page = (Path(__file__).resolve().parents[1] / 'docs/ANDROID.md').read_text(encoding='utf-8')
        table = page.partition('| Machine | Tried on the phone |')[2].partition('\n\n')[0]
        for machine in android_build.MACHINES:
            with self.subTest(machine):
                self.assertIn(get_profile(machine).name.removeprefix('Sega '), table)
        self.assertEqual(set(upstreams.ANDROID_NDK.shared_by), set(android_build.MACHINES))


class WithoutTheKitTests(Folder):
    """A kit without its digest is not published: on an installation without it the window is told so (`phone` of op_hello, op_phone), and no phone is looked for."""

    def test_my_phone_is_not_offered(self):
        with patch.object(android_kit, 'directory', return_value=self.root / 'none'), patch.dict(os.environ), patch.object(android_kit, 'SHA256', ''):
            os.environ.pop(android_kit.ARCHIVE_VARIABLE, None)
            self.assertFalse(android_kit.available())
            owner = bridge(phone_stop=threading.Event(), phone_lock=threading.Lock())
            with patch.object(phone_link, 'known', return_value=[phone_link.Phone('p', 'Galaxy', 'word', '192.0.2.7')]), patch.object(phone_link, 'search') as search:
                self.assertFalse(owner.op_phone()['available'])
                owner.phone_watch()
            self.assertIsNone(owner.phone_thread)
            search.assert_not_called()

    def test_the_published_kit_offers_it_everywhere(self):
        self.assertTrue(android_kit.SHA256 and android_kit.BYTES)
        with patch.object(android_kit, 'directory', return_value=self.root / 'none'), patch.dict(os.environ):
            os.environ.pop(android_kit.ARCHIVE_VARIABLE, None)
            self.assertTrue(android_kit.available())

    def test_the_window_is_told_when_it_opens(self):
        source = (Path(__file__).resolve().parents[1] / 'retrorecomp/ui_bridge.py').read_text(encoding='utf-8')
        self.assertIn("'phone': self.phone_available()", source)


class BridgeTests(unittest.TestCase):
    def host(self, **attributes):
        return bridge(**{'phone_stop': threading.Event(), 'phone_lock': threading.Lock(), 'phone_changed': Mock(), 'phone_watch': Mock(), 'log_tr': Mock(), **attributes})

    def test_the_number_and_the_address_asked_only_when_the_phone_is_not_found(self):
        owner, phone = self.host(), phone_link.Phone('p', 'Galaxy', '', '192.0.2.7')
        stranger, twin = phone_link.Phone('p', 'Galaxy', '', '192.0.2.8'), phone_link.Phone('q', 'Galaxy', '', '198.51.100.7')
        for found, code, address, said in (([stranger], '482915007', '', 'phone_not_found'), ([phone, twin], '482915007', '', 'phone_several'), ([], '482915007', '192.0.2.8', 'phone_wrong_number'), ([phone], '482915', '', 'phone_wrong_number')):
            with self.subTest(code=code, found=found), patch.object(phone_link, 'search', return_value=found), patch.object(phone_link.Link, 'pair') as pair:
                self.assertEqual(owner.op_phone_pair(code, address), {'said': said})
                pair.assert_not_called()            # the six digits are said to nobody else
        with patch.object(phone_link, 'search', return_value=[stranger, phone]), patch.object(phone_link, 'keep'), patch.object(phone_link.Link, '_call', autospec=True, return_value=(200, {'id': 'p', 'token': 'a' * 32, 'rr': phone_link.VERSION})) as call:
            self.assertEqual(owner.op_phone_pair('482 915 007'), {'paired': 'Galaxy'})
        self.assertEqual([(one.args[0].phone.address, one.args[3]['code']) for one in call.call_args_list], [('192.0.2.7', '482915')])
        owner.phone_watch.reset_mock()
        with patch.object(phone_link, 'search', return_value=[]):
            self.assertEqual(owner.op_phone_pair('482915007'), {'said': 'phone_not_found'})
        with patch.object(phone_link, 'search', return_value=[phone]), patch.object(phone_link.Link, 'pair', side_effect=phone_link.Refused('code')):
            self.assertEqual(owner.op_phone_pair('111 111 007'), {'said': 'phone_wrong_number'})
        with patch.object(phone_link, 'search', return_value=[]), patch.object(phone_link.Link, 'pair', return_value=phone), patch.object(phone_link, 'keep') as keep:
            self.assertEqual(owner.op_phone_pair('482915007', '192.0.2.7'), {'paired': 'Galaxy'})
        keep.assert_called_once_with(phone)
        owner.phone_watch.assert_called_once()

    def test_an_app_or_a_converter_that_is_behind_is_said_and_nothing_is_kept(self):
        for version, said in ((2, 'phone_app_old'), (9, 'phone_pc_old')):
            owner, phone = self.host(), phone_link.Phone('p', 'Galaxy', '', '192.0.2.7', version)
            with self.subTest(version), patch.object(phone_link, 'search', return_value=[phone]), patch.object(phone_link.Link, 'pair') as pair, patch.object(phone_link, 'keep') as keep:
                self.assertEqual(owner.op_phone_pair('482915007'), {'said': said})
                pair.assert_not_called()
                pair.return_value = phone           # found by its address: only its answer says it
                with patch.object(phone_link, 'search', return_value=[]):
                    self.assertEqual(owner.op_phone_pair('482915007', '192.0.2.7'), {'said': said})
                keep.assert_not_called()

    def test_no_phone_known_asks_nothing_of_the_network(self):
        owner = self.host()
        del owner.phone_watch
        with patch.object(phone_link, 'known', return_value=[]), patch.object(android_kit, 'available', return_value=True):
            owner.phone_watch()
        self.assertIsNone(owner.phone_thread)

    def test_a_game_is_made_on_the_line_and_its_trouble_comes_back(self):
        class Line:
            def add_tasks(self, tasks):
                self.keys = [keys for _, keys, _ in tasks]
                threading.Thread(target=tasks[0][2]).start()
                return True
        line = Line()
        owner = self.host(line=line, joinable=lambda: True, cleaning=False, counts=Mock(), cancel=threading.Event())
        game = Game('/x/Duck Hunt', 'nes', 'a' * 64, 'Duck Hunt')
        self.assertEqual(owner.phone_on_the_line(game, lambda: 'made'), 'made')
        self.assertEqual(line.keys, [(('id', 'nes', 'a' * 64),)])
        with self.assertRaisesRegex(RuntimeError, 'no original'):
            owner.phone_on_the_line(game, Mock(side_effect=RuntimeError('no original')))

        def stopped():
            owner.cancel.set()
            threading.Event().wait(1.2)
            return 'made'
        self.assertEqual(owner.phone_on_the_line(game, stopped), 'made')
        with self.assertRaises(phone_link.Stopped):
            owner.phone_on_the_line(game, lambda: 'made')


if __name__ == '__main__':
    unittest.main()
