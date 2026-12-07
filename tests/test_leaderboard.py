"""The leaderboard « Marches » (Arthur's pick, 20 Nov 2026): the player's row pinned at the foot while out of view, and how far
the next place is (none, first, behind); the podium's real portraits and the rows without any (Arthur, 21 Nov 2026).
Made-up rows and pictures; a withdrawn window, nothing shown, no network (the opener is a stand-in)."""
import io
import os
import tempfile
import tkinter as tk
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

from retrorecomp import online, online_board
from retrorecomp.gui import Application
from retrorecomp.gui_leaderboard import board_messages, next_place, podium_paths
from tests.tk_cleanup import release_tk
from tools.gui_patching import keep_windows_invisible
keep_windows_invisible()      # this module maps real windows: transparent, Arthur works at this PC


def rows(*totals):
    return [({'rank': index, 'pseudonym': f'P{index}', 'total': total, 'games': 3, 'avatar': f'/avatars/p{index}.webp'},
             {'gold': 1}) for index, total in enumerate(totals, 1)]


def picture(colour=(40, 160, 220)):
    """A small made-up portrait, as PNG bytes."""
    from PIL import Image
    buffer = io.BytesIO()
    Image.new('RGB', (64, 64), colour).save(buffer, 'PNG')
    return buffer.getvalue()


class Response:
    """A stand-in for the opener's answer."""
    def __init__(self, body, kind='image/webp'):
        self.body, self.kind = body, kind
        self.headers = self

    def get_content_type(self):
        return self.kind

    def read(self, limit):
        return self.body[:limit]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class BoardPortraits(unittest.TestCase):
    """online.board_portrait: a board entry's public portrait, downloaded once into datas/ under its public file name."""

    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        for patcher in (patch.dict(os.environ, {'RETRO_RECOMP_SERVICE': 'https://retro-recomp.com'}),
                        patch('retrorecomp.online._account_path', return_value=self.folder / 'account.json'),
                        patch('retrorecomp.online_account._account_path', return_value=self.folder / 'account.json'),
                        patch('retrorecomp.online_board._account_path', return_value=self.folder / 'account.json')):
            patcher.start()
            self.addCleanup(patcher.stop)

    def opener(self, *answers):
        opened = patch.object(online._OPENER, 'open', side_effect=list(answers))
        self.addCleanup(opened.stop)
        return opened.start()

    def test_only_a_file_of_the_site_s_avatars_is_fetched(self):
        opened = self.opener()
        for value in (None, '', 42, '/shop/frame.webp', '/avatars/', '/avatars/a/b.webp', '/avatars/../account.json',
                      'https://elsewhere.example/avatars/a.webp', '//elsewhere.example/avatars/a.webp'):
            self.assertIsNone(online.board_portrait(value), value)
        opened.assert_not_called()

    def test_a_portrait_is_downloaded_once_with_a_small_timeout_then_read_from_datas(self):
        body = picture()
        opened = self.opener(Response(body))
        self.assertIsNone(online.board_portrait('/avatars/p1.webp', download=False))     # not cached: no request
        opened.assert_not_called()
        self.assertEqual(online.board_portrait('/avatars/p1.webp'), body)
        request = opened.call_args.args[0]
        self.assertEqual(request.full_url, 'https://retro-recomp.com/avatars/p1.webp')
        self.assertNotIn('Authorization', request.headers)                               # a public file
        self.assertEqual(opened.call_args.kwargs['timeout'], online.BOARD_PORTRAIT_TIMEOUT)
        self.assertLessEqual(online.BOARD_PORTRAIT_TIMEOUT, 10)
        self.assertEqual((self.folder / 'board-portrait-p1.webp').read_bytes(), body)
        self.assertEqual(online.board_portrait('/avatars/p1.webp', download=False), body)
        self.assertEqual(online.board_portrait('https://retro-recomp.com/avatars/p1.webp'), body)
        self.assertEqual(opened.call_count, 1)
        self.assertEqual(sorted(p.name for p in self.folder.iterdir()), ['board-portrait-p1.webp'])

    def test_a_failure_or_something_else_than_a_picture_gives_none_and_writes_nothing(self):
        self.opener(Response(b'<html>', 'text/html'), Response(b''),
                    urllib.error.HTTPError('u', 404, 'gone', {}, io.BytesIO()), OSError('offline'),
                    Response(b'x' * (online.BOARD_PORTRAIT_LIMIT + 1)))
        for _ in range(5):
            self.assertIsNone(online.board_portrait('/avatars/p1.webp'))
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_only_the_most_recently_used_portraits_are_kept(self):
        self.opener(*[Response(picture()) for _ in range(online.BOARD_PORTRAIT_KEEP + 3)])
        for index in range(online.BOARD_PORTRAIT_KEEP + 3):
            online.board_portrait(f'/avatars/p{index}.webp')
            os.utime(self.folder / f'board-portrait-p{index}.webp', (1_000_000 + index, 1_000_000 + index))
        online._prune_board_portraits()
        kept = sorted(int(p.stem[len('board-portrait-p'):]) for p in self.folder.glob('board-portrait-*'))
        self.assertEqual(kept, list(range(3, online.BOARD_PORTRAIT_KEEP + 3)))


class LoadingTheBoard(unittest.TestCase):
    """board_messages: the board first (with the cached podium portraits), the downloads after, the first three only."""

    def entries(self, count=5):
        return [entry for entry, _ in rows(*range(900, 900 - 100 * count, -100))]

    def run_loader(self, cached=(), downloaded=None, board=None):
        calls = []
        def portrait(path, download=True):
            calls.append((path, download))
            if path in cached:
                return b'cached:' + path.encode()
            return (downloaded or {}).get(path) if download else None
        answer = board if board is not None else {'entries': self.entries()}
        with patch('retrorecomp.online.board', return_value=answer), patch('retrorecomp.online.shop', return_value={}), \
                patch('retrorecomp.online.board_portrait', side_effect=portrait):
            return list(board_messages('all', str)), calls

    def test_only_the_podium_s_three_portraits_are_asked_for(self):
        self.assertEqual(podium_paths(self.entries()), ['/avatars/p1.webp', '/avatars/p2.webp', '/avatars/p3.webp'])
        self.assertEqual(podium_paths([{'avatar': None}, {}, {'avatar': '/avatars/p3.webp'}, {'avatar': '/avatars/x'}]),
                         ['/avatars/p3.webp'])
        _messages, calls = self.run_loader(downloaded={'/avatars/p2.webp': b'two'})
        self.assertEqual({path for path, _ in calls}, {'/avatars/p1.webp', '/avatars/p2.webp', '/avatars/p3.webp'})

    def test_the_board_comes_first_and_the_downloads_after_it(self):
        messages, calls = self.run_loader(cached={'/avatars/p1.webp'}, downloaded={'/avatars/p2.webp': b'two'})
        self.assertEqual([m[0] for m in messages], ['board', 'portraits'])
        self.assertEqual(messages[0][2], {'/avatars/p1.webp': b'cached:/avatars/p1.webp'})
        self.assertEqual(messages[1][1], {'/avatars/p2.webp': b'two'})                 # p3 failed: the fallback stays
        self.assertEqual(calls[:3], [(f'/avatars/p{i}.webp', False) for i in (1, 2, 3)])
        self.assertEqual(calls[3:], [('/avatars/p2.webp', True), ('/avatars/p3.webp', True)])

    def test_all_cached_means_no_download_and_a_board_without_portraits_means_none(self):
        messages, calls = self.run_loader(cached={f'/avatars/p{i}.webp' for i in (1, 2, 3)})
        self.assertEqual([m[0] for m in messages], ['board'])
        self.assertFalse([call for call in calls if call[1]])
        bare = {'entries': [{'rank': 1, 'pseudonym': 'A', 'total': 9}]}               # a site without the field
        messages, calls = self.run_loader(board=bare)
        self.assertEqual((len(messages), messages[0][2], calls), (1, {}, []))

    def test_a_portrait_that_raises_is_only_a_missing_one(self):
        with patch('retrorecomp.online.board', return_value={'entries': self.entries(1)}), \
                patch('retrorecomp.online.shop', return_value={}), \
                patch('retrorecomp.online.board_portrait', side_effect=RuntimeError('broken')):
            messages = list(board_messages('all', str))
        self.assertEqual([m[0] for m in messages], ['board', 'portraits'])
        self.assertEqual(messages[1][1], {})

    def test_an_unreachable_board_says_so_and_fetches_no_portrait(self):
        with patch('retrorecomp.online.board', side_effect=online.ServiceConnectionError()), \
                patch('retrorecomp.online.board_portrait') as portrait:
            messages = list(board_messages('all', lambda exc: 'offline'))
        self.assertEqual(messages, [('board', (None, 'offline', {}), {})])
        portrait.assert_not_called()


class KeptBoard(unittest.TestCase):
    """The last board shows at once, with its date, while the fresh one loads (2 December 2026: a line that loses packets)."""

    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for item in (patch('retrorecomp.paths.data_directory', return_value=folder),
                     patch.dict(os.environ, {'RETRO_RECOMP_SERVICE': 'http://127.0.0.1:9'})):     # nothing answers there
            self.enterContext(item)

    def fetch(self, period='all', **fields):
        answer = {'entries': [entry for entry, _ in rows(900, 800, 700)], 'you': {'rank': 4, 'total': 12}, **fields}
        with patch.object(online_board, '_call', return_value=(200, answer)), patch.object(online_board.time, 'time', return_value=1764700000.9):
            return online.board(period)

    def test_the_public_part_is_kept_by_period_and_by_service_never_the_players_own(self):
        self.assertIsNone(online.kept_board())
        board = self.fetch()
        self.assertEqual(online.kept_board(), ({'entries': board['entries']}, 1764700000))
        self.assertIsNone(online.kept_board('month'))
        self.fetch('month')
        self.assertIsNotNone(online.kept_board('month'))
        with patch.dict(os.environ, {'RETRO_RECOMP_SERVICE': 'https://elsewhere.example'}):
            self.assertIsNone(online.kept_board())
        online._board_path('all').write_text('{damaged', encoding='utf-8')
        self.assertIsNone(online.kept_board())

    def test_a_preview_or_an_empty_board_is_not_kept(self):
        self.fetch(demo=True)
        self.fetch(entries=[])
        self.assertIsNone(online.kept_board())

    def test_the_kept_board_comes_before_any_request_then_the_fresh_one_or_one_calm_word(self):
        kept = {'entries': self.fetch()['entries']}
        with patch('retrorecomp.online.board', return_value={'entries': []}) as fresh, \
                patch('retrorecomp.online.shop', return_value={}):
            messages = board_messages('all', str)
            self.assertEqual(next(messages), ('kept', (kept, 1764700000, {}), {}))
            fresh.assert_not_called()
            self.assertEqual(next(messages)[0], 'board')
        with patch('retrorecomp.online.board', side_effect=online.ServiceConnectionError()):
            self.assertEqual([message[0] for message in board_messages('all', str)], ['kept', 'stale'])

    def test_the_window_keeps_the_last_board_and_says_its_date(self):
        import threading
        import time
        from retrorecomp.gui_leaderboard import board_date
        from tools.gui_patching import keep_window_data_in, patch_gui
        release_tk(self)
        keep_window_data_in(self, online._account_path().parent)
        self.fetch()
        for name in ('fetch_announcement', 'refresh_player', 'quiet_refresh_collection', 'refresh_first_use', 'enable_drops'):
            self.enterContext(patch.object(Application, name))
        try:
            root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(str(error))
        self.addCleanup(root.destroy)
        with patch_gui('load_preferences', return_value={'language': 'en', 'startup_update_check': False}):
            app = Application(root)
        gate = threading.Event()

        def board(period):
            gate.wait(10)
            raise online.ServiceConnectionError()
        date = board_date(1764700000)
        with patch('retrorecomp.online.board', side_effect=board), patch('retrorecomp.gui_leaderboard.SENDING_AVAILABLE', True):
            app.show_leaderboard()
            window = app.board_window
            self.addCleanup(gate.set)

            def wait(text):
                until = time.monotonic() + 10
                while window.board_note.cget('text') != text and time.monotonic() < until:
                    root.update()
                    time.sleep(0.01)
                self.assertEqual(window.board_note.cget('text'), text)
                self.assertEqual(len(window.board_table.rows), 3)
            wait(f'Board of {date}. Loading the latest one…')
            gate.set()
            wait(f'The latest board could not be loaded: this is the one of {date}.')
        window.destroy()


class PodiumFrames(unittest.TestCase):
    """The frames the first three equip (1.9.1): asked with the portraits (cached first, downloaded after, the portraits'
    short timeout), for the first three only, and only when the catalog can draw them."""

    CATALOG = {'frame_gold': {'id': 'frame_gold', 'slot': 'frame', 'data': {'image': '/media/frames/frame_gold.webp',
                                                                          'hole': 0.646}},
               'frame_bad': {'id': 'frame_bad', 'slot': 'frame', 'data': {'image': '/media/frames/bad.webp', 'hole': 7}},
               'hover_spin': {'id': 'hover_spin', 'slot': 'hover', 'data': {'effect': 'spin'}}}

    def entries(self):
        worn = ({'frame': 'frame_gold', 'hover': 'hover_spin'}, {'frame': 'frame_bad'}, {}, {'frame': 'frame_gold'})
        return [{'rank': i, 'pseudonym': f'P{i}', 'avatar': None, 'equipped': w} for i, w in enumerate(worn, 1)]

    def test_only_a_drawable_frame_of_the_first_three_is_asked_for_cached_first_then_downloaded(self):
        from retrorecomp.gui_leaderboard import FRAME_KEY, podium_frames
        self.assertEqual(list(podium_frames(self.entries(), self.CATALOG)), [FRAME_KEY + 'frame_gold'])
        self.assertEqual(podium_frames(self.entries(), {}), {})                  # no catalog: no frame
        calls = []

        def frame_picture(item, download=True, timeout=20):
            calls.append((item['id'], download, timeout))
            return b'frame' if download else None
        with patch('retrorecomp.online.board', return_value={'entries': self.entries()}), \
                patch('retrorecomp.online.shop', return_value=self.CATALOG), \
                patch('retrorecomp.online.board_portrait') as portrait, \
                patch('retrorecomp.online.frame_picture', side_effect=frame_picture):
            messages = list(board_messages('all', str))
        portrait.assert_not_called()                                             # nobody names a portrait
        self.assertEqual([m[0] for m in messages], ['board', 'portraits'])
        self.assertEqual(messages[0][2], {})
        self.assertEqual(messages[1][1], {FRAME_KEY + 'frame_gold': b'frame'})
        self.assertEqual(calls, [('frame_gold', False, online.BOARD_PORTRAIT_TIMEOUT),
                                 ('frame_gold', True, online.BOARD_PORTRAIT_TIMEOUT)])

    def test_a_frame_that_raises_is_only_a_missing_one(self):
        with patch('retrorecomp.online.board', return_value={'entries': self.entries()}), \
                patch('retrorecomp.online.shop', return_value=self.CATALOG), \
                patch('retrorecomp.online.frame_picture', side_effect=RuntimeError('broken')):
            messages = list(board_messages('all', str))
        self.assertEqual(messages[1], ('portraits', {}))


class NextPlace(unittest.TestCase):
    def test_a_player_not_in_the_rows_gets_nothing(self):
        self.assertIsNone(next_place(rows(900, 800), 'Someone'))
        self.assertIsNone(next_place(rows(900, 800), None))

    def test_the_first_player_leads(self):
        self.assertEqual(next_place(rows(900, 800), 'P1')['state'], 'first')

    def test_a_player_in_the_middle_is_told_the_points_to_pass_the_one_above(self):
        place = next_place(rows(900, 800, 700), 'P2')
        self.assertEqual((place['state'], place['gap'], place['above']['pseudonym']), ('behind', 101, 'P1'))
        self.assertAlmostEqual(place['share'], (800 - 700) / (900 - 700))

    def test_the_last_one_measures_from_zero(self):
        place = next_place(rows(900, 300), 'P2')
        self.assertEqual(place['gap'], 601)
        self.assertAlmostEqual(place['share'], 300 / 900)


class OnACanvas(unittest.TestCase):
    """A withdrawn root, a canvas and an Application without its window."""

    def setUp(self):
        release_tk(self)
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest('no display')
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.canvas = tk.Canvas(self.root, width=760, height=80)
        self.app = Application.__new__(Application)
        self.app.language, self.app.ui_font = 'fr', 'TkDefaultFont'

    def texts(self, tag):
        return [self.canvas.itemcget(item, 'text') for item in self.canvas.find_withtag(tag)
                if self.canvas.type(item) == 'text']


class PinnedFoot(OnACanvas):
    def test_out_of_view_the_player_s_row_is_pinned_with_the_way_to_the_next_place(self):
        board = rows(900, 800, 700)
        place = self.app.draw_board_pinned(self.canvas, board, 760, 'P3', {}, visible=False)
        self.assertEqual(place['state'], 'behind')
        self.assertIn('P3', ''.join(self.texts('pinned_row')))
        self.assertEqual(self.texts('next_place_text'),
                         [self.app.tr('leaderboard_next', points=self.app.count_text(101), name='P2', rank=2)])
        self.assertIn('101', self.texts('next_place_text')[0])

    def test_in_view_only_the_way_to_the_next_place_is_shown(self):
        self.app.draw_board_pinned(self.canvas, rows(900, 800), 760, 'P2', {}, visible=True)
        self.assertFalse(self.canvas.find_withtag('pinned_row'))
        self.assertTrue(self.texts('next_place_text'))

    def test_the_first_player_is_told_they_lead(self):
        self.app.draw_board_pinned(self.canvas, rows(900, 800), 760, 'P1', {}, visible=False)
        self.assertEqual(self.texts('next_place_text'), [self.app.tr('leaderboard_first')])

    def test_a_player_outside_the_rows_gets_no_foot(self):
        self.assertIsNone(self.app.draw_board_pinned(self.canvas, rows(900, 800), 760, 'Someone', {}, visible=False))
        self.assertFalse(self.canvas.find_all())

    def test_the_player_s_own_row_is_gold_rimmed_in_the_list(self):
        self.app.draw_board_rows(self.canvas, rows(900, 800, 700), 760, 'P2', {})
        outlines = {self.canvas.itemcget(item, 'outline') for item in self.canvas.find_all()
                    if self.canvas.type(item) == 'polygon'}
        self.assertIn('#d4a737', outlines)


class RowsWithoutPortraits(OnACanvas):
    """The ranking rows and the pinned row: the rank chip, then the name; no avatar circle, letter or picture."""

    def test_a_row_has_no_avatar_circle_letter_or_picture(self):
        self.app.draw_board_rows(self.canvas, rows(900, 800, 700, 600), 760, 'P2', {})
        kinds = {self.canvas.type(item) for item in self.canvas.find_all()}
        self.assertNotIn('oval', kinds)
        self.assertNotIn('image', kinds)                     # no gem pictures given here: none at all
        self.assertFalse([text for text in self.texts('all') if len(text) == 1 and text.isalpha()])

    def test_the_name_starts_under_the_column_caption(self):
        self.app.draw_board_rows(self.canvas, rows(900), 760, None, {})
        name = self.canvas.find_withtag('board_name')[0]
        k = self.app.board_scale(self.canvas)                  # the board's own scaling (1.0 on Windows; Tk 9 on Linux may differ)
        columns = self.app.board_columns(760, k)
        self.assertEqual(self.canvas.coords(name)[0], columns['player'][0] + round(10 * k))
        chip_right = columns['rank'][0] + round(8 * k) + round(34 * k)
        self.assertGreaterEqual(self.canvas.coords(name)[0] - chip_right, 12)       # a clear step after the chip

    def test_the_pinned_row_has_no_avatar_either_and_its_bar_lines_up_with_the_names(self):
        self.app.draw_board_pinned(self.canvas, rows(900, 800, 700), 760, 'P3', {}, visible=False)
        self.assertNotIn('oval', {self.canvas.type(item) for item in self.canvas.find_withtag('pinned_row')})
        bar = min(self.canvas.bbox(item)[0] for item in self.canvas.find_withtag('next_place')
                  if self.canvas.type(item) == 'polygon')
        self.assertLessEqual(abs(bar - (self.app.board_columns(760)['player'][0] + 10)), 2)


class PodiumPortrait(OnACanvas):
    """The podium's portrait: the player's picture, or the quiet fallback; one picture kept per player, place and size."""

    def test_a_portrait_and_the_fallback_are_drawn_as_pictures(self):
        drawn = self.app.podium_portrait(self.canvas, 100, 40, 20, 1, picture(), key='/avatars/p1.webp')
        fallback = self.app.podium_portrait(self.canvas, 200, 40, 20, 2, None, key='/avatars/p2.webp')
        self.assertEqual({self.canvas.type(drawn), self.canvas.type(fallback)}, {'image'})
        self.assertEqual(self.canvas.find_withtag('podium_portrait'), (drawn, fallback))
        self.assertEqual(len(self.canvas._portraits), 2)

    def test_the_animation_s_redraws_reuse_the_picture(self):
        raw = picture()
        first = self.app.podium_portrait(self.canvas, 100, 40, 20, 1, raw, key='/avatars/p1.webp')
        again = self.app.podium_portrait(self.canvas, 100, 30, 20, 1, raw, key='/avatars/p1.webp')
        self.assertEqual(self.canvas.itemcget(first, 'image'), self.canvas.itemcget(again, 'image'))
        self.assertEqual(len(self.canvas._portraits), 1)

    def test_an_unreadable_portrait_falls_back_quietly(self):
        from retrorecomp.gui_drawing import _podium_picture
        broken = _podium_picture(b'not a picture', 40, '#d4a737', '#333333', '#777777')
        fallback = _podium_picture(None, 40, '#d4a737', '#333333', '#777777')
        self.assertEqual(broken.size, (40, 40))
        self.assertEqual(broken.tobytes(), fallback.tobytes())
        real = _podium_picture(picture((200, 30, 30)), 40, '#d4a737', '#333333', '#777777')
        self.assertEqual(real.getpixel((20, 20))[:3], (200, 30, 30))               # the player's own picture
        self.assertEqual(real.getpixel((0, 0))[3], 0)                              # round: the corners are clear

    def test_a_player_the_site_names_no_portrait_for_gets_the_silhouette_never_a_local_drawing(self):
        import retrorecomp.gui_drawing as drawing
        self.assertFalse(hasattr(drawing, 'site_pattern'))          # Arthur, 21 Nov: always fetched from the site
        nothing = self.app.podium_portrait(self.canvas, 100, 40, 35, 1, None, key=None)
        waiting = self.app.podium_portrait(self.canvas, 200, 40, 35, 1, None, key='/avatars/g-0badf00d.png')
        self.assertEqual(self.canvas.itemcget(nothing, 'image'), self.canvas.itemcget(waiting, 'image'))

    def test_the_podium_portraits_are_clearly_larger_than_the_old_letter_circle(self):
        from retrorecomp.gui_leaderboard import PODIUM_PORTRAIT
        self.assertGreaterEqual(min(PODIUM_PORTRAIT.values()), 30)                 # the letter circle was 20
        self.assertGreater(PODIUM_PORTRAIT[1], PODIUM_PORTRAIT[2])                 # the first larger, as on the site
        self.assertEqual(PODIUM_PORTRAIT[2], PODIUM_PORTRAIT[3])
        item = self.app.podium_portrait(self.canvas, 100, 40, PODIUM_PORTRAIT[1], 1, picture(), key='/avatars/p1.webp')
        x0, y0, x1, y1 = self.canvas.bbox(item)
        self.assertEqual((x1 - x0, y1 - y0), (2 * PODIUM_PORTRAIT[1],) * 2)


class FramedAndAnimated(OnACanvas):
    """A podium portrait in its equipped frame (the site's rule: a box FRAMED_BOX times the portrait, the portrait at
    hole x box x 1.04, no medal ring) and the pictures of the portrait animations (shine, spin)."""

    def frame(self, hole=0.6):
        from PIL import Image
        buffer = io.BytesIO()
        Image.new('RGBA', (256, 256), (240, 60, 200, 255)).save(buffer, 'PNG')
        return buffer.getvalue(), hole, 'frame_neon'

    def test_a_framed_portrait_fills_the_frame_s_box_and_is_kept_apart_from_the_unframed_one(self):
        from retrorecomp.gui_leaderboard import FRAMED_BOX
        raw = picture((200, 30, 30))
        plain = self.app.podium_portrait(self.canvas, 100, 60, 30, 2, raw, key='/avatars/p2.webp')
        framed = self.app.podium_portrait(self.canvas, 300, 60, 30, 2, raw, key='/avatars/p2.webp', frame=self.frame())
        x0, y0, x1, y1 = self.canvas.bbox(framed)
        self.assertLessEqual(abs((x1 - x0) - 2 * round(30 * FRAMED_BOX)), 2)
        self.assertNotEqual(self.canvas.itemcget(plain, 'image'), self.canvas.itemcget(framed, 'image'))
        self.assertEqual(len(self.canvas._portraits), 2)

    def test_the_frame_replaces_the_medal_ring_and_an_unusable_frame_gives_the_ring_back(self):
        from retrorecomp.gui_drawing import _podium_picture
        raw = picture((200, 30, 30))
        framed = _podium_picture(raw, 50, '#d4a737', '#333333', '#777777', frame=self.frame()[:2])
        self.assertGreater(framed.width, 50)
        self.assertEqual(framed.getpixel((2, framed.height // 2))[:3], (240, 60, 200))   # the frame, outside the face
        self.assertEqual(framed.getpixel((framed.width // 2, framed.height // 2))[:3], (200, 30, 30))
        broken = _podium_picture(raw, 50, '#d4a737', '#333333', '#777777', frame=(b'not a picture', 0.6))
        ringed = _podium_picture(raw, 50, '#d4a737', '#333333', '#777777')
        self.assertEqual(broken.tobytes(), ringed.tobytes())

    def test_shine_sweeps_across_the_portrait_and_spin_turns_a_ring_outside_it(self):
        from retrorecomp.gui_drawing import HOVER_EFFECTS, hover_effect_picture
        self.assertEqual(set(HOVER_EFFECTS), {'shine', 'spin'})                  # the site's two effects
        self.assertIsNone(hover_effect_picture('glow', 60, 0))
        count = HOVER_EFFECTS['shine'][1]
        shines = [hover_effect_picture('shine', 60, index) for index in range(count)]
        self.assertEqual({shine.size for shine in shines}, {(60, 60)})
        lit = [max(range(60), key=lambda x: shine.getpixel((x, 30))[3]) for shine in shines[3:count - 3]]
        self.assertEqual(lit, sorted(lit))                                       # the band moves left to right
        self.assertGreater(len(set(lit)), 3)
        self.assertEqual(shines[5].getpixel((0, 0))[3], 0)                       # round: nothing outside the face
        spins = [hover_effect_picture('spin', 60, index) for index in (0, 6)]
        self.assertEqual(spins[0].size, (68, 68))
        self.assertEqual(spins[0].getpixel((34, 34))[3], 0)                      # a ring: the portrait shows through
        self.assertNotEqual(spins[0].tobytes(), spins[1].tobytes())              # turned


class PortraitFields(unittest.TestCase):
    """Where an entry names its portrait on the site: the upload, else the site's generated one (`avatar_generated`)."""

    def test_the_upload_first_then_the_site_s_generated_portrait_then_none(self):
        from retrorecomp.gui_leaderboard import portrait_path
        self.assertEqual(portrait_path({'avatar': '/avatars/up.webp', 'avatar_generated': '/avatars/g-1.png'}),
                         '/avatars/up.webp')
        self.assertEqual(portrait_path({'avatar': None, 'avatar_generated': '/avatars/g-1.png'}), '/avatars/g-1.png')
        for entry in ({}, {'avatar': None}, {'avatar': '', 'avatar_generated': None}, {'avatar_generated': 7}):
            self.assertIsNone(portrait_path(entry), entry)

    def test_the_podium_downloads_a_generated_portrait_like_an_upload(self):
        entries = [{'avatar': None, 'avatar_generated': '/avatars/g-1.png'}, {'avatar': '/avatars/two.webp'},
                   {'avatar': None}, {'avatar': None, 'avatar_generated': '/avatars/g-4.png'}]
        self.assertEqual(podium_paths(entries), ['/avatars/g-1.png', '/avatars/two.webp'])     # third: none; fourth: a row

    def test_online_accepts_the_proposed_generated_file_like_an_upload(self):
        with patch.dict(os.environ, {'RETRO_RECOMP_SERVICE': 'https://retro-recomp.com'}):
            folder = Path(tempfile.mkdtemp())
            with patch('retrorecomp.online._account_path', return_value=folder / 'account.json'):
                found = online._board_portrait_path('/avatars/g-0badf00d.png')
        self.assertEqual(found[0], 'https://retro-recomp.com/avatars/g-0badf00d.png')
        self.assertEqual(found[1].name, 'board-portrait-g-0badf00d.png')


class RulesPanel(unittest.TestCase):
    """« The rules » (Tooltip.toggle): a click opens and keeps them, a second click, a click elsewhere or Esc closes them;
    opened by hovering, leaving the link closes them; never two panels at once (the bug of 21 Nov 2026). The panel's
    window is a stand-in: nothing is shown."""

    def setUp(self):
        release_tk(self)
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest('no display')
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.link = tk.Label(self.root, text='The rules')
        self.link.winfo_ismapped = lambda: True                  # withdrawn: never mapped; the hint asks
        self.other = tk.Label(self.root, text='elsewhere')
        from retrorecomp import tooltips
        self.windows = []
        def window(*args, **kwargs):
            from unittest.mock import MagicMock
            made = MagicMock()
            made.winfo_reqwidth.return_value = made.winfo_reqheight.return_value = 100
            made.winfo_screenwidth.return_value, made.winfo_screenheight.return_value = 1920, 1080
            made.destroy.side_effect = lambda: self.windows.remove(made)
            self.windows.append(made)
            return made
        for patcher in (patch.object(tooltips.tk, 'Toplevel', side_effect=window),
                        patch.object(tooltips.tk, 'Label'), patch.object(tooltips.ttk, 'Style'),
                        patch.object(tooltips.Tooltip, 'active', set())):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.hint = tooltips.Tooltip(self.link, lambda: 'The rules, in full')
        self.Tooltip = tooltips.Tooltip

    def test_a_click_opens_and_keeps_them_and_a_second_click_closes_them(self):
        self.hint.toggle()
        self.assertEqual(len(self.windows), 1)
        self.hint.leave()                                         # leaving the link: they stay
        self.hint.schedule()                                      # back over it: still the same one
        self.assertEqual(len(self.windows), 1)
        self.hint.toggle()
        self.assertEqual(self.windows, [])

    def test_a_click_elsewhere_or_esc_closes_them(self):
        self.hint.toggle()
        self.Tooltip.click_away(SimpleEvent(self.link))          # the link's own click toggles, not this
        self.assertEqual(len(self.windows), 1)
        self.Tooltip.click_away(SimpleEvent(self.other))
        self.assertEqual(self.windows, [])
        self.hint.toggle()
        self.assertTrue(self.Tooltip.close_shown())             # Esc: the rules close...
        self.assertEqual(self.windows, [])
        self.assertFalse(self.Tooltip.close_shown())            # ...and the next Esc closes the window

    def test_opened_by_hovering_leaving_closes_them_and_a_click_does_not_add_a_second_panel(self):
        self.hint.show()                                          # the hover's timer ran
        self.assertEqual(len(self.windows), 1)
        self.hint.toggle()                                        # a click on shown rules closes them
        self.assertEqual(self.windows, [])
        self.hint.show()
        self.hint.show()                                          # a second show replaces the first
        self.assertEqual(len(self.windows), 1)
        self.hint.leave()
        self.assertEqual(self.windows, [])

    def test_on_a_second_monitor_the_panel_stays_beside_its_link(self):
        from retrorecomp import dialogs
        for area, root_x, expected_x in (((1920, 0, 3840, 1040), 2500, 2512),     # a monitor on the right
                                         ((-1920, 0, 0, 1040), -1500, -1488),     # one on the left
                                         ((1920, 0, 3840, 1040), 3800, 3840 - 100 - 8)):   # its right edge
            with patch.object(dialogs, '_monitor_work_area', return_value=area), \
                    patch.object(self.link, 'winfo_rootx', return_value=root_x), \
                    patch.object(self.link, 'winfo_rooty', return_value=300):
                self.hint.show()
            geometry = self.windows[-1].geometry.call_args.args[0].split('x', 1)[-1].split('+', 1)[-1]   # the size comes with the place
            geometry = '+' + geometry
            self.assertEqual(geometry, f'+{expected_x}+{300 + self.link.winfo_height() + 6}', area)
            self.hint.hide()

    def test_the_link_and_the_board_window_are_wired_to_it(self):
        self.assertIn('click_away', self.root.bind('<ButtonPress>'))
        self.assertIn('leave', self.link.bind('<Leave>'))
        source = Path(__file__).resolve().parents[1].joinpath('retrorecomp', 'gui_leaderboard.py').read_text(encoding='utf-8')
        self.assertIn("rules.bind('<Button-1>', rules_hint.toggle)", source)
        self.assertIn("Tooltip.close_shown() else window.destroy()", source)


class SimpleEvent:
    def __init__(self, widget):
        self.widget = widget



class UnsharedNumbers(OnACanvas):
    """Arthur, 7 December 2026: a player who does not share their numbers (the service sends numbers = false and 0 games) shows
    « – » in the Games column, with a « Not shared » hint; a sharer's real 0 stays 0."""

    def test_a_dash_for_an_unshared_player_and_a_zero_for_a_sharer(self):
        board = rows(900, 800)
        board[0][0].update(games=0, numbers=True)          # shares, converted nothing yet
        board[1][0].update(games=0, numbers=False)         # does not share: the service forced 0
        self.app.draw_board_rows(self.canvas, board, 760, 'P1', {})
        dashes = self.texts('board_unshared')
        self.assertEqual(dashes, ['–'])
        texts = [self.canvas.itemcget(item, 'text') for item in self.canvas.find_all() if self.canvas.type(item) == 'text']
        self.assertEqual(texts.count('–'), 1)
        self.assertIn(self.app.count_text(0), texts)                       # the sharer's 0
        hint = self.canvas.tag_bind('board_unshared', '<Enter>')
        self.assertTrue(hint)                                              # the hint
        self.assertEqual(self.app.tr('board_not_shared'), 'Non partagé')
        self.app.draw_board_rows(self.canvas, board, 760, 'P1', {})        # drawn again: one hint, not two
        self.assertEqual(self.canvas.tag_bind('board_unshared', '<Enter>'), hint)


    def test_the_hint_shows_under_the_hovered_row_of_a_scrolled_board(self):
        board = rows(*range(990, 890, -10))                 # ten rows, two non-sharers far apart
        for index in (1, 8):
            board[index][0].update(games=0, numbers=False)
        self.canvas.configure(height=120)
        self.canvas.pack()
        self.root.update()
        self.app.draw_board_rows(self.canvas, board, 760, 'P1', {})
        self.canvas.yview_moveto(0.5)                        # scrolled: the second non-sharer in view
        self.root.update()
        dashes = [item for item in self.canvas.find_withtag('board_unshared') if self.canvas.type(item) == 'text']
        self.assertEqual(len(dashes), 2)
        tip, real = self.canvas._unshared_hint, self.canvas.find_withtag
        with patch.object(self.canvas, 'find_withtag', side_effect=lambda tag: (dashes[1],) if tag == 'current' else real(tag)):
            left, top, height = tip.anchor()
        box = self.canvas.bbox(dashes[1])
        self.assertEqual(top, round(self.canvas.winfo_rooty() + box[1] - self.canvas.canvasy(0)))   # that row, where it shows
        self.assertLess(height, 30)                                                                    # one row, not the union


if __name__ == '__main__':
    unittest.main()
