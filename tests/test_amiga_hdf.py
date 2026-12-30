"""Hard-disk image reader of the Amiga WHDLoad installs, on small OFS volumes written by the test itself (no game, no ROM)."""
import struct
import unittest
import zlib

from retrorecomp import amiga_hdf

BLOCK = 512


def _checksummed(block: bytearray, at: int = 20) -> bytes:
    struct.pack_into('>I', block, at, 0)
    total = sum(struct.unpack('>128I', bytes(block))) & 0xFFFFFFFF
    struct.pack_into('>I', block, at, (-total) & 0xFFFFFFFF)
    return bytes(block)


def _hash(name: str) -> int:
    """AmigaDOS's hash of a name (OFS, not international), the slot of a directory's table."""
    value = len(name)
    for c in name.upper():
        value = (value * 13 + ord(c)) & 0x7FF
    return value % 72


class Volume:
    """An OFS volume (DOS\\0) built in memory: `add(path, data)` makes the folders on the way."""

    def __init__(self, name='Game', blocks=400, dos=b'DOS\x00', root=None):
        self.name, self.count, self.dos = name, blocks, dos
        self.root = (blocks + 1) // 2 if root is None else root
        self.next = 2
        self.blocks = {}
        self.folders = {'': self.root}
        self.tables = {self.root: [0] * 72}
        self.chains = {}           # block -> next in its hash chain
        self.parents = {}
        self.headers = {}          # header block -> (name, kind, size, comment, data blocks, extension blocks)

    def _take(self) -> int:
        while self.next == self.root:
            self.next += 1
        number, self.next = self.next, self.next + 1
        return number

    def _link(self, parent: int, name: str, number: int):
        slot = _hash(name)
        self.chains[number] = self.tables[parent][slot]
        self.tables[parent][slot] = number
        self.parents[number] = parent

    def _folder(self, path: str) -> int:
        if path in self.folders:
            return self.folders[path]
        parent_path, _, name = path.rpartition('/')
        parent = self._folder(parent_path)
        number = self._take()
        self.folders[path] = number
        self.tables[number] = [0] * 72
        self.headers[number] = (name, 2, 0, '', [], [])
        self._link(parent, name, number)
        return number

    def add(self, path: str, data: bytes, comment: str = '') -> int:
        parent_path, _, name = path.rpartition('/')
        parent = self._folder(parent_path)
        number = self._take()
        pieces = [data[k:k + 488] for k in range(0, len(data), 488)]
        data_blocks = [self._take() for _ in pieces]
        extensions = [self._take() for _ in range(max(0, (len(pieces) - 1) // 72))]
        for seq, (block, piece) in enumerate(zip(data_blocks, pieces), 1):
            b = bytearray(BLOCK)
            following = data_blocks[seq] if seq < len(data_blocks) else 0
            struct.pack_into('>IIIII', b, 0, 8, number, seq, len(piece), following)
            b[24:24 + len(piece)] = piece
            self.blocks[block] = _checksummed(b)
        self.headers[number] = (name, -3, len(data), comment, data_blocks, extensions)
        self._link(parent, name, number)
        return number

    def _header(self, number: int) -> bytes:
        name, kind, size, comment, data_blocks, extensions = self.headers[number]
        b = bytearray(BLOCK)
        tables = [data_blocks[k:k + 72] for k in range(0, len(data_blocks), 72)] or [[]]
        own = tables[0]
        struct.pack_into('>IIII', b, 0, 2, number, len(own) if kind == -3 else 0, 0)
        struct.pack_into('>I', b, 16, own[0] if own else 0)
        entries = own if kind == -3 else None
        if entries is not None:
            for k, block in enumerate(entries):
                struct.pack_into('>I', b, 24 + 4 * (71 - k), block)
        else:
            for k, block in enumerate(self.tables[number]):
                struct.pack_into('>I', b, 24 + 4 * k, block)
        struct.pack_into('>I', b, 324, size)
        raw = comment.encode('latin-1')
        b[328] = len(raw)
        b[329:329 + len(raw)] = raw
        raw = name.encode('latin-1')
        b[432] = len(raw)
        b[433:433 + len(raw)] = raw
        struct.pack_into('>III', b, 496, self.chains.get(number, 0), self.parents[number], extensions[0] if extensions else 0)
        struct.pack_into('>i', b, 508, kind)
        for k, ext in enumerate(extensions):
            e = bytearray(BLOCK)
            listed = tables[k + 1]
            struct.pack_into('>III', e, 0, 16, ext, len(listed))
            for j, block in enumerate(listed):
                struct.pack_into('>I', e, 24 + 4 * (71 - j), block)
            struct.pack_into('>III', e, 496, 0, number, extensions[k + 1] if k + 1 < len(extensions) else 0)
            struct.pack_into('>i', e, 508, -3)
            self.blocks[ext] = _checksummed(e)
        return _checksummed(b)

    def image(self) -> bytes:
        out = bytearray(self.count * BLOCK)
        out[0:4] = self.dos
        struct.pack_into('>I', out, 8, 880 if self.count > 880 else 0)
        for number in self.headers:
            self.blocks[number] = self._header(number)
        root = bytearray(BLOCK)
        struct.pack_into('>IIII', root, 0, 2, 0, 0, 72)
        for k, block in enumerate(self.tables[self.root]):
            struct.pack_into('>I', root, 24 + 4 * k, block)
        raw = self.name.encode('latin-1')
        root[432] = len(raw)
        root[433:433 + len(raw)] = raw
        struct.pack_into('>i', root, 508, 1)
        self.blocks[self.root] = _checksummed(root)
        for number, block in self.blocks.items():
            out[number * BLOCK:(number + 1) * BLOCK] = block
        return bytes(out)


class HdfTest(unittest.TestCase):
    def install(self):
        v = Volume('Superfrog')
        v.add('game.slave', b'\x00\x00\x03\xf3' + b'S' * 300)
        v.add('Superfrog.info', b'I' * 100, comment='icon')
        v.add('data/level1', bytes(range(256)) * 9)          # five data blocks
        v.add('data/sub/empty', b'')
        return v

    def test_lists_every_file_under_the_volume_name_as_the_install_folder(self):
        blob = self.install().image()
        names = [m.name for m in amiga_hdf.members(blob)]
        self.assertEqual(names, ['Superfrog/data/', 'Superfrog/data/level1', 'Superfrog/data/sub/', 'Superfrog/data/sub/empty', 'Superfrog/game.slave', 'Superfrog/Superfrog.info'])
        self.assertEqual(amiga_hdf.volume_name(blob), 'Superfrog')

    def test_extracts_the_bytes_with_size_comment_and_crc(self):
        blob = self.install().image()
        found = {m.name: m for m in amiga_hdf.members(blob)}
        level = found['Superfrog/data/level1']
        self.assertEqual(amiga_hdf.extract(blob, level), bytes(range(256)) * 9)
        self.assertEqual((level.size, level.crc), (2304, zlib.crc32(bytes(range(256)) * 9)))
        self.assertEqual(found['Superfrog/Superfrog.info'].comment, 'icon')
        self.assertEqual(amiga_hdf.extract(blob, found['Superfrog/data/sub/empty']), b'')

    def test_a_file_beyond_72_blocks_follows_its_extension_blocks(self):
        v = Volume('Big', blocks=600)
        data = bytes((k * 7) & 0xFF for k in range(488 * 150 + 17))
        v.add('Disk.1', data)
        blob = v.image()
        (m,) = amiga_hdf.members(blob)
        self.assertEqual(amiga_hdf.extract(blob, m), data)

    def test_the_root_is_found_where_the_boot_block_says(self):
        v = Volume('Moved', blocks=2000, root=880)           # not the middle of the volume
        v.add('game.slave', b'x' * 10)
        self.assertEqual([m.name for m in amiga_hdf.members(v.image())], ['Moved/game.slave'])

    def test_a_changed_bit_in_a_data_block_refuses_the_volume_with_the_file_name(self):
        v = self.install()
        blob = bytearray(v.image())
        header = next(n for n, h in v.headers.items() if h[0] == 'level1')
        blob[v.headers[header][4][2] * BLOCK + 100] ^= 0x10
        with self.assertRaisesRegex(amiga_hdf.HdfError, 'checksum in a data block .* of data/level1'):
            amiga_hdf.members(bytes(blob))

    def test_a_damaged_header_is_refused(self):
        v = self.install()
        blob = bytearray(v.image())
        header = next(n for n, h in v.headers.items() if h[0] == 'game.slave')
        blob[header * BLOCK + 300] ^= 1
        with self.assertRaisesRegex(amiga_hdf.HdfError, 'header block of game.slave'):
            amiga_hdf.members(bytes(blob))

    def test_other_file_systems_and_partitioned_disks_are_refused_by_name(self):
        v = Volume(dos=b'DOS\x01')
        v.add('a', b'1')
        with self.assertRaisesRegex(amiga_hdf.HdfError, r'FFS file system \(DOS\\1\)'):
            amiga_hdf.members(v.image())
        with self.assertRaisesRegex(amiga_hdf.HdfError, 'RDB'):
            amiga_hdf.members(b'RDSK' + bytes(4 * BLOCK))
        with self.assertRaisesRegex(amiga_hdf.HdfError, 'no AmigaDOS volume'):
            amiga_hdf.members(b'\x1a-lh0-' + bytes(4 * BLOCK))

    def test_a_truncated_image_and_a_lost_root_are_refused(self):
        blob = self.install().image()
        with self.assertRaisesRegex(amiga_hdf.HdfError, 'whole number'):
            amiga_hdf.members(blob[:-100])
        broken = bytearray(blob)
        broken[200 * BLOCK + 20] ^= 1                             # the root's checksum
        with self.assertRaisesRegex(amiga_hdf.HdfError, 'no root block'):
            amiga_hdf.members(bytes(broken))

    def test_a_directory_that_loops_is_refused(self):
        v = Volume('Loop')
        a = v.add('a', b'1')
        v.chains[a] = a
        with self.assertRaisesRegex(amiga_hdf.HdfError, 'loops'):
            amiga_hdf.members(v.image())

    def test_a_file_changed_after_the_listing_is_refused(self):
        v = Volume('Game')
        v.add('f', b'abc')
        blob = v.image()
        (m,) = amiga_hdf.members(blob)
        v2 = Volume('Game')
        v2.add('f', b'abd')
        with self.assertRaisesRegex(amiga_hdf.HdfError, 'changed'):
            amiga_hdf.extract(v2.image(), m)

    def test_is_volume_reads_the_content(self):
        self.assertTrue(amiga_hdf.is_volume(b'DOS\x00'))
        self.assertTrue(amiga_hdf.is_volume(b'RDSK'))
        self.assertFalse(amiga_hdf.is_volume(b'\x1a\x00-lh0-'))


if __name__ == '__main__':
    unittest.main()
