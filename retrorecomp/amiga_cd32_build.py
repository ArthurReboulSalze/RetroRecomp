"""The builds of an Amiga CD32 or CDTV conversion (Retro-Recomp's own code, MIT): the machine's Core, built once for every game, and one game, with or without its native
code, on vAmiga's chips or on ours (`core`), from native/amiga_cd32/CMakeLists.txt. The player's own two ROMs go into the player's own game (resources 103 and 104); the disc is not in the build:
a run names its pack (`--disc`) and the delivered game holds it (`disc_pack`)."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
from typing import Callable

from . import __version__, amiga_cd32_vamiga, disc_pack
from .conversion_common import export_identity_marker, write_if_changed
from .core import ASSETS, executable_name

BUILD_TIMEOUT = 2 * 3600
SOURCE = ASSETS / 'native/amiga_cd32'
# What the layout and the meaning of a quick state depend on, beside the Core.
STATE_SOURCES = ('cd_board.h', 'cd32_disc.cpp', 'cd32_disc.h', 'cd32_frame.h', 'cd32_game.cpp', 'cd32_machine.h', 'cd32_sound.cpp', 'cd32_sound.h', 'cd32_view.h')
# The primary core (machine_cores.py), as RR_CD_CORE names it, and the file that makes a machine of its chips. RR-Chips' are in amiga_cd32_chips.py.
VAMIGA, MACHINE = 'vamiga', 'native/amiga_cd32/cd32_machine.cpp'
# What the two consoles' chips are rewritten from, read and never fetched nor built: CopperScreen's Akiko and drive (licenses/copperscreen.md), MAME's CR-511-B
# and 6525, its master when the CDTV was written (licenses/mame-cdtv.md).
MAME_REVISION = 'e26608f19f9c8bf268453f40ec58982c82cb5cdc'
COPPERSCREEN_REV = '6387b164f97dc8935fe48cf42c1f1b57ec64cc8b'
KICKSTART, EXTENDED, NOTICES, IDENTITY = 103, 104, 203, 205


@dataclass(frozen=True)
class Console:
    """What the builds and the conversion of one of the two machines have of their own."""
    system: str
    name: str
    cpu: str                        # as amiga_machine/moira_map.cpp names it, whose own is the 68000
    state_system: int               # the quick-state header's machine number (1 to 18: the other machines on console16_state.c; tests/test_pc_engine.py)
    saves_bytes: int
    saves_magic: bytes
    machine: str                    # in the report
    reference: str
    video: str                      # the chip that draws
    remote: bool = False            # no pad of its own: its routes hold the joystick, the mouse and the keys of its remote control

    @property
    def profile(self):
        from .systems import get_profile
        return get_profile(self.system)

    def sources(self, core: tuple[str, ...] = (MACHINE,)) -> tuple[Path, ...]:
        """The files of ours the machine is made of, `core`'s with them."""
        return (*(SOURCE / name for name in STATE_SOURCES), *(ASSETS / name for name in (*self.profile.board_sources, *core)))


CONSOLES = {console.system: console for console in (
    Console('cd32', 'Amiga CD32', '68ec020', 19, 1024, b'RRCD32S1',
            'Amiga CD32 (68EC020, AGA, 2 MiB of chip RAM, Akiko, CD drive)',
            'vAmiga Core (MPL-2.0) at its pinned revision, adapted at build time, with our own Akiko and drive', 'Lisa'),
    Console('cdtv', 'Commodore CDTV', '68000', 20, 2048, b'RRCDTVS1',
            'Commodore CDTV (68000, ECS Agnus and OCS Denise, 1 MiB of chip RAM, DMA controller, 6525, CR-511 drive)',
            'vAmiga Core (MPL-2.0) at its pinned revision, adapted at build time, with our own board and drive (licenses/mame-cdtv.md)', 'Denise', remote=True))}


def converter_available(console: Console) -> bool:
    """True when this installation carries the machine's own native files."""
    return all(path.is_file() for path in (*console.sources(), SOURCE / 'CMakeLists.txt'))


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


def shared_machine(base: Path, emit: Callable[[str], None] = print) -> dict[str, Path]:
    """What every game shares, below `base`: the adapted Core (`core`), the targets file of its libraries (`prebuilt`), the disc pack's decoders (`decoder`) and
    the table of each processor's opcodes (`opcodes-<cpu>`). Built once, for the two machines, for each version of the Core and of the build file."""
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
        found = {'core': core, 'decoder': decoder, 'prebuilt': folder / 'build/vacore-targets.cmake'}
        tables = {console.cpu: folder / f'opcodes-{console.cpu}.txt' for console in CONSOLES.values()}
        ready = folder / 'ready.json'
        if not ready.is_file() or not found['prebuilt'].is_file() or not all(table.is_file() for table in tables.values()):
            emit('Amiga CD32 and CDTV: building the machine (vAmiga\'s Core), once for every game.')
            _cmake(folder / 'build', ('cd32_opcodes',), {'RR_VAMIGA_CORE': core.as_posix(), 'RR_DISC_DECODER': decoder.as_posix()}, emit)
            for cpu, table in tables.items():
                check_exit(spawn([build_executable(folder / 'build', 'cd32_opcodes'), table, *(() if cpu == '68000' else (cpu,))], cwd=folder, timeout=600, capture_output=True),
                           lambda _: ConversionError('Amiga CD32 and CDTV: the table of a processor\'s opcodes could not be written.'))
            write_if_changed(ready, json.dumps({'key': key}).encode())
    return {**found, **{'opcodes-' + cpu: table for cpu, table in tables.items()}}


def state_config(console: Console, sha256: str, title: str, roms, ntsc: bool, core: tuple[str, ...] = (MACHINE,)) -> str:
    """Quick states load only into the same disc, the same ROMs and the same machine on the same core."""
    from .platforms import target_id
    abi = hashlib.sha256(f'{console.system.upper()}-state-v1:'.encode() + amiga_cd32_vamiga.adaptation_digest().encode() + target_id().encode())
    for part in (roms.kickstart, roms.extended, *(path.read_bytes().replace(b'\r\n', b'\n') for path in console.sources(core))):
        abi.update(hashlib.sha256(part).digest())
    name = executable_name(title)
    return (f'#pragma once\n#define RR16_STATE_SYSTEM {console.state_system}\n#define RR16_STATE_PAL {int(not ntsc)}\n'
            f'#define RR16_STATE_ROM {json.dumps(sha256)}\n#define RR16_STATE_ABI {json.dumps(abi.hexdigest())}\n'
            f'#define RR16_STATE_NAME {json.dumps(Path(name).stem if os.name == "nt" else name)}\n')


PAD_MODES = {'joystick': 0, 'mouse': 1, 'both': 2}         # RR_CD_PAD_* of native/amiga_cd32/cd32_host.h
PAD_UNSURE = 4


def pad_config(project: Path, controls: dict) -> None:
    """What player 1's pad is at first (`amiga_cd32_conversion.acts_as`), for the game."""
    mode = PAD_MODES[controls['acts_as']] | (0 if controls['sure'] else PAD_UNSURE)
    write_if_changed(project / 'cd32_pad_config.h', f'#pragma once\n#define RR_CD_PAD_MODE {mode}\n'.encode('ascii'))


def payload(console: Console, project: Path, item, roms, *, title: str, ntsc: bool, presentation: dict | None = None, engine=None) -> dict:
    """The resources and the configuration of one game, in a private folder. A file is written only when it changes. `engine`: its core (amiga_cd32_conversion.VAmiga), the primary without one."""
    from .metadata import write_game_metadata
    from .notices import notice_text
    from .resources import embed_resources
    project.mkdir(parents=True, exist_ok=True)

    def write(name: str, text: str) -> None:
        write_if_changed(project / name, text.encode('utf-8'))
    resources = {KICKSTART: 'kickstart.rom', EXTENDED: 'extended.rom', NOTICES: 'notices.txt', IDENTITY: 'export-identity.bin'}
    changed = [write_if_changed(project / name, data) for name, data in (
        ('kickstart.rom', roms.kickstart), ('extended.rom', roms.extended), ('notices.txt', (engine.notices() if engine else notice_text(console.system)).encode('utf-8')),
        ('export-identity.bin', export_identity_marker(item.sha256)))]
    artwork = {'embedded': False, 'source': 'disabled'}
    if presentation is not None:
        from .artwork import prepare_icon
        from .core import ROOT
        from .paths import boxart_cache_directory
        artwork = prepare_icon(project, presentation['rom_path'], title, presentation.get('boxart_dir') or ROOT / 'BoxArt',
                               explicit=presentation.get('cover'), online=presentation.get('online_cover', True), enabled=presentation.get('use_cover', True),
                               cache_directory=boxart_cache_directory(console.system), system_id=console.system, emit=presentation.get('emit', print))
    metadata = write_game_metadata(project, title, executable_name(title), light_phaser=False, icon=artwork['embedded'], standard='ntsc' if ntsc else 'pal',
                                   system_id=console.system)
    # The resource compiler looks beside its own file for what another file names, never beside the project: whole paths.
    write('content.rc', '#pragma code_page(65001)\n' + ''.join(f'{number} RCDATA {json.dumps((project / name).as_posix(), ensure_ascii=False)}\n'
                                                              for number, name in resources.items()) + '#include "game_resources.rc"\n')
    if any(changed):
        (project / 'content.rc').touch()            # it does not track the files it includes either
    embed_resources(project, {number: project / name for number, name in resources.items()})
    if any(changed) and (project / 'embedded_resources.S').is_file():
        (project / 'embedded_resources.S').touch()   # the same, where the assembler includes them
    write('cd32_game_config.h', f'#pragma once\n#define RR_CD32_TITLE {json.dumps(title)}\n#define RR_CD32_NTSC {int(ntsc)}\n'
          f'#define RR_CD32_SAVES_MAGIC {json.dumps(console.saves_magic.decode())}\n')
    pad_config(project, {'acts_as': 'joystick', 'sure': True})           # until the reference runs say it
    write('retro16_state_config.h', state_config(console, item.sha256, title, roms, ntsc, engine.sources if engine else (MACHINE,)))
    write('runtime_feedback_config.h', f'#define RR_FEEDBACK_SYSTEM "{console.system}"\n#define RR_FEEDBACK_IDENTITY "{item.sha256}{engine.record_suffix if engine else ""}"\n')         # a core's records are its own (core_records.py)
    return {'artwork': artwork, 'windows_metadata': metadata}


def game(console: Console, build: Path, shared: dict[str, Path], resources: Path, generated: Path | None = None, emit: Callable[[str], None] = print,
         core: str = VAMIGA) -> Path:
    """One game's executable, without its disc: with the native code of `generated`, or everything interpreted."""
    from .platforms import build_executable
    _cmake(build, ('cd32_game',), {
        'RR_CD_MACHINE': console.system, 'RR_CD_CORE': core, 'RR_VAMIGA_CORE': shared['core'].as_posix(), 'RR_DISC_DECODER': shared['decoder'].as_posix(),
        'RR_VAMIGA_PREBUILT': shared['prebuilt'].as_posix(),
        'RR_CD32_PAYLOAD_DIR': resources.as_posix(), 'RR_CD32_GENERATED': generated.as_posix() if generated else '',
        'RR_RECOMP_VERSION': __version__, 'CMAKE_PREFIX_PATH': _sdl(emit).as_posix()}, emit)
    return build_executable(build, 'cd32_game')
