"""The per-game tables after 1.15.0 (Arthur, 7 December 2026), beside the guns (test_gun_rows.py): a row added, changed or
removed moves no stamp, and converts again only the game it is about. The rows are data in no stamp; each game's request
holds what its conversion uses of them (retrorecomp/request_rows.py).

game_rows_reference.json holds what every lookup of the tables answered before they moved (14 December 2026): the games of
the present tables keep their rows. A row changed on purpose later is changed there too.
"""
import hashlib
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from retrorecomp import (amiga, amiga_conversion, compilation_inputs as inputs, cover_titles, gun_rows, megadrive, megadrive_cartridges,
                         megadrive_hardware, megadrive_multitap, megadrive_rom, nes_catalog, peripherals, psx, psx_guns,
                         snes_multitap, snes_routes, supernintendo)
from retrorecomp.batch import BatchItem
from retrorecomp.freshness import request_parts
from retrorecomp.systems import get_profile
from tests.test_stamp_growth import listed_names, moved_by

REFERENCE = json.loads((Path(__file__).parent / 'game_rows_reference.json').read_text(encoding='utf-8'))
DATA_MODULES = ('md_rows', 'megadrive_cartridges', 'snes_rows', 'amiga_rows', 'nes_rows', 'cover_aliases', 'gun_rows')
NES_HEADER = b'NES\x1a' + bytes(12)


def plain(value):
    return json.loads(json.dumps(value))


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


class PresentTableTests(unittest.TestCase):
    def test_mega_drive(self):
        old = REFERENCE['md']
        self.assertEqual(plain(megadrive.PROFILES), old['profiles'])
        self.assertEqual(plain(megadrive_multitap.JCART_DUMPS), old['jcart'])
        self.assertEqual(plain(megadrive_multitap.TEAM_PLAYER_DUMPS), old['team_player'])
        self.assertEqual(plain(megadrive_hardware.EEPROM_PRODUCTS), old['eeprom'])
        self.assertEqual(plain(megadrive_cartridges.HEADERLESS), old['headerless'])
        self.assertEqual(sorted(megadrive_cartridges.PROTOTYPES_WITHOUT_HEADER), old['prototypes'])

    def test_the_mega_drive_dumps_that_get_the_six_button_pad(self):
        """A row replaces the header's word: a listed dump whose header holds '6' at $190 says it again. WWF Royal Rumble's header
        does not say it; its code reads the pad."""
        six = {'eb19bda4982366a2fd43d65ab8a7f9709d83a8cc902c14a682c088c16359c263': 'Beyond Oasis',
               'ec6cee3af3cc7cc6113d1443d5b5c27f18c2506d5ef61a453a42d6655c5e07c4': 'Comix Zone',
               'f8feee8e3f2768bec97419c3b278a87827e248fa4d5ae35a1af46a14366c6856': 'Contra - Hard Corps',
               'e8d4514ebcb91e09ffa636268660e7b3e24317e95179c3a9572f58c40866b747': 'Mortal Kombat II',
               'fa8d80b0646fe463bea669c14590ddbfe0a55142ae924098503185b864cc66a4': 'WWF Royal Rumble'}
        self.assertEqual({sha: row['title'] for sha, row in megadrive.PROFILES.items() if row.get('six_buttons')}, six)

    def test_super_nintendo(self):
        old = REFERENCE['snes']
        self.assertEqual(plain(supernintendo.PROFILES), old['profiles'])
        self.assertEqual({sha: snes_multitap.multitap_pads(sha) for sha in snes_multitap.MULTITAP_GAMES}, old['multitap'])
        self.assertEqual(plain({sha: [[route.name, route.frames, route.script_sha256(), route.metadata()]
                                      for route in snes_routes.authored_routes(sha)] for sha in snes_routes.ROUTES}), old['routes'])

    def test_playstation(self):
        for serial, (devices, choice, port, described) in REFERENCE['psx'].items():
            with self.subTest(serial):
                self.assertEqual([list(psx_guns.devices(serial)), psx_guns.choice(serial), psx_guns.gun_port(serial),
                                  psx_guns.describe(serial)], [devices, choice, port, described])
        self.assertEqual(set(psx_guns.GUNS) | {'SLUS-99999'}, set(REFERENCE['psx']))

    def test_amiga(self):
        old = REFERENCE['amiga']
        self.assertEqual(sorted(amiga.SLAVES_FOR_A_68020), old['slaves'])
        self.assertEqual(sorted(amiga_conversion.CPU_STOCK_ONLY), old['stock_only'])
        for identity, (stops, routes) in old['routes'].items():
            with self.subTest(identity=identity[:8]):
                self.assertEqual(amiga_conversion.route_stops(identity), stops)
                self.assertEqual({name: digest(amiga_conversion.route_events(identity, name, frames, 0x59))
                                  for name, frames in (('main', 3000), ('explore', 3000), ('long-1', 18000))}, routes)

    def test_nes_and_cover_names(self):
        for name, expected in REFERENCE['nes'].items():
            with self.subTest(name):
                self.assertEqual([nes_catalog.zapper_game(NES_HEADER, name), nes_catalog.zapper_optional(name),
                                  nes_catalog.four_score_game(NES_HEADER, name)], expected)
        for name, expected in REFERENCE['covers'].items():
            with self.subTest(name):
                self.assertEqual(cover_titles.search_queries(name, name), expected)


class StampTests(unittest.TestCase):
    def test_the_rows_are_in_no_stamp(self):
        for module in DATA_MODULES + ('request_rows',):
            self.assertNotIn('retrorecomp.' + module, listed_names(), module)

    def test_a_row_moves_no_stamp(self):
        self.assertEqual(moved_by(['retrorecomp.' + module for module in DATA_MODULES]), set())
        # The positive controls: the code that reads the tables stays an input of its machines.
        for module, machines in (('megadrive', {'md', 's32x'}), ('supernintendo', {'snes'}), ('nes_catalog', {'nes'}),
                                 ('psx_guns', {'psx'}), ('amiga_conversion', {'amiga', 'a1200'})):
            self.assertLessEqual(machines, {system for system, _, _ in moved_by(['retrorecomp.' + module])}, module)


class RequestTests(unittest.TestCase):
    """What a game's request holds, through freshness.request_parts: what the batch compares and what it writes in the
    receipt. The readers are stood in for (no ROM)."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.games = {}

        def read(path):
            return self.games[Path(path)]

        for system in ('md', 'snes', 's32x', 'nes'):
            item = patch.object(get_profile(system), 'read_rom', read)
            item.start()
            self.addCleanup(item.stop)
        for target, name, value in ((psx, 'read_input', lambda path: self.games[Path(path)]),
                                    (psx, 'machine_identity', lambda item, bios: 'bios:openbios')):
            item = patch.object(target, name, value)
            item.start()
            self.addCleanup(item.stop)

    def game(self, system, name, sha='a' * 64, *, product='', serial=None):
        path = self.folder / system / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(b'stand-in')
        data = bytearray(0x400)
        data[0x180:0x180 + len(product)] = product.encode('ascii')
        data[:16] = NES_HEADER if system == 'nes' else data[:16]
        self.games[path] = SimpleNamespace(path=path, crc32=1, sha256=sha, data=bytes(data), serial=serial, video_standard='ntsc')
        return BatchItem(path=path, title=path.stem, system=system, sha256=sha)

    def parts(self, item, **options):
        return request_parts(item, {'use_cover': False, **options})

    def held(self, item, **settings):
        get_profile(item.system).request_identity(item, {}, settings)
        return settings.get('rows', {})

    def check(self, games, changes):
        """`changes`: (label, patches, the games that must convert again). Every other game's request stays as it was, and a
        game that moved moves in its game part (a full conversion), never in its host part."""
        before = {key: self.parts(item) for key, item in games.items()}
        for label, patches, expected in changes:
            for item in patches:
                item.start()
            try:
                after = {key: self.parts(item) for key, item in games.items()}
            finally:
                for item in reversed(patches):
                    item.stop()
            with self.subTest(label):
                self.assertEqual({key for key in games if after[key]['request'] != before[key]['request']}, set(expected))
                self.assertEqual({key for key in games if after[key]['game'] != before[key]['game']}, set(expected))
                self.assertEqual([after[key]['host'] for key in games], [before[key]['host'] for key in games])

    def table(self, module, name, *, add=None, remove=None, change=None):
        """One row of a dict table added, changed or removed, as a later release would."""
        rows = dict(getattr(module, name))
        rows.update(add or {})
        rows.update(change or {})
        if remove:
            del rows[remove]
        return patch.object(module, name, rows)

    def test_a_game_without_a_row_holds_nothing(self):
        for system in ('md', 'snes', 's32x', 'nes', 'psx', 'amiga', 'a1200'):
            with self.subTest(system):
                self.assertEqual(self.held(self.game(system, 'Plain Game.bin')), {})

    def test_mega_drive_and_32x(self):
        sonic, jcart = next(iter(megadrive.PROFILES)), next(iter(megadrive_multitap.JCART_DUMPS))
        games = {'new': self.game('md', 'new.md', '1' * 64), 'listed': self.game('md', 'listed.md', sonic),
                 'jcart': self.game('md', 'jcart.md', jcart), 'eeprom': self.game('md', 'e.md', '2' * 64, product='GM T-12046 -00'),
                 'eeprom32x': self.game('s32x', 'e.32x', '3' * 64, product='GM T-81406 -00'), 'plain': self.game('md', 'p.md', '4' * 64)}
        # What is held is what the conversion itself looks up.
        self.assertEqual(self.held(games['listed'])['cartridge']['id'], megadrive.profile_for(self.games[games['listed'].path])['id'])
        self.assertEqual(self.held(games['jcart']), {'multitap': 'j_cart'})
        self.assertEqual(megadrive_multitap.detect(self.games[games['jcart'].path])['multitap'], 'j_cart')
        self.assertEqual(plain(self.held(games['eeprom'])), {'eeprom': ['X24C01', 'sega']})
        self.assertEqual(megadrive_hardware.eeprom_device(self.games[games['eeprom'].path])['chip'], 'X24C01')
        new = '1' * 64
        row = {'id': 'new', 'title': 'New', 'prefix': 'game', 'sonic': False}
        self.check(games, (
            ('profile added', [self.table(megadrive, 'PROFILES', add={new: row})], ['new']),
            ('profile changed', [self.table(megadrive, 'PROFILES', change={sonic: {**megadrive.PROFILES[sonic], 'six_buttons': True}})], ['listed']),
            ('profile removed', [self.table(megadrive, 'PROFILES', remove=sonic)], ['listed']),
            ('J-Cart added', [self.table(megadrive_multitap, 'JCART_DUMPS', add={new: 'New'})], ['new']),
            ('J-Cart renamed', [self.table(megadrive_multitap, 'JCART_DUMPS', change={jcart: 'Another title'})], []),
            ('J-Cart removed', [self.table(megadrive_multitap, 'JCART_DUMPS', remove=jcart)], ['jcart']),
            ('Team Player added', [self.table(megadrive_multitap, 'TEAM_PLAYER_DUMPS', add={new: 'New'})], ['new']),
            ('EEPROM board changed', [self.table(megadrive_hardware, 'EEPROM_PRODUCTS', change={'T-12046': ('X24C02', 'sega')})], ['eeprom']),
            ('EEPROM board removed', [self.table(megadrive_hardware, 'EEPROM_PRODUCTS', remove='T-81406')], ['eeprom32x']),
            ('headerless added', [self.table(megadrive, 'HEADERLESS', add={new: {'id': 'h', 'title': 'H', 'regions': 4}})], ['new']),
        ))
        # A headerless dump holds its entry; a change or a removal converts it again.
        sha = next(iter(megadrive_cartridges.HEADERLESS))
        entry = megadrive_cartridges.HEADERLESS[sha]
        self.check({'headerless': self.game('md', 'h.md', sha), 'plain': games['plain']}, (
            ('headerless changed', [self.table(megadrive, 'HEADERLESS', change={sha: {**entry, 'regions': 8}})], ['headerless']),
            ('headerless removed', [self.table(megadrive, 'HEADERLESS', remove=sha),
                                    self.table(megadrive, 'PROFILES', remove=sha)], ['headerless']),
        ))
        # A prototype is refused before it can be converted: its list reaches no request.
        with patch.object(megadrive_rom, 'PROTOTYPES_WITHOUT_HEADER', frozenset({'4' * 64})):
            self.assertEqual(self.held(games['plain']), {})

    def test_super_nintendo(self):
        listed = next(iter(supernintendo.PROFILES))
        taps = next(sha for sha in snes_multitap.MULTITAP_GAMES if sha not in supernintendo.PROFILES)
        routed = next(iter(snes_routes.ROUTES))
        games = {'new': self.game('snes', 'new.sfc', '1' * 64), 'listed': self.game('snes', 'listed.sfc', listed),
                 'taps': self.game('snes', 'taps.sfc', taps), 'routed': self.game('snes', 'routed.sfc', routed)}
        self.assertEqual(self.held(games['taps']), {'multitap_pads': snes_multitap.multitap_pads(taps)})
        self.assertNotIn('authored_routes', self.held(games['routed']))       # the Standard level plays no authored route
        self.assertEqual(self.held(games['routed'], scan_budget={'machine': {'advanced': True}})['authored_routes'],
                         snes_routes.route_entries(routed))
        new = '1' * 64
        row = {'id': 'new', 'title': 'New', 'legacy_functions': False}
        entry = snes_routes.route_entries(routed)[0]
        self.check(games, (
            ('profile added', [self.table(supernintendo, 'PROFILES', add={new: row})], ['new']),
            ('profile changed', [self.table(supernintendo, 'PROFILES', change={listed: {**supernintendo.PROFILES[listed], 'title': 'T'}})], ['listed']),
            ('profile removed', [self.table(supernintendo, 'PROFILES', remove=listed)], ['listed']),
            ('multitap added', [self.table(snes_multitap, 'MULTITAP_GAMES', add={new: {'title': 'N', 'pads': 3, 'source': 's'}})], ['new']),
            ('multitap removed', [self.table(snes_multitap, 'MULTITAP_GAMES', remove=taps)], ['taps']),
            ('route added, Standard level', [self.table(snes_routes, 'ROUTES', add={new: entry})], []),
        ))
        # From the Extended level on the authored routes are part of the request.
        before = {key: self.parts(item, scan_level='extended')['game'] for key, item in games.items()}
        for label, rows, expected in (('added', self.table(snes_routes, 'ROUTES', add={new: entry}), {'new'}),
                                      ('changed', self.table(snes_routes, 'ROUTES', change={routed: {**entry, 'frames': entry['frames'] + 1}}), {'routed'}),
                                      ('removed', self.table(snes_routes, 'ROUTES', remove=routed), {'routed'})):
            with self.subTest('route ' + label), rows:
                self.assertEqual({key for key in games if self.parts(games[key], scan_level='extended')['game'] != before[key]}, expected)

    def test_playstation(self):
        serial = next(iter(psx_guns.GUNS))
        games = {'new': self.game('psx', 'new.cue', serial='SLUS-99999'), 'gun': self.game('psx', 'gun.cue', serial=serial),
                 'plain': self.game('psx', 'plain.cue', serial='SLUS-00000')}
        self.assertEqual(self.held(games['gun'])['gun'], psx_guns.describe(serial))
        row = psx_guns.GUNS[serial]
        self.check(games, (
            ('gun added', [self.table(psx_guns, 'GUNS', add={'SLUS-99999': (psx_guns.GUNCON, psx_guns.PAD, 'listed', 'New')})], ['new']),
            ('gun changed', [self.table(psx_guns, 'GUNS', change={serial: (psx_guns.GUNCON, psx_guns.GUNCON, row[2], row[3])})], ['gun']),
            ('gun removed', [self.table(psx_guns, 'GUNS', remove=serial)], ['gun']),
            ('choice added', [self.table(psx_guns, 'CHOICE', add={serial: psx_guns.PAD_FIRST})], ['gun']),
        ))

    def test_amiga(self):
        answered = next(iter(amiga_conversion.ROUTE_ANSWERS))
        for system in ('amiga', 'a1200'):
            games = {'new': self.game(system, 'new.lha', '1' * 64), 'answered': self.game(system, 'a.lha', answered),
                     'plain': self.game(system, 'p.lha', '4' * 64)}
            self.assertEqual(self.held(games['answered'])['route_answer'], amiga_conversion.ROUTE_ANSWERS[answered])
            new = '1' * 64
            changes = []
            for name, value in (('ROUTE_ANSWERS', {'frames': 100, 'then': 1, 'events': []}), ('ROUTE_STOPS', 'stops in its menu'),
                                ('ROUTE_PLAYER2', {'events': [(1, 2, 'joy2', 4, 1)]}), ('CPU_STOCK_ONLY', 'a timing loop')):
                changes.append((name + ' added', [self.table(amiga_conversion, name, add={new: value})], ['new']))
            changes.append(('answer changed', [self.table(amiga_conversion, 'ROUTE_ANSWERS', change={answered: {
                **amiga_conversion.ROUTE_ANSWERS[answered], 'frames': 8000}})], ['answered']))
            changes.append(('answer removed', [self.table(amiga_conversion, 'ROUTE_ANSWERS', remove=answered)], ['answered']))
            self.check(games, changes)

    def test_nes(self):
        games = {'new': self.game('nes', 'New Gun Game (USA).nes', '1' * 64), 'gun': self.game('nes', 'Duck Hunt (World).nes', '2' * 64),
                 'four': self.game('nes', 'Gauntlet II.nes', '3' * 64), 'plain': self.game('nes', 'Contra.nes', '4' * 64)}
        self.assertEqual(self.held(games['gun']), {'zapper': True})
        self.assertEqual(self.held(games['four']), {'four_score': True})
        self.check(games, (
            ('Zapper title added', [patch.object(nes_catalog, 'ZAPPER_TITLES', (*nes_catalog.ZAPPER_TITLES, 'New Gun Game'))], ['new']),
            ('Zapper title removed', [patch.object(nes_catalog, 'ZAPPER_TITLES', tuple(t for t in nes_catalog.ZAPPER_TITLES if t != 'Duck Hunt'))], ['gun']),
            ('Zapper made optional', [patch.object(nes_catalog, 'ZAPPER_OPTIONAL', (*nes_catalog.ZAPPER_OPTIONAL, 'Duck Hunt'))], ['gun']),
            ('Four Score title added', [patch.object(nes_catalog, 'FOUR_SCORE_TITLES', (*nes_catalog.FOUR_SCORE_TITLES, 'New Gun Game'))], ['new']),
            ('Four Score title removed', [patch.object(nes_catalog, 'FOUR_SCORE_TITLES', ())], ['four']),
        ))

    def test_an_amiga_slave_row_changes_the_machine_not_a_request(self):
        # SLAVES_FOR_A_68020 decides which machine an install is; the machine is the request's `system`, so the row itself
        # holds nothing and only that install becomes another game (test_amiga_profile.py: the identification).
        item = self.game('amiga', 'x.lha')
        before = self.parts(item)['request']
        with patch.dict(amiga.SLAVES_FOR_A_68020, {'a' * 64: 'authored'}):
            self.assertEqual(self.parts(item)['request'], before)

    def test_a_cover_alias_makes_no_game_stale(self):
        item = self.game('md', 'Castle of Illusion.md')
        before = self.parts(item)['request']
        with patch.dict(cover_titles.TITLE_ALIASES, {'castleofillusion': 'Another Box'}):
            self.assertEqual(self.parts(item)['request'], before)
            self.assertIn('Another Box', cover_titles.search_queries('Castle of Illusion', 'Castle of Illusion'))


class FileChoiceTests(unittest.TestCase):
    """What the file's name or the player's firmware decides is in the request: an export is « up to date » only for the same."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def request(self, system, name, data=bytes(0x2000), **options):
        path = self.root / name
        path.write_bytes(data)
        settings = {}
        get_profile(system).request_identity(SimpleNamespace(path=path, sha256='e' * 64, title='Game', cover=None), options, settings)
        return settings

    def test_the_standard_a_name_proposes(self):
        nes = NES_HEADER[:4] + bytes([2, 1]) + bytes(10) + bytes(0x8000 + 0x2000)
        for system, suffix, data in (('coleco', '.col', bytes(0x2000)), ('sg1000', '.sg', bytes(0x2000)), ('sms', '.sms', bytes(0x8000)),
                                     ('nes', '.nes', nes)):
            with self.subTest(system):
                usa, europe = (self.request(system, f'Game ({market}){suffix}', data) for market in ('USA', 'Europe'))
                self.assertEqual((usa['proposed_standard'], europe['proposed_standard']), ('ntsc', 'pal'))
                forced = self.request(system, f'Game (Europe){suffix}', data, standard_override='ntsc')
                self.assertNotIn('proposed_standard', forced)

    def test_a_firmware_the_conversion_refuses_is_not_the_one_it_falls_back_to(self):
        wrong = self.root / 'wrong.rom'
        wrong.write_bytes(b'not a system ROM')
        for system, option, key in (('msx', 'msx_bios', 'msx_bios'), ('msx2', 'msx2_bios', 'msx2_bios'), ('msx2plus', 'msx2plus_bios', 'msx2plus_bios'),
                                    ('zxs', 'zxs_rom48', 'zx_rom'), ('msx2plus', 'msx2plus_diskrom', 'msx2plus_diskrom'),
                                    ('cpc', 'cpc_system', 'cpc_system')):
            with self.subTest(option):
                none, gone = (self.request(system, 'game.rom', **chosen) for chosen in ({}, {option: str(self.root / 'gone.rom')}))
                refused = self.request(system, 'game.rom', **{option: str(wrong)})
                self.assertNotEqual(none.get(key), gone[key])
                self.assertNotEqual(none.get(key), refused[key])

    def test_the_basic_half_beside_a_cpc_system_rom_counts(self):
        from retrorecomp import cpc_firmware
        halves = bytes([1]) * cpc_firmware.HALF_BYTES, bytes([2]) * cpc_firmware.HALF_BYTES
        (self.root / 'os.rom').write_bytes(halves[0])
        (self.root / 'basic.rom').write_bytes(halves[1])
        known = {hashlib.sha1(b''.join(halves)).hexdigest(): ('cpc_system', 'authored', 'cpc6128')}
        with patch.object(cpc_firmware, 'DIGESTS', known):
            whole = self.request('cpc', 'game.dsk', cpc_system=str(self.root / 'os.rom'))
            (self.root / 'basic.rom').unlink()
            cpc_firmware._folder_halves.cache_clear()       # two changes of a folder within one tick of its clock look like none
            other = self.request('cpc', 'game.dsk', cpc_system=str(self.root / 'os.rom'))
        self.assertEqual(whole['cpc_system'], hashlib.sha256(b''.join(halves)).hexdigest())
        self.assertNotEqual(whole['cpc_system'], other['cpc_system'])

    def test_the_mega_drive_analysis_is_found_again_as_it_was_saved(self):
        rows = {**megadrive_hardware.EEPROM_PRODUCTS, 'pal': ('pal',)}
        self.assertNotEqual(plain(rows), rows)          # why console16 compares the saved form
        source = Path(megadrive.__file__).with_name('console16.py').read_text(encoding='utf-8')
        self.assertIn("json.loads(cache.read_text(encoding='utf-8')) == json.loads(json.dumps(identity))", source)


class LookupSafetyTests(unittest.TestCase):
    """What a removed row or a damaged file must not do (review of the gun tables, 14 December 2026)."""

    def test_every_other_file_name_of_a_gun_table_has_its_title(self):
        titles = {row['title'] for row in gun_rows.LIGHT_PHASER}
        for name, (title, _) in gun_rows.LIGHT_PHASER_NAMES.items():
            self.assertIn(title, titles, name)
        for system, names in gun_rows.CARTRIDGE_NAMES.items():
            titles = {row['title'] for row in gun_rows.CARTRIDGES if row['system'] == system}
            for name, title in names.items():
                self.assertIn(title, titles, name)

    def test_a_title_removed_under_its_other_name_is_no_gun(self):
        with patch.object(peripherals, 'LIGHT_PHASER_GAMES', ()):
            self.assertIsNone(peripherals.light_phaser_game(0, 'Rambo3 (USA).sms'))

    def test_a_corrupt_zip_holds_no_row_and_raises_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            for system, extension in (('sms', '.sms'), ('md', '.md'), ('snes', '.sfc'), ('s32x', '.32x')):
                path = Path(folder) / f'{system}.zip'
                name = 'game' + extension
                with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as archive:
                    archive.writestr(name, bytes(range(256)) * 256)
                data = bytearray(path.read_bytes())
                data[30 + len(name)] = 0x07                      # the stream's first block: of a type deflate has not
                path.write_bytes(bytes(data))
                settings = {}
                with self.subTest(system):
                    item = SimpleNamespace(system=system, path=path, sha256='e' * 64, title='Game', cover=None)
                    get_profile(system).request_identity(item, {}, settings)
                    self.assertNotIn('rows', settings)

    def test_the_32x_shows_a_match_its_gun_header_as_the_mega_drive_does(self):
        for system, pattern in (('md', 'retro_gun_game.h'), ('s32x', 'project/retro_gun_game.h')):
            self.assertIn(pattern, [source.pattern for source in get_profile(system).simulation_sources], system)


if __name__ == '__main__':
    unittest.main()
