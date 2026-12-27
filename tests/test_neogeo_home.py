"""Home held by the program (retrorecomp/neogeo_home.py): the mark in the system ROM, and what changes with it and without it."""
import struct
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from zipfile import ZipFile

from retrorecomp import neogeo_build, neogeo_home
from retrorecomp.neogeo_validation import extended_routes, qualification_routes, route_arguments
from retrorecomp.paths import ROOT

FIRMWARE = {'sha256': 'a' * 64}


def program(mark=neogeo_home.MARK, features=1) -> bytes:
    """An authored system ROM as an archive stores it: the two bytes of each word exchanged."""
    data = bytearray(0x800)
    data[0x600:0x600 + len(mark)] = mark
    struct.pack_into('>HH', data, 0x608, 0x0100, features)
    data[0::2], data[1::2] = data[1::2], data[0::2]
    return bytes(data)


class HomeCase(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def bios(self, data, name='sp-s2.sp1') -> Path:
        path = self.root / 'bios.zip'
        with ZipFile(path, 'w') as archive:
            archive.writestr(name, data)
        return path

    def cartridge(self, ngh=0x001) -> Path:
        lengths = [512, 131072, 65536, 0, 0, 128]
        header = bytearray(4096)
        header[:4] = b'NEO\x01'
        struct.pack_into('<9I', header, 4, *lengths, 1992, 1, 0)
        struct.pack_into('<I', header, 40, ngh)
        path = self.root / 'cartridge.neo'
        path.write_bytes(header + bytes(sum(lengths)))
        return path


class TheMarkTests(HomeCase):
    def test_the_twelve_bytes_of_an_archive(self):
        stored = program()
        self.assertEqual(stored[0x600:0x60c], bytes.fromhex('654e466f6572006500010100'))
        self.assertTrue(neogeo_home.home_by_program(self.bios(stored)))
        self.assertTrue(neogeo_home.home_by_program(self.bios(stored, 'neogeo/SP-S2.SP1')))

    def test_no_mark_no_bit_or_no_system_rom_is_no_home(self):
        for data in (program(mark=b'NeoFreeX'), program(mark=b'neofree\0'), program(features=0), program(features=0xfffe), bytes(0x800), b'short', b''):
            self.assertFalse(neogeo_home.home_by_program(self.bios(data)))
        self.assertFalse(neogeo_home.home_by_program(self.bios(program(), 'sp-other.sp1')))
        self.assertTrue(neogeo_home.home_by_program(self.bios(program(features=0x8003))))     # other bits are not ours to judge


class TheBuildTests(HomeCase):
    def project(self, data, ngh=0x001, aes=True) -> tuple[str, str]:
        """The two headers as `prepare_project` writes them, then what `staged` leaves of them."""
        self.cartridge(ngh)
        bios = self.bios(data)
        engine = self.root / 'engine'
        engine.mkdir(exist_ok=True)
        for name in ('geo_m68k.c', 'reference_m68k.c'):
            (engine / name).write_text('#include "geo_z80.h"\n' + f'x = {neogeo_home.STATUS_BIT};\n' * 2, encoding='utf-8')
        firmware = dict(FIRMWARE, aes={'sha256': 'b' * 64}) if aes else FIRMWARE
        with mock.patch('retrorecomp.neogeo.validate_bios', return_value=firmware):
            before = neogeo_build.mode_config(self.root / 'cartridge.neo', bios), neogeo_build.state_config(self.root / 'cartridge.neo', bios, 'Authored')
            for name, text in zip(('ng_game.h', 'retro16_state_config.h'), before):
                (self.root / name).write_text(text, encoding='utf-8')
            neogeo_home.staged(self.root)
        return before, tuple((self.root / name).read_text(encoding='utf-8') for name in ('ng_game.h', 'retro16_state_config.h'))

    def test_without_the_mark_the_project_is_that_of_before(self):
        for data, ngh in ((program(features=0), 0x001), (program(features=0), 0x236), (program(), 0x236)):   # 0x236: arcade only
            for aes in (True, False):
                before, after = self.project(data, ngh, aes)
                self.assertEqual(after, before)
                self.assertNotIn('rr_ng_home_held', (self.root / 'engine/geo_m68k.c').read_text(encoding='utf-8'))

    def test_a_project_without_a_game_is_left_alone(self):
        neogeo_home.staged(self.root)
        self.assertEqual(neogeo_home.routes(self.root, 'authored', {'play': 1, 'aes-play': 2}), {'play': 1, 'aes-play': 2})

    def test_the_console_bios_no_mode_starts_leaves_the_projects_copy_only(self):
        self.project(program())
        path = self.root / 'bios.zip'
        def add_console():
            with ZipFile(path, 'a') as archive:
                archive.writestr('neo-epo.bin', b'console')
        add_console()
        with ZipFile(path) as archive:
            before = {name: archive.read(name) for name in archive.namelist()}
        neogeo_home.drop_console_bios(path)
        with ZipFile(path) as archive:
            self.assertEqual({name: archive.read(name) for name in archive.namelist()}, {name: data for name, data in before.items() if name != 'neo-epo.bin'})
        kept = path.read_bytes()
        neogeo_home.drop_console_bios(path)
        self.assertEqual(path.read_bytes(), kept)
        self.assertEqual([item.name for item in self.root.glob('bios*')], ['bios.zip'])
        self.project(program(features=0))                       # no mark: F11 has the console, its BIOS stays
        add_console()
        with mock.patch('retrorecomp.neogeo.validate_bios', return_value=FIRMWARE):
            neogeo_home.staged(self.root)
        with ZipFile(path) as archive:
            self.assertIn('neo-epo.bin', archive.namelist())

    def test_the_options_page_offers_no_console_with_the_mark(self):
        from retrorecomp.options_service import firmware_status
        found = dict(FIRMWARE, aes={'sha256': 'b' * 64})
        for data, key in ((program(), 'ng_bios_valid'), (program(features=0), 'ng_bios_dual')):
            with mock.patch('retrorecomp.neogeo.validate_bios', return_value=found):
                self.assertEqual(firmware_status(lambda name, **values: name, 'en', 'ng_bios', str(self.bios(data))), (True, key))
        with mock.patch('retrorecomp.neogeo.validate_bios', side_effect=ValueError('refused')):
            self.assertEqual(firmware_status(lambda name, **values: name, 'en', 'ng_bios', str(self.bios(program()))), (False, 'ng_bios_invalid'))

    def test_with_the_mark_home_takes_the_place_of_the_console(self):
        before, (mode, state) = self.project(program())
        self.assertIn('#define RR_NG_AES_AVAILABLE 1\n', before[0])
        self.assertIn('#define RR_NG_AES_AVAILABLE 0\n', mode)
        self.assertEqual(mode.count('#define RR_NG_HOME_AVAILABLE 1\n'), 1)
        self.assertIn('#define RR_NG_ARCADE_ONLY 0', mode)
        old = next(row for row in before[1].split('\n') if row.startswith('#define RR16_STATE_ROM '))
        value = old.removeprefix('#define RR16_STATE_ROM ')
        self.assertIn('#define RR_NG_SAVE_ROM ' + value, state)                   # one file of scores for both modes
        rows = [row for row in state.split('\n') if row.startswith('#define RR16_STATE_ROM ')]
        self.assertEqual(len(rows), 1)
        self.assertRegex(rows[0], r'^#define RR16_STATE_ROM \(rr_ng_home\(\)\?"[0-9a-f]{64}":\(')
        self.assertNotIn(rows[0].split('"')[1], value)                            # a state of one mode is refused in the other
        rest = lambda text: [row for row in text.split('\n') if 'STATE_ROM' not in row and 'SAVE_ROM' not in row]
        self.assertEqual(rest(state), rest(before[1]))
        self.assertIn('rr_ng_home_held', (self.root / 'engine/geo_m68k.c').read_text(encoding='utf-8'))

    def test_arcade_only_is_one_condition(self):
        self.assertFalse(neogeo_home.home_available(self.cartridge(0x236), self.bios(program())))
        with mock.patch('retrorecomp.neogeo_build.aes_compatible', side_effect=lambda path: True):
            self.assertTrue(neogeo_home.home_available(self.cartridge(0x236), self.bios(program())))

    def test_the_build_calls_the_extension_and_nothing_replaces_its_functions(self):
        text = (ROOT / 'retrorecomp/neogeo_build.py').read_text(encoding='utf-8')
        self.assertEqual((text.count('extension.staged(project)'), text.count('extension.routes(project,set_name,routes)')), (1, 1))
        self.assertNotIn('neogeo_build.', (ROOT / 'retrorecomp/neogeo_home.py').read_text(encoding='utf-8').split('"""', 2)[2])

    @unittest.skipUnless((ROOT / '.deps/geolith-libretro/src/geo.c').is_file(), 'needs the pinned Geolith sources')
    def test_the_engine_moves_only_with_the_mark(self):
        def engine(name, **options):
            neogeo_build.prepare_project(self.root / name, **options)
            return {path.relative_to(self.root / name).as_posix(): path.read_bytes() for path in (self.root / name / 'engine').rglob('*') if path.is_file()}
        plain = engine('plain')
        self.assertEqual(engine('without', extension=neogeo_home), plain)
        neogeo_home.patch_engine(self.root / 'without/engine')
        changed = {path for path, data in plain.items() if (self.root / 'without' / path).read_bytes() != data}
        self.assertEqual(changed, {'engine/geo_m68k.c', 'engine/reference_m68k.c'})
        text = (self.root / 'without/engine/geo_m68k.c').read_text(encoding='utf-8')
        self.assertEqual((text.count(neogeo_home.HELD_BIT), text.count(neogeo_home.STATUS_BIT), text.count('extern int rr_ng_home_held;')), (2, 0, 1))


class TheRoutesTests(unittest.TestCase):
    def test_the_home_routes_are_played_in_home(self):
        self.assertEqual(route_arguments('home-play'), ['--home'])
        self.assertEqual(route_arguments('home-enhanced-play'), ['--home', '--enhanced'])
        self.assertEqual(route_arguments('aes-play'), ['--aes'])
        self.assertEqual(route_arguments('aes-enhanced-play'), ['--aes', '--enhanced'])
        self.assertEqual(route_arguments('enhanced-play'), ['--enhanced'])
        self.assertEqual(route_arguments('play'), [])

    def test_they_take_the_place_of_the_consoles_in_the_routes_of_the_game(self):
        planned = extended_routes('authored', {'authored': {'end-extra': (30, '0 00 00 0 0\n'), 'home-end': (30, '0 00 00 0 0\n')}})
        kept = dict(planned)
        with mock.patch.object(neogeo_home, 'project_home', return_value=True):
            routes = neogeo_home.routes(Path('.'), 'authored', planned)
        self.assertEqual(planned, kept)
        self.assertEqual(set(routes), {*qualification_routes('authored'), 'end-extra', 'home-end', 'home-attract', 'home-play', 'home-actions'})
        self.assertEqual({name: routes[name] for name in kept}, kept)

    def test_a_developer_plan_asks_for_home_only_where_it_is_and_replaces_nothing(self):
        plan = lambda name: extended_routes('authored', {'authored': {name: (30, '0 00 00 0 0\n')}})
        with mock.patch.object(neogeo_home, 'project_home', return_value=False), self.assertRaisesRegex(ValueError, 'unavailable machine mode'):
            neogeo_home.routes(Path('.'), 'authored', plan('home-end'))
        with mock.patch.object(neogeo_home, 'project_home', return_value=True):
            for name in ('home-attract', 'home-play', 'home-actions'):
                with self.assertRaisesRegex(ValueError, 'cannot replace a mandatory route'):
                    neogeo_home.routes(Path('.'), 'authored', plan(name))


class TheGameTests(unittest.TestCase):
    def test_the_log_says_only_what_was_seen(self):
        text = lambda mvs, home: neogeo_home.both_modes_text({'saves_read_by_the_other_mode': {'mvs': mvs, 'home': home}})
        self.assertIn('scores of Arcade read in Home, scores of Home read in Arcade.', text(True, True))
        self.assertTrue(text(True, None).endswith('scores of Arcade read in Home.'))
        self.assertIn('no score was written', text(None, None))

    def test_the_save_and_the_learned_paths_stay_the_boards(self):
        saves = (ROOT / 'native/neogeo_persistence.c').read_text(encoding='utf-8')
        self.assertEqual(saves.count('RR16_STATE_ROM'), 1)                              # the default of RR_NG_SAVE_ROM only
        main = (ROOT / 'native/neogeo_main.c').read_text(encoding='utf-8')
        self.assertIn('return aes_mode?RR_NG_AES_IDENTITY:RR_NG_MVS_IDENTITY;', main)
        self.assertLess(main.index('rr_ng_home_held=home_mode;'), main.index('geo_init()') if 'geo_init()' in main else main.index('geo_set_system('))

    def test_what_the_bios_says_is_shown_and_never_used(self):
        for name in ('neogeo_main.c', 'hostkit/adapters/rrhk_ng.c'):
            text = (ROOT / 'native' / name).read_text(encoding='utf-8').lower()
            rows = [row for row in text.split('\n') if '0x10fd82' in row]
            self.assertEqual(len(rows), 1 if name == 'neogeo_main.c' else 0)
            self.assertTrue(all('fprintf' in row for row in rows))


if __name__ == '__main__':
    unittest.main()
