"""The names the game list shows (retrorecomp/game_names.py, 1.15.2): « Rename » kept by machine and identity in the data folder,
the automatic difference of two arcade sets that share a title, and the bridge's `game_rename`. Presentation only: no report, no
request. No ROM: the reports are small authored files naming catalogue sets."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from retrorecomp import game_names
from retrorecomp.compiled_games import Game
from retrorecomp import data_places
from retrorecomp.ui_bridge_games import GamesServices, game_record

TURTLES = 'Teenage Mutant Ninja Turtles - Turtles in Time'


def arcade_game(folder: Path, set_name: str, title: str = TURTLES) -> Game:
    report = folder / set_name / 'conversion-report.json'
    report.parent.mkdir(parents=True)
    report.write_text(json.dumps({'tool': 'Retro-Recomp', 'title': title, 'rom': {'set': set_name}}), encoding='utf-8')
    identity = (set_name.encode().hex() * 64)[:64]
    return Game(executable=str(folder / f'{set_name}.exe'), system='konami', identity=identity, title=title, report=str(report))


class Store(unittest.TestCase):
    def setUp(self):
        self.path = data_places.file(game_names.FILE)
        self.path.unlink(missing_ok=True)
        self.addCleanup(self.path.unlink, missing_ok=True)

    def test_a_name_is_kept_by_identity_and_taken_back(self):
        self.assertEqual(game_names.rename('sms', 'ab' * 32, '  Alex\nKidd  ', 'Alex Kidd in Miracle World'), 'Alex Kidd')
        data = json.loads(self.path.read_text(encoding='utf-8'))
        self.assertEqual(data, {'format': game_names.FORMAT, 'names': {'sms/' + 'ab' * 32: 'Alex Kidd'}})
        self.assertEqual(game_names.names(), {'sms/' + 'ab' * 32: 'Alex Kidd'})
        # the game's own title, or nothing, takes the name back
        self.assertEqual(game_names.rename('sms', 'ab' * 32, 'Alex Kidd in Miracle World', 'Alex Kidd in Miracle World'), '')
        self.assertEqual(game_names.names(), {})
        self.assertEqual(game_names.clean('x' * 500), 'x' * game_names.LONGEST)

    def test_a_newer_format_is_never_overwritten(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({'format': game_names.FORMAT + 1, 'names': {'a/b': 'Kept'}}), encoding='utf-8')
        self.assertEqual(game_names.names(), {})
        with self.assertRaises(ValueError):
            game_names.rename('sms', 'ab' * 32, 'Name')
        self.assertIn('Kept', self.path.read_text(encoding='utf-8'))

    def test_a_damaged_file_is_kept_aside_never_written_over(self):
        bad = self.path.with_name(game_names.FILE + '.bad')
        bad.unlink(missing_ok=True)
        self.addCleanup(bad.unlink, missing_ok=True)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        damaged = '{"format": 1, "names": {"sms/aa": "Kept"\x00'
        self.path.write_text(damaged, encoding='utf-8')
        self.assertEqual(game_names.names(), {})                       # a reader leaves it be
        self.assertEqual(self.path.read_text(encoding='utf-8'), damaged)
        self.assertEqual(game_names.rename('sms', 'ab' * 32, 'Alex'), 'Alex')
        self.assertEqual(bad.read_text(encoding='utf-8'), damaged)     # the names it held can still be read by hand
        self.assertEqual(game_names.names(), {'sms/' + 'ab' * 32: 'Alex'})
        # damaged a second time: the first one kept aside stays as it was
        second = self.path.with_name(game_names.FILE + '.bad2')
        self.addCleanup(second.unlink, missing_ok=True)
        self.path.write_text('nope', encoding='utf-8')
        game_names.rename('sms', 'ab' * 32, 'Alex 2')
        self.assertEqual((bad.read_text(encoding='utf-8'), second.read_text(encoding='utf-8')), (damaged, 'nope'))


class Differences(unittest.TestCase):
    def test_players_then_the_set_s_own_words(self):
        rows = {'a': {'set': 'a', 'players': 4, 'title': 'Game (4 Players ver UAA)'},
                'b': {'set': 'b', 'players': 2, 'title': 'Game (2 Players ver UDA)'},
                'c': {'set': 'c', 'players': 4, 'title': 'Game (4 Players ver ADA)'},
                'd': None}
        self.assertEqual(game_names.differences(rows), {'a': ' (4P, ver UAA)', 'b': ' (2P)', 'c': ' (4P, ver ADA)', 'd': ''})
        # one set exported twice (Windows and Linux) is one game: nothing to tell apart
        same = {'x': {'set': 's', 'players': 2, 'title': 'G (Japan)'}, 'y': {'set': 's', 'players': 2, 'title': 'G (Japan)'}}
        self.assertEqual(game_names.differences(same), {'x': '', 'y': ''})

    def test_the_2p_and_4p_turtles_from_their_catalogue_and_a_rename_wins(self):
        with tempfile.TemporaryDirectory() as folder:
            four, two = arcade_game(Path(folder), 'tmnt2'), arcade_game(Path(folder), 'tmnt22pu')
            alone = arcade_game(Path(folder), 'ssriders', 'Sunset Riders')
            shown = game_names.shown_titles([four, two, alone], {})
            self.assertEqual(shown, {four.key: TURTLES + ' (4P)', two.key: TURTLES + ' (2P)', alone.key: 'Sunset Riders'})
            # a given name replaces the title and keeps the difference, unless the player typed it
            given = {game_names.key(two.system, two.identity): 'Turtles 2P', game_names.key(four.system, four.identity): 'Turtles'}
            self.assertEqual(game_names.shown_titles([four, two], given), {four.key: 'Turtles (4P)', two.key: 'Turtles 2P'})
            # a whole word only: « 14P » is not « 4P »
            given[game_names.key(four.system, four.identity)] = 'Turtles 14P'
            self.assertEqual(game_names.shown_titles([four, two], given)[four.key], 'Turtles 14P (4P)')
            names = game_names.shown_names([four, two, alone], {})
            record = game_record(four, shown=names)
            self.assertEqual((record['title'], record['real_title'], record['tag']), (TURTLES + ' (4P)', TURTLES, ' (4P)'))
            self.assertNotIn('tag', game_record(alone, shown=names))
            # nothing was written into the reports
            self.assertEqual(json.loads(Path(four.report).read_text(encoding='utf-8'))['title'], TURTLES)


class Bridge(unittest.TestCase):
    """`game_rename` and `games` on a stand-in for the bridge: the collection and the channel only."""

    def setUp(self):
        self.path = data_places.file(game_names.FILE)
        self.path.unlink(missing_ok=True)
        self.addCleanup(self.path.unlink, missing_ok=True)

    def test_rename_answers_the_name_and_asks_the_list_again(self):
        with tempfile.TemporaryDirectory() as folder:
            game = arcade_game(Path(folder), 'tmnt2')
            events = []

            class Inventory:
                games = {game.key: game}

                def snapshot(self):
                    return [game]

                def gun_games(self, games):
                    return set()

                def core_name(self, game):
                    return ''

            class Channel:
                def event(self, name, **fields):
                    events.append(name)

            class Stand(GamesServices):
                compiled_inventory, channel = Inventory(), Channel()

                def tr(self, key):
                    return key

                def phone_games(self):
                    return {}

            stand = Stand()
            self.assertEqual(stand.op_game_rename(game.key, 'Turtles 4P'), {'name': 'Turtles 4P'})
            self.assertEqual(events, ['games_changed'])
            record = stand.games_records()[0]
            self.assertEqual((record['title'], record['real_title'], record.get('renamed')), ('Turtles 4P', TURTLES, True))
            self.assertEqual(stand.op_game_rename(game.key, ''), {'name': ''})
            record = stand.games_records()[0]
            self.assertEqual((record['title'], record.get('renamed')), (TURTLES, None))
            self.assertEqual(game.title, TURTLES)


if __name__ == '__main__':
    unittest.main()
