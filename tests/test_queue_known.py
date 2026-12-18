"""A ROM dropped again whose game is in the library index is « already converted », wherever its executable was moved to
(F-V10, 1.15.4): the queue asks the index, once per scan, when the report is not where the converter writes it."""
import sys
import tempfile
import unittest
from pathlib import Path
from threading import Lock
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from retrorecomp.compiled_games import Game  # noqa: E402
from retrorecomp.queue_import import known_exports, prepare_item  # noqa: E402

SHA = 'a' * 64


def item(sha=SHA, system='sms'):
    return SimpleNamespace(system=system, key='example', sha256=sha, video_hint='ntsc', skipped=False, unknown=False, error=None)


class QueueKnownTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.exe = self.root / 'Games/Sorted/Platform/example.exe'
        self.exe.parent.mkdir(parents=True)
        self.exe.write_bytes(b'MZ')

    def library(self, **fields):
        game = Game(str(self.exe), 'sms', SHA, 'Example', **fields)
        return known_exports(SimpleNamespace(games={game.key: game}, lock=Lock()))

    def prepare(self, known, **kw):
        return prepare_item(item(**kw), False, self.root, known)

    def test_exe_in_a_subfolder_without_report_is_converted(self):
        prepared = self.prepare(self.library())
        self.assertEqual(prepared['status'], 'created')
        result = prepared['result']
        self.assertEqual((result['status'], result['executable'], result['level']), ('success', str(self.exe.resolve()), ''))
        self.assertTrue(result['from_library'])
        self.assertIsNone(result['interpreter_percent'])

    def test_rebuilt_report_has_an_unknown_level_never_standard(self):
        prepared = self.prepare(self.library(report=str(self.root / 'r.json'), rebuilt=True, level='standard'))
        self.assertEqual((prepared['status'], prepared['result']['level']), ('created', ''))

    def test_report_known_keeps_its_level(self):
        self.assertEqual(self.prepare(self.library(report=str(self.root / 'r.json'), level='extended'))['result']['level'], 'extended')

    def test_exe_gone_is_not_converted(self):
        known = self.library()
        self.exe.unlink()
        prepared = self.prepare(known)
        self.assertEqual((prepared['status'], prepared['result']), ('waiting', None))

    def test_other_rom_or_other_machine_is_not_converted(self):
        known = self.library()
        self.assertIsNone(self.prepare(known, sha='b' * 64)['result'])
        self.assertIsNone(self.prepare(known, system='gg')['result'])

    def test_no_index_behaves_as_before(self):
        for known in (None, {}, known_exports(None), known_exports(SimpleNamespace())):
            self.assertIsNone(self.prepare(known)['result'])

    def test_one_of_several_copies_with_an_exe_still_there_counts(self):
        gone = Game(str(self.root / 'Games/old.exe'), 'sms', SHA, 'Example')
        here = Game(str(self.exe), 'sms', SHA, 'Example')
        known = known_exports(SimpleNamespace(games={gone.key: gone, here.key: here}, lock=Lock()))
        self.assertEqual(self.prepare(known)['result']['executable'], str(self.exe.resolve()))

    def test_retitled_after_conversion_finds_its_own_report_with_full_figures(self):
        """Zungaru, 17 Dec 2026: converted, restarted, dropped the same ROMs, never « already converted ». The row's key holds
        its title, and the conversion ran after the row was retitled (file name, then the readable name): the report sits under
        the other title's key. The index finds the game, and its real report gives the usual result."""
        import json
        reports = self.exe.parent / 'datas/reports/readable-name-aaaaaaaaaaaa'
        reports.mkdir(parents=True)
        report = reports / 'conversion-report.json'
        report.write_text(json.dumps({'executable': self.exe.name, 'rom': {'sha256': SHA}, 'status': 'supported',
                                      'final_checks': [{'interpreter_percent': 0}]}), encoding='utf-8')
        prepared = self.prepare(self.library(report=str(report), level='standard'))     # item.key is 'example'
        self.assertEqual(prepared['status'], 'created')
        self.assertEqual(prepared['result']['report'], str(report))
        self.assertNotIn('from_library', prepared['result'])

    def test_a_report_whose_figures_cannot_be_read_keeps_the_level_the_library_knows(self):
        import json
        from retrorecomp.batch import system_output
        folder = system_output(self.root, 'sms')
        report = folder / 'datas/reports' / SHA / 'conversion-report.json'
        report.parent.mkdir(parents=True)
        self.exe = folder / 'example.exe'
        self.exe.write_bytes(b'MZ')
        report.write_text(json.dumps({'executable': 'example.exe', 'rom': {'sha256': SHA}, 'final_checks': 'damaged'}), encoding='utf-8')
        prepared = self.prepare(self.library(report=str(report), level='extended'))
        self.assertEqual((prepared['status'], prepared['result']['level'], prepared['result']['from_library']),
                         ('created', 'extended', True))

    def test_the_queue_and_the_batch_name_the_same_previous_export(self):
        """Two exports of one ROM in the machine's folder: the queue shows one, and the batch takes that very one as the previous
        export (both ask report_folders.find_export), never the first by name."""
        import json
        import os
        from retrorecomp.batch import _OutputNames, system_output
        folder = system_output(self.root, 'sms')
        for number, name in enumerate(('alpha', 'zeta')):
            target = folder / (name + ('.exe' if os.name == 'nt' else ''))
            report = folder / f'datas/reports/{name}-{SHA[:12]}/conversion-report.json'
            report.parent.mkdir(parents=True)
            target.write_bytes(b'MZ' if os.name == 'nt' else b'#!')
            report.write_text(json.dumps({'executable': target.name, 'rom': {'sha256': SHA, 'name': 'rom.sms'}}), encoding='utf-8')
            os.utime(report, (1_700_000_000 + number, 1_700_000_000 + number))
        shown = Path(self.prepare(None)['result']['executable'])
        self.assertEqual(shown.stem, 'zeta')
        self.assertEqual(_OutputNames(folder).matching_export(item()).name, shown.name)


if __name__ == '__main__':
    unittest.main()
