"""Compiled Games through the bridge: custom settings, launching, removal, the firmware search's answers, and the guard that no
part of the Bridge replaces another's method. No game is started and nothing is deleted."""
from __future__ import annotations

import ast
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from retrorecomp import firmware_search, firmware_store, game_profiles, game_removal, ui_bridge
from retrorecomp.compiled_games import Game
from retrorecomp.i18n import tr
from tests.bridge_host import bridge

ROOT = Path(__file__).resolve().parents[1]
GAME = Game('C:/Games/One.exe', 'sms', 'a' * 64, 'One')


def host(**attributes):
    return bridge(**{'game': lambda key: GAME, 'compiled_inventory': Mock(roots=[]), 'game_process': None, 'line': None,
                     'games_running': False, 'game_running': Mock(return_value=False), **attributes})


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

    def test_only_the_ticked_lines_are_written(self):
        owner = host(firmware_lines=['lines'])
        with patch.object(firmware_search, 'to_apply', return_value={'ng_bios': 'x'}) as apply:
            self.assertEqual(owner.op_firmware_use({'ng_bios': True}, {'ng_bios': '1'}), {'values': {'ng_bios': 'x'}})
        apply.assert_called_once_with(['lines'], {'ng_bios': True}, {'ng_bios': 1}, {})

    def test_with_copy_the_paths_name_the_copies_and_a_failed_one_is_said(self):
        owner = host(firmware_lines=['lines'])
        with tempfile.TemporaryDirectory() as folder:
            source, missing, store = Path(folder) / 'gba_bios.bin', str(Path(folder) / 'gone.bin'), Path(folder) / 'store'
            source.write_bytes(b'bios')
            found = {'gba_bios': str(source), 'ng_bios': missing}
            with patch.object(firmware_search, 'to_apply', return_value=found), \
                    patch.object(firmware_store, 'store_directory', return_value=store):
                answer = owner.op_firmware_use({'gba_bios': True, 'ng_bios': True}, copy=True)
            self.assertEqual(answer, {'values': {'gba_bios': str(store / 'gba_bios.bin'), 'ng_bios': missing}, 'failed': ['ng_bios']})
            self.assertEqual(source.read_bytes(), b'bios')


class Thumbnails(unittest.TestCase):
    """The pictures the window reads are bounded by their bytes on disk, the least recently used out first."""

    def test_the_least_recently_used_thumbnails_go_once_over_the_bound(self):
        import io
        import os
        import time
        from PIL import Image
        from retrorecomp import ui_bridge_games

        def png(shade):
            out = io.BytesIO()
            Image.new('RGB', (40, 56), (shade, 255 - shade, 7)).save(out, format='PNG')
            return out.getvalue()

        with tempfile.TemporaryDirectory() as folder, patch.object(ui_bridge_games, 'data_directory', return_value=Path(folder)), \
                patch.dict(ui_bridge_games._thumbnails_bytes, clear=True):
            first = Path(ui_bridge_games.thumbnail(png(0)))
            size = first.stat().st_size
            with patch.object(ui_bridge_games, 'THUMBNAILS_BYTES', size * 4 + size // 2):
                paths = [first]
                for shade in (1, 2):
                    paths.append(Path(ui_bridge_games.thumbnail(png(shade))))
                old = time.time() - 100
                for at, path in enumerate(paths):
                    os.utime(path, (old + at, old + at))
                self.assertEqual(ui_bridge_games.thumbnail(png(0)), str(first), 'the same picture, the same file, marked used')
                fourth = Path(ui_bridge_games.thumbnail(png(3)))
                self.assertTrue(all(path.is_file() for path in (first, fourth, *paths[1:])), 'still under the bound')
                Path(ui_bridge_games.thumbnail(png(4)))
                self.assertFalse(paths[1].is_file(), 'the least recently used went first')
                self.assertTrue(first.is_file(), 'a thumbnail read again stays')
                kept = sum(item.stat().st_size for item in Path(folder, ui_bridge_games.THUMBNAILS).glob('*.png'))
                self.assertLessEqual(kept, ui_bridge_games.THUMBNAILS_BYTES)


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
