"""Cartridges outside the catalogue: a ZIP holding one NEO container, and the loose files of a homebrew. Authored data only."""
from pathlib import Path
import struct
import tempfile
import unittest
import zlib
from zipfile import ZipFile, ZIP_STORED

from retrorecomp.neogeo import looks_like_neogeo_zip, mirror_short_fixed_rom, parse_neo, read_set
from retrorecomp.neogeo_homebrew import unlisted_set, write_container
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

    # --- a ZIP that holds one .neo -------------------------------------------------------------------------------------

    def test_a_zip_holding_one_neo_is_a_neo_cartridge(self):
        path = self.archive('Some Game.zip', {'Some Game.neo': neo_container(), 'readme.txt': b'text'})
        self.assertTrue(looks_like_neogeo_zip(path))
        game = read_set(path)
        loose = self.root / 'loose.neo'
        loose.write_bytes(neo_container())
        self.assertEqual((game.origin, game.set_name, game.title), ('neo-in-zip', 'Some Game', 'Authored neo'))
        self.assertEqual(game.sha256, parse_neo(loose).sha256)         # the same cartridge, loose or zipped
        self.assertIs(profile_for_path(path), NEOGEO)

    def test_the_container_is_written_beside_nothing_and_is_the_member(self):
        path = self.archive('Some Game.zip', {'Some Game.neo': neo_container()})
        game = read_set(path)
        staged = self.root / 'staged.neo'
        write_container(path, staged, game, [])
        self.assertEqual(staged.read_bytes(), neo_container())

    def test_two_neo_members_or_a_bad_signature_are_not_a_cartridge(self):
        two = self.archive('two.zip', {'a.neo': neo_container(), 'b.neo': neo_container()})
        self.assertFalse(looks_like_neogeo_zip(two))
        bad = self.archive('bad.zip', {'a.neo': b'NOPE' + bytes(5000)})
        self.assertFalse(looks_like_neogeo_zip(bad))
        broken = self.archive('broken.zip', {'a.neo': neo_container(lengths=(0x400, 0x20000, 0x10000, 0x1000, 0, 0x100))[:-8]})
        with self.assertRaises(ValueError):
            read_set(broken)

    # --- loose files ---------------------------------------------------------------------------------------------------

    def test_loose_files_are_placed_by_their_roles(self):
        path = self.archive('toy_game.zip', self.files())
        self.assertTrue(looks_like_neogeo_zip(path))
        game = read_set(path)
        self.assertEqual((game.origin, game.set_name, game.title, game.ngh), ('loose-files', 'toy_game', 'Toy Game', 0x0723))
        staged = self.root / 'staged.neo'
        write_container(path, staged, game, [])
        data = staged.read_bytes()
        self.assertEqual(data[:4], b'NEO\x01')
        self.assertEqual(struct.unpack_from('<6I', data, 4), (0x400, 0x20000, 0x10000, 0x1000, 0, 0x200))
        self.assertEqual(struct.unpack_from('<I', data, 40)[0], 0x0723)
        self.assertEqual(data[44:44 + 8], b'Toy Game')
        self.assertEqual(data[4096:4096 + 0x400], program())            # a program in the dump's byte order is kept as it is
        sprites = data[4096 + 0x400 + 0x20000 + 0x10000 + 0x1000:]
        self.assertEqual(sprites[0:4], bytes([0, 128, 1, 129]))          # the first sprite file gives the even bytes
        self.assertEqual(data[4096 + 0x400 + 0x20000 + 0x10000:][:2], bytes([4, 4]))
        self.assertEqual(data[4096 + 0x400 + 0x20000 + 0x10000 + 0x800:][:2], bytes([5, 5]))   # samples one after the other
        self.assertEqual(parse_neo(staged).ngh, 0x0723)

    def test_a_program_in_natural_order_gives_the_same_container(self):
        swapped = self.archive('a.zip', self.files())
        natural = self.archive('b.zip', self.files(**{'toy-p1.bin': program(swapped=False)}))
        outputs = []
        for path in (swapped, natural):
            game = read_set(path)
            self.assertEqual(game.ngh, 0x0723)
            staged = self.root / (path.stem + '.neo')
            write_container(path, staged, game, [])
            outputs.append(staged.read_bytes()[4096:4096 + 0x400])
        self.assertEqual(outputs[0], outputs[1])

    def test_a_short_fixed_rom_is_repeated_as_for_every_cartridge(self):
        path = self.archive('short.zip', self.files(**{'toy-s1.bin': bytes([2]) * 0x10000}))
        game = read_set(path)
        staged = self.root / 'short.neo'
        write_container(path, staged, game, [])
        self.assertTrue(mirror_short_fixed_rom(staged))
        self.assertEqual(parse_neo(staged).members[1]['bytes'], 0x20000)

    def test_what_cannot_be_placed_without_guessing_is_refused_with_the_catalogue_message(self):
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
                with self.assertRaises(ValueError) as caught:
                    read_set(path)
                self.assertIn('not recognized', str(caught.exception))

    def test_a_file_known_to_the_catalogue_keeps_the_catalogue_refusal(self):
        entries = self.files()
        known = [{'set': 'other', 'title': 'Other', 'parent': '', 'board': '',
                  'files': [{'name': 'x.p1', 'crc32': zlib.crc32(entries['toy-m1.bin']), 'region': 2, 'optional': 0}]}]
        path = self.archive('known.zip', entries)
        self.assertIsNone(unlisted_set(path, known, None))
        self.assertIsNotNone(unlisted_set(path, [], None))

    def test_documents_beside_the_files_are_ignored_and_a_set_name_must_be_the_archive_name(self):
        path = self.archive('toy.zip', self.files(**{'readme.txt': b'hello', 'cover.png': b'png'}))
        self.assertEqual(read_set(path, set_name='toy').origin, 'loose-files')
        with self.assertRaises(ValueError):
            read_set(path, set_name='another')

    def test_the_identity_does_not_depend_on_the_names_or_the_archive(self):
        first = read_set(self.archive('one.zip', self.files()))
        renamed = {name.replace('toy', 'other'): data for name, data in self.files().items()}
        second = read_set(self.archive('two.zip', renamed))
        self.assertEqual(first.sha256, second.sha256)
        changed = read_set(self.archive('three.zip', self.files(**{'toy-v1.bin': bytes([9]) * 0x800})))
        self.assertNotEqual(first.sha256, changed.sha256)

    def test_a_staged_copy_that_changed_is_refused(self):
        path = self.archive('toy.zip', self.files())
        game = read_set(path)
        other = self.archive('toy2.zip', self.files(**{'toy-v1.bin': bytes([9]) * 0x800}))
        with self.assertRaises(ValueError):
            write_container(other, self.root / 'x.neo', game, [])


if __name__ == '__main__':
    unittest.main()
