"""A scan reads each file once (retrorecomp/one_reading.py; Arthur: a scan must not be long). Authored files only."""
import contextlib
from collections import Counter
from dataclasses import asdict
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
import zipfile

from retrorecomp import amiga, batch, one_reading, queue_import, report_folders
from tests.test_amiga_disk import adf, boot_disk
from tests.test_amiga_hdf import Volume
from tests.test_amiga_lha import level1
from tests.test_amiga_profile import install
from tests.test_amiga_whdload import hunk_file, slave_code

_OPENED = Counter()
_WATCHED = []


def _hook(event, arguments):
    if _WATCHED and event == 'open' and isinstance(arguments[0], (str, os.PathLike)):
        path = os.path.normcase(os.fspath(arguments[0]))
        if path.startswith(_WATCHED[0]) and os.path.basename(path) != 'patch.json':
            _OPENED[os.path.basename(path)] += 1


def files(folder: Path) -> dict[str, bytes]:
    """The shapes a scan meets: {name: bytes}, written below `folder`."""
    whole = install('Game/Game.Slave')
    disk = Volume('Superfrog')
    disk.add('game.slave', hunk_file(slave_code(kick=None, name=b'Superfrog')))
    disk.add('data/level1', bytes(range(256)) * 9)
    found = {'One.lha': whole, 'Named_v1.0_AGA_0001.lha': install('GameAGA/GameAGA.Slave', name=b'A Game AGA'), 'amiga1200/Placed.lha': whole + b'\0',
             'Two.lha': install('Pack/First.Slave', 'Pack/Second.Slave', data=(('Pack/data/Disk.1', b'\x01' * 64),)),
             'Unreadable.lha': b''.join(level1(name, b'not a slave') for name in ('Pack/A.Slave', 'Pack/B.Slave')) + b'\0',
             'Nothing.lha': level1('readme', b'text') + b'\0', 'Cut.lha': whole[:-40], 'Short.lha': whole[:30], 'Text.lha': b'no archive at all', 'Empty.lha': b'',
             'Disk.hdf': disk.image(), 'Other.hdf': b'RDSK' + bytes(4096), 'Broken.hdf': disk.image()[:-3000],
             'Alone.adf': boot_disk(), 'Quiet.adf': adf(), 'Half (Disk 1 of 2).adf': boot_disk(), 'Cut.adf': boot_disk()[:-512]}
    for name, data in found.items():
        path = folder / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(data)
    for name, members in (('Set.zip', {'Set (Disk 1 of 2).adf': boot_disk(), 'Set (Disk 2 of 2).adf': adf()}), ('Else.zip', {'game.xyz': b'x' * 100})):
        with zipfile.ZipFile(folder / name, 'w', zipfile.ZIP_DEFLATED) as bundle:
            for member, data in members.items():
                bundle.writestr(member, data)
        found[name] = (folder / name).read_bytes()
    return found


class OneReadingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.addaudithook(_hook)             # it stays for the process, and looks at nothing outside `scan`

    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix='rr-one-reading-')
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        available = patch('retrorecomp.amiga.converter_available', return_value=True)
        available.start()
        self.addCleanup(available.stop)

    def scan(self, path: Path, mode='auto') -> list[dict]:
        _OPENED.clear()
        _WATCHED[:] = [os.path.normcase(str(self.root))]
        try:
            prepared = queue_import.prepare_path(path, mode, self.root / 'none', queue_import.readable_title, {}, report_folders.Listing())
        finally:
            _WATCHED.clear()
        return [{**{key: str(value) for key, value in asdict(row['item']).items()}, 'status': row['status']} for row in queue_import.prepared_rows(prepared)]

    def test_the_rows_are_those_of_a_scan_that_reads_again_at_each_question(self):
        for name in files(self.root):
            for mode in ('auto', 'amiga', 'a1200', 'snes'):
                with self.subTest(name=name, mode=mode):
                    once = self.scan(self.root / name, mode)
                    self.assertIsNone(getattr(one_reading._HELD, 'answers', None))         # nothing is kept after the file
                    with patch('retrorecomp.queue_import.one_file', contextlib.nullcontext), patch('retrorecomp.one_reading.one_file', contextlib.nullcontext):
                        self.assertEqual(once, self.scan(self.root / name, mode))

    def test_an_install_is_opened_once(self):
        files(self.root)
        for name in ('One.lha', 'Named_v1.0_AGA_0001.lha', 'amiga1200/Placed.lha', 'Two.lha', 'Disk.hdf', 'Alone.adf'):
            with self.subTest(name):
                rows = self.scan(self.root / name)
                self.assertEqual({row['status'] for row in rows}, {'waiting'})
                self.assertEqual(sum(_OPENED.values()), 1, _OPENED)
        with patch('retrorecomp.queue_import.one_file', contextlib.nullcontext), patch('retrorecomp.one_reading.one_file', contextlib.nullcontext):
            self.scan(self.root / 'One.lha')
        self.assertGreater(sum(_OPENED.values()), 3)                # the count sees what it must

    def test_two_editions_told_apart_by_their_slave_are_not_opened_again(self):
        from retrorecomp import editions
        for name in ('Game One.lha', 'Game Two.lha'):
            (self.root / name).write_bytes(install('Game/Game.Slave', data=(('Game/data/Disk.1', name.encode()),)))
        items = [batch.identify_all(self.root / name)[0] for name in ('Game One.lha', 'Game Two.lha')]
        _OPENED.clear()
        _WATCHED[:] = [os.path.normcase(str(self.root))]
        try:
            self.assertEqual({editions.machine_parts(item)[1] for item in items}, {'OCS'})
        finally:
            _WATCHED.clear()
        self.assertEqual(sum(_OPENED.values()), 0)

    def test_a_file_that_changed_is_read_again_at_the_next_scan(self):
        path = self.root / 'Game.lha'
        found = []
        for data in (install('Game/Game.Slave'), install('Game/Game.Slave', name=b'Another Game')):
            path.write_bytes(data)
            os.utime(path, (1_700_000_000,) * 2)                    # the same date: nothing of the first scan may serve the second
            found.append((self.scan(path)[0]['sha256'], amiga.read_input(path).title))
        self.assertEqual([title for _, title in found], ['Synthetic Game', 'Another Game'])
        self.assertEqual(len({identity for identity, _ in found}), 2)

    def test_a_conversion_reads_what_it_converts(self):
        path = self.root / 'Game.lha'
        path.write_bytes(install('Game/Game.Slave'))
        first = amiga.read_input(path)
        path.write_bytes(install('Game/Game.Slave', name=b'Another Game'))
        self.assertNotEqual(first.sha256, amiga.read_input(path).sha256)

    def test_one_file_a_thread_and_an_error_is_not_an_answer(self):
        asked = []

        def fails():
            asked.append(1)
            raise ValueError('damaged')

        with one_reading.one_file():
            with one_reading.one_file():                            # a scope inside another is the same one
                self.assertEqual(one_reading.once('a', 'q', lambda: 1), 1)
            self.assertEqual(one_reading.once('a', 'q', lambda: 2), 1)
            self.assertEqual((one_reading.once('a', 'other', lambda: 3), one_reading.once('b', 'q', lambda: 4)), (3, 4))
            elsewhere = []
            thread = threading.Thread(target=lambda: elsewhere.append(one_reading.once('a', 'q', lambda: 5)))
            thread.start()
            thread.join()
            self.assertEqual(elsewhere, [5])
            for _ in range(2):
                self.assertRaises(ValueError, one_reading.once, 'c', 'q', fails)
        self.assertEqual((len(asked), one_reading.once('a', 'q', lambda: 6)), (2, 6))
        with self.assertRaises(KeyError), one_reading.one_file():
            raise KeyError
        self.assertEqual(one_reading.once('a', 'q', lambda: 7), 7)

    def test_the_command_line_reads_once_too(self):
        path = self.root / 'Game.lha'
        path.write_bytes(install('Game/Game.Slave'))
        _OPENED.clear()
        _WATCHED[:] = [os.path.normcase(str(self.root))]
        try:
            (item,) = batch.identify_all(path)
        finally:
            _WATCHED.clear()
        self.assertEqual((item.system, sum(_OPENED.values())), ('amiga', 1))


if __name__ == '__main__':
    unittest.main()
