"""The builds of an Amiga CD32 conversion (Retro-Recomp's own code, MIT): the machine's Core, built once for every game, and one game, with or without its native
code, from native/amiga_cd32/CMakeLists.txt. The player's own two ROMs go into the player's own game (resources 103 and 104); the disc is not in the build:
a run names its pack (`--disc`) and the delivered game holds it (`disc_pack`)."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Callable

from . import __version__, amiga_cd32_vamiga, disc_pack
from .conversion_common import export_identity_marker, write_if_changed
from .core import ASSETS, executable_name

BUILD_TIMEOUT = 2 * 3600
STATE_SYSTEM = 18               # the quick-state header's machine number (1 to 17: the other machines on console16_state.c)
SOURCE = ASSETS / 'native/amiga_cd32'
# What the layout and the meaning of a quick state depend on, beside the Core.
STATE_SOURCES = ('akiko.cpp', 'akiko.h', 'cd32_disc.cpp', 'cd32_disc.h', 'cd32_game.cpp', 'cd32_machine.cpp', 'cd32_machine.h', 'cd32_sound.cpp', 'cd32_sound.h')
KICKSTART, EXTENDED, NOTICES, IDENTITY = 103, 104, 203, 205


def converter_available() -> bool:
    """True when this installation carries the CD32's own native files."""
    return all((SOURCE / name).is_file() for name in (*STATE_SOURCES, 'CMakeLists.txt'))


def _sdl(emit) -> Path:
    from . import core
    from .platforms import sdl_install, sdl_library
    if not (sdl_install() / sdl_library()).exists():
        core.dependencies(emit)
    return sdl_install()


def _cmake(build: Path, targets: tuple[str, ...], options: dict[str, str], emit) -> None:
    from . import core, core_budget
    cmake, generator = core.toolchain()
    build.mkdir(parents=True, exist_ok=True)
    log = build / 'build.log'
    core.run([cmake, '-S', SOURCE, '-B', build, '-G', generator, *core.cmake_target_args(),
              *(f'-D{name}={value}' for name, value in options.items())], log=log, emit=emit, timeout=BUILD_TIMEOUT)
    core.run([cmake, '--build', build, '--config', 'Release', '--parallel', str(core_budget.compile_jobs()), '--target', *targets],
             log=log, emit=emit, timeout=BUILD_TIMEOUT)


def machine(base: Path, emit: Callable[[str], None] = print) -> dict[str, Path]:
    """What every game shares, below `base`: the adapted Core (`core`), the targets file of its libraries (`prebuilt`), the disc pack's decoders (`decoder`) and
    the table of the processor's opcodes (`opcodes`). Built once for each version of the Core and of the build file."""
    from . import amiga_vamiga
    from .conversion_common import check_exit, spawn
    from .core import ConversionError
    from .library import entry_lock
    from .platforms import build_executable
    from .toolchain import suffix
    key = hashlib.sha256(amiga_cd32_vamiga.adaptation_digest().encode() + (SOURCE / 'CMakeLists.txt').read_bytes().replace(b'\r\n', b'\n')).hexdigest()
    folder = base / (('win' if os.name == 'nt' else 'linux') + suffix() + '-' + key[:12])
    with entry_lock(folder / 'lock', timeout=3600):
        core = amiga_cd32_vamiga.adapt(amiga_vamiga.source(emit), folder / 'vamiga')
        decoder = folder / 'decoder'
        decoder.mkdir(exist_ok=True)
        disc_pack.stage_decoder(decoder, emit)
        found = {'core': core, 'decoder': decoder, 'prebuilt': folder / 'build/vacore-targets.cmake', 'opcodes': folder / 'opcodes-68ec020.txt'}
        ready = folder / 'ready.json'
        if not ready.is_file() or not found['prebuilt'].is_file() or not found['opcodes'].is_file():
            emit('Amiga CD32: building the machine (vAmiga\'s Core), once for every game.')
            _cmake(folder / 'build', ('cd32_opcodes',), {'RR_VAMIGA_CORE': core.as_posix(), 'RR_DISC_DECODER': decoder.as_posix()}, emit)
            check_exit(spawn([build_executable(folder / 'build', 'cd32_opcodes'), found['opcodes'], '68ec020'], cwd=folder, timeout=600, capture_output=True),
                       lambda _: ConversionError('Amiga CD32: the table of the processor\'s opcodes could not be written.'))
            write_if_changed(ready, json.dumps({'key': key}).encode())
    return found


def state_config(sha256: str, title: str, roms, ntsc: bool) -> str:
    """Quick states load only into the same disc, the same ROMs and the same machine."""
    from .platforms import target_id
    abi = hashlib.sha256(b'CD32-state-v1:' + amiga_cd32_vamiga.adaptation_digest().encode() + target_id().encode())
    for part in (roms.kickstart, roms.extended, *((SOURCE / name).read_bytes().replace(b'\r\n', b'\n') for name in STATE_SOURCES)):
        abi.update(hashlib.sha256(part).digest())
    name = executable_name(title)
    return (f'#pragma once\n#define RR16_STATE_SYSTEM {STATE_SYSTEM}\n#define RR16_STATE_PAL {int(not ntsc)}\n'
            f'#define RR16_STATE_ROM {json.dumps(sha256)}\n#define RR16_STATE_ABI {json.dumps(abi.hexdigest())}\n'
            f'#define RR16_STATE_NAME {json.dumps(Path(name).stem if os.name == "nt" else name)}\n')


def payload(project: Path, item, roms, *, title: str, ntsc: bool, presentation: dict | None = None) -> dict:
    """The resources and the configuration of one game, in a private folder. A file is written only when it changes."""
    from .metadata import write_game_metadata
    from .notices import notice_text
    from .resources import embed_resources
    project.mkdir(parents=True, exist_ok=True)

    def write(name: str, text: str) -> None:
        write_if_changed(project / name, text.encode('utf-8'))
    resources = {KICKSTART: 'kickstart.rom', EXTENDED: 'extended.rom', NOTICES: 'notices.txt', IDENTITY: 'export-identity.bin'}
    changed = [write_if_changed(project / name, data) for name, data in (
        ('kickstart.rom', roms.kickstart), ('extended.rom', roms.extended), ('notices.txt', notice_text('cd32').encode('utf-8')),
        ('export-identity.bin', export_identity_marker(item.sha256)))]
    artwork = {'embedded': False, 'source': 'disabled'}
    if presentation is not None:
        from .artwork import prepare_icon
        from .core import ROOT
        from .paths import boxart_cache_directory
        artwork = prepare_icon(project, presentation['rom_path'], title, presentation.get('boxart_dir') or ROOT / 'BoxArt',
                               explicit=presentation.get('cover'), online=presentation.get('online_cover', True), enabled=presentation.get('use_cover', True),
                               cache_directory=boxart_cache_directory('cd32'), system_id='cd32', emit=presentation.get('emit', print))
    metadata = write_game_metadata(project, title, executable_name(title), light_phaser=False, icon=artwork['embedded'], standard='ntsc' if ntsc else 'pal',
                                   system_id='cd32')
    # The resource compiler looks beside its own file for what another file names, never beside the project: whole paths.
    write('content.rc', '#pragma code_page(65001)\n' + ''.join(f'{number} RCDATA {json.dumps((project / name).as_posix(), ensure_ascii=False)}\n'
                                                              for number, name in resources.items()) + '#include "game_resources.rc"\n')
    if any(changed):
        (project / 'content.rc').touch()            # it does not track the files it includes either
    embed_resources(project, {number: project / name for number, name in resources.items()})
    write('cd32_game_config.h', f'#pragma once\n#define RR_CD32_TITLE {json.dumps(title)}\n#define RR_CD32_NTSC {int(ntsc)}\n')
    write('retro16_state_config.h', state_config(item.sha256, title, roms, ntsc))
    write('runtime_feedback_config.h', f'#define RR_FEEDBACK_SYSTEM "cd32"\n#define RR_FEEDBACK_IDENTITY "{item.sha256}"\n')
    return {'artwork': artwork, 'windows_metadata': metadata}


def game(build: Path, shared: dict[str, Path], resources: Path, generated: Path | None = None, emit: Callable[[str], None] = print) -> Path:
    """One game's executable, without its disc: with the native code of `generated`, or everything interpreted."""
    from .platforms import build_executable
    _cmake(build, ('cd32_game',), {
        'RR_VAMIGA_CORE': shared['core'].as_posix(), 'RR_DISC_DECODER': shared['decoder'].as_posix(), 'RR_VAMIGA_PREBUILT': shared['prebuilt'].as_posix(),
        'RR_CD32_PAYLOAD_DIR': resources.as_posix(), 'RR_CD32_GENERATED': generated.as_posix() if generated else '',
        'RR_RECOMP_VERSION': __version__, 'CMAKE_PREFIX_PATH': _sdl(emit).as_posix()}, emit)
    return build_executable(build, 'cd32_game')
