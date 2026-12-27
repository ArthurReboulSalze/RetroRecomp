"""« Remove the box art » (Arthur, 14 December 2026): the machine's icon stands for the game in the window and on its executable,
and nothing that runs by itself brings the old image back. No network, no real game."""
from __future__ import annotations

from io import BytesIO
import json
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from PIL import Image

from retrorecomp import batch, cover_apply, machine_icons
from retrorecomp.compiled_games import Game
from retrorecomp.game_details import Cards
from retrorecomp.systems import get_profile
from tests.bridge_host import bridge, events


def png(colour, size=(64, 96)):
    buffer = BytesIO()
    Image.new('RGBA', size, colour).save(buffer, format='PNG')
    return buffer.getvalue()


ICON = png('blue', (256, 256))


class Removal(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.cards = Cards(self.root / 'data')
        found = self.root / 'found.png'         # what the conversion found, named by its report
        found.write_bytes(png('green'))
        self.report = self.root / 'report.json'
        self.report.write_text(json.dumps({'artwork': {'image': str(found)}}))
        self.game = Game(str(self.root / 'Game.exe'), 'sms', 'a' * 64, 'Game', report=str(self.report))
        for patcher in (patch('retrorecomp.game_details.data_directory', return_value=self.root / 'data'),
                        patch('retrorecomp.cover_sources.request', side_effect=AssertionError('no network')),
                        patch.object(machine_icons, 'icon', side_effect=lambda system, online=True: ICON)):
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_nothing_found_by_itself_comes_back_and_an_image_given_by_hand_does(self):
        self.assertIsNotNone(self.cards.cover(self.game))
        self.cards.remove_cover(self.game)
        with patch('retrorecomp.game_details.pe_icon', side_effect=AssertionError('the executable still shows the old one')):
            self.assertIsNone(self.cards.cover(self.game))
            self.assertIsNone(self.cards.cached_cover(self.game))
        self.assertIsNone(self.cards.override(self.game))
        self.report.write_text(json.dumps({'artwork': {'image': str(self.root / 'found.png')}, 'again': True}))     # reconverted
        self.assertIsNone(self.cards.cached_cover(self.game))
        self.cards.save_metadata(self.game, 'en', {'description': 'Summary'})
        self.assertTrue(self.cards.removed(self.game), 'the details of the card leave it removed')
        self.cards.set_cover(self.game, png('red'), override=True)
        self.assertFalse(self.cards.removed(self.game))
        self.assertIsNotNone(self.cards.override(self.game))

    def test_a_chosen_image_comes_back_with_the_undo(self):
        chosen = self.cards.set_cover(self.game, png('red'), override=True).read_bytes()
        self.cards.remove_cover(self.game)
        self.cards.remove_cover(self.game)          # twice is once
        self.assertIsNone(self.cards.override(self.game))
        self.cards.restore_cover(self.game)
        self.assertEqual(self.cards.override(self.game).read_bytes(), chosen)
        self.assertFalse(self.cards.removed(self.game))

    def test_the_machines_icon_goes_on_the_executable_else_the_cartridge_and_once(self):
        self.cards.set_cover(self.game, png('red'), override=True)
        self.cards.remove_cover(self.game)
        with patch('retrorecomp.paths.load_preferences', return_value={}):
            self.assertEqual(cover_apply.plan([self.game])['ready'], [(self.game, ICON)])
            with patch.object(machine_icons, 'icon', return_value=None):
                (_, cartridge), = cover_apply.plan([self.game])['ready']
        ico, square = cover_apply.icon_files(cartridge, {}, 'sms', self.root / 'icon')
        self.assertTrue(ico and square, 'the cartridge makes an icon')
        import hashlib
        report = {'cover_applied': {'image_sha256': hashlib.sha256(ICON).hexdigest()}}
        with patch('retrorecomp.paths.load_preferences', return_value={}), patch.object(cover_apply, 'read_report', return_value=(self.report, report)):
            self.assertEqual(cover_apply.plan([self.game])['same'], [self.game])

    def converted_with(self):
        """The cover and the options a conversion of the game from the queue would run with."""
        item = SimpleNamespace(system='sms', sha256='a' * 64, title='Game', path=Path('Game.sms'), cover=None, standard_override=None, variant=None)
        seen = {}

        def asked(item, settings):
            seen.update(settings)
            raise RuntimeError('far enough')
        with patch('retrorecomp.freshness.request_parts', side_effect=asked):
            batch._convert_one(0, item, 1, get_profile('sms'), self.root, self.root, self.root, [], lambda message: None, {'use_cover': True})
        return item.cover, seen['use_cover']

    def test_a_conversion_looks_for_no_cover_once_it_was_removed(self):
        self.assertEqual(self.converted_with(), (None, True))
        self.cards.remove_cover(self.game)
        self.assertEqual(self.converted_with(), (None, False), 'prepare_icon then takes the machine icon')
        chosen = self.cards.set_cover(self.game, png('red'), override=True)
        self.assertEqual(self.converted_with(), (chosen, True))

    def host(self):
        return bridge(chosen_games=lambda keys: [self.game], cover_lock=threading.RLock(), start_cover_apply=Mock(),
                      cover_list=Mock(entries={}), cover_game_busy=lambda game: False)

    def test_the_window_removes_then_gives_the_icon_to_the_executable(self):
        self.cards.set_cover(self.game, png('red'), override=True)
        owner = self.host()
        self.assertTrue(type(owner).op_cover_remove.background, 'the icon may be fetched: never on the requests thread')
        with patch('retrorecomp.paths.load_preferences', return_value={}):
            self.assertEqual(owner.op_cover_remove(['k']), {'removed': 1})
        owner.start_cover_apply.assert_called_once_with([(self.game, ICON)])
        self.assertTrue(self.cards.removed(self.game))

    def test_a_game_in_use_is_said_and_takes_its_icon_later(self):
        owner = self.host()
        owner.cover_game_busy = lambda game: True
        with patch('retrorecomp.paths.load_preferences', return_value={}):
            owner.op_cover_remove(['k'])
        owner.start_cover_apply.assert_not_called()
        self.assertIn('Game', owner.lines[0])
        self.assertTrue(self.cards.removed(self.game))

    def test_the_undo_of_the_file_brings_the_image_back(self):
        self.cards.set_cover(self.game, png('red'), override=True)
        self.cards.remove_cover(self.game)
        owner = self.host()
        owner.messages = Mock()
        with patch('retrorecomp.cover_apply.undo_cover', return_value=cover_apply.Outcome(self.game, True)):
            owner.undo_applied_cover(self.game)
        self.assertIsNotNone(self.cards.override(self.game))

    def test_the_wall_says_which_games_its_search_for_missing_covers_must_leave(self):
        self.cards.remove_cover(self.game)
        owner = bridge(compiled_inventory=SimpleNamespace(games={'k': self.game}))
        owner.front_end_setup()
        owner.wall_wanted = ['k', 'unknown']
        with patch.object(owner, 'wall_lock', threading.Condition()):
            worker = threading.Thread(target=owner.wall_reader, daemon=True)
            worker.start()
            for _ in range(200):
                if len(events(owner, 'wall_cover')) == 2:
                    break
                worker.join(0.02)
            owner.wall_stop.set()
            with owner.wall_lock:
                owner.wall_lock.notify_all()
            worker.join(5)
        self.assertEqual([(event['path'], event['removed']) for event in events(owner, 'wall_cover')], [(None, True), (None, False)])


if __name__ == '__main__':
    unittest.main()
