"""check_link.py: the phone's side of the transfer (src/Calls.java, the very file of the app) run on this computer, against the real retrorecomp/phone_link.py
and against a stranger: what a computer that was not paired can do, and where a file can land. Needs a JDK (javac, java) and org.json, which Android has
and a JDK has not:  RR_JSON_JAR=json-20250517.jar python -B arm64/android/app/check_link.py"""
import contextlib
import hashlib
import http.client
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
from retrorecomp import phone_link  # noqa: E402

HARNESS = r'''
package com.retrorecomp.app;
import java.io.*; import java.util.*; import java.nio.file.*; import org.json.*;
class Harness {
    static final Set<String> without = Collections.synchronizedSet(new LinkedHashSet<>());
    static final Map<String, String> known = Collections.synchronizedMap(new LinkedHashMap<>());
    public static void main(String[] a) throws Exception {
        File root = new File(a[0]);
        Calls c = new Calls(new Calls.Keeper() {
            public String phone() { return "phone-1"; } public String phoneName() { return "Galaxy"; } public List<String> tokens() { synchronized (known) { return new ArrayList<>(known.keySet()); } }
            public void know(String t, String n) { known.put(t, n); } public List<String> addresses() { return List.of(System.getenv().getOrDefault("RR_ADDRESS", "127.0.0.1")); } public void changed() { } public void note(String w, Throwable e) { System.err.println(w + ": " + e); }
            public String app() { return "1.20.0-beta.3"; } public int contract() { return 1; } public List<String> without() { return new ArrayList<>(without); }
            public JSONArray games() throws JSONException {
                JSONArray out = new JSONArray(); File[] all = new File(root, "Games").listFiles();
                if (all != null) for (File console : all) for (File one : console.listFiles(File::isFile)) try {
                    JSONObject card = new JSONObject(new String(Files.readAllBytes(new File(root, "Cards/" + console.getName() + "/" + one.getName() + "/card.json").toPath()), "UTF-8"));
                    out.put(card.put("console", console.getName()).put("file", one.getName()));
                } catch (IOException e) { }
                return out;
            }
        }, root);
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in, "UTF-8"));
        PrintStream out = new PrintStream(System.out, true, "UTF-8");
        for (String l; (l = in.readLine()) != null; ) {
            String[] w = l.split("\t"); Object said = "ok";
            if (w[0].equals("open")) said = c.open(); if (w[0].equals("close")) c.close(); if (w[0].equals("stop")) c.stop(); if (w[0].equals("page")) c.page(w[1].equals("on")); if (w[0].equals("without")) without.add(w[1]); if (w[0].equals("pause")) Calls.pause = Long.parseLong(w[1]); if (w[0].equals("shown")) said = c.number(true); if (w[0].equals("hidden")) c.number(false);
            if (w[0].equals("number")) said = String.valueOf(c.number()); if (w[0].equals("forget")) { known.clear(); c.nobody(); }
            if (w[0].equals("want")) { List<Calls.Offer> take = new ArrayList<>(); for (Calls.Offer o : c.offers()) if (Arrays.asList(w).contains(o.key())) take.add(o); c.want(take); said = take.size(); }
            if (w[0].equals("state")) said = new JSONObject().put("pairs", c.pairs()).put("received", c.received()).put("going", c.going()).put("known", known.size()).put("failed", new JSONArray(c.failed())).put("step", c.step()).put("lines", new JSONArray(c.lines())).put("count", c.count()).put("lists", c.lists()).put("states", new JSONArray(c.offers().stream().map(o -> o.file + ":" + o.state).toList()));
            out.println(said);
        }
        System.exit(0);
    }
}
'''
CONSOLE = 'Nintendo NES'


class LinkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.built = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.built, True)
        jar = os.environ['RR_JSON_JAR']
        (cls.built / 'Harness.java').write_text(HARNESS, encoding='utf-8')
        subprocess.run(['javac', '-encoding', 'UTF-8', '-cp', jar, '-d', str(cls.built), str(HERE / 'src/Calls.java'), str(cls.built / 'Harness.java')], check=True)
        cls.path = os.pathsep.join((str(cls.built), str(Path(jar).resolve())))

    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.top = Path(folder.name)
        self.root = self.top / 'phone/files'
        self.root.mkdir(parents=True)
        (self.root / 'player.json').write_text('mine')
        self.start()

    def start(self):
        log = (self.top / 'log').open('ab')
        self.addCleanup(log.close)
        self.app = subprocess.Popen(['java', '-Xmx64m', '-cp', self.path, 'com.retrorecomp.app.Harness', str(self.root)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, encoding='utf-8')

        def end(app=self.app):
            with contextlib.suppress(OSError):
                app.stdin.close()
            app.wait(10)
            app.stdout.close()
        self.addCleanup(end)
        self.assertEqual(self.do('open'), 'true')

    def do(self, *words):
        self.app.stdin.write('\t'.join(words) + '\n')
        self.app.stdin.flush()
        return self.app.stdout.readline().strip()

    def state(self):
        return json.loads(self.do('state'))

    def link(self, token='', timeout=5):
        return phone_link.Link(phone_link.Phone('phone-1', 'Galaxy', token, '127.0.0.1'), timeout=timeout)

    def paired(self):
        link = self.link()
        link.pair(self.do('shown'))
        return link

    def row(self, file='Duck Hunt', console=CONSOLE, **more):
        return {'key': 'nes:' + file, 'system': 'nes', 'identity': 'x', 'console': console, 'file': file, 'title': file, 'ready': True, 'state': 'new', **more}

    def put(self, link, file='Duck Hunt', part='game', data=b'\x7fELF', digest=None, console=CONSOLE, **heads):
        status = link._call('PUT', f'/file/{phone_link.quote(console, safe="")}/{phone_link.quote(file, safe="")}/{part}', data, {'X-SHA256': digest or hashlib.sha256(data).hexdigest(), **heads})
        return status[0]

    def files(self):
        return sorted(path.relative_to(self.root).as_posix() for path in self.root.rglob('*') if path.is_file())

    def asked(self, link, *files, **row):
        link.offer([self.row(file, **row) for file in files])
        self.assertEqual(self.do('want', *(f'{CONSOLE}/{file}' for file in files)), str(len(files)))

    # --- a computer that was not paired

    def test_a_stranger_gets_nothing_and_leaves_nothing(self):
        self.paired()
        for token in ('', 'f' * 32):
            stranger = self.link(token)
            for call in (stranger.wanted, lambda: stranger.offer([self.row()]), lambda: stranger.tell(CONSOLE, 'Duck Hunt', 'failed'), lambda: self.put(stranger), lambda: self.put(stranger, data=b'x' * 3_000_000)):
                with self.assertRaises(phone_link.Refused):
                    call()
        self.assertEqual((self.files(), self.state()['states']), (['player.json'], []))

    def test_a_number_serves_once_and_only_while_it_is_shown(self):
        with self.assertRaises(phone_link.Refused):
            self.link().pair('')
        with self.assertRaises(phone_link.Refused):
            self.link().pair('null')
        number = self.do('shown')
        self.assertRegex(self.link().pair(number).token, '^[0-9a-f]{32}$')
        self.assertEqual(self.do('number'), 'null')
        with self.assertRaises(phone_link.Refused):
            self.link().pair(number)
        again = self.do('shown')
        self.do('hidden')
        with self.assertRaises(phone_link.Refused):
            self.link().pair(again)
        self.assertEqual(self.state()['pairs'], 1)

    def test_a_number_cannot_be_guessed(self):
        number = self.do('shown')
        with self.assertRaises(phone_link.Refused):
            self.link().pair('')
        with self.assertRaises(phone_link.Refused):             # none is heard for a second after a wrong one, the right one either
            self.link().pair(number)
        time.sleep(1.1)
        self.do('pause', '0')
        for guess in range(9):
            with self.assertRaises(phone_link.Refused):
                self.link().pair(f'{(int(number) + 1 + guess) % 1000000:06d}')
        with self.assertRaises(phone_link.Refused):             # ten wrong ones: this caller is heard no more, right or not
            self.link().pair(number)
        for guess in range(89):
            with self.assertRaises(phone_link.Refused):
                self.link().pair('1')
        self.assertNotEqual(self.do('number'), number)           # a hundred: another number is drawn
        self.link().pair(self.do('number'))

    def test_nobody_is_paired_while_games_come(self):
        link = self.paired()
        self.asked(link, 'Duck Hunt')
        with self.assertRaises(phone_link.Refused):
            self.link().pair(self.do('shown'))
        self.assertEqual(self.put(link), 201)

    def test_only_what_was_ticked_is_taken_and_only_from_the_computer_of_the_page(self):
        first, link = self.paired(), self.paired()
        link.offer([self.row()])
        self.assertEqual((self.put(link), self.files()), (404, ['player.json']))
        self.asked(link, 'Duck Hunt')
        self.assertEqual((self.put(first), first.wanted(), self.files()), (404, {'turn': False}, ['player.json']))
        self.assertEqual((self.put(link, 'Zelda'), self.put(link)), (404, 201))
        self.assertEqual(self.files(), [f'Games/{CONSOLE}/Duck Hunt', 'player.json'])

    def test_forgotten_computers_are_strangers(self):
        link = self.paired()
        self.asked(link, 'Duck Hunt')
        self.do('forget')
        with self.assertRaises(phone_link.Refused):
            self.put(link)

    # --- where a file lands

    def test_no_name_leads_out_of_its_folder(self):
        link = self.paired()
        bad = ['..', '.', '.hidden', '../player.json', '/etc', 'a/b', 'datas', 'x.part', 'a\0b', '', '名' * 90]
        link.offer([self.row(file) for file in bad] + [self.row('Good', console=one) for one in bad])
        self.assertEqual(self.state()['states'], [])
        for name in bad:
            for heads in ({'file': name}, {'console': name, 'file': 'Good'}):
                self.assertEqual(self.put(link, **heads), 404, heads)
        for path in ('/file/../../player.json/x/game', '/file/%252e%252e/player.json/game', '/file/..%2F..%2Fx/player.json/game', '/file/Nintendo%20NES/Duck%20Hunt/../game'):
            self.assertEqual(link._call('PUT', path, b'x', {'X-SHA256': hashlib.sha256(b'x').hexdigest()})[0], 404, path)
        self.assertEqual((self.files(), (self.root / 'player.json').read_text(), sorted(p.name for p in self.top.iterdir())), (['player.json'], 'mine', ['log', 'phone']))

    def test_sizes_have_a_limit(self):
        link = self.paired()
        self.asked(link, 'Duck Hunt')
        self.assertEqual(self.put(link, part='card', data=b'x' * 300_000), 413)
        for length in ('-1', str(2 ** 63 - 1), 'x'):
            with self.assertRaises(phone_link.Lost):
                link._call('PUT', '/file/Nintendo%20NES/Duck%20Hunt/game', b'', {'Content-Length': length, 'X-SHA256': 'x'})
        self.assertEqual((self.put(link, digest='0' * 64), self.files()), (422, ['player.json']))

    def test_the_card_and_the_cover_follow_their_game(self):
        link = self.paired()
        self.asked(link, 'Duck Hunt')
        card = json.dumps({'made': 'm1', 'sha256': hashlib.sha256(b'\x7fELF').hexdigest()}).encode()
        self.assertEqual([self.put(link, part='card', data=card), self.put(link, part='cover', data=b'png')], [201, 201])
        self.assertNotIn(f'Cards/{CONSOLE}/Duck Hunt/card.json', self.files())
        self.assertEqual(self.put(link), 201)
        self.assertEqual(self.files(), [f'Cards/{CONSOLE}/Duck Hunt/card.json', f'Cards/{CONSOLE}/Duck Hunt/cover.png', f'Games/{CONSOLE}/Duck Hunt', 'player.json'])
        self.assertEqual((self.put(link), self.put(link, data=b'other')), (201, 404))        # its « yes » was lost: said again; anything else was not asked for
        self.assertEqual([(one['file'], one['made']) for one in link.have()['games']], [('Duck Hunt', 'm1')])

    def test_the_computer_says_where_the_game_stands(self):
        link = self.paired()
        self.asked(link, 'Duck Hunt', 'Zelda')
        link.tell(CONSOLE, 'Duck Hunt', 'making')
        link.tell(CONSOLE, 'Duck Hunt', 'making', step=1, lines=[f'line {n}' for n in range(60)] + ['é' * 5000])
        now = self.state()
        self.assertEqual((now['step'], len(now['lines']), now['lines'][-1]), (1, 40, 'line 39'))
        link.tell(CONSOLE, 'Duck Hunt', 'making', step=0, lines=['é' * 5000])            # a step never goes back, a line has an end
        self.assertEqual((self.state()['step'], self.state()['lines'][-1]), (1, 'é' * 200))
        link.tell(CONSOLE, 'Duck Hunt', 'making', step=77, lines='x')
        self.assertEqual(self.state()['step'], 2)
        link.tell(CONSOLE, 'Zelda', 'making')
        self.assertEqual((self.state()['step'], self.state()['lines']), (0, []))

    # --- a stranger's noise

    def test_the_app_stands_noise(self):
        self.paired()
        calls = []
        for _ in range(60):
            with contextlib.suppress(OSError):
                calls.append(socket.create_connection(('127.0.0.1', phone_link.PORT), 2))
                calls[-1].sendall(b'POST /pair HTTP/1.1\r\nContent-Length: 8388608\r\n\r\n')
        for one in calls:
            one.close()
        time.sleep(0.5)
        for head in (b'POST /pair HTTP/1.1\r\nContent-Length: 1000\r\n\r\n' + b'[' * 1000, b'GET / HTTP/1.1\r\n' + b'a: b\r\n' * 100, b'x' * 20000, b'\r\n\r\n', b'\xff\0\n\n'):
            with contextlib.suppress(OSError), socket.create_connection(('127.0.0.1', phone_link.PORT), 2) as one:
                one.sendall(head)
                one.recv(10)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as one:
            for data in (b'', b'\xff' * 400, phone_link.ASK, phone_link.ASK + b'z' * 32, b'RETRO-RECOMP PHONE 1?'):
                one.sendto(data, ('127.0.0.1', phone_link.PORT))
        self.assertRegex(self.link().pair(self.do('shown')).token, '^[0-9a-f]{32}$')

    def test_a_silent_call_is_ended(self):
        with socket.create_connection(('127.0.0.1', phone_link.PORT), 2) as one:
            one.settimeout(20)
            began = time.monotonic()
            with contextlib.suppress(OSError):
                for _ in range(40):
                    one.sendall(b'a')
                    time.sleep(0.5)
        self.assertLess(time.monotonic() - began, 14)

    def test_a_call_begun_before_the_page_closed_pairs_nobody(self):
        number = self.do('shown')
        body = json.dumps({'code': number}).encode()
        with socket.create_connection(('127.0.0.1', phone_link.PORT), 2) as one:
            one.sendall(b'POST /pair HTTP/1.1\r\nContent-Length: %d\r\n\r\n' % len(body) + body[:-1])
            time.sleep(0.3)
            self.do('close')
            with contextlib.suppress(OSError):
                one.sendall(body[-1:])
                one.settimeout(3)
                one.recv(100)
        self.assertEqual(self.state()['known'], 0)

    # --- the real computer's side

    def test_a_known_phone_proves_it_is_the_same(self):
        near = [('127.0.0.1', '127.0.0.1')]
        link = self.paired()
        good = phone_link.Phone('phone-1', 'Galaxy', link.phone.token, '127.0.0.1')
        self.assertEqual([(one.id, one.token) for one in phone_link.search([good], targets=near)], [('phone-1', good.token)])
        self.assertEqual([(one.id, one.token) for one in phone_link.search([phone_link.Phone('phone-1', 'Galaxy', 'f' * 32)], targets=near)], [('phone-1', '')])
        self.assertEqual([one.token for one in phone_link.search(targets=near)], [''])

    def test_an_answer_passed_on_by_another_proves_nothing(self):
        """A stranger at 127.0.0.2 asks the real phone the computer's own question and gives its answer as his."""
        link = self.paired()
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as thief, socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as asks:
            thief.bind(('127.0.0.2', phone_link.PORT + 5))
            thief.settimeout(5)
            asks.settimeout(5)

            def pass_on():
                data, back = thief.recvfrom(200)
                asks.sendto(data, ('127.0.0.1', phone_link.PORT))
                thief.sendto(asks.recv(8192), back)
            thread = threading.Thread(target=pass_on)
            thread.start()
            found = phone_link.search([link.phone], port=phone_link.PORT + 5, targets=[('127.0.0.1', '127.0.0.2')])
            thread.join(6)
        self.assertEqual([(one.id, one.address, one.token) for one in found], [('phone-1', '127.0.0.2', '')])

    def test_games_made_and_sent_by_the_real_computer(self):
        link, made = self.paired(), []

        def make(row):
            made.append(row['file'])
            if len(made) == 1:                                  # the app goes and comes back, while the first is made
                self.do('close')
                self.do('open')

        @contextlib.contextmanager
        def copy(row):
            folder = self.top / row['file']
            folder.mkdir(exist_ok=True)
            data = b'\x7fELF' + row['file'].encode() * 300_000
            (folder / row['file']).write_bytes(data)
            (folder / 'card.json').write_text(json.dumps({'file': row['file'], 'sha256': hashlib.sha256(data).hexdigest()}), encoding='utf-8')
            yield folder
        stop, rows = threading.Event(), [self.row('Duck Hunt'), self.row('Pokémon – été'), self.row('Not ticked')]
        with patch.object(phone_link, '_targets', return_value=[('127.0.0.1', '127.0.0.1')]):
            transfer = phone_link.Transfer(link, lambda have, refused: rows, copy, make, stop=stop, pause=0.1)
            out = []
            thread = threading.Thread(target=lambda: out.append(transfer.run()), daemon=True)
            thread.start()
            for _ in range(100):
                if self.state()['states']:
                    break
                time.sleep(0.05)
            self.assertEqual(self.do('want', f'{CONSOLE}/Duck Hunt', f'{CONSOLE}/Pokémon – été'), '2')
            for _ in range(200):
                if not self.state()['going']:
                    break
                time.sleep(0.1)
            time.sleep(0.3)
            stop.set()
            thread.join(10)
        self.assertEqual((out, self.state()['received'], self.state()['failed'], made), ([2], 2, [], ['Duck Hunt', 'Pokémon – été']))
        self.assertEqual([file for file in self.files() if file.startswith('Games')], [f'Games/{CONSOLE}/Duck Hunt', f'Games/{CONSOLE}/Pokémon – été'])

    # --- what comes without a tick

    def test_what_the_computer_sends_is_wanted_without_a_tick_and_stop_leaves_it_for_the_next_visit(self):
        link = self.paired()
        answer = link.offer([self.row(send=True), self.row('Zelda', tick=True), self.row('Later', ready=False, send=True)])
        self.assertEqual(([one['file'] for one in answer['wanted']], self.state()['count']), (['Duck Hunt'], 1))
        self.do('stop')
        self.assertEqual(link.offer([self.row(send=True)])['wanted'], [])
        self.do('close')
        self.do('open')
        self.assertFalse(link.wanted()['listed'])
        self.assertEqual([one['file'] for one in link.offer([self.row(send=True)])['wanted']], ['Duck Hunt'])
        self.assertEqual(self.put(link), 201)

    def test_a_new_list_adds_and_takes_back_what_is_sent_and_never_what_was_ticked(self):
        link = self.paired()
        self.asked(link, 'Zelda')
        self.assertEqual([one['file'] for one in link.offer([self.row(send=True), self.row('Zelda')])['wanted']], ['Zelda', 'Duck Hunt'])
        self.assertEqual([one['file'] for one in link.offer([self.row('Mario', send=True), self.row('Zelda')])['wanted']], ['Zelda', 'Mario'])
        self.assertEqual((self.state()['count'], self.state()['lists']), (2, 3))
        self.assertEqual((self.put(link), self.put(link, 'Mario'), self.put(link, 'Zelda')), (404, 201, 201))
        self.assertEqual((self.state()['received'], self.state()['going']), (2, False))
        link.offer([self.row('Zelda'), self.row('Mario')])
        self.assertEqual(self.state()['received'], 2, 'nothing new comes: the bar still says what came')

    def test_two_computers_have_their_turn_and_none_under_the_page(self):
        first, second = self.paired(), self.paired()            # the last one paired is the one of the page
        first.waits = second.waits = True
        self.assertEqual(first.have(), {'turn': False})
        second.offer([self.row(send=True)])
        self.assertEqual(first.have(), {'turn': False}, 'a game comes')
        self.assertEqual(self.put(second), 201)
        self.do('page', 'on')
        self.assertEqual(first.have(), {'turn': False}, 'its games are on the page')
        self.do('page', 'off')
        self.assertEqual(first.have()['room'] > 0, True)
        second.waits = False
        first.offer([])
        self.assertEqual(second.wanted(), {'turn': False})
        first.waits = False
        self.assertIn('wanted', first.wanted())

    def test_the_phone_says_what_it_holds_and_what_was_deleted_there(self):
        link = self.paired()
        self.do('without', 'nes:abc')
        have = link.have()
        self.assertEqual((have['games'], have['without'], have['contract'], have['app']), ([], ['nes:abc'], 1, '1.20.0-beta.3'))

    def test_the_saves_take_the_name_the_new_version_looks_for(self):
        link, dump = self.paired(), 'a1b2c3d4e5f6' + '0' * 52
        datas = self.root / f'Games/{CONSOLE}/datas'
        for path, text in ((f'games/Sonic-{dump[:12]}/Sonic.srm', 'one'), (f'games/Sonic-{dump[:12]}.sav', 'two'), (f'saves/Sonic!-{dump[:12]}.rrsram', 'three'), ('games/Sonic-ffffffffffff.sav', 'another dump'), (f'states/Sonic-{dump[:12]}.rrstate', 'old'), (f'states/Sonic_the_Hedgehog-{dump[:12]}.rrstate', 'there')):
            (datas / path).parent.mkdir(parents=True, exist_ok=True)
            (datas / path).write_text(text)
        for number, names in enumerate((['Sonic', 'Sonic!'], ['Sonic_the_Hedgehog', 'Sonic the Hedgehog'])):
            data = b'\x7fELF' + bytes([number])
            link.offer([self.row(identity=dump, send=True)])
            self.put(link, part='card', data=json.dumps({'saves': names}).encode())
            (self.root / f'Games/{CONSOLE}/Duck Hunt').unlink(missing_ok=True)       # Java on Windows renames over no file; a phone does
            self.assertEqual(self.put(link, data=data), 201)
        self.assertEqual({path.relative_to(datas).as_posix(): path.read_text() for path in datas.rglob('*') if path.is_file()}, {
            f'games/Sonic_the_Hedgehog-{dump[:12]}/Sonic_the_Hedgehog.srm': 'one', f'games/Sonic_the_Hedgehog-{dump[:12]}.sav': 'two', f'saves/Sonic the Hedgehog-{dump[:12]}.rrsram': 'three',
            'games/Sonic-ffffffffffff.sav': 'another dump', f'states/Sonic-{dump[:12]}.rrstate': 'old', f'states/Sonic_the_Hedgehog-{dump[:12]}.rrstate': 'there'})

    def test_a_computer_of_another_version_is_answered(self):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as one:
            one.settimeout(5)
            for version in (1, 77):
                one.sendto(b'RETRO-RECOMP PHONE %d? ' % version + b'0' * 32, ('127.0.0.1', phone_link.PORT))
                self.assertEqual(json.loads(one.recv(8192))['rr'], phone_link.VERSION)

    def test_a_phone_that_is_gone_is_told_nothing(self):
        """Its address may be another's now: no word is said there before a new proof."""
        link = self.paired()
        transfer = phone_link.Transfer(link, lambda have, refused: [], None, None, find=lambda: None, pause=0.05, lost_seconds=0.5)
        self.do('close')
        with self.assertRaises(phone_link.Lost):
            transfer._patiently(link.wanted)
        with socket.create_server(('127.0.0.1', phone_link.PORT)) as other:
            other.settimeout(1)
            with self.assertRaises(phone_link.Lost):
                transfer._patiently(link.wanted)
            with self.assertRaises(TimeoutError):
                other.accept()


if __name__ == '__main__':
    unittest.main()
