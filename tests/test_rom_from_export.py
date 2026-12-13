"""The cartridge read back from a game's own export (rom_from_export): authored programs only, no ROM, no window.

Each test builds a small PE or ELF that holds authored bytes the way an export holds a cartridge (a resource, a symbol, a C
array with the cartridge's own marks), and checks that only bytes whose SHA-256 is the game's identity come back."""
import hashlib
import json
import struct
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from retrorecomp import reconvert_run, rom_from_export as reader

RSRC_RVA = 0x1000


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def authored(size: int, seed: int = 1) -> bytes:
    return bytes((seed * 7 + i * 13 + (i >> 8)) & 0xFF for i in range(size))


def pe_with_resources(resources: dict) -> bytes:
    """A minimal 64-bit PE whose .rsrc holds `resources` as RCDATA, in the layout a resource compiler writes."""
    ids = sorted(resources)
    # root (1 entry: RCDATA) -> ids -> one language each -> data entries -> data
    root = 16 + 8
    by_id = 16 + 8 * len(ids)
    languages = len(ids) * (16 + 8)
    leaves = len(ids) * 16
    base = root + by_id + languages + leaves
    blob = bytearray(struct.pack('<IIHHHH', 0, 0, 0, 0, 0, 1) + struct.pack('<II', 10, 0x80000000 | root))
    blob += struct.pack('<IIHHHH', 0, 0, 0, 0, 0, len(ids))
    for index, identifier in enumerate(ids):
        blob += struct.pack('<II', identifier, 0x80000000 | (root + by_id + index * 24))
    for index in range(len(ids)):
        blob += struct.pack('<IIHHHH', 0, 0, 0, 0, 0, 1) + struct.pack('<II', 0x409, root + by_id + languages + index * 16)
    offset = base
    for identifier in ids:
        blob += struct.pack('<IIII', RSRC_RVA + offset, len(resources[identifier]), 0, 0)
        offset += (len(resources[identifier]) + 7) & ~7
    for identifier in ids:
        blob += resources[identifier] + b'\0' * (-len(resources[identifier]) % 8)
    raw = 0x400
    optional = bytearray(240)
    struct.pack_into('<H', optional, 0, 0x20B)
    struct.pack_into('<II', optional, 112 + 2 * 8, RSRC_RVA, len(blob))
    coff = struct.pack('<HHIIIHH', 0x8664, 1, 0, 0, 0, len(optional), 0x22)
    section = struct.pack('<8sIIIIIIHHI', b'.rsrc', len(blob), RSRC_RVA, len(blob), raw, 0, 0, 0, 0, 0x40000040)
    head = bytearray(b'MZ'.ljust(0x3C, b'\0') + struct.pack('<I', 0x40)) + b'PE\0\0' + coff + optional + section
    return bytes(head.ljust(raw, b'\0') + blob)


def elf_with_resources(resources: dict) -> bytes:
    """A minimal 64-bit ELF whose .rodata holds rr_resource_<id> .. _end, with a symbol table (as Linux exports keep it)."""
    rodata, symbols = bytearray(), []
    for identifier, data in sorted(resources.items()):
        start = len(rodata)
        rodata += data
        symbols += [(f'rr_resource_{identifier}', start), (f'rr_resource_{identifier}_end', len(rodata))]
        rodata += b'\0' * (-len(rodata) % 16)
    names, table = b'\0', struct.pack('<IBBHQQ', 0, 0, 0, 0, 0, 0)
    for name, value in symbols:
        table += struct.pack('<IBBHQQ', len(names), 0x01, 0, 1, 0x1000 + value, 0)
        names += name.encode() + b'\0'
    header = 64
    offsets = [header, header + len(rodata), header + len(rodata) + len(table)]
    shoff = offsets[2] + len(names)
    ident = b'\x7fELF\x02\x01\x01'.ljust(16, b'\0')
    out = ident + struct.pack('<HHIQQQIHHHHHH', 2, 62, 1, 0, 0, shoff, 0, 64, 0, 0, 64, 4, 0)
    out += bytes(rodata) + table + names

    def section(kind, address, offset, size, link=0, entry=0):
        return struct.pack('<IIQQQQIIQQ', 0, kind, 2, address, offset, size, link, 0, 16, entry)
    out += section(0, 0, 0, 0)
    out += section(1, 0x1000, offsets[0], len(rodata))
    out += section(2, 0, offsets[1], len(table), link=3, entry=24)
    out += section(3, 0, offsets[2], len(names))
    return out


class ReadTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def exe(self, data: bytes, name='Game.exe') -> Path:
        path = self.folder / name
        path.write_bytes(data)
        return path

    def test_a_resource_of_a_windows_export(self):
        rom = authored(32768)
        for system, resource in (('nes', 103), ('md', 103), ('gba', 201), ('n64', 298)):
            with self.subTest(system):
                exe = self.exe(pe_with_resources({101: b'icon', resource: rom, 104: b'marker'}), system + '.exe')
                self.assertEqual(reader.recover(exe, system, digest(rom)), rom)
                # Bytes that are not the game's are never taken.
                self.assertIsNone(reader.recover(exe, system, digest(rom + b'x')))

    def test_a_symbol_of_a_linux_export(self):
        rom = authored(16384, 3)
        exe = self.exe(elf_with_resources({101: b'icon', 103: rom, 104: b'marker'}))
        self.assertEqual(reader.recover(exe, 'snes', digest(rom)), rom)
        self.assertIsNone(reader.recover(exe, 'snes', digest(b'other')))

    def test_a_master_system_array_with_or_without_the_header(self):
        for marked in (True, False):
            rom = bytearray(authored(0x8000, 5))
            if marked:
                rom[0x7FF0:0x7FF8] = b'TMR SEGA'
            rom = bytes(rom)
            # sms_rom[] then sms_rom_size, in a program of other bytes.
            program = authored(4096, 9) + rom + struct.pack('<Q', len(rom)) + authored(4096, 11)
            exe = self.exe(program, f'sms{marked}.exe')
            with self.subTest(marked=marked):
                self.assertEqual(reader.recover(exe, 'sms', digest(rom), size=len(rom)), rom)
                self.assertEqual(reader.recover(exe, 'gg', digest(rom)), rom)        # no report: the usual sizes
                self.assertIsNone(reader.recover(exe, 'sms', digest(rom[:-1] + b'\xff'), size=len(rom)))

    def test_a_game_boy_array(self):
        rom = bytearray(authored(0x8000, 7))
        rom[0x104:0x104 + len(reader.GAMEBOY_LOGO)] = reader.GAMEBOY_LOGO
        rom[0x148] = 0                                                          # 32 KiB
        rom = bytes(rom)
        exe = self.exe(authored(3000, 2) + rom + authored(3000, 4))
        self.assertEqual(reader.recover(exe, 'gb', digest(rom)), rom)
        self.assertEqual(reader.recover(exe, 'gbc', digest(rom), size=len(rom)), rom)

    def test_what_cannot_be_read_asks_for_the_rom(self):
        rom = authored(8192)
        exe = self.exe(pe_with_resources({103: rom}))
        self.assertIsNone(reader.recover(exe, 'zxs', digest(rom)))                 # not a cartridge the export holds
        self.assertIsNone(reader.recover(exe, 'amiga', digest(rom)))
        self.assertIsNone(reader.recover(self.folder / 'gone.exe', 'nes', digest(rom)))
        self.assertIsNone(reader.recover(self.exe(b'not a program', 'junk.exe'), 'nes', digest(rom)))
        self.assertIsNone(reader.recover(exe, 'nes', ''))

    def test_the_written_file_keeps_the_dump_s_name_and_is_read_back_identical(self):
        rom = authored(32768, 13)
        exe = self.exe(pe_with_resources({103: rom}))
        report = self.folder / 'conversion-report.json'
        report.write_text(json.dumps({'rom': {'bytes': len(rom)}, 'source_rom': r'D:\roms\Some Game (USA).zip'}), 'utf-8')
        game = SimpleNamespace(system='md', executable=str(exe), identity=digest(rom), report=str(report), source='',
                               title='Some Game')
        scratch = self.folder / 'scratch'
        scratch.mkdir()
        target = reader.write(game, scratch)
        self.assertEqual((target.name, target.read_bytes()), ('Some Game (USA).md', rom))
        self.assertTrue(reader.available(game))
        game.report = ''
        self.assertEqual(reader.file_name(game, {}), 'Some Game.md')
        game.title, game.system = 'A: B?', 'snes'
        self.assertEqual(reader.file_name(game, {}), 'A B.sfc')


class FlowTests(unittest.TestCase):
    """The reconversion uses the export only for a game whose ROM was not found, and leaves its report naming the player's file."""

    def test_the_lookup_takes_back_only_the_games_without_a_rom(self):
        from retrorecomp.ui_bridge_games import GamesServices
        found, missing, unreadable = ('found', Path('a.sms')), ('missing', None), ('unreadable', None)
        with patch.object(reader, 'available', side_effect=lambda game: game == 'missing'):
            host = SimpleNamespace(lookup_cancel=threading.Event())
            pairs = GamesServices.take_back_from_exports(host, [found, missing, unreadable])
        self.assertEqual(pairs[0], found)
        self.assertIsInstance(pairs[1][1], reader.Embedded)
        self.assertEqual(pairs[2], unreadable)                      # its folder is asked for as before

    def test_the_report_keeps_the_player_s_own_source(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'conversion-report.json'
            path.write_text(json.dumps({'source_rom': r'C:\tmp\rr-rom-1\G.md', 'rom': {'path': r'C:\tmp\rr-rom-1\G.md',
                                                                                  'sha256': 'x'}}), 'utf-8')
            reconvert_run.keep_original_source(path, r'D:\roms\G.zip')
            data = json.loads(path.read_text('utf-8'))
        self.assertEqual((data['source_rom'], data['rom']['path']), (r'D:\roms\G.zip',) * 2)


if __name__ == '__main__':
    unittest.main()
