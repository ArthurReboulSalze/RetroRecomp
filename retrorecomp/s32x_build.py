"""The Sega 32X game's project: the Mega Drive half as the Mega Drive's own conversion stages it, joined to the adapter (docs/SEGA_32X.md).

`console16` writes the Mega Drive's project for this cartridge: its adapted runtime, its 68000 and Z80 translation, its host. Nothing of it is copied here
and nothing of it is changed at its source: `s32x_patch.py` edits the files of this project only, and stops when an anchor moved. The adapter's board, the
SH-2 chain and the boot come beside them.

The 68000 runs the same cartridge bytes at three places: `$000000` before the adapter is on, then `$880000` and the 1 MiB bank at `$900000`. Its native
steps are therefore keyed by the place in the cartridge, as those of a bank-switched Mega Drive cartridge are, and each is guarded by the words it was
made from.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from pathlib import Path
from typing import Callable

from . import console16, guns16, megadrive, megadrive_codegen, megadrive_multitap, megadrive_z80, s32x_board, s32x_patch, s32x_sh2, sh2_core
from .cartridge16 import Cartridge16
from .conversion_common import export_identity_marker, write_if_changed
from .core import ASSETS, ConversionError, executable_name, run, toolchain
from .platforms import build_executable, build_jobs, cmake_target_args, target_id
from .s32x import regions, save_memory

BOARD = ('s32x_board.c', 's32x_board.h', 's32x_md.c', 's32x_md.h', 's32x_wait68.inc')
CHAIN = ('sh2_runtime.c', 'sh2_runtime.h', 'sh2_onchip.c', 'sh2_native_ops.h')
ENTRY = 0x3F0                           # the 68000 starts behind the module header on every cartridge read
BUILD_TIMEOUT = 3600
EEPROM_KINDS, EEPROM_WIRINGS = {'X24C02': 2, '24C04': 3}, {'acclaim_32m': 3}     # the Mega Drive half's numbers (native/md_cart.inc)
STATE_SYSTEM = 17                       # this machine's number in a quick state's envelope (1 to 16: the others)
ENGINE_NOTICES = (('ymfm', 'LICENSE'), ('superzazu', 'LICENSE'), ('clowncommon', 'LICENCE.txt'), ('minicoro', 'LICENSE'))


def _padded(data: bytes) -> bytes:
    """The board sees a power of two from 256 KiB: the cartridge, then nothing ($FF)."""
    size = 0x40000
    while size < len(data):
        size *= 2
    return data + b'\xFF' * (size - len(data))


def _rts(data: bytes) -> int | None:
    """The place of one RTS of the cartridge (an even offset behind the header): its native step also serves the adapter's vector ROM (s32x_md.c)."""
    at = data.find(b'\x4E\x75', 0x200)
    while at >= 0 and at & 1:
        at = data.find(b'\x4E\x75', at + 1)
    return at if at >= 0 else None


def _by_place(rom: Cartridge16) -> Cartridge16:
    """The cartridge as the 68000's step generator must see it: code reached through windows, so keyed by its place. The generator knows that shape by one
    console name; it reads nothing else of the header."""
    data = rom.data[:0x100] + b'SEGA SSF        ' + rom.data[0x110:]
    return replace(rom, data=data)


def _specification(project: Path, rom: Cartridge16, title: str, standard: str) -> None:
    """`retro_md_game.h`, the Mega Drive half's settings. The interrupt vectors are read on the bus as the machine runs: the two here are used by no path."""
    places = regions(rom.data) or (4 if standard == 'ntsc' else 8)
    memory = save_memory(rom)
    chip, wiring = EEPROM_KINDS.get(memory.get('chip'), 0), EEPROM_WIRINGS.get(memory.get('wiring'), 0)
    lines = ['/* Generated from this exact cartridge, never from another game. */', f'#define RR_MD_TITLE {json.dumps(title, ensure_ascii=True)}',
             f'#define RR_MD_KEY "s32x-{rom.sha256}"', f'#define RR_MD_ROM_BYTES {len(rom.data)}u', f'#define RR_MD_CRC32 0x{rom.crc32:08x}u',
             f'#define RR_MD_ENTRY 0x{ENTRY:06x}u', f'#define RR_MD_VBLANK 0x{ENTRY:06x}u', f'#define RR_MD_HBLANK 0x{ENTRY:06x}u', '#define RR_MD_SONIC 0',
             '#define RR_MD_SEGA_MAPPER 0', f'#define RR_MD_EEPROM_KIND {chip}', f'#define RR_MD_EEPROM_WIRING {wiring}', '#define RR_MD_STEP_AOT 1',
             f'#define RR_MD_PAL {int(standard == "pal")}', f'#define RR_MD_SIX_BUTTONS {int(b"6" in rom.data[0x190:0x1a0])}']
    text = '\n'.join(lines) + '\n' + megadrive_multitap.header_lines(rom) + f'#define RR_MD_OVERSEAS {int(bool(places & (8 if standard == "pal" else 4)))}\n'
    write_if_changed(project / 'retro_md_game.h', text.encode('utf-8'))


def _layout(project: Path, compiler: Path, rom: Cartridge16) -> None:
    """The engine's own discovery pass: only its layout file is linked. It reads the code at the cartridge's start, before the adapter is on."""
    config = ('[game]\noutput_prefix="game"\njump_table_autodiscovery=true\n\n[ram_layout]\ngame_mode=0\nvint_runcount=0\nvint_routine=0\nplc_pending=0\n'
              'player_object=0\nlevel_modes=[]\ninitial_ssp=0x1000000\nvbla_stack=0x1000000\nintr_stack=0x1000000\n\n[functions]\n'
              f'extra=[{ENTRY:#x}]\n')
    write_if_changed(project / 'game.toml', config.encode('utf-8'))
    megadrive.generate(compiler, project, project / 'cartridge.bin', instruction_map=True)


def _boot_header(project: Path, rom: Cartridge16, title: str, standard: str, runs: bool) -> None:
    """`s32x_game.h`: the board's settings and the images of our boot."""
    from . import __version__
    def image(name: str, data: bytes) -> str:
        rows = ',\n'.join('    ' + ','.join(str(byte) for byte in data[i:i + 32]) for i in range(0, len(data), 32))
        return f'static const uint8_t {name}[{len(data)}] = {{\n{rows}}};\n'
    text = ('#pragma once\n#include <stdint.h>\n'
            f'#define RR_S32X_TITLE {json.dumps(title, ensure_ascii=True)}\n#define RR_S32X_VERSION {json.dumps(__version__)}\n'
            f'#define RR_S32X_RUNS {int(runs)}\n#define RR_S32X_RTS {"UINT32_MAX" if _rts(rom.data) is None else _rts(rom.data)}\n#define RR_S32X_PAL {int(standard == "pal")}\n#define RR_S32X_ROM_BYTES {len(_padded(rom.data))}u\n' +
            image('rr_s32x_boot_master', s32x_board.master(rom.data)) + image('rr_s32x_boot_slave', s32x_board.slave()) +
            image('rr_s32x_vectors', s32x_board.vectors()))
    write_if_changed(project / 's32x_game.h', text.encode('utf-8'))


def _state_header(project: Path, rom: Cartridge16, title: str, standard: str) -> None:
    """Whose a quick state is: this machine's, this cartridge's, and this layout's. Its Mega Drive half and the board's structures are kept as they are, so
    every file they are declared in is in the key; a state of another build is refused, never read."""
    key = hashlib.sha256(f's32x-state-1:{target_id()}:'.encode())
    for path in sorted([*(project / name for name in (*BOARD, *CHAIN, 'md_backend.c')), *(project / 'native').glob('*.c'), *(project / 'sh2core').rglob('*.h'),
                        *(project / 'engine/runner').rglob('*.h'), *project.glob('md_*.h'), *project.glob('md_*.inc')]):
        key.update(path.relative_to(project).as_posix().encode() + b'\0' + path.read_bytes())
    text = (f'#pragma once\n#define RR16_STATE_SYSTEM {STATE_SYSTEM}\n#define RR16_STATE_PAL {int(standard == "pal")}\n#define RR16_STATE_ROM {json.dumps(rom.sha256)}\n'
            f'#define RR16_STATE_ABI {json.dumps(key.hexdigest())}\n#define RR16_STATE_NAME {json.dumps(Path(executable_name(title)).stem, ensure_ascii=True)}\n')
    (project / 'retro16_state_config.h').write_text(text, encoding='ascii', newline='\n')


def _notices(engine: Path) -> str:
    """The declared components, then what only the pinned engine carries (the Mega Drive half's own list, console16._notice)."""
    from .notices import notice_text
    external = engine / 'runner/external'
    extra = [(name, (external / name / file).read_text(encoding='utf-8')) for name, file in ENGINE_NOTICES]
    header = (external / 'minicoro/minicoro.h').read_text(encoding='utf-8')
    first = header.index('Copyright (C) 2004-2016 Mike Pall.')
    return notice_text('s32x', extra=[*extra, ('minicoro assembly', header[first:header.index('*/', first)])])


def _resources(project: Path, rom: Cartridge16, engine: Path, title: str, standard: str, presentation: dict | None, emit) -> dict:
    """The cartridge, the notices, the export's identity and, for a game a player keeps, its icon and version block."""
    from .resources import embed_resources
    artwork, metadata = {'embedded': False, 'source': 'disabled'}, {}
    (project / 'game_resources.rc').write_text('', encoding='utf-8')
    if presentation is not None:
        from .artwork import prepare_icon
        from .core import ROOT
        from .metadata import write_game_metadata
        from .paths import boxart_cache_directory
        artwork = prepare_icon(project, rom.path, title, Path(presentation.get('boxart_dir') or ROOT / 'BoxArt' / 'Sega 32X').resolve(), explicit=presentation.get('cover'),
                               online=presentation.get('online_cover', True), enabled=presentation.get('use_cover', True), cache_directory=boxart_cache_directory('s32x'),
                               system_id='s32x', emit=emit)
        metadata = write_game_metadata(project, title, executable_name(title), light_phaser=False, icon=artwork['embedded'], standard=standard, system_id='s32x')
    write_if_changed(project / 'game_legal.md', _notices(engine).encode('utf-8'))
    write_if_changed(project / 'game_identity.bin', export_identity_marker(rom.sha256))
    with (project / 'game_resources.rc').open('a', encoding='utf-8', newline='\n') as file:
        file.write('102 RCDATA "game_legal.md"\n103 RCDATA "cartridge.bin"\n104 RCDATA "game_identity.bin"\n')
    embed_resources(project, {102: project / 'game_legal.md', 103: project / 'cartridge.bin', 104: project / 'game_identity.bin'})
    return {'artwork': artwork, 'windows_metadata': metadata}


def stage(project: Path, rom: Cartridge16, engine: Path, compiler: Path, *, entries=frozenset(), ram_variants=(), z80_variants=(), sh2_rows=(), standard: str | None = None,
          title: str | None = None, presentation: dict | None = None, emit: Callable[[str], None] = print) -> dict:
    """Everything the game is built from, in `project`. `entries`: places of the cartridge where the 68000 was seen; `ram_variants`: its code in work RAM;
    `sh2_rows`: what the two SH-2 were seen to run (s32x_sh2.py), nothing for a machine that interprets them."""
    title, standard = title or rom.title, standard or ('pal' if rom.standard == 'pal' else 'ntsc')
    half = Cartridge16(rom.path, rom.data, 'md', rom.title, rom.standard, rom.mapping)
    write_if_changed(project / 'cartridge.bin', rom.data)
    guns16.write_header(project, half)
    _specification(project, rom, title, standard)
    if not any((project / 'generated').glob('*_layout.c')):
        _layout(project, compiler, rom)
    analysis = megadrive_codegen.generate_steps(engine, project, _by_place(half), {ENTRY} | set(entries) | {at for at in (_rts(rom.data),) if at is not None}, ram_variants)
    console16._write_build(project, engine, 'md', title, half)
    _boot_header(project, rom, title, standard, bool(sh2_rows))
    megadrive_z80.generate(project, engine, z80_variants)                   # the Mega Drive's own pass reads the player's Mega Drive library: nothing of a 32X is there
    if sh2_rows:
        analysis |= s32x_sh2.generate(project / 'sh2', sh2_rows, rom.data)
    for folder, names in (('s32x_machine', BOARD), ('sh2_chain', CHAIN)):
        for name in names:
            write_if_changed(project / name, (ASSETS / 'native' / folder / name).read_bytes().replace(b'\r\n', b'\n'))
    sh2_core.stage(project / 'sh2core')
    s32x_patch.apply(project, s32x_sh2.sources() if sh2_rows else [])
    _state_header(project, rom, title, standard)
    analysis |= _resources(project, rom, engine, title, standard, presentation, emit)
    emit(f'{analysis["translated_instructions"]} native 68000 instructions, {analysis["guarded_ram_variants"]} guarded RAM variants.')
    return analysis


def build(project: Path, sdl: Path, *, optimize: bool = False, emit: Callable[[str], None] = print) -> Path:
    """The game's executable. `optimize`: with the Mega Drive's own cross-file optimization and profile of a short private run (console16_optimization.build_game), the SH-2 side
    included; they change how fast the same C runs, never what it does, and the routes are played and compared after it."""
    program, generator = toolchain()
    folder = project / 'build'
    if optimize:
        from .console16_optimization import build_game
        build_game(project, program, generator, sdl, emit, 'md')
        return build_executable(folder, 'game')
    run([program, '-S', project, '-B', folder, '-G', generator, *cmake_target_args(), f'-DCMAKE_PREFIX_PATH={sdl.as_posix()}', '-DCMAKE_BUILD_TYPE=Release',
         '-DRR16_PROFILE_MODE=', '-DRR16_CLANG_PGO=OFF'],
        log=project / 'build.log', timeout=600)
    run([program, '--build', folder, '--config', 'Release', '--target', 'game', '--parallel', build_jobs()], log=project / 'build.log', timeout=BUILD_TIMEOUT)
    built = build_executable(folder, 'game')
    if not built.is_file():
        raise ConversionError(f'The game was not built (see {project / "build.log"}).')
    return built
