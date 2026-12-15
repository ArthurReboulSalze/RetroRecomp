"""Building a Commodore 64 game (MIT): the machine's library (VirtualC64's core as c64_core stages it), built once per adaptation and
toolchain, the reference player without a game, and the player that embeds one (its disks, the player's own ROMs, the notices)."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil

from . import __version__, c64_core, c64_firmware, timings
from .core import executable_name, run, toolchain
from .library import atomic_json, entry_lock
from .paths import ASSETS
from .platforms import build_executable, build_jobs, cmake_target_args, sdl_install

SYSTEM = 'c64'
PLAYER = 'RetroRecomp-C64'
NOTICE_RESOURCE = 203
ROM_RESOURCE = 290                       # 290 to 293, in the order of ROM_OPTIONS
SHAPES_RESOURCE = 294                    # the table of shapes the teaching run made (retrorecomp/c64_shapes.py)
STARTED_RESOURCE = 298                   # the machine as the first program starts on it
MARKER_RESOURCE = 299
FIRST_DISK_RESOURCE = 300
ROM_OPTIONS = ('c64_kernal', 'c64_basic', 'c64_chars', 'c64_drive')
ROM_ARGUMENTS = ('--kernal', '--basic', '--characters', '--drive')
assert set(ROM_OPTIONS) == set(c64_firmware.OPTIONS)


def sdk_stamp() -> str:
    """The identity of the C64's build inputs: its stamped files and the core's adaptation."""
    from .compilation_inputs import engine_stamp
    value = hashlib.sha256(b'c64-sdk-v1\0' + engine_stamp(SYSTEM).encode())
    value.update(b'\0' + c64_core.adaptation_digest().encode())
    return value.hexdigest()


def shell_dependencies(emit) -> None:
    """The static SDL of the player shell, built once per toolchain."""
    from .platforms import sdl_library
    if not (sdl_install() / sdl_library()).is_file():
        from .core import dependencies
        dependencies(emit)


def machine_core(toolchain_root: Path, emit) -> tuple[Path, Path]:
    """The staged core and the folder of its library: no module of ours enters it, so a change of the converter that leaves the core's
    adaptation alone reuses the build."""
    digest = c64_core.adaptation_digest()
    base = toolchain_root / ('core-' + digest[:12])
    base.mkdir(parents=True, exist_ok=True)
    with entry_lock(base / 'core-lock', timeout=3600):
        tree, build, ready = base / 'core', base / 'build', base / 'rr-ready.json'
        try:
            if json.loads(ready.read_text(encoding='utf-8')).get('adaptation') == digest and (build / 'librr_c64_core.a').is_file():
                return tree, build
        except (OSError, ValueError):
            pass
        checkout = c64_core.source(emit)
        emit('Commodore 64: building the machine (VirtualC64 core, reSID).')
        staged = c64_core.stage(checkout, tree)
        build.mkdir(parents=True, exist_ok=True)
        cmake, generator = toolchain()
        with timings.phase('compile'):
            run([cmake, '-S', c64_core.FOLDER, '-B', build, '-G', generator, *cmake_target_args(), f'-DRR_C64_CORE={tree.as_posix()}',
                 '-DCMAKE_BUILD_TYPE=Release'], log=build / 'build.log')
            run([cmake, '--build', build, '--config', 'Release', '--parallel', build_jobs()], log=build / 'build.log', timeout=3600)
        atomic_json(ready, {'adaptation': digest, 'staged': staged})
        return tree, build


def player_build(build: Path, tree: Path, library: Path, *, payload: Path | None = None, stamp: str = '') -> Path:
    cmake, generator = toolchain()
    run([cmake, '-S', ASSETS / 'native/c64_machine', '-B', build, '-G', generator, *cmake_target_args(), f'-DRR_C64_CORE={tree.as_posix()}',
         f'-DRR_C64_CORE_LIBRARY={library.as_posix()}', f'-DCMAKE_PREFIX_PATH={sdl_install().as_posix()}', '-DCMAKE_BUILD_TYPE=Release',
         f'-DRR_C64_PAYLOAD_DIR={payload.as_posix() if payload else ""}', f'-DRR_C64_STATE_INPUT={stamp}', f'-DRR_RECOMP_VERSION={__version__}'],
        log=build / 'build.log')
    run([cmake, '--build', build, '--config', 'Release', '--parallel', build_jobs(), '--target', 'c64_player'], log=build / 'build.log', timeout=1800)
    return build_executable(build, PLAYER)


def reference_build(base: Path, tree: Path, library: Path, stamp: str, emit) -> Path:
    """The generic reference player (no game embedded), built once per SDK stamp."""
    folder = base / 'reference'
    with entry_lock(base / 'reference-lock', timeout=3600):
        ready = folder / 'ready.json'
        try:
            done = json.loads(ready.read_text(encoding='utf-8'))
            if done.get('sdk') == stamp and Path(done['player']).is_file():
                return Path(done['player'])
        except (OSError, ValueError, KeyError):
            pass
        emit('Commodore 64: building the reference player.')
        folder.mkdir(parents=True, exist_ok=True)
        with timings.phase('compile'):
            player = player_build(folder / 'build', tree, library, stamp=stamp)
        atomic_json(ready, {'sdk': stamp, 'player': str(player)})
        return player


def extract_game(source, roms: dict, folder: Path) -> tuple[list[Path], list[Path]]:
    """The disks (in order) and the four ROMs, written into this conversion's private work folder for the reference player."""
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    rom_files = []
    for option in ROM_OPTIONS:
        path = folder / (option + '.rom')
        path.write_bytes(roms[option].data)
        rom_files.append(path)
    disks = []
    for n, (disk, data) in enumerate(zip(source.disks, source.disk_data())):
        path = folder / f'disk{n + 1}.{disk.format}'
        path.write_bytes(data)
        disks.append(path)
    return disks, rom_files


def game_arguments(source, disks: list[Path], rom_files: list[Path], standard: str) -> list[str]:
    """What the reference player is told of a game: its ROMs, its disks, its start command, its video standard."""
    out = [str(value) for argument, path in zip(ROM_ARGUMENTS, rom_files) for value in (argument, path)]
    out += [str(value) for disk in disks for value in ('--disk', disk)]
    return out + ['--start', source.start.command] + (['--ntsc'] if standard == 'ntsc' else [])


def payload(project: Path, source, disks: list[Path], roms: list[Path], title: str, standard: str, started: Path, shapes: Path | None = None) -> dict:
    """The resources of the exported game: its disks and ROMs, the state its first program starts from (`started`), the notices, the marker
    and the Windows metadata."""
    from .metadata import write_game_metadata
    from .notices import notice_text
    from .resources import embed_resources
    project.mkdir(parents=True, exist_ok=True)
    marker = b'[Retro-Recomp]\0' + source.sha256.encode() + b'\0'
    (project / 'export-marker.bin').write_bytes(marker)
    (project / 'notices.txt').write_text(notice_text(SYSTEM), encoding='utf-8')
    resources = {MARKER_RESOURCE: project / 'export-marker.bin', NOTICE_RESOURCE: project / 'notices.txt'}
    for n, path in enumerate(roms):
        resources[ROM_RESOURCE + n] = project / f'rom-{n}.bin'
        shutil.copyfile(path, resources[ROM_RESOURCE + n])
    resources[STARTED_RESOURCE] = project / 'started.bin'
    shutil.copyfile(started, resources[STARTED_RESOURCE])
    if shapes is not None:
        resources[SHAPES_RESOURCE] = project / 'shapes.bin'
        shutil.copyfile(shapes, resources[SHAPES_RESOURCE])
    rows = []
    for n, disk in enumerate(disks):
        identifier = FIRST_DISK_RESOURCE + 1 + n
        resources[identifier] = project / f'blob-{identifier:03d}.bin'
        shutil.copyfile(disk, resources[identifier])
        rows.append('{' + json.dumps(disk.name, ensure_ascii=True) + f',{identifier}' + '},')
    header = ['#ifndef RR_C64_PAYLOAD_H', '#define RR_C64_PAYLOAD_H',
              '#define RR_C64_GAME_TITLE ' + json.dumps(title, ensure_ascii=True),
              '#define RR_C64_SOURCE_IDENTITY ' + json.dumps(source.sha256),
              '#define RR_C64_START ' + json.dumps(source.start.command, ensure_ascii=True),
              f'#define RR_C64_NTSC {int(standard == "ntsc")}', f'#define RR_C64_ROM_RESOURCE {ROM_RESOURCE}u',
              f'#define RR_C64_STARTED_RESOURCE {STARTED_RESOURCE}u', f'#define RR_C64_SHAPES_RESOURCE {SHAPES_RESOURCE}u',
              'typedef struct {const char *name;unsigned resource;} RrC64PayloadDisk;',
              'static const RrC64PayloadDisk rr_c64_disks[]={', *rows, '{0,0}};', f'#define RR_C64_DISK_COUNT {len(rows)}u',
              'static const volatile unsigned char rr_c64_export_marker[]={' + ','.join(str(c) for c in marker) + '};', '#endif']
    (project / 'c64_payload.h').write_text('\n'.join(header) + '\n', encoding='utf-8')
    if not (project / 'game.ico').is_file():
        shutil.copy2(ASSETS / 'assets/Retro-Recomp.ico', project / 'game.ico')
    metadata = write_game_metadata(project, title, executable_name(title), light_phaser=False, icon=True, standard=standard, system_id=SYSTEM)
    (project / 'game_metadata.rc').write_bytes((project / 'game_resources.rc').read_bytes())
    if os.name == 'nt':
        lines = ['#pragma code_page(65001)'] + [f'{identifier} RCDATA ' + json.dumps(path.as_posix(), ensure_ascii=False)
                                                for identifier, path in resources.items()]
        (project / 'game_resources.rc').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    else:
        embed_resources(project, resources)
    return metadata
