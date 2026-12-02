"""The 315-5195 mapper and the picture of the Sega 16-bit boards (native/sega_arcade) checked without any ROM.

    python -B tools/sega16_selftest.py

Values worked out by hand from the registers. It says nothing of a real board; the comparison with MAME is tools/sys16_mame_compare.py.
"""
from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from retrorecomp.core import run, toolchain
from retrorecomp.platforms import build_executable, build_jobs, cmake_target_args


def main() -> int:
    project = ROOT / '.build/sega16-selftest'
    project.mkdir(parents=True, exist_ok=True)
    native = (ROOT / 'native').as_posix()
    (project / 'CMakeLists.txt').write_text(f'''cmake_minimum_required(VERSION 3.20)
project(RetroSega16 C)
set(CMAKE_C_STANDARD 11)
add_executable(checks "{native}/sega16_checks.c" "{native}/sega_arcade/sega_315_5195.c" "{native}/sega_arcade/sega16_video.c" "{native}/sega_arcade/sega_vdp18.c")
target_include_directories(checks PRIVATE "{native}/sega_arcade")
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
