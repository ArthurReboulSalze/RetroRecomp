"""The Sega 32X game's project: the Mega Drive half as the Mega Drive's own conversion stages it, joined to the adapter (docs/SEGA_32X.md).

`console16` writes the Mega Drive's project for this cartridge: its adapted runtime, its 68000 and Z80 translation, its host. Nothing of it is copied here
and nothing of it is changed at its source: `s32x_patch.py` edits the files of this project only, and stops when an anchor moved. The adapter's board, the
SH-2 chain and the boot come beside them.

The 68000 runs the same cartridge bytes at three places: `$000000` before the adapter is on, then `$880000` and the 1 MiB bank at `$900000`. Its native
steps are therefore keyed by the place in the cartridge, as those of a bank-switched Mega Drive cartridge are, and each is guarded by the words it was
made from.
"""
from __future__ import annotations

import json
import re
from dataclasses import replace
from pathlib import Path
from typing import Callable

from . import console16, guns16, megadrive, megadrive_codegen, megadrive_multitap, s32x_board, s32x_patch, s32x_sh2, sh2_core
from .cartridge16 import Cartridge16
from .conversion_common import write_if_changed
from .core import ASSETS, ConversionError, run, toolchain
from .megadrive_rom import megadrive_regions
from .platforms import build_executable, build_jobs, cmake_target_args

BOARD = ('s32x_board.c', 's32x_board.h', 's32x_md.c', 's32x_md.h')
CHAIN = ('sh2_runtime.c', 'sh2_runtime.h', 'sh2_onchip.c', 'sh2_native_ops.h')
ENTRY = 0x3F0                           # the 68000 starts behind the module header on every cartridge read
BUILD_TIMEOUT = 3600


def _padded(data: bytes) -> bytes:
    """The board sees a power of two from 256 KiB: the cartridge, then nothing ($FF)."""
    size = 0x40000
    while size < len(data):
        size *= 2
    return data + b'\xFF' * (size - len(data))


def _by_place(rom: Cartridge16) -> Cartridge16:
    """The cartridge as the 68000's step generator must see it: code reached through windows, so keyed by its place. The generator knows that shape by one
    console name; it reads nothing else of the header."""
    data = rom.data[:0x100] + b'SEGA SSF        ' + rom.data[0x110:]
    return replace(rom, data=data)


def _specification(project: Path, rom: Cartridge16, title: str, standard: str) -> None:
    """`retro_md_game.h`, the Mega Drive half's settings. The interrupt vectors are read on the bus as the machine runs: the two here are used by no path."""
    regions = megadrive_regions(rom.data) or (4 if standard == 'ntsc' else 8)
    lines = ['/* Generated from this exact cartridge, never from another game. */', f'#define RR_MD_TITLE {json.dumps(title, ensure_ascii=True)}',
             f'#define RR_MD_KEY "s32x-{rom.sha256}"', f'#define RR_MD_ROM_BYTES {len(rom.data)}u', f'#define RR_MD_CRC32 0x{rom.crc32:08x}u',
             f'#define RR_MD_ENTRY 0x{ENTRY:06x}u', f'#define RR_MD_VBLANK 0x{ENTRY:06x}u', f'#define RR_MD_HBLANK 0x{ENTRY:06x}u', '#define RR_MD_SONIC 0',
             '#define RR_MD_SEGA_MAPPER 0', '#define RR_MD_EEPROM_KIND 0', '#define RR_MD_EEPROM_WIRING 0', '#define RR_MD_STEP_AOT 1',
             f'#define RR_MD_PAL {int(standard == "pal")}', f'#define RR_MD_SIX_BUTTONS {int(b"6" in rom.data[0x190:0x1a0])}']
    text = '\n'.join(lines) + '\n' + megadrive_multitap.header_lines(rom) + f'#define RR_MD_OVERSEAS {int(bool(regions & (8 if standard == "pal" else 4)))}\n'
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
            f'#define RR_S32X_RUNS {int(runs)}\n#define RR_S32X_PAL {int(standard == "pal")}\n#define RR_S32X_ROM_BYTES {len(_padded(rom.data))}u\n' +
            image('rr_s32x_boot_master', s32x_board.master(rom.data)) + image('rr_s32x_boot_slave', s32x_board.slave()) +
            image('rr_s32x_vectors', s32x_board.vectors()))
    write_if_changed(project / 's32x_game.h', text.encode('utf-8'))


def stage(project: Path, rom: Cartridge16, engine: Path, compiler: Path, *, entries=frozenset(), ram_variants=(), sh2_rows=(), standard: str | None = None,
          title: str | None = None, emit: Callable[[str], None] = print) -> dict:
    """Everything the game is built from, in `project`. `entries`: places of the cartridge where the 68000 was seen; `ram_variants`: its code in work RAM;
    `sh2_rows`: what the two SH-2 were seen to run (s32x_sh2.py), nothing for a machine that interprets them."""
    title, standard = title or rom.title, standard or ('pal' if rom.standard == 'pal' else 'ntsc')
    half = Cartridge16(rom.path, rom.data, 'md', rom.title, rom.standard, rom.mapping)
    write_if_changed(project / 'cartridge.bin', rom.data)
    guns16.write_header(project, half)
    _specification(project, rom, title, standard)
    if not any((project / 'generated').glob('*_layout.c')):
        _layout(project, compiler, rom)
    analysis = megadrive_codegen.generate_steps(engine, project, _by_place(half), {ENTRY} | set(entries), ram_variants)
    console16._write_build(project, engine, 'md', title, half)
    _boot_header(project, rom, title, standard, bool(sh2_rows))
    if sh2_rows:
        analysis |= s32x_sh2.generate(project / 'sh2', sh2_rows)
    for folder, names in (('s32x_machine', BOARD), ('sh2_chain', CHAIN)):
        for name in names:
            write_if_changed(project / name, (ASSETS / 'native' / folder / name).read_bytes().replace(b'\r\n', b'\n'))
    sh2_core.stage(project / 'sh2core')
    s32x_patch.apply(project, s32x_sh2.sources() if sh2_rows else [])
    (project / 'game_resources.rc').write_text('103 RCDATA "cartridge.bin"\n', encoding='utf-8')
    from .resources import embed_resources
    embed_resources(project, {103: project / 'cartridge.bin'})
    emit(f'{analysis["translated_instructions"]} native 68000 instructions, {analysis["guarded_ram_variants"]} guarded RAM variants.')
    return analysis


def build(project: Path, sdl: Path) -> Path:
    """The game's executable, without a training run."""
    program, generator = toolchain()
    folder = project / 'build'
    run([program, '-S', project, '-B', folder, '-G', generator, *cmake_target_args(), f'-DCMAKE_PREFIX_PATH={sdl.as_posix()}', '-DCMAKE_BUILD_TYPE=Release'],
        log=project / 'build.log', timeout=600)
    run([program, '--build', folder, '--config', 'Release', '--target', 'game', '--parallel', build_jobs()], log=project / 'build.log', timeout=BUILD_TIMEOUT)
    built = build_executable(folder, 'game')
    if not built.is_file():
        raise ConversionError(f'The game was not built (see {project / "build.log"}).')
    return built
