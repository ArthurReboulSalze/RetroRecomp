"""The saves of the arcade player (native/arcade_player/arcade_saves.c) with a stand-in board (needs a C compiler, no ROM).

    python -B tools/arcade_saves_selftest.py

Builds `arcade_saves_checks.c` with the writer and the shared cartridge save file, and runs it in a scratch folder: a first run and a reload, the quiet time,
a session on the host's bytes, a guest that writes nothing, the host's write back with its backup, damaged files and files of other pieces. No game runs.
"""
from __future__ import annotations
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from retrorecomp.core import run, toolchain
from retrorecomp.platforms import build_executable, build_jobs, cmake_target_args


def run_checks(project: Path | None = None) -> dict:
    project = project or ROOT / '.build' / 'arcade-saves-selftest'
    files = project / 'files'
    shutil.rmtree(files, ignore_errors=True)
    files.mkdir(parents=True)
    native = (ROOT / 'native').as_posix()
    (project / 'retro16_state_config.h').write_text('#pragma once\n#define RR16_STATE_NAME "Authored cabinet"\n'
                                                    f'#define RR16_STATE_ROM "{"0123456789abcdef" * 4}"\n', encoding='ascii')
    (project / 'CMakeLists.txt').write_text(f'''cmake_minimum_required(VERSION 3.20)
project(RetroArcadeSaves C)
set(CMAKE_C_STANDARD 11)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
add_executable(checks "{native}/arcade_player/arcade_saves_checks.c" "{native}/arcade_player/arcade_saves.c" "{native}/cart_save.c" "{native}/platform_io.c")
target_include_directories(checks PRIVATE "{native}" "${{CMAKE_CURRENT_SOURCE_DIR}}")
''', encoding='utf-8')
    cmake, generator = toolchain()
    run([cmake, '-S', project, '-B', project / 'build', '-G', generator, *cmake_target_args()], log=project / 'build.log')
    run([cmake, '--build', project / 'build', '--config', 'Release', '--parallel', build_jobs()], log=project / 'build.log', timeout=600)
    output = run([build_executable(project / 'build', 'checks'), files], timeout=60)
    return json.loads(next(line for line in output.splitlines() if line.startswith('{')))


def main() -> int:
    result = run_checks()
    print(f'{result["passed"]} checks passed, {result["failed"]} failed')
    return 0 if not result['failed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
