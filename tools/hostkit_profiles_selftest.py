"""Custom settings per game (docs/HOST_KIT.md D36) through the host kit's real start, ROM-free (tools/hostkit_profiles/checks.c
says what is checked).

    python -B tools/hostkit_profiles_selftest.py [--output DIR]

The kit's shell is compiled as an export compiles it, around a fake machine of checks.c, and started several times under SDL's
dummy video and audio drivers (a hidden window, eight frames each): no variable, a profile, base-only changes, a missing
profile, an unwritable one, one deleted during play, refused names, a multiplayer session. Needs the C toolchain and the
pinned static SDL2 of `.deps`; nothing is written outside DIR (default .build/hostkit-profiles-selftest). A few seconds.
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

# Only SDL's virtual devices: a real pad plugged into the computer would join the enumeration.
REAL_PADS_OFF = {name: '0' for name in ('SDL_JOYSTICK_HIDAPI', 'SDL_JOYSTICK_RAWINPUT', 'SDL_XINPUT_ENABLED',
                                        'SDL_JOYSTICK_WGI', 'SDL_DIRECTINPUT_ENABLED')}
# A hang, not a speed: about two seconds on a quiet PC.
HANG_SECONDS = 240


def ready() -> str | None:
    """Why the check cannot run here (no compiler, no SDL build), or None."""
    try:
        from retrorecomp.core import toolchain
        toolchain()
    except Exception as error:      # no compiler in this installation
        return f'no C toolchain: {error}'
    from retrorecomp.platforms import sdl_install_current
    if not sdl_install_current():
        return 'the pinned static SDL2 is not built (.deps/SDL)'
    return None


def cmake_text() -> str:
    from retrorecomp import hostkit
    native = (ROOT / 'native').as_posix()
    shell = ' '.join(f'"{native}/hostkit/{name}"' for name in hostkit.SHELL)
    return '\n'.join([
        'cmake_minimum_required(VERSION 3.21)', 'project(HostkitProfiles C)', 'set(CMAKE_C_STANDARD 11)',
        'set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")',
        'find_package(SDL2 CONFIG REQUIRED)',
        f'add_executable(profiles "{(ROOT / "tools/hostkit_profiles/checks.c").as_posix()}" {shell} '
        f'"{native}/platform_io.c" "{native}/retro_menu.c")',
        f'target_include_directories(profiles PRIVATE "{native}")',
        'target_compile_definitions(profiles PRIVATE _CRT_SECURE_NO_WARNINGS)',
        'target_link_libraries(profiles PRIVATE SDL2::SDL2-static)',
        'if(NOT MSVC)\n  target_link_libraries(profiles PRIVATE m)\nendif()']) + '\n'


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
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', SDL_RENDER_VSYNC='0', RETRORECOMP_HOST_TEST_UNPACED='1', **REAL_PADS_OFF)
    for name in ('RETRORECOMP_HOST_TEST_FRAMES', 'RETRORECOMP_TIMING_REPORT', 'RETRORECOMP_HOST_TEST_NO_AUDIO',
                 'RETRORECOMP_HOST_TEST_FILTER', 'RETRO_RECOMP_SETTINGS', 'RETRORECOMP_NETPLAY_PIPE'):
        env.pop(name, None)
    executable = build_executable(out / 'build', 'profiles')
    # The preferences live beside the executable: each run starts from nothing.
    shutil.rmtree(executable.parent / 'datas', ignore_errors=True)
    started = time.perf_counter()
    result = subprocess.run([str(executable)], cwd=out, env=env, capture_output=True, text=True, timeout=timeout,
                            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    seconds = time.perf_counter() - started
    problems = copy_problems(executable.parent / 'datas')
    shutil.rmtree(executable.parent / 'datas', ignore_errors=True)
    output = result.stdout + result.stderr + ''.join(f'\nFAIL copy: {problem}' for problem in problems)
    return result.returncode or (1 if problems else 0), output, seconds


def copy_problems(datas: Path) -> list[str]:
    """The copies the game's F2 switch made (datas/copy-made-N.ini, from copy-base-N.ini) against the converter's own copy of the
    same base file (game_profiles.profile_text): the same body, unit for unit, in the same encoding; only the header differs (the
    game writes schema, enabled and created_by). An empty list: they agree."""
    from retrorecomp import game_profiles
    problems, pairs = [], sorted(datas.glob('copy-base-*.ini'))
    if not pairs:
        return ['no copy was left to compare']
    for source in pairs:
        made = source.with_name(source.name.replace('copy-base-', 'copy-made-'))
        if not made.is_file():
            problems.append(f'{made.name} missing')
            continue
        text, encoding = game_profiles._decode(source.read_bytes())
        game_text, game_encoding = game_profiles._decode(made.read_bytes())
        newline = '\r\n' if '\r\n' in text or (not text and os.name == 'nt') else '\n'
        header = newline.join(('[Retro-Recomp.Profile]', 'schema=1', 'enabled=1', 'created_by=game', '')) + newline
        expected = header + game_profiles.strip_base_only(text)
        if game_encoding != encoding:
            problems.append(f'{made.name}: {game_encoding}, the base file is {encoding}')
        elif game_text != expected:
            problems.append(f'{made.name}: {game_text!r} != {expected!r}')
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--output', type=Path, default=ROOT / '.build/hostkit-profiles-selftest')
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
