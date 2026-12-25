"""A key of the machine on a control of the pad (docs/HOST_KIT.md D48) through the host kit's real loop, ROM-free
(tools/hostkit_padkeys/checks.c says what is checked).

    python -B tools/hostkit_padkeys_selftest.py [--output DIR]

The kit's shell is compiled as an export compiles it, around a fake computer, and run four times with virtual game controllers under SDL's dummy
video and audio drivers (a hidden window, no sound device): on a preferences file of 1.12.1, on the pad-keys.cfg that run wrote, on a damaged one, and
as a machine without a keyboard. Then the inputs of the computers' own adapters, each with stubs for its machine (tools/hostkit_padkeys/adapters.c): every key of
its table presses, from a pad, what the same key typed does. Needs the C toolchain and the pinned static SDL2 of `.deps`; nothing is written outside DIR (default
.build/hostkit-padkeys-selftest), where two captures of the window are left (padkeys-page.bmp, padkeys-grid.bmp)."""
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

# A hang, not a speed: the same bound as the other host kit self-tests, so a full suite under load does not fail on time alone.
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


# The computers' adapters and where their headers are; the ST's and the X68000's frontends need libretro.h (the pinned Geolith checkout); the X68000's own
# adapter is checked by tests/test_x68000_controls.py, inside its frontend.
ADAPTERS = {'zxs': ('zxs_machine', 'ay38910'), 'msx': ('msx_machine', 'tms9918', 'ay38910', 'ym_opl', 'k051649'), 'cpc': ('cpc_machine', 'ay38910', 'upd765'),
            'amiga': ('amiga_machine',), 'amiga_cd32': ('amiga_machine',), 'atarist': ('atarist_machine',), 'c64': ('c64_machine',),
            'cd32player': ('amiga_machine',), 'cdtv': ('amiga_machine',)}
LIBRETRO = ROOT / '.deps/geolith-libretro/deps/libretro-common/include'


def adapters() -> list[str]:
    return [name for name in ADAPTERS if name != 'atarist' or (LIBRETRO / 'libretro.h').is_file()]


def cmake_text() -> str:
    from retrorecomp import hostkit
    native = (ROOT / 'native').as_posix()
    shell = ' '.join(f'"{native}/hostkit/{name}"' for name in hostkit.SHELL)
    return '\n'.join([
        'cmake_minimum_required(VERSION 3.21)', 'project(HostkitPadkeys C)', 'set(CMAKE_C_STANDARD 11)',
        'set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")',
        'find_package(SDL2 CONFIG REQUIRED)',
        f'add_library(kit OBJECT {shell} "{native}/platform_io.c" "{native}/retro_menu.c")',
        f'target_include_directories(kit PRIVATE "{native}")',
        'target_compile_definitions(kit PRIVATE _CRT_SECURE_NO_WARNINGS)',
        'target_link_libraries(kit PRIVATE SDL2::SDL2-static)',
        f'add_executable(padkeys "{(ROOT / "tools/hostkit_padkeys/checks.c").as_posix()}" $<TARGET_OBJECTS:kit>)',
        f'target_include_directories(padkeys PRIVATE "{native}")',
        'target_compile_definitions(padkeys PRIVATE _CRT_SECURE_NO_WARNINGS)',
        'target_link_libraries(padkeys PRIVATE SDL2::SDL2-static)',
        'if(NOT MSVC)\n  target_link_libraries(padkeys PRIVATE m)\nendif()',
        *(line for name in adapters() for line in adapter_target(native, name))]) + '\n'


def adapter_target(native: str, name: str) -> list[str]:
    source, target = (ROOT / 'tools/hostkit_padkeys/adapters.c').as_posix(), f'adapter_{name}'
    defines = 'PADKEYS_AMIGA PADKEYS_CD32' if name == 'amiga_cd32' else f'PADKEYS_{name.upper()}'     # a CD32 install's table
    folders = ' '.join(f'"{folder}"' for folder in (native, f'{native}/hostkit/adapters', *(f'{native}/{part}' for part in ADAPTERS[name]),
                                                    *([LIBRETRO.as_posix()] if name == 'atarist' else ())))
    return [f'add_library({target}_unused OBJECT "{source}")',
            f'target_compile_definitions({target}_unused PRIVATE PADKEYS_UNUSED {defines})',
            f'add_executable({target} "{source}" $<TARGET_OBJECTS:kit> $<TARGET_OBJECTS:{target}_unused>)',
            f'target_include_directories({target} PRIVATE {folders})',
            f'target_compile_definitions({target} PRIVATE _CRT_SECURE_NO_WARNINGS {defines})',
            f'target_link_libraries({target} PRIVATE SDL2::SDL2-static)',
            f'if(MSVC)\n  target_compile_options({target} PRIVATE /w)\nelse()\n  target_compile_options({target} PRIVATE -w)\n'
            f'  target_link_libraries({target} PRIVATE m)\nendif()']


def run_checks(out: Path, timeout: int = HANG_SECONDS) -> tuple[int, str, float]:
    """Build in `out`, run once, return (exit code, output, seconds)."""
    from retrorecomp.core import run, toolchain
    from retrorecomp.platforms import build_executable, cmake_target_args, sdl_install
    from tools.hostkit_capabilities_selftest import REAL_PADS_OFF
    out.mkdir(parents=True, exist_ok=True)
    (out / 'CMakeLists.txt').write_text(cmake_text(), encoding='utf-8')
    cmake, generator = toolchain()
    log = out / 'build.log'
    run([cmake, '-S', out, '-B', out / 'build', '-G', generator, *cmake_target_args(),
         f'-DCMAKE_PREFIX_PATH={sdl_install().as_posix()}'], log=log)
    run([cmake, '--build', out / 'build', '--config', 'Release', '--parallel', '4'], log=log)
    # Only SDL's virtual controllers: a real pad plugged into the computer would take player 1's slot.
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', SDL_RENDER_VSYNC='0',
               SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS='1', RETRORECOMP_HOST_TEST_UNPACED='1', **REAL_PADS_OFF)
    for name in ('RETRORECOMP_HOST_TEST_FRAMES', 'RETRORECOMP_TIMING_REPORT', 'RETRORECOMP_HOST_TEST_NO_AUDIO',
                 'RETRORECOMP_HOST_TEST_FILTER'):
        env.pop(name, None)
    executable = build_executable(out / 'build', 'padkeys')
    datas, keys = executable.parent / 'datas', out / 'pad-keys.cfg'
    shutil.rmtree(datas, ignore_errors=True)
    keys.unlink(missing_ok=True)
    # What a player of 1.12.1 had: Fire moved to Y and to the F key, the quick save on LB.
    datas.mkdir()
    (datas / 'Retro-Recomp.ini').write_text('[TestKeys]\np0_pad4=3\np0_key4=9\n[TestKeys.Options]\nquick_save_pad=512\n', encoding='utf-8')
    code, text, started = 0, [], time.perf_counter()
    for run_name in ('old', 'again', 'damaged', 'console'):
        if run_name == 'damaged':
            keys.write_bytes(b'Retro-Recomp pad keys 1\np1_2=18\np1_3=nothing\n')
        result = subprocess.run([str(executable), run_name], cwd=out, env=env, capture_output=True, text=True, timeout=timeout,
                                creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
        code = code or result.returncode
        text += [result.stdout, result.stderr]
        if run_name == 'old':
            text.append('pad-keys.cfg:\n' + (keys.read_text(encoding='ascii') if keys.is_file() else '(none)\n'))
            if keys.is_file() and '\r' in keys.read_bytes().decode('ascii'):
                code = code or 1
    for name in adapters():
        result = subprocess.run([str(build_executable(out / 'build', f'adapter_{name}'))], cwd=out, env=env, capture_output=True, text=True, timeout=timeout,
                                creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
        code = code or result.returncode
        text += [f'{name}: ', result.stdout, result.stderr]
    for name in adapters():               # player.cfg in a folder whose name is not ASCII (adapters.c `player-cfg`)
        shutil.rmtree(out / 'player-é', ignore_errors=True)
        result = subprocess.run([str(build_executable(out / 'build', f'adapter_{name}')), 'player-cfg'], cwd=out, env=env, capture_output=True,
                                text=True, timeout=timeout, creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
        code = code or result.returncode
        text += [f'{name} player.cfg: ', result.stdout, result.stderr]
    shutil.rmtree(out / 'player-é', ignore_errors=True)
    seconds = time.perf_counter() - started
    shutil.rmtree(datas, ignore_errors=True)
    return code, ''.join(text), seconds


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--output', type=Path, default=ROOT / '.build/hostkit-padkeys-selftest')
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
