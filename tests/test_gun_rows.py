"""The gun tables after 1.15.0 (Arthur, 7 December 2026): a row added or changed moves no stamp, and converts again only the
game it is about. The rows are data in no stamp (retrorecomp/gun_rows.py); each game's request holds its own row.

gun_rows_reference.json holds what every lookup of the tables answered before they moved into gun_rows.py (14 December 2026):
the games of the present tables keep their row. A row changed on purpose later is changed there too.
"""
import json
import tempfile
import unittest
from dataclasses import asdict, replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from retrorecomp import compilation_inputs as inputs
from retrorecomp import guns16, megacd, peripherals
from retrorecomp.batch import BatchItem
from retrorecomp.freshness import request_parts
from retrorecomp.systems import ALL_PROFILES, get_profile
from tests.test_stamp_growth import listed_names, moved_by

REFERENCE = json.loads((Path(__file__).parent / 'gun_rows_reference.json').read_text(encoding='ascii'))
# The machines whose games may take a gun of these two tables.
GUN_MACHINES = ('sms', 'md', 'snes', 's32x', 'megacd')


def row(game):
    return None if game is None else json.loads(json.dumps(asdict(game)))


class PresentTableTests(unittest.TestCase):
    def test_every_game_of_the_old_tables_has_its_row(self):
        for crc, name, expected in REFERENCE['light_phaser']:
            with self.subTest(crc=hex(crc), name=name):
                self.assertEqual(row(peripherals.light_phaser_game(crc, name)), expected)
        for system, crc, name, sha, expected in REFERENCE['cartridge']:
            with self.subTest(system=system, crc=hex(crc), name=name, sha=sha[:8]):
                self.assertEqual(row(guns16.gun_game(system, crc, name, sha)), expected)
        for serial, expected, unnamed, named in REFERENCE['disc']:
            with self.subTest(serial=serial):
                self.assertEqual([row(guns16.disc_gun(serial)), guns16.disc_gun_notice(serial, False),
                                  guns16.disc_gun_notice(serial, True)], [expected, unnamed, named])


class StampTests(unittest.TestCase):
    def test_the_rows_are_in_no_stamp(self):
        self.assertNotIn('retrorecomp.gun_rows', listed_names())
        for system in GUN_MACHINES:
            self.assertNotIn('retrorecomp.gun_rows', inputs.manifest_names(system))

    def test_a_row_added_to_any_table_moves_no_stamp(self):
        # Every table is that one module. The positive controls: the code that reads them is a game input of its machines.
        self.assertEqual(moved_by(['retrorecomp.gun_rows']), set())
        self.assertEqual({system for system, _, _ in moved_by(['retrorecomp.guns16'])}, {'md', 'snes', 's32x', 'megacd'})
        self.assertIn('sms', {system for system, _, _ in moved_by(['retrorecomp.peripherals'])})


class RequestTests(unittest.TestCase):
    """What a game's request holds, through freshness.request_parts: what the batch compares, and so what every way of
    converting goes by. The readers are stood in for (no ROM): a cartridge is its file's name, a CRC-32 and a SHA-256."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.cartridges = {}

        def read(path):
            return self.cartridges[Path(path)]

        for system in ('sms', 'gg', 'md', 'snes', 's32x'):
            item = patch.object(get_profile(system), 'read_rom', read)
            item.start()
            self.addCleanup(item.stop)

    def game(self, system, name, crc=1, sha='a' * 64):
        path = self.folder / system / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(b'stand-in')
        self.cartridges[path] = SimpleNamespace(path=path, crc32=crc, sha256=sha, data=bytes(0x400))
        return BatchItem(path=path, title=path.stem, system=system, sha256=sha)

    def parts(self, item):
        return request_parts(item, {'use_cover': False})

    def held(self, item):
        settings = {}
        get_profile(item.system).request_identity(item, {}, settings)
        return settings.get('rows', {}).get('gun')

    def test_a_game_without_a_gun_holds_no_row(self):
        for system in ('sms', 'gg', 'md', 'snes', 's32x'):
            with self.subTest(system):
                self.assertIsNone(self.held(self.game(system, 'Plain Game.bin')))

    def test_a_gun_game_holds_its_row_without_the_list_of_dumps(self):
        held = self.held(self.game('md', 'renamed.md', crc=0x936B85F7))
        self.assertEqual((held['device'], held['x_offset']), ('menacer', 0x52))
        self.assertNotIn('crcs', held)
        self.assertEqual(self.held(self.game('sms', "Yoshi.sms", crc=0x5FC74D2A))['title'], 'Gangster Town')
        self.assertEqual(self.held(self.game('snes', "Yoshi's Safari (USA).sfc"))['device'], 'super_scope')     # by its name
        self.assertEqual(self.held(self.game('s32x', 'Body Count (Europe).32x'))['device'], 'menacer')
        self.assertIsNone(self.held(self.game('gg', 'Wanted.gg', crc=0x5359762D)))                              # no gun on a Game Gear

    def test_a_file_that_cannot_be_read_holds_none(self):
        item = self.game('md', 'gone.md')
        with patch.object(get_profile('md'), 'read_rom', side_effect=OSError('gone')):
            self.assertIsNone(self.held(item))

    def test_a_row_added_or_changed_converts_its_own_game_and_no_other(self):
        dump = 'c' * 64
        games = {
            'gains by name': self.game('md', 'New Gun Game (USA).md', sha='1' * 64),
            'gains by dump': self.game('snes', 'Any Name.sfc', sha=dump),
            'gains, Master System': self.game('sms', 'Other Gun (Europe).sms', crc=0x1234, sha='2' * 64),
            'md gun': self.game('md', 'x.md', crc=0x936B85F7, sha='3' * 64),
            'snes gun': self.game('snes', 'Tin Star (USA).sfc', sha='4' * 64),
            'sms gun': self.game('sms', 'Rambo III.sms', crc=0xDA5A7013, sha='5' * 64),
            'md plain': self.game('md', 'Sonic.md', sha='6' * 64),
            'snes plain': self.game('snes', 'Mario.sfc', sha='7' * 64),
            'sms plain': self.game('sms', 'Alex Kidd.sms', sha='8' * 64),
        }
        before = {key: self.parts(item) for key, item in games.items()}
        with patch.object(guns16, 'GAMES', (*guns16.GAMES, guns16.GunGame('md', 'New Gun Game', 'menacer'))), \
                patch.dict(guns16.SNES_SCOPE, {dump: guns16.GunGame('snes', 'Another', 'super_scope', x_offset=2)}), \
                patch.object(peripherals, 'LIGHT_PHASER_GAMES',
                             (*peripherals.LIGHT_PHASER_GAMES, peripherals.LightPhaserGame('Other Gun', ()))):
            after = {key: self.parts(item) for key, item in games.items()}
        moved = {key for key in games if before[key]['request'] != after[key]['request']}
        self.assertEqual(moved, {'gains by name', 'gains by dump', 'gains, Master System'})
        for key in games:
            # The game part moves too (a full conversion, never an upgrade that would keep the old code); the host part never.
            self.assertEqual(before[key]['game'] != after[key]['game'], key in moved, key)
            self.assertEqual(before[key]['host'], after[key]['host'], key)

        offset = tuple(replace(game, x_offset=1) if game.title == 'Tin Star' else game for game in guns16.GAMES)
        with patch.object(guns16, 'GAMES', offset):
            self.assertEqual({key for key in games if self.parts(games[key])['game'] != before[key]['game']}, {'snes gun'})
        lost = tuple(game for game in peripherals.LIGHT_PHASER_GAMES if game.title != 'Rambo III')
        with patch.object(peripherals, 'LIGHT_PHASER_GAMES', lost):
            self.assertEqual({key for key in games if self.parts(games[key])['game'] != before[key]['game']}, {'sms gun'})
            self.assertIsNone(self.held(games['sms gun']))

    def test_one_more_dump_of_a_title_converts_that_dump_alone(self):
        first = self.game('md', 'a.md', crc=0x936B85F7, sha='1' * 64)
        other = self.game('md', 'b.md', crc=0x99999999, sha='2' * 64)
        before = [self.parts(item)['request'] for item in (first, other)]
        rows = (replace(guns16.GAMES[0], crcs=(0x936B85F7, 0x99999999)), *guns16.GAMES[1:])
        with patch.object(guns16, 'GAMES', rows):
            after = [self.parts(item)['request'] for item in (first, other)]
        self.assertEqual((before[0] == after[0], before[1] == after[1]), (True, False))

    def test_a_mega_cd_disc_holds_the_row_of_its_number(self):
        def disc(serial):
            found = SimpleNamespace(identity=SimpleNamespace(serial=serial))
            with patch.object(megacd, 'read_input', return_value=found), \
                    patch.object(megacd, 'machine_identity', return_value='bios'):
                settings = {}
                get_profile('megacd').request_identity(SimpleNamespace(path=self.folder / 'disc.cue'), {}, settings)
            return settings
        self.assertEqual(disc('GM T-111065 -00')['rows']['gun']['x_scale'], 301)
        self.assertNotIn('rows', disc('GM T-162055-00'))                # held back: two pads
        self.assertNotIn('rows', disc('GM T-99999 -00'))
        with patch.dict(guns16.MEGACD, {'T-99999': guns16.GunGame('megacd', 'New', 'menacer')}):
            self.assertEqual(disc('GM T-99999 -00')['rows']['gun']['title'], 'New')
            self.assertEqual(disc('GM T-111065 -00')['rows']['gun']['x_scale'], 301)

    def test_every_machine_with_a_gun_table_answers_for_it(self):
        # A machine that reads one of the two tables must put its row in the request.
        readers = {profile.id for profile in ALL_PROFILES
                   if {'retrorecomp.guns16', 'retrorecomp.peripherals'}
                   & set(inputs.manifest_names(profile.id, (inputs.stamp_units(profile.id) or ('',))[0]))}
        self.assertEqual(readers, {*GUN_MACHINES, 'gg'})                # the Game Gear compiles the file and has no gun


if __name__ == '__main__':
    unittest.main()
