"""The conversion counts (retrorecomp/conversion_counts.py): the list of the games counted on this PC, the consent box,
and what is sent for them: a number per machine, never which game. A local fake service stands in for the site, with the
routes of its contract of 3 December 2026."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from retrorecomp import conversion_counts as counts, online_account, path_profiles
from retrorecomp.compiled_games import Game
from retrorecomp.online_link import DEFAULT_SERVICE, ServiceConnectionError
from retrorecomp.systems import ALL_PROFILES

NOW = 1_900_000_000.0
ROUTE = '/api/v1/account/conversion-counts'


def sha(number):
    return f'{number:064x}'


def game(system, number, title='Secret Title'):
    return Game(f'C:/Secret Folder/{title} {number}.exe', system, sha(number), title, source=f'C:/roms/{title}.rom')


class Site(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def answer(self, status, value, headers=()):
        body = json.dumps(value).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        for name, text in headers:
            self.send_header(name, text)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def serve(self):
        length = int(self.headers.get('Content-Length') or 0)
        body = self.rfile.read(length)
        call = (self.command, self.path, self.headers.get('Authorization'), body)
        self.server.calls.append(call)
        status = self.server.answers.get((self.command, self.path), self.server.answers.get('*'))
        if status:
            headers = (('Retry-After', self.server.retry_after),) if status == 429 else ()
            reason = {401: 'unauthorized', 404: 'not_found', 409: 'no_consent', 429: 'rate_limited'}.get(status, 'error')
            self.answer(status, {'error': reason}, headers)
        else:
            self.answer(200, {'since_utc': '2026-12-14T10:00:00Z', 'counts': {}, 'coins': 0, 'ignored': [], 'capped': []})

    do_POST = do_DELETE = serve


class Base(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.data = Path(temp.name) / 'datas'
        self.data.mkdir()
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Site)
        self.server.calls, self.server.answers, self.server.retry_after = [], {}, '7200'
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.url = f'http://127.0.0.1:{self.server.server_address[1]}'
        for item in (patch.dict(os.environ, {'RETRO_RECOMP_SERVICE': self.url}),
                     patch('retrorecomp.paths.data_directory', return_value=self.data)):
            item.start()
            self.addCleanup(item.stop)
        self.sign_in('one@example.test')

    def sign_in(self, email):
        (self.data / 'account.json').write_text(json.dumps(
            {'service': self.url, 'token': 'rr1_' + email[0] * 43, 'email': email}), encoding='utf-8')

    def sent(self):
        """(method, what follows the route, the body) of every call, then forgotten."""
        calls = [(method, path[len(ROUTE):], json.loads(body) if body else None) for method, path, _auth, body in self.server.calls]
        self.server.calls.clear()
        return calls

    def tick(self, games=(), now=NOW):
        self.assertTrue(counts.set_consent(True))
        return counts.deliver(games, now=now)[0]


LIBRARY = (game('n64', 1), game('n64', 2), game('cpc', 3), game('nes', 4), game('x68', 5), game('saturn', 6))


class CountedTests(Base):
    def test_the_counted_machines_are_those_that_share_no_path_and_are_offered(self):
        counted = counts.counted_systems()
        self.assertTrue({'n64', 'cpc', 'msx', 'msx2', 'scummvm', 'zxs', 'sg1000', 'coleco', 'pcecd'} <= set(counted))
        self.assertFalse(set(counted) & set(path_profiles.SHARED_SYSTEMS))
        self.assertFalse(set(counted) & {profile.id for profile in ALL_PROFILES if profile.developer_only})
        self.assertLessEqual(len(counted), counts.MACHINES_MAX)

    def test_ticked_the_library_is_counted_and_only_numbers_leave(self):
        self.assertEqual(self.tick(LIBRARY), 'sent')
        raw = b''.join(body for *_, body in self.server.calls)
        self.assertEqual(self.sent(), [('POST', '/consent', None), ('POST', '', {'counts': {'cpc': 1, 'n64': 2}})])
        for private in (b'Secret', b'roms', b'sha', sha(1).encode(), sha(3).encode()):
            self.assertNotIn(private, raw)

    def test_not_ticked_nothing_is_written_nor_sent(self):
        self.assertEqual(counts.deliver(LIBRARY, now=NOW), ('nothing', None))
        self.assertFalse((self.data / counts.NAME).exists())
        self.assertEqual(self.sent(), [])
        self.assertFalse(counts.ticked())

    def test_signed_out_nothing_happens(self):
        (self.data / 'account.json').unlink()
        self.assertFalse(counts.set_consent(True))
        self.assertEqual(counts.deliver(LIBRARY, now=NOW), ('signed_out', None))
        self.assertEqual(self.sent(), [])

    def test_the_same_game_counts_once_and_a_deleted_one_stays(self):
        self.tick([game('n64', 1), game('n64', 1, 'A copy elsewhere')])
        self.assertEqual(self.sent()[-1][2], {'counts': {'n64': 1}})
        # repeated: nothing changed, nothing sent
        self.assertEqual(counts.deliver([game('n64', 1)], now=NOW + 9999), ('nothing', None))
        self.assertEqual(counts.deliver([], now=NOW + 9999), ('nothing', None))
        self.assertEqual(self.sent(), [])
        # the first game was deleted from the library: it stays counted beside the new one
        self.assertEqual(counts.deliver([game('n64', 2)], now=NOW + 9999)[0], 'sent')
        self.assertEqual(self.sent(), [('POST', '', {'counts': {'n64': 2}})])

    def test_a_patched_copy_is_not_counted(self):
        with patch('retrorecomp.rom_patch.patched_identities', return_value=frozenset({f'n64:{sha(2)}'})):
            self.tick(LIBRARY)
        self.assertEqual(self.sent()[-1][2], {'counts': {'cpc': 1, 'n64': 1}})

    def test_numbers_a_few_times_a_day(self):
        self.tick([game('n64', 1)])
        self.sent()
        outcome, wait = counts.deliver([game('n64', 2)], now=NOW + 60)
        self.assertEqual((outcome, round(wait)), ('spaced', counts.SPACING - 60))
        self.assertEqual(self.sent(), [])
        self.assertEqual(counts.deliver([], now=NOW + counts.SPACING)[0], 'sent')
        self.assertEqual(self.sent(), [('POST', '', {'counts': {'n64': 2}})])


class FailureTests(Base):
    def test_offline_is_no_error_and_the_next_time_sends(self):
        counts.set_consent(True)
        with patch.object(counts, '_call', side_effect=ServiceConnectionError()):
            self.assertEqual(counts.deliver(LIBRARY, now=NOW), ('offline', None))
        self.assertTrue(counts.ticked())
        self.assertEqual(counts.deliver([], now=NOW + 1)[0], 'sent')       # the list was kept: the library is not asked again
        self.assertEqual([call[1] for call in self.sent()], ['/consent', ''])

    def test_a_closed_site_is_asked_again_a_day_later(self):
        self.server.answers['*'] = 404
        self.assertEqual(self.tick(LIBRARY), 'later')
        self.assertEqual(len(self.sent()), 1)
        self.assertEqual(counts.deliver(LIBRARY, now=NOW + counts.CLOSED_WAIT - 10), ('later', None))
        self.assertEqual(self.sent(), [])
        del self.server.answers['*']
        self.assertEqual(counts.deliver(LIBRARY, now=NOW + counts.CLOSED_WAIT + 10)[0], 'sent')
        self.assertEqual([call[1] for call in self.sent()], ['/consent', ''])

    def test_unticked_on_a_closed_site_owes_nothing(self):
        self.server.answers['*'] = 404
        self.tick(LIBRARY)
        counts.set_consent(False)
        self.assertFalse(counts.owes_withdrawal())

    def test_the_limit_waits_what_the_site_says(self):
        self.server.answers[('POST', ROUTE)] = 429
        self.assertEqual(self.tick(LIBRARY), 'later')
        self.sent()
        self.assertEqual(counts.deliver([], now=NOW + 7100), ('later', None))
        self.server.answers.clear()
        self.assertEqual(counts.deliver([], now=NOW + 7300)[0], 'sent')
        self.assertEqual([call[1] for call in self.sent()], [''])          # the consent had gone through

    def test_withdrawn_elsewhere_unticks_and_is_never_asked_again_by_itself(self):
        self.server.answers[('POST', ROUTE)] = 409
        self.assertEqual(self.tick(LIBRARY), 'withdrawn')
        self.assertFalse(counts.ticked())
        self.sent()
        self.assertEqual(counts.deliver(LIBRARY, now=NOW + 999999), ('nothing', None))
        self.assertEqual(self.sent(), [])

    def test_a_refused_token_signs_out_and_keeps_the_list(self):
        self.server.answers['*'] = 401
        self.assertEqual(self.tick(LIBRARY), 'signed_out')
        self.assertIsNone(online_account.account())
        self.sign_in('one@example.test')
        self.assertEqual(len(counts.read()['games']), 3)


class WithdrawalTests(Base):
    def test_unticking_deletes_and_keeps_the_list_here(self):
        self.tick(LIBRARY)
        self.sent()
        self.assertTrue(counts.set_consent(False))
        self.assertEqual(counts.deliver(LIBRARY, now=NOW + 1)[0], 'sent')
        self.assertEqual(self.sent(), [('DELETE', '', None)])
        self.assertEqual(len(counts.read()['games']), 3)
        # ticked again: asked again, and every number goes again
        self.assertEqual(self.tick([], now=NOW + 2), 'sent')
        self.assertEqual(self.sent(), [('POST', '/consent', None), ('POST', '', {'counts': {'cpc': 1, 'n64': 2}})])

    def test_offline_the_withdrawal_is_kept_and_goes_first(self):
        self.tick(LIBRARY)
        self.sent()
        counts.set_consent(False)
        with patch.object(counts, '_call', side_effect=ServiceConnectionError()):
            self.assertEqual(counts.deliver(LIBRARY, now=NOW + 1), ('offline', None))
        self.assertTrue(counts.owes_withdrawal())
        counts.set_consent(True)                       # ticked again before it could leave
        counts.deliver(LIBRARY, now=NOW + 2)
        self.assertEqual([call[:2] for call in self.sent()], [('DELETE', ''), ('POST', '/consent'), ('POST', '')])

    def test_two_accounts_of_one_pc_have_their_own_consent_and_list(self):
        self.tick([game('n64', 1)])
        self.sent()
        self.sign_in('two@example.test')
        self.assertFalse(counts.ticked())
        self.assertEqual(counts.deliver(LIBRARY, now=NOW + 1), ('nothing', None))
        self.assertEqual(self.sent(), [])
        self.tick([game('cpc', 3)], now=NOW + 2)
        self.assertEqual(self.server.calls[-1][2], 'Bearer rr1_' + 't' * 43)
        self.assertEqual(self.sent()[-1][2], {'counts': {'cpc': 1}})
        self.sign_in('one@example.test')
        self.assertTrue(counts.ticked())
        self.assertEqual(counts.read()['games'], [f'n64:{sha(1)}'])


class FileTests(Base):
    def test_a_damaged_file_starts_again(self):
        (self.data / counts.NAME).write_text('{not json', encoding='utf-8')
        self.assertEqual(self.tick(LIBRARY), 'sent')
        self.assertEqual(json.loads((self.data / counts.NAME).read_text(encoding='utf-8'))['version'], counts.VERSION)

    def test_a_later_converters_file_is_left_alone(self):
        later = json.dumps({'version': counts.VERSION + 1, 'accounts': []})
        (self.data / counts.NAME).write_text(later, encoding='utf-8')
        self.assertFalse(counts.set_consent(True))
        self.assertEqual(counts.deliver(LIBRARY, now=NOW), ('nothing', None))
        self.assertEqual((self.data / counts.NAME).read_text(encoding='utf-8'), later)
        self.assertEqual(self.sent(), [])


class GuardTests(unittest.TestCase):
    """What may speak to the site: the installed converter with its own datas, or anyone to a test server named on purpose."""
    def allowed(self, service, frozen=True, testing=False, scratch=False):
        with patch.dict(os.environ, {'RETRO_RECOMP_SERVICE': service}), patch.object(sys, 'frozen', frozen, create=True), \
                patch('retrorecomp.paths.running_tests', return_value=testing), \
                patch('retrorecomp.paths.real_data_directory', return_value=Path('C:/Retro/datas')), \
                patch('retrorecomp.paths.data_directory', return_value=Path('C:/Scratch' if scratch else 'C:/Retro/datas')):
            return counts.may_send()

    def test_only_an_installed_converter_speaks_to_the_site(self):
        self.assertTrue(self.allowed(DEFAULT_SERVICE))
        self.assertFalse(self.allowed(DEFAULT_SERVICE, frozen=False))          # a source checkout
        self.assertFalse(self.allowed(DEFAULT_SERVICE, testing=True))
        self.assertFalse(self.allowed(DEFAULT_SERVICE, scratch=True))          # a campaign's data folder
        self.assertFalse(self.allowed(''))
        self.assertTrue(self.allowed('http://127.0.0.1:8080', frozen=False, testing=True, scratch=True))

    def test_held_sends_nothing(self):
        with patch.object(counts, 'account', return_value={'service': 's', 'email': 'e', 'token': 't'}), \
                patch.object(counts, 'read', return_value={'consent': True, 'withdraw': False, 'games': [], 'wait_until': 0}), \
                patch.object(counts, 'may_send', return_value=False), patch.object(counts, '_call') as call:
            self.assertEqual(counts.deliver(), ('held', None))
        call.assert_not_called()


class BridgeTests(Base):
    """The window's requests (ui_bridge_online): the tick answers at once and the site is told in a worker."""
    def stub(self):
        from retrorecomp.ui_bridge_online import OnlineServices

        class Stub(OnlineServices):
            compiled_inventory = type('Inventory', (), {'snapshot': staticmethod(lambda: list(LIBRARY))})()
            online_timer_lock, deferred_counts = threading.Lock(), None
        return Stub()

    def finish(self):
        for thread in threading.enumerate():
            if thread.name == 'retro-recomp-counts':
                thread.join(20)

    def test_tick_then_untick(self):
        with patch('retrorecomp.ui_bridge_online.SENDING_AVAILABLE', True):
            bridge = self.stub()
            self.assertEqual(bridge.op_conversion_counts(True), {'on': True})
            self.finish()
            self.assertEqual([call[:2] for call in self.sent()], [('POST', '/consent'), ('POST', '')])
            self.assertEqual(bridge.op_conversion_counts(False), {'on': False})
            self.finish()
            self.assertEqual([call[:2] for call in self.sent()], [('DELETE', '')])


if __name__ == '__main__':
    unittest.main()
