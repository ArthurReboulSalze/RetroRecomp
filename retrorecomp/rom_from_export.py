"""The game's original read back from its own exported executable, when it is nowhere to be found (13 December 2026).

A reconversion or an update asks for the player's ROM, disc or disks; the exported game already holds them. This module takes it back without
running the game: a packed export is unpacked on a scratch copy with the converter's own UPX, then the bytes are read from the
program's embedded resource (Windows) or symbols (Linux), or, for the machines whose cartridge is compiled into the program as a
C array, found by the marks the cartridge itself carries. The rule that makes it safe: bytes are used only when their SHA-256
equals the game's recorded identity (`game.identity`); anything else is None and the ROM is asked for as before. Nothing is
written beside the game or the player's files. An interface module: no stamp hashes it.

Three machines keep more than one file. A PlayStation game ends with its whole disc, uncompressed (psx_pack): the disc is written
out again and its digests must give the game's identity. An Atari ST game holds its disk images, each proved by the SHA-256 the
report lists. An Amiga game holds its install's files, proved by the report's `recovery` record (conversions from 13 December
2026; older ones ask for the archive). Where the original was an archive, the rebuilt one stands for it (recovered.py).

The tables below say where each machine keeps it (verified on real exports for SMS, GB, NES, MD, GBA, N64 and MSX; the
others use the same resource id in their converter).
"""
from __future__ import annotations

import hashlib
import io
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile
import zipfile

from . import packing, recovered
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
# Machines whose original is one or several files, each with its own reader below.
FILE_SETS = ('psx', 'atarist', 'amiga', 'a1200')
MAX_EXECUTABLE = 1 << 30
MAX_DISC_EXECUTABLE = 4 << 30        # up to a multi-disc PlayStation game
SPARE = 512 << 20                    # left free on the scratch disk beside a PlayStation disc
PBP_REACH = 64 << 20                 # how far before its first disc an EBOOT's header may be
MAX_HASHED_CANDIDATES = 4000
GAMEBOY_LOGO = bytes.fromhex('CEED6666CC0D000B03730083000C000D0008111F8889000EDCCC6EE6DDDDD999BBBB6763'
                             '6E0EECCCDDDC999FBBB9333E')
SEGA_MARK = b'TMR SEGA'
SEGA_HEADERS = (0x1FF0, 0x3FF0, 0x7FF0)
STANDARD_SIZES = tuple(1 << bits for bits in range(13, 23)) + (48 * 1024,)


def supports(system: str) -> bool:
    return system in SUFFIXES or system in FILE_SETS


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
                        start = offset(rva) if size else 0      # an empty file may point at the section's very end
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


def _program(executable: Path) -> tuple[bytes, dict]:
    """(the unpacked program, its resources)."""
    with tempfile.TemporaryDirectory(prefix='rr-unpack-') as folder:
        data = _unpack(executable, Path(folder))
    return data, {**_elf_resources(data), **_pe_resources(data)}


def recover(executable, system: str, identity: str, *, size: int | None = None) -> bytes | None:
    """The cartridge of the exported `executable` of `system`, or None; the returned bytes hash to `identity`."""
    executable = Path(executable)
    if system not in SUFFIXES or not identity or not executable.is_file() or executable.stat().st_size > MAX_EXECUTABLE:
        return None
    try:
        data, resources = _program(executable)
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


def _stem(game, report: dict) -> str:
    """The dump's own name when the report or the library has it, else the game's title."""
    rom = report.get('rom') or {}
    for value in (game.source, rom.get('name'), report.get('source_rom'), rom.get('path')):
        stem = Path(str(value or '').replace('\\', '/')).stem.strip()
        if stem and stem.casefold() not in ('rom', 'cartridge'):
            return stem
    return ''.join(c for c in game.title if c not in '<>:"/\\|?*').strip(' .') or 'game'


def file_name(game, report: dict) -> str:
    """A cartridge's file name: the dump's own, with the reader's extension."""
    return _stem(game, report) + SUFFIXES[game.system]


# ---- PlayStation: the disc the game ends with (psx_pack.write_embedded) ----------------------------------------------------

def _copy(stream, start: int, size: int, target: Path) -> None:
    stream.seek(start)
    with open(target, 'wb') as out:
        while size:
            chunk = stream.read(min(8 << 20, size))
            if not chunk:
                raise ValueError('the game is shorter than its pack says')
            out.write(chunk)
            size -= len(chunk)


def _pbp_start(stream, image: int) -> int | None:
    """Where the EBOOT whose first disc image is at `image` begins: the nearest PBP header before it whose data section holds it."""
    base = max(0, image - PBP_REACH)
    stream.seek(base)
    block = stream.read(image - base)
    at = block.rfind(b'\0PBP')
    while at >= 0:
        if at + 40 <= len(block):
            data = base + at + struct.unpack_from('<I', block, at + 36)[0]
            if data <= image:
                stream.seek(data)
                if stream.read(8) in (b'PSISOIMG', b'PSTITLEI'):
                    return base + at
        at = block.rfind(b'\0PBP', 0, at)
    return None


def _without_audio_gaps(sheet: str) -> str:
    """The sheet without the INDEX 00 of an audio track that follows an audio track: the game's sheet adds the silent gap a
    player's sheet did not list (psx_pack._stored_gap), and the identity is the player's sheet's."""
    lines, kinds = [], []
    for line in sheet.split('\r\n'):
        words = line.split()
        if words[:1] == ['TRACK']:
            kinds.append(words[2])
        if words[:2] == ['INDEX', '00'] and kinds[-2:] == ['AUDIO', 'AUDIO']:
            continue
        lines.append(line)
    return '\r\n'.join(lines)


def _psx_files(game, report: dict, directory: Path) -> Path | None:
    from . import cover_apply, psx
    executable = Path(game.executable)
    if executable.stat().st_size > MAX_DISC_EXECUTABLE:
        return None
    held = cover_apply.held_disc(executable)
    if held is None or held.kind != 'psx':
        return None
    stem = _stem(game, report)
    images = [offsets[0] for _, kind, offsets, _, _ in held.files if kind == 'pbp']
    with open(executable, 'rb') as stream:
        if images:                       # an EBOOT was appended whole: it is taken back as it was
            image = min(images)
            start = _pbp_start(stream, image)
            end = min([offsets[0] for _, kind, offsets, _, _ in held.files if kind == 'raw' and offsets[0] > image],
                      default=held.body_end)
            if start is None or shutil.disk_usage(directory).free < end - start + SPARE:
                return None
            primary = directory / (stem + '.pbp')
            _copy(stream, start, end - start, primary)
            return primary if psx.read_input(primary).sha256 == game.identity else None
        sheets = [line.split(' ')[1] for line in held.lines if line]
        files = {name: (offsets[0], size) for name, _, offsets, size, _ in held.files}
        if shutil.disk_usage(directory).free < sum(size for _, size in files.values()) + SPARE:
            return None
        discs, cues = [], []
        for number, sheet in enumerate(sheets, start=1):
            base = stem if len(sheets) == 1 else f'{stem} (Disc {number})'
            kind = sheet.rsplit('.', 1)[-1]
            for name, (offset, size) in files.items():
                part = re.fullmatch(rf'disc{number}(?:-\d+\.bin|\.ccd|\.img|\.sub|\.cue)', name)
                if part:
                    target = directory / (name if '-' in name else base + Path(name).suffix)
                    _copy(stream, offset, size, target)
            discs.append(base + '.' + kind)
            if kind == 'cue':
                cues.append(directory / (base + '.cue'))
    if not discs:
        return None
    primary = directory / discs[0]
    if len(discs) > 1:
        primary = directory / (stem + '.m3u')
        primary.write_text(''.join(name + '\n' for name in discs), encoding='utf-8')
    if psx.read_input(primary).sha256 == game.identity:
        return primary
    changed = False
    for cue in cues:
        sheet = cue.read_bytes().decode('ascii')
        other = _without_audio_gaps(sheet)
        if other != sheet:
            cue.write_bytes(other.encode('ascii'))
            changed = True
    return primary if changed and psx.read_input(primary).sha256 == game.identity else None


# ---- Atari ST: the disk images as they are ------------------------------------------------------------------------------

def _st_files(game, report: dict, directory: Path) -> Path | None:
    from .atarist_conversion import FIRST_DISK_RESOURCE
    rom = report.get('rom') or {}
    disks = rom.get('disks') or []
    if rom.get('sha256') != game.identity or not disks:
        return None
    _, resources = _program(Path(game.executable))
    found = [resources.get(FIRST_DISK_RESOURCE + 1 + n) for n in range(len(disks))]
    if any(data is None or _digest(data) != disk['sha256'] for data, disk in zip(found, disks)):
        return None
    if resources.get(FIRST_DISK_RESOURCE + 1 + len(disks)) is not None:
        return None                      # the game holds a disk the report does not name
    if len(disks) == 1 and disks[0]['sha256'] == game.identity:     # the player gave the image itself
        target = directory / (_stem(game, report) + '.' + disks[0]['format'])
        target.write_bytes(found[0])
        return target
    if rom.get('format') != 'atarist-zip':
        return None
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_STORED) as archive:
        for data, disk in zip(found, disks):
            archive.writestr(zipfile.ZipInfo(Path(disk['name']).name), data)
    blob = buffer.getvalue()
    target = directory / (_stem(game, report) + '.zip')
    target.write_bytes(blob)
    recovered.claim(target, recovered.Claim(_digest(blob), game.identity))
    return target


# ---- Amiga: the install's slave and data files -----------------------------------------------------------------------------

def _lha(members: list) -> bytes:
    """An archive of `members` ((name, bytes), '/' separated), stored without compression (level 0 headers)."""
    from . import amiga_lha
    out = bytearray()
    for name, data in members:
        raw = name.replace('/', '\\').encode('latin-1')
        if len(raw) > 233:
            raise ValueError('a name too long for the archive')
        header = (b'-lh0-' + struct.pack('<IIIBBB', len(data), len(data), 0, 0x20, 0, len(raw)) + raw
                  + struct.pack('<H', amiga_lha.crc16(data)))
        out += bytes((len(header), sum(header) & 0xFF)) + header + data
    out.append(0)
    return bytes(out)


def _amiga_files(game, report: dict, directory: Path) -> Path | None:
    from . import amiga_whdload
    rom, record = report.get('rom') or {}, report.get('recovery')
    if rom.get('sha256') != game.identity or not isinstance(record, dict):
        return None                      # an older export: nothing proves its files
    _, resources = _program(Path(game.executable))
    slave_name, slave_sha = record['slave']
    names = [name for name, _ in record['files']]
    found = [resources.get(301 + n) for n in range(len(names))]
    slave = resources.get(300)
    if slave is None or _digest(slave) != slave_sha or resources.get(301 + len(names)) is not None:
        return None
    if any(data is None or _digest(data) != sha for data, (_, sha) in zip(found, record['files'])):
        return None
    prefix = record['data_dir'] + '/' if record['data_dir'] else ''
    members = [(slave_name, slave)] + [(prefix + name, data) for name, data in zip(names, found)]
    if record.get('icon') and record.get('tooltypes'):
        # The icon's ToolTypes alone, in the framing the converter reads: no byte of the player's icon is kept in the report.
        texts = [text.encode('latin-1') + b'\0' for text in record['tooltypes']]
        members.append((record['icon'], b''.join(struct.pack('>I', len(text)) + text for text in texts)))
    if len({name.lower() for name, _ in members}) != len(members):
        return None
    blob = _lha(members)
    install = amiga_whdload.install(blob, choose=slave_name)
    if install.data_dir.lower() != record['data_dir'].lower() or sorted(install.files) != names:
        return None
    original = Path(str(rom.get('path') or report.get('source_rom') or rom.get('name') or '').replace('\\', '/'))
    folder = directory / original.parent.name if original.parent.name else directory   # a CD32 install is told by its folder
    folder.mkdir(exist_ok=True)
    target = folder / (original.name or _stem(game, report) + '.lha')                  # an NTSC one by its file name
    target.write_bytes(blob)
    recovered.claim(target, recovered.Claim(_digest(blob), game.identity, rom.get('archive_sha256', ''),
                                            rom.get('variant', ''), slave_name))
    return target


def available(game) -> bool:
    """Whether the game's own executable gives its original back (takes it into a scratch folder, then forgets it)."""
    if not supports(game.system):
        return False
    with tempfile.TemporaryDirectory(prefix='rr-rom-') as folder:
        try:
            return write(game, folder) is not None
        finally:
            recovered.forget(folder)


def write(game, directory) -> Path | None:
    """The original written into `directory` (a scratch folder of the caller's, removed by it, its claims forgotten with
    `recovered.forget`): the file a conversion reads, or None."""
    report = _report(game)
    directory = Path(directory)
    reader = {'psx': _psx_files, 'atarist': _st_files, 'amiga': _amiga_files, 'a1200': _amiga_files}.get(game.system)
    if reader is not None:
        try:
            return reader(game, report, directory)
        except (OSError, RuntimeError, subprocess.SubprocessError, ValueError, KeyError, TypeError, IndexError,
                struct.error):
            return None
    data = recover(game.executable, game.system, game.identity, size=_size(report))
    if data is None:
        return None
    target = directory / file_name(game, report)
    target.write_bytes(data)
    return target
