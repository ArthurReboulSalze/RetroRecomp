"""One Amiga floppy whatever its file, and the disks of one game in order, on images written by the test itself (no game, no ROM)."""
import gzip
import hashlib
import struct
import unittest

from retrorecomp import amiga_disk
from retrorecomp.amiga_disk import DiskError, disk_number, disk_set, order_names, read_disk

DD = 901120


def adf(seed=1, cylinders=80, sectors=11):
    """An image where every sector is different and says where it stands."""
    return b''.join(struct.pack('>HHI', seed, 0, n) + bytes((seed + n) & 0xFF for _ in range(504))
                    for n in range(cylinders * 2 * sectors))


def boot_disk():
    """An image whose boot sectors carry the checksum a Kickstart asks for."""
    image = bytearray(adf())
    image[:12] = b'DOS\x00' + bytes(4) + struct.pack('>I', 880)
    total = sum(struct.unpack_from('>256I', image))
    while total >> 32:
        total = (total & 0xFFFFFFFF) + (total >> 32)
    image[4:8] = struct.pack('>I', ~total & 0xFFFFFFFF)
    return bytes(image)


class ReadDiskTests(unittest.TestCase):
    def refused(self, blob, reason, name='game.adf'):
        with self.assertRaises(DiskError) as caught:
            read_disk(blob, name)
        self.assertIn(reason, str(caught.exception))
        self.assertIn(name, str(caught.exception))

    def test_a_plain_image_is_the_disk(self):
        blob = adf()
        disk = read_disk(blob, 'Games/Lotus (Disk 1 of 2).adf')
        self.assertEqual((disk.name, disk.format, disk.image, disk.cylinders, disk.density), ('Lotus (Disk 1 of 2).adf', 'adf', blob, 80, 'DD'))
        self.assertEqual(disk.sha256, hashlib.sha256(blob).hexdigest())
        self.assertEqual(disk.file_sha256, disk.sha256)

    def test_a_compressed_image_is_the_same_disk_from_another_file(self):
        blob = adf()
        packed = gzip.compress(blob, mtime=0)
        disk = read_disk(packed, 'lotus.adz')
        self.assertEqual((disk.format, disk.image), ('adz', blob))
        self.assertEqual(disk.sha256, read_disk(blob, 'lotus.adf').sha256)
        self.assertEqual(disk.file_sha256, hashlib.sha256(packed).hexdigest())

    def test_the_bytes_choose_the_format_never_the_name(self):
        self.assertEqual(read_disk(gzip.compress(adf()), 'lotus.adf').format, 'adz')
        self.assertEqual(read_disk(adf(), 'lotus.adz').format, 'adf')

    def test_the_sizes_a_disk_can_have(self):
        for cylinders, sectors, density in ((81, 11, 'DD'), (82, 11, 'DD'), (84, 11, 'DD'), (80, 22, 'HD')):
            disk = read_disk(bytes(cylinders * 2 * sectors * 512), 'x.adf')
            self.assertEqual((disk.cylinders, disk.density), (cylinders, density))

    def test_an_image_of_another_size_is_refused(self):
        self.refused(adf()[:-512], 'cut short')
        self.refused(adf() + b'\x00', 'not the size')
        self.refused(b'', 'cut short')

    def test_a_damaged_compressed_file_is_refused(self):
        packed = bytearray(gzip.compress(adf(), mtime=0))
        self.refused(bytes(packed[:len(packed) // 2]), 'damaged', 'a.adz')
        packed[-6] ^= 1                                  # the CRC of the content
        self.refused(bytes(packed), 'damaged', 'a.adz')

    def test_a_compressed_file_never_unpacks_past_one_disk(self):
        self.refused(gzip.compress(bytes(8 * 1024 * 1024)), 'more than one disk', 'a.adz')

    def test_a_compressed_file_of_something_else_is_refused(self):
        self.refused(gzip.compress(gzip.compress(adf())), 'another disk format', 'a.adz')

    def test_raw_tracks_are_refused_with_their_name(self):
        self.refused(b'UAE-1ADF' + bytes(DD - 8), 'extended ADF')

    def test_a_disk_a_kickstart_would_start(self):
        self.assertTrue(read_disk(boot_disk(), 'x.adf').bootable)
        self.assertFalse(read_disk(adf(), 'x.adf').bootable)
        changed = bytearray(boot_disk())
        changed[600] ^= 1
        self.assertFalse(read_disk(bytes(changed), 'x.adf').bootable)

    def test_the_line_of_a_report(self):
        line = read_disk(boot_disk(), 'x.adf').metadata()
        self.assertEqual((line['name'], line['format'], line['cylinders'], line['density'], line['bootable']),
                         ('x.adf', 'adf', 80, 'DD', True))


class DiskSetTests(unittest.TestCase):
    def test_the_number_a_name_gives(self):
        for name, number in (('Lotus (1990)(Gremlin)(Disk 2 of 2).adf', 2), ('Agony (Disk 1 of 3)(Program Disk).adf', 1),
                             ('SkidMarks (Disk 2 of 5)(AGA Car Disk 1)[cr GOD].adf', 2), ('Zone Warrior (Europe) (Disk 2).ipf', 2),
                             ('Skidmarks_TrackDisk2.ipf', 2), ('Skidmarks_ProgramDisk.ipf', 0), ('AlienBreed_GameDisk2.ipf', 2),
                             ('SuperStreetFighterIITurbo_5of11.ipf', 5), ('Game (Disk B).adz', 2), ('RobinsonsRequiem_DiskF.ipf', 6),
                             ('Game Disk 10.adf.gz', 10), ('Turrican.adf', None), ('Stellar Crusade (USA) (Scenario Disk).ipf', None)):
            with self.subTest(name=name):
                self.assertEqual(disk_number(name), number)

    def test_the_disks_follow_their_numbers(self):
        names = ['G (Disk 10 of 11).adf', 'G (Disk 9 of 11).adf', 'G (Disk 1 of 11).adf']
        self.assertEqual(order_names(names), [names[2], names[1], names[0]])
        self.assertEqual(order_names(['S (Scenario Disk).ipf', 'S (Game Disk).ipf']), ['S (Game Disk).ipf', 'S (Scenario Disk).ipf'])
        self.assertEqual(order_names(['B_Disk1.ipf', 'B_BootDisk.ipf']), ['B_BootDisk.ipf', 'B_Disk1.ipf'])

    def test_two_disks_of_one_number_are_refused(self):
        with self.assertRaisesRegex(DiskError, 'disk 1'):
            order_names(['G (Disk 1 of 2).adf', 'G (Disk 1 of 2)[a].adf', 'G (Disk 2 of 2).adf'])

    def test_a_game_is_its_sectors_whatever_files_they_came_in(self):
        one, two = adf(1), adf(2)
        plain = disk_set([('G (Disk 2 of 2).adf', two), ('G (Disk 1 of 2).adf', one)])
        self.assertEqual([disk.image for disk in plain.disks], [one, two])
        packed = disk_set([('G (Disk 1 of 2).adz', gzip.compress(one)), ('G (Disk 2 of 2).adz', gzip.compress(two))])
        self.assertEqual(plain.sha256, packed.sha256)
        self.assertNotEqual(disk_set([('x.adf', two), ('y.adf', one)]).sha256, plain.sha256)
        self.assertEqual(disk_set([('x.adz', gzip.compress(one))]).sha256, read_disk(one, 'x.adf').sha256)

    def test_the_same_disk_twice_is_refused(self):
        with self.assertRaisesRegex(DiskError, 'twice'):
            disk_set([('a.adf', adf(1)), ('b.adz', gzip.compress(adf(1)))], ordered=True)

    def test_a_number_that_is_not_there(self):
        for names, missing in ((('G (Disk 1).adf', 'G (Disk 3).adf'), 2), (('G Disk 2.adf', 'G Disk 3.adf'), 1), (('G Disk A.adf', 'G Disk B.adf'), None),
                               (('G_ProgramDisk.adf', 'G_Disk2.adf'), None), (('G_BootDisk.adf', 'G_Disk1.adf'), None), (('G.adf', 'G Disk 3.adf'), None)):
            self.assertEqual(amiga_disk.missing_number(names), missing, names)

    def test_a_given_order_is_kept(self):
        game = disk_set([('G (Disk 2 of 2).adf', adf(2)), ('G (Disk 1 of 2).adf', adf(1))], ordered=True)
        self.assertEqual([disk.name for disk in game.disks], ['G (Disk 2 of 2).adf', 'G (Disk 1 of 2).adf'])

    def test_one_unreadable_disk_refuses_the_game(self):
        with self.assertRaisesRegex(DiskError, 'two.adf'):
            disk_set([('one.adf', adf()), ('two.adf', adf()[:512])])
        with self.assertRaisesRegex(DiskError, 'no disk'):
            disk_set([])
        with self.assertRaisesRegex(DiskError, 'more than one game'):
            disk_set([(f'{n}.adf', b'') for n in range(amiga_disk.MAX_DISKS + 1)])


if __name__ == '__main__':
    unittest.main()
