"""NeoFree BIOS: recognised by its identity, one save for all its releases, nothing moved for a player's own BIOS. No ROM: the archives are authored."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock
from zipfile import ZipFile
import zlib

from retrorecomp import neogeo, neogeo_build, neogeo_home, neogeo_neofree

ROOT = Path(__file__).resolve().parents[1]
CART = 'c' * 64
# Names under which other emulators ask for the same system ROM: the public release holds it under each. One is the console's own, others
# have the ending of a cartridge of another machine.
OTHER_NAMES = ('sp-s.sp1', 'sp-e.sp1', 'sp-j2.sp1', 'sp1-u2', 'vs-bios.rom', 'neo-po.bin', 'japan-j3.bin', neogeo_home.CONSOLE_BIOS)


def gba_emibios_files():
    from retrorecomp import gba_emibios
    return gba_emibios.ARCHIVE, gba_emibios.SOURCE


class NeoFreeCase(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def archive(self, name, text, **more):
        path = self.root / name
        with ZipFile(path, 'w') as target:
            for member in neogeo.BIOS_MEMBERS:
                target.writestr(member, f'{text} {member}'.encode())
            for member, data in more.items():
                target.writestr(member, data)
        return path

    def identity(self, path):
        members = {row['name']: row for row in neogeo.archive_members(path, hash_contents=True)}
        return neogeo_neofree.identity([members[name] for name in neogeo.BIOS_MEMBERS])

    def accept(self, path):
        patcher = mock.patch.object(neogeo_neofree, 'IDENTITY', self.identity(path))
        patcher.start()
        self.addCleanup(patcher.stop)


class RecognitionTests(NeoFreeCase):
    def test_the_accepted_release_is_named_and_no_other(self):
        free, other = self.archive('free.zip', 'free'), self.archive('other.zip', 'other')
        self.accept(free)
        found = neogeo.validate_bios(free)
        self.assertEqual((found['family'], found['sha256']), (neogeo_neofree.FAMILY, neogeo_neofree.IDENTITY))
        with self.assertRaisesRegex(ValueError, 'Incorrect BIOS'):
            neogeo.validate_bios(other)

    def test_an_incomplete_archive_is_refused(self):
        free = self.archive('free.zip', 'free')
        self.accept(free)
        short = self.root / 'short.zip'
        with ZipFile(free) as source, ZipFile(short, 'w') as target:
            target.writestr('sp-s2.sp1', source.read('sp-s2.sp1'))
        with self.assertRaisesRegex(ValueError, 'Incorrect BIOS|requires'):
            neogeo.validate_bios(short)

    def test_one_switch_refuses_it(self):
        free = self.archive('free.zip', 'free')
        self.accept(free)
        with mock.patch.object(neogeo_neofree, 'OFFERED', False), self.assertRaisesRegex(ValueError, 'Incorrect BIOS'):
            neogeo.validate_bios(free)

    def test_a_players_own_bios_answers_as_before(self):
        own = self.archive('own.zip', 'own')
        with ZipFile(own) as source:
            table = {name: (len(source.read(name)), zlib.crc32(source.read(name))) for name in neogeo.BIOS_MEMBERS}
        with mock.patch.object(neogeo, 'BIOS_MEMBERS', table):
            found = neogeo.validate_bios(own)
        self.assertEqual(set(found), {'system', 'region', 'members', 'sha256'})
        self.assertEqual(found['sha256'], hashlib.sha256(json.dumps(found['members'], sort_keys=True).encode()).hexdigest())

    def test_the_same_rom_under_other_names_changes_nothing(self):
        plain = self.archive('plain.zip', 'free')
        self.accept(plain)
        full = self.archive('neogeo.zip', 'free', **{name: b'free sp-s2.sp1' for name in OTHER_NAMES})
        found = neogeo.validate_bios(full)
        self.assertEqual(found, neogeo.validate_bios(plain))            # so no console mode either
        self.assertEqual([row['name'] for row in found['members']], list(neogeo.BIOS_MEMBERS))
        with mock.patch.object(neogeo_neofree, 'OFFERED', False), self.assertRaisesRegex(ValueError, 'Incorrect BIOS'):
            neogeo.validate_bios(full)

    def test_a_game_carries_the_four_files_it_needs_and_no_other_name(self):
        """The archive a game embeds, as the conversion writes it: the run is stopped where the engine's sources would be staged."""
        from tests.test_neogeo_homebrew import neo_container
        cartridge, project = self.root / 'game.neo', self.root / 'project'
        cartridge.write_bytes(neo_container())
        packed = []
        for name, extra in (('plain.zip', ()), ('full.zip', OTHER_NAMES)):
            bios = self.archive(name, 'free', **{member: b'free sp-s2.sp1' for member in extra})
            self.accept(bios)
            with mock.patch.object(neogeo_build, 'preparation_tool'), mock.patch.object(neogeo_build, 'load_catalogue', return_value=[]), \
                    mock.patch.object(neogeo_build, 'staging_project', return_value=project), \
                    mock.patch.object(neogeo_build, 'prepare_project', side_effect=InterruptedError), self.assertRaises(InterruptedError):
                neogeo_build.convert_reference(cartridge, bios=bios)
            with ZipFile(project / 'bios.zip') as archive:
                self.assertEqual(archive.namelist(), list(neogeo.BIOS_MEMBERS))
            packed.append((project / 'bios.zip').read_bytes())
        self.assertEqual(packed[0], packed[1])


class SaveTests(NeoFreeCase):
    def staged(self, bios, family=None, home=False):
        """The state header before and after `staged`, for a firmware of identity `bios`."""
        firmware = {'system': 'mvs', 'region': 'eu', 'sha256': bios, **({'family': family} if family else {})}
        (self.root / 'bios.zip').write_bytes(b'authored')
        config = self.root / 'retro16_state_config.h'
        with mock.patch.object(neogeo, 'validate_bios', return_value=firmware), \
                mock.patch.object(neogeo, 'parse_neo', return_value=mock.Mock(sha256=CART)), \
                mock.patch.object(neogeo_home, 'project_home', return_value=home), \
                mock.patch.object(neogeo_home, 'patch_engine'), mock.patch.object(neogeo_home, 'drop_console_bios'):
            before = neogeo_build.state_config(self.root / 'cartridge.neo', self.root / 'bios.zip', 'Authored')
            config.write_text(before, encoding='utf-8')
            (self.root / 'ng_game.h').write_text('', encoding='utf-8')
            (self.root / 'notices.txt').write_text('## Retro-Recomp\n', encoding='utf-8')
            neogeo_home.staged(self.root)
        self.game = (self.root / 'ng_game.h').read_text(encoding='utf-8')
        self.notices = (self.root / 'notices.txt').read_text(encoding='utf-8')
        return before, config.read_text(encoding='utf-8')

    @staticmethod
    def line(text, name):
        return [row for row in text.split('\n') if row.startswith(f'#define {name} ')]

    def test_every_release_has_the_same_save_and_its_own_quick_states(self):
        for home in (False, True):
            first, second = (self.staged(bios * 64, neogeo_neofree.FAMILY, home)[1] for bios in 'ab')
            saves = [self.line(text, 'RR_NG_SAVE_ROM') for text in (first, second)]
            self.assertEqual([len(rows) for rows in saves], [1, 1])
            board = [rows[0].split('"')[3] for rows in saves]
            self.assertEqual(board, [neogeo_home.family_identity(CART, neogeo_neofree.FAMILY)] * 2)
            self.assertNotEqual(self.line(first, 'RR16_STATE_ROM'), self.line(second, 'RR16_STATE_ROM'))
            self.assertNotIn(board[0], self.line(first, 'RR16_STATE_ROM')[0])

    def test_a_players_own_bios_keeps_its_save(self):
        before, after = self.staged('a' * 64)
        self.assertEqual(after, before)
        self.assertEqual(self.line(after, 'RR_NG_SAVE_ROM'), [])       # neogeo_persistence.c then takes RR16_STATE_ROM
        self.assertNotIn(neogeo_home.family_identity(CART, neogeo_neofree.FAMILY), after)

    def test_its_start_screen_is_shown_and_a_players_own_bios_keeps_the_cover(self):
        for home in (False, True):
            self.staged('a' * 64, neogeo_neofree.FAMILY, home)
            self.assertEqual(self.game.count('#define RR_NG_START_SHOWN 1\n'), 1)
        self.staged('a' * 64)
        self.assertNotIn('RR_NG_START_SHOWN', self.game)
        main = (ROOT / 'native/neogeo_main.c').read_text(encoding='utf-8')
        self.assertIn('#define RR_NG_START_SHOWN 0', main)
        self.assertIn('if(RR_NG_START_SHOWN && !aes_mode)return false;', main)      # the console's own BIOS keeps it too

    def test_its_notice_is_in_its_games_only(self):
        page = (ROOT / neogeo_home.FAMILY_NOTICE).read_text(encoding='utf-8').strip()
        self.assertIn('Copyright (c) 2026 the NeoFree BIOS contributors', page)
        for home in (False, True):
            self.staged('a' * 64, neogeo_neofree.FAMILY, home)
            self.assertEqual(self.notices.count(page), 1)
        self.staged('a' * 64)
        self.assertEqual(self.notices, '## Retro-Recomp\n')

    def test_a_header_of_another_form_is_refused(self):
        with self.assertRaisesRegex(ValueError, 'changed its form'):
            neogeo_home.family_save_lines('#define RR16_STATE_ROM "x"\n', 'f' * 64)


class StampTests(unittest.TestCase):
    def test_another_release_moves_no_stamp(self):
        """The stamps are computed: what a release changes (this module, the archive and its name, the public list of notices) is edited."""
        from tests.test_stamp_growth import moved_by
        touched = ['retrorecomp.neogeo_neofree', neogeo_neofree.ARCHIVE, 'THIRD_PARTY_NOTICES.md']
        self.assertEqual(moved_by(touched), set())
        self.assertEqual({(system, role) for system, _, role in moved_by([neogeo_home.FAMILY_NOTICE])}, {('ng', 'host')})   # the control
        page = (ROOT / neogeo_home.FAMILY_NOTICE).read_text(encoding='utf-8')
        for text in (neogeo_neofree.VERSION, neogeo_neofree.ARCHIVE_SHA256, neogeo_neofree.IDENTITY):       # so the page never changes with it
            self.assertNotIn(text, page)


class ReleaseTests(unittest.TestCase):
    """The release that comes with Retro-Recomp, the one ROM the repository holds."""

    def test_it_is_the_accepted_one_and_holds_its_licence(self):
        path = neogeo_neofree.archive()
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), neogeo_neofree.ARCHIVE_SHA256)
        found = neogeo.validate_bios(path)
        self.assertEqual((found['family'], found['sha256']), (neogeo_neofree.FAMILY, neogeo_neofree.IDENTITY))
        self.assertTrue(neogeo_home.home_by_program(path))
        self.assertNotIn('aes', found)
        self.assertEqual([row['name'] for row in found['members']], list(neogeo.BIOS_MEMBERS))
        page = (ROOT / neogeo_home.FAMILY_NOTICE).read_text(encoding='utf-8')
        with ZipFile(path) as archive:
            self.assertIn(archive.read('LICENSE.txt').decode('utf-8').replace('\r\n', '\n').strip(), page)
        public = (ROOT / 'THIRD_PARTY_NOTICES.md').read_text(encoding='utf-8')
        for text in (f'NeoFree BIOS {neogeo_neofree.VERSION} ', neogeo_neofree.ARCHIVE_SHA256, neogeo_neofree.ARCHIVE):
            self.assertIn(text, public)

    def test_a_player_who_downloads_it_has_the_same_bios_and_no_game(self):
        from retrorecomp import batch, firmware_search
        with tempfile.TemporaryDirectory() as folder:
            for name in ('neogeo.zip', Path(neogeo_neofree.ARCHIVE).name):
                own = Path(folder) / name
                own.write_bytes(neogeo_neofree.archive().read_bytes())
                found = neogeo.validate_bios(own)                       # chosen as their own BIOS
                self.assertEqual((found['family'], found['sha256']), (neogeo_neofree.FAMILY, neogeo_neofree.IDENTITY))
                self.assertEqual([(row.system, bool(row.error)) for row in batch.identify_all(own)], [('', True)])       # dropped as a game
            self.assertEqual(firmware_search.search(Path(folder)).hits.get('ng_bios', []), [])      # not proposed as the player's BIOS

    def test_the_repository_holds_this_rom_and_emibios_only_and_by_their_content(self):
        from tools import prepare_publication as publication
        name = neogeo_neofree.ARCHIVE
        self.assertIn(name, publication.BUNDLED_FILES)
        self.assertEqual([row for row in publication.PUBLIC_FILES if row not in publication.KNOWN_ARCHIVES and
                          row.lower().endswith(publication.game_extensions())], sorted((*gba_emibios_files(), name)))
        publication.check_public_file(name, (ROOT / name).read_bytes())
        with self.assertRaisesRegex(ValueError, 'Not the accepted release'):
            publication.check_public_file(name, b'another ROM')
        source = publication.UPX_SOURCE[0]
        publication.check_public_file(source, (ROOT / source).read_bytes())
        with self.assertRaisesRegex(ValueError, "Not UPX's source"):
            publication.check_public_file(source, (ROOT / name).read_bytes())
        for other in ('assets/neofree-bios/other.zip', 'assets/game.neo', 'assets/neogeo.zip', 'assets/GAME.SMS',
                      'assets/sp-s2.sp1', 'assets/sfix.sfix', 'assets/000-lo.lo', 'assets/disk.D88', 'assets/tape.cas', 'assets/picture.zip.png',
                      'assets/plain-name'):
            with mock.patch.object(publication, 'is_public', return_value=True), self.assertRaisesRegex(ValueError, 'Game or system data'):
                publication.check_public_file(other, (ROOT / name).read_bytes())


if __name__ == '__main__':
    unittest.main()
