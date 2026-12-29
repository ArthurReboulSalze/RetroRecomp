"""A computer's fast loading (F5 held: RrhkMachine.fast_forward) through the host kit's real loop, ROM-free
(tools/hostkit_fast/checks.c says what is checked: the load runs faster than the machine, its sound is dropped, a few pictures
a second with a moving notice, then the sound and the speed of play again).

    python -B tools/hostkit_fast_selftest.py [--output DIR]

The kit's shell is compiled as an export compiles it, around the fake machine of checks.c, and run under SDL's dummy video and
audio drivers (a hidden window; a sound device that plays at its real rate and is not heard). Needs the C toolchain and the
pinned static SDL2 of `.deps`; nothing is written outside DIR (default .build/hostkit-fast-selftest). About five seconds.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from retrorecomp.hidden_runs import REAL_PADS_OFF  # noqa: E402
from tools.hostkit_capabilities_selftest import ready  # noqa: E402

# A hang, not a speed: about 5 s here, 15 s with the sound held to the machine's speed.
HANG_SECONDS = 180

# What tools/hostkit_made_up_pc.h takes from SDL, through the linker's --wrap (so not with MSVC): its clock, its screen, its sound device.
MADE_UP_PC = ('GetPerformanceFrequency', 'GetPerformanceCounter', 'GetTicks64', 'GetTicks', 'Delay', 'RenderSetVSync', 'RenderPresent',
              'OpenAudioDevice', 'CloseAudioDevice', 'PauseAudioDevice', 'LockAudioDevice', 'UnlockAudioDevice', 'ClearQueuedAudio',
              'GetQueuedAudioSize', 'QueueAudio')


def ready_made_up_pc() -> str | None:
    """Why a check on the made-up PC cannot run here, or None."""
    reason = ready()
    if reason is None:
        from retrorecomp import toolchain
        if toolchain.active() == toolchain.MSVC:
            return 'the linker has no --wrap (MSVC)'
    return reason


def wrapped(name: str, *more: str) -> str:
    """The CMake line of a check on the made-up PC; `more`: the SDL functions it wraps itself."""
    return f'target_link_options({name} PRIVATE ' + ' '.join(f'-Wl,--wrap=SDL_{function}' for function in (*MADE_UP_PC, *more)) + ')'


def cmake_text(name: str, options: str = '', instead: dict | None = None) -> str:
    """The kit's shell around tools/hostkit_<name>/checks.c (tools/hostkit_menu_pace_selftest.py too); `options`: more CMake lines; `instead`: a check's own copy of a
    file of the shell, by the name hostkit.SHELL gives it."""
    from retrorecomp import hostkit
    native = (ROOT / 'native').as_posix()
    own = {name: path.as_posix() for name, path in (instead or {}).items()}
    if not own.keys() <= set(hostkit.SHELL):
        raise ValueError(f'not files of the shell: {sorted(own.keys() - set(hostkit.SHELL))}')
    shell = ' '.join(f'"{own.get(name, f"{native}/hostkit/{name}")}"' for name in hostkit.SHELL)
    return '\n'.join([
        'cmake_minimum_required(VERSION 3.21)', 'project(HostkitChecks C)', 'set(CMAKE_C_STANDARD 11)',
        'set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")',
        'find_package(SDL2 CONFIG REQUIRED)',
        f'add_executable({name} "{(ROOT / f"tools/hostkit_{name}/checks.c").as_posix()}" {shell} '
        f'"{native}/platform_io.c" "{native}/retro_menu.c")',
        f'target_include_directories({name} PRIVATE "{native}")',
        f'target_compile_definitions({name} PRIVATE _CRT_SECURE_NO_WARNINGS)',
        f'target_link_libraries({name} PRIVATE SDL2::SDL2-static)',
        f'if(NOT MSVC)\n  target_link_libraries({name} PRIVATE m)\nendif()', options]) + '\n'


def build(out: Path, name: str = 'fast', options: str = '', instead: dict | None = None) -> Path:
    """tools/hostkit_<name>/checks.c and the kit's shell, built in `out`: the executable."""
    from retrorecomp.core import run, toolchain
    from retrorecomp.platforms import build_executable, cmake_target_args, sdl_install
    out.mkdir(parents=True, exist_ok=True)
    (out / 'CMakeLists.txt').write_text(cmake_text(name, options, instead), encoding='utf-8')
    cmake, generator = toolchain()
    log = out / 'build.log'
    run([cmake, '-S', out, '-B', out / 'build', '-G', generator, *cmake_target_args(),
         f'-DCMAKE_PREFIX_PATH={sdl_install().as_posix()}'], log=log)
    run([cmake, '--build', out / 'build', '--config', 'Release', '--parallel', '4'], log=log)
    return build_executable(out / 'build', name)


def launch(executable: Path, *arguments: str, timeout: int = HANG_SECONDS, **variables: str):
    """One hidden and silent run of it: SDL's dummy drivers, no real pad, none of the kit's test variables but `variables`."""
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', SDL_RENDER_VSYNC='0', **REAL_PADS_OFF)
    for variable in ('RETRORECOMP_HOST_TEST_UNPACED', 'RETRORECOMP_HOST_TEST_NO_AUDIO', 'RETRORECOMP_TIMING_REPORT', 'RETRORECOMP_LATE_FRAMES',
                     'RETRORECOMP_HOST_TEST_FILTER', 'RETRORECOMP_NETPLAY_PIPE', 'RETRO_RECOMP_SETTINGS', 'RETRORECOMP_TEST_REFRESH_HZ'):
        env.pop(variable, None)
    env.update(variables)
    return subprocess.run([str(executable), *arguments], cwd=executable.parent, env=env, capture_output=True, text=True, timeout=timeout,
                          creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)


def run_checks(out: Path, name: str = 'fast', options: str = '', **variables: str) -> tuple[int, str]:
    """Build in `out`, run once, return (exit code, output)."""
    executable = build(out, name, options)
    shutil.rmtree(executable.parent / 'datas', ignore_errors=True)   # the preferences beside the executable: fresh
    result = launch(executable, **{'RETRORECOMP_HOST_TEST_FRAMES': '750', **variables})
    shutil.rmtree(executable.parent / 'datas', ignore_errors=True)
    return result.returncode, result.stdout + result.stderr


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--output', type=Path, default=ROOT / '.build/hostkit-fast-selftest')
    args = parser.parse_args()
    reason = ready()
    if reason:
        print('skipped:', reason)
        return 0
    code, output = run_checks(args.output.resolve())
    print(f'exit {code}\n{output.strip()}')
    return 1 if code else 0


if __name__ == '__main__':
    sys.exit(main())
