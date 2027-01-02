"""LCD handhelds (Game & Watch): the reader of .mgw files, the profile and the edits of the engine, with no player's file.

What needs a compiler, the pinned engine and SDL2 is tools/gamewatch_selftest.py."""
import bz2
import hashlib
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from retrorecomp import gamewatch_build, gamewatch_conversion, gamewatch_rom, gamewatch_start  # noqa: E402
from retrorecomp.systems import PROFILES, ConsoleMismatchError, get_profile, profile_for_path  # noqa: E402
import gamewatch_selftest as authored  # noqa: E402

GAME = {'main.bs': b'start', 'unit1.bs': b'script', 'body.rle': b'picture', 'beep.pcm': b'sound'}


class Reader(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def read(self, data: bytes, name: str = 'Game (Maker).mgw'):
        path = self.folder / name
        path.write_bytes(data)
        return gamewatch_rom.read_simulation(path)

    def test_a_file_with_wrong_checksums_is_read(self):
        game = self.read(authored.archive(GAME))
        self.assertEqual((game.pictures, game.sounds, game.entries), (1, 1, ('beep.pcm', 'body.rle', 'main.bs', 'unit1.bs')))
        self.assertEqual(game.script_sha256, hashlib.sha256(b'script').hexdigest())

    def test_the_same_game_packed_again_keeps_its_script_identity(self):
        one, two = self.read(authored.archive(GAME)), self.read(authored.archive(GAME, checksum=b'0012345\0'), 'again.mgw')
        self.assertNotEqual(one.sha256, two.sha256)
        self.assertEqual(one.script_sha256, two.script_sha256)

    def test_a_zip_that_holds_one(self):
        import zipfile
        path = self.folder / 'game.zip'
        with zipfile.ZipFile(path, 'w') as package:
            package.writestr('Game.mgw', authored.archive(GAME))
        self.assertEqual(gamewatch_rom.read_simulation(path).pictures, 1)
        self.assertEqual(profile_for_path(path).id, 'gnw')
        self.assertEqual(get_profile('gnw').archived_rom_limits, (('.mgw', gamewatch_rom.MAX_FILE),))

    def test_what_is_refused(self):
        whole = authored.archive(GAME)
        tar = bytearray(bz2.decompress(whole))
        tar[124:136] = b'77777777777\0'
        cases = {'another file': b'PK\3\4' + bytes(600), 'cut': whole[:-20], 'damaged': whole[:60] + bytes(20) + whole[80:],
                 'a size past the end': bz2.compress(bytes(tar)), 'no script': authored.archive({'main.bs': b'x', 'a.rle': b'x'}),
                 'no picture': authored.archive({'main.bs': b'x', 'unit1.bs': b'x'}), 'a folder': authored.archive({**GAME, '../x.rle': b'x'}),
                 'a drive': authored.archive({**GAME, 'c:x.rle': b'x'}), 'a bomb': bz2.compress(bytes(gamewatch_rom.MAX_UNPACKED + 1))}
        for what, data in cases.items():
            with self.subTest(what), self.assertRaises(ValueError) as refused:
                self.read(data)
            self.assertIn('Game (Maker).mgw', str(refused.exception))


class Profile(unittest.TestCase):
    def test_it_is_emulated_and_offered_to_every_player(self):
        profile = get_profile('gnw')
        self.assertIn(profile, PROFILES)
        self.assertTrue(profile.available())
        self.assertTrue(profile.emulated)
        self.assertEqual((profile.status, profile.developer_only, profile.linux, profile.cpus), ('supported', False, 'witnessed', ()))
        self.assertIs(profile_for_path(Path('Game.mgw')), profile)
        with self.assertRaises(ConsoleMismatchError):
            profile_for_path(Path('Game.mgw'), 'nes')

    def test_a_zip_of_two_games_is_refused_as_on_every_machine(self):
        import zipfile
        from tests.test_nes import cartridge
        with tempfile.TemporaryDirectory() as folder:
            mixed = Path(folder) / 'mixed.zip'
            with zipfile.ZipFile(mixed, 'w') as package:
                package.writestr('Game.nes', cartridge())
                package.writestr('Other.mgw', authored.archive(GAME))
            with self.assertRaisesRegex(ValueError, 'exactly one'):
                profile_for_path(mixed)

    def test_the_box_of_mattels_game_is_its_profiles_own(self):
        titles = get_profile('gnw').cover_titles
        self.assertEqual(titles(Path('Dungeons and Dragons (Mattel Electronics).mgw')), ('Dungeons & Dragons Computer Fantasy Game',))
        self.assertEqual(titles(Path('Banana (VTech, Time and Fun).mgw')), ('Banana (VTech, Time & Fun)',))
        self.assertEqual(titles(Path('Egg.mgw')), ())

    def test_every_row_names_a_script_by_a_digest(self):
        rows = gamewatch_start.START_SCRIPTS
        for digest, start in rows.items():
            self.assertRegex(digest, r'^[0-9a-f]{64}$')
            self.assertRegex(start.script, r'^[a-z0-9-]+$')
        self.assertEqual(len({start.script for start in rows.values()}), len(rows), 'two games with one start script')
        self.assertEqual(gamewatch_start.start_of('0' * 64).identity(), '')

    def test_a_border_around_a_table_names_it_and_its_value(self):
        self.assertIn('.aitems )', gamewatch_start.NOTHING_THERE)
        self.assertIn('return 0 end', gamewatch_start.NOTHING_THERE)
        self.assertIn('.agrid )', gamewatch_start.WALL_AROUND)
        self.assertNotIn('{{', gamewatch_start.WALL_AROUND)

    def test_what_a_row_changes_is_in_its_identity(self):
        plain, edited = gamewatch_start.Start('game'), gamewatch_start.Start('game', edits=(('a', 'b'),))
        self.assertEqual(plain.identity(), 'game')
        self.assertEqual(len({plain.identity(), edited.identity(), gamewatch_start.Start('game', before='x = 1').identity()}), 3)


class Cover(unittest.TestCase):
    """The shared search may answer with a namesake's picture, once that one is among the covers downloaded before."""
    NAME = 'Donkey Kong (Nintendo, Multi Screen)'

    def test_which_picture_is_another_consoles(self):
        other = gamewatch_conversion.other_console
        for picture, name in (('Donkey Kong (Coleco).png', self.NAME), ('Donkey Kong Jr. (Coleco).png', 'Donkey Kong Jr. (Nintendo, Table Top)'),
                              ('Hippo Teeth (VTech, Mini Time _ Fun).png', 'Hippo Teeth (VTech, Sporty Time and Fun)')):
            self.assertTrue(other(picture, name), name)
        for picture, name in ((self.NAME + '.png', self.NAME), ('Hippo Teeth (VTech, Mini Time _ Fun).png', 'Hippo Teeth (VTech Mini Time and Fun)'),
                              ('Egg (Nintendo, Wide Screen).png', 'Egg'), ('Egg.png', 'Egg (Nintendo, Wide Screen)'), ('Egg (Nintendo, Wide Screen).png', 'Egg (Nintendo)')):
            self.assertFalse(other(picture, name), name)

    def answer(self, picture, online=True, download=None):
        """What the game gets when the shared search first answers with `picture` and this console's own download gives `download`."""
        from retrorecomp import artwork
        with tempfile.TemporaryDirectory() as folder:
            cache, rom = Path(folder), Path(folder) / (self.NAME + '.mgw')
            rom.write_bytes(b'game')
            def downloaded(*_a, **_k):
                if download is None:
                    raise artwork.ArtworkError('no such picture')
                path = cache / 'Downloaded' / download
                path.parent.mkdir(exist_ok=True)
                path.write_bytes(b'picture')
                return path, 'https://example.org/picture.png'
            saved = cache / 'Saved' / (artwork._rom_key(rom) + '-front.json')
            saved.parent.mkdir()
            saved.write_text('{"image": "another"}', encoding='utf-8')
            def prepare(enabled):
                if not enabled:
                    return {'image': None, 'source': 'disabled'}
                return {'image': str(cache / json.loads(saved.read_text(encoding='utf-8'))['image']), 'source': 'libretro_cache', 'online_enabled': online}
            first = {'image': str(cache / picture), 'source': 'libretro_cache', 'online_enabled': online}
            with mock.patch.object(artwork, '_download', downloaded):
                found = gamewatch_conversion.own_cover(first, rom, 'Donkey Kong', cache, prepare, emit=lambda line: None)
            return Path(found['image']).name if found['image'] else None, saved.is_file()

    def test_a_namesakes_picture_gives_way_to_the_consoles_own(self):
        self.assertEqual(self.answer('Donkey Kong (Coleco).png', download=self.NAME + '.png'), (self.NAME + '.png', True))
        self.assertEqual(self.answer(self.NAME + '.png'), (self.NAME + '.png', True))

    def test_without_its_own_the_game_takes_no_other_consoles_picture(self):
        self.assertEqual(self.answer('Donkey Kong (Coleco).png'), (None, False))
        self.assertEqual(self.answer('Donkey Kong (Coleco).png', online=False, download=self.NAME + '.png'), (None, False))
        self.assertEqual(self.answer('Donkey Kong (Coleco).png', download='Donkey Kong (Coleco).png'), (None, False))


class Keys(unittest.TestCase):
    SAME_PLACE = frozenset('ERTUIOPSDFGHJKLXCVBN')          # on AZERTY, QWERTY and QWERTZ keyboards
    NO_LETTER = frozenset(('UP', 'DOWN', 'LEFT', 'RIGHT', 'SPACE', 'RETURN', 'ESCAPE', 'BACKSPACE', '1', '9', 'F1', 'F2'))

    def test_no_key_has_a_letter_that_moves_between_keyboards(self):
        """Arthur, 2 January 2027: A and Q were the keys of the left hand, and each is the other on half of the keyboards."""
        source = (ROOT / 'native/gamewatch_player/gw_main.c').read_text(encoding='utf-8')
        self.assertEqual(set(re.findall(r'SDL_SCANCODE_(\w+)', source)) - self.SAME_PLACE - self.NO_LETTER, set())
        self.assertNotRegex(source, r'SDLK_')
        tables = re.findall(r'static const KeyPlace (places_\w+)\[\] = \{(.*?)\};', source, re.S)
        self.assertEqual([name for name, _ in tables], ['places_one', 'places_sides', 'places_pairs'])
        for name, table in tables:
            keys = re.findall(r'\{SDL_SCANCODE_(\w+), ([01]), GW_(\w+)\}', table)
            self.assertEqual(len(keys), table.count('SDL_SCANCODE_'), name)
            self.assertEqual(len({key for key, _, _ in keys}), len(keys), f'{name}: a key for two actions')
        pairs = dict((action, key) for key, _, action in reversed(re.findall(r'\{SDL_SCANCODE_(\w+), ([01]), GW_(\w+)\}', tables[2][1])))
        self.assertEqual(pairs, {'UP': 'E', 'DOWN': 'D', 'X': 'UP', 'B': 'DOWN'})


class Words(unittest.TestCase):
    def test_every_word_the_player_says_is_in_the_languages(self):
        words = json.loads((ROOT / 'assets/locales/de.json').read_text(encoding='utf-8'))
        known = set(words['runtime']) | set(words['runtime:gamewatch'])
        said = set(re.findall(r'rr_tr\("((?:[^"\\]|\\.)*)"', (ROOT / 'native/gamewatch_player/gw_main.c').read_text(encoding='utf-8')))
        self.assertIn("The game's script fails now and then. The game goes on, but something in it may not work.", said)
        self.assertEqual(said - known, set())


class Build(unittest.TestCase):
    def test_an_engine_that_moved_is_refused(self):
        for name, edits in gamewatch_build.EDITS.items():
            text = '\n'.join(old for old, _, count in edits for _ in range(count))
            self.assertIn('Retro-Recomp', gamewatch_build.edited(name, text))
            with self.assertRaises(gamewatch_build.GamewatchBuildError):
                gamewatch_build.edited(name, 'another text')

    def test_a_script_of_the_engine_is_edited_in_its_table_of_bytes(self):
        def table(text, length=None):
            return 'const unsigned char it[] = {\n  ' + ', '.join(f'0x{value:02x}' for value in text.encode()) + f'\n}};\nconst unsigned int it_len = {length or len(text)};\n'
        for name, edits in gamewatch_build.SCRIPT_EDITS.items():
            old, new, _ = edits[0]
            made = gamewatch_build.edited_script(name, table(f'-- before\n{old}-- after\n'))
            self.assertEqual(made.replace('\n  ', ' ').split(), table(f'-- before\n{new}-- after\n').split())
            for wrong in (table('another text'), table(old, 7), 'no table'):
                with self.assertRaises(gamewatch_build.GamewatchBuildError):
                    gamewatch_build.edited_script(name, wrong)

    def test_the_pinned_engine_takes_the_edits(self):
        engine = gamewatch_build.checkout()
        if not (engine / 'gwlua').is_dir():
            self.skipTest('the engine is not fetched')
        for name in gamewatch_build.EDITS:
            gamewatch_build.edited(name, (engine / name).read_bytes().replace(b'\r\n', b'\n').decode('utf-8'))
        for name in gamewatch_build.SCRIPT_EDITS:
            gamewatch_build.edited_script(name, (engine / name).read_bytes().replace(b'\r\n', b'\n').decode('ascii'))
        for name in {*gamewatch_build.ENGINE_SOURCES, *gamewatch_build.ENGINE_INCLUDED}:
            self.assertTrue((engine / name).is_file(), name)
        for start in gamewatch_start.START_SCRIPTS.values():
            text = gamewatch_build.start_text(engine, start)
            self.assertIn(b'system.init', text)
            self.assertEqual(text.startswith(b'-- gw-libretro'), bool(start.before or start.edits), start.script)      # a changed script says so
        with self.assertRaises(gamewatch_build.GamewatchBuildError):
            gamewatch_build.start_text(engine, gamewatch_start.Start('dkong', edits=(('another text', ''),)))

    def test_every_object_of_the_engine_is_checked_before_it_is_used(self):
        """No function of an object takes what the script hands it on trust: every one of them is in the edits, and a new one fails here."""
        engine = gamewatch_build.checkout()
        if not (engine / 'gwlua').is_dir():
            self.skipTest('the engine is not fetched')
        for name in gamewatch_build.ENGINE_SOURCES:
            if not name.startswith('gwlua/'):
                continue
            text = gamewatch_build.edited(name, (engine / name).read_bytes().replace(b'\r\n', b'\n').decode('utf-8'))
            self.assertEqual(re.findall(r'lua_touserdata\( L, [^l]', text), ['lua_touserdata( L, 1'] if name == 'gwlua/gwlua.c' else [], name)     # l_create: ours
            self.assertEqual(text.count('luaL_newmetatable('), text.count('"__metatable"'), name)
            self.assertNotIn('lua_pushlightuserdata( L, bs )', text)

    def test_lua_is_the_last_of_its_version(self):
        lua = gamewatch_build.lua_checkout()
        if not (lua / 'lua.h').is_file():
            self.skipTest('Lua is not fetched')
        self.assertIn('#define LUA_VERSION_RELEASE\t"6"', (lua / 'lua.h').read_text(encoding='utf-8'))
        for name in gamewatch_build.LUA_SOURCES:
            self.assertTrue((lua / f'{name}.c').is_file(), name)

    def test_a_report_with_a_label_in_another_code_is_read(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'report.json'
            path.write_bytes(b'{"label": "caf\xe9"}')
            self.assertEqual(gamewatch_conversion.read_report(path), {'label': 'caf\ufffd'})

    def test_the_linux_window_links_no_x11_library(self):
        """A game must start on a PC with no X11: the two libraries are opened by name when it starts, as SDL does."""
        self.assertNotIn('X11', gamewatch_build.project_cmake('1'))
        window = (ROOT / 'native' / 'gamewatch_player' / 'gw_window.c').read_text(encoding='utf-8')
        calls = window.partition('#define X11_CALLS(CALL)')[2].partition('#define X11_POINTER')[0]
        names = set(re.findall(r'CALL\(\w+, (X\w+)\)', calls))
        self.assertGreater(len(names), 5)
        body = window.partition('X11_CALLS(X11_POINTER)')[2]
        self.assertEqual(set(re.findall(r'(?<![\w"])(X[A-Z][A-Za-z]+)\(', body)), set(), 'an X11 function called without its pointer')
        self.assertLessEqual(set(re.findall(r'p_(X\w+)', body)), names)

    def test_every_button_is_pressed_then_released(self):
        script = gamewatch_conversion.button_script([{'label': 'Drawn', 'place': [10, 20, 4, 6], 'keys': [-1, -1]},
                                                     {'label': 'Key', 'place': [0, 0, 0, 0], 'keys': [-1, 5]},
                                                     {'label': 'Neither', 'place': [0, 0, 0, 0], 'keys': [-1, -1]}], 120)
        self.assertEqual(script.splitlines(), ['30 mouse 12 23 1', '36 mouse 12 23 0', '60 key 1 b 1', '66 key 1 b 0', '90 mouse 12 23 1', '96 mouse 12 23 0'])
        self.assertEqual(gamewatch_conversion.button_script([]), '')

    def test_a_title_cannot_leave_its_string(self):
        header = gamewatch_build.game_header('A "B" \\ É ?', 'f' * 64)
        self.assertIn(r'#define GW_TITLE "A \"B\" \\ \303\211 \077"', header)


if __name__ == '__main__':
    unittest.main()
