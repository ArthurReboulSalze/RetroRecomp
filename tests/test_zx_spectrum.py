"""The ZX Spectrum (docs/ZX_SPECTRUM.md): the snapshot reader, the ROM pin, identification, the report skeleton, the machine
image and core, the routes and the quick states' envelope. No ROM and no game: every snapshot here is built by the test from authored bytes, and no ROM file is read."""
import hashlib
import json
import shutil
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path

from retrorecomp import zxs_roms, zxs_snapshot, zxs_tape, zxs_tzx
from retrorecomp.report_schema import read_report
from retrorecomp.systems import (ALL_PROFILES, ConsoleMismatchError, get_profile,
                                 profile_for_path)
from retrorecomp.zxs_conversion import write_skeleton_report

PAGE = 0x4000


def _fill(seed: int) -> bytes:
    """16 KiB of authored filler, different per seed, with runs that the .z80 compression shortens."""
    return bytes(((index * 7 + seed) & 0xFF) if index % 64 else 0 for index in range(PAGE))


def _compress(block: bytes) -> bytes:
    """The .z80 compression, written here independently of the reader: runs of five or more (and any run of EDh of two
    or more) become ED ED nn bb; a single EDh is never followed by the next byte inside a run."""
    out, at = bytearray(), 0
    while at < len(block):
        byte, run = block[at], 1
        while at + run < len(block) and block[at + run] == byte and run < 255:
            run += 1
        if run >= 5 or (byte == 0xED and run >= 2):
            out += bytes((0xED, 0xED, run, byte))
            at += run
        elif byte == 0xED:
            out.append(0xED)
            at += 1
            if at < len(block):                      # the byte after a single EDh is written alone
                out.append(block[at])
                at += 1
        else:
            out.append(byte)
            at += 1
    return bytes(out)


def _header_v1(pc=0x8000, compressed=False, border=2, im=1, joystick=1) -> bytearray:
    header = bytearray(30)
    header[0], header[1] = 0x12, 0x34                # A, F
    header[2:4] = (0x5678).to_bytes(2, 'little')     # BC
    header[6:8] = pc.to_bytes(2, 'little')
    header[8:10] = (0xFF00).to_bytes(2, 'little')    # SP
    header[10], header[11] = 0x3F, 0x55              # I, R
    header[12] = 1 | border << 1 | (0x20 if compressed else 0)
    header[27] = header[28] = 1
    header[29] = im | joystick << 6
    return header


def z80_v1(banks: dict, compressed=False) -> bytes:
    ram = banks[5] + banks[2] + banks[0]
    body = (_compress(ram) + b'\x00\xED\xED\x00') if compressed else ram
    return bytes(_header_v1(compressed=compressed)) + body


def z80_v23(pages: dict, mode: int, version=3, modified=False, port=0x10, compress=True) -> bytes:
    header = _header_v1(pc=0)
    extra = 23 if version == 2 else 54
    header += bytearray(2 + extra)
    header[30:32] = extra.to_bytes(2, 'little')
    header[32:34] = (0x6000).to_bytes(2, 'little')
    header[34], header[35] = mode, port
    header[37] = 0x80 if modified else 0
    header[38] = 7
    header[39:55] = bytes(range(16))
    if version == 3:
        header[55:57] = (17000).to_bytes(2, 'little')
        header[57] = 3
    body = bytearray()
    for page, block in pages.items():
        if compress:
            packed = _compress(block)
            body += len(packed).to_bytes(2, 'little') + bytes((page,)) + packed
        else:
            body += b'\xFF\xFF' + bytes((page,)) + block
    return bytes(header + body)


def sna48(banks: dict, pc=0x7123) -> bytes:
    header = bytearray(27)
    header[0] = 0x3F
    header[19] = 4                                    # IFF2
    header[21:23] = (0x1234).to_bytes(2, 'little')
    sp = 0xFF00
    header[23:25] = sp.to_bytes(2, 'little')
    header[25], header[26] = 1, 3
    c000 = bytearray(banks[0])
    c000[sp - 0xC000:sp - 0xC000 + 2] = pc.to_bytes(2, 'little')
    return bytes(header) + banks[5] + banks[2] + bytes(c000)


def sna128(banks: dict, port: int) -> bytes:
    header = bytearray(27)
    header[23:25] = (0x8000).to_bytes(2, 'little')
    header[25] = 1
    paged = port & 7
    tail = (0x6123).to_bytes(2, 'little') + bytes((port, 0))
    rest = b''.join(banks[bank] for bank in range(8) if bank not in (5, 2, paged))
    return bytes(header) + banks[5] + banks[2] + banks[paged] + tail + rest


BANKS = {bank: _fill(bank) for bank in range(8)}


class SnapshotReaderTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())

    def write(self, name: str, data: bytes) -> Path:
        path = self.folder / name
        path.write_bytes(data)
        return path

    def test_the_compression_written_here_is_the_formats(self):
        for seed in range(3):
            self.assertEqual(zxs_snapshot._rle(_compress(BANKS[seed]), PAGE, False, 't'), BANKS[seed])
        self.assertEqual(zxs_snapshot._rle(b'\xED\xED\x03\x41\x10', None, False, 't'), b'AAA\x10')

    def test_a_version_1_z80_reads_as_a_48k_compressed_or_not(self):
        for compressed in (False, True):
            snap = zxs_snapshot.read_snapshot(self.write('a.z80', z80_v1(BANKS, compressed)))
            self.assertEqual((snap.format, snap.version, snap.model, snap.hardware), ('z80', 1, '48k', '48K'))
            self.assertEqual({bank: snap.banks[bank] for bank in (5, 2, 0)}, {bank: BANKS[bank] for bank in (5, 2, 0)})
            self.assertEqual((snap.registers['pc'], snap.registers['af'], snap.registers['bc']), (0x8000, 0x1234, 0x5678))
            self.assertEqual((snap.registers['r'], snap.border, snap.joystick, snap.registers['im']), (0xD5, 2, 'kempston', 1))
            self.assertIsNone(snap.port_7ffd)
        # The "SamRom" bit of byte 12 is set on plain 48K version 1 files of real libraries: it is not a SamRam.
        flagged = bytearray(z80_v1(BANKS, True))
        flagged[12] |= 0x10
        self.assertEqual(zxs_snapshot.read_snapshot(self.write('s.z80', bytes(flagged))).model, '48k')

    def test_versions_2_and_3_of_the_48k_16k_and_128k(self):
        pages48 = {8: BANKS[5], 4: BANKS[2], 5: BANKS[0]}
        snap = zxs_snapshot.read_snapshot(self.write('b.z80', z80_v23(pages48, 0, version=2)))
        self.assertEqual((snap.version, snap.model, snap.registers['pc']), (2, '48k', 0x6000))
        self.assertEqual(snap.banks[2], BANKS[2])
        snap = zxs_snapshot.read_snapshot(self.write('c.z80', z80_v23({8: BANKS[5]}, 0, modified=True)))
        self.assertEqual((snap.model, snap.hardware, sorted(snap.banks)), ('16k', '16K', [5]))
        pages128 = {3 + bank: BANKS[bank] for bank in range(8)}
        snap = zxs_snapshot.read_snapshot(self.write('d.z80', z80_v23(pages128, 4, port=0x13)))
        self.assertEqual((snap.version, snap.model, snap.port_7ffd, snap.ay_select), (3, '128k', 0x13, 7))
        self.assertEqual(snap.ay_registers, tuple(range(16)))
        self.assertEqual(snap.banks, BANKS)
        self.assertEqual(snap.tstates, 17727 - 17001)   # just after the interrupt (high counter 3), 17,000 left in the quarter
        snap = zxs_snapshot.read_snapshot(self.write('e.z80', z80_v23(pages128, 3, version=2, compress=False)))
        self.assertEqual((snap.model, snap.hardware), ('128k', '128K'))
        snap = zxs_snapshot.read_snapshot(self.write('f.z80', z80_v23(pages128, 12)))
        self.assertEqual((snap.model, snap.hardware), ('128k', '+2'))

    def test_sna_48k_and_128k(self):
        snap = zxs_snapshot.read_snapshot(self.write('a.sna', sna48(BANKS)))
        self.assertEqual((snap.format, snap.model, snap.registers['pc'], snap.registers['sp']), ('sna', '48k', 0x7123, 0xFF02))
        self.assertEqual((snap.border, snap.registers['iff2'], snap.joystick), (3, 1, None))
        for port in (0x10, 0x15, 0x12):               # bank 0 paged (131,103 bytes); bank 5 and bank 2 paged (147,487)
            data = sna128(BANKS, port)
            self.assertEqual(len(data), 131103 if port & 7 not in (2, 5) else 147487)
            snap = zxs_snapshot.read_snapshot(self.write('b.sna', data))
            self.assertEqual((snap.model, snap.port_7ffd, snap.registers['pc']), ('128k', port, 0x6123))
            self.assertEqual(snap.banks, BANKS)

    def test_a_zip_holding_one_snapshot(self):
        path = self.folder / 'game.zip'
        with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as bundle:
            bundle.writestr('Some Game (1984)(Somebody).z80', z80_v1(BANKS, True))
            bundle.writestr('readme.txt', 'text')
        self.assertTrue(zxs_snapshot.zip_holds_snapshot(path))
        snap = zxs_snapshot.read_snapshot(path)
        self.assertEqual((snap.member, snap.model), ('Some Game (1984)(Somebody).z80', '48k'))
        self.assertEqual(snap.sha256, hashlib.sha256(z80_v1(BANKS, True)).hexdigest())
        two = self.folder / 'two.zip'
        with zipfile.ZipFile(two, 'w') as bundle:
            bundle.writestr('a.z80', b'x')
            bundle.writestr('b.sna', b'y')
        self.assertFalse(zxs_snapshot.zip_holds_snapshot(two))
        with self.assertRaisesRegex(ValueError, 'exactly one'):
            zxs_snapshot.read_snapshot(two)

    def test_what_is_not_modelled_is_refused_with_a_sentence(self):
        pages128 = {3 + bank: BANKS[bank] for bank in range(8)}
        cases = {
            'a +3': (z80_v23(pages128, 7), r'\+3'),
            'a Pentagon': (z80_v23(pages128, 9), 'Pentagon'),
            'SamRam': (z80_v23({8: BANKS[5], 4: BANKS[2], 5: BANKS[0]}, 2), 'SamRam'),
            'a ROM page': (z80_v23({0: BANKS[1], 8: BANKS[5], 4: BANKS[2], 5: BANKS[0]}, 0), 'ROM page'),
            'a missing page': (z80_v23({8: BANKS[5], 4: BANKS[2]}, 0), 'missing'),
            'a short v1': (z80_v1(BANKS)[:-10], '48 KiB'),
            'a bad .sna size': (sna48(BANKS)[:-1], 'size'),
        }
        for name, (data, message) in cases.items():
            with self.subTest(name):
                suffix = '.sna' if name.endswith('size') else '.z80'
                with self.assertRaisesRegex(ValueError, message):
                    zxs_snapshot.read_snapshot(self.write('x' + suffix, data))
        trdos = bytearray(sna128(BANKS, 0x10))
        trdos[zxs_snapshot.SNA48_BYTES + 3] = 1
        with self.assertRaisesRegex(ValueError, 'TR-DOS'):
            zxs_snapshot.read_snapshot(self.write('t.sna', bytes(trdos)))


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())

    def test_the_profile_is_supported_and_listed(self):
        # Supported on the owner's play test of 27 November 2026 (G14): every installation lists it, with its Linux witness.
        profile = get_profile('zxs')
        self.assertEqual((profile.name, profile.status, profile.linux, profile.developer_only),
                         ('ZX Spectrum', 'supported', 'witnessed', False))
        self.assertTrue(profile.available())
        from retrorecomp.systems import PROFILES, convertible_profiles
        self.assertIn(profile, PROFILES)
        self.assertIn(profile, convertible_profiles())
        self.assertIn(profile, ALL_PROFILES)

    def test_a_snapshot_in_a_file_or_a_zip_is_the_spectrums_and_it_steals_nothing(self):
        profile = get_profile('zxs')
        for name, data in (('a.z80', z80_v1(BANKS)), ('b.sna', sna48(BANKS))):
            path = self.folder / name
            path.write_bytes(data)
            self.assertIs(profile_for_path(path), profile)
        bundle = self.folder / 'zx.zip'
        with zipfile.ZipFile(bundle, 'w') as archive:
            archive.writestr('game.z80', z80_v1(BANKS))
        self.assertIs(profile_for_path(bundle), profile)
        # A ZIP of another machine is left to it: a Master System cartridge is not looked at by the Spectrum.
        other = self.folder / 'other.zip'
        with zipfile.ZipFile(other, 'w') as archive:
            archive.writestr('game.sms', b'\x00' * 0x8000)
        self.assertEqual(profile_for_path(other).id, 'sms')

    def test_a_snapshot_chosen_as_another_machine_is_a_mismatch_that_is_said(self):
        profile = get_profile('zxs')
        path = self.folder / 'a.z80'
        path.write_bytes(z80_v1(BANKS))
        self.assertIs(profile_for_path(path), profile)
        with self.assertRaises(ConsoleMismatchError):
            profile_for_path(path, 'msx')
        self.assertEqual(profile.read_rom(path).model, '48k')

    def test_the_skeleton_report_is_read_back_with_the_measures_unclaimed(self):
        path = self.folder / 'a.z80'
        path.write_bytes(z80_v1(BANKS))
        snap = zxs_snapshot.read_snapshot(path)
        target = self.folder / 'conversion-report.json'
        write_skeleton_report(target, snap, [('play', 600, 1000, 10)])
        stored = json.loads(target.read_text(encoding='utf-8'))
        self.assertEqual((stored['system']['id'], stored['status'], stored['latency_ms']), ('zxs', 'supported', None))
        self.assertFalse(stored['hardware_accuracy_validated'])
        self.assertIn('floating bus follows the documented fetch timing', stored['hardware_limits'][0])
        self.assertTrue(get_profile('zxs').z80_machine.contention)      # the ULA's contention (docs/ZX_SPECTRUM.md, section 5)
        report = read_report(target)
        self.assertEqual(report['system']['id'], 'zxs')

    def test_a_damaged_snapshot_is_refused_before_anything_is_built(self):
        from retrorecomp.core import ConversionError
        path = self.folder / 'a.z80'
        path.write_bytes(z80_v1(BANKS)[:-10])
        with self.assertRaisesRegex(ConversionError, '48 KiB'):
            get_profile('zxs').convert(path)


def tap_block(flag, body):
    data = bytes((flag,)) + body
    parity = 0
    for byte in data:
        parity ^= byte
    return len(data + bytes((parity,))).to_bytes(2, 'little') + data + bytes((parity,))


def tap_file():
    """A header block naming « demo » and a data block."""
    header = bytes((0,)) + b'demo      ' + (4).to_bytes(2, 'little') + (10).to_bytes(2, 'little') + (4).to_bytes(2, 'little')
    return tap_block(0, header) + tap_block(0xFF, b'\x01\x02\x03\x04')


class TapeTests(unittest.TestCase):
    """`.tap` tapes (retrorecomp/zxs_tape.py); the load itself runs on the reference machine (tools/zxs_tape_selftest.py)."""
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())

    def write(self, name, data):
        path = self.folder / name
        path.write_bytes(data)
        return path

    def test_a_tape_reads_with_its_blocks_name_and_model(self):
        tape = zxs_tape.read_tape(self.write('Game.tap', tap_file()))
        self.assertEqual((len(tape.blocks), tape.name, tape.model, tape.size), (2, 'demo', '48k', len(tap_file())))
        self.assertEqual(zxs_tape.read_tape(self.write('Game (128K).tap', tap_file())).model, '128k')
        self.assertEqual(zxs_tape.model_of('1280 Levels.tap'), '48k')

    def test_damaged_and_empty_tapes_are_refused_with_a_sentence(self):
        for data, words in ((tap_file()[:-1], 'damaged block'), (b'', 'empty'), (tap_file() + b'\x05', 'block length')):
            with self.assertRaisesRegex(ValueError, words):
                zxs_tape.read_tape(self.write('bad.tap', data))

    def test_a_tape_or_a_zip_of_one_is_the_spectrums(self):
        import zipfile
        profile = get_profile('zxs')
        path = self.write('Game.tap', tap_file())
        archive = self.folder / 'Game.zip'
        with zipfile.ZipFile(archive, 'w') as bundle:
            bundle.writestr('Game.tap', tap_file())
        for source in (path, archive):
            self.assertIs(profile.identify_path(source, source.suffix, None), profile)
            self.assertEqual(profile.read_rom(source).sha256, hashlib.sha256(tap_file()).hexdigest())

    def test_the_loaded_image_reads_back_as_a_snapshot_byte_for_byte(self):
        from retrorecomp import zxs_build
        for model in ('48k', '128k'):
            tape = zxs_tape.read_tape(self.write(f'{model} {model}.tap'.replace('48k 48k', 'plain'), tap_file()))
            self.assertEqual(tape.model, model)
            image = zxs_tape.boot_image(model)
            self.assertEqual(len(image), zxs_build.IMAGE_BYTES)
            snapshot = zxs_tape.snapshot_of(tape, image)
            self.assertEqual((snapshot.sha256, snapshot.format, snapshot.registers['pc'], snapshot.joystick),
                             (tape.sha256, 'tap', 0, None))
            self.assertEqual(zxs_build.zxs_image(snapshot), image)

    def test_the_load_is_typed_with_the_machines_own_keys(self):
        from retrorecomp import zxs_routes
        script = zxs_tape.load_script('48k').splitlines()
        row, bit = zxs_routes.KEYS['J']
        self.assertEqual(script[0], f'150 key {row} {bit} 1')
        self.assertEqual([int(line.split()[0]) for line in script], sorted(int(line.split()[0]) for line in script))
        self.assertEqual(len(zxs_tape.load_script('128k').splitlines()), 2)     # ENTER on « Tape Loader »


def szx_block(name: bytes, body: bytes) -> bytes:
    return name + len(body).to_bytes(4, 'little') + body


def szx(banks: dict, machine=1, joystick=None, keyb=None, creator=b'', extra=b'', compress=True, pages=None) -> bytes:
    """A ZX-State snapshot: F=12h A=34h, BC=5678h, PC=6000h, SP=FF00h, I=3Fh, R=55h, IM 1, both IFF, 1,000 T into the frame."""
    registers = bytearray(37)
    registers[0], registers[1] = 0x12, 0x34
    registers[2:4] = (0x5678).to_bytes(2, 'little')
    registers[8], registers[9] = 0x9A, 0xBC
    registers[20:22] = (0xFF00).to_bytes(2, 'little')
    registers[22:24] = (0x6000).to_bytes(2, 'little')
    registers[24], registers[25], registers[26], registers[27], registers[28] = 0x3F, 0x55, 1, 1, 1
    registers[29:33] = (1000).to_bytes(4, 'little')
    out = b'ZXST' + bytes((1, 4, machine, 0))
    if creator:
        out += szx_block(b'CRTR', b'x' * 32 + bytes(4) + creator)
    out += szx_block(b'Z80R', bytes(registers)) + szx_block(b'SPCR', bytes((5, 0x13, 0, 0)) + bytes(4))
    if joystick is not None:
        out += szx_block(b'JOY\0', bytes(4) + bytes((joystick, 8)))
    if keyb is not None:
        out += szx_block(b'KEYB', bytes(4) + bytes((keyb,)))
    out += szx_block(b'AY\0\0', bytes((0, 7)) + bytes(range(16)))
    for page in pages or (tuple(range(8)) if machine in (2, 3) else (5,) if machine == 0 else (5, 2, 0)):
        memory = zlib.compress(banks[page]) if compress else banks[page]
        out += szx_block(b'RAMP', bytes((compress, 0, page)) + memory)
    return out + extra


class SzxTests(unittest.TestCase):
    """`.szx` snapshots (zxs_snapshot), built here from Spectaculator's ZX-State documentation."""
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())

    def read(self, data: bytes, name='a.szx'):
        path = self.folder / name
        path.write_bytes(data)
        return zxs_snapshot.read_snapshot(path)

    def test_a_48k_reads_with_f_before_a_and_its_memory(self):
        for compressed in (True, False):
            snap = self.read(szx(BANKS, compress=compressed))
            self.assertEqual((snap.format, snap.model, snap.border, snap.port_7ffd, snap.ay_registers, snap.tstates),
                             ('szx', '48k', 5, None, None, 1000))
            self.assertEqual({name: snap.registers[name] for name in ('af', 'af_', 'bc', 'pc', 'sp', 'i', 'r', 'im', 'iff1')},
                             {'af': 0x3412, 'af_': 0xBC9A, 'bc': 0x5678, 'pc': 0x6000, 'sp': 0xFF00, 'i': 0x3F, 'r': 0x55,
                              'im': 1, 'iff1': 1})
            self.assertEqual(snap.banks, {bank: BANKS[bank] for bank in (5, 2, 0)})

    def test_a_128k_a_16k_and_a_plus2_read(self):
        snap = self.read(szx(BANKS, machine=2))
        self.assertEqual((snap.model, snap.port_7ffd, snap.ay_select, snap.ay_registers), ('128k', 0x13, 7, tuple(range(16))))
        self.assertEqual(sorted(snap.banks), list(range(8)))
        self.assertEqual(self.read(szx(BANKS, machine=3)).hardware, '+2')
        self.assertEqual(sorted(self.read(szx(BANKS, machine=0)).banks), [5])

    def test_the_old_libspectrum_wrote_a_before_f(self):
        self.assertEqual(self.read(szx(BANKS, creator=b'libspectrum: 0.5.0')).registers['af'], 0x1234)
        self.assertEqual(self.read(szx(BANKS, creator=b'libspectrum: 1.4.4')).registers['af'], 0x3412)

    def test_the_joystick_is_the_joy_blocks_or_the_keyboard_blocks(self):
        for joystick, keyb, expected in ((0, None, 'kempston'), (2, None, 'cursor'), (3, None, 'sinclair-right'),
                                         (4, None, 'sinclair-left'), (None, 0, 'kempston'), (8, 2, 'cursor'), (8, 8, None),
                                         (None, None, None)):
            self.assertEqual(self.read(szx(BANKS, joystick=joystick, keyb=keyb)).joystick, expected, (joystick, keyb))

    def test_it_reads_in_a_zip(self):
        bundle = self.folder / 'game.zip'
        with zipfile.ZipFile(bundle, 'w') as archive:
            archive.writestr('game.szx', szx(BANKS))
        self.assertTrue(zxs_snapshot.zip_holds_snapshot(bundle))
        self.assertEqual(zxs_snapshot.read_snapshot(bundle).format, 'szx')

    def test_what_is_not_converted_is_refused_with_its_reason(self):
        for data, key in ((szx(BANKS, machine=5), 'zxs_refused_machine'), (szx(BANKS, machine=7), 'zxs_refused_machine'),
                          (szx(BANKS, extra=szx_block(b'ROM\0', bytes(6))), 'zxs_refused_paged'),
                          (szx(BANKS, extra=szx_block(b'IF2R', bytes(4))), 'zxs_refused_paged'),
                          (szx(BANKS, extra=szx_block(b'IF1\0', bytes((5, 0)) + bytes(38))), 'zxs_refused_paged'),
                          (szx(BANKS, pages=(5, 2)), 'zxs_refused_damaged'), (szx(BANKS, pages=(5, 2, 0, 0)), 'zxs_refused_damaged'),
                          (szx(BANKS)[:-5], 'zxs_refused_damaged'), (b'ZXSTxx', 'zxs_refused_damaged'),
                          (b'ZXST' + bytes((1, 4, 1, 0)), 'zxs_refused_damaged')):
            with self.assertRaises(zxs_snapshot.Refused) as caught:
                self.read(data)
            self.assertEqual(caught.exception.refusal, key, caught.exception)


def tzx_file(*blocks: bytes) -> bytes:
    return b'ZXTape!\x1a\x01\x14' + b''.join(blocks)


def tzx_standard(data: bytes) -> bytes:
    return b'\x10' + (500).to_bytes(2, 'little') + len(data).to_bytes(2, 'little') + data


def tzx_turbo(data: bytes, zero=780, one=1560) -> bytes:
    words = b''.join(value.to_bytes(2, 'little') for value in (2168, 667, 735, zero, one, 3223))
    return b'\x11' + words + b'\x08' + (100).to_bytes(2, 'little') + len(data).to_bytes(3, 'little') + data


class TzxTests(unittest.TestCase):
    """`.tzx` tapes (retrorecomp/zxs_tzx.py), built here from the version 1.20 specification."""
    BODIES = (tap_file()[2:21], tap_file()[23:])

    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())

    def read(self, data: bytes, name='Game.tzx'):
        path = self.folder / name
        path.write_bytes(data)
        return zxs_tape.read_tape(path)

    def test_standard_blocks_only_are_the_tap(self):
        tape = self.read(tzx_file(b'\x30\x02hi', tzx_standard(self.BODIES[0]), b'\x20\x00\x00', tzx_standard(self.BODIES[1])))
        self.assertEqual((tape.format, tape.segments, tape.blocks, tape.name), ('tzx', None, self.BODIES, 'demo'))
        self.assertEqual(zxs_tape.tap_bytes(tape.blocks), tap_file())

    def test_custom_timings_tones_pulses_loops_and_levels_are_segments(self):
        loop = b'\x24\x03\x00' + b'\x12' + (2168).to_bytes(2, 'little') + (10).to_bytes(2, 'little') + b'\x25'
        pulses = b'\x13\x02' + (667).to_bytes(2, 'little') + (735).to_bytes(2, 'little')
        level = b'\x2B' + (1).to_bytes(4, 'little') + b'\x01'
        tape = self.read(tzx_file(tzx_turbo(self.BODIES[0]), loop, pulses, level, b'\x2A' + bytes(4)))
        self.assertEqual([segment[0] for segment in tape.segments], ['data', 'tone', 'tone', 'tone', 'pulses', 'level', 'stop'])
        self.assertEqual(tape.segments[0][1], False)                                       # not for the ROM's flash load
        program = zxs_tzx.program(tape.segments)
        self.assertEqual(program[:8], b'ZXTP' + (7).to_bytes(4, 'little'))
        self.assertEqual(self.read(tzx_file(tzx_turbo(self.BODIES[0]), b'\x2A' + bytes(4)), 'Game 128K.tzx').segments[-1][0],
                         'data')                                                          # 2Ah stops a 48K only

    def test_a_turbo_block_of_standard_timing_may_be_flash_loaded(self):
        tape = self.read(tzx_file(tzx_turbo(self.BODIES[0], 855, 1710)))
        self.assertTrue(tape.segments[0][1])

    def test_what_is_not_played_is_refused_with_its_reason(self):
        good = tzx_standard(self.BODIES[0])
        for block, key in ((b'\x15' + bytes(8), 'zxs_refused_recording'), (b'\x19' + bytes(4), 'zxs_refused_recording'),
                           (b'\x18' + bytes(4), 'zxs_refused_recording'), (b'\x23\x01\x00', 'zxs_refused_flow'),
                           (b'\x28' + bytes(2), 'zxs_refused_flow'), (b'\x26' + bytes(2), 'zxs_refused_flow'),
                           (b'\x40' + bytes(4), 'zxs_refused_block'), (b'\x16' + bytes(4), 'zxs_refused_block'),
                           (b'\x77' + bytes(4), 'zxs_refused_block'), (b'\x25', 'zxs_refused_damaged'),
                           (b'\x24\x02\x00', 'zxs_refused_damaged'), (tzx_turbo(self.BODIES[0])[:-3], 'zxs_refused_damaged')):
            with self.assertRaises(zxs_snapshot.Refused) as caught:
                self.read(tzx_file(good, block))
            self.assertEqual(caught.exception.refusal, key, (block[:1], caught.exception))
        with self.assertRaises(zxs_snapshot.Refused):
            self.read(tzx_file(b'\x30\x02hi'))                                           # no data at all
        with self.assertRaises(zxs_snapshot.Refused):
            self.read(b'not a tape at all')

    def test_the_rows_say_why_and_name_the_machine(self):
        from retrorecomp.batch import identify
        from retrorecomp.i18n import STRINGS
        profile = get_profile('zxs')
        files = {'game.trd': bytes(655360), 'game.scl': b'SINCLAIR', 'menu.tzx': tzx_file(b'\x28' + bytes(2)),
                 'plus3.szx': szx(BANKS, machine=5)}
        keys = {'game.trd': 'zxs_refused_disk', 'game.scl': 'zxs_refused_disk', 'menu.tzx': 'zxs_refused_flow',
                'plus3.szx': 'zxs_refused_machine'}
        bundle = self.folder / 'disks.zip'
        with zipfile.ZipFile(bundle, 'w') as archive:
            archive.writestr('one.trd', bytes(16))
        for name, data in files.items():
            (self.folder / name).write_bytes(data)
        for name, key in (*keys.items(), ('disks.zip', 'zxs_refused_disk')):
            item = identify(self.folder / name)
            self.assertEqual((item.system, item.refusal, item.unknown), (profile.id, key, False), name)
            self.assertIn(key, STRINGS)

    def test_a_plus3_disk_is_told_from_the_cpcs(self):
        def dsk(sectors, size=2):
            head = bytearray(b'MV - CPCEMU Disk-File\r\nDisk-Info\r\n'.ljust(0x100, b'\0'))
            track = bytearray(0x100)
            track[:10] = b'Track-Info'
            track[0x15] = len(sectors)
            for i, number in enumerate(sectors):
                track[0x18 + 8 * i:0x20 + 8 * i] = bytes((0, 0, number, size, 0, 0, 0, 0))
            return bytes(head + track)
        self.assertTrue(zxs_snapshot.is_plus3_disk(dsk(range(1, 10))))
        for other in (dsk(range(0xC1, 0xCA)), dsk(range(1, 9)), dsk(range(1, 10), 3), b'', bytes(0x200)):
            self.assertFalse(zxs_snapshot.is_plus3_disk(other))


class RomTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())

    def test_the_pins_are_whole_and_consistent(self):
        self.assertEqual(len(zxs_roms.SOURCE_COMMIT), 40)
        self.assertEqual(set(zxs_roms.FILES), {'48.rom', '128-0.rom', '128-1.rom'})
        for size, digest in zxs_roms.FILES.values():
            self.assertEqual((size, len(digest)), (0x4000, 64))
        self.assertEqual({name for names in zxs_roms.MODEL_FILES.values() for name in names}, set(zxs_roms.FILES))
        options = get_profile('zxs').option_key_names
        self.assertEqual(set(zxs_roms.MODEL_OPTION.values()), options)

    def test_the_identity_is_the_pinned_image_without_an_own_rom_and_refused_with_a_wrong_one(self):
        self.assertEqual(zxs_roms.rom_identity(None, '48k'), zxs_roms.FILES['48.rom'][1])
        self.assertEqual(zxs_roms.rom_identity(None, '128k'), zxs_roms.PAIR_128_SHA256)
        stranger = self.folder / 'not-a-rom.bin'
        stranger.write_bytes(bytes(0x4000))
        # A file the conversion refuses never passes for the pinned image: an export made without it would hide the refusal.
        self.assertEqual(zxs_roms.rom_identity(stranger, '16k'), 'refused')
        with self.assertRaisesRegex(ValueError, '48K ROM'):
            zxs_roms.own_rom(stranger, '48k')
        with self.assertRaisesRegex(ValueError, '128K ROM'):
            zxs_roms.own_rom(stranger, '128k')
        self.assertIsNone(zxs_roms.own_rom('', '48k'))
        self.assertIsNone(zxs_roms.known_digest(bytes(0x4000)))

    def test_the_firmware_search_knows_the_options_and_proposes_no_stranger(self):
        from retrorecomp import firmware_search
        self.assertIn('zxs_rom48', firmware_search.RECOGNISERS)
        self.assertIn('zxs_rom128', firmware_search.RECOGNISERS)
        stranger = self.folder / 'random.rom'
        stranger.write_bytes(_fill(9))
        self.assertEqual(firmware_search._zxs(stranger), [])

    def test_the_licence_page_is_declared_and_names_the_permission(self):
        profile = get_profile('zxs')
        self.assertIn('licenses/zx-spectrum-roms.md', profile.notice_files)
        text = zxs_roms.licence_text()
        self.assertIn('copyright Amstrad', text)
        self.assertIn(zxs_roms.SOURCE_COMMIT, text)


class MachineImageTests(unittest.TestCase):
    """The machine image the C machine loads (retrorecomp/zxs_build.zxs_image, native/zxs_machine/zxs_machine.c)."""

    def test_the_image_carries_the_model_the_ports_the_registers_and_the_banks(self):
        import struct
        from retrorecomp.zxs_build import IMAGE_BYTES, IMAGE_HEADER, zxs_image
        folder = Path(tempfile.mkdtemp())
        path = folder / 'a.z80'
        pages128 = {3 + bank: BANKS[bank] for bank in range(8)}
        path.write_bytes(z80_v23(pages128, 4, port=0x13))
        image = zxs_image(zxs_snapshot.read_snapshot(path))
        self.assertEqual(len(image), IMAGE_BYTES)
        self.assertEqual((image[:4], image[4], image[5], image[8], image[9]), (b'ZXS1', 1, 0, 0x13, 7))
        self.assertEqual(image[10:26], bytes(range(16)))
        self.assertEqual(struct.unpack('<12H', image[32:56])[11], 0x6000)          # PC
        self.assertEqual(struct.unpack('<I', image[56:60])[0], 17727 - 17001)
        for bank in range(8):
            self.assertEqual(image[IMAGE_HEADER + bank * PAGE:IMAGE_HEADER + (bank + 1) * PAGE], BANKS[bank])
        # A 48K .sna does not say where in the frame it was taken: the end of the /INT pulse.
        path = folder / 'b.sna'
        path.write_bytes(sna48(BANKS))
        image = zxs_image(zxs_snapshot.read_snapshot(path))
        self.assertEqual((image[4], struct.unpack('<I', image[56:60])[0]), (0, 32))
        self.assertEqual(image[IMAGE_HEADER + 1 * PAGE:IMAGE_HEADER + 2 * PAGE], bytes(PAGE))  # a bank a 48K never had

    def test_the_machine_core_passes_its_authored_checks(self):
        # tools/zxs_machine_selftest.py: the memory map, the paging, the frame, the ports, the picture, the beeper; skipped
        # without a C compiler.
        import importlib.util
        root = Path(__file__).resolve().parents[1]
        spec = importlib.util.spec_from_file_location('zxs_machine_selftest', root / 'tools/zxs_machine_selftest.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        try:
            module.compiler()
        except SystemExit:
            self.skipTest('no C compiler')
        self.assertEqual(module.main(), 0)


class RouteTests(unittest.TestCase):
    """retrorecomp/zxs_routes.py: what a conversion plays (numbers about inputs, no ROM)."""

    def test_the_start_presses_come_first_and_the_walk_drives_the_snapshots_controls(self):
        from retrorecomp import zxs_routes as routes
        seed = routes.route_seed('ab' * 32, 'play')
        two_space = routes.repeated(2, 'SPACE')
        self.assertEqual(two_space, ((150, 'SPACE'), (390, 'SPACE')))
        cursor = routes.events(1800, seed, two_space, 'cursor')
        self.assertEqual(cursor, routes.events(1800, seed, two_space, 'cursor'))      # deterministic
        presses = [event for event in cursor if event[1] < routes.walk_start(two_space)]
        self.assertEqual(presses, [('key', 150, 7, 0, 1), ('key', 175, 7, 0, 0), ('key', 390, 7, 0, 1), ('key', 415, 7, 0, 0)])
        frames = [event[1] for event in cursor]
        self.assertEqual(frames, sorted(frames))
        self.assertTrue(all(event[1] < 1800 for event in cursor))
        # Cursor keys 5-8 and 0 for pad 1; a Kempston snapshot moves the port, never those keys.
        pad = set(routes.PAD_KEYS['cursor'].values())
        self.assertTrue(any((event[2], event[3]) in pad for event in cursor if event[0] == 'key' and event[1] >= 900))
        kempston = routes.events(1800, seed, two_space, 'kempston')
        self.assertTrue(any(event[0] == 'kempston' for event in kempston))
        directions_only = pad - set(routes.MENU_KEYS)                          # '0' is both fire and a menu key
        self.assertFalse(any(event[0] == 'key' and (event[2], event[3]) in directions_only for event in kempston))
        self.assertTrue(all(0 <= event[2] <= 0x1F for event in kempston if event[0] == 'kempston'))

    def test_the_players_pad_presses_the_routes_keys_one_key_a_direction(self):
        # The pad path of a delivered game (hostkit/adapters/rrhk_zxs.inc): the kit's pad word, where the left stick and the d-pad
        # are the same direction bit, becomes the keys of the interface the snapshot was saved for, or the Kempston port. It must
        # be the table the routes drive (zxs_routes.PAD_KEYS, KEMPSTON_BIT): the games were compared with MAME 0.289 on those
        # keys, and the owner plays on the pad. Each direction is one key and no shift: Arkanoid's paddle is faster towards the
        # ball (the game's code, 27 November 2026, ZX_SPECTRUM.md section 6b), not from a second key pressed on one side.
        import re
        from retrorecomp import zxs_routes as routes
        from retrorecomp.zxs_snapshot import JOYSTICKS
        source = (Path(__file__).resolve().parents[1] / 'native/hostkit/adapters/rrhk_zxs.inc').read_text(encoding='utf-8')
        kinds = re.search(r'enum \{ (Z_PAD_CURSOR, [^}]*) \};', source).group(1).split(', ')
        self.assertEqual(kinds, ['Z_PAD_' + name.upper().replace('-', '_') for name in JOYSTICKS])   # the image's joystick byte
        body = re.search(r'static void z_pad_on_keys\(.*?\n\}', source, re.S).group(0)
        slot = {name: int(index) for name, index in re.findall(r'Z_BIT\(Z_(LEFT|RIGHT|DOWN|UP)\)\) z_press\(held, k\[(\d)\]\)', body)}
        slot['FIRE'] = int(re.search(r'Z_BIT\(Z_FIRE2\)\)\) z_press\(held, k\[(\d)\]\)', body).group(1))
        self.assertEqual(sorted(slot.values()), [0, 1, 2, 3, 4])
        for joystick in ('cursor', 'sinclair-left', 'sinclair-right'):
            row = re.search(r'\[Z_PAD_%s\] = \{([^}]*)\}' % joystick.upper().replace('-', '_'), source).group(1)
            keys = [(int(r), int(b)) for r, b in re.findall(r'Z_KEY\((\d), (\d)\)', row)]
            self.assertEqual(len(set(keys)), 5, joystick)
            self.assertEqual({what: keys[slot[what.upper()]] for what in routes.PAD_KEYS[joystick]}, routes.PAD_KEYS[joystick], joystick)
            self.assertFalse({(0, 0), (7, 1)} & set(keys), joystick)                     # CAPS SHIFT, SYMBOL SHIFT
        bits = {name.lower(): int(value, 16) for name, value in re.findall(r'Z_KEMPSTON_(RIGHT|LEFT|DOWN|UP|FIRE) = 0x([0-9A-F]{2})', source)}
        self.assertEqual(bits, routes.KEMPSTON_BIT)
        kempston = re.search(r'static uint8_t z_kempston\(.*?\n\}', source, re.S).group(0)
        for what in ('RIGHT', 'LEFT', 'DOWN', 'UP'):
            self.assertIn(f'(pad & Z_BIT(Z_{what})) ? Z_KEMPSTON_{what} : 0', kempston)
        self.assertIn('(pad & (Z_BIT(Z_FIRE) | Z_BIT(Z_FIRE2))) ? Z_KEMPSTON_FIRE : 0', kempston)

    def test_the_script_is_the_text_the_headless_programs_read(self):
        from retrorecomp import zxs_routes as routes
        text = routes.script([('kempston', 920, 0x11), ('key', 150, 6, 0, 1), ('key', 156, 6, 0, 0)])
        self.assertEqual(text, '150 key 6 0 1\n156 key 6 0 0\n920 kempston 11\n')

    def test_the_levels_name_their_routes_and_the_variants_leave_a_walk(self):
        from retrorecomp import zxs_routes as routes
        from retrorecomp.scan_levels import LONG_ROUTES
        identity = 'cd' * 32
        self.assertEqual([name for name, _, _ in routes.routes(identity, frames=1800, level='quick')], ['play'])
        standard = routes.routes(identity, frames=1800, level='standard')
        self.assertEqual([name for name, _, _ in standard][:2], ['attract', 'play'])
        self.assertEqual(standard[0][2], '')                                    # the attract route has no input
        self.assertEqual(standard[1][1], routes.PLAY_FRAMES)                    # the play route is never shorter
        self.assertEqual(len(standard), 2 + LONG_ROUTES['standard'])
        self.assertNotEqual(routes.route_seed(identity, 'long-1'), routes.route_seed(identity, 'long-2'))
        variants = routes.candidates(routes.PLAY_FRAMES)
        # Six keys pressed 1 to 4 times (Match Day II starts on the fourth ENTER), five keys then fire (Arkanoid: ENTER, fire).
        self.assertEqual(len(variants), 6 * 4 + 5)
        self.assertIn(routes.repeated(4, 'ENTER'), variants)
        self.assertIn(((150, 'ENTER'), (390, 'FIRE')), variants)
        self.assertTrue(all(routes.walk_start(variant) + 600 <= routes.PLAY_FRAMES for variant in variants))
        # Pad 1's fire as a start: the Kempston bit on a Kempston snapshot, the fire key of the cursor set otherwise.
        fire = routes.events(1800, 1, routes.repeated(1, 'FIRE'), 'kempston')
        self.assertEqual(fire[:2], [('kempston', 150, routes.KEMPSTON_BIT[routes.FIRE]), ('kempston', 175, 0)])
        self.assertEqual(routes.events(1800, 1, routes.repeated(1, 'FIRE'), 'cursor')[:2], [('key', 150, 4, 0, 1), ('key', 175, 4, 0, 0)])
        self.assertEqual(routes.events(1800, 1, routes.repeated(1, '5'), 'cursor')[:2], [('key', 150, 3, 4, 1), ('key', 175, 3, 4, 0)])
        self.assertEqual(min(variants, key=routes.variant_order), routes.repeated(1, 'ENTER'))
        self.assertEqual(routes.variant_name(routes.repeated(3, '0')), '3x0')
        self.assertEqual(routes.variant_name(routes.then_fire('ENTER')), 'ENTER+FIRE')
        with self.assertRaises(ValueError):
            routes.press_input('F1')

    def test_reviewed_start_data_names_real_keys_and_leaves_a_walk(self):
        # retrorecomp/zxs_starts.py: SHA-256 keys, presses in frame order with names the routes know, room for the walk in a play
        # route; route stops are sentences. The data plays like any variant.
        from retrorecomp import zxs_routes as routes, zxs_starts
        for identity, entry in zxs_starts.STARTS.items():
            self.assertRegex(identity, '^[0-9a-f]{64}$')
            presses = entry['presses']
            self.assertEqual([at for at, _ in presses], sorted(at for at, _ in presses))
            self.assertGreaterEqual(presses[0][0], routes.FIRST_PRESS)
            for _, key in presses:
                routes.press_input(key)
            self.assertLessEqual(routes.walk_start(presses) + 600, routes.PLAY_FRAMES)
            self.assertTrue(entry['why'])
            self.assertEqual(zxs_starts.start_for(identity), (tuple(presses), entry['why']))
            events = routes.events(routes.PLAY_FRAMES, 1, tuple(presses), 'kempston')
            self.assertEqual([event[1] for event in events if event[0] == 'key' and event[4] == 1][:len(presses)],
                             [at for at, key in presses if key != 'FIRE'])
        for identity, note in zxs_starts.ROUTE_STOPS.items():
            self.assertRegex(identity, '^[0-9a-f]{64}$')
            self.assertGreater(len(note), 40)
            self.assertIsNone(zxs_starts.start_for(identity))
        self.assertIsNone(zxs_starts.start_for('00' * 32))
        self.assertIsNone(zxs_starts.route_stop('00' * 32))

    def test_the_vector_check_expects_the_documented_contention(self):
        # tools/banked_vector_selftest.py --machine zxs (G10): each vector starts inside the contended window and is expected its
        # T-states plus the documented delay over its bus cycles. An authored vector: NOP at 4000h, then LD A,(HL) with HL in slow memory.
        profile = get_profile('zxs')
        starts = [profile.z80_vector_start(index) for index in range(200)]
        self.assertTrue(all(14335 <= start < 14335 + 7 * 224 for start in starts))
        self.assertEqual(len({(start - 14335) % 224 % 8 for start in starts}), 8)          # every phase of the pattern
        self.assertTrue(any((start - 14335) % 224 >= 128 for start in starts))             # and the idle part of a line

        def case(family, ram, cycles, **registers):
            initial = {**dict(pc=0x4000, sp=0xFF00, a=0, b=0, c=0, d=0, e=0, h=0, l=0, i=0x3F, r=0, ix=0, iy=0), **registers, 'ram': ram}
            return {'family': family, 'initial': initial, 'cycles': [[0, 0, '----']] * cycles}
        nop = case('00', [[0x4000, 0x00]], 4)
        self.assertEqual(profile.z80_vector_delay(nop, 14335), 6)                       # the M1 at 4000h, at the pattern's 6
        self.assertEqual(profile.z80_vector_delay(nop, 14335 + 6), 0)                   # at its 0
        self.assertEqual(profile.z80_vector_delay(nop, 14335 + 130), 0)                 # in the idle part of the line
        load = case('7e', [[0x8000, 0x7E]], 7, pc=0x8000, h=0x40, l=0x00)
        self.assertEqual(profile.z80_vector_delay(load, 14335), 2)                       # only the read at 4000h, at 14339 (the 2)
        self.assertEqual(profile.z80_vector_delay(load, 14335 - 4), 6)                   # the read at 14335

    def test_the_game_project_tracks_what_its_resources_embed(self):
        # The resource compiler does not report the files content.rc includes (Match Day II, 22 November 2026: a reviewed joystick
        # changed the image of a work folder and the build linked the old one, which the packed replay caught): the game's
        # project names them to the build (retrorecomp/resource_rebuild.py, tests/test_resource_rebuild.py builds it).
        from retrorecomp import resource_rebuild, zxs_build
        text = zxs_build.project_cmake(game=True, version='0')
        self.assertIn('\n'.join(resource_rebuild.CMAKE_LINES), text)
        self.assertLess(text.index('add_executable(game'), text.index('rr_embedded_depends(content.rc'))

    def test_a_reviewed_fuller_box_is_byte_31_of_the_image(self):
        # zxs_starts.FULLER_IDLE (by SHA-256, with its reason): the game polls the Fuller port though no Fuller is chosen; the
        # machine gets one, idle (native/zxs_machine: port 7Fh reads FFh). Image byte 31, 0 otherwise.
        from retrorecomp import zxs_build, zxs_starts
        for identity, why in zxs_starts.FULLER_IDLE.items():
            self.assertRegex(identity, '^[0-9a-f]{64}$')
            self.assertGreater(len(why), 40)
            self.assertEqual(zxs_starts.fuller_idle(identity), why)
        self.assertIsNone(zxs_starts.fuller_idle('00' * 32))
        folder = Path(tempfile.mkdtemp())
        try:
            path = folder / 'a.z80'
            path.write_bytes(z80_v1(BANKS, True))
            snapshot = zxs_snapshot.read_snapshot(path)
            self.assertEqual(zxs_build.zxs_image(snapshot)[31], 0)
            self.assertEqual(zxs_build.zxs_image(snapshot, fuller_idle=True)[31], 1)
        finally:
            shutil.rmtree(folder)

    def test_reviewed_joysticks_name_an_interface_the_machine_knows(self):
        # zxs_starts.JOYSTICKS: SHA-256 keys, one of the snapshot format's interfaces, and a reason; the conversion reads the
        # snapshot with it, so the image's joystick byte (zxs_build: the Kempston answers at port 1Fh only when it is 1) follows.
        import dataclasses
        from retrorecomp import zxs_build, zxs_starts
        from retrorecomp.zxs_snapshot import JOYSTICKS
        self.assertTrue(zxs_starts.JOYSTICKS)
        for identity, entry in zxs_starts.JOYSTICKS.items():
            self.assertRegex(identity, '^[0-9a-f]{64}$')
            self.assertIn(entry['joystick'], JOYSTICKS)
            self.assertTrue(entry['why'])
            self.assertEqual(zxs_starts.joystick_for(identity), (entry['joystick'], entry['why']))
        self.assertIsNone(zxs_starts.joystick_for('00' * 32))
        folder = Path(tempfile.mkdtemp())
        path = folder / 'a.z80'
        path.write_bytes(z80_v1(BANKS, True))
        snapshot = zxs_snapshot.read_snapshot(path)
        self.assertEqual(zxs_build.zxs_image(snapshot)[6], JOYSTICKS.index(snapshot.joystick))
        for joystick in JOYSTICKS:
            self.assertEqual(zxs_build.zxs_image(dataclasses.replace(snapshot, joystick=joystick))[6], JOYSTICKS.index(joystick))
        shutil.rmtree(folder)
        source = (Path(__file__).resolve().parents[1] / 'retrorecomp/zxs_conversion.py').read_text(encoding='utf-8')
        self.assertIn('snapshot = dataclasses.replace(snapshot, joystick=reviewed_joystick[0])', source)


class QuickStateTests(unittest.TestCase):
    def test_the_damaged_copies_hit_the_shared_envelopes_fields(self):
        # zxs_conversion.check_states uses the MSX's list of damaged copies: it is right only while the Spectrum's state is the
        # shared envelope (native/state_envelope.h, 88 bytes of header, then the build binding the player checks first).
        root = Path(__file__).resolve().parents[1]
        envelope = (root / 'native/state_envelope.h').read_text(encoding='utf-8')
        self.assertIn('#define RR_STATE_ENVELOPE_HEADER 88u', envelope)
        player = (root / 'native/zxs_machine/zxs_player.c').read_text(encoding='utf-8')
        self.assertIn('RetroStateFile f = {{"RRZXSST\\0"', player)
        self.assertIn('zxs_state_binding, sizeof zxs_state_binding', player)
        # native/state_file.h reads the build binding first in the body, before the machine's own fields.
        state_file = (root / 'native/state_file.h').read_text(encoding='utf-8')
        body = state_file[state_file.index('static void rr_state_file_body'):]
        self.assertLess(body.index('f->binding[i]'), body.index('f->envelope.body(io)'))
        from retrorecomp.zxs_conversion import STATE_SETTLE, check_states  # noqa: F401 - the conversion's own gate
        from retrorecomp.msx_conversion import damaged_states
        state = bytes(range(256)) * 4
        damaged = damaged_states(state)
        self.assertEqual(damaged['binding'][88], state[88] ^ 0x80)
        self.assertTrue(all(copy != state for copy in damaged.values()))


if __name__ == '__main__':
    unittest.main()
