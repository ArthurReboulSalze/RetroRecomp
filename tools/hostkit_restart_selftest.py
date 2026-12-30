"""A game that starts itself again (docs/HOST_KIT.md D71) through the host kit's real loop, ROM-free (tools/hostkit_restart/checks.c says
what each case does): the new run begins once the files are written, with the same arguments or the one asked, where the window was, in
the same display mode, raised once; nothing is left when the first run stops on the way; nothing in a match.

    python -B tools/hostkit_restart_selftest.py [--output DIR]

The kit's shell is compiled as an export compiles it and run under SDL's dummy video and audio drivers (a hidden window, no sound
device). Needs the C toolchain and the pinned static SDL2 of `.deps`; nothing is written outside DIR (default
.build/hostkit-restart-selftest). Hidden runs cannot show a window coming to the front: that is tried by hand on a desktop.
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

from tools.hostkit_capabilities_selftest import REAL_PADS_OFF, ready  # noqa: E402

HANG_SECONDS = 60          # one case; a hang, not a speed
ARGUMENTS = ['--saves', 'a folder with spaces', 'Pokémon "x"', 'end\\']
FOLLOWED = ('same', 'argument', 'full', 'key', 'key-held', 'pairs-held', 'pad-held', 'trigger-held', 'trigger-rest', 'paused', 'edge')
CASES = (*FOLLOWED, 'gone', 'left', 'match', 'inside', 'closed') + (('refused',) if os.name == 'nt' else ())
RAISED = '[host] started again: the window is raised'
# Windows gives no leave to a process that has not run: the whole point of the gate (review B1). Error 5 is normal here: a hidden run has none to give.
NOT_READY = '(error 87)'


def cmake_text() -> str:
    from retrorecomp import hostkit
    native = (ROOT / 'native').as_posix()
    shell = ' '.join(f'"{native}/hostkit/{name}"' for name in hostkit.SHELL)
    return '\n'.join([
        'cmake_minimum_required(VERSION 3.21)', 'project(HostkitRestart C)', 'set(CMAKE_C_STANDARD 11)',
        'set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")',
        'find_package(SDL2 CONFIG REQUIRED)',
        f'add_executable(restart "{(ROOT / "tools/hostkit_restart/checks.c").as_posix()}" {shell} '
        f'"{native}/platform_io.c" "{native}/retro_menu.c")',
        f'target_include_directories(restart PRIVATE "{native}")',
        'target_compile_definitions(restart PRIVATE _CRT_SECURE_NO_WARNINGS)',
        'target_link_libraries(restart PRIVATE SDL2::SDL2-static)',
        'if(WIN32)\n  target_link_libraries(restart PRIVATE shell32)\nendif()',
        'if(NOT MSVC)\n  target_link_libraries(restart PRIVATE m)\nendif()']) + '\n'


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
    return build_executable(out / 'build', 'restart')


def environment() -> dict:
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', SDL_RENDER_VSYNC='0', SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS='1', **REAL_PADS_OFF)
    for name in [name for name in env if name.startswith(('RETRORECOMP_', 'RETRO_RECOMP_'))]:
        env.pop(name)
    return env


def play(executable: Path, folder: Path, case: str, home: Path | None = None) -> dict:
    """One case in its own folder, on its own copy of the program (in `home` when given): {'first': {...}, 'second': {...}}, each run's lines, its stderr
    under `said`; `free`: the program's file could be deleted at the end (no process of it is left)."""
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    os.makedirs(home or folder, exist_ok=True)
    program = (home or folder) / executable.name
    shutil.copy2(executable, program)
    logs = folder / 'runs.first.txt', folder / 'runs.second.txt'
    env = dict(environment(), RESTART_CASE=case, RESTART_LOG='runs')
    first = subprocess.run([str(program), *ARGUMENTS], cwd=folder, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=HANG_SECONDS,
                           creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    follows = case in FOLLOWED
    limit = time.monotonic() + (HANG_SECONDS if follows else 1.0)
    while time.monotonic() < limit and 'second end=' not in read(logs[1]):
        time.sleep(0.05)
    runs = {'first': {}, 'second': {}, 'exit': first.returncode}
    for line in (read(logs[0]) + read(logs[1])).splitlines():
        run, _, rest = line.partition(' ')
        key, _, value = rest.partition('=')
        if key == 'argument':
            runs[run].setdefault('given', []).append(value)
        else:
            runs[run][key] = value
    for run in ('first', 'second'):
        runs[run]['said'] = read(folder / f'runs.{run}')
    runs['free'] = deleted(program)
    return runs


def read(path: Path) -> str:
    try:
        return path.read_text(encoding='utf-8', errors='replace')
    except OSError:
        return ''


def deleted(program: Path, seconds: float = 5.0) -> bool:
    limit = time.monotonic() + seconds
    while True:
        try:
            os.remove(program)
            return True
        except OSError:
            if time.monotonic() > limit:
                return False
            time.sleep(0.1)


def problems(case: str, runs: dict) -> list[str]:
    """What is wrong in one case; empty when it is as written."""
    first, second, wrong = runs['first'], runs['second'], []

    def check(what: str, got, wanted):
        if got != wanted:
            wrong.append(f'{case}: {what}: {got!r}, not {wanted!r}')

    check('exit code', runs['exit'], 0)
    check('the program is free at the end', runs['free'], True)
    check('its arguments', first.get('given'), ARGUMENTS)
    follows = case in FOLLOWED
    check('a new run', bool(second.get('pid')), follows)
    check('the leave refused to a process that was not ready', NOT_READY in first['said'], False)
    if os.name == 'nt' and (follows or case in ('left', 'closed')):
        check('the new run a program of Windows before its leave', first.get('ready'), '1')
    raised = second['said'].count(RAISED) if follows else first['said'].count(RAISED)
    check('raised', raised, 1 if follows or case in ('inside', 'gone') else 0)
    if follows:
        check('the first run raised', first['said'].count(RAISED), 0)
        check('the same process', first.get('pid') == second.get('pid'), os.name != 'nt')
        check('its arguments again', second.get('given'), ['--mvs'] if case == 'argument' else ARGUMENTS)
        check('the file of the first run', second.get('before'), 'whole')
        check('a fresh start', second.get('fresh'), '1')
        check('the variable for a third run', second.get('variable'), '')
        if os.name != 'nt':
            check('the lock left open', second.get('lock'), '1')
        if case == 'full':
            check('full screen first', first.get('window', '').endswith('mode 2 full'), True)
            check('full screen again', second.get('window', '').endswith('mode 2 full'), True)
            check('its window after', second.get('window again'), '200,150 768x576 mode 0')
        elif case == 'edge':
            check('the window at the edge', first.get('window'), '-500,150 768x576 mode 0')
            check('the window again, moved inside its screen (D63)', second.get('window'), '0,150 768x576 mode 0')
        elif case not in ('pad-held', 'trigger-held', 'trigger-rest'):
            check('the window first', first.get('window'), '200,150 768x576 mode 0')
            check('the window again', second.get('window'), '200,150 768x576 mode 0')
    if case == 'inside':
        check('the window again', first.get('window'), '200,150 768x576 mode 0')
    if case == 'gone':
        check('opened as on a first start', first.get('window'), '256,192 512x384 mode 0')
    if case == 'left':
        check('stopped on the way', first.get('left'), 'yes')
    if case == 'match':
        check('asked in a match', first.get('asked'), '0')
        check('the variable', first.get('variable'), '')
    if case in ('key-held', 'pairs-held'):
        check('presses while still held', second.get('presses held'), '0')
        check('presses once let go', second.get('presses'), '1')
    if case == 'pad-held':
        check('restarts while still held', second.get('restarts held'), '0')
        check('restarts once let go', second.get('restarts'), '1')
    if case.startswith('trigger-'):
        check('the button pressed meanwhile, frames', second.get('up'), '28')
        check('the trigger held since the restart', second.get('trigger held'), '0')
        check('the trigger pulled again', second.get('trigger after'), '1')
    if case == 'closed':
        check('told to start again', first.get('sent'), '1')
        check('says so', 'closed while it was starting again' in first['said'], True)
    if case == 'refused':
        check('asked', first.get('asked'), '0')
        check('the game went on', first.get('went on'), '26')
        check('a fresh start left behind', first.get('skipped'), '0')
        check('the variable', first.get('variable'), '')
    waited = int(first.get('closed after', 0)) if case.startswith(('key', 'pairs-', 'trigger-')) else 0
    if case == 'key' and not 300 <= waited < 1000:
        wrong.append(f'key: closed after {waited} ms, not once the key was let go')
    if case == 'trigger-rest' and waited >= 1000:
        wrong.append(f'trigger-rest: closed after {waited} ms: a trigger a little open was waited for')
    if case in ('key-held', 'pairs-held', 'trigger-held') and not 1000 <= waited < 3000:
        wrong.append(f'{case}: closed after {waited} ms, not after the second it waits at most')
    return wrong


def run_checks(out: Path, only: tuple[str, ...] = ()) -> tuple[list[str], dict]:
    executable = build(out)
    found, cases = [], {}
    for case in only or CASES:
        cases[case] = play(executable, out / 'cases' / case, case)
        found += problems(case, cases[case])
    if only:
        return found, cases
    # a deep folder with accents and another alphabet
    deep = out / 'cases' / 'Épopée 東京' / 'a long name'
    cases['deep'] = play(executable, out / 'cases' / 'deep', 'argument', deep)
    found += ['deep folder: ' + text for text in problems('argument', cases['deep'])]
    shutil.rmtree(out / 'cases', ignore_errors=True)
    return found, cases


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--output', type=Path, default=ROOT / '.build/hostkit-restart-selftest')
    parser.add_argument('--only', nargs='+', choices=CASES, default=(), help='these cases alone')
    args = parser.parse_args()
    reason = ready()
    if reason:
        print('skipped:', reason)
        return 0
    found, cases = run_checks(args.output.resolve(), tuple(args.only))
    for case, runs in cases.items():
        print(case, runs)
    print('\n'.join(found) if found else f'{len(cases)} cases, nothing wrong')
    return 1 if found else 0


if __name__ == '__main__':
    sys.exit(main())
