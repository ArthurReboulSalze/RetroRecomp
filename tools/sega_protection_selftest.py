"""The decryption of the FD1089, the FD1094 and the MC-8123 (native/sega_arcade) and the 8051 and 8048 (native/mcs51, native/mcs48), checked without any ROM and without any real key.

    python -B tools/sega_protection_selftest.py

What a cipher must be by itself, with invented keys; sums that hold the modules where they are; small 8051 programs written by hand. It says nothing of a
real chip.
"""
from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from retrorecomp.core import run, toolchain
from retrorecomp.platforms import build_executable, build_jobs, cmake_target_args


# The FD1094 and the MC-8123 as they were when real sets were compared with MAME. The FD1089 was never run on a real set: no romset at hand holds its key.
PINNED = {'FD1094_SUM': 0x15e8af9a, 'FD1089A_OPCODES': 0xcaf5d022, 'FD1089A_DATA': 0xcb5f8b22, 'FD1089B_OPCODES': 0x92164a9a, 'FD1089B_DATA': 0x6b85c84e,
          'MC8123_OPCODES': 0xa61b92e6, 'MC8123_DATA': 0xd79617c3}


def main() -> int:
    project = ROOT / '.build/sega-protection-selftest'
    project.mkdir(parents=True, exist_ok=True)
    native = (ROOT / 'native').as_posix()
    (project / 'CMakeLists.txt').write_text(f'''cmake_minimum_required(VERSION 3.20)
project(RetroSegaProtection C)
set(CMAKE_C_STANDARD 11)
add_executable(checks "{native}/sega_protection_checks.c" "{native}/mcs51/mcs51.c" "{native}/mcs48/mcs48.c" "{native}/sega_arcade/fd1089.c"
  "{native}/sega_arcade/fd1094.c" "{native}/sega_arcade/mc8123.c")
target_compile_definitions(checks PRIVATE {' '.join(f'{name}=0x{value:08x}u' for name, value in PINNED.items())})
target_include_directories(checks PRIVATE "{native}/mcs51" "{native}/mcs48" "{native}/sega_arcade")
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
