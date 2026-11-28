"""Parallel games share compiler capacity without global environment changes."""
from concurrent.futures import ThreadPoolExecutor
import os
from threading import Barrier
import unittest
from unittest.mock import patch
from retrorecomp import core_budget, timings
from retrorecomp.platforms import compilation_budget, build_jobs, game_cpu_share


def without_the_variable():
    environment = {key: value for key, value in os.environ.items() if key != 'RETRO_RECOMP_BUILD_JOBS'}
    return patch.dict('os.environ', environment, clear=True)


def cpus(count):
    return patch('retrorecomp.platforms.available_cpus', return_value=count)


def free(megabytes):
    return patch('retrorecomp.core_budget.free_memory_mb', return_value=megabytes)


class CompilerBudgetTests(unittest.TestCase):
    def test_parallel_games_are_capped_to_available_host_cpus(self):
        with cpus(8), patch.dict('os.environ', {'RETRO_RECOMP_BUILD_JOBS': '4'}):
            self.assertEqual(build_jobs(), '4')
            with compilation_budget(8):self.assertEqual(build_jobs(), '1')
            with compilation_budget(4):self.assertEqual(build_jobs(), '2')
            self.assertEqual(build_jobs(), '4')

    def test_nested_budget_is_restored_even_after_failure(self):
        with cpus(16), patch.dict('os.environ', {'RETRO_RECOMP_BUILD_JOBS': '8'}):
            with compilation_budget(4):
                self.assertEqual(build_jobs(), '4')
                with self.assertRaises(RuntimeError):
                    with compilation_budget(8):
                        self.assertEqual(build_jobs(), '2');raise RuntimeError('authored failure')
                self.assertEqual(build_jobs(), '4')
            self.assertEqual(build_jobs(), '8')

    def test_a_game_converted_alone_uses_every_cpu_on_windows_and_linux(self):
        with without_the_variable(), free(64000):
            for system in ('nt', 'posix'):
                for count in (24, 6, 1):
                    with self.subTest(system=system, cpus=count), patch('retrorecomp.core_budget.os.name', system), cpus(count):
                        self.assertEqual(build_jobs(), str(count))
            with cpus(24), compilation_budget(8):
                self.assertEqual(build_jobs(), '3')

    def test_free_memory_bounds_the_jobs_and_the_workers(self):
        with without_the_variable(), cpus(24):
            for megabytes, jobs, probes in ((64000, '24', 2), (4096, '8', 2), (600, '1', 2), (300, '1', 1), (None, '24', 2)):
                with self.subTest(free=megabytes), free(megabytes):
                    self.assertEqual((build_jobs(), core_budget.workers(2, per_worker_mb=256)), (jobs, probes))

    def test_the_share_follows_the_conversions_running_now(self):
        """A batch of four gives each a quarter; the last one left gets the whole PC."""
        with without_the_variable(), cpus(24), free(None):
            tokens = []
            try:
                for expected in (24, 12, 8, 6):
                    tokens.append(timings.start())
                    self.assertEqual((core_budget.running(), game_cpu_share()), (len(tokens), expected))
                with compilation_budget(8):             # the static share of a batch no longer bounds a counted conversion
                    self.assertEqual(build_jobs(), '6')
                while len(tokens) > 1:
                    timings.stop(tokens.pop()[1])
                self.assertEqual(game_cpu_share(), 24)
            finally:
                for _recorder, token in reversed(tokens):
                    timings.stop(token)
            self.assertEqual(core_budget.running(), 1)
            self.assertEqual(core_budget.workers(40), 24)

    def test_simultaneous_workers_do_not_change_each_others_budget(self):
        barrier=Barrier(2)
        def work(games):
            with compilation_budget(games):
                barrier.wait(timeout=5);return build_jobs()
        with cpus(8), patch.dict('os.environ', {'RETRO_RECOMP_BUILD_JOBS': '8'}), \
                ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(list(pool.map(work, (2, 8))), ['4', '1'])
            self.assertEqual(build_jobs(), '8')


if __name__ == '__main__':unittest.main()
