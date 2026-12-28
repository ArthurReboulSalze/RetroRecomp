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
import time
import unittest
from unittest.mock import patch

from retrorecomp import conversion_counts as counts, online_account
from retrorecomp.batch import convert_batch, identify
from retrorecomp.compiled_games import Game
from retrorecomp.library import entry_lock
from retrorecomp.online_link import DEFAULT_SERVICE, ServiceConnectionError
from retrorecomp.systems import ALL_PROFILES
from tests.test_cli import run

EXT = '.exe' if os.name == 'nt' else ''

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
        if self.server.hang:
            self.server.hang.wait(30)      # a slow line: no answer while the test keeps it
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
        self.server.hang = None
        counts._MISSED.clear()
        self.addCleanup(counts._MISSED.clear)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.url = f'http://127.0.0.1:{self.server.server_address[1]}'
        self.games_root = Path(temp.name).resolve() / 'Games'
        for item in (patch.dict(os.environ, {'RETRO_RECOMP_SERVICE': self.url}),
                     patch('retrorecomp.paths.data_directory', return_value=self.data),
                     patch('retrorecomp.paths.games_root', return_value=self.games_root),
                     patch('retrorecomp.paths.preferred_games_root', return_value=(self.games_root, False))):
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


LIBRARY = (game('n64', 1), game('n64', 2), game('cpc', 3), game('nes', 4), game('x68', 5))


class CountedTests(Base):
    def test_the_library_of_these_tests_holds_a_machine_that_is_not_offered(self):
        # Without one, the tests below would no longer show that such a machine is left out: take another when this one opens.
        hidden = {profile.id for profile in ALL_PROFILES if profile.developer_only}
        self.assertTrue({item.system for item in LIBRARY} & hidden, 'no game of a developer-only machine in LIBRARY')

    def test_every_machine_a_player_can_use_is_counted_and_no_other(self):
        counted = set(counts.counted_systems())
        self.assertEqual(counted, {profile.id for profile in ALL_PROFILES if not profile.developer_only})
        self.assertTrue({'sms', 'cps1', 'psx', 'n64', 'scummvm'} <= counted)
        self.assertLessEqual(len(counted), counts.MACHINES_MAX)

    def test_ticked_the_library_is_counted_and_only_numbers_leave(self):
        self.assertEqual(self.tick(LIBRARY), 'sent')
        raw = b''.join(body for *_, body in self.server.calls)
        self.assertEqual(self.sent(), [('POST', '/consent', None), ('POST', '', {'counts': {'cpc': 1, 'n64': 2, 'nes': 1}})])
        for private in (b'Secret', b'roms', b'sha', sha(1).encode(), sha(3).encode()):
            self.assertNotIn(private, raw)

    def test_not_ticked_nothing_is_written_nor_sent(self):
        self.assertEqual(counts.deliver(LIBRARY, now=NOW), ('nothing', None))
        self.assertFalse((self.data / counts.FOLDER / counts.NAME).exists())
        self.assertEqual(self.sent(), [])
        self.assertFalse(counts.ticked())

    def test_signed_out_nothing_is_sent(self):
        (self.data / 'account.json').unlink()
        self.assertFalse(counts.set_consent(True))
        self.assertEqual(counts.deliver(LIBRARY, now=NOW), ('signed_out', None))
        self.assertEqual(self.sent(), [])

    def test_the_same_game_counts_once_and_a_deleted_one_stays(self):
        self.tick([game('n64', 1), game('n64', 1, 'A copy elsewhere')])
        self.assertEqual(self.sent()[-1][2], {'counts': {'n64': 1}})
        # repeated: nothing changed, nothing sent
        self.assertEqual(counts.deliver([game('n64', 1)], now=NOW + counts.SPACING + 1), ('nothing', None))
        self.assertEqual(counts.deliver([], now=NOW + counts.SPACING + 1), ('nothing', None))
        self.assertEqual(self.sent(), [])
        # the first game was deleted from the library: it stays counted beside the new one
        self.assertEqual(counts.deliver([game('n64', 2)], now=NOW + counts.SPACING + 1)[0], 'sent')
        self.assertEqual(self.sent(), [('POST', '', {'counts': {'n64': 2}})])

    def test_a_patched_copy_is_a_game_like_another(self):
        with patch('retrorecomp.rom_patch.patched_identities', return_value=frozenset({f'n64:{sha(2)}'})):
            self.tick([game('n64', 1), game('n64', 2)])
        self.assertEqual(self.sent()[-1][2], {'counts': {'n64': 2}})

    def test_games_converted_before_the_list_are_found_in_their_reports(self):
        folder = self.games_root / 'Master System'
        report = folder / 'datas/reports/game/conversion-report.json'
        report.parent.mkdir(parents=True)
        report.write_text(json.dumps({'tool': 'Retro-Recomp', 'system': {'id': 'sms'}, 'rom': {'sha256': sha(7)},
                                      'executable': 'Game.exe'}), encoding='utf-8')
        gone = folder / 'datas/reports/gone/conversion-report.json'
        gone.parent.mkdir(parents=True)
        gone.write_text(json.dumps({'tool': 'Retro-Recomp', 'system': {'id': 'sms'}, 'rom': {'sha256': sha(8)},
                                    'executable': 'Gone.exe'}), encoding='utf-8')
        (folder / 'Game.exe').write_bytes(b'x')
        self.tick([])
        self.assertEqual(self.sent()[-1][2], {'counts': {'sms': 1}})

    def test_numbers_a_few_times_a_day(self):
        self.tick([game('n64', 1)])
        self.sent()
        outcome, wait = counts.deliver([game('n64', 2)], now=NOW + 60)
        self.assertEqual((outcome, round(wait)), ('spaced', counts.SPACING - 60))
        self.assertEqual(self.sent(), [])
        self.assertEqual(counts.deliver([], now=NOW + counts.SPACING)[0], 'sent')
        self.assertEqual(self.sent(), [('POST', '', {'counts': {'n64': 2}})])


class NothingMissingTests(Base):
    """The four ways a converted game went uncounted by the uploads (the lead, 14 December 2026): each is counted here."""
    def setUp(self):
        super().setUp()
        packer = patch('retrorecomp.publishing.compact_executable')
        packer.start()
        self.addCleanup(packer.stop)
        compiler = patch('retrorecomp.systems.master_system.MasterSystemProfile.convert', side_effect=self.compiler)
        compiler.start()
        self.addCleanup(compiler.stop)

    def compiler(self, path, *, output, title, **options):
        output.mkdir(parents=True, exist_ok=True)
        exe = output / ('Game' + EXT)
        exe.write_bytes(path.read_bytes())
        (output / 'conversion-report.json').write_text(json.dumps({
            'executable': exe.name, 'rom': {'name': path.name}, 'video_model': {'standard': 'pal'},
            'final_checks': [{'interpreter_percent': 0}], 'reference_vdp_trace_match': True}))
        return exe

    def rom(self, value):
        path = self.data.parent / f'Game {value}.sms'
        path.write_bytes(bytes([value]) * 8192)
        return path

    def declared(self):
        self.sent()
        self.assertIn(self.tick([]), ('sent', 'nothing'))
        return self.sent()[-1][2]

    def test_converted_while_signed_out(self):
        (self.data / 'account.json').unlink()
        record = convert_batch([identify(self.rom(1))], self.games_root, emit=lambda _: None)
        self.assertEqual(record['succeeded'], 1)
        self.sign_in('one@example.test')
        self.assertEqual(self.declared(), {'counts': {'sms': 1}})

    def test_converted_from_the_command_line(self):
        self.tick([])                                   # ticked in the window earlier
        self.sent()
        code, _out, err = run('convert', self.rom(2), '--output', self.games_root)
        self.assertEqual(code, 0, err)
        self.assertEqual(self.sent(), [('POST', '', {'counts': {'sms': 1}})])

    def test_converted_without_extended_and_without_sending_discoveries(self):
        (self.data / 'Retro-Recomp.json').write_text(json.dumps({'send_after_batch': False}), encoding='utf-8')
        record = convert_batch([identify(self.rom(3))], self.games_root, backend='functions', emit=lambda _: None)
        self.assertEqual(record['succeeded'], 1)
        self.assertEqual(self.declared(), {'counts': {'sms': 1}})

    def test_a_set_of_an_experimental_tier(self):
        # A CPS-1.5 board keeps its paths local (cps1_conversion: board_tier): the batch's row counts like any other.
        counts.converted([{'system': 'cps1', 'sha256': sha(4), 'status': 'success', 'board_tier': 'experimental'},
                          {'system': 'cps1', 'sha256': sha(5), 'status': 'error'}])
        self.assertEqual(self.declared(), {'counts': {'cps1': 1}})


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
        self.assertEqual(len(counts.read()['games']), 4)


class WithdrawalTests(Base):
    def test_unticking_deletes_and_keeps_the_list_here(self):
        self.tick(LIBRARY)
        self.sent()
        self.assertTrue(counts.set_consent(False))
        self.assertEqual(counts.deliver(LIBRARY, now=NOW + 1)[0], 'sent')
        self.assertEqual(self.sent(), [('DELETE', '', None)])
        self.assertEqual(len(counts.read()['games']), 4)
        # ticked again: asked again, and every number goes again
        self.assertEqual(self.tick([], now=NOW + 2), 'sent')
        self.assertEqual(self.sent(), [('POST', '/consent', None), ('POST', '', {'counts': {'cpc': 1, 'n64': 2, 'nes': 1}})])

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

    def test_two_accounts_of_one_pc_have_their_own_consent_and_one_list(self):
        self.tick([game('n64', 1)])
        self.sent()
        self.sign_in('two@example.test')
        self.assertFalse(counts.ticked())
        self.assertEqual(counts.deliver(LIBRARY, now=NOW + 1), ('nothing', None))
        self.assertEqual(self.sent(), [])
        self.tick([game('cpc', 3)], now=NOW + 2)
        self.assertEqual(self.server.calls[-1][2], 'Bearer rr1_' + 't' * 43)
        self.assertEqual(self.sent()[-1][2], {'counts': {'cpc': 1, 'n64': 1}})
        self.sign_in('one@example.test')
        self.assertTrue(counts.ticked())


class FileTests(Base):
    def file(self, text=None):
        path = self.data / counts.FOLDER / counts.NAME
        if text is not None:
            path.parent.mkdir(exist_ok=True)
            path.write_text(text, encoding='utf-8')
        return path

    def test_a_damaged_file_starts_again_and_owes_the_withdrawal(self):
        self.tick(LIBRARY)
        self.sent()
        self.file('{not json')
        counts.converted([{'system': 'n64', 'sha256': sha(1), 'status': 'success'}])     # rewritten before anyone signs
        self.assertFalse(counts.ticked())
        self.assertTrue(counts.owes_withdrawal())
        self.assertEqual(counts.deliver(LIBRARY, now=NOW + 1), ('sent', None))
        self.assertEqual(self.sent(), [('DELETE', '', None)])
        self.assertEqual(json.loads(self.file().read_text(encoding='utf-8'))['version'], counts.VERSION)
        # once: neither this account nor the next one is asked again
        self.assertEqual(counts.deliver(LIBRARY, now=NOW + 2), ('nothing', None))
        self.sign_in('two@example.test')
        self.assertEqual(counts.deliver(LIBRARY, now=NOW + 3), ('nothing', None))
        self.assertEqual(self.sent(), [])

    def test_a_later_converters_file_is_left_alone(self):
        later = json.dumps({'version': counts.VERSION + 1, 'accounts': []})
        self.file(later)
        self.assertFalse(counts.set_consent(True))
        counts.converted([{'system': 'n64', 'sha256': sha(1), 'status': 'success'}])
        self.assertEqual(counts.deliver(LIBRARY, now=NOW), ('nothing', None))
        self.assertEqual(self.file().read_text(encoding='utf-8'), later)
        self.assertEqual(self.sent(), [])


class HeldBackTests(Base):
    """Nobody waits long for the file or the line (the review of 14 December 2026)."""
    def rows(self, *numbers):
        return [{'system': 'n64', 'sha256': sha(number), 'status': 'success'} for number in numbers]

    def listed(self):
        return counts._load()[0]['games']

    def test_a_command_ends_although_the_site_does_not_answer(self):
        self.tick([game('n64', 1)])
        self.sent()
        counts.converted(self.rows(2))
        self.server.hang = threading.Event()
        record = counts._change(online_account.account(), lambda r: r.update(sent_at=0))
        self.assertEqual(record['sent'], {'n64': 1})
        lines = []
        original = counts._call

        def spy(method, route, **options):
            lines.append((options.get('timeout'), options.get('retry')))
            return original(method, route, **options)
        with patch.object(counts, 'COMMAND_BUDGET', 1.0), patch.object(counts, '_call', side_effect=spy):
            started = time.monotonic()
            counts.after_run()
            elapsed = time.monotonic() - started
            self.server.hang.set()
            for thread in threading.enumerate():
                if thread.name == 'retro-recomp-counts':
                    thread.join(30)
        self.assertLess(elapsed, 10)        # the budget is 1 s; a normal line's timeout and retries take a minute
        self.assertEqual(lines, [(1.0, False)])

    def test_a_batch_never_waits_long_nor_fails_and_a_missed_game_is_written_next(self):
        with entry_lock(counts._path().parent):         # another converter holds the file
            started = time.monotonic()
            with patch.object(counts, 'record_exception') as logged:
                counts.converted(self.rows(1))
            self.assertLess(time.monotonic() - started, counts.LOCK_WAIT / 2)
            logged.assert_called_once()
        counts.converted(self.rows(2))
        self.assertEqual(self.listed(), {f'n64:{sha(1)}', f'n64:{sha(2)}'})
        with patch.object(counts, '_keys', side_effect=RuntimeError('unforeseen')), \
                patch.object(counts, 'record_exception') as logged:
            counts.converted(self.rows(3))          # no exception reaches the batch
        logged.assert_called_once()

    def test_unticked_while_the_numbers_are_on_their_way(self):
        original = counts._call

        def untick(method, route, **options):
            answer = original(method, route, **options)
            if route == counts.ROUTE and method == 'POST':
                counts.set_consent(False)
            return answer
        with patch.object(counts, '_call', side_effect=untick):
            self.tick([game('n64', 1)])
        self.assertEqual([call[:2] for call in self.sent()], [('POST', '/consent'), ('POST', ''), ('DELETE', '')])
        record = counts.read()
        self.assertEqual((record['consent'], record['withdraw'], record['server'], record['sent']),
                         (False, False, 'none', {}))

    def test_the_options_page_and_the_tick_do_not_wait_for_the_file(self):
        self.tick([game('n64', 1)])
        with entry_lock(counts._path().parent):
            started = time.monotonic()
            self.assertTrue(counts.ticked())
            self.assertFalse(counts.owes_withdrawal())
            self.assertFalse(counts.set_consent(False))         # busy: the box stays ticked
            self.assertLess(time.monotonic() - started, counts.LOCK_WAIT / 2)
        self.assertTrue(counts.ticked())
        self.assertTrue(counts.set_consent(False))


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
                patch.object(counts, 'gather'), patch.object(counts, 'may_send', return_value=False), patch.object(counts, '_call') as call:
            self.assertEqual(counts.deliver(), ('held', None))
        call.assert_not_called()


class BridgeTests(Base):
    """The window's side (ui_bridge_online): one option sends the discoveries and the numbers, and the player is told first."""
    def stub(self, **saved):
        from retrorecomp.ui_bridge_online import OnlineServices

        class Stub(OnlineServices):
            compiled_inventory = type('Inventory', (), {'snapshot': staticmethod(lambda: list(LIBRARY))})()
            online_timer_lock, deferred_counts = threading.Lock(), None

            def set_preferences(self, values):
                self.saved.update(values)

            def tr(self, key, **values):
                return key

            def log(self, line):
                self.lines.append(line)

            def log_tr(self, key, **values):
                self.log(self.tr(key, **values))
        stub = Stub()
        stub.saved, stub.lines = dict(saved), []
        return stub

    def send(self, bridge):
        with patch('retrorecomp.ui_bridge_online.SENDING_AVAILABLE', True):
            bridge.send_counts()
        self.finish()
        return [call[:2] for call in self.sent()]

    def finish(self):
        for thread in threading.enumerate():
            if thread.name == 'retro-recomp-counts':
                thread.join(20)

    def test_told_first_then_sent_with_the_discoveries(self):
        bridge = self.stub()
        self.assertEqual(self.send(bridge), [], 'nothing leaves before the player was told')
        self.assertEqual(bridge.lines, ['counts_told'])
        self.assertEqual(self.send(bridge), [('POST', '/consent'), ('POST', '')])
        self.assertEqual(bridge.lines, ['counts_told'], 'said once')

    def test_nothing_leaves_with_the_sends_off(self):
        bridge = self.stub(send_after_batch=False)
        self.assertEqual(self.send(bridge), [])
        self.assertEqual(self.send(bridge), [])
        self.assertEqual(bridge.lines, [])

    def test_a_no_of_before_is_kept_until_the_player_turns_the_sends_on(self):
        counts.set_consent(True)
        counts.set_consent(False)
        bridge = self.stub(counts_told=True)
        self.assertEqual(self.send(bridge), [])
        with patch('retrorecomp.ui_bridge_online.SENDING_AVAILABLE', True):
            bridge.sending_chosen(True, True)               # saved without touching it
            self.finish()
            self.assertEqual(self.sent(), [])
            bridge.sending_chosen(False, True)
            self.finish()
        self.assertEqual([call[:2] for call in self.sent()], [('POST', '/consent'), ('POST', '')])

    def test_the_sends_turned_on_signed_out_wait_for_the_next_account(self):
        counts.set_consent(True)
        counts.set_consent(False)
        bridge = self.stub(counts_told=True)
        with patch('retrorecomp.ui_bridge_online.SENDING_AVAILABLE', True), patch.object(counts, 'account', return_value=None), \
                patch('retrorecomp.ui_bridge_online.online.account', return_value=None):
            bridge.sending_chosen(False, True)
            self.finish()
        self.assertTrue(bridge.saved['counts_chosen'])
        self.assertEqual(self.send(bridge), [('POST', '/consent'), ('POST', '')])
        self.assertFalse(bridge.saved['counts_chosen'])

    def test_turned_off_what_was_sent_stays_on_the_site(self):
        bridge = self.stub(counts_told=True)
        self.send(bridge)
        bridge.saved['send_after_batch'] = False
        self.assertEqual(self.send(bridge), [])
        self.assertTrue(counts.ticked())

    def test_an_erasure_asked_in_1_15_0_goes_even_with_the_sends_off(self):
        bridge = self.stub(counts_told=True)
        self.send(bridge)
        counts.set_consent(False)
        bridge.saved['send_after_batch'] = False
        self.assertEqual(self.send(bridge), [('DELETE', '')])


if __name__ == '__main__':
    unittest.main()
