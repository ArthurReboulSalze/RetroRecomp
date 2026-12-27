"""An install given as a hard-disk image (.hdf) is named in the queue and in its executable's name by the same rule as its .lha
(editions.py, amiga_edition.py): the machine's label, then the part of the file name that differs, version letters last.
On synthetic files written by the test (no game, no ROM)."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from retrorecomp.amiga_edition import edition_parts
from retrorecomp.batch import BatchItem, _variant_titles
from tests.test_amiga_media import volume
from tests.test_amiga_lha import level1
from tests.test_amiga_whdload import hunk_file, slave_code

AGA = 0x1002 | 1 << 5            # WHDLF_ReqAGA


def archive():
    return level1('Superfrog/game.slave', hunk_file(slave_code())) + level1('Superfrog/data/Disk.1', b'\x01' * 64) + b'\x00'


class HdfEditionTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def write(self, name, blob):
        path = self.folder / name
        path.write_bytes(blob)
        return path

    def test_the_same_game_as_lha_and_as_hdf_is_told_apart_by_its_kind(self):
        items = [BatchItem(self.write('Superfrog_v1.0.lha', archive()), 'Superfrog', 'amiga', 'a' * 64),
                 BatchItem(self.write('Superfrog_v1.0.hdf', volume()), 'Superfrog', 'amiga', 'b' * 64)]
        self.assertEqual(_variant_titles(items), {0: 'Superfrog (LHA)', 1: 'Superfrog (HDF)'})

    def test_the_slave_of_an_hdf_gives_its_chipset(self):
        self.assertEqual(edition_parts(self.write('Game.hdf', volume(slave=hunk_file(slave_code(flags=AGA)))))[1], 'AGA')
        self.assertEqual(edition_parts(self.write('Other.hdf', volume()))[1], 'OCS')


if __name__ == '__main__':
    unittest.main()
