"""A bundle's screen of covers through the host kit's real loop, ROM-free (tools/hostkit_bundle/checks.c says what is checked:
from F2, the tile before Restart and Quit, the covers and a game without one, the keys, Esc and Enter on the running game, the
choice written for the launcher and the game ended as Quit's Yes, the five languages; at a bundle's start, the screen open on the
running game with no frame run, a switch, Enter to play, Esc to « Quit? »; no tile and no screen for a single executable, a foreign
id or a damaged menu file; the window raised once after a switch, and only for a bundle's game).

    python -B tools/hostkit_bundle_selftest.py [--output DIR]

The kit's shell is compiled as an export compiles it, around a fake machine, and run under SDL's dummy video and audio drivers (a
hidden window, no sound device), the real pads hidden. Needs the C toolchain and the pinned static SDL2 of `.deps`; nothing is
written outside DIR (default .build/hostkit-bundle-selftest), where the run leaves its captures (bundle-tiles.bmp,
bundle-list.bmp, bundle-label.bmp, bundle-start.bmp, bundle-play.bmp, bundle-failed.bmp). A few seconds.
"""
from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from retrorecomp.hidden_runs import REAL_PADS_OFF  # noqa: E402,F401
from tools.hostkit_capabilities_selftest import ready  # noqa: E402,F401

HANG_SECONDS = 240
RAISED = '[host] bundle: the window of the game switched to is raised'
COVER_COLOURS = ((41, 161, 201), (201, 41, 161))   # the first and the second (running) game's covers; checks.c looks for the second


def cmake_text() -> str:
    from retrorecomp import hostkit
    native = (ROOT / 'native').as_posix()
    shell = ' '.join(f'"{native}/hostkit/{name}"' for name in hostkit.SHELL)
    return '\n'.join([
        'cmake_minimum_required(VERSION 3.21)', 'project(HostkitBundle C)', 'set(CMAKE_C_STANDARD 11)',
        'set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")',
        'find_package(SDL2 CONFIG REQUIRED)',
        f'add_executable(bundle "{(ROOT / "tools/hostkit_bundle/checks.c").as_posix()}" {shell} '
        f'"{native}/platform_io.c" "{native}/retro_menu.c")',
        f'target_include_directories(bundle PRIVATE "{native}")',
        'target_compile_definitions(bundle PRIVATE _CRT_SECURE_NO_WARNINGS)',
        'target_link_libraries(bundle PRIVATE SDL2::SDL2-static)',
        'if(NOT MSVC)\n  target_link_libraries(bundle PRIVATE m)\nendif()']) + '\n'


def identity(name: str) -> str:
    return hashlib.sha256(name.encode()).hexdigest()


def cover_bmp(colour: tuple[int, int, int], width: int = 120, height: int = 168) -> bytes:
    """A plain cover as the launcher writes them (24-bit BMP, bottom-up rows padded to four bytes)."""
    import struct
    row = bytes((colour[2], colour[1], colour[0])) * width
    row += bytes(-len(row) % 4)
    pixels = row * height
    header = struct.pack('<2sIHHI', b'BM', 54 + len(pixels), 0, 0, 54)
    info = struct.pack('<IiiHHIIiiII', 40, width, height, 1, 24, 0, len(pixels), 2835, 2835, 0, 0)
    return header + info + pixels


def run_checks(out: Path, timeout: int = HANG_SECONDS) -> tuple[int, str, float]:
    """Build in `out`, run the eleven cases, return (first failing exit code or 0, output, seconds)."""
    from retrorecomp.bundle_format import MENU_HEADER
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
               SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS='1', **REAL_PADS_OFF)
    for name in [name for name in env if name.startswith(('RETRORECOMP_HOST_TEST', 'RETRO_RECOMP_BUNDLE', 'RETRO_RECOMP_HOME'))]:
        env.pop(name, None)
    executable = build_executable(out / 'build', 'bundle')
    games = [identity(name) for name in ('one', 'two', 'three')]
    menu = out / 'menü dir' / 'menu.txt'                       # a folder name beyond ASCII, as a player's may be
    menu.parent.mkdir(parents=True, exist_ok=True)
    menu.write_text(f'{MENU_HEADER}\nMon coffret é\n' + ''.join(f'{g}\tJeu {n} é\n' for n, g in zip((1, 2, 3), games)),
                    encoding='utf-8', newline='\n')
    covers = menu.parent / 'covers'                             # the launcher writes them beside the menu file
    covers.mkdir(exist_ok=True)
    for game, colour in zip(games, COVER_COLOURS):              # the third game has none: its label is drawn
        (covers / f'{game}.bmp').write_bytes(cover_bmp(colour))
    damaged = menu.with_name('damaged.txt')
    damaged.write_text('RRBUNDLE-MENU 9\nx\n' + ''.join(f'{g}\tJeu\n' for g in games), encoding='utf-8', newline='\n')
    home = out / 'home'                                         # the bundle's folder, as the launcher names it
    home.mkdir(parents=True, exist_ok=True)
    cases = [['home', str(home)], ['bundle', str(menu), games[1], 'offered', games[2]],
             ['bundle', str(menu), games[1], 'start-switch', games[2]], ['bundle', str(menu), games[1], 'start-play'],
             ['bundle', str(menu), games[1], 'start-quit'], ['bundle', str(menu), games[1], 'start-keys', games[2]],
             ['bundle', str(menu), games[1], 'start-fail'], ['bundle', str(menu), games[1], 'quit-keys'], ['plain'],
             ['bundle', str(menu), identity('not listed'), 'refused'], ['bundle', str(damaged), games[1], 'refused']]
    started, code, output = time.perf_counter(), 0, []
    for case in cases:
        shutil.rmtree(executable.parent / 'datas', ignore_errors=True)
        name = case[3] if len(case) > 3 else case[0]
        run_env = dict(env)
        if name in ('offered', 'start-switch', 'start-play', 'start-quit', 'start-keys', 'start-fail', 'quit-keys'):
            run_env['RETRO_RECOMP_HOME'] = str(home)                        # where the launcher keeps the game's files
        if name.startswith('start') or name in ('quit-keys', 'plain', 'refused'):
            run_env['RETRO_RECOMP_BUNDLE_START'] = '1'                      # a single executable or a refused file ignores it
        if name in ('offered', 'plain', 'refused'):
            run_env['RETRO_RECOMP_BUNDLE_RAISE'] = '1'                      # raised for a bundle's game only
        blocked = menu.with_name(menu.name + '.choice.part')          # a folder where the choice is staged: it cannot be written
        if name == 'start-fail':
            blocked.mkdir(exist_ok=True)
        try:
            result = subprocess.run([str(executable), *case], cwd=out, env=run_env, capture_output=True, text=True, timeout=timeout,
                                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
        finally:
            if blocked.is_dir():
                blocked.rmdir()
        said = f'{result.stdout}{result.stderr}'
        output.append(f'{case[0]} {case[3] if len(case) > 3 else ""}: exit {result.returncode}\n{said}')
        raised = said.count(RAISED)
        if case[0] != 'home' and raised != (1 if name == 'offered' else 0):
            output.append(f'FAIL: the window raised {raised} times in the case {name}')
            code = code or 1
        code = code or result.returncode
    shutil.rmtree(executable.parent / 'datas', ignore_errors=True)
    return code, '\n'.join(output), time.perf_counter() - started


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--output', type=Path, default=ROOT / '.build/hostkit-bundle-selftest')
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
