"""The Konami tile, sprite and sample chips of native/konami_machine/ on authored data (needs a C compiler, no ROM).

    python -B tools/konami_chips_selftest.py

Builds `konami_chip_checks.c` with the K052109, K051960, K053245, K053247, K007232, K053260, K054000, K054539 and ER5911 models and runs it: tiles with their scroll and flips, sprites with
their order, zoom, shadows and busy time, samples with their pitch, end mark and loop. The models follow MAME's (licenses/konami-machine.md):
these checks keep them as they were written; whole games are compared with MAME by tools/konami_mame_compare.py.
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
    project = project or ROOT / '.build' / 'konami-chips-selftest'
    project.mkdir(parents=True, exist_ok=True)
    native = (ROOT / 'native' / 'konami_machine').as_posix()
    (project / 'CMakeLists.txt').write_text(f'''cmake_minimum_required(VERSION 3.20)
project(RetroKonamiChips C)
set(CMAKE_C_STANDARD 11)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
add_executable(checks "{native}/konami_chip_checks.c" "{native}/k052109.c" "{native}/k051960.c" "{native}/k007232.c"
  "{native}/k053245.c" "{native}/k053260.c" "{native}/k053247.c" "{native}/k054000.c" "{native}/k054539.c" "{native}/er5911.c")
target_include_directories(checks PRIVATE "{native}")
''', encoding='utf-8')
    cmake, generator = toolchain()
    run([cmake, '-S', project, '-B', project / 'build', '-G', generator, *cmake_target_args()], log=project / 'build.log')
    run([cmake, '--build', project / 'build', '--config', 'Release', '--parallel', build_jobs()], log=project / 'build.log', timeout=600)
    output = run([build_executable(project / 'build', 'checks')], timeout=60)
    return json.loads(next(line for line in output.splitlines() if line.startswith('{')))


def main() -> int:
    result = run_checks()
    print(f'{result["passed"]} checks passed, {result["failed"]} failed')
    return 0 if not result['failed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
