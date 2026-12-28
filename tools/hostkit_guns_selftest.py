"""The guns' pad aiming and two mice through the host kit's real loop (native/hostkit/shell/rrhk_pointer.c, rrhk_mice.inc),
ROM-free (tools/hostkit_guns/checks.c).

    python -B tools/hostkit_guns_selftest.py [--output DIR]

The kit's shell is compiled as an export compiles it, around a fake gun machine, with the real Light Phaser module
(native/lightphaser.c; its two engine constants are given by a small stand-in header, the values of smsggrecomp's
glue.h and sms_clocks.h). It runs under SDL's offscreen driver (a hidden window, no sound device), with SDL virtual game
controllers as the players' pads:
  - phaser: pad 1's stick moves the crosshair onto a target and A fires there (the Phaser's aim, trigger and sensor latch);
    the pad word carries neither the stick nor A meanwhile; B shoots off the screen; L1 held is slower; the d-pad aims;
    a speed of Off gives the stick back to the pad word;
  - two: a two-gun machine; pad 2 aims gun 2 alone; two injected mice take gun 1 and gun 2 by their clicks, each moves
    and fires its own gun only, a Justifier's right button shoots off the screen, a mouse pushed past the picture's edge
    aims off it, the names are kept in the base file ([Mice]), an unplugged mouse frees its gun; half-pixel reports
    move it as much as whole ones (the fraction is carried, as XInput2's raw values need);
  - reload: a gun whose second button is its own (GunCon) in a game where the gun is an option: pad aiming starts Off,
    then B stays the gun's button and Y shoots off the screen; a match's reticle is drawn at this seat's own aim while
    the machine keeps the RUN's pointer, and at the gun's own again once a frame is played alone.
  - absolute: two devices that report positions (real guns as absolute mice), as Windows and X11 give them, beside an ordinary mouse;
    then at another size of the picture (D65) with the gun border on;
  - border: the frame a camera gun needs, in each fullscreen mode and over a menu, read from the presented picture, whatever aims (the pad too), and its rows.
  - choice: the gun or the pad in the same port, by the player's choice;
  - three: a board with three guns; pad 3 aims the third alone, no mouse takes it;
  - gyro, gyro2, optional, bluetooth, pointer: a pad's gyro and touchpad (D47, tools/hostkit_guns/motion.inc): SDL's sensor and touchpad
    events pushed for the virtual pads, the pads' gyro and touchpad stood in for (SDL 2.32's virtual pads have neither);
  - pictures: the gun page's motion rows and a mouse game's Pointer page in French, saved as BMP files beside the executable.
Needs the C toolchain and the pinned static SDL2 of `.deps`; nothing is written outside DIR (default
.build/hostkit-guns-selftest). A few seconds.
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
FRAMES = {'phaser': 400, 'two': 360, 'reload': 80, 'absolute': 160, 'border': 100, 'choice': 60, 'three': 100,
          'gyro': 160, 'gyro2': 100, 'optional': 30, 'bluetooth': 30, 'pointer': 60, 'pictures': 30, 'lone': 20, 'light': 60, 'geometry': 10, 'flash': 200}
# The two engine values native/lightphaser.c reads (smsggrecomp: glue.h SMS_PAD_B1, runner/include/sms_clocks.h).
STAND_IN = '#pragma once\n#define SMS_PAD_B1 0x10\n#define SMS_CYC_PER_FRAME 59736u\n'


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


def cmake_text(stand_in: Path) -> str:
    from retrorecomp import hostkit
    native = (ROOT / 'native').as_posix()
    shell = ' '.join(f'"{native}/hostkit/{name}"' for name in hostkit.SHELL)
    return '\n'.join([
        'cmake_minimum_required(VERSION 3.21)', 'project(HostkitGuns C)', 'set(CMAKE_C_STANDARD 11)',
        'set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")',
        'find_package(SDL2 CONFIG REQUIRED)',
        f'add_executable(guns "{(ROOT / "tools/hostkit_guns/checks.c").as_posix()}" {shell} '
        f'"{native}/platform_io.c" "{native}/retro_menu.c" "{native}/lightphaser.c")',
        f'target_include_directories(guns PRIVATE "{stand_in.as_posix()}" "{native}")',
        'target_compile_definitions(guns PRIVATE _CRT_SECURE_NO_WARNINGS)',
        'target_link_libraries(guns PRIVATE SDL2::SDL2-static)',
        'if(NOT MSVC)\n  target_link_libraries(guns PRIVATE m ${CMAKE_DL_LIBS})\n'
        '  target_link_options(guns PRIVATE -Wl,--wrap=SDL_GameControllerOpen -Wl,--wrap=SDL_GameControllerClose)\nendif()']) + '\n'


def build(out: Path) -> Path:
    from retrorecomp.core import run, toolchain
    from retrorecomp.platforms import build_executable, cmake_target_args, sdl_install
    out.mkdir(parents=True, exist_ok=True)
    stand_in = out / 'stand_in'
    stand_in.mkdir(exist_ok=True)
    for name in ('glue.h', 'sms_clocks.h'):
        (stand_in / name).write_text(STAND_IN, encoding='utf-8')
    (out / 'CMakeLists.txt').write_text(cmake_text(stand_in), encoding='utf-8')
    cmake, generator = toolchain()
    log = out / 'build.log'
    run([cmake, '-S', out, '-B', out / 'build', '-G', generator, *cmake_target_args(),
         f'-DCMAKE_PREFIX_PATH={sdl_install().as_posix()}'], log=log)
    run([cmake, '--build', out / 'build', '--config', 'Release', '--parallel', '4'], log=log)
    return build_executable(out / 'build', 'guns')


def run_case(executable: Path, name: str, timeout: int = HANG_SECONDS) -> tuple[dict, list[str], str]:
    """One process: the JSON line of checks.c, the kit's [host] lines and the base file it left."""
    env = dict(os.environ, SDL_AUDIODRIVER='dummy', SDL_VIDEODRIVER='offscreen', SDL_RENDER_VSYNC='0',
               RETRORECOMP_HOST_TEST_FRAMES=str(FRAMES[name]), RETRORECOMP_HOST_TEST_NO_AUDIO='1', RETRORECOMP_HOST_TEST_UNPACED='1', **REAL_PADS_OFF)
    for key in ('SDL_RENDER_DRIVER', 'RETRORECOMP_HOST_TEST_RENDERER_FAIL', 'RETRORECOMP_HOST_TEST_RETRY_DRIVER',
                'RETRORECOMP_HOST_TEST_FILTER', 'RETRORECOMP_TIMING_REPORT', 'RETRO_RECOMP_SETTINGS', 'RETRORECOMP_NETPLAY_PIPE'):
        env.pop(key, None)
    datas = executable.parent / 'datas'
    shutil.rmtree(datas, ignore_errors=True)    # the preferences live beside the executable
    result = subprocess.run([str(executable), name], cwd=executable.parent, env=env, capture_output=True, text=True,
                            timeout=timeout, creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    base = datas / 'Retro-Recomp.ini'
    settings = base.read_text(encoding='utf-8', errors='replace') if base.exists() else ''
    shutil.rmtree(datas, ignore_errors=True)
    rows = [line for line in result.stdout.splitlines() if line.startswith('{"case"')]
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
        if name == 'phaser':
            expect(name, '[host] gun 1: aimed with the pad' in text, 'the switch to the pad is logged')
        elif name == 'absolute':
            expect(name, '[host] gun 1: mouse Gun A' in text and '[host] gun 2: mouse Gun B' in text, 'the triggers assign the guns')
        elif name == 'border':
            normalized = settings.replace(' = ', '=')
            expect(name, '[LightGun]' in normalized and 'border=1' in normalized and 'border_color=1' in normalized, 'the border is kept in the base file')
        elif name == 'reload':
            expect(name, '[host] gun 1: aimed with the pad' in text, 'the pad aims once aiming is on')
        elif name == 'gyro':
            expect(name, text.count('[host] pad 1: gyro calibrated') >= 2, 'the gyro calibrates, and again once its pad is plugged back')
            expect(name, '[host] gun 1: aimed with the pad' in text and '[host] pad 1: gyro on' in text and '[host] pad 1: gyro off' in text,
                   'the gyro aims the gun and is turned on and off')
        elif name == 'lone':
            normalized = settings.replace(' = ', '=')
            expect(name, '[host] gun 1: mouse Mouse L' in text and '(no name)' not in text,
                   'a mouse remembered on gun 2 while gun 1 is free takes gun 1; a device without a name takes no gun')
            expect(name, 'gun1=Mouse L' in normalized and 'gun2=Mouse L' not in normalized, 'the base file remembers it on gun 1')
        elif name == 'bluetooth':
            expect(name, '[host] Bluetooth full mode asked' in text and '[host] Bluetooth full mode no longer asked' in text,
                   'the full mode is asked on the word of the player only, and no longer once both rows are off')
        elif name == 'light':
            expect(name, '[host] pad 1 light orange: set' in text and '[host] pad 1 light off: set' in text,
                   'the light is set as the pad opens and again for Off, logged')
            expect(name, "[host] pad 2 light orange: asked, waits for the pad's full mode (Bluetooth)" in text,
                   'a DualShock 4 that refuses is said to wait for its full mode, never an error')
            expect(name, '[host] pad 2 light orange: not ours: a Steam pad, or Steam Input holds it' in text, "a pad of Steam Input is said to be Steam's")
            expect(name, text.count('[host] pad 1 light') == 3, 'three settings in sixty frames: never one a frame')
            normalized = settings.replace(' = ', '=')
            expect(name, '[Manettes]' in normalized and 'pad_light=orange' in normalized, 'the choice is kept in the base file')
        elif name == 'two':
            expect(name, '[host] gun 2: aimed with the pad' in text, 'pad 2 aims gun 2')
            expect(name, '[host] gun 1: mouse Mouse A' in text and '[host] gun 2: mouse Mouse B' in text, 'the clicks assign the mice')
            expect(name, '[host] gun 2: mouse unplugged' in text, 'the unplugged mouse is logged')
            normalized = settings.replace(' = ', '=')
            expect(name, '[Mice]' in normalized and 'gun1=Mouse A' in normalized and 'gun2=Mouse B' in normalized,
                   'the mice are remembered in the base file')
    return not failures, {'failures': failures, 'cases': results}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--output', type=Path, default=ROOT / '.build/hostkit-guns-selftest')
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
