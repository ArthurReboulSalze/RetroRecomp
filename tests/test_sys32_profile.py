"""Sega System 32 (in development): the catalogue, the romset reader and the profile. Synthetic ZIPs only: no ROM, no firmware.

The machine recognises a romset and converts nothing (docs/SYSTEM32.md). These tests build their own catalogue and archives
from bytes made of a name, so no dump of a game is ever needed or written.
"""
import hashlib
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path
from unittest.mock import patch

from retrorecomp import sys32, sys32_catalogue, upstreams
from retrorecomp.paths import ASSETS
from retrorecomp.systems import UnsupportedConsoleError, get_profile

ROOT = Path(__file__).resolve().parents[1]


def blob(seed, size=64):
    digest = hashlib.sha256(seed.encode()).digest()
    return digest * (size // 32)


def load(op, name, offset, data):
    return {'op': op, 'name': name, 'offset': offset, 'bytes': len(data), 'crc32': zlib.crc32(data), 'sha1': hashlib.sha1(data).hexdigest()}


class BundledCatalogueTests(unittest.TestCase):
    def test_the_file_is_the_pinned_one_and_names_the_pinned_driver(self):
        raw = (ASSETS / sys32_catalogue.RESOURCE).read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), sys32_catalogue.SHA256)
        data = sys32_catalogue.catalogue()
        self.assertEqual(data['source']['revision'], sys32_catalogue.MAME_REVISION)
        self.assertEqual(data['source']['license'], 'BSD-3-Clause')
        self.assertIn('licenses/sys32-mame.md', data['notice'])
        # the upstream registry reads the same revision, from the same constant
        self.assertEqual(upstreams.read_pin(upstreams.MAME_SYS32.pin), sys32_catalogue.MAME_REVISION)
        self.assertIn('sys32', upstreams.consoles_of(upstreams.MAME_SYS32))

    def test_sixty_three_sets_twenty_four_parents_thirty_nine_in_scope(self):
        games = sys32_catalogue.games()
        self.assertEqual(len(games), 63)
        self.assertEqual(len({game['set'] for game in games}), 63)
        self.assertEqual(sum(not game['parent'] for game in games), 24)
        scope = [game for game in games if sys32_catalogue.supported(game)]
        self.assertEqual(len(scope), 39)
        self.assertEqual(sum(not game['parent'] for game in scope), 15)
        sets = sys32_catalogue.by_set()
        for game in games:
            self.assertTrue(not game['parent'] or game['parent'] in sets, game['set'])
            self.assertTrue(sys32_catalogue.program_files(game), game['set'])
        self.assertEqual({game['board'] for game in scope}, {'plain', '4p', 'v25-ga2', 'v25-arf', 'analog', 'trackball'})

    def test_a_set_out_of_scope_names_its_refusal(self):
        games = sys32_catalogue.games()
        counts = {}
        for game in games:
            if not sys32_catalogue.supported(game):
                self.assertIn(game['reason'], sys32_catalogue.REASONS, game['set'])
                self.assertEqual(sys32_catalogue.unsupported_reason(game), sys32_catalogue.REASONS[game['reason']])
                counts[game['reason']] = counts.get(game['reason'], 0) + 1
            else:
                self.assertEqual(sys32_catalogue.unsupported_reason(game), '')
        self.assertEqual(counts, {'multi32': 11, 'linked_boards': 6, 'not_working': 6, 'cd_printer': 1})
        sets = sys32_catalogue.by_set()
        for name in ('f1en', 'f1enu', 'f1enj', 'arescue', 'arescueu', 'arescuej'):
            self.assertEqual(sets[name]['reason'], 'linked_boards', name)
        for name in ('titlef', 'orunners', 'scross', 'harddunk'):
            self.assertEqual(sets[name]['reason'], 'multi32', name)
        self.assertEqual(sets['kokoroj2']['reason'], 'cd_printer')
        for name in ('spidman', 'ga2', 'arabfgt', 'holo', 'jpark', 'sonic'):
            self.assertTrue(sys32_catalogue.supported(sets[name]), name)

    def test_the_titles_and_the_former_name(self):
        self.assertEqual(sys32.display_title('Spider-Man: The Videogame (World)'), 'Spider-Man - The Videogame (World)')
        self.assertEqual(sys32.FORMER_NAMES, {'spidey': 'spidman'})
        self.assertIn('spidman', sys32_catalogue.by_set())
        self.assertNotIn('spidey', sys32_catalogue.by_set())
        # a box of the set, then of its parent; the file is named after its set
        self.assertEqual(sys32.cover_titles(Path('spidmanu.zip')),
                         ('Spider-Man - The Videogame (US, Rev A)', 'Spider-Man - The Videogame (World)'))
        self.assertEqual(sys32.cover_titles(Path('unknown-set.zip')), ())
        self.assertEqual(sys32.clone_titles(Path('spidmanu.zip')), ('Spider-Man - The Videogame (Japan)',))


class IdentificationTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        names = ('p.1', 'p.2', 'q.1', 'sp.1', 'sp.2', 'sq.1', 'sq.2', 'solo.1', 'g.1', 's.1', 'm.1', 'm.2', 'e.bin', 'o.1')
        self.data = {name: blob(name) for name in names}

        def region(tag, *loads):
            return {'tag': tag, 'bytes': 1024, 'erase': None, 'loads': list(loads)}

        def game(name, parent, programs, title, support='phase1', reason='', extra=()):
            loads = [load('load', program, 0x100 * index, self.data[program]) for index, program in enumerate(programs)]
            regions = [region('maincpu', *loads), region('gfx', load('load', 'g.1', 0, self.data['g.1'])),
                       region('soundcpu', load('load', 's.1', 0, self.data['s.1']))]
            regions += [region('eeprom', load('load', 'e.bin', 0, self.data['e.bin']))] if extra else []
            return {'set': name, 'parent': parent, 'title': title, 'support': support, 'reason': reason, 'rotation': 0,
                    'board': 'plain', 'mapper': '', 'regions': regions}
        # a parent and a clone that replaces one program ROM, a one-ROM program set, a pair of revisions (the former name's case)
        # and a Multi 32 set out of scope
        self.games = [game('demo', '', ('p.1', 'p.2'), 'Demo: The Test', extra=True),
                      game('democ', 'demo', ('q.1', 'p.2'), 'Demo: The Test (Japan)'),
                      game('solo', '', ('solo.1',), 'Solo Game'),
                      game('spidman', '', ('sp.1', 'sp.2'), 'Spider-Man: Test (World)'),
                      game('spidmanu', 'spidman', ('sq.1', 'sq.2'), 'Spider-Man: Test (US)'),
                      game('multi', '', ('m.1', 'm.2'), 'Multi Test', support='excluded', reason='multi32')]

    def archive(self, name, names):
        path = self.folder / name
        with zipfile.ZipFile(path, 'w') as archive:
            for member in names:
                archive.writestr(member, self.data[member])
        return path

    def test_a_complete_set_is_read_by_content_and_its_title_is_displayed(self):
        # the eeprom file is the board's own blank: a set needs none of it
        path = self.archive('demo.zip', ('p.1', 'p.2', 'g.1', 's.1'))
        found = sys32.read_set(path, self.games)
        self.assertEqual((found.set_name, found.system_id, found.tier, found.supported), ('demo', 'sys32', 'experimental', True))
        self.assertEqual(found.title, 'Demo - The Test')
        self.assertEqual({item['name'] for item in found.members}, {'p.1', 'p.2', 'g.1', 's.1'})
        self.assertEqual(found.metadata()['console'], 'sys32')
        # renamed members are the same set (CRC and size, then SHA-1)
        renamed = self.folder / 'whatever.zip'
        with zipfile.ZipFile(renamed, 'w') as archive:
            for member in ('p.1', 'p.2', 'g.1', 's.1'):
                archive.writestr('x_' + member.upper(), self.data[member])
        self.assertEqual(sys32.read_set(renamed, self.games, set_name='demo').sha256, found.sha256)

    def test_a_split_clone_reads_its_parent_beside_it(self):
        parent = self.archive('demo.zip', ('p.1', 'p.2', 'g.1', 's.1'))
        clone = self.archive('democ.zip', ('q.1',))
        found = sys32.read_set(clone, self.games)
        self.assertEqual((found.set_name, found.parent), ('democ', 'demo'))
        self.assertEqual({Path(item['archive']).name for item in found.members}, {'democ.zip', 'demo.zip'})
        parent.unlink()
        with self.assertRaisesRegex(ValueError, r'incomplete.*Place demo\.zip beside it'):
            sys32.read_set(clone, self.games)

    def test_a_set_with_one_program_rom_is_recognised_by_that_rom(self):
        path = self.archive('solo.zip', ('solo.1', 'g.1', 's.1'))
        self.assertTrue(sys32.looks_like_sys32_zip(path, self.games))
        self.assertEqual(sys32.identify_set(path, self.games)['set'], 'solo')
        # a set with two program ROMs is not recognised by one of them
        self.assertFalse(sys32.looks_like_sys32_zip(self.archive('one.zip', ('p.2',)), self.games))
        self.assertFalse(sys32.looks_like_sys32_zip(self.archive('half.zip', ('m.1',)), self.games))
        self.assertTrue(sys32.looks_like_sys32_zip(self.archive('twice.zip', ('m.1', 'm.2')), self.games))
        self.assertFalse(sys32.looks_like_sys32_zip(self.archive('none.zip', ('e.bin', 'o.1')), self.games))

    def test_the_former_name_chooses_between_complete_revisions(self):
        everything = ('sp.1', 'sp.2', 'sq.1', 'sq.2', 'g.1', 's.1')
        old = self.archive('spidey.zip', everything)
        self.assertEqual(sys32.read_set(old, self.games).set_name, 'spidman')
        # the same content under a name nobody knows is ambiguous: the set is never guessed
        other = self.archive('another.zip', everything)
        with self.assertRaisesRegex(ValueError, r'Ambiguous System 32 set: select '):
            sys32.read_set(other, self.games)
        # an explicit set name still wins over the former name
        self.assertEqual(sys32.read_set(old, self.games, set_name='spidmanu').set_name, 'spidmanu')

    def test_a_set_out_of_scope_is_read_with_its_reason(self):
        path = self.archive('multi.zip', ('m.1', 'm.2', 'g.1', 's.1'))
        found = sys32.read_set(path, self.games)
        self.assertFalse(found.supported)
        self.assertEqual((found.support, found.reason), ('excluded', 'multi32'))
        self.assertIn('Multi 32', sys32_catalogue.REASONS[found.reason])

    def test_a_changed_member_with_the_right_checksum_is_refused(self):
        path = self.folder / 'demo.zip'
        game = self.games[0]
        game['regions'][0]['loads'][0]['sha1'] = hashlib.sha1(b'another').hexdigest()
        with zipfile.ZipFile(path, 'w') as archive:
            for member in ('p.1', 'p.2', 'g.1', 's.1'):
                archive.writestr(member, self.data[member])
        with self.assertRaisesRegex(ValueError, r'has the CRC of p\.1 but different contents'):
            sys32.read_set(path, self.games)

    def test_a_romset_that_is_not_a_system_32_one_is_refused_without_a_ROM_name(self):
        path = self.archive('other.zip', ('e.bin',))
        with self.assertRaisesRegex(ValueError, r'System 32 program ROMs not recognized'):
            sys32.read_set(path, self.games)


class ProfileTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        self.profile = get_profile('sys32')
        a, b = blob('prog.a'), blob('prog.b')
        self.members = {'a.bin': a, 'b.bin': b}
        game = {'set': 'demo', 'parent': '', 'title': 'Demo', 'support': 'phase1', 'reason': '', 'rotation': 0, 'board': 'plain',
                'mapper': '', 'regions': [{'tag': 'maincpu', 'bytes': 256, 'erase': None,
                                           'loads': [load('load', 'a.bin', 0, a), load('load', 'b.bin', 128, b)]}]}
        self.patch = patch.object(sys32_catalogue, 'games', lambda: [game])
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def zip(self, name, members):
        path = self.folder / name
        with zipfile.ZipFile(path, 'w') as archive:
            for member, data in members.items():
                archive.writestr(member, data)
        return path

    def test_it_is_an_experimental_developer_only_machine_that_converts_nothing(self):
        self.assertEqual((self.profile.status, self.profile.developer_only, self.profile.available()), ('experimental', True, False))
        self.assertEqual(self.profile.linux, 'pending')
        self.assertEqual([cpu.arch for cpu in self.profile.cpus], ['v60', 'z80'])
        self.assertFalse(self.profile.feedback_kinds)
        from retrorecomp.core import ConversionError
        with self.assertRaisesRegex(ConversionError, 'in development'):
            self.profile.convert(self.folder / 'demo.zip')

    def test_a_romset_is_claimed_and_refused_in_development(self):
        path = self.zip('demo.zip', self.members)
        with self.assertRaisesRegex(UnsupportedConsoleError, r'Sega System 32 romset.*in development and not converted yet'):
            self.profile.identify_path(path, '.zip', None)
        with self.assertRaises(UnsupportedConsoleError):
            self.profile.identify_path(path, '.zip', 'sys32')

    def test_it_steals_nothing_from_another_machine(self):
        path = self.zip('demo.zip', self.members)
        self.assertIsNone(self.profile.identify_path(path, '.zip', 'cps1'))        # another console was chosen
        self.assertIsNone(self.profile.identify_path(path, '.bin', None))          # not a ZIP
        self.assertIsNone(self.profile.identify_path(self.zip('a.zip', {'a.bin': self.members['a.bin']}), '.zip', None))   # one of two program ROMs
        self.assertIsNone(self.profile.identify_path(self.zip('n.zip', {'x.bin': blob('x')}), '.zip', None))
        broken = self.folder / 'broken.zip'
        broken.write_bytes(b'not a zip file at all')
        self.assertIsNone(self.profile.identify_path(broken, '.zip', None))

    def test_the_machine_sits_after_the_capcom_boards_and_before_the_neo_geo(self):
        from retrorecomp.systems import registry
        order = [profile.id for profile in registry.path_stage()]
        self.assertLess(order.index('cps2'), order.index('sys32'))
        self.assertLess(order.index('sys32'), order.index('ng'))


if __name__ == '__main__':
    unittest.main()
