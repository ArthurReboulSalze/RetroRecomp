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

PC Engine CD, CD-i, Mega-CD, MSX2+ disk games, CPC, X68000 and Commodore 64 games hold their discs or disks too, and an adventure game its files
(proved by the `recovery` record, its identity being of names and sizes only). A PC Engine CD made from a CUE
sheet needs the report's `recovery` record (the sheet itself and each image's digest). A CD-i or Mega-CD disc comes back as a CUE
sheet and one image a track, proved by the digest of the disc's sectors. Where an export cannot give its original back, the window
says why.

An arcade game holds the board's memory, and a Neo Geo game one image of its cartridge, as the loaders assembled them from the romset:
the loaders are undone (romset_from_export, neogeo_unprepare) and the files come back in a ZIP, each proved by its checksums, the set by its
identity. A ZX Spectrum snapshot is written again from the machine it describes (zxs_from_export). What a game cannot give back is kept at the
end of its file from 1.20.0 on (kept_original). The key file of an encrypted processor never comes back: such a set asks for its archive.

The tables below say where each machine keeps it (verified on real exports for SMS, GB, NES, MD, GBA, N64 and MSX; the
others use the same resource id in their converter).
"""
from __future__ import annotations

import errno
from functools import partial
import hashlib
import io
import itertools
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile
import threading
import zipfile
import zlib

from . import export_identity, firmware_back, kept_original, packing, recovered, romset_from_export
from .paths import ASSETS

# Resource ids (RCDATA on Windows, rr_resource_<id> symbols on Linux) holding the cartridge as the player gave it, per machine.
RESOURCES = {'nes': (103,), 'md': (103,), 'snes': (103,), 'sg1000': (103,), 'coleco': (103,), 'pce': (103,),
             'msx': (103,), 'msx2': (103,), 'msx2plus': (103,), 'gba': (201,), 'n64': (298,), 'cpc': (103,),
             's32x': (103,), 'gamewatch': (103,)}
# Machines whose cartridge is a C array in the program (sms_rom[] of sega8_conversion, gb-recompiled's rom.c): found by marks.
ARRAYS = {'sms': 'sega', 'gg': 'sega', 'gb': 'gameboy', 'gbc': 'gameboy'}
# The extension the conversion's reader expects (the file keeps the dump's own name: the gun tables look at it).
SUFFIXES = {'sms': '.sms', 'gg': '.gg', 'gb': '.gb', 'gbc': '.gbc', 'nes': '.nes', 'md': '.md', 'snes': '.sfc', 'gba': '.gba',
            'n64': '.z64', 'pce': '.pce', 'sg1000': '.sg', 'coleco': '.col', 'msx': '.mx1', 'msx2': '.mx2', 'msx2plus': '.mx2',
            'cpc': '.dsk', 's32x': '.32x', 'gamewatch': '.mgw'}
# Machines whose original is one or several files, each with its own reader below.
ROMSETS = tuple(romset_from_export.UNDO)
FILE_SETS = ('psx', 'atarist', 'amiga', 'a1200', 'pcecd', 'cdi', 'megacd', 'saturn', 'cd32', 'cdtv', 'x68', 'c64', 'scummvm', 'ng', 'zxs', *ROMSETS)
PACKED_DISCS = ('cdi', 'megacd', 'saturn', 'cd32', 'cdtv')     # one disc in the converter's common pack (disc_pack), after the program
MAX_EXECUTABLE = 1 << 30
MAX_DISC_EXECUTABLE = 4 << 30        # up to a multi-disc PlayStation game
PACKED_MARK = b'UPX!'                # what UPX writes in every program it packs, first in its header (its first 512 bytes in our Windows exports)
PACKED_HEAD = 4096
SPARE = 512 << 20                    # left free on the scratch disk beside a PlayStation disc
PBP_REACH = 64 << 20                 # how far before its first disc an EBOOT's header may be
MAX_HASHED_CANDIDATES = 4000
GAMEBOY_LOGO = bytes.fromhex('CEED6666CC0D000B03730083000C000D0008111F8889000EDCCC6EE6DDDDD999BBBB6763'
                             '6E0EECCCDDDC999FBBB9333E')
SEGA_MARK = b'TMR SEGA'
SEGA_HEADERS = (0x1FF0, 0x3FF0, 0x7FF0)
STANDARD_SIZES = tuple(1 << bits for bits in range(13, 23)) + (48 * 1024,)


class CannotGiveBack(ValueError):
    """Why this export does not give its original back, when the player can be told: `key` is the sentence (i18n), `values`
    what it names. `lasting` when another try would end the same way, so the original's folder is to be asked for."""

    def __init__(self, key: str, **values):
        super().__init__(key)
        self.key, self.values = key, values

    @property
    def lasting(self) -> bool:
        return self.key in ('rom_export_old', 'rom_export_part', 'rom_export_packed')


def _no_room(size: int) -> CannotGiveBack:
    return CannotGiveBack('rom_export_room', size=(size >> 20) + 1, folder=tempfile.gettempdir())


def _full(error: OSError) -> bool:
    return error.errno == errno.ENOSPC or getattr(error, 'winerror', None) in (39, 112)     # ERROR_(HANDLE_)DISK_FULL


def _room(directory: Path, size: int, spare: int = SPARE) -> None:
    if shutil.disk_usage(directory).free < size + spare:
        raise _no_room(size + spare)


# One take-back at a time: several discs checked against the same free space, then copied together, would fill the disk.
_TAKING = threading.Lock()


def supports(system: str) -> bool:
    return system in SUFFIXES or system in FILE_SETS


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _unpack(executable: Path, scratch: Path) -> bytes:
    """The program as built: the export itself when it is not packed, else `upx -d` of it on a scratch copy. What follows the program (the
    identity trailer, what the game keeps of its original) is left out first: UPX does not know a packed ELF followed by data. A program
    without UPX's mark is not packed, and needs no UPX: the bundled one is an x86-64 program, which a 64-bit ARM computer cannot start."""
    target = scratch / 'unpacked'
    whole = executable.read_bytes()
    program = kept_original.split(export_identity.split(whole)[0])[0]
    if PACKED_MARK not in program:
        return program
    if len(program) != len(whole):
        _room(scratch, len(program), spare=32 << 20)
        executable = scratch / 'packed'
        executable.write_bytes(program)
    del whole
    flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
    private = None
    if os.name == 'nt':
        tool = ASSETS / 'assets/tools/upx.exe'
        if not tool.is_file() or _digest(tool.read_bytes()) != packing.UPX_SHA256:
            raise RuntimeError(f'Bundled UPX {packing.UPX_VERSION} is missing or failed its integrity check.')
    else:
        tool, private = packing._linux_tool(scratch)
    try:
        done = subprocess.run([str(tool), '-d', '-q', '-o', str(target), str(executable)], capture_output=True,
                              timeout=packing.upx_timeout(executable), creationflags=flags)
    except OSError as error:
        if error.errno != errno.ENOEXEC:
            raise
        if PACKED_MARK in program[:PACKED_HEAD]:                   # really packed, and UPX is not a program of this computer
            raise CannotGiveBack('rom_export_packed') from None
        return program                                             # four bytes of the game's own data look like the mark
    finally:
        if private is not None:                                    # packing._linux_tool gives a private folder
            shutil.rmtree(private, ignore_errors=True)
    if done.returncode == 0 and target.is_file():
        return target.read_bytes()
    _room(scratch, 8 * executable.stat().st_size, spare=32 << 20)    # an unpacking that failed for want of room says so
    return program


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
    with tempfile.TemporaryDirectory(prefix='rr-unpack-', ignore_cleanup_errors=True) as folder:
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
    except CannotGiveBack:
        raise
    except OSError as error:
        if _full(error):
            raise _no_room(executable.stat().st_size) from None
        return None
    except (RuntimeError, subprocess.SubprocessError, ValueError):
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
    for value in (game.source, rom.get('name'), report.get('source_rom'), rom.get('path'), rom.get('file')):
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
            if start is None:
                return None
            _room(directory, end - start)
            primary = directory / (stem + '.pbp')
            _copy(stream, start, end - start, primary)
            for name, _, offsets, size, _ in held.files:
                if name == 'disc1.sbi':         # its LibCrypt record, kept beside it (psx_pack)
                    _copy(stream, offsets[0], size, primary.with_suffix('.sbi'))
            return primary if psx.read_input(primary).sha256 == game.identity else None
        sheets = [line.split(' ')[1] for line in held.lines if line]
        files = {name: (offsets[0], size) for name, _, offsets, size, _ in held.files}
        _room(directory, sum(size for _, size in files.values()))
        discs, cues = [], []
        for number, sheet in enumerate(sheets, start=1):
            base = stem if len(sheets) == 1 else f'{stem} (Disc {number})'
            kind = sheet.rsplit('.', 1)[-1]
            for name, (offset, size) in files.items():
                part = re.fullmatch(rf'disc{number}(?:-\d+\.bin|\.ccd|\.img|\.sub|\.cue|\.sbi)', name)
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
    if rom.get('format') == 'atarist-set':          # an M3U: the identity is the disks' own, so nothing is claimed
        from . import atarist
        target = _numbered_set(directory, _stem(game, report), [(data, '.' + disk['format']) for data, disk in zip(found, disks)])
        return target if atarist.read_input(target).sha256 == game.identity else None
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


def _amiga_floppy(game, report: dict, record: dict, resources: dict, directory: Path) -> Path | None:
    """The game's floppy disks: one as a plain image, several in a ZIP of them. The game's identity is its sectors', so plain images give it back
    whatever files the player had; disks a playlist put in an order their names do not say are numbered here."""
    from . import amiga_floppy
    disks = record['disks']
    images = [resources.get(300 + n) for n in range(len(disks))]
    if any(image is None or _digest(image) != disk['sha256'] for image, disk in zip(images, disks)):
        return None
    rom = report.get('rom') or {}
    target = directory / (Path(str(rom.get('name') or _stem(game, report)).replace('\\', '/')).stem + ('.adf' if len(disks) == 1 else '.zip'))
    names = [Path(disk['name']).stem + '.adf' for disk in disks]
    for members in ([names[0]],) if len(disks) == 1 else (names, [f'(Disk {n} of {len(disks)}) {name}' for n, name in enumerate(names, 1)]):
        if len(disks) == 1:
            target.write_bytes(images[0])
        else:
            with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as bundle:
                for name, image in zip(members, images):       # a fixed date: the same game gives the same file
                    bundle.writestr(zipfile.ZipInfo(name), image, zipfile.ZIP_DEFLATED)
        try:
            if amiga_floppy.read_floppy(target).sha256 == game.identity:
                return target
        except (ValueError, RuntimeError):
            pass
    return None


def _amiga_files(game, report: dict, directory: Path) -> Path | None:
    from . import amiga_whdload
    rom, record = report.get('rom') or {}, report.get('recovery')
    if rom.get('sha256') != game.identity:
        return None
    if not isinstance(record, dict):
        raise CannotGiveBack('rom_export_old')      # an older export: nothing proves its files
    _, resources = _program(Path(game.executable))
    if record.get('disks'):
        return _amiga_floppy(game, report, record, resources, directory)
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
    members += [(prefix + name, b'') for name in record.get('folders') or ()]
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


# ---- PC Engine CD: the disc appended to the game (pcecd_build.append_disc) -------------------------------------------------

def _pcecd_files(game, report: dict, directory: Path) -> Path | None:
    from . import pcecd_disc
    rom = report.get('rom') or {}
    kind = rom.get('format')
    if rom.get('sha256') != game.identity or kind not in ('chd', 'iso', 'cue'):
        return None
    record = report.get('recovery')
    if kind == 'cue' and not isinstance(record, dict):
        raise CannotGiveBack('rom_export_old')      # the sheet's own bytes are part of the identity
    with open(game.executable, 'rb') as stream:
        end = stream.seek(0, 2)
        stream.seek(end - 88)
        trailer = stream.read(88)
        if trailer[-8:] != b'RRPCECD1' or trailer[:64] != game.identity.encode('ascii'):
            return None
        offset, length = struct.unpack_from('<QQ', trailer, 64)
        if offset + length != end - 88:
            return None
        _room(directory, length)
        if kind != 'cue':                            # a CHD or an ISO is appended as it was given
            target = directory / (_stem(game, report) + '.' + kind)
            _copy(stream, offset, length, target)
            return target if pcecd_disc.image_sha256(target) == game.identity else None
        stream.seek(offset)
        head = stream.read(16)
        if head[:8] != pcecd_disc.PACK_MAGIC:
            return None
        count = struct.unpack_from('<I', head, 8)[0]
        rows = [pcecd_disc.PACK_ROW.unpack(stream.read(pcecd_disc.PACK_ROW.size)) for _ in range(min(count, 99))]
        # The sheet's images are its tracks one after the other: cut the stream of sectors where each image ends.
        spans = [(offset + at - stored * stride, (stored + sectors) * stride) for _, sectors, stored, _, stride, _, at in rows]
        if sum(size for _, size in spans) != sum(size for _, size, _ in record['files']):
            return None
        for name, size, sha in record['files']:
            relative = Path(name)
            if relative.is_absolute() or relative.drive or '..' in relative.parts:
                return None
            image = directory / relative
            image.parent.mkdir(parents=True, exist_ok=True)
            check = hashlib.sha256()
            with open(image, 'wb') as out:
                while size:
                    if not spans:
                        return None
                    at, held = spans[0]
                    step = min(8 << 20, size, held)
                    stream.seek(at)
                    data = stream.read(step)
                    if len(data) != step:
                        return None
                    out.write(data)
                    check.update(data)
                    size -= step
                    spans[0] = (at + step, held - step)
                    if held == step:
                        spans.pop(0)
            if check.hexdigest() != sha:
                return None
    sheet = directory / (Path(str(rom.get('name') or '')).name or _stem(game, report) + '.cue')
    sheet.write_bytes(record['cue'].encode('latin-1'))
    return sheet if pcecd_disc.image_sha256(sheet) == game.identity else None


# ---- CD-i, Mega-CD and Saturn: the disc pack the game ends with (disc_pack) ----------------------------------------------------

def _msf(frames: int) -> str:
    return f'{frames // 4500:02d}:{frames // 75 % 60:02d}:{frames % 75:02d}'


def _pack_disc(game, report: dict, directory: Path) -> Path | None:
    """The one disc a game's pack holds, written as a CUE sheet with one image a track. The converter's Python reads stored and zstd
    blocks; CD audio and Mode 1 sectors kept by their data are decoded by the game's own reader (disc_unpack)."""
    from . import disc_pack, disc_unpack
    pack = disc_pack.find(game.executable)
    if pack is None or len(pack.discs) != 1:
        return None
    tracks, _ = pack.discs[0]
    _room(directory, sum(track.sectors * track.sector_bytes for track in tracks))
    stem = _stem(game, report)
    names = [f'{stem} (Track {track.number:02d}).bin' for track in tracks]
    if all(codec in (disc_pack.STORED, disc_pack.ZSTD) for codec, _, _ in pack.blocks):
        with disc_pack.Reader(Path(game.executable)) as reader:
            for track, name in zip(tracks, names):
                with open(directory / name, 'wb') as out:
                    for first in range(0, track.sectors, 2048):
                        out.write(reader.sectors(track, first, 2048))
    else:
        disc_unpack.unpack(Path(game.executable), directory)
        for index, name in enumerate(names):
            os.replace(directory / f'{index + 1}.bin', directory / name)
    sheet, end = [], 0
    for track, name in zip(tracks, names):
        stored, pregap = track.start - track.stored, track.start - track.index0
        if track.number > 1 and track.index0 > end:
            sheet.append(f'    POSTGAP {_msf(track.index0 - end)}')
        end = track.start + track.length
        mode = 'AUDIO' if track.kind == 0 else f'MODE{track.kind}/{track.sector_bytes}'
        sheet += [f'FILE "{name}" BINARY', f'  TRACK {track.number:02d} {mode}']
        if pregap > stored and track.number > 1:
            sheet.append(f'    PREGAP {_msf(pregap - stored)}')
        if stored:
            sheet.append('    INDEX 00 00:00:00')
        sheet.append(f'    INDEX 01 {_msf(stored)}')
    primary = directory / (stem + '.cue')
    primary.write_bytes(('\r\n'.join(sheet) + '\r\n').encode('utf-8'))
    return primary


def _cdi_files(game, report: dict, directory: Path) -> Path | None:
    from . import cdi
    primary = _pack_disc(game, report, directory)
    return primary if primary is not None and cdi.read_input(primary).sha256 == game.identity else None


def _megacd_files(game, report: dict, directory: Path) -> Path | None:
    from . import megacd
    primary = _pack_disc(game, report, directory)
    return primary if primary is not None and megacd.read_input(primary).sha256 == game.identity else None


def _saturn_files(game, report: dict, directory: Path) -> Path | None:
    from . import saturn
    primary = _pack_disc(game, report, directory)
    return primary if primary is not None and saturn.read_input(primary).sha256 == game.identity else None


def _amiga_cd_files(game, report: dict, directory: Path) -> Path | None:
    from . import amiga_cd32
    primary = _pack_disc(game, report, directory)
    return primary if primary is not None and amiga_cd32.read_input(primary, game.system).sha256 == game.identity else None


# ---- Adventure (ScummVM): the files appended to the runtime ------------------------------------------------------------

def _scummvm_files(game, report: dict, directory: Path) -> Path | None:
    """The game's folder again. Its identity is of names and sizes, so each file is proved by the report's `recovery` record."""
    from . import scummvm_export
    rom, record = report.get('rom') or {}, report.get('recovery')
    if rom.get('sha256') != game.identity:
        return None
    if not isinstance(record, dict):
        raise CannotGiveBack('rom_export_old')
    executable = Path(game.executable)
    held = {name: (start, size) for name, start, size in scummvm_export.read_pack_index(executable) if not name.startswith('.rr/')}
    lines = sorted(f'{name}\t{size}' for name, (_, size) in held.items())
    if _digest('\n'.join(lines).encode('utf-8')) != game.identity or sorted(held) != sorted(name for name, _, _ in record['files']):
        return None
    _room(directory, sum(size for _, size in held.values()), 32 << 20)
    # The player's own folder name: a cover search reads it.
    folder = directory / (Path(str(rom.get('path') or '').replace('\\', '/')).stem or 'game')
    with open(executable, 'rb') as stream:
        for name, size, sha in record['files']:
            relative = Path(name)
            if relative.is_absolute() or relative.drive or '..' in relative.parts or held[name][1] != size:
                return None
            target = folder / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            _copy(stream, held[name][0], size, target)
            with open(target, 'rb') as written:
                if hashlib.file_digest(written, 'sha256').hexdigest() != sha:
                    return None
    return folder


# ---- X68000: the disks as the machine stores them ------------------------------------------------------------------------

def _x68_files(game, report: dict, directory: Path) -> Path | None:
    from . import x68000
    rom = report.get('rom') or {}
    named = rom.get('disks') or []
    media = (report.get('machine') or {}).get('media') or []
    if rom.get('sha256') != game.identity or not named or len(media) != len(named):
        return None
    _, resources = _program(Path(game.executable))
    names = []
    for index, (path, record) in enumerate(zip(named, media)):
        data = resources.get(300 + index)
        if data is None or _digest(data) != record['sha256']:
            return None
        # The player's own names; a D88 is stored as its raw equivalent, under the raw name.
        name = Path(str(path).replace('\\', '/')).stem + '.' + record['format']
        if name in names:
            name = f'{Path(name).stem} ({index + 1}).{record["format"]}'
        (directory / name).write_bytes(data)
        names.append(name)
    primary = directory / names[0]
    given = str(rom.get('name') or '')
    if len(names) > 1 or given.casefold().endswith('.m3u'):
        primary = directory / (Path(given).stem + '.m3u' if given else _stem(game, report) + '.m3u')
        primary.write_text(''.join(name + '\n' for name in names), encoding='utf-8')
    return primary if x68000.read_input(primary).sha256 == game.identity else None


def _numbered_set(directory: Path, stem: str, disks) -> Path:
    """The disks of one game, (bytes, suffix) in order: files numbered as the queue groups them, and the M3U that lists them."""
    names = [f'{stem} (Disk {number} of {len(disks)}){suffix}' for number, (_, suffix) in enumerate(disks, 1)]
    for name, (data, _) in zip(names, disks):
        (directory / name).write_bytes(data)
    playlist = directory / (stem + '.m3u')
    playlist.write_text(''.join(name + '\n' for name in names), encoding='utf-8')
    return playlist


# ---- Commodore 64: the disk images as the player gave them --------------------------------------------------------------

def _c64_files(game, report: dict, directory: Path) -> Path | None:
    """One image, or an M3U of the set: the identity is the disks' own, however they were packed, so nothing is claimed. A game that came
    from a .prg or .t64 holds the one disk built from it: it is given back as that disk and claimed under the program's identity."""
    from . import c64_disk
    from .c64_build import FIRST_DISK_RESOURCE
    rom = report.get('rom') or {}
    disks = rom.get('disks') or []
    if rom.get('sha256') != game.identity or not 1 <= len(disks) <= c64_disk.MAX_DISKS:
        return None
    _, resources = _program(Path(game.executable))
    found = [resources.get(FIRST_DISK_RESOURCE + 1 + n) for n in range(len(disks))]
    if any(data is None or _digest(data) != disk['sha256'] for data, disk in zip(found, disks)):
        return None
    if resources.get(FIRST_DISK_RESOURCE + 1 + len(disks)) is not None:
        return None                      # the game holds a disk the report does not name
    stem = _stem(game, report)
    suffixes = ['.' + disk['format'] for disk in disks]
    if any(suffix not in c64_disk.DISK_SUFFIXES for suffix in suffixes):
        return None
    if len(disks) > 1:
        primary = _numbered_set(directory, stem, list(zip(found, suffixes)))
    else:
        primary = directory / (stem + suffixes[0])
        primary.write_bytes(found[0])
    if rom.get('format') == 'c64-program':
        recovered.claim(primary, recovered.Claim(_digest(found[0]), game.identity))
    start = rom.get('start') or {}
    if start.get('player') and start.get('command'):     # the command the player had written beside the disk, beside it again
        primary.with_name(primary.stem + c64_disk.START_FILE).write_text(start['command'] + '\n', encoding='utf-8')
    return primary if c64_disk.read_input(primary).sha256 == game.identity else None


# ---- MSX2+ disk games: the disks one after the other (resource 106) ----------------------------------------------------

def _msx_disks(game, report: dict, directory: Path) -> Path | None:
    from . import msx_disk
    count = next((device['details'].get('disks') for device in report.get('hardware_devices') or []
                  if device.get('id') == 'disk-interface'), None)
    if not count or not 1 <= count <= msx_disk.MAX_DISKS:
        return None
    data = _program(Path(game.executable))[1].get(106)
    small, large = sorted(msx_disk.DISK_SIZES)
    if data is None or (len(data) - count * small) % (large - small):
        return None
    doubles = (len(data) - count * small) // (large - small)          # how many of the disks are double-sided
    if not 0 <= doubles <= count:
        return None
    digests = {}
    for which in itertools.combinations(range(count), doubles):
        spans, at = [], 0
        for index in range(count):
            size = large if index in which else small
            spans.append((at, size))
            at += size
        for start, size in spans:
            if (start, size) not in digests:
                digests[start, size] = _digest(data[start:start + size])
        if msx_disk.disk_set(digests[span] for span in spans) != game.identity:
            continue
        stem = _stem(game, report)
        if count == 1:
            suffix = Path(str((report.get('rom') or {}).get('file') or '')).suffix
            target = directory / (stem + (suffix if suffix.casefold() in msx_disk.DISK_SUFFIXES else '.dsk'))
            target.write_bytes(data)
            return target
        return _numbered_set(directory, stem, [(data[start:start + size], '.dsk') for start, size in spans])
    return None


# ---- arcade boards: the romset's files, the board's loader undone (romset_from_export) ------------------------------------------------

BOARD_RESOURCE = 201
SMALL_FILE = 4096


def _not_held(items) -> CannotGiveBack:
    return CannotGiveBack('rom_export_part', files=', '.join(item['name'] for item in items))


def _keys_of(system: str, report: dict) -> list[dict]:
    """The key files of the set the report names: no game holds them."""
    row = romset_from_export.catalogue(system).by_set().get((report.get('rom') or {}).get('set') or '')
    return romset_from_export.key_files(row) if row else []


def _zip(target: Path, files: dict[str, bytes]) -> Path:
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_STORED) as archive:
        for name, data in files.items():
            archive.writestr(zipfile.ZipInfo(Path(name.replace('\\', '/')).name), data)
    return target


def _romset_files(game, report: dict, directory: Path) -> Path | None:
    """One ZIP with every file of the set, those a clone shares with its parent included: the identity is the files' own, however they were
    packed, so nothing is claimed."""
    from .systems import get_profile
    blob = _program(Path(game.executable))[1].get(BOARD_RESOURCE)
    if blob is None:
        return None
    held = romset_from_export.unpack(blob)
    kept = kept_original.read(game.executable)
    short = None
    for row in romset_from_export.sets_of(game.system, held, (report.get('rom') or {}).get('set')):
        cuts = {}
        files, _ = romset_from_export.files_of(game.system, row, held, kept, cuts)
        wanted = romset_from_export.catalogue(game.system).files(row)       # an EEPROM's starting contents are not asked for
        lacking = [item for item in wanted if item['name'] not in files]
        if lacking and romset_from_export.key_files(row):
            taken = _without_key(game, report, row, held, lacking, cuts, files, directory)
            if taken is not None:
                return taken
        if lacking:
            short = short or lacking
            continue
        target = _zip(directory / (row['set'] + '.zip'), files)             # the set's own name: the reader and the covers look at it
        if get_profile(game.system).read_rom(target).sha256 == game.identity:
            return target
    if short:
        raise _not_held(short)
    return None


def _replayed(game, report: dict) -> bool:
    """The export is the very file its conversion published: its receipt, or the program the conversion replayed (with the identity trailer
    and what it keeps of its original set apart). What it holds is then what that conversion made."""
    receipt = (report.get('export_receipt') or {}).get('sha256')
    with open(game.executable, 'rb') as stream:
        whole = stream.read()
    if receipt and _digest(whole) == receipt:
        return True
    program = _digest(kept_original.split(export_identity.split(whole)[0])[0])
    return program in {report.get('packed_candidate_sha256'), (report.get('identity_trailer') or {}).get('program_sha256')} - {None}


def _without_key(game, report: dict, row: dict, held: dict, lacking: list, cuts: dict, files: dict, directory: Path) -> Path | None:
    """The set of an encrypted board without its key file (taken_keys): the files it gives back, stand-ins for its key and for the program its
    processor reads only through its images, and those images, proved by the export's own record. None when that is not enough."""
    from . import taken_keys
    from .systems import get_profile
    answers, read_through = romset_from_export.decrypted(game.system, row, held)
    stood = [item for item in lacking if romset_from_export.is_key(item['region']) or item['region'] in read_through]
    if not answers or len(stood) != len(lacking) or not _replayed(game, report):
        return None
    keys = tuple(item['name'] for item in stood if romset_from_export.is_key(item['region']))
    stand_ins = {item['name']: taken_keys.stand_in_key(game.identity, item['bytes']) if item['name'] in keys else bytes(cuts[item['name']].data)
                 for item in stood}
    target = _zip(directory / (row['set'] + '.zip'), {**files, **stand_ins})
    taken_keys.register(target, taken_keys.Taken(game.identity, stand_ins, answers, keys))
    recovered.claim(target, recovered.Claim(_digest(target.read_bytes()), game.identity))
    get_profile(game.system).read_rom(target)                 # the machine's reader checks every real file's CRC-32 and SHA-1 again
    return target


def _keep_romset(system: str, source: Path, program: Path, options: dict | None = None) -> dict[str, bytes]:
    """The files of the player's romset that the finished game does not give back, and the whole QSound DSP dump of a QSound board (its game
    holds the chip's first 8 KiB only). Never a key file, nor the program an encrypted processor reads only through its images (taken_keys)."""
    from .systems import get_profile
    found = get_profile(system).read_rom(source)
    row = romset_from_export.catalogue(system).by_set()[found.set_name]
    data = program.read_bytes()
    blob = {**_elf_resources(data), **_pe_resources(data)}.get(BOARD_RESOURCE)
    if blob is None:
        return {}
    held, kept = romset_from_export.unpack(blob), {}
    if 'qsound_dsp' in held and (options or {}).get('qsound_rom'):
        from .cps1_qsound import read_dump
        try:
            kept[firmware_back.QSOUND_KEPT] = read_dump((options or {})['qsound_rom'])
        except ValueError:
            pass
    try:
        stood = romset_from_export.decrypted(system, row, held)[1] if romset_from_export.key_files(row) else set()
    except (KeyError, ValueError, ZeroDivisionError):
        stood = set()                                           # an unexpected pack: the QSound dump is kept all the same
    for most in (SMALL_FILE, None):                             # a small PROM may be what the rest is read with: it is kept first
        missing = {item['name'] for item in romset_from_export.files_of(system, row, held, kept)[1] if (most is None or item['bytes'] <= most)
                   and not romset_from_export.is_key(item['region']) and item['region'] not in stood}
        for member in found.members:
            if member['name'] in missing:
                with zipfile.ZipFile(member['archive']) as archive:
                    kept[member['name']] = archive.read(member['archive_path'])[:member['bytes']]
    return kept


# ---- Neo Geo: the cartridge image, or the romset's files cut out of it (neogeo_unprepare) ----------------------------------------------

def _neogeo_files(game, report: dict, directory: Path) -> Path | None:
    """The `.neo` the player gave, or a ZIP of the set's files. The identity of a romset covers every file of its archive, also those of other
    versions the game does not hold: the report's list of them gives the identity, each file used is in that list, and the ZIP is claimed."""
    from . import neogeo, neogeo_unprepare
    from .neogeo_catalogue import catalogue
    rom = report.get('rom') or {}
    members = rom.get('members') or []
    blob = _program(Path(game.executable))[1].get(BOARD_RESOURCE)
    if blob is None:
        return None
    image = neogeo_unprepare.cartridge(blob)
    if not members or 'region' in members[0]:                   # a cartridge file, or one assembled from a homebrew's loose files
        name = ''.join(c for c in str(rom.get('set') or '') if c not in '<>:"/\\|?*').strip(' .') or _stem(game, report)
        target = directory / (name + '.neo')
        target.write_bytes(image)
        read = neogeo.parse_neo(target)
        if read.sha256 == game.identity:
            return target
        if not members or rom.get('sha256') != game.identity or [item['sha256'] for item in read.members] != [item.get('sha256') for item in members]:
            return None
        recovered.claim(target, recovered.Claim(_digest(image), game.identity))
        return target
    listed = _digest(json.dumps(sorted((item['bytes'], item['sha256']) for item in members)).encode())
    rows = {row['set']: row for row in catalogue()}
    row = rows.get(rom.get('set'))
    if row is None or listed != game.identity:
        return None
    digests = {}
    for item in members:
        digests.setdefault(item['crc32'], set()).add(item['sha256'])
    files, _ = neogeo_unprepare.files_of(row['set'], image)
    parts = {part['name']: part for part in row['files']}
    files.update({name: data for name, data in kept_original.read(game.executable).items()
                  if name in parts and zlib.crc32(data) == parts[name]['crc32']})
    files = {name: data for name, data in files.items() if _digest(data) in digests.get(parts[name]['crc32'], {_digest(data)})}
    if lacking := [part for part in row['files'] if not part['optional'] and part['name'] not in files]:
        raise _not_held(lacking)
    by_digest = {_digest(data): data for data in files.values()}
    own = {item['name']: by_digest[item['sha256']] for item in members if item['sha256'] in by_digest}
    shared = {name: data for name, data in files.items() if parts[name]['crc32'] not in digests}         # a clone's, from its parent's archive
    if shared:                                                  # not in the report's list: the image they come out of must be the one it recorded
        whole = directory / 'cartridge.neo'
        whole.write_bytes(image)
        regions = [item['sha256'] for item in neogeo.parse_neo(whole).members]
        whole.unlink()
        if regions != [item.get('sha256') for item in (report.get('prepared_cartridge') or {}).get('members') or ()]:
            raise _not_held(parts[name] for name in shared)
    parent = rows.get(row['parent'])
    target = directory / (row['set'] + '.zip')
    if len(own) == len(members):
        if not shared:
            return _zip(target, own)
        if parent and all(part['optional'] or any(part['crc32'] == parts[name]['crc32'] for name in shared) for part in parent['files']):
            _zip(directory / (parent['set'] + '.zip'), shared)
            return _zip(target, own)
    _zip(target, files)
    recovered.claim(target, recovered.Claim(_digest(target.read_bytes()), game.identity))
    return target


def _keep_neogeo(source: Path, program: Path, options: dict | None = None) -> dict[str, bytes]:
    """The files of a romset that its prepared cartridge does not hold whole: a few, and some bootlegs', whose program the loader patches."""
    from . import neogeo, neogeo_unprepare
    from .neogeo_catalogue import catalogue
    if source.suffix.casefold() == '.neo':
        return {}
    rows = {row['set']: row for row in catalogue()}
    try:
        row = rows[neogeo.identify_set(source, list(rows.values()))['set']]
    except (KeyError, ValueError):
        return {}                                               # a cartridge outside the catalogue: the game holds it as it was read
    data = program.read_bytes()
    blob = {**_elf_resources(data), **_pe_resources(data)}[BOARD_RESOURCE]
    missing = set(neogeo_unprepare.files_of(row['set'], neogeo_unprepare.cartridge(blob))[1])
    wanted = {part['crc32']: part['name'] for part in row['files'] if part['name'] in missing}
    kept = {}
    for archive in (source, source.with_name(row['parent'] + '.zip')):
        if wanted and archive.is_file():
            with zipfile.ZipFile(archive) as opened:
                for entry in opened.infolist():
                    if entry.CRC in wanted:
                        kept[wanted.pop(entry.CRC)] = opened.read(entry)
    return kept


# ---- ZX Spectrum: the original kept beside the game, or the snapshot written again from its machine (zxs_from_export) -------------------

def _zxs_kept(game) -> tuple[str, bytes] | None:
    return next(((name, data) for name, data in kept_original.read(game.executable).items() if _digest(data) == game.identity), None)


def _zxs_files(game, report: dict, directory: Path) -> Path | None:
    from . import zxs_from_export
    from .zxs_build import IMAGE_RESOURCE
    rom = report.get('rom') or {}
    found = _zxs_kept(game)
    if found is None:
        image = _program(Path(game.executable))[1].get(IMAGE_RESOURCE)
        if image is None or rom.get('sha256') != game.identity:
            return None
        data = zxs_from_export.rebuild(image, rom, game.identity)
        if data is None:
            raise CannotGiveBack('rom_export_old')              # converted before its original was kept beside it
        found = (str(rom.get('member') or '') or f'{_stem(game, report)}.{rom["format"]}', data)
    target = directory / Path(found[0].replace('\\', '/')).name      # the player's own name: a tape's says its machine (« 128K »)
    target.write_bytes(found[1])
    return target


def _keep_zxs(source: Path, program: Path, options: dict | None = None) -> dict[str, bytes]:
    from .systems import get_profile
    media = get_profile('zxs').read_rom(source)
    return {Path((media.member or source.name).replace('\\', '/')).name: media.data}


# What a finished game does not give back of its original, asked by the batch when it publishes one (kept_original).
KEEPERS = {'zxs': _keep_zxs, 'ng': _keep_neogeo, **{system: partial(_keep_romset, system) for system in ROMSETS}}


def _start_file(report: dict, target: Path) -> None:
    # A CPC start command the player had written beside the disk goes beside the disk again.
    checks = report.get('cpc_checks') or {}
    if checks.get('run_command_source') == 'player' and checks.get('run_command'):
        from .cpc_disk import START_FILE
        target.with_name(target.stem + START_FILE).write_text(checks['run_command'] + '\n', encoding='utf-8')


READERS = {'psx': _psx_files, 'atarist': _st_files, 'amiga': _amiga_files, 'a1200': _amiga_files, 'pcecd': _pcecd_files,
           'cdi': _cdi_files, 'megacd': _megacd_files, 'saturn': _saturn_files, 'cd32': _amiga_cd_files, 'cdtv': _amiga_cd_files, 'x68': _x68_files, 'c64': _c64_files, 'scummvm': _scummvm_files, 'ng': _neogeo_files,
           'zxs': _zxs_files, **dict.fromkeys(ROMSETS, _romset_files)}


def _quick(game, report: dict) -> bool:
    """What the export and its report tell without taking anything: the lookup asks this for every game, and the original is
    taken once, when the game is converted (a whole collection of discs is not copied twice, with nothing to show)."""
    from . import cover_apply, disc_pack
    executable = Path(game.executable)
    if not executable.is_file():
        return False
    size = executable.stat().st_size
    rom = report.get('rom') or {}
    if game.system in ('amiga', 'a1200'):
        if rom.get('sha256') != game.identity:
            return False
        if not isinstance(report.get('recovery'), dict):
            raise CannotGiveBack('rom_export_old')
    if game.system in ROMSETS and (keys := _keys_of(game.system, report)) and not _replayed(game, report):
        raise _not_held(keys)             # without the key, the images the processor executes are taken only from the file its conversion published
    if game.system == 'zxs' and rom.get('format') in ('tap', 'tzx', 'szx') and _zxs_kept(game) is None:
        raise CannotGiveBack('rom_export_old')
    if game.system == 'scummvm':
        if not isinstance(report.get('recovery'), dict):
            raise CannotGiveBack('rom_export_old')
        need = size
    elif game.system in PACKED_DISCS:
        pack = disc_pack.find(executable)
        if pack is None or len(pack.discs) != 1:
            return False
        need = sum(track.sectors * track.sector_bytes for track in pack.discs[0][0])
    elif game.system in ('psx', 'pcecd'):
        held = cover_apply.held_disc(executable)
        if held is None or held.kind != game.system or size > MAX_DISC_EXECUTABLE:
            return False
        if game.system == 'pcecd' and rom.get('format') == 'cue' and not isinstance(report.get('recovery'), dict):
            raise CannotGiveBack('rom_export_old')
        need = size
    else:
        if size > MAX_EXECUTABLE:
            return False
        need = size
    # A disc is copied whole; a cartridge or a few floppies ask for little, and are not refused on a nearly full disk.
    _room(Path(tempfile.gettempdir()), need, SPARE if game.system in ('psx', 'pcecd', *PACKED_DISCS) else 32 << 20)
    return True


def available(game, explain=None) -> bool:
    """Whether to ask the game's own executable for its original. `explain` is given the CannotGiveBack when it cannot and the
    player can be told why. The proof itself is write's: what fails there is said then, and the folder asked for next time."""
    if not supports(game.system):
        return False
    try:
        return _quick(game, _report(game))
    except CannotGiveBack as why:
        if explain is not None:
            explain(why)
        return False
    except (OSError, RuntimeError, ValueError, KeyError, TypeError, IndexError, struct.error):
        return False


def write(game, directory) -> Path | None:
    """The original written into `directory` (a scratch folder of the caller's, removed by it, its claims forgotten with
    `recovered.forget`): the file a conversion reads, or None. CannotGiveBack when there is a reason to tell."""
    report = _report(game)
    directory = Path(directory)
    with _TAKING:
        try:
            reader = READERS.get(game.system)
            if reader is not None:
                return reader(game, report, directory)
            data = recover(game.executable, game.system, game.identity, size=_size(report))
            if data is None:
                return _msx_disks(game, report, directory) if game.system == 'msx2plus' else None
            target = directory / file_name(game, report)
            target.write_bytes(data)
            if game.system == 'cpc':
                _start_file(report, target)
            return target
        except CannotGiveBack:
            raise
        except OSError as error:
            if _full(error):
                raise _no_room(Path(game.executable).stat().st_size) from None
            raise CannotGiveBack('rom_export_failed', reason=error.strerror or str(error)) from None
        except (RuntimeError, subprocess.SubprocessError, ValueError, KeyError, TypeError, IndexError, struct.error):
            return None
