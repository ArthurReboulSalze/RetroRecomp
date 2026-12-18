"""The ROMS folder queued at start (op_start_roms): a game already converted stays out (F-V5, 16 December 2026: the import
replayed every game at each start), and one line says how many."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from threading import Lock
from types import SimpleNamespace
from unittest.mock import patch

from tests.bridge_host import bridge


class StartRoms(unittest.TestCase):
    def test_converted_games_stay_out_and_one_line_says_how_many(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            roms = root / 'ROMS'
            roms.mkdir()
            done, gone, new = roms / 'done.sms', roms / 'gone.sms', roms / 'new.sms'
            for rom in (done, gone, new):
                rom.write_bytes(b'\0' * 16)
            exe = root / 'Done.exe'
            exe.write_bytes(b'MZ')
            games = {'a': SimpleNamespace(source=str(done), executable=str(exe)),
                     'b': SimpleNamespace(source=str(gone), executable=str(root / 'Deleted.exe'))}     # its exe is gone: queued
            host = bridge(compiled_inventory=SimpleNamespace(games=games, lock=Lock()))
            with patch('retrorecomp.ui_bridge.ROOT', root), \
                    patch('retrorecomp.systems.discover_roms', return_value=[done, gone, new]):
                answer = host.op_start_roms()
            self.assertEqual(sorted(Path(path).name for path in answer['paths']), ['gone.sms', 'new.sms'])
            self.assertEqual(host.lines, ['1 games in ROMS already converted, not queued'])

    def test_nothing_converted_says_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'ROMS').mkdir()
            rom = root / 'ROMS' / 'new.sms'
            host = bridge(compiled_inventory=SimpleNamespace(games={}, lock=Lock()))
            with patch('retrorecomp.ui_bridge.ROOT', root), patch('retrorecomp.systems.discover_roms', return_value=[rom]):
                self.assertEqual(host.op_start_roms(), {'paths': [str(rom)]})
            self.assertEqual(host.lines, [])

    def test_option_off_queues_nothing_and_on_by_default(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'ROMS').mkdir()
            rom = root / 'ROMS' / 'new.sms'
            host = bridge(compiled_inventory=SimpleNamespace(games={}, lock=Lock()))
            with patch('retrorecomp.ui_bridge.ROOT', root), patch('retrorecomp.systems.discover_roms', return_value=[rom]) as found:
                host.saved = {'load_roms_at_start': False}
                self.assertEqual(host.op_start_roms(), {'paths': []})
                found.assert_not_called()                  # the folder is not even walked
                host.saved = {}                            # nothing saved: today's behaviour
                self.assertEqual(host.op_start_roms(), {'paths': [str(rom)]})
                host.saved = {'load_roms_at_start': True}
                self.assertEqual(host.op_start_roms(), {'paths': [str(rom)]})

    def test_option_is_a_common_flag_the_window_keeps(self):
        from retrorecomp.gui_common import INTERFACE_PREFERENCES
        from retrorecomp.ui_bridge_options import COMMON_FLAGS
        self.assertIn(('load_roms_at_start', True), COMMON_FLAGS)
        self.assertIn('load_roms_at_start', INTERFACE_PREFERENCES)
        self.assertIn(('restore_queue_at_start', True), COMMON_FLAGS)
        self.assertIn('restore_queue_at_start', INTERFACE_PREFERENCES)


if __name__ == '__main__':
    unittest.main()
