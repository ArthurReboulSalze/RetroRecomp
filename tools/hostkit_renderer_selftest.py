"""The host kit's way out when the graphics card's renderer cannot be had (native/hostkit/shell/rrhk_main.c, open_picture_any),
ROM-free (tools/hostkit_renderer/checks.c).

    python -B tools/hostkit_renderer_selftest.py [--output DIR]

The kit's shell is compiled as an export compiles it, around a fake machine, and started once per case under SDL's offscreen or
dummy video driver (a hidden window, thirty frames, no sound device). The test hooks of a hidden-window run refuse renderers:
  - plain: nothing refused, the game runs;
  - accelerated: the accelerated renderer refused (a CRT look asked): the software renderer, the software notice, the log line
    with SDL's error, and no CRT pass asked of the software renderer;
  - retry: every renderer of the first driver (dummy) refused, the next driver named (offscreen): the game runs there on the
    renderer the plain case had (OpenGL where offscreen has EGL, else software and its notice), the log says which driver;
  - none: every renderer refused and no driver to try: the kit stops with a log line that says so (what the player had before
    as a silent close).
Needs the C toolchain and the pinned static SDL2 of `.deps`; nothing is written outside DIR (default
.build/hostkit-renderer-selftest). A few seconds.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

REAL_PADS_OFF = {name: '0' for name in ('SDL_JOYSTICK_HIDAPI', 'SDL_JOYSTICK_RAWINPUT', 'SDL_XINPUT_ENABLED',
                                        'SDL_JOYSTICK_WGI', 'SDL_DIRECTINPUT_ENABLED')}
HANG_SECONDS = 120
SOFTWARE_LINE = "[host] no graphics acceleration: SDL's software renderer scales the picture on the CPU (fallback)"
CASES = {
    'plain': {'SDL_VIDEODRIVER': 'offscreen'},
    'accelerated': {'SDL_VIDEODRIVER': 'offscreen', 'RETRORECOMP_HOST_TEST_RENDERER_FAIL': 'accelerated',
                    'RETRORECOMP_HOST_TEST_FILTER': '4'},
    'retry': {'SDL_VIDEODRIVER': 'dummy', 'RETRORECOMP_HOST_TEST_RENDERER_FAIL': 'all',
              'RETRORECOMP_HOST_TEST_RETRY_DRIVER': 'offscreen'},
    'none': {'SDL_VIDEODRIVER': 'offscreen', 'RETRORECOMP_HOST_TEST_RENDERER_FAIL': 'all'},
}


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
        'cmake_minimum_required(VERSION 3.21)', 'project(HostkitRenderer C)', 'set(CMAKE_C_STANDARD 11)',
        'set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")',
        'find_package(SDL2 CONFIG REQUIRED)',
        f'add_executable(renderer "{(ROOT / "tools/hostkit_renderer/checks.c").as_posix()}" {shell} '
        f'"{native}/platform_io.c" "{native}/retro_menu.c")',
        f'target_include_directories(renderer PRIVATE "{native}")',
        'target_compile_definitions(renderer PRIVATE _CRT_SECURE_NO_WARNINGS)',
        'target_link_libraries(renderer PRIVATE SDL2::SDL2-static)',
        'if(NOT MSVC)\n  target_link_libraries(renderer PRIVATE m)\nendif()']) + '\n'


def build(out: Path) -> Path:
    from retrorecomp.core import run, toolchain
    from retrorecomp.platforms import build_executable, cmake_target_args, sdl_install
    out.mkdir(parents=True, exist_ok=True)
    (out / 'CMakeLists.txt').write_text(cmake_text(), encoding='utf-8')
    cmake, generator = toolchain()
    log = out / 'build.log'
    run([cmake, '-S', out, '-B', out / 'build', '-G', generator, *cmake_target_args(),
         f'-DCMAKE_PREFIX_PATH={sdl_install().as_posix()}'], log=log)
    run([cmake, '--build', out / 'build', '--config', 'Release', '--parallel', '4'], log=log)
    return build_executable(out / 'build', 'renderer')


def run_case(executable: Path, name: str, timeout: int = HANG_SECONDS) -> tuple[dict, list[str]]:
    """One process: the JSON line of checks.c and the kit's [host] lines."""
    env = dict(os.environ, SDL_AUDIODRIVER='dummy', SDL_RENDER_VSYNC='0', RETRORECOMP_HOST_TEST_FRAMES='30',
               RETRORECOMP_HOST_TEST_UNPACED='1', **REAL_PADS_OFF)
    for key in ('SDL_VIDEODRIVER', 'SDL_RENDER_DRIVER', 'RETRORECOMP_HOST_TEST_RENDERER_FAIL',
                'RETRORECOMP_HOST_TEST_RETRY_DRIVER', 'RETRORECOMP_HOST_TEST_FILTER', 'RETRORECOMP_HOST_TEST_NO_AUDIO',
                'RETRORECOMP_TIMING_REPORT', 'RETRO_RECOMP_SETTINGS', 'RETRORECOMP_NETPLAY_PIPE'):
        env.pop(key, None)
    env.update(CASES[name])
    shutil.rmtree(executable.parent / 'datas', ignore_errors=True)    # the preferences live beside the executable
    result = subprocess.run([str(executable), name], cwd=executable.parent, env=env, capture_output=True, text=True,
                            timeout=timeout, creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    shutil.rmtree(executable.parent / 'datas', ignore_errors=True)
    rows = [line for line in result.stdout.splitlines() if line.startswith('{"case"')]
    report = json.loads(rows[-1]) if rows else {'case': name, 'exit': None, 'process': result.returncode}
    return report, [line for line in result.stderr.splitlines() if line.startswith('[host]')]


def check_cases(executable: Path) -> tuple[bool, dict]:
    results, failures = {}, []

    def expect(name: str, condition: bool, what: str) -> None:
        if not condition:
            failures.append(f'{name}: {what}')

    for name in CASES:
        report, host = run_case(executable, name)
        results[name] = {**report, 'host': host}
        text = '\n'.join(host)
        if name == 'plain':
            expect(name, report['exit'] == 0 and report['frames'] >= 30, 'the game runs')
            expect(name, report['driver'] == 'offscreen', 'on the driver asked')
            expect(name, 'video driver=offscreen' in text, 'the renderer line names the video driver')
        elif name == 'accelerated':
            expect(name, report['exit'] == 0 and report['frames'] >= 30, 'the game runs')
            expect(name, report['renderer'] == 'software', 'on the software renderer')
            expect(name, report['notice'], 'the software notice is shown')
            expect(name, 'video driver offscreen: no accelerated renderer (SDL: refused by the test run' in text,
                   'the log names the driver, the renderer asked for and SDL_GetError()')
            expect(name, SOFTWARE_LINE in text, 'the log says software rendering')
            expect(name, 'CRT look: drawn by the graphics card' not in text, 'no CRT pass on the software renderer')
        elif name == 'retry':
            expect(name, report['exit'] == 0 and report['frames'] >= 30, 'the game runs')
            # the next driver as it is untouched: the renderer of the plain case (OpenGL where it has EGL, else software)
            plain = results['plain']['renderer']
            expect(name, report['driver'] == 'offscreen' and report['renderer'] == plain, 'on the next driver')
            expect(name, report['notice'] == (plain == 'software'), 'the software notice when software, else none')
            expect(name, 'video driver dummy: no software renderer (SDL: refused by the test run' in text,
                   'both renderers of the first driver are logged')
            expect(name, '[host] no picture with the video driver dummy: trying offscreen once' in text, 'the retry is logged')
            expect(name, 'video driver=offscreen' in text, 'the renderer line names the new driver')
        else:
            expect(name, report['exit'] == 1 and report['frames'] == 0, 'the kit stops')
            expect(name, '[host] cannot open the game\'s picture (video driver offscreen): see the lines above' in text,
                   'the stop says why')
            expect(name, 'video driver offscreen: no software renderer (SDL:' in text, 'each step is logged')
    return not failures, {'failures': failures, 'cases': results}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--output', type=Path, default=ROOT / '.build/hostkit-renderer-selftest')
    args = parser.parse_args()
    reason = ready()
    if reason:
        print('skipped:', reason)
        return 0
    ok, report = check_cases(build(args.output.resolve()))
    print(json.dumps(report, indent=1))
    print('PASS' if ok else 'FAIL')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
