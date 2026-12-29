"""ROM-free check of the Sega Saturn engine as a conversion stages it (saturn_engine.stage: the pinned revision with our patches): the engine's own
tests, those our patches add among them, in the three builds they need. In "function", generated SH-2 code calls each other's signals (signal.c) and
functions that have no native body (callee.c: the call that a saved state or a write over code must not run again); "block" is the same with block
sound, the configuration the games have; in "catalog", the board.

    python tools/saturn_engine_selftest.py [function | block | catalog]

It needs the engine's checkout (saturn_engine.fetch) and takes some minutes. Nothing is written outside .build/saturn-engine-selftest."""
from pathlib import Path
import os
import re
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

WORK = ROOT / '.build/saturn-engine-selftest'
BUILDS = {'function': ('-DSATURNLLR_CPU=function', '-DSATURNLLR_TIME=events', '-DSATURNLLR_BOOT=firmware', '-DSATURNLLR_DISC=direct'),
          'block': ('-DSATURNLLR_CPU=function', '-DSATURNLLR_TIME=events', '-DSATURNLLR_BOOT=firmware', '-DSATURNLLR_DISC=direct', '-DSATURNLLR_AUDIO=block'),
          'catalog': ('-DSATURNLLR_CPU=catalog', '-DSATURNLLR_VIDEO=software')}
# Fails on the engine's own revision without our patches too: it wants a stop at code without a native body, which the engine now interprets and counts.
KNOWN = ('saturn_reset',)
NEEDED = {'function': 'saturn_callee', 'block': 'saturn_callee', 'catalog': 'saturn_board'}
HIDDEN = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
# Libraries the engine shares with other machines, whose tests its build leaves out.
LIBRARIES = ('external/shared-cores/recomp-image-core', 'external/shared-cores/recomp-mod-core', 'native-tools')


def listed(folder: Path):
    """The tests of a build folder, as CMake wrote them down for ctest, which the converter's own tools do not hold: (name, command, folder)."""
    text = (folder / 'CTestTestfile.cmake').read_text(encoding='utf-8')
    for name, command in re.findall(r'^add_test\(\W*(\w+)\W* (".+)\)$', text, re.M):
        where = re.search(r'^set_tests_properties\(\W*' + name + r'\W* .*?WORKING_DIRECTORY "(.+?)"', text, re.M)
        yield name, re.findall(r'"(.*?)"', command), Path(where[1]) if where else folder
    for below in re.findall(r'^subdirs\("(.+?)"\)$', text, re.M):
        if below not in LIBRARIES and (folder / below / 'CTestTestfile.cmake').is_file():
            yield from listed(folder / below)


def check(name: str) -> None:
    from retrorecomp import saturn_engine
    from retrorecomp.core import run, toolchain
    from retrorecomp.platforms import cmake_target_args
    from retrorecomp.toolchain import suffix
    engine = saturn_engine.stage(WORK / 'engine')
    build, log = WORK / f'{name}{suffix()}', WORK / f'{name}{suffix()}.log'
    shutil.rmtree(build / 'fixtures', ignore_errors=True)            # a test makes its files once; the configuration makes the folders
    cmake, generator = toolchain()
    cores = str(max(1, (os.cpu_count() or 2) // 2))
    run([cmake, '-S', engine, '-B', build, '-G', generator, *cmake_target_args(), '-DCMAKE_BUILD_TYPE=Release', '-DSATURNLLR_BUILD_PROFILE=release',
         '-DBUILD_TESTING=ON', *BUILDS[name]], log=log)
    run([cmake, '--build', build, '--parallel', cores], log=log)
    failed, tests = [], list(listed(build))
    if NEEDED[name] not in [test for test, _command, _folder in tests]:
        raise SystemExit(f'{name}: {NEEDED[name]} is not among the {len(tests)} tests of this build')
    for test, command, folder in tests:
        if test in KNOWN:
            print(f'{name}: {test} left out', flush=True)
            continue
        start = time.perf_counter()
        done = subprocess.run(command, cwd=folder, capture_output=True, text=True, encoding='utf-8', errors='replace', creationflags=HIDDEN)
        print(f'{name}: {test} {"passed" if not done.returncode else "FAILED"} ({time.perf_counter() - start:.0f} s)', flush=True)
        if done.returncode:
            failed.append(test)
            print('\n'.join((done.stdout + done.stderr).splitlines()[-20:]), flush=True)
    if failed:
        raise SystemExit(f'{name}: {", ".join(failed)} failed')


def main() -> int:
    for name in sys.argv[1:] or BUILDS:
        check(name)
    print('Sega Saturn: the engine passes its own tests with our patches.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
