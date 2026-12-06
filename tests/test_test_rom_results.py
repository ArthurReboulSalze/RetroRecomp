"""The test-ROM comparison stays private (Arthur, 4 December 2026), and its page is written from its data file, never by hand.

docs/TEST_ROMS.md and docs/data/test_rom_results.json live only in the maintainer's checkout: ignored by git, absent from
PUBLIC_FILES, linked from no public page. These tests pin that, and check the generator on synthetic data, so they hold the same
in a public clone, a worktree or the CI, where the two private files are absent. Where they are present, the page must agree
with its data.
"""
import contextlib
import copy
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / 'tools'))
sys.path.insert(0, str(REPO))

import test_rom_results as trr  # noqa: E402
from tools.prepare_publication import PUBLIC_FILES  # noqa: E402

PRIVATE = ('docs/TEST_ROMS.md', 'docs/data/test_rom_results.json')
PACED = {'median_ms': 2.5, 'p99_ms': 4.0, 'low_ms': 2.4, 'high_ms': 2.6, 'runs': 3}       # invented figures
COST = {'cpu': 'A test PC', 'system': 'Windows 11', 'date': '2026-12-04', 'paced': PACED,
        'net': {'mean_ms': 0.3, 'low_ms': 0.25, 'high_ms': 0.35, 'runs': 6}}


def _row(**changes) -> dict:
    row = {'test_rom': 'accuracycoin', 'program': 'An emulator', 'short': 'An emulator', 'kind': 'emulator', 'version': '1.0',
           'how': 'headless', 'score': 100, 'date': '2026-12-04', 'frame_cost': None}
    row.update(changes)
    return row


def _data() -> dict:
    """Synthetic format-2 data: one public test ROM, invented rows; no measured figure of the private file."""
    rom = {'machine': 'nes', 'name': 'AccuracyCoin', 'url': 'https://github.com/100thCoin/AccuracyCoin', 'author': '100thCoin',
           'licence': 'MIT', 'version': 'commit `fa5e1346`', 'checks': 147, 'measures': 'the CPU and the chips', 'method': 'its own run'}
    return {'format': trr.FORMAT, 'test_roms': {'accuracycoin': rom},
            'results': [_row(program='Retro-Recomp, native code', short='Retro-Recomp', kind='native', score=140),
                        _row(program='Emulator A', short='Emulator A', score=120)]}


def _page_text() -> str:
    return '# A page\n\n' + trr.BEGIN.format(scope=trr.ALL) + '\n' + trr.END.format(scope=trr.ALL) + '\n\nThe end.\n'


def _git(*args) -> str:
    try:
        return subprocess.run(['git', *args], cwd=REPO, capture_output=True, text=True, check=False).stdout
    except OSError:
        raise unittest.SkipTest('git is not available') from None


class PrivacyTests(unittest.TestCase):
    def test_the_page_and_its_data_are_not_public(self):
        for name in PRIVATE:
            self.assertNotIn(name, PUBLIC_FILES)

    def test_git_ignores_them_and_tracks_neither(self):
        if not _git('rev-parse', '--git-dir').strip():
            self.skipTest('not a git checkout')
        self.assertEqual(_git('ls-files', '--', *PRIVATE).strip(), '')
        self.assertEqual(sorted(_git('check-ignore', '--no-index', '--', *PRIVATE).split()), sorted(PRIVATE))

    def test_no_public_page_names_the_page_or_holds_a_block(self):
        for name in PUBLIC_FILES:
            if name.endswith('.md'):
                text = (REPO / name).read_text(encoding='utf-8')
                for word in ('TEST_ROMS.md', 'test_rom_results.json', 'test-rom-results:'):
                    self.assertNotIn(word, text, name)

    def test_no_other_page_of_this_checkout_holds_a_block(self):
        self.assertEqual(trr.stray_blocks(), [])

    def test_a_block_outside_the_private_page_is_found(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'docs').mkdir()
            (root / 'README.md').write_text(_page_text(), encoding='utf-8')
            (root / 'docs' / 'NES.md').write_text(trr.BEGIN.format(scope='nes'), encoding='utf-8')
            (root / 'docs' / 'TEST_ROMS.md').write_text(_page_text(), encoding='utf-8')
            self.assertEqual(trr.stray_blocks(root), ['README.md', 'docs/NES.md'])


class CheckTests(unittest.TestCase):
    def _main(self, folder: Path, *args) -> tuple[int, str]:
        out = io.StringIO()
        with mock.patch.object(trr, 'PAGE', folder / 'TEST_ROMS.md'), mock.patch.object(trr, 'DATA', folder / 'data.json'), \
                mock.patch.object(trr, 'REPO', folder), contextlib.redirect_stdout(out):
            return trr.main(list(args)), out.getvalue()

    def test_check_passes_where_the_private_files_are_absent(self):
        with tempfile.TemporaryDirectory() as folder:
            code, text = self._main(Path(folder), '--check')
            self.assertEqual(code, 0)
            self.assertIn('private and not in this checkout', text)
            self.assertEqual(self._main(Path(folder), '--write')[0], 1)

    def test_one_private_file_alone_fails(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / 'TEST_ROMS.md').write_text(_page_text(), encoding='utf-8')
            code, text = self._main(Path(folder), '--check')
            self.assertEqual(code, 1)
            self.assertIn('is missing beside the other private file', text)

    def test_the_private_page_agrees_with_its_data_where_it_is_present(self):
        if not (trr.PAGE.is_file() and trr.DATA.is_file()):
            self.skipTest('the private page is not in this checkout')
        old, new = trr.plan()
        self.assertEqual(old, new, 'run python -B tools/test_rom_results.py --write')


class PageTests(unittest.TestCase):
    def setUp(self):
        self.machines, self.pages = trr.registry(), trr.machine_pages()

    def test_the_block_is_rebuilt_and_writing_again_changes_nothing(self):
        new = trr.render_page(_page_text(), _data(), self.machines, self.pages)
        self.assertIn('| [Nintendo NES](NES.md) | [AccuracyCoin](#nintendo-nes)', new)
        self.assertTrue(new.startswith('# A page\n') and new.endswith('\n\nThe end.\n'))
        self.assertEqual(trr.render_page(new, _data(), self.machines, self.pages), new)

    def test_the_page_holds_one_block_for_every_machine(self):
        text = _page_text() + trr.BEGIN.format(scope='nes') + '\n' + trr.END.format(scope='nes') + '\n'
        with self.assertRaisesRegex(trr.DataError, "one block « all » is expected, found \\['all', 'nes'\\]"):
            trr.render_page(text, _data(), self.machines, self.pages)

    def test_the_page_lists_every_supported_machine(self):
        text = trr.render_page(_page_text(), _data(), self.machines, self.pages)
        for name, status, emulated in self.machines.values():
            if status == 'supported' and not emulated:
                self.assertIn(f'| [{name}](', text)

    def test_a_cell_that_was_not_measured_says_so(self):
        block = trr.global_block(_data(), self.machines, self.pages)
        self.assertIn(trr.NOT_MEASURED, block)
        self.assertNotIn('| None |', block)


class DataTests(unittest.TestCase):
    def setUp(self):
        self.machines = trr.registry()

    def _refused(self, data, message):
        with self.assertRaisesRegex(trr.DataError, message):
            trr.validate(data, self.machines)

    def test_the_synthetic_data_is_valid(self):
        trr.validate(_data(), self.machines)

    def test_another_format_is_refused_cleanly(self):
        data = _data()
        data['format'] = 1                       # format 1 had one ms figure; it is read no more (5 December 2026)
        self._refused(data, 'format 1: this tool reads format 2 only')
        self._refused([], 'format None')

    def test_a_wrong_row_is_refused(self):
        cases = (({'kind': 'fast'}, 'kind'),
                 ({'score': 148}, 'from 0 to 147'),
                 ({'score': True}, 'whole number'),
                 ({'date': '4 December 2026'}, 'YYYY-MM-DD'),
                 ({'test_rom': 'missing'}, 'not in test_roms'),
                 ({'how': ''}, 'non-empty'),
                 ({'version': 'a | b'}, 'non-empty'),
                 ({'colour': 'red'}, 'unknown colour'),
                 ({'frame_cost': {'ms': 1.5, 'system': 'Windows 11', 'date': '2026-12-04'}}, 'missing cpu'),
                 ({'frame_cost': dict(COST, paced=dict(PACED, runs=0))}, 'runs must be a positive whole number'),
                 ({'frame_cost': dict(COST, paced=dict(PACED, median_ms=0))}, 'median_ms must be a positive number'),
                 ({'frame_cost': dict(COST, paced=dict(PACED, median_ms=9.0))}, 'outside low_ms to high_ms'),
                 ({'frame_cost': {key: COST[key] for key in ('cpu', 'system', 'date')}}, 'paced or net is needed'),
                 ({'frame_cost': dict(COST, options='a | b')}, 'options must be a non-empty text'),
                 ({'frame_cost': {'not_timed': ''}}, 'not_timed must be'),
                 ({'frame_cost': {'paced': PACED, 'system': 'Windows 11', 'date': '2026-12-04'}}, 'missing cpu'))
        for change, message in cases:
            data = _data()
            data['results'].append(_row(**change))
            with self.subTest(change=change):
                self._refused(data, message)
        data = _data()
        del data['results'][0]['date']
        self._refused(data, 'missing date')

    def test_a_wrong_test_rom_is_refused(self):
        for change, message in (({'machine': 'vectrex'}, 'not a machine of the registry'),
                                ({'checks': 0}, 'positive whole number')):
            data = _data()
            data['test_roms']['accuracycoin'].update(change)
            with self.subTest(change=change):
                self._refused(data, message)


class RenderTests(unittest.TestCase):
    def setUp(self):
        self.machines, self.pages = trr.registry(), trr.machine_pages()

    def test_dates_scores_and_frame_costs_read_as_words(self):
        self.assertEqual(trr.long_date('2026-12-04'), '4 December 2026')
        self.assertEqual(trr._score(_row(score=12, note='2 skipped')), '12 (2 skipped)')
        self.assertEqual(trr._frame_cost(None), trr.NOT_MEASURED)
        self.assertEqual(trr._frame_cost(COST), '2.50 ms median, p99 4.00 (3 runs, 2.40 to 2.60) · A test PC, Windows 11, 4 December 2026')
        net_only = {key: value for key, value in COST.items() if key != 'paced'}
        self.assertEqual(trr._frame_cost(net_only), 'net mean 0.300 ms (6 rounds, 0.250 to 0.350), check method only · A test PC, '
                         'Windows 11, 4 December 2026')
        self.assertEqual(trr._frame_cost({'not_timed': 'no per-frame hook'}), 'not timed: no per-frame hook')
        rom = _data()['test_roms']['accuracycoin']
        table = trr.rom_table(dict(rom, frame_cost_reading='Plain words.'), [_row(frame_cost=dict(COST, options='`a=b`')), _row(program='Other')])
        self.assertEqual(table[-5:], ['Check figure, net mean per frame at full speed (the start taken off): An emulator 0.300 ms (6 rounds, '
                                      '0.250 to 0.350).', '', 'Options pinned for the frame cost: An emulator: `a=b`.', '',
                                      'Reading: Plain words.'])
        self.assertEqual(trr._dates([_row(date='2026-12-05'), _row(date='2026-12-04')]), '4 December 2026 to 5 December 2026')

    def test_the_summary_shows_the_last_row_of_each_kind_and_of_each_emulator(self):
        data = _data()
        data['results'] = [_row(kind='native', score=140), _row(kind='native', score=145),
                           _row(short='Emu A', score=90), _row(short='Emu B', score=80), _row(short='Emu A', score=95)]
        line = next(line for line in trr.summary(data, self.machines, self.pages) if 'AccuracyCoin' in line)
        cells = [cell.strip() for cell in line.strip('|').split('|')]
        self.assertEqual(cells[2:5], ['145', trr.NOT_MEASURED, 'Emu B 80 · Emu A 95'])

    def test_an_unmeasured_machine_has_a_row_that_says_so(self):
        lines = trr.summary(_data(), self.machines, self.pages)
        self.assertIn(f"| [{self.machines['gb'][0]}]({self.pages['gb']}) | no row yet | — | — | — | — |", lines)

    def test_a_measured_experimental_machine_joins_the_summary(self):
        experimental = next(machine for machine, (_, status, _) in self.machines.items() if status == 'experimental')
        data = copy.deepcopy(_data())
        data['test_roms']['x'] = dict(data['test_roms']['accuracycoin'], machine=experimental, name='X')
        data['results'].append(_row(test_rom='x'))
        names = ' '.join(trr.summary(data, self.machines, self.pages))
        self.assertIn(self.machines[experimental][0], names)


if __name__ == '__main__':
    unittest.main()
