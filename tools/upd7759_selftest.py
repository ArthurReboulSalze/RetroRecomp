"""The uPD7759 (native/upd7759) checked without any ROM: both modes, random lives cut in slices and through saved states.

    python -B tools/upd7759_selftest.py

Clocks and values worked out by hand from the states' lengths. It says nothing of a real chip.
"""
from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from retrorecomp.core import run, toolchain
from retrorecomp.platforms import build_executable, build_jobs, cmake_target_args


def main() -> int:
    project = ROOT / '.build/upd7759-selftest'
    project.mkdir(parents=True, exist_ok=True)
    native = (ROOT / 'native').as_posix()
    (project / 'CMakeLists.txt').write_text(f'''cmake_minimum_required(VERSION 3.20)
project(RetroUpd7759 C)
set(CMAKE_C_STANDARD 11)
add_executable(checks "{native}/upd7759_checks.c" "{native}/upd7759/upd7759.c")
target_include_directories(checks PRIVATE "{native}/upd7759")
target_compile_options(checks PRIVATE -Wall -Wextra)
''', encoding='utf-8', newline='\n')
    cmake, generator = toolchain()
    run([cmake, '-S', project, '-B', project / 'build', '-G', generator, *cmake_target_args()], log=project / 'build.log')
    run([cmake, '--build', project / 'build', '--config', 'Release', '--parallel', build_jobs()], log=project / 'build.log', timeout=600)
    output = run([build_executable(project / 'build', 'checks')], timeout=300)      # a failure raises, with the checks' own lines
    print(output)
    return 0 if output.rstrip().endswith('PASS') else 1


if __name__ == '__main__':
    sys.exit(main())
