"""The complete base's download over a bad line (base_download, 3 December 2026): a host that cuts, that has no Range, whose file
changes between two tries, that refuses; what waits for the next update; what the window says failed. A local server plays the
file's host; the pauses are shortened; a scratch data folder (tests/test_shared_base.BaseHarness)."""
import collections
import hashlib
import random
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import tempfile
from unittest.mock import patch

from retrorecomp import base_download, knowledge_exchange as kx, online, service_link, shared_batch
from retrorecomp.i18n import tr
from retrorecomp.languages import LANGUAGES
from tests.test_shared_base import KEY, BaseHarness, entry, part

SIZE = 3 * 1024 * 1024 + 17
DATA = random.Random(3).randbytes(SIZE)


class Refused(Exception):
    def __init__(self, status):
        super().__init__(status)
        self.status = status


class FileHost:
    """Serves `self.data`; `cuts` is the list of byte positions at which the connection is cut, one a request, None: it goes to
    the end. `ranges` False: no Range. `tag` is the ETag, '' none. `statuses`: answers given first."""

    def __init__(self, test, data=DATA):
        self.data, self.cuts, self.ranges, self.tag, self.statuses, self.asked, self.sent = data, [], True, '"one"', [], [], 0
        self.before = lambda number: None
        host = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'

            def log_message(self, *args):
                pass

            def do_GET(self):
                host.before(len(host.asked))
                wanted = self.headers.get('Range')
                host.asked.append((wanted, self.headers.get('If-Range')))
                if host.statuses:
                    self.send_response(host.statuses.pop(0))
                    self.send_header('Content-Length', '0')
                    self.end_headers()
                    return
                start, data = 0, host.data
                if wanted and host.ranges and self.headers.get('If-Range') in (None, host.tag):
                    start = int(wanted[6:-1])
                    if start >= len(data):
                        self.send_response(416)
                        self.send_header('Content-Length', '0')
                        self.end_headers()
                        return
                    self.send_response(206)
                    self.send_header('Content-Range', f'bytes {start}-{len(data) - 1}/{len(data)}')
                else:
                    self.send_response(200)
                if host.tag:
                    self.send_header('ETag', host.tag)
                self.send_header('Content-Length', str(len(data) - start))
                self.end_headers()
                cut = host.cuts.pop(0) if host.cuts else None
                end = len(data) if cut is None else max(start, cut)
                self.wfile.write(data[start:end])
                host.sent += end - start
                if cut is not None:
                    self.wfile.flush()
                    self.close_connection = True
                    self.connection.shutdown(2)
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.server.handle_error = lambda *args: None
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        test.addCleanup(self.server.server_close)
        test.addCleanup(self.server.shutdown)
        self.url = f'http://127.0.0.1:{self.server.server_address[1]}/base.zip'


class FetchTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / 'base.part'
        pauses = patch.object(base_download, 'PAUSES', (0.01,))
        pauses.start()
        self.addCleanup(pauses.stop)
        self.host = FileHost(self)

    def fetch(self, arrived=None, data=DATA):
        return base_download.fetch(self.host.url, self.path, SIZE, hashlib.sha256(data).hexdigest(), agent='test',
                                   allowed=lambda url: False, refused=Refused, arrived=arrived)

    def whole(self):
        self.assertEqual(self.path.read_bytes(), DATA)

    def test_a_good_line_takes_one_request(self):
        seen = []
        self.assertEqual(self.fetch(seen.append), SIZE)
        self.whole()
        self.assertEqual(self.host.asked, [(None, None)])
        self.assertEqual((seen[0], seen[-1], seen), (0, SIZE, sorted(seen)))

    def test_a_cut_at_10_and_at_90_per_cent_goes_on_from_there(self):
        tenth, most = SIZE // 10, SIZE * 9 // 10
        self.host.cuts = [tenth, most]
        self.assertEqual(self.fetch(), SIZE)
        self.whole()
        self.assertEqual(self.host.asked, [(None, None), (f'bytes={tenth}-', '"one"'), (f'bytes={most}-', '"one"')])
        self.assertEqual(self.host.sent, SIZE, 'no byte came twice')

    def test_a_line_that_always_cuts_but_brings_something_still_ends(self):
        step = base_download.PROGRESS
        self.host.cuts = list(range(step, SIZE, step))
        self.assertGreater(len(self.host.cuts), 2 * base_download.FAILURES)
        self.fetch()
        self.whole()

    def test_a_host_without_range_starts_again(self):
        self.host.ranges = False
        self.host.cuts = [SIZE // 10, SIZE * 9 // 10]
        self.fetch()
        self.whole()
        self.assertEqual(len(self.host.asked), 3)
        # And when every try is cut at the same place, it does not go on for ever.
        self.path.unlink()
        self.host.asked.clear()
        self.host.cuts = [SIZE * 9 // 10] * 50
        with self.assertRaises(base_download.HostError) as caught:
            self.fetch()
        self.assertEqual((caught.exception.host, caught.exception.received, caught.exception.total), ('127.0.0.1', SIZE * 9 // 10, SIZE))
        self.assertEqual(len(self.host.asked), 1 + base_download.FAILURES)

    def test_a_file_that_changes_between_two_tries_comes_whole_again(self):
        def change(number):
            if number == 1:
                self.host.data, self.host.tag = DATA, '"two"'
        self.host.data = bytes(SIZE)
        self.host.cuts = [SIZE // 2]
        self.host.before = change
        self.fetch()
        self.whole()
        self.assertEqual(self.host.asked[1], (f'bytes={SIZE // 2}-', '"one"'), 'asked with its mark, answered whole')

    def test_a_change_without_a_mark_is_found_by_the_hash_and_downloaded_once_more(self):
        def change(number):
            if number == 1:
                self.host.data = DATA
        self.host.data, self.host.tag = bytes(SIZE), ''
        self.host.cuts = [SIZE // 2]
        self.host.before = change
        self.fetch()
        self.whole()
        self.assertEqual([wanted for wanted, _ in self.host.asked], [None, f'bytes={SIZE // 2}-', None])
        # A file that is simply not the one announced is refused: at once from one piece, after one more whole try from several.
        for cuts, requests in (([], 1), ([SIZE // 2], 3)):
            self.path.unlink()
            self.host.asked.clear()
            self.host.cuts = cuts
            with self.assertRaises(Refused) as caught:
                self.fetch(data=b'another')
            self.assertEqual((caught.exception.status, len(self.host.asked)), (0, requests))

    def test_a_file_of_another_size_is_refused_before_its_bytes_come(self):
        self.host.data = DATA + b'x'
        with self.assertRaises(Refused):
            self.fetch()
        self.assertEqual(self.path.stat().st_size, 0)

    def test_what_the_host_answers(self):
        self.host.statuses = [503, 429]
        self.fetch()
        self.whole()
        self.path.unlink()
        self.host.asked.clear()
        self.host.statuses = [404]
        with self.assertRaises(Refused) as caught:
            self.fetch()
        self.assertEqual((caught.exception.status, len(self.host.asked)), (404, 1), 'a missing file is not asked for again')

    def test_what_another_try_would_not_change_ends_at_once(self):
        self.host.server.shutdown()
        self.host.server.server_close()
        started = time.monotonic()
        with patch.object(base_download, 'PAUSES', (60.0,)), patch.object(service_link, 'dial', side_effect=ConnectionRefusedError()):
            with self.assertRaises(base_download.HostError) as caught:
                self.fetch()
        self.assertLess(time.monotonic() - started, 5)
        self.assertEqual(caught.exception.received, 0)

    def test_what_is_there_already_is_kept_and_a_longer_or_wrong_beginning_is_not(self):
        self.path.write_bytes(DATA[:SIZE // 3])
        self.assertEqual(self.fetch(), SIZE - SIZE // 3)
        self.whole()
        self.host.asked.clear()
        self.assertEqual(self.fetch(), 0, 'all there: no request')
        self.assertEqual(self.host.asked, [])
        self.path.write_bytes(DATA + b'more')
        self.fetch()
        self.whole()
        self.path.write_bytes(bytes(SIZE // 3))
        self.fetch()
        self.whole()

    def test_stopping_is_at_once_in_a_pause_and_between_two_pieces(self):
        class Stop(Exception):
            pass
        stopping = threading.Event()

        def arrived(done):
            if stopping.is_set():
                raise Stop
        self.host.cuts = [SIZE // 10] * 20
        threading.Timer(0.6, stopping.set).start()
        started = time.monotonic()
        with patch.object(base_download, 'PAUSES', (30.0,)), self.assertRaises(Stop):
            self.fetch(arrived)
        self.assertLess(time.monotonic() - started, 5)
        self.assertEqual(self.path.stat().st_size, SIZE // 10, 'what came is there')


class UpdateTests(BaseHarness):
    """The same through online.update_base: the file's host is another server than the service."""

    def setUp(self):
        super().setUp()
        pauses = patch.object(base_download, 'PAUSES', (0.01,))
        pauses.start()
        self.addCleanup(pauses.stop)
        self.built = entry(*(part(number, 'standard', (0x100 + number,)) for number in range(1, 40)))
        self.publish(1, {KEY: (self.built[0], [*range(1, 40)])}, entries=[self.built])
        self.full = self.server.base['manifest']['full']
        self.host = FileHost(self, self.server.base['downloads']['retro-recomp-base3-1.zip'])
        self.full['url'] = self.host.url
        self.size = self.full['bytes']

    def resumes(self):
        return [path.stat().st_size for path in self.store.glob('resume-*.part')]

    def test_what_came_waits_for_the_next_update_and_the_sentence_names_the_files_host(self):
        self.host.cuts = [self.size // 2] * 50
        result = online.update_base()
        self.assertEqual({name: result[name] for name in ('error', 'version', 'host', 'received_bytes', 'file_bytes')},
                         {'error': 'host', 'version': None, 'host': '127.0.0.1', 'received_bytes': self.size // 2, 'file_bytes': self.size})
        self.assertEqual(self.resumes(), [self.size // 2])
        self.assertFalse(list(self.store.glob('download-*')))
        self.assertEqual(kx.clean_leftovers(now=time.time() + 86400), 0, 'a day later it still waits')
        self.host.cuts, self.host.asked = [], []
        result = online.update_base()
        self.assertEqual((result['error'], result['version'], result['downloaded_bytes']), (None, 1, self.size - self.size // 2))
        self.assertEqual(self.host.asked[0][0], f'bytes={self.size // 2}-')
        self.assertEqual(self.resumes(), [])
        # A beginning nobody came back for goes after a week, and at once when another base is announced.
        waiting = self.store / 'resume-0123456789ab.part'
        waiting.write_bytes(b'x')
        self.assertEqual(kx.clean_leftovers(now=time.time() + 8 * 86400), 1)

    def test_the_window_closing_during_the_download_keeps_what_came(self):
        def progress(stage, done, total):
            if stage == 'base_full' and done >= self.size // 2:
                raise online.UpdateStopped()
        with self.assertRaises(online.UpdateStopped):
            online.update_base(progress)
        self.assertEqual(len(self.resumes()), 1)
        self.assertFalse(list(self.store.glob('download-*')))
        self.assertEqual(online.update_base()['version'], 1)

    def test_the_players_cancel_keeps_nothing_and_the_next_update_starts_over(self):
        # the base's progress panel's Cancel (16 December 2026): no half file, nothing applied
        def progress(stage, done, total):
            if stage == 'base_full' and done >= self.size // 2:
                raise online.UpdateCancelled()
        with self.assertRaises(online.UpdateCancelled):
            online.update_base(progress)
        self.assertEqual(self.resumes(), [])
        self.assertFalse(list(self.store.glob('download-*')))
        self.host.asked = []
        result = online.update_base()
        self.assertEqual((result['version'], result['downloaded_bytes']), (1, self.size))
        self.assertIsNone(self.host.asked[0][0], 'from the first byte')

    def test_a_batch_whose_download_is_cancelled_uses_the_base_it_has(self):
        self.install(0, {KEY: (self.built[0], [*range(1, 40)])}, [self.built])
        self.server.base['manifest']['deltas'] = {}

        def progress(stage, done, total):
            if stage == 'base_full' and done:
                raise online.UpdateCancelled()
        summary = online.sync_base([KEY], progress=progress)
        self.assertEqual((summary['version'], summary['games'], summary['error'], summary['update']['error']), (0, 1, None, 'stopped'))
        self.assertEqual(self.resumes(), [])
        say = lambda key, **values: tr(key, 'en', **values)
        lines = shared_batch.base_lines(summary, None, None, say, lambda error: shared_batch.base_problem(error, say))
        self.assertFalse([line for _, line in lines if 'stopped' in line or 'Cancel' in line], lines)

    def test_the_rooms_needs_count_what_is_there(self):
        kept = self.store / f"resume-{self.full['sha256'][:12]}.part"
        self.store.mkdir(parents=True, exist_ok=True)
        kept.write_bytes(self.host.data[:self.size - 10])
        usage = collections.namedtuple('usage', 'total used free')
        with patch('shutil.disk_usage', return_value=usage(1, 0, kx.BASE_DISK_MARGIN + 10)):
            self.assertEqual(online.update_base()['version'], 1)

    def test_a_batch_says_the_files_host_and_not_the_service_and_uses_the_base_it_has(self):
        self.install(0, {KEY: (self.built[0], [*range(1, 40)])}, [self.built])
        self.server.base['manifest']['deltas'] = {}
        self.host.cuts = [1000] * 50
        summary = online.sync_base([KEY])
        self.assertEqual((summary['version'], summary['offline'], summary['games'], summary['update']['error']), (0, False, 1, 'host'))
        say = lambda key, **values: tr(key, 'en', **values)
        lines = shared_batch.base_lines(summary, None, None, say, lambda error: shared_batch.base_problem(error, say))
        text = ' '.join(line for _, line in lines)
        self.assertIn('comes from 127.0.0.1', text)
        self.assertIn(f'(1 KB of {shared_batch.byte_size(self.size, say)} received)', text)
        self.assertNotIn('Retro-Recomp service', text)

    def test_a_difference_is_tried_again_and_says_how_far_it_came(self):
        self.assertEqual(online.update_base()['version'], 1)
        second = entry(*(part(number, 'standard', (0x200 + number,)) for number in range(1, 40)))
        self.publish(2, {KEY: (second[0], [*range(1, 40)])}, entries=[second])
        real, tries = type(self).broken_file, []
        with patch('tests.test_shared_base.BaseService.file', lambda handler, data: real(handler, data, tries, 1)):
            self.assertEqual(online.update_base()['version'], 2)
        self.assertEqual(len(tries), 2)
        third = entry(*(part(number, 'standard', (0x300 + number,)) for number in range(1, 40)))
        self.publish(3, {KEY: (third[0], [*range(1, 40)])}, entries=[third])
        tries.clear()
        with patch('tests.test_shared_base.BaseService.file', lambda handler, data: real(handler, data, tries, 99)):
            result = online.update_base()
        size = self.server.base['manifest']['deltas']['2']['bytes']
        self.assertEqual((result['error'], result['host'], result['file_bytes'], len(tries)), ('offline', '127.0.0.1', size, service_link.TRIES))
        self.assertTrue(0 < result['received_bytes'] < size)
        self.assertEqual(kx.local_base()['version'], 2)

    @staticmethod
    def broken_file(handler, data, tries, broken):
        tries.append(len(data))
        handler.send_response(200)
        handler.send_header('Content-Length', str(len(data)))
        handler.end_headers()
        if len(tries) > broken:
            handler.wfile.write(data)
            return
        handler.wfile.write(data[:len(data) // 2])
        handler.wfile.flush()
        handler.close_connection = True
        handler.connection.shutdown(2)

    def test_the_sentences_in_every_language(self):
        from retrorecomp import ui_bridge
        owner = ui_bridge.Bridge.__new__(ui_bridge.Bridge)
        facts = {'host': 'release-assets.githubusercontent.com', 'received_bytes': 120_000_000, 'file_bytes': 263_000_000}
        for code in LANGUAGES:
            owner.language = code
            say = lambda key, code=code, **values: tr(key, code, **values)
            for result, key, parts in (
                    ({'error': 'host', **facts}, 'base_error_host', ('release-assets.githubusercontent.com', tr('size_megabytes', code, value='120.0'), tr('size_megabytes', code, value='263.0'))),
                    ({'error': 'offline', 'host': 'retro-recomp.com'}, 'base_error_service', ('retro-recomp.com',)),
                    ({'error': 'offline', 'host': 'retro-recomp.com', 'received_bytes': 0, 'file_bytes': 5_000_000}, 'base_error_service_cut',
                     ('retro-recomp.com', tr('size_megabytes', code, value='5.0')))):
                sentence = shared_batch.update_problem(result, say)
                for piece in parts:
                    self.assertIn(piece, sentence, f'{code} {key}')
                self.assertNotIn('{', sentence)
                self.assertEqual(owner.base_update_line({'version': 1, **result}), say('base_update_failed', error=sentence))

if __name__ == '__main__':
    unittest.main()
