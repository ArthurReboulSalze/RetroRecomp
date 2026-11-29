"""The CPU budget of the conversions running now (retrorecomp/core_budget.py)."""
import os
import threading
import unittest
from unittest.mock import patch

from retrorecomp import core_budget, timings
from retrorecomp.platforms import compilation_budget


def without_the_variable():
    environment = {key: value for key, value in os.environ.items() if key != 'RETRO_RECOMP_BUILD_JOBS'}
    return patch.dict('os.environ', environment, clear=True)


def cpus(count):
    return patch('retrorecomp.platforms.available_cpus', return_value=count)


def free(megabytes):
    return patch('retrorecomp.core_budget.free_memory_mb', return_value=megabytes)


class CoreBudgetTests(unittest.TestCase):
    def conversions(self, count):
        """`count` conversions counted as the batch counts them, ended when the test ends."""
        tokens = [timings.start()[1] for _ in range(count)]

        def end():
            for token in reversed(tokens):
                timings.stop(token)
        self.addCleanup(end)

    def test_a_conversion_alone_gets_every_cpu_and_the_share_follows_the_ones_running_now(self):
        with without_the_variable(), cpus(24), free(None):
            self.assertEqual((core_budget.running(), core_budget.share()), (1, 24))
            tokens = []
            try:
                for expected in (24, 12, 8, 6):
                    tokens.append(timings.start()[1])
                    self.assertEqual((core_budget.running(), core_budget.share()), (len(tokens), expected))
                with compilation_budget(8):          # a batch's static share no longer bounds a counted conversion
                    self.assertEqual(core_budget.share(), 6)
                while len(tokens) > 1:
                    timings.stop(tokens.pop())
                self.assertEqual((core_budget.share(), core_budget.workers(40), core_budget.compile_jobs()), (24, 24, 24))
            finally:
                while tokens:
                    timings.stop(tokens.pop())
            self.assertEqual((core_budget.running(), core_budget.share()), (1, 24))

    def test_outside_a_counted_conversion_the_static_share_of_a_batch_applies(self):
        with without_the_variable(), cpus(24), free(None), compilation_budget(8):
            self.assertEqual((core_budget.share(), core_budget.compile_jobs()), (3, 3))

    def test_a_batch_never_asks_for_more_than_the_cpus(self):
        with without_the_variable(), cpus(24), free(None):
            self.conversions(8)
            self.assertEqual(core_budget.share() * core_budget.running(), 24)
            self.assertEqual((core_budget.workers(2), core_budget.workers(9), core_budget.compile_jobs()), (2, 3, 3))

    def test_more_conversions_than_cpus_get_one_each(self):
        with cpus(4), free(None):
            self.conversions(6)
            self.assertEqual((core_budget.share(), core_budget.workers(3)), (1, 1))

    def test_free_memory_divided_between_the_conversions_bounds_the_processes(self):
        with without_the_variable(), cpus(24):
            for megabytes, jobs, probes in ((64000, 24, 2), (4096, 8, 2), (600, 1, 2), (300, 1, 1), (None, 24, 2)):
                with self.subTest(free=megabytes), free(megabytes):
                    self.assertEqual((core_budget.compile_jobs(), core_budget.workers(2, per_worker_mb=256)), (jobs, probes))
            self.conversions(4)
            with free(8192):                         # 2 GB for each of the four
                self.assertEqual((core_budget.compile_jobs(), core_budget.workers(9, per_worker_mb=1024)), (4, 2))

    def test_the_variable_wins_within_the_share(self):
        with cpus(24), free(1):
            for value, jobs in (('4', 4), ('32', 24), ('0', 1)):
                with patch.dict('os.environ', {'RETRO_RECOMP_BUILD_JOBS': value}):
                    self.assertEqual(core_budget.compile_jobs(), jobs)

    def test_the_free_memory_of_this_pc_can_be_read(self):
        value = core_budget.free_memory_mb()
        self.assertTrue(value is None or value > 0)
        if os.name == 'nt':
            self.assertIsNotNone(value)

    def test_the_number_of_conversions_comes_from_the_pc(self):
        with cpus(24), patch('retrorecomp.core_budget.total_memory_mb', return_value=65536):
            self.assertEqual((core_budget.max_conversions(), core_budget.automatic_conversions()), (24, 12))
            self.assertEqual([core_budget.resolve_conversions(n) for n in (0, 1, 8, 24, 99)], [12, 1, 8, 24, 24])
        with cpus(8), patch('retrorecomp.core_budget.total_memory_mb', return_value=4096):
            self.assertEqual((core_budget.max_conversions(), core_budget.automatic_conversions()), (3, 3))
        with cpus(2), patch('retrorecomp.core_budget.total_memory_mb', return_value=None):
            self.assertEqual((core_budget.max_conversions(), core_budget.automatic_conversions()), (2, 1))

    def held(self, system, done):
        """A thread that asks for one conversion of `system` and holds it until `done`; returns (admitted, thread)."""
        admitted = threading.Event()

        def run():
            with core_budget.admission(system):
                admitted.set()
                done.wait(10)
        thread = threading.Thread(target=run)
        thread.start()
        return admitted, thread

    def test_a_conversion_waits_for_memory_and_a_lone_one_always_runs(self):
        with patch('retrorecomp.core_budget.total_memory_mb', return_value=8192):     # 6 GB for conversions
            done, release = threading.Event(), threading.Event()
            first, one = self.held('cps2', done)
            self.assertTrue(first.wait(5))
            second, two = self.held('cps2', release)       # 4 GB more does not fit
            self.assertFalse(second.wait(1))
            done.set()
            self.assertTrue(second.wait(5))
            release.set()
            one.join(5), two.join(5)
        with patch('retrorecomp.core_budget.total_memory_mb', return_value=1024):
            release.clear()
            alone, thread = self.held('n64', release)
            self.assertTrue(alone.wait(5))
            release.set()
            thread.join(5)
        self.assertEqual(core_budget._ADMITTED, [])

    def test_four_nintendo_64_conversions_share_the_graphics_card_and_a_stop_lets_a_waiting_one_through(self):
        with patch('retrorecomp.core_budget.total_memory_mb', return_value=None):
            release = threading.Event()
            holders = [self.held('n64', release) for _ in range(4)]
            self.assertTrue(all(admitted.wait(5) for admitted, _ in holders))
            fifth, thread = self.held('n64', release)
            self.assertFalse(fifth.wait(1))
            with core_budget.admission('n64', stopped=lambda: True):
                pass
            release.set()
            self.assertTrue(fifth.wait(5))
            for _, held in holders:
                held.join(5)
            thread.join(5)
        self.assertEqual(core_budget._ADMITTED, [])


class VisibilityTests(unittest.TestCase):
    def test_the_admission_limit_follows_the_memory_class_and_the_graphics_card(self):
        with patch('retrorecomp.core_budget.total_memory_mb', return_value=16384), cpus(24):
            self.assertEqual(core_budget.admission_limit('psx'), 3)       # 12288 // 4096
            self.assertEqual(core_budget.admission_limit('md'), 6)        # 12288 // 2048
            self.assertEqual(core_budget.admission_limit('sms'), 12)      # 12288 // 1024
        with patch('retrorecomp.core_budget.total_memory_mb', return_value=65536), cpus(24):
            self.assertEqual(core_budget.admission_limit('n64'), 4)       # the graphics card bound
        with patch('retrorecomp.core_budget.total_memory_mb', return_value=512):
            self.assertEqual(core_budget.admission_limit('psx'), 1)       # never below one

    def test_a_long_wait_is_told_once_with_the_conversions_running(self):
        told = []
        release = threading.Event()
        with patch('retrorecomp.core_budget.total_memory_mb', return_value=8192),                 patch.object(core_budget, 'WAIT_NOTICE_SECONDS', 0.2), core_budget.wait_notices(lambda *a: told.append(a)):
            def hold():
                with core_budget.admission('psx'):
                    release.wait(10)
            holder = threading.Thread(target=hold)
            holder.start()
            while not core_budget._ADMITTED:
                pass
            def second():
                with core_budget.admission('psx'):
                    pass
            waiter = threading.Thread(target=second)
            waiter.start()
            deadline = threading.Event()
            deadline.wait(1.5)
            release.set()
            holder.join(5)
            waiter.join(5)
        self.assertEqual(told, [('psx', 1)])
        self.assertEqual(core_budget._ADMITTED, [])
        self.assertEqual(core_budget._LISTENERS, [])

    def test_a_quick_admission_tells_nothing(self):
        told = []
        with core_budget.wait_notices(lambda *a: told.append(a)), core_budget.admission('sms'):
            pass
        self.assertEqual(told, [])

    def test_the_log_line_reads_in_every_language(self):
        from retrorecomp import i18n
        from retrorecomp.queue_state import memory_wait_line
        line = memory_wait_line('psx', 3)
        self.assertTrue(line.endswith('waiting for memory (3 running)'))
        prefix = line[:-len('waiting for memory (3 running)')]
        for language in ('en', 'fr', 'de', 'es', 'it', 'ja', 'zh', 'ru'):
            shown = i18n.log_text(line, language)
            self.assertTrue(shown.startswith(prefix), language)
            self.assertIn('3', shown)
            if language != 'en':
                self.assertNotEqual(shown, line, language)


if __name__ == '__main__':
    unittest.main()
