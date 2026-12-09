from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

from retrorecomp import cover_sources as api
from retrorecomp import game_titles as gt
from retrorecomp.batch import BatchItem
from retrorecomp.gui_titles import TitlesMixin
from tests.test_game_titles import authored, entry


class Window(TitlesMixin):
    """What the queue's titles need of the window: its rows, its statuses, a table and a log."""

    def __init__(self, online=True):
        self.items, self.results, self.row_status = {}, {}, {}
        self.busy, self.line = False, None
        self.online = Mock(get=Mock(return_value=online))
        self.table = Mock()
        self.messages = Mock()
        self.app = Mock(after=lambda delay, callback: (time.sleep(0.02), callback()))
        self.tr = lambda key, **values: key + repr(values)
        self.apply_queue_sort = Mock()

    def add(self, row, item, status='waiting'):
        self.items[row] = item
        self.row_status[row] = status


class QueueTitleTests(unittest.TestCase):
    def setUp(self):
        api.reset_hosts()
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        patcher = patch.object(gt, '_cache_file', lambda system: self.root / 'cache' / system / 'Downloaded' / 'dat-index.json')
        patcher.start()
        self.addCleanup(patcher.stop)
        self.data = authored()
        self.rom = self.root / 'SMW_final2.sfc'
        self.rom.write_bytes(self.data)
        self.dat = entry('Super Mario World (USA)', self.data).encode()

    def item(self, identity='1' * 64):
        return BatchItem(self.rom, 'SMW_final2', 'snes', identity, len(self.data))

    def test_a_row_without_an_export_takes_the_title_the_cache_knows(self):
        window = Window()
        with patch.object(api, 'request', return_value=self.dat):
            gt.dat_index('snes', download=True)
        item = self.item()
        window.readable_title(item, False)
        self.assertEqual((item.title, item.file_title, item.title_checked), ('Super Mario World', 'SMW_final2', True))

    def test_a_game_that_already_has_an_export_keeps_its_name(self):
        window = Window()
        with patch.object(api, 'request', return_value=self.dat):
            gt.dat_index('snes', download=True)
        item = self.item()
        window.readable_title(item, True)
        self.assertEqual((item.title, item.file_title), ('SMW_final2', ''))
        for broken in (BatchItem(self.rom, 'x', error='bad'), BatchItem(self.rom, 'x', 'snes', '', 0), BatchItem(self.rom, 'x')):
            window.readable_title(broken, False)
            self.assertEqual(broken.title, 'x')

    def test_nothing_is_asked_when_online_covers_are_off_and_the_rows_are_retitled_when_the_dat_arrives(self):
        window = Window(online=False)
        window.add('a', self.item())
        with patch.object(api, 'request', side_effect=AssertionError('asked')):
            window.learn_titles()
        self.assertEqual(window.items['a'].title, 'SMW_final2')

        window = Window(online=True)
        window.add('a', self.item())
        window.add('b', self.item('2' * 64), status='success')      # converted already: left alone
        window.results['b'] = {}
        with patch.object(api, 'request', return_value=self.dat) as asked:
            window.learn_titles()
        self.assertEqual(asked.call_count, 1)
        self.assertEqual(window.items['a'].title, 'Super Mario World')
        self.assertEqual(window.items['b'].title, 'SMW_final2')
        window.table.set.assert_called_with('a', 'title', 'Super Mario World')
        window.messages.put.assert_called_once()
        window.apply_queue_sort.assert_called_once()

    def test_a_running_line_is_never_retitled(self):
        window = Window()
        window.add('a', self.item())
        window.busy = True
        with patch.object(api, 'request', side_effect=AssertionError('asked')):
            window.learn_titles()
        window.busy, window.line = False, object()
        with patch.object(api, 'request', side_effect=AssertionError('asked')):
            window.learn_titles()
        self.assertEqual(window.items['a'].title, 'SMW_final2')


if __name__ == '__main__':
    unittest.main()
