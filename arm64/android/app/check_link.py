"""check_link.py: the phone's side of the transfer (src/Calls.java, the very file of the app) run on this computer, against the real retrorecomp/phone_link.py
and against a stranger: what a computer that was not paired can do, and where a file can land. Needs a JDK (javac, java) and org.json, which Android has
and a JDK has not:  RR_JSON_JAR=json-20250517.jar python -B arm64/android/app/check_link.py"""
import contextlib
import hashlib
import http.client
import json
import os
import re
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
    static volatile String look = "";
    static final Map<String, String> known = Collections.synchronizedMap(new LinkedHashMap<>());
    static boolean over(File from, File to) { try { Files.move(from.toPath(), to.toPath(), StandardCopyOption.REPLACE_EXISTING); return true; } catch (IOException e) { return false; } }
    public static void main(String[] a) throws Exception {
        File root = new File(a[0]);
        Calls c = new Calls(new Calls.Keeper() {
            public String phone() { return "phone-1"; } public String phoneName() { return "Galaxy"; } public List<String> tokens() { synchronized (known) { return new ArrayList<>(known.keySet()); } }
            public void know(String t, String n) { known.put(t, n); } public List<String> addresses() { return List.of(System.getenv().getOrDefault("RR_ADDRESS", "127.0.0.1")); } public void changed() { } public void note(String w, Throwable e) { System.err.println(w + ": " + e); }
            public String app() { return "1.20.0-beta.3"; } public int contract() { return 1; } public void look(String colours) { look = colours; }
            public JSONObject card(String console, String file) {
                if (!new File(root, "Games/" + console + "/" + file).isFile()) return null;
                try { return new JSONObject(new String(Files.readAllBytes(new File(root, "Cards/" + console + "/" + file + "/card.json").toPath()), "UTF-8")); } catch (Exception e) { return new JSONObject(); }
            }
            public List<String> files(String console) { File[] all = new File(root, "Games/" + console).listFiles(File::isFile); List<String> out = new ArrayList<>(); if (all != null) for (File one : all) out.add(one.getName()); return out; }
        }, root);
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in, "UTF-8"));
        PrintStream out = new PrintStream(System.out, true, "UTF-8");
        for (String l; (l = in.readLine()) != null; ) {
            String[] w = l.split("\t"); Object said = "ok";
            if (w[0].equals("open")) said = c.open(); if (w[0].equals("close")) c.close(); if (w[0].equals("stop")) c.stop(); if (w[0].equals("pause")) Calls.pause = Long.parseLong(w[1]); if (w[0].equals("shown")) said = c.number(true); if (w[0].equals("hidden")) c.number(false);
            if (w[0].equals("number")) said = String.valueOf(c.number()); if (w[0].equals("forget")) { known.clear(); c.nobody(); }
            if (w[0].equals("want")) { List<Calls.Offer> take = new ArrayList<>(); for (Calls.Offer o : c.offers()) if (Arrays.asList(w).contains(o.key())) take.add(o); c.want(take); said = take.size(); }
            if (w[0].equals("look")) said = look;
            if (w[0].equals("state")) said = new JSONObject().put("pairs", c.pairs()).put("received", c.received()).put("going", c.going()).put("known", known.size()).put("failed", new JSONArray(c.failed())).put("step", c.step()).put("lines", new JSONArray(c.lines())).put("count", c.count()).put("lists", c.lists()).put("states", new JSONArray(c.offers().stream().map(o -> o.file + ":" + o.state + (o.tick ? ":ticked" : "") + (o.ready ? "" : ":no") + (o.place.equals(o.file) ? "" : ":" + o.place)).toList()));
            out.println(said);
        }
        System.exit(0);
    }
}
'''
CONSOLE = 'Nintendo NES'


def dump(name):
    return hashlib.sha256(name.encode()).hexdigest()


def card(file, data=b'\x7fELF', made='m1', converted=5, **more):
    return json.dumps({'identity': dump(file), 'made': made, 'sha256': hashlib.sha256(data).hexdigest(), 'converted': converted, **more}).encode()


class LinkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.built = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.built, True)
        jar = os.environ['RR_JSON_JAR']
        (cls.built / 'Harness.java').write_text(HARNESS, encoding='utf-8')
        source = (HERE / 'src/Calls.java').read_text(encoding='utf-8')
        if os.name == 'nt':                 # a phone renames over the file that is there; Java on Windows does not
            source = re.sub(r'\b(\w+)\.renameTo\(', r'Harness.over(\1, ', source)
        (cls.built / 'Calls.java').write_text(source, encoding='utf-8')
        saves = (HERE / 'src/Saves.java').read_text(encoding='utf-8')
        (cls.built / 'Saves.java').write_text(saves.replace('made.renameTo(what)', 'Harness.over(made, what)') if os.name == 'nt' else saves, encoding='utf-8')
        subprocess.run(['javac', '-encoding', 'UTF-8', '-cp', jar, '-d', str(cls.built), str(cls.built / 'Calls.java'), str(cls.built / 'Saves.java'), str(cls.built / 'Harness.java')], check=True)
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
        return {'key': 'nes:' + file, 'system': 'nes', 'identity': dump(file), 'console': console, 'file': file, 'title': file, 'ready': True, 'made': 'm1', 'size': 0, 'sha256': '', 'converted': 0, 'contract': 1, **more}

    def put(self, link, file='Duck Hunt', part='game', data=b'\x7fELF', digest=None, console=CONSOLE, **heads):
        status = link._call('PUT', f'/file/{phone_link.quote(console, safe="")}/{phone_link.quote(file, safe="")}/{part}', data, {'X-SHA256': digest or hashlib.sha256(data).hexdigest(), **heads})
        return status[0]

    def files(self):
        return sorted(path.relative_to(self.root).as_posix() for path in self.root.rglob('*') if path.is_file())

    def asked(self, link, *files, **row):
        link.offer([self.row(file, **row) for file in files])
        self.assertEqual(self.do('want', *(f'{CONSOLE}/{file}' for file in files)), str(len(files)))

    # --- a computer that was not paired

    # --- the computer's colours

    COLOURS = {name: number * 1000 for number, name in enumerate(phone_link.COLOURS)}

    def look(self):
        said = self.do('look')
        return json.loads(said) if said else None

    def test_the_colours_of_the_computer_come_with_its_list_and_again_when_they_change(self):
        link, now, stop = self.paired(), [phone_link.theme('custom', self.COLOURS)], threading.Event()
        transfer = phone_link.Transfer(link, lambda: [self.row()], None, None, stop=stop, pause=0.05, theme=lambda: now[0])
        thread = threading.Thread(target=transfer.run, daemon=True)
        thread.start()
        self.addCleanup(lambda: (stop.set(), thread.join(10)))

        def wait(name):
            for _ in range(200):
                if (self.look() or {}).get('name') == name:
                    return self.look()['colours']
                time.sleep(0.05)
            self.fail(name)
        self.assertEqual(wait('custom'), self.COLOURS)
        now[0] = phone_link.theme('lava', {**self.COLOURS, 'gold': 0xFFFFFF, 'more': 5})
        self.assertEqual(wait('lava'), {**self.COLOURS, 'gold': 0xFFFFFF})
        self.assertEqual(self.state()['states'], ['Duck Hunt:new'], 'the list is there as before')

    def test_colours_that_are_not_twelve_colours_are_left_there(self):
        link, good = self.paired(), {'name': 'ocean', 'colours': self.COLOURS}
        link.offer([], good)
        kept = self.do('look')
        for wrong in (None, 5, [], {}, {'colours': None}, {'colours': []}, {'name': 'x', 'colours': {**self.COLOURS, 'gold': -1}}, {'colours': {**self.COLOURS, 'gold': 0x1000000}},
                      {'colours': {**self.COLOURS, 'text': '#FFFFFF'}}, {'colours': {**self.COLOURS, 'text': 1.5}}, {'colours': {**self.COLOURS, 'text': None}}, {'colours': {**self.COLOURS, 'text': True}},
                      {'colours': {name: 1 for name in phone_link.COLOURS[1:]}}, {'colours': {**self.COLOURS, 'text': 1 << 40}}):
            self.assertEqual(link._call('POST', '/games', {'pc': 'PC', 'games': [self.row()], 'theme': wrong})[0], 200)
            self.assertEqual((self.do('look'), self.state()['states']), (kept, ['Duck Hunt:new']), wrong)
        link.offer([self.row()])                    # a computer that says none: the last ones stay
        self.assertEqual(self.do('look'), kept)
        link.offer([], {'name': 'My own <words>', 'colours': {**self.COLOURS, 'gold': 7}})
        self.assertEqual((self.look()['name'], self.look()['colours']['gold']), ('', 7))

    def test_colours_from_a_stranger_or_from_another_computer_are_not_worn(self):
        first = self.paired()
        first.offer([self.row()], {'name': 'ocean', 'colours': self.COLOURS})
        kept = self.do('look')
        with self.assertRaises(phone_link.Refused):
            self.link('0' * 32).offer([], {'name': 'lava', 'colours': self.COLOURS})
        self.assertEqual(self.do('look'), kept)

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
        self.assertEqual((self.put(first), first.wanted(), self.files()), (404, {'wanted': [], 'listed': True}, ['player.json']))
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
        self.assertEqual([self.put(link, part='card', data=card('Duck Hunt')), self.put(link, part='cover', data=b'png')], [201, 201])
        self.assertEqual((list(link.wanted()['parts']), self.put(link, part='console', data=b'clear'), self.put(link, part='poster', data=b'x')), (['console'], 201, 404))
        self.assertNotIn(f'Cards/{CONSOLE}/Duck Hunt/card.json', self.files())
        self.assertEqual(self.put(link), 201)
        self.assertEqual(self.files(), [f'Cards/{CONSOLE}/Duck Hunt/card.json', f'Cards/{CONSOLE}/Duck Hunt/console.png', f'Cards/{CONSOLE}/Duck Hunt/cover.png', f'Games/{CONSOLE}/Duck Hunt', 'player.json'])
        self.assertEqual((self.put(link), self.put(link, data=b'other')), (201, 404))        # its « yes » was lost: said again; anything else was not asked for
        link.offer([self.row(), self.row('Zelda')])
        self.assertEqual(self.state()['states'], ['Duck Hunt:same', 'Zelda:new'])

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
            transfer = phone_link.Transfer(link, lambda: rows, copy, make, stop=stop, pause=0.1)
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

    # --- what a list says of the games that are here

    def here(self, link, file, **said):
        """A game that came from the computer."""
        self.asked(link, file)
        self.assertEqual((self.put(link, file, 'card', card(file, **said)), self.put(link, file)), (201, 201))

    def test_what_is_new_what_is_newer_and_what_is_the_same(self):
        link, sha = self.paired(), hashlib.sha256(b'\x7fELF').hexdigest()
        self.here(link, 'Duck Hunt')
        for row, said in (({'made': 'm1'}, 'same'), ({'made': 'm2'}, 'update'),                                                     # it would have to be made again: never ticked by itself
                          ({'size': 9, 'sha256': sha, 'made': 'm2'}, 'same'), ({'size': 9, 'sha256': 'n', 'converted': 9}, 'update:ticked'), ({'size': 9, 'sha256': 'n', 'converted': 1}, 'update'),
                          ({'contract': 2, 'made': 'm1'}, 'same:no')):
            with self.subTest(row):
                link.offer([self.row(**row)])
                self.assertEqual(self.state()['states'], ['Duck Hunt:' + said])

    def test_a_game_is_known_by_its_dump_and_never_takes_the_place_of_another(self):
        link = self.paired()
        self.here(link, 'Duck Hunt')
        link.offer([self.row('Duck Hunt (World)', identity=dump('Duck Hunt'), size=9, sha256='n', converted=9), self.row(identity=dump('a hack')), self.row('Zelda')])
        self.assertEqual(self.state()['states'], ['Duck Hunt (World):update:ticked:Duck Hunt', 'Duck Hunt:new:Duck Hunt (2)', 'Zelda:new'])
        self.do('want', f'{CONSOLE}/Duck Hunt', f'{CONSOLE}/Zelda')
        self.assertEqual((self.put(link, data=b'\x7fELF hack'), self.put(link, 'Zelda')), (201, 201))
        self.assertEqual([(self.root / f'Games/{CONSOLE}' / name).read_bytes() for name in ('Duck Hunt', 'Duck Hunt (2)')], [b'\x7fELF', b'\x7fELF hack'])

    def test_a_newer_version_takes_the_place_of_the_one_that_is_here(self):
        link, newer = self.paired(), b'\x7fELF newer'
        self.here(link, 'Duck Hunt')
        link.offer([self.row(size=9, sha256=hashlib.sha256(newer).hexdigest(), converted=9)])
        self.do('want', f'{CONSOLE}/Duck Hunt')
        self.assertEqual((self.put(link, part='card', data=card('Duck Hunt', newer, converted=9)), self.put(link, data=newer)), (201, 201))
        link.offer([self.row(size=9, sha256=hashlib.sha256(newer).hexdigest(), converted=9)])
        self.assertEqual((self.state()['states'], (self.root / f'Games/{CONSOLE}/Duck Hunt').read_bytes()), (['Duck Hunt:same'], newer))

    def test_a_new_list_comes_while_the_page_is_open_and_takes_nothing_back(self):
        link = self.paired()
        self.asked(link, 'Zelda')
        self.assertEqual([one['file'] for one in link.offer([self.row(size=9), self.row('Zelda')])['wanted']], ['Zelda'])
        self.assertEqual((self.state()['lists'], self.state()['count'], self.put(link, 'Zelda')), (2, 1, 201))

    # --- the word both keep

    def test_the_word_is_never_said_and_a_call_overheard_cannot_be_said_again(self):
        link, heard = self.paired(), []
        call = http.client.HTTPConnection.putheader

        def listen(connection, name, *values):
            heard.append((name, *values))
            return call(connection, name, *values)
        with patch.object(http.client.HTTPConnection, 'putheader', listen):
            self.asked(link, 'Duck Hunt')
            link.wanted()
        self.assertNotIn(link.phone.token, repr(heard))
        proof = [values for name, values in heard if name == 'X-Proof'][-1]
        for path, heads in (('/wanted', {'X-Proof': proof}), ('/wanted', {'X-Proof': f"{int(proof.split()[0]) + 1} {proof.split()[1]}"}), ('/wanted', {})):
            connection = http.client.HTTPConnection('127.0.0.1', phone_link.PORT, timeout=5)
            connection.request('GET', path, headers={'X-Pc': phone_link.pc_of(link.phone.token), **heads})
            answer = connection.getresponse()
            self.assertEqual((answer.status, json.loads(answer.read())['known']), (401, True))
            connection.close()
        self.assertEqual(self.put(link), 201)

    def test_a_proof_holds_for_its_own_call_only(self):
        link = self.paired()
        self.asked(link, 'Duck Hunt')
        real = link._proof
        for change in (lambda method, path, digest: real(method, path + '/', digest), lambda method, path, digest: real('GET', path, digest), lambda method, path, digest: real(method, path, '0' * 64)):
            with patch.object(link, '_proof', change), self.assertRaises(phone_link.Lost):
                self.put(link)
        self.assertEqual((self.files(), self.put(link)), (['player.json'], 201))

    def test_the_page_opened_again_asks_for_new_proofs(self):
        link = self.paired()
        self.asked(link, 'Duck Hunt')
        before = link.nonce
        self.do('close')
        self.do('open')
        self.assertFalse(link.wanted()['listed'])
        self.assertNotEqual(link.nonce, before)
        again = self.link(link.phone.token)             # the converter was started again, the page stayed
        self.assertTrue(again.wanted() and again.nonce == link.nonce and again.number > link.number)

    def test_the_saves_take_the_name_the_new_version_looks_for(self):
        link, start = self.paired(), dump('Duck Hunt')[:12]
        datas = self.root / f'Games/{CONSOLE}/datas'
        for path, text in ((f'games/Sonic-{start}/Sonic.srm', 'one'), (f'games/Sonic-{start}.sav', 'two'), (f'saves/Sonic!-{start}.rrsram', 'three'), ('games/Sonic-ffffffffffff.sav', 'another dump'), (f'states/Sonic-{start}.rrstate', 'old'), (f'states/Sonic_the_Hedgehog-{start}.rrstate', 'there')):
            (datas / path).parent.mkdir(parents=True, exist_ok=True)
            (datas / path).write_text(text)
        for number, names in enumerate((['Sonic', 'Sonic!'], ['Sonic_the_Hedgehog', 'Sonic the Hedgehog'])):
            data = b'\x7fELF' + bytes([number])
            link.offer([self.row(size=9, sha256=str(number), converted=number)])
            self.do('want', f'{CONSOLE}/Duck Hunt')
            self.put(link, part='card', data=card('Duck Hunt', saves=names))
            self.assertEqual(self.put(link, data=data), 201)
        self.assertEqual({path.relative_to(datas).as_posix(): path.read_text() for path in datas.rglob('*') if path.is_file()}, {
            f'games/Sonic_the_Hedgehog-{start}/Sonic_the_Hedgehog.srm': 'one', f'games/Sonic_the_Hedgehog-{start}.sav': 'two', f'saves/Sonic the Hedgehog-{start}.rrsram': 'three',
            'games/Sonic-ffffffffffff.sav': 'another dump', f'states/Sonic-{start}.rrstate': 'old', f'states/Sonic_the_Hedgehog-{start}.rrstate': 'there'})

    def test_a_game_deleted_and_back_under_another_title_finds_its_saves(self):
        link, start, console = self.paired(), dump('Duck Hunt')[:12], self.root / f'Cards/{CONSOLE}'
        save = self.root / f'Games/{CONSOLE}/datas/games/Duck-{start}.sav'
        save.parent.mkdir(parents=True)
        save.write_text('mine')
        (console / 'Duck').mkdir(parents=True)              # Library.delete: the card stays under this name
        (console / 'Duck/former.json').write_bytes(card('Duck Hunt', saves=['Duck', 'Duck']))
        self.here(link, 'Duck Hunt', saves=['Duck_Hunt', 'Duck Hunt'])
        self.assertEqual(([path.name for path in save.parent.iterdir()], (console / 'Duck/former.json').exists()), ([f'Duck_Hunt-{start}.sav'], False))

    def test_a_name_that_waits_for_its_game_is_left_to_it(self):
        """A copy brought back the saves of « Duck » before its game: another dump of that name goes beside, and the first one still finds them, under a new title too."""
        link, start, console = self.paired(), dump('Duck Hunt')[:12], self.root / f'Cards/{CONSOLE}'
        save = self.root / f'Games/{CONSOLE}/datas/games/Duck-{start}.sav'
        save.parent.mkdir(parents=True)
        save.write_text('mine')
        (console / 'Duck').mkdir(parents=True)
        (console / 'Duck/former.json').write_bytes(card('Duck Hunt', saves=['Duck', 'Duck']))
        link.offer([self.row('Duck', identity='f' * 64)])
        self.assertEqual(self.state()['states'], ['Duck:new:Duck (2)'])
        self.do('want', f'{CONSOLE}/Duck')
        self.put(link, 'Duck', part='card', data=card('Duck', identity='f' * 64, saves=['Duck', 'Duck']))
        self.assertEqual(self.put(link, 'Duck'), 201)
        self.assertTrue((console / 'Duck/former.json').is_file())
        self.here(link, 'Duck Hunt', saves=['Duck_Hunt', 'Duck Hunt'])
        self.assertEqual([path.name for path in save.parent.iterdir()], [f'Duck_Hunt-{start}.sav'])

    def test_the_phone_says_which_game_it_wants(self):
        link = self.paired()
        self.asked(link, 'Duck Hunt')
        self.assertEqual(link.wanted()['wanted'], [{'console': CONSOLE, 'file': 'Duck Hunt', 'identity': dump('Duck Hunt')}])

    def test_a_computer_of_another_version_is_answered(self):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as one:
            one.settimeout(5)
            for version in (1, 77):
                one.sendto(b'RETRO-RECOMP PHONE %d? ' % version + b'0' * 32, ('127.0.0.1', phone_link.PORT))
                self.assertEqual(json.loads(one.recv(8192))['rr'], phone_link.VERSION)

    def test_a_phone_that_is_gone_is_told_nothing(self):
        """Its address may be another's now: no word is said there before a new proof."""
        link = self.paired()
        transfer = phone_link.Transfer(link, lambda: [], None, None, find=lambda: None, pause=0.05, lost_seconds=0.5)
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
