"""IPF images of Amiga disks, written by the test itself in the two encodings (no game, no ROM): what the converter reads and refuses, whose
the queue says they are, and the tracks the machine makes of them (native/amiga_machine/amiga_ipf.h, an authored C++ harness)."""
import struct
import subprocess
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path

from retrorecomp import amiga_floppy
from retrorecomp.amiga_disk import DiskError, disk_set, read_disk
from retrorecomp.amiga_ipf import IpfError, is_amiga, unpack
from tests.test_amiga_disk import boot_disk

ROOT = Path(__file__).resolve().parents[1]

SYNC = b'\x44\x89\x44\x89'
START = 100                   # the byte after the index where block 0 starts


def record(kind, body=b''):
    head = struct.pack('>4sI', kind, 12 + len(body))
    return head + struct.pack('>I', zlib.crc32(head + bytes(4) + body)) + body


def halves(data):
    """The odd bits of a field, then its even bits, as AmigaDOS writes them."""
    odd = even = 0
    for bit in range(len(data) * 8 - 1, -1, -2):
        value = int.from_bytes(data, 'big')
        odd, even = odd << 1 | value >> bit & 1, even << 1 | value >> (bit - 1) & 1
    size = len(data) // 2
    return odd.to_bytes(size, 'big') + even.to_bytes(size, 'big')


def xor(data):
    value = 0
    for (word,) in struct.iter_unpack('>H', data):
        value ^= word
    return struct.pack('>HH', 0, value)


_HALVES = {}


def sector(track, number, data):
    if data not in _HALVES:
        _HALVES[data] = halves(data)
    head = halves(bytes((0xFF, track, number, 11 - number))) + bytes(16)
    return head + xor(head) + xor(_HALVES[data]) + _HALVES[data]


def element(kind, data, bits=False):
    size = len(data) * 8 if bits else len(data)
    return bytes((0x40 | kind,)) + struct.pack('>H', size) + data


def block(body, bits=False, sync=SYNC):
    return element(2, bytes(2), bits) + element(1, sync, bits) + element(2, body, bits) + b'\0'


def content(track, number):
    return bytes((track, number, track ^ number, 0x90)) * 128


def cells(one, bits=False):
    """The cells of a block: a sync's as they stand, two for each bit of the rest."""
    at = total = 0
    while one[at]:
        kind, width = one[at] & 31, one[at] >> 5
        size = int.from_bytes(one[at + 1:at + 1 + width], 'big')
        at += 1 + width + (0 if kind == 5 else size // 8 if bits else size)          # weak bits have a length and no bytes
        size = size if bits else 8 * size
        total += size if kind in (1, 4) else 2 * size
    return total


def amigados(track, bits=False, content=content):
    return [block(sector(track, number, content(track, number)), bits) for number in (5, 6, 7, 8, 9, 10, 0, 1, 2, 3, 4)]


def ipf(change=None, platforms=(1, 0, 0, 0), spare=(80, 81), bits=False, only=range(80), content=content):
    """A disk of AmigaDOS tracks and unformatted spare cylinders. `change[(cylinder, head)]` is (blocks, density, flags)."""
    change = change or {}
    info = struct.pack('>21I', 1, 2 if bits else 1, 1, 1, 1, 0, 0, 83, 0, 1, 0, 0, *platforms, 0, 0, 0, 0, 0)
    images, datas, key = [], [], 0
    for cylinder in (*only, *spare):
        for head in (0, 1):
            key += 1
            if (cylinder, head) in change:
                blocks, density, flags = change[(cylinder, head)]
            elif cylinder in spare:
                blocks, density, flags = [], 1, 0
            else:
                blocks, density, flags = amigados(2 * cylinder + head, bits, content), 2, 0
            table, at = b'', 32 * len(blocks)
            for one in blocks:
                table += struct.pack('>8I', cells(one, bits), 0, 1088, 0, 1, 4 if bits else 0, 0, at)
                at += len(one)
            extra = table + b''.join(blocks)
            images.append(record(b'IMGE', struct.pack('>17I', cylinder, head, density, 1, 12500, START, 0, 0, 0, sum(cells(one, bits) for one in blocks), len(blocks), 0, flags, key, 0, 0, 0)))
            datas.append(record(b'DATA', struct.pack('>4I', len(extra), len(extra) * 8, zlib.crc32(extra), key)) + extra)
    return record(b'CAPS') + record(b'INFO', info) + b''.join(images) + b''.join(datas)


IMAGE = b''.join(content(track, number) for track in range(160) for number in range(11))


class IpfTests(unittest.TestCase):
    def refused(self, blob, *reasons):
        with self.assertRaises(IpfError) as caught:
            unpack(blob)
        for reason in reasons:
            self.assertIn(reason, str(caught.exception))

    def test_a_disk_of_amigados_tracks_is_its_sectors(self):
        self.assertEqual(unpack(ipf()), (IMAGE, ()))

    def test_the_newer_encoding_counts_in_bits(self):
        self.assertEqual(unpack(ipf(bits=True)), (IMAGE, ()))

    def test_an_unformatted_track_is_zeros_and_is_reported(self):
        image, unformatted = unpack(ipf({(79, 1): ([], 1, 0)}))
        self.assertEqual(unformatted, ((79, 1),))
        self.assertEqual(image, IMAGE[:-11 * 512] + bytes(11 * 512))

    def test_a_disk_with_more_cylinders(self):
        image, _ = unpack(ipf({(80, 0): (amigados(160), 2, 0), (80, 1): (amigados(161), 2, 0)}))
        self.assertEqual(len(image), 81 * 22 * 512)
        self.assertEqual(image[:len(IMAGE)], IMAGE)

    def test_the_usual_copylock_is_played_and_the_other_protections_refuse_the_disk_by_their_name(self):
        image, unformatted = unpack(ipf({(0, 1): (amigados(1), 3, 0)}))
        self.assertEqual((len(image), unformatted), (len(IMAGE), ()))
        self.refused(ipf({(0, 1): (amigados(1)[:10], 3, 0)}), 'Copylock', 'cylinder 0 side 1')       # its timing is by its 11 sectors
        self.refused(ipf({(0, 1): (amigados(1), 6, 0)}), 'Speedlock')
        self.refused(ipf({(0, 1): (amigados(1), 8, 0)}), 'Adam Brierley')
        self.refused(ipf({(5, 0): (amigados(10), 2, 1)}), 'weak bits', 'cylinder 5 side 0')
        weak = element(2, bytes(2)) + element(1, SYNC) + b'\x25\x08\0'
        self.refused(ipf({(5, 0): ([weak], 2, 0)}), 'weak bits', 'cylinder 5 side 0')

    def test_a_track_in_the_games_own_format_has_no_sectors_and_is_taken(self):
        own = block(bytes(range(256)) * 24)
        image, unformatted = unpack(ipf({(2, 0): ([own], 2, 0)}))
        size = 11 * 512
        self.assertEqual((image[4 * size:5 * size], unformatted), (bytes(size), ()))
        self.assertEqual((image[:4 * size], image[5 * size:]), (IMAGE[:4 * size], IMAGE[5 * size:]))

    def test_a_sector_that_is_almost_amigados_is_not_taken(self):
        good = amigados(4)
        bad = bytearray(good[3])
        bad[-20] ^= 0x10                                      # the data no longer matches its checksum: sector 8
        for name, blocks, lost in (('checksum', good[:3] + [bytes(bad)] + good[4:], {8}), ('ten sectors', good[:10], {4}),
                                   ('another track', amigados(6), set(range(11))), ('one sync', [block(sector(4, 5, bytes(512)), sync=SYNC[:2])] + good[1:], {5})):
            with self.subTest(name):
                image, _ = unpack(ipf({(2, 0): (blocks, 2, 0)}))
                for number in range(11):
                    at = (4 * 11 + number) * 512
                    self.assertEqual(image[at:at + 512], bytes(512) if number in lost else IMAGE[at:at + 512], number)

    def test_a_damaged_file_is_refused(self):
        blob = ipf()
        for at in (30, 200, len(blob) - 300):
            changed = bytearray(blob)
            changed[at] ^= 1
            self.refused(bytes(changed), 'IPF image')
        self.refused(blob[:-5], 'cut short')
        self.refused(b'CAPS', 'cut short')
        self.refused(record(b'CAPS'), 'does not say')

    def test_another_machine_s_disk_is_refused(self):
        self.refused(ipf(platforms=(2, 0, 0, 0)), 'another machine')
        self.assertEqual(unpack(ipf(platforms=(2, 1, 0, 0)))[0], IMAGE)       # a disk for both

    def test_the_header_says_whose_disk_it_is(self):
        self.assertTrue(is_amiga(ipf()[:96]))
        for platforms in ((2, 0, 0, 0), (1, 2, 0, 0), (0, 0, 0, 0), (4, 0, 0, 0)):          # the ST's, or nobody's we can name
            self.assertFalse(is_amiga(ipf(platforms=platforms)[:96]), platforms)
        self.assertFalse(is_amiga(ipf()[:60]))
        self.assertFalse(is_amiga(b'no IPF' * 20))

    def test_an_ipf_is_a_disk_whose_media_is_the_file(self):
        blob = ipf({(79, 0): ([], 1, 0)})
        disk = read_disk(blob, 'Game (Disk 1).ipf')
        self.assertEqual((disk.format, disk.cylinders, disk.density, disk.media), ('ipf', 80, 'DD', blob))
        plain = read_disk(disk.image, 'Game.adf')
        self.assertNotEqual(disk.sha256, plain.sha256)                    # its tracks say more than its sectors: another game
        self.assertEqual(len({one.sha256 for one in disk_set([('A1.ipf', blob), ('A2.adf', disk.image)]).disks}), 2)
        with self.assertRaisesRegex(DiskError, r'Game\.ipf: .*Speedlock'):
            read_disk(ipf({(0, 1): (amigados(1), 6, 0)}), 'Game.ipf')


def bootable():
    """An IPF a Kickstart would start: the boot sectors of the other tests' disk on the first track."""
    boot = boot_disk()
    return ipf(content=lambda track, number: boot[(track * 11 + number) * 512:][:512] if track == 0 else content(track, number))


class QueueTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='rr-amiga-ipf-')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def write(self, name, data):
        path = self.root / name
        path.write_bytes(data)
        return path

    def row(self, path, chosen=None):
        from retrorecomp.batch import identify
        found = identify(path, chosen)
        return found.system, found.refusal, found.error

    def test_an_amiga_ipf_is_an_amiga_row_alone_in_a_zip_and_in_a_playlist(self):
        one = bootable()
        alone = self.write('Game.ipf', one)
        game = amiga_floppy.read_floppy(alone)
        self.assertEqual((game.metadata()['format'], game.disk.media), ('floppy-ipf', one))
        archive, playlist = self.root / 'Zipped.zip', self.root / 'Listed.m3u'
        with zipfile.ZipFile(archive, 'w') as bundle:
            bundle.writestr('Game (Disk 1 of 2).ipf', one)
            bundle.writestr('Game (Disk 2 of 2).ipf', ipf())
        self.write('Two.ipf', ipf())
        playlist.write_text('Game.ipf\nTwo.ipf\n', encoding='utf-8')
        for path in (alone, archive, playlist):
            self.assertEqual(self.row(path), ('amiga', '', ''), path.name)
        self.assertEqual(amiga_floppy.read_floppy(archive).sha256, amiga_floppy.read_floppy(playlist).sha256)
        self.assertEqual(self.row(self.write('G (AGA).ipf', one)), ('a1200', '', ''))

    def test_a_protection_that_is_not_played_is_said_in_the_row(self):
        system, refusal, error = self.row(self.write('Game.ipf', ipf({(0, 1): (amigados(1), 6, 0)})))
        self.assertEqual((system, refusal), ('amiga', 'ipf_amiga'))
        self.assertIn('Speedlock', error)
        from retrorecomp import i18n
        for language in ('fr', 'de', 'es', 'it', 'ja', 'ru', 'zh'):
            shown = i18n.log_text(error, language)
            self.assertIn(i18n.tr('amiga_disk_ipf', language, log='').strip(' .'), shown)
            self.assertIn('Speedlock', shown)

    def test_the_same_disk_given_twice_is_refused_even_when_its_tracks_are_the_games_own(self):
        own = ipf({(cylinder, head): ([block(bytes([cylinder]) * 6000)], 2, 0) for cylinder in range(80) for head in (0, 1) if (cylinder, head) != (79, 1)})
        self.assertEqual(disk_set([('A1.ipf', bootable()), ('A2.ipf', own)]).disks[1].media, own)
        with self.assertRaisesRegex(DiskError, 'twice'):
            disk_set([('A1.ipf', bootable()), ('A2.ipf', own), ('A3.ipf', own)])

    def test_disks_numbered_without_brackets_are_one_game(self):
        from retrorecomp.rom_sources import disk_sets
        files = [self.write('Gods_Disc1.ipf', bootable()), self.write('Gods_Disc2.ipf', ipf())]
        self.assertEqual(len(disk_sets(files, self.root / 'sets').paths), 1)

    def test_the_atari_sts_files_stay_its_own(self):
        st = self.write('St.ipf', ipf(platforms=(2, 0, 0, 0)))
        self.assertEqual(self.row(st)[0], 'atarist')
        self.assertFalse(amiga_floppy.is_floppy(st))
        with zipfile.ZipFile(self.root / 'St.zip', 'w') as bundle:
            bundle.write(st, st.name)
        self.assertIsNone(amiga_floppy.zip_members(self.root / 'St.zip'))
        for listed in ('St.ipf', 'Absent.ipf'):
            self.assertIsNone(amiga_floppy.playlist(self.write('L.m3u', listed.encode())), listed)

    def test_only_the_amigas_numbered_ipfs_become_one_entry(self):
        from retrorecomp.rom_sources import disk_sets
        for machine, platforms, entries in (('amiga', (1, 0, 0, 0), 1), ('st', (2, 0, 0, 0), 2)):
            folder = self.root / machine
            folder.mkdir()
            files = [folder / f'G (Disk {n} of 2).ipf' for n in (1, 2)]
            for file in files:
                file.write_bytes(ipf(platforms=platforms))
            self.assertEqual(len(disk_sets(files, self.root / 'sets').paths), entries, machine)

    def test_the_machine_reads_the_file_itself(self):
        path = self.write('Game.ipf', bootable())
        taken = amiga_floppy.extract(amiga_floppy.read_floppy(path), self.root / 'install', False)
        self.assertEqual([image.name for image in taken['disks']], ['disk1.ipf'])
        self.assertEqual(taken['disks'][0].read_bytes(), path.read_bytes())


HARNESS = r'''// Authored harness for native/amiga_machine/amiga_ipf.h.
#include <cstdio>
#include <fstream>
#include <iterator>
#include "amiga_disksave.h"
#include "amiga_ipf.h"
int main(int, char **argv) {
    std::ifstream in(argv[1], std::ios::binary);
    const std::vector<uint8_t> file((std::istreambuf_iterator<char>(in)), {});
    std::map<uint32_t, rr_amiga_ipf::Track> tracks;
    if (!rr_amiga_ipf::Reader().read(file.data(), file.size(), tracks)) { std::printf("refused"); return 0; }
    std::ofstream image(argv[2], std::ios::binary);
    size_t zones = 0;
    for (const auto &[number, track] : tracks) {
        std::vector<uint8_t> sectors;
        zones += track.zones.size();
        if (rr_amiga_disksave::sectors_of(track.cells, number, sectors)) image.write((const char *)sectors.data(), (std::streamsize)sectors.size());
    }
    std::printf("%zu tracks, %zu zones", tracks.size(), zones);
    // A file cut anywhere is read without a step past its end.
    for (size_t size = 0; size < file.size(); size += 9973) {
        const std::vector<uint8_t> cut(file.begin(), file.begin() + (std::ptrdiff_t)size);
        std::map<uint32_t, rr_amiga_ipf::Track> none;
        rr_amiga_ipf::Reader().read(cut.data(), cut.size(), none);
    }
    return 0;
}
'''


class NativeTests(unittest.TestCase):
    """The tracks amiga_ipf.h lays out hold the sectors amiga_ipf.py reads."""

    def test_the_tracks_of_the_machine_hold_the_same_sectors(self):
        from retrorecomp.core import toolchain
        from retrorecomp.platforms import build_executable, cmake_target_args
        with tempfile.TemporaryDirectory(prefix='rr-amiga-ipf-') as folder:
            project = Path(folder)
            (project / 'check.cpp').write_text(HARNESS, encoding='utf-8')
            (project / 'CMakeLists.txt').write_text('cmake_minimum_required(VERSION 3.20)\nproject(IpfChecks LANGUAGES CXX)\nset(CMAKE_CXX_STANDARD 20)\n'
                                                    f'add_executable(ipf-checks check.cpp)\ntarget_include_directories(ipf-checks PRIVATE "{(ROOT / "native/amiga_machine").as_posix()}")\n',
                                                    encoding='utf-8')
            cmake, generator = toolchain()
            for command in ([str(cmake), '-S', str(project), '-B', str(project / 'build'), '-G', generator, *cmake_target_args()],
                            [str(cmake), '--build', str(project / 'build'), '--config', 'Release']):
                built = subprocess.run(command, capture_output=True, text=True)
                self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            tool, image = build_executable(project / 'build', 'ipf-checks'), project / 'image'

            def run(blob):
                (project / 'disk.ipf').write_bytes(blob)
                return subprocess.run([str(tool), str(project / 'disk.ipf'), str(image)], check=True, capture_output=True, text=True).stdout
            for bits in (False, True):
                self.assertEqual(run(ipf(bits=bits)), '160 tracks, 0 zones')
                self.assertEqual(image.read_bytes(), IMAGE)
            self.assertEqual(run(ipf({(0, 1): (amigados(1), 3, 0), (3, 0): ([], 1, 0)})), '159 tracks, 2 zones')     # a Copylock's two sectors
            self.assertEqual(run(ipf({(0, 1): (amigados(1), 6, 0)})), 'refused')


if __name__ == '__main__':
    unittest.main()
