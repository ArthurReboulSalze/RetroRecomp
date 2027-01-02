"""The transfer of a game to the phone, against a phone that is a small server on this computer: what is sent, what is checked, and that the version
kept on the computer stays there."""
import contextlib
import hashlib
import hmac
import json
import shutil
import socket
import tempfile
import threading
import time
import unittest
import unittest.mock
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

from retrorecomp import phone_link


WORD = 'c0de' * 8


class FakePhone:
    """What the phone's Calls.java answers (arm64/android/app/check_link.py runs that file itself). `cut`: closes the connection in the middle of a game, that many times; `spoil`: writes a wrong byte, that many times."""

    def __init__(self, code='482915', wanted=(), parts=None):
        self.code, self.token, self.wanted, self.offered = code, WORD, [list(one) for one in wanted], None
        self.steps, self.files, self.told, self.pieces, self.cut, self.spoil, self.lose, self.full = [], {}, [], {}, 0, 0, 0, False
        self.dumps = {}                 # which game a name was when it was ticked, when the list says another since
        phone = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def answer(self, status, value):
                data = json.dumps(value).encode()
                self.send_response(status)
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def asked(self):
                return {'wanted': [{'console': c, 'file': f, 'identity': phone.dumps.get(f, f)} for c, f in phone.wanted], 'listed': phone.offered is not None, **({'parts': parts} if parts else {})}

            def known(self, digest):
                number, _, proof = self.headers.get('X-Proof', ' ').partition(' ')
                if self.headers.get('X-Pc') != phone_link.pc_of(phone.token):
                    self.answer(401, {'nonce': 'n1', 'last': 0, 'known': False})
                    return False
                if hmac.compare_digest(proof, hmac.new(phone.token.encode(), f'n1|{number}|{self.command}|{self.path}|{digest}'.encode(), hashlib.sha256).hexdigest()):
                    return True
                self.answer(401, {'nonce': 'n1', 'last': 0, 'known': True})
                return False

            def do_POST(self):
                raw = self.rfile.read(int(self.headers['Content-Length']))
                body = json.loads(raw)
                if self.path == '/pair':
                    good = body['code'] == phone.code
                    return self.answer(200 if good else 403, {'id': 'phone-1', 'name': 'Galaxy', 'token': phone.token, 'rr': phone_link.VERSION} if good else {})
                if not self.known(hashlib.sha256(raw).hexdigest()):
                    return None
                if self.path == '/games':
                    phone.offered = body['games']
                    phone.lists = getattr(phone, 'lists', 0) + 1
                    return self.answer(200, self.asked())
                phone.told.append((body['state'], body['file'], body['why']))
                if body['state'] == 'making' and getattr(phone, 'reopened', False):
                    phone.offered, phone.reopened = None, False
                phone.steps.append((body['step'], body['lines']) if 'step' in body else None)
                if body['state'] == 'failed' and [body['console'], body['file']] in phone.wanted:
                    phone.wanted.remove([body['console'], body['file']])
                return self.answer(200, self.asked())

            def do_GET(self):
                if self.known(hashlib.sha256(b'').hexdigest()):
                    self.answer(200, self.asked())

            def do_PUT(self):
                if not self.known(self.headers['X-SHA256']):
                    return
                console, file, part = (unquote(one) for one in self.path.split('/')[2:])
                size = int(self.headers['Content-Length'])
                if part == 'game' and phone.full:       # an answer before the end of what is sent
                    phone.wanted.remove([console, file])
                    self.answer(507, {})
                    self.wfile.flush()
                    self.rfile.read(size)
                    return
                if part == 'game' and phone.cut:
                    phone.cut -= 1
                    self.rfile.read(size // 2)
                    self.close_connection = True
                    self.connection.shutdown(socket.SHUT_RDWR)
                    return
                data = self.rfile.read(size)
                if part == 'game' and phone.spoil:
                    phone.spoil -= 1
                    data = b'?' + data[1:]
                digest = hashlib.sha256(data).hexdigest()
                if digest != self.headers['X-SHA256']:
                    return self.answer(422, {})
                phone.pieces[part] = data
                if part == 'game':
                    phone.files[console, file] = dict(phone.pieces)
                    phone.pieces = {}
                    if [console, file] in phone.wanted:
                        phone.wanted.remove([console, file])
                    if phone.lose:              # the game is in place, its answer is lost
                        phone.lose -= 1
                        self.connection.shutdown(socket.SHUT_RDWR)
                        return
                self.answer(201, {'sha256': digest})
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class PhoneLinkTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.made, self.seen = [], []

    def phone(self, *wanted, **options):
        phone = FakePhone(wanted=wanted, **options)
        self.addCleanup(phone.close)
        return phone

    def link(self, phone, token=WORD):
        return phone_link.Link(phone_link.Phone('phone-1', 'Galaxy', token, '127.0.0.1'), phone.port, timeout=5)

    def make(self, row):
        folder = self.root / row['key']
        folder.mkdir()
        (folder / 'game').write_bytes(b'\x7fELF' + row['file'].encode() * 40000)
        (folder / 'card.json').write_text('{"file": "game"}', encoding='utf-8')
        (folder / 'cover.png').write_bytes(b'png')
        if getattr(self, 'console', False):
            (folder / 'console.png').write_bytes(b'clear')
        self.made.append(row['file'])

    @contextlib.contextmanager
    def copy(self, row):
        yield self.root / row['key'] if (self.root / row['key']).is_dir() else None

    def rows(self, **more):
        return [{'key': f'nes-{number}', 'system': 'nes', 'identity': name, 'console': 'Nintendo NES', 'file': name, 'title': name, 'ready': True, 'size': 0, **more} for number, name in enumerate(('Dr. Mario', 'Pokémon'))]

    def transfer(self, phone, rows=None, make=None, **more):
        rows = rows or self.rows()
        stop = threading.Event()

        def told(state, row=None, **values):
            self.seen.append((state, row and row['file']))
            if state == 'connected':
                self.addCleanup(stop.set)
        transfer = phone_link.Transfer(self.link(phone), rows if callable(rows) else lambda: rows, self.copy, make or self.make, told, stop, find=lambda: '127.0.0.1', pause=0.02, lost_seconds=10, progress=getattr(self, 'progress', dict), **more)
        out = []
        thread = threading.Thread(target=lambda: out.append(transfer.run()), daemon=True)
        thread.start()
        for _ in range(500):
            thread.join(0.02)
            if not phone.wanted and phone.offered is not None:
                break
        thread.join(0.2)
        stop.set()
        thread.join(5)
        self.assertFalse(thread.is_alive())
        return out[0]

    def left(self):
        return sorted(path.name for path in self.root.iterdir())

    def test_the_colours_go_with_the_list_and_again_when_they_change_even_while_a_game_is_made(self):
        colours, given = {name: number for number, name in enumerate(phone_link.COLOURS)}, []
        now, phone = [phone_link.theme('ocean', colours)], self.phone(('Nintendo NES', 'Dr. Mario'))
        real = phone_link.Link.offer

        def offer(link, games, theme=None):
            given.append((theme or {}).get('name'))
            return real(link, games, theme)

        def make(row):
            now[0] = phone_link.theme('lava', colours)          # chosen on the computer in the middle of it
            end = time.monotonic() + 10
            while given[-1] != 'lava' and time.monotonic() < end:
                time.sleep(0.02)
            self.make(row)
        with unittest.mock.patch.object(phone_link.Link, 'offer', offer):
            self.assertEqual(self.transfer(phone, make=make, theme=lambda: now[0]), 1)
        self.assertEqual(list(dict.fromkeys(given)), ['ocean', 'lava'])          # the list itself is given once more when the game is ready

    def test_what_is_said_of_the_colours(self):
        colours = {name: number for number, name in enumerate(phone_link.COLOURS)}
        self.assertEqual(len(colours), 12)
        self.assertEqual(phone_link.theme('custom', {**colours, 'gold': 7.0, 'other': 'x'}), {'name': 'custom', 'colours': {**colours, 'gold': 7}})
        self.assertEqual(phone_link.theme("Arthur's own", colours)['name'], '')
        for wrong in (None, [], {}, {**colours, 'gold': -1}, {**colours, 'gold': 0x1000000}, {**colours, 'gold': '1'}, {**colours, 'gold': True}, {**colours, 'gold': 1.5}, {**colours, 'gold': None}):
            self.assertIsNone(phone_link.theme('ocean', wrong), wrong)

    def test_the_number_is_asked_once(self):
        phone, path = self.phone(), self.root / 'phones.json'
        with self.assertRaises(phone_link.Refused):
            self.link(phone, '').pair('000000')
        paired = self.link(phone, '').pair('482 915')
        phone_link.keep(paired, path)
        self.assertEqual([(one.id, one.token, one.address) for one in phone_link.known(path)], [('phone-1', WORD, '127.0.0.1')])
        phone_link.forget('phone-1', path)
        self.assertEqual(phone_link.known(path), [])

    def test_a_phone_that_says_nothing_is_left_soon_and_a_slow_answer_is_waited_for(self):
        """No page listens: some phones drop the call without a word. A page that listens may take a while to answer: its memory is slow."""
        link = self.link(self.phone())
        with unittest.mock.patch.object(phone_link.http.client, 'HTTPConnection') as connection:
            link.timeout = 20.0
            connection.return_value.connect.side_effect = TimeoutError('timed out')
            with self.assertRaises(phone_link.Lost):
                link.wanted()
            self.assertEqual(connection.call_args.kwargs['timeout'], phone_link.REACH_SECONDS)
            connection.return_value.connect.side_effect = None
            connection.return_value.getresponse.return_value.configure_mock(status=200, **{'read.return_value': b'{}'})
            link.wanted()
            connection.return_value.sock.settimeout.assert_called_once_with(20.0)

    def test_a_computer_the_phone_does_not_know_is_told(self):
        with self.assertRaises(phone_link.Refused):
            self.link(self.phone(), 'another').offer([])

    def test_games_arrive_whole_and_stay_on_the_computer(self):
        phone = self.phone(('Nintendo NES', 'Dr. Mario'), ('Nintendo NES', 'Pokémon'))
        self.assertEqual(self.transfer(phone), 2)
        self.assertEqual(sorted(phone.files), [('Nintendo NES', 'Dr. Mario'), ('Nintendo NES', 'Pokémon')])
        self.assertEqual(set(phone.files['Nintendo NES', 'Pokémon']), {'card', 'cover', 'game'})
        self.assertEqual(self.left(), ['nes-0', 'nes-1'])
        self.assertIn(('received', 'Pokémon'), self.seen)

    def test_what_the_games_ask_of_the_app_is_told(self):
        """« A newer app » is said only to who has a game that needs one."""
        said = []
        for asked in (1, 2):
            phone = self.phone()
            rows = [{**row, 'contract': asked if at == 0 else 1} for at, row in enumerate(self.rows())]
            stop = threading.Event()
            def told(state, row=None, **values):
                said.append((state, values.get('asked')))
                stop.set()
            phone_link.Transfer(self.link(phone), lambda: rows, self.copy, self.make, told, stop=stop, pause=0.01).run()
        self.assertEqual([one for one in said if one[0] == 'connected'], [('connected', 1), ('connected', 2)])

    def test_a_console_cut_out_goes_to_an_app_that_takes_it(self):
        """The apps before 1.22 refuse a file they do not know: none is sent to them."""
        for parts, expected in ((None, {'card', 'cover', 'game'}), (['console'], {'card', 'cover', 'console', 'game'})):
            phone = self.phone(('Nintendo NES', 'Dr. Mario'), **({'parts': parts} if parts else {}))
            for folder in self.root.glob('nes-*'):
                shutil.rmtree(folder)
            self.console = True
            self.assertEqual(self.transfer(phone), 1)
            self.assertEqual(set(phone.files['Nintendo NES', 'Dr. Mario']), expected)

    def test_what_is_here_goes_before_what_is_to_be_made(self):
        rows = self.rows()
        self.make(rows[1])
        rows[1].update(size=9)
        phone = self.phone(('Nintendo NES', 'Dr. Mario'), ('Nintendo NES', 'Pokémon'))
        self.assertEqual(self.transfer(phone, rows), 2)
        self.assertEqual([file for _, file in phone.files], ['Pokémon', 'Dr. Mario'])
        self.assertNotIn(('making', 'Pokémon'), self.seen)

    def test_a_game_that_is_ready_meanwhile_is_listed_again(self):
        phone = self.phone(('Nintendo NES', 'Dr. Mario'))
        self.assertEqual(self.transfer(phone, lambda: [{**row, 'size': 9 * (row['file'] in self.made)} for row in self.rows()], version=lambda: len(self.made)), 1)
        self.assertEqual((phone.lists, [row['size'] for row in phone.offered], self.seen.count(('connected', None))), (2, [9, 0], 1))

    def test_a_version_that_is_not_here_any_more_is_said(self):
        phone = self.phone(('Nintendo NES', 'Dr. Mario'))
        self.assertEqual(self.transfer(phone, self.rows(size=9)), 0)
        self.assertEqual(phone.told[-1], ('failed', 'Dr. Mario', 'its Android version is not here any more'))

    def test_a_game_is_the_one_that_was_ticked_whatever_the_list_calls_it_now(self):
        phone = self.phone(('Nintendo NES', 'Sonic (2)'))
        phone.dumps = {'Sonic (2)': 'Dr. Mario'}
        self.assertEqual(self.transfer(phone, make=lambda row: self.make({**row, 'file': row['identity']})), 1)
        self.assertEqual({file: parts['game'][4:13] for (_, file), parts in phone.files.items()}, {'Sonic (2)': b'Dr. Mario'})

    def test_a_ticked_game_that_left_the_computer_is_said(self):
        phone = self.phone(('Nintendo NES', 'Gone'), ('Nintendo NES', 'Pokémon'))
        self.assertEqual(self.transfer(phone), 1)
        self.assertIn(('failed', 'Gone', 'it is not on the computer any more'), phone.told)

    def test_a_page_opened_again_while_a_game_is_made_has_its_list(self):
        phone = self.phone(('Nintendo NES', 'Dr. Mario'))

        def make(row):
            phone.reopened = True
            for _ in range(80):
                if phone.lists > 1:
                    return self.make(row)
                threading.Event().wait(0.1)
            raise AssertionError('it waits for the end of the making')
        self.assertEqual(self.transfer(phone, make=make), 1)

    def test_a_phone_that_came_back_is_first_asked_a_small_thing(self):
        link, calls = self.link(self.phone()), []
        transfer = phone_link.Transfer(link, list, None, None, find=lambda: '127.0.0.1')
        transfer.gone = True
        with unittest.mock.patch.object(link, 'wanted', side_effect=lambda: calls.append('small')):
            transfer._ask(lambda: calls.append('large'))
        self.assertEqual(calls, ['small', 'large'])

    def test_a_phone_that_takes_no_proof_is_not_forgotten(self):
        link = self.link(self.phone())
        with unittest.mock.patch.object(link, '_proof', return_value={'X-Pc': phone_link.pc_of(WORD), 'X-Proof': '1 0'}), self.assertRaises(phone_link.Lost):
            link.wanted()
        self.assertEqual(link.wanted(), {'wanted': [], 'listed': False})

    def test_nothing_is_made_that_was_not_asked(self):
        phone = self.phone()
        self.assertEqual(self.transfer(phone), 0)
        self.assertEqual((self.made, [row['file'] for row in phone.offered]), ([], ['Dr. Mario', 'Pokémon']))

    def test_a_cut_a_wrong_byte_and_a_lost_answer(self):
        for trouble in ('cut', 'spoil', 'lose'):
            with self.subTest(trouble):
                phone = self.phone(('Nintendo NES', 'Dr. Mario'))
                setattr(phone, trouble, 1)
                self.assertEqual(self.transfer(phone), 1)
                self.assertEqual(phone.files['Nintendo NES', 'Dr. Mario']['game'][:4], b'\x7fELF')
                self.assertEqual(self.left(), ['nes-0'])
                shutil.rmtree(self.root / 'nes-0')

    def test_a_game_that_cannot_be_made_does_not_stop_the_next_one(self):
        def make(row):
            if row['file'] == 'Dr. Mario':
                raise RuntimeError('no original')
            return self.make(row)
        phone = self.phone(('Nintendo NES', 'Dr. Mario'), ('Nintendo NES', 'Pokémon'))
        self.assertEqual(self.transfer(phone, make=make), 1)
        self.assertIn(('failed', 'Dr. Mario', 'no original'), phone.told)
        self.assertEqual(list(phone.files), [('Nintendo NES', 'Pokémon')])

    def test_a_phone_without_room_is_said_and_its_next_game_goes_on(self):
        phone = self.phone(('Nintendo NES', 'Dr. Mario'))
        phone.full = True
        self.assertEqual(self.transfer(phone), 0)
        self.assertIn(('failed', 'Dr. Mario'), self.seen)
        self.assertEqual((len(self.made), self.left()), (1, ['nes-0']))

    def test_a_page_opened_again_is_given_the_games_again(self):
        phone = self.phone(('Nintendo NES', 'Dr. Mario'))

        def make(row):
            if phone.lists == 1:                # Stop on the phone, then its page opened again, while the game is made
                phone.wanted, phone.offered = [], None
            return self.make(row)
        self.transfer(phone, make=make)
        self.assertEqual((phone.lists, [row['file'] for row in phone.offered]), (2, ['Dr. Mario', 'Pokémon']))

    def test_stop_ends_every_game_asked_for(self):
        phone = self.phone(('Nintendo NES', 'Dr. Mario'), ('Nintendo NES', 'Pokémon'))

        def make(row):
            self.made.append(row['file'])
            raise phone_link.Stopped('stopped')
        self.assertEqual(self.transfer(phone, make=make), 0)
        self.assertEqual((self.made, [told[:2] for told in phone.told if told[0] == 'failed']), (['Dr. Mario'], [('failed', 'Dr. Mario'), ('failed', 'Pokémon')]))

    def test_the_phone_is_told_where_its_game_stands(self):
        phone = self.phone(('Nintendo NES', 'Dr. Mario'))
        said = [{'step': 0, 'lines': ['one']}, {'step': 1, 'lines': []}]

        def make(row):
            threading.Event().wait(2.6)
            return self.make(row)
        self.progress = lambda: said.pop(0) if said else {'step': 1, 'lines': []}
        self.assertEqual(self.transfer(phone, make=make), 1)
        self.assertEqual([told for told in phone.steps if told], [(0, ['one']), (1, [])])

    def test_a_game_taken_back_while_it_is_made_is_not_sent(self):
        phone = self.phone(('Nintendo NES', 'Dr. Mario'))

        def make(row):
            phone.wanted.clear()
            return self.make(row)
        self.assertEqual(self.transfer(phone, make=make), 0)
        self.assertEqual((phone.files, self.left()), ({}, ['nes-0']))

    def test_a_known_phone_is_found_by_its_proof_and_not_by_its_name(self):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as answers:
            answers.bind(('127.0.0.1', 0))
            answers.settimeout(5)

            def reply():
                data, back = answers.recvfrom(100)
                self.assertRegex(data, phone_link.ASK.replace(b'?', b'[?]') + b'[0-9a-f]{32}$')
                asked = data[len(phone_link.ASK):]
                proof = lambda word, address: hmac.new(word.encode(), asked + b'|' + address, hashlib.sha256).hexdigest()
                answers.sendto(b'not json', back)
                for one, proofs in (('phone-1', [proof(WORD, b'127.0.0.1')]), ('elsewhere', [proof(WORD, b'127.0.0.9')]), ('liar', [proof('f' * 32, b'127.0.0.1'), 3]), ('silent', None), ('old', 'x')):
                    answers.sendto(json.dumps({'rr': 3 if one != 'liar' else 9, 'id': one, 'name': one, 'proofs': proofs}).encode(), back)
            thread = threading.Thread(target=reply)
            thread.start()
            known = [phone_link.Phone(one, one, WORD) for one in ('phone-1', 'elsewhere', 'liar', 'silent', 'old')]
            found = phone_link.search(known, seconds=0.5, port=answers.getsockname()[1], targets=[('127.0.0.1', '127.0.0.1')])
            thread.join(5)
        self.assertEqual({one.id: one.token for one in found}, {'phone-1': WORD, 'elsewhere': '', 'liar': '', 'silent': '', 'old': ''})
        self.assertEqual({one.id: one.version for one in found if one.version != phone_link.VERSION}, {'liar': 9})


if __name__ == '__main__':
    unittest.main()
