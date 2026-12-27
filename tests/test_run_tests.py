"""tools/run_tests.py, the parallel runner (popcar2's pull request 16), keeps the project's rules for a test run.

Every process it starts is a test run with its own scratch data folder (RETRO_RECOMP_TESTING=1, paths.data_directory), never
the player's Export/datas; the runner and what it starts run below normal priority unless asked otherwise (Arthur works at
this PC while suites run); the modules are grouped and retried as its docstring says. No module is run here: the helpers
are called on made-up names and outputs.
"""
import io
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import run_tests

ROOT = Path(__file__).resolve().parents[1]


class RulesTests(unittest.TestCase):
    def test_every_process_it_starts_is_a_test_run(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop('RETRO_RECOMP_TESTING', None)
            run_tests.as_test_run()
            self.assertEqual(os.environ['RETRO_RECOMP_TESTING'], '1')
            # The way it lists a module's tests (python -c, which paths.running_tests would not count by itself).
            probe = subprocess.run([sys.executable, '-B', '-c', 'from retrorecomp import paths; print(paths.running_tests())'],
                                   cwd=ROOT, capture_output=True, text=True, stdin=subprocess.DEVNULL)
            self.assertEqual(probe.stdout.strip(), 'True', probe.stderr)

    def test_low_priority_is_the_default(self):
        args = run_tests.parser().parse_args([])
        self.assertFalse(args.normal_priority)
        self.assertTrue(run_tests.parser().parse_args(['--normal-priority']).normal_priority)

    def test_the_whole_run_is_below_normal_priority(self):
        from contextlib import contextmanager
        asked = []

        @contextmanager
        def conversions(low):
            asked.append(low)
            yield
        with patch('retrorecomp.run_priority.conversions', conversions), patch.object(run_tests, 'run', return_value=0),                 patch.object(sys, 'argv', ['run_tests.py']):
            self.assertEqual(run_tests.main(), 0)
        with patch('retrorecomp.run_priority.conversions', conversions), patch.object(run_tests, 'run', return_value=0),                 patch.object(sys, 'argv', ['run_tests.py', '--normal-priority']):
            run_tests.main()
        self.assertEqual(asked, [True, False])

    @unittest.skipUnless(sys.platform == 'win32', 'the priority class is a Windows notion')
    def test_a_process_started_below_normal_is_below_normal(self):
        from retrorecomp import run_priority
        probe = 'from retrorecomp import run_priority as r; k = r._kernel(); print(k.GetPriorityClass(k.GetCurrentProcess()))'
        with run_priority.conversions(True):
            started = subprocess.run([sys.executable, '-B', '-c', probe], cwd=ROOT, capture_output=True, text=True,
                                     stdin=subprocess.DEVNULL)
        self.assertEqual(int(started.stdout), run_priority.BELOW_NORMAL_CLASS, started.stderr)

    def test_the_jobs_follow_the_environment(self):
        with patch.dict(os.environ, {'RETRO_RECOMP_TEST_JOBS': '3'}):
            self.assertEqual(run_tests.default_jobs(), 3)
        with patch.dict(os.environ, {'RETRO_RECOMP_TEST_JOBS': 'many'}):
            self.assertEqual(run_tests.default_jobs(), max(1, (os.cpu_count() or 1) // 2))
        with patch.dict(os.environ, {'RETRO_RECOMP_TEST_JOBS': ''}), patch('os.cpu_count', return_value=1):
            self.assertEqual(run_tests.default_jobs(), 1)
        self.assertIn('heavy job', run_tests.parser().format_help())


class PlanningTests(unittest.TestCase):
    def test_quick_modules_share_a_process_and_the_longest_go_first(self):
        timings = {'test_long': 100.0, 'test_mid': 10.0, 'test_a': 0.5, 'test_b': 0.4, 'test_c': 2.9}
        units = run_tests.batches(['test_a', 'test_b', 'test_c', 'test_long', 'test_mid', 'test_new'], timings)
        self.assertEqual(units[0], ('test_long',))
        self.assertIn(('test_a', 'test_b'), units)
        self.assertIn(('test_new',), units)                  # never timed: alone, early (UNKNOWN_SECONDS)
        self.assertEqual(sorted(name for unit in units for name in unit),
                         ['test_a', 'test_b', 'test_c', 'test_long', 'test_mid', 'test_new'])

    def test_a_failure_is_retried_by_its_test_and_an_import_error_by_its_module(self):
        output = ('FAIL: test_x (test_one.Case.test_x)\n'
                  'ERROR: test_two (unittest.loader._FailedTest.test_two)\n')
        self.assertEqual(run_tests.rerun_targets(('test_one', 'test_two'), output), ['test_one.Case.test_x', 'test_two'])
        self.assertEqual(run_tests.failing_modules(('test_one', 'test_two', 'test_three'), output), ['test_one', 'test_two'])
        # A crash prints no FAIL line: the unit's modules are run again whole.
        self.assertEqual(run_tests.rerun_targets(('test_one',), 'Segmentation fault'), ['test_one'])

    def test_the_summary_counts_are_read(self):
        self.assertEqual(run_tests.counts('Ran 12 tests in 1.0s\n\nOK (skipped=3)'), (12, 3))
        self.assertEqual(run_tests.counts('Ran 1 test in 0.1s\n\nOK'), (1, 0))

    def test_what_was_not_compared_is_named_in_the_summary(self):
        output = "..s\nNOT COMPARED, no pinned engine in .deps: megacd, nes\ns.\nRan 12 tests in 1.0s\n\nOK (skipped=3)"
        self.assertEqual(run_tests.not_compared(output), ['NOT COMPARED, no pinned engine in .deps: megacd, nes'])
        self.assertEqual(run_tests.not_compared("test_a ... skipped 'NOT COMPARED, x'"), [])

    def test_the_summary_is_printed_on_any_console(self):
        """A line with a character the console cannot write, in a run that passes: said with « ? », and the exit code stays 0."""
        output = '.\nNOT COMPARED, 1.15.6 \u2192 1.15.7\nRan 1 test in 0.1s\n\nOK (skipped=1)'
        for options in ([], ['--verbose']):
            console = io.TextIOWrapper(io.BytesIO(), encoding='cp1252')
            with patch.object(run_tests, 'modules', return_value=['test_one']), patch.object(run_tests, 'load_timings', return_value={}), \
                    patch.object(run_tests, 'save_timings'), patch.object(run_tests, 'run_unit', return_value=(('test_one',), 0, 0.1, output)), \
                    patch.object(sys, 'stdout', console):
                self.assertEqual(run_tests.run(run_tests.parser().parse_args(options)), 0)
            console.flush()
            self.assertIn('NOT COMPARED, 1.15.6 ? 1.15.7', console.buffer.getvalue().decode('cp1252'))


if __name__ == '__main__':
    unittest.main()
