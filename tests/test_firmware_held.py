"""What a firmware field holds, said in the Options page, and the images of several folders gathered in one (no real BIOS: authored
bytes whose digests are put in the machines' tables for the test)."""
import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from retrorecomp import firmware_held, firmware_search as fs, firmware_store, megacd_bios, psx_bios
from retrorecomp.i18n import tr


def words(key, **values):
    return tr(key, 'en', **values)


def sha1(blob):
    return hashlib.sha1(blob).hexdigest()


class Zones(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.images = {name: bytes([number]) * megacd_bios.BIOS_BYTES for number, name in enumerate(('us', 'eu', 'jp_old', 'jp_new'), 1)}
        known = tuple(megacd_bios.KnownBios(sha1(self.images[name]), version, name[:2], 'gate')
                      for name, version in (('us', '2.00w'), ('eu', '1.00'), ('jp_old', '1.00p'), ('jp_new', '2.11')))
        for target, value in (('KNOWN', known), ('BY_SHA1', {bios.sha1: bios for bios in known})):
            patcher = patch.object(megacd_bios, target, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def put(self, name, folder=''):
        path = self.root / folder / f'{name}.bin'
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(self.images[name])
        return path

    def test_each_zone_says_its_bios_or_that_it_has_none(self):
        self.put('us')
        self.put('eu')
        self.assertEqual(firmware_held.held('megacd_bios', str(self.root), words), 'Japan: missing\nUSA: 2.00w\nEurope: 1.00')
        self.put('jp_new')
        self.assertIn('Japan: 2.11', firmware_held.held('megacd_bios', str(self.root), words))

    def test_a_japanese_bios_the_discs_refuse_says_so(self):
        with patch.object(megacd_bios, 'first_model', lambda bios: bios.known.version == '1.00p'):
            line = firmware_held.held('megacd_bios', str(self.put('jp_old')), words)
        self.assertEqual(line, 'Japan: 1.00p, needs 2.00 or later\nUSA: missing\nEurope: missing')

    def test_no_path_a_gone_path_and_a_foreign_file(self):
        self.assertEqual(firmware_held.held('megacd_bios', '', words), 'Japan: missing\nUSA: missing\nEurope: missing')
        self.assertEqual(firmware_held.held('psx_bios', '', words), 'Japan: OpenBIOS\nUSA: OpenBIOS\nEurope: OpenBIOS')
        self.assertEqual(firmware_held.held('gba_bios', '', words), '')
        self.assertEqual(firmware_held.held('gba_bios', str(self.root / 'gone.bin'), words), words('firmware_held_gone'))
        other = self.root / 'other.bin'
        other.write_bytes(b'?' * megacd_bios.BIOS_BYTES)
        self.assertEqual(firmware_held.held('megacd_bios', str(other), words), words('firmware_held_none'))
        self.assertEqual(firmware_held.held('gba_bios', str(other), words), words('firmware_held_none'))
        self.assertEqual(firmware_held.held('x68_ipl', str(other), words), '')       # only the conversion can judge it

    def test_a_folder_per_zone_is_gathered_and_a_complete_folder_is_not(self):
        store = self.root / 'store'
        self.put('us', 'search/usa')
        self.put('eu', 'search/europe')
        self.put('jp_new', 'search/japan')
        with patch.object(firmware_store, 'store_directory', lambda directory=None: store):
            result = fs.search(self.root / 'search')
            best = result.hits['megacd_bios'][0]
            self.assertEqual((best.path, len(best.files)), (store / 'megacd_bios', 3))
            lines, _ = fs.review(result, {})
            line = next(line for line in lines if line.option == 'megacd_bios')
            self.assertTrue(line.ticked and not line.ambiguous)
            gather = {}
            values = fs.to_apply(lines, {'megacd_bios': True}, {}, gather)
            values, failed = firmware_store.gather_into(values, gather)
            self.assertEqual((values, failed), ({'megacd_bios': str(store / 'megacd_bios')}, []))
            self.assertNotIn('missing', firmware_held.held('megacd_bios', values['megacd_bios'], words))
            for name, folder in (('us', 'japan'), ('eu', 'japan')):
                self.put(name, 'search/' + folder)
            self.assertEqual(fs.search(self.root / 'search').hits['megacd_bios'][0].path, self.root / 'search/japan')

    def test_the_bios_the_discs_take_is_fetched_beside_one_they_refuse(self):
        with patch.object(megacd_bios, 'first_model', lambda bios: bios.known.version == '1.00p'):
            for name, folder in (('us', ''), ('eu', ''), ('jp_old', ''), ('jp_new', 'aiwa')):
                self.put(name, 'search/' + folder)
            self.assertEqual(len(fs.search(self.root / 'search').hits['megacd_bios'][0].files), 4)

    def test_images_that_cannot_be_gathered_leave_the_option_as_it_was(self):
        values, failed = firmware_store.gather_into({'psx_bios': 'x', 'gba_bios': 'y'}, {'psx_bios': (self.root / 'gone.bin',)}, self.root / 'store')
        self.assertEqual((values, [option for option, _ in failed]), ({'gba_bios': 'y'}, ['psx_bios']))

    def test_the_playstation_regions_are_those_of_its_table(self):
        self.assertEqual({bios.region for bios in psx_bios.KNOWN}, {'ntsc-j', 'ntsc-u', 'pal'})


if __name__ == '__main__':
    unittest.main()
