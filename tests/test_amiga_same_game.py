"""The same Amiga install packed again (another collection, another LHA tool) is found converted in the queue, on synthetic
archives written by the test (authored words, no game, no ROM, no Kickstart)."""
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from retrorecomp import amiga, amiga_same_game  # noqa: F401 (amiga: patched below)
from tests.test_amiga_lha import level1, level2
from tests.test_amiga_media import volume
from tests.test_amiga_whdload import hunk_file, slave_code

SLAVE = hunk_file(slave_code())
DATA = (('data/Disk.1', b'\x01' * 64), ('data/Disk.2', b'\x02' * 32))


def archive(folder='Game', data=DATA, extra=(), slave=SLAVE, writer=level1):
    """An install: the slave in `folder`, its data files, then `extra` members (packaging another collection adds)."""
    members = [(f'{folder}/Game.Slave', slave)] + [(f'{folder}/{name}', content) for name, content in data] + list(extra)
    if writer is level2:
        return b''.join(level2(name.rsplit('/', 1)[-1], content, name.rsplit('/', 1)[0] + '/') for name, content in members) + b'\x00'
    return b''.join(writer(name, content) for name, content in members) + b'\x00'


class ContentKeyTests(unittest.TestCase):
    def test_the_same_game_packed_again_has_the_same_key(self):
        first = archive()
        again = archive('Game Folder', data=tuple(reversed(DATA)), writer=level2,
                        extra=(('Game Folder/ReadMe', b'another collection'), ('Game Folder/igame.iff', b'FORM'),
                               ('Game Folder.info', b'icon'), ('Game Folder/Game.info', b'icon')))
        self.assertNotEqual(hashlib.sha256(first).digest(), hashlib.sha256(again).digest())
        self.assertTrue(amiga_same_game.content_key(first))
        self.assertEqual(amiga_same_game.content_key(first), amiga_same_game.content_key(again))

    def test_another_data_file_or_another_slave_is_another_game(self):
        key = amiga_same_game.content_key(archive())
        self.assertNotEqual(key, amiga_same_game.content_key(archive(data=(DATA[0], ('data/Disk.2', b'\x03' * 32)))))
        self.assertNotEqual(key, amiga_same_game.content_key(archive(data=DATA[:1])))
        self.assertNotEqual(key, amiga_same_game.content_key(archive(data=DATA + (('data/Save', b'x'),))))
        self.assertNotEqual(key, amiga_same_game.content_key(archive(slave=hunk_file(slave_code(kick='kick34005.A500')))))

    def test_a_hard_disk_image_is_read_too_and_matched_with_images_only(self):
        image = volume()
        self.assertTrue(amiga_same_game.content_key(image))
        self.assertEqual(amiga_same_game.content_key(image), amiga_same_game.content_key(volume('Superfrog AV',
                                                                                                files=(('ReadMe', b'x'),))))
        self.assertNotEqual(amiga_same_game.content_key(image), amiga_same_game.content_key(volume(files=(('data/Disk.2', b'y'),))))
        # an image's files carry a CRC-32, an archive's a CRC-16: an .hdf never stands for an .lha already converted
        lha = level1('Superfrog/Superfrog.Slave', SLAVE) + level1('Superfrog/data/Disk.1', b'\x01' * 64) + b'\x00'
        self.assertNotEqual(amiga_same_game.content_key(image), amiga_same_game.content_key(lha))

    def test_an_archive_that_is_no_install_has_no_key(self):
        self.assertEqual(amiga_same_game.content_key(b'not an archive'), '')
        self.assertEqual(amiga_same_game.content_key(level1('Game/data/Disk.1', b'\x01') + b'\x00'), '')


class QueueTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        available = patch('retrorecomp.amiga.converter_available', return_value=True)
        available.start()
        self.addCleanup(available.stop)
        amiga_same_game._store = None           # each test reads the scratch data folder's store afresh
        self.addCleanup(setattr, amiga_same_game, '_store', None)
        self.output = self.folder / 'Export'
        self.machine = self.output / 'Amiga'
        self.first = self.write('first/Game_v1.0_0001.lha', archive())
        self.converted('Game.exe', self.first)

    def write(self, name, blob):
        path = self.folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(blob)
        return path

    def converted(self, executable, source):
        identity = hashlib.sha256(source.read_bytes()).hexdigest()
        reports = self.machine / 'datas' / 'reports' / identity
        reports.mkdir(parents=True)
        (reports / 'conversion-report.json').write_text(json.dumps({
            'executable': executable, 'rom': {'name': source.name, 'path': str(source), 'sha256': identity,
                                              'format': 'whdload-lha', 'slave': 'Game/Game.Slave'}}), encoding='utf-8')
        (self.machine / executable).write_bytes(b'MZ')

    def row(self, path):
        from retrorecomp.batch import identify
        from retrorecomp.queue_import import prepare_item
        from retrorecomp.report_folders import Listing
        return prepare_item(identify(path), None, self.output, listing=Listing())

    def test_the_same_game_from_another_collection_shows_converted(self):
        again = self.write('amigavision/Game.lha', archive('Game AV', extra=(('Game AV/ReadMe', b'collection'),)))
        row = self.row(again)
        self.assertEqual(row['status'], 'created')
        self.assertEqual(row['result']['same_game_as'], 'Game.exe')
        self.assertEqual(Path(row['result']['executable']), (self.machine / 'Game.exe').resolve())

    def test_another_game_waits(self):
        other = self.write('amigavision/Other.lha', archive(data=DATA[:1]))
        self.assertEqual(self.row(other)['status'], 'waiting')

    def test_an_export_whose_archive_is_gone_or_changed_is_not_matched(self):
        again = self.write('amigavision/Game.lha', archive('Game AV'))
        self.first.write_bytes(archive(data=DATA[:1]))
        self.assertEqual(self.row(again)['status'], 'waiting')
        self.first.unlink()
        self.assertEqual(self.row(again)['status'], 'waiting')

    def test_an_export_whose_executable_is_gone_is_not_matched(self):
        again = self.write('amigavision/Game.lha', archive('Game AV'))
        (self.machine / 'Game.exe').unlink()
        self.assertEqual(self.row(again)['status'], 'waiting')

    def test_the_game_own_archive_is_answered_as_before(self):
        row = self.row(self.first)
        self.assertEqual(row['status'], 'created')
        self.assertNotIn('same_game_as', row['result'])

    def test_an_amiga_1200_conversion_is_not_the_amiga_500s(self):
        again = self.write('amiga1200/Game.lha', archive('Game AV'))
        self.assertEqual(self.row(again)['status'], 'waiting')

    def test_keys_are_remembered_and_archives_not_read_again(self):
        again = self.write('amigavision/Game.lha', archive('Game AV'))
        self.assertEqual(self.row(again)['status'], 'created')
        amiga_same_game.save()
        amiga_same_game._store = None
        reads = []
        original = amiga_same_game.content_key
        with patch.object(amiga_same_game, 'content_key', lambda *args: reads.append(args) or original(*args)):
            self.assertEqual(self.row(again)['status'], 'created')
        self.assertEqual(reads, [])


if __name__ == '__main__':
    unittest.main()
