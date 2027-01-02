"""LCD handhelds (Game & Watch): the reader of .mgw files, the profile and the edits of the engine, with no player's file.

What needs a compiler, the pinned engine and SDL2 is tools/gamewatch_selftest.py."""
import bz2
import hashlib
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from retrorecomp import gamewatch_build, gamewatch_conversion, gamewatch_rom, gamewatch_start  # noqa: E402
from retrorecomp.systems import UnsupportedConsoleError, get_profile  # noqa: E402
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
        with mock.patch.object(type(get_profile('gnw')), 'archived_rom_limits', (('.mgw', gamewatch_rom.MAX_FILE),)):       # as the day it opens
            self.assertEqual(gamewatch_rom.read_simulation(path).pictures, 1)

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
    def test_it_is_emulated_and_offered_in_no_installation(self):
        profile = get_profile('gnw')
        with mock.patch.dict(os.environ):
            os.environ.pop('RETRO_RECOMP_GAMEWATCH', None)
            self.assertFalse(profile.available())
            with self.assertRaises(UnsupportedConsoleError):
                profile.identify_path(Path('Game.mgw'), '.mgw', None)
        self.assertTrue(profile.emulated)
        self.assertEqual((profile.status, profile.developer_only, profile.linux), ('experimental', True, 'witnessed'))
        self.assertEqual(profile.cpus, ())
        with mock.patch.dict(os.environ, RETRO_RECOMP_GAMEWATCH='1'):
            self.assertIs(profile.identify_path(Path('Game.mgw'), '.mgw', None), profile)
            self.assertIsNone(profile.identify_path(Path('Game.bin'), '.bin', None))

    def test_a_cartridge_beside_a_simulation_is_read(self):
        """The shared reader of ZIPs asks every registered machine what it may hold: this one adds nothing to it before it opens (the review of 1 January
        2027), and its switch changes neither the answer nor the machine's stamp."""
        import zipfile
        from retrorecomp.compilation_inputs import profile_values
        from retrorecomp.systems import archived_rom_limits, profile_for_path
        from tests.test_nes import cartridge
        with tempfile.TemporaryDirectory() as folder:
            mixed, alone = Path(folder) / 'mixed.zip', Path(folder) / 'alone.zip'
            for path, games in ((mixed, {'Game.nes': cartridge(), 'Other.mgw': authored.archive(GAME)}), (alone, {'Other.mgw': authored.archive(GAME)})):
                with zipfile.ZipFile(path, 'w') as package:
                    for name, data in games.items():
                        package.writestr(name, data)
            values = []          # what the stamp takes of the profile
            for switch in ('0', '1'):
                with mock.patch.dict(os.environ, RETRO_RECOMP_GAMEWATCH=switch):
                    self.assertNotIn('.mgw', archived_rom_limits())
                    self.assertEqual(profile_for_path(mixed).id, 'nes')
                    with self.assertRaises(UnsupportedConsoleError):
                        profile_for_path(alone)
                    values.append(profile_values(get_profile('gnw')))
            self.assertEqual(*values)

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


class Build(unittest.TestCase):
    def test_an_engine_that_moved_is_refused(self):
        for name, edits in gamewatch_build.EDITS.items():
            text = '\n'.join(old for old, _, count in edits for _ in range(count))
            self.assertIn('Retro-Recomp', gamewatch_build.edited(name, text))
            with self.assertRaises(gamewatch_build.GamewatchBuildError):
                gamewatch_build.edited(name, 'another text')

    def test_the_pinned_engine_takes_the_edits(self):
        engine = gamewatch_build.checkout()
        if not (engine / 'gwlua').is_dir():
            self.skipTest('the engine is not fetched')
        for name in gamewatch_build.EDITS:
            gamewatch_build.edited(name, (engine / name).read_bytes().replace(b'\r\n', b'\n').decode('utf-8'))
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
