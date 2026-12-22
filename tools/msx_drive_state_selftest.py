"""The drive in an MSX quick state of a game of several disks (native/msx_machine/msx_state_file.inc; needs a C compiler).

    python -B tools/msx_drive_state_selftest.py

Builds `native/msx_machine/msx_drive_state_checks.c` with the disk controller and runs it: a state saved with one disk of the set in
drive A and loaded with another in puts its own disk back and writes its bytes on that disk only; a damaged state, or one of
another build, leaves the player's disk in and every disk as it was. A match's state (msx_snapshot.inc) loaded after a disk was
first written puts that disk back as the run, or the match, began. Asking for the save image (session_save) changes no disk, however much
was rewritten; a match on disks too large to share plays the original ones. No ROM, no game.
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
    project = project or ROOT / '.build' / 'msx-drive-state-selftest'
    project.mkdir(parents=True, exist_ok=True)
    native = (ROOT / 'native').as_posix()
    (project / 'CMakeLists.txt').write_text(f'''cmake_minimum_required(VERSION 3.20)
project(RetroMsxDriveState C)
set(CMAKE_C_STANDARD 11)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
add_executable(checks "{native}/msx_machine/msx_drive_state_checks.c" "{native}/msx_machine/msx_fdc.c" "{native}/platform_io.c")
target_include_directories(checks PRIVATE "{native}/msx_machine" "{native}")
''', encoding='utf-8')
    cmake, generator = toolchain()
    run([cmake, '-S', project, '-B', project / 'build', '-G', generator, *cmake_target_args()], log=project / 'build.log')
    run([cmake, '--build', project / 'build', '--config', 'Release', '--parallel', build_jobs()], log=project / 'build.log', timeout=600)
    output = run([build_executable(project / 'build', 'checks')], timeout=60, cwd=project / 'build')
    return json.loads(next(line for line in output.splitlines() if line.startswith('{')))


def main() -> int:
    result = run_checks()
    print(f'{result["passed"]} checks passed, {result["failed"]} failed')
    return 0 if not result['failed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
