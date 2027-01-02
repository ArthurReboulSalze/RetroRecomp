"""The ROMS folder queued at start (op_start_roms): a game already converted stays out (F-V5, 16 December 2026: the import
replayed every game at each start), and one line says how many."""
from __future__ import annotations

import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from retrorecomp import ui_bridge
from retrorecomp.batch import BatchItem
from tests.bridge_host import bridge, timeless


class StartRoms(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.roms = self.root / 'ROMS'
        self.roms.mkdir()
        for target, value in (('ROOT', self.root), ('data_directory', lambda: self.root / 'datas')):
            patcher = patch.object(ui_bridge, target, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def host(self, games=(), **saved):
        games = {str(number): game for number, game in enumerate(games)}
        return bridge(items={}, results={}, next_key=0, restore_choices={}, reload_covers={}, scan_cancel=threading.Event(), converting=False,
                      saved={'online_cover': False, **saved}, compiled_inventory=SimpleNamespace(games=games, lock=threading.Lock()))

    def start(self, host):
        """The files the window's start queues, each read by a stand-in."""
        with patch.object(ui_bridge, 'prepare_path', side_effect=lambda path, *_: {
                'item': BatchItem(Path(path), Path(path).stem, 'sms', '1' * 64), 'status': 'waiting', 'result': None}):
            paths = host.op_start_roms()['paths']
            if paths:
                host.op_scan(paths)
            for thread in threading.enumerate():
                if thread.name == 'retro-recomp-scan':
                    thread.join(30)
        return sorted(item.path.name for item in host.items.values())

    def rom(self, name):
        path = self.roms / name
        path.write_bytes(b'\0' * 16)
        return path

    def test_converted_games_stay_out_and_one_line_says_how_many(self):
        done, gone, _ = self.rom('done.sms'), self.rom('gone.sms'), self.rom('new.sms')
        exe = self.root / 'Done.exe'
        exe.write_bytes(b'MZ')
        host = self.host([SimpleNamespace(source=str(done), executable=str(exe), system='sms', identity='0' * 64),
                          SimpleNamespace(source=str(gone), executable=str(self.root / 'Deleted.exe'), system='sms',
                                          identity='2' * 64)])              # its exe is gone: queued
        self.assertEqual(self.start(host), ['gone.sms', 'new.sms'])
        self.assertEqual(timeless(host.lines), ['1 games in ROMS already converted, not queued', 'Conversion list: 2 files looked at, 2 games added (time).'])

    def test_nothing_converted_says_only_what_was_read(self):
        self.rom('new.sms')
        host = self.host()
        self.assertEqual(self.start(host), ['new.sms'])
        self.assertEqual(timeless(host.lines), ['Conversion list: 1 file looked at, 1 game added (time).'])

    def test_option_off_queues_nothing_and_on_by_default(self):
        self.rom('new.sms')
        with patch.object(ui_bridge, 'expand_paths', side_effect=ui_bridge.expand_paths) as walked:
            self.assertEqual(self.start(self.host(load_roms_at_start=False)), [])
            walked.assert_not_called()                     # the folder is not even walked
            self.assertEqual(self.start(self.host()), ['new.sms'], 'nothing saved: on')
            self.assertEqual(self.start(self.host(load_roms_at_start=True)), ['new.sms'])

    def test_option_is_a_common_flag_the_window_keeps(self):
        from retrorecomp.gui_common import INTERFACE_PREFERENCES
        from retrorecomp.ui_bridge_options import COMMON_FLAGS
        self.assertIn(('load_roms_at_start', True), COMMON_FLAGS)
        self.assertIn('load_roms_at_start', INTERFACE_PREFERENCES)
        self.assertIn(('restore_queue_at_start', True), COMMON_FLAGS)
        self.assertIn('restore_queue_at_start', INTERFACE_PREFERENCES)


if __name__ == '__main__':
    unittest.main()
