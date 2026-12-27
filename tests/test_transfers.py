"""Every sending and download is told to the window's one bar (retrorecomp/transfers.py)."""
import importlib
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from retrorecomp import transfers


class Told(unittest.TestCase):
    def setUp(self):
        self.told = []
        transfers.listen(lambda *event: self.told.append(event))
        self.addCleanup(transfers.listen, None)
        kept = [(importlib.import_module('retrorecomp.' + module), name) for module, name, _ in transfers.WATCHED]
        for module, name in kept:
            self.addCleanup(setattr, module, name, getattr(module, name))


class TransfersTests(Told):
    def test_a_transfer_says_its_start_and_its_end_however_short(self):
        with transfers.transfer('report'):
            pass
        self.assertEqual(self.told, [('report', '', 0, 0, True), ('report', '', 0, 0, False)])

    def test_those_that_overlap_are_one_line_with_the_total_of_all(self):
        inside, over = threading.Event(), threading.Event()

        def other():
            with transfers.transfer('file', 'b.zip', 300) as one:
                one.moved(150)
                inside.set()
                over.wait(10)
        with transfers.transfer('file', 'a.zip', 100) as one:
            worker = threading.Thread(target=other)
            worker.start()
            self.assertTrue(inside.wait(10))
            one.moved(100)
        self.assertEqual(self.told[-1][2:], (250, 400, True), 'the first is over, its bytes stay in the total')
        over.set()
        worker.join(10)
        self.assertFalse(self.told[-1][4])
        with transfers.transfer('file', 'c.zip', 10):
            pass
        self.assertEqual(self.told[-1][2:], (0, 10, False), 'the next one starts afresh')

    def test_what_a_transfer_calls_is_a_part_of_it(self):
        with transfers.transfer('covers', total=3) as search:
            with transfers.transfer('covers'):
                pass
            search.moved(1)
        self.assertEqual({event[3] for event in self.told}, {3})
        self.assertEqual([event[4] for event in self.told].count(False), 1)

    def test_a_failure_ends_it_and_nobody_listening_costs_nothing(self):
        with self.assertRaises(ValueError):
            with transfers.transfer('sending'):
                raise ValueError('refused')
        self.assertFalse(self.told[-1][4])
        self.told.clear()
        transfers.listen(None)
        with transfers.transfer('sending') as one:
            one.moved(1, 2)
        self.assertEqual(self.told, [])


class FollowedTests(Told):
    def test_git_downloads_are_told_and_its_local_commands_are_not(self):
        commit = 'a' * 40
        for words, brings in ((['git', 'clone', '--no-hardlinks', 'https://github.com/a/b.git', 'b'], True),
                              (['C:/tools/git.exe', '-C', 'b', 'fetch', '--depth', '1', 'origin', commit], True),
                              (['git', 'submodule', 'update', '--init'], True), (['git', '-C', 'b', 'checkout', '--detach', commit], True),
                              (['git', 'clone', '--no-hardlinks', 'C:/deps/b', 'c'], False), (['git', '-C', 'b', 'checkout', '--', 'src'], False),
                              (['git', 'rev-parse', 'HEAD'], False), (['git', 'status', '--porcelain'], False), (['cmake', '--build', 'fetch'], False)):
            self.assertEqual(transfers.of_git(words) is not None, brings, words)

    def test_the_conversions_own_git_and_box_art_go_through_it(self):
        from retrorecomp import artwork, core, cover_sources, game_titles
        with mock.patch.object(core, 'run_process', return_value=subprocess.CompletedProcess([], 0, '')), \
                mock.patch.object(artwork, '_get', return_value=b'{}'), mock.patch.object(cover_sources, '_request', return_value=b''):
            transfers.follow()
            transfers.follow()          # once is enough
            core.run(['git', 'clone', 'https://github.com/a/b.git', 'b'])
            core.run(['cmake', '--version'])
            artwork._public_get('https://thumbnails.libretro.com/a.png', 100, set())
            cover_sources.request('https://api.example.com/a.png', 100)
            cover_sources.request(game_titles.DAT_URL + 'Sega%20-%20Game%20Gear.dat', 100)
        self.assertEqual([event[:2] for event in self.told if event[4]],
                         [('sources', ''), ('covers', ''), ('covers', ''), ('file', 'Sega - Game Gear.dat')])
        self.assertEqual(sum(not event[4] for event in self.told), 4)

    def test_a_pinned_file_tells_its_name_and_its_bytes(self):
        import hashlib
        import io
        from retrorecomp import updater
        data = b'x' * 3000
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(updater, '_open_release_url', lambda *_, **__: io.BytesIO(data)):
            target = Path(folder) / 'cbios.zip.partial'
            digest = hashlib.sha256(data).hexdigest()
            updater.download_pinned('https://example.com/get/cbios.zip', target, 3000, digest, 3000, 'mismatch')
            self.assertEqual(self.told[0], ('file', 'cbios.zip', 0, 3000, True))
            self.assertEqual(self.told[-1], ('file', 'cbios.zip', 3000, 3000, False))
            self.told.clear()
            updater.download_pinned('https://example.com/get/cbios.zip', target, 3000, digest, 3000, 'mismatch', progress=lambda _: None)
            self.assertEqual(self.told, [], "the converter's own update has its line")


if __name__ == '__main__':
    unittest.main()
