"""check_saves.py: the copy of the player's saves (src/Saves.java, the very file of the app) run on this computer: out of one phone and back into another, a file that lies, a phone
that is full, an app killed at every step. Needs what check_link.py needs:  RR_JSON_JAR=json-20250517.jar python -B arm64/android/app/check_saves.py"""
import hashlib
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
HARNESS = r'''
package com.retrorecomp.app;
import java.io.*; import java.util.*; import java.nio.file.*; import org.json.*;
class SavesHarness {
    static long room = Long.MAX_VALUE;
    static long room(File root) { return room; }
    static boolean over(File from, File to) { try { Files.move(from.toPath(), to.toPath(), StandardCopyOption.REPLACE_EXISTING); return true; } catch (IOException e) { return false; } }
    static final Map<String, String> machines = Map.of("Nintendo NES", "nes", "Amstrad CPC", "cpc", "Master System", "sms", "PC Engine", "pce", "MSX", "msx");
    public static void main(String[] a) throws Exception {
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in, "UTF-8"));
        PrintStream out = new PrintStream(System.out, true, "UTF-8");
        for (String l; (l = in.readLine()) != null; ) {
            String[] w = l.split("\t", -1); Object said = "ok";
            Saves s = new Saves(new File(w[1]), machines::get);
            try {
                if (w[0].equals("room")) room = Long.parseLong(w[2]);
                if (w[0].equals("mend")) s.mend();
                if (w[0].equals("halt")) { int at = Integer.parseInt(w[2]); Saves.step = n -> { if (n == at) Runtime.getRuntime().halt(7); }; out.println("ok"); continue; }
                if (w[0].equals("copy")) try (OutputStream to = new FileOutputStream(w[2])) {
                    long most = Long.parseLong(w[4]);
                    Saves.Made made = s.copy(new FilterOutputStream(to) { long all; @Override public void write(int b) throws IOException { write(new byte[] {(byte)b}, 0, 1); } @Override public void write(byte[] b, int at, int n) throws IOException { if ((all += n) > most) throw new IOException("no space left"); out.write(b, at, n); } }, new JSONObject(w[3]), "1.0");
                    said = made == null ? "nothing" : made.games + " " + made.bytes + (made.disk ? " disk" : "");
                }
                if (w[0].equals("check")) s.check(new File(w[2]));
                if (w[0].equals("any")) said = s.any();
                if (w[0].equals("speak")) s.speak(w[2], w[3]);
                if (w[0].equals("follow")) said = s.follow(w[2], w[3], w[4], Arrays.asList(w[5].split(";")), () -> !w[6].equals("no"));
                if (w[0].equals("open") || w[0].equals("bring")) {
                    File here = new File(w[1] + ".fetched");
                    Saves.Plan p;
                    try (InputStream f = new FileInputStream(w[2])) { Saves.fetch(f, here, room); p = s.open(here); } finally { here.delete(); }
                    JSONObject games = new JSONObject();
                    for (Saves.Kept k : p.games) games.put(k.id(), k.title + "|" + new String[] {"new", "same", "other"}[k.state] + (k.present ? "" : "|waits"));
                    said = new JSONObject().put("games", games).put("new", new JSONArray(p.newSettings)).put("other", new JSONArray(p.otherSettings)).put("waiting", p.waiting());
                    if (w[0].equals("bring")) {
                        int at = Integer.parseInt(w[5]); boolean halt = w[6].equals("halt");
                        Saves.step = n -> { if (n == at) { if (halt) Runtime.getRuntime().halt(7); throw new IllegalStateException("at " + n); } };
                        JSONObject[] player = {null};
                        Saves.Back back = s.bring(p, new HashSet<>(Arrays.asList(w[3].split(";"))), new HashSet<>(Arrays.asList(w[4].split(";"))), one -> player[0] = one);
                        said = ((JSONObject)said).put("player", player[0]).put("back", back.games).put("settings", back.settings);
                    }
                }
            } catch (Saves.Refused e) { said = "refused " + e.word + " " + e.getMessage(); }
            catch (Throwable e) { said = "threw " + e; }
            Saves.step = n -> { };
            out.println(String.valueOf(said).replace('\n', ' '));
        }
    }
}
'''
NES, CPC, PCE, MSX = 'Nintendo NES', 'Amstrad CPC', 'PC Engine', 'MSX'
ONE, TWO, THREE = (hashlib.sha256(name).hexdigest() for name in (b'one', b'two', b'three'))


def fnv(text, start):
    for byte in text.encode():
        start = (start ^ byte) * 0x100000001b3 % 2 ** 64
    return f'g{start:016x}'


def resume(root, path):
    """The name of a game's « Resume last session » (rrhk_resume.inc)."""
    return fnv(f'{Path(root).as_posix()}/Games/{path}'.lower(), 0xcbf29ce484222325)


def framing(file):
    """That of its picture's framing (rrhk_profile_switch.inc, rrhk_game_key)."""
    return fnv(file, 1469598103934665603)


class SavesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.built = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.built, True)
        jar = os.environ['RR_JSON_JAR']
        for name in ('Saves', 'Calls'):
            source = (HERE / f'src/{name}.java').read_text(encoding='utf-8').replace('root.getUsableSpace()', 'SavesHarness.room(root)')
            if os.name == 'nt':                 # a phone renames over the file that is there; Java on Windows does not
                source = source.replace('made.renameTo(what)', 'SavesHarness.over(made, what)').replace('part.renameTo(at)', 'SavesHarness.over(part, at)')
            (cls.built / f'{name}.java').write_text(source, encoding='utf-8')
        (cls.built / 'SavesHarness.java').write_text(HARNESS, encoding='utf-8')
        subprocess.run(['javac', '-encoding', 'UTF-8', '-cp', jar, '-d', str(cls.built), *(str(cls.built / f'{name}.java') for name in ('Saves', 'Calls', 'SavesHarness'))], check=True)
        cls.run_with = ['java', '-Xmx96m', '-cp', os.pathsep.join((str(cls.built), str(Path(jar).resolve()))), 'com.retrorecomp.app.SavesHarness']

    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.top = Path(folder.name)
        self.app = None
        self.zip = self.top / 'saves.zip'

    def do(self, *words):
        if self.app is None or self.app.poll() is not None:
            self.app = subprocess.Popen(self.run_with, stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding='utf-8')
            for pipe in (self.app.stdin, self.app.stdout):
                self.addCleanup(pipe.close)
            self.addCleanup(self.app.wait)
            self.addCleanup(self.app.kill)
        self.app.stdin.write('\t'.join(str(word) for word in words) + '\n')
        self.app.stdin.flush()
        said = self.app.stdout.readline().strip()
        return json.loads(said) if said.startswith('{') else said

    # --- phones

    def phone(self, name, files, **cards):
        """`cards`: file name -> (console, dump, title, [names of its saves], here)."""
        root = self.top / name
        root.mkdir(parents=True, exist_ok=True)
        for path, text in files.items():
            place = root / 'Games' / path
            place.parent.mkdir(parents=True, exist_ok=True)
            place.write_bytes(text if isinstance(text, bytes) else text.encode())
        for file, (console, dump, title, names, here) in cards.items():
            card = root / 'Cards' / console / file
            card.mkdir(parents=True)
            (card / ('card.json' if here else 'former.json')).write_text(json.dumps({'system': {NES: 'nes', PCE: 'pce', MSX: 'msx'}[console], 'identity': dump, 'title': title, 'saves': names}))
            if here:
                (root / 'Games' / console).mkdir(parents=True, exist_ok=True)
                (root / 'Games' / console / file).write_bytes(b'\x7fELF the game itself')
        return root

    def files(self, root, under='Games'):
        """Everything of `root` that is not a game."""
        return {path.relative_to(root / under).as_posix(): path.read_bytes().decode() for path in (root / under).rglob('*') if path.is_file() and not path.read_bytes().startswith(b'\x7fELF')}

    def full(self, name='first', **more):
        """A phone with a game that is here, one deleted, one that nothing is known of, their machines' settings, and what a computer left."""
        root = self.top / name
        state = f'{NES}/datas/states/Zelda-{ONE[:12]}.rrstate'
        ini = f'[NES.Video]\nsync=2\n\n[Resume]\n{resume(root, state)}=1\ng{"0" * 16}=1\n\n[NES.Frame]\n{framing("Zelda")}=1,2\n'
        return self.phone(name, {
            f'{NES}/datas/games/Zelda-{ONE[:12]}.sav': 'save one', state: 'quick one', state + '.last': 'last one', state + '.slot2': 'slot', state + '.slot2.shot': 'picture', state + '.undo1': 'passing',
            f'{NES}/datas/games/Zelda-{ONE[:12]}.sav.tmp': 'half', f'{NES}/datas/profiles/Zelda.ini': f'[Retro-Recomp.Profile]\nenabled=1\n[Resume]\n{resume(root, state)}=1\n', f'{NES}/datas/Retro-Recomp.ini': ini,
            f'{NES}/datas/games/Tetris-{TWO[:12]}/Tetris-{TWO[:12]}.sav': 'save two', f'{CPC}/datas/games/cpc-{THREE[:12]}/player.cfg': 'three', f'{CPC}/datas/games/cpc-{THREE[:12]}/quick.rrstate': 'quick three',
            f'{CPC}/datas/Retro-Recomp.ini': '[CPC.Video]\nsync=3\n', f'{NES}/datas/fallbacks/x.json': 'hints', **more}, Zelda=(NES, ONE, 'Zelda II', ['Zelda', 'Zelda'], True), Tetris=(NES, TWO, 'Tetris', ['Tetris', 'Tetris'], False))

    def copy(self, root, player='{}'):
        said = self.do('copy', root, self.zip, player, 2 ** 40)
        self.assertRegex(said, r'^\d+ \d+$')
        return said

    def bring(self, root, games=(), settings=(), at=0, how=''):
        return self.do('bring', root, self.zip, ';'.join(games), ';'.join(settings), at, how)

    # --- there and back

    def test_a_new_phone_has_what_the_other_had(self):
        first = self.full()
        os.utime(first / f'Games/{NES}/datas/games/Zelda-{ONE[:12]}.sav', (1_600_000_000, 1_600_000_000))
        player = {'favorites': {f'nes:{ONE}': True}, 'names': {f'nes:{TWO}': 'My Tetris'}, 'played': {f'nes:{ONE}': 5}, 'phone': 'phone-id', 'computers': {'secretword': 'PC of Arthur'}, 'pc_theme': 'colours', 'language': 'fr'}
        self.assertTrue(self.copy(first, json.dumps(player)).startswith('3 '))
        self.assertEqual(self.do('check', first, self.zip), 'ok')
        with zipfile.ZipFile(self.zip) as made:
            inside = b''.join(made.read(name) for name in made.namelist())
        for never in (b'\x7fELF', b'secretword', b'PC of', b'phone-id', b'colours', b'hints', b'passing', b'half'):
            self.assertNotIn(never, inside)
        other = self.top / 'elsewhere/files'
        other.mkdir(parents=True)
        said = self.do('open', other, self.zip)
        self.assertEqual((said['games'], said['new'], said['other'], said['waiting']), ({f'{NES}/{ONE[:12]}': 'Zelda II|new|waits', f'{NES}/{TWO[:12]}': 'Tetris|new|waits', f'{CPC}/{THREE[:12]}': 'cpc|new|waits'}, [CPC, NES], [], 3))
        self.assertEqual(self.bring(other)['player'], {key: player[key] for key in ('favorites', 'names', 'played')})
        had, has = self.files(first), self.files(other)
        for path in [p for p in had if 'undo' in p or '.tmp' in p or 'fallbacks' in p]:
            had.pop(path)
        old, new = (resume(root, f'{NES}/datas/states/Zelda-{ONE[:12]}.rrstate') for root in (first, other))
        self.assertEqual(has[f'{NES}/datas/profiles/Zelda.ini'], had.pop(f'{NES}/datas/profiles/Zelda.ini').replace(old, new))
        ini = has.pop(f'{NES}/datas/Retro-Recomp.ini')
        for line in ('sync=2', f'{new}=1', f'{framing("Zelda")}=1,2'):
            self.assertEqual(ini.splitlines().count(line), 1, ini)
        self.assertNotIn(old, ini)
        had.pop(f'{NES}/datas/Retro-Recomp.ini'), has.pop(f'{NES}/datas/profiles/Zelda.ini')
        self.assertEqual(had, has)
        self.assertEqual((other / f'Games/{NES}/datas/games/Zelda-{ONE[:12]}.sav').stat().st_mtime, 1_600_000_000)
        self.assertEqual(sorted(p.name for p in other.iterdir()), ['Cards', 'Games'])
        self.assertEqual(json.loads((other / f'Cards/{NES}/Zelda/former.json').read_text())['identity'], ONE)
        self.assertEqual({v.split('|')[1] for v in self.do('open', other, self.zip)['games'].values()}, {'same'})        # a second time: nothing to do
        self.assertEqual(self.do('open', first, self.zip)['other'], [])

    def test_the_names_of_a_real_game(self):
        """What the games of ten machines said of themselves on 31 December 2026, from their own logs."""
        for path, key in (('Amstrad CPC/datas/games/cpc-8d23497fd0f2/quick.rrstate', 'gb8cffec72a321b57'), ('Game Boy/datas/games/marioland-470d6c45c9bc/marioland-470d6c45c9bc.state1', 'g164718fdeeaa9f0d'),
                          ('Nintendo NES/datas/states/smb3-4377a7f5e6eb.rrstate', 'g87a3568a981f830b'), ('PC Engine/datas/states/victory-769aafaee889.rrstate', 'gef8c30e29d1f1f66'), ('ZX Spectrum/datas/games/zxs-edc383904c40/quick.rrstate', 'g7f5d87a6bc072842')):
            self.assertEqual(resume('/tmp/rr-real-saves/files', path), key)

    def test_a_game_that_saves_on_its_disk(self):
        first = self.full(**{f'{CPC}/datas/games/cpc-{THREE[:12]}/disk-1.dsk': 'the disk, written'})
        self.assertRegex(self.do('copy', first, self.zip, '{}', 2 ** 40), r'^3 \d+ disk$')
        with zipfile.ZipFile(self.zip) as made:
            told = json.loads(made.read('manifest.json'))['games']
        self.assertEqual([(game['console'], game['disk'], [one['path'].rsplit('/', 1)[1] for one in game['files'] if one.get('disk')]) for game in told], [(CPC, True, ['disk-1.dsk']), (NES, False, []), (NES, False, [])])
        (self.top / 'new').mkdir()
        self.bring(self.top / 'new')
        self.assertEqual(self.files(self.top / 'new')[f'{CPC}/datas/games/cpc-{THREE[:12]}/disk-1.dsk'], 'the disk, written')

    def test_nothing_to_copy(self):
        self.assertEqual(self.do('copy', self.phone('empty', {f'{NES}/datas/Retro-Recomp.ini': '[x]\na=1'}), self.zip, '{}', 2 ** 40), 'nothing')

    # --- the same game under another title

    def test_a_save_goes_to_its_game_under_another_title(self):
        first = self.full()
        self.copy(first)
        other = self.phone('other', {}, **{'The Legend of Zelda': (NES, ONE, 'The Legend of Zelda', ['The_Legend_of_Zelda', 'The Legend of Zelda'], True), 'Zelda': (NES, THREE, 'Another', ['Zelda', 'Zelda'], True)})
        said = self.bring(other)
        self.assertEqual((said['games'][f'{NES}/{ONE[:12]}'], said['waiting']), ('Zelda II|new', 2))
        has = self.files(other)
        state = f'{NES}/datas/states/The_Legend_of_Zelda-{ONE[:12]}.rrstate'
        self.assertEqual({path: text for path, text in has.items() if ONE[:12] in path}, {f'{NES}/datas/games/The_Legend_of_Zelda-{ONE[:12]}.sav': 'save one', state: 'quick one', state + '.last': 'last one', state + '.slot2': 'slot', state + '.slot2.shot': 'picture'})
        self.assertIn(f'{resume(other, state)}=1', has[f'{NES}/datas/profiles/The Legend of Zelda.ini'])
        self.assertIn(f'\n{resume(other, state)}=1\n', has[f'{NES}/datas/Retro-Recomp.ini'])
        self.assertIn(f'\n{framing("The Legend of Zelda")}=1,2\n', has[f'{NES}/datas/Retro-Recomp.ini'])
        self.assertNotIn(f'{NES}/datas/profiles/Zelda.ini', has)

    def test_each_machine_names_its_saves_its_own_way(self):
        """The PC Engine by the game's file, the MSX its cartridge's memory too, the others by the title's plain form: one word is both, two words are not."""
        first = self.phone('first', {f'{PCE}/datas/saves/Bonk-{ONE[:12]}.rrsram': 'save', f'{PCE}/datas/states/Bonk-{ONE[:12]}.rrstate': 'state', f'{MSX}/datas/saves/Zanac-{TWO[:12]}.rrsram': 'msx', f'{MSX}/datas/games/msx-{TWO[:12]}/quick.rrstate': 'msx state'},
                           Bonk=(PCE, ONE, 'Bonk', ['Bonk', 'Bonk'], True), Zanac=(MSX, TWO, 'Zanac', ['Zanac', 'Zanac'], True))
        self.copy(first)
        want = {f"{PCE}/datas/saves/Bonk's Adventure-{ONE[:12]}.rrsram": 'save', f"{PCE}/datas/states/Bonk's Adventure-{ONE[:12]}.rrstate": 'state', f'{MSX}/datas/saves/Zanac EX-{TWO[:12]}.rrsram': 'msx', f'{MSX}/datas/games/msx-{TWO[:12]}/quick.rrstate': 'msx state'}
        other = self.phone('other', {}, **{"Bonk's Adventure": (PCE, ONE, "Bonk's Adventure", ['Bonk_s_Adventure', "Bonk's Adventure"], True), 'Zanac EX': (MSX, TWO, 'Zanac EX', ['Zanac_EX', 'Zanac EX'], True)})
        self.assertEqual(self.bring(other)['back'], 2)
        self.assertEqual(self.files(other), want)
        self.assertEqual((self.do('follow', first, PCE, ONE, "Bonk's Adventure", "Bonk_s_Adventure;Bonk's Adventure", ''), self.do('follow', first, MSX, TWO, 'Zanac EX', 'Zanac_EX;Zanac EX', '')), ('true', 'true'))
        self.assertEqual(self.files(first), want)
        # a save an earlier app gave the other name, beside the one the game made since: both come, each under a name of its own
        both = self.phone('both', {f"{PCE}/datas/saves/Bonk's Adventure-{ONE[:12]}.rrsram": 'new', f'{PCE}/datas/saves/Bonk_s_Adventure-{ONE[:12]}.rrsram': 'old'}, **{"Bonk's Adventure": (PCE, ONE, 'x', ['Bonk_s_Adventure', "Bonk's Adventure"], True)})
        self.copy(both)
        third = self.phone('third', {}, Bonk=(PCE, ONE, 'Bonk', ['Bonk', 'Bonk'], True))
        self.assertEqual(self.bring(third)['back'], 1)
        self.assertEqual(self.files(third), {f'{PCE}/datas/saves/Bonk-{ONE[:12]}.rrsram': 'new', f'{PCE}/datas/saves/Bonk_s_Adventure-{ONE[:12]}.rrsram': 'old'})

    def test_a_game_that_follows_its_title_or_does_not(self):
        before = {f'{NES}/datas/games/Tetris-{TWO[:12]}/Tetris-{TWO[:12]}.sav': 'save', f'{NES}/datas/games/Tetris-{TWO[:12]}/Tetris.x': 'more', f'{NES}/datas/profiles/Tetris.ini': 'p', f'{NES}/datas/Retro-Recomp.ini': f'[NES.Frame]\n{framing("Tetris")}=4,5\n'}
        new = ('follow', NES, TWO, 'Tetris 2', 'Tetris_2;Tetris 2')
        for how, value in (('no', 'false'), ('', 'true')):
            root = self.phone('p' + how, before, Tetris=(NES, TWO, 'Tetris', ['Tetris', 'Tetris'], False))
            (root / f'Games/{NES}').mkdir(parents=True, exist_ok=True)
            was = self.files(root, '.')
            self.assertEqual(self.do('follow', root, *new[1:], how), value)
            if how:                             # the game was not put in place: its saves have their names back
                self.assertEqual(self.files(root, '.'), was)
            else:
                self.assertEqual(self.files(root, '.'), {f'Games/{NES}/datas/games/Tetris_2-{TWO[:12]}/Tetris_2-{TWO[:12]}.sav': 'save', f'Games/{NES}/datas/games/Tetris_2-{TWO[:12]}/Tetris_2.x': 'more', f'Games/{NES}/datas/profiles/Tetris 2.ini': 'p',
                                                         f'Games/{NES}/datas/Retro-Recomp.ini': f'[NES.Frame]\n{framing("Tetris 2")}=4,5\n'})
                self.assertFalse((root / f'Games/{NES}/datas/games/Tetris-{TWO[:12]}').exists())

    def test_two_titles_left_beside_each_other(self):
        """A copy that holds one dump under two titles comes back to a game of the second one: each title stays whole, none is mixed with the other."""
        files = {f'{NES}/datas/games/A-{ONE[:12]}/A-{ONE[:12]}.sav': 'a', f'{NES}/datas/games/A-{ONE[:12]}/A.state1.last': 'a last', f'{NES}/datas/games/B-{ONE[:12]}/B-{ONE[:12]}.sav': 'b', f'{NES}/datas/games/B-{ONE[:12]}/B.state1': 'b state'}
        self.copy(self.phone('first', files, A=(NES, ONE, 'A', ['A', 'A'], True)))
        other = self.phone('other', {}, B=(NES, ONE, 'B', ['B', 'B'], True))
        self.assertEqual(self.bring(other)['back'], 1)
        self.assertEqual(self.files(other), {f'{NES}/datas/games/B-{ONE[:12]}/B-{ONE[:12]}.sav': 'a', f'{NES}/datas/games/B-{ONE[:12]}/B.state1.last': 'a last', f'{NES}/datas/games/B (2)-{ONE[:12]}/B (2)-{ONE[:12]}.sav': 'b', f'{NES}/datas/games/B (2)-{ONE[:12]}/B (2).state1': 'b state'})
        self.assertEqual({v.split('|')[1] for v in self.do('open', other, self.zip)['games'].values()}, {'same'})

    def test_a_title_there_and_back(self):
        """What a game that was killed left in its folder does not stand in the way."""
        root = self.phone('p', {f'{NES}/datas/games/A-{ONE[:12]}/A.sav': 'save', f'{NES}/datas/games/A-{ONE[:12]}/A.state1.undo0': 'passing'}, A=(NES, ONE, 'A', ['A', 'A'], True))
        card = root / f'Cards/{NES}/A/card.json'
        for names, there in ((['B', 'B'], 'B'), (['A', 'A'], 'A')):
            self.assertEqual(self.do('follow', root, NES, ONE, 'A', ';'.join(names), ''), 'true')
            card.write_text(json.dumps({**json.loads(card.read_text()), 'saves': names}))
            self.assertEqual(self.files(root)[f'{NES}/datas/games/{there}-{ONE[:12]}/{there}.sav'], 'save')

    def test_two_dumps_of_one_name_wait_apart(self):
        games = {'Zelda': (NES, ONE, 'Zelda', ['Zelda', 'Zelda'], True), 'Zelda (2)': (NES, TWO, 'Zelda', ['Zelda', 'Zelda'], True)}
        self.copy(self.phone('first', {f'{NES}/datas/games/Zelda-{dump[:12]}.sav': dump for dump in (ONE, TWO)}, **games))
        other = self.phone('other', {}, Zelda=(NES, THREE, 'Zelda', ['Zelda', 'Zelda'], True))
        self.assertEqual(self.bring(other)['back'], 2)
        waiting = {json.loads(path.read_text())['identity'] for path in (other / 'Cards').rglob('former.json')}
        self.assertEqual(waiting, {ONE, TWO})
        self.assertEqual({v.split('|')[1] for v in self.do('open', other, self.zip)['games'].values()}, {'same'})

    def test_the_language_of_the_app(self):
        """Given to games that have none, once; it is no setting of the player's: nothing to copy, and a copy that comes back asks nothing because of it."""
        root, ini = self.phone('first', {}), lambda top: (top / f'Games/{NES}/datas/Retro-Recomp.ini')
        for language in ('en', 'ja'):
            self.assertEqual((self.do('speak', root, NES, language), ini(root).exists()), ('ok', False))
        self.do('speak', root, NES, 'fr')
        self.do('speak', root, NES, 'de')
        self.assertEqual(ini(root).read_bytes(), b'\n[Interface]\nlanguage=fr\n')
        for was, now in ((b'[interface]\nx=1\n[NES]\na=\xe9\n', b'[interface]\nlanguage=fr\nx=1\n[NES]\na=\xe9\n'), (b'[NES]\nlanguage=2', b'[NES]\nlanguage=2\n\n[Interface]\nlanguage=fr\n'), (b'[Interface]\nLanguage=en\n',) * 2):
            ini(root).write_bytes(was)
            self.do('speak', root, NES, 'fr')
            self.assertEqual(ini(root).read_bytes(), now)
        card = {'Zelda': (NES, ONE, 'Zelda', ['Zelda', 'Zelda'], True)}
        save = {f'{NES}/datas/games/Zelda-{ONE[:12]}.sav': 'save'}
        full = {**save, f'{NES}/datas/Retro-Recomp.ini': '[NES]\nshader=2\n'}
        self.copy(self.phone('full', full, **card))
        other = self.phone('other', {}, **card)
        self.do('speak', other, NES, 'fr')
        said = self.do('open', other, self.zip)
        plain = self.do('open', self.phone('plain', {}, **card), self.zip)
        self.assertEqual({k: v for k, v in said.items()}, plain)
        self.bring(other, (f'{NES}/{ONE[:12]}',))
        self.assertIn('shader=2', ini(other).read_text())
        twin = self.phone('twin', full, **card)
        for language, asked in (('fr', []), ('de', [NES])):                 # a copy of before the app gave a language, then one that holds another
            self.do('speak', twin, NES, 'fr')
            self.assertEqual(self.do('open', twin, self.zip)['other'], asked)
            self.copy(self.phone('german ' + language, {**full, f'{NES}/datas/Retro-Recomp.ini': '[NES]\nshader=2\n[Interface]\nlanguage=de\n'}, **card))
        bare = self.phone('bare', save, **card)
        self.do('speak', bare, NES, 'fr')
        self.copy(bare)
        self.assertNotIn(NES, str(json.loads(zipfile.ZipFile(self.zip).read('manifest.json'))['settings']))

    def test_the_settings_of_one_game(self):
        """The framing of a game that left no save comes back; two settings of one length are not the same."""
        cards = {'Zelda': (NES, ONE, 'Zelda', ['Zelda', 'Zelda'], True), 'Pong': (NES, TWO, 'Pong', ['Pong', 'Pong'], True)}
        files = lambda filter: {f'{NES}/datas/games/Zelda-{ONE[:12]}.sav': 'save', f'{NES}/datas/profiles/Zelda.ini': f'[x]\nfilter={filter}\n\xe9'.encode('latin-1')}
        self.copy(self.phone('first', {**files(2), f'{NES}/datas/Retro-Recomp.ini': f'[NES.Frame]\n{framing("Pong")}=7,7\n'}, **cards))
        other = self.phone('other', files(3), **cards)
        self.assertEqual(self.do('open', other, self.zip)['games'], {f'{NES}/{ONE[:12]}': 'Zelda|other'})
        said = self.bring(other, (f'{NES}/{ONE[:12]}',))
        self.assertEqual((said['back'], (other / f'Games/{NES}/datas/profiles/Zelda.ini').read_bytes()), (1, b'[x]\nfilter=2\n\xe9'))
        self.assertIn(f'{framing("Pong")}=7,7', self.files(other / f'Games/{NES}/datas', '.')['Retro-Recomp.ini'] if False else (other / f'Games/{NES}/datas/Retro-Recomp.ini').read_text())

    # --- a save that is here already

    def test_a_save_that_is_here_is_replaced_only_when_it_is_said(self):
        self.copy(self.full())
        mine = {f'{NES}/datas/games/Zelda-{ONE[:12]}.sav': 'mine', f'{NES}/datas/states/Zelda-{ONE[:12]}.rrstate.slot7': 'mine too', f'{NES}/datas/Retro-Recomp.ini': f'[NES.Video]\nsync=1\n[Resume]\ng{"7" * 16}=1\n'}
        for name, games, settings in (('keeps', (), ()), ('takes', (f'{NES}/{ONE[:12]}',), (NES,))):
            other = self.phone(name, mine, Zelda=(NES, ONE, 'Zelda II', ['Zelda', 'Zelda'], True))
            said = self.do('open', other, self.zip)
            self.assertEqual((said['games'][f'{NES}/{ONE[:12]}'], said['new'], said['other']), ('Zelda II|other', [CPC], [NES]))
            self.assertEqual(self.files(other), mine)                           # a question changes nothing
            self.bring(other, games, settings)
            has = self.files(other)
            self.assertEqual(has[f'{NES}/datas/games/Tetris-{TWO[:12]}/Tetris-{TWO[:12]}.sav'], 'save two')
            self.assertIn(f'g{"7" * 16}=1', has[f'{NES}/datas/Retro-Recomp.ini'])         # another game's line
            if games:
                self.assertEqual((has[f'{NES}/datas/games/Zelda-{ONE[:12]}.sav'], f'{NES}/datas/states/Zelda-{ONE[:12]}.rrstate.slot7' in has), ('save one', False))
                self.assertIn('sync=2', has[f'{NES}/datas/Retro-Recomp.ini'])
            else:
                self.assertEqual({path: has[path] for path in mine}, mine)
            self.assertFalse((other / 'saves-coming').exists())

    # --- a file that lies

    def told(self, change, more=None):
        """The copy of `full`, its manifest changed and signed again."""
        with zipfile.ZipFile(self.zip) as made:
            files = {name: made.read(name) for name in made.namelist()}
        manifest = json.loads(files['manifest.json'])
        change(manifest, files)
        files['manifest.json'] = manifest if isinstance(manifest, bytes) else json.dumps(manifest).encode()
        files['manifest.sha256'] = hashlib.sha256(files['manifest.json']).hexdigest().encode()
        out = self.top / 'lies.zip'
        with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as made:
            for name, data in {**files, **(more or {})}.items():
                made.writestr(name, data)
        return out

    def test_a_file_that_lies_is_refused_whole(self):
        self.copy(self.full())
        other = self.phone('other', {f'{NES}/datas/games/Mine-{TWO[:12]}.sav': 'mine'})
        before = self.files(self.top / 'other', '.')
        game = lambda key, value: lambda m, f: m['games'][0].__setitem__(key, value)
        path = lambda value: lambda m, f: m['games'][0]['files'][0].__setitem__('path', value)
        lies = {f'path {one}': self.told(path(one)) for one in (
            f'../../x-{ONE[:12]}.sav', f'games/../../../x-{ONE[:12]}', f'/games/x-{ONE[:12]}', f'games/x-{ONE[:12]}/../../../../player.json', f'games/x-{ONE[:12]}/..', f'games/.x-{ONE[:12]}', f'games\\x-{ONE[:12]}', f'reports/x-{ONE[:12]}',
            'games/x.sav', f'games/x-{TWO[:12]}.sav', 'profiles/Another.ini', 'profiles/../Zelda.ini', 'Retro-Recomp.ini', '', f'games/x-{ONE[:12]}\0', f'games/x-{ONE[:12]}/a/b/c/d', f'games/{"y" * 300}-{ONE[:12]}')}
        lies.update({f'console {one!r}': self.told(game('console', one)) for one in ('..', '../..', 'a/b', '', '.x', 'datas')})
        lies.update({f'file {one!r}': self.told(game('file', one)) for one in ('..', '../x', 'a/b')})
        lies.update({f'names {one!r}': self.told(game('saves', [one])) for one in ('..', '../x', 'a/b')})
        size = lambda n: lambda m, f: m['games'][0]['files'][0].__setitem__('size', n)
        lies.update({'smaller': self.told(size(3)), 'larger': self.told(size(2 ** 40)), 'negative': self.told(size(-1)), 'one more': self.told(lambda m, f: None, {'f/99': b'x'}), 'a program': self.told(lambda m, f: None, {'classes.dex': b'x'}),
                     'one less': self.told(lambda m, f: f.pop('f/2')), 'another digest': self.told(lambda m, f: m['games'][0]['files'][0].__setitem__('sha256', '0' * 64)), 'twice': self.told(lambda m, f: m['games'].append(m['games'][0])),
                     'two of one place': self.told(lambda m, f: m['games'][0]['files'][1].__setitem__('path', m['games'][0]['files'][0]['path'])), 'another format': self.told(lambda m, f: m.__setitem__('format', 'x')),
                     'nothing': self.told(lambda m, f: m.clear()), 'many names': self.told(game('saves', ['x'] * 9)), 'a file in a file': self.told(lambda m, f: m['games'][0]['files'].__getitem__(1).__setitem__('path', m['games'][0]['files'][0]['path'] + '/b')), 'a long player': self.told(lambda m, f: m['player'].__setitem__('names', {f'nes:{n}': 'x' * 390 for n in range(4000)})), 'odd player': self.told(lambda m, f: m['player'].__setitem__('names', {'a': {'b': 1}})), 'another kind': self.told(game('files', 'x'))})
        bomb = self.told(lambda m, f: (f.__setitem__('f/1', b'\0' * 50_000_000)))
        lies['a bomb'] = bomb
        whole = self.zip.read_bytes()
        with zipfile.ZipFile(self.top / 'wide.zip', 'w', zipfile.ZIP_DEFLATED) as made:         # eight megabytes of nothing, a few thousand bytes of file
            wide = b'{"format":"retro-recomp-saves","x":[' + b'[],' * 2_700_000 + b'[]]}'
            made.writestr('manifest.json', wide)
            made.writestr('manifest.sha256', hashlib.sha256(wide).hexdigest())
        lies['wide'] = self.top / 'wide.zip'
        for name, data in {'empty': b'', 'noise': os.urandom(5000), 'a picture': b'\x89PNG' + b'\0' * 100, 'a zip': None, 'deep': b'deep', 'other digest of the manifest': None}.items():
            lies[name] = self.top / f'{name}.zip'
            if data is not None and name != 'deep':
                lies[name].write_bytes(data)
                continue
            deep = b'{"format":' + b'[' * 200_000 if name == 'deep' else b'hello'
            with zipfile.ZipFile(lies[name], 'w') as made:
                made.writestr('manifest.json' if name != 'a zip' else 'readme.txt', deep)
                made.writestr('manifest.sha256', hashlib.sha256(deep).hexdigest() if name == 'deep' else '0' * 64)
        for name, lie in lies.items():
            with self.subTest(name):
                self.assertRegex(str(self.do('bring', other, lie, '', '', 0, '')), '^refused copy_wrong ')
                self.assertEqual(self.files(other, '.'), before)
        self.assertRegex(self.do('bring', other, self.told(lambda m, f: m.__setitem__('version', 2)), '', '', 0, ''), '^refused copy_newer ')
        cut = self.top / 'cut.zip'
        for length in [*range(0, len(whole), max(1, len(whole) // 40)), len(whole) - 1]:                  # cut short anywhere
            cut.write_bytes(whole[:length])
            self.assertRegex(str(self.do('open', other, cut)), '^refused copy_wrong ', length)
        with zipfile.ZipFile(io.BytesIO(whole)) as made:
            spans = [(one.header_offset + 30 + len(one.filename), one.compress_size) for one in made.infolist()]
        good, refused = self.do('open', other, self.zip), 0
        for at in {at for start, length in spans for at in (start, start + length // 2, start + length - 1)}:          # one bit changed in any of its files
            cut.write_bytes(whole[:at] + bytes([whole[at] ^ 0x10]) + whole[at + 1:])
            said = self.do('open', other, cut)
            refused += said != good
            if said != good:                    # (some bits of a zip mean nothing: every digest is still right)
                self.assertRegex(str(said), '^refused copy_wrong ', at)
        self.assertGreater(refused, len(spans))
        self.do('mend', other)
        self.assertEqual(self.files(other, '.'), before)
        self.assertIsInstance(self.bring(other), dict)                  # and the good one still comes

    # --- a phone that is full, an app that is killed

    def test_a_full_place_says_so(self):
        first, other = self.full(), self.phone('other', {})
        size = int(self.copy(first).split()[1])
        for most in (0, 100, self.zip.stat().st_size - 40):
            self.assertRegex(self.do('copy', first, self.top / 'full.zip', '{}', most), '^threw java.io.IOException: no space')
        for room in (0, (32 << 20) + 10, (32 << 20) + size - 1):
            self.do('room', other, room)
            self.assertRegex(self.do('bring', other, self.zip, '', '', 0, ''), '^refused copy_room ')
            self.assertEqual(self.files(other, '.'), {})

    def test_killed_or_failed_at_any_step_the_phone_has_what_it_had(self):
        self.copy(self.full())
        mine = {f'{NES}/datas/games/Zelda-{ONE[:12]}.sav': 'mine', f'{NES}/datas/states/Zelda-{ONE[:12]}.rrstate.slot7': 'mine too', f'{NES}/datas/Retro-Recomp.ini': '[NES.Video]\nsync=1\n'}
        choice = (f'{NES}/{ONE[:12]}',), (NES,)
        other = self.phone('other', mine, Zelda=(NES, ONE, 'Zelda II', ['Zelda', 'Zelda'], True))
        before, folders = self.files(other, '.'), sorted(p for p in other.rglob('*') if p.is_dir())
        steps = 0
        for at in range(1, 100):
            said = self.bring(other, *choice, at, 'fail')
            if isinstance(said, dict):
                break
            steps = at
            self.assertRegex(said, '^refused back_failed ')
            self.assertEqual((self.files(other, '.'), sorted(p for p in other.rglob('*') if p.is_dir())), (before, folders), at)
        self.assertGreater(steps, 10)
        shutil.rmtree(other)
        for at in range(1, steps + 1):
            other = self.phone('other', mine, Zelda=(NES, ONE, 'Zelda II', ['Zelda', 'Zelda'], True))
            self.assertEqual(self.bring(other, *choice, at, 'halt'), '')                   # no answer: it is dead
            self.assertEqual(self.app.wait(), 7)
            self.assertEqual((self.do('mend', other), self.files(other, '.'), self.do('mend', other)), ('ok', before, 'ok'), at)
            shutil.rmtree(other)
        files = {f'{NES}/datas/games/Tetris-{TWO[:12]}/Tetris-{TWO[:12]}.sav': 'save', f'{NES}/datas/games/Tetris-{TWO[:12]}/Tetris.x': 'more', f'{NES}/datas/Retro-Recomp.ini': f'[NES.Frame]\n{framing("Tetris")}=4,5\n'}
        for at in range(1, 20):
            root = self.phone('turn', files, Tetris=(NES, TWO, 'Tetris', ['Tetris', 'Tetris'], False))
            before = self.files(root, '.')
            self.do('halt', root, at)
            if self.do('follow', root, NES, TWO, 'Tetris 2', 'Tetris_2;Tetris 2', '') == 'true':
                break
            self.assertEqual((self.app.wait(), self.do('mend', root), self.files(root, '.')), (7, 'ok', before), at)
            shutil.rmtree(root)
        self.assertGreater(at, 5)


if __name__ == '__main__':
    unittest.main()
