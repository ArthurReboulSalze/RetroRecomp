"""The cartridge read back from the game's own exported executable, when the ROM is nowhere to be found (13 December 2026).

A reconversion or an update asks for the player's ROM; the exported game already holds it. This module takes it back without
running the game: a packed export is unpacked on a scratch copy with the converter's own UPX, then the bytes are read from the
program's embedded resource (Windows) or symbols (Linux), or, for the machines whose cartridge is compiled into the program as a
C array, found by the marks the cartridge itself carries. The rule that makes it safe: bytes are used only when their SHA-256
equals the game's recorded identity (`game.identity`); anything else is None and the ROM is asked for as before. Nothing is
written beside the game or the player's files. An interface module: no stamp hashes it.

The tables below say where each machine keeps it (verified on real exports for SMS, GB, NES, MD, GBA, N64 and MSX; the
others use the same resource id in their converter).
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import struct
import subprocess
import tempfile

from . import packing
from .paths import ASSETS

# Resource ids (RCDATA on Windows, rr_resource_<id> symbols on Linux) holding the cartridge, per machine. ZX Spectrum games
# embed a machine image built from the snapshot, not the file: not here.
RESOURCES = {'nes': (103,), 'md': (103,), 'snes': (103,), 'sg1000': (103,), 'coleco': (103,), 'pce': (103,),
             'msx': (103,), 'msx2': (103,), 'msx2plus': (103,), 'gba': (201,), 'n64': (298,)}
# Machines whose cartridge is a C array in the program (sms_rom[] of sega8_conversion, gb-recompiled's rom.c): found by marks.
ARRAYS = {'sms': 'sega', 'gg': 'sega', 'gb': 'gameboy', 'gbc': 'gameboy'}
# The extension the conversion's reader expects (the file keeps the dump's own name: the gun tables look at it).
SUFFIXES = {'sms': '.sms', 'gg': '.gg', 'gb': '.gb', 'gbc': '.gbc', 'nes': '.nes', 'md': '.md', 'snes': '.sfc', 'gba': '.gba',
            'n64': '.z64', 'pce': '.pce', 'sg1000': '.sg', 'coleco': '.col', 'msx': '.mx1', 'msx2': '.mx2', 'msx2plus': '.mx2'}
MAX_EXECUTABLE = 1 << 30
MAX_HASHED_CANDIDATES = 4000
GAMEBOY_LOGO = bytes.fromhex('CEED6666CC0D000B03730083000C000D0008111F8889000EDCCC6EE6DDDDD999BBBB6763'
                             '6E0EECCCDDDC999FBBB9333E')
SEGA_MARK = b'TMR SEGA'
SEGA_HEADERS = (0x1FF0, 0x3FF0, 0x7FF0)
STANDARD_SIZES = tuple(1 << bits for bits in range(13, 23)) + (48 * 1024,)


def supports(system: str) -> bool:
    return system in SUFFIXES


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _unpack(executable: Path, scratch: Path) -> bytes:
    """The program as built: the export itself when it is not packed, else `upx -d` of it on a scratch copy."""
    target = scratch / 'unpacked'
    flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
    private = None
    if os.name == 'nt':
        tool = ASSETS / 'assets/tools/upx.exe'
        if not tool.is_file() or _digest(tool.read_bytes()) != packing.UPX_SHA256:
            raise RuntimeError('Bundled UPX 5.3.0 is missing or failed its integrity check.')
    else:
        tool, private = packing._linux_tool(scratch)
    try:
        done = subprocess.run([str(tool), '-d', '-q', '-o', str(target), str(executable)], capture_output=True,
                              timeout=packing.upx_timeout(executable), creationflags=flags)
    finally:
        if private is not None:
            private.unlink(missing_ok=True)
    return (target if done.returncode == 0 and target.is_file() else executable).read_bytes()


def _pe_resources(data: bytes) -> dict:
    """{id: bytes} of the RCDATA resources of a PE program (read, never loaded); {} when it is not one."""
    try:
        if data[:2] != b'MZ':
            return {}
        pe = struct.unpack_from('<I', data, 0x3C)[0]
        if data[pe:pe + 4] != b'PE\0\0':
            return {}
        count = struct.unpack_from('<H', data, pe + 6)[0]
        optional_size = struct.unpack_from('<H', data, pe + 20)[0]
        optional = pe + 24
        magic = struct.unpack_from('<H', data, optional)[0]
        directory = optional + (112 if magic == 0x20B else 96) + 2 * 8      # the resource table is data directory 2
        root_rva = struct.unpack_from('<I', data, directory)[0]
        sections = []
        for index in range(count):
            _, vsize, vaddress, raw_size, raw_offset = struct.unpack_from('<8sIIII', data, optional + optional_size + 40 * index)
            sections.append((vaddress, max(vsize, raw_size), raw_offset))

        def offset(rva):
            for address, size, raw in sections:
                if address <= rva < address + size:
                    return raw + rva - address
            raise ValueError('address outside the sections')
        base = offset(root_rva)

        def entries(table):
            named, numbered = struct.unpack_from('<HH', data, table + 12)
            for index in range(named + numbered):
                name, where = struct.unpack_from('<II', data, table + 16 + 8 * index)
                yield name, base + (where & 0x7FFFFFFF), bool(where & 0x80000000)

        found = {}
        for kind, types, is_type in entries(base):
            if kind != 10 or not is_type:                                  # RT_RCDATA
                continue
            for identifier, ids, is_id in entries(types):
                if not is_id or identifier & 0x80000000:
                    continue
                for _, leaf, is_leaf_dir in entries(ids):
                    if not is_leaf_dir:
                        rva, size = struct.unpack_from('<II', data, leaf)
                        start = offset(rva)
                        if start + size <= len(data):
                            found[identifier] = data[start:start + size]
                        break
        return found
    except (struct.error, ValueError, IndexError):
        return {}


def _elf_resources(data: bytes) -> dict:
    """{id: bytes} of the rr_resource_<id> symbols of a 64-bit ELF program; {} when it has none."""
    try:
        if data[:5] != b'\x7fELF\x02' or data[5] != 1:
            return {}
        shoff = struct.unpack_from('<Q', data, 0x28)[0]
        entry_size, count = struct.unpack_from('<HH', data, 0x3A)
        sections = [struct.unpack_from('<IIQQQQIIQQ', data, shoff + entry_size * index) for index in range(count)]
        found = {}
        for section in sections:
            if section[1] != 2:                                            # SHT_SYMTAB
                continue
            strings = sections[section[6]]
            names = data[strings[4]:strings[4] + strings[5]]
            symbols = {}
            for at in range(section[4], section[4] + section[5], section[9] or 24):
                name, _, _, index, value, _ = struct.unpack_from('<IBBHQQ', data, at)
                label = names[name:names.find(b'\0', name)]
                if label.startswith(b'rr_resource_') and 0 < index < len(sections):
                    home = sections[index]
                    symbols[label] = value - home[3] + home[4]
            for label, start in symbols.items():
                suffix = label[len(b'rr_resource_'):]
                end = symbols.get(label + b'_end')
                if suffix.isdigit() and end is not None and 0 <= start <= end <= len(data):
                    found[int(suffix)] = data[start:end]
        return found
    except (struct.error, ValueError, IndexError):
        return {}


def _positions(data: bytes, mark: bytes):
    at = data.find(mark)
    while at >= 0:
        yield at
        at = data.find(mark, at + 1)


def _array_candidates(data: bytes, family: str, size: int | None):
    """(start, length) windows where a cartridge compiled as an array may be, the likeliest first."""
    if family == 'gameboy':
        for at in _positions(data, GAMEBOY_LOGO):
            start = at - 0x104
            if start < 0:
                continue
            code = data[start + 0x148:start + 0x149]
            if code and code[0] <= 8:
                yield start, 0x8000 << code[0]
            if size:
                yield start, size
        return
    lengths = (size,) if size else STANDARD_SIZES
    for at in _positions(data, SEGA_MARK):                                 # the header most Sega cartridges carry
        for header in SEGA_HEADERS:
            for length in lengths:
                yield at - header, length
    for length in lengths:                                                 # sms_rom_size follows the array (without the mark)
        for at in _positions(data, struct.pack('<Q', length)):
            for padding in range(8):
                yield at - padding - length, length


def _from_array(data: bytes, family: str, size: int | None, identity: str) -> bytes | None:
    tried = set()
    for start, length in _array_candidates(data, family, size):
        if start < 0 or length <= 0 or start + length > len(data) or (start, length) in tried:
            continue
        tried.add((start, length))
        window = data[start:start + length]
        if _digest(window) == identity:
            return window
        if len(tried) >= MAX_HASHED_CANDIDATES:
            break
    return None


def recover(executable, system: str, identity: str, *, size: int | None = None) -> bytes | None:
    """The cartridge of the exported `executable` of `system`, or None; the returned bytes hash to `identity`."""
    executable = Path(executable)
    if not supports(system) or not identity or not executable.is_file() or executable.stat().st_size > MAX_EXECUTABLE:
        return None
    try:
        with tempfile.TemporaryDirectory(prefix='rr-unpack-') as folder:
            data = _unpack(executable, Path(folder))
        resources = {**_elf_resources(data), **_pe_resources(data)}
        for identifier in RESOURCES.get(system, ()):
            found = resources.get(identifier)
            if found is not None and _digest(found) == identity:
                return found
        family = ARRAYS.get(system)
        return _from_array(data, family, size, identity) if family else None
    except (OSError, RuntimeError, subprocess.SubprocessError, ValueError):
        return None


class Embedded:
    """The source of a game whose ROM is read from its own executable when it is converted (reconvert_run)."""


def _report(game) -> dict:
    from .compiled_games import read_json
    try:
        return read_json(game.report) if game.report else {}
    except (OSError, ValueError, TypeError):
        return {}


def _size(report: dict) -> int | None:
    rom = report.get('rom') or {}
    value = rom.get('bytes') or rom.get('size')
    return value if isinstance(value, int) and value > 0 else None


def file_name(game, report: dict) -> str:
    """The dump's own name when the report or the library has it, else the game's title, with the reader's extension."""
    rom = report.get('rom') or {}
    for value in (game.source, rom.get('name'), report.get('source_rom'), rom.get('path')):
        stem = Path(str(value or '').replace('\\', '/')).stem.strip()
        if stem and stem.casefold() not in ('rom', 'cartridge'):
            break
    else:
        stem = ''.join(c for c in game.title if c not in '<>:"/\\|?*').strip(' .') or 'game'
    return stem + SUFFIXES[game.system]


def available(game) -> bool:
    """Whether the game's own executable gives its cartridge back (reads it, then forgets it)."""
    return supports(game.system) and recover(game.executable, game.system, game.identity,
                                             size=_size(_report(game))) is not None


def write(game, directory) -> Path | None:
    """The cartridge written into `directory` (a scratch folder of the caller's, removed by it), or None."""
    report = _report(game)
    data = recover(game.executable, game.system, game.identity, size=_size(report))
    if data is None:
        return None
    target = Path(directory) / file_name(game, report)
    target.write_bytes(data)
    return target
