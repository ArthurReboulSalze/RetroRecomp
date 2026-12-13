"""The leaderboard « Marches » (Arthur's pick, 20 Nov 2026): the player's row pinned at the foot while out of view, and how far
the next place is (none, first, behind); the podium's real portraits and the rows without any (Arthur, 21 Nov 2026).
Made-up rows and pictures; a withdrawn window, nothing shown, no network (the opener is a stand-in)."""
import io
import os
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

from retrorecomp import online, online_board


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


class PortraitFields(unittest.TestCase):
    """Where an entry names its portrait on the site: the upload, else the site's generated one (`avatar_generated`)."""


    def test_online_accepts_the_proposed_generated_file_like_an_upload(self):
        with patch.dict(os.environ, {'RETRO_RECOMP_SERVICE': 'https://retro-recomp.com'}):
            folder = Path(tempfile.mkdtemp())
            with patch('retrorecomp.online._account_path', return_value=folder / 'account.json'):
                found = online._board_portrait_path('/avatars/g-0badf00d.png')
        self.assertEqual(found[0], 'https://retro-recomp.com/avatars/g-0badf00d.png')
        self.assertEqual(found[1].name, 'board-portrait-g-0badf00d.png')


class FrameFit(unittest.TestCase):
    def test_a_frame_is_placed_by_its_fit_kept_within_the_disc(self):
        from retrorecomp.board_data import frame_fit
        self.assertEqual(frame_fit({'hole': 0.7}), {'hole': 0.7})
        self.assertEqual(frame_fit({'hole': 0.7, 'fit': [0.68, 0.01, -0.02], 'disc': 0.66}), {'hole': 0.7, 'fit': [0.66, 0.01, -0.02]})
        for bad in ([0.1, 0, 0], [0.6, 0.9, 0], [0.6, 0], 'x', [True, 0, 0]):
            self.assertEqual(frame_fit({'hole': 0.7, 'fit': bad}), {'hole': 0.7}, bad)

    def test_a_shift_comes_from_the_shop_portrait_the_address_names(self):
        from retrorecomp.board_data import portrait_shift
        catalog = {'cat': {'slot': 'portrait', 'data': {'shift': [0.05, -0.1]}}, 'far': {'data': {'shift': [0.4, 0]}}}
        self.assertEqual(portrait_shift(catalog, '/avatars/p-cat.webp'), [0.05, -0.1])
        self.assertEqual(portrait_shift(catalog, '/avatars/p-cat.webp?v=3'), [0.05, -0.1])
        for url in ('/avatars/p-far.webp', '/avatars/p-none.webp', '/avatars/own-cat.webp', None):
            self.assertIsNone(portrait_shift(catalog, url), url)


class Loading(unittest.TestCase):
    """What the loader gives, in order (board_data.board_messages): the board never waits for a picture, nor fails for one."""

    def messages(self, *, kept=None, board=None, held=(), failing=()):
        from retrorecomp import board_data
        self.asked = []

        def portrait(path, download=True, **_):
            self.asked.append((path, download))
            if path in failing:
                raise OSError('broken')
            return b'png' if download or path in held else None
        with patch.object(online, 'kept_board', return_value=kept), patch.object(online, 'cached_shop', return_value={}), \
                patch.object(online, 'shop', return_value={}), patch.object(online, 'board_portrait', side_effect=portrait), \
                patch.object(online, 'board', side_effect=board if isinstance(board, Exception) else None, return_value=board):
            return list(board_data.board_messages('all', lambda error: 'no connection'))

    def entries(self, count=5):
        return {'entries': [entry for entry, _gems in rows(*range(900, 900 - count, -1))]}

    def test_the_board_comes_first_and_only_the_podium_s_missing_portraits_are_downloaded_after_it(self):
        board = self.entries()
        (kind, (answer, error, _shop), pictures), (after, found) = self.messages(board=board, held=('/avatars/p1.webp',))
        self.assertEqual((kind, answer, error, list(pictures)), ('board', board, None, ['/avatars/p1.webp']))
        self.assertEqual((after, sorted(found)), ('portraits', ['/avatars/p2.webp', '/avatars/p3.webp']))
        self.assertEqual({path for path, _download in self.asked}, {f'/avatars/p{index}.webp' for index in (1, 2, 3)})
        self.assertEqual(len(self.messages(board=board, held=tuple(f'/avatars/p{index}.webp' for index in (1, 2, 3)))), 1)

    def test_a_portrait_that_raises_is_only_a_missing_one(self):
        board, pictures = self.messages(board=self.entries(), failing=('/avatars/p2.webp',))
        self.assertEqual(board[0], 'board')
        self.assertEqual(sorted(pictures[1]), ['/avatars/p1.webp', '/avatars/p3.webp'])

    def test_an_unreachable_board_is_said_once_and_the_kept_one_stays_with_its_date(self):
        down = online.ServiceConnectionError('offline')
        self.assertEqual(self.messages(board=down), [('board', (None, 'no connection', {}), {})])
        self.assertEqual(self.asked, [], 'no portrait is asked for')
        kept = (self.entries(), 1_700_000_000)
        first, then = self.messages(kept=kept, board=down)
        self.assertEqual((first[0], first[1][:2], then), ('kept', kept, ('stale', kept[1])))
        self.assertFalse(any(download for _path, download in self.asked), 'what is kept shows without a request')

    def test_a_player_who_hides_their_numbers_shows_none(self):
        from tests.bridge_host import bridge
        board = {'entries': [{'rank': 1, 'pseudonym': 'Ann', 'total': 9, 'games': 0, 'numbers': False}, {'rank': 2, 'pseudonym': 'Bo', 'total': 5}]}
        event = bridge().board_event('board', [(board, None, {}), {}])
        self.assertEqual([entry['shared'] for entry in event['entries']], [False, True])


class SimpleEvent:
    def __init__(self, widget):
        self.widget = widget


if __name__ == '__main__':
    unittest.main()
