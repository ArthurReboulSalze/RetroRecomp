"""The encrypted processors of Sega's arcade boards, undone at the conversion with the key file of the player's own romset.

FD1094 and FD1089 (68000) and MC-8123 (Z80), through a small C program compiled once from MAME's algorithms (native/sega_arcade/decrypt_tool.c,
licenses/sega-arcade.md). The key goes to that program by a pipe: it is written nowhere, and neither it nor a state's number is ever printed,
reported or put in a game. A game carries the decrypted images, the way it carries the rest of the player's own ROMs.
"""
from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import subprocess

from .core import run, run_process, serialized_setup, toolchain
from . import taken_keys
from .conversion_common import write_if_changed
from .paths import ASSETS, ROOT
from .platforms import build_executable, build_jobs, cmake_target_args

KEY_BYTES = 8192
SOURCES = ('decrypt_tool.c', 'fd1089.c', 'fd1089.h', 'fd1094.c', 'fd1094.h', 'mc8123.c', 'mc8123.h')


@dataclass(frozen=True)
class States:
    """What an FD1094 executes: one image of the ROM for each state its program can reach, numbered by their place. 0 is the reset's, 1 the
    interrupts'. `table`: two bytes an image, whether the program can ask for it and the state it asks for (the number in its own instructions)."""
    images: tuple[bytes, ...]
    table: bytes


@serialized_setup
def tool() -> Path:
    project = ROOT / '.build/sega-decrypt'
    project.mkdir(parents=True, exist_ok=True)
    for name in SOURCES:
        write_if_changed(project / name, (ASSETS / 'native/sega_arcade' / name).read_bytes())
    write_if_changed(project / 'CMakeLists.txt', ('''cmake_minimum_required(VERSION 3.20)
project(RetroSegaDecrypt C)
set(CMAKE_C_STANDARD 11)
add_executable(sega_decrypt decrypt_tool.c fd1089.c fd1094.c mc8123.c)
''').encode())
    cmake, generator = toolchain()
    run([cmake, '-S', project, '-B', project / 'build', '-G', generator, '-DCMAKE_BUILD_TYPE=Release', *cmake_target_args()], log=project / 'build.log')
    run([cmake, '--build', project / 'build', '--config', 'Release', '--parallel', build_jobs()], log=project / 'build.log')
    return build_executable(project / 'build', 'sega_decrypt')


def _run(kind: str, rom: bytes, key: bytes, label: str, address: int = 0) -> bytes:
    if (taken := taken_keys.answer(key, kind, address, len(rom))) is not None:
        return taken                    # a set without its key file: what its own game holds (taken_keys)
    if len(key) != KEY_BYTES:
        raise ValueError(f'{label}: the key file of the encrypted processor has the wrong size.')
    result = run_process([tool(), kind, str(len(rom)), *([str(address)] if address else [])], stdin=subprocess.PIPE, input=key + rom, capture_output=True, timeout=300,
                         creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    if result.returncode:
        raise ValueError(f'{label}: the program of the encrypted processor cannot be read ({result.returncode}).')
    return result.stdout


def fd1094(rom: bytes, key: bytes, label: str) -> States:
    out = _run('fd1094', rom, key, label)
    count = out[0] if out else 0
    if count < 2 or len(out) != 1 + count * (2 + len(rom)):
        raise ValueError(f'{label}: the decryption gave an incomplete answer.')
    table, images = out[1:1 + 2 * count], out[1 + 2 * count:]
    return States(tuple(images[n * len(rom):(n + 1) * len(rom)] for n in range(count)), table)


def two_images(kind: str, rom: bytes, key: bytes, label: str, address: int = 0) -> tuple[bytes, bytes]:
    """(what the processor executes, what it reads as data): 'fd1089a', 'fd1089b' or 'mc8123'. `address`: where an FD1089 reads the ROM, which is part of its rule."""
    out = _run(kind, rom, key, label, address)
    if len(out) != 2 * len(rom):
        raise ValueError(f'{label}: the decryption gave an incomplete answer.')
    return out[:len(rom)], out[len(rom):]
