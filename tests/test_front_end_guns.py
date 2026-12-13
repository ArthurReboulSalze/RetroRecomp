"""The front-end's « Shoot » shelf: which compiled games read a light gun, told to the window in their records."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from retrorecomp.compiled_games import Game, Inventory
from retrorecomp.ui_bridge_games import game_record

GUN = {'system': {'id': 'sms'}, 'peripheral': {'type': 'light_phaser'}}
PAD = {'system': {'id': 'sms'}, 'peripheral': {'type': 'joypad'}}


class GunGames(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.inventory = Inventory(self.folder / 'compiled-games.json')

    def game(self, name, report):
        path = self.folder / f'{name}.json'
        path.write_text(json.dumps(report), encoding='utf-8')
        return Game(str(self.folder / f'{name}.exe'), 'sms', 'a' * 64, name, str(path), watch=name)

    def test_only_the_gun_games_are_flagged_and_a_report_is_read_once(self):
        games = [self.game('gun', GUN), self.game('pad', PAD), Game(str(self.folder / 'bare.exe'), 'sms', 'b' * 64, 'bare')]
        guns = self.inventory.gun_games(games)
        self.assertEqual(guns, {games[0].key})
        self.assertTrue(game_record(games[0], guns=guns)['gun'])
        self.assertNotIn('gun', game_record(games[1], guns=guns))
        Path(games[0].report).unlink()
        self.assertEqual(self.inventory.gun_games(games), guns, 'kept while the row did not change')
        games[0].watch = 'changed'
        self.assertEqual(self.inventory.gun_games(games), set())


class StandIns(unittest.TestCase):
    def test_a_machines_icon_stands_in_and_the_online_covers_choice_decides_the_fetch(self):
        from unittest.mock import patch
        from retrorecomp import ui_bridge_front_end
        services = ui_bridge_front_end.FrontEndServices()
        services.saved = {'online_cover': False}
        with patch('retrorecomp.machine_icons.icon', side_effect=lambda system, online: b'png' if system == 'sms' else None) as icon, \
                patch.object(ui_bridge_front_end, 'thumbnail', side_effect=lambda payload: 'sms.png' if payload else None):
            self.assertEqual(services.op_wall_icon('sms'), {'path': 'sms.png'})
            self.assertEqual(services.op_wall_icon('unknown'), {'path': None}, 'the window then shows the cartridge')
        icon.assert_called_with('unknown', False)
        self.assertTrue(services.op_wall_icon.background, 'the network never holds the requests behind it')


if __name__ == '__main__':
    unittest.main()
