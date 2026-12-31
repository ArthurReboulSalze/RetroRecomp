"""The Sega Saturn BIOS: read in place, checked by its SHA-256, refused with the name of the BIOS that works.

No BIOS byte is in this repository: a supported image is stood in for by a synthetic file whose hash the test adds to the table.
"""
from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from retrorecomp import i18n, saturn_bios


class SaturnBiosTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix='saturn-bios-'))
        self.addCleanup(lambda: [p.unlink() for p in self.folder.iterdir()] and None or self.folder.rmdir())

    def write(self, name: str, data: bytes) -> Path:
        path = self.folder / name
        path.write_bytes(data)
        return path

    def test_the_refusal_is_the_translated_sentence_word_for_word(self):
        self.assertEqual(i18n.STRINGS['saturn_bios_needed'][0], saturn_bios.NEEDED)
        self.assertIn('saturn_bios_needed', i18n.LOG_SENTENCES)
        self.assertIn('MPR-17933', saturn_bios.NEEDED)

    def test_an_unknown_bios_is_refused_with_the_bios_that_works(self):
        path = self.write('other.bin', bytes(saturn_bios.BIOS_BYTES))
        self.assertIsNone(saturn_bios.identify(path))
        with self.assertRaises(saturn_bios.SaturnBiosError) as caught:
            saturn_bios.find(path)
        self.assertIn(saturn_bios.NEEDED, str(caught.exception))

    def test_a_file_of_another_size_is_not_read_as_a_bios(self):
        self.assertIsNone(saturn_bios.identify(self.write('small.bin', bytes(1024))))

    def test_a_supported_bios_is_found_in_a_folder(self):
        data = bytes(range(256)) * (saturn_bios.BIOS_BYTES // 256)
        digest = hashlib.sha256(data).hexdigest()
        self.write('a-not-bios.txt', b'notes')
        path = self.write('mpr-17933.bin', data)
        with mock.patch.dict(saturn_bios.SUPPORTED, {digest: 'stand-in'}):
            self.assertEqual(saturn_bios.find(self.folder), (path, 'stand-in', digest))
            self.assertEqual(saturn_bios.bios_identity(path), digest)

    def test_the_identity_never_holds_the_path(self):
        first = self.write('one.bin', bytes(saturn_bios.BIOS_BYTES))
        second = self.write('two.bin', bytes(saturn_bios.BIOS_BYTES))
        self.assertEqual(saturn_bios.bios_identity(first), saturn_bios.bios_identity(second))
        self.assertEqual(saturn_bios.bios_identity(None), '')

    def test_the_supported_table_is_mpr_17933_and_the_two_japanese_bios(self):
        self.assertEqual(set(saturn_bios.SUPPORTED), {saturn_bios.MPR_17933, saturn_bios.JAPAN_100, saturn_bios.JAPAN_101})
        self.assertEqual(set(saturn_bios.ZONES), set(saturn_bios.SUPPORTED))
        self.assertEqual(i18n.STRINGS['saturn_bios_japan'][0], saturn_bios.JAPAN)
        self.assertIn('saturn_bios_japan', i18n.LOG_SENTENCES)

    def test_a_folder_gives_the_bios_of_the_disc_zone(self):
        america, japan = bytes(range(256)) * 2048, bytes(range(255, -1, -1)) * 2048
        stand_ins = {hashlib.sha256(data).hexdigest(): data for data in (america, japan)}
        first, second = stand_ins
        paths = {digest: self.write(name, data) for (digest, data), name in zip(stand_ins.items(), ('a.bin', 'b.bin'))}
        self.enterContext(mock.patch.dict(saturn_bios.SUPPORTED, {first: 'stand-in U', second: 'stand-in J'}))
        self.enterContext(mock.patch.dict(saturn_bios.ZONES, {first: 'U', second: 'J'}))
        self.assertEqual(saturn_bios.find(self.folder, 'J')[2], second)
        self.assertEqual(saturn_bios.find(self.folder, 'U')[2], first)
        self.assertEqual(saturn_bios.find(self.folder, 'JTU')[2], first)    # both zones: North America first, its direct boot
        self.assertEqual(saturn_bios.find(paths[second])[2], second)          # no disc given: any supported BIOS
        with self.assertRaises(saturn_bios.SaturnBiosError) as caught:
            saturn_bios.find(paths[first], 'J')
        self.assertIn(saturn_bios.JAPAN, str(caught.exception))


class BothZonesTests(unittest.TestCase):
    """A BIOS of each zone, and both Japanese ones: found together, as a folder, and each disc gets its own (until 1.20.0 the BIOS folder gave none)."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        images = {name: bytes([number]) * saturn_bios.BIOS_BYTES for number, name in enumerate(('us', 'jp101', 'jp100'), 1)}
        self.digests = {name: hashlib.sha256(data).hexdigest() for name, data in images.items()}
        supported = dict(zip(self.digests.values(), saturn_bios.SUPPORTED.values()))        # the table's own order and names
        zones = dict(zip(self.digests.values(), saturn_bios.ZONES.values()))
        for name, value in (('SUPPORTED', supported), ('ZONES', zones)):
            patcher = mock.patch.object(saturn_bios, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        for name, data in images.items():
            (self.root / f'{name}.bin').write_bytes(data)

    def test_the_bios_folder_gives_the_folder_that_holds_them(self):
        from retrorecomp import bios_tree, firmware_search
        self.assertEqual(bios_tree.lookup(['saturn_bios'], self.root), {'saturn_bios': str(self.root)})
        (self.root / 'us.bin').unlink()                                                     # two of one zone, the newer first
        self.assertEqual(bios_tree.lookup(['saturn_bios'], self.root), {'saturn_bios': str(self.root)})
        hit = firmware_search.search(self.root).hits['saturn_bios'][0]
        self.assertEqual(hit.roles, ('Japan, BIOS 1.01', 'Japan, BIOS 1.00'))

    def test_a_folder_is_named_for_each_disc_as_its_conversion_takes_it(self):
        """Through the queue's own row (batch.identify_all) of an authored disc of each area: a row has a path, not the disc's header."""
        from retrorecomp import batch
        from retrorecomp.systems.sega_saturn import SEGA_SATURN
        from tests.test_saturn_disc import header, write_disc
        discs = tempfile.TemporaryDirectory()
        self.addCleanup(discs.cleanup)

        def identity(row, bios):
            settings = {'saturn_bios': str(bios)}
            SEGA_SATURN.request_identity(row, {'saturn_bios': str(bios)}, settings)
            return settings
        for area, name in (('U', 'us'), ('J', 'jp101'), ('JU', 'us')):
            row, = batch.identify_all(write_disc(Path(discs.name), f'disc-{area}', header(area=area)))
            self.assertEqual(identity(row, self.root), {'machine_identity': self.digests[name]}, area)
            self.assertEqual(saturn_bios.find(self.root, area)[2], self.digests[name])
            self.assertEqual(identity(row, self.root / f'{name}.bin'), {'machine_identity': self.digests[name]}, 'the file alone and the folder: one identity')

    def test_a_disc_goes_from_the_queue_to_its_converter(self):
        from retrorecomp import batch
        from retrorecomp.systems.sega_saturn import SegaSaturnProfile
        from tests.test_saturn_disc import header, write_disc
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        disc = write_disc(Path(folder.name), 'disc', header())
        reached = []

        def convert(profile, path, **options):
            reached.append(options.get('saturn_bios'))
            raise batch.ConversionError('the converter was reached')
        with mock.patch.object(SegaSaturnProfile, 'convert', convert), mock.patch.object(batch, '_prepare_shared', lambda *_, **__: None):
            batch.convert_batch(batch.identify_all(disc), output=Path(folder.name) / 'out', emit=lambda _: None,
                                use_cover=False, saturn_bios=str(self.root))
        self.assertEqual(reached, [str(self.root)])

    def test_options_say_each_zone_and_offer_a_folder(self):
        from retrorecomp import firmware_held, options_service

        def words(key, **values):
            return i18n.tr(key, 'en', **values)
        self.assertEqual(firmware_held.held('saturn_bios', str(self.root), words), 'Japan: 1.01\nUSA: 1.01')
        self.assertEqual(firmware_held.held('saturn_bios', str(self.root / 'jp100.bin'), words), 'Japan: 1.00\nUSA: missing')
        self.assertEqual(firmware_held.held('saturn_bios', '', words), 'Japan: missing\nUSA: missing')
        self.assertTrue(options_service.firmware_row('saturn_bios')['folder'])


if __name__ == '__main__':
    unittest.main()
