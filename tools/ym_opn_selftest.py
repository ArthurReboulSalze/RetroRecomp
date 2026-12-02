"""The YM3438 module (native/ym_opn) checked without any ROM: samples, states, timers, put off accesses.

    python -B tools/ym_opn_selftest.py

It compares the wrapper with the pinned ymfm it wraps and with the timer periods of the data sheet. It says nothing of a real chip.
"""
from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from retrorecomp import ym_opn
from retrorecomp.core import run, toolchain
from retrorecomp.neogeo_build import pinned_dependency
from retrorecomp.platforms import build_executable, build_jobs, cmake_target_args


def main() -> int:
    project = ROOT / '.build/ym-opn-selftest'
    project.mkdir(parents=True, exist_ok=True)
    ym_opn.stage(project, pinned_dependency('ymfm', ym_opn.REPOSITORY, ym_opn.REVISION))
    (project / 'CMakeLists.txt').write_text(f'''cmake_minimum_required(VERSION 3.20)
project(RetroYmOpn CXX)
set(CMAKE_CXX_STANDARD 14)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
{ym_opn.cmake()}add_executable(checks "{(ROOT / 'native/ym_opn_checks.cpp').as_posix()}")
target_include_directories(checks PRIVATE ymfm)
target_link_libraries(checks PRIVATE ym_opn)
''', encoding='utf-8', newline='\n')
    cmake, generator = toolchain()
    run([cmake, '-S', project, '-B', project / 'build', '-G', generator, *cmake_target_args()], log=project / 'build.log')
    run([cmake, '--build', project / 'build', '--config', 'Release', '--parallel', build_jobs()], log=project / 'build.log', timeout=1800)
    output = run([build_executable(project / 'build', 'checks')], timeout=600)      # a failure raises, with the checks' own lines
    print(output)
    return 0 if output.rstrip().endswith('PASS') else 1


if __name__ == '__main__':
    sys.exit(main())
