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


from retrorecomp import cover_requests as gc
from retrorecomp.cover_requests import CoverApplier

class Window(CoverApplier):
    """The parts of the bridge the cover applier reads; nothing is started."""

    def __init__(self):
        self.messages, self.line = queue.Queue(), None
        self.game_running = Mock(return_value=False)
        self.start_cover_apply = Mock()

    def tr(self, key, **values):
        return key

    tr_en = tr


def game(identity=SHA_A, title='Synthetic Game', system='sms'):
    return Game(f'C:/Games/{title}.exe', system, identity, title, report=f'C:/Games/{title}.json')


def png(path, size=(40, 56), colour=(200, 40, 40, 255)):
    Image.new('RGBA', size, colour).save(path)
    return path


class MissingBoxArt(unittest.TestCase):


    def test_the_option_never_reaches_a_converter(self):
        self.assertIn('ask_missing_cover', INTERFACE_PREFERENCES)

    def test_an_empty_lookup_and_a_title_screen_stand_in_are_missing_box_art(self):
        self.assertTrue(gc.box_art_missing({'artwork': {'embedded': False, 'source': 'missing'}}))
        self.assertTrue(gc.box_art_missing({'artwork': {'embedded': True, 'source': 'libretro', 'media_style': 'title'}}))
        self.assertTrue(gc.box_art_missing({'artwork': {'embedded': True, 'source': 'local', 'media_style': 'snapshot'}}))

    def test_a_cover_found_chosen_or_turned_off_is_not_missing(self):
        self.assertFalse(gc.box_art_missing({'artwork': {'embedded': True, 'source': 'libretro', 'media_style': 'boxart'}}))
        self.assertFalse(gc.box_art_missing({'artwork': {'embedded': True, 'source': 'explicit'}}))
        self.assertFalse(gc.box_art_missing({'artwork': {'embedded': False, 'source': 'disabled'}}))
        self.assertFalse(gc.box_art_missing({'artwork': {'embedded': False, 'source': 'explicit'}}))
        self.assertFalse(gc.box_art_missing({}))                  # a report without artwork says nothing
        self.assertFalse(gc.box_art_missing({'artwork': 'odd'}))
        self.assertFalse(gc.box_art_missing(None))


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


class Images(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())

    def test_the_manual_box_art_file_types_are_the_ones_accepted(self):
        from retrorecomp.artwork import FORMATS
        self.assertEqual(set(gc.COVER_EXTENSIONS), FORMATS)

    def test_a_real_image_is_read_and_other_files_are_refused_with_their_reason(self):
        self.assertTrue(gc.read_cover(png(self.folder / 'Box.PNG')).startswith(b'\x89PNG'))
        text = self.folder / 'notes.txt'
        text.write_text('not an image', encoding='utf-8')
        with self.assertRaises(gc.CoverRefused) as refused:
            gc.read_cover(text)
        self.assertEqual(refused.exception.key, 'cover_ask_refused_type')
        broken = self.folder / 'broken.jpg'
        broken.write_bytes(b'\xff\xd8 not really a jpeg')
        with self.assertRaises(gc.CoverRefused) as refused:
            gc.read_cover(broken)
        self.assertEqual(refused.exception.key, 'cover_ask_refused_image')
        clear = png(self.folder / 'clear.png', colour=(0, 0, 0, 0))
        with self.assertRaises(gc.CoverRefused):
            gc.read_cover(clear)                                  # fully transparent: the manual path refuses it too
        with self.assertRaises(gc.CoverRefused):
            gc.read_cover(self.folder / 'gone.png')


class Requests(unittest.TestCase):
    def test_each_exact_game_is_listed_once_in_the_order_it_ended(self):
        requests = gc.CoverRequests()
        self.assertIsNotNone(requests.add(game(SHA_B, 'Second'), 'b.sms', 'row2'))
        self.assertIsNotNone(requests.add(game(SHA_A, 'First'), 'a.sms', 'row1'))
        first = requests.entries[('sms', SHA_A)]
        self.assertIs(requests.add(game(SHA_A, 'First'), 'a.sms', 'row1'), first)     # still open: the same row
        self.assertIsNotNone(requests.add(game(SHA_A, 'Same dump, other console', 'gg'), 'a.gg'))
        self.assertEqual([request.game.title for request in requests.open()], ['Second', 'First', 'Same dump, other console'])

    def test_closing_skips_the_waiting_games_and_the_rest_of_the_batch_but_keeps_the_images_given(self):
        requests = gc.CoverRequests()
        requests.add(game(SHA_A), 'a.sms')
        requests.add(game(SHA_B), 'b.sms')
        requests.give(('sms', SHA_A), b'image')
        requests.close()
        self.assertEqual(requests.entries[('sms', SHA_B)].state, 'skipped')
        self.assertEqual(requests.entries[('sms', SHA_A)].state, 'ready')
        self.assertIsNone(requests.add(game('c' * 64), 'c.sms'))      # a later game of the same batch is not asked for
        requests.new_batch()                                            # the next batch asks again
        self.assertEqual(list(requests.entries), [('sms', SHA_A)])
        self.assertIsNotNone(requests.add(game('c' * 64), 'c.sms'))

    def test_ready_images_are_taken_once_and_their_outcome_settles_the_row(self):
        requests = gc.CoverRequests()
        requests.add(game(SHA_A), 'a.sms')
        requests.add(game(SHA_B), 'b.sms')
        requests.give(('sms', SHA_A), b'image')
        taken = requests.take_ready()
        self.assertEqual([request.key for request in taken], [('sms', SHA_A)])
        self.assertEqual(requests.take_ready(), [])
        self.assertIsNone(requests.give(('sms', SHA_A), b'other'))     # being applied: not replaced under it
        self.assertTrue(requests.pending())
        self.assertIsNone(requests.finished(('sms', SHA_B), True))     # never asked to apply
        self.assertEqual(requests.finished(('sms', SHA_A), True).state, 'applied')
        self.assertFalse(requests.pending())
        requests.give(('sms', SHA_B), b'image')
        requests.take_ready()
        failed = requests.finished(('sms', SHA_B), False, 'compiler stopped')
        self.assertEqual((failed.state, failed.message), ('failed', 'compiler stopped'))
        self.assertEqual(requests.give(('sms', SHA_B), b'again').state, 'ready')   # a failed row can be given again

    def test_a_drop_goes_to_the_row_under_the_pointer_else_to_the_only_game_waiting(self):
        requests = gc.CoverRequests()
        requests.add(game(SHA_A), 'a.sms')
        self.assertEqual(gc.target_request(requests, []).key, ('sms', SHA_A))
        requests.add(game(SHA_B), 'b.sms')
        self.assertIsNone(gc.target_request(requests, []))
        self.assertEqual(gc.target_request(requests, [('sms', SHA_B)]).key, ('sms', SHA_B))
        self.assertIsNone(gc.target_request(requests, [('sms', 'f' * 64)]))


class ChooseBoxArt(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        patcher = patch('retrorecomp.game_details.data_directory', return_value=self.folder / 'datas')
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_closing_forgets_the_rows_opened_to_choose_and_never_blocks_the_batch_window(self):
        requests = gc.CoverRequests()
        requests.add(Mock(system='sms', title='Queued'), 'q.sms', 'row1', kind='queue')
        requests.add(game(SHA_B), 'b.sms', kind='card')
        requests.close()
        self.assertEqual(requests.entries, {})
        self.assertFalse(requests.declined)
        self.assertIsNotNone(requests.add(game(SHA_A), 'a.sms'))


class ApplyFrontEndCovers(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        patcher = patch('retrorecomp.game_details.data_directory', return_value=self.folder / 'datas')
        patcher.start()
        self.addCleanup(patcher.stop)
        self.window = Window()

    def test_the_plan_counts_who_changes_and_who_is_left_and_asks_first(self):
        from retrorecomp.game_details import Cards
        from retrorecomp.live_queue import Entry
        found, plain, busy = Game('a.exe', 'sms', SHA_A, 'Found'), Game('b.exe', 'sms', SHA_B, 'Plain'),             Game('c.exe', 'sms', 'c' * 64, 'Busy')
        image = png(self.folder / 'found.png').read_bytes()
        Cards().set_cover(found, image, override=True)
        Cards().set_cover(busy, image, override=True)
        line = Mock()
        line.condition = __import__('threading').Condition()
        line.rows, line.tasks = [Entry('row', 'sms', [('id', 'sms', 'c' * 64)])], []
        self.window.line = line
        plan = self.window.cover_apply_plan([found, plain, busy])
        self.assertEqual(([g.title for g, _ in plan['ready']], [g.title for g in plan['without']],
                          [g.title for g in plan['busy']]), (['Found'], ['Plain'], ['Busy']))
        asked = []
        self.window.apply_front_end_covers([found, plain, busy], lambda text, go: asked.append((text, go)))
        (text, go), = asked
        self.assertEqual(text, 'cover_apply_question')
        self.window.start_cover_apply.assert_not_called()       # only once the player says yes
        go()
        self.window.start_cover_apply.assert_called_once()
        # Nothing to change: the sentence alone, no Yes.
        asked.clear()
        self.window.apply_front_end_covers([plain], lambda text, go: asked.append((text, go)))
        self.assertIsNone(asked[0][1])

if __name__ == '__main__':
    unittest.main()
