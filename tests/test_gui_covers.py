from pathlib import Path
import queue
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PIL import Image

from retrorecomp.compiled_games import Game
from retrorecomp.gui_common import INTERFACE_PREFERENCES

SHA_A, SHA_B = 'a' * 64, 'b' * 64


def game(identity=SHA_A, title='Synthetic Game', system='sms'):
    return Game(f'C:/Games/{title}.exe', system, identity, title, report=f'C:/Games/{title}.json')


def png(path, size=(40, 56), colour=(200, 40, 40, 255)):
    Image.new('RGBA', size, colour).save(path)
    return path


class MissingBoxArt(unittest.TestCase):


    def test_the_option_never_reaches_a_converter(self):
        self.assertIn('ask_missing_cover', INTERFACE_PREFERENCES)


class CoverInputTests(unittest.TestCase):
    """A search made after the conversion (the front-end's, a card's) asks as the game it was converted from (covers, 28 Nov 2026)."""

    def test_the_search_knows_the_game_by_its_source_or_its_report(self):
        import json
        import tempfile
        from retrorecomp.compiled_games import Game
        from retrorecomp.game_details import cover_input
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            cache = folder / 'BoxArt' / 'cps1'

            def game(system, report, source=''):
                path = folder / (system + '-report.json')
                path.write_text(json.dumps(report), encoding='utf-8')
                return Game(executable=str(folder / 'Game.exe'), system=system, identity='0' * 64, title='Final Fight',
                            report=str(path), source=source)
            dump = folder / 'Adventures of Lolo (Europe).gb'
            dump.write_bytes(b'authored')
            # the row's source gone, the report's still there: that file, so ScreenScraper can hash it
            self.assertEqual(cover_input(game('gb', {'source_rom': str(dump), 'rom': {'name': 'x.gb'}}, 'gone.gb'), cache), dump)
            # an arcade set gone from disk: its MAME set name, under a folder that does not exist
            found = cover_input(game('cps1', {'rom': {'set': 'ffight'}, 'source_rom': str(folder / 'gone' / 'ffight.zip')}), cache)
            self.assertEqual(found.name, 'ffight.zip')
            self.assertFalse(found.parent.exists())
            # only a name in the report: that name; nothing at all: the title
            self.assertEqual(cover_input(game('gb', {'rom': {'name': 'Tetris (World).gb'}}), cache).name, 'Tetris (World).gb')
            self.assertEqual(cover_input(game('gb', {}), cache).name, 'Final Fight.rom')
            # a set name of another shape is not taken as one
            self.assertEqual(cover_input(game('cps1', {'rom': {'set': '../x'}}), cache).name, 'Final Fight.rom')

    def test_the_search_asks_for_boxes_only_through_the_conversions_pipeline(self):
        import tempfile
        from unittest.mock import patch
        from retrorecomp.compiled_games import Game
        from retrorecomp.game_details import Cards
        with tempfile.TemporaryDirectory() as folder:
            cards = Cards(Path(folder) / 'cards')
            game = Game(executable=str(Path(folder) / 'Game.exe'), system='gb', identity='1' * 64, title='Game')
            with patch('retrorecomp.artwork.resolve_cover', side_effect=ValueError('no box')) as resolve:
                with self.assertRaises(ValueError):
                    cards.online_cover(game)
            self.assertTrue(resolve.call_args.kwargs['boxes_only'])
            self.assertTrue(resolve.call_args.kwargs['online'])

if __name__ == '__main__':
    unittest.main()
