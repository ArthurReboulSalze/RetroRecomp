"""The host kit's 1.7.0 capabilities through its real loop, ROM-free (tools/hostkit_capabilities/checks.c says what is checked).

    python -B tools/hostkit_capabilities_selftest.py [--output DIR]

The kit's shell is compiled as an export compiles it, around a fake machine of checks.c (analog sticks, the D14 graphics page,
a picture that grows, rumble, discs, then the same machine with all of these left out), and run with one virtual game
controller under SDL's dummy video and audio drivers (a hidden window, no sound device). Needs the C toolchain and the pinned
static SDL2 of `.deps`; nothing is written outside DIR (default .build/hostkit-capabilities-selftest). A few seconds of run time.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import time
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# Only SDL's virtual controller: a real pad plugged into the computer would join the enumeration.
REAL_PADS_OFF = {name: '0' for name in ('SDL_JOYSTICK_HIDAPI', 'SDL_JOYSTICK_RAWINPUT', 'SDL_XINPUT_ENABLED',
                                        'SDL_JOYSTICK_WGI', 'SDL_DIRECTINPUT_ENABLED')}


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
        'cmake_minimum_required(VERSION 3.21)', 'project(HostkitCapabilities C)', 'set(CMAKE_C_STANDARD 11)',
        'set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")',
        'find_package(SDL2 CONFIG REQUIRED)',
        f'add_executable(capabilities "{(ROOT / "tools/hostkit_capabilities/checks.c").as_posix()}" {shell} '
        f'"{native}/platform_io.c" "{native}/retro_menu.c")',
        f'target_include_directories(capabilities PRIVATE "{native}")',
        'target_compile_definitions(capabilities PRIVATE _CRT_SECURE_NO_WARNINGS)',
        'target_link_libraries(capabilities PRIVATE SDL2::SDL2-static)',
        'if(NOT MSVC)\n  target_link_libraries(capabilities PRIVATE m)\nendif()']) + '\n'


# A hang, not a speed: the runs are paced at the fake machine's 60 Hz and hold real seconds (the quick combinations, the
# stick, widescreen and graphics runs), about 22 s on a quiet PC (766 checks, 568 frames, 20 Nov 2026) and 60 s with every core
# busy with conversions (12.8 s of CPU). 2069 checks take 220 s on a PC at 100 % (13 Dec 2026): 420 s keeps a full suite under
# load from failing on time alone.
HANG_SECONDS = 420


def png_pixels(data: bytes) -> tuple[int, int, list[bytes]]:
    """A PNG of 8-bit RGB rows with the filters None and Up, every checksum verified: (width, height, rows)."""
    assert data[:8] == b'\x89PNG\r\n\x1a\n'
    at, parts = 8, {}
    while at < len(data):
        size, kind = struct.unpack('>I4s', data[at:at + 8])
        body = data[at + 8:at + 8 + size]
        assert struct.unpack('>I', data[at + 8 + size:at + 12 + size])[0] == zlib.crc32(kind + body), kind
        parts[kind] = body
        at += 12 + size
    width, height, depth, colour, *rest = struct.unpack('>IIBBBBB', parts[b'IHDR'])
    assert (depth, colour, rest) == (8, 2, [0, 0, 0]) and list(parts) == [b'IHDR', b'IDAT', b'IEND']
    raw, pitch, above, rows = zlib.decompress(parts[b'IDAT']), width * 3 + 1, bytes(width * 3), []
    assert len(raw) == pitch * height
    for y in range(height):
        kind, row = raw[y * pitch], raw[y * pitch + 1:(y + 1) * pitch]
        assert kind in (0, 2)
        above = bytes((a + b) & 255 for a, b in zip(row, above)) if kind else row
        rows.append(above)
    return width, height, rows


def check_pictures(folder: Path, output: str) -> list[str]:
    """The two screenshots of checks.c (shot_script): their names, their size (the game's area on the screen, printed by checks.c),
    and the machine's picture as shown under sharp pixels: the colour at the centre of every source pixel (G7)."""
    wrong, found = [], sorted(folder.glob('Retro-Recomp/*'))
    stamp = r' \d{4}-\d\d-\d\d \d\d-\d\d-\d\d\.png'
    areas = [tuple(map(int, m)) for m in re.findall(r'\[check\] screenshot area (\d+) (\d+)', output)]
    if len(areas) != 2:
        return [f'screenshot areas printed: {areas}']
    for (title, repeat), area in zip((('Capabilities', 1), ('Capabilities_ _A_B_', 2)), areas):
        files = [path for path in found if re.fullmatch(title + stamp, path.name)]
        if len(files) != 1:
            wrong.append(f'screenshot {title!r}: {[path.name for path in found]}')
            continue
        width, height, rows = png_pixels(files[0].read_bytes())
        picture = [b''.join(b'\x20\x30\x40' if y < 40 else bytes(((x * x + y * 3) & 255, (x ^ y) & 255, x * y >> 3 & 255))
                            for x in range(320)) for y in range(240)]
        if (width, height) != area or width < 320 or height < 240:
            wrong.append(f'screenshot {title!r}: {width} x {height}, the area shown {area}')
            continue
        apart = sum(rows[(2 * y + 1) * height // 480][(2 * x + 1) * width // 640 * 3:(2 * x + 1) * width // 640 * 3 + 3] != picture[y][x * 3:x * 3 + 3]
                    for y in range(240) for x in range(320))
        if apart:
            wrong.append(f'screenshot {title!r}: {width} x {height}, {apart} source pixels differ')
    if len(found) != 2:
        wrong.append(f'screenshots: {len(found)} files instead of 2')
    return wrong


def kill_runs(executable: Path, out: Path, env: dict) -> list[str]:
    """D60, the save menu's review S1: a slot's second save ended by the process's death at each of its stages, then the next run
    (checks.c, kill_script and after_kill_script). Each pair in a folder of its own; nothing else read."""
    wrong = []
    for stage in range(1, 7):
        folder = out / f'kill-{stage}'
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir()
        flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
        killed = subprocess.run([str(executable)], cwd=folder, env=dict(env, RR_SAVES_KILL_AT=str(stage)), capture_output=True,
                                text=True, timeout=120, creationflags=flags)
        after = subprocess.run([str(executable)], cwd=folder, env=dict(env, RR_SAVES_AFTER_KILL=str(stage)), capture_output=True,
                               text=True, timeout=120, creationflags=flags)
        shutil.rmtree(executable.parent / 'datas', ignore_errors=True)
        if killed.returncode != 3:
            wrong.append(f'kill at stage {stage}: exit {killed.returncode} {killed.stdout.strip()[-300:]}')
        if after.returncode != 0:
            wrong.append(f'after a kill at stage {stage}: exit {after.returncode} '
                         + ' '.join(line for line in (after.stdout + after.stderr).splitlines() if 'FAIL' in line)[-600:])
    return wrong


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
    for name in ('RETRORECOMP_HOST_TEST_FRAMES', 'RETRORECOMP_TIMING_REPORT', 'RETRORECOMP_HOST_TEST_NO_AUDIO',
                 'RETRORECOMP_HOST_TEST_FILTER'):
        env.pop(name, None)
    pictures = out / 'pictures'             # D43: never the player's own Pictures folder
    shutil.rmtree(pictures, ignore_errors=True)
    pictures.mkdir()
    env['RETRORECOMP_HOST_PICTURES'] = str(pictures)
    executable = build_executable(out / 'build', 'capabilities')
    # The preferences live beside the executable: each run starts from the defaults.
    shutil.rmtree(executable.parent / 'datas', ignore_errors=True)
    started = time.perf_counter()
    result = subprocess.run([str(executable)], cwd=out, env=env, capture_output=True, text=True, timeout=timeout,
                            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    seconds = time.perf_counter() - started
    shutil.rmtree(executable.parent / 'datas', ignore_errors=True)
    wrong = check_pictures(pictures, result.stdout + result.stderr)
    wrong += kill_runs(executable, out, env)
    return result.returncode or len(wrong), result.stdout + result.stderr + ''.join(f'FAIL {line}\n' for line in wrong), seconds


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--output', type=Path, default=ROOT / '.build/hostkit-capabilities-selftest')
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
