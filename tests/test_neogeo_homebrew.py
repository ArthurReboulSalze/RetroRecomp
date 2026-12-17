"""Cartridges outside the catalogue: a ZIP holding one NEO container, and the loose files of a homebrew. Authored data only.
The Neo Geo modules are untouched by them: the profile's hooks prepare a loose NEO container and the conversion takes it as one."""
from pathlib import Path
import struct
import tempfile
import unittest
import zlib
from zipfile import ZipFile, ZIP_STORED

from retrorecomp.neogeo import mirror_short_fixed_rom, parse_neo, read_set
from retrorecomp.neogeo_homebrew import holds_neo, staged_cartridge, unlisted_set, write_container
from retrorecomp.batch import read_source
from retrorecomp.format_routing import prepared_input
from retrorecomp.systems import NEOGEO, profile_for_path


def program(*, swapped=True, ngh=0x0723, size=0x400):
    """An authored 68000 program: the cartridge header string and the game number at the offsets the board reads."""
    data = bytearray(size)
    data[0x100:0x108] = b'NEO-GEO\0'
    data[0x108:0x10a] = struct.pack('>H', ngh)
    if swapped:
        data[0::2], data[1::2] = bytes(data[1::2]), bytes(data[0::2])
    return bytes(data)


def neo_container(title=b'Authored neo', lengths=(0x400, 0x20000, 0x10000, 0x1000, 0, 0x100)):
    header = bytearray(4096)
    header[:4] = b'NEO\x01'
    struct.pack_into('<6I', header, 4, *lengths)
    header[44:44 + len(title)] = title
    return bytes(header) + b''.join(bytes([index + 1]) * length for index, length in enumerate(lengths))


class HomebrewTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def archive(self, name, entries):
        path = self.root / name
        with ZipFile(path, 'w', compression=ZIP_STORED) as archive:
            for member, data in entries.items():
                archive.writestr(member, data)
        return path

    def files(self, **changes):
        entries = {'toy-p1.bin': program(), 'toy-s1.bin': bytes([2]) * 0x20000, 'toy-m1.bin': bytes([3]) * 0x10000,
                   'toy-v1.bin': bytes([4]) * 0x800, 'toy-v2.bin': bytes([5]) * 0x800,
                   'toy-c1.bin': bytes(range(128)) * 2, 'toy-c2.bin': bytes(range(128, 256)) * 2}
        entries.update(changes)
        return {name: data for name, data in entries.items() if data is not None}

    def stage(self, path):
        """The container the conversion would be given for this ZIP, as bytes."""
        game = unlisted_set(path)
        with staged_cartridge(path, game, lambda text: None) as container:
            return container.read_bytes(), game

    def detected(self, path):
        return profile_for_path(path) is NEOGEO

    # --- a ZIP that holds one .neo -------------------------------------------------------------------------------------

    def test_a_zip_holding_one_neo_is_a_neo_cartridge(self):
        path = self.archive('Some Game.zip', {'Some Game.neo': neo_container(), 'readme.txt': b'text'})
        self.assertTrue(holds_neo(path))
        self.assertTrue(self.detected(path))
        game = read_source(NEOGEO, path)
        loose = self.root / 'loose.neo'
        loose.write_bytes(neo_container())
        self.assertEqual((game.origin, game.set_name, game.title), ('neo-in-zip', 'Some Game', 'Authored neo'))
        self.assertEqual(game.sha256, parse_neo(loose).sha256)         # the same cartridge, loose or zipped
        self.assertEqual(game.metadata()['origin'], 'neo-in-zip')

    def test_the_conversion_is_given_the_member_as_a_loose_container_and_nothing_is_left(self):
        path = self.archive('Some Game.zip', {'Some Game.neo': neo_container()})
        with staged_cartridge(path, unlisted_set(path), lambda text: None) as container:
            self.assertEqual(container.name, 'Some Game.neo')
            self.assertEqual(container.read_bytes(), neo_container())
            self.assertNotEqual(container.parent, path.parent)
        self.assertFalse(container.exists())
        self.assertEqual(sorted(item.name for item in self.root.iterdir()), ['Some Game.zip'])

    def test_the_batch_converts_the_staged_container_and_other_files_as_they_are(self):
        path = self.archive('Some Game.zip', {'Some Game.neo': neo_container()})
        with prepared_input(NEOGEO, path) as source:
            self.assertEqual((source.name, source.read_bytes()), ('Some Game.neo', neo_container()))
        loose = self.root / 'loose.neo'
        loose.write_bytes(neo_container())
        with prepared_input(NEOGEO, loose) as source:
            self.assertEqual(source, loose)

    def test_two_neo_members_or_a_bad_signature_are_not_a_cartridge(self):
        two = self.archive('two.zip', {'a.neo': neo_container(), 'b.neo': neo_container()})
        self.assertFalse(holds_neo(two))
        self.assertIsNone(unlisted_set(two))
        bad = self.archive('bad.zip', {'a.neo': b'NOPE' + bytes(5000)})
        self.assertFalse(holds_neo(bad))
        broken = self.archive('broken.zip', {'a.neo': neo_container()[:-8]})
        with self.assertRaises(ValueError):
            unlisted_set(broken)

    def test_a_catalogue_zip_and_a_loose_neo_do_not_go_through_it(self):
        self.assertIsNone(unlisted_set(self.root / 'x.neo'))
        known = [{'set': 'toy', 'title': 'Toy', 'parent': '', 'board': '',
                  'files': [{'name': 'toy-p1.bin', 'crc32': zlib.crc32(program()), 'region': 0, 'optional': 0}]}]
        path = self.archive('toy.zip', self.files())
        self.assertIsNone(unlisted_set(path, known))
        self.assertIsNotNone(unlisted_set(path, []))

    # --- loose files ---------------------------------------------------------------------------------------------------

    def test_loose_files_are_placed_by_their_roles(self):
        path = self.archive('toy_game.zip', self.files())
        self.assertTrue(self.detected(path))
        game = read_source(NEOGEO, path)
        self.assertEqual((game.origin, game.set_name, game.title, game.ngh), ('loose-files', 'toy_game', 'Toy Game', 0x0723))
        data, _ = self.stage(path)
        self.assertEqual(data[:4], b'NEO\x01')
        self.assertEqual(struct.unpack_from('<6I', data, 4), (0x400, 0x20000, 0x10000, 0x1000, 0, 0x200))
        self.assertEqual(struct.unpack_from('<I', data, 40)[0], 0x0723)
        self.assertEqual(data[44:44 + 8], b'Toy Game')
        self.assertEqual(data[4096:4096 + 0x400], program())            # a program in the dump's byte order is kept as it is
        sprites = data[4096 + 0x400 + 0x20000 + 0x10000 + 0x1000:]
        self.assertEqual(sprites[0:4], bytes([0, 128, 1, 129]))          # the first sprite file gives the even bytes
        self.assertEqual(data[4096 + 0x400 + 0x20000 + 0x10000:][:2], bytes([4, 4]))
        self.assertEqual(data[4096 + 0x400 + 0x20000 + 0x10000 + 0x800:][:2], bytes([5, 5]))   # samples one after the other
        staged = self.root / 'staged.neo'
        staged.write_bytes(data)
        self.assertEqual(parse_neo(staged).ngh, 0x0723)

    def test_a_program_in_natural_order_gives_the_same_container(self):
        swapped = self.archive('a.zip', self.files())
        natural = self.archive('b.zip', self.files(**{'toy-p1.bin': program(swapped=False)}))
        outputs = []
        for path in (swapped, natural):
            data, game = self.stage(path)
            self.assertEqual(game.ngh, 0x0723)
            outputs.append(data[4096:4096 + 0x400])
        self.assertEqual(outputs[0], outputs[1])

    def test_a_short_fixed_rom_is_repeated_as_for_every_cartridge(self):
        path = self.archive('short.zip', self.files(**{'toy-s1.bin': bytes([2]) * 0x10000}))
        with staged_cartridge(path, unlisted_set(path), lambda text: None) as container:
            self.assertEqual(parse_neo(container).members[1]['bytes'], 0x20000)

    def test_what_cannot_be_placed_without_guessing_is_left_to_the_catalogue(self):
        cases = {
            'no program header': self.files(**{'toy-p1.bin': bytes(0x400)}),
            'odd sprite files': self.files(**{'toy-c3.bin': bytes(256)}),
            'unequal pair': self.files(**{'toy-c2.bin': bytes(128)}),
            'no sample file': self.files(**{'toy-v1.bin': None, 'toy-v2.bin': None}),
            'a gap in the numbering': self.files(**{'toy-v2.bin': None, 'toy-v3.bin': bytes(0x800)}),
            'a file of no role': self.files(**{'toy.bin': bytes(64)}),
            'a game number of a commercial board': self.files(**{'toy-p1.bin': program(ngh=0x242)}),
            'two program files, the first not 1 MiB': self.files(**{'toy-p2.bin': bytes(0x400)}),
            'sound ROM not a power of two': self.files(**{'toy-m1.bin': bytes(0x12000)}),
        }
        for label, entries in cases.items():
            with self.subTest(label):
                path = self.archive('case.zip', entries)
                self.assertIsNone(unlisted_set(path))
                with self.assertRaises(ValueError) as caught:   # the catalogue's reader still gives its own refusal
                    read_set(path)
                self.assertIn('not recognized', str(caught.exception))

    def test_a_file_known_to_the_catalogue_keeps_the_catalogue_refusal(self):
        entries = self.files()
        known = [{'set': 'other', 'title': 'Other', 'parent': '', 'board': '',
                  'files': [{'name': 'x.p1', 'crc32': zlib.crc32(entries['toy-m1.bin']), 'region': 2, 'optional': 0}]}]
        path = self.archive('known.zip', entries)
        self.assertIsNone(unlisted_set(path, known))
        self.assertIsNotNone(unlisted_set(path, []))

    def test_documents_beside_the_files_are_ignored(self):
        path = self.archive('toy.zip', self.files(**{'readme.txt': b'hello', 'cover.png': b'png'}))
        self.assertEqual(unlisted_set(path).origin, 'loose-files')

    def test_the_identity_does_not_depend_on_the_names_or_the_archive(self):
        first = unlisted_set(self.archive('one.zip', self.files()))
        renamed = {name.replace('toy', 'other'): data for name, data in self.files().items()}
        second = unlisted_set(self.archive('two.zip', renamed))
        self.assertEqual(first.sha256, second.sha256)
        changed = unlisted_set(self.archive('three.zip', self.files(**{'toy-v1.bin': bytes([9]) * 0x800})))
        self.assertNotEqual(first.sha256, changed.sha256)

    def test_a_staged_copy_that_changed_is_refused(self):
        path = self.archive('toy.zip', self.files())
        game = unlisted_set(path)
        other = self.archive('toy2.zip', self.files(**{'toy-v1.bin': bytes([9]) * 0x800}))
        with self.assertRaises(ValueError):
            write_container(other, self.root / 'x.neo', game, [])

    def test_no_neo_geo_stamped_module_names_it(self):
        """The conversion modules know nothing of it: only the profile's hooks do (it is a judge module of no stamp)."""
        root = Path(__file__).resolve().parents[1] / 'retrorecomp'
        for name in ('neogeo.py', 'neogeo_conversion.py', 'neogeo_build.py', 'neogeo_knowledge.py', 'systems/neogeo.py'):
            self.assertNotIn('neogeo_homebrew', (root / name).read_text(encoding='utf-8'), name)


if __name__ == '__main__':
    unittest.main()
