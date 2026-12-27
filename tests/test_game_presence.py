"""A deleted game leaves the list by itself; one whose drive does not answer stays, greyed (F-C1). Scratch folders only."""
from __future__ import annotations

import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

from retrorecomp import game_presence as presence
from retrorecomp.compiled_games import Game, Inventory
from retrorecomp.platforms import target_id
from tests.bridge_host import bridge, events


def until(found, wait=10):
    end = time.monotonic() + wait
    while not found() and time.monotonic() < end:
        time.sleep(0.01)
    return found()


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.inventory = Inventory(self.root / 'compiled-games.json')
        self.games = {name: self.game(name, number) for number, name in enumerate(('One', 'Two'))}

    def game(self, name, number):
        path = self.root / 'Games' / 'Master System' / f'{name}.exe'
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'MZ')
        game = Game(str(path), 'sms', f'{number:064x}', name, status='covered', favorite=True, target=target_id())
        self.inventory.remember(game)
        return game

    def statuses(self):
        return {game.title: game.status for game in self.inventory.snapshot()}


class Looking(Case):
    def test_there_gone_and_away(self):
        one, two = (self.games[name].executable for name in ('One', 'Two'))
        os.unlink(one)
        self.assertEqual(presence.look([one, two]), {one: presence.GONE, two: presence.THERE})
        with patch.object(presence.os, 'scandir', side_effect=OSError('the network path was not found')):
            self.assertEqual(presence.look([one, two]), {one: presence.AWAY, two: presence.AWAY})

    def test_a_folder_is_listed_once_however_many_games_it_holds(self):
        with patch.object(presence.os, 'scandir', side_effect=os.scandir) as listed:
            presence.look([game.executable for game in self.games.values()])
        self.assertEqual(listed.call_count, 1)

    def test_a_disk_that_is_not_mounted_is_not_a_deleted_game(self):
        """Linux: the folder of an absent disk is missing, or empty, and reads like a deleted game's."""
        root = self.root.as_posix()
        for path, expected in ((f'{root}/media/me/disk/Games/One', True), (f'{root}/Games/Master System/One', False)):
            with self.subTest(path=path):
                self.assertEqual(presence.unmounted(path, {f'{root}/media': 2}, self.root / 'none'), expected)
        table = self.root / 'fstab'
        table.write_text(f'# comment\n/dev/sda1 / ext4 defaults 0 0\nnas:/games {root}/nas nfs defaults 0 0\n', encoding='utf-8')
        self.assertTrue(presence.unmounted(f'{root}/nas/Games/One', {}, table))
        self.assertFalse(presence.unmounted(f'{root}/home/Games/One', {}, table))
        with patch.object(presence.os.path, 'ismount', side_effect=lambda path: str(path).endswith('nas')):
            self.assertFalse(presence.unmounted(f'{root}/nas/Games/One', {}, table), 'mounted: its own listing says')

    def test_each_place_by_itself(self):
        if os.name == 'nt':
            self.assertEqual(presence.place('K:\\Games\\One.exe'), 'k:\\')
            self.assertEqual(presence.place('\\\\nas\\share\\Games\\One.exe'), '\\\\nas\\share\\')
            self.assertFalse(presence.local('\\\\nas\\share\\'))
        else:
            table = [('/mnt/nas', 'nfs4'), ('/', 'ext4')]
            self.assertEqual([presence.place(path, table) for path in ('/mnt/nas/One', '/mnt/nasty/One')], ['/mnt/nas', '/'])
            self.assertEqual([presence.local(where, table) for where, _ in table], [False, True])


class InTheWindow(Case):
    def setUp(self):
        super().setUp()
        self.owner = bridge(compiled_inventory=self.inventory, line=None, saved={}, game_process=None, op_games_refresh=Mock(),
                            status_before={})
        self.owner.presence = presence.Presence(self.owner.games_told)
        self.owner.programs_setup()                 # « Other »'s programs are asked with the games
        self.addCleanup(lambda: until(lambda: not self.owner.presence.asked))

    def changed(self, times=1):
        return until(lambda: len(events(self.owner, 'games_changed')) >= times)

    def test_a_deleted_game_leaves_at_once_and_nothing_else_is_touched(self):
        beside = Path(self.games['One'].executable).with_name('One.sav')
        beside.write_bytes(b'save')
        os.unlink(self.games['One'].executable)
        self.assertEqual(self.owner.op_games_present(), {}, 'answers at once')
        self.assertTrue(self.changed())
        self.assertEqual(self.statuses(), {'Two': 'covered'})
        self.assertEqual([game.title for game in Inventory(self.inventory.path).snapshot()], ['Two'], 'saved so')
        self.assertTrue(beside.is_file())
        self.owner.op_games_refresh.assert_called_with(systems=['sms'])       # renamed beside: its folder is read again

    def test_nothing_changed_says_nothing(self):
        self.owner.op_games_present(local=True)
        self.assertTrue(until(lambda: not self.owner.presence.asked))
        self.assertEqual(events(self.owner, 'games_changed'), [])

    def test_a_drive_away_greys_its_games_then_gives_them_back_as_they_were(self):
        with patch.object(presence, 'look', side_effect=lambda paths: dict.fromkeys(paths, presence.AWAY)):
            self.owner.op_games_present()
            self.assertTrue(self.changed())
        self.assertEqual(self.statuses(), {'One': 'missing', 'Two': 'missing'})
        self.assertTrue(until(lambda: not self.owner.presence.asked))
        self.owner.op_games_present()
        self.assertTrue(self.changed(2))
        self.assertEqual(self.statuses(), {'One': 'covered', 'Two': 'covered'})

    def test_a_silent_nas_holds_nobody_and_its_games_come_back_when_it_wakes(self):
        awake = threading.Event()
        self.addCleanup(awake.set)
        self.owner.presence.wait = 0.05

        def asleep(paths):
            awake.wait(20)
            return dict.fromkeys(paths, presence.THERE)
        with patch.object(presence, 'look', side_effect=asleep) as asked:
            started = time.monotonic()
            self.owner.op_games_present()
            self.owner.op_games_present()
            self.assertLess(time.monotonic() - started, 2)
            self.assertTrue(self.changed())
            self.assertEqual(asked.call_count, 1, 'one question at a time for one place')
            self.assertEqual(self.statuses(), {'One': 'missing', 'Two': 'missing'}, 'greyed, never taken for deleted')
            awake.set()
            self.assertTrue(self.changed(2))
        self.assertEqual(self.statuses(), {'One': 'covered', 'Two': 'covered'})

    def test_playing_a_game_whose_drive_is_away_says_why_and_reads_nothing(self):
        game = self.inventory.games[self.games['One'].key]
        game.status = 'missing'
        self.owner.op_games_present = Mock()
        with patch('retrorecomp.ui_bridge_games.subprocess.Popen') as started, self.assertRaisesRegex(ValueError, 'Drive not answering'):
            self.owner.op_play(game.key)
        started.assert_not_called()
        self.owner.op_games_present.assert_called_once_with()


if __name__ == '__main__':
    unittest.main()
