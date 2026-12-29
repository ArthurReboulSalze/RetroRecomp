"""The pieces we wrote again for PSXRecomp from the public hardware documentation (native/psxr_machine/clean): no ROM, no engine, no window.

    python -B tools/psxr_clean_selftest.py [--output DIR]

Each header has its own test (tools/psxr_clean), written with it: what the piece must answer, worked out another way. It is compiled as C and as C++, since the engine takes it
in both, with every warning an error, and has to end with 0."""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
TESTS, HEADERS = ROOT / 'tools' / 'psxr_clean', ROOT / 'native' / 'psxr_machine' / 'clean'


def ready() -> str | None:
    """Why the check cannot run here, or None."""
    try:
        from retrorecomp.core import toolchain
        toolchain()
    except Exception as error:      # no compiler in this installation
        return f'no C toolchain: {error}'
    return None


def built(out: Path) -> dict[str, Path]:
    """The tests by name, `<piece>-c` and `<piece>-cpp`."""
    from retrorecomp.core import run, toolchain
    from retrorecomp.platforms import build_executable, cmake_target_args
    names, lines = [], ['cmake_minimum_required(VERSION 3.24)', 'project(PsxrClean C CXX)', 'set(CMAKE_C_STANDARD 11)', 'set(CMAKE_CXX_STANDARD 17)', 'add_compile_options(-Wall -Wextra -Werror)']
    for source in sorted(TESTS.glob('*.c')):
        (out / (source.stem + '.cpp')).write_text(f'#include "{source.as_posix()}"\n', encoding='utf-8')
        for kind, given in (('c', source), ('cpp', out / (source.stem + '.cpp'))):
            name = f'{source.stem.removeprefix("psxr_")}-{kind}'
            names.append(name)
            lines += [f'add_executable({name} "{given.as_posix()}")', f'target_include_directories({name} PRIVATE "{HEADERS.as_posix()}")']
    (out / 'CMakeLists.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    cmake, generator = toolchain()
    run([cmake, '-S', out, '-B', out / 'build', '-G', generator, *cmake_target_args(), '-DCMAKE_BUILD_TYPE=Release'], log=out / 'build.log')
    run([cmake, '--build', out / 'build', '--config', 'Release'], log=out / 'build.log')
    return {name: build_executable(out / 'build', name) for name in names}


def played(out: Path) -> dict[str, tuple[int, str]]:
    """How each test ended, and its last words."""
    hidden = getattr(subprocess, 'CREATE_NO_WINDOW', 0) | getattr(subprocess, 'BELOW_NORMAL_PRIORITY_CLASS', 0)
    found = {}
    for name, program in built(out).items():
        done = subprocess.run([str(program)], capture_output=True, text=True, timeout=600, creationflags=hidden)
        found[name] = done.returncode, ((done.stdout + done.stderr).strip().splitlines() or [''])[-1]
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--output', type=Path, default=ROOT / '.build' / 'psxr-clean-selftest')
    out = parser.parse_args().output.resolve()
    if reason := ready():
        print('not run:', reason)
        return 2
    out.mkdir(parents=True, exist_ok=True)
    found = played(out)
    for name, (code, said) in found.items():
        print(f'{name:14} {"ok" if not code else f"WRONG (exit {code})"}  {said}')
    return int(any(code for code, _ in found.values()))


if __name__ == '__main__':
    raise SystemExit(main())
