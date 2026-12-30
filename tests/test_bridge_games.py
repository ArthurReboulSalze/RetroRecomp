"""Compiled Games through the bridge: custom settings, launching, removal, the firmware search's answers, and the guard that no
part of the Bridge replaces another's method. No game is started and nothing is deleted."""
from __future__ import annotations

import ast
import re
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from retrorecomp import firmware_search, firmware_store, game_logs, game_profiles, game_removal, ui_bridge
from retrorecomp.compiled_games import Game
from retrorecomp.i18n import tr
from retrorecomp.platforms import target_id
from tests.bridge_host import bridge

ROOT = Path(__file__).resolve().parents[1]
GAME = Game('C:/Games/One.exe', 'sms', 'a' * 64, 'One')


def host(**attributes):
    return bridge(**{'game': lambda key: GAME, 'compiled_inventory': Mock(roots=[]), 'game_process': None, 'line': None,
                     'games_running': False, 'op_games_present': Mock(), 'game_running': Mock(return_value=False), **attributes})


class Profiles(unittest.TestCase):
    def test_the_custom_settings_box_ticks_unticks_and_says_why_it_cannot(self):
        owner = host()
        with patch.object(game_profiles, 'supported', return_value=False), patch.object(game_profiles, 'tick') as tick:
            self.assertEqual(owner.op_custom_settings('k'), {'on': False})
        tick.assert_not_called()
        with patch.object(game_profiles, 'supported', return_value=True), patch.object(game_profiles, 'active', return_value=False), \
                patch.object(game_profiles, 'tick') as tick:
            self.assertEqual(owner.op_custom_settings('k'), {'on': True})
            tick.side_effect = OSError('read only')
            with self.assertRaisesRegex(ValueError, tr('custom_settings_failed', 'en')[:12]):
                owner.op_custom_settings('k')
        with patch.object(game_profiles, 'supported', return_value=True), patch.object(game_profiles, 'active', return_value=True), \
                patch.object(game_profiles, 'untick') as untick:
            self.assertEqual(owner.op_custom_settings('k'), {'on': False})
        untick.assert_called_once()

    def test_a_reset_is_refused_while_the_game_runs(self):
        owner = host()
        with patch.object(game_profiles, 'supported', return_value=True), patch.object(game_profiles, 'has_profile', return_value=True), \
                patch.object(game_profiles, 'create_profile') as create:
            owner.game_running.return_value = True
            with self.assertRaises(ValueError):
                owner.op_custom_settings_reset('k')
            create.assert_not_called()
            owner.game_running.return_value = False
            owner.op_custom_settings_reset('k')
        create.assert_called_once_with(GAME, replace=True)

    def test_one_game_at_a_time_and_only_for_this_system(self):
        owner = host(game_process=Mock(poll=Mock(return_value=None)))
        self.assertEqual(owner.op_play('k'), {'started': False})
        owner = host()
        owner.game = lambda key: Game('C:/Games/One.exe', 'sms', 'a' * 64, 'One', target='other-system')
        with self.assertRaises(ValueError):
            owner.op_play('k')

    def test_every_launch_passes_the_games_settings(self):
        """Every program the bridge starts for a game gets the environment that names its settings file."""
        for name in ('ui_bridge_games.py', 'ui_bridge_front_end.py', 'ui_bridge.py'):
            tree = ast.parse((ROOT / 'retrorecomp' / name).read_text(encoding='utf-8'))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and getattr(node.func, 'attr', '') == 'Popen' and 'path' in ast.unparse(node.args[0]):
                    self.assertIn('env', [keyword.arg for keyword in node.keywords], f'{name}:{node.lineno}')


class StartLine(unittest.TestCase):
    """datas/logs/bridge.log says where the time of each start went (players' reports F-D1 and F-D6: a freeze before the game)."""

    def play(self, folder, started=None, line=None):
        """op_play on a game that is not started, on a clock that gives each step its own length; (the log's text, the events)."""
        log = Path(folder) / 'bridge.log'
        channel = Mock()
        owner = host(channel=channel, played_memory=Mock(), op_games_refresh=Mock())
        owner.game = lambda key: Game(str(Path(folder) / 'My Games' / 'One Game.exe'), 'sms', 'a' * 64, 'One',
                                      target=target_id())
        clock = [100.0]

        def step(seconds, answer=None):
            def run(*arguments, **named):
                clock[0] += seconds
                return answer
            return run
        process = Mock(poll=Mock(return_value=0))
        ended = threading.Event()
        owner.op_games_refresh.side_effect = lambda keys: ended.set()
        with patch('retrorecomp.ui_bridge_games.time', Mock(wraps=time, perf_counter=lambda: clock[0])), \
                patch('retrorecomp.game_logs.bridge_log_path', return_value=log), \
                patch('retrorecomp.device_settings.share_devices', side_effect=step(1.25)), \
                patch.object(game_profiles, 'launch_environment', side_effect=step(0.030, {})), \
                patch('retrorecomp.game_logs.new_game_log', side_effect=step(0.012)), \
                patch('retrorecomp.ui_bridge_games.subprocess.Popen', side_effect=started or step(4.5, process)), \
                patch('retrorecomp.ui_bridge_games.append_bridge_log', side_effect=line, wraps=game_logs.append_bridge_log):
            try:
                self.assertEqual(owner.op_play('k'), {'started': True})
                self.assertTrue(ended.wait(10))
            finally:
                text = log.read_text(encoding='utf-8') if log.is_file() else ''
        return text, channel.event.call_args_list

    def test_a_start_leaves_one_line_with_its_three_times(self):
        with tempfile.TemporaryDirectory() as folder:
            text, events = self.play(folder)
        self.assertRegex(text, r'\A\d{4}-\d\d-\d\d \d\d:\d\d:\d\d \[game start\] One Game\.exe: shared devices 1250 ms, '
                               r'custom settings and logs 42 ms, process creation 4500 ms\n\Z')
        self.assertNotIn('My Games', text)              # the file's name, never the player's folders
        self.assertEqual([event.args[0] for event in events], ['played'])   # and nothing in the log panel

    def test_a_line_that_cannot_be_written_never_loses_the_end_of_the_game(self):
        with tempfile.TemporaryDirectory() as folder, patch('retrorecomp.ui_bridge_games.swallowed') as told:
            text, events = self.play(folder, line=RuntimeError('no folder'))
        self.assertEqual((text, [event.args[0] for event in events]), ('', ['played']))
        told.assert_called_once()

    def test_a_game_that_does_not_start_leaves_no_line(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ValueError, re.escape(tr('game_launch_failed', 'en'))):
                self.play(folder, started=OSError('refused'))
            self.assertFalse((Path(folder) / 'bridge.log').exists())


class Removal(unittest.TestCase):
    def test_nothing_is_planned_while_a_game_or_a_batch_runs(self):
        for attributes in ({'games_running': True}, {'line': object()}, {'game_running': Mock(return_value=True)}):
            owner = host(chosen_games=lambda keys: [GAME], **attributes)
            with self.assertRaises(ValueError):
                owner.op_delete_plan(['k'])

    def test_a_refused_game_is_named_and_a_failed_removal_keeps_it_listed(self):
        other = Game('C:/Games/Two.exe', 'sms', 'b' * 64, 'Two')
        owner = host(chosen_games=lambda keys: [GAME, other])
        planned = SimpleNamespace(game=GAME, files=[Path(GAME.executable)], trash=True, saves=[], kept=None)

        def plan(game, roots, leaving):
            if game is other:
                raise game_removal.Refused('elsewhere')
            return planned
        with patch.object(game_removal, 'plan', side_effect=plan), patch.object(game_removal, 'share_out'):
            answer = owner.op_delete_plan(['k', 'l'])
        self.assertEqual((answer['refused'], [item['title'] for item in answer['plans']]), (['Two'], ['One']))
        with patch.object(game_removal, 'delete', side_effect=OSError('locked')):
            done = owner.op_delete()
        self.assertEqual(done['done'], 0)
        self.assertIn('locked', done['errors'][0])
        owner.channel.event.assert_called_once_with('deleting', done=0, total=1)
        owner.compiled_inventory.forget.assert_not_called()


class Firmware(unittest.TestCase):
    def test_a_cancelled_search_applies_nothing_and_an_unreadable_folder_still_answers(self):
        owner = host(firmware_cancel=threading.Event(), firmware_lines=[])
        with patch.object(firmware_search, 'search', side_effect=OSError('gone')):
            answer = owner.op_firmware_search('Z:/nowhere')
        self.assertEqual(answer['lines'], [])
        self.assertTrue(answer['summary'])
        with patch.object(firmware_search, 'search', return_value=SimpleNamespace(cancelled=True)):
            self.assertEqual(owner.op_firmware_search('Z:/nowhere'), {'cancelled': True})


class MachinesShown(unittest.TestCase):
    def test_the_machines_a_refresh_is_limited_to(self):
        from retrorecomp.ui_bridge_games import machines
        self.assertEqual(machines(['sms', 'gg']), {'sms', 'gg'})
        self.assertEqual(machines([]), set(), 'an empty shelf: no machine')
        for every in (None, 'sms', [1], {'sms': 1}):
            self.assertIsNone(machines(every), every)


class ScanQueue(unittest.TestCase):
    """A Refresh pressed or a machine switched to while a scan runs waits for it (one slot, the last one wins; a Refresh is
    never replaced by a switch's quiet refresh), instead of being dropped (independent review, 17 Dec 2026)."""

    def services(self):
        import threading
        from unittest.mock import Mock
        from retrorecomp.ui_bridge_games import GamesServices
        services = GamesServices.__new__(GamesServices)
        services.games_setup()
        services.channel, services.line = Mock(), None
        services.games_records = lambda: []
        return services, threading.Event()

    def test_a_refresh_pressed_during_a_scan_runs_after_it(self):
        services, release = self.services()
        ran = []
        self.assertTrue(services.games_work(lambda: (release.wait(5), ran.append('first')), queue=True))
        self.assertTrue(services.games_work(lambda: ran.append('second'), queue=True), 'queued, not refused')
        services.games_queue('refresh', lambda: ran.append('switch'))
        self.assertEqual(services.games_pending[0], 'scan', 'a switch never replaces a Refresh')
        release.set()
        for _ in range(500):
            if len(ran) == 2 and not services.games_running:
                break
            time.sleep(0.01)
        self.assertEqual(ran, ['first', 'second'])
        done = [call.kwargs for call in services.channel.event.call_args_list if call.args[0] == 'games_done']
        self.assertEqual([event['waiting'] for event in done], [True, False], 'the window keeps « Searching… » meanwhile')

    def test_the_last_machine_switched_to_is_refreshed_after_the_scan(self):
        services, release = self.services()
        services.games_work(lambda: release.wait(5))
        services.op_games_refresh(systems=['nes'], every=20)
        services.op_games_refresh(systems=['md'], every=20)
        services.op_games_refresh = Mock()          # what the waiting refresh calls once the scan ends
        release.set()
        for _ in range(500):
            if services.op_games_refresh.called:
                break
            time.sleep(0.01)
        services.op_games_refresh.assert_called_once_with(systems=['md'], every=20)

    def test_a_quiet_refresh_says_when_it_begins_and_when_it_is_over(self):
        # the front-end turns its Refresh picture meanwhile (wall_draw/modern.rs), even when nothing changed
        from retrorecomp.ui_bridge_games import GamesServices
        told, over = [], threading.Event()

        def event(name, **fields):
            told.append((name, fields))
            if fields.get('on') is False:
                over.set()
        services = GamesServices.__new__(GamesServices)
        services.channel, services.compiled_inventory, services.saved, services.line = Mock(event=event), Mock(), {}, None
        services.games_running, services.games_refreshed_at, services.games_pending = False, {}, None
        services.games_lock = threading.Lock()
        for failed in (False, True):
            over.clear()
            with patch('retrorecomp.ui_bridge.conversion_preferences', return_value={}), patch('retrorecomp.ui_bridge_games.swallowed'), \
                    patch('retrorecomp.ui_bridge_games.refresh_changed', side_effect=OSError() if failed else None, return_value=0):
                services.op_games_refresh()
                self.assertTrue(over.wait(10))
        self.assertEqual(told, [('games_refreshing', {'on': True}), ('games_refreshing', {'on': False})] * 2)


class Thumbnails(unittest.TestCase):
    """The box-art cache (Options › Disk space): one size for the services' thumbnails and the window's scaled covers, the
    least recently used out first; lowering it trims at once; « Clear » empties both folders."""

    @staticmethod
    def png(shade):
        import io
        from PIL import Image
        out = io.BytesIO()
        Image.new('RGB', (40, 56), (shade, 255 - shade, 7)).save(out, format='PNG')
        return out.getvalue()

    def test_the_least_recently_used_thumbnails_go_once_over_the_bound(self):
        import os
        import time
        from retrorecomp import box_art_cache, ui_bridge_games
        with tempfile.TemporaryDirectory() as folder, patch.object(ui_bridge_games, 'data_directory', return_value=Path(folder)), \
                patch.dict(box_art_cache._counted, clear=True):
            first = Path(ui_bridge_games.thumbnail(self.png(0)))
            size = first.stat().st_size
            with patch.object(box_art_cache, 'thumbnails_limit', return_value=size * 4 + size // 2):
                paths = [first]
                for shade in (1, 2):
                    paths.append(Path(ui_bridge_games.thumbnail(self.png(shade))))
                old = time.time() - 100
                for at, path in enumerate(paths):
                    os.utime(path, (old + at, old + at))
                self.assertEqual(ui_bridge_games.thumbnail(self.png(0)), str(first), 'the same picture, the same file, marked used')
                fourth = Path(ui_bridge_games.thumbnail(self.png(3)))
                self.assertTrue(all(path.is_file() for path in (first, fourth, *paths[1:])), 'still under the bound')
                ui_bridge_games.thumbnail(self.png(4))
                self.assertFalse(paths[1].is_file(), 'the least recently used went first')
                self.assertTrue(first.is_file(), 'a thumbnail read again stays')
                kept = sum(item.stat().st_size for item in Path(folder, ui_bridge_games.THUMBNAILS).glob('*.png'))
                self.assertLessEqual(kept, size * 4 + size // 2)

    def test_another_instances_thumbnails_are_counted_after_a_tenth_of_the_share(self):
        from retrorecomp import box_art_cache
        with tempfile.TemporaryDirectory() as folder, patch.dict(box_art_cache._counted, clear=True), \
                patch.dict(box_art_cache._unmeasured, clear=True), patch.object(box_art_cache, 'thumbnails_limit', return_value=1000):
            folder = Path(folder)
            real = lambda: sum(item.stat().st_size for item in folder.glob('*.png'))
            (folder / 'mine.png').write_bytes(b'x' * 10)
            box_art_cache.thumbnail_added(folder, 10)
            self.assertEqual(box_art_cache._counted[folder], 10, 'counted from the folder the first time')
            for at in range(30):        # another window's services, unseen here
                (folder / f'theirs{at}.png').write_bytes(b'x' * 20)
            for at in range(10):        # under a tenth of the share added here: counted, not listed
                (folder / f'mine{at}.png').write_bytes(b'x' * 10)
                box_art_cache.thumbnail_added(folder, 10)
            self.assertEqual(box_art_cache._counted[folder], 110)
            (folder / 'mine10.png').write_bytes(b'x' * 10)
            box_art_cache.thumbnail_added(folder, 10)
            self.assertEqual(box_art_cache._counted[folder], real(), 'past a tenth: the folder listed again')

    def test_the_window_has_the_same_bounds_and_rule(self):
        # the window reads the size before the services answer (gui/src/cover_cache.rs): its bounds are these, and a saved
        # value stands for the same size on both sides, a 0 or a value out of range included (one table, kept in the Rust test)
        import json
        import re
        from retrorecomp import box_art_cache
        source = (Path(__file__).resolve().parents[1] / 'gui' / 'src' / 'cover_cache.rs').read_text(encoding='utf-8')
        constant = lambda name: re.search(rf'pub const {name}: [^=]+ = ([^;]+);', source).group(1).strip('"')
        for name in ('DEFAULT_MB', 'LEAST_MB', 'MOST_MB'):
            self.assertEqual(int(constant(name)), getattr(box_art_cache, name), name)
        self.assertEqual(float(constant('THUMBNAILS_SHARE')), box_art_cache.THUMBNAILS_SHARE)
        self.assertEqual((constant('FOLDER'), constant('THUMBNAILS')), (box_art_cache.COVERS, box_art_cache.THUMBNAILS))
        self.assertIn(f'const PREFERENCE: &str = "{box_art_cache.PREFERENCE}";', source)
        cases = json.loads(re.search(r'const CASES: &str = r#"(.+)"#;', source).group(1))
        self.assertGreaterEqual(len(cases), 10)
        for saved, mb in cases:
            self.assertEqual(box_art_cache.chosen(saved), mb, saved)
            self.assertEqual(box_art_cache.chosen_mb({} if saved is None else {box_art_cache.PREFERENCE: saved}), mb, saved)
        options = (Path(__file__).resolve().parents[1] / 'gui' / 'src' / 'options.rs').read_text(encoding='utf-8')
        self.assertNotRegex(options, r'box_art_cache_mb"\.into\(\), \d', 'the field takes its bounds from cover_cache.rs')

    def test_one_size_for_both_folders_saved_measured_lowered_and_cleared(self):
        from retrorecomp import box_art_cache
        self.assertEqual(box_art_cache.chosen_mb({}), box_art_cache.DEFAULT_MB)
        self.assertEqual(box_art_cache.chosen_mb({'box_art_cache_mb': 50}), box_art_cache.LEAST_MB)
        self.assertEqual(box_art_cache.chosen_mb({'box_art_cache_mb': 10 ** 6}), box_art_cache.MOST_MB)
        self.assertEqual(box_art_cache.chosen_mb({'box_art_cache_mb': 'many'}), box_art_cache.DEFAULT_MB)
        with tempfile.TemporaryDirectory() as folder, patch.object(box_art_cache, 'data_directory', return_value=Path(folder)), \
                patch.dict(box_art_cache._counted, clear=True), patch.object(box_art_cache, '_chosen_mb', None):
            thumbnails, covers = Path(folder, box_art_cache.THUMBNAILS), Path(folder, box_art_cache.COVERS)
            thumbnails.mkdir()
            covers.mkdir()
            for at in range(4):
                (thumbnails / f'{at}.png').write_bytes(b'p' * 1000)
                (covers / f'{at}.cover').write_bytes(b'c' * 500)
            (covers / 'paths.tsv').write_text('/export/a\ta.png', encoding='utf-8')
            figures = box_art_cache.measure()
            self.assertEqual(figures, {'used': 6000, 'thumbnail_each': 1000, 'cover_each': 500, 'share': box_art_cache.THUMBNAILS_SHARE})
            # lowered: the thumbnails over their share go now (the window trims its own folder)
            with patch.object(box_art_cache, 'thumbnails_limit', return_value=2500):
                box_art_cache.choose(128)
            self.assertEqual(len(list(thumbnails.glob('*.png'))), 2)
            self.assertEqual(box_art_cache.clear(), 2000 + 2000)
            self.assertEqual(list(thumbnails.iterdir()) + sorted(path.name for path in covers.iterdir()), ['paths.tsv'])

    def test_the_options_page_offers_saves_and_clears_the_box_art_cache(self):
        from retrorecomp import box_art_cache, ui_bridge_options
        owner = host(converting=True)
        with patch.object(ui_bridge_options, 'load_preferences', return_value={'box_art_cache_mb': 2048}):
            values = owner.op_options()['values']
        self.assertEqual(values.get('box_art_cache_mb'), '2048')
        cleared = threading.Event()
        owner.space_event = Mock()
        owner.channel = Mock(event=Mock(side_effect=lambda name, **_: cleared.set() if name == 'cleaning_done' else None))
        with patch.object(box_art_cache, 'clear', return_value=123) as clear, patch.object(box_art_cache, 'measure', return_value={'used': 0}):
            self.assertEqual(owner.op_space_free('boxart'), {'started': True}, 'cleared while a conversion runs: no conversion reads it')
            self.assertTrue(cleared.wait(5))
        clear.assert_called_once()
        owner.space_event.assert_called_with('boxart', phase='cleared', freed=123, used=0)


class OneDefinition(unittest.TestCase):
    def test_no_method_of_the_bridge_is_defined_by_two_of_its_parts(self):
        """The window's methods come from several classes: a second definition silently wins (27 November to 8 December 2026)."""
        seen = {}
        for part in ui_bridge.Bridge.__mro__[:-1]:
            for name, value in vars(part).items():
                if callable(value) and not name.startswith('__'):
                    seen.setdefault(name, []).append(part.__name__)
        self.assertEqual({name: parts for name, parts in seen.items() if len(parts) > 1}, {})


if __name__ == '__main__':
    unittest.main()
