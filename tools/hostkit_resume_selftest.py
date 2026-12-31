"""« Resume last session » (docs/HOST_KIT.md D38) through the host kit's real loop, ROM-free (tools/hostkit_resume/checks.c says
what is checked: the row off and on, the save at the stop and the load at the next start, a file that does not load, the
machine's refusal, the runs that never resume, a build without states, the 2 s bound, a Neo Geo mode restart).

    python -B tools/hostkit_resume_selftest.py [--output DIR]

The kit's shell is compiled as an export compiles it, around the fake machines of checks.c, and run under SDL's dummy video and
audio drivers (a hidden window, no sound device). Needs the C toolchain and the pinned static SDL2 of `.deps`; nothing is
written outside DIR (default .build/hostkit-resume-selftest). About fifteen seconds, most of them the paced frames and the bound.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from retrorecomp.hidden_runs import REAL_PADS_OFF  # noqa: E402
from tools.hostkit_capabilities_selftest import ready  # noqa: E402

# A hang, not a speed: about 15 s of paced frames and the 2 s bound; a full suite under load gets room.
HANG_SECONDS = 900


def cmake_text() -> str:
    from retrorecomp import hostkit
    native = (ROOT / 'native').as_posix()
    shell = ' '.join(f'"{native}/hostkit/{name}"' for name in hostkit.SHELL)
    return '\n'.join([
        'cmake_minimum_required(VERSION 3.21)', 'project(HostkitResume C)', 'set(CMAKE_C_STANDARD 11)',
        'set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")',
        'find_package(SDL2 CONFIG REQUIRED)',
        f'add_executable(resume "{(ROOT / "tools/hostkit_resume/checks.c").as_posix()}" {shell} '
        f'"{native}/platform_io.c" "{native}/retro_menu.c")',
        f'target_include_directories(resume PRIVATE "{native}")',
        'target_compile_definitions(resume PRIVATE _CRT_SECURE_NO_WARNINGS RRHK_SAVE_FAILED_MS=300)',
        'target_link_libraries(resume PRIVATE SDL2::SDL2-static)',
        'if(NOT MSVC)\n  target_link_libraries(resume PRIVATE m)\nendif()']) + '\n'


def run_checks(out: Path, timeout: int = HANG_SECONDS) -> tuple[int, str, float]:
    """Build in `out`, run once, return (exit code, output, seconds)."""
    from retrorecomp.core import run, toolchain
    from retrorecomp.platforms import build_executable, cmake_target_args, sdl_install
    out.mkdir(parents=True, exist_ok=True)
    (out / 'CMakeLists.txt').write_text(cmake_text(), encoding='utf-8')
    cmake, generator = toolchain()
    log = out / 'build.log'
    run([cmake, '-S', out, '-B', out / 'build', '-G', generator, *cmake_target_args(),
         f'-DCMAKE_PREFIX_PATH={sdl_install().as_posix()}'], log=log)
    run([cmake, '--build', out / 'build', '--config', 'Release', '--parallel', '4'], log=log)
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', SDL_RENDER_VSYNC='0',
               SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS='1', RETRORECOMP_HOST_TEST_UNPACED='1', **REAL_PADS_OFF)
    # The checks set these themselves, scenario by scenario; a test process's own (RETRO_RECOMP_TESTING) would make every run
    # one that never resumes.
    for name in ('RETRORECOMP_HOST_TEST_FRAMES', 'RETRORECOMP_TIMING_REPORT', 'RETRORECOMP_HOST_TEST_NO_AUDIO',
                 'RETRORECOMP_HOST_TEST_FILTER', 'RETRO_RECOMP_TESTING', 'RETRORECOMP_NO_RESUME', 'RETRORECOMP_HOST_RESUME_QUIT',
                 'RETRORECOMP_NETPLAY_PIPE'):
        env.pop(name, None)
    executable = build_executable(out / 'build', 'resume')
    shutil.rmtree(executable.parent / 'datas', ignore_errors=True)   # the preferences beside the executable: fresh
    for left in out.glob('resume-test*'):       # a run that failed or was stopped leaves its files, which would count in this one
        shutil.rmtree(left) if left.is_dir() else left.unlink()
    started = time.perf_counter()
    result = subprocess.run([str(executable)], cwd=out, env=env, capture_output=True, text=True, timeout=timeout,
                            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    seconds = time.perf_counter() - started
    shutil.rmtree(executable.parent / 'datas', ignore_errors=True)
    return result.returncode, result.stdout + result.stderr, seconds


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--output', type=Path, default=ROOT / '.build/hostkit-resume-selftest')
    args = parser.parse_args()
    reason = ready()
    if reason:
        print('skipped:', reason)
        return 0
    code, output, seconds = run_checks(args.output.resolve())
    print(f'exit {code}, {seconds:.1f} s\n{output.strip()}')
    return 1 if code else 0


if __name__ == '__main__':
    sys.exit(main())
