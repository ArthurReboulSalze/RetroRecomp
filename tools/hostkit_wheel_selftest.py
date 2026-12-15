"""Wheels and pedals through the host kit's real loop (native/hostkit/shell/rrhk_wheel.inc, docs/HOST_KIT.md D40), ROM-free
(tools/hostkit_wheel/checks.c, which lists its cases).

    python -B tools/hostkit_wheel_selftest.py [--output DIR]

The kit's shell is compiled as an export compiles it, around a fake machine. It runs under SDL's offscreen driver (a hidden window,
no sound device) with SDL virtual joysticks: a gamepad, a wheel SDL has no mapping for, pedals of their own. No real wheel takes part:
what a model gives, and how the steering feels, is for a player who has one.
Needs the C toolchain and the pinned static SDL2 of `.deps`; nothing is written outside DIR (default
.build/hostkit-wheel-selftest). Half a minute.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

REAL_PADS_OFF = {name: '0' for name in ('SDL_JOYSTICK_HIDAPI', 'SDL_JOYSTICK_RAWINPUT', 'SDL_XINPUT_ENABLED',
                                        'SDL_JOYSTICK_WGI', 'SDL_DIRECTINPUT_ENABLED')}
HANG_SECONDS = 120
FRAMES = {'digital': 1200, 'damaged': 60, 'again': 120, 'combined': 600, 'sticks': 700, 'trigger': 520, 'script': 60}      # frames a case may run
KEPT = ('damaged', 'again')      # start with the preferences of the case « digital »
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
        'cmake_minimum_required(VERSION 3.21)', 'project(HostkitWheel C)', 'set(CMAKE_C_STANDARD 11)',
        'set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")',
        'find_package(SDL2 CONFIG REQUIRED)',
        f'add_executable(wheel "{(ROOT / "tools/hostkit_wheel/checks.c").as_posix()}" {shell} '
        f'"{native}/platform_io.c" "{native}/retro_menu.c")',
        f'target_include_directories(wheel PRIVATE "{native}")',
        'target_compile_definitions(wheel PRIVATE _CRT_SECURE_NO_WARNINGS)',
        'target_link_libraries(wheel PRIVATE SDL2::SDL2-static)',
        'if(NOT MSVC)\n  target_link_libraries(wheel PRIVATE m ${CMAKE_DL_LIBS})\nendif()']) + '\n'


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
    return build_executable(out / 'build', 'wheel')


def run_case(executable: Path, name: str, timeout: int = HANG_SECONDS) -> tuple[dict, list[str], str]:
    """One process: the JSON line of checks.c, the kit's [host] lines and the base file it left."""
    env = dict(os.environ, SDL_AUDIODRIVER='dummy', SDL_VIDEODRIVER='offscreen', SDL_RENDER_VSYNC='0',
               RETRORECOMP_HOST_TEST_FRAMES=str(FRAMES[name]), RETRORECOMP_HOST_TEST_NO_AUDIO='1', RETRORECOMP_HOST_TEST_UNPACED='1', **REAL_PADS_OFF)
    if name == 'script':        # a test run's script plays a pedal cabinet with the right stick: up, then down
        script = executable.parent / 'script.txt'
        script.write_text('0 1 - 100 0 0 -20000\n30 1 - 0 0 0 10000\n', encoding='ascii')
        env['RETRORECOMP_HOST_TEST_INPUT'] = str(script)
    else:
        env.pop('RETRORECOMP_HOST_TEST_INPUT', None)
    for key in ('SDL_RENDER_DRIVER', 'RETRORECOMP_HOST_TEST_RENDERER_FAIL', 'RETRORECOMP_HOST_TEST_RETRY_DRIVER',
                'RETRORECOMP_HOST_TEST_FILTER', 'RETRORECOMP_TIMING_REPORT', 'RETRO_RECOMP_SETTINGS', 'RETRORECOMP_NETPLAY_PIPE'):
        env.pop(key, None)
    datas = executable.parent / 'datas'
    if name not in KEPT:
        shutil.rmtree(datas, ignore_errors=True)    # the preferences live beside the executable
    base = datas / 'Retro-Recomp.ini'
    kept = base.read_bytes() if name == 'damaged' and base.exists() else None
    if kept:        # the wheel's axis is one it does not have, resting far from 0
        base.write_bytes(re.sub(rb'(?m)^(steer\s*=\s*\w{32}) .*?(\r?)$', rb'\1 200 -20000 30000\2', kept))
    result = subprocess.run([str(executable), name], cwd=executable.parent, env=env, capture_output=True, text=True,
                            timeout=timeout, creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    damaged = kept is not None and b' 200 -20000 30000' in base.read_bytes()
    if kept:
        base.write_bytes(kept)
    settings = base.read_text(encoding='utf-8', errors='replace') if base.exists() else ''
    rows = [line for line in result.stdout.splitlines() if line.startswith('{"case"')]
    if name == 'damaged' and not damaged:
        rows = []       # nothing was tested
    report = json.loads(rows[-1]) if rows else {'case': name, 'exit': None, 'process': result.returncode,
                                                'stderr': result.stderr[-1500:]}
    return report, [line for line in result.stderr.splitlines() if line.startswith('[host]')], settings


def check_cases(executable: Path) -> tuple[bool, dict]:
    results, failures = {}, []

    def expect(name: str, condition: bool, what: str) -> None:
        if not condition:
            failures.append(f'{name}: {what}')

    for name in FRAMES:
        report, host, settings = run_case(executable, name)
        results[name] = {**report, 'host': host}
        text = '\n'.join(host)
        expect(name, report.get('exit') == 0, 'the game ran to its test frames')
        expect(name, report.get('failures') == 0 and report.get('checks', 0) > 0, f'the checks in the loop: {report.get("failed")}')
        if name in ('digital', 'combined', 'sticks'):
            expect(name, '[host] wheel and pedals of player 1: wheel accelerator brake' in text, 'the set-up is logged')
            expect(name, '[Wheel.' in settings and 'steer' in settings, 'the set-up is kept in the base file')
        elif name == 'trigger':
            expect(name, '[host] wheel and pedals of player 1: accelerator brake' in text, 'two pedals without a wheel')
            expect(name, report.get('step', 0) >= 11, f'the learned trigger pedal after « Fit the picture » was reached (step {report.get("step")})')
    return not failures, {'failures': failures, 'cases': results}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--output', type=Path, default=ROOT / '.build/hostkit-wheel-selftest')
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
