"""The keyboard of a game on PSXRecomp, from Windows to the pad its engine reads: no ROM, no engine, no visible window.

    python -B tools/psxr_controls_selftest.py [--output DIR]

The game's own main (native/psxr_machine/psxr_main.c) and the host kit, built as a conversion builds them (psxr_window), over a console that
does nothing (tools/psxr_controls/engine.c), and linked as the game is. Its --input-check posts the key of each control of both pads to the hidden window, as Windows
gives a key to a window, and reads the word the engine was handed. Built again with an engine that loses Cross and never changes a pad's mode,
which the check must see, and with a keyboard whose letters are not Latin, which it must not stop at. The focus is not checked: a posted key
needs none. Its Restart starts the program again, which plays on. The same game asked to draw with a graphics card that is not there, or that is lost while it plays, must go on with the CPU (psxr_video.c).
Two of it play a match through the host kit's session (tools/netplay_game_smoke.py): the same digests on both seats, on the host's memory card; the guest writes
no card file, and the host's is kept beside the one written at the end (psxr_match.inc). Windows only, as this core is."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
BUILDS = {'whole': '', 'broken': 'RR_BREAK_CROSS', 'russian': 'RR_RUSSIAN_KEYBOARD'}      # tools/psxr_controls/engine.c
# Corrected: the 2,560 clocks of the picture out of the 2,800 a television shows in 4:3. With its edges the whole of them.
SHAPES = {'aspect=0': (320, 240, 293), 'aspect=1': (320, 240, 320), 'aspect=2': (320, 240, 320), 'aspect=0,crop=2': (350, 240, 320), 'aspect=0,crop=1,resolution=1': (640, 480, 293)}
HEADERS = ('boot_state.h', 'cdrom.h', 'execution_counts.h', 'fntrace.h', 'gpu.h', 'memcard.h', 'psx_video_timing.h', 'savestate.h', 'sio.h', 'spu.h',
           'cpu_state.h', 'psx_cycles.h', 'timers.h', 'guncon_map.h', 'gpu_gl_renderer.h', 'gpu_render.h', 'gpu_sw_renderer.h')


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


def build(out: Path, builds: dict = BUILDS, **guns) -> dict[str, Path]:
    """The game of each of `builds`. `guns`: psxr_window.stage's, for a game of a light gun."""
    from retrorecomp import psxr_window
    from retrorecomp.core import run, toolchain
    from retrorecomp.platforms import build_executable, cmake_target_args, sdl_install
    include = out / 'engine' / 'runtime' / 'include'
    include.mkdir(parents=True, exist_ok=True)
    for name in HEADERS:
        (include / name).write_text('#include "engine.h"\n', encoding='ascii')
    fake, sdl = ROOT / 'tools' / 'psxr_controls', sdl_install()
    shutil.copyfile(fake / 'engine.h', include / 'engine.h')
    (out / 'disc').mkdir(exist_ok=True)
    for name in ('disc1.cue', 'bios.bin'):
        (out / 'disc' / name).write_bytes(b'not read')
    window = psxr_window.stage(out, title='Controls', identity='c0' * 32, description='bios_hle = true\n', sheets=['disc1.cue'], **guns)
    lines = ['cmake_minimum_required(VERSION 3.20)', 'project(PsxrControls C)', 'set(CMAKE_C_STANDARD 11)', 'find_package(SDL2 CONFIG REQUIRED)',
             f'set(PSXRECOMP_ROOT "{(out / "engine").as_posix()}")']
    for target in builds:
        lines += [f'add_executable({target} "{(fake / "engine.c").as_posix()}")',
                  f'target_include_directories({target} PRIVATE "${{PSXRECOMP_ROOT}}/runtime/include")',
                  f'target_link_libraries({target} PRIVATE SDL2::SDL2-static)']
    objects = [line for line in psxr_window.cmake(window, sdl, 'whole', checked=False, alone=True) if not line.startswith('set_property(')]     # the engine's main.cpp is not here
    lines += objects
    for target, define in list(builds.items())[1:]:
        lines += [*(line.replace('(whole ', f'({target} ') for line in objects if '(whole ' in line), f'target_compile_definitions({target} PRIVATE {define})']
    (out / 'CMakeLists.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    cmake, generator = toolchain()
    log = out / 'build.log'
    run([cmake, '-S', out, '-B', out / 'build', '-G', generator, *cmake_target_args(), f'-DCMAKE_PREFIX_PATH={sdl.as_posix()}'], log=log)
    run([cmake, '--build', out / 'build', '--config', 'Release', '--parallel', '4'], log=log)
    return {name: build_executable(out / 'build', name) for name in builds}


def check(out: Path) -> dict:
    """What the conversion's check says of each game: its answer, or what it refuses; `log`: what the first one's own run says of itself."""
    from retrorecomp import psxr_conversion
    from retrorecomp.core import ConversionError
    answer, files = {}, {'RR_PSXR_FILES': str(out / 'disc'), 'RR_PSXR_BIOS': str(out / 'disc' / 'bios.bin')}
    for name, game in build(out).items():
        shutil.rmtree(out / f'run-{name}', ignore_errors=True)
        try:
            answer[name] = psxr_conversion.input_check(game, out / f'run-{name}', files)
        except ConversionError as error:
            answer[name] = str(error)
    # A graphics card that is not there, and one that is lost and answers all the same, as the engine does: the CPU draws, at the largest it can, and the game goes on to its last frame.
    for name, card in (('no card', {}), ('lost card', {'RR_CARD': 'lost'})):
        folder = out / f'run-{name.replace(" ", "-")}'
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir()
        done, said = psxr_conversion.hidden_game(out / 'build' / 'whole.exe', folder, '--report', 'report.json', 90, 120, RR_PSXR_GFX='renderer=0,resolution=3', **files, **card)
        answer[name] = {'exit': done.returncode, **{key: value for key, value in json.loads(said).items() if key in ('renderer', 'card_refused', 'scale', 'drawn', 'frames')}}
    # A game with no BIOS of the player's: started twice, for the second start finds the first one's file.
    folder = out / 'run-free-bios'
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir()
    answer['free bios'] = []
    for _ in range(2):
        try:
            done, said = psxr_conversion.hidden_game(out / 'build' / 'whole.exe', folder, '--report', 'report.json', 30, 120, RR_FREE_BIOS='1', **files)
            answer['free bios'].append((done.returncode, json.loads(said)['frames']))
        except ConversionError as error:
            answer['free bios'].append(str(error))
    # Restart: the program starts itself again (rrhk_restart.inc), with the same command line; the one that follows plays the whole run and writes over the report.
    folder = out / 'run-restart'
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir()
    done, said = psxr_conversion.hidden_game(out / 'build' / 'whole.exe', folder, '--report', 'report.json', 90, 120, RR_RESTART='1', **files)
    frames, limit = [json.loads(said)['frames']], time.monotonic() + 60
    while len(frames) < 2 and time.monotonic() < limit:
        time.sleep(0.2)
        try:
            now = json.loads((folder / 'report.json').read_text(encoding='utf-8'))['frames']
        except (OSError, ValueError):           # being written
            continue
        if now != frames[0]:
            frames.append(now)
    answer['restart'] = {'exit': done.returncode, 'stopped early': frames[0] < 60, 'then': frames[1:]}
    # A folder so deep that Windows opens no file of the game's own there: the game says it. Windows itself starts it: its own path is short enough.
    folder = out / 'run-long-path'
    shutil.rmtree(folder, ignore_errors=True)
    while (left := 229 - len(str(folder / 'whole.exe'))) > 0:
        folder = folder / ('d' * min(60, max(1, left - 1)))
    folder.mkdir(parents=True)
    try:
        psxr_conversion.hidden_game(out / 'build' / 'whole.exe', folder, '--report', 'report.json', 30, 120, **files)
        answer['long path'] = 'started'
    except ConversionError:
        answer['long path'] = (folder / 'run.log').read_text(errors='replace').strip().splitlines()[-1]
    # The shape and the edges the graphics rows give a picture of 320 dots and 240 rows: (its points and rows, the width it is shown at for those rows).
    answer['shapes'] = {}
    for rows in SHAPES:
        folder = out / 'run-shape'
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir()
        done, said = psxr_conversion.hidden_game(out / 'build' / 'whole.exe', folder, '--report', 'report.json', 30, 120, RR_PSXR_GFX=rows, **files)
        answer['shapes'][rows] = tuple(json.loads(said)[key] for key in ('width', 'height', 'shown_width')) if not done.returncode else f'exit {done.returncode}'
    # A PC that is a third too slow: the kit (rrhk_heavy.inc, HOST_KIT D72) says once that the resolution is too heavy, and nothing at the console's own.
    answer['heavy'] = {}
    for rows in ('resolution=0', 'resolution=1'):
        folder = out / 'run-heavy'
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir()
        psxr_conversion.hidden_game(out / 'build' / 'whole.exe', folder, '--report', 'report.json', 640, 120, RR_PSXR_GFX=rows, RR_SLOW='22', **files)
        answer['heavy'][rows] = (folder / 'run.log').read_text(errors='replace').count("[host] internal resolution 2x: ")
    return {**answer, 'log': next((out / 'run-whole').rglob('controls.txt')).read_text(encoding='utf-8')}


# A light gun's three games (guns of the ports, the choice), and what their check answers: a pad's 17 controls, 7 of each gun.
GUNS = {'one': ((1, 0), 0, 24), 'two': ((1, 1), 0, 14), 'beside a pad': ((0, 1), 1, 24)}
# The mouse's place in the picture shown and what the port is given, in thousandths of the console's picture: the corners and the middle, and out of it the trigger without light.
# With the television's edges (Overscan crop Off) the picture starts 15 dots of 350 further in: the same place on the screen is another of the console's, and an edge is out of it.
AIMS = {'aspect=2': ((0, 0, 'trigger', 'dfff 3 2'), (160, 120, '-', 'ffff 503 502'), (319, 239, 'aux+start', 'bff7 1000 997'), (-1, -1, 'trigger', 'dfff 1 10')),
        'aspect=0': ((146, 120, 'trigger', 'dfff 502 502'), (292, 0, '-', 'ffff 1000 2')),
        'aspect=0,crop=1': ((146, 120, 'trigger', 'dfff 502 502'), (292, 239, '-', 'ffff 1000 997')),
        'aspect=0,crop=2': ((3, 5, 'trigger', 'dfff 1 10'), (160, 120, '-', 'ffff 503 502'), (20, 5, '-', 'ffff 25 22'), (316, 5, '-', 'ffff 1 10'))}

# The same for a picture of 224 rows that starts 8 rows down the screen (RR_SHORT): cut to it (Horizontal and vertical), or with the black rows above and below, which are out of it.
SHORT = {'aspect=2': ((149, 112, 'trigger', 'dfff 502 502'), (149, 0, '-', 'ffff 502 2')),
         'aspect=2,crop=1': ((160, 3, 'trigger', 'dfff 1 10'), (160, 120, '-', 'ffff 503 502'), (160, 236, '-', 'ffff 1 10')),
         'aspect=2,crop=2': ((160, 3, 'trigger', 'dfff 1 10'), (160, 120, '-', 'ffff 503 502'), (3, 120, '-', 'ffff 1 10'))}


def aimed(game: Path, folder: Path, rows: str, aims, port: int, chosen: str = '', pad=(), **environment) -> list[str]:
    """What the gun's port was given, a line a change, for the mouse's places `aims`. `chosen`: what the file of the player's choice holds (datas/ports). `pad`: lines of the
    test script for player 1's pad."""
    from retrorecomp import psxr_conversion
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir()
    if chosen:
        (folder / 'datas' / 'ports').mkdir(parents=True)
        (folder / 'datas' / 'ports' / 'Controls-c0c0c0c0c0c0.cfg').write_text(chosen, encoding='ascii')
    (folder / 'aims.txt').write_text(''.join(line + '\n' for line in pad) + ''.join(f'{10 + 10 * n} gun1 {x} {y} {buttons}\n' for n, (x, y, buttons, _) in enumerate(aims)), encoding='ascii')
    psxr_conversion.hidden_game(game, folder, '--report', 'report.json', 60, 120, RR_PSXR_GFX=rows, RETRORECOMP_HOST_TEST_INPUT=str(folder / 'aims.txt'),
                                RR_GUN_LOG=str(folder / 'gun.txt'), **{'RR_PSXR_GUN_ROUTE': '', **environment})
    log = folder / 'gun.txt'
    return [line[2:] for line in log.read_text().splitlines() if line.startswith(str(port))] if log.is_file() else []


def gun_match(out: Path, game: Path, folder: Path) -> bool | str:
    """Two copies of a gun game in a match: the same digests, and a HELLO without a pointer nor « a gun and a pad » (the guns it counts come from the same
    declaration, RrhkMachine.pointer: rrhk_session.inc)."""
    from retrorecomp.netplay import session_pipe
    shutil.rmtree(folder, ignore_errors=True)
    said = smoke(out, game, folder)
    seats = re.findall(r'^seat \d: .*? players, caps (\d+), ', said.stdout, re.M)
    ports = [(folder / f'seat{seat}' / 'stderr.txt').read_text(errors='replace').count('2 ports') for seat in (1, 2)]
    fine = said.returncode == 0 and ports == [1, 1] and len(seats) == 2 and all(
        not int(caps) & (session_pipe.CAP_POINTER | session_pipe.CAP_GUN_PAD) for caps in seats)
    return fine or said.stdout[-1500:] + said.stderr[-500:]


def light_guns(out: Path) -> dict:
    """The gun from the kit's pointer to its port (native/psxr_machine/psxr_gun.inc), and its own check."""
    from retrorecomp import psxr_conversion
    files, answer = {'RR_PSXR_FILES': str(out / 'disc'), 'RR_PSXR_BIOS': str(out / 'disc' / 'bios.bin')}, {}
    for name, (guns, choice, wanted) in GUNS.items():
        here = out / f'guns-{name.replace(" ", "-")}'
        here.mkdir(parents=True, exist_ok=True)
        game = build(here, {'whole': ''}, guns=guns, gun_choice=choice)['whole']
        shutil.rmtree(here / 'run', ignore_errors=True)
        answer[name] = psxr_conversion.input_check(game, here / 'run', files, guns=sum(guns))['checked'] == wanted
        port = 1 if guns[0] else 2
        for rows, aims, short in [(*both, {}) for both in AIMS.items()] + [(*both, {'RR_SHORT': '1'}) for both in SHORT.items()]:
            folder = here / 'aim'
            given = aimed(game, folder, rows, aims, port, **short, **files)
            answer[f'{name}, {rows}{", 224 rows" if short else ""}'] = given[1:] == [wants for *_, wants in aims] or given
        # a route of a conversion: the word of player 1's pad fires the gun, the first shot at the middle; nowhere between two shots
        answer[f'{name}, a route'] = aimed(game, here / 'aim', 'aspect=2', (), port, pad=('10 1 0x4000', '14 1 0x0', '20 1 0x4000', '24 1 0x0'), RR_PSXR_GUN_ROUTE='1', **files)[1:] == [
            'dfff 502 500', 'ffff 1 10', 'dfff 252 750', 'ffff 1 10']
        if choice:          # the pad chosen in Beetle PSX's game of the same disc, in its own file: this one reads it, and no gun is in the port
            answer[f"{name}, the other core's choice"] = aimed(game, here / 'aim', 'aspect=2', AIMS['aspect=2'], port, chosen=f'port{port}=pad\n', **files) == []
        if name != 'one':           # a match holds pads: no gun is announced, and both seats stay one console
            answer[f'{name}, a match'] = gun_match(out, game, here / 'match')
    return answer


def smoke(out: Path, game: Path, folder: Path, *more, **environment) -> subprocess.CompletedProcess:
    """tools/netplay_game_smoke.py: two copies of `game` in a match of 600 frames."""
    return subprocess.run([sys.executable, '-B', str(ROOT / 'tools' / 'netplay_game_smoke.py'), str(game), '--machine', 'psx', '--frames', '600', '--delay', '2',
                           '--output', str(folder), *map(str, more)], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=300,
                          creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
                          env={**os.environ, 'RR_PSXR_FILES': str(out / 'disc'), 'RR_PSXR_BIOS': str(out / 'disc' / 'bios.bin'), **environment})


def match(out: Path) -> dict:
    """Two copies of the game in a match: no card anywhere, a card on each seat, then the same with files the engine cannot open. What each seat's folder holds after it."""
    game, cards = out / 'build' / 'whole.exe', {name: bytes((i * step + i // 511) & 255 for i in range(131072)) for name, step in (('host', 7), ('guest', 11))}
    name = 'datas/psxrecomp/saves/Controls-c0c0c0c0c0c0.mcr'
    for who, data in cards.items():
        (out / f'{who}.mcr').write_bytes(data)
    (out / 'blank.mcr').write_bytes(bytes(131072))          # what a room asks the host's game for, when its file cannot be opened
    answer = {}
    two = ('--host-save', out / 'host.mcr', '--save-name', name, '--seat-file', f'2:{out / "guest.mcr"}:{name}')
    for label, more, lost in (('no card', (), {}), ('two cards', two, {}), ('cards that cannot be opened', (*two, '--save-image', out / 'blank.mcr'), {'CARD_LOST': '1'})):
        folder = out / f'match-{label.replace(" ", "-")}'
        shutil.rmtree(folder, ignore_errors=True)
        said = smoke(out, game, folder, *more, **lost)
        held = {seat: {path.name.rpartition('.')[2]: next((who for who, data in cards.items() if path.read_bytes() == data), 'other')
                       for path in (folder / f'seat{seat}').rglob('*.mcr*')} for seat in (1, 2)}
        answer[label] = {'passed': said.returncode == 0, 'cards': held,
                         'ports': [(folder / f'seat{seat}' / 'stderr.txt').read_text(errors='replace').count('2 ports') for seat in (1, 2)]}
        if said.returncode:
            answer[label]['said'] = said.stdout[-1500:] + said.stderr[-500:]
    return answer


# No card: the host's is made at the end, the guest makes none. Two: both play on the host's; the guest's own is as it was. Not opened: a blank one is played on, and no file is written.
MATCHES = {'no card': {'passed': True, 'cards': {1: {'mcr': 'other'}, 2: {}}, 'ports': [1, 1]},
           'two cards': {'passed': True, 'cards': {1: {'mcr': 'host', 'bak': 'host'}, 2: {'mcr': 'guest'}}, 'ports': [1, 1]},
           'cards that cannot be opened': {'passed': True, 'cards': {1: {'mcr': 'host'}, 2: {'mcr': 'guest'}}, 'ports': [1, 1]}}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--output', type=Path, default=ROOT / '.build/psxr-controls-selftest')
    out = parser.parse_args().output.resolve()
    reason = ready()
    if reason:
        print(f'SKIP: {reason}')
        return 0
    answer = check(out)
    answer['match'] = match(out)
    answer['light guns'] = light_guns(out)
    print('\n'.join(f'{name}: {said}' for name, said in answer.items()))
    cpu = {'exit': 0, 'renderer': 'cpu', 'card_refused': True, 'scale': 4, 'drawn': 4, 'frames': 90}
    return 0 if answer['restart'] == {'exit': 0, 'stopped early': True, 'then': [90]} and answer['free bios'] == [(0, 30), (0, 30)] and 'too long' in answer['long path'] and answer['shapes'] == SHAPES and all(said is True for said in answer['light guns'].values()) and answer['match'] == MATCHES and answer['heavy'] == {'resolution=0': 0, 'resolution=1': 1} and answer['no card'] == answer['lost card'] == cpu and isinstance(answer['whole'], dict) and isinstance(answer['russian'], dict) and 'Cross' in answer['broken'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
