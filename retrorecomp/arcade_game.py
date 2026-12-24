"""The project of one arcade game on the shared player: the set's generated tables (arcade_game.c), the ROM pack, the resources and the CMake text.

The machine gives its board (`arcade_machine.ArcadeMachine.prepare`); everything here is the same for every machine. Nothing is written beside the ROMs.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import zlib

from . import __version__, hostkit
from .arcade_machine import ArcadeMachine, Build
from .conversion_common import write_if_changed
from .notices import notice_text
from .paths import ASSETS, ROOT
from .platforms import build_executable, build_jobs, cmake_target_args, sdl_install, sdl_library, target_id

PLAYER_FILES = ('arcade_player/arcade_dip_page.h', 'arcade_player/arcade_dip_page.c', 'arcade_player/arcade_saves.h', 'arcade_player/arcade_saves.c', 'arcade_player/arcade_hints.h', 'arcade_player/arcade_hints.c',
                'arcade_player/arcade_board.h', 'arcade_player/arcade_core.h', 'arcade_player/arcade_core.c', 'arcade_player/arcade_window.h',
                'arcade_player/arcade_main.c')
HOST_FILES = ('cart_save.c', 'cart_save.h', 'save_read.h', 'save_set_aside.h', 'console16_state.c', 'console16_state.h', 'console16_video.h', 'platform_io.c', 'platform_io.h', 'embedded_resources.h', 'retro_menu.c', 'retro_menu.h', 'font6x10.h',
              'font10x20.h', 'runtime_i18n.h', 'runtime_catalog.inc', 'retro_keyboard.h', 'display_settings.h', 'autofire.h', 'game_options.h', 'audio_filter.h',
              'audio_cushion.h', 'scanline_sdl.h', 'scanlines.h', 'xbr_sdl.h', 'xbr_filter.h', 'scale2x.h', 'gun16.h')
# arcade_board.h: the bits of a player's pad word, by the catalogue's names.
ACTIONS = {**{f'button{n}': n - 1 for n in range(1, 7)}, 'start': 6, 'coin': 7, 'joystick_up': 8, 'joystick_down': 9, 'joystick_left': 10,
           'joystick_right': 11, 'button7': 12, 'button8': 13, 'service': 14, 'service1': 15}
PORTS, SEATS, DIP_SETTINGS = 16, 6, 32


def controls(machine: ArcadeMachine, game: dict) -> list[tuple[int, int, int, int]]:
    """(port, player from 0, action, mask): Start n and Coin n belong to player n. The cabinet's two inside buttons are player 1's bits 14
    (`service`: the test menu) and 15 (`service1`: select there, or a free credit)."""
    rows = []
    for index, port in enumerate(machine.ports):
        for mask, name, player in game['inputs'].get(port, {}).get('inputs', ()):
            if name[:-1] in ('start', 'coin') and name[-1:].isdigit():
                name, player = name[:-1], int(name[-1])
            if name in ACTIONS and 1 <= player <= SEATS:
                rows.append((index, player - 1, ACTIONS[name], mask))
    if not rows:
        raise ValueError(f'{machine.label} set {game["set"]} has no mapped player control.')
    return rows


def toggle_numbers(machine: ArcadeMachine, mapped: list, extra: dict) -> dict:
    """The controls that keep their place (`toggles`: (port name, mask[, name]) of the machine's `controls`), numbered from 1. One that names no control is an error."""
    wanted = [(machine.ports.index(row[0]), row[1]) for row in extra.get('toggles', ())]
    rows = [next((row for row in mapped if (row[0], row[3]) == one), None) for one in wanted]
    if None in rows or len(rows) > 32:
        raise ValueError(f'{machine.label}: a control that keeps its place is no control of the set, or there are more than 32.')
    return {row: number for number, row in enumerate(rows, 1)}


GEAR_NAMES = frozenset(('gear shift', 'gear'))              # MAME's PORT_NAME of a two-place gear lever


def toggle_notices(extra: dict) -> list[tuple[int, int, str]]:
    """(number, form, name) of the toggles that say when they change in the window: those the machine names (the third element of a `toggles` row, MAME's
    PORT_NAME). form 1 (ARCADE_TOGGLE_GEAR): a gear lever, « Gear: High/Low »; 0: another switch, « NAME: ON/OFF ». Data only: no set is named in the code."""
    rows = []
    for number, row in enumerate(extra.get('toggles', ()), 1):
        name = row[2] if len(row) > 2 else ''
        if not name:
            continue
        if not name.isascii() or not name.isprintable() or len(name) > 40:
            raise ValueError(f'The name of a control that keeps its place is not a short ASCII text: {name!r}.')
        rows.append((number, int(name.strip().lower() in GEAR_NAMES), name))
    return rows


def conditions(machine: ArcadeMachine, mapped: list, extra: dict) -> dict:
    """{control: (switch port, switch mask, value)}; a control the set does not have yet is added to `mapped`. The switches have to be the set's own."""
    found = {}
    for port, player, action, mask, switch, bits, value in extra.get('when', ()):
        row = (machine.ports.index(port), player, ACTIONS[action], mask)
        if value & ~bits or not 0 <= player < SEATS:
            raise ValueError(f'{machine.label}: the condition of a control can never be true, or names no player.')
        if row not in mapped:
            mapped.append(row)
        found[row] = (machine.ports.index(switch), bits, value)
    return found


def analog_rows(mapped: list, extra: dict) -> list[tuple]:
    """The machine's analogue rows with the buttons that stand for a pedal or a throttle: among the six a pad has, the first ones the game does not read, so that a
    pedal never presses a gear or a horn. -1 when the game reads them all: the right stick is then the only way."""
    rows, free = [], {}
    if {'ARCADE_PEDAL', 'ARCADE_SPRING'} <= {row[0] for row in extra.get('analogs', ())}:
        raise ValueError('A set has both pedals and springs: they use the same two words of a seat.')
    for row in extra.get('analogs', []):
        kind, player = row[0], row[1]
        left = free.setdefault(player, [action for action in range(6) if not any(seat == player and used == action for _, seat, used, _ in mapped)])
        take = lambda: left.pop(0) if left else -1
        ways = {'ARCADE_PEDAL': (True, False), 'ARCADE_THROTTLE': (True, True)}.get(kind, (False, False))
        if kind == 'ARCADE_SPRING':                 # a button for each way it can move: the stick's positive one first
            _, _, _, turned, _, low, high, centre, *_ = row
            ways = (low < centre, centre < high) if turned else (centre < high, low < centre)
        rows.append((*row, *(take() if way else -1 for way in ways)))
    return rows


def dip_rows(machine: ArcadeMachine, game: dict) -> list[dict]:
    """The named switches with their port numbers; a switch the tables cannot hold is an error, never left out."""
    rows = []
    for dip in machine.dips(game):
        settings, condition = dip['settings'], dip.get('condition')
        if dip['port'] not in machine.ports or not 1 < len(settings) <= DIP_SETTINGS or (condition and condition[0] not in machine.ports):
            raise ValueError(f'{machine.label}: the switch {dip["name"]} of {game["set"]} is not supported.')
        rows.append(dip)
    return rows


def game_source(machine: ArcadeMachine, game: dict, title: str) -> str:
    """arcade_game.c: text and numbers of the catalogue, no ROM byte."""
    text = lambda value: json.dumps(value, ensure_ascii=True).replace('\\u00', '\\x')      # the labels are ASCII; a title may not be
    if any(ord(letter) > 126 for dip in machine.dips(game) for letter in dip['name'] + ''.join(label for _, label in dip['settings'])):
        raise ValueError(f'{machine.label}: a switch label of {game["set"]} is not ASCII.')
    if len(machine.ports) > PORTS:
        raise ValueError(f'{machine.label} declares more than {PORTS} ports.')
    mapped, switches, extra = controls(machine, game), dip_rows(machine, game), machine.controls(game)
    toggles, when = toggle_numbers(machine, mapped, extra), conditions(machine, mapped, extra)
    if any(all(bits & ~dip['mask'] or machine.ports.index(dip['port']) != port for dip in switches) for port, bits, _ in when.values()):
        raise ValueError(f'{machine.label}: a control of {game["set"]} depends on a switch the set does not have.')
    analogs = analog_rows(mapped, extra)
    players = max(player for _, player, _, _ in mapped) + 1
    buttons = max([action + 1 if action < 6 else action - 5 for _, _, action, _ in mapped if action < 6 or action in (12, 13)] or [0])
    number = machine.ports.index
    dip_text = ''.join('    {%d, %d, 0x%xu, 0x%xu, %s, {%s}, {%s}, %s},\n' % (
        number(dip['port']), len(dip['settings']), dip['mask'], dip['default'], text(dip['name']), ', '.join('0x%xu' % value for value, _ in dip['settings']),
        ', '.join(text(label) for _, label in dip['settings']),
        '%d, %d, 0x%xu, 0x%xu' % (number(dip['condition'][0]), int(dip['condition'][2]), dip['condition'][1], dip['condition'][3]) if dip.get('condition')
        else '-1, 0, 0, 0') for dip in switches)
    analog_text = ''.join('    {%s, %d, %d, %d, %d, %d, %d, %d, %d, %d, %d, %d},\n' % tuple(row) for row in analogs)
    title_bytes = ''.join('\\%03o' % byte if byte < 32 or byte > 126 or byte in b'"\\' else chr(byte) for byte in title.encode('utf-8'))
    setting = machine.gun_setting(game) if machine.gun_setting and int(extra.get('guns', 0)) else None
    if setting and any(not row.isascii() or '\n' in row for row in setting):
        raise ValueError(f'{machine.label}: a row of the gun adjustment of {game["set"]} is not one ASCII line.')
    setting_text = text('\n'.join(setting) + '\n') if setting else 'NULL'
    notices = toggle_notices(extra)
    toggle_rows = ''.join('    {%d, %d, %s},\n' % (number, form, text(name)) for number, form, name in notices)
    return f'''/* The controls and switches of one set, from the catalogue (retrorecomp/arcade_game.py). No ROM data. */
#include "arcade_board.h"
static const ArcadeControl controls[] = {{
{''.join('    {%d, %d, %d, 0x%xu, %d, %d, 0x%xu, 0x%xu},' % (*row, toggles.get(row, 0), *when.get(row, (0, 0, 0))) + chr(10) for row in mapped)}}};
static const ArcadeAnalog analogs[] = {{
{analog_text or '    {ARCADE_DIAL, 0, 0, 0, 0, 0, 0, 0, 0, 0, -1, -1},' + chr(10)}}};
static const ArcadeToggle toggles[] = {{
{toggle_rows or '    {0, 0, ""},' + chr(10)}}};
static const ArcadeDip dips[] = {{
{dip_text or '    {0, 0, 0, 0, "", {0}, {""}, -1, 0, 0, 0},' + chr(10)}}};
const ArcadeGame arcade_game = {{
    {text(game['set'])}, "{title_bytes}", {text(__version__)}, {players}, {buttons}, {int(game.get('rotation', 0))}, {int(extra.get('guns', 0))},
    {'true' if extra.get('start_is_button1') else 'false'},
    {{{', '.join(text(port) for port in machine.ports)}}},
    {{{', '.join('0x%xu' % game['inputs'].get(port, {}).get('default', 0) for port in machine.ports)}}}, {len(machine.ports)},
    controls, {len(mapped)}, analogs, {len(analogs)}, dips, {len(switches)},
    {setting_text}, toggles, {len(notices)}}};
'''


def pack(regions: dict[str, bytes]) -> bytes:
    """Resource 201, as arcade_main.c reads it: « RRAP », raw size, zlib(count, {name[24], size}..., data...)."""
    entries = sorted(regions.items())
    if not entries or len(entries) > 24 or any(len(name.encode('ascii')) > 23 for name, _ in entries):
        raise ValueError('The ROM regions of an arcade game do not fit its pack.')
    raw = len(entries).to_bytes(4, 'little') + b''.join(name.encode('ascii').ljust(24, b'\0') + len(data).to_bytes(4, 'little') for name, data in entries)
    raw += b''.join(data for _, data in entries)
    return b'RRAP' + len(raw).to_bytes(4, 'little') + zlib.compress(raw, 9)


def state_config(machine: ArcadeMachine, identity: str, title: str, build: Build) -> str:
    """A quick state loads only into the same romset and the same board and player sources."""
    from .core import executable_name
    abi = hashlib.sha256(b'arcade-frame-state-v1:' + machine.system.encode('ascii'))
    for path in (*build.state_sources, ASSETS / 'native/arcade_player/arcade_core.c', ASSETS / 'native/arcade_player/arcade_board.h'):
        abi.update(Path(path).read_bytes().replace(b'\r\n', b'\n'))
    if os.name != 'nt':
        abi.update(target_id().encode())
    stem = Path(executable_name(title)).stem if os.name == 'nt' else executable_name(title)
    return ('#pragma once\n' f'#define RR16_STATE_SYSTEM {machine.state_number}\n#define RR16_STATE_PAL 0\n'
            f'#define RR16_STATE_ROM {json.dumps(identity)}\n#define RR16_STATE_ABI {json.dumps(abi.hexdigest())}\n'
            f'#define RR16_STATE_NAME {json.dumps(stem)}\n')


def cmake_text(machine: ArcadeMachine, build: Build, miniz: Path) -> str:
    return f'''cmake_minimum_required(VERSION 3.20)
project(RetroArcadeGame C CXX)
set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)
set(CMAKE_CXX_STANDARD 14)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
include_directories(arcade_player)
{build.cmake}if(WIN32)
  enable_language(RC)
else()
  enable_language(ASM)
endif()
find_package(SDL2 CONFIG REQUIRED)
add_executable(game arcade_player/arcade_main.c arcade_player/arcade_core.c arcade_player/arcade_dip_page.c arcade_player/arcade_saves.c arcade_player/arcade_hints.c cart_save.c arcade_game.c {' '.join(hostkit.sources(machine.system))} console16_state.c retro_menu.c
  "{miniz.as_posix()}/miniz.c")
target_include_directories(game PRIVATE . "{miniz.as_posix()}")
if(WIN32)
  target_sources(game PRIVATE content.rc)
  target_link_libraries(game PRIVATE shell32 user32 gdi32)
else()
  target_sources(game PRIVATE embedded_resources.c embedded_resources.S)
  target_link_libraries(game PRIVATE m)
endif()
target_link_libraries(game PRIVATE board SDL2::SDL2-static)
target_compile_definitions(game PRIVATE SDL_MAIN_HANDLED [[RR_RECOMP_VERSION="{__version__}"]])
if(WIN32)
  # No console window.
  target_link_options(game PRIVATE -Wl,--subsystem,windows -Wl,--entry,mainCRTStartup)
endif()
'''


def write_game(project: Path, machine: ArcadeMachine, found, game: dict, *, title: str, observations: dict, presentation: dict) -> dict:
    """The playable project. Returns what the report says of it; the executable is `build_game(project)`."""
    from .artwork import prepare_icon
    from .core import executable_name
    from .feedback import stage as stage_feedback
    from .metadata import write_game_metadata
    from .neogeo_build import GEOLITH_REV, pinned_dependency
    from .paths import boxart_cache_directory
    from .resources import embed_resources
    project = Path(project)
    project.mkdir(parents=True, exist_ok=True)
    build = machine.prepare(project, found, game, observations)
    if any(tag.endswith(':key') or tag == 'mcu' for tag in build.regions):
        raise ValueError('A key or a microcontroller program is never packed under its own name.')
    for name in (*PLAYER_FILES, *HOST_FILES):
        target = project / name
        target.parent.mkdir(parents=True, exist_ok=True)
        write_if_changed(target, (ASSETS / 'native' / name).read_bytes())
    hostkit.stage(project, machine.system)
    write_if_changed(project / 'arcade_game.c', game_source(machine, game, title).encode('ascii'))
    write_if_changed(project / 'retro16_state_config.h', state_config(machine, found.sha256, title, build).encode('utf-8'))
    miniz = pinned_dependency('geolith-libretro', 'https://github.com/libretro/geolith-libretro.git', GEOLITH_REV) / 'deps/miniz'
    extra = [*build.notices, ('miniz.c', (miniz / 'miniz.c').read_text(encoding='utf-8').split('*/', 1)[0] + '*/')]
    payload = pack(build.regions)
    changed = write_if_changed(project / 'board.pack', payload)
    changed = write_if_changed(project / 'notices.txt', notice_text(machine.system, extra=extra).replace('\n', os.linesep).encode('utf-8')) or changed
    artwork = prepare_icon(project, presentation['rom_path'], title, presentation.get('boxart_dir') or ROOT / 'BoxArt', explicit=presentation.get('cover'),
                           online=presentation.get('online_cover', True), enabled=presentation.get('use_cover', True),
                           cache_directory=boxart_cache_directory(machine.system), system_id=machine.system, emit=presentation.get('emit', print))
    metadata = write_game_metadata(project, title, executable_name(title), light_phaser=False, icon=artwork['embedded'], standard='arcade', system_id=machine.system)
    write_if_changed(project / 'export-identity.bin', b'[Retro-Recomp]\0' + found.sha256.encode('ascii') + b'\0')
    write_if_changed(project / 'content.rc', (f'#pragma code_page(65001)\n201 RCDATA "{(project / "board.pack").as_posix()}"\n203 RCDATA "notices.txt"\n'
                                              '205 RCDATA "export-identity.bin"\n#include "game_resources.rc"\n').encode('utf-8'))
    if changed:
        (project / 'content.rc').touch()        # the resource compiler does not track the files it includes
    embed_resources(project, {201: project / 'board.pack', 203: project / 'notices.txt', 205: project / 'export-identity.bin'})
    (project / 'CMakeLists.txt').write_text(cmake_text(machine, build, miniz), encoding='utf-8', newline='\n')
    stage_feedback(project, machine.system, found.sha256)
    return {'analysis': build.analysis, 'artwork': artwork, 'windows_metadata': metadata, 'packed_sha256': hashlib.sha256(payload).hexdigest()}


def build_game(project: Path) -> Path:
    from .core import dependencies, run, toolchain
    sdl = sdl_install()
    if not (sdl / sdl_library()).exists():
        _, sdl, _, _ = dependencies()
    cmake, generator = toolchain()
    run([cmake, '-S', project, '-B', project / 'build', '-G', generator, *cmake_target_args(), f'-DCMAKE_PREFIX_PATH={Path(sdl).as_posix()}'], log=project / 'build.log')
    run([cmake, '--build', project / 'build', '--config', 'Release', '--target', 'game', '--parallel', build_jobs()], log=project / 'build.log', timeout=7200)
    return build_executable(project / 'build', 'game')
