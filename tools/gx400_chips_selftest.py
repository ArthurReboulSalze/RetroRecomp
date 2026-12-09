"""The VLM5030, the older sound chips and the picture of the GX400 boards (native/gx400_machine) on authored data (needs a C compiler, no ROM).

    python -B tools/gx400_chips_selftest.py

Builds `gx400_chip_checks.c` and runs it: a phrase with its frames, its end and its states, the two AY-3-8910 with their levels and their filter, the K005289, the K051649, tiles with their scroll, flips and transparency, sprites with their
order, zoom and the tiles that hide them. The models follow MAME's (licenses/konami-gx400.md): these checks keep them as they were written; whole games are
compared with MAME by tools/konami_mame_compare.py.
"""
from __future__ import annotations
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from retrorecomp.core import run, toolchain
from retrorecomp.platforms import build_executable, build_jobs, cmake_target_args


def run_checks(project: Path | None = None) -> dict:
    project = project or ROOT / '.build' / 'gx400-chips-selftest'
    project.mkdir(parents=True, exist_ok=True)
    native = (ROOT / 'native').as_posix()
    (project / 'CMakeLists.txt').write_text(f'''cmake_minimum_required(VERSION 3.20)
project(RetroGx400Chips C)
set(CMAKE_C_STANDARD 11)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
add_executable(checks "{native}/gx400_machine/gx400_chip_checks.c" "{native}/gx400_machine/gx400_video.c" "{native}/gx400_machine/vlm5030.c"
  "{native}/gx400_machine/gx400_psg.c" "{native}/ay38910/ay38910.c" "{native}/k051649/k051649.c")
target_include_directories(checks PRIVATE "{native}" "{native}/gx400_machine" "{native}/konami_machine")
''', encoding='utf-8')
    cmake, generator = toolchain()
    run([cmake, '-S', project, '-B', project / 'build', '-G', generator, *cmake_target_args()], log=project / 'build.log')
    run([cmake, '--build', project / 'build', '--config', 'Release', '--parallel', build_jobs()], log=project / 'build.log', timeout=600)
    output = run([build_executable(project / 'build', 'checks')], timeout=60)
    return {**json.loads(next(line for line in output.splitlines() if line.startswith('{'))), 'failures': [line for line in output.splitlines() if line.startswith('FAILED')]}


def main() -> int:
    result = run_checks()
    print(f'{result["passed"]} checks passed, {result["failed"]} failed', *result['failures'], sep='\n')
    return 0 if not result['failed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
