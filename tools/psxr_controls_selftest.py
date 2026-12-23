"""The keyboard of a game on PSXRecomp, from Windows to the pad its engine reads: no ROM, no engine, no visible window.

    python -B tools/psxr_controls_selftest.py [--output DIR]

The game's own main (native/psxr_machine/psxr_main.c) and the host kit, built as a conversion builds them (psxr_window), over a console that
does nothing (tools/psxr_controls/engine.c), and linked as the game is. Its --input-check posts the key of each control of both pads to the hidden window, as Windows
gives a key to a window, and reads the word the engine was handed. Built a second time with an engine that loses Cross, which the check must
see. Windows only, as this core is."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
HEADERS = ('execution_counts.h', 'gpu.h', 'memcard.h', 'psx_video_timing.h', 'sio.h', 'spu.h')


def ready() -> str | None:
    """Why the check cannot run here, or None."""
    if os.name != 'nt':
        return 'this core is built on Windows only'
    try:
        from retrorecomp.core import toolchain
        toolchain()
    except Exception as error:      # no compiler in this installation
        return f'no C toolchain: {error}'
    from retrorecomp.platforms import sdl_install_current
    return None if sdl_install_current() else 'the pinned static SDL2 is not built (.deps/SDL)'


def build(out: Path) -> dict[str, Path]:
    """The two games: `whole`, and `broken`, whose engine loses Cross."""
    from retrorecomp import psxr_window
    from retrorecomp.core import run, toolchain
    from retrorecomp.platforms import build_executable, cmake_target_args, sdl_install
    include = out / 'engine' / 'runtime' / 'include'
    include.mkdir(parents=True, exist_ok=True)
    for name in HEADERS:
        (include / name).write_text('#include "engine.h"\n', encoding='ascii')
    fake, sdl = ROOT / 'tools' / 'psxr_controls', sdl_install()
    shutil.copyfile(fake / 'engine.h', include / 'engine.h')
    for name in ('game.toml', 'bios.bin'):
        (out / name).write_bytes(b'not read')
    window = psxr_window.stage(out, title='Controls', identity='c0' * 32, config=out / 'game.toml', bios=out / 'bios.bin')
    lines = ['cmake_minimum_required(VERSION 3.20)', 'project(PsxrControls C)', 'set(CMAKE_C_STANDARD 11)', 'find_package(SDL2 CONFIG REQUIRED)',
             f'set(PSXRECOMP_ROOT "{(out / "engine").as_posix()}")']
    for target in ('whole', 'broken'):
        lines += [f'add_executable({target} "{(fake / "engine.c").as_posix()}")',
                  f'target_include_directories({target} PRIVATE "${{PSXRECOMP_ROOT}}/runtime/include")',
                  f'target_link_libraries({target} PRIVATE SDL2::SDL2-static)']
    lines += [*(line for line in psxr_window.cmake(window, sdl, 'whole', checked=False) if not line.startswith('set_property(')),       # the engine's main.cpp is not here
              *(line.replace('(whole ', '(broken ') for line in psxr_window.cmake(window, sdl, 'whole', checked=False) if '(whole ' in line), 'target_compile_definitions(broken PRIVATE RR_BREAK_CROSS)']
    (out / 'CMakeLists.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    cmake, generator = toolchain()
    log = out / 'build.log'
    run([cmake, '-S', out, '-B', out / 'build', '-G', generator, *cmake_target_args(), f'-DCMAKE_PREFIX_PATH={sdl.as_posix()}'], log=log)
    run([cmake, '--build', out / 'build', '--config', 'Release', '--parallel', '4'], log=log)
    return {name: build_executable(out / 'build', name) for name in ('whole', 'broken')}


def check(out: Path) -> dict:
    """{'whole': the conversion's own answer, 'broken': what it refuses}."""
    from retrorecomp import psxr_conversion
    from retrorecomp.core import ConversionError
    games = build(out)
    for name in games:
        shutil.rmtree(out / f'run-{name}', ignore_errors=True)
    answer = {'whole': psxr_conversion.input_check(games['whole'], out / 'run-whole'),
              'log': next((out / 'run-whole').rglob('controls.txt')).read_text(encoding='utf-8')}
    try:
        psxr_conversion.input_check(games['broken'], out / 'run-broken')
        answer['broken'] = ''
    except ConversionError as error:
        answer['broken'] = str(error)
    return answer


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--output', type=Path, default=ROOT / '.build/psxr-controls-selftest')
    out = parser.parse_args().output.resolve()
    reason = ready()
    if reason:
        print(f'SKIP: {reason}')
        return 0
    answer = check(out)
    print('\n'.join(f'{name}: {said}' for name, said in answer.items()))
    return 0 if 'Cross' in answer['broken'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
