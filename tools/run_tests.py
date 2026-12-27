"""Run the unittest suite in parallel: one process per test module, the slowest modules first.

    python -B tools/run_tests.py                  # the whole suite, on half the logical cores
    python -B tools/run_tests.py -j 8 netplay     # only the modules whose name contains « netplay »
    python -B tools/run_tests.py --tests 30       # and the 30 slowest single tests of the run

The same tests as `python -B -m unittest discover -s tests`, each module in a process of its own (its own scratch data folder,
paths.data_directory). Most of the suite's time is a few long modules that wait on real time (games paced at 60 Hz, network
matches): run one after another they took about 20 minutes, side by side a few. The time of each module is kept in
.build/test-timings.json so that the next run starts the longest ones first, and so that the modules that took under a second
share a process, a few seconds of them each (a process costs about 0.2 s to start; the whole suite runs in one in CI, so they
are known to live together). A module of SPLIT_MODULES, whose tests are known to run side by side, is cut further: each of its
tests that took LONG_TEST_SECONDS or more (or was never timed) in a process of its own, the rest of it together.

Many tests hold a wall-clock bound (a reply within a second, a match kept at its pace), which every core busy can miss. So the
tests that failed are run once more at the end, together in one process with nothing else running, as the one-process run
gives them: one that passes then is listed as failed under load only, by name; one that fails again is a failure, its output
printed from that quiet run. Exit code 0 when every test passed (in the end), 1 otherwise. --no-rerun shows the parallel
results as they are.

The project's rules for a test run hold for every process it starts: each is a test run (RETRO_RECOMP_TESTING=1, so its own
scratch data folder, never the player's Export/datas: paths.data_directory, tests/test_data_directory_guard.py), the tests
keep their windows invisible as in any run (tests/test_hidden_windows.py), and the whole run is below normal priority
(retrorecomp/run_priority, the converter's own « Convert at low priority »; --normal-priority to keep the normal class),
because the suite runs while someone works at the PC. A bare run takes half the logical cores; RETRO_RECOMP_TEST_JOBS, or
-j, sets another number. A full run is a heavy job (every core it is given busy for minutes): where heavy runs take turns (a
slot), run it through that.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
TIMINGS = ROOT / '.build' / 'test-timings.json'
UNKNOWN_SECONDS = 30.0      # a module never timed starts early: it may be a long one
QUICK_SECONDS = 1.0         # a module this quick last time shares a process with others...
BATCH_SECONDS = 3.0         # ...up to about this much of them



def default_jobs() -> int:
    """RETRO_RECOMP_TEST_JOBS when it is a positive number, else half the logical cores (at least one): a bare run leaves the
    other half to whoever works at the PC."""
    value = os.environ.get('RETRO_RECOMP_TEST_JOBS', '')
    return int(value) if value.isdigit() and int(value) > 0 else max(1, (os.cpu_count() or 1) // 2)


def as_test_run() -> None:
    """Every process this run starts (the modules, and the listing of a split module's tests by `python -c`) is a test run:
    its own scratch data folder, never the player's (paths.running_tests reads this flag)."""
    os.environ['RETRO_RECOMP_TESTING'] = '1'


DEFAULT_JOBS = default_jobs()
LONG_TEST_SECONDS = 5.0     # a test of a split module this long last time runs alone
# Modules whose tests may run at once in several processes: nothing of one test is another's (ports, folders, builds under a
# lock). Their time is mostly real time (matches at 60 Hz), so side by side they take about as long as their longest test.
SPLIT_MODULES = {'test_netplay_lobby_loopback'}


def module_of(name: str) -> str:
    """The module of a unit's entry: a module's name, or a single test's id (module.Class.test)."""
    return name.split('.')[0]


def list_tests(module: str) -> list[str]:
    """The ids of a module's tests (module.Class.test), as discover finds them: listed afresh each run, so a test added since the
    last one runs too."""
    code = ('import unittest\n'
            'def walk(suite):\n'
            '    for test in suite:\n'
            '        yield from walk(test) if isinstance(test, unittest.TestSuite) else [test]\n'
            f'for test in walk(unittest.defaultTestLoader.discover("tests", pattern="{module}.py")):\n'
            '    print(test.id())\n')
    process = subprocess.run([sys.executable, '-B', '-c', code], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                             text=True, stdin=subprocess.DEVNULL)
    ids = [line.strip() for line in process.stdout.splitlines() if line.strip()]
    # A module that cannot be imported lists as unittest.loader._FailedTest: run it whole, so that its error is printed.
    return [] if process.returncode or any(module_of(ident) != module for ident in ids) else ids


def modules(patterns: list[str]) -> list[str]:
    names = sorted(path.stem for path in (ROOT / 'tests').glob('test_*.py'))
    return [name for name in names if not patterns or any(pattern in name for pattern in patterns)]


def load_timings() -> dict[str, float]:
    try:
        return {str(k): float(v) for k, v in json.loads(TIMINGS.read_text(encoding='utf-8')).items()}
    except (OSError, ValueError, AttributeError):
        return {}


def save_timings(timings: dict[str, float]) -> None:
    TIMINGS.parent.mkdir(parents=True, exist_ok=True)
    TIMINGS.write_text(json.dumps(dict(sorted(timings.items())), indent=0) + '\n', encoding='utf-8')


def split(module: str, timings: dict[str, float]) -> list[tuple[str, ...]]:
    """A split module's units: each long or never-timed test alone, the others together (or the whole module when its tests
    cannot be listed)."""
    ids = list_tests(module)
    if not ids:
        return [(module,)]
    long = [(ident,) for ident in ids if timings.get(ident, UNKNOWN_SECONDS) >= LONG_TEST_SECONDS]
    rest = tuple(ident for ident in ids if timings.get(ident, UNKNOWN_SECONDS) < LONG_TEST_SECONDS)
    return long + ([rest] if rest else [])


def batches(names: list[str], timings: dict[str, float]) -> list[tuple[str, ...]]:
    """The units to run, the longest first: one module alone, several quick ones (timed under QUICK_SECONDS) together, or the
    tests of a split module (SPLIT_MODULES) in a few processes."""
    to_split = [name for name in names if name in SPLIT_MODULES]
    names = [name for name in names if name not in SPLIT_MODULES]
    with concurrent.futures.ThreadPoolExecutor(max(1, len(to_split))) as pool:
        parts = [unit for units in pool.map(lambda module: split(module, timings), to_split) for unit in units]
    alone = parts + [(name,) for name in names if timings.get(name, UNKNOWN_SECONDS) >= QUICK_SECONDS]
    quick = sorted((name for name in names if timings.get(name, UNKNOWN_SECONDS) < QUICK_SECONDS),
                   key=lambda name: timings[name], reverse=True)
    grouped, current, size = [], [], 0.0
    for name in quick:
        if current and size + timings[name] > BATCH_SECONDS:
            grouped.append(tuple(current))
            current, size = [], 0.0
        current.append(name)
        size += timings[name]
    if current:
        grouped.append(tuple(current))
    units = alone + grouped
    units.sort(key=lambda unit: sum(timings.get(name, UNKNOWN_SECONDS) for name in unit), reverse=True)
    return units


def run_unit(unit: tuple[str, ...], verbose: bool, durations: int = 0) -> tuple[tuple[str, ...], int, float, str]:
    """One module as CI's discover runs it, or several modules or tests by name in one process (tests/ first on the path, as
    discover puts it)."""
    started = time.monotonic()
    # The output read back as UTF-8 whatever the console's code page (Windows writes a pipe in the locale's otherwise).
    environment = dict(os.environ, PYTHONIOENCODING='utf-8')
    by_name = len(unit) > 1 or '.' in unit[0]
    if not by_name:
        command = [sys.executable, '-B', '-m', 'unittest', 'discover', '-s', 'tests', '-p', f'{unit[0]}.py']
    else:
        command = [sys.executable, '-B', '-m', 'unittest']
        environment['PYTHONPATH'] = os.pathsep.join(filter(None, (str(ROOT / 'tests'), os.environ.get('PYTHONPATH'))))
    if verbose:
        command.append('-v')
    if durations:
        command += ['--durations', str(durations)]
    if by_name:
        command += list(unit)
    process = subprocess.run(command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=environment,
                             encoding='utf-8', errors='replace', stdin=subprocess.DEVNULL)
    return unit, process.returncode, time.monotonic() - started, process.stdout


DURATION = re.compile(r'^(\d+\.\d+)s +(\S+) \(([\w.]+)\)', re.M)


def slowest_tests(output: str) -> list[tuple[float, str]]:
    """(seconds, module.Class.test) from unittest's « Slowest test durations » list."""
    return [(float(seconds), ident) for seconds, _name, ident in DURATION.findall(output)]


FAILURE = re.compile(r'^(?:FAIL|ERROR): (\S+) \(([\w.]+)\)', re.M)


def failing_modules(unit: tuple[str, ...], output: str) -> list[str]:
    """The modules of a unit that failed, from unittest's FAIL / ERROR lines (a module that cannot be imported is named
    alone, as unittest.loader._FailedTest.<module>); every module of the unit when none can be told."""
    found = set()
    modules = {module_of(name) for name in unit}
    for name, ident in FAILURE.findall(output):
        module = name if ident.startswith('unittest.') else ident.split('.')[0]
        if module in modules:
            found.add(module)
    return sorted(found) or sorted(modules)


def rerun_targets(unit: tuple[str, ...], output: str) -> list[str]:
    """What to run again of a unit that failed: each failing test (module.Class.test), the class of a failing setUpClass or
    tearDownClass, the module of a failing setUpModule or of one that cannot be imported; the unit's modules whole when no
    failure can be told (a crash, a hang stopped)."""
    found = []
    for name, ident in FAILURE.findall(output):
        target = name if ident.startswith('unittest.') else ident
        if target not in found:
            found.append(target)
    return found or sorted({module_of(name) for name in unit})


def counts(output: str) -> tuple[int, int]:
    """(tests run, tests skipped) from unittest's summary."""
    ran = re.search(r'^Ran (\d+) tests?', output, re.M)
    skipped = re.search(r'skipped=(\d+)', output)
    return int(ran.group(1)) if ran else 0, int(skipped.group(1)) if skipped else 0


def not_compared(output: str) -> list[str]:
    """What a test could not compare on this PC and says so itself (« NOT COMPARED, ... », a line of its own: unittest names a skip with -v only)."""
    return re.findall(r'^NOT COMPARED.*', output, re.M)


def printable(text: str) -> str:
    """A test's output as this console can write it: a character it has none for becomes « ? » and never stops the run."""
    encoding = sys.stdout.encoding or 'utf-8'
    return text.encode(encoding, 'replace').decode(encoding)


def parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
                                     epilog='A full run is a heavy job: it keeps the cores it is given busy for minutes. Where heavy '
                                            'runs take turns on a PC, run it through that turn.')
    parser.add_argument('patterns', nargs='*', help='run only the modules whose name contains one of these')
    parser.add_argument('-j', '--jobs', type=int, default=DEFAULT_JOBS,
                        help=f'modules at once (default: half the logical cores or RETRO_RECOMP_TEST_JOBS, {DEFAULT_JOBS} here)')
    parser.add_argument('-v', '--verbose', action='store_true', help='print every module\'s output, not only failures')
    parser.add_argument('--slowest', type=int, default=10, help='list this many slowest modules at the end (default 10)')
    parser.add_argument('--tests', type=int, default=0, metavar='N', help='also list the N slowest single tests of the run')
    parser.add_argument('--no-rerun', action='store_true',
                        help='do not run the failed tests again alone at the end: report the parallel results as they are')
    parser.add_argument('--normal-priority', action='store_true',
                        help='keep the normal priority (by default the run and every process it starts are below normal)')
    return parser


def main() -> int:
    args = parser().parse_args()
    as_test_run()
    from retrorecomp import run_priority
    with run_priority.conversions(not args.normal_priority):
        return run(args)


def run(args) -> int:

    names = modules(args.patterns)
    if not names:
        print('no test module matches', ' '.join(args.patterns))
        return 1
    timings = load_timings()
    units = batches(names, timings)
    started = time.monotonic()
    failed, retry, results, module_seconds, total_ran, total_skipped, tests, left_out = set(), [], {}, {}, 0, 0, [], []
    width, done = len(str(len(units))), 0
    print(f'{len(names)} test modules in {len(units)} processes, {args.jobs} at once')
    with concurrent.futures.ThreadPoolExecutor(max(1, args.jobs)) as pool:
        futures = [pool.submit(run_unit, unit, args.verbose, args.tests) for unit in units]
        try:
            for future in concurrent.futures.as_completed(futures):
                unit, code, seconds, output = future.result()
                # A shared process's time is given to its modules in proportion to their last times.
                before = sum(timings.get(name, QUICK_SECONDS) for name in unit)
                for name in unit:
                    results[name] = seconds * timings.get(name, QUICK_SECONDS) / before
                    module_seconds[module_of(name)] = module_seconds.get(module_of(name), 0.0) + results[name]
                ran, skipped = counts(output)
                tests += slowest_tests(output)
                left_out += [line for line in not_compared(output) if line not in left_out]
                total_ran, total_skipped = total_ran + ran, total_skipped + skipped
                done += 1
                status = 'ok' if code == 0 else 'FAILED' if args.no_rerun else 'failed'
                if len(unit) == 1:
                    label = unit[0]
                elif '.' in unit[0]:
                    label = f'{len(unit)} quick tests of {module_of(unit[0])}'
                else:
                    label = f'{len(unit)} quick modules ({unit[0]} ... {unit[-1]})'
                print(f'[{done:>{width}}/{len(units)}] {status:<6} {seconds:7.1f} s  {label}', flush=True)
                if code != 0:
                    failed.update(failing_modules(unit, output))
                    retry += [target for target in rerun_targets(unit, output) if target not in retry]
                if args.verbose or (code != 0 and args.no_rerun):
                    print(printable(output.rstrip()), flush=True)
        except KeyboardInterrupt:
            for future in futures:
                future.cancel()
            print('\ninterrupted: the modules already running finish first')
            raise
    timings.update(results)
    timings.update({name: seconds for name, seconds in module_seconds.items() if name in SPLIT_MODULES})
    save_timings(timings)
    wall = time.monotonic() - started
    print(f'\n{total_ran} tests in {len(names)} modules, {total_skipped} skipped, {wall:.1f} s '
          f'({sum(module_seconds.values()):.0f} s of process time)')
    for line in left_out:
        print(printable(line))
    if args.slowest:
        print('slowest:', ', '.join(f'{name} {module_seconds[name]:.0f} s'
                                    for name in sorted(module_seconds, key=module_seconds.get, reverse=True)[:args.slowest]))
    if args.tests:
        print('slowest tests (timed while other modules ran: slower than alone):')
        for seconds, ident in sorted(tests, reverse=True)[:args.tests]:
            print(f'  {seconds:7.2f} s  {ident}')
    if failed and not args.no_rerun:
        print(f'\nrunning the {len(retry)} failed test(s) again, alone (nothing else running):', flush=True)
        unit, code, seconds, output = run_unit(tuple(retry), args.verbose)
        still = set(failing_modules(unit, output)) if code != 0 else set()
        under_load = [target for target in retry if module_of(target) not in still]
        if under_load:
            print(f'failed under load only, passed alone ({seconds:.1f} s): ' + ', '.join(under_load))
        if still:
            print(printable(output.rstrip()))
        failed = still
    if failed:
        print(f'FAILED: {len(failed)} module(s): {" ".join(sorted(failed))}')
        return 1
    print('OK')
    return 0


if __name__ == '__main__':
    sys.exit(main())
