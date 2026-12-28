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
import unittest
import unittest.mock
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

from retrorecomp import phone_link


WORD = 'c0de' * 8


class FakePhone:
    """What the phone's Calls.java answers (arm64/android/app/check_link.py runs that file itself). `cut`: closes the connection in the middle of a game, that many times; `spoil`: writes a wrong byte, that many times."""

    def __init__(self, code='482915', wanted=()):
        self.code, self.token, self.wanted, self.offered = code, WORD, [list(one) for one in wanted], None
        self.steps, self.files, self.told, self.pieces, self.cut, self.spoil, self.lose, self.full = [], {}, [], {}, 0, 0, 0, False
        self.turn, self.waited, self.later = True, [], set()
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

            def body(self):
                return json.loads(self.rfile.read(int(self.headers['Content-Length'])))

            def asked(self):
                return {'wanted': [{'console': c, 'file': f} for c, f in phone.wanted], 'listed': phone.offered is not None}

            def known(self):
                if self.headers.get('X-Token') == phone.token:
                    return True
                self.answer(401, {})
                return False

            def do_POST(self):
                body = self.body()
                if self.path == '/pair':
                    good = body['code'] == phone.code
                    return self.answer(200 if good else 403, {'id': 'phone-1', 'name': 'Galaxy', 'token': phone.token, 'rr': phone_link.VERSION} if good else {})
                if not self.known():
                    return None
                if self.path == '/games':
                    phone.offered = body['games']
                    phone.wanted += [[row['console'], row['file']] for row in body['games'] if row.get('send') and [row['console'], row['file']] not in phone.wanted and (row['console'], row['file']) not in phone.files]
                    phone.lists = getattr(phone, 'lists', 0) + 1
                    return self.answer(200, self.asked())
                phone.told.append((body['state'], body['file'], body['why']))
                phone.steps.append((body['step'], body['lines']) if 'step' in body else None)
                if body['state'] == 'failed' and [body['console'], body['file']] in phone.wanted:
                    phone.wanted.remove([body['console'], body['file']])
                return self.answer(200, {})

            def do_GET(self):
                if self.known():
                    phone.waited.append('X-Waits' in self.headers)
                    self.answer(200, {'turn': False} if not phone.turn else {'games': [], 'without': [], 'room': 1 << 40, 'contract': 1} if self.path == '/have' else self.asked())

            def do_PUT(self):
                if not self.known():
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
        self.made.append(row['file'])

    @contextlib.contextmanager
    def copy(self, row):
        yield self.root / row['key'] if (self.root / row['key']).is_dir() else None

    def rows(self, **more):
        return [{'key': f'nes-{number}', 'system': 'nes', 'console': 'Nintendo NES', 'file': name, 'title': name, 'ready': True, 'size': 0, **more} for number, name in enumerate(('Dr. Mario', 'Pokémon'))]

    def transfer(self, phone, rows=None, make=None, **more):
        rows = rows or self.rows()
        stop = threading.Event()

        def told(state, row=None, **values):
            self.seen.append((state, row and row['file']))
            if state == 'connected':
                self.addCleanup(stop.set)
        transfer = phone_link.Transfer(self.link(phone), rows if callable(rows) else lambda have, refused: rows, self.copy, make or self.make, told, stop, find=lambda: '127.0.0.1', pause=0.02, lost_seconds=10, progress=getattr(self, 'progress', dict), **more)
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

    def test_what_is_ready_goes_without_a_tick_and_before_what_is_to_be_made(self):
        rows = self.rows()
        self.make(rows[1])
        rows[1].update(send=True, size=9)
        phone = self.phone(('Nintendo NES', 'Dr. Mario'))
        self.assertEqual(self.transfer(phone, rows), 2)
        self.assertEqual([file for _, file in phone.files], ['Pokémon', 'Dr. Mario'])
        self.assertNotIn(('making', 'Pokémon'), self.seen)

    def test_a_game_that_is_ready_during_the_visit_is_offered_then(self):
        lists, phone = [], self.phone(('Nintendo NES', 'Dr. Mario'))

        def rows(have, refused):
            lists.append(sorted(refused))
            found = self.rows()
            if len(lists) > 1:
                found[1].update(send=True, size=9)
            return found

        def make(row):
            self.make(row)
            self.make(self.rows()[1])               # another one, asked for on the computer, is ready
        self.assertEqual(self.transfer(phone, rows, make, version=lambda: len(self.made)), 2)
        self.assertEqual((lists, sorted(file for _, file in phone.files)), ([[], []], ['Dr. Mario', 'Pokémon']))

    def test_a_game_that_failed_is_not_sent_again_during_the_visit(self):
        asked, phone = [], self.phone()

        def rows(have, refused):
            asked.append(set(refused))
            return [{**self.rows()[0], 'send': 'nes-0' not in refused, 'size': 9}]
        self.assertEqual(self.transfer(phone, rows, version=lambda: len(phone.told)), 0)         # its version is not there any more
        self.assertEqual(asked, [set(), {'nes-0'}])

    def test_a_computer_waits_for_its_turn_and_asks_for_it_only_with_something_to_send(self):
        phone = self.phone()
        phone.turn = False
        threading.Timer(0.3, lambda: setattr(phone, 'turn', True)).start()
        self.assertEqual(self.transfer(phone, version=lambda: 1), 0)
        self.assertTrue(phone.waited[0])
        self.assertFalse(phone.waited[-1])
        self.assertEqual(phone.lists, 1)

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
