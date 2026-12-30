"""The original read back from a game's own export (rom_from_export): authored programs, discs and archives only, no window.

Each test builds a small PE or ELF that holds authored bytes the way an export holds a cartridge (a resource, a symbol, a C
array with the cartridge's own marks), and checks that only bytes whose SHA-256 is the game's identity come back."""
import errno
import hashlib
import io
import json
import os
import queue
import struct
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from retrorecomp import (amiga, amiga_cd32, amiga_cd32_disc, amiga_conversion, atarist, batch, cdi, disc_pack, disc_unpack, megacd, msx_disk, pcecd_build, pcecd_conversion,
                         pcecd_disc, psx, psx_disc, psx_pack, reconvert_run, recovered, rom_from_export as reader, saturn, saturn_disc,
                         scummvm_export, x68000, x68000_media)
from test_amiga_lha import level0
from test_amiga_whdload import hunk_file, slave_code
import test_amiga_cd32_disc
import test_cdi_disc
import test_megacd
if os.name == 'nt':
    import _winapi
import test_pcecd_disc
import test_saturn_disc
from test_psx_disc import SECTOR, raw_sector, user_sectors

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

    def test_a_program_that_is_not_packed_needs_no_upx(self):
        rom = authored(16384, 3)
        for exe in (self.exe(elf_with_resources({103: rom})), self.exe(pe_with_resources({103: rom}), 'pe.exe')):
            with patch.object(reader.subprocess, 'run', side_effect=AssertionError('UPX was started')):
                self.assertEqual(reader.recover(exe, 'snes', digest(rom)), rom)

    def test_a_packed_game_where_upx_cannot_start_says_so(self):
        # The bundled UPX is an x86-64 program: a 64-bit ARM computer answers ENOEXEC.
        refused = OSError(errno.ENOEXEC, 'Exec format error')
        with patch.object(reader.subprocess, 'run', side_effect=refused) as started:
            with self.assertRaises(reader.CannotGiveBack) as caught:
                reader.recover(self.exe(b'\x7fELF' + bytes(232) + b'UPX!' + authored(9000, 1)), 'snes', digest(b'rom'))
            self.assertEqual((caught.exception.key, caught.exception.lasting), ('rom_export_packed', True))
            # The mark by chance in the game's own data: the program is read as it is.
            rom = authored(9000, 3) + b'UPX!' + authored(7000, 5)
            exe = self.exe(elf_with_resources({101: authored(5000, 7), 103: rom}))
            self.assertEqual(reader.recover(exe, 'snes', digest(rom)), rom)
            self.assertEqual(started.call_count, 2)

    def test_what_cannot_be_read_asks_for_the_rom(self):
        rom = authored(8192)
        exe = self.exe(pe_with_resources({103: rom}))
        self.assertIsNone(reader.recover(exe, 'zxs', digest(rom)))                 # not a cartridge the export holds
        self.assertIsNone(reader.recover(exe, 'amiga', digest(rom)))
        self.assertIsNone(reader.recover(self.folder / 'gone.exe', 'nes', digest(rom)))
        self.assertIsNone(reader.recover(self.exe(b'not a program', 'junk.exe'), 'nes', digest(rom)))
        self.assertIsNone(reader.recover(exe, 'nes', ''))
        self.assertFalse(reader.supports('neogeo'))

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


class DiscAndDiskTests(unittest.TestCase):
    """The machines of several files: the original is proved piece by piece, and the game keeps its identity."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.scratch = self.folder / 'scratch'
        self.scratch.mkdir()
        self.addCleanup(recovered.forget, self.scratch)

    def game(self, system, executable, identity, report: dict):
        path = self.folder / 'conversion-report.json'
        path.write_text(json.dumps(report), 'utf-8')
        return SimpleNamespace(system=system, executable=str(executable), identity=identity, report=str(path), source='',
                               title='Authored')

    def disc(self, name: str, seed: int = 0) -> Path:
        """A data track, then two audio tracks the sheet lists without their gap, the first ending in silence."""
        user, _ = user_sectors()
        data = b''.join(raw_sector(i, u) for i, u in enumerate(user))
        frames = len(user)
        sound = bytes((seed + i) % 251 + 1 for i in range(20 * SECTOR)) + bytes(80 * SECTOR)
        (self.folder / f'{name}.bin').write_bytes(data + sound + bytes((i % 7) + 1 for i in range(20 * SECTOR)))
        msf = lambda f: f'{f // 4500:02d}:{f // 75 % 60:02d}:{f % 75:02d}'
        cue = self.folder / f'{name}.cue'
        cue.write_text(f'FILE "{name}.bin" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n'
                       f'  TRACK 02 AUDIO\n    INDEX 01 {msf(frames)}\n'
                       f'  TRACK 03 AUDIO\n    INDEX 01 {msf(frames + 100)}\n', encoding='ascii')
        return cue

    def test_a_playstation_disc_comes_back_whole(self):
        cue = self.disc('g')
        identity = psx.read_input(cue).sha256
        program = self.folder / 'program'
        program.write_bytes(pe_with_resources({101: authored(4096)}))
        exe = psx_pack.write_embedded(cue, program, self.folder / 'game.exe')
        self.assertIn(b'INDEX 00', exe.read_bytes())           # the game's sheet lists the silent gap the player's did not
        game = self.game('psx', exe, identity, {'source_rom': r'D:\roms\Some Disc.cue'})
        target = reader.write(game, self.scratch)
        self.assertEqual(target.name, 'Some Disc.cue')
        self.assertEqual(psx.read_input(target).sha256, identity)
        game.identity = '0' * 64                                            # not this game's disc
        self.assertIsNone(reader.write(game, self.scratch))

    def test_a_playstation_disc_s_sbi_record_comes_back(self):
        cue = self.disc('g')
        record = b'SBI\0' + bytes(14) * 4
        cue.with_suffix('.sbi').write_bytes(record)
        program = self.folder / 'program'
        program.write_bytes(pe_with_resources({101: authored(4096)}))
        exe = psx_pack.write_embedded(cue, program, self.folder / 'game.exe')
        target = reader.write(self.game('psx', exe, psx.read_input(cue).sha256, {'source_rom': 'g.cue'}), self.scratch)
        self.assertEqual(target.with_suffix('.sbi').read_bytes(), record)

    def test_two_discs_come_back_as_a_playlist(self):
        self.disc('a', 1), self.disc('b', 2)
        playlist = self.folder / 'Two.m3u'
        playlist.write_text('a.cue\nb.cue\n', 'utf-8')
        identity = psx.read_input(playlist).sha256
        program = self.folder / 'program'
        program.write_bytes(pe_with_resources({101: authored(2048)}))
        exe = psx_pack.write_embedded(playlist, program, self.folder / 'game.exe')
        target = reader.write(self.game('psx', exe, identity, {'rom': {'name': 'Two.m3u'}}), self.scratch)
        self.assertEqual((target.name, psx.read_input(target).sha256), ('Two.m3u', identity))

    def test_atari_st_disks_of_one_image_or_of_a_zip(self):
        first, second = authored(4000, 3), authored(5000, 4)
        exe = self.folder / 'st.exe'
        exe.write_bytes(pe_with_resources({301: first}))
        rom = {'sha256': digest(first), 'format': 'atarist-disk', 'name': 'Game.st',
               'disks': [{'name': 'Game.st', 'sha256': digest(first), 'format': 'st'}]}
        target = reader.write(self.game('atarist', exe, digest(first), {'rom': rom}), self.scratch)
        self.assertEqual((target.name, atarist.read_input(target).sha256), ('Game.st', digest(first)))

        exe.write_bytes(pe_with_resources({301: first, 302: second}))
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as archive:
            archive.writestr('Game (Disk 1).st', first)
            archive.writestr('Game (Disk 2).st', second)
        identity = digest(buffer.getvalue())                                  # the player's ZIP, which cannot be rebuilt
        rom = {'sha256': identity, 'format': 'atarist-zip', 'name': 'Game.zip',
               'disks': [{'name': f'Game (Disk {n}).st', 'sha256': digest(d), 'format': 'st'} for n, d in ((1, first), (2, second))]}
        game = self.game('atarist', exe, identity, {'rom': rom})
        target = reader.write(game, self.scratch)
        item = atarist.read_input(target)
        self.assertEqual((item.sha256, item.disk_data()), (identity, [first, second]))
        recovered.forget(self.scratch)                                        # the claim goes with the scratch folder
        self.assertEqual(atarist.read_input(target).sha256, digest(target.read_bytes()))
        rom['disks'][1]['sha256'] = digest(first)                             # a disk that is not the one the report names
        self.assertIsNone(reader.write(self.game('atarist', exe, identity, {'rom': rom}), self.scratch))

        (self.folder / 'one.st').write_bytes(first)                           # loose disks, one playlist: given back as a playlist of disks
        (self.folder / 'two.st').write_bytes(second)
        (self.folder / 'Game.m3u').write_text('one.st\ntwo.st\n', 'utf-8')
        item = atarist.read_input(self.folder / 'Game.m3u')
        target = reader.write(self.game('atarist', exe, item.sha256, {'rom': item.metadata()}), self.scratch)
        self.assertEqual((target.name, atarist.read_input(target).sha256, atarist.read_input(target).disk_data()), ('Game.m3u', item.sha256, [first, second]))

    def test_commodore_64_disks_of_one_image_or_of_a_set(self):
        from retrorecomp import c64_disk
        first, second = bytes(174848), b'\1' * 174848
        exe = self.folder / 'c64.exe'
        # What the player gave, as the conversion's own reader records it in the report: an image with its start command, then a ZIP.
        given = self.folder / 'Game (Crack).d64'
        given.write_bytes(first)
        (self.folder / 'Game (Crack).start.txt').write_text('load"boot",8,1\n', encoding='utf-8')
        source = c64_disk.read_input(given)
        exe.write_bytes(pe_with_resources({290: b'kernal', 301: first}))
        target = reader.write(self.game('c64', exe, source.sha256, {'rom': source.metadata()}), self.scratch)
        again = c64_disk.read_input(target)
        self.assertEqual((target.name, again.sha256, again.start.command, again.start.player), ('Game (Crack).d64', source.sha256, 'load"boot",8,1', True))

        given = self.folder / 'Quest.zip'
        with zipfile.ZipFile(given, 'w') as archive:
            archive.writestr('Side A.d64', first)
            archive.writestr('Side B.d64', second)
        source = c64_disk.read_input(given)
        record = {'rom': source.metadata()}
        exe.write_bytes(pe_with_resources({301: first, 302: second}))
        target = reader.write(self.game('c64', exe, source.sha256, record), self.scratch)
        again = c64_disk.read_input(target)
        self.assertEqual((target.name, again.title, again.sha256, again.disk_data()), ('Quest.m3u', 'Quest', source.sha256, [first, second]))
        self.assertFalse((self.scratch / 'Quest.start.txt').exists())         # the directory's own program: no file of the player's
        exe.write_bytes(pe_with_resources({301: first, 302: first}))          # a disk that is not the one the report names
        self.assertIsNone(reader.write(self.game('c64', exe, source.sha256, record), self.scratch))
        exe.write_bytes(pe_with_resources({301: first, 302: second, 303: first}))     # a disk the report does not name
        self.assertIsNone(reader.write(self.game('c64', exe, source.sha256, record), self.scratch))

    def test_commodore_64_program_comes_back_as_its_disk_under_the_programs_identity(self):
        from retrorecomp import c64_disk
        given = self.folder / 'Authored.prg'
        given.write_bytes(bytes((1, 8)) + b'\x0b\x08\x0a\x00\x9e2061\x00\x00\x00' + bytes(300))
        source = c64_disk.read_input(given)
        exe = self.folder / 'c64.exe'
        disk = source.disk_data()[0]
        exe.write_bytes(pe_with_resources({290: b'kernal', 301: disk}))
        record = {'rom': source.metadata()}
        self.assertEqual(record['rom']['format'], 'c64-program')
        target = reader.write(self.game('c64', exe, source.sha256, record), self.scratch)
        self.assertEqual(target.name, 'Authored.d64')
        again = c64_disk.read_input(target)
        self.assertEqual((again.sha256, again.start.command, again.disk_data()), (source.sha256, source.start.command, [disk]))
        exe.write_bytes(pe_with_resources({301: disk[:-1] + b'\1'}))            # a disk that is not the one the report names
        self.assertIsNone(reader.write(self.game('c64', exe, source.sha256, record), self.scratch))

    def test_an_amiga_install_from_the_record_of_its_report(self):
        slave = hunk_file(slave_code(current='data/'))
        icon = b''.join(struct.pack('>I', len(t) + 1) + t + b'\0' for t in (b'CUSTOM1=3', b'PRIVATE'))
        archive = self.folder / 'Authored (NTSC).lha'
        archive.write_bytes(level0('Game/Game.slave', slave) + level0('Game/Game.info', icon)
                            + level0('Game/data/Main', authored(900)) + level0('Game/data/s/More', b'') + level0('Game/data/Save/', b'') + b'\0')
        source = amiga.read_input(archive)
        extracted = amiga_conversion.extract_install(source, self.folder / 'install')
        record = amiga_conversion.recovery_record(source, extracted, self.folder / 'install')
        self.assertEqual(record['tooltypes'], ['CUSTOM1=3'])                    # no other byte of the icon
        self.assertEqual(record['folders'], ['Save/'])                          # an empty folder comes back too
        self.assertIn('file Save/\tfiles/folder\n', (self.folder / 'install/install.txt').read_text('utf-8'))
        files = [(self.folder / 'install' / stored).read_bytes() for _, stored in sorted(extracted['files'].items())]
        exe = self.folder / 'amiga.exe'
        exe.write_bytes(pe_with_resources({300: slave, **{301 + n: data for n, data in enumerate(files)}}))
        report = {'rom': {'sha256': source.sha256, 'path': str(archive)}, 'recovery': record}
        target = reader.write(self.game('amiga', exe, source.sha256, report), self.scratch)
        again = amiga.read_input(target)
        self.assertEqual((target.name, again.sha256, again.data()), ('Authored (NTSC).lha', source.sha256, target.read_bytes()))
        self.assertNotEqual(digest(target.read_bytes()), source.sha256)
        rebuilt = amiga_conversion.extract_install(again, self.folder / 'again')
        self.assertEqual((rebuilt['custom'], sorted(rebuilt['files'])), (extracted['custom'], sorted(extracted['files'])))
        self.assertEqual(rebuilt['install'].folders, ('Save/',))
        del report['recovery']                                                 # an older export: its archive is asked for
        self.assertEqual(self.refused(self.game('amiga', exe, source.sha256, report)), ['rom_export_old'])

    def test_an_amiga_game_on_floppy_disks_in_the_order_it_was_given(self):
        import gzip
        from retrorecomp import amiga_floppy
        from tests.test_amiga_disk import adf, boot_disk
        for names in (('G.adz',), ('G (Disk 1 of 2).adz', 'G (Disk 2 of 2).adz'), ('Zeta.adz', 'Alpha.adz')):      # the last: a playlist's order alone
            with self.subTest(names):
                images = [boot_disk(), adf(4)][:len(names)]
                for name, image in zip(names, images):
                    (self.folder / name).write_bytes(gzip.compress(image, 1))
                given = self.folder / names[0]
                if len(names) > 1:
                    given = self.folder / 'G.m3u'
                    given.write_text('\n'.join(names), encoding='utf-8')
                source = amiga_floppy.read_floppy(given)
                exe = self.folder / 'floppy.exe'
                exe.write_bytes(pe_with_resources({300 + n: image for n, image in enumerate(images)}))
                report = {'rom': source.metadata(), 'recovery': amiga_conversion.recovery_record(source, {}, self.folder)}
                target = reader.write(self.game('amiga', exe, source.sha256, report), self.scratch)
                again = amiga_floppy.read_floppy(target)
                self.assertEqual((again.sha256, [disk.image for disk in again.disks]), (source.sha256, images))
                exe.write_bytes(pe_with_resources({300: adf(9)}))
                self.assertIsNone(reader.write(self.game('amiga', exe, source.sha256, report), self.scratch))

    def refused(self, game):
        """The sentence's key the window is given when the export cannot give the original back."""
        said = []
        self.assertFalse(reader.available(game, lambda why: said.append(why.key)))
        return said

    def test_a_cpc_disk_and_the_player_s_start_command(self):
        disk = authored(194816, 6)
        exe = self.folder / 'cpc.exe'
        exe.write_bytes(pe_with_resources({103: disk, 104: authored(100)}))
        report = {'rom': {'sha256': digest(disk), 'bytes': len(disk), 'file': 'Authored (Europe).zip'},
                  'cpc_checks': {'run_command': 'RUN"DISC', 'run_command_source': 'player'}}
        target = reader.write(self.game('cpc', exe, digest(disk), report), self.scratch)
        self.assertEqual((target.name, target.read_bytes()), ('Authored (Europe).dsk', disk))
        self.assertEqual((self.scratch / 'Authored (Europe).start.txt').read_text('utf-8'), 'RUN"DISC\n')

    def test_msx_disks_are_cut_apart_again(self):
        disks = [authored(368640, 8), authored(737280, 9)]
        exe = self.folder / 'msx.exe'
        exe.write_bytes(pe_with_resources({103: b'\xff' * 8192, 106: b''.join(disks)}))
        identity = msx_disk.disk_set(digest(d) for d in disks)
        report = {'rom': {'sha256': identity, 'file': 'Authored.m3u'},
                  'hardware_devices': [{'id': 'disk-interface', 'details': {'disks': 2}}]}
        target = reader.write(self.game('msx2plus', exe, identity, report), self.scratch)
        item = msx_disk.read_disks(target)
        self.assertEqual((target.name, item.sha256, item.images), ('Authored.m3u', identity, tuple(disks)))
        self.assertIsNone(reader.write(self.game('msx2plus', exe, '0' * 64, report), self.scratch))

    def test_x68000_disks_from_their_resources(self):
        disks = [authored(x68000_media.XDF_BYTES, 3), authored(x68000_media.XDF_BYTES, 4)]
        exe = self.folder / 'x68.exe'
        exe.write_bytes(pe_with_resources({299: b'marker', 300: disks[0], 301: disks[1], 302: authored(64)}))
        identity = hashlib.sha256(('x68000-disk-set-v1\0' + '\0'.join(map(digest, disks))).encode()).hexdigest()
        report = {'rom': {'sha256': identity, 'name': 'Authored.m3u',
                          'disks': [r'D:\roms\Authored A.xdf', r'D:\roms\Authored B.xdf']},
                  'machine': {'media': [{'format': 'xdf', 'sha256': digest(d)} for d in disks]}}
        target = reader.write(self.game('x68', exe, identity, report), self.scratch)
        self.assertEqual((target.name, x68000.read_input(target).sha256), ('Authored.m3u', identity))
        self.assertEqual((self.scratch / 'Authored A.xdf').read_bytes(), disks[0])
        report['machine']['media'][1]['sha256'] = digest(disks[0])            # not the disk the report names
        self.assertIsNone(reader.write(self.game('x68', exe, identity, report), self.scratch))

    def pcecd_game(self, image: Path, identity: str) -> Path:
        exe = self.folder / 'pcecd.exe'
        exe.write_bytes(pe_with_resources({101: authored(4096)}))
        pcecd_build.append_disc(exe, image, identity)
        return exe

    def test_a_pc_engine_cd_of_a_sheet_of_an_iso_and_an_older_export(self):
        folder = self.folder / 'set'
        folder.mkdir()
        sheet = test_pcecd_disc.write_cue(folder, 'game')
        identity = pcecd_disc.image_sha256(sheet)
        pack = pcecd_disc.write_pack(sheet, self.folder / 'disc.rrcd')
        exe = self.pcecd_game(pack, identity)
        report = {'rom': {'sha256': identity, 'format': 'cue', 'name': 'game.cue'},
                  'recovery': pcecd_conversion.recovery_record(sheet)}
        target = reader.write(self.game('pcecd', exe, identity, report), self.scratch)
        self.assertEqual((target.name, pcecd_disc.image_sha256(target)), ('game.cue', identity))
        del report['recovery']
        self.assertEqual(self.refused(self.game('pcecd', exe, identity, report)), ['rom_export_old'])

        iso = self.folder / 'disc.iso'
        test_pcecd_disc.write_iso(iso)
        identity = digest(iso.read_bytes())
        exe = self.pcecd_game(iso, identity)
        report = {'rom': {'sha256': identity, 'format': 'iso', 'name': 'disc.iso'}}
        target = reader.write(self.game('pcecd', exe, identity, report), self.scratch)
        self.assertEqual(digest(target.read_bytes()), identity)

    def test_a_cd_i_disc_from_its_pack(self):
        folder = self.folder / 'set'
        folder.mkdir()
        sheet = test_cdi_disc.write_cue(folder, test_cdi_disc.label())
        identity = cdi.read_input(sheet).sha256
        disc = psx_disc.read_cue(sheet)
        try:
            disc_pack.write_for_game([disc], self.folder / 'disc.pack', lambda line: None)
        finally:
            disc.close()
        program = self.folder / 'program'
        program.write_bytes(pe_with_resources({101: authored(4096)}))
        exe = self.folder / 'cdi.exe'
        disc_pack.attach(program, self.folder / 'disc.pack', exe)
        game = self.game('cdi', exe, identity, {'rom': {'name': 'Authored.chd'}})
        target = reader.write(game, self.scratch)
        self.assertEqual((target.name, cdi.read_input(target).sha256), ('Authored.cue', identity))

    def test_a_saturn_disc_from_its_pack(self):
        for number, layout in enumerate(('split', 'single')):
            with self.subTest(layout):
                path = test_saturn_disc.write_disc(self.folder, layout, test_saturn_disc.header(), layout)
                identity = saturn.read_input(path).sha256
                disc = saturn_disc.open_disc(path)
                try:
                    disc_pack.write([disc], self.folder / 'saturn.pack')
                finally:
                    disc.close()
                program = self.folder / 'program'
                program.write_bytes(pe_with_resources({101: authored(4096)}))
                exe = self.folder / f'saturn-{number}.exe'
                disc_pack.attach(program, self.folder / 'saturn.pack', exe)
                game = self.game('saturn', exe, identity, {'rom': {'name': 'Authored.chd'}})
                self.assertTrue(reader.available(game))
                scratch = self.scratch / str(number)
                scratch.mkdir()
                target = reader.write(game, scratch)
                self.assertEqual((target.name, saturn.read_input(target).sha256), ('Authored.cue', identity))

    def test_an_amiga_cd32_disc_from_its_pack(self):
        """A raw dump with its CD audio, and a dump of 2,048-byte sectors: the same digest comes back."""
        case = test_amiga_cd32_disc.DiscCase()
        case.folder = self.folder
        for number, path in enumerate((case.cue('raw', False), case.iso('plain'))):
            with self.subTest(path.name):
                identity = amiga_cd32.read_input(path).sha256
                disc = amiga_cd32_disc.open_disc(path)
                try:
                    disc_pack.write_for_game([disc], self.folder / 'disc.pack', lambda line: None)
                finally:
                    disc.close()
                program = self.folder / 'program'
                program.write_bytes(pe_with_resources({101: authored(4096)}))
                exe = self.folder / f'cd32-{number}.exe'
                disc_pack.attach(program, self.folder / 'disc.pack', exe)
                game = self.game('cd32', exe, identity, {'rom': {'name': 'Authored.chd'}})
                self.assertTrue(reader.available(game))
                scratch = self.scratch / str(number)
                scratch.mkdir()
                target = reader.write(game, scratch)
                self.assertEqual((target.name, amiga_cd32.read_input(target).sha256), ('Authored.cue', identity))

    def mega_cd_disc(self):
        """A data track, then CD audio with a pregap the dump leaves out and one it keeps."""
        folder = self.folder / 'mega'
        folder.mkdir()
        data = [test_megacd.raw_sector(test_megacd.boot_sector() if n == 0 else bytes([n]) * 2048, n) for n in range(40)]
        (folder / 'd (Track 1).bin').write_bytes(b''.join(data))
        (folder / 'd (Track 2).bin').write_bytes(authored(30 * 2352, 2))
        (folder / 'd (Track 3).bin').write_bytes(authored(50 * 2352, 3))
        sheet = folder / 'd.cue'
        sheet.write_text('FILE "d (Track 1).bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n'
                         'FILE "d (Track 2).bin" BINARY\n  TRACK 02 AUDIO\n    PREGAP 00:02:00\n    INDEX 01 00:00:00\n'
                         'FILE "d (Track 3).bin" BINARY\n  TRACK 03 AUDIO\n    INDEX 00 00:00:00\n    INDEX 01 00:00:20\n', 'utf-8')
        identity = megacd.read_input(sheet).sha256
        disc = psx_disc.read_cue(sheet)
        try:
            disc_pack.write([disc], self.folder / 'mega.pack')
        finally:
            disc.close()
        program = self.folder / 'program'
        program.write_bytes(pe_with_resources({101: authored(4096)}))
        exe = self.folder / 'mega.exe'
        disc_pack.attach(program, self.folder / 'mega.pack', exe)
        return self.game('megacd', exe, identity, {'rom': {'name': 'Authored.chd'}})

    def test_a_mega_cd_disc_with_its_audio_tracks_and_pregaps(self):
        game = self.mega_cd_disc()
        self.assertTrue(reader.available(game))
        target = reader.write(game, self.scratch)
        self.assertEqual((target.name, megacd.read_input(target).sha256), ('Authored.cue', game.identity))
        self.assertEqual(sorted(path.suffix for path in self.scratch.iterdir()), ['.bin', '.bin', '.bin', '.cue'])

    def test_blocks_only_a_game_decodes_go_through_the_game_s_reader(self):
        game = self.mega_cd_disc()
        pack = disc_pack.find(game.executable)
        encoded = SimpleNamespace(discs=pack.discs, blocks=((disc_pack.FLAC, 1, 0), (disc_pack.DATA, 1, 0)))

        def unpack(executable, directory, emit=print):
            for number, name in enumerate(('d (Track 1).bin', 'd (Track 2).bin', 'd (Track 3).bin'), 1):
                (directory / f'{number}.bin').write_bytes((self.folder / 'mega' / name).read_bytes())
        with patch.object(disc_pack, 'find', return_value=encoded), patch.object(disc_unpack, 'unpack', unpack):
            self.assertTrue(reader.available(game))                  # CD audio is no reason to ask for the folder
            target = reader.write(game, self.scratch)
        self.assertEqual(megacd.read_input(target).sha256, game.identity)

    def test_an_adventure_game_s_files_from_its_pack(self):
        folder = self.folder / 'Authored Adventure'
        (folder / 'sub').mkdir(parents=True)
        (folder / 'GAME.000').write_bytes(authored(5000, 5))
        (folder / 'sub/SOUND.SOU').write_bytes(authored(700, 6))
        identity = digest('\n'.join(sorted(f'{name}\t{path.stat().st_size}' for name, path in scummvm_export.game_files(folder))).encode())
        program = self.folder / 'runtime'
        program.write_bytes(pe_with_resources({101: authored(4096)}))
        exe = self.folder / 'adventure.exe'
        scummvm_export.write_pack(program, folder, exe, 'target=x\n', extra=(('.rr/legal.md', b'legal'),))
        report = {'rom': {'sha256': identity, 'path': str(folder)}, 'recovery': scummvm_export.recovery_record(folder)}
        game = self.game('scummvm', exe, identity, report)
        self.assertTrue(reader.available(game))
        target = reader.write(game, self.scratch)
        self.assertEqual((target.name, scummvm_export.recovery_record(target)), ('Authored Adventure', report['recovery']))
        # A file that is not what the conversion read, of the same size: the names and sizes alone would accept it.
        report['recovery']['files'][0][2] = '0' * 64
        other = self.folder / 'other'
        other.mkdir()
        self.assertIsNone(reader.write(self.game('scummvm', exe, identity, report), other))
        del report['recovery']
        self.assertEqual(self.refused(self.game('scummvm', exe, identity, report)), ['rom_export_old'])

    def test_a_32x_cartridge_is_its_resource(self):
        rom = authored(65536, 4)
        program = self.folder / 's32x.exe'
        program.write_bytes(pe_with_resources({103: rom}))
        target = reader.write(self.game('s32x', program, digest(rom), {'rom': {'name': 'Authored (USA).32x'}}), self.scratch)
        self.assertEqual((target.name, target.read_bytes()), ('Authored (USA).32x', rom))


class FlowTests(unittest.TestCase):
    """The reconversion uses the export only for a game whose ROM was not found, and leaves its report naming the player's file."""

    def test_the_lookup_takes_back_only_the_games_without_a_rom(self):
        from retrorecomp.ui_bridge_games import GamesServices
        named = lambda name: SimpleNamespace(system=name, identity=name, title=name)
        found, missing, unreadable = (named('found'), Path('a.sms')), (named('missing'), None), (named('unreadable'), None)
        with patch.object(reader, 'available', side_effect=lambda game, explain=None: game.system == 'missing'):
            host = SimpleNamespace(lookup_cancel=threading.Event(), log_tr=lambda key, **values: None)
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

    def test_a_disc_whose_report_names_it_in_rom_alone_keeps_its_path(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'conversion-report.json'
            path.write_text(json.dumps({'rom': {'path': r'C:\tmp\rr-rom-1\D.cue', 'name': 'D.cue', 'sha256': 'x'}}), 'utf-8')
            reconvert_run.keep_original_source(path, '', {'path': r'D:\roms\D.chd', 'name': 'D.chd', 'format': 'chd'})
            data = json.loads(path.read_text('utf-8'))
        self.assertEqual((data['source_rom'], data['rom']['path'], data['rom']['name']), (r'D:\roms\D.chd',) * 2 + ('D.chd',))


def scratch_folder(case) -> Path:
    folder = tempfile.TemporaryDirectory()
    case.addCleanup(folder.cleanup)
    return Path(folder.name)


class FailureTests(unittest.TestCase):
    """The ways the take-back failed badly (review of 13 December 2026): each says the right thing and leaves the rest alone."""

    def game(self, system='md', size=32768):
        folder = scratch_folder(self)
        rom = authored(size, 21)
        exe = folder / 'Game.exe'
        exe.write_bytes(pe_with_resources({103: rom}))
        return SimpleNamespace(system=system, executable=str(exe), identity=digest(rom), report='', source='', title='Game')

    def test_a_claim_holds_however_the_scratch_folder_is_spelled(self):
        folder = scratch_folder(self)
        real = folder / 'a long folder name'
        real.mkdir()
        (real / 'rebuilt.zip').write_bytes(b'rebuilt')
        link = folder / 'link'
        if os.name == 'nt':
            _winapi.CreateJunction(str(real), str(link))       # no privilege needed, as a short %TEMP% spelling
        else:
            os.symlink(real, link)
        claim = recovered.Claim(digest(b'rebuilt'), 'the game')
        recovered.claim(link / 'rebuilt.zip', claim)
        self.assertEqual(recovered.claimed((link / 'rebuilt.zip').resolve(), digest(b'rebuilt')), claim)
        recovered.forget(link)
        self.assertIsNone(recovered.claimed(real / 'rebuilt.zip', digest(b'rebuilt')))

    def test_forgetting_while_another_game_claims(self):
        folder = scratch_folder(self)

        class Meanwhile(str):
            def startswith(self, *args):
                recovered._CLAIMS['claimed meanwhile'] = None
                return super().startswith(*args)
        with patch.dict(recovered._CLAIMS, {Meanwhile('another'): None}, clear=True):
            recovered.forget(folder)

    def test_one_game_s_error_leaves_the_others_and_ends_the_lookup(self):
        from retrorecomp.ui_bridge_games import GamesServices
        games = [SimpleNamespace(system='md', identity=name, title=name) for name in ('full', 'fine')]

        def available(game, explain=None):
            if game.title == 'full':
                raise OSError(28, 'No space left on device')
            return True
        said = []
        host = SimpleNamespace(lookup_cancel=threading.Event(),
                               log_tr=lambda key, **values: said.append(f'{key}:{values.get("title", values.get("count"))}'))
        with patch.object(reader, 'available', side_effect=available):
            pairs = GamesServices.take_back_from_exports(host, [(game, None) for game in games])
        self.assertEqual([type(source) for _, source in pairs], [type(None), reader.Embedded])
        self.assertEqual(said, ['rom_export_failed:full', 'rom_export_planned:1'])
        ended = threading.Event()
        host = SimpleNamespace(log=said.append, end_lookup=lambda started, state: ended.set())
        GamesServices.lookup_thread(host, lambda: (_ for _ in ()).throw(OSError('gone')), {})
        self.assertTrue(ended.wait(10))

    def test_no_room_is_said_as_such(self):
        game = self.game()
        full = OSError(errno.ENOSPC, 'No space left on device')
        with patch.object(Path, 'write_bytes', side_effect=full), self.assertRaises(reader.CannotGiveBack) as caught:
            reader.write(game, scratch_folder(self))
        self.assertEqual(caught.exception.key, 'rom_export_room')
        said = []
        with patch.object(reader.shutil, 'disk_usage', return_value=SimpleNamespace(free=0)):
            self.assertFalse(reader.available(game, lambda why: said.append((why.key, why.lasting, why.values['folder']))))
        self.assertEqual(said, [('rom_export_room', False, tempfile.gettempdir())])

    def test_one_take_back_at_a_time(self):
        inside, most, started = [0], [0], threading.Barrier(2)

        def slow(game, report, directory):
            inside[0] += 1
            most[0] = max(most[0], inside[0])
            threading.Event().wait(0.2)
            inside[0] -= 1
        game = SimpleNamespace(system='psx', report='', executable='x')
        folder = scratch_folder(self)

        def take():
            started.wait(10)
            reader.write(game, folder)
        with patch.dict(reader.READERS, {'psx': slow}):
            threads = [threading.Thread(target=take) for _ in range(2)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(30)
        self.assertEqual(most[0], 1)

    def test_the_lookup_copies_no_disc(self):
        folder = scratch_folder(self)
        (folder / 'd.bin').write_bytes(b''.join(raw_sector(n, u) for n, u in enumerate(user_sectors()[0])))
        cue = folder / 'd.cue'
        cue.write_text('FILE "d.bin" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n', encoding='ascii')
        program = folder / 'program'
        program.write_bytes(pe_with_resources({101: authored(4096)}))
        exe = psx_pack.write_embedded(cue, program, folder / 'game.exe')
        game = SimpleNamespace(system='psx', executable=str(exe), identity=psx.read_input(cue).sha256, report='', title='D')
        with patch.object(reader, '_copy', side_effect=AssertionError('copied at the lookup')):
            self.assertTrue(reader.available(game))

    def test_an_export_that_gave_nothing_has_its_folder_asked_next_time(self):
        from retrorecomp.ui_bridge_games import GamesServices
        game = SimpleNamespace(system='md', identity='x', title='Game')
        host = SimpleNamespace(lookup_cancel=threading.Event(), log=lambda text: None, take_back_failed={('md', 'x')})
        with patch.object(reader, 'available', return_value=True):
            self.assertEqual(GamesServices.take_back_from_exports(host, [(game, None)]), [(game, None)])

    def test_on_linux_the_private_packer_is_a_folder(self):
        folder = scratch_folder(self)
        private = folder / 'upx-private'
        private.mkdir()
        (private / 'upx').write_bytes(b'tool')
        exe = folder / 'Game'
        exe.write_bytes(b'UPX! program')
        with patch.object(reader, 'os', SimpleNamespace(name='posix')), \
                patch.object(reader.packing, '_linux_tool', return_value=(private / 'upx', private)), \
                patch.object(reader.packing, 'upx_timeout', return_value=10), \
                patch.object(reader.subprocess, 'run', return_value=SimpleNamespace(returncode=1)):
            self.assertEqual(reader._unpack(exe, folder), b'UPX! program')
        self.assertFalse(private.exists())

    def test_a_conversion_that_fails_late_keeps_the_player_s_source(self):
        folder = scratch_folder(self)
        report = folder / 'datas/reports/key/conversion-report.json'
        report.parent.mkdir(parents=True)
        report.write_text(json.dumps({'rom': {'name': 'Game.md', 'path': r'D:\roms\Game.md', 'sha256': 'x'}}), 'utf-8')
        before = report.read_bytes()
        game = SimpleNamespace(system='md', identity='x', title='Game', source=r'D:\roms\Game.md', report=str(report),
                               executable=str(folder / 'Game.exe'))

        def take(game, directory):
            (Path(directory) / 'Game.md').write_bytes(b'taken')
            return Path(directory) / 'Game.md'

        def fails_at_publication(games_at_once, index, item, total, profile, output, reports, target, *rest):
            scratch = str(item.path)
            (reports / 'conversion-report.json').write_text(
                json.dumps({'source_rom': scratch, 'rom': {'name': 'Game.md', 'path': scratch, 'sha256': 'x'}}), 'utf-8')
            raise OSError('the executable is read-only')
        window = SimpleNamespace(cancel=threading.Event(), messages=queue.Queue(), tr=lambda key, **values: key, tr_en=lambda key, **values: key,
                                 compiled_inventory=SimpleNamespace(remember=lambda g: None, save=lambda: None),
                                 shared_rom_keys=lambda entries, options: [], prepare_shared_paths=lambda keys, enabled: {},
                                 share_source=lambda *args: None)
        side = reconvert_run.ReconvertSide(window, None)
        item = lambda source, system, identity='': SimpleNamespace(path=source, system=system, sha256=identity, error=None,
                                                                    key='key', title='', cover=None, standard_override=None)
        with patch.object(reader, 'write', side_effect=take), patch.object(reconvert_run, 'identify', side_effect=item), \
                patch.object(batch, '_convert_in_budget', side_effect=fails_at_publication), \
                patch('retrorecomp.game_details.Cards.override', return_value=None):
            for _, _, work in side.tasks([(game, reader.Embedded())], {}, 1, {}, False):
                work()
        # Since 1.15.7 a failed reconversion from the export puts the game's report back as it was (reconvert_run.Untouched).
        self.assertEqual(report.read_bytes(), before, side.errors)
        self.assertEqual(json.loads(before)['rom']['path'], r'D:\roms\Game.md')


if __name__ == '__main__':
    unittest.main()
