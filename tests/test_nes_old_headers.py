"""Old iNES dumps signed by the tool that made them: bytes 7 to 15 are a text, not a board (nes.board_header). Authored headers only."""
from __future__ import annotations

import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from retrorecomp import nes
from retrorecomp.batch import identify


def header(six: int = 0, tail: bytes = b'', *, prg: int = 2, chr_: int = 1) -> bytes:
    return (b'NES\x1a' + bytes([prg, chr_, six]) + tail).ljust(16, b'\0')


def cartridge(head: bytes) -> bytes:
    trainer = 512 if head[6] & 4 else 0
    return head + bytes(trainer + head[4] * 16384 + head[5] * 8192)


class NesOldHeaders(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()

    def read(self, data: bytes, name: str = 'Game.nes'):
        path = self.root / name
        path.write_bytes(data)
        return nes.read_nes_rom(path)

    def test_a_text_from_byte_7_is_ignored_and_byte_6_names_the_mapper(self):
        # The texts old tools left, and the shapes of the players' reports: byte 7 at 44, 64, 40, 02 and 00 (hexadecimal).
        for text in (b'DiskDude!', b'demiforce', b'MJR\0\0\0\0\0\0', b'@text', b'\x02text', b'\0text', b'\x02\0\0\0\0text', b'DiskNi03'):
            for six, mapper in ((0x00, 0), (0x11, 1), (0x21, 2), (0x31, 3), (0x49, 4), (0x51, 5), (0x81, 8), (0x05, 0)):
                with self.subTest(text=text, mapper=mapper):
                    signed = header(six, text)
                    self.assertEqual(nes.board_header(signed), header(six))
                    rom = self.read(cartridge(signed))
                    self.assertEqual((rom.mapper, rom.nes2, rom.video_standard), (mapper, False, 'ntsc'))

    def test_a_clean_header_of_every_mapper_reads_as_before(self):
        for low in range(16):
            for high in range(16):
                for ram in (0, 1, 4, 16):
                    clean = header(low << 4 | 1, bytes([high << 4, ram]))
                    self.assertEqual(nes.board_header(clean), clean)
                self.assertEqual(self.read(cartridge(header(low << 4, bytes([high << 4])))).mapper, high << 4 | low)
        # « Ni03 » starts at byte 10: byte 7 still names the mapper. A clean cabinet dump (Vs., PlayChoice) stays one, and is refused as one.
        for kept in (b'\x40\0\0Ni0330', b'\x01', b'\x02'):
            self.assertEqual(nes.board_header(header(0x20, kept)), header(0x20, kept))

    def test_a_nes_2_header_is_never_touched(self):
        for seven in range(256):
            if seven & 12 == 8:
                for rest in (bytes(8), bytes(range(1, 9)), b'\xff' * 8):
                    written = header(0x42, bytes([seven]) + rest)
                    self.assertEqual(nes.board_header(written), written)

    def test_the_television_of_a_clean_pal_header_is_still_read(self):
        self.assertEqual(self.read(cartridge(header(0, b'\0\0\x01'))).timing_source, 'ines_header')
        self.assertEqual(self.read(cartridge(header(0, b'DiskDude!')), 'Game (Europe).nes').timing_source, 'filename_region')

    def test_the_file_keeps_its_bytes_and_its_identity(self):
        data = cartridge(header(0x11, b'DiskDude!'))
        rom = self.read(data)
        self.assertEqual((rom.data, rom.sha256), (data, hashlib.sha256(data).hexdigest()))
        found = identify(rom.path)
        self.assertEqual((found.system, found.sha256), ('nes', rom.sha256))
        self.assertEqual((self.root / 'Game.nes').read_bytes(), data)

    def test_the_engine_is_given_the_header_the_reader_read(self):
        for tail, expected in ((b'DiskDude!', bytes(9)), (b'\x40', b'\x40' + bytes(8))):
            data = cartridge(header(0x11, tail))
            self.read(data)
            given, said = [], []

            def stop(project, *args, **options):
                given.append(((Path(project) / 'rom.nes').read_bytes(), args[1], options['mapper']))
                raise RuntimeError('far enough')
            with patch.object(nes, 'ROOT', self.root / f'work{len(tail)}'), patch.object(nes, 'prepare_host', stop), \
                 patch.object(nes, 'prepare_game_icon', lambda *a, **k: None), \
                 patch.object(nes, '_dependencies', lambda emit: (self.root,) * 4 + ('Ninja',)), \
                 patch.dict(os.environ, {'RETRO_RECOMP_LIBRARY_DIR': str(self.root / 'library')}):
                with self.assertRaisesRegex(RuntimeError, 'far enough'):
                    nes.convert_nes(self.root / 'Game.nes', title='Game', output=self.root / 'out', emit=said.append)
            (image, identity, mapper), = given
            self.assertEqual(image, data[:7] + expected + data[16:])
            self.assertEqual((identity, mapper), (hashlib.sha256(data).hexdigest(), expected[0] & 0xF0 | 1))
            self.assertEqual(any('text of an old dumping tool' in line for line in said), tail == b'DiskDude!')


if __name__ == '__main__':
    unittest.main()
